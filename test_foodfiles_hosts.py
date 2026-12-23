"""Food Files owner fixes 2026-12-14: hosts from the CSV, host words never cut, one host background, relevant real imagery."""
import json, tempfile, unittest
from pathlib import Path
from unittest import mock

from foodfiles import csvplan, host as H, runner as R, sources as S


class CsvHosts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); root = Path(self.tmp.name)
        self.p = [mock.patch.object(H, "HOSTS", root / "hosts"), mock.patch.object(H, "SHIPPED", root / "shipped")]
        for x in self.p: x.start()
        for key, name in (("mia", "Mia"), ("saad_ali", "Saad Ali")):
            d = root / "hosts" / key; d.mkdir(parents=True); (d / "host.json").write_text(json.dumps({"name": name}))

    def tearDown(self):
        for x in self.p: x.stop()
        self.tmp.cleanup()

    def test_column_read(self):
        rows, _ = csvplan.read("line,shot,host\nHello there friends.,host,Mia\nNext line.,,\n")
        self.assertEqual(rows[0]["host"], "Mia")

    def test_csv_decides_the_hosts(self):
        rows = [{"line": "a", "host": ""}, {"line": "b", "host": "Saad Ali"}, {"line": "c", "host": "mia"}, {"line": "d", "host": "Nobody"}]
        main, used = R.csv_hosts(rows, "theo", log=lambda m: None)
        self.assertEqual(main, "saad_ali"); self.assertEqual(list(used), ["saad_ali", "mia"])
        self.assertEqual([r["host"] for r in rows], ["saad_ali", "saad_ali", "mia", "saad_ali"])

    def test_no_host_column_keeps_the_page_host(self):
        rows = [{"line": "a"}, {"line": "b"}]
        main, used = R.csv_hosts(rows, "mia", log=lambda m: None)
        self.assertEqual((main, list(used)), ("mia", ["mia"])); self.assertEqual({r["host"] for r in rows}, {"mia"})


class WordsNotCut(unittest.TestCase):
    LINE = "Nobody checked the label until it was far too late"

    def test_whole_line(self):
        heard = [[w.lower(), i * 0.3, i * 0.3 + 0.25] for i, w in enumerate(self.LINE.split())]
        self.assertTrue(R.says_whole("x.mp4", self.LINE, heard=heard, length=5.0))

    def test_stopped_early(self):
        heard = [[w.lower(), i * 0.4, i * 0.4 + 0.3] for i, w in enumerate(self.LINE.split()[:6])]
        self.assertFalse(R.says_whole("x.mp4", self.LINE, heard=heard, length=5.0))

    def test_last_word_cut_at_clip_end(self):
        ws = self.LINE.split()[:-1]
        heard = [[w.lower(), i * 0.48, i * 0.48 + 0.4] for i, w in enumerate(ws)]
        heard[-1][2] = 4.97
        self.assertFalse(R.says_whole("x.mp4", self.LINE, heard=heard, length=5.0))


class OneBackground(unittest.TestCase):
    def test_set_picture_only_and_new_keys(self):
        with tempfile.TemporaryDirectory() as t:
            por, st = Path(t) / "portrait.png", Path(t) / "set.png"; por.write_bytes(b"p"); st.write_bytes(b"s")
            meta = {"name": "Mia", "portrait": str(por), "set_image": str(st)}
            with mock.patch("prepper_host.host.HOSTS", Path(t) / "h"):
                refs = H.clip_refs(meta)
                self.assertEqual(len(refs), 1); self.assertTrue(refs[0].endswith("set.png"))
                self.assertEqual(len(H.clip_refs({"name": "Mia", "portrait": str(por)})), 1)
            self.assertNotEqual(H.clip_meta(meta)["name"], "Mia")
            self.assertEqual(H.clip_meta({"name": "Mia"})["name"], "Mia")


class RelevantImagery(unittest.TestCase):
    def cand(self, title, desc=""):
        return {"licence": "CC BY-SA 4.0", "mime": "image/jpeg", "width": 2000, "height": 1500, "title": f"File:{title}.jpg",
                "description": desc, "categories": ""}

    def test_one_shared_word_is_not_enough(self):
        with mock.patch.object(S, "_war", return_value=mock.Mock(acceptable_licence=lambda l: True)):
            self.assertIsNone(S.pick_commons("Lucky Charms cereal", [self.cand("Silver charms bracelet", "lucky")]))
            self.assertIsNotNone(S.pick_commons("Lucky Charms cereal", [self.cand("Lucky Charms cereal box")]))


class HostOnlyWhereTheCsvSays(unittest.TestCase):
    """Owner 2026-12-23 (FOOD_TEST.mp4 00:38): two host rows in the CSV, three host clips in the video."""
    CSV = ("line,shot,item,name,visual\n"
           "This bottle of olive oil is probably fake.,host,,,\n"
           "Number three is the olive oil on your shelf.,number,3,OLIVE OIL,\n"
           "It is pressed from ripe olives picked,scene,,,olive trees\n"
           "from sunny groves.,scene,,,a sunny olive grove\n"
           "Then the inspectors opened the barrels one by one.,,,,\n"
           "And that is when the whole story fell apart.,host,,,\n"
           "The factory closed the same week.,,,,\n")

    def _direct(self, rows):
        from foodfiles import director
        toks = [w for r in rows for w in r["line"].split()]
        words = [{"word": w, "start": i * 0.4, "end": i * 0.4 + 0.35} for i, w in enumerate(toks)]
        return director.direct(rows, words, len(toks) * 0.4)

    def test_two_host_rows_two_host_moments(self):
        from prepper_host import flowvoice as fv
        rows, _ = csvplan.read(self.CSV)
        before = [r["shot"] for r in rows]
        self.assertTrue(R.csv_places_host(rows, log=lambda m: None))
        self.assertEqual([r["shot"] for r in rows], before)
        spec = self._direct(rows)
        self.assertEqual({s["row"] for s in spec["shots"] if s["kind"] in R.HOSTY}, {0, 5})
        rows2 = fv.split_rows(rows, spec)              # the rows the talking clips are made from
        self.assertEqual([r["line"] for r in rows2 if r.get("say")], [rows[0]["line"], rows[5]["line"]])
        spec2 = self._direct(rows2)
        self.assertEqual(sum(1 for s in spec2["shots"] if s["kind"] in R.HOSTY), 2)
        self.assertTrue(all(s.get("pic") for s in spec2["shots"] if s["kind"] == "scene"))

    def test_named_shots_are_never_changed_without_host_rows(self):
        rows, _ = csvplan.read("line,shot\nA first line about old candy.,scene\nNumber two is the gum.,number\nIt was pink.,scene\nThen it sold.,\n")
        self.assertFalse(R.csv_places_host(rows, log=lambda m: None))
        out = R.host_rhythm(rows, log=lambda m: None, only_empty=True)
        self.assertEqual([r["shot"] for r in out[:3]], ["scene", "number", "scene"])

    def test_plan_uses_it_and_the_page_host(self):
        """plan() end to end (no Flow, no network): empty host column -> the page's host, only the CSV's host rows."""
        from PIL import Image
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            Image.new("RGB", (64, 64), "red").save(root / "me.png")
            (root / "food.csv").write_text(self.CSV, encoding="utf-8")
            def voice(body, *_a):
                ws = [{"word": w, "start": i * 0.4, "end": i * 0.4 + 0.35} for i, w in enumerate(body.split())]
                return {"path": str(root / "v.wav"), "words": ws, "duration": len(ws) * 0.4}
            with mock.patch.object(H, "HOSTS", root / "hosts"), mock.patch.object(R, "_voice", voice), \
                    mock.patch.object(R, "fetch_real", lambda *a, **k: {}):
                key = H.import_picture(root / "me.png", "Saad")
                logs = []
                r = R.plan(csv_path=str(root / "food.csv"), host=key, talking=True, use_flow=False, wall_pct=0, log=logs.append)
            self.assertEqual(r["spec"]["host"]["name"], "Saad")
            self.assertEqual(r["spec"]["host"]["set_image"], r["spec"]["host"]["portrait"])     # his own background
            self.assertEqual({s["row"] for s in r["spec"]["shots"] if s["kind"] in R.HOSTY} - {0, 5}, set())
            self.assertEqual(r["spec"]["brand"], "FOOD TALKS")
            self.assertTrue(any("host: Saad (his own picture's background)" in m for m in logs))


class UploadedHostSurvivesUpdates(unittest.TestCase):
    def test_installed_app_keeps_hosts_outside_itself(self):
        import sys
        from prepper_host import host as P
        self.assertEqual(P.hosts_dir("foodfiles"), P.ROOT / "out" / "foodfiles" / "hosts")
        with mock.patch.object(sys, "frozen", True, create=True):
            a, b = P.hosts_dir("foodfiles"), P.hosts_dir("prepper_host")
        self.assertNotIn(P.ROOT, a.parents)
        self.assertNotEqual(a, b)

    def test_page_never_swaps_a_missing_host_for_theo(self):
        from ui import foodfiles_section as fs
        app = mock.Mock(_ff_running=False)
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "a.csv"; f.write_text("line\nhi\n")
            picks = {"csv": str(f), "script": "", "voice": "", "host": "Gone Host"}
            with mock.patch.object(fs, "_picks", return_value=picks), mock.patch.object(fs, "_runner") as rn, \
                    mock.patch("tkinter.messagebox.showerror") as err:
                fs.on_generate(app)
        self.assertIn("Gone Host", err.call_args[0][1])
        rn.assert_not_called()

    def test_last_host_is_the_next_projects_default(self):
        from ui import foodfiles_section as fs
        with tempfile.TemporaryDirectory() as t, mock.patch.object(H, "HOSTS", Path(t) / "hosts"), \
                mock.patch.dict(fs.HOSTS, {"Saad": "saad"}):
            self.assertEqual(fs._last_host(), next(iter(fs.HOSTS)))
            fs._remember_host("saad")
            self.assertEqual(fs._last_host(), "Saad")


if __name__ == "__main__":
    unittest.main()
