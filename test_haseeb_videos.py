import json, os, subprocess, sys, tempfile, time, unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "haseeb_videos.py"


class Queue(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        d = Path(self.t.name)
        self.root, self.base, self.review = d / "drive", d / "base", d / "review"
        (self.root / "inbox").mkdir(parents=True)
        self.env = {**os.environ, "HASEEB_ROOT": str(self.root), "HASEEB_BASE": str(self.base), "HASEEB_REVIEW": str(self.review)}

    def run_(self, *a, settle=0, ok=True):
        code = (f"import sys; sys.path.insert(0, {str(SCRIPT.parent)!r}); import haseeb_videos as h; "
                f"h.SETTLE_S={settle}; h.MIN_FREE_GB=self_min; h.uploaded=lambda p, n: UP; h.drop_local_copy=lambda p: None; h.send_mail=lambda *m: (print('MAIL', m), MAILOK)[1]; h.main(sys.argv[1:])").replace("self_min", str(getattr(self, "min_gb", 0))).replace("MAILOK", str(getattr(self, "mail_ok", True))).replace("UP;", f"{getattr(self, 'up', False)};")
        r = subprocess.run([sys.executable, "-c", code, *a], env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        return r.stdout

    def brief(self, name, text):
        (self.root / "inbox" / name).write_text(text)

    def video(self):
        p = Path(self.t.name) / "film.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=s=64x64:d=6", "-f", "lavfi", "-i", "sine=d=6",
                        "-shortest", str(p)], check=True)
        return p

    def state(self):
        return json.loads((self.base / "state.json").read_text())

    def age(self):
        st = self.state()
        next(iter(st["jobs"].values()))["beat"] = 0
        (self.base / "state.json").write_text(json.dumps(st))
        for p in Path(next(iter(st["jobs"].values()))["dir"]).rglob("*"):
            os.utime(p, (1, 1))

    def test_one_at_a_time_review_then_done_and_no_repeat(self):
        self.assertIn("EMPTY", self.run_("next"))
        self.brief("a.md", "one")
        self.assertIn("EMPTY", self.run_("next", settle=60))
        self.assertTrue(self.run_("next").startswith("START"))
        self.brief("b.md", "two")
        self.assertTrue(self.run_("next").startswith("BUSY"))
        bad = Path(self.t.name) / "bad.mp4"
        bad.write_text("x")
        self.run_("finish", str(bad), ok=False)
        job = Path(next(iter(self.state()["jobs"].values()))["dir"])
        film = self.video()
        self.assertIn("REVIEW", self.run_("finish", str(film)))
        self.assertTrue((self.review / "film.mp4").exists())
        self.assertFalse((self.root / "done" / "film.mp4").exists())
        self.assertFalse((job / "tmp").exists())
        self.assertTrue((job / "brief.md").exists() and film.exists())
        self.run_("review", "off")
        self.assertTrue(self.run_("next").startswith("START"))
        self.assertIn("DONE", self.run_("finish", str(film)))
        self.assertTrue((self.root / "done" / "film.mp4").exists())
        self.brief("a again.md", "one")
        self.assertIn("EMPTY", self.run_("next"))
        self.assertIn("already made", (self.root / "problem" / "a again - NOTE.txt").read_text())

    def test_voiceover_goes_with_its_brief(self):
        self.run_("review", "off")
        self.brief("Gym Ep1 brief.md", "Claude Code Production Master")
        self.brief("Sea Ep2.md", "a sea video")
        (self.root / "inbox" / "gym_ep1_voiceover.mp3").write_bytes(b"ID3 audio")
        out = self.run_("next")
        self.assertTrue(out.startswith("START"), out)
        info = json.loads(out.split("\n", 1)[1])
        self.assertEqual(info["original_name"], "Gym Ep1 brief.md")       # the older brief; its voiceover matched by name
        self.assertEqual([Path(v).name for v in info["voiceover"]], ["gym_ep1_voiceover.mp3"])
        self.assertTrue(Path(info["voiceover"][0]).read_bytes() == b"ID3 audio")
        self.assertIn("IS the narration", info["voiceover_rule"])
        self.assertFalse((self.root / "inbox" / "gym_ep1_voiceover.mp3").exists())
        self.assertTrue((self.root / "working" / "gym_ep1_voiceover.mp3").exists())
        self.assertIn("DONE", self.run_("finish", str(self.video())))
        self.assertTrue((self.root / "made" / "gym_ep1_voiceover.mp3").exists())
        info = json.loads(self.run_("next").split("\n", 1)[1])
        self.assertEqual((info["original_name"], info["voiceover"]), ("Sea Ep2.md", []))
        self.assertIn("No voiceover", info["voiceover_rule"])

    def test_gym_brief_waits_for_its_voiceover(self):
        self.brief("Gym Ep2.md", "flow_image prompts")
        self.assertIn("EMPTY", self.run_("next"))                         # no voiceover yet: wait for it
        self.env["HASEEB_WAIT_GYM"] = "0"
        out = self.run_("next")                                           # waited long enough: made with its own voice
        self.assertTrue(out.startswith("START"), out)
        self.assertEqual(json.loads(out.split("\n", 1)[1])["voiceover"], [])

    def test_only_brief_takes_any_voiceover_and_unsynced_audio_waits(self):
        self.brief("Gym Ep3.md", "Production Master")
        (self.root / "inbox" / "take 2.wav").write_bytes(b"RIFF")
        self.assertIn("EMPTY", self.run_("next", settle=60))              # still syncing
        info = json.loads(self.run_("next").split("\n", 1)[1])
        self.assertEqual([Path(v).name for v in info["voiceover"]], ["take 2.wav"])

    def test_dead_run_resumes_once_then_problem(self):
        self.brief("a.md", "one")
        self.run_("next")
        self.age()
        self.assertTrue(self.run_("next").startswith("RESUME"))
        self.assertTrue(self.run_("next").startswith("BUSY"))
        self.age()
        self.assertIn("EMPTY", self.run_("next"))
        self.assertTrue((self.root / "problem" / "a.md").exists())

    def test_hold_and_allow(self):
        self.brief("a.md", "one")
        self.assertIn('"flow_video_credits_ok": false', self.run_("next"))
        self.run_("hold", "needs 8 clips")
        self.assertTrue((self.root / "waiting" / "a.md").exists())
        self.run_("allow", "a.md")
        self.assertIn('"flow_video_credits_ok": true', self.run_("next"))

    def test_credits_for_every_brief(self):
        self.run_("credits", "on")
        self.brief("a.md", "one")
        self.assertIn('"flow_video_credits_ok": true', self.run_("next"))

    def test_deleted_from_mac_only_after_upload(self):
        self.run_("review", "off")
        self.brief("a.md", "one")
        self.run_("next")
        job = Path(next(iter(self.state()["jobs"].values()))["dir"])
        (job / "clips").mkdir()
        film = self.video().rename(job / "film.mp4")
        (job / "clips" / "c.mp4").write_text("x")
        (job / "plan.json").write_text("{}")
        outside = Path(self.t.name) / "keep.mp4"
        outside.write_text("x")
        (job / "link.mp4").symlink_to(outside)
        self.run_("finish", str(film))
        self.run_("next")
        self.assertTrue(film.exists())                      # not uploaded yet: nothing deleted
        self.up = True
        self.assertIn("CLEANED", self.run_("next"))
        self.assertEqual(sorted(p.name for p in job.rglob("*")), ["brief.md", "plan.json"])
        self.assertTrue(outside.exists() and (self.root / "done" / "film.mp4").exists())
        self.assertNotIn("CLEANED", self.run_("next"))

    def test_one_email_per_uploaded_video(self):
        self.run_("next")
        (self.root / "done" / "A film.mp4").write_text("x")
        (self.root / "done" / "credits.txt").write_text("x")
        self.up = True
        self.assertNotIn("MAIL", self.run_("next"))         # no address set
        self.run_("email", "nobody", ok=False)
        self.run_("email", "h@example.com")
        self.up = False
        self.assertNotIn("MAIL", self.run_("next"))         # still uploading
        self.up, self.mail_ok = True, False
        self.assertIn("EMAIL FAILED", self.run_("next"))
        self.mail_ok = True
        out = self.run_("next")
        self.assertIn("EMAILED Haseeb: A film", out)
        self.assertNotIn("credits.txt", out)
        self.assertNotIn("MAIL", self.run_("next"))

    def test_clean_up_refuses_other_folders(self):
        other = Path(self.t.name) / "other"
        other.mkdir()
        (other / "x.mp4").write_text("x")
        self.run_("next")
        st = self.state()
        st["to_clean"] = [{"dir": str(other), "files": []}]
        (self.base / "state.json").write_text(json.dumps(st))
        self.up = True
        self.run_("next")
        self.assertTrue((other / "x.mp4").exists())

    def test_low_disk_and_no_folder(self):
        self.brief("a.md", "one")
        self.min_gb = 10 ** 9
        self.assertTrue(self.run_("next").startswith("LOW_DISK"))
        self.assertTrue((self.root / "inbox" / "a.md").exists())
        self.env["HASEEB_ROOT"] = str(self.root) + "x"
        self.assertTrue(self.run_("next").startswith("NO_FOLDER"))


if __name__ == "__main__":
    unittest.main()
