#!/bin/bash
# Shell tests for scripts/run-local.sh, run against a temp copy of the repo.
set -u
SRC="$(cd "$(dirname "$0")/.." && pwd)"
fail=0
check() { if eval "$2"; then echo "ok - $1"; else echo "not ok - $1"; fail=1; fi; }

mk() { # fresh temp repo copy; $1 = filled|shipped
  local d; d=$(mktemp -d)
  cp -R "$SRC/scripts" "$SRC/prompts" "$d/"
  if [ "$1" = filled ]; then
    python3 - "$SRC/brief.config.json" "$d/brief.config.json" <<'PY'
import json, sys
c = json.load(open(sys.argv[1])); c["repo"] = "someone/my-news"
c["reader"].update(name="T", github_user="someone", git_name="T", git_email="t@example.com")
c["schedule"].update(timezone="Asia/Kolkata", time="06:00")
json.dump(c, open(sys.argv[2], "w"))
PY
  else python3 - "$SRC/brief.config.json" "$d/brief.config.json" <<'PY'
import json, sys
c = json.load(open(sys.argv[1])); c["repo"] = ""
c["reader"] = {k: "" for k in ("name", "github_user", "git_name", "git_email")}
c["schedule"] = {"timezone": "", "time": "06:00"}
json.dump(c, open(sys.argv[2], "w"))
PY
  fi
  echo "$d"
}

d=$(mk shipped)
out=$(DRY_RUN=1 bash "$d/scripts/run-local.sh" 2>&1); rc=$?
check "empty config exits 1" '[ $rc -eq 1 ]'
check "empty config says run /setup" '[[ "$out" == *"run /setup"* ]]'

d=$(mk filled)
out=$(DRY_RUN=1 bash "$d/scripts/run-local.sh" 2>&1); rc=$?
check "filled config dry run exits 0" '[ $rc -eq 0 ]'
check "dry run runs claude -p in the repo" '[[ "$out" == *"cd $d && claude -p"* ]]'
model=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["model"])' "$d/brief.config.json")
check "dry run uses config model" '[[ -n "$model" && "$out" == *"--model $model"* ]]'
check "dry run uses config timezone" '[[ "$out" == *"TZ=Asia/Kolkata"* ]]'

mkdir -p "$d/.run/lock"
out=$(DRY_RUN=1 bash "$d/scripts/run-local.sh" 2>&1); rc=$?
check "held lock exits 0" '[ $rc -eq 0 ]'
check "held lock says another run" '[[ "$out" == *"another run holds"* ]]'
check "held lock is left in place" '[ -d "$d/.run/lock" ]'

d=$(mk filled); echo '{"repo": ' > "$d/brief.config.json"
out=$(DRY_RUN=1 bash "$d/scripts/run-local.sh" 2>&1); rc=$?
check "invalid config exits 1" '[ $rc -eq 1 ]'
check "invalid config names the file" '[[ "$out" == *"brief.config.json could not be read"* ]]'

exit $fail
