import fs from "node:fs";

const line = fs.readFileSync(0, "utf8").split("\n")[0].trim();

const number = Number(line);
if (line === "" || !Number.isFinite(number)) {
  process.exit(1);
}
console.log(number);
