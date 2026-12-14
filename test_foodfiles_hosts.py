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


if __name__ == "__main__":
    unittest.main()
