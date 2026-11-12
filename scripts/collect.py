#!/usr/bin/env python3
"""Collect candidate posts for the daily brief.

Sources that are reachable without auth:
  - Hacker News (Algolia API): topic stories plus Show HN launches; each item has a kind
    (show_hn, github_link, story) and launches sort first
  - GitHub: new repos tagged with agent/MCP/Claude Code topics (plus a few name/description
    searches), each with the query it matched; repos without a description are dropped
  - GitHub: anthropics/claude-code releases

Reddit is not fetched here (Reddit blocks unauthenticated access as of 2026);
the brief-writer gathers Reddit via web search or a logged-in browser.

Usage: python3 scripts/collect.py [--hours 36] > raw/YYYY-MM-DD.json
"""
import argparse, json, os, sys, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import ROOT, get as cfg_get, load_config  # noqa: E402

CFG = load_config()  # sources are editable in brief.config.json

UA = {"User-Agent": "agent-brief-starter/1.0", "Accept": "application/json"}

HN_QUERIES = cfg_get(CFG, "sources.hn.queries", [])
# Show HN posts are where new tools launch; they get a lower points bar than general stories.
SHOW_HN_QUERIES = cfg_get(CFG, "sources.hn.show_queries", [])
SHOW_HN_MIN_POINTS = cfg_get(CFG, "sources.hn.show_min_points", 5)

# Words that mark a repo or launch as developer tooling for agents. Used to rank GitHub results
# (the claude-code topic is also used by many video, sticker and writing "skills") and to keep
# only relevant Show HN posts.
import re
DEV_TERMS = re.compile(r"\b(agents?|agentic|mcp|claude code|codex|cursor|cli|terminal|harness|hooks?|subagents?|"
                       r"context|tokens?|prompt|llm|sdk|ide|git|pull request|pr|code review|review|repo|"
                       r"coding|developer|devtool|debug|test|eval|sandbox|tmux|worktree|memory|skills?)\b", re.I)

# Topic searches find repos their authors tagged for this space. The free-text searches catch good
# repos that have no topics, but also pull in apps that merely mention Claude; both are kept.
GH_TOPICS = cfg_get(CFG, "sources.github.topics", [])
GH_TEXT_QUERIES = cfg_get(CFG, "sources.github.text_queries", [])


def github_token():
    import os, subprocess
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not tok:
        try:
            tok = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=10).stdout.strip()
        except Exception:
            tok = ""
    return tok


def get(url, headers=None):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def hacker_news(hours, min_points):
    since = int(time.time() - hours * 3600)
    seen, out = set(), []
    passes = [(q, "story", min_points) for q in HN_QUERIES] + \
             [(q, "show_hn", SHOW_HN_MIN_POINTS) for q in SHOW_HN_QUERIES]
    for q, tag, floor in passes:
        params = urllib.parse.urlencode({
            "query": q, "tags": tag, "hitsPerPage": 50,
            **({"restrictSearchableAttributes": "title"} if tag == "show_hn" else {}),
            "numericFilters": f"created_at_i>{since},points>={floor}",
        })
        try:
            data = get(f"https://hn.algolia.com/api/v1/search?{params}")
        except Exception as e:  # keep going on partial failure
            print(f"hn error {q}: {e}", file=sys.stderr)
            continue
        for h in data.get("hits", []):
            if h["objectID"] in seen:
                continue
            seen.add(h["objectID"])
            title, url = h.get("title") or "", h.get("url") or ""
            kind = ("show_hn" if title.lower().startswith("show hn") else
                    "github_link" if "github.com/" in url else "story")
            if tag == "show_hn" and not DEV_TERMS.search(title):
                continue
            out.append({
                "source": "hackernews",
                "kind": kind,
                "id": f"hn:{h['objectID']}",
                "title": h.get("title"),
                "url": h.get("url") or f"https://news.ycombinator.com/item?id={h['objectID']}",
                "discussion": f"https://news.ycombinator.com/item?id={h['objectID']}",
                "points": h.get("points"),
                "comments": h.get("num_comments"),
                "created": h.get("created_at"),
                "text": (h.get("story_text") or "")[:600],
            })
    # Launches and repo links first (what the brief can act on), then news by points.
    return sorted(out, key=lambda x: (x["kind"] == "story", -(x["points"] or 0)))


def github_new_repos(days, min_stars):
    since = (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()
    tok = github_token()
    headers = {"Authorization": f"Bearer {tok}"} if tok else {}
    pause = 2.2 if tok else 6.5  # search API: 30 req/min with a token, 10 without
    seen, out = set(), []
    queries = [(f"topic:{t}", t) for t in GH_TOPICS] + [(q, q) for q in GH_TEXT_QUERIES]
    for q, label in queries:
        params = urllib.parse.urlencode({
            "q": f'{q} created:>={since} stars:>={min_stars}',
            "sort": "stars", "order": "desc", "per_page": 30,
        })
        try:
            data = get(f"https://api.github.com/search/repositories?{params}", headers)
        except Exception as e:
            print(f"gh error {q}: {e}", file=sys.stderr)
            time.sleep(pause)
            continue
        for r in data.get("items", []):
            if r["full_name"] in seen:
                continue
            if not (r.get("description") or "").strip():
                continue  # no description: usually a demo or personal app, and nothing to judge it by
            seen.add(r["full_name"])
            blob = " ".join([r["name"].replace("-", " "), r.get("description") or "", " ".join(r.get("topics", []))])
            out.append({
                "source": "github",
                "matched": label,
                "dev_terms": sorted({m.lower() for m in DEV_TERMS.findall(blob)}),
                "id": f"gh:{r['full_name']}",
                "title": r["full_name"],
                "url": r["html_url"],
                "stars": r["stargazers_count"],
                "created": r["created_at"],
                "language": r.get("language"),
                "topics": r.get("topics", []),
                "text": (r.get("description") or "")[:400],
            })
        time.sleep(pause)
    # Repos whose name, description or topics read like agent dev tooling first, then by stars.
    return sorted(out, key=lambda x: (len(x["dev_terms"]) < 2, -x["stars"]))


def fetch_changelog():
    """raw.githubusercontent.com is reachable where the REST API / atom feed are rate-limited."""
    req = urllib.request.Request("https://raw.githubusercontent.com/anthropics/claude-code/main/CHANGELOG.md",
                                 headers={"User-Agent": UA["User-Agent"]})
    return urllib.request.urlopen(req, timeout=30).read().decode()


def claude_code_releases(state_path=os.path.join(ROOT, "state.json")):
    """Return CHANGELOG sections newer than the last version recorded in state.json.
    Off when sources.claude_code_changelog is false. First run (no version yet): just the latest."""
    import re
    if not cfg_get(CFG, "sources.claude_code_changelog", True):
        return []
    try:
        text = fetch_changelog()
    except Exception as e:
        print(f"changelog error: {e}", file=sys.stderr)
        return []
    last = None
    if os.path.exists(state_path):
        last = json.load(open(state_path)).get("last_claude_code_version")
    out = []
    for m in re.finditer(r"^## (\S+)\n(.*?)(?=^## |\Z)", text, re.S | re.M):
        ver, body = m.group(1), m.group(2).strip()
        if ver == last or len(out) >= 5:
            break
        out.append({"source": "release", "id": f"rel:{ver}", "title": f"Claude Code {ver}",
                    "url": "https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md", "text": body[:6000]})
    if last is None:
        out = out[:1]  # first run: just the latest version
    return out


def parse_args(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=int, default=cfg_get(CFG, "sources.hn.hours", 36))
    ap.add_argument("--hn-min-points", type=int, default=cfg_get(CFG, "sources.hn.min_points", 20))
    ap.add_argument("--gh-days", type=int, default=cfg_get(CFG, "sources.github.days", 10))
    ap.add_argument("--gh-min-stars", type=int, default=cfg_get(CFG, "sources.github.min_stars", 40))
    return ap.parse_args(argv)


def main():
    a = parse_args()
    out = {
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "window_hours": a.hours,
        "releases": claude_code_releases(),
        "hackernews": hacker_news(a.hours, a.hn_min_points),
        "github": github_new_repos(a.gh_days, a.gh_min_stars),
    }
    json.dump(out, sys.stdout, indent=1)


if __name__ == "__main__":
    main()
