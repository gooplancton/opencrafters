What if several market makers offer the same price? In this stage, you'll find out where you are in the line.

### Price-time priority

On most exchanges, the best price is served first. Among offers at the **same** price, it's first come, first served. So every price level is a queue:

```
front                                back
[ 50 ] [ 20 ] [ you: 30 ] [ 80 ]
```

If somebody now sells 60, the first order is filled completely, and the second one gets 10. You get nothing. Your place matters twice: at the back, you trade less often. And you mostly trade when a large order sweeps through the entire queue, which is often an informed one.

### What moves you

| Message                                             | Effect                                                         |
|-----------------------------------------------------|----------------------------------------------------------------|
| `{"type": "start"}`                                 | the queue is empty, and you haven't filled anything            |
| `{"type": "add", "id": 7, "size": 50, "mine": false}` | a new order at the back                                      |
| `{"type": "cancel", "id": 7}`                       | the order disappears                                           |
| `{"type": "change", "id": 7, "size": 40}`           | the order gets a new size                                      |
| `{"type": "trade", "size": 60}`                     | orders for 60 units in total are filled, starting at the front |

There's one rule about `change` that you need to know. An order that gets **smaller** keeps its place. One that gets **larger** goes to the **back** of the queue. Otherwise, everybody would reserve a place with a tiny order, and make it larger later.

### Tests

The tester will run your program with the `queue` command. All orders are at the same price, and one of them is yours (`"mine": true`):

```bash
$ ./your_program.sh queue
> {"type": "start"}
< {"ahead": null, "remaining": 0, "filled": 0}
> {"type": "add", "id": 1, "size": 50, "mine": false}
< {"ahead": null, "remaining": 0, "filled": 0}
> {"type": "add", "id": 2, "size": 30, "mine": true}
< {"ahead": 50, "remaining": 30, "filled": 0}
> {"type": "trade", "size": 60}
< {"ahead": 0, "remaining": 20, "filled": 10}
```

- `ahead` is the number of **units** in front of your order, or `null` if you have no order in the queue (yet, or anymore).
- `remaining` is what's left of your order, and `filled` how much of it was traded.

### Notes

- `change` can also apply to your own order.
- A trade is never larger than the whole queue.
- Exchanges that publish every single order make this easy. Others only show the total size of each level, and then you have to estimate your place.
- This stage doesn't affect `trade`: there, you're the only one with quotes, at least for now.
