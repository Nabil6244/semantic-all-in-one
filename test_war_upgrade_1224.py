"""War upgrade 2026-12-24: terrain maps, the tilted map camera, cards drawn at the film's own size, the setup check, moved projects."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from cinematic_explainer import look as L
from cinematic_explainer.war import cards_hd as HD, headless as H, integration, library, maps_tactical as TM, relief as RL, segments as SG
from cinematic_explainer.war import registry, sheet


def _view():
    return TM.MP.View(0.6, 0.95, 0.05, 320, 180)


class Relief(unittest.TestCase):
    def test_nothing_is_fetched_during_tests(self):
        with mock.patch.object(RL.urllib.request, "urlopen", side_effect=AssertionError("network")), tempfile.TemporaryDirectory() as d, \
                mock.patch.object(RL, "TILE_CACHE", Path(d)):
            self.assertIsNone(RL.heights(_view()))

    def test_without_heights_the_map_is_unchanged(self):
        img = Image.new("RGB", (320, 180), (62, 70, 78))
        with mock.patch.object(RL, "heights", return_value=None):
            out, drawn = RL.shade(img, _view(), np.ones((180, 320), bool))
        self.assertFalse(drawn)
        self.assertEqual(out.tobytes(), img.tobytes())

    def test_sea_keeps_its_exact_colour_and_land_is_lit(self):
        img = Image.new("RGB", (320, 180), (62, 70, 78))
        land = np.zeros((180, 320), bool)
        land[:, 160:] = True
        ele = np.tile(600 + 300 * np.sin(np.arange(320) / 9.0), (180, 1)).astype(np.float32)
        with mock.patch.object(RL, "heights", return_value=ele):
            out, drawn = RL.shade(img, _view(), land)
        a = np.asarray(out)
        self.assertTrue(drawn)
        self.assertTrue((a[:, :160] == (62, 70, 78)).all())
        self.assertGreater(a[:, 160:].std(), 3)

    def test_flat_ground_is_not_divided_by_zero(self):
        self.assertTrue(np.allclose(RL.light(np.zeros((40, 60), np.float32)), 0, atol=1e-5))


class Tilt(unittest.TestCase):
    def test_no_tilt_is_the_flat_view(self):
        v = _view()
        t = TM.TiltView(v, 0.0)
        for lon, lat in ((34, 48), (30, 50), (37.5, 47)):
            np.testing.assert_allclose(t.pt(lat, lon), v.pt(lat, lon), atol=1e-6)

    def test_the_flat_frame_stays_inside_the_tilted_one(self):
        v = _view()
        t = TM.TiltView(v, 1.0)
        l0, b0, l1, b1 = v.bounds()
        for lon in (l0, (l0 + l1) / 2, l1):
            for lat in (b0 + 0.02 * (b1 - b0), (b0 + b1) / 2, b1):
                x, y = t.pt(lat, lon)
                self.assertGreater(x, -0.1 * v.w)
                self.assertLess(x, 1.1 * v.w)
                self.assertGreater(y, -0.1 * v.h)
                self.assertLess(y, 1.1 * v.h)

    def test_ground_and_overlays_agree(self):
        """A dot painted into the base map lands where the view says that place is."""
        v = TM.MP.View(0.6, 0.95, 0.05, TM.W, TM.H)
        mv = TM.MP.View(0.6, 0.95, 0.10, TM.W * 2, TM.H * 2)
        t = TM.TiltView(v, 1.0)
        lon, lat = np.degrees(0.6 + 0.02), TM.G.unmerc(0.95 + 0.012)
        base = Image.new("RGB", (mv.w, mv.h), (0, 0, 0))
        mx, my = (float(q) for q in mv.pt(lat, lon))
        base.paste((255, 255, 255), (int(mx) - 5, int(my) - 5, int(mx) + 6, int(my) + 6))
        a = np.asarray(TM._crop(base, mv, t).convert("L")).astype(float)
        a[a < 130] = 0                                     # the haze over the far edge is not the dot
        ys, xs = np.nonzero(a)
        x, y = t.pt(lat, lon)
        self.assertLess(abs(xs.mean() - x), 2.5)
        self.assertLess(abs(ys.mean() - y), 2.5)

    def test_a_card_can_turn_it_off(self):
        v = _view()
        self.assertIs(TM._tilted(v, {"tilt": False}, 5.0, False), v)


class FullSizeCards(unittest.TestCase):
    def test_every_sample_draws_at_both_sizes(self):
        plain = {}
        cards = HD.wrap(plain)
        seen = set()
        for kind, p in sheet.samples():
            if kind not in cards:
                continue
            seen.add(kind)
            for t in (0.0, 0.7, 3.0, 5.98):
                big = cards[kind].native(t, 6.0, p)        # no plain card behind it: a failure is raised, not hidden
                self.assertEqual((big.mode, big.size), ("RGBA", (SG.OW, SG.OH)), kind)
            self.assertEqual(cards[kind](3.0, 6.0, p).size, (L.W, L.H), kind)
            self.assertEqual(big.tobytes(), cards[kind].native(5.98, 6.0, p).tobytes(), f"{kind} is not the same twice")
        self.assertEqual(seen, set(HD.HD_CARDS) - {"kit_bignum", "kit_field"})

    def test_bignum(self):
        self.assertEqual(HD.wrap({})["kit_bignum"].native(2.0, 5.0, {"value": 51, "suffix": "%", "label": "capacity"}).size, (SG.OW, SG.OH))

    def test_a_failure_shows_the_old_card(self):
        old = Image.new("RGBA", (L.W, L.H), (9, 9, 9, 255))

        def bad(t, dur, p):
            raise ValueError("x")

        c = HD.Card("k", bad, lambda t, dur, p: old)
        self.assertEqual(c.native(1, 5, {}).size, (SG.OW, SG.OH))
        with self.assertRaises(ValueError):
            HD.Card("k", bad, None).native(1, 5, {})

    def test_registry_uses_them_and_can_turn_them_off(self):
        self.assertTrue(hasattr(registry.all_cards()["kit_chart"], "native"))
        with mock.patch.dict("os.environ", {"VIDEOGEN_WAR_HD_CARDS": "0"}):
            self.assertFalse(hasattr(registry.all_cards()["kit_chart"], "native"))

    def test_mixed_layers_share_one_full_size_canvas(self):
        small = Image.new("RGBA", (L.W, L.H), (0, 0, 0, 0))
        small.paste((255, 0, 0, 255), (0, 0, 100, 100))
        cards = {"old": lambda t, d, p: small, "new": HD.Card("new", lambda t, d, p: Image.new("RGBA", (SG.OW, SG.OH), (0, 0, 0, 0)), None)}
        ls = [SG.Layer("new", 0, 5, {}), SG.Layer("old", 0, 5, {})]
        self.assertTrue(SG._is_hd(ls, cards))
        self.assertFalse(SG._is_hd(ls[1:], cards))
        out = SG._compose(1.0, ls, cards, lambda ly, e: self.fail(str(e)), True)
        self.assertEqual(out.size, (SG.OW, SG.OH))
        self.assertEqual(out.getpixel((140, 140))[3], 255)
        self.assertEqual(out.getpixel((160, 160))[3], 0)


class PlannerFaults(unittest.TestCase):
    """What the 24 December sample film showed: 104.5 as 104, 'First figure / Second figure', a chip '5 Russian forces' from a date, half a question."""

    def _plan(self, text):
        from cinematic_explainer.war import direction as D, planner

        with mock.patch.object(D, "_library_pool", lambda: None):
            return planner.plan([{"scene_no": 1, "text": text, "start": 0.0, "end": 10.0, "footage": None}], config={})

    def test_decimals_are_kept(self):
        plan = self._plan("ISW says Russian forces seized 104.5 square kilometers in Zaporizhia Oblast between September 1 and mid-October.")
        vals = [ly.params.get("value") for ly in plan.layers if isinstance(ly.params, dict) and "value" in ly.params]
        self.assertNotIn(104, vals)
        self.assertNotIn(105, vals)

    def test_two_sources_label_their_own_figures(self):
        from cinematic_explainer.war import catalog, planner, semantics as SM

        A = SM.analyze_scene("Putin also claimed that Ukraine holds just over 10 percent of Donetsk Oblast, but ISW assessed it holds 20.4 percent.",
                             planner._default_catalog(), None, 0.0, 9.0)
        s = A.sentences[0]
        self.assertIsNotNone(s.comparison)
        a, b = s.comparison.a, s.comparison.b
        self.assertEqual((planner._who_said(s, a), planner._who_said(s, b)), ("Putin", "ISW"))
        self.assertEqual(planner._compare_title(s, a, b, "%"), "Share of Donetsk Oblast")

    def test_a_day_of_the_month_is_not_a_count(self):
        from cinematic_explainer.war import direction as D, planner, semantics as SM

        t = "Second, ISW reported that on November 4 and 5, Russian forces kept attacking near Lyman, Borova, Hulyaipole and Dobropillya."
        s = SM.analyze_scene(t, planner._default_catalog(), None, 0.0, 9.0).sentences[0]
        places = [e for e in s.entities if e.kind == "place"]
        self.assertEqual({e.name for e in places}, {"Lyman", "Borova", "Huliaipole", "Dobropillia"})
        self.assertEqual(D._tac_params(s, places, [], False)["chips"], [])
        self.assertFalse(D._day_number("they lost 5 tanks", mock.Mock(raw="5", span=(10, 11))))

    def test_the_same_words_are_one_card(self):
        from types import SimpleNamespace as NS
        from cinematic_explainer.war import direction as D

        a, b, c = SG.Layer("kit_kinetic", 47.1, 51.5, {"text": "One line"}), SG.Layer("kit_kinetic", 50.9, 52.08, {"text": "One line"}), \
            SG.Layer("kit_kinetic", 90.0, 93.0, {"text": "One line"})
        plan, counts = NS(layers=[b, c, a]), {}
        D._join_repeats(plan, counts)
        self.assertEqual([(x.start, x.end) for x in plan.layers], [(90.0, 93.0), (47.1, 52.08)])

    def test_a_listed_group_of_towns_is_one_view(self):
        from cinematic_explainer.war import direction as D, planner, semantics as SM

        t = "Russian forces kept attacking near Lyman, Borova, Hulyaipole and Dobropillya."
        A = SM.analyze_scene(t, planner._default_catalog(), None, 0.0, 6.0)
        p = D._narrate_map({"theme": "tactical", "places": ["Lyman", "Borova", "Huliaipole", "Dobropillia"]}, t, A, 0.0)
        self.assertEqual([set(x) for x in p["focus"]], [{"Lyman", "Borova", "Huliaipole", "Dobropillia"}])
        self.assertTrue(all("start" in x for x in p["places"]))
        info = TM.render_info(p, 5.5, 6.0)
        x0, x1 = 0, TM.W
        for name, rect in info["labels"]:
            self.assertIsNotNone(rect, name)
            self.assertTrue(x0 <= rect[0] and rect[2] <= x1 and 0 <= rect[1] and rect[3] <= TM.H, name)
        self.assertEqual(len(info["labels"]), 4)

    def test_no_word_is_cut_from_a_long_line(self):
        line = "That is Kyiv's claim, and DeepState's independent maps show a more complicated picture."
        put = []
        with mock.patch.object(HD, "_put", lambda d, x, y, text, *a, **k: put.append(text)):
            HD.kit_kinetic(4.0, 5.0, {"text": line})
        self.assertIn("PICTURE.", " ".join(put))

    def test_a_question_is_whole_or_absent(self):
        from cinematic_explainer.war import direction as D

        q = "Do you think Russia can restart its offensive before winter?"
        self.assertEqual(D._phrase_or_lead(q), q)
        self.assertEqual(D._phrase_or_lead("Do you think the Russian army in Ukraine can restart its whole offensive again before this coming winter?"), "")


class Setup(unittest.TestCase):
    def test_check_reads_only_and_never_shows_a_key(self):
        rows = H.check({"dvids_api_key": "SECRET-1"})
        self.assertTrue(all(s in ("ok", "weak", "missing") for s, _n, _t in rows))
        self.assertNotIn("SECRET-1", repr(rows))
        self.assertFalse(H.print_check([("missing", "ffmpeg", "")], lambda m: None))
        self.assertTrue(H.print_check([("weak", "x", "")], lambda m: None))

    def test_moved_project_still_finds_its_clips(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d, "001.mp4")
            f.write_bytes(b"0" * 200000)
            for lp in ("/another/mac/assets/001.mp4", "out/x/assets/001.mp4"):
                with mock.patch.object(SG, "is_empty_container", return_value=False):
                    got, why = integration.footage_from_record({"status": "complete", "local_path": lp}, Path(d))
                self.assertNotEqual(why, "file is missing")

    def test_a_clip_is_measured_once(self):
        import subprocess
        from cinematic_explainer.war import direction as D

        with tempfile.TemporaryDirectory() as d:
            f = Path(d, "a.mp4")
            f.write_bytes(b"1")
            with mock.patch.object(D, "_cuts_disk", lambda k: Path(d, "k.json")), mock.patch.object(D, "_LENGTHS", {}), \
                    mock.patch.object(subprocess, "run", return_value=mock.Mock(stdout="7.5\n")) as run:
                self.assertEqual(D._clip_seconds(str(f)), 7.5)
                D._LENGTHS.clear()                              # another film, another process
                self.assertEqual(D._clip_seconds(str(f)), 7.5)
                self.assertEqual(run.call_count, 1)
            f.write_bytes(b"22")                                # a replaced clip is measured again
            with mock.patch.object(D, "_cuts_disk", lambda k: None), mock.patch.object(D, "_LENGTHS", {}), \
                    mock.patch.object(subprocess, "run", return_value=mock.Mock(stdout="")) as run:
                self.assertIsNone(D._clip_seconds(str(f)))
                self.assertEqual(run.call_count, 1)

    def test_forces_row_finds_soldier_clips(self):
        self.assertEqual(library._tokens("russian forces"), library._tokens("russian soldiers"))


if __name__ == "__main__":
    unittest.main()
