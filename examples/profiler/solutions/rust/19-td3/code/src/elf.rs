//! Reads executables and libraries: sections, symbols and segments.

use crate::lines::Sequence;
use crate::reader::Reader;
use crate::unwind_table::Fde;
use std::cell::OnceCell;
use std::fs;

pub const AARCH64: u16 = 183;

pub struct Function {
    pub address: u64,
    pub size: u64,
    pub name: String,
    global: bool,
}

struct Section {
    name: String,
    address: u64,
    start: usize,
    end: usize,
    link: usize, // the section with the names, for symbols
}

struct Segment {
    offset: u64,
    address: u64,
    size: u64,
}

pub struct Elf {
    pub path: String,
    data: Vec<u8>,
    pub machine: u16,
    sections: Vec<Section>,
    segments: Vec<Segment>,
    /// All functions, sorted by address.
    pub functions: Vec<Function>,
    /// The best name for each address, as indices of `functions`.
    resolvable: Vec<usize>,
    // These take longer to read, and are only needed by some commands.
    pub(crate) fdes: OnceCell<Vec<Fde>>,
    pub(crate) sequences: OnceCell<Vec<Sequence>>,
}

impl Elf {
    /// None if it isn't a 64-bit ELF file.
    pub fn open(path: &str) -> Option<Elf> {
        let data = fs::read(path).ok()?;
        if data.len() < 64 || !data.starts_with(b"\x7fELF\x02") {
            return None;
        }
        let at = |pos: usize, size: usize| Reader::new(&data, pos).uint(size);
        let machine = at(18, 2) as u16;

        let (table, count) = (at(32, 8) as usize, at(56, 2) as usize);
        let segments = (0..count)
            .map(|i| table.saturating_add(i * 56))
            .filter(|&p| at(p, 4) == 1) // PT_LOAD
            .map(|p| Segment { offset: at(p + 8, 8), address: at(p + 16, 8), size: at(p + 32, 8) })
            .collect();

        let (table, count, names) = (at(40, 8) as usize, at(60, 2) as usize, at(62, 2) as usize);
        let mut sections: Vec<Section> = (0..count)
            .map(|i| {
                let p = table.saturating_add(i * 64);
                let start = (at(p + 24, 8) as usize).min(data.len());
                let size = if at(p + 4, 4) == 8 { 0 } else { at(p + 32, 8) as usize }; // 8: not in the file
                let end = start.saturating_add(size).min(data.len());
                Section { name: String::new(), address: at(p + 16, 8), start, end, link: at(p + 40, 4) as usize }
            })
            .collect();
        if let Some(names) = sections.get(names).map(|s| s.start) {
            for (i, section) in sections.iter_mut().enumerate() {
                section.name = Reader::new(&data, names + at(table + i * 64, 4) as usize).string();
            }
        }

        let mut elf = Elf {
            path: path.to_string(),
            data,
            machine,
            sections,
            segments,
            functions: Vec::new(),
            resolvable: Vec::new(),
            fdes: OnceCell::new(),
            sequences: OnceCell::new(),
        };
        elf.load_functions();
        Some(elf)
    }

    fn find(&self, name: &str) -> Option<&Section> {
        self.sections.iter().find(|s| s.name == name && s.end > s.start)
    }

    /// The address and content of a section.
    pub fn section(&self, name: &str) -> Option<(u64, &[u8])> {
        self.find(name).map(|s| (s.address, &self.data[s.start..s.end]))
    }

    fn load_functions(&mut self) {
        let Some(table) = self.find(".symtab").or_else(|| self.find(".dynsym")) else { return };
        let Some(strings) = self.sections.get(table.link) else { return };
        let mut functions = Vec::new();
        for symbol in self.data[table.start..table.end].chunks_exact(24) {
            let mut r = Reader::new(symbol, 0);
            let (name, info, _, section) = (r.uint(4) as usize, r.u8(), r.u8(), r.uint(2));
            if info & 15 == 2 && section != 0 {
                functions.push(Function {
                    address: r.uint(8),
                    size: r.uint(8),
                    name: Reader::new(&self.data[..strings.end], strings.start + name).string(),
                    global: info >> 4 == 1,
                });
            }
        }
        functions.sort_by(|a, b| (a.address, &a.name).cmp(&(b.address, &b.name)));

        // Several names for one address: prefer a global one, then the first in the alphabet.
        let mut order: Vec<usize> = (0..functions.len()).filter(|&i| functions[i].size > 0).collect();
        order.sort_by_key(|&i| (functions[i].address, !functions[i].global, i));
        order.dedup_by_key(|i| functions[*i].address);
        self.functions = functions;
        self.resolvable = order;
    }

    pub fn resolve(&self, address: u64) -> Option<&Function> {
        let after = self.resolvable.partition_point(|&i| self.functions[i].address <= address);
        let f = &self.functions[self.resolvable[after.checked_sub(1)?]];
        (address - f.address < f.size).then_some(f)
    }

    /// From a position in the file to the address that symbols and debug info use.
    pub fn address(&self, offset: u64) -> u64 {
        let segment = self.segments.iter().find(|s| offset >= s.offset && offset - s.offset < s.size);
        segment.map_or(offset, |s| offset - s.offset + s.address)
    }
}
