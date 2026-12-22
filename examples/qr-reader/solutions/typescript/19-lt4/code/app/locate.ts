// Finds symbols in a black and white image: finder patterns, then the alignment
// pattern, then a perspective transform to sample the module grid.

import { add, cross, dot, length, point, scale, sub, transformFromPoints, type Point } from "./geometry.ts";
import type { Bitmap } from "./image.ts";
import { Grid, MAX_VERSION } from "./symbol.ts";

export interface Candidate {
  /** Centers of the finder patterns: top left, top right, bottom left. */
  finders: [Point, Point, Point];
  grid: Grid;
  /** The share of function pattern modules that look right (1 is perfect). */
  quality: number;
}

interface Finder {
  center: Point;
  module: number;
  /** How many rows this pattern was seen in. */
  rows: number;
}

/** Every plausible symbol. */
export function findSymbols(bitmap: Bitmap): Candidate[] {
  const finders = findFinders(bitmap).sort((a, b) => b.rows - a.rows).slice(0, 10);
  const candidates: Candidate[] = [];
  for (const corner of finders) {
    const others = finders.filter((f) => f !== corner);
    others.forEach((a, i) => {
      for (const b of others.slice(i + 1)) {
        const ordered = orderFinders(corner, a, b);
        if (ordered) candidates.push(...sampleSymbol(bitmap, ordered));
      }
    });
  }
  return candidates;
}

// ---------------------------------------------------------------- finder patterns

/** Looks for dark-light-dark-light-dark runs in 1:1:3:1:1 proportions. */
function findFinders(bitmap: Bitmap): Finder[] {
  const found: Finder[] = [];
  for (let y = 0; y < bitmap.height; y++) {
    const starts = [0]; // where each run starts; the first run is light, and may be empty
    let color = false;
    for (let x = 0; x < bitmap.width; x++) {
      if (bitmap.dark(x, y) !== color) {
        starts.push(x);
        color = !color;
      }
    }
    starts.push(bitmap.width);
    for (let i = 1; i + 5 < starts.length; i += 2) {
      const runs = [0, 1, 2, 3, 4].map((k) => starts[i + k + 1] - starts[i + k]);
      if (moduleSize(runs) === null) continue;
      const x = (starts[i + 2] + starts[i + 3]) / 2;
      // Check the vertical line through the center, then the horizontal one again.
      const vertical = crossCheck(bitmap, point(x, y + 0.5), point(0, 1));
      const match = vertical && crossCheck(bitmap, vertical.center, point(1, 0));
      if (!match) continue;
      const known = found.find((f) => length(sub(f.center, match.center)) < f.module);
      if (known) {
        const n = known.rows++;
        known.center = scale(add(scale(known.center, n), match.center), 1 / (n + 1));
        known.module = (known.module * n + match.module) / (n + 1);
      } else {
        found.push({ ...match, rows: 1 });
      }
    }
  }
  return found;
}

function moduleSize(runs: number[]): number | null {
  const module = runs.reduce((a, b) => a + b) / 7;
  const matches = [1, 1, 3, 1, 1].every((m, i) => Math.abs(runs[i] - m * module) < 0.6 * Math.max(1, module) * Math.sqrt(m));
  return matches ? module : null;
}

/** Checks the proportions along a line through `p`, and returns the middle of the center run. */
function crossCheck(bitmap: Bitmap, p: Point, direction: Point): { center: Point; module: number } | null {
  const ahead = runLengths(bitmap, p, direction);
  const behind = runLengths(bitmap, p, scale(direction, -1));
  if (!ahead || !behind) return null;
  const module = moduleSize([behind[2], behind[1], behind[0] + ahead[0], ahead[1], ahead[2]]);
  if (module === null) return null;
  return { center: add(p, scale(direction, (ahead[0] - behind[0]) / 2)), module };
}

/** The lengths of the dark, light and dark runs from the center of a finder pattern outwards. */
function runLengths(bitmap: Bitmap, center: Point, direction: Point): number[] | null {
  const step = 0.25;
  const limit = bitmap.width + bitmap.height;
  const runs: number[] = [];
  let at = 0;
  for (const dark of [true, false, true]) {
    const start = at;
    while (bitmap.darkAt(add(center, scale(direction, at))) === dark) {
      at += step;
      if (at > limit) return null;
    }
    runs.push(at - start);
  }
  return runs;
}

/** Checks that three finder patterns could belong together, and tells which one is which. */
function orderFinders(corner: Finder, a: Finder, b: Finder): [Point, Point, Point] | null {
  const [u, v] = [sub(a.center, corner.center), sub(b.center, corner.center)];
  const cosine = dot(u, v) / (length(u) * length(v));
  const ratio = length(u) / length(v);
  const modules = [corner.module, a.module, b.module];
  if (Math.abs(cosine) > 0.4 || ratio < 0.65 || ratio > 1.55 || Math.max(...modules) > 1.8 * Math.min(...modules)) return null;
  // With y pointing down, top right -> bottom left is a clockwise turn around the top left one.
  return cross(u, v) > 0 ? [corner.center, a.center, b.center] : [corner.center, b.center, a.center];
}

// ---------------------------------------------------------------- sampling

function sampleSymbol(bitmap: Bitmap, finders: [Point, Point, Point]): Candidate[] {
  const [topLeft, topRight, bottomLeft] = finders;
  const across = modulesBetween(bitmap, topLeft, topRight);
  const down = modulesBetween(bitmap, topLeft, bottomLeft);
  if (across === null || down === null) return [];
  // The centers are size - 7 = 10 + 4 * version modules apart. This is an
  // estimate, so try the neighbors too: the timing patterns will tell.
  const estimate = Math.round(((across + down) / 2 - 10) / 4);
  const candidates: Candidate[] = [];
  for (let version = Math.max(1, estimate - 1); version <= Math.min(MAX_VERSION, estimate + 1); version++) {
    const far = 13.5 + 4 * version; // the finder centers are at 3.5 and here
    const fourth = sub(add(topRight, bottomLeft), topLeft);
    const corners = [{ module: point(far, far), pixel: fourth }];
    if (version > 1) {
      const near = far - 3;
      const perModule = 1 / (far - 3.5);
      const guess = add(topLeft, scale(sub(fourth, topLeft), (near - 3.5) * perModule));
      const right = scale(sub(topRight, topLeft), perModule);
      const below = scale(sub(bottomLeft, topLeft), perModule);
      for (const pixel of findAlignment(bitmap, guess, right, below)) corners.push({ module: point(near, near), pixel });
    }
    for (const { module, pixel } of corners) {
      const from = [point(3.5, 3.5), point(far, 3.5), point(3.5, far), module];
      const transform = transformFromPoints(from, [...finders, pixel]);
      if (!transform) continue;
      const grid = new Grid(version, (r, c) => bitmap.darkAt(transform(point(c + 0.5, r + 0.5))));
      const quality = grid.quality();
      if (quality > 0.8) candidates.push({ finders, grid, quality });
    }
  }
  return candidates;
}

/** The distance between two finder patterns, in modules. */
function modulesBetween(bitmap: Bitmap, a: Point, b: Point): number | null {
  const line = sub(b, a);
  const direction = scale(line, 1 / length(line));
  let width = 0; // of both patterns, 7 modules each
  for (const center of [a, b]) {
    for (const sign of [1, -1]) {
      const runs = runLengths(bitmap, center, scale(direction, sign));
      if (!runs) return null;
      width += runs[0] + runs[1] + runs[2];
    }
  }
  return length(line) / (width / 14);
}

/**
 * Finds things that look like an alignment pattern around `guess`, best first.
 * `right` and `down` are one module long.
 */
function findAlignment(bitmap: Bitmap, guess: Point, right: Point, down: Point): Point[] {
  const offset = (from: Point, r: number, c: number) => point(from.x + right.x * c + down.x * r, from.y + right.y * c + down.y * r);
  const score = (center: Point) => {
    let matches = 0;
    for (let r = -2; r <= 2; r++) {
      for (let c = -2; c <= 2; c++) {
        const dark = Math.max(Math.abs(r), Math.abs(c)) !== 1;
        if (bitmap.darkAt(offset(center, r, c)) === dark) matches++;
      }
    }
    return matches;
  };

  const reach = 15; // steps of 0.3 modules
  const spots: { matches: number; distance: number; center: Point }[] = [];
  for (let i = -reach; i <= reach; i++) {
    for (let j = -reach; j <= reach; j++) {
      const center = offset(guess, 0.3 * j, 0.3 * i);
      const matches = score(center);
      if (matches >= 20) spots.push({ matches, distance: i * i + j * j, center });
    }
  }
  spots.sort((a, b) => b.matches - a.matches || a.distance - b.distance);

  const found: Point[] = [];
  for (const { center: spot } of spots) {
    if (found.some((f) => length(sub(f, spot)) < 1.5 * length(right))) continue;
    // Refine: average all the positions nearby that match best.
    let [best, sum, n] = [0, point(0, 0), 0];
    for (let i = -8; i <= 8; i++) {
      for (let j = -8; j <= 8; j++) {
        const p = offset(spot, 0.1 * j, 0.1 * i);
        const matches = score(p);
        if (matches > best) [best, sum, n] = [matches, point(0, 0), 0];
        if (matches === best) {
          sum = add(sum, p);
          n++;
        }
      }
    }
    found.push(scale(sum, 1 / n));
    if (found.length === 4) break;
  }
  return found;
}
