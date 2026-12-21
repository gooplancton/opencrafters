//! The reference strategy: what a correct program sends for each packet.

use std::collections::HashMap;

use crate::protocol::{MdMessage, Order, Packet};

#[derive(Default)]
struct OrderState {
    symbol: u16,
    side: u8,
    open: u32,
}

#[derive(Default)]
pub struct Model {
    pub edge: i64,
    pub max_position: i64,
    last_seq: Option<u64>,
    theo: HashMap<u16, i64>,
    position: HashMap<u16, i64>,
    open_buy: HashMap<u16, i64>,
    open_sell: HashMap<u16, i64>,
    orders: HashMap<u64, OrderState>,
    next_id: u64,
    /// Ignore packets whose sequence number isn't higher than the last one (stage st5).
    pub drop_stale: bool,
}

impl Model {
    pub fn new(edge: i64, max_position: i64, drop_stale: bool) -> Self {
        Model { edge, max_position, next_id: 1, drop_stale, ..Default::default() }
    }

    /// Orders the program must send in response to a packet.
    pub fn on_packet(&mut self, packet: &Packet) -> Vec<Order> {
        if self.drop_stale {
            if let Some(last) = self.last_seq {
                if packet.seq <= last {
                    return vec![];
                }
            }
            self.last_seq = Some(packet.seq);
        }
        let mut out = Vec::new();
        for m in &packet.messages {
            match *m {
                MdMessage::Reference { symbol, price } => {
                    self.theo.insert(symbol, price);
                }
                MdMessage::Quote { symbol, bid_price, bid_qty, ask_price, ask_qty } => {
                    let Some(&theo) = self.theo.get(&symbol) else { continue };
                    let position = *self.position.get(&symbol).unwrap_or(&0);
                    let (side, price, available, room) = if ask_qty > 0 && ask_price <= theo - self.edge {
                        (b'B', ask_price, ask_qty, self.max_position - position - self.open_buy.get(&symbol).unwrap_or(&0))
                    } else if bid_qty > 0 && bid_price >= theo + self.edge {
                        (b'S', bid_price, bid_qty, self.max_position + position - self.open_sell.get(&symbol).unwrap_or(&0))
                    } else {
                        continue;
                    };
                    let qty = (available as i64).min(room);
                    if qty <= 0 {
                        continue;
                    }
                    let order = Order { client_order_id: self.next_id, symbol, side, price, qty: qty as u32, md_seq: packet.seq };
                    self.next_id += 1;
                    *(if side == b'B' { &mut self.open_buy } else { &mut self.open_sell }).entry(symbol).or_default() += qty;
                    self.orders.insert(order.client_order_id, OrderState { symbol, side, open: qty as u32 });
                    out.push(order);
                }
            }
        }
        out
    }

    /// Applies the exchange's response to an order: a fill of `filled` and a
    /// cancel of the rest (IOC).
    pub fn on_execution(&mut self, client_order_id: u64, filled: u32) {
        let Some(o) = self.orders.remove(&client_order_id) else { return };
        let sign = if o.side == b'B' { 1 } else { -1 };
        *self.position.entry(o.symbol).or_default() += sign * filled as i64;
        *(if o.side == b'B' { &mut self.open_buy } else { &mut self.open_sell }).entry(o.symbol).or_default() -= o.open as i64;
    }

    pub fn position(&self, symbol: u16) -> i64 {
        *self.position.get(&symbol).unwrap_or(&0)
    }
}
