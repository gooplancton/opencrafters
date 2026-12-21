#!/bin/sh
#
# This script is used to run your program on OpenCrafters
#
# This runs after .codecrafters/compile.sh
#
# Learn more: https://github.com/gooplancton/opencrafters#program-interface

set -e # Exit on failure

exec python3 -u "$(dirname "$0")/app/main.py" "$@"
