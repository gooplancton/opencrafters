FROM rust:1.100-slim-bookworm

# Download dependencies once, when the image is built, so test runs don't
# need the network. The image is rebuilt when Cargo.toml or Cargo.lock change.
WORKDIR /opt/deps
COPY Cargo.toml Cargo.lock ./
RUN mkdir src && echo 'fn main() {}' > src/main.rs && cargo fetch && rm -rf src
WORKDIR /app
