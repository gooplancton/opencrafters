FROM rust:1.88-alpine

WORKDIR /app
COPY . /app
RUN cargo build --release
