"""Watches a running program with ptrace, to see where its instructions come from.

A JIT compiler's machine code runs from executable memory that doesn't belong to
any file. The kernel lists such mappings in /proc/<pid>/maps, and ptrace tells
where the program counter is, on any architecture.
"""

import ctypes
import os
import signal
import subprocess
import tempfile
import time

libc = ctypes.CDLL(None, use_errno=True)
libc.ptrace.argtypes = [ctypes.c_long, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]
libc.ptrace.restype = ctypes.c_long

TRACEME, CONT, SINGLESTEP, SYSCALL = 0, 7, 9, 24
SETOPTIONS, GETREGSET, SEIZE, INTERRUPT = 0x4200, 0x4204, 0x4206, 0x4207
O_TRACESYSGOOD, O_TRACECLONE, O_EXITKILL = 1, 8, 0x100000
WALL = 0x40000000
# The program counter's index in the general purpose registers.
PC_INDEX = {"x86_64": 16, "aarch64": 32}.get(os.uname().machine)
X86_RSP_INDEX = 19


class IoVec(ctypes.Structure):
    _fields_ = [("base", ctypes.c_void_p), ("len", ctypes.c_size_t)]


_regs = (ctypes.c_uint64 * 64)()
_iov = IoVec(ctypes.cast(_regs, ctypes.c_void_p), ctypes.sizeof(_regs))


def ptrace(request, pid, addr=0, data=0):
    return libc.ptrace(request, pid, addr, data)


def program_counter(tid):
    _iov.len = ctypes.sizeof(_regs)
    if ptrace(GETREGSET, tid, 1, ctypes.addressof(_iov)) != 0:
        return 0
    return _regs[PC_INDEX]


def generated_regions(pid):
    """Executable mappings that aren't backed by a file: [(start, end, writable)]."""
    regions = []
    try:
        with open(f"/proc/{pid}/maps") as f:
            for line in f:
                fields = line.split(None, 5)
                name = fields[5].strip() if len(fields) > 5 else ""
                if "x" in fields[1] and (not name or name.startswith(("/memfd:", "[anon", "[heap]", "[stack"))):
                    start, end = fields[0].split("-")
                    regions.append((int(start, 16), int(end, 16), "w" in fields[1]))
    except OSError:
        pass
    return regions


def available():
    """Whether ptrace works here (containers can forbid it)."""
    if PC_INDEX is None or os.environ.get("JIT_TESTER_NO_PTRACE"):
        return False
    try:
        return Trace(["/bin/sh", "-c", "exit 3"]).run().status == 3
    except OSError:
        return False


def misaligned_call(pid, regions):
    """Right after leaving generated code: was it a call, with a stack pointer that
    wasn't a multiple of 16? (arm64 CPUs check the stack pointer themselves.)
    Expects the registers `program_counter` just read."""
    if os.uname().machine != "x86_64":
        return False
    rsp = _regs[X86_RSP_INDEX]
    try:
        with open(f"/proc/{pid}/mem", "rb", buffering=0) as f:
            f.seek(rsp)
            return_address = int.from_bytes(f.read(8), "little")
    except OSError:
        return False
    is_call = any(start <= return_address < end for start, end, _ in regions)
    return is_call and rsp % 16 != 8


class Trace:
    """Runs a program to completion, single-stepping it while it runs generated code."""

    # Instructions to step through outside of generated code before giving up
    # on it (about 50 microseconds each).
    PATIENCE = 20_000

    def __init__(self, cmd, cwd=None, max_steps=60_000, timeout=20):
        self.cmd, self.cwd, self.max_steps, self.timeout = cmd, cwd, max_steps, timeout
        self.mapped = False  # generated code was made executable
        self.writable = False  # ... while still writable
        self.steps = 0  # instructions run from generated code
        self.misaligned = False  # generated code called something with a misaligned stack
        self.status = None
        self.threads = set()

    def run(self):
        with tempfile.TemporaryFile() as out:
            child = subprocess.Popen(self.cmd, cwd=self.cwd, stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                                     preexec_fn=lambda: libc.ptrace(TRACEME, 0, None, None))
            try:
                self._follow(child.pid)
            finally:
                if self.status is None:
                    reap(child.pid, self.threads)
                child.returncode = self.status if self.status is not None else -9
        return self

    def _follow(self, pid):
        _, status = os.waitpid(pid, WALL)
        if not os.WIFSTOPPED(status):
            raise OSError("ptrace doesn't work")
        ptrace(SETOPTIONS, pid, 0, O_TRACESYSGOOD | O_TRACECLONE | O_EXITKILL)
        deadline = time.monotonic() + self.timeout
        regions, stepping, outside, total = [], False, 0, 0
        tid, deliver = pid, 0
        while time.monotonic() < deadline:
            ptrace(SINGLESTEP if stepping else SYSCALL, tid, 0, deliver)
            tid, status = os.waitpid(-1, WALL)
            self.threads.add(tid)
            deliver = 0
            if os.WIFEXITED(status) or os.WIFSIGNALED(status):
                if tid == pid:
                    self.status = os.WEXITSTATUS(status) if os.WIFEXITED(status) else -os.WTERMSIG(status)
                    return
                tid, status = os.waitpid(-1, WALL)  # a thread ended: wait for another one
                if os.WIFEXITED(status) or os.WIFSIGNALED(status):
                    self.status = os.WEXITSTATUS(status) if os.WIFEXITED(status) else -os.WTERMSIG(status)
                    return
            sig = os.WSTOPSIG(status)
            if sig == signal.SIGTRAP | 0x80:  # a system call: did it make memory executable?
                now = generated_regions(tid)
                if now != regions:
                    regions = now
                    self.mapped |= bool(now)
                    self.writable |= any(w for _, _, w in now)
                    stepping, outside = bool(now) and total < self.max_steps, 0
            elif sig == signal.SIGTRAP and status >> 16 == 0:
                if not stepping:
                    continue
                pc = program_counter(tid)
                total += 1
                if any(start <= pc < end for start, end, _ in regions):
                    self.steps += 1
                    outside = 0
                else:
                    if outside == 0 and self.steps:
                        self.misaligned |= misaligned_call(tid, regions)
                    outside += 1
                if total >= self.max_steps or outside > self.PATIENCE:
                    stepping = False
            elif sig not in (signal.SIGTRAP, signal.SIGSTOP):
                deliver = sig


def reap(pid, tids):
    """Kills a process and collects its traced threads: the process itself only
    finishes once each of them has been waited for."""
    try:
        os.kill(pid, signal.SIGKILL)
    except OSError:
        return
    for tid in [t for t in tids if t != pid] + [pid]:
        try:
            while True:
                _, status = os.waitpid(tid, WALL)
                if os.WIFEXITED(status) or os.WIFSIGNALED(status):
                    break
        except OSError:
            pass


class Samples:
    def __init__(self):
        self.inside = self.total = 0
        self.mapped = self.writable = self.finished = False


def _busiest_thread(pid):
    best = (-1, pid)
    for tid in os.listdir(f"/proc/{pid}/task"):
        with open(f"/proc/{pid}/task/{tid}/stat") as f:
            fields = f.read().rsplit(")", 1)[1].split()
        best = max(best, (int(fields[11]) + int(fields[12]), int(tid)))
    return best[1]


def sample(cmd, cwd=None, count=40, patience=6):
    """Starts a long-running program, waits for generated code to appear, looks at
    its program counter `count` times, then kills it."""
    result = Samples()
    child = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pid = child.pid
    seized = set()
    try:
        deadline = time.monotonic() + patience
        while not generated_regions(pid):
            if child.poll() is not None:
                result.finished = True
                return result
            if time.monotonic() > deadline:
                return result
            time.sleep(0.005)
        result.mapped = True
        time.sleep(0.06)  # let it settle in (and accumulate CPU time)
        for _ in range(count):
            time.sleep(0.002)
            try:
                tid = _busiest_thread(pid)
            except OSError:
                break
            if tid not in seized:
                if ptrace(SEIZE, tid) != 0:
                    break
                seized.add(tid)
            if ptrace(INTERRUPT, tid) != 0:
                break
            _, status = os.waitpid(tid, WALL)
            if not os.WIFSTOPPED(status):
                result.finished = True
                child.returncode = 0
                break
            pc = program_counter(tid)
            regions = generated_regions(pid)
            result.total += 1
            result.inside += any(start <= pc < end for start, end, _ in regions)
            result.writable |= any(w for _, _, w in regions)
            ptrace(CONT, tid)
        return result
    finally:
        if child.returncode is None:
            reap(pid, seized)
            child.returncode = -9
