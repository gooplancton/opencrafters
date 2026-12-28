This is a starting point for {{language_name}} solutions to the
"{{course_name}}" challenge on [OpenCrafters](https://github.com/gooplancton/opencrafters).

RISC-V is a free and open instruction set, used in everything from
microcontrollers to servers. In this challenge you'll build a processor that
runs it: an ALU, a register file and a decoder at first, then a CPU that runs
programs compiled from C, and finally a five-stage pipeline with forwarding and
branch prediction.

# How tests work

Your design is simulated cycle by cycle with [Icarus Verilog](https://steveicarus.github.io/iverilog/):
the tester loads programs into a simulated memory, compares every instruction
your CPU completes with a reference model, and shows the first one that went
wrong with a waveform.

On Linux with the simulator installed, tests run directly on your machine.
Otherwise they run in Docker, and Docker is all you need to install (on macOS:
Docker Desktop, or `brew install colima docker && colima start`).

# Passing the first stage

The ALU is in `{{user_editable_file}}`. Study and uncomment the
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
