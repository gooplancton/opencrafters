#!/bin/sh
#
# This script is used to run your program on OpenCrafters
#
# This runs after .codecrafters/compile.sh
#
# Learn more: https://github.com/gooplancton/opencrafters#program-interface

set -e # Exit on failure

exec "${OPENCRAFTERS_CACHE_DIR:-/tmp}/opencrafters-build-https-server-rust/release/opencrafters-https-server" "$@"
