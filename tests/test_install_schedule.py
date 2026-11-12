import os, re, shutil, sys, tempfile, unittest
from datetime import datetime
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(__file__))
from helpers import REPO, filled
sys.path.insert(0, os.path.join(REPO, "scripts"))
import install_schedule as ins

CRON = re.compile(r"^([0-5]?\d) ([01]?\d|2[0-3]) \* \* \*$")


def la_is_dst():
    return bool(datetime.now(ZoneInfo("America/Los_Angeles")).dst())


class CronTest(unittest.TestCase):
    def test_cron_la_0600(self):
        self.assertEqual(ins.heartbeat_cron("America/Los_Angeles", "06:00"),
                         "30 15 * * *" if la_is_dst() else "30 16 * * *")

    def test_cron_kolkata_0600(self):
        self.assertEqual(ins.heartbeat_cron("Asia/Kolkata", "06:00"), "0 3 * * *")

    def test_cron_wraps_midnight(self):
        c = ins.heartbeat_cron("America/Los_Angeles", "23:00")
        self.assertRegex(c, CRON)
        self.assertEqual(c, "30 8 * * *" if la_is_dst() else "30 9 * * *")


class PlistTest(unittest.TestCase):
    def setUp(self):
        self.agents = tempfile.mkdtemp()
        self.repo = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.repo, ".github", "workflows"))
        shutil.copy(os.path.join(REPO, ".github", "workflows", "heartbeat.yml"),
                    os.path.join(self.repo, ".github", "workflows"))
        self.target = os.path.join(self.agents, "com.someone.agent-brief.plist")

    def test_render_plist(self):
        p = ins.render_plist("com.someone.agent-brief", "/tmp/my repo", "06:05")
        self.assertIn(ins.GENERATED_MARKER, p)
        self.assertIn("<string>/tmp/my repo/scripts/run-local.sh</string>", p)
        self.assertIn("<key>Hour</key><integer>6</integer>", p)
        self.assertIn("<key>Minute</key><integer>5</integer>", p)
        self.assertIn("/tmp/my repo/.run/logs/launchd.log", p)

    def test_refuses_foreign_plist(self):
        open(self.target, "w").write("<plist>someone else's job</plist>")
        with self.assertRaises(ins.InstallError):
            ins.install(filled(), self.repo, agents_dir=self.agents, load=False)
        self.assertEqual(open(self.target).read(), "<plist>someone else's job</plist>")

    def test_install_writes_label_from_github_user(self):
        label = ins.install(filled(), self.repo, agents_dir=self.agents, load=False)
        self.assertEqual(label, "com.someone.agent-brief")
        self.assertIn(ins.GENERATED_MARKER, open(self.target).read())

    def test_reinstall_own_plist(self):
        ins.install(filled(), self.repo, agents_dir=self.agents, load=False)
        cfg = filled(); cfg["schedule"]["time"] = "07:15"
        ins.install(cfg, self.repo, agents_dir=self.agents, load=False)
        self.assertIn("<key>Hour</key><integer>7</integer>", open(self.target).read())

    def test_rejects_unsafe_github_user(self):
        cfg = filled(); cfg["reader"]["github_user"] = "../evil"
        with self.assertRaises(ins.InstallError):
            ins.install(cfg, self.repo, agents_dir=self.agents, load=False)
        self.assertEqual(os.listdir(self.agents), [])

    def test_rewrites_heartbeat_cron_and_tz(self):
        cfg = filled(); cfg["schedule"]["timezone"] = "Asia/Kolkata"
        ins.install(cfg, self.repo, agents_dir=self.agents, load=False)
        hb = open(os.path.join(self.repo, ".github", "workflows", "heartbeat.yml")).read()
        self.assertIn('- cron: "0 3 * * *"', hb)
        self.assertIn("TZ: Asia/Kolkata", hb)


if __name__ == "__main__":
    unittest.main()


class HardeningTest(PlistTest):
    def test_bad_timezone_writes_nothing(self):
        cfg = filled(); cfg["schedule"]["timezone"] = "Not/AZone"
        with self.assertRaises(ins.InstallError):
            ins.install(cfg, self.repo, agents_dir=self.agents, load=False)
        self.assertEqual(os.listdir(self.agents), [])

    def test_trailing_newline_user_rejected(self):
        cfg = filled(); cfg["reader"]["github_user"] = "someone\n"
        with self.assertRaises(ins.InstallError):
            ins.install(cfg, self.repo, agents_dir=self.agents, load=False)

    def test_symlinked_heartbeat_refused(self):
        hb = os.path.join(self.repo, ".github", "workflows", "heartbeat.yml")
        outside = os.path.join(tempfile.mkdtemp(), "victim.yml")
        shutil.copy(hb, outside); os.remove(hb); os.symlink(outside, hb)
        before = open(outside).read()
        with self.assertRaises(ins.InstallError):
            ins.install(filled(), self.repo, agents_dir=self.agents, load=False)
        self.assertEqual(open(outside).read(), before)
        self.assertEqual(os.listdir(self.agents), [])

    def test_plist_written_by_replace_not_through_link(self):
        ins.install(filled(), self.repo, agents_dir=self.agents, load=False)
        self.assertFalse(os.path.islink(self.target))
