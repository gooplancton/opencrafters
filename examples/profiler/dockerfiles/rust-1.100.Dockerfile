# Rust (its image has GCC too, which the tester needs), plus Python 3 for the tester.
FROM rust:1.100-slim-bookworm
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends python3 \
 && rm -rf /var/lib/apt/lists/*

# Download dependencies once, when the image is built, so test runs don't
# need the network. The image is rebuilt when Cargo.toml or Cargo.lock change.
WORKDIR /opt/deps
COPY Cargo.toml Cargo.lock ./
RUN mkdir src && echo "fn main() {}" > src/main.rs && cargo fetch && rm -rf src
WORKDIR /app
