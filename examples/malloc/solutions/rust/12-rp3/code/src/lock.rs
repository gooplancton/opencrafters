//! A mutex that never allocates, and that can be locked in one function and
//! unlocked in another, which `fork` handlers need.

use std::cell::UnsafeCell;
use std::ops::{Deref, DerefMut};

pub struct Lock<T> {
    mutex: UnsafeCell<libc::pthread_mutex_t>,
    value: UnsafeCell<T>,
}

// The value is only reachable through a guard, and there's one guard at a time.
unsafe impl<T> Sync for Lock<T> {}

pub struct Guard<'a, T>(&'a Lock<T>);

impl<T> Lock<T> {
    pub const fn new(value: T) -> Self {
        Lock { mutex: UnsafeCell::new(libc::PTHREAD_MUTEX_INITIALIZER), value: UnsafeCell::new(value) }
    }

    pub fn lock(&self) -> Guard<'_, T> {
        unsafe { self.raw_lock() };
        Guard(self)
    }

    pub unsafe fn raw_lock(&self) {
        libc::pthread_mutex_lock(self.mutex.get());
    }

    pub unsafe fn raw_unlock(&self) {
        libc::pthread_mutex_unlock(self.mutex.get());
    }
}

impl<T> Deref for Guard<'_, T> {
    type Target = T;
    fn deref(&self) -> &T {
        unsafe { &*self.0.value.get() }
    }
}

impl<T> DerefMut for Guard<'_, T> {
    fn deref_mut(&mut self) -> &mut T {
        unsafe { &mut *self.0.value.get() }
    }
}

impl<T> Drop for Guard<'_, T> {
    fn drop(&mut self) {
        unsafe { self.0.raw_unlock() };
    }
}
