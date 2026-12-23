FROM python:3.13-slim

# NumPy is for the model, and g++ for the GPU extensions.
RUN apt-get update && apt-get install -y --no-install-recommends g++ && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir numpy

WORKDIR /app
COPY . /app
