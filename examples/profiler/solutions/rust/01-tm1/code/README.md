This is a starting point for Rust solutions to the
"Build your own profiler" challenge on [OpenCrafters](https://github.com/gooplancton/opencrafters).

In this challenge you'll build a sampling profiler, like `perf` or `samply`. It
runs any program, stops it hundreds of times per second to see what it's doing,
and shows where the time goes: by function, by call stack, as a flame graph, and
by source line.

# Passing the first stage

The entry point for your profiler is in `src/main.rs`. Study and
uncomment the relevant code, then run the command below to run the tests:

```sh
git commit -am "pass 1st stage" # any msg
git push origin master
```

Time to move on to the next stage!

# Stage 2 & beyond

Note: This section is for stages 2 and beyond.

1. On Linux, tests run directly on your machine. Elsewhere they run in Docker.
   To run your profiler yourself, you need Linux and `cargo (1.82+)`.
1. Run `./your_program.sh <command> ...` to run your profiler, which is
   implemented in `src/main.rs`.
1. Run `opencrafters test` to test your changes without committing them, and
   `opencrafters submit` (or `git push origin master`) to submit them.

To try your profiler on a program of your own, compile it with
`gcc -O1 -g -fno-omit-frame-pointer`.
