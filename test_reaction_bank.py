import unittest

from reaction import bank, peaks, topics


def _words(text, start=0.0, step=0.4):
    out, t = [], start
    for w in text.split():
        out.append([w, round(t, 2), round(t + step * 0.9, 2)])
        t += step
    return out


class ReactionBankTest(unittest.TestCase):
    def test_uk_price_check_clip_is_kept(self):
        text = "Tesco clubcard price is two quid but it was one pound last year and I think that is robbery " + "price " * 30
        words = [[w, i, i + 1] for i, w in enumerate(text.split())]
        self.assertEqual(topics.niche_of(topics.score_topics(text))[0], "uk_cost")
        self.assertEqual(bank.personal_check(words, 1080, 1920, "uk_cost"), "ready")
        self.assertEqual(bank.personal_check(words, 1080, 1920, "housing"), "not_personal")

    def test_british_accent_heard_as_welsh_is_redone_in_english(self):
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace as NS
        from unittest import mock
        calls = []

        def fake(_wav, _size, **kw):
            calls.append(kw.get("language"))
            return [NS(words=[NS(word=" Tesco", start=0.0, end=0.5)])], NS(language=kw.get("language") or "cy")

        with tempfile.TemporaryDirectory() as d:
            clip = Path(d) / "a.mp4"
            clip.with_suffix(".16k.wav").write_bytes(b"x")
            clip.with_suffix(".words.json").write_text('{"lang": "cy", "words": []}')
            with mock.patch("whisper_backend.transcribe", fake):
                self.assertEqual(bank.transcribe(clip), [["Tesco", 0.0, 0.5]])
        self.assertEqual(calls, [None, "en"])

    def test_topics_match_section8_and_niche(self):
        tags = topics.score_topics("They terminated my Section 8 voucher and the housing authority won't call back")
        self.assertIn("section8", tags)
        self.assertEqual(topics.niche_of(tags)[0], "housing")

    def test_peak_prefers_money_and_stakes(self):
        filler = "um so like you know I was just saying hi to everybody today okay. " * 6
        hot = "They raised my rent from $1,800 to $2,200 and I can't afford it with my kids. "
        w = _words(filler + hot + filler)
        best = peaks.best_windows(w)[0]
        self.assertIn("$2,200", best["text"])
        self.assertLessEqual(best["end"] - best["start"], peaks.MAX_S + 0.5)

    def test_short_clip_is_one_window(self):
        w = _words("I got laid off today. No severance. Nothing.")
        self.assertEqual(len(peaks.best_windows(w)), 1)

    def test_personal_check(self):
        me = _words("I lost my job and my rent is due and I don't know what I'm gonna do")
        them = _words("Experts say renters across the country face higher costs as the market shifts this year")
        self.assertEqual(bank.personal_check(me, 1080, 1920), "ready")
        self.assertEqual(bank.personal_check(them, 1080, 1920), "not_personal")
        self.assertEqual(bank.personal_check(me, 1920, 1080), "landscape")

    def test_clip_ids(self):
        self.assertEqual(bank.clip_id("https://www.tiktok.com/@a.b/video/123?x=1"), "tiktok_123")
        self.assertEqual(bank.clip_id("https://www.instagram.com/reel/AbC_1/"), "instagram_AbC_1")
        self.assertEqual(bank.clip_id("https://www.youtube.com/shorts/abcdefghijk"), "youtube_abcdefghijk")


    def test_amounts(self):
        from reaction import plan
        self.assertEqual(plan.amounts("from $1,800 to $2,200 a month"), [1800, 2200])
        self.assertEqual(plan.amounts("I owe 4 grand and $2.5k more"), [4000, 2500])

    def test_render_check_blocks_todo(self):
        from reaction import render
        probs = render.check({"segments": [{"kind": "host", "say": "TODO intro"},
                                           {"kind": "verdict", "say": "Unfair.", "verdict": "TODO"}]})
        self.assertTrue(any("host line" in p for p in probs))
        self.assertTrue(any("verdict" in p for p in probs))
        self.assertTrue(any("no clips" in p for p in probs))

    def test_caption_groups(self):
        from reaction import look
        g = look.caption_groups(_words("I got laid off today. No severance at all."), 0, 10)
        self.assertEqual(g[0][2], ["I", "got", "laid", "off"])


if __name__ == "__main__":
    unittest.main()
