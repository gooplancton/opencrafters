//! A tick-to-trade engine: market data in over UDP, orders out over TCP.
//!
//! One busy-polling thread does everything, pinned to a dedicated CPU with
//! real-time priority, with its memory locked and its state on huge pages.

mod os;
mod wire;

use std::collections::HashMap;
use std::io::{ErrorKind, Read, Write};
use std::net::{TcpStream, UdpSocket};
use std::os::fd::AsRawFd;
use std::process;

use wire::{Message, PacketReader};

fn fail(msg: impl std::fmt::Display) -> ! {
    eprintln!("error: {msg}");
    process::exit(1);
}

fn parse_args() -> (String, HashMap<String, String>) {
    let mut args = std::env::args().skip(1);
    let command = args.next().unwrap_or_else(|| fail("usage: your_program.sh <md|trade> --name value ..."));
    let mut opts = HashMap::new();
    while let Some(key) = args.next() {
        let key = key.trim_start_matches("--").to_string();
        let value = args.next().unwrap_or_else(|| fail(format!("missing value for --{key}")));
        opts.insert(key, value);
    }
    (command, opts)
}

fn opt<T: std::str::FromStr>(opts: &HashMap<String, String>, key: &str) -> Option<T> {
    opts.get(key).map(|v| v.parse().unwrap_or_else(|_| fail(format!("invalid --{key}"))))
}

fn main() {
    let (command, opts) = parse_args();
    let md_port: u16 = opt(&opts, "md-port").unwrap_or_else(|| fail("--md-port is required"));
    match command.as_str() {
        "md" => print_market_data(md_port),
        "trade" => trade(md_port, &opts),
        other => fail(format!("unknown command {other}")),
    }
}

fn print_market_data(port: u16) {
    let socket = UdpSocket::bind(("127.0.0.1", port)).unwrap_or_else(|e| fail(e));
    println!("ready");
    let mut buf = [0u8; 2048];
    loop {
        let len = socket.recv(&mut buf).unwrap_or_else(|e| fail(e));
        let Some(mut packet) = PacketReader::new(&buf[..len]) else { continue };
        while let Some(m) = packet.next() {
            match m {
                Message::Reference { symbol, price } => println!("seq={} R sym={symbol} px={price}", packet.seq),
                Message::Quote { symbol, bid_price, bid_qty, ask_price, ask_qty } => {
                    println!("seq={} Q sym={symbol} bid={bid_qty}@{bid_price} ask={ask_qty}@{ask_price}", packet.seq)
                }
            }
        }
    }
}

const SYMBOLS: usize = 1 << 16;
const ORDER_SLOTS: usize = 1 << 16;

#[derive(Clone, Copy)]
#[repr(C)]
struct OrderSlot {
    id: u64,
    symbol: u16,
    side: u8,
    open: u32,
}

/// All trading state, in one fixed-size block: nothing grows while trading.
#[repr(C)]
struct State {
    theo: [i64; SYMBOLS],
    has_theo: [bool; SYMBOLS],
    position: [i64; SYMBOLS],
    open_buy: [i64; SYMBOLS],
    open_sell: [i64; SYMBOLS],
    orders: [OrderSlot; ORDER_SLOTS],
}

fn trade(md_port: u16, opts: &HashMap<String, String>) {
    let oe_port: u16 = opt(opts, "oe-port").unwrap_or_else(|| fail("--oe-port is required"));
    let account: String = opt(opts, "account").unwrap_or_default();
    let edge: i64 = opt(opts, "edge").unwrap_or_else(|| fail("--edge is required"));
    let max_position: i64 = opt(opts, "max-position").unwrap_or_else(|| fail("--max-position is required"));

    // Market data first, so no packet is missed once we're logged on.
    let md = UdpSocket::bind(("127.0.0.1", md_port)).unwrap_or_else(|e| fail(e));
    md.set_nonblocking(true).unwrap();
    os::enable_rx_timestamps(md.as_raw_fd()).unwrap_or_else(|e| fail(format!("SO_TIMESTAMPNS: {e}")));

    let mut oe = TcpStream::connect(("127.0.0.1", oe_port)).unwrap_or_else(|e| fail(e));
    oe.set_nodelay(true).unwrap();
    let mut logon = [b' '; 17];
    logon[0] = b'L';
    let n = account.len().min(16);
    logon[1..1 + n].copy_from_slice(&account.as_bytes()[..n]);
    oe.write_all(&logon).unwrap_or_else(|e| fail(e));
    oe.set_nonblocking(true).unwrap();

    if let Some(cpu) = opt::<usize>(opts, "cpu") {
        os::pin_to_cpu(cpu).unwrap_or_else(|e| fail(format!("pinning to CPU {cpu}: {e}")));
    }
    if let Some(priority) = opt::<i32>(opts, "rt-priority") {
        os::set_realtime(priority).unwrap_or_else(|e| fail(format!("SCHED_FIFO: {e}")));
    }
    // SAFETY: State is plain old data, and the arena is zeroed and big enough.
    let state: &mut State = unsafe { &mut *(os::huge_page_arena(std::mem::size_of::<State>()) as *mut State) };
    if let Err(e) = os::lock_memory() {
        eprintln!("warning: mlockall failed ({e}); continuing without locked memory");
    }
    os::prefault_stack();

    let mut next_id: u64 = 1;
    let mut last_seq: u64 = 0;
    let mut buf = [0u8; 2048];
    let mut inbox = [0u8; 4096];
    let mut inbox_len = 0usize;

    loop {
        // 1. Market data.
        if let Some((len, rx_time)) = os::recv_with_timestamp(md.as_raw_fd(), &mut buf) {
            if let Some(mut packet) = PacketReader::new(&buf[..len]) {
                if packet.seq > last_seq {
                    last_seq = packet.seq;
                    while let Some(m) = packet.next() {
                        match m {
                            Message::Reference { symbol, price } => {
                                state.theo[symbol as usize] = price;
                                state.has_theo[symbol as usize] = true;
                            }
                            Message::Quote { symbol, bid_price, bid_qty, ask_price, ask_qty } => {
                                let s = symbol as usize;
                                if !state.has_theo[s] {
                                    continue;
                                }
                                let theo = state.theo[s];
                                let (side, price, available, room) = if ask_qty > 0 && ask_price <= theo - edge {
                                    (b'B', ask_price, ask_qty, max_position - state.position[s] - state.open_buy[s])
                                } else if bid_qty > 0 && bid_price >= theo + edge {
                                    (b'S', bid_price, bid_qty, max_position + state.position[s] - state.open_sell[s])
                                } else {
                                    continue;
                                };
                                let qty = (available as i64).min(room);
                                if qty <= 0 {
                                    continue;
                                }
                                let id = next_id;
                                next_id += 1;
                                send_all(&mut oe, &wire::new_order(id, symbol, side, price, qty as u32, packet.seq, rx_time));
                                if side == b'B' { state.open_buy[s] += qty } else { state.open_sell[s] += qty }
                                state.orders[id as usize % ORDER_SLOTS] = OrderSlot { id, symbol, side, open: qty as u32 };
                            }
                        }
                    }
                }
            }
        }

        // 2. Execution reports.
        match oe.read(&mut inbox[inbox_len..]) {
            Ok(0) => fail("the exchange closed the connection"),
            Ok(n) => {
                inbox_len += n;
                let used = handle_executions(&inbox[..inbox_len], state);
                inbox.copy_within(used..inbox_len, 0);
                inbox_len -= used;
            }
            Err(e) if e.kind() == ErrorKind::WouldBlock => {}
            Err(e) => fail(e),
        }
        std::hint::spin_loop();
    }
}

fn send_all(stream: &mut TcpStream, mut bytes: &[u8]) {
    while !bytes.is_empty() {
        match stream.write(bytes) {
            Ok(n) => bytes = &bytes[n..],
            Err(e) if e.kind() == ErrorKind::WouldBlock => std::hint::spin_loop(),
            Err(e) => fail(e),
        }
    }
}

/// Applies complete execution reports and returns how many bytes were used.
fn handle_executions(data: &[u8], state: &mut State) -> usize {
    let mut pos = 0;
    while pos < data.len() {
        let len = match data[pos] {
            b'A' => 1,
            b'F' => 21,
            b'C' => 13,
            other => fail(format!("unknown exchange message type 0x{other:02x}")),
        };
        if pos + len > data.len() {
            break;
        }
        let msg = &data[pos..pos + len];
        if msg[0] != b'A' {
            let id = u64::from_le_bytes(msg[1..9].try_into().unwrap());
            let qty = u32::from_le_bytes(msg[9..13].try_into().unwrap());
            let slot = &mut state.orders[id as usize % ORDER_SLOTS];
            if slot.id == id {
                let s = slot.symbol as usize;
                if slot.side == b'B' {
                    state.open_buy[s] -= qty as i64;
                    if msg[0] == b'F' { state.position[s] += qty as i64 }
                } else {
                    state.open_sell[s] -= qty as i64;
                    if msg[0] == b'F' { state.position[s] -= qty as i64 }
                }
                slot.open -= qty;
            }
        }
        pos += len;
    }
    pos
}
