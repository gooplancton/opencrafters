# The Spade compiler, built from source, plus Icarus Verilog, Verilator (simulation) and
# Python 3 (the tester). Tests call the compiler directly instead of swim.
FROM rust:1.100-slim-bookworm AS spade
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/*
ARG SPADE_VERSION=v0.20.0
RUN git clone --depth 1 --branch "$SPADE_VERSION" https://codeberg.org/spade-lang/spade.git /src/spade \
 && cd /src/spade \
 && cargo build --release --package spade-lang \
 && cp target/release/spade /usr/local/bin/spade

FROM ubuntu:24.04
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends iverilog verilator g++ make python3 \
 && rm -rf /var/lib/apt/lists/*
COPY --from=spade /usr/local/bin/spade /usr/local/bin/spade
WORKDIR /app
