import json, os, tempfile, time, unittest
from pathlib import Path
from unittest import mock

import haseeb_helper as hh
import haseeb_videos as hv

NEXT = f"{hh.sys.executable} {hh.REPO / 'haseeb_videos.py'}"


class Helper(unittest.TestCase):
    """A shell script plays Claude; everything else is the real helper and the real queue."""

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        d = Path(t.name)
        self.root, base = d / "drive", d / "base"
        (self.root / "inbox").mkdir(parents=True)
        env = {"HASEEB_ROOT": str(self.root), "HASEEB_BASE": str(base), "HASEEB_REVIEW": str(d / "review")}
        self.starts, self.script, self.ok = 0, "true", True
        for p in (mock.patch.dict(os.environ, env), mock.patch.object(hv, "BASE", base), mock.patch.object(hh, "claude", lambda: "/bin/sh"),
                  mock.patch.object(hh, "signed_in", lambda e: self.ok), mock.patch.object(hh, "command", self.fake),
                  mock.patch.object(hh.subprocess, "run", self.no_popups(hh.subprocess.run))):
            p.start()
            self.addCleanup(p.stop)

    def no_popups(self, real):
        return lambda a, *k, **kw: None if a[0] == "osascript" else real(a, *k, **kw)

    def fake(self, exe):
        self.starts += 1
        return ["/bin/sh", "-c", self.script + "; exit 0", hh.MARK]

    def brief(self, name="a.md", text="one"):
        p = self.root / "inbox" / name
        p.write_text(text)
        hv.SETTLE_S = 0
        os.environ["HASEEB_SETTLE"] = "0"

    def tick(self, wait=True):
        hh.tick()
        pid = hh.load().get("pid")
        if wait and pid:
            os.waitpid(pid, 0)

    def later(self):
        st = hh.load()
        st["not_before"] = 0
        hh.save(st)

    def test_empty_inbox_never_starts_claude(self):
        for _ in range(3):
            self.tick()
        self.assertEqual(self.starts, 0)

    def test_one_run_at_a_time(self):
        self.brief()
        self.script = f"{NEXT} next; sleep 4"
        self.tick(wait=False)
        time.sleep(1.5)
        self.tick(wait=False)
        self.assertEqual(self.starts, 1)
        os.waitpid(hh.load()["pid"], 0)

    def test_finished_then_next_brief(self):
        self.brief("a.md", "one")
        self.brief("b.md", "two")
        self.script = f"{NEXT} next; {NEXT} hold reason"
        self.tick()
        self.tick()                                      # sees the first is over and starts the second at once
        self.assertEqual(self.starts, 2)
        self.tick()
        self.assertEqual((self.starts, hh.load()["fails"]), (2, 0))

    def test_usage_limit_is_free_and_waits(self):
        self.brief()
        self.script = f"{NEXT} next; echo \"You've hit your 5-hour limit\""
        for n in range(1, 6):
            self.tick()
            self.tick()                                  # must not start again before the wait is over
            self.assertEqual(self.starts, n)
            self.later()
        self.assertEqual(hv.load()["job"]["tries"], 1)

    def test_real_failures_end_in_problem(self):
        self.brief()
        self.script = f"{NEXT} next"
        for _ in range(4):
            self.tick()
            self.tick()
            self.later()
        self.tick()
        self.assertTrue((self.root / "problem" / "a.md").exists())
        self.assertEqual(self.starts, 3)

    def test_not_signed_in_keeps_the_brief(self):
        self.brief()
        self.ok = False
        self.tick()
        self.assertEqual(self.starts, 0)
        self.assertTrue((self.root / "inbox" / "a.md").exists())


if __name__ == "__main__":
    unittest.main()
