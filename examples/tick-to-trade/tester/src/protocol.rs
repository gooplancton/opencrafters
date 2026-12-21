//! Wire formats. Everything is little-endian.
//!
//! Market data (UDP, tester -> program), one packet:
//!   header   seq u64, send_time u64 (CLOCK_REALTIME, ns)            16 bytes
//!   then one or more messages, back to back:
//!   'R' reference price: symbol u16, price i64                       11 bytes
//!   'Q' quote: symbol u16, bid_price i64, bid_qty u32,
//!              ask_price i64, ask_qty u32                            27 bytes
//!
//! Order entry (TCP), program -> exchange:
//!   'L' logon: account [16] (ASCII, space padded)                    17 bytes
//!   'O' new order: client_order_id u64, symbol u16, side u8 (B/S),
//!       price i64, qty u32, md_seq u64, rx_time u64                  40 bytes
//! exchange -> program:
//!   'A' logon accepted                                                1 byte
//!   'F' fill: client_order_id u64, qty u32, price i64                21 bytes
//!   'C' canceled: client_order_id u64, qty u32                       13 bytes

pub const LOGON_LEN: usize = 17;
pub const ORDER_LEN: usize = 40;

#[derive(Clone, Debug, PartialEq)]
pub enum MdMessage {
    Reference { symbol: u16, price: i64 },
    Quote { symbol: u16, bid_price: i64, bid_qty: u32, ask_price: i64, ask_qty: u32 },
}

#[derive(Clone, Debug)]
pub struct Packet {
    pub seq: u64,
    pub messages: Vec<MdMessage>,
}

impl Packet {
    pub fn encode(&self, send_time: u64) -> Vec<u8> {
        let mut b = Vec::with_capacity(16 + 27 * self.messages.len());
        b.extend_from_slice(&self.seq.to_le_bytes());
        b.extend_from_slice(&send_time.to_le_bytes());
        for m in &self.messages {
            match *m {
                MdMessage::Reference { symbol, price } => {
                    b.push(b'R');
                    b.extend_from_slice(&symbol.to_le_bytes());
                    b.extend_from_slice(&price.to_le_bytes());
                }
                MdMessage::Quote { symbol, bid_price, bid_qty, ask_price, ask_qty } => {
                    b.push(b'Q');
                    b.extend_from_slice(&symbol.to_le_bytes());
                    b.extend_from_slice(&bid_price.to_le_bytes());
                    b.extend_from_slice(&bid_qty.to_le_bytes());
                    b.extend_from_slice(&ask_price.to_le_bytes());
                    b.extend_from_slice(&ask_qty.to_le_bytes());
                }
            }
        }
        b
    }

    /// The lines the `md` command must print for this packet.
    pub fn md_lines(&self) -> Vec<String> {
        self.messages
            .iter()
            .map(|m| match *m {
                MdMessage::Reference { symbol, price } => format!("seq={} R sym={} px={}", self.seq, symbol, price),
                MdMessage::Quote { symbol, bid_price, bid_qty, ask_price, ask_qty } => format!(
                    "seq={} Q sym={} bid={}@{} ask={}@{}",
                    self.seq, symbol, bid_qty, bid_price, ask_qty, ask_price
                ),
            })
            .collect()
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Order {
    pub client_order_id: u64,
    pub symbol: u16,
    pub side: u8,
    pub price: i64,
    pub qty: u32,
    pub md_seq: u64,
}

pub struct ReceivedOrder {
    pub order: Order,
    pub rx_time: u64,
    pub fill_qty: u32,
    pub received_at: std::time::Instant,
    pub received_realtime: u64,
}

pub fn decode_order(b: &[u8; ORDER_LEN]) -> Result<(Order, u64), String> {
    if b[0] != b'O' {
        return Err(format!("expected a new order message (type 'O'), got type byte 0x{:02x}", b[0]));
    }
    let u64_at = |i: usize| u64::from_le_bytes(b[i..i + 8].try_into().unwrap());
    let side = b[11];
    if side != b'B' && side != b'S' {
        return Err(format!("order side must be 'B' or 'S', got 0x{side:02x}"));
    }
    Ok((
        Order {
            client_order_id: u64_at(1),
            symbol: u16::from_le_bytes([b[9], b[10]]),
            side,
            price: u64_at(12) as i64,
            qty: u32::from_le_bytes(b[20..24].try_into().unwrap()),
            md_seq: u64_at(24),
        },
        u64_at(32),
    ))
}

pub fn fill(client_order_id: u64, qty: u32, price: i64) -> Vec<u8> {
    let mut b = vec![b'F'];
    b.extend_from_slice(&client_order_id.to_le_bytes());
    b.extend_from_slice(&qty.to_le_bytes());
    b.extend_from_slice(&price.to_le_bytes());
    b
}

pub fn cancel(client_order_id: u64, qty: u32) -> Vec<u8> {
    let mut b = vec![b'C'];
    b.extend_from_slice(&client_order_id.to_le_bytes());
    b.extend_from_slice(&qty.to_le_bytes());
    b
}

impl std::fmt::Display for Order {
    fn fmt(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
        write!(
            f,
            "#{} {} sym={} {}@{} (md_seq={})",
            self.client_order_id,
            if self.side == b'B' { "BUY" } else { "SELL" },
            self.symbol,
            self.qty,
            self.price,
            self.md_seq
        )
    }
}

pub fn realtime_ns() -> u64 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_nanos() as u64
}
