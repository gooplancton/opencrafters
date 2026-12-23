FROM rust:1.88-slim

# The tester is written in Python 3 with NumPy. g++ is for the GPU extensions.
RUN apt-get update && apt-get install -y --no-install-recommends g++ python3 python3-numpy && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY . /app
RUN cargo build --release
