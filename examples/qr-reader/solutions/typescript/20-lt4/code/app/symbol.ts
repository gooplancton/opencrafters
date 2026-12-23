// The module grid of a symbol: function patterns, format information,
// masks, codeword placement and blocks.

export const MAX_VERSION = 10;

/** Rows and columns of the alignment pattern centers, by version. */
const ALIGNMENT = [
  [], [6, 18], [6, 22], [6, 26], [6, 30], [6, 34], [6, 22, 38], [6, 24, 42], [6, 26, 46], [6, 28, 50],
];

/**
 * [error correction codewords per block, number of blocks, total data codewords], by version and level (L, M, Q, H).
 * The data codewords are divided as evenly as possible, with the shorter blocks first.
 */
const BLOCKS = [
  [[7, 1, 19], [10, 1, 16], [13, 1, 13], [17, 1, 9]],
  [[10, 1, 34], [16, 1, 28], [22, 1, 22], [28, 1, 16]],
  [[15, 1, 55], [26, 1, 44], [18, 2, 34], [22, 2, 26]],
  [[20, 1, 80], [18, 2, 64], [26, 2, 48], [16, 4, 36]],
  [[26, 1, 108], [24, 2, 86], [18, 4, 62], [22, 4, 46]],
  [[18, 2, 136], [16, 4, 108], [24, 4, 76], [28, 4, 60]],
  [[20, 2, 156], [18, 4, 124], [18, 6, 88], [26, 5, 66]],
  [[24, 2, 194], [22, 4, 154], [22, 6, 110], [26, 6, 86]],
  [[30, 2, 232], [22, 5, 182], [20, 8, 132], [24, 8, 100]],
  [[18, 4, 274], [26, 5, 216], [24, 8, 154], [28, 8, 122]],
];

export interface Format {
  level: string;
  mask: number;
}

export interface Block {
  /** Data codewords, then error correction codewords. */
  codewords: number[];
  ecLength: number;
}

type Position = [row: number, column: number];

export class Grid {
  readonly size: number;
  private readonly dark: boolean[] = [];

  /** Builds a grid by asking for the color of each module. */
  constructor(readonly version: number, dark: (row: number, column: number) => boolean) {
    this.size = 17 + 4 * version;
    for (let r = 0; r < this.size; r++) {
      for (let c = 0; c < this.size; c++) this.dark.push(dark(r, c));
    }
  }

  at(row: number, column: number): boolean {
    return this.dark[row * this.size + column];
  }

  toString(): string {
    const rows = Array.from({ length: this.size }, (_, r) => this.dark.slice(r * this.size, (r + 1) * this.size));
    return rows.map((row) => row.map((d) => (d ? "#" : ".")).join("")).join("\n");
  }

  /** The expected color of a module of a finder, timing or alignment pattern, or null for all others. */
  private pattern(row: number, column: number): boolean | null {
    const last = this.size - 1;
    const finder = (r: number, c: number) => {
      const ring = Math.max(Math.abs(r - 3), Math.abs(c - 3));
      return ring !== 2 && ring !== 4;
    };
    if (row < 8 && column < 8) return finder(row, column);
    if (row < 8 && column > last - 8) return finder(row, last - column);
    if (row > last - 8 && column < 8) return finder(last - row, column);
    const centers = ALIGNMENT[this.version - 1];
    const end = centers.length - 1;
    for (let i = 0; i <= end; i++) {
      for (let j = 0; j <= end; j++) {
        const onFinder = (i === 0 && j === 0) || (i === 0 && j === end) || (i === end && j === 0);
        const ring = Math.max(Math.abs(row - centers[i]), Math.abs(column - centers[j]));
        if (ring <= 2 && !onFinder) return ring !== 1;
      }
    }
    return row === 6 || column === 6 ? (row + column) % 2 === 0 : null;
  }

  /** Whether a module isn't part of the data. */
  private isFunction(row: number, column: number): boolean {
    const n = this.size;
    const format = (row === 8 && (column <= 8 || column >= n - 8)) || (column === 8 && (row <= 8 || row >= n - 8));
    const version = this.version >= 7 && ((row < 6 && column >= n - 11) || (column < 6 && row >= n - 11));
    return format || version || this.pattern(row, column) !== null;
  }

  /** The share of the fixed patterns' modules that have the right color. */
  quality(): number {
    let [right, total] = [0, 0];
    for (let r = 0; r < this.size; r++) {
      for (let c = 0; c < this.size; c++) {
        const expected = this.pattern(r, c);
        if (expected === null) continue;
        total++;
        if (this.at(r, c) === expected) right++;
      }
    }
    return right / total;
  }

  /** Reads both copies of the format information, and picks the closest valid value. */
  format(): Format {
    const n = this.size;
    const first: Position[] = [
      ...[0, 1, 2, 3, 4, 5, 7, 8].map((c): Position => [8, c]),
      ...[7, 5, 4, 3, 2, 1, 0].map((r): Position => [r, 8]),
    ];
    const second: Position[] = [
      ...[1, 2, 3, 4, 5, 6, 7].map((i): Position => [n - i, 8]),
      ...[8, 7, 6, 5, 4, 3, 2, 1].map((i): Position => [8, n - i]),
    ];
    const copies = [first, second].map((places) => places.reduce((word, [r, c]) => (word << 1) | Number(this.at(r, c)), 0));

    let [best, distance] = [0, Infinity];
    for (let data = 0; data < 32; data++) {
      const d = Math.min(...copies.map((copy) => countOnes(copy ^ formatWord(data))));
      if (d < distance) [best, distance] = [data, d];
    }
    if (distance > 3) throw new Error("the format information is damaged");
    return { level: "MLHQ"[best >> 3], mask: best & 7 };
  }

  unmasked(mask: number): Grid {
    return new Grid(this.version, (r, c) => this.at(r, c) !== (!this.isFunction(r, c) && isMasked(mask, r, c)));
  }

  /** Reads the codewords in the zigzag order they're placed in. */
  codewords(mask: number): number[] {
    const grid = this.unmasked(mask);
    const codewords: number[] = [];
    let [value, bits, upwards] = [0, 0, true];
    for (let right = this.size - 1; right > 0; right -= 2) {
      if (right === 6) right = 5; // skip the vertical timing pattern
      for (let i = 0; i < this.size; i++) {
        const row = upwards ? this.size - 1 - i : i;
        for (const column of [right, right - 1]) {
          if (this.isFunction(row, column)) continue;
          value = (value << 1) | Number(grid.at(row, column));
          if (++bits === 8) {
            codewords.push(value);
            [value, bits] = [0, 0];
          }
        }
      }
      upwards = !upwards;
    }
    return codewords;
  }

  /** Takes the interleaved blocks apart. */
  blocks({ level, mask }: Format): Block[] {
    const [ecLength, count, total] = BLOCKS[this.version - 1]["LMQH".indexOf(level)];
    const short = Math.floor(total / count);
    const long = Math.ceil(total / count);
    const firstLong = count - (total % count);
    const blocks = Array.from({ length: count }, (): Block => ({ codewords: [], ecLength }));
    const codewords = this.codewords(mask).values();
    for (let i = 0; i < long + ecLength; i++) {
      blocks.forEach((block, b) => {
        // Shorter blocks sit out the last round of data codewords.
        if (i === short && i < long && b < firstLong) return;
        block.codewords.push(codewords.next().value!);
      });
    }
    return blocks;
  }
}

function countOnes(value: number): number {
  let count = 0;
  for (; value; value &= value - 1) count++;
  return count;
}

/** The 15 bits that encode 5 bits of format data: BCH(15, 5), XORed with a fixed pattern. */
function formatWord(data: number): number {
  let remainder = data << 10;
  for (let shift = 4; shift >= 0; shift--) {
    if ((remainder >> (shift + 10)) & 1) remainder ^= 0b10100110111 << shift;
  }
  return ((data << 10) | remainder) ^ 0b101010000010010;
}

function isMasked(mask: number, r: number, c: number): boolean {
  switch (mask) {
    case 0: return (r + c) % 2 === 0;
    case 1: return r % 2 === 0;
    case 2: return c % 3 === 0;
    case 3: return (r + c) % 3 === 0;
    case 4: return (Math.floor(r / 2) + Math.floor(c / 3)) % 2 === 0;
    case 5: return ((r * c) % 2) + ((r * c) % 3) === 0;
    case 6: return (((r * c) % 2) + ((r * c) % 3)) % 2 === 0;
    default: return (((r + c) % 2) + ((r * c) % 3)) % 2 === 0;
  }
}
