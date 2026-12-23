//! Turns text into token ids and back.

use std::collections::HashMap;
use std::path::Path;

use fancy_regex::Regex;

const PATTERN: &str = concat!(
    r"'(?i:[sdmt]|ll|ve|re)|[^\r\n\p{L}\p{N}]?+\p{L}+|\p{N}{1,2}| ?[^\s\p{L}\p{N}]++[\r\n]*",
    r"|\s*[\r\n]|\s+(?!\S)|\s+"
);

pub fn split(text: &str) -> Vec<&str> {
    let pattern = Regex::new(PATTERN).unwrap();
    pattern.find_iter(text).map(|m| m.unwrap().as_str()).collect()
}

pub struct Special {
    pub bos: u32,
    pub user_start: u32,
    pub user_end: u32,
    pub assistant_start: u32,
    pub assistant_end: u32,
    pub python_start: u32,
    pub python_end: u32,
    pub output_start: u32,
    pub output_end: u32,
}

pub struct Tokenizer {
    tokens: Vec<Vec<u8>>,
    ids: HashMap<Vec<u8>, u32>,
    names: HashMap<u32, String>,
    pub special: Special,
}

impl Tokenizer {
    pub fn open(directory: &Path) -> Tokenizer {
        let text = std::fs::read_to_string(directory.join("tokenizer.txt")).expect("could not read the tokens");
        let hex = |line: &str| (0..line.len()).step_by(2).map(|i| u8::from_str_radix(&line[i..i + 2], 16).unwrap()).collect();
        let tokens: Vec<Vec<u8>> = text.lines().map(hex).collect();
        let ids = tokens.iter().enumerate().map(|(i, t)| (t.clone(), i as u32)).collect();
        let text = std::fs::read_to_string(directory.join("special_tokens.json")).expect("could not read the special tokens");
        let special: HashMap<String, u32> = serde_json::from_str(&text).unwrap();
        let id = |name: &str| special[&format!("<|{name}|>")];
        Tokenizer {
            tokens,
            ids,
            special: Special {
                bos: id("bos"),
                user_start: id("user_start"),
                user_end: id("user_end"),
                assistant_start: id("assistant_start"),
                assistant_end: id("assistant_end"),
                python_start: id("python_start"),
                python_end: id("python_end"),
                output_start: id("output_start"),
                output_end: id("output_end"),
            },
            names: special.into_iter().map(|(name, id)| (id, name)).collect(),
        }
    }

    pub fn stops(&self, token: u32) -> bool {
        token == self.special.assistant_end || token == self.special.bos
    }

    pub fn decode(&self, ids: &[u32]) -> Vec<u8> {
        ids.iter().flat_map(|id| self.names.get(id).map_or_else(|| self.tokens[*id as usize].clone(), |n| n.clone().into_bytes())).collect()
    }

    pub fn merge(&self, chunk: &[u8]) -> Vec<u32> {
        // The chunk is cut at these positions.
        let mut cuts: Vec<usize> = (0..=chunk.len()).collect();
        loop {
            let ranks = (0..cuts.len().saturating_sub(2)).filter_map(|i| self.ids.get(&chunk[cuts[i]..cuts[i + 2]]).map(|id| (*id, i)));
            match ranks.min() {
                Some((_, i)) => cuts.remove(i + 1),
                None => return cuts.windows(2).map(|w| self.ids[&chunk[w[0]..w[1]]]).collect(),
            };
        }
    }

    pub fn encode(&self, text: &str) -> Vec<u32> {
        split(text).iter().flat_map(|chunk| self.merge(chunk.as_bytes())).collect()
    }
}

/// The pairs of ids that the new tokens (256, 257...) consist of.
pub fn train(text: &str, size: u32) -> Vec<(u32, u32)> {
    let mut counts: HashMap<&str, usize> = HashMap::new();
    for chunk in split(text) {
        *counts.entry(chunk).or_default() += 1;
    }
    let mut words: Vec<(Vec<u32>, usize)> = counts.into_iter().map(|(chunk, n)| (chunk.bytes().map(u32::from).collect(), n)).collect();
    let mut merges = Vec::new();
    for new in 256..size {
        let mut pairs: HashMap<(u32, u32), usize> = HashMap::new();
        for (ids, n) in &words {
            for pair in ids.windows(2) {
                *pairs.entry((pair[0], pair[1])).or_default() += n;
            }
        }
        let Some((&best, _)) = pairs.iter().min_by_key(|(pair, n)| (usize::MAX - **n, **pair)) else { break };
        merges.push(best);
        for (ids, _) in &mut words {
            let mut i = 0;
            while i + 1 < ids.len() {
                if (ids[i], ids[i + 1]) == best {
                    ids.splice(i..i + 2, [new]);
                }
                i += 1;
            }
        }
    }
    merges
}
