"""The tester's own market makers, used as yardsticks and as rivals."""

import math


class Naive:
    """A fixed distance around the mid price, whatever happens."""

    def __init__(self, half=None):
        self.half = half

    def start(self, msg):
        self.k, self.tick, self.fee = msg["kappa"], msg["tick"], msg["fee"]
        self.limit = msg["limit"]
        self.position = 0

    def quote(self, msg):
        for f in msg["fills"]:
            self.position += 1 if f["side"] == "buy" else -1
        mid = (msg["bid"] + msg["ask"]) / 2
        return self.around(mid, self.half or 1 / self.k)

    def around(self, fair, half):
        tick = self.tick
        bid, ask = math.floor((fair - half) / tick) * tick, math.ceil((fair + half) / tick) * tick
        room = self.limit - 3
        return (bid if self.position < room else None, ask if self.position > -room else None)


class Skewed(Naive):
    """Leans against its inventory."""

    def __init__(self, skew=1.0, half=None):
        super().__init__(half)
        self.skew = skew

    def quote(self, msg):
        super().quote(msg)
        mid = (msg["bid"] + msg["ask"]) / 2
        return self.around(mid - self.skew * self.position, self.half or 1 / self.k)
