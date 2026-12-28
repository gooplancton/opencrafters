//! How the pieces fit together:
//!
//!   regions.rs  gets 2 MiB regions from the operating system, and hands out runs
//!               of 64 KiB pages from them. Very large blocks get their own mapping.
//!   heap.rs     cuts runs of pages into slabs of equal slots, owned by threads.
//!   lib.rs      the exported functions of the malloc family.
//!   arena.rs    arenas, on top of malloc.
//!
//! The exported functions never call each other. The compiler knows what a
//! function named `malloc` does, and may turn `malloc` and a memset inside of
//! `calloc` into a call to `calloc`.
#![allow(clippy::missing_safety_doc)]

mod arena;
#[allow(unused_macros)]
mod debug;
mod heap;
mod lock;
mod regions;

use heap::{MAX_SMALL, SHARED};
use libc::{c_int, c_void, size_t};
use regions::{Region, CLASS_RUN, REGION_SIZE};
use std::ptr;

const MAX_RUN: usize = 512 << 10;
const MAX_SIZE: usize = 1 << 62; // so that sums with sizes can't overflow
const OS_PAGE: usize = 4096;

unsafe fn set_errno(value: c_int) {
    *libc::__errno_location() = value;
}

#[inline(always)]
unsafe fn allocate(size: usize) -> *mut u8 {
    let p = if size <= MAX_SMALL {
        heap::allocate(size)
    } else if size <= MAX_RUN {
        SHARED.lock().regions.allocate_run(size)
    } else if size <= MAX_SIZE {
        regions::allocate_mapping(size, 1)
    } else {
        ptr::null_mut()
    };
    if p.is_null() {
        set_errno(libc::ENOMEM);
    }
    p
}

unsafe fn allocate_aligned(align: usize, size: usize) -> *mut u8 {
    if align <= 16 {
        return allocate(size);
    }
    if align <= OS_PAGE && size <= MAX_RUN - OS_PAGE {
        // `release` accepts any pointer into a slot, so we can move forward to an aligned address.
        let p = allocate(size + align - 16);
        return if p.is_null() { p } else { p.map_addr(|a| a.next_multiple_of(align)) };
    }
    let p = if size.max(align) <= MAX_SIZE / 2 { regions::allocate_mapping(size, align) } else { ptr::null_mut() };
    if p.is_null() {
        set_errno(libc::ENOMEM);
    }
    p
}

#[inline(always)]
unsafe fn release(p: *mut u8) {
    if p.is_null() {
        return;
    }
    let r = Region::of(p);
    if (*r).mapped != 0 {
        let saved = *libc::__errno_location();
        regions::free_mapping(r);
        set_errno(saved);
        return;
    }
    let s = Region::slab(r, p);
    if (*s).class == CLASS_RUN {
        SHARED.lock().regions.free(s);
    } else {
        heap::free(s, p);
    }
}

unsafe fn usable_size(p: *mut u8) -> usize {
    let r = Region::of(p);
    if (*r).mapped != 0 {
        return r.addr() + (*r).mapped - p.addr();
    }
    let s = Region::slab(r, p);
    if (*s).class == CLASS_RUN {
        return Region::end_of(r, s) - p.addr();
    }
    (*s).base.addr() + ((*s).slot_of(p) + 1) * (*s).stride as usize - p.addr()
}

#[no_mangle]
pub unsafe extern "C" fn malloc(size: size_t) -> *mut c_void {
    allocate(size).cast()
}

#[no_mangle]
pub unsafe extern "C" fn free(p: *mut c_void) {
    release(p.cast());
}

#[no_mangle]
pub unsafe extern "C" fn calloc(count: size_t, size: size_t) -> *mut c_void {
    let Some(total) = count.checked_mul(size) else {
        set_errno(libc::ENOMEM);
        return ptr::null_mut();
    };
    let p = allocate(total);
    // A block with its own mapping is fresh from the operating system: already zero.
    if !p.is_null() && total <= MAX_RUN {
        p.write_bytes(0, total);
    }
    p.cast()
}

#[no_mangle]
pub unsafe extern "C" fn realloc(p: *mut c_void, size: size_t) -> *mut c_void {
    if p.is_null() {
        return allocate(size).cast();
    }
    let old = usable_size(p.cast());
    if size <= old && (size >= old / 4 || old <= 64) {
        return p;
    }
    let new = allocate(size);
    if !new.is_null() {
        new.copy_from_nonoverlapping(p.cast(), old.min(size));
        release(p.cast());
    }
    new.cast()
}

#[no_mangle]
pub unsafe extern "C" fn aligned_alloc(align: size_t, size: size_t) -> *mut c_void {
    if !align.is_power_of_two() {
        set_errno(libc::EINVAL);
        return ptr::null_mut();
    }
    allocate_aligned(align, size).cast()
}

#[no_mangle]
pub unsafe extern "C" fn memalign(align: size_t, size: size_t) -> *mut c_void {
    aligned_alloc(align, size)
}

#[no_mangle]
pub unsafe extern "C" fn valloc(size: size_t) -> *mut c_void {
    allocate_aligned(OS_PAGE, size).cast()
}

#[no_mangle]
pub unsafe extern "C" fn pvalloc(size: size_t) -> *mut c_void {
    allocate_aligned(OS_PAGE, size.checked_next_multiple_of(OS_PAGE).unwrap_or(usize::MAX)).cast()
}

#[no_mangle]
pub unsafe extern "C" fn posix_memalign(out: *mut *mut c_void, align: size_t, size: size_t) -> c_int {
    if !align.is_power_of_two() || align % size_of::<*mut c_void>() != 0 {
        return libc::EINVAL;
    }
    let saved = *libc::__errno_location();
    let p = allocate_aligned(align, size);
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

extern "C" fn allocator_loaded() {
    unsafe { heap::init() };
}

#[used]
#[link_section = ".init_array"]
static ON_LOAD: extern "C" fn() = allocator_loaded;

const _: () = assert!(MAX_RUN + 2 * OS_PAGE < REGION_SIZE);
