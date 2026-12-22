//! The module grid of a symbol: function patterns, format information,
//! masks, codeword placement and blocks.

pub const MAX_VERSION: usize = 10;

/// Rows and columns of the alignment pattern centers, by version.
const ALIGNMENT: [&[usize]; MAX_VERSION] = [
    &[],
    &[6, 18],
    &[6, 22],
    &[6, 26],
    &[6, 30],
    &[6, 34],
    &[6, 22, 38],
    &[6, 24, 42],
    &[6, 26, 46],
    &[6, 28, 50],
];

/// (error correction codewords per block, number of blocks, total data codewords), by version and level (L, M, Q, H).
/// The data codewords are divided as evenly as possible, with the shorter blocks first.
const BLOCKS: [[(usize, usize, usize); 4]; MAX_VERSION] = [
    [(7, 1, 19), (10, 1, 16), (13, 1, 13), (17, 1, 9)],
    [(10, 1, 34), (16, 1, 28), (22, 1, 22), (28, 1, 16)],
    [(15, 1, 55), (26, 1, 44), (18, 2, 34), (22, 2, 26)],
    [(20, 1, 80), (18, 2, 64), (26, 2, 48), (16, 4, 36)],
    [(26, 1, 108), (24, 2, 86), (18, 4, 62), (22, 4, 46)],
    [(18, 2, 136), (16, 4, 108), (24, 4, 76), (28, 4, 60)],
    [(20, 2, 156), (18, 4, 124), (18, 6, 88), (26, 5, 66)],
    [(24, 2, 194), (22, 4, 154), (22, 6, 110), (26, 6, 86)],
    [(30, 2, 232), (22, 5, 182), (20, 8, 132), (24, 8, 100)],
    [(18, 4, 274), (26, 5, 216), (24, 8, 154), (28, 8, 122)],
];

pub struct Format {
    pub level: char,
    pub mask: u8,
}

pub struct Block {
    /// Data codewords, then error correction codewords.
    pub codewords: Vec<u8>,
    pub ec_len: usize,
}

pub struct Grid {
    size: usize,
    dark: Vec<bool>,
}

impl Grid {
    /// Builds a grid by asking for the color of each module (row, column).
    pub fn sample(version: usize, mut dark: impl FnMut(usize, usize) -> bool) -> Grid {
        let size = 17 + 4 * version;
        Grid { size, dark: (0..size * size).map(|i| dark(i / size, i % size)).collect() }
    }

    pub fn version(&self) -> usize {
        (self.size - 17) / 4
    }

    fn at(&self, row: usize, col: usize) -> bool {
        self.dark[row * self.size + col]
    }

    pub fn to_text(&self) -> String {
        self.dark.chunks(self.size).map(|row| row.iter().map(|&d| if d { '#' } else { '.' }).chain(['\n']).collect::<String>()).collect()
    }

    /// The expected color of a module of a finder, timing or alignment pattern.
    fn pattern(&self, row: usize, col: usize) -> Option<bool> {
        let last = self.size - 1;
        let finder = |r: usize, c: usize| {
            let ring = r.abs_diff(3).max(c.abs_diff(3));
            ring != 2 && ring != 4
        };
        if row < 8 && col < 8 {
            return Some(finder(row, col));
        }
        if row < 8 && col > last - 8 {
            return Some(finder(row, last - col));
        }
        if row > last - 8 && col < 8 {
            return Some(finder(last - row, col));
        }
        let centers = ALIGNMENT[self.version() - 1];
        for (i, r) in centers.iter().enumerate() {
            for (j, c) in centers.iter().enumerate() {
                let ring = row.abs_diff(*r).max(col.abs_diff(*c));
                let end = centers.len() - 1;
                let on_finder = matches!((i, j), (0, 0)) || (i == 0 && j == end) || (i == end && j == 0);
                if ring <= 2 && !on_finder {
                    return Some(ring != 1);
                }
            }
        }
        (row == 6 || col == 6).then_some((row + col) % 2 == 0)
    }

    /// Whether a module isn't part of the data.
    fn is_function(&self, row: usize, col: usize) -> bool {
        let n = self.size;
        let format = (row == 8 && (col <= 8 || col >= n - 8)) || (col == 8 && (row <= 8 || row >= n - 8));
        let version = self.version() >= 7 && ((row < 6 && col >= n - 11) || (col < 6 && row >= n - 11));
        format || version || self.pattern(row, col).is_some()
    }

    /// The share of the fixed patterns' modules that have the right color.
    pub fn quality(&self) -> f64 {
        let (mut right, mut total) = (0, 0);
        for row in 0..self.size {
            for col in 0..self.size {
                if let Some(dark) = self.pattern(row, col) {
                    total += 1;
                    right += (self.at(row, col) == dark) as u32;
                }
            }
        }
        right as f64 / total as f64
    }

    /// Reads both copies of the format information, and picks the closest valid value.
    pub fn format(&self) -> Result<Format, String> {
        let n = self.size;
        let first = (0..6).chain([7, 8]).map(|c| (8, c)).chain([7, 5, 4, 3, 2, 1, 0].map(|r| (r, 8)));
        let second = (0..7).map(|i| (n - 1 - i, 8)).chain((n - 8..n).map(|c| (8, c)));
        let read = |bits: &mut dyn Iterator<Item = (usize, usize)>| bits.fold(0u32, |word, (r, c)| word << 1 | self.at(r, c) as u32);
        let copies = [read(&mut { first }), read(&mut { second })];

        let distance = |data: u32| copies.iter().map(|copy| (format_word(data) ^ copy).count_ones()).min().unwrap();
        let data = (0..32).min_by_key(|&data| distance(data)).unwrap();
        if distance(data) > 3 {
            return Err("the format information is damaged".into());
        }
        Ok(Format { level: ['M', 'L', 'H', 'Q'][data as usize >> 3], mask: data as u8 & 7 })
    }

    pub fn unmasked(&self, mask: u8) -> Grid {
        Grid::sample(self.version(), |r, c| self.at(r, c) ^ (!self.is_function(r, c) && is_masked(mask, r, c)))
    }

    /// Reads the codewords in the zigzag order they're placed in.
    pub fn codewords(&self, mask: u8) -> Vec<u8> {
        let grid = self.unmasked(mask);
        let mut bits = Vec::new();
        let mut upwards = true;
        // Pairs of columns, from right to left, skipping the vertical timing pattern
        for right in (1..self.size).rev().step_by(2).map(|c| if c <= 6 { c - 1 } else { c }) {
            for i in 0..self.size {
                let row = if upwards { self.size - 1 - i } else { i };
                for col in [right, right - 1] {
                    if !self.is_function(row, col) {
                        bits.push(grid.at(row, col));
                    }
                }
            }
            upwards = !upwards;
        }
        bits.chunks_exact(8).map(|byte| byte.iter().fold(0, |value, &bit| value << 1 | bit as u8)).collect()
    }

    /// Takes the interleaved blocks apart.
    pub fn blocks(&self, format: &Format) -> Vec<Block> {
        let level = "LMQH".find(format.level).unwrap();
        let (ec_len, count, total) = BLOCKS[self.version() - 1][level];
        let lengths: Vec<usize> = (0..count).map(|i| total / count + (i >= count - total % count) as usize).collect();
        let mut blocks: Vec<Block> = (0..count).map(|_| Block { codewords: Vec::new(), ec_len }).collect();

        let mut codewords = self.codewords(format.mask).into_iter();
        for i in 0..lengths[count - 1] + ec_len {
            for (block, &length) in blocks.iter_mut().zip(&lengths) {
                // Shorter blocks sit out the last round of data codewords.
                let is_data = i < lengths[count - 1];
                if !is_data || i < length {
                    block.codewords.extend(codewords.next());
                }
            }
        }
        blocks
    }
}

/// The 15 bits that encode 5 bits of format data: BCH(15, 5), XORed with a fixed pattern.
fn format_word(data: u32) -> u32 {
    let mut remainder = data << 10;
    for shift in (0..5).rev() {
        if remainder >> (shift + 10) & 1 == 1 {
            remainder ^= 0b101_0011_0111 << shift;
        }
    }
    (data << 10 | remainder) ^ 0b10101_0000010010
}

fn is_masked(mask: u8, r: usize, c: usize) -> bool {
    match mask {
        0 => (r + c) % 2 == 0,
        1 => r % 2 == 0,
        2 => c % 3 == 0,
        3 => (r + c) % 3 == 0,
        4 => (r / 2 + c / 3) % 2 == 0,
        5 => (r * c) % 2 + (r * c) % 3 == 0,
        6 => ((r * c) % 2 + (r * c) % 3) % 2 == 0,
        _ => ((r + c) % 2 + (r * c) % 3) % 2 == 0,
    }
}
