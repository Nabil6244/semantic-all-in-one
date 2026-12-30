"""War Documentary direction pass: after the planner has chosen its cards, this adds the art direction on top, with restraint.

It runs once at the end of planner.plan() (config key "direction", default True; False reproduces the old plans exactly) and only ever
ADDS layers and shot treatments or swaps a plain number card for the big-number card. It never removes a card, never touches portraits,
equipment or credits, and every decision is logged in the scene's Decision (flags "dir:<rule>") and in plan.stats["direction"].

Rules (each fires only when the narration gives a reason; nothing decorates every sentence):
 1 footage treatment  slow push/pan varied shot to shot, cold grade for generic/illustrative footage, light vignette+grain, 0.4 s dissolve
                      between different adjacent clips (hard cut across a topic change, a map or a card boundary)
 2 tactical map       >=2 named places, or a place with strike/advance language -> tac_map (tactical); country-to-country context -> political
 3 claim stamp        'claimed', 'reportedly', 'unverified', 'denied' ... -> kit_stamp with the matching status
 4 emphasis tag       the point of a section (topic change, 'the key', 'the problem') -> kit_tag, at most one per 25 s
 5 big number         a headline figure (>=1000 or a percent) without a named claimant -> kit_bignum instead of stat_number, at most one per 40 s
 6 enumeration        3-5 short items -> kit_recap; ordinal items ('first ... second ...') -> kit_chips
 7 sticker / scale    a generic object named in the narration over missing or generic footage -> kit_sticker; 'N soldiers in single file' -> kit_scale
 8 section ribbon    'Now', 'Meanwhile', 'Later' ... at a topic change -> kit_ribbon, at most one per 60 s
 9 provenance badge   generic / illustrative / AI / archive / user footage -> kit_badge (replaces the equivalent old illustrative chip)
10 variety            the same decoration kind never appears in consecutive scenes; nothing is added over an existing card
11 no empty stretch   a scene without footage gets a truthful element at least every ~6 s, or the gap is logged
12 map build          a stretch of scenes without footage gets one political map that builds with the narration (map_build.py; config "map_build")
13 speaker / chapter  a named person with a role -> kit_speaker over footage (a white card on a map); 'Chapter 1, ...' -> kit_chapter
14 ratio / versus     'eight in ten X' -> kit_bignum '8 in 10'; '18 compared with 6', '106 for and 18 against' -> kit_versus
16 icons / flag      two to four things named over missing footage, no place -> kit_icons; a chapter opener -> a waving stripe flag before it
15 cuts and grade     a footage shot over 7 s is cut into 3-6 s shots; every clip but the user's own gets one film grade (config "split_shots",
                      "film_grade")
"""

from __future__ import annotations

import dataclasses
import re
import types
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..render import Layer, Shot
from . import semantics as S

FPS = 25
SOFT = {"kicker", "status_chip", "kit_badge", "kit_grain", "bc_source", "bc_credit"}          # never block a decoration
DIM = {"kit_scale", "kit_recap", "kit_bignum"}     # kit_sticker left out 2026-11-30: the owner rejected the blurred clip under a sticker
MOTIONS = ["push_in", "pan_right", "push_out", "pan_left"]

_CLAIM = re.compile(r"\b(claimed|claims|(?:its|their|his|her|own) claim|reportedly|allegedly|according to|unverified|cannot be verified|can't be verified|could not be verified|"
                    r"denied|denies|disputed|unconfirmed)\b", re.IGNORECASE)
_UNVERIFIED = re.compile(r"unverified|cannot be verified|can't be verified|could not be verified|reportedly|allegedly|unconfirmed", re.IGNORECASE)
_DISPUTED = re.compile(r"denied|denies|disputed", re.IGNORECASE)
_STRIKE = re.compile(r"\b(strike|strikes|struck|hit|hits|attack|attacked|attacks|advance|advanced|advancing|offensive|shelled|bombed|targeted|"
                     r"launched|drone|drones)\b", re.IGNORECASE)
_POINT = re.compile(r"\b(the key|the problem|what matters|the challenge|the question|the answer|the reason|the difference)\b", re.IGNORECASE)
_TOPIC = re.compile(r"^\W*(now|meanwhile|later|next|then|part\b|chapter\b|a year later|months later|weeks later|that changed|but then)\b", re.IGNORECASE)
_RIBBON_TEXT = {"now": "NOW", "meanwhile": "MEANWHILE", "later": "LATER", "next": "NEXT", "then": "THEN", "part": "NEXT", "chapter": "NEXT",
                "a year later": "A YEAR LATER", "months later": "MONTHS LATER", "weeks later": "WEEKS LATER"}
_STICKERS = [(r"\bdrones?\b", "drone", "DRONES"), (r"\b(tanks?|armou?r(?:ed)?)\b", "tank", "ARMOUR"), (r"\btrucks?\b", "truck", "TRUCKS"),
             (r"\b(missiles?|rockets?)\b", "missile", "MISSILES"), (r"\b(winter|snow|freezing|frozen|cold)\b", "snowflake", "WINTER"),
             (r"\b(pipes?|pipelines?|tunnels?)\b", "pipe", "PIPES"), (r"\b(fires?|burning|blaze)\b", "flame", "FIRE"),
             (r"\b(howitzers?|artillery|self-propelled)\b", "howitzer", "ARTILLERY"), (r"\b(himars|mlrs|rocket launchers?|grad|multiple launch)\b", "mlrs", "ROCKET LAUNCHERS"),
             (r"\b(armou?red personnel carriers?|apcs?|ifvs?|infantry fighting vehicles?|bradley|bmp)\b", "apc", "ARMOURED VEHICLES"),
             (r"\b(helicopters?|choppers?)\b", "helicopter", "HELICOPTERS"), (r"\b(jets?|fighters?|aircraft|warplanes?|bombers?|f-16s?)\b", "jet", "AIRCRAFT"),
             (r"\b(warships?|navy|fleet|frigates?|cruisers?|ships?)\b", "ship", "NAVAL"), (r"\b(radars?)\b", "radar", "RADAR"),
             (r"\b(patriot|pantsir|s-300|s-400|air defen[cs]e)\b", "aa_launcher", "AIR DEFENCE"), (r"\b(ammunition|ammo|munitions?)\b", "crate", "AMMUNITION"),
             (r"\b(shells?|shelling|shelled)\b", "shell", "SHELLS"), (r"\b(bombs?|bombing|bombed|glide bombs?)\b", "bomb", "BOMBS"),
             (r"\b(fuel|diesel|petrol|oil)\b", "barrel", "FUEL"), (r"\b(trains?|railways?|rail)\b", "train", "RAIL"),
             (r"\b(convoys?|columns?)\b", "convoy", "CONVOYS"), (r"\b(mortars?)\b", "mortar", "MORTARS"),
             (r"\b(rifles?|small arms|machine guns?)\b", "rifle", "SMALL ARMS"), (r"\b(medics?|wounded|field hospitals?)\b", "medic", "MEDICAL"),
             (r"\b(fpv|kamikaze drones?|loitering munitions?)\b", "fpv", "FPV DRONES"), (r"\b(soldiers?|troops?|infantry|men)\b", "soldier", "TROOPS"),
             (r"\b(binoculars?|reconnaissance|scouts?|observers?)\b", "binoculars", "RECON")]
_STICKERS.sort(key=lambda t: 0 if t[1] in ("fpv", "mlrs", "howitzer", "apc", "aa_launcher") else 1)   # specific systems before generic words
_NUMWORD = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12, "fifteen": 15, "twenty": 20}
_SCALE = re.compile(r"\b(\d{1,2}|" + "|".join(_NUMWORD) + r")\s+(soldiers|men)\b[^.]{0,60}\b(single file|in a row|in a line|one after another)", re.IGNORECASE)
_ORDINAL = re.compile(r"\b(first|second|third|fourth)\b", re.IGNORECASE)


def _phrase(sentence: str) -> str:
    """3-6 words that end on a natural boundary (comma, 'and', 'because' ...), taken verbatim from the sentence; '' when there is none."""
    for piece in re.split(r"(?<!\d),|,(?!\d{3}\b)|;|:| because | while | and | but | which | that | so ", sentence.strip()):   # '2,000' is one word
        w = piece.strip(" .\"'").split()
        if 3 <= len(w) <= 6 and w[-1].lower() not in _STOP_END and not _weak_piece(w) and w[0].lower() not in _PIECE_BAD_OPEN:
            return " ".join(w)
    return ""


_PIECE_BAD_OPEN = {"into", "onto", "beyond", "than", "of", "to", "that", "which", "this", "it", "its", "whose", "where", "what"}   # 'into the defence sector'
_WEAK_OPEN = re.compile(r"^(these|those|this|that|it|they|there|he|she|we)\s+(are|is|was|were|'s|’s)$", re.IGNORECASE)
_DANGLING_VERB = {"showed", "shows", "show", "said", "says", "claimed", "claims", "meant", "means", "found", "finds", "suggests", "suggested",
                  "proved", "proves", "warned", "believed", "thought", "knew", "argued", "added", "noted", "reported", "explained"}


def _weak_piece(w: Sequence[str]) -> bool:
    """A fragment that says nothing on screen (Black Sea film, 2026-11-09): 'These are small' (pronoun + to be + one word), or a clause that
    stops on its reporting verb ('the war at sea showed'). Novorossiysk render (2026-11-10): 'This is what', 'And its access', 'But one',
    'It is not simply trying', 'The supposed safe haven has become', 'The importance of NLMK extends beyond' filled whole screens: a piece
    needs two content words and must not stop on a word that leaves the thought open."""
    if not w:
        return True
    if bool(_WEAK_OPEN.match(" ".join(w[:2]))) and len(w) <= 4 or w[-1].strip(",;:").lower() in _DANGLING_VERB:
        return True
    if w[-1].strip(",;:.!?\"'").lower() in _OPEN_END:
        return True
    return _content_count(w) < 2


_FUNCTION_WORDS = {"it", "they", "he", "she", "we", "you", "i", "there", "here", "what", "where", "why", "how", "who", "when", "one", "just",
                   "simply", "not", "no", "also", "even", "still", "now", "then", "so", "has", "have", "had", "be", "been", "being", "can",
                   "could", "will", "would", "may", "might", "must", "should", "do", "does", "did", "us", "our", "your", "my", "me", "them",
                   "brings", "bring", "make", "makes", "get", "gets", "only", "all", "some", "any", "every", "each", "if", "whether", "yet",
                   "become", "becomes", "became", "today", "s", "is", "are", "was", "were", "it's", "that's", "here's", "there's"}
_OPEN_END = {"become", "becomes", "became", "beyond", "where", "what", "why", "how", "who", "when", "whom", "whose", "trying", "simply", "one",
             "if", "whether", "like", "about", "just", "also", "even", "still", "not", "can", "could", "will", "would", "must", "should", "has",
             "have", "had", "been", "being", "be", "do", "does", "did", "every", "each", "another", "such", "both", "either"}


def _content_count(w: Sequence[str]) -> int:
    return sum(1 for x in w if (y := x.strip(",;:.!?\"'()“”‘’").lower()) and y not in _FUNCTION_WORDS and y not in _STOP_END)


_STOP_END = {"of", "the", "a", "an", "to", "in", "on", "at", "with", "for", "by", "as", "from", "and", "or", "but", "that", "which", "is", "are", "was",
             "were", "its", "their", "his", "her", "this", "these", "those", "toward", "towards", "into", "onto", "over", "near", "after",
             "before", "against", "across", "through", "along", "behind", "under", "between", "around", "than", "more", "most", "very"}


WHOLE_LINE_MAX = 18
_LINE_OPEN = re.compile(r"^(?:and|but|so|or)\s+", re.I)


def _whole_line(sentences: Sequence[Any], sent: Any) -> str:
    """When a sentence gives no phrase: the narration's own whole words, never a fragment. A run of short sentences said together
    ('No signal. No heat. No sound.') is one line; a longer sentence is shown whole (its opening 'And' / 'But' dropped) up to WHOLE_LINE_MAX
    words. '' when even that is too long. Kill Zone v3 (2026-11-14): both cases left an empty backing field on screen for 2.4 s and 6 s."""
    seq = list(sentences)
    try:
        i = next(k for k, x in enumerate(seq) if x is sent)
    except StopIteration:
        return ""
    n = lambda x: len(str(x.text).split())
    if n(sent) <= 4:
        j = i
        while j > 0 and n(seq[j - 1]) <= 4:
            j -= 1
        run = []
        for x in seq[j:]:
            if n(x) > 4 or sum(n(y) for y in run) + n(x) > 12:
                break
            run.append(x)
        if len(run) >= 2:
            return " ".join(str(x.text).strip() for x in run)
    w = _LINE_OPEN.sub("", str(sent.text).strip()).split()
    if 2 <= len(w) <= WHOLE_LINE_MAX:
        t = " ".join(w)
        return t[:1].upper() + t[1:]
    return ""


QUESTION_MAX_WORDS = 12


def _phrase_or_lead(sentence: str) -> str:
    """_phrase, else the whole sentence when it is short (LEAD_MAX_WORDS) and says something; '' otherwise (no card beats a fragment).
    A short payoff after a colon ('Then Ukraine turned to a new weapon: sea drones') is the line itself."""
    if ":" in sentence:
        tail = sentence.rsplit(":", 1)[1].strip(" .\"'")
        if 1 <= len(tail.split()) <= 5 and not re.search(r"\d", tail):
            return tail[:1].upper() + tail[1:]
    h = _phrase(sentence)
    if h:
        return h
    # No natural break: the whole sentence when it is short and says something. Otherwise its first 3-6 words only when they open on what
    # the sentence is about and close on a name or a figure ('Losses rose from 2,000 in March', 'Thousands of kilometres inside Russia'):
    # Novorossiysk render 2026-11-10 filled whole screens with leads like 'The importance of NLMK extends beyond' and 'This is what'.
    w = sentence.strip(" .\"'!?").split()
    if 2 <= len(w) <= LEAD_MAX_WORDS and not _weak_piece(w):
        return " ".join(w).rstrip(",;:")
    if sentence.strip(" \"'").endswith("?"):              # a question is asked whole or not at all ('Do you think Russia' said nothing)
        return " ".join(w) + "?" if len(w) <= QUESTION_MAX_WORDS else ""
    if not w or w[0].strip(",;:").lower() in _WEAK_LEAD_OPEN:
        return ""
    for n in range(min(6, len(w) - 1), 2, -1):
        last = w[n - 1].strip(",;:'’\"")
        named = (bool(re.search(r"\d", last)) or (last[:1].isupper() and n > 1)) and not last.lower().endswith(("'s", "’s"))
        if named and not _weak_piece(w[:n]):
            return " ".join(w[:n]).rstrip(",;:")
    for n in range(min(6, len(w) - 1), 2, -1):
        cut_np = (w[n - 2].lower() in ("a", "an", "the") and not w[n - 1].endswith((",", ";", ":"))
                  and w[n].strip(",;:.").lower() not in _STOP_END)      # 'a new | weapon' cuts a noun phrase; 'the map | of' does not
        if w[n - 1].strip(",;:").lower() not in _STOP_END and not cut_np and not _weak_piece(w[:n]):
            return " ".join(w[:n]).rstrip(",;:")
    return ""


LEAD_MAX_WORDS = 8


def _title_lead(sentence: str) -> str:
    """The sentence's first 3-6 words ending on a content word: only for a card that shows the whole sentence under it (the dossier)."""
    w = sentence.strip(" .\"'").split()
    for n in range(min(6, len(w)), 2, -1):
        if w[n - 1].strip(",;:").lower() not in _STOP_END and w[n - 1].strip(",;:").lower() not in _OPEN_END and _content_count(w[:n]) >= 2:
            return " ".join(w[:n]).rstrip(",;:")
    return ""
_WEAK_LEAD_OPEN = {"and", "but", "so", "or", "this", "that", "these", "those", "it", "its", "there", "here", "what", "which", "who", "they",
                   "then", "yet", "because", "if", "when", "while", "as", "even", "every", "each", "one", "some", "brings", "now"}


def fr(t: float) -> float:
    return round(float(t) * FPS) / FPS


# ------------------------------------------------------------------------------------------------ time helpers ---------------------
class _Busy:
    def __init__(self, layers: Sequence[Layer]) -> None:
        self.items: List[Tuple[float, float, str]] = [(ly.start, ly.end, ly.kind) for ly in layers if ly.kind not in SOFT]

    def add(self, a: float, b: float, kind: str) -> None:
        self.items.append((a, b, kind))

    def free(self, a: float, b: float, need: float, *, ignore: Sequence[str] = (), margin: float = 0.25) -> Optional[Tuple[float, float]]:
        """Earliest sub-window of [a, b] at least `need` long that touches no busy interval (with a small margin)."""
        iv = sorted((s - margin, e + margin) for s, e, k in self.items if k not in ignore and e > a and s < b)
        cur = a
        for s, e in iv:
            if s - cur >= need - 1e-9:
                return fr(cur), fr(min(b, max(cur + need, s)))
            cur = max(cur, e)
        if b - cur >= need - 1e-9:
            return fr(cur), fr(b)
        return None

    def kinds_in(self, a: float, b: float) -> List[str]:
        return [k for s, e, k in self.items if e > a and s < b]


# ------------------------------------------------------------------------------------------------ footage ------------------------
def _meta_class(meta: Dict[str, Any]) -> str:
    """ai | user | archive | illustrative | stock | '' (verified/own event footage)."""
    meta = meta or {}
    prov = str(meta.get("provider") or meta.get("source") or "").lower()
    if meta.get("user_supplied") or meta.get("kind") == "user":
        return "user"
    if meta.get("kind") == "generated" or prov in ("flow", "flow_video", "flow_image") or "generated" in prov:
        return "ai"
    if prov in ("nasa", "archive", "commons", "wikimedia") or "archive" in prov:
        return "archive"
    if meta.get("mismatch") or meta.get("generic") or meta.get("footage_class") == "illustrative":
        return "illustrative"
    if meta.get("stock_relevant"):
        return "stock"
    return ""


def _grade(cls: str, film: bool = False) -> str:
    if cls == "user":
        return "neutral"                       # the user's own clip is shown as they gave it
    if film:
        return "warm_archive" if cls == "archive" else "film"
    return "neutral" if cls == "" else "cold"


CUT_MIN, CUT_MAX, SPLIT_OVER = 4.5, 7.5, 10.0     # a footage scene longer than SPLIT_OVER s is cut into shots of CUT_MIN..CUT_MAX s (calmer: 2026-11-09)


_LENGTHS: Dict[Tuple[str, int, int], float] = {}   # (path, size, modified) -> seconds


def _clip_seconds(path: str) -> Optional[float]:
    """The file's length in seconds, or None. Measured once per file, ever: kept in memory and beside the cut lists on disk (2026-12-24: a plan
    asked ffprobe about each of the 496 library clips up to four times, one after the other, before anything was drawn)."""
    import os
    import subprocess

    try:
        st = os.stat(path)
        key = (str(path), int(st.st_size), int(st.st_mtime))
    except OSError:
        return None
    if key in _LENGTHS:
        return _LENGTHS[key]
    disk = _cuts_disk(key)
    disk = disk.with_suffix(".len") if disk is not None else None
    try:
        if disk is not None and disk.is_file():
            n = float(disk.read_text(encoding="utf-8"))
            if n > 0:
                _LENGTHS[key] = n
                return n
    except (OSError, ValueError):
        pass
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", path], capture_output=True,
                           text=True, timeout=15)
        n = float(r.stdout.strip())
    except Exception:
        return None                                # not kept: a busy computer or a missing tool is asked again
    if n > 0:
        _LENGTHS[key] = n
        if disk is not None:
            try:
                disk.write_text(repr(n), encoding="utf-8")
            except OSError:
                pass
    return n


def _split_long_shots(plan: Any, meta_by_start: Dict[float, Dict[str, Any]], counts: Dict[str, int], probe=_clip_seconds) -> None:
    """Rule 15 (REFERENCE_PATTERNS item 18): one clip never holds the screen for 10 s. A long footage shot becomes 3-6 s cuts; when the clip is
    long enough each cut shows a different moment of it (spread over the clip), otherwise the clip runs on and the cut is a change of framing."""
    out: List[Shot] = []
    lengths: Dict[str, Optional[float]] = {}
    for sh in sorted(plan.shots, key=lambda s: s.start):
        dur = sh.end - sh.start
        if dur <= SPLIT_OVER:
            out.append(sh)
            continue
        n = max(2, int(round(dur / ((CUT_MIN + CUT_MAX) / 2))))
        if sh.path not in lengths:
            lengths[sh.path] = probe(sh.path)
        clip_len = lengths[sh.path]
        piece = dur / n
        spread = clip_len is not None and clip_len - sh.seek >= dur + 2.0
        meta = meta_by_start.get(fr(sh.start)) or {}
        for i in range(n):
            a, b = fr(sh.start + i * piece), fr(sh.end if i == n - 1 else sh.start + (i + 1) * piece)
            seek = sh.seek + (i * (clip_len - sh.seek - piece - 0.5) / max(1, n - 1) if spread else (a - sh.start))
            out.append(Shot(sh.path, a, b, round(max(0.0, seek), 3), dissolve_in=sh.dissolve_in if i == 0 else 0.0))
            meta_by_start.setdefault(a, meta)
        counts["split_shots"] = counts.get("split_shots", 0) + 1
    plan.shots[:] = out


def _treat_shots(plan: Any, meta_by_start: Dict[float, Dict[str, Any]], hard_cuts: Sequence[float], full_spans: Sequence[Tuple[float, float]],
                 counts: Dict[str, int], film: bool = False, dissolves: bool = False) -> None:
    prev: Optional[Shot] = None
    last_motion = ""
    n = 0
    for sh in sorted(plan.shots, key=lambda s: s.start):
        meta = meta_by_start.get(fr(sh.start)) or {}
        cls = _meta_class(meta)
        motion = MOTIONS[n % len(MOTIONS)]
        if motion == last_motion:
            motion = MOTIONS[(n + 1) % len(MOTIONS)]
        n += 1
        last_motion = motion
        dur = sh.end - sh.start
        z1 = 1.04 if dur < 4 else 1.06
        sh.treat = {"motion": motion, "z0": 1.0, "z1": z1, "grade": _grade(cls, film), "vignette": 0.12, "grain": 0.3, "blur_fill": "auto"}
        counts["treated_shots"] = counts.get("treated_shots", 0) + 1
        if dissolves and prev is not None and abs(prev.end - sh.start) < 1.0 / FPS and prev.path != sh.path and dur >= 1.6 and (prev.end - prev.start) >= 1.6:
            cut = any(abs(sh.start - c) < 0.2 for c in hard_cuts)
            boundary_card = any(a - 0.05 <= sh.start <= b + 0.05 for a, b in full_spans)
            if not cut and not boundary_card:
                sh.dissolve_in = 0.4
                counts["dissolves"] = counts.get("dissolves", 0) + 1
        prev = sh


EARNED_HOLD_S = 0.0       # owner's rule: footage is never frozen or stretched; a clip shorter than its scene ends when its frames end
EARNED_INSERT_S = 3.0     # the one opaque full-frame insert an earned-footage scene may have
EARNED_SHARE = 0.7        # the earned clip is full-frame for at least this share of its scene


def earned_footage(path: Any, meta: Optional[Dict[str, Any]]) -> bool:
    """Footage the War Footage Director (or the user's own CSV pick) found and checked: a real file whose manifest says war_director, verified or csv_pick.
    Generic stock and AI illustrations are not earned. Graphics on such a scene go over the clip, never instead of it (protect_earned)."""
    import os

    m = meta if isinstance(meta, dict) else {}
    if not path or not os.path.isfile(str(path)) or m.get("generic") or m.get("ai_generated"):
        return False
    return bool(m.get("selection_method") == "war_director" or m.get("csv_pick") or str(m.get("verified") or "").lower() in ("true", "verified", "confirmed", "1")
                or m.get("verified") is True)


def earned_rows(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [r for r in rows if earned_footage(r.get("footage"), r.get("footage_meta"))]


def _fit_earned_shot(sh: Any, n: float, counts: Dict[str, int], cuts=None) -> bool:
    """An earned clip plays from the start of its longest uncut run (a clip with a hard cut inside would show two pieces under MIN_SHOT_S) and
    ends where that run ends (EARNED_HOLD_S is 0: footage is never frozen). Returns False when that run is under MIN_SHOT_S."""
    cut_list = sorted(c for c in ((cuts or source_cuts)(sh.path) or []) if 0.15 < c < n - 0.15)
    bounds = [0.0] + cut_list + [n]
    runs = [(a, b) for a, b in zip(bounds[:-1], bounds[1:])]
    cur = next(((x, y) for x, y in runs if x - 0.01 <= sh.seek < y), runs[0])
    if cur[1] - max(sh.seek, cur[0]) >= MIN_SHOT_S or len(runs) == 1:
        a, b = cur                                          # the planned start already gives a piece of a usable length
    else:
        a, b = max(runs, key=lambda r_: (round(r_[1] - r_[0], 2), -r_[0]))
        sh.seek = round(a, 3)
    have = b - max(sh.seek, a) - 0.05 + (EARNED_HOLD_S if b >= n - 0.12 else 0.0)
    if len(runs) > 1:
        counts["earned_cut_aware"] = counts.get("earned_cut_aware", 0) + 1
    if have < MIN_SHOT_S:
        counts["earned_too_short"] = counts.get("earned_too_short", 0) + 1
        return False                                        # under a cut's minimum: dropped, the gap rules fill the scene (never a sliver)
    if have < (sh.end - sh.start) - 0.25:
        sh.end = fr(sh.start + max(have, 0.0))
        counts["earned_ended"] = counts.get("earned_ended", 0) + 1
    return True


def _fit_short_clips(plan: Any, counts: Dict[str, int], probe=_clip_seconds, earned: Sequence[str] = ()) -> None:
    """A clip shorter than its scene ends when the clip ends (YouTube cuts are 3.5 s by default): the rest of the scene is left for
    _broll_returns instead of a held or looped last frame. An EARNED clip (earned_footage) is never dropped for being short: it holds its last
    frame: it plays its longest cut-free run (>= MIN_SHOT_S) and ends with it; the rest of the scene is left for the gap rules."""
    lengths: Dict[str, Optional[float]] = {}
    drop: List[Any] = []
    keep = set(earned)
    for sh in list(plan.shots):
        if sh.path not in lengths:
            lengths[sh.path] = probe(sh.path)
        n = lengths[sh.path]
        if n is None:
            continue
        if sh.path in keep:
            if not _fit_earned_shot(sh, n, counts):
                drop.append(sh)
            continue
        have = n - sh.seek - 0.05
        if have < (sh.end - sh.start) - 0.25:
            counts["short_clips"] = counts.get("short_clips", 0) + 1
            if have < MIN_SHOT_S:                 # what is left of the clip is under a cut's minimum: the shot goes, the gap is filled by returns / graphics
                drop.append(sh)
                counts["short_clips_dropped"] = counts.get("short_clips_dropped", 0) + 1
                continue
            sh.end = fr(sh.start + have)
    if drop:
        plan.shots[:] = [x for x in plan.shots if not any(x is d for d in drop)]


SUBJECT_MIN = 0.15        # footage_match score a returned-to earned clip needs against the sentence it is shown over
BROLL_MIN_S, BROLL_MAX_S, BROLL_USES = 3.0, 5.0, 2   # 2026-11-09: no footage shot under 3 s (was 1.2)
CONTEXT_REPEAT_S = 90.0     # the wide 'Russia and Ukraine' context map at most once in this many seconds (render 033 showed it four times)
MAX_MAP_HOLD = 12.0 + 0.5     # map_build.MAX_MAP_S and a little: a sliver is never closed by holding a map past its limit


def _broll_returns(plan: Any, rows: Sequence[Dict[str, Any]], log_by_no: Dict[str, Any], meta_by_start: Dict[float, Dict[str, Any]],
                   counts: Dict[str, int], probe=_clip_seconds, earned: Sequence[str] = ()) -> None:
    """Where nothing is on screen (no footage, no full-frame card or map), cut back to the video's own footage: the clip of the nearest scene
    that is not the one just shown, at a moment of it not used yet, at most BROLL_USES returns per clip. Documentaries return to their own
    b-roll; an empty backdrop with a tag is what render 047 showed instead.
    When the film has EARNED clips (earned_footage) only those are returned to, only where they are about the same subject as the sentence there
    (footage_match score), and never over seconds of the clip already shown: a repeat of the same seconds is worse than a graphic."""
    total = max((r["_end"] for r in rows), default=0.0)
    pool = set(earned)
    shots = sorted(plan.shots, key=lambda x: x.start)
    if not shots:
        return
    def open_gaps() -> List[Tuple[float, float]]:
        covered = sorted([(x.start, x.end) for x in plan.shots] + [(ly.start, ly.end) for ly in plan.layers if ly.kind in FULL_KINDS])
        out_: List[Tuple[float, float]] = []
        cur = 0.0
        for a, b in covered:
            if a - cur >= BROLL_MIN_S:
                out_.append((cur, a))
            cur = max(cur, b)
        if total - cur >= BROLL_MIN_S:
            out_.append((cur, total))
        return out_

    lengths: Dict[str, Optional[float]] = {}
    used: Dict[str, List[Tuple[float, float]]] = {}
    for x in shots:
        used.setdefault(x.path, []).append((x.seek, x.seek + (x.end - x.start)))
    returns: Dict[str, int] = {}
    owners = {x.path: x for x in shots}

    def seek_for(path: str, need: float) -> Optional[Tuple[float, float]]:
        if path not in lengths:
            lengths[path] = probe(path)
        n = lengths[path] or 0.0
        if n < BROLL_MIN_S:
            return None
        spans = sorted(used.get(path, []))
        cur_ = 0.0
        for a, b in spans + [(n, n)]:          # only seconds not shown yet: the same seconds again read as a glitch (render 050)
            if a - cur_ >= min(need, BROLL_MIN_S + 0.3):
                return cur_, min(need, a - cur_)
            cur_ = max(cur_, b)
        return None

    meta_of = {r.get("footage"): (r.get("footage_meta") or {}) for r in rows if r.get("footage")}

    def same_subject(path: str, t_: float) -> bool:
        """The clip is about what is said here (render 050: with no earned clips any clip returned anywhere - a 2018 'Putin drives a truck'
        clip on four unrelated lines). A line with no text, or a clip that cannot be scored, takes no return."""
        row = next((r for r in rows if r["_start"] - 0.01 <= t_ < r["_end"]), None)
        if row is None or not str(row.get("text") or "").strip():
            return False
        try:
            from . import footage_match as FM

            return float(FM.score_clip(FM.narration_profile(str(row["text"])), meta_of.get(path) or {}, path).get("score") or 0.0) >= SUBJECT_MIN
        except Exception:  # noqa: BLE001 - an unscorable clip is not shown as if it belonged here
            return False

    def source_of(path: str) -> str:
        m = meta_of.get(path) or {}
        return str(m.get("provider_asset_id") or m.get("video_id") or m.get("source_url") or m.get("library_file") or path)

    # every SOURCE video at most BROLL_USES returns, only over a line about its subject, never the one just shown. A gap nothing fits stays
    # open for the graphics (render 050: a second pass let a clip return 8 times, so one Kremlin clip played on five unrelated lines)
    for limit in (BROLL_USES,):
        for g0, g1 in open_gaps():
            t = g0
            while g1 - t >= BROLL_MIN_S - 1e-6:
                before = max((x for x in plan.shots if x.end <= t + 0.05), key=lambda x: x.end, default=None)
                after = min((x for x in plan.shots if x.start >= t), key=lambda x: x.start, default=None)
                avoid = {getattr(before, "path", None), getattr(after, "path", None)} if len(owners) > 2 else set()
                cands = sorted((x for x in owners.values() if x.path not in avoid and returns.get(source_of(x.path), 0) < limit
                                and (not pool or x.path in pool) and same_subject(x.path, t)),
                               key=lambda x: (min(abs(x.start - t), abs(x.end - t)), x.start))
                pick = None
                for c in cands:
                    sk = seek_for(c.path, min(BROLL_MAX_S, g1 - t))
                    if sk is not None and sk[1] >= BROLL_MIN_S - 1e-6:
                        pick = (c, sk)
                        break
                if pick is None:
                    break
                c, (seek, dur) = pick
                left = g1 - (t + dur)
                if 0 < left < BROLL_MIN_S and (lengths.get(c.path) or 0.0) - seek >= g1 - t:
                    dur = g1 - t                              # no sliver too short for another cut is left at the end of the gap
                a, b = fr(t), fr(min(g1, t + dur))
                plan.shots.append(Shot(c.path, a, b, round(seek, 3)))
                if b - a >= 2.0:                              # the clip belongs to another sentence: shown as illustration, never as this one's event
                    plan.layers.append(Layer("kit_badge", fr(a + 0.2), fr(b - 0.1), {"kind": "illustrative"}, dim=False))
                used.setdefault(c.path, []).append((seek, seek + (b - a)))
                returns[source_of(c.path)] = returns.get(source_of(c.path), 0) + 1
                src = meta_by_start.get(fr(c.start)) or {}
                meta_by_start[a] = dict(src, reused=True)
                row = next((r for r in rows if r["_start"] - 0.01 <= a < r["_end"]), None)
                dec = log_by_no.get(str(row["_no"])) if row else None
                if dec is not None:
                    dec.flags.append("dir:broll_return")
                counts["broll_returns"] = counts.get("broll_returns", 0) + 1
                counts["broll_s"] = round(counts.get("broll_s", 0) + (b - a), 2)
                t = b
    plan.shots.sort(key=lambda x: x.start)
    _close_slivers(plan, total, lengths, probe)


def _close_slivers(plan: Any, total: float, lengths: Dict[str, Optional[float]], probe=_clip_seconds) -> None:
    """A gap too short for a cut of its own (under BROLL_MIN_S) is closed by holding what came before it a moment longer: the clip when it
    has the frames, else the full-frame card or map. A second of empty backdrop between two pieces reads as a glitch."""
    full = [ly for ly in plan.layers if ly.kind in FULL_KINDS]
    things = sorted([("shot", x.start, x.end, x) for x in plan.shots] + [("layer", ly.start, ly.end, ly) for ly in full], key=lambda z: z[1])
    cur, last = 0.0, None
    for kind, a, b, obj in things + [("end", total, total, None)]:
        gap = a - cur
        if last is not None and 0.04 < gap < BROLL_MIN_S:
            lk, lo = last
            if lk == "shot":
                if lo.path not in lengths:
                    lengths[lo.path] = probe(lo.path)
                if (lengths[lo.path] or 0.0) - lo.seek >= (a - lo.start):
                    lo.end = fr(a)
            elif lo.kind not in ("tac_map", "tac_route", "map_card") or a - lo.start <= MAX_MAP_HOLD:
                lo.end = fr(a)
            elif kind == "shot" and obj.seek >= gap:          # a map at its limit: the next clip starts a moment earlier instead
                obj.seek, obj.start = round(obj.seek - gap, 3), fr(cur)
        if b > cur:
            cur, last = b, (kind, obj)


# ------------------------------------------------------------------------------------------------ sentence rules ------------------
def _sent_window(A: Any, sent: Any, st: float, en: float, lead: float = 0.3, tail: float = 0.8) -> Tuple[float, float]:
    a = max(st, A.time_at(sent.span[0]) - lead)
    b = min(en, A.end_time_of(sent.span) + tail)
    return fr(a), fr(max(a, b))


class _Extra:
    kind, country = "place", False

    def __init__(self, name: str, span: Tuple[int, int]) -> None:
        self.name, self.span, self.id, self.entry = name, span, name.lower(), None


def _places(sent: Any) -> List[Any]:
    seen, out = set(), []
    for e in sent.entities:
        if e.kind == "place" and not e.country and e.name.lower() not in seen:
            seen.add(e.name.lower())
            out.append(e)
    try:                                  # towns the catalogue lacks (Ryazan, Kupiansk ...) that the tactical map can place exactly
        from .maps_tactical import resolve_place

        pos = []
        for e in out:
            h0, _w = resolve_place(e.name)
            if h0:
                pos.append((h0["lat"], h0["lon"]))
        for m in re.finditer(r"\b([A-Z][a-z]+(?:\s[A-Z][a-z]+)?)\b", sent.text):
            nm = m.group(1)
            if nm.lower() in seen:
                continue
            hit, _why = resolve_place(nm)
            if hit and not any(abs(hit["lat"] - a) < 0.3 and abs(hit["lon"] - b) < 0.3 for a, b in pos):
                seen.add(nm.lower())
                pos.append((hit["lat"], hit["lon"]))
                out.append(_Extra(nm, (m.start(), m.end())))
    except Exception:
        pass
    return out


def _countries(sent: Any, as_place: bool = False) -> List[Any]:
    """Countries the sentence names; as_place=True (maps) keeps only those named AS PLACES. A country that only speaks or decides ('United States officials confirmed', 'Russia said a
    fire...') is an actor, not somewhere to show (Moskva render 2026-11-09: a USA map held for 10 s over the Black Sea story)."""
    from .narration_read import place_roles

    text = str(getattr(sent, "text", "") or "")
    seen, out = set(), []
    for e in sent.entities:
        if e.kind == "place" and e.country and e.name.lower() not in seen:
            roles = place_roles(text, e.name) if (text and as_place) else []
            if roles and "location" not in roles:
                continue
            seen.add(e.name.lower())
            out.append(e)
    return out


def _sat_of(sent: Any) -> Optional[Dict[str, Any]]:
    """The reference "animated map" for a sentence: a named strait / gap, or two places it can locate with a distance or crossing word."""
    from . import graphics_ref as GR
    from .maps_tactical import resolve_place

    pts = []
    for e in _places(sent):
        h0, _w = resolve_place(e.name)
        if h0:
            pts.append(h0)
    return GR.sat_map_of(str(sent.text), pts, [e.name for e in _countries(sent)])


def _located(sents: Sequence[Any]) -> Tuple[List[Dict[str, Any]], List[str]]:
    """(places with coordinates, country names) the given sentences name, in order."""
    from .maps_tactical import resolve_place

    pts, cos = [], []
    for sent in sents:
        for e in _places(sent):
            h0, _w = resolve_place(e.name)
            if h0 and h0 not in pts:
                pts.append(h0)
        for e in _countries(sent):
            if e.name not in cos:
                cos.append(e.name)
    return pts, cos


def _ref_options(sent: Any, scene_sents: Sequence[Any] = ()) -> List[Tuple[str, Dict[str, Any]]]:
    """The reference-family graphics a sentence truthfully supports (graphics_ref), most specific first."""
    from . import graphics_ref as GR

    out: List[Tuple[str, Dict[str, Any]]] = []
    text = str(sent.text)
    pts, cos = _located([sent])
    r = GR.range_of(text, pts, cos)
    if r:
        out.append(("sat_range", r))
    f = GR.forces_of(text, _STICKERS)
    if f:
        out.append(("kit_forces", f))
    c = GR.counter_of(text)
    if c:
        out.append(("kit_counter", c))
    q = _quote_of(sent)
    if q:
        sp, sc = _located(list(scene_sents) or [sent])
        sq = GR.sat_quote_of(q, sp, sc)
        if sq:
            out.append(("sat_quote", sq))
    return out


def _items(text: str) -> List[str]:
    """3-5 short list items joined by commas and 'and' ('tunnels, scooters, civilian clothes and human cover'), else []."""
    m = re.search(r"(?:[:;]|\b(?:include|includes|including|such as|were|was|are|is|of)\b)\s+([^.]+?)\.?$", text.strip(), re.IGNORECASE)
    tail = m.group(1) if m else text
    parts = [p.strip(" ,") for p in re.split(r",\s*(?:and\s+)?|\s+and\s+", tail) if p.strip(" ,")]
    if 3 <= len(parts) <= 5 and all(1 <= len(p.split()) <= 4 for p in parts):
        # 'Oleksandr Syrskyi, Ukraine's top commander, ordered a withdrawal' is a name, a role and a verb, not a list
        name_first = all(w[:1].isupper() for w in parts[0].split())
        if name_first and re.match(r"(?:[a-z]+ed|is|was|were|are|said|says|has|had|will|would|can|could)\b", parts[-1].split()[0], re.IGNORECASE):
            return []
        return parts
    return []


_ADVANCE_V = re.compile(r"\b(advanc\w*|push\w*|attack\w*|assault\w*|moved|marched|drove|rolled|crossed|stormed|captured|encircl\w*|broke through|poured)\b", re.IGNORECASE)
_STRIKE_V = re.compile(r"\b(struck|strikes?|hit|hits|launched|fired|shelled|bombed|targeted|missiles?|drones?|rockets?)\b", re.IGNORECASE)
_RETREAT_V = re.compile(r"\b(withdr\w*|retreat\w*|pulled back|fell back|evacuat\w*|abandon\w*)\b", re.IGNORECASE)
_REGION_WORD = re.compile(r"\s+(region|oblast|province)\b", re.IGNORECASE)


def _named_regions(text: str) -> List[Tuple[str, str]]:
    """Oblasts / regions the sentence names: 'Donetsk region', 'Kharkiv oblast', or an admin-1 area that is not also a town ('Crimea')."""
    try:
        from .maps_tactical import G, resolve_place
    except Exception:
        return []
    out: List[str] = []
    low = text.lower()
    for a in G.theatre_admin1():
        for nm in [a.name] + list(a.alts or []):
            nm = str(nm)
            if len(nm) < 4:
                continue
            m = re.search(r"\b" + re.escape(nm.lower()) + r"\b", low)
            if not m:
                continue
            city, _w = resolve_place(nm)
            if _REGION_WORD.match(text[m.end():]) or city is None:
                if a.name not in [x[0] for x in out]:
                    out.append((a.name, text[m.start():m.end()]))
            break
    return out[:3]


def _countries_in(A: Any) -> List[str]:
    out: List[str] = []
    for s_ in getattr(A, "sentences", []) or []:
        for c in _countries(s_, as_place=True):
            if c.name not in out:
                out.append(c.name)
    return out


def _other_spellings(name: str) -> List[str]:
    """Every spelling the place catalogue knows for a place, lower case."""
    from . import catalog as C

    key = str(name).lower()
    for e in C._entries("places.json"):
        names = [str(e.get("name") or "")] + [str(x) for x in (e.get("aliases") or [])]
        if key in (x.lower() for x in names):
            return [x.lower() for x in names if len(x) > 3]
    return []


LISTED_GAP_S = 1.6           # places named closer together than this are a list: one view holds them all, the camera does not chase each


def _narrate_map(p: Dict[str, Any], text: str, A: Any, t0: float, countries: Sequence[str] = ()) -> Dict[str, Any]:
    """The owner (2026-11-07): maps should follow the narration. Every element appears when its words are spoken (times are seconds from the
    card's start t0): each pin lands as its place is named, a country colours in and a region is outlined as it is named, the movement or
    strike draws on its verb, and the camera opens wide then pushes in on each place as it is named (close-up on one town, or the route
    when something moves). Never adds a place, side or event the sentence does not name."""
    if not p:
        return p
    p = dict(p)
    low = text.lower()

    def when(name: str) -> Optional[float]:
        i = low.find(str(name).lower())
        if i < 0:                                # the script's own spelling: 'Hulyaipole' for the catalogue's Huliaipole
            i = min((k for k in (low.find(x) for x in _other_spellings(name)) if k >= 0), default=-1)
        return round(max(0.3, A.time_at(i) - t0), 2) if i >= 0 else None

    named: List[Tuple[float, str]] = []
    places = []
    for pl in _distinct_places(p.get("places") or [], when):
        spec = dict(pl) if isinstance(pl, dict) else {"name": str(pl)}
        w = when(spec.get("name") or "")
        if w is not None:
            spec["start"] = w
            named.append((w, spec["name"]))
        places.append(spec)
    p["places"] = places
    if countries and p.get("theme") == "political" and not places:
        # a sentence about countries only: frame the countries named and colour each in, with its flag, as it is spoken
        from .maps_tactical import G, country_roles

        roles = country_roles(list(countries))
        fills, steps, times = [], [], []
        for c in countries:
            w, f = when(c), G.find_country(c)
            if w is None or f is None:
                continue
            fills.append({"iso3": f.iso, "role": roles.get(f.iso, "neutral"), "start": max(0.4, w)})
            steps.append({"country": c})
            times.append(w)
        if fills:
            p["fills"] = fills
            p.pop("frame", None)
            p["focus"] = [steps]                                       # one frame that takes in every country named
            return p
    if countries and p.get("theme") != "political":
        from .maps_tactical import G, country_roles

        roles = country_roles(list(countries))           # {ISO3: role}: Russia red, Ukraine blue, Belarus brown, the rest in order
        fills = []
        for c in countries:
            w = when(c)
            f = G.find_country(c)
            if w is not None and f is not None:
                fills.append({"iso3": f.iso, "role": roles.get(f.iso, "neutral"), "start": max(0.4, w)})
        if fills:
            p["fills"] = fills
    regs = []
    for rn, said in _named_regions(text):
        w = when(said)                                        # 'Donetsk' as spoken, though the data spells it Donets'k
        regs.append({"name": rn, "label": said, "colour": "amber", "start": w if w is not None else 0.6})
    if regs:
        p["regions"] = regs
    verb = _STRIKE_V.search(text) or _ADVANCE_V.search(text) or _RETREAT_V.search(text)
    if not p.get("routes") and _STRIKE_V.search(text) and len(places) >= 2:
        m = re.search(r"\bfrom\s+(?:the\s+)?([A-Z][\w'-]+(?:\s[A-Z][\w'-]+)?)", text)
        sv = _STRIKE_V.search(text)
        if m and sv and m.start() > sv.start() and re.search(r"\bto\s+(?:the\s+)?[A-Z]", text[m.end():]):
            m = None     # 'struck four bases, from Olenya ... to Belaya': a range of targets, never a strike from one to the other
        if m:
            src = next((x["name"] for x in places if str(x.get("name", "")).lower() == m.group(1).lower()), None)
            dst = next((x["name"] for x in places if x.get("name") != src), None)
            if src and dst:
                p["routes"] = [{"from": src, "to": dst}]
    if not p.get("routes") and _STRIKE_V.search(text) and len(places) >= 1:
        p["routes"], extra = _one_sided_strike(text, places)
        if extra:
            p["places"] = list(p["places"]) + [extra]
    for i_, r in enumerate(p.get("routes") or []):
        if verb is not None:
            r["start"] = round(max(0.4, A.time_at(verb.start()) - t0) + 0.45 * i_, 2)      # missiles leave one after another
            r["length"] = 1.4
        r["style"] = "strike" if _STRIKE_V.search(text) and not _ADVANCE_V.search(text) else "retreat" if _RETREAT_V.search(text) else "advance"
        side = "red" if re.search(r"\bruss\w*|\bmoscow\b|\bkremlin\b", low) else "blue" if re.search(r"\bukrain\w*|\bkyiv\b", low) else ""
        r["colour"] = {"strike": "amber"}.get(r["style"], side or "white")
        if r["style"] == "strike":
            p.setdefault("glyphs", [])
            p["glyphs"] = [g for g in p["glyphs"] if not (g.get("kind") == "ring" and g.get("place") == r.get("to"))]
    named.sort()
    if p.get("routes"):
        r0 = p["routes"][0]
        p["focus"] = [[r0["from"]], [r0["from"], r0["to"]]]          # start on the origin, widen to take in the movement as it is spoken
        p["focus_times"] = [0.0, max(0.5, float(r0.get("start", 1.0)) - 0.4)]
    elif len(named) == 1:
        nm = named[0][1]
        p["focus"] = [[nm], [nm]]                                     # wide regional view first, then push in on the town as it is named
        p["focus_times"] = [0.0, max(0.6, named[0][0] - 0.2)]
        p["close_steps"] = [False, True]
    elif 3 <= len(named) <= 6 and all(b[0] - a[0] < LISTED_GAP_S for a, b in zip(named, named[1:])):
        p["focus"] = [[n for _w, n in named]]                          # 'near Lyman, Borova, Hulyaipole and Dobropillya'
        p["focus_times"] = [0.0]
        p.pop("close_steps", None)
    elif 2 <= len(named) <= 4:
        p["focus"] = [[n for _w, n in named]] + [[n] for _w, n in named[1:]]
        p["focus_times"] = [0.0] + [max(0.6, w - 0.2) for w, _n in named[1:]]
        p["close_steps"] = [False] + [True] * (len(named) - 1)      # each further place named: the camera moves in on it
    if _far_apart([n for _w, n in named]):
        # places thousands of km apart (Olenya to Belaya, 2026-11-09): one wide view that holds them all while each pin lands as it is named.
        # A close-up there showed 25 km of one colour fill and never the distance the sentence is about
        p.pop("close_steps", None)
        if not p.get("routes"):
            p["focus"] = [[n for _w, n in named]]
            p["focus_times"] = [0.0]
    return p


FAR_KM = 1500.0              # named places further apart than this are framed together, never as close-ups

# one-sided strikes (reference 2026-11-10, "GIANT FIREBALLS": missiles fly from Ukraine to each target). A sentence often names only
# the target ("two Neptune missiles struck the ship south of Odesa"): the missile then leaves the attacker's side.
_UA_WEAPON = re.compile(r"\b(neptune|storm shadow|scalp|atacms|himars|flamingo|liutyi|lyutyi|bober|sea drones?|magura)\b", re.I)
_RU_WEAPON = re.compile(r"\b(kalibr|iskander|kinzhal|shahed|geran|kh-\d+|oreshnik|zircon|glide bombs?)\b", re.I)
_DIR_OF = re.compile(r"\b(north|south|east|west)(?:-?(east|west))?(?:ern)?\s+of\s+(?:the\s+)?([A-Z][\w'-]+(?:\s[A-Z][\w'-]+)?)")
_SHIP_W = re.compile(r"\b(ship|cruiser|warship|flagship|frigate|corvette|vessel|landing ship|submarine|tanker)\b", re.I)
_COUNT_W = re.compile(r"\b(two|three|four|five|six|\d)\s+(?:[A-Z][\w-]+\s+){0,2}(missiles|drones|rockets)\b", re.I)
_NUM_W = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6}


_SIDE_WEAPON = re.compile(r"\b(ukrainian|ukraine's|russian|russia's)\s+(?:[\w-]+\s+){0,3}?(missiles?|drones?|strikes?|attacks?|rockets?|"
                          r"sea drones?|naval drones?|forces|navy|air force)\b", re.I)


def _attacker(text: str) -> str:
    """'ua' / 'ru' / '' : who fires, from the weapon or the side named before the strike verb. Never guessed."""
    if _UA_WEAPON.search(text):
        return "ua"
    if _RU_WEAPON.search(text):
        return "ru"
    m = _SIDE_WEAPON.search(text)    # 'While Russia's ships are trapped ..., Ukrainian missiles and drones are reaching ...': the weapon's side
    if m:
        return "ua" if m.group(1).lower().startswith("ukrain") else "ru"
    sv = _STRIKE_V.search(text)
    head = text[:sv.start()] if sv else text
    sides = [("ua" if m.group(0).lower().startswith(("ukrain", "kyiv")) else "ru")
             for m in re.finditer(r"\b(ukrain\w*|kyiv|russia\w*|moscow|kremlin)\b", head, re.I)]
    return sides[0] if sides else ""


def _side_cities(side: str) -> List[Dict[str, Any]]:
    try:
        from . import catalog as C

        es = C._entries("places.json")
    except Exception:  # noqa: BLE001
        return []
    want = "Ukraine" if side == "ua" else "Russia"
    out = [e for e in es if e.get("type") == "city" and e.get("region") == want and e.get("lat") is not None]
    if side == "ua":                 # a Ukrainian missile never leaves a town Russia holds (render 048 launched from Berdiansk)
        out = [e for e in out if str(e.get("name", "")).lower() not in _RU_HELD]
    return out


_RU_HELD = {"berdiansk", "mariupol", "melitopol", "donetsk", "luhansk", "horlivka", "makiivka", "henichesk", "nova kakhovka", "enerhodar",
            "tokmak", "skadovsk", "sievierodonetsk", "severodonetsk", "lysychansk", "bakhmut", "avdiivka", "alchevsk", "kadiivka",
            "starobilsk", "volnovakha", "debaltseve", "yasynuvata", "khrustalnyi", "rovenky", "dovzhansk", "sverdlovsk", "chornomorske",
            "vuhledar", "marinka", "popasna", "rubizhne", "svatove", "kreminna", "polohy", "vasylivka", "kherson oblast left bank"}


def _one_sided_strike(text: str, places: Sequence[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """(routes, extra target marker) for a strike sentence that names only its target. The launch point is the named place itself when the
    target lies off it ('south of Odesa', and Odesa is on the attacker's side), else the attacker's nearest catalogue city 120-1200 km away."""
    tgt_name = str(places[-1].get("name") or "")
    side = _attacker(text)
    if not side:                     # 'Drones struck the Ryazan refinery': the attacker is the side opposite the target's country
        nm = tgt_name.lower()
        side = "ua" if any(str(e.get("name", "")).lower() == nm for e in _side_cities("ru")) else \
            "ru" if any(str(e.get("name", "")).lower() == nm for e in _side_cities("ua")) else ""
    if not side:
        return [], None
    tgt = _place_point(tgt_name)
    if tgt is None:
        return [], None
    extra = None
    off = _DIR_OF.search(text)
    lat, lon = tgt
    origin = None
    if off and off.group(3).lower() == tgt_name.lower():
        d = {"north": (0.6, 0.0), "south": (-0.6, 0.0), "east": (0.0, 0.9), "west": (0.0, -0.9)}
        dy, dx = d[off.group(1).lower()]
        if off.group(2):
            dy2, dx2 = d[off.group(2).lower()]
            dy, dx = dy + dy2 * 0.7, dx + dx2 * 0.7
        lat, lon = tgt[0] + dy, tgt[1] + dx
        label = (_SHIP_W.search(text).group(1).upper() if _SHIP_W.search(text) else "TARGET")
        extra = {"name": label, "label": label, "lat": round(lat, 3), "lon": round(lon, 3), "kind": "ring", "colour": "red", "start": 0.6}
        own = [e for e in _side_cities(side) if str(e.get("name", "")).lower() == tgt_name.lower()]
        if own:
            origin = (float(own[0]["lat"]), float(own[0]["lon"]), own[0]["name"])
    if origin is None:
        best = None
        for e in _side_cities(side):
            km = _km_pts((lat, lon), (float(e["lat"]), float(e["lon"])))
            if 120.0 <= km <= 1200.0 and (best is None or km < best[0]):
                best = (km, float(e["lat"]), float(e["lon"]), e["name"])
        if best is None:
            return [], extra
        origin = best[1:]
    m = _COUNT_W.search(text)
    n = min(4, int(m.group(1)) if m and m.group(1).isdigit() else _NUM_W.get(m.group(1).lower(), 1) if m else 1)
    to = {"name": extra["name"] if extra else tgt_name, "lat": round(lat, 3), "lon": round(lon, 3)}
    routes = []
    for i in range(n):              # parallel launch points a few km apart, so each missile is seen
        routes.append({"from": {"name": origin[2], "lat": round(origin[0] + 0.12 * i, 3), "lon": round(origin[1] - 0.12 * i, 3)}, "to": dict(to)})
    return routes, extra


def _km_pts(a: Tuple[float, float], b: Tuple[float, float]) -> float:
    import math as _m

    la1, lo1, la2, lo2 = map(_m.radians, (a[0], a[1], b[0], b[1]))
    h = _m.sin((la2 - la1) / 2) ** 2 + _m.cos(la1) * _m.cos(la2) * _m.sin((lo2 - lo1) / 2) ** 2
    return 6371.0 * 2 * _m.asin(min(1.0, _m.sqrt(h)))


def _place_point(spec: Any) -> Optional[Tuple[float, float]]:
    from .maps_tactical import resolve_place

    try:
        pt, _why = resolve_place(spec)
    except Exception:  # noqa: BLE001 - a lookup never stops the plan
        return None
    return (float(pt["lat"]), float(pt["lon"])) if pt else None


def _distinct_places(raw: Sequence[Any], when: Any) -> List[Any]:
    """One pin per spot: a town and the base named after it ('Olenya', 'Olenya Air Base') resolve to the same point, so the one the narration
    says is kept; areas that cannot be pinned (Siberia, the Arctic) are dropped when real points are named."""
    items = [(pl, str((pl.get("name") if isinstance(pl, dict) else pl) or "")) for pl in raw]
    items.sort(key=lambda x: when(x[1]) is None)                 # spoken names first
    kept: List[Tuple[Any, Optional[Tuple[float, float]]]] = []
    for pl, nm in items:
        pt = _place_point(pl)
        if pt is not None and any(q is not None and abs(q[0] - pt[0]) < 0.3 and abs(q[1] - pt[1]) < 0.3 for _p, q in kept):
            continue
        kept.append((pl, pt))
    if any(q is not None for _p, q in kept):
        kept = [(pl, q) for pl, q in kept if q is not None]
    order = {id(pl): i for i, pl in enumerate(raw)}
    return [pl for pl, _q in sorted(kept, key=lambda x: order[id(x[0])])]


def _far_apart(names: Sequence[str]) -> bool:
    import math

    pts = [q for q in (_place_point({"name": n}) for n in names) if q is not None]
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            (a1, o1), (a2, o2) = pts[i], pts[j]
            a1, o1, a2, o2 = map(math.radians, (a1, o1, a2, o2))
            d = 2 * 6371.0 * math.asin(math.sqrt(math.sin((a2 - a1) / 2) ** 2 + math.cos(a1) * math.cos(a2) * math.sin((o2 - o1) / 2) ** 2))
            if d > FAR_KM:
                return True
    return False


def _chip_title(n: Any) -> str:
    """A figure as a graphic shows it: digits ('4,000', not 'four thousand'), the narration's own digits kept as written."""
    raw = str(n.raw or "")
    if any(ch.isdigit() for ch in raw):
        return raw
    v = float(n.value)
    if v >= 1e9:
        return f"{v / 1e9:g} billion"
    if v >= 1e6:
        return f"{v / 1e6:g} million"
    return f"{v:,.0f}"


_MONTH_BEFORE = re.compile(r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+(?:\d{1,2}(?:st|nd|rd|th)?"
                           r"\s*(?:,|and|to|or|through|-|–)+\s*)*$")


def _day_number(text: str, n: Any, offset: int = 0) -> bool:
    """The number is a day of a month ('on November 4 and 5, Russian forces ...'): never a count of what follows it."""
    at = max(0, n.span[0] - offset)
    raw = str(n.raw or "")
    if not raw.isdigit() or not 1 <= int(raw) <= 31:
        return False
    if text[at:at + len(raw)] != raw:                     # the span counts from the scene, not the sentence
        return any(_MONTH_BEFORE.search(text[:m.start()]) for m in re.finditer(rf"\b{raw}\b", text))
    return bool(_MONTH_BEFORE.search(text[:at]))


def _tac_params(sent: Any, places: List[Any], countries: List[Any], political: bool) -> Dict[str, Any]:
    p: Dict[str, Any] = {"theme": "political" if political else "tactical", "places": [{"name": e.name} for e in places[:5]], "routes": [], "glyphs": [],
                         "chips": []}
    if political and not places:
        p["places"] = []
        p["frame"] = "ukraine"
    mo = sent.motion
    if mo is not None and not political:
        o, d = mo[0], mo[1]
        if o.kind == "place" and d.kind == "place" and o.name != d.name:
            p["routes"].append({"from": o.name, "to": d.name, "style": "arrow", "start": 1.0})
    if _STRIKE.search(sent.text) and not political:
        for e in places[:3]:
            p["glyphs"].append({"place": e.name, "kind": "ring"})
        nm = "drone" if re.search(r"\bdrones?\b", sent.text, re.IGNORECASE) else "missile" if re.search(r"\b(missiles?|rockets?)\b", sent.text, re.IGNORECASE) else ""
        if nm and places:
            p["glyphs"].append({"place": places[0].name, "kind": "sticker", "name": nm, "start": 1.8})     # the named weapon beside the first place, symbolic
    for n in sent.numbers[:2]:
        if n.complete and not n.is_year and not _day_number(sent.text, n, sent.span[0]):
            p["chips"].append({"title": _chip_title(n), "sub": n.unit or "as stated in the narration", "variant": "dark"})
    if not places and not political:
        return {}
    p["places"] = [{"name": e.name, "kind": "pin"} for e in places[:5]] if not political else p["places"]
    return p


_AIR = re.compile(r"\b(drones?|missiles?|rockets?|air|airspace|radar|jets?|aircraft|sky|skies|detect\w*|intercept\w*|air defen[cs]e|warplanes?|bombers?|satellites?)\b", re.IGNORECASE)
_DOC = re.compile(r"\b(report\w*|document\w*|said|says|announced|according|officials?|claimed|intelligence|secret\w*|plan|plans|order\w*|decision|"
                  r"decided|agreement|treaty|deal|memo|letter|statement|ministry|government)\b", re.IGNORECASE)
_STOP = {"the", "a", "an", "of", "to", "in", "on", "at", "and", "or", "but", "with", "for", "by", "as", "from", "that", "which", "was", "were",
         "is", "are", "be", "been", "had", "has", "have", "it", "its", "their", "his", "her", "this", "these", "those", "they", "there", "then",
         "would", "could", "will", "into", "after", "before", "about", "every", "many", "some", "what", "who", "when", "where", "more", "most"}
MOTION_MAX_S = 6.5
_MONTHS = r"(January|February|March|April|May|June|July|August|September|October|November|December)"
_DATE = re.compile(r"\b(?:(?:early|mid|late)[- ])?" + _MONTHS + r"(?:\s+\d{1,2})?(?:,)?\s+(?:19|20)\d{2}\b|\b(?:in|by|since|until)\s+((?:19|20)\d{2})\b", re.IGNORECASE)


def _date_of(text: str) -> str:
    """'February 2022', 'late March 2023', or a year after in/by/since ('2014'), exactly as the narration says it; else ''."""
    from .narration_read import _COMPARISON_YEAR

    text = text or ""
    # 'the largest warship lost since 1982' compares with a year: no date card (Moskva 044 showed a '1982' card)
    m = next((x for x in _DATE.finditer(text) if not _COMPARISON_YEAR.search(text[:x.end()])), None)
    if not m:
        return _day_month_of(text)
    return m.group(2) if m.group(2) else m.group(0).strip(" ,")


_DAY_ORD = {w: i for i, w in enumerate(("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth "
                                    "sixteenth seventeenth eighteenth nineteenth twentieth").split(), 1)}
_DAY_ORD.update({"thirtieth": 30, "thirty first": 31, "thirty-first": 31})
_DAY_ORD.update({f"twenty{sep}{w}": 20 + n for w, n in list(_DAY_ORD.items()) if n < 10 for sep in (" ", "-")})
_DAY_ORD_RX = "|".join(sorted((re.escape(k) for k in _DAY_ORD), key=len, reverse=True))
_DAY_MONTH = re.compile(r"\bthe\s+(" + _DAY_ORD_RX + r"|\d{1,2}(?:st|nd|rd|th))\s+of\s+" + _MONTHS + r"\b|\b" + _MONTHS + r"\s+(\d{1,2})(?:st|nd|rd|th)?\b(?!\s*,?\s*(?:19|20)\d{2})"
                        r"|\b(\d{1,2})(?:st|nd|rd|th)?\s+" + _MONTHS + r"\b(?!\s*,?\s*(?:19|20)\d{2})", re.IGNORECASE)


def _day_month_of(text: str) -> str:
    """A day and month with no year, as narrators say them ('on the twenty fifth of April', 'May 21', '21 May') -> '25 April'; else ''.
    (owner, 2026-11-17: the Falklands script dated every event this way and every CSV date card fell back to text.)"""
    m = _DAY_MONTH.search(text or "")
    if not m:
        return ""
    if m.group(1):
        w = m.group(1).lower()
        day, month = (_DAY_ORD.get(w) or int(re.sub(r"\D", "", w))), m.group(2)
    elif m.group(3):
        day, month = int(m.group(4)), m.group(3)
    else:
        day, month = int(m.group(5)), m.group(6)
    return f"{day} {month.capitalize()}" if 1 <= day <= 31 else ""


def _after_date(text: str, date: str) -> str:
    """The narration's words after the date ('In February 2022, Russian columns advanced ...' -> 'Russian columns advanced ...'), 3-6 words;
    the words before it when the date ends the sentence; never the date again."""
    i = text.lower().find(date.lower())
    rest = text[i + len(date):] if i >= 0 else text
    dm = _DAY_MONTH.search(text) if i < 0 else None
    if dm:                                         # a spoken date ('on the twenty fifth of April'): the words after it
        rest = text[dm.end():]
        if len(rest.strip(" ,;:.-").split()) < 3:
            rest = re.sub(r"\b(?:on|in|by)\s*$", "", text[:dm.start()].strip(" ,")).strip(" ,")
    h = _phrase_or_lead(rest.strip(" ,;:.-"))
    if not h and i > 0:
        h = _phrase_or_lead(re.sub(r"\b(in|by|since|until|on)\s*$", "", text[:i].strip(" ,"), flags=re.IGNORECASE))
    return "" if date.lower() in h.lower() else h


def _quote_of(sent: Any) -> Optional[Dict[str, Any]]:
    """The quoted words and their speaker when the sentence quotes someone (never a paraphrase shown as a quote)."""
    q = getattr(sent, "quote", None)
    if q is not None and getattr(q, "text", "").strip():
        return {"quote": q.text.strip(), "speaker": getattr(q, "speaker", "") or ""}
    m = re.search(r"[\"\u201c]([^\"\u201d]{6,220})[\"\u201d]", sent.text or "")
    return {"quote": m.group(1).strip(), "speaker": ""} if m else None          # one motion graphic holds at most this long; a longer empty stretch gets the next one


def _key_words(text: str, n: int = 2) -> List[str]:
    ws = [w.strip(".,;:!?'\"()") for w in text.split()]
    ws = [w for w in ws if len(w) >= 5 and w.lower() not in _STOP]
    return sorted(ws, key=len, reverse=True)[:n]


def _motion_options(sent: Any, h: str) -> List[Tuple[str, Dict[str, Any]]]:
    """Full-frame motion graphics (cards_motion) the sentence supports; the words are always the narration's own."""
    text = sent.text.strip()
    out: List[Tuple[str, Dict[str, Any]]] = []
    if _AIR.search(text):
        out.append(("kit_radar", {"label": h}))
    # any sentence can be a page in the file; one that names a report, plan or decision most of all. Not when the "title" is the whole long
    # sentence: the page would be a heading cut off by its own edge ('... INDEPENDENT MAPS S…')
    if len(text) <= 220 and len(h.split()) <= 9:
        figure = [w.strip(".,;:!?\"'()") for w in text.split() if re.search(r"\d", w) and not re.fullmatch(r"(?:19|20)\d\d\W*", w)][:1]
        out.append(("kit_dossier", {"title": h, "body": text if text.upper() != h.upper() else "", "mark": figure or _key_words(text, 1)}))
    items = _items(text)       # a keyword card only for a real list in the sentence (render 050: 'WITHDREW / RUSSIAN / COUNTRY' from names)
    if items:
        out.append(("kit_keywords", {"items": [i[:1].upper() + i[1:] for i in items], "title": h if len(h.split()) <= 6 else ""}))
    q = _quote_of(sent)
    if q:
        out.insert(0, ("kit_quote", q))
    dt = _date_of(text)
    if dt:
        out.insert(0, ("kit_datecard", {"date": dt, "sub": _after_date(text, dt)}))
    out.append(("kit_kinetic", {"text": h, "key": _key_words(h, 2)}))
    if not _DOC.search(text):                       # ties go to the first: the file page leads only for a report, plan or decision
        out.sort(key=lambda o: o[0] == "kit_dossier")
    return out


SIDE_CARDS = {"institution_card", "figure_card", "equipment_card", "stat_number"}   # panels drawn beside a clip (cards.py)


def _side_card(kind: str) -> bool:
    """A panel drawn to sit beside a clip: on the bare plate it leaves most of the screen empty. Labels (chapter, kicker, tags) are not."""
    return kind in SIDE_CARDS


def _give_way(plan: Any, full: Layer) -> None:
    """Side cards under a full-frame graphic placed on the plate are trimmed to the time outside it, or dropped when under 2 s remain."""
    keep = []
    for x in plan.layers:
        if _side_card(x.kind) and x.start < full.end and x.end > full.start:
            if full.start - x.start >= 2.0:
                x.end = fr(full.start)
            elif x.end - full.end >= 2.0:
                x.start = fr(full.end)
            else:
                continue
        keep.append(x)
    plan.layers[:] = keep


TEXT_FILL_MAX_S = 3.0        # a full-frame text card made from one line (owner 2026-11-30: 9 s of 'IN JUST A FEW DAYS' was garbage)
LIB_FILL_MIN_S = 2.5         # a gap at least this long is offered a War library clip of the line's kind first
LIB_FILL_MAX_S = 6.0


_LIB_LOOSE = {"line", "power", "open", "field", "end", "world", "part"}   # 'front line' is no power line, 'open fields' no field shot
_LIB_VIEWS: Dict[str, Dict[str, Any]] = {}   # library clip path -> its subject view (library._clip_view), for line_fits


def _library_pool() -> Optional[List[Tuple[str, str, float]]]:
    """(path, subject, seconds) of the reviewed, steady War library clips; None when there is no library on this computer."""
    try:
        from . import library as LIB
        lib = LIB.root(None)
        if not Path(lib).is_dir():
            return None
        out = []
        clips = [c for c in LIB.usable_clips(LIB.load(lib), lib) if not c.get("ai_generated") and (Path(lib) / str(c["file"])).is_file()]
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(4) as ex:         # the first film on a computer measures the clips; later ones read the kept results
            calm = list(ex.map(lambda c: LIB.steady(Path(lib) / str(c["file"])), clips))
        for c, ok in zip(clips, calm):
            if ok:
                p = Path(lib) / str(c["file"])
                out.append((str(p), str(c.get("subject") or ""), float(c.get("duration") or _clip_seconds(str(p)) or 0.0)))
                _LIB_VIEWS[str(p)] = LIB._clip_view(c)
        return out
    except Exception:  # noqa: BLE001 - no library: the motion graphics fill as before
        return None


def _library_fill(pool: Sequence[Tuple[str, str, float]], text: str, used: set, near: str = "") -> Optional[Tuple[str, float]]:
    """A library clip of the line's kind; when those are used up, one of the kind the lines around it talk about (`near`)."""
    from . import library as LIB
    subs = LIB.fallback_subjects(text)
    subs += [x for x in LIB.fallback_subjects(near) if x not in subs]
    for sub in subs:
        for path, s, ln in pool:
            if s == sub and path not in used and ln >= LIB_FILL_MIN_S + 0.3:
                used.add(path)
                return path, ln
    # test 8 (2026-12-01): those few rules named nothing in "Ukrainian soldiers broke through the front line", so typed text stayed on a
    # plate with 150 clips unused. The library's own matcher: a clip whose subject is a word of the line, else of the lines around it.
    own_side = LIB._side(LIB._tokens(text))
    for words in (text, near):
        terms = LIB.line_terms(words) - _LIB_LOOSE
        side = own_side or LIB._side(LIB._tokens(words))
        if not terms:
            continue
        best = None
        for path, _s, ln in pool:
            v = _LIB_VIEWS.get(path)
            if v is None or path in used or ln < LIB_FILL_MIN_S + 0.3:
                continue
            if side and v["side"] and not (side & v["side"]):
                continue                              # Ukrainian soldiers never stand in for a Russian line
            if not LIB.line_fits(v, terms):
                continue
            core = [t for t in v["subject"] if t not in LIB._ACTIONS and t not in LIB._SIDES and t not in LIB._PLAIN]
            hit = sum(1 for t in core if t in terms)
            miss = len(core) - hit                    # 'defence' alone does not make an air-defence launcher a defence-ministry clip
            score = (hit * 3 - miss * 2 + len({w for w in v["words"] if w in terms}), -len(core))
            if hit and miss > hit:
                continue
            if best is None or score > best[0]:
                best = (score, path, ln)
        if best is not None and best[0][0] > 0:
            used.add(best[1])
            return best[1], best[2]
    return None


def _no_empty_stretch(plan: Any, rows: Sequence[Dict[str, Any]], cat: Any, log_by_no: Dict[str, Any], counts: Dict[str, int], notes: List[str],
                      motion: bool = True) -> None:
    """Rule 11: wherever no footage is on screen, the plain backdrop is never what the viewer sees. Since 2026-11-07 (the owner: "we can use
    graphics instead of that") every free stretch of the plate is covered by full-frame motion graphics (kinetic type, dossier, radar,
    numbered keywords: cards_motion) made from the sentence spoken there, the least used kind first. motion=False keeps the old small tag.
    Where nothing truthful exists the stretch is logged, never filled with invention."""
    total = max((r["_end"] for r in rows), default=0.0)
    plate: List[Tuple[float, float]] = []
    cur = 0.0
    for sh in sorted(plan.shots, key=lambda s: s.start):
        if sh.start - cur > 0.04:
            plate.append((cur, sh.start))
        cur = max(cur, sh.end)
    if total - cur > 0.04:
        plate.append((cur, total))
    busy = _Busy(plan.layers)
    used: Dict[str, int] = {}
    last = ""
    flip = 0
    need = 2.0 if motion else 3.6
    side = tuple(sorted({k for _s, _e, k in busy.items if _side_card(k)}))
    lib_pool = _library_pool() if motion and plate else None
    lib_used: set = {str(sh.path) for sh in plan.shots}
    for g0, g1 in plate:
        t = g0
        while g1 - t >= need:
            # a side card (an institution, a figure, a number box) on the bare plate is not a screen: the full-frame graphic made from the
            # same line takes the stretch and the side card gives way (render 050 review: cards on an empty field). Before Stage B a clip of
            # anything played under such a card; arbitrary returns are gone (_broll_returns), so the stretch is composed here.
            slot = busy.free(t, g1, need, margin=0.0, ignore=("shot_headline",) + (side if motion else ()))
            if slot is None:
                break
            w0 = slot[0]
            row = next((r for r in rows if r["_start"] - 0.01 <= w0 < r["_end"]), None)
            if row is None:                       # the plate after the last scene: the scene before it speaks there
                row = next((r for r in reversed(rows) if r["_start"] <= w0 + 0.01), None)
            h, sent = "", None
            if row:
                A2 = S.analyze_scene(str(row.get("text") or ""), cat, row.get("words"), row["_start"], row["_end"])
                sent = next((x for x in A2.sentences if A2.time_at(x.span[0]) - 0.2 <= w0 + 0.6 <= A2.end_time_of(x.span) + 0.6), A2.sentences[-1] if A2.sentences else None)
                h = _phrase_or_lead(sent.text) if sent is not None else ""
            dec = log_by_no.get(str(row["_no"])) if row else None
            if not h or dec is None:
                notes.append(f"nothing truthful to show at {w0:.1f}s")
                if dec is not None:
                    dec.flags.append("dir:empty_stretch")
                t = w0 + need
                continue
            if motion and lib_pool is not None and slot[1] - w0 >= LIB_FILL_MIN_S and row is not None:
                pick = _library_fill(lib_pool, str(row.get("text") or ""), lib_used)
                if pick is not None:
                    # Kharkiv test (2026-11-30): a 3.5 s clip ran out and 'IN JUST A FEW DAYS' held a bare plate for 9 s. A clip of the line's kind
                    # (the War library's reviewed footage, labelled illustrative, once per film) plays before any text-only card.
                    path, clen = pick
                    b = fr(min(slot[1], w0 + min(clen - 0.2, LIB_FILL_MAX_S)))
                    plan.shots.append(Shot(path, fr(w0), b, 0.0))
                    plan.layers.append(Layer("kit_badge", fr(w0 + 0.3), fr(max(w0 + 0.3, b - 0.2)), {"kind": "illustrative"}, dim=False))
                    busy.add(fr(w0), b, "library_fill")
                    if dec is not None:
                        dec.flags.append("dir:library_fill")
                    counts["library_fill"] = counts.get("library_fill", 0) + 1
                    t = b
                    continue
            if motion and row is not None and slot[1] - w0 >= 3.0:
                rich = _rich_for(row, cat)
                if rich is not None and not any(ly.kind == rich.kind and abs(ly.start - w0) < RICH_REPEAT_S for ly in plan.layers):
                    # the owner rejected typed-text fillers: a rich graphic the sentence supports (or its map) takes the empty stretch
                    rich.start, rich.end = fr(w0), fr(min(slot[1], w0 + max(4.0, min(9.0, rich.end - rich.start))))
                    rich.params = dict(rich.params or {}, fill=True)
                    _give_way(plan, rich)
                    plan.layers.append(rich)
                    busy.add(rich.start, rich.end, rich.kind)
                    if dec is not None:
                        dec.flags.append("dir:rich_fill")
                    counts["rich_fill"] = counts.get("rich_fill", 0) + 1
                    t = rich.end
                    continue
            if motion:
                room = slot[1] - w0
                span = room if room <= TEXT_FILL_MAX_S else TEXT_FILL_MAX_S      # last resort: a text card holds 3 s, never 9 s of the same words
                opts = _motion_options(sent, h)
                opts.sort(key=lambda o: (o[0] == last, used.get(o[0], 0)))
                kind, params = opts[0]
                params = dict(params, seed=int(row["_no"]) if str(row["_no"]).isdigit() else 0)
                ly = Layer(kind, fr(w0), fr(w0 + span), params, dim=False)
                used[kind] = used.get(kind, 0) + 1
                last = kind
                why, rule = f"no footage here: {kind} from the narration", "motion_fill"
            else:
                a = fr(w0 + 0.6)
                ly = Layer("kit_tag", a, fr(a + 3.2), {"text": h, "pos": "top-left" if flip % 2 == 0 else "lower-left", "style": "hook"}, dim=False)
                flip += 1
                why, rule = "no footage here, the narration's own words as a tag", "fallback_tags"
            if motion:
                _give_way(plan, ly)
            plan.layers.append(ly)
            busy.add(ly.start, ly.end, ly.kind)
            dec.flags.append("dir:" + ("motion_fill" if motion else "fallback_tag"))
            dec.candidates.append({"kind": ly.kind, "score": 0.0, "reason": "direction: " + why, "accepted": True, "start": ly.start, "end": ly.end})
            counts[rule] = counts.get(rule, 0) + 1
            t = ly.end



# ------------------------------------------------------------------------------------------------ CSV graphic column ------------------
# The owner (2026-11-07): "we can add graphics through csv too". A scenes CSV may name the graphic for a scene in its `graphic` column.
# The graphic is built from that scene's own narration (never from words the CSV adds), placed first, and wins over what the planner
# put in the same seconds. When the sentence cannot support it (no number for `number`, no place for `map`), the scene keeps the
# automatic choice and the plan log says why.
CSV_GRAPHIC = {"map": "map", "number": "number", "stat": "number", "figure": "number", "compare": "compare", "versus": "compare",
               "equipment": "equipment", "weapon": "equipment", "speaker": "speaker", "person": "speaker", "quote": "quote",
               "timeline": "timeline", "dates": "timeline", "facility": "facility", "site": "facility", "date": "date", "list": "list", "icons": "icons", "kinetic": "kinetic",
               "text": "kinetic", "dossier": "dossier", "document": "dossier", "radar": "radar", "keywords": "keywords", "title": "title",
               "chapter": "chapter", "bignum": "number", "big number": "number", "institution": "institution", "organisation": "institution",
               "organization": "institution", "supply": "supply", "supply chain": "supply", "logistics": "supply", "sticker": "sticker",
               "steps": "steps", "chips": "steps", "route": "route", "situation map": "route", "claim": "claim", "source": "source",
               "evidence": "source", "ratio": "ratio", "scale": "scale", "flag": "flag", "stamp": "stamp", "speaker card": "speaker_card",
               "name": "speaker_card", "lower third": "speaker_card", "auto": "", "none": "", "": "",
               "chart": "chart", "bar chart": "chart", "bars": "chart", "percent": "chart", "percentage": "chart", "line chart": "chart",
               "graph": "chart", "donut": "chart", "article": "article", "news": "article", "news article": "article", "screenshot": "article",
               "report page": "article", "flyover": "flyover", "fly-over": "flyover", "drone": "flyover", "missile": "flyover", "aircraft": "flyover",
               "satellite": "satellite", "before after": "satellite", "before/after": "satellite", "satellite image": "satellite",
               "front line": "map", "frontline": "map", "capture": "map", "advance": "map", "retreat": "map", "territory": "map",
               "locator": "locator", "inset map": "locator", "minimap": "locator", "mini map": "locator",
               "document page": "article", "strategic": "map", "strategic site": "map",
               "label": "bc_label", "keyword": "bc_label", "keyword label": "bc_label", "caption": "bc_caption", "quote box": "bc_caption",
               "caption box": "bc_caption", "big word": "bc_bigword", "bigword": "bc_bigword", "big figure": "bc_bigword",
               "chain": "chain", "icon chain": "chain", "counts": "chain", "tally": "chain", "in 24 hours": "chain",
               "animated map": "satmap", "satellite map": "satmap", "sat map": "satmap", "satmap": "satmap", "strait": "satmap",
               "crossing": "satmap", "strait map": "satmap",
               "range": "range", "range ring": "range", "range map": "range", "reach": "range", "strike range": "range",
               "counter": "counter", "rise": "counter", "rising number": "counter", "from to": "counter", "growth": "counter",
               "forces": "forces", "side by side": "forces", "force comparison": "forces", "order of battle": "forces",
               "quote map": "satquote", "quote over map": "satquote", "satellite quote": "satquote"}
_PLANNER_KINDS = {"number": ("number", "compare"), "compare": ("compare", "split"), "equipment": ("equipment", "split"), "speaker": ("figure",),
                  "timeline": ("timeline",), "institution": ("institution",), "source": ("evidence",),
                  "claim": ("evidence", "figure")}   # a leader's claim with no outlet line: the claimant's portrait card carries it
CSV_MAX_S, CSV_MIN_S = 8.0, 3.0
LIGHT_ASKS = {"kinetic", "keywords", "radar", "dossier", "sticker"}    # label / big word / caption: a figure or words over the playing clip, kept
RICH_PANEL_KINDS = ("number", "compare", "split", "equipment", "figure", "timeline", "institution", "evidence")
TEXT_CARD_KINDS = {"kit_title", "kit_datecard", "kit_kinetic", "kit_keywords"}
TEXT_CARD_MAX_S = 4.5


def _planner_layer(r: Dict[str, Any], cfg: Dict[str, Any], cat: Any, want: Sequence[str]) -> Optional[Layer]:
    """The planner's own card for this scene, of the wanted kind, regardless of spacing (the CSV asked for it)."""
    from . import planner as P

    A = S.analyze_scene(str(r.get("text") or ""), cat, r.get("words"), r["_start"], r["_end"])
    ctx = P._Ctx(scene=r, A=A, cfg=cfg, catalog=cat, assets={}, start=r["_start"], end=r["_end"], has_words=bool(r.get("words")),
                 seen_equipment={}, footage_verified=False)
    cands = [c for c in P.build_candidates(ctx) if c.code == "" and c.kind in want]
    if not cands:
        return None
    c = sorted(cands, key=lambda c: (want.index(c.kind), -c.score))[0]
    params = dict(c.params)
    params.pop("image_record", None)
    return Layer(P.LAYER_KIND[c.kind], c.start, c.end, params, dim=c.kind not in P.NO_DIM)


_STILL_EXT = (".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff")


def _still_of(r: Dict[str, Any]) -> str:
    """The row's own picture: a still attached as footage (the renderer turns it into '<image>.war.mp4'; the card wants the image)."""
    f = str(r.get("footage") or "")
    if f.lower().endswith(".war.mp4"):                       # still_to_clip names it <stem>.war.mp4
        base = f[:-len(".war.mp4")]
        for ext in _STILL_EXT + tuple(e.upper() for e in _STILL_EXT):
            if Path(base + ext).is_file():
                return base + ext
    if f.lower().endswith(_STILL_EXT):
        return f
    lp = str((r.get("footage_meta") or {}).get("local_path") or "")
    return lp if lp.lower().endswith(_STILL_EXT) else ""


TITLE_WHOLE_W = 10


# ------------------------------------------------------------------------------------------------ facility card (2026-11-12) ----------
# Owner: "the Iskander card is very good" + "we need images too". A refinery / plant / port the narration describes gets the same photo + facts
# card (lay_equipment_hero). Every fact row is the narration's own words (operator, owner, capacity, what it makes, its rank); the picture is
# the row's own image (a Flow illustration, credited and chipped ILLUSTRATIVE) or the card keeps its labelled silhouette.
_FAC_ROLE = [(r"\brefiner", "Oil refinery"), (r"\b(port|terminal)", "Oil export port"), (r"\bpumping station", "Oil pumping station"),
             (r"\b(plant|factory)\b", "Industrial plant"), (r"\bdepot", "Fuel depot")]


def facility_facts(text: str, name: str = "") -> Optional[Dict[str, Any]]:
    """{name, role, operator, specs} from the line's own words, or None when it names no facility and no fact about one."""
    t = " ".join(str(text or "").split())
    low = t.lower()
    role = next((lab for rx, lab in _FAC_ROLE if re.search(rx, low + " " + name.lower())), "")
    if re.search(r"\b(explosives?|rocket fuel|propellant|defen[cs]e)\b", low) and role in ("", "Industrial plant"):
        role = "Defence plant"
    nm = name.strip()
    if not nm:
        m = re.search(r"\b(?:the\s+)?([A-Z][\w-]+(?:\s+(?:plant|refinery|port))?)\s+(?:is run by|belongs to|is owned by)", t) or \
            re.search(r"\bport zone of\s+([A-Z][\w-]+)", t) or re.search(r"\b(?:the\s+)?([A-Z][\w-]+)\s+(?:oil\s+)?(?:refinery|plant|port)\b", t)
        nm = m.group(1) if m else ""
    specs: List[Dict[str, str]] = []
    m = re.search(r"\b(?:is run by|is owned by|owned by|run by)\s+([A-Z][\w-]+(?:\s+[A-Z][\w-]+)?)", t)
    if m:
        specs.append({"label": "Operator", "value": m.group(1)})
    m = re.search(r"\bbelongs to\s+([A-Z][\w-]+)", t)
    if m:
        specs.append({"label": "Owner", "value": m.group(1)})
    m = re.search(r"capacity of (?:up to )?([\d.,]+ (?:million|billion)?\s*tonnes)", t)
    if m:
        specs.append({"label": "Capacity", "value": m.group(1) + " a year" if "a year" in low else m.group(1)})
    m = re.search(r"\b(?:it is|is)\s+(Russia's [a-z-]+ largest [a-z]+)", t)
    if m:
        specs.append({"label": "Rank", "value": m.group(1)[0].upper() + m.group(1)[1:]})
    m = re.search(r"\bmakes ([a-z ,]+?)(?:,|\.|$| including)", t)
    if m:
        specs.append({"label": "Makes", "value": m.group(1).strip()})
    m = re.search(r"\bone of Russia's key ([a-z ]+?)(?:\.|,|$)", t)
    if m:
        specs.append({"label": "Role", "value": "Key " + re.sub(r"s$", "", m.group(1).strip())})
    if not nm or not (role or specs):
        return None
    if role and role.split()[-1].lower() not in nm.lower() and not nm.lower().endswith(("plant", "refinery", "port")):
        nm = f"{nm} {role.split()[-1].lower()}"
    return {"name": nm, "role": role, "operator": "Russia", "specs": specs[:4]}


def _facility_layer(r: Dict[str, Any], full: Callable[[str, Dict[str, Any]], Layer]) -> Tuple[Optional[Layer], str]:
    f = facility_facts(str(r.get("text") or ""), str(r.get("subject") or ""))
    if f is None:
        return None, "the line names no facility and no fact about one"
    img = next((x.strip() for x in str(r.get("images") or "").split("|") if x.strip() and Path(x.strip()).is_file()), "")
    p = dict(f, class_label=f["role"] or "Facility", role="", image=img or None, image_credit=("AI illustration · Google Flow" if img else ""), confidence="stated",
             status="illustrative" if img else "attributed", source="the narration", icon="")
    return full("lay_equipment_hero", p), ""


def _csv_layer(kind: str, r: Dict[str, Any], cfg: Dict[str, Any], cat: Any) -> Tuple[Optional[Layer], str]:
    text = str(r.get("text") or "")
    A = S.analyze_scene(text, cat, r.get("words"), r["_start"], r["_end"])
    sents = A.sentences or []
    seed = int(r["_no"]) if str(r["_no"]).isdigit() else 0
    h = _phrase_or_lead(sents[0].text) if sents else ""
    full = lambda k, p: Layer(k, r["_start"], r["_end"], dict(p, seed=seed), dim=(k in DIM))   # noqa: E731
    if kind == "facility":
        return _facility_layer(r, full)
    if kind in ("compare", "number") or kind in LIGHT_ASKS:
        # 2026-11-16 owner ("these are the rich graphics I like"): a compare / number ask on a sentence that gives two sides' figures or a
        # figure at two times is the side-by-side forces card or the rising counter, not a plain stat panel
        from . import graphics_ref as GR

        for sent in sents:
            f = GR.forces_of(sent.text, _STICKERS)
            if f:
                return full("kit_forces", f), ""
            c = GR.counter_of(sent.text)
            if c:
                return full("kit_counter", c), ""
        if kind == "compare":           # 2026-11-18: the looser readings too ('about twenty were hit, around ten of them destroyed')
            for sent in sents:
                c = GR.pair_counter_of(sent.text, _STICKERS)
                if c:
                    return full("kit_counter", c), ""
    if kind in LIGHT_ASKS:
        # The owner (2026-11-10): the rich panels must show up every time the narration supports one. A light text ask (kinetic words, a
        # big word, a caption ...) on a sentence that carries a stat, a comparison, a weapon type, a person, dates or a cited source gets
        # that rich panel instead.
        rich = _planner_layer(r, cfg, cat, RICH_PANEL_KINDS)
        if rich is not None:
            return rich, ""
        from . import graphics_lib as GL

        for sent in sents:
            ch = GL.chart_of(sent.text, sent.numbers)
            if ch:
                return full("kit_chart", ch), ""
    if kind in _PLANNER_KINDS:
        ly = _planner_layer(r, cfg, cat, _PLANNER_KINDS[kind])
        if ly is None and kind == "number":       # a figure the parser could not pair with its referent: labelled with the narration's next words
            from . import planner as P

            for sent in sents:
                ctx = P._Ctx(scene=r, A=A, cfg=cfg, catalog=cat, assets={}, start=r["_start"], end=r["_end"], has_words=bool(r.get("words")),
                             seen_equipment={}, footage_verified=False)
                c = P._loose_number(ctx, sent, sent.numbers)
                if c is not None:
                    ly = Layer("stat_number", c.start, c.end, dict(c.params), dim=True)
                    break
        if ly is not None:
            return ly, ""
        fallback = {"compare": "compare_kit", "claim": "stamp", "route": "map", "number": "number_raw", "source": "source_doc"}.get(kind)
        if fallback is None:
            return None, f"the narration has nothing for a {kind} card"
        kind = fallback          # versus/ratio card, CLAIMED stamp, or the places on the tactical map
    if kind == "route":
        kind = "map"                              # the tactical map draws the movement the sentence states (from a country too)
    if kind == "number_raw":                      # the script states a figure: it is shown as the script says it, labelled with its own words
        for sent in sents:
            nums = [n for n in sent.numbers if not n.is_year]
            if len(nums) >= 2 and re.search(r"\bfrom\b.*\bto\b", sent.text[nums[0].span[0] - 12:nums[1].span[1]], re.IGNORECASE):
                def lab_(n):
                    w = re.findall(r"[\w'’-]+", sent.text[n.span[1]:n.span[1] + 40])[:2]
                    return " ".join(w) if w and w[0].lower() in ("in", "by", "on", "at", "during", "per", "a") else (n.unit or " ".join(w))
                return full("kit_versus", {"a": nums[0].raw, "a_label": lab_(nums[0]), "b": nums[1].raw, "b_label": lab_(nums[1]), "title": ""}), ""
            for n in sent.numbers:
                if n.is_year:
                    continue
                after = re.findall(r"[\w'’-]+", sent.text[n.span[1]:n.span[1] + 60])[:4]
                lab = (n.unit if n.unit and n.unit != "%" else " ".join(after)).strip()
                return full("kit_bignum", {"value": n.raw, "label": lab.upper(), "sub": n.period or "", "colour": "yellow", "count": False}), ""
        return None, "no figure in the narration"
    if kind == "source_doc":                      # a named report / study / outlet: its document page with what it found highlighted
        m = re.search(r"\b(?:report|study|assessment|analysis|investigation|survey)\s+(?:by|from|of)\s+(?:the\s+)?([A-Z][\w'’&.-]*(?:\s+(?:for|of|the|and|on|[A-Z][\w'’&.-]*))*?)"
                      r"(?=\s+(?:found|said|says|showed|shows|concluded|estimated|reported|warned)\b|[,.])", text) or \
            re.search(r"\baccording to\s+(?:the\s+)?([A-Z][\w'’&.-]*(?:\s+[A-Z][\w'’&.-]*){0,5})", text)
        if m:
            hl = re.split(r"\b(?:found|said|says|showed|shows|concluded|estimated|reported|warned)\b\s*(?:that\s+)?", text, maxsplit=1)
            hl_ = (hl[1] if len(hl) > 1 else text).strip().rstrip(".")
            return full("lay_document", {"outlet": m.group(1).strip(), "text": text, "highlight": hl_, "quote": " ".join(hl_.split()[:12])}), ""
        return None, "no named report or outlet"
    if kind in ("bc_label", "bc_caption", "bc_bigword"):     # broadcast overlays the CSV asks for, from the sentence's own words
        from . import broadcast as _bc

        for sent in sents:
            if kind == "bc_label":
                lab = _bc._label_of(sent, text)
                if lab and not _bc.place_label_fits(sent, text, lab[0], r.get("footage_meta"), r.get("footage")):
                    lab = None                         # a place name over a clip of somewhere else reads as a wrong location tag
                if lab:
                    a = max(r["_start"], A.time_at(lab[1]) - 0.1)
                    return Layer("bc_label", a, min(r["_end"] + 0.4, a + 2.8), {"text": lab[0], "sub": lab[2]}, dim=False), ""
            elif kind == "bc_caption":
                cap = _bc._caption_of(sent, text)      # reported or quoted words only: never a sentence cut at 14 words
                if cap:
                    a = A.time_at(sent.span[0]) + 0.2
                    return Layer("bc_caption", a, min(r["_end"] + 0.3, a + min(5.0, max(2.6, len(cap.split()) * 0.36))),
                                 {"text": cap.rstrip("."), "quote": sent.quote is not None}, dim=False), ""
            else:
                bw = _bc._bigword_of(sent)
                if bw:
                    a = max(r["_start"], A.time_at(bw[2]) - 0.15)
                    return Layer("bc_bigword", a, min(r["_end"] + 0.3, a + 2.6), {"text": bw[0], "sub": bw[1], "accent": "yellow"}, dim=False), ""
        # 'big word' is a figure; a sentence without one no longer shows its first three words ('Every damaged industrial', render 048)
        return None, f"the narration has nothing for a {kind[3:]}"
    if kind == "locator":
        for sent in sents:
            from . import maps_tactical as _mt

            pts = [p_ for p_ in (_mt.resolve_place(e.name)[0] for e in _places(sent)) if p_][:2]
            if pts:
                lat0, lon0 = sum(p_["lat"] for p_ in pts) / len(pts), sum(p_["lon"] for p_ in pts) / len(pts)
                return Layer("map_inset", r["_start"], min(r["_end"], r["_start"] + 5.0),
                             {"pins": [{"lat": p_["lat"], "lon": p_["lon"], "label": p_["name"], "start": 0.4 + 0.3 * i} for i, p_ in enumerate(pts)],
                              "pos": "tr", "width": 320, "frame": [lon0 - 5.5, lat0 - 3.0, lon0 + 5.5, lat0 + 3.0]}, dim=False), ""
        return None, "no place named"
    if kind == "map":
        for sent in sents:
            pl, co = _places(sent), _countries(sent, as_place=True)
            p = _tac_params(sent, pl, co, False) if pl else (_tac_params(sent, [], co, True) if co else {})
            if p:
                return Layer("tac_map", r["_start"], r["_end"], _narrate_map(p, text, A, r["_start"], _countries_in(A)), dim=False), ""
        return None, "no place or country named"
    if kind in ("range", "counter", "forces", "satquote"):
        want = {"range": "sat_range", "counter": "kit_counter", "forces": "kit_forces", "satquote": "sat_quote"}[kind]
        for sent in sents:
            for k_, prm in _ref_options(sent, sents):
                if k_ == want:
                    return full(want, prm), ""
        return None, {"range": "no stated reach (km / miles) from a place the map can locate",
                      "counter": "no figure that rose or fell 'from X to Y'",
                      "forces": "not two named sides with counts of the same thing",
                      "satquote": "no quoted words with a place or country in the scene"}[kind]
    if kind in ("chain", "satmap"):
        from . import graphics_ref as GR

        for sent in sents:
            c = GR.chain_of(sent.text, _STICKERS) if kind == "chain" else _sat_of(sent)
            if c:
                return full("kit_chain" if kind == "chain" else "sat_map", c), ""
        return None, ("fewer than two counted things the icon set can draw" if kind == "chain"
                      else "no known strait / gap, and not two locatable places with a distance or crossing word")
    if kind in ("chart", "article", "flyover", "satellite"):
        from . import graphics_lib as GL

        if kind == "chart":
            for sent in sents:
                c = GL.chart_of(sent.text, sent.numbers)
                if c:
                    return full("kit_chart", c), ""
            return None, "fewer than three labelled figures (or two dated percentages) in the narration"
        if kind == "article":
            for sent in sents:
                a = GL.article_of(sent)
                if a:
                    return full("lay_document", dict(a, image=_still_of(r) or None)), ""
            return full("lay_document", {"text": text, "highlight": h, "quote": h, "image": _still_of(r) or None}), ""
        if kind == "flyover":
            f = GL.flyover_of(text) or next(({"name": n, "label": m.group(0).upper(), "count": 1} for rx, n in GL._FLY_NAMES
                                             for m in [re.search(rx, text, re.IGNORECASE)] if m), None)
            if f:
                return Layer("kit_flyover", r["_start"], min(r["_end"], r["_start"] + 4.0), f, dim=False), ""
            return None, "no drone, missile or aircraft named"
        imgs = [x.strip() for x in str(r.get("images") or "").split("|") if x.strip()]
        fm = r.get("footage_meta") or {}
        if not imgs and _still_of(r) and not (fm.get("ai_generated") or fm.get("kind") == "generated"):
            imgs = [_still_of(r)]          # never an AI picture: test 4 (2026-11-30) showed a Flow bunker labelled SATELLITE IMAGE
        d0 = _date_of(text)
        place = next((e.name for sent in sents for e in _places(sent)), "")
        if len(imgs) >= 2:
            return full("lay_satellite", {"before": imgs[0], "after": imgs[1], "caption": h, "after_date": d0 or "AFTER", "place": place}), ""
        if len(imgs) == 1:
            return full("lay_satellite", {"before": imgs[0], "after": imgs[0], "single": True, "caption": h, "after_date": d0 or "", "place": place}), ""
        return None, "a satellite card needs an image: the row's images column (before|after, or one file) or a local still"
    if kind == "quote":
        for sent in sents:
            q = _quote_of(sent)
            if q:
                return full("kit_quote", q), ""
        return None, "no quoted words in the narration"
    if kind == "date":
        d = _date_of(text)
        return (full("kit_datecard", {"date": d, "sub": _after_date(text, d)}), "") if d else (None, "no date in the narration")
    if kind in ("compare_kit", "ratio"):
        from .map_build import ratio_of, versus_of

        for sent in sents:
            vs = versus_of(sent.text) if kind == "compare_kit" else None
            if vs:
                return full("kit_versus", dict(vs, title="")), ""
            rt = ratio_of(sent.text)
            if rt:
                return full("kit_bignum", {"value": rt["value"], "label": rt["label"].upper(), "sub": rt["sub"], "colour": "yellow", "count": False}), ""
        if kind == "compare_kit":
            for sent in sents:
                nums = [n for n in sent.numbers if not n.is_year]
                if len(nums) >= 2:
                    def lab(n):
                        w = re.findall(r"[\w'’-]+", sent.text[n.span[1]:n.span[1] + 50])[:3]
                        return n.unit if n.unit and n.unit != "%" else " ".join(w)
                    return full("kit_versus", {"a": nums[0].raw, "a_label": lab(nums[0]), "b": nums[1].raw, "b_label": lab(nums[1]), "title": ""}), ""
        return None, "no comparison or 'N in M' ratio stated"
    if kind == "scale":
        ms = _SCALE.search(text)
        if ms:
            nraw = ms.group(1).lower()
            n_ = int(nraw) if nraw.isdigit() else _NUMWORD.get(nraw, 0)
            if 2 <= n_ <= 20:
                return full("kit_scale", {"n": n_, "label": f"{n_} {ms.group(2).upper()} · SINGLE FILE", "bar": "pipe"}), ""
        return None, "no 'N soldiers in single file' count"
    if kind == "flag":
        from .cards_kit import FLAGS
        from .maps_tactical import G

        for sent in sents:
            for c in _countries(sent):
                f = G.find_country(c.name)
                if f is not None and f.iso in FLAGS:
                    return Layer("kit_flag", r["_start"], r["_start"] + 3.0, {"iso3": f.iso}, dim=False), ""
        return None, "no country with a flag in the set"
    if kind == "stamp":
        m = _CLAIM.search(text)
        if m:
            status = "unverified" if _UNVERIFIED.search(text) else "disputed" if _DISPUTED.search(text) else "claimed"
            return Layer("kit_stamp", r["_start"], min(r["_end"], r["_start"] + 4.5), {"status": status, "pos": "upper-right"}, dim=False), ""
        return None, "no claimed / unverified / denied wording"
    if kind == "speaker_card":
        from .map_build import speaker_of

        for sent in sents:
            spk = speaker_of(sent.text)
            if not spk:
                m = re.match(r"\W*([A-Z][\w'’-]+(?:\s+[A-Z][\w'’-]+){1,3}),\s+([^,.;]{3,60}),", sent.text)
                fig = getattr(sent, "intro_figure", None)
                if m:
                    spk = (m.group(1), m.group(2).strip())
                elif fig:
                    spk = (fig[0].name, str(fig[1]))
            if spk:
                return Layer("kit_speaker", r["_start"], min(r["_end"], r["_start"] + 4.0), {"name": spk[0], "role": spk[1]}, dim=False), ""
        return None, "no named person with a role"
    if kind == "chapter":
        from .map_build import chapter_of

        ch = chapter_of(sents[0].text) if sents else None
        if ch:
            return Layer("kit_chapter", r["_start"], r["_start"] + 3.6, {"label": ch[0], "sub": ch[1]}, dim=False), ""
        kind = "title"                            # not written as 'Chapter N': the cinematic title card instead
    if kind == "supply":
        nodes = _logistics_nodes(text)
        return (full("lay_logistics", {"title": "Supply chain", "nodes": nodes, "links": []}), "") if len(nodes) >= 2 else \
            (None, "fewer than two supply links named (fuel, rail, trucks, depots, ammunition ...)")
    if kind == "sticker":
        for rx, name, lab in _STICKERS:
            mm = re.search(rx, text, re.IGNORECASE)
            if mm:
                return Layer("kit_sticker", r["_start"], min(r["_end"], r["_start"] + 4.0),
                             {"name": name, "x": 0.68, "y": 0.46, "size": 260, "label": lab, "label_style": "tape"}, dim=False), ""
        return None, "nothing the sticker set can draw"
    if kind == "steps":
        for sent in sents:
            if len(_ORDINAL.findall(sent.text)) >= 2:
                segs = [s_.strip(" ,;") for s_ in re.split(r"\b(?:first|second|third|fourth)\b", sent.text, flags=re.IGNORECASE)[1:] if s_.strip(" ,;")]
                if 2 <= len(segs) <= 4:
                    chips = [{"title": f"{i + 1} · " + " ".join(sg.split()[:6]).rstrip(",."), "sub": "", "variant": ("red" if i == 0 else "dark")}
                             for i, sg in enumerate(segs)]
                    return Layer("kit_chips", r["_start"], r["_end"], {"chips": chips, "side": "right"}, dim=False), ""
        its = _items(text)
        if its:
            chips = [{"title": f"{i + 1} · {it}", "sub": "", "variant": ("red" if i == 0 else "dark")} for i, it in enumerate(its[:4])]
            return Layer("kit_chips", r["_start"], r["_end"], {"chips": chips, "side": "right"}, dim=False), ""
        return None, "no first/second/third steps or listed items"
    if kind == "title":
        from .map_build import chapter_of

        ch = chapter_of(sents[0].text) if sents else None
        th = h
        if sents and not ch:
            # a title the CSV asked for is never cut mid-thought (Moskva 2026-11-09: 'Do you think one ship changed' lost 'the war at sea?'):
            # a short sentence is shown whole, a longer one by its first whole clause
            whole = sents[0].text.strip().strip("\"'").rstrip(".")
            first = re.split(r"[,;:]\s+", whole, maxsplit=1)[0]
            if len(whole.split()) <= TITLE_WHOLE_W:
                th = whole
            elif len(first.split()) <= TITLE_WHOLE_W and len(first.split()) >= 3:
                th = first
        return (full("kit_title", {"text": ch[1] or ch[0], "sub": ch[0] if ch[1] else ""} if ch else {"text": th}), "") if (ch or th) else (None, "no words")
    if kind == "list":
        its = _items(text)
        if its:
            return full("kit_recap", {"items": [i[:1].upper() + i[1:] for i in its]}), ""
        kind = "keywords"
    if kind == "icons":
        found: List[Tuple[int, str, str]] = []
        for rx, name, _lab in _STICKERS:
            mm = re.search(rx, text, re.IGNORECASE)
            if mm and name not in [f[1] for f in found]:
                found.append((mm.start(), name, mm.group(0)))
        found.sort()
        if len(found) >= 2:
            return full("kit_icons", {"icons": [{"name": n, "label": w, "start": 0.3 + 0.5 * i} for i, (_p, n, w) in enumerate(found[:4])],
                                      "link": "", "title": _phrase(text)}), ""
        if found:
            return Layer("kit_sticker", r["_start"], min(r["_end"], r["_start"] + 4.0),
                         {"name": found[0][1], "x": 0.68, "y": 0.46, "size": 260, "label": found[0][2].upper(), "label_style": "tape"}, dim=False), ""
        return None, "nothing the icon set can draw"
    if kind == "dossier" and not h and sents:
        h = _title_lead(sents[0].text)        # the body types the whole sentence: a short title from its first words is enough
    if kind in ("kinetic", "dossier", "radar", "keywords"):
        if not sents or not h:
            return None, "no words"
        k = "kit_" + kind
        if k == "kit_radar":
            return full(k, {"label": h}), ""
        opts = dict(_motion_options(sents[0], h))
        if k in opts:
            return full(k, opts[k]), ""
        if k == "kit_keywords":
            return None, "no list in the narration: no keyword card from loose words"       # the line keeps its footage / map / other card
        return None, "no words"
    return None, f"unknown graphic '{kind}'"


def _csv_wins(plan: Any, counts: Dict[str, int]) -> None:
    """After every other rule: a graphic the CSV asked for keeps its seconds. Another card that overlaps it (an icon explainer, a map piece,
    a layout stretched into the gap) is trimmed to end before it, or dropped when too little of it is left."""
    csv = [(ly.start, ly.end) for ly in plan.layers if (ly.params or {}).get("csv_graphic")]
    if not csv:
        return
    # two cards the CSV asked for: the earlier one ends where the later one starts (2026-11-30: a quote card, readable since reported_of
    # learned 'X said that ...', ran 2 s into the next row's date card and erased it)
    own = sorted([ly for ly in plan.layers if (ly.params or {}).get("csv_graphic") and ly.kind in FULL_KINDS and not (ly.params or {}).get("over")],
                 key=lambda x: x.start)
    for x, y in zip(own, own[1:]):
        if x.start < y.start < x.end - 0.01 and y.start - x.start >= 1.5:
            x.end = fr(y.start)
            counts["csv_csv_trimmed"] = counts.get("csv_csv_trimmed", 0) + 1
    csv = [(ly.start, ly.end) for ly in plan.layers if (ly.params or {}).get("csv_graphic")]
    csv_full = [(ly.start, ly.end) for ly in plan.layers if (ly.params or {}).get("csv_graphic") and ly.kind in FULL_KINDS
                and not (ly.params or {}).get("over")]
    csv_big = [(ly.start, ly.end) for ly in plan.layers if (ly.params or {}).get("csv_graphic")
               and not (ly.kind in CORNER_KINDS and ly.kind not in FULL_KINDS)]
    keep = []
    for ly in plan.layers:
        if (ly.params or {}).get("csv_graphic") or ly.kind in SOFT or ly.kind in ("shot_headline", "kit_badge", "kit_grain"):
            keep.append(ly)
            continue
        # a small card (name, stamp, tag, sticker, fly-over ...) lies beside an overlay the CSV asked for; only a full-frame CSV card hides it
        # ... and a corner card the CSV asked for (locator, label, caption) never cuts a full-frame map or panel (render 048)
        span = csv_full if ly.kind in CORNER_KINDS else csv_big
        hit = [(a, b) for a, b in span if ly.start < b - 0.01 and ly.end > a + 0.01]
        if not hit:
            keep.append(ly)
            continue
        first = min(a for a, _b in hit)
        if first - ly.start >= 1.5:
            ly.end = fr(first - 0.1)
            keep.append(ly)
        counts["csv_trimmed"] = counts.get("csv_trimmed", 0) + 1
    plan.layers[:] = keep


def _csv_graphics(plan: Any, rows: Sequence[Dict[str, Any]], cfg: Dict[str, Any], cat: Any, log_by_no: Dict[str, Any], counts: Dict[str, int]) -> None:
    for r in rows:
        raw = str(r.get("graphic") or "").strip().lower()
        if not raw:
            continue
        dec = log_by_no.get(str(r["_no"]))
        kind = CSV_GRAPHIC.get(raw)
        if kind is None:
            kind = next((v for k, v in CSV_GRAPHIC.items() if k and k in raw), None)
        if not kind:
            if dec is not None and raw not in ("auto", "none"):
                dec.flags.append(f"csv_graphic_unknown:{raw}")
            continue
        try:
            ly, why = _csv_layer(kind, r, cfg, cat)
        except Exception as exc:            # one odd row never stops the plan
            ly, why = None, f"{type(exc).__name__}: {exc}"
        if ly is None:
            if dec is not None:
                dec.flags.append(f"csv_graphic_fallback:{kind}")
                dec.candidates.append({"kind": kind, "score": 0.0, "reason": f"CSV asked for {kind}: {why}; the automatic choice is kept", "accepted": False})
            counts["csv_graphic_fallback"] = counts.get("csv_graphic_fallback", 0) + 1
            continue
        st, en = r["_start"], r["_end"]
        a = fr(max(st, min(ly.start, en - CSV_MIN_S)))
        b = fr(min(max(ly.end, a + CSV_MIN_S), max(en, a + CSV_MIN_S), a + CSV_MAX_S))     # never into the next scene (its own graphic)
        if ly.kind in TEXT_CARD_KINDS:            # a title / date / kinetic line lands and goes: the reference never holds type 6-8 s
            b = fr(min(b, a + TEXT_CARD_MAX_S))
        ly.start, ly.end = a, b
        ly.params = dict(ly.params or {}, csv_graphic=True)
        if ly.kind in MOTION_KINDS and dec is not None and "no_footage" not in dec.flags:
            ly.params["over"] = True             # a YouTube / stock row: the graphic lies over the playing clip instead of hiding it
            ly.dim = False
        # A corner or over-the-clip graphic (locator, label, caption, big word, sticker) only replaces another small card: the full-frame
        # panel or map under it stays (render 048: a corner locator over a no-footage row wiped the map and left an empty backdrop).
        small = ly.kind in CORNER_KINDS and ly.kind not in FULL_KINDS
        plan.layers[:] = [x for x in plan.layers if not (x.kind not in SOFT and x.kind not in ("shot_headline", "kit_badge")
                                                           and x.start < b and x.end > a and not (x.params or {}).get("csv_graphic")
                                                           and not (small and x.kind in FULL_KINDS and not (x.params or {}).get("over")))]
        if ly.kind in FULL_KINDS or ly.kind in ("lay_inset",):
            _yield_headline(plan, a, b)
        plan.layers.append(ly)
        if dec is not None:
            dec.flags.append("dir:csv_graphic")
            dec.candidates.append({"kind": ly.kind, "score": 0.0, "reason": f"CSV graphic column: {raw}", "accepted": True, "start": a, "end": b})
        counts["csv_graphic"] = counts.get("csv_graphic", 0) + 1


# ------------------------------------------------------------------------------------------------ graphic floor -----------------------
# Rule 17 (the owner, 2026-11-07: "graphics we already have should be added in the video"; a footage-heavy render showed almost none):
# the triggers above only fire on places, numbers, quotes and named weapons, so plain narration over footage got nothing but headlines.
# Now no stretch of more than GRAPHIC_GAP s goes without one of the graphics the style already has, made from the narration's own words
# (a map for a place or country, icons or a sticker for the things named, a list recap, an inset caption or a hook tag). The least used
# kind so far goes first, so one video shows the whole kit instead of the same card again and again.
GRAPHIC_GAP = 10.0
FLOOR_RICH = {"kit_chart", "lay_document", "kit_chain", "sat_map", "sat_range", "sat_quote", "kit_counter", "kit_forces"}
_NOT_A_GRAPHIC = SOFT | {"shot_headline", "kit_ribbon", "kit_stamp", "kit_flag"}     # small marks; a gap with only these is still empty


# ------------------------------------------------------------------------------------------------ strike maps -------------------------
# The owner (2026-11-10, Novorossiysk render): "the animated map and other engaging things was not shown". 49 sentences named a strike,
# but strike lines sit on footage rows, where the rules only gave a corner locator or a text card: 2 of 62 maps moved. Now a sentence
# that names a strike AND a place it can pin gets the moving strike map (the missile or drone flies from the attacker's side to the target,
# the camera follows, the target pulses), over the clip for a few seconds. It replaces light cards (kinetic words, keywords, radar,
# stickers, a still map) in those seconds, never a rich panel, a quote or a date card, and never real footage of the event itself.
STRIKE_MAP_GAP = 12.0
STRIKE_MAP_MIN_S, STRIKE_MAP_MAX_S = 3.8, 6.5
_LIGHT_LAYERS = {"kit_kinetic", "kit_keywords", "kit_radar", "kit_sticker", "kit_tag", "lay_inset", "map_inset", "kit_icons", "kit_dossier",
                 "kit_flyover", "bc_bigword", "bc_label", "map_card", "kit_recap", "kit_field"}


BACK_REF_S = 150.0
_BACK_REF = re.compile(r"\b(?:the|that|this)\s+(?:same\s+)?(?:port|harbou?r|base|naval base|city|town|terminal|refinery|plant|facility|"
                       r"airfield|air base|shipyard|dock|bay)\b", re.I)


_SIDE_VERB = re.compile(r"\b(ukraine|ukrainian forces|kyiv|russia|russian forces|moscow)\b(?:'s)?\s+(?:\w+\s+){0,2}?"
                        r"(?:struck|strikes|hit|hits|attacked|attacks|launched|launches|targeted|targets|bombed|shelled|fired)\b", re.I)


def _stated_attacker(text: str) -> str:
    """'ua' / 'ru' only when the text says who fires: a side's own weapon ('Neptune', 'Shahed'), 'Ukrainian drones', or 'Ukraine struck'."""
    if _UA_WEAPON.search(text):
        return "ua"
    if _RU_WEAPON.search(text):
        return "ru"
    m = _SIDE_WEAPON.search(text) or _SIDE_VERB.search(text)
    if not m:
        return ""
    return "ua" if m.group(1).lower().startswith(("ukrain", "kyiv")) else "ru"


def _light(ly: Any) -> bool:
    return ly.kind in _LIGHT_LAYERS or (ly.kind == "tac_map" and not (ly.params or {}).get("routes"))


def _strike_maps(plan: Any, rows: Sequence[Dict[str, Any]], cat: Any, log_by_no: Dict[str, Any], counts: Dict[str, int]) -> None:
    earned = [(r["_start"], r["_end"]) for r in earned_rows(rows)]
    from .narration_read import section_break

    last = -999.0
    recent, recent_at = None, -999.0              # the place the narration named last ('the port' further on means it)
    recent_line, line_i = -9, -1                  # B.2 rule for strike maps too: only the line just before, in the same section
    for r in rows:
        text = str(r.get("text") or "")
        dec = log_by_no.get(str(r["_no"]))
        if text.strip():
            line_i += 1
            if section_break(text):
                recent = None
        if r["_start"] - recent_at > BACK_REF_S or line_i - recent_line > 1:
            recent = None
        if dec is None or not _STRIKE_V.search(text):
            if text.strip():
                A0 = S.analyze_scene(text, cat, r.get("words"), r["_start"], r["_end"])
                for s0 in A0.sentences:
                    own = _places(s0)
                    if own:
                        recent, recent_at, recent_line = own[-1], r["_start"], line_i
            continue
        # a checked clip keeps its scene: the strike map is then the one short insert such a scene may have (EARNED_INSERT_S)
        on_earned = any(a < r["_end"] - 0.05 and b > r["_start"] + 0.05 for a, b in earned)
        A = S.analyze_scene(text, cat, r.get("words"), r["_start"], r["_end"])
        for sent in A.sentences:
            if not _STRIKE_V.search(sent.text):
                own = _places(sent)
                if own:
                    recent, recent_at, recent_line = own[-1], r["_start"], line_i
                continue
            pl = _places(sent)
            if pl:
                recent, recent_at, recent_line = pl[-1], r["_start"], line_i
            elif recent is not None and _BACK_REF.search(sent.text):
                pl = [recent]                         # 'a major combined attack against the port': the port the story just named
            if not pl:
                counts["strike_map_skip_no_place"] = counts.get("strike_map_skip_no_place", 0) + 1
                continue
            p = _tac_params(sent, pl, _countries(sent, as_place=True), False)
            if not p:
                continue
            a, b = _sent_window(A, sent, r["_start"], r["_end"])
            sv = _STRIKE_V.search(sent.text)
            a = fr(max(a, A.time_at(sent.span[0] + sv.start()) - 1.2))      # the missile leaves as the strike is spoken, not late in the card
            if a - last < STRIKE_MAP_GAP:
                counts["strike_map_skip_gap"] = counts.get("strike_map_skip_gap", 0) + 1
                continue
            lo, hi = (EARNED_INSERT_S, EARNED_INSERT_S) if on_earned else (STRIKE_MAP_MIN_S, STRIKE_MAP_MAX_S)
            b = fr(min(max(b, a + lo), a + hi, r["_end"] + (0.0 if on_earned else 1.5)))
            if b - a < lo - 0.3:
                counts["strike_map_skip_short"] = counts.get("strike_map_skip_short", 0) + 1
                continue
            side = _stated_attacker(sent.text) or _stated_attacker(text)
            tgt = pl[-1]
            reg = str(((getattr(tgt, "entry", None) or {}).get("region")) or "")
            if not side or (side == "ua" and reg not in ("Russia", "Crimea")) or (side == "ru" and reg != "Ukraine"):
                counts["strike_map_skip_side"] = counts.get("strike_map_skip_side", 0) + 1
                continue                              # who fires and at whose ground must be stated, never guessed (render check: Tver -> Moscow)
            p = _narrate_map(p, text, A, a, _countries_in(A))
            if not p.get("routes"):
                counts["strike_map_skip_no_side"] = counts.get("strike_map_skip_no_side", 0) + 1
                continue                              # no side to fly from (never guessed): the map would not move
            if any(ly.start < b - 0.3 and ly.end > a + 0.3 and ly.kind in FULL_KINDS and not _light(ly) for ly in plan.layers):
                counts["strike_map_skip_busy"] = counts.get("strike_map_skip_busy", 0) + 1
                continue                              # a rich panel, quote, date or moving map already holds these seconds
            if any(ly.start < b - 0.3 and ly.end > a + 0.3 and (ly.params or {}).get("csv_graphic") for ly in plan.layers):
                counts["strike_map_skip_csv"] = counts.get("strike_map_skip_csv", 0) + 1
                continue                              # the CSV's own graphic for these seconds (a flyover) is never cleared for a strike map
            keep = []
            for ly in plan.layers:
                if _light(ly) and ly.start < b and ly.end > a:
                    if ly.start <= a - 1.5:
                        ly.end = fr(a - 0.05)         # what was on screen before ends as the strike starts
                    elif ly.end >= b + 1.5 and ly.kind != "kit_field":
                        ly.start = fr(b + 0.05)       # ... or carries on after it
                    else:
                        continue
                keep.append(ly)
            plan.layers[:] = keep
            _yield_headline(plan, a, b)
            plan.layers.append(Layer("tac_map", a, b, dict(p, strike_map=True), dim=False))
            dec.flags.append("dir:strike_map")
            dec.candidates.append({"kind": "tac_map", "score": 0.0, "reason": "direction: a strike on a named place: the strike flies on the map",
                                   "accepted": True, "start": a, "end": b})
            counts["strike_maps"] = counts.get("strike_maps", 0) + 1
            last = a
            break


# The owner (2026-11-10): "we also had map animation and many types of maps pointing areas". In render 048, 43 of 66 maps were the same
# Russia-red / Ukraine-blue country frame with nothing pinned. A map with no place of its own points at a place the narration names: the pin
# lands, a ring pulses on it and the camera pushes in from the countries to it. Stage B.2 (render 050: St Petersburg on the Abu Dhabi talks,
# Washington on oil-export income): the place comes only from the map's own line(s) or the line just before, in the same section. Nothing
# older and nothing from an earlier part; no such place -> the map stays as it was.
def _point_bare_maps(plan: Any, rows: Sequence[Dict[str, Any]], cat: Any, counts: Dict[str, int]) -> None:
    from .narration_read import section_break

    spoken = [r for r in rows if str(r.get("text") or "").strip()]
    sec: List[int] = []
    named: List[List[Tuple[float, str]]] = []
    k = 0
    for r in spoken:
        text = str(r.get("text") or "")
        if section_break(text):
            k += 1
        sec.append(k)
        A = S.analyze_scene(text, cat, r.get("words"), r["_start"], r["_end"])
        named.append([(A.time_at(sent.span[0] + max(0, sent.text.find(e.name))), e.name) for sent in A.sentences for e in _places(sent)])
    if not any(named):
        return
    for ly in plan.layers:
        p = ly.params or {}
        if ly.kind != "tac_map" or p.get("places") or p.get("routes") or p.get("control") or p.get("frontline"):
            continue
        own = [i for i, r in enumerate(spoken) if r["_start"] < ly.end - 0.05 and r["_end"] > ly.start + 0.05]
        if not own:
            continue
        first = own[0]
        allowed = [i for i in own if sec[i] == sec[first]]
        if first > 0 and sec[first - 1] == sec[first]:
            allowed.insert(0, first - 1)               # the line just before, same section
        before = sorted((t, nm) for i in allowed for t, nm in named[i] if t <= ly.end)
        if not before:
            counts["maps_pointed_skip_no_place"] = counts.get("maps_pointed_skip_no_place", 0) + 1
            continue
        nm = before[-1][1]
        q = dict(p)
        q["theme"] = "tactical"
        q["places"] = [{"name": nm, "start": 0.5}]
        q["glyphs"] = [g for g in (p.get("glyphs") or []) if g.get("kind") != "ring"] + [{"kind": "ring", "place": nm, "start": 0.9}]
        q.pop("frame", None)
        q["focus"] = [[nm], [nm]]                     # wide on the region first, then in on the place
        q["focus_times"] = [0.0, 1.2]
        q["close_steps"] = [False, True]
        ly.params = q
        counts["maps_pointed"] = counts.get("maps_pointed", 0) + 1


# ------------------------------------------------------------------------------------------------ campaign timeline (render 050 repair) ---
# Render 050 6:48-7:41: seven dated strikes ('On the thirtieth of October, drones hit Rosneft's Novokuybyshevsk refinery' ... 'On the night of
# the sixth to the seventh of November, the Saratov refinery') then 'That is seven targets in nine days', which the CSV marked 'timeline'. The
# planner reads one line at a time, so the timeline never fired (an institution card took the line). Here the summary line gets ONE timeline
# of the dated strike lines just before it in the same section, each row in the narration's own words. Nothing is forced: no summary
# line, fewer than 3 dated strike lines, or a section break between them -> no timeline.
_ORD = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10,
        "eleventh": 11, "twelfth": 12, "thirteenth": 13, "fourteenth": 14, "fifteenth": 15, "sixteenth": 16, "seventeenth": 17,
        "eighteenth": 18, "nineteenth": 19, "twentieth": 20, "thirtieth": 30}
_MON = "January|February|March|April|May|June|July|August|September|October|November|December"
_DAY_RX = re.compile(r"\b(?:on|and on|overnight into|on the night of)?\s*the\s+((?:twenty|thirty)-?\s?(?:first|second|third|fourth|fifth|sixth|seventh|"
                     r"eighth|ninth)|(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|thirteenth|fourteenth|"
                     r"fifteenth|sixteenth|seventeenth|eighteenth|nineteenth|twentieth|thirtieth))(?:\s+to\s+the\s+(\w+))?(?:\s+of\s+(" + _MON + r"))?",
                     re.IGNORECASE)
_SITE_RX = re.compile(r"((?:[A-Z][\w'’-]*\s+){0,3}(?:oil\s+)?(?:refinery|pumping station|plant|port zone|port|depot|terminal|airfield|air base))"
                      r"(?:\s+(?:in|at|near)\s+(?:the\s+)?([A-Z][\w-]+(?:\s+[A-Z][\w-]+)?))?")
_SUMMARY_RX = re.compile(r"\b(\w+|\d+)\s+(?:targets|strikes|attacks|refineries|sites)\s+in\s+(\w+|\d+)\s+days\b", re.IGNORECASE)


def _ordinal(w: str) -> Optional[int]:
    w = re.sub(r"[\s-]+", " ", w.lower()).strip()
    if w in _ORD:
        return _ORD[w]
    parts = w.split()
    if len(parts) == 2 and parts[0] in ("twenty", "thirty") and parts[1] in _ORD:
        return (20 if parts[0] == "twenty" else 30) + _ORD[parts[1]]
    return None


def dated_strike(text: str, month: str) -> Optional[Dict[str, str]]:
    """{date, text, month} for a line that dates one strike target ('On the thirty-first, the Novoil refinery in Ufa'), else None."""
    m = _DAY_RX.search(text)
    if not m or m.start() > 40:
        return None
    d1 = _ordinal(m.group(1))
    if d1 is None:
        return None
    mon = (m.group(3) or month or "").strip()
    if not mon:
        return None
    d2 = _ordinal(m.group(2)) if m.group(2) else None
    site = _SITE_RX.search(text[m.end():])
    if not site:
        return None
    name = re.sub(r"^(?:the|a|an)\s+", "", site.group(1).strip(), flags=re.IGNORECASE)
    name = re.sub(r"^\w+['’]s\s+", "", name)                    # "Rosneft's Novokuybyshevsk refinery" -> "Novokuybyshevsk refinery"
    name = re.sub(r"^([A-Z]\w+)\s+oil\s+(pumping station|terminal|depot)", r"\2", name)   # "Transneft oil pumping station" -> "pumping station"
    name = name[:1].upper() + name[1:]
    if site.group(2) and site.group(2).lower() not in name.lower():
        name = f"{name}, {site.group(2)}"
    day = f"{d1}-{d2}" if d2 else str(d1)
    return {"date": f"{day} {mon[:3].upper()}", "text": name, "month": mon}


def _campaign_timeline(plan: Any, rows: Sequence[Dict[str, Any]], counts: Dict[str, int]) -> None:
    from .narration_read import section_break

    spoken = [r for r in rows if str(r.get("text") or "").strip()]
    for i, r in enumerate(spoken):
        text = str(r.get("text") or "")
        asked = str(r.get("graphic") or "").strip().lower() in ("timeline", "dates")
        if not (asked or _SUMMARY_RX.search(text)):
            continue
        items: List[Tuple[Dict[str, str], Dict[str, Any]]] = []
        undated = 0
        j = i - 1
        while j >= 0 and not section_break(str(spoken[j].get("text") or "")):
            items_text = str(spoken[j].get("text") or "")
            items.append(({}, spoken[j]))           # placeholder, resolved in order below
            if not _DAY_RX.search(items_text[:60]):
                undated += 1
                if undated > 3:
                    break
            j -= 1
        run = [x[1] for x in reversed(items)]
        found: List[Tuple[Dict[str, str], Dict[str, Any]]] = []
        month = ""
        for rr in run:
            ds = dated_strike(str(rr.get("text") or ""), month)
            if ds:
                month = ds["month"]
                found.append((ds, rr))
        if len(found) < 3:
            counts["timeline_skip_few_dates"] = counts.get("timeline_skip_few_dates", 0) + 1
            continue
        found = found[-8:]
        a, b = r["_start"], max(r["_end"], r["_start"] + 6.0)
        nxt = next((x for x in spoken[i + 1:i + 2]), None)
        if nxt is not None and b > nxt["_start"] and nxt["_start"] - r["_start"] < 6.0:
            b = min(b, nxt["_end"])
        n = len(found)
        times = [round(0.4 + i_ * min(0.55, max(0.3, (b - a - 2.0) / max(1, n))), 2) for i_ in range(n)]
        lay = Layer("lay_timeline", fr(a), fr(b), {"title": "The strike campaign", "items": [{"date": d["date"], "text": d["text"]} for d, _r in found],
                                                    "times": times, "status": "attributed", "csv_graphic": asked, "campaign": True}, dim=False)
        keep = []
        for ly in plan.layers:
            if ly.start < b - 0.05 and ly.end > a + 0.05 and ly.kind != "kit_field":
                if ly.start < a - 1.5:
                    ly.end = fr(a)
                    keep.append(ly)
                elif ly.end > b + 1.5:
                    ly.start = fr(b)
                    keep.append(ly)
                continue                            # everything else in these seconds gives way to the timeline
            keep.append(ly)
        plan.layers[:] = keep + [lay]
        counts["campaign_timelines"] = counts.get("campaign_timelines", 0) + 1


# Kharkiv script (2026-11-30): six dated events (6 September attack, 12 September, 21 September mobilisation, 1 October Lyman, November
# Kherson ...) and the timeline layout was never drawn: it only followed a strike summary ('9 refineries in 10 days'). A story that gives
# three or more dated events within STORY_TL_WINDOW_S gets the timeline on the third, with each event in the script's own words.
_ORD = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10,
        "eleventh": 11, "twelfth": 12, "thirteenth": 13, "fourteenth": 14, "fifteenth": 15, "sixteenth": 16, "seventeenth": 17,
        "eighteenth": 18, "nineteenth": 19, "twentieth": 20, "thirtieth": 30}
_MONTHS = "january|february|march|april|may|june|july|august|september|october|november|december"
_LEAD_DATE = re.compile(r"^\s*(?:(?:on|by|in|from|until|since)\s+)?(?:the\s+)?(?:(?P<ord>(?:twenty|thirty)[\s-]?\w+|\w+)\s+of\s+|"
                        r"(?P<num>\d{1,2})(?:st|nd|rd|th)?\s+)?(?P<mon>" + _MONTHS + r")(?:\s+(?P<num2>\d{1,2})(?:st|nd|rd|th)?)?(?:,?\s+(?P<year>(?:19|20)\d{2}))?,?\s+(?P<rest>.{8,})$",
                        re.IGNORECASE)
STORY_TL_WINDOW_S = 240.0
STORY_TL_GAP_S = 150.0


def _day_of(word: str) -> Optional[int]:
    w = (word or "").lower().replace("-", " ").strip()
    if w in _ORD:
        return _ORD[w]
    parts = w.split()
    if len(parts) == 2 and parts[0] in ("twenty", "thirty") and parts[1] in _ORD:
        return (20 if parts[0] == "twenty" else 30) + _ORD[parts[1]]
    return None


def lead_date(text: str) -> Optional[Dict[str, str]]:
    """'On the sixth of September 2022, they attacked.' -> {date: '6 SEP 2022', text: 'They attacked'}; None when the sentence does not open on a date."""
    m = _LEAD_DATE.match(str(text or ""))
    if not m:
        return None
    day = _day_of(m.group("ord")) if m.group("ord") else None
    if m.group("ord") and day is None:
        return None                               # 'the whole of September' and the like: not a date
    day = day or (int(m.group("num")) if m.group("num") else int(m.group("num2")) if m.group("num2") else None)
    mon = m.group("mon")[:3].upper()
    date = " ".join(x for x in (str(day) if day else "", mon, m.group("year") or "") if x)
    rest = m.group("rest").strip().rstrip(".!?")
    words = rest.split()
    if len(words) > 14:
        rest = " ".join(words[:14]) + "…"
    return {"date": date, "text": rest[:1].upper() + rest[1:]}


def _story_timeline(plan: Any, rows: Sequence[Dict[str, Any]], counts: Dict[str, int]) -> None:
    dated: List[Tuple[Dict[str, str], Dict[str, Any]]] = []
    last_at = -1e9
    for r in rows:
        for sent in re.split(r"(?<=[.?!])\s+", str(r.get("text") or "")):
            d = lead_date(sent)
            if not d:
                continue
            dated = [x for x in dated if r["_start"] - x[1]["_start"] <= STORY_TL_WINDOW_S] + [(d, r)]
            if len(dated) < 3 or r["_start"] - last_at < STORY_TL_GAP_S:
                continue
            if any(ly.kind in ("lay_timeline", "timeline") and abs(ly.start - r["_start"]) < STORY_TL_GAP_S for ly in plan.layers):
                continue
            a, b = r["_start"], max(r["_end"], r["_start"] + 6.5)
            items = [{"date": x["date"], "text": x["text"]} for x, _ in dated[-5:]]
            n = len(items)
            times = [round(0.4 + i * min(0.9, max(0.4, (b - a - 2.0) / n)), 2) for i in range(n)]
            keep = []
            for ly in plan.layers:
                if ly.start < b - 0.05 and ly.end > a + 0.05 and ly.kind in FULL_KINDS and not (ly.params or {}).get("csv_graphic"):
                    if ly.start < a - 1.5:
                        ly.end = fr(a)
                    elif ly.end > b + 1.5:
                        ly.start = fr(b)
                    else:
                        continue
                keep.append(ly)
            plan.layers[:] = keep + [Layer("lay_timeline", fr(a), fr(b), {"title": "How it unfolded", "items": items, "times": times,
                                                                          "status": "attributed", "story": True}, dim=False)]
            counts["story_timelines"] = counts.get("story_timelines", 0) + 1
            last_at = r["_start"]
            dated = []


# Owner 2026-11-30: "use all my graphics in every video". Across 7 War renders only 21 of the 66 graphic kinds ever appeared. After the
# planner's own choices, every graphic the CSV vocabulary can build that the film still lacks is tried on the script's sentences, the
# stretches with the fewest rich graphics first, and placed once where its sentence is spoken. The builder is the CSV column's own
# (_csv_layer), so a graphic only appears where its sentence truthfully supports it; it never covers a CSV-asked graphic, a reference
# card or a story timeline, and two of these never start within COVER_GAP_S.
# Only the rich graphics. Owner 2026-11-30 on test 4: "the same graphics that are dumb you are adding" (typed text, a full-screen flag,
# stickers, file pages): those never count as using the graphics, and this pass never adds them.
COVER_ASKS = ("compare", "forces", "counter", "ratio", "compare_kit", "chart", "range", "satquote", "satmap", "chain", "flyover",
              "source_doc", "speaker_card", "scale", "supply", "steps", "route")     # no 'article': a page of any sentence is filler on paper
FILLER_KINDS = {"kit_kinetic", "kit_title", "kit_flag", "kit_dossier", "kit_radar", "kit_keywords", "kit_sticker", "kit_tag", "kit_datecard",
                "kit_stamp", "kit_chips", "kit_ribbon"}
COVER_GAP_S = 9.0
COVER_SMALL = {"kit_badge", "kit_grain", "status_chip", "kicker", "source_label", "bc_source", "bc_credit", "kit_tag", "shot_headline"}


def _use_every_graphic(plan: Any, rows: Sequence[Dict[str, Any]], cfg: Dict[str, Any], cat: Any, counts: Dict[str, int]) -> None:
    spoken = [r for r in rows if str(r.get("text") or "").strip()]
    if not spoken:
        return
    open_s = float(cfg.get("clean_opening_s", OPEN_CLEAN_S)) if cfg.get("clean_opening", True) else 0.0

    def rich_near(t: float) -> int:
        return sum(1 for ly in plan.layers if ly.kind not in COVER_SMALL and ly.kind != "kit_field" and abs((ly.start + ly.end) / 2 - t) < 30.0)

    def guarded(ly: Layer) -> bool:
        p = ly.params or {}
        return bool(p.get("csv_graphic") or p.get("story") or p.get("coverage") or p.get("campaign")) or ly.kind in REF_MUST

    missing: Dict[str, str] = {}
    for ask in COVER_ASKS:
        order = sorted((r for r in spoken if r["_start"] >= open_s), key=lambda r: (rich_near(r["_start"]), r["_start"]))
        placed = False
        why = "no sentence in the script supports it"
        for r in order:
            try:
                ly, _why = _csv_layer(ask, r, cfg, cat)
            except Exception:  # noqa: BLE001 - one odd sentence never stops the pass
                ly = None
            if ly is None:
                continue
            if any(x.kind == ly.kind for x in plan.layers):
                placed = True                    # the film already has this graphic
                break
            a, b = ly.start, ly.end
            fm = r.get("footage_meta") or {}
            if ly.kind in FULL_KINDS and r.get("footage") and not (fm.get("mismatch") or fm.get("ai_generated")) \
                    and any(sh.path == r.get("footage") and sh.start < b and sh.end > a for sh in plan.shots):
                continue                         # the scene's own clip is the picture: a full-screen graphic never covers it here
            if any(x.kind in FULL_KINDS and x.kind not in FILLER_KINDS | {"kit_field"} and x.start < b - 0.05 and x.end > a + 0.05
                   for x in plan.layers):
                continue                         # a rich graphic or a building map is on screen here: this one only ever replaces filler
            if any(guarded(x) and x.kind not in COVER_SMALL and x.start < b + 0.5 and x.end > a - 0.5 for x in plan.layers):
                why = "every sentence that supports it is under a CSV graphic or a reference card"
                continue
            if any((x.params or {}).get("coverage") and abs(x.start - a) < COVER_GAP_S for x in plan.layers):
                continue
            full = ly.kind in FULL_KINDS
            if full:
                keep = []
                for x in plan.layers:
                    if x.kind in FULL_KINDS and x.start < b - 0.05 and x.end > a + 0.05:
                        if x.start < a - 1.5:
                            x.end = fr(a)
                        elif x.end > b + 1.5:
                            x.start = fr(b)
                        else:
                            continue
                    keep.append(x)
                plan.layers[:] = keep
            ly.params = dict(ly.params or {}, coverage=True)
            plan.layers.append(ly)
            counts["coverage_graphics"] = counts.get("coverage_graphics", 0) + 1
            placed = True
            break
        if not placed:
            missing[ask] = why
    plan._coverage_missing = missing


def _floor_options(sent: Any, has_footage: bool, layouts: bool) -> List[Tuple[str, Dict[str, Any], float]]:
    """(kind, params, seconds) the sentence truthfully supports, most specific first. The hook tag is always possible."""
    out: List[Tuple[str, Dict[str, Any], float]] = []
    from . import graphics_lib as GL

    from . import graphics_ref as GR

    cc = GR.chain_of(sent.text, _STICKERS)                   # counted things of different kinds: the reference icon chain
    if cc:
        out.append(("kit_chain", cc, 5.5))
    sm = _sat_of(sent)                                       # a named crossing: the reference satellite map
    if sm:
        out.append(("sat_map", sm, 6.0))
    for k_, prm in _ref_options(sent):                       # range ring / forces / rising counter / quote over the place
        out.append((k_, prm, 6.0 if k_.startswith("sat_") else 5.5))
    ch = GL.chart_of(sent.text, sent.numbers)               # the script's own figures, three or more, each with its label: a chart
    if ch:
        out.append(("kit_chart", ch, 5.0))
    art = GL.article_of(sent)                                # a cited report: the document page with the reported words highlighted
    if art:
        out.append(("lay_document", art, 5.0))
    pl, co = _places(sent), _countries(sent, as_place=True)
    if pl:
        p = _tac_params(sent, pl, co, False)
        if p:
            out.append(("tac_map", p, 4.5))
    elif co:
        p = _tac_params(sent, [], co, True)
        if p:
            out.append(("tac_map", p, 4.5))
    found: List[Tuple[int, str, str, str]] = []
    if not pl and not co:
        for rx, name, lab in _STICKERS:
            mm = re.search(rx, sent.text, re.IGNORECASE)
            if mm and name not in [f[1] for f in found] and not any(f[0] <= mm.start() < f[0] + 12 for f in found):
                found.append((mm.start(), name, mm.group(0), lab))
        found.sort()
    if 2 <= len(found) <= 4:
        out.append(("kit_icons", {"icons": [{"name": nm, "label": word, "start": 0.3 + 0.5 * i} for i, (_p, nm, word, _l) in enumerate(found)],
                                  "link": "vs" if _ICON_LINK_VS.search(sent.text) else "arrow" if _ICON_LINK_ARROW.search(sent.text) else "",
                                  "title": _phrase(sent.text)}, 5.0))
    if found:
        out.append(("kit_sticker", {"name": found[0][1], "x": 0.68, "y": 0.46, "size": 260, "label": found[0][3], "label_style": "tape"}, 3.2))
    its = _items(sent.text)
    if its:
        out.append(("kit_recap", {"items": [i[:1].upper() + i[1:] for i in its]}, 4.0))
    h = _phrase_or_lead(sent.text)
    if h:
        out.append(("kit_kinetic", {"text": h, "key": _key_words(h, 2)}, 3.6))     # a short full-frame type break, then back to the clip
        if has_footage and layouts:
            out.append(("lay_inset", {"caption": h, "caption_sub": "", "notes": []}, 4.0))
        out.append(("kit_tag", {"text": h, "pos": "top-left", "style": "hook"}, 3.2))
    return out


def _graphic_floor(plan: Any, rows: Sequence[Dict[str, Any]], cat: Any, log_by_no: Dict[str, Any], counts: Dict[str, int], gap: float,
                   first_at: float, layouts: bool = True) -> None:
    total = max((r["_end"] for r in rows), default=0.0)
    if gap <= 0 or total <= first_at + gap:
        return
    sents: List[Tuple[float, float, Any, Dict[str, Any]]] = []      # (start, end, sentence, row) of every spoken sentence, in order
    for r in rows:
        if not str(r.get("text") or "").strip() or log_by_no.get(str(r["_no"])) is None:
            continue
        A = S.analyze_scene(str(r.get("text") or ""), cat, r.get("words"), r["_start"], r["_end"])
        for sent in A.sentences:
            a, b = _sent_window(A, sent, r["_start"], r["_end"])
            sents.append((a, b, sent, r))
    sents.sort(key=lambda x: x[0])
    used: Dict[str, int] = {}
    for ly in plan.layers:
        if ly.kind not in _NOT_A_GRAPHIC:
            used[ly.kind] = used.get(ly.kind, 0) + 1
    busy = _Busy(plan.layers)
    last_kind = ""
    cursor = first_at
    while cursor < total - 3.0:
        spans = sorted((ly.start, ly.end) for ly in plan.layers if ly.kind not in _NOT_A_GRAPHIC and ly.end > cursor + 0.01)
        nxt = spans[0][0] if spans else total
        if nxt <= cursor + 0.01:                       # a graphic is on screen now: carry on after it
            cursor = max(cursor + 0.5, spans[0][1])
            continue
        if nxt - cursor < gap:
            if not spans:
                break                                  # the video ends before the gap would
            cursor = spans[0][1]
            continue
        # an empty stretch [cursor, nxt): the sentence that starts nearest a few seconds in gets a graphic
        aim = cursor + min(gap * 0.5, (nxt - cursor) * 0.5)
        pool = sorted((x for x in sents if cursor - 0.01 <= x[0] < nxt - 2.5), key=lambda x: abs(x[0] - aim))
        placed = False
        for a, b, sent, r in pool:
            dec = log_by_no.get(str(r["_no"]))
            has_footage = "no_footage" not in dec.flags
            opts = _floor_options(sent, has_footage, layouts)
            # the rich ones (a chart of the script's figures, a cited document) first whenever the sentence has them; then least used first,
            # never the same kind twice in a row
            opts.sort(key=lambda o: (o[0] not in FLOOR_RICH, o[0] == last_kind, used.get(o[0], 0)))
            full = [(ly.start, ly.end) for ly in plan.layers if ly.kind in FULL_KINDS]
            for kind, params, secs in opts:
                ign = ("shot_headline",)
                slot = busy.free(max(a, cursor), min(nxt, r["_end"] + 1.5), min(secs, 3.0), ignore=ign)
                if slot is None:
                    continue
                s0, s1 = slot[0], fr(min(slot[1], slot[0] + secs))
                if kind in FULL_KINDS | {"lay_inset"} and _near_full(full, s0, s1):
                    continue
                if kind == "kit_icons":
                    params = dict(params, seed=int(r["_no"]) if str(r["_no"]).isdigit() else 0)
                if kind in MOTION_KINDS and has_footage:
                    params = dict(params, over=True)     # over the clip, not instead of it
                if kind == "tac_map":
                    A_ = S.analyze_scene(str(r.get("text") or ""), cat, r.get("words"), r["_start"], r["_end"])
                    params = _narrate_map(params, str(r.get("text") or ""), A_, s0, _countries_in(A_))
                ly = Layer(kind, s0, s1, params, dim=(kind in DIM))
                if kind in ("tac_map", "lay_inset", "kit_icons"):
                    _yield_headline(plan, s0, s1)
                plan.layers.append(ly)
                busy.add(s0, s1, kind)
                used[kind] = used.get(kind, 0) + 1
                last_kind = kind
                dec.flags.append("dir:floor")
                dec.candidates.append({"kind": kind, "score": 0.0, "reason": f"direction: no graphic for {nxt - cursor:.0f} s, one from the kit",
                                       "accepted": True, "start": s0, "end": s1})
                counts["floor"] = counts.get("floor", 0) + 1
                cursor = s1
                placed = True
                break
            if placed:
                break
        if not placed:
            cursor += gap                              # nothing fits here (no free slot): move on, never invent


# ------------------------------------------------------------------------------------------------ the six reference cards, always -----
# Owner 2026-11-18 ("I told you a thousand times I want these graphics"): the Spiderweb film showed one of the six because each card
# waited for a sentence in exactly its phrasing. Now every War video carries each of them (about one per REF_EVERY_S of film, at least
# one): strict readers first, then the looser ones (spelled-out distances, reported speech, two counts of one thing, two claimants'
# counts); always the script's own words and numbers. They are kept like CSV graphics (picture floor and clean-up passes leave them).
REF_MUST = ("sat_map", "kit_chain", "sat_range", "sat_quote", "kit_counter", "kit_forces")
REF_EVERY_S = 360.0
REF_SAME_GAP_S = 60.0
REF_ANY_GAP_S = 15.0
REF_OVER = {"kit_kinetic", "kit_keywords", "bc_bigword", "bc_caption", "kit_title"}
REF_SECS = {"sat_map": 6.0, "sat_range": 6.0, "sat_quote": 6.0, "kit_chain": 5.5, "kit_counter": 5.0, "kit_forces": 5.5}


def _ref_figures(p: Any) -> set:
    """Every figure a card's params show (numbers and number words), to spot two neighbouring cards saying the same thing."""
    from . import graphics_ref as GR

    out: set = set()
    if isinstance(p, dict):
        for k, v in p.items():
            if k not in ("lat", "lon", "km", "seed"):
                out |= _ref_figures(v)
    elif isinstance(p, (list, tuple)):
        for v in p:
            out |= _ref_figures(v)
    elif isinstance(p, (int, float)) and not isinstance(p, bool):
        out.add(float(p))
    elif isinstance(p, str):
        for w in re.findall(r"[A-Za-z]+|\d[\d,]*(?:\.\d+)?", p):
            if re.match(r"\d", w) and not re.search(r"[A-Za-z]-" + re.escape(w), p):
                out.add(float(w.replace(",", "")))
            elif w.lower() in GR._NUMW and GR._NUMW[w.lower()]:
                out.add(float(GR._NUMW[w.lower()]))
    return out


def _ref_candidates(rows: Sequence[Dict[str, Any]], cat: Any, log_by_no: Dict[str, Any]) -> Dict[str, List[Tuple[int, float, float, Dict[str, Any], Any, Dict[str, Any]]]]:
    """kind -> [(strictness 0 strict / 1 loose, start, end, params, row, sentence-dict)] over the whole script."""
    from . import graphics_ref as GR

    out: Dict[str, List[Any]] = {k: [] for k in REF_MUST}
    claims: List[Tuple[float, float, str, str, Dict[str, Any]]] = []
    spoken = [r for r in rows if str(r.get("text") or "").strip() and log_by_no.get(str(r["_no"])) is not None]
    for i, r in enumerate(spoken):
        A = S.analyze_scene(str(r.get("text") or ""), cat, r.get("words"), r["_start"], r["_end"])
        near = [A]
        for j in (i - 1, i + 1):
            if 0 <= j < len(spoken):
                near.append(S.analyze_scene(str(spoken[j].get("text") or ""), cat, spoken[j].get("words"), spoken[j]["_start"], spoken[j]["_end"]))
        near_sents = [x for a_ in near for x in a_.sentences]
        sp, sc = _located(A.sentences)
        np_, nc = _located(near_sents)
        for sent in A.sentences:
            a, b = _sent_window(A, sent, r["_start"], r["_end"])
            t = str(sent.text)
            pts, cos = _located([sent])

            def put(kind: str, strict: int, prm: Optional[Dict[str, Any]]) -> None:
                if prm:
                    out[kind].append((strict, a, b, prm, r, {"text": t}))

            put("kit_chain", 0, GR.chain_of(t, _STICKERS))
            put("sat_map", 0, _sat_of(sent))
            for k_, prm in _ref_options(sent, A.sentences):
                put(k_, 0, prm)
            put("kit_chain", 1, GR.loose_chain_of(t, _STICKERS))
            put("sat_map", 1, GR.loose_sat_map_of(t, pts or sp, cos or sc))
            put("sat_range", 1, GR.loose_range_of(t, pts or sp, cos or sc))
            put("kit_counter", 1, GR.pair_counter_of(t, _STICKERS))
            rep = GR.reported_of(t)
            if rep:
                put("sat_quote", 1, GR.sat_quote_of(rep, sp or np_, sc or nc) and dict(GR.sat_quote_of(rep, sp or np_, sc or nc), reported=True))
                if [i_ for i_ in GR._counted(t, _STICKERS) if i_["real"] and i_["value"]]:
                    claims.append((a, b, rep["speaker"], t, r))
    for x, (a1, _b1, w1, t1, _r1) in enumerate(claims):        # two claimants' counts of the same thing, within two minutes
        for a2, b2, w2, t2, r2 in claims[x + 1:]:
            if a2 - a1 > 120.0:
                break
            f = GR.claims_forces_of((w1, t1), (w2, t2), _STICKERS)
            if f:
                out["kit_forces"].append((1, a2, b2, f, r2, {"text": t2}))
    return out


def _ensure_ref_cards(plan: Any, rows: Sequence[Dict[str, Any]], cat: Any, log_by_no: Dict[str, Any], counts: Dict[str, int],
                      cfg: Dict[str, Any]) -> None:
    total = max((r["_end"] for r in rows), default=0.0)
    if total <= 0:
        return
    want = max(1, int(round(total / float(cfg.get("ref_every_s", REF_EVERY_S)))))
    open_s = float(cfg.get("clean_opening_s", OPEN_CLEAN_S)) if cfg.get("clean_opening", True) else 0.0
    cands = _ref_candidates(rows, cat, log_by_no)
    why_none: Dict[str, str] = {}

    def protected(ly: Layer) -> bool:     # a light text card (kinetic words, a big word) gives way, as LIGHT_ASKS do to rich panels
        return (bool((ly.params or {}).get("csv_graphic")) and ly.kind not in REF_OVER) or ly.kind in REF_MUST or bool((ly.params or {}).get("story")) \
            or bool((ly.params or {}).get("coverage"))

    for kind in sorted(REF_MUST, key=lambda k: len(cands[k])):     # the rarest first: a sentence that fits two cards goes to the rarer
        have = [ly for ly in plan.layers if ly.kind == kind]
        need = want - len(have)
        if need <= 0:
            continue
        def _rank(c: Any) -> Tuple[Any, ...]:            # strict readings first; a quote with more said in it before a short one
            q = len(str((c[3] or {}).get("quote") or "").split())
            return (c[0], -min(q, 22), c[1])

        def _own_clip(r_: Any) -> bool:
            m_ = (r_ or {}).get("footage_meta") or {}
            return bool((r_ or {}).get("footage")) and not (m_.get("mismatch") or m_.get("ai_generated")) and bool(m_.get("csv_pick") or m_.get("stock_relevant")
                                                                                                                or (m_.get("relevance") or 0) >= 0.3)

        # test 5 (2026-11-30): 'It was a regrouping' over a dark satellite map covered the defence ministry's own briefing clip. Sentences
        # without a fitting clip are tried first, and the quote card never covers the speaker's footage (its words go on the clip instead).
        pool = sorted((c for c in cands[kind] if not (kind == "sat_quote" and _own_clip(c[4]))), key=lambda c: (_own_clip(c[4]),) + tuple(_rank(c)))
        if not pool:
            why_none[kind] = "the script has nothing this card can show truthfully"
            continue
        placed = 0
        for strict, a, b, prm, r, _sd in pool:
            if placed >= need:
                break
            secs = REF_SECS[kind]
            s0 = fr(max(a, open_s))
            ok = False
            for _try in range(4):                         # a protected graphic on the sentence: the card follows right after it
                s1 = fr(min(s0 + secs, total))
                if s1 - s0 < 3.0 or s0 > b + 8.0:
                    break
                block = [ly for ly in plan.layers if protected(ly) and ly.kind not in CORNER_KINDS and ly.kind not in _NOT_A_GRAPHIC
                         and ly.start < s1 + FULL_GAP and ly.end > s0 - FULL_GAP]
                if not block:
                    ok = True
                    break
                now_ = [ly for ly in block if ly.start < s0 + 4.0 + FULL_GAP]
                if not now_:                              # the next protected graphic starts later: a shorter card (>= 4 s) fits before it
                    s1 = fr(min(ly.start for ly in block) - FULL_GAP)
                    ok = True
                    break
                s0 = fr(max(ly.end for ly in now_) + FULL_GAP + 0.1)       # past the gap, never on its rounded edge
            if not ok:
                continue
            if any(ly.kind == kind and abs(ly.start - s0) < float(cfg.get("ref_same_gap_s", REF_SAME_GAP_S)) for ly in plan.layers):
                continue
            mine = _ref_figures(prm)
            if any(ly.kind in REF_MUST and ly.start < s0 + secs + REF_ANY_GAP_S and ly.end > s0 - REF_ANY_GAP_S
                   and (ly.kind == kind or (mine and mine <= _ref_figures(ly.params))) for ly in plan.layers):
                continue                                  # the same figures twice in a row read as one repeated card
            keep = []
            for ly in plan.layers:                        # full-screen cards under it give way (trimmed, or dropped under 2 s)
                if (ly.kind in FULL_KINDS or ly.kind in REF_OVER) and ly.start < s1 and ly.end > s0 and not protected(ly):
                    if s0 - ly.start >= 2.0:
                        ly.end = fr(s0)
                    elif ly.end - s1 >= 2.0:
                        ly.start = fr(s1)
                    else:
                        counts["ref_cards_replaced"] = counts.get("ref_cards_replaced", 0) + 1
                        continue
                keep.append(ly)
            plan.layers[:] = keep
            ly = Layer(kind, s0, s1, dict(prm, csv_graphic=True, ref_must=True), dim=False)
            plan.layers.append(ly)
            _give_way(plan, ly)
            dec = log_by_no.get(str(r["_no"]))
            if dec is not None:
                dec.flags.append(f"dir:ref_{kind}")
                dec.candidates.append({"kind": kind, "score": 0.0, "accepted": True, "start": s0, "end": s1,
                                       "reason": f"direction: reference card in every video ({'strict' if not strict else 'loose'} reading)"})
            counts["ref_cards_added"] = counts.get("ref_cards_added", 0) + 1
            placed += 1
        if placed == 0 and not have:
            why_none[kind] = "every sentence that fits sits on another protected graphic or the opening"
    try:
        plan._ref_missing_why = why_none
    except Exception:  # noqa: BLE001 - a plan without attributes: the report just says 'removed by a later pass'
        pass


# ------------------------------------------------------------------------------------------------ layout choice -----------------------
# What the narration means picks the composition. Existing planner layers are upgraded in place (params only restated, nothing invented):
# quotation -> figure hero, named system -> equipment hero, number -> stat split, dated events -> timeline, claim -> claim layout.
# Supply language that names two or more chain links -> logistics diagram. Two full-frame compositions never meet within FULL_GAP s.
LAYOUT_KINDS = {"lay_figure_hero", "lay_figure_pair", "lay_equipment_hero", "lay_equipment_compare", "lay_stat_split", "lay_timeline", "lay_claim",
                "lay_logistics"}
MOTION_KINDS = {"kit_kinetic", "kit_dossier", "kit_radar", "kit_keywords", "kit_title", "kit_datecard", "kit_quote"}
FULL_KINDS = {"map_card", "timeline", "split_compare", "tac_map", "tac_route", "stat_compare", "kit_icons", "kit_flag", "lay_satellite", "lay_document",
              "kit_chart", "lay_speaker_quote", "kit_chain", "sat_map", "sat_range", "sat_quote", "kit_counter", "kit_forces"} | LAYOUT_KINDS | MOTION_KINDS
FULL_GAP = 1.2
CORNER_KINDS = {"kit_speaker", "kit_stamp", "kit_tag", "kit_ribbon", "kit_sticker", "kit_flyover", "kit_chips", "map_inset", "kit_flag",
                "bc_source", "bc_credit", "bc_label", "bc_caption", "bc_bigword",
                "status_chip", "evidence_card", "source_label"}     # cards that sit in a corner or cross the frame: they coexist with a clip
ICON_GAP = 15.0            # one icon explainer per this many seconds
COUNTRY_MAP_GAP = 30.0     # a country on its own gets a map again only after this long (Ukraine and Russia are named in every other sentence)
_LOGISTICS = [(r"\brefiner(?:y|ies)\b", "Refinery", "flame"), (r"\b(?:pipeline|pipelines)\b", "Pipeline", "pipe"), (r"\b(?:rail|railway|railways|train|trains)\b", "Rail", "truck"),
              (r"\b(?:trucks?|convoys?)\b", "Trucks", "truck"), (r"\b(?:depot|depots|warehouse|warehouses|stockpiles?)\b", "Depot", "shield"),
              (r"\b(?:fuel|oil|diesel|petrol)\b", "Fuel", "flame"), (r"\b(?:ammunition|shells?)\b", "Ammunition", "missile"),
              (r"\b(?:front|frontline|front line)\b", "Front", "soldier")]
_LOGI_TRIGGER = re.compile(r"\b(supply|supplies|supplied|logistics|resupply|fuel|ammunition|pipeline|exports?|imports?|economy|sanctions?|revenue)\b", re.IGNORECASE)


def _near_full(spans: Sequence[Tuple[float, float]], a: float, b: float) -> bool:
    return any(y > a - FULL_GAP and x < b + FULL_GAP for x, y in spans)


def _logistics_nodes(text: str) -> List[Dict[str, str]]:
    hits = []
    for rx, label, icon in _LOGISTICS:
        m = re.search(rx, text, re.IGNORECASE)
        if m:
            hits.append((m.start(), label, icon))
    hits.sort()
    seen, nodes = set(), []
    for _pos, label, icon in hits:
        if label not in seen:
            seen.add(label)
            nodes.append({"label": label, "icon": icon})
    return nodes[:4]


def _yield_headline(plan: Any, a: float, b: float) -> None:
    """A full-frame map placed over a footage headline: the headline ends where the map begins, or goes when too little of it is left."""
    keep = []
    for ly in plan.layers:
        if ly.kind == "shot_headline" and ly.start < b and ly.end > a:
            if a - ly.start >= 1.5:
                ly.end = fr(a)
            else:
                continue
        keep.append(ly)
    plan.layers[:] = keep


def _choose_layouts(plan: Any, rows: Sequence[Dict[str, Any]], cat: Any, log_by_no: Dict[str, Any], counts: Dict[str, int]) -> List[Tuple[float, float]]:
    """Returns the full-frame spans after the pass (maps included) so later decoration respects them."""
    def logged(layer: Any, kind: str, why: str) -> None:
        for r in rows:
            if r["_start"] - 0.01 <= layer.start < r["_end"] + 0.01:
                dec = log_by_no.get(str(r["_no"]))
                if dec is not None:
                    dec.flags.append("dir:layout_" + kind)
                    dec.candidates.append({"kind": kind, "score": 0.0, "reason": "direction: " + why, "accepted": True, "start": layer.start, "end": layer.end})
                break

    spans = sorted((ly.start, ly.end) for ly in plan.layers if ly.kind in FULL_KINDS)

    def drop_kicker(ly: Any) -> None:
        plan.layers[:] = [x for x in plan.layers if not (x.kind == "kicker" and abs(x.start - ly.start) < 0.01 and abs(x.end - ly.end) < 0.01)]

    def convert(ly: Any, kind: str, params: Dict[str, Any], why: str) -> bool:
        others = [s for s in spans if not (abs(s[0] - ly.start) < 1e-6 and abs(s[1] - ly.end) < 1e-6)]
        if _near_full(others, ly.start, ly.end) and not (ly.params or {}).get("csv_graphic"):     # the CSV asked for this one
            counts["layout_skipped_adjacent"] = counts.get("layout_skipped_adjacent", 0) + 1
            return False
        if (ly.params or {}).get("csv_graphic"):
            params = dict(params, csv_graphic=True)    # still the CSV's choice after the layout upgrade
        ly.kind, ly.params, ly.dim = kind, params, True
        drop_kicker(ly)
        if (ly.start, ly.end) not in spans:
            spans.append((ly.start, ly.end))
        counts[kind] = counts.get(kind, 0) + 1
        logged(ly, kind, why)
        return True

    last_big = -999.0
    for ly in sorted(plan.layers, key=lambda x: x.start):
        p = dict(ly.params or {})
        if ly.kind == "figure_card" and p.get("name"):
            convert(ly, "lay_figure_hero", p, "a named person speaks: portrait, name, role, then the statement")
        elif ly.kind == "equipment_card" and p.get("name"):     # a type card too ('Tanks'): labelled silhouette, class row, unverified chip
            p["image_credit"] = p.get("image_credit") or ""
            convert(ly, "lay_equipment_hero", p, "a named system: photo or labelled silhouette with its sourced specs")
        elif ly.kind == "stat_number" and p.get("value") is not None:
            big = (isinstance(p.get("value"), (int, float)) and p.get("value", 0) >= 1000) or p.get("unit") == "%"
            if big and not p.get("claimant") and ly.start - last_big >= 40.0:
                last_big = ly.start               # the headline figure goes large (big-number pass); later numbers get the split layout
                continue
            convert(ly, "lay_stat_split", p, "a stated figure: the number, then what it measures")
        elif ly.kind == "timeline" and len(p.get("events") or []) >= 2:
            items = [{"date": str(e.get("date", "")), "text": str(e.get("label", ""))} for e in p["events"] if isinstance(e, dict) and e.get("date")]
            if len(items) >= 2:
                convert(ly, "lay_timeline", {"title": p.get("title") or "Key dates", "items": items[:6], "times": p.get("times"), "status": p.get("status")},
                        "dated events in the narration's own order")
        elif ly.kind == "evidence_card" and str(p.get("kind")) == "claim" and p.get("words"):
            words = [str(w) for w in p["words"]]
            mk = p.get("mark")
            hl = " ".join(words[mk[0]:mk[1] + 1]) if mk and 0 <= mk[0] <= mk[1] < len(words) else ""
            convert(ly, "lay_claim", {"claim": " ".join(words), "claimant": p.get("claimant") or p.get("outlet") or "", "date": p.get("date") or "", "highlight": hl,
                                      "status": p.get("status") or "claimed", "source": p.get("outlet") or ""}, "a claim: attributed, never stated as fact")

    # supply / economy language naming at least two chain links
    for r in rows:
        dec = log_by_no.get(str(r["_no"]))
        if dec is None:
            continue
        A = S.analyze_scene(str(r.get("text") or ""), cat, r.get("words"), r["_start"], r["_end"])
        for sent in A.sentences:
            if not _LOGI_TRIGGER.search(sent.text):
                continue
            nodes = _logistics_nodes(sent.text)
            if len(nodes) < 2:
                continue
            a, b = _sent_window(A, sent, r["_start"], r["_end"])
            b = max(b, a + 4.2)
            if b > r["_end"] + 0.5 or _near_full(spans, a, b) or any(l.start < b and l.end > a for l in plan.layers if l.kind not in ("kicker", "shot_headline", "status_chip", "kit_badge")):
                continue
            ly = Layer("lay_logistics", fr(a), fr(b), {"title": "Supply chain", "nodes": nodes, "links": []}, dim=True)
            plan.layers.append(ly)
            spans.append((ly.start, ly.end))
            counts["lay_logistics"] = counts.get("lay_logistics", 0) + 1
            logged(ly, "lay_logistics", "supply language naming " + ", ".join(n["label"] for n in nodes))
            break
    # a stat or claim layout leaves half the frame open: the named thing (drones, tanks ...) stands there as a sticker, in the empty half
    # ... but only the part of that half the layout leaves empty (2026-11-09 "no overlapping": the claim panel's stamp sits top-right and
    # the sticker was centred on it): a claim panel keeps its stamp and gets a smaller sticker below it, unless its confirmed / claimed
    # lists fill that column; a stat split with its own side panel has no free half at all
    for ly in [x for x in plan.layers if x.kind in ("lay_stat_split", "lay_claim")]:
        lp = ly.params or {}
        if ly.kind == "lay_claim" and (lp.get("confirmed") or lp.get("claimed")):
            continue
        if ly.kind == "lay_stat_split" and (str(lp.get("text") or "").strip() or lp.get("rows")):
            continue
        spot = {"x": 0.76, "y": 0.66, "size": 220} if ly.kind == "lay_claim" else {"x": 0.72, "y": 0.5, "size": 300}
        row = next((r for r in rows if r["_start"] - 0.01 <= ly.start < r["_end"] + 0.01), None)
        text = str((row or {}).get("text") or "")
        for rx, name, lab in _STICKERS:
            mm = re.search(rx, text, re.IGNORECASE)
            if mm:
                if name == "drone" and re.search(r"\benemy\s+drones?\b", text, re.IGNORECASE):
                    lab = "ENEMY DRONES"
                a = fr(ly.start + 1.0)
                plan.layers.append(Layer("kit_sticker", a, fr(max(a + 2.4, ly.end - 0.3)), dict(spot, name=name, label=lab, label_style="tape"), dim=False))
                counts["layout_sticker"] = counts.get("layout_sticker", 0) + 1
                break
    return sorted((ly.start, ly.end) for ly in plan.layers if ly.kind in FULL_KINDS)


def _extend_into_plate(plan: Any, rows: Sequence[Dict[str, Any]], max_extra: float = 3.0) -> None:
    """Wherever no footage is on screen and no full-frame composition covers the plate, the composition before the gap stays up (its own motion
    carries it) until the next shot or next composition, at most max_extra s longer; failing that the next one starts earlier (layouts only,
    because a map's reveal is timed to the narration). The narration's end is never passed."""
    total = max((r["_end"] for r in rows), default=0.0)
    cover = (LAYOUT_KINDS | {"tac_map", "tac_route", "timeline", "map_card"})
    for _ in range(1):                       # one short hold per gap: a card never stays up through the next sentence's subject
        spans = sorted([(sh.start, sh.end) for sh in plan.shots] + [(ly.start, ly.end) for ly in plan.layers if ly.kind in FULL_KINDS])
        gaps, cur = [], 0.0
        for x, y in spans:
            if x - cur > 0.6:
                gaps.append((cur, x))
            cur = max(cur, y)
        if total - cur > 0.6:
            gaps.append((cur, total))
        if not gaps:
            return
        moved = False
        for g0, g1 in gaps:
            prev = [ly for ly in plan.layers if ly.kind in cover and abs(ly.end - g0) < 0.05 and not (ly.params or {}).get("csv_graphic")]
            if prev and prev[0].kind in cover:
                nxt_starts = [ly.start for ly in plan.layers if ly is not prev[0] and ly.start >= g0 - 0.01
                              and ly.kind not in ("kit_badge", "kicker", "shot_headline", "status_chip")]
                limit = min([g1, g0 + max_extra] + [x - 0.35 for x in nxt_starts])   # never into the next card
                if prev[0].kind in ("tac_map", "tac_route", "map_card"):
                    from .map_build import MAX_MAP_S
                    limit = min(limit, prev[0].start + MAX_MAP_S)          # a map's footage break stays a break
                if limit - g0 < 0.4:
                    continue
                prev[0].end = fr(limit)
                moved = True
                continue
            nxt = [ly for ly in plan.layers if ly.kind in LAYOUT_KINDS and abs(ly.start - g1) < 0.05 and not (ly.params or {}).get("csv_graphic")]
            if nxt:
                nxt[0].start = fr(max(g0, g1 - max_extra))
                moved = True
        if not moved:
            return


def _chapter_flag(rows: Sequence[Dict[str, Any]], row: Dict[str, Any], cat: Any) -> str:
    """The flag of the first country the chapter's opening (its row and the next two) names, if it is a stripe flag; else Ukraine when the
    video is about Ukraine; else '' (no flag is ever guessed)."""
    from .cards_kit import FLAGS
    from .maps_tactical import G

    i = next((k for k, x in enumerate(rows) if x is row), 0)
    for x in rows[i:i + 3]:
        A = S.analyze_scene(str(x.get("text") or ""), cat, x.get("words"), x["_start"], x["_end"])
        for sent in A.sentences:
            for c in _countries(sent):
                f = G.find_country(c.name)
                if f is not None and f.iso in FLAGS:
                    return f.iso
    every = " ".join(str(x.get("text") or "") for x in rows)
    return "UKR" if re.search(r"\bukrain", every, re.IGNORECASE) else ""


_ICON_LINK_VS = re.compile(r"\b(vs|versus|against|than|compared)\b", re.IGNORECASE)
_ICON_LINK_ARROW = re.compile(r"\b(into|then|leads?|turns?|becomes?|so|sent|shipped|moved|feeds?|empt\w*|drain\w*|forc\w*)\b", re.IGNORECASE)


def _icon_scenes(plan: Any, rows: Sequence[Dict[str, Any]], cat: Any, log_by_no: Dict[str, Any], counts: Dict[str, int], maps_rebuilt: bool = False) -> None:
    """Rule 16 (REFERENCE_PATTERNS item 19): a sentence over missing footage that names two to four things the icon set has (drones, air
    defence, ammunition ...) and no place becomes flat icons on a blurred plate, labelled with the narration's own words, linked by an arrow
    (one leads to the next) or VS. At most one per ICON_GAP s; never over another full-frame card. Over footage too: the things named
    explained as icons say more than a clip of something near them."""
    last = -999.0
    block = FULL_KINDS - ({"tac_map", "tac_route", "map_card"} if maps_rebuilt else set())     # short maps give way: map_build redraws them
    for r in rows:
        dec = log_by_no.get(str(r["_no"]))
        if dec is None or not str(r.get("text") or "").strip():
            continue
        A = S.analyze_scene(str(r.get("text") or ""), cat, r.get("words"), r["_start"], r["_end"])
        for sent in A.sentences:
            if _places(sent) or _countries(sent):
                continue                                   # a place belongs on the map
            found: List[Tuple[int, str, str]] = []
            for rx, name, _lab in _STICKERS:
                mm = re.search(rx, sent.text, re.IGNORECASE)
                if mm and name not in [f[1] for f in found] and not any(f[0] <= mm.start() < f[0] + 12 for f in found):
                    found.append((mm.start(), name, mm.group(0)))
            if not 2 <= len(found) <= 4:
                continue
            found.sort()
            a, b = _sent_window(A, sent, r["_start"], r["_end"])
            b = max(b, a + 3.6)
            if a - last < ICON_GAP or any(ly.kind in block and ly.start < b and ly.end > a for ly in plan.layers) or _near_full(
                    [(ly.start, ly.end) for ly in plan.layers if ly.kind in block], a, b):
                continue
            icons = [{"name": nm, "label": word, "start": fr(max(0.3, A.time_at(sent.span[0] + pos) - a))} for pos, nm, word in found]
            link = "vs" if _ICON_LINK_VS.search(sent.text) else "arrow" if _ICON_LINK_ARROW.search(sent.text) else ""
            plan.layers.append(Layer("kit_icons", fr(a), fr(min(b, a + 6.0)), {"icons": icons, "link": link, "title": _phrase(sent.text), "seed": int(r["_no"]) if str(r["_no"]).isdigit() else 0}, dim=False))
            dec.flags.append("dir:icons")
            dec.candidates.append({"kind": "kit_icons", "score": 0.0, "reason": f"direction: {len(icons)} things named, no place: icon explainer",
                                   "accepted": True, "start": fr(a), "end": fr(min(b, a + 6.0))})
            counts["icons"] = counts.get("icons", 0) + 1
            last = a
            break


def _speakers(plan: Any, rows: Sequence[Dict[str, Any]], cat: Any, log_by_no: Dict[str, Any], counts: Dict[str, int]) -> None:
    """Rule 13: a named person introduced with a role over footage gets a speaker card (name, role) top right for 4 s, in the narration's words.
    On a building map the same person is a white card in the stack (map_build.card_for); a card already in that corner is never covered."""
    from .map_build import speaker_of

    corner = ("kit_stamp", "kit_chips", "kit_speaker", "evidence_card", "figure_card") + tuple(FULL_KINDS)
    carded: set = set()
    for r in rows:
        dec = log_by_no.get(str(r["_no"]))
        if dec is None or "no_footage" in dec.flags or not str(r.get("text") or "").strip():
            continue
        A = S.analyze_scene(str(r.get("text") or ""), cat, r.get("words"), r["_start"], r["_end"])
        for sent in A.sentences:
            spk = speaker_of(sent.text)
            at_char = sent.span[0]
            if not spk:                  # a known person named over footage, first time in the video: the catalogue's name and role (a lower third)
                fig = next((e for e in sent.entities if e.kind == "figure" and e.specific and not e.ambiguous and e.entry
                            and (e.id or e.name) not in carded and e.entry.get("role")), None)
                if fig is None:
                    continue
                role = re.split(r"\s+(?:since|from|until)\s+|\s*\(", str(fig.entry["role"]))[0].strip()
                spk = (str(fig.entry.get("name") or fig.name), role[:48])
                at_char = fig.span[0]
            carded.add(spk[0])
            a = fr(max(r["_start"], A.time_at(at_char) + 0.2))
            b = fr(min(r["_end"] + 0.5, a + 4.0))
            if b - a < 1.5 or any(ly.kind in corner and ly.start < b and ly.end > a for ly in plan.layers):
                continue
            plan.layers.append(Layer("kit_speaker", a, b, {"name": spk[0], "role": spk[1]}, dim=False))
            dec.flags.append("dir:speaker")
            dec.candidates.append({"kind": "kit_speaker", "score": 0.0, "reason": f"direction: {spk[0]} introduced as {spk[1]}", "accepted": True, "start": a, "end": b})
            counts["speaker"] = counts.get("speaker", 0) + 1
            break


def _ratios_and_versus(plan: Any, rows: Sequence[Dict[str, Any]], cat: Any, log_by_no: Dict[str, Any], counts: Dict[str, int]) -> None:
    """Rule 14: 'eight in ten X' -> the big-number card '8 in 10' with what it counts; two figures set against each other ('18 compared with
    6', '106 for and 18 against', 'from 6 to 18') -> kit_versus. A plain number card at the same moment is replaced (this one says more);
    a layout or other full-frame card is never covered. At most one per 20 s."""
    from .map_build import ratio_of, versus_of

    block = FULL_KINDS - {"tac_map", "tac_route", "map_card"}
    last = -999.0
    for r in rows:
        dec = log_by_no.get(str(r["_no"]))
        if dec is None or not str(r.get("text") or "").strip():
            continue
        A = S.analyze_scene(str(r.get("text") or ""), cat, r.get("words"), r["_start"], r["_end"])
        for sent in A.sentences:
            vs = versus_of(sent.text)
            rt = None if vs else ratio_of(sent.text)
            if not (vs or rt):
                continue
            a = fr(max(r["_start"], A.time_at(sent.span[0]) + 0.2))
            b = fr(min(r["_end"] + 0.5, a + 4.2))
            if b - a < 2.0 or a - last < 20.0 or any(ly.kind in block and ly.start < b and ly.end > a for ly in plan.layers):
                continue
            if any((ly.params or {}).get("csv_graphic") and ly.start < b and ly.end > a for ly in plan.layers):
                continue                          # the CSV chose this scene's graphic
            plan.layers[:] = [ly for ly in plan.layers if not (ly.kind in ("stat_number", "kit_bignum", "kicker") and ly.start < b and ly.end > a)]
            if vs:
                plan.layers.append(Layer("kit_versus", a, b, dict(vs, title=""), dim=True))
            else:
                plan.layers.append(Layer("kit_bignum", a, b, {"value": rt["value"], "label": rt["label"].upper(), "sub": rt["sub"], "colour": "yellow",
                                                              "count": False}, dim=True))
            rule = "versus" if vs else "ratio"
            dec.flags.append("dir:" + rule)
            dec.candidates.append({"kind": "kit_versus" if vs else "kit_bignum", "score": 0.0, "reason": f"direction: {rule} stated in the narration",
                                   "accepted": True, "start": a, "end": b})
            counts[rule] = counts.get(rule, 0) + 1
            last = a
            break


# ------------------------------------------------------------------------------------------------ the pass ----------------------------
def apply(plan: Any, rows: Sequence[Dict[str, Any]], cfg: Dict[str, Any], cat: Any) -> Dict[str, Any]:
    counts: Dict[str, int] = {}
    log_by_no = {str(d.scene_no): d for d in plan.log}
    rows = sorted(rows, key=lambda r: (r["_start"], str(r["_no"])))
    meta_by_start = {fr(r["_start"]): (r.get("footage_meta") or {}) for r in rows}
    layout_spans: List[Tuple[float, float]] = []
    _csv_graphics(plan, rows, cfg, cat, log_by_no, counts)     # what the CSV's graphic column asks for goes in first; the rules fill around it
    if cfg.get("layouts", True):
        layout_spans = _choose_layouts(plan, rows, cat, log_by_no, counts)
    busy = _Busy(plan.layers)
    new_layers: List[Layer] = []

    def add(kind: str, a: float, b: float, params: Dict[str, Any], dec: Any, rule: str, why: str, scene_end: float, dim: Optional[bool] = None) -> bool:
        a, b = fr(a), fr(min(b, scene_end + 0.5))
        if b - a < 0.8:
            return False
        if kind == "tac_map":                     # the map follows the narration: pins, colours, movement and camera on the words
            params = _narrate_map(params, text, A, a, _countries_in(A))
        ly = Layer(kind, a, b, params, dim=(kind in DIM) if dim is None else dim)
        new_layers.append(ly)
        busy.add(a, b, kind)
        dec.flags.append("dir:" + rule)
        dec.candidates.append({"kind": kind, "score": 0.0, "reason": f"direction: {why}", "accepted": True, "start": a, "end": b})
        counts[rule] = counts.get(rule, 0) + 1
        return True

    last_kind = ""
    last_at: Dict[str, float] = {}
    ribbon_cuts: List[float] = []
    full_spans = [(ly.start, ly.end) for ly in plan.layers if ly.kind in FULL_KINDS]
    first_scene = True
    gap_notes: List[str] = []

    for r in rows:
        no, st, en = r["_no"], r["_start"], r["_end"]
        dec = log_by_no.get(str(no))
        text = str(r.get("text") or "")
        if dec is None or not text.strip():
            first_scene = False
            continue
        has_footage = "no_footage" not in dec.flags
        meta = r.get("footage_meta") or {}
        cls = _meta_class(meta) if "no_footage" not in dec.flags else ""
        A = S.analyze_scene(text, cat, r.get("words"), st, en)
        picked: Optional[str] = None

        # ---- 8 ribbon (topic change) -----------------------------------------------------------------------------------------
        first = A.sentences[0] if A.sentences else None
        topic_change = bool(first and _TOPIC.search(first.text))
        from .map_build import chapter_of

        chap = chapter_of(first.text) if first else None
        if chap:                          # a chapter opener: yellow chip and subtitle over whatever is on screen
            a0 = max(st, A.time_at(first.span[0]))
            iso = _chapter_flag(rows, r, cat) if cfg.get("flags", True) and a0 >= 1.0 else ""
            if iso:                       # the flag waves for a moment before the chapter opens
                add("kit_flag", a0 - 0.9, a0, {"iso3": iso}, dec, "flag", f"{iso} flag before {chap[0].title()}", en, dim=False)
            plan.layers[:] = [ly for ly in plan.layers if not (ly.kind in ("stat_number", "kit_bignum", "lay_stat_split", "kicker")      # 'Chapter 2' is
                                                                and ly.start < a0 + 3.6 and ly.end > a0 and st - 0.01 <= ly.start < en
                                                                and not (ly.params or {}).get("csv_graphic"))]  # not a statistic
            if add("kit_chapter", a0, a0 + 3.6, {"label": chap[0], "sub": chap[1]}, dec, "chapter", f"'{chap[0].title()}' opens a chapter", en + 3.0, dim=False):
                last_at["kit_ribbon"] = st
                ribbon_cuts.append(st)
        elif topic_change and not first_scene and st - last_at.get("kit_ribbon", -999) >= 60.0:
            m = _TOPIC.search(first.text)
            key = m.group(1).lower()
            label = _RIBBON_TEXT.get(key, "NEXT")
            slot = busy.free(st, min(en, st + 1.6), 1.2, ignore=("shot_headline",))
            if slot and add("kit_ribbon", slot[0], slot[0] + 1.3, {"text": label, "colour": "red"}, dec, "ribbon", f"topic change ('{key}')", en, dim=False):
                last_at["kit_ribbon"] = st
                ribbon_cuts.append(st)

        # ---- 5a chart: three or more labelled figures in one sentence are a chart, not one big number -----------------------------------
        if cfg.get("charts", True) and last_kind != "kit_chart":
            from . import graphics_lib as _gl

            for sent in A.sentences:
                ch = _gl.chart_of(sent.text, sent.numbers)
                if not ch:
                    continue
                old = next((ly for ly in plan.layers if ly.kind in ("stat_number", "kit_bignum", "stat_compare") and st - 0.01 <= ly.start < en
                            and not (ly.params or {}).get("csv_graphic")), None)
                if old is None:
                    break
                a0, b0 = old.start, min(en + 0.5, max(old.end, old.start + 5.0))
                plan.layers[:] = [x for x in plan.layers if not (x.kind == "kicker" and abs(x.start - old.start) < 0.01)]
                old_span = (old.start, old.end, old.kind)
                old.kind, old.params, old.dim, old.end = "kit_chart", ch, False, fr(b0)
                busy.items = [x for x in busy.items if x != old_span] + [(old.start, old.end, "kit_chart")]   # the next scene sees the real span
                dec.flags.append("dir:chart")
                dec.candidates.append({"kind": "kit_chart", "score": 0.0, "reason": f"direction: {len(ch['items'])} labelled figures in one sentence",
                                       "accepted": True, "start": a0, "end": old.end})
                counts["chart"] = counts.get("chart", 0) + 1
                last_at["kit_chart"] = st
                picked = picked or "kit_chart"
                break

        # ---- 5 big number (swap of an accepted stat_number) ------------------------------------------------------------------------
        for ly in plan.layers:
            if ly.kind == "stat_number" and st - 0.01 <= ly.start < en and st - last_at.get("kit_bignum", -999) >= 40.0 and last_kind != "kit_bignum":
                p = ly.params or {}
                big = (isinstance(p.get("value"), (int, float)) and p.get("value", 0) >= 1000) or p.get("unit") == "%"
                if big and not p.get("claimant"):
                    shown = str(p.get("shown") or p.get("value"))
                    ly.kind = "kit_bignum"
                    ly.dim = True
                    ly.params = {"value": shown if not isinstance(p.get("value"), int) or p.get("suffix") else p["value"], "label": str(p.get("label") or "").upper(),
                                 "sub": str(p.get("sub") or ""), "colour": p.get("colour") or "yellow"}
                    if p.get("suffix") == "%":
                        ly.params["value"] = shown
                    plan.layers[:] = [x for x in plan.layers if not (x.kind == "kicker" and abs(x.start - ly.start) < 0.01 and abs(x.end - ly.end) < 0.01)]
                    dec.flags.append("dir:bignum")
                    dec.candidates.append({"kind": "kit_bignum", "score": 0.0, "reason": "direction: headline figure shown large", "accepted": True,
                                           "start": ly.start, "end": ly.end})
                    counts["bignum"] = counts.get("bignum", 0) + 1
                    last_at["kit_bignum"] = st
                    picked = picked or "kit_bignum"
                    break

        # ---- per sentence proposals (at most one more decoration per scene) ----------------------------------------------------------
        proposals: List[Tuple[int, str, float, float, Dict[str, Any], str, str, Optional[bool]]] = []
        for sent in A.sentences:
            a, b = _sent_window(A, sent, st, en)
            # 3 claim stamp
            m = _CLAIM.search(sent.text)
            if m and not sent.citation:      # a cited source already gets its own evidence card
                status = "unverified" if _UNVERIFIED.search(sent.text) else "disputed" if _DISPUTED.search(sent.text) else "claimed"
                ka = max(a, A.time_at(sent.span[0] + m.start()) - 0.2)
                proposals.append((1, "kit_stamp", ka, min(en, ka + 4.5), {"status": status, "pos": "upper-right"}, "stamp", f"'{m.group(0)}' marks a {status} statement", None))
            # 2a reference satellite map (a named crossing) and icon chain (counted things of different kinds)
            if cfg.get("satmaps", True) and st - last_at.get("sat_map", -999) >= 40.0:
                sm = _sat_of(sent)
                if sm:
                    proposals.append((2, "sat_map", a, max(b, a + 6.0), sm, "satmap", "a crossing between two named shores", False))
            if cfg.get("chains", True) and st - last_at.get("kit_chain", -999) >= 30.0:
                from . import graphics_ref as _gr

                cc = _gr.chain_of(sent.text, _STICKERS)
                if cc:
                    proposals.append((2, "kit_chain", a, max(b, a + 5.5), cc, "chain", f"{len(cc['items'])} counted things in one sentence", False))
            if cfg.get("ref_graphics", True):
                why_ = {"sat_range": "a stated reach from a named place", "kit_forces": "two sides' counts of the same thing",
                        "kit_counter": "a figure that rose or fell from X to Y", "sat_quote": "quoted words about a named place"}
                for k_, prm in _ref_options(sent, A.sentences):
                    if st - last_at.get(k_, -999) >= (30.0 if k_.startswith("kit_") else 40.0):
                        proposals.append((2, k_, a, max(b, a + (6.0 if k_.startswith("sat_") else 5.0)), prm, k_, why_[k_], False))
                        break
            # 2 tactical map
            pl, co = _places(sent), _countries(sent, as_place=True)
            moving = bool(sent.motion) or bool(_STRIKE.search(sent.text))
            if len(pl) >= 2 or (pl and moving):
                p = _tac_params(sent, pl, co, False)
                if p:
                    proposals.append((2, "tac_map", a, max(b, a + 4.2), p, "tacmap", f"{len(pl)} named place(s) with movement/strike language" if moving else f"{len(pl)} named places", False))
            elif len(pl) == 1 and not has_footage:
                p1 = _tac_params(sent, pl, co, False)
                if p1:
                    proposals.append((4, "tac_map", a, max(b, a + 4.0), p1, "tacmap", "one named place and no footage: a location map", False))
            elif len(co) >= 2 and not pl:
                ctx_key = "ctx:" + "|".join(sorted(c.name for c in co))   # the same wide view of the same countries says nothing new a minute later
                if st - last_at.get(ctx_key, -1e9) >= CONTEXT_REPEAT_S:
                    last_at[ctx_key] = st
                    proposals.append((4, "tac_map", a, max(b, a + 4.0), _tac_params(sent, [], co, True), "tacmap", "country-to-country context", False))
            elif pl and has_footage:      # one named place over footage: a short map shows where it is, then back to the clip
                p1 = _tac_params(sent, pl, co, False)
                if p1:
                    proposals.append((4, "tac_map", a, max(b, a + 4.0), p1, "tacmap", "a named place over footage: where it is", False))
            elif co and not pl and st - max((last_at.get("country:" + c.name, -999.0) for c in co), default=-999.0) >= COUNTRY_MAP_GAP:
                pc = _tac_params(sent, [], co, True)
                if pc:
                    proposals.append((5, "tac_map", a, max(b, a + 4.0), pc, "tacmap", f"{co[0].name} named: where it sits", False))
            # 6 enumeration
            if _ORDINAL.search(sent.text) and len(_ORDINAL.findall(sent.text)) >= 2:
                segs = [s_.strip(" ,;") for s_ in re.split(r"\b(?:first|second|third|fourth)\b", sent.text, flags=re.IGNORECASE)[1:] if s_.strip(" ,;")]
                if 2 <= len(segs) <= 4:
                    chips = [{"title": f"{i + 1} · " + " ".join(sg.split()[:6]).rstrip(",."), "sub": "", "variant": ("red" if i == 0 else "dark")} for i, sg in enumerate(segs)]
                    proposals.append((3, "kit_chips", a, max(b, a + 4.0), {"chips": chips, "side": "right"}, "enum", "ordinal items", None))
            else:
                its = _items(sent.text)
                if its:
                    proposals.append((3, "kit_recap", a, max(b, a + 4.0), {"items": [i[:1].upper() + i[1:] for i in its]}, "enum", f"{len(its)} short list items", True))
            # 7 scale / sticker
            ms = _SCALE.search(sent.text)
            if ms and (cls in ("", "ai", "illustrative", "stock", "archive") or not has_footage):
                nraw = ms.group(1).lower()
                n_ = int(nraw) if nraw.isdigit() else _NUMWORD.get(nraw, 0)
                if 2 <= n_ <= 20:
                    proposals.append((3, "kit_scale", a, max(b, a + 3.6), {"n": n_, "label": f"{n_} {ms.group(2).upper()} · SINGLE FILE", "bar": "pipe"}, "scale", "stated count in single file", True))
            if not has_footage or cls in ("ai", "illustrative", "stock"):
                for rx, name, lab in _STICKERS:
                    mm = re.search(rx, sent.text, re.IGNORECASE)
                    if mm:
                        ka = max(a, A.time_at(sent.span[0] + mm.start()) - 0.3)
                        proposals.append((5, "kit_sticker", ka, max(min(b, ka + 3.2), ka + 2.4), {"name": name, "x": 0.68, "y": 0.46, "size": 260, "label": lab, "label_style": "tape"}, "sticker",
                                          f"'{mm.group(0)}' named over {'missing' if not has_footage else 'generic'} footage", True))
                        break
            # 4b cited report -> the document page with the reported words highlighted (full frame, the clip returns after it)
            if cfg.get("articles", True) and sent.citation is not None and st - last_at.get("lay_document", -999) >= 30.0:
                from . import graphics_lib as _gl

                art = _gl.article_of(sent)
                if art:
                    ka = max(a, st + 0.2)
                    if r.get("footage"):
                        art = dict(art, plate=str(r["footage"]), plate_t=1.0)       # the reference's blurred plate: the scene's own clip
                    proposals.append((3, "lay_document", ka, min(b + 1.0, ka + 5.0), art, "article", f"a report cited ({art['outlet']})", False))
            # 4c drones / missiles / aircraft launched or flying: the named system crosses the frame as the words are spoken
            if cfg.get("flyovers", True) and st - last_at.get("kit_flyover", -999) >= 25.0:
                from . import graphics_lib as _gl

                fo = _gl.flyover_of(sent.text)
                if fo:
                    mm = re.search(r"\b" + re.escape(fo["label"].split()[0].lower()), sent.text.lower())
                    ka = max(a, A.time_at(sent.span[0] + mm.start()) - 0.3) if mm else max(a, st + 0.3)
                    proposals.append((4, "kit_flyover", max(st + 0.2, ka - 1.5), en + 0.5, fo, "flyover", f"'{fo['label'].lower()}' in flight", False))
            # 4 emphasis tag
            idx = sent.index
            if (idx == 0 and topic_change and not first_scene) or _POINT.search(sent.text):
                h = _phrase(sent.text)
                if h:
                    proposals.append((6, "kit_tag", max(a, st + 0.3), min(b, max(a, st + 0.3) + 3.0), {"text": h, "pos": "top-left", "style": "hook"}, "tag", "the point of a section", False))

        proposals.sort(key=lambda x: x[0])
        # an existing plain map card of this scene (no territorial control layer, no snapshot) is upgraded in place to the tactical map
        tac = next((x for x in proposals if x[1] == "tac_map"), None)
        if tac is not None and picked is None:
            old = next((ly for ly in plan.layers if ly.kind == "map_card" and st - 0.01 <= ly.start < en
                        and not ((ly.params or {}).get("control") or (ly.params or {}).get("snapshot"))), None)
            if old is not None and last_kind != "tac_map":
                was_csv = bool((old.params or {}).get("csv_graphic"))
                old.kind, old.params, old.dim = "tac_map", _narrate_map(tac[4], text, A, old.start, _countries_in(A)), False
                if was_csv:
                    old.params["csv_graphic"] = True
                dec.flags.append("dir:tacmap")
                dec.candidates.append({"kind": "tac_map", "score": 0.0, "reason": "direction: " + tac[6] + " (replaces the plain map card)", "accepted": True,
                                       "start": old.start, "end": old.end})
                counts["tacmap"] = counts.get("tacmap", 0) + 1
                last_at["tac_map"] = st
                picked = "tac_map"
        proposals = [x for x in proposals if not (picked == "tac_map" and x[1] == "tac_map")]
        for pri, kind, a, b, params, rule, why, dim in proposals:
            if picked is not None and kind not in ("kit_stamp", "kit_flyover"):
                continue                                  # an overlay (stamp, fly-over) may still join the scene's one graphic
            if kind == last_kind and not (kind == "tac_map" and a - last_at.get("tac_map_end", -999.0) >= 4.0):
                continue                                  # two maps in a row only with time between them
            if kind == "kit_tag" and st - last_at.get("kit_tag", -999) < 25.0:
                continue
            ign = ("shot_headline",) if kind in ("kit_stamp", "kit_sticker", "kit_scale", "kit_recap", "kit_chips", "kit_tag", "tac_map", "lay_document",
                                                 "kit_flyover", "sat_map", "kit_chain", "sat_range", "sat_quote", "kit_counter", "kit_forces") else ()
            need = {"sat_map": 4.0, "kit_chain": 3.4, "sat_range": 4.0, "sat_quote": 4.0, "kit_counter": 3.4, "kit_forces": 3.4, "tac_map": 3.6, "kit_stamp": 1.4, "kit_flyover": 2.2, "lay_document": 3.4, "kit_tag": 2.0, "kit_recap": 3.0, "kit_chips": 3.0, "kit_sticker": 2.2, "kit_scale": 3.0}.get(kind, 2.0)
            slot = busy.free(a, min(b + (1.0 if kind in ("tac_map", "kit_recap", "kit_chips") else 0.0), en + 0.5), need, ignore=ign)
            if not slot:
                continue
            end = slot[1] if kind not in ("kit_stamp", "kit_flyover") else min(slot[1], slot[0] + (2.6 if kind == "kit_stamp" else 3.6))
            if kind in ("tac_map", "sat_map", "kit_chain", "sat_range", "sat_quote", "kit_counter", "kit_forces") and _near_full([sp for sp in full_spans], slot[0], end):
                after = max((y for x, y in full_spans if x < end and y + FULL_GAP > slot[0]), default=slot[0])
                if end - (after + FULL_GAP) < need:
                    continue                              # no two full-frame compositions back to back
                slot = (fr(after + FULL_GAP), end)        # the map waits for the card before it to clear
            if kind == "kit_tag" and has_footage and cfg.get("layouts", True):
                kind, params, rule = "lay_inset", {"caption": params["text"], "caption_sub": "", "notes": []}, "inset"
            if add(kind, slot[0], end, params, dec, rule, why, en, dim=dim):
                last_at[kind] = st
                if kind in ("lay_document", "sat_map", "kit_chain", "sat_range", "sat_quote", "kit_counter", "kit_forces"):
                    full_spans.append((slot[0], end))
                    _yield_headline(plan, slot[0], end)
                if kind == "tac_map":
                    full_spans.append((slot[0], end))
                    last_at["tac_map_end"] = end
                    _yield_headline(plan, slot[0], end)
                    for sent_ in A.sentences:
                        for c in _countries(sent_):
                            last_at["country:" + c.name] = st
                if kind not in ("kit_stamp", "kit_flyover"):     # overlays join the scene's one graphic; they do not take its place
                    picked = picked or kind
                elif kind == "kit_stamp":
                    picked = picked or kind

        if picked and picked != "kit_stamp":
            last_kind = picked
        first_scene = False

    plan.layers.extend(new_layers)
    looks = ("table", "blueprint")       # maps differ from one to the next unless the caller pins a look; 2026-11-10 owner: no dark "night" look
    for i, ly in enumerate(sorted((x for x in plan.layers if x.kind in ("tac_map", "tac_route")), key=lambda x: x.start)):
        if isinstance(ly.params, dict) and not ly.params.get("look") and ly.params.get("theme") != "political":
            ly.params["look"] = cfg.get("map_look") or looks[i % len(looks)]
    if cfg.get("icons", True):
        _icon_scenes(plan, rows, cat, log_by_no, counts, maps_rebuilt=bool(cfg.get("map_build", True)))
    if cfg.get("map_build", True):     # one map that builds across each stretch without footage (map_build.py)
        from . import map_build as _mb

        _mb.build(plan, rows, cat, log_by_no, counts, gap_notes, tuple(FULL_KINDS - {"tac_map", "tac_route", "map_card"}),
                  broll=bool(cfg.get("broll", True) and plan.shots))
    _speakers(plan, rows, cat, log_by_no, counts)
    if cfg.get("subject_pictures", True):        # a sentence about a catalogue person shows that person (subjects.py)
        from . import subjects as _subj
        from .broadcast import _fits as _bc_fits

        _subj.apply(plan, rows, cat, log_by_no, counts, set(FULL_KINDS), _bc_fits)
    _ratios_and_versus(plan, rows, cat, log_by_no, counts)
    if cfg.get("layouts", True):
        _extend_into_plate(plan, rows)
    for ov in [x for x in plan.layers if x.kind in ("kit_stamp",)]:       # a stamp lands on the footage or plate, never on top of a layout panel
        for lay in plan.layers:
            if lay.kind in LAYOUT_KINDS and lay.start < ov.start < lay.end and ov.start - lay.start >= 3.0:
                lay.end = fr(ov.start - 0.15)
    if cfg.get("broll", True):            # short clips end with their clip; the gaps they and the map breaks leave go back to the video's own footage
        earned_paths = sorted({r["footage"] for r in earned_rows(rows)})
        _fit_short_clips(plan, counts, earned=earned_paths)
        _broll_returns(plan, rows, log_by_no, meta_by_start, counts, earned=earned_paths)
    _no_empty_stretch(plan, rows, cat, log_by_no, counts, gap_notes, motion=bool(cfg.get("motion_fill", True)))
    _csv_wins(plan, counts)
    if cfg.get("campaign_timeline", True):        # dated strike lines summed up ('seven targets in nine days'): one timeline of them
        _campaign_timeline(plan, rows, counts)
    if cfg.get("strike_maps", True):              # a strike on a named place: the missile flies to it on the map (the most engaging card)
        _strike_maps(plan, rows, cat, log_by_no, counts)
    if cfg.get("point_maps", True):               # a bare country map points at the place the story is about (pin, ring, push-in)
        _point_bare_maps(plan, rows, cat, counts)
    if cfg.get("graphic_floor", True):
        _graphic_floor(plan, rows, cat, log_by_no, counts, float(cfg.get("graphic_gap", GRAPHIC_GAP)), float(cfg.get("first_at", 4.0)),
                       layouts=bool(cfg.get("layouts", True)))
    if cfg.get("story_timeline", True):
        _story_timeline(plan, rows, counts)
    if cfg.get("ref_cards_always", True):         # owner 2026-11-18: all six reference cards in every War video
        _ensure_ref_cards(plan, rows, cat, log_by_no, counts, cfg)
    if cfg.get("every_graphic", True) and cfg.get("motion_fill", True):   # owner 2026-11-30: all the graphics in every video (the old tag-only mode keeps its tags)
        _use_every_graphic(plan, rows, cfg, cat, counts)

    ev_stats: Dict[str, Any] = {}
    if cfg.get("map_events", True):               # what the script says changed hands, and strategic sites it names, on the tactical maps
        from . import map_events as _me

        ev_stats = _me.attach(plan, rows, cfg, cat)
        ev_stats["linked_maps"] = _me.continuity(plan) if cfg.get("map_continuity", True) else 0
        for k_, v_ in ev_stats.items():
            if v_:
                counts["map_" + k_] = v_
    fl_stats: Dict[str, Any] = {}
    if cfg.get("frontline", True):                # sourced front lines on the territorial maps (frontline.py); no library -> nothing happens
        from . import frontline as _fl

        fl_stats = _fl.attach(plan, rows, cfg)
        if fl_stats.get("attached"):
            counts["frontline"] = fl_stats["attached"]
    st_stats: Dict[str, Any] = {}
    if cfg.get("story", True):                    # long map runs get cards on the narration's beats; the opening becomes a montage hook
        from . import story as _story

        st_stats["rhythm"] = _story.map_rhythm(plan, rows, cat, cfg)
        for ly in plan.layers:                    # a map that now starts after a card travels on from the map before it again
            if ly.kind == "tac_map" and isinstance(ly.params, dict):
                ly.params.pop("enter_from", None)
        if cfg.get("map_events", True) and cfg.get("map_continuity", True):
            from . import map_events as _me2

            st_stats["linked_maps"] = _me2.continuity(plan)
        st_stats["hook"] = _story.hook(plan, rows, cfg)
        if cfg.get("storyline", True):
            from . import storyline as _sl

            st_stats["roadmap"] = _sl.roadmap(plan, rows, cat)
            st_stats.update(_sl.callbacks_and_recap(plan, rows, cat))
            st_stats["flashes"] = _sl.flashes(plan, rows, cat)
        for k_, v_ in list(st_stats["rhythm"].items()) + list(st_stats["hook"].items()) + [(k, v) for k, v in st_stats.items() if isinstance(v, int)]:
            if v_:
                counts["story_" + k_] = v_
    if cfg.get("broadcast", True):                # news-documentary marks on the footage: source tag, keyword label, caption box, big figure
        from . import broadcast as _bc

        bc = _bc.apply(plan, rows, cfg, cat)
        for k_, v_ in bc.items():
            if v_:
                counts["bc_" + k_] = v_
    full_spans = [(ly.start, ly.end) for ly in plan.layers if ly.kind in FULL_KINDS]

    if cfg.get("protect_earned", True):           # the director's clips are the film: graphics go over them (protect_earned)
        protect_earned(plan, rows, counts, log_by_no)
        full_spans = [(ly.start, ly.end) for ly in plan.layers if ly.kind in FULL_KINDS]
    # ---- 9 badges (replace the equivalent old illustrative chip) ---------------------------------------------------------------------
    for r in rows:
        dec = log_by_no.get(str(r["_no"]))
        path = r.get("footage")
        if not path or dec is None or "no_footage" in dec.flags:
            continue
        cls = _meta_class(r.get("footage_meta") or {})
        if cls not in ("ai", "user", "archive", "illustrative", "stock"):
            continue
        st, en = r["_start"], r["_end"]
        chips = [ly for ly in plan.layers if ly.kind == "status_chip" and ly.start >= st - 0.01 and ly.end <= en + 0.6]
        if chips and not all(str((c.params or {}).get("text", "")).upper().startswith("ILLUSTRATIVE") for c in chips):
            continue                      # a disputed / recycled chip is a different statement: keep it, skip the badge
        plan.layers[:] = [ly for ly in plan.layers if ly not in chips]
        kind = {"ai": "ai", "user": "user", "archive": "archive", "illustrative": "illustrative", "stock": "illustrative"}[cls]
        a0, b0 = fr(st + 0.3), fr(max(st + 0.3, en - 0.2))
        cuts = sorted((x, y) for x, y in full_spans if y > a0 and x < b0)      # not drawn over an opaque map: it is split around it
        cur = a0
        for x, y in cuts + [(b0, b0)]:
            if x - cur >= 1.0:
                plan.layers.append(Layer("kit_badge", fr(cur), fr(x), {"kind": kind}, dim=False))
                counts["badges"] = counts.get("badges", 0) + 1
            cur = max(cur, y)

    # ---- 1 treatment ------------------------------------------------------------------------------------------------------------------
    hard = [x for x in ribbon_cuts]
    if cfg.get("split_shots", True):
        _split_long_shots(plan, meta_by_start, counts)
    if cfg.get("story", True) and cfg.get("storyline", True):     # strike lines over fitting footage cut faster (rhythm by meaning)
        from . import storyline as _sl2

        counts["story_paced"] = _sl2.pace(plan, rows, cat)
    eng: Dict[str, Any] = {}
    if cfg.get("engagement", True):               # where would it sag? measured on the plan; slow stretches of fitting footage re-cut
        from . import engagement as _eng

        eng = _eng.check(plan, rows)
        if cfg.get("engagement_fix", True):
            n_fix = _eng.fix(plan, rows, eng)
            if n_fix:
                eng = _eng.check(plan, rows)
                eng["fixed"] = n_fix
                counts["engagement_fixed"] = n_fix
    _treat_shots(plan, meta_by_start, hard, full_spans, counts, film=bool(cfg.get("film_grade", True)),
                 dissolves=bool(cfg.get("dissolves", False)))   # hard cuts like the reference: a cross-fade shows two clips at once
    if cfg.get("text_clear", True):               # one text layer at a time on screen (before coverage: any gap it opens is filled or flagged)
        _text_layers_clear(plan, counts)
    _final_coverage(plan, max((r["_end"] for r in rows), default=0.0), counts, float((st_stats.get("hook") or {}).get("window") or 0.0))
    _cover_plate(plan, rows, cat, log_by_no, counts, max((r["_end"] for r in rows), default=0.0))
    if cfg.get("harden", True):
        _harden(plan, rows, cat, log_by_no, counts, max((r["_end"] for r in rows), default=0.0), float((st_stats.get("hook") or {}).get("window") or 0.0), cfg)
    if cfg.get("protect_earned", True):
        protect_earned(plan, rows, counts, log_by_no)
    if cfg.get("picture_floor", True):            # at least PICTURE_FLOOR of the film is full-screen video or pictures (owner 2026-11-12)
        _picture_floor(plan, max((r["_end"] for r in rows), default=0.0), counts, float(cfg.get("picture_floor_share", PICTURE_FLOOR)))
    if cfg.get("clean_opening", True):            # the first seconds show the film's own pictures full screen (owner 2026-11-16)
        _clean_opening(plan, counts, float(cfg.get("clean_opening_s", OPEN_CLEAN_S)), rows)
    if cfg.get("limit_fillers", True):
        _limit_fillers(plan, rows, cat, counts)
    if cfg.get("opening_map_cap", True):
        _opening_map_cap(plan, counts)
    _chips_clear(plan, counts)
    if cfg.get("no_flash", True):                 # last word: nothing seen for a split second (a cut inside a clip, a glimpse between cards)
        no_flash(plan, counts)
    counts["empty_stretches"] = len(gap_notes)
    if eng:
        have = {k: sum(1 for ly in plan.layers if ly.kind == k) for k in REF_MUST}
        eng["ref_cards"] = {"have": have, "missing": [k for k, n in have.items() if not n],
                            "why": {k: v for k, v in (getattr(plan, "_ref_missing_why", None) or {}).items() if not have.get(k)}}
    return {"counts": counts, "notes": gap_notes, "frontline": fl_stats, "map_events": ev_stats, "story": st_stats, "engagement": eng}


OPEN_MAP_WINDOW_S = 60.0     # the first minute: the reference cuts 13-23 times in it (8 Bastion Nations films, 2026-11-30); ours 7
OPEN_MAP_MAX_S = 12.0        # ... so a map there holds at most this long when the scene's own footage can take over


def _opening_map_cap(plan: Any, counts: Dict[str, int]) -> None:
    """Kharkiv render (2026-11-30): one map held 0:24-0:57. In the first minute a full map longer than OPEN_MAP_MAX_S ends there when real
    footage lies under the rest of its span (the clip then plays); with nothing under it the map stays (never a bare plate)."""
    maps = {"tac_map", "tac_route", "map_card"}
    for ly in plan.layers:
        if ly.kind not in maps or ly.start >= OPEN_MAP_WINDOW_S or ly.end - ly.start <= OPEN_MAP_MAX_S + 0.5:
            continue
        cut = fr(ly.start + OPEN_MAP_MAX_S)
        rest = ly.end - cut
        under = sum(max(0.0, min(sh.end, ly.end) - max(sh.start, cut)) for sh in plan.shots if _is_footage(sh.path))
        if rest <= 0 or under < 0.9 * rest:
            continue
        ly.end = cut
        for o in plan.layers:          # marks that only lived on the map end with it
            if o is not ly and (o.params or {}).get("on_map") and o.start < ly.end + 0.01 and o.end > cut:
                o.end = cut
        counts["opening_maps_cut"] = counts.get("opening_maps_cut", 0) + 1


TEXT_CARDS = {"kit_kinetic", "kit_title", "kit_datecard", "kit_dossier", "kit_radar", "kit_keywords"}
TEXT_CARD_GAP_S = 180.0      # owner 2026-11-30: "the same graphics that are dumb": one typed-text card per 3 min (Bastion: ~5 in 16 min)...
FLAG_MAX_S = 1.5             # ... and a full-screen flag is a transition, not a 6 s screen


def _limit_fillers(plan: Any, rows: Sequence[Dict[str, Any]], cat: Any, counts: Dict[str, int]) -> None:
    last = -1e9
    pool = _library_pool()
    used: set = {str(sh.path) for sh in plan.shots}
    for ly in sorted([x for x in plan.layers if x.kind in TEXT_CARDS | {"kit_flag"}], key=lambda x: x.start):
        p = ly.params or {}
        if p.get("csv_graphic") or p.get("over"):
            continue                                  # what the CSV asked for, and text that sits on a playing clip, stay
        if ly.kind == "kit_flag":
            if ly.end - ly.start > FLAG_MAX_S:
                _hand_back(plan, ly, fr(ly.start + FLAG_MAX_S), counts)
            continue
        if ly.start - last >= TEXT_CARD_GAP_S:
            last = ly.start
            if ly.end - ly.start > TEXT_FILL_MAX_S:
                _hand_back(plan, ly, fr(ly.start + TEXT_FILL_MAX_S), counts)
            if ly.end - ly.start > TEXT_FILL_MAX_S + 0.5:  # test 7: no clip after it could start earlier, so 4.2 s of plain type stayed
                row = next((r for r in rows if r["_start"] - 0.01 <= ly.start < r["_end"]), None)
                _clip_for_filler(plan, ly, rows, row, pool, used, counts, keep=TEXT_FILL_MAX_S)
            continue
        row = next((r for r in rows if r["_start"] - 0.01 <= ly.start < r["_end"]), None)
        rich = _rich_for(row, cat) if row is not None else None
        if rich is not None and not any(x.kind == rich.kind and abs(x.start - ly.start) < RICH_REPEAT_S for x in plan.layers):
            rich.start, rich.end = ly.start, ly.end
            rich.params = dict(rich.params or {}, fill=True)
            plan.layers[plan.layers.index(ly)] = rich
            counts["fillers_to_rich"] = counts.get("fillers_to_rich", 0) + 1
            continue
        if _clip_for_filler(plan, ly, rows, row, pool, used, counts):
            continue                                  # a clip of the line's kind (or the chapter's) instead of typed text on a plate
        prev_map = max((x for x in plan.layers if x.kind in ("tac_map", "map_card") and x.end <= ly.start + 0.05 and ly.start - x.end < 150.0
                        and not (x.params or {}).get("over")), key=lambda x: x.end, default=None)
        if prev_map is not None and _map_shown_since(plan, prev_map, ly.start - MAP_REPEAT_S):
            prev_map = None                           # test 7: the same Kharkiv map three times in a minute read as a stuck video
        if prev_map is not None:                      # REFERENCE_PATTERNS rule 25: the chapter's map comes back, never typed text on a plate
            q = dict(prev_map.params or {})
            q["t_offset"] = round(float(q.get("t_offset") or 0.0) + (prev_map.end - prev_map.start), 3)
            q.pop("enter_from", None)
            q["fill"] = True
            plan.layers[plan.layers.index(ly)] = Layer(prev_map.kind, ly.start, ly.end, q, dim=False)
            counts["fillers_to_map"] = counts.get("fillers_to_map", 0) + 1
            continue
        if ly.end - ly.start > TEXT_FILL_MAX_S:
            _hand_back(plan, ly, fr(ly.start + TEXT_FILL_MAX_S), counts)


MAP_REPEAT_S = 60.0


def _map_key(ly: Layer) -> Tuple[str, str]:
    q = {k: v for k, v in (ly.params or {}).items() if k not in ("t_offset", "enter_from", "fill")}
    return ly.kind, repr(sorted(q.items(), key=lambda kv: kv[0]))


def _map_shown_since(plan: Any, m: Layer, since: float) -> bool:
    """True when this map (same kind and picture) was on screen after `since`: a copy then would show it twice within a minute."""
    key = _map_key(m)
    return any(x.kind == m.kind and x.end > since and _map_key(x) == key for x in plan.layers)


def _clip_for_filler(plan: Any, ly: Layer, rows: Sequence[Dict[str, Any]], row: Optional[Dict[str, Any]], pool: Any, used: set,
                     counts: Dict[str, int], keep: float = 0.0) -> bool:
    """Put War library clips (the line's kind, else the kind of the lines around it) over a filler card from `keep` s in. Returns True
    when the card is gone or the clips cover the part asked for."""
    if not pool or row is None:
        return False
    near = " ".join(str(r.get("text") or "") for r in rows if abs(r["_start"] - row["_start"]) <= 40.0 and r is not row)
    t = fr(ly.start + keep)
    end = ly.end
    took = False
    while end - t >= 1.5:
        pick = _library_fill(pool, str(row.get("text") or ""), used, near)
        if pick is None:
            break
        path, clen = pick
        b = fr(min(end, t + min(clen - 0.2, LIB_FILL_MAX_S)))
        if end - b < 1.0:
            b = end
        plan.shots.append(Shot(path, t, b, 0.0))
        plan.layers.append(Layer("kit_badge", fr(t + 0.2), fr(max(t + 0.3, b - 0.1)), {"kind": "illustrative"}, dim=False))
        counts["fillers_to_clip"] = counts.get("fillers_to_clip", 0) + 1
        took = True
        t = b
    if not took:
        return False
    if t >= end - 0.05:
        if keep <= 0.0:
            plan.layers.remove(ly)
        else:
            ly.end = fr(ly.start + keep)
        return True
    if keep <= 0.0:
        ly.start = t
    else:                                             # the library ran dry: the card's own text carries the rest after the clips
        plan.layers.append(Layer(ly.kind, t, end, dict(ly.params or {}), dim=ly.dim))
        ly.end = fr(ly.start + keep)
    return True


def _hand_back(plan: Any, ly: Layer, cut: float, counts: Dict[str, int]) -> None:
    """End a filler card at `cut` when the clip after it can start that much earlier (more of the clip, never a frozen frame)."""
    gap = ly.end - cut
    nxt = next((sh for sh in sorted(plan.shots, key=lambda s: s.start) if abs(sh.start - ly.end) < 0.3 and _is_footage(sh.path) and sh.seek >= gap), None)
    if nxt is None:
        return
    nxt.start, nxt.seek = cut, round(nxt.seek - gap, 3)
    ly.end = cut
    counts["fillers_shortened"] = counts.get("fillers_shortened", 0) + 1


def _chips_clear(plan: Any, counts: Dict[str, int]) -> None:
    """Kharkiv render (2026-11-30): the bottom-left UNVERIFIED chip sat inside a two-line lay_inset caption box. A chip that shares time
    with a caption box is lifted above it."""
    from .layouts import inset_caption_top
    from .cards import CHIP_H

    boxes = []
    for ly in plan.layers:
        if ly.kind == "lay_inset":
            try:
                top = inset_caption_top(ly.params or {})
            except Exception:  # noqa: BLE001
                top = None
            if top is not None:
                boxes.append((ly.start, ly.end, top))
    if not boxes:
        return
    for ch in plan.layers:
        if ch.kind != "status_chip":
            continue
        tops = [top for a, b, top in boxes if a < ch.end and b > ch.start]
        if tops:
            n = 1 + len([c for c in ((ch.params or {}).get("chips") or []) if isinstance(c, dict)][:2])
            ch.params = dict(ch.params or {}, y=int(min(tops) - 10 - CHIP_H - (n - 1) * (CHIP_H + 6)))
            counts["chips_lifted"] = counts.get("chips_lifted", 0) + 1


# ------------------------------------------------------------------------------------------------ clean opening ---------------------
# Owner 2026-11-16 ("the opening is very very bad, no videos in the start"): the Ukraine film opened on a document card over a blurred
# picture, an institution panel and two stat cards, although scenes 1-4 had their own Flow pictures and a news clip. In the first
# OPEN_CLEAN_S seconds a full-screen or dimming card never sits on the scene's own footage: the picture plays full screen; an opening line
# (title / date / quote) plays OVER it for a moment; small marks (tags, badges, captions, source chips) stay.
OPEN_CLEAN_S = 15.0
OPEN_SHARE = 0.1
OPEN_PANEL_KINDS = {"kit_field", "institution_card", "evidence_card", "figure_card", "equipment_card", "stat_compare", "kit_dossier"}


def _is_footage(path: Any) -> bool:
    n = str(path or "").lower().rsplit("/", 1)[-1]
    return bool(n) and not (n.startswith("black") or "backdrop" in n or "plate" in n)


OPEN_OVER_MAX_S = 4.5
OPEN_TEXT_MARKS = {"kit_tag", "bc_caption", "bc_label", "bc_bigword", "kicker", "shot_headline", "lay_inset"}


def _opening_over(ly: Layer, text: str, used: List[str]) -> Optional[Tuple[str, Dict[str, Any]]]:
    """The over-the-clip motion graphic that carries what an opening card said: its figure as a kinetic line, else the scene's own date,
    quote or file page (never the same kind twice running)."""
    p = ly.params or {}
    shown, label = str(p.get("shown") or "").strip(), str(p.get("label") or p.get("unit") or "").strip()
    if shown and label:
        return "kit_kinetic", {"text": f"{shown} {label}", "key": [shown]}
    if not text.strip():
        return None
    from types import SimpleNamespace

    h = _phrase_or_lead(text)
    for kind, prm in _motion_options(SimpleNamespace(text=text), h):
        if kind == "kit_radar" or kind in used[-1:]:
            continue
        main = str(prm.get("date") or prm.get("quote") or prm.get("title") or prm.get("text") or "")
        if len(main.split()) < (1 if kind == "kit_datecard" else 3):
            continue
        return kind, prm
    return None


def _clean_opening(plan: Any, counts: Dict[str, int], window: float = OPEN_CLEAN_S, rows: Sequence[Dict[str, Any]] = ()) -> None:
    total = max([s.end for s in plan.shots] + [ly.end for ly in plan.layers] + [0.0])
    window = min(window, OPEN_SHARE * total)          # a 20-min film: 15 s; a 60 s Short: 6 s
    if window <= 0:
        return
    from .story import OPENER_MAX_S, TEXT_OPENERS

    def footage_share(a: float, b: float) -> float:
        tot = sum(max(0.0, min(b, s.end) - max(a, s.start)) for s in plan.shots if _is_footage(s.path))
        return tot / max(0.01, b - a)

    keep: List[Layer] = []
    cleared: List[Layer] = []
    for ly in plan.layers:
        heavy = _opaque(ly) or bool(ly.dim) or ly.kind in OPEN_PANEL_KINDS
        if ly.start >= window - 0.05 or not heavy or footage_share(ly.start, min(ly.end, window)) < 0.8:
            keep.append(ly)
            continue
        if ly.kind in TEXT_OPENERS:                    # the opening words land over the picture, then it plays clean
            ly.params = dict(ly.params or {}, over=True)
            ly.dim = False
            ly.end = fr(min(ly.end, ly.start + OPENER_MAX_S))
            keep.append(ly)
            counts["opening_over"] = counts.get("opening_over", 0) + 1
            continue
        if ly.end > window + 2.0 and ly.kind not in OPEN_PANEL_KINDS:   # a long card reaching past the opening keeps its later part
            ly.start = fr(window)
            keep.append(ly)
            counts["opening_trimmed"] = counts.get("opening_trimmed", 0) + 1
            continue
        counts["opening_cleared"] = counts.get("opening_cleared", 0) + 1
        cleared.append(ly)
    plan.layers[:] = keep
    used: List[str] = []
    for ly in sorted(cleared, key=lambda x: x.start):    # the opening keeps its graphics, over the playing picture instead of hiding it
        row = next((r for r in rows if r["_start"] - 0.05 <= ly.start < r["_end"]), None)
        got = _opening_over(ly, str((row or {}).get("text") or ""), used)
        if got is None:
            continue
        a = fr(max(ly.start, 0.6))                       # the film's first frame is its picture
        b = fr(min(ly.end, a + OPEN_OVER_MAX_S, window))
        if b - a < 2.0 or any(x.kind in MOTION_KINDS and x.start < b and x.end > a for x in plan.layers):
            continue
        kind, prm = got
        plan.layers[:] = [x for x in plan.layers if not (x.kind in OPEN_TEXT_MARKS and x.start < b and x.end > a)]
        plan.layers.append(Layer(kind, a, b, dict(prm, over=True, seed=len(used)), dim=False))
        used.append(kind)
        counts["opening_over_graphics"] = counts.get("opening_over_graphics", 0) + 1
    plan.layers.sort(key=lambda x: (x.start, x.end))


# ------------------------------------------------------------------------------------------------ final coverage --------------------
# Ahmed test render (2026-11-08): seconds of bare backdrop (gaps under the 2 s motion-card minimum, or opened by trims that run after the
# empty-stretch rule), a source chip left on the plate after its clip ended, and a 0.8 s clip flash between two cards. This runs last, on the
# finished timeline: every second shows footage or a full-frame graphic, footage marks only sit on footage, and a clip seen for less than
# FLASH_S between two graphics is covered by the graphic before it.
FLASH_S = 1.5
MIN_SHOT_S = 3.0      # a footage shot shorter than this (a sliver left by trims) is folded into its neighbour
HOLE_HOLD_S = 2.0          # a bare gap up to this long is closed by its neighbours (longer ones are filled with motion graphics earlier)


def _opaque(ly: Layer) -> bool:
    return ly.kind in FULL_KINDS and not (ly.params or {}).get("over")


def _spans_union(spans: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
    out: List[List[float]] = []
    for a, b in sorted(spans):
        if b - a <= 1e-6:
            continue
        if out and a <= out[-1][1] + 1e-6:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def _fold_slivers(plan: Any, counts: Dict[str, int], hook_end: float = 0.0) -> None:
    """A footage shot under MIN_SHOT_S that butts onto another shot is a flicker, not a cut: the same clip just runs on; another clip before it
    holds longer when it has frames to spare, else the next shot starts earlier (seeking back by as much)."""
    shots = sorted(plan.shots, key=lambda x: x.start)
    i = 0
    while i < len(shots) and len(shots) > 1:
        s = shots[i]
        d = s.end - s.start
        if d >= MIN_SHOT_S or s.end <= hook_end + 0.05:      # the montage hook's cuts are deliberate
            i += 1
            continue
        prev = shots[i - 1] if i > 0 and abs(shots[i - 1].end - s.start) < 0.05 else None
        nxt = shots[i + 1] if i + 1 < len(shots) and abs(shots[i + 1].start - s.end) < 0.05 else None
        if prev is not None and (prev.path == s.path or _has_frames(prev, d)):
            shots[i - 1] = dataclasses.replace(prev, end=s.end)
        elif nxt is not None and nxt.seek >= d:
            shots[i + 1] = dataclasses.replace(nxt, start=s.start, seek=round(nxt.seek - d, 3), dissolve_in=s.dissolve_in)
        elif prev is not None:
            shots[i - 1] = dataclasses.replace(prev, end=s.end)        # the clip's last frame holds for under 2 s: still better than a flicker
        else:
            i += 1
            continue
        del shots[i]
        counts["slivers_folded"] = counts.get("slivers_folded", 0) + 1
    plan.shots[:] = shots


def _fold_glimpses(plan: Any, counts: Dict[str, int], hook_end: float = 0.0) -> None:
    """A clip seen for under MIN_SHOT_S after a full-frame graphic ends, right before the next clip, is a flash (Spiderweb render 2026-11-09:
    0.24 s of the previous clip after a map, 1.36 s of a clip after the kinetic card). The next clip starts as the graphic ends instead; the
    hidden clip keeps only its covered part, or goes when nothing of it is left."""
    full = [ly for ly in plan.layers if _opaque(ly)]
    shots = sorted(plan.shots, key=lambda x: x.start)
    i = 0
    while i < len(shots) - 1:
        s, nxt = shots[i], shots[i + 1]
        if abs(nxt.start - s.end) >= 0.05 or nxt.start <= hook_end + 0.05:    # the montage hook's cuts are deliberate (as _fold_slivers)
            i += 1
            continue
        c = max((ly.end for ly in full if s.start - 0.05 <= ly.end < s.end and ly.start < s.start + 0.05 or s.start < ly.end < s.end),
                default=None)                       # the last graphic ending inside this shot, or just as it begins
        if c is not None:
            c = max(c, s.start)
        if c is None or s.end - c >= MIN_SHOT_S or any(c - 0.01 < ly.start < s.end for ly in full):
            i += 1
            continue
        gap = s.end - c
        seek = round(nxt.seek - gap, 3) if nxt.seek >= gap else nxt.seek
        if seek == nxt.seek and not _has_frames(nxt, gap):
            i += 1
            continue
        shots[i + 1] = dataclasses.replace(nxt, start=fr(c), seek=seek, dissolve_in=0.0)
        if c - s.start > 0.05:
            shots[i] = dataclasses.replace(s, end=fr(c))
            i += 1
        else:
            del shots[i]
        counts["glimpses_folded"] = counts.get("glimpses_folded", 0) + 1
    # the mirror: a clip seen for under MIN_SHOT_S before a graphic covers the rest of it. The clip before it holds on to the graphic when it
    # has the frames; else the graphic comes in that moment earlier (under FLASH_S only, so it never leaves its sentence)
    i = 0
    while i < len(shots):
        s = shots[i]
        cov = [ly for ly in full if s.start < ly.start < s.end and ly.end >= s.end - 0.05]
        if not cov:
            i += 1
            continue
        card = min(cov, key=lambda ly: ly.start)
        gap = card.start - s.start
        if gap >= MIN_SHOT_S or any(ly.start < card.start and ly.end > s.start for ly in full if ly is not card):
            i += 1
            continue
        prev = shots[i - 1] if i > 0 and abs(shots[i - 1].end - s.start) < 0.05 else None
        if prev is not None and (prev.path == s.path or _has_frames(prev, gap)):
            shots[i - 1] = dataclasses.replace(prev, end=fr(card.start))
            shots[i] = dataclasses.replace(s, start=fr(card.start), seek=round(s.seek + gap, 3), dissolve_in=0.0)
        elif gap < FLASH_S:
            card.start = fr(s.start)
        else:
            i += 1
            continue
        counts["glimpses_folded"] = counts.get("glimpses_folded", 0) + 1
        i += 1
    plan.shots[:] = shots


# ------------------------------------------------------------------------------------------------ no flash --------------------------
# The owner (2026-11-10, Novorossiysk render): "some clips just came for a mini sec ... they are falling back or glitching". Not the plan's
# shots: a clip's played part began or ended a frame or two from a hard cut INSIDE the source file (library and YouTube clips are often
# edits), so one frame of the source's next shot flashed (render QA: 1:28.1, 12:06.6, 23:39.2; 10 in that video). Cuts are measured at
# 10 fps, so a cut is only known to +-0.1 s: the played part keeps CUT_MARGIN_S clear of every cut and never shows under SLIVER_S of a shot.
# Runs after every other rule (and after the render-time repair), so nothing later can bring a flash back.
SLIVER_S = 1.0
CUT_MARGIN_S = 0.15


def _window_ok(s0: float, spans: Sequence[Tuple[float, float]], cuts: Sequence[float], n: float, dur: float) -> bool:
    """Every part of the clip the viewer sees (spans: offsets from the shot's start) shows SLIVER_S or more of each source shot."""
    if s0 < -1e-6 or s0 + dur > n - 0.04 + 1e-6:
        return False
    for u0, u1 in spans:
        a, b = s0 + u0, s0 + u1
        inside = sorted(min(max(c, a), b) for c in cuts if a - CUT_MARGIN_S < c < b + CUT_MARGIN_S)
        if not inside:
            continue
        marks = [a] + inside + [b]
        if any(y - x < SLIVER_S for x, y in zip(marks[:-1], marks[1:])):
            return False
    return True


def _clean_seek(seek: float, dur: float, n: float, cuts: Sequence[float], spans: Optional[Sequence[Tuple[float, float]]] = None) -> Optional[float]:
    """The seek nearest `seek` whose visible parts show no sliver of a source shot; None when the clip has none."""
    spans = list(spans) if spans is not None else [(0.0, dur)]
    if _window_ok(seek, spans, cuts, n, dur):
        return seek
    opts = {round(k * 0.1, 2) for k in range(int(max(0.0, n - dur) * 10) + 1)}
    opts |= {round(c + CUT_MARGIN_S - u0, 3) for c in cuts for u0, _u1 in spans} | {round(c - CUT_MARGIN_S - u1, 3) for c in cuts for _u0, u1 in spans}
    within = lambda o: sum(1 for c in cuts if o < c < o + dur)        # noqa: E731 - one whole source shot first, then the nearest start
    for o in sorted(opts, key=lambda o: (within(o), abs(o - seek))):
        if _window_ok(o, spans, cuts, n, dur):
            return round(o, 3)
    return None


def _min_piece(s0: float, spans: Sequence[Tuple[float, float]], cuts: Sequence[float]) -> float:
    m = 99.0
    for u0, u1 in spans:
        a, b = s0 + u0, s0 + u1
        inside = sorted(min(max(c, a), b) for c in cuts if a - CUT_MARGIN_S < c < b + CUT_MARGIN_S)
        if inside:
            marks = [a] + inside + [b]
            m = min(m, min(y - x for x, y in zip(marks[:-1], marks[1:])))
    return m


def _best_seek(seek: float, dur: float, n: float, cuts: Sequence[float], spans: Sequence[Tuple[float, float]]) -> Optional[float]:
    opts = [round(k * 0.04, 2) for k in range(int(max(0.0, n - 0.04 - dur) / 0.04) + 1)]
    if not opts:
        return None
    return max(opts, key=lambda o: (round(_min_piece(o, spans, cuts), 2), -abs(o - seek)))


def _visible_spans(sh: Any, end: float, cov: Sequence[Tuple[float, float]]) -> List[Tuple[float, float]]:
    out, cur = [], sh.start
    for x, y in list(cov) + [(end, end)]:
        if y <= cur or x >= end:
            continue
        if x - cur > 0.04:
            out.append((cur - sh.start, min(x, end) - sh.start))
        cur = max(cur, y)
    if end - cur > 0.04:
        out.append((cur - sh.start, end - sh.start))
    return out


def no_flash(plan: Any, counts: Dict[str, int], cuts=None, probe=None, picture=None) -> None:
    cuts = cuts or source_cuts
    probe = probe or _clip_seconds
    shots = sorted(plan.shots, key=lambda x: x.start)
    cov = _spans_union([_cover_span(ly) for ly in plan.layers if _covers(ly)])
    for i, sh in enumerate(shots):
        end = min(sh.end, shots[i + 1].start) if i + 1 < len(shots) else sh.end
        dur = sh.end - sh.start
        n = probe(str(sh.path)) if sh.path else None
        if not n or dur <= 0:
            continue
        cs = [c for c in (cuts(str(sh.path)) or []) if 0.0 < c < n]
        spans = _visible_spans(sh, end, cov)
        if not cs or not spans:
            continue
        seek = float(getattr(sh, "seek", 0.0) or 0.0)
        new = _clean_seek(seek, dur, n, cs, spans)
        if new is None:
            # a short edit with no clean window this long: play one whole source shot from its start, and hand the rest of the time
            # to the next clip (which starts that much earlier from its own earlier frames)
            nxt = shots[i + 1] if i + 1 < len(shots) and abs(shots[i + 1].start - sh.end) < 0.05 else None
            runs = [(a + CUT_MARGIN_S, b - CUT_MARGIN_S) for a, b in zip([-CUT_MARGIN_S] + cs, cs + [n - 0.04 + CUT_MARGIN_S])]
            done = False
            for a0, b0 in sorted(runs, key=lambda r: -(r[1] - r[0])):
                keep = b0 - a0
                give = dur - keep
                if keep < max(SLIVER_S, MIN_SHOT_S * 0.5) or nxt is None or nxt.seek < give - 1e-6:
                    continue
                cut_at = fr(sh.start + keep)
                shots[i] = dataclasses.replace(sh, seek=round(a0, 3), end=cut_at)
                shots[i + 1] = dataclasses.replace(nxt, start=cut_at, seek=round(nxt.seek - (nxt.start - cut_at), 3), dissolve_in=0.0)
                counts["flash_cut_trimmed"] = counts.get("flash_cut_trimmed", 0) + 1
                done = True
                break
            if not done:                          # best effort: the start whose shortest visible piece is longest (a quick cut, not a frame)
                best = _best_seek(seek, dur, n, cs, spans)
                if best is not None and abs(best - seek) > 1e-3:
                    shots[i] = dataclasses.replace(sh, seek=best)
                counts["flash_cut_kept"] = counts.get("flash_cut_kept", 0) + 1
        elif abs(new - seek) > 1e-3:
            shots[i] = dataclasses.replace(sh, seek=new)
            counts["flash_cut_moved"] = counts.get("flash_cut_moved", 0) + 1
    plan.shots[:] = shots
    # what no seek can clean sits next to a card (a clip too short to dodge its last cut, a news clip's flash-cut opening): the card
    # takes the sliver (the next card starts at the cut, or the one before holds until the source settles), never more than SLIVER_S
    total = max((x.end for x in shots), default=0.0)
    for _round in range(300):                      # one move per measure; a video has a few dozen at most
        moved = False
        for a, b, path in visible_footage_pieces(plan, total, picture=picture, cuts=cuts):
            if b - a >= SLIVER_S - 1e-6:
                continue
            before = [ly for ly in plan.layers if _covers(ly) and abs(_cover_span(ly)[1] - a) < 0.06]
            after = [ly for ly in plan.layers if _covers(ly) and abs(_cover_span(ly)[0] - b) < 0.06]
            if before:
                ly = max(before, key=lambda x: x.end)
                ly.end = fr(ly.end + (b - a))
            elif after:
                ly = min(after, key=lambda x: x.start)
                ly.start = fr(ly.start - (b - a))
            else:
                continue
            counts["flash_sliver_covered"] = counts.get("flash_sliver_covered", 0) + 1
            moved = True
            break                                  # pieces change after each move: measure again
        if not moved:
            break
    # a clip glimpsed under SLIVER_S between two full-frame cards: the card before it holds until the next one
    full = sorted((ly for ly in plan.layers if _opaque(ly)), key=lambda x: x.start)
    for i, a in enumerate(full[:-1]):
        b = min(full[i + 1:], key=lambda x: x.start)
        gap = b.start - a.end
        if 0.0 < gap < SLIVER_S and any(sh.start < b.start - 0.01 and sh.end > a.end + 0.01 for sh in plan.shots):
            a.end = b.start
            counts["flash_glimpse_covered"] = counts.get("flash_glimpse_covered", 0) + 1


def _has_frames(sh: Any, extra: float) -> bool:
    n = _clip_seconds(sh.path)
    return n is not None and sh.seek + (sh.end - sh.start) + extra <= n - 0.1


_KICKER_OF = {"key figure": ("stat", "bignum", "number", "figure_pair"), "source": ("document", "claim", "quote", "evidence", "stamp"),
              "statement": ("quote", "figure", "portrait", "speaker", "claim"), "comparison": ("compare", "versus"),
              "equipment": ("equipment",), "institution": ("institution",)}


def _fit_kickers(plan: Any, counts: Dict[str, int]) -> None:
    """A kicker ('Key figure', 'Source') labels one card: it lives only while that card is on screen. Later passes move and trim cards but
    not their kickers (Moskva 044: 'KEY FIGURE' on an empty field after '1 dead' ended, and over a radar card)."""
    keep: List[Layer] = []
    for ly in plan.layers:
        if ly.kind != "kicker":
            keep.append(ly)
            continue
        marks = _KICKER_OF.get(str((ly.params or {}).get("text") or "").strip().lower())
        if marks is None:
            keep.append(ly)
            continue
        over = [c for c in plan.layers if c.kind not in SOFT and c.start < ly.end and c.end > ly.start]
        cards = [c for c in over if any(m in c.kind for m in marks)] or \
                [c for c in over if c.kind.startswith(("lay_", "stat_")) or c.kind in ("kit_chart", "kit_bignum")]   # the card was converted
        best = max(cards, key=lambda c: min(c.end, ly.end) - max(c.start, ly.start), default=None)
        if best is None or min(best.end, ly.end) - max(best.start, ly.start) < 1.0:
            counts["kickers_dropped"] = counts.get("kickers_dropped", 0) + 1
            continue
        if best.start > ly.start or best.end < ly.end:
            ly.start, ly.end = fr(max(ly.start, best.start)), fr(min(ly.end, best.end))
            counts["kickers_fitted"] = counts.get("kickers_fitted", 0) + 1
        keep.append(ly)
    plan.layers[:] = keep


def _no_bare_backing(plan: Any, counts: Dict[str, int]) -> None:
    """A figure's backing never waits on screen empty for it: a figure card starting up to 1.5 s into its own backing starts with it."""
    for f in [x for x in plan.layers if x.kind == BACKING_KIND]:
        near = sorted((x for x in plan.layers if x.kind != BACKING_KIND and x.end > f.start + 0.05 and x.start < f.end), key=lambda x: x.start)
        if near and near[0].kind in {"kit_bignum", "lay_stat_split", "stat_compare", "kit_versus"} and 0.1 < near[0].start - f.start <= 1.5:
            near[0].start = fr(f.start)
            counts["backings_filled"] = counts.get("backings_filled", 0) + 1


def _join_repeats(plan: Any, counts: Dict[str, int]) -> None:
    """The same words on two text cards that touch or overlap are one card that stays: the sentence never types itself twice."""
    keep: List[Layer] = []
    for ly in sorted(plan.layers, key=lambda x: x.start):
        words = _card_words(ly) if ly.kind in MOTION_KINDS else ""
        old = next((x for x in keep if words and x.kind == ly.kind and _card_words(x) == words and ly.start <= x.end + 0.3), None)
        if old is None:
            keep.append(ly)
            continue
        old.end = fr(max(old.end, ly.end))
        old.dim = old.dim or ly.dim
        if (ly.params or {}).get("short_cover"):
            old.params = dict(old.params or {}, short_cover=True)
        counts["repeat_cards_joined"] = counts.get("repeat_cards_joined", 0) + 1
    if len(keep) < len(plan.layers):
        ids = {id(x) for x in keep}
        plan.layers[:] = [x for x in plan.layers if id(x) in ids]      # the drawing order stays


def _prune_marks(plan: Any, counts: Dict[str, int]) -> None:
    """Footage marks (source chip, badge) only where footage is actually seen: split around opaque graphics, dropped when no footage is left."""
    _fit_kickers(plan, counts)
    _join_repeats(plan, counts)
    _no_bare_backing(plan, counts)
    seen = [(sh.start, sh.end) for sh in plan.shots]
    blocked = _spans_union([(ly.start, ly.end) for ly in plan.layers if _opaque(ly)])
    keep: List[Layer] = []
    for ly in plan.layers:
        if ly.kind not in ("status_chip", "kit_badge", "bc_source", "bc_credit", "bc_label", "map_inset") or (ly.params or {}).get("csv_graphic"):    # a footage mark never outlives its clip (a CSV-asked graphic keeps its seconds)
            keep.append(ly)
            continue
        vis = []
        for a, b in seen:
            a, b = max(a, ly.start), min(b, ly.end)
            for x, y in blocked:                       # minus the graphics drawn over the footage
                if y <= a or x >= b:
                    continue
                if x - a >= 1.0:
                    vis.append((a, x))
                a = max(a, y)
            if b - a >= 1.0:
                vis.append((a, b))
        if not vis:
            counts["orphan_marks"] = counts.get("orphan_marks", 0) + 1
            continue
        for a, b in vis:
            keep.append(Layer(ly.kind, fr(a), fr(b), dict(ly.params or {}), dim=ly.dim))
    plan.layers[:] = keep


def _final_coverage(plan: Any, total: float, counts: Dict[str, int], hook_end: float = 0.0) -> None:
    if total <= 0:
        return
    _fold_slivers(plan, counts, hook_end)
    _fold_glimpses(plan, counts, hook_end)
    full = sorted((ly for ly in plan.layers if _opaque(ly)), key=lambda x: x.start)
    # 1 a clip glimpsed between two graphics: the graphic before it holds instead of a flash
    for i, a in enumerate(full[:-1]):
        b = min(full[i + 1:], key=lambda x: x.start)
        gap = b.start - a.end
        if 0.04 < gap < max(FLASH_S, MIN_SHOT_S) and any(sh.start < b.start and sh.end > a.end for sh in plan.shots):
            mid = fr((a.end + b.start) / 2.0)                         # both graphics share the glimpse: neither runs long or into another scene
            a.end, b.start = mid, mid
            counts["flashes_covered"] = counts.get("flashes_covered", 0) + 1
    # 2 any bare second: hold the piece before it (a card, or the clip when it still has frames), else start the next one earlier
    shots = sorted(plan.shots, key=lambda x: x.start)
    covered = _spans_union([(x.start, x.end) for x in shots] + [(ly.start, ly.end) for ly in full])
    holes, cur = [], 0.0
    for a, b in covered + [(total, total)]:
        if a - cur > 0.04:
            holes.append((cur, min(a, total)))
        cur = max(cur, b)
    for h0, h1 in holes:
        if h1 - h0 > HOLE_HOLD_S:                    # a long stretch is the empty-stretch rule's (motion graphics from the narration), not a hold
            continue
        prev_l = max((ly for ly in full if abs(ly.end - h0) < 0.05), key=lambda x: x.end, default=None)
        prev_s = max((sh for sh in shots if abs(sh.end - h0) < 0.05), key=lambda x: x.end, default=None)
        next_l = min((ly for ly in full if abs(ly.start - h1) < 0.05), key=lambda x: x.start, default=None)
        next_s = min((sh for sh in shots if abs(sh.start - h1) < 0.05), key=lambda x: x.start, default=None)
        if prev_s is not None and (_clip_seconds(prev_s.path) or 0.0) - prev_s.seek >= (h1 - prev_s.start):
            prev_s.end = fr(h1)
        elif prev_l is not None and next_l is not None:
            mid = fr((h0 + h1) / 2.0)
            prev_l.end, next_l.start = mid, mid
        elif prev_l is not None:
            prev_l.end = fr(h1)
        elif next_l is not None:
            next_l.start = fr(h0)
        elif next_s is not None and next_s.seek >= h1 - h0:          # the next clip starts a moment earlier in its own source
            next_s.seek, next_s.start = round(next_s.seek - (h1 - h0), 3), fr(h0)
        elif prev_s is not None:                                     # the clip's last frame holds (the renderer clones it) instead of bare plate
            prev_s.end = fr(h1)
        elif next_s is not None:
            next_s.start = fr(h0)
        else:
            continue
        counts["holes_closed"] = counts.get("holes_closed", 0) + 1
    _prune_marks(plan, counts)


# ------------------------------------------------------------------------------------------------ plate coverage -------------------
# Bakhmut render (2026-11-09, no footage at all): 11 s of the bare grey grid and 10 s of grid with one figure on it. Causes: a CSV stamp (a corner
# card) was the only layer for 4.4 s; a 0.8 s gap sat between two cards; a big number and a stat-split panel are transparent by design (made to sit
# over footage) so their first second and every second after drew on the plate; a card shorter than the sentence left a gap. The rule below runs last:
# in the plan, every moment is a shot (a clip with a picture) or a self-backed full-frame graphic (own opaque background), or at most COVER_TOL s bare.
COVER_TOL = 0.3
BACKING_KIND = "kit_field"
LIGHT_OVER = {"kit_flyover"}       # word-free overlay: alone on the plate it reads as an empty screen; cards with words keep their quiet field
SELF_BACKED = MOTION_KINDS | {"tac_map", "tac_route", "map_card", BACKING_KIND}


def draw_order(ly: Any) -> Tuple[int, float, float, str]:
    """Sort key for plan.layers (first = drawn first). A backing field is a plain opaque plate with no words: it is always drawn under every
    card, map and mark. Sorting it by (start, end) put a longer field that started on the same frame ON TOP of the cards it was made to back
    (Moskva render 2026-11-09: 'two Neptune missiles' and the 'Russia said a fire...' document hidden for 10 s)."""
    return (0 if ly.kind == BACKING_KIND else 1, ly.start, ly.end, ly.kind)


def _picture_ok(path: str) -> bool:
    """A clip that exists and has a video stream. (A download that failed or holds no picture plays the plate at render time.)"""
    import os
    if not path or not os.path.isfile(path) or os.path.getsize(path) <= 0:
        return False
    try:
        from . import segments as _seg
        return bool(_seg.has_video(path))
    except Exception:  # noqa: BLE001 - when it cannot be probed, a real file counts as footage
        return True


_PIC_CACHE: Dict[str, bool] = {}


def _has_picture(path: str) -> bool:
    if path not in _PIC_CACHE:
        _PIC_CACHE[path] = _picture_ok(path)
    return _PIC_CACHE[path]


def uncovered_spans(plan: Any, total: float, tol: float = COVER_TOL, picture=None, thin: Optional[Sequence[Any]] = None) -> List[Tuple[float, float, str]]:
    """[(start, end, reason)] of every stretch longer than `tol` seconds in [0, total] where the plan shows neither a clip with a picture nor a
    full-frame graphic that paints its own opaque background (the plate would be what the viewer sees). A transparent layout, a big number or a
    stamp does not cover: they sit on something. A layer with over=True (a card made to sit on footage) does not cover either. Test oracle for
    render_qa's bare / sparse plate findings, from the plan alone."""
    ok = picture or _has_picture
    cov = [(sh.start, sh.end) for sh in plan.shots if ok(sh.path)]
    skip = {id(x) for x in (thin or ())}                  # layers MEASURED thin (thin_layers): drawn, but the grid shows through them
    cov += [(ly.start, ly.end) for ly in plan.layers if ly.kind in SELF_BACKED and ly.kind != BACKING_KIND and not (ly.params or {}).get("over")
            and id(ly) not in skip]
    # Kill Zone v3 (2026-11-14): a backing field is a faint plate with no words; it covers only while a card or mark is drawn on it. It was made
    # for a whole span but its card was shorter (a source tag ending 2.4 s early, a stamp 1.3 s before the next clip): those seconds rendered
    # as an empty screen that counted as covered, so nothing filled them.
    on_top = _spans_union([(ly.start, ly.end) for ly in plan.layers if ly.kind != BACKING_KIND and ly.kind not in SOFT and id(ly) not in skip])
    for ly in plan.layers:
        if ly.kind == BACKING_KIND and not (ly.params or {}).get("over") and id(ly) not in skip:
            if (ly.params or {}).get("last_resort"):          # _cover_plate found nothing for these seconds (flagged for the owner)
                cov.append((ly.start, ly.end))
            else:
                cov += [(max(ly.start, a), min(ly.end, b)) for a, b in on_top if a < ly.end and b > ly.start]
    out: List[Tuple[float, float, str]] = []
    cur = 0.0
    for a, b in _spans_union(cov) + [(total, total)]:
        if min(a, total) - cur > tol:
            out.append((round(cur, 3), round(min(a, total), 3), _why_bare(plan, cur, min(a, total), picture, skip)))
        cur = max(cur, b)
    return out


def _why_bare(plan: Any, a: float, b: float, picture=None, skip: Sequence[int] = ()) -> str:
    ok = picture or _has_picture
    bad = [sh for sh in plan.shots if sh.start < b and sh.end > a and not ok(sh.path)]
    weak = sorted({ly.kind for ly in plan.layers if id(ly) in skip and ly.start < b and ly.end > a})
    over = [ly.kind for ly in plan.layers if ly.start < b and ly.end > a and ly.kind not in SOFT]
    if bad:
        return "clip without a picture"
    if weak:
        return "only " + "/".join(weak) + " drawn thin (the grid shows through)"
    if over:
        return "only " + "/".join(sorted(set(over))) + " (transparent, sits on the plate)"
    return "nothing planned (timeline gap)"


def _cover_plate(plan: Any, rows: Sequence[Dict[str, Any]], cat: Any, log_by_no: Dict[str, Any], counts: Dict[str, int], total: float) -> None:
    """Close every uncovered span: a short gap between two backed pieces is held by its neighbour; a span with a transparent card on it gets an
    opaque backing field under it (its own words stay on top); a bare span of 2 s or more gets a motion card made from the narration."""
    if total <= 0:
        return
    for _ in range(12):                                           # a fill can expose a neighbour's gap, a long bare span is filled piece by piece
        spans = uncovered_spans(plan, total)
        if not spans:
            return
        for a, b, _why in spans:
            a, b = max(0.0, a), min(total, b)
            fg = [ly for ly in plan.layers if ly.start < b - 0.05 and ly.end > a + 0.05 and ly.kind not in SOFT and ly.kind not in SELF_BACKED and ly.kind not in CORNER_KINDS]
            prev = max((ly for ly in plan.layers if ly.kind in SELF_BACKED and abs(ly.end - a) < 0.06 and not (ly.params or {}).get("over")),
                       key=lambda x: x.end, default=None)
            nxt = min((ly for ly in plan.layers if ly.kind in SELF_BACKED and abs(ly.start - b) < 0.06 and not (ly.params or {}).get("over")),
                      key=lambda x: x.start, default=None)
            if not fg and b - a <= HOLE_HOLD_S and (prev is not None or nxt is not None):
                if prev is not None:
                    prev.end = fr(b)
                else:
                    nxt.start = fr(a)
                counts["plate_held"] = counts.get("plate_held", 0) + 1
                continue
            if not fg and b - a <= HOLE_HOLD_S:
                # a card or mark that ends where the empty seconds begin stays up until the next picture (Kill Zone v3: a stamp ended
                # 1.3 s before the next clip and left its backing field empty on screen)
                held = max((ly for ly in plan.layers if ly.kind != BACKING_KIND and ly.kind not in SOFT and abs(ly.end - a) < 0.06),
                           key=lambda x: x.end, default=None)
                if held is not None:
                    held.end = fr(b)
                    counts["plate_held"] = counts.get("plate_held", 0) + 1
                    continue
            # a word-free overlay (the missile / drone fly-over) is no reason for a bare field: alone on the plate it reads as an
            # empty screen (Moskva 044: 4 s of a tiny missile on the field). The motion card goes under it, the overlay stays on top.
            heavy = [ly for ly in fg if ly.kind not in LIGHT_OVER]
            if heavy and min(ly.start for ly in heavy) <= a + 0.05 and max(ly.end for ly in heavy) <= b - 2.0:
                b = fr(max(ly.end for ly in heavy))         # the field backs the card only; the rest is filled on the next round
            fg = heavy
            made = None
            asked_ly = [ly for ly in plan.layers if (ly.params or {}).get("csv_graphic") and ly.start < b - 0.05 and ly.end > a + 0.05
                        and ly.kind not in LIGHT_OVER]
            if asked_ly and not fg and min(ly.start for ly in asked_ly) <= a + 0.05 and max(ly.end for ly in asked_ly) <= b - 2.0:
                b = fr(max(ly.end for ly in asked_ly))     # Kill Zone v3: a CSV stamp ending 6 s early kept the whole span a bare field
            asked = bool(asked_ly)
            if not fg and not asked and b - a >= 2.0:          # a CSV-asked card keeps its own words on a quiet field, not under more words
                made = _motion_over(rows, cat, log_by_no, a, b, plan.layers)
            if made is None and not fg and not asked and b - a >= 2.0:
                made = _grounded_fill(rows, cat, a, b)            # the sentence's own map / chart / document / icons: never a neighbour's picture
            if made is None:
                row = next((r for r in rows if r["_start"] - 0.01 <= a < r["_end"]), rows[0] if rows else None)
                seed = int(row["_no"]) if row is not None and str(row.get("_no", "")).isdigit() else int(a)
                made = Layer(BACKING_KIND, fr(a), fr(b), {"seed": seed, **({} if fg or asked else {"last_resort": True})}, dim=False)
                counts["plate_backed"] = counts.get("plate_backed", 0) + 1
                if not fg and b - a >= 1.0:
                    # nothing relevant for these seconds: flagged for the owner, never filled with an unrelated visual
                    flags = getattr(plan, "gap_flags", None)
                    if flags is None:
                        flags = []
                        try:
                            setattr(plan, "gap_flags", flags)
                        except Exception:  # noqa: BLE001
                            pass
                    flags.append({"start": fr(a), "end": fr(b), "line": str((row or {}).get("text") or "")[:120]})
                    counts["plate_flagged"] = counts.get("plate_flagged", 0) + 1
                plan.layers.insert(0, made)                       # first in the list = drawn first: the card's own words stay on top
            else:
                counts["plate_motion"] = counts.get("plate_motion", 0) + 1
                plan.layers.insert(0, made)                       # under any corner mark that is on the span


def _grounded_fill(rows: Sequence[Dict[str, Any]], cat: Any, a: float, b: float) -> Optional[Layer]:
    """A full-frame visual built from the sentence spoken in [a, b] itself (its places on a map, its figures as a chart, its cited report,
    the things it names as icons), or None."""
    row = next((r for r in rows if r["_start"] - 0.01 <= a < r["_end"]), None)
    if row is None:
        return None
    try:
        A2 = S.analyze_scene(str(row.get("text") or ""), cat, row.get("words"), row["_start"], row["_end"])
        for sent in A2.sentences:
            for kind, params, _sec in _floor_options(sent, False, False):
                if kind in ("kit_chart", "lay_document", "tac_map", "kit_icons", "kit_recap"):
                    return Layer(kind, fr(a), fr(b), dict(params, grounded_fill=True), dim=False)
    except Exception:  # noqa: BLE001 - nothing grounded: the gap is flagged
        return None
    return None


TEXT_FULL = {"kit_kinetic", "kit_dossier", "kit_keywords", "kit_title", "kit_datecard", "kit_quote", "kit_bignum", "kit_recap", "kit_chart",
             "lay_document", "kit_icons", "lay_timeline", "lay_stat_split", "lay_figure_hero", "lay_equipment_hero", "lay_claim", "kit_versus"}
TEXT_CORNER = {"kit_tag", "kit_stamp", "kit_chips", "kit_ribbon", "status_chip", "shot_headline", "bc_caption", "bc_bigword", "bc_label"}


def _text_layers_clear(plan: Any, counts: Dict[str, int]) -> None:
    """One text layer at a time (render 050: a sticker over a list, a headline over a headline, a panel over an interview caption). Two full-frame
    text cards never overlap: the later one starts when the earlier ends (or goes, under 1.5 s left; a CSV-asked card wins). A corner text mark
    under a full-frame text card goes."""
    fulls = sorted([ly for ly in plan.layers if ly.kind in TEXT_FULL], key=lambda x: (x.start, x.end))
    drop = set()
    for i, a in enumerate(fulls):
        if id(a) in drop:
            continue
        for b in fulls[i + 1:]:
            if id(b) in drop or b.start >= a.end - 0.05:
                continue
            keep_b = (b.params or {}).get("csv_graphic") and not (a.params or {}).get("csv_graphic")
            first, second = (b, a) if keep_b else (a, b)
            if second.end - first.end >= 1.5 and second.start >= first.start:
                second.start = fr(first.end)
            elif first.start - second.start >= 1.5 and second.start < first.start:
                second.end = fr(first.start)
            else:
                drop.add(id(second))
            counts["text_overlap_fixed"] = counts.get("text_overlap_fixed", 0) + 1
    fulls = [ly for ly in fulls if id(ly) not in drop]
    for ly in plan.layers:
        if ly.kind in TEXT_CORNER and any(f.start < ly.end - 0.3 and f.end > ly.start + 0.3 for f in fulls):
            drop.add(id(ly))
            counts["text_corner_dropped"] = counts.get("text_corner_dropped", 0) + 1
    plan.layers[:] = [ly for ly in plan.layers if id(ly) not in drop]


# ------------------------------------------------------------------------------------------------ picture floor (2026-11-12) ----------
# Owner: "Full-screen video or pictures clips should be at least 30%". The render 050 slice showed full-screen pictures 16 % of the time although
# 14 clips / stills were planned: maps and text cards were drawn over them (illustrative clips are not 'earned', so nothing protected them).
# When a film is under PICTURE_FLOOR, cards that cover a line's own picture give way, least valuable first. A card the CSV asked for, the
# timeline, a photo / document card is never removed; nothing is uncovered where no clip plays (no bare plate).
PICTURE_FLOOR = 0.30
_GIVE_WAY = [("kit_kinetic", "kit_dossier", "kit_radar", "kit_keywords", "kit_icons", "kit_recap"), ("map_card", "tac_route"), ("tac_map",)]
_NEVER_GIVE = {"lay_timeline", "lay_equipment_hero", "lay_document", "lay_figure_hero", "lay_satellite", "kit_chapter", "kit_title", "kit_chart"}


def _picture_spans(plan: Any) -> List[Tuple[float, float]]:
    return _spans_union([(s.start, s.end) for s in plan.shots if s.path and "backdrop" not in str(s.path)])


def picture_share(plan: Any, total: float) -> float:
    """Share of the film where a clip or still plays full-screen with no opaque card over it."""
    if total <= 0:
        return 0.0
    pics = _picture_spans(plan)
    cover = _spans_union([(ly.start, ly.end) for ly in plan.layers if _opaque(ly)])
    shown = 0.0
    for a, b in pics:
        cut = sum(max(0.0, min(b, y) - max(a, x)) for x, y in cover)
        shown += max(0.0, (b - a) - cut)
    return shown / total


def _covered_by(spans: Sequence[Tuple[float, float]], a: float, b: float) -> bool:
    """[a, b] lies inside the union of spans (a clip plays the whole time: uncovering it leaves no bare plate)."""
    cur = a
    for x, y in sorted(spans):
        if x <= cur + 0.05 and y > cur:
            cur = y
        if cur >= b - 0.05:
            return True
    return cur >= b - 0.05


def _picture_floor(plan: Any, total: float, counts: Dict[str, int], floor: float = PICTURE_FLOOR, short_pieces=None) -> None:
    """See the block comment. A change that would reveal a clip piece the render-time check rejects (short_footage_pieces: under MIN_SHOT_S of
    real, uncut footage) is undone: that check would cover it again with a new card fading in over the clip (2026-11-12 slice, 7.1 s: map,
    a split second of clip, radar card)."""
    if total <= 0 or picture_share(plan, total) >= floor:
        return
    before = [(ly, ly.start, ly.end) for ly in plan.layers]
    _picture_floor_pass(plan, total, counts, floor)
    try:
        bad = (short_pieces or short_footage_pieces)(plan, total)
    except Exception:  # noqa: BLE001 - unmeasurable: keep the changes
        bad = []
    if not bad:
        return
    now = {id(ly) for ly in plan.layers}
    for ly, a0, b0 in before:
        changed = id(ly) not in now or abs(ly.start - a0) > 1e-6 or abs(ly.end - b0) > 1e-6
        if not changed:
            continue
        freed = [(a0, ly.start)] if ly.start > a0 + 1e-6 else []
        freed += [(ly.end, b0)] if ly.end < b0 - 1e-6 else []
        if id(ly) not in now:
            freed = [(a0, b0)]
        if any(min(b, y) - max(a, x) > 0.05 for a, b in freed for x, y, *_ in bad):
            ly.start, ly.end = a0, b0
            if id(ly) not in now:
                plan.layers.append(ly)
                now.add(id(ly))
            counts["picture_floor_undone"] = counts.get("picture_floor_undone", 0) + 1
    counts["picture_share_pct"] = int(round(100 * picture_share(plan, total)))


def _picture_floor_pass(plan: Any, total: float, counts: Dict[str, int], floor: float) -> None:
    pics = _picture_spans(plan)
    for kinds in _GIVE_WAY:
        cands = [ly for ly in plan.layers if ly.kind in kinds and _opaque(ly) and not (ly.params or {}).get("csv_graphic")
                 and ly.kind not in _NEVER_GIVE]
        cands.sort(key=lambda ly: -sum(max(0.0, min(ly.end, y) - max(ly.start, x)) for x, y in pics))
        for ly in cands:
            if picture_share(plan, total) >= floor:
                return
            under = sum(max(0.0, min(ly.end, y) - max(ly.start, x)) for x, y in pics)
            span = ly.end - ly.start
            if span <= 0 or under < 0.5:
                continue
            if _covered_by(pics, ly.start, ly.end):
                plan.layers.remove(ly)                       # a clip plays under all of it: the clip is shown instead
                counts["picture_floor_removed"] = counts.get("picture_floor_removed", 0) + 1
                continue
            # a clip under its start or end only: the card keeps the part with no clip under it (>= 2 s), the clip shows the rest
            head = next(((x, y) for x, y in pics if x <= ly.start + 0.05 < y), None)
            tail = next(((x, y) for x, y in pics if x < ly.end - 0.05 <= y), None)
            if head is not None and ly.end - head[1] >= 2.0:
                ly.start = fr(head[1])
                counts["picture_floor_trimmed"] = counts.get("picture_floor_trimmed", 0) + 1
            elif tail is not None and tail[0] - ly.start >= 2.0:
                ly.end = fr(tail[0])
                counts["picture_floor_trimmed"] = counts.get("picture_floor_trimmed", 0) + 1
    # still under the floor: a map or text card the CSV asked for, over a line that has its own picture, stays as a short insert at the
    # line's start (CSV_INSERT_S) and the picture plays after it (the map is seen, the picture is not lost under it)
    for ly in sorted([ly for ly in plan.layers if (ly.params or {}).get("csv_graphic") and _opaque(ly)
                      and ly.kind in ("tac_map", "tac_route", "map_card", "kit_kinetic", "kit_dossier", "kit_radar", "kit_recap")],
                     key=lambda ly: -(ly.end - ly.start)):
        if picture_share(plan, total) >= floor:
            break
        under = sum(max(0.0, min(ly.end, y) - max(ly.start, x)) for x, y in pics)
        if ly.end - ly.start > CSV_INSERT_S + 1.0 and _covered_by(pics, ly.start + CSV_INSERT_S, ly.end):
            ly.end = fr(ly.start + CSV_INSERT_S)
            counts["picture_floor_csv_insert"] = counts.get("picture_floor_csv_insert", 0) + 1
    for ly in [ly for ly in plan.layers if ly.kind == "lay_document" and _opaque(ly)]:       # last: a document page holds DOC_MIN_S, then the clip
        if picture_share(plan, total) >= floor:
            break
        under = sum(max(0.0, min(ly.end, y) - max(ly.start, x)) for x, y in pics)
        if ly.end - ly.start > DOC_MIN_S + 0.5 and _covered_by(pics, ly.start + DOC_MIN_S, ly.end):
            ly.end = fr(ly.start + DOC_MIN_S)
            counts["picture_floor_doc_trim"] = counts.get("picture_floor_doc_trim", 0) + 1
    counts["picture_share_pct"] = int(round(100 * picture_share(plan, total)))


CSV_INSERT_S = 2.0
DOC_MIN_S = 4.0


RICH_REPEAT_S = 90.0         # the same rich graphic as a filler at most once per this many seconds (a document page 13 times is a new filler)


def _rich_for(row: Dict[str, Any], cat: Any) -> Optional[Layer]:
    """A rich full-frame graphic (or the map) that this row's sentence truthfully supports, built by the CSV column's builder; None if none."""
    for ask in COVER_ASKS + ("map",):
        try:
            cand, _w = _csv_layer(ask, row, {}, cat)
        except Exception:  # noqa: BLE001
            cand = None
        if cand is not None and cand.kind not in FILLER_KINDS and cand.kind in FULL_KINDS:
            return cand
    return None


def _motion_over(rows: Sequence[Dict[str, Any]], cat: Any, log_by_no: Dict[str, Any], a: float, b: float, plan_layers: Sequence[Layer] = ()) -> Optional[Layer]:
    """A full-frame motion card (kinetic / dossier / radar / keywords ...) from the sentence spoken at the start of [a, b]."""
    row = next((r for r in rows if r["_start"] - 0.01 <= a < r["_end"]), None) or next((r for r in reversed(rows) if r["_start"] <= a + 0.01), None)
    if row is None:
        return None
    if b - a >= 2.5:
        rich = _rich_for(row, cat)
        if rich is not None and not any(ly.kind == rich.kind and abs(ly.start - a) < RICH_REPEAT_S for ly in plan_layers):
            rich.start, rich.end = fr(a), fr(min(b, a + max(4.0, min(9.0, rich.end - rich.start))))
            rich.params = dict(rich.params or {}, fill=True)
            return rich                               # owner 2026-11-30: a rich graphic before any typed-text filler
    try:
        A2 = S.analyze_scene(str(row.get("text") or ""), cat, row.get("words"), row["_start"], row["_end"])
        sent = next((x for x in A2.sentences if A2.time_at(x.span[0]) - 0.2 <= a + 0.6 <= A2.end_time_of(x.span) + 0.6), A2.sentences[-1] if A2.sentences else None)
        h = _phrase_or_lead(sent.text) if sent is not None else ""
        if not h and sent is not None:
            h = _whole_line(A2.sentences, sent)
            if h:
                sent = types.SimpleNamespace(text=h)       # the card reads exactly what is shown
        if not h:
            return None
        near = {ly.kind for ly in plan_layers if ly.kind in MOTION_KINDS and (abs(ly.end - a) < 0.3 or abs(ly.start - b) < 0.3)}
        opts = _motion_options(sent, h)
        kind, params = next((o for o in opts if o[0] not in near), opts[0])        # never the same card twice in a row
    except Exception:  # noqa: BLE001 - no words, no card: the backing field covers
        return None
    dec = log_by_no.get(str(row["_no"]))
    if b - a > TEXT_FILL_MAX_S:
        b = a + TEXT_FILL_MAX_S                       # a typed-text card holds 3 s at most; the rest is filled by the next pass
    ly = Layer(kind, fr(a), fr(b), dict(params, seed=int(row["_no"]) if str(row["_no"]).isdigit() else 0), dim=False)
    if dec is not None:
        dec.flags.append("dir:plate_motion")
        dec.candidates.append({"kind": kind, "score": 0.0, "reason": "direction: the plate would show here; motion card from the narration",
                               "accepted": True, "start": ly.start, "end": ly.end})
    return ly


# ------------------------------------------------------------------------------------------------ measured coverage + visible footage ----
# Bakhmut v2 render (2026-11-09): the plan said "covered" for 2.8 s that showed the bare grid (a dark situation map, 0:13.8) and 12.9 s that showed
# little more (dark maps over land the same grey as the plate, a US map that is mostly sea). The compositor lifts every card's blacks
# (segments.lift_blacks), so a dark map ends up the colour of the plate: whether a layer covers is MEASURED on the frames the renderer composes,
# against the plate, with render_qa's own test. A visible footage piece is what is left of a clip after opaque graphics, dimming cards and
# the cuts INSIDE the source file (a captured clip that holds two shots is two pieces): under MIN_SHOT_S outside the hook it is absorbed.
THIN_COVER = 0.30          # render_qa.COVER_MIN: a frame where less than this differs from the plate shows mostly grid
THIN_RUN_S = 1.0           # a thin stretch longer than this is a finding (a camera flying over open sea for a moment is not)
THIN_STEP_S = 0.5
THIN_SAFE = 0.40           # three samples all above this: no dense look needed
_PLATE_REF: Dict[str, Any] = {}
_CARD_COVER: Dict[str, float] = {}
_CARDS: Dict[str, Any] = {}
_CUTS: Dict[Tuple[str, int, int], List[float]] = {}


def plate_frames(path: Optional[str] = None) -> Any:
    """The reference plate (war_backdrop_v3.mp4, deterministic) decoded at 2 fps for render_qa.plate_cover; None when it cannot be made."""
    key = str(path or "")
    if key not in _PLATE_REF:
        out = None
        try:
            import tempfile
            from . import backdrop as _bd, render_qa as _qa

            p = path if path and Path(path).is_file() else _bd.ensure_backdrop(Path(tempfile.gettempdir()) / "war_plate_ref")
            out = _qa.decode(p, fps=2.0) if p else None
        except Exception:  # noqa: BLE001 - no plate, no measurement: the structural rules still hold
            out = None
        _PLATE_REF[key] = out
    return _PLATE_REF[key]


def _card_fns() -> Dict[str, Any]:
    if not _CARDS:
        from . import segments as _seg

        _CARDS.update(_seg.all_cards())
    return _CARDS


def card_cover(ly: Layer, t: float, plate: Any) -> float:
    """Share of the frame that differs from the plate when `ly` is drawn alone at local time t, exactly as the renderer composes it."""
    import json as _json

    import numpy as np
    from PIL import Image

    from . import render_qa as _qa, segments as _seg

    d = round(ly.end - ly.start, 2)
    key = _json.dumps([ly.kind, round(t, 2), d, ly.params, id(plate)], sort_keys=True, default=str)
    if key in _CARD_COVER:
        return _CARD_COVER[key]
    shifted = Layer(ly.kind, ly.start, ly.end, ly.params, dim=False)
    img = _seg._compose(ly.start + t, [shifted], _card_fns(), lambda *a: None).convert("RGB").resize((_qa.QW, _qa.QH), Image.BOX)
    v = float(_qa.plate_cover(np.asarray(img)[None], plate)[0])
    if len(_CARD_COVER) > 4000:
        _CARD_COVER.clear()
    _CARD_COVER[key] = v
    return v


def layer_cover(ly: Layer, plate: Any) -> Dict[str, Any]:
    """{min, thin_run_s, samples, thin}: sampled at THIN_STEP_S from half a second in (the fade-in is not the layer), three looks first."""
    d = ly.end - ly.start
    if d <= 0:
        return {"min": 1.0, "thin_run_s": 0.0, "samples": [], "thin": False}
    pts = [d * f for f in (0.2, 0.5, 0.8)] if d >= 1.5 else [d / 2.0]
    vals = [card_cover(ly, t, plate) for t in pts]
    if min(vals) >= THIN_SAFE:
        return {"min": round(min(vals), 3), "thin_run_s": 0.0, "samples": [round(v, 2) for v in vals], "thin": False}
    if d >= 1.5:
        pts = [THIN_STEP_S + i * THIN_STEP_S for i in range(int(max(0.0, d - 2 * THIN_STEP_S) / THIN_STEP_S) + 1)]
        vals = [card_cover(ly, t, plate) for t in pts]
    run = best = 0
    for v in vals:
        run = run + 1 if v < THIN_COVER else 0
        best = max(best, run)
    run_s = best * THIN_STEP_S if d >= 1.5 else (d if vals and vals[0] < THIN_COVER else 0.0)
    return {"min": round(min(vals), 3), "thin_run_s": round(run_s, 2), "samples": [round(v, 2) for v in vals],
            "thin": run_s > THIN_RUN_S or (d <= 1.5 and run_s > 0)}


def thin_layers(plan: Any, plate: Any = None) -> List[Layer]:
    """Self-backed layers that draw thin on the plate for more than THIN_RUN_S (measured). [] when no plate can be made."""
    plate = plate if plate is not None else plate_frames()
    if plate is None or not len(plate):
        return []
    out = []
    for ly in plan.layers:
        if ly.kind in SELF_BACKED and not (ly.params or {}).get("over"):
            try:
                if layer_cover(ly, plate)["thin"]:
                    out.append(ly)
            except Exception:  # noqa: BLE001 - a card that cannot be drawn is the renderer's fallback, not a finding here
                continue
    return out


def uncovered_spans_measured(plan: Any, total: float, tol: float = COVER_TOL, picture=None, plate: Any = None) -> List[Tuple[float, float, str]]:
    """uncovered_spans where a layer that is MEASURED thin does not count as covering (the 0:13.8 gap: a dark map the plan trusted)."""
    return uncovered_spans(plan, total, tol, picture, thin=thin_layers(plan, plate))


def _covers(ly: Layer) -> bool:
    """Hides the footage under it: a self-backed full-frame graphic or a card that dims the footage (not a corner mark or a footage mark)."""
    p = ly.params or {}
    if p.get("over") or ly.kind in SOFT:
        return False
    if ly.kind in SELF_BACKED or ly.kind in FULL_KINDS:
        # a full-frame layout that dims the footage (lay_claim, lay_document ...) hides it too (Moskva 046: a 9 s claim card dimmed the
        # next scene's Moskva warships clip)
        return ly.kind in SELF_BACKED or ly.kind in MOTION_KINDS or ly.kind in {"tac_map", "tac_route", "map_card"} or bool(ly.dim)
    return bool(ly.dim) and ly.kind not in CORNER_KINDS


def _cover_span(ly: Layer) -> Tuple[float, float]:
    from ..look import DIM_IN_S

    return (ly.start - DIM_IN_S if (ly.dim and ly.kind not in SELF_BACKED) else ly.start, ly.end)


def source_cuts(path: str) -> List[float]:
    """Seconds into the file where it cuts to another shot (render_qa's own hard-cut test at 10 fps); [] for a long file or one that cannot be read."""
    import os

    try:
        st = os.stat(path)
    except OSError:
        return []
    key = (path, int(st.st_size), int(st.st_mtime))
    if key not in _CUTS:
        disk = _cuts_disk(key)
        if disk is not None and disk.is_file():          # 2026-11-12 speed pass: one decode per clip file, ever (not per run)
            try:
                import json as _json

                _CUTS[key] = [float(x) for x in _json.loads(disk.read_text(encoding="utf-8"))]
                return _CUTS[key]
            except Exception:  # noqa: BLE001
                pass
        cuts: List[float] = []
        try:
            n = _clip_seconds(path)
            if n is not None and n <= 40.0:
                from . import render_qa as _qa

                fr_ = _qa.decode(path, fps=10.0)
                cuts = [round(i / 10.0, 2) for i in _qa.cuts(fr_)]
        except Exception:  # noqa: BLE001
            cuts = []
        _CUTS[key] = cuts
        if disk is not None:
            try:
                import json as _json

                disk.write_text(_json.dumps(cuts), encoding="utf-8")
            except OSError:
                pass
    return _CUTS[key]


def _cuts_disk(key: Tuple[str, int, int]) -> Optional[Path]:
    import hashlib

    try:
        from map_scene.render import cache_dir

        d = Path(cache_dir()) / "war_cuts"
    except Exception:  # noqa: BLE001
        d = Path.home() / ".semantic_yt_studio" / "war_cuts"
    try:
        d.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None
    return d / (hashlib.sha1(repr(key).encode("utf-8")).hexdigest() + ".json")


def visible_footage_pieces(plan: Any, total: float, picture=None, cuts=None, hook_end: float = 0.0, thin: Optional[Sequence[Any]] = None) -> List[Tuple[float, float, str]]:
    """[(start, end, path)] of footage the viewer actually SEES: each shot runs to the next shot's start; the spans of opaque graphics and dimming
    cards are cut out of it (a measured-thin map does not hide the clip... it is not counted as hiding it either: the clip is under it, the map over
    it, so it hides), and it is split where the source file cuts to another shot. Pieces inside the montage hook (end <= hook_end) are left out."""
    ok = picture or _has_picture
    cut_fn = cuts if cuts is not None else source_cuts
    shots = sorted(plan.shots, key=lambda x: x.start)
    cov = _spans_union([_cover_span(ly) for ly in plan.layers if _covers(ly)])
    out: List[Tuple[float, float, str]] = []
    for i, sh in enumerate(shots):
        if not ok(sh.path):
            continue
        end = min(sh.end, shots[i + 1].start) if i + 1 < len(shots) else sh.end
        end = min(end, total) if total > 0 else end
        if end - sh.start <= 0.04:
            continue
        marks = [sh.start, end]
        for c in cut_fn(sh.path) or []:
            t = sh.start + (c - sh.seek)
            if sh.start + 0.04 < t < end - 0.04:
                marks.append(t)
        marks = sorted(marks)
        for a, b in zip(marks[:-1], marks[1:]):
            cur = a
            for x, y in cov + [(b, b)]:
                if y <= cur or x >= b:
                    continue
                if x - cur > 0.04:
                    out.append((round(cur, 3), round(min(x, b), 3), sh.path))
                cur = max(cur, y)
            if b - cur > 0.04:
                out.append((round(cur, 3), round(b, 3), sh.path))
    return [p for p in out if p[1] > hook_end + 0.05]


def short_footage_pieces(plan: Any, total: float, picture=None, cuts=None, hook_end: float = 0.0, minimum: float = MIN_SHOT_S) -> List[Tuple[float, float, str]]:
    return [p for p in visible_footage_pieces(plan, total, picture, cuts, hook_end) if p[1] - p[0] < minimum - 1e-6]


def plan_check(plan: Any, total: float, hook_end: float = 0.0, plate: Any = None, picture=None, cuts=None) -> Dict[str, Any]:
    """The plan-level mirror of render_qa: uncovered spans (measured), thin layers (sparse-grid risk) and visible footage pieces under MIN_SHOT_S."""
    thin = thin_layers(plan, plate)
    return {"uncovered": uncovered_spans(plan, total, picture=picture, thin=thin),
            "sparse_risk": [(round(ly.start, 2), round(ly.end, 2), ly.kind) for ly in thin],
            "short_pieces": short_footage_pieces(plan, total, picture, cuts, hook_end)}


def _trim_full_overlaps(plan: Any, counts: Dict[str, int]) -> None:
    """Two full-frame graphics at once: the one drawn on top hides the other, so the hidden part is cut away (Bakhmut v2: a situation map started
    1.3 s before the tactical map before it ended and hid its last chips)."""
    for a in [ly for ly in plan.layers if ly.kind == "tac_map" and not (ly.params or {}).get("over")]:
        for b in [ly for ly in plan.layers if ly.kind == "map_card" and not (ly.params or {}).get("over")]:
            if a.start < b.start - 0.3 and a.end > b.start + 0.04 and b.end > a.end:        # a situation map starting on top of the tactical map: the tactical map runs on
                a.end = fr(b.end)
                if isinstance(a.params, dict) and float(a.params.get("total_dur") or 0.0) > 0:
                    a.params["total_dur"] = max(float(a.params["total_dur"]), a.end - a.start + float(a.params.get("t_offset") or 0.0))
                plan.layers.remove(b)
                counts["overlaps_merged"] = counts.get("overlaps_merged", 0) + 1
    full = [ly for ly in plan.layers if (ly.kind in SELF_BACKED or ly.kind in FULL_KINDS) and not (ly.params or {}).get("over") and _covers(ly)
            and ly.kind != BACKING_KIND]
    for a in sorted(full, key=lambda x: x.start):
        for b in sorted(full, key=lambda x: x.start):
            if a is b or not (a.start < b.start - 0.3 and a.end > b.start + 0.04 and b.end > a.start):
                continue
            if b.start - a.start >= 1.0:                             # the planner sorts layers by start: b is drawn over a, a loses its hidden tail
                a.end = fr(b.start)
                counts["overlaps_trimmed"] = counts.get("overlaps_trimmed", 0) + 1


def _political(ly: Layer) -> Layer:
    """A thin dark map as the coloured political look; a map_card becomes the equivalent tac_map (same places)."""
    p = dict(ly.params or {})
    if ly.kind == "map_card":
        names = [str(x) for x in (p.get("places") or []) if isinstance(x, str)] or [str(x.get("label") or "") for x in (p.get("pins") or []) if isinstance(x, dict) and x.get("label")]
        keep = {k: v for k, v in p.items() if k in ("seed", "csv_graphic", "start", "status")}
        return Layer("tac_map", ly.start, ly.end, dict(keep, theme="political", places=[{"name": n, "kind": "pin"} for n in names if n]), dim=False)
    p["theme"] = "political"
    return Layer(ly.kind, ly.start, ly.end, p, dim=ly.dim)


def _repair_thin(plan: Any, rows: Sequence[Dict[str, Any]], cat: Any, log_by_no: Dict[str, Any], counts: Dict[str, int], plate: Any) -> None:
    """A measured-thin layer is made to cover: a dark map becomes the coloured political look, then draws its other land lighter than the sea, and
    when that is still thin the layer is replaced by a full-frame motion card from the narration; any other card gets the backing field under it."""
    for ly in thin_layers(plan, plate):
        if ly not in plan.layers:
            continue
        idx = plan.layers.index(ly)
        if ly.kind in ("map_card", "tac_map", "tac_route"):
            cur = ly
            for step in ("political", "context"):
                new = _political(cur) if step == "political" else Layer(cur.kind, cur.start, cur.end, dict(cur.params, context_fill=True), dim=cur.dim)
                if step == "political" and cur.params.get("theme") == "political" and cur.kind != "map_card":
                    continue
                cur = new
                plan.layers[idx] = cur
                if not layer_cover(cur, plate)["thin"]:
                    counts["thin_maps_fixed"] = counts.get("thin_maps_fixed", 0) + 1
                    break
            else:
                made = _motion_over(rows, cat, log_by_no, cur.start, cur.end, plan.layers) or Layer(BACKING_KIND, cur.start, cur.end, {"seed": int(cur.start)}, dim=False)
                plan.layers[idx] = made
                counts["thin_maps_replaced"] = counts.get("thin_maps_replaced", 0) + 1
        else:
            plan.layers.insert(0, Layer(BACKING_KIND, max(0.0, fr(ly.start - 0.04)), ly.end, {"seed": int(ly.start)}, dim=False))   # starts a frame early: sorted under the card
            counts["thin_cards_backed"] = counts.get("thin_cards_backed", 0) + 1


def _card_words(ly: Layer) -> str:
    """The sentence a full-frame text card shows, for telling a repeat."""
    p = ly.params or {}
    return " ".join(str(p.get("text") or p.get("body") or p.get("title") or "").lower().split())


def _absorb_short_pieces(plan: Any, rows: Sequence[Dict[str, Any]], cat: Any, log_by_no: Dict[str, Any], counts: Dict[str, int], total: float,
                         hook_end: float = 0.0, cuts=None, picture=None) -> None:
    """A visible footage piece under MIN_SHOT_S outside the hook is never stretched or frozen: an abutting graphic or dimming card takes it
    (under 2 s), or a full-frame motion card from the narration covers it (a run of adjacent short pieces is one stretch)."""
    for _ in range(6):
        pcs = sorted(short_footage_pieces(plan, total, picture, cuts, hook_end))
        if not pcs:
            return
        runs: List[List[float]] = []
        for a, b, _p in pcs:
            if runs and a - runs[-1][1] < 0.06:
                runs[-1][1] = b
            else:
                runs.append([a, b])
        for a, b in runs:
            covers = [ly for ly in plan.layers if _covers(ly) and ly.kind != BACKING_KIND]
            nxt = min((ly for ly in covers if abs(_cover_span(ly)[0] - b) < 0.3), key=lambda x: x.start, default=None)
            prv = max((ly for ly in covers if abs(ly.end - a) < 0.3), key=lambda x: x.end, default=None)
            if b - a < 3.0 and (nxt is not None or prv is not None):     # was 2.0: 11 typed-text cards came from 2-3 s pieces (2026-11-30)
                tgt = nxt if nxt is not None else prv
                tgt.params = dict(tgt.params or {}, short_cover=True)       # protect_earned leaves a cover that closes a short piece
                if nxt is not None:
                    nxt.start = fr(a + (0.2 if nxt.dim and nxt.kind not in SELF_BACKED else 0.0))
                else:
                    prv.end = fr(b)
                counts["short_pieces_absorbed"] = counts.get("short_pieces_absorbed", 0) + 1
                continue
            lid = next((ly for ly in plan.layers if (ly.params or {}).get("over") and ly.kind in MOTION_KINDS
                        and min(ly.end, b) - max(ly.start, a) >= 0.7 * (b - a)), None)
            if lid is not None:             # a CSV-asked card made to sit on the footage: it covers the clip itself instead of stacking another card on it
                lid.params = dict({k: v for k, v in lid.params.items() if k != "over"}, short_cover=True)
                lid.start, lid.end = fr(min(lid.start, a)), fr(max(lid.end, b))
                lid.dim = False
                counts["short_pieces_absorbed"] = counts.get("short_pieces_absorbed", 0) + 1
                continue
            need = MIN_SHOT_S - (b - a) + 0.05
            same_clip = any(sh.start <= a - need + 0.02 and sh.end >= b - 0.02 for sh in plan.shots if sh.path and "backdrop" not in str(sh.path))
            if prv is not None and b - a >= 1.2 and need > 0 and (prv.end - prv.start) - need >= 2.5 and same_clip \
                    and prv.kind in ({"tac_map", "tac_route", "map_card"} | MOTION_KINDS):
                prv.end = fr(prv.end - need)    # the map / card before gives back the seconds the clip lacks: the clip plays, nothing new fades in
                counts["short_pieces_given_back"] = counts.get("short_pieces_given_back", 0) + 1
                continue
            if prv is not None and prv.kind in ({"tac_map", "tac_route", "map_card"} | LAYOUT_KINDS) and b - a < 3.0 \
                    or prv is not None and prv.kind in MOTION_KINDS and b - a < 1.2:
                prv.params = dict(prv.params or {}, short_cover=True)
                prv.end = fr(b)                 # the map / card that ends here carries on: no new card fading in over a split second of clip
                counts["short_pieces_continued"] = counts.get("short_pieces_continued", 0) + 1
                continue
            cur = a
            while b - cur > 0.04:
                made = _motion_over(rows, cat, log_by_no, cur, b, plan.layers)
                if made is None:
                    row = next((r for r in rows if r["_start"] - 0.01 <= cur < r["_end"]), rows[0] if rows else None)
                    seed = int(row["_no"]) if row is not None and str(row.get("_no", "")).isdigit() else int(cur)
                    made = Layer(BACKING_KIND, fr(cur), fr(b), {"seed": seed}, dim=False)
                if made.end <= cur + 0.04:
                    break
                made.params = dict(made.params or {}, short_cover=True)
                twin = next((ly for ly in plan.layers if ly.kind in MOTION_KINDS and _card_words(ly) and _card_words(ly) == _card_words(made)
                             and ly.end >= cur - 1.2 and ly.start <= made.end), None)
                if twin is not None:                # this sentence is already on screen here: its card stays on instead of the same words again
                    twin.params = dict(twin.params or {}, short_cover=True)
                    twin.start, twin.end = fr(min(twin.start, cur)), fr(max(twin.end, made.end))
                    twin.dim = False
                    counts["repeat_cards_joined"] = counts.get("repeat_cards_joined", 0) + 1
                    cur = made.end
                    continue
                plan.layers.insert(0, made)
                cur = made.end
            counts["short_pieces_covered"] = counts.get("short_pieces_covered", 0) + 1
    _prune_marks(plan, counts)


# ------------------------------------------------------------------------------------------------ earned footage ------------------
# Bakhmut v2 (2026-11-09): the Footage Director found verified clips for nine scenes and only ~24 s of the film's 95 s showed footage: the rest sat
# under opaque maps and full-frame cards that other rules (a map for every named place, the CSV graphic column, the graphic floor, recap cards)
# had placed on those same scenes. A clip the director earned is the documentary; the graphics are support. This pass runs last (and again at
# render time in harden_measured) on every scene whose footage is earned_footage(): its clip is full-frame for at least EARNED_SHARE of the scene.
#   - dimming cards (stickers, recap, big number, layouts, planner cards) stop dimming: they sit on the clip;
#   - motion cards (title, date card, keywords, kinetic, quote...) take their over-footage form (params over=True), also when the CSV asked for them;
#   - an opaque map becomes the corner locator map (map_inset) when it names a place, and is cut out of the scene either way;
#   - any other opaque full-frame card (chart, timeline, split compare, icons...) is cut to ONE insert of at most EARNED_INSERT_S s (never more than
#     30 % of the scene, never leaving a clip piece under MIN_SHOT_S); a second one is dropped and logged.

def _cut_out(plan: Any, ly: Layer, a: float, b: float) -> None:
    """Remove [a, b] from a layer: what is left before and after stays (>= 0.8 s), a map piece after the cut continues the same map."""
    before = a - ly.start >= 0.8
    after = ly.end - b >= 0.8
    old_start, old_end = ly.start, ly.end
    if after:
        if before:
            tail = Layer(ly.kind, fr(b), old_end, dict(ly.params or {}), dim=ly.dim)
            if ly.kind in ("tac_map", "tac_route") and isinstance(tail.params, dict):
                tail.params["t_offset"] = round(float(tail.params.get("t_offset") or 0.0) + (b - old_start), 3)
                tail.params.pop("enter_from", None)
            plan.layers.append(tail)
            ly.end = fr(a)
        else:
            ly.start = fr(b)
            if ly.kind in ("tac_map", "tac_route") and isinstance(ly.params, dict):
                ly.params["t_offset"] = round(float(ly.params.get("t_offset") or 0.0) + (b - old_start), 3)
                ly.params.pop("enter_from", None)
    elif before:
        ly.end = fr(a)
    else:
        plan.layers[:] = [x for x in plan.layers if x is not ly]


def _locator_of(ly: Layer, a: float, b: float) -> Optional[Layer]:
    from . import maps_tactical as MT

    p = ly.params if isinstance(ly.params, dict) else {}
    names: List[str] = []
    for pl in p.get("places") or []:
        nm = pl.get("name") if isinstance(pl, dict) else None
        if nm and nm not in names:
            names.append(str(nm))
    pts = [q for q in (MT.resolve_place(n)[0] for n in names[:4]) if q][:2]
    if not pts:
        return None
    lat0, lon0 = sum(q["lat"] for q in pts) / len(pts), sum(q["lon"] for q in pts) / len(pts)
    return Layer("map_inset", fr(a), fr(b), {"pins": [{"lat": q["lat"], "lon": q["lon"], "label": q["name"], "start": 0.4 + 0.3 * i} for i, q in enumerate(pts)],
                                              "pos": "tr", "width": 320, "frame": [lon0 - 5.5, lat0 - 3.0, lon0 + 5.5, lat0 + 3.0]}, dim=False)


def protect_earned(plan: Any, rows: Sequence[Dict[str, Any]], counts: Dict[str, int], log_by_no: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """See the block comment above. Returns {scene_no: [what was done]} (also counted in `counts` as earned_*)."""
    done: Dict[str, List[str]] = {}
    log_by_no = log_by_no or {}

    def note(r: Dict[str, Any], what: str) -> None:
        done.setdefault(str(r["_no"]), []).append(what)
        key = "earned_" + what.split(":")[0]
        counts[key] = counts.get(key, 0) + 1
        dec = log_by_no.get(str(r["_no"]))
        if dec is not None and ("earned:" + what) not in dec.flags:
            dec.flags.append("earned:" + what)

    for r in earned_rows(rows):
        s0, e0 = r["_start"], r["_end"]
        own = sorted([s for s in plan.shots if s.path == r["footage"] and s.start < e0 - 0.05 and s.end > s0 + 0.05], key=lambda s: s.start)
        if not own:
            continue
        st, en = max(s0, own[0].start), min(e0, max(s.end for s in own))      # where the earned clip is actually on screen (its held tail is free for graphics)
        length = en - st
        if length < 1.0:
            continue
        covers = [ly for ly in plan.layers if ly.end > st + 0.3 and ly.start < en - 0.3 and _covers(ly)]
        covers.sort(key=lambda ly: (0 if (ly.params or {}).get("csv_graphic") else 1, ly.start))
        insert_used = False
        has_inset = any(ly.kind == "map_inset" and ly.end > st and ly.start < en for ly in plan.layers)
        for ly in covers:
            if ly not in plan.layers:
                continue
            p = ly.params if isinstance(ly.params, dict) else {}
            csv = bool(p.get("csv_graphic"))
            tag = ":csv" if csv else ""
            if p.get("short_cover"):
                continue
            inside = min(ly.end, en) - max(ly.start, st)
            if ly.kind not in ("tac_map", "tac_route", "map_card") and (ly.end - ly.start) - inside >= 1.5:
                # a card that mostly belongs to the scene next to this one (it starts on the clip's last seconds): it starts where the clip ends / ends where it starts
                if ly.start >= st - 0.05 and ly.end > en:
                    ly.start = fr(en)
                else:
                    ly.end = fr(st)
                note(r, "trimmed:" + ly.kind + tag)
                continue
            if ly.kind == BACKING_KIND:
                _cut_out(plan, ly, max(ly.start, st), min(ly.end, en))
                note(r, "unbacked")
            elif ly.kind in MOTION_KINDS or ly.kind in LAYOUT_KINDS:
                ly.params = dict(p, over=True)
                ly.dim = False
                note(r, "over:" + ly.kind + tag)
            elif ly.kind not in FULL_KINDS:
                ly.dim = False                                  # a sticker, recap, big number or planner card: it sits on the clip, the clip stays bright
                note(r, "bright:" + ly.kind)
            elif ly.kind in ("tac_map", "tac_route", "map_card"):
                a_in, b_in = max(ly.start, st), min(ly.end, en)
                loc = None if has_inset else _locator_of(ly, max(a_in, st + 0.3), min(en, max(a_in, st + 0.3) + 4.5))
                if loc is not None and loc.end - loc.start >= 1.5:
                    plan.layers.append(loc)
                    has_inset = True
                    note(r, "locator" + tag)
                else:
                    note(r, "map_cut" + tag)
                _cut_out(plan, ly, a_in, b_in)
            else:                                               # chart, timeline, split compare, icons, satellite, document...: no over-footage form
                dur = min(EARNED_INSERT_S, max(0.0, length * (1.0 - EARNED_SHARE)), length - MIN_SHOT_S, ly.end - ly.start)
                if insert_used or dur < 1.5:
                    _cut_out(plan, ly, max(ly.start, st), min(ly.end, en))
                    note(r, "dropped:" + ly.kind + tag)
                    continue
                opts = [max(ly.start, st), st, en - dur]
                a = next((x for x in opts if st - 0.01 <= x <= en - dur + 0.01 and ((x - st) < 0.05 or (x - st) >= MIN_SHOT_S)
                          and ((en - x - dur) < 0.05 or (en - x - dur) >= MIN_SHOT_S)), st)
                ins = Layer(ly.kind, fr(a), fr(a + dur), dict(p), dim=ly.dim)
                _cut_out(plan, ly, max(ly.start, st), min(ly.end, en))
                plan.layers.append(ins)
                insert_used = True
                note(r, "insert:" + ly.kind + tag)
    if done:
        plan.layers.sort(key=draw_order)
    return done


def _harden(plan: Any, rows: Sequence[Dict[str, Any]], cat: Any, log_by_no: Dict[str, Any], counts: Dict[str, int], total: float, hook_end: float,
            cfg: Dict[str, Any]) -> None:
    """End of the direction pass (no rendering): two full-frame graphics at once, short visible footage pieces; then the bare-span rule again."""
    if total <= 0:
        return
    _trim_full_overlaps(plan, counts)
    before = counts.get("short_pieces_covered", 0) + counts.get("short_pieces_absorbed", 0)
    _absorb_short_pieces(plan, rows, cat, log_by_no, counts, total, hook_end)
    _cover_plate(plan, rows, cat, log_by_no, counts, total)
    if counts.get("short_pieces_covered", 0) + counts.get("short_pieces_absorbed", 0) != before:
        _prune_marks(plan, counts)                       # a clip now hidden by a card carries no footage mark


# ------------------------------------------------------------------------------------------------ hand-offs (2026-11-12) ------------
# Owner: "there are many flashes in the video". Slice render: map -> 0.1-0.3 s of the clip underneath -> radar card (7.1 s, 24.4 s, 152.3 s),
# and card -> 0.2 s of bare background -> next card (88.6, 97.5, 163.1, 169.9, 176.4 s). Each full-frame card fades itself in and out, so two
# cards back to back pass through whatever lies under them. A full-frame layer followed by another within HANDOFF_GAP_S now stays (under it:
# the later start is drawn on top) until the next one has faded in: one direct cross-fade, never a glimpse or a blink.
HANDOFF_GAP_S = 0.35
HANDOFF_S = 0.6


def _handoffs(plan: Any, counts: Dict[str, int]) -> None:
    covers = sorted([ly for ly in plan.layers if _covers(ly) and ly.kind != BACKING_KIND and ly.kind not in CORNER_KINDS],
                    key=lambda ly: (ly.start, ly.end))
    for i, a in enumerate(covers):
        nxt = min((b for b in covers[i + 1:] if b is not a and b.start >= a.start + 0.3 and -0.05 <= b.start - a.end <= HANDOFF_GAP_S),
                  key=lambda b: b.start, default=None)
        if nxt is None:
            continue
        want = fr(min(nxt.end, nxt.start + HANDOFF_S))
        if want > a.end:
            a.end = want
            counts["handoffs"] = counts.get("handoffs", 0) + 1


def harden_measured(plan: Any, scenes: Sequence[Dict[str, Any]], plate_path: Optional[str] = None, hook_end: float = 0.0, cat: Any = None) -> Dict[str, int]:
    """Render-time pass (integration.run_war_documentary, once the plate exists): every self-backed layer is MEASURED against the plate as the
    compositor draws it; thin ones are repaired (dark map -> coloured political look -> lighter context land -> motion card), then the short visible
    footage pieces and bare spans are closed again. Returns the counts. The plan keeps its own look until here: the planner tests stay about intent."""
    counts: Dict[str, int] = {}
    rows = []
    for i, sc in enumerate(scenes or []):
        try:
            st, en = fr(float(sc.get("start", sc.get("_start", 0.0)))), fr(float(sc.get("end", sc.get("_end", 0.0))))
        except (TypeError, ValueError):
            continue
        if en > st:
            rows.append(dict(sc, _start=st, _end=en, _no=sc.get("scene_no", i + 1)))
    rows.sort(key=lambda r: (r["_start"], str(r["_no"])))
    if not rows:
        return counts
    total = max(r["_end"] for r in rows)
    if cat is None:
        from . import planner as _pl

        cat = _pl._default_catalog()
    plate = plate_frames(plate_path)
    if plate is not None:
        try:
            _repair_thin(plan, rows, cat, {}, counts, plate)
        except Exception:  # noqa: BLE001 - measuring never stops a render
            pass
    _trim_full_overlaps(plan, counts)
    _absorb_short_pieces(plan, rows, cat, {}, counts, total, hook_end)
    _cover_plate(plan, rows, cat, {}, counts, total)
    protect_earned(plan, rows, counts)
    no_flash(plan, counts)
    _prune_marks(plan, counts)
    if total > 0:                             # the render-time repairs above must not undo the picture floor (slice: 30 % planned, 17 % rendered)
        _picture_floor(plan, total, counts)
    _handoffs(plan, counts)                   # last: two full-frame cards in a row cross-fade directly (no clip glimpse, no blank blink)
    plan.layers.sort(key=draw_order)          # the planner's own order: the later start is drawn on top
    return counts
