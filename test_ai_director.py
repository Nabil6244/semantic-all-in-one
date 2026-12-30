"""AI Director page + Video Kit runner: the app wiring, the project setup each agent needs, and the kit's offline tools."""

import json
import sys
import unittest
from pathlib import Path

import pytest

ROOT = Path(__file__).parent


def test_app_page_is_wired():
    app = (ROOT / "app.py").read_text(encoding="utf-8")
    for hook in ("from ui import ai_director_section as _ad_section", "_ad_section.activate(self, choice)", "_ad_section.cta(self, action)",
                 "_ad_section.sync_cta(self)", "_ad_section.resume_on_open(self)", "_ad_section.deactivate(self, remember=False)",
                 'return _ad_section.style_name(self)'):
        assert hook in app, hook
    from ui import style_registry as R
    assert "AI Director" in R.STANDALONE and "AI Director" in R.EXTRA_CARDS and "AI Director" in R.EXTRA_BLURBS
    assert any("AI Director" in names for _t, names in R.GROUPS)
    from ui import ai_director_section as S
    assert S.STYLE == "AI Director" and callable(S.on_generate) and set(S.AGENTS.values()) == {"claude", "gemini", "antigravity"}
    import export_state
    assert export_state.STYLE_LABELS["ai_director"] == "AI Director"


def test_prepare_sets_up_both_agents(tmp_path):
    from agent_kit import runner
    script = tmp_path / "s.txt"
    script.write_text("The sea looks permanent.", encoding="utf-8")
    voice = tmp_path / "v.mp3"
    voice.write_bytes(b"\0" * 10)
    job = runner.prepare(tmp_path / "proj", script, voice, look="teal", minutes=2, log=lambda *_: None)
    P = Path(job["project"])
    assert (P / "script.txt").read_text() == "The sea looks permanent." and (P / "voice.mp3").exists()
    mcp = json.loads((P / "mcp.json").read_text())["mcpServers"]["videokit"]
    gem = json.loads((P / ".gemini" / "settings.json").read_text())["mcpServers"]["videokit"]
    assert mcp["args"][0].endswith("agent_kit_mcp.py") and gem["trust"] is True and gem["args"] == mcp["args"]
    agy = json.loads((P / ".agents" / "mcp_config.json").read_text())["mcpServers"]["videokit"]
    assert agy["args"] == mcp["args"]
    task = (P / "TASK.md").read_text()
    assert "first ~2 minutes" in task and "voice_end" in task and "guide" in task and "teal" in task


def test_agent_commands_stay_inside_the_kit(tmp_path):
    from agent_kit import runner
    job = {"project": str(tmp_path), "task": "x"}
    c = runner._cmd("claude", "claude", job)
    assert "--strict-mcp-config" in c and "mcp__videokit" in c and "Bash" not in " ".join(c) and "--dangerously-skip-permissions" not in c
    g = runner._cmd("gemini", "gemini", job)
    assert g[g.index("--approval-mode") + 1] == "auto_edit" and "yolo" not in " ".join(g)
    a = runner._cmd("antigravity", "agy", job)
    assert a[a.index("--mode") + 1] == "accept-edits" and "--dangerously-skip-permissions" not in a


def test_antigravity_allow_rule_keeps_other_settings(tmp_path, monkeypatch):
    from agent_kit import runner
    monkeypatch.setattr(runner.Path, "home", lambda: tmp_path)
    f = tmp_path / ".gemini" / "antigravity-cli" / "settings.json"
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({"colorScheme": "dark", "permissions": {"allow": ["command(git)"]}}))
    runner._agy_allow_videokit(lambda *_: None)
    runner._agy_allow_videokit(lambda *_: None)
    d = json.loads(f.read_text())
    assert d["colorScheme"] == "dark" and d["permissions"]["allow"] == ["command(git)", "mcp(videokit/*)"]


def test_stream_lines_read_well():
    from agent_kit import runner
    ev = {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "mcp__videokit__scene", "input": {"name": "s01"}}]}}
    assert runner._say("claude", json.dumps(ev)).startswith("→ scene")
    assert runner._say("gemini", json.dumps({"type": "tool_use", "tool_name": "look", "parameters": {}})).startswith("→ look")
    done = {"event": "step_update", "step_update": {"state": "DONE", "step_type": "agent_response", "text_delta": "Planning."}}
    assert runner._say("antigravity", json.dumps(done)) == "Planning."
    mcp = {"event": "step_update", "step_update": {"state": "ACTIVE", "step_type": "tool", "tool_name": "call_mcp_tool",
           "tool_info": {"parameters": {"ServerName": "videokit", "ToolName": "find", "Arguments": {"project": "/p", "query": "salt"}}}}}
    assert runner._say("antigravity", json.dumps(mcp)) == '→ find {"query": "salt"}'
    mcp["step_update"]["state"] = "DONE"
    assert runner._say("antigravity", json.dumps(mcp)) == ""
    assert runner._say("antigravity", json.dumps({"event": "result", "result": {"status": "SUCCESS"}})).startswith("finished: SUCCESS")


def test_check_plan_and_numbers(tmp_path):
    from agent_kit import kit
    P = tmp_path / "p"
    (P / "voice").mkdir(parents=True)
    words = [{"w": w, "s": i * 0.4, "e": i * 0.4 + 0.3} for i, w in enumerate("It holds seven hundred and seventeen million fish.".split())]
    (P / "voice" / "words.json").write_text(json.dumps(words))
    plan = {"story": {"question": "q", "beats": ["a", "b", "c"]}, "end": 3.6,
            "scenes": [{"name": "s1", "start": 0, "end": 3.6, "kind": "graphic", "shows": ["717 million", "fish"], "hooks": ["count:holds", "pop:fish"]}]}
    (P / "plan.json").write_text(json.dumps(plan))
    assert "OK: no problems found" in kit.check_plan(str(P))
    plan["scenes"][0]["shows"] = ["fish"]
    (P / "plan.json").write_text(json.dumps(plan))
    assert "does not show it" in kit.check_plan(str(P))


def test_map_svg_offline(tmp_path):
    pytest.importorskip("gzip")
    from agent_kit import kit
    if not (ROOT / "map_scene" / "data" / "land.json.gz").exists():
        pytest.skip("no map data")
    kit.map_svg(str(tmp_path), "m", 0, 40, 10, 46)
    proj = json.loads((tmp_path / "scenes" / "m.json").read_text())
    svg = (tmp_path / "scenes" / "m.svg").read_text()
    assert 'id="land"' in svg and proj["type"] == "mercator" and proj["scale"] > 0


def test_city_lens_pack_is_wired(tmp_path):
    """The city planning look (satellite maps, paper cards, 3D block city) is offered everywhere a pack is chosen."""
    from agent_kit import kit, runner
    from ui import ai_director_section as S
    import agent_kit_mcp as M
    pack = ROOT / "agent_kit" / "looks" / "city_lens"
    for f in ("look.css", "palette.js", "city.js", "city3d.js", "README.md", "thumb.png", "preview.jpg",
              "fonts/CormorantGaramond-Italic-VF.ttf", "fonts/Inter-Bold.ttf"):
        assert (pack / f).exists(), f
    assert "city_lens" in S.PACKS.values() and "city_lens" in runner.PACKS and "city_lens" in kit._PACK_IMPORTS
    assert "city_lens" in kit.SHORT_FORM_NAMES and "city_lens" in kit.GRADES and "satellite" in M.TOOLS
    g = M.guide("city_lens")
    assert "Your look pack: city_lens" in g and "\n## 3D first" not in g
    P = tmp_path / "p"
    (P / "scenes").mkdir(parents=True)
    (P / "plan.json").write_text(json.dumps({"look": "city_lens"}), encoding="utf-8")
    (P / "scenes" / "a.html").write_text("window.renderAt = async (t) => {};", encoding="utf-8")
    page = kit._page(P / "scenes" / "a.html", P).read_text(encoding="utf-8")
    assert "/agent_kit/looks/city_lens/look.css" in page and "city_lens/city.js" in page


def test_city_lens_wants_footage(tmp_path, monkeypatch):
    """city_lens: plenty of footage (a clip about every 20 s, 25 %+ of the runtime); other looks keep their own rules."""
    from agent_kit import kit
    P = tmp_path / "p"
    (P / "voice").mkdir(parents=True)
    words = [{"w": "word", "s": i * 0.5, "e": i * 0.5 + 0.4} for i in range(238)]
    (P / "voice" / "words.json").write_text(json.dumps(words), encoding="utf-8")
    few = [{"name": f"f{i}", "start": i * 4.0, "end": i * 4.0 + 4.0, "kind": "footage" if i % 10 == 0 else "graphic",
            "overlay": True, "shows": ["word"], "hooks": ["punch:word", "pop:word"]} for i in range(30)]
    many = [dict(s, kind="footage" if i % 3 == 0 else "graphic") for i, s in enumerate(few)]
    for look, sc, bad in (("city_lens", few, True), ("city_lens", many, False), ("doc_teal", few, False)):
        (P / "plan.json").write_text(json.dumps({"look": look, "story": {"question": "q", "beats": ["a", "b", "c"]}, "scenes": sc}), encoding="utf-8")
        assert ("footage:" in kit.check_plan(str(P))) is bad, look


def test_city_lens_sound_profile(tmp_path):
    """city_lens brings its own calm bed, soft levelled effects (no risers) and ambience that matches the scene."""
    from agent_kit import kit
    P = tmp_path / "p"
    (P / "scenes").mkdir(parents=True)
    (P / "plan.json").write_text(json.dumps({"look": "city_lens", "scenes": [
        {"name": "s1_loop", "start": 0, "end": 4, "kind": "graphic", "shows": ["610 Loop"]},
        {"name": "s2_card", "start": 4, "end": 8, "kind": "graphic", "shows": ["deed"]},
        {"name": "s3_flood", "start": 8, "end": 12, "kind": "footage", "media": "flooded street", "shows": ["water"]}]}), encoding="utf-8")
    (P / "scenes" / "s1_loop.html").write_text("s.innerHTML = C.sat('metro');", encoding="utf-8")
    (P / "scenes" / "s2_card.html").write_text("s.innerHTML = C.paperGround();", encoding="utf-8")
    prof, root = kit._sound_profile(P)
    assert (root / prof["music"]).exists()
    if not kit.SFX_ROOT.exists():
        pytest.skip("no sound library on this machine")
    assert kit._profile_sfx(prof, "riser", 0) is None
    f, gain, cap = kit._profile_sfx(prof, "impact", 0)
    assert f.parent.name in ("ui", "text") and cap <= 1.0
    segs = kit._profile_ambience(prof, P, json.loads((P / "plan.json").read_text())["scenes"], 12)
    names = [s[0].name for s in segs]
    assert len(segs) == 2 and "traffic" in names[0] and "rain" in names[1]      # the paper card stays quiet


def test_city_planning_card_opens_ai_director_with_city_lens():
    """City Planning is its own card (Maps) that opens the AI Director page with the city_lens look set."""
    from ui import style_registry as R
    from ui import ai_director_section as S
    assert "City Planning" in R.STANDALONE and R.BUILT_ON["City Planning"] == "AI Director"
    assert any("City Planning" in names for title, names in R.GROUPS if title == "Maps")
    assert "City Planning" in R.EXTRA_CARDS and "City Planning" in R.EXTRA_BLURBS
    assert S.PRESETS["City Planning"] in S.PACKS.values()
    app = (ROOT / "app.py").read_text(encoding="utf-8")
    assert "_ad_section.activate(self, choice)" in app and "return _ad_section.style_name(self)" in app


class ServerCommandTest(unittest.TestCase):
    """In the installed app sys.executable is the app: the videokit server must start with --run-script (no 2nd window)."""

    def test_source_and_frozen(self):
        from unittest import mock
        from agent_kit import runner
        self.assertEqual(runner.server_command(), {"command": sys.executable, "args": [str(runner.SERVER)]})
        with mock.patch.object(sys, "frozen", True, create=True):
            self.assertEqual(runner.server_command(), {"command": sys.executable, "args": ["--run-script", str(runner.SERVER)]})

    def test_videokit_down(self):
        from agent_kit import runner
        self.assertEqual(runner._videokit_down('{"type":"system","subtype":"init","mcp_servers":[{"name":"videokit","status":"connected"}]}'), "")
        self.assertEqual(runner._videokit_down('{"type":"system","subtype":"init","mcp_servers":[{"name":"videokit","status":"failed"}]}'), "failed")
        self.assertEqual(runner._videokit_down('{"type":"system","subtype":"init","mcp_servers":[]}'), "not listed")


def test_mix_rules_flag_clip_blocks_repeats_and_slow_pace():
    from agent_kit import kit
    sc = lambda n, a, b, kind='graphic', tpl='sat', media='': {'name': n, 'start': a, 'end': b, 'kind': kind, 'tpl': tpl, 'media': media, 'hooks': ['pop:x'] * 3}
    clips = [sc(f'c{i}', i * 3, i * 3 + 3, 'footage', 'foot', f'/m/a{i % 2}.mp4') for i in range(3)]
    probs = kit._mix_rules(clips + [sc('g1', 9, 19), sc('g2', 19, 21), sc('g3', 21, 25, tpl='chart')], 25, 'city_lens')
    text = '\n'.join(probs)
    assert '3 footage scenes in a row' in text
    assert 'already shown' in text            # a0 again 6 s later
    assert 'twice in a row' in text           # sat, sat
    assert 'g1: 10.0s' in text                 # one picture held too long
    assert 'g2: 2.0s; too short' in text       # filler cut too fast
    assert not kit._mix_rules([sc('a', 0, 3), sc('b', 3, 6, tpl='chart')], 6, 'doc_teal')


def test_visual_rules_flag_filler_and_repeated_pictures(tmp_path):
    import json
    from agent_kit import kit
    (tmp_path / 'scenes').mkdir()
    words = [{'w': w, 's': i * 0.5, 'e': i * 0.5 + 0.4} for i, w in enumerate(
        'the bayous flood every spring storm . voters rejected zoning three times . parking lots cover downtown blocks .'.split())]
    go = lambda a: "import * as T from '/@scene/tpl.js';\nawait T.go(" + json.dumps(a) + ');\n'   # noqa: E731
    sc = []
    for i, (a, b, shows, args) in enumerate([(0, 3, ['bayous', 'flood'], {'tpl': 'sat', 'map': 'metro', 'focus': 'Downtown', 'chip': 'x'}),
                                              (3, 6, ['Houston'], {'tpl': 'sat', 'map': 'metro', 'focus': 'Downtown', 'chip': 'y'}),
                                              (6, 9, ['parking lots'], {'tpl': 'grid', 'split': 1})]):
        n = f's{i}'
        (tmp_path / 'scenes' / f'{n}.html').write_text(go(args))
        sc.append({'name': n, 'start': a, 'end': b, 'kind': 'graphic', 'tpl': args['tpl'], 'shows': shows})
    text = '\n'.join(kit._visual_rules(tmp_path, sc, words))
    assert 's1: nothing on screen comes from what is said' in text     # a generic city map over "voters rejected zoning"
    assert 's1: looks the same as s0' in text                          # same template, map and place, other caption
    assert 's0: nothing' not in text and 's2: nothing' not in text


def test_render_all_needs_a_fresh_still_audit(tmp_path):
    import json, time
    from agent_kit import kit
    (tmp_path / 'scenes').mkdir(); (tmp_path / 'look').mkdir()
    (tmp_path / 'plan.json').write_text(json.dumps({'scenes': []}))
    assert 'audit_stills' in kit._audit_ok(tmp_path)
    (tmp_path / 'look' / 'audit.json').write_text(json.dumps({'time': time.time() + 5}))
    assert kit._audit_ok(tmp_path) == ''


def test_ink_tells_an_empty_frame_from_a_drawn_one():
    from PIL import Image, ImageDraw
    from agent_kit import kit
    empty = Image.new('RGB', (1920, 1080), (40, 42, 46))
    drawn = empty.copy(); ImageDraw.Draw(drawn).ellipse([600, 300, 1300, 800], outline=(240, 150, 40), width=40)
    assert kit._ink(empty) < 0.004 < kit._ink(drawn)


def test_visual_sig_counts_the_words_of_a_number_card():
    from agent_kit import kit
    assert kit._visual_sig({'tpl': 'num', 'to': 7.5}) != kit._visual_sig({'tpl': 'num', 'to': 640})
    assert kit._visual_sig({'tpl': 'sat', 'map': 'core', 'chip': 'a'}) == kit._visual_sig({'tpl': 'sat', 'map': 'core', 'chip': 'b'})


def test_clip_label_must_name_what_the_clip_shows(tmp_path):
    import json
    from agent_kit import kit
    (tmp_path / 'scenes').mkdir(); (tmp_path / 'media').mkdir()
    kit._remember_about(tmp_path, tmp_path / 'media' / 'a_wiki1.jpg', 'Greenway Plaza office towers, Houston')
    words = [{'w': w, 's': i * 0.5} for i, w in enumerate('uptown rises with the galleria and greenway towers'.split())]
    sc = [{'name': 's0', 'start': 0, 'end': 2, 'kind': 'photo', 'media': str(tmp_path / 'media' / 'a_wiki1.jpg'), 'shows': ['Uptown and the Galleria']},
          {'name': 's1', 'start': 2, 'end': 4, 'kind': 'photo', 'media': str(tmp_path / 'media' / 'a_wiki1.jpg'), 'shows': ['Greenway Plaza']}]
    text = '\n'.join(kit._visual_rules(tmp_path, sc, words))
    assert 's0: its label names galleria, uptown' in text
    assert 's1: its label' not in text


def test_clip_fits_reads_the_photo_title_not_the_search_words(tmp_path):
    from agent_kit import kit
    (tmp_path / 'media').mkdir()
    f = tmp_path / 'media' / 'river_oaks_houston_house_wiki1.jpg'
    kit._remember_about(tmp_path, f, 'HoustonFireStation3RiverOaks')
    assert not kit.clip_fits(tmp_path, str(f), 'mansions in River Oaks ban strip clubs and factories', region={'houston'} | {'river', 'oaks'})
    assert kit.clip_fits(tmp_path, str(f), 'a fire station in the neighborhood', region={'houston'})
    g = tmp_path / 'media' / 'houston_highway_traffic_pexels9.mp4'
    assert kit.clip_fits(tmp_path, str(g), 'the freeway traffic jams every day on the highway')


def test_number_card_needs_a_picture_and_a_number(tmp_path):
    import agent_kit.kit as kit
    (tmp_path / "scenes").mkdir()
    calls = {"n1": {"tpl": "num", "to": 7.5, "unit": "M", "chip": "metro"},
             "n2": {"tpl": "num", "v": "Tens of thousands", "map": "metro_sat"},
             "n3": {"tpl": "num", "pre": "$", "to": 330, "unit": "K", "img": "media/house.jpg"},
             "n4": {"tpl": "num", "to": 40, "icon": "house", "n": 40}}
    for k, a in calls.items():
        (tmp_path / "scenes" / f"{k}.html").write_text(f"await T.go({json.dumps(a)});")
    scenes = [{"name": k, "kind": "graphic", "tpl": "num", "start": i * 4, "end": i * 4 + 4} for i, k in enumerate(calls)]
    probs = " | ".join(kit._visual_rules(tmp_path, scenes, []))
    assert "n1: number card 7.5M on an empty ground" in probs
    assert "n2: number card 'Tens of thousands' has no number" in probs
    assert "n3:" not in probs and "n4:" not in probs


def test_geo_brief_pack_is_wired(tmp_path):
    """The geopolitics look (every line drawn, dark maps, briefing cards) is offered everywhere a pack is chosen."""
    from agent_kit import kit, runner
    from ui import ai_director_section as S
    from ui import style_registry as R
    import agent_kit_mcp as M
    import studio_mcp
    pack = ROOT / "agent_kit" / "looks" / "geo_brief"
    for f in ("look.css", "palette.js", "brief.js", "README.md", "thumb.png", "preview.jpg", "sound.json", "sound/bed.opus",
              "fonts/Anton-Regular.ttf", "fonts/Inter-Bold.ttf", "fonts/JetBrainsMono-Bold.ttf", "examples/plan.json"):
        assert (pack / f).exists(), f
    assert "geo_brief" in S.PACKS.values() and "geo_brief" in runner.PACKS and "geo_brief" in kit._PACK_IMPORTS
    assert "geo_brief" in kit.SHORT_FORM_NAMES and "geo_brief" in kit.GRADES and "geo_brief" in studio_mcp.AI_PACKS
    assert S.PRESETS["Geo Brief"] == "geo_brief" and R.BUILT_ON["Geo Brief"] == "AI Director"
    assert any("Geo Brief" in names for title, names in R.GROUPS if title == "Documentary")
    g = M.guide("geo_brief")
    assert "Your look pack: geo_brief" in g and "\n## 3D first" not in g and "THE HARD RULE" in g
    assert "fill" in M.TOOLS["map"][2]
    P = tmp_path / "p"
    (P / "scenes").mkdir(parents=True)
    (P / "plan.json").write_text(json.dumps({"look": "geo_brief"}), encoding="utf-8")
    (P / "scenes" / "a.html").write_text("window.renderAt = async (t) => {};", encoding="utf-8")
    page = kit._page(P / "scenes" / "a.html", P).read_text(encoding="utf-8")
    assert "/agent_kit/looks/geo_brief/look.css" in page and "geo_brief/brief.js" in page


def test_geo_brief_pictures_follow_their_own_line(tmp_path):
    """geo_brief has no templates: every graphic says what it draws for its line, nothing is drawn twice, and a scene
    file that is another scene's drawing with new labels is refused."""
    from agent_kit import kit
    P = tmp_path / "p"
    (P / "voice").mkdir(parents=True)
    (P / "scenes").mkdir()
    text = ("Neptune missiles struck the railway side of the bridge . petrol is limited to twenty litres a car . "
            "the governor said repairs will take weeks . then all of Sevastopol lost power .")
    words = [{"w": w, "s": i * 0.4, "e": i * 0.4 + 0.3} for i, w in enumerate(text.split())]
    (P / "voice" / "words.json").write_text(json.dumps(words), encoding="utf-8")
    ends = [0.0, 4.0, 7.6, 11.2, 14.6]
    draws = ["arch bridge at night, Neptune missile trails hit the railway deck",
             "fuel pump readout counting to twenty litres with a LIMIT stamp",
             "faceless governor bust with name tag, repairs weeks chip",
             "Sevastopol skyline at night, every window going dark, power lines dead"]
    def scenes(over=None):
        over = over or {}
        out = []
        for i, d in enumerate(draws):
            sc = {"name": f"s{i}", "start": ends[i], "end": ends[i + 1], "kind": "graphic", "draw": d, "shows": d.split(", "),
                  "hooks": ["pop:" + text.split()[int(ends[i] / 0.4) + 1], "pop:" + text.split()[int(ends[i] / 0.4) + 2]]}
            sc.update(over.get(i, {}))
            out.append(sc)
        return out
    good = kit._geo_brief_rules(P, scenes(), words, 14.6)
    assert good == [], good
    bad = "\n".join(kit._geo_brief_rules(P, scenes({1: {"draw": ""}, 2: {"draw": "a tank rolling across a snowy field near trees"},
                                                       3: {"draw": draws[0]}, 0: {"tpl": "num"}}), words, 14.6))
    assert "s1: `draw` is missing" in bad and "s2: what it draws" in bad and "s3: draws nearly the same picture as s0" in bad
    assert "s0: uses tpl" in bad
    long = scenes({0: {"end": 9.0}, 1: {"start": 9.0}})
    assert "s0: 9.0s for one picture" in "\n".join(kit._geo_brief_rules(P, long, words, 14.6))
    body = "s.innerHTML = B.defs() + B.night({moon: [1500, 170]}) + B.bridge(960, 640, 1700, {broken: K.prog(t, 1, .8)}) + B.chip(1100, 500, '%s');"
    (P / "scenes" / "s0.html").write_text(body % "Railway side", encoding="utf-8")
    (P / "scenes" / "s3.html").write_text(body % "Sevastopol", encoding="utf-8")
    assert "s3: its scene file is s0's drawing with new labels" in "\n".join(kit._geo_brief_rules(P, scenes(), words, 14.6))


def test_map_fill_makes_country_and_region_shapes(tmp_path):
    from agent_kit import kit
    if not (ROOT / "map_scene" / "data" / "admin1.json.gz").exists():
        pytest.skip("no map data")
    r = kit.map_svg(str(tmp_path), "m", 30.5, 43.6, 40.5, 48.6, fill="Russia, Crimea, Nowhereland")
    svg = (tmp_path / "scenes" / "m.svg").read_text()
    assert 'id="f_russia" class="fill"' in svg and 'id="f_crimea" class="fill"' in svg
    assert "f_russia, f_crimea" in r and "Not found (try another spelling): Nowhereland" in r


def test_geo_brief_refuses_the_same_drawing_again_and_too_few_photos(tmp_path):
    """The same main drawing (a side-on bridge) twice in a row or in too many scenes is refused, each bridge view counts
    on its own, and real photos must be 10 %+ of a long video."""
    from agent_kit import kit
    P = tmp_path / "p"
    (P / "scenes").mkdir(parents=True)
    scenes = []
    for i in range(20):
        view = ["side", "low", "side", "top"][i % 4] if i < 6 else "none"
        body = f"s.innerHTML = B.defs() + B.bridge(960, 600, 2000, {{ view: '{view}' }});" if view != "none" else f"s.innerHTML = B.kremlin(0, {i});"
        (P / "scenes" / f"s{i}.html").write_text(body, encoding="utf-8")
        scenes.append({"name": f"s{i}", "start": i * 4.0, "end": i * 4.0 + 4.0, "kind": "graphic", "draw": f"scene number {i} drawn here"})
    probs = "\n".join(kit._geo_brief_rules(P, scenes, [], 80.0))
    assert "photos: 0 real photo/footage scenes" in probs
    assert "bridge:side as the scene before" not in probs                    # side, low, side, top: never twice in a row
    assert "s7: the same kremlin as the scene before" in probs              # 14 Kremlins in a row
    assert "variety: kremlin is drawn in 14 scenes" in probs and "variety: bridge:side" not in probs
    assert kit._hero_parts("B.bridge(1, 2, 3, { view: 'low' }) + B.map(M) fetch('/@scene/region.svg')") == {"bridge:low", "map:region"}


def test_small_print_pack_is_wired_and_drawn_only(tmp_path):
    """Small Print (old paper, cartoon cast, decrees, vintage maps) is offered everywhere a pack is chosen, wraps its scenes
    with sp.js + history_toon's cast, and shares the draw-per-line / no-repeat rules but needs no photos."""
    from agent_kit import kit, runner
    from ui import ai_director_section as S
    from ui import style_registry as R
    import agent_kit_mcp as M
    import studio_mcp
    pack = ROOT / "agent_kit" / "looks" / "small_print"
    for f in ("look.css", "palette.js", "sp.js", "README.md", "thumb.png", "preview.jpg", "sound.json", "sound/bed.opus",
              "fonts/Kalam-Bold.ttf", "fonts/Anton-Regular.ttf", "examples/plan.json"):
        assert (pack / f).exists(), f
    assert "small_print" in S.PACKS.values() and "small_print" in runner.PACKS and "small_print" in studio_mcp.AI_PACKS
    assert S.PRESETS["Small Print"] == "small_print" and R.BUILT_ON["Small Print"] == "AI Director"
    assert any("Small Print" in names for title, names in R.GROUPS if title == "Documentary")
    g = M.guide("small_print")
    assert "Your look pack: small_print" in g and "\n## 3D first" not in g and "THE HARD RULE" in g
    P = tmp_path / "p"
    (P / "scenes").mkdir(parents=True)
    (P / "plan.json").write_text(json.dumps({"look": "small_print"}), encoding="utf-8")
    (P / "scenes" / "a.html").write_text("window.renderAt = async (t) => {};", encoding="utf-8")
    page = kit._page(P / "scenes" / "a.html", P).read_text(encoding="utf-8")
    assert "small_print/sp.js" in page and "history_toon/person.js" in page
    scenes = []
    for i in range(20):
        body = "s.innerHTML = S.palace(t);" if i < 5 else f"s.innerHTML = S.note(1, 2, 'n{i}');"
        (P / "scenes" / f"s{i}.html").write_text(body, encoding="utf-8")
        scenes.append({"name": f"s{i}", "start": i * 4.0, "end": i * 4.0 + 4.0, "kind": "graphic", "draw": f"picture {i} of its line"})
    probs = "\n".join(kit._geo_brief_rules(P, scenes, [], 80.0, "small_print"))
    assert "photos:" not in probs and "depth:" not in probs
    assert "s1: the same palace as the scene before" in probs and "variety: palace is drawn in 5 scenes" in probs


def test_money_desk_pack_is_wired_and_drawn_per_line(tmp_path):
    """Money Desk (white finance, suited host) is offered everywhere a pack is chosen, wraps its scenes with md.js + host.js,
    and shares the draw-per-line / no-repeat rules (M.house in 5 scenes is too many) without asking for photos."""
    from agent_kit import kit, runner
    from ui import ai_director_section as S
    from ui import style_registry as R
    import agent_kit_mcp as M
    import studio_mcp
    pack = ROOT / "agent_kit" / "looks" / "money_desk"
    for f in ("look.css", "palette.js", "md.js", "host.js", "README.md", "fonts/Outfit-ExtraBold.ttf"):
        assert (pack / f).exists(), f
    assert "money_desk" in S.PACKS.values() and "money_desk" in runner.PACKS and "money_desk" in studio_mcp.AI_PACKS
    assert S.PRESETS["Money Desk"] == "money_desk" and R.BUILT_ON["Money Desk"] == "AI Director"
    assert any("Money Desk" in names for title, names in R.GROUPS if title == "Explainers")
    g = M.guide("money_desk")
    assert "Your look pack: money_desk" in g and "\n## 3D first" not in g and "THE HARD RULE" in g
    P = tmp_path / "p"
    (P / "scenes").mkdir(parents=True)
    (P / "plan.json").write_text(json.dumps({"look": "money_desk"}), encoding="utf-8")
    (P / "scenes" / "a.html").write_text("window.renderAt = async (t) => {};", encoding="utf-8")
    page = kit._page(P / "scenes" / "a.html", P).read_text(encoding="utf-8")
    assert "money_desk/md.js" in page and "money_desk/host.js" in page and "money_desk/look.css" in page
    scenes = []
    for i in range(20):
        body = "s.innerHTML = M.house(960, 900);" if i < 5 else f"s.innerHTML = M.pinNote(960, 150, 'n{i}');"
        (P / "scenes" / f"s{i}.html").write_text(body, encoding="utf-8")
        scenes.append({"name": f"s{i}", "start": i * 4.0, "end": i * 4.0 + 4.0, "kind": "graphic", "draw": f"picture {i} of its line"})
    probs = "\n".join(kit._geo_brief_rules(P, scenes, [], 80.0, "money_desk"))
    assert "photos:" not in probs and "depth:" not in probs
    assert "s1: the same house as the scene before" in probs and "variety: house is drawn in 5 scenes" in probs


def test_small_print_cold_open_rules(tmp_path):
    """small_print's first 45-60 s: a dated/numbered first line, 4+ hard facts, the question by 65 s, 2+ loops teased and
    paid off later, no act card before 40 s, no opening picture over 4.5 s."""
    from agent_kit import kit
    P = tmp_path / "p"
    (P / "scenes").mkdir(parents=True)
    slow = [{"w": w, "s": i * 0.5, "e": i * 0.5 + 0.4} for i, w in enumerate(("hello and welcome to the channel . today we look at a story " * 20).split())]
    (P / "scenes" / "s1.html").write_text("s.innerHTML = S.act(1, 'x');", encoding="utf-8")
    sc = [{"name": "s0", "start": 0, "end": 6, "kind": "graphic"}, {"name": "s1", "start": 6, "end": 90, "kind": "graphic"}]
    bad = "\n".join(kit._cold_open_rules(P, {"story": {}}, sc, slow, 90.0))
    for want in ("first picture's line has no date", "s1: an act card at 6s", "s0: 6.0s in the opening", "hard facts", "question_at",
                 "open loops"):
        assert want in bad, want
    fast = [{"w": w, "s": i * 0.5, "e": i * 0.5 + 0.4} for i, w in enumerate(
        ("On 30 March 1867 Russia sold 586,000 square miles for 7 million dollars to Washington . " * 12).split())]
    good = {"story": {"question_at": 30, "loops": [{"tease": "a war", "tease_at": 40, "payoff_at": 60}, {"tease": "a line", "tease_at": 42, "payoff_at": 80}]}}
    ok = [{"name": f"o{i}", "start": i * 4.0, "end": i * 4.0 + 4.0, "kind": "graphic"} for i in range(22)]
    assert kit._cold_open_rules(P, good, ok, fast, 88.0) == []


def test_money_desk_join_drops_ambience(tmp_path, monkeypatch):
    from agent_kit import kit
    (tmp_path / "plan.json").write_text('{"look": "money_desk", "scenes": []}')
    assert kit._plan_look(tmp_path) in kit.NO_AMBIENCE_LOOKS
    assert kit._plan_look(tmp_path) in kit.NO_MUSIC_LOOKS
    assert "no music, no ambience" in kit.HERE.joinpath("looks", "money_desk", "README.md").read_text()


def test_prep_desk_pack_is_money_desk_for_uk_prepping(tmp_path):
    """Prep Desk UK (white UK emergency-prep, the Money Desk host and look) is offered everywhere a pack is chosen, wraps its
    scenes with md.js + prep.js + its host, gets money_desk's README in its guide, draws per line and has no music/ambience."""
    from agent_kit import kit, runner
    from ui import ai_director_section as S
    from ui import style_registry as R
    import agent_kit_mcp as M
    import studio_mcp
    pack = ROOT / "agent_kit" / "looks" / "prep_desk"
    for f in ("look.css", "palette.js", "prep.js", "host.js", "README.md"):
        assert (pack / f).exists(), f
    assert "prep_desk" in S.PACKS.values() and "prep_desk" in runner.PACKS and "prep_desk" in studio_mcp.AI_PACKS
    assert S.PRESETS["Prep Desk UK"] == "prep_desk" and R.BUILT_ON["Prep Desk UK"] == "AI Director"
    assert any("Prep Desk UK" in names for title, names in R.GROUPS if title == "Explainers")
    assert any("Money Desk" in names for title, names in R.GROUPS if title == "Explainers")   # the older look stays
    g = M.guide("prep_desk")
    assert "Your look pack: prep_desk" in g and "The money_desk pack it builds on" in g and "\n## 3D first" not in g
    P = tmp_path / "p"
    (P / "scenes").mkdir(parents=True)
    (P / "plan.json").write_text(json.dumps({"look": "prep_desk"}), encoding="utf-8")
    (P / "scenes" / "a.html").write_text("window.renderAt = async (t) => {};", encoding="utf-8")
    page = kit._page(P / "scenes" / "a.html", P).read_text(encoding="utf-8")
    assert "money_desk/md.js" in page and "prep_desk/prep.js" in page and "prep_desk/host.js" in page and "prep_desk/look.css" in page
    assert "prep_desk" in kit.DRAW_PER_LINE and "prep_desk" in kit.NO_AMBIENCE_LOOKS and "prep_desk" in kit.NO_MUSIC_LOOKS
    scenes = []
    for i in range(20):
        body = "s.innerHTML = R.pylon(960, 900);" if i < 5 else f"s.innerHTML = M.pinNote(960, 150, 'n{i}');"
        (P / "scenes" / f"s{i}.html").write_text(body, encoding="utf-8")
        scenes.append({"name": f"s{i}", "start": i * 4.0, "end": i * 4.0 + 4.0, "kind": "graphic", "draw": f"picture {i} of its line"})
    probs = "\n".join(kit._geo_brief_rules(P, scenes, [], 80.0, "prep_desk"))
    assert "s1: the same pylon as the scene before" in probs and "variety: pylon is drawn in 5 scenes" in probs


def test_fed_case_pack_is_wired(tmp_path):
    """The true-crime federal case look (case-file cards, chips, subject files, auto captions) is offered everywhere a pack is chosen."""
    from agent_kit import kit, runner
    from ui import ai_director_section as S
    from ui import style_registry as R
    import agent_kit_mcp as M
    import studio_mcp
    pack = ROOT / "agent_kit" / "looks" / "fed_case"
    for f in ("look.css", "palette.js", "case.js", "README.md", "thumb.png", "preview.jpg", "sound.json", "sound/bed.opus",
              "fonts/Anton-Regular.ttf", "examples/plan.json"):
        assert (pack / f).exists(), f
    assert "fed_case" in S.PACKS.values() and "fed_case" in runner.PACKS and "fed_case" in kit._PACK_IMPORTS
    assert "fed_case" in kit.SHORT_FORM_NAMES and "fed_case" in kit.GRADES and "fed_case" in studio_mcp.AI_PACKS
    assert S.PRESETS["Fed Case Files"] == "fed_case" and R.BUILT_ON["Fed Case Files"] == "AI Director"
    assert any("Fed Case Files" in names for title, names in R.GROUPS if title == "Documentary")
    g = M.guide("fed_case")
    assert "Your look pack: fed_case" in g and "\n## 3D first" not in g
    P = tmp_path / "p"
    (P / "scenes").mkdir(parents=True)
    (P / "plan.json").write_text(json.dumps({"look": "fed_case", "brand": "My Channel"}), encoding="utf-8")
    (P / "scenes" / "a.html").write_text("window.renderAt = async (t) => {};", encoding="utf-8")
    page = kit._page(P / "scenes" / "a.html", P).read_text(encoding="utf-8")
    assert "fed_case/case.js" in page and 'window.BRAND = "My Channel"' in page and "F.chrome(t)" in page


def test_fed_case_news_clips_not_stock(tmp_path):
    """fed_case footage is real TV news: captions are read without the rolling repeats, only real outlets are taken,
    and check_plan refuses a film whose footage is mostly stock or reuses one news moment."""
    from agent_kit import kit
    vtt = tmp_path / "a.en.vtt"
    vtt.write_text("WEBVTT\n\n00:00:01.000 --> 00:00:03.000\nseven officers were\n\n00:00:03.000 --> 00:00:05.000\nseven officers were\n"
                   "indicted &gt;&gt; today\n\n00:00:05.000 --> 00:00:07.000\nindicted &gt;&gt; today\nin Baltimore\n", encoding="utf-8")
    said = " ".join(t for _, _, t in kit._vtt_segments(vtt))
    assert said == "seven officers were indicted today in Baltimore"
    for chan in ("WMAR-2 News", "WJZ", "CBS News", "The Baltimore Sun", "Associated Press"):
        assert kit._NEWS_CHANNEL.search(chan) and kit._NEWS_OUTLET.search(chan) and not kit._GENERIC_NEWS.search(chan), chan
    for chan in ("Breaking News", "Latest News Today", "USA News"):
        assert kit._GENERIC_NEWS.search(chan), chan
    assert kit._NOT_NEWS.search("FBI Arrests 7 Cops — The True Story Behind We Own This City documentary")
    P = tmp_path / "p"
    (P / "media").mkdir(parents=True)
    (P / "media" / "news.json").write_text(json.dumps({"n1.mp4": {"channel": "WJZ"}}), encoding="utf-8")
    sc = [{"name": "a", "kind": "footage", "media": "media/n1.mp4"}, {"name": "b", "kind": "footage", "media": "media/stock_pexels1.mp4"},
          {"name": "c", "kind": "footage", "media": "media/stock_pexels2.mp4"}, {"name": "d", "kind": "graphic"}]
    probs = " | ".join(kit._fed_case_rules(P, sc))
    assert "2 of 3 footage scenes are stock" in probs
    probs = " | ".join(kit._fed_case_rules(P, [sc[0], {"name": "e", "kind": "footage", "media": "media/n1.mp4"}]))
    assert "e: the same news clip as a" in probs and "are stock" not in probs
    import agent_kit_mcp as M
    assert "news" in M.TOOLS and "line" in M.TOOLS["news"][2]


def test_fed_case_sound_bites_score_and_voice(tmp_path):
    """Real people speak inside the film: a bite moves every later word, its captions are the checked words, its lips are checked;
    the score covers the film; one narrator's paragraphs are separate takes; the new parts are in the pack."""
    import wave
    import numpy as np
    from agent_kit import kit, score, voices
    P = tmp_path / "p"
    (P / "voice").mkdir(parents=True)
    (P / "clips").mkdir()

    def tone(f, secs, hz):
        x = (0.2 * np.sin(np.arange(int(48000 * secs)) * 2 * np.pi * hz / 48000) * 32767).astype("<i2")
        with wave.open(str(f), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes(x.tobytes())
    tone(P / "voice.wav", 4, 200)
    tone(P / "talk.wav", 6, 300)
    (P / "talk.words.json").write_text(json.dumps([{"w": "I", "s": 1.1, "e": 1.3}, {"w": "was", "s": 1.3, "e": 1.6}, {"w": "concentrated.", "s": 1.6, "e": 2.6}]), encoding="utf-8")
    (P / "voice" / "words.json").write_text(json.dumps([{"w": "She", "s": 0.1, "e": 0.5}, {"w": "spoke.", "s": 0.6, "e": 1.5}, {"w": "He", "s": 2.2, "e": 2.6}, {"w": "ran.", "s": 2.7, "e": 3.5}]), encoding="utf-8")
    (P / "voice" / "sentences.json").write_text(json.dumps({"voice": str(P / "voice.wav"), "duration": 4.0, "sentences": [
        {"n": 1, "start": 0.1, "end": 1.5, "text": "She spoke."}, {"n": 2, "start": 2.2, "end": 3.5, "text": "He ran."}]}), encoding="utf-8")
    heard = score._reword([{"w": "I", "s": 0.1, "e": 0.3}, {"w": "was", "s": 0.3, "e": 0.6}, {"w": "concentrated.", "s": 0.6, "e": 1.6}], "I was then incarcerated.")
    assert [h["w"] for h in heard] == ["I", "was", "then", "incarcerated."] and heard[-1]["e"] == 1.6 and heard[1]["s"] == 0.3
    prof = json.loads((ROOT / "agent_kit" / "looks" / "fed_case" / "sound.json").read_text(encoding="utf-8"))
    plan = {"look": "fed_case", "scenes": [{"name": "a", "start": 0, "end": 40}, {"name": "b", "start": 40, "end": 52, "tpl": "chapter"}]}
    assert [c["at"] for c in score.cues(plan, prof)] == [0, 40]
    made = [{"at": 2.0, "end": 5.0, "media": "src/n1.mp4", "media_start": 30.0, "after": 1, "text": "I was."}]
    (P / "voice" / "sentences.json").write_text(json.dumps({"bites": made}), encoding="utf-8")
    sc = {"name": "b1", "kind": "footage", "media": "src/n1.mp4", "bite": True, "start": 1.9, "end": 5.1, "media_start": 29.9}
    assert "lips" not in " ".join(kit._fed_case_rules(P, [sc]))
    assert "lips and sound do not match" in " ".join(kit._fed_case_rules(P, [{**sc, "media_start": 31.0}]))
    turns = voices.parse("@cast\nNarrator = casefile\n@end\nHe was a cop.\n\nThen he took the bag.\n")["turns"]
    assert len(turns) == 2 and "casefile" in voices.STYLED
    js = (ROOT / "agent_kit" / "looks" / "fed_case" / "case.js").read_text(encoding="utf-8")
    for part in ("back", "newsFrame", "leak", "titleWall", "checklist", "lineup", "crowd", "timeline", "receipt", "wiretap", "street", "camHud", "mapCam", "mapPin", "route"):
        assert f"export function {part}(" in js or f"export const {part} " in js, part
    import agent_kit_mcp as M
    assert "bites" in M.TOOLS and "inset" in M.TOOLS["scene"][2]


def test_payback_pack_is_wired(tmp_path):
    """Payback Stories (cartoon neighbour-justice) is offered everywhere a pack is chosen, and its page draws the captions."""
    from agent_kit import kit, runner
    from ui import ai_director_section as S
    from ui import style_registry as R
    import agent_kit_mcp as M
    import studio_mcp
    pack = ROOT / "agent_kit" / "looks" / "payback"
    for f in ("look.css", "palette.js", "set3d.js", "actor.js", "pay.js", "README.md", "thumb.png", "preview.jpg", "sound.json", "sound/bed.opus",
              "fonts/Anton-Regular.ttf", "fonts/Outfit-ExtraBold.ttf", "examples/plan.json", "examples/common.js"):
        assert (pack / f).exists(), f
    assert "payback" in S.PACKS.values() and "payback" in runner.PACKS and "payback" in kit._PACK_IMPORTS
    assert "payback" in kit.SHORT_FORM_NAMES and "payback" in kit.GRADES and "payback" in studio_mcp.AI_PACKS
    assert S.PRESETS["Payback Stories"] == "payback" and R.BUILT_ON["Payback Stories"] == "AI Director"
    assert any("Payback Stories" in names for title, names in R.GROUPS if title == "Stories")
    g = M.guide("payback")
    assert "Your look pack: payback" in g and "\n## 3D first" not in g
    P = tmp_path / "p"
    (P / "scenes").mkdir(parents=True)
    (P / "plan.json").write_text(json.dumps({"look": "payback"}), encoding="utf-8")
    (P / "scenes" / "a.html").write_text("window.renderAt = async (t) => {};", encoding="utf-8")
    page = kit._page(P / "scenes" / "a.html", P).read_text(encoding="utf-8")
    assert "payback/set3d.js" in page and "V.chrome(t)" in page


def test_payback_script_speakers_and_prices(tmp_path):
    """Speaker tags give each person a voice and never reach the spoken text; misheard prices come back from the script."""
    from agent_kit import voices
    src = tmp_path / "s.txt"
    src.write_text("@cast\nPreston = roger, rate +6%\n@end\nPreston: Turn it back on!\nRuth (woman): He did it.\n[DAY 1]\n"
                   "My power bill came. $412. It's usually $90.\nOne rule: touch nothing.\n", encoding="utf-8")
    p = voices.split(src, tmp_path)
    assert [t["who"] for t in p["turns"]] == ["Preston", "Ruth", "Narrator"]
    spoken = (tmp_path / "script.txt").read_text(encoding="utf-8")
    assert "Preston" not in spoken and "@cast" not in spoken and "DAY 1" not in spoken and "One rule: touch nothing." in spoken
    cast = voices.assign(p, voices.VOICES["andrew"])
    assert cast["Preston"]["voice"] == voices.VOICES["roger"] and cast["Preston"]["rate"] == "+6%"
    assert cast["Ruth"]["voice"] in {voices.VOICES[n] for n in voices._WOMEN} and len({c["voice"] for c in cast.values()}) == 3
    heard = "Turn it back on! He did it. My power bill came. For $112. It's usually 90. One rule, touch nothing.".split()
    words = voices.tag_words([{"w": w, "s": i * 0.5, "e": i * 0.5 + 0.4} for i, w in enumerate(heard)], p["turns"])
    text = " ".join(w["w"] for w in words)
    assert "$412." in text and "$112" not in text and "For" not in text
    assert words[0]["who"] == "Preston" and words[4]["who"] == "Ruth" and words[-1]["who"] == "Narrator"
    assert all(a["s"] <= b["s"] for a, b in zip(words, words[1:]))


def test_payback_rules():
    from agent_kit import kit
    base = {"kind": "graphic", "place": "yard", "who": ["Gus"]}
    words = [{"w": "x", "s": 6 + i * 0.2, "e": 6.1 + i * 0.2, "who": "Preston"} for i in range(6)]
    sc = [{**base, "name": "a", "start": 0, "end": 3, "shot": "wide"}, {**base, "name": "b", "start": 3, "end": 6, "shot": "wide"},
          {**base, "name": "c", "start": 6, "end": 12, "shot": "close"}, {**base, "name": "d", "start": 12, "end": 15}]
    probs = " | ".join(kit._payback_rules(sc, words, 15))
    assert "b: the same shot" in probs and "c: 6.0s on one shot" in probs and "Preston is speaking" in probs and "d: give it `shot`" in probs
    assert any("cold open" in p for p in kit._payback_rules(sc, [], 600))


def test_payback_paint_cast_tool(tmp_path):
    """The app's own AI run can paint a new story's cast: the tool is there, cuts poses, and never prints on the JSON-RPC channel."""
    import contextlib
    import io
    import json as _j

    from PIL import Image, ImageDraw

    import agent_kit_mcp as M
    from agent_kit import runner
    assert "paint_cast" in M.TOOLS and "paint_cast" in runner.PACKS["payback"][1] and "paint_cast" in M.guide("payback")
    poses = [["stand_calm", "a"], ["stand_calm_talk", "b"], ["walk_a", "c"], ["point_calm", "d"]]
    (tmp_path / "cast_art.json").write_text(_j.dumps({"dana": {"look": "x", "sheets": [poses]}}))
    (tmp_path / "cast").mkdir()
    im = Image.new("RGB", (800, 400), (0, 255, 0))
    for i in range(4):
        ImageDraw.Draw(im).rectangle((40 + i * 200, 40, 140 + i * 200, 360), fill=(120, 40, 140), outline=(0, 0, 0), width=4)
    im.save(tmp_path / "cast" / "dana_1.png")              # already painted: Flow must not be asked
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        msg = M.paint_cast(str(tmp_path))
    assert buf.getvalue() == "" and "dana 4" in msg and "NOT PAINTED" not in msg and (tmp_path / "cast" / "check.jpg").exists()
    art = _j.loads((tmp_path / "scenes" / "cast" / "art.js").read_text().split("=", 1)[1].rstrip().rstrip(";"))
    assert set(art["dana"]) == {p for p, _ in poses} and abs(art["dana"]["stand_calm"]["h"] - 400) < 2
    af = tmp_path / "scenes" / "cast" / "art.js"
    old, before = af.read_text(), af.stat().st_mtime_ns
    M.paint_cast(str(tmp_path))
    assert af.stat().st_mtime_ns == before                 # nothing repainted: clips stay valid
    ImageDraw.Draw(im).rectangle((60, 60, 100, 100), fill=(250, 200, 0))
    im.save(tmp_path / "cast" / "dana_1.png")
    M.paint_cast(str(tmp_path))
    assert af.read_text() != old                           # repainted, same size: scenes are drawn again
    px = Image.open(tmp_path / "scenes" / "cast" / "dana_stand_calm.png")
    assert px.mode == "RGBA" and px.getpixel((px.width // 2, px.height // 2)) == (120, 40, 140, 255)


def test_payback_natural_voices(tmp_path, monkeypatch):
    """Natural voices: one steady gain per person (no loudnorm), acted sounds stay out of the captions, kept pieces are not read again."""
    import re
    import subprocess as sp

    from agent_kit import voices as V
    t = tmp_path / "in.txt"
    t.write_text("@cast\nPreston = guy\n@end\nHe looked at me.\nPreston: [laugh] Send me a bill. [DAY 2]\nSo I did.\n")
    p = V.parse(t.read_text())
    assert p["turns"][1] == {"who": "Preston", "text": "Send me a bill.", "say": "[laugh] Send me a bill."}
    asked = []

    def fake(turns, cast, keep, log):
        out = []
        for i, x in enumerate(turns):
            f = tmp_path / f"p{i}.wav"
            sp.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=f=220:d=1:sample_rate=24000,volume={'-20' if x['who'] == 'Preston' else '-6'}dB", str(f)], check=True)
            out.append((i, f))
            asked.append(x["who"])
        return out
    monkeypatch.setattr(V, "_natural", fake)
    out = V.make(t, tmp_path, log=lambda *_: None, engine="natural")
    assert asked == ["Narrator", "Preston", "Narrator"] and out.exists()
    lv = []
    for at in (0.2, 1.5, 2.7):                     # both people end at the same level
        r = sp.run(["ffmpeg", "-hide_banner", "-ss", str(at), "-t", "0.5", "-i", str(out), "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr
        lv.append(float(re.search(r"mean_volume: (-?[\d.]+)", r).group(1)))
    assert max(lv) - min(lv) < 1.5, lv
    import inspect
    assert "loudnorm=" not in inspect.getsource(V.make)


def test_payback_numbers_are_spelled_and_checked(tmp_path, monkeypatch):
    """The natural voice misread "$412" as 424, and the captions (script words) hid it."""
    from types import SimpleNamespace as O

    import whisper_backend
    from agent_kit import voices as V
    for a, b in {"a $9 timer": "a nine-dollar timer", "It was $412. Usually $90 a month": "It was four hundred twelve dollars. Usually ninety dollars a month",
                 "$8.99.": "eight ninety-nine.", "a $3.5 million fine": "a three point five million dollar fine", "in 2019": "in twenty nineteen",
                 "at 9:30, call 911": "at nine thirty, call nine one one", "12% of 1,250": "twelve percent of one thousand two hundred fifty",
                 "unit 12B": "unit 12B"}.items():
        assert V.spell_numbers(a) == b
    turns = [{"who": "Narrator", "text": "The bill came. $412. Usually $90."}]
    monkeypatch.setattr(whisper_backend, "transcribe", lambda *a, **k: ([O(text="The bill came, $424. Usually $90.")], None))
    assert V._wrong_numbers(turns, [(0, tmp_path / "a.wav")]) == {0: [412.0]}
    monkeypatch.setattr(whisper_backend, "transcribe", lambda *a, **k: ([O(text="The bill came, $412. Usually ninety dollars.")], None))
    assert V._wrong_numbers(turns, [(0, tmp_path / "a.wav")]) == {}
    turns[0]["text"] = "One timer. $8.99."
    for said, ok in (("One timer. 899.", True), ("One timer, eight ninety-nine.", True), ("One timer. $8.99", True), ("One timer. $9.89", False)):
        monkeypatch.setattr(whisper_backend, "transcribe", lambda *a, _s=said, **k: ([O(text=_s)], None))
        assert (V._wrong_numbers(turns, [(0, tmp_path / "a.wav")]) == {}) is ok, said


def test_payback_episode_checks(tmp_path):
    """Episode 1's faults: the bill left the screen while it was read, a grin on a sad line, a scripted card skipped, a 1 GB file."""
    from agent_kit import kit
    said = "Final scoreboard: forty thousand for a launch, thirty-five hundred in fines, and twenty-four hundred fifty in tow. Forty-five thousand, nine hundred fifty dollars."
    words = [{"w": w, "s": 1 + i * 0.4, "e": 1.3 + i * 0.4, "who": "Narrator"} for i, w in enumerate(said.split())]
    assert [[q["v"] for q in r] for r in kit._scoreboards(words)] == [[40000, 3500, 2450, 45950]]
    base = {"kind": "graphic", "place": "yard", "who": []}
    cut = [{**base, "name": "a", "start": 0, "end": 5, "shot": "card", "hero": True, "hooks": ["punch:x"] * 3}, {**base, "name": "b", "start": 5, "end": 13, "shot": "close", "who": ["Gus"], "mood": "win"}]
    assert any(p.startswith("b: 2,450 is read out") for p in kit._payback_rules(cut, words, 13))
    whole = [{**base, "name": "a", "start": 0, "end": 13, "shot": "card", "hero": True, "hooks": ["punch:x"] * 5}]
    assert not kit._payback_rules(whole, words, 13)
    w2 = [{"w": w, "s": i * 0.3, "e": i * 0.3 + 0.2} for i, w in enumerate("We rebuilt it the summer before he passed.".split())]
    one = {**base, "name": "c", "start": 0, "end": 3, "shot": "close", "who": ["Gus"]}
    assert any("sad line" in p for p in kit._payback_rules([{**one, "mood": "funny"}], w2, 3)) and not kit._payback_rules([{**one, "mood": "sad"}], w2, 3)
    assert any("give it `mood`" in p for p in kit._payback_rules([one], w2, 3))
    (tmp_path / "script_tagged.txt").write_text("We rebuilt it\n[SPLIT-SCREEN RECEIPT: $28 vs $30,000]\nthe summer before he passed.\n")
    (tmp_path / "script.txt").write_text("We rebuilt it the summer before he passed.")
    assert kit._noted_cards(tmp_path, [{**one, "mood": "sad"}], w2) and not kit._noted_cards(tmp_path, whole, w2)
    assert kit.EXPORT_CRF["payback"] == 21
    (tmp_path / "look").mkdir()
    (tmp_path / "look" / "audit.json").write_text(json.dumps({"time": 9e9, "must": ["a: the phone is empty"]}))
    assert "the phone is empty" in kit._audit_ok(tmp_path)


def test_payback_voice_reads_hard_words(tmp_path):
    from agent_kit import voices as V
    for a, b in {"Drop my G-Wagon at 6:15 AM.": "Drop my Gee-Wagon at six fifteen A M.", "§44-112: $250/day": "Section forty-four dash one twelve: two hundred fifty dollars a day",
                 "The HOA filmed it in 4K.": "The H O A filmed it in four K.", "at seven A.M., billed": "at seven A M, billed", "I am here": "I am here"}.items():
        assert V.spoken(a) == b
    p = V.parse("@say\nVale = vail\n@end\nMr. Vale called the HOA.\n")
    assert p["turns"][0]["text"] == "Mr. Vale called the HOA." and V.spoken("Mr. Vale", p["say_as"]) == "Mr. vail"


def _case_project(tmp_path):
    P = tmp_path / "case"
    for d in ("voice", "scenes", "media/paint", "src"):
        (P / d).mkdir(parents=True, exist_ok=True)
    text = ("The FBI paid 1400 dollars a month. The island begins here tonight. Officers carried guns and "
            "bricks across the room while hidden cameras recorded everything they said about money").split()
    words = [{"w": w, "s": round(0.2 + i * 0.6, 3), "e": round(0.7 + i * 0.6, 3)} for i, w in enumerate(text)]
    (P / "voice" / "words.json").write_text(json.dumps(words), encoding="utf-8")
    (P / "voice" / "sentences.json").write_text(json.dumps({"duration": 17.6, "sentences": [], "bites": []}), encoding="utf-8")
    (P / "media" / "paint" / "cash.png").write_bytes(b"x")
    cards = [{"card": "number", "name": "a", "say": "The FBI paid", "value": 1400, "pre": "$", "label": "A MONTH", "on": "1400", "back": "cash"},
             {"card": "chapter", "name": "b", "say": "The island", "text": "THE ISLAND"},
             {"card": "picture", "name": "c", "say": "Officers carried", "picture": "cash", "chip": "GUNS </script>", "hooks": ["slam:bricks", "pop:never"]}]
    return P, cards


def test_fed_case_cards_json_builds_the_film(tmp_path):
    """One row per scene makes the plan and every page; a wrong row is reported and nothing is written; an unchanged page is left alone."""
    from agent_kit import case_cards
    P, cards = _case_project(tmp_path)
    save = lambda c: (P / "cards.json").write_text(json.dumps({"cards": c}), encoding="utf-8")      # noqa: E731
    save([*cards, {"card": "picture", "name": "d", "say": "words never spoken", "picture": "missing"}, {"card": "quote", "name": "e", "say": "about money", "text": "x", "back": "cash"}])
    said = case_cards.build(str(P))
    assert "does not say 'words never spoken'" in said and "missing.png" in said and 'e: a quote needs its "source"' in said
    assert not (P / "plan.json").exists()
    save(cards)
    assert "scenes" in case_cards.build(str(P))
    S = json.loads((P / "plan.json").read_text(encoding="utf-8"))["scenes"]
    assert [s["name"] for s in S][:3] == ["a", "b", "c_p1"] and S[0]["start"] == 0 and S[-1]["part_of"] == "c"
    assert all(abs(x["end"] - y["start"]) < 0.002 for x, y in zip(S, S[1:])) and all(len(s["hooks"]) >= 2 for s in S)
    assert not any("never" in h for s in S for h in s["hooks"]) and any("slam:bricks" in s["hooks"] for s in S)
    page = P / "scenes" / "c_p1.html"
    assert "</script>" not in page.read_text(encoding="utf-8") and "K.when(" not in page.read_text(encoding="utf-8")
    before = page.stat().st_mtime_ns
    assert "0 page(s) new or changed" in case_cards.build(str(P)) and page.stat().st_mtime_ns == before


def test_fed_case_names_on_news_footage(tmp_path):
    """An official's name never sits over pictures of somebody else; a voice over a photo has no lips to match."""
    from agent_kit import kit
    P, _ = _case_project(tmp_path)
    (P / "scenes" / "n.html").write_text("// overlay\nh.innerHTML = F.newsFrame({ who: 'ERIC HOLDER', role: '' });", encoding="utf-8")
    (P / "scenes" / "m.html").write_text("// overlay\nh.innerHTML = F.newsFrame({ who: '', role: 'CITY LAWYER' });", encoding="utf-8")
    s = {"name": "n", "kind": "footage"}
    assert "set \"on_screen\"" in kit._name_plates(P, [s])[0]
    assert "VOICE: ERIC HOLDER" in kit._name_plates(P, [{**s, "on_screen": "others"}])[0]
    assert not kit._name_plates(P, [{**s, "on_screen": "speaker"}, {"name": "m", "kind": "footage"}, {**s, "who": "VOICE: ERIC HOLDER", "on_screen": "others"}])
    made = [{"at": 2.0, "end": 5.0, "media": "src/n1.mp4", "media_start": 30.0, "after": 1, "text": "I was."}]
    (P / "voice" / "sentences.json").write_text(json.dumps({"bites": made}), encoding="utf-8")
    assert not kit._fed_case_rules(P, [{"name": "p", "kind": "graphic", "bite": True, "start": 1.9, "end": 5.1}])


def test_fed_case_packaging_and_foreign_voices(tmp_path):
    """Chapters come from the plan, titles and tags keep YouTube's limits, a thumbnail is never BREAKING, and a foreign voice gets English captions."""
    import pytest
    import agent_kit_mcp as M
    from agent_kit import case_pack, score
    P, _ = _case_project(tmp_path)
    (P / "plan.json").write_text(json.dumps({"scenes": [{"name": "a", "start": 0, "end": 70}, {"name": "b", "start": 70.4, "end": 200, "tpl": "chapter", "shows": ["THE ISLAND"]},
                                                        {"name": "c", "start": 200, "end": 400, "tpl": "chapter", "chapter": "The Trial"}]}), encoding="utf-8")
    good = "FBI Busts 89 Puerto Rico Officers — Every Drug Deal They Guarded Was Fake"
    make = lambda t=good, tags=("fbi",): case_pack.metadata(str(P), [t], "Text.", ["https://www.justice.gov/x"], list(tags), "Fair?", opening="The Raid")      # noqa: E731
    out = make()
    assert "0:00 The Raid\n1:10 THE ISLAND\n3:20 The Trial" in out and "pattern" not in out and "join the film first" in out
    assert "does not follow the channel's pattern" in make("The Shocking Truth About Police")
    for bad in ("BREAKING: " + good, good + " x" * 40):
        with pytest.raises(ValueError):
            make(bad)
    with pytest.raises(ValueError):
        make(tags=["police corruption case"] * 30)
    for lead, shock in (("BREAKING", "FBI raid"), ("one two three four", "five six seven")):
        with pytest.raises(ValueError):
            case_pack.thumbnail(str(P), "cash", lead, shock)
    caps = score._spread("Today is a sad day.", 3.0)
    assert " ".join(w["w"] for w in caps) == "Today is a sad day." and caps[-1]["e"] <= 3 and all(a["e"] <= b["s"] for a, b in zip(caps, caps[1:]))
    assert {"build_cards", "thumbnail", "youtube_text"} <= set(M.TOOLS) and "cards.json" in M.guide("fed_case")
