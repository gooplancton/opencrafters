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
echo " Basic arithmetic"
echo "========================================="

echo "Addition"
test_case "3 + 4 = 7"        "3 + 4"    0 "7"
test_case "0 + 0 = 0"        "0 + 0"    0 "0"
test_case "-5 + 3 = -2"      "-5 + 3"   0 "-2"
test_case "1.5 + 2.5 = 4"    "1.5 + 2.5" 0 "4"
test_case "100 + 200 = 300"  "100 + 200" 0 "300"

echo "Subtraction"
test_case "10 - 3 = 7"       "10 - 3"   0 "7"
test_case "0 - 5 = -5"       "0 - 5"    0 "-5"
test_case "3.5 - 1.5 = 2"    "3.5 - 1.5" 0 "2"

echo "Multiplication"
test_case "3 * 4 = 12"       "3 * 4"    0 "12"
test_case "-3 * 4 = -12"     "-3 * 4"   0 "-12"
test_case "0 * 99 = 0"       "0 * 99"   0 "0"
test_case "2.5 * 4 = 10"     "2.5 * 4"  0 "10"

echo "Division"
test_case "10 / 2 = 5"       "10 / 2"   0 "5"
test_case "7 / 2 = 3.5"      "7 / 2"    0 "3.5"
test_case "-6 / 3 = -2"      "-6 / 3"   0 "-2"
test_case "1 / 4 = 0.25"     "1 / 4"    0 "0.25"

echo "Error cases"
test_case "division by zero fails"    "10 / 0"   1 ""
test_case "missing right operand"     "3 +"      1 ""
test_case "missing left operand"      "+ 4"      1 ""
test_case "unknown operator"          "3 % 4"    1 ""
test_case "non-numeric left operand"  "abc + 1"  1 ""
test_case "non-numeric right operand" "1 + xyz"  1 ""
test_case "empty input"               ""         1 ""

echo "========================================="
echo -e " Results: ${GREEN}$passed passed${NC}, ${RED}$failed failed${NC}"
echo "========================================="

[ $failed -eq 0 ]
