#!/bin/bash

GREEN='\033[0;32m'
RED='\033[0;31m'
NC='\033[0m'

passed=0
failed=0

test_case() {
  local description="$1"
  local input="$2"
  local expected_exit="$3"
  local expected_contains="$4"

  output=$(printf '%s\n' "$input" | $PROGRAM 2>&1)
  got_exit=$?

  if [ $got_exit -ne $expected_exit ]; then
    echo -e "  ${RED}FAILED${NC} $description"
    echo "    expected exit $expected_exit, got $got_exit"
    ((failed++)); return
  fi

  if [ -n "$expected_contains" ] && [[ "$output" != *"$expected_contains"* ]]; then
    echo -e "  ${RED}FAILED${NC} $description"
    echo "    expected output to contain '$expected_contains', got '$output'"
    ((failed++)); return
  fi

  echo -e "  ${GREEN}PASSED${NC} $description"
  ((passed++))
}

echo "========================================="
echo " Parentheses"
echo "========================================="

echo "Regression — no parentheses"
test_case "2 + 3 * 4 = 14"  "2 + 3 * 4"  0 "14"
test_case "10 - 6 / 2 = 7"  "10 - 6 / 2" 0 "7"

echo "Simple grouping"
test_case "(2 + 3) * 4 = 20"         "(2 + 3) * 4"         0 "20"
test_case "10 / (2 + 3) = 2"         "10 / (2 + 3)"         0 "2"
test_case "(10 - 4) / (1 + 2) = 2"   "(10 - 4) / (1 + 2)"   0 "2"
test_case "2 * (3 + 4) = 14"         "2 * (3 + 4)"           0 "14"

echo "Nested parentheses"
test_case "(2 + (3 * 4)) = 14"        "(2 + (3 * 4))"        0 "14"
test_case "((2 + 3) * (4 - 1)) = 15" "((2 + 3) * (4 - 1))"  0 "15"
test_case "2 * (3 + (4 * 5)) = 46"   "2 * (3 + (4 * 5))"    0 "46"

echo "Redundant parentheses"
test_case "(7) = 7"          "(7)"          0 "7"
test_case "((3 + 4)) = 7"   "((3 + 4))"    0 "7"

echo "Error cases — mismatched parentheses"
test_case "unclosed ("           "( 2 + 3"        1 ""
test_case "extra close )"        "2 + 3 )"        1 ""
test_case "empty parentheses"    "2 * ( )"        1 ""
test_case "mismatched nesting"   "( 2 + ( 3 )"    1 ""

echo "========================================="
echo -e " Results: ${GREEN}$passed passed${NC}, ${RED}$failed failed${NC}"
echo "========================================="

[ $failed -eq 0 ]
