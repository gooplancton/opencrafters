//! Every thread has a heap that owns slabs, so most calls need no lock.

use crate::lock::Lock;
use crate::regions::*;
use std::cell::Cell;
use std::mem::size_of;
use std::ptr;
use std::sync::atomic::{AtomicPtr, AtomicU32, Ordering::Relaxed};

const CLASSES: usize = 40;
pub const MAX_SMALL: usize = 32 << 10;

// Slabs are grouped by how full they are: 0 to 7 eighths, and completely full.
const BINS: usize = 9;
const BIN_FULL: usize = 8;
const UNLINKED: u8 = 255;

pub struct Heap {
    current: [*mut Slab; CLASSES],      // the slab that new blocks come from
    bins: [[*mut Slab; BINS]; CLASSES], // all others, by how full they are
    pending: AtomicPtr<Slab>,           // slabs with remote frees, under the global lock
    next: *mut Heap,                    // in the list of unused heaps
}

/// What threads share. The lock also protects the remote frees of all slabs.
pub struct Shared {
    pub regions: Regions,
    /// Slabs of finished threads that have both used and free slots.
    abandoned: [*mut Slab; CLASSES],
    unused_heaps: *mut Heap,
    color: usize,
}

pub static SHARED: Lock<Shared> =
    Lock::new(Shared { regions: Regions::new(), abandoned: [ptr::null_mut(); CLASSES], unused_heaps: ptr::null_mut(), color: 0 });

// `const` and a type without a destructor: no lazy initialization, which may allocate.
thread_local! {
    static MY_HEAP: Cell<*mut Heap> = const { Cell::new(ptr::null_mut()) };
}
static EXIT_KEY: AtomicU32 = AtomicU32::new(u32::MAX);

// --- Size classes: 16, 32 ... 128, then four per power of two up to 32 KiB

#[inline(always)]
fn class_of(size: usize) -> usize {
    if size <= 128 {
        return size.saturating_sub(1) >> 4;
    }
    let top = (size - 1).ilog2() as usize;
    (top - 7) * 4 + ((size - 1) >> (top - 2)) + 4
}

fn stride_of(class: usize) -> usize {
    if class < 8 {
        return (class + 1) * 16;
    }
    let size = (5 + class % 4) << (5 + (class - 8) / 4);
    // With an even number of lines, blocks would only use some of the cache
    // sets. For 4096 bytes, just one.
    if size >= 512 && size / LINE % 2 == 0 { size + LINE } else { size }
}

// --- Lists

unsafe fn link(head: &mut *mut Slab, s: *mut Slab) {
    (*s).local.0.prev = ptr::null_mut();
    (*s).local.0.next = *head;
    if !head.is_null() {
        (**head).local.0.prev = s;
    }
    *head = s;
}

unsafe fn unlink(head: &mut *mut Slab, s: *mut Slab) {
    let (next, prev) = ((*s).local.0.next, (*s).local.0.prev);
    if !next.is_null() {
        (*next).local.0.prev = prev;
    }
    if prev.is_null() {
        *head = next;
    } else {
        (*prev).local.0.next = next;
    }
}

// --- Slabs

impl Slab {
    /// The slot that a pointer belongs to. The pointer can be anywhere in it.
    #[inline(always)]
    pub fn slot_of(&self, p: *mut u8) -> usize {
        (((p.addr() - self.base.addr()) as u64 * self.reciprocal) >> 40) as usize
    }

    fn words(&self) -> usize {
        self.count.div_ceil(64) as usize
    }

    #[inline(always)]
    unsafe fn take(&mut self) -> *mut u8 {
        let words = self.words();
        let local = &mut self.local.0;
        for w in local.hint as usize..words.min(BITMAP_WORDS) {
            let bits = local.free[w];
            if bits != 0 {
                local.hint = w as u32;
                local.free[w] = bits & (bits - 1);
                local.used += 1;
                return self.base.add((w * 64 + bits.trailing_zeros() as usize) * self.stride as usize);
            }
        }
        ptr::null_mut()
    }

    /// Makes the slots that other threads freed available. Needs the global lock.
    unsafe fn collect(&mut self) {
        for w in 0..self.words() {
            let freed = std::mem::take(&mut self.remote.0.freed[w]);
            self.local.0.used -= freed.count_ones();
            self.local.0.free[w] |= freed;
        }
        self.local.0.hint = 0;
        self.remote.0.pending = false;
    }
}

impl Shared {
    unsafe fn new_slab(&mut self, class: usize) -> *mut Slab {
        let stride = stride_of(class);
        let pages = if stride > 4096 + LINE { 4 } else { 1 };
        let s = self.regions.allocate(pages);
        if s.is_null() {
            return s;
        }
        let slab = &mut *s;
        let (count, spare) = (pages * PAGE / stride, pages * PAGE % stride);
        self.color += 37; // so that consecutive slabs start far apart
        slab.base = slab.base.add(self.color % (spare / LINE + 1) * LINE);
        slab.class = class as u8;
        slab.stride = stride as u32;
        slab.count = count as u32;
        slab.reciprocal = (1 << 40) / stride as u64 + 1;
        let words = slab.words();
        slab.local.0.free[..words].fill(!0);
        if count % 64 != 0 {
            slab.local.0.free[words - 1] = (1 << (count % 64)) - 1;
        }
        slab.local.0.used = 0;
        slab.local.0.hint = 0;
        slab.local.0.bin = UNLINKED;
        slab.remote.0.freed[..words].fill(0);
        slab.remote.0.pending = false;
        s
    }

    unsafe fn abandon(&mut self, s: *mut Slab) {
        let local = &mut (*s).local.0;
        if local.used == 0 {
            self.regions.free(s);
            return;
        }
        local.bin = UNLINKED;
        if local.used < (*s).count {
            local.bin = 0;
            link(&mut self.abandoned[(*s).class as usize], s);
        }
        (*s).owner.store(ptr::null_mut(), Relaxed);
    }

    /// Frees a block in a slab without an owner.
    unsafe fn free_abandoned(&mut self, s: *mut Slab, slot: usize) {
        let list = &mut self.abandoned[(*s).class as usize];
        let local = &mut (*s).local.0;
        local.free[slot / 64] |= 1 << (slot % 64);
        local.used -= 1;
        if local.bin == UNLINKED {
            local.bin = 0;
            link(list, s);
        }
        if (*s).local.0.used == 0 {
            unlink(list, s);
            self.regions.free(s);
        }
    }

    unsafe fn new_heap(&mut self) -> *mut Heap {
        if self.unused_heaps.is_null() {
            const COUNT: usize = 16;
            let flags = libc::MAP_PRIVATE | libc::MAP_ANONYMOUS;
            let p = libc::mmap(ptr::null_mut(), COUNT * size_of::<Heap>(), libc::PROT_READ | libc::PROT_WRITE, flags, -1, 0);
            if p == libc::MAP_FAILED {
                return ptr::null_mut();
            }
            for i in 0..COUNT {
                let h = p.cast::<Heap>().add(i); // all zeros is an empty heap
                (*h).next = self.unused_heaps;
                self.unused_heaps = h;
            }
        }
        let h = self.unused_heaps;
        self.unused_heaps = (*h).next;
        h
    }
}

// --- Heaps

impl Heap {
    unsafe fn insert(&mut self, s: *mut Slab) {
        let count = (*s).count;
        let local = &mut (*s).local.0;
        let bin = local.used * 8 / count;
        local.bin = bin as u8;
        // The smallest `used` that still belongs in this bin, but `free` must notice when it's 0.
        local.low = (bin * count).div_ceil(8).max(1);
        link(&mut self.bins[(*s).class as usize][bin as usize], s);
    }

    unsafe fn remove(&mut self, s: *mut Slab) {
        let bin = (*s).local.0.bin as usize;
        unlink(&mut self.bins[(*s).class as usize][bin], s);
        (*s).local.0.bin = UNLINKED;
    }

    unsafe fn collect_pending(&mut self, shared: &mut Shared) {
        let mut s = self.pending.swap(ptr::null_mut(), Relaxed);
        while !s.is_null() {
            let next = (*s).remote.0.next_pending;
            (*s).collect();
            if s != self.current[(*s).class as usize] {
                self.remove(s);
                if (*s).local.0.used > 0 {
                    self.insert(s);
                } else {
                    shared.regions.free(s);
                }
            }
            s = next;
        }
    }

    #[inline(never)]
    unsafe fn allocate_slow(&mut self, class: usize) -> *mut u8 {
        if !self.pending.load(Relaxed).is_null() {
            self.collect_pending(&mut SHARED.lock());
        }
        let old = self.current[class];
        if !old.is_null() {
            if (*old).local.0.used < (*old).count {
                return (*old).take();
            }
            self.current[class] = ptr::null_mut();
            self.insert(old);
        }
        // The fullest slab that has room: the emptier ones may then empty completely.
        let fullest = self.bins[class][..BIN_FULL].iter().rev().copied().find(|s| !s.is_null());
        let s = match fullest {
            Some(s) => {
                self.remove(s);
                s
            }
            None => {
                let shared = &mut *SHARED.lock();
                let mut s = shared.abandoned[class];
                if s.is_null() {
                    s = shared.new_slab(class);
                } else {
                    unlink(&mut shared.abandoned[class], s);
                    (*s).local.0.bin = UNLINKED;
                    (*s).local.0.hint = 0;
                }
                if s.is_null() {
                    return ptr::null_mut();
                }
                (*s).owner.store(self, Relaxed);
                s
            }
        };
        (*s).local.0.low = 0; // the current slab stays, even if it's empty
        self.current[class] = s;
        (*s).take()
    }

    #[inline(never)]
    unsafe fn free_low(&mut self, s: *mut Slab) {
        self.remove(s);
        if (*s).local.0.used > 0 {
            self.insert(s);
        } else {
            SHARED.lock().regions.free(s);
        }
    }
}

// --- Threads

unsafe extern "C" fn thread_exit(heap: *mut libc::c_void) {
    let h = &mut *heap.cast::<Heap>();
    MY_HEAP.set(ptr::null_mut());
    let shared = &mut *SHARED.lock();
    h.collect_pending(shared);
    for class in 0..CLASSES {
        let current = std::mem::replace(&mut h.current[class], ptr::null_mut());
        if !current.is_null() {
            shared.abandon(current);
        }
        for bin in &mut h.bins[class] {
            let mut s = std::mem::replace(bin, ptr::null_mut());
            while !s.is_null() {
                let next = (*s).local.0.next;
                shared.abandon(s);
                s = next;
            }
        }
    }
    h.next = shared.unused_heaps;
    shared.unused_heaps = h;
}

#[inline(never)]
unsafe fn start_heap() -> *mut Heap {
    let h = SHARED.lock().new_heap();
    if !h.is_null() {
        MY_HEAP.set(h); // before pthread_setspecific, which may call calloc
        libc::pthread_setspecific(EXIT_KEY.load(Relaxed), h.cast());
    }
    h
}

// fork() only copies the calling thread. If another one holds the lock at that
// moment, nobody would ever unlock it in the child.
unsafe extern "C" fn before_fork() {
    SHARED.raw_lock();
}
unsafe extern "C" fn after_fork() {
    SHARED.raw_unlock();
}

/// Runs when the library is loaded.
pub unsafe fn init() {
    let mut key = 0;
    libc::pthread_key_create(&mut key, Some(thread_exit));
    EXIT_KEY.store(key, Relaxed);
    let early = MY_HEAP.get(); // something may have allocated before this ran
    if !early.is_null() {
        libc::pthread_setspecific(key, early.cast());
    }
    libc::pthread_atfork(Some(before_fork), Some(after_fork), Some(after_fork));
}

// --- The interface for blocks of up to MAX_SMALL bytes

#[inline(always)]
pub unsafe fn allocate(size: usize) -> *mut u8 {
    let class = class_of(size);
    let mut h = MY_HEAP.get();
    if h.is_null() {
        h = start_heap();
        if h.is_null() {
            return ptr::null_mut();
        }
    }
    let s = *(&raw const (*h).current).cast::<*mut Slab>().add(class);
    if !s.is_null() {
        let p = (*s).take();
        if !p.is_null() {
            return p;
        }
    }
    (*h).allocate_slow(class)
}

#[inline(always)]
pub unsafe fn free(s: *mut Slab, p: *mut u8) {
    let slot = (*s).slot_of(p);
    let h = MY_HEAP.get();
    if h.is_null() || (*s).owner.load(Relaxed) != h {
        return free_remote(s, slot);
    }
    let local = &mut (*s).local.0;
    let w = slot / 64;
    local.free[w] |= 1 << (slot % 64);
    local.hint = local.hint.min(w as u32);
    local.used -= 1;
    if local.used < local.low {
        (*h).free_low(s);
    }
}

#[inline(never)]
unsafe fn free_remote(s: *mut Slab, slot: usize) {
    let mut shared = SHARED.lock();
    let owner = (*s).owner.load(Relaxed);
    if owner.is_null() {
        return shared.free_abandoned(s, slot);
    }
    let remote = &mut (*s).remote.0;
    remote.freed[slot / 64] |= 1 << (slot % 64);
    if !remote.pending {
        remote.pending = true;
        remote.next_pending = (*owner).pending.load(Relaxed);
        (*owner).pending.store(s, Relaxed);
    }
}
