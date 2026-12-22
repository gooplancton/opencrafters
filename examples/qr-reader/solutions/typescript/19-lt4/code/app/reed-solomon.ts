// Reed-Solomon error correction over GF(256).
//
// Polynomials are stored with the lowest power first.

const EXP: number[] = [];
const LOG: number[] = [];
for (let i = 0, x = 1; i < 255; i++) {
  EXP[i] = x;
  LOG[x] = i;
  x <<= 1;
  if (x > 255) x ^= 0x11d;
}

/** 2 to the power of i */
const exp = (i: number) => EXP[i % 255];
const multiply = (a: number, b: number) => (a && b ? exp(LOG[a] + LOG[b]) : 0);
const divide = (a: number, b: number) => (a ? exp(LOG[a] + 255 - LOG[b]) : 0);
const evaluate = (poly: number[], x: number) => poly.reduceRight((sum, c) => multiply(sum, x) ^ c, 0);

/** The block, as a polynomial whose first codeword has the highest power, at 1, 2, 4, 8... */
export function syndromes(block: number[], ecLength: number): number[] {
  return Array.from({ length: ecLength }, (_, i) => block.reduce((sum, c) => multiply(sum, exp(i)) ^ c, 0));
}

export interface BlockError {
  position: number;
  /** XOR the codeword with this to fix it. */
  value: number;
}

/** Finds the errors in a block, in order. */
export function findErrors(block: number[], ecLength: number): BlockError[] {
  const s = syndromes(block, ecLength);
  if (s.every((v) => v === 0)) return [];
  const locator = berlekampMassey(s);
  const count = locator.length - 1;
  if (2 * count > ecLength) throw new Error("too many errors to correct");

  // Forney's algorithm needs the evaluator polynomial, S(x) * locator(x) mod x^count,
  // and the locator's derivative (in GF(256), only odd powers survive).
  const evaluator = Array.from({ length: count }, (_, i) => {
    let sum = 0;
    for (let j = 0; j <= i; j++) sum ^= multiply(s[i - j], locator[j]);
    return sum;
  });
  const derivative = locator.slice(1).map((c, i) => (i % 2 === 0 ? c : 0));

  const errors: BlockError[] = [];
  for (let position = 0; position < block.length; position++) {
    const power = block.length - 1 - position;
    const inverse = exp(255 - power);
    if (evaluate(locator, inverse) !== 0) continue;
    const slope = evaluate(derivative, inverse);
    if (slope === 0) throw new Error("too many errors to correct");
    errors.push({ position, value: multiply(exp(power), divide(evaluate(evaluator, inverse), slope)) });
  }
  // A locator without enough roots means that there were too many errors.
  if (errors.length !== count) throw new Error("too many errors to correct");
  return errors;
}

/** The shortest polynomial whose recurrence generates the syndromes: its roots locate the errors. */
function berlekampMassey(s: number[]): number[] {
  let current = [1];
  let previous = [1];
  let [errors, shift, previousDiscrepancy] = [0, 1, 1];
  for (let i = 0; i < s.length; i++) {
    let discrepancy = 0;
    for (let j = 0; j <= Math.min(errors, current.length - 1); j++) discrepancy ^= multiply(current[j], s[i - j]);
    if (discrepancy === 0) {
      shift++;
      continue;
    }
    const factor = divide(discrepancy, previousDiscrepancy);
    const next = [...current];
    previous.forEach((c, j) => (next[j + shift] = (next[j + shift] ?? 0) ^ multiply(factor, c)));
    for (let j = 0; j < next.length; j++) next[j] ??= 0;
    if (2 * errors <= i) {
      errors = i + 1 - errors;
      previous = current;
      previousDiscrepancy = discrepancy;
      shift = 1;
    } else {
      shift++;
    }
    current = next;
  }
  return Array.from({ length: errors + 1 }, (_, i) => current[i] ?? 0);
}

/** Returns the repaired block. */
export function correct(block: number[], ecLength: number): number[] {
  const repaired = [...block];
  for (const { position, value } of findErrors(block, ecLength)) repaired[position] ^= value;
  if (syndromes(repaired, ecLength).some((v) => v !== 0)) throw new Error("too many errors to correct");
  return repaired;
}
