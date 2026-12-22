In a loop, the branch at the end is taken every time except the last, and your CPU loses two cycles on each iteration. In this stage, you'll build a circuit that learns from the past. In the next one, you'll connect it.

### Predicting in IF

To lose no time at all, the prediction has to be ready while the branch is still being **fetched**, before it's even decoded. All there is to go by is its address. So the predictor needs to remember, for the addresses of recent branches:

- the **target**: where the branch went. This is called a branch target buffer (BTB).
- a **2-bit counter**: how likely it's taken. 0 and 1 predict "not taken", 2 and 3 predict "taken". It goes up by one when the branch is taken, and down by one when it isn't, without going above 3 or below 0. It takes two surprises in a row to change a strong opinion, so a loop's exit doesn't spoil the prediction for the next time.

### The predictor

Name it `branch_predictor`:

| Port             | Direction | Width | Meaning                                                 |
|------------------|-----------|-------|---------------------------------------------------------|
| `clk`, `rst`     | input     | 1     | clock and reset                                         |
| `pc`             | input     | 32    | address of the instruction being fetched                |
| `update_valid`   | input     | 1     | a branch or jump was executed                           |
| `update_pc`      | input     | 32    | its address                                             |
| `update_taken`   | input     | 1     | whether it was taken                                    |
| `update_target`  | input     | 32    | where it went (only meaningful if it was taken)         |
| `predict_taken`  | output    | 1     | a taken branch is predicted at `pc`                     |
| `predict_target` | output    | 32    | its target (can be anything if `predict_taken` is 0)    |

The table has **64 entries**. An address uses the entry given by its bits 7 to 2 (bits 1 and 0 are always 0, because instructions are 4 bytes long). Different branches can share an entry, so each one also stores a **tag**, bits 31 to 8 of the address, and a valid bit, which the reset clears. An entry **matches** an address if it's valid and the tag is the same.

**Prediction** (combinational): `predict_taken` is 1 if the entry for `pc` matches and its counter is 2 or 3. `predict_target` is the entry's target.

**Update** (on the clock edge, when `update_valid` is 1), for the entry of `update_pc`:

| Entry          | Taken                                                                   | Not taken                 |
|----------------|-------------------------------------------------------------------------|---------------------------|
| matches        | count up to at most 3, store `update_target`                            | count down to at least 0, keep the target |
| doesn't match  | replace it: valid, new tag, `update_target`, counter = 2                | leave it alone            |

### Tests

The tester sends branches to your predictor and checks every prediction against a model: a single branch with a changing history, branches that share an entry, random updates, and a reset at the end.

### Notes

- A prediction in the same cycle as an update still uses the old entry.
- Memories can't be reset, but a 64-bit register with the valid bits can.
