#!/usr/bin/env python3
"""Tester for "Build your own FPGA feed handler".

Implements the CodeCrafters tester protocol: reads CODECRAFTERS_REPOSITORY_DIR
and CODECRAFTERS_TEST_CASES_JSON, runs the listed stages in order, stops at
the first failure and exits non-zero if any stage failed.

Every stage simulates one module cycle by cycle (see sim.py). Inputs are
byte streams in the style of a network MAC: one byte per cycle with
in_valid / in_data / in_last.
"""

import json
import os
import random
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sim import Logger, Simulation, TestFailed  # noqa: E402

STREAM_IN = [("rst", 1), ("in_valid", 1), ("in_data", 8), ("in_last", 1)]
STREAM_OUT = [("out_valid", 1), ("out_data", 8), ("out_last", 1)]
MSG = [("msg_valid", 1), ("msg_type", 8), ("symbol", 16), ("price_a", 64), ("qty_a", 32), ("price_b", 64), ("qty_b", 32)]
ORDER = [("order_valid", 1), ("order_side", 8), ("order_symbol", 16), ("order_price", 64), ("order_qty", 32)]

# Ports of every module. Outputs are listed in the order a Spade entity must
# return them (as a struct).
MODULES = {
    "stream_counter": (STREAM_IN, [("packets", 16), ("bytes", 32)]),
    "header_parser": (STREAM_IN, [("hdr_valid", 1), ("ethertype", 16), ("ip_proto", 8), ("dst_port", 16), ("udp_len", 16)]),
    "udp_filter": (STREAM_IN + [("port", 16)], STREAM_OUT),
    "seq_tracker": (STREAM_IN, [("seq_valid", 1), ("seq", 64), ("gap", 1)]),
    "msg_parser": (STREAM_IN, MSG),
    "ref_table": ([("rst", 1), ("wr_en", 1), ("wr_symbol", 8), ("wr_price", 64), ("rd_symbol", 8)], [("rd_price", 64), ("rd_known", 1)]),
    "signal_gen": ([("rst", 1)] + MSG + [("min_edge", 16)], ORDER),
    "feed_handler": (STREAM_IN + [("port", 16), ("min_edge", 16)], ORDER),
    "order_encoder": ([("rst", 1)] + ORDER, STREAM_OUT),
    "tick_to_trade": (STREAM_IN + [("port", 16), ("min_edge", 16)], STREAM_OUT),
}

HEADER_LEN = 42  # Ethernet (14) + IPv4 (20) + UDP (8)


# ---------------------------------------------------------------- frames


def checksum(data):
    total = sum(struct.unpack(f"!{len(data) // 2}H", data))
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return ~total & 0xFFFF


def frame(rng, payload, *, ethertype=0x0800, proto=17, dport=31001, sport=40000):
    """An Ethernet frame (padded to 60 bytes) carrying an IPv4/UDP datagram."""
    eth = bytes([0x01, 0x00, 0x5E, 0x0A, 0x01, 0x02]) + bytes([0x00, 0x1B, 0x21, 0x3A, 0x4F, rng.randint(0, 255)])
    if ethertype != 0x0800:
        body = bytes(rng.getrandbits(8) for _ in range(28))
    else:
        l4 = struct.pack("!HHHH", sport, dport, 8 + len(payload), 0) + payload
        ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(l4), rng.randint(0, 0xFFFF), 0x4000, 64, proto, 0,
                         bytes([10, 0, 0, rng.randint(1, 254)]), bytes([239, 10, 1, 2]))
        ip = ip[:10] + struct.pack("!H", checksum(ip)) + ip[12:]
        body = ip + l4
    out = eth + struct.pack("!H", ethertype) + body
    return out + bytes(max(0, 60 - len(out)))


def reference_msg(symbol, price):
    return b"R" + struct.pack("<Hq", symbol, price)


def quote_msg(symbol, bid_price, bid_qty, ask_price, ask_qty):
    return b"Q" + struct.pack("<HqIqI", symbol, bid_price, bid_qty, ask_price, ask_qty)


def feed_payload(seq, messages):
    return struct.pack("<QQ", seq, 1_700_000_000_000_000_000 + seq) + b"".join(messages)


def drive(sim, frames, rng, idle=0.15, extra=None):
    """Feeds frames byte by byte, with random idle cycles. Returns
    (outputs per cycle, [(frame index, byte index) or None per cycle])."""
    outs, beats = [], []
    extra = extra or {}
    for f_i, data in enumerate(frames):
        for b_i, byte in enumerate(data):
            while rng.random() < idle:
                outs.append(sim.step(rst=0, in_valid=0, in_data=rng.randint(0, 255), in_last=0, **extra))
                beats.append(None)
            outs.append(sim.step(rst=0, in_valid=1, in_data=byte, in_last=int(b_i == len(data) - 1), **extra))
            beats.append((f_i, b_i))
        for _ in range(rng.choice([0, 0, 1, 3])):
            outs.append(sim.step(rst=0, in_valid=0, in_data=0, in_last=0, **extra))
            beats.append(None)
    return outs, beats


def flush(sim, outs, beats, cycles, **inputs):
    for _ in range(cycles):
        outs.append(sim.step(rst=0, in_valid=0, in_data=0, in_last=0, **inputs))
        beats.append(None)


class Ctx:
    def __init__(self, log, repo, rng):
        self.log, self.repo, self.rng = log, repo, rng
        self.sims = []

    def sim(self, module):
        inputs, outputs = MODULES[module]
        s = Simulation(self.log, self.repo, module, inputs, outputs, outputs)
        self.sims.append(s)
        return s

    def close(self):
        for s in self.sims:
            s.close()


def unknown(sim, out, names, cycle=None):
    cycle = sim.cycle - 1 if cycle is None else cycle
    for n in names:
        if out[n] is None:
            sim.fail(f"At cycle {cycle}, `{n}` is x (unknown): is it reset?", cycle=cycle)


def mixed_frames(rng, port, n=8, payload=None):
    """Feed frames plus traffic the handler must ignore."""
    frames, kinds = [], []
    for i in range(n):
        kind = rng.choice(["feed"] * 5 + ["arp", "tcp", "other_port"])
        data = payload(i) if payload else bytes(rng.getrandbits(8) for _ in range(rng.randint(18, 60)))
        if kind == "feed":
            frames.append(frame(rng, data, dport=port))
        elif kind == "arp":
            frames.append(frame(rng, data, ethertype=0x0806))
        elif kind == "tcp":
            frames.append(frame(rng, data, proto=6, dport=port))
        else:
            frames.append(frame(rng, data, dport=(port + rng.randint(1, 100)) & 0xFFFF))
        kinds.append((kind, data))
    return frames, kinds


# ---------------------------------------------------------------- stages


def test_sc1(cx):
    s = cx.sim("stream_counter")
    s.reset()
    frames = [bytes(cx.rng.getrandbits(8) for _ in range(cx.rng.randint(1, 70))) for _ in range(12)]
    outs, beats = drive(s, frames, cx.rng)
    flush(s, outs, beats, 2)
    packets = byte_count = 0
    exp = {"packets": [None] * 2, "bytes": [None] * 2}
    for cycle, (out, beat) in enumerate(zip(outs, beats), start=2):
        exp["packets"].append(packets)
        exp["bytes"].append(byte_count)
        unknown(s, out, ["packets", "bytes"], cycle)
        if (out["packets"], out["bytes"]) != (packets, byte_count):
            s.fail(f"At cycle {cycle}, expected packets={packets} and bytes={byte_count}, got packets={out['packets']} and bytes={out['bytes']}",
                   cycle=cycle, expected=exp)
        if beat:
            byte_count += 1
            if beat[1] == len(frames[beat[0]]) - 1:
                packets += 1
    cx.log.success(f"✓ Counted {packets} packets and {byte_count} bytes, ignoring idle cycles")


def test_hp2(cx):
    s = cx.sim("header_parser")
    s.reset()
    frames, kinds = mixed_frames(cx.rng, 31001, n=10)
    outs, beats = drive(s, frames, cx.rng)
    flush(s, outs, beats, 2)
    expected_at = {}
    for cycle, beat in enumerate(beats):
        if beat and beat[1] == HEADER_LEN - 1:
            expected_at[cycle + 1] = beat[0]
    for cycle, out in enumerate(outs):
        unknown(s, out, ["hdr_valid"], cycle + 2)
        abs_cycle = cycle + 2
        if out["hdr_valid"] and cycle not in expected_at:
            s.fail(f"At cycle {abs_cycle}, `hdr_valid` is 1, but the last header byte (byte {HEADER_LEN - 1}) wasn't received in the previous cycle",
                   cycle=abs_cycle, signals=["in_valid", "in_data", "in_last", "hdr_valid"])
        if cycle in expected_at:
            f = frames[expected_at[cycle]]
            if not out["hdr_valid"]:
                s.fail(f"At cycle {abs_cycle}, expected `hdr_valid` to be 1: header byte {HEADER_LEN - 1} of packet {expected_at[cycle] + 1} was received in the previous cycle",
                       cycle=abs_cycle, signals=["in_valid", "in_data", "in_last", "hdr_valid"])
            want = {"ethertype": int.from_bytes(f[12:14], "big"), "ip_proto": f[23], "dst_port": int.from_bytes(f[36:38], "big"), "udp_len": int.from_bytes(f[38:40], "big")}
            for k, v in want.items():
                if out[k] != v:
                    g = "x" if out[k] is None else hex(out[k])
                    s.fail(f"Packet {expected_at[cycle] + 1}: expected `{k}` = {hex(v)} when `hdr_valid` is 1, got {g}",
                           cycle=abs_cycle, signals=["in_valid", "in_data", "hdr_valid", k])
    cx.log.success(f"✓ Parsed the headers of {len(frames)} packets")


def output_packets(sim, outs, start_cycle=2):
    """Collects the output stream into packets: [[(byte, cycle)...]]."""
    packets, current = [], []
    for i, out in enumerate(outs):
        if out["out_valid"] is None:
            sim.fail(f"At cycle {start_cycle + i}, `out_valid` is x (unknown): is it reset?", cycle=start_cycle + i)
        if out["out_valid"]:
            if out["out_data"] is None or out["out_last"] is None:
                sim.fail(f"At cycle {start_cycle + i}, `out_valid` is 1 but `out_data` or `out_last` is x", cycle=start_cycle + i)
            current.append((out["out_data"], start_cycle + i))
            if out["out_last"]:
                packets.append(current)
                current = []
    return packets, current


def filter_test(cx, small):
    port = cx.rng.randint(20000, 40000)
    s = cx.sim("udp_filter")
    s.reset(port=port)

    def payload(i):
        size = cx.rng.choice([1, 3, 6, 10, 17]) if small and cx.rng.random() < 0.6 else cx.rng.randint(18, 60)
        return bytes(cx.rng.getrandbits(8) for _ in range(size))

    frames, kinds = mixed_frames(cx.rng, port, n=12, payload=payload)
    outs, beats = drive(s, frames, cx.rng, extra={"port": port})
    flush(s, outs, beats, 20, port=port)
    want = [data for kind, data in kinds if kind == "feed"]
    got, partial = output_packets(s, outs)
    if partial:
        s.fail(f"The last output packet never ended: {len(partial)} bytes without `out_last`", signals=["in_valid", "in_last", "out_valid", "out_data", "out_last"])
    for k, w in enumerate(want):
        if k >= len(got):
            s.fail(f"Expected {len(want)} output packets (one per UDP packet to port {port}), got {len(got)}",
                   signals=["in_valid", "in_data", "in_last", "out_valid", "out_data", "out_last"], window=120)
        g = bytes(b for b, _ in got[k])
        if g != w:
            hint = " (did you forward the Ethernet padding?)" if g.startswith(w) and len(g) > len(w) else ""
            s.fail(f"Output packet {k + 1} should be the {len(w)}-byte UDP payload {w.hex()}, got {len(g)} bytes {g.hex()}{hint}",
                   cycle=got[k][-1][1], signals=["in_valid", "in_data", "in_last", "out_valid", "out_data", "out_last"], window=100)
    if len(got) > len(want):
        s.fail(f"Expected {len(want)} output packets, got {len(got)}: packets that aren't IPv4/UDP to port {port} must be dropped",
               cycle=got[len(want)][-1][1], signals=["in_valid", "in_data", "in_last", "out_valid", "out_data", "out_last"], window=100)
    cx.log.success(f"✓ Forwarded the payloads of {len(want)} of {len(frames)} packets" + (", without padding" if small else ""))


def test_uf3(cx):
    filter_test(cx, small=False)


def test_pd4(cx):
    filter_test(cx, small=True)


def test_sq5(cx):
    s = cx.sim("seq_tracker")
    s.reset()
    seqs, seq = [], cx.rng.randint(1, 2**40)
    for _ in range(14):
        seqs.append(seq)
        seq += 1 if cx.rng.random() < 0.7 else cx.rng.choice([2, 5, 0, -1, 2**33])
    payloads = [struct.pack("<Q", q) + bytes(cx.rng.getrandbits(8) for _ in range(cx.rng.randint(8, 40))) for q in seqs]
    outs, beats = drive(s, payloads, cx.rng)
    flush(s, outs, beats, 2)
    expected_at = {cycle + 1: beat[0] for cycle, beat in enumerate(beats) if beat and beat[1] == 7}
    prev = None
    for cycle, out in enumerate(outs):
        unknown(s, out, ["seq_valid"], cycle + 2)
        if out["seq_valid"] and cycle not in expected_at:
            s.fail(f"At cycle {cycle + 2}, `seq_valid` is 1, but the 8th byte of a packet wasn't received in the previous cycle", cycle=cycle + 2)
        if cycle in expected_at:
            k = expected_at[cycle]
            if not out["seq_valid"]:
                s.fail(f"At cycle {cycle + 2}, expected `seq_valid`: the last byte of packet {k + 1}'s sequence number was received in the previous cycle",
                       cycle=cycle + 2, signals=["in_valid", "in_data", "in_last", "seq_valid", "seq"])
            if out["seq"] != seqs[k]:
                g = "x" if out["seq"] is None else out["seq"]
                s.fail(f"Packet {k + 1}: expected `seq` = {seqs[k]} (little-endian bytes {struct.pack('<Q', seqs[k]).hex()}), got {g}",
                       cycle=cycle + 2, signals=["in_valid", "in_data", "seq_valid", "seq"])
            gap = int(prev is not None and seqs[k] != prev + 1)
            if out["gap"] != gap:
                after = "is the first packet" if prev is None else f"has seq {seqs[k]} after {prev}"
                g = "x (unknown)" if out["gap"] is None else out["gap"]
                s.fail(f"Packet {k + 1} {after}: expected `gap` = {gap}, got {g}",
                       cycle=cycle + 2, signals=["seq_valid", "seq", "gap"])
            prev = seqs[k]
    cx.log.success(f"✓ Decoded {len(seqs)} little-endian sequence numbers and flagged the gaps")


def random_messages(rng, symbols, n):
    msgs = []
    for _ in range(n):
        sym = rng.choice(symbols)
        if rng.random() < 0.35:
            msgs.append(("R", sym, rng.randint(1000, 2**40), 0, 0, 0))
        else:
            bp = rng.randint(1000, 2**40)
            msgs.append(("Q", sym, bp, rng.randint(0, 2**32 - 1), bp + rng.randint(1, 50), rng.randint(0, 2**32 - 1)))
    return msgs


def encode(m):
    t, sym, a, qa, b, qb = m
    return reference_msg(sym, a) if t == "R" else quote_msg(sym, a, qa, b, qb)


def test_mp6(cx):
    s = cx.sim("msg_parser")
    s.reset()
    symbols = [cx.rng.randint(0, 2**16 - 1) for _ in range(4)]
    packets = [random_messages(cx.rng, symbols, cx.rng.randint(1, 4)) for _ in range(8)]
    payloads = [feed_payload(1000 + i, [encode(m) for m in msgs]) for i, msgs in enumerate(packets)]
    outs, beats = drive(s, payloads, cx.rng)
    flush(s, outs, beats, 2)
    # Where each message's last byte is.
    ends = {}
    for p, msgs in enumerate(packets):
        offset = 16
        for m in msgs:
            offset += 11 if m[0] == "R" else 27
            ends[(p, offset - 1)] = m
    expected_at = {cycle + 1: ends[beat] for cycle, beat in enumerate(beats) if beat in ends}
    sigs = ["in_valid", "in_data", "in_last", "msg_valid", "msg_type", "symbol"]  # narrow buses keep the text waveform readable
    count = 0
    for cycle, out in enumerate(outs):
        unknown(s, out, ["msg_valid"], cycle + 2)
        if out["msg_valid"] and cycle not in expected_at:
            s.fail(f"At cycle {cycle + 2}, `msg_valid` is 1, but no message ended in the previous cycle", cycle=cycle + 2, signals=sigs)
        if cycle in expected_at:
            t, sym, a, qa, b, qb = expected_at[cycle]
            if not out["msg_valid"]:
                s.fail(f"At cycle {cycle + 2}, expected `msg_valid`: the last byte of a '{t}' message was received in the previous cycle", cycle=cycle + 2, signals=sigs)
            want = {"msg_type": ord(t), "symbol": sym, "price_a": a}
            if t == "Q":
                want.update(qty_a=qa, price_b=b, qty_b=qb)
            for k, v in want.items():
                if out[k] != v:
                    g = "x" if out[k] is None else out[k]
                    s.fail(f"For a '{t}' message, expected `{k}` = {v}, got {g}", cycle=cycle + 2, signals=sigs + ([k] if k not in sigs else []))
            count += 1
    cx.log.success(f"✓ Decoded {count} reference prices and quotes")


def test_rt7(cx):
    s = cx.sim("ref_table")
    s.reset()
    table, known = {}, set()
    prev_read = None
    exp = {"rd_price": [None] * 2, "rd_known": [None] * 2}
    for i in range(400):
        wr = int(cx.rng.random() < 0.4)
        wsym, rsym = cx.rng.randint(0, 15) * (cx.rng.choice([1, 1, 16]) % 256), cx.rng.randint(0, 15)
        wsym = wsym % 256
        if cx.rng.random() < 0.3:
            rsym = wsym
        price = cx.rng.randint(0, 2**63 - 1)
        out = s.step(rst=0, wr_en=wr, wr_symbol=wsym, wr_price=price, rd_symbol=rsym)
        want_known = int(prev_read is not None and prev_read[0] in prev_read[1])
        exp["rd_known"].append(want_known if prev_read else None)
        exp["rd_price"].append(prev_read[2] if prev_read and want_known else None)
        if prev_read:
            if out["rd_known"] != want_known:
                s.fail(f"At cycle {s.cycle - 1}, expected `rd_known` = {want_known} for the symbol {prev_read[0]} requested in the previous cycle",
                       expected=exp, signals=["wr_en", "wr_symbol", "rd_symbol", "rd_known", "rd_price"])
            if want_known and out["rd_price"] != prev_read[2]:
                s.fail(f"At cycle {s.cycle - 1}, expected `rd_price` = {prev_read[2]} for symbol {prev_read[0]} (requested in the previous cycle)",
                       expected=exp, signals=["wr_en", "wr_symbol", "wr_price", "rd_symbol", "rd_price"])
        # Reads see the table as it was before this cycle's write (read-first).
        prev_read = (rsym, set(known), table.get(rsym))
        if wr:
            table[wsym] = price
            known.add(wsym)
    cx.log.success("✓ Writes and reads behave like a block RAM with one cycle of read latency")


def strategy(theo, m, edge):
    """The order a quote triggers, or None (the tick-to-trade strategy)."""
    t, sym, bp, bq, ap, aq = m
    if t != "Q" or sym not in theo:
        return None
    if aq > 0 and ap <= theo[sym] - edge:
        return ("B", sym, ap, aq)
    if bq > 0 and bp >= theo[sym] + edge:
        return ("S", sym, bp, bq)
    return None


def market_messages(rng, symbols, n, edge):
    """Messages where some quotes cross the edge."""
    theo = {s: rng.randint(10_000, 1_000_000) for s in symbols}
    msgs = []
    for _ in range(n):
        sym = rng.choice(symbols)
        if rng.random() < 0.25:
            theo[sym] += rng.randint(-5, 5)
            msgs.append(("R", sym, theo[sym], 0, 0, 0))
            continue
        half = rng.randint(1, 4)
        r = rng.random()
        mid = theo[sym] - edge - half if r < 0.25 else theo[sym] + edge + half if r < 0.5 else theo[sym] + rng.randint(-edge - 6, edge + 6)
        qty = lambda: 0 if rng.random() < 0.1 else rng.randint(1, 500)  # noqa: E731
        msgs.append(("Q", sym, mid - half, qty(), mid + half, qty()))
    return msgs


def order_of(out):
    return (chr(out["order_side"]) if out["order_side"] in (66, 83) else f"0x{out['order_side']:02x}", out["order_symbol"], out["order_price"], out["order_qty"])


def check_orders(s, outs, expected, latency, start=2, what="message"):
    """expected: [(order, cycle of the triggering event)]."""
    got = []
    for i, out in enumerate(outs):
        if out["order_valid"] is None:
            s.fail(f"At cycle {start + i}, `order_valid` is x (unknown): is it reset?", cycle=start + i)
        if out["order_valid"]:
            got.append((order_of(out), start + i))
    sigs = ["msg_valid", "msg_type", "symbol", "order_valid", "order_side", "order_price"] if "msg_valid" in s.trace[0] else ["in_valid", "in_last", "order_valid", "order_side", "order_symbol", "order_price"]
    for k, (want, trigger) in enumerate(expected):
        if k >= len(got):
            s.fail(f"Expected order {k + 1}: {fmt_order(want)}, triggered at cycle {trigger}, but it never came", cycle=min(trigger + latency, s.cycle - 1), signals=sigs)
        order, cycle = got[k]
        if order != want:
            s.fail(f"Order {k + 1} should be {fmt_order(want)}, got {fmt_order(order)}", cycle=cycle, signals=sigs)
        if not trigger < cycle <= trigger + latency:
            s.fail(f"Order {k + 1} came at cycle {cycle}, but the {what} that triggered it was at cycle {trigger}: "
                   f"it must come within {latency} cycles", cycle=cycle, signals=sigs)
    if len(got) > len(expected):
        s.fail(f"Unexpected order {fmt_order(got[len(expected)][0])} at cycle {got[len(expected)][1]}", cycle=got[len(expected)][1], signals=sigs)
    return got


def fmt_order(o):
    side, sym, price, qty = o
    return f"{'BUY' if side == 'B' else 'SELL' if side == 'S' else side} {qty} of symbol {sym} at {price}"


def test_sg8(cx):
    s = cx.sim("signal_gen")
    edge = cx.rng.randint(2, 9)
    s.reset(min_edge=edge)
    symbols = cx.rng.sample(range(256), 5)
    msgs = market_messages(cx.rng, symbols, 120, edge)
    theo, expected, outs = {}, [], []
    for i, m in enumerate(msgs):
        if i == len(msgs) // 2:
            # A reset forgets every reference price. (Block RAM contents survive
            # a reset, so the design must track which entries are valid.)
            for _ in range(2):
                outs.append(s.step(rst=1, min_edge=edge))
            theo = {}
        for _ in range(cx.rng.randint(2, 10)):
            outs.append(s.step(rst=0, min_edge=edge))
        t, sym, a, qa, b, qb = m
        outs.append(s.step(rst=0, min_edge=edge, msg_valid=1, msg_type=ord(t), symbol=sym, price_a=a, qty_a=qa, price_b=b, qty_b=qb))
        order = strategy(theo, m, edge)
        if order:
            expected.append((order, s.cycle - 1))
        if t == "R":
            theo[sym] = a
    for _ in range(8):
        outs.append(s.step(rst=0, min_edge=edge))
    got = check_orders(s, outs, expected, latency=4)
    cx.log.success(f"✓ Sent all {len(got)} expected orders within 4 cycles of their quote (edge = {edge})")


def market_frames(rng, port, edge, stale=True):
    """Feed packets for the whole pipeline, plus noise. Returns frames and,
    per frame, the messages a correct handler acts on (stale packets: none)."""
    symbols = rng.sample(range(256), 4)
    msgs = market_messages(rng, symbols, 60, edge)
    frames, acted, seq, i, last_seq = [], [], rng.randint(1, 10**6), 0, None
    while i < len(msgs):
        n = rng.randint(1, 3)
        chunk = msgs[i:i + n]
        i += n
        payload = feed_payload(seq, [encode(m) for m in chunk])
        frames.append(frame(rng, payload, dport=port))
        acted.append(chunk if last_seq is None or seq > last_seq else [])
        if last_seq is None or seq > last_seq:
            last_seq = seq
        if stale and rng.random() < 0.15:  # a duplicate (e.g. from the B feed)
            frames.append(frame(rng, payload, dport=port))
            acted.append([])
        if rng.random() < 0.15:
            frames.append(frame(rng, payload, dport=port + 1))
            acted.append([])
        seq += 1 if rng.random() < 0.85 else rng.choice([2, 3])
    return frames, acted


def pipeline_expectations(frames, acted, beats, edge):
    """[(order, cycle of the quote's last byte)] for frames driven at `beats`."""
    ends = {}
    for f, msgs in enumerate(acted):
        offset = HEADER_LEN + 16
        for m in msgs:
            offset += 11 if m[0] == "R" else 27
            ends[(f, offset - 1)] = m
    theo, expected = {}, []
    for cycle, beat in enumerate(beats):
        if beat in ends:
            m = ends[beat]
            order = strategy(theo, m, edge)
            if order:
                expected.append((order, cycle + 2))
            if m[0] == "R":
                theo[m[1]] = m[2]
    return expected


def test_fh9(cx):
    port, edge = cx.rng.randint(20000, 40000), cx.rng.randint(2, 9)
    s = cx.sim("feed_handler")
    s.reset(port=port, min_edge=edge)
    frames, acted = market_frames(cx.rng, port, edge)
    outs, beats = drive(s, frames, cx.rng, idle=0.05, extra={"port": port, "min_edge": edge})
    flush(s, outs, beats, 12, port=port, min_edge=edge)
    expected = pipeline_expectations(frames, acted, beats, edge)
    got = check_orders(s, outs, expected, latency=6, what="last byte of the quote")
    worst = max((c - t for (_, c), (_, t) in zip(got, expected)), default=0)
    cx.log.success(f"✓ Sent all {len(got)} expected orders from {len(frames)} packets (slowest: {worst} cycles after the quote's last byte)")


def test_oe1(cx):
    s = cx.sim("order_encoder")
    s.reset()
    orders, outs, sent_at = [], [], []
    for _ in range(12):
        for _ in range(cx.rng.randint(28, 40)):
            outs.append(s.step(rst=0))
        o = (cx.rng.choice("BS"), cx.rng.randint(0, 255), cx.rng.randint(1, 2**62), cx.rng.randint(1, 10**6))
        outs.append(s.step(rst=0, order_valid=1, order_side=ord(o[0]), order_symbol=o[1], order_price=o[2], order_qty=o[3]))
        orders.append(o)
        sent_at.append(s.cycle - 1)
    for _ in range(40):
        outs.append(s.step(rst=0))
    check_encoded(s, outs, [(o, c) for o, c in zip(orders, sent_at)], latency=2, what="`order_valid` pulse")
    cx.log.success(f"✓ Serialized {len(orders)} orders, each starting within 2 cycles")


def encode_order(client_id, o):
    side, sym, price, qty = o
    return b"O" + struct.pack("<QHcqI", client_id, sym, side.encode(), price, qty)


def check_encoded(s, outs, expected, latency, what):
    packets, partial = output_packets(s, outs)
    sigs = [n for n in ("in_valid", "in_last", "order_valid", "out_valid", "out_data", "out_last") if n in s.trace[0]]
    if partial:
        s.fail(f"An order message never ended: {len(partial)} bytes without `out_last`", signals=sigs)
    for k, (order, trigger) in enumerate(expected):
        want = encode_order(k + 1, order)
        if k >= len(packets):
            s.fail(f"Expected order message {k + 1} ({fmt_order(order)}, client order id {k + 1}), but it never came",
                   cycle=min(trigger + 30, s.cycle - 1), signals=sigs, window=60)
        got = bytes(b for b, _ in packets[k])
        cycles = [c for _, c in packets[k]]
        if got != want:
            s.fail(f"Order message {k + 1} should be the 24 bytes {want.hex()} ({fmt_order(order)}, client order id {k + 1}), got {len(got)} bytes {got.hex()}",
                   cycle=cycles[-1], signals=sigs, window=60)
        if cycles != list(range(cycles[0], cycles[0] + len(cycles))):
            s.fail(f"Order message {k + 1} has gaps: its bytes must be sent on consecutive cycles", cycle=cycles[-1], signals=sigs, window=60)
        if not trigger < cycles[0] <= trigger + latency:
            s.fail(f"Order message {k + 1} started at cycle {cycles[0]}, but the {what} was at cycle {trigger}: it must start within {latency} cycles",
                   cycle=cycles[0], signals=sigs, window=60)
    if len(packets) > len(expected):
        s.fail(f"Unexpected order message {bytes(b for b, _ in packets[len(expected)]).hex()}", cycle=packets[len(expected)][-1][1], signals=sigs, window=60)


def test_tt2(cx):
    port, edge = cx.rng.randint(20000, 40000), cx.rng.randint(2, 9)
    s = cx.sim("tick_to_trade")
    s.reset(port=port, min_edge=edge)
    frames, acted = market_frames(cx.rng, port, edge)
    outs, beats = drive(s, frames, cx.rng, idle=0.05, extra={"port": port, "min_edge": edge})
    flush(s, outs, beats, 60, port=port, min_edge=edge)
    expected = pipeline_expectations(frames, acted, beats, edge)
    check_encoded(s, outs, expected, latency=8, what="last byte of the quote")
    packets, _ = output_packets(s, outs)
    lat = sorted(p[0][1] - t for p, (_, t) in zip(packets, expected))
    cx.log.success(f"✓ Sent all {len(expected)} order messages. Wire-to-wire latency: {lat[0] if lat else 0} to {lat[-1] if lat else 0} cycles "
                   f"(at 250 MHz, {(lat[-1] if lat else 0) * 4} ns)")


STAGES = {
    "sc1": test_sc1, "hp2": test_hp2, "uf3": test_uf3, "pd4": test_pd4, "sq5": test_sq5, "mp6": test_mp6,
    "rt7": test_rt7, "sg8": test_sg8, "fh9": test_fh9, "oe1": test_oe1, "tt2": test_tt2,
}


def main():
    repo = os.environ.get("CODECRAFTERS_REPOSITORY_DIR")
    cases = json.loads(os.environ.get("CODECRAFTERS_TEST_CASES_JSON", "[]"))
    if not repo or not cases:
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
        cx = Ctx(log, repo, rng)
        try:
            test(cx)
        except TestFailed as e:
            log.error(str(e))
            text = [line for line in e.details.split("\n") if line and not line.startswith("\x1b]7777")]
            waves = [line for line in e.details.split("\n") if line.startswith("\x1b]7777")]
            print("\x1b]7778;hide\x07", end="", flush=True)
            for line in text:
                log.plain(line)
            print("\x1b]7778;show\x07", end="", flush=True)
            for line in waves:
                print(line, flush=True)
            log.error("Test failed")
            return 1
        finally:
            cx.close()
        log.success("Test passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
