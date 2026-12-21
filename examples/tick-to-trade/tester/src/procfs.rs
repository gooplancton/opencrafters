//! Reading another process's scheduling and memory state from /proc.

use std::fs;

pub struct ThreadStat {
    pub tid: u32,
    pub cpu_ticks: u64,
    pub policy: u32,
    pub rt_priority: u32,
    pub voluntary_switches: u64,
    pub cpus_allowed: String,
}

fn stat_fields(path: &str) -> Option<Vec<String>> {
    let raw = fs::read_to_string(path).ok()?;
    // The command name (field 2) is in parentheses and may contain spaces.
    let after = &raw[raw.rfind(')')? + 2..];
    let mut fields = vec![String::new(), String::new()];
    fields.extend(after.split_whitespace().map(String::from));
    Some(fields)
}

fn status_value(status: &str, key: &str) -> Option<String> {
    status.lines().find_map(|l| l.strip_prefix(key).map(|v| v.trim_start_matches(':').trim().to_string()))
}

pub fn threads(pid: u32) -> Vec<ThreadStat> {
    let mut out = Vec::new();
    let Ok(entries) = fs::read_dir(format!("/proc/{pid}/task")) else { return out };
    for e in entries.flatten() {
        let Ok(tid) = e.file_name().to_string_lossy().parse::<u32>() else { continue };
        let Some(f) = stat_fields(&format!("/proc/{pid}/task/{tid}/stat")) else { continue };
        let status = fs::read_to_string(format!("/proc/{pid}/task/{tid}/status")).unwrap_or_default();
        let num = |i: usize| f.get(i).and_then(|v| v.parse::<u64>().ok()).unwrap_or(0);
        out.push(ThreadStat {
            tid,
            // field 14 utime + field 15 stime (1-based numbering as in proc(5))
            cpu_ticks: num(13) + num(14),
            rt_priority: num(39) as u32,
            policy: num(40) as u32,
            voluntary_switches: status_value(&status, "voluntary_ctxt_switches").and_then(|v| v.parse().ok()).unwrap_or(0),
            cpus_allowed: status_value(&status, "Cpus_allowed_list").unwrap_or_default(),
        });
    }
    out
}

/// Total voluntary context switches across all threads.
pub fn voluntary_switches(pid: u32) -> u64 {
    threads(pid).iter().map(|t| t.voluntary_switches).sum()
}

/// Minor page faults of the whole process (field 10 of /proc/<pid>/stat).
pub fn minor_faults(pid: u32) -> u64 {
    stat_fields(&format!("/proc/{pid}/stat")).and_then(|f| f[9].parse().ok()).unwrap_or(0)
}

/// A /proc/<pid>/status memory value in kB (VmRSS, VmLck, ...).
pub fn status_kb(pid: u32, key: &str) -> u64 {
    let status = fs::read_to_string(format!("/proc/{pid}/status")).unwrap_or_default();
    status_value(&status, key).and_then(|v| v.split_whitespace().next().and_then(|n| n.parse().ok())).unwrap_or(0)
}

/// AnonHugePages from /proc/<pid>/smaps_rollup, in kB.
pub fn anon_huge_pages_kb(pid: u32) -> u64 {
    let raw = fs::read_to_string(format!("/proc/{pid}/smaps_rollup")).unwrap_or_default();
    status_value(&raw, "AnonHugePages").and_then(|v| v.split_whitespace().next().and_then(|n| n.parse().ok())).unwrap_or(0)
}

/// CPUs this (tester) process may run on.
pub fn allowed_cpus() -> Vec<usize> {
    let status = fs::read_to_string("/proc/self/status").unwrap_or_default();
    let list = status_value(&status, "Cpus_allowed_list").unwrap_or_default();
    let mut cpus = Vec::new();
    for part in list.split(',').filter(|p| !p.is_empty()) {
        match part.split_once('-') {
            Some((a, b)) => cpus.extend(a.parse::<usize>().unwrap_or(0)..=b.parse::<usize>().unwrap_or(0)),
            None => cpus.extend(part.parse::<usize>().ok()),
        }
    }
    cpus
}
