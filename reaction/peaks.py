"""The strongest 8-25 s of a clip: the stretch with the money number, the shock, the first-person stakes.

Works on Whisper words [[word, start, end], ...]. Splits into sentences, scores each one, then grows the best
sentences into windows of whole sentences between MIN_S and MAX_S. Returns up to 3 windows that don't overlap.
"""
from __future__ import annotations

import re
from typing import Dict, List, Sequence

MIN_S, MAX_S = 8.0, 25.0

_MONEY = re.compile(r"(\$\s?\d[\d,.]*\s?(k|thousand|million|grand)?|\d[\d,.]*\s?(dollars|bucks|grand|k)\b"
                    r"|\b\d+\s?(percent|%)|\bper hour\b|an hour\b)", re.I)
_NUM = re.compile(r"\b\d[\d,.]*\b")
_SHOCK = ["can't afford", "cannot afford", "evicted", "laid off", "fired", "terminated", "homeless", "lost my",
          "lost everything", "nothing left", "broke", "crying", "scared", "panic", "no money", "doubled",
          "tripled", "out of nowhere", "no warning", "this is insane", "crazy", "ridiculous", "how is that",
          "can't do both", "nothing saved", "gone", "sold", "kicked out", "denied", "rejected", "repossessed",
          "no severance", "behind on", "overdraft", "zero", "every single", "they took"]
_STAKES = ["my kids", "my children", "my family", "my mom", "my rent", "my house", "my job", "my check",
           "my savings", "my car", "my retirement", "i have to", "i had to", "i can't", "i don't know what"]
_FILLER = {"um", "uh", "like", "you", "know", "so", "okay", "yeah", "y'all"}


def sentences(words: Sequence[Sequence]) -> List[Dict]:
    out, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        txt = str(w[0]).strip()
        gap = (words[i + 1][1] - w[2]) if i + 1 < len(words) else 0
        if txt.endswith((".", "?", "!")) or gap > 0.9 or len(cur) >= 45:
            out.append({"start": float(cur[0][1]), "end": float(cur[-1][2]),
                        "text": " ".join(str(x[0]).strip() for x in cur)})
            cur = []
    if cur:
        out.append({"start": float(cur[0][1]), "end": float(cur[-1][2]),
                    "text": " ".join(str(x[0]).strip() for x in cur)})
    return out


def sentence_score(text: str) -> float:
    t = text.lower()
    toks = re.findall(r"[a-z']+", t)
    s = 3.0 * len(_MONEY.findall(text)) + 1.0 * min(len(_NUM.findall(text)), 3)
    s += 2.0 * sum(1 for p in _SHOCK if p in t)
    s += 1.0 * sum(1 for p in _STAKES if p in t)
    s += 0.8 * text.count("?") + 0.6 * text.count("!")
    if toks:
        s -= 2.0 * (sum(1 for x in toks if x in _FILLER) / len(toks))   # rambling costs
        uniq = len(set(toks)) / len(toks)
        if len(toks) >= 8 and uniq < 0.55:                                # a chant / song hook / repeated line
            s -= 6.0 * (0.55 - uniq) / 0.55 * 3
    return s


def best_windows(words: Sequence[Sequence], n: int = 3) -> List[Dict]:
    """[{start, end, score, text}] best first. A clip shorter than MAX_S gives one window: the whole talk."""
    sents = sentences(words)
    if not sents:
        return []
    for s in sents:
        s["score"] = sentence_score(s["text"])
    total = sents[-1]["end"] - sents[0]["start"]
    if total <= MAX_S:
        return [{"start": sents[0]["start"], "end": sents[-1]["end"],
                 "score": round(sum(s["score"] for s in sents), 2), "text": " ".join(s["text"] for s in sents)}]
    cands = []
    for i in range(len(sents)):
        sc, j = 0.0, i
        while j < len(sents):
            sc += sents[j]["score"]
            dur = sents[j]["end"] - sents[i]["start"]
            if dur > MAX_S:
                break
            if dur >= MIN_S:
                # density, with a small bonus for length so a 20 s story beats a lone 8 s line of equal density
                cands.append((sc / dur * (1 + dur / 60), i, j, sc))
            j += 1
        if not any(c[1] == i for c in cands) and sents[i]["end"] - sents[i]["start"] > MAX_S:
            cands.append((sents[i]["score"] / MAX_S, i, i, sents[i]["score"]))   # one very long sentence
    cands.sort(reverse=True)
    picked: List[Dict] = []
    for dens, i, j, sc in cands:
        a, b = sents[i]["start"], min(sents[j]["end"], sents[i]["start"] + MAX_S)
        if any(not (b <= p["start"] or a >= p["end"]) for p in picked):
            continue
        picked.append({"start": round(max(0.0, a - 0.15), 2), "end": round(b + 0.25, 2), "score": round(sc, 2),
                       "text": " ".join(s["text"] for s in sents[i:j + 1])})
        if len(picked) >= n:
            break
    return picked
