"""You Story: a low-cost AI writes rows, the code checks them and makes the shots, pictures list and sounds."""
import json
from pathlib import Path

import pytest

from agent_kit import you_story as Y

ROOT = Path(__file__).resolve().parent
LINE = "Every morning grandpa makes tea. He throws the teapot at you. It weighs eleven kilos. You catch it and you smile."


def project(tmp_path, **change):
    P = tmp_path / "p"
    (P / "voice").mkdir(parents=True, exist_ok=True)
    words = [{"w": w, "s": round(i * 0.4, 2), "e": round(i * 0.4 + 0.35, 2)} for i, w in enumerate(LINE.split())]
    end = words[-1]["e"]
    (P / "voice" / "words.json").write_text(json.dumps(words))
    (P / "voice" / "sentences.json").write_text(json.dumps({"voice": "v.mp3", "duration": end, "sentences": [{"end": end}]}))
    story = {"people": {"grandpa": {"skin": "lavender", "hair": "sides silver", "hat": "cap olive", "wear": "cardigan mustard", "extras": "glasses, moustache"}},
             "places": {"kitchen": {"draw": "a cosy country kitchen with navy cabinets, a stove and a big window"}},
             "things": {"teapot": {"draw": "a big round iron teapot", "size": 0.35, "made": "metal"}},
             "shots": [{"at": "Every morning grandpa", "shot": "wide", "place": "kitchen", "who": "grandpa: carry teapot, plan; you: sit", "with": "table"},
                       {"at": "He throws the", "shot": "low", "who": "grandpa: throws the teapot, angry"},
                       {"at": "It weighs eleven", "thing": "teapot", "text": "11 KG", "move": "come"},
                       {"at": "You catch it", "shot": "hand", "who": "you: catch teapot"},
                       {"at": "and you smile", "shot": "close", "who": "you: stand, smug"}]}
    story.update(change)
    (P / "story.json").write_text(json.dumps(story))
    return P, story


def test_right_story_becomes_shots_on_the_words(tmp_path):
    P, _ = project(tmp_path)
    said = Y.check(str(P))
    assert said.startswith("OK"), said
    film = json.loads((P / "film.json").read_text())
    S = film["shots"]
    assert S[0]["a"] == 0 and all(abs(a["b"] - b["a"]) < 1e-6 for a, b in zip(S, S[1:])) and S[-1]["b"] == film["end"]
    assert all(abs(s["a"] * 30 - round(s["a"] * 30)) < 0.01 for s in S)                      # cuts sit on frames
    throw = next(s for s in S if s["who"] and s["who"][0]["do"] == "throw")
    assert throw["who"][0]["thing"] == "teapot" and throw["kind"] == "low"
    assert next(s for s in S if s["kind"] == "thing")["text"] == "11 KG"
    ev = Y.events(film)
    assert {"swish", "metal", "boom"} <= {n for _, n, _ in ev} and all(0 <= t < film["end"] for t, _, _ in ev)
    assert {n for _, n, _ in ev} <= set(Y.sounds())


def test_every_mistake_is_named(tmp_path):
    P, st = project(tmp_path)
    sh = st["shots"]
    sh[1]["who"], sh[2]["text"], sh[3]["who"], sh[4]["at"] = "granpa: throw teapot", "12 KG", "you: catch kettle, hapy", "and you laugh"
    (P / "story.json").write_text(json.dumps(st))
    said = Y.check(str(P))
    for part in ('did you mean "grandpa"', "text shows 12", '"kettle" is not in things', '"hapy" is not an action or a feeling', "not spoken after the last shot"):
        assert part in said, part
    assert not (P / "film.json").exists()
    P, st = project(tmp_path)
    st["shots"][2] = {"at": "It weighs eleven", "shot": "close", "who": "grandpa: laugh"}
    (P / "story.json").write_text(json.dumps(st))
    assert "write 11 in" in Y.check(str(P))
    (P / "story.json").write_text("{oops")
    with pytest.raises(ValueError, match="not valid JSON"):
        Y.check(str(P))


def test_loose_wording_is_understood(tmp_path):
    P, st = project(tmp_path)
    st["people"]["grandpa"]["also"] = ["old man"]
    st["things"]["teapot"]["also"] = ["kettle"]
    st["shots"][1]["who"], st["shots"][3]["who"], st["shots"][4]["who"] = "old man: throws right the kettle, furious", "you: catching teapot to the left", "you: pull grandpa left; grandpa: stare back"
    (P / "story.json").write_text(json.dumps(st))
    said = Y.check(str(P))
    assert said.startswith("OK"), said
    S = json.loads((P / "film.json").read_text())["shots"]
    assert S[-1]["who"][0]["face"] == -1 and S[-1]["who"][1]["back"] == 1


def test_many_rows_are_fixed_in_one_step(tmp_path):
    P, st = project(tmp_path)
    (P / "story.json").write_text(json.dumps({**st, "shots": st["shots"][:3]}))
    (P / "shots_1.json").write_text(json.dumps(st["shots"][3:]))
    said = Y.fix(str(P), json.dumps([{"row": 4, "at": "You catch it", "shot": "hand", "who": "you: catch pan"}, {"after": 1, "at": "makes tea", "shot": "close", "who": "grandpa: smile"}, {"row": 5, "delete": True}]),
                 json.dumps({"pan": {"draw": "a small black pan", "size": 0.2, "also": ["teapot"]}}))
    a, b = json.loads((P / "story.json").read_text()), json.loads((P / "shots_1.json").read_text())
    assert [x["at"] for x in a["shots"]] == ["Every morning grandpa", "makes tea", "He throws the", "It weighs eleven"] and "pan" in a["things"]
    assert len(b) == 1 and b[0]["who"] == "you: catch pan" and "row" not in b[0] and said
    before = (P / "story.json").read_text()
    assert "Nothing was changed" in Y.fix(str(P), '[{"row": 99, "at": "x"}]') and "Nothing was changed" in Y.fix(str(P), "[oops") and (P / "story.json").read_text() == before


def test_what_is_said_must_be_seen_and_long_rows_are_cut(tmp_path):
    P, st = project(tmp_path)
    st["shots"] = [{"at": "Every morning", "shot": "wide", "place": "kitchen", "who": "you: sit"}, {"at": "makes tea", "who": "you: walk"}, {"at": "It weighs", "shot": "sign", "text": "11 KG"}, {"at": "You catch", "who": "you: jump"}]
    (P / "story.json").write_text(json.dumps(st))
    said = Y.check(str(P))
    assert 'the voice says "grandpa" but grandpa is not in the picture' in said and 'says "teapot"' in said
    rows = [{"i": 1, "tag": "", "w": 0, "a": 0.0, "b": 6.0, "kind": "medium", "place": "kitchen", "places": None, "who": [{"id": "you", "do": "hold", "thing": "teapot", "feel": "calm", "face": 0}], "with": [], "thing": "",
             "text": "", "on": "", "move": "", "fx": [], "crowd": {}, "cam": "", "said": [{"w": "x", "s": i * 0.4} for i in range(15)]}]
    S = Y._cut(rows, [], 6.0, {"you": {}}, {"kitchen": {}}, {"teapot": {"made": "metal"}})["shots"]
    assert len(S) == 3 and S[1]["kind"] == "hand" and max(s["b"] - s["a"] for s in S) < 3.2


def test_pictures_are_painted_once_and_kept(tmp_path, monkeypatch):
    from PIL import Image, ImageDraw
    monkeypatch.setattr(Y, "LIB", tmp_path / "lib")
    P, _ = project(tmp_path)
    Y.check(str(P))
    film = json.loads((P / "film.json").read_text())
    need = dict(Y._needs(P, film))
    assert {"kitchen_wide", "o_teapot"} <= set(need) and "o_table" not in need and "no people" in need["kitchen_wide"]
    im = Image.new("RGB", (400, 300), "white")
    ImageDraw.Draw(im).ellipse([100, 80, 300, 260], fill="#205060", outline="black", width=6)
    im.save(tmp_path / "pot.png")
    Y.cutout(tmp_path / "pot.png", tmp_path / "pot.webp")
    cut = Image.open(tmp_path / "pot.webp")
    assert cut.mode == "RGBA" and cut.width < 210 and cut.getpixel((0, 0))[3] == 0 and cut.getpixel((100, 90))[3] == 255
    (tmp_path / "lib").mkdir()
    Y._key(need["o_teapot"]).write_bytes((tmp_path / "pot.webp").read_bytes())                # an earlier film painted it
    assert "o_teapot" not in dict(Y._needs(P, film)) and Y._file(P, "o_teapot").exists()


def test_every_word_of_the_guide_is_known():
    guide = (Y.LOOK / "README.md").read_text(encoding="utf-8")
    engine = (Y.LOOK / "engine.js").read_text(encoding="utf-8") + (Y.LOOK / "gfx.js").read_text(encoding="utf-8").replace("KIND.race = (", "race: (").replace("const freeze = (", "freeze: (") + (Y.LOOK / "stage.js").read_text(encoding="utf-8").replace("const old = (", "old: (")
    for w in (*Y.MARKS, *Y.CUTS, *Y.ACTS, *Y.FEEL, *Y.FX, *Y.MOVES, *Y.SIGNS, *Y.SHOTS, *Y.HAIR, *Y.HATS, *Y.WEAR, *Y.MADE, *Y.COLOURS):
        assert w in guide or w == "gray", w
    for w in Y.ACTS:
        assert f"{w}: (e)" in engine, w
    for w in (*Y.FX, *Y.SIGNS, *Y.SHOTS):
        assert w == "shake" or f"{w}: (" in engine, w


def test_you_story_is_wired(tmp_path):
    import agent_kit_mcp as M
    import studio_mcp
    from agent_kit import runner
    from ui import ai_director_section as S
    from ui import style_registry as R
    assert "you_story" in runner.PACKS and "you_story" in studio_mcp.AI_PACKS and "you_story" in S.PACKS.values() and S.PRESETS["You Story"] == "you_story"
    assert R.BUILT_ON["You Story"] == "AI Director" and any("You Story" in n for t, n in R.GROUPS if t == "Stories")
    assert {"story_lines", "story_check", "story_fix", "story_paint", "story_stills", "story_render"} <= set(M.TOOLS)
    g = M.guide("you_story")
    assert "story.json" in g and "renderAt" not in g and len(g) < 10500
    for f in ("engine.js", "stage.js", "gfx.js", "cast.js", "README.md", "SCRIPT.md", "thumb.png", "preview.jpg", "fonts/Outfit-ExtraBold.ttf", "art/table.webp", "art/chair.webp"):
        assert (Y.LOOK / f).exists(), f
    (tmp_path / "s.txt").write_text("Hello there. You run.")
    (tmp_path / "v.mp3").write_bytes(b"x")
    job = runner.prepare(tmp_path / "p", tmp_path / "s.txt", tmp_path / "v.mp3", minutes=2, pack="you_story", log=lambda *_: None)
    assert job["pack"] == "you_story" and "Do not call story_render" in job["task"] and json.loads((tmp_path / "p" / "you_story.json").read_text()) == {"minutes": 2, "shape": "16:9"}


def test_long_shot_gets_a_second_beat_on_a_word():
    shot = {"a": 10.0, "b": 12.4, "kind": "thing", "move": "hold", "who": [], "beat": 0.4, "lead": 0}
    words = [{"s": 10.0 + i * 0.4} for i in range(8)]
    step = Y._step(shot, words)
    assert 0.7 <= step <= 1.85 and any(abs(w["s"] - 10 - step) < 1e-3 for w in words)
    assert Y._step({**shot, "b": 11.5}, words) == 0                       # short shots stay as they are
    assert Y._step({**shot, "move": "drive"}, words) == 0                 # already moving
    assert Y._step({**shot, "kind": "close", "who": [{"do": "run"}]}, words) == 0


def test_held_things_stay_out_of_faces():
    """The rule itself, run with node: big, wide and small things at every hand height never cover the head, and the hand stays on them."""
    import re
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    src = (Y.LOOK / "engine.js").read_text(encoding="utf-8")
    rule = "\n".join(re.findall(r"^const (?:HEAD|clear) = .*$", src, re.M))
    js = rule + """
let bad = [];
for (const down of [true, false]) for (const w of [40, 150, 250, 330]) for (const h of [60, 150, 240, 330]) for (const y of [-8, 20, 60]) for (const x of [126, 180, 230]) {
  const cy = y - h * 0.22, [ox, dy] = clear(x, cy, w, h, down), side = x + ox - w / 2 >= HEAD - 0.01, below = cy + dy - h / 2 >= CHIN - 0.01;
  if (!side && !below || Math.abs(y - cy - dy) > h / 2 || ox > w / 2) bad.push([down, w, h, y, x]);
}
console.log(JSON.stringify(bad));"""
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=60)
    assert out.stdout.strip() == "[]", out.stdout[:400] + out.stderr[:400]


GFX_LINE = "He weighs eighty kilos and you weigh thirty kilos. You laugh. He goes from Paris to London and then to Cairo. You catch the teapot. In 1987 he was hired and in 1999 he was caught. You smile."


def gfx_project(tmp_path, shots):
    P, st = project(tmp_path)
    words = [{"w": w, "s": round(i * 0.4, 2), "e": round(i * 0.4 + 0.35, 2)} for i, w in enumerate(GFX_LINE.split())]
    (P / "voice" / "words.json").write_text(json.dumps(words))
    (P / "voice" / "sentences.json").write_text(json.dumps({"voice": "v.mp3", "duration": words[-1]["e"], "sentences": [{"end": words[-1]["e"]}]}))
    st["shots"] = shots
    (P / "story.json").write_text(json.dumps(st))
    return P


GFX_SHOTS = [{"at": "He weighs eighty", "shot": "bars", "place": "kitchen", "text": "grandpa 80 kg / you 30 kg"}, {"at": "You laugh", "who": "you: laugh", "mark": "circle"},
             {"at": "He goes from", "shot": "map", "text": "Paris > London > Cairo"}, {"at": "You catch the", "shot": "hand", "who": "you: catch teapot"},
             {"at": "In 1987 he", "shot": "timeline", "text": "1987 hired / 1999 trophy caught"}, {"at": "You smile", "shot": "close", "who": "you: stand, happy", "fx": "freeze"}]


def test_one_line_becomes_a_graphic_on_the_spoken_words(tmp_path):
    P = gfx_project(tmp_path, GFX_SHOTS)
    # three graphics in six rows are allowed only in a story this short
    said = Y.check(str(P))
    assert said.startswith("OK"), said
    film = json.loads((P / "film.json").read_text())
    by = {s["kind"]: s for s in film["shots"]}
    bars, chart, years = by["bars"]["data"], by["map"]["data"], by["timeline"]["data"]
    assert [(i["id"], i["v"], i["unit"]) for i in bars["items"]] == [("grandpa", 80, "kg"), ("you", 30, "kg")]
    assert abs(bars["items"][1]["at"] - 2.4) < 0.5                                                   # "you" is spoken there
    a, b, c = chart["items"]
    assert b["x"] < a["x"] < c["x"] and b["y"] < a["y"] < c["y"] and {"FRA", "GBR", "EGY"} <= {x["iso"] for x in chart["land"]}
    assert [i["head"] for i in years["items"]] == ["1987", "1999"]
    for s in film["shots"]:
        at = [i["at"] for i in (s["data"] or {}).get("items", [])]
        assert at == sorted(at) and all(0 <= t < s["b"] - s["a"] for t in at)
    ev = Y.events(film)
    assert {n for _, n, _ in ev} <= set(Y.sounds()) and sum(n == "scratch" for _, n, _ in ev) >= 1


def test_wrong_graphics_are_explained(tmp_path):
    bad = [dict(x) for x in GFX_SHOTS]
    bad[0]["text"], bad[2]["text"], bad[4]["text"], bad[1]["mark"] = "grandpa / you 35 kg", "Paris > Xyzville", "1987 hired", "cirle"
    said = Y.check(str(gfx_project(tmp_path, bad)))
    for part in ("has no number", "text shows 35", "do not know where \"Xyzville\"", "a timeline shot needs", 'did you mean "circle"'):
        assert part in said, part + "\n" + said


def test_ready_objects(tmp_path):
    assert Y.icon_of("a Trophy") == "trophy" and Y.icon_of("cars") == "automobile" and Y.icon_of("purple nonsense") == ""
    assert len(Y._icons()[0]) > 800 and set(Y._icons()[1].values()) <= Y._icons()[0]
    P, st = project(tmp_path)
    st["things"]["teapot"] = {"icon": "bomb", "size": 0.4, "made": "metal"}
    (P / "story.json").write_text(json.dumps(st))
    assert Y.check(str(P)).startswith("OK")
    film = json.loads((P / "film.json").read_text())
    assert "o_teapot" not in {n for g in Y._prompts(film) for n in g}                               # nothing to paint
    art = Y._art(P, film)["o_teapot"]
    assert art.endswith("icon-bomb.svg") and (P / "scenes" / "art" / "icon-bomb.svg").read_text().startswith("<svg")
    for f in ("roughjs-MIT.txt", "fluentui-emoji-MIT.txt", "hyperframes-Apache-2.0.txt", "CREDITS.md"):
        assert (Y.LOOK / "licences" / f).stat().st_size > 500


TELL_LINE = ("The police kick the door open very hard. You run and the police run after you now. You both jump out of the window right now again. She opens her teapot and smiles at you today. "
             "In 1962 she took the teapot home. In 1985 she took a whole train home. She weighs 45 kilos today. The teapot weighs 90 kilos now. Grandpa throws the teapot at the police hard. You smile.")


def test_the_code_tells_the_story(tmp_path):
    P, st = project(tmp_path)
    words = [{"w": w, "s": round(i * 0.4, 2), "e": round(i * 0.4 + 0.35, 2)} for i, w in enumerate(TELL_LINE.split())]
    (P / "voice" / "words.json").write_text(json.dumps(words))
    (P / "voice" / "sentences.json").write_text(json.dumps({"voice": "v.mp3", "duration": words[-1]["e"], "sentences": [{"end": words[-1]["e"]}]}))
    st["people"]["police"] = {"skin": "tan", "hat": "officer navy", "wear": "uniform navy"}
    st["places"]["yard"] = {"draw": "a green garden with a white fence, flowers and a small brick house", "outside": True}
    st["things"]["train"] = {"draw": "a green steam train", "size": 2.2, "made": "engine"}
    st["shots"] = [{"at": "The police kick", "shot": "wide", "place": "kitchen", "who": "police: kick door, angry; you: look, shock"}, {"at": "You run and", "shot": "wide", "who": "you: run, scared; police: run, angry"},
                   {"at": "You both jump", "shot": "wide", "place": "yard", "who": "grandpa: jump, excited; you: jump, scared"}, {"at": "She opens her", "shot": "hand", "place": "kitchen", "who": "grandpa: open teapot", "inside": "train"},
                   {"at": "In 1962 she", "shot": "wide", "who": "grandpa: carry teapot", "text": "1962"}, {"at": "In 1985 she", "shot": "medium", "who": "grandpa: hide train", "text": "1985"},
                   {"at": "She weighs 45", "shot": "medium", "who": "grandpa: walk", "text": "45 KG"}, {"at": "The teapot weighs", "shot": "thing", "thing": "teapot", "move": "fall", "text": "90 KG"},
                   {"at": "Grandpa throws the", "shot": "medium", "who": "grandpa: throw teapot, angry; police: shiver, shock"}, {"at": "You smile", "shot": "low", "who": "you: cheer, happy"}]
    (P / "story.json").write_text(json.dumps(st))
    said = Y.check(str(P))
    assert said.startswith("OK"), said
    film = json.loads((P / "film.json").read_text())
    row = lambda n: [s for s in film["shots"] if s["row"] == n]
    assert row(1)[0]["kind"] == "door" and row(1)[0]["act"] == "kick" and row(1)[-1]["who"][0]["id"] == "you"      # and then your face
    assert row(2)[0]["kind"] == "chase" and [q["id"] for q in row(2)[0]["who"]] == ["police", "you"]                  # the hunted one runs in front
    assert (row(3)[0]["kind"], row(3)[0]["from"], row(3)[0]["view"], row(3)[-1]["kind"]) == ("window", "kitchen", "yard", "chase")
    assert (row(4)[0]["kind"], row(4)[0]["thing"], row(4)[0]["inside"]) == ("reveal", "teapot", "train")
    assert row(5)[0]["years"] == ["1962", "1985"] and row(6)[0]["yi"] == 1 and "old" in row(5)[0]["fx"] and not row(5)[0]["tag"]
    assert row(6)[0]["kind"] == "wide" and row(6)[0]["who"][0]["do"] == "carry"                                        # nobody holds a train in one hand
    assert [i["v"] for i in row(8)[0]["data"]["items"]] == [45, 90]
    assert row(9)[-1]["kind"] == "close" and row(9)[-1]["in_"] == "whip" and row(9)[-1]["who"][0]["id"] == "police"
    for x, y in zip(film["shots"], film["shots"][1:]):
        assert abs(x["b"] - y["a"]) < 1e-6 and x["b"] - x["a"] > 0.4
    assert {n for _, n, _ in Y.events(film)} <= set(Y.sounds())


def test_a_story_with_its_own_door_keeps_it(tmp_path):
    from agent_kit import you_story_tell as T
    assert T.set_piece("wide", "police: kick door, angry", {}, {}) == ("door", "police: kick, angry")
    assert T.set_piece("wide", "you: jump out of the window, scared", {}, {})[0] == "window"
    assert T.set_piece("wide", "you: open secret door", {"secret door": {}, "door": {}}, {}) == ("wide", "you: open secret door")
    assert T.set_piece("medium", "you: carry teapot", {}, {}) == ("medium", "you: carry teapot")


def test_names_on_a_map_never_cover_each_other():
    from agent_kit import you_story_gfx as V
    for line in ("Paris > London > Cairo", "Paris > London > Amsterdam", "London > Paris > Brussels > Rome", "Tokyo > New York"):
        items = V.read("map", line, "", {}, {}, {}, [])[0]["items"]
        for i, a in enumerate(items):
            for b in items[i + 1:]:
                assert abs(a["lx"] - b["lx"]) >= (a["w"] + b["w"]) / 2 or abs(a["ly"] - b["ly"]) >= 74, line


def _say(P, line, step=0.4):
    words = [{"w": w, "s": round(i * step, 2), "e": round(i * step + step - 0.05, 2)} for i, w in enumerate(line.split())]
    (P / "voice" / "words.json").write_text(json.dumps(words))
    (P / "voice" / "sentences.json").write_text(json.dumps({"voice": str(P / "voice" / "v.mp3"), "duration": words[-1]["e"], "sentences": [{"end": words[-1]["e"]}]}))


def test_rides_chats_hugs_and_full_bags(tmp_path):
    P, st = project(tmp_path)
    _say(P, "He slowly opens the teapot now. A stranger writes, where are you? You write, wrong number. He writes, nice blue door. The police kick the door open today. "
            "He steals a bus today. He opens the teapot again now. Grandpa hugs you very hard now.")
    st["people"]["police"] = {"skin": "tan", "hat": "officer navy", "wear": "uniform navy"}
    st["things"] |= {"bus": {"draw": "a yellow bus", "size": 2.6, "made": "engine"}, "blue door": {"draw": "a blue front door", "size": 1.1, "made": "wood", "also": ["door"]},
                     "gold": {"draw": "a heap of gold", "size": 0.4, "made": "metal"}, "phone": {"icon": "mobile phone", "size": 0.2, "made": "glass"}}
    st["shots"] = [{"at": "He slowly opens", "shot": "reveal", "place": "kitchen", "thing": "teapot", "inside": "gold", "who": "grandpa: open teapot"},
                   {"at": "A stranger writes", "shot": "sign", "on": "phone", "text": "WHERE ARE YOU?"}, {"at": "You write, wrong", "shot": "sign", "on": "phone", "text": "WRONG NUMBER"},
                   {"at": "He writes, nice", "shot": "sign", "on": "phone", "text": "NICE BLUE DOOR"}, {"at": "The police kick", "shot": "door", "who": "police: kick, angry; you: look, shock"},
                   {"at": "He steals a", "shot": "thing", "thing": "bus", "move": "drive"}, {"at": "He opens the", "shot": "reveal", "thing": "teapot"},
                   {"at": "Grandpa hugs you", "shot": "wide", "who": "you: stand, shock; grandpa: stand, love"}]
    (P / "story.json").write_text(json.dumps(st))
    said = Y.check(str(P))
    assert said.startswith("OK"), said
    film = json.loads((P / "film.json").read_text())
    row = lambda n: next(s for s in film["shots"] if s["row"] == n)
    chat = row(4)["data"]
    assert [row(n)["kind"] for n in (2, 3, 4)] == ["chat"] * 3 and chat["title"] == "Unknown number" and [i["id"] for i in chat["items"]] == ["", "you", ""]      # a stranger has no face
    assert row(5)["kind"] == "door" and row(5)["paint"] == "#3f7fd0"
    assert (row(6)["kind"], row(6)["who"][0]["id"], row(6)["who"][0]["do"]) == ("ride", "police", "drive")               # never an empty bus
    assert row(7)["inside"] == "gold" and [q["do"] for q in row(8)["who"]] == ["stand", "hug"]
    assert all(t >= 0 for t, _, _ in Y.events(film)) and film["shape"] == "16:9"


def test_captions_use_the_words_of_the_script():
    words = [{"w": w, "s": i * 0.4, "e": i * 0.4 + 0.3} for i, w in enumerate("There was one million inside. You run".split())]
    said = Y._spelled(words, "There was one million dollars inside. You run away from here and never come back.")
    assert [w["w"] for w in said][:6] == ["There", "was", "one", "million", "dollars", "inside."] and len(said) <= 10      # a test of the first minutes stops there
    caps = Y._caps(said)
    assert all(len(g) <= 3 for g in caps) and caps[0][0][0] == "THERE" and all(a[-1][2] <= b[0][1] + 0.01 for a, b in zip(caps, caps[1:]))


def test_a_made_story_becomes_a_short_without_ai(tmp_path):
    from agent_kit import runner
    P, st = project(tmp_path)
    script = tmp_path / "s.txt"
    script.write_text((P / "script.txt").read_text() if (P / "script.txt").exists() else "Hello there.")
    (P / "script.txt").write_text(script.read_text())
    (P / "you_story.json").write_text(json.dumps({"minutes": 0, "shape": "16:9"}))
    (P / "story.json").write_text(json.dumps(st))
    assert Y.check(str(P)).startswith("OK")
    job = runner.prepare(P, script, pack="you_story", shape="9:16", log=lambda m: None)
    S = Path(job["project"])
    assert job.get("ready") and S.name == P.name + "_short" and S != P
    assert Y.check(str(S)).startswith("OK")
    film = json.loads((S / "film.json").read_text())
    wide, more, things = Y._prompts(film)
    assert film["shape"] == "9:16" and all("9:16" in p and "16:9" not in p for p in [*wide.values(), *more.values()]) and all("9:16" not in p for p in things.values())   # things are taken over, places painted tall
    assert json.loads((P / "film.json").read_text())["shape"] == "16:9"
    try:
        runner.prepare(tmp_path / "x", script, pack="payback", shape="9:16")
        raise AssertionError("only You Story can be tall")
    except ValueError:
        pass
