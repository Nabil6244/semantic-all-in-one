"""Hybrid Map's optional host (hybrid/host.py): which lines he says, and how his beats go into the plan."""
import subprocess

import pytest

import hybrid_host as host
from hybrid.plan import Beat, Clip, HybridPlan, Layer


def _script(n_sent=120):
    return " ".join(f"Sentence number {i} is about a river town and its old stone bridge." for i in range(n_sent))


def test_opening_is_host_and_capped():
    rows = host.script_rows(_script(10))
    say = [r for r in rows if r["say"]]
    assert rows[0]["say"] and rows[0]["group"] == 0
    assert sum(len(r["line"].split()) for r in say) <= host.HOST_MAX_WORDS
    assert not rows[-1]["say"]
    # every spoken word is kept, in order
    assert " ".join(r["line"] for r in rows).split() == host.script_text(_script(10)).split()


def test_chapters_by_length_without_headings():
    rows = host.script_rows(_script(150))       # 1,800 words -> opening + two chapter starts
    groups = {r["group"] for r in rows if r["say"]}
    assert groups == {0, 1, 2}


def test_headings_start_chapters_and_are_not_spoken():
    s = "Chapter 1: The river\nThe town grew by the river. It had a mill.\n\nChapter 2: The bridge\nThen came the bridge. It took ten years."
    rows = host.script_rows(s)
    # one clip per appearance (owner, 2026-12-03): short sentences that fit share that clip
    assert [(r["line"], r["group"]) for r in rows if r["say"]] == [
        ("The town grew by the river. It had a mill.", 0), ("Then came the bridge. It took ten years.", 1)]
    assert "Chapter" not in " ".join(r["line"] for r in rows)


def test_long_first_sentence_still_host_at_most_three_clips():
    long = " ".join(["word"] * 70) + "."
    rows = host.script_rows(long + " Short one.")
    assert 1 <= sum(r["say"] for r in rows) <= 3
    assert " ".join(r["line"] for r in rows).split() == (long + " Short one.").split()


def test_setup_copies_picture(tmp_path):
    pic = tmp_path / "me.png"
    pic.write_bytes(b"png")
    st = tmp_path / "state"
    got = host.save_setup(st, picture=str(pic), voice="Kore")
    assert host.enabled(got) and got["voice"] == "Kore" and host.voice_who("Kore") == "woman"
    pic.unlink()
    assert host.enabled(host.load_setup(st))
    assert not host.enabled(host.save_setup(st, clear=True))


def _plan():
    beats = [Beat("b1", "map", 0.0, 10.0, layers=[Layer("l1", "caption", 2.0, text="x"), Layer("l2", "caption", 7.0, text="y")]),
             Beat("b2", "footage", 10.0, 20.0, clips=[Clip("stock_video:bridge")]),
             Beat("b3", "map", 20.0, 40.0)]
    return HybridPlan(duration=40.0, beats=beats)


@pytest.fixture
def fake_mp4(monkeypatch):
    monkeypatch.setattr(host, "_host_mp4", lambda pieces, lead, tail, out: out)


def test_apply_opening_cuts_first_beat(tmp_path, fake_mp4):
    plan = _plan()
    info = {"key": "k", "groups": [{"t0": 0.0, "pieces": [["c.mp4", 0.2, 5.0]], "text": "hello"}]}
    host.apply(plan, info, tmp_path)
    ids = [b.id for b in plan.beats]
    assert ids[0] == "h1_host" and plan.beats[0].start == 0.0 and plan.beats[0].end == 5.0
    b1 = plan.beats[1]
    assert b1.id == "b1" and b1.start == 5.0 and all(l.t >= 5.0 for l in b1.layers)


def test_apply_splits_a_spanning_beat(tmp_path, fake_mp4):
    plan = _plan()
    info = {"key": "k", "groups": [{"t0": 25.0, "pieces": [["c.mp4", 0.0, 4.0], ["d.mp4", 0.1, 4.0]], "text": "chapter"}]}
    host.apply(plan, info, tmp_path)
    ids = [b.id for b in plan.beats]
    assert ids == ["b1", "b2", "b3", "h1_host", "b3b"]
    assert plan.beats[2].end == 25.0 and plan.beats[3].end == 33.0 and plan.beats[4].start == 33.0
    # timeline stays continuous
    for a, b in zip(plan.beats, plan.beats[1:]):
        assert abs(a.end - b.start) < 1e-6


def test_apply_sliver_goes_to_neighbour(tmp_path, fake_mp4):
    plan = _plan()
    info = {"key": "k", "groups": [{"t0": 10.5, "pieces": [["c.mp4", 0.0, 9.0]], "text": "x"}]}
    host.apply(plan, info, tmp_path)
    assert "b2" not in [b.id for b in plan.beats]          # 0.5 s before and after the host: slivers, gone
    h = next(b for b in plan.beats if b.id == "h1_host")
    assert h.start == 10.5 and h.end == 19.5
    for a, b in zip(plan.beats, plan.beats[1:]):
        assert abs(a.end - b.start) < 1e-6


def test_apply_twice_is_the_same(tmp_path, fake_mp4):
    plan = _plan()
    info = {"key": "k", "groups": [{"t0": 0.0, "pieces": [["c.mp4", 0.0, 5.0]], "text": "x"}]}
    host.apply(plan, info, tmp_path)
    first = [(b.id, b.start, b.end) for b in plan.beats]
    host.apply(plan, info, tmp_path)
    assert [(b.id, b.start, b.end) for b in plan.beats] == first
    assert sum(b.id.endswith("_host") for b in plan.beats) == 1


def test_host_mp4_lands_on_time(tmp_path):
    src = tmp_path / "src.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=24:duration=6", "-pix_fmt", "yuv420p", str(src)],
                   check=True)
    out = host._host_mp4([[str(src), 1.0, 2.0], [str(src), 0.5, 1.5]], 0.25, 0.35, tmp_path / "h.mp4")
    d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                             capture_output=True, text=True, check=True).stdout)
    assert abs(d - (0.25 + 2.0 + 1.5 + 0.35)) < 0.1


def test_beat_beside_host_fits_its_camera(tmp_path, fake_mp4):
    from hybrid.plan import CameraStep, validate_plan
    beats = [Beat("b1", "map", 0.0, 10.0, camera=[CameraStep("start", place="Wales", frame="country"), CameraStep("push_in", t=4.0, dur=6.0)]),
             Beat("b2", "map", 10.0, 20.0), Beat("b3", "map", 20.0, 30.0)]
    plan = HybridPlan(duration=30.0, beats=beats)
    host.apply(plan, {"key": "k", "groups": [{"t0": 10.0, "pieces": [["c.mp4", 0.0, 10.0]], "text": "x"}]}, tmp_path)
    assert [b.id for b in plan.beats] == ["b1", "h1_host", "b3"]
    push = plan.beats[0].camera[-1]
    assert push.t + push.dur <= 10.0 - 0.3 + 1e-6
    assert not [m for m in validate_plan(plan) if "camera" in m]


def test_parts_in_the_beat_csv_mark_chapters():
    csv_text = ("beat,row,vo_anchor,mode,type,id,place,frame,label,sub,text\n"
                "b1,beat,The town,map,,,,,,,The town grew by the river.\n"
                "b1,layer,The town,,hud_title,,,,PART 1,THE RIVER,\n"
                "b2,beat,It had,map,,,,,,,It had a mill.\n"
                "b3,beat,Then came,map,,,,,,,Then came the bridge. It took ten years.\n"
                "b3,layer,Then came,,hud_title,,,,PART 2,THE BRIDGE,\n")
    starts = host.chapter_starts_from_csv(csv_text)
    assert starts == ["Then came the bridge. It took ten years."]
    rows = host.script_rows(host.script_from_beat_csv(csv_text), starts)
    assert [r["line"] for r in rows if r["say"] and r["group"] == 1] == ["Then came the bridge. It took ten years."]


def test_host_prompt_file_exists():
    from pathlib import Path
    text = (Path(host.__file__).parent / "hybrid_host_prompt.txt").read_text(encoding="utf-8")
    assert "PART" in text and "hud_title" in text and "b1,host," in text


_HOST_CSV = ("beat,row,vo_anchor,mode,start,end,t,dur,id,type,place,frame,label,sub,text\n"
             "b1,beat,,map,0,,,,,,,,,,The town grew by the river. It had a mill. People came.\n"
             "b1,host,,,,,,,,,,,,,The town grew by the river.\n"
             "b2,beat,Then came,map,,,,,,,,,,,Then came the bridge. It took ten years. Nobody expected that.\n"
             "b2,host,,,,,,,,,,,,,It took ten years. Nobody expected that.\n")


def test_csv_host_rows_are_the_host_lines():
    said = host.host_lines_from_csv(_HOST_CSV)
    assert isinstance(said, host.Said) and said == ["The town grew by the river.", "It took ten years. Nobody expected that."]
    script = host.script_from_beat_csv(_HOST_CSV)
    rows = host.script_rows(script, said)
    assert [(r["line"], r["group"]) for r in rows if r["say"]] == [
        ("The town grew by the river.", 0), ("It took ten years. Nobody expected that.", 1)]
    assert " ".join(r["line"] for r in rows).split() == script.split()


def test_strip_host_rows_keeps_row_numbers():
    import csv
    import io
    out = host.strip_host_rows(_HOST_CSV)
    rows = list(csv.reader(io.StringIO(out)))
    assert len(rows) == 5 and not any(rows[2]) and not any(rows[4]) and rows[3][1] == "beat"
    assert host.strip_host_rows("beat,row\nb1,beat\n") == "beat,row\nb1,beat\n"


def test_csv_with_host_rows_asks_for_a_missing_picture(tmp_path, monkeypatch):
    """A CSV with host rows in a project with no host picture (e.g. a new computer) asks for it, never drops it silently."""
    from types import SimpleNamespace
    from ui import hybrid_host_section as sec
    csv_path = tmp_path / "beats.csv"
    csv_path.write_text("beat,row,text\nb1,beat,Hello there. More words.\nb1,host,Hello there.\n", encoding="utf-8")
    logs, asked = [], []
    app = SimpleNamespace(_workspace=SimpleNamespace(state_dir=str(tmp_path)), _append_log=logs.append)
    monkeypatch.setattr(sec.messagebox, "askyesno", lambda *a, **k: asked.append(a) or False)
    assert sec.hold_csv(app, csv_path) is False
    assert asked and "1 host line" in asked[0][1]
    assert any("skipped" in m for m in logs)
    plain = tmp_path / "plain.csv"
    plain.write_text("beat,row,text\nb1,beat,Hello there.\n", encoding="utf-8")
    asked.clear()
    assert sec.hold_csv(app, plain) is False and not asked


def test_project_copied_from_another_computer_keeps_its_host(tmp_path):
    """host.json holds the other computer's full path; the picture copy inside the project is found instead."""
    import json
    pic = tmp_path / "face.png"
    pic.write_bytes(b"png")
    state = tmp_path / "state"
    host.save_setup(state, picture=str(pic))
    j = host.setup_path(state)
    data = json.loads(j.read_text())
    data["picture"] = "C:\\Users\\someone\\project\\state\\hybrid_host\\host.png"
    j.write_text(json.dumps(data))
    assert host.enabled(host.load_setup(state))
    host.save_setup(state, clear=True)
    assert not host.enabled(host.load_setup(state))


def test_split_map_footage_beat_keeps_a_valid_card(tmp_path, fake_mp4):
    """Ohio 2026-12-02: the host spoke inside a map_footage beat whose cards all came later; the first half was left with no
    supporting card and the render stopped. That half is now a plain map beat; the second half keeps the cards."""
    from hybrid.plan import Support, validate_plan
    b = Beat("b5", "map_footage", 0.0, 22.0, support=Support("stock_image:railroad", t=12.0),
             more_cards=[Support("stock_image:fence", t=16.0)])
    plan = HybridPlan(duration=22.0, beats=[b])
    host.apply(plan, {"key": "k", "groups": [{"t0": 5.3, "pieces": [["c.mp4", 0.0, 3.4]], "text": "x"}]}, tmp_path)
    first, _h, second = plan.beats
    assert first.mode == "map" and not first.cards
    assert second.mode == "map_footage" and [s.asset for s in second.cards] == ["stock_image:railroad", "stock_image:fence"]
    assert not [f for f in validate_plan(plan) if "supporting card" in str(getattr(f, "message", f))]


def test_one_clip_per_appearance_never_two_joined():
    """Two Flow clips joined back to back make the host's pose jump (owner, 2026-12-03): a long host line gives ONE clip
    and the narrator voice reads the rest."""
    long = ("Ask most Americans to picture Ohio, and they see the same thing: flat cornfields, straight interstate "
            "highways, and gray industrial cities stretching toward Lake Erie.")
    rows = host.script_rows(long + " The rest is narration.", host.Said([long]))
    said = [r for r in rows if r["say"]]
    assert len(said) == 1 and len(said[0]["line"].split()) <= host.HOST_MAX_WORDS
    assert " ".join(r["line"] for r in rows).split() == (long + " The rest is narration.").split()


def test_host_line_fits_a_5s_clip():
    """A 5 s host clip (owner, 2026-12-04): a CSV host line longer than HOST_MAX_WORDS is said only up to the limit on
    camera; the narrator voice reads the rest, so no word is lost."""
    assert host.HOST_MAX_WORDS <= 12 and host.HOST_CLIP_S == 5.0
    long = "Appalachian Ohio was never the flat farmland most people picture when they hear the name of the state."
    rows = host.script_rows(long + " The rest is narration.", host.Said([long]))
    said = [r for r in rows if r["say"]]
    assert len(said) == 1 and len(said[0]["line"].split()) <= host.HOST_MAX_WORDS
    assert " ".join(r["line"] for r in rows).split() == (long + " The rest is narration.").split()
    assert "5 seconds" in host.clip_prompt({"who": "man", "voice": "Algenib"}, "Hello.")


def test_clip_window_ends_with_his_last_word():
    """Owner, 2026-12-09: "the first clip completes its sentence in 3 s but stays on the video for 5" -- the piece ends just after his last word."""
    assert host._clip_window(0.5, 3.0, 8.0) == (0.35, 3.3)           # short line: no silent tail to fill 5 s
    assert host._clip_window(0.4, 6.1, 8.0) == (0.25, 6.4)           # still talking at 5 s: up to his last word
    assert host._clip_window(3.5, 7.9, 8.0) == (3.35, 8.0)           # never past the clip's end
    assert host._clip_window(0.0, 2.0, 4.0) == (0.0, 2.3)


def test_build_whole_keeps_the_clip_sound_untrimmed(tmp_path, monkeypatch):
    import numpy as np
    from prepper_host import flowvoice as fv
    y = np.zeros(fv.SR * 5, dtype=np.float32)
    y[fv.SR: fv.SR * 2] = 0.3 * np.sin(np.arange(fv.SR) / 5.0)       # speech only between 1 s and 2 s
    clip = tmp_path / "c.wav"
    fv._write(y, clip)
    monkeypatch.setattr(fv, "CACHE", tmp_path)
    monkeypatch.setattr(fv, "_read", lambda p: y)
    vo = fv.build([{"line": "Hello there.", "say": True}], {0: str(clip)}, "en-US-AndrewNeural", whole=True)
    assert abs(vo["duration"] - (5.0 + fv.pv.GAP)) < 0.05


def test_flow_makes_the_host_clip_5s_long():
    """Omni 1.2 Flash has a Length slider (owner, 2026-12-04): the host clips are asked for as 5 s clips."""
    assert host.HOST_FLOW_CLIP == {"seconds": 5, "model": "Omni 1.2 Flash"}
    import inspect
    from prepper_host import flow
    assert "clip" in inspect.signature(flow.Session.clips).parameters


def test_clip_window_stays_off_other_words():
    assert host._clip_window(1.4, 2.7, 8.0, floor=1.1) == (1.25, 3.0)           # never back into words before his line
    assert host._clip_window(0.5, 3.0, 8.0, ceil=3.2) == (0.35, 3.17)          # never on into words after it
    assert host._clip_window(3.5, 7.9, 8.0, floor=3.2) == (3.35, 8.0)


def test_host_mp4_rebuilds_when_its_pieces_change(tmp_path, monkeypatch):
    from pathlib import Path
    """Owner, 2026-12-09: the pieces were cut to his last word but the film kept the old 5 s copy of the same name -- lips out of sync."""
    import subprocess
    runs = []
    def fake(cmd, **kw):
        runs.append(cmd)
        Path(cmd[-1]).write_bytes(b"x")
    monkeypatch.setattr(subprocess, "run", fake)
    clip = tmp_path / "c.mp4"
    clip.write_bytes(b"c")
    out = tmp_path / "host_01.mp4"
    host._host_mp4([[str(clip), 0.0, 5.0]], 0.0, 0.1, out)
    host._host_mp4([[str(clip), 0.0, 5.0]], 0.0, 0.1, out)      # same pieces: reused
    host._host_mp4([[str(clip), 0.0, 3.2]], 0.0, 0.1, out)      # shorter piece: made again
    assert len(runs) == 2
