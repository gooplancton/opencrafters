//! Chooses tokens.

use std::collections::hash_map::RandomState;
use std::hash::{BuildHasher, Hasher};

/// xorshift64*, with a different seed in every run.
pub struct Random(u64);

impl Random {
    pub fn new() -> Random {
        Random(RandomState::new().build_hasher().finish() | 1)
    }

    /// From 0 up to 1, without 1.
    pub fn next(&mut self) -> f64 {
        self.0 ^= self.0 >> 12;
        self.0 ^= self.0 << 25;
        self.0 ^= self.0 >> 27;
        (self.0.wrapping_mul(0x2545F4914F6CDD1D) >> 11) as f64 / (1u64 << 53) as f64
    }

    pub fn pick(&mut self, weights: &[f64]) -> u32 {
        let mut left = self.next() * weights.iter().sum::<f64>();
        for (i, weight) in weights.iter().enumerate() {
            left -= weight;
            if left < 0.0 {
                return i as u32;
            }
        }
        weights.iter().rposition(|w| *w > 0.0).unwrap() as u32 // only through rounding
    }
}

pub fn best(logits: &[f32]) -> u32 {
    let mut best = 0;
    for i in 1..logits.len() {
        if logits[i] > logits[best] {
            best = i;
        }
    }
    best as u32
}

pub fn probabilities(logits: &[f32], temperature: f64, top_k: usize) -> Vec<f64> {
    let mut limit = f32::NEG_INFINITY;
    if top_k > 0 && top_k < logits.len() {
        let mut sorted = logits.to_vec();
        sorted.sort_by(|a, b| b.total_cmp(a));
        limit = sorted[top_k - 1];
    }
    let largest = logits[best(logits) as usize];
    let weight = |v: &f32| if *v < limit { 0.0 } else { ((*v - largest) as f64 / temperature).exp() };
    let weights: Vec<f64> = logits.iter().map(weight).collect();
    let sum: f64 = weights.iter().sum();
    weights.iter().map(|w| w / sum).collect()
}
