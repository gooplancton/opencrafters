# Stage: Parentheses
test_pr9() {
  expect_number "(2 + 3) * 4" 20
  expect_number "10 / (2 + 3)" 2
  expect_number "(10 - 4) / (1 + 2)" 2
  expect_number "2 * (3 + (4 * 5))" 46
  expect_number "((2 + 3) * (4 - 1))" 15
  expect_number "(7)" 7
  expect_error "(2 + 3"
  expect_error "2 + 3)"
  expect_error "2 * ()"
  expect_error "(2 + (3)"
}
