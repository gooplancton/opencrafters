//! Arenas: blocks that are freed together. They come from a few large chunks,
//! one after the other.

use crate::{allocate, release, set_errno};
use libc::{c_void, size_t};
use std::ptr;

const FIRST_CHUNK: usize = 16 << 10;
const MAX_CHUNK: usize = 1 << 20;

#[repr(C, align(16))]
struct Chunk {
    next: *mut Chunk,
    size: usize, // header included
}

pub struct Arena {
    cursor: *mut u8,
    left: usize,         // bytes after the cursor
    chunks: *mut Chunk, // newest first
    next_size: usize,
}

impl Arena {
    unsafe fn start_chunk(&mut self, c: *mut Chunk) {
        self.cursor = c.add(1).cast();
        self.left = (*c).size - size_of::<Chunk>();
    }

    unsafe fn add_chunk(&mut self, size: usize) -> bool {
        let size = self.next_size.max(size + size_of::<Chunk>());
        let c: *mut Chunk = allocate(size).cast();
        if c.is_null() {
            return false;
        }
        c.write(Chunk { next: self.chunks, size });
        self.chunks = c;
        self.next_size = (self.next_size * 2).min(MAX_CHUNK);
        self.start_chunk(c);
        true
    }
}

#[no_mangle]
pub unsafe extern "C" fn arena_create() -> *mut Arena {
    let a: *mut Arena = allocate(size_of::<Arena>()).cast();
    if !a.is_null() {
        a.write(Arena { cursor: ptr::null_mut(), left: 0, chunks: ptr::null_mut(), next_size: FIRST_CHUNK });
    }
    a
}

#[no_mangle]
pub unsafe extern "C" fn arena_malloc(arena: *mut Arena, size: size_t) -> *mut c_void {
    let a = &mut *arena;
    if size > isize::MAX as usize {
        set_errno(libc::ENOMEM);
        return ptr::null_mut();
    }
    let size = size.next_multiple_of(16);
    if size > a.left && !a.add_chunk(size) {
        return ptr::null_mut();
    }
    let p = a.cursor;
    a.cursor = p.add(size);
    a.left -= size;
    p.cast()
}

/// Keeps the largest chunk of up to 1 MiB, so that after a few requests of
/// similar size, one chunk is enough and it's never given back.
#[no_mangle]
pub unsafe extern "C" fn arena_reset(arena: *mut Arena) {
    let a = &mut *arena;
    let mut keep: *mut Chunk = ptr::null_mut();
    let mut c = a.chunks;
    while !c.is_null() {
        let next = (*c).next;
        if (*c).size <= MAX_CHUNK && (keep.is_null() || (*c).size > (*keep).size) {
            release(keep.cast());
            keep = c;
        } else {
            release(c.cast());
        }
        c = next;
    }
    a.chunks = keep;
    a.left = 0;
    a.next_size = FIRST_CHUNK;
    if !keep.is_null() {
        (*keep).next = ptr::null_mut();
        a.next_size = ((*keep).size * 2).min(MAX_CHUNK);
        a.start_chunk(keep);
    }
}

#[no_mangle]
pub unsafe extern "C" fn arena_destroy(arena: *mut Arena) {
    if arena.is_null() {
        return;
    }
    let mut c = (*arena).chunks;
    while !c.is_null() {
        let next = (*c).next;
        release(c.cast());
        c = next;
    }
    release(arena.cast());
}
