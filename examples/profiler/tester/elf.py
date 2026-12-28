"""Reads what the tester needs from ELF files: symbols, unwind tables and line
tables. This is the reference that players' output is compared with."""

import bisect
import struct

EM_X86_64, EM_AARCH64 = 62, 183


class Reader:
    def __init__(self, data, pos=0):
        self.data, self.pos = data, pos

    def unpack(self, fmt):
        size = struct.calcsize("<" + fmt)
        value = struct.unpack_from("<" + fmt, self.data, self.pos)[0]
        self.pos += size
        return value

    def u8(self):
        return self.unpack("B")

    def u16(self):
        return self.unpack("H")

    def u32(self):
        return self.unpack("I")

    def u64(self):
        return self.unpack("Q")

    def uleb(self):
        value = shift = 0
        while True:
            b = self.u8()
            value |= (b & 0x7F) << shift
            shift += 7
            if not b & 0x80:
                return value

    def sleb(self):
        value = shift = 0
        while True:
            b = self.u8()
            value |= (b & 0x7F) << shift
            shift += 7
            if not b & 0x80:
                return value - (1 << shift) if b & 0x40 else value

    def skip_block(self):
        size = self.uleb()
        self.pos += size

    def cstr(self):
        end = self.data.index(b"\0", self.pos)
        s = self.data[self.pos:end].decode(errors="replace")
        self.pos = end + 1
        return s


class Elf:
    def __init__(self, path):
        with open(path, "rb") as f:
            self.data = d = f.read()
        self.machine = struct.unpack_from("<H", d, 18)[0]
        shoff = struct.unpack_from("<Q", d, 40)[0]
        shentsize, shnum, shstrndx = struct.unpack_from("<HHH", d, 58)
        headers = [struct.unpack_from("<IIQQQQIIQQ", d, shoff + i * shentsize) for i in range(shnum)]
        names = headers[shstrndx][4]
        self.sections = {}
        for i, (name, type_, _, addr, offset, size, link, _, _, entsize) in enumerate(headers):
            self.sections.setdefault(Reader(d, names + name).cstr(), (type_, addr, offset, size, link, entsize))
        self.headers = headers

    def section(self, name):
        """(address, content), or None."""
        s = self.sections.get(name)
        return (s[1], self.data[s[2]:s[2] + s[3]]) if s and s[0] != 8 else None

    def functions(self):
        """(address, size, name, binding) of all defined functions, like the `symbols` command."""
        table = self.sections.get(".symtab") or self.sections.get(".dynsym")
        if not table:
            return []
        _, _, offset, size, link, _ = table
        strings = self.headers[link][4]
        found = []
        for pos in range(offset, offset + size, 24):
            name, info, _, shndx, value, length = struct.unpack_from("<IBBHQQ", self.data, pos)
            if info & 15 == 2 and shndx != 0:
                found.append((value, length, Reader(self.data, strings + name).cstr(), info >> 4))
        return sorted(found, key=lambda f: (f[0], f[2].encode()))

    def resolver(self):
        """A function that turns an address into `name+0x12` or `??`."""
        best = {}
        for value, length, name, binding in self.functions():
            if length:
                rank = (binding != 1, name.encode())
                if value not in best or rank < best[value][0]:
                    best[value] = (rank, length, name)
        starts = sorted(best)

        def resolve(address):
            i = bisect.bisect_right(starts, address) - 1
            if i < 0:
                return "??"
            _, length, name = best[starts[i]]
            offset = address - starts[i]
            return f"{name}+{offset:#x}" if offset < length else "??"

        return resolve


# --- .eh_frame

class Cie:
    pass


def eh_frame(elf):
    """All FDEs: (start, end, cie, instructions)."""
    base, data = elf.section(".eh_frame")
    cies, fdes = {}, []
    r = Reader(data)
    while r.pos + 4 <= len(data):
        length = r.u32()
        if length == 0:
            break
        entry, end = r.pos, r.pos + length
        pointer = r.u32()
        if pointer == 0:
            cie = cies[entry - 4] = Cie()
            r.u8()
            augmentation = r.cstr()
            cie.code_align, cie.data_align, cie.ra = r.uleb(), r.sleb(), r.uleb()
            cie.encoding, cie.signal = 0, "S" in augmentation
            if augmentation.startswith("z"):
                stop = r.uleb()
                stop += r.pos
                for letter in augmentation[1:]:
                    if letter == "R":
                        cie.encoding = r.u8()
                    elif letter == "L":
                        r.u8()
                    elif letter == "P":
                        read_pointer(r, r.u8(), base)
                r.pos = stop
            cie.code = data[r.pos:end]
        else:
            cie = cies[entry - pointer]
            start = read_pointer(r, cie.encoding, base)
            size = read_pointer(r, cie.encoding & 0x0F, base)
            r.skip_block()
            fdes.append((start, start + size, cie, data[r.pos:end]))
        r.pos = end
    return fdes


def read_pointer(r, encoding, base):
    at = base + r.pos
    value = {0: r.u64, 1: r.uleb, 2: r.u16, 3: r.u32, 4: r.u64, 9: r.sleb, 10: lambda: r.unpack("h"),
             11: lambda: r.unpack("i"), 12: lambda: r.unpack("q")}[encoding & 0x0F]()
    return (value + at) % 2**64 if encoding & 0x70 == 0x10 else value


def unwind_row(elf, fdes, address):
    """The `cfi` command's line for an address, or None without an FDE."""
    fde = next((f for f in fdes if f[0] <= address < f[1]), None)
    if fde is None:
        return None
    start, _, cie, code = fde
    state = {"cfa": None, "rules": {}, "at": start}
    stack = []

    def run(code, initial):
        r = Reader(code)
        while r.pos < len(code):
            op = r.u8()
            high, low = op & 0xC0, op & 0x3F
            advance = None
            if high == 0x40:
                advance = low
            elif high == 0x80:
                state["rules"][low] = ("offset", r.uleb() * cie.data_align)
            elif high == 0xC0:
                restore(low, initial)
            elif op == 0x02:
                advance = r.u8()
            elif op == 0x03:
                advance = r.u16()
            elif op == 0x04:
                advance = r.u32()
            elif op == 0x05:
                reg = r.uleb()
                state["rules"][reg] = ("offset", r.uleb() * cie.data_align)
            elif op == 0x06:
                restore(r.uleb(), initial)
            elif op == 0x07:
                state["rules"][r.uleb()] = ("undefined",)
            elif op == 0x08:
                state["rules"].pop(r.uleb(), None)
            elif op == 0x09:
                reg = r.uleb()
                state["rules"][reg] = ("register", r.uleb())
            elif op == 0x0A:
                stack.append((state["cfa"], dict(state["rules"])))
            elif op == 0x0B:
                state["cfa"], state["rules"] = stack.pop()
            elif op == 0x0C:
                state["cfa"] = (r.uleb(), r.uleb())
            elif op == 0x0D:
                state["cfa"] = (r.uleb(), state["cfa"][1])
            elif op == 0x0E:
                state["cfa"] = (state["cfa"][0], r.uleb())
            elif op == 0x0F:
                state["cfa"] = "expr"
                r.skip_block()
            elif op in (0x10, 0x16):
                state["rules"][r.uleb()] = ("expr",)
                r.skip_block()
            elif op == 0x11:
                reg = r.uleb()
                state["rules"][reg] = ("offset", r.sleb() * cie.data_align)
            elif op == 0x12:
                state["cfa"] = (r.uleb(), r.sleb() * cie.data_align)
            elif op == 0x13:
                state["cfa"] = (state["cfa"][0], r.sleb() * cie.data_align)
            elif op == 0x2E:
                r.uleb()
            elif op not in (0x00, 0x2D):
                raise ValueError(f"unknown CFA instruction {op:#x}")
            if advance is not None:
                state["at"] += advance * cie.code_align
                if state["at"] > address:
                    return

    def restore(reg, initial):
        if reg in initial:
            state["rules"][reg] = initial[reg]
        else:
            state["rules"].pop(reg, None)

    run(cie.code, {})
    run(code, dict(state["rules"]))
    names = {7: "rsp", 6: "rbp"} if elf.machine == EM_X86_64 else {31: "sp", 29: "x29"}
    fp = 6 if elf.machine == EM_X86_64 else 29

    def rule(reg):
        kind, *value = state["rules"].get(reg, ("same",))
        return f"cfa{value[0]:+d}" if kind == "offset" else kind

    cfa = state["cfa"]
    text = "expr" if cfa == "expr" else f"{names.get(cfa[0], 'r%d' % cfa[0])}{cfa[1]:+d}"
    return f"cfa={text} {names[fp]}={rule(fp)} ra={rule(cie.ra)}"


# --- .debug_line, version 5

def line_table(elf):
    """Sequences of rows: [(address, file, line), ...], the last one marks the end."""
    data = elf.section(".debug_line")[1]
    line_str = (elf.section(".debug_line_str") or (0, b""))[1]
    str_ = (elf.section(".debug_str") or (0, b""))[1]
    r, sequences = Reader(data), []

    def form(kind):
        if kind == 0x1F:
            return Reader(line_str, r.u32()).cstr()
        if kind == 0x0E:
            return Reader(str_, r.u32()).cstr()
        if kind == 0x08:
            return r.cstr()
        if kind == 0x1E:
            r.pos += 16
            return None
        return {0x0B: r.u8, 0x05: r.u16, 0x06: r.u32, 0x0F: r.uleb}[kind]()

    def entries():
        formats = [(r.uleb(), r.uleb()) for _ in range(r.u8())]
        return [{content: form(kind) for content, kind in formats} for _ in range(r.uleb())]

    while r.pos < len(data):
        end = r.u32() + r.pos
        assert r.u16() == 5, "the tester expects DWARF 5"
        r.u16()
        program = r.u32() + r.pos
        min_inst, _, _, line_base, line_range, opcode_base = r.u8(), r.u8(), r.u8(), r.unpack("b"), r.u8(), r.u8()
        lengths = [r.u8() for _ in range(opcode_base - 1)]
        entries()
        files = [f[1].rsplit("/", 1)[-1] for f in entries()]
        r.pos = program
        address, file, line, rows = 0, 1, 1, []
        while r.pos < end:
            op = r.u8()
            if op >= opcode_base:
                op -= opcode_base
                address += op // line_range * min_inst
                line += line_base + op % line_range
                rows.append((address, files[file], line))
            elif op == 0:
                size = r.uleb()
                following = r.pos + size
                sub = r.u8()
                if sub == 1:
                    rows.append((address, None, 0))
                    sequences.append(rows)
                    address, file, line, rows = 0, 1, 1, []
                elif sub == 2:
                    address = r.u64()
                r.pos = following
            elif op == 1:
                rows.append((address, files[file], line))
            elif op == 2:
                address += r.uleb() * min_inst
            elif op == 3:
                line += r.sleb()
            elif op == 4:
                file = r.uleb()
            elif op == 8:
                address += (255 - opcode_base) // line_range * min_inst
            elif op == 9:
                address += r.u16()
            else:
                for _ in range(lengths[op - 1]):
                    r.uleb()
    return sequences


def line_of(sequences, address):
    for rows in sequences:
        if rows[0][0] <= address < rows[-1][0]:
            i = bisect.bisect_right([row[0] for row in rows], address) - 1
            return f"{rows[i][1]}:{rows[i][2]}"
    return "??:0"
