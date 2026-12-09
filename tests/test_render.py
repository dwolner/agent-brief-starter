import json, os, re, shutil, subprocess, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(__file__))
from helpers import REPO, filled, shipped_config, temp_root

FIXTURE = os.path.join(REPO, "tests", "fixtures", "2026-01-02.md")


def site_root(cfg):
    root = temp_root(cfg)
    os.makedirs(os.path.join(root, "briefs", "2026", "01"))
    os.makedirs(os.path.join(root, "index"))
    open(os.path.join(root, "index", "items.jsonl"), "w").close()
    shutil.copy(FIXTURE, os.path.join(root, "briefs", "2026", "01"))
    return root


def run(root, script, *args):
    env = {**os.environ, "AGENT_BRIEF_ROOT": root}
    return subprocess.run([sys.executable, os.path.join(REPO, "scripts", script), *args],
                          capture_output=True, text=True, env=env)


class RenderTest(unittest.TestCase):
    def test_links_use_config_repo(self):
        before = sorted(os.listdir(os.path.join(REPO, "site")))
        root = site_root(filled())
        md = os.path.join(root, "briefs", "2026", "01", "2026-01-02.md")
        for script in ("render.py", "render_email.py"):
            r = run(root, script, md)
            self.assertEqual(r.returncode, 0, r.stderr)
        for name in ("2026-01-02.html", "index.html", "email.html", "email.txt"):
            text = open(os.path.join(root, "site", name)).read()
            self.assertIn("github.com/someone/my-news/blob/main/briefs/2026/01/2026-01-02.md", text, name)
            owners = set(re.findall(r"github\.com/([\w.-]+/[\w.-]+)", text)) - {"heydamir/unslop", "example/fixture-tool"}
            self.assertEqual(owners, {"someone/my-news"}, name)
        self.assertEqual(sorted(os.listdir(os.path.join(REPO, "site"))), before, "render wrote into the real repo")

    def test_render_without_setup_says_run_setup(self):
        root = site_root(shipped_config())
        r = run(root, "render.py", os.path.join(root, "briefs", "2026", "01", "2026-01-02.md"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("run /setup", r.stderr)


class SendEmailTest(unittest.TestCase):
    def test_send_without_email_html_exits_0(self):
        root = tempfile.mkdtemp()
        r = run(root, "send_email.py")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("nothing to send", r.stdout)


if __name__ == "__main__":
    unittest.main()
