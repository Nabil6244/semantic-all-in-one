import copy
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from tape_case import case as C
from tape_case import look as L
from tape_case import render as R


def words(text, start=0.0):
    return [{"w": w, "s": start + i * 0.4, "e": start + i * 0.4 + 0.3} for i, w in enumerate(text.split())]


class Case(unittest.TestCase):
    def setUp(self):
        self.tape = tempfile.NamedTemporaryFile(suffix=".mp4")
        self.c = {"sources": {"iv": {"file": self.tape.name, "words": words("Did you go in? No sir. I never went near Hendricks that night."),
                                     "speakers": [[0, "Investigator"], [1.6, "Officer"]]}},
                  "origin": {"kind": "request", "proof": "Request 1"}, "outcome": [{"text": "Sustained", "source": "Letter"}], "records": ["IA 1"], "private": [],
                  "segments": [{"kind": "tape", "src": "iv", "in": 0, "out": 5},
                               {"kind": "say", "text": "Listen for his first answer.", "card": {"type": "versus", "said": "I never went near", "record": "On camera"}}]}

    def tearDown(self):
        self.tape.close()

    def errors(self, **change):
        c = copy.deepcopy(self.c)
        for k, v in change.items():
            c[k] = v
        return " | ".join(C.check(c)[0])

    def test_a_good_case_passes(self):
        self.assertEqual(self.errors(), "")

    def test_the_picture_under_a_sound_only_tape(self):
        c = copy.deepcopy(self.c)
        c["sources"]["bc"] = {**c["sources"]["iv"]}
        c["segments"][0]["picture"] = {"src": "bc", "at": 8}
        self.assertEqual(C.check(c, {"iv": 60, "bc": 60})[0], [])
        self.assertIn("runs out", " ".join(C.check(c, {"iv": 60, "bc": 10})[0]))
        c["segments"][0]["picture"]["src"] = "nope"
        self.assertIn("must be a video", " ".join(C.check(c)[0]))

    def test_reuploads_and_missing_outcome_stop(self):
        self.assertIn("origin", self.errors(origin={"kind": "youtube", "proof": "x"}))
        self.assertIn("outcome", self.errors(outcome=[]))
        self.assertIn("no source", self.errors(outcome=[{"text": "Fired"}]))

    def test_invented_quote_stops(self):
        s = copy.deepcopy(self.c["segments"])
        s[1]["card"]["said"] = "I always went near"
        self.assertIn("not on the tape", self.errors(segments=s))
        s[1]["card"]["said"] = "No sir ... that night"
        self.assertEqual(self.errors(segments=s), "")
        s[1]["text"] = 'He says "I did it." Listen.'
        self.assertIn("not on the tape", self.errors(segments=s))

    def test_private_word_must_be_muted_and_off_screen(self):
        self.assertIn("not muted", self.errors(private=["Hendricks"]))
        w = next(w for w in self.c["sources"]["iv"]["words"] if w["w"] == "Hendricks")
        s = copy.deepcopy(self.c["segments"])
        s[0]["mute"] = [[w["s"] - 0.05, w["e"] + 0.05]]
        self.assertEqual(self.errors(private=["Hendricks"], segments=s), "")
        s[1]["text"] = "Listen for Hendricks."
        self.assertIn("private detail", self.errors(private=["Hendricks"], segments=s))

    def test_narrator_does_not_judge(self):
        s = copy.deepcopy(self.c["segments"])
        s[1]["text"] = "Listen to this corrupt officer."
        self.assertIn("judges", self.errors(segments=s))

    def test_trims_and_speakers(self):
        self.assertEqual(C.spans({"in": 0, "out": 10, "cuts": [[2, 4], [9, 12]]}), [(0.0, 2.0), (4.0, 9.0)])
        self.assertEqual(C.speaker(self.c["sources"]["iv"], 0.0), "Investigator")
        self.assertEqual(C.speaker(self.c["sources"]["iv"], 3.0), "Officer")


class Drawing(unittest.TestCase):
    def test_captions_keep_every_word_and_leave_none_alone(self):
        ws = words("Internal affairs closed the case in six weeks. The false answer cost him more than the damage did.")
        ps = R.phrases(ws)
        self.assertEqual([w["w"] for p in ps for w in p], [w["w"] for w in ws])
        self.assertTrue(all(len(p) > 1 for p in ps))

    def test_script_spelling_on_voice_times(self):
        got = R.spell("He paid $40, twice.", [{"w": "He", "s": 0, "e": 1}, {"w": "paid", "s": 1, "e": 2}, {"w": "forty dollars", "s": 2, "e": 3}, {"w": "twice", "s": 3, "e": 4}])
        self.assertEqual(" ".join(w["w"] for w in got), "He paid $40, twice.")

    def test_swears_and_cards(self):
        self.assertEqual(L.clean("Bullshit"), "Bullsh*t")
        for c in ({"type": "versus", "said": "a", "record": "b"}, {"type": "claims", "items": [{"text": "a", "state": "no"}]}, {"type": "paper", "title": "t", "lines": ["a"], "mark": 0},
                  {"type": "ruling", "items": [{"text": "a", "result": "Sustained"}]}, {"type": "days", "points": [["a", "b"], ["c", "d"]], "between": "2 days"}, {"type": "question", "text": "Who?"}):
            img = Image.new("RGBA", (L.W, L.H), (0, 0, 0, 0))
            L.card(img, c, L.card_lines(c))
            self.assertIsNotNone(img.getbbox(), c["type"])


if __name__ == "__main__":
    unittest.main()
