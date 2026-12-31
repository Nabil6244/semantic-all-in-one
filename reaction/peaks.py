"""The strongest 8-25 s of a clip: the stretch with the money number, the shock, the first-person stakes.

Works on Whisper words [[word, start, end], ...]. Splits into sentences, scores each one, then grows the best
sentences into windows of whole sentences between MIN_S and MAX_S. Returns up to 3 windows that don't overlap.
"""
from __future__ import annotations

import re
from typing import Dict, List, Sequence

MIN_S, MAX_S = 8.0, 25.0
STORY_MIN, STORY_MAX = 20.0, 60.0          # a whole story: what a compilation plays uncut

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


def best_windows(words: Sequence[Sequence], n: int = 3, min_s: float = MIN_S, max_s: float = MAX_S) -> List[Dict]:
    """[{start, end, score, text}] best first. A clip shorter than max_s gives one window: the whole talk."""
    sents = sentences(words)
    if not sents:
        return []
    for s in sents:
        s["score"] = sentence_score(s["text"])
    total = sents[-1]["end"] - sents[0]["start"]
    if total <= max_s:
        return [{"start": sents[0]["start"], "end": sents[-1]["end"],
                 "score": round(sum(s["score"] for s in sents), 2), "text": " ".join(s["text"] for s in sents)}]
    cands = []
    for i in range(len(sents)):
        sc, j = 0.0, i
        while j < len(sents):
            sc += sents[j]["score"]
            dur = sents[j]["end"] - sents[i]["start"]
            if dur > max_s:
                break
            if dur >= min_s:
                # density, with a small bonus for length so a 20 s story beats a lone 8 s line of equal density
                cands.append((sc / dur * (1 + dur / 60), i, j, sc))
            j += 1
        if not any(c[1] == i for c in cands) and sents[i]["end"] - sents[i]["start"] > max_s:
            cands.append((sents[i]["score"] / max_s, i, i, sents[i]["score"]))   # one very long sentence
    cands.sort(reverse=True)
    picked: List[Dict] = []
    for dens, i, j, sc in cands:
        a, b = sents[i]["start"], min(sents[j]["end"], sents[i]["start"] + max_s)
        if any(not (b <= p["start"] or a >= p["end"]) for p in picked):
            continue
        picked.append({"start": round(max(0.0, a - 0.15), 2), "end": round(b + 0.25, 2), "score": round(sc, 2),
                       "text": " ".join(s["text"] for s in sents[i:j + 1])})
        if len(picked) >= n:
            break
    return picked


_PROMO = re.compile(r"(if you're new (here|to me)|welcome back|follow (me|for)|subscribe|link in (my )?bio|"
                    r"part \d|comment below|let me know in the comments|hey (guys|y'all|everyone))", re.I)


def story_window(words: Sequence[Sequence], min_s: float = STORY_MIN, max_s: float = STORY_MAX) -> Dict:
    """The clip's story, whole: from the first real sentence (greetings / promo skipped) to a sentence end.
    A talk that fits in max_s is played whole; a longer one gives its strongest run of whole sentences."""
    sents = [x for x in sentences(words) if not (_PROMO.search(x["text"]) and len(x["text"].split()) < 25)]
    if not sents:
        return {}
    if sents[-1]["end"] - sents[0]["start"] <= max_s:
        return {"start": round(max(0.0, sents[0]["start"] - 0.15), 2), "end": round(sents[-1]["end"] + 0.3, 2),
                "text": " ".join(x["text"] for x in sents)}
    # a story is told from its start: keep whole sentences from the first one until max_s
    t0, keep = sents[0]["start"], []
    for x in sents:
        if x["end"] - t0 > max_s and keep and keep[-1]["end"] - t0 >= min_s:
            break
        keep.append(x)
    while len(keep) > 1 and not keep[-1]["text"].rstrip("\"' ").endswith((".", "?", "!")) and keep[-2]["end"] - t0 >= min_s:
        keep.pop()                      # never stop in the middle of a sentence
    return {"start": round(max(0.0, t0 - 0.15), 2), "end": round(min(keep[-1]["end"], t0 + max_s + 8) + 0.3, 2),
            "text": " ".join(x["text"] for x in keep)}
