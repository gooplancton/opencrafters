This is a starting point for {{language_name}} solutions to the
"{{course_name}}" challenge on [OpenCrafters](https://github.com/gooplancton/opencrafters).

A large language model is a file full of numbers, and a few hundred lines of
code that know what to do with them. In this challenge you'll write that code,
and chat with [nanochat](https://github.com/karpathy/nanochat), Andrej
Karpathy's small ChatGPT clone. Along the way you'll learn about tokenizers,
attention, KV caches, sampling, and later about GPU programming.

# Passing the first stage

The entry point for your program is in `{{user_editable_file}}`. Study and
uncomment the relevant code, then run the command below to run the tests:

```sh
git commit -am "pass 1st stage" # any msg
git push origin master
```

Time to move on to the next stage!

# Stage 2 & beyond

Note: This section is for stages 2 and beyond.

1. Ensure you have `{{required_executable}}` installed locally. The tests also
   need `python3` with [NumPy](https://numpy.org).
1. Run `./your_program.sh <command> <model directory> ...` to run your program,
   which is implemented in `{{user_editable_file}}`.
1. Run `opencrafters test` to test your changes without committing them, and
   `opencrafters submit` (or `git push origin master`) to submit them.

The tester makes small models with random weights. It writes them to
`$TMPDIR/opencrafters-llm/<stage>/`, and leaves them there when a test fails.
They have the same format as the real model, but what they write is nonsense.

# The real model

Run this to download nanochat (1.1 GB, stored outside this repository). You
need it for the stage "Meet nanochat", but you can play with it earlier:

```sh
./download_model.sh
./your_program.sh tensors ~/.cache/opencrafters/models/nanochat-d20
```

# The gpu directory

You only need it for the GPU extensions. `gpu/kernels.cu` is for your code. If
you have an NVIDIA GPU and `nvcc` is on your PATH, it runs on the GPU.
Otherwise `gpu/build.sh` compiles it for your CPU with the help of `gpu/cpu/`,
which needs a C++ compiler (on macOS: `xcode-select --install`).
