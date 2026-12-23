"""One voice per character for story scripts (the payback look): a script with speaker tags -> one voiceover + who says each word.

    @cast                                  (optional block; without it voices are given out in order)
    Narrator = andrew
    Gus = andrew
    Preston = guy, rate +4%, pitch -2Hz
    @end
    Turn it back on!                       a line without a tag = the narrator (the hero telling the story)
    Preston: I have forty guests out here!
    [DAY 1 - MONDAY]                       a stage note in square brackets: never spoken

make() writes <project>/voice.mp3, script.txt (only the spoken words), script_tagged.txt (the owner's file) and cast.json (the
spoken turns with their speaker). kit.align() then puts the speaker on every word, so mouths move for the right person."""

from __future__ import annotations

import difflib
import json
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

NARRATOR = "Narrator"
VOICES = {"andrew": "en-US-AndrewNeural", "brian": "en-US-BrianNeural", "guy": "en-US-GuyNeural", "christopher": "en-US-ChristopherNeural",
          "eric": "en-US-EricNeural", "roger": "en-US-RogerNeural", "steffan": "en-US-SteffanNeural", "ryan": "en-GB-RyanNeural",
          "william": "en-AU-WilliamNeural", "jenny": "en-US-JennyNeural", "aria": "en-US-AriaNeural", "ava": "en-US-AvaNeural",
          "emma": "en-US-EmmaNeural", "michelle": "en-US-MichelleNeural", "sonia": "en-GB-SoniaNeural", "ana": "en-US-AnaNeural"}
_MEN = ("guy", "roger", "eric", "christopher", "steffan", "brian")
_WOMEN = ("jenny", "aria", "michelle", "emma", "ava")
_TAG = re.compile(r"^\s*([A-Z][\w.'’ ]{0,28}?)\s*(?:\((man|woman)\))?\s*:\s+(\S.*)$")
_NOT_NAMES = {"note", "total", "warning", "rule", "lesson", "step", "part", "section", "chapter", "title", "remember", "ps"}


def parse(text: str) -> dict:
    """{"turns": [{"who", "text"}], "cast": {name: {"voice", "rate", "pitch"}}, "tagged": bool}."""
    cast, turns, in_cast, sex = {}, [], False, {}
    lines = text.replace("\r", "").split("\n")
    counts: dict = {}
    for ln in lines:
        m = _TAG.match(ln)
        if m:
            counts[m.group(1).strip()] = counts.get(m.group(1).strip(), 0) + 1
    declared = {ln.split("=", 1)[0].strip() for ln in lines if "=" in ln and ":" not in ln.split("=", 1)[0]}
    for ln in lines:
        s = ln.strip()
        if s.lower() == "@cast":
            in_cast = True
            continue
        if s.lower() == "@end":
            in_cast = False
            continue
        if in_cast:
            if "=" in s:
                name, spec = (x.strip() for x in s.split("=", 1))
                bits = [b.strip() for b in spec.split(",")]
                c = {"voice": VOICES.get(bits[0].lower(), bits[0]), "rate": "+0%", "pitch": "+0Hz"}
                for b in bits[1:]:
                    k, _, v = b.partition(" ")
                    if k.lower() in ("rate", "pitch") and re.fullmatch(r"[+-]\d+(%|Hz)", v.strip()):
                        c[k.lower()] = v.strip()
                cast[name] = c
            continue
        if not s or re.fullmatch(r"\[[^\]]*\]", s):
            continue
        m = _TAG.match(ln)
        who, said = NARRATOR, s
        if m and m.group(1).strip().lower() not in _NOT_NAMES and (
                m.group(1).strip() in declared or m.group(2) or counts[m.group(1).strip()] > 1 or all(w[0].isupper() for w in m.group(1).split())):   # not "One rule: ..."
            who, said = m.group(1).strip(), m.group(3).strip()
            if m.group(2):
                sex[who] = m.group(2)
        said = re.sub(r"\[[^\]]*\]", " ", said)
        said = re.sub(r"\s+", " ", said).strip()
        if not said:
            continue
        if turns and turns[-1]["who"] == who:
            turns[-1]["text"] += " " + said
        else:
            turns.append({"who": who, "text": said})
    return {"turns": turns, "cast": cast, "sex": sex, "tagged": any(t["who"] != NARRATOR for t in turns)}


def assign(parsed: dict, narrator_voice: str) -> dict:
    """Every speaker's voice. Undeclared people get the next free voice (women after "(woman)"), never the narrator's own."""
    cast = {k: dict(v) for k, v in parsed["cast"].items()}
    cast.setdefault(NARRATOR, {"voice": narrator_voice, "rate": "+0%", "pitch": "+0Hz"})
    used = {c["voice"] for c in cast.values()}
    for t in parsed["turns"]:
        if t["who"] in cast:
            continue
        pool = [VOICES[n] for n in (_WOMEN if parsed["sex"].get(t["who"]) == "woman" else _MEN)]
        v = next((x for x in pool if x not in used), pool[len(cast) % len(pool)])
        used.add(v)
        cast[t["who"]] = {"voice": v, "rate": "+4%", "pitch": "+0Hz"}
    return cast


def _say(turn: dict, c: dict, out: Path) -> Path:
    import asyncio
    import edge_tts
    last = None
    for _ in range(3):                     # the free service drops a request now and then
        try:
            asyncio.run(edge_tts.Communicate(turn["text"], c["voice"], rate=c["rate"], pitch=c["pitch"]).save(str(out)))
            if out.exists() and out.stat().st_size > 0:
                return out
        except Exception as exc:  # noqa: BLE001
            last = exc
    raise RuntimeError(f"the voice {c['voice']} failed on '{turn['text'][:60]}': {last or 'no audio'}")


def make(tagged: Path, project: Path, narrator_voice: str = VOICES["andrew"], log: Callable = print, gap: float = 0.16) -> Path:
    """The whole voiceover, one voice per speaker -> <project>/voice.mp3 (also script.txt, script_tagged.txt, cast.json)."""
    P = Path(project)
    p = split(tagged, P)
    if not p["turns"]:
        raise ValueError("the script has no spoken lines")
    cast = assign(p, narrator_voice)
    for who in dict.fromkeys(t["who"] for t in p["turns"]):
        log(f"voice for {who}: {cast[who]['voice']}")
    out = P / "voice.mp3"
    with tempfile.TemporaryDirectory() as td:
        files = [Path(td) / f"{i:04d}.mp3" for i in range(len(p["turns"]))]
        with ThreadPoolExecutor(6) as ex:
            list(ex.map(lambda a: _say(a[0], cast[a[0]["who"]], a[1]), zip(p["turns"], files)))
        # trim each take's silence, level the voices to each other, then a short breath between speakers
        args, fl = [], []
        for i, f in enumerate(files):
            args += ["-i", str(f)]
            fl.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=mono,silenceremove=start_periods=1:start_threshold=-50dB,areverse,"
                      f"silenceremove=start_periods=1:start_threshold=-50dB,areverse,loudnorm=I=-17:TP=-2:LRA=11,aresample=48000,apad=pad_dur={gap}[a{i}]")
        graph = Path(td) / "graph.txt"
        graph.write_text(";".join(fl) + ";" + "".join(f"[a{i}]" for i in range(len(files))) + f"concat=n={len(files)}:v=0:a=1[o]", encoding="utf-8")
        r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args, "-filter_complex", graph.read_text(encoding="utf-8"),
                            "-map", "[o]", "-c:a", "libmp3lame", "-b:a", "192k", str(out)], capture_output=True, text=True)
        if r.returncode or not out.exists():
            raise RuntimeError("joining the voices failed: " + r.stderr[-400:])
    return out


def split(tagged: Path, project: Path) -> dict:
    """Write script.txt (spoken words only), script_tagged.txt and cast.json from a tagged script; the owner's own voiceover
    uses only this part."""
    P = Path(project)
    text = Path(tagged).read_text(encoding="utf-8-sig")
    p = parse(text)
    (P / "script_tagged.txt").write_text(text, encoding="utf-8")
    (P / "script.txt").write_text("\n".join(t["text"] for t in p["turns"]) + "\n", encoding="utf-8")
    (P / "cast.json").write_text(json.dumps({"turns": p["turns"]}, ensure_ascii=False, indent=1), encoding="utf-8")
    return p


def tag_words(words: list, turns: list) -> list:
    """Line the heard words up with the tagged turns: every word gets "who", and where the listener misheard ("For $112" for
    "$412") the script's own words are used over the same moment. A voice that does not follow the script keeps its own words."""
    n = lambda s: re.sub(r"[^\w]", "", s.lower())  # noqa: E731
    said = [(w, t["who"]) for t in turns for w in t["text"].split() if n(w)]
    heard = [n(w["w"]) for w in words]
    ops = difflib.SequenceMatcher(None, heard, [n(w) for w, _ in said], autojunk=False).get_opcodes()
    follows = sum(i2 - i1 for op, i1, i2, _, _ in ops if op == "equal") >= 0.6 * max(1, len(said))
    out: list = []
    for op, i1, i2, j1, j2 in ops:
        if op == "insert":                                    # not heard at all: nothing to time it with
            continue
        if op == "delete" or not follows and op == "replace":
            near = said[min(j1, len(said) - 1)][1] if said else NARRATOR
            if not (follows and op == "delete" and i2 - i1 <= 2):       # a stray sound the script does not have is dropped
                out += [{**w, "who": near} for w in words[i1:i2]]
            continue
        if op == "equal":
            out += [{**words[i], "w": said[j1 + i - i1][0], "who": said[j1 + i - i1][1]} for i in range(i1, i2)]
            continue
        a, b, text = words[i1]["s"], words[i2 - 1]["e"], said[j1:j2]    # share the moment by word length
        size = [len(w) + 1 for w, _ in text]
        for (w, who), k in zip(text, range(len(text))):
            s0, s1 = a + (b - a) * sum(size[:k]) / sum(size), a + (b - a) * sum(size[:k + 1]) / sum(size)
            out.append({"w": w, "s": round(s0, 3), "e": round(s1, 3), "who": who})
    return out
