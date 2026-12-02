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
    w = plan_tilts(_plan(*beats))      # 3D on: the one roomy map beat takes the required terrain shot; footage / short never
    assert len(w) == 1 and 10.0 < w[0]["t_in"] and w[0]["t_out"] < 20.0 and not w[0].get("buildings")


def test_tilts_are_spaced_and_alternate():
    beats = [Beat(f"b{i}", "map", i * 10.0, i * 10.0 + 10.0, narration="Cliffs and peaks.") for i in range(6)]
    w = plan_tilts(_plan(*beats))
    assert len(w) >= 2
    assert all(b["t_in"] - a["t_out"] >= TILT_GAP_S for a, b in zip(w, w[1:]))
    assert w[0]["rate"] == -w[1]["rate"]


def test_no_tilts_leaves_the_spec_as_it_was():
    p = _plan(Beat("b1", "map", 0.0, 10.0, narration="The city grew fast."), view_3d=False)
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
    assert not any(w.get("buildings") for w in plan_tilts(_plan(b)))   # nowhere to dive: no city close-up (a terrain tilt instead)


def test_city_close_up_does_not_wait_for_the_fly_in():
    b = Beat("b1", "map", 5.0, 13.0, narration="A forest of towers rises above every street.", cam_frame="local", cam_place="40.758,-73.985",
             camera=[CameraStep("fly_to", place="40.758,-73.985", t=5.3, dur=2.6)])
    w = plan_tilts(_plan(Beat("b0", "map", 0.0, 5.0, narration="Intro."), b))
    assert len(w) == 1 and w[0]["t_in"] < 6.0 and w[0]["buildings"]


def test_3d_on_always_has_terrain_and_city_shots():
    """Owner 2026-12-02: with 3D on, every video has a 3D terrain shot and a 3D city close-up, even when no word asks for one."""
    from hybrid.plan import Layer
    beats = [Beat("b1", "map", 0.0, 14.0, narration="Ask anyone what they picture.", cam_frame="country", cam_place="Ohio"),
             Beat("b2", "footage", 14.0, 22.0, narration="Flat farmland.", clips=[Clip("stock_video:x")]),
             Beat("b3", "map", 22.0, 38.0, narration="Drop south and east of it.", cam_frame="region", cam_place="Ohio",
                  layers=[Layer("m", "marker", 23.0, place="39.96,-83.0", label="COLUMBUS")])]
    w = plan_tilts(_plan(*beats))
    assert sum(1 for x in w if x.get("buildings")) == 1 and sum(1 for x in w if not x.get("buildings")) == 1
    city = next(x for x in w if x.get("buildings"))
    assert (city["lon"], city["lat"]) == (-83.0, 39.96) and city["t_in"] > 22.0     # dives to the marker on the beat that has one
    assert [x["t_in"] for x in w] == sorted(x["t_in"] for x in w)
    assert plan_tilts(_plan(*beats, view_3d=False)) == []


def test_csv_view_3d_rows_place_the_3d_shots():
    """Owner 2026-12-02: the beat CSV can ask for the 3D shots itself (layer type view_3d, kind terrain / city)."""
    from test_hybrid_beat_csv import HEAD, R
    from hybrid.beat_csv import plan_from_csv, plan_to_csv
    text = HEAD + R(beat="b1", row="beat", mode="map", start="0", end="20", place="Ohio", frame="country", text="Hello Ohio.") \
        + R(beat="b1", row="layer", type="view_3d", kind="city", t="2", place="39.96,-83.0", hold="7") \
        + R(beat="b2", row="beat", mode="map", start="20", end="40", place="Ohio", frame="region", text="More Ohio.") \
        + R(beat="b2", row="layer", type="view_3d", kind="terrain", t="24", hold="9")
    plan = plan_from_csv(text)
    assert [v.kind for b in plan.beats for v in b.view3d] == ["city", "terrain"] and not any(b.layers for b in plan.beats)
    plan.settings["view_3d"] = True
    w = plan_tilts(plan)
    assert len(w) == 2 and w[0]["buildings"] and (w[0]["lon"], w[0]["lat"]) == (-83.0, 39.96) and w[0]["t_out"] - w[0]["t_in"] <= 7.01
    assert not w[1].get("buildings") and w[1]["t_in"] >= 24.0
    assert plan_from_csv(plan_to_csv(plan)).to_dict()["beats"][0]["view3d"]      # saved and read back
    bad = HEAD + R(beat="b1", row="beat", mode="map", start="0", end="20", place="Ohio", text="x") + R(beat="b1", row="layer", type="view_3d", kind="sky", t="2")
    try:
        plan_from_csv(bad)
        raise AssertionError("kind sky should be refused")
    except Exception as e:  # noqa: BLE001
        assert "terrain or city" in str(e)
