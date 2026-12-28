//! A general-purpose allocator: blocks with headers, free neighbors get merged,
//! and free blocks are kept in lists by size. One lock protects everything.
//!
//! The exported functions never call each other. The compiler knows what a
//! function named `malloc` does, and may turn `malloc` and a memset inside of
//! `calloc` into a call to `calloc`.
#![allow(clippy::missing_safety_doc)]

#[allow(unused_macros)]
mod debug;
mod heap;
mod lock;

use heap::{Heap, Header, HEADER, OS_PAGE};
use libc::{c_int, c_void, size_t};
use lock::Lock;
use std::ptr;

static HEAP: Lock<Heap> = Lock::new(Heap::new());

unsafe fn set_errno(value: c_int) {
    *libc::__errno_location() = value;
}

unsafe fn allocate(align: usize, size: usize) -> *mut u8 {
    let block = if size.max(align) > isize::MAX as usize / 2 {
        ptr::null_mut() // no computer has this much memory, and the sums below can't overflow
    } else if heap::needs_mapping(align, size) {
        heap::map_block(align, size)
    } else {
        HEAP.lock().allocate(align, size)
    };
    if block.is_null() {
        set_errno(libc::ENOMEM);
    }
    block
}

unsafe fn release(p: *mut u8) {
    let h = Header::of(p);
    if (*h).is_mapped() {
        let saved = *libc::__errno_location();
        heap::unmap_block(h);
        set_errno(saved);
    } else {
        HEAP.lock().make_free(h);
    }
}

unsafe fn usable_size(p: *mut u8) -> usize {
    (*Header::of(p)).size() - HEADER
}

#[no_mangle]
pub unsafe extern "C" fn malloc(size: size_t) -> *mut c_void {
    allocate(16, size).cast()
}

#[no_mangle]
pub unsafe extern "C" fn free(p: *mut c_void) {
    if !p.is_null() {
        release(p.cast());
    }
}

#[no_mangle]
pub unsafe extern "C" fn calloc(count: size_t, size: size_t) -> *mut c_void {
    let Some(total) = count.checked_mul(size) else {
        set_errno(libc::ENOMEM);
        return ptr::null_mut();
    };
    let p = allocate(16, total);
    // A new mapping is already zero.
    if !p.is_null() && !(*Header::of(p)).is_mapped() {
        p.write_bytes(0, total);
    }
    p.cast()
}

#[no_mangle]
pub unsafe extern "C" fn realloc(p: *mut c_void, size: size_t) -> *mut c_void {
    if p.is_null() {
        return allocate(16, size).cast();
    }
    let old: *mut u8 = p.cast();
    let h = Header::of(old);
    let in_place = if (*h).is_mapped() {
        size <= usable_size(old) && size >= usable_size(old) / 2
    } else {
        !heap::needs_mapping(16, size) && HEAP.lock().resize_in_place(h, size)
    };
    if in_place {
        return p;
    }
    let new = allocate(16, size);
    if !new.is_null() {
        new.copy_from_nonoverlapping(old, usable_size(old).min(size));
        release(old);
    }
    new.cast()
}

#[no_mangle]
pub unsafe extern "C" fn aligned_alloc(align: size_t, size: size_t) -> *mut c_void {
    if !align.is_power_of_two() {
        set_errno(libc::EINVAL);
        return ptr::null_mut();
    }
    allocate(align.max(16), size).cast()
}

#[no_mangle]
pub unsafe extern "C" fn memalign(align: size_t, size: size_t) -> *mut c_void {
    aligned_alloc(align, size)
}

#[no_mangle]
pub unsafe extern "C" fn valloc(size: size_t) -> *mut c_void {
    allocate(OS_PAGE, size).cast()
}

#[no_mangle]
pub unsafe extern "C" fn pvalloc(size: size_t) -> *mut c_void {
    allocate(OS_PAGE, size.checked_next_multiple_of(OS_PAGE).unwrap_or(usize::MAX)).cast()
}

#[no_mangle]
pub unsafe extern "C" fn posix_memalign(out: *mut *mut c_void, align: size_t, size: size_t) -> c_int {
    if !align.is_power_of_two() || align % size_of::<*mut c_void>() != 0 {
        return libc::EINVAL;
    }
    let saved = *libc::__errno_location();
    let p = allocate(align.max(16), size);
    set_errno(saved);
    if p.is_null() {
        return libc::ENOMEM;
    }
    *out = p.cast();
    0
}

#[no_mangle]
pub unsafe extern "C" fn malloc_usable_size(p: *mut c_void) -> size_t {
    if p.is_null() {
        0
    } else {
        usable_size(p.cast())
    }
}

// fork() only copies the calling thread. If another one holds the lock at that
// moment, nobody would ever unlock it in the child.
unsafe extern "C" fn before_fork() {
    HEAP.raw_lock();
}
unsafe extern "C" fn after_fork() {
    HEAP.raw_unlock();
}

extern "C" fn allocator_loaded() {
    unsafe { libc::pthread_atfork(Some(before_fork), Some(after_fork), Some(after_fork)) };
}

#[used]
#[link_section = ".init_array"]
static ON_LOAD: extern "C" fn() = allocator_loaded;
