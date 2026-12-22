//! Points and perspective transforms.

use std::ops::{Add, Mul, Sub};

#[derive(Clone, Copy, Debug)]
pub struct Point {
    pub x: f64,
    pub y: f64,
}

pub fn point(x: f64, y: f64) -> Point {
    Point { x, y }
}

impl Point {
    pub fn length(self) -> f64 {
        self.x.hypot(self.y)
    }

    pub fn dot(self, other: Point) -> f64 {
        self.x * other.x + self.y * other.y
    }

    pub fn cross(self, other: Point) -> f64 {
        self.x * other.y - self.y * other.x
    }
}

impl Add for Point {
    type Output = Point;
    fn add(self, other: Point) -> Point {
        point(self.x + other.x, self.y + other.y)
    }
}

impl Sub for Point {
    type Output = Point;
    fn sub(self, other: Point) -> Point {
        point(self.x - other.x, self.y - other.y)
    }
}

impl Mul<f64> for Point {
    type Output = Point;
    fn mul(self, k: f64) -> Point {
        point(self.x * k, self.y * k)
    }
}

/// Maps (x, y) to ((ax + by + c) / w, (dx + ey + f) / w), with w = gx + hy + 1.
pub struct Transform([f64; 8]);

impl Transform {
    /// The transform that maps four points to four others.
    pub fn from_points(from: [Point; 4], to: [Point; 4]) -> Option<Transform> {
        // Each pair of points gives two linear equations in the eight unknowns.
        let mut m = [[0.0; 9]; 8];
        for i in 0..4 {
            let (p, q) = (from[i], to[i]);
            m[2 * i] = [p.x, p.y, 1.0, 0.0, 0.0, 0.0, -q.x * p.x, -q.x * p.y, q.x];
            m[2 * i + 1] = [0.0, 0.0, 0.0, p.x, p.y, 1.0, -q.y * p.x, -q.y * p.y, q.y];
        }
        // Gauss-Jordan elimination
        for col in 0..8 {
            let pivot = (col..8).max_by(|&a, &b| m[a][col].abs().total_cmp(&m[b][col].abs()))?;
            m.swap(col, pivot);
            if m[col][col].abs() < 1e-9 {
                return None;
            }
            let pivot_row = m[col].map(|v| v / m[col][col]);
            m[col] = pivot_row;
            for (r, row) in m.iter_mut().enumerate() {
                if r != col {
                    let factor = row[col];
                    for (v, p) in row.iter_mut().zip(pivot_row) {
                        *v -= factor * p;
                    }
                }
            }
        }
        Some(Transform(m.map(|row| row[8])))
    }

    pub fn apply(&self, p: Point) -> Point {
        let [a, b, c, d, e, f, g, h] = self.0;
        let w = g * p.x + h * p.y + 1.0;
        point((a * p.x + b * p.y + c) / w, (d * p.x + e * p.y + f) / w)
    }
}
