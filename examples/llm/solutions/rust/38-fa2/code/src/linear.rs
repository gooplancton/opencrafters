//! Multiplies by a matrix of weights: 32-bit floats, 8-bit integers, or on the GPU.

use std::sync::OnceLock;

use libloading::{Library, Symbol};
use rayon::prelude::*;

use crate::weights::Weights;

const LANES: usize = 16;

/// Written so that the compiler can use SIMD: LANES independent sums.
fn dot(a: &[f32], b: &[f32]) -> f32 {
    let mut sums = [0f32; LANES];
    let (a_chunks, b_chunks) = (a.chunks_exact(LANES), b.chunks_exact(LANES));
    let rest: f32 = a_chunks.remainder().iter().zip(b_chunks.remainder()).map(|(x, y)| x * y).sum();
    for (x, y) in a_chunks.zip(b_chunks) {
        for i in 0..LANES {
            sums[i] += x[i] * y[i];
        }
    }
    sums.iter().sum::<f32>() + rest
}

fn dot_i8(a: &[f32], b: &[u8]) -> f32 {
    let mut sums = [0f32; LANES];
    let (a_chunks, b_chunks) = (a.chunks_exact(LANES), b.chunks_exact(LANES));
    let rest: f32 = a_chunks.remainder().iter().zip(b_chunks.remainder()).map(|(x, y)| x * *y as i8 as f32).sum();
    for (x, y) in a_chunks.zip(b_chunks) {
        for i in 0..LANES {
            sums[i] += x[i] * y[i] as i8 as f32;
        }
    }
    sums.iter().sum::<f32>() + rest
}

pub enum Linear {
    Float { w: Vec<f32>, inputs: usize },
    Int8 { w: Vec<u8>, scale: Vec<f32>, inputs: usize },
    Gpu { w: usize, inputs: usize, outputs: usize },
}

fn library() -> &'static Library {
    static LIBRARY: OnceLock<Library> = OnceLock::new();
    LIBRARY.get_or_init(|| {
        let path = std::env::var("GPU_LIBRARY").expect("GPU_LIBRARY isn't set");
        // Safety: it's our own library.
        unsafe { Library::new(path).expect("could not load the GPU library") }
    })
}

type Upload = unsafe extern "C" fn(*const f32, usize) -> *mut f32;
type Multiply = unsafe extern "C" fn(*const f32, *const f32, *mut f32, i32, i32, i32);

impl Linear {
    pub fn load(weights: &Weights, name: &str, gpu: bool) -> Linear {
        let name = format!("{name}.weight");
        let (outputs, inputs) = weights.shape(&name);
        if weights.tensors[&name].dtype == "I8" {
            let scale = weights.floats(&name.replace(".weight", ".scale"));
            return Linear::Int8 { w: weights.bytes(&name).to_vec(), scale, inputs };
        }
        let w = weights.floats(&name);
        if gpu {
            // Safety: upload copies w.len() floats.
            let pointer = unsafe {
                let upload: Symbol<Upload> = library().get(b"upload").unwrap();
                upload(w.as_ptr(), w.len())
            };
            return Linear::Gpu { w: pointer as usize, inputs, outputs };
        }
        Linear::Float { w, inputs }
    }

    /// Multiplies every row of x.
    pub fn apply(&self, x: &[f32]) -> Vec<f32> {
        match self {
            Linear::Float { w, inputs } => multiply(x, *inputs, w.len() / inputs, |row, j| dot(row, &w[j * inputs..(j + 1) * inputs])),
            Linear::Int8 { w, scale, inputs } => multiply(x, *inputs, scale.len(), |row, j| scale[j] * dot_i8(row, &w[j * inputs..(j + 1) * inputs])),
            Linear::Gpu { w, inputs, outputs } => {
                let n = x.len() / inputs;
                let mut out = vec![0f32; n * outputs];
                // Safety: the sizes match the matrices.
                unsafe {
                    let linear: Symbol<Multiply> = library().get(b"linear").unwrap();
                    linear(*w as *const f32, x.as_ptr(), out.as_mut_ptr(), n as i32, *inputs as i32, *outputs as i32);
                }
                out
            }
        }
    }
}

fn multiply(x: &[f32], inputs: usize, outputs: usize, dot: impl Fn(&[f32], usize) -> f32 + Sync) -> Vec<f32> {
    let mut out = vec![0f32; x.len() / inputs * outputs];
    let compute = |index: usize, part: &mut [f32]| {
        for (i, value) in part.iter_mut().enumerate() {
            let (row, j) = ((index + i) / outputs, (index + i) % outputs);
            *value = dot(&x[row * inputs..(row + 1) * inputs], j);
        }
    };
    if out.len() * inputs < 100_000 {
        compute(0, &mut out); // too small for more than one thread
    } else {
        let size = (50_000 / inputs).max(1);
        out.par_chunks_mut(size).enumerate().for_each(|(i, part)| compute(i * size, part));
    }
    out
}
