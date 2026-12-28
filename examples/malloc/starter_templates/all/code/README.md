This is a starting point for {{language_name}} solutions to the
"{{course_name}}" challenge on [OpenCrafters](https://github.com/gooplancton/opencrafters).

In this challenge you'll build a replacement for `malloc`, `free` and the rest
of the family. It becomes a shared library that real programs can use instead
of the allocator in their C library, without being recompiled. Then you'll make
it fast, by looking at what caches, the TLB and threads need from an allocator.

# Passing the first stage

The entry point for your allocator is in `{{user_editable_file}}`. Study and
uncomment the relevant code, then run the command below to run the tests:

```sh
git commit -am "pass 1st stage" # any msg
git push origin master
```

Time to move on to the next stage!

# Stage 2 & beyond

Note: This section is for stages 2 and beyond.

1. On Linux, tests run directly on your machine. Elsewhere they run in Docker.
   To build your allocator on your own machine, you need Linux and `{{required_executable}}`.
1. Run `./your_program.sh <command>` to run any command with your allocator,
   for example `./your_program.sh ls -l`. The code is in `{{user_editable_file}}`.
   Until the last base stages, most commands will crash.
1. Run `opencrafters test` to test your changes without committing them, and
   `opencrafters submit` (or `git push origin master`) to submit them.
