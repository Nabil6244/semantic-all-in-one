"""Prepper Host: CSV, director, every shot drawn, the sound mix, the app page wiring and autorun. No network, no Flow."""
import json
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

from prepper_host import csvplan, director, host as H, render as R

ROOT = Path(__file__).resolve().parent
PROMPT = (ROOT / "prepper_host" / "csv_prompt.txt").read_text()
EXAMPLE = PROMPT.split("EXAMPLE\n", 1)[1]
SAMPLE = ROOT / "prepper_host" / "samples" / "water_90_days.csv"


def fake_words(text, step=0.32):
    out, t = [], 0.1
    for w in text.split():
        out.append({"word": w, "start": round(t, 3), "end": round(t + step * 0.8, 3)})
        t += step
    return out, t + 0.5


def _plan(rows, size=(320, 180)):
    rows = [r for r in rows if r["shot"] != "thumbnail"]
    words, dur = fake_words(csvplan.script_of(rows))
    return director.direct(rows, words, dur, size=size, host_meta=H.DALE)


class CsvTests(unittest.TestCase):
    def test_prompt_example_reads_clean(self):
        rows, problems = csvplan.read(EXAMPLE)
        self.assertEqual(problems, [])
        self.assertEqual([r["shot"] for r in rows][:4], ["host", "broll", "split", "chapter"])
        self.assertEqual(rows[-1]["shot"], "thumbnail")

    def test_prompt_names_every_shot(self):
        for s in csvplan.SHOTS:
            self.assertIn(s, PROMPT)

    def test_rows_syntax(self):
        r = csvplan.parse_rows("4 PEOPLE x 90 DAYS = 1 GAL/DAY; WATER YOU NEED = 360 GAL !red; ~THE ATTIC; -BACKYARD")
        self.assertEqual(r[1], {"label": "WATER YOU NEED", "value": "360 GAL", "colour": "red", "strike": False, "tick": True})
        self.assertTrue(r[2]["strike"])
        self.assertFalse(r[3]["tick"])
        self.assertEqual(csvplan.number_of("~4,000 CAL"), 4000.0)
        self.assertEqual(csvplan.products_of("Rice | Beans |"), ["Rice", "Beans"])

    def test_needs_line_and_flags_bad_shots(self):
        with self.assertRaises(ValueError):
            csvplan.read("shot,visual\nhost,x\n")
        rows, problems = csvplan.read("line,shot\nHello there.,zoom\n")
        self.assertEqual(rows[0]["shot"], "")
        self.assertTrue(problems)


class DirectorTests(unittest.TestCase):
    def setUp(self):
        self.rows, _ = csvplan.read(str(SAMPLE))
        self.spec = _plan(self.rows)

    def test_shots_cover_the_voice_in_order(self):
        sh = self.spec["shots"]
        self.assertEqual(sh[0]["t0"], 0.0)
        for a, b in zip(sh, sh[1:]):
            self.assertLessEqual(a["t0"], b["t0"])
        self.assertAlmostEqual(sh[-1]["t1"], self.spec["duration"], places=2)

    def test_every_card_kind_and_host_rhythm(self):
        kinds = [s["kind"] for s in self.spec["shots"]]
        for k in ("host", "split", "pip", "broll", "product", "compare", "data", "checklist", "bars", "big"):
            self.assertIn(k, kinds)
        self.assertEqual(self.spec["chapters"][0]["text"], "ITEM 1 · WATER")

    def test_reveals_inside_their_shot_and_in_order(self):
        for s in self.spec["shots"]:
            items = s.get("card", {}).get("items", [])
            for a, b in zip(items, items[1:]):
                self.assertLess(a["at"], b["at"])
            for it in items:
                self.assertGreaterEqual(it["at"], s["t0"] - 0.2)

    def test_host_pictures_get_his_look(self):
        pics = self.spec["pictures"]
        hosty = [p for p in pics.values() if p["host"]]
        self.assertTrue(hosty)
        self.assertTrue(all("{host}" in p["prompt"] or H.shows_host(p["prompt"]) for p in hosty))
        self.assertIn("olive-green", H.expand("{host} carries water", H.DALE))
        self.assertTrue(any(p.get("product") for p in pics.values()))

    def test_script_only_rows_get_shots(self):
        rows = [{"line": s, "shot": "", "visual": "", "product": "", "title": "", "rows": "", "chapter": "", "n": i}
                for i, s in enumerate(director.sentences("I bought rice. It lasts years. Water first. Then beans. Then oats. Done."))]
        spec = _plan(rows)
        kinds = [s["kind"] for s in spec["shots"]]
        self.assertEqual(kinds[0], "host")
        self.assertTrue(set(kinds) <= {"host", "split", "pip", "broll"})

    def test_long_rows_are_cut(self):
        long = " ".join(["word"] * 60) + "."
        rows = [{"line": long, "shot": "broll", "visual": "a barn", "product": "", "title": "", "rows": "", "chapter": "", "n": 1}]
        spec = _plan(rows)
        self.assertGreaterEqual(len(spec["shots"]), 3)
        self.assertTrue(all(s["t1"] - s["t0"] <= 7.5 for s in spec["shots"]))

    def test_round_trip_csv(self):
        text = csvplan.from_plan(self.spec)
        rows, problems = csvplan.read(text)
        self.assertEqual(problems, [])
        self.assertEqual(csvplan.script_of(rows), csvplan.script_of([r for r in self.rows if r["shot"] != "thumbnail"]))


class DrawTests(unittest.TestCase):
    def test_every_shot_draws(self):
        rows, _ = csvplan.read(str(SAMPLE))
        spec = _plan(rows)
        spec["host"] = {"name": "Dale", "tagline": "30 years on a ranch", "set_image": str(ROOT / "prepper_host" / "hosts" / "dale" / "set.png")}
        spec["shots"][0]["namebar"] = True
        assets = {"pictures": {}, "fallback": spec["host"]["set_image"]}
        dr = R.Drawer(spec, assets)
        seen = set()
        for i, s in enumerate(spec["shots"]):
            for f in (0.1, 0.6, 0.95):
                im = dr.frame(dict(s, i=i), s["t0"] + (s["t1"] - s["t0"]) * f)
                self.assertEqual(im.size, (320, 180))
            seen.add(s["kind"])
        im = dr.frame(dict(spec["shots"][3], i=3), spec["chapters"][0]["t"] + 0.8)
        self.assertGreater(np.asarray(im).std(), 5)
        self.assertGreaterEqual(len(seen), 10)

    def test_count_up(self):
        self.assertEqual(R.fmt_count("360 GAL", 360, 1.0), "360 GAL")
        self.assertEqual(R.fmt_count("$1,600", 1600, 0.0), "$0")

    def test_mix_levels_and_length(self):
        with tempfile.TemporaryDirectory() as d:
            v = Path(d) / "v.wav"
            sr = 24000
            t = np.arange(int(sr * 3)) / sr
            y = (0.3 * np.sin(2 * np.pi * 220 * t) * 32767).astype("<i2")
            with wave.open(str(v), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(sr)
                w.writeframes(y.tobytes())
            spec = {"voice_path": str(v), "duration": 3.0, "sfx": [{"t": 0.5, "name": "whoosh"}, {"t": 1.0, "name": "tick"}]}
            rep = R.mix(spec, Path(d) / "m.wav", sound="fx")
            self.assertLessEqual(rep["peak_db"], -0.9)
            with wave.open(str(Path(d) / "m.wav")) as w:
                self.assertAlmostEqual(w.getnframes() / w.getframerate(), 3.0, places=2)


class AppWiringTests(unittest.TestCase):
    def test_app_hooks(self):
        src = (ROOT / "app.py").read_text(encoding="utf-8")
        for hook in ("from ui import prepper_host_section as _ph_section", "_ph_section.activate(self)", "_ph_section.cta(self, action)",
                     "_ph_section.sync_cta(self)", "_ph_section.resume_on_open(self)", "_ph_section.deactivate(self, remember=False)",
                     'return "Prepper Host"'):
            self.assertIn(hook, src)

    def test_style_card_and_labels(self):
        from ui import style_registry as RG
        import export_state
        self.assertIn("Prepper Host", RG.STANDALONE)
        self.assertEqual(RG.group_of("Prepper Host"), "Explainers")
        self.assertIn("Prepper Host", RG.EXTRA_CARDS)
        self.assertEqual(export_state.STYLE_LABELS["prepper_host"], "Prepper Host")

    def test_page_module_loads(self):
        from ui import prepper_host_section as S
        self.assertEqual(S.STYLE, "Prepper Host")
        self.assertIn("dale", S.HOSTS.values())

    def test_autorun_job(self):
        from autorun import job as J
        import make_video as MV
        self.assertEqual(J.STYLES["prepper-host"]["fields"]["csv"], "_ph_csv_var")
        self.assertEqual(MV.STYLES["prepper-host"][2], "prepper_host/csv_prompt.txt")
        j = J.make_job("prepper-host", csv=str(SAMPLE))
        self.assertEqual(j["voice"], "")
        with self.assertRaises(J.JobError):
            J.make_job("prepper-host")

    def test_shipped_host_pack(self):
        meta = H.load("dale")
        self.assertTrue(meta["portrait"] and Path(meta["portrait"]).is_file())
        self.assertTrue(meta["set_image"] and Path(meta["set_image"]).is_file())
        self.assertIn("dale", H.names())


class FlowVoiceTests(unittest.TestCase):
    def test_chunks_fit_a_clip(self):
        from prepper_host import flowvoice as fv
        line = "Here's the thing nobody tells you about the first week without power, and it's the reason most families run out early, every single time."
        parts = fv.chunks(line)
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(len(p.split()) <= fv.MAX_WORDS for p in parts))
        self.assertEqual(" ".join(parts).split(), line.split())

    def test_split_rows_keeps_shots_and_marks_host_lines(self):
        from prepper_host import flowvoice as fv
        rows, _ = csvplan.read(str(SAMPLE))
        rows = [r for r in rows if r["shot"] != "thumbnail"]
        spec = _plan(rows)
        rows2 = fv.split_rows(rows, spec)
        self.assertEqual(csvplan.script_of(rows2).split(), csvplan.script_of(rows).split())
        self.assertTrue(any(r.get("say") for r in rows2))
        self.assertTrue(all(r["shot"] in fv.SAY_KINDS for r in rows2 if r.get("say")))
        self.assertTrue(all(r["shot"] for r in rows2))

    def test_build_uses_clip_speech_and_attach_times_it(self):
        from prepper_host import flowvoice as fv
        with tempfile.TemporaryDirectory() as d:
            sr = fv.SR
            clip = Path(d) / "c.wav"   # 1 s quiet, 2 s speech-like tone, 1 s quiet
            t = np.arange(sr * 2) / sr
            y = np.concatenate([np.zeros(sr), 0.3 * np.sin(2 * np.pi * 180 * t), np.zeros(sr)])
            with wave.open(str(clip), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
                w.writeframes((y * 32767).astype("<i2").tobytes())
            a, b = fv.speech_span(y.astype(np.float32))
            self.assertAlmostEqual(a, 0.94, delta=0.1)
            self.assertAlmostEqual(b, 3.12, delta=0.1)
            rows = [{"line": "Water first, then everything else.", "shot": "host", "say": True},
                    {"line": "Beans keep for years.", "shot": "host", "say": True}]
            old = fv.CACHE
            fv.CACHE = Path(d)
            try:
                vo = fv.build(rows, {0: str(clip), 1: str(clip)}, "en-US-AndrewNeural", log=lambda m: None)
            finally:
                fv.CACHE = old
            a2, b2 = fv.speech_span(y.astype(np.float32), tail=0.2, head=0.08)     # clip edges keep soft word starts/ends (2026-12-17)
            self.assertAlmostEqual(vo["duration"], 2 * (b2 - a2 + fv.pv.GAP), delta=0.1)
            self.assertEqual(len(vo["words"]), 9)
            spec = {"shots": [{"t0": 0.0, "t1": 2.0, "kind": "host", "row": 0}, {"t0": vo["said"][1][2], "t1": 4.0, "kind": "split", "row": 1},
                              {"t0": 4.0, "t1": 5.0, "kind": "broll", "row": 1}]}
            fv.attach(spec, rows, vo["said"])
            self.assertEqual(spec["shots"][0]["talk_at"], round(a2, 3))
            self.assertAlmostEqual(spec["shots"][1]["talk_at"], a2, places=2)
            self.assertFalse(spec["shots"][1]["talk_loop"])
            self.assertNotIn("talk", spec["shots"][2])

    def test_page_offers_flow_voice(self):
        from ui import prepper_host_section as S
        self.assertIn("flow", S.TALKING.values())


class BalancedAccountsTests(unittest.TestCase):
    """Owner, 2026-11-23: 14 Flow accounts with ~50 credits each - clips spread so every account spends evenly."""

    def accounts(self, td, jobs):
        import json
        f = Path(td) / "accounts.json"
        f.write_text(json.dumps({"accounts": [{"id": f"id{i}", "label": f"A{i}", "authenticated": True, "videoJobs": j}
                                              for i, j in enumerate(jobs)] + [{"id": "out", "label": "X", "authenticated": False}]}))
        return f

    def test_least_used_first_and_signed_in_only(self):
        import tempfile
        from prepper_host import flow
        with tempfile.TemporaryDirectory() as td:
            f = self.accounts(td, [30, 0, 12, 0, 5, 40])
            ids, shown = flow.balanced_accounts(3, path=f)
            self.assertEqual(ids, ["id1", "id3", "id4"])          # 0, 0, 5 jobs
            ids, _ = flow.balanced_accounts(15, path=f)
            self.assertEqual(len(ids), 5)                          # at most 5 browsers at once for a normal video
            self.assertNotIn("out", flow.balanced_accounts(99, path=f)[0])

    def test_never_more_than_one_accounts_credits(self):
        import tempfile
        from prepper_host import flow
        with tempfile.TemporaryDirectory() as td:
            f = self.accounts(td, [0] * 14)
            ids, _ = flow.balanced_accounts(40, path=f)
            self.assertGreaterEqual(len(ids) * flow.MAX_CLIPS_PER_ACCOUNT, 40)

    def test_no_accounts_file_keeps_the_profile(self):
        from prepper_host import flow
        ids, shown = flow.balanced_accounts(4, fallback=["p1", "p2"], path="/nonexistent/accounts.json")
        self.assertEqual((ids, shown), (["p1", "p2"], []))


class StallWatchdogTests(unittest.TestCase):
    """Owner, 2026-11-23: runs must be smooth - a stuck Flow account ends the wait in minutes, not an hour."""

    def test_idle_accounts_are_the_ones_without_a_clip(self):
        import tempfile
        from prepper_host import flow
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "agent_x" / "account-10-f4f1b6").mkdir(parents=True)
            (Path(td) / "agent_x" / "account-10-f4f1b6" / "001.mp4").write_bytes(b"x")
            (Path(td) / "agent_x" / "account-15-4427b0").mkdir(parents=True)
            self.assertEqual(flow.idle_accounts(td), {"4427b0"})

    def test_a_silent_batch_stops_waiting_and_skips_the_stuck_account(self):
        import tempfile
        from unittest import mock
        from prepper_host import flow

        class Quiet:      # an engine that takes the batch and then never says anything again
            def subscribe(self, cb):
                return lambda: None
            def generate(self, *a, **k):
                pass
            def is_alive(self):
                return True
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "account-15-4427b0").mkdir()
            s = flow.Session(log=lambda m: None)
            s.client = Quiet()
            clock = [1000.0]
            with mock.patch.object(s, "_ensure"), mock.patch.object(s, "_wait_idle"), \
                    mock.patch.object(flow.time, "time", lambda: clock[0]), \
                    mock.patch.object(flow.time, "sleep", lambda sec: clock.__setitem__(0, clock[0] + sec)):
                got, errs = s._run(["p"], ["k"], {"outputDir": td}, ["id"], timeout=3600)
            self.assertEqual(got, {})
            self.assertLess(clock[0] - 1000.0, flow.STALL_SEC + 30)     # gave up after the stall time, not the hour
            self.assertEqual(s._stalled, {"4427b0"})
            ids, _ = flow.balanced_accounts(3, fallback=["x"], skip=s._stalled)
            self.assertFalse(any(i.startswith("4427b0") for i in ids))


if __name__ == "__main__":
    unittest.main()


def test_accounts_without_credits_are_not_picked_for_clips(tmp_path, monkeypatch):
    """A no-credit account makes nothing, so it always looks least used: once Flow says so it is skipped for a day."""
    import json
    import time
    from prepper_host import flow
    accs = tmp_path / "accounts.json"
    accs.write_text(json.dumps({"accounts": [{"id": "aaaa-1", "label": "Broke", "videoJobs": 0},
                                             {"id": "bbbb-2", "label": "Rich", "videoJobs": 30}]}))
    monkeypatch.setattr(flow, "NO_CREDIT_FILE", tmp_path / "no_credit.json")
    run = tmp_path / "run" / "account-1-aaaa"
    run.mkdir(parents=True)
    (run / "ui-agent-diagnostic.log").write_text(json.dumps({"outcome": "out_of_credits"}) + "\n")
    assert flow.out_of_credit_accounts(tmp_path / "run") == {"aaaa"}
    assert flow.balanced_accounts(1, path=accs)[0] == ["aaaa-1"]
    flow.remember_no_credit({"aaaa"})
    assert flow.balanced_accounts(1, path=accs)[0] == ["bbbb-2"]
    assert flow.no_credit_accounts(now=time.time() + 25 * 3600) == set()     # tried again after a day


def test_host_line_is_one_5s_clip_and_the_rest_is_broll():
    """Owner 2026-12-05: every host video like the Hybrid host, ONE 5 s Omni clip per host line (at most 12 words, whole
    sentences while they fit); the rest of a longer line is a b-roll row in his copied voice, never a second clip."""
    from prepper_host import flowvoice as fv
    assert fv.ONE_CLIP == {"seconds": 5, "model": "Omni 1.2 Flash"} and fv.CLIP_WORDS == 12
    line = "Rice keeps for years. Beans keep almost as long. But the oil in your pantry goes bad in months, and nobody checks it."
    rows = [{"line": line, "shot": "host", "chapter": "1", "title": "T", "rows": "", "product": "", "visual": ""}]
    spec = {"shots": [{"row": 0, "kind": "host"}]}
    out = fv.split_rows(rows, spec)
    assert [r.get("say") for r in out] == [True, False]
    assert out[0]["line"] == "Rice keeps for years. Beans keep almost as long." and out[0]["shot"] == "host" and out[0]["chapter"] == "1"
    assert out[1]["shot"] == "broll" and out[1]["line"].startswith("But the oil") and out[1]["chapter"] == ""
    assert " ".join(r["line"] for r in out) == line                 # no word lost or repeated
    long1 = "Here is the single most important thing about storing water for a long emergency at home."
    head, rest = fv.first_clip(long1)
    assert len(head.split()) <= 12 and rest and f"{head} {rest}" == long1
    assert "5 seconds long" in fv.clip_prompt({"name": "dale"}, "Hello.") and "8 seconds" not in fv.clip_prompt({"name": "dale"}, "Hello.")
    old = fv.split_rows(rows, spec, one_clip=False)                 # the old way stays available
    assert all(r["say"] for r in old) and len(old) >= 2


def test_prepper_and_food_files_ask_flow_for_the_5s_clip():
    from pathlib import Path
    for f in ("prepper_host/runner.py", "foodfiles/runner.py"):
        assert "clip=fv.ONE_CLIP" in Path(f).read_text(encoding="utf-8"), f


def test_uploaded_host_picture_with_gender(tmp_path, monkeypatch):
    """Upload host on Prepper Host: the owner's picture becomes the portrait; Woman gives she / a female Flow voice."""
    from PIL import Image
    from prepper_host import host as H, flowvoice as fv
    monkeypatch.setattr(H, "HOSTS", tmp_path / "hosts")
    pic = tmp_path / "me.jpg"
    Image.new("RGB", (40, 60), (200, 150, 120)).save(pic)
    key = H.import_picture(pic, "Sara Khan", who="woman")
    meta = H.load(key)
    assert meta["portrait"] and meta["who"] == "woman" and meta["voice"] == "Aoede" and meta["name"] == "Sara Khan"
    assert "The woman from the reference pictures" in fv.clip_prompt(meta, "Hi.") and "She looks" in fv.clip_prompt(meta, "Hi.")
    man = H.load(H.import_picture(pic, "Sara Khan", who="man"))      # a taken name gets a number
    assert man["name"] == "Sara Khan 2" and man["who"] == "man" and "He looks" in fv.clip_prompt(man, "Hi.")


def test_both_pages_have_upload_and_gender():
    src = (ROOT / "ui" / "prepper_host_section.py").read_text(encoding="utf-8")
    assert '"Upload host"' in src and '["Man", "Woman"]' in src and "gender_var=app._ph_gender_var" in src
    ff = (ROOT / "ui" / "foodfiles_section.py").read_text(encoding="utf-8")
    assert '"Upload host"' in ff and "_ff_gender_var" in ff and "GENDERS" in ff


def test_host_voice_flow_or_my_cloned_voice(tmp_path, monkeypatch):
    """Host voice: Flow's voice copies his clips (as before); a saved cloned voice changes his clips into it and the
    other lines copy that voice; a missing cloned voice falls back to Flow's voice."""
    from prepper_host import flowvoice as fv
    mine = tmp_path / "sample.wav"
    mine.write_bytes(b"x" * 2000)
    monkeypatch.setattr(fv, "voice_sample", lambda meta, clips: "flow_sample.wav")
    monkeypatch.setattr(fv, "my_voice_sample", lambda name: mine if name == "Me" else None)
    monkeypatch.setattr(fv, "in_my_voice", lambda clips, sample, log=print, cancel=None: {k: c + ".mine.mp4" for k, c in clips.items()})
    clips = {0: "a.mp4", 3: "b.mp4"}
    assert fv.host_voice({}, clips, "Flow voice") == (clips, "flow_sample.wav")
    assert fv.host_voice({}, clips, None) == (clips, "flow_sample.wav")
    assert fv.host_voice({}, clips, "Me") == ({0: "a.mp4.mine.mp4", 3: "b.mp4.mine.mp4"}, mine)
    assert fv.host_voice({}, {}, "Me") == ({}, mine)          # no clips yet: the lines are still read in his cloned voice
    said = []
    assert fv.host_voice({}, clips, "Gone", log=said.append) == (clips, "flow_sample.wav") and "not found" in said[0]


def test_host_voice_choice_on_every_host_page(tmp_path):
    for f, var in (("prepper_host_section.py", "_ph_myvoice_var"), ("foodfiles_section.py", "_ff_myvoice_var"),
                   ("skincare_section.py", "_sk_myvoice_var"), ("hybrid_host_section.py", "_hyhost_myvoice_var")):
        src = (ROOT / "ui" / f).read_text(encoding="utf-8")
        assert var in src and "Host voice" in src, f
    for f in ("prepper_host_section.py", "foodfiles_section.py", "skincare_section.py"):
        assert 'my_voice=p.get("myvoice")' in (ROOT / "ui" / f).read_text(encoding="utf-8"), f
    import hybrid_host as hh
    pic = tmp_path / "host.png"
    pic.write_bytes(b"picture")
    a = hh.run_key("Hello there.", {"picture": str(pic), "voice": "Algenib"})
    b = hh.run_key("Hello there.", {"picture": str(pic), "voice": "Algenib", "my_voice": "Me"})
    assert a != b                                              # a new host voice makes the voiceover again


def test_my_voiceover_file_keeps_the_recording_and_swaps_in_converted_clips(tmp_path, monkeypatch):
    """'My voiceover file': every line without a host clip is its own stretch of the owner's recording; host lines use
    his clip changed into that voice."""
    from prepper_host import flowvoice as fv
    monkeypatch.setattr(fv, "CACHE", tmp_path)
    sr = fv.SR
    y = np.concatenate([np.sin(np.linspace(0, 400 * np.pi, sr)) * 0.3, np.zeros(sr // 4),
                        np.sin(np.linspace(0, 300 * np.pi, sr)) * 0.3]).astype(np.float32)
    rec = tmp_path / "vo.wav"
    fv._write(y, rec)
    words = [{"word": "Hello", "start": 0.0, "end": 0.5}, {"word": "there.", "start": 0.5, "end": 1.0},
             {"word": "Good", "start": 1.25, "end": 1.75}, {"word": "bye.", "start": 1.75, "end": 2.25}]
    vo = {"path": str(rec), "duration": len(y) / sr, "words": words}
    rows = [{"line": "Hello there.", "say": True}, {"line": "Good bye.", "say": False}]
    monkeypatch.setattr(fv, "voiceover_sample", lambda path: tmp_path / "s.wav")
    monkeypatch.setattr(fv, "in_my_voice", lambda clips, sample, log=print, cancel=None: {k: c + ".mine" for k, c in clips.items()})
    clips, pieces, sample = fv.with_voiceover_file(rows, {0: "c.mp4"}, vo, log=lambda m: None)
    assert clips == {0: "c.mp4.mine"} and sample == tmp_path / "s.wav"
    assert set(pieces) == {"Hello there.", "Good bye."}
    second = fv._read(pieces["Good bye."])
    # the second line is the recording from just before its first word (0.12 s lead-in, never into "there.") to the end
    assert abs(len(second) / sr - 1.12) < 0.05
    assert fv.my_voice_sample(fv.VOICEOVER_FILE) is None
    said = []
    fv.host_voice({}, {}, fv.VOICEOVER_FILE, log=said.append)
    assert "needs a voiceover file" in said[0]


def test_voiceover_file_option_everywhere():
    from ui import foodfiles_section as ff
    assert "My voiceover file" in ff.my_voice_choices()
    src = (ROOT / "ui" / "hybrid_host_section.py").read_text(encoding="utf-8")
    assert "fv.VOICEOVER_FILE" in src and "voiceover_file=str(cur)" in src
    for f in ("prepper_host/runner.py", "foodfiles/runner.py"):
        assert "file_vo=vo" in (ROOT / f).read_text(encoding="utf-8"), f


def test_voice_clone_installs_itself_when_missing(monkeypatch):
    """A user who never set up Chatterbox: the host voice installs it at Generate instead of giving up."""
    from prepper_host import flowvoice as fv

    class CB:
        installed = False

        def is_ready(self):
            return self.installed

        def ensure_env(self, say=None):
            self.installed = True
            return True

        def setup_log(self):
            return "setup.log"
    cb = CB()
    monkeypatch.setattr(fv, "_clone_engine", lambda: (cb, None))
    monkeypatch.setattr(fv, "_CLONE_OK", False)
    said = []
    assert fv.clone_ready(said.append) is cb and cb.installed and "installing it now" in said[0]
    cb2 = CB()
    cb2.ensure_env = lambda say=None: False
    monkeypatch.setattr(fv, "_clone_engine", lambda: (cb2, None))
    monkeypatch.setattr(fv, "_CLONE_OK", False)
    import pytest
    with pytest.raises(RuntimeError, match="could not be installed"):
        fv.clone_ready(lambda m: None)


class HostLineOnlyTests(unittest.TestCase):
    """Owner 2026-12-07: the host repeated the narration said just before his clip -> only his own line is used."""

    def test_words_before_his_line_are_cut(self):
        from prepper_host import flowvoice as fv
        heard = [["and", 0.1, 0.3], ["that", 0.3, 0.5], ["was", 0.5, 0.7], ["the", 0.7, 0.8], ["end", 0.8, 1.1],
                 ["but", 1.4, 1.6], ["nobody", 1.6, 2.0], ["knew", 2.0, 2.3], ["why", 2.3, 2.7]]
        a, b, floor, ceil = fv.match_line(heard, "But nobody knew why.")
        self.assertEqual((a, b, floor, ceil), (1.4, 2.7, 1.1, None))

    def test_clean_clip_is_untouched(self):
        from prepper_host import flowvoice as fv
        heard = [["but", 0.4, 0.6], ["nobody", 0.6, 1.0], ["knew", 1.0, 1.3], ["why", 1.3, 1.7]]
        self.assertEqual(fv.match_line(heard, "But nobody knew why."), (0.4, 1.7, 0.0, None))

    def test_unheard_line_gives_none(self):
        from prepper_host import flowvoice as fv
        self.assertIsNone(fv.match_line([["hello", 0.1, 0.4]], "But nobody knew why."))


def test_no_host_stills_turns_clipless_host_shots_into_pictures(tmp_path):
    """Owner: never a still of the host. A host shot without a talking clip shows a picture of its line instead."""
    from prepper_host import runner
    clip = tmp_path / "talk_1.mp4"
    clip.write_bytes(b"x")
    spec = {"rows": [{"line": "I keep forty gallons of water in my garage."}, {"line": "Rice lasts for years."}],
            "pictures": {},
            "shots": [{"kind": "host", "row": 0, "pic": None, "t0": 0, "t1": 3, "namebar": True},
                      {"kind": "split", "row": 1, "pic": None, "t0": 3, "t1": 6, "talk": str(clip)}]}
    assert runner.no_host_stills(spec, {"name": "Dale"}) == 1
    a, b = spec["shots"]
    assert a["kind"] == "broll" and a["pic"] and "namebar" not in a
    assert "{host}" not in spec["pictures"][a["pic"]]["prompt"] and not spec["pictures"][a["pic"]]["host"]
    assert b["kind"] == "split" and b["pic"]      # keeps his clip, and a picture for after the clip ends


def test_no_still_host_choice_on_the_page():
    from ui import prepper_host_section as ph
    assert False not in ph.TALKING.values()
    assert next(iter(ph.TALKING.values())) == "flow"


def _row(line, shot=""):
    return {"line": line, "shot": shot, "visual": "", "product": "", "title": "", "rows": "", "chapter": "", "n": 0}


def test_csv_hosts_only_where_the_csv_says():
    """Owner 2026-12-17: the CSV had two host rows and the video showed the host four times."""
    long = " ".join(["word"] * 60)
    rows = [_row("Hello there friends, welcome back to the cabin today.", "host")] + [_row(f"Line number {i} about the cold window glass.") for i in range(8)] \
        + [_row(long, "host"), _row("That is all for today, stay warm out there.")]
    spec = _plan(rows)
    hosty = [s for s in spec["shots"] if s["kind"] in director.HOSTY]
    assert sorted({s["row"] for s in hosty}) == [0, 9]
    assert len(hosty) == 2      # the long host row's later pieces are pictures, not a pip of him


def test_script_without_host_rows_keeps_the_host_rhythm():
    rows = [_row(f"Line number {i} about the cold window glass and the heat.") for i in range(10)]
    assert any(s["kind"] in director.HOSTY for s in _plan(rows)["shots"])


def test_clip_fault_cut_repeat_and_ok(monkeypatch):
    from prepper_host import flowvoice as fv
    line = "Seal the window with plastic and tape tonight"
    toks = [fv._tokn(w) for w in line.split()]
    ok = [[t, 0.3 * i, 0.3 * i + 0.25] for i, t in enumerate(toks)]
    assert fv.clip_fault("x.mp4", line, words=ok, length=5.0) == ""
    assert fv.clip_fault("x.mp4", line, words=ok[:4], length=5.0) == "cut"
    twice = ok + [[t, 3 + 0.2 * i, 3 + 0.2 * i + 0.15] for i, t in enumerate(toks)]
    assert fv.clip_fault("x.mp4", line, words=twice, length=5.0) in ("repeat", "")
    other = [[t, 0.3 * i, 0.3 * i + 0.25] for i, t in enumerate("buy more canned beans at the store now".split())]
    assert fv.clip_fault("x.mp4", line, words=other, length=5.0) == "cut"


def test_water_whoosh_is_out_of_the_library():
    import smart_editing
    assert "whoosh_004" in smart_editing.EXCLUDED_SFX_IDS
    assert not (ROOT / "assets" / "bundled-sfx" / "whoosh" / "whoosh_004.opus").exists()
    for f in ("prepper_host/render.py", "foodfiles/look.py", "home_countdown/render.py", "senior_trivia/render.py"):
        assert "whoosh_004" not in (ROOT / f).read_text()
        assert (ROOT / "assets" / "bundled-sfx" / "whoosh" / "whoosh_01.opus").exists()
