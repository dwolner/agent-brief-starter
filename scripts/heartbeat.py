#!/usr/bin/env python3
"""Daily heartbeat (run by .github/workflows/heartbeat.yml ~2.5 hours after the brief's run time).

Emails an alert when the day's brief isn't on main, or when brief.config.json is broken (the Mac only
shows a notification for that, which nobody may see). Stays quiet in a copy that isn't set up yet.

Env: DAY=YYYY-MM-DD checks that day instead; HEARTBEAT_NOW=<ISO time> fakes the clock (tests);
plus the sender settings send_email.py reads.
"""
import os, sys
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import ROOT, ConfigError, check, get, load_config  # noqa: E402
from send_email import deliver  # noqa: E402

OFFSET = timedelta(minutes=150)  # matches install_schedule.heartbeat_cron
REPO_NAME = os.environ.get("REPO") or os.environ.get("GITHUB_REPOSITORY") or "your agent-brief repo"
HOW_TO = ("On the Mac, in your copy of the repo: tail .run/logs/launchd.log and the newest .run/logs/*-brief.log.\n"
          "Usual causes: the Mac was off, or Claude Code needs `claude` login again.\n"
          "Rerun by hand: FORCE=1 scripts/run-local.sh\n")


def brief_day(now, tz):
    """The date the brief that should exist by `now` was filed under: the run time is OFFSET earlier,
    so a 23:00 run checked at 01:30 still looks for the previous day."""
    return (now.astimezone(ZoneInfo(tz)) - OFFSET).date()


def main():
    now = datetime.fromisoformat(os.environ["HEARTBEAT_NOW"]) if os.environ.get("HEARTBEAT_NOW") \
        else datetime.now(timezone.utc)
    try:
        cfg = load_config()
    except ConfigError as e:
        deliver("Agent Brief config problem", f"The daily brief can't run: {e}\n\n{HOW_TO}")
        return 0
    if not str(get(cfg, "repo", "")).strip():
        print("not set up yet (run /setup); skipping")
        return 0
    try:
        check(cfg)
    except ConfigError as e:
        deliver("Agent Brief config problem", f"The daily brief can't run: {e}\n\n{HOW_TO}")
        return 0
    day = date.fromisoformat(os.environ["DAY"]) if os.environ.get("DAY") else brief_day(now, cfg["schedule"]["timezone"])
    path = os.path.join(ROOT, "briefs", f"{day:%Y}", f"{day:%m}", f"{day.isoformat()}.md")
    if os.path.exists(path):
        print(f"ok: {os.path.relpath(path, ROOT)}")
        return 0
    print(f"{os.path.relpath(path, ROOT)} missing; sending alert")
    deliver(f"Agent Brief missing for {day:%a %b} {day.day}", f"No brief was pushed to {REPO_NAME} for {day}.\n\n{HOW_TO}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
