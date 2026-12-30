import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tape_case import auto as A
from tape_case import sources as S

U = "https://sdpdsb1421.sandiego.gov/Sustained Findings/2021/08-30-2021 IA 2021-0651\n/"


def f(name, kind="audio", role="subject", interview=True):
    return {"name": name, "url": "u", "kind": kind, "role": role, "interview": interview, "discipline": False}


class Sources(unittest.TestCase):
    def test_links_are_cleaned_like_a_browser_does(self):
        F = S.files(f'<a href="{U}Audio/A+%231_Subject+Officer+Interview.wav">A #1_Subject Officer Interview.wav</a>'
                    f'<a href="{U}Documents/A_Discipline.pdf">A_Discipline.pdf</a><a href="https://other.example/x.pdf">x.pdf</a>')
        self.assertEqual([x["kind"] for x in F], ["audio", "paper"])
        self.assertEqual(F[0]["url"], "https://sdpdsb1421.sandiego.gov/Sustained%20Findings/2021/08-30-2021%20IA%202021-0651/Audio/A+%231_Subject+Officer+Interview.wav")
        self.assertTrue(F[0]["interview"] and F[0]["role"] == "subject" and F[1]["discipline"])

    def test_listing_keeps_sustained_cases_and_stops(self):
        page = ('<a href="/x/mandated-disclosures/case?id=08-30-2021 IA 1\n&amp;cat=Sustained Findings">a</a>'
                '<a href="/x/mandated-disclosures/case?id=B&amp;cat=AB 748">b</a>')
        got = S.listing(get=lambda u: page if u.endswith("page=0") else "")
        self.assertEqual([c["id"] for c in got], ["08-30-2021 IA 1"])
        self.assertNotIn("%0A", got[0]["page"])

    def test_a_case_with_the_officers_interview_wins(self):
        self.assertGreater(S.score({"files": [f("a")]}), S.score({"files": [f("v", "video", interview=False), f("c", role="complainant")]}))


class Auto(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.addCleanup(mock.patch.stopall)
        self.d = Path(self.t.name)
        self.case = {"id": "08-30-2021 IA 1", "page": "https://p", "files": []}
        self.asked, self.brief, self.bad = [], {"ok": True, "about": "x"}, 0
        for name, new in (("HOME", self.d), ("papers", lambda *a: None), ("tapes", self.tapes), ("on_youtube", lambda b, log: [])):
            mock.patch.object(A, name, new).start()
        self.film = mock.patch.object(A.R, "film", side_effect=lambda c, out, **k: out.write_text("film")).start()
        mock.patch.object(A.R, "extras").start()
        mock.patch.object(A.R, "duration", return_value=60).start()

    def tapes(self, case, folder, log):
        (folder / "tapes").mkdir(exist_ok=True)
        (folder / "tapes/a.wav").write_text("")
        words = [{"w": w, "s": i, "e": i + 0.5} for i, w in enumerate("I never went near it that night at all sir".split())]
        (folder / "tapes/a.words.json").write_text(json.dumps({"words": words}))
        (folder / "tapes.json").write_text(json.dumps([{"file": "tapes/a.wav", "name": "a", "kind": "audio", "role": "subject", "interview": True}]))

    def think(self, folder, task, log):
        self.asked.append(task)
        if "Decide if" in task:
            (folder / "brief.json").write_text(json.dumps(self.brief))
        elif "Write facts.md" in task:
            (folder / "facts.md").write_text("ok")
        else:
            c = json.loads((folder / "case.json").read_text())
            quote = "I flew over it" if self.bad else "I never went near it"
            self.bad = max(0, self.bad - 1)
            c.update(outcome=[{"text": "Sustained", "source": "Letter p1"}], segments=[
                {"kind": "tape", "src": next(iter(c["sources"])), "in": 0, "out": 10},
                {"kind": "say", "text": "Listen again.", "card": {"type": "versus", "said": quote, "record": "On camera"}},
                {"kind": "say", "last": True, "text": "This is the ruling.", "card": {"type": "ruling", "items": []}}])
            (folder / "case.json").write_text(json.dumps(c))

    def make(self, **k):
        return A.make(self.case, log=lambda s: None, think=self.think, **k)

    def test_goes_from_papers_to_film_and_never_renders_twice(self):
        self.assertTrue(self.make().exists())
        self.make()
        self.assertEqual(self.film.call_count, 1)

    def test_a_refused_case_gets_no_tapes_and_no_film(self):
        self.brief = {"ok": False, "reason": "a child is involved"}
        self.assertIsNone(self.make())
        self.assertFalse((self.d / "08_30_2021_IA_1/tapes").exists())

    def test_a_wrong_quote_is_sent_back(self):
        self.bad = 1
        self.make()
        self.assertTrue(any("not on the tape word for word" in t for t in self.asked))

    def test_a_script_that_never_passes_is_not_rendered(self):
        self.bad = 99
        with self.assertRaises(RuntimeError):
            self.make()
        self.film.assert_not_called()

    def test_already_on_youtube_is_skipped(self):
        with mock.patch.object(A, "on_youtube", lambda b, log: ["9|X|id|Officer Smith"]):
            self.assertIsNone(self.make())

    def test_tapes_stay_under_the_size_limit(self):
        self.assertEqual(A.within(["a", "b", "c"], [5, 9, 4], 10), ["a", "c"])


@unittest.skipUnless(sys.platform == "darwin", "Mac text recognition")
class Papers(unittest.TestCase):
    def test_a_scanned_page_is_read(self):
        from PIL import Image, ImageDraw
        from tape_case import look as L
        with tempfile.TemporaryDirectory() as t:
            im = Image.new("RGB", (1275, 1650), "white")
            ImageDraw.Draw(im).multiline_text((110, 110), "FINDINGS\nAllegation 2, untruthful in an interview: SUSTAINED.", fill="black", font=L.font("semi", 30))
            im.save(Path(t) / "p.pdf", resolution=150)
            got = A.read_pdf(Path(t) / "p.pdf")
        self.assertIn("page 1", got)
        self.assertIn("untruthful in an interview", got)
        self.assertIn("SUSTAINED", got)


if __name__ == "__main__":
    unittest.main()
