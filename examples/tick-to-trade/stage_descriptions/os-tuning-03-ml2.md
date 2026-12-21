In this stage, you'll **lock your memory** so the kernel can never take it away.

### Why lock memory?

Under memory pressure, the kernel may swap your pages out to disk, or drop file-backed pages such as your program's code. Touching them again means a **major page fault**: milliseconds of waiting for the disk, in the middle of a trade.

`mlockall` pins every page of the process in RAM:

```rust
unsafe { libc::mlockall(libc::MCL_CURRENT | libc::MCL_FUTURE) };
```

`MCL_CURRENT` locks everything mapped now. `MCL_FUTURE` locks future mappings too (new heap, thread stacks) as soon as they're created.

### Permissions

Locking more than a small amount (`ulimit -l`, often 8 MB) needs the `CAP_IPC_LOCK` capability. OpenCrafters adds it to this course's test container.

### Tests

The tester checks `/proc/<pid>/status`: at least 90% of your program's resident memory (`VmRSS`) must be locked (`VmLck`).

### Notes

- Call `mlockall` after your setup, once you've allocated what you need.
