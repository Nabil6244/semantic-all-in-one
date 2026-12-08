"""Food Files: CSV, director rhythm, checker, maps, icons, and one frame of every shot kind (no network, no Flow)."""
import os
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from PIL import Image

from foodfiles import cards, check, csvplan, director, icons, maps
from foodfiles import render as ff_render
from prepper_host import render as ph_render

CSV = """line,shot,item,title,name,year,place,visual,stamp,note,rows,source
"From a gobstopper that exploded to a candy that stops your heart.",,,,,,,,,,,
"These are the deadliest candies ever sold.",title,,THE DEADLIEST | CANDY | EVER SOLD,,,,,,,,
"This is the everlasting gobstopper.",,1,A REAL-LIFE CANDY,EVERLASTING GOBSTOPPER,2003,,,,,,
"In two thousand three a girl in Starke, Florida bit into one.",,,,,2003,"Starke, Florida",,,,9-YEAR-OLD GIRL,
"Her family sued, and it settled out of court.",,,THE LAWSUIT,,,,,SETTLED,,"FILED BY = THE FAMILY; AGAINST = THE MAKER; OUTCOME = SETTLED",
"It was refrigerated, left in the sun, then put back in the fridge.",,,ACCORDING TO REPORTS,,,,,,,"fridge = REFRIGERATED; sun = LEFT IN THE SUN; fridge = BACK IN THE FRIDGE",
"Seventy million of them were recalled.",,,,,,,,,,"70,000,000 = RECALLED",
"So yeah, it can blow up in your face, and that is the part nobody ever wants to hear about at all, ever, really.",,,,,,,,,...KINDA,,
"But this next one took its time.",,,A SPLIT SECOND...,,,,,,,,
"This is black licorice.",number,2,THE CLASSIC,BLACK LICORICE,2020,,,,,,
"",thumbnail,,DEADLIEST | CANDY,,,,"{host} holding a jawbreaker",,,,
"""


def fake_words(rows, wps=2.6):
    words, t = [], 0.0
    for r in rows:
        for w in r["line"].split():
            words.append({"word": w, "start": round(t, 3), "end": round(t + 0.3, 3)})
            t += 1 / wps
        t += 0.15
    return words, t + 0.3


class TestCsv(unittest.TestCase):
    def test_read_aliases_and_thumbnail(self):
        rows, problems = csvplan.read("Narration,Type,Rank\nHello there.,countdown,1\n,thumbnail,\n")
        self.assertEqual(rows[0]["line"], "Hello there.")
        self.assertEqual(rows[0]["shot"], "number")
        self.assertEqual(rows[0]["item"], "1")
        self.assertEqual(rows[1]["shot"], "thumbnail")
        self.assertEqual(problems, [])

    def test_unknown_shot_reported(self):
        rows, problems = csvplan.read("line,shot\nHi.,sparkles\n")
        self.assertEqual(rows[0]["shot"], "")
        self.assertTrue(problems)

    def test_rows_and_highlights(self):
        it = csvplan.parse_rows("turkey = FROZEN SOLID; +bowling = BOWLING BALL !red")
        self.assertEqual(it[0]["label"], "turkey")
        self.assertTrue(it[1]["join"])
        self.assertEqual(it[1]["colour"], "red")
        text, spans = csvplan.highlights("A worker *died from* licorice")
        self.assertEqual(text, "A worker died from licorice")
        self.assertEqual(text[spans[0][0]:spans[0][1]], "died from")
        self.assertEqual(csvplan.name_bar("BILLY | sweet seller"), ("BILLY", "sweet seller"))


class TestDirector(unittest.TestCase):
    def setUp(self):
        rows, _ = csvplan.read(CSV)
        self.rows = [r for r in rows if r["shot"] != "thumbnail"]
        words, dur = fake_words(self.rows)
        self.spec = director.direct(self.rows, words, dur, size=(1280, 720), host_meta={"name": "Theo"})

    def first_kind(self, row):
        return next(s["kind"] for s in self.spec["shots"] if s["row"] == row)

    def test_auto_picks(self):
        self.assertEqual(self.first_kind(0), "host")
        self.assertEqual(self.first_kind(1), "title")
        self.assertEqual(self.first_kind(2), "number")
        self.assertEqual(self.first_kind(3), "map")
        self.assertEqual(self.first_kind(4), "folder")
        self.assertEqual(self.first_kind(5), "explain")
        self.assertEqual(self.first_kind(6), "big")
        self.assertEqual(self.first_kind(8), "next")

    def test_cards_and_overlays(self):
        folder = next(s for s in self.spec["shots"] if s["kind"] == "folder")
        self.assertEqual(len(folder["card"]["items"]), 3)
        self.assertEqual(folder["stamp"]["text"], "SETTLED")
        ats = [it["at"] for it in folder["card"]["items"]]
        self.assertEqual(ats, sorted(ats))
        self.assertTrue(all(folder["t0"] <= a < folder["t1"] for a in ats))
        m = next(s for s in self.spec["shots"] if s["kind"] == "map")
        self.assertEqual(m["card"]["header"], "2003 · Starke, Florida")
        host = [s for s in self.spec["shots"] if s["kind"] == "host"]
        self.assertTrue(any(s.get("note") for s in host))
        # a long host line: the host for ~4 s, then a picture of what he says (Happy Meal toys study: never > ~4 s of him)
        long_row = next(s["row"] for s in self.spec["shots"] if "nobody ever wants" in self.spec["rows"][s["row"]]["line"])
        pieces = [s for s in self.spec["shots"] if s["row"] == long_row]
        self.assertEqual([p["kind"] for p in pieces][:2], ["host", "scene"])
        self.assertTrue(all(p["t1"] - p["t0"] <= director.HOST_STAY * 1.2 for p in pieces if p["kind"] == "host"))
        self.assertTrue(pieces[1].get("pic"))

    def test_captions_short_with_key(self):
        for s in self.spec["shots"]:
            for c in s.get("caps", []):
                self.assertLessEqual(len(c["text"].split()), 5)
                self.assertGreaterEqual(c["t1"], c["t0"])

    def test_shots_cover_the_voice(self):
        sh = self.spec["shots"]
        self.assertEqual(sh[0]["t0"], 0.0)
        for a, b in zip(sh, sh[1:]):
            self.assertAlmostEqual(a["t1"], b["t0"], places=2)

    def test_unknown_icon_asks_flow_once(self):
        rows, _ = csvplan.read('line,shot,rows\n"Spaceship then fridge.",explain,"spaceship = UP; fridge = COLD"\n')
        words, dur = fake_words(rows)
        spec = director.direct(rows, words, dur, size=(1280, 720))
        stickers = [p for p in spec["pictures"].values() if p.get("sticker")]
        self.assertEqual(len(stickers), 1)

    def test_checker(self):
        rep = check.check(self.spec)
        self.assertIn("stats", rep)
        self.assertEqual(rep["stats"]["items"], 2)
        bare = {"shots": [{"t0": 0, "t1": 40, "kind": "host", "row": 0}], "rows": [{"line": "hi"}], "duration": 40}
        self.assertTrue(any("title card" in p for p in check.check(bare)["problems"]))


class TestMapsIcons(unittest.TestCase):
    def test_resolve(self):
        self.assertEqual(maps.resolve("Starke, Florida")["region"]["n"], "Florida")
        self.assertEqual(maps.resolve("Bradford, England")["region"]["n"], "United Kingdom")
        self.assertIsNone(maps.resolve("Nowhere Land"))
        base, fill, pin, label = maps.layers("Japan", (640, 360))
        self.assertEqual(base.size, (640, 360))
        self.assertIsNotNone(pin)

    def test_icons(self):
        self.assertEqual(icons.key_of("9-year-old girl"), "kid")
        self.assertEqual(icons.key_of("Refrigerator"), "fridge")
        self.assertIsNone(icons.key_of("spaceship"))
        for name in icons.ICONS:
            self.assertEqual(icons.icon(name, 64).size, (64, 64))


class TestDraw(unittest.TestCase):
    def test_every_kind_draws(self):
        with tempfile.TemporaryDirectory() as td:
            pic = os.path.join(td, "p.png")
            Image.new("RGB", (800, 600), (120, 90, 60)).save(pic)
            rows, _ = csvplan.read(CSV + '"A post.",tweet,,@someone,Some One,OCT 2017,,,,,"this is *teaching kids*",\n'
                                   '"A headline.",headline,,NEWS · SEP 2020,,,,"a photo",,,"A *worker* died",\n'
                                   '"A quote.",quote,,THE COMPANY,,,,,,,"we did *not* do it",\n'
                                   '"A photo.",photo,,,,,,"a candy",,,A REAL CANDY,\n'
                                   '"Dates.",timeline,,,,,,,,,"2003 = A; 2004 = B",\n'
                                   '"Boxes.",flow,,,,,,,,,"A = 1; B; C = 3",\n'
                                   '"Here I am beside the factory that made all of them.",split,,,,,,"a scene",,,,\n'
                                   '"And here is the factory floor where it all went wrong.",pip,,,,,,"a scene",,,,\n')
            rows = [r for r in rows if r["shot"] != "thumbnail"]
            words, dur = fake_words(rows)
            spec = director.direct(rows, words, dur, size=(640, 360))
            spec["assets"] = {"pictures": {k: pic for k in spec["pictures"]}, "fallback": pic}
            dr = cards.FoodDrawer(spec, spec["assets"])
            seen = set()
            for i, s in enumerate(spec["shots"]):
                for f in (0.05, 0.6, 0.98):
                    im = dr.frame(dict(s, i=i), s["t0"] + (s["t1"] - s["t0"]) * f)
                    self.assertEqual(im.size, (640, 360))
                seen.add(s["kind"])
            dr.close()
            for k in ("host", "title", "number", "map", "folder", "explain", "big", "next", "tweet", "headline", "quote",
                      "photo", "timeline", "flow", "split", "pip"):
                self.assertIn(k, seen)
            out = os.path.join(td, "t.jpg")
            ff_render.thumbnail(pic, ["DEADLIEST", "CANDY"], out)
            self.assertTrue(os.path.getsize(out) > 0)

    def test_mix_lends_cues_and_restores(self):
        before = dict(ph_render.SFX)
        with tempfile.TemporaryDirectory() as td:
            wav = os.path.join(td, "v.wav")
            import wave
            with wave.open(wav, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(48000)
                w.writeframes(b"\x00\x01" * 48000)
            spec = {"voice_path": wav, "duration": 1.0, "sfx": [{"t": 0.1, "name": "stamp"}]}
            ff_render.mix(spec, os.path.join(td, "m.wav"), sound="fx")
        self.assertEqual(ph_render.SFX, before)


class TestAppWiring(unittest.TestCase):
    def test_app_hooks(self):
        from pathlib import Path
        src = (Path(__file__).resolve().parent / "app.py").read_text(encoding="utf-8")
        for hook in ("from ui import foodfiles_section as _ff_section", "_ff_section.activate(self)", "_ff_section.cta(self, action)",
                     "_ff_section.sync_cta(self)", "_ff_section.resume_on_open(self)", "_ff_section.deactivate(self, remember=False)",
                     'return "Food Files"', '("ff_generate", "ff_render", "ff_cancel")'):
            self.assertIn(hook, src)

    def test_style_card_and_labels(self):
        from ui import style_registry as R, visual_director as VD
        import export_state
        self.assertIn("Food Files", R.STANDALONE)
        self.assertEqual(R.group_of("Food Files"), "Explainers")
        self.assertIn("Food Files", R.EXTRA_CARDS)
        self.assertIn("Food Files", R.EXTRA_BLURBS)
        self.assertEqual(export_state.STYLE_LABELS["foodfiles"], "Food Files")
        self.assertTrue(any("Food Files" in fam[3] for fam in VD.FAMILIES))

    def test_page_module_loads(self):
        from ui import foodfiles_section as S
        self.assertEqual(S.STYLE, "Food Files")
        self.assertEqual(next(iter(S.TALKING.values())), "budget")    # fewest Flow clips, front-loaded, is the default
        self.assertEqual(next(iter(S.HOSTS.values())), "theo")
        self.assertEqual(next(iter(S.SOUND.values())), "music")

    def test_autorun_job(self):
        from pathlib import Path
        from autorun import job as J
        import make_video as MV
        self.assertEqual(J.STYLES["food-files"]["fields"]["csv"], "_ff_csv_var")
        self.assertEqual(MV.STYLES["food-files"][2], "foodfiles/csv_prompt.txt")
        sample = Path(__file__).resolve().parent / "foodfiles" / "samples" / "sweets_two_items.csv"
        j = J.make_job("food-files", csv=str(sample))
        self.assertEqual(j["voice"], "")
        with self.assertRaises(J.JobError):
            J.make_job("food-files")


class TestRealImagery(unittest.TestCase):
    """Phase 1: Commons photos (licence + words checked), page screenshots, clips, credits; all without the network."""

    def fake_commons(self, params):
        self.assertEqual(params.get("generator"), "search")          # one request per photo
        def page(t, lic, mime="image/jpeg", w=2000, index=1):
            return {"title": t, "index": index, "imageinfo": [{"thumburl": "https://x/" + t, "width": w, "height": 1400, "mime": mime,
                                                "descriptionurl": "https://c/" + t,
                                                "extmetadata": {"LicenseShortName": {"value": lic}, "Artist": {"value": "<a>Jane Doe</a>"},
                                                                "ImageDescription": {"value": "striped mint sweets"}}}]}
        return {"query": {"pages": {"1": page("File:Logo of candy.svg", "CC0", "image/svg+xml", index=1),
                                    "2": page("File:Nc only humbugs.jpg", "CC BY-NC 2.0", index=2),
                                    "3": page("File:Peppermint humbugs on a plate.jpg", "CC BY-SA 4.0", index=3)}}}

    def test_commons_pick_licence_words_and_credit(self):
        from foodfiles import sources
        c = sources.pick_commons("peppermint humbugs", sources.commons_candidates("peppermint humbugs", get_json=self.fake_commons))
        self.assertEqual(c["title"], "File:Peppermint humbugs on a plate.jpg")     # svg logo and NC licence skipped
        self.assertEqual(sources.credit_of(c), "Photo: Jane Doe / Wikimedia Commons / CC BY-SA 4.0")
        self.assertIsNone(sources.pick_commons("black licorice", sources.commons_candidates("x", get_json=self.fake_commons)))

    def test_commons_stores_once_with_credit(self):
        from foodfiles import sources
        from prepper_host import flow
        import io
        buf = io.BytesIO()
        Image.new("RGB", (40, 30), (200, 10, 10)).save(buf, "JPEG")
        with tempfile.TemporaryDirectory() as td, unittest.mock.patch.object(flow, "LIB", Path(td)):
            r = sources.commons("k1", "peppermint humbugs", get_json=self.fake_commons, get_bytes=lambda url: buf.getvalue())
            self.assertTrue(os.path.isfile(r["path"]))
            self.assertEqual(Image.open(r["path"]).format, "PNG")
            again = sources.commons("k1", "peppermint humbugs", get_json=lambda p: 1 / 0, get_bytes=lambda u: 1 / 0)
            self.assertEqual(again["credit"], r["credit"])                         # from the library, no network

    def test_clip_window(self):
        from foodfiles import sources

        class Seg:
            def __init__(self, start, text):
                self.start, self.duration, self.text = start, 3.0, text
        segs = [Seg(0, "welcome back"), Seg(20, "they microwaved the jawbreaker"), Seg(23, "and it burst in the jaw"),
                Seg(60, "thanks for watching")]
        self.assertEqual(sources.best_window(segs, "microwaved jawbreaker burst", 7), 20.0)
        self.assertIsNone(sources.best_window(segs, "licorice potassium heart", 7))

    def test_director_real_keys(self):
        rows, _ = csvplan.read('''line,shot,item,name,find,url,title,rows
"This is the gobstopper.",number,1,EVERLASTING GOBSTOPPER,Everlasting Gobstopper,,,
"Here it is up close.",photo,,,,,,A REAL CANDY
"The recall notice said it all.",,,,,https://www.fda.gov/recall,FDA · 2023,"*Recall* of candy"
"They tested it on TV and it burst.",clip,,,MythBusters jawbreaker,,DISCOVERY · 2004,
''')
        words, dur = fake_words(rows)
        spec = director.direct(rows, words, dur, size=(640, 360))
        shots = {s["row"]: s for s in spec["shots"]}
        num, photo, page, clip = shots[0], shots[1], shots[2], shots[3]
        self.assertEqual(spec["pictures"][num["card"]["pic"]]["find"], "Everlasting Gobstopper")
        self.assertTrue(spec["pictures"][num["card"]["pic"]]["optional"])
        self.assertEqual(spec["pictures"][photo["pic"]]["find"], "Everlasting Gobstopper")   # empty find = the item's name
        self.assertEqual(page["kind"], "page")
        self.assertEqual(spec["pictures"][page["page"]]["page"], "https://www.fda.gov/recall")
        self.assertEqual(spec["pictures"][clip["clip"]]["clip"], "MythBusters jawbreaker")
        self.assertEqual(clip["card"]["strap"], "DISCOVERY · 2004")

    def test_real_cards_draw_and_credit(self):
        from foodfiles import runner, sources
        from prepper_host import flow
        with tempfile.TemporaryDirectory() as td, unittest.mock.patch.object(flow, "LIB", Path(td)):
            rows, _ = csvplan.read('''line,shot,item,name,find,url,title
"This is the gobstopper candy.",number,1,GOBSTOPPER,Gobstopper,,
"The recall notice said it all.",page,,,,https://www.fda.gov/recall,FDA
"They tested it on TV and it burst.",clip,,,jawbreaker test,,TV · 2004
''')
            words, dur = fake_words(rows)
            spec = director.direct(rows, words, dur, size=(640, 360))
            num = spec["shots"][0]
            pk = num["card"]["pic"]
            Image.new("RGB", (900, 700), (230, 40, 40)).save(flow.lib_path(pk))
            sources.meta_path(pk).write_text('{"credit": "Photo: A / Wikimedia Commons / CC0"}')
            page = next(s for s in spec["shots"] if s["kind"] == "page")
            Image.new("RGB", (1280, 2400), (250, 250, 250)).save(flow.lib_path(page["page"]))
            sources.meta_path(page["page"]).write_text('{"site": "fda.gov", "headline_box": [40, 300, 700, 60], "credit": "Source: fda.gov"}')
            runner.credits(spec)
            self.assertEqual(num["source"], "Photo: A / Wikimedia Commons / CC0")
            self.assertEqual(page["source"], "Source: fda.gov")
            spec["assets"] = {"pictures": {k: flow.have(k) for k in spec["pictures"] if flow.have(k)}, "clips": {}, "fallback": None}
            dr = cards.FoodDrawer(spec, spec["assets"])
            for i, s in enumerate(spec["shots"]):
                for f in (0.1, 0.9):
                    self.assertEqual(dr.frame(dict(s, i=i), s["t0"] + (s["t1"] - s["t0"]) * f).size, (640, 360))
            dr.close()


class TestNoDeadAir(unittest.TestCase):
    """Owner, 2026-11-22: no pause 'like he completed the sentence' - long pauses cut, lips kept in sync by jump cuts."""

    def test_squeeze_cuts_long_pauses_only(self):
        import numpy as np
        from prepper_host import flowvoice as fv
        sr = fv.SR
        tone = lambda sec: (0.3 * np.sin(np.arange(int(sr * sec)) * 0.2)).astype(np.float32)
        quiet = lambda sec: np.zeros(int(sr * sec), dtype=np.float32)
        y = np.concatenate([tone(1.0), quiet(0.6), tone(1.0), quiet(0.15), tone(0.5)])
        out, cuts = fv.squeeze(y)
        self.assertEqual(len(cuts), 1)                       # the 0.6 s pause, not the 0.15 s one
        self.assertAlmostEqual(cuts[0][1], 0.6 - 0.14, delta=0.05)
        self.assertAlmostEqual(len(out) / sr, len(y) / sr - cuts[0][1], delta=0.03)

    def test_jump_cut_keeps_lips_in_sync(self):
        from foodfiles import runner
        spec = {"shots": [{"t0": 0.0, "t1": 6.0, "kind": "host", "row": 0, "talk": "c.mp4", "talk_at": 0.4,
                           "caps": [{"t0": 0.5, "t1": 2.0, "text": "a"}, {"t0": 3.5, "t1": 5.0, "text": "b"}]},
                          {"t0": 6.0, "t1": 9.0, "kind": "title", "row": 1}]}
        said = {0: ("c.mp4", 0.4, 0.0)}
        n = runner.jump_cuts(spec, said, {0: [(3.0, 0.45)]})
        self.assertEqual(n, 1)
        a, b = spec["shots"][0], spec["shots"][1]
        self.assertEqual((a["t1"], b["t0"]), (3.0, 3.0))
        self.assertAlmostEqual(b["talk_at"], 0.4 + 3.0 + 0.45)  # the clip jumps over the pause it no longer speaks
        self.assertNotEqual(bool(a.get("punch")), bool(b.get("punch")))
        self.assertEqual([c["text"] for c in b["caps"]], ["b"])
        # a cut right at a shot's start moves the edge instead of leaving a sliver
        spec2 = {"shots": [{"t0": 0.0, "t1": 2.0, "kind": "photo", "row": 0},
                           {"t0": 2.0, "t1": 6.0, "kind": "host", "row": 1, "talk": "c.mp4", "talk_at": 0.0, "caps": []}]}
        runner.jump_cuts(spec2, {1: ("c.mp4", 0.0, 2.0)}, {1: [(2.3, 0.4)]})
        self.assertEqual(len(spec2["shots"]), 2)
        self.assertEqual(spec2["shots"][1]["t0"], 2.3)


class TestCardFill(unittest.TestCase):
    """Phase 2: cards fill the frame (no small boxes on big empty backgrounds); a number card stays <= 3 s."""

    def test_cards_fill_the_frame(self):
        rows, _ = csvplan.read('''line,shot,title,rows,place,year
"Sugar was expensive, so they bulked it up with a cheap white powder.",flow,CUTTING CORNERS,"SUGAR = EXPENSIVE; BULK IT UP; DAFF = CHEAP FILLER",,
"The chemist reached into the wrong barrel and handed over arsenic.",explain,THE SHOP,"barrel = DAFF; +skull = ARSENIC",,
"Around twenty people died and two hundred fell seriously ill.",big,,"~20 = DEAD; 200+ = SERIOUSLY ILL",,
"Ten years later the law changed and poisons had to be labelled.",timeline,WHAT CHANGED,"1858 = POISONING; 1868 = PHARMACY ACT; TODAY = LABELS",,
"In the town of Bradford, one sweet seller had a problem.",map,,A MARKET TOWN,"Bradford, England",1858
''')
        words, dur = fake_words(rows)
        spec = director.direct(rows, words, dur, size=(960, 540))
        spec["subscribe"] = False
        spec["assets"] = {"pictures": {}, "clips": {}, "fallback": None}
        dr = cards.FoodDrawer(spec, spec["assets"])
        for i, s in enumerate(spec["shots"]):
            if s["kind"] in ("host",):
                continue
            fr = dr.frame(dict(s, i=i), s["t0"] + (s["t1"] - s["t0"]) * 0.97)
            share = cards.fill_share(fr, cards.background((960, 540), s.get("tone") or "dark"))
            self.assertGreaterEqual(share, 0.40, f"{s['kind']} fills only {share:.0%} of the frame")
        dr.close()

    def test_number_card_is_short(self):
        rows, _ = csvplan.read('''line,item,name
"This is the everlasting gobstopper, the candy that was made to last forever and somehow never really did.",1,GOBSTOPPER
''')
        words, dur = fake_words(rows)
        spec = director.direct(rows, words, dur, size=(640, 360))
        num = next(s for s in spec["shots"] if s["kind"] == "number")
        self.assertLessEqual(num["t1"] - num["t0"], 3.01)
        # the rest of the line shows what it says (a Flow picture), not a still of the host (owner, 2026-11-23)
        self.assertTrue(any(s["kind"] == "scene" and s.get("pic") for s in spec["shots"]))

    def test_next_card_gets_next_food_icon(self):
        rows, _ = csvplan.read('''line,shot,item,name,find,title
"One.",host,,,,
"Two.",host,,,,
"Three.",host,,,,
"But this next one took its time.",next,,,,A SLOW ONE
"This is black licorice.",number,2,BLACK LICORICE,black licorice,
''')
        words, dur = fake_words(rows)
        spec = director.direct(rows, words, dur, size=(640, 360))
        nxt = next(s for s in spec["shots"] if s["kind"] == "next")
        self.assertEqual(nxt["card"]["icon"], "candy")


class TestItemChanges(unittest.TestCase):
    """Gap A (Happy Meal toys reference): an item already on screen changes on a spoken word - red X, strike + new
    words, tick, stamp, ring - on every card kind that has items, and on a photo."""
    CSV = '''line,shot,title,rows
"It ran Saturday, but Sunday and Monday were canceled.",flow,THE 3-DAY PROMO,"SAT 9; SUN 10 !x@sunday; MON 11 !x@monday"
"The toy was free, until the city made it cost ten cents, and it passed.",big,,"FREE = THE TOY !strike=10¢@cents !tick@passed"
"The filed by line and the claim were stamped dismissed.",folder,THE LAWSUIT,"FILED BY = A MOM; CLAIM = TOYS LURE KIDS !stamp=DISMISSED@dismissed !circle"
"Tim Burton was dropped for the next film.",photo,,"TIM BURTON !x@dropped"
'''

    def test_parse_keeps_label_and_colour(self):
        it = csvplan.parse_rows("SUN 10 !red !x@sunday; FREE = TOY !strike=10¢@cents !tick")
        self.assertEqual((it[0]["label"], it[0]["colour"]), ("SUN 10", "red"))
        self.assertEqual(it[0]["acts"], [{"do": "x", "text": "", "word": "sunday"}])
        self.assertEqual((it[1]["label"], it[1]["value"]), ("FREE", "TOY"))
        self.assertEqual([(a["do"], a["text"], a["word"]) for a in it[1]["acts"]],
                         [("strike", "10¢", "cents"), ("tick", "", "")])
        self.assertEqual(csvplan.parse_rows("A = 1 !red")[0]["acts"], [])

    def plan(self):
        rows, problems = csvplan.read(self.CSV)
        self.assertEqual(problems, [])
        words, dur = fake_words(rows)
        spec = director.direct(rows, words, dur, size=(960, 540))
        spec["subscribe"] = False
        return spec, words

    def test_changes_land_on_their_word_after_the_item(self):
        spec, words = self.plan()
        first = {}
        for s in spec["shots"]:
            first.setdefault(s["row"], s)
        said = {w["word"].strip(",.").lower(): w["start"] for w in words}
        sun = first[0]["card"]["items"][1]
        self.assertAlmostEqual(sun["acts"][0]["at"], max(sun["at"] + 0.4, said["sunday"] - 0.1), places=2)
        free = first[1]["card"]["items"][0]
        self.assertAlmostEqual(free["acts"][0]["at"], max(free["at"] + 0.4, said["cents"] - 0.1), places=2)
        claim = first[2]["card"]["items"][1]
        self.assertGreater(claim["acts"][1]["at"], claim["at"])          # no word: a beat after the item
        self.assertEqual(first[3]["card"]["caption"], "TIM BURTON")
        self.assertTrue(first[3]["card"]["acts"])
        for s in first.values():
            for it in s["card"].get("items", []) + [s["card"]]:
                for ac in it.get("acts") or []:
                    self.assertLessEqual(ac["at"], s["t1"])
                    self.assertTrue(any(abs(e["t"] - ac["at"]) < 1e-6 for e in spec["sfx"]), ac)

    def test_changes_draw_on_the_card(self):
        spec, _ = self.plan()
        with tempfile.TemporaryDirectory() as td:
            pic = os.path.join(td, "p.png")
            Image.new("RGB", (800, 600), (40, 90, 160)).save(pic)
            spec["assets"] = {"pictures": {s["pic"]: pic for s in spec["shots"] if s.get("pic")}, "clips": {}, "fallback": pic}
            dr = cards.FoodDrawer(spec, spec["assets"])
            first = {}
            for i, s in enumerate(spec["shots"]):
                first.setdefault(s["row"], dict(s, i=i))
            for s in first.values():
                c = s["card"]
                acts = [a for it in c.get("items", []) + [c] for a in it.get("acts") or []]
                t_before = min(a["at"] for a in acts) - 0.05
                t_after = min(s["t1"] - 0.01, max(a["at"] for a in acts) + 0.6)
                import numpy as np
                before = np.asarray(dr.frame(s, t_before)).astype(int)
                after = np.asarray(dr.frame(s, t_after)).astype(int)
                red = lambda a: ((a[..., 0] > 180) & (a[..., 1] < 80) & (a[..., 2] < 80)).sum()
                self.assertGreater(red(after), red(before) + 200, f"{s['kind']}: no change drawn")
            dr.close()


class TestRhythm(unittest.TestCase):
    """Gap E (Happy Meal toys reference): drawn cards alternate cream / dark, cold-open teasers show the item they name,
    the checker reports long stretches with nothing new."""
    CSV = '''line,shot,item,title,name,find,rows
"From a doll that started a riot to a toy that burned a wrist.",,,,,,
"In Singapore, a Hello Kitty doll started a riot.",,,,,,
"And in Arkansas, a fitness band burned a kid's wrist.",,,,,,
"These are the most controversial Happy Meal toys ever sold.",title,,MOST CONTROVERSIAL | HAPPY MEAL TOYS,,,
"First, the fitness band.",number,1,2016,STEP-IT ACTIVITY BAND,Step-iT activity band,
"It ran for three days.",calendar,,,,,"SAT 9; SUN 10; MON 11"
"Then the rules changed.",xlist,,,,,"LINING UP; BUYING IN BULK"
"And the price went up.",tag,,,,,"FREE = THE TOY"
"Next, the Hello Kitty dolls.",number,2,2000,HELLO KITTY DOLLS,Hello Kitty doll McDonald's,
'''

    def plan(self):
        rows, problems = csvplan.read(self.CSV)
        self.assertEqual(problems, [])
        words, dur = fake_words(rows)
        return director.direct(rows, words, dur, size=(960, 540))

    def test_teasers_show_their_item(self):
        rows, _ = csvplan.read(self.CSV)
        self.assertEqual(director.teaser_rows(rows), {1: "Hello Kitty doll McDonald's", 2: "Step-iT activity band"})
        spec = self.plan()
        first = {}
        for s in spec["shots"]:
            first.setdefault(s["row"], s)
        self.assertEqual(first[0]["kind"], "host")                  # the hook stays the host
        self.assertEqual((first[1]["kind"], first[2]["kind"]), ("photo", "photo"))
        self.assertEqual(spec["pictures"][first[1]["pic"]]["find"], "Hello Kitty doll McDonald's")

    def test_host_rhythm_leaves_teasers_alone(self):
        from foodfiles import runner
        rows, _ = csvplan.read(self.CSV)
        rows = runner.host_rhythm([dict(r) for r in rows], log=lambda *a: None)
        self.assertEqual([r["shot"] for r in rows[:3]], ["host", "", ""])

    def test_neighbouring_cards_alternate(self):
        spec = self.plan()
        drawn = [s for s in spec["shots"] if s["kind"] in ("number", "calendar", "xlist", "tag")]
        seq = [(s["kind"], s.get("tone")) for s in drawn]
        self.assertEqual(seq[1:4], [("calendar", "dark"), ("xlist", "cream"), ("tag", "dark")])   # after the cream #1 card

    def test_still_stretch_is_reported(self):
        spec = {"duration": 30.0, "rows": [], "pictures": {}, "shots": [
            {"t0": 0.0, "t1": 9.0, "kind": "flow", "row": 0, "card": {"items": [{"at": 0.4}, {"at": 1.0}]}},
            {"t0": 9.0, "t1": 30.0, "kind": "host", "row": 0}]}
        rep = check.check(spec, repair=False)
        self.assertTrue(any("nothing new" in p for p in rep["problems"]))
        self.assertGreater(rep["stats"]["longest_still"], 7.0)


class TestSideNotes(unittest.TestCase):
    """Gap C1-C2: several handwritten notes and comic speech bubbles beside a photo / clip, each on its word."""
    CSV = '''line,shot,title,note,rows
"Batman Forever was brighter, more colorful and much more kid friendly.",photo,,"BRIGHTER; MORE COLORFUL@colorful; KID-FRIENDLY@kid",FOREVER (1995)
"Parents swore they heard it say what the heck, and I'll be damned.",clip,LISTEN FOR YOURSELF,"""WHAT THE F--?!""@heck; ""I'LL BE DAMNED""@damned",
"Pretty harmless, right?",host,,...KINDA,
'''

    def plan(self):
        rows, problems = csvplan.read(self.CSV)
        self.assertEqual(problems, [])
        words, dur = fake_words(rows)
        spec = director.direct(rows, words, dur, size=(960, 540))
        spec["subscribe"] = False
        first = {}
        for i, s in enumerate(spec["shots"]):
            first.setdefault(s["row"], dict(s, i=i))
        return spec, words, first

    def test_notes_parse_and_time(self):
        spec, words, first = self.plan()
        notes = first[0]["card"]["notes"]
        self.assertEqual([(n["text"], n["kind"]) for n in notes],
                         [("BRIGHTER", "note"), ("MORE COLORFUL", "note"), ("KID-FRIENDLY", "note")])
        said = {w["word"].strip(",.?").lower(): w["start"] for w in words}
        self.assertAlmostEqual(notes[1]["at"], said["colorful"] - 0.1, places=2)
        self.assertEqual([n["at"] for n in notes], sorted(n["at"] for n in notes))
        bub = first[1]["card"]["notes"]
        self.assertEqual([(n["text"], n["kind"]) for n in bub], [("WHAT THE F--?!", "bubble"), ("I'LL BE DAMNED", "bubble")])
        self.assertAlmostEqual(bub[1]["at"], said["damned"] - 0.1, places=2)
        self.assertNotIn("note", first[0])                     # no host-style corner note on top of them
        self.assertEqual(first[2]["note"]["text"], "...KINDA")  # host rows keep the old single note
        for n in notes + bub:
            self.assertTrue(any(abs(e["t"] - n["at"]) < 1e-6 and e["name"] == "pop" for e in spec["sfx"]))

    def test_checker_keeps_the_photo_until_its_notes(self):
        spec, _, first = self.plan()
        check.check(spec)            # its "still" repair cuts a card 3 s after its last change: notes count as changes
        ph = next(s for s in spec["shots"] if s["row"] == 0)
        self.assertGreater(ph["t1"], max(n["at"] for n in ph["card"]["notes"]) + 0.3)

    def test_notes_draw_beside_the_picture(self):
        import numpy as np
        spec, _, first = self.plan()
        with tempfile.TemporaryDirectory() as td:
            pic = os.path.join(td, "p.png")
            Image.new("RGB", (600, 800), (40, 90, 160)).save(pic)
            spec["assets"] = {"pictures": {s["pic"]: pic for s in spec["shots"] if s.get("pic")}, "clips": {}, "fallback": pic}
            dr = cards.FoodDrawer(spec, spec["assets"])
            for k in (0, 1):
                s = first[k]
                ns = s["card"]["notes"]
                before = np.asarray(dr.frame(s, ns[0]["at"] - 0.05)).astype(int)
                after = np.asarray(dr.frame(s, min(s["t1"] - 0.01, ns[-1]["at"] + 0.7))).astype(int)
                x0, y0, x1, y1 = (int(v) for v in dr._boxes["pic"])
                diff = np.abs(after - before).max(axis=2) > 60
                outside = diff.copy()
                outside[max(0, y0):y1, max(0, x0):x1] = False
                self.assertGreater(outside.sum(), 800, f"row {k}: nothing written beside the picture")
            dr.close()


class TestStoryCards(unittest.TestCase):
    """Gap B1-B6 (Happy Meal toys reference): calendar, price, tag, ruler, meter, xlist - each builds, fills the frame,
    draws without assets and takes gap-A changes on its items."""
    CSV = '''line,shot,title,name,rows
"It was only supposed to run for a three-day weekend, Saturday, Sunday and Monday.",calendar,AUGUST 2025 · JAPAN,,"SAT 9; SUN 10 !x@sunday; MON 11"
"A Happy Set cost five hundred and ten yen, but the rarest cards sold for over a thousand dollars.",price,,,"bag = ¥510 | ≈ $3.40; ? = $1,000+ | THE RAREST CARDS"
"The toy used to be free, until the city made it cost ten cents, and the money was donated.",tag,SAN FRANCISCO · 2011,,"FREE = THE TOY !strike=10¢@cents; DONATED TO CHARITY = heart"
"Happy Meals were for kids aged one to ten, but the movie was rated PG-13.",ruler,WHO HAPPY MEALS WERE FOR,,"SCALE = 1-14; AGES 1-10 = 1-10; PG-13 = 13 !red"
"A free toy only if the meal stays under six hundred calories, and this one came in at five ninety.",meter,THE LAW,burger,"LIMIT = 600; 590 = CALORIES !tick@ninety"
"So the new rules banned lining up again and again, buying past the limit, and intimidating the staff.",xlist,THE NEW RULES,,"LINING UP AGAIN AND AGAIN; BUYING PAST THE LIMIT; INTIMIDATING THE STAFF"
"The movie opened June nineteen, and by July four the letters came in.",,,,"JUNE 19 = MOVIE OPENS; > NOT EVEN 2 WEEKS LATER; JULY 4 = ANGRY LETTERS"
'''

    def plan(self):
        rows, problems = csvplan.read(self.CSV)
        self.assertEqual(problems, [])
        words, dur = fake_words(rows)
        spec = director.direct(rows, words, dur, size=(960, 540))
        spec["subscribe"] = False
        return spec

    def firsts(self, spec):
        first = {}
        for i, s in enumerate(spec["shots"]):
            first.setdefault(s["row"], dict(s, i=i))
        return first

    def test_kinds(self):
        first = self.firsts(self.plan())
        self.assertEqual([first[k]["kind"] for k in sorted(first)],
                         ["calendar", "price", "tag", "ruler", "meter", "xlist", "calendar"])
        self.assertEqual(first[4]["card"]["icon"], "burger")
        self.assertEqual(csvplan.norm_shot("rules"), "xlist")

    def test_draw_fill_and_changes(self):
        import numpy as np
        spec = self.plan()
        spec["assets"] = {"pictures": {}, "clips": {}, "fallback": None}
        dr = cards.FoodDrawer(spec, spec["assets"])
        for s in self.firsts(spec).values():
            for q in (0.0, 0.02, 0.05, 0.1, 0.2, 0.35, 0.5, 0.7):   # every stage of the build draws (meter fill crashed at 2 %)
                dr.frame(s, s["t0"] + (s["t1"] - s["t0"]) * q)
            fr = dr.frame(s, s["t0"] + (s["t1"] - s["t0"]) * 0.95)
            share = cards.fill_share(fr, cards.background((960, 540), s.get("tone") or "dark"))
            self.assertGreaterEqual(share, 0.40, f"{s['kind']} fills only {share:.0%}")
            drawn = [it for it in s["card"]["items"] if it["label"].strip().lower() != "scale"]   # SCALE only sets the line
            self.assertEqual(len(dr._boxes), len(drawn), f"{s['kind']}: every item has a box")
        # the strike on the tag lands: red pixels appear after its word
        s = self.firsts(spec)[2]
        ac = s["card"]["items"][0]["acts"][0]
        red = lambda im: ((np.asarray(im)[..., 0] > 180) & (np.asarray(im)[..., 1] < 80)).sum()
        self.assertGreater(red(dr.frame(s, min(s["t1"] - 0.01, ac["at"] + 0.6))), red(dr.frame(s, ac["at"] - 0.05)) + 200)
        dr.close()


class TestPhase3Cards(unittest.TestCase):
    """Phase 3: the reference's other card types, our own drawing; each builds, fills the frame and draws without assets."""
    CSV = '''line,shot,title,name,place,rows
"Franchise owners were paying for everything, while corporate kept collecting the money.",compare,WHO PAID,,,"FRANCHISE OWNERS = man; CORPORATE = money"
"Inside the home, police found two things that should never be near a candy bowl.",evidence,FOUND INSIDE THE HOME,,,"METH = pill; MARIJUANA = germ"
"The kids were dealing with shortness of breath, nausea and a racing heart.",symptoms,WHAT KIDS WERE DEALING WITH,kid,,"SHORTNESS OF BREATH; NAUSEA; RACING HEART"
"Then the states piled on, starting with Illinois, then Connecticut, then Texas.",states,THE STATES PILED ON,,"Illinois; Connecticut; Texas","A; B; C"
"Even the company's own website admitted how much caffeine was in one bottle.",browser,company site,FAQ,,"Each bottle has *200 mg of caffeine*."
"And the box itself got a lot heavier over the years, even though the price went up too.",scale,,box,,A LOT HEAVIER
"This is what the store shelf looked like before, and this is what it looked like after the recall.",beforeafter,,,,"BEFORE; AFTER"
"Four kids ended up in the hospital in a single afternoon, all from the same school lunch.",tally,,,,"kid x 4 = KIDS HOSPITALIZED"
"But it still wasn't enough to save the company, and the worst part was still coming.",host,BUT IT STILL WASN'T ENOUGH,,,
'''

    def plan(self):
        rows, problems = csvplan.read(self.CSV)
        self.assertEqual(problems, [])
        words, dur = fake_words(rows)
        spec = director.direct(rows, words, dur, size=(960, 540))
        spec["subscribe"] = False
        return spec

    def test_kinds_and_cards(self):
        spec = self.plan()
        first = {}
        for s in spec["shots"]:
            first.setdefault(s["row"], s)
        kinds = [first[k]["kind"] for k in sorted(first)]
        self.assertEqual(kinds, ["compare", "evidence", "symptoms", "states", "browser", "scale", "beforeafter", "tally", "host"])
        self.assertEqual([it["icon"] for it in first[0]["card"]["items"]], ["man", "money"])
        self.assertEqual(len(first[3]["card"]["places"]), 3)
        self.assertEqual((first[7]["card"]["icon"], first[7]["card"]["count"]), ("kid", 4))
        self.assertEqual(first[8]["banner"]["text"], "BUT IT STILL WASN'T ENOUGH")

    def test_draw_and_fill(self):
        with tempfile.TemporaryDirectory() as td:
            host = os.path.join(td, "set.png")
            Image.new("RGB", (800, 450), (90, 70, 50)).save(host)
            spec = self.plan()
            spec["host"] = {"set_image": host}
            spec["assets"] = {"pictures": {}, "clips": {}, "fallback": host}
            dr = cards.FoodDrawer(spec, spec["assets"])
            for i, s in enumerate(spec["shots"]):
                fr = dr.frame(dict(s, i=i), s["t0"] + (s["t1"] - s["t0"]) * 0.95)
                if s["kind"] != "host" and s["kind"] != "compare":
                    share = cards.fill_share(fr, cards.background((960, 540), s.get("tone") or "dark"))
                    self.assertGreaterEqual(share, 0.40, f"{s['kind']} fills only {share:.0%}")
            dr.close()


class TestFlatScenes(unittest.TestCase):
    """Phase 4: flat cartoon mini scenes - places made once by Flow, code-drawn people acting it out."""

    def test_parse(self):
        from foodfiles import scene2d as S2
        sc = S2.parse("man: carry turkey; kid: sick; say = HEAVY!; list = A | B; monitor; count; label = 2 HURT")
        self.assertEqual([(a["who"], a["action"], a["prop"]) for a in sc["actors"]], [("man", "carry", "turkey"), ("kid", "sick", None)])
        self.assertEqual((sc["say"], sc["list"], sc["monitor"], sc["count"], sc["label"]), ("HEAVY!", ["A", "B"], True, True, "2 HURT"))
        self.assertEqual(S2.norm_place("School Classroom"), "classroom")
        self.assertEqual(S2.parse("alien: dance")["actors"][0]["who"], "man")   # unknown names fall back, never fail

    def test_every_pose_draws(self):
        from foodfiles import scene2d as S2
        for who in S2.WHO:
            for act in S2.ACTIONS:
                im = S2.person(who, act, 0.5, 160, prop="apple")
                self.assertGreater(im.getbbox()[3] - im.getbbox()[1], 40, (who, act))

    def test_scene_shot_and_place_picture(self):
        from foodfiles import scene2d as S2
        rows, problems = csvplan.read('''line,shot,place,rows
"Four kids got sick at the school feast that same afternoon, one after another.",cartoon,classroom,"kid: sick; kid: sick; count; label = 2 KIDS"
''')
        self.assertEqual(problems, [])
        words, dur = fake_words(rows)
        spec = director.direct(rows, words, dur, size=(640, 360))
        s = spec["shots"][0]
        self.assertEqual(s["kind"], "scene2d")
        self.assertEqual(s["card"]["pic"], S2.place_key("classroom"))
        self.assertIn("classroom", spec["pictures"][s["card"]["pic"]]["prompt"])
        self.assertIn("no people", spec["pictures"][s["card"]["pic"]]["prompt"])   # Flow paints the empty place only
        spec["subscribe"] = False
        spec["assets"] = {"pictures": {}, "clips": {}, "fallback": None}
        dr = cards.FoodDrawer(spec, spec["assets"])
        fr = dr.frame(dict(s, i=0), s["t0"] + (s["t1"] - s["t0"]) * 0.8)    # no Flow picture yet: the drawn stand-in
        self.assertEqual(fr.size, (640, 360))
        dr.close()


class TestScriptCheck(unittest.TestCase):
    """docs/food_files/SCRIPT_STUDY.md: scripts are measured against the top videos' format before they become a CSV."""

    def item(self, n, bridge=True):
        body = (f"This is candy number {n}, a sweet that every kid knew. And it looked harmless, right? Well, in 2003 a "
                f"9-year-old girl in Starke, Florida bit into one and it burst. So what happened? The outer layers stay hard "
                f"while the middle turns to molten sugar, and to put that in perspective it was hotter than boiling water. "
                f"But here's the part nobody expected: it happened again a year later to two more kids. And in the end the "
                f"family sued, the company settled, and 70 million were recalled. So, yeah, that one hurt. ")
        body = body * 3
        return body + ("But while that one burst in a second, this next one took its time." if bridge else "")

    def good(self):
        open_ = ("From a gobstopper that burned a girl's face to a gummy that got toddlers high, these are the deadliest "
                 "candies ever sold. But first, we're starting with the gobstopper.")
        items = [self.item(i, bridge=i < 9) for i in range(1, 10)]
        items[4] = items[4].replace("this next one took its time.", "this next one took its time. But if you think that is as "
                                    "bad as it gets, we still got two more.")
        outro = ("So the next time you open a candy bag, check the label. And the next time you grab a snack, be careful there "
                 "too, because these are the deadliest snacks ever sold. So click this video right here, and I'll catch you "
                 "in the next one.")
        return "\n\n".join([open_] + items + [outro])

    def test_a_script_in_the_format_passes(self):
        from foodfiles import scriptcheck as SC
        r = SC.check(self.good())
        self.assertEqual(r["problems"], [], r["problems"])
        self.assertEqual(r["stats"]["items"], 9)

    def test_missing_pieces_are_named(self):
        from foodfiles import scriptcheck as SC
        bad = self.good().replace("From a gobstopper", "Hi everyone, today a gobstopper").replace("click this video right here", "bye")
        bad = bad.replace("in 2003 a 9-year-old girl in Starke, Florida", "once somebody somewhere")
        probs = " | ".join(SC.check(bad)["problems"])
        self.assertIn("cold open", probs)
        self.assertIn("outro", probs)

    def test_our_old_sample_is_too_short(self):
        from foodfiles import scriptcheck as SC
        rows, _ = csvplan.read(str(Path(__file__).resolve().parent / "foodfiles" / "samples" / "sweets_two_items.csv"))
        r = SC.check(" ".join(x["line"] for x in rows if x["line"]))
        self.assertFalse(r["ok"])


class TestHostStills(unittest.TestCase):
    """Free test mode (owner, 2026-11-22): Flow pictures of the host instead of video clips while testing."""

    def test_poses_cycle_without_repeats(self):
        from foodfiles import runner, host
        spec = {"shots": [{"kind": k} for k in ("host", "host", "big", "host", "split", "host")]}
        runner.assign_stills(spec, ["p1", "p2", "p3"])
        got = [s.get("still") for s in spec["shots"]]
        self.assertIsNone(got[2])
        seq = [g for g in got if g]
        self.assertTrue(all(a != b for a, b in zip(seq, seq[1:])))
        jobs = host.pose_jobs(host.THEO)
        self.assertEqual(len(jobs), 8)
        self.assertTrue(all("reference pictures" in p for p in jobs.values()))


class TestCommonsBreaker(unittest.TestCase):
    def test_two_refusals_stop_the_requests(self):
        from foodfiles import sources
        sources.BREAKER.update(refused=0, open_until=0.0)
        for _ in range(2):
            sources._refused(RuntimeError("429 Client Error: Too Many Requests"))
        self.assertTrue(sources.breaker_open())
        self.assertIsNone(sources.commons("kx", "anything"))      # no request while it is open
        sources.BREAKER.update(refused=0, open_until=0.0)


class TestCommonsMisses(unittest.TestCase):
    def test_a_miss_is_not_asked_again_for_a_week(self):
        from foodfiles import sources
        from prepper_host import flow
        with tempfile.TemporaryDirectory() as td, unittest.mock.patch.object(flow, "LIB", Path(td)):
            self.assertFalse(sources.missed_lately("Peppermint  Humbugs"))
            sources.remember_miss("peppermint humbugs")
            self.assertTrue(sources.missed_lately("Peppermint  Humbugs"))
            sources.BREAKER.update(refused=0, open_until=0.0)
            with unittest.mock.patch.object(sources, "_get_json", side_effect=AssertionError("asked again")):
                self.assertIsNone(sources.commons("k2", "peppermint humbugs"))
        self.assertNotIn("github", sources.UA.lower())      # owner: no repo link in requests


class TestFrontLoadedClips(unittest.TestCase):
    """Owner, 2026-11-22: fewest Flow videos - more at the start, less at the end; poses fit the line's mood."""

    def test_budget_goes_to_the_opening(self):
        from foodfiles import runner
        rows = [{"n": i + 1, "line": f"Line number {i} is a short host line here.", "shot": "host", "visual": ""} for i in range(40)]
        rows2 = [dict(r, say=True) for r in rows]
        spec = {"duration": 600.0, "shots": [{"row": i, "t0": i * 15.0, "kind": "host"} for i in range(40)]}
        out = runner.front_load(rows2, rows, spec, budget=10, log=lambda m: None)
        said = [r["n"] for r in out if r.get("say")]
        self.assertEqual(len(said), 10)
        early = sum(1 for n in said if (n - 1) * 15.0 < 150)
        late = sum(1 for n in said if (n - 1) * 15.0 > 360)
        self.assertGreaterEqual(early, 6)
        self.assertLessEqual(late, 1)
        self.assertTrue(any(r["shot"] == "scene" for r in out if (r["n"] - 1) * 15.0 > 360))   # late lines become pictures

    def test_no_laughing_on_grave_lines(self):
        from foodfiles import runner
        poses = [f"ff_host_theo_pose_{i}" for i in range(1, 9)]
        for line in ("And by the end, more than a hundred people were dead.", "He died the next day.",
                     "Fourteen kids developed kidney failure."):
            self.assertNotEqual(runner.pose_for(line, poses), "ff_host_theo_pose_4", line)   # pose 4 = laughing
        self.assertEqual(runner.pose_for("Pretty ironic.", poses), "ff_host_theo_pose_4")


if __name__ == "__main__":
    unittest.main()


def test_host_rhythm_opens_with_host_and_keeps_words():
    from foodfiles import runner
    rows = [dict({c: "" for c in ("line", "shot", "item", "title", "name", "year", "place", "visual", "stamp", "note",
                                  "rows", "source", "find", "url")}, **kw) for kw in (
        {"line": "Walk up to the counter, ask for a serum, and pay one hundred and fifty dollars for it today.", "shot": "big",
         "rows": "$150 = SERUM"},
        {"line": "Number seven is the snail essence.", "item": "7", "name": "SNAIL"},
        {"line": "It sounds like a dare.", "shot": "scene", "visual": "a snail"},
    )]
    words = " ".join(r["line"] for r in rows)
    out = runner.host_rhythm([dict(r) for r in rows], log=lambda m: None)
    assert out[0]["shot"] == "host" and out[1]["shot"] == "big"           # cut at a comma: host says the first half
    assert " ".join(r["line"] for r in out) == words
    assert out[-1]["shot"] == "host"                                      # the line after a #N card


def test_wall_drops_fragment_counters():
    from foodfiles import wall_moments as W
    assert not W.clean_counter({"value": 3, "fmt": {}, "caption": "AISLES PAST THE PAPER"})
    assert not W.clean_counter({"value": 2, "fmt": {"suf": "%"}, "caption": "NIACINAMIDE TO HELP YOUR"})
    assert not W.clean_counter({"value": 8, "fmt": {}, "caption": "MOISTURIZER"})
    assert W.clean_counter({"value": 96, "fmt": {"suf": "%"}, "caption": "SNAIL FILTRATE"})


def test_skin_care_is_wired_into_the_app():
    root = Path(__file__).resolve().parent
    app_src = (root / "app.py").read_text(encoding="utf-8")
    for hook in ("from ui import skincare_section as _sk_section", "_sk_section.activate(self)", "_sk_section.cta(self, action)",
                 "_sk_section.sync_cta(self)", "_sk_section.resume_on_open(self)", 'return "Skin Care"',
                 '("sk_generate", "sk_render", "sk_cancel")'):
        assert hook in app_src, hook
    from ui import style_registry as R
    import export_state
    import visual_bridge
    from ui import skincare_section as S
    from autorun import job as J
    import make_video as MV
    assert "Skin Care" in R.STANDALONE and R.group_of("Skin Care") == "Explainers"
    assert "Skin Care" in R.EXTRA_CARDS and "Skin Care" in R.EXTRA_BLURBS
    assert export_state.STYLE_LABELS["skincare"] == "Skin Care"
    assert visual_bridge.OWNERS["skincare"][0] == "_sk_active"
    assert S.STYLE == "Skin Care" and "mia" in S.HOSTS.values() and next(iter(S.VOICES.values())) == "en-US-AvaNeural"
    assert J.STYLES["skin-care"]["fields"]["csv"] == "_sk_csv_var" and MV.STYLES["skin-care"][3] == "Skin Care"
    src = (root / "ui" / "skincare_section.py").read_text(encoding="utf-8")
    assert "_ff_" not in src and '"foodfiles"' not in src            # never shares the Food Files page's settings or folder


def test_mia_host_pack_is_a_woman_with_her_own_brand():
    import json
    meta = json.loads((Path(__file__).resolve().parent / "foodfiles" / "hosts" / "mia" / "host.json").read_text())
    assert meta["who"] == "woman" and meta["voice"] == "Aoede" and meta["brand"] == "SKIN FILES"
    from prepper_host import flowvoice as fv
    p = fv.clip_prompt(meta, "Hello there.")
    assert "The woman from the reference pictures" in p and "She speaks" in p and " he " not in p.lower()


class TestNoHostPictures(unittest.TestCase):
    """Owner 2026-12-07: host pictures showed in the video; visuals too few."""

    def test_host_never_in_video_pictures(self):
        from foodfiles import host as fh
        self.assertNotIn("{host}", fh.no_host("{host} holding a jawbreaker"))
        rows = [dict({c: "" for c in csvplan.COLS}, line="He held the candy up to the light and smiled.", shot="scene",
                     visual="{host} holding a jawbreaker", n=1)]
        words = [{"word": w, "start": i * 0.4, "end": i * 0.4 + 0.35} for i, w in enumerate(rows[0]["line"].split())]
        spec = director.direct(rows, words, 4.0)
        self.assertTrue(all(not p.get("host") and "{host}" not in p.get("prompt", "") for p in spec["pictures"].values()))

    def test_long_line_gets_different_pictures(self):
        line = " ".join(["word"] * 30)
        rows = [dict({c: "" for c in csvplan.COLS}, line=line, shot="scene", n=1)]
        words = [{"word": "word", "start": i * 0.4, "end": i * 0.4 + 0.35} for i in range(30)]
        spec = director.direct(rows, words, 12.0)
        pics = [s["pic"] for s in spec["shots"]]
        self.assertGreaterEqual(len(pics), 3)
        self.assertTrue(all(a != b for a, b in zip(pics, pics[1:])))

    def test_host_shot_never_runs_past_its_clip(self):
        from foodfiles import runner
        rows = [dict({c: "" for c in csvplan.COLS}, line="So that one is real.", n=1)]
        spec = {"rows": rows, "pictures": {}, "shots": [
            {"t0": 0.0, "t1": 6.0, "kind": "host", "row": 0, "talk": "c.mp4", "talk_at": 0.5, "talk_loop": False, "caps": []},
            {"t0": 6.0, "t1": 8.0, "kind": "host", "row": 0, "talk": "c.mp4", "talk_at": 6.5, "talk_loop": False, "caps": []}]}
        self.assertEqual(runner.fit_talk(spec, clip_len=lambda p: 5.0), 2)
        kinds = [(s["kind"], s["t0"], s["t1"]) for s in spec["shots"]]
        self.assertEqual(kinds, [("host", 0.0, 4.5), ("scene", 4.5, 6.0), ("scene", 6.0, 8.0)])
        self.assertNotEqual(spec["shots"][1]["pic"], spec["shots"][2]["pic"])

    def test_missing_picture_borrows_a_near_one(self):
        from foodfiles import runner
        spec = {"shots": [{"kind": "scene", "pic": p} for p in ("a", "b", "x", "c", "d")]}
        self.assertEqual(runner.fill_missing(spec, {"a": 1, "b": 1, "c": 1, "d": 1}), 1)
        self.assertEqual(spec["shots"][2]["pic"], "a")
