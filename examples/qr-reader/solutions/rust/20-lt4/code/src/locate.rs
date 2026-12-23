//! Finds symbols in a black and white image: finder patterns, then the alignment
//! pattern, then a perspective transform to sample the module grid.

use crate::geometry::{point, Point, Transform};
use crate::image::Bitmap;
use crate::symbol::{Grid, MAX_VERSION};

pub struct Candidate {
    /// Centers of the finder patterns: top left, top right, bottom left.
    pub finders: [Point; 3],
    pub grid: Grid,
    /// The share of function pattern modules that look right (1.0 is perfect).
    pub quality: f64,
}

struct Finder {
    center: Point,
    module: f64,
    /// How many rows this pattern was seen in.
    rows: usize,
}

/// Every plausible symbol, best first.
pub fn find_symbols(bitmap: &Bitmap) -> Vec<Candidate> {
    let mut finders = find_finders(bitmap);
    finders.sort_by_key(|f| std::cmp::Reverse(f.rows));
    finders.truncate(10);

    let mut candidates = Vec::new();
    for corner in 0..finders.len() {
        for a in 0..finders.len() {
            for b in a + 1..finders.len() {
                if a != corner && b != corner {
                    if let Some(corners) = order_finders(&finders[corner], &finders[a], &finders[b]) {
                        sample_symbol(bitmap, corners, &mut candidates);
                    }
                }
            }
        }
    }
    candidates.sort_by(|a, b| b.quality.total_cmp(&a.quality));
    candidates
}

// ---------------------------------------------------------------- finder patterns

/// Looks for dark-light-dark-light-dark runs in 1:1:3:1:1 proportions.
fn find_finders(bitmap: &Bitmap) -> Vec<Finder> {
    let mut found: Vec<Finder> = Vec::new();
    for y in 0..bitmap.height {
        let mut starts = Vec::new(); // where each run starts; even runs are light
        let mut color = true;
        for x in 0..bitmap.width {
            if bitmap.dark(x, y) != color || x == 0 {
                if x == 0 && bitmap.dark(x, y) {
                    starts.push(0); // an empty light run
                }
                starts.push(x);
                color = bitmap.dark(x, y);
            }
        }
        starts.push(bitmap.width);
        for i in (1..starts.len().saturating_sub(5)).step_by(2) {
            let runs = [0, 1, 2, 3, 4].map(|k| (starts[i + k + 1] - starts[i + k]) as f64);
            if module_size(runs).is_none() {
                continue;
            }
            let x = (starts[i + 2] + starts[i + 3]) as f64 / 2.0;
            // Check the vertical line through the center, then the horizontal one again.
            let Some((center, _)) = cross_check(bitmap, point(x, y as f64 + 0.5), point(0.0, 1.0)) else { continue };
            let Some((center, module)) = cross_check(bitmap, center, point(1.0, 0.0)) else { continue };
            match found.iter_mut().find(|f| (f.center - center).length() < f.module) {
                Some(f) => {
                    let n = f.rows as f64;
                    f.center = (f.center * n + center) * (1.0 / (n + 1.0));
                    f.module = (f.module * n + module) / (n + 1.0);
                    f.rows += 1;
                }
                None => found.push(Finder { center, module, rows: 1 }),
            }
        }
    }
    found
}

fn module_size(runs: [f64; 5]) -> Option<f64> {
    let module = runs.iter().sum::<f64>() / 7.0;
    let close = |run: f64, modules: f64| (run - modules * module).abs() < 0.6 * module.max(1.0) * modules.sqrt();
    (runs.iter().zip([1.0, 1.0, 3.0, 1.0, 1.0]).all(|(&r, m)| close(r, m))).then_some(module)
}

/// Checks the proportions along a line through `p`, and returns the middle of the center run.
fn cross_check(bitmap: &Bitmap, p: Point, direction: Point) -> Option<(Point, f64)> {
    let ahead = run_lengths(bitmap, p, direction)?;
    let behind = run_lengths(bitmap, p, direction * -1.0)?;
    let module = module_size([behind[2], behind[1], behind[0] + ahead[0], ahead[1], ahead[2]])?;
    Some((p + direction * ((ahead[0] - behind[0]) / 2.0), module))
}

/// The lengths of the dark, light and dark runs from the center of a finder pattern outwards.
fn run_lengths(bitmap: &Bitmap, center: Point, direction: Point) -> Option<[f64; 3]> {
    const STEP: f64 = 0.25;
    let limit = (bitmap.width + bitmap.height) as f64;
    let mut at = 0.0;
    let mut runs = [0.0; 3];
    for (i, run) in runs.iter_mut().enumerate() {
        let start = at;
        while bitmap.dark_at(center + direction * at) == (i % 2 == 0) {
            at += STEP;
            if at > limit {
                return None;
            }
        }
        *run = at - start;
    }
    Some(runs)
}

/// Checks that three finder patterns could belong together, and tells which one is which.
fn order_finders(corner: &Finder, a: &Finder, b: &Finder) -> Option<[Point; 3]> {
    let (u, v) = (a.center - corner.center, b.center - corner.center);
    let cosine = u.dot(v) / (u.length() * v.length());
    let ratio = u.length() / v.length();
    let sizes = [corner.module, a.module, b.module];
    let (min, max) = (sizes.iter().copied().fold(f64::MAX, f64::min), sizes.iter().copied().fold(0.0, f64::max));
    if cosine.abs() > 0.4 || !(0.65..1.55).contains(&ratio) || max > 1.8 * min {
        return None;
    }
    // With y pointing down, top right -> bottom left is a clockwise turn around the top left one.
    Some(if u.cross(v) > 0.0 { [corner.center, a.center, b.center] } else { [corner.center, b.center, a.center] })
}

// ---------------------------------------------------------------- sampling

fn sample_symbol(bitmap: &Bitmap, finders: [Point; 3], out: &mut Vec<Candidate>) {
    let [tl, tr, bl] = finders;
    let (Some(across), Some(down)) = (modules_between(bitmap, tl, tr), modules_between(bitmap, tl, bl)) else { return };
    // The centers are size - 7 = 10 + 4 * version modules apart. This is an
    // estimate, so try the neighbors too: the timing patterns will tell.
    let estimate = (((across + down) / 2.0 - 10.0) / 4.0).round() as i32;
    for version in estimate - 1..=estimate + 1 {
        if !(1..=MAX_VERSION as i32).contains(&version) {
            continue;
        }
        let version = version as usize;
        let far = 13.5 + 4.0 * version as f64; // the finder centers are at 3.5 and here
        let parallelogram = tr + bl - tl;
        let mut fourth = vec![(point(far, far), parallelogram)];
        if version > 1 {
            let near = far - 3.0;
            let share = (near - 3.5) / (far - 3.5);
            let (right, below) = ((tr - tl) * (1.0 / (far - 3.5)), (bl - tl) * (1.0 / (far - 3.5)));
            let guess = tl + (parallelogram - tl) * share;
            for center in find_alignment(bitmap, guess, right, below) {
                fourth.push((point(near, near), center));
            }
        }
        for (module, pixel) in fourth {
            let from = [point(3.5, 3.5), point(far, 3.5), point(3.5, far), module];
            let Some(transform) = Transform::from_points(from, [tl, tr, bl, pixel]) else { continue };
            let grid = Grid::sample(version, |row, col| bitmap.dark_at(transform.apply(point(col as f64 + 0.5, row as f64 + 0.5))));
            let quality = grid.quality();
            if quality > 0.8 {
                out.push(Candidate { finders, grid, quality });
            }
        }
    }
}

/// The distance between two finder patterns, in modules.
fn modules_between(bitmap: &Bitmap, a: Point, b: Point) -> Option<f64> {
    let line = b - a;
    let direction = line * (1.0 / line.length());
    let mut width = 0.0; // of both patterns, 7 modules each
    for center in [a, b] {
        for d in [direction, direction * -1.0] {
            width += run_lengths(bitmap, center, d)?.iter().sum::<f64>();
        }
    }
    Some(line.length() / (width / 14.0))
}

/// Finds things that look like an alignment pattern around `guess`, best first.
/// `right` and `down` are one module long.
fn find_alignment(bitmap: &Bitmap, guess: Point, right: Point, down: Point) -> Vec<Point> {
    let score = |center: Point| {
        let mut score = 0;
        for r in -2i32..=2 {
            for c in -2i32..=2 {
                let dark = r.abs().max(c.abs()) != 1;
                score += (bitmap.dark_at(center + right * c as f64 + down * r as f64) == dark) as i32;
            }
        }
        score
    };
    const REACH: i32 = 15; // steps of 0.3 modules
    let mut spots = Vec::new();
    for i in -REACH..=REACH {
        for j in -REACH..=REACH {
            let center = guess + right * (0.3 * i as f64) + down * (0.3 * j as f64);
            let s = score(center);
            if s >= 20 {
                spots.push((s, i * i + j * j, center));
            }
        }
    }
    spots.sort_by_key(|&(s, distance, _)| (-s, distance));
    let mut found: Vec<Point> = Vec::new();
    for (_, _, spot) in spots {
        if found.iter().any(|f| (*f - spot).length() < 1.5 * right.length()) {
            continue;
        }
        // Refine: average all the positions nearby that match best.
        let (mut best, mut sum, mut n) = (0, point(0.0, 0.0), 0.0);
        for i in -8..=8 {
            for j in -8..=8 {
                let p = spot + right * (0.1 * i as f64) + down * (0.1 * j as f64);
                let s = score(p);
                if s > best {
                    (best, sum, n) = (s, point(0.0, 0.0), 0.0);
                }
                if s == best {
                    sum = sum + p;
                    n += 1.0;
                }
            }
        }
        found.push(sum * (1.0 / n));
        if found.len() == 4 {
            break;
        }
    }
    found
}
