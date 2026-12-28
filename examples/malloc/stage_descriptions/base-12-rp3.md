In this stage, you'll run real programs with your allocator.

### The complete family

You have implemented everything that programs need. If a program uses a function that you don't have, it gets the one from the C library, which knows nothing about your blocks. glibc's manual has a list of functions that a replacement should provide: `malloc`, `free`, `calloc`, `realloc`, `aligned_alloc`, `malloc_usable_size`, `memalign`, `posix_memalign`, and the obsolete `valloc` and `pvalloc`. The last two are like `memalign` with the page size, and `pvalloc` also rounds the size up to whole pages.

### fork

`fork` creates a copy of the process, but only the thread that called it exists in the copy. If a different thread was inside of `malloc` at that moment, the copy has a locked mutex, and the thread that would unlock it doesn't exist. The first `malloc` in the new process waits forever.

This happens in practice: a program with threads starts another program, and once in a thousand times, it hangs.

`pthread_atfork` registers functions that run before a `fork`, and after it in both processes:

```c
pthread_atfork(before, after_in_parent, after_in_child);
```

Take your lock before the fork, and release it in both processes afterwards. Then no other thread can be in the middle of something when the copy is made. Register the functions when your library is loaded. The starter code has a function that runs at that time.

### Tests

The tester will run these programs with and without your allocator, and compare what they print:

- `ls -l /usr/bin`
- `sort` with 200,000 lines and 4 threads
- `python3` with JSON, regular expressions and threads. `PYTHONMALLOC=malloc` makes it use your allocator for every object.
- `gcc -O2`, which starts other programs

Then it will fork 200 times while 3 other threads allocate. `malloc` must work in each child process.

### Notes

- Try your allocator with other programs, for example `./your_program.sh vim`, or a game.
- If a program crashes, find out which call was the first to go wrong. {{#language_is_c}}`debug_log`{{/language_is_c}}{{#language_is_rust}}`debug_log!`{{/language_is_rust}} calls and a function that checks all your blocks and lists will help more than a debugger, because the crash is usually far away from the mistake.

Congratulations: you've built an allocator that works! In the extensions, you'll make it fast.
