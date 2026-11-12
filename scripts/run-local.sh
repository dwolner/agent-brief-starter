#!/bin/bash
# Daily runner. launchd calls this once a day (see scripts/install_schedule.py); it is safe to run
# by hand or more than once.
#   scripts/run-local.sh          write, render and push today's brief (skips if it already exists)
#   FORCE=1 scripts/run-local.sh  rerun even if today's brief exists
#   DRY_RUN=1 scripts/run-local.sh  print what would run, then exit
# Logs and the run lock live in .run/ (git-ignored).
set -uo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
source "$REPO/scripts/env.sh"
LOGS="$REPO/.run/logs"
# The message is passed as an argument, never spliced into the AppleScript (paths can contain quotes).
notify() { osascript -e 'on run argv' -e 'display notification (item 1 of argv) with title "Agent Brief"' -e 'end run' "$1" >/dev/null 2>&1 || true; }

# .run and raw hold the lock, logs and scratch files that get deleted; refuse to follow them elsewhere.
for p in "$REPO/.run" "$REPO/.run/logs" "$REPO/raw"; do
  if [ -L "$p" ]; then echo "$p is a symlink; refusing to run (it must be a plain directory in the repo)"; notify "Agent Brief: $p is a symlink"; exit 1; fi
done
mkdir -p "$LOGS" "$REPO/raw"

# One run at a time (launchd may fire on wake while a manual run is going).
LOCK="$REPO/.run/lock"
if ! mkdir "$LOCK" 2>/dev/null; then
  if [ -n "$(find "$LOCK" -maxdepth 0 -mmin +180 2>/dev/null)" ]; then rm -rf "$LOCK"; mkdir "$LOCK"; else echo "another run holds $LOCK"; exit 0; fi
fi
trap 'rm -rf "$LOCK"' EXIT

sync_repo() { git -C "$REPO" fetch -q origin main && git -C "$REPO" merge -q --ff-only origin/main; }

# Sync before reading the config, so a fix (or a bad edit) made on GitHub is what this run sees.
if [ -z "${DRY_RUN:-}" ]; then
  # Wait for the network after a wake (up to ~5 min).
  for _ in $(seq 60); do curl -fsS -o /dev/null -m 5 https://api.github.com && break; sleep 5; done
  if ! sync_repo; then echo "git sync failed"; notify "Agent Brief: git sync failed"; exit 1; fi
fi

# A broken or unfinished brief.config.json stops the run here, loudly, instead of running with no sources.
if ! msg=$(python3 "$REPO/scripts/config.py" --check 2>&1); then
  echo "$msg"; notify "Agent Brief: $msg"; exit 1
fi
cfg() { python3 "$REPO/scripts/config.py" --get "$1"; }
export TZ="$(cfg schedule.timezone)"
MODEL="${MODEL:-$(cfg model 2>/dev/null || echo claude-opus-5-5)}"
DATE=$(date +%F)
BRIEF="briefs/$(date +%Y)/$(date +%m)/$DATE.md"
LOG="$LOGS/$DATE-brief.log"
if [ -n "${DRY_RUN:-}" ]; then
  echo "TZ=$TZ DATE=$DATE brief=$BRIEF log=$LOG"
  echo "cd $REPO && claude -p \"\$(cat prompts/daily-brief.md)\" --model $MODEL --permission-mode bypassPermissions"
  exit 0
fi

status=0
if [ -f "$REPO/$BRIEF" ] && [ -z "${FORCE:-}" ]; then
  echo "$BRIEF exists, skipping"
else
  echo "$(date) starting brief -> $LOG"
  (cd "$REPO" && claude -p "$(cat prompts/daily-brief.md)" --model "$MODEL" --permission-mode bypassPermissions) >"$LOG" 2>&1
  rc=$?
  sync_repo
  if [ $rc -ne 0 ] || [ ! -f "$REPO/$BRIEF" ]; then
    echo "$(date) brief FAILED (exit $rc, $BRIEF on main: $([ -f "$REPO/$BRIEF" ] && echo yes || echo no))"
    notify "Agent Brief failed — see $LOG"
    status=1
  else
    echo "$(date) brief done"
  fi
fi

bash "$REPO/scripts/housekeeping.sh" "$REPO"
exit $status
