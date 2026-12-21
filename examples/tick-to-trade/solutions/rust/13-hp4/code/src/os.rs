//! Linux-specific tuning: affinity, real-time scheduling, locked memory,
//! huge pages and kernel receive timestamps.

use std::io::{Error, Result};
use std::os::fd::RawFd;

fn check(ret: libc::c_int) -> Result<()> {
    if ret == 0 { Ok(()) } else { Err(Error::last_os_error()) }
}

pub fn pin_to_cpu(cpu: usize) -> Result<()> {
    unsafe {
        let mut set: libc::cpu_set_t = std::mem::zeroed();
        libc::CPU_SET(cpu, &mut set);
        check(libc::sched_setaffinity(0, std::mem::size_of::<libc::cpu_set_t>(), &set))
    }
}

pub fn set_realtime(priority: i32) -> Result<()> {
    let param = libc::sched_param { sched_priority: priority };
    check(unsafe { libc::sched_setscheduler(0, libc::SCHED_FIFO, &param) })
}

pub fn lock_memory() -> Result<()> {
    check(unsafe { libc::mlockall(libc::MCL_CURRENT | libc::MCL_FUTURE) })
}

/// Touches the next 256 KiB of stack so the hot loop never faults on it.
#[inline(never)]
pub fn prefault_stack() {
    let mut buf = [0u8; 256 * 1024];
    for i in (0..buf.len()).step_by(4096) {
        unsafe { std::ptr::write_volatile(&mut buf[i], 1) };
    }
    std::hint::black_box(&buf);
}

const HUGE_PAGE: usize = 2 * 1024 * 1024;

/// A zeroed, 2 MiB-aligned anonymous mapping advised to use transparent huge
/// pages, touched up front so it's backed by memory before trading starts.
pub fn huge_page_arena(size: usize) -> *mut u8 {
    let size = size.div_ceil(HUGE_PAGE) * HUGE_PAGE;
    unsafe {
        let raw = libc::mmap(
            std::ptr::null_mut(),
            size + HUGE_PAGE,
            libc::PROT_READ | libc::PROT_WRITE,
            libc::MAP_PRIVATE | libc::MAP_ANONYMOUS,
            -1,
            0,
        );
        assert!(raw != libc::MAP_FAILED, "mmap failed");
        let aligned = ((raw as usize + HUGE_PAGE - 1) & !(HUGE_PAGE - 1)) as *mut u8;
        libc::madvise(aligned as *mut libc::c_void, size, libc::MADV_HUGEPAGE);
        for i in (0..size).step_by(4096) {
            std::ptr::write_volatile(aligned.add(i), 0);
        }
        aligned
    }
}

pub fn enable_rx_timestamps(fd: RawFd) -> Result<()> {
    let on: libc::c_int = 1;
    check(unsafe {
        libc::setsockopt(
            fd,
            libc::SOL_SOCKET,
            libc::SO_TIMESTAMPNS,
            &on as *const _ as *const libc::c_void,
            std::mem::size_of::<libc::c_int>() as libc::socklen_t,
        )
    })
}

/// Non-blocking receive. Returns the length and the kernel receive time
/// (CLOCK_REALTIME, ns), or None when no packet is waiting.
pub fn recv_with_timestamp(fd: RawFd, buf: &mut [u8]) -> Option<(usize, u64)> {
    unsafe {
        let mut iov = libc::iovec { iov_base: buf.as_mut_ptr() as *mut libc::c_void, iov_len: buf.len() };
        let mut control = [0u64; 16];
        let mut msg: libc::msghdr = std::mem::zeroed();
        msg.msg_iov = &mut iov;
        msg.msg_iovlen = 1;
        msg.msg_control = control.as_mut_ptr() as *mut libc::c_void;
        msg.msg_controllen = std::mem::size_of_val(&control) as _;
        let n = libc::recvmsg(fd, &mut msg, libc::MSG_DONTWAIT);
        if n < 0 {
            return None;
        }
        let mut rx_time = 0;
        let mut cmsg = libc::CMSG_FIRSTHDR(&msg);
        while !cmsg.is_null() {
            if (*cmsg).cmsg_level == libc::SOL_SOCKET && (*cmsg).cmsg_type == libc::SCM_TIMESTAMPNS {
                let ts = std::ptr::read_unaligned(libc::CMSG_DATA(cmsg) as *const libc::timespec);
                rx_time = ts.tv_sec as u64 * 1_000_000_000 + ts.tv_nsec as u64;
            }
            cmsg = libc::CMSG_NXTHDR(&msg, cmsg);
        }
        Some((n as usize, rx_time))
    }
}
