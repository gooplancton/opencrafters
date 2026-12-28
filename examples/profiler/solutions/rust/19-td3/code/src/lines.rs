//! .debug_line, version 5: a program for a small machine, which prints a table
//! of addresses and their source lines.

use crate::elf::Elf;
use crate::reader::Reader;
use std::rc::Rc;

struct Row {
    address: u64,
    file: Rc<str>,
    line: i64,
}

/// Rows for a contiguous piece of code, sorted by address.
pub struct Sequence {
    end: u64,
    rows: Vec<Row>,
}

/// Reads a table of directories or files, and returns the names without directories.
fn read_entries(r: &mut Reader, line_str: &[u8], str: &[u8]) -> Vec<Rc<str>> {
    let formats: Vec<(u64, u64)> = (0..r.u8()).map(|_| (r.uleb(), r.uleb())).collect();
    let mut names = Vec::new();
    for _ in 0..r.uleb() {
        if r.is_empty() {
            break;
        }
        for &(content, form) in &formats {
            let mut text = String::new();
            match form {
                0x1f => text = Reader::new(line_str, r.uint(4) as usize).string(),
                0x0e => text = Reader::new(str, r.uint(4) as usize).string(),
                0x08 => text = r.string(),
                0x0b => r.skip(1),
                0x05 => r.skip(2),
                0x06 => r.skip(4),
                0x0f => drop(r.uleb()),
                0x1e => r.skip(16), // a checksum
                _ => {}
            }
            if content == 1 {
                names.push(text.rsplit('/').next().unwrap_or("").into()); // the path
            }
        }
    }
    names
}

fn read_unit(mut r: Reader, line_str: &[u8], str: &[u8], sequences: &mut Vec<Sequence>) {
    if r.uint(2) != 5 {
        return;
    }
    r.skip(2); // sizes of addresses and segments
    let header = r.uint(4);
    let mut program = r;
    program.skip(header);
    let instruction = r.uint(1);
    r.skip(2);
    let (line_base, line_range, opcode_base) = (r.u8() as i8 as i64, r.u8(), r.u8());
    let operands: Vec<u8> = (1..opcode_base).map(|_| r.u8()).collect();
    read_entries(&mut r, line_str, str); // directories
    let files = read_entries(&mut r, line_str, str);
    if line_range == 0 {
        return;
    }

    let unknown: Rc<str> = "??".into();
    let (mut address, mut file, mut line) = (0u64, 1usize, 1i64);
    let mut rows = Vec::new();
    let mut r = program;
    while !r.is_empty() {
        let op = r.u8();
        let mut add = false;
        match op {
            // A special opcode: advances both, and adds a row.
            _ if op >= opcode_base => {
                address += ((op - opcode_base) / line_range) as u64 * instruction;
                line += line_base + ((op - opcode_base) % line_range) as i64;
                add = true;
            }
            0 => {
                let size = r.uleb();
                let mut extended = r.take(size);
                match extended.u8() {
                    1 => {
                        // The end of the sequence.
                        if !rows.is_empty() {
                            sequences.push(Sequence { end: address, rows: std::mem::take(&mut rows) });
                        }
                        (address, file, line) = (0, 1, 1);
                    }
                    2 => address = extended.uint(8),
                    _ => {}
                }
            }
            1 => add = true,
            2 => address += r.uleb() * instruction,
            3 => line += r.sleb(),
            4 => file = r.uleb() as usize,
            8 => address += ((255 - opcode_base) / line_range) as u64 * instruction,
            9 => address += r.uint(2),
            _ => {
                for _ in 0..operands[op as usize - 1] {
                    r.uleb();
                }
            }
        }
        if add {
            rows.push(Row { address, file: files.get(file).unwrap_or(&unknown).clone(), line });
        }
    }
}

fn read_sequences(elf: &Elf) -> Vec<Sequence> {
    let content = |name| elf.section(name).map_or(&[][..], |(_, data)| data);
    let (line_str, str) = (content(".debug_line_str"), content(".debug_str"));
    let mut sequences = Vec::new();
    let mut r = Reader::new(content(".debug_line"), 0);
    while !r.is_empty() {
        let length = r.uint(4);
        read_unit(r.take(length), line_str, str, &mut sequences);
    }
    sequences.sort_by_key(|s| s.rows[0].address);
    sequences
}

impl Elf {
    /// The name of the source file, and the line. `??:0` if they're unknown.
    pub fn line(&self, address: u64) -> (&str, i64) {
        let find = || {
            let sequences = self.sequences.get_or_init(|| read_sequences(self));
            let after = sequences.partition_point(|s| s.rows[0].address <= address);
            let sequence = sequences.get(after.checked_sub(1)?).filter(|s| address < s.end)?;
            let after = sequence.rows.partition_point(|r| r.address <= address);
            let row = &sequence.rows[after - 1];
            Some((&*row.file, row.line))
        };
        find().unwrap_or(("??", 0))
    }
}
