#!/bin/bash
# Findings from the adversarial review of the runner: cleanup scope, notification quoting, symlinked dirs.
set -u
SRC="$(cd "$(dirname "$0")/.." && pwd)"
fail=0
check() { if eval "$2"; then echo "ok - $1"; else echo "not ok - $1"; fail=1; fi; }
old() { touch -t 202001010000 "$@"; }

# 1. housekeeping deletes old collector output but never anything under raw/repos
d=$(mktemp -d); mkdir -p "$d/raw/repos/foo/.git/objects/ab" "$d/.run/logs"
echo x > "$d/raw/repos/foo/.git/objects/ab/cd"; echo x > "$d/raw/old.json"; echo x > "$d/raw/new.json"
echo x > "$d/.run/logs/old.log"; old "$d/raw/repos/foo/.git/objects/ab/cd" "$d/raw/old.json" "$d/.run/logs/old.log"
bash "$SRC/scripts/housekeeping.sh" "$d"
check "old raw file deleted" '[ ! -e "$d/raw/old.json" ]'
check "new raw file kept" '[ -e "$d/raw/new.json" ]'
check "old file inside raw/repos kept" '[ -e "$d/raw/repos/foo/.git/objects/ab/cd" ]'
check "old log deleted" '[ ! -e "$d/.run/logs/old.log" ]'

# 2. notification text is passed as an argument, never spliced into AppleScript
d=$(mktemp -d); h=$(mktemp -d); mkdir -p "$h/.local/bin"
printf '#!/bin/bash\nprintf "%%s\\n" "$@" > "%s/osascript.args"\n' "$h" > "$h/.local/bin/osascript"; chmod +x "$h/.local/bin/osascript"
r="$d/x\" & (do shell script \"touch /tmp/abs_pwned\") & \""; mkdir -p "$r"; cp -R "$SRC/scripts" "$SRC/prompts" "$r/"
mkdir "$r/brief.config.json"; rm -f /tmp/abs_pwned
HOME="$h" bash "$r/scripts/run-local.sh" >/dev/null 2>&1
check "notify was called" '[ -s "$h/osascript.args" ]'
check "notify script text has no repo path" '! grep -q "do shell script" <(grep -- "display notification" "$h/osascript.args")'
check "no injected command ran" '[ ! -e /tmp/abs_pwned ]'

# 4. a symlinked .run or raw is refused, and nothing outside the repo is touched
for link in .run raw; do
  d=$(mktemp -d); out=$(mktemp -d); mkdir -p "$out/logs" "$out/lock"; echo keep > "$out/logs/keep.txt"; old "$out/logs/keep.txt"
  cp -R "$SRC/scripts" "$SRC/prompts" "$d/"
  python3 -c "
import json,sys; c=json.load(open('$SRC/brief.config.json')); c['repo']='s/n'
c['reader'].update(name='T',github_user='someone',git_name='T',git_email='t@example.com'); c['schedule'].update(timezone='UTC',time='06:00')
json.dump(c,open('$d/brief.config.json','w'))"
  ln -s "$out" "$d/$link"
  o=$(DRY_RUN=1 bash "$d/scripts/run-local.sh" 2>&1); rc=$?
  check "symlinked $link refused (rc=$rc)" '[ $rc -eq 1 ] && [[ "$o" == *"symlink"* ]]'
  check "symlinked $link: outside files survive" '[ -e "$out/logs/keep.txt" ] && [ -d "$out/lock" ]'
done
exit $fail
