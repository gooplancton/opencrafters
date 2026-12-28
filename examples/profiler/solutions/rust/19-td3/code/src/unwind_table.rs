//! .eh_frame: where the caller's registers are, for each instruction.

use crate::elf::{Elf, AARCH64};
use crate::reader::Reader;

#[derive(Clone, Copy, PartialEq)]
pub enum Rule {
    Same,
    /// Saved at this distance from the CFA.
    Offset(i64),
    Undefined,
    Expression,
    Register,
}

#[derive(Clone, Copy, PartialEq)]
pub enum Cfa {
    Register(u64, i64),
    Expression,
}

#[derive(Clone, Copy)]
pub struct Row {
    pub cfa: Cfa,
    pub fp: Rule,
    pub ra: Rule,
}

/// Describes one function. Several of them share a CIE.
pub struct Fde {
    pub start: u64,
    pub end: u64,
    cie: usize,  // position in the section, after the length
    code: usize, // position and end of the instructions
    code_end: usize,
}

struct Cie<'a> {
    code_align: u64,
    data_align: i64,
    ra: u64,
    encoding: u8,
    code: Reader<'a>,
}

fn read_pointer(r: &mut Reader, encoding: u8, section: u64) -> u64 {
    let here = section + r.pos as u64;
    let value = match encoding & 0x0f {
        0x01 => r.uleb(),
        0x02 => r.uint(2),
        0x03 => r.uint(4),
        0x09 => r.sleb() as u64,
        0x0a => r.uint(2) as i16 as u64,
        0x0b => r.uint(4) as i32 as u64,
        _ => r.uint(8),
    };
    // 0x10: relative to its own address
    if encoding & 0x70 == 0x10 { value.wrapping_add(here) } else { value }
}

fn read_cie(section: u64, data: &[u8], pos: usize) -> Cie<'_> {
    let size = Reader::new(data, pos - 4).uint(4);
    let mut r = Reader::new(data, pos).take(size);
    r.skip(5); // the ID, which is 0, and the version
    let augmentation = r.string();
    let (code_align, data_align, ra) = (r.uleb(), r.sleb(), r.uleb());
    let mut encoding = 0;
    if augmentation.starts_with('z') {
        let size = r.uleb();
        let mut extra = r.take(size);
        for letter in augmentation[1..].chars() {
            match letter {
                'R' => encoding = extra.u8(),
                'L' => extra.skip(1),
                'P' => {
                    let encoding = extra.u8();
                    read_pointer(&mut extra, encoding, section);
                }
                _ => {}
            }
        }
    }
    Cie { code_align, data_align, ra, encoding, code: r }
}

fn read_fdes(elf: &Elf) -> Vec<Fde> {
    let mut fdes = Vec::new();
    let Some((section, data)) = elf.section(".eh_frame") else { return fdes };
    let mut r = Reader::new(data, 0);
    loop {
        let length = r.uint(4);
        if length == 0 {
            break;
        }
        let mut entry = r.take(length);
        let id_at = entry.pos;
        let id = entry.uint(4) as usize;
        if id == 0 || id > id_at {
            continue; // a CIE. FDEs have the distance to theirs here.
        }
        let cie = id_at - id + 4;
        let encoding = read_cie(section, data, cie).encoding;
        let start = read_pointer(&mut entry, encoding, section);
        let end = start.wrapping_add(read_pointer(&mut entry, encoding & 0x0f, section));
        let extra = entry.uleb();
        entry.skip(extra);
        fdes.push(Fde { start, end, cie, code: entry.pos, code_end: entry.data.len() });
    }
    fdes.sort_by_key(|f| f.start);
    fdes
}

struct Machine<'a> {
    cie: &'a Cie<'a>,
    fp_register: u64,
    row: Row,
    initial: Row,
    stack: Vec<Row>,
    at: u64,
}

impl Machine<'_> {
    fn set(&mut self, register: u64, rule: Rule) {
        if register == self.cie.ra {
            self.row.ra = rule;
        } else if register == self.fp_register {
            self.row.fp = rule;
        }
    }

    fn restore(&mut self, register: u64) {
        self.set(register, if register == self.cie.ra { self.initial.ra } else { self.initial.fp });
    }

    fn set_cfa(&mut self, register: Option<u64>, offset: Option<i64>) {
        let (r, o) = if let Cfa::Register(r, o) = self.row.cfa { (r, o) } else { (0, 0) };
        self.row.cfa = Cfa::Register(register.unwrap_or(r), offset.unwrap_or(o));
    }

    /// Runs instructions until the address in the program passes `target`.
    fn run(&mut self, mut r: Reader, target: u64) {
        let align = self.cie.data_align;
        while !r.is_empty() {
            let op = r.u8();
            let low = (op & 0x3f) as u64;
            let mut advance = 0;
            match op {
                0x40..=0x7f => advance = low,
                0x80..=0xbf => {
                    let offset = r.uleb() as i64 * align;
                    self.set(low, Rule::Offset(offset));
                }
                0xc0..=0xff => self.restore(low),
                0x02 => advance = r.uint(1),
                0x03 => advance = r.uint(2),
                0x04 => advance = r.uint(4),
                0x05 => {
                    let (register, offset) = (r.uleb(), r.uleb() as i64);
                    self.set(register, Rule::Offset(offset * align));
                }
                0x06 => self.restore(r.uleb()),
                0x07 => self.set(r.uleb(), Rule::Undefined),
                0x08 => self.set(r.uleb(), Rule::Same),
                0x09 => {
                    let (register, _) = (r.uleb(), r.uleb());
                    self.set(register, Rule::Register);
                }
                0x0a => self.stack.push(self.row),
                0x0b => self.row = self.stack.pop().unwrap_or(self.row),
                0x0c => self.set_cfa(Some(r.uleb()), Some(r.uleb() as i64)),
                0x0d => self.set_cfa(Some(r.uleb()), None),
                0x0e => self.set_cfa(None, Some(r.uleb() as i64)),
                0x0f => {
                    self.row.cfa = Cfa::Expression;
                    let size = r.uleb();
                    r.skip(size);
                }
                0x10 | 0x16 => {
                    let (register, size) = (r.uleb(), r.uleb());
                    self.set(register, Rule::Expression);
                    r.skip(size);
                }
                0x11 => {
                    let (register, offset) = (r.uleb(), r.sleb());
                    self.set(register, Rule::Offset(offset * align));
                }
                0x12 => self.set_cfa(Some(r.uleb()), Some(r.sleb() * align)),
                0x13 => self.set_cfa(None, Some(r.sleb() * align)),
                0x2e => {
                    r.uleb();
                }
                _ => {} // no operands: padding, and on arm64 the signing of return addresses
            }
            self.at += advance * self.cie.code_align;
            if self.at > target {
                return;
            }
        }
    }
}

impl Elf {
    pub fn sp_register(&self) -> u64 {
        if self.machine == AARCH64 { 31 } else { 7 }
    }

    pub fn fp_register(&self) -> u64 {
        if self.machine == AARCH64 { 29 } else { 6 }
    }

    pub fn fde(&self, address: u64) -> Option<&Fde> {
        let fdes = self.fdes.get_or_init(|| read_fdes(self));
        let after = fdes.partition_point(|f| f.start <= address);
        fdes.get(after.checked_sub(1)?).filter(|f| address < f.end)
    }

    pub fn unwind_row(&self, address: u64) -> Option<Row> {
        let fde = self.fde(address)?;
        let (section, data) = self.section(".eh_frame")?;
        let cie = read_cie(section, data, fde.cie);
        let empty = Row { cfa: Cfa::Register(0, 0), fp: Rule::Same, ra: Rule::Same };
        let mut m =
            Machine { cie: &cie, fp_register: self.fp_register(), row: empty, initial: empty, stack: Vec::new(), at: fde.start };
        m.run(cie.code, address);
        m.initial = m.row;
        m.run(Reader::new(&data[..fde.code_end], fde.code), address);
        Some(m.row)
    }
}
