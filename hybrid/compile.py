"""HybridPlan -> pakMap rows (the compiled, internal representation) -> pakMap spec.

The rows use explicit times (t_start / t_end) taken from the plan, so nothing is guessed from the narration, and all sit in
ONE pakMap item, so pakMap's per-item clear beat never wipes the map when footage comes and goes.

How the map's state survives footage (the plan's `pause_overlays`, default on):
  * the camera cannot move under footage and its drift stops (the engine already does this), so it resumes continuously;
  * the engine freezes the clocks of the map layers while footage is up, so a layer that was mid-animation at entry is in the
    same state when the map returns, and carries on from there;
  * a layer's planned END stays in narration time. A layer that ends at the footage boundary leaves under the dissolve (it is
    hidden by then). A layer whose planned end falls later under the footage is held `return_grace_s` after the map returns
    and then leaves, so the viewer sees the map resume rather than lose a layer they never saw go.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from pakmap.compile import CompileError, CompileResult, compile_rows
from pakmap.schema import COLUMNS, Row

from .plan import EPS, Beat, HybridPlan, Layer, validate_plan

CARD_DEFAULT_ANCHORS = ("tr", "ml", "br")  # where a beat's 1st, 2nd and 3rd card sit when the plan does not say (the title owns the top-left)


@dataclass
class HybridCompile:
    result: CompileResult
    rows: List[Row]
    line_map: Dict[int, str]  # pakMap script row number -> "beat b2 · marker nbo"
    notes: List[str] = field(default_factory=list)

    @property
    def spec(self) -> dict:
        return self.result.spec

    @property
    def report(self):
        return self.result.report


class HybridCompileError(ValueError):
    def __init__(self, problems: List[str], raw: Optional[List[str]] = None):
        super().__init__("; ".join(problems))
        self.problems = problems
        self.raw = raw or []


AMBIENCE_GAIN = 0.5
TRANSITION_GAIN = 0.5


# Tilted 3D terrain (owner, 2026-12-02: livelier map). A map beat whose narration is about the shape of the land gets a
# slow tilt over real elevation (pakmap-engine/page.js), once the camera has landed and well clear of footage.
TERRAIN_WORDS = re.compile(r"\b(mountains?|mount|peaks?|summits?|ridges?|valleys?|canyons?|gorges?|cliffs?|coasts?|coastline|"
                           r"fjords?|volcano(?:es)?|volcanic|glaciers?|slopes?|hills?|highlands?|plateaus?|escarpments?|"
                           r"crater|quarry|quarries|massif|range|alps|andes|himalaya[ns]*|rockies|snowdonia|islands?|peninsula|bay)\b", re.I)
TILT_MIN_S = 4.0        # less still map than this after the camera lands: no tilt
TILT_GAP_S = 12.0       # at least this long between two tilts, so it stays special
TILT_EXAGGERATION = {"country": 3.0, "region": 2.0, "local": 1.4}   # far out, the relief needs more lift to be seen
# a city close-up: a local beat about a built place dives in (zoom 15, about 2 km across) and its OSM buildings rise in 3D
CITY_WORDS = re.compile(r"\b(city|cities|town|towns|village|streets?|downtown|skyline|district|neighbou?rhoods?|squares?|"
                        r"harbou?r|port|capital|buildings?|towers?|skyscrapers?|old town|cent(?:re|er)|suburbs?|blocks?)\b", re.I)
CITY_ZOOM = 15.0


def _place_point(name: str) -> Optional[Tuple[float, float]]:
    """(lon, lat) of a beat's camera place, the city a close-up dives into."""
    if not (name or "").strip():
        return None
    try:
        from pakmap.geo import resolve
        loc = resolve(name, "point")
        return round(float(loc.lon), 5), round(float(loc.lat), 5)
    except Exception:  # noqa: BLE001 - an unknown place: no close-up
        return None


def _tilt_window(plan: HybridPlan, b: Beat, city: bool) -> Tuple[float, float]:
    x = float(plan.setting("dissolve_s"))
    landed = max([c.t + float(c.dur or 0.0) for c in b.camera if c.action in ("fly_to", "push_in", "zoom_in", "zoom_out")] or [b.start])
    # a city close-up flies to its own place as it dives (page.js), so it need not wait for the beat's camera to land
    t_in = b.start + x + 0.3 if city else max(b.start + x + 0.3, landed + 0.2)
    return t_in, b.end - x - 0.3


def _city_target(b: Beat, any_place: bool = False) -> Optional[Tuple[float, float]]:
    """Where a city close-up dives: the beat's own place on a local beat, else (when one is required) a marker's place."""
    names = [b.cam_place] if b.cam_frame == "local" else []
    if any_place:
        marks = [l.place for l in b.layers if l.type == "marker" and l.place]
        names += sorted(marks, key=lambda n: bool(_COORD.match(n)))      # a named place before bare coordinates
    for name in names:
        pt = _place_point(name)
        if pt is not None:
            return pt
    return None


def _city_tilt(t_in, t_out, n, target, zoom: float = CITY_ZOOM) -> Dict[str, float]:
    return {"t_in": round(t_in, 3), "t_out": round(t_out, 3), "pitch": 60.0, "bearing": 0.0,
            "rate": 4.0 if n % 2 == 0 else -4.0, "exaggeration": 1.0, "buildings": True, "zoom": float(zoom), "ramp": 2.4,
            "lon": target[0], "lat": target[1]}


def _terrain_tilt(t_in, t_out, n, frame) -> Dict[str, float]:
    return {"t_in": round(t_in, 3), "t_out": round(t_out, 3), "pitch": 48.0 if n % 2 == 0 else 56.0,
            "bearing": 0.0, "rate": 2.5 if n % 2 == 0 else -2.5, "exaggeration": TILT_EXAGGERATION.get(frame or "region", 2.0)}


REQUIRED_GAP_S = 3.0
DEFAULT_3D_HOLD = 8.0   # a CSV view_3d row with no hold
CSV_3D_MIN_S = 3.0      # a CSV-asked 3D shot shorter than this (no room left in its beat) is left out    # a required 3D shot keeps at least this far from another one


def plan_tilts(plan: HybridPlan) -> List[Dict[str, float]]:
    """The tilt windows: [{t_in, t_out, pitch, bearing, rate, exaggeration}] in video seconds.

    With the 3D view on, every video has at least one tilted 3D terrain shot AND one 3D city close-up (owner, 2026-12-02:
    "3D map and lively map compulsory in each video when 3D is selected"). The narration's land / city words pick the beats
    first; when none matches, the map beat with the most room takes the missing one (a city close-up dives to the beat's
    place or one of its markers)."""
    out: List[Dict[str, float]] = []
    if not plan.setting("view_3d"):          # the 3D view is optional: off = the flat map exactly as before
        return out
    last_end = -1e9
    used = set()
    for i, b in enumerate(plan.beats):        # the beat CSV's own view_3d rows come first, where and when it says
        if b.mode == "footage":
            continue
        for v in b.view3d:
            city = v.kind == "city"
            lo, hi = _tilt_window(plan, b, city)
            t_in = max(lo, float(v.t))
            t_out = min(hi, t_in + float(v.hold or DEFAULT_3D_HOLD))
            t_in, t_out = _free_part(t_in, t_out, out)
            if t_out - t_in < CSV_3D_MIN_S:
                continue
            if city:
                target = _place_point(v.place) if v.place else _city_target(b, any_place=True)
                if target is None:
                    continue
                out.append(_city_tilt(t_in, t_out, len(out), target, float(plan.setting("city_zoom"))))
            else:
                out.append(_terrain_tilt(t_in, t_out, len(out), b.cam_frame))
            used.add(i)
    for i, b in enumerate(plan.beats):
        if any(w["t_in"] < b.end and b.start < w["t_out"] for w in out if i in used):
            continue
        city = (b.cam_frame == "local") and bool(CITY_WORDS.search(b.narration or ""))
        if b.mode == "footage" or not (city or TERRAIN_WORDS.search(b.narration or "")):
            continue
        t_in, t_out = _tilt_window(plan, b, city)
        if t_out - t_in < TILT_MIN_S or t_in - last_end < TILT_GAP_S or any(t_in < w["t_out"] + TILT_GAP_S and w["t_in"] < t_out + TILT_GAP_S for w in out):
            continue
        n = len(out)
        if city:
            if t_out - t_in < TILT_MIN_S + 2.0:     # the dive in and back out needs a little more room
                continue
            target = _place_point(b.cam_place)
            if target is None:                       # no place to dive to: a close-up of wherever the camera is would be wrong
                continue
            out.append(_city_tilt(t_in, t_out, n, target, float(plan.setting("city_zoom"))))
        else:
            out.append(_terrain_tilt(t_in, t_out, n, b.cam_frame))
        used.add(i)
        last_end = t_out
    _require(plan, out, used, city=True)
    _require(plan, out, used, city=False)
    out.sort(key=lambda w: w["t_in"])
    return out


def _free_part(t_in: float, t_out: float, taken: List[Dict[str, float]]) -> Tuple[float, float]:
    """The longest part of [t_in, t_out] at least REQUIRED_GAP_S clear of every 3D shot already planned."""
    parts = [(t_in, t_out)]
    for w in taken:
        lo, hi = w["t_in"] - REQUIRED_GAP_S, w["t_out"] + REQUIRED_GAP_S
        parts = [q for a, b in parts for q in ((a, min(b, lo)), (max(a, hi), b)) if q[1] > q[0]]
    return max(parts, key=lambda q: q[1] - q[0], default=(t_in, t_in))


def _require(plan: HybridPlan, out: List[Dict[str, float]], used: set, city: bool) -> None:
    """Add the missing kind of 3D shot in the free stretch of map with the most room (a long beat can hold both kinds)."""
    if any(bool(w.get("buildings")) == city for w in out):
        return
    best = None
    for i, b in enumerate(plan.beats):
        if b.mode == "footage":
            continue
        t_in, t_out = _free_part(*_tilt_window(plan, b, city), out)
        if t_out - t_in < TILT_MIN_S + (2.0 if city else 0.0):
            continue
        target = _city_target(b, any_place=True) if city else None
        if city and target is None:
            continue
        named = city and any(l.type == "marker" and l.place and not _COORD.match(l.place) for l in b.layers)
        score = (named, t_out - t_in)        # a city close-up prefers a beat that names a real place
        if best is None or score > best[0]:
            best = (score, i, t_in, t_out, target)
    if best is None:
        return
    _score, i, t_in, t_out, target = best
    b = plan.beats[i]
    out.append(_city_tilt(t_in, t_out, len(out), target, float(plan.setting("city_zoom"))) if city else _terrain_tilt(t_in, t_out, len(out), b.cam_frame))
    used.add(i)


_COORD = re.compile(r"^\s*-?\d+(?:\.\d+)?\s*,\s*-?\d+(?:\.\d+)?\s*$")


def spec_extra(plan: HybridPlan) -> dict:
    # media_lazy: video clips are cut into frames when needed and deleted when done, so the disk use does not grow with the length of the video
    # ambience / transition trims (owner, 2026-11-25: Hybrid's ambience and transition whooshes too loud): about -6 dB each,
    # Hybrid only (pakMap and StarMap keep the shared levels)
    tilts = plan_tilts(plan)
    return {"hybrid": {"pause_overlays": bool(plan.setting("pause_overlays")), "ambience_gain": AMBIENCE_GAIN, "transition_gain": TRANSITION_GAIN,
                       **({"tilts": tilts} if tilts else {})},   # no tilt: the spec is exactly what it was before
            "media_lazy": True,
            **({"imagery": {"providers": ["nasa_bluemarble_bathymetry", "eox_s2cloudless_2016", "usgs_imagery"]}}
               if plan.setting("street_imagery") else {}),   # off: the spec is exactly what it was before
            "narration_script": " ".join(b.narration.strip() for b in plan.beats if b.narration.strip())}   # read by pakmap.compile to plan the graphics; never reaches the spec


def layer_end(plan: HybridPlan, beat: Beat, lay: Layer, notes: Optional[List[str]] = None) -> float:
    """The narration second a layer leaves, from its `until` / `hold`, adjusted for footage as described above."""
    d, grace = float(plan.setting("dissolve_s")), float(plan.setting("return_grace_s"))
    u = lay.until
    if lay.hold is not None and u == "beat_end":
        end = lay.t + lay.hold
    elif isinstance(u, (int, float)):
        end = float(u)
    elif u == "end":
        end = plan.duration
    elif u == "after_footage":
        i = plan.beats.index(beat)
        later = plan.beats[i + 1:]
        foot = next((k for k, b in enumerate(later) if b.mode == "footage"), None)
        nxt = next((b for b in later[foot + 1:] if plan.is_map_mode(b)), None) if foot is not None else None   # map or map_footage
        if foot is None:
            end = beat.end            # no footage follows, so there is nothing to carry the layer across: it leaves with its beat (never held to the end of the video)
        else:
            end = nxt.end if nxt is not None else plan.duration
    else:
        end = beat.end
    end = min(end, plan.duration)
    windows = plan.footage_windows()
    for k, (fs, fe) in enumerate(windows):
        if lay.t < fs - EPS and fs - EPS < end <= fe + EPS:
            if end <= fs + d + EPS:
                end = fs + d  # leaves under the dissolve-in, hidden by the time it goes
            else:
                nxt_start = windows[k + 1][0] if k + 1 < len(windows) else plan.duration
                held = min(fe + grace, nxt_start, plan.duration)
                if notes is not None:
                    notes.append(f"layer {lay.id}: its planned end ({end:g}s) falls under footage ({fs:g}-{fe:g}s); it is held until {held:g}s, just after the map returns")
                end = held
            break
    return end


def beat_window(plan: HybridPlan, beat: Beat) -> Tuple[float, float]:
    """When a footage beat's footage is on screen, dissolves included (see HybridPlan.footage_windows)."""
    windows = [b for b in plan.beats if b.mode == "footage"]
    return plan.footage_windows()[windows.index(beat)]


def _clip_spans(plan: HybridPlan, beat: Beat) -> List[Tuple[float, float]]:
    n, x = len(beat.clips), float(plan.setting("dissolve_s"))
    start, end = beat_window(plan, beat)
    D = end - start
    if n == 1:
        return [(start, end)]
    if all(c.dur for c in beat.clips):
        spans, t = [], start
        for c in beat.clips:
            spans.append((t, t + float(c.dur)))
            t += float(c.dur) - x
        spans[-1] = (spans[-1][0], end)
        return spans
    L = (D + (n - 1) * x) / n
    return [(start + i * (L - x), start + i * (L - x) + L) for i in range(n - 1)] + [(start + (n - 1) * (L - x), end)]


def _bottom_band(lay: Layer) -> bool:
    """A caption (centred along the bottom) and a stat chip in a bottom corner share the same strip of the screen."""
    return lay.type == "caption" or (lay.type == "stat" and (lay.anchor or "br") in ("br", "bl"))


_CORNER_BOX = {"br": (0.66, 1.0, 0.68, 1.0), "bl": (0.0, 0.34, 0.68, 1.0), "tr": (0.66, 1.0, 0.0, 0.30), "tl": (0.0, 0.34, 0.15, 0.42),
               "bc": (0.2, 0.8, 0.8, 1.0)}   # (x0, x1, y0, y1) as fractions of the frame: where each text anchor draws


def _focus_box(plan: HybridPlan, beat: Beat, camera: Optional[Tuple[str, str]]) -> Optional[Tuple[float, float, float, float]]:
    """Where the places this map beat is about sit on screen (x0, x1, y0, y1 as fractions of the frame), given the camera it ends on."""
    from pakmap.geo import GeoError, merc_y, view_for

    from .geo import resolve
    from .validate import focus_refs

    refs = focus_refs(beat)
    if not refs or not camera or not camera[0]:
        return None
    try:
        cam = resolve(camera[0], "area")
        clon, clat, z = view_for(cam, camera[1] or "region")
        locs = [resolve(r, "area") for r in refs[:8]]
    except GeoError:
        return None
    scale = 512.0 * 2 ** z
    cy = merc_y(clat)
    xs, ys = [], []
    for loc in locs:
        w, s_, e, n = loc.bbox
        xs += [0.5 + (w - clon) / 360.0 * scale / 1920.0, 0.5 + (e - clon) / 360.0 * scale / 1920.0]
        ys += [0.5 + (merc_y(n) - cy) * scale / 1080.0, 0.5 + (merc_y(s_) - cy) * scale / 1080.0]
    return max(0.0, min(xs)), min(1.0, max(xs)), max(0.0, min(ys)), min(1.0, max(ys))


def clear_anchor(anchor: str, focus: Optional[Tuple[float, float, float, float]], kind: str) -> str:
    """The anchor itself when its chip would not sit on the focus place, else the nearest corner that does not. A chip over the very
    place the narration is about hides it; with no corner free the anchor stays."""
    if focus is None:
        return anchor

    def hits(a: str) -> bool:
        x0, x1, y0, y1 = _CORNER_BOX.get(a, (0, 0, 0, 0))
        return focus[0] < x1 and focus[1] > x0 and focus[2] < y1 and focus[3] > y0

    if not hits(anchor):
        return anchor
    order = ("bc", "tl", "tr") if kind == "caption" else ("br", "bl", "tr", "tl")
    for a in order:
        if a != anchor and not hits(a):
            return a
    return anchor


def text_collisions(plan: HybridPlan, beat: Beat, notes: Optional[List[str]] = None) -> Dict[str, Dict[str, Any]]:
    """Layers that would be drawn on top of each other: {layer id: {"end": seconds} or {"anchor": "tr"}}. The earlier one leaves just before
    the later one arrives when it has had time to be read; otherwise a stat chip moves to the top-right corner."""
    spans = sorted(((lay, layer_end(plan, beat, lay)) for lay in beat.layers if lay.type in ("stat", "caption") and _bottom_band(lay)),
                   key=lambda p: p[0].t)
    out: Dict[str, Dict[str, Any]] = {}
    for i, (first, f_end) in enumerate(spans):
        for second, _s_end in spans[i + 1:]:
            if second.t >= out.get(first.id, {}).get("end", f_end) - EPS:
                continue
            if first.type == "stat" and second.type == "stat" and (first.anchor or "br") != (second.anchor or "br"):
                continue  # one in each corner: they sit side by side
            end = out.get(first.id, {}).get("end", f_end)
            if second.t - first.t >= 2.0:
                out[first.id] = {"end": round(second.t - 0.25, 3)}
                if notes is not None:
                    notes.append(f"layer {first.id} leaves {end - second.t + 0.25:g}s early so it does not sit on top of {second.id}")
            else:
                mover = first if first.type == "stat" else second if second.type == "stat" else None
                if mover is not None and mover.id not in out:
                    out[mover.id] = {"anchor": "tr"}
                    if notes is not None:
                        notes.append(f"layer {mover.id} moves to the top-right corner so it does not sit on top of {(second if mover is first else first).id}")
    return out


def plan_to_rows(plan: HybridPlan) -> Tuple[List[Row], Dict[int, str], List[str]]:
    problems = validate_plan(plan)
    if problems:
        raise HybridCompileError(problems)
    rows: List[Row] = []
    line_map: Dict[int, str] = {}
    notes: List[str] = []
    x = float(plan.setting("dissolve_s"))

    def add(label: str, **kw: Any) -> Row:
        row = Row(line=len(rows) + 2, item_no=1, **kw)
        rows.append(row)
        line_map[row.line] = label
        return row

    def fill_template(beat: Beat, lay: Layer, kw: Dict[str, Any]) -> bool:
        """The row fields of a template layer (a map beat's or a footage beat's). False when the graphic cannot be made: it is left out and said."""
        import gfx_templates

        tp = dict(lay.params)
        tid = lay.kind or tp.get("template", "")
        tp["template"] = tid
        if lay.text and "text" not in tp:
            tp["text"] = lay.text
        fields = {"label": lay.label, "sub": lay.sub, "text": tp.get("text", ""), "value_from": lay.value_from, "value_to": lay.value_to,
                  "format": lay.format, "rows": tp.get("rows"), "values": tp.get("values"), "labels": tp.get("labels")}
        why = gfx_templates.problem(tid, fields, tp.get("slots"), has_geo=bool(lay.places or lay.place))
        if why:      # never a stop: a graphic that cannot be made is left out and said
            notes.append(f"beat {beat.id}: graphic {lay.id} left out: {why}")
            return False
        kw.update(geo_ref=";".join(lay.places) if lay.places else lay.place, label_text=lay.label, sub_text=lay.sub,
                  value_from=lay.value_from, value_to=lay.value_to, value_format=lay.format, params=tp)
        return True

    prev_footage_end: Optional[float] = None  # when the previous beat was footage: where its last clip ends
    cam_now: Optional[Tuple[str, str]] = None  # where the camera is looking as each beat ends
    for beat in plan.beats:
        if plan.is_map_mode(beat):
            prev_footage_end = None
            for c in beat.camera:
                if c.place:
                    cam_now = (c.place, c.frame or "region")
            focus = _focus_box(plan, beat, cam_now)
            for c in beat.camera:
                params = {"zoom_delta": c.zoom_delta} if c.zoom_delta is not None else {}
                add(f"beat {beat.id} · camera {c.action}", layer_type="camera", layer_id=f"{beat.id}_cam_{c.action}_{len(rows)}", camera_action=c.action,
                    t_start=0.0 if c.action == "start" else c.t, geo_ref=c.place, frame=c.frame, camera_dur=c.dur, params=params)
            clash = text_collisions(plan, beat, notes)
            for lay in beat.layers:
                end = clash.get(lay.id, {}).get("end") or layer_end(plan, beat, lay, notes)
                kw: Dict[str, Any] = dict(layer_type=lay.type, layer_id=lay.id, t_start=lay.t, t_end=end, params=dict(lay.params))
                label = f"beat {beat.id} · {lay.type} {lay.id}"
                if lay.type == "hud_title":
                    kw.update(label_text=lay.label, sub_text=lay.sub)
                elif lay.type in ("marker", "zone_label"):
                    kw.update(geo_ref=lay.place, label_text=lay.label, sub_text=lay.sub, color_role=lay.role)
                elif lay.type == "fill":
                    kw.update(geo_ref=lay.place, color_role=lay.role or "subject")
                elif lay.type == "line":
                    kw.update(geo_ref=";".join(lay.places), line_kind=lay.kind)
                elif lay.type == "stat":
                    fmt, sub = stat_text(lay.format or "#,##0", lay.sub)
                    kw.update(value_from=lay.value_from, value_to=lay.value_to, value_format=fmt, sub_text=sub, anchor=clear_anchor(clash.get(lay.id, {}).get("anchor") or lay.anchor or "br", focus, "stat"))
                elif lay.type == "caption":
                    kw.update(label_text=lay.text, sub_text=lay.sub, anchor=clear_anchor(lay.anchor or "bc", focus, "caption"))
                elif lay.type == "template":
                    if not fill_template(beat, lay, kw):
                        continue
                add(label, **kw)
            cards = beat.cards  # MAP+FOOTAGE: the map says where, photo cards show what it looks like (up to MAX_CARDS, in different corners)
            landed = max([c.t + (c.dur or 0.0) for c in beat.camera if c.action == "fly_to"] or [0.0]) + 0.25
            for k, sp in enumerate(cards):
                # a card follows the map from the place it first appears: born during a camera fly-in it is dragged off the screen,
                # so it waits for the camera to arrive (unless that would leave it no time to be read)
                if sp.t is not None:
                    t0 = sp.t
                elif k == 0:
                    t0 = min(beat.start + 1.0, beat.end - 2.0)
                else:
                    t0 = beat.start + (beat.end - beat.start) * k / len(cards)  # the others are spread over the beat
                if t0 < landed and beat.end - landed - 0.4 >= 1.5:
                    t0 = landed
                room = beat.end - t0 - 0.4
                if room < 2.0 and beat.end - beat.start - 0.4 >= 2.0:
                    # spoken in the last words of its beat: it comes up a little earlier so it can be seen, not refused
                    t0 = max(beat.start + 0.2, beat.end - 0.4 - 2.0)
                    notes.append(f"beat {beat.id}: photo card {k + 1} was brought forward to {t0:.1f}s so it stays on screen for at least 2 seconds")
                    room = beat.end - t0 - 0.4
                hold = min(sp.hold if sp.hold else 6.0, room)
                if hold < 1.0:
                    raise HybridCompileError([f"beat {beat.id}: no room for its " + (f"photo card {k + 1}" if len(cards) > 1 else "supporting card") + f" ({room:.1f}s left after it would appear)"])
                anchor = sp.anchor or CARD_DEFAULT_ANCHORS[k % len(CARD_DEFAULT_ANCHORS)]
                add(f"beat {beat.id} · supporting card" + (f" {k + 1}" if k else ""), layer_type="pip", layer_id=f"{beat.id}_support" + (f"{k + 1}" if k else ""),
                    t_start=t0, t_end=t0 + hold, asset_path=sp.asset, geo_ref=sp.place, label_text=sp.label, anchor=anchor, params={})
        else:
            spans = _clip_spans(plan, beat)
            if prev_footage_end is not None:  # footage straight after footage: the first clip dissolves in over the last one, never over the map
                spans[0] = (min(spans[0][0], prev_footage_end - x), spans[0][1])
            for k, (clip, (a, b)) in enumerate(zip(beat.clips, spans)):
                if b - a < 2 * x - EPS and len(beat.clips) > 1:
                    raise HybridCompileError([f"beat {beat.id}: clip {k + 1} would be on screen for only {b - a:.2f}s, shorter than its two {x:g}s dissolves; use fewer or shorter-overlap clips"])
                params: Dict[str, Any] = {"dissolve_s": x}
                if plan.setting("cover_ui") and not beat.keep_overlays:
                    params["cover_ui"] = True
                handed_over = k > 0 or prev_footage_end is not None
                if handed_over:
                    params["xfade_prev"] = True
                # a picture drifts slowly, a video does not: "auto" lets the renderer decide from the file actually fetched (the user may
                # have changed a clip's source to a still, or attached a local picture, after the plan was made)
                params["kenburns"] = True if clip.kenburns else "auto"
                params["fit"] = "slow"   # a clip shorter than its slot plays slower to cover it, then back and forth: never a hard restart (the engine decides from the real file)
                if clip.loop or is_video_asset(clip.asset):
                    params["loop"] = True  # a clip shorter than its slot repeats instead of freezing on its last frame (no effect on a longer one)
                # No transition sound unless the beat asks for one: a dissolve is not an event to announce (and a clip handing over to the next never is)
                sfx = (beat.transition_sound or "none") if not handed_over else "none"
                add(f"beat {beat.id} · footage clip {k + 1}", layer_type="media_full", layer_id=f"{beat.id}_c{k + 1}", t_start=a, t_end=b, asset_path=clip.asset, params=params, sfx=sfx)
            prev_footage_end = spans[-1][1]
            for lay in beat.layers:   # template graphics over the clip: drawn above the footage (over_footage), on the narration's time, leaving with the beat
                import gfx_templates

                t0 = lay.t
                if beat.end - 0.2 - t0 < 2.0 and beat.end - beat.start - 0.2 >= 2.0:
                    t0 = max(beat.start + 0.05, beat.end - 0.2 - 2.0)    # spoken in the last words of the clip: a little earlier so it can be read
                    notes.append(f"beat {beat.id}: graphic {lay.id} was brought forward to {t0:.1f}s so it stays on screen for at least 2 seconds")
                natural = float(gfx_templates.get(lay.kind or lay.params.get("template", "")).get("hold", 5))
                until = float(lay.until) if isinstance(lay.until, (int, float)) else None
                end = min(until if until is not None else t0 + (lay.hold if lay.hold else natural), beat.end - 0.2)
                kw = dict(layer_type="template", layer_id=lay.id, t_start=t0, t_end=end, params={})
                if not fill_template(beat, lay, kw):
                    continue
                kw["params"] = {**kw["params"], "over_footage": True}
                add(f"beat {beat.id} · template {lay.id} (over the footage)", **kw)
    for t0, bed in ambience_beds(plan):
        add(f"plan · ambience {bed}", layer_type="sound", layer_id=f"amb_{int(t0)}", t_start=t0, ambience=bed)
    # the always-on drift (what makes the map feel alive between camera moves)
    add("plan · camera drift", layer_type="camera", layer_id="drift", camera_action="drift", t_start=0.0, params={"pct_per_s": float(plan.setting("drift_pct_per_s")), "heading_deg": 60})
    return rows, line_map, notes


# What each beat is about -> the ambience bed under it (pakmap.sounds ids, the louder What If-tuned beds: the quiet pakMap ones sit near -40 dBFS and are not heard).
# Whole words only (plural s/es allowed): "rain" must not hit terrain, Ukraine or train, "river" not drivers, "sea" not overseas or season.
AMBIENCE_TOPICS = (
    ("wi_cold", ("ice", "icy", "glacier", "snow", "polar", "arctic", "antarctic", "frozen", "frost", "tundra", "permafrost")),
    ("wi_water", ("ocean", "sea", "lake", "river", "rain", "rainfall", "coast", "coastline", "bay", "wave", "reef", "water", "waterfall", "shore",
                  "creek", "estuary", "swamp", "wetland")),
    ("wi_wind", ("desert", "dust", "storm", "arid", "wind", "outback", "dune", "salt flat", "salt lake", "drought", "bushfire", "wildfire")),
    ("wi_space", ("space", "orbit", "asteroid", "meteor", "planet", "the moon", "galaxy", "solar system", "comet")),
)
AMBIENCE_DEFAULT = "wi_planet"
AMBIENCE_MIN_HITS = 2           # one passing mention ("the river town", "by sea") is not what the beat is about: it stays on the calm default
AMBIENCE_MIN_RUN_S = 12.0       # a topic spoken for less than this (one short beat) never takes the sound over
AMBIENCE_MIN_STRETCH_S = 25.0   # a bed plays at least this long before another takes over: the topic of one short beat never flaps the sound
_TOPIC_RES: Dict[str, Any] = {}


def _topic_re(bed: str, words: Tuple[str, ...]):
    import re

    if bed not in _TOPIC_RES:
        _TOPIC_RES[bed] = re.compile(r"\b(?:" + "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in words) + r")(?:s|es)?\b")
    return _TOPIC_RES[bed]


def _beat_topic(beat: Beat) -> str:
    """The bed this beat is about, or "" (calm default). Clip file names are not read: a folder called Waterloo or Rainbow is no topic."""
    text = " ".join([beat.narration, beat.purpose, beat.geo_intent, beat.footage_intent]).lower()
    best, hits = "", AMBIENCE_MIN_HITS - 1
    for bed, words in AMBIENCE_TOPICS:
        n = len(_topic_re(bed, words).findall(text))
        if n > hits:
            best, hits = bed, n
    return best


def ambience_beds(plan: HybridPlan) -> List[Tuple[float, str]]:
    """[(start_s, bed id)]: a quiet bed under the whole video that follows the beats' subject (cold, water, wind, space, otherwise a calm drone).
    Beats with no clear subject go back to the calm drone, so a water bed lasts only while the narration is about water.
    Turned off by the plan setting "ambience": false. Hybrid used to have none, so footage stretches and quiet narration had nothing under them."""
    if not plan.beats or plan.settings.get("ambience", True) is False:
        return []
    runs: List[List[Any]] = []   # [start, end, bed]: consecutive beats with the same subject
    for beat in plan.beats:
        bed = _beat_topic(beat) or AMBIENCE_DEFAULT
        if runs and runs[-1][2] == bed:
            runs[-1][1] = beat.end
        else:
            runs.append([beat.start, beat.end, bed])
    out: List[Tuple[float, str]] = []
    for start, end, bed in runs:
        if not out:
            out.append((0.0, bed))
        elif bed != out[-1][1] and end - start >= AMBIENCE_MIN_RUN_S and start - out[-1][0] >= AMBIENCE_MIN_STRETCH_S:
            out.append((round(start, 2), bed))
    return out


STAT_UNIT_MAX = 6   # the number is drawn at 86 px and the chip is as wide as number + unit text: a unit longer than this goes to the small line


def stat_text(fmt: str, sub: str) -> Tuple[str, str]:
    """'0.0 MILLION YEARS AGO' + sub 'FIRST ERUPTIONS' -> ('0.0', 'MILLION YEARS AGO · FIRST ERUPTIONS'): long words after the number would make a chip over a
    thousand pixels wide. Short units (KM, %, M, °C) stay beside the number; a prefix is never touched."""
    import re

    m = re.search(r"[#0,]*0(?:\.0+)?", fmt)
    if not m:
        return fmt, sub
    tail = fmt[m.end():]
    words = tail.strip()
    if len(words) <= STAT_UNIT_MAX:
        return fmt, sub
    return fmt[:m.end()], f"{words} · {sub}" if sub else words


def is_video_asset(asset: str) -> bool:
    a = (asset or "").strip().lower()
    return a.split(":", 1)[0] in ("stock_video", "flow_video", "youtube_video") or a.endswith((".mp4", ".mov", ".webm", ".mkv", ".m4v"))


def longest_slot(plan: HybridPlan) -> float:
    """The longest time any single footage clip is on screen: how much footage a provider should be asked for."""
    longest = 0.0
    for b in plan.beats:
        if b.mode == "footage" and b.clips:
            longest = max(longest, max(e - s for s, e in _clip_spans(plan, b)))
    return longest


def rows_to_csv(rows: List[Row]) -> str:
    """The compiled pakMap script (what pakmap.schema.parse_csv reads back), for the work folder and for the pakMap generator."""
    import csv
    import io

    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(COLUMNS)
    for r in rows:
        cells = []
        for col in COLUMNS:
            v = getattr(r, col, "")
            if col == "params":
                v = json.dumps(v, ensure_ascii=False, separators=(",", ":")) if v else ""
            cells.append("" if v is None else (f"{v:g}" if isinstance(v, float) else str(v)))
        w.writerow(cells)
    return out.getvalue()


def explain(plan_line_map: Dict[int, str], messages: List[str]) -> List[str]:
    """Replace 'row N' in a compiler message by the beat/layer it came from."""
    import re

    out = []
    for m in messages:
        mm = re.match(r"^(renderer rule: )?row (\d+): (.*)$", str(m), re.S)
        if mm and int(mm.group(2)) in plan_line_map:
            out.append(f"{plan_line_map[int(mm.group(2))]}: {mm.group(3)}")
        else:
            out.append(str(m))
    return out


def compile_plan(plan: HybridPlan, *, base_dir: "str | Path | None" = None, watermark: Optional[dict] = None, width: int = 1920, height: int = 1080, fps: int = 30,
                 validate: bool = True, media_map: Optional[Dict[Any, Optional[str]]] = None) -> HybridCompile:
    rows, line_map, notes = plan_to_rows(plan)
    try:
        res = compile_rows(rows, [], duration=plan.duration, width=width, height=height, fps=fps, base_dir=base_dir, watermark=watermark, validate=validate,
                           media_map=media_map, spec_extra=spec_extra(plan))
    except CompileError as exc:
        raise HybridCompileError(explain(line_map, exc.report.errors), exc.report.errors) from exc
    res.report.warnings[:] = explain(line_map, res.report.warnings)
    return HybridCompile(res, rows, line_map, notes)
