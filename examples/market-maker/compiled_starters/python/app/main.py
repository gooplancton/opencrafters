import json
import sys


def book(message):
    # You can use print statements as follows for debugging, they'll be visible when running tests.
    print("Logs from your program will appear here!", file=sys.stderr)

    # Uncomment the code below to pass the first stage
    # bid = max(price for price, size in message["bids"])
    # ask = min(price for price, size in message["asks"])
    # return {"bid": bid, "ask": ask, "mid": (bid + ask) / 2, "spread": ask - bid}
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
