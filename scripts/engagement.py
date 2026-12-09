#!/usr/bin/env python3
"""Which brief items did the reader follow up on? Read on Sundays, before the deeper review.

Scans the reader's own Claude Code sessions (~/.claude/projects/*/*.jsonl) for messages they typed that name an
item from index/items.jsonl (its URL, owner/repo, or a distinctive repo name). Skips the brief's own
runs, tool output, assistant text, and text a skill or hook injected.

Prints JSON. It never contains message text, only which items were named, when, and in which
project folder, so it is safe to read into the run.

  python3 scripts/engagement.py [--days 7] > raw/engagement-$DATE.json
"""
import argparse, collections, datetime, glob, json, os, re, sys

ROOT = os.environ.get("AGENT_BRIEF_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INJECTED = ("<", "Base directory for this skill", "Stop hook feedback", "This session is being continued",
            "Context handoff", "# ")
# Sections that report on tools the reader already uses, not finds; brief.config.json → index.status_sections adds more.
STATUS_SECTIONS = {"changelog"}
MAX_TYPED = 1500   # longer messages are pasted prompts or documents, not the reader naming something


def status_sections_from_config():
    try:
        cfg = json.load(open(os.path.join(ROOT, "brief.config.json")))
        return {str(x).lower() for x in (cfg.get("index") or {}).get("status_sections") or []}
    except Exception:
        return set()


def english_words():
    try:
        return {w.strip().lower() for w in open("/usr/share/dict/words")}
    except OSError:
        return set()


def keys_for(item, words):
    """Strings that, typed by the reader, mean this item."""
    keys = set()
    for u in (item.get("url"), item.get("repo")):
        if not u:
            continue
        keys.add(u.lower().rstrip("/"))
        m = re.search(r"github\.com/([^/#?\s]+)/([^/#?\s]+)", u, re.I)
        if m:
            owner, name = m.group(1).lower(), m.group(2).lower()
            if owner == "anthropics":      # the changelog and docs: too common to mean this item
                keys.discard(u.lower().rstrip("/"))
                continue
            keys.add(f"{owner}/{name}")
            if len(name) >= 5 and (re.search(r"[-_\d]", name) or not ({name, name[:-1], name[:-2]} & words)):
                keys.add(name)
    return keys


def typed_text(entry):
    if entry.get("type") != "user":
        return None
    c = (entry.get("message") or {}).get("content")
    if isinstance(c, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in c):
            return None
        c = " ".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text")
    if not isinstance(c, str) or not c.strip() or len(c) > MAX_TYPED:
        return None
    if c.lstrip().startswith(INJECTED):
        return None
    return c


def project_name(dirname):
    parts = [p for p in dirname.strip("-").split("-") if p]
    if "Developer" in parts:
        rest = parts[parts.index("Developer") + 1:]
        return "-".join(rest) if rest else "Developer"
    return parts[-1] if parts else dirname


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--index", default=os.path.join(ROOT, "index", "items.jsonl"))
    ap.add_argument("--projects", default=os.path.expanduser("~/.claude/projects"))
    ap.add_argument("--today", default=datetime.date.today().isoformat())
    a = ap.parse_args(argv)

    today = datetime.date.fromisoformat(a.today)
    since = (today - datetime.timedelta(days=a.days)).isoformat()
    rows = [json.loads(l) for l in open(a.index) if l.strip()]
    status = STATUS_SECTIONS | status_sections_from_config()
    words = english_words()
    patterns = []
    for r in rows:
        if r.get("section") in status:
            continue
        for k in keys_for(r, words):
            patterns.append((re.compile(r"(?<![\w-])" + re.escape(k) + r"(?![\w-])"), r))

    hits = {}   # url -> {item, first, mentions, projects}
    scanned = 0
    for path in glob.glob(os.path.join(a.projects, "*", "*.jsonl")):
        proj_dir = os.path.basename(os.path.dirname(path))
        if "agent-brief" in proj_dir:
            continue
        scanned += 1
        for line in open(path, errors="ignore"):
            try:
                e = json.loads(line)
            except ValueError:
                continue
            text = typed_text(e)
            if not text:
                continue
            day = str(e.get("timestamp", ""))[:10]
            if not day or day < since or day > a.today:
                continue
            low = text.lower()
            matched = set()
            for rx, r in patterns:
                if r["url"] in matched or day < r["date"] or not rx.search(low):
                    continue
                matched.add(r["url"])
                h = hits.setdefault(r["url"], {"item": r, "first": day, "mentions": 0, "projects": set()})
                h["mentions"] += 1
                h["first"] = min(h["first"], day)
                h["projects"].add(project_name(proj_dir))

    followed = sorted(hits.values(), key=lambda h: h["first"])
    out = {
        "today": a.today,
        "window_days": a.days,
        "sessions_scanned": scanned,
        "items_in_window": sum(1 for r in rows if since <= r["date"] <= a.today),
        "followed": [{"item_date": h["item"]["date"], "section": h["item"]["section"], "title": h["item"]["title"],
                      "url": h["item"]["url"], "tags": h["item"].get("tags", []), "first_mentioned": h["first"],
                      "mentions": h["mentions"], "projects": sorted(h["projects"])} for h in followed],
        "by_section": dict(collections.Counter(h["item"]["section"] for h in followed)),
    }
    json.dump(out, sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
