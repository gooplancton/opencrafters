//! The test for each stage.

use std::thread;
use std::time::{Duration, Instant};

use crate::harness::{free_udp_port, wait_for_ready, Exchange, Fail, FillPolicy, MarketData, Program, Session};
use crate::log::Logger;
use crate::procfs;
use crate::protocol::{MdMessage, Packet, ReceivedOrder};
use crate::rng::Rng;
use crate::strategy::Model;

pub struct Ctx<'a> {
    pub log: &'a Logger,
    pub repo_dir: &'a str,
    pub rng: &'a mut Rng,
}

const ACCOUNTS: &[&str] = &["ALPHA01", "QUANT7", "HFTDESK", "MM-EU-3", "ARB42"];

// ---------------------------------------------------------------- scenarios

/// A market with a few symbols whose true value drifts around.
struct Market {
    symbols: Vec<u16>,
    theo: Vec<i64>,
    seq: u64,
}

impl Market {
    fn new(rng: &mut Rng) -> Market {
        let n = rng.range(2, 5) as usize;
        let mut symbols: Vec<u16> = Vec::new();
        while symbols.len() < n {
            let s = rng.range(1, 999) as u16;
            if !symbols.contains(&s) {
                symbols.push(s);
            }
        }
        let theo = symbols.iter().map(|_| rng.irange(500, 50_000)).collect();
        Market { symbols, theo, seq: rng.range(1, 1_000_000) }
    }

    fn next_seq(&mut self) -> u64 {
        self.seq += 1;
        self.seq
    }

    fn reference(&mut self, i: usize, rng: &mut Rng) -> MdMessage {
        self.theo[i] += rng.irange(-3, 3);
        MdMessage::Reference { symbol: self.symbols[i], price: self.theo[i] }
    }

    /// A quote around the true value; `trigger` makes it cross the edge on one side.
    fn quote(&self, i: usize, rng: &mut Rng, edge: i64, trigger: Option<bool>) -> MdMessage {
        let theo = self.theo[i];
        let half = rng.irange(1, 4);
        let mid = match trigger {
            Some(true) => theo - edge - half + rng.irange(-6, 0) * rng.irange(0, 1), // ask <= theo - edge
            Some(false) => theo + edge + half + rng.irange(0, 6) * rng.irange(0, 1), // bid >= theo + edge
            None => theo + rng.irange(-(edge + 8), edge + 8),
        };
        let qty = |rng: &mut Rng| if rng.chance(0.08) { 0 } else { rng.range(1, 25) as u32 };
        MdMessage::Quote { symbol: self.symbols[i], bid_price: mid - half, bid_qty: qty(rng), ask_price: mid + half, ask_qty: qty(rng) }
    }

    /// A quote that never crosses the edge.
    fn quiet_quote(&self, i: usize, rng: &mut Rng, edge: i64) -> MdMessage {
        let theo = self.theo[i];
        let half = rng.irange(1, (edge - 1).max(1));
        MdMessage::Quote { symbol: self.symbols[i], bid_price: theo - half, bid_qty: 5, ask_price: theo + half, ask_qty: 5 }
    }

    fn random_packet(&mut self, rng: &mut Rng, edge: i64) -> Packet {
        let mut messages = Vec::new();
        for _ in 0..rng.range(1, 3) {
            let i = rng.next() as usize % self.symbols.len();
            if rng.chance(0.25) {
                messages.push(self.reference(i, rng));
            } else {
                let trigger = if rng.chance(0.4) { Some(rng.chance(0.5)) } else { None };
                messages.push(self.quote(i, rng, edge, trigger));
            }
        }
        Packet { seq: self.next_seq(), messages }
    }

    /// Reference prices for every symbol.
    fn references(&mut self, rng: &mut Rng) -> Packet {
        let messages = (0..self.symbols.len()).map(|i| self.reference(i, rng)).collect();
        Packet { seq: self.next_seq(), messages }
    }

    /// A packet with one quote that always triggers a 1-lot order.
    fn triggering(&mut self, rng: &mut Rng, edge: i64) -> Packet {
        let i = rng.next() as usize % self.symbols.len();
        let theo = self.theo[i];
        let buy = rng.chance(0.5);
        let q = if buy {
            MdMessage::Quote { symbol: self.symbols[i], bid_price: theo - edge - 2, bid_qty: 1, ask_price: theo - edge, ask_qty: 1 }
        } else {
            MdMessage::Quote { symbol: self.symbols[i], bid_price: theo + edge, bid_qty: 1, ask_price: theo + edge + 2, ask_qty: 1 }
        };
        Packet { seq: self.next_seq(), messages: vec![q] }
    }
}

struct Trading {
    program: Program,
    session: Session,
    md: MarketData,
    edge: i64,
    /// One market per session, so sequence numbers keep increasing.
    market: Market,
}

fn start_trading(cx: &mut Ctx, max_position: i64, policy: FillPolicy, extra: &[String]) -> Result<Trading, Fail> {
    let md_port = free_udp_port();
    let exchange = Exchange::new();
    let account = *cx.rng.pick(ACCOUNTS);
    let edge = cx.rng.irange(2, 9);
    let mut args: Vec<String> = [
        "trade", "--md-port", &md_port.to_string(), "--oe-port", &exchange.port.to_string(), "--account", account,
        "--edge", &edge.to_string(), "--max-position", &max_position.to_string(),
    ]
    .iter()
    .map(|s| s.to_string())
    .collect();
    args.extend(extra.iter().cloned());
    let mut program = Program::spawn(cx.log, cx.repo_dir, &args)?;
    let session = exchange.accept(cx.log, &mut program, account, policy)?;
    // The program binds its market data socket before logging on, but give
    // it a moment to finish setting up.
    thread::sleep(Duration::from_millis(100));
    let market = Market::new(cx.rng);
    Ok(Trading { program, session, md: MarketData::new(md_port), edge, market })
}

/// Sends packets one at a time and checks every order against the model.
fn trade_and_check(cx: &mut Ctx, t: &mut Trading, model: &mut Model, packets: &[Packet]) -> Result<usize, Fail> {
    let mut count = 0;
    for p in packets {
        t.md.send(p);
        for want in model.on_packet(p) {
            let got = t
                .session
                .next_order(&mut t.program, Duration::from_secs(3))?
                .ok_or_else(|| format!("After market data packet seq={}, expected order {want}, but no order arrived", p.seq))?;
            if got.order != want {
                return Err(format!("After market data packet seq={}:\nExpected order {want}\nReceived order {}", p.seq, got.order));
            }
            count += 1;
            if count <= 25 {
                let fill = if got.fill_qty > 0 { format!(" (filled {})", got.fill_qty) } else { String::new() };
                cx.log.success(&format!("✓ Received order {}{fill}", got.order));
            } else if count == 26 {
                cx.log.success("✓ (further orders are checked silently)");
            }
            model.on_execution(want.client_order_id, got.fill_qty);
        }
        // No other orders may follow; this also leaves time to process executions.
        if let Some(extra) = t.session.next_order(&mut t.program, Duration::from_millis(15))? {
            return Err(format!("After market data packet seq={}, received an unexpected order {}", p.seq, extra.order));
        }
    }
    Ok(count)
}

// ---------------------------------------------------------------- base stages

pub fn lg1(cx: &mut Ctx) -> Result<(), Fail> {
    let mut t = start_trading(cx, 100, FillPolicy::CancelAll, &[])?;
    thread::sleep(Duration::from_millis(300));
    if let Some(e) = t.program.exited() {
        return Err(e);
    }
    cx.log.success("✓ Your program stays connected");
    Ok(())
}

pub fn md2(cx: &mut Ctx) -> Result<(), Fail> {
    let port = free_udp_port();
    let mut program = Program::spawn(cx.log, cx.repo_dir, &["md".into(), "--md-port".into(), port.to_string()])?;
    wait_for_ready(cx.log, &mut program)?;
    let md = MarketData::new(port);
    let mut market = Market::new(cx.rng);
    let mut packets = vec![market.references(cx.rng)];
    for _ in 0..cx.rng.range(10, 20) {
        packets.push(market.random_packet(cx.rng, 5));
    }
    cx.log.info(&format!("Sending {} market data packets", packets.len()));
    let mut expected = Vec::new();
    for p in &packets {
        md.send(p);
        expected.extend(p.md_lines());
        thread::sleep(Duration::from_millis(2));
    }
    for (i, want) in expected.iter().enumerate() {
        let got = program.read_line(Duration::from_secs(3)).map_err(|e| format!("Expected line {} to be {want:?}: {e}", i + 1))?;
        if got.trim_end() != want {
            return Err(format!("Line {} is wrong.\nExpected: {want:?}\nReceived: {got:?}", i + 1));
        }
    }
    cx.log.success(&format!("✓ All {} messages decoded correctly", expected.len()));
    Ok(())
}

pub fn sg3(cx: &mut Ctx) -> Result<(), Fail> {
    let mut t = start_trading(cx, 1_000_000, FillPolicy::CancelAll, &[])?;
    let mut model = Model::new(t.edge, 1_000_000, false);
    let mut market = std::mem::replace(&mut t.market, Market::new(cx.rng));
    // Some quotes arrive before the symbol has a reference price: no trading on those.
    let mut packets = vec![];
    for _ in 0..3 {
        packets.push(market.random_packet(cx.rng, t.edge));
    }
    packets.push(market.references(cx.rng));
    for _ in 0..cx.rng.range(40, 60) {
        packets.push(market.random_packet(cx.rng, t.edge));
    }
    cx.log.info(&format!("Sending {} market data packets (edge = {})", packets.len(), t.edge));
    let n = trade_and_check(cx, &mut t, &mut model, &packets)?;
    cx.log.success(&format!("✓ Received all {n} expected orders, and no others"));
    Ok(())
}

pub fn ps4(cx: &mut Ctx) -> Result<(), Fail> {
    let max_position = cx.rng.irange(5, 30);
    let policy = FillPolicy::Random(cx.rng.next());
    let mut t = start_trading(cx, max_position, policy, &[])?;
    let mut model = Model::new(t.edge, max_position, false);
    let mut market = std::mem::replace(&mut t.market, Market::new(cx.rng));
    let mut packets = vec![market.references(cx.rng)];
    for _ in 0..cx.rng.range(60, 80) {
        packets.push(market.random_packet(cx.rng, t.edge));
    }
    cx.log.info(&format!("Sending {} market data packets (edge = {}, max position = {})", packets.len(), t.edge, max_position));
    let n = trade_and_check(cx, &mut t, &mut model, &packets)?;
    let positions: Vec<String> = market.symbols.iter().map(|s| format!("{s}: {}", model.position(*s))).collect();
    cx.log.success(&format!("✓ Received all {n} expected orders (final positions: {})", positions.join(", ")));
    Ok(())
}

pub fn st5(cx: &mut Ctx) -> Result<(), Fail> {
    let max_position = cx.rng.irange(10, 40);
    let policy = FillPolicy::Random(cx.rng.next());
    let mut t = start_trading(cx, max_position, policy, &[])?;
    let mut model = Model::new(t.edge, max_position, true);
    let mut market = std::mem::replace(&mut t.market, Market::new(cx.rng));
    let mut packets = vec![market.references(cx.rng)];
    let mut stale = 0;
    for _ in 0..cx.rng.range(60, 80) {
        let p = market.random_packet(cx.rng, t.edge);
        if cx.rng.chance(0.15) && packets.len() > 3 {
            // Reordered: this packet overtakes the previous one.
            let previous = packets.pop().unwrap();
            packets.push(p);
            packets.push(previous);
            stale += 1;
        } else if cx.rng.chance(0.1) {
            // Duplicate of an earlier packet (e.g. from the other feed line).
            let i = packets.len() - 1 - (cx.rng.next() as usize % packets.len().min(5));
            let dup = packets[i].clone();
            packets.push(p);
            packets.push(dup);
            stale += 1;
        } else {
            packets.push(p);
        }
    }
    cx.log.info(&format!("Sending {} market data packets, {stale} of them stale", packets.len()));
    let n = trade_and_check(cx, &mut t, &mut model, &packets)?;
    cx.log.success(&format!("✓ Received all {n} expected orders, and none on stale data"));
    Ok(())
}

// ---------------------------------------------------------------- latency

fn percentile(sorted: &[u64], p: f64) -> u64 {
    sorted[((sorted.len() as f64 * p) as usize).min(sorted.len() - 1)]
}

fn spin_until(t: Instant) {
    while Instant::now() < t {
        std::hint::spin_loop();
    }
}

/// Sends `n` triggering packets every `interval` and returns all orders.
fn blast(cx: &mut Ctx, t: &mut Trading, n: usize, interval: Duration) -> Result<Vec<ReceivedOrder>, Fail> {
    let refs = t.market.references(cx.rng);
    t.md.send(&refs);
    thread::sleep(Duration::from_millis(50));
    let edge = t.edge;
    let packets: Vec<Packet> = (0..n).map(|_| t.market.triggering(cx.rng, edge)).collect();
    let start = Instant::now();
    for (i, p) in packets.iter().enumerate() {
        spin_until(start + interval * i as u32);
        t.md.send(p);
    }
    let mut orders = Vec::with_capacity(n);
    while orders.len() < n {
        match t.session.next_order(&mut t.program, Duration::from_secs(5))? {
            Some(o) => orders.push(o),
            None => return Err(format!("Expected {n} orders (one per packet), received {} within 5s of the last packet", orders.len())),
        }
    }
    for (o, p) in orders.iter().zip(&packets) {
        if o.order.md_seq != p.seq {
            return Err(format!("Expected an order for packet seq={}, received {}", p.seq, o.order));
        }
    }
    Ok(orders)
}

fn latencies(t: &Trading, orders: &[ReceivedOrder]) -> Vec<u64> {
    let sent = t.md.sent_at.lock().unwrap();
    let mut l: Vec<u64> = orders.iter().map(|o| o.received_at.duration_since(sent[&o.order.md_seq].0).as_nanos() as u64).collect();
    l.sort_unstable();
    l
}

/// Measures the tester's own UDP -> TCP round trip with a minimal echo
/// thread, so thresholds adapt to the machine (and to Docker or VMs).
fn baseline(n: usize, interval: Duration) -> Vec<u64> {
    use std::io::{Read, Write};
    let udp = std::net::UdpSocket::bind("127.0.0.1:0").unwrap();
    let port = udp.local_addr().unwrap().port();
    let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
    let addr = listener.local_addr().unwrap();
    thread::spawn(move || {
        let mut tcp = std::net::TcpStream::connect(addr).unwrap();
        tcp.set_nodelay(true).unwrap();
        let mut buf = [0u8; 64];
        let mut out = [0u8; 40];
        loop {
            let Ok(len) = udp.recv(&mut buf) else { return };
            if len == 1 {
                return;
            }
            out[..8].copy_from_slice(&buf[..8]);
            if tcp.write_all(&out).is_err() {
                return;
            }
        }
    });
    let (mut conn, _) = listener.accept().unwrap();
    let sender = std::net::UdpSocket::bind("127.0.0.1:0").unwrap();
    let start = Instant::now();
    let mut sent = Vec::with_capacity(n);
    let reader = thread::spawn(move || {
        let mut got = Vec::with_capacity(n);
        let mut buf = [0u8; 40];
        for _ in 0..n {
            if conn.read_exact(&mut buf).is_err() {
                break;
            }
            got.push(Instant::now());
        }
        got
    });
    for i in 0..n {
        spin_until(start + interval * i as u32);
        sent.push(Instant::now());
        let mut pkt = [0u8; 43];
        pkt[..8].copy_from_slice(&(i as u64).to_le_bytes());
        let _ = sender.send_to(&pkt, ("127.0.0.1", port));
    }
    let got = reader.join().unwrap();
    let _ = sender.send_to(&[0], ("127.0.0.1", port));
    let mut l: Vec<u64> = got.iter().zip(&sent).map(|(g, s)| g.duration_since(*s).as_nanos() as u64).collect();
    l.sort_unstable();
    l
}

fn us(ns: u64) -> String {
    format!("{:.1}µs", ns as f64 / 1000.0)
}

pub fn lb6(cx: &mut Ctx) -> Result<(), Fail> {
    let interval = Duration::from_micros(200);
    cx.log.info("Measuring this machine's loopback latency (UDP in, TCP out) as a baseline");
    let base = baseline(1000, interval);
    let (base50, base99) = (percentile(&base, 0.5), percentile(&base, 0.99));
    cx.log.plain(&format!("Baseline: p50 {} p99 {}", us(base50), us(base99)));

    let mut t = start_trading(cx, 1_000_000_000, FillPolicy::CancelAll, &[])?;
    let n = 3000;
    cx.log.info(&format!("Sending {n} packets, one every {}µs, each triggering an order", interval.as_micros()));
    let orders = blast(cx, &mut t, n, interval)?;
    let l = latencies(&t, &orders);
    let (p50, p99, p999) = (percentile(&l, 0.5), percentile(&l, 0.99), percentile(&l, 0.999));
    cx.log.plain(&format!("Tick-to-order latency: p50 {} p99 {} p99.9 {} max {}", us(p50), us(p99), us(p999), us(*l.last().unwrap())));

    let limit50 = (5 * base50).max(150_000);
    let limit99 = (10 * base99).max(1_500_000);
    if p50 > limit50 {
        return Err(format!("Median latency {} is above the budget of {}", us(p50), us(limit50)));
    }
    if p99 > limit99 {
        return Err(format!("99th percentile latency {} is above the budget of {}", us(p99), us(limit99)));
    }
    cx.log.success(&format!("✓ Within budget (p50 ≤ {}, p99 ≤ {})", us(limit50), us(limit99)));
    Ok(())
}

pub fn bp7(cx: &mut Ctx) -> Result<(), Fail> {
    let mut t = start_trading(cx, 1_000_000_000, FillPolicy::CancelAll, &[])?;
    let mut market = std::mem::replace(&mut t.market, Market::new(cx.rng));
    t.md.send(&market.references(cx.rng));
    thread::sleep(Duration::from_millis(100));

    let n = 1000;
    cx.log.info(&format!("Sending {n} quiet market data packets, one every millisecond"));
    let before = procfs::voluntary_switches(t.program.pid);
    let start = Instant::now();
    for i in 0..n {
        spin_until(start + Duration::from_millis(i));
        let idx = cx.rng.next() as usize % market.symbols.len();
        let q = market.quiet_quote(idx, cx.rng, t.edge);
        t.md.send(&Packet { seq: market.next_seq(), messages: vec![q] });
    }
    thread::sleep(Duration::from_millis(20));
    let switches = procfs::voluntary_switches(t.program.pid) - before;
    cx.log.plain(&format!("Your program's threads voluntarily gave up the CPU {switches} times"));
    if switches > 100 {
        return Err(format!(
            "Expected at most 100 voluntary context switches while receiving {n} packets, got {switches}.\n\
             Blocking reads (or sleeps) put your thread to sleep and wake it up for every packet."
        ));
    }
    if let Some(o) = t.session.next_order(&mut t.program, Duration::from_millis(1))? {
        return Err(format!("Received an unexpected order {} (no quote crossed the edge)", o.order));
    }
    cx.log.info("Checking that your program still trades");
    let p = market.triggering(cx.rng, t.edge);
    t.md.send(&p);
    match t.session.next_order(&mut t.program, Duration::from_secs(3))? {
        Some(o) if o.order.md_seq == p.seq => cx.log.success(&format!("✓ Received order {}", o.order)),
        Some(o) => return Err(format!("Expected an order for packet seq={}, received {}", p.seq, o.order)),
        None => return Err(format!("Expected an order for packet seq={}, got none", p.seq)),
    }
    Ok(())
}

pub fn kt8(cx: &mut Ctx) -> Result<(), Fail> {
    let mut t = start_trading(cx, 1_000_000_000, FillPolicy::CancelAll, &[])?;
    let n = 300;
    cx.log.info(&format!("Sending {n} packets and checking the rx_time of every order"));
    let orders = blast(cx, &mut t, n, Duration::from_micros(500))?;
    let sent = t.md.sent_at.lock().unwrap();
    let mut gaps = Vec::new();
    for o in &orders {
        let sent_rt = sent[&o.order.md_seq].1;
        if o.rx_time == 0 {
            return Err(format!("Order {} has rx_time 0: expected the kernel receive timestamp of packet seq={}", o.order, o.order.md_seq));
        }
        let slack = 200_000; // 200µs of clock-read jitter
        if o.rx_time + slack < sent_rt || o.rx_time > o.received_realtime + slack {
            return Err(format!(
                "Order {} has rx_time {}, but packet seq={} was sent at {} and the order arrived at {}: \
                 rx_time must be the CLOCK_REALTIME nanosecond timestamp at which the kernel received the packet",
                o.order, o.rx_time, o.order.md_seq, sent_rt, o.received_realtime
            ));
        }
        gaps.push(o.received_realtime.saturating_sub(o.rx_time));
    }
    gaps.sort_unstable();
    cx.log.plain(&format!(
        "Time from the kernel receiving a packet to the order reaching the exchange: p50 {} p99 {}",
        us(percentile(&gaps, 0.5)),
        us(percentile(&gaps, 0.99))
    ));
    cx.log.success(&format!("✓ All {n} orders carry plausible kernel timestamps"));
    Ok(())
}

// ---------------------------------------------------------------- OS tuning

fn pick_cpu(cx: &mut Ctx) -> Result<usize, Fail> {
    let cpus = procfs::allowed_cpus();
    if cpus.len() < 2 {
        return Err(format!(
            "These stages need at least 2 CPUs (one dedicated to your program), but only {:?} is available.\n\
             If you're using Colima, give the VM more CPUs: colima stop && colima start --cpu 4",
            cpus
        ));
    }
    let cpu = *cpus.last().unwrap();
    cx.log.info(&format!("Asking your program to run its hot thread on CPU {cpu}"));
    Ok(cpu)
}

/// Runs some load and returns the thread that used the most CPU.
fn busiest_thread(cx: &mut Ctx, t: &mut Trading) -> Result<procfs::ThreadStat, Fail> {
    let before: std::collections::HashMap<u32, u64> = procfs::threads(t.program.pid).iter().map(|s| (s.tid, s.cpu_ticks)).collect();
    blast(cx, t, 2000, Duration::from_micros(250))?;
    let after = procfs::threads(t.program.pid);
    after
        .into_iter()
        .max_by_key(|s| s.cpu_ticks - before.get(&s.tid).copied().unwrap_or(0))
        .ok_or_else(|| "Couldn't read your program's threads from /proc".to_string())
}

pub fn cp9(cx: &mut Ctx) -> Result<(), Fail> {
    let cpu = pick_cpu(cx)?;
    let mut t = start_trading(cx, 1_000_000_000, FillPolicy::CancelAll, &["--cpu".into(), cpu.to_string()])?;
    let hot = busiest_thread(cx, &mut t)?;
    cx.log.plain(&format!("Your busiest thread is {} and may run on CPUs {}", hot.tid, hot.cpus_allowed));
    if hot.cpus_allowed != cpu.to_string() {
        return Err(format!("Expected your busiest thread to be pinned to CPU {cpu} only, but it may run on CPUs {}", hot.cpus_allowed));
    }
    cx.log.success(&format!("✓ Your hot thread is pinned to CPU {cpu}"));
    Ok(())
}

/// Checks that this environment allows SCHED_FIFO at all, to tell
/// configuration problems apart from bugs.
fn check_realtime_allowed() -> Result<(), Fail> {
    let ok = thread::spawn(|| unsafe {
        let param = libc::sched_param { sched_priority: 1 };
        libc::sched_setscheduler(0, libc::SCHED_FIFO, &param) == 0
    })
    .join()
    .unwrap_or(false);
    if ok {
        return Ok(());
    }
    Err("This environment doesn't allow real-time scheduling, even for the tester.\n\
         - In Docker, OpenCrafters adds the SYS_NICE capability for this course. On hosts using cgroup v1\n\
           (older Docker setups) the container also needs a real-time CPU budget: try Colima or Docker Desktop,\n\
           which use cgroup v2.\n\
         - Natively on Linux, run as root or give the tester CAP_SYS_NICE, or raise `ulimit -r`."
        .into())
}

pub fn rt1(cx: &mut Ctx) -> Result<(), Fail> {
    check_realtime_allowed()?;
    let cpu = pick_cpu(cx)?;
    let priority = cx.rng.range(10, 40);
    let mut t = start_trading(
        cx,
        1_000_000_000,
        FillPolicy::CancelAll,
        &["--cpu".into(), cpu.to_string(), "--rt-priority".into(), priority.to_string()],
    )?;
    let hot = busiest_thread(cx, &mut t)?;
    let policy = match hot.policy {
        0 => "SCHED_OTHER",
        1 => "SCHED_FIFO",
        2 => "SCHED_RR",
        3 => "SCHED_BATCH",
        5 => "SCHED_IDLE",
        _ => "unknown",
    };
    cx.log.plain(&format!("Your busiest thread {} uses {policy} with real-time priority {}", hot.tid, hot.rt_priority));
    if hot.policy != 1 || hot.rt_priority != priority as u32 {
        return Err(format!("Expected your busiest thread to use SCHED_FIFO with priority {priority}"));
    }
    cx.log.success("✓ Your hot thread runs with real-time priority");
    Ok(())
}

pub fn ml2(cx: &mut Ctx) -> Result<(), Fail> {
    let cpu = pick_cpu(cx)?;
    let mut t = start_trading(cx, 1_000_000_000, FillPolicy::CancelAll, &["--cpu".into(), cpu.to_string()])?;
    blast(cx, &mut t, 500, Duration::from_micros(200))?;
    let (rss, locked) = (procfs::status_kb(t.program.pid, "VmRSS"), procfs::status_kb(t.program.pid, "VmLck"));
    cx.log.plain(&format!("Your program uses {rss} kB of memory, {locked} kB of it locked"));
    if rss == 0 || locked * 10 < rss * 9 {
        return Err(format!("Expected at least 90% of your program's memory to be locked (VmLck), got {locked} kB of {rss} kB"));
    }
    cx.log.success("✓ Your program's memory is locked");
    Ok(())
}

pub fn pf3(cx: &mut Ctx) -> Result<(), Fail> {
    let cpu = pick_cpu(cx)?;
    let mut t = start_trading(cx, 1_000_000_000, FillPolicy::CancelAll, &["--cpu".into(), cpu.to_string()])?;
    cx.log.info("Warming up with 500 packets");
    blast(cx, &mut t, 500, Duration::from_micros(100))?;
    let n = 20_000;
    cx.log.info(&format!("Sending {n} packets, one every 25µs, each triggering an order"));
    let before = procfs::minor_faults(t.program.pid);
    let orders = blast(cx, &mut t, n, Duration::from_micros(25))?;
    let faults = procfs::minor_faults(t.program.pid) - before;
    let l = latencies(&t, &orders);
    cx.log.plain(&format!("Page faults while trading: {faults} (latency p50 {} p99 {})", us(percentile(&l, 0.5)), us(percentile(&l, 0.99))));
    if faults > 32 {
        return Err(format!(
            "Expected (almost) no page faults while trading, got {faults}.\n\
             Something on your hot path touches memory it hasn't touched before: growing collections, new allocations, or fresh stack pages."
        ));
    }
    cx.log.success("✓ No page faults on the hot path");
    Ok(())
}

pub fn hp4(cx: &mut Ctx) -> Result<(), Fail> {
    let thp = std::fs::read_to_string("/sys/kernel/mm/transparent_hugepage/enabled").unwrap_or_default();
    if thp.contains("[never]") || thp.is_empty() {
        return Err(format!(
            "Transparent huge pages are disabled on this kernel ({}). Enable them with:\n  \
             echo madvise | sudo tee /sys/kernel/mm/transparent_hugepage/enabled\n\
             (with Colima, run that inside `colima ssh`)",
            thp.trim()
        ));
    }
    let cpu = pick_cpu(cx)?;
    let mut t = start_trading(cx, 1_000_000_000, FillPolicy::CancelAll, &["--cpu".into(), cpu.to_string()])?;
    blast(cx, &mut t, 500, Duration::from_micros(200))?;
    let huge = procfs::anon_huge_pages_kb(t.program.pid);
    cx.log.plain(&format!("Your program has {huge} kB of memory backed by huge pages"));
    if huge < 2048 {
        return Err("Expected at least one 2 MB huge page (AnonHugePages in /proc/<pid>/smaps_rollup)".into());
    }
    cx.log.success("✓ Your program uses huge pages");
    Ok(())
}
