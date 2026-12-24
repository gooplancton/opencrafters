#!/usr/bin/env python3
"""Tester for "Build your own HTTPS server".

Implements the CodeCrafters tester protocol: reads CODECRAFTERS_REPOSITORY_DIR
and CODECRAFTERS_TEST_CASES_JSON, runs the listed stages in order, stops at the
first failure and exits non-zero if any stage failed.

The tester plays the client with its own TLS implementation (client.py), so it
can check every step of the handshake. The last stage also uses real clients.
Certificates and keys are new on every run, and are written to
$TMPDIR/opencrafters-https-server/. Set OPENCRAFTERS_SEED to repeat a run (the
server's own random numbers still change).
"""

import json
import os
import random
import shlex
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import x509  # noqa: E402
from client import ALERT, HANDSHAKE, P256, X25519, Client, Hello  # noqa: E402
from primitives import expand_label  # noqa: E402
from report import RESET, YELLOW, Logger, TestFailed, compare, write  # noqa: E402


class Harness:
    def __init__(self, log, repo_dir, rng):
        self.log, self.repo_dir, self.rng = log, repo_dir, rng
        self.pause = time.sleep
        self.process = None
        self.workdir = os.path.join(tempfile.gettempdir(), "opencrafters-https-server")
        shutil.rmtree(self.workdir, ignore_errors=True)
        os.makedirs(self.workdir)
        self.keylog_path = self.path("keylog.txt")

    def path(self, name):
        return os.path.join(self.workdir, name)

    def write(self, name, text):
        with open(self.path(name), "w") as f:
            f.write(text)
        return self.path(name)

    def start(self):
        """Starts the server with new certificates."""
        self.root = x509.Certificate(self.rng, "OpenCrafters Test Root")
        intermediate = x509.Certificate(self.rng, "OpenCrafters Test Intermediate", self.root)
        leaf = x509.Certificate(self.rng, "localhost", intermediate, dns_name="localhost")
        self.chain = [leaf, intermediate]
        self.root_path = self.write("root.pem", self.root.pem)
        cert = self.write("cert.pem", leaf.pem + intermediate.pem)
        key = self.write("key.pem", leaf.key_pem())
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        command = ["./your_program.sh", "--port", str(self.port), "--cert", cert, "--key", key]
        self.log.plain(f"$ SSLKEYLOGFILE={self.keylog_path} {' '.join(command)}")
        self.process = subprocess.Popen(command, cwd=self.repo_dir, env={**os.environ, "SSLKEYLOGFILE": self.keylog_path},
                                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        self.output = threading.Thread(target=self._forward_output, daemon=True)
        self.output.start()
        deadline = time.monotonic() + 15
        while True:
            self.check_alive()
            try:
                socket.create_connection(("127.0.0.1", self.port), timeout=1).close()
                return
            except OSError:
                if time.monotonic() > deadline:
                    raise TestFailed(f"Your server didn't accept connections on port {self.port} within 15 seconds") from None
                time.sleep(0.05)

    def _forward_output(self):
        for i, line in enumerate(self.process.stdout):
            if i < 200:
                write(f"{YELLOW}[your_program]{RESET} {line.decode('utf-8', 'replace').rstrip()}")
            elif i == 200:
                write(f"{YELLOW}[your_program]{RESET} ... (more lines)")

    def check_alive(self):
        if self.process.poll() is not None:
            self.output.join(1)
            raise TestFailed(f"Your server stopped with exit code {self.process.returncode}. It must keep running, whatever a client sends")

    def stop(self):
        if self.process:
            try:
                os.killpg(self.process.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
            self.process.wait()
            self.output.join(1)

    def client(self, fragment=False, **options):
        self.check_alive()
        return Client(self, Hello(self.rng, **options), fragment)

    def clients(self):
        """Three connections by clients that have nothing in common."""
        yield self.client()
        yield self.client(session_id=b"")
        yield self.client(post_quantum=True, fragment=True)

    # ------------------------------------------------------------------ key log

    def keylog(self):
        """Returns {client random: {label: secret}}, all in hex."""
        entries = {}
        try:
            with open(self.keylog_path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    parts = line.split()
                    if len(parts) == 3 and line.endswith("\n"):
                        entries.setdefault(parts[1].lower(), {})[parts[0]] = parts[2].lower()
        except FileNotFoundError:
            pass
        return entries

    def expect_secrets(self, client, labels):
        random_hex, deadline = client.hello.random.hex(), time.monotonic() + 3
        while True:
            logged = self.keylog().get(random_hex, {})
            missing = [label for label in labels if label not in logged]
            if not missing:
                break
            if time.monotonic() > deadline:
                try:
                    with open(self.keylog_path, encoding="utf-8", errors="replace") as f:
                        content = f.read()[-1500:].rstrip() or "(empty)"
                except FileNotFoundError:
                    content = "(the file doesn't exist)"
                raise TestFailed(f"Expected a line in the key log file that starts with\n{missing[0]} {random_hex}", f"The key log file:\n{content}")
            time.sleep(0.02)
        wrong = client.why_secret_is_wrong()
        if wrong:
            raise TestFailed("Your secrets don't match the client's", wrong)
        for label in labels:
            self.log.success(f"✓ {label} is correct")


# -------------------------------------------------------------------- the hello


def test_rc1(h):
    h.start()
    for fragment in (False, True):
        with h.client(versions=None, ciphers=(0xC02B, 0xC02F), session_id=b"" if fragment else None, fragment=fragment) as c:
            c.expect_alert(70, "the client only supports TLS 1.2")


def test_ch2(h):
    h.start()

    def refused(code, why, **options):
        h.log.plain(f"A client that {why}:")
        with h.client(**options) as c:
            c.expect_alert(code, f"the client {why}")

    def accepted(what, **options):
        h.log.plain(f"A client that {what}:")
        with h.client(**options) as c:
            c.expect_no_alert()
        h.log.success("✓ Not refused")

    accepted("supports everything you need")
    refused(70, "only supports TLS 1.2", versions=(0x0303,))
    refused(70, "has no supported_versions extension", versions=None)
    refused(40, "doesn't support your cipher suite", ciphers=(0x1302, 0x1303))
    refused(40, "has no key share for X25519", shares=(P256,), groups=(P256,))
    accepted("has no session ID, and sends its ClientHello in pieces", session_id=b"", fragment=True)
    accepted("has a large post-quantum key share too", post_quantum=True, shares=(P256, X25519), ciphers=(0x1303, 0x1302, 0x1301))
    refused(50, "sends a cipher suite list that's longer than the message", broken="ciphers")
    refused(50, "sends an extension that's longer than the message", broken="extension")


def test_sh3(h):
    h.start()
    seen = set()
    for client in h.clients():
        with client as c:
            c.server_hello()
            if c.server_random in seen:
                raise TestFailed("The random in the ServerHello is the same as in an earlier connection")
            if c.server_public in seen:
                raise TestFailed("Your public key is the same as in an earlier connection. Make a new key pair for every connection")
            seen |= {c.server_random, c.server_public}
            h.log.success("✓ The ServerHello is correct")


# --------------------------------------------------------------------- the keys


def test_hk4(h):
    rng = h.rng
    cases = [
        # From the example handshake in RFC 8448
        ("b67b7d690cc16c4e75e54213cb2d37b4e9c912bcded9105d42befd59d391ad38", "key", "", 16),
        ("b67b7d690cc16c4e75e54213cb2d37b4e9c912bcded9105d42befd59d391ad38", "iv", "", 12),
        (rng.randbytes(32).hex(), "s hs traffic", rng.randbytes(32).hex(), 32),
        (rng.randbytes(32).hex(), "finished", "", 32),
        (rng.randbytes(32).hex(), "derived", rng.randbytes(32).hex(), 32),
        (rng.randbytes(32).hex(), "exporter", rng.randbytes(rng.randint(1, 40)).hex(), rng.randint(1, 31)),
    ]
    for secret, label, context, length in cases:
        command = ["./your_program.sh", "expand-label", secret, label, context, str(length)]
        h.log.plain("$ " + shlex.join(command))
        try:
            result = subprocess.run(command, cwd=h.repo_dir, capture_output=True, timeout=10)
        except subprocess.TimeoutExpired:
            raise TestFailed("Your program didn't finish within 10 seconds") from None
        for line in (result.stdout + result.stderr).decode("utf-8", "replace").splitlines()[:30]:
            write(f"{YELLOW}[your_program]{RESET} {line}")
        if result.returncode:
            raise TestFailed(f"Expected exit code 0, got {result.returncode}")
        received = result.stdout.decode("utf-8", "replace").strip()
        raw = [bytes.fromhex(secret), label, bytes.fromhex(context), length]
        want = expand_label(*raw).hex()
        if received != want:
            why = ""
            if received == expand_label(*raw, prefix=b"").hex():
                why = '\nThe "tls13 " prefix of the label is missing.'
            elif context and received == expand_label(raw[0], label, b"", length).hex():
                why = "\nThe context wasn't used."
            raise TestFailed("Wrong output", compare(want, received) + why)
        h.log.success(f"✓ {received}")


def test_hs5(h):
    h.start()
    for client in h.clients():
        with client as c:
            c.server_hello()
            h.expect_secrets(c, ["CLIENT_HANDSHAKE_TRAFFIC_SECRET", "SERVER_HANDSHAKE_TRAFFIC_SECRET"])
    if len(h.keylog()) < 3:
        raise TestFailed("The key log file only has the last connection in it. Add lines to the file instead of overwriting it")


# ------------------------------------------------------------ the server's flight


def test_ee6(h):
    h.start()
    for client in h.clients():
        with client as c:
            c.server_hello()
            c.encrypted_extensions()
            h.log.success("✓ Decrypted the EncryptedExtensions")


def test_ct7(h):
    h.start()
    for client in h.clients():
        with client as c:
            c.server_hello()
            c.encrypted_extensions()
            c.certificate(h.chain)
            h.log.success("✓ The Certificate message has both certificates")


def test_cv8(h):
    h.start()
    for client in h.clients():
        with client as c:
            c.server_hello()
            c.encrypted_extensions()
            c.certificate(h.chain)
            c.certificate_verify(h.chain[0])
            h.log.success("✓ The signature is valid")


def test_sf9(h):
    h.start()
    for client in h.clients():
        with client as c:
            c.server_flight()
            h.log.success("✓ The verify data in the Finished message is correct")


# ------------------------------------------------------------- application data


def test_ap1(h):
    h.start()
    for client in h.clients():
        with client as c:
            c.server_flight()
            h.expect_secrets(c, ["CLIENT_TRAFFIC_SECRET_0", "SERVER_TRAFFIC_SECRET_0"])


def test_cf2(h):
    h.start()
    for client in h.clients():
        with client as c:
            c.connect()
            c.expect_no_alert()
            h.log.success("✓ The handshake is complete")
    with h.client() as c:
        c.server_flight()
        c.finished(wrong=True)
        c.expect_alert(51, "the verify data is wrong")
    with h.client(session_id=b"") as c:
        c.server_flight()
        c.finished(tamper=True)
        c.expect_alert(20, "the record was changed on the way")


def word(rng):
    return "".join(rng.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(rng.randint(4, 12)))


def pattern(count):
    return bytes((i * 31 + (i >> 8)) & 255 for i in range(count))


def test_ht3(h):
    h.start()
    for client in h.clients():
        with client as c:
            c.connect()
            c.get("/", b"Hello, world!\n")
    with h.client() as c:
        c.connect()
        for _ in range(3):
            text = word(h.rng)
            c.get(f"/echo/{text}", text.encode())
        c.get("/" + word(h.rng) + ".html", b"Not found\n", "404 Not Found")


def test_cn4(h):
    h.start()
    h.log.plain("The client asks the HTTP server to close the connection:")
    with h.client() as c:
        c.connect()
        text = word(h.rng)
        c.get(f"/echo/{text}", text.encode(), headers="Connection: close\r\n")
        c.expect_alert(0, "nothing else will follow")
    h.log.plain("The client closes the connection:")
    with h.client() as c:
        c.connect()
        c.get("/", b"Hello, world!\n")
        h.log.plain("-> close_notify")
        c.send(c.writing.seal(ALERT, b"\x01\0"))
        c.expect_alert(0, "the client closed its side")
    h.log.plain("Somebody changes a request on the way:")
    with h.client() as c:
        c.connect()
        c.get("/", b"Hello, world!\n")
        h.log.plain("-> GET /echo/tampered, in a tampered record")
        c.write(b"GET /echo/tampered HTTP/1.1\r\n\r\n", tamper=True)
        c.expect_alert(20, "the record was changed on the way")


def test_fr5(h):
    rng = h.rng
    h.start()
    with h.client() as c:
        c.connect()
        for size in (16384, rng.randint(17000, 40000), 100_000):
            c.get(f"/bytes/{size}", pattern(size))
    with h.client() as c:
        c.connect()
        text = word(rng)
        request = f"GET /echo/{text} HTTP/1.1\r\nHost: localhost\r\n\r\n".encode()
        h.log.plain(f"-> GET /echo/{text}, split into {len(request[::3])} records")
        c.send(b"".join(c.writing.seal(23, request[i:i + 3]) for i in range(0, len(request), 3)))
        c.response(f"GET /echo/{text}", text.encode())

        words = [word(rng) for _ in range(3)]
        h.log.plain("-> three requests in one record")
        c.write(b"".join(f"GET /echo/{w} HTTP/1.1\r\nHost: localhost\r\n\r\n".encode() for w in words))
        for w in words:
            c.response(f"GET /echo/{w}", w.encode())

        text, padding = word(rng), rng.randint(20, 300)
        h.log.plain(f"-> an empty record, then a request with {padding} bytes of padding")
        c.write(b"")
        c.get(f"/echo/{text}", text.encode(), padding=padding)

        body = rng.randbytes(rng.randint(50_000, 70_000))
        h.log.plain(f"-> POST /echo with {len(body)} bytes, in large records")
        data = f"POST /echo HTTP/1.1\r\nHost: localhost\r\nContent-Length: {len(body)}\r\n\r\n".encode() + body
        c.send(b"".join(c.writing.seal(23, data[i:i + 16384]) for i in range(0, len(data), 16384)))
        c.response("POST /echo", body)


# ------------------------------------------------------------------ real clients


def run_openssl(h):
    """Uses Python's ssl module, which is a wrapper around OpenSSL."""
    if not ssl.HAS_TLSv1_3:
        h.log.plain(f"Skipped {ssl.OPENSSL_VERSION}: it doesn't support TLS 1.3")
        return False
    context = ssl.create_default_context(cafile=h.root_path)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.set_alpn_protocols(["h2", "http/1.1"])
    h.log.plain(f"Connecting with {ssl.OPENSSL_VERSION}")
    try:
        with socket.create_connection(("127.0.0.1", h.port), timeout=10) as tcp:
            with context.wrap_socket(tcp, server_hostname="localhost", suppress_ragged_eofs=False) as s:
                if s.selected_alpn_protocol() != "http/1.1":
                    raise TestFailed(f"Expected the protocol http/1.1, got {s.selected_alpn_protocol()}")
                s.sendall(b"GET /bytes/50000 HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n")
                data = b""
                while chunk := s.recv(65536):
                    data += chunk
    except (OSError, ssl.SSLError) as e:
        raise TestFailed(f"OpenSSL reported an error: {e}") from None
    if data.partition(b"\r\n\r\n")[2] != pattern(50000):
        raise TestFailed("OpenSSL received a wrong response to GET /bytes/50000")
    h.log.success("✓ OpenSSL accepted your certificate and received 50000 bytes")
    return True


def run_curl(h):
    curl = shutil.which("curl")
    if not curl:
        h.log.plain("Skipped curl: it isn't installed")
        return False
    url = f"https://localhost:{h.port}/"
    command = [curl, "-sS", "-v", "-4", "--noproxy", "*", "--max-time", "10", "--tlsv1.3", "--curves", "X25519", "--cacert", h.root_path]
    h.log.plain(f"$ curl --curves X25519 --cacert {h.root_path} {url}")
    result = subprocess.run([*command, url], capture_output=True, stdin=subprocess.DEVNULL)
    if result.returncode in (2, 4):  # built without TLS 1.3
        h.log.plain("Skipped curl: this version doesn't support TLS 1.3")
        return False
    if result.returncode or result.stdout != b"Hello, world!\n":
        raise TestFailed(f"curl failed with exit code {result.returncode}", result.stderr.decode("utf-8", "replace").strip() + f"\nOutput: {result.stdout[:200]!r}")
    h.log.success("✓ Hello, world!")
    body = h.write("body.txt", "".join(word(h.rng) + "\n" for _ in range(5000))).strip()
    h.log.plain(f"$ curl --curves X25519 --cacert {h.root_path} --data-binary @{body} {url}echo")
    result = subprocess.run([*command, "-H", "Expect:", "--data-binary", f"@{body}", f"{url}echo"], capture_output=True, stdin=subprocess.DEVNULL)
    with open(body, "rb") as f:
        if result.returncode or result.stdout != f.read():
            raise TestFailed(f"curl didn't get its data back (exit code {result.returncode})", result.stderr.decode("utf-8", "replace").strip()[-3000:])
    h.log.success(f"✓ Received the same {len(result.stdout)} bytes")
    return True


def test_rl6(h):
    h.start()
    for offer in (["http/1.1"], ["h2", "http/1.1"], ["spdy/3", "http/1.1", "http/1.0"]):
        h.log.plain(f"A client that offers {', '.join(offer)}:")
        with h.client(alpn=offer) as c:
            c.connect(alpn="http/1.1")
            c.get("/", b"Hello, world!\n")
    h.log.plain("A client that doesn't offer http/1.1:")
    with h.client(alpn=["h2", "http/1.0"]) as c:
        refuse_alpn(c)
    # Two connections that are stuck while others work
    with socket.create_connection(("127.0.0.1", h.port)) as stuck, h.client() as idle:
        stuck.sendall(b"\x16\x03\x01")
        idle.server_flight()
        h.log.plain("Two connections are waiting in the middle of the handshake. Others must still work:")
        tried = [run_openssl(h), run_curl(h)]
        if not any(tried):
            h.log.plain("There's no other TLS 1.3 client here, so your server was only tested with the tester's own client")
        idle.finished()
        idle.get("/", b"Hello, world!\n")


def refuse_alpn(c):
    """The alert may come before the ServerHello, or encrypted after it."""
    first = c.pushed_back = c.need("an alert")
    if first[0] == HANDSHAKE:
        c.server_hello()
    c.expect_alert(120, "you have no protocol in common")


STAGES = {
    "rc1": test_rc1, "ch2": test_ch2, "sh3": test_sh3, "hk4": test_hk4, "hs5": test_hs5, "ee6": test_ee6, "ct7": test_ct7, "cv8": test_cv8,
    "sf9": test_sf9, "ap1": test_ap1, "cf2": test_cf2, "ht3": test_ht3, "cn4": test_cn4, "fr5": test_fr5, "rl6": test_rl6,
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
        harness = Harness(log, repo_dir, rng)
        try:
            test(harness)
            if harness.process:
                harness.check_alive()
        except TestFailed as e:
            if harness.process and harness.process.poll() is None:
                time.sleep(0.1)  # let the server's last messages arrive first
            log.error(str(e))
            if e.details:
                log.plain(e.details)
            log.error("Test failed")
            return 1
        finally:
            harness.stop()
        log.success("Test passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
