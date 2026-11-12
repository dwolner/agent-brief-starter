#!/usr/bin/env python3
"""Read brief.config.json, the one file that holds the reader's settings and the news sources.

  python3 scripts/config.py --check          exit 1 with a message if setup is incomplete or the file is invalid
  python3 scripts/config.py --get a.b.c      print one value

AGENT_BRIEF_ROOT overrides the repo root (used by tests).
"""
import json, os, re, sys

ROOT = os.environ.get("AGENT_BRIEF_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(ROOT, "brief.config.json")
REQUIRED = ["repo", "reader.github_user", "reader.git_name", "reader.git_email", "schedule.timezone", "schedule.time"]


class ConfigError(Exception):
    pass


def load_config(path=CONFIG_PATH):
    try:
        with open(path) as f:
            cfg = json.load(f)
    except (OSError, ValueError) as e:
        raise ConfigError(f"brief.config.json could not be read ({e}); restore it with `git checkout brief.config.json`")
    if not isinstance(cfg, dict):
        raise ConfigError("brief.config.json must hold a JSON object")
    return cfg


def get(cfg, dotted, default=None):
    cur = cfg
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur


def require(cfg, *dotted_keys):
    for key in dotted_keys:
        val = get(cfg, key)
        if val is None or (isinstance(val, str) and not val.strip()):
            raise ConfigError(f"brief.config.json is missing {key} — run /setup in Claude Code first")


def repo_url(cfg):
    require(cfg, "repo")
    return f"https://github.com/{cfg['repo']}"


def check(cfg):
    require(cfg, *REQUIRED)
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", get(cfg, "schedule.time")):
        raise ConfigError("schedule.time in brief.config.json must be HH:MM (24-hour)")
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo(get(cfg, "schedule.timezone"))
    except Exception:
        raise ConfigError(f"schedule.timezone {get(cfg, 'schedule.timezone')!r} in brief.config.json is not a known "
                          "time zone (use a name like America/New_York)")
    check_sources(cfg)


# Source keys the collectors read. Lists may be empty (that source is then skipped) but must hold
# non-empty strings; a string where a list belongs would be searched one character at a time.
SOURCE_LISTS = ["reddit.subs", "hn.queries", "hn.show_queries", "github.topics", "github.text_queries"]
SOURCE_INTS = ["reddit.per_sub", "reddit.detail", "hn.hours", "hn.min_points", "hn.show_min_points",
               "github.days", "github.min_stars"]


def check_sources(cfg):
    for key in SOURCE_LISTS:
        val = get(cfg, "sources." + key)
        if not isinstance(val, list) or not all(isinstance(x, str) and x.strip() for x in val):
            raise ConfigError(f"sources.{key} in brief.config.json must be a list of non-empty strings")
    for key in SOURCE_INTS:
        val = get(cfg, "sources." + key)
        if not isinstance(val, int) or isinstance(val, bool) or val < 0:
            raise ConfigError(f"sources.{key} in brief.config.json must be a whole number")
    if get(cfg, "sources.reddit.window") not in ("hour", "day", "week", "month", "year", "all"):
        raise ConfigError("sources.reddit.window in brief.config.json must be one of hour, day, week, month, year, all")
    if not isinstance(get(cfg, "sources.claude_code_changelog"), bool):
        raise ConfigError("sources.claude_code_changelog in brief.config.json must be true or false")


def main(argv):
    try:
        cfg = load_config()
        if argv[:1] == ["--check"]:
            check(cfg)
            print("brief.config.json ok")
        elif len(argv) == 2 and argv[0] == "--get":
            val = get(cfg, argv[1])
            if val is None:
                raise ConfigError(f"{argv[1]} is not set in brief.config.json")
            print(val if isinstance(val, str) else json.dumps(val))
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
    except ConfigError as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
