VERSION ?= $(shell git describe --tags --always --dirty 2>/dev/null || echo dev)

build:
	go build -ldflags "-X main.version=$(VERSION)" -o opencrafters ./cmd/

clean:
	rm -f opencrafters

.PHONY: build clean
