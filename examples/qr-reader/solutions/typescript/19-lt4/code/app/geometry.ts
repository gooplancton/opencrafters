// Points and perspective transforms.

export interface Point {
  x: number;
  y: number;
}

export const point = (x: number, y: number): Point => ({ x, y });
export const add = (a: Point, b: Point): Point => point(a.x + b.x, a.y + b.y);
export const sub = (a: Point, b: Point): Point => point(a.x - b.x, a.y - b.y);
export const scale = (p: Point, k: number): Point => point(p.x * k, p.y * k);
export const length = (p: Point): number => Math.hypot(p.x, p.y);
export const dot = (a: Point, b: Point): number => a.x * b.x + a.y * b.y;
export const cross = (a: Point, b: Point): number => a.x * b.y - a.y * b.x;

export type Transform = (p: Point) => Point;

/** The perspective transform that maps four points to four others. */
export function transformFromPoints(from: Point[], to: Point[]): Transform | null {
  // Each pair of points gives two linear equations in the eight unknowns.
  const m: number[][] = [];
  from.forEach((p, i) => {
    const q = to[i];
    m.push([p.x, p.y, 1, 0, 0, 0, -q.x * p.x, -q.x * p.y, q.x]);
    m.push([0, 0, 0, p.x, p.y, 1, -q.y * p.x, -q.y * p.y, q.y]);
  });
  // Gauss-Jordan elimination
  for (let col = 0; col < 8; col++) {
    let pivot = col;
    for (let r = col; r < 8; r++) {
      if (Math.abs(m[r][col]) > Math.abs(m[pivot][col])) pivot = r;
    }
    [m[col], m[pivot]] = [m[pivot], m[col]];
    const divisor = m[col][col];
    if (Math.abs(divisor) < 1e-9) return null;
    m[col] = m[col].map((v) => v / divisor);
    for (let r = 0; r < 8; r++) {
      const factor = m[r][col];
      if (r !== col) m[r] = m[r].map((v, k) => v - factor * m[col][k]);
    }
  }
  const [a, b, c, d, e, f, g, h] = m.map((row) => row[8]);
  return ({ x, y }) => {
    const w = g * x + h * y + 1;
    return point((a * x + b * y + c) / w, (d * x + e * y + f) / w);
  };
}
