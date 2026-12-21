import sys


def main():
    line = sys.stdin.readline().strip()

    try:
        number = float(line)
    except ValueError:
        sys.exit(1)
    print(number)


if __name__ == "__main__":
    main()
