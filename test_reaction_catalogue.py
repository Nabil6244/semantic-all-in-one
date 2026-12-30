import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from reaction import bank, catalogue as cat


def _vid(i, cap, dur=40, views=1000):
    return {"id": str((int(time.time()) << 32) + i), "description": cap, "duration": dur, "view_count": views}


REAL_ASK = cat._ask_verdicts


class CatalogueTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        for p in (mock.patch.object(bank, "BANK", Path(t.name)), mock.patch.object(bank, "load_creator_file", lambda: {}),
                  mock.patch.object(bank, "save_creator_file", lambda *_: None), mock.patch.object(cat.tools, "ytdlp", lambda *_: "yt-dlp"),
                  mock.patch.object(cat.time, "sleep", lambda *_: None),
                  mock.patch("agent_kit.runner.find_agent", lambda *_: "claude"),
                  mock.patch("reaction.ai.ask", side_effect=RuntimeError("no AI in tests")),
                  mock.patch.object(cat, "_ask_verdicts", side_effect=lambda rows, *_: {r["id"]: {"real": True, "fits": 0 if "vlog" in r["caption"] else 3} for r in rows})):
            p.start()
            self.addCleanup(p.stop)
        self.con = cat.open_bank()
        self.addCleanup(self.con.close)
        self.quiet = {"log": lambda *_: None}

    def _arrive(self, con, url, niche="", handle="", log=print, **_):
        h, i = cat.LINK.search(url).groups()
        con.execute("INSERT INTO clips(id,url,handle,niche,caption,transcript,topics,status,used_in) VALUES(?,?,?,?,'tesco','tesco prices','{\"uk_supermarket\": 3}','ready','')",
                    ("tiktok_" + i, url, h, niche))
        con.commit()
        return "tiktok_" + i

    def test_only_captions_on_the_topic_are_picked(self):
        cat._save(self.con, "a", "uk_cost", [_vid(1, "Tesco prices are a joke"), _vid(2, "my gym day"), _vid(3, "Tesco haul #ad"),
                                             _vid(4, "tesco", dur=900), _vid(6, "tesco", dur=9), _vid(5, "comedy at tesco #skit")])
        self.assertEqual([v["caption"] for v in cat.pick(self.con, "tesco prices", "uk_cost")], ["Tesco prices are a joke"])

    def test_one_person_does_not_fill_the_video(self):
        cat._save(self.con, "a", "uk_cost", [_vid(i, "tesco prices") for i in range(20)])
        self.assertEqual(len(cat.pick(self.con, "tesco prices", "uk_cost")), cat.PER_CREATOR)

    def test_wrong_captions_are_never_downloaded(self):
        cat._save(self.con, "a", "uk_cost", [_vid(1, "tesco prices rant")])
        cat._save(self.con, "b", "uk_cost", [_vid(2, "tesco christmas vlog")])
        found = cat.pick(self.con, "tesco prices", "uk_cost")
        good = next(k for k, v in enumerate(found, 1) if "rant" in v["caption"])
        with mock.patch("reaction.ai.ask", return_value='{"take": [%d]}' % good):
            self.assertEqual(cat.screen(self.con, found, "tesco prices", **self.quiet), 1)
        self.assertEqual([v["handle"] for v in cat.pick(self.con, "tesco prices", "uk_cost")], ["a"])
        self.assertEqual(len(cat.pick(self.con, "tesco", "uk_cost")), 2)          # another topic may still want it

    def test_a_page_is_read_once(self):
        bank.add_creator(self.con, "a", "uk_cost")
        with mock.patch.object(cat, "read_page", return_value=[_vid(1, "tesco")]) as rp:
            self.assertEqual(cat.scan(self.con, "uk_cost", **self.quiet), 1)
            self.assertEqual(cat.scan(self.con, "uk_cost", **self.quiet), 0)
        rp.assert_called_once_with("a", cat.DEPTH)

    def test_refused_creators_wait_for_the_next_run(self):
        for h in "abcdefghij":
            bank.add_creator(self.con, h, "uk_cost")
        with mock.patch.object(cat, "read_page", side_effect=cat.Refused("x")), mock.patch.object(cat, "MAX_REFUSALS", 1):
            self.assertEqual(cat.scan(self.con, "uk_cost", **self.quiet), 0)
        self.assertEqual(len(cat.due(self.con, "uk_cost")), 10)

    def test_links_inside_json(self):
        self.assertEqual(cat.links_from(r'{"url":"https:\/\/www.tiktok.com\/@a.b\/video\/7187133388300602630?lang=en"} tiktok.com/discover/x'),
                         ["https://www.tiktok.com/@a.b/video/7187133388300602630"])

    def test_a_vlog_that_names_the_shop_is_not_counted(self):
        self._arrive(self.con, "https://www.tiktok.com/@a/video/7187133388300602630", "uk_cost")
        self._arrive(self.con, "https://www.tiktok.com/@b/video/7187133388300602631", "uk_cost")
        self.con.execute("UPDATE clips SET caption='christmas vlog' WHERE handle='b'")
        self.assertEqual(cat.judge(self.con, "tesco prices", "uk_cost", **self.quiet), 2)
        self.assertEqual(cat.fitting(self.con, "tesco prices", "uk_cost"), ["tiktok_7187133388300602630"])
        self.assertEqual(cat.judge(self.con, "Tesco prices", "uk_cost", **self.quiet), 0)       # each clip is read once per topic

    def test_claudes_answer_is_read(self):
        rows = [{"id": "x", "caption": "tesco", "transcript": "it was two pound"}, {"id": "y", "caption": "", "transcript": ""}]
        with mock.patch("reaction.ai.ask", return_value='Sure:\n```json\n{"clips": {"1": {"real": true, "fits": 3}, "2": "?"}}\n```'):
            self.assertEqual(REAL_ASK(rows, "tesco", None), {"x": {"real": True, "fits": 3}})

    def test_collect_stops_when_there_is_enough(self):
        for h in "abcdef":
            bank.add_creator(self.con, h, "uk_cost")
        pages = {h: [_vid(k * 10 + i, "tesco prices") for i in range(4)] for k, h in enumerate("abcdef")}
        with mock.patch.object(cat, "read_page", side_effect=lambda h, d: pages[h]), mock.patch.object(bank, "download_clip", self._arrive), \
                mock.patch.object(bank, "process"), mock.patch.object(cat, "web_links") as web:
            added = cat.collect(self.con, "tesco prices", "uk_cost", 8, **self.quiet)
        self.assertGreaterEqual(len(added), 8)
        web.assert_not_called()

    def test_short_subject_searches_the_web_once_and_follows_the_finds(self):
        url = "https://www.tiktok.com/@newperson/video/7187133388300602630"
        with mock.patch.object(cat, "web_links", return_value=[url]) as web, mock.patch.object(bank, "download_clip", return_value=None), \
                mock.patch.object(cat, "read_page", return_value=[]):
            self.assertEqual(cat.collect(self.con, "tesco prices", "uk_cost", 8, **self.quiet), [])      # ends, though the clip never arrives
        web.assert_called_once()
        self.assertEqual(self.con.execute("SELECT handle FROM creators").fetchone()[0], "newperson")


if __name__ == "__main__":
    unittest.main()
