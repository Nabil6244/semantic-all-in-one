"""War library from DVIDS (cinematic_explainer/war/dvids.py): pure parts only, no network."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from cinematic_explainer.war import dvids as DV


def test_fits_needs_names_and_words():
    r = {"title": "British Army Challenger 2 tanks live fire in Estonia", "keywords": "eFP, armour", "description": ""}
    assert DV.fits("Challenger 2 tank", r)
    assert not DV.fits("Challenger 3 tank", r)              # a number in the query is a name: '3' is not in the result
    assert not DV.fits("Leopard tank", r)
    assert DV.fits("tank live fire", r)


def test_russian_side_never_searched():
    for q in ("Russian T-90 tank", "Su-34 bomber", "Kremlin", "Iskander launch", "Shahed drone"):
        assert DV.russian_side(q), q
    for q in ("Challenger 2 tank", "HIMARS", "M777 howitzer", "Ukrainian soldiers trench"):
        assert not DV.russian_side(q), q


def test_subject_name_survives_library_subject_of():
    from cinematic_explainer.war import library as L
    s = DV.subject_for("Challenger 2 tank")
    assert s == "challenger_2_tank"
    assert DV.subject_for("Challenger 2") == "challenger_2_x"
    assert L._subject_of(DV.subject_for("Challenger 2") + "_01") == "challenger_2_x"


def test_best_file_prefers_1080_under_limit():
    files = [{"src": "a-720.mp4", "height": 720, "width": 1280, "size": 5e7, "bitrate": 3000},
             {"src": "a-1080.mp4", "height": 1080, "width": 1920, "size": 2e8, "bitrate": 8000},
             {"src": "a-master.mp4", "height": 2160, "width": 3840, "size": 2e9, "bitrate": 40000},
             {"src": "a-low.mp4", "height": 406, "width": 720, "size": 1e7, "bitrate": 800}]
    assert DV.best_file(files)["src"] == "a-1080.mp4"
    assert DV.best_file(files[3:]) is None


def test_shots_skip_slate_trim_and_spread():
    cuts = [5.0, 9.0, 10.0, 30.0] + [30.0 + 5 * k for k in range(1, 20)]
    sp = DV.shots(cuts, 130.0, start=2.0, most=6)
    assert len(sp) == 6
    assert sp[0][0] >= 2.2                                    # slate before time_start skipped
    assert all(DV.SHOT_MIN_S - 0.4 <= b - a <= DV.SHOT_MAX_S + 1e-6 for a, b in sp)
    assert sp[-1][1] > 60                                     # spread over the package, not the first minute only
    long = DV.shots([], 60.0)
    assert len(long) == 1 and long[0][1] - long[0][0] == DV.SHOT_MAX_S


def test_gap_queries_from_index():
    with tempfile.TemporaryDirectory() as d:
        lib = Path(d)
        clips = [{"subject": "artillery", "words": "artillery howitzer firing", "ai_generated": False}] * 2 + \
                [{"subject": "ai_tanks", "words": "tanks", "ai_generated": True}] + \
                [{"subject": "russian_soldiers", "words": "Russian soldiers", "ai_generated": False}] + \
                [{"subject": "deep", "words": "deep", "ai_generated": False}] * 9
        (lib / "index.json").write_text(json.dumps({"clips": clips}), encoding="utf-8")
        q = dict((s, w) for w, s in DV.gap_queries(lib, target=8))
        assert q["artillery"] == "artillery howitzer firing" and "tanks" in q
        assert "russian_soldiers" not in q and "deep" not in q
        assert "challenger_2_tank" in q                       # the weapons list is always asked for


def test_live_fill_without_key_changes_nothing(monkeypatch):
    monkeypatch.setattr(DV, "api_key", lambda settings=None: "")
    with tempfile.TemporaryDirectory() as d:
        assert DV.live_fill(["Challenger 2 tank"], Path(d), {"war_dvids_live": 4}) == 0
        assert not (Path(d) / "index.json").exists()
    monkeypatch.setattr(DV, "api_key", lambda settings=None: "key")
    assert DV.live_fill(["Russian T-90 tank"], Path("/nonexistent"), {"war_dvids_live": 4}) == 0
    assert DV.live_fill(["HIMARS"], Path("/nonexistent"), {"war_dvids_live": 0}) == 0


def test_library_asks_dvids_for_missing_then_thin_searches(monkeypatch):
    from cinematic_explainer.war import library as L
    asked = {}

    def fake_fill(queries, lib, settings=None, log=None, videos=2):
        asked["q"] = list(queries)
        return 0
    monkeypatch.setattr(DV, "api_key", lambda settings=None: "key")
    monkeypatch.setattr(DV, "live_fill", fake_fill)
    R = lambda no, p: type("R", (), {"scene_number": no, "prompt": p, "asset_type": "stock_video"})()
    clips = [{"file": "tank/tank_001.mp4", "subject": "tank", "words": "tank driving field", "url": "https://www.youtube.com/watch?v=aaaaaaaaaaa"},
             {"file": "refinery/r_001.mp4", "subject": "refinery", "words": "refinery fire smoke", "url": "https://x/1"},
             {"file": "refinery/r_002.mp4", "subject": "refinery", "words": "refinery fire smoke", "url": "https://x/2"}]
    rows = [R("1", "tank driving field"), R("2", "tank driving field"), R("3", "tank driving field"),
            R("4", "refinery fire smoke"), R("5", "refinery fire smoke"), R("6", "HIMARS launcher firing")]
    L._dvids_first(rows, clips, {}, Path("/nonexistent"), {"war_dvids_live": 15}, lambda m: None)
    assert asked["q"] == ["HIMARS launcher firing", "tank driving field"]     # missing first, then 3 rows on 1 source; refinery has 2 for 2
    asked.clear()
    L._dvids_first(rows, clips, {}, Path("/nonexistent"), None, lambda m: None)
    assert not asked                                                           # no settings: offline


def test_names_must_be_in_the_title():
    # 2026-12-04 live test: descriptions name other weapons
    assert not DV.fits("HIMARS launcher firing", {"title": "JMTG-U Ukrainian BM-21 Rocket Launcher B-Roll", "description": "like HIMARS"})
    assert not DV.fits("Leopard 2 tank", {"title": "Nordic Tank Challenge Live Fire", "keywords": "Leopard 2"})
    assert DV.fits("Leopard 2 tank", {"title": "Ukrainian troops train in Poland to master Allied Leopard 2 tanks"})


def test_proxy_is_the_smallest_rendition():
    files = [{"src": "a.mp4", "size": 400}, {"src": "b.mp4", "size": 20}, {"src": "c.m3u8", "size": 1}]
    assert DV.proxy_file(files)["src"] == "b.mp4"
