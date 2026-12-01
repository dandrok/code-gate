#!/usr/bin/env bash
# Proves the pre-commit gate discriminates: a clean staged change passes, each
# rule fires on its own mutation, and an empty diff is neither.
# Run: bash skills/pre-commit-review/tests/run.sh
set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
CHECK="$HERE/../scripts/precommit_check.py"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

pass=0
fail=0
OUT=""

ok()  { echo "PASS $1"; pass=$((pass + 1)); }
bad() { echo "FAIL $1"; [ -n "${2:-}" ] && printf '%s\n' "$2"; fail=$((fail + 1)); }

new_repo() { # new_repo <name> -> prints path
  local d="$WORK/$1"
  mkdir -p "$d"
  git -C "$d" init -q -b main
  git -C "$d" config user.email "test@example.invalid"
  git -C "$d" config user.name "test"
  printf 'def add(a, b):\n    return a + b\n' > "$d/calc.py"
  git -C "$d" add calc.py
  git -C "$d" commit -qm "initial"
  echo "$d"
}

run() { # run <expected-exit> <dir> [args...]
  local want=$1 dir=$2; shift 2
  OUT=$(python3 "$CHECK" "$dir" "$@" 2>&1)
  local code=$?
  [ "$code" -eq "$want" ]
}

stage() { # stage <dir> <file> <content>
  printf '%s\n' "$3" > "$1/$2"
  git -C "$1" add "$2"
}

expect() { # expect <name> <pattern>
  if printf '%s' "$OUT" | grep -q -- "$2"; then ok "$1"; else bad "$1 (missing '$2')" "$OUT"; fi
}

# 1. clean change
d=$(new_repo clean); stage "$d" calc.py 'def sub(a, b):
    return a - b'
if run 0 "$d"; then expect "clean staged change passes" "clean: no credentials"; fi

# 2. nothing staged is not a pass
d=$(new_repo empty)
if run 2 "$d"; then expect "empty diff exits 2" "nothing to review"; fi

# 3. committed credential
d=$(new_repo secret); stage "$d" config.py 'AWS_KEY = "AKIAIOSFODNN7EXAMPLE"'
if run 1 "$d"; then expect "aws key blocks" "\[secret\]"; fi

# 4. credential file
d=$(new_repo envfile); stage "$d" .env 'TOKEN=abc123'
if run 1 "$d"; then expect "env file blocks" "\[credential-file\]"; fi

# 5. focused test
d=$(new_repo focused); stage "$d" calc.test.js 'it.only("adds", () => { expect(add(1,2)).toBe(3) })'
if run 1 "$d"; then expect "focused test blocks" "\[focused-test\]"; fi

# 6. conflict marker
d=$(new_repo conflict); stage "$d" calc.py '<<<<<<< HEAD
def add(a, b): return a + b
=======
def add(a, b): return b + a
>>>>>>> branch'
if run 1 "$d"; then expect "conflict marker blocks" "\[conflict-marker\]"; fi

# 7. debug leftover is a warning, and --strict promotes it
d_mark=$(new_repo debug); stage "$d_mark" app.js 'debugger;'
if run 0 "$d_mark"; then expect "breakpoint left in is a warning" "\[debug\]"; fi
if run 1 "$d_mark" --strict; then expect "strict promotes warnings" "-> FAIL"; fi
d_print=$(new_repo print); stage "$d_print" cli.py 'print("serving on :8000")'
if run 0 "$d_print"; then expect "a print is not a finding" "result: 0 error(s), 0 warning(s)"; fi

# 8. todo
d=$(new_repo todo); stage "$d" calc.py 'def mul(a, b):
    # TODO: handle zero
    return a * b'
if run 0 "$d"; then expect "new todo warns" "\[todo\]"; fi

# 9. lockfile without its manifest
d=$(new_repo lock); stage "$d" package-lock.json '{"lockfileVersion": 3}'
if run 0 "$d"; then expect "lockfile drift warns" "\[lockfile\]"; fi

# 10. range mode sees committed work
d=$(new_repo ranged); stage "$d" calc.py 'def mul(a, b):
    return a * b'; git -C "$d" commit -qm "add mul"
printf 'def div(a, b):\n    return a / b\n' > "$d/calc.py"; git -C "$d" add calc.py; git -C "$d" commit -qm "add div"
if run 0 "$d" --range HEAD~1..HEAD; then expect "range mode reviews commits" "1 file(s)"; fi

# 11. ignore file suppresses a known-good case and reports nothing
d=$(new_repo ignore); stage "$d" app.js 'console.log("boot: ready")'
printf '# boots the local dev server on purpose\ndebug\n' > "$d/.precommit-ignore"
if run 0 "$d" --strict; then expect "ignore file suppresses" "clean: no credentials"; fi

# 11b. a version bump is not a dependency change
d=$(new_repo bump); printf 'lock\n' > "$d/uv.lock"; git -C "$d" add uv.lock; git -C "$d" commit -qm lock
stage "$d" pyproject.toml '[project]
name = "demo"
version = "0.2.1"'
if run 0 "$d"; then expect "version bump needs no lockfile" "result: 0 error(s), 0 warning(s)"; fi

# 11c. a moved dependency does need one
d=$(new_repo deps); printf 'lock\n' > "$d/uv.lock"; git -C "$d" add uv.lock; git -C "$d" commit -qm lock
stage "$d" pyproject.toml '[project]
dependencies = ["requests>=2.32"]'
if run 0 "$d"; then expect "dependency move needs lockfile" "moved a dependency"; fi

# 12. json shape
d=$(new_repo json); stage "$d" config.py 'API_KEY = "AKIAIOSFODNN7EXAMPLE"'
OUT=$(python3 "$CHECK" "$d" --json 2>&1)
if printf '%s' "$OUT" | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["errors"]>=1; assert isinstance(d["findings"],list)' 2>/dev/null; then
  ok "json output parses with errors counted"
else
  bad "json output parses" "$OUT"
fi

echo "----"
echo "passed: $pass  failed: $fail"
[ "$fail" -eq 0 ]
