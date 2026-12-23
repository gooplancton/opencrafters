In this stage, you'll build a **FIFO**: a first-in, first-out queue in hardware.

### Why FIFOs?

Hardware blocks rarely produce and consume data at the same pace. A FIFO between them absorbs the difference: the producer **pushes** while there's space, the consumer **pops** while there's data. Nearly every interface between two blocks has one.

### Ports

Name your circuit `fifo`:

| Port        | Direction | Width | Meaning                                               |
|-------------|-----------|-------|-------------------------------------------------------|
| `clk`       | input     | 1     | clock                                                 |
| `rst`       | input     | 1     | synchronous reset: the FIFO becomes empty             |
| `push`      | input     | 1     | add `push_data` at the end                            |
| `push_data` | input     | 8     |                                                       |
| `pop`       | input     | 1     | remove the oldest entry                               |
| `pop_data`  | output    | 8     | the oldest entry (only meaningful when not `empty`)   |
| `empty`     | output    | 1     | 1 when the FIFO holds nothing                         |
| `full`      | output    | 1     | 1 when it holds 16 entries                            |
| `count`     | output    | 5     | number of entries, 0 to 16                            |

- The FIFO holds up to **16** bytes.
- `pop_data` always shows the oldest entry, before you pop it ("first-word fall-through").
- On a clock edge, a push happens if `push` is 1 and the FIFO isn't `full`, and a pop if `pop` is 1 and it isn't `empty`. Both can happen in the same cycle. Pushing when full and popping when empty are ignored.
- The outputs describe the state **before** the edge.

A classic design is a 16-entry memory (an array of registers) with a read pointer and a write pointer that wrap around.

{{#language_is_spade}}
Return a struct with the fields `pop_data`, `empty`, `full`, `count`, in that order. The standard library has memories:

```spade
let memory: Memory<uint<8>, 16> = inst std::mem::clocked_memory(clk, [(write_enable, write_address, value)]);
let entry = inst std::mem::read_memory(memory, read_address);
```

The memory is written on the clock edge, and read combinationally, which is just what first-word fall-through needs. Its type says that it holds 16 values of 8 bits. The compiler can't work out the 16 by itself, so don't leave the type out.
{{/language_is_spade}}

### Tests

The tester pushes and pops randomly (sometimes filling it up, sometimes emptying it) and checks every output on every cycle against a model FIFO.
