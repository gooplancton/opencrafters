//! Blocks, chunks and free lists.

use std::mem::size_of;
use std::ptr;

/// Every block starts with a header, and the program gets the memory after it.
/// Blocks lie next to each other in a chunk, so `size` leads to the next one
/// and `prev_size` to the one before.
#[repr(C)]
pub struct Header {
    prev_size: usize, // 0 for the first block of a chunk
    tagged_size: usize, // header included, a multiple of 16. The lowest bits hold flags.
}

const USED: usize = 1; // not in a free list
const MAPPED: usize = 2; // has its own mapping, `prev_size` bytes after the start of it

/// Free blocks use the memory after their header for list pointers.
#[repr(C)]
struct FreeBlock {
    header: Header,
    next: *mut FreeBlock,
    prev: *mut FreeBlock,
}

pub const HEADER: usize = size_of::<Header>();
pub const OS_PAGE: usize = 4096;
const MIN_BLOCK: usize = size_of::<FreeBlock>();
const CHUNK: usize = 4 << 20;
const MAPPED_FROM: usize = 512 << 10;
const BINS: usize = 64;

impl Header {
    pub unsafe fn of(p: *mut u8) -> *mut Header {
        p.sub(HEADER).cast()
    }
    pub fn size(&self) -> usize {
        self.tagged_size & !15
    }
    pub fn is_mapped(&self) -> bool {
        self.tagged_size & MAPPED != 0
    }
    fn is_used(&self) -> bool {
        self.tagged_size & USED != 0
    }
}

unsafe fn next_block(h: *mut Header) -> *mut Header {
    h.byte_add((*h).size())
}

/// Sets the size of a block, and tells the next one.
unsafe fn set_size(h: *mut Header, size: usize, flags: usize) {
    (*h).tagged_size = size | flags;
    (*next_block(h)).prev_size = size;
}

/// The last bin whose smallest size isn't larger than `size` (at least 32).
fn bin_of(size: usize) -> usize {
    let top = size.ilog2() as usize;
    ((top - 5) * 4 + (size >> (top - 2) & 3)).min(BINS - 1)
}

fn block_size(size: usize) -> usize {
    ((size + HEADER + 15) & !15).max(MIN_BLOCK)
}

/// For larger alignments, leave room for a free block before the aligned address.
fn extra_for(align: usize) -> usize {
    if align > 16 { align + MIN_BLOCK } else { 0 }
}

unsafe fn map(size: usize) -> *mut u8 {
    let p = libc::mmap(ptr::null_mut(), size, libc::PROT_READ | libc::PROT_WRITE, libc::MAP_PRIVATE | libc::MAP_ANONYMOUS, -1, 0);
    if p == libc::MAP_FAILED { ptr::null_mut() } else { p.cast() }
}

// --- Blocks with their own mapping

pub fn needs_mapping(align: usize, size: usize) -> bool {
    size >= MAPPED_FROM || block_size(size) + extra_for(align) >= MAPPED_FROM
}

pub unsafe fn map_block(align: usize, size: usize) -> *mut u8 {
    let total = (size + HEADER + align + OS_PAGE - 1) & !(OS_PAGE - 1);
    let start = map(total);
    if start.is_null() {
        return start;
    }
    let lead = (start.addr() + HEADER).next_multiple_of(align) - HEADER - start.addr();
    let h: *mut Header = start.add(lead).cast();
    (*h).prev_size = lead;
    (*h).tagged_size = (total - lead) | USED | MAPPED;
    h.add(1).cast()
}

pub unsafe fn unmap_block(h: *mut Header) {
    let lead = (*h).prev_size;
    libc::munmap(h.byte_sub(lead).cast(), lead + (*h).size());
}

// --- All other blocks

pub struct Heap {
    bins: [*mut FreeBlock; BINS], // free lists, four per power of two
    not_empty: u64,               // a bit for each list
}

impl Heap {
    pub const fn new() -> Self {
        Heap { bins: [ptr::null_mut(); BINS], not_empty: 0 }
    }

    unsafe fn insert(&mut self, h: *mut Header) {
        let b: *mut FreeBlock = h.cast();
        let bin = bin_of((*h).size());
        (*b).prev = ptr::null_mut();
        (*b).next = self.bins[bin];
        if !(*b).next.is_null() {
            (*(*b).next).prev = b;
        }
        self.bins[bin] = b;
        self.not_empty |= 1 << bin;
    }

    unsafe fn take_out(&mut self, h: *mut Header) {
        let b: *mut FreeBlock = h.cast();
        let (next, prev) = ((*b).next, (*b).prev);
        if !next.is_null() {
            (*next).prev = prev;
        }
        if !prev.is_null() {
            (*prev).next = next;
            return;
        }
        let bin = bin_of((*h).size());
        self.bins[bin] = next;
        if next.is_null() {
            self.not_empty &= !(1 << bin);
        }
    }

    /// Turns a block into a free one, together with free neighbors.
    pub unsafe fn make_free(&mut self, mut h: *mut Header) {
        let mut size = (*h).size();
        let next = next_block(h);
        if !(*next).is_used() {
            self.take_out(next);
            size += (*next).size();
        }
        if (*h).prev_size != 0 {
            let prev = h.byte_sub((*h).prev_size);
            if !(*prev).is_used() {
                self.take_out(prev);
                size += (*prev).size();
                h = prev;
            }
        }
        set_size(h, size, 0);
        self.insert(h);
    }

    /// Shortens a used block, if what's left over is large enough for a block.
    unsafe fn trim(&mut self, h: *mut Header, size: usize) {
        let left = (*h).size() - size;
        if left < MIN_BLOCK {
            return;
        }
        set_size(h, size, USED);
        let rest = next_block(h);
        set_size(rest, left, USED);
        self.make_free(rest);
    }

    unsafe fn add_chunk(&mut self) -> bool {
        let start = map(CHUNK);
        if start.is_null() {
            return false;
        }
        // A header without a block marks the end. It counts as used, so nothing merges with it.
        let end: *mut Header = start.add(CHUNK - HEADER).cast();
        (*end).tagged_size = USED;
        let first: *mut Header = start.cast();
        (*first).prev_size = 0;
        set_size(first, CHUNK - HEADER, 0);
        self.insert(first);
        true
    }

    unsafe fn find(&self, size: usize) -> *mut Header {
        let bin = bin_of(size);
        // Blocks in this bin may be too small. Look at a few of them only.
        let mut b = self.bins[bin];
        for _ in 0..8 {
            if b.is_null() {
                break;
            }
            if (*b).header.size() >= size {
                return b.cast();
            }
            b = (*b).next;
        }
        // Any block in a higher bin is large enough.
        let higher = if bin + 1 < BINS { self.not_empty >> (bin + 1) << (bin + 1) } else { 0 };
        if higher == 0 { ptr::null_mut() } else { self.bins[higher.trailing_zeros() as usize].cast() }
    }

    pub unsafe fn allocate(&mut self, align: usize, size: usize) -> *mut u8 {
        let extra = extra_for(align);
        let total = block_size(size);
        let mut h = self.find(total + extra);
        if h.is_null() && self.add_chunk() {
            h = self.find(total + extra);
        }
        if h.is_null() {
            return ptr::null_mut();
        }
        self.take_out(h);
        (*h).tagged_size |= USED;
        let start = h.addr() + HEADER;
        if start % align != 0 {
            let before = (start + MIN_BLOCK).next_multiple_of(align) - start;
            let after = (*h).size() - before;
            set_size(h, before, USED);
            let aligned = next_block(h);
            set_size(aligned, after, USED);
            self.make_free(h);
            h = aligned;
        }
        self.trim(h, total);
        h.add(1).cast()
    }

    /// Tries to resize without moving, using the next block if it's free.
    pub unsafe fn resize_in_place(&mut self, h: *mut Header, size: usize) -> bool {
        let total = block_size(size);
        let next = next_block(h);
        if total > (*h).size() && !(*next).is_used() && (*h).size() + (*next).size() >= total {
            self.take_out(next);
            set_size(h, (*h).size() + (*next).size(), USED);
        }
        let fits = total <= (*h).size();
        if fits {
            self.trim(h, total);
        }
        fits
    }
}
