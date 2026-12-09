#!/usr/bin/env python3
"""index/items.jsonl: one fixed vocabulary, checked before every push, and searchable.

  python3 scripts/items.py check              exit 1 and list problems if any row breaks the schema
  python3 scripts/items.py normalize          rewrite old spellings of section and source in place
  python3 scripts/items.py search <words...>  find past items; a word starting with # matches a tag

--file <path> points at another index (tests).
"""
import json, os, re, sys

ROOT = os.environ.get("AGENT_BRIEF_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX = os.path.join(ROOT, "index", "items.jsonl")

BASE_SECTIONS = {"projects", "try", "tools", "changelog", "signal", "tldr", "patterns"}
# Rules that only hold from this date on; earlier rows are history and stay as written.
RULES_FROM = "2026-12-10"
HISTORY_ONLY = {"patterns"}   # folded into "try" on RULES_FROM
BASE_SOURCES = {"hn", "github", "changelog", "docs", "web"}
REQUIRED = ("date", "section", "title", "url", "source", "tags", "summary")

_SECTION_MAP = [
    (r"tl;?dr", "tldr"), (r"project", "projects"), (r"try", "try"),
    (r"tool", "tools"), (r"pattern|idea", "patterns"), (r"changelog|claude code", "changelog"), (r"signal", "signal"),
]


def _config():
    try:
        return json.load(open(os.path.join(ROOT, "brief.config.json")))
    except Exception:
        return {}


def _subs():
    try:
        return {s.lower(): s for s in _config()["sources"]["reddit"]["subs"]}
    except Exception:
        return {}


def _extra(key):
    """Extra section or source names this copy uses (brief.config.json → index.<key>), e.g. a weekly section."""
    val = (_config().get("index") or {}).get(key) or []
    return [str(x).lower() for x in val if str(x).strip()]


def sections():
    return BASE_SECTIONS | set(_extra("extra_sections"))


def named_sources():
    return BASE_SOURCES | set(_extra("extra_sources"))


def norm_section(s):
    low = (s or "").strip().lower()
    if low in sections():
        return low
    for extra in _extra("extra_sections"):
        if extra in low:
            return extra
    for pat, val in _SECTION_MAP:
        if re.search(pat, low):
            return val
    return low


def norm_source(s):
    raw = (s or "").strip()
    m = re.search(r"\br/(\w+)", raw)
    if m:
        name = m.group(1)
        return "r/" + _subs().get(name.lower(), name)
    low = raw.lower()
    if low in named_sources():
        return low
    for extra in _extra("extra_sources"):
        if extra in low:
            return extra
    first = re.split(r"\s*[·/]\s*", low)[0]
    if "changelog" in low or first == "release":
        return "changelog"
    if first.startswith("github"):
        return "github"
    if first in ("hn", "hacker news", "hackernews"):
        return "hn"
    if "docs" in low or first == "code.claude.com":
        return "docs"
    if "hn" in re.split(r"\W+", low) or "hacker news" in low:
        return "hn"
    return "web"


def normalize(r):
    r["section"] = norm_section(r.get("section"))
    r["source"] = norm_source(r.get("source"))
    return r


def problems(rows):
    out, seen = [], {}
    allowed_sections, allowed_sources = sections(), named_sources()
    for i, r in enumerate(rows, 1):
        where = f"line {i} ({r.get('date')}, {str(r.get('title'))[:40]!r})"
        for k in REQUIRED:
            if k not in r:
                out.append(f"{where}: missing {k}")
        sec, src, date = r.get("section"), r.get("source"), str(r.get("date", ""))
        if sec not in allowed_sections:
            out.append(f"{where}: section {sec!r} not in {sorted(allowed_sections - HISTORY_ONLY)}")
        elif sec in HISTORY_ONLY and date >= RULES_FROM:
            out.append(f"{where}: section {sec!r} is retired; use 'try'")
        if not (src in allowed_sources or re.fullmatch(r"r/\w+", src or "")):
            out.append(f"{where}: source {src!r} must be r/<sub> or one of {sorted(allowed_sources)}")
        if not isinstance(r.get("tags", []), list):
            out.append(f"{where}: tags must be a list")
        url = r.get("url")
        if url and sec != "changelog":
            first = seen.get(url)
            if first and first != date and date >= RULES_FROM and not r.get("update"):
                out.append(f"{where}: url already in the index from {first}; drop it or add \"update\": true")
            seen.setdefault(url, date)
    return out


def load(path):
    return [json.loads(l) for l in open(path) if l.strip()]


def search(rows, words):
    hits = []
    for r in rows:
        tags = {t.lstrip("#").lower() for t in r.get("tags", [])}
        text = " ".join(str(r.get(k, "")) for k in ("title", "summary", "url", "repo", "source")).lower()
        if all((w[1:].lower() in tags) if w.startswith("#") else (w.lower() in text) for w in words):
            hits.append(r)
    return hits


def main(argv):
    path = INDEX
    if "--file" in argv:
        i = argv.index("--file")
        path = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    if not argv:
        print(__doc__)
        return 2
    cmd, rest = argv[0], argv[1:]
    rows = load(path)
    if cmd == "check":
        p = problems(rows)
        for x in p:
            print(x)
        print(f"{len(rows)} items, {len(p)} problems")
        return 1 if p else 0
    if cmd == "normalize":
        rows = [normalize(r) for r in rows]
        with open(path, "w") as f:
            f.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        print(f"normalized {len(rows)} items")
        return 0
    if cmd == "search":
        for r in search(rows, rest):
            tags = " ".join("#" + t.lstrip("#") for t in r.get("tags", []))
            print(f"{r['date']}  [{r['section']}] {r['title']}\n    {r['url']}  {tags}\n    {r.get('summary', '')[:200]}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
