#!/usr/bin/env python3
"""Home Countdown: listings parsing, topic filters, countdown order, script facts, countdown shots, one frame per template.
No network, no Flow, no voice.  Run: python -m pytest test_home_countdown.py -q"""
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from home_countdown import listings, render as hr, runner, script


def _house(i, price, city, state, lat, lon, folder):
    d = Path(folder) / f"h{i}"
    d.mkdir(parents=True, exist_ok=True)
    for j in range(4):
        Image.new("RGB", (640, 400), (40 * j, 90, 140)).save(d / f"photo_{j + 1:02d}.jpg")
    (d / "facts.json").write_text(json.dumps({"id": f"h{i}", "price": price, "city": city, "state": state, "lat": lat, "lon": lon,
                                              "beds": 3, "baths": 2, "sqft": 1500 + 100 * i, "year": 1960 + i, "lot_sqft": 21780,
                                              "address": f"{i} Oak St", "description": "Pool, fireplace and a fenced yard."}))
    return d


def _fake_extras(h, folder):
    """What gather_extras() would add, made up and offline: listing extras, a satellite mosaic, town, weather."""
    sat = Path(folder) / f"sat_{h['id']}.jpg"
    Image.new("RGB", (1536, 1024), (60, 90, 60)).save(sat)
    h["extra"] = {"rent": 1200, "zestimate": None, "tax": 800, "tax_value": 90000,
                  "history": [{"date": "2026-11-01", "price": h["price"], "event": "Price change", "rate": -0.12},
                              {"date": "2026-06-01", "price": h["price"] * 1.14, "event": "Listed for sale", "rate": None}],
                  "text": "Charming updated cottage with a big fenced yard and a quiet porch under the trees. Sold as-is.",
                  "schools": [{"name": "Oak Elementary", "distance": 0.4, "level": "Primary"}]}
    h["sat"] = [{"zoom": z, "path": str(sat), "cx": 800.0, "cy": 520.0} for z in (16, 17, 18)]
    h["near"] = ("Dallas", 64.0)
    h["town"] = {"name": h["city"], "state": h["state"], "population": 12345, "county": "Taylor County", "image": None}
    h["climate"] = {"rain_in": 31.0, "rainy_days": 70, "hot_month": "July", "hot_high": 96, "cold_month": "January", "cold_low": 33,
                    "year": 2025}
    h["plans"], h["town_clip"], h["climate_clip"] = [h["photo_keys"][1]], None, None
    h["asides"] = runner._asides(h)
    return h


class Listings(unittest.TestCase):
    def test_parse_topic(self):
        q = listings.parse_topic("12 cheapest homes in Texas under $150k")
        self.assertEqual((q["count"], q["sort"], q["location"], q["max_price"]), (12, "Price_Low_to_High", "Texas", 150000))
        q = listings.parse_topic("mansions in Miami, FL over $5M")
        self.assertEqual((q["sort"], q["location"], q["min_price"]), ("Price_High_to_Low", "Miami, FL", 5000000))

    def test_normalise_any_shape(self):
        raw = {"data": {"property": {"zpid": 123, "price": {"value": 249000}, "bedrooms": 3, "bathrooms": 2.5, "livingArea": 1800,
                                     "address": {"streetAddress": "1 Elm St", "city": "Austin", "state": "TX", "zipcode": "78701"},
                                     "latitude": 30.27, "longitude": -97.74, "yearBuilt": 1999, "homeType": "SINGLE_FAMILY",
                                     "lotAreaValue": 0.5, "lotAreaUnits": "Acres", "description": "Has a pool and a barn."}}}
        f = listings.normalise(raw)
        self.assertEqual((f["id"], f["price"], f["city"], f["state"], f["baths"]), ("123", 249000, "Austin", "TX", 2.5))
        self.assertAlmostEqual(f["lot_sqft"], 21780)
        self.assertIn("a pool", f["features"])

    def test_search_results_and_photos(self):
        raw = {"searchResults": [{"property": {"zpid": 1, "price": {"value": 1}, "bedrooms": 2}},
                                 {"property": {"zpid": 2, "price": {"value": 2}, "bedrooms": 3}}]}
        self.assertEqual([h["zpid"] for h in listings._results(raw)], [1, 2])
        bad = {"searchResults": [{"property": {"zpid": 3, "price": {"value": 0}, "bedrooms": 2}},
                                 {"property": {"zpid": 4, "price": {"value": 5}, "bedrooms": 2, "listing": {"marketingStatus": "offMarket"}}},
                                 {"property": {"zpid": 5, "price": {"value": 9}, "bedrooms": 2,
                                               "media": {"propertyPhotoLinks": {"highResolutionLink": "x/nophoto_p_f.png"}}}}]}
        self.assertEqual(listings._results(bad), [])
        self.assertEqual(listings.parse_topic("5 cheapest condos in Miami")["home_type"], "Condos/Co-ops")
        ph = {"originalPhotos": [{"mixedSources": {"jpeg": [{"url": "a_384.jpg", "width": 384}, {"url": "a_1536.jpg", "width": 1536}]}}]}
        self.assertEqual(listings._photo_urls(ph), ["a_1536.jpg"])

    def test_folder(self):
        with tempfile.TemporaryDirectory() as td:
            _house(1, 100000, "Dayton", "OH", 39.75, -84.19, td)
            hs = listings.from_folder(td)
            self.assertEqual(len(hs), 1)
            self.assertEqual(len(hs[0]["photo_paths"]), 4)


class Countdown(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.td = tempfile.TemporaryDirectory()
        places = [(90000, "Abilene", "TX", 32.45, -99.73), (60000, "Flint", "MI", 43.01, -83.69), (120000, "Meridian", "MS", 32.36, -88.70),
                  (75000, "Dayton", "OH", 39.76, -84.19)]
        for i, p in enumerate(places):
            _house(i, *p, cls.td.name)
        cls.houses = runner.prepare_houses(listings.from_folder(cls.td.name), "4 cheapest homes in America")

    @classmethod
    def tearDownClass(cls):
        cls.td.cleanup()

    def test_order_cheapest_is_number_one(self):
        self.assertEqual([h["rank"] for h in self.houses], [4, 3, 2, 1])
        self.assertEqual(self.houses[-1]["city"], "Flint")

    def test_script_says_only_listing_facts(self):
        title, rows = script.write(self.houses, topic="4 cheapest homes in America", region_of=hr.region_of)
        text = " ".join(r["line"] for r in rows)
        for h in self.houses:
            self.assertIn(script.money(h["price"]), text)
            self.assertIn(f"Number {h['rank']}", text.replace("number", "Number"))
        kinds = [r["hc"]["kind"] for r in rows]
        self.assertEqual(kinds.count("rank"), 4)
        self.assertEqual(kinds[-2:], ["board", "host"])
        self.assertEqual(hr.region_of(self.houses[-1]), "southeastern")
        host = [r["line"] for r in rows if r["hc"]["kind"] == "host"]
        self.assertEqual(len(host), len(set(host)), "a host line said twice")

    def test_countdown_shots_cover_the_whole_voice(self):
        from prepper_host import director
        _t, rows = script.write(self.houses, topic="4 cheapest homes", region_of=hr.region_of)
        words, t = [], 0.0
        for r in rows:
            for w in r["line"].split():
                words.append({"word": w, "start": t, "end": t + 0.3})
                t += 0.32
        spec = director.direct(rows, words, t + 0.5, size=(640, 360), host_meta={"name": "Marcus"})
        spec = runner.countdown(spec, rows, self.houses, words=words)
        shots = spec["shots"]
        self.assertEqual(shots[0]["t0"], 0.0)
        self.assertAlmostEqual(shots[-1]["t1"], spec["duration"])
        for a, b in zip(shots, shots[1:]):
            self.assertAlmostEqual(a["t1"], b["t0"])
        kinds = {s["kind"] for s in shots}
        self.assertTrue({"rank", "map", "price", "facts", "tour", "board"} <= kinds, kinds)
        self.assertFalse(spec["pictures"], "no Flow pictures: the houses are the pictures")
        self.assertTrue(any(e["name"] == "slam" for e in spec["sfx"]))

    def test_every_template_draws(self):
        from prepper_host import director
        _t, rows = script.write(self.houses, topic="4 cheapest homes", region_of=hr.region_of)
        words, t = [], 0.0
        for r in rows:
            for w in r["line"].split():
                words.append({"word": w, "start": t, "end": t + 0.3})
                t += 0.32
        spec = runner.countdown(director.direct(rows, words, t + 0.5, size=(640, 360), host_meta={"name": "Marcus"}), rows, self.houses, words=words)
        spec["houses"] = [runner._compact(h) for h in self.houses]
        pics = {k: p for h in self.houses for k, p in zip(h["photo_keys"], h["photo_paths"])}
        spec["assets"] = {"pictures": pics, "fallback": self.houses[0]["photo_paths"][0]}
        dr = hr.HCDrawer(spec, spec["assets"])
        seen = set()
        for i, s in enumerate(spec["shots"]):
            if s["kind"] in seen:
                continue
            seen.add(s["kind"])
            im = dr.frame(dict(s, i=i), s["t0"] + min(2.5, (s["t1"] - s["t0"]) * 0.8))
            self.assertEqual(im.size, (640, 360))
        dr.close()


class RicherSegments(unittest.TestCase):
    """The reference-study segments: street view at the address, listing card, quote, catch, rent, price cut, town, weather,
    photo wall, end card -- all drawn offline from made-up extras; older host lines stay word-for-word."""

    @classmethod
    def setUpClass(cls):
        cls.td = tempfile.TemporaryDirectory()
        places = [(90000, "Abilene", "TX", 32.45, -99.73), (60000, "Flint", "MI", 43.01, -83.69), (120000, "Meridian", "MS", 32.36, -88.70),
                  (75000, "Dayton", "OH", 39.76, -84.19)]
        for i, p in enumerate(places):
            _house(i, *p, cls.td.name)
        plain = runner.prepare_houses(listings.from_folder(cls.td.name), "4 cheapest homes in America")
        cls.plain_rows = script.write(plain, topic="4 cheapest homes", region_of=hr.region_of)[1]
        cls.houses = [_fake_extras(h, cls.td.name) for h in
                      runner.prepare_houses(listings.from_folder(cls.td.name), "4 cheapest homes in America")]
        cls.rows = script.write(cls.houses, topic="4 cheapest homes", region_of=hr.region_of)[1]

    @classmethod
    def tearDownClass(cls):
        cls.td.cleanup()

    def test_new_lines_and_old_lines_unchanged(self):
        kinds = {r["hc"]["kind"] for r in self.rows}
        self.assertTrue({"quote", "con", "rent", "history", "town", "climate"} <= kinds, kinds)
        old = [r["line"] for r in self.plain_rows if r["hc"]["kind"] == "host"]
        new = [r["line"] for r in self.rows if r["hc"]["kind"] == "host"]
        self.assertEqual(old, new, "the host lines (and so their Flow clips) must not change")

    def test_every_new_template_draws(self):
        from prepper_host import director
        words, t = [], 0.0
        for r in self.rows:
            for w in r["line"].split():
                words.append({"word": w, "start": t, "end": t + 0.3})
                t += 0.32
        spec = runner.countdown(director.direct(self.rows, words, t + 0.5, size=(640, 360), host_meta={"name": "Marcus"}), self.rows,
                                self.houses, words=words)
        kinds = {s["kind"] for s in spec["shots"]}
        self.assertTrue({"street", "listing", "quote", "con", "rent", "history", "town", "climate", "grid", "end"} <= kinds
                        or {"street", "listing", "quote", "con", "rent", "history", "town", "climate", "end"} <= kinds, kinds)
        self.assertEqual(spec["shots"][-1]["kind"], "end")
        self.assertAlmostEqual(spec["shots"][-1]["t1"] - spec["shots"][-1]["t0"], runner.END_CARD, places=2)
        self.assertTrue(any(s.get("aside") for s in spec["shots"]))
        spec["houses"] = [runner._compact(h) for h in self.houses]
        pics = {k: p for h in self.houses for k, p in zip(h["photo_keys"], h["photo_paths"])}
        spec["assets"] = {"pictures": pics, "fallback": self.houses[0]["photo_paths"][0]}
        dr = hr.HCDrawer(spec, spec["assets"])
        seen = set()
        for i, s in enumerate(spec["shots"]):
            key = (s["kind"], bool(s.get("aside")), bool(s.get("plan")), bool(s.get("lt")))
            if key in seen:
                continue
            seen.add(key)
            for frac in (0.15, 0.85):
                im = dr.frame(dict(s, i=i), s["t0"] + (s["t1"] - s["t0"]) * frac)
                self.assertEqual(im.size, (640, 360))
        dr.close()

    def test_downside_and_quote_pickers(self):
        self.assertEqual(script.downside({"description": "Sold AS-IS, cash buyers only."})[0], "CASH ONLY")
        self.assertIsNone(script.downside({"description": "Lovely home.", "baths": 2, "sqft": 1500}))
        self.assertEqual(script.pick_quote({"description": "Call the agent at 555-0100 for a showing today please now."}), "")


if __name__ == "__main__":
    unittest.main()
