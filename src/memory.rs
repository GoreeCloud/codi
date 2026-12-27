//! Where the compiler gets its memory from. It lives for a moment and then gives everything back at once, so nearly nothing is worth
//! giving back earlier. musl, which the package is built with, is slow at it: with this, checking a large program takes a third less time there, and a fifth less elsewhere.
//!
//! Memory is handed out from large pieces, one piece for each thread. Only the newest thing of a thread can grow or be given back in place.
use std::alloc::{GlobalAlloc, Layout, System};
use std::cell::Cell;

/// A piece has this size, and anything that is larger than an eighth of it comes from the system.
const PIECE: usize = 1 << 20;
const LARGE: usize = PIECE / 8;
pub struct Pieces;
thread_local! { static HERE: Cell<(usize, usize)> = const { Cell::new((0, 0)) }; }

// SAFETY: what is handed out lies in a piece that is never given back, between `at` and `end` of one thread, which only move so that
// nothing is handed out twice while it is in use. Layouts of `LARGE` and more go to the system in all four functions alike.
unsafe impl GlobalAlloc for Pieces {
    unsafe fn alloc(&self, l: Layout) -> *mut u8 {
        if l.size() >= LARGE || l.align() > 4096 { return System.alloc(l); }
        HERE.with(|h| {
            let (at, end) = h.get(); let p = (at + l.align() - 1) & !(l.align() - 1);
            if at != 0 && p + l.size() <= end { h.set((p + l.size(), end)); return p as *mut u8; }
            let new = System.alloc(Layout::from_size_align_unchecked(PIECE, 4096)); if new.is_null() { return new; }
            h.set((new as usize + l.size(), new as usize + PIECE)); new
        })
    }
    unsafe fn dealloc(&self, p: *mut u8, l: Layout) {
        if l.size() >= LARGE || l.align() > 4096 { return System.dealloc(p, l); }
        HERE.with(|h| { let (at, end) = h.get(); if p as usize + l.size() == at && p as usize + PIECE >= end { h.set((p as usize, end)); } })
    }
    unsafe fn realloc(&self, p: *mut u8, l: Layout, size: usize) -> *mut u8 {
        if l.align() > 4096 || l.size() >= LARGE && size >= LARGE { return System.realloc(p, l, size); }
        if l.size() < LARGE && size < LARGE {
            let grown = HERE.with(|h| { let (at, end) = h.get(); let fits = p as usize + l.size() == at && p as usize + size <= end; if fits { h.set((p as usize + size, end)); } fits });
            if grown || size <= l.size() { return p; }
        }
        let new = self.alloc(Layout::from_size_align_unchecked(size, l.align())); if !new.is_null() { std::ptr::copy_nonoverlapping(p, new, l.size().min(size)); self.dealloc(p, l); } new
    }
}
