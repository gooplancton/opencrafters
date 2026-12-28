//! Commands that work on profiles, not on programs.

use std::collections::{BTreeMap, HashMap, HashSet};
use std::fs;
use std::io;

/// Reads folded stacks: `main;parse;read 42`.
fn read_folded(path: &str) -> io::Result<Vec<(Vec<String>, u64)>> {
    let text = fs::read_to_string(path)?;
    let lines = text.lines().filter_map(|line| {
        let (stack, count) = line.rsplit_once(' ')?; // names can contain spaces
        Some((stack.split(';').map(String::from).collect(), count.parse().ok()?))
    });
    Ok(lines.collect())
}

pub fn report(path: &str) -> io::Result<()> {
    let mut functions: HashMap<String, (u64, u64)> = HashMap::new(); // total and self
    for (frames, count) in read_folded(path)? {
        functions.entry(frames.last().unwrap().clone()).or_default().1 += count;
        // The set counts a recursive function once.
        for f in frames.into_iter().collect::<HashSet<_>>() {
            functions.entry(f).or_default().0 += count;
        }
    }
    let mut rows: Vec<_> = functions.into_iter().map(|(name, (total, own))| (total, own, name)).collect();
    rows.sort_by(|a, b| (b.0, b.1).cmp(&(a.0, a.1)).then_with(|| a.2.cmp(&b.2)));
    println!("self total function");
    for (total, own, name) in rows {
        println!("{own} {total} {name}");
    }
    Ok(())
}

// --- flamegraph

#[derive(Default)]
struct Node {
    count: u64,
    children: BTreeMap<String, Node>, // sorted by name
}

impl Node {
    fn depth(&self) -> usize {
        1 + self.children.values().map(Node::depth).max().unwrap_or(0)
    }
}

const WIDTH: f64 = 1200.0;
const ROW: usize = 18;

fn escape(s: &str) -> String {
    s.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;")
}

fn print_children(node: &Node, total: u64, mut x: f64, y: usize) {
    for (name, child) in &node.children {
        let share = child.count as f64 / total as f64;
        let width = WIDTH * share;
        if width >= 0.5 {
            let hue = name.bytes().fold(0u32, |h, b| h.wrapping_mul(31).wrapping_add(b as u32)) % 50;
            print!("<g><title>{} ({} samples, {:.1}%)</title>", escape(name), child.count, 100.0 * share);
            print!(r#"<rect x="{x:.2}" y="{y}" width="{width:.2}" height="{ROW}" "#);
            print!(r#"fill="hsl({hue},80%,65%)" stroke="white" stroke-width="0.5"/>"#);
            let letters = (width / 7.0) as usize;
            if letters > 2 {
                let short: String = name.chars().take(letters - 1).collect();
                print!(r#"<text x="{:.2}" y="{}">{}</text>"#, x + 3.0, y + 13, escape(&short));
            }
            println!("</g>");
            print_children(child, total, x, y.saturating_sub(ROW));
        }
        x += width;
    }
}

pub fn flamegraph(path: &str) -> io::Result<()> {
    let mut root = Node::default();
    for (frames, count) in read_folded(path)? {
        root.count += count;
        let mut node = &mut root;
        for f in frames {
            node = node.children.entry(f).or_default();
            node.count += count;
        }
    }
    let height = root.depth() * ROW;
    println!(r#"<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" font-family="monospace" font-size="11">"#);
    print_children(&root, root.count, 0.0, height - ROW);
    println!("</svg>");
    Ok(())
}

// --- diff

/// The share of each function's own samples, in percent.
fn self_shares(path: &str) -> io::Result<HashMap<String, f64>> {
    let stacks = read_folded(path)?;
    let total: u64 = stacks.iter().map(|(_, count)| count).sum();
    let mut shares = HashMap::new();
    for (mut frames, count) in stacks {
        *shares.entry(frames.pop().unwrap()).or_default() += 100.0 * count as f64 / total as f64;
    }
    Ok(shares)
}

pub fn diff(before: &str, after: &str) -> io::Result<()> {
    let (before, after) = (self_shares(before)?, self_shares(after)?);
    let names: HashSet<&String> = before.keys().chain(after.keys()).collect();
    let share = |shares: &HashMap<String, f64>, name| shares.get(name).copied().unwrap_or(0.0);
    let mut rows: Vec<_> = names.into_iter().map(|n| (n, share(&before, n), share(&after, n))).collect();
    let change = |row: &(&String, f64, f64)| (row.2 - row.1).abs();
    rows.sort_by(|a, b| change(b).total_cmp(&change(a)).then_with(|| a.0.cmp(b.0)));
    for (name, before, after) in rows {
        println!("{:+.1} {before:.1}% {after:.1}% {name}", after - before);
    }
    Ok(())
}

// --- topdown

pub fn topdown(path: &str) -> io::Result<()> {
    let mut values = HashMap::new();
    let text = fs::read_to_string(path)?;
    for line in text.lines() {
        // <value>,<unit>,<event>,...
        let fields: Vec<&str> = line.split(',').collect();
        if let [value, _, event, ..] = fields[..] {
            if let Ok(value) = value.parse::<f64>() {
                values.insert(event.split(':').next().unwrap(), value); // cycles:u
            }
        }
    }
    let get = |event: &str| values.get(event).copied().ok_or_else(|| io::Error::other(format!("no value for {event}")));
    let cycles = get("cycles")?;
    let retired = get("uops_retired.retire_slots")?;
    let wasted = get("uops_issued.any")? - retired + 4.0 * get("int_misc.recovery_cycles")?;
    let slots = 4.0 * cycles;
    let (retiring, bad, frontend) = (retired / slots, wasted / slots, get("idq_uops_not_delivered.core")? / slots);
    let shares = [
        ("retiring", retiring),
        ("bad speculation", bad),
        ("frontend bound", frontend),
        ("backend bound", 1.0 - retiring - bad - frontend),
    ];
    println!("ipc: {:.2}", get("instructions")? / cycles);
    for (name, share) in shares {
        println!("{name}: {:.1}%", 100.0 * share);
    }
    let largest = shares.iter().max_by(|a, b| a.1.total_cmp(&b.1)).unwrap();
    println!("verdict: {}", largest.0);
    Ok(())
}
