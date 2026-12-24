// Streams of bytes. You don't need to change this file.

import type { Socket } from "node:net";

/** What the HTTP server needs from a connection. TcpStream has it and, later, so will your TLS connection. */
export interface Stream {
  /** Returns the next bytes, as many as are available. Returns an empty buffer at the end of the stream. */
  read(): Promise<Buffer>;
  write(data: Buffer): Promise<void>;
}

/** Thrown when the client disconnects in the middle of something. */
export class ConnectionClosed extends Error {}

/** A TCP connection that you can read from with `await`. */
export class TcpStream implements Stream {
  private socket: Socket;
  private chunks: AsyncIterator<Buffer>;
  private buffer: Buffer = Buffer.alloc(0);

  constructor(socket: Socket) {
    this.socket = socket;
    this.chunks = socket[Symbol.asyncIterator]();
    socket.on("error", () => {}); // reads and writes report errors themselves
  }

  async read(): Promise<Buffer> {
    if (this.buffer.length > 0) {
      const data = this.buffer;
      this.buffer = Buffer.alloc(0);
      return data;
    }
    try {
      const { value, done } = await this.chunks.next();
      return done ? Buffer.alloc(0) : value;
    } catch {
      throw new ConnectionClosed();
    }
  }

  /** Returns exactly `length` bytes, and waits for them if they're not all here yet. */
  async readExact(length: number): Promise<Buffer> {
    const parts: Buffer[] = [];
    let missing = length;
    while (missing > 0) {
      const data = await this.read();
      if (data.length === 0) throw new ConnectionClosed();
      parts.push(data.subarray(0, missing));
      this.buffer = data.subarray(missing);
      missing -= Math.min(missing, data.length);
    }
    return Buffer.concat(parts);
  }

  write(data: Buffer): Promise<void> {
    return new Promise((resolve, reject) => {
      this.socket.write(data, (error) => (error ? reject(new ConnectionClosed()) : resolve()));
    });
  }

  /** Closes the connection after everything was sent. */
  close(): void {
    this.socket.end(() => this.socket.destroy());
  }
}
