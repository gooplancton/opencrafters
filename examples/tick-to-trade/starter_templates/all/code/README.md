This is a starting point for {{language_name}} solutions to the
"{{course_name}}" challenge on [OpenCrafters](https://github.com/gooplancton/opencrafters).

In electronic trading, the time from a market data packet arriving to an order
leaving the machine ("tick-to-trade") is measured in microseconds. In this
challenge you'll build a trading engine that reacts to a UDP market data feed
by sending orders over TCP, then make it fast: busy polling, kernel timestamps,
CPU pinning, real-time scheduling, locked memory and huge pages.

# Running the tests

The later stages tune how Linux runs your program. On Linux, tests run directly
on your machine. Elsewhere they run in a Linux container, and you need Docker:
on macOS, Docker Desktop or
[Colima](https://github.com/abiosoft/colima) (`brew install colima docker`,
then `colima start --cpu 4`).

# Passing the first stage

The entry point for your engine is in `{{user_editable_file}}`. Study and
uncomment the relevant code, then run the command below to run the tests:

```sh
git commit -am "pass 1st stage" # any msg
git push origin master
```

# Stage 2 & beyond

1. Run `opencrafters test` to test your changes without committing them, and
   `opencrafters submit` (or `git push origin master`) to submit them.
1. The OS tuning stages use Linux-only APIs. Put that code behind
   `#[cfg(target_os = "linux")]` if you also want to build on macOS.
