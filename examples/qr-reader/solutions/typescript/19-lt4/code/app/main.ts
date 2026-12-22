// Reference solution for every stage of "Build your own QR code reader".

import { decodeContent } from "./content.ts";
import { Bitmap, Image } from "./image.ts";
import { findSymbols, type Candidate } from "./locate.ts";
import { correct, findErrors, syndromes } from "./reed-solomon.ts";
import type { Grid } from "./symbol.ts";

const hex = (bytes: number[]) => bytes.map((b) => b.toString(16).padStart(2, "0")).join(" ");

/**
 * Possible symbols, best first. A single threshold works for flat scans; photos may need a local one.
 * Always try both: the fixed patterns can look perfect when the corner without any is too dark.
 */
function findCandidates(image: Image): Candidate[] {
  const found = [...findSymbols(image.threshold()), ...findSymbols(image.smooth().localThreshold())];
  return found.sort((a, b) => b.quality - a.quality);
}

function bestCandidate(image: Image): Candidate {
  const [best] = findCandidates(image);
  if (!best) throw new Error("no QR code found");
  return best;
}

function decodeGrid(grid: Grid): Uint8Array {
  const data = grid.blocks(grid.format()).flatMap(({ codewords, ecLength }) => correct(codewords, ecLength).slice(0, -ecLength));
  return decodeContent(data, grid.version);
}

function decode(image: Image): Uint8Array {
  let problem: unknown = new Error("no QR code found");
  for (const { grid } of findCandidates(image)) {
    try {
      return decodeGrid(grid);
    } catch (error) {
      problem = error;
    }
  }
  throw problem;
}

function bounds(bitmap: Bitmap): string {
  let [left, top, right, bottom, count] = [Infinity, Infinity, 0, 0, 0];
  for (let y = 0; y < bitmap.height; y++) {
    for (let x = 0; x < bitmap.width; x++) {
      if (!bitmap.dark(x, y)) continue;
      left = Math.min(left, x);
      right = Math.max(right, x);
      top = Math.min(top, y);
      bottom = Math.max(bottom, y);
      count++;
    }
  }
  if (count === 0) throw new Error("the image is blank");
  return `dark pixels: ${count}\nsymbol: ${right - left + 1}x${bottom - top + 1} at ${left},${top}`;
}

/** The commands that look inside a symbol that was already found. */
function inspect(command: string, grid: Grid): string {
  switch (command) {
    case "modules":
      return grid.toString();
    case "format": {
      const { level, mask } = grid.format();
      return `version: ${grid.version}\nerror correction: ${level}\nmask: ${mask}`;
    }
    case "unmask":
      return grid.unmasked(grid.format().mask).toString();
    case "codewords":
      return hex(grid.codewords(grid.format().mask));
    case "syndromes":
      return grid.blocks(grid.format())
        .map(({ codewords, ecLength }, i) => `block ${i + 1}: ${hex(syndromes(codewords, ecLength))}`)
        .join("\n");
    case "errors":
      return grid.blocks(grid.format())
        .map(({ codewords, ecLength }, i) => {
          const positions = findErrors(codewords, ecLength).map((e) => e.position);
          return `block ${i + 1}: ${positions.join(" ") || "none"}`;
        })
        .join("\n");
    default:
      throw new Error(`Unknown command: ${command}`);
  }
}

function run(command: string, path: string): string | Uint8Array {
  const image = Image.read(path);
  switch (command) {
    case "info": {
      const [darkest, brightest] = image.range();
      return `size: ${image.width}x${image.height}\ndarkest: ${darkest}\nbrightest: ${brightest}`;
    }
    case "bounds":
      return bounds(image.threshold());
    case "finders": {
      const names = ["top left", "top right", "bottom left"];
      return bestCandidate(image).finders.map((p, i) => `${names[i]}: ${p.x.toFixed(1)},${p.y.toFixed(1)}`).join("\n");
    }
    case "decode":
      return decode(image);
    default:
      return inspect(command, bestCandidate(image).grid);
  }
}

const [command, path] = process.argv.slice(2);
if (!command || !path) {
  console.error("Usage: ./your_program.sh <command> <image.pgm>");
  process.exit(1);
}
try {
  process.stdout.write(run(command, path));
  process.stdout.write("\n");
} catch (error) {
  console.error(error instanceof Error ? error.message : error);
  process.exitCode = 1;
}
