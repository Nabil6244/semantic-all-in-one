"""Gym Diorama (reptheory/diorama.py): the owner's production spec as code: the blocking checks, planning, the locked prompt, the picture check, a 1080p30 video, and the wiring."""
import csv, io, os, tempfile, unittest
from pathlib import Path

from PIL import Image, ImageDraw

from reptheory import app_section as A, diorama as DI, theme as T

CYCLE = (("topdown", "diorama_right"), ("specimen", "cutaway_left"), ("grip_macro", "macro_clay_right"), ("pad_macro", "cutaway_left"))


def rows(*specs, dur=5.0, end=True):
    """Timed rows from short dicts; every one is a valid neutral beat (12 words, shots rotating) unless it says otherwise. end: a valid end-screen row is added last."""
    specs = list(specs) + ([dict(shot="topdown", layout="diorama_left", prompt="The empty power rack seen from overhead, end screen")] if end else [])
    out, t = [], 0.0
    for i, s in enumerate(specs):
        shot, lay = CYCLE[i % len(CYCLE)]
        r = dict(text=f"This is spoken line {'abcdefghijklmnopqrstuvwxyz'[i % 26]} about the bench press and the shoulder joint here.", chapter="", layout=lay, shot=shot, tone="neutral",
                 eyebrow="", headline="", key="", graphic="", receipt="", prompt=f"The faceless off-white plaster mannequin on a competition bench, moment {i}"); s = dict(s); d = s.pop("dur", dur); r.update(s)
        ws = r["text"].split(); r["words"] = [{"w": w, "t0": t + d * k / len(ws), "t1": t + d * (k + 1) / len(ws)} for k, w in enumerate(ws)]
        r["start"], r["end"] = t, t + d; t += d; out.append(r)
    return out


def art(path, void="left", color=(22, 25, 28), border=False, size=(1376, 768), mark=None):
    im = Image.new("RGB", size, color); d = ImageDraw.Draw(im); w, h = size; x0 = int(w * (0.62 if void == "left" else 0.12))
    for k in range(14): d.line((x0 + k * 14, h * 0.2, x0 + 120 - k * 6, h * 0.95), fill=(200, 196, 188) if k % 2 else (40, 42, 44), width=6)
    if mark: d.rectangle((x0, h * 0.4, x0 + 260, h * 0.7), fill=mark)
    if border: d.rectangle((0, 0, w, 60), fill=(0, 0, 0)); d.rectangle((0, h - 60, w, h), fill=(0, 0, 0))
    im.save(path); return str(path)


class DioramaCase(unittest.TestCase):
    def setUp(self): T.set_theme("diorama")
    def tearDown(self): T.set_theme("")
    def refuses(self, needle, *specs, end=True):
        with self.assertRaises(DI.DioramaError) as c: DI.plan(rows(*specs, end=end))
        self.assertIn(needle, str(c.exception))


class Checks(DioramaCase):
    def test_every_ban_stops_the_plan(self):
        twenty = " ".join(["word"] * 20)
        for needle, spec in (("2 to 5 words", dict(headline="FLARE")), ("filler", dict(headline="TRAIN HARD")), ("not allowed", dict(eyebrow="ROUTINE", headline="ELBOWS FLARE OUT")),
                             ("always red", dict(eyebrow="TRAP", headline="ELBOWS FLARE OUT", tone="good")), ("always teal", dict(eyebrow="PROTOCOL", headline="PIN THEN PRESS", tone="bad")),
                             ("never over 17", dict(text=twenty)), ("join this row", dict(text="Too short a beat.")),
                             ("is framed", dict(shot="specimen", layout="diorama_left")), ("must be one of", dict(layout="hud")),
                             ("never said", dict(graphic="ring: 45°")), ("two different numbers", dict(text="Tuck to forty five degrees, not ninety degrees, on every single rep.", headline="90° IS A TRAP", graphic="ring: 45°")),
                             ("another look", dict(prompt="photorealistic man on a bench")), ("another look", dict(prompt="mannequin next to concrete blocks")),
                             ("a face", dict(prompt="mannequin with a calm face")), ("arrows", dict(prompt="mannequin with arrows at the elbow")), ("no picture", dict(prompt="")),
                             ("at most 3 lines", dict(graphic="protocol: 45° TUCK NOW | 3 SETS DONE | 8 REPS EACH | 2 MIN REST", tone="good")),
                             ("exact number", dict(graphic="protocol: TUCK THE ELBOWS | PIN THE BLADES", tone="good")), ("overload must", dict(graphic="meter: LOAD | overload")),
                             ("needs the SPLIT_DIORAMA", dict(graphic="split: FLARE | TUCK")), ("needs its two tags", dict(shot="split", layout="split_diorama")),
                             ("carries only the chapter bar", dict(shot="wide", layout="wide_diorama", headline="FULL RACK SETUP")),
                             ("no receipt", dict(text="One study found the tucked elbow protects the shoulder in most lifters.")),
                             ("n = 34", dict(receipt="2017 · TRIAL | 34 | grew 39% more")), ("study year", dict(receipt="TRIAL | n = 34 | grew 39% more")),
                             ("not in the headline", dict(headline="ELBOWS FLARE OUT", key="KNEE"))):
            with self.subTest(needle=needle): self.refuses(needle, {}, spec, {})

    def test_shot_rotation_and_wides(self):
        self.refuses("same shot scale", dict(shot="topdown", layout="diorama_right"), dict(shot="topdown", layout="diorama_left"))
        w = dict(shot="wide", layout="wide_diorama"); o = dict(shot="specimen", layout="cutaway_left")
        self.refuses("more than 2 wide shots", w, o, w, o, w)

    def test_the_end_screen_zone(self):
        self.refuses("end screen", {}, dict(shot="topdown", layout="diorama_right"), end=False)
        self.refuses("end screen", {}, dict(shot="topdown", layout="diorama_left", headline="BAR PATH NEXT"), end=False)

    def test_receipt_numbers_must_be_spoken(self):
        said = "A 2020 study of twenty-four lifters found tucked elbows cut strain by thirty percent."
        DI.plan(rows({}, dict(text=said, eyebrow="DATA", headline="TUCKED ELBOWS PROTECT", receipt="2020 · EMG TRIAL | n = 24 | tucked elbows cut strain by 30%"), {}))
        self.refuses("never said", {}, dict(text=said, receipt="2020 · EMG TRIAL | n = 48 | tucked elbows cut strain by 30%"), {})

    def test_all_problems_come_at_once(self):
        with self.assertRaises(DI.DioramaError) as c: DI.plan(rows(dict(headline="FEW"), dict(prompt=""), {}))
        self.assertIn("row 1", str(c.exception)); self.assertIn("row 2", str(c.exception))

    def test_no_csv_is_refused(self):
        with self.assertRaises(DI.DioramaError): DI.plan([{"text": "Hello there.", "start": 0, "end": 4}])


class Planning(DioramaCase):
    def test_prompt_is_the_contract(self):
        bs = DI.plan(rows(dict(tone="good", prompt="The mannequin on the left side of the frame, pressing"), dict(shot="specimen", layout="cutaway_left")))
        p = bs[0]["pic_prompt"]; self.assertTrue(p.endswith(DI.GYM_SUFFIX)); self.assertIn(DI.FRAME["diorama_right"], p); self.assertIn(DI.TONE_TEXT["good"], p)
        self.assertNotIn("on the left side of the frame", p); self.assertEqual(DI.layout_of_prompt(p), "diorama_right"); self.assertEqual(DI.hud_side("diorama_right"), "left")
        self.assertTrue(bs[1]["pic_prompt"].endswith(DI.ANATOMY_SUFFIX))

    def test_camera_moves_vary_and_no_framing_is_held_over_seven_seconds(self):
        bs = DI.plan(rows(dict(dur=13.0), {}, {}, {}))
        for b in bs:
            for s in b["shots"]: self.assertLessEqual(s["b"] - s["a"], 7.0)
        firsts = [b["shots"][0]["z"] + b["shots"][0]["dx"] for b in bs]; self.assertTrue(all(a != c for a, c in zip(firsts, firsts[1:])))
        self.assertEqual([b["end"] for b in bs[:-1]], [b["start"] for b in bs[1:]])

    def test_chapters_and_next(self):
        bs = DI.plan(rows(dict(chapter="The Flare Trap", tone="bad"), {}, dict(chapter="The Fix", tone="good"), {}))
        self.assertEqual(bs[0]["chapter_card"]["title"], "THE FLARE TRAP"); self.assertEqual(bs[2]["part"], {"n": 2, "of": 2}); self.assertEqual(bs[1]["next"]["title"], "THE FIX")
        self.assertEqual(bs[2]["cut"], "wipe")

    def test_the_example_rows_of_the_prompt_file_pass(self):
        txt = A.prompt_text("", cat="diorama"); from app_csv_prompts import SCRIPT_PLACEHOLDER
        self.assertIn(SCRIPT_PLACEHOLDER, txt); head = "text,chapter,layout,shot,tone,eyebrow,headline,key,graphic,receipt,prompt"; self.assertIn(head, txt)
        rs = list(csv.DictReader(io.StringIO(head + "\n" + txt.split("EXAMPLE ROWS\n")[1].split("\n\n")[0]))); self.assertEqual(len(rs), 6)
        self.assertTrue(all(None not in r and None not in r.values() for r in rs)); bs = DI.plan(rows(*rs, end=False)); self.assertEqual(len(bs), 6)


class Pictures(DioramaCase):
    def setUp(self): super().setUp(); td = tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup); self.d = Path(td.name)
    def prompt(self, layout="diorama_right", tone="neutral"): return " ".join(["A mannequin.", DI.FRAME[layout], DI.TONE_TEXT[tone], DI.GYM_SUFFIX])
    def test_pixel_checks(self):
        ok = art(self.d / "ok.png"); self.assertEqual(DI.picture_problems(ok, self.prompt()), [])
        self.assertIn("empty studio void", " ".join(DI.picture_problems(ok, self.prompt("diorama_left"))))
        self.assertIn("too light", " ".join(DI.picture_problems(art(self.d / "l.png", color=(150, 150, 150)), self.prompt())))
        self.assertIn("letterbox", " ".join(DI.picture_problems(art(self.d / "b.png", border=True), self.prompt())))
        self.assertIn("16:9", " ".join(DI.picture_problems(art(self.d / "s.png", size=(800, 800)), self.prompt())))
        self.assertIn("red accent", " ".join(DI.picture_problems(art(self.d / "r.png", mark=DI.RED), self.prompt(tone="good")))); self.assertEqual(DI.picture_problems(str(self.d / "r.png"), self.prompt(tone="bad")), [])

    def test_every_hud_component_draws(self):
        said = "A 2020 study of twenty-four lifters found tucked elbows cut strain by thirty percent."
        bs = DI.plan(rows(dict(chapter="The Flare Trap", tone="bad", eyebrow="TRAP", headline="ELBOWS FLARE OUT", key="FLARE", text="Your elbows flare to ninety degrees and the tendon gets pinched each rep.", graphic="ring: 90°"),
                          dict(shot="split", layout="split_diorama", graphic="split: 90° FLARE | 45° TUCK", text="Flare to ninety degrees or tuck to forty five degrees, the choice is yours."),
                          dict(shot="specimen", layout="cutaway_left", text=said, eyebrow="DATA", headline="TUCKED ELBOWS PROTECT", receipt="2020 · EMG TRIAL | n = 24 | tucked elbows cut strain by 30%"),
                          dict(shot="grip_macro", layout="macro_clay_right", tone="good", eyebrow="PROTOCOL", headline="PIN THEN PRESS", text="Tuck to forty five degrees and do three sets of eight reps.", graphic="protocol: 45° ELBOW TUCK | 3 × 8 REPS"),
                          dict(shot="pad_macro", layout="cutaway_left", tone="bad", graphic="meter: CLEARANCE | low")))
        for i, b in enumerate(bs): b["art"] = art(self.d / f"{i}.png", void=DI.hud_side(b["layout"]) or "left")
        starts = [round(b["start"] * T.FPS) for b in bs] + [round(bs[-1]["end"] * T.FPS)]
        for i, b in enumerate(bs):
            im = DI.draw_frame(starts[i] + 100, bs, starts, 1920, 1080); self.assertEqual(im.size, (1920, 1080))
        im.save(self.d / "last.png")

    def test_run_makes_a_1080p30_video_and_blocks_without_pictures(self):
        from reptheory import engine as E
        os.environ["REP_THEORY_ASSET_DIR"] = str(self.d / "lib"); self.addCleanup(os.environ.pop, "REP_THEORY_ASSET_DIR", None)
        rs = rows(dict(chapter="The Flare Trap", headline="ELBOWS FLARE OUT", key="FLARE", tone="bad", eyebrow="TRAP", shot="grip_macro", layout="macro_clay_right"), dur=1.0); kw = dict(quality="preview", theme="diorama", illustrate=False, sound=False, max_seconds=0)
        out = self.d / "v.mp4"
        with self.assertRaises(DI.DioramaError): E.run_rep_theory(self.d, rs, "", str(out), **kw)
        self.assertFalse(out.exists()); req = E.run_rep_theory(self.d, rs, "", str(out), media_only=True, **kw)["requests"]; self.assertEqual([r["no"] for r in req], [1, 2])
        table = {1: dict(ok=True, path=art(self.d / "1.png"), source="flow_image", query=req[0]["prompt"]), 2: dict(ok=True, path=art(self.d / "2.png", void="right"), source="flow_image", query=req[1]["prompt"])}
        rep = E.run_rep_theory(self.d, rs, "", str(out), table=table, **kw)
        self.assertTrue(out.stat().st_size > 10000); self.assertEqual((rep["fps"], rep["frames"], rep["size"]), (30, 60, [1920, 1080]))


class OtherStyles(unittest.TestCase):
    def test_other_themes_are_untouched(self):
        from reptheory import parallel_draw as PD
        T.set_theme("diorama"); self.assertEqual(T.FPS, 30); self.assertIn("16", PD.encode_args()); self.assertIn("slow", PD.encode_args())
        T.set_theme("slate"); self.assertIn("veryfast", PD.encode_args())
        T.set_theme(""); self.assertEqual((T.FPS, T.WHITE, T.ORANGE), (24, (247, 247, 245), (255, 122, 26))); self.assertEqual(PD.encode_args(), ["-c:v", "libx264", "-preset", "veryfast", "-crf", "17"])

    def test_wired_in(self):
        from autorun.job import STYLES
        from ui import style_registry as R
        from reptheory import packaging as P
        self.assertEqual(STYLES["gym-diorama"]["csv"], "required"); self.assertIn("Gym Diorama", R.with_extras(("Rep Theory",)))
        self.assertTrue(any("diorama_scenes" in s for s, _ in P.prompt_files(Path(__file__).parent)))


if __name__ == "__main__": unittest.main()
