# Icarus Verilog 12 and Verilator 5 (simulation, linting) and Python 3 (the tester).
FROM ubuntu:24.04
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends iverilog verilator g++ make python3 \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
