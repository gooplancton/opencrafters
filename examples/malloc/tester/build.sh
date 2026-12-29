#!/bin/sh
# Builds the driver: the program that the tester runs with the player's allocator.
# -fno-builtin: every malloc in the source must really happen.
set -e
cd "$(dirname "$0")"
mkdir -p target
if [ target/driver -nt driver.c ] && [ target/driver -nt sim.h ] && [ target/driver -nt harness.h ] && [ target/driver -nt maps.h ] && [ target/driver -nt replay.h ]; then exit 0; fi
gcc -std=gnu11 -O2 -Wall -Wextra -fno-builtin -pthread -Wl,-z,now -o target/driver.$$ driver.c -ldl
mv target/driver.$$ target/driver
