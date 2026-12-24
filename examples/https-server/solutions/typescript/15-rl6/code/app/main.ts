import { createServer } from "node:net";
import { serveHttp } from "./http.ts";
import { expandLabel } from "./keys.ts";
import { ConnectionClosed, TcpStream } from "./stream.ts";
import { serveTls } from "./tls.ts";

const args = process.argv.slice(2);

/** Returns the value that follows an option like `--port`. */
function option(name: string): string | undefined {
  const index = args.indexOf(name);
  return index === -1 ? undefined : args[index + 1];
}

if (args[0] === "expand-label") {
  const [, secret, label, context, length] = args;
  console.log(expandLabel(Buffer.from(secret, "hex"), label, Buffer.from(context, "hex"), Number(length)).toString("hex"));
  process.exit();
}

const port = Number(option("--port"));
const certPath = option("--cert");
const keyPath = option("--key");
if (!port) {
  console.error("Usage: ./your_program.sh --port <port> [--cert <cert.pem> --key <key.pem>]");
  process.exit(1);
}

const server = createServer({ noDelay: true, allowHalfOpen: true }, async (socket) => {
  const tcp = new TcpStream(socket);
  try {
    // With a certificate this is an HTTPS server, without one it's a plain HTTP server.
    if (certPath && keyPath) {
      await serveTls(tcp, { certPath, keyPath });
    } else {
      await serveHttp(tcp);
    }
  } catch (error) {
    // Clients may disconnect at any time. That's not worth a message.
    if (!(error instanceof ConnectionClosed)) console.error("Connection closed:", error);
  } finally {
    tcp.close();
  }
});

server.listen(port, "127.0.0.1");
