#![allow(clippy::missing_safety_doc)]

mod debug;

use libc::{c_void, size_t};
use std::ptr;

/// Runs once, when the library is loaded.
extern "C" fn allocator_loaded() {
    // You can use print-style debugging with debug_log!, its output will be visible when running tests.
    debug_log!("Logs from your allocator will appear here!");
}

#[used]
#[link_section = ".init_array"]
static ON_LOAD: extern "C" fn() = allocator_loaded;

unsafe fn set_errno(value: libc::c_int) {
    *libc::__errno_location() = value;
}

#[no_mangle]
pub unsafe extern "C" fn malloc(size: size_t) -> *mut c_void {
    // Uncomment the code below to pass the first stage
    // // Ask the operating system for new pages, just for this block.
    // let block = libc::mmap(
    //     ptr::null_mut(),
    //     size.max(1),
    //     libc::PROT_READ | libc::PROT_WRITE,
    //     libc::MAP_PRIVATE | libc::MAP_ANONYMOUS,
    //     -1,
    //     0,
    // );
    // if block != libc::MAP_FAILED {
    //     return block;
    // }
    set_errno(libc::ENOMEM);
    ptr::null_mut()
}

#[no_mangle]
pub unsafe extern "C" fn free(_ptr: *mut c_void) {
    // Blocks are never reused, for now.
}
