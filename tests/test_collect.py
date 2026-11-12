import importlib, json, os, sys, unittest
sys.path.insert(0, os.path.dirname(__file__))
from helpers import REPO, shipped_config, temp_root
sys.path.insert(0, os.path.join(REPO, "scripts"))

CHANGELOG = "# Changelog\n\n## 2.0.2\n- b\n\n## 2.0.1\n- a\n"


def load_collect(cfg, state=None):
    root = temp_root(cfg)
    if state is not None:
        json.dump(state, open(os.path.join(root, "state.json"), "w"))
    os.environ["AGENT_BRIEF_ROOT"] = root
    for m in ("config", "collect"):
        sys.modules.pop(m, None)
    mod = importlib.import_module("collect")
    mod.fetch_changelog = lambda: CHANGELOG
    return mod


class CollectTest(unittest.TestCase):
    def tearDown(self):
        os.environ.pop("AGENT_BRIEF_ROOT", None)
        for m in ("config", "collect"):
            sys.modules.pop(m, None)

    def test_lists_come_from_config(self):
        cfg = shipped_config()
        cfg["sources"]["hn"]["queries"] = ["x"]
        cfg["sources"]["github"]["topics"] = ["t"]
        c = load_collect(cfg)
        self.assertEqual(c.HN_QUERIES, ["x"])
        self.assertEqual(c.GH_TOPICS, ["t"])
        self.assertEqual(c.SHOW_HN_MIN_POINTS, 5)

    def test_user_agent_is_generic(self):
        c = load_collect(shipped_config())
        self.assertEqual(c.UA["User-Agent"], "agent-brief-starter/1.0")

    def test_changelog_off_returns_empty(self):
        cfg = shipped_config()
        cfg["sources"]["claude_code_changelog"] = False
        self.assertEqual(load_collect(cfg).claude_code_releases(), [])

    def test_null_last_version_returns_latest_only(self):
        c = load_collect(shipped_config(), {"last_claude_code_version": None, "last_run": None})
        self.assertEqual([r["title"] for r in c.claude_code_releases()], ["Claude Code 2.0.2"])

    def test_known_last_version_returns_newer(self):
        c = load_collect(shipped_config(), {"last_claude_code_version": "2.0.1"})
        self.assertEqual([r["title"] for r in c.claude_code_releases()], ["Claude Code 2.0.2"])

    def test_missing_state_file_ok(self):
        self.assertEqual(len(load_collect(shipped_config()).claude_code_releases()), 1)

    def test_arg_defaults_from_config(self):
        cfg = shipped_config()
        cfg["sources"]["hn"]["hours"] = 12
        c = load_collect(cfg)
        self.assertEqual(c.parse_args([]).hours, 12)
        self.assertEqual(c.parse_args([]).gh_min_stars, 40)


if __name__ == "__main__":
    unittest.main()
