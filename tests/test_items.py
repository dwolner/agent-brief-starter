"""scripts/items.py: one fixed vocabulary for index/items.jsonl, checked before every push."""
import json, os, shutil, subprocess, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(__file__))
from helpers import REPO, filled, temp_root

sys.path.insert(0, os.path.join(REPO, "scripts"))
import items  # noqa: E402

SCRIPT = os.path.join(REPO, "scripts", "items.py")


def row(**kw):
    base = {"date": "2026-12-10", "section": "try", "title": "T", "url": "https://x.dev/a", "source": "hn",
            "score": 1, "comments": 0, "tags": ["hooks"], "summary": "s"}
    base.update(kw)
    return base


class NormalizeTest(unittest.TestCase):
    def test_section_spellings_collapse(self):
        for raw, want in [("Tools & OSS", "tools"), ("try-today", "try"), ("Try today", "try"),
                          ("For your projects", "projects"), ("for-your-projects", "projects"), ("project", "projects"),
                          ("Patterns & ideas", "patterns"), ("ideas", "patterns"), ("Signal", "signal"),
                          ("Claude Code", "changelog"), ("TL;DR", "tldr"), ("tldr", "tldr")]:
            self.assertEqual(items.norm_section(raw), want, raw)

    def test_source_spellings_collapse(self):
        for raw, want in [("GitHub", "github"), ("Hacker News", "hn"), ("hackernews", "hn"), ("HN", "hn"),
                          ("r/bestgithubrepos", "r/BestGitHubRepos"), ("r/AI_Agents (Arctic Shift)", "r/AI_Agents"),
                          ("Claude Code changelog", "changelog"), ("Claude Code CHANGELOG", "changelog"),
                          ("Claude Code docs", "docs"), ("code.claude.com", "docs"),
                          ("GitHub · HN", "github"), ("coralhub.dev · r/ClaudeCode", "r/ClaudeCode"),
                          ("ppc.land", "web"), ("arXiv", "web")]:
            self.assertEqual(items.norm_source(raw), want, raw)

    def test_extra_sections_and_sources_come_from_config(self):
        cfg = {"index": {"extra_sections": ["weekly"], "extra_sources": ["my-watch"]}}
        with mock.patch.object(items, "_config", return_value=cfg):
            self.assertEqual(items.norm_section("## Weekly"), "weekly")
            self.assertEqual(items.norm_source("my-watch tool"), "my-watch")
            self.assertEqual(items.problems([row(section="weekly", source="my-watch")]), [])
        with mock.patch.object(items, "_config", return_value={}):
            self.assertTrue(items.problems([row(section="weekly", source="my-watch")]))

    def test_normalize_is_idempotent(self):
        r = items.normalize(row(section="Tools & OSS", source="GitHub"))
        self.assertEqual(items.normalize(dict(r)), r)


class CheckTest(unittest.TestCase):
    def test_clean_rows_pass(self):
        self.assertEqual(items.problems([row(), row(url="https://x.dev/b", section="tools", source="r/mcp")]), [])

    def test_bad_section_and_source_fail(self):
        p = items.problems([row(section="Tools & OSS", source="GitHub")])
        self.assertTrue(any("section" in x for x in p) and any("source" in x for x in p), p)

    def test_patterns_is_history_only(self):
        self.assertEqual(items.problems([row(date="2026-12-01", section="patterns")]), [])
        self.assertTrue(items.problems([row(date="2026-12-10", section="patterns")]))

    def test_repeat_url_on_a_new_day_fails_unless_marked_update(self):
        old = row(date="2026-12-01")
        self.assertTrue(items.problems([old, row(date="2026-12-10")]))
        self.assertEqual(items.problems([old, row(date="2026-12-10", update=True)]), [])

    def test_missing_field_fails(self):
        r = row(); del r["summary"]
        self.assertTrue(items.problems([r]))


class CliTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.p = os.path.join(self.d, "items.jsonl")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def run_cli(self, *args):
        return subprocess.run([sys.executable, SCRIPT, *args, "--file", self.p], capture_output=True, text=True)

    def write(self, rows):
        with open(self.p, "w") as f:
            f.write("".join(json.dumps(r) + "\n" for r in rows))

    def test_check_exit_codes(self):
        self.write([row()])
        self.assertEqual(self.run_cli("check").returncode, 0)
        self.write([row(section="Try today")])
        r = self.run_cli("check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("section", r.stdout + r.stderr)

    def test_normalize_rewrites_file(self):
        self.write([row(section="Try today", source="Hacker News")])
        self.assertEqual(self.run_cli("normalize").returncode, 0)
        r = json.loads(open(self.p).read())
        self.assertEqual((r["section"], r["source"]), ("try", "hn"))

    def test_search_matches_title_summary_and_tag(self):
        self.write([row(title="Mutation testing for agents", tags=["testing"]),
                    row(url="https://x.dev/b", title="Other", summary="about hooks", tags=["hooks"])])
        out = self.run_cli("search", "mutation").stdout
        self.assertIn("Mutation testing", out)
        self.assertNotIn("Other", out)
        self.assertIn("Other", self.run_cli("search", "#hooks").stdout)


class RenderSourceTest(unittest.TestCase):
    def test_normalized_sources_land_in_the_right_bar(self):
        # render.py needs a set-up config at import, so ask it in a subprocess with a filled temp config.
        root = temp_root(filled())
        try:
            code = ("import json, sys; sys.path.insert(0, sys.argv[1]); import render; "
                    "print(json.dumps({s: render.source_key(s) for s in sys.argv[2:]}))")
            srcs = ["hn", "github", "r/mcp", "changelog", "docs", "web"]
            r = subprocess.run([sys.executable, "-c", code, os.path.join(REPO, "scripts"), *srcs],
                               capture_output=True, text=True, env={**os.environ, "AGENT_BRIEF_ROOT": root})
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.loads(r.stdout), {"hn": "hackernews", "github": "github", "r/mcp": "reddit",
                                                    "changelog": "changelog", "docs": "web", "web": "web"})
        finally:
            shutil.rmtree(root, ignore_errors=True)


class LiveIndexTest(unittest.TestCase):
    def test_live_index_passes(self):
        rows = items.load(os.path.join(REPO, "index", "items.jsonl"))
        self.assertEqual(items.problems(rows), [])


if __name__ == "__main__":
    unittest.main()
