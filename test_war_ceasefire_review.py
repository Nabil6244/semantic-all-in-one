"""Ceasefire render review (2026-11-30): a couple playing chess on a bed, a doctor taking blood pressure and a hazmat suit came in through the
CSV's stock searches; 'WASHINGTON' was labelled over footage of Kyiv's Maidan."""
import unittest
from unittest import mock

from cinematic_explainer.war import footage_match as FM
from cinematic_explainer.war import broadcast as B
from cinematic_explainer.war import semantics as S
from cinematic_explainer.war import catalog as C
from cinematic_explainer.war.planner import _unrelated


class OffWorldStock(unittest.TestCase):
    def _meta(self, text, url):
        narr = FM.narration_profile(text)
        meta = {"provider": "pexels", "csv_pick": True, "stock_query": "chess stalemate", "source_url": url}
        sc = FM.score_clip(narr, meta, "/x/scene_012.mp4")
        meta["relevance_contradictions"] = sc["contradictions"]
        meta["relevance"] = sc["score"]
        return meta

    def test_everyday_scenes_are_dropped(self):
        for url in ("https://www.pexels.com/video/a-couple-playing-chess-on-a-bed-8721923/",
                    "https://pixabay.com/videos/doctor-patient-blood-pressure-12345/",
                    "https://www.pexels.com/video/man-in-hazmat-suit-4114797/"):
            self.assertTrue(_unrelated(self._meta("The talks are deadlocked over who moves first.", url)), url)

    def test_same_scene_kept_when_the_sentence_is_about_it(self):
        m = self._meta("Doctors at the hospital in Kharkiv treated the wounded all night.",
                       "https://pixabay.com/videos/doctor-patient-blood-pressure-12345/")
        self.assertFalse(m["relevance_contradictions"])
        m = self._meta("Inspectors in protective suits checked the Zaporizhzhia nuclear plant.",
                       "https://www.pexels.com/video/man-in-hazmat-suit-4114797/")
        self.assertFalse(m["relevance_contradictions"])

    def test_query_words_are_not_the_clip(self):
        self.assertNotIn("stalemate", FM.content_text({"stock_query": "chess stalemate", "source_url": "https://www.pexels.com/video/1234/"}))


class PlaceLabel(unittest.TestCase):
    def test_place_label_needs_the_clip_to_show_that_place(self):
        t = "In Washington, the White House said talks would continue."
        sent = S.analyze_scene(t, C, None, 0, 5).sentences[0]
        lab = B._label_of(sent, t)
        self.assertIsNotNone(lab)
        maidan = {"provider": "pexels", "source_url": "https://www.pexels.com/video/independence-square-in-kyiv-555/"}
        dc = {"provider": "pexels", "source_url": "https://www.pexels.com/video/the-white-house-in-washington-dc-777/"}
        self.assertFalse(B.place_label_fits(sent, t, lab[0], maidan, "/x/scene_003.mp4"))
        self.assertTrue(B.place_label_fits(sent, t, lab[0], dc, "/x/scene_003.mp4"))

    def test_other_labels_untouched(self):
        t = "Russia launched 44 missiles overnight."
        sent = S.analyze_scene(t, C, None, 0, 5).sentences[0]
        lab = B._label_of(sent, t)
        self.assertTrue(B.place_label_fits(sent, t, lab[0], {}, ""))


class KharkivOpening(unittest.TestCase):
    """Kharkiv render (2026-11-30): grey silhouette panel over the scene's own clip, UNVERIFIED chip inside the caption box, a 33 s
    all-blue close-up map in the opening, and no line saying what each clip shows."""

    def test_no_silhouette_type_card_over_the_scenes_own_clip(self):
        from cinematic_explainer.war import planner
        meta = {"provider": "pexels", "csv_pick": True, "relevance": 0.4, "relevance_contradictions": []}
        rows = [{"text": "Russian tanks were left behind in the fields.", "start": 0.0, "end": 7.0, "scene_no": 1, "footage": "/x/a.mp4", "footage_meta": meta}]
        p = planner.plan(rows, config={"map_build": False})
        self.assertFalse([ly for ly in p.layers if ly.kind == "lay_equipment_hero" and not (ly.params or {}).get("image")])

    def test_chip_lifted_above_the_caption_box(self):
        from cinematic_explainer.render import Layer
        from cinematic_explainer.war import cards as Cd, layouts as Ly
        from cinematic_explainer.war.direction import _chips_clear
        cap = {"caption": "Railway hubs, river crossings, whole districts"}

        class P:
            layers = [Layer("lay_inset", 0, 5, cap), Layer("status_chip", 1, 4, {"status": "unverified"})]
        _chips_clear(P, {})
        box = Cd.status_chip(2, 5, P.layers[1].params).getbbox()
        self.assertLess(box[3], Ly.inset_caption_top(cap) + 18)

    def test_opening_map_ends_at_12_s_when_footage_lies_under_it(self):
        from cinematic_explainer.render import Layer, Shot
        from cinematic_explainer.war import direction as D

        class P:
            layers = [Layer("tac_map", 20.0, 53.0, {})]
            shots = [Shot("/x/clip.mp4", 0.0, 60.0)]
        D._opening_map_cap(P, {})
        self.assertAlmostEqual(P.layers[0].end, 32.0, places=2)

        class Q:
            layers = [Layer("tac_map", 20.0, 53.0, {})]
            shots = [Shot("/x/black_plate.mp4", 0.0, 60.0)]
        D._opening_map_cap(Q, {})
        self.assertEqual(Q.layers[0].end, 53.0)                              # nothing to show instead: the map stays

    def test_close_up_shows_neighbouring_cities(self):
        from cinematic_explainer.war import maps_tactical as MT
        self.assertGreaterEqual(MT.CLOSE_SPAN_DEG, 5.0)

    def test_credit_line_says_what_the_clip_shows(self):
        self.assertEqual(B.credit_text({"provider": "pexels", "source_url": "https://www.pexels.com/video/soldiers-walking-in-the-snow-8721923/"}),
                         "soldiers walking in the snow · PEXELS")
        self.assertEqual(B.credit_text({"provider": "pixabay", "source_url": "https://pixabay.com/videos/id-12345/"}), "FOOTAGE: PIXABAY")
        self.assertEqual(B.credit_text({"provider": "youtube", "kind": "youtube", "channel": "DW News"}), "")    # its SOURCE tag says it
        self.assertEqual(B.credit_text({"provider": "flow", "ai_generated": True}), "")


class RichGraphicsReach(unittest.TestCase):
    """2026-11-30: 'rich graphics I added a thousand times, you never used them'. The Kharkiv script reached none of the quote or timeline cards."""

    def test_reported_speech_after_a_date_and_an_institution_naming_it(self):
        from cinematic_explainer.war import graphics_ref as GR
        r = GR.reported_of("On the twelfth of September, President Zelensky said that Ukrainian forces had liberated about six thousand square kilometres.")
        self.assertEqual(r["speaker"], "President Zelensky")
        r = GR.reported_of("Russia's own defence ministry went on television and called it a regrouping.")
        self.assertEqual(r["quote"], "It was a regrouping")
        self.assertIsNone(GR.reported_of("Some residents said they had not been able to call their families."))

    def test_dated_events_build_a_story_timeline(self):
        from cinematic_explainer.war.direction import lead_date
        self.assertEqual(lead_date("On the sixth of September 2022, they attacked."), {"date": "6 SEP 2022", "text": "They attacked"})
        self.assertEqual(lead_date("On the twenty first of September, Putin announced a mobilisation.")["date"], "21 SEP")
        self.assertIsNone(lead_date("In the whole of September, nothing much happened."))
        from cinematic_explainer.war import planner
        texts = ["In February 2022, Russia invaded Ukraine from three directions.", "Nobody expected the war to last.",
                 "On the sixth of September 2022, they attacked.", "On the first of October 2022, Russia announced that it had withdrawn from Lyman.",
                 "In November 2022, Russia withdrew from the city of Kherson."]
        p = planner.plan([{"scene_no": i + 1, "text": t, "start": i * 6.0, "end": i * 6.0 + 6.0} for i, t in enumerate(texts)], config={"map_build": False})
        tl = [ly for ly in p.layers if ly.kind == "lay_timeline"]
        self.assertTrue(tl and len(tl[0].params["items"]) >= 3)


if __name__ == "__main__":
    unittest.main()


class FillerRepeats(unittest.TestCase):
    """Test 7 (2026-11-30): a plain text card was swapped for a copy of the last map, so the same Kharkiv map ran three times in a minute."""

    def _plan(self):
        from types import SimpleNamespace
        from cinematic_explainer.render import Layer
        m = Layer("tac_map", 0.0, 6.0, {"place": "Kharkiv"})
        card = Layer("kit_kinetic", 20.0, 26.0, {"text": "IN JUST A FEW DAYS"})
        return SimpleNamespace(layers=[m, card], shots=[]), m, card

    def test_no_map_copy_within_a_minute(self):
        from cinematic_explainer.war import direction as D
        plan, _m, card = self._plan()
        rows = [{"_start": 0.0, "_end": 30.0, "text": "In just a few days the line moved."}]
        with mock.patch.object(D, "_library_pool", lambda: None), mock.patch.object(D, "_rich_for", lambda r, c: None):
            first = D.Layer("kit_kinetic", 1.0, 2.0, {"text": "x"})     # the one plain card the budget allows comes earlier
            plan.layers.insert(0, first)
            D._limit_fillers(plan, rows, None, {})
        self.assertEqual([x.kind for x in plan.layers].count("tac_map"), 1)

    def test_the_card_becomes_library_clips_of_the_chapter(self):
        from cinematic_explainer.war import direction as D
        plan, _m, card = self._plan()
        pool = [("/lib/a.mp4", "kharkiv_city", 4.0), ("/lib/b.mp4", "ukrainian_soldiers", 5.0)]
        rows = [{"_start": 0.0, "_end": 19.0, "text": "Ukrainian soldiers pushed east."},
                {"_start": 19.0, "_end": 30.0, "text": "In just a few days the line moved."}]
        with mock.patch.object(D, "_library_pool", lambda: pool), mock.patch.object(D, "_rich_for", lambda r, c: None), \
                mock.patch("cinematic_explainer.war.library.fallback_subjects",
                           lambda t: ["ukrainian_soldiers"] if "soldiers" in (t or "") else []):
            plan.layers.insert(0, D.Layer("kit_kinetic", 1.0, 2.0, {"text": "x"}))
            D._limit_fillers(plan, rows, None, {})
        self.assertTrue(any(s.path == "/lib/b.mp4" and s.start == 20.0 for s in plan.shots))
        self.assertLess(card.end - card.start, 1.5)        # at most the short tail a 5 s clip cannot reach
