Welcome to the tick-to-trade challenge! You're going to build the core of a high-frequency trading system: a process that listens to an exchange's market data, decides to trade, and sends orders back as fast as possible.

```
                 UDP market data                     TCP orders
 exchange feed ─────────────────▶  your engine  ─────────────────▶ exchange
                                               ◀───────────────── execution reports
```

The tester plays the exchange on both sides. In this stage, you'll connect to the exchange's **order entry gateway** and log on.

### How your program is run

```bash
$ ./your_program.sh trade --md-port 40944 --oe-port 37873 --account ALPHA01 --edge 9 --max-position 100
```

Options come as `--name value` pairs. You'll use more of them in later stages, and later stages add new ones: ignore options you don't recognize.

### Order entry protocol

The gateway listens on TCP `127.0.0.1:<oe-port>`. Like most exchange protocols (NASDAQ's OUCH, CME's iLink), it's **binary**: fixed-size messages, each starting with a one-byte type. All integers are **little-endian**.

Your first message must be a **logon**:

| Offset | Size | Field    | Value                                         |
|--------|------|----------|-----------------------------------------------|
| 0      | 1    | type     | `'L'`                                         |
| 1      | 16   | account  | the `--account` value, padded with spaces     |

The exchange answers with a one-byte `'A'` (logon accepted).

### Tests

The tester will start your program, accept its connection, and check the logon message. Your program must then **stay connected**: the tester stops it at the end of each test.

### Notes

- Stages 1 to 5 are about correctness, and run on any OS. The latency and OS tuning stages that follow need Linux, which is why tests run in a Docker container if you use another OS.
