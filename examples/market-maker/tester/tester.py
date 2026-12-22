#!/usr/bin/env python3
"""Tester for "Build your own market maker".

Implements the CodeCrafters tester protocol. Some stages have exact answers.
The others run the player's `trade` command in simulated markets (market.py),
and compare the results with simple strategies in the very same markets.
"""

import json
import math
import os
import random
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from market import Params, Session, generate  # noqa: E402
from player import Logger, Player, TestFailed, expect, is_number, show  # noqa: E402
from strategies import Naive, Skewed  # noqa: E402


class Ctx:
    def __init__(self, log, repo, rng):
        self.log, self.repo, self.rng = log, repo, rng
        self.players = []

    def player(self, command):
        p = Player(self.log, self.repo, command)
        self.players.append(p)
        return p

    def close(self):
        for p in self.players:
            p.close()


# ---------------------------------------------------------------- the order book


def snapshot(rng, levels=None):
    mid = rng.randint(2000, 20000)
    n = levels or rng.randint(1, 6)
    bids = sorted(rng.sample(range(mid - 15, mid), n), reverse=True)
    asks = sorted(rng.sample(range(mid + 1, mid + 16), n))
    return {p: rng.randint(1, 50) * 10 for p in bids}, {p: rng.randint(1, 50) * 10 for p in asks}


def snapshot_message(bids, asks):
    return {"type": "snapshot", "bids": [[p, s] for p, s in bids.items()], "asks": [[p, s] for p, s in asks.items()]}


def top(bids, asks, micro=False):
    b, a = max(bids, default=None), min(asks, default=None)
    both = b is not None and a is not None
    want = {"bid": b, "ask": a, "mid": (a + b) / 2 if both else None, "spread": a - b if both else None}
    if micro:
        want["microprice"] = (b * asks[a] + a * bids[b]) / (asks[a] + bids[b]) if both else None
    return want


def test_bk1(cx):
    p = cx.player("book")
    for i in range(20):
        bids, asks = snapshot(cx.rng)
        expect(p, p.ask(snapshot_message(bids, asks)), top(bids, asks))
    cx.log.success("✓ Read the top of 20 order books")


def book_updates(cx, p, rounds, micro):
    rng = cx.rng
    for _ in range(rounds):
        bids, asks = snapshot(rng, 4)
        expect(p, p.ask(snapshot_message(bids, asks)), top(bids, asks, micro))
        mid = (max(bids) + min(asks)) // 2
        for _ in range(60):
            name = rng.choice(["bid", "ask"])
            side = bids if name == "bid" else asks
            best = (max if name == "bid" else min)(side, default=None)
            roll = rng.random()
            if side and roll < 0.35:
                price, size = best, 0
            elif side and roll < 0.55:
                price, size = rng.choice(list(side)), rng.choice([0, rng.randint(1, 500)])
            else:
                lo, hi = (mid - 12, mid) if name == "bid" else (mid + 1, mid + 13)
                price, size = rng.randint(lo, hi), rng.randint(1, 500)
            if size:
                side[price] = size
            else:
                side.pop(price, None)
            expect(p, p.ask({"type": "level", "side": name, "price": price, "size": size}), top(bids, asks, micro))


def test_lv2(cx):
    p = cx.player("book")
    book_updates(cx, p, 5, False)
    cx.log.success("✓ Followed 300 updates of the order book")


# ---------------------------------------------------------------- quotes and accounting


def quote_cases(cx, p, fees):
    for i in range(60):
        tick = cx.rng.choice([1, 1, 5, 10, 25])
        msg = {"fair": cx.rng.randint(8000, 80000) / 4, "half_spread": cx.rng.randint(2, 80) / 4, "tick": tick}
        if i % 6 == 0:  # exactly on the grid
            msg.update(fair=float(tick * cx.rng.randint(100, 900)), half_spread=float(tick * cx.rng.randint(1, 4)))
        fee = 0
        if fees:
            fee = msg["fee"] = cx.rng.choice([-0.5, -0.25, 0, 0.5, 1.25, 3])
        lo, hi = msg["fair"] - msg["half_spread"] - fee, msg["fair"] + msg["half_spread"] + fee
        bid, ask = math.floor(lo / tick) * tick, math.ceil(hi / tick) * tick
        expect(p, p.ask(msg), {"bid": bid, "ask": ask},
               why=f". The bid may be at most {show(lo)} and the ask at least {show(hi)}, and both must be multiples of {tick}")


def test_qt3(cx):
    p = cx.player("quote")
    quote_cases(cx, p, False)
    cx.log.success("✓ 60 pairs of quotes are right")


def accounting(cx, command, fields):
    p = cx.player(command)
    price = cx.rng.randint(5000, 15000) * 1.0
    pos, cash, spread, inventory = 0, 0.0, 0.0, 0.0

    def want():
        full = {"position": pos, "cash": cash, "pnl": cash + pos * price, "spread_pnl": spread, "inventory_pnl": inventory}
        return {k: full[k] for k in fields}

    expect(p, p.ask({"type": "price", "price": price}), want())
    for _ in range(200):
        if cx.rng.random() < 0.5:
            new = price + cx.rng.randint(-40, 40) / 2
            inventory += pos * (new - price)
            price = new
            msg = {"type": "price", "price": price}
        else:
            side, size = cx.rng.choice(["buy", "sell"]), cx.rng.randint(1, 9)
            sign = 1 if side == "buy" else -1
            at = round(price - sign * cx.rng.randint(-3, 12))
            pos += sign * size
            cash -= sign * size * at
            spread += sign * size * (price - at)
            msg = {"type": "fill", "side": side, "price": at, "size": size}
        expect(p, p.ask(msg), want(), 1e-6)
    return p


def test_pn4(cx):
    accounting(cx, "pnl", ["position", "cash", "pnl"])
    cx.log.success("✓ Position, cash and profit are right after 200 events")


def test_at5(cx):
    accounting(cx, "attribution", ["pnl", "spread_pnl", "inventory_pnl"])
    cx.log.success("✓ Every cent is explained, after 200 events")


# ---------------------------------------------------------------- running markets


def check_quote(player, reply, tick):
    quotes = []
    for key in ("bid", "ask"):
        if key not in reply:
            player.fail(f'The reply has no "{key}". Use null if you don\'t want to quote on that side')
        q = reply[key]
        if q is not None:
            if not is_number(q) or q != int(q):
                player.fail(f'"{key}" must be a whole number of cents or null, got {show(q)}')
            if q % tick:
                player.fail(f'"{key}" must be a multiple of the tick size {tick}, got {show(q)}')
            q = int(q)
        quotes.append(q)
    if None not in quotes and quotes[0] >= quotes[1]:
        player.fail(f"The bid ({quotes[0]}) must be lower than the ask ({quotes[1]})")
    return tuple(quotes)


class Result:
    def __init__(self, sessions, maker=0, two_sided=None):
        self.sessions, self.maker, self.two_sided = sessions, maker, two_sided
        self.accounts = [s.accounts[maker] for s in sessions]
        self.profits = [s.profit(a) for s, a in zip(sessions, self.accounts)]
        self.unhedged = [s.profit(a, hedged=False) for s, a in zip(sessions, self.accounts)]
        self.mean = statistics.mean(self.profits)
        self.stdev = statistics.stdev(self.profits)

    def average(self, name):
        return statistics.mean(getattr(a, name) for a in self.accounts)


def run_markets(cx, player, params, count, rivals=()):
    """The player's program in `count` new markets, possibly against rivals."""
    sessions, quoted, total = [], 0, 0
    for i in range(count):
        s = Session(generate(params, random.Random(cx.rng.getrandbits(64))), 1 + len(rivals), random.Random(cx.rng.getrandbits(64)))
        others = [make() for make in rivals]
        player.ask(s.start_message(i + 1))
        for j, r in enumerate(others):
            r.start(s.start_message(i + 1))
        for _ in range(params.steps):
            reply = player.ask(s.tick_message())
            quote = check_quote(player, reply, params.tick)
            quoted += None not in quote
            total += 1
            hedges = None
            if params.hedge:
                h = reply.get("hedge")
                if h is not None and (not is_number(h) or h != int(h) or abs(h) > 10000):
                    player.fail(f'"hedge" must be a whole number of futures or null, got {show(h)}')
                hedges = [None if h is None else int(h)] + [None] * len(others)
            s.step([quote] + [r.quote(s.tick_message(j + 1)) for j, r in enumerate(others)], hedges)
            a = s.accounts[0]
            if abs(a.position) > params.limit:
                player.fail(f"Market {i + 1}, step {s.t - 1}: your position is {a.position}, but the limit is {params.limit}")
        sessions.append(s)
    return Result(sessions, 0, quoted / total)


def replay(sessions, make):
    """What a simple strategy earns in the same markets."""
    out = []
    for old in sessions:
        s, maker = Session(old.m), make()
        maker.start(s.start_message(0))
        for _ in range(old.m.params.steps):
            s.step([maker.quote(s.tick_message())])
        out.append(s)
    return Result(out)


def money(x):
    return f"{x:,.0f}"


def report(cx, columns, hedged=False):
    """A table with the averages per market of several results."""
    rows = [
        ("Profit", lambda r: money(r.mean)),
        ("  earned from the spread", lambda r: money(r.average("spread_pnl"))),
        ("  fees", lambda r: money(-r.average("fees"))),
        ("  from price moves", lambda r: money(statistics.mean(r.unhedged) - r.average("spread_pnl") + r.average("fees"))),
        ("  from hedging", lambda r: money(r.mean - statistics.mean(r.unhedged))),
        ("Risk (standard deviation)", lambda r: money(r.stdev)),
        ("Markets with a loss", lambda r: f"{sum(p < 0 for p in r.profits)} of {len(r.profits)}"),
        ("Trades", lambda r: money(r.average("trades"))),
        ("Largest position", lambda r: money(max(a.max_position for a in r.accounts))),
    ]
    fees = any(a.fees for _, r in columns for a in r.accounts)
    rows = [r for r in rows if (fees or r[0] != "  fees") and (hedged or r[0] != "  from hedging")]
    cx.log.plain(f"{'Average per market':27}" + "".join(f"{name:>14}" for name, _ in columns))
    for label, value in rows:
        cx.log.plain(f"{label:27}" + "".join(f"{value(r):>14}" for _, r in columns))


BARS = "▁▂▃▄▅▆▇█"


def worst_market(cx, result):
    """Draws the profit over time in the market that went worst."""
    i = min(range(len(result.profits)), key=result.profits.__getitem__)
    curve = result.accounts[i].curve
    width = 60
    points = [curve[min(len(curve) - 1, (k + 1) * len(curve) // width - 1)] for k in range(width)]
    lo, hi = min(points + [0]), max(points + [0])
    span = (hi - lo) or 1
    cx.log.plain(f"Your worst market was number {i + 1}. Your profit over time, from {money(lo)} to {money(hi)}:")
    cx.log.plain("  " + "".join(BARS[round((x - lo) / span * 7)] for x in points))


def require(cx, result, checks):
    failed = [text for ok, text in checks if not ok]
    if failed:
        worst_market(cx, result)
        raise TestFailed("\n".join(failed))


def at_least(result, target):
    return result.mean >= target, f"Expected an average profit of at least {money(target)} cents per market, got {money(result.mean)}"


CALM = Params()
VOLATILE = Params(sigma=5, limit=20)
COARSE = Params(grid=24, sigma=3, kappa=0.2)
TOXIC = Params(informed=0.006, rate=0.6, sigma=3, limit=40)
FEES = Params(fee=6, kappa=0.2, tick=5, limit=40, rate=0.6)
NEWS = Params(news_every=40, news_size=50, limit=40)
HEDGE = Params(sigma=4, hedge=True, hedge_cost=0.5, bias=0.4, limit=60)
FINAL = Params(steps=500, grid=12, sigma=3, kappa=0.12, rate=0.7, fee=1, informed=0.004, news_every=90, news_size=50, limit=30)


def play(cx, params, count, player=None):
    cx.log.info(f"Running {count} markets of {params.steps} steps")
    player = player or cx.player("trade")
    mine = run_markets(cx, player, params, count)
    fixed = replay(mine.sessions, Naive)
    report(cx, [("You", mine), ("Fixed quotes", fixed)], params.hedge)
    return mine, fixed


def test_mk6(cx):
    mine, _ = play(cx, CALM, 20)
    require(cx, mine, [
        at_least(mine, 900),
        (mine.two_sided >= 0.8, f"Expected quotes on both sides in at least 80% of all steps, got {mine.two_sided:.0%}"),
    ])
    cx.log.success(f"✓ You made money, and quoted on both sides in {mine.two_sided:.0%} of all steps")


def test_sk1(cx):
    mine, fixed = play(cx, VOLATILE, 30)
    require(cx, mine, [
        at_least(mine, 900),
        (mine.stdev <= fixed.stdev / 2, f"Expected at most half the risk of fixed quotes ({money(fixed.stdev / 2)}), got {money(mine.stdev)}"),
    ])
    cx.log.success(f"✓ You cut the risk by {1 - mine.stdev / fixed.stdev:.0%}, and stayed within the position limit")


# ---------------------------------------------------------------- models with exact answers


def test_as2(cx):
    p = cx.player("model")
    for _ in range(40):
        m = {"mid": cx.rng.randint(10000, 40000) / 2, "position": cx.rng.randint(-20, 20), "gamma": cx.rng.choice([0.001, 0.005, 0.01, 0.05, 0.1]),
             "sigma": cx.rng.randint(5, 40) / 10, "kappa": cx.rng.choice([0.05, 0.1, 0.2, 0.5]), "time_left": cx.rng.randint(0, 200)}
        risk = m["gamma"] * m["sigma"] ** 2 * m["time_left"]
        center = m["mid"] - m["position"] * risk
        half = risk / 2 + math.log(1 + m["gamma"] / m["kappa"]) / m["gamma"]
        expect(p, p.ask(m), {"reservation": center, "bid": center - half, "ask": center + half}, 0.01)
    cx.log.success("✓ 40 pairs of quotes match the model")


def test_vl3(cx):
    p = cx.player("volatility")
    for decay in (0.94, 0.8, cx.rng.randint(85, 98) / 100):
        expect(p, p.ask({"type": "start", "decay": decay}), {})
        price, var = 10000.0, None
        for i in range(60):
            if i:
                move = round(cx.rng.gauss(0, 2 if i < 30 else 9) * 2) / 2
                price += move
                var = move * move if var is None else decay * var + (1 - decay) * move * move
            expect(p, p.ask({"type": "price", "price": price}), {"volatility": None if var is None else math.sqrt(var)}, 0.001)
    cx.log.success("✓ The estimates are right, before and after the market got nervous")


def test_mo1(cx):
    p = cx.player("markout")
    prices, fills, price = {}, [], cx.rng.randint(5000, 15000)
    for t in range(150):
        price += cx.rng.randint(-6, 6)
        prices[t] = price
        expect(p, p.ask({"type": "price", "time": t, "price": price}), {})
        if cx.rng.random() < 0.4:
            side = cx.rng.choice(["buy", "sell"])
            at = price - (1 if side == "buy" else -1) * cx.rng.randint(1, 8)
            fills.append((t, side, at))
            expect(p, p.ask({"type": "fill", "time": t, "side": side, "price": at}), {})
        if t in (0, 1) or t % 15 == 0:
            for h in (0, 1, 5, 20):
                known = [(1 if s == "buy" else -1) * (prices[u + h] - q) for u, s, q in fills if u + h in prices]
                expect(p, p.ask({"type": "report", "horizon": h}), {"fills": len(known), "markout": statistics.mean(known) if known else None}, 0.001,
                       why=f" (time {t}, horizon {h})")
    cx.log.success(f"✓ Markouts of {len(fills)} fills are right at every horizon")


def test_gm2(cx):
    p = cx.player("informed")
    for i in range(8):
        low = cx.rng.randint(80, 120) * 100
        high, mu, prob = low + cx.rng.randint(2, 20) * 100, cx.rng.choice([0, 0.1, 0.2, 0.3, 0.5, 0.8]), cx.rng.choice([0.5, 0.5, 0.3, 0.8])
        if i == 0:
            mu, prob = 0.2, 0.5

        def want():
            good, bad = (1 + mu) / 2, (1 - mu) / 2  # chance of a buy when the value is high, and when it's low
            up = prob * good / (prob * good + (1 - prob) * bad)
            down = prob * bad / (prob * bad + (1 - prob) * good)
            return up, down, {"probability": prob, "bid": low + down * (high - low), "ask": low + up * (high - low)}

        msg = {"type": "start", "high": high, "low": low, "probability": prob, "informed": mu}
        truth = cx.rng.random() < prob
        up, down, w = want()
        expect(p, p.ask(msg), w, 0.01)
        for _ in range(12):
            chance = (1 + mu) / 2 if truth else (1 - mu) / 2
            side = "buy" if cx.rng.random() < chance else "sell"
            prob = up if side == "buy" else down
            up, down, w = want()
            expect(p, p.ask({"type": "trade", "side": side}), w, 0.01)
    cx.log.success("✓ Your quotes break even against informed traders, trade after trade")


def test_mp3(cx):
    p = cx.player("book")
    book_updates(cx, p, 3, True)
    cx.log.success("✓ The microprice is right")
    mine, _ = play(cx, COARSE, 25)
    require(cx, mine, [at_least(mine, 400)])
    cx.log.success("✓ You made money in a market with a wide spread")


def test_tx4(cx):
    mine, _ = play(cx, TOXIC, 30)
    cx.log.plain(f"Trades with informed traders: {mine.average('informed_trades'):.0f} of {mine.average('trades'):.0f} per market")
    require(cx, mine, [at_least(mine, 800)])
    cx.log.success("✓ You made money, even with informed traders around")


# ---------------------------------------------------------------- market rules


def test_fe1(cx):
    p = cx.player("quote")
    quote_cases(cx, p, True)
    cx.log.success("✓ 60 pairs of quotes cover their fees")
    mine, _ = play(cx, FEES, 30)
    require(cx, mine, [at_least(mine, 160)])
    cx.log.success("✓ You made money after fees")


def test_qu2(cx):
    p = cx.player("queue")
    for _ in range(12):
        expect(p, p.ask({"type": "start"}), {})
        queue, mine, filled, next_id, total = [], None, 0, 1, 0  # queue: [id, size]

        def want():
            if mine is None or not any(o[0] == mine for o in queue):
                return {"ahead": None, "remaining": 0, "filled": filled}
            i = next(i for i, o in enumerate(queue) if o[0] == mine)
            return {"ahead": sum(o[1] for o in queue[:i]), "remaining": queue[i][1], "filled": filled}

        place = cx.rng.randint(3, 8)
        for step in range(40):
            roll = cx.rng.random()
            if step == place:
                size = cx.rng.randint(2, 6) * 10
                mine = next_id
                next_id += 1
                queue.append([mine, size])
                msg = {"type": "add", "id": mine, "size": size, "mine": True}
            elif not queue or roll < 0.45:
                size = cx.rng.randint(1, 9) * 10
                queue.append([next_id, size])
                msg = {"type": "add", "id": next_id, "size": size, "mine": False}
                next_id += 1
            elif roll < 0.6:
                o = cx.rng.choice([o for o in queue if o[0] != mine] or [None])
                if o is None:
                    continue
                queue.remove(o)
                msg = {"type": "cancel", "id": o[0]}
            elif roll < 0.8:
                o = cx.rng.choice(queue)
                size = max(1, o[1] + cx.rng.choice([-9, -5, 7, 20]))
                if size > o[1]:
                    queue.remove(o)
                    queue.append(o)
                o[1] = size
                msg = {"type": "change", "id": o[0], "size": size}
            else:
                left = size = min(sum(o[1] for o in queue), cx.rng.randint(1, 60))
                msg = {"type": "trade", "size": size}
                while left:
                    take = min(left, queue[0][1])
                    if queue[0][0] == mine:
                        filled += take
                    queue[0][1] -= take
                    left -= take
                    if queue[0][1] == 0:
                        queue.pop(0)
            expect(p, p.ask(msg), want())
            total += 1
    cx.log.success("✓ You always knew your place in the queue")


def test_nw3(cx):
    mine, _ = play(cx, NEWS, 30)
    require(cx, mine, [at_least(mine, 800)])
    cx.log.success("✓ You made money in spite of the news")


def test_hg4(cx):
    p = cx.player("hedge-ratio")
    for _ in range(12):
        beta, n = cx.rng.uniform(-2, 2.5), cx.rng.randint(20, 80)
        stock, future = [10000.0], [4000.0]
        for _ in range(n):
            f = round(cx.rng.gauss(0.5, 4), 1)
            future.append(round(future[-1] + f, 1))
            stock.append(round(stock[-1] + beta * f + cx.rng.gauss(0, 2), 1))
        df = [b - a for a, b in zip(future, future[1:])]
        ds = [b - a for a, b in zip(stock, stock[1:])]
        mf, ms = statistics.mean(df), statistics.mean(ds)
        ratio = sum((x - mf) * (y - ms) for x, y in zip(df, ds)) / sum((x - mf) ** 2 for x in df)
        expect(p, p.ask({"stock": stock, "future": future}), {"ratio": ratio}, 0.001)
    cx.log.success("✓ 12 hedge ratios are right")
    mine, _ = play(cx, HEDGE, 30)
    without = statistics.stdev(mine.unhedged)
    cx.log.plain(f"Your risk without the futures would have been {money(without)}")
    require(cx, mine, [
        at_least(mine, 500),
        (mine.stdev <= 0.65 * without, f"Expected the futures to remove at least 35% of your risk, but they changed it from {money(without)} to {money(mine.stdev)}"),
    ])
    cx.log.success(f"✓ The futures removed {1 - mine.stdev / without:.0%} of your risk")


RIVALS = [("Fixed", lambda: Naive(half=9)), ("Leaning", lambda: Skewed(half=9)), ("Cautious", lambda: Skewed(half=12, skew=2))]


def test_cp5(cx):
    p = cx.player("trade")
    cx.log.info(f"Running 30 markets of {FINAL.steps} steps, against {len(RIVALS)} other market makers")
    mine = run_markets(cx, p, FINAL, 30, [make for _, make in RIVALS])
    others = [(name, Result(mine.sessions, i + 1)) for i, (name, _) in enumerate(RIVALS)]
    report(cx, [("You", mine)] + others)
    better = [name for name, r in others if r.mean >= mine.mean]
    require(cx, mine, [
        at_least(mine, 700),
        (not better, f"Expected you to earn more than every other market maker, but you're behind: {', '.join(better)}"),
    ])
    cx.log.success("✓ You won the competition!")


STAGES = {name[5:]: f for name, f in list(globals().items()) if name.startswith("test_")}


def main():
    repo = os.environ.get("CODECRAFTERS_REPOSITORY_DIR")
    cases = json.loads(os.environ.get("CODECRAFTERS_TEST_CASES_JSON", "[]"))
    if not repo or not cases:
        print("CODECRAFTERS_REPOSITORY_DIR and CODECRAFTERS_TEST_CASES_JSON must be set", file=sys.stderr)
        return 1
    seed = os.environ.get("OPENCRAFTERS_SEED")
    rng = random.Random(int(seed) if seed else None)
    for i, case in enumerate(cases):
        if i:
            print(flush=True)
        log = Logger(case["tester_log_prefix"])
        log.info(f"Running tests for {case['title']}")
        test = STAGES.get(case["slug"])
        if test is None:
            log.error(f'This tester doesn\'t know about stage "{case["slug"]}"')
            log.error("Test failed")
            return 1
        cx = Ctx(log, repo, rng)
        try:
            test(cx)
        except TestFailed as e:
            first, *rest = str(e).split("\n")
            log.error(first)
            for line in rest:
                (log.plain if line.startswith(("  ", "The last messages")) else log.error)(line)
            log.error("Test failed")
            return 1
        finally:
            cx.close()
        log.success("Test passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
