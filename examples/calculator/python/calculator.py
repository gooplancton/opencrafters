#!/usr/bin/env python3

import os

def main():
    line = input()
    try:
        num = float(line.strip())
        print(num)
    except:
        os._exit(1)

if __name__ == "__main__":
    main()

