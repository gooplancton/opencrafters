//! Starts a program, and stops its threads to take samples.

use crate::process::{Frame, Process, Registers};
use std::collections::BTreeMap;
use std::ffi::CString;
use std::fs;
use std::io;
use std::mem;
use std::ptr;
use std::time::{Duration, Instant};

pub struct Options {
    pub interval: Duration,
    /// When to take the first sample.
    pub first: Duration,
    /// Only one sample, of the main thread.
    pub once: bool,
    /// Also sample threads that wait.
    pub wall: bool,
    pub max_frames: usize,
}

/// Receives the frames, the innermost one first, and the system call that the thread waits in.
pub type OnSample<'a> = &'a mut dyn FnMut(&[Frame], Option<i64>);

struct Tracer {
    process: Process,
    /// All threads, with the last system call they waited in.
    threads: BTreeMap<i32, Option<i64>>,
    status: Option<i32>, // when the program has ended
}

fn ptrace(request: libc::c_uint, tid: i32, address: usize, data: usize) -> bool {
    unsafe { libc::ptrace(request, tid, address, data) >= 0 }
}

fn has_ended(status: i32) -> bool {
    libc::WIFEXITED(status) || libc::WIFSIGNALED(status)
}

fn read_registers(tid: i32) -> Option<Registers> {
    let mut u: libc::user_regs_struct = unsafe { mem::zeroed() };
    let mut io = libc::iovec { iov_base: (&raw mut u).cast(), iov_len: mem::size_of_val(&u) };
    const NT_PRSTATUS: usize = 1;
    if !ptrace(libc::PTRACE_GETREGSET, tid, NT_PRSTATUS, &raw mut io as usize) {
        return None;
    }
    #[cfg(target_arch = "x86_64")]
    return Some(Registers { pc: u.rip, sp: u.rsp, fp: u.rbp, lr: 0 });
    #[cfg(target_arch = "aarch64")]
    return Some(Registers { pc: u.pc, sp: u.sp, fp: u.regs[29], lr: u.regs[30] });
}

impl Tracer {
    /// Starts the program. The child waits until we're attached, before it turns into it.
    fn start(command: &[String]) -> io::Result<Tracer> {
        let arguments: Vec<CString> = command.iter().map(|a| CString::new(a.as_str())).collect::<Result<_, _>>()?;
        let mut pointers: Vec<*const libc::c_char> = arguments.iter().map(|a| a.as_ptr()).collect();
        pointers.push(ptr::null());
        let (mut go, mut failed) = ([0; 2], [0; 2]);
        unsafe {
            if libc::pipe2(go.as_mut_ptr(), libc::O_CLOEXEC) < 0 || libc::pipe2(failed.as_mut_ptr(), libc::O_CLOEXEC) < 0 {
                return Err(io::Error::last_os_error());
            }
            let pid = libc::fork();
            if pid == 0 {
                let mut byte = 0u8;
                libc::close(go[1]);
                libc::sigprocmask(libc::SIG_UNBLOCK, &child_signal(), ptr::null_mut());
                libc::signal(libc::SIGPIPE, libc::SIG_DFL); // Rust programs ignore it
                if libc::read(go[0], (&raw mut byte).cast(), 1) == 1 {
                    libc::execvp(pointers[0], pointers.as_ptr());
                }
                let error = *libc::__errno_location();
                libc::write(failed[1], (&raw const error).cast(), 4);
                libc::_exit(127);
            }
            libc::close(go[0]);
            libc::close(failed[1]);
            let options = libc::PTRACE_O_TRACECLONE | libc::PTRACE_O_EXITKILL;
            if pid < 0 || !ptrace(libc::PTRACE_SEIZE, pid, 0, options as usize) {
                return Err(io::Error::last_os_error());
            }
            libc::write(go[1], [1u8].as_ptr().cast(), 1);
            let mut error = 0i32;
            let n = libc::read(failed[0], (&raw mut error).cast(), 4); // 0 bytes after a successful exec
            libc::close(go[1]);
            libc::close(failed[0]);
            if n > 0 {
                return Err(io::Error::from_raw_os_error(error));
            }
            Ok(Tracer { process: Process::new(pid), threads: BTreeMap::from([(pid, None)]), status: None })
        }
    }

    /// Handles anything that happened to a thread, and lets it continue. Returns
    /// true if it stopped because of PTRACE_INTERRUPT: then it stays stopped.
    fn handle(&mut self, tid: i32, status: i32, interrupted: bool) -> bool {
        if has_ended(status) {
            self.threads.remove(&tid);
            if tid == self.process.pid {
                self.status = Some(status);
            }
            return false;
        }
        let (event, signal) = (status >> 16, libc::WSTOPSIG(status));
        if event == libc::PTRACE_EVENT_STOP && signal == libc::SIGTRAP {
            if interrupted {
                return true;
            }
            self.threads.entry(tid).or_default(); // a new thread starts like this
            ptrace(libc::PTRACE_CONT, tid, 0, 0);
        } else if event == libc::PTRACE_EVENT_STOP {
            ptrace(libc::PTRACE_LISTEN, tid, 0, 0); // stopped by SIGSTOP or Ctrl-Z, until SIGCONT
        } else {
            // It created a thread, or it gets a signal, which we pass on.
            ptrace(libc::PTRACE_CONT, tid, 0, if event == 0 { signal as usize } else { 0 });
        }
        false
    }

    fn handle_all(&mut self) {
        let mut status = 0;
        while self.status.is_none() {
            let tid = unsafe { libc::waitpid(-1, &mut status, libc::__WALL | libc::WNOHANG) };
            if tid <= 0 {
                break;
            }
            self.handle(tid, status, false);
        }
    }

    /// The state of a thread: R(unning), S(leeping), ... None if it's gone.
    fn state(&self, tid: i32) -> Option<char> {
        let text = fs::read(format!("/proc/{}/task/{tid}/stat", self.process.pid)).ok()?;
        let name_end = text.iter().rposition(|&b| b == b')')?; // the name can contain anything
        text.get(name_end + 2).map(|&b| b as char)
    }

    /// The system call that a thread waits in.
    fn syscall(&mut self, tid: i32) -> Option<i64> {
        let text = fs::read_to_string(format!("/proc/{}/task/{tid}/syscall", self.process.pid)).ok()?;
        let number = text.split_whitespace().next()?.parse().ok()?;
        let last = self.threads.get_mut(&tid)?;
        // After an interruption, the kernel continues some calls (such as nanosleep)
        // with this one. It's still the same call for the program.
        match number {
            libc::SYS_restart_syscall => *last,
            0.. => {
                *last = Some(number);
                *last
            }
            _ => None, // in the program's own code
        }
    }

    fn sample(&mut self, tid: i32, options: &Options, on_sample: OnSample) {
        let state = self.state(tid);
        let syscall = match state {
            None | Some('Z' | 'X') => return, // it ended
            Some('R') => None,
            // Don't disturb a thread that waits: some system calls would fail with EINTR.
            _ if !options.wall && !options.once => return,
            _ => self.syscall(tid),
        };
        if !ptrace(libc::PTRACE_INTERRUPT, tid, 0, 0) {
            return;
        }
        // Wait for any thread, not just this one. If the process is exiting, its main
        // thread only ends after we've been told about the end of all others.
        let mut status = 0;
        while self.status.is_none() {
            let who = unsafe { libc::waitpid(-1, &mut status, libc::__WALL) };
            if who <= 0 {
                return;
            }
            let stopped = self.handle(who, status, who == tid);
            if who != tid {
                continue;
            }
            // If it stopped for another reason, handle() let it continue. That stop
            // also cancelled the interruption, so don't wait for a second one.
            if stopped {
                // It may have started to wait after we read its state. Remember the call:
                // the next time we look, it could be restart_syscall already.
                if options.wall && state == Some('R') {
                    self.syscall(tid);
                }
                if let Some(regs) = read_registers(tid) {
                    on_sample(&self.process.unwind(regs, options.max_frames), syscall);
                }
                ptrace(libc::PTRACE_CONT, tid, 0, 0);
            }
            return;
        }
    }
}

fn child_signal() -> libc::sigset_t {
    unsafe {
        let mut set = mem::zeroed();
        libc::sigemptyset(&mut set);
        libc::sigaddset(&mut set, libc::SIGCHLD);
        set
    }
}

/// Between half and one and a half. A program that repeats something in step
/// with a regular timer would always be sampled at the same place.
fn jitter() -> f64 {
    0.5 + unsafe { libc::drand48() }
}

/// Runs a program, and returns its exit code.
pub fn run(command: &[String], options: &Options, on_sample: OnSample) -> i32 {
    unsafe {
        libc::srand48(libc::time(ptr::null_mut()) ^ libc::getpid() as i64);
        libc::sigprocmask(libc::SIG_BLOCK, &child_signal(), ptr::null_mut()); // for sigtimedwait
    }
    let mut tracer = match Tracer::start(command) {
        Ok(tracer) => tracer,
        Err(error) => {
            eprintln!("{}: {error}", command[0]);
            return 127;
        }
    };
    let mut next = Instant::now() + options.first;
    let mut done = false;
    loop {
        tracer.handle_all();
        if let Some(status) = tracer.status {
            return if libc::WIFSIGNALED(status) { 128 + libc::WTERMSIG(status) } else { libc::WEXITSTATUS(status) };
        }
        let wait = if done { Duration::from_secs(1) } else { next.saturating_duration_since(Instant::now()) };
        if !wait.is_zero() {
            // Wakes up early when something happens to a thread.
            let timeout = libc::timespec { tv_sec: wait.as_secs() as i64, tv_nsec: wait.subsec_nanos() as i64 };
            unsafe { libc::sigtimedwait(&child_signal(), ptr::null_mut(), &timeout) };
            continue;
        }
        if options.once {
            tracer.sample(tracer.process.pid, options, on_sample);
            done = true;
            continue;
        }
        for tid in tracer.threads.keys().copied().collect::<Vec<_>>() {
            if tracer.status.is_none() {
                tracer.sample(tid, options, on_sample);
            }
        }
        let pause = options.interval.mul_f64(jitter());
        next += pause;
        if next < Instant::now() {
            next = Instant::now() + pause; // too slow: skip samples, instead of taking many at once
        }
    }
}
