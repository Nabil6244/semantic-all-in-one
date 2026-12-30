"""The case file (case.json): reading it, and the checks that must pass before a render.

{ "title", "sources": {"iv": {"file", "transcript", "label", "audio_only", "who", "date", "speakers": [[0, "Investigator"], [12.4, "Officer"]]}},
  "origin": {"kind": "agency|request|public_domain|licensed", "proof": "request no., email or licence"},
  "outcome": [{"text", "source"}], "records": ["..."], "private": ["names, plates, addresses to keep out"],
  "segments": [
    {"kind": "tape", "src", "in", "out", "cold": true, "zoom": [cx, cy, scale], "notes": [{"at", "for", "text", "type": "fact|clash"}],
     "picture": {"src", "at", "zoom"} (only on an audio_only source: another tape's silent picture under this sound, both named on screen),
     "clock": {"zero": 12.0, "label"}, "hide": [[x, y, w, h, from, to]], "mute": [[from, to]], "cuts": [[from, to]]},
    {"kind": "say", "text", "over": {"src", "at"}, "chapter": {"n", "name"}, "card": {...}} ] }
All times are seconds in the source file. x/y/w/h/cx/cy are 0-1 of the picture."""
from __future__ import annotations

import json
import re
from pathlib import Path

ORIGINS = {"agency", "request", "public_domain", "licensed", "demo"}
GUILT = re.compile(r"\b(evil|corrupt|crooked|disgusting|liar|scumbag|predator|psycho|monster|guilty)\b", re.I)
JOB = re.compile(r"\b(listen|watch|count|remember|notice|keep|look|ask yourself|decide)\b", re.I)
QUOTE = re.compile(r"[\"“]([^\"”]{3,})[\"”]")


def load(path) -> dict:
    p = Path(path)
    c = json.loads(p.read_text())
    c["_dir"] = p.parent
    for s in c["sources"].values():
        s["file"] = str((p.parent / s["file"]).resolve())
        t = p.parent / s.get("transcript", "")
        s["words"] = json.loads(t.read_text())["words"] if s.get("transcript") and t.exists() else []
        s["speakers"] = sorted(s.get("speakers") or [[0, ""]])
    return c


def norm(s: str) -> list:
    return re.findall(r"[a-z0-9]+", s.lower().replace("’", "'").replace("'", ""))


def said(words: list, quote: str) -> bool:
    """Every part of the quote ("..." splits it) is in the tape, word for word, in order."""
    hay = [t for w in words for t in norm(w["w"])]
    at = 0
    for part in re.split(r"\.\.\.|…", quote):
        q = norm(part)
        if not q:
            continue
        at = next((i + len(q) for i in range(at, len(hay) - len(q) + 1) if hay[i:i + len(q)] == q), -1)
        if at < 0:
            return False
    return True


def words_in(src: dict, a: float, b: float) -> list:
    return [w for w in src["words"] if a <= (w["s"] + w["e"]) / 2 < b]


def speaker(src: dict, t: float) -> str:
    who = src["speakers"][0][1]
    for at, name in src["speakers"]:
        if at <= t + 0.4:
            who = name
    return who


def spans(seg: dict) -> list:
    """The kept pieces of a tape segment after its trims."""
    out, a = [], float(seg["in"])
    for x, y in sorted(seg.get("cuts") or []):
        if x > a:
            out.append((a, float(x)))
        a = max(a, float(y))
    if seg["out"] > a:
        out.append((a, float(seg["out"])))
    return out


def screen_texts(c: dict):
    """(where, text, quote only?) for everything written on screen; a versus card's `said` side is always a quote."""
    for i, s in enumerate(c["segments"]):
        for n in s.get("notes") or []:
            yield i, n["text"], False
        k = s.get("card")
        if k:
            for key in ("title", "record", "text", "between"):
                if k.get(key):
                    yield i, k[key], False
            if k["type"] == "versus":
                yield i, k["said"], True
            for it in k.get("items", []):
                yield i, it["text"], False
            for ln in k.get("lines", []):
                yield i, ln, False
        if s.get("text"):
            yield i, s["text"], False


def check(c: dict, durations: dict | None = None) -> tuple:
    """(errors, warnings). An error stops the render."""
    E, W = [], []
    segs = c["segments"]
    if (c.get("origin") or {}).get("kind") not in ORIGINS or not (c.get("origin") or {}).get("proof"):
        E.append("origin: say how the tape was obtained (agency, request, public_domain, licensed) and the proof. Another channel's upload is not an origin.")
    if not c.get("outcome"):
        E.append("outcome: the ruling is missing. No case goes out without a known outcome.")
    for o in c.get("outcome", []):
        if not o.get("source"):
            E.append(f"outcome has no source: {o.get('text', '')[:70]}")
    if not c.get("records"):
        E.append("records: list the case number, agency and documents used.")
    allw = [w for s in c["sources"].values() for w in s["words"]]
    for i, s in enumerate(segs):
        at = f"segment {i + 1}"
        if s["kind"] == "tape":
            src = c["sources"].get(s["src"])
            if not src:
                E.append(f"{at}: unknown source {s['src']}")
                continue
            if not Path(src["file"]).exists():
                E.append(f"{at}: the tape file is missing: {src['file']}")
            if s["out"] <= s["in"]:
                E.append(f"{at}: ends before it starts")
            d = (durations or {}).get(s["src"])
            if d and s["out"] > d + 0.05:
                E.append(f"{at}: ends at {s['out']} but the tape is {d:.1f} s long")
            pic = s.get("picture")
            if pic:
                pd = (durations or {}).get(pic["src"])
                if pic["src"] not in c["sources"] or c["sources"][pic["src"]].get("audio_only"):
                    E.append(f"{at}: the picture must be a video source")
                elif pd and pic["at"] + sum(b - a for a, b in spans(s)) > pd:
                    E.append(f"{at}: the picture runs out before the sound does")
            if not src["words"]:
                E.append(f"{at}: source {s['src']} has no transcript, so there would be no captions")
            for a, b in spans(s):
                for w in words_in(src, a, b):
                    if any(set(norm(w["w"])) & set(norm(p)) for p in c.get("private", [])) and not any(x <= w["s"] and w["e"] <= y for x, y in s.get("mute", [])):
                        E.append(f"{at}: private word at {w['s']:.1f} s is not muted")
            still = sum(b - a for a, b in spans(s))
            marks = sorted([0.0] + [n["at"] - s["in"] for n in s.get("notes") or []] + [s["out"] - s["in"]])
            gap = max(b - a for a, b in zip(marks, marks[1:]))
            if still > 150 and gap > 150:
                W.append(f"{at}: {gap:.0f} s of tape with no note or narration; add one about every 2 minutes")
        elif s["kind"] == "say":
            n = len(s["text"].split())
            if n > 75 and not s.get("last"):
                W.append(f"{at}: {n} narrated words; keep a break under 60 (the ending may be longer: \"last\": true)")
            if GUILT.search(s["text"]):
                E.append(f"{at}: the narrator judges ({GUILT.search(s['text']).group(0)!r}); say what the record shows instead")
            if s.get("chapter") and not s.get("last") and not JOB.search(s["text"]):
                W.append(f"{at}: this chapter opening gives the viewer nothing to listen for")
        else:
            E.append(f"{at}: unknown kind {s['kind']}")
    for i, text, whole in screen_texts(c):
        for q in ([text] if whole else QUOTE.findall(text)):
            if not said(allw, q):
                E.append(f"segment {i + 1}: not on the tape word for word: \"{q[:80]}\"")
        for p in c.get("private", []):
            if " ".join(norm(p)) in " ".join(norm(text)):
                E.append(f"segment {i + 1}: private detail in the text: {p}")
    th = c.get("thumbnail") or {}
    if th.get("quote") and not said(allw, th["quote"]):
        E.append(f"thumbnail quote is not on the tape: {th['quote']}")
    from .thumb import advice
    W.extend(advice(c))
    first = next((i for i, s in enumerate(segs) if s["kind"] == "say"), None)
    if first is None:
        E.append("there is no narration: this would be a plain re-upload")
    else:
        cold = sum(b - a for s in segs[:first] for a, b in spans(s))
        if first == 0:
            W.append("open on the tape, not on the narrator")
        elif cold > 25:
            W.append(f"the narrator first speaks after {cold:.0f} s; aim for 10-20 s")
    if not any((s.get("card") or {}).get("type") == "ruling" for s in segs):
        W.append("no ruling card at the end")
    ours = sum(len(s["text"].split()) / 2.8 for s in segs if s["kind"] == "say") + sum(n.get("for", 4) for s in segs for n in s.get("notes") or [])
    tape = sum(b - a for s in segs if s["kind"] == "tape" for a, b in spans(s))
    if tape and ours / (ours + tape) < 0.12:
        W.append(f"our own work covers {ours / (ours + tape):.0%} of the film; aim for 12% or more (YouTube's reused-content rule)")
    return E, W
