import sys


def main():
    line = sys.stdin.readline().strip()

    # You can use print statements as follows for debugging, they'll be visible when running tests.
    print("Logs from your program will appear here!", file=sys.stderr)

    # Uncomment the code below to pass the first stage
    # try:
    #     number = float(line)
    # except ValueError:
    #     sys.exit(1)
    # print(number)


if __name__ == "__main__":
    main()
