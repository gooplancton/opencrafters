# Icarus Verilog 12 (simulation), Verilator 5 (linting) and Python 3 (the tester).
FROM ubuntu:24.04
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends iverilog verilator python3 \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
