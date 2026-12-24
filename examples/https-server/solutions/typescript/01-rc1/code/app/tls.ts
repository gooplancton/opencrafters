// Your TLS 1.3 implementation. Add more files as it grows.

import type { TcpStream } from "./stream.ts";

export interface Config {
  certPath: string;
  keyPath: string;
}

/** Handles one connection from a client. */
export async function serveTls(tcp: TcpStream, config: Config): Promise<void> {
  // Every record starts with 5 bytes: the type, a version, and the length of what follows.
  const header = await tcp.readExact(5);
  const body = await tcp.readExact(header.readUInt16BE(3));

  // An alert (21) with two bytes: it's fatal (2), and the reason is the protocol version (70).
  await tcp.write(Buffer.from([21, 0x03, 0x03, 0, 2, 2, 70]));
}
