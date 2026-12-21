VERSION ?= $(shell git describe --tags --always --dirty 2>/dev/null || echo dev)

build:
	go build -ldflags "-X main.version=$(VERSION)" -o opencrafters ./cmd/

# Installs every course in examples/ (as links, so edits show up live):
# `opencrafters serve` then loads them from anywhere.
install-examples: build
	@for dir in examples/*/; do \
		[ -f "$$dir/course-definition.yml" ] && ./opencrafters course add "$$dir" || exit 1; \
	done

clean:
	rm -f opencrafters

.PHONY: build install-examples clean
