//! Watermarks: tokens are chosen with secret numbers that can be calculated again later.

use crate::sample::best;
use std::collections::HashSet;

fn mix(x: u64) -> u64 {
    let x = x.wrapping_add(0x9e3779b97f4a7c15);
    let x = (x ^ (x >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
    let x = (x ^ (x >> 27)).wrapping_mul(0x94d049bb133111eb);
    x ^ (x >> 31)
}

/// The secret numbers of all tokens at one position.
pub struct Secrets(u64);

impl Secrets {
    pub fn new(key: u64, previous: &[u32]) -> Secrets {
        Secrets(previous.iter().fold(mix(key), |h, token| mix(h.wrapping_add(*token as u64))))
    }

    /// A number from 0 up to 1.
    pub fn of(&self, token: u32) -> f64 {
        (mix(self.0.wrapping_add(token as u64)) >> 11) as f64 / (1u64 << 53) as f64
    }
}

pub fn is_green(u: f64) -> bool {
    u < 0.5
}

fn last(text: &[u32], n: usize) -> &[u32] {
    &text[text.len().saturating_sub(n)..]
}

pub fn choose_green(key: u64, bonus: f32, text: &[u32], logits: &[f32]) -> u32 {
    let secrets = Secrets::new(key, last(text, 1));
    let raised = |(i, y): (usize, &f32)| if is_green(secrets.of(i as u32)) { y + bonus } else { *y };
    best(&logits.iter().enumerate().map(raised).collect::<Vec<_>>())
}

pub fn choose_invisible(key: u64, probabilities: &[f64], text: &[u32]) -> u32 {
    let secrets = Secrets::new(key, last(text, 4));
    // The logarithm of u ^ (1 / p), which is in the same order.
    let score = |i: usize| secrets.of(i as u32).ln() / probabilities[i];
    let allowed = (0..probabilities.len()).filter(|i| probabilities[*i] > 0.0);
    allowed.max_by(|a, b| score(*a).total_cmp(&score(*b))).unwrap() as u32
}

/// The secret number of every token that has `before` tokens in front of it, without repetitions.
pub fn of_text(key: u64, ids: &[u32], before: usize) -> Vec<f64> {
    let groups: HashSet<&[u32]> = ids.windows(before + 1).collect();
    groups.iter().map(|group| Secrets::new(key, &group[..before]).of(group[before])).collect()
}
