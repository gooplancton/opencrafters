#!/bin/bash

# Test script for program that reads a number from stdin

# Colors for output
GREEN='\033[0;32m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Counter for tests
passed=0
failed=0

# Test function
test_case() {
  local description="$1"
  local input="$2"
  local expected_exit_code="$3"
  local expected_output_contains="$4"

  echo -n "Testing: $description ... "

  # Run the program with input and capture output and exit code
  output=$(echo -e "$input" | $PROGRAM 2>&1)
  exit_code=$?

  # Check exit code
  if [ $exit_code -ne $expected_exit_code ]; then
    echo -e "${RED}FAILED${NC}"
    echo "  Expected exit code: $expected_exit_code, got: $exit_code"
    ((failed++))
    return
  fi

  # Check output content if expected output is specified
  if [ -n "$expected_output_contains" ]; then
    if [[ "$output" != *"$expected_output_contains"* ]]; then
      echo -e "${RED}FAILED${NC}"
      echo "  Expected output to contain: '$expected_output_contains'"
      echo "  Got: '$output'"
      ((failed++))
      return
    fi
  fi

  # All checks passed
  echo -e "${GREEN}PASSED${NC}"
  ((passed++))
}

# Test cases
echo "========================================="
echo "Testing number parser program"
echo "========================================="

# Valid number inputs (should succeed)
test_case "Positive integer" "42\n" 0 "42"
test_case "Negative integer" "-17\n" 0 "-17"
test_case "Zero" "0\n" 0 "0"
test_case "Decimal number" "3.14159\n" 0 "3.14159"
test_case "Negative decimal" "-2.5\n" 0 "-2.5"
test_case "Scientific notation" "1.23e-4\n" 0 "0.000123"
test_case "Large number" "999999999\n" 0 "999999999"
test_case "Number with plus sign" "+100\n" 0 "100"

# Invalid inputs (should exit with code 1)
test_case "Non-numeric text" "hello\n" 1 ""
test_case "Empty input" "\n" 1 ""
test_case "Mixed characters" "123abc\n" 1 ""
test_case "Special characters" "@#$%\n" 1 ""
test_case "Space only" "   \n" 1 ""
test_case "Multiple spaces" "1 2 3\n" 1 ""
test_case "Letters only" "abc\n" 1 ""
test_case "Tab character" "\t\n" 1 ""
test_case "Newline only" "\n\n" 1 ""

# Edge cases
test_case "Number with leading zeros" "00123\n" 0 "123"
test_case "Number with trailing newline (normal case)" "100\n" 0 "100"
test_case "Number without newline" "100" 0 "100"

# Summary
echo "========================================="
echo -e "Results: ${GREEN}$passed passed${NC}, ${RED}$failed failed${NC}"
echo "========================================="

# Exit with appropriate code
if [ $failed -gt 0 ]; then
  exit 1
else
  exit 0
fi
