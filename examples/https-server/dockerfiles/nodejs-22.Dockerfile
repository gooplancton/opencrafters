FROM node:22-alpine

# The tester is written in Python 3 (standard library only), and uses curl in the last stage.
RUN apk add --no-cache python3 curl

WORKDIR /app
COPY . /app
