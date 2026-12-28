This is a starting point for {{language_name}} solutions to the
"{{course_name}}" challenge on [OpenCrafters](https://github.com/gooplancton/opencrafters).

A UART (universal asynchronous receiver-transmitter) is the serial port of the
hardware world: two wires, one byte at a time. In this challenge you'll build
one from scratch, one small circuit per stage: logic gates, registers, clock
dividers, shift registers, state machines and FIFOs.

# How tests work

Your design is simulated cycle by cycle with [Icarus Verilog](https://steveicarus.github.io/iverilog/):
the tester drives your module's inputs, checks its outputs on every clock
cycle, and shows a waveform of what happened when something's wrong.

On Linux with the simulator installed, tests run directly on your machine.
Otherwise they run in Docker, and Docker is all you need to install (on macOS:
Docker Desktop, or `brew install colima docker && colima start`).

# Passing the first stage

The first circuit is in `{{user_editable_file}}`. Study and uncomment the
relevant code, then run the command below to run the tests:

```sh
git commit -am "pass 1st stage" # any msg
git push origin master
```

# Stage 2 & beyond

- Run `opencrafters test` to test your changes without committing them, and
  `opencrafters submit` (or `git push origin master`) to submit them.
{{#language_is_systemverilog}}
- Add one file per module in `src/`, named after the module.
- To check your code locally, install Icarus Verilog (`brew install icarus-verilog`)
  and run `iverilog -g2012 -o /dev/null src/*.sv`. `verilator --lint-only src/*.sv`
  catches even more mistakes.
{{/language_is_systemverilog}}
{{#language_is_spade}}
- Add your units to `src/main.spade` (or more files in `src/`).
- To build locally, install [swim](https://docs.spade-lang.org/swim/index.html)
  and run `swim build`; the generated Verilog is in `build/spade.sv`.
{{/language_is_spade}}
