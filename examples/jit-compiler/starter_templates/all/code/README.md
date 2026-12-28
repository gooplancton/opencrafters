This is a starting point for {{language_name}} solutions to the
"{{course_name}}" challenge on [OpenCrafters](https://github.com/gooplancton/opencrafters).

In this challenge you'll build a virtual machine for a small bytecode, twice:
first as an interpreter, then as a compiler that writes x86-64 or arm64 machine
code into memory and jumps into it. Along the way you'll learn about instruction
encoding, calling conventions, executable memory, register allocation and
on-stack replacement.

# Passing the first stage

The entry point for your virtual machine is in `{{user_editable_file}}`. Study
and uncomment the relevant code, then run the command below to run the tests:

```sh
git commit -am "pass 1st stage" # any msg
git push origin master
```

Time to move on to the next stage!

# Stage 2 & beyond

Note: This section is for stages 2 and beyond.

1. Ensure you have `{{required_executable}}` installed locally.
1. Run `./your_program.sh run <program> [args...]` to run your program, which is
   implemented in `{{user_editable_file}}`.
1. Run `opencrafters test` to test your changes without committing them, and
   `opencrafters submit` (or `git push origin master`) to submit them.

# Which machine code?

The tests run on Linux: directly on your machine if it runs Linux, and otherwise
in a container with the same architecture as your computer:
x86-64 on Intel and AMD machines, arm64 (also called aarch64) on Apple Silicon.
Generate code for that one; you don't need both. The instructions cover each.

From the compiler stages on, `./your_program.sh` only works on your machine if
it runs Linux. On macOS, use `opencrafters test`, or a Linux container:

```sh
docker run --rm -it -v "$PWD":/app -w /app rust:1.100 bash
```

To see what your compiler generated, write its bytes to a file and disassemble
them (`apt-get install binutils` in a container):

```sh
objdump -D -b binary -M intel -m i386:x86-64 code.bin   # x86-64
objdump -D -b binary -m aarch64 code.bin                # arm64
```
