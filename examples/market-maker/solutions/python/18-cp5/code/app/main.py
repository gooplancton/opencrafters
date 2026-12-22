"""Reference solution for every stage of "Build your own market maker"."""

import json
import math
import sys


def sign(side):
    return 1 if side == "buy" else -1


def microprice(bid, bid_size, ask, ask_size):
    return (bid * ask_size + ask * bid_size) / (bid_size + ask_size)


# ---- Stages 1, 2 and mp3: the order book


class Book:
    def __init__(self):
        self.sides = {"bid": {}, "ask": {}}

    def handle(self, m):
        if m["type"] == "snapshot":
            self.sides = {"bid": dict(m["bids"]), "ask": dict(m["asks"])}
        elif m["size"]:
            self.sides[m["side"]][m["price"]] = m["size"]
        else:
            self.sides[m["side"]].pop(m["price"], None)
        bids, asks = self.sides["bid"], self.sides["ask"]
        bid, ask = max(bids, default=None), min(asks, default=None)
        if bid is None or ask is None:
            return {"bid": bid, "ask": ask, "mid": None, "spread": None, "microprice": None}
        return {"bid": bid, "ask": ask, "mid": (bid + ask) / 2, "spread": ask - bid,
                "microprice": microprice(bid, bids[bid], ask, asks[ask])}


# ---- Stages 3 and fe1: quotes


def quote_around(center, distance, tick):
    return math.floor((center - distance) / tick) * tick, math.ceil((center + distance) / tick) * tick


class Quote:
    def handle(self, m):
        bid, ask = quote_around(m["fair"], m["half_spread"] + m.get("fee", 0), m["tick"])
        return {"bid": bid, "ask": ask}


# ---- Stages 4 and 5: accounting


class Accounting:
    def __init__(self):
        self.position, self.cash, self.price, self.spread, self.inventory = 0, 0, None, 0, 0

    def handle(self, m):
        if m["type"] == "price":
            if self.price is not None:
                self.inventory += self.position * (m["price"] - self.price)
            self.price = m["price"]
        else:
            change = sign(m["side"]) * m["size"]
            self.position += change
            self.cash -= change * m["price"]
            self.spread += change * (self.price - m["price"])
        return {"position": self.position, "cash": self.cash, "pnl": self.cash + self.position * self.price,
                "spread_pnl": self.spread, "inventory_pnl": self.inventory}


# ---- Inventory risk


class Model:
    def handle(self, m):
        risk = m["gamma"] * m["sigma"] ** 2 * m["time_left"]
        reservation = m["mid"] - m["position"] * risk
        half = risk / 2 + math.log(1 + m["gamma"] / m["kappa"]) / m["gamma"]
        return {"reservation": reservation, "bid": reservation - half, "ask": reservation + half}


class Volatility:
    def __init__(self, decay=0.94):
        self.decay, self.price, self.variance = decay, None, None

    def update(self, price):
        if self.price is not None:
            square = (price - self.price) ** 2
            self.variance = square if self.variance is None else self.decay * self.variance + (1 - self.decay) * square
        self.price = price
        return None if self.variance is None else math.sqrt(self.variance)

    def handle(self, m):
        if m["type"] == "start":
            self.__init__(m["decay"])
            return {}
        return {"volatility": self.update(m["price"])}


# ---- Adverse selection


class Markout:
    def __init__(self):
        self.prices, self.fills = {}, []

    def handle(self, m):
        if m["type"] == "price":
            self.prices[m["time"]] = m["price"]
        elif m["type"] == "fill":
            self.fills.append(m)
        else:
            known = [sign(f["side"]) * (self.prices[f["time"] + m["horizon"]] - f["price"])
                     for f in self.fills if f["time"] + m["horizon"] in self.prices]
            return {"fills": len(known), "markout": sum(known) / len(known) if known else None}
        return {}


class Informed:
    def after(self, side):
        """The probability of the high value after a trade."""
        right, wrong = (1 + self.informed) / 2, (1 - self.informed) / 2
        if side == "sell":
            right, wrong = wrong, right
        high, low = self.probability * right, (1 - self.probability) * wrong
        return high / (high + low)

    def handle(self, m):
        if m["type"] == "start":
            self.high, self.low, self.probability, self.informed = m["high"], m["low"], m["probability"], m["informed"]
        else:
            self.probability = self.after(m["side"])
        value = lambda p: self.low + p * (self.high - self.low)  # noqa: E731
        return {"probability": self.probability, "bid": value(self.after("sell")), "ask": value(self.after("buy"))}


# ---- Market rules


class Queue:
    def handle(self, m):
        kind = m["type"]
        if kind == "start":
            self.orders, self.mine, self.filled = {}, None, 0  # dicts keep the insertion order
        elif kind == "add":
            self.orders[m["id"]] = m["size"]
            if m["mine"]:
                self.mine = m["id"]
        elif kind == "cancel":
            del self.orders[m["id"]]
        elif kind == "change":
            if m["size"] > self.orders[m["id"]]:
                del self.orders[m["id"]]
            self.orders[m["id"]] = m["size"]
        else:
            left = m["size"]
            while left:
                first = next(iter(self.orders))
                take = min(left, self.orders[first])
                left -= take
                self.orders[first] -= take
                if first == self.mine:
                    self.filled += take
                if not self.orders[first]:
                    del self.orders[first]
        if self.mine not in self.orders:
            return {"ahead": None, "remaining": 0, "filled": self.filled}
        ahead = 0
        for order, size in self.orders.items():
            if order == self.mine:
                return {"ahead": ahead, "remaining": size, "filled": self.filled}
            ahead += size


def hedge_ratio(stock, future):
    ds = [b - a for a, b in zip(stock, stock[1:])]
    df = [b - a for a, b in zip(future, future[1:])]
    ms, mf = sum(ds) / len(ds), sum(df) / len(df)
    variance = sum((f - mf) ** 2 for f in df)
    return sum((s - ms) * (f - mf) for s, f in zip(ds, df)) / variance if variance else 0


class HedgeRatio:
    def handle(self, m):
        return {"ratio": hedge_ratio(m["stock"], m["future"])}


# ---- The market maker


class Trader:
    SKEW = 1.0        # cents per lot of inventory
    FLOW_DECAY = 0.85
    ONE_SIDED = 0.5   # stop trading against flow that's more one-sided than this

    def start(self, m):
        self.config = m
        self.position, self.flow, self.hedge = 0, 0.0, 0
        self.stock, self.future = [], []

    def handle(self, m):
        if m["type"] == "start":
            self.start(m)
            return {}
        self.position += sum(sign(f["side"]) for f in m["fills"])
        fair = microprice(m["bid"], m["bid_size"], m["ask"], m["ask_size"])

        # Buyers and sellers normally balance out. When they don't, somebody knows something.
        net = sum(sign(side) for side in m["trades"])
        self.flow = self.FLOW_DECAY * self.flow + (1 - self.FLOW_DECAY) * net

        exposed = self.position  # what the hedge doesn't cover
        reply = {}
        if "future" in m:
            self.stock.append(fair)
            self.future.append(m["future"])
            if len(self.stock) > 20:
                ratio = hedge_ratio(self.stock[-150:], self.future[-150:])
                target = -round(ratio * self.position)
                if abs(target - self.hedge) >= 2:  # small changes aren't worth the cost
                    self.hedge = target
                exposed = self.position * 0.5
            reply["hedge"] = self.hedge

        center = fair - self.SKEW * exposed
        half = 0.65 / self.config["kappa"] + self.config["fee"]
        bid, ask = quote_around(center, half, self.config["tick"])
        limit = self.config["limit"] - 5  # several traders can arrive in one step
        if self.position >= limit or self.flow < -self.ONE_SIDED:
            bid = None
        if self.position <= -limit or self.flow > self.ONE_SIDED:
            ask = None
        if m.get("news_in") == 0:
            bid = ask = None
        return {"bid": bid, "ask": ask, **reply}


COMMANDS = {
    "book": Book, "quote": Quote, "pnl": Accounting, "attribution": Accounting, "model": Model, "volatility": Volatility,
    "markout": Markout, "informed": Informed, "queue": Queue, "hedge-ratio": HedgeRatio, "trade": Trader,
}


def main():
    program = COMMANDS[sys.argv[1]]()
    for line in sys.stdin:
        print(json.dumps(program.handle(json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
