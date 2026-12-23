//! Decodes the segments in the data codewords.

const ALPHANUMERIC: &[u8; 45] = b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:";

struct Bits<'a> {
    data: &'a [u8],
    pos: usize,
}

impl Bits<'_> {
    fn left(&self) -> usize {
        self.data.len() * 8 - self.pos
    }

    fn take(&mut self, count: usize) -> Result<usize, String> {
        if self.left() < count {
            return Err("a segment is longer than the data".into());
        }
        let mut value = 0;
        for _ in 0..count {
            value = value << 1 | (self.data[self.pos / 8] >> (7 - self.pos % 8) & 1) as usize;
            self.pos += 1;
        }
        Ok(value)
    }
}

pub fn decode(data: &[u8], version: usize) -> Result<Vec<u8>, String> {
    let mut bits = Bits { data, pos: 0 };
    let mut text = Vec::new();
    let large = version >= 10;
    // With fewer than 4 bits left, there's no room for another mode (or a whole terminator).
    while bits.left() >= 4 {
        match bits.take(4)? {
            0b0000 => break,
            0b0001 => {
                let mut count = bits.take(if large { 12 } else { 10 })?;
                while count > 0 {
                    let digits = count.min(3);
                    let value = bits.take(3 * digits + 1)?;
                    if value >= 10usize.pow(digits as u32) {
                        return Err("invalid digits".into());
                    }
                    text.extend(format!("{value:0digits$}").bytes());
                    count -= digits;
                }
            }
            0b0010 => {
                let mut count = bits.take(if large { 11 } else { 9 })?;
                while count >= 2 {
                    let value = bits.take(11)?;
                    text.push(character(value / 45)?);
                    text.push(character(value % 45)?);
                    count -= 2;
                }
                if count == 1 {
                    text.push(character(bits.take(6)?)?);
                }
            }
            0b0100 => {
                let count = bits.take(if large { 16 } else { 8 })?;
                for _ in 0..count {
                    text.push(bits.take(8)? as u8);
                }
            }
            mode => return Err(format!("unsupported mode {mode:04b}")),
        }
    }
    Ok(text)
}

fn character(value: usize) -> Result<u8, String> {
    ALPHANUMERIC.get(value).copied().ok_or_else(|| "invalid character".into())
}
