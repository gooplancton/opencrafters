// A small HTTP/1.1 server. You don't need to change this file.
//
// It doesn't know what it's talking to: anything that implements `Stream` will
// do. That can be a TCP connection or, later, a TLS connection.

import type { Stream } from "./stream.ts";

/** Answers requests until the client leaves or asks to close the connection. */
export async function serveHttp(stream: Stream): Promise<void> {
  let buffer: Buffer = Buffer.alloc(0); // bytes we have received but not handled yet
  while (true) {
    // The head of a request ends with an empty line.
    let headEnd: number;
    while ((headEnd = buffer.indexOf("\r\n\r\n")) === -1) {
      const data = await stream.read();
      if (data.length === 0) return;
      buffer = Buffer.concat([buffer, data]);
    }
    const [requestLine, ...lines] = buffer.toString("latin1", 0, headEnd).split("\r\n");
    const headers = new Map<string, string>();
    for (const line of lines) {
      const colon = line.indexOf(":");
      headers.set(line.slice(0, colon).toLowerCase(), line.slice(colon + 1).trim());
    }

    const bodyStart = headEnd + 4;
    const bodyEnd = bodyStart + Number(headers.get("content-length") ?? 0);
    if (buffer.length < bodyEnd) {
      const chunks = [buffer];
      for (let length = buffer.length; length < bodyEnd; ) {
        const data = await stream.read();
        if (data.length === 0) return;
        chunks.push(data);
        length += data.length;
      }
      buffer = Buffer.concat(chunks);
    }
    const [method, path] = requestLine.split(" ");
    const [status, body] = respond(method, path, buffer.subarray(bodyStart, bodyEnd));
    buffer = buffer.subarray(bodyEnd);

    const close = headers.get("connection")?.toLowerCase() === "close";
    const head = [
      `HTTP/1.1 ${status}`,
      "Content-Type: text/plain",
      `Content-Length: ${body.length}`,
      `Connection: ${close ? "close" : "keep-alive"}`,
    ];
    await stream.write(Buffer.concat([Buffer.from(head.join("\r\n") + "\r\n\r\n"), body]));
    if (close) return;
  }
}

function respond(method: string, path: string, body: Buffer): [status: string, body: Buffer] {
  if (method === "POST" && path === "/echo") return ["200 OK", body];
  if (method === "GET" && path === "/") return ["200 OK", Buffer.from("Hello, world!\n")];
  if (method === "GET" && path.startsWith("/echo/")) return ["200 OK", Buffer.from(path.slice("/echo/".length))];
  if (method === "GET" && /^\/bytes\/\d{1,7}$/.test(path)) {
    const bytes = Buffer.alloc(Number(path.slice("/bytes/".length)));
    for (let i = 0; i < bytes.length; i++) bytes[i] = i * 31 + (i >> 8);
    return ["200 OK", bytes];
  }
  return ["404 Not Found", Buffer.from("Not found\n")];
}
