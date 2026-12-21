# Stage: Parse numbers
test_pn4() {
  expect_number "42" 42
  expect_number "-17" -17
  expect_number "0" 0
  expect_number "3.14159" 3.14159
  expect_number "-2.5" -2.5
  expect_number "1.23e-4" 0.000123
  expect_number "+100" 100
  expect_number "00123" 123
  expect_error "hello"
  expect_error ""
  expect_error "123abc"
  expect_error "1 2 3"
  expect_error "@#\$%"
}
