export const ALERT = {
  closeNotify: 0,
  unexpectedMessage: 10,
  badRecordMac: 20,
  recordOverflow: 22,
  handshakeFailure: 40,
  decodeError: 50,
  decryptError: 51,
  protocolVersion: 70,
  noApplicationProtocol: 120,
} as const;

/** Something is wrong, and the client should be told about it with an alert. */
export class TlsError extends Error {
  readonly alert: number;

  constructor(alert: number) {
    super(`TLS error, alert ${alert}`);
    this.alert = alert;
  }
}
