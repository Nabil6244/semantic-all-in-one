"""After a beat CSV is imported (and after the host beats, when there is a host): the countdown goes into the Hybrid plan.

For every item: its beat (the beat the item row names) is the MAP PIN beat. A map beat gets the town's marker (and, once
per video, the state lit up); a footage beat has a short map pin beat cut from its start instead. The #N item card then
opens the beat after the pin, over the item's own photo. Timeline, law, then-vs-now and archive cards cover the start of
their own beat (or start on the row's vo_anchor words).

Cards are full-screen footage beats (as the host is) whose clip is the card's own MP4. Only the plan changes here: the MP4s
are drawn at Generate (render.py), from the card list written next to them (cards.json). Beats around a card are cut with
the host's own helpers (hybrid_host._cut_end / _shift_start / _tidy), so cards and host beats are cut the same way; a card
never covers a host beat or another card."""
from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import ID_SUFFIX
from . import look as L
from .rows import Countdown, CountdownRow, number, query, split

CARDS_FILE = "cards.json"
MIN_CARD_S = 1.5


def _protected(b) -> bool:
    import hybrid_host as hh
    return b.id.endswith(hh.HOST_ID_SUFFIX) or b.id.endswith(ID_SUFFIX)


def _find(plan, beat_id: str):
    """The beat with this id; a beat the host split keeps its id on the first half."""
    return next((b for b in plan.beats if b.id == beat_id), None) or next(
        (b for b in plan.beats if b.id.startswith(beat_id) and not _protected(b) and re.fullmatch(re.escape(beat_id) + r"b+", b.id)), None)


def _after(plan, b):
    i = plan.beats.index(b)
    return next((x for x in plan.beats[i + 1:] if not _protected(x)), None)


def _norm(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", str(text or "").lower())


def anchor_time(b, anchor: str) -> Optional[float]:
    """Where `anchor`'s words fall in beat b, estimated from their place in its narration (words are evenly paced)."""
    words, aw = _norm(b.narration), _norm(str(anchor or "").split("|")[0])
    if not words or not aw:
        return None
    for i in range(len(words) - len(aw) + 1):
        if words[i:i + len(aw)] == aw:
            return b.start + (b.end - b.start) * i / len(words)
    return None


def _room(plan, t0: float, t1: float, own: str = "") -> Tuple[float, float]:
    """[t0, t1] moved clear of host beats and other cards (a card starts after one it meets, ends before the next)."""
    from hybrid.plan import EPS
    want = t1 - t0
    for _ in range(6):
        for p in sorted((p for p in plan.beats if _protected(p) or (plan.is_map_mode(p) and p.id != own)), key=lambda p: p.start):   # a card never covers a map pin (but its own)
            if p.end <= t0 + EPS or p.start >= t1 - EPS:
                continue
            if p.start <= t0 + EPS or p.start - t0 < min(want, 2.5):   # it starts on (or just after) the card: the card goes after it
                t0, t1 = p.end, p.end + want
            else:
                t1 = p.start
    return t0, min(t1, plan.duration)


def overlay(plan, new, min_beat: float = 2.0) -> None:
    """Put `new` over [new.start, new.end]: beats it overlaps are cut around it, one that spans it is split, one wholly under it
    goes (the host's rules, hybrid_host.apply)."""
    import hybrid_host as hh
    from hybrid.plan import EPS
    t0, t1 = new.start, new.end
    clear = float(plan.setting("dissolve_s")) / 2 + 0.05
    beats = []
    for b in plan.beats:
        if b.end <= t0 + EPS or b.start >= t1 - EPS:
            beats.append(b)
            continue
        if b.start < t0 - EPS and b.end > t1 + EPS:
            right = copy.deepcopy(b)
            right.id = f"{b.id}b"
            hh._cut_end(b, t0, clear)
            moved = any(c.action != "start" for c in b.camera)
            if right.support is not None and right.support.t is not None and right.support.t < t0 - 0.3:
                right.support = None
            right.more_cards = [s for s in right.more_cards if s.t is None or s.t >= t0 - 0.3]
            hh._settle_cards(right)
            hh._shift_start(right, t1, clear, after_split=moved)
            right.camera = [c for c in right.camera if c.action != "start"]
            beats += [b, right]
        elif b.start < t0 - EPS:
            hh._cut_end(b, t0, clear)
            beats.append(b)
        elif b.end > t1 + EPS:
            hh._shift_start(b, t1, clear)
            beats.append(b)
        # else: wholly under the new beat, gone
    at = next((i for i, b in enumerate(beats) if b.start >= t0 - EPS), len(beats))
    new.chapter = beats[at].chapter if at < len(beats) else (beats[-1].chapter if beats else 0)
    beats.insert(at, new)
    plan.beats = _tidy(beats, min_beat)


def _tidy(beats, min_beat):
    """hybrid_host._tidy, with cards kept whole like host beats: a sliver left by a cut goes to a neighbour that is neither."""
    out = list(beats)
    i = 0
    while i < len(out):
        b = out[i]
        if _protected(b) or b.end - b.start >= min_beat:
            i += 1
            continue
        prev = out[i - 1] if i else None
        nxt = out[i + 1] if i + 1 < len(out) else None
        if prev is not None and not _protected(prev):
            prev.end = b.end
        elif nxt is not None and not _protected(nxt):
            nxt.start = b.start
        else:
            i += 1
            continue
        del out[i]
    return out


def _town(r: CountdownRow) -> str:
    return r.get("sub") or r.get("place").split(",")[0]


def _ensure_pin(plan, b, r: CountdownRow, state: str, lit: List[str]) -> List[str]:
    """The pin beat marks the town (and lights the state up once per video, until the end)."""
    from hybrid.plan import Layer
    notes = []
    place = r.get("place")
    if place and not any(l.type == "marker" for l in b.layers):
        b.layers.append(Layer(id=f"{b.id}_pin{ID_SUFFIX}", type="marker", t=round(b.start + 0.2, 3), place=place,
                              label=_town(r).upper(), role="subject"))
        notes.append(f"item {number(r) or '?'}: pinned {_town(r)} on the map in beat {b.id}")
    if state and state.lower() not in lit and not any(l.type == "fill" and l.place.lower() == state.lower() for x in plan.beats for l in x.layers):
        b.layers.append(Layer(id=f"{b.id}_state{ID_SUFFIX}", type="fill", t=round(b.start + 0.1, 3), place=state, role="featured", until="end"))
        lit.append(state.lower())
    return notes


def _card(r: CountdownRow, cd: Countdown, pos: int) -> Tuple[Dict[str, Any], Dict[str, str]]:
    """(the card's fields, {picture key: Commons search}) for a row."""
    k = r.kind
    if k == "item":
        q = query(r.get("asset"))
        return ({"num": number(r) or pos, "total": cd.total, "pos": pos, "name": r.get("label"), "place": ", ".join(x for x in (_town(r), cd.state) if x),
                 "year": r.get("format"), "pic": "item" if q else "", "archival": r.get("kind").lower() == "archival"}, {"item": q} if q else {})
    if k == "timeline":
        pics = split(r.get("asset"), ";") if r.get("asset") else []
        items, queries = [], {}
        for j, part in enumerate(p for p in split(r.get("text"), ";") if p):
            year, _, cap = part.partition("=")
            q = query(pics[j]) if j < len(pics) else ""
            if q:
                queries[f"t{j}"] = q
            items.append({"year": year.strip(), "text": cap.strip(), "pic": f"t{j}" if q else ""})
        return {"title": r.get("label"), "items": items}, queries
    if k == "law":
        return {"section": r.get("label"), "header": r.get("sub"), "text": r.get("text"), "stamp": r.get("kind") or "THE LAW"}, {}
    if k == "thenvsnow":
        a, years, caps = split(r.get("asset"), "|"), split(r.get("sub"), "|"), split(r.get("text"), "|")
        queries = {key: query(a[j]) for j, key in enumerate(("then", "now")) if j < len(a) and query(a[j])}
        side = lambda j, key: {"pic": key if key in queries else "", "year": years[j] if j < len(years) else "", "caption": caps[j] if j < len(caps) else ""}  # noqa: E731
        return {"title": r.get("label"), "then": side(0, "then"), "now": side(1, "now"), "archival": r.get("kind").lower() != "plain"}, queries
    if k == "stat":
        q = query(r.get("asset"))
        fmt = r.get("format") or ""
        pre, _, rest = fmt.partition("#")
        suf = rest.lstrip("#,0.")
        dec = len(rest.split(".", 1)[1].rstrip(suf).replace(",", "")) if "." in rest else 0
        num = lambda v: float(re.sub(r"[^0-9.\-]", "", v) or 0)  # noqa: E731
        return ({"from": num(r.get("value_from") or "0"), "to": num(r.get("value_to") or r.get("label") or "0"), "prefix": pre.strip() if fmt else "",
                 "suffix": suf, "decimals": dec, "unit": r.get("sub"), "caption": r.get("text"), "pic": "pic" if q else ""}, ({"pic": q} if q else {}))
    if k == "headline":
        q = query(r.get("asset"))
        return {"masthead": r.get("label"), "date": r.get("sub"), "headline": r.get("text"), "pic": "pic" if q else ""}, ({"pic": q} if q else {})
    q = query(r.get("asset"))   # archive
    return {"pic": "pic" if q else "", "year": r.get("sub"), "caption": r.get("text") or r.get("label")}, ({"pic": q} if q else {})


def _want(r: CountdownRow, card: Dict[str, Any]) -> float:
    if r.dur:
        return r.dur
    if r.kind == "timeline":
        return max(L.SECONDS["timeline"], 1.7 * len(card.get("items") or []) + 2.4)
    return L.SECONDS[r.kind]


def apply(plan, cd: Countdown, out_dir, *, min_beat: float = 2.0) -> List[str]:
    """Put the countdown into the plan; returns what was done. The card MP4s are listed in out_dir/cards.json for render.py."""
    from hybrid.plan import EPS, Beat, Clip
    notes: List[str] = list(cd.problems)
    if not cd:
        return notes
    base = getattr(plan, "_hometown_base", None)
    if base is not None:                       # a second apply starts from the plan as it was before the first
        plan.beats = copy.deepcopy(base)
    else:
        _drop_cards(plan)                      # a saved plan that already has cards: they go, their time back to the beat after
        plan._hometown_base = copy.deepcopy(plan.beats)
    state, lit, carved = cd.state, [], False
    windows = clip_windows(plan, cd)              # each clip's own words, before any card moves a beat
    plan.settings["city_zoom"] = L.STREET_ZOOM    # owner, 2026-12-15: the town dive goes to street level...
    plan.settings["street_imagery"] = True        # ...on sharp US aerial photos (Sentinel-2 alone is 10 m: mush that close)
    dive_all = len(cd.items) * L.PIN_3D_S <= L.MAP_SHARE_MAX * max(plan.duration, 1.0)   # else only #1 dives (the map budget)
    jobs: List[Tuple[Any, str, Dict[str, Any], Dict[str, str]]] = []
    items = cd.items
    # beats that carry their own card row (stat, headline, law...): an earlier card must not swallow them (owner, 2026-12-15:
    # the #1 card took all of b10, so the headline card on b10 was left out)
    claimed = {r.beat for r in cd.rows if r.kind not in ("setup", "item")}
    for r in cd.rows:
        if r.kind == "setup":
            continue
        b = _find(plan, r.beat)
        if b is None:
            notes.append(f"row {r.n}: beat {r.beat} is not in the plan (the host covers it?); its {r.kind} card was left out")
            continue
        pin_id = ""
        if r.kind == "item":
            pin_id = b.id
            idx = items.index(r)
            num = number(r)
            pos = (cd.total - num + 1) if num and num <= cd.total else idx + 1
            card, queries = _card(r, cd, pos)
            want = _want(r, card)
            if plan.is_map_mode(b):
                notes += _ensure_pin(plan, b, r, state, lit)
                target = _after(plan, b)
                if target is None:
                    notes.append(f"row {r.n}: item {num} has no beat after its map pin; its card was left out")
                    continue
                t0 = target.start
                dive = dive_all or num == 1
                if dive and b.end - b.start < L.PIN_3D_S and not _protected(target) \
                        and target.end - (b.start + L.PIN_3D_S) >= want:
                    target.start = b.end = round(b.start + L.PIN_3D_S, 3)   # the dive needs a little more map: taken from the next beat
                    t0 = target.start
                pin_s = _dress_pin(plan, b, r, dive=dive)
                if b.end - b.start > pin_s + 0.4:           # the #N card comes in on the rest of the pin's own sentence ("Number two is ...")
                    t0 = b.start + pin_s
            elif r.get("place") and state and not _protected(b) and b.end - b.start >= L.PIN_S + want + L.MIN_LEFT_S:
                pin = Beat(id=f"{b.id}_pin{ID_SUFFIX}", mode="map", start=round(b.start, 3), end=round(b.start + L.PIN_S, 3),
                           purpose=f"where {_town(r)} is", narration="", cam_place=state, cam_frame="country", cam_move="push_in",
                           geo_intent=f"{_town(r)} on the map of {state}")
                overlay(plan, pin, min_beat)
                _ensure_pin(plan, pin, r, state, lit)
                _dress_pin(plan, pin, r, dive=dive_all or num == 1)
                carved = True
                notes.append(f"item {num}: beat {r.beat} is footage, so a {L.PIN_S:.1f} s map pin of {_town(r)} opens it")
                t0 = pin.end
            else:
                notes.append(f"row {r.n}: item {num} opens on footage with no room (or no place/state) for a map pin")
                t0 = b.start
        else:
            card, queries = _card(r, cd, 0)
            want = _want(r, card)
            t0 = b.start
            at = anchor_time(b, r.get("vo_anchor"))
            if at is not None and at - b.start >= L.MIN_LEFT_S:
                t0 = at
            last = max((x.end for x in plan.beats if x.id.endswith(ID_SUFFIX) and x.mode == "footage" and x.end <= t0 + EPS), default=-1e9)
            if t0 - last < L.CARD_GAP_S:            # never card after card: some real footage between them
                t0 = last + L.CARD_GAP_S
            want = max(min(want, b.end - t0), min(want, L.CARD_MIN_S))   # a card stays in its own beat (at most CARD_MIN_S over)
        s0 = t0
        t0, t1 = _room(plan, t0, t0 + want, own=pin_id)
        if not pin_id and t0 >= b.end - EPS:   # pushed out of its own beat (past a map pin): it stays, shorter, before the wall
            wall = min((x.start for x in plan.beats if x.start > s0 + EPS and (_protected(x) or plan.is_map_mode(x))), default=b.end)
            t0, t1 = s0, min(s0 + want, wall)
        for x in plan.beats:     # an item card stops before a later beat that has its own card row
            if pin_id and x.id in claimed and x.id != r.beat and t0 + EPS < x.start < t1 - EPS and x.start - t0 >= MIN_CARD_S:
                t1 = x.start
        under = next((x for x in plan.beats if x.start <= t0 + EPS and x.end > t0 + EPS and not _protected(x)), None)
        last = next((x for x in plan.beats if x.start < t1 - EPS and x.end >= t1 - EPS and not _protected(x)), None)
        if last is not None and 0 < last.end - t1 < L.MIN_LEFT_S and (last.id not in claimed or last.id == r.beat):
            t1 = min(last.end, _room(plan, t0, last.end)[1])     # too little would be left of the beat: the card takes all of it
        if t1 - t0 < MIN_CARD_S:
            notes.append(f"row {r.n}: no room for the {r.kind} card at {t0:.1f}s; it was left out")
            continue
        nb = Beat(id=f"{r.beat}_{r.kind}{ID_SUFFIX}", mode="footage", start=round(t0, 3), end=round(t1, 3),
                  purpose=f"countdown {r.kind} card", narration=under.narration if under is not None else "",
                  footage_intent=f"the {r.kind} card", keep_overlays=True)
        if any(x.id == nb.id for x in plan.beats):
            nb.id = f"{r.beat}_{r.kind}{r.n}{ID_SUFFIX}"
        overlay(plan, nb, min_beat)
        jobs.append((nb, r.kind, card, queries))
        notes.append(f"{r.kind} card {t0:.1f}-{t1:.1f}s" + (f": #{card.get('num')} {card.get('name', '')}" if r.kind == "item" else ""))
    if jobs or carved:   # pins moved, shortened or new: camera moves again from each beat's target, clear of the footage dissolves
        from hybrid.director import derive_cameras
        import hybrid_host as hh
        start = next((copy.deepcopy(c) for b in plan.beats for c in b.camera if c.action == "start"), None)
        derive_cameras(plan)
        hh._one_start(plan, start)
    notes += retime_clips(plan, windows)
    notes += map_budget(plan)
    _write_jobs(plan, jobs, Path(out_dir))
    return notes


def _dress_pin(plan, b, r, dive: bool = True) -> float:
    """The map pin as a real move: the camera flies from where it was (the state) down to the town and pushes in slowly; with
    the 3D view on and room for it, the town's own buildings rise in a 3D dive. Returns how long the pin beat should be."""
    from hybrid.plan import Layer
    where = (r.get("place") or "").strip() or _town(r)
    if where:
        b.cam_place, b.cam_frame = where, "local"
    b.cam_move = "push_in"
    # the dive is planned whether or not the 3D switch is on yet (the app reads it at Generate, after this); 3D off = a flat push in
    if not dive or b.end - b.start < L.PIN_3D_S - 1e-6 or not where:
        return L.PIN_MAX_S
    if not any(v.kind == "city" for v in b.view3d):
        b.view3d.append(Layer(id=f"{b.id}_dive{ID_SUFFIX}", type="view_3d", t=b.start, place=where, kind="city", hold=L.PIN_3D_S))
    return L.PIN_3D_S


def clip_windows(plan, cd: Countdown) -> Dict[str, List[Tuple[float, float]]]:
    """beat id -> [(start, end)] of each of its clips: from the clip rows' own vo_anchor words when the CSV gives them, else the
    beat's time shared evenly (what the Hybrid engine does)."""
    out: Dict[str, List[Tuple[float, float]]] = {}
    for b in plan.beats:
        if _protected(b) or b.mode != "footage" or not b.clips or any(c.dur for c in b.clips):
            continue
        anchors = cd.clip_anchors.get(b.id) or []
        n = len(b.clips)
        starts = [b.start + (b.end - b.start) * k / n for k in range(n)]
        if len(anchors) == n:
            for k, a in enumerate(anchors):
                at = anchor_time(b, a) if a else None
                if at is not None and k:
                    starts[k] = at
            starts[0] = b.start
            for k in range(1, n):
                starts[k] = max(starts[k], starts[k - 1] + 0.5)
        ends = starts[1:] + [b.end]
        out[b.id] = list(zip(starts, ends))
    return out


def retime_clips(plan, windows, min_clip: float = 1.6) -> List[str]:
    """A footage beat a card was cut from keeps only the clips whose own words are still under it, each for exactly the time of
    its words: a card never pushes a clip onto the next clip's words."""
    notes = []
    for b in plan.beats:
        if _protected(b) or b.mode != "footage":
            continue
        base = re.sub(r"b+$", "", b.id) if b.id not in windows else b.id
        win = windows.get(base)
        if not win or len(win) != len(b.clips):
            continue
        if abs(win[0][0] - b.start) < 0.05 and abs(win[-1][1] - b.end) < 0.05:
            continue                                          # untouched beat: the engine shares its time as before
        keep = []
        for clip, (s0, s1) in zip(b.clips, win):
            on = min(s1, b.end) - max(s0, b.start)
            if on >= min_clip:
                keep.append((clip, on))
        if not keep:
            keep = [(max(zip(b.clips, win), key=lambda cw: min(cw[1][1], b.end) - max(cw[1][0], b.start))[0], b.end - b.start)]
        dropped = len(b.clips) - len(keep)
        total = sum(on for _c, on in keep)
        scale = (b.end - b.start) / total if total > 0 else 1.0
        b.clips = [copy.deepcopy(c) for c, _on in keep]
        for c, (_c, on) in zip(b.clips, keep):
            c.dur = round(on * scale, 3)
        if dropped:
            notes.append(f"beat {b.id}: {dropped} clip(s) whose words a card covers were left out, the rest follow their own words")
    return notes


def map_budget(plan) -> List[str]:
    """The map's share of the running time (this look wants 10-15 %)."""
    if plan.duration <= 0:
        return []
    share = sum(b.end - b.start for b in plan.beats if plan.is_map_mode(b)) / plan.duration
    if share > L.MAP_SHARE_MAX:
        return [f"the map is {share:.0%} of the video (this look wants at most {L.MAP_SHARE_MAX:.0%}): make the non-pin map beats footage in the CSV"]
    return [f"the map is {share:.0%} of the video"]


def _drop_cards(plan) -> None:
    keep = []
    for b in plan.beats:
        if b.id.endswith(ID_SUFFIX):
            continue
        if keep and keep[-1].end < b.start - 1e-6:
            b.start = keep[-1].end
        elif not keep and b.start > 1e-6:
            b.start = 0.0
        b.layers = [l for l in b.layers if not l.id.endswith(ID_SUFFIX)]
        b.view3d = [l for l in b.view3d if not l.id.endswith(ID_SUFFIX)]
        keep.append(b)
    if keep:
        keep[-1].end = max(keep[-1].end, plan.duration)
    plan.beats = keep


def _write_jobs(plan, jobs, out_dir: Path) -> None:
    from hybrid.plan import EPS, Clip
    half = float(plan.setting("dissolve_s")) / 2 if plan.setting("dissolve_centered") else 0.0
    out_dir.mkdir(parents=True, exist_ok=True)
    listed: Dict[str, Any] = {}
    for b, kind, card, queries in jobs:
        if b not in plan.beats:
            continue
        lead = half if b.start > EPS else 0.0
        tail = (half if b.end < plan.duration - EPS else 0.0) + 0.1
        dur = round(b.end - b.start + lead + tail, 3)
        spec = {"kind": kind, "card": card, "duration": dur, "lead": round(lead, 3), "queries": queries}
        key = hashlib.sha1(json.dumps(spec, sort_keys=True).encode()).hexdigest()[:12]
        mp4 = out_dir / f"ht_{kind}_{key}.mp4"
        b.clips = [Clip(asset=str(mp4), dur=dur, reason=f"the countdown {kind} card")]
        listed[mp4.name] = spec
    (out_dir / CARDS_FILE).write_text(json.dumps(listed, indent=1), encoding="utf-8")


def card_files(plan) -> List[str]:
    """The card MP4s this plan shows."""
    return [c.asset for b in plan.beats if b.id.endswith(ID_SUFFIX) for c in b.clips if str(c.asset).endswith(".mp4")]


def has_countdown(plan) -> bool:
    return any(b.id.endswith(ID_SUFFIX) for b in plan.beats)
