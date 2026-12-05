#!/bin/bash
# check_prereqs.sh reports missing tools and exits with the number missing.
set -u
SRC="$(cd "$(dirname "$0")/.." && pwd)"
fail=0
check() { if eval "$2"; then echo "ok - $1"; else echo "not ok - $1"; fail=1; fi; }

out=$(env -i HOME="$HOME" PATH=/usr/bin:/bin SKIP_RUNNER_PATH=1 /bin/bash "$SRC/scripts/check_prereqs.sh" 2>&1); rc=$?
check "bare PATH reports missing claude" '[[ "$out" == *"missing claude"* ]]'
check "bare PATH reports missing gh" '[[ "$out" == *"missing gh"* ]]'
check "bare PATH reports missing node" '[[ "$out" == *"missing node"* ]]'
check "bare PATH exits with count >= 3" '[ $rc -ge 3 ]'
check "every line is ok, missing or optional" '! grep -vqE "^(ok|missing|optional) " <<<"$out"'
check "agent-surf is reported as optional, not missing" '[[ "$out" == *"optional agent-surf"* ]] && [[ "$out" != *"missing agent-surf"* ]]'
check "exit code counts only missing lines" '[ $rc -eq $(grep -c "^missing " <<<"$out") ]'

if [ -z "${CI:-}" ]; then
  out=$(bash "$SRC/scripts/check_prereqs.sh" 2>&1); rc=$?
  check "this Mac has everything (rc=$rc)" '[ $rc -eq 0 ]'
fi
exit $fail
