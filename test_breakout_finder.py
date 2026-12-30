import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agent_kit import breakout_finder as BF

NOW = 1_800_000_000


def ch(cid, views, title="Deputy lies to internal affairs number {}", age=10, desc=""):
    n = len(views)   # newest first, as YouTube lists them; views are given oldest first
    return {"channel": cid, "channel_id": cid, "uploader_url": "u/" + cid, "description": desc,
            "entries": [{"id": f"{cid}{i}", "title": title.format(i), "view_count": views[i], "duration": 2400, "timestamp": NOW - age * 86400 + i * 3600} for i in reversed(range(n))]}


class Judge(unittest.TestCase):
    def j(self, c, **k):
        return BF.judge(c, ["internal affairs"], NOW, **k)

    def test_first_video_hit(self):
        r = self.j(ch("a", [652_000, 5_000, 24]))
        self.assertEqual((r["label"], r["first_hit"], r["early"], r["hits"]), ("ONE HIT", 1, True, 1))

    def test_repeating_counts_rounded_views(self):
        self.assertEqual(self.j(ch("a", [175_000, 99_000, 120_000, 8_000]))["label"], "REPEATING")

    def test_late_hit_is_not_early(self):
        self.assertFalse(self.j(ch("a", [1, 1, 1, 1, 300_000]))["early"])

    def test_left_out(self):
        self.assertIsNone(self.j(ch("old", [900_000], age=200)))
        self.assertIsNone(self.j(ch("nohit", [40_000, 10])))
        self.assertIsNone(self.j(ch("other", [900_000], title="Pasta recipe {}")))
        self.assertIsNone(self.j(ch("factory", [900_000] * 61)))
        self.assertIsNone(self.j({}))


class Cases(unittest.TestCase):
    def test_same_case_not_same_formula(self):
        pool = {"1": {"title": "Cop Arrests SOBER FBI Agent for DUI… Big Mistake", "views": 5_800_000, "channel": "A"},
                "2": {"title": "Cop Arrests 0.00% SOBER FBI Chief for DUI… Huge Mistake", "views": 665_000, "channel": "B"},
                "3": {"title": "Cop Has No Idea Internal Affairs Already Watched The Tape", "views": 175_000, "channel": "C"},
                "4": {"title": "Trooper Has No Idea Internal Affairs Already Watched The Tape", "views": 5_000, "channel": "D"}}
        got = BF.shared_cases(pool, 100_000)
        self.assertEqual([(c["channels"], c["hits"]) for c in got], [(2, 2)])


class Scan(unittest.TestCase):
    def run_scan(self, fetch, **k):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(BF, "HISTORY", Path(d)):
            a = BF.scan(["internal affairs interview"], "internal affairs", fetch=fetch, now=NOW, log=lambda m: None, **k)
            b = BF.scan(["internal affairs interview"], "internal affairs", fetch=fetch, now=NOW, log=lambda m: None, **k)
            return a, b, list(Path(d).glob("*.json"))

    def test_copy_found_in_round_two_and_growth(self):
        first, copy = ch("first", [500_000]), ch("copy", [200_000])
        calls = []

        def fetch(url, n):
            calls.append(url)
            if "/channel/" in url:
                return first if "first" in url else copy
            src = first if "internal+affairs+interview" in url else copy
            return {"entries": [{**src["entries"][0], "channel_id": src["channel_id"], "channel": src["channel"]}]}
        a, b, files = self.run_scan(fetch)
        self.assertEqual({r["channel"] for r in a["channels"]}, {"first", "copy"})
        self.assertIsNone(a["channels"][0]["gained"])
        self.assertEqual(b["channels"][0]["gained"], 0)
        self.assertEqual(len(files), 1)
        self.assertIn("first", BF.report(a))

    def test_bot_check_stops_and_saves_nothing(self):
        def fetch(url, n):
            raise BF.Blocked("wait")
        a, _, files = self.run_scan(fetch)
        self.assertEqual((a["blocked"], files), ("wait", []))
        self.assertIn("STOPPED EARLY", BF.report(a))

    def test_needs_a_search(self):
        with self.assertRaises(ValueError):
            BF.scan([" "])


class Page(unittest.TestCase):
    def test_card_builds_and_filters(self):
        try:
            import customtkinter as ctk
            root = ctk.CTk()
        except Exception as e:   # noqa: BLE001 - no display on this machine
            self.skipTest(str(e))
        root.withdraw()
        try:
            from ui.breakout_card import BreakoutCard
            card = BreakoutCard(root)
            early, late = ch("early", [500_000]), ch("late", [1, 1, 1, 1, 300_000])
            rows = [{**BF.judge(c, ["internal affairs"], NOW), "new": False, "gained": None} for c in (early, late)]
            card._finish({"channels": rows, "cases": [], "checked": 2, "date": "x", "blocked": ""})
            one = len(card._out.winfo_children())
            card._early.set(False)
            card._show_rows()
            self.assertEqual(len(card._out.winfo_children()), one * 2)
            card._finish({}, "no network")
            self.assertIn("no network", card._status.cget("text"))
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
