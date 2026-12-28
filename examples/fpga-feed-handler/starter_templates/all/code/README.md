This is a starting point for {{language_name}} solutions to the
"{{course_name}}" challenge on [OpenCrafters](https://github.com/gooplancton/opencrafters).

High-frequency trading firms run their fastest logic on FPGAs, right next to
the network cable. In this challenge you'll build that pipeline in hardware:
from raw Ethernet bytes to decoded market data, a trading signal, and order
messages, in a handful of clock cycles.

This challenge assumes you know the basics of digital design: registers,
state machines and simulation. If you don't, start with "Build your own UART".

# How tests work

Your design is simulated cycle by cycle with [Icarus Verilog](https://steveicarus.github.io/iverilog/):
the tester feeds it network traffic one byte per clock cycle, checks its
outputs, and shows a waveform when something's wrong.

On Linux with the simulator installed, tests run directly on your machine.
Otherwise they run in Docker, and Docker is all you need to install (on macOS:
Docker Desktop, or `brew install colima docker && colima start`).

# Passing the first stage

The first module is in `{{user_editable_file}}`. Study and uncomment the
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
- To check your code locally: `iverilog -g2012 -o /dev/null src/*.sv`, or
  `verilator --lint-only -Wall src/*.sv`.
{{/language_is_systemverilog}}
{{#language_is_spade}}
- Add your units to `src/main.spade` (or more files in `src/`).
- To build locally, install [swim](https://docs.spade-lang.org/swim/index.html)
  and run `swim build`; the generated Verilog is in `build/spade.sv`.
{{/language_is_spade}}
