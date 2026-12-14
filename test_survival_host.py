"""Survival's optional host picture (reptheory/survival_host.py): people in Survival pictures become the uploaded host, sent to Flow as the reference.
Without a host every prompt and picture id is exactly as before."""
import os, tempfile, unittest
from pathlib import Path

from PIL import Image

from reptheory import beat_art as BA, survival_host as SH, theme as T


class SurvivalHost(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.old = os.environ.get("REP_THEORY_ASSET_DIR")
        os.environ["REP_THEORY_ASSET_DIR"] = self.tmp.name; T.set_theme("survival")
        self.pic = Path(self.tmp.name) / "in.png"; Image.new("RGB", (400, 400), (200, 150, 120)).save(self.pic)

    def tearDown(self):
        T.set_theme("")
        if self.old is None: os.environ.pop("REP_THEORY_ASSET_DIR", None)
        else: os.environ["REP_THEORY_ASSET_DIR"] = self.old
        self.tmp.cleanup()

    def test_no_host_changes_nothing(self):
        p = BA.prompt_for("You light a fire with a ferro rod.")
        self.assertNotIn(SH.HOST_SHEET, p); self.assertFalse(BA.wants_refs(p))

    def test_host_in_pictures_of_people_only(self):
        self.assertEqual(SH.set_picture(str(self.pic)), "")
        before = BA.art_id(f"{'You light a fire with a ferro rod'}. x")
        person = BA.prompt_for("You light a fire with a ferro rod.")
        self.assertIn(SH.HOST_SHEET, person); self.assertTrue(BA.wants_refs(person))
        self.assertEqual(BA._refs_for([person], None, print), [SH.picture()])
        self.assertIn(SH.HOST_SHEET, BA.own_prompt("a lean long hunter cutting a blaze"))
        thing = BA.own_prompt("a ferro rod and a striker on a log")
        self.assertNotIn(SH.HOST_SHEET, thing); self.assertFalse(BA.wants_refs(thing))
        id1 = BA.art_id(person); SH.clear()
        self.assertIsNone(SH.picture()); self.assertFalse(BA.wants_refs(person))
        self.assertNotEqual(before, id1)

    def test_bad_upload_refused(self):
        small = Path(self.tmp.name) / "s.png"; Image.new("RGB", (100, 100)).save(small)
        self.assertIn("too small", SH.set_picture(str(small)))
        self.assertIn("PNG", SH.set_picture(str(Path(self.tmp.name) / "x.gif")))

    def test_other_themes_untouched(self):
        SH.set_picture(str(self.pic)); T.set_theme("cat")
        self.assertNotIn(SH.HOST_SHEET, BA.prompt_for("You feed the cat."))


if __name__ == "__main__":
    unittest.main()
