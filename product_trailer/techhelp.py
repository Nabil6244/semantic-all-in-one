"""Tech-help step parser (docs/product_trailer/SPENCER_TECH_HELP_REFERENCE.md, step 2): narration -> a settings walk on an iPhone or a Galaxy.

The narrator says the path the way a tech-help presenter does ("go to Settings, scroll down to Privacy and Security, then Wired Accessories, and
I'd select Always Ask"). plan_steps() finds the settings named in a stretch of narration (in the order they are said), fills in any page the
narrator skipped from the real menu tree (settings_tree.py), and returns the `ui` spec the uikit_ios skins draw: the pages that are visited,
each with its real neighbouring rows, and a tap on every row at the moment it is said. "Turn this off" / "turn it on" sets the switch's start
state so the tap lands on the wanted state. A written `steps` cell can say the same thing exactly:
    iphone: Settings > Privacy & Security > Wired Accessories = Always Ask; android: Settings > Security and privacy > Auto Blocker = on
Only word times are used (no Gemini, no Whisper run here). Times in the returned script are seconds after `a`.
"""
from __future__ import annotations

import copy
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .settings_tree import TREES, parents
from .voiceover import norm, tokens

ANDROID = {"android", "samsung", "galaxy", "oneui", "pixel"}
APPLE = {"iphone", "ios", "ipad", "apple"}
TV_WORDS = {"tv", "television", "remote", "roku", "firestick", "smarttv"}
WEB_WORDS = {"gmail", "browser", "computer", "laptop", "website", "desktop", "pc"}
WIDE = ("tv", "web")      # full-frame skins (uikit_wide.mjs): no 3D phone beside them, the presenter in a round face bubble
STRONG_CUES = {"tap", "open", "select", "choose", "into", "hit", "click", "press", "then", "find", "goto"}
CUE_PAIRS = {("go", "to"), ("head", "to"), ("down", "to"), ("over", "to"), ("on", "to"), ("tap", "on"), ("click", "on"), ("press", "on"), ("go", "into"), ("find", "the")}
POSSESSIVE = {"your", "my", "the", "a", "this", "that", "our", "their", "his", "her", "new", "old", "any", "every"}
ALWAYS_NAMES = {"wifi", "bluetooth", "icloud", "imessage"}
OFF = {"off", "disable", "disabled", "deactivate", "stop", "uncheck"}
ON = {"on", "enable", "enabled", "activate", "allow", "check"}
MIN_GAP, PUSH_GAP, SCROLL_GAP = 0.75, 1.05, 1.9   # seconds between taps: same page / after a page push / after a push to a row below the fold
FOLLOW_GAP = 0.7   # the switch on the page a tap just opened (its master pill): the push takes 0.45 s, then it flips on the narrator's "on"
W_T = Tuple[str, float, float]


def _label_toks(label: str) -> Tuple[str, ...]:
    return tuple(t for t in (norm(x) for x in str(label).replace("&", " and ").replace("-", "").split()) if t)


def _index(skin: str) -> List[Tuple[Tuple[str, ...], str, int, int]]:
    """Every way a row can be said -> (page, section, row); longest phrases first so 'privacy and security' beats 'privacy'."""
    tree, out = TREES[skin], []
    for pk, page in tree.items():
        for si, sec in enumerate(page["sections"]):
            for ri, row in enumerate(sec["rows"]):
                for say in [row["label"], *row.get("alias", [])]:
                    for form in {say, say.replace("-", " ")}:   # "Interest-Based": one word in a script, two in a voice's word times
                        toks = _label_toks(form)
                        if toks:
                            out.append((toks, pk, si, ri))
    out.sort(key=lambda x: -len(x[0]))
    return out


def _one_word_ok(toks: Sequence[str], i: int, w: str) -> bool:
    """A one-word name ("general", "phone", "ads") counts only when it is clearly a place to go: "go to / tap / open / then" right before it,
    or "settings" / "app" right after it; never "your phone", "the camera"."""
    prev, prev2, nxt = (toks[i - 1] if i else ""), tuple(toks[max(0, i - 2):i]), (toks[i + 1] if i + 1 < len(toks) else "")
    if prev in POSSESSIVE and not (i >= 2 and (toks[i - 2], prev) in {("tap", "the"), ("select", "the"), ("open", "the"), ("find", "the")}):
        return False
    return w in ALWAYS_NAMES or prev in STRONG_CUES or prev2 in CUE_PAIRS or (len(prev2) == 2 and prev2[0] in STRONG_CUES and prev in ("on", "the")) or nxt in ("settings", "app", "tab")


def platform_of(text: str, default: str = "ios") -> str:
    """'oneui' for Android / Samsung, 'ios' for iPhone, 'tv' for a TV, 'web' for email / a computer's browser (most named wins), else `default`."""
    toks = set(tokens(text))
    n = {"oneui": len(toks & ANDROID), "ios": len(toks & APPLE), "tv": len(toks & TV_WORDS), "web": len(toks & WEB_WORDS)}
    top = max(n.values())
    best = [k for k, v in n.items() if v == top]
    return default if not top or len(best) > 1 else best[0]


def _mentions(seq: Sequence[W_T], skin: str, start: str = "root") -> List[Dict[str, Any]]:
    """Settings named in a timed token sequence, in spoken order, with the switch state asked for around each.
    A name on several pages ("Messages": Apps, Location Services, Storage) is read where the walk is: the page it is on, else a page
    below it, else a row that opens a page, else the one nearest the root."""
    idx, tree, toks, out, i = _index(skin), TREES[skin], [w for w, _s, _e in seq], [], 0
    par, cur = parents(tree), start
    while i < len(toks):
        cands = []
        for say, pk, si, ri in idx:
            n = len(say)
            if cands and n < cands[0][0]:
                break                                  # idx is longest first: only the longest names that match here compete
            if tuple(toks[i:i + n]) != say:
                continue
            if n == 1 and not _one_word_ok(toks, i, say[0]):
                continue
            cands.append((n, pk, si, ri))
        if not cands:
            i += 1
            continue

        def score(c):
            ch = _chain(tree, par, c[1])
            linked = bool(tree[c[1]]["sections"][c[2]]["rows"][c[3]].get("to"))
            return (0 if c[1] == cur else 1 if cur in ch else 2 if linked else 3, len(ch))
        n, pk, si, ri = min(cands, key=score)
        row = tree[pk]["sections"][si]["rows"][ri]
        cur = row["to"] if row.get("to") in tree else pk
        out.append({"page": pk, "sec": si, "row": ri, "label": row["label"], "t0": seq[i][1], "t1": seq[i + n - 1][2], "_i": i, "_n": n})
        i += n
    for k, m in enumerate(out):   # on / off words around a name: back to the previous name, ahead up to the next one (they belong to it)
        lo = max(m["_i"] - 6, out[k - 1]["_i"] + out[k - 1]["_n"] if k else 0)
        hi = min(m["_i"] + m["_n"] + 4, out[k + 1]["_i"] - 2 if k + 1 < len(out) else len(toks))   # "…, and turn on X": the two words before a name are its own
        near = set(toks[lo:m["_i"]] + toks[m["_i"] + m["_n"]:hi])
        m["want"] = False if near & OFF else True if near & ON else None
    for m in out:
        del m["_i"], m["_n"]
    dedup: List[Dict[str, Any]] = []
    for m in out:   # a name said twice in a row ("Wired Accessories… wired accessories, tap that") is one tap, on the later word
        if dedup and (dedup[-1]["page"], dedup[-1]["sec"], dedup[-1]["row"]) == (m["page"], m["sec"], m["row"]):
            dedup[-1] = {**m, "want": m["want"] if m["want"] is not None else dedup[-1]["want"]}
        else:
            dedup.append(m)
    return dedup


def _chain(tree: Dict[str, Any], par: Dict[str, str], page: str) -> List[str]:
    """Pages from the root down to `page` (inclusive)."""
    out = [page]
    while out[-1] != "root" and out[-1] in par:
        out.append(par[out[-1]])
    return list(reversed(out)) if out[-1] == "root" else [page]


def _opener(tree: Dict[str, Any], parent: str, child: str) -> Optional[Tuple[int, int]]:
    for si, sec in enumerate(tree[parent]["sections"]):
        for ri, row in enumerate(sec["rows"]):
            if row.get("to") == child:
                return si, ri
    return None


def _below_fold(skin: str, page: Dict[str, Any], si: int, ri: int) -> bool:
    """Rough check (same metrics as uikit_ios) whether a row needs a scroll before its tap."""
    k = 540 / 390
    if skin in WIDE:
        return False
    if skin == "oneui":
        y, row_h, head, gap = (36 + (210 if page.get("large", True) else 56)) * k, 60 * k, 36 * k, 14 * k
    else:
        y, row_h, head, gap = (54 + 44 + (52 if page.get("large", True) else 0) + (52 if page.get("search") else 0)) * k, 46 * k, 34 * k, 20 * k
    for s, sec in enumerate(page["sections"]):
        y += head if sec.get("header") else 8 * k
        if s == si:
            return y + (ri + 1) * row_h > 1170 - 60 * k
        y += len(sec["rows"]) * row_h + gap + (len(sec.get("footer", "")) // 40 + 1) * 18 * k * bool(sec.get("footer"))
    return False


def _same_switch(page: Dict[str, Any], label: str) -> Optional[Tuple[int, int]]:
    """The switch on a page that carries the name of the row that opened it (One UI master pills, 'Location Services' on its own page)."""
    for si, sec in enumerate(page["sections"]):
        for ri, row in enumerate(sec["rows"]):
            if "toggle" in row and _label_toks(row["label"]) == _label_toks(label):
                return si, ri
    return None


def _walk(skin: str, mentions: List[Dict[str, Any]], start: str = "root") -> List[Dict[str, Any]]:
    """Taps (page, sec, row or back) from the root (or an app's own settings, `start`) that reach every mention in order, filling in
    skipped pages; each keeps its mention's time."""
    tree, par = TREES[skin], parents(TREES[skin])
    stack, taps = [start], []
    for m in mentions:
        if m["page"] not in tree:
            continue
        row = tree[m["page"]]["sections"][m["sec"]]["rows"][m["row"]]
        if row.get("to") and row["to"] in stack:
            continue                       # a page we are already on (or came through) was named again: "find Phone and tap on Apps" never backs out
        chain = _chain(tree, par, m["page"])
        if start != "root":
            if start not in chain:
                continue                   # outside the app the narrator opened
            chain = chain[chain.index(start):]
        elif chain[0] != "root" and m["page"] not in stack:
            continue                       # unreachable page: never draw a walk that jumps
        keep = 0                           # how much of the current stack the new chain shares
        while keep < min(len(stack), len(chain)) and stack[keep] == chain[keep]:
            keep += 1
        for _ in range(len(stack) - keep):
            taps.append({"back": True, "m": m, "filled": True})
            stack.pop()
        for a, b in zip(chain[keep - 1:], chain[keep:]):
            op = _opener(tree, a, b)
            if op is None:
                break
            taps.append({"page": a, "sec": op[0], "row": op[1], "m": m, "filled": True})
            stack.append(b)
        taps.append({"page": m["page"], "sec": m["sec"], "row": m["row"], "m": m, "filled": False})
        if row.get("to") and row["to"] in tree:
            stack.append(row["to"])
            sw = _same_switch(tree[row["to"]], row["label"]) if m["want"] is not None else None
            if sw:   # "tap Auto Blocker and turn it on": the page it opens has that switch first, so flip it too
                taps.append({"page": row["to"], "sec": sw[0], "row": sw[1], "m": m, "filled": False, "follow": True})
    return taps


def _time(skin: str, taps: List[Dict[str, Any]], a: float, b: float) -> List[Dict[str, Any]]:
    """Seconds after `a` for every tap: a named row is tapped just after its name is said; filled-in steps come just before the named one."""
    tree, dur = TREES[skin], b - a
    # a row whose page opens on a switch the narrator then turns on/off is tapped as its name ends (two taps share one short phrase)
    want = [max(0.6, t["m"]["t1"] - a + (0.0 if i + 1 < len(taps) and taps[i + 1].get("follow") else 0.25)) for i, t in enumerate(taps)]
    for i in range(len(taps) - 1, -1, -1):   # filled steps lead up to their mention, spaced back from it
        if taps[i]["filled"] and i + 1 < len(taps) and taps[i + 1]["m"] is taps[i]["m"] and not taps[i + 1].get("follow"):
            want[i] = want[i + 1] - PUSH_GAP
    out, prev, pushed = [], -9.0, False
    for t, w in zip(taps, want):
        need = MIN_GAP
        if pushed:
            page = tree[t["page"]] if not t.get("back") else None
            need = SCROLL_GAP if page and _below_fold(skin, page, t["sec"], t["row"]) else FOLLOW_GAP if t.get("follow") else PUSH_GAP
        at = max(w, prev + need, 0.6)
        if at > dur - 0.5:   # named at the very end of the walk: tapped a little early (as the name is said), else dropped
            early = max(prev + need * 0.8, dur - 0.5)
            if early > dur - 0.45 or at - (dur - 0.5) > 0.8:
                break
            at = early
        out.append({**t, "at": round(at, 2)})
        prev = at
        row = None if t.get("back") else tree[t["page"]]["sections"][t["sec"]]["rows"][t["row"]]
        pushed = bool(t.get("back") or (row and row.get("to") in tree))
    return out


def _ui(skin: str, timed: List[Dict[str, Any]], theme: str, start: str = "root") -> Dict[str, Any]:
    """The uikit_ios spec: visited pages (in first-visit order) with links only to pages that are drawn, the asked-for switch states, the script."""
    tree = TREES[skin]
    order: List[str] = [start]
    for t in timed:
        if not t.get("back"):
            row = tree[t["page"]]["sections"][t["sec"]]["rows"][t["row"]]
            for k in (t["page"], row.get("to")):
                if k and k in tree and k not in order:
                    order.append(k)
    pos = {k: i for i, k in enumerate(order)}
    pages = []
    for k in order:
        p = copy.deepcopy(tree[k])
        for sec in p["sections"]:
            for row in sec["rows"]:
                row.pop("alias", None)
                to = row.pop("to", None)
                if to in pos and any(not t.get("back") and t["page"] == k and tree[k]["sections"][t["sec"]]["rows"][t["row"]].get("to") == to for t in timed):
                    row["to"] = pos[to]
        pages.append(p)
    script = []
    for t in timed:
        if t.get("back"):
            script.append({"at": t["at"], "back": True})
            continue
        script.append({"at": t["at"], "page": pos[t["page"]], "sec": t["sec"], "row": t["row"]})
        row = pages[pos[t["page"]]]["sections"][t["sec"]]["rows"][t["row"]]
        if "toggle" in row and t["m"]["want"] is not None and not t["filled"] and (t.get("follow") or "to" not in tree[t["page"]]["sections"][t["sec"]]["rows"][t["row"]]):
            row["toggle"] = not t["m"]["want"]          # start opposite, so the tap lands on the state the narrator asked for
    return {"skin": skin, "theme": theme, "pages": pages, "script": script}


def _seq_from_text(text: str, a: float, b: float) -> List[W_T]:
    toks = tokens(text)
    if not toks:
        return []
    step = 0.8 * (b - a) / max(1, len(toks))   # leave the end of the stretch for the last tap
    return [(w, a + i * step, a + (i + 1) * step) for i, w in enumerate(toks)]


def parse_steps(cell: str) -> Dict[str, List[str]]:
    """'iphone: Settings > Privacy & Security > Wired Accessories = Always Ask; android: …' -> {'ios': [...], 'oneui': [...]} (the value after = is the last item)."""
    out: Dict[str, List[str]] = {}
    for part in re.split(r";|\n", cell or ""):
        if ":" not in part:
            continue
        who, path = part.split(":", 1)
        skin = "oneui" if set(tokens(who)) & (ANDROID | {"samsung"}) else "ios"
        items = [x.strip() for x in re.split(r">|›|=", path) if x.strip()]
        if items:
            out[skin] = items
    return out


_PLACES = {("home", "screen"), ("lock", "screen")}


def _not_places(seq: Sequence[Any]) -> List[Any]:
    """'your home screen' / 'the lock screen' is a place on the phone, not the settings row of that name: those words name no setting."""
    norm = [re.sub(r"[^a-z]", "", str(x[0]).lower()) for x in seq]
    drop = set()
    for i in range(1, len(seq) - 1):
        if norm[i - 1] in ("your", "the") and (norm[i], norm[i + 1]) in _PLACES:
            drop |= {i, i + 1}
    return [x for i, x in enumerate(seq) if i not in drop]


def _once(ms: List[Dict[str, Any]], skin: str) -> List[Dict[str, Any]]:
    """A switch or a check already changed in this walk is not walked back to and tapped again: naming it later is a recap
    ("if you turned off Talk to Siri earlier, also turn off ...") -- in one long take it would flip back and jump the screen."""
    tree, pages, seen, out = TREES[skin], list(TREES[skin]), set(), []
    for m in ms:
        try:
            row = tree[m["page"]]["sections"][m["sec"]]["rows"][m["row"]] if isinstance(m["page"], str) else \
                tree[pages[m["page"]]]["sections"][m["sec"]]["rows"][m["row"]]
        except (KeyError, IndexError, TypeError):
            out.append(m)
            continue
        key = (m["page"], m["sec"], m["row"])
        if ("toggle" in row or "check" in row) and key in seen:
            continue
        seen.add(key)
        out.append(m)
    return out


def plan_steps(text: str, words: Sequence[Any] = (), a: float = 0.0, b: Optional[float] = None, *, platform: Optional[str] = None,
               steps: str = "", theme: str = "light", said_until: Optional[float] = None,
               mute: Sequence[Tuple[float, float]] = ()) -> Optional[Dict[str, Any]]:
    """The settings walk for one stretch of narration (a..b seconds of the voice), or None when it names no setting.
    `words` = the voice's word times (wordcue.wtimes / voiceover._wtimes form or Whisper dicts); without them the text is spread evenly over a..b."""
    from .voiceover import _wtimes

    W = _wtimes(words) if words else []
    open_end = b is None   # no end given: the walk may run past the words for as long as its taps need
    if b is None:
        b = (W[-1][2] if W else a + max(4.0, len(tokens(text)) / 3.2)) + 1.5   # the tap on a setting named last lands after the sentence
    skin = platform or platform_of(text)
    said_until = b if said_until is None else said_until   # words said after this are not this stretch's (the tap itself may land later)
    seq = [x for x in W if a - 0.05 <= x[1] <= min(b, said_until)] or _seq_from_text(text, a, min(b, said_until))
    kept, prev, prev_kept = [], None, False
    for x in seq:   # explaining lines name settings but tap nothing -- except a name's tail running on with no pause from the line before
        hit = next(((m0, m1) for m0, m1 in mute if m0 - 0.05 <= x[1] < m1), None)
        # ("choose Duck Duck | Go." -- the line cut fell inside the name: its last word still belongs to the acting line)
        run_on = hit is not None and prev_kept and prev is not None and x[1] - hit[0] <= 0.6 and x[1] - float(prev[2]) <= 0.25
        prev_kept = hit is None or run_on
        if prev_kept:
            kept.append(x)
        prev = x
    seq = kept
    seq = _not_places(seq)
    start = app_start(text, skin)
    explicit = parse_steps(steps).get(skin) if steps else None
    if explicit:   # a written path: its items in order, each at the moment it is said (else spread over the stretch)
        idx, ms, tree = _index(skin), [], TREES[skin]
        for k, item in enumerate(explicit):
            toks = _label_toks(item)
            if toks == ("settings",):
                continue
            last = k == len(explicit) - 1 and k > 0 and "=" in steps
            found = next(((pk, si, ri) for say, pk, si, ri in idx if say == toks), None)
            if not found:
                continue
            spoken = [m for m in _mentions(seq, skin) if (m["page"], m["sec"], m["row"]) == found]
            t1 = spoken[0]["t1"] if spoken else a + (b - a) * (k + 1) / (len(explicit) + 1)
            want = None
            if last or item.lower() in ("on", "off"):
                want = False if item.lower() == "off" else True if item.lower() == "on" else None
            ms.append({"page": found[0], "sec": found[1], "row": found[2], "label": item, "t0": t1, "t1": t1, "want": want})
        tail = explicit[-1].lower() if explicit else ""
        if ms and tail in ("on", "off"):
            ms[-1]["want"] = tail == "on"
    else:
        ms = _once(_mentions(seq, skin, start), skin)
    if not ms:
        return None
    timed = _time(skin, _walk(skin, ms, start), a, b + 60.0 if open_end else b)
    if not timed:
        return None
    return _ui(skin, timed, theme, start)


_APP = re.compile(r"\bopen(?:ing)?\s+(?:up\s+)?(?:the\s+|your\s+)?([a-z][a-z ]{1,24}?)\s+app\b", re.I)
ACTION = {"tap", "open", "go", "goto", "head", "select", "choose", "click", "press", "hit", "scroll", "turn", "switch", "toggle", "uncheck",
          "check", "enable", "disable", "find", "then", "set", "pick", "swipe", "slide", "make", "flip", "into"}


def app_start(text: str, skin: str) -> str:
    """'open the Phone app' -> the app's own settings page (the walk starts there, not at Settings); else 'root'."""
    tree = TREES.get(skin, {})
    m = _APP.search(text or "")
    if not m or "apps" not in tree:
        return "root"
    name = _label_toks(m.group(1).split()[-1] if len(m.group(1).split()) > 2 else m.group(1))
    for sec in tree["apps"]["sections"]:
        for row in sec["rows"]:
            if _label_toks(row["label"]) == name and row.get("to") in tree:
                return row["to"]
    return "root"


def acts(text: str) -> bool:
    """The line tells the viewer to do something (tap, turn, scroll, select…), so a setting it names is a tap; else it only explains."""
    return bool(set(tokens(text)) & ACTION)


# ---------- the tech-help pass over a Review timeline (step 3: Spencer's split layout) ----------
RUN_PHONE = {"ios": "iPhone 17 Pro", "oneui": "Galaxy S25 Ultra", "tv": "iPhone 17 Pro", "web": "iPhone 17 Pro"}
SKIN_NAME = {"ios": "iPhone", "oneui": "Samsung", "tv": "TV", "web": "web"}     # the 3D phone beside the panel: the phone being set up
RUN_MOVES = ["hero_back", "hero", "monolith", "orbit", "flip"]            # upright moves that can sit in the right half (product.mjs SIDE_OK)
BEAT_S = 6.0                 # the 3D phone changes move every ~6 s, so the long hold is never a still screen
BRIDGE_S = 9.0               # one explaining line of up to this long between two step lines stays inside the run ("what that does is…")
MIN_RUN_S = 3.0
CARD_MAX_S = 7.0           # a clipping / comment card holds at most this long
KEEP_LAYERS = {"pt_subtitle"}   # captions run over everything


def _seal(shots: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Back to back, no holes and no overlaps: a hole (a frame with no shot shows the bare plate) goes to the shot before it,
    an overlap is cut off the earlier shot."""
    shots = sorted(shots, key=lambda x: float(x["start"]))
    for p, n in zip(shots, shots[1:]):
        if float(n["start"]) - float(p["end"]) > 1e-3 and p.get("kind") == "plate" and n.get("kind") != "plate":
            n["start"] = p["end"]            # a plate ends with the screen drawn over it: the next shot starts early instead
        elif abs(float(n["start"]) - float(p["end"])) > 1e-3:
            p["end"] = n["start"]
    return [x for x in shots if float(x["end"]) - float(x["start"]) > 1e-3]


def walk_runs(texts: Sequence[str], starts: Sequence[float], ends: Sequence[float], words: Sequence[Any] = ()) -> List[Dict[str, Any]]:
    """Stretches of the film where the narration walks through settings: consecutive step lines on one phone (an explaining line between two of
    them included), each with its settings walk planned over the whole stretch. [{"a", "b", "skin", "lines": [i, ...], "text"}]"""
    plat, flags = "ios", []
    for i, tx in enumerate(texts):
        plat = platform_of(tx, plat)
        flags.append(plat if acts(tx) and plan_steps(tx, words, starts[i], ends[i] + 3.0, platform=plat, said_until=ends[i] + 0.05) else None)   # a line ending on the setting's name taps just after it
    runs: List[Dict[str, Any]] = []
    i = 0
    while i < len(texts):
        if not flags[i]:
            i += 1
            continue
        skin, lines = flags[i], [i]
        j = i + 1
        while j < len(texts):
            if flags[j] == skin:
                lines.append(j)
                j += 1
            elif not flags[j] and j + 1 < len(texts) and flags[j + 1] == skin and ends[j] - starts[j] <= BRIDGE_S:
                lines += [j, j + 1]
                j += 2
            else:
                break
        if j < len(texts) - 1 and not flags[j] and ends[j] - starts[j] <= BRIDGE_S and not _OUTRO.search(texts[j]) \
                and platform_of(texts[j], skin) == skin:   # (never the closing line, never "that's it") the line explaining the last step keeps the screen up (and gives its tap room)
            lines.append(j)
            j += 1
        for _ in range(2):   # "Open Gmail… click the gear… See all settings" / "Open the Phone app" / "…on your computer": the screen comes up there
            o = lines[0] - 1
            if o >= 1 and not flags[o] and ends[o] - starts[o] <= BRIDGE_S and (not runs or o not in runs[-1]["lines"]) and \
                    (_OPENER.search(texts[o]) or (skin in WIDE and platform_of(texts[o], "") == skin)) and platform_of(texts[o], skin) == skin:
                lines.insert(0, o)
            else:
                break
        a, b = starts[lines[0]], ends[lines[-1]]
        if j < len(texts) and not flags[j] and _OUTRO.search(texts[j]):   # "that's it" next: the last tap gets the start of that line
            b = max(b, min(ends[j], starts[j] + OUTRO_TAIL_S))
        if b - a >= MIN_RUN_S:
            runs.append({"a": a, "b": b, "skin": skin, "lines": lines, "text": " ".join(texts[k] for k in lines)})
        i = j
    return runs


def _cut(items: List[Dict[str, Any]], a: float, b: float, keep=lambda x: False) -> List[Dict[str, Any]]:
    """Clear a..b out of a list of timed shots or layers: inside -> dropped, overlapping -> trimmed, spanning -> split in two."""
    out = []
    for x in items:
        s, e = float(x.get("start", 0)), float(x.get("end", 0))
        if keep(x) or e <= a + 1e-6 or s >= b - 1e-6:
            out.append(x)
            continue
        if s < a - 0.05:
            out.append({**x, "end": round(a, 3)})
        if e > b + 0.05:
            tail = {**copy.deepcopy(x), "start": round(b, 3)}
            if "id" in tail:
                tail["id"] = f"{tail['id']}b"
            out.append(tail)
    return out


def apply_runs(shots: List[Dict[str, Any]], layers: List[Dict[str, Any]], texts: Sequence[str], starts: Sequence[float], ends: Sequence[float],
               words: Sequence[Any] = (), *, theme: str = "light", seed: int = 0) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[str]]:
    """Replace every settings-walk stretch of a planned Review with the tech-help layout: the phone's screen as a panel on the left that walks
    the steps on the narrator's words (pt_screen), the phone itself in 3D framed on the right, changing move every ~6 s. Returns (shots, layers, notes)."""
    notes: List[str] = []
    if not words:   # no voice timings: each line's words spread over its own span (so line-level rules line up with the words)
        words = [[w, s0 + (s1 - s0) * k / max(1, len(tx.split())), s0 + (s1 - s0) * (k + 1) / max(1, len(tx.split()))]
                 for tx, s0, s1 in zip(texts, starts, ends) for k, w in enumerate(tx.split())]
    done: List[Dict[str, Any]] = []          # the walks laid out: {a, b, skin, ui} (for the roadmap and the recap)
    runs = walk_runs(texts, starts, ends, words)
    stage = bool(ends) and float(ends[-1]) >= STAGE_MIN_S
    if stage:    # a long film is one continuous take per phone, like the reference: its walks join into one screen that holds between stops
        runs = stage_runs(runs, texts, starts, ends)
        notes.append(f"tech help stage: long film ({float(ends[-1]) / 60:.1f} min), {len(runs)} continuous screen(s)")
    for n, run in enumerate(runs):
        a, b = run["a"], run["b"]
        l0 = a + 0.1
        mute = [(starts[k], ends[k]) for k in run["lines"] if not acts(texts[k])]
        ui = plan_steps(run["text"], words, l0, b, platform=run["skin"], theme=theme, mute=mute)
        if not ui:
            continue
        shots = _cut(shots, a, b)
        layers = _cut(layers, a, b, keep=lambda L: L.get("type") in KEEP_LAYERS)
        wide = run["skin"] in WIDE
        on_stage = stage and not wide
        if wide or on_stage:   # the screen (TV / web, or the phone on its stage) fills the frame: a plain plate under it (no 3D rendered unseen)
            shots.append({"id": f"th{n + 1:02d}01", "start": round(a, 3), "end": round(b, 3), "exit": "cut", "kind": "plate"})
        if on_stage:
            for st in ui.get("script", []):   # the stage starts on the cut itself (no plate showing first): tap times move with it
                st["at"] = round(float(st["at"]) + (l0 - a), 2)
            layers.append({"type": "pt_screen", "layout": "stage", "start": round(a, 3), "end": round(b, 3), "ui": ui, "x": STAGE_X,
                                   "fade_in": 0, "fade_out": 0})   # the stage hard-cuts (an engine fade shows the bare plate)
            for c0, c1, chip in path_chips(ui, l0, b - 0.05):   # one breadcrumb per trip from the main Settings page (a long take has many)
                layers.append({"type": "pt_path", "start": round(c0, 3), "end": round(c1, 3), "cx": 0.77, "y": 0.09, "minx": STAGE_X + 0.14,
                               "accent": "#0A84FF" if run["skin"] == "ios" else "#3E91FF", **chip})
            done.append({"a": a, "b": b, "skin": run["skin"], "ui": ui})
            taps = [x for x in ui["script"] if not x.get("back")]
            notes.append(f"tech help {SKIN_NAME[run['skin']]} stage {a:.1f}-{b:.1f} s: {len(taps)} taps on {len(ui['pages'])} screens")
            continue
        nb = 0 if wide else max(1, round((b - a) / BEAT_S))
        for k in range(nb):
            s0, s1 = a + (b - a) * k / nb, a + (b - a) * (k + 1) / nb
            shots.append({"id": f"th{n + 1:02d}{k + 1:02d}", "start": round(s0, 3), "end": round(s1, 3), "exit": "cut", "kind": "product", "object": "phone",
                          "phone": RUN_PHONE[run["skin"]], "move": RUN_MOVES[(seed + n + k) % len(RUN_MOVES)], "backdrop": "daylight",
                          "frame_side": "right", "frame_shift": 0.2, "seed": 211 + 7 * n + k})
        layers.append({"type": "pt_screen", "start": round(l0, 3), "end": round(b - 0.05, 3), "side": "left", "ui": ui})
        chip = None if wide else path_chip(ui)   # a TV / web screen shows its own path (breadcrumb, two columns)
        if chip:
            layers.append({"type": "pt_path", "start": round(l0, 3), "end": round(b - 0.05, 3), "cx": 0.71, "y": 0.09,
                           "accent": "#0A84FF" if run["skin"] == "ios" else "#3E91FF", **chip})

        done.append({"a": a, "b": b, "skin": run["skin"], "ui": ui})
        taps = [s for s in ui["script"] if not s.get("back")]
        notes.append(f"tech help {SKIN_NAME[run['skin']]} steps {a:.1f}-{b:.1f} s: {len(taps)} taps on {len(ui['pages'])} screens")
    in_run = {i for r in runs for i in r["lines"]}
    for i, tx in enumerate(texts):
        if i in in_run:
            continue
        card = clipping_for(tx) or comment_for(tx)
        if not card:
            continue
        a, b = starts[i], min(ends[i], starts[i] + CARD_MAX_S)
        if b - a < 1.6:
            continue
        l0 = a + 0.15
        if words:
            from .wordcue import phrase_time, wtimes
            ht = phrase_time(wtimes(words), card["highlight"], a, b) if card.get("highlight") else None
            if ht is not None:
                card["hl_at"] = round(max(0.5, ht - l0), 2)
            for h in card.get("highlights", []):   # each run sweeps on its own word ("million", then "recording")
                t = phrase_time(wtimes(words), h.pop("say", h["text"]), a, b)
                if t is not None:
                    h["at"] = round(max(0.5, t - l0), 2)
        for h in card.get("highlights", []):
            h.pop("say", None)
        shots = _cut(shots, a, b)
        layers = _cut(layers, a, b, keep=lambda L: L.get("type") in KEEP_LAYERS)
        shots.append({"id": f"tc{i + 1:02d}", "start": round(a, 3), "end": round(b, 3), "exit": "cut", "kind": "product", "object": "phone",
                      "phone": phone_for(tx, done), "move": subject_move(tx) or RUN_MOVES[(seed + i) % len(RUN_MOVES)],
                      "backdrop": "daylight", "frame_side": "right", "frame_shift": 0.2, "seed": 401 + i})
        layers.append({"type": "pt_clipping", "start": round(l0, 3), "end": round(b - 0.05, 3), "x": 0.05, "y": 0.52, "w": 0.42, **card})
        notes.append(f"tech help {'comment' if card.get('kind') == 'comment' else 'news clipping'} on line {i + 1}: {card['headline'][:50]}")
    shots, layers, more = hook_and_outro(shots, layers, texts, starts, ends, words, done, seed=seed)
    notes += more
    shots, layers, more = on_topic(shots, layers, words)
    notes += more
    shots, layers, more = match_lines(shots, layers, texts, starts, ends, words, done, stage=stage, theme=theme, seed=seed)
    notes += more
    if stage:
        layers, more = stage_cards(layers, texts, starts, ends, words)
        notes += more
    from .host import _tidy
    shots = _seal(_tidy(shots))              # the slivers the cuts leave go to their neighbour; no frame without a shot
    shots, more = split_screens(shots)
    notes += more
    notes += balance_pass(shots, layers, seed=seed)
    return shots, layers, notes


SCREEN_BEAT_S = 3.6        # a 3D screen shot (the hook's problem screen) longer than SCREEN_SPLIT_S is cut into beats of about this long
SCREEN_SPLIT_S = 4.6
SCREEN_CAMS = [            # product.mjs "demo" cameras, each a new angle on the same stack of cards (pitch, yaw, distance, aim)
    {"p0": 0.12, "p1": 0.02, "y0": -0.55, "y1": 0.06, "z0": 5.0, "z1": 3.2, "ay0": 0.0, "ay1": 0.0},
    {"p0": -0.18, "p1": -0.06, "y0": 0.5, "y1": 0.22, "z0": 3.4, "z1": 2.7, "ay0": 0.25, "ay1": 0.18},
    {"p0": 0.3, "p1": 0.16, "y0": -0.2, "y1": -0.42, "z0": 2.6, "z1": 3.3, "ay0": -0.2, "ay1": -0.05},
    {"p0": 0.0, "p1": 0.05, "y0": 0.18, "y1": -0.18, "z0": 2.4, "z1": 2.2, "ay0": 0.35, "ay1": 0.3},
]


def split_screens(shots: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[str]]:
    """No 3D screen shot holds for long (owner, 2026-12-09: "5 to 18 s is a single clip slowly moving"): a problem screen longer than
    SCREEN_SPLIT_S becomes ~SCREEN_BEAT_S beats, each from a new camera angle; its cards stay out and its interface carries on
    (t_offset / ui.t0), so it reads as one live screen cut by a camera operator, never a restart."""
    out, notes = [], []
    for s in shots:
        a, b = float(s["start"]), float(s["end"])
        if s.get("kind") != "product" or not (s.get("screen") or {}).get("ui") or s.get("move") != "demo" or b - a <= SCREEN_SPLIT_S:
            out.append(s)
            continue
        n = max(2, round((b - a) / SCREEN_BEAT_S))
        for k in range(n):
            s0, s1 = a + (b - a) * k / n, a + (b - a) * (k + 1) / n
            beat = copy.deepcopy(s)
            beat.update(id=f"{s.get('id', 'sc')}_{k + 1}", start=round(s0, 3), end=round(s1, 3), cam=dict(SCREEN_CAMS[k % len(SCREEN_CAMS)]))
            if k:
                off = round(s0 - a, 3)
                beat["t_offset"] = off
                beat["screen"]["ui"]["t0"] = -off
            out.append(beat)
        notes.append(f"tech help: a {b - a:.1f} s screen shot cut into {n} camera beats")
    return out, notes


STAGE_MIN_S = 150.0       # a film this long is a stage film: the whole phone centred on a backdrop, one continuous take per phone (reference L4)
STAGE_X = 0.4             # the phone's centre on the stage (frame width): room for the path chip on the right, a presenter bubble bottom left
REVIEW_TITLES = ("pt_caption", "pt_words")   # Review's one-word cards ("Display", "Design", "Make It Yours"): kept only when the narrator says them


STAGE_TAIL_S = 25.0       # a take runs on through the explaining lines after its last tap, at most this long


def stage_runs(runs: List[Dict[str, Any]], texts: Sequence[str], starts: Sequence[float] = (), ends: Sequence[float] = ()) -> List[Dict[str, Any]]:
    """Consecutive walks on the same phone joined into one continuous take (every line between them inside it, so the screen holds on the
    page being talked about instead of cutting away), each take running on through the explaining lines after its last tap until the
    narration turns to another phone, the outro or the next take. TV / web walks stay as they are; a change of phone starts a new take."""
    out: List[Dict[str, Any]] = []
    for r in runs:
        p = out[-1] if out else None
        if p and p["skin"] == r["skin"] and r["skin"] not in WIDE:
            lines = list(range(p["lines"][0], r["lines"][-1] + 1))
            out[-1] = {**p, "b": r["b"], "lines": lines, "text": " ".join(texts[k] for k in lines)}
        else:
            out.append(dict(r))
    if starts and ends:
        for n, r in enumerate(out):
            if r["skin"] in WIDE:
                continue
            nxt = out[n + 1]["lines"][0] if n + 1 < len(out) else len(texts)
            k, last = r["lines"][-1] + 1, r["lines"][-1]
            while k < nxt and float(ends[k]) - float(r["b"]) <= STAGE_TAIL_S and platform_of(texts[k], r["skin"]) == r["skin"] \
                    and not _OUTRO.search(texts[k]) and not re.search(r"\b(?:last thing|the last|finally)\b", texts[k], re.I):
                last, k = k, k + 1
            if last > r["lines"][-1]:
                lines = list(range(r["lines"][0], last + 1))
                out[n] = {**r, "b": float(ends[last]), "lines": lines, "text": " ".join(texts[i] for i in lines)}
    return out


def on_topic(shots: List[Dict[str, Any]], layers: List[Dict[str, Any]], words: Sequence[Any]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[str]]:
    """A tech-help film shows only what it talks about: Review's colour line-up (three phone backs on a shelf) becomes the phone itself, and
    Review's one-word cards stay only where the narrator says their words."""
    notes: List[str] = []
    swapped = 0
    for k, sh in enumerate(shots):
        if sh.get("kind") == "product" and sh.get("object") == "lineup":
            sh.update(object="phone", move=RUN_MOVES[k % len(RUN_MOVES)])
            sh.pop("lineup", None)
            swapped += 1
    if swapped:
        notes.append(f"tech help: {swapped} colour line-up shot(s) turned into the phone")
    said = [(re.sub(r"[^a-z0-9]", "", str(w[0]).lower()), float(w[1])) for w in words] if words else []
    kept, dropped = [], []
    for L in layers:
        if L.get("type") in REVIEW_TITLES and said and "start" in L:
            a0, b0 = float(L["start"]) - 1.0, float(L.get("end", L["start"])) + 1.0
            want = {re.sub(r"[^a-z0-9]", "", w.lower()) for w in str(L.get("text", "")).split()} - {"", "the", "a", "and", "of", "to", "it", "your", "you"}
            heard = {w for w, t in said if a0 <= t <= b0}
            if want and not want <= heard:
                dropped.append(str(L.get("text", "")))
                continue
        kept.append(L)
    if dropped:
        notes.append(f"tech help: dropped card(s) the narration doesn't say: {', '.join(dropped)}")
    return shots, kept, notes


# ---------- every second matches its words: the stretches no walk, card or list covers get a picture built from the line itself ----------
MIN_BEAT_S = 0.9
_LEADIN = re.compile(r"\b(?:let'?s (?:take a look|get started|start|dive in|go|do (?:it|this))|here'?s how|first,? (?:open|go|head)|open (?:up )?(?:your )?settings)\b", re.I)
_CALM = re.compile(r"\bnot\b[^.?!]{0,30}\b(?:scary|creepy|worry|worried|paranoid|bad|evil|sinister)\b", re.I)
CUES = [   # (phrase, picture) -- read over the words of a stretch; each lands on its first word
    (re.compile(r"\b(?:colou?red|orange|green|little|tiny) (?:dot|light)s?\b|\bindicators?\b|\bin use\b|\bstarts? recording\b", re.I), "dot"),
    (re.compile(r"\bwhat (?:it|they|that) (?:does|do) with\b|\bwhat happens to\b|\bwhere (?:it|that|they|those) goes?\b|\bhistory\b|\brecordings\b|\bstored\b|\bkeeps?\b[^.?!]{0,12}\b(?:audio|voice|recordings)\b", re.I), "history"),
    (re.compile(r"\bhow to (?:control|stop|turn (?:it|them|that|this) off|switch (?:it|them) off|change|fix|block|limit)\b|\bcontrol (?:it|them|that)\b|\bturn (?:it|them) off\b", re.I), "control"),
]
_HISTORY_ROW = re.compile(r"history|recordings|activity", re.I)


def _covered(shots, layers, words) -> List[Tuple[float, float]]:
    """Spans that already show what is said: screens, cards, lists, problem screens, and 3D close-ups of the thing the words name."""
    out = [(float(L["start"]) - 0.15, float(L["end"]) + 0.1) for L in layers
           if L.get("type") in ("pt_screen", "pt_clipping", "pt_list", "pt_card") and "start" in L and "end" in L]
    for s in shots:
        a, b = float(s["start"]), float(s["end"])
        said = " ".join(str(w[0]) for w in words if a <= float(w[1]) < b)
        named = subject_move(said) == s.get("move") and not any(rx.search(said) for rx, _ in CUES)   # (a cue said there wins over a close-up)
        if s.get("kind") != "product" or (s.get("screen") or {}).get("ui") or s.get("match") or (s.get("move") in SUBJECT_MOVES and named):   # (only Review's 3D shots are suspect: a plate is the presenter / own recording)
            out.append((a, b))
    return out


def _gaps(shots, covered) -> List[Tuple[float, float]]:
    if not shots:
        return []
    t0, t1 = min(float(s["start"]) for s in shots), max(float(s["end"]) for s in shots)
    out, t = [], t0
    for a, b in sorted(covered):
        if a > t + 0.3:
            out.append((t, min(a, t1)))
        t = max(t, b)
    if t1 > t + 0.3:
        out.append((t, t1))
    return [(a, b) for a, b in out if b - a >= 0.3]


def _find_row(tree: Dict[str, Any], pages: Sequence[str], rx) -> Optional[Tuple[str, int, int]]:
    for pk in list(pages) + [k for k in tree if k not in pages]:
        for si, sec in enumerate(tree[pk]["sections"]):
            for ri, row in enumerate(sec["rows"]):
                if rx.search(row["label"]):
                    return pk, si, ri
    return None


def _first_change(run: Dict[str, Any]) -> Optional[Tuple[Dict[str, Any], int, int, bool]]:
    """The first switch a walk turns, on its page, with the state it ends on."""
    ui = run["ui"]
    for st in ui.get("script", []):
        if st.get("back"):
            continue
        row = ui["pages"][st["page"]]["sections"][st["sec"]]["rows"][st["row"]]
        if "toggle" in row:
            flips = sum(1 for q in ui["script"] if not q.get("back") and (q["page"], q["sec"], q["row"]) == (st["page"], st["sec"], st["row"]))
            return ui["pages"][st["page"]], st["sec"], st["row"], bool(row["toggle"]) ^ (flips % 2 == 1)
    return None


def _page_ui(skin: str, page: Dict[str, Any], sec: int, row: int, at: float, theme: str, final: Optional[bool] = None) -> Dict[str, Any]:
    """One settings page held on screen, the red ring on one row at `at` (its switch flips to `final` when given). No navigation."""
    p = copy.deepcopy(page)
    for sc in p["sections"]:
        for r in sc["rows"]:
            r.pop("to", None)
            r.pop("alias", None)
    if final is not None and "toggle" in p["sections"][sec]["rows"][row]:
        p["sections"][sec]["rows"][row]["toggle"] = not final
    return {"skin": skin, "theme": theme, "pages": [p], "script": [{"at": round(max(0.4, at), 2), "page": 0, "sec": sec, "row": row}]}


def _timed_toks(words, a: float, b: float) -> List[Tuple[str, float]]:
    return [(re.sub(r"[^a-z0-9']", "", str(w[0]).lower()), float(w[1])) for w in words if a - 0.05 <= float(w[1]) < b]


def _cues(toks: List[Tuple[str, float]], texts, starts, ends, a: float, b: float) -> List[Tuple[float, str, str]]:
    """(time, picture, line text) for every cue said in a..b: phrase cues, then the problem a word names (listening, tracking...)."""
    out: List[Tuple[float, str, str]] = []
    line_of = lambda t: next((texts[i] for i in range(len(texts)) if starts[i] - 0.05 <= t < ends[i] + 0.05), "")   # noqa: E731
    joined, pos = "", []
    for k, (w, _t) in enumerate(toks):
        pos.append(len(joined))
        joined += w + " "
    at = lambda c: toks[max(k for k, p0 in enumerate(pos) if p0 <= c)][1]   # noqa: E731
    for rx, pic in CUES:
        for m in rx.finditer(joined):
            out.append((at(m.start()), pic, line_of(at(m.start()))))
    for w, t in toks:
        kind = problem_of(w)
        if kind:
            out.append((t, "problem:" + kind, line_of(t)))
    return sorted(out)


def match_lines(shots, layers, texts, starts, ends, words, done, *, stage: bool = False, theme: str = "light", seed: int = 0):
    """No second of a Tech Help film shows something the narrator isn't talking about. Every stretch that no walk, card, list or problem
    screen covers gets a picture built from its own words, beat by beat on the words: the dot ("a little colored dot") -> the mic-in-use
    card; "what it does with that" -> the History row on its page; "how to control it" -> the walk's first switch flipping; a problem word
    -> its lock-screen screen. A lead-in line ("So let's take a look", "if you have a Samsung Galaxy…") opens the next take early instead;
    a stretch with no cue holds the screen before it. Returns (shots, layers, notes)."""
    notes: List[str] = []
    if not texts or not words:
        return shots, layers, notes
    from .voiceover import _wtimes
    W = [(w, s0, s1) for w, s0, s1 in _wtimes(words)]
    first_skin = done[0]["skin"] if done else "ios"
    gaps = _gaps(shots, _covered(shots, layers, W))
    filled = 0
    for g0, g1 in gaps:
        # 1) lead-ins at the end of the stretch belong to the take after it: that take starts on the line
        nxt = [L for L in layers if L.get("type") == "pt_screen" and abs(float(L["start"]) - g1) < 0.4]
        if nxt:
            run = next((r for r in done if abs(r["a"] - g1) < 0.4), None)
            say = PLATFORM_SAY.get(run["skin"], ()) if run else ()
            k = max((i for i in range(len(texts)) if starts[i] < g1 - 0.05), default=None, key=lambda i: starts[i])
            new0 = g1
            while k is not None and k >= 0 and starts[k] >= g0 - 0.3 and (_LEADIN.search(texts[k]) or (set(tokens(texts[k])) & set(say))) \
                    and not any(rx.search(texts[k]) for rx, _ in CUES):
                new0, k = starts[k], k - 1
            if new0 < g1 - 0.2:
                head = next((s for s in shots if abs(float(s["start"]) - g1) < 0.4 and s.get("kind") in ("plate", "product") and str(s.get("id", "")).startswith("th")), None)
                t_open = float(head["start"]) if head is not None else max(float(L["start"]) for L in nxt)
                for L in nxt:   # the take starts exactly on the lead-in's first word: shot and screen together, no plate showing first
                    d = float(L["start"]) - new0
                    L["start"] = round(new0, 3)
                    for st in L["ui"].get("script", []):
                        st["at"] = round(float(st["at"]) + d, 2)
                shots = _cut(shots, new0, max(g1, t_open))   # up to where the take really opened (no sliver left between)
                if head is not None:
                    head["start"] = round(new0, 3)
                notes.append(f"tech help match: {new0:.1f}-{g1:.1f} s lead-in opens the next screen early")
                g1 = new0
        if g1 - g0 < 0.3:
            continue
        # 2) beats from the words
        toks = _timed_toks(W, g0, g1)
        beats = []
        for t, pic, line in _cues(toks, texts, starts, ends, g0, g1):
            if beats and beats[-1][1] == pic:
                continue
            if pic == "problem:listening" and beats and beats[-1][1] == "dot":
                continue                                        # the dot already shows the listening
            if pic == "dot" and beats and beats[-1][1] == "problem:listening":
                beats[-1] = (beats[-1][0], "dot", beats[-1][2], beats[-1][3])
                continue
            beats.append((t, pic, line, bool(_CALM.search(line))))
        kept = []
        for b in beats:   # a beat too short to read merges into the one before it (the first beat starts with the stretch)
            if kept and b[0] - (g0 if len(kept) == 1 else kept[-1][0]) < MIN_BEAT_S:
                continue
            if b[0] > g1 - MIN_BEAT_S and kept:
                continue
            kept.append(b)
        if not kept:   # nothing to show of its own: the screen before it holds (else the screen after it starts early)
            prev = [L for L in layers if L.get("type") == "pt_screen" and abs(float(L["end"]) - g0) < 0.5]
            prev_sh = [s for s in shots if abs(float(s["end"]) - g0) < 0.05 and ((s.get("screen") or {}).get("ui") or s.get("kind") == "plate" or s.get("match"))]
            if prev or prev_sh:
                shots = _cut(shots, g0, g1)
                for L in prev:
                    L["end"] = round(g1 - 0.05, 3)
                for s in prev_sh:
                    s["end"] = round(g1, 3)
                notes.append(f"tech help match: {g0:.1f}-{g1:.1f} s holds the screen before it")
                continue
            topic = problem_of(" ".join(texts)) or "listening"
            kept = [(g0, "problem:" + topic, "", False)]
        shots = _cut(shots, g0, g1)
        layers = _cut(layers, g0, g1, keep=lambda L: L.get("type") in KEEP_LAYERS or L.get("type") == "pt_screen")
        edges = [g0] + [b[0] for b in kept[1:]] + [g1]
        for n, (t, pic, line, calm) in enumerate(kept):
            a, b = edges[n], edges[n + 1]
            sid = f"tm{int(a * 10):05d}"
            phone = phone_for(line, done)
            ui = None
            if pic in ("history", "control") and done:
                run = done[0]
                if pic == "control":
                    fc = _first_change(run)
                    if fc:
                        page, si, ri, final = fc
                        ui = _page_ui(run["skin"], page, si, ri, t - a + 0.2, run["ui"].get("theme", theme), final=final)
                else:
                    tree = TREES[run["skin"]]
                    walked = [pk for pk in tree if any(tree[pk]["title"] == p.get("title") for p in run["ui"]["pages"])]
                    hit = _find_row(tree, walked, _HISTORY_ROW)
                    if hit:
                        ui = _page_ui(run["skin"], tree[hit[0]], hit[1], hit[2], t - a + 0.2, run["ui"].get("theme", theme))
                if ui is None:
                    pic = "dot"
            if ui is not None:
                skin = ui["skin"]
                if stage:
                    shots.append({"id": sid, "start": round(a, 3), "end": round(b, 3), "exit": "cut", "kind": "plate", "match": pic})
                    layers.append({"type": "pt_screen", "layout": "stage", "start": round(a, 3), "end": round(b, 3), "ui": ui, "x": STAGE_X,
                                   "fade_in": 0, "fade_out": 0})   # the stage hard-cuts (an engine fade shows the bare plate)
                else:
                    shots.append({"id": sid, "start": round(a, 3), "end": round(b, 3), "exit": "cut", "kind": "product", "object": "phone",
                                  "phone": RUN_PHONE[skin], "move": RUN_MOVES[(seed + n) % len(RUN_MOVES)], "backdrop": "daylight",
                                  "frame_side": "right", "frame_shift": 0.2, "seed": 601 + n, "match": pic})
                    layers.append({"type": "pt_screen", "start": round(a, 3), "end": round(b - 0.05, 3), "side": "left", "ui": ui})
            else:
                kind = pic.split(":", 1)[1] if pic.startswith("problem:") else "listening"
                sh = problem_shot(kind, line or "dot", a, b, phone, sid, calm=calm or pic == "dot")
                sh["match"] = pic
                shots.append(sh)
            filled += 1
        notes.append(f"tech help match: {g0:.1f}-{g1:.1f} s -> " + ", ".join(f"{b[1]}@{b[0]:.1f}" for b in kept))
    left = _gaps(shots, _covered(shots, layers, W))
    notes.append(f"tech help match: {filled} beat(s) built; unmatched left: " + (", ".join(f"{a:.1f}-{b:.1f}" for a, b in left) or "none"))
    return shots, layers, notes


# ---------- the style's graphics on the stage: the empty right half explains what the narrator explains ----------
CARD_X, CARD_W, CARD_Y, CARD_H = 0.575, 0.355, 0.47, 0.5     # right of the stage phone, under the path chip, above the captions
CARD_MIN_LINE_S = 2.2
CARD_GAP_S = 1.2
_RISK = {"record", "records", "recorded", "recording", "send", "sends", "sent", "store", "stores", "stored", "share", "shares", "shared", "upload",
         "uploads", "uploaded", "server", "servers", "collect", "collects", "save", "saves", "saved", "keeps", "kept", "analyze", "analyzes", "listens",
         "listening", "track", "tracks", "tracking", "hears", "hear", "transcribe", "transcribes", "reviewed", "review", "contractors",
         "typed", "follow", "follows", "following", "profile", "cookies", "location", "ads", "searches", "remember", "remembers"}
_WHAT = re.compile(r"\b(?:lets? (?:you|it|apps?)|allows?|this is the (?:setting|one|switch|page|feature)|what (?:this|that|it) does|(?:this|that) means|the idea is|is (?:basically|just) a)\b", re.I)
_IFYOU = re.compile(r"\bif you (?:use|need|rely|want|like|don'?t (?:use|need))\b", re.I)
_STRONG = ("record", "send", "sent", "store", "upload", "listen", "track", "review", "contractor", "server", "transcrib", "hear", "collect")
_NUMBER = re.compile(r"\b(?:\d[\d,.]*%?|(?:one|two|three|four|five|six|seven|eight|nine|ten|twelve|fifteen|twenty|thirty|hundred|thousand|million)\s+"
                     r"(?:seconds?|minutes?|hours?|days?|weeks?|months?|years?|times|apps?|percent|people))\b", re.I)
_CLAUSE = re.compile(r"\s*(?:[,;:—]|\bbut\b|\band then\b)\s*", re.I)


def _card_kind(text: str) -> Optional[Tuple[str, str]]:
    """(kicker, the word to light) for an explaining line that has something to show, else None."""
    toks = tokens(text)
    if _SOURCE.search(text):
        return "REPORTED", _key_word(toks)
    num = _NUMBER.search(text)
    if num:
        return "BY THE NUMBERS", num.group(0)
    risk = _key_word(toks)
    if risk:
        return "WHAT IT DOES", risk
    if _WHAT.search(text):
        return "WHAT THIS DOES", ""
    if _IFYOU.search(text):
        return "KEEP IT ON IF", ""
    if len(toks) >= 8 and not acts(text) and not text.strip().endswith("?"):   # any other explaining line: the point, in writing (owner: no still screens)
        return "GOOD TO KNOW", ""
    return None


def _key_word(toks: Sequence[str]) -> str:
    """The word that carries the risk: what is done with your voice ("sent", "recording") before softer ones ("keeps", "saves")."""
    toks = list(toks)
    for k in range(len(toks) - 1):
        if toks[k] == "always" and toks[k + 1] in ("on", "listening", "recording"):
            return f"always {toks[k + 1]}"
    risky = [w for k, w in enumerate(toks) if w in _RISK and "not" not in toks[max(0, k - 2):k] and "never" not in toks[max(0, k - 2):k]]
    return next((w for w in risky if w.startswith(_STRONG)), risky[0] if risky else "")


def _clause(text: str, key: str, n: int = 22) -> str:
    """The part of a line that carries its point: the clause with the lit word (or the whole line when short), at most n words."""
    words = text.split()
    if len(words) <= n:
        return text.strip()
    parts = [p for p in _CLAUSE.split(text) if p and len(p.split()) >= 3]
    pick = next((p for p in parts if key and key.lower() in p.lower()), parts[0] if parts else text)
    return " ".join(pick.split()[:n]).strip(" ,.;")


_PUNCH = re.compile(r"\b(?:isn'?t that|that'?s (?:it|the (?:one|thing|problem))|nothing (?:breaks|changes)|this (?:is|one is) (?:interesting|important|the one)|"
                    r"here'?s the (?:thing|catch|problem)|most people|no idea|never|everything|always|right now)\b", re.I)


def _bigtype_lines(text: str) -> Optional[List[str]]:
    """A short punchy line as 2-3 lines of big type ("Isn't that weird?" -> ["Isn't that", "weird?"]), else None: at most 7 words, a question,
    an exclamation, a punch phrase, or what happens to your data ("It says it sends Apple the searches"); at most 9 words; never a step ("tap", "go back", "scroll")."""
    ws = text.strip().split()
    if not 2 <= len(ws) <= 9 or acts(text) or _LEADIN.search(text):
        return None
    risky = any(t in _RISK for t in tokens(text))
    if not (text.strip().endswith(("?", "!")) or _PUNCH.search(text) or risky):
        return None
    ws[-1] = ws[-1].rstrip(".,;")
    n = 1 if len(ws) <= 2 else 2 if len(ws) <= 5 else 3
    per = -(-len(ws) // n)
    return [" ".join(ws[k:k + per]) for k in range(0, len(ws), per)]


def stage_cards(layers, texts, starts, ends, words):
    """The style's own graphics on a stage take, each from what its line says (Review's cards live in 3D shots, which a stage film has none of):
    - an explainer card (pt_evidence, side) on an explaining line, its words building on the voice, the key word lit: a report, a number,
      what a setting does / what the phone does with your voice, "if you rely on…";
    - the section tag (pt_tag) bottom left: which part of Settings the take is in ("Accessibility 3/5"), from the walk's own taps.
    A line with a tap in it gets no card (the eye is on the red ring). Returns (layers, notes)."""
    from .voiceover import _wtimes
    notes: List[str] = []
    W = _wtimes(words) if words else []
    takes = [L for L in layers if L.get("type") == "pt_screen" and L.get("layout") == "stage" and float(L["end"]) - float(L["start"]) > 20]
    out = list(layers)
    cards = tags = bigs = 0
    for L in takes:
        a, b, ui = float(L["start"]), float(L["end"]), L["ui"]
        taps = [a + float(st["at"]) for st in ui.get("script", []) if not st.get("back")]
        # the section tag: every tap on the main Settings page opens a section, which lasts until the next one
        root = ui["pages"][0].get("title") == "Settings"
        secs = [(a + float(st["at"]), ui["pages"][0]["sections"][st["sec"]]["rows"][st["row"]]["label"]) for st in ui.get("script", [])
                if root and not st.get("back") and st["page"] == 0]
        secs = [x for k, x in enumerate(secs) if not k or x[1] != secs[k - 1][1]]
        names = list(dict.fromkeys(n for _t, n in secs))          # a section visited again keeps its number
        for k, (t0, name) in enumerate(secs):
            t1 = secs[k + 1][0] if k + 1 < len(secs) else b
            if t1 - t0 >= 3.0:
                out.append({"type": "pt_tag", "text": name, "index": names.index(name) + 1, "total": len(names), "start": round(t0, 3), "end": round(t1, 3),
                            "top": True})   # (bottom left is the presenter's square)
                tags += 1
        free = a + 1.0
        for i, tx in enumerate(texts):
            s0, s1 = starts[i], ends[i]
            if s0 < free or s1 > b - 0.5 or s1 - s0 < (0.5 if _bigtype_lines(tx) else CARD_MIN_LINE_S) or _LEADIN.search(tx):
                continue
            if any(s0 - 0.3 <= t <= s1 + 0.2 for t in taps):
                continue
            big = _bigtype_lines(tx)
            if big:   # a short punchy line ("Isn't that weird?", "Nothing breaks.") slams in as big type beside the phone, a line per beat
                span = [(re.sub(r"[^a-z0-9']", "", str(w).lower()), t) for w, t, _e in W if s0 - 0.05 <= t < s1 + 0.05]
                c0, c1 = max(s0 - 0.1, free), min(s1 + 0.9, b - 0.3)
                ats, j = [], 0
                for ln in big:
                    first = re.sub(r"[^a-z0-9']", "", ln.split()[0].lower())
                    hit = next((t for w, t in span[j:] if w == first), None)
                    ats.append(round(max(0.0, (hit if hit is not None else c0 + 0.3 * len(ats)) - c0 - 0.05), 2))
                    j = next((k + 1 for k, (w, t) in enumerate(span) if hit is not None and t == hit), j)
                if c1 - c0 >= 1.2:
                    out.append({"type": "pt_bigtype", "lines": big, "x": 0.765, "maxw": 0.36, "y": 0.42, "px": 150, "start": round(c0, 3), "end": round(c1, 3),
                                "at": ats, "hl": len(big) - 1, "accent": "#FFD60A", "fade_in": 0, "fade_out": 0.2})
                    bigs += 1
                    free = c1 + 0.6
                continue
            kind = _card_kind(tx)
            if not kind:
                continue
            kicker, key = kind
            text = _clause(tx, key)
            ctoks = [re.sub(r"[^a-z0-9']", "", w.lower()) for w in text.split()]
            span = [(re.sub(r"[^a-z0-9']", "", str(w).lower()), t) for w, t, _e in W if s0 - 0.05 <= t < s1 + 0.05]
            times, j = [], 0
            for w, t in span:                         # the clause's words on the voice, in order
                if j < len(ctoks) and w == ctoks[j]:
                    times.append(round(t, 3))
                    j += 1
                elif times and j < len(ctoks):
                    times, j = ([round(t, 3)], 1) if w == ctoks[0] else ([], 0)
            if not text or len(ctoks) > 26:
                continue
            if len(times) < len(ctoks):
                times = [round(s0 + (s1 - s0) * k / max(1, len(ctoks)), 3) for k in range(len(ctoks))]
            c0 = max(s0 - 0.2, times[0] - 0.35)
            c1 = min(s1 + 0.8, c0 + CARD_MAX_S, b - 0.3)
            out.append({"type": "pt_evidence", "start": round(c0, 3), "end": round(c1, 3), "kicker": kicker, "accent": "#7fc4ff",
                        "x": CARD_X, "w": CARD_W, "y": CARD_Y, "h": CARD_H, "px": 58,
                        "beats": [{"text": text, "from": times[0], "to": round(c1, 3), "times": times, "hl": key}]})
            cards += 1
            free = c1 + CARD_GAP_S
    if takes:
        notes.append(f"tech help stage graphics: {cards} explainer card(s), {bigs} big-type line(s), {tags} section tag(s)")
    return out, notes


# ---------- step 6: the hook and the outro (Spencer's script grammar), and a balance pass ----------
HOOK_MAX_LONG_S = 45.0    # a long (stage) film's hook: up to its first walk, at most this long
HOOK_MAX_S = 15.0         # the hook: everything before the first walk, at most this long
HOOK_BEAT_S = 3.0         # Review's quick 2-4 s rotation lives in the hook only: a longer 3D shot there is cut into ~3 s beats
HOOK_SPLIT_S = 4.2
PLATFORM_LABEL = {"ios": "iPhone", "oneui": "Samsung Galaxy", "tv": "Smart TV", "web": "Computer"}
PLATFORM_SAY = {"ios": ("iphone", "ios", "apple"), "oneui": ("samsung", "galaxy", "android"), "tv": ("tv", "television"),
                "web": ("computer", "gmail", "browser", "laptop")}
_ROADMAP = re.compile(r"\b(?:we'?ll|we will|i'?ll|i will|let'?s|we'?re going to|i'?m going to)\b[^.?!]*\b(?:look|cover|go|show|walk|start|do|fix|change)\b"
                      r"|\bfirst\b[^.?!]*\bthen\b|\b(?:both|each)\b[^.?!]*\b(?:phones?|iphone|android)\b", re.I)
_RECAP = re.compile(r"^\s*(?:so|now|and that'?s|that'?s (?:it|all)|once|with (?:those|these|that)|to (?:recap|sum up))\b|\b(?:recap|in short|quick recap)\b", re.I)
_OUTRO = re.compile(r"\b(?:that'?s (?:it|all)|to recap|quick recap|in short|now you'?re (?:safe|done|protected|set)|you'?re (?:all )?(?:set|done))\b", re.I)
RECAP_MIN_S, RECAP_MAX_S = 3.5, 8.0
_OPENER = re.compile(r"\b(?:open|launch|go to|head to|click|tap|pull up)\b[^.?!]*\b(?:settings|gear|app|browser|menu|three dots)\b", re.I)
OUTRO_TAIL_S = 1.5
LEFT_LIST = {"x": 0.05, "w": 0.44, "side": "left"}    # a list beside the 3D phone / presenter (host.LEFT_CARDS)


def run_results(ui: Dict[str, Any]) -> List[str]:
    """Every switch or choice a walk changed, in order: ['Screen Unknown Callers: Silence', 'Caller ID and spam protection: ON']. Rows only
    opened or looked at ('Call Blocking & Identification') are not changes."""
    taps = [s for s in ui.get("script", []) if not s.get("back")]
    seen: Dict[Tuple[int, int, int], int] = {}
    for st in taps:
        key = (st["page"], st["sec"], st["row"])
        seen[key] = seen.get(key, 0) + 1
    out, done = [], set()
    for st in taps:
        key = (st["page"], st["sec"], st["row"])
        page = ui["pages"][st["page"]]
        sec = page["sections"][st["sec"]]
        row = sec["rows"][st["row"]]
        if "toggle" in row and key not in done:
            out.append(f"{row['label']}: {'ON' if bool(row['toggle']) ^ (seen[key] % 2 == 1) else 'OFF'}")
        elif "check" in row:   # a choice is named by its page ("Wired Accessories"), or by its section on a page of several
            name = page.get("title", "") if len(page["sections"]) == 1 or not sec.get("header") else sec["header"]
            out = [x for x in out if not x.startswith(f"{name}: ")]
            out.append(f"{name}: {row['label']}".strip(": "))
        done.add(key)
    return out


def run_result(ui: Dict[str, Any]) -> Optional[str]:
    """What a walk changed, in a few words: 'Auto Blocker: ON', 'Wired Accessories: Always Ask', else the last row tapped."""
    taps = [s for s in ui.get("script", []) if not s.get("back")]
    if not taps:
        return None
    st = taps[-1]
    page = ui["pages"][st["page"]]
    row = page["sections"][st["sec"]]["rows"][st["row"]]
    if "toggle" in row:
        flips = sum(1 for q in taps if (q["page"], q["sec"], q["row"]) == (st["page"], st["sec"], st["row"]))
        return f"{row['label']}: {'ON' if bool(row['toggle']) ^ (flips % 2 == 1) else 'OFF'}"
    if "check" in row:
        return f"{page.get('title', '')}: {row['label']}".strip(": ")
    return row["label"]


def _said_at(words: Sequence[Any], phrases: Sequence[str], a: float, b: float) -> Optional[float]:
    if not words:
        return None
    from .wordcue import phrase_time, wtimes
    W = wtimes(words)
    hits = [t for t in (phrase_time(W, ph, a, b) for ph in phrases) if t is not None]
    return min(hits) if hits else None


def _left_list(shots, layers, a, b, layer, phone, move, sid):
    shots = _cut(shots, a, b)
    layers = _cut(layers, a, b, keep=lambda L: L.get("type") in KEEP_LAYERS)
    shots.append({"id": sid, "start": round(a, 3), "end": round(b, 3), "exit": "cut", "kind": "product", "object": "phone", "phone": phone,
                  "move": move, "backdrop": "gradient", "frame_side": "right", "frame_shift": 0.2, "seed": 501 + len(shots)})   # dark: the list's grey title must read
    layers.append(layer)
    return shots, layers


def _walk_sections(runs: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The parts of Settings the walks go into, in order: each tap on the main Settings page ("Search", "Privacy & Security"); through "Apps",
    the app opened ("Safari"). Each is said by its name or its first word ("privacy")."""
    out: List[Dict[str, Any]] = []
    for r in runs:
        ui, script = r["ui"], [st for st in r["ui"].get("script", []) if not st.get("back")]
        for k, st in enumerate(script):
            page = ui["pages"][st["page"]]
            if page.get("title") != "Settings":
                continue
            label = page["sections"][st["sec"]]["rows"][st["row"]]["label"]
            if label == "Apps" and k + 1 < len(script):
                nxt = script[k + 1]
                label = ui["pages"][nxt["page"]]["sections"][nxt["sec"]]["rows"][nxt["row"]]["label"]
            if label in [x["text"] for x in out]:
                continue
            first = label.split()[0].lower()
            out.append({"text": label, "say": tuple(dict.fromkeys((label.lower().replace("&", "and"), first)))})
    return out


def hook_and_outro(shots: List[Dict[str, Any]], layers: List[Dict[str, Any]], texts: Sequence[str], starts: Sequence[float],
                   ends: Sequence[float], words: Sequence[Any], runs: Sequence[Dict[str, Any]], *, seed: int = 0):
    """Hook: a roadmap of the walks ahead on the line that promises them ("we'll look at iPhone and Android"), and Review's quick 3D
    rotation. Outro: a checklist of what every walk changed on the recap line. Both sit in the left half, the phone / presenter on the right.
    Returns (shots, layers, notes)."""
    notes: List[str] = []
    if not texts:
        return shots, layers, notes
    in_run = lambda i: any(r["a"] - 0.05 <= starts[i] < r["b"] - 0.05 for r in runs)   # noqa: E731
    # never over (or in place of) another graphic: Review's own cards stay in rotation
    carded = lambda a, b: any(L.get("type") not in ("pt_subtitle", "pt_words") and "start" in L and float(L["start"]) < b and float(L.get("end", 0)) > a for L in layers)  # noqa: E731
    # a long film's hook runs to its first walk (Spencer's ~30 s: question, answer, calm, roadmap), a short one's at most 15 s
    hook_max = HOOK_MAX_LONG_S if ends and float(ends[-1]) >= STAGE_MIN_S else HOOK_MAX_S
    hook_end = min(runs[0]["a"] if runs else hook_max, hook_max)
    phone = phone_for("", runs)
    skins = list(dict.fromkeys(r["skin"] for r in runs))
    results = [x for r in runs for x in run_results(r["ui"])]
    # the roadmap
    for i, tx in enumerate(texts):
        if starts[i] >= hook_end or in_run(i):
            break
        said = [k for k in skins if any(w in tokens(tx) for w in PLATFORM_SAY[k])]
        if not (_ROADMAP.search(tx) or len(said) >= 2):
            continue
        if len(skins) >= 2:
            items = [{"text": PLATFORM_LABEL[k], "say": PLATFORM_SAY[k]} for k in skins]
        else:   # one phone: the parts of Settings the walks visit ("in Search, in Safari, and in Privacy"), when the hook names them; else the changes
            secs = _walk_sections(runs)
            items = secs if sum(1 for it in secs if _said_at(words, it["say"], starts[i], ends[i] + 3.0) is not None) >= 2 else \
                [{"text": x.split(":")[0], "say": (x.split(":")[0].lower(),)} for x in results]
        if len(items) < 2:
            continue
        a = starts[i]
        cap = max(hook_end, min(runs[0]["a"], ends[i] + 1.5)) if runs else ends[i] + 2.0   # (may run past the 15 s hook, never into a walk)
        heard = [_said_at(words, it["say"], a, min(cap, ends[i] + 3.0)) for it in items[:5]]   # (a line's end time can fall short of its last word)
        last = max([t for t in heard if t is not None], default=ends[i])
        b = min(max(ends[i], starts[i] + RECAP_MIN_S, last + 1.0), cap)   # the list stays until every name on it has been said
        if b - a < 2.0 or carded(a, b):
            continue
        l0 = a + 0.1
        out = []
        for k, (it, t) in enumerate(zip(items[:5], heard)):
            if t is None and words:
                continue                    # a name the narrator doesn't say here gets no chip (and no phone of its own)
            out.append({"text": it["text"], "at": round(max(0.3, (t - l0) if t is not None else 0.5 + 0.45 * k), 2)})
        if len(out) < 2:
            continue
        lay = {"type": "pt_list", "mode": "chips", "title": "In this video", "start": round(l0, 3), "end": round(b - 0.05, 3), "y": 0.3, **LEFT_LIST, "items": out, "cued": True}
        shots, layers = _left_list(shots, layers, a, b, lay, phone, RUN_MOVES[(seed + 2) % len(RUN_MOVES)], f"tr{i + 1:02d}")
        if len(skins) >= 2:   # the phone on the right changes as each one is named (iPhone on "iPhone", the Galaxy on "Samsung Galaxy")
            base = shots.pop()
            label_skin = {PLATFORM_LABEL[k]: k for k in skins}
            order = sorted(out, key=lambda x: x["at"])
            cuts = [a] + [l0 + x["at"] - 0.15 for x in order[1:]] + [b]
            for k in range(len(cuts) - 1):
                if cuts[k + 1] - cuts[k] < 0.6:
                    continue
                beat = copy.deepcopy(base)
                beat.update(id=f"{base['id']}_{k + 1}", start=round(cuts[k], 3), end=round(cuts[k + 1], 3), phone=RUN_PHONE[label_skin.get(order[k]["text"], skins[0])],
                            move=RUN_MOVES[(seed + 2 + k) % len(RUN_MOVES)], seed=int(base["seed"]) + k)
                shots.append(beat)
            if not any(x["id"].startswith(base["id"]) for x in shots):
                shots.append(base)
        notes.append(f"tech help roadmap on line {i + 1}: {', '.join(x['text'] for x in out)}")
        break
    # the recap: on the closing line, once the last walk's last switch has flipped (its screen then gives way)
    if runs and results:
        lr = runs[-1]
        last_b = lr["b"]
        taps = [x["at"] for x in lr["ui"].get("script", [])]
        free = min(last_b, lr["a"] + 0.1 + (max(taps) if taps else 0.0) + 0.8)
        outro = [i for i in range(len(texts)) if starts[i] >= last_b - OUTRO_TAIL_S - 0.05 and ends[i] > free + 0.3]   # (a walk may run into it)
        pick = next((i for i in outro if _OUTRO.search(texts[i])), None)
        if pick is None:
            pick = next((i for i in outro if _RECAP.search(texts[i])), outro[0] if outro else None)
        if pick is not None:
            a = max(starts[pick], free)
            b = min(max(ends[pick], a + RECAP_MIN_S), a + RECAP_MAX_S, max(ends) + 0.5)
            trim = [L for L in layers if L.get("type") in ("pt_screen", "pt_path") and float(L["start"]) < a < float(L["end"])]
            others = [L for L in layers if L not in trim]
            if b - a >= 2.0 and all(a - float(L["start"]) > 2.0 for L in trim) and \
                    not any(L.get("type") not in ("pt_subtitle", "pt_words") and "start" in L and float(L["start"]) < b and float(L.get("end", 0)) > a for L in others):
                for L in trim:
                    L["end"] = round(a - 0.05, 3)
                l0 = a + 0.1
                out = []
                for k, x in enumerate(results[:5]):
                    t = _said_at(words, (x.split(":")[0].lower(),), a, b)
                    out.append({"text": x, "at": round(max(0.3, (t - l0) if t is not None else 0.4 + 0.5 * k), 2)})
                lay = {"type": "pt_list", "mode": "check", "title": "What we changed", "start": round(l0, 3), "end": round(b - 0.05, 3), "y": 0.18, **LEFT_LIST, "items": out, "cued": True}
                shots, layers = _left_list(shots, layers, a, b, lay, phone_for(texts[pick], runs),   # (a list needs a phone that sits right, not a close-up)
                                           RUN_MOVES[(seed + 4) % len(RUN_MOVES)], f"tq{pick + 1:02d}")
                notes.append(f"tech help recap on line {pick + 1}: {'; '.join(results[:5])}")
    # the problem on the phone's own screen: "five spam calls a day" -> five missed spam calls stacked on the lock screen
    i = 0
    while i < len(texts) and starts[i] < hook_end and not in_run(i):
        kind = problem_of(texts[i])
        if not kind or carded(starts[i], ends[i]):
            i += 1
            continue
        a, b, j = starts[i], ends[i], i + 1      # a line that only follows it up ("here's how to stop them") keeps the same screen
        while j < len(texts) and starts[j] < hook_end and not in_run(j) and not problem_of(texts[j]) and not subject_move(texts[j]) \
                and not _ROADMAP.search(texts[j]) and not carded(starts[j], ends[j]) and ends[j] - a <= PROBLEM_MAX_S:
            b, j = ends[j], j + 1
        b = min(b, hook_end)
        if b - a >= 1.2:
            shots = _cut(shots, a, b)
            shots.append(problem_shot(kind, texts[i], a, b, phone_for(texts[i], runs), f"tp{i + 1:02d}"))
            notes.append(f"tech help hook: line {i + 1} shows {kind} on the lock screen")
        break
    # the hook's quick rotation: no 3D phone holds longer than ~4 s before the first walk
    out_shots: List[Dict[str, Any]] = []
    for s in sorted(shots, key=lambda x: float(x["start"])):
        a, b = float(s["start"]), float(s["end"])
        if s.get("kind") == "product" and a < hook_end and b - a > HOOK_SPLIT_S and s.get("object", "phone") == "phone" \
                and not (s.get("screen") or {}).get("ui"):   # (a problem screen is one dolly, not beats)
            cut_b = min(b, hook_end)
            n = max(2, round((cut_b - a) / HOOK_BEAT_S))
            edges = [a + (cut_b - a) * k / n for k in range(n + 1)] + ([b] if b > cut_b + 0.01 else [])
            for k in range(len(edges) - 1):
                beat = copy.deepcopy(s)
                beat.update(id=f"{s.get('id', 'h')}_{k + 1}", start=round(edges[k], 3), end=round(edges[k + 1], 3))
                if k:
                    beat["move"] = _next_move(s.get("move"), seed + k, beat.get("frame_side"))
                    beat["seed"] = int(s.get("seed", 0)) + 17 * k
                out_shots.append(beat)
            notes.append(f"tech help hook: a {b - a:.1f} s 3D hold cut into {len(edges) - 1} beats")
            continue
        out_shots.append(s)
    return out_shots, layers, notes


PROBLEM_MAX_S = 5.5
PROBLEMS = [   # (words in a hook line, what the lock screen shows) -- the first that matches wins
    (("listening", "listens", "listen", "microphone", "mic", "eavesdropping", "spying", "spy", "spies", "camera", "cameras"), "listening"),
    (("location", "locations", "tracking", "tracks", "track", "tracked", "gps", "whereabouts", "follows"), "tracking"),
    (("search", "searches", "searched", "searching", "spotlight", "google"), "search"),
    (("storage", "space", "gigabytes", "gb", "filling"), "storage"),
    (("battery", "batteries", "drain", "draining", "drains"), "battery"),
    (("call", "calls", "robocall", "robocalls", "caller", "callers", "telemarketers", "scammers"), "calls"),
    (("text", "texts", "texting", "message", "messages", "imessage", "sms", "links"), "texts"),
    (("email", "emails", "inbox", "gmail", "mail"), "mail"),
]
_NUM = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "ten": 10, "dozen": 12}
_PROBLEM_FEED = {   # kind -> (app, tile colour, icon, [(title, body)]) for the notifications under the hero card
    "calls": ("Phone", "#34c759", "phone", [("Spam Risk", "Missed call · +1 (415) 555-0142"), ("Scam Likely", "Missed call · +1 (602) 555-0187"),
                                            ("Potential Fraud", "Missed call · +1 (213) 555-0119"), ("Unknown Caller", "Missed call · No caller ID"),
                                            ("Telemarketer", "Missed call · +1 (888) 555-0163")]),
    "texts": ("Messages", "#34c759", "message", [("+1 (202) 555-0177", "Your package is on hold. Confirm address: usps-redeliver.info"),
                                                 ("+1 (305) 555-0123", "Your account is locked. Verify now: secure-login-help.co"),
                                                 ("+1 (646) 555-0148", "You won a $500 gift card! Claim: gift-claims.net"),
                                                 ("+1 (512) 555-0190", "Toll unpaid: pay $4.15 today to avoid a fee"),
                                                 ("Unknown sender", "Hi, is this still your number?")]),
    "mail": ("Gmail", "#ea4335", "mail", [("Gemini", "Summarised 12 emails in your inbox"), ("Smart features", "Personalising your inbox with your email"),
                                          ("Amazon", "Your order has shipped"), ("Bank Alerts", "Your monthly statement is ready"),
                                          ("Promotions", "3 new offers picked for you")]),
    "listening": ("Privacy", "#ff9f0a", "lock", [("Instagram", "Used your microphone 2 min ago"), ("Facebook", "Used your microphone 9 min ago"),
                                                 ("TikTok", "Used your camera 14 min ago")]),
    "tracking": ("Location", "#0a84ff", "globe", [("Weather", "Used your location in the background 214 times"),
                                                  ("Facebook", "Used your location in the background 96 times")]),
    "search": ("Safari", "#0a84ff", "globe", [("Search Engine Suggestions", "Sent what you typed to Google as you typed it"),
                                              ("Share My Searches", "Shared your search with Apple")]),
    "storage": ("Settings", "#8e8e93", "gear", [("Storage Almost Full", "You can free up space by managing your storage"),
                                                ("Photos", "Couldn't back up 1,204 photos")]),
    "battery": ("Battery", "#ff453a", "battery", [("Low Battery", "10% battery remaining"), ("Background Activity", "Facebook used 31% of your battery")]),
}
_AGO = ["now", "2m ago", "9m ago", "14m ago", "21m ago"]
_GAP = 18                          # uikit GAP between stacked components
_COMP_H = {"notif": 118, "indicator": 104, "storage": 196, "map": 310, "search": 330}


def problem_of(text: str) -> Optional[str]:
    """What a hook line's problem looks like on a phone ("five spam calls a day" -> "calls"), else None."""
    toks = set(tokens(text))
    return next((kind for words, kind in PROBLEMS if toks & set(words)), None)


def problem_ui(kind: str, text: str, phone: str = "", calm: bool = False) -> Dict[str, Any]:
    """The lock-screen stack for a problem: a hero card that shows it (privacy dots, a filling storage bar, a map of pins) over notifications;
    calls / texts / mail are notifications only, as many as the narrator says ("five spam calls" -> five), 3 by default. Opaque cards."""
    app, color, icon, feed = _PROBLEM_FEED[kind]
    galaxy = "galaxy" in phone.lower() or "samsung" in phone.lower()
    n = next((int(w) if w.isdigit() else _NUM[w] for w in tokens(text) if (w.isdigit() and 1 < int(w) < 100) or w in _NUM), 3)
    hero: List[Dict[str, Any]] = []
    toks = set(tokens(text))
    if kind == "listening":
        cam = bool(toks & {"camera", "cameras", "watching", "watch"})
        hero = [{"type": "indicator", "cam": cam, "mic": True, "title": "Camera and microphone in use" if cam else "Microphone in use",
                 "body": "Messages · Dictation" if calm else "Instagram · just now"}]
    elif kind == "tracking":
        hero = [{"type": "map", "title": "Significant Locations", "body": "214 places", "pins": 6}]
    elif kind == "search":   # a private search typed letter by letter, each letter flying to the companies that receive it
        hero = [{"type": "search", "query": "best pizza near me" if calm else "chest pain at night", "title": "Sent while you type",
                 "to": ["Google", "Apple"]}]
    elif kind == "storage":
        hero = [{"type": "storage", "title": "Storage" if galaxy else "iPhone Storage", "total": 128, "unit": "GB", "warn": "Almost Full",
                 "parts": [{"label": "Apps", "value": 38, "color": "#ff453a"}, {"label": "Photos", "value": 44, "color": "#ffd60a"},
                           {"label": "Galaxy AI" if galaxy else "Apple Intelligence", "value": 7.4, "color": "#bf5af2"},
                           {"label": "System", "value": 36.9, "color": "#8e8e93"}]}]
    elif kind == "battery":
        hero = [{"type": "storage", "title": "Battery", "total": 100, "unit": "%", "warn": "Drained in the background",
                 "parts": [{"label": "Facebook", "value": 31, "color": "#0a84ff"}, {"label": "TikTok", "value": 24, "color": "#ff375f"},
                           {"label": "Location", "value": 18, "color": "#ff9f0a"}, {"label": "Other", "value": 17, "color": "#8e8e93"}]}]
    n = max(2, min(5, n)) if not hero else 0 if calm else min(len(feed), 2)   # calm: only the everyday dot, no alarming feed
    notes = [{"type": "notif", "app": app, "color": color, "icon": icon, "title": t, "body": body, "time": _AGO[k]} for k, (t, body) in enumerate(feed[:n])]
    comps = hero + notes
    height = sum(_COMP_H[c["type"]] for c in comps) + _GAP * (len(comps) - 1)
    return {"theme": "dark", "accent": "#ff453a", "solid": True, "top": round(585 - height / 2), "components": comps}   # the stack centred on the glass


def problem_shot(kind: str, text: str, a: float, b: float, phone: str, sid: str, calm: bool = False) -> Dict[str, Any]:
    """A 3D phone whose lock screen shows the problem the line names, the cards flying in as the camera dollies in (Review's exploded stage)."""
    return {"id": sid, "start": round(a, 3), "end": round(b, 3), "exit": "cut", "kind": "product", "object": "phone", "phone": phone, "move": "demo",
            "backdrop": "charcoal", "glow": True, "seed": 71, "ui_style": "exploded",
            "screen": {"wallpaper": "liquid", "tint": "#ff453a" if kind in ("calls", "listening", "battery") else "#0a84ff", "clock": False,
                       "ui": problem_ui(kind, text, phone, calm)},
            "layers3d": {"explode": [1, 0.3], "start": 0.1, "dur": round(max(1.0, b - a), 2), "depth": 0.4, "fan": 0.42},   # never flat: a real phone model's glass would hide them
            "cam": {"p0": 0.12, "p1": 0.02, "y0": -0.55, "y1": 0.06, "z0": 5.0, "z1": 3.2, "ay0": 0.0, "ay1": 0.0}}   # aimed at the stack, never past it


HOOK_MOVES = ["hero", "orbit", "hero_back", "island", "monolith", "flip", "rise", "profile", "pull_back"]   # product.mjs PRODUCT_MOVES


def _next_move(move: Optional[str], k: int, side: Optional[str]) -> str:
    pool = RUN_MOVES if side else HOOK_MOVES        # a phone framed to one side keeps to the moves that sit in a half
    opts = [m for m in pool if m != move]
    return opts[k % len(opts)]


def balance_pass(shots: List[Dict[str, Any]], layers: List[Dict[str, Any]], *, seed: int = 0) -> List[str]:
    """Keep the Review look in rotation inside a Tech Help film: two 3D phone shots side by side never use the same move, and a note says
    how the film splits between screens, 3D, presenter cards and Review's own cards (so a film that lost all of them is visible)."""
    notes: List[str] = []
    fixed = 0
    seq = sorted(shots, key=lambda x: float(x["start"]))
    for p, s in zip(seq, seq[1:]):
        if s.get("kind") == p.get("kind") == "product" and s.get("object", "phone") == p.get("object", "phone") and s.get("move") == p.get("move") \
                and s.get("move") not in SUBJECT_MOVES and not (s.get("screen") or {}).get("ui"):   # (a screen's dolly is its own)
            s["move"] = _next_move(s.get("move"), seed + fixed, s.get("frame_side"))
            fixed += 1
    if fixed:
        notes.append(f"tech help balance: {fixed} back-to-back repeat 3D move(s) changed")
    dur = max([float(s["end"]) for s in shots] or [0.0]) or 1.0
    span = lambda types: sum(float(L["end"]) - float(L["start"]) for L in layers if L.get("type") in types and "start" in L and "end" in L)  # noqa: E731
    th_types = ("pt_screen", "pt_path", "pt_clipping", "pt_subtitle", "pt_card", "pt_evidence", "pt_tag")
    review_cards = [L for L in layers if "start" in L and L.get("type") not in th_types and not (L.get("type") == "pt_list" and L.get("side") == "left")]
    d3 = sum(float(s["end"]) - float(s["start"]) for s in shots if s.get("kind") == "product")
    notes.append(f"tech help mix: screens {100 * span(('pt_screen',)) / dur:.0f}%, 3D {100 * d3 / dur:.0f}%, "
                 f"{len(review_cards)} Review card(s) kept")
    return notes


SUBJECTS = [   # (words in the line, the 3D move that shows it) -- the first that matches wins
    (("cable", "cables", "charger", "chargers", "charging", "usb", "port", "plug", "plugged", "juice", "jacking", "accessory", "accessories"), "port"),
    (("camera", "cameras", "lens", "lenses", "photo", "photos", "picture", "pictures"), "lens_push"),
    (("screen", "display", "notification", "notifications", "lockscreen"), "screen"),
    (("button", "buttons", "volume"), "buttons"),
]


SUBJECT_MOVES = {mv for _, mv in SUBJECTS}


def subject_move(text: str) -> Optional[str]:
    """The 3D move that shows what a line talks about ("a modified charging cable" -> the USB-C port close-up), else None."""
    toks = set(tokens(text))
    return next((mv for words, mv in SUBJECTS if toks & set(words)), None)


def phone_for(text: str, runs: Sequence[Dict[str, Any]]) -> str:
    """The 3D phone for a line outside the walks: the one it names, else the phone of the first walk (never the other one by accident)."""
    first = runs[0]["skin"] if runs else "ios"
    return RUN_PHONE.get(platform_of(text, first if first in ("ios", "oneui") else "ios"), RUN_PHONE["ios"])


def captions_beside(layers: List[Dict[str, Any]]) -> int:
    """Captions said while a screen panel is up sit in the right half, under the 3D phone, never over the panel. Returns how many moved."""
    spans = [(float(L["start"]), float(L["end"]), L.get("layout") == "stage") for L in layers
             if L.get("type") == "pt_screen" and (L.get("ui") or {}).get("skin") not in WIDE]
    n = 0
    for L in layers:
        if L.get("type") != "pt_subtitle":
            continue
        for c in L.get("chunks") or []:
            s, e = float(c.get("start", -1)), float(c.get("end", -1))
            hit = [st for a, b, st in spans if s < b and e > a]
            if hit:   # on the stage: under the explainer cards, clear of the whole phone (its right edge is ~0.51 W)
                c.update({"cx": 0.755, "maxw": 0.37} if any(hit) else {"cx": 0.71, "maxw": 0.5})
                n += 1
    return n


# ---------- the presenter (owner, 2026-12-08: "ai host+my own recordings") ----------
def step_lines(spoken: str) -> List[str]:
    """The sentences that open a settings walk: the AI host says these on camera, beside the drawn screen (host.host_lines extra)."""
    import hybrid_host as hh
    out, plat, prev = [], "ios", False
    for sent, _ in hh._split_script(spoken, hh.Said()):
        plat = platform_of(sent, plat)
        on = bool(plan_steps(sent, platform=plat))
        if on and not prev:
            out.append(sent)
        prev = on
    return out


REC_HOOK_S = 6.0      # the owner's own recording: full frame for the hook...
REC_ON_S = 5.0        # ...for this long when he comes back after each settings walk...
REC_EVERY_S = 20.0    # ...again every this many seconds in a long talk stretch...
REC_CLOSE_S = 6.0     # ...and for the sign-off. During every walk he is on the right, beside the screen (one continuous take).
REC_MIN_S = 2.0


def recording_windows(spec: Dict[str, Any]) -> List[Tuple[float, float, bool]]:
    """Where the owner's own recording is on screen: [(a, b, beside)]. beside = on the right of a screen panel or a clipping /
    comment card (both sit in the left half); else full frame. He never covers another graphic: his window starts after it."""
    end = float(spec.get("duration") or 0.0)
    cards = [float(L["start"]) for L in spec["layers"] if L.get("type") == "pt_card" and "start" in L]
    if cards:
        end = min(end, min(cards) - 0.2)
    screens = sorted((float(L["start"]), min(end, float(L["end"]))) for L in spec["layers"] if L.get("type") == "pt_screen")
    from . import host as ph
    busy = [(float(L["start"]), float(L["end"])) for L in spec["layers"]
            if "start" in L and "end" in L and L.get("type") not in ("pt_subtitle", "pt_screen", "pt_path", "pt_card") and not ph.left_card(L)]
    cards_left = [(float(L["start"]), float(L["end"])) for L in spec["layers"] if ph.left_card(L)]   # he sits beside these
    out: List[Tuple[float, float, bool]] = [(a, b, True) for a, b in screens if b - a >= REC_MIN_S]
    gaps, t = [], 0.0
    for a, b in screens:
        if a - t > 0.05:
            gaps.append((t, a))
        t = max(t, b)
    if end - t > 0.05:
        gaps.append((t, end))

    def clear(a: float, b: float) -> Optional[Tuple[float, float]]:
        for c0, c1 in sorted(busy):
            if c0 < b and c1 > a:
                a = max(a, c1)
        return (a, b) if b - a >= REC_MIN_S else None

    for g0, g1 in gaps:
        want = []
        if g0 <= 0.05:
            want.append((0.0, min(g1, REC_HOOK_S)))
        else:
            want.append((g0, min(g1, g0 + REC_ON_S)))
        k = want[-1][0] + REC_EVERY_S
        while k + REC_ON_S < g1 - REC_CLOSE_S:
            want.append((k, k + REC_ON_S))
            k += REC_EVERY_S
        if g1 >= end - 0.01:
            want.append((max(g0, end - REC_CLOSE_S), end))
        for a, b in want:
            w = clear(a, b)
            if w and not any(w[0] < y and w[1] > x for x, y, _ in out):
                out.append((w[0], w[1], any(c0 < w[1] and c1 > w[0] for c0, c1 in cards_left)))
    return sorted(out)


def apply_recording(spec: Dict[str, Any], rec_name: str) -> List[str]:
    """Put the owner's own face recording (its sound is the film's voice-over, so film time = recording time) into a Tech Help
    spec, in place: on the right beside every settings walk, full frame for the hook, after each walk and for the sign-off."""
    from . import host as ph
    notes: List[str] = []
    spec["shots"] = [s for s in spec["shots"] if not str(s.get("id", "")).startswith("rec")]
    for L in spec["layers"]:
        L.pop("bubble_at", None)
    for n, (a, b, side) in enumerate(recording_windows(spec), 1):
        spec["shots"] = ph._cut_shots(spec["shots"], a, b)
        spec["layers"] = ph._cut_layers(spec["layers"], a, b, ph.BESIDE_TYPES if side else ())
        shot = {"id": f"rec{n:02d}{ph.HOST_TAG}", "start": round(a, 3), "end": round(b, 3), "exit": "cut", "kind": "video",
                "file": rec_name, "in_s": round(a, 3), "loop": False, "purpose": "the presenter's own recording"}
        if side:
            ph.place_beside(spec, shot, a, b)
        spec["shots"].append(shot)
        spec["shots"] = ph._tidy(spec["shots"])
        notes.append(f"your recording {'beside the screen' if side else 'full frame'} {a:.1f}-{b:.1f}s")
    spec.setdefault("product_trailer", {})["recording"] = rec_name
    return notes


def apply_recording_to_file(spec_path, rec_file) -> List[str]:
    """apply_recording() on a written spec: the recording is linked (else copied) into its media folder."""
    import json
    import os
    import shutil
    from pathlib import Path
    p, src = Path(spec_path), Path(rec_file)
    spec = json.loads(p.read_text(encoding="utf-8"))
    media = Path(spec.get("media_dir") or (p.parent / "media"))
    media.mkdir(parents=True, exist_ok=True)
    name = "my_recording" + (src.suffix.lower() or ".mp4")
    dst = media / name
    if not (dst.is_file() and dst.stat().st_size == src.stat().st_size):
        dst.unlink(missing_ok=True)
        try:
            os.link(src, dst)
        except OSError:
            shutil.copyfile(src, dst)
    notes = apply_recording(spec, name)
    p.write_text(json.dumps(spec, indent=1), encoding="utf-8")
    return notes


BANNED_OBJECTS = {"xray"}    # the owner rejected the X-ray phone scan for Tech Help films (2026-12-08): never shown in this style


def swap_banned(shots: List[Dict[str, Any]], phone: str, seed: int = 0) -> int:
    """Every banned 3D scene (the X-ray scan, whoever chose it: director, filler shot or variety pass) becomes a clean hero shot of the phone."""
    n = 0
    for k, s in enumerate(shots):
        if s.get("kind") == "product" and s.get("object") in BANNED_OBJECTS:
            keep = {f: s[f] for f in ("id", "start", "end", "exit") if f in s}
            s.clear()
            s.update({**keep, "kind": "product", "object": "phone", "phone": phone, "move": RUN_MOVES[(seed + k) % len(RUN_MOVES)], "backdrop": "daylight", "seed": 301 + k})
            n += 1
    return n



def path_chips(ui: Dict[str, Any], l0: float, end: float) -> List[Tuple[float, float, Dict[str, Any]]]:
    """The breadcrumbs of a long take. A chip only grows, so a new one starts whenever the path is not the last one carried on (a sibling,
    a trip back to Settings): the pages it shares show at once, the new ones on their taps, a switch's ON / OFF after it flips.
    [(start, end, chip)] in film seconds, item times relative to each chip's start."""
    pages, p0 = ui.get("pages") or [{}], (ui.get("pages") or [{}])[0]
    head = p0.get("title") or "Settings"
    base = ["Settings"] if head == "Settings" else ([p0["back"]] if p0.get("back") and p0["back"] != head else []) + [head]
    steps = [st for st in ui.get("script", []) if not st.get("back")]
    prefix: Dict[int, List[str]] = {0: base}
    segs: List[Dict[str, Any]] = []
    cur: List[str] = base
    for k, st in enumerate(steps):
        p = st["page"]
        row = pages[p]["sections"][st["sec"]]["rows"][st["row"]]
        path = prefix.get(p, cur) + [row["label"]]
        if k + 1 < len(steps) and steps[k + 1]["page"] != p and steps[k + 1]["page"] not in prefix:
            prefix[steps[k + 1]["page"]] = path          # the page this tap opened
        at = float(st["at"])
        if segs and path[:len(cur)] == cur and len(path) > len(cur):
            seg = segs[-1]
            seg["items"] += [{"text": x, "at": round(at - seg["t0"], 2)} for x in path[len(cur):]]
        else:
            t0 = 0.0 if not segs else max(segs[-1]["t0"] + 0.5, at - 0.4)
            seg = {"t0": t0, "items": [{"text": x, "at": 0} for x in path[:-1]] + [{"text": path[-1], "at": round(max(0.0, at - t0), 2)}], "state": None}
            segs.append(seg)
        if "toggle" in row:
            flips = sum(1 for q in steps if (q["page"], q["sec"], q["row"]) == (st["page"], st["sec"], st["row"]) and q["at"] <= st["at"])
            seg["state"] = {"text": "ON" if bool(row["toggle"]) ^ (flips % 2 == 1) else "OFF", "at": round(at + 0.35 - seg["t0"], 2)}
        cur = path
    out = []
    for i, seg in enumerate(segs):
        t1 = segs[i + 1]["t0"] if i + 1 < len(segs) else end - l0
        if t1 - seg["t0"] < 0.6 or len(seg["items"]) < 2:
            continue
        chip = {"items": seg["items"], **({"state": seg["state"]} if seg["state"] else {})}
        out.append((l0 + seg["t0"], min(end, l0 + t1), chip))
    return out


def path_chip(ui: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The settings path the walk takes, item by item on its taps, and the final switch state when the narrator asked for one."""
    state, p0 = None, (ui.get("pages") or [{}])[0]
    head = p0.get("title") or "Settings"
    if head == "Settings":
        items = [{"text": "Settings", "at": 0}]
    else:                                        # walk starts inside an app: "Phone › Call settings › ..."
        items = ([{"text": p0["back"], "at": 0}] if p0.get("back") and p0["back"] != head else []) + [{"text": head, "at": 0}]
    base = len(items)
    for st in ui.get("script", []):
        if st.get("back"):
            if len(items) > base:
                items.pop()                      # going back shortens the path
            continue
        row = ui["pages"][st["page"]]["sections"][st["sec"]]["rows"][st["row"]]
        if not items or items[-1]["text"] != row["label"]:
            items.append({"text": row["label"], "at": st["at"]})
        if "toggle" in row:
            flips = sum(1 for q in ui["script"] if not q.get("back") and (q["page"], q["sec"], q["row"]) == (st["page"], st["sec"], st["row"]) and q["at"] <= st["at"])
            on = bool(row["toggle"]) ^ (flips % 2 == 1)
            state = {"text": "ON" if on else "OFF", "at": round(st["at"] + 0.35, 2)}
        elif "check" in row:
            state = None
    if len(items) <= base:
        return None
    out = {"items": items}
    if state:
        out["state"] = state
    return out


FEAR = ("hack", "hacks", "hacked", "track", "tracks", "tracking", "listen", "listens", "listening", "record", "records", "recording", "spy", "spies",
        "steal", "steals", "stole", "sell", "sells", "selling", "scan", "scans", "scanning", "read", "reads", "reading", "leak", "leaks", "leaked",
        "access", "accessed", "collect", "collects", "share", "shares", "sharing", "watch", "watching", "expose", "exposed")
_SOURCE = re.compile(r"\b(security researchers?|researchers?|a (?:new )?study|studies|a (?:new )?report|reports? (?:say|show)|reported|according to|lawsuit|settle(?:d|ment)|was fined|paid \$|paid (?:\d[\d,.]*|one|two|five|ten|ninety[- ]five)\s+(?:million|billion))", re.I)
_LEAD = re.compile(r"^(?:so|now|and|but|okay|ok|well)\b[ ,]*", re.I)
_CLAIM = re.compile(r"^.*?\b(?:security researchers?|researchers?|a (?:new )?study|a (?:new )?report|experts?|reports?)\s+(?:have\s+|has\s+)?(?:just\s+)?(?:found|discovered|showed|shown|revealed|says?|show)\s+(?:that\s+)?", re.I)
_ACCORDING = re.compile(r"according to ((?:the )?[A-Z][\w&.]*(?: [A-Z][\w&.]*){0,3}),?\s*", re.I)


def _headline(text: str) -> str:
    h = _LEAD.sub("", text.strip())
    h = _ACCORDING.sub("", h)
    h = _CLAIM.sub("", h) or h
    h = re.sub(r"^(?:a|an|the)\s+", "", h, flags=re.I).rstrip(" .!?,;:")
    words = h.split()
    return (" ".join(words[:16]))[:1].upper() + (" ".join(words[:16]))[1:] if words else ""


def _highlight(headline: str) -> str:
    ws = headline.split()
    for i, w in enumerate(ws):
        if re.sub(r"[^a-z]", "", w.lower()) in FEAR:
            run = [w]
            for nxt in ws[i + 1:i + 3]:
                run.append(nxt)
                if re.search(r"[,.;:!?]$", nxt):
                    break
            return re.sub(r"[,.;:!?]+$", "", " ".join(run))
    return " ".join(ws[-3:])


_UNITS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
                                     "seventeen eighteen nineteen".split())}
_TENS = {w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
_MONEY = re.compile(r"\$\s?\d[\d,.]*(?:\s+(?:million|billion|thousand))?|\b\d[\d,.]*\s+(?:million|billion)(?:\s+dollars)?"
                    r"|\b(?:(?:%s)(?:[- ](?:%s))?|%s)\s+(?:million|billion)(?:\s+dollars)?" % ("|".join(_TENS), "|".join(list(_UNITS)[1:10]), "|".join(_UNITS)), re.I)


def _money(text: str) -> Tuple[str, Optional[Tuple[str, str]]]:
    """The text with a spoken amount written the way a headline prints it ("ninety-five million dollars" -> "$95 million"),
    and (the printed amount, a word the narrator says in it -- for timing its highlight), or None."""
    m = _MONEY.search(text or "")
    if not m:
        return text, None
    raw = m.group(0)
    unit = next((u for u in ("billion", "million", "thousand") if u in raw.lower()), "")
    num = re.search(r"\d[\d,.]*", raw)
    if num:
        val = num.group(0).rstrip(".,")
    else:
        ws = re.split(r"[- ]", raw.lower())
        val = str(sum(_TENS.get(w, 0) + _UNITS.get(w, 0) for w in ws if w in _TENS or w in _UNITS))
    printed = f"${val}" + (f" {unit}" if unit else "")
    return text[:m.start()] + printed + text[m.end():], (printed, unit or val)


def clipping_for(text: str) -> Optional[Dict[str, Any]]:
    """A news-clipping card for a sentence that cites a source ("Researchers found that…", "according to The Verge…", "Apple paid $95 million…"),
    or None. The headline is the sentence's own claim; the highlighter goes on its threat words."""
    m = _SOURCE.search(text or "")
    if not m:
        return None
    src = m.group(1).lower()
    acc = _ACCORDING.search(text)
    kicker = (acc.group(1).strip() if acc else "Research" if "research" in src or "stud" in src else
              "Lawsuit" if any(k in src for k in ("lawsuit", "settle", "fined", "paid")) else "Report")
    head, money = _money(_headline(text))
    if len(head.split()) < 4:
        return None
    rest = head.replace(money[0], " ") if money else head
    fear = _highlight(rest) if any(re.sub(r"[^a-z]", "", w.lower()) in FEAR for w in rest.split()) else ""
    hls = ([{"text": money[0], "say": money[1]}] if money else []) + ([{"text": fear, "say": fear}] if fear else [])
    if not hls:
        hls = [{"text": _highlight(head), "say": _highlight(head)}]
    return {"kicker": kicker, "headline": head, "highlight": hls[0]["text"], "highlights": hls}


_ASKED = re.compile(r"\b(?:you guys|people|viewers|a lot of you|many of you|one of you|someone|somebody|a viewer|you all)\s+(?:keep\s+|kept\s+|have\s+been\s+)?(?:asked|asking|ask|commented|wanted to know)\s*(?:me\s*)?(?:about\s+|if\s+|whether\s+)?(.*)", re.I)


def comment_for(text: str) -> Optional[Dict[str, Any]]:
    """A viewer-comment card when the narrator says viewers asked something; the question is the narrator's own words (quoted part if any)."""
    q = re.search(r"[\"“]([^\"”]{8,})[\"”]", text or "")
    m = _ASKED.search(text or "")
    if not (m or ("in the comments" in (text or "").lower() and q)):
        return None
    body = (q.group(1) if q else (m.group(1) if m else "")).strip().rstrip(".!,;:")
    if len(body.split()) < 3:
        return None
    turn = re.match(r"^(?:your|their)\s+(\w+(?:\s+\w+)?)\s+(is|are|can|does|do|will|has)\s+(.*)$", body, re.I)
    if turn:   # "if your phone is really listening to you" -> "Is my phone really listening to me" (a viewer's own words)
        body = f"{turn.group(2).capitalize()} my {turn.group(1)} " + re.sub(r"\byou\b", "me", re.sub(r"\byour\b", "my", turn.group(3)))
    body = body[:1].upper() + body[1:]
    if not body.endswith("?"):
        body += "?"
    return {"kind": "comment", "name": "Viewer question", "headline": body, "highlight": _highlight(body.rstrip("?")) if any(re.sub(r"[^a-z]", "", w.lower()) in FEAR for w in body.split()) else ""}
