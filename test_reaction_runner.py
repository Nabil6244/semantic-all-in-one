"""Reaction Compilation from links to video: clip choice, AI answer, number check, edits, voice lines, YouTube text. No network, no AI."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from reaction import ai, bank, peaks, render as rr, runner, tools

TALK = "My rent was $900 last year. Now they want $1,250 a month. I have two kids and one job. I do not know what we will do."


def _words(text, step=0.4):
    return [[w, round(i * step, 2), round(i * step + 0.35, 2)] for i, w in enumerate(text.split())]


def _bank(folder: Path, n=4, make=None):
    con = _DB(folder / "bank.sqlite")
    for i in range(n):
        f = folder / f"c{i}.mp4"
        make(f) if make else f.write_bytes(b"x")
        con.execute("INSERT INTO clips(id, platform, url, handle, niche, caption, duration, path, words, transcript, topics, peaks, peak_score, "
                    "status, added) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (f"tiktok_{i}", "tiktok", f"https://www.tiktok.com/@p{i}/video/{i}", f"p{i}", "housing", "rent", 12, str(f), json.dumps(_words(TALK)),
                     TALK, json.dumps({"rent_hike": 3}), json.dumps([{"start": 0, "end": 11, "score": 5, "text": TALK}]), 5, "ready", time.time()))
    con.commit()
    return con


_DB = bank.db
PARAMS = {"region": "USA", "category": "Housing and rent", "topic": "rent went up", "source": "links", "minutes": 3.0,
          "links": [f"https://www.tiktok.com/@p{i}/video/{i}" for i in range(4)], "facts": "", "voice": "en-US-AndrewNeural"}


def answer(line="Every one of them was told it is just the market.", **stat):
    segs = [{"clip": "tiktok_0", "from": 2, "to": 2, "cold": True}, {"host": line, **({"stat": stat} if stat else {})}, {"chapter": "The letter"},
            {"clip": "tiktok_0", "from": 1, "to": 4, "who": "Mother of two"}, {"clip": "tiktok_1", "from": 1, "to": 99}, {"clip": "tiktok_2"},
            {"verdict": "unfair", "question": "Fair or unfair?", "say": "Nobody can plan a life around that."}, {"host": "What would you do?", "subscribe": True}]
    return "Here it is:\n```json\n" + json.dumps({"title": "Rent went up again", "tags": ["rent"], "segments": segs}) + "\n```"


class RunnerTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        self.db = self.d / "bank.sqlite"
        for p in (mock.patch.object(bank, "db", lambda: _DB(self.db)), mock.patch.object(tools, "ytdlp", lambda *_a: ""),
                  mock.patch.object(bank, "add_links", lambda *_a, **_k: 0)):
            p.start()
            self.addCleanup(p.stop)

    def _gather(self, **kw):
        _bank(self.d, **{k: kw.pop(k) for k in ("n", "make") if k in kw})
        return runner.gather({**PARAMS, **kw}, self.d / "w", log=lambda *_: None)

    def test_pages_and_runner_name_the_same_subjects(self):
        from ui import reaction_section as page
        self.assertEqual({k: tuple(v["categories"]) for k, v in runner.REGIONS.items()}, page.CATEGORIES)
        self.assertEqual(set(page.SOURCES.values()), set(runner.SOURCES))
        for reg in runner.REGIONS:
            self.assertIn(runner.REGIONS[reg]["voice"], page.VOICES[reg].values())

    def test_numbers(self):
        for text, want in (("$1,250 a month", {1250}), ("two hundred and fifty pounds", {250}), ("80p, £1.55 and 44%", {0.8, 1.55, 44}),
                           ("99 cents", {0.99}), ("1.5 million", {1500000}), ("one hundred thousand dollars", {100000}), ("no numbers", set())):
            self.assertEqual(set(ai.numbers(text)), want, text)
        self.assertEqual(ai.loose_numbers("three people, $1.50 and 1,250", [150.0, 1250.0]), ["1.5"])

    def test_answer_becomes_a_spec(self):
        req = self._gather()
        spec, problems = ai.read_answer(answer(), req)
        self.assertEqual(problems, [])
        self.assertEqual([next(iter(s)) for s in spec["segments"]], ["clip", "host", "chapter", "clip", "clip", "clip", "verdict", "host"])
        cold, full = spec["segments"][0], spec["segments"][3]
        self.assertTrue(cold["cold"] and cold["start"] > 1 and cold["end"] < full["end"])
        self.assertEqual(spec["segments"][6]["verdict"], "UNFAIR")

    def test_a_number_from_nowhere_is_caught(self):
        req = self._gather()
        _, p = ai.read_answer(answer("Rent is up 37 percent since 2019."), req)
        self.assertEqual([x["kind"] for x in p], ["number"])
        self.assertIn("37", p[0]["text"])
        self.assertEqual(ai.read_answer(answer("It went from $900 to twelve hundred and fifty dollars."), req)[1], [])
        self.assertEqual(ai.read_answer(answer("Up 37 percent since 2019."), {**req, "facts": "Rents rose 37% since 2019 (Census)"})[1], [])
        self.assertTrue(ai.read_answer(answer(value="$5,000", caption="gone"), req)[1])

    def test_the_ai_sees_views_and_comments(self):
        con = _bank(self.d)
        con.execute("UPDATE clips SET views=57200, comments=1597 WHERE id='tiktok_0'")
        con.commit()
        req = runner.gather(PARAMS, self.d / "w", log=lambda *_: None)
        self.assertIn("57,200 views, 1,597 comments", ai.prompt(req))

    def test_a_story_goes_on_later_but_nothing_plays_twice(self):
        req = self._gather()
        part = lambda a, b: {"clip": "tiktok_0", "from": a, "to": b}
        spec, p = ai.read_answer(json.dumps({"segments": [part(1, 2), {"host": "Hold on to that letter."}, part(3, 4), part(2, 3)]}), req)
        self.assertEqual([next(iter(s)) for s in spec["segments"]], ["clip", "host", "clip"])
        self.assertIn("already played", p[0]["text"])

    def test_a_clip_ends_on_a_finished_sentence(self):
        s = [{"text": t, "start": i * 5.0, "end": i * 5.0 + 5} for i, t in enumerate(["I was fired.", "They said I was", "too old.", "And then I"])]
        self.assertEqual(ai._full_stop(s, 1, 2, 75.0), 3)
        self.assertEqual(ai._full_stop(s, 1, 4, 75.0), 3)
        self.assertEqual(ai._full_stop(s, 1, 2, 12.0), 2)       # nothing earlier than the first sentence to fall back on
        self.assertEqual(peaks.story_window([[w, i * 6.0, i * 6.0 + 5.5] for i, w in enumerate(("One. " * 8 + "and then they").split())])["text"].split()[-1], "One.")

    def test_a_line_that_repeats_the_clip_is_caught(self):
        clip = "So they lay you off on Friday but tell you we need you to work for the next two weeks."
        self.assertTrue(ai.recap("Laid off Friday, but asked to work two more weeks.", clip))
        self.assertFalse(ai.recap("Federal law gives anybody over 40 at least 21 days to read a severance deal.", clip))
        _, p = ai.read_answer(json.dumps({"segments": [{"clip": "tiktok_0"}, {"host": "Rent was $900 last year, now $1,250, with two kids."}]}), self._gather())
        self.assertEqual([x["kind"] for x in p], ["story"])
        self.assertNotIn("story", ai.BLOCKING)

    def test_shape_of_a_long_video(self):
        req = {"clips": [{"id": h, "handle": h, "caption": "", "sentences": [{"start": 0, "end": 60, "text": "Something."}]} for h in "abc"]}
        clip = lambda h: {"clip": h, "start": 0, "end": 60}
        thin = [clip("a"), clip("b"), {"host": "Now think about that."}, clip("c"), clip("a"), clip("b")]
        text = " ".join(p["text"] for p in ai.story({"segments": thin}, req))
        self.assertIn("120 seconds of clips", text)
        self.assertIn("speaks for", text)
        self.assertNotIn("nobody comes back", text)
        line = {"host": "Federal records tell another side here. " * 9}
        self.assertEqual(ai.story({"segments": [clip("a"), line, clip("b"), line, clip("a"), line, clip("c"), line]}, req), [])

    def _under(self, segs, dur):
        with mock.patch.object(rr, "probe", lambda p: {"dur": dur[p]}):
            rr.fresh_footage(segs, log=lambda *_: None)
        return [s for s in segs if s["kind"] == "host"]

    def test_no_footage_is_replayed_under_the_narrator(self):
        clip = lambda p, a, b: {"kind": "clip", "path": p, "handle": p, "clip_id": p, "start": a, "end": b, "_dur": b - a}
        say = lambda d, **k: {"kind": "host", "say": "x", "_dur": d, **k}
        segs = [clip("a", 0, 20), say(5), say(5), clip("b", 10, 30), say(5, about="a"), clip("c", 0, 9), say(5)]
        got = self._under(segs, {"a": 60.0, "b": 32.0, "c": 9.0})
        self.assertEqual([s["_bg_clip"] for s in got[:2]], [("a", 20.0), ("a", 25.1)])     # the person who just spoke goes on
        self.assertEqual((got[2]["_bg_clip"][0], got[2]["_bg_clip"][1] >= 30.2), ("a", True))     # the one the line is about
        self.assertEqual([bool(s.get("_soft")) for s in got], [False, False, False, True])        # nothing unseen left: blurred

    def test_the_picture_gives_nothing_away_and_shows_no_wrong_face(self):
        words = lambda text, t0: [[w, t0 + k, t0 + k + 0.9] for k, w in enumerate(text.split())]
        early = words("hello friends today was quite normal really nothing strange", 0)
        early += words("they offered money then misled about benefits badly there honestly", 10)      # what the video only tells later
        early += words("anyway this kitchen looks lovely with fresh yellow paint everywhere", 20)
        clip = lambda p, a, b, w: {"kind": "clip", "path": p, "handle": "ann" if p != "b" else p, "clip_id": p, "start": a, "end": b, "_dur": b - a, "_words": w}
        say = lambda **k: {"kind": "host", "say": "x", "_dur": 5, **k}
        late = clip("a2", 0, 10, words("she was misled about benefits and offered less money overall", 0))
        segs = [clip("a", 0, 10, early), say(), say(about="other"), clip("b", 0, 10, []), say(), clip("b", 10, 20, []), late, say()]
        got = self._under(segs, {"a": 32.0, "a2": 20.0, "b": 41.0})
        self.assertEqual(got[0]["_bg_clip"][0], "a")
        self.assertGreaterEqual(got[0]["_bg_clip"][1], 15)           # not the seconds that say it
        self.assertTrue(got[1]["_soft"])                             # a court case: nobody's face
        self.assertTrue(got[2]["_soft"])                             # they come back and we do not know what is said there
        self.assertEqual((got[3]["_bg_clip"], got[3].get("_soft")), (("a2", 10.0), None))     # her story is over: free to show

    def test_thumbnail_wants_a_clear_face(self):
        from reaction import thumb
        size, face = (1080, 1920), {"x": 0.3, "y": 0.5, "w": 0.4, "h": 0.22, "quality": 0.5}
        s, box = thumb._score(size, {"faces": [face], "texts": []}, 580)
        self.assertGreater(s, 0.4)                                   # not hidden by a label or the headline
        self.assertLess(thumb._score(size, {"faces": [face], "texts": [[0.3, 0.55, 0.4, 0.05]]}, 580)[0], s - 0.3)      # text on the face
        self.assertLess(thumb._score(size, {"faces": [{**face, "y": 0.0}]}, 580)[0], s)          # chin under the headline
        self.assertIsNone(thumb._score(size, {}, 580)[1])

    def test_mac_vision_reads_a_picture(self):
        from PIL import Image
        from podcast_cut import vision_faces
        if not vision_faces.available():
            self.skipTest("macOS only")
        Image.new("RGB", (320, 320), "grey").save(self.d / "p.jpg")
        self.assertEqual(vision_faces.analyse([self.d / "p.jpg"])[str(self.d / "p.jpg")]["faces"], [])      # {} = it did not run

    def test_who_a_line_is_about(self):
        stat = {"value": "7 days", "caption": "to take it back", "source": "29 CFR"}
        spec, _ = ai.read_answer(json.dumps({"segments": [{"clip": "tiktok_0"}, {"host": "One.", "about": "tiktok_1"}, {"host": "Two.", "stat": stat},
                                                          {"host": "Three.", "about": "nobody I know"}, {"host": "Four.", "about": "other"}]}), self._gather())
        self.assertEqual([s.get("about") for s in spec["segments"][1:]], ["tiktok_1", None, None, "other"])

    def test_a_long_label_stays_off_the_picture(self):
        for text in ("60", "55, more than 20 years at one company", "Occupational therapist, laid off for the first time in 35 years"):
            self.assertLessEqual(rr.look.draw_who(rr.look.blank(), text, 60, 588)[0], 648)

    def test_a_chapter_is_a_label_not_a_pause(self):
        plan = {"segments": [{"kind": "chapter", "n": 1, "of": 2, "title": "THE LETTER"}, {"kind": "clip"}, {"kind": "host"}]}
        rr.fold_chapters(plan)
        self.assertEqual([s["kind"] for s in plan["segments"]], ["clip", "host"])
        self.assertEqual(plan["segments"][0]["_part"], [1, 2, "THE LETTER"])

    def test_unusable_answers(self):
        req = self._gather()
        for bad in ("Sorry, I cannot.", '{"segments": [{"host": "x"', '{"segments": [{"clip": "nope"}]}'):
            self.assertRaises(ValueError, ai.read_answer, bad, req)
        _, p = ai.read_answer(json.dumps({"segments": [{"clip": "nope"}, {"clip": "tiktok_1"}]}), req)
        self.assertIn("nope", p[0]["text"])

    def test_one_more_try_when_the_answer_has_problems(self):
        self._gather()
        asked = []

        def asker(_e, text, _s, log=None, cancel=None):
            asked.append(text)
            return answer("Up 37 percent.") if len(asked) == 1 else answer()
        r = runner.write(self.d / "w", "claude", asker=asker, log=lambda *_: None)
        self.assertEqual((len(asked), r["problems"]), (2, []))
        self.assertIn("37", asked[1].split("YOUR LAST ANSWER")[1])

    def test_too_few_clips_says_so(self):
        with self.assertRaisesRegex(RuntimeError, "at least 3"):
            self._gather(n=2)

    def test_only_these_clips_are_listened_to(self):
        """Another video's clips waiting in the same bank are left alone."""
        con = _bank(self.d)
        con.execute("UPDATE clips SET status='downloaded'")
        con.commit()
        with mock.patch.object(bank, "transcribe", lambda *_a, **_k: _words(TALK)):
            runner.gather({**PARAMS, "links": PARAMS["links"][:3]}, self.d / "w", log=lambda *_: None)
        self.assertEqual([r[0] for r in con.execute("SELECT status FROM clips ORDER BY id")], ["ready"] * 3 + ["downloaded"])

    def test_a_short_result_says_why(self):
        self._gather(minutes=8.0)
        self.assertIn("Only 3 of 4 clips", runner.use_answer(self.d / "w", answer())["note"])

    def test_busy_gemini_is_tried_again_on_its_second_model(self):
        from visual_director import llm
        asked = []

        def complete(self, system, user, **_kw):
            asked.append(self.model)
            if len(set(asked)) == 1:
                raise llm.LLMError("This model is currently experiencing high demand.", status=503)
            return "{}"
        with mock.patch.object(llm.GeminiLLM, "complete", complete), mock.patch("time.sleep"), \
                mock.patch("ai_router.router.RETRY_SAME_DELAYS", (0.0,)):
            self.assertEqual(ai.ask("gemini", "x", {"gemini_api_key": "test-key"}, log=lambda *_: None), "{}")
        self.assertEqual(len(set(asked)), 2)

    def test_one_person_only_is_said(self):
        req = {"params": {"minutes": 1.0}, "clips": [{"id": "a", "handle": "x"}, {"id": "b", "handle": "x"}, {"id": "c", "handle": "y"}]}
        spec = lambda *ids: {"segments": [{"clip": i, "start": 0, "end": 30} for i in ids]}
        self.assertIn("@x", runner._short(spec("a", "b"), req))
        self.assertEqual(runner._short(spec("a", "c"), req), "")

    def test_a_creators_claim_is_not_called_a_fact_check(self):
        seg = lambda src: json.dumps({"title": "t", "segments": [{"clip": "tiktok_0", "from": 1, "to": 4, "fact": {"text": "A rule", "source": src}}]})
        req = self._gather(facts="A rule. Source: Shelter")
        self.assertEqual(ai.read_answer(seg("@p0"), req)[0]["segments"][0]["fact"]["badge"], "THEY SAY")
        self.assertNotIn("badge", ai.read_answer(seg("Shelter"), req)[0]["segments"][0]["fact"])

    def test_steps_one_by_one_and_no_second_render(self):
        self._gather()
        w = self.d / "w"
        (w / "answer.txt").write_text(answer(), encoding="utf-8")
        self.assertEqual(runner.main(["x", "--folder", str(w), "--only", "answer"]), 0)
        self.assertTrue((w / "spec.json").is_file())
        (w / "final.mp4").write_bytes(b"x")
        with mock.patch.object(runner, "render") as r:
            self.assertEqual(runner.main(["x", "--folder", str(w), "--only", "render"]), 2)
            r.assert_not_called()
            runner.main(["x", "--folder", str(w), "--only", "render", "--again"])
            r.assert_called_once()

    def test_uk_money(self):
        req = self._gather(region="UK", category="Supermarkets and cost of living")
        self.assertIn("money in £", ai.prompt(req))
        self.assertIn("British", ai.prompt(req))

    def test_long_line_is_cut_and_keeps_its_card(self):
        long = "They all paid on time for years without a single complaint from anyone. " * 2 + "Then the letter came and it said $1,250 a month."
        plan = {"segments": [{"kind": "host", "say": long, "stat": {"value": "$1,250", "caption": "new rent"}, "subscribe": True}]}
        runner._short_lines(plan)
        self.assertGreater(len(plan["segments"]), 1)
        self.assertTrue(all(len(s["say"].split()) <= 24 for s in plan["segments"]))
        self.assertEqual([bool(s.get("stat")) for s in plan["segments"]], [False] * (len(plan["segments"]) - 1) + [True])
        self.assertEqual(" ".join(s["say"] for s in plan["segments"]), long)

    def test_encoder_exists_on_windows(self):
        with mock.patch("sys.platform", "win32"):
            self.assertIn("libx264", tools.encoder())
            self.assertEqual(tools._asset()[0], "yt-dlp.exe")

    def test_from_answer_to_video(self):
        import subprocess

        def make(f):
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=270x480:r=30:d=13", "-f", "lavfi", "-i",
                            "sine=f=300:r=48000:d=13", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(f)], check=True)

        def voice(text, wd, _voice):
            p = Path(wd) / "v.mp3"
            if not p.exists():
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=200:d=2", str(p)], check=True)
            return {"path": str(p), "dur": 2.0, "words": []}
        self._gather(make=make)
        runner.use_answer(self.d / "w", answer())
        out = self.d / "final.mp4"
        seen = []
        # one voice file is shared, so it is made before the threads start
        (self.d / "w" / "work").mkdir(parents=True, exist_ok=True)
        voice("", self.d / "w" / "work", "")
        with mock.patch.object(rr, "_voice", voice):
            r = runner.render(self.d / "w", out, log=lambda *_: None, progress=lambda f, m="": seen.append(f))
        info = rr.probe(str(out))
        self.assertEqual((info["w"], info["h"], info["audio"]), (1920, 1080, True))
        self.assertAlmostEqual(info["dur"], r["seconds"], delta=0.5)
        self.assertEqual(seen[-1], 1.0)
        yt = Path(r["youtube"]).read_text(encoding="utf-8")
        self.assertIn("@p0 https://www.tiktok.com/@p0/video/0", yt)
        self.assertTrue(Path(r["thumbnail"]).is_file())
        used = [x[0] for x in bank.db().execute("SELECT used_in FROM clips ORDER BY id")]
        self.assertEqual([bool(u) for u in used], [True, True, True, False])


if __name__ == "__main__":
    unittest.main()
