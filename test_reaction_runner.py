"""Reaction Compilation from links to video: clip choice, AI answer, number check, edits, voice lines, YouTube text. No network, no AI."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from reaction import ai, bank, render as rr, runner, tools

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
