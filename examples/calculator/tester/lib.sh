# Helpers shared by the calculator tester's stages. Log output mirrors
# CodeCrafters' tester-utils: a yellow [prefix] on every line, blue info,
# green success and red errors.

PROGRAM="${CODECRAFTERS_REPOSITORY_DIR:?CODECRAFTERS_REPOSITORY_DIR is not set}/your_program.sh"

_prefix=""
_case_failed=0

_c_prefix=$'\033[33m'
_c_info=$'\033[94m'
_c_ok=$'\033[92m'
_c_err=$'\033[91m'
_c_reset=$'\033[0m'

log_info()    { printf '%s[%s]%s %s%s%s\n' "$_c_prefix" "$_prefix" "$_c_reset" "$_c_info" "$*" "$_c_reset"; }
log_success() { printf '%s[%s]%s %s%s%s\n' "$_c_prefix" "$_prefix" "$_c_reset" "$_c_ok" "$*" "$_c_reset"; }
log_error()   { printf '%s[%s]%s %s%s%s\n' "$_c_prefix" "$_prefix" "$_c_reset" "$_c_err" "$*" "$_c_reset"; }
log_plain()   { printf '%s[%s]%s %s\n' "$_c_prefix" "$_prefix" "$_c_reset" "$*"; }

# _json_field <object> <name>: extracts a string field from a flat JSON object.
_json_field() {
  printf '%s' "$1" | sed -n "s/.*\"$2\"[[:space:]]*:[[:space:]]*\"\(\([^\"\\\\]\|\\\\.\)*\)\".*/\1/p" |
    sed -e 's/\\u0026/\&/g' -e 's/\\u003c/</g' -e 's/\\u003e/>/g' -e 's/\\"/"/g' -e 's/\\\\/\\/g'
}

# run_test_cases: runs every test case in CODECRAFTERS_TEST_CASES_JSON in
# order, stopping at the first failure like tester-utils does.
run_test_cases() {
  local json="${CODECRAFTERS_TEST_CASES_JSON:?CODECRAFTERS_TEST_CASES_JSON is not set}"
  local objects first=1 obj slug title
  objects=$(printf '%s' "$json" | tr -d '\n' | grep -o '{[^{}]*}')
  if [ -z "$objects" ]; then
    echo "CODECRAFTERS_TEST_CASES_JSON contains no test cases" >&2
    return 1
  fi

  if [ ! -f "$PROGRAM" ]; then
    echo "${_c_err}your_program.sh not found in $CODECRAFTERS_REPOSITORY_DIR${_c_reset}"
    return 1
  fi

  while IFS= read -r obj; do
    slug=$(_json_field "$obj" slug)
    _prefix=$(_json_field "$obj" tester_log_prefix)
    title=$(_json_field "$obj" title)
    [ $first -eq 1 ] || echo
    first=0

    log_info "Running tests for $title"
    if [ ! -f "$TESTER_DIR/stages/$slug.sh" ]; then
      log_error "This tester doesn't know about stage \"$slug\""
      log_error "Test failed"
      return 1
    fi
    . "$TESTER_DIR/stages/$slug.sh"
    _case_failed=0
    "test_$slug"
    if [ $_case_failed -ne 0 ]; then
      log_error "Test failed"
      return 1
    fi
    log_success "Test passed."
  done <<< "$objects"
}

# expect_number <input> <expected>: the program must print a single number
# numerically equal to <expected> and exit with status 0.
expect_number() {
  [ $_case_failed -eq 0 ] || return
  local input="$1" want="$2"
  _run_program "$input"
  if [ "$_exit" -ne 0 ]; then
    log_error "Expected exit code 0, got $_exit"
    _case_failed=1; return
  fi
  local got
  got=$(printf '%s' "$_stdout" | tr -d '\r' | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')
  if ! printf '%s' "$got" | grep -Eq '^[+-]?([0-9]+\.?[0-9]*|\.[0-9]+)([eE][+-]?[0-9]+)?$'; then
    log_error "Expected stdout to be a single number ($want), got \"$got\""
    _case_failed=1; return
  fi
  if ! awk -v a="$got" -v b="$want" 'BEGIN { d = a - b; if (d < 0) d = -d; m = (b < 0 ? -b : b); exit !(d <= 1e-9 * (m > 1 ? m : 1)) }'; then
    log_error "Expected $want, got $got"
    _case_failed=1; return
  fi
  log_success "✓ Received $got"
}

# expect_error <input>: the program must exit with a non-zero status.
expect_error() {
  [ $_case_failed -eq 0 ] || return
  _run_program "$1"
  if [ "$_exit" -eq 0 ]; then
    log_error "Expected a non-zero exit code for invalid input, got 0"
    _case_failed=1; return
  fi
  log_success "✓ Received exit code $_exit"
}

# _run_program <input>: feeds <input> (plus a newline) to your_program.sh,
# logging the command and everything the program prints.
_run_program() {
  local input="$1" out err
  log_plain "\$ printf '%s\\n' $(_shell_quote "$input") | ./your_program.sh"
  out=$(mktemp) err=$(mktemp)
  printf '%s\n' "$input" | (cd "$CODECRAFTERS_REPOSITORY_DIR" && ./your_program.sh) >"$out" 2>"$err"
  _exit=$?
  _stdout=$(cat "$out")
  local line
  while IFS= read -r line || [ -n "$line" ]; do
    printf '%s[your_program]%s %s\n' "$_c_prefix" "$_c_reset" "$line"
  done < <(cat "$out" "$err")
  rm -f "$out" "$err"
}

_shell_quote() { printf "'%s'" "$(printf '%s' "$1" | sed "s/'/'\\\\''/g")"; }
