//! Reads numbers from bytes. Past the end, everything is 0.

#[derive(Clone, Copy)]
pub struct Reader<'a> {
    pub data: &'a [u8],
    pub pos: usize,
}

impl<'a> Reader<'a> {
    pub fn new(data: &'a [u8], pos: usize) -> Self {
        Reader { data, pos: pos.min(data.len()) }
    }

    /// Splits off a reader for the next `size` bytes, and continues after them.
    pub fn take(&mut self, size: u64) -> Reader<'a> {
        let end = (self.pos as u64).saturating_add(size).min(self.data.len() as u64) as usize;
        let part = Reader { data: &self.data[..end], pos: self.pos };
        self.pos = end;
        part
    }

    pub fn skip(&mut self, size: u64) {
        self.take(size);
    }

    pub fn is_empty(&self) -> bool {
        self.pos >= self.data.len()
    }

    /// A little-endian number of up to 8 bytes.
    pub fn uint(&mut self, size: usize) -> u64 {
        let Some(bytes) = self.data.get(self.pos..self.pos + size) else {
            self.pos = self.data.len();
            return 0;
        };
        self.pos += size;
        bytes.iter().rev().fold(0, |value, &b| value << 8 | b as u64)
    }

    pub fn u8(&mut self) -> u8 {
        self.uint(1) as u8
    }

    pub fn uleb(&mut self) -> u64 {
        let (mut value, mut shift) = (0, 0);
        loop {
            let byte = self.u8();
            if shift < 64 {
                value |= ((byte & 0x7f) as u64) << shift;
            }
            shift += 7;
            if byte & 0x80 == 0 {
                return value;
            }
        }
    }

    pub fn sleb(&mut self) -> i64 {
        let (mut value, mut shift) = (0i64, 0);
        loop {
            let byte = self.u8();
            if shift < 64 {
                value |= ((byte & 0x7f) as i64) << shift;
            }
            shift += 7;
            if byte & 0x80 == 0 {
                return if byte & 0x40 != 0 && shift < 64 { value | -1 << shift } else { value };
            }
        }
    }

    /// Text up to the next zero byte.
    pub fn string(&mut self) -> String {
        let rest = &self.data[self.pos..];
        let length = rest.iter().position(|&b| b == 0).unwrap_or(rest.len());
        self.pos = (self.pos + length + 1).min(self.data.len());
        String::from_utf8_lossy(&rest[..length]).into_owned()
    }
}
