"""The simulated market.

A market is generated completely before anybody quotes: the path of the true
value, and for every step the traders who will show up and the worst price each
of them accepts. So the same market can be replayed against the player's
program and against the tester's own strategies, and the comparison is fair.

Prices are in cents. Quotes are integers, the true value isn't.
"""

import math
from dataclasses import dataclass, field


@dataclass
class Params:
    steps: int = 400
    sigma: float = 2.0      # volatility: standard deviation of a price move
    kappa: float = 0.1      # willingness to pay falls off as exp(-kappa * distance)
    rate: float = 0.5       # chance of an ordinary buyer (and of a seller) per step
    grid: int = 2           # spread of the main exchange
    fee: float = 0          # per lot traded (negative: a rebate)
    tick: int = 1           # quotes must be multiples of this
    limit: int = 1000       # largest allowed position
    informed: float = 0     # chance per step that an informed episode starts
    news_every: int = 0     # average number of steps between announcements
    news_size: float = 0    # standard deviation of the move
    hedge: bool = False     # a future is available
    hedge_cost: float = 0
    bias: float = 0         # how one-sided the ordinary flow is, for long stretches


@dataclass
class Market:
    params: Params
    value: list = field(default_factory=list)      # true value at the start of each step (steps + 1)
    arrivals: list = field(default_factory=list)   # per step: [(taker side, reservation price, informed)]
    news: list = field(default_factory=list)       # steps in which an announcement comes out
    future: list = field(default_factory=list)     # price of the future at each step
    episode: list = field(default_factory=list)    # per step: direction of the informed traders, or 0

    def book(self, t):
        """Best bid and ask of the main exchange. The sizes lean toward the true value."""
        g, v = self.params.grid, self.value[t]
        bid = math.floor(v / g) * g
        share = min(0.97, max(0.03, (v - bid) / g))
        depth = 200
        return bid, bid + g, max(1, round(depth * share)), max(1, round(depth * (1 - share)))

    def mid(self, t):
        bid, ask, _, _ = self.book(t)
        return (bid + ask) / 2


def generate(p, rng):
    m = Market(p)
    v = 10000 + rng.uniform(-500, 500)
    if p.news_every:
        t = rng.randint(p.news_every // 2, p.news_every)
        while t < p.steps - 5:
            m.news.append(t)
            t += rng.randint(p.news_every * 2 // 3, p.news_every * 4 // 3)
    news = set(m.news)
    direction, left, calm = 0, 0, 0
    future, bias, hot = v * 1.0, p.bias * rng.choice([-1, 1]), 0
    for t in range(p.steps):
        m.value.append(v)
        m.future.append(round(future, 1))
        if left == 0:
            if direction:
                direction, calm = 0, 25
            elif calm:
                calm -= 1
            elif rng.random() < p.informed:
                direction, left = rng.choice([-1, 1]), rng.randint(25, 45)
        else:
            left -= 1
        if left == 0:
            direction = 0 if calm else direction
        m.episode.append(direction)
        hot = max(0, hot - 1)
        move = rng.gauss(0, p.sigma * (3 if hot else 1))
        if direction:
            move += direction * 1.5 * p.sigma
        if t in news:
            move += rng.choice([-1, 1]) * (p.news_size * rng.uniform(0.6, 1.4))
            hot = 15
        after = v + move
        crowd = []
        for side, lean in (("buy", 1), ("sell", -1)):
            if rng.random() < p.rate * (1 + lean * bias):
                crowd.append((side, v + lean * rng.expovariate(p.kappa), False))
        if p.bias and rng.random() < 0.01:
            bias = -bias
        if direction and rng.random() < 0.85:
            # They know where the price is going: worth it up to the value a few steps ahead.
            crowd.append(("buy" if direction > 0 else "sell", v + direction * 1.5 * p.sigma * min(left, 12), True))
        if t in news:
            crowd += [("buy" if after > v else "sell", after, True)] * 3
        rng.shuffle(crowd)
        m.arrivals.append(crowd)
        if p.hedge:
            future += (after - v) * 0.5 + rng.gauss(0, p.sigma * 0.12)
        v = after
    m.value.append(v)
    m.future.append(round(future, 1))
    return m


@dataclass
class Account:
    cash: float = 0
    position: int = 0
    trades: int = 0
    spread_pnl: float = 0
    fees: float = 0
    hedge_cash: float = 0
    hedge: int = 0
    max_position: int = 0
    informed_trades: int = 0
    curve: list = field(default_factory=list)

    def trade(self, side, price, value, fee, informed=False):
        sign = 1 if side == "buy" else -1
        self.position += sign
        self.cash -= sign * price + fee
        self.fees += fee
        self.spread_pnl += sign * (value - price)
        self.trades += 1
        self.informed_trades += informed
        self.max_position = max(self.max_position, abs(self.position))

    def set_hedge(self, target, price, cost):
        change = target - self.hedge
        self.hedge_cash -= change * price + abs(change) * cost
        self.hedge = target


class Session:
    """One market with one or more market makers in it.

    step() takes everybody's quotes for the current step, as (bid, ask) with
    None for no quote, and returns the fills of each: [(side, price)]."""

    def __init__(self, market, makers=1, rng=None):
        self.m, self.t, self.rng = market, 0, rng
        self.accounts = [Account() for _ in range(makers)]
        self.fills = [[] for _ in range(makers)]
        self.trades = []

    def start_message(self, name):
        p = self.m.params
        msg = {"type": "start", "market": name, "steps": p.steps, "kappa": p.kappa, "tick": p.tick,
               "fee": p.fee, "limit": p.limit}
        if p.hedge:
            msg["hedge_cost"] = p.hedge_cost
        return msg

    def tick_message(self, maker=0):
        bid, ask, bid_size, ask_size = self.m.book(self.t)
        msg = {"type": "tick", "time": self.t, "bid": bid, "ask": ask, "bid_size": bid_size, "ask_size": ask_size,
               "fills": [{"side": s, "price": p} for s, p in self.fills[maker]],
               "trades": list(self.trades)}
        if self.m.params.news_every:
            nxt = next((n for n in self.m.news if n >= self.t), None)
            msg["news_in"] = nxt - self.t if nxt is not None and nxt - self.t <= 10 else None
        if self.m.params.hedge:
            msg["future"] = self.m.future[self.t]
        return msg

    def step(self, quotes, hedges=None):
        p, t, v = self.m.params, self.t, self.m.value[self.t]
        self.fills = [[] for _ in quotes]
        self.trades = []
        if hedges:
            for a, h in zip(self.accounts, hedges):
                if h is not None:
                    a.set_hedge(h, self.m.future[t], p.hedge_cost)
        for side, reservation, informed in self.m.arrivals[t]:
            self.trades.append(side)
            k = 1 if side == "buy" else 0
            offers = [(q[k], i) for i, q in enumerate(quotes) if q[k] is not None]
            if not offers:
                continue
            best = min(offers)[0] if k else max(offers)[0]
            if (best > reservation) if k else (best < reservation):
                continue
            winners = [i for price, i in offers if price == best]
            i = winners[0] if len(winners) == 1 else self.rng.choice(winners)
            mine = "sell" if k else "buy"
            self.fills[i].append((mine, best))
            self.accounts[i].trade(mine, best, v, p.fee, informed)
        self.t += 1
        for a in self.accounts:
            a.curve.append(self.profit(a))

    def profit(self, a, hedged=True):
        total = a.cash + a.position * self.m.value[self.t]
        if hedged:
            total += a.hedge_cash + a.hedge * self.m.future[self.t]
        return total
