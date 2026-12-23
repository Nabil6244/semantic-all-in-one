"""Storm Desk rules that must never break: the timeline tiles exactly (voice sync), footage lines never use stock,
graphics never run too long without event footage, junk outlets are dropped, sources must name the event."""

import random
import unittest

from stormdesk import hunt, news, render as R


def clip(i, dur=20.0):
    return {"path": f"/x/{i}.mp4", "t0": 0.0, "t1": dur, "dur": dur, "credit": f"Station {i} / YouTube", "portrait": False}


class TimelineTest(unittest.TestCase):
    def story(self, shows):
        return {"headline": "x", "lines": [dict({"text": "a b c", "show": s}, **({"value": 5} if s == "number" else {})) for s in shows]}

    def check_tiles(self, segs, end):
        for a, b in zip(segs, segs[1:]):
            self.assertAlmostEqual(a.t1, b.t0, places=3)
        self.assertAlmostEqual(segs[-1].t1, end, places=3)
        self.assertEqual(sum(s.frames for s in segs), round(end * R.FPS))

    def test_tiles_without_gaps_or_overlaps(self):
        rng = random.Random(3)
        for trial in range(20):
            shows = [rng.choice(["footage", "footage", "number", "map", "quote", "photo"]) for _ in range(25)]
            durs = [rng.uniform(1.5, 14.0) for _ in shows]
            man = {"clips": [clip(i, rng.uniform(3, 30)) for i in range(rng.randint(1, 12))],
                   "photos": [{"path": "/p.jpg", "credit": "VDOT / photo"}], "articles": []}
            segs, spans, end = R.build_timeline(self.story(shows), man, durs)
            self.check_tiles(segs, end)

    def test_footage_is_only_event_material(self):
        man = {"clips": [clip(1, 6.0)], "photos": [{"path": "/p.jpg", "credit": "VSP / photo"}], "articles": []}
        segs, _, _ = R.build_timeline(self.story(["footage"] * 12), man, [8.0] * 12)
        for s in segs[1:]:
            self.assertIn(s.kind, ("footage", "photo"))
            if s.kind == "footage":
                self.assertTrue(s.clip["path"].startswith("/x/"))
            self.assertTrue(s.credit)

    def test_graphics_broken_up_by_footage(self):
        man = {"clips": [clip(i) for i in range(6)], "photos": [], "articles": []}
        segs, _, _ = R.build_timeline(self.story(["number", "map", "quote", "number", "timeline"]), man, [7.0] * 5)
        run = 0.0
        for s in segs[1:]:
            run = run + s.d if s.kind == "card" else 0.0
            self.assertLessEqual(run, R.MAX_CARD_RUN + 7.5)


class SourcesTest(unittest.TestCase):
    def test_outlets(self):
        A = news.Article
        self.assertTrue(news.us_outlet(A("t", "WSLS", "https://www.wsls.com", "", "")))
        self.assertTrue(news.us_outlet(A("t", "X", "https://x.com", "", "")))
        self.assertFalse(news.us_outlet(A("t", "Peradaban.id", "https://peradaban.id", "", "")))
        self.assertFalse(news.us_outlet(A("t", "Hoodline", "https://hoodline.com", "", "")))

    def test_names_event(self):
        must = ["I-64", "Afton", "rockslide"]
        self.assertTrue(hunt.names_event("Rockslide blocks all lanes on Afton Mountain", must))
        self.assertFalse(hunt.names_event("Snow totals for the Shenandoah Valley", must))

    def test_copycat_channels_skipped(self):
        for ch in ("Global Weather Network", "American Weather System", "Storm-HQ", "Weather Wire USA"):
            self.assertTrue(hunt.COPYCAT.search(ch), ch)
        self.assertFalse(hunt.COPYCAT.search("29News - WVIR Charlottesville"))


if __name__ == "__main__":
    unittest.main()
