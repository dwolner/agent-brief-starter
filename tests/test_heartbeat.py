import json, os, subprocess, sys, unittest
from datetime import date, datetime, timezone
sys.path.insert(0, os.path.dirname(__file__))
from helpers import REPO, filled, shipped_config, temp_root
sys.path.insert(0, os.path.join(REPO, "scripts"))
import heartbeat


def run(root, now, **env):
    e = {k: v for k, v in os.environ.items() if not k.startswith(("SMTP_", "RESEND_", "NOTIFY_", "DAY"))}
    e.update({"AGENT_BRIEF_ROOT": root, "AGENT_BRIEF_DRY_SEND": "1", "HEARTBEAT_NOW": now,
              "NOTIFY_TO": "a@example.com", "SMTP_USER": "u@example.com", "SMTP_PASS": "x", **env})
    return subprocess.run([sys.executable, os.path.join(REPO, "scripts", "heartbeat.py")],
                          capture_output=True, text=True, env=e)


def with_brief(cfg, day):
    root = temp_root(cfg)
    d = os.path.join(root, "briefs", day[:4], day[5:7]); os.makedirs(d)
    open(os.path.join(d, f"{day}.md"), "w").write("x")
    return root


class BriefDayTest(unittest.TestCase):
    def test_late_run_checks_the_run_day_not_tomorrow(self):
        now = datetime(2026, 11, 13, 9, 30, tzinfo=timezone.utc)  # 01:30 Nov 13 in LA, 2.5h after a 23:00 run
        self.assertEqual(heartbeat.brief_day(now, "America/Los_Angeles"), date(2026, 11, 12))

    def test_morning_run(self):
        now = datetime(2026, 11, 12, 16, 30, tzinfo=timezone.utc)
        self.assertEqual(heartbeat.brief_day(now, "America/Los_Angeles"), date(2026, 11, 12))


class HeartbeatRunTest(unittest.TestCase):
    NOW = "2026-11-13T09:30:00+00:00"

    def la_late(self):
        c = filled(); c["schedule"]["time"] = "23:00"; return c

    def test_fresh_template_skips_quietly(self):
        r = run(temp_root(shipped_config()), self.NOW)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("not set up yet", r.stdout)
        self.assertNotIn("dry-send", r.stdout)

    def test_late_run_brief_present_no_alert(self):
        r = run(with_brief(self.la_late(), "2026-11-12"), self.NOW)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("dry-send", r.stdout)

    def test_missing_brief_alerts(self):
        r = run(temp_root(self.la_late()), self.NOW)
        self.assertIn("dry-send via smtp: Agent Brief missing for Thu Nov 12", r.stdout)

    def test_broken_filled_config_alerts(self):
        c = filled(); c["schedule"]["timezone"] = "Not/AZone"
        r = run(temp_root(c), self.NOW)
        self.assertIn("dry-send via smtp: Agent Brief config problem", r.stdout)
        self.assertIn("timezone", r.stdout)

    def test_unparseable_config_alerts(self):
        root = temp_root({}); open(os.path.join(root, "brief.config.json"), "w").write('{"repo": ')
        self.assertIn("Agent Brief config problem", run(root, self.NOW).stdout)

    def test_resend_only_sender_works(self):
        r = run(temp_root(self.la_late()), self.NOW, SMTP_PASS="", RESEND_API_KEY="k")
        self.assertIn("dry-send via resend: Agent Brief missing", r.stdout)

    def test_day_override(self):
        r = run(temp_root(self.la_late()), self.NOW, DAY="2020-01-01")
        self.assertIn("Agent Brief missing for Wed Jan 1", r.stdout)


if __name__ == "__main__":
    unittest.main()
