# Stage: Operator precedence
test_ev2() {
  expect_number "1 + 2 + 3" 6
  expect_number "10 - 3 - 2" 5
  expect_number "100 / 5 / 4" 5
  expect_number "2 + 3 * 4" 14
  expect_number "10 - 6 / 2" 7
  expect_number "2 * 3 + 4 * 5" 26
  expect_number "1 + 2 * 3 - 4 / 2" 5
  expect_number "0.1 + 0.2 * 5" 1.1
  expect_error "1 + 10 / 0"
  expect_error "1 + 2 +"
  expect_error "1 + * 2"
}
