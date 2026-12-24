"""Fixes from the 2026-12-24 audit: the shared vision pause, dead jobs, batch text, the stop handler and the scroll window."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import make_video as MV
import studio_mcp as SM
from ui import scene_list
from visual_qa import semantic


class VisionPause(unittest.TestCase):
    def test_two_failures_pause_every_scene_and_a_good_answer_ends_it(self):
        p = semantic._VisionPause()
        p.bad()
        self.assertFalse(p.active())
        p.bad()
        self.assertTrue(p.active())
        p.good()
        self.assertFalse(p.active())


class Jobs(unittest.TestCase):
    def test_a_finished_child_is_not_alive(self):
        proc = SM._spawn([sys.executable, "-c", "pass"])
        for _ in range(100):
            if not SM._alive(proc.pid):
                break
            time.sleep(0.1)
        self.assertFalse(SM._alive(proc.pid))

    def test_a_job_whose_app_is_gone_reads_failed_and_a_live_one_does_not(self):
        with tempfile.TemporaryDirectory() as d:
            job = Path(d) / "job_x.json"
            job.write_text("{}", encoding="utf-8")
            st = {"state": "running", "pid": 4242, "updated": time.time()}
            job.with_name("job_x.status.json").write_text(json.dumps(st), encoding="utf-8")
            with mock.patch.object(SM, "_alive", return_value=False):
                self.assertEqual(SM._closed_state(job, st)["state"], "failed")
            with mock.patch.object(SM, "_alive", return_value=True):
                self.assertEqual(SM._closed_state(job, st)["state"], "running")

    def test_batch_descriptions_keep_their_lines(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "b.csv"
            f.write_text('style,title,description\nwar,T,"One\nTwo\n#tag"\n', encoding="utf-8")
            self.assertEqual(MV.read_batch(f)[0]["description"], "One\nTwo\n#tag")

    @unittest.skipIf(os.name == "nt", "POSIX signals")
    def test_stopping_the_command_stops_the_app_it_started(self):
        with tempfile.TemporaryDirectory() as d:
            code = ("import signal,sys,time;from pathlib import Path;import make_video as M;"
                    "signal.signal(signal.SIGTERM,M._stop_with_app);"
                    f"p=M.start_app([sys.executable,'-c','import time;time.sleep(60)'],Path({str(d)!r})/'j.json');"
                    "print(p.pid,flush=True);time.sleep(60)")
            # the child app's cwd is the interpreter's folder, so only the parent needs the repository
            parent = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True, cwd=str(Path(__file__).parent))
            child = int(parent.stdout.readline())
            parent.terminate()
            parent.wait(30)
            parent.stdout.close()
            with self.assertRaises(ProcessLookupError):
                os.kill(child, 0)


class ScrollWindow(unittest.TestCase):
    def test_the_scroll_buffer_builds_fewer_rows_but_always_the_visible_ones(self):
        kw = dict(total=240, scroll_top_px=5200, viewport_h=520)
        small, full = scene_list.window_bounds(buffer=2, **kw), scene_list.window_bounds(**kw)
        self.assertLessEqual(small[0], 100)
        self.assertGreaterEqual(small[1], 110)
        self.assertLess(small[1] - small[0], full[1] - full[0])


class ProjectFile(unittest.TestCase):
    def setUp(self):
        import project_workspace as pw
        self.pw, self.dir = pw, tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.ws = pw.create_project("Keep me", projects_root=Path(self.dir.name))

    def test_a_full_disk_while_saving_keeps_the_old_project(self):
        before = self.ws.meta_path.read_bytes()
        with mock.patch.object(self.pw.os, "fsync", side_effect=OSError(28, "No space left on device")):
            with self.assertRaises(OSError):
                self.ws.set_quality_settings(export_4k=True)
        self.assertEqual(self.ws.meta_path.read_bytes(), before)
        self.assertEqual(list(self.ws.meta_path.parent.glob(".*.tmp")), [])
        self.assertIsNotNone(self.pw.load_project(self.ws.root))

    def test_saving_over_a_damaged_file_keeps_the_projects_identity(self):
        self.ws.meta_path.write_text('{"project_id": "x", "na', encoding="utf-8")
        self.ws.set_quality_settings(export_4k=True)
        self.assertIsNotNone(self.pw.load_project(self.ws.root))
        self.assertTrue(self.ws.meta_path.with_name(self.ws.meta_path.name + ".damaged").is_file())


class FlowReconnect(unittest.TestCase):
    def test_the_reconnect_wait_does_not_shorten_the_batch(self):
        src = (Path(__file__).parent / "providers" / "flow" / "provider.py").read_text(encoding="utf-8")
        self.assertEqual(src.count("deadline = time.monotonic() + 20"), 1)
        self.assertIn("replay_deadline = time.monotonic() + 20", src)


if __name__ == "__main__":
    unittest.main()
