import { readFileSync } from "node:fs";

const [command, path] = process.argv.slice(2);
if (!command || !path) {
  console.error("Usage: ./your_program.sh <command> <image.pgm>");
  process.exit(1);
}

// You can use print statements as follows for debugging, they'll be visible when running tests.
console.error("Logs from your program will appear here!");

switch (command) {
  case "info": {
    // Uncomment the code below to pass the first stage
    // const data: Uint8Array = readFileSync(path);
    // if (data[0] !== 0x50 || data[1] !== 0x35) {
    //   console.error("not a binary PGM image"); // it doesn't start with "P5"
    //   process.exit(1);
    // }
    //
    // // The header has three numbers: width, height and the brightest possible value.
    // const isSpace = (byte: number) => byte === 0x20 || (byte >= 0x09 && byte <= 0x0d);
    // const isDigit = (byte: number) => byte >= 0x30 && byte <= 0x39;
    // const numbers: number[] = [];
    // let pos = 2;
    // while (numbers.length < 3) {
    //   while (isSpace(data[pos])) pos++;
    //   if (data[pos] === 0x23) {
    //     // A comment, from "#" to the end of the line: skip it
    //     while (data[pos] !== 0x0a) pos++;
    //     continue;
    //   }
    //   let value = 0;
    //   while (isDigit(data[pos])) value = value * 10 + data[pos++] - 0x30;
    //   numbers.push(value);
    // }
    // const [width, height] = numbers;
    //
    // // Exactly one whitespace character separates the header from the pixels.
    // const pixels = data.subarray(pos + 1, pos + 1 + width * height);
    //
    // let darkest = 255;
    // let brightest = 0;
    // for (const pixel of pixels) {
    //   darkest = Math.min(darkest, pixel);
    //   brightest = Math.max(brightest, pixel);
    // }
    // console.log(`size: ${width}x${height}`);
    // console.log(`darkest: ${darkest}`);
    // console.log(`brightest: ${brightest}`);
    break;
  }
  default:
    console.error(`Unknown command: ${command}`);
    process.exit(1);
}
