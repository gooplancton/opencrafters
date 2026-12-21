#!/usr/bin/env python3
"""Tester for "Build your own FAST decoder".

Implements the CodeCrafters tester protocol: reads CODECRAFTERS_REPOSITORY_DIR
and CODECRAFTERS_TEST_CASES_JSON, runs the listed stages in order, stops at the
first failure and exits non-zero if any stage failed.

Every run generates new random captures. They're written to
$TMPDIR/opencrafters-fast-decoder/<stage>/ so you can inspect them (for
example with Wireshark) after a failure.
"""

import json
import os
import random
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastgen import ALL_KINDS, Encoder, Features, make_templates, pmap_string, render_xml  # noqa: E402
from netgen import CaptureBuilder, ip_str, mac_str  # noqa: E402

YELLOW, BLUE, GREEN, RED, RESET = "\033[33m", "\033[94m", "\033[92m", "\033[91m", "\033[0m"
TIMEOUT = 10
MAX_LOGGED_LINES = 40


class TestFailed(Exception):
    pass


class Logger:
    def __init__(self, prefix):
        self.prefix = prefix

    def _log(self, color, msg):
        for line in str(msg).split("\n"):
            print(f"{YELLOW}[{self.prefix}]{RESET} {color}{line}{RESET if color else ''}", flush=True)

    def info(self, msg):
        self._log(BLUE, msg)

    def success(self, msg):
        self._log(GREEN, msg)

    def error(self, msg):
        self._log(RED, msg)

    def plain(self, msg):
        self._log("", msg)


class Harness:
    def __init__(self, log, repo_dir, stage_slug, rng):
        self.log = log
        self.repo_dir = repo_dir
        self.rng = rng
        self.workdir = os.path.join(tempfile.gettempdir(), "opencrafters-fast-decoder", stage_slug)
        shutil.rmtree(self.workdir, ignore_errors=True)
        os.makedirs(self.workdir)
        self.case = 0

    def write(self, name, data):
        path = os.path.join(self.workdir, name)
        with open(path, "wb" if isinstance(data, bytes) else "w") as f:
            f.write(data)
        return path

    def run(self, *args):
        self.log.plain("$ ./your_program.sh " + " ".join(args))
        try:
            proc = subprocess.run(
                ["./your_program.sh", *args], cwd=self.repo_dir, capture_output=True, timeout=TIMEOUT
            )
        except subprocess.TimeoutExpired:
            raise TestFailed(f"Your program didn't finish within {TIMEOUT} seconds")
        stdout = proc.stdout.decode("utf-8", "replace")
        stderr = proc.stderr.decode("utf-8", "replace")
        logged = (stdout + stderr).splitlines()
        for line in logged[:MAX_LOGGED_LINES]:
            print(f"{YELLOW}[your_program]{RESET} {line}", flush=True)
        if len(logged) > MAX_LOGGED_LINES:
            print(f"{YELLOW}[your_program]{RESET} ... ({len(logged) - MAX_LOGGED_LINES} more lines)", flush=True)
        return proc.returncode, stdout

    def expect_lines(self, args, expected, what="lines"):
        code, stdout = self.run(*args)
        if code != 0:
            raise TestFailed(f"Expected exit code 0, got {code}")
        actual = [line.rstrip("\r") for line in stdout.split("\n")]
        while actual and actual[-1] == "":
            actual.pop()
        for i, want in enumerate(expected):
            if i >= len(actual):
                raise TestFailed(f"Expected {len(expected)} {what}, got {len(actual)}. Missing line {i + 1}:\n  {want}")
            if actual[i] != want:
                raise TestFailed(f"Line {i + 1} is wrong.\nExpected: {want!r}\nReceived: {actual[i]!r}")
        if len(actual) > len(expected):
            raise TestFailed(f"Expected {len(expected)} {what}, got {len(actual)}. Unexpected line {len(expected) + 1}:\n  {actual[len(expected)]}")
        self.log.success(f"✓ All {len(expected)} {what} match")

    def expect_failure(self, args):
        code, _ = self.run(*args)
        if code == 0:
            raise TestFailed("Expected a non-zero exit code, got 0")
        self.log.success(f"✓ Received exit code {code}")


# ---------------------------------------------------------------- captures


def random_payload(rng):
    return bytes(rng.getrandbits(8) for _ in range(rng.choice([1, 3, 6, 12, rng.randint(13, 80)])))


def network_capture(rng, *, vlan=False, options=False, noise=True, variants=True, packets=None):
    cap = CaptureBuilder(rng, big_endian=variants and rng.random() < 0.4, nanos=variants and rng.random() < 0.4)
    for _ in range(packets or rng.randint(4, 9)):
        tag = rng.choice([None, None, rng.randint(1, 4094)]) if vlan else None
        if noise and rng.random() < 0.3:
            cap.add_noise(vlan=tag)
        else:
            cap.add_udp(random_payload(rng), vlan=tag, options=options and rng.random() < 0.4)
    return cap


def feed_capture(rng, features: Features):
    """A capture of FAST feed packets (plus noise) and the templates used."""
    templates = make_templates(rng, features)
    cap = CaptureBuilder(rng, big_endian=rng.random() < 0.3, nanos=rng.random() < 0.3)
    seq = rng.randint(1, 500_000)
    for _ in range(rng.randint(4, 8)):
        if rng.random() < 0.25:
            cap.add_noise(vlan=rng.choice([None, 42]))
        encoder = Encoder(rng)
        payload, messages, template = bytearray(seq.to_bytes(4, "big")), [], None
        for _ in range(rng.randint(1, 4) if features.multi else 1):
            if template is None or rng.random() < 0.5:
                template = rng.choice(templates)
            data, pmap, fields = encoder.message(template)
            payload += data
            messages.append((template.id, pmap, fields))
        cap.add_udp(bytes(payload), vlan=rng.choice([None, None, 100]), options=rng.random() < 0.2, seq=seq, messages=messages)
        seq += 1 if rng.random() < 0.8 else rng.choice([0, 2, 3, 7])
    return cap, templates


def ts(pkt, nanos):
    return f"{pkt.ts_sec}.{pkt.ts_frac:0{9 if nanos else 6}d}"


def udp_packets(cap):
    return [p for p in cap.packets if p.udp_payload is not None]


# ---------------------------------------------------------------- stages


def test_hd1(h):
    for big_endian in (False, True):
        cap = CaptureBuilder(h.rng, big_endian=big_endian, snaplen=h.rng.choice([65535, 262144, 1500]))
        cap.add_udp(random_payload(h.rng))
        path = h.write(f"capture-{'be' if big_endian else 'le'}.pcap", cap.to_bytes())
        h.log.info(f"Testing a {'big' if big_endian else 'little'}-endian capture")
        h.expect_lines(["header", path], [
            f"byte order: {'big' if big_endian else 'little'}-endian",
            "version: 2.4",
            f"snaplen: {cap.snaplen}",
            "link type: 1",
        ])
    h.log.info("Testing a file that isn't a pcap capture")
    h.expect_failure(["header", h.write("not-a-capture.pcap", b"GIF89a" + bytes(h.rng.getrandbits(8) for _ in range(40)))])


def test_rc2(h):
    for big_endian, snaplen in ((False, 65535), (True, 65535), (h.rng.random() < 0.5, 64)):
        cap2 = CaptureBuilder(h.rng, big_endian=big_endian, snaplen=snaplen)
        for _ in range(h.rng.randint(3, 8)):
            cap2.add_udp(bytes(h.rng.getrandbits(8) for _ in range(h.rng.randint(1, 120))))
        path = h.write("capture.pcap", cap2.to_bytes())
        h.log.info(f"Testing a {'big' if big_endian else 'little'}-endian capture with {len(cap2.packets)} packets, snaplen {snaplen}")
        h.expect_lines(["packets", path], [f"#{p.index} ts={ts(p, False)} caplen={p.caplen} len={p.length}" for p in cap2.packets], "packets")


def test_ns3(h):
    for big_endian in (False, True):
        cap = CaptureBuilder(h.rng, big_endian=big_endian, nanos=True)
        for _ in range(h.rng.randint(3, 6)):
            cap.add_udp(random_payload(h.rng))
        path = h.write("capture.pcap", cap.to_bytes())
        h.log.info(f"Testing a {'big' if big_endian else 'little'}-endian capture with nanosecond timestamps")
        h.expect_lines(["packets", path], [f"#{p.index} ts={ts(p, True)} caplen={p.caplen} len={p.length}" for p in cap.packets], "packets")
    cap = network_capture(h.rng)
    h.log.info("Testing a capture with microsecond timestamps")
    h.expect_lines(["packets", h.write("capture-us.pcap", cap.to_bytes())],
                   [f"#{p.index} ts={ts(p, cap.nanos)} caplen={p.caplen} len={p.length}" for p in cap.packets], "packets")


def frame_line(p):
    vlan = f" vlan={p.vlan}" if p.vlan is not None else ""
    return f"#{p.index} {mac_str(p.src_mac)} -> {mac_str(p.dst_mac)}{vlan} type=0x{p.ethertype:04x}"


def test_eh4(h):
    for _ in range(2):
        cap = network_capture(h.rng)
        h.log.info(f"Testing a capture with {len(cap.packets)} frames")
        h.expect_lines(["frames", h.write("capture.pcap", cap.to_bytes())], [frame_line(p) for p in cap.packets], "frames")


def test_vl5(h):
    for _ in range(2):
        cap = network_capture(h.rng, vlan=True)
        tagged = sum(p.vlan is not None for p in cap.packets)
        h.log.info(f"Testing a capture with {len(cap.packets)} frames ({tagged} VLAN-tagged)")
        h.expect_lines(["frames", h.write("capture.pcap", cap.to_bytes())], [frame_line(p) for p in cap.packets], "frames")


def test_ip6(h):
    for _ in range(2):
        cap = network_capture(h.rng, vlan=True, options=True)
        ipv4 = [p for p in cap.packets if p.ip_src is not None and p.ethertype == 0x0800]
        h.log.info(f"Testing a capture with {len(cap.packets)} frames ({len(ipv4)} IPv4)")
        h.expect_lines(["ip", h.write("capture.pcap", cap.to_bytes())],
                       [f"#{p.index} {ip_str(p.ip_src)} -> {ip_str(p.ip_dst)} proto={p.proto} ttl={p.ttl} len={p.ip_total_length}" for p in ipv4],
                       "IPv4 packets")


def udp_line(p):
    return f"#{p.index} {ip_str(p.ip_src)}:{p.sport} -> {ip_str(p.ip_dst)}:{p.dport} len={len(p.udp_payload)} data={p.udp_payload.hex()}"


def test_ud7(h):
    for _ in range(2):
        cap = network_capture(h.rng, vlan=True, options=True)
        h.log.info(f"Testing a capture with {len(cap.packets)} frames ({len(udp_packets(cap))} UDP)")
        h.expect_lines(["udp", h.write("capture.pcap", cap.to_bytes())], [udp_line(p) for p in udp_packets(cap)], "UDP datagrams")


FULL = Features(kinds=ALL_KINDS, optional=True, ops=("constant", "default", "copy", "increment", "delta"), multi=True, sequences=True, seq_pmap=True)


def test_sn8(h):
    for _ in range(2):
        cap, _ = feed_capture(h.rng, FULL)
        expected, prev = [], None
        for p in udp_packets(cap):
            if prev is not None and p.seq != prev + 1:
                expected.append(f"gap: expected {prev + 1}, got {p.seq}")
            expected.append(f"#{p.index} seq={p.seq}")
            prev = p.seq
        h.log.info(f"Testing a capture with {len(udp_packets(cap))} feed packets")
        h.expect_lines(["seq", h.write("capture.pcap", cap.to_bytes())], expected)


def test_pm9(h):
    for _ in range(2):
        cap, _ = feed_capture(h.rng, FULL)
        h.log.info(f"Testing a capture with {len(udp_packets(cap))} feed packets")
        h.expect_lines(["pmap", h.write("capture.pcap", cap.to_bytes())],
                       [f"#{p.index} seq={p.seq} pmap={pmap_string(p.messages[0][1])}" for p in udp_packets(cap)], "packets")


def test_ti1(h):
    for _ in range(2):
        cap, _ = feed_capture(h.rng, FULL)
        h.log.info(f"Testing a capture with {len(udp_packets(cap))} feed packets")
        h.expect_lines(["template", h.write("capture.pcap", cap.to_bytes())],
                       [f"#{p.index} seq={p.seq} template={p.messages[0][0]}" for p in udp_packets(cap)], "packets")


def test_tx2(h):
    for _ in range(2):
        templates = make_templates(h.rng, Features(kinds=ALL_KINDS, optional=True))
        path = h.write("templates.xml", render_xml(templates, h.rng))
        h.log.info(f"Testing a file with {len(templates)} templates")
        h.expect_lines(["templates", path], [line for t in templates for line in t.summary()])


def decode_test(features: Features, rounds=2):
    def test(h):
        for _ in range(rounds):
            cap, templates = feed_capture(h.rng, features)
            xml = h.write("templates.xml", render_xml(templates, h.rng))
            expected = []
            for p in udp_packets(cap):
                for k, (tid, _, fields) in enumerate(p.messages, 1):
                    expected.append(f"#{p.index}.{k} template={tid} " + "|".join(f"{tag}={value}" for tag, value in fields))
            h.log.info(f"Testing a capture with {len(expected)} messages in {len(udp_packets(cap))} packets")
            h.expect_lines(["decode", xml, h.write("capture.pcap", cap.to_bytes())], expected, "messages")
    return test


INTS_AND_STRINGS = ("uInt32", "int32", "uInt64", "int64", "string")

STAGES = {
    "hd1": test_hd1,
    "rc2": test_rc2,
    "ns3": test_ns3,
    "eh4": test_eh4,
    "vl5": test_vl5,
    "ip6": test_ip6,
    "ud7": test_ud7,
    "sn8": test_sn8,
    "pm9": test_pm9,
    "ti1": test_ti1,
    "tx2": test_tx2,
    "in3": decode_test(Features(kinds=INTS_AND_STRINGS)),
    "nu4": decode_test(Features(kinds=INTS_AND_STRINGS, optional=True)),
    "dc5": decode_test(Features(kinds=ALL_KINDS, optional=True)),
    "mm6": decode_test(Features(kinds=ALL_KINDS, optional=True, multi=True)),
    "co7": decode_test(Features(kinds=ALL_KINDS, optional=True, multi=True, ops=("constant", "default"))),
    "cp8": decode_test(Features(kinds=ALL_KINDS, optional=True, multi=True, ops=("constant", "default", "copy"))),
    "ic9": decode_test(Features(kinds=ALL_KINDS, optional=True, multi=True, ops=("constant", "default", "copy", "increment"))),
    "dt1": decode_test(Features(kinds=ALL_KINDS, optional=True, multi=True, ops=("constant", "default", "copy", "increment", "delta"))),
    "sq2": decode_test(Features(kinds=ALL_KINDS, optional=True, multi=True, ops=("constant", "default", "copy", "increment", "delta"), sequences=True)),
    "sp3": decode_test(FULL),
}


def main():
    repo_dir = os.environ.get("CODECRAFTERS_REPOSITORY_DIR")
    cases = json.loads(os.environ.get("CODECRAFTERS_TEST_CASES_JSON", "[]"))
    if not repo_dir or not cases:
        print("CODECRAFTERS_REPOSITORY_DIR and CODECRAFTERS_TEST_CASES_JSON must be set", file=sys.stderr)
        return 1
    seed = os.environ.get("OPENCRAFTERS_SEED")
    rng = random.Random(int(seed) if seed else None)

    for i, case in enumerate(cases):
        if i:
            print(flush=True)
        log = Logger(case["tester_log_prefix"])
        log.info(f"Running tests for {case['title']}")
        test = STAGES.get(case["slug"])
        if test is None:
            log.error(f'This tester doesn\'t know about stage "{case["slug"]}"')
            log.error("Test failed")
            return 1
        harness = Harness(log, repo_dir, case["slug"], rng)
        try:
            test(harness)
        except TestFailed as e:
            log.error(str(e))
            log.error(f"The test files are in {harness.workdir}")
            log.error("Test failed")
            return 1
        log.success("Test passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
