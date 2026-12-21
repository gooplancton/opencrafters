"""Generates pcap captures and records the ground truth for every packet."""

import struct
from dataclasses import dataclass, field
from typing import Optional

MAGIC_MICROS = 0xA1B2C3D4
MAGIC_NANOS = 0xA1B23C4D

ETH_IPV4 = 0x0800
ETH_ARP = 0x0806
ETH_IPV6 = 0x86DD
ETH_VLAN = 0x8100

PROTO_TCP = 6
PROTO_UDP = 17


def mac_str(mac: bytes) -> str:
    return ":".join(f"{b:02x}" for b in mac)


def ip_str(ip: bytes) -> str:
    return ".".join(str(b) for b in ip)


@dataclass
class Packet:
    """Ground truth for one record in a capture."""

    index: int  # 1-based record number
    ts_sec: int
    ts_frac: int  # micro- or nanoseconds
    caplen: int
    length: int
    src_mac: bytes = b""
    dst_mac: bytes = b""
    vlan: Optional[int] = None
    ethertype: int = 0
    # IPv4 only
    ip_src: Optional[bytes] = None
    ip_dst: Optional[bytes] = None
    proto: int = 0
    ttl: int = 0
    ip_total_length: int = 0
    # UDP only
    sport: int = 0
    dport: int = 0
    udp_payload: Optional[bytes] = None
    # Feed packets only
    seq: Optional[int] = None
    messages: list = field(default_factory=list)


def checksum(data: bytes) -> int:
    if len(data) % 2:
        data += b"\0"
    total = sum(struct.unpack(f"!{len(data) // 2}H", data))
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return ~total & 0xFFFF


class CaptureBuilder:
    def __init__(self, rng, big_endian=False, nanos=False, snaplen=65535):
        self.rng = rng
        self.big_endian = big_endian
        self.nanos = nanos
        self.snaplen = snaplen
        self.packets: list[Packet] = []
        self.records: list[bytes] = []
        self.ts_sec = rng.randint(1_600_000_000, 1_800_000_000)
        self.ts_frac = rng.randint(0, 10**8)
        self.host_macs = [bytes([0x00, 0x1B, 0x21] + [rng.randint(0, 255) for _ in range(3)]) for _ in range(3)]
        self.sources = [bytes([10, rng.randint(0, 255), rng.randint(0, 255), rng.randint(1, 254)]) for _ in range(2)]
        self.group = bytes([239, rng.randint(0, 255), rng.randint(0, 255), rng.randint(1, 254)])
        self.dport = rng.randint(20000, 40000)
        self.sport = rng.randint(30000, 60000)

    @property
    def order(self):
        return ">" if self.big_endian else "<"

    def _next_ts(self):
        scale = 10**9 if self.nanos else 10**6
        self.ts_frac += self.rng.randint(1, scale // 50)
        if self.ts_frac >= scale:
            self.ts_sec += self.ts_frac // scale
            self.ts_frac %= scale
        return self.ts_sec, self.ts_frac

    def _add_frame(self, frame: bytes, pkt: Packet):
        caplen = min(len(frame), self.snaplen)
        pkt.caplen, pkt.length = caplen, len(frame)
        pkt.index = len(self.packets) + 1
        pkt.ts_sec, pkt.ts_frac = self._next_ts()
        self.packets.append(pkt)
        header = struct.pack(self.order + "IIII", pkt.ts_sec, pkt.ts_frac, caplen, len(frame))
        self.records.append(header + frame[:caplen])
        return pkt

    # ---- frame construction ----

    def _ethernet(self, pkt: Packet, ethertype: int, payload: bytes, vlan: Optional[int]) -> bytes:
        header = pkt.dst_mac + pkt.src_mac
        if vlan is not None:
            tci = (self.rng.randint(0, 7) << 13) | vlan  # priority bits must be ignored
            header += struct.pack("!HH", ETH_VLAN, tci)
        header += struct.pack("!H", ethertype)
        frame = header + payload
        if len(frame) < 60:  # minimum Ethernet frame size (without FCS)
            frame += bytes(60 - len(frame))
        pkt.vlan, pkt.ethertype = vlan, ethertype
        return frame

    def _ipv4(self, pkt: Packet, proto: int, payload: bytes, options: bool) -> bytes:
        opts = b""
        if options:
            # Record Route / NOP padding: anything that makes the header longer than 20 bytes.
            words = self.rng.randint(1, 3)
            opts = bytes([0x01] * (words * 4 - 1) + [0x00])
        ihl = 5 + len(opts) // 4
        total = ihl * 4 + len(payload)
        ttl = self.rng.choice([1, 16, 32, 63, 64, 128, 255])
        header = struct.pack(
            "!BBHHHBBH4s4s",
            (4 << 4) | ihl, 0, total, self.rng.randint(0, 0xFFFF), 0x4000,
            ttl, proto, 0, pkt.ip_src, pkt.ip_dst,
        ) + opts
        header = header[:10] + struct.pack("!H", checksum(header)) + header[12:]
        pkt.proto, pkt.ttl, pkt.ip_total_length = proto, ttl, total
        return header + payload

    def add_udp(self, payload: bytes, vlan=None, options=False, seq=None, messages=None) -> Packet:
        pkt = Packet(0, 0, 0, 0, 0)
        pkt.src_mac = self.rng.choice(self.host_macs)
        pkt.dst_mac = bytes([0x01, 0x00, 0x5E, self.group[1] & 0x7F, self.group[2], self.group[3]])
        pkt.ip_src, pkt.ip_dst = self.rng.choice(self.sources), self.group
        pkt.sport, pkt.dport, pkt.udp_payload = self.sport, self.dport, payload
        pkt.seq, pkt.messages = seq, messages or []
        udp = struct.pack("!HHHH", pkt.sport, pkt.dport, 8 + len(payload), 0) + payload
        frame = self._ethernet(pkt, ETH_IPV4, self._ipv4(pkt, PROTO_UDP, udp, options), vlan)
        return self._add_frame(frame, pkt)

    def add_tcp(self, vlan=None) -> Packet:
        pkt = Packet(0, 0, 0, 0, 0)
        pkt.src_mac, pkt.dst_mac = self.rng.sample(self.host_macs, 2)
        pkt.ip_src = bytes([10, 9, 9, self.rng.randint(1, 254)])
        pkt.ip_dst = bytes([10, 9, 9, self.rng.randint(1, 254)])
        tcp = struct.pack("!HHIIBBHHH", self.rng.randint(1024, 65535), 443, self.rng.getrandbits(32), 0, 5 << 4, 0x10, 65535, 0, 0)
        tcp += bytes(self.rng.getrandbits(8) for _ in range(self.rng.randint(0, 40)))
        frame = self._ethernet(pkt, ETH_IPV4, self._ipv4(pkt, PROTO_TCP, tcp, False), vlan)
        return self._add_frame(frame, pkt)

    def add_arp(self, vlan=None) -> Packet:
        pkt = Packet(0, 0, 0, 0, 0)
        pkt.src_mac, pkt.dst_mac = self.rng.choice(self.host_macs), b"\xff" * 6
        arp = struct.pack("!HHBBH6s4s6s4s", 1, ETH_IPV4, 6, 4, 1, pkt.src_mac, bytes([10, 0, 0, 1]), bytes(6), bytes([10, 0, 0, 2]))
        return self._add_frame(self._ethernet(pkt, ETH_ARP, arp, vlan), pkt)

    def add_ipv6(self, vlan=None) -> Packet:
        pkt = Packet(0, 0, 0, 0, 0)
        pkt.src_mac, pkt.dst_mac = self.rng.choice(self.host_macs), bytes([0x33, 0x33, 0, 0, 0, 0x01])
        body = bytes(self.rng.getrandbits(8) for _ in range(8))
        ipv6 = struct.pack("!IHBB16s16s", 6 << 28, len(body), 17, 64, bytes(16), bytes(15) + b"\x01") + body
        return self._add_frame(self._ethernet(pkt, ETH_IPV6, ipv6, vlan), pkt)

    def add_noise(self, vlan=None) -> Packet:
        return self.rng.choice([self.add_tcp, self.add_arp, self.add_ipv6])(vlan=vlan)

    def to_bytes(self) -> bytes:
        magic = MAGIC_NANOS if self.nanos else MAGIC_MICROS
        header = struct.pack(self.order + "IHHiIII", magic, 2, 4, 0, 0, self.snaplen, 1)
        return header + b"".join(self.records)
