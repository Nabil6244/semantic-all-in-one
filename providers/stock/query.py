"""Turn a raw stock keyword string into one or more search queries: the cleaned
original first, then progressively broader fallbacks, so a zero-result search
doesn't just give up on the scene.

A long descriptive request (more than SHARP_FROM content words, the way Hybrid Map beats ask for footage: "rusted
abandoned workshops at a slate quarry in North Wales") is searched as short sharp queries instead (owner, 2026-12-02):
2 to 5 words naming the subject, its setting and its place ("abandoned workshops slate quarry Wales"), then a few
variations. Stock sites match a few strong words far better than a sentence, the place is never the first word
dropped, and a request is never broadened to a single word ("rusted"). Short requests are searched exactly as before."""

from __future__ import annotations

import re
from typing import List

_STOPWORDS = {"a", "an", "the", "of", "in", "on", "at", "with", "and", "or"}

SHARP_FROM = 2   # more content words than this = a description: sharp queries
MAX_WORDS = 5
# words that split a description into its parts (subject | setting | place)
_SPLIT = {"in", "on", "at", "of", "near", "by", "from", "over", "under", "above", "below", "inside", "across", "along",
          "through", "beside", "behind", "around", "into", "onto", "with", "during", "against", "between", "beneath"}
# words that say how it is filmed or are filler, not what is in the picture
_FILLER = {"a", "an", "the", "and", "or", "footage", "video", "videos", "clip", "clips", "shot", "shots", "scene", "scenes",
           "stock", "b-roll", "broll", "cinematic", "cinematically", "slow", "motion", "slowmotion", "4k", "hd", "uhd",
           "beautiful", "stunning", "view", "views", "showing", "shows", "seen", "looking", "featuring", "depicting",
           "of", "that", "which", "is", "are", "very", "some", "its", "their", "his", "her", "this", "these", "those",
           "foot", "edge", "side", "middle", "centre", "center", "top", "bottom", "front", "back", "part", "close-up", "closeup",
           "wide", "establishing", "each", "other", "another", "up", "down"}
# how it is filmed: kept, but never taken for the subject ("drone shot of waves" -> waves, drone)
_FRAMING = {"drone", "aerial", "timelapse", "time-lapse", "macro", "overhead", "underwater", "night", "handheld", "pov"}
_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9'\-]*")


def clean_query(raw: str) -> str:
    return re.sub(r"\s+", " ", (raw or "").strip())


def _parts(text: str):
    """[[words of a part]...]: the description cut at its prepositions, filler left out."""
    parts, cur = [], []
    for w in _WORD.findall(text):
        lw = w.lower()
        if lw in _SPLIT:
            if cur:
                parts.append(cur)
            cur = []
            continue
        if lw in _FILLER:
            continue
        cur.append(w)
    if cur:
        parts.append(cur)
    return parts


def _is_place(words) -> bool:
    return bool(words) and all(w[:1].isupper() or w[:1].isdigit() for w in words)


def sharp_queries(raw: str) -> List[str]:
    """Short queries for a long description, sharpest first. Empty when the request is short (build_queries' own way)."""
    base = clean_query(raw)
    content = [w for w in _WORD.findall(base) if w.lower() not in _FILLER and w.lower() not in _SPLIT]
    if len(content) <= SHARP_FROM:
        return []
    parts = _parts(base)
    if not parts:
        return []
    # the place: proper names, wherever they are (the last capitalised part, else capitalised words inside the subject)
    place: List[str] = []
    for p in reversed(parts):
        if _is_place(p):
            place = p[-2:]
            break
    caps_in_subject = [w for w in parts[0][:-1] if w[:1].isupper()] if not place else []
    if caps_in_subject:
        place = caps_in_subject[-2:]
    framing = []
    while parts and all(w.lower() in _FRAMING for w in parts[0]) and len(parts) > 1:
        framing += parts.pop(0)
    framing += [w for w in parts[0] if w.lower() in _FRAMING]
    subject = [w for w in parts[0] if w not in place and w.lower() not in _FRAMING] or parts[0]
    # an action ends the thing itself: "two heavy lorries passing" -> lorries (+ passing), "waves crashing" -> waves
    action: List[str] = []
    for i, w in enumerate(subject):
        if i and w.lower().endswith("ing") and len(w) > 4:
            action, subject = [w], subject[:i]
            break
    head = subject[-1:]                       # the thing itself ("workshops" in "rusted abandoned workshops")
    mods = subject[:-1][-1:]                  # its nearest describing word ("abandoned")
    settings = [p for p in parts[1:] if not _is_place(p)]
    setting = settings[0][-2:] if settings else []   # "slate quarry"
    # place words beyond the most specific one ("North Wales" -> "Wales" when the query is long)
    place_short = place[-1:]

    out: List[str] = []

    def add(words) -> None:
        words = [w for i, w in enumerate(words) if w and w.lower() not in (x.lower() for x in words[:i])]
        if len(words) < 2:
            return                                # never one word
        q = " ".join(words[:MAX_WORDS])
        if q.lower() not in (o.lower() for o in out):
            out.append(q)

    add(mods + head + action + setting + place_short)   # abandoned workshops slate quarry Wales / lorries passing rock tunnel
    add(head + setting + place)                   # workshops slate quarry North Wales
    add(framing + head + action + place_short)    # drone waves crashing Karachi
    add(mods + head + setting)                    # abandoned workshops slate quarry
    add(mods + head + place)                      # abandoned workshops North Wales
    add(setting + place)                          # slate quarry North Wales
    add(head + setting)                           # workshops slate quarry
    return out


def build_queries(raw: str) -> List[str]:
    base = clean_query(raw)
    if not base:
        return []
    sharp = sharp_queries(base)
    if sharp:
        # the sharpest short query first, the full description once (some sites do match it), then the variations
        return sharp[:1] + [base] + sharp[1:]
    queries = [base]
    words = base.split()

    stripped = [w for w in words if w.lower() not in _STOPWORDS]
    if stripped and stripped != words:
        candidate = " ".join(stripped)
        if candidate.lower() != base.lower():
            queries.append(candidate)

    if len(words) > 1:
        candidate = " ".join(words[:-1])
        if candidate.lower() not in (q.lower() for q in queries):
            queries.append(candidate)

    if len(words) > 2 and words[0].lower() not in (q.lower() for q in queries):
        queries.append(words[0])

    return queries
