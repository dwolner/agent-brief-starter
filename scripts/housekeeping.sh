#!/bin/bash
# Delete old collector output (raw/, >14 days) and logs (.run/logs/, >30 days) in the repo given as $1.
# raw/repos holds clones the daily run reads; it is never touched. (find's -prune does nothing with
# -delete, so the exclusion is done by listing raw/'s top level instead.)
set -u
REPO=$1
if [ -d "$REPO/raw" ] && [ ! -L "$REPO/raw" ]; then
  find "$REPO/raw" -mindepth 1 -maxdepth 1 ! -name repos -print0 |
    xargs -0 -I{} find {} -type f -mtime +14 -delete 2>/dev/null
fi
if [ -d "$REPO/.run/logs" ] && [ ! -L "$REPO/.run" ] && [ ! -L "$REPO/.run/logs" ]; then
  find "$REPO/.run/logs" -type f -mtime +30 -delete 2>/dev/null
fi
exit 0
