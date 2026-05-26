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
echo " Unary minus"
echo "========================================="

echo "Regression — no unary minus"
test_case "(2 + 3) * 4 = 20"  "(2 + 3) * 4"  0 "20"
test_case "2 + 3 * 4 = 14"    "2 + 3 * 4"    0 "14"

echo "Unary minus at the start of expression"
test_case "-3 = -3"         "-3"           0 "-3"
test_case "-3 + 5 = 2"      "-3 + 5"       0 "2"
test_case "-3 * 4 = -12"    "-3 * 4"       0 "-12"
test_case "-0 = 0"          "-0"           0 "0"

echo "Unary minus after a binary operator"
test_case "5 + -2 = 3"      "5 + -2"       0 "3"
test_case "4 * -2 = -8"     "4 * -2"       0 "-8"
test_case "10 / -2 = -5"    "10 / -2"      0 "-5"
test_case "3 - -2 = 5"      "3 - -2"       0 "5"

echo "Unary minus inside parentheses"
test_case "(-3 + 5) = 2"           "(-3 + 5)"            0 "2"
test_case "-(2 + 3) = -5"          "-(2 + 3)"             0 "-5"
test_case "2 * -(3 + 1) = -8"      "2 * -(3 + 1)"         0 "-8"
test_case "-(-(4)) = 4"            "-(-(4))"              0 "4"

echo "Error cases"
test_case "double minus without grouping" "1 - - 2"   1 ""
test_case "bare minus"                    "-"          1 ""
test_case "minus with no operand"         "3 + -"     1 ""

echo "========================================="
echo -e " Results: ${GREEN}$passed passed${NC}, ${RED}$failed failed${NC}"
echo "========================================="

[ $failed -eq 0 ]
