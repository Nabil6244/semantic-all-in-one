"""Livelier Hybrid map (owner, 2026-12-02): tilted 3D terrain on beats about the shape of the land (hybrid.compile.plan_tilts)."""
from hybrid.compile import TILT_GAP_S, plan_tilts, spec_extra
from hybrid.plan import Beat, CameraStep, Clip, HybridPlan


def _plan(*beats, view_3d=True):
    return HybridPlan(duration=beats[-1].end, beats=list(beats), settings={"view_3d": view_3d})


def test_mountain_beat_tilts_after_the_camera_lands():
    b = Beat("b1", "map", 0.0, 12.0, narration="The mountain rises above the valley.", cam_frame="region",
             camera=[CameraStep("start", place="Wales"), CameraStep("fly_to", place="Wales", t=1.0, dur=2.4)])
    w = plan_tilts(_plan(b))
    assert len(w) == 1 and w[0]["t_in"] >= 3.4 and w[0]["t_out"] <= 12.0 and w[0]["exaggeration"] == 2.0


def test_no_tilt_on_footage_or_flat_words_or_short_beats():
    beats = [Beat("b1", "footage", 0.0, 10.0, narration="The mountain.", clips=[Clip("stock_video:x")]),
             Beat("b2", "map", 10.0, 20.0, narration="The city grew fast."),
             Beat("b3", "map", 20.0, 23.0, narration="The coast.")]
    assert plan_tilts(_plan(*beats)) == []


def test_tilts_are_spaced_and_alternate():
    beats = [Beat(f"b{i}", "map", i * 10.0, i * 10.0 + 10.0, narration="Cliffs and peaks.") for i in range(6)]
    w = plan_tilts(_plan(*beats))
    assert len(w) >= 2
    assert all(b["t_in"] - a["t_out"] >= TILT_GAP_S for a, b in zip(w, w[1:]))
    assert w[0]["rate"] == -w[1]["rate"]


def test_no_tilts_leaves_the_spec_as_it_was():
    p = _plan(Beat("b1", "map", 0.0, 10.0, narration="The city grew fast."))
    assert "tilts" not in spec_extra(p)["hybrid"]


def test_3d_view_is_optional_and_off_by_default():
    b = Beat("b1", "map", 0.0, 12.0, narration="The mountain rises above the valley.", cam_frame="region")
    assert plan_tilts(_plan(b, view_3d=False)) == []
    assert plan_tilts(HybridPlan(duration=12.0, beats=[b])) == []      # the default


def test_city_close_up_raises_buildings():
    b = Beat("b1", "map", 0.0, 14.0, narration="The old town grew around its harbour.", cam_frame="local", cam_place="38.71,-9.14")
    w = plan_tilts(_plan(b))
    assert len(w) == 1 and w[0]["buildings"] is True and w[0]["zoom"] >= 14
    assert (w[0]["lon"], w[0]["lat"]) == (-9.14, 38.71)          # it dives into the beat's own place


def test_city_close_up_needs_a_place():
    b = Beat("b1", "map", 0.0, 14.0, narration="The old town grew around its harbour.", cam_frame="local")
    assert plan_tilts(_plan(b)) == []


def test_city_close_up_does_not_wait_for_the_fly_in():
    b = Beat("b1", "map", 5.0, 13.0, narration="A forest of towers rises above every street.", cam_frame="local", cam_place="40.758,-73.985",
             camera=[CameraStep("fly_to", place="40.758,-73.985", t=5.3, dur=2.6)])
    w = plan_tilts(_plan(Beat("b0", "map", 0.0, 5.0, narration="Intro."), b))
    assert len(w) == 1 and w[0]["t_in"] < 6.0 and w[0]["buildings"]
