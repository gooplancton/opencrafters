//! FAST transfer encoding: stop-bit encoded integers, ASCII strings and presence maps.

pub struct Reader<'a> {
    data: &'a [u8],
    pos: usize,
}

impl<'a> Reader<'a> {
    pub fn new(data: &'a [u8]) -> Self {
        Reader { data, pos: 0 }
    }

    pub fn at_end(&self) -> bool {
        self.pos >= self.data.len()
    }

    fn byte(&mut self) -> Result<u8, String> {
        let b = *self.data.get(self.pos).ok_or("unexpected end of packet")?;
        self.pos += 1;
        Ok(b)
    }

    /// Reads the 7-bit groups of one stop-bit encoded field.
    fn groups(&mut self) -> Result<Vec<u8>, String> {
        let mut out = Vec::new();
        loop {
            let b = self.byte()?;
            out.push(b & 0x7f);
            if b & 0x80 != 0 {
                return Ok(out);
            }
        }
    }

    pub fn uint(&mut self) -> Result<i128, String> {
        Ok(self.groups()?.iter().fold(0i128, |acc, g| (acc << 7) | *g as i128))
    }

    pub fn int(&mut self) -> Result<i128, String> {
        let groups = self.groups()?;
        let start: i128 = if groups[0] & 0x40 != 0 { -1 } else { 0 };
        Ok(groups.iter().fold(start, |acc, g| (acc << 7) | *g as i128))
    }

    /// Nullable unsigned integer: 0 is null, everything else is off by one.
    pub fn nullable_uint(&mut self) -> Result<Option<i128>, String> {
        Ok(match self.uint()? {
            0 => None,
            v => Some(v - 1),
        })
    }

    /// Nullable signed integer: 0 is null, non-negative values are off by one.
    pub fn nullable_int(&mut self) -> Result<Option<i128>, String> {
        Ok(match self.int()? {
            0 => None,
            v if v > 0 => Some(v - 1),
            v => Some(v),
        })
    }

    pub fn ascii(&mut self, optional: bool) -> Result<Option<String>, String> {
        let groups = self.groups()?;
        if groups == [0] {
            return Ok(if optional { None } else { Some(String::new()) });
        }
        if groups == [0, 0] && optional {
            return Ok(Some(String::new()));
        }
        Ok(Some(groups.iter().map(|&b| b as char).collect()))
    }

    pub fn pmap(&mut self) -> Result<PresenceMap, String> {
        let mut bits = Vec::new();
        for group in self.groups()? {
            for i in (0..7).rev() {
                bits.push(group >> i & 1 == 1);
            }
        }
        Ok(PresenceMap { bits, next: 0 })
    }
}

pub struct PresenceMap {
    pub bits: Vec<bool>,
    next: usize,
}

impl PresenceMap {
    pub fn empty() -> Self {
        PresenceMap { bits: Vec::new(), next: 0 }
    }

    /// The next bit; bits beyond the end of the map are 0.
    pub fn next_bit(&mut self) -> bool {
        let bit = self.bits.get(self.next).copied().unwrap_or(false);
        self.next += 1;
        bit
    }

    pub fn to_bit_string(&self) -> String {
        self.bits.iter().map(|&b| if b { '1' } else { '0' }).collect()
    }
}
