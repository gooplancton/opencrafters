This is a starting point for {{language_name}} solutions to the
"{{course_name}}" challenge on [OpenCrafters](https://github.com/gooplancton/opencrafters).

A graphics card turns numbers into light. In this challenge you'll build one
that sends its picture over an HDMI cable: first the timing and a test pattern,
then the encoding that carries it over the wires, and finally text, tiles,
sprites and a game of Pong.

# How tests work

Your design is simulated with [Icarus Verilog](https://steveicarus.github.io/iverilog/)
and [Verilator](https://www.veripool.org/verilator/). The tester plays the role
of the monitor: it turns your outputs back into pictures, and shows you the
expected one next to yours. For smaller parts, it shows a waveform.

On Linux with the simulator installed, tests run directly on your machine.
Otherwise they run in Docker, and Docker is all you need to install (on macOS:
Docker Desktop, or `brew install colima docker && colima start`).

# Passing the first stage

The code for the first stage is in `{{user_editable_file}}`. Study and uncomment
it, then run the command below to run the tests:

```sh
git commit -am "pass 1st stage" # any msg
git push origin master
```

# Stage 2 & beyond

- Run `opencrafters test` to test your changes without committing them, and
  `opencrafters submit` (or `git push origin master`) to submit them.
- The pictures are shown in the browser, in the logs of each test run.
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
