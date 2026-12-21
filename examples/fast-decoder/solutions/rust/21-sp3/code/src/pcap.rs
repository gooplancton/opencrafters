//! The pcap file format: a 24-byte global header followed by records, each a
//! 16-byte record header and the captured bytes of one packet.

pub struct Capture {
    pub little_endian: bool,
    pub nanos: bool,
    pub version: (u16, u16),
    pub snaplen: u32,
    pub link_type: u32,
    pub records: Vec<Record>,
}

pub struct Record {
    pub ts_sec: u32,
    pub ts_frac: u32,
    pub caplen: u32,
    pub len: u32,
    pub data: Vec<u8>,
}

struct Reader<'a> {
    data: &'a [u8],
    little_endian: bool,
}

impl Reader<'_> {
    fn u16(&self, at: usize) -> u16 {
        let b = [self.data[at], self.data[at + 1]];
        if self.little_endian { u16::from_le_bytes(b) } else { u16::from_be_bytes(b) }
    }

    fn u32(&self, at: usize) -> u32 {
        let b = [self.data[at], self.data[at + 1], self.data[at + 2], self.data[at + 3]];
        if self.little_endian { u32::from_le_bytes(b) } else { u32::from_be_bytes(b) }
    }
}

pub fn parse(data: &[u8]) -> Result<Capture, String> {
    if data.len() < 24 {
        return Err("file is too short to be a pcap capture".into());
    }
    let magic_le = u32::from_le_bytes([data[0], data[1], data[2], data[3]]);
    let magic_be = u32::from_be_bytes([data[0], data[1], data[2], data[3]]);
    let (little_endian, nanos) = match (magic_le, magic_be) {
        (0xa1b2c3d4, _) => (true, false),
        (0xa1b23c4d, _) => (true, true),
        (_, 0xa1b2c3d4) => (false, false),
        (_, 0xa1b23c4d) => (false, true),
        _ => return Err(format!("not a pcap file (magic number {magic_le:#010x})")),
    };
    let r = Reader { data, little_endian };
    let mut capture = Capture {
        little_endian,
        nanos,
        version: (r.u16(4), r.u16(6)),
        snaplen: r.u32(16),
        link_type: r.u32(20),
        records: Vec::new(),
    };

    let mut pos = 24;
    while pos + 16 <= data.len() {
        let caplen = r.u32(pos + 8);
        let start = pos + 16;
        let end = start + caplen as usize;
        if end > data.len() {
            return Err(format!("record at offset {pos} is truncated"));
        }
        capture.records.push(Record {
            ts_sec: r.u32(pos),
            ts_frac: r.u32(pos + 4),
            caplen,
            len: r.u32(pos + 12),
            data: data[start..end].to_vec(),
        });
        pos = end;
    }
    Ok(capture)
}
