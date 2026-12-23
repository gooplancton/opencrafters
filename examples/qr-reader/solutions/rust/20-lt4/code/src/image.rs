//! Grayscale images (binary PGM) and thresholding.

use crate::geometry::Point;

pub struct Image {
    pub width: usize,
    pub height: usize,
    pixels: Vec<u8>,
}

impl Image {
    pub fn read(path: &str) -> Result<Image, String> {
        let data = std::fs::read(path).map_err(|e| format!("{path}: {e}"))?;
        Image::parse(&data).ok_or_else(|| format!("{path}: not a valid binary PGM image"))
    }

    fn parse(data: &[u8]) -> Option<Image> {
        if !data.starts_with(b"P5") {
            return None;
        }
        let mut pos = 2;
        let mut numbers = [0usize; 3];
        for number in &mut numbers {
            loop {
                match *data.get(pos)? {
                    b'#' => pos += data[pos..].iter().position(|&b| b == b'\n')?,
                    b if b.is_ascii_whitespace() => pos += 1,
                    _ => break,
                }
            }
            while data.get(pos)?.is_ascii_digit() {
                *number = number.checked_mul(10)? + (data[pos] - b'0') as usize;
                pos += 1;
            }
        }
        let [width, height, max] = numbers;
        let pixels = data.get(pos + 1..)?.get(..width.checked_mul(height)?)?.to_vec();
        (max == 255 && !pixels.is_empty()).then_some(Image { width, height, pixels })
    }

    pub fn range(&self) -> (u8, u8) {
        self.pixels.iter().fold((255, 0), |(lo, hi), &p| (lo.min(p), hi.max(p)))
    }

    /// One threshold for the whole image: halfway between the darkest and brightest pixels.
    pub fn threshold(&self) -> Bitmap {
        let (lo, hi) = self.range();
        let limit = (lo as u32 + hi as u32) as f32 / 2.0;
        self.bitmap(|_, _, p| (p as f32) < limit)
    }

    /// A threshold for every part of the image: halfway between the darkest and
    /// brightest pixels nearby. Areas with little contrast count as light.
    pub fn local_threshold(&self) -> Bitmap {
        const REACH: usize = 2; // in tiles
        let tile = (self.width.min(self.height) / 32).max(4);
        let (columns, rows) = (self.width.div_ceil(tile), self.height.div_ceil(tile));
        let mut ranges = vec![(255u8, 0u8); columns * rows];
        for (i, &p) in self.pixels.iter().enumerate() {
            let (lo, hi) = &mut ranges[i / self.width / tile * columns + i % self.width / tile];
            *lo = p.min(*lo);
            *hi = p.max(*hi);
        }
        let mut limits = Vec::with_capacity(ranges.len());
        for r in 0..rows {
            for c in 0..columns {
                let (mut lo, mut hi) = (255, 0);
                for near in ranges.chunks(columns).take(r + REACH + 1).skip(r.saturating_sub(REACH)) {
                    for &(l, h) in near.iter().take(c + REACH + 1).skip(c.saturating_sub(REACH)) {
                        lo = lo.min(l);
                        hi = hi.max(h);
                    }
                }
                let contrast = (hi - lo) as f32 / hi.max(1) as f32;
                limits.push(if contrast < 0.5 { 0.0 } else { (lo as f32 + hi as f32) / 2.0 });
            }
        }
        self.bitmap(|x, y, p| (p as f32) < limits[y / tile * columns + x / tile])
    }

    /// Averages 3x3 pixels, to reduce noise.
    pub fn smooth(&self) -> Image {
        let (w, h) = (self.width, self.height);
        let mut pixels = Vec::with_capacity(w * h);
        for y in 0..h {
            for x in 0..w {
                let (mut sum, mut count) = (0, 0);
                for ny in y.saturating_sub(1)..(y + 2).min(h) {
                    for nx in x.saturating_sub(1)..(x + 2).min(w) {
                        sum += self.pixels[ny * w + nx] as u32;
                        count += 1;
                    }
                }
                pixels.push((sum / count) as u8);
            }
        }
        Image { width: w, height: h, pixels }
    }

    fn bitmap(&self, is_dark: impl Fn(usize, usize, u8) -> bool) -> Bitmap {
        let dark = self.pixels.iter().enumerate().map(|(i, &p)| is_dark(i % self.width, i / self.width, p)).collect();
        Bitmap { width: self.width, height: self.height, dark }
    }
}

/// A black and white image.
pub struct Bitmap {
    pub width: usize,
    pub height: usize,
    dark: Vec<bool>,
}

impl Bitmap {
    pub fn dark(&self, x: usize, y: usize) -> bool {
        self.dark[y * self.width + x]
    }

    /// Whether the pixel at a point is dark. Everything outside the image is light.
    pub fn dark_at(&self, p: Point) -> bool {
        p.x >= 0.0 && p.y >= 0.0 && (p.x as usize) < self.width && (p.y as usize) < self.height && self.dark(p.x as usize, p.y as usize)
    }
}
