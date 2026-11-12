import os, sys, unittest
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
from helpers import ORIG_HN, ORIG_SUBS, REPO, filled, run_config_cli, shipped_config, temp_root
import config


class ConfigTest(unittest.TestCase):
    def test_shipped_config_has_current_sources(self):
        s = shipped_config()["sources"]
        self.assertEqual(s["reddit"]["subs"], ORIG_SUBS)
        self.assertEqual(s["hn"]["queries"], ORIG_HN)
        self.assertEqual((s["reddit"]["per_sub"], s["reddit"]["detail"], s["reddit"]["window"]), (12, 20, "day"))
        self.assertEqual((s["hn"]["hours"], s["hn"]["min_points"], s["hn"]["show_min_points"]), (36, 20, 5))
        self.assertEqual((s["github"]["days"], s["github"]["min_stars"]), (10, 40))
        self.assertTrue(s["claude_code_changelog"])

    def test_shipped_config_personal_fields_empty(self):
        c = shipped_config()
        self.assertEqual(c["repo"], "")
        self.assertEqual(c["reader"]["github_user"], "")
        self.assertEqual(c["schedule"]["time"], "06:00")
        self.assertEqual(c["model"], "claude-opus-5-5")

    def test_require_empty_repo_message(self):
        with self.assertRaises(config.ConfigError) as e:
            config.require(shipped_config(), "repo")
        self.assertIn("run /setup", str(e.exception))

    def test_check_cli_fails_on_shipped_config(self):
        r = run_config_cli(temp_root(shipped_config()), "--check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("run /setup", r.stderr)

    def test_check_cli_fails_on_invalid_json(self):
        root = temp_root({})
        open(os.path.join(root, "brief.config.json"), "w").write('{"repo": ')
        r = run_config_cli(root, "--check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("brief.config.json", r.stderr)

    def test_check_fails_when_subs_not_list(self):
        cfg = filled(); cfg["sources"]["reddit"]["subs"] = "ClaudeCode"
        self.assertEqual(run_config_cli(temp_root(cfg), "--check").returncode, 1)

    def test_check_fails_on_bad_time(self):
        cfg = filled(); cfg["schedule"]["time"] = "6am"
        self.assertEqual(run_config_cli(temp_root(cfg), "--check").returncode, 1)

    def test_check_passes_when_filled(self):
        r = run_config_cli(temp_root(filled()), "--check")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_get_cli(self):
        r = run_config_cli(temp_root(filled()), "--get", "schedule.timezone")
        self.assertEqual(r.stdout.strip(), "America/Los_Angeles")

    def test_repo_url(self):
        self.assertEqual(config.repo_url(filled()), "https://github.com/someone/my-news")


if __name__ == "__main__":
    unittest.main()


class TimezoneCheckTest(unittest.TestCase):
    def test_check_fails_on_unknown_timezone(self):
        cfg = filled(); cfg["schedule"]["timezone"] = "Not/AZone"
        r = run_config_cli(temp_root(cfg), "--check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("timezone", r.stderr)

    def test_check_fails_on_path_timezone(self):
        cfg = filled(); cfg["schedule"]["timezone"] = "../../etc/passwd"
        self.assertEqual(run_config_cli(temp_root(cfg), "--check").returncode, 1)


class SourcesCheckTest(unittest.TestCase):
    def check(self, mutate):
        cfg = filled(); mutate(cfg["sources"])
        return run_config_cli(temp_root(cfg), "--check")

    def test_missing_hn_section_fails(self):
        r = self.check(lambda s: s.pop("hn"))
        self.assertEqual(r.returncode, 1); self.assertIn("sources.hn", r.stderr)

    def test_string_instead_of_list_fails(self):
        r = self.check(lambda s: s["github"].update(topics="mcp"))
        self.assertEqual(r.returncode, 1); self.assertIn("sources.github.topics", r.stderr)

    def test_non_int_number_fails(self):
        self.assertEqual(self.check(lambda s: s["hn"].update(hours="36")).returncode, 1)

    def test_empty_lists_allowed(self):
        r = self.check(lambda s: (s["reddit"].update(subs=[]), s["hn"].update(queries=[])))
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_blank_entry_fails(self):
        self.assertEqual(self.check(lambda s: s["reddit"].update(subs=["ClaudeCode", ""])).returncode, 1)
