FROM oven/bun:1.3-alpine

# The tester is written in Python 3 (standard library only).
RUN apk add --no-cache python3

WORKDIR /app
COPY . /app
