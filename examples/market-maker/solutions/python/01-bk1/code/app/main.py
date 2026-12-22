import json
import sys


def book(message):
    bid = max(price for price, size in message["bids"])
    ask = min(price for price, size in message["asks"])
    return {"bid": bid, "ask": ask, "mid": (bid + ask) / 2, "spread": ask - bid}
    return {}


COMMANDS = {
    "book": book,
}


def main():
    command = COMMANDS[sys.argv[1]]
    # The tester sends one JSON message per line, and waits for one line in return.
    for line in sys.stdin:
        reply = command(json.loads(line))
        print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    main()
