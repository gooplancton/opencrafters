//! The transformer.

use std::path::Path;

use crate::linear::Linear;
use crate::weights::Weights;

/// Divides every row by its root mean square.
pub fn norm(x: &mut [f32], size: usize) {
    for row in x.chunks_mut(size) {
        let mean = row.iter().map(|v| v * v).sum::<f32>() / size as f32;
        let scale = 1.0 / (mean + 1e-6).sqrt();
        row.iter_mut().for_each(|v| *v *= scale);
    }
}

fn normed(x: &[f32], size: usize) -> Vec<f32> {
    let mut x = x.to_vec();
    norm(&mut x, size);
    x
}

fn softmax(x: &mut [f32]) {
    let best = x.iter().copied().fold(f32::NEG_INFINITY, f32::max);
    x.iter_mut().for_each(|v| *v = (*v - best).exp());
    let sum: f32 = x.iter().sum();
    x.iter_mut().for_each(|v| *v /= sum);
}

fn add(x: &mut [f32], y: &[f32]) {
    x.iter_mut().zip(y).for_each(|(a, b)| *a += b);
}

/// The keys and values of all the tokens so far, for every layer.
pub struct Cache {
    keys: Vec<Vec<f32>>,
    values: Vec<Vec<f32>>,
    row: usize,
    pub length: usize,
}

impl Cache {
    pub fn new(model: &Model) -> Cache {
        let empty = vec![Vec::new(); model.layers.len()];
        Cache { keys: empty.clone(), values: empty, row: model.kv_heads * model.head_dim, length: 0 }
    }

    pub fn truncate(&mut self, length: usize) {
        self.length = self.length.min(length);
        for x in self.keys.iter_mut().chain(&mut self.values) {
            x.truncate(self.length * self.row);
        }
    }
}

struct Layer {
    q: Linear,
    k: Linear,
    v: Linear,
    o: Linear,
    fc1: Linear,
    fc2: Linear,
}

enum Embedding {
    Float(Vec<f32>),
    Int8(Vec<u8>),
}

pub struct Model {
    pub dim: usize,
    pub heads: usize,
    kv_heads: usize,
    pub head_dim: usize,
    pub context: usize,
    frequencies: Vec<f64>,
    embedding: Embedding,
    layers: Vec<Layer>,
    head: Linear,
}

impl Model {
    pub fn open(directory: &Path, gpu: bool) -> Model {
        let text = std::fs::read_to_string(directory.join("config.json")).expect("could not read config.json");
        let config: serde_json::Value = serde_json::from_str(&text).unwrap();
        let number = |name: &str| config[name].as_u64().unwrap() as usize;
        let (dim, heads) = (number("hidden_size"), number("num_attention_heads"));
        let theta = config["rope_theta"].as_f64().unwrap();
        let half = dim / heads / 2;
        let weights = Weights::open(directory);
        let name = "model.embed_tokens.weight";
        let layer = |i: usize| {
            let part = |name: &str| Linear::load(&weights, &format!("model.layers.{i}.{name}"), gpu);
            Layer {
                q: part("self_attn.q_proj"),
                k: part("self_attn.k_proj"),
                v: part("self_attn.v_proj"),
                o: part("self_attn.o_proj"),
                fc1: part("mlp.fc1"),
                fc2: part("mlp.fc2"),
            }
        };
        Model {
            dim,
            heads,
            kv_heads: number("num_key_value_heads"),
            head_dim: dim / heads,
            context: number("max_position_embeddings"),
            frequencies: (0..half).map(|i| theta.powf(-(i as f64) / half as f64)).collect(),
            embedding: match weights.tensors[name].dtype.as_str() {
                "I8" => Embedding::Int8(weights.bytes(name).to_vec()),
                _ => Embedding::Float(weights.floats(name)),
            },
            layers: (0..number("num_hidden_layers")).map(layer).collect(),
            head: Linear::load(&weights, "lm_head", gpu),
        }
    }

    pub fn embed(&self, ids: &[u32]) -> Vec<f32> {
        let mut x = Vec::with_capacity(ids.len() * self.dim);
        for id in ids {
            let range = *id as usize * self.dim..(*id as usize + 1) * self.dim;
            match &self.embedding {
                Embedding::Float(w) => x.extend_from_slice(&w[range]),
                // The scale makes no difference, because norm removes it.
                Embedding::Int8(w) => x.extend(w[range].iter().map(|v| *v as i8 as f32)),
            }
        }
        norm(&mut x, self.dim);
        x
    }

    /// Rotates every head of every row by its position, then normalizes it.
    fn rotate(&self, x: &mut [f32], heads: usize, start: usize) {
        let half = self.head_dim / 2;
        for (i, row) in x.chunks_mut(heads * self.head_dim).enumerate() {
            let turns: Vec<(f32, f32)> = self.frequencies.iter().map(|f| ((start + i) as f64 * f).sin_cos()).map(|(s, c)| (s as f32, c as f32)).collect();
            for head in row.chunks_mut(self.head_dim) {
                let (a, b) = head.split_at_mut(half);
                for ((a, b), (sin, cos)) in a.iter_mut().zip(b).zip(&turns) {
                    (*a, *b) = (*a * cos + *b * sin, *b * cos - *a * sin);
                }
                norm(head, self.head_dim);
            }
        }
    }

    /// The queries before the rotation, with every head normalized.
    pub fn query_heads(&self, x: &[f32], layer: usize) -> Vec<f32> {
        let mut q = self.layers[layer].q.apply(x);
        norm(&mut q, self.head_dim);
        q
    }

    pub fn queries(&self, x: &[f32], layer: usize, start: usize) -> Vec<f32> {
        let mut q = self.layers[layer].q.apply(x);
        self.rotate(&mut q, self.heads, start);
        q
    }

    /// Calls `see(head, query, weights)` for all attention weights.
    pub fn attention(&self, x: &[f32], layer: usize, cache: &mut Cache, mut see: impl FnMut(usize, usize, &[f32])) -> Vec<f32> {
        let (d, start) = (self.head_dim, cache.length);
        let q = self.queries(x, layer, start);
        let mut k = self.layers[layer].k.apply(x);
        self.rotate(&mut k, self.kv_heads, start);
        cache.keys[layer].extend(k);
        cache.values[layer].extend(self.layers[layer].v.apply(x));
        let (keys, values) = (&cache.keys[layer], &cache.values[layer]);

        let mut out = vec![0f32; x.len()];
        for (i, row) in out.chunks_mut(self.dim).enumerate() {
            for (head, out) in row.chunks_mut(d).enumerate() {
                let query = &q[i * self.dim + head * d..][..d];
                let shared = head * self.kv_heads / self.heads * d;
                // Only the tokens up to this one: the future is never looked at.
                let mut weights: Vec<f32> = (0..=start + i)
                    .map(|j| keys[j * cache.row + shared..][..d].iter().zip(query).map(|(a, b)| a * b).sum::<f32>() / (d as f32).sqrt())
                    .collect();
                softmax(&mut weights);
                see(head, i, &weights);
                for (j, weight) in weights.iter().enumerate() {
                    values[j * cache.row + shared..][..d].iter().zip(out.iter_mut()).for_each(|(v, o)| *o += weight * v);
                }
            }
        }
        self.layers[layer].o.apply(&out)
    }

    pub fn mlp(&self, x: &[f32], layer: usize) -> Vec<f32> {
        let mut y = self.layers[layer].fc1.apply(x);
        y.iter_mut().for_each(|v| *v = v.max(0.0).powi(2));
        self.layers[layer].fc2.apply(&y)
    }

    pub fn hidden(&self, ids: &[u32], cache: &mut Cache) -> Vec<f32> {
        let mut x = self.embed(ids);
        for layer in 0..self.layers.len() {
            let y = self.attention(&normed(&x, self.dim), layer, cache, |_, _, _| {});
            add(&mut x, &y);
            let y = self.mlp(&normed(&x, self.dim), layer);
            add(&mut x, &y);
        }
        cache.length += ids.len();
        norm(&mut x, self.dim);
        x
    }

    /// The logits after each of the `last` last tokens.
    pub fn logits(&self, ids: &[u32], cache: &mut Cache, last: usize) -> Vec<Vec<f32>> {
        let x = self.hidden(ids, cache);
        let mut y = self.head.apply(&x[(ids.len() - last) * self.dim..]);
        y.iter_mut().for_each(|v| *v = 15.0 * (*v / 15.0).tanh());
        y.chunks(y.len() / last).map(<[f32]>::to_vec).collect()
    }

    pub fn next(&self, ids: &[u32], cache: &mut Cache) -> Vec<f32> {
        self.logits(ids, cache, 1).pop().unwrap()
    }
}
