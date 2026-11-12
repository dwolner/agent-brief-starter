#!/bin/bash
# A broken brief.config.json arriving from GitHub (e.g. a bad Sunday edit made elsewhere) must stop
# the run after the sync; a fix pushed to GitHub must be picked up even when the local copy is broken.
set -u
SRC="$(cd "$(dirname "$0")/.." && pwd)"
fail=0
check() { if eval "$2"; then echo "ok - $1"; else echo "not ok - $1"; fail=1; fi; }

setup() { # → sets W (work clone), O (bare origin), H (fake HOME with stub curl/claude/osascript)
  local base; base=$(mktemp -d); O="$base/origin.git"; W="$base/work"; H="$base/home"
  mkdir -p "$W" "$H/.local/bin"
  for t in curl osascript; do printf '#!/bin/bash\nexit 0\n' > "$H/.local/bin/$t"; done
  printf '#!/bin/bash\necho called >> "%s/claude.calls"\n' "$H" > "$H/.local/bin/claude"
  chmod +x "$H/.local/bin/"*
  cp -R "$SRC/scripts" "$SRC/prompts" "$W/"
  python3 - "$SRC/brief.config.json" "$W/brief.config.json" <<'PY'
import json, sys
c = json.load(open(sys.argv[1])); c["repo"] = "someone/my-news"
c["reader"].update(name="T", github_user="someone", git_name="T", git_email="t@example.com")
c["schedule"].update(timezone="UTC", time="06:00")
json.dump(c, open(sys.argv[2], "w"))
PY
  git init -q --bare -b main "$O"
  git -C "$W" init -q -b main && git -C "$W" add -A && git -C "$W" -c user.name=T -c user.email=t@e commit -q -m init
  git -C "$W" remote add origin "$O" && git -C "$W" push -q origin main
}
push_config() { # $1 = config text, pushed to origin from a second clone
  local c; c=$(mktemp -d); git clone -q "$O" "$c/x"; printf '%s' "$1" > "$c/x/brief.config.json"
  git -C "$c/x" -c user.name=T -c user.email=t@e commit -qam cfg && git -C "$c/x" push -q origin main
}

setup; push_config '{"repo": '
out=$(HOME="$H" FORCE=1 bash "$W/scripts/run-local.sh" 2>&1); rc=$?
check "broken config from origin stops the run (rc=$rc)" '[ $rc -eq 1 ]'
check "broken config from origin is named" '[[ "$out" == *"brief.config.json could not be read"* ]]'
check "claude not started with broken config" '[ ! -e "$H/claude.calls" ]'

# Same clone, now broken locally (it pulled the bad config): a fix pushed to origin gets picked up.
good=$(git -C "$W" show HEAD~1:brief.config.json)
push_config "$good"; rm -f "$H/claude.calls"
out=$(HOME="$H" FORCE=1 bash "$W/scripts/run-local.sh" 2>&1); rc=$?
check "fix from origin is pulled and the run starts" '[ -e "$H/claude.calls" ]'
exit $fail
