"""You Story: "What if YOU..." cartoon stories where a low-cost AI (Sonnet, Gemini Flash) only writes short rows and the code makes the film.

    story_lines   the spoken sentences with their times (aligns the voice first)
    story_check   reads <project>/story.json (people, places, things, shots), lists every mistake in plain words, and when it is right
                  writes film.json: exact cut times, extra cuts for long rows, camera, backgrounds, action moments
    story_paint   Flow paints each place from the angles the film needs and every thing once (kept in a library, so the next film is free)
    story_stills  contact sheets, one still a shot
    story_render  pieces of about 40 s (finished pieces are kept) + voice + one sound per action -> final.mp4

The rows and their words are described in looks/you_story/README.md; the drawing is looks/you_story/engine.js + cast.js."""

from __future__ import annotations

import difflib
import functools
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import time
import zipfile
from pathlib import Path

from agent_kit import kit, you_story_gfx, you_story_tell
from agent_kit.autodirect import STOP, words_to_numbers
from agent_kit.you_story_gfx import GFX, KIND_LIKE, MARKS
from agent_kit.you_story_tell import STAGE, STAGE_LIKE

HERE = Path(__file__).resolve().parent
LOOK = HERE / "looks" / "you_story"
FPS, SR = 30, 48000
COLOURS = {"white": "#ffffff", "cream": "#f6ead0", "grey": "#9a9db4", "gray": "#9a9db4", "silver": "#dadcec", "black": "#2a2740", "red": "#e2473f", "maroon": "#8d2331",
           "orange": "#ee8a3c", "mustard": "#e0a93a", "yellow": "#f6cf4f", "gold": "#f0c04a", "olive": "#97a14a", "green": "#5fae5c", "mint": "#a4dcb8", "teal": "#3b8f92",
           "sky": "#7cc4f2", "blue": "#4a86d6", "navy": "#2f4070", "purple": "#8a63b8", "lavender": "#c4b2ee", "pink": "#f2a6c4", "coral": "#f39380", "brown": "#8a5a36",
           "tan": "#d9ae7c", "peach": "#f6c39c", "beige": "#e6d2ac"}
HAIR = ("tuft", "short", "bob", "long", "bun", "pony", "curls", "spikes", "sides", "none")
HATS = ("cap", "baseball", "beanie", "hardhat", "officer", "chef", "crown", "tophat", "cowboy")
WEAR = ("hoodie", "tshirt", "stripes", "cardigan", "suit", "uniform", "coat", "apron", "dress")
EXTRAS = ("glasses", "dark glasses", "moustache", "beard", "cape", "tie")
SHOTS = ("wide", "medium", "close", "low", "top", "over", "thing", "hand", "sign", "split", *STAGE, *GFX)
SIGNS = ("paper", "board", "phone", "screen", "clock", "calendar")
MOVES = ("hold", "fly", "drive", "slide", "fall", "rise", "grow", "spin", "shake", "bounce", "come", "break")
FEEL = ("calm", "smug", "plan", "happy", "shock", "scared", "angry", "sad", "laugh", "excited", "proud", "evil", "love", "confused", "nervous", "cry", "asleep", "serious", "tired", "wonder")
FX = ("speed", "impact", "rain", "snow", "smoke", "dust", "fire", "sparks", "water", "confetti", "money", "stars", "hearts", "question", "exclaim", "alarm", "dark", "light", "lightning", "bubbles", "shake", "freeze", "old")
CUTS = ("scribble", "iris", "whip", "none")
CAMS = ("push", "pull", "left", "right", "snap")
# action: (sound at the action's moment, needs a thing, words that mean the same)
ACTS = {"stand": ("", 0, "wait stay is"), "look": ("", 0, "search watch see check"), "talk": ("", 0, "say speak explain tell ask answer whisper"), "listen": ("", 0, "hear nod"),
        "walk": ("steps", 0, "enter leave come go arrive follow"), "run": ("fast", 0, "chase escape rush flee"), "sneak": ("steps", 0, "creep tiptoe"), "sit": ("", 0, "ride"), "kneel": ("cloth", 0, "crouch bend"),
        "point": ("swish", 0, "accuse"), "wave": ("swish", 0, "greet"), "hold": ("", 1, "have own wear"), "show": ("pop", 1, "present reveal"), "carry": ("steps", 1, "bring move"), "hide": ("cloth", 1, "steal"),
        "give": ("swish", 1, "hand offer pass pay"), "take": ("cloth", 1, "grab get pick receive buy"), "throw": ("swish", 1, "toss launch hurl"), "catch": ("hit", 1, "stop block"), "drop": ("land", 1, "lose spill"),
        "eat": ("bite", 1, "chew taste"), "drink": ("sip", 1, "pour"), "push": ("slide", 1, "shove"), "pull": ("slide", 1, "drag"), "open": ("click", 1, "close unlock knock press"), "lift": ("swish", 1, "raise"),
        "jump": ("swish", 0, "leap dodge"), "fall": ("boom", 0, "trip collapse faint slip die"), "shrug": ("cloth", 0, ""), "think": ("pop", 0, "remember imagine wonder dream want plan"), "sleep": ("", 0, "nap rest"),
        "write": ("scratch", 0, "draw sign"), "type": ("keys", 0, "hack work code"), "read": ("paper", 1, "study"), "phone": ("click", 0, "call text"), "cheer": ("cheer", 0, "celebrate win"), "clap": ("claps", 0, "applaud"),
        "facepalm": ("slap", 0, ""), "cross": ("cloth", 0, "refuse"), "hit": ("slap", 0, "punch kick smash slap fight attack swing"), "salute": ("swish", 0, ""), "shiver": ("shiver", 0, "shake freeze tremble"),
        "dance": ("steps", 0, "sing play"), "drive": ("engine", 0, "steer race"), "hug": ("happy", 0, "embrace cuddle squeeze"), "dig": ("dig", 1, "shovel sweep"), "pray": ("", 0, "beg hope"), "scream": ("swish", 0, "shout yell panic"), "stare": ("", 0, "glare freeze"), "fly": ("wind", 0, "float swim")}
SAME = {w: a for a, (_, _, s) in reversed(ACTS.items()) for w in s.split()} | {a: a for a in ACTS}
FEELS_LIKE = {"smile": "happy", "smiling": "happy", "grin": "smug", "crying": "cry", "shocked": "shock", "surprised": "shock", "afraid": "scared", "terrified": "scared", "worried": "nervous", "mad": "angry",
              "furious": "angry", "bored": "tired", "sleepy": "tired", "amazed": "wonder", "curious": "wonder", "sneaky": "plan", "neutral": "calm", "laughing": "laugh", "in love": "love", "sweating": "nervous", "confident": "smug"}
STILL = {"stand", "talk", "listen", "hold", "look", "stare"}
MOVERS = {"walk", "run", "sneak", "carry", "fall", "jump", "fly", "cheer", "dance", "throw", "push", "pull", "lift", "kneel", "hug"}
MADE = ("metal", "glass", "wood", "paper", "soft", "food", "engine", "animal", "plastic", "stone")
HERO = {"skin": "sky", "hair": "tuft navy", "wear": "hoodie red", "legs": "navy"}


# ---- ready objects (Fluent Emoji, MIT): no painting needed ------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def _icons() -> tuple:
    with zipfile.ZipFile(LOOK / "icons.zip") as z:
        return {n[:-4] for n in z.namelist() if n.endswith(".svg")}, json.loads(z.read("names.json"))


def icon_of(name: str) -> str:
    """The ready object with exactly this name ("trophy", "cars", "a phone") or ''."""
    names, other = _icons()
    k = re.sub(r"^(the|a|an|your|his|her|my) ", "", re.sub(r"[^\w -]", "", str(name).lower()).strip())
    return next((other.get(x, x) for x in (k, re.sub(r"s$", "", k), re.sub(r"es$", "", k)) if x in names or x in other), "")


def _icon_file(P: Path, icon: str) -> str:
    f = P / "scenes" / "art" / f"icon-{re.sub(r'[^a-z0-9]+', '-', icon)}.svg"
    with zipfile.ZipFile(LOOK / "icons.zip") as z:
        new = z.read(f"{icon}.svg")
    if not f.exists() or f.read_bytes() != new:                       # an older project gets the better drawing too
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(new)
    return f"/@scene/art/{f.name}"


# ---- small helpers ------------------------------------------------------------------------------------------------
def _norm(w: str) -> str:
    return re.sub(r"[^\w]", "", str(w).lower().replace("\u2019", "'"))


def _guess(x: str, options) -> str:
    m = difflib.get_close_matches(x, list(options), 1, 0.6)
    return f" (did you mean \"{m[0]}\"?)" if m else ""


def _hex(x: str) -> str:
    x = x.strip().lower()
    return x if re.fullmatch(r"#[0-9a-f]{6}", x) else COLOURS.get(x, "")


def _verb(w: str) -> str:
    """throws, throwing, threw's root -> the action's name, or ''."""
    w = w.strip().lower()
    tries = [w, re.sub(r"s$", "", w), re.sub(r"es$", "", w), re.sub(r"ies$", "y", w), re.sub(r"ing$", "", w), re.sub(r"ing$", "e", w), re.sub(r"(.)\1ing$", r"\1", w), re.sub(r"ed$", "", w), re.sub(r"d$", "", w)]
    return next((SAME[t] for t in tries if t in SAME), "")


def _list(v) -> list:
    return [str(x).strip() for x in (v if isinstance(v, list) else re.split(r"[,;]", str(v or ""))) if str(x).strip()]


def _read(P: Path) -> dict:
    f = P / "story.json"
    if not f.exists():
        raise FileNotFoundError(f"write {f} first (its format is in the guide)")
    try:
        d = json.loads(f.read_text(encoding="utf-8-sig"))
    except ValueError as e:
        raise ValueError(f"story.json is not valid JSON: {e}") from None
    shots = list(d.get("shots") or [])
    for g in sorted(P.glob("shots*.json")):                # a long film in parts: shots_1.json, shots_2.json, ...
        try:
            part = json.loads(g.read_text(encoding="utf-8-sig"))
        except ValueError as e:
            raise ValueError(f"{g.name} is not valid JSON: {e}") from None
        shots += part.get("shots", []) if isinstance(part, dict) else part
    d["shots"] = shots
    return d


def _scope(P: Path) -> tuple[list, float]:
    """The words of the film and where the picture ends (a test of the first minutes ends after a sentence)."""
    words = json.loads((P / "voice" / "words.json").read_text(encoding="utf-8"))
    meta = json.loads((P / "voice" / "sentences.json").read_text(encoding="utf-8"))
    cfg = json.loads((P / "you_story.json").read_text(encoding="utf-8")) if (P / "you_story.json").exists() else {}
    lim = float(cfg.get("minutes") or 0) * 60
    if lim and meta["duration"] > lim + 5:
        e = min((s["end"] for s in meta["sentences"]), key=lambda x: abs(x - lim))
        return [w for w in words if w["s"] < e], e + 0.7
    return words, float(meta["duration"]) + 0.7


def _shape(P: Path) -> str:
    """"9:16" for a Short / Reel, else "16:9" (chosen on the page, kept in you_story.json)."""
    f = P / "you_story.json"
    return "9:16" if f.exists() and json.loads(f.read_text(encoding="utf-8")).get("shape") == "9:16" else "16:9"


def _spelled(words: list, script: str) -> list:
    """The times of the voice with the words of the script: "$1 million" was heard as "one million", the script says "one million dollars"."""
    import difflib
    mine = [w for w in script.split() if _norm(w)]
    out = []
    for op, a, b, c, d in difflib.SequenceMatcher(None, [_norm(w["w"]) for w in words], [_norm(w) for w in mine], autojunk=False).get_opcodes():
        if op == "equal":
            out += [{**w, "w": m} for w, m in zip(words[a:b], mine[c:d])]
        elif op != "delete" and (b > a or out):                         # delete: the list has a word the script does not
            if b == len(words):
                d = min(d, c + (b - a) + 2)                             # a test of the first minutes: the rest of the script is not spoken here
            if b == a:                                                  # said but not in the list: it shares the time of the word before it
                last = out.pop()
                c -= 1
                s, e, new = last["s"], max(last["e"], min(last["e"] + 0.35 * (d - c), words[a]["s"] if a < len(words) else 1e9)), [last["w"], *mine[c + 1:d]]
            else:
                s, e, new = words[a]["s"], words[b - 1]["e"], mine[c:d]
            n = sum(len(x) for x in new)
            for x in new:
                out.append({"w": x, "s": round(s, 3), "e": round(s + (e - s) * len(x) / n, 3)})
                s, n = out[-1]["e"], n - len(x)
    return out


def _caps(words: list) -> list:
    """The words of a Short, 1 to 3 at a time: a new group after a comma, a full stop, a pause or 17 letters. -> [[[word, start, end], ...], ...]"""
    out, cur = [], []
    for w in words:
        if cur and (len(cur) == 3 or len(" ".join(x[0] for x in cur)) + len(w["w"]) > 16 or w["s"] - cur[-1][2] > 0.35 or re.search(r"[.,!?;:]$", cur[-1][0])):
            out.append(cur)
            cur = []
        cur.append([w["w"], w["s"], w["e"]])
    out += [cur] if cur else []
    for a, b in zip(out, out[1:]):                                       # it stays until the next one, so nothing flickers
        a[-1][2] = b[0][1] - 0.04 if b[0][1] - a[-1][2] < 0.6 else a[-1][2] + 0.3
    return [[[re.sub(r"[.,;:]+$", "", w).upper(), s, e] for w, s, e in g] for g in out]


def short_of(project: str | Path, script: str | Path, minutes: float = 0) -> Path | None:
    """The same story already made as a normal video, next to this folder ("suitcase" for "suitcase_short"): its rows and voice make the Short without any AI."""
    P = Path(project)
    if not P.name.endswith("_short"):
        return None
    A = P.with_name(P.name[: -len("_short")])
    say = lambda f: re.sub(r"\s+", " ", Path(f).read_text(encoding="utf-8-sig")).strip()
    try:
        old = json.loads((A / "you_story.json").read_text(encoding="utf-8"))
        mine = say(script) in {say(A / f) for f in ("script.txt", "script_tagged.txt") if (A / f).exists()}
        if mine and float(old.get("minutes") or 0) == float(minutes or 0) and (A / "story.json").exists() and (A / "voice" / "words.json").exists():
            return A if check(str(A)).startswith("OK") else None
    except (OSError, ValueError, RuntimeError):
        pass
    return None


def make_short(source: str | Path, project: str | Path, log=lambda m: None) -> Path:
    """A finished story -> the same story as a 9:16 project: rows, voice and painted things are taken over, only the places are painted again, tall."""
    A, P = Path(source), Path(project)
    P.mkdir(parents=True, exist_ok=True)
    for f in A.iterdir():
        if f.is_file() and f.name != "you_story.json" and (f.suffix in (".json", ".txt") and f.name not in ("film.json", "mcp.json") or f.stem == "voice"):
            shutil.copyfile(f, P / f.name)
    shutil.copytree(A / "voice", P / "voice", dirs_exist_ok=True)
    m = P / "voice" / "sentences.json"
    meta = json.loads(m.read_text(encoding="utf-8"))
    v = Path(meta["voice"])
    if v.is_absolute() and A.resolve() in v.resolve().parents:
        meta["voice"] = str(P.resolve() / v.resolve().relative_to(A.resolve()))
        m.write_text(json.dumps(meta), encoding="utf-8")
    cfg = json.loads((A / "you_story.json").read_text(encoding="utf-8"))
    (P / "you_story.json").write_text(json.dumps({**cfg, "shape": "9:16"}), encoding="utf-8")
    log(f"the story of {A.name} is ready: the Short uses its rows and voice, no AI credits")
    return P


def lines(project: str) -> str:
    """Align the voice (once) and give back every spoken sentence in the film with its time."""
    P = kit._project(project)
    if not (P / "voice" / "sentences.json").exists():
        voice = next((f for e in ("mp3", "wav", "m4a", "aac", "flac", "ogg", "opus") for f in (P / f"voice.{e}", P / "voice" / f"voice.{e}") if f.exists()), None)
        if voice is None:
            raise FileNotFoundError(f"no voice file: put voice.mp3 in {P}")
        kit.align(str(P), str(voice), str(P / "script.txt") if (P / "script.txt").exists() else "")
    words, end = _scope(P)
    out, cur = [], []
    for w in words:
        cur.append(w)
        if re.search(r"[.!?\u2026]['\"\u201d\u2019)]?$", w["w"]):
            out.append(cur)
            cur = []
    out += [cur] if cur else []
    need = round(end / 3.6)
    who = sorted({w["who"] for w in words if w.get("who") and w["who"] != "Narrator"})
    return (f"{end:.0f} s to film: write about {need} shots (one for every 2 to 5 s of voice, a new one for every new action, person, place or object).\n"
            + (f"People who speak with their own voice: {', '.join(who)}. Their ids in story.json must be these names in small letters.\n" if who else "")
            + "\n".join(f"{c[0]['s']:7.2f}  {(c[0]['who'] + ': ') if c[0].get('who') else ''}{' '.join(x['w'] for x in c)}" for c in out))


# ---- reading the story --------------------------------------------------------------------------------------------
def _person(pid: str, d: dict, bad: list) -> dict:
    if not isinstance(d, dict):
        bad.append(f"people.{pid}: write an object like {json.dumps(HERO)}")
        d = {}
    p, d = {}, {**(HERO if pid == "you" else {}), **d}

    def two(key, options, default):
        raw = str(d.get(key) or default).lower().split()
        kind = next((x for x in raw if x in options), "")
        col = next((_hex(x) for x in raw if _hex(x)), "")
        for x in raw:
            if x not in options and not _hex(x):
                bad.append(f"people.{pid}.{key}: \"{x}\" is not known{_guess(x, [*options, *COLOURS])}; {key} is one of {', '.join(options)} + a colour")
        return kind, col
    p["skin"] = _hex(str(d.get("skin") or "peach"))
    if not p["skin"]:
        bad.append(f"people.{pid}.skin: \"{d.get('skin')}\" is not a colour; use {', '.join(COLOURS)}")
        p["skin"] = COLOURS["peach"]
    p["hair"], c = two("hair", HAIR, "short brown")
    p["hair"], p["hc"] = p["hair"] or "short", c or COLOURS["brown"]
    p["wear"], c = two("wear", WEAR, "tshirt teal")
    p["wear"], p["top"] = p["wear"] or "tshirt", c or COLOURS["teal"]
    if d.get("hat"):
        h, c = two("hat", HATS, "")
        c = c or COLOURS["navy"]
        if h == "cap":
            p["cap"] = c
        elif h:
            p["hat"], p["hatc"] = h, c
    p["legs"], p["shoes"] = _hex(str(d.get("legs") or "navy")) or COLOURS["navy"], _hex(str(d.get("shoes") or "white")) or "#ffffff"
    p["shirt"] = _hex(str(d.get("shirt") or "white")) or "#ffffff"
    p["brow"] = p["hc"] if p["hair"] == "sides" or p["hc"] in (COLOURS["silver"], COLOURS["white"], COLOURS["grey"]) else "#231a4d"
    for x in _list(d.get("extras")):
        w = x.lower().split()
        c = next((_hex(q) for q in w if _hex(q) and q != "dark"), "")
        if "glasses" in w:
            p["glasses"] = "dark" if w[0] in ("dark", "black", "sun") else 1
        elif "moustache" in w or "mustache" in w:
            p["moustache"] = 1
        elif "beard" in w:
            p["beard"] = 1
        elif "cape" in w:
            p["cape"] = c or COLOURS["red"]
        elif "tie" in w:
            p["tie"] = c or COLOURS["maroon"]
        else:
            bad.append(f"people.{pid}.extras: \"{x}\" is not known; use {', '.join(EXTRAS)}")
    p["size"] = max(0.55, min(1.3, float(d.get("size") or 1)))
    return p


def _who(text, people, things, alias, bad, tag) -> list:
    """"grandpa: throw teapot, angry, left; you: catch teapot" -> the people of the shot and what they do."""
    out = []
    for part in (text if isinstance(text, list) else str(text or "").split(";")):
        if isinstance(part, dict):
            part = f"{part.get('id', '')}: {part.get('do', '')} {part.get('thing', '')}, {part.get('feel', '')}"
        if not str(part).strip():
            continue
        pid, _, rest = str(part).partition(":")
        pid = pid.strip().lower()
        pid = pid if pid in people or pid in things else alias.get(pid, pid)
        if pid not in people and pid not in things:
            bad.append(f"{tag}: who \"{pid}\" is not in people or things{_guess(pid, [*people, *things])}")
            continue
        q = {"id": pid, "do": "", "thing": "", "feel": "", "face": 0}
        for tok in [t.strip().lower() for t in rest.split(",") if t.strip()]:
            if tok not in things:                                  # "run right", "throw key left": the side may stand anywhere
                side = re.search(r"\b(?:(?:to|from|on|facing) )?(?:the )?(left|right)\b", tok)
                if side:
                    q["face"] = -1 if side[1] == "left" else 1
                    tok = " ".join((tok[:side.start()] + tok[side.end():]).split())
                if re.search(r"\b(from behind|back)$", tok):
                    q["back"], tok = 1, re.sub(r"\s*\b(from behind|back)$", "", tok)
                if not tok:
                    continue
            if tok in FEEL or tok in FEELS_LIKE:
                q["feel"] = FEELS_LIKE.get(tok, tok)
            elif not q["do"] and _verb(tok.split()[0]):
                q["do"] = _verb(tok.split()[0])
                obj = re.sub(r"^(the|a|an|at|to|with|about|up|down|on|of|his|her|your|their)\s+", "", re.sub(r"^(at|to|with|about|up|down|on|of)\s+", "", " ".join(tok.split()[1:])))
                if obj in things or alias.get(obj) in things:
                    q["thing"] = obj if obj in things else alias[obj]
                elif obj in people or alias.get(obj) in people:
                    q["to"] = 1
                elif obj:
                    bad.append(f"{tag}: \"{tok}\": \"{obj}\" is not in things{_guess(obj, things)}. Add it to things, or write only the action")
            else:
                bad.append(f"{tag}: \"{tok}\" is not an action or a feeling I know{_guess(tok.split()[0], [*SAME, *FEEL, *FEELS_LIKE])}")
        q["do"], q["feel"] = q["do"] or "stand", q["feel"] or "calm"
        if ACTS[q["do"]][1] and not q["thing"] and not q.get("to") and pid in people:
            bad.append(f"{tag}: \"{pid}: {q['do']}\" needs a thing, like \"{q['do']} {next(iter(things), 'box')}\"")
        out.append(q)
    return out


def _find(words: list, start: int, want: list) -> int:
    """The place at or after `start` where the words `want` are spoken, or -1."""
    n = [_norm(w["w"]) for w in words]
    for i in range(start, len(n) - len(want) + 1):
        if n[i:i + len(want)] == want:
            return i
    return -1


def _said(words: list, a: float, b: float) -> list:
    return [w for w in words if a - 0.02 <= w["s"] < b - 0.02]


def _fmt(v: float) -> str:
    return str(int(v)) if v == int(v) else f"{v:g}"


def check(project: str) -> str:
    """Check story.json against the voice. Every mistake at once; when there is none, film.json is written."""
    P = kit._project(project)
    d, (words, end), bad = _read(P), _scope(P), []
    people = {str(k).strip().lower(): v for k, v in (d.get("people") or {}).items()}
    people.setdefault("you", {})
    alias = {}
    looks = {}
    for k, v in people.items():
        looks[k] = _person(k, v, bad)
        for a in [k, *(_list(v.get("also")) if isinstance(v, dict) else [])]:
            if k != "you":
                alias[a.lower()] = k
    things = {}
    for k, v in (d.get("things") or {}).items():
        k, v = str(k).strip().lower(), v if isinstance(v, dict) else {"draw": str(v)}
        icon = icon_of(str(v.get("icon") or ""))
        if v.get("icon") and not icon:
            bad.append(f"things.{k}.icon: there is no ready object \"{v['icon']}\"{_guess(str(v['icon']).lower(), _icons()[0])}; use another name, or \"draw\" to have it painted")
        elif not icon and not str(v.get("draw") or "").strip():
            bad.append(f"things.{k}: write what it looks like in \"draw\"")
        made = str(v.get("made") or "plastic").lower()
        if made not in MADE:
            bad.append(f"things.{k}.made: \"{made}\" must be one of {', '.join(MADE)} (it chooses the sound)")
        try:
            size = float(v.get("size") or 0.35)
        except (TypeError, ValueError):
            size = 0.35
            bad.append(f"things.{k}.size: its height in metres, a number like 0.3")
        things[k] = {"draw": str(v.get("draw") or k), "size": max(0.05, min(6, size)), "made": made} | ({"icon": icon, "ready": 1} if icon else {})
        for a in [k, *_list(v.get("also"))]:
            alias[a.lower()] = k
    for k, s in (("table", 0.8), ("chair", 1.0)):                    # always there, already drawn
        things.setdefault(k, {"draw": "", "size": s, "made": "wood", "ready": 1})
    places = {}
    for k, v in (d.get("places") or {}).items():
        v = v if isinstance(v, dict) else {"draw": str(v)}
        if len(str(v.get("draw") or "")) < 25:
            bad.append(f"places.{k}: describe it in \"draw\" (walls, floor, furniture, colours, light), 15 to 40 words")
        low = str(v.get("draw") or "").lower()
        places[str(k).strip().lower()] = {"draw": str(v.get("draw") or k), "outside": bool(v.get("outside")), "night": bool(v.get("night")),
                                          "sound": next((n for n in ("sea", "city", "forest") if re.search({"sea": r"sea|beach|ocean|harbo|ship", "city": r"street|city|road|traffic", "forest": r"forest|garden|field|park|jungle|mountain|farm"}[n], low)), "room")}
    if not places:
        bad.append("places: add at least one place")
    if not d["shots"]:
        bad.append("shots: there are none")
    if bad and not d["shots"]:
        return "\n".join(["NOT READY:"] + [f"- {x}" for x in bad])

    rows, cursor, place = [], 0, next(iter(places), "")
    for i, r in enumerate(d["shots"]):
        if not isinstance(r, dict):
            bad.append(f"shot {i + 1}: must be an object like {{\"at\": \"...\", \"shot\": \"medium\", \"who\": \"you: sit\"}}")
            continue
        tag = f"shot {i + 1} (\"{str(r.get('at') or '')[:32]}\")"
        for k in r:
            if k not in ("at", "shot", "place", "who", "with", "thing", "text", "on", "move", "fx", "crowd", "cam", "mark", "cut", "inside"):
                bad.append(f"{tag}: \"{k}\" is not a field{_guess(k, ['at', 'shot', 'place', 'who', 'with', 'thing', 'text', 'on', 'move', 'fx', 'crowd', 'cam', 'mark', 'cut', 'inside'])}")
        want = [x for x in (_norm(w) for w in str(r.get("at") or "").split()) if x][:8]
        hit = 0 if i == 0 and (not want or _find(words, 0, want) in (0, -1)) else _find(words, cursor, want) if want else -1
        if hit < 0:
            near = " ".join(w["w"] for w in words[cursor:cursor + 14])
            back = _find(words, 0, want) if want else -1
            bad.append(f"{tag}: these words are not spoken {'here (they come earlier: shots must follow the voice)' if back >= 0 else 'after the last shot'}. The voice goes on with: \"{near}...\"")
            continue
        if rows and hit == rows[-1]["w"]:
            bad.append(f"{tag}: starts on the same words as the shot before; use later words")
            continue
        cursor = hit + 1
        pl = str(r.get("place") or place).strip().lower()
        both = [x.strip() for x in re.split(r"[/;]", pl)] if r.get("shot") == "split" else [pl]
        for x in both:
            if x not in places:
                bad.append(f"{tag}: place \"{x}\" is not in places{_guess(x, places)}")
        place = both[0] if both[0] in places else place
        asked = str(r.get("shot") or "").strip().lower()
        asked = STAGE_LIKE.get(asked, asked)
        folk = ";".join(map(str, r["who"])) if isinstance(r.get("who"), list) and all(isinstance(x, str) for x in r["who"]) else r.get("who")
        if isinstance(folk, str):
            asked, folk = you_story_tell.set_piece(asked, folk.lower(), things, alias)
        who = _who(folk, people, things, alias, bad, tag)
        th = str(r.get("thing") or "").strip().lower()
        if th and th not in things:
            bad.append(f"{tag}: thing \"{th}\" is not in things{_guess(th, things)}")
            th = ""
        text = " / ".join(str(x).strip() for x in r["text"]) if isinstance(r.get("text"), list) else str(r.get("text") or "").strip()
        inside = str(r.get("inside") or "").strip().lower()
        if inside and alias.get(inside, inside) not in things:
            bad.append(f"{tag}: inside \"{inside}\" is not in things{_guess(inside, things)}")
            inside = ""
        inside = alias.get(inside, inside)
        kind = asked or ("reveal" if inside else "thing" if th and not who else "sign" if text and not who else "medium")
        kind, data = KIND_LIKE.get(kind, kind), None
        if kind in GFX:
            data, text = you_story_gfx.read(kind, text, tag, people, things, alias, bad, icon_of)
        if kind not in SHOTS:
            bad.append(f"{tag}: shot \"{kind}\"{_guess(kind, SHOTS)}; use one of {', '.join(SHOTS)}")
            kind = "medium"
        if kind in ("thing", "hand", "reveal", "ride") and not th:
            th = next((q["thing"] for q in who if q["thing"]), "")
            if not th and kind in ("thing", "reveal", "ride"):
                bad.append(f"{tag}: a {kind} shot needs \"thing\"")
        if kind == "sign" and not text:
            bad.append(f"{tag}: a sign shot needs \"text\"")
        if kind == "split" and len(who) != 2:
            bad.append(f"{tag}: a split shot needs two people in \"who\"")
        crowd = {}
        if r.get("crowd"):
            c = str(r["crowd"]).lower().replace(",", " ").split()
            f = next((FEELS_LIKE.get(x, x) for x in c if x in FEEL or x in FEELS_LIKE), "calm")
            crowd = {"n": max(3, min(40, int(next((x for x in c if x.isdigit()), 12)))), "feel": f}
        if kind in ("medium", "close", "low", "top", "over", "door", "window", "chase", "ride") and not who:
            if (crowd or r.get("with")) and kind not in STAGE:
                kind = "wide"
            else:
                bad.append(f"{tag}: nobody is in it: add \"who\" (or use a thing, sign or wide shot)")
        if kind == "wide" and not who and not crowd and not r.get("with"):
            crowd = {}                                             # an empty place is fine as an opening
        wth = []
        for x in _list(r.get("with")):
            wth.append(x.lower()) if x.lower() in things else bad.append(f"{tag}: with \"{x}\" is not in things{_guess(x.lower(), things)}")
        fx = []
        for x in _list(r.get("fx")):
            fx.append(x.lower()) if x.lower() in FX else bad.append(f"{tag}: fx \"{x}\"{_guess(x.lower(), FX)}; use {', '.join(FX)}")
        whole = re.sub(r"^(broken|smashed|cracked|torn) ", "", th)        # it breaks in this picture, so it starts whole
        if str(r.get("move") or "").lower() == "break" and whole in things:
            th = whole
        for key, options in (("on", SIGNS), ("move", MOVES), ("cam", CAMS), ("mark", MARKS), ("cut", CUTS)):
            if r.get(key) and str(r[key]).lower() not in options:
                bad.append(f"{tag}: {key} \"{r[key]}\"{_guess(str(r[key]).lower(), options)}; use {', '.join(options)}")
        if len(text) > 48 and kind not in GFX:
            bad.append(f"{tag}: text is {len(text)} letters; keep it under 48, the voice says the rest")
        if len(who) > 5:
            bad.append(f"{tag}: at most 5 people; use \"crowd\": \"20 happy\" for more")
        rows.append({"i": i + 1, "tag": tag, "w": hit, "a": 0.0 if not rows else words[hit]["s"] - 0.06, "kind": kind, "place": both[0], "places": both if len(both) == 2 else None, "who": who, "with": wth,
                     "thing": th, "text": text, "on": str(r.get("on") or "").lower(), "move": str(r.get("move") or "").lower(), "fx": fx, "crowd": crowd, "cam": str(r.get("cam") or "").lower(), "data": data, "mark": str(r.get("mark") or "").lower(), "cut": str(r.get("cut") or "").lower(), "inside": inside})
    for r, n in zip(rows, rows[1:] + [None]):
        r["b"] = n["a"] if n else end
        r["said"] = _said(words, r["a"], r["b"])
        if r["data"] and r["data"]["items"]:
            you_story_gfx.time(r["kind"], r["data"], r["said"], r["a"], r["b"] - r["a"], words_to_numbers)
    asked = len(bad)
    you_story_tell.boxes(rows, things, alias)
    _grounded(rows, words, alias, things, people, bad)
    if rows and rows[-1]["b"] - rows[-1]["a"] > 9 and asked == 0:
        w = words[rows[-1]["w"]:]
        bad.insert(0, f"the shots stop too early: after shot {rows[-1]['i']} the voice still says \"{' '.join(x['w'] for x in w[6:26])}...\". Write the shots for the rest")
    if bad:
        more = f"\n(and {len(bad) - 40} more after these)" if len(bad) > 40 else ""
        return f"NOT READY: {len(bad)} thing(s) to fix in story.json, then call story_check again:\n" + "\n".join(f"- {x}" for x in bad[:40]) + more
    you_story_tell.tell(rows, places, things, people, alias, lambda t: you_story_gfx.read("bars", t, "", people, things, alias, [], icon_of)[0])
    film = _cut(rows, words, end, looks, places, things)
    film["shape"] = _shape(P)
    (P / "film.json").write_text(json.dumps(film, ensure_ascii=False, indent=0), encoding="utf-8")
    need = _needs(P, film)
    d_ = [s["b"] - s["a"] for s in film["shots"]]
    kinds = {k: sum(1 for s in film["shots"] if s["kind"] == k) for k in SHOTS}
    return (f"OK: {len(rows)} rows became {len(film['shots'])} shots in {end:.1f} s, a new picture every {sum(d_) / len(d_):.1f} s.\n"
            f"Shots: {', '.join(f'{k} {v}' for k, v in kinds.items() if v)}.\n"
            + _worth(words, alias, rows, places) +
            (f"{len(need)} picture(s) to paint ({', '.join(n for n, _ in need[:30])}). Next: story_paint, then story_stills." if need else "Every picture is painted. Next: story_stills."))


def _shown(r: dict) -> set:
    return {q["id"] for q in r["who"]} | {q["thing"] for q in r["who"]} | set(r["with"]) | {r["thing"], r.get("inside") or ""} | {i.get(k) or "" for i in [*(r.get("data") or {}).get("items", []), *(r.get("data") or {}).get("rows", [])] for k in ("id", "thing")}


def _grounded(rows, words, alias, things, people, bad) -> None:
    """What is said is seen, numbers agree, nothing drags, people act."""
    for j, r in enumerate(rows):
        near = [x for x in (rows[j - 1] if j else None, r, rows[j + 1] if j + 1 < len(rows) else None) if x]
        seen, txt = set().union(*(_shown(x) for x in near)), " ".join(x["text"] for x in near).lower().replace(",", "")
        said = " ".join(_norm(w["w"]) for w in r["said"])
        seen |= {x["on"] for x in near if x["text"]}
        seen |= {w for x in near if x.get("data") for t in re.findall(r"\w+", x["text"].lower()) for w in (t, t.rstrip("s"))}      # a word written in a graphic is seen
        seen |= {x["kind"] for x in near if x["kind"] in ("door", "window")} | {w for x in near if x["kind"] == "sign" for w in re.findall(r"\w+", x["text"].lower())}      # the door that is kicked in; words of a message
        parts = {w for x in seen for w in x.split()}               # a "broken mop" in the picture is also the mop, a sign on a screen is a screen
        quote = r["said"] and all(str(w.get("who") or "narrator").lower() != "narrator" for w in r["said"])      # somebody speaks: people they only talk about stay away
        for a, k in alias.items():
            if quote and k in people:
                continue
            if re.search(rf"\b{re.escape(_norm(a) if ' ' not in a else a)}(s|es)?\b", said) and k not in seen and not set(k.split()) & parts and a not in parts:
                bad.append(f"{r['tag']}: the voice says \"{a}\" but {k} is not in the picture; put {k} in \"who\", \"with\" or \"thing\"")
        for v, _, raw in words_to_numbers(" ".join(w["w"] for w in r["said"])):
            if v > 3 and not re.search(rf"(?<![\d.]){re.escape(_fmt(v))}(?![\d])", txt) and raw.lower() not in txt and not any(x["crowd"] and abs(x["crowd"]["n"] - v) < 1 for x in near):
                bad.append(f"{r['tag']}: the voice says \"{raw}\"; write {_fmt(v)} in \"text\" (it is put on the object, or on a sign)")
        if r["text"]:
            around = _said(words, r["a"] - 9, r["b"] + 9)
            heard = " ".join(w["w"] for w in around)
            nums = {_fmt(v) for v, _, _ in words_to_numbers(heard)} | set(re.findall(r"\d+(?:\.\d+)?", heard.replace(",", "")))
            for n in re.findall(r"\d+(?:\.\d+)?", r["text"].replace(",", "")):
                if _fmt(float(n)) not in nums and n not in nums and not re.search(rf"{re.escape(n)}", "".join(sorted(nums))):
                    bad.append(f"{r['tag']}: text shows {n} but the voice does not say {n} there")
        d = r["b"] - r["a"]
        if d > (9 if r.get("data") and len(r["data"]["items"]) > 1 else 7):
            mid = [w["w"] for w in r["said"]]
            bad.append(f"{r['tag']}: {d:.1f} s with one row; add another shot, for example at \"{' '.join(mid[len(mid) // 2:len(mid) // 2 + 4])}\"")
        if d < 0.45:
            bad.append(f"{r['tag']}: only {d:.2f} s; join it with the next one")
    n = len(rows)
    if n >= 8:
        lazy = [r for r in rows if r["who"] and all(q["do"] in STILL for q in r["who"]) and r["kind"] not in ("thing", "hand", "sign", *STAGE, *GFX)]
        if len(lazy) > 0.45 * n:
            bad.append(f"boring: in {len(lazy)} of {n} shots people only stand, talk, hold or look. Give at least {len(lazy) - int(0.4 * n)} of them a real action from their line (shots {', '.join(str(r['i']) for r in lazy[:14])})")
        gfx = [r for r in rows if r["kind"] in GFX]
        if len(gfx) > max(2, 0.2 * n):
            bad.append(f"too many graphics: {len(gfx)} of {n} shots; keep the {max(2, int(0.2 * n))} that explain most and let people act in the others (graphics now: {', '.join(str(r['i']) for r in gfx[:20])})")
        for x, y in zip(rows, rows[1:]):
            if x["kind"] in GFX and y["kind"] in GFX:
                bad.append(f"shots {x['i']} and {y['i']} are two graphics in a row; put a person or an object between them")
        obj = [r for r in rows if r["kind"] in ("thing", "hand", "sign", *STAGE, *GFX)]
        if len(obj) < 0.15 * n:
            bad.append(f"boring: only {len(obj)} of {n} shots show an object close (thing, hand, sign); make it at least {math.ceil(0.15 * n)}")
        for k in range(len(rows) - 3):
            q = rows[k:k + 4]
            if len({(x["kind"], x["place"], tuple(w["id"] for w in x["who"]), tuple(w["do"] for w in x["who"])) for x in q}) == 1:
                bad.append(f"boring: shots {q[0]['i']} to {q[3]['i']} are the same picture; change the shot, the person or the action")
                break


def _worth(words, alias, rows, places=()) -> str:
    """Nouns-looking words said often that nothing shows: a hint, not a mistake."""
    n, known = {}, {_norm(x) for a in [*alias, *places] for x in a.split()} | STOP | set(SAME)
    txt = " ".join(r["text"].lower() for r in rows)
    for w in words:
        x = _norm(w["w"])
        if len(x) > 4 and x not in known and x.rstrip("s") not in known and not re.search(r"(ly|ing|ed)$", x) and x not in txt and not _verb(x):
            n[x] = n.get(x, 0) + 1
    top = [w for w, k in sorted(n.items(), key=lambda q: -q[1]) if k > 1][:8]
    return f"Said more than once and never drawn (add them only if they are things you can see): {', '.join(top)}.\n" if top else ""


# ---- rows -> shots ------------------------------------------------------------------------------------------------
def _beat(r: dict) -> float:
    """Seconds after the row starts when its action happens: on the action's own word, else on the thing's name, else early."""
    if r.get("data"):
        return round(r["data"]["items"][-1]["at"], 3)
    d, verbs, names = r["b"] - r["a"], {q["do"] for q in r["who"]}, {x for q in r["who"] for x in q["thing"].split()} | set(r["thing"].split())
    if r["kind"] in STAGE:                                      # the door is heard before it flies: a moment of waiting, then the word
        return round(min(max(d * 0.38 if r.get("act") == "close" else 0.42, (r.get("when") or 0.4) + 0.08), max(0.42, min(d * 0.55, d - (1.9 if r.get("then") else 0.8)))), 3)
    t = next((w["s"] for w in r["said"] if _verb(_norm(w["w"])) in verbs - STILL), None) or next((w["s"] for w in r["said"] if _norm(w["w"]).rstrip("s") in {x.rstrip("s") for x in names}), None)
    return round(min(max(0.32, (t - r["a"]) if t else 0.4), max(0.32, min(d * 0.6, d - 0.45))), 3)


def _alt(r: dict, j: int) -> dict:
    """The next picture of a long row: a new size and a new subject, never the same frame held."""
    k, who = r["kind"], r["who"]
    q = who[0] if who else None
    held = next((x for x in who if x["thing"] and x["do"] in ("hold", "show", "carry", "give", "take", "eat", "drink", "read", "hide", "catch")), None)
    if j % 2 == 0:
        return {}
    if held and k in ("medium", "wide", "low") and j == 1:
        return {"kind": "hand", "who": [held], "thing": held["thing"]}
    if r["crowd"] and k == "wide":
        return {"kind": "medium"}
    if k in ("thing", "hand", "sign"):
        return {"kind": "close", "who": [q], "text": "" if k != "sign" else r["text"]} if q else {"cam": "snap", "move": "hold" if r["move"] in ("rise", "grow", "fall", "come") else r["move"]}
    if q and len(who) > 1:
        o = who[j // 2 % len(who)] if k != "over" else who[-1]
        return {"kind": "close" if o["do"] not in MOVERS else "medium", "who": [o]}
    if q and q["do"] in MOVERS:
        return {"kind": "low" if k != "low" else "medium"}
    return {"kind": "medium" if k in ("close", "wide", "top") else "close"} if q else {"cam": "snap"}


def _step(s: dict, words: list) -> float:
    """A picture held longer than 1.7 s gets a second beat on a spoken word near its middle: the camera snaps, the pose or the thing changes. 0 = none."""
    d = s["b"] - s["a"]
    if d < 1.7 or s["kind"] in ("top", "split", *STAGE, *GFX) or s["move"] in ("fly", "drive", "break", "come") and s["kind"] == "thing" or {"run", "fly", "drive"} & {q["do"] for q in s["who"]}:
        return 0
    lo, hi = max(0.7, s["beat"] - s["lead"] + 0.35), d - 0.55               # after the action itself, and never right before the cut
    if lo > hi:
        return 0
    at = [w["s"] - s["a"] for w in words if lo <= w["s"] - s["a"] <= hi]
    return round(min(at, key=lambda x: abs(x - d * 0.52), default=min(max(lo, d * 0.52), hi)), 3)


def wish_(rows: list, s: dict) -> str:
    return next((r.get("cut", "") for r in rows if r["i"] == s["row"]), "") if s["lead"] < 0.01 else ""


def _cut(rows, words, end, looks, places, things) -> dict:
    shots, back, cams, prev = [], {}, ("push", "pull", "left", "push", "right"), None
    snap = lambda t: round(round(t * FPS) / FPS, 4)
    for r in rows:
        d, beat = r["b"] - r["a"], _beat(r)
        for q in r["who"]:                                 # everybody keeps their own side of a place, so eyes meet across the cuts
            back.setdefault(r["place"], {}).setdefault(q["id"], "side" if len(back.get(r["place"], {})) % 2 else "front")
        parts = 1 if d <= 3.1 or r.get("data") or r.get("face") or r["kind"] in STAGE or "freeze" in r["fx"] else math.ceil(d / 2.5)
        cuts = [r["a"]]
        for j in range(1, parts):                          # cut on the word nearest to an even split
            aim = r["a"] + d * j / parts
            w = min((w["s"] - 0.05 for w in r["said"] if cuts[-1] + 0.9 < w["s"] - 0.05 < r["b"] - 0.9), key=lambda s: abs(s - aim), default=None)
            if w is not None and w > cuts[-1]:
                cuts.append(w)
        if r.get("face"):                                  # the thing happens, then the face of whoever saw it
            cuts.append(max(r["a"] + beat + (1.2 if r["kind"] == "door" else 0.95 if r["kind"] in STAGE else 0.6), r["b"] - 1.5))
        if r.get("then"):
            cuts.append(r["a"] + beat + 0.75)
        for j, a in enumerate(cuts):
            s = {k: r.get(k) for k in ("act", "paint", "inside", "from", "view", "years", "yi")} | {k: r.get(k) for k in ("kind", "place", "places", "who", "with", "thing", "text", "on", "move", "fx", "crowd", "cam", "data")} | {"mark": r.get("mark", ""), "markAt": beat + 0.2} | ({"kind": "close", "who": [{"id": r["face"], "do": "stand", "thing": "", "feel": "shock", "face": 0}], "thing": "", "with": [], "text": "", "move": "", "crowd": {}, "cam": "snap", "years": None, "fx": [f for f in r["fx"] if f in ("dark", "alarm", "rain", "snow", "old")]} if j and r.get("face") else {**r["then"], "with": [], "text": "", "cam": ""} if j and r.get("then") else _alt(r, j) if j else {})
            same = prev and j == 0 and s["kind"] == prev["kind"] and s["place"] == prev["place"] and [q["id"] for q in s["who"]] == [q["id"] for q in prev["who"]]
            if same and s["kind"] in ("medium", "close") and len(s["who"]) == 1 and s["who"][0]["do"] not in MOVERS and not s["with"]:
                s["kind"] = "close" if s["kind"] == "medium" else "medium"
            people = [q for q in s["who"] if q["id"] in looks]
            bk = back[r["place"]].get(people[0]["id"], "front") if people else ("side" if len(shots) % 3 == 0 else "front")
            n, who = len(s["who"]), []
            for i, q in enumerate(s["who"]):
                own = back[r["place"]].get(q["id"], "front")
                who.append({**q, "face": q["face"] or ((1 if own == "front" else -1) if n == 1 else 1 if i < n / 2 else -1), "talks": q["do"] in ("talk", "listen")})
            if s["kind"] in ("medium", "close") and any(q["do"] == "fall" for q in who):
                s["kind"] = "low" if n == 1 else "wide"                    # somebody on the floor is not in a waist-up picture
            if s["kind"] == "top" and any(q["id"] in things for q in who):
                s["kind"] = "wide"
            table = "table" in s["with"]
            on_thing = s["text"] and (s["kind"] in (*GFX, "thing", "hand", "sign") or any(q["thing"] or q["id"] in things for q in who[:1]))
            act = [q["do"] for q in who]
            s.update(a=snap(a), who=who, table=table, back=bk, beat=beat, lead=round(snap(a) - snap(r["a"]), 4), n=len(shots), on=s["on"] or ("board" if len(s["text"]) < 14 else "paper"),
                     cam=s["cam"] or ("snap" if {"shock", "scared"} & {q["feel"] for q in who} and s["kind"] == "close" else cams[len(shots) % 5]), tag=bool(s["text"]) and not on_thing and s["kind"] != "split" or (bool(s["text"]) and s["kind"] == "split"),
                     shake=bool({"catch", "fall", "hit", "drop"} & set(act)) or s["move"] in ("fall", "break") or "impact" in s["fx"], row=r["i"])
            shots.append(s)
            prev = s
    for s, n in zip(shots, shots[1:] + [None]):
        s["b"] = n["a"] if n else snap(end)
        s["step"] = _step(s, words)
        m, d = s["markAt"] - s["lead"], s["b"] - s["a"]                         # the pen draws once, in the part of the row where it happens, and stays long enough to be seen
        s["mark"], s["markAt"] = (s["mark"] if m > -0.01 and (m < d - 0.1 or not (n and n["row"] == s["row"])) else ""), round(max(0.05, min(m, d - 0.7)), 3)
    for p, s in zip(shots, shots[1:]):                     # the camera is thrown after the thing that was thrown
        q = next((q for q in p["who"] if q["do"] in ("throw", "hit") and p["b"] - p["a"] - (p["beat"] - p["lead"]) < 1.6), None)
        if (q and s["place"] == p["place"] and s["who"] and s["kind"] in ("medium", "close", "hand", "wide", "low") or wish_(rows, s) == "whip") and min(p["b"] - p["a"], s["b"] - s["a"]) > 0.6 and wish_(rows, s) in ("", "whip"):
            p["out_"] = s["in_"] = "whip"
            p["way"] = s["way"] = q["face"] if q else 1
    last, turn, wish = -99.0, 0, {r["i"]: r.get("cut", "") for r in rows}
    for p, s in zip(shots, shots[1:]):                     # a drawn transition when the story moves to another place: not often, never over a very short shot
        if s.get("in_") == "whip":
            continue
        ask = wish[s["row"]] if s["lead"] < 0.01 else ""
        auto = s["place"] != p["place"] and s["a"] - last > 12 and s["lead"] < 0.01
        if ask != "none" and (ask or auto) and min(p["b"] - p["a"], s["b"] - s["a"]) > 0.75 and "freeze" not in p["fx"]:
            p["out_"] = s["in_"] = ask or CUTS[turn % 2]
            last, turn = s["a"], turn + 1
    says = []
    for w in words:
        k = str(w.get("who") or "").lower()
        if k in looks:
            says.append([w["s"], w["e"], k]) if not (says and says[-1][2] == k and w["s"] - says[-1][1] < 0.25) else says[-1].__setitem__(1, w["e"])
    return {"end": snap(end), "people": looks, "places": places, "things": things, "says": says, "shots": shots}


# ---- pictures -----------------------------------------------------------------------------------------------------
STYLE = ("Background art for a high quality 3D-looking animated cartoon series: solid chunky rounded shapes with real depth and correct perspective, clean thin dark indigo ink "
         "outlines around every object, soft cel shading, rich saturated colours, crisp and detailed, widescreen 16:9")
NOTEXT = "No text, no letters, no logos, no watermark"
ANGLE = {"front": "Now the camera stands closer and looks straight at one wall or side of this place, at eye level, with its main furniture or scenery across the lower part of the picture",
         "side": "A completely different picture of the same place, not the same view again: the camera has turned 90 degrees and stands close to the opposite wall, looking straight and flat at that wall at eye level. The far end seen in the reference is not visible; other furniture and objects in the same style and colours",
         "low": "Now a dramatic very low camera almost on the ground, looking up in strong perspective, the ground filling the lower third",
         "top": "Now a top-down bird's-eye view straight down from above: the floor or ground seen from exactly above, furniture only along the edges, the middle empty"}
LIB = Path.home() / ".cache" / "you_story_art"


def _uses(film: dict) -> dict:
    n = {}
    for s in film["shots"]:
        k = s["kind"]
        for i, p in enumerate(s["places"] or [s["place"]]):
            a = {"wide": "wide", "chase": "wide", "window": "wide", "ride": "wide", "low": "low", "top": "top"}.get(k) or (("side" if i else "front") if k == "split" else "front" if len(s["who"]) > 1 and k == "medium" else s["back"])
            n[(p, a)] = n.get((p, a), 0) + 1
    return n


def _prompts(film: dict) -> tuple[dict, dict, dict]:
    """(wide views, other angles, things): name -> prompt. An angle is painted only when the film uses it enough; else the wide view is cropped."""
    use, wide, more, things = _uses(film), {}, {}, {}
    look = STYLE.replace("widescreen 16:9", "a tall vertical 9:16 picture filled from top to bottom, with open sky, ceiling or high walls in the upper half") if film.get("shape") == "9:16" else STYLE
    for p, v in film["places"].items():
        if not any(k[0] == p for k in use):
            continue
        light = "calm blue moonlight with a few warm lamps" if v["night"] else "warm golden sunlight with clear soft shadows"
        wide[f"{p}_wide"] = f"{look}. Wide establishing view of {v['draw'].rstrip('.')}. {light}. Eye-level camera, a big empty open {'ground' if v['outside'] else 'floor'} fills the lower third. Empty background with no people and no characters. {NOTEXT}"
        for a, least in (("front", 2), ("side", 3), ("low", 2), ("top", 2)):
            if use.get((p, a), 0) >= least:
                more[f"{p}_{a}"] = (f"{look}. The exact same place as in the reference picture ({v['draw'].rstrip('.')}), same furniture, same colours, same light, same drawing style. {ANGLE[a]}. "
                                    f"Empty background with no people and no characters. {NOTEXT}")
    for t in sorted({x for s in film["shots"] for x in _shown(s)} & set(film["things"])):
        v = film["things"][t]
        if not v.get("ready"):
            view = "exact side view facing right" if v["made"] in ("engine", "animal") else "seen from the front at eye level"
            things[f"o_{t}"] = f"{STYLE}. One single object centred on a plain pure white background, whole object visible, no shadow, no hands, no people: {v['draw'].rstrip('.')}, {view}. {NOTEXT}"
    return wide, more, things


def _file(P: Path, n: str) -> Path:
    return P / "scenes" / "art" / f"{re.sub(r'[^a-z0-9]+', '-', n.lower())}.webp"


def _key(prompt: str) -> Path:
    return LIB / f"{hashlib.md5(prompt.encode()).hexdigest()}.webp"


def _sig(P: Path) -> dict:
    f = P / "scenes" / "art" / "made.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def _needs(P: Path, film: dict) -> list:
    """Pictures still to paint; ones painted for an earlier film come from the library first."""
    made, out = _sig(P), []
    for group in _prompts(film):
        for n, p in group.items():
            f, h = _file(P, n), _key(p).stem
            if f.exists() and made.get(n) == h:
                continue
            if _key(p).exists():
                f.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(_key(p), f)
                made[n] = h
            else:
                out.append((n, p))
    if (P / "scenes" / "art").exists():
        (P / "scenes" / "art" / "made.json").write_text(json.dumps(made, indent=0), encoding="utf-8")
    return out


def cutout(src: Path, dst: Path) -> None:
    """A thing painted on white -> transparent. White joined to the border goes, and small closed white holes (a handle); a white plate stays."""
    import numpy as np
    from PIL import Image
    from scipy import ndimage as nd
    a = np.asarray(Image.open(src).convert("RGB")).astype(int)
    m = a.min(2)
    lab, k = nd.label(m > 234)
    edge = set(np.unique(np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]])) - {0}
    idx = range(k + 1)
    area, pure = nd.sum(np.ones_like(m), lab, idx), nd.mean(m > 251, lab, idx)      # pure: paper white, not a shiny highlight
    body = m.size - sum(area[i] for i in edge)
    kill = np.isin(lab, [i for i in range(1, k + 1) if i in edge or (250 < area[i] < 0.25 * body and pure[i] > 0.6)])
    keep, n = nd.label(~kill)
    if n > 1:                                                          # crumbs of paper noise around it
        size = nd.sum(np.ones_like(m), keep, range(n + 1))
        kill |= np.isin(keep, [i for i in range(1, n + 1) if size[i] < 0.002 * m.size])
    if (~kill).sum() < 0.01 * m.size:
        raise ValueError("nothing left after cutting it out")
    ring = nd.binary_dilation(kill, iterations=1) & ~kill
    al = np.where(kill, 0, np.where(ring & (m > 120), np.clip(255 - (m - 120) * 2, 0, 255), 255))
    ys, xs = np.where(al > 0)
    im = Image.fromarray(np.dstack([a, al]).astype("uint8")[ys.min():ys.max() + 1, xs.min():xs.max() + 1])
    im.thumbnail((1500, 1500))
    im.save(dst, quality=92, method=4)


def fix(project: str, rows: str = "", things: str = "") -> str:
    """Change many rows in one step and check again: rows = [{"row": 5, ...the whole new shot...}, {"row": 9, "delete": true},
    {"after": 12, ...a new shot...}], things = {"name": {...}} to add or change. The row numbers are those of the last check."""
    P = kit._project(project)
    files = [P / "story.json", *sorted(P.glob("shots_*.json"), key=lambda f: int(re.search(r"\d+", f.stem)[0]))]
    docs, flat = [], []
    for f in files:
        d = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        shots = d.setdefault("shots", []) if isinstance(d, dict) else d
        docs.append((f, d, shots))
        flat += [(shots, r) for r in list(shots)]
    try:
        rows, things = (json.loads(x) if isinstance(x, str) and x.strip() else x or None for x in (rows, things))
    except ValueError as exc:
        return f"Nothing was changed: not valid JSON ({exc}). Send rows as a JSON list, things as a JSON object."
    new = []
    for r in rows or []:
        n = r.get("row", r.get("after"))
        if not isinstance(n, int) or not (1 <= n <= len(flat) or (n == 0 and "after" in r)):
            return f"Nothing was changed: {json.dumps(r)[:120]} needs \"row\" or \"after\" with a number from 1 to {len(flat)}"
        if "row" in r and not r.get("delete") and not r.get("at"):
            return f"Nothing was changed: row {n} needs its whole new shot, with \"at\""
        new.append((n, r))
    for n, r in sorted((x for x in new if "row" not in x[1]), key=lambda x: -x[0]):       # added from the end, so numbers stay true
        shots, old = flat[max(n, 1) - 1]
        shots.insert(next(i for i, x in enumerate(shots) if x is old) + (1 if n else 0), {k: v for k, v in r.items() if k != "after"})
    for n, r in (x for x in new if "row" in x[1]):
        shots, old = flat[n - 1]
        i = next(i for i, x in enumerate(shots) if x is old)
        if r.get("delete"):
            shots.pop(i)
        else:
            shots[i] = {k: v for k, v in r.items() if k != "row"}
            flat[n - 1] = (shots, shots[i])
    if things:
        docs[0][1].setdefault("things", {}).update(things)
    for f, d, shots in docs:
        text = json.dumps(d, ensure_ascii=False, indent=1)
        if shots:                                                  # one shot per line, easy to read and cheap to read again
            lines = "[\n" + ",\n".join("  " + json.dumps(x, ensure_ascii=False) for x in shots) + "\n ]"
            text = lines if d is shots else json.dumps({**d, "shots": "@@"}, ensure_ascii=False, indent=1).replace('"@@"', lines)
        f.write_text(text, encoding="utf-8")
    return check(project)


def paint(project: str, log=lambda m: None) -> str:
    """Paint what is missing: wide views and things first, then the other angles with the wide view as the reference."""
    from PIL import Image

    from agent_kit.paint_cast import _run_flow
    P = kit._project(project)
    if not (P / "film.json").exists():
        raise RuntimeError("call story_check first (it must say OK)")
    film, raw = json.loads((P / "film.json").read_text(encoding="utf-8")), P / "paint"
    raw.mkdir(exist_ok=True)
    (P / "scenes" / "art").mkdir(parents=True, exist_ok=True)
    LIB.mkdir(parents=True, exist_ok=True)
    first, notes, before = {**_prompts(film)[0], **_prompts(film)[2]}, [], len(_needs(P, film))
    for stage in (0, 1):
        todo, jobs = [(n, p) for n, p in _needs(P, film) if (n in first) == (stage == 0)], []
        for n, p in todo:
            slug = _file(P, n).stem
            ref = raw / f"{re.sub(r'_[a-z]+$', '_wide', n).replace(' ', '-').replace('_', '-')}.png"
            if stage and not ref.exists():                             # the wide view came from the library
                w = _file(P, n.rsplit("_", 1)[0] + "_wide")
                if not w.exists():
                    continue
                Image.open(w).convert("RGB").save(ref)
            (raw / f"{slug}.png").unlink(missing_ok=True)
            jobs.append({"name": slug, "prompt": p, "refs": [str(ref)] if stage else [], "tall": film.get("shape") == "9:16" and not n.startswith("o_")})
        if not jobs:
            continue
        log(f"painting {len(jobs)} picture(s) with Flow")
        jf = raw / "job.json"
        jf.write_text(json.dumps({"id": f"you_{P.name}_{stage}", "raw": str(raw / "raw"), "sheets": jobs}, indent=1), encoding="utf-8")
        said = []
        code = _run_flow(jf, raw, lambda m: (said.append(str(m)), log(m)))
        if code == 4:
            raise RuntimeError("Flow is busy with another job; nothing was sent. Go on with story_stills: missing pictures get a simple drawn place, and the app paints them before it renders if Flow is free.")
        made = _sig(P)
        for n, p in todo:
            src, dst = raw / f"{_file(P, n).stem}.png", _file(P, n)
            if not src.exists():
                continue
            try:
                cutout(src, dst) if n.startswith("o_") else Image.open(src).convert("RGB").save(dst, quality=93, method=4)
            except ValueError as exc:
                notes.append(f"{n}: {exc}")
                continue
            shutil.copyfile(dst, _key(p))
            made[n] = _key(p).stem
            (P / "scenes" / "art" / "made.json").write_text(json.dumps(made, indent=0), encoding="utf-8")
        if not any((raw / f"{j['name']}.png").exists() for j in jobs):
            notes += [x for x in said[-3:]]
            break
    left = [n for n, _ in _needs(P, film)]
    return (f"painted {before - len(left)} of {before} missing picture(s)." + (f" Still missing: {', '.join(left)} (call story_paint again once; if it fails again, go on)." if left else " Everything is painted.")
            + ("\n" + "\n".join(notes) if notes else "") + "\nNext: story_stills.")


# ---- pages, stills, pictures of the film ----------------------------------------------------------------------------
def _art(P: Path, film: dict) -> dict:
    a = {}
    for group in _prompts(film):
        for n in group:
            f = _file(P, n)
            if f.exists():
                a[n] = f"/@scene/art/{f.name}"
            elif n.endswith("_wide") and film.get("shape") == "9:16" and _file(P.with_name(P.name.removesuffix("_short")), n).exists():     # no tall painting yet: the middle of the wide one
                shutil.copyfile(_file(P.with_name(P.name.removesuffix("_short")), n), f.with_name(f"cut-{f.name}"))
                a[n] = f"/@scene/art/cut-{f.name}"
            elif n.startswith("o_") and icon_of(n[2:]):                       # Flow could not paint it: a ready object is better than a card with its name
                a[n] = _icon_file(P, icon_of(n[2:]))
    for t, v in film["things"].items():
        if v.get("icon"):
            a[f"o_{t}"] = _icon_file(P, v["icon"])
    for t in ("table", "chair"):
        if film["things"].get(t, {}).get("ready") and f"o_{t}" not in a:
            a[f"o_{t}"] = f"/agent_kit/looks/you_story/art/{t}.webp"
    return a


def _level(P: Path) -> list:
    """How loud the voice is in every frame: it opens the mouth of whoever speaks."""
    import numpy as np
    x = _pcm(Path(json.loads((P / "voice" / "sentences.json").read_text(encoding="utf-8"))["voice"]), 16000)
    n = 16000 // FPS
    x = x[: len(x) // n * n].reshape(-1, n)
    return [round(float(v), 3) for v in np.sqrt((x * x).mean(1))]


def _pages(P: Path, film: dict, piece: float = 40.0) -> list:
    """One page for each ~40 s of shots -> [(html, start, frames, key)]."""
    level, art, out, cur = _level(P), _art(P, film), [], []
    stamp = "".join(f"{f.name}{hashlib.md5(f.read_bytes()).hexdigest()}" for f in (LOOK / "engine.js", LOOK / "cast.js", LOOK / "gfx.js", LOOK / "stage.js"))
    groups, caps = [], _caps(_spelled(_scope(P)[0], (P / "script.txt").read_text(encoding="utf-8-sig") if (P / "script.txt").exists() else "") if (P / "script.txt").exists() else _scope(P)[0]) if film.get("shape") == "9:16" else []
    for s in film["shots"]:
        if cur and s["b"] - cur[0]["a"] > piece:
            groups.append(cur)
            cur = []
        cur.append(s)
    groups += [cur] if cur else []
    for i, g in enumerate(groups):
        a, b = g[0]["a"], g[-1]["b"]
        names = {x for s in g for x in _shown(s)} | {"table", "chair"}
        spots = {p for s in g for p in (*(s["places"] or [s["place"]]), s.get("from"), s.get("view")) if p}
        mine = {k: v for k, v in art.items() if (k[2:] in names if k.startswith("o_") else k.rsplit("_", 1)[0] in spots)}
        data = {"t0": a, "shots": g, "things": {k: {"size": v["size"]} for k, v in film["things"].items() if k in names}, "places": {k: {"outside": v["outside"], "night": v["night"]} for k, v in film["places"].items() if k in spots},
                "art": mine, "says": [s for s in film["says"] if s[1] > a and s[0] < b], "level": level[round(a * FPS):round(b * FPS) + 2]}
        if film.get("shape") == "9:16":
            data |= {"shape": "9:16", "words": [g_ for g_ in caps if g_[-1][2] > a and g_[0][1] < b]}
        js = lambda v: json.dumps(v, ensure_ascii=False).replace("</", "<\\/")
        page = (f"<!doctype html><html><head><meta charset=\"utf-8\"></head><body><script>window.PEOPLE = {js(film['people'])};\nwindow.FILM = {js(data)};</script>\n"
                "<script type=\"module\" src=\"/agent_kit/looks/you_story/engine.js\"></script></body></html>\n")
        f = P / "scenes" / f"part_{i + 1:03d}.html"
        if not f.exists() or f.read_text(encoding="utf-8") != page:
            f.write_text(page, encoding="utf-8")
        pics = "".join(hashlib.md5((P / "scenes" / "art" / Path(v).name).read_bytes()).hexdigest() for v in mine.values() if v.startswith("/@scene"))
        out.append((f, a, round((b - a) * FPS), hashlib.md5((page + stamp + pics).encode()).hexdigest()))
    for f in (P / "scenes").glob("part_*.html"):
        if f not in [o[0] for o in out]:
            f.unlink()
    return out


def _node(args: list, cancel=lambda: False, tick=lambda ev: None) -> dict:
    p = subprocess.Popen(["node", str(HERE / "scene.mjs"), *map(str, args)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    last, tail = {}, []
    try:
        for ln in p.stdout:
            tail = (tail + [ln])[-8:]
            if ln.startswith("{"):
                try:
                    last = json.loads(ln)
                except ValueError:
                    continue
                tick(last)
            if cancel():
                raise RuntimeError("Stopped.")
    finally:
        if p.poll() is None:
            try:
                p.wait(20)
            except subprocess.TimeoutExpired:
                p.terminate()
    if last.get("event") != "done":
        raise RuntimeError(last.get("message") or "".join(tail)[-600:])
    return last


def stills(project: str, shots: str = "") -> list:
    """Contact sheets (30 shots each) of the moment in every shot when its action has happened. Returns [text, sheet paths...]."""
    from PIL import Image, ImageDraw, ImageFont
    P = kit._project(project)
    film = json.loads((P / "film.json").read_text(encoding="utf-8"))
    W_, H_, w_, h_, n_ = (1080, 1920, 270, 480, 9) if film.get("shape") == "9:16" else (1920, 1080, 480, 270, 5)
    want, got, errors = {int(x) for x in re.findall(r"\d+", shots)}, [], []
    (P / "look" / "raw").mkdir(parents=True, exist_ok=True)
    for f, a, frames, _ in _pages(P, film):
        g = [s for s in film["shots"] if a - 1e-3 <= s["a"] < a + frames / FPS - 1e-3 and (not want or s["row"] in want)]
        if not g:
            continue
        at = [min(s["b"] - 0.04, max(s["a"] + 0.3, s["a"] - s["lead"] + s["beat"] + (0.6 if s["kind"] == "door" and s["act"] == "kick" else 0.3), s["a"] + 0.55 * (s["b"] - s["a"]))) - a for s in g]
        r = _node(["--html", f, "--stills", ",".join(f"{t:.3f}" for t in at), "--outdir", P / "look" / "raw", "--w", W_, "--h", H_])
        errors += [str(e) for e in r.get("errors") or []]
        for s, x in zip(g, r["stills"]):
            im = Image.open(x).convert("RGB").resize((w_, h_), Image.LANCZOS)
            got.append((s, im, kit._blank(im)))
            Path(x).unlink(missing_ok=True)
    font, sheets = ImageFont.truetype(str(LOOK / "fonts" / "Outfit-ExtraBold.ttf"), 17), []
    words = json.loads((P / "voice" / "words.json").read_text(encoding="utf-8"))
    for old in (P / "look").glob("sheet_*.jpg"):
        old.unlink()
    for k in range(0, len(got), 30):
        part = got[k:k + 30]
        sh = Image.new("RGB", (w_ * n_, (h_ + 40) * math.ceil(len(part) / n_)), "#181530")
        dr = ImageDraw.Draw(sh)
        for j, (s, im, _) in enumerate(part):
            x, y = j % n_ * w_, j // n_ * (h_ + 40)
            sh.paste(im, (x, y + 40))
            dr.text((x + 6, y + 9), f"{s['row']}  " + " ".join(w["w"] for w in _said(words, s["a"], s["b"]))[:46 if n_ == 5 else 24], font=font, fill="#ffe08a")
        out = P / "look" / f"sheet_{k // 30 + 1}.jpg"
        sh.save(out, quality=82)
        sheets.append(str(out))
    empty = [str(s["row"]) for s, _, b in got if b]
    miss = [n for n, _ in _needs(P, film)]
    return [f"{len(got)} shots on {len(sheets)} sheet(s). The number is the row in story.json, then the words spoken there."
            + (f"\nPAGE ERRORS: {'; '.join(sorted(set(errors))[:5])}" if errors else "") + (f"\nEmpty pictures: rows {', '.join(empty)}" if empty else "")
            + (f"\nNot painted yet (a simple stand-in is drawn): {', '.join(miss)}" if miss else "")
            + "\nLook at every picture: does it show what its words say? Fix the rows that do not (story_check again, then story_stills with shots=\"3,7\"). When all are right you are done: the app renders the film"
            " (without the app: story_render).", *sheets]


# ---- sound --------------------------------------------------------------------------------------------------------
def _pcm(f: Path, sr: int = SR):
    import numpy as np
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True)
    if r.returncode:
        raise RuntimeError(f"could not read {f.name}: {r.stderr.decode(errors='replace')[-300:]}")
    return np.frombuffer(r.stdout, dtype="<f4").copy()


def sounds() -> dict:
    """Every sound effect, made here from nothing (no samples, no licence)."""
    import numpy as np
    R = np.random.default_rng(7)
    T = lambda s: np.arange(int(s * SR)) / SR
    pi2 = 2 * np.pi

    def low(x, k):
        w = np.hanning(k + 2)[1:-1]
        w /= w.sum()
        return np.convolve(np.convolve(x, w, "same"), w, "same")

    def noise(sec, k):
        n = low(R.normal(size=int(sec * SR)), k)
        return n / n.std()

    def air(sec, k0, k1):
        q = T(sec) / sec
        return (noise(sec, k0) * (1 - q) + noise(sec, k1) * q) * np.sin(np.pi * q ** 0.8) ** 2

    def bell(sec, parts):
        t = T(sec)
        return sum(a * np.sin(pi2 * f * t + i) * np.exp(-t * k) for i, (f, a, k) in enumerate(parts))

    def many(one, n, gap, jit=0.0):
        o = np.zeros(int((n * gap + 0.05) * SR) + len(one))
        for i in range(n):
            j = int((i * gap + jit * R.random()) * SR)
            o[j:j + len(one)] += one * (0.75 + 0.5 * R.random())
        return o
    t = T(0.12)
    step = np.sin(pi2 * (95 - 200 * t) * t) * np.exp(-t * 45) + 0.08 * noise(0.12, 30) * np.exp(-t * 70)
    t = T(0.05)
    tick = (np.sin(pi2 * 2100 * t) + 0.6 * np.sin(pi2 * 3350 * t)) * np.exp(-t * 130)
    t = T(0.2)
    slap = 0.5 * noise(0.2, 7) * np.exp(-t * 48) + np.sin(pi2 * 170 * t) * np.exp(-t * 34)
    t = T(0.7)
    boom = np.sin(pi2 * (46 * t + 5.5 * (1 - np.exp(-t * 16)))) * np.exp(-t * 6.5) + 0.12 * noise(0.7, 40) * np.exp(-t * 26)
    t = T(0.16)
    drip = np.sin(pi2 * (520 * t + 2600 * t * t)) * np.exp(-t * 24)
    pop = np.sin(pi2 * (340 * t + 2100 * t * t)) * np.exp(-t * 32)
    sip = np.sin(pi2 * (1250 * t - 2700 * t * t)) * np.exp(-t * 20)
    t = T(0.09)
    crunch = noise(0.09, 4) * np.exp(-t * 38) * (0.4 + 0.6 * (R.random(len(t)) > 0.6))
    t = T(0.5)
    slide = noise(0.5, 5) * np.sin(np.pi * t / 0.5) ** 1.3 * (0.6 + 0.4 * np.sin(pi2 * 19 * t))
    sad = np.sin(pi2 * (330 * t - 170 * t * t)) * np.exp(-t * 4) * (1 + 0.4 * np.sin(pi2 * 7 * t))
    happy = sum(np.concatenate([np.zeros(int(i * 0.07 * SR)), np.sin(pi2 * f * T(0.5 - i * 0.07)) * np.exp(-T(0.5 - i * 0.07) * 9)])[: int(0.42 * SR)] for i, f in enumerate((523, 659, 784)))
    t = T(1.1)
    engine = (np.sin(pi2 * 58 * t + 2 * np.sin(pi2 * 29 * t)) + 0.5 * np.sin(pi2 * 87 * t) + 0.25 * noise(1.1, 24)) * np.sin(np.pi * t / 1.1) ** 0.6
    t = T(0.3)
    zap = noise(0.3, 2) * np.exp(-t * 14) * (np.sin(pi2 * 60 * t) > 0)
    t = T(0.9)
    whine = np.sin(pi2 * (620 * t + 200 * np.sin(pi2 * 1.1 * t) / 6)) * np.sin(np.pi * t / 0.9) * 0.6
    lib = {"steps": many(step, 3, 0.33), "fast": many(step, 5, 0.15), "swish": air(0.34, 22, 9), "heavy": air(0.62, 90, 34), "wind": air(1.0, 60, 40), "cloth": air(0.2, 16, 12), "pop": pop, "click": np.concatenate([tick, np.zeros(1800), tick * 0.7]),
           "slap": slap, "boom": boom, "slide": slide, "bite": many(crunch, 3, 0.13), "sip": np.concatenate([sip, sip * 0.8]), "drip": drip, "tick": tick, "ticks": many(tick, 4, 0.25), "keys": many(tick * 0.8, 7, 0.09, 0.04),
           "scratch": many(air(0.12, 6, 5), 4, 0.14, 0.02), "paper": np.concatenate([air(0.18, 5, 3), air(0.14, 3, 5)]), "claps": many(slap, 5, 0.17, 0.03), "cheer": many(pop, 6, 0.08, 0.05) , "shiver": many(tick * 0.5, 9, 0.055), "dig": np.concatenate([crunch, slide[: SR // 4]]),
           "engine": engine, "metal": bell(1.5, [(412, 1, 3.6), (1093, .7, 5), (1870, .45, 7), (2960, .3, 10), (4300, .16, 15)]), "glass": bell(0.4, [(2380, 1, 15), (3710, .6, 20), (5240, .3, 28)]), "wood": bell(0.25, [(210, 1, 28), (460, .6, 36), (890, .2, 50)]), "stone": bell(0.25, [(120, 1, 26), (300, .4, 40)]) ,
           "sad": sad, "happy": happy, "zap": zap, "alarm": np.concatenate([bell(0.22, [(880, 1, 4)]), bell(0.22, [(660, 1, 4)])] * 2), "splash": noise(0.7, 6) * np.exp(-T(0.7) * 6) * np.minimum(1, T(0.7) * 40), "thunder": noise(1.6, 120) * np.exp(-T(1.6) * 2.4), "crack": many(crunch, 5, 0.05, 0.03), "whine": whine}
    t = T(0.55)
    lib["creak"] = np.sin(pi2 * (240 * t + 160 * t * t) + 3 * np.sin(pi2 * 31 * t)) * np.sin(np.pi * t / 0.55) ** 1.5
    lib["shatter"] = np.concatenate([noise(0.12, 3) * np.exp(-T(0.12) * 26), np.zeros(int(0.6 * SR))])
    for _ in range(26):                                                # many small pieces of glass land one after the other
        f, i = 2200 + 4200 * R.random(), int((0.02 + 0.45 * R.random() ** 1.6) * SR)
        y = bell(0.2, [(f, 0.5, 26), (f * 1.51, 0.25, 34)]) * (0.3 + 0.5 * R.random())
        lib["shatter"][i:i + len(y)] += y[: len(lib["shatter"]) - i]
    lib["shine"] = sum(np.concatenate([np.zeros(int(i * 0.055 * SR)), bell(0.8, [(f, 1, 6), (f * 2.01, 0.3, 9)])])[: int(0.8 * SR)] for i, f in enumerate((784, 988, 1175, 1568)))
    for k, x in lib.items():
        x = x / (np.abs(x).max() + 1e-9)
        x[-240:] *= np.linspace(1, 0, 240)
        lib[k] = x.astype("float32")
    return lib


MADE_SOUND = {"metal": "metal", "glass": "glass", "wood": "wood", "paper": "paper", "soft": "cloth", "food": "cloth", "engine": "engine", "animal": "pop", "plastic": "wood", "stone": "stone"}


def events(film: dict) -> list:
    """[(time, sound, dB)]: one sound for every action, object and effect, on the moment it happens."""
    ev, seen = [], set()
    for s in film["shots"]:
        t0, hit, first = s["a"] - s["lead"], s["a"] - s["lead"] + s["beat"], s["lead"] < 0.01
        made = lambda n: MADE_SOUND.get(film["things"].get(n, {}).get("made", ""), "wood")
        here = lambda t: s["a"] - 0.02 <= t < s["b"]
        for q in s["who"]:
            snd = ACTS[q["do"]][0]
            if not snd or (s["row"], q["id"]) in seen:
                continue
            t = t0 + 0.08 if snd in ("steps", "fast", "engine", "keys", "scratch", "bite") else hit - 0.05
            if not here(t):
                continue
            seen.add((s["row"], q["id"]))
            if snd in ("hit", "land"):
                ev += [(t, "slap", -5), (t, "boom", -7), (t + 0.01, made(q["thing"]), -9)]
            else:
                ev.append((t, snd, {"swish": -8, "boom": -3, "slap": -4, "cloth": -13, "steps": -12, "fast": -10, "cheer": -13, "keys": -14, "shiver": -17, "engine": -11}.get(snd, -11)))
                if q["do"] in ("open", "push", "pull", "give", "take", "lift") and q["thing"]:
                    ev.append((t + 0.06, made(q["thing"]), -15))
        if first and s["kind"] == "thing":
            m, n = s["move"], s["thing"]
            ev += {"fly": [(s["a"], "heavy", -6)], "drive": [(s["a"], "engine", -9)], "slide": [(s["a"], "slide", -9)], "fall": [(hit - 0.02, "boom", -4), (hit, made(n), -8)], "break": [(hit, "crack", -5), (hit, made(n), -6)], "come": [(s["a"], "heavy", -7)],
                   "shake": [(s["a"], "shiver", -12)], "spin": [(s["a"], "swish", -10)], "bounce": [(s["a"], "pop", -10)], "grow": [(s["a"] + 0.05, "pop", -8)], "rise": [(s["a"], "swish", -10), (s["a"] + 0.25, made(n), -13)]}.get(m, [(s["a"] + 0.05, made(n), -15)])
        if first and s["kind"] == "sign":
            ev += [(s["a"] + 0.06, "paper" if s["on"] in ("paper", "calendar") else "ticks" if s["on"] == "clock" else "wood" if s["on"] == "board" else "pop", -11)]
        elif first and s["tag"]:
            ev.append((s["a"] + 0.18, "pop", -12))
        if s["data"]:
            ev += [(s["a"] + t, n, g) for t, n, g in you_story_gfx.sounds(s) if s["a"] + t < s["b"]]
        if first and s["kind"] in STAGE:
            box = made(s["thing"]) if s["thing"] else "wood"
            ev += {"door": {"kick": [(hit - 0.02, "boom", -2), (hit, "crack", -5), (hit + 0.02, "wood", -5), (hit + 0.5, "heavy", -10)], "open": [(hit - 0.12, "click", -9), (hit, "creak", -11)], "close": [(hit + 0.02, "boom", -5), (hit + 0.02, "wood", -5)],
                            "knock": [(hit + 0.03 + 0.26 * i, "wood", -4) for i in range(3)]}[s["act"] or "open"], "window": [(hit - 0.1, "swish", -9), (hit + 0.2, "shatter", -3), (hit + 0.2, "boom", -7)],
                   "reveal": [(t0 + 0.06, "shiver", -14), (hit - 0.02, "pop", -5), (hit, box, -9), (hit + 0.05, "shine", -8)], "chase": [(s["a"] + 0.02, "fast", -8), (s["a"] + 0.02, "wind", -13), (s["a"] + 0.8, "fast", -9)], "ride": [(s["a"] + 0.02, "swish", -7), (s["a"] + 0.05, "wind", -13)]}[s["kind"]]
        if first and s.get("years"):
            ev.append((s["a"] + 0.2, "click", -9))
        if s["mark"]:
            ev.append((s["a"] + s["markAt"], "scratch", -8))
        if s.get("in_"):
            ev.append((s["a"] - 0.28, "scratch", -8) if s["in_"] == "scribble" else (s["a"] - (0.16 if s["in_"] == "whip" else 0.28), "swish", -6 if s["in_"] == "whip" else -8))
        if first and s["kind"] == "split":
            ev.append((s["a"], "swish", -8))
        for f in s["fx"] if first else []:
            x = {"impact": "boom", "sparks": "zap", "water": "splash", "confetti": "cheer", "money": "paper", "question": "pop", "exclaim": "pop", "alarm": "alarm", "lightning": "thunder", "stars": "shiver", "hearts": "happy", "smoke": "wind", "dust": "slide", "speed": "swish", "freeze": "click", "old": "ticks"}.get(f)
            if x:
                ev.append((hit if f in ("impact", "sparks", "lightning", "dust", "freeze") else s["a"] + 0.1, x, -9))
        if first and s["kind"] == "close" and s["who"]:
            x = {"sad": "sad", "cry": "sad", "happy": "happy", "excited": "happy", "shock": "slap"}.get(s["who"][0]["feel"])
            if x and not ACTS[s["who"][0]["do"]][0]:
                ev.append((s["a"] + 0.1, x, -13))
    out, last = [], {}
    for t, n, g in sorted(ev):                                          # the same sound again at once is a machine gun
        if t - last.get(n, -9) > 0.35:
            out.append((round(max(0, t), 3), n, g))
            last[n] = t
    return out


def _mix(P: Path, film: dict) -> Path:
    import numpy as np
    n = int(film["end"] * SR)
    voice = _pcm(Path(json.loads((P / "voice" / "sentences.json").read_text(encoding="utf-8"))["voice"]))[: int((film["end"] - 0.25) * SR)]
    voice[-2400:] *= np.linspace(1, 0, min(2400, len(voice)))[: len(voice)]
    loud = np.sqrt(np.mean(voice[np.abs(voice) > 0.02] ** 2)) if (np.abs(voice) > 0.02).any() else 0.1
    x = np.zeros(n + SR * 2, "float32")
    x[: len(voice)] += voice * (0.12 / loud)
    lib = sounds()
    for t, s, g in events(film):
        i, y = int(t * SR), lib[s] * 10 ** (g / 20) * 0.62
        if i < n:
            x[i:i + len(y)][: len(x) - i] += y[: len(x) - i]
    R = np.random.default_rng(3)
    for s in film["shots"]:                                             # the air of the place, very quiet
        a, b = int(s["a"] * SR), int(s["b"] * SR)
        pl, m = film["places"][s["place"]], b - a
        if m < 2000:
            continue
        w = np.hanning(121 if pl["sound"] in ("room", "city") else 41)
        y = np.convolve(R.normal(size=m).astype("float32"), w / w.sum(), "same")
        y *= 0.0045 / (y.std() + 1e-9)
        q = np.arange(m) / SR + s["a"]
        if pl["sound"] == "sea":
            y *= 1.6 + 1.2 * np.sin(q * 0.9)
        if pl["night"]:
            y += 0.004 * np.sin(2 * np.pi * 4300 * q) * (np.sin(2 * np.pi * 14 * q) > 0.2) * (np.sin(2 * np.pi * 0.8 * q) > 0)
        elif pl["outside"] and pl["sound"] != "sea":
            for k in range(int(m / SR / 1.6) + 1):
                j, z = int(R.random() * max(1, m - 5000)), np.arange(3400) / SR
                y[j:j + 3400] += (0.012 * np.sin(2 * np.pi * (3200 + 600 * R.random()) * z + 9 * np.sin(2 * np.pi * 24 * z)) * np.sin(np.pi * z / z[-1]) ** 2)[: max(0, m - j)]
        if "rain" in s["fx"]:
            y += 0.02 * R.normal(size=m)
        if "fire" in s["fx"]:
            y += 0.05 * R.normal(size=m) * (R.random(m) > 0.9985)
        x[a:b] += y.astype("float32")[: len(x[a:b])]
    raw, out = P / "clips" / ".mix.f32", P / "clips" / "sound.wav"
    x[:n].astype("<f4").tofile(raw)
    src = ["-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", str(raw)]
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *src, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    m_ = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    gain = -14 - float(m_[-1]) if m_ else 0
    kit._run(["ffmpeg", "-hide_banner", "-y", *src, "-af", f"volume={gain:.2f}dB,alimiter=limit=0.8:level=0:attack=3:release=70", "-ac", "2", "-c:a", "pcm_s16le", str(out)])
    raw.unlink(missing_ok=True)
    return out


# ---- the film -----------------------------------------------------------------------------------------------------
def render(project: str, max_minutes: float = 45, log=lambda m: None, cancel=lambda: False) -> str:
    """final.mp4. Finished pieces are kept, so a call that runs out of time (or was stopped) goes on where it was."""
    P = kit._project(project)
    if not (P / "film.json").exists():
        raise RuntimeError("call story_check first (it must say OK)")
    film = json.loads((P / "film.json").read_text(encoding="utf-8"))
    tall = film.get("shape") == "9:16"
    pages, t0, files, made = _pages(P, film), time.time(), [], 0
    (P / "clips").mkdir(exist_ok=True)
    for i, (f, a, frames, key) in enumerate(pages):
        out = P / "clips" / f"{key}.mp4"
        if not out.exists():
            if max_minutes and made and (time.time() - t0) > max_minutes * 60:
                return f"NOT FINISHED: {i} of {len(pages)} pieces are ready. Call story_render again; it goes on from here."
            log(f"drawing piece {i + 1} of {len(pages)} ({frames / FPS:.0f} s)")
            tmp = P / "clips" / f".{key}.mp4"
            r = _node(["--html", f, "--out", tmp, "--duration", f"{frames / FPS:.5f}", "--fps", FPS, "--w", 1080 if tall else 1920, "--h", 1920 if tall else 1080, "--workers", max(2, min(5, (os.cpu_count() or 6) // 2 - 1)), "--hq"], cancel)
            if r.get("errors"):
                raise RuntimeError(f"the page has errors: {str(r['errors'])[:300]}")
            os.replace(tmp, out)
            made += 1
        files.append(out)
    log("mixing the sound")
    wav, lst, final = _mix(P, film), P / "clips" / ".list.txt", P / "final.mp4"
    lst.write_text("".join(f"file '{f}'\n" for f in files), encoding="utf-8")
    tmp = P / "clips" / ".final.mp4"
    kit._run(["ffmpeg", "-hide_banner", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(wav), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", kit._aac(), "-b:a", "192k",
              "-t", f"{film['end']:.3f}", "-movflags", "+faststart", str(tmp)])
    os.replace(tmp, final)
    for old in (P / "clips").glob("*.mp4"):
        if old not in files:
            old.unlink()
    return f"{final}  {kit.duration(final):.2f} s, {len(film['shots'])} shots, {len(events(film))} sounds ({made} piece(s) drawn, {len(files) - made} kept)"


def finish(project: str, log=print, cancel=lambda: False) -> None:
    """What the app does after the AI has written a correct story: paint what is missing, draw, mix. No AI needed."""
    P = kit._project(project)
    said = check(project)
    if not said.startswith("OK"):
        raise RuntimeError("the AI stopped before the story was right:\n" + said[:1500])
    if _needs(P, json.loads((P / "film.json").read_text(encoding="utf-8"))):
        try:
            log(paint(project, log=log).split("\n")[0])
        except Exception as exc:  # noqa: BLE001 - a busy or signed-out Flow never stops the film: simple drawn places instead
            log(f"painting skipped: {exc}")
    log(render(project, max_minutes=0, log=log, cancel=cancel))


if __name__ == "__main__":                 # python3 -m agent_kit.you_story lines|check|paint|stills|render|finish <project>
    import sys
    fn = {"lines": lines, "check": check, "paint": lambda p: paint(p, log=print), "stills": lambda p: "\n".join(stills(p)), "render": lambda p: render(p, 0, print), "finish": finish}[sys.argv[1]]
    print(fn(sys.argv[2]) or "")
