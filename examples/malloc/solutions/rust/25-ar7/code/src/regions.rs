//! Gets memory from the operating system: 2 MiB regions, divided into 64 KiB
//! pages, and separate mappings for very large blocks.
//!
//! Nothing is stored next to the blocks. A region is aligned to its size, so
//! `free` finds the region of a pointer, and in it the slab, with a bit mask.

use crate::heap::Heap;
use std::mem::{offset_of, size_of};
use std::ptr;
use std::sync::atomic::{AtomicPtr, AtomicUsize, Ordering::Relaxed};

pub const LINE: usize = 64;
pub const REGION_SIZE: usize = 2 << 20;
pub const PAGE_SHIFT: usize = 16;
pub const PAGE: usize = 1 << PAGE_SHIFT;
pub const PAGES_PER_REGION: usize = 32;
pub const BITMAP_WORDS: usize = 64;
/// The class of a "slab" that is a single block of whole pages.
pub const CLASS_RUN: u8 = 255;

const OS_PAGE: usize = 4096;
/// Empty regions to keep: a program that allocates and frees the same few
/// megabytes in a loop shouldn't need the operating system every time.
const MAX_EMPTY: usize = 4;
const ALL_FREE: u32 = !1; // page 0 holds the region's own bookkeeping

/// A group of 64 bytes that different threads don't write to at the same time.
#[repr(C, align(64))]
pub struct Aligned<T>(pub T);

/// A run of pages, divided into slots of the same size.
#[repr(C)]
pub struct Slab {
    // Read by every thread that frees a block, rarely written.
    pub owner: AtomicPtr<Heap>, // null if the thread that owned it is gone
    pub base: *mut u8,
    pub reciprocal: u64, // 2^40 / stride, rounded up: a division is a multiplication
    pub stride: u32,
    pub count: u32,
    pub class: u8,
    pub first_page: u8,
    pub pages: u8,
    // Only touched by the owner.
    pub local: Aligned<Local>,
    // Blocks freed by other threads. Protected by the global lock.
    pub remote: Aligned<Remote>,
}

#[repr(C)]
pub struct Local {
    pub free: [u64; BITMAP_WORDS],
    pub used: u32,
    pub low: u32,  // `free` has more to do when `used` drops below this
    pub hint: u32, // no free slots in the words before this one
    pub bin: u8,
    pub next: *mut Slab,
    pub prev: *mut Slab,
}

#[repr(C)]
pub struct Remote {
    pub freed: [u64; BITMAP_WORDS],
    pub next_pending: *mut Slab,
    pub pending: bool,
}

#[repr(C)]
pub struct Region {
    // Both kinds of region start with this.
    pub mapped: usize, // for a block with its own mapping: the size of the mapping. Otherwise 0.
    free_pages: u32,
    next: *mut Region,
    prev: *mut Region,
    // Only in regions that are divided into pages.
    slab_of_page: [*mut Slab; PAGES_PER_REGION],
    slabs: [Slab; PAGES_PER_REGION],
}

const _: () = assert!(size_of::<Region>() <= PAGE && offset_of!(Region, slab_of_page) <= LINE);

impl Region {
    /// Takes any pointer into a slab, or to a block in its own mapping. The -1 is for
    /// blocks aligned to 2 MiB or more: they start where the next region would.
    #[inline(always)]
    pub unsafe fn of(p: *mut u8) -> *mut Region {
        p.map_addr(|a| (a - 1) & !(REGION_SIZE - 1)).cast()
    }

    #[inline(always)]
    pub unsafe fn slab(r: *mut Region, p: *mut u8) -> *mut Slab {
        *(&raw const (*r).slab_of_page).cast::<*mut Slab>().add((p.addr() - r.addr()) >> PAGE_SHIFT)
    }

    /// The end of a run of pages.
    pub unsafe fn end_of(r: *mut Region, s: *mut Slab) -> usize {
        r.addr() + ((*s).first_page + (*s).pages) as usize * PAGE
    }
}

/// Maps `size` bytes, aligned to 2 MiB.
unsafe fn map_aligned(size: usize) -> *mut u8 {
    let flags = libc::MAP_PRIVATE | libc::MAP_ANONYMOUS | libc::MAP_NORESERVE;
    let p = libc::mmap(ptr::null_mut(), size + REGION_SIZE, libc::PROT_READ | libc::PROT_WRITE, flags, -1, 0);
    if p == libc::MAP_FAILED {
        return ptr::null_mut();
    }
    let before = p.addr().next_multiple_of(REGION_SIZE) - p.addr();
    let aligned: *mut u8 = p.cast::<u8>().add(before);
    if before > 0 {
        libc::munmap(p, before);
    }
    if before < REGION_SIZE {
        libc::munmap(aligned.add(size).cast(), REGION_SIZE - before);
    }
    aligned
}

/// The start of `count` consecutive free pages.
fn find_run(mut free: u32, count: usize) -> Option<usize> {
    for _ in 1..count {
        free &= free >> 1;
    }
    (free != 0).then(|| free.trailing_zeros() as usize)
}

/// All regions, by their number of free pages, so the fullest ones get used first.
pub struct Regions {
    by_free: [*mut Region; PAGES_PER_REGION],
    empty: usize,
    color: usize,
}

impl Regions {
    pub const fn new() -> Self {
        Regions { by_free: [ptr::null_mut(); PAGES_PER_REGION], empty: 0, color: 0 }
    }

    unsafe fn push(&mut self, r: *mut Region) {
        let head = &mut self.by_free[(*r).free_pages.count_ones() as usize];
        (*r).prev = ptr::null_mut();
        (*r).next = *head;
        if !head.is_null() {
            (**head).prev = r;
        }
        *head = r;
    }

    unsafe fn remove(&mut self, r: *mut Region) {
        let (next, prev) = ((*r).next, (*r).prev);
        if !next.is_null() {
            (*next).prev = prev;
        }
        if prev.is_null() {
            self.by_free[(*r).free_pages.count_ones() as usize] = next;
        } else {
            (*prev).next = next;
        }
    }

    unsafe fn find(&self, pages: usize) -> Option<(*mut Region, usize)> {
        for &first in &self.by_free[pages..] {
            let mut r = first;
            while !r.is_null() {
                if let Some(page) = find_run((*r).free_pages, pages) {
                    return Some((r, page));
                }
                r = (*r).next;
            }
        }
        None
    }

    /// Returns a slab with only its place filled in, or null.
    pub unsafe fn allocate(&mut self, pages: usize) -> *mut Slab {
        let (r, first) = match self.find(pages) {
            Some((r, first)) => {
                self.remove(r);
                self.empty -= ((*r).free_pages == ALL_FREE) as usize;
                (r, first)
            }
            None => {
                let r: *mut Region = map_aligned(REGION_SIZE).cast();
                if r.is_null() {
                    return ptr::null_mut();
                }
                libc::madvise(r.cast(), REGION_SIZE, libc::MADV_HUGEPAGE);
                (*r).free_pages = ALL_FREE;
                (r, 1)
            }
        };
        (*r).free_pages &= !(((1u32 << pages) - 1) << first);
        self.push(r);
        let s = (&raw mut (*r).slabs).cast::<Slab>().add(first);
        (*s).first_page = first as u8;
        (*s).pages = pages as u8;
        (*s).base = r.cast::<u8>().add(first * PAGE);
        for i in first..first + pages {
            (*r).slab_of_page[i] = s;
        }
        s
    }

    pub unsafe fn free(&mut self, s: *mut Slab) {
        let r = Region::of(s.cast());
        self.remove(r);
        (*r).free_pages |= ((1u32 << (*s).pages) - 1) << (*s).first_page;
        if (*r).free_pages == ALL_FREE {
            if self.empty == MAX_EMPTY {
                libc::munmap(r.cast(), REGION_SIZE);
                return;
            }
            self.empty += 1;
        }
        self.push(r);
    }

    /// A block of whole pages, for sizes that would waste too much in a slab.
    pub unsafe fn allocate_run(&mut self, size: usize) -> *mut u8 {
        let s = self.allocate((size + OS_PAGE).div_ceil(PAGE));
        if s.is_null() {
            return ptr::null_mut();
        }
        (*s).owner.store(ptr::null_mut(), Relaxed);
        (*s).class = CLASS_RUN;
        self.color += 1;
        (*s).base = (*s).base.add(self.color % 64 * LINE); // see allocate_mapping
        (*s).base
    }
}

/// A block with its own mapping. `size` and `align` are less than 2^62.
pub unsafe fn allocate_mapping(size: usize, align: usize) -> *mut u8 {
    // Blocks of the same size would all start at the same offset in a page,
    // and compete for the same cache sets. Start each one on another line.
    static COLOR: AtomicUsize = AtomicUsize::new(0);
    let (mut offset, mut lead) = (align, 0);
    if align <= LINE {
        offset = 2 * LINE + COLOR.fetch_add(1, Relaxed) % 62 * LINE;
    } else if align > REGION_SIZE {
        lead = align - REGION_SIZE; // skipped, so that the header is at most 2 MiB before the block
    }
    let mut total = (offset + size).next_multiple_of(OS_PAGE);
    let mut base;
    if align <= REGION_SIZE {
        base = map_aligned(total);
        if base.is_null() {
            return base;
        }
    } else {
        let p = map_aligned(total + align);
        if p.is_null() {
            return p;
        }
        let before = p.addr().next_multiple_of(align) - p.addr();
        base = p.add(before);
        if before > 0 {
            libc::munmap(p.cast(), before);
        }
        libc::munmap(base.add(total).cast(), align - before);
        libc::munmap(base.cast(), lead);
        base = base.add(lead);
        offset -= lead;
        total -= lead;
    }
    if size >= REGION_SIZE {
        libc::madvise(base.cast(), total, libc::MADV_HUGEPAGE);
    }
    (*base.cast::<Region>()).mapped = total;
    base.add(offset)
}

pub unsafe fn free_mapping(r: *mut Region) {
    libc::munmap(r.cast(), (*r).mapped);
}
