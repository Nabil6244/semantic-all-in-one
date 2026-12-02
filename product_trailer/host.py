"""An optional on-camera host for the Review film (owner, 2026-12-03: "for the tech reviews/trailer we were lacking in host
but now we have host too").

The host engine is Hybrid's (hybrid_host.py, shared, not copied): a picture per project, Flow talking clips with Flow's own
voice for his lines, every other line in that same voice, one voiceover. This module only decides WHICH review lines he says
and puts his clips into the review's shot list:

  spoken_script(source)   the review script without its [directives] (what is read aloud; "## Chapter" headings kept as marks)
  host_lines(spoken)      his lines: the opening, the first sentence of every chapter, the closing verdict, and without
                          chapters one about every HOST_EVERY_WORDS words; never two appearances close together
  apply(spec, info, dir)  a full-screen video shot of him over each appearance; the shots and graphics under it are cut around
                          it. A chapter card that opens his appearance stays: he comes in after it, lips still on his words.

The host is only ever his own talking clips (never a still): a line Flow could not make a clip for is simply narrated."""

from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any, Dict, List, Sequence

HOST_EVERY_WORDS = 260     # no chapters: a host appearance about every 1.5-2 min of review narration
MIN_GAP_WORDS = 90         # ...and never two appearances closer than this
MIN_ON_S = 1.5             # less of him than this on screen is not worth a cut
SLIVER_S = 0.5             # a shot cut shorter than this goes; its neighbour takes the time
LAYER_MIN_S = 1.5          # a graphic left with less than this beside him is too short to read: it goes
HOST_TAG = "_host"
_DIRECTIVE = re.compile(r"^\s*\[.*\]\s*$")


def spoken_script(source: str) -> str:
    """The review script as it is read aloud: directive lines ([bars: ...]) and the "# Title" line dropped, "## Chapter" headings
    kept (hybrid_host reads them as chapter marks and never speaks them), every line cleaned the way the review planner cleans it."""
    from .review import _clean
    out: List[str] = []
    for raw in str(source or "").splitlines():
        s = raw.strip()
        if not s or _DIRECTIVE.match(s):
            continue
        if s.startswith("## "):
            out.append("## " + _clean(s[3:]))
        elif s.startswith("# "):
            continue
        else:
            c = _clean(s)
            if c:
                out.append(c)
    return "\n".join(out)


def host_lines(spoken: str):
    """The sentences the host says on camera, as hybrid_host.Said (so exactly these and nothing guessed)."""
    import hybrid_host as hh
    sents = hh._split_script(spoken, hh.Said())          # [(sentence, starts a chapter)]
    said = hh.Said()
    if not sents:
        return said
    picked: List[int] = []
    chapters = any(m for _, m in sents)
    words_at, n = [], 0
    for s, _ in sents:
        words_at.append(n)
        n += len(s.split())
    total = n

    def far_enough(i: int) -> bool:
        return not picked or words_at[i] - words_at[picked[-1]] >= MIN_GAP_WORDS

    picked.append(0)                                      # the opening (the hook)
    since = 0
    for i in range(1, len(sents)):
        since = words_at[i] - words_at[picked[-1]]
        if chapters and sents[i][1] and far_enough(i):
            picked.append(i)
        elif not chapters and since >= HOST_EVERY_WORDS and total - words_at[i] >= MIN_GAP_WORDS:
            picked.append(i)
    last = len(sents) - 1                                 # the closing verdict, said to camera
    if last > 0 and last not in picked and far_enough(last) and len(sents[last][0].split()) <= hh.HOST_MAX_WORDS:
        picked.append(last)
    for i in picked:
        said.append(sents[i][0])
        if i == 0 and len(sents) > 1 and not sents[1][1] \
                and len(sents[0][0].split()) + len(sents[1][0].split()) <= hh.HOST_MAX_WORDS and len(sents) > 3:
            said.append(sents[1][0])                      # a short hook: its second sentence is his too
    return said


# ------------------------------------------------------------------ the host in the review's shot list
def _trim_pieces(pieces: Sequence[Sequence[Any]], skip: float) -> List[List[Any]]:
    """The host's pieces [clip, from, seconds] without their first `skip` seconds (he comes in mid-line, lips still in sync)."""
    out: List[List[Any]] = []
    for clip, a, d in pieces:
        a, d = float(a), float(d)
        if skip >= d:
            skip -= d
            continue
        out.append([clip, round(a + skip, 3), round(d - skip, 3)])
        skip = 0.0
    return out


def _chapter_card_end(spec: Dict[str, Any], t0: float, t1: float) -> float:
    """The end of a chapter card that opens at t0 (the review's "CHAPTER n" plate or the infographic's big chapter type), else t0."""
    for s in spec["shots"]:
        if abs(float(s["start"]) - t0) > 0.35 or float(s["end"]) >= t1:
            continue
        a, b = float(s["start"]), float(s["end"])
        for L in spec["layers"]:
            if L.get("type") in ("tm_title", "pt_bigtype") and a - 0.01 <= float(L.get("start", -1)) <= a + 0.25 and float(L.get("end", 0)) <= b + 0.01:
                if L["type"] == "tm_title" or s.get("kind") == "black":
                    return b
    return t0


def _cut_shots(shots: List[Dict[str, Any]], t0: float, t1: float) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for s in shots:
        a, b = float(s["start"]), float(s["end"])
        if b <= t0 + 1e-3 or a >= t1 - 1e-3 or str(s.get("id", "")).endswith(HOST_TAG):
            out.append(s)
            continue
        if a < t0 and b > t1:                              # spans him: before and after
            right = copy.deepcopy(s)
            right["id"] = f"{s['id']}b"
            s["end"] = round(t0, 3)
            right["start"] = round(t1, 3)
            out += [s, right]
        elif a < t0:
            s["end"] = round(t0, 3)
            out.append(s)
        elif b > t1:
            s["start"] = round(t1, 3)
            out.append(s)
        # else: wholly under him, gone
    return out


def _cut_layers(layers: List[Dict[str, Any]], t0: float, t1: float) -> List[Dict[str, Any]]:
    """Graphics never sit on his face: one under him goes, one running into him ends where he starts, one running out of him
    starts where he ends. Captions (pt_subtitle) stay, as they do over every other shot."""
    out: List[Dict[str, Any]] = []
    for L in layers:
        if L.get("type") == "pt_subtitle" or "start" not in L or "end" not in L:
            out.append(L)
            continue
        a, b = float(L["start"]), float(L["end"])
        if b <= t0 + 1e-3 or a >= t1 - 1e-3:
            out.append(L)
        elif a < t0:
            if t0 - a >= LAYER_MIN_S:
                L["end"] = round(t0, 3)
                out.append(L)
        elif b > t1:
            if b - t1 >= LAYER_MIN_S:
                L["start"] = round(t1, 3)
                out.append(L)
    return out


def _tidy(shots: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Slivers left by the cuts go; the neighbour that is not the host takes their time. The film keeps no gaps."""
    shots = sorted(shots, key=lambda s: float(s["start"]))
    i = 0
    while i < len(shots):
        s = shots[i]
        if str(s.get("id", "")).endswith(HOST_TAG) or float(s["end"]) - float(s["start"]) >= SLIVER_S:
            i += 1
            continue
        prev = shots[i - 1] if i else None
        nxt = shots[i + 1] if i + 1 < len(shots) else None
        if prev is not None and not str(prev.get("id", "")).endswith(HOST_TAG):
            prev["end"] = s["end"]
        elif nxt is not None and not str(nxt.get("id", "")).endswith(HOST_TAG):
            nxt["start"] = s["start"]
        else:
            i += 1
            continue
        del shots[i]
    return shots


def apply(spec: Dict[str, Any], info: Dict[str, Any], media_dir, *, make_clip=None) -> List[str]:
    """Put the host's appearances (hybrid_host.make_voice info, times on the voiceover) into a review spec, in place.
    make_clip(pieces, lead, tail, out_path) joins his pieces into one silent clip (hybrid_host._host_mp4; tests pass a stub)."""
    import hybrid_host as hh
    notes: List[str] = []
    if not info or not info.get("groups"):
        return notes
    make_clip = make_clip or hh._host_mp4
    media = Path(media_dir)
    media.mkdir(parents=True, exist_ok=True)
    spec["shots"] = [s for s in spec["shots"] if not str(s.get("id", "")).endswith(HOST_TAG)]   # a second apply starts clean
    end = float(spec.get("duration") or 0.0)
    cards = [float(L["start"]) for L in spec["layers"] if L.get("type") == "pt_card" and "start" in L]
    if cards:                                             # the end card (disclaimer) after the narration is never covered
        end = min(end, min(cards) - 0.2)
    for n, g in enumerate(info["groups"], 1):
        t0 = max(0.0, float(g["t0"]))
        t1 = min(end, t0 + sum(float(p[2]) for p in g["pieces"]))
        on = _chapter_card_end(spec, t0, t1)              # a chapter card keeps its read; he cuts in after it
        if t1 - on < MIN_ON_S:
            notes.append(f"host line at {t0:.1f}s too short to show after its chapter card: narrated only")
            continue
        pieces = _trim_pieces(g["pieces"], on - t0)
        name = f"host_{info.get('key', 'x')}_{n:02d}{'_' + str(int(round((on - t0) * 1000))) if on > t0 else ''}.mp4"
        make_clip(pieces, 0.0, 0.1, media / name)
        spec["shots"] = _cut_shots(spec["shots"], on, t1)
        spec["layers"] = _cut_layers(spec["layers"], on, t1)
        spec["shots"].append({"id": f"h{n:02d}{HOST_TAG}", "start": round(on, 3), "end": round(t1, 3), "exit": "cut", "kind": "video",
                              "file": name, "loop": False, "purpose": "the host talking to camera"})
        spec["shots"] = _tidy(spec["shots"])
        notes.append(f"host on camera {on:.1f}-{t1:.1f}s: {str(g.get('text', ''))[:60]}")
    spec.setdefault("product_trailer", {})["host"] = len([s for s in spec["shots"] if str(s.get("id", "")).endswith(HOST_TAG)])
    return notes


def apply_to_file(spec_path, info: Dict[str, Any]) -> List[str]:
    """apply() on a written spec (its media folder beside it), saved back."""
    import json
    p = Path(spec_path)
    spec = json.loads(p.read_text(encoding="utf-8"))
    notes = apply(spec, info, spec.get("media_dir") or (p.parent / "media"))
    p.write_text(json.dumps(spec, indent=1), encoding="utf-8")
    return notes
