# Stage: Unary minus
test_um3() {
  expect_number "-3 + 5" 2
  expect_number "5 + -2" 3
  expect_number "4 * -2" -8
  expect_number "3 - -2" 5
  expect_number "-(2 + 3)" -5
  expect_number "2 * -(3 + 1)" -8
  expect_number "-(-(4))" 4
  expect_error "-"
  expect_error "3 + -"
  expect_error "1 - - 2"
}
