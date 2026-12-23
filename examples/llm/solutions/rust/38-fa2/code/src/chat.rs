//! Conversations, with a calculator the model can use.

use std::io::Write;
use std::path::Path;

use crate::model::{Cache, Model};
use crate::sample::best;
use crate::tokenizer::Tokenizer;

/// Evaluates +, -, *, / and parentheses.
struct Parser<'a> {
    text: &'a [u8],
}

impl Parser<'_> {
    fn peek(&mut self) -> u8 {
        self.text = self.text.trim_ascii_start();
        self.text.first().copied().unwrap_or(0)
    }

    fn total(&mut self) -> Option<f64> {
        let mut value = self.product()?;
        while let sign @ (b'+' | b'-') = self.peek() {
            self.text = &self.text[1..];
            let next = self.product()?;
            value += if sign == b'+' { next } else { -next };
        }
        Some(value)
    }

    fn product(&mut self) -> Option<f64> {
        let mut value = self.factor()?;
        while let sign @ (b'*' | b'/') = self.peek() {
            self.text = &self.text[1..];
            let next = self.factor()?;
            value = if sign == b'*' { value * next } else { value / next };
        }
        Some(value)
    }

    fn factor(&mut self) -> Option<f64> {
        match self.peek() {
            b'-' => {
                self.text = &self.text[1..];
                Some(-self.factor()?)
            }
            b'(' => {
                self.text = &self.text[1..];
                let value = self.total()?;
                (self.peek() == b')').then(|| self.text = &self.text[1..])?;
                Some(value)
            }
            _ => {
                let end = self.text.iter().position(|b| !b.is_ascii_digit() && *b != b'.').unwrap_or(self.text.len());
                let (number, rest) = self.text.split_at(end);
                self.text = rest;
                std::str::from_utf8(number).ok()?.parse().ok()
            }
        }
    }
}

fn calculate(expression: &[u8]) -> Option<String> {
    let text: Vec<u8> = expression.iter().copied().filter(|b| *b != b',').collect();
    let mut parser = Parser { text: &text };
    let value = parser.total()?;
    // Rounded, so that 0.1 + 0.2 is 0.3.
    (parser.peek() == 0 && value.is_finite()).then(|| ((value * 1e8).round() / 1e8).to_string())
}

pub fn chat(directory: &Path, count: usize, gpu: bool) {
    let (model, tokenizer) = (Model::open(directory, gpu), Tokenizer::open(directory));
    let (s, mut cache, mut out) = (&tokenizer.special, Cache::new(&model), std::io::stdout());
    let mut text = vec![s.bos];
    for line in std::io::stdin().lines() {
        text.push(s.user_start);
        text.extend(tokenizer.encode(&line.unwrap()));
        text.extend([s.user_end, s.assistant_start]);
        let mut forced: std::collections::VecDeque<u32> = Default::default();
        let mut expression: Option<Vec<u32>> = None;
        for _ in 0..count {
            if text.len() > model.context {
                break;
            }
            // Everything the cache hasn't seen yet: the new message, or only the last token.
            let logits = model.next(&text[cache.length..], &mut cache);
            let token = forced.pop_front().unwrap_or_else(|| best(&logits));
            if tokenizer.stops(token) {
                break;
            }
            out.write_all(&tokenizer.decode(&[token])).unwrap();
            out.flush().unwrap();
            text.push(token);
            if token == s.python_start {
                expression = Some(Vec::new());
            } else if token == s.python_end {
                if let Some(result) = expression.take().and_then(|ids| calculate(&tokenizer.decode(&ids))) {
                    forced.push_back(s.output_start);
                    forced.extend(tokenizer.encode(&result));
                    forced.push_back(s.output_end);
                }
            } else if let Some(ids) = &mut expression {
                ids.push(token);
            }
        }
        text.push(s.assistant_end);
        out.write_all(b"\n").unwrap();
    }
}
