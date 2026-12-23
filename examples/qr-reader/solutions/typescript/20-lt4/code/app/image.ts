// Grayscale images (binary PGM) and thresholding.

import { readFileSync } from "node:fs";
import type { Point } from "./geometry.ts";

const isSpace = (byte: number) => byte === 0x20 || (byte >= 0x09 && byte <= 0x0d);
const isDigit = (byte: number) => byte >= 0x30 && byte <= 0x39;

/** A black and white image. */
export class Bitmap {
  constructor(readonly width: number, readonly height: number, private readonly pixels: Uint8Array) {}

  dark(x: number, y: number): boolean {
    return this.pixels[y * this.width + x] === 1;
  }

  /** Whether the pixel at a point is dark. Everything outside the image is light. */
  darkAt({ x, y }: Point): boolean {
    return x >= 0 && y >= 0 && x < this.width && y < this.height && this.dark(Math.floor(x), Math.floor(y));
  }
}

export class Image {
  constructor(readonly width: number, readonly height: number, private readonly pixels: Uint8Array) {}

  static read(path: string): Image {
    const data: Uint8Array = readFileSync(path);
    if (data[0] !== 0x50 || data[1] !== 0x35) throw new Error("not a binary PGM image");
    const numbers: number[] = [];
    let pos = 2;
    while (numbers.length < 3) {
      while (isSpace(data[pos])) pos++;
      if (data[pos] === 0x23) {
        while (pos < data.length && data[pos] !== 0x0a) pos++;
        continue;
      }
      if (!isDigit(data[pos])) throw new Error("the header is damaged");
      let value = 0;
      while (isDigit(data[pos])) value = value * 10 + data[pos++] - 0x30;
      numbers.push(value);
    }
    const [width, height, max] = numbers;
    const pixels = data.subarray(pos + 1, pos + 1 + width * height);
    if (max !== 255 || pixels.length === 0 || pixels.length < width * height) throw new Error("not a valid PGM image");
    return new Image(width, height, pixels);
  }

  range(): [number, number] {
    let [lo, hi] = [255, 0];
    for (const p of this.pixels) {
      if (p < lo) lo = p;
      if (p > hi) hi = p;
    }
    return [lo, hi];
  }

  /** One threshold for the whole image: halfway between the darkest and brightest pixels. */
  threshold(): Bitmap {
    const [lo, hi] = this.range();
    const limit = (lo + hi) / 2;
    return new Bitmap(this.width, this.height, this.pixels.map((p) => (p < limit ? 1 : 0)));
  }

  /**
   * A threshold for every part of the image: halfway between the darkest and
   * brightest pixels nearby. Areas with little contrast count as light.
   */
  localThreshold(): Bitmap {
    const { width, height, pixels } = this;
    const reach = 2; // in tiles
    const tile = Math.max(4, Math.floor(Math.min(width, height) / 32));
    const [columns, rows] = [Math.ceil(width / tile), Math.ceil(height / tile)];
    const darkest = new Uint8Array(columns * rows).fill(255);
    const brightest = new Uint8Array(columns * rows);
    const tileOf = (i: number) => Math.floor(Math.floor(i / width) / tile) * columns + Math.floor((i % width) / tile);
    pixels.forEach((p, i) => {
      const t = tileOf(i);
      if (p < darkest[t]) darkest[t] = p;
      if (p > brightest[t]) brightest[t] = p;
    });
    const limits = new Float64Array(columns * rows);
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < columns; c++) {
        let [lo, hi] = [255, 0];
        for (let nr = Math.max(0, r - reach); nr <= Math.min(rows - 1, r + reach); nr++) {
          for (let nc = Math.max(0, c - reach); nc <= Math.min(columns - 1, c + reach); nc++) {
            lo = Math.min(lo, darkest[nr * columns + nc]);
            hi = Math.max(hi, brightest[nr * columns + nc]);
          }
        }
        limits[r * columns + c] = (hi - lo) / Math.max(1, hi) < 0.5 ? 0 : (lo + hi) / 2;
      }
    }
    return new Bitmap(width, height, pixels.map((p, i) => (p < limits[tileOf(i)] ? 1 : 0)));
  }

  /** Averages 3x3 pixels, to reduce noise. */
  smooth(): Image {
    const { width, height, pixels } = this;
    const out = new Uint8Array(pixels.length);
    for (let y = 0; y < height; y++) {
      for (let x = 0; x < width; x++) {
        let [sum, count] = [0, 0];
        for (let ny = Math.max(0, y - 1); ny <= Math.min(height - 1, y + 1); ny++) {
          for (let nx = Math.max(0, x - 1); nx <= Math.min(width - 1, x + 1); nx++) {
            sum += pixels[ny * width + nx];
            count++;
          }
        }
        out[y * width + x] = Math.floor(sum / count);
      }
    }
    return new Image(width, height, out);
  }
}
