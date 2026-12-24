import { ALERT, TlsError } from "./errors.ts";

/** Reads fields from a message, and never reads past its end. */
class Reader {
  private data: Buffer;
  private position = 0;

  constructor(data: Buffer) {
    this.data = data;
  }

  get done(): boolean {
    return this.position === this.data.length;
  }

  bytes(length: number): Buffer {
    const end = this.position + length;
    if (end > this.data.length) throw new TlsError(ALERT.decodeError);
    const bytes = this.data.subarray(this.position, end);
    this.position = end;
    return bytes;
  }

  number(size: number): number {
    return this.bytes(size).readUIntBE(0, size);
  }

  /** A list with its length in front, which takes up `size` bytes. */
  list(size: number): Reader {
    return new Reader(this.bytes(this.number(size)));
  }

  rest(): Buffer {
    return this.bytes(this.data.length - this.position);
  }

  numbers(size: number): number[] {
    const numbers = [];
    while (!this.done) numbers.push(this.number(size));
    return numbers;
  }
}

export interface ClientHello {
  random: Buffer;
  sessionId: Buffer;
  publicKey: Buffer;
  /** The protocols the client wants to speak on top of TLS, if it says so. */
  protocols: string[] | undefined;
}

export const TLS_1_3 = 0x0304;
export const TLS_AES_128_GCM_SHA256 = 0x1301;
export const X25519 = 0x001d;
export const EXTENSION = { alpn: 16, supportedVersions: 43, keyShare: 51 } as const;

export function parseClientHello(message: Buffer): ClientHello {
  const reader = new Reader(message);
  if (reader.number(1) !== 1) throw new TlsError(ALERT.unexpectedMessage);
  const hello = reader.list(3);
  hello.number(2); // legacy version
  const random = hello.bytes(32);
  const sessionId = hello.list(1).rest();
  const cipherSuites = hello.list(2).numbers(2);
  hello.list(1); // compression methods

  const extensions = new Map<number, Buffer>();
  if (!hello.done) {
    const list = hello.list(2);
    while (!list.done) extensions.set(list.number(2), list.list(2).rest());
  }
  const extension = (type: number) => {
    const data = extensions.get(type);
    return data && new Reader(data);
  };

  const versions = extension(EXTENSION.supportedVersions)?.list(1).numbers(2) ?? [];
  if (!versions.includes(TLS_1_3)) throw new TlsError(ALERT.protocolVersion);
  if (!cipherSuites.includes(TLS_AES_128_GCM_SHA256)) throw new TlsError(ALERT.handshakeFailure);

  let publicKey: Buffer | undefined;
  const shares = extension(EXTENSION.keyShare)?.list(2);
  while (shares && !shares.done) {
    const group = shares.number(2);
    const key = shares.list(2).rest();
    if (group === X25519 && key.length === 32) publicKey = key;
  }
  if (!publicKey) throw new TlsError(ALERT.handshakeFailure);

  let protocols: string[] | undefined;
  const names = extension(EXTENSION.alpn)?.list(2);
  if (names) {
    protocols = [];
    while (!names.done) protocols.push(names.list(1).rest().toString("latin1"));
  }
  return { random, sessionId, publicKey, protocols };
}
