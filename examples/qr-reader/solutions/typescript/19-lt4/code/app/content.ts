// Decodes the segments in the data codewords.

const ALPHANUMERIC = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:";

class BitReader {
  private pos = 0;
  constructor(private readonly data: number[]) {}

  get left(): number {
    return this.data.length * 8 - this.pos;
  }

  take(count: number): number {
    if (this.left < count) throw new Error("a segment is longer than the data");
    let value = 0;
    for (let i = 0; i < count; i++, this.pos++) {
      value = (value << 1) | ((this.data[this.pos >> 3] >> (7 - (this.pos & 7))) & 1);
    }
    return value;
  }
}

/** Returns the text as bytes: a character can be split between two segments. */
export function decodeContent(data: number[], version: number): Uint8Array {
  const bits = new BitReader(data);
  const text: number[] = [];
  const large = version >= 10;
  const character = (value: number) => {
    if (value >= ALPHANUMERIC.length) throw new Error("invalid character");
    text.push(ALPHANUMERIC.charCodeAt(value));
  };
  // With fewer than 4 bits left, there's no room for another mode (or a whole terminator).
  while (bits.left >= 4) {
    const mode = bits.take(4);
    if (mode === 0b0000) break;
    if (mode === 0b0001) {
      for (let count = bits.take(large ? 12 : 10); count > 0; count -= 3) {
        const digits = Math.min(count, 3);
        const group = String(bits.take(3 * digits + 1)).padStart(digits, "0");
        if (group.length > digits) throw new Error("invalid digits");
        for (const digit of group) text.push(digit.charCodeAt(0));
      }
    } else if (mode === 0b0010) {
      let count = bits.take(large ? 11 : 9);
      for (; count >= 2; count -= 2) {
        const pair = bits.take(11);
        character(Math.floor(pair / 45));
        character(pair % 45);
      }
      if (count === 1) character(bits.take(6));
    } else if (mode === 0b0100) {
      const count = bits.take(large ? 16 : 8);
      for (let i = 0; i < count; i++) text.push(bits.take(8));
    } else {
      throw new Error(`unsupported mode ${mode}`);
    }
  }
  return Uint8Array.from(text);
}
