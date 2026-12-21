#!/bin/sh
#
# This script is used to compile your program on OpenCrafters
#
# This runs before .codecrafters/run.sh
#
# Learn more: https://github.com/gooplancton/opencrafters#program-interface

set -e # Exit on failure

go build -o /tmp/opencrafters-build-calculator-go app/*.go
