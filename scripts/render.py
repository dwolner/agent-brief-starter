#!/usr/bin/env python3
"""Render a brief's Markdown into the designed HTML page.

Usage:
  python3 scripts/render.py briefs/2026/11/2026-11-01.md            # -> site/2026-11-01.html + site/index.html
  python3 scripts/render.py briefs/2026/11/2026-11-01.md --out x.html

Design direction (adapted from unslop by Damir Sokolovsky, @heydamir, CC BY 4.0):
  Product    A daily field report of what Claude Code builders found, cut to what you can use this week
  Character  dry, exact, a little warm
  World      a printed morning sheet: cream stock, ink, a Bauhaus rule grid
  Moments    the lead (TL;DR set large) and the source mix (one stacked bar + ranked tags)
  Signature  tags as small mono keycaps, so they read as grep targets
"""
import argparse, collections, glob, html, json, os, re, sys
from datetime import date

import markdown
from bs4 import BeautifulSoup, NavigableString

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import ROOT, ConfigError, load_config, repo_url  # noqa: E402

try:
    REPO_URL = repo_url(load_config())  # links point at the reader's own repo
except ConfigError as e:
    sys.exit(str(e))

# Categorical order validated with the dataviz validator (light on #F2EDE4, dark on #1C1A17).
SOURCES = [("reddit", "Reddit"), ("github", "GitHub"), ("hackernews", "Hacker News"), ("changelog", "Changelog"), ("web", "Web")]

EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿️⭐✨]")


def source_key(src):
    # Items carry display names ("GitHub", "Hacker News", "Claude Code changelog", "example.com"),
    # so match loosely; anything that isn't one of the collected feeds is a web find.
    s = src.strip().lower()
    if s.startswith("r/"):
        return "reddit"
    if s == "github":
        return "github"
    if s == "hn" or s.replace(" ", "") == "hackernews":
        return "hackernews"
    if "changelog" in s:
        return "changelog"
    return "web"


def front_matter(text):
    meta = {}
    if text.startswith("---"):
        _, fm, text = text.split("---", 2)
        for line in fm.strip().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
    return meta, text


def clean_counts(s):
    # "175↑ 24💬" -> "175 points · 24 comments"; "364★" -> "364 stars"
    s = re.sub(r"(\d[\d.,]*k?)↑\s*(\d[\d.,]*k?)💬", r"\1 points · \2 comments", s)
    s = re.sub(r"(\d[\d.,]*k?)↑", r"\1 points", s)
    s = re.sub(r"(\d[\d.,]*k?)💬", r"\1 comments", s)
    s = re.sub(r"(\d[\d.,]*k?)★", r"\1 stars", s)
    s = re.sub(r"(\d) pts\b", r"\1 points", s)
    return EMOJI.sub("", s).replace("  ", " ")


def transform(body_html, soup_factory):
    soup = soup_factory(body_html)

    # Tags written as `#tag` become keycaps.
    for code in soup.find_all("code"):
        t = code.get_text()
        if re.fullmatch(r"#[a-z0-9-]+", t):
            span = soup.new_tag("span", attrs={"class": "tag"})
            span.string = t[1:]
            code.replace_with(span)

    # Text cleanup: counts, emoji.
    for node in list(soup.find_all(string=True)):
        if node.parent.name in ("code", "pre"):
            continue
        new = clean_counts(str(node))
        if new != str(node):
            node.replace_with(NavigableString(new))

    # Source lines ("→ [r/sub · ...](url)") become quiet meta.
    for p in soup.find_all("p"):
        if p.get_text().lstrip().startswith("→"):
            p["class"] = ["src"]
            first = p.contents[0]
            if isinstance(first, NavigableString):
                first.replace_with(NavigableString(str(first).lstrip().lstrip("→").lstrip()))
            p.insert(0, BeautifulSoup('<span class="src-label">Source</span>', "html.parser"))

    for a in soup.find_all("a"):
        a["rel"] = "noopener"
        a["target"] = "_blank"

    for t in soup.find_all("table"):
        wrap = soup.new_tag("div", attrs={"class": "table-wrap"})
        t.wrap(wrap)
    return soup


def split_sections(soup):
    """Return (tldr_items, sections, footnote) where sections = [(title, id, [nodes])]."""
    tldr, sections, foot = [], [], None
    current = None
    for el in list(soup.children):
        if isinstance(el, NavigableString):
            if el.strip() and current:
                current[2].append(el)
            continue
        if el.name == "h1" or el.name == "hr":
            continue
        if el.name == "p" and el.get_text().strip() == "TL;DR":
            continue
        if el.name == "ul" and not sections and not tldr and current is None:
            tldr = [li.decode_contents() for li in el.find_all("li", recursive=False)]
            continue
        if el.name == "p" and el.find("sub"):
            foot = el.find("sub").decode_contents()
            continue
        if el.name == "h2":
            title = EMOJI.sub("", el.get_text()).strip()
            sid = re.sub(r"[^a-z0-9]+", "-", title.lower().split("—")[0]).strip("-")
            current = [title, sid, []]
            sections.append(current)
            continue
        if current is not None:
            current[2].append(el)
    return tldr, sections, foot


def render_section(title, sid, nodes):
    kind = "list"
    if any(getattr(n, "name", None) == "h3" for n in nodes):
        kind = "cards"
    elif any(getattr(n, "find", lambda *_: None)("table") for n in nodes if hasattr(n, "find")):
        kind = "table"

    count = 0
    out = []
    if kind == "cards":
        card = None
        for n in nodes:
            if getattr(n, "name", None) == "h3":
                if card is not None:
                    out.append("</article>")
                count += 1
                tags = "".join(str(t) for t in n.find_all("span", class_="tag"))
                for t in n.find_all("span", class_="tag"):
                    t.decompose()
                out.append(f'<article class="card"><h3>{n.decode_contents().strip()}</h3>')
                if tags:
                    out.append(f'<div class="tags">{tags}</div>')
                card = True
            else:
                out.append(str(n))
        if card:
            out.append("</article>")
    elif kind == "table":
        for n in nodes:
            t = n.find("table") if hasattr(n, "find") else None
            if not t:
                out.append(str(n))
                continue
            heads = [th.get_text().strip() for th in t.find_all("th")]
            out.append('<ul class="tools">')
            for tr in t.find_all("tr")[1:]:
                cells = tr.find_all("td")
                count += 1
                name, what, why, tags = (cells + [None] * 4)[:4]
                out.append('<li class="tool">'
                           f'<div class="tool-name">{name.decode_contents() if name else ""}</div>'
                           f'<p class="tool-what">{what.decode_contents() if what else ""}</p>'
                           + (f'<p class="tool-why"><span class="why-label">{html.escape(heads[2] if len(heads) > 2 else "Why")}</span> {why.decode_contents()}</p>' if why else "")
                           + (f'<div class="tags">{tags.decode_contents()}</div>' if tags else "")
                           + '</li>')
            out.append('</ul>')
    else:
        for n in nodes:
            if getattr(n, "name", None) == "ul":
                count += len(n.find_all("li", recursive=False))
            if hasattr(n, "find_all"):
                count += len(n.find_all("tr")[1:]) if n.find("table") else 0
            out.append(str(n))

    label_count = f'<span class="count">{count}</span>' if count else ""
    return (f'<section class="section section--{kind}" id="{sid}">'
            f'<header class="rail"><h2>{html.escape(title)}</h2>{label_count}</header>'
            f'<div class="body">{"".join(out)}</div></section>')


def mix_panel(items, scanned):
    by_src = collections.Counter(source_key(i.get("source", "")) for i in items)
    total = sum(by_src.values()) or 1
    segs, legend = [], []
    for i, (key, name) in enumerate(SOURCES):
        n = by_src.get(key, 0)
        if not n:
            continue
        pct = 100 * n / total
        segs.append(f'<span class="seg s{i}" style="flex-grow:{n}" title="{name}: {n} of {total} items"></span>')
        legend.append(f'<li><span class="sw s{i}"></span><span class="lg-name">{name}</span>'
                      f'<span class="lg-n">{n}</span><span class="lg-p">{pct:.0f}%</span></li>')
    tags = collections.Counter(t for i in items for t in i.get("tags", []))
    top = tags.most_common(6)
    peak = top[0][1] if top else 1
    rows = "".join(
        f'<li><span class="tag">{t}</span><span class="bar"><span style="width:{100*n/peak:.0f}%"></span></span>'
        f'<span class="tn">{n}</span></li>' for t, n in top)
    kept = f"{total} kept" + (f" of {scanned:,} read" if scanned else "")
    return f'''<aside class="mix" aria-label="Where today's items came from">
  <div class="mix-head"><h2>Today's mix</h2><span class="mix-meta">{kept}</span></div>
  <div class="stack" role="img" aria-label="{', '.join(f'{name} {by_src.get(k,0)}' for k,name in SOURCES if by_src.get(k))}">{"".join(segs)}</div>
  <ul class="legend">{"".join(legend)}</ul>
  <h3 class="tags-head">Top tags</h3>
  <ol class="toptags">{rows}</ol>
</aside>'''


def count_scanned(day):
    n = 0
    for path, key in ((f"raw/{day}.json", None), (f"raw/reddit-{day}.json", "posts")):
        p = os.path.join(ROOT, path)
        if not os.path.exists(p):
            continue
        d = json.load(open(p))
        if key:
            n += len(d.get(key, []))
        else:
            n += sum(len(d.get(k, [])) for k in ("hackernews", "github", "releases"))
    return n


CSS = r"""
:root{
  /* Bauhaus morning sheet: cream stock, ink, one clay accent. Layout: left rail labels, 680px reading column. */
  --paper:#F2EDE4; --card:#F8F4EC; --raised:#EAE3D7; --ink:#1F1B16; --ink-2:#5B5247; --ink-3:#766C60;
  --rule:rgba(31,27,22,.10); --rule-strong:#1F1B16; --accent:#A4481F; --accent-ink:#9A4320;
  --c0:#C9452A; --c1:#8A5A9E; --c2:#D99A1E; --c3:#1F8A5B; --c4:#9A9084;
  --display:"Jost","Futura","Avenir Next",system-ui,sans-serif;
  --mono:"IBM Plex Mono",ui-monospace,"SFMono-Regular",Menlo,monospace;
  --ease:cubic-bezier(.22,1,.36,1);
  color-scheme:light;
}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){
  --paper:#161513; --card:#1C1A17; --raised:#26231F; --ink:#EFE9DE; --ink-2:#AAA398; --ink-3:#8A847A;
  --rule:rgba(239,233,222,.09); --rule-strong:#EFE9DE; --accent:#E3874F; --accent-ink:#E8956A;
  --c0:#E0603F; --c1:#A97BC4; --c2:#BF8A2A; --c3:#3FA172; --c4:#7D756B; color-scheme:dark;}}
:root[data-theme="dark"]{
  --paper:#161513; --card:#1C1A17; --raised:#26231F; --ink:#EFE9DE; --ink-2:#AAA398; --ink-3:#8A847A;
  --rule:rgba(239,233,222,.09); --rule-strong:#EFE9DE; --accent:#E3874F; --accent-ink:#E8956A;
  --c0:#E0603F; --c1:#A97BC4; --c2:#BF8A2A; --c3:#3FA172; --c4:#7D756B; color-scheme:dark;}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--paper);color:var(--ink);font:400 16px/1.6 var(--display);
  font-variant-numeric:tabular-nums;-webkit-font-smoothing:antialiased}
a{color:var(--accent-ink);text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:3px;
  text-decoration-color:color-mix(in srgb,var(--accent-ink) 35%,transparent);transition:text-decoration-color .15s var(--ease)}
a:hover{text-decoration-color:currentColor}
a:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:2px}
.page{max-width:1120px;margin:0 auto;padding:40px 32px 64px}

/* Masthead */
.mast{display:grid;grid-template-columns:1fr auto;align-items:end;gap:24px;padding-bottom:16px;border-bottom:3px solid var(--rule-strong)}
.wordmark{margin:0;font:500 44px/1 var(--display);letter-spacing:-.02em}
.mast-meta{display:flex;gap:20px;font:400 13px/1.4 var(--mono);color:var(--ink-2);text-align:right}
.mast-meta b{font-weight:500;color:var(--ink)}
.dateline{display:flex;justify-content:space-between;gap:16px;padding:8px 0 0;font:400 12px/1.4 var(--mono);color:var(--ink-3);border-top:1px solid var(--rule);margin-top:3px}

/* Lead */
.lead{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:48px;padding:40px 0 48px;border-bottom:1px solid var(--rule)}
.lead h2{margin:0 0 20px;font:500 13px/1 var(--display);color:var(--ink-2)}
.tldr{list-style:none;margin:0;padding:0;display:grid;gap:20px;counter-reset:t}
.tldr li{counter-increment:t;display:grid;grid-template-columns:40px minmax(0,1fr);font:400 21px/1.42 var(--display);text-wrap:pretty}
.tldr li::before{content:counter(t);font:500 13px/1 var(--mono);color:var(--accent-ink);padding-top:8px}
.tldr strong{font-weight:500}
.tldr code{font:400 .82em/1 var(--mono);background:var(--raised);padding:2px 5px;border-radius:4px}
.tldr li:first-child{font-size:26px;line-height:1.3}
.tldr li:first-child::before{padding-top:10px}

/* Moment: source mix */
.mix{align-self:start;background:var(--card);border:1px solid var(--rule);border-radius:16px;padding:20px}
.mix-head{display:flex;justify-content:space-between;align-items:baseline;margin-bottom:16px}
.mix h2{margin:0;font:500 15px/1 var(--display);color:var(--ink)}
.mix-meta{font:400 12px/1 var(--mono);color:var(--ink-3)}
.stack{display:flex;gap:2px;height:20px}
.seg{border-radius:4px;min-width:6px}
.s0{background:var(--c0)}.s1{background:var(--c1)}.s2{background:var(--c2)}.s3{background:var(--c3)}.s4{background:var(--c4)}
.legend{list-style:none;margin:12px 0 0;padding:0;display:grid;gap:4px}
.legend li{display:grid;grid-template-columns:12px 1fr 28px 40px;align-items:center;gap:8px;font-size:14px;line-height:24px}
.sw{width:10px;height:10px;border-radius:3px}
.lg-n{text-align:right;font:500 13px/1 var(--mono)}
.lg-p{text-align:right;font:400 12px/1 var(--mono);color:var(--ink-3)}
.tags-head{margin:20px 0 8px;padding-top:16px;border-top:1px solid var(--rule);font:500 13px/1 var(--display);color:var(--ink-2)}
.toptags{list-style:none;margin:0;padding:0;display:grid;gap:6px}
.toptags li{display:grid;grid-template-columns:104px 1fr 20px;align-items:center;gap:8px}
.toptags .bar{height:6px;background:var(--raised);border-radius:3px;overflow:hidden}
.toptags .bar span{display:block;height:100%;background:var(--ink-2);border-radius:3px}
.toptags li:first-child .bar span{background:var(--accent)}
.tn{text-align:right;font:400 12px/1 var(--mono);color:var(--ink-2)}

/* Signature: tag keycaps */
.tag{display:inline-block;font:400 11.5px/1 var(--mono);color:var(--ink-2);padding:4px 6px 3px;
  border:1px solid var(--rule);border-bottom-width:2px;border-radius:4px;background:var(--card);white-space:nowrap}
.tag::before{content:"#";color:var(--ink-3)}

/* Sections: left rail + reading column */
.section{display:grid;grid-template-columns:200px minmax(0,1fr);gap:48px;padding:40px 0;border-bottom:1px solid var(--rule)}
.rail{position:sticky;top:24px;align-self:start;display:flex;align-items:baseline;gap:10px;border-top:3px solid var(--rule-strong);padding-top:10px}
.rail h2{margin:0;font:500 18px/1.2 var(--display);text-wrap:balance}
.count{font:400 12px/1 var(--mono);color:var(--ink-3)}
.body{max-width:680px;min-width:0}
.body p{margin:0 0 12px;color:var(--ink-2)}
.body strong{font-weight:500;color:var(--ink)}
.body em{font-style:normal;color:var(--ink)}
.body code{font:400 13.5px/1 var(--mono);overflow-wrap:anywhere;background:var(--raised);padding:2px 5px;border-radius:4px;color:var(--ink)}
.body pre{margin:12px 0;padding:12px 16px;background:var(--raised);border-radius:10px;overflow-x:auto}
.body pre code{background:none;padding:0;font-size:13px;line-height:1.7}
.src{display:flex;flex-wrap:wrap;gap:4px 8px;align-items:baseline;font:400 12.5px/1.5 var(--mono);color:var(--ink-3)!important;margin-top:12px!important}
.src-label{color:var(--ink-3)}
.src a{color:var(--ink-2)}

.section--cards .body{display:grid;gap:12px}
.card{min-width:0;background:var(--card);border:1px solid var(--rule);border-radius:14px;padding:20px 24px}
.card h3{margin:0 0 8px;font:500 19px/1.35 var(--display);text-wrap:balance}
.card h3 code{font-size:15px}
.card .tags{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 12px}

.section--list ul{margin:0;padding:0;list-style:none;display:grid;gap:16px}
.section--list li{position:relative;padding-left:20px;color:var(--ink-2)}
.section--list li::before{content:"";position:absolute;left:0;top:10px;width:8px;height:8px;background:var(--ink);border-radius:1px}
.section--list li .tag{margin:0 2px}

.tools{list-style:none;margin:0 0 20px;padding:0;border:1px solid var(--rule);border-radius:14px;background:var(--card)}
.tool{display:grid;gap:6px;padding:16px 20px;border-bottom:1px solid var(--rule)}
.tool:last-child{border-bottom:0}
.tool-name{font:400 14px/1.4 var(--display);color:var(--ink-3)}
.tool-name a{font:500 14px/1.4 var(--mono);color:var(--ink);overflow-wrap:anywhere}
.tool p{margin:0!important}
.tool-what{color:var(--ink)!important}
.why-label{font:400 12px/1 var(--mono);color:var(--ink-3);margin-right:4px}
.tool .tags{display:flex;flex-wrap:wrap;gap:6px;margin-top:4px}
.table-wrap{overflow-x:auto;margin:0 0 16px;border:1px solid var(--rule);border-radius:14px;background:var(--card)}
table{border-collapse:collapse;width:100%;font-size:14px;line-height:1.5}
th{font:500 12px/1 var(--display);color:var(--ink-3);text-align:left;padding:12px 16px;border-bottom:1px solid var(--rule)}
td{padding:12px 16px;border-bottom:1px solid var(--rule);vertical-align:top;color:var(--ink-2)}
tr:last-child td{border-bottom:0}
td:first-child{min-width:180px;color:var(--ink)}
td:first-child a{font:500 13px/1.4 var(--mono);color:var(--ink);word-break:break-word}
td:last-child{white-space:nowrap}
td:last-child .tag{margin:0 2px 4px 0}
td code{white-space:normal;word-break:break-all}

.foot{display:grid;grid-template-columns:200px minmax(0,1fr);gap:48px;padding:32px 0 0;font:400 12.5px/1.6 var(--mono);color:var(--ink-3)}
.foot p{margin:0 0 8px;max-width:680px}
.foot a{color:var(--ink-2)}

@media (max-width:900px){
  .lead{grid-template-columns:minmax(0,1fr);gap:32px}
  .section,.foot{grid-template-columns:minmax(0,1fr);gap:16px}
  .rail{position:static}
}
@media (max-width:560px){
  .page{padding:24px 16px 48px}
  .wordmark{font-size:32px}
  .mast{grid-template-columns:1fr}
  .mast-meta{text-align:left}
  .tldr li{font-size:18px;grid-template-columns:28px minmax(0,1fr)}
  .tldr li:first-child{font-size:21px}
  .card{padding:16px}
  .dateline{flex-direction:column;gap:2px}
}
@media (prefers-reduced-motion:no-preference){
  .lead,.section{animation:rise .4s var(--ease) both}
  .section:nth-of-type(2){animation-delay:.05s}.section:nth-of-type(3){animation-delay:.1s}
  @keyframes rise{from{opacity:.001;transform:translateY(8px)}to{opacity:1;transform:none}}
}
"""


def render(md_path, items_path, out_path, extra_out=None):
    text = open(md_path).read()
    meta, body = front_matter(text)
    # Markdown joins lines without a blank line between them; split lists and "→ source" lines into their own blocks.
    body = re.sub(r"(?m)^(?![-*] |\s)(.+)\n(?=[-*] )", r"\1\n\n", body)
    body = re.sub(r"\n→ ", "\n\n→ ", body)
    day = meta.get("date") or os.path.basename(md_path)[:10]
    d = date.fromisoformat(day)
    md = markdown.Markdown(extensions=["tables", "fenced_code"])
    soup = transform(md.convert(body), lambda h: BeautifulSoup(h, "html.parser"))
    tldr, sections, foot = split_sections(soup)

    items = []
    if os.path.exists(items_path):
        items = [json.loads(l) for l in open(items_path) if l.strip()]
    today = [i for i in items if i.get("date") == day]
    issue = len(glob.glob(os.path.join(ROOT, "briefs", "*", "*", "*.md")))
    prior = sorted(p for p in glob.glob(os.path.join(ROOT, "briefs", "*", "*", "*.md"))
                   if os.path.basename(p)[:10] < day)[-5:][::-1]
    earlier = " · ".join(
        f'<a href="{REPO_URL}/blob/main/{os.path.relpath(p, ROOT)}">{date.fromisoformat(os.path.basename(p)[:10]).strftime("%b %-d")}</a>'
        for p in prior)

    scanned = count_scanned(day)
    long_date = d.strftime("%A, %B %-d, %Y")
    version = meta.get("claude_code_version", "")
    tldr_html = "".join(f"<li><span>{li}</span></li>" for li in tldr)
    sections_html = "".join(render_section(*s) for s in sections)
    md_url = f"{REPO_URL}/blob/main/{os.path.relpath(md_path, ROOT)}"
    foot_html = f'<p>{foot}</p>' if foot else ""

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Agent Brief</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Jost:wght@400;500&family=IBM+Plex+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>{CSS}</style>
</head>
<body>
<main class="page">
  <header class="mast">
    <h1 class="wordmark">Agent Brief</h1>
    <div class="mast-meta"><span>No. <b>{issue}</b></span>{f'<span>Claude Code <b>{html.escape(version)}</b></span>' if version else ''}</div>
  </header>
  <div class="dateline"><span>{long_date}</span><span>Claude Code, MCP and agent tooling, cut to what you can use this week</span></div>

  <section class="lead" aria-label="Summary">
    <div>
      <h2>In brief</h2>
      <ol class="tldr">{tldr_html}</ol>
    </div>
    {mix_panel(today, scanned)}
  </section>

  {sections_html}

  <footer class="foot">
    <div>Agent Brief</div>
    <div>
      {foot_html}
      <p>Sources: {html.escape(meta.get("sources", ""))}. Window: {html.escape(meta.get("window", ""))}.</p>
      <p><a href="{md_url}" target="_blank" rel="noopener">Markdown version</a> · <a href="{REPO_URL}/blob/main/index/items.jsonl" target="_blank" rel="noopener">Search index</a>{(' · Earlier: ' + earlier) if earlier else ''}</p>
      <p>Design principles adapted from <a href="https://github.com/heydamir/unslop" target="_blank" rel="noopener">unslop</a> by Damir Sokolovsky (@heydamir), CC BY 4.0.</p>
    </div>
  </footer>
</main>
</body>
</html>"""
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    open(out_path, "w").write(page)
    if extra_out:
        open(extra_out, "w").write(page)
    return out_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("brief")
    ap.add_argument("--items", default=os.path.join(ROOT, "index", "items.jsonl"))
    ap.add_argument("--out")
    a = ap.parse_args()
    day = os.path.basename(a.brief)[:10]
    out = a.out or os.path.join(ROOT, "site", f"{day}.html")
    extra = None if a.out else os.path.join(ROOT, "site", "index.html")
    print(render(a.brief, a.items, out, extra))


if __name__ == "__main__":
    main()
