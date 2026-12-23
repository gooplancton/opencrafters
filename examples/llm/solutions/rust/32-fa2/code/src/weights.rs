//! Reads and writes safetensors files.

use std::collections::BTreeMap;
use std::fs::File;
use std::io::{BufWriter, Write};
use std::path::Path;

use memmap2::Mmap;
use serde_json::{json, Map, Value};

pub struct Info {
    pub dtype: String,
    pub shape: Vec<usize>,
    pub start: usize,
    pub end: usize,
}

/// The numbers stay on disk until they're needed.
pub struct Weights {
    map: Mmap,
    pub tensors: BTreeMap<String, Info>,
}

impl Weights {
    pub fn open(directory: &Path) -> Weights {
        let file = File::open(directory.join("model.safetensors")).expect("could not open the weights");
        // Safety: nothing changes the file while the program runs.
        let map = unsafe { Mmap::map(&file).expect("could not map the weights") };
        let base = 8 + u64::from_le_bytes(map[..8].try_into().unwrap()) as usize;
        let header: Map<String, Value> = serde_json::from_slice(&map[8..base]).expect("invalid header");
        let number = |v: &Value| v.as_u64().unwrap() as usize;
        let tensors = header
            .into_iter()
            .filter(|(name, _)| name != "__metadata__")
            .map(|(name, t)| {
                let info = Info {
                    dtype: t["dtype"].as_str().unwrap().to_string(),
                    shape: t["shape"].as_array().unwrap().iter().map(number).collect(),
                    start: base + number(&t["data_offsets"][0]),
                    end: base + number(&t["data_offsets"][1]),
                };
                (name, info)
            })
            .collect();
        Weights { map, tensors }
    }

    pub fn bytes(&self, name: &str) -> &[u8] {
        let info = self.tensors.get(name).unwrap_or_else(|| panic!("no tensor named {name}"));
        &self.map[info.start..info.end]
    }

    /// (rows, columns)
    pub fn shape(&self, name: &str) -> (usize, usize) {
        let shape = &self.tensors[name].shape;
        (shape[0], shape.get(1).copied().unwrap_or(1))
    }

    pub fn floats(&self, name: &str) -> Vec<f32> {
        let bytes = self.bytes(name);
        match self.tensors[name].dtype.as_str() {
            "F32" => bytes.chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect(),
            "BF16" => bytes.chunks_exact(2).map(|b| f32::from_le_bytes([0, 0, b[0], b[1]])).collect(),
            other => panic!("unknown type {other}"),
        }
    }
}

/// Writes a copy of the model with 8-bit integers, and one scale for every row.
pub fn quantize(source: &Path, target: &Path) -> std::io::Result<()> {
    let weights = Weights::open(source);
    std::fs::create_dir_all(target)?;
    for name in ["config.json", "tokenizer.txt", "special_tokens.json"] {
        std::fs::copy(source.join(name), target.join(name))?;
    }
    let (mut header, mut position) = (Map::new(), 0);
    let mut add = |name: &str, dtype: &str, shape: Value, size: usize| {
        header.insert(name.to_string(), json!({"dtype": dtype, "shape": shape, "data_offsets": [position, position + size]}));
        position += size;
    };
    for name in weights.tensors.keys() {
        let (rows, columns) = weights.shape(name);
        add(name, "I8", json!([rows, columns]), rows * columns);
        add(&name.replace(".weight", ".scale"), "F32", json!([rows]), rows * 4);
    }
    let header = serde_json::to_vec(&header)?;
    let mut file = BufWriter::new(File::create(target.join("model.safetensors"))?);
    file.write_all(&(header.len() as u64).to_le_bytes())?;
    file.write_all(&header)?;
    for name in weights.tensors.keys() {
        let mut scales = Vec::new();
        for row in weights.floats(name).chunks(weights.shape(name).1) {
            let largest = row.iter().fold(0f32, |m, v| m.max(v.abs()));
            let scale = if largest == 0.0 { 1.0 } else { largest / 127.0 };
            let bytes: Vec<u8> = row.iter().map(|v| (v / scale).round() as i8 as u8).collect();
            file.write_all(&bytes)?;
            scales.extend(scale.to_le_bytes());
        }
        file.write_all(&scales)?;
    }
    file.flush()
}
