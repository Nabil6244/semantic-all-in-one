"""Hybrid Map place check (place_check.py + the hook in providers/stock/base.py): viewer comments on the Reno video
showed Las Vegas, Chicago and Gettysburg where the narration named Reno or South Mountain."""

import tempfile
import unittest
from pathlib import Path

import place_check as pc
from providers.base import SceneRow, MediaType
from providers.stock.base import Candidate, StockProvider
from providers.stock.cache import StockCache


def cand(aid, alt="", url="", kind=MediaType.IMAGE):
    return Candidate(provider="pexels", asset_id=aid, media_type=kind, url=f"https://images.pexels.com/{aid}.jpg", width=1920, height=1080,
                     duration=10.0 if kind == MediaType.VIDEO else None, source_url=url, extra={"alt": alt})


class Backend:
    name = "fake"
    uhd = False

    def __init__(self, results):
        self.results = results

    def search(self, query, media_type="all", per_page=15):
        return list(self.results)


class PlaceWords(unittest.TestCase):
    def test_places_from_requests(self):
        self.assertEqual(pc.place_keys("aerial of downtown Reno Nevada casinos at night"), ["reno"])
        self.assertEqual(pc.place_keys("Truckee River flowing through Reno"), ["truckee", "reno"])
        self.assertEqual(pc.place_keys("Union soldiers at South Mountain Maryland"), ["south mountain"])
        self.assertEqual(pc.place_keys("Virginia City Nevada main street"), ["virginia city"])
        self.assertEqual(pc.place_keys("rusty mining equipment in the desert"), [])

    def test_other_city_is_refused(self):
        r = "aerial of downtown Reno Nevada casinos at night"
        self.assertEqual(pc.names_other_place(cand("1", "Las Vegas strip neon casinos, Nevada"), r), "las vegas")
        self.assertEqual(pc.names_other_place(cand("2", "Chicago skyline"), r), "chicago")
        self.assertIsNone(pc.names_other_place(cand("3", "Reno arch at night, Nevada"), r))
        self.assertIsNone(pc.names_other_place(cand("4", "casino lights at night"), r))
        strict, loose = pc.split([cand("1", "Las Vegas casino"), cand("3", "Reno arch"), cand("4", "casino lights")], r)
        self.assertEqual([c.asset_id for c in strict], ["3"])
        self.assertEqual([c.asset_id for c in loose], ["4"])

    def test_page_link_counts(self):
        self.assertTrue(pc.names_place(cand("5", url="https://www.pexels.com/video/aerial-view-of-reno-nevada-123/"), ["reno"]))


class PickerHook(unittest.TestCase):
    def provider(self, results, hybrid=True):
        d = Path(tempfile.mkdtemp())
        if hybrid:
            pc.enable(d)
        return StockProvider(backends=[Backend(results)], cache=StockCache(used_ids_file=d / ".stock_used_assets.json"))

    def scene(self, text="downtown Reno Nevada casinos at night"):
        return SceneRow.from_csv_row({"scene_number": "1", "asset_type": "stock_image", "prompt": text})

    def test_hybrid_takes_the_named_place_over_a_better_ranked_other_city(self):
        p = self.provider([cand("vegas", "Las Vegas casinos at night"), cand("reno", "Reno casinos at night Nevada")])
        self.assertEqual(p._pick(self.scene(), log=lambda m: None).asset_id, "reno")

    def test_commons_when_stock_has_no_picture_of_the_place(self):
        p = self.provider([cand("vegas", "Las Vegas casinos at night"), cand("plain", "casino lights at night")])
        asked = []
        p._commons_search = lambda q, log: asked.append(q) or [cand("commons", "Downtown Reno at night, Nevada")]
        self.assertEqual(p._pick(self.scene(), log=lambda m: None).asset_id, "commons")
        self.assertTrue(asked)

    def test_never_another_city_even_when_nothing_else_is_found(self):
        p = self.provider([cand("vegas", "Las Vegas casinos at night"), cand("plain", "casino lights at night")])
        p._commons_search = lambda q, log: []
        self.assertEqual(p._pick(self.scene(), log=lambda m: None).asset_id, "plain")
        p = self.provider([cand("vegas", "Las Vegas casinos at night")])
        p._commons_search = lambda q, log: []
        self.assertIsNone(p._pick(self.scene(), log=lambda m: None))

    def test_other_styles_unchanged(self):
        p = self.provider([cand("vegas", "Las Vegas casinos at night"), cand("reno", "Reno casinos at night Nevada")], hybrid=False)
        p._commons_search = lambda q, log: self.fail("no Commons search outside Hybrid")
        self.assertIsNotNone(p._pick(self.scene(), log=lambda m: None))

    def test_request_without_a_place_is_unchanged(self):
        p = self.provider([cand("a", "rusty mining equipment")])
        p._commons_search = lambda q, log: self.fail("no Commons search without a place")
        self.assertEqual(p._pick(self.scene("rusty mining equipment in the desert"), log=lambda m: None).asset_id, "a")


class Switch(unittest.TestCase):
    def test_fetch_scenes_place_check_option_marks_the_folder(self):
        from pakmap import sourcing as sc

        d = Path(tempfile.mkdtemp())
        seen = {}
        sc.fetch_scenes([SceneRow.from_csv_row({"scene_number": "1", "asset_type": "stock_image", "prompt": "Reno Arch"})], d,
                        resolver=lambda rows, dd, **k: seen.update(k), find_file=lambda dd, n: None,
                        manifest_cls=type("M", (), {"__init__": lambda s, d: None, "get": lambda s, n: {}}), log=lambda m: None, place_check=True)
        self.assertTrue(pc.is_on(d))
        self.assertNotIn("place_check", seen)

    def test_hybrid_asks_for_it(self):
        src = Path("hybrid/generate.py").read_text(encoding="utf-8")
        self.assertIn('"place_check": True', src)


if __name__ == "__main__":
    unittest.main()
