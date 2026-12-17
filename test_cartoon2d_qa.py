"""cartoon2d fixes from the owner's frame-by-frame audit of "Potty Training & Good Habits" (2026-12-16): full-frame scene
mount, strict scene / background checks, swing pendulum + rider hand-over, YouTube chapters, pre-export QA checks,
Dot's stray limb pixels and dark sleeve seam."""
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

C2D = Path(__file__).resolve().parent / "cartoon2d"
sys.path.insert(0, str(C2D))

import chapters  # noqa: E402
import qa  # noqa: E402
import rides  # noqa: E402
import scene_guard  # noqa: E402


# ------------------------------------------------------------------ chapters
def test_chapters_mmss_first_at_zero_and_ten_seconds_apart():
    tl = {"total": 300, "lines": [{"start": 0.6, "chapter": "Big Kid Day"}, {"start": 26.0, "chapter": "Bath-\nroom!"},
                                  {"start": 31.0, "chapter": "Too close"}, {"start": 64.0, "chapter": "Wash song"},
                                  {"start": 125.0, "chapter": "Break- fast!"}]}
    rows = chapters.from_timeline(tl)
    assert rows[0] == (0.0, "Big Kid Day")
    assert all(b[0] - a[0] >= 10 for a, b in zip(rows, rows[1:]))
    assert "Breakfast!" in [n for _, n in rows]
    txt = chapters.text(rows)
    assert txt.splitlines()[0] == "00:00 Big Kid Day" and "01:04 Wash song" in txt


def test_chapters_with_hook_lead():
    tl = {"total": 300, "lines": [{"start": 0.0, "chapter": "A"}, {"start": 60, "chapter": "B"}]}
    rows = chapters.from_timeline(tl, 12.0, lead="Coming up!")
    assert [n for _, n in rows] == ["Coming up!", "A", "B"] and rows[1][0] == 12.0


# ------------------------------------------------------------------ swing
def test_swing_ropes_hang_parallel_from_fixed_bar_pivots():
    r = {"t0": 0.0, "t1": 20.0}
    for t in (0.3, 1.7, 2.9, 5.0):
        P, L, th, seat = rides.swing_geo(1000.0, 1300.0, 500.0, t, r)
        ends = rides.rope_ends(P, L, th, 500.0)
        for (x0, y0), (x1, y1) in ends:
            assert y0 == P[1]                                       # pivots stay on the crossbar
            assert math.isclose(x1, x0 + L * math.sin(th)) and math.isclose(y1, y0 + L * math.cos(th))
        assert math.isclose(ends[0][1][1], ends[1][1][1])           # the seat stays level
        assert math.isclose((ends[0][1][0] + ends[1][1][0]) / 2, seat[0])


def test_turn_on_someone_elses_swing_ends_their_ride():
    ev = {"ride": []}
    lines = [{"start": 0.0}, {"start": 5.0}, {"start": 10.0}, {"start": 15.0}, {"start": 20.0}]
    rides.plan_line(ev, {"type": "swing", "who": "rosie", "lines": 4}, lines, 0, 30.0)
    rides.plan_line(ev, {"type": "swing", "who": "tobi", "frame": "rosie"}, lines, 2, 30.0)
    rosie, tobi = ev["ride"]
    assert tobi["frame"] == "rosie" and rosie["t1"] <= tobi["t0"]    # never two riders on one seat


# ------------------------------------------------------------------ scene guard
def _story(tmp, bg_name, set_=None, words="Park\nBathroom!"):
    bg = tmp / bg_name
    Image.new("RGB", (16, 9)).save(bg)
    rel = str(bg)
    st = {"places": {"parkloo": {"background": rel, **({"set": set_} if set_ else {})}}, "start_place": "parkloo"}
    tl = {"lines": [{"start": 1.0, "end": 3.0, "who": "molly", "text": "The park bathroom.", "place": "parkloo",
                     "title": words}]}
    return st, tl


def test_bathroom_scene_on_a_park_background_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(scene_guard, "MANIFEST", tmp_path / "tags.json")
    (tmp_path / "tags.json").write_text(json.dumps({"park_cottage.png": {"tags": ["park", "outdoor"], "anchors": {}}}))
    st, tl = _story(tmp_path, "park_cottage.png")
    ps = scene_guard.problems(st, tl)
    assert any("is a bathroom but" in p for p in ps) and any("no toilet" in p for p in ps)


def test_bathroom_with_bathroom_background_and_toilet_passes(tmp_path, monkeypatch):
    monkeypatch.setattr(scene_guard, "MANIFEST", tmp_path / "tags.json")
    (tmp_path / "tags.json").write_text(json.dumps({"loo.png": {"tags": ["bathroom"], "anchors": {}}}))
    st, tl = _story(tmp_path, "loo.png", set_=[{"pic": "find5_bigtoilet", "x": 0.8, "y": 0.8, "size": 0.3}])
    assert scene_guard.problems(st, tl) == []


def test_missing_unmapped_and_shared_backgrounds_fail(tmp_path, monkeypatch):
    monkeypatch.setattr(scene_guard, "MANIFEST", tmp_path / "tags.json")
    Image.new("RGB", (4, 4)).save(tmp_path / "xyz.png")
    st = {"places": {"a": {"background": str(tmp_path / "xyz.png")}, "b": {"background": str(tmp_path / "xyz.png")},
                     "c": {"background": str(tmp_path / "gone.png")}}}
    ps = scene_guard.problems(st, {"lines": []})
    assert any("missing" in p for p in ps) and any("same background" in p for p in ps) and any("unmapped" in p for p in ps)


def test_item_must_sit_on_the_named_landmark_and_rider_follows_the_script(tmp_path, monkeypatch):
    monkeypatch.setattr(scene_guard, "MANIFEST", tmp_path / "tags.json")
    (tmp_path / "tags.json").write_text(json.dumps({"kitchen1.png": {"tags": ["kitchen"], "anchors": {"fridge_top": [0.3, 0.2]}}}))
    Image.new("RGB", (4, 4)).save(tmp_path / "kitchen1.png")
    st = {"places": {"kitchen": {"background": str(tmp_path / "kitchen1.png")}}, "start_place": "kitchen"}
    tl = {"lines": [{"start": 1, "end": 2, "who": "nia", "text": "The star is on top of the fridge!", "place": "kitchen",
                     "find": {"pic": "goldstar", "x": 0.5, "y": 0.66}},
                    {"start": 5, "end": 6, "who": "tobi", "text": "I swung up high and grabbed it!"}]}
    ps = scene_guard.problems(st, tl)
    assert any("must sit on the fridge" in p for p in ps) and any("never rides the swing" in p for p in ps)
    tl["lines"][0]["find"]["anchor"] = "fridge_top"
    tl["lines"].insert(1, {"start": 3, "end": 4, "who": "tobi", "text": "Wheee", "game": {"type": "swing", "who": "tobi"}})
    assert scene_guard.problems(st, tl) == []


def test_title_promise_must_land_early(tmp_path, monkeypatch):
    monkeypatch.setattr(scene_guard, "MANIFEST", tmp_path / "tags.json")
    st, tl = _story(tmp_path, "loo_bathroom.png", set_=[{"pic": "find5_potty", "x": 0.5, "y": 0.8, "size": 0.2}])
    tl["lines"][0]["start"] = 600.0
    st["promise"] = {"kind": "bathroom", "song": True, "within": 90}
    ps = scene_guard.problems(st, tl)
    assert any("bathroom scene" in p for p in ps) and any("first real song" in p for p in ps)


# ------------------------------------------------------------------ QA checks
def test_black_frames_and_layered_song_voices_are_caught():
    assert qa.black_problem(np.zeros((108, 192), np.uint8)) == "solid black frame"
    half = np.full((108, 192), 160, np.uint8)
    half[:, :80] = 0
    assert "black" in qa.black_problem(half)
    assert qa.black_problem(np.full((108, 192), 150, np.uint8)) is None
    tl = {"lines": [{"start": 10, "end": 20, "text": "Hello hello", "chant": True, "wavs": ["a", "b", "c"]},
                    {"start": 15, "end": 18, "text": "talking over", "wavs": ["d"]}]}
    msgs = [m for _, m in qa.voice_problems(tl)]
    assert any("layers 3 TTS voices" in m for m in msgs) and any("speaks over" in m for m in msgs)


# ------------------------------------------------------------------ renderer: mount + rig tidy
def test_scene_always_mounts_at_full_frame():
    import render as R
    for cx, cy, w in ((-900, 300, 9000), (5000, 2000, 1200), (1280, 720, 300)):
        x0, y0, ww, _ = R.mount(cx, cy, w, "group")
        hh = ww * R.OUT_H / R.OUT_W
        assert ww <= R.WORLD_W and x0 >= 0 and y0 >= 0 and x0 + ww <= R.WORLD_W + 1e-6 and y0 + hh <= R.WORLD_H + 1e-6


def test_stray_limb_islands_trimmed_and_no_dark_sleeve():
    import render as R
    a = np.zeros((100, 100, 4), np.uint8)
    a[10:90, 10:60] = (190, 126, 240, 255)                 # the body
    a[92:98, 80:86] = (190, 126, 240, 255)                 # a stray arm tip
    out = np.array(R.trim_islands(Image.fromarray(a, "RGBA")))
    assert out[95, 83, 3] == 0 and out[50, 30, 3] == 255
    rig = {"line": [40, 11, 5], "arms": {"sr": {"sleeve": [66, 24, 15], "skin": [190, 127, 241], "sw": 0, "uw": 68, "fw": 101}}}
    R.tidy_arms(rig)
    assert rig["arms"]["sr"]["sleeve"] == [190, 127, 241] and rig["arms"]["sr"]["sw"] > 0
