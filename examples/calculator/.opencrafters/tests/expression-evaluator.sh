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
echo " Multi-operator expressions"
echo "========================================="

echo "Single operator (regression)"
test_case "3 + 4 = 7"   "3 + 4"   0 "7"
test_case "10 / 2 = 5"  "10 / 2"  0 "5"

echo "Same-precedence chains (left to right)"
test_case "1 + 2 + 3 = 6"         "1 + 2 + 3"         0 "6"
test_case "10 - 3 - 2 = 5"        "10 - 3 - 2"        0 "5"
test_case "2 * 3 * 4 = 24"        "2 * 3 * 4"         0 "24"
test_case "100 / 5 / 4 = 5"       "100 / 5 / 4"       0 "5"

echo "Operator precedence (* and / before + and -)"
test_case "2 + 3 * 4 = 14"        "2 + 3 * 4"         0 "14"
test_case "10 - 6 / 2 = 7"        "10 - 6 / 2"        0 "7"
test_case "2 * 3 + 4 * 5 = 26"    "2 * 3 + 4 * 5"     0 "26"
test_case "1 + 2 * 3 - 4 / 2 = 5" "1 + 2 * 3 - 4 / 2" 0 "5"

echo "Decimal results"
test_case "1 + 1 / 2 = 1.5"       "1 + 1 / 2"         0 "1.5"
test_case "0.1 + 0.2 * 5 = 1.1"   "0.1 + 0.2 * 5"     0 "1.1"

echo "Error cases"
test_case "division by zero"       "1 + 10 / 0"        1 ""
test_case "trailing operator"      "1 + 2 +"           1 ""
test_case "consecutive operators"  "1 + * 2"           1 ""
test_case "empty input"            ""                  1 ""

echo "========================================="
echo -e " Results: ${GREEN}$passed passed${NC}, ${RED}$failed failed${NC}"
echo "========================================="

[ $failed -eq 0 ]
