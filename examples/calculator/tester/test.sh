#!/usr/bin/env bash
#
# Tester for the calculator course.
#
# It follows the CodeCrafters tester protocol, so it works with OpenCrafters
# and with course-sdk alike:
#
#   CODECRAFTERS_REPOSITORY_DIR   the code under test (contains your_program.sh)
#   CODECRAFTERS_TEST_CASES_JSON  [{"slug", "tester_log_prefix", "title"}, ...]
#   TESTER_DIR                    this directory
#
# Each stage's test cases live in stages/<slug>.sh and define a function
# named test_<slug>. Exit status is 0 only if every test case passed.

set -u
TESTER_DIR="${TESTER_DIR:-$(cd "$(dirname "$0")" && pwd)}"
. "$TESTER_DIR/lib.sh"

run_test_cases
