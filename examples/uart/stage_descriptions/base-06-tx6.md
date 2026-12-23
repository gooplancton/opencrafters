In this stage, you'll write your first **state machine**: a UART transmitter.

### The UART frame

When idle, the line is high (1). To send a byte, the transmitter sends a **frame** of 10 bits, each held on the line for `divisor` cycles:

```
idle   start  b0   b1   b2   b3   b4   b5   b6   b7   stop   idle
‾‾‾‾‾‾\______/‾‾‾‾\____/‾‾‾‾‾‾‾‾‾\____/‾‾‾‾\_________/‾‾‾‾‾‾‾‾‾‾‾‾‾‾
         0     1    0    1    1    0    1    0    0     1
```

1. a **start bit**: 0
2. the 8 data bits, **least significant first**
3. a **stop bit**: 1

There's no clock wire: the receiver knows the bit duration in advance and synchronizes on the start bit's falling edge.

### Ports

Name your circuit `uart_tx`:

| Port      | Direction | Width | Meaning                                     |
|-----------|-----------|-------|---------------------------------------------|
| `clk`     | input     | 1     | clock                                       |
| `rst`     | input     | 1     | synchronous reset                           |
| `divisor` | input     | 16    | cycles per bit                              |
| `data`    | input     | 8     | the byte to send                            |
| `valid`   | input     | 1     | `data` holds a byte to send                 |
| `tx`      | output    | 1     | the serial line                             |
| `ready`   | output    | 1     | 1 when the transmitter can accept a byte    |

`valid` and `ready` form a **handshake**: a byte is transferred in a cycle where both are 1. The sender keeps `valid` high until that happens. Your transmitter must lower `ready` while sending, and raise it again once the stop bit is done.

### State machines

A state machine is a register holding the current **state** (for example `IDLE` or `SENDING`), plus logic that computes the next state from the current state and the inputs. For the transmitter you'll also need registers for the byte being sent (a shift register again!), a bit counter, and a timer counting the cycles of each bit.

The timer works like your `tick_gen`, with one difference. `tick_gen` never stops, so its next tick can come at any moment after a byte is accepted, and the start bit could be too short. This timer has to start over when a frame begins.

{{#language_is_systemverilog}}
```systemverilog
typedef enum logic [1:0] {IDLE, SENDING} state_t;
state_t state;

always_ff @(posedge clk) begin
    if (rst) state <= IDLE;
    else case (state)
        IDLE:    if (valid) begin /* load the frame, start the timer */ state <= SENDING; end
        SENDING: begin /* count cycles, move to the next bit, back to IDLE after the stop bit */ end
    endcase
end
```
{{/language_is_systemverilog}}
{{#language_is_spade}}
Spade enums can carry data, which makes state machines compact:

```spade
enum TxState {
    Idle,
    Sending{frame: uint<10>, bits_left: uint<4>, timer: uint<16>},
}

struct TxOutput {
    tx: bool,
    ready: bool,
}

entity uart_tx(clk: clock, rst: bool, divisor: uint<16>, data: uint<8>, valid: bool) -> TxOutput {
    reg(clk) state reset(rst: TxState::Idle) = match state {
        TxState::Idle => /* ... */,
        TxState::Sending(frame, bits_left, timer) => /* ... */,
    };
    // ...
}
```

Variants are built and matched positionally: `TxState::Sending(frame, 10, timer)`.

When a unit has several outputs, return a struct: the tester reads its fields in the order of the ports table (`tx`, then `ready`).
{{/language_is_spade}}

### Tests

The tester sends bytes through your transmitter, honoring `ready`, with divisors of 4 and more. It decodes `tx` the way a receiver would, sampling each bit in its middle, and checks every byte. On failure, the waveform shows your `tx` next to the expected one.
