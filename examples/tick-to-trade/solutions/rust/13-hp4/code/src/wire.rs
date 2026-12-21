//! Market data decoding and order encoding (little-endian).

pub enum Message {
    Reference { symbol: u16, price: i64 },
    Quote { symbol: u16, bid_price: i64, bid_qty: u32, ask_price: i64, ask_qty: u32 },
}

pub struct PacketReader<'a> {
    pub seq: u64,
    data: &'a [u8],
}

fn u16_at(b: &[u8], i: usize) -> u16 {
    u16::from_le_bytes([b[i], b[i + 1]])
}
fn u32_at(b: &[u8], i: usize) -> u32 {
    u32::from_le_bytes(b[i..i + 4].try_into().unwrap())
}
fn i64_at(b: &[u8], i: usize) -> i64 {
    i64::from_le_bytes(b[i..i + 8].try_into().unwrap())
}

impl<'a> PacketReader<'a> {
    pub fn new(packet: &'a [u8]) -> Option<Self> {
        if packet.len() < 16 {
            return None;
        }
        Some(PacketReader { seq: i64_at(packet, 0) as u64, data: &packet[16..] })
    }

    pub fn next(&mut self) -> Option<Message> {
        let d = self.data;
        let (msg, len) = match *d.first()? {
            b'R' if d.len() >= 11 => (Message::Reference { symbol: u16_at(d, 1), price: i64_at(d, 3) }, 11),
            b'Q' if d.len() >= 27 => (
                Message::Quote {
                    symbol: u16_at(d, 1),
                    bid_price: i64_at(d, 3),
                    bid_qty: u32_at(d, 11),
                    ask_price: i64_at(d, 15),
                    ask_qty: u32_at(d, 23),
                },
                27,
            ),
            _ => return None,
        };
        self.data = &d[len..];
        Some(msg)
    }
}

pub fn new_order(id: u64, symbol: u16, side: u8, price: i64, qty: u32, md_seq: u64, rx_time: u64) -> [u8; 40] {
    let mut b = [0u8; 40];
    b[0] = b'O';
    b[1..9].copy_from_slice(&id.to_le_bytes());
    b[9..11].copy_from_slice(&symbol.to_le_bytes());
    b[11] = side;
    b[12..20].copy_from_slice(&price.to_le_bytes());
    b[20..24].copy_from_slice(&qty.to_le_bytes());
    b[24..32].copy_from_slice(&md_seq.to_le_bytes());
    b[32..40].copy_from_slice(&rx_time.to_le_bytes());
    b
}
