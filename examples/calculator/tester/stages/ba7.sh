# Stage: Basic arithmetic
test_ba7() {
  expect_number "3 + 4" 7
  expect_number "-5 + 3" -2
  expect_number "1.5 + 2.5" 4
  expect_number "10 - 3" 7
  expect_number "0 - 5" -5
  expect_number "3 * 4" 12
  expect_number "2.5 * 4" 10
  expect_number "10 / 2" 5
  expect_number "7 / 2" 3.5
  expect_number "1 / 4" 0.25
  expect_error "10 / 0"
  expect_error "3 +"
  expect_error "+ 4"
  expect_error "3 % 4"
  expect_error "abc + 1"
  expect_error ""
}
