In this stage, your model will run on the GPU.

### What goes to the GPU

You'll move the multiplications with the weight matrices to the GPU. In nanochat, that's more than 99% of all the work. Everything else, such as the rotation and the softmax, stays in {{language_name}}, because it takes so little time in comparison.

### Copy the weights once

If you called `matmul` for every multiplication, it would copy the weights to the GPU every time. For the real model, that's more than 2 GB for each token, over a connection that's slower than the GPU's own memory by a factor of 50 or more. So the weights have to stay there:

- At the start, copy each matrix to the GPU, and keep the pointer.
- For each multiplication, copy only the small input there, and the result back.

You can choose the functions for this yourself. These two would do:

```cpp
extern "C" float *upload(const float *x, size_t count);
extern "C" void linear(const float *w, const float *x, float *out, int n, int inputs, int outputs);
```

Remember how the weights are stored: the matrix has one row per **output**. In the formula for `matmul`, `b` has one **column** per output. So you need a slightly different kernel.

### Calling C++ from {{language_name}}

The scripts in `.codecrafters/` already build `gpu/kernels.cu` as a library, and put its path into the environment variable `GPU_LIBRARY`.

{{#lang_is_python}}
The `ctypes` module loads it:

```python
library = ctypes.CDLL(os.environ["GPU_LIBRARY"])
library.upload.restype = ctypes.c_void_p  # otherwise pointers are cut to 32 bits

def pointer(array):  # for an array of 32-bit floats, without gaps
    return array.ctypes.data_as(ctypes.POINTER(ctypes.c_float))

w = ctypes.c_void_p(library.upload(pointer(weights), ctypes.c_size_t(weights.size)))
```

`ctypes` passes whole numbers as 32-bit `int`, and doesn't check any types. If an array isn't stored as one continuous block, for example after a transpose, use `np.ascontiguousarray` first.
{{/lang_is_python}}
{{#lang_is_rust}}
The `libloading` crate in your `Cargo.toml` loads it:

```rust
type Upload = unsafe extern "C" fn(*const f32, usize) -> *mut f32;

let library = unsafe { Library::new(std::env::var("GPU_LIBRARY").unwrap()).unwrap() };
let upload: Symbol<Upload> = unsafe { library.get(b"upload").unwrap() };
let w = unsafe { upload(weights.as_ptr(), weights.len()) };
```

Rust can't check whether the type matches the C++ function, so compare them carefully. A C++ `int` is an `i32`. The library has to stay loaded as long as you use it.
{{/lang_is_rust}}

### Tests

The tester will run `generate` with an additional option:

```bash
$ ./your_program.sh generate /tmp/opencrafters-llm/gp5/01-model 12 'The capital of' --gpu
```

The text has to match. When the kernels run on the CPU, the tester also checks that every multiplication with a matrix started a kernel, and that the weights were copied only once.

### Notes

- The pointer from `cudaMalloc` is only a number to {{language_name}}. You can store it and pass it on, but not read from it.
- Reserving GPU memory is slow. Keep the buffers for the input and the output, and only replace them when they're too small.
- If you have an NVIDIA GPU, try the real model with `chat ... --gpu`. For a single token at a time, copying back and forth now takes a good part of the time. Real programs also move the attention and the cache to the GPU, so that only the final token comes back.
- Without a GPU, `--gpu` will be slower than your normal code. The CPU version of CUDA is there to run your kernels correctly, not quickly.
