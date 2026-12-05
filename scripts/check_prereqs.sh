#!/bin/bash
# Check what the daily run needs, using the same PATH the scheduled job gets (scripts/env.sh).
# Prints "ok <item>", "missing <item>: <how to fix>" or "optional <item>: <how to get it>" per line;
# exit code = number missing (optional items never count).
# SKIP_RUNNER_PATH=1 checks the current PATH only (used by tests).
set -u
DIR="$(cd "$(dirname "$0")" && pwd)"
[ -z "${SKIP_RUNNER_PATH:-}" ] && source "$DIR/env.sh"
missing=0
item() { # name, test command, fix hint
  if eval "$2" >/dev/null 2>&1; then echo "ok $1"; else echo "missing $1: $3"; missing=$((missing + 1)); fi
}
optional() { # name, test command, how to get it
  if eval "$2" >/dev/null 2>&1; then echo "ok $1"; else echo "optional $1: $3"; fi
}
has() { command -v "$1" >/dev/null 2>&1; }
NODE_PATH_G=$(has npm && npm root -g 2>/dev/null)

item claude "has claude" "install Claude Code (https://claude.com/claude-code), then run claude once to log in"
item gh "has gh" "brew install gh"
item gh-auth "has gh && gh auth status" "gh auth login"
item node "has node" "install Node 18+ (brew install node, or nvm)"
item playwright "has node && NODE_PATH='$NODE_PATH_G' node -e \"require('playwright')\"" "npm i -g playwright"
item chromium "has node && NODE_PATH='$NODE_PATH_G' node -e \"require('fs').accessSync(require('playwright').chromium.executablePath())\"" "npx playwright install chromium"
item python3 "has python3" "xcode-select --install"
item python-markdown "python3 -c 'import markdown'" "python3 -m pip install --user markdown (add --break-system-packages if pip refuses)"
item python-bs4 "python3 -c 'import bs4'" "python3 -m pip install --user beautifulsoup4 (add --break-system-packages if pip refuses)"
# Faster, more reliable Reddit thread detail without a browser; Playwright is the fallback.
optional agent-surf "has agent-surf" "brew install deno && gh repo clone dwolner/agent-surf ~/.local/share/agent-surf && ~/.local/share/agent-surf/install.sh"
exit $missing
