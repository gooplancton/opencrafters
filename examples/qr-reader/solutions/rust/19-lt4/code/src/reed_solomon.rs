//! Reed-Solomon error correction over GF(256).
//!
//! Polynomials are stored with the lowest power first.

use std::sync::OnceLock;

struct Tables {
    exp: [u8; 255],
    log: [u8; 256],
}

fn tables() -> &'static Tables {
    static TABLES: OnceLock<Tables> = OnceLock::new();
    TABLES.get_or_init(|| {
        let mut t = Tables { exp: [0; 255], log: [0; 256] };
        let mut x = 1u32;
        for i in 0..255 {
            t.exp[i] = x as u8;
            t.log[x as usize] = i as u8;
            x <<= 1;
            if x > 255 {
                x ^= 0x11d;
            }
        }
        t
    })
}

/// 2 to the power of i
fn exp(i: usize) -> u8 {
    tables().exp[i % 255]
}

fn mul(a: u8, b: u8) -> u8 {
    if a == 0 || b == 0 {
        return 0;
    }
    let log = &tables().log;
    exp(log[a as usize] as usize + log[b as usize] as usize)
}

fn div(a: u8, b: u8) -> u8 {
    mul(a, exp(255 - tables().log[b as usize] as usize))
}

fn eval(poly: &[u8], x: u8) -> u8 {
    poly.iter().rev().fold(0, |sum, &c| mul(sum, x) ^ c)
}

/// The block, as a polynomial whose first codeword has the highest power, at 1, 2, 4, 8...
pub fn syndromes(block: &[u8], ec_len: usize) -> Vec<u8> {
    (0..ec_len).map(|i| block.iter().fold(0, |sum, &c| mul(sum, exp(i)) ^ c)).collect()
}

pub struct Error {
    pub position: usize,
    /// XOR the codeword with this to fix it.
    pub value: u8,
}

/// Finds the errors in a block, in order.
pub fn find_errors(block: &[u8], ec_len: usize) -> Result<Vec<Error>, String> {
    let syndromes = syndromes(block, ec_len);
    if syndromes.iter().all(|&s| s == 0) {
        return Ok(Vec::new());
    }
    let locator = berlekamp_massey(&syndromes);
    let count = locator.len() - 1;
    let failed = || "too many errors to correct".to_string();
    if 2 * count > ec_len {
        return Err(failed());
    }
    // Forney's algorithm needs the evaluator polynomial, S(x) * locator(x) mod x^count,
    // and the locator's derivative (in GF(2^n), only odd powers survive).
    let evaluator: Vec<u8> = (0..count).map(|i| (0..=i).fold(0, |sum, j| sum ^ mul(syndromes[i - j], locator[j]))).collect();
    let derivative: Vec<u8> = (1..=count).map(|i| if i % 2 == 1 { locator[i] } else { 0 }).collect();

    let mut errors = Vec::new();
    for position in 0..block.len() {
        let power = block.len() - 1 - position;
        let inverse = exp(255 - power % 255);
        if eval(&locator, inverse) == 0 {
            let slope = eval(&derivative, inverse);
            if slope == 0 {
                return Err(failed());
            }
            errors.push(Error { position, value: mul(exp(power), div(eval(&evaluator, inverse), slope)) });
        }
    }
    // A locator without enough roots means that there were too many errors.
    if errors.len() == count { Ok(errors) } else { Err(failed()) }
}

/// The shortest polynomial whose recurrence generates the syndromes: its roots locate the errors.
fn berlekamp_massey(syndromes: &[u8]) -> Vec<u8> {
    let mut current = vec![1u8];
    let mut previous = vec![1u8];
    let (mut errors, mut shift, mut previous_discrepancy) = (0, 1, 1u8);
    for i in 0..syndromes.len() {
        let discrepancy = (0..=errors.min(current.len() - 1)).fold(0, |sum, j| sum ^ mul(current[j], syndromes[i - j]));
        if discrepancy == 0 {
            shift += 1;
            continue;
        }
        let factor = div(discrepancy, previous_discrepancy);
        let mut next = current.clone();
        next.resize(next.len().max(previous.len() + shift), 0);
        for (j, &c) in previous.iter().enumerate() {
            next[j + shift] ^= mul(factor, c);
        }
        if 2 * errors <= i {
            errors = i + 1 - errors;
            previous = current;
            previous_discrepancy = discrepancy;
            shift = 1;
        } else {
            shift += 1;
        }
        current = next;
    }
    current.resize(errors + 1, 0);
    current
}

/// Repairs a block in place.
pub fn correct(block: &mut [u8], ec_len: usize) -> Result<(), String> {
    for error in find_errors(block, ec_len)? {
        block[error.position] ^= error.value;
    }
    if syndromes(block, ec_len).iter().any(|&s| s != 0) {
        return Err("too many errors to correct".into());
    }
    Ok(())
}
