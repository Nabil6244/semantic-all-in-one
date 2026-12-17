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
