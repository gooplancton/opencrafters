// The key schedule: turns one shared secret into all the keys of a connection.

import { createCipheriv, createDecipheriv, createHash, createHmac } from "node:crypto";
import { ALERT, TlsError } from "./errors.ts";

export const sha256 = (data: Uint8Array): Buffer => createHash("sha256").update(data).digest();
export const hmac = (key: Uint8Array, data: Uint8Array): Buffer => createHmac("sha256", key).update(data).digest();

/** HKDF-Extract is a single HMAC, with the salt as the key. */
const extract = hmac;

/** HKDF-Expand-Label from RFC 8446, section 7.1. */
export function expandLabel(secret: Uint8Array, label: string, context: Uint8Array, length: number): Buffer {
  const name = Buffer.from("tls13 " + label);
  const info = Buffer.concat([Buffer.from([length >> 8, length, name.length]), name, Buffer.from([context.length]), context]);
  let block: Buffer = Buffer.alloc(0);
  let output: Buffer = Buffer.alloc(0);
  for (let i = 1; output.length < length; i++) {
    block = hmac(secret, Buffer.concat([block, info, Buffer.from([i])]));
    output = Buffer.concat([output, block]);
  }
  return output.subarray(0, length);
}

const ZEROS = Buffer.alloc(32);
const nextSalt = (secret: Buffer) => expandLabel(secret, "derived", sha256(Buffer.alloc(0)), 32);

export function handshakeSecret(sharedSecret: Buffer): Buffer {
  const early = extract(ZEROS, ZEROS); // there's no pre-shared key
  return extract(nextSalt(early), sharedSecret);
}

export function masterSecret(handshake: Buffer): Buffer {
  return extract(nextSalt(handshake), ZEROS);
}

export function finishedData(trafficSecret: Buffer, transcriptHash: Buffer): Buffer {
  return hmac(expandLabel(trafficSecret, "finished", Buffer.alloc(0), 32), transcriptHash);
}

/** Encrypts or decrypts the records of one direction. */
export class RecordCipher {
  private key: Buffer;
  private iv: Buffer;
  private sequenceNumber = 0n;

  constructor(trafficSecret: Buffer) {
    this.key = expandLabel(trafficSecret, "key", Buffer.alloc(0), 16);
    this.iv = expandLabel(trafficSecret, "iv", Buffer.alloc(0), 12);
  }

  private nextNonce(): Buffer {
    const nonce = Buffer.from(this.iv);
    nonce.writeBigUInt64BE(nonce.readBigUInt64BE(4) ^ this.sequenceNumber++, 4);
    return nonce;
  }

  encrypt(plaintext: Buffer, header: Buffer): Buffer {
    const cipher = createCipheriv("aes-128-gcm", this.key, this.nextNonce());
    cipher.setAAD(header);
    return Buffer.concat([cipher.update(plaintext), cipher.final(), cipher.getAuthTag()]);
  }

  decrypt(body: Buffer, header: Buffer): Buffer {
    if (body.length < 16) throw new TlsError(ALERT.badRecordMac);
    const decipher = createDecipheriv("aes-128-gcm", this.key, this.nextNonce(), { authTagLength: 16 });
    decipher.setAAD(header);
    decipher.setAuthTag(body.subarray(-16));
    try {
      return Buffer.concat([decipher.update(body.subarray(0, -16)), decipher.final()]);
    } catch {
      throw new TlsError(ALERT.badRecordMac);
    }
  }
}
