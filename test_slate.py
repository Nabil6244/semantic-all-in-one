"""Slate (reptheory/slate.py): the owner's spec as code: planning, the blocking checks, the picture check, a frame, and that the other styles on this engine are unchanged."""
import csv, io, os, tempfile, unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from reptheory import app_section as A, slate as SL, theme as T


def rows(*specs, dur=5.0):
    """Timed rows from short dicts; every one is a valid neutral beat unless it says otherwise."""
    out, t = [], 0.0
    for i, s in enumerate(specs):
        r = dict(text=f"This is spoken line {'abcdefghijklmnopqrstuvwxyz'[i % 26]} about the body.", chapter="", layout="hud", shot=("wide", "close", "xray")[i % 3], tone="neutral", eyebrow="", headline="", key="",
                 graphic="", prompt=f"A lean man in training, moment {i}"); d = s.pop("dur", dur); r.update(s)
        ws = r["text"].split(); r["words"] = [{"w": w, "t0": t + d * k / len(ws), "t1": t + d * (k + 1) / len(ws)} for k, w in enumerate(ws)]
        r["start"], r["end"] = t, t + d; t += d; out.append(r)
    return out


def art(path, wall="right", color=(47, 54, 58), border=False, size=(1376, 768), mark=None):
    im = Image.new("RGB", size, color); d = ImageDraw.Draw(im); w, h = size; x0 = int(w * (0.12 if wall == "right" else 0.62))
    for k in range(14): d.line((x0 + k * 14, h * 0.2, x0 + 120 - k * 6, h * 0.95), fill=(200, 196, 188) if k % 2 else (20, 22, 24), width=6)
    if mark: d.rectangle((x0, h * 0.4, x0 + 260, h * 0.7), fill=mark)
    if border: d.rectangle((0, 0, w, 60), fill=(0, 0, 0)); d.rectangle((0, h - 60, w, h), fill=(0, 0, 0))
    im.save(path); return str(path)


class SlateCase(unittest.TestCase):
    def setUp(self): T.set_theme("slate")
    def tearDown(self): T.set_theme("")
    def refuses(self, needle, *specs):
        with self.assertRaises(SL.SlateError) as c: SL.plan(rows(*specs))
        self.assertIn(needle, str(c.exception))


class Checks(SlateCase):
    def test_every_ban_stops_the_plan(self):
        for needle, spec in (("2 to 4 words", dict(headline="FEW")), ("slash", dict(headline="STANDARD / GYM WARM")), ("fragment", dict(headline="LOAD OF THE")), ("not allowed", dict(eyebrow="ROUTINE", headline="ARCH COLLAPSE")),
                             ("always red", dict(eyebrow="TRAP", headline="ARCH COLLAPSE", tone="good")), ("always teal", dict(eyebrow="PROTOCOL", headline="ANTI-TILT LOCK", tone="bad")),
                             ("two different numbers", dict(text="Do eight reps or five.", headline="5 REPS ONLY", graphic="ring: 8 SEC")), ("never said", dict(graphic="ring: 90 %")),
                             ("another art style", dict(prompt="photorealistic man")), ("another art style", dict(prompt="flat stick figure")), ("no picture", dict(prompt="")), ("asks for red", dict(tone="good", prompt="man with red glow on the knee")),
                             ("at most 3 items", dict(graphic="check: ONE TWO | TWO TWO | SIX SIX | TEN TEN")), ("must have the tone bad", dict(graphic="meter: LOAD | overload", tone="good")), ("needs its headers", dict(layout="split")),
                             ("cuts a word", dict(text="Do your standard gym warm-up first.", headline="STANDARD GYM WARM")), ("not in the headline", dict(headline="ARCH COLLAPSE", key="KNEE"))):
            with self.subTest(needle=needle, spec=spec): self.refuses(needle, {}, dict(spec), {})

    def test_no_csv_is_refused(self):
        with self.assertRaises(SL.SlateError): SL.plan([{"text": "Hello there.", "start": 0, "end": 4}])

    def test_all_problems_come_at_once(self):
        with self.assertRaises(SL.SlateError) as c: SL.plan(rows(dict(headline="FEW"), dict(prompt=""), {}))
        self.assertIn("row 1", str(c.exception)); self.assertIn("row 2", str(c.exception))

    def test_spoken_numbers(self):
        s = SL.spoken_numbers("Hold for twenty five seconds, a hundred times, 4-8 minutes, and one more")
        self.assertTrue({"25", "100", "4", "8", "1"} <= s)


class Planning(SlateCase):
    def test_sides_alternate_and_mediums_rotate(self):
        bs = SL.plan(rows(*[dict(shot="medium", headline="ARCH COLLAPSE NOW") for _ in range(12)])); sides = [b["layout"] for b in bs]
        for i in range(3, 12): self.assertGreater(len(set(sides[i - 3:i + 1])), 1)
        for i in range(2, 12): self.assertNotEqual({b["shot"] for b in bs[i - 2:i + 1]}, {"medium"})

    def test_no_framing_is_held_over_seven_seconds_and_short_rows_join(self):
        bs = SL.plan(rows(dict(dur=13.0), dict(dur=2.0), dict(dur=2.5), dict(dur=5.0)))
        self.assertEqual(bs[1]["rows"], [2, 3])
        for b in bs:
            for s in b["shots"]: self.assertLessEqual(s["b"] - s["a"], 7.0)
        self.assertEqual([b["end"] for b in bs[:-1]], [b["start"] for b in bs[1:]])

    def test_prompt_is_the_contract(self):
        b = SL.plan(rows(dict(shot="xray", tone="good", prompt="A man on the left side of the frame, standing tall")))[0]; p = b["pic_prompt"]
        self.assertTrue(p.startswith(SL.BASE_PROMPT)); self.assertIn(SL.MOD["hud_right"], p); self.assertIn("sage-teal deep muscle fibers", p); self.assertNotIn("on the left side of the frame", p)
        self.assertEqual(SL.layout_of_prompt(p), "hud_right")

    def test_meter_is_on_the_right_margin(self):
        bs = SL.plan(rows(*[dict(headline="ARCH COLLAPSE NOW", tone="bad", graphic="meter: LOAD | overload" if i == 3 else "") for i in range(6)])); self.assertEqual(bs[3]["layout"], "hud_right")

    def test_the_example_rows_of_the_prompt_file_pass(self):
        txt = A.prompt_text("", cat="slate"); from app_csv_prompts import SCRIPT_PLACEHOLDER
        self.assertIn(SCRIPT_PLACEHOLDER, txt); head = "text,chapter,layout,shot,tone,eyebrow,headline,key,graphic,prompt"; self.assertIn(head, txt)
        rs = list(csv.DictReader(io.StringIO(head + "\n" + txt.split("EXAMPLE ROWS\n")[1].split("\n\n")[0]))); self.assertEqual(len(rs), 4)
        self.assertTrue(all(None not in r and None not in r.values() for r in rs)); bs = SL.plan(rows(*rs)); self.assertEqual(len(bs), 4)


class Pictures(SlateCase):
    def setUp(self): super().setUp(); td = tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup); self.d = Path(td.name)
    def prompt(self, layout="hud_right", tone="neutral"): return " ".join([SL.BASE_PROMPT, "A man.", SL.MOD[layout], SL.TONE_TEXT[tone]])
    def test_pixel_checks(self):
        ok = art(self.d / "ok.png"); self.assertEqual(SL.picture_problems(ok, self.prompt()), [])
        self.assertIn("empty wall", " ".join(SL.picture_problems(ok, self.prompt("hud_left"))))
        self.assertIn("black border", " ".join(SL.picture_problems(art(self.d / "b.png", border=True), self.prompt())))
        self.assertIn("16:9", " ".join(SL.picture_problems(art(self.d / "s.png", size=(800, 800)), self.prompt())))
        self.assertIn("red highlight", " ".join(SL.picture_problems(art(self.d / "r.png", mark=SL.RED), self.prompt(tone="good")))); self.assertEqual(SL.picture_problems(str(self.d / "r.png"), self.prompt(tone="bad")), [])

    def test_missing_and_repeated_pictures_stop_the_render(self):
        bs = SL.plan(rows({}, {}, {})); p = art(self.d / "a.png"); bs[0]["art"] = bs[1]["art"] = p; out = " ".join(SL.check_pictures(bs)); self.assertIn("scene 3: no picture", out); self.assertIn("same picture as scene 1", out)

    def test_run_makes_a_video_and_blocks_without_pictures(self):
        from reptheory import engine as E
        os.environ["REP_THEORY_ASSET_DIR"] = str(self.d / "lib"); self.addCleanup(os.environ.pop, "REP_THEORY_ASSET_DIR", None)
        rs = rows(dict(chapter="The Fold", headline="ARCH COLLAPSE", key="COLLAPSE", tone="bad", eyebrow="TRAP"), dict(chapter="The Fix", layout="wide"), dur=4.0); kw = dict(quality="preview", theme="slate", illustrate=False, sound=False, max_seconds=0)
        out = self.d / "v.mp4"
        with self.assertRaises(SL.SlateError): E.run_rep_theory(self.d, rs, "", str(out), **kw)
        self.assertFalse(out.exists()); req = E.run_rep_theory(self.d, rs, "", str(out), media_only=True, **kw)["requests"]; self.assertEqual([r["no"] for r in req], [1, 2])
        table = {1: dict(ok=True, path=art(self.d / "1.png"), source="flow_image", query=req[0]["prompt"]), 2: dict(ok=True, path=art(self.d / "2.png", wall="left"), source="flow_image", query=req[1]["prompt"])}
        rep = E.run_rep_theory(self.d, rs, "", str(out), table=table, **kw); self.assertTrue(out.stat().st_size > 10000); self.assertEqual((rep["fps"], rep["frames"]), (30, 240))


class OtherStyles(unittest.TestCase):
    def test_rep_theory_is_untouched(self):
        T.set_theme("slate"); self.assertEqual(T.FPS, 30); T.set_theme(""); self.assertEqual((T.FPS, T.WHITE, T.ORANGE), (24, (247, 247, 245), (255, 122, 26)))
    def test_wired_in(self):
        from autorun.job import STYLES
        from ui import style_registry as R
        from reptheory import packaging as P
        self.assertEqual(STYLES["slate"]["csv"], "required"); self.assertIn("Slate", R.with_extras(("Rep Theory",))); self.assertTrue(any("slate_scenes" in s for s, _ in P.prompt_files(Path(__file__).parent)))


if __name__ == "__main__": unittest.main()
