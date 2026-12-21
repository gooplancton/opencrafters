mod decoder;
mod fast;
mod net;
mod pcap;
mod templates;

use std::collections::HashMap;
use std::env;
use std::fs;
use std::process;

use decoder::Dictionary;
use fast::Reader;

fn fail(message: impl std::fmt::Display) -> ! {
    eprintln!("error: {message}");
    process::exit(1);
}

fn read_capture(path: &str) -> pcap::Capture {
    let data = fs::read(path).unwrap_or_else(|e| fail(format!("reading {path}: {e}")));
    pcap::parse(&data).unwrap_or_else(|e| fail(e))
}

fn read_templates(path: &str) -> Vec<templates::Template> {
    let src = fs::read_to_string(path).unwrap_or_else(|e| fail(format!("reading {path}: {e}")));
    templates::parse(&src).unwrap_or_else(|e| fail(e))
}

/// The feed packet header: a 4-byte big-endian sequence number.
fn split_feed_packet(payload: &[u8]) -> Option<(u32, &[u8])> {
    let header = payload.get(0..4)?;
    Some((u32::from_be_bytes(header.try_into().unwrap()), &payload[4..]))
}

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() < 3 {
        fail(format!("usage: {} <command> <file>...", args[0]));
    }
    let arg = |i: usize| args.get(i).map(String::as_str).unwrap_or_else(|| fail("missing argument"));

    match args[1].as_str() {
        "header" => {
            let capture = read_capture(arg(2));
            println!("byte order: {}", if capture.little_endian { "little-endian" } else { "big-endian" });
            println!("version: {}.{}", capture.version.0, capture.version.1);
            println!("snaplen: {}", capture.snaplen);
            println!("link type: {}", capture.link_type);
        }
        "packets" => {
            let capture = read_capture(arg(2));
            for (i, r) in capture.records.iter().enumerate() {
                let frac = if capture.nanos { format!("{:09}", r.ts_frac) } else { format!("{:06}", r.ts_frac) };
                println!("#{} ts={}.{} caplen={} len={}", i + 1, r.ts_sec, frac, r.caplen, r.len);
            }
        }
        "frames" => {
            let capture = read_capture(arg(2));
            for (i, r) in capture.records.iter().enumerate() {
                let Some(f) = net::ethernet(&r.data) else { continue };
                let vlan = f.vlan.map(|v| format!(" vlan={v}")).unwrap_or_default();
                println!("#{} {} -> {}{} type={:#06x}", i + 1, net::mac(&f.src), net::mac(&f.dst), vlan, f.ethertype);
            }
        }
        "ip" => {
            let capture = read_capture(arg(2));
            for (i, r) in capture.records.iter().enumerate() {
                let Some(f) = net::ethernet(&r.data) else { continue };
                if f.ethertype != net::ETHERTYPE_IPV4 {
                    continue;
                }
                let Some(p) = net::ipv4(f.payload) else { continue };
                println!("#{} {} -> {} proto={} ttl={} len={}", i + 1, net::ip(&p.src), net::ip(&p.dst), p.protocol, p.ttl, p.total_length);
            }
        }
        "udp" => {
            let capture = read_capture(arg(2));
            for d in net::datagrams(&capture.records) {
                let hex: String = d.udp.payload.iter().map(|b| format!("{b:02x}")).collect();
                println!(
                    "#{} {}:{} -> {}:{} len={} data={}",
                    d.index, net::ip(&d.ip.src), d.udp.src_port, net::ip(&d.ip.dst), d.udp.dst_port, d.udp.payload.len(), hex
                );
            }
        }
        "seq" => {
            let capture = read_capture(arg(2));
            let mut previous: Option<u32> = None;
            for d in net::datagrams(&capture.records) {
                let Some((seq, _)) = split_feed_packet(d.udp.payload) else { continue };
                if let Some(prev) = previous {
                    if seq != prev.wrapping_add(1) {
                        println!("gap: expected {}, got {}", prev.wrapping_add(1), seq);
                    }
                }
                println!("#{} seq={}", d.index, seq);
                previous = Some(seq);
            }
        }
        "pmap" | "template" => {
            let capture = read_capture(arg(2));
            for d in net::datagrams(&capture.records) {
                let Some((seq, body)) = split_feed_packet(d.udp.payload) else { continue };
                let mut reader = Reader::new(body);
                let mut pmap = reader.pmap().unwrap_or_else(|e| fail(e));
                if args[1] == "pmap" {
                    println!("#{} seq={} pmap={}", d.index, seq, pmap.to_bit_string());
                } else {
                    if !pmap.next_bit() {
                        fail(format!("packet #{} doesn't start with a template identifier", d.index));
                    }
                    println!("#{} seq={} template={}", d.index, seq, reader.uint().unwrap_or_else(|e| fail(e)));
                }
            }
        }
        "templates" => {
            for t in read_templates(arg(2)) {
                println!("template {} {}", t.id, t.name);
                for ins in &t.instructions {
                    if let templates::Instruction::Field(f) = ins {
                        println!("  {} {} id={}{}", f.kind.tag(), f.name, f.id, if f.optional { " optional" } else { "" });
                    }
                }
            }
        }
        "decode" => {
            let templates: HashMap<u32, templates::Template> =
                read_templates(arg(2)).into_iter().map(|t| (t.id, t)).collect();
            let capture = read_capture(arg(3));
            for d in net::datagrams(&capture.records) {
                let Some((_, body)) = split_feed_packet(d.udp.payload) else { continue };
                let mut reader = Reader::new(body);
                let mut dict = Dictionary::default(); // reset for every packet
                let mut k = 0;
                while !reader.at_end() {
                    k += 1;
                    let msg = decoder::decode_message(&mut reader, &templates, &mut dict)
                        .unwrap_or_else(|e| fail(format!("packet #{} message {k}: {e}", d.index)));
                    let fields: Vec<String> = msg.fields.iter().map(|(tag, v)| format!("{tag}={v}")).collect();
                    println!("#{}.{} template={} {}", d.index, k, msg.template_id, fields.join("|"));
                }
            }
        }
        other => fail(format!("unknown command: {other}")),
    }
}
