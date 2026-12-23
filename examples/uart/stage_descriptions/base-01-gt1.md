Welcome to hardware design! Software runs one instruction after another. Hardware is different: you describe **circuits**, and every part of a circuit works at the same time, all the time. Over this challenge you'll build up from logic gates to a complete UART, the serial port of the hardware world.

In this stage, you'll build the simplest kind of circuit: **combinational logic**, where the output depends only on the current inputs.

### The majority gate

Name your circuit `majority`. Its output `y` should be 1 when at least two of the three inputs `a`, `b` and `c` are 1:

| a | b | c | y |
|---|---|---|---|
| 0 | 0 | 0 | 0 |
| 0 | 0 | 1 | 0 |
| 0 | 1 | 1 | 1 |
| 1 | 1 | 1 | 1 |

(and so on for the other combinations). As a formula: `y = (a AND b) OR (a AND c) OR (b AND c)`.

{{#language_is_systemverilog}}
### In SystemVerilog

A circuit is a `module` with input and output ports. `assign` describes a wire whose value is continuously computed from others: it isn't executed once, it's always true.

```systemverilog
module majority (
    input  logic a,
    input  logic b,
    input  logic c,
    output logic y
);
    assign y = (a & b) | (a & c) | (b & c);
endmodule
```

`&` is AND, `|` is OR, `~` is NOT and `^` is XOR.
{{/language_is_systemverilog}}
{{#language_is_spade}}
### In Spade

Combinational circuits are `fn`s: like functions in Rust, but they describe hardware, so they have no side effects and no loops that run over time. The body's last expression is the output.

```spade
fn majority(a: bool, b: bool, c: bool) -> bool {
    (a && b) || (a && c) || (b && c)
}
```
{{/language_is_spade}}

### Tests

The tester simulates your `majority` circuit, tries every combination of inputs, and checks `y`. When an output is wrong, it shows you a **waveform**: how every signal changed, cycle by cycle. Learning to read waveforms is the most useful skill in hardware debugging.

### Notes

- If the tester reports an output as `x` (unknown), it isn't driven by anything: that's what happens before you uncomment the code.
