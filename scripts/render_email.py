#!/usr/bin/env python3
"""Render a brief as an email: the same design as site/index.html, rebuilt for mail clients.

Gmail and Outlook drop CSS variables, grid, flex gaps, web fonts and media queries, so every
style here is inline with literal values, the layout is one 640px column, and the stacked bar
is a table. Light theme only (cream stock), which is the design's primary theme.

Usage: python3 scripts/render_email.py briefs/2026/11/2026-11-01.md   # -> site/email.html, site/email.txt
"""
import collections, html, json, os, re, sys
from datetime import date

import markdown
from bs4 import BeautifulSoup

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render import ROOT, REPO_URL, SOURCES, front_matter, transform, split_sections, source_key, count_scanned, EMOJI  # noqa: E402


PAPER, CARD, RAISED = "#F2EDE4", "#F8F4EC", "#EAE3D7"
INK, INK2, INK3 = "#1F1B16", "#5B5247", "#766C60"
RULE, ACCENT = "#DDD6CB", "#9A4320"
SERIES = ["#C9452A", "#8A5A9E", "#D99A1E", "#1F8A5B", "#9A9084"]  # validated order, same as the page; grey = Web (other)
SANS = "Jost,Futura,'Avenir Next',Avenir,'Helvetica Neue',Helvetica,Arial,sans-serif"
MONO = "'IBM Plex Mono',ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"

STYLE = {
    "p": f"margin:0 0 12px;font:400 15px/1.6 {SANS};color:{INK2};",
    "a": f"color:{ACCENT};text-decoration:underline;",
    "strong": f"font-weight:600;color:{INK};",
    "em": f"font-style:normal;color:{INK};",
    "code": f"font:400 13px/1.4 {MONO};background:{RAISED};padding:1px 4px;border-radius:4px;color:{INK};word-break:break-all;overflow-wrap:anywhere;",
    "pre": f"margin:12px 0;padding:12px 14px;background:{RAISED};border-radius:10px;white-space:pre-wrap;word-break:break-all;",
    "ul": "margin:0;padding:0;list-style:none;",
    "li": f"margin:0 0 14px;padding:0 0 0 18px;font:400 15px/1.6 {SANS};color:{INK2};position:relative;",
}
TAG = f"display:inline-block;font:400 11px/1 {MONO};color:{INK2};padding:4px 6px 3px;border:1px solid {RULE};border-bottom-width:2px;border-radius:4px;background:{CARD};margin:0 4px 4px 0;white-space:nowrap;"


def style_fragment(frag_html):
    s = BeautifulSoup(frag_html, "html.parser")
    for el in s.find_all(True):
        cls = el.get("class") or []
        if el.name == "span" and "tag" in cls:
            el["style"] = TAG
            el.string = "#" + el.get_text()
            continue
        base = STYLE.get(el.name)
        if el.name == "code" and el.parent and el.parent.name == "pre":
            base = f"font:400 12.5px/1.6 {MONO};color:{INK};"
        if el.name == "li":
            # square bullet like the page, drawn inline
            el.insert(0, BeautifulSoup(
                f'<span style="display:inline-block;width:7px;height:7px;background:{INK};margin:0 10px 1px -17px;vertical-align:middle;"></span>',
                "html.parser"))
        if el.name == "p" and "src" in cls:
            base = f"margin:12px 0 0;font:400 12px/1.6 {MONO};color:{INK3};"
            for a in el.find_all("a"):
                a["style"] = f"color:{INK2};text-decoration:underline;"
        if el.name == "span" and "src-label" in cls:
            el["style"] = f"color:{INK3};margin-right:6px;"
            continue
        if base:
            el["style"] = base + el.get("style", "")
        for attr in ("class", "rel"):
            if attr in el.attrs and el.name != "a":
                del el[attr]
    return str(s)


def section_email(title, nodes):
    has_cards = any(getattr(n, "name", None) == "h3" for n in nodes)
    out = []
    count = 0
    if has_cards:
        buf, head = [], None

        def flush():
            if head is None:
                return
            tags = "".join(str(t) for t in head.find_all("span", class_="tag"))
            for t in head.find_all("span", class_="tag"):
                t.decompose()
            out.append(
                f'<div style="background:{CARD};border:1px solid {RULE};border-radius:14px;padding:18px 20px;margin:0 0 12px;">'
                f'<div style="font:500 18px/1.35 {SANS};color:{INK};margin:0 0 8px;">{style_fragment(head.decode_contents())}</div>'
                + (f'<div style="margin:0 0 8px;">{style_fragment(tags)}</div>' if tags else "")
                + style_fragment("".join(str(b) for b in buf)) + "</div>")

        for n in nodes:
            if getattr(n, "name", None) == "h3":
                flush()
                head, buf = n, []
                count += 1
            else:
                buf.append(n)
        flush()
    else:
        for n in nodes:
            t = n.find("table") if hasattr(n, "find") else None
            if t:
                rows = t.find_all("tr")[1:]
                out.append(f'<div style="background:{CARD};border:1px solid {RULE};border-radius:14px;margin:0 0 16px;">')
                for i, tr in enumerate(rows):
                    count += 1
                    c = tr.find_all("td") + [None] * 4
                    border = f"border-top:1px solid {RULE};" if i else ""
                    name = style_fragment(c[0].decode_contents()) if c[0] else ""
                    name = re.sub(r'(<a [^>]*style=")', rf'\1font:500 14px/1.4 {MONO};color:{INK};', name, count=1)
                    out.append(
                        f'<div style="padding:14px 18px;{border}">'
                        f'<div style="font:400 13px/1.4 {SANS};color:{INK3};margin:0 0 4px;">{name}</div>'
                        f'<div style="font:400 15px/1.55 {SANS};color:{INK};margin:0 0 4px;">{style_fragment(c[1].decode_contents()) if c[1] else ""}</div>'
                        + (f'<div style="font:400 14px/1.55 {SANS};color:{INK2};margin:0 0 6px;"><span style="font:400 11px/1 {MONO};color:{INK3};margin-right:6px;">Why you\'d care</span>{style_fragment(c[2].decode_contents())}</div>' if c[2] else "")
                        + (f'<div>{style_fragment(c[3].decode_contents())}</div>' if c[3] else "")
                        + "</div>")
                out.append("</div>")
            else:
                if getattr(n, "name", None) == "ul":
                    count += len(n.find_all("li", recursive=False))
                out.append(style_fragment(str(n)))
    n_label = f'<span style="font:400 12px/1 {MONO};color:{INK3};margin-left:8px;">{count}</span>' if count else ""
    return (f'<tr><td style="padding:32px 0 0;">'
            f'<div style="border-top:3px solid {INK};padding-top:10px;margin:0 0 16px;font:500 19px/1.2 {SANS};color:{INK};">{html.escape(title)}{n_label}</div>'
            f'{"".join(out)}</td></tr>')


def mix_email(items, scanned):
    by = collections.Counter(source_key(i.get("source", "")) for i in items)
    total = sum(by.values()) or 1
    cells, legend = [], []
    present = [(i, k, name) for i, (k, name) in enumerate(SOURCES) if by.get(k)]
    for j, (i, k, name) in enumerate(present):
        n = by[k]
        cells.append(f'<td width="{max(2, round(100*n/total))}%" style="background:{SERIES[i]};height:14px;font-size:0;line-height:0;border-radius:4px;">&nbsp;</td>')
        if j < len(present) - 1:
            cells.append(f'<td width="2" style="font-size:0;line-height:0;">&nbsp;</td>')
        legend.append(
            f'<tr><td width="14" style="padding:3px 0;"><span style="display:inline-block;width:10px;height:10px;border-radius:3px;background:{SERIES[i]};"></span></td>'
            f'<td style="font:400 14px/1.4 {SANS};color:{INK};padding:3px 0;">{name}</td>'
            f'<td align="right" style="font:500 13px/1.4 {MONO};color:{INK};padding:3px 0;">{n}</td>'
            f'<td align="right" width="44" style="font:400 12px/1.4 {MONO};color:{INK3};padding:3px 0;">{100*n/total:.0f}%</td></tr>')
    tags = collections.Counter(t for i in items for t in i.get("tags", [])).most_common(5)
    tag_line = " ".join(f'<span style="{TAG}">#{t} <span style="color:{INK3};">{n}</span></span>' for t, n in tags)
    kept = f"{total} kept" + (f" of {scanned:,} read" if scanned else "")
    return f'''<tr><td style="padding:24px 0 0;">
<div style="background:{CARD};border:1px solid {RULE};border-radius:14px;padding:18px 20px;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
    <td style="font:500 15px/1 {SANS};color:{INK};">Today's mix</td>
    <td align="right" style="font:400 12px/1 {MONO};color:{INK3};">{kept}</td></tr></table>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:14px 0 8px;"><tr>{"".join(cells)}</tr></table>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0">{"".join(legend)}</table>
  <div style="margin:14px 0 0;padding-top:12px;border-top:1px solid {RULE};font:500 13px/1 {SANS};color:{INK2};">Top tags</div>
  <div style="margin-top:10px;">{tag_line}</div>
</div></td></tr>'''


def plain_text(tldr, sections, md_url):
    def txt(h):
        return re.sub(r"\s+", " ", BeautifulSoup(h, "html.parser").get_text()).strip()
    lines = ["In brief"] + [f"{i+1}. {txt(t)}" for i, t in enumerate(tldr)] + [""]
    for title, _, nodes in sections:
        lines.append(title)
        for n in nodes:
            if getattr(n, "name", None) == "h3":
                lines.append("- " + txt(str(n)))
        lines.append("")
    lines += [f"Full brief: {md_url}"]
    return "\n".join(lines)


def render_email(md_path, items_path=None):
    items_path = items_path or os.path.join(ROOT, "index", "items.jsonl")
    meta, body = front_matter(open(md_path).read())
    body = re.sub(r"(?m)^(?![-*] |\s)(.+)\n(?=[-*] )", r"\1\n\n", body)
    body = re.sub(r"\n→ ", "\n\n→ ", body)
    day = meta.get("date") or os.path.basename(md_path)[:10]
    d = date.fromisoformat(day)
    soup = transform(markdown.Markdown(extensions=["tables", "fenced_code"]).convert(body),
                     lambda h: BeautifulSoup(h, "html.parser"))
    tldr, sections, foot = split_sections(soup)
    items = [json.loads(l) for l in open(items_path) if l.strip()] if os.path.exists(items_path) else []
    today = [i for i in items if i.get("date") == day]
    md_url = f"{REPO_URL}/blob/main/{os.path.relpath(md_path, ROOT)}"
    version = meta.get("claude_code_version", "")
    issue = len([p for p in os.popen(f"ls {ROOT}/briefs/*/*/*.md").read().split() if p])

    tldr_rows = "".join(
        f'<tr><td width="28" valign="top" style="font:500 13px/1 {MONO};color:{ACCENT};padding:{"7" if i else "9"}px 0 0;">{i+1}</td>'
        f'<td style="font:400 {"21px/1.35" if i == 0 else "17px/1.45"} {SANS};color:{INK};padding:0 0 16px;">{style_fragment(t)}</td></tr>'
        for i, t in enumerate(tldr))

    # Subject: date + the lead's bold label
    lead = BeautifulSoup(tldr[0], "html.parser").find("strong") if tldr else None
    lead_txt = lead.get_text().rstrip(":") if lead else ""
    subject = f"Agent Brief · {d.strftime('%a %b %-d')}" + (f" · {lead_txt}" if lead_txt else "")
    preheader = re.sub(r"\s+", " ", BeautifulSoup(tldr[0], "html.parser").get_text()) if tldr else ""

    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light only"><meta name="supported-color-schemes" content="light">
<title>{html.escape(subject)}</title></head>
<body style="margin:0;padding:0;background:{PAPER};">
<div style="display:none;max-height:0;overflow:hidden;opacity:0;">{html.escape(preheader)}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{PAPER};"><tr><td align="center" style="padding:32px 16px 48px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:640px;">
  <tr><td style="border-bottom:3px solid {INK};padding:0 0 12px;">
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
      <td style="font:500 32px/1 {SANS};color:{INK};letter-spacing:-0.5px;white-space:nowrap;">Agent Brief</td>
      <td align="right" valign="bottom" style="font:400 12px/1.4 {MONO};color:{INK2};">No. <b style="color:{INK};font-weight:500;">{issue}</b>{f'&nbsp;&nbsp;Claude Code <b style="color:{INK};font-weight:500;">{html.escape(version)}</b>' if version else ''}</td>
    </tr></table></td></tr>
  <tr><td style="padding:8px 0 0;font:400 12px/1.4 {MONO};color:{INK3};border-top:1px solid {RULE};">{d.strftime('%A, %B %-d, %Y')}</td></tr>
  <tr><td style="padding:28px 0 0;">
    <div style="font:500 13px/1 {SANS};color:{INK2};margin:0 0 16px;">In brief</div>
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0">{tldr_rows}</table>
    <a href="{md_url}" style="display:inline-block;margin:4px 0 0;background:{INK};color:{PAPER};font:500 14px/1 {SANS};text-decoration:none;padding:12px 18px;border-radius:8px;">Open the full page</a>
  </td></tr>
  {mix_email(today, count_scanned(day))}
  {"".join(section_email(t, n) for t, _, n in sections)}
  <tr><td style="padding:32px 0 0;font:400 12px/1.6 {MONO};color:{INK3};">
    {f'<p style="margin:0 0 8px;">{foot}</p>' if foot else ''}
    <p style="margin:0 0 8px;"><a href="{md_url}" style="color:{INK2};">Markdown</a> · <a href="{REPO_URL}" style="color:{INK2};">Repo</a></p>
    <p style="margin:0;">Design principles adapted from <a href="https://github.com/heydamir/unslop" style="color:{INK2};">unslop</a> by Damir Sokolovsky (@heydamir), CC BY 4.0.</p>
  </td></tr>
</table></td></tr></table></body></html>"""
    page = EMOJI.sub("", page)
    os.makedirs(os.path.join(ROOT, "site"), exist_ok=True)
    open(os.path.join(ROOT, "site", "email.html"), "w").write(page)
    open(os.path.join(ROOT, "site", "email.txt"), "w").write(plain_text(tldr, sections, md_url))
    json.dump({"subject": subject, "date": day}, open(os.path.join(ROOT, "site", "email.json"), "w"))
    return subject


if __name__ == "__main__":
    print(render_email(sys.argv[1]))
