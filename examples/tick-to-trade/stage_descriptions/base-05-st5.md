In this stage, you'll protect your engine from **stale market data**.

### Duplicates and reordering

UDP packets can arrive out of order or twice. Exchanges also publish each feed on two lines (A and B) so subscribers can recover from losses, which means every packet arrives twice by design. Acting on an old packet means trading on prices that no longer exist.

Keep the highest `seq` you've processed. When a packet's `seq` isn't higher, **ignore the whole packet**: no reference price updates, no orders.

### Tests

The tester will send reordered and duplicated packets, and check that you only trade on fresh data.
