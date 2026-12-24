// A TLS 1.3 server with one cipher suite (TLS_AES_128_GCM_SHA256), one key
// exchange (X25519) and one signature algorithm (ECDSA with P-256).

import { createPrivateKey, createPublicKey, diffieHellman, generateKeyPairSync, randomBytes, sign, timingSafeEqual } from "node:crypto";
import { appendFileSync, readFileSync } from "node:fs";
import { EXTENSION, parseClientHello, TLS_1_3, TLS_AES_128_GCM_SHA256, X25519 } from "./client-hello.ts";
import { ALERT, TlsError } from "./errors.ts";
import { serveHttp } from "./http.ts";
import { expandLabel, finishedData, handshakeSecret, masterSecret, RecordCipher, sha256 } from "./keys.ts";
import type { Stream, TcpStream } from "./stream.ts";

export interface Config {
  certPath: string;
  keyPath: string;
}

const RECORD = { changeCipherSpec: 20, alert: 21, handshake: 22, applicationData: 23 } as const;
const MESSAGE = { serverHello: 2, encryptedExtensions: 8, certificate: 11, certificateVerify: 15, finished: 20 } as const;
const ECDSA_SECP256R1_SHA256 = 0x0403;
const MAX_CONTENT = 16384;

/** Handles one connection from a client. */
export async function serveTls(tcp: TcpStream, config: Config): Promise<void> {
  const tls = new TlsStream(tcp);
  try {
    await tls.handshake(config);
    await serveHttp(tls);
    await tls.sendAlert(ALERT.closeNotify);
  } catch (error) {
    if (!(error instanceof TlsError)) throw error;
    await tls.sendAlert(error.alert);
  }
}

class TlsStream implements Stream {
  private tcp: TcpStream;
  private readCipher: RecordCipher | undefined;
  private writeCipher: RecordCipher | undefined;
  private transcript: Buffer[] = [];

  constructor(tcp: TcpStream) {
    this.tcp = tcp;
  }

  // ---------------------------------------------------------------- handshake

  async handshake(config: Config): Promise<void> {
    const first = await this.readRecord();
    if (first.type !== RECORD.handshake) throw new TlsError(ALERT.unexpectedMessage);
    const hello = parseClientHello(first.content);
    this.transcript.push(first.content);

    // Without a protocol in common there's no point in going on.
    const protocol = "http/1.1";
    if (hello.protocols && !hello.protocols.includes(protocol)) throw new TlsError(ALERT.noApplicationProtocol);

    // Key exchange
    const { publicKey, privateKey } = generateKeyPairSync("x25519");
    const clientKey = createPublicKey({ key: { kty: "OKP", crv: "X25519", x: hello.publicKey.toString("base64url") }, format: "jwk" });
    const sharedSecret = diffieHellman({ privateKey, publicKey: clientKey });
    const ownKey = Buffer.from(publicKey.export({ format: "jwk" }).x!, "base64url");
    await this.sendMessage(
      MESSAGE.serverHello,
      number(2, 0x0303),
      randomBytes(32),
      list(1, hello.sessionId),
      number(2, TLS_AES_128_GCM_SHA256),
      number(1, 0), // no compression
      list(
        2,
        extension(EXTENSION.supportedVersions, number(2, TLS_1_3)),
        extension(EXTENSION.keyShare, number(2, X25519), list(2, ownKey)),
      ),
    );

    // From here on, everything is encrypted.
    const secret = handshakeSecret(sharedSecret);
    const trafficSecret = (base: Buffer, label: string) => expandLabel(base, label, this.transcriptHash(), 32);
    const clientSecret = trafficSecret(secret, "c hs traffic");
    const serverSecret = trafficSecret(secret, "s hs traffic");
    logSecret("CLIENT_HANDSHAKE_TRAFFIC_SECRET", hello.random, clientSecret);
    logSecret("SERVER_HANDSHAKE_TRAFFIC_SECRET", hello.random, serverSecret);
    this.readCipher = new RecordCipher(clientSecret);
    this.writeCipher = new RecordCipher(serverSecret);

    const alpn = hello.protocols ? [extension(EXTENSION.alpn, list(2, list(1, Buffer.from(protocol))))] : [];
    await this.sendMessage(MESSAGE.encryptedExtensions, list(2, ...alpn));

    const certificates = readCertificates(config.certPath).map((der) => Buffer.concat([list(3, der), list(2)]));
    await this.sendMessage(MESSAGE.certificate, list(1), list(3, ...certificates));

    const signedContent = Buffer.concat([
      Buffer.alloc(64, " "),
      Buffer.from("TLS 1.3, server CertificateVerify\0"),
      this.transcriptHash(),
    ]);
    const signature = sign("sha256", signedContent, createPrivateKey(readFileSync(config.keyPath)));
    await this.sendMessage(MESSAGE.certificateVerify, number(2, ECDSA_SECP256R1_SHA256), list(2, signature));

    await this.sendMessage(MESSAGE.finished, finishedData(serverSecret, this.transcriptHash()));

    // The server switches to the application keys right after its Finished.
    const master = masterSecret(secret);
    const clientAppSecret = trafficSecret(master, "c ap traffic");
    const serverAppSecret = trafficSecret(master, "s ap traffic");
    logSecret("CLIENT_TRAFFIC_SECRET_0", hello.random, clientAppSecret);
    logSecret("SERVER_TRAFFIC_SECRET_0", hello.random, serverAppSecret);
    this.writeCipher = new RecordCipher(serverAppSecret);

    // The client switches after its own.
    const { type, content } = await this.readRecord();
    if (type === RECORD.alert) throw new Error(`the client sent the alert ${content[1]}`);
    if (type !== RECORD.handshake) throw new TlsError(ALERT.unexpectedMessage);
    const expected = message(MESSAGE.finished, finishedData(clientSecret, this.transcriptHash()));
    if (content.length !== expected.length || !timingSafeEqual(content, expected)) throw new TlsError(ALERT.decryptError);
    this.readCipher = new RecordCipher(clientAppSecret);
  }

  private transcriptHash(): Buffer {
    return sha256(Buffer.concat(this.transcript));
  }

  private async sendMessage(type: number, ...parts: Buffer[]): Promise<void> {
    const data = message(type, ...parts);
    this.transcript.push(data);
    await this.writeRecords(RECORD.handshake, data);
  }

  // ------------------------------------------------------------------ records

  private async readRecord(): Promise<{ type: number; content: Buffer }> {
    while (true) {
      const header = await this.tcp.readExact(5);
      const length = header.readUInt16BE(3);
      if (length > MAX_CONTENT + 256) throw new TlsError(ALERT.recordOverflow);
      const body = await this.tcp.readExact(length);
      // Some clients send this for the sake of old network equipment. It means nothing.
      if (header[0] === RECORD.changeCipherSpec) continue;
      if (!this.readCipher) return { type: header[0], content: body };
      if (header[0] !== RECORD.applicationData) throw new TlsError(ALERT.unexpectedMessage);

      // The content is followed by its type, and then any number of zeros.
      const plaintext = this.readCipher.decrypt(body, header);
      let end = plaintext.length - 1;
      while (end >= 0 && plaintext[end] === 0) end--;
      if (end < 0) throw new TlsError(ALERT.unexpectedMessage);
      return { type: plaintext[end], content: plaintext.subarray(0, end) };
    }
  }

  private async writeRecords(type: number, data: Buffer): Promise<void> {
    for (let start = 0; start < data.length; start += MAX_CONTENT) {
      const content = data.subarray(start, start + MAX_CONTENT);
      if (this.writeCipher) {
        const plaintext = Buffer.concat([content, number(1, type)]);
        const header = recordHeader(RECORD.applicationData, plaintext.length + 16);
        await this.tcp.write(Buffer.concat([header, this.writeCipher.encrypt(plaintext, header)]));
      } else {
        await this.tcp.write(Buffer.concat([recordHeader(type, content.length), content]));
      }
    }
  }

  async sendAlert(alert: number): Promise<void> {
    await this.writeRecords(RECORD.alert, Buffer.from([alert === ALERT.closeNotify ? 1 : 2, alert]));
  }

  // --------------------------------------------------------- application data

  async read(): Promise<Buffer> {
    while (true) {
      const { type, content } = await this.readRecord();
      if (type === RECORD.alert) {
        if (content[1] === ALERT.closeNotify) return Buffer.alloc(0);
        throw new Error(`the client sent the alert ${content[1]}`);
      }
      if (type !== RECORD.applicationData) throw new TlsError(ALERT.unexpectedMessage);
      // An empty buffer would mean the end of the stream, so skip empty records.
      if (content.length > 0) return content;
    }
  }

  async write(data: Buffer): Promise<void> {
    await this.writeRecords(RECORD.applicationData, data);
  }
}

// ----------------------------------------------------------------- encoding

function number(size: number, value: number): Buffer {
  const data = Buffer.alloc(size);
  data.writeUIntBE(value, 0, size);
  return data;
}

/** The parts with their total length in front, in `size` bytes. */
function list(size: number, ...parts: Buffer[]): Buffer {
  const data = Buffer.concat(parts);
  return Buffer.concat([number(size, data.length), data]);
}

const message = (type: number, ...parts: Buffer[]) => Buffer.concat([number(1, type), list(3, ...parts)]);
const extension = (type: number, ...parts: Buffer[]) => Buffer.concat([number(2, type), list(2, ...parts)]);
const recordHeader = (type: number, length: number) => Buffer.concat([number(1, type), number(2, 0x0303), number(2, length)]);

// -------------------------------------------------------------------- files

function readCertificates(path: string): Buffer[] {
  const blocks = readFileSync(path, "utf8").matchAll(/-----BEGIN CERTIFICATE-----(.+?)-----END CERTIFICATE-----/gs);
  return [...blocks].map((block) => Buffer.from(block[1], "base64"));
}

/** Wireshark and other tools can decrypt the connection with this file. */
function logSecret(label: string, clientRandom: Buffer, secret: Buffer): void {
  const path = process.env.SSLKEYLOGFILE;
  if (path) appendFileSync(path, `${label} ${clientRandom.toString("hex")} ${secret.toString("hex")}\n`);
}
