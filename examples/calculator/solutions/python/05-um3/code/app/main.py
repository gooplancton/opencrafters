import re
import sys

NUMBER = re.compile(r"(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?")


class CalcError(Exception):
    pass


def tokenize(line):
    """Splits a line into ("num", value), ("op", "+-*/"), ("unary", "+-"), "(" and ")" tokens."""
    tokens, i = [], 0
    while i < len(line):
        c = line[i]
        if c.isspace():
            i += 1
            continue
        expects_operand = not tokens or tokens[-1] == "(" or tokens[-1][0] in ("op", "unary")
        if c in "+-" and expects_operand and i + 1 < len(line) and not line[i + 1].isspace():
            tokens.append(("unary", c))
            i += 1
        elif c in "+-*/":
            tokens.append(("op", c))
            i += 1
        elif c in "()":
            tokens.append(c)
            i += 1
        else:
            match = NUMBER.match(line, i)
            if not match:
                raise CalcError(f"unexpected character {c!r}")
            tokens.append(("num", float(match.group(0))))
            i = match.end()
    return tokens


class Parser:
    def __init__(self, tokens):
        self.tokens, self.pos = tokens, 0

    def peek(self):
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def take(self):
        token = self.peek()
        if token is None:
            raise CalcError("unexpected end of input")
        self.pos += 1
        return token

    def parse(self):
        value = self.expression()
        if self.peek() is not None:
            raise CalcError(f"unexpected token {self.peek()!r}")
        return value

    def expression(self):
        value = self.term()
        while self.peek() in (("op", "+"), ("op", "-")):
            op = self.take()[1]
            rhs = self.term()
            value = value + rhs if op == "+" else value - rhs
        return value

    def term(self):
        value = self.unary()
        while self.peek() in (("op", "*"), ("op", "/")):
            op = self.take()[1]
            rhs = self.unary()
            if op == "/" and rhs == 0:
                raise CalcError("division by zero")
            value = value * rhs if op == "*" else value / rhs
        return value

    def unary(self):
        token = self.peek()
        if token is not None and token[0] == "unary":
            self.take()
            value = self.unary()
            return -value if token[1] == "-" else value
        return self.primary()

    def primary(self):
        token = self.take()
        if token == "(":
            value = self.expression()
            if self.take() != ")":
                raise CalcError("expected )")
            return value
        if token[0] == "num":
            return token[1]
        raise CalcError(f"unexpected token {token!r}")


def format_number(value):
    if value == int(value) and abs(value) < 1e15:
        return str(int(value))
    return repr(value)


def main():
    line = sys.stdin.readline().strip()
    try:
        print(format_number(Parser(tokenize(line)).parse()))
    except (CalcError, OverflowError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
