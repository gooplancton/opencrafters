import fs from "node:fs";

const line = fs.readFileSync(0, "utf8").split("\n")[0].trim();

// You can use print statements as follows for debugging, they'll be visible when running tests.
console.error("Logs from your program will appear here!");

// Uncomment the code below to pass the first stage
// const number = Number(line);
// if (line === "" || !Number.isFinite(number)) {
//   process.exit(1);
// }
// console.log(number);
