"""Owner 2026-12-17: an uploaded host keeps his own background (Food Files too); clip accounts skip empty ones."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image


class FoodFilesUploadedHostAsIs(unittest.TestCase):
    def test_uploaded_host_uses_his_picture_as_the_set(self):
        from foodfiles import host as ff
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "me.png"
            Image.new("RGB", (64, 64), "red").save(src)
            with mock.patch.object(ff, "HOSTS", Path(td) / "hosts"):
                key = ff.import_picture(src, "Saad")
                meta = ff.load(key)
                self.assertTrue(meta["background_as_is"])
                self.assertEqual(meta["set_image"], meta["portrait"])
                self.assertEqual(meta["set"], "")
                self.assertEqual(ff.pack_jobs(meta), [])            # no Flow-made studio behind him
                self.assertIn("same background", ff.place(meta))
                for prompt in ff.pose_jobs(meta).values():
                    self.assertNotIn("walnut desk", prompt)

    def test_theo_keeps_his_studio(self):
        from foodfiles import host as ff
        meta = ff.load("theo")
        self.assertFalse(meta.get("background_as_is"))


class PrepperClipRefs(unittest.TestCase):
    def test_set_host_clip_gets_the_set_picture_only(self):
        from prepper_host import host as ph
        meta = {"name": "Dale", "portrait": "/x/portrait.png", "set_image": "/x/set.png"}
        with mock.patch.object(ph, "refs", side_effect=lambda m: [k for k in ("portrait", "set_image") if m.get(k)]):
            self.assertEqual(ph.clip_refs(meta), ["set_image"])
            self.assertEqual(ph.clip_refs(dict(meta, background_as_is=True)), ["portrait", "set_image"])


class ClipAccountsSkipEmpty(unittest.TestCase):
    def test_engine_marked_empty_account_is_not_picked(self):
        from prepper_host import flow
        later = (time.time() + 3600) * 1000
        accs = [{"id": "aaaaaaaa1", "label": "A", "videoJobs": 0, "outOfCredits": {"video": later}},
                {"id": "bbbbbbbb2", "label": "B", "videoJobs": 9}]
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "accounts.json"
            p.write_text(json.dumps({"accounts": accs}))
            with mock.patch.object(flow, "no_credit_accounts", return_value=set()):
                ids, _ = flow.balanced_accounts(2, path=p)
        self.assertEqual(ids, ["bbbbbbbb2"])


if __name__ == "__main__":
    unittest.main()


class VoiceoverPiecesOwnWords(unittest.TestCase):
    """food_test 01:28: a line next to a host clip must not start inside the line before it."""
    def test_drifted_count_still_finds_each_line(self):
        from prepper_host import flowvoice as fv
        rows = [{"line": "It sold 2 million boxes. Case closed."},
                {"line": "Then the letters started arriving."}]
        heard = "it sold two million boxes case closed then the letters started arriving".split()
        words = [{"word": w, "start": i * 0.5, "end": i * 0.5 + 0.4} for i, w in enumerate(heard)]
        spans = fv.line_spans(rows, words)
        self.assertEqual(heard[spans[0][1]], "closed")
        self.assertEqual(heard[spans[1][0]], "then")


class FoodFilesBrandAndBackgroundSwitch(unittest.TestCase):
    def test_keep_background_off_uses_a_studio(self):
        from foodfiles import host as ff
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "me.png"
            Image.new("RGB", (64, 64), "red").save(src)
            with mock.patch.object(ff, "HOSTS", Path(td) / "hosts"):
                key = ff.import_picture(src, "Saad")
                self.assertTrue(ff.keeps_background(key))
                self.assertTrue(ff.set_keep_background(key, False))
                meta = ff.load(key)
                self.assertFalse(meta.get("background_as_is"))
                self.assertEqual([s for s, _j, _r in ff.pack_jobs(meta)], ["set"])

    def test_title_card_text_from_the_page(self):
        import inspect
        from foodfiles import runner
        from ui import foodfiles_section as fs
        self.assertIn("brand", inspect.signature(runner.plan).parameters)
        app = mock.Mock()
        app._ff_brand_var.get.return_value = "  My   Channel "
        self.assertEqual(fs.brand_of(app), "My Channel")
        app._ff_brand_var.get.return_value = ""
        self.assertEqual(fs.brand_of(app), "FOOD TALKS")
