"""Hometown Countdown (hometown/, ui/hometown_section.py): the countdown rows, the plan transform on the Hybrid engine (map pins,
#N item cards, timeline, law, then-vs-now and archive cards), the cards' drawing, the prompt, the style card and the no-click
style. Nothing is fetched: Commons is replaced by a fake; the hybrid/ folder is only read."""
from __future__ import annotations

import csv
import io
import json
import tempfile
import types
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent
SAMPLE_CSV = ROOT / "hometown" / "samples" / "kentucky_3.csv"
SAMPLE_SCRIPT = ROOT / "hometown" / "samples" / "kentucky_3.txt"


def words_of(script: str, wps: float = 2.5):
    """A narrator who says every word of the script evenly (what Whisper would hear)."""
    out, t = [], 0.4
    for w in script.split():
        out.append((w, round(t, 3), round(t + 0.3, 3)))
        t += 1.0 / wps
    return out, t + 0.6


def sample_plan():
    from hometown import rows
    from hybrid.beat_csv import plan_from_csv
    text = SAMPLE_CSV.read_text(encoding="utf-8")
    words, dur = words_of(SAMPLE_SCRIPT.read_text(encoding="utf-8"))
    cd = rows.read(text)
    plan = plan_from_csv(rows.strip_rows(text), words, dur)
    return plan, cd


def picture(path: Path, colour=(200, 120, 60)) -> str:
    im = Image.new("RGB", (800, 600), colour)
    for x in range(0, 800, 40):
        im.paste((40, 90, 160), (x, 0, x + 12, 600))
    im.save(path)
    return str(path)


class RowsTest(unittest.TestCase):
    def test_sample_rows_are_read_and_blanked(self):
        from hometown import rows
        text = SAMPLE_CSV.read_text(encoding="utf-8")
        cd = rows.read(text)
        self.assertEqual(cd.problems, [])
        self.assertEqual(cd.state, "Kentucky")
        self.assertEqual(cd.total, 3)
        self.assertEqual([rows.number(r) for r in cd.items], [3, 2, 1])
        self.assertEqual({r.kind for r in cd.rows}, {"setup", "item", "law", "thenvsnow", "timeline", "archive"})
        stripped = rows.strip_rows(text)
        self.assertNotIn(",countdown,", stripped)
        self.assertEqual(len(list(csv.reader(io.StringIO(stripped)))), len(list(csv.reader(io.StringIO(text)))))   # blanked, not removed
        self.assertEqual(rows.strip_rows("beat,row\nb1,beat\n"), "beat,row\nb1,beat\n")   # no countdown rows: untouched

    def test_bad_type_is_reported(self):
        from hometown import rows
        cd = rows.read("beat,row,type\nb1,countdown,banana\nb1,countdown,law\n")
        self.assertEqual(len(cd.rows), 1)
        self.assertIn("banana", cd.problems[0])

    def test_query_strips_source_prefixes(self):
        from hometown.rows import query
        self.assertEqual(query("photo:Bardstown courthouse"), "Bardstown courthouse")
        self.assertEqual(query("stock_image: old mall"), "old mall")


class ApplyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_sample_gets_all_cards_pins_and_a_seamless_plan(self):
        from hometown import ID_SUFFIX
        from hometown.apply import apply
        plan, cd = sample_plan()
        notes = apply(plan, cd, self.tmp)
        cards = [b for b in plan.beats if b.id.endswith(ID_SUFFIX)]
        kinds = [b.purpose.split()[1] for b in cards]
        self.assertEqual(sorted(kinds), sorted(["item", "item", "item", "law", "thenvsnow", "timeline", "archive"]), notes)
        for a, b in zip(plan.beats, plan.beats[1:]):        # no gap, no overlap
            self.assertAlmostEqual(a.end, b.start, places=2, msg=f"{a.id} -> {b.id}")
        self.assertAlmostEqual(plan.beats[-1].end, plan.duration, places=2)
        ids = [b.id for b in plan.beats]
        for pin, item in (("b2", "b2_item_ht"), ("b6", "b6_item_ht"), ("b9", "b9_item_ht")):   # map pin, then the #N card
            self.assertEqual(ids[ids.index(item) - 1], pin)
            self.assertTrue(any(l.type == "marker" for l in plan.beats[ids.index(pin)].layers))
        fills = [l for b in plan.beats for l in b.layers if l.type == "fill" and l.place == "Kentucky"]
        self.assertEqual(len(fills), 1)                      # the state lit up once, until the end
        self.assertEqual(fills[0].until, "end")
        listed = json.loads((self.tmp / "cards.json").read_text())
        self.assertEqual(len(listed), 7)
        items = sorted((s["card"]["num"], s["card"]["pos"], s["card"]["total"]) for s in listed.values() if s["kind"] == "item")
        self.assertEqual(items, [(1, 3, 3), (2, 2, 3), (3, 1, 3)])
        louisville = next(s for s in listed.values() if s["kind"] == "item" and s["card"]["num"] == 1)
        self.assertTrue(louisville["card"]["archival"])
        for b in cards:                                       # each card beat plays its own MP4, as long as the beat plus its dissolves
            self.assertEqual(len(b.clips), 1)
            self.assertIn(Path(b.clips[0].asset).name, listed)
            self.assertGreaterEqual(b.clips[0].dur, b.end - b.start)
            self.assertTrue(b.keep_overlays)
        from hybrid.compile import plan_to_rows
        plan_to_rows(plan)                                    # still a plan the Hybrid compiler takes

    def test_second_apply_gives_the_same_plan(self):
        from hometown.apply import apply
        plan, cd = sample_plan()
        apply(plan, cd, self.tmp)
        first = [(b.id, b.start, b.end) for b in plan.beats]
        apply(plan, cd, self.tmp)
        self.assertEqual([(b.id, b.start, b.end) for b in plan.beats], first)

    def test_item_on_footage_gets_a_carved_map_pin(self):
        from hometown import rows
        from hometown.apply import apply
        from hybrid.beat_csv import plan_from_csv
        text = ("beat,row,vo_anchor,mode,type,id,place,frame,label,sub,text,role,kind,value_from,value_to,format,anchor,until,hold,asset,dur,why\n"
                ",countdown,,,setup,,Indiana,,,,,,,,13,,,,,,,\n"
                "b1,beat,,footage,,,,,,,Number thirteen is a rule about wells on your own land that almost nobody in the state has heard of before today.,,,,,,,,,,,\n"
                "b1,clip,,,,,,,,,,,,,,,,,,stock_video:a farm well,,\n"
                "b1,countdown,,,item,13,\"39.17,-86.53\",,Your Own Well,Bloomington,,,,,,,,,,,,\n"
                "b2,beat,,map,,,Indiana,country,,,And that is only the start of the list we have for you today.,,,,,,,,,,,\n")
        plan = plan_from_csv(self._with_start(rows.strip_rows(text)), (), 22.0)
        cd = rows.read(text)
        notes = apply(plan, cd, self.tmp)
        ids = [b.id for b in plan.beats]
        self.assertEqual(ids[:3], ["b1_pin_ht", "b1_item_ht", "b1"], notes)
        pin = plan.beats[0]
        self.assertEqual((pin.mode, pin.cam_place, pin.cam_frame, pin.cam_move), ("map", "39.17,-86.53", "local", "push_in"))   # flies into the town
        self.assertTrue(any(c.action == "start" for c in pin.camera))     # the map starts on the pin
        self.assertEqual(sum(1 for b in plan.beats for c in b.camera if c.action == "start"), 1)
        self.assertTrue(any(l.type == "marker" and l.label == "BLOOMINGTON" for l in pin.layers))

    @staticmethod
    def _with_start(text):
        rows_ = list(csv.reader(io.StringIO(text)))
        head = rows_[0] + ["start"]
        out = [head]
        for r in rows_[1:]:
            r = r + [""] * (len(head) - 1 - len(r)) + [""]
            if r[1] == "beat":
                r[-1] = "0" if r[0] == "b1" else "14"
            out.append(r)
        buf = io.StringIO()
        csv.writer(buf, lineterminator="\n").writerows(out)
        return buf.getvalue()

    def test_cards_never_cover_the_host(self):
        import copy
        from hometown.apply import apply
        from hybrid.plan import Beat, Clip
        plan, cd = sample_plan()
        b3 = next(b for b in plan.beats if b.id == "b3")
        host = Beat(id="h1_host", mode="footage", start=b3.start, end=b3.start + 3.0, clips=[Clip(asset="host.mp4", dur=3.0)])
        b3.start = host.end
        plan.beats.insert(plan.beats.index(b3), host)
        apply(plan, cd, self.tmp)
        card = next(b for b in plan.beats if b.id == "b2_item_ht")
        self.assertGreaterEqual(card.start, host.end - 1e-6)
        self.assertIn(host, plan.beats)
        self.assertAlmostEqual(host.end - host.start, 3.0)

    def test_no_countdown_rows_change_nothing(self):
        from hometown import rows
        from hometown.apply import apply
        plan, _ = sample_plan()
        before = [(b.id, b.start, b.end) for b in plan.beats]
        self.assertEqual(apply(plan, rows.read("beat,row\nb1,beat\n"), self.tmp), [])
        self.assertEqual([(b.id, b.start, b.end) for b in plan.beats], before)


class CardsTest(unittest.TestCase):
    def test_every_card_draws_and_moves(self):
        from hometown.cards import HometownDrawer, highlight_words
        tmp = Path(tempfile.mkdtemp())
        pics = {k: picture(tmp / f"{k}.png", c) for k, c in (("item", (200, 120, 60)), ("then", (90, 160, 90)), ("now", (60, 60, 200)), ("t0", (220, 200, 40)), ("pic", (150, 90, 160)))}
        cards = {
            "item": {"num": 7, "total": 13, "pos": 7, "name": "Hot Brown", "place": "Louisville, Kentucky", "pic": "item", "archival": True},
            "timeline": {"title": "History", "items": [{"year": "1959", "text": "Opens", "pic": "t0"}, {"year": "1990", "text": "Closes", "pic": ""}]},
            "law": {"section": "IC 1-2-3", "header": "INDIANA CODE", "text": "You may not [dig a well] here.", "stamp": "ILLEGAL"},
            "thenvsnow": {"title": "Mall", "then": {"pic": "then", "year": "1978"}, "now": {"pic": "now", "year": "2024"}},
            "archive": {"pic": "pic", "year": "1974", "caption": "The fair"},
            "stat": {"from": 0, "to": 150, "suffix": "+", "unit": "restaurants", "caption": "across the South", "pic": "pic"},
            "headline": {"masthead": "THE COURIER", "date": "AUGUST 12, 1987", "headline": "Kingdom opens its gates", "pic": "pic"},
        }
        for kind, card in cards.items():
            shot = {"kind": "ht_" + kind, "t0": 0.0, "t1": 6.0, "card": dict(card, credit="Photo: test"), "i": 0}
            dr = HometownDrawer({"size": [480, 270], "fps": 30, "duration": 6.0, "shots": [shot], "subscribe": False}, {"pictures": pics})
            a, b = dr.frame(shot, 0.3), dr.frame(shot, 5.5)
            self.assertEqual(a.size, (480, 270), kind)
            self.assertNotEqual(a.tobytes(), b.tobytes(), f"{kind} card does not move")
        self.assertEqual(highlight_words("a [b c] d"), [("a", False), ("b", True), ("c", True), ("d", False)])

    def test_archival_treatment_fades_the_colour(self):
        from hometown.look import archival
        im = Image.new("RGB", (64, 64), (20, 200, 40))
        out = archival(im)
        r, g, b = out.resize((1, 1)).getpixel((0, 0))
        self.assertLess(g - min(r, b), 200 - 20)             # less saturated
        self.assertGreater(min(r, g, b), 15)                 # lifted blacks

    def test_render_all_draws_each_missing_card_once(self):
        from hometown import render
        from hometown.apply import apply
        tmp = Path(tempfile.mkdtemp())
        plan, cd = sample_plan()
        apply(plan, cd, tmp)
        listed = json.loads((tmp / "cards.json").read_text())
        keep = next(iter(listed))                             # draw one card only, small and short, to keep the test quick
        (tmp / "cards.json").write_text(json.dumps({keep: dict(listed[keep], duration=0.5)}))
        pic = picture(tmp / "p.png")
        asked = []
        fake = lambda q, log=print: (asked.append(q) or {k: pic for k in q}, ["Jane / CC BY 4.0"])  # noqa: E731
        orig = render.SIZE
        render.SIZE = (320, 180)
        render.draw_card.__defaults__ = ((320, 180), 30)
        try:
            done = render.render_all(tmp, None, log=lambda m: None, workers=1, fetch=fake)
        finally:
            render.SIZE = orig
            render.draw_card.__defaults__ = (orig, 30)
        self.assertEqual(len(done), 1)
        self.assertTrue(Path(done[0]).stat().st_size > 0)
        self.assertEqual(render.missing(tmp), [])
        self.assertEqual(render.render_all(tmp, None, log=lambda m: None, workers=1, fetch=fake), [])   # kept, not drawn again

    def test_pictures_go_through_commons_with_credit(self):
        from hometown import pictures
        seen = []

        def commons(key, q, log=print):
            seen.append((key, q))
            return {"path": "/x.png", "credit": "Ann / CC BY-SA 4.0"} if "mall" in q else None
        paths, credits = pictures.fetch({"then": "old mall", "now": "nothing here"}, log=lambda m: None, commons=commons)
        self.assertEqual(paths, {"then": "/x.png"})
        self.assertTrue(all(k.startswith("ht_") for k, _ in seen))
        self.assertEqual(pictures.credit_line(credits), "Photo: Ann / CC BY-SA 4.0")


class OpenverseFallbackTest(unittest.TestCase):
    def test_a_commons_miss_asks_openverse_and_takes_only_a_matching_photo(self):
        from hometown import pictures
        from prepper_host import flow
        tmp = Path(tempfile.mkdtemp())
        old = flow.LIB
        flow.LIB = tmp
        try:
            c = types.SimpleNamespace
            hits = [c(width=1600, url="u1", author="A", source_url="", extra={"alt": "a dog on a beach", "tags": ""}),
                    c(width=1600, url="u2", author="Bo", source_url="p", extra={"alt": "Burger Chef restaurant 1975", "tags": "", "license": "by", "license_version": "2.0"})]
            buf = io.BytesIO()
            Image.new("RGB", (8, 8), (1, 2, 3)).save(buf, "JPEG")
            got = pictures.openverse("k1", "Burger Chef restaurant", log=lambda m: None, search=lambda q, t, n: hits, get_bytes=lambda u: buf.getvalue())
            self.assertEqual(got["credit"], "Bo / CC BY 2.0")
            self.assertTrue(Path(got["path"]).is_file())
            paths, credits = pictures.fetch({"then": "Burger Chef restaurant"}, log=lambda m: None, commons=lambda k, q, log=print: None,
                                            fallback=lambda k, q, log=print: got)
            self.assertEqual((paths, credits), ({"then": got["path"]}, ["Bo / CC BY 2.0"]))
            self.assertIsNone(pictures.openverse("k2", "Druther's restaurant", log=lambda m: None, search=lambda q, t, n: hits[:1]))
        finally:
            flow.LIB = old


class PromptAndStyleTest(unittest.TestCase):
    def test_prompt_has_the_rules_the_host_and_the_hybrid_prompt(self):
        from hometown import rows
        from hometown.prompt import build_prompt
        text = build_prompt("My script.", host=True)
        self.assertTrue(text.startswith("HOMETOWN COUNTDOWN VERSION"))
        self.assertIn("HOST VERSION", text)
        self.assertIn('the "Hybrid Map" style', text)
        self.assertTrue(text.rstrip().endswith("My script."))
        self.assertNotIn("HOST VERSION", build_prompt("x"))
        example = [ln.strip() for ln in text.splitlines() if ",countdown," in ln]
        head = "beat,row,vo_anchor,mode,type,id,place,frame,label,sub,text,role,kind,value_from,value_to,format,anchor,until,hold,asset,dur,why"
        cd = rows.read(head + "\n" + "\n".join(example))
        self.assertEqual(cd.problems, [])
        self.assertEqual({r.kind for r in cd.rows}, {"setup", "item", "law", "thenvsnow", "timeline", "archive", "stat", "headline"})
        for ln in example:
            self.assertEqual(len(next(csv.reader([ln]))), 22, ln)

    def test_style_is_a_card_on_hybrid_map(self):
        from ui import style_registry as reg
        self.assertEqual(reg.BUILT_ON[reg.HOMETOWN], "Hybrid Map")
        maps = dict(reg.GROUPS)["Maps"]
        self.assertEqual(maps[maps.index("Hybrid Map") + 1], reg.HOMETOWN)
        self.assertIn(reg.HOMETOWN, reg.EXTRA_CARDS)
        self.assertIn(reg.HOMETOWN, reg.with_extras(("Hybrid Map",)))

    def test_picking_the_card_switches_the_look(self):
        try:
            from ui import style_pages
        except Exception as exc:   # no Tk on this machine
            self.skipTest(str(exc))
        from ui import hometown_section as ht

        class Var:
            def __init__(self, v=False):
                self.v = v

            def get(self):
                return self.v

            def set(self, v):
                self.v = v
        app = types.SimpleNamespace(_settings={}, _hybrid_explainer_var=Var(True), generation_mode="hybrid",
                                    _on_hybrid_explainer_changed=lambda: None, _persist_global_settings=lambda: None)
        self.assertEqual(style_pages.pick_variant(app, "Hometown Countdown"), ("Hometown Countdown", True))
        self.assertTrue(ht.is_active(app))
        self.assertFalse(app._hybrid_explainer_var.get())
        self.assertEqual(style_pages.active_variant(app, "hybrid"), "Hometown Countdown")
        style_pages.pick_variant(app, "Hybrid Map")
        self.assertFalse(ht.is_active(app))
        self.assertEqual(style_pages.active_variant(app, "hybrid"), "")
        style_pages.pick_variant(app, "Explainer")
        self.assertEqual(style_pages.active_variant(app, "hybrid"), "Explainer")
        app.generation_mode = "normal"
        self.assertEqual(style_pages.pick_variant(app, "Hometown Countdown"), ("Hybrid Map", False))

    def test_no_click_style(self):
        import make_video
        from autorun.job import STYLES
        self.assertEqual(STYLES["hometown-countdown"]["pick"], "Hometown Countdown")
        self.assertEqual(make_video.STYLES["hometown-countdown"][3], "Hometown Countdown")
        self.assertTrue((ROOT / make_video.STYLES["hometown-countdown"][2]).is_file())


HOST_CSV = ROOT / "hometown" / "samples" / "kentucky_3_host.csv"


def host_plan(view_3d=True):
    import hybrid_host as hh
    from hometown import rows
    from hybrid.beat_csv import plan_from_csv
    text = HOST_CSV.read_text(encoding="utf-8")
    words, dur = words_of((ROOT / "hometown" / "samples" / "kentucky_3_host.txt").read_text(encoding="utf-8"))
    plan = plan_from_csv(rows.strip_rows(hh.strip_host_rows(text)), words, dur)
    plan.settings["view_3d"] = view_3d
    return plan, rows.read(text)


class HostPictureTest(unittest.TestCase):
    """Owner, 2026-12-15: the host picture is uploaded per video and its background is never changed."""

    def test_hometown_clears_the_host_setting(self):
        import types
        import hybrid_host as host
        from ui import hometown_section as hs
        d = tempfile.mkdtemp()
        host.save_setup(d, picture=__file__, setting="standing in a newsroom")
        hidden = []
        w = types.SimpleNamespace(grid_remove=lambda: hidden.append(1), grid=lambda: None)
        app = types.SimpleNamespace(_workspace=types.SimpleNamespace(state_dir=d), _hyhost_setting_widgets=(w, w))
        hs.keep_picture_background(app, True)
        self.assertEqual(host.load_setup(d)["setting"], "")
        self.assertEqual(len(hidden), 2)

    def test_autorun_drops_a_setting_for_hometown(self):
        from autorun.job import make_job
        job = make_job("hometown-countdown", host=__file__, host_setting="in a newsroom", csv=str(HOST_CSV))
        self.assertEqual(job["host_setting"], "")


class EveryCardTest(unittest.TestCase):
    """Owner, 2026-12-15: the #1 card took all of b10, so its headline card was left out."""

    def test_every_card_row_gets_its_card(self):
        from hometown.apply import apply
        plan, cd = host_plan()
        notes = apply(plan, cd, tempfile.mkdtemp())
        self.assertFalse([n for n in notes if "left out" in n and "clip" not in n], notes)
        kinds = {b.id.split("_")[1] for b in plan.beats if b.id.endswith("_ht") and b.mode == "footage"}
        self.assertTrue({"item", "law", "stat", "thenvsnow", "headline", "timeline", "archive"} <= kinds, kinds)
        for b in plan.beats:                     # no card over a map pin
            if b.id.endswith("_ht") and b.mode == "footage":
                self.assertFalse([m for m in plan.beats if plan.is_map_mode(m) and m.start < b.end - 1e-6 and m.end > b.start + 1e-6])


class UpgradeTest(unittest.TestCase):
    """Owner, 2026-12-15: host, map 10-15 %, accurate stock, more cards, clips on their own words."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_map_is_a_small_share_and_pins_fly_into_the_town(self):
        from hometown import look as L
        from hometown.apply import apply
        plan, cd = host_plan()
        apply(plan, cd, self.tmp)
        maps = [b for b in plan.beats if plan.is_map_mode(b)]
        share = sum(b.end - b.start for b in maps) / plan.duration
        self.assertLessEqual(share, L.MAP_SHARE_MAX + 1e-6)
        self.assertTrue(all(b.cam_frame == "local" and b.cam_move == "push_in" for b in maps))
        dives = [b for b in maps if b.view3d]
        self.assertIn("b9", [b.id for b in dives])                       # #1 always dives; the others only inside the map budget
        self.assertTrue(all(b.end - b.start >= L.PIN_3D_S - 1e-6 for b in dives))

    def test_town_dive_goes_to_street_level_on_aerial_photos(self):
        from hometown.apply import apply
        from hybrid.compile import plan_tilts, spec_extra
        plan, cd = host_plan()
        apply(plan, cd, self.tmp)
        dives = [w for w in plan_tilts(plan) if w.get("buildings")]
        self.assertTrue(dives)
        self.assertEqual({w["zoom"] for w in dives}, {17.0})
        self.assertIn("usgs_imagery", spec_extra(plan)["imagery"]["providers"])
        plan.settings["street_imagery"] = False
        self.assertNotIn("imagery", spec_extra(plan))                  # other Hybrid videos: the spec as before

    def test_never_card_after_card(self):
        from hometown import look as L
        from hometown.apply import apply
        plan, cd = host_plan()
        apply(plan, cd, self.tmp)
        cards = [b for b in plan.beats if b.id.endswith("_ht")]
        self.assertEqual(len(cards), 9)
        for a, b in zip(cards, cards[1:]):
            if "_item_" not in b.id:
                self.assertGreaterEqual(b.start - a.end, L.CARD_GAP_S - 1e-6, (a.id, b.id))

    def test_clips_follow_their_own_words(self):
        from hometown.apply import apply
        from hybrid.compile import plan_to_rows
        plan, cd = host_plan()
        apply(plan, cd, self.tmp)
        b3 = next(b for b in plan.beats if b.id == "b3")
        # the #3 card covered the festival words: their clip is left out, the barrels play on "and the distilleries"
        self.assertEqual([c.asset for c in b3.clips], ["stock_video:whiskey barrels in a warehouse"])
        self.assertAlmostEqual(sum(c.dur for c in b3.clips), b3.end - b3.start, places=2)
        plan_to_rows(plan)

    def test_stat_and_headline_cards(self):
        from hometown.apply import _card
        from hometown.rows import read
        cd = read(HOST_CSV.read_text(encoding="utf-8"))
        stat = next(r for r in cd.rows if r.kind == "stat")
        card, _q = _card(stat, cd, 0)
        self.assertEqual((card["from"], card["to"], card["suffix"], card["unit"]), (0.0, 150.0, "+", "Druther's restaurants"))
        head = next(r for r in cd.rows if r.kind == "headline")
        card, _q = _card(head, cd, 0)
        self.assertEqual(card["masthead"], "THE HOMETOWN HERALD")


class Cand:
    def __init__(self, i, url, w=1920, h=1080, dur=12, provider="pexels"):
        self.asset_id, self.source_url, self.url = str(i), url, f"https://x/{i}.mp4"
        self.width, self.height, self.duration, self.provider, self.extra = w, h, dur, provider, {}


class FakeStock:
    name = "pexels"

    def __init__(self, results):
        self.results, self.asked = results, []

    def search(self, q, media, n):
        self.asked.append(q)
        return list(self.results)


class FootageTest(unittest.TestCase):
    def test_score_needs_the_subject(self):
        from hometown.footage import score, subject
        self.assertEqual(subject("whiskey barrels in a warehouse"), "barrels")
        self.assertEqual(score("whiskey barrels in a warehouse", "bokeh lights at night"), 0.0)
        self.assertEqual(score("whiskey barrels in a warehouse", "a warehouse full of people"), 0.0)   # no barrels
        self.assertGreaterEqual(score("whiskey barrels in a warehouse", "old whiskey barrel in a warehouse"), 0.99)

    def test_picker_takes_only_a_matching_result_and_remembers(self):
        from hometown.footage import Picker
        tmp = Path(tempfile.mkdtemp())
        be = FakeStock([Cand(1, "https://www.pexels.com/video/blurry-lights-at-night-123/"),
                        Cand(2, "https://www.pexels.com/video/wooden-barrels-in-a-whiskey-warehouse-456/")])
        got = []
        pk = Picker(tmp, backends=[be], download=lambda url, dst: (got.append(url), dst.write_bytes(b"x")),
                    photo=lambda d, log: None, log=lambda m: None)
        path, why = pk.find("stock_video", "whiskey barrels in a warehouse")
        self.assertEqual(got, ["https://x/2.mp4"])
        self.assertTrue(path.endswith(".mp4"), why)
        be.asked.clear()
        self.assertEqual(Picker(tmp, backends=[be], log=lambda m: None).find("stock_video", "whiskey barrels in a warehouse")[0], path)
        self.assertEqual(be.asked, [])                               # kept: nothing searched again

    def test_no_match_falls_back_to_a_real_photo_or_the_engine(self):
        from hometown.footage import Picker
        tmp = Path(tempfile.mkdtemp())
        be = FakeStock([Cand(1, "https://www.pexels.com/video/blurry-lights-at-night-123/")])
        pk = Picker(tmp, backends=[be], download=lambda u, d: None, photo=lambda d, log: str(tmp / "fest.png"), log=lambda m: None)
        self.assertEqual(pk.find("stock_image", "Kentucky Bourbon Festival Bardstown")[0], str(tmp / "fest.png"))
        path, _why = pk.find("stock_video", "wooden roller coaster ride")
        self.assertIsNone(path)                                      # no name to look up: left to the Hybrid search
        self.assertEqual(pk.memory["stock_video:wooden roller coaster ride"], "")


class MadeRowsTest(unittest.TestCase):
    """Host clips and countdown cards are rows in the Visuals tab (ready, swappable)."""

    def test_rows_and_swap(self):
        from types import SimpleNamespace
        from hybrid.plan import Beat, Clip
        from ui import hybrid_made_rows as M
        tmp = Path(tempfile.mkdtemp())
        host, card, mine = tmp / "host.mp4", tmp / "card.mp4", tmp / "mine.mp4"
        for f in (host, card, mine):
            f.write_bytes(b"x")
        plan = SimpleNamespace(beats=[Beat(id="b1_host", mode="footage", start=0, end=5, clips=[Clip(asset=str(host))]),
                                      Beat(id="b2", mode="footage", start=5, end=9, clips=[Clip(asset="stock_video:barrels")]),
                                      Beat(id="b3_law_ht", mode="footage", start=9, end=15, clips=[Clip(asset=str(card))])])
        logs = []
        app = SimpleNamespace(_workspace=SimpleNamespace(hybrid_images_dir=tmp / "img"), _hybrid_plan=plan,
                              _append_log=logs.append, _hybrid_set_plan=lambda p, r: None)
        got = M.rows(app, plan)
        self.assertEqual([(r["scene_number"], r["asset_type"], r["prompt"]) for r in got],
                         [("901", "local_video", str(host)), ("902", "local_video", str(card))])
        man = M._manifest(app)
        self.assertEqual(man.get("901")["status"], "complete")
        man.set("902", {"source": "manual", "local_path": str(mine), "status": "complete"})   # the user's "Use local clip"
        M.rows(app, plan)                                                                         # never undone by a refresh
        self.assertEqual(man.get("902")["local_path"], str(mine))
        self.assertEqual(M.apply_swaps(app), 1)
        self.assertEqual(plan.beats[2].clips[0].asset, str(mine))


class ZeroToleranceTest(unittest.TestCase):
    """Owner, 2026-12-15: zero tolerance for an irrelevant clip; Flow pictures allowed."""

    def test_foreign_and_half_matches_are_refused(self):
        from hometown.footage import score
        self.assertEqual(score("burger restaurant neon sign at night", "neon signs at night in dotonbori osaka"), 0.0)
        self.assertEqual(score("ferris wheel at a county fair", "kaze amusement ride fair"), 0.0)
        self.assertGreaterEqual(score("burger restaurant neon sign at night", "retro burger restaurant with a neon sign at night"), 0.99)

    def test_a_still_before_a_loose_video_then_flow(self):
        from hometown.footage import Picker, to_flow
        from hometown.apply import apply
        tmp = Path(tempfile.mkdtemp())

        class Both(FakeStock):
            def search(self, q, media, n):
                self.asked.append((q, media))
                if media == "image":
                    return [Cand(9, "https://www.pexels.com/photo/whiskey-barrels-in-a-warehouse-9/")]
                return [Cand(1, "https://www.pexels.com/video/warehouse-workers-1/")]

        pk = Picker(tmp, backends=[Both([])], download=lambda u, d: d.write_bytes(b"x"), photo=lambda d, log: None, log=lambda m: None)
        path, _why = pk.find("stock_video", "whiskey barrels in a warehouse")
        self.assertTrue(path.endswith(".jpg"))                      # the matching photo, not the loose video
        self.assertIsNone(pk.find("stock_video", "wooden roller coaster ride")[0])
        plan, cd = host_plan()
        apply(plan, cd, tmp / "cards")
        notes = to_flow(plan, pk, "Kentucky")
        b10 = next(b for b in plan.beats if b.id == "b10")
        self.assertTrue(b10.clips[0].asset.startswith("flow_image:wooden roller coaster ride in Kentucky, USA."), notes)


if __name__ == "__main__":
    unittest.main()
