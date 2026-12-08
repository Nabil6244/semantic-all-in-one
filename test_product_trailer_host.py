"""Product Trailer Review host (product_trailer/host.py): which lines he says, and his clips cut into the review's shots."""

from product_trailer import host as ph

SCRIPT = """# Galaxy S27 review
This is the phone everyone has been waiting for. Let me tell you why.
[intro: Galaxy S27]
The screen is brighter than last year.
[bars: Brightness | S27=3000 | S26=2600]
It hits three thousand nits outdoors.
## Camera
The main camera is all new. It shoots sharper photos at night.
The zoom goes to ten times without losing detail.
## Battery
The battery lasts a full day and more. Charging is faster too.
So should you buy it? If your phone is three years old, yes."""


def test_spoken_script_drops_directives_and_title():
    s = ph.spoken_script(SCRIPT)
    assert "[" not in s and "Galaxy S27 review" not in s
    assert "## Camera" in s and "It hits three thousand nits outdoors." in s


def test_host_lines_opening_chapters_and_verdict():
    import hybrid_host as hh
    spoken = ph.spoken_script(SCRIPT)
    said = ph.host_lines(spoken)
    assert isinstance(said, hh.Said)
    assert said[0] == "This is the phone everyone has been waiting for."
    rows = hh.script_rows(spoken, said)
    on = [r["line"] for r in rows if r["say"]]
    assert all(len(r["line"].split()) <= 18 for r in rows if r["say"])
    groups = {r["group"] for r in rows if r["say"]}
    assert len(groups) >= 1


def test_host_lines_long_script_without_chapters_spreads_out():
    sent = "The phone does one more useful thing every single day for its owner here."     # 14 words
    spoken = " ".join([sent.replace("thing", f"thing {i}") for i in range(80)])          # ~1,200 words, no chapters
    said = ph.host_lines(spoken)
    assert 4 <= len(said) <= 8
    import hybrid_host as hh
    sents = [s for s, _ in hh._split_script(spoken, hh.Said())]
    idx = [i for i in (sents.index(x) for x in said) if i != 1]        # the hook's second sentence is the same appearance
    words = [sum(len(s.split()) for s in sents[:i]) for i in idx]
    assert all(b - a >= ph.MIN_GAP_WORDS for a, b in zip(words, words[1:]))


def test_host_lines_with_chapters_far_apart():
    filler = " ".join(f"Point number {i} about this phone is worth a short sentence." for i in range(12))   # ~120 words
    spoken = f"Hook line here.\n{filler}\n## Camera\nCamera opens here.\n{filler}\n## Verdict\nVerdict opens here.\n{filler}\nBuy it."
    said = ph.host_lines(spoken)
    assert said[0] == "Hook line here."
    assert "Camera opens here." in said and "Verdict opens here." in said and "Buy it." in said


def _spec():
    shots = [{"id": "s01", "start": 0.0, "end": 4.0, "kind": "product"},
             {"id": "s02", "start": 4.0, "end": 10.0, "kind": "plate"},
             {"id": "s03", "start": 10.0, "end": 12.0, "kind": "product"},
             {"id": "s04", "start": 12.0, "end": 20.0, "kind": "video", "file": "footage_001.mp4"},
             {"id": "s05", "start": 20.0, "end": 24.0, "kind": "black"}]
    layers = [{"type": "pt_bars", "start": 1.0, "end": 3.9},
              {"type": "tm_title", "line1": "CHAPTER 2", "line2": "Camera", "start": 10.1, "end": 11.95},
              {"type": "pt_stat", "start": 12.5, "end": 19.0},
              {"type": "pt_subtitle", "chunks": []},
              {"type": "pt_card", "lines": ["x"], "start": 20.2, "end": 24.0}]
    return {"duration": 24.0, "shots": shots, "layers": layers, "product_trailer": {}}


def test_apply_puts_host_over_opening_and_after_chapter_card(tmp_path):
    made = []
    info = {"key": "k", "groups": [{"t0": 0.0, "pieces": [["a.mp4", 0.2, 3.0]], "text": "hook"},
                                   {"t0": 10.0, "pieces": [["b.mp4", 0.1, 2.5], ["c.mp4", 0.0, 2.0]], "text": "camera"},
                                   {"t0": 19.9, "pieces": [["d.mp4", 0.0, 9.0]], "text": "verdict"}]}
    spec = _spec()
    notes = ph.apply(spec, info, tmp_path, make_clip=lambda p, lead, tail, out: made.append((p, out.name)))
    hosts = [s for s in spec["shots"] if s["id"].endswith("_host")]
    assert [(s["start"], s["end"]) for s in hosts] == [(0.0, 2.95), (12.0, 14.45)]   # (ends a frame inside his clip)          # verdict too short before the end card
    assert made[1][0] == [["b.mp4", 2.1, 0.5], ["c.mp4", 0.0, 2.0]]                       # in after the 2 s chapter card, lips in sync
    by = {s["id"]: s for s in spec["shots"]}
    assert by["s01"]["start"] == 2.95 and by["s03"]["end"] == 12.0 and by["s04"]["start"] == 14.45
    assert any(L["type"] == "tm_title" for L in spec["layers"])                          # the chapter card keeps its read
    assert not any(L["type"] == "pt_bars" for L in spec["layers"])                       # nothing on his face
    assert next(L for L in spec["layers"] if L["type"] == "pt_stat")["start"] == 14.45
    assert any(L["type"] == "pt_subtitle" for L in spec["layers"])
    starts = sorted((s["start"], s["end"]) for s in spec["shots"])
    assert all(abs(a[1] - b[0]) < 1e-6 for a, b in zip(starts, starts[1:]))             # no gaps, no overlaps
    assert spec["product_trailer"]["host"] == 2 and len(notes) == 3


def test_apply_again_starts_clean(tmp_path):
    info = {"key": "k", "groups": [{"t0": 0.0, "pieces": [["a.mp4", 0.0, 3.0]], "text": "hook"}]}
    spec = _spec()
    ph.apply(spec, info, tmp_path, make_clip=lambda *a: None)
    ph.apply(spec, info, tmp_path, make_clip=lambda *a: None)
    assert len([s for s in spec["shots"] if s["id"].endswith("_host")]) == 1


def test_no_groups_changes_nothing(tmp_path):
    spec = _spec()
    before = repr(spec)
    assert ph.apply(spec, {"groups": []}, tmp_path) == []
    assert repr(spec) == before


def test_host_on_the_stage_talks_from_the_bottom_left_square():
    from product_trailer import host as ph
    stage = {"type": "pt_screen", "layout": "stage", "start": 10.0, "end": 60.0, "ui": {"skin": "ios", "pages": [], "script": []}}
    card = {"type": "pt_evidence", "start": 20.0, "end": 25.0, "beats": [{"text": "x"}]}
    tag = {"type": "pt_tag", "text": "General", "start": 15.0, "end": 40.0, "top": True}
    spec = {"duration": 70.0, "shots": [{"id": "p1", "start": 0.0, "end": 70.0, "kind": "plate"}], "layers": [stage, card, tag]}
    info = {"key": "k", "groups": [{"t0": 20.0, "pieces": [["a.mp4", 0.0, 4.0]], "text": "Tap General."}]}
    notes = ph.apply(spec, info, "/tmp/ph_test_media", make_clip=lambda *a: None)
    host = next(s for s in spec["shots"] if s["id"].endswith(ph.HOST_TAG))
    assert host["frame_side"] == "stage_bubble", notes
    assert stage["bubble_at"] == [[10.0, 13.95]]
    assert card in spec["layers"] and tag in spec["layers"]       # the cards and the tag stay beside him
