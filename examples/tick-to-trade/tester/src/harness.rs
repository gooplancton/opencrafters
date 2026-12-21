//! Running the player's program and playing the exchange.

use std::io::{BufRead, BufReader, Read, Write};
use std::net::{TcpListener, UdpSocket};
use std::process::{Child, Command, Stdio};
use std::sync::mpsc::{self, Receiver, RecvTimeoutError};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use crate::log::Logger;
use crate::protocol::{self, Packet, ReceivedOrder, LOGON_LEN, ORDER_LEN};
use crate::rng::Rng;

pub type Fail = String;

/// How the exchange answers orders. Every order is immediately-or-cancel:
/// it gets an optional fill, then a cancel for the rest.
#[derive(Clone, Copy)]
pub enum FillPolicy {
    CancelAll,
    Random(u64),
}

pub struct Program {
    child: Child,
    pub pid: u32,
    pub stdout_lines: Receiver<String>,
}

impl Program {
    pub fn spawn(log: &Logger, repo_dir: &str, args: &[String]) -> Result<Program, Fail> {
        log.plain(&format!("$ ./your_program.sh {}", args.join(" ")));
        let mut child = Command::new("./your_program.sh")
            .args(args)
            .current_dir(repo_dir)
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .map_err(|e| format!("Couldn't start your program: {e}"))?;
        let pid = child.id();
        let (tx, rx) = mpsc::channel();
        let stdout = child.stdout.take().unwrap();
        let stderr = child.stderr.take().unwrap();
        let logged = Arc::new(Mutex::new(0usize));
        for (stream, tx) in [(Box::new(stdout) as Box<dyn Read + Send>, Some(tx)), (Box::new(stderr), None)] {
            let logged = logged.clone();
            thread::spawn(move || {
                for line in BufReader::new(stream).lines() {
                    let Ok(line) = line else { break };
                    let mut n = logged.lock().unwrap();
                    *n += 1;
                    if *n <= 60 {
                        Logger::program(&line);
                    } else if *n == 61 {
                        Logger::program("... (more output hidden)");
                    }
                    drop(n);
                    if let Some(tx) = &tx {
                        let _ = tx.send(line);
                    }
                }
            });
        }
        Ok(Program { child, pid, stdout_lines: rx })
    }

    pub fn exited(&mut self) -> Option<String> {
        match self.child.try_wait() {
            Ok(Some(status)) => Some(format!("Your program exited unexpectedly ({status})")),
            _ => None,
        }
    }

    /// Waits for a line on stdout.
    pub fn read_line(&mut self, timeout: Duration) -> Result<String, Fail> {
        let deadline = Instant::now() + timeout;
        loop {
            match self.stdout_lines.recv_timeout(Duration::from_millis(50)) {
                Ok(line) => return Ok(line),
                Err(RecvTimeoutError::Timeout) => {
                    if let Some(e) = self.exited() {
                        return Err(e);
                    }
                    if Instant::now() > deadline {
                        return Err(format!("Expected a line on stdout within {}s, got nothing", timeout.as_secs_f32()));
                    }
                }
                Err(RecvTimeoutError::Disconnected) => {
                    return Err(self.exited().unwrap_or_else(|| "Your program closed its stdout".into()))
                }
            }
        }
    }
}

impl Drop for Program {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

/// A free UDP port on 127.0.0.1 for the program's market data socket.
pub fn free_udp_port() -> u16 {
    UdpSocket::bind("127.0.0.1:0").unwrap().local_addr().unwrap().port()
}

pub struct MarketData {
    socket: UdpSocket,
    target: String,
    /// When each packet sequence number was sent.
    pub sent_at: Arc<Mutex<std::collections::HashMap<u64, (Instant, u64)>>>,
}

impl MarketData {
    pub fn new(port: u16) -> MarketData {
        MarketData {
            socket: UdpSocket::bind("127.0.0.1:0").unwrap(),
            target: format!("127.0.0.1:{port}"),
            sent_at: Default::default(),
        }
    }

    pub fn send(&self, packet: &Packet) {
        let realtime = protocol::realtime_ns();
        let bytes = packet.encode(realtime);
        self.sent_at.lock().unwrap().insert(packet.seq, (Instant::now(), realtime));
        let _ = self.socket.send_to(&bytes, &self.target);
    }
}

pub struct Exchange {
    listener: TcpListener,
    pub port: u16,
}

pub struct Session {
    pub orders: Receiver<Result<ReceivedOrder, Fail>>,
}

impl Exchange {
    pub fn new() -> Exchange {
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let port = listener.local_addr().unwrap().port();
        Exchange { listener, port }
    }

    /// Waits for the program to connect and log on with `account`.
    pub fn accept(&self, log: &Logger, program: &mut Program, account: &str, policy: FillPolicy) -> Result<Session, Fail> {
        self.listener.set_nonblocking(true).unwrap();
        let deadline = Instant::now() + Duration::from_secs(20);
        let mut stream = loop {
            match self.listener.accept() {
                Ok((s, _)) => break s,
                Err(_) => {
                    if let Some(e) = program.exited() {
                        return Err(e);
                    }
                    if Instant::now() > deadline {
                        return Err(format!("Your program didn't connect to the exchange on port {} within 20s", self.port));
                    }
                    thread::sleep(Duration::from_millis(5));
                }
            }
        };
        stream.set_nonblocking(false).unwrap();
        stream.set_nodelay(true).unwrap();
        log.success("✓ Your program connected to the exchange");

        stream.set_read_timeout(Some(Duration::from_secs(5))).unwrap();
        let mut logon = [0u8; LOGON_LEN];
        stream.read_exact(&mut logon).map_err(|e| format!("Expected a {LOGON_LEN}-byte logon message: {e}"))?;
        if logon[0] != b'L' {
            return Err(format!("Expected a logon message (type 'L'), got type byte 0x{:02x}", logon[0]));
        }
        let got = String::from_utf8_lossy(&logon[1..]).to_string();
        let want = format!("{account:<16}");
        if got != want {
            return Err(format!("Expected the logon account to be {want:?} (padded with spaces to 16 bytes), got {got:?}"));
        }
        log.success(&format!("✓ Received logon for account {account}"));
        stream.write_all(b"A").map_err(|e| e.to_string())?;
        stream.set_read_timeout(None).unwrap();

        let (tx, rx) = mpsc::channel();
        let mut writer = stream.try_clone().unwrap();
        thread::spawn(move || {
            let mut rng = match policy {
                FillPolicy::Random(seed) => Some(Rng::new(seed)),
                FillPolicy::CancelAll => None,
            };
            let mut buf = [0u8; ORDER_LEN];
            loop {
                if stream.read_exact(&mut buf).is_err() {
                    return;
                }
                let received_at = Instant::now();
                let received_realtime = protocol::realtime_ns();
                let (order, rx_time) = match protocol::decode_order(&buf) {
                    Ok(o) => o,
                    Err(e) => {
                        let _ = tx.send(Err(e));
                        return;
                    }
                };
                let fill_qty = match rng.as_mut() {
                    Some(r) => {
                        if r.chance(0.7) {
                            r.range(1, order.qty as u64) as u32
                        } else {
                            0
                        }
                    }
                    None => 0,
                };
                let mut reply = Vec::new();
                if fill_qty > 0 {
                    reply.extend(protocol::fill(order.client_order_id, fill_qty, order.price));
                }
                if fill_qty < order.qty {
                    reply.extend(protocol::cancel(order.client_order_id, order.qty - fill_qty));
                }
                let _ = writer.write_all(&reply);
                if tx.send(Ok(ReceivedOrder { order, rx_time, fill_qty, received_at, received_realtime })).is_err() {
                    return;
                }
            }
        });
        Ok(Session { orders: rx })
    }
}

impl Session {
    pub fn next_order(&self, program: &mut Program, timeout: Duration) -> Result<Option<ReceivedOrder>, Fail> {
        match self.orders.recv_timeout(timeout) {
            Ok(Ok(o)) => Ok(Some(o)),
            Ok(Err(e)) => Err(e),
            Err(RecvTimeoutError::Timeout) => match program.exited() {
                Some(e) => Err(e),
                None => Ok(None),
            },
            Err(RecvTimeoutError::Disconnected) => Err(program.exited().unwrap_or_else(|| "Your program closed the exchange connection".into())),
        }
    }
}

pub fn wait_for_ready(log: &Logger, program: &mut Program) -> Result<(), Fail> {
    let line = program.read_line(Duration::from_secs(20))?;
    if line.trim() != "ready" {
        return Err(format!("Expected your program to print \"ready\" first, got {line:?}"));
    }
    log.success("✓ Your program is ready");
    Ok(())
}
