In this stage, you'll compare two profiles.

### The problem

Your program got 20% slower since last week. You have a profile of both versions, and in each, 300 functions. Which one is to blame?

### Comparing shares

The profiles have different numbers of samples, because the programs ran for different times. So compare the **share** of each function: its self samples, divided by all samples of the profile.

The share before, the share after, and the difference in **percentage points** show you what changed. If a function had 10% and now has 25%, it's `+15.0`.

Shares always add up to 100%. If one function gets slower, the shares of all others go down, even though nothing about them has changed. Look at the largest change first, and at those in the direction you're looking for.

### The command

`diff` reads two files in the folded format. It prints one line for each function that has samples of its own in at least one of them: the change, the share before, the share after, and the name.

```bash
$ ./your_program.sh diff before.txt after.txt
+15.0 10.0% 25.0% parse_header
-9.8 60.2% 50.4% hash_block
-5.2 29.8% 24.6% draw
```

The largest change comes first, no matter in which direction. Sort functions with the same change by name. The change always has a sign. If a function is missing in a profile, its share there is `0.0%`.

### Tests

The tester will compare random profiles in which some functions got slower or faster, one is gone, and one is new. Some have several times as many samples as the others.

### Notes

- Compute the change from the exact shares, not from the rounded ones.
- A small change can be chance. With 1,000 samples, the share of a function varies by about 3 points from run to run. Profile each version several times before you trust a result.
