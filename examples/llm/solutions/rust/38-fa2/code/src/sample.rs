//! Chooses tokens.

/// Chooses an index at random. The weights don't have to add up to 1.
pub fn pick(weights: &[f64]) -> u32 {
    let mut left = rand::random::<f64>() * weights.iter().sum::<f64>();
    for (i, weight) in weights.iter().enumerate() {
        left -= weight;
        if left < 0.0 {
            return i as u32;
        }
    }
    weights.iter().rposition(|w| *w > 0.0).unwrap() as u32 // only through rounding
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
