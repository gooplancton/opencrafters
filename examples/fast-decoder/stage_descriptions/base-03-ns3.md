In this stage, you'll add support for captures with nanosecond timestamps.

### Nanosecond captures

Microsecond resolution isn't enough when exchanges send thousands of updates per second, so modern capture tools can record timestamps in **nanoseconds**. Those files use a different magic number, `0xa1b23c4d`:

| First 4 bytes   | Byte order    | Timestamp fraction |
|-----------------|---------------|--------------------|
| `d4 c3 b2 a1`   | little-endian | microseconds       |
| `a1 b2 c3 d4`   | big-endian    | microseconds       |
| `4d 3c b2 a1`   | little-endian | nanoseconds        |
| `a1 b2 3c 4d`   | big-endian    | nanoseconds        |

The layout is identical: only the meaning of the second timestamp field (`ts_usec`, now really `ts_nsec`) changes.

### Tests

The tester will run the `packets` command on nanosecond captures:

```bash
$ ./your_program.sh packets capture.pcap
#1 ts=1712345678.000123456 caplen=86 len=86
```

For nanosecond captures, pad the fraction to **9 digits**. Microsecond captures keep 6 digits.

### Notes

- From now on, the tester may use any of the four variants for every stage, so make sure the `header` command also accepts the nanosecond magic numbers.
