import json, os, subprocess, tempfile, time, unittest
from pathlib import Path
from unittest import mock

import haseeb_helper as hh
import haseeb_videos as hv

Q = f"{hh.sys.executable} {hh.REPO / 'haseeb_videos.py'}"


class Helper(unittest.TestCase):
    """Shell scripts play Claude; everything else is the real helper and the real queue."""

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        d = Path(t.name)
        self.root, self.base = d / "drive", d / "base"
        (self.root / "inbox").mkdir(parents=True)
        env = {"HASEEB_ROOT": str(self.root), "HASEEB_BASE": str(self.base), "HASEEB_MIN_FREE_GB": "-1000000", "HASEEB_REVIEW": str(d / "review"), "HASEEB_SETTLE": "0"}
        self.starts, self.script, self.ok = [], "true", True
        for p in (mock.patch.dict(os.environ, env), mock.patch.object(hv, "BASE", self.base), mock.patch.object(hv, "SETTLE_S", 0), mock.patch.object(hv, "MIN_FREE_GB", -10**6),
                  mock.patch.object(hh, "claude", lambda: "/bin/sh"), mock.patch.object(hh, "signed_in", lambda e: self.ok),
                  mock.patch.object(hh, "command", self.fake), mock.patch.object(hh.subprocess, "run", self.no_popups(hh.subprocess.run))):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.wait_all)

    def no_popups(self, real):
        return lambda a, *k, **kw: None if a[0] == "osascript" else real(a, *k, **kw)

    def fake(self, exe):
        self.starts.append(1)
        return ["/bin/sh", "-c", self.script + "; exit 0"]

    def brief(self, name="a.md", text=None):
        (self.root / "inbox" / name).write_text(text or name)
        time.sleep(0.02)

    def running(self):
        return [r for r in hh.load().get("runs", {}).values() if r.get("pid") and hh.alive(r["pid"], r.get("started", 0))]

    def wait_all(self):
        for r in hh.load().get("runs", {}).values():
            if r.get("pid"):
                try:
                    os.waitpid(r["pid"], 0)
                except ChildProcessError:
                    pass

    def later(self):
        st = hh.load()
        for r in st.get("runs", {}).values():
            r["not_before"] = 0
        hh.save(st)

    def test_empty_inbox_never_starts_claude(self):
        for _ in range(3):
            hh.tick()
        self.assertEqual(len(self.starts), 0)

    def test_two_at_once_third_waits_for_a_free_slot(self):
        for n in "abc":
            self.brief(f"{n}.md")
        self.script = f"{Q} next; sleep 2; {Q} hold done"
        hh.tick()
        hh.tick()
        self.assertEqual((len(self.starts), len(self.running())), (2, 2))
        self.assertEqual(sorted(j["brief"] for j in hv.load()["jobs"].values()), ["a.md", "b.md"])
        self.wait_all()
        hh.tick()                                         # both ended: the third starts at once
        self.assertEqual(len(self.starts), 3)
        self.wait_all()
        hh.tick()
        self.assertEqual(sorted(p.name for p in (self.root / "waiting").glob("?.md")), ["a.md", "b.md", "c.md"])

    def test_each_run_works_on_its_own_job(self):
        self.brief("a.md")
        self.brief("b.md")
        self.script = f"{Q} next > \"$HASEEB_JOB.out\"; {Q} hold \"$HASEEB_JOB\""
        hh.tick()
        self.wait_all()
        hh.tick()
        notes = {p.read_text().strip() for p in (self.root / "waiting").glob("*NOTE.txt")}
        self.assertEqual(len(notes), 2)
        for jid in notes:
            self.assertIn('"job_id": "%s"' % jid, (hh.REPO / f"{jid}.out").read_text())
            (hh.REPO / f"{jid}.out").unlink()

    def test_parallel_one_means_one_at_a_time(self):
        st = hh.load(); st["parallel"] = 1; hh.save(st)
        self.brief("a.md"); self.brief("b.md")
        self.script = f"{Q} next; sleep 2"
        hh.tick(); hh.tick()
        self.assertEqual(len(self.starts), 1)

    def test_usage_limit_is_free_and_waits(self):
        self.brief()
        self.script = f"{Q} next; echo \"You've hit your 5-hour limit\""
        for n in range(1, 5):
            hh.tick()
            self.wait_all()
            hh.tick()                                     # sees it end; must not start again before the wait is over
            self.assertEqual(len(self.starts), n)
            self.later()
        self.assertEqual(next(iter(hv.load()["jobs"].values()))["tries"], 1)

    def test_real_failures_end_in_problem_after_two_tries(self):
        self.brief()
        self.script = f"{Q} next"
        for _ in range(4):
            hh.tick()
            self.wait_all()
            self.later()
        hh.tick()
        self.assertTrue((self.root / "problem" / "a.md").exists())
        self.assertEqual(len(self.starts), 2)
        self.assertEqual(hv.load()["jobs"], {})

    def test_not_signed_in_keeps_the_brief(self):
        self.brief()
        self.ok = False
        hh.tick()
        self.assertEqual(len(self.starts), 0)
        self.assertTrue((self.root / "inbox" / "a.md").exists())

    def test_older_run_without_job_id_keeps_its_slot_and_its_commands(self):
        self.brief("a.md")
        env = {k: v for k, v in os.environ.items() if k != "HASEEB_JOB"}
        self.assertIn("START", subprocess.run(Q.split() + ["next"], capture_output=True, text=True, env=env).stdout)
        self.brief("b.md"); self.brief("c.md")
        self.script = f"{Q} next; sleep 2"
        hh.tick()
        self.assertEqual(len(self.starts), 1)             # a.md is still being made by the older run
        r = subprocess.run(Q.split() + ["hold", "older"], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.root / "waiting" / "a.md").exists())

    def test_old_one_run_state_is_taken_over(self):
        self.brief("a.md")
        env = {k: v for k, v in os.environ.items() if k != "HASEEB_JOB"}
        subprocess.run(Q.split() + ["next"], capture_output=True, env=env)
        child = subprocess.Popen(["sleep", "3"])
        self.addCleanup(child.wait)
        hh.save({"sha": "f" * 64, "pid": child.pid, "out": "x", "started": time.time()})
        self.brief("b.md"); self.brief("c.md")
        self.script = f"{Q} next; sleep 1"
        hh.tick()
        st = hh.load()
        self.assertNotIn("pid", st)
        self.assertEqual(len(self.starts), 1)
        jid = next(j for j, job in hv.load()["jobs"].items() if job["brief"] == "a.md")
        self.assertEqual(st["runs"][jid]["pid"], child.pid)

    def test_only_one_heavy_render_at_a_time(self):
        env = {**os.environ, "HASEEB_HEAVY_WAIT": "1"}
        first = subprocess.Popen(Q.split() + ["heavy", "sleep", "3"], env=env)
        time.sleep(0.8)
        second = subprocess.run(Q.split() + ["heavy", "true"], capture_output=True, text=True, env=env)
        first.wait()
        self.assertEqual((second.returncode, first.returncode), (75, 0))
        self.assertIn("BUSY", second.stdout)
        self.assertEqual(subprocess.run(Q.split() + ["heavy", "true"], env=env).returncode, 0)

    def test_a_failed_check_is_remembered_until_one_works(self):
        with mock.patch.object(hh, "tick", side_effect=RuntimeError("x\nOSError: no")), self.assertRaises(RuntimeError):
            hh.safe_tick()
        self.assertEqual(hh.load()["error"]["text"], "OSError: no")
        hh.safe_tick()
        self.assertNotIn("error", hh.load())

    def test_closed_google_drive_is_opened_again(self):
        calls = []
        fake = lambda a, *k, **kw: calls.append(a) or mock.Mock(returncode=1 if a[0] == "pgrep" else 0)
        with mock.patch.object(hh.subprocess, "run", fake):
            hh.keep_drive_open()
        self.assertEqual(calls[1], ["open", "-g", "-a", "Google Drive"])
        calls.clear()
        with mock.patch.object(hh.subprocess, "run", lambda a, *k, **kw: calls.append(a) or mock.Mock(returncode=0)):
            hh.keep_drive_open()
        self.assertEqual(len(calls), 1)

    def test_oldest_video_full_power_newer_in_background(self):
        def pri(pid):
            return int(subprocess.run(["ps", "-o", "pri=", "-p", str(pid)], capture_output=True, text=True).stdout)
        old, new = subprocess.Popen(["sleep", "8"]), None
        time.sleep(1.2)
        new = subprocess.Popen(["/bin/sh", "-c", "sleep 1; sleep 8"])
        for c in (old, new):
            self.addCleanup(c.wait)
            self.addCleanup(c.kill)
        q = {"jobs": {"o": {"brief": "o.md", "dir": "/x/old_job"}, "n": {"brief": "n.md", "dir": "/x/new_job"}}}
        st = {"runs": {"o": {"pid": old.pid, "started": time.time() - 1.2}, "n": {"pid": new.pid, "started": time.time()}}}
        hh.prioritise(st, q)
        self.assertEqual((pri(old.pid), pri(new.pid)), (31, 4))
        time.sleep(1.4)                                   # what the background run starts later is in the background too
        kid = int(subprocess.run(["pgrep", "-P", str(new.pid)], capture_output=True, text=True).stdout.split()[0])
        self.assertEqual(pri(kid), 4)
        del q["jobs"]["o"]                                # the older video is finished
        hh.prioritise(st, q)
        self.assertEqual((pri(new.pid), pri(kid)), (31, 31))
        self.assertFalse(st["runs"]["n"]["bg"])

    def test_macos_may_download_online_only_briefs(self):
        self.assertIs(hh.plist()["MaterializeDatalessFiles"], True)

    def test_alive_follows_the_real_run_not_its_name(self):
        child = subprocess.Popen(["sleep", "5"])
        self.assertTrue(hh.alive(child.pid, time.time()))
        self.assertFalse(hh.alive(child.pid, time.time() - 3600))
        child.kill(); child.wait()
        self.assertFalse(hh.alive(child.pid, time.time()))


if __name__ == "__main__":
    unittest.main()
