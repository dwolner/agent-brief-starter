"""scripts/engagement.py: which brief items the reader followed up on in his own Claude Code sessions."""
import json, os, shutil, subprocess, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(__file__))
from helpers import REPO

SCRIPT = os.path.join(REPO, "scripts", "engagement.py")
SECRET = "my-private-words-xyz"


def item(url, date="2026-12-01", section="try", title="T", repo=None):
    r = {"date": date, "section": section, "title": title, "url": url, "source": "hn", "score": 1, "comments": 0,
         "tags": ["hooks"], "summary": "s"}
    if repo:
        r["repo"] = repo
    return r


def user(text, ts="2026-12-05T10:00:00Z"):
    return {"type": "user", "timestamp": ts, "message": {"role": "user", "content": text}}


class EngagementTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.projects = os.path.join(self.d, "projects")
        self.index = os.path.join(self.d, "items.jsonl")
        rows = [
            item("https://github.com/alexeyw/lot-map", title="lot-map"),
            item("https://github.com/someone/verdict", title="verdict"),          # plain English repo name
            item("https://www.reddit.com/r/mcp/comments/abc/thread/", section="patterns", title="thread"),
            item("https://github.com/x/sandprobe", date="2026-12-08", title="sandprobe"),
        ]
        with open(self.index, "w") as f:
            f.write("".join(json.dumps(r) + "\n" for r in rows))

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def session(self, proj, *lines):
        p = os.path.join(self.projects, proj)
        os.makedirs(p, exist_ok=True)
        with open(os.path.join(p, f"{len(os.listdir(p))}.jsonl"), "w") as f:
            f.write("".join(json.dumps(l) + "\n" for l in lines))

    def run_it(self, *args, env=None):
        root = os.path.join(self.d, "root")
        os.makedirs(root, exist_ok=True)
        json.dump(env or {}, open(os.path.join(root, "brief.config.json"), "w"))
        r = subprocess.run([sys.executable, SCRIPT, "--index", self.index, "--projects", self.projects,
                            "--today", "2026-12-09", *args], capture_output=True, text=True,
                           env={**os.environ, "AGENT_BRIEF_ROOT": root})
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout, json.loads(r.stdout)

    def urls(self, out):
        return {f["url"] for f in out["followed"]}

    def test_counts_repo_names_and_urls_he_typed(self):
        self.session("-Users-me-Developer-shop",
                     user(f"take a look at https://github.com/alexeyw/lot-map can we use it {SECRET}"),
                     user("what's in https://www.reddit.com/r/mcp/comments/abc/thread"))
        raw, out = self.run_it()
        self.assertEqual(self.urls(out), {"https://github.com/alexeyw/lot-map",
                                          "https://www.reddit.com/r/mcp/comments/abc/thread/"})
        self.assertEqual(out["followed"][0]["projects"], ["shop"])
        self.assertNotIn(SECRET, raw)

    def test_plain_word_repo_names_need_the_owner(self):
        self.session("-Users-me-Developer", user("I want a verdict on this design"))
        self.assertEqual(self.urls(self.run_it()[1]), set())
        self.session("-Users-me-Developer", user("try someone/verdict"))
        self.assertEqual(self.urls(self.run_it()[1]), {"https://github.com/someone/verdict"})

    def test_plural_words_and_status_sections_dont_count(self):
        with open(self.index, "a") as f:
            f.write(json.dumps(item("https://github.com/someone/skills", title="skills")) + "\n")
            f.write(json.dumps(item("https://github.com/acme/tool-x", section="changelog", title="X")) + "\n")
            f.write(json.dumps(item("https://github.com/acme/tool-y", section="weekly", title="Y")) + "\n")
        self.session("-Users-me-Developer", user("update my skills, then upgrade tool-x and tool-y"))
        out = self.run_it(env={"index": {"status_sections": ["weekly"]}})[1]
        self.assertEqual(self.urls(out), set())

    def test_ignores_injected_text_tool_results_and_brief_runs(self):
        self.session("-Users-me-Developer",
                     user("Base directory for this skill: lot-map"),
                     user("<command-name>lot-map</command-name>"),
                     user([{"type": "tool_result", "content": "lot-map"}]),
                     {"type": "assistant", "timestamp": "2026-12-05T10:00:00Z",
                      "message": {"content": [{"type": "text", "text": "lot-map"}]}})
        self.session("-Users-me-agent-brief-runner-agent-brief", user("lot-map"))
        self.assertEqual(self.urls(self.run_it()[1]), set())

    def test_mentions_before_the_item_ran_or_outside_the_window_dont_count(self):
        self.session("-Users-me-Developer",
                     user("sandprobe?", ts="2026-12-05T10:00:00Z"),          # before its Dec 8 brief
                     user("lot-map again", ts="2026-11-01T10:00:00Z"))       # outside --days 7
        self.assertEqual(self.urls(self.run_it("--days", "7")[1]), set())

    def test_summary_counts_by_section(self):
        self.session("-Users-me-Developer", user("lot-map and sandprobe", ts="2026-12-09T08:00:00Z"))
        out = self.run_it("--days", "30")[1]
        self.assertEqual(out["by_section"], {"try": 2})
        self.assertEqual(out["items_in_window"], 4)


if __name__ == "__main__":
    unittest.main()
