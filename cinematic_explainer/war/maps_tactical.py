"""War Documentary tactical / political explainer maps: a deterministic PIL renderer built on maps.py (same projection, camera maths, label
placement and Natural Earth data; no new mapping engine, no network). TACTICAL_CARDS = {"tac_map": ..., "tac_route": ...}, both full-frame opaque.

Two looks (params["theme"]):
  "tactical"  dark charcoal map, thin country outlines, no fills, faint graticule (default)
  "political" flat navy / crimson schematic country fill with the same graticule and outlines (fills default to Ukraine blue, Russia red)

tac_map params (all optional):
  places   [str | {id|name, lat?, lon?, label?, kind: pin|ring|zone, colour: white|red|blue|amber, start?}]
           a name is resolved from the war catalogue, then the gazetteer, then a small built-in list of well known towns; `lat`/`lon` given by the
           caller are used as given. A place that cannot be resolved (or that is an area such as a country or a sea) is SKIPPED and listed in
           params["_skipped"]; nothing is guessed. `zone` is a dashed highlight circle, never a crosshair.
  routes   [{from, to, style: dashed_blue|dashed_red|arrow|advance|strike|retreat, colour?, label?, start?, length?}]  between two resolvable
           places only (advance: broad tapered arrow with flowing chevrons; strike: high arc, projectile, impact flash; retreat: pale dashes); the label chip always
           carries ILLUSTRATIVE (a route is a drawing between two named places, not a track)
  glyphs   [{place, kind: drone|explosion|ring|swarm, heading_to?: place, dx?, dy?, start?}]  small symbols at a named place; use only
           for what the narration states. `swarm`: a few small arrows flying in toward the place (drones named by the narration)
  focus    [place | [place, ...], ...]   camera steps: one frame per entry, the camera pushes/pans between them over the card
           (without focus the camera frames every resolved place; without places, `frame` (maps.py presets) or Ukraine)
  frame, theme, fills [{name|iso3, role: blue|red|neutral|gold|teal|brown|purple|pink|green|orange|slate, start?}], graticule (bool),
           badge (text; never empty). A fill with `start` > 0 fades in at that time (the country lights up when it is named);
           country_roles() gives every country one colour for a whole video (Russia red, Ukraine blue, Belarus brown, the rest in order)
  chips    [{title, sub?, variant: dark|red|blue|white, start?, group?}]   note chips stacked on the right; with `group`, only the latest
           group that has started is shown, so the stack clears and builds again
  focus    may also hold {"country": name|iso3}: the camera frames that country's mainland
  focus_times [s, ...]  when each focus step begins (narration sync); without it the steps share the card evenly
  close_steps [bool, ...]  per focus step: True zooms in close (CLOSE_SPAN_DEG) on that step's single town
  regions  [{name, colour?, start?}]  an oblast / region tinted and outlined when the narration names it (no control claim)
  fills with start > 0 also colour a country on the tactical look, at the moment it is named, and its flag pops in on it
           (exact stripe flags only; flags: False turns them off)
  context_fill  political look only: land that is not a named country is drawn lighter than the sea (the plan's thin-map repair sets it)
  t_offset, total_dur   one long map split around other cards: each piece renders at t + t_offset of a map total_dur long, so markers,
           cards and camera carry on instead of starting again
tac_route params: from, to, label?, style?, theme?  (frames both places, draws one illustrative route and a straight-line distance panel)

Honesty: no frontline, unit position or event is ever drawn from nothing; the badge ILLUSTRATIVE MAP - APPROXIMATE POSITIONS is always on.
"""

from __future__ import annotations

from pathlib import Path

import os

import logging
import math
from collections import OrderedDict
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw

from . import geo_data as G
from . import map_fx as FX
from . import frontline as FL
from . import map_events as ME
from . import maps as MP
from . import motion as M
from . import relief as RL
from . import stickers as ST
from . import tokens as T
from .. import look as L

log = logging.getLogger("cinematic_explainer.war.maps_tactical")

W, H = T.W, T.H
SS = 2
BADGE_DEFAULT = "ILLUSTRATIVE MAP – APPROXIMATE POSITIONS"
FL_BADGE = "SOURCED CONTROL MAP · NOT LIVE · PLACES APPROXIMATE"
CTL_BADGE = "ILLUSTRATIVE MAP · AS DESCRIBED IN THE NARRATION · AREAS APPROXIMATE"

BG = (21, 23, 27, 255)
GRID = (64, 70, 80, 255)
GRID_SQ = (46, 52, 62, 255)
OUTLINE = (128, 136, 148, 255)
LAND_T = (31, 34, 40, 255)
WHITE = (242, 242, 240, 255)
RED = (228, 58, 68, 255)
BLUE = (86, 152, 236, 255)
AMBER = (246, 196, 52, 255)
POL_BLUE = (30, 66, 150, 255)
POL_RED = (152, 34, 56, 255)
POL_NEUTRAL = (36, 40, 48, 255)
POL_EDGE = {"blue": (92, 132, 214, 255), "red": (222, 96, 112, 255), "neutral": OUTLINE}
POL_FILL = {"blue": POL_BLUE, "red": POL_RED, "neutral": POL_NEUTRAL, "a": POL_RED, "b": POL_BLUE,
            "gold": (150, 118, 26, 255), "teal": (26, 116, 104, 255), "brown": (112, 74, 44, 255), "purple": (88, 66, 150, 255),
            "pink": (150, 80, 124, 255), "green": (62, 112, 52, 255), "orange": (164, 88, 32, 255), "slate": (70, 96, 118, 255)}
FIXED_ROLES = {"RUS": "red", "UKR": "blue", "BLR": "brown"}
ROLE_ORDER = ("gold", "teal", "purple", "pink", "green", "orange", "slate")


def country_roles(names: Sequence[str], assigned: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """{ISO3: colour role} for the countries named, in order of first mention: Russia red, Ukraine blue, Belarus brown, the others take the
    next free colour. Pass the same `assigned` dict for a whole video so a country keeps its colour from map to map. Unknown names are skipped."""
    out = assigned if assigned is not None else {}
    for nm in names:
        f = G.find_country(str(nm))
        if f is None or f.iso in out:
            continue
        if f.iso in FIXED_ROLES:
            out[f.iso] = FIXED_ROLES[f.iso]
            continue
        used = set(out.values())
        free = [r for r in ROLE_ORDER if r not in used]
        out[f.iso] = free[0] if free else ROLE_ORDER[len(out) % len(ROLE_ORDER)]
    return out
COLOURS = {"white": WHITE, "red": RED, "blue": BLUE, "amber": AMBER}

# Well known towns the catalogue and gazetteer do not hold yet (approximate town-centre coordinates; lat, lon).
EXTRA_PLACES: Dict[str, Tuple[float, float]] = {
    "kupiansk": (49.71, 37.62), "sudzha": (51.19, 35.27), "ryazan": (54.63, 39.74), "lyman": (48.99, 37.80), "ukhta": (63.57, 53.68),
    "tuapse": (44.10, 39.07), "vovchansk": (50.29, 36.94), "kostiantynivka": (48.53, 37.71), "chasiv yar": (48.59, 37.83),
    "zaporizhzhia": (47.84, 35.14), "orsk": (51.20, 58.57), "saratov": (51.53, 46.03), "engels": (51.48, 46.12), "yeysk": (46.71, 38.27),
}
_AREA_TYPES = ("country", "sea", "region", "area", "state")


# ---------------------------------------------------------------------------------------------------------------- places
def _key(s: Any) -> str:
    return " ".join(str(s or "").lower().replace("-", " ").split())


def resolve_place(ref: Any) -> Tuple[Optional[Dict[str, Any]], str]:
    """({name, lat, lon, approximate}, '') or (None, reason). Never guesses: unknown, ambiguous and area-type names give a reason."""
    if isinstance(ref, dict):
        name = str(ref.get("name") or ref.get("id") or ref.get("label") or "").strip()
        try:
            if ref.get("lat") is not None and ref.get("lon") is not None:
                return {"name": name or "place", "lat": float(ref["lat"]), "lon": float(ref["lon"]), "approximate": True}, ""
        except (TypeError, ValueError):
            return None, "unusable coordinates"
    else:
        name = str(ref or "").strip()
    if not name:
        return None, "no name"
    site = ME.find_site(name)                                            # a strategic site is more specific than the town it is near
    if site:
        return {"name": site["name"], "lat": float(site["lat"]), "lon": float(site["lon"]), "approximate": True, "site": site.get("type", "")}, ""
    try:
        from . import catalog as C

        for m in C.find_place(name):
            e = m.entry
            if e and m.confidence == "exact" and _key(name) in {_key(a) for a in [e.get("name"), e.get("id")] + list(e.get("aliases") or [])}:
                if str(e.get("type") or "") in _AREA_TYPES or e.get("lat") is None:
                    return None, f"{e.get('name')} is an area, not a point"
                return {"name": str(e["name"]), "lat": float(e["lat"]), "lon": float(e["lon"]), "approximate": bool(e.get("approximate"))}, ""
    except Exception as exc:  # the catalogue must never stop a render
        log.debug("catalogue lookup failed: %s", exc)
    ll = G.gazetteer(name)
    if ll:
        return {"name": name, "lat": ll[0], "lon": ll[1], "approximate": False}, ""
    ex = EXTRA_PLACES.get(_key(name))
    if ex:
        return {"name": name.title() if name.islower() else name, "lat": ex[0], "lon": ex[1], "approximate": True}, ""
    return None, "unknown place"


def _T(params: dict, kind: str, i: int, default: float) -> float:
    """Start time (s from card start) of the i-th element of a kind: params["times"][kind][i] when given (narration sync), else the default."""
    try:
        v = (params.get("times") or {}).get(kind)
        return float(v[i]) if v is not None and i < len(v) else float(default)
    except (TypeError, ValueError, IndexError):
        return float(default)


def _after_places(params: dict) -> float:
    """When the last marker has landed: routes, glyphs and chips follow it (region first, then markers, then route, then notes)."""
    n = len([p for p in (params.get("places") or []) if p])
    return 0.8 + 0.3 * max(0, n - 1) + 0.35


def _chip_defaults(params: dict) -> List[dict]:
    """Chips with their start times filled in: after the last route has drawn (or after the markers when there is no route)."""
    chips = [dict(c) for c in (params.get("chips") or []) if isinstance(c, dict)]
    n_routes = len([r for r in (params.get("routes") or []) if isinstance(r, dict)])
    base = _after_places(params) + (0.3 + 0.7 * max(0, n_routes - 1) + 1.2 if n_routes else 0.0) + 0.2
    for i, c in enumerate(chips):
        if "start" not in c:
            c["start"] = _T(params, "chips", i, base + 0.45 * i)
    return chips


def _find_region(name: str) -> Any:
    """A country (ISO3 or name) or an oblast / region of the theatre by name; None when unknown (nothing is guessed)."""
    if not name.strip():
        return None
    f = G.find_country(name)
    if f is not None:
        return f
    k = G._norm(name)
    for a in G.theatre_admin1():
        if G._norm(a.name) == k or any(G._norm(x) == k for x in a.alts):
            return a
    return None


def _route_end(ref: Any, get: Any) -> Optional[Dict[str, Any]]:
    """A route end: a place, or a country the sentence moves from / to ("from Belarus toward Kyiv"): its label point (approximate)."""
    if isinstance(ref, str) and ref.strip() and resolve_place(ref)[0] is None:
        f = G.find_country(ref)
        if f is not None:
            lon, lat = f.centroid
            if f.iso == "RUS":                          # Russia's centroid is in Siberia: its European side is where it borders the theatre
                lon, lat = 38.5, 53.5
            return {"name": f.name, "lat": float(lat), "lon": float(lon), "approximate": True}
    return get(ref, "route end")


def _gather(params: dict) -> Dict[str, Any]:
    """Resolve everything the card names once: places, routes, glyphs, focus steps, skipped list. Pure function of params."""
    skipped: List[str] = []
    cache: Dict[str, Optional[Dict[str, Any]]] = {}

    def get(ref: Any, what: str) -> Optional[Dict[str, Any]]:
        k = repr(ref)
        if k not in cache:
            p, why = resolve_place(ref)
            cache[k] = p
            if p is None:
                skipped.append(f"{what} {ref if not isinstance(ref, dict) else ref.get('name') or ref.get('id')}: {why}")
        return cache[k]

    places = []
    for i, r in enumerate(params.get("places") or []):
        p = get(r, "place")
        if p is None:
            continue
        if any(abs(q["lat"] - p["lat"]) < 0.02 and abs(q["lon"] - p["lon"]) < 0.02 for q in places):
            continue                                                      # the same spot named twice (a site and its alias) gets one marker
        spec = r if isinstance(r, dict) else {}
        kind = str(spec.get("kind") or "pin")
        kind = "zone" if kind == "target_zone" else kind
        places.append({**p, "label": str(spec.get("label") or p["name"]), "kind": kind if kind in ("pin", "ring", "zone") else "pin",
                       "colour": COLOURS.get(str(spec.get("colour") or ("red" if kind == "ring" else "white")), WHITE),
                       "start": float(spec.get("start", _T(params, "places", i, 0.8 + 0.3 * i)))})
    routes = []
    for i, r in enumerate(params.get("routes") or []):
        if not isinstance(r, dict):
            continue
        a, b = _route_end(r.get("from"), get), _route_end(r.get("to"), get)
        if a and b:
            routes.append({"a": a, "b": b, "style": str(r.get("style") or "dashed_blue"), "label": str(r.get("label") or ""), "colour": str(r.get("colour") or ""),
                           "start": float(r.get("start", _T(params, "routes", i, _after_places(params) + 0.3 + 0.7 * i))), "length": float(r.get("length", 1.2))})
    glyphs = []
    for i, g in enumerate(params.get("glyphs") or []):
        if not isinstance(g, dict):
            continue
        p = get(g.get("place"), "glyph at")
        if p:
            h = get(g.get("heading_to"), "glyph heading") if g.get("heading_to") else None
            glyphs.append({"p": p, "kind": str(g.get("kind") or "ring"), "name": str(g.get("name") or ""), "h": h, "dx": float(g.get("dx", 0)), "dy": float(g.get("dy", 0)),
                           "start": float(g.get("start", _T(params, "glyphs", i, _after_places(params) + 0.3 * i)))})
    regions = []
    for i, r in enumerate(params.get("regions") or []):
        spec = r if isinstance(r, dict) else {"name": r}
        feat = _find_region(str(spec.get("iso3") or spec.get("name") or ""))
        if feat is None:
            skipped.append(f"region {spec.get('iso3') or spec.get('name')}: unknown area")
            continue
        regions.append({"f": feat, "label": str(spec.get("label") or feat.name), "colour": COLOURS.get(str(spec.get("colour") or spec.get("role") or "amber"), AMBER),
                        "start": float(spec.get("start", _T(params, "regions", i, 0.4 + 0.35 * i)))})
    steps: List[List[Dict[str, Any]]] = []
    for f in params.get("focus") or []:
        refs = f if isinstance(f, (list, tuple)) else [f]
        pts = []
        for r in refs:
            if isinstance(r, dict) and r.get("country"):
                pts += _country_points(str(r["country"]))
            else:
                x = _route_end(r, get) if isinstance(r, str) else get(r, "focus")
                if x:
                    pts.append(x)
        if pts:
            steps.append(pts)
    if not steps:
        pts = [x for x in ({"lat": p["lat"], "lon": p["lon"]} for p in places)]
        for r in routes:
            pts += [r["a"], r["b"]]
        if pts:
            steps = [pts]
    return {"places": places, "routes": routes, "glyphs": glyphs, "regions": regions, "steps": steps, "skipped": skipped}


_MAINLAND = {"RUS": (28.0, 44.0, 50.0, 62.0), "USA": (-125.0, 25.0, -67.0, 49.0), "FRA": (-5.0, 42.3, 8.2, 51.1), "NOR": (4.5, 57.9, 31.0, 71.2)}


def _country_points(name: str) -> List[Dict[str, Any]]:
    """Two corners of a country's mainland (its largest polygon; western Russia for Russia) for the camera; [] when unknown."""
    f = G.find_country(name)
    if f is None or not f.polys:
        return []
    bb = _MAINLAND.get(f.iso) or max((p[0].bbox for p in f.polys), key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
    return [{"lon": bb[0], "lat": bb[1]}, {"lon": bb[2], "lat": bb[3]}]


# ---------------------------------------------------------------------------------------------------------------- framing
PANEL_W = 316                    # note-chip column (px); the framing keeps the subject in the frame to its left
PANEL_FRAC = 0.70                # share of the frame width left of the panel
MIN_SPAN_DEG = {"tactical": 9.0, "political": 10.0}   # never frame tighter than this many degrees of longitude (about 640 km at 50 N)
MIN_CONTEXT = 3                                       # at least this many quiet context cities in view; the frame widens until they are
MAX_SPAN_DEG = 150.0            # wide enough for places across Russia (Olenya to Belaya, about 70 degrees apart, 2026-11-09)
CLOSE_SPAN_DEG = 5.5             # a close-up on one town (about 400 km across): the camera pushes in when the narration names it. Was 3.2
                                 # (230 km): the Kharkiv render (2026-11-30) showed one flat blue fill and a single label for 33 s


def _frame_points(params: dict) -> List[Dict[str, Any]]:
    """The corners of an explicit `frame` (when no focus steps are given) so the named region stays in view around the places."""
    if params.get("focus") or params.get("frame") is None:
        return []
    try:
        bb = MP._frame_bbox(params.get("frame"), [])
    except Exception:
        return []
    return [{"lon": bb[0], "lat": bb[1]}, {"lon": bb[2], "lat": bb[3]}]


def _has_panel(params: dict, extra_panel: Optional[dict] = None) -> bool:
    return bool([c for c in (params.get("chips") or []) if isinstance(c, dict) and c.get("title")]) or bool(extra_panel)


def _step_view(pts: Sequence[Dict[str, Any]], theme: str, panel: bool, size: Tuple[int, int], min_span: Optional[float] = None) -> MP.View:
    """A useful regional view for the points: the subject stays within the middle 60 % of the space left of the panel, and the view is never
    tighter than MIN_SPAN_DEG of longitude, so country context and several context labels are always on screen."""
    w, h = size
    x0, x1 = math.radians(min(p["lon"] for p in pts)), math.radians(max(p["lon"] for p in pts))
    y0, y1 = G.merc(min(p["lat"] for p in pts)), G.merc(max(p["lat"] for p in pts))
    u = PANEL_FRAC if panel else 1.0
    hw = max((x1 - x0) / (2 * 0.60 * u), (y1 - y0) / (2 * 0.58 * h / w), math.radians((min_span or MIN_SPAN_DEG[theme]) / 2))
    hw = min(hw, math.radians(MAX_SPAN_DEG / 2))
    cx = (x0 + x1) / 2 + hw * (1 - u)
    return MP.View(cx, (y0 + y1) / 2, hw, w, h)


def _context_count(view: MP.View, named: Sequence[str] = ()) -> int:
    lo0, la0, lo1, la1 = view.bounds()
    inset = 0.06 * (lo1 - lo0)
    return sum(1 for c in G.context_cities() if lo0 + inset < c["lon"] < lo1 - inset and la0 < c["lat"] < la1 and str(c["n"]).lower() not in named)


def _widen(v: MP.View, named: Sequence[str]) -> MP.View:
    """Widen a view by 25 % (up to three times) until at least MIN_CONTEXT context cities are on screen: a map of two dots on empty charcoal says
    nothing, so when the geography around the subject is thin the frame shows more of it (never invented detail)."""
    for _ in range(3):
        if _context_count(v, named) >= MIN_CONTEXT or v.hw >= math.radians(MAX_SPAN_DEG / 2):
            break
        v = MP.View(v.cx, v.cy, v.hw * 1.25, v.w, v.h)
    return v


def _views(params: dict, g: Dict[str, Any], size: Tuple[int, int], warn: List[str], theme: str = "tactical", panel: bool = False) -> List[MP.View]:
    if g["steps"]:
        extra = _frame_points(params)
        named = {str(x.get("label", "")).lower() for x in g["places"]} | {str(x.get("name", "")).lower() for x in g["places"]}
        close = params.get("close_steps") or []     # steps that zoom in close on one town (the narration names a single place)
        out = []
        for i, s_ in enumerate(g["steps"]):
            if i < len(close) and close[i]:
                out.append(_step_view(list(s_), theme, panel, size, CLOSE_SPAN_DEG))          # close-up: no widening, the town fills the frame
            else:
                out.append(_widen(_step_view(list(s_) + extra, theme, panel, size), named))
        return out
    v = MP.view_for(params.get("frame") if params.get("frame") is not None else "ukraine", size, warn, pad=1.0)
    lo = math.radians(MIN_SPAN_DEG[theme] / 2)
    return [MP.View(v.cx, v.cy, max(v.hw, lo), size[0], size[1])]


def _scaled(v: MP.View, f: float) -> MP.View:
    return MP.View(v.cx, v.cy, v.hw * f, v.w, v.h)


WIDE = 1.32                     # the establishing shot opens this much wider than the subject frame


def _enter_view(params: dict, w: int = W, h: int = H) -> Optional[MP.View]:
    e = params.get("enter_from")
    try:
        return MP.View(float(e[0]), float(e[1]), float(e[2]), w, h) if e and len(e) == 3 and float(e[2]) > 0 else None
    except (TypeError, ValueError):
        return None


def _cine(view: MP.View, g: Dict[str, Any], t: float, dur: float, enter: Optional[MP.View] = None) -> MP.View:
    """Establishing shot and travel: opens wide, settles onto the subject in 1.5 s, then drifts a little toward where the first route ends.
    With `enter` (the previous map's last frame) the camera instead travels on from there: one continuous journey across maps."""
    if enter is not None:
        k = M.ease_in_out(M.ramp(t, 0.0, 1.8))
        if k < 1.0:
            hw = math.exp(math.log(enter.hw) + (math.log(view.hw) - math.log(enter.hw)) * k)
            return MP.View(enter.cx + (view.cx - enter.cx) * k, enter.cy + (view.cy - enter.cy) * k, hw, view.w, view.h)
    m = 1.0 + (WIDE - 1.0) * (1.0 - M.ease_out(M.ramp(t, 0.0, 1.5))) if enter is None else 1.0
    cx, cy = view.cx, view.cy
    if g["routes"]:
        r = g["routes"][0]
        bx, by = math.radians(r["b"]["lon"]), G.merc(r["b"]["lat"])
        k = 0.05 * M.ease_in_out(min(1.0, t / max(dur, 0.1)))
        cx, cy = cx + (bx - cx) * k, cy + (by - cy) * k
    return MP.View(cx, cy, view.hw * m, view.w, view.h)


def _camera(views: List[MP.View], t: float, dur: float, times: Optional[Sequence[float]] = None) -> Tuple[MP.View, bool]:
    """Static-ish push inside each step, eased pan/zoom between steps. Returns (view, moving). `times`: when each step begins."""
    n = len(views)
    if times is not None and len(times) == n and n > 1:
        starts = [0.0] + [max(0.0, float(x)) for x in list(times)[1:]]
        i = max(j for j in range(n) if starts[j] <= t) if t >= 0 else 0
        nxt = starts[i + 1] if i + 1 < n else max(dur, starts[i] + 0.1)
        sd = max(0.5, nxt - starts[i])
        local = t - starts[i]
    else:
        sd = dur / n if dur > 0 else 1.0
        i = min(n - 1, max(0, int(t / sd)))
        local = t - i * sd
    amt = max(0.04, min(0.14, 0.015 * sd))       # 2026-11-12 owner ('a long continuous map'): a long hold creeps in ~1.5 %/s, never a frozen frame
    push = lambda f: 1.0 - amt * max(0.0, min(1.0, f))                    # noqa: E731  gentle push-in
    if i > 0:
        mv = min(1.6, 0.55 * sd)
        if local < mv:
            a = _scaled(views[i - 1], push(1.0))
            b = _scaled(views[i], 1.0)
            k = M.ease_in_out(local / mv)
            return MP.View(M.lerp(a.cx, b.cx, k), M.lerp(a.cy, b.cy, k),
                           math.exp(M.lerp(math.log(a.hw), math.log(b.hw), k)), a.w, a.h), True
    return _scaled(views[i], push(local / sd)), True


# ---------------------------------------------------------------------------------------------------------------- palette
SEA_T, LAND_TAC, NEIGH_TAC = (13, 19, 27), (36, 41, 48), (31, 35, 42)
BORDER_TAC, OBL_TAC, RIVER_TAC, LAKE_TAC = (118, 128, 142), (60, 68, 80), (84, 138, 196), (13, 19, 27)
SEA_P, NEIGH_P = (10, 22, 52), (52, 58, 74)
CTX_P = (66, 90, 118)         # params["context_fill"]: land that is not a named country, lighter than the sea so a map never reads as the grey grid plate
LABEL_DIM = (150, 158, 170, 255)
LABEL_CTX = (176, 184, 196, 255)
HALO = (8, 10, 14, 255)

# ---------------------------------------------------------------------------------------------------------------- base map (one mosaic per card, cropped per frame)
_BASE: "OrderedDict[tuple, Tuple[Image.Image, tuple]]" = OrderedDict()
_BASE_MAX = 16          # 2026-11-12: 4 thrashed (82 rebuilds for 734 map frames of one film; 186 s of planning) ...
_BASE_MAX_BYTES = 400 * 1024 * 1024   # ... but never more than this in memory per process (a 16 GB Mac ran out with several render processes)
_MOSAIC_MAX_W = 4800


def clear_cache() -> None:
    _BASE.clear()
    _RELIEF_OF.clear()
    _ANCH.clear()


def _fills(params: dict, theme: str) -> List[dict]:
    if theme != "political":      # the dark tactical map keeps its plain base; a country named in the narration still lights up then
        return [f for f in (params.get("fills") or []) if isinstance(f, dict) and float(f.get("start") or 0.0) > 0.0]
    fills = [f for f in (params.get("fills") or []) if isinstance(f, dict)]
    return fills or [{"iso3": "UKR", "role": "blue"}, {"iso3": "RUS", "role": "red"}]


def _mosaic_view(views: List[MP.View]) -> MP.View:
    """One view that contains every camera step (and the push-in between them) with a small margin; pixel density follows the tightest step."""
    x0 = min(v.cx - v.hw for v in views)
    x1 = max(v.cx + v.hw for v in views)
    y0 = min(v.cy - v.hh for v in views)
    y1 = max(v.cy + v.hh for v in views)
    mx, my = (x1 - x0) * 0.04, (y1 - y0) * 0.04
    x0, x1, y0, y1 = x0 - mx, x1 + mx, y0 - my, y1 + my
    ppr = max(v.w / (2 * v.hw) for v in views) * 1.12            # pixels per radian of longitude
    wpx = (x1 - x0) * ppr
    if wpx > _MOSAIC_MAX_W:
        ppr *= _MOSAIC_MAX_W / wpx
    wpx = max(W, int(round((x1 - x0) * ppr)))
    hpx = max(H, int(round((y1 - y0) * ppr)))
    return MP.View((x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, wpx, hpx)


def _poly_line(d, view: MP.View, pts, ss: int, fill, width: int) -> None:
    import numpy as np

    a = np.asarray(pts, dtype=np.float64)
    x, y = view.px(a[:, 0], G.merc(a[:, 1]), ss)
    q = [(float(i), float(j)) for i, j in zip(x, y)]
    if len(q) >= 2:
        d.line(q, fill=fill, width=width, joint="curve")


def _build_mosaic(mv: MP.View, theme: str, fills: List[dict], grid: bool, look: str = "night", ctx_fill: bool = False) -> Image.Image:
    ss = 2 if mv.w * 2 <= 5200 else 1
    vb = mv.bounds()
    vb = (vb[0] - 0.5, vb[1] - 0.5, vb[2] + 0.5, vb[3] + 0.5)
    pol = theme == "political"
    pl = FX.pal(look)
    SEA_T, LAND_TAC, NEIGH_TAC = pl["sea"], pl["land"], pl["neigh"]
    BORDER_TAC, OBL_TAC, RIVER_TAC, LAKE_TAC = pl["border"], pl["obl"], pl["river"], pl["sea"]
    big = Image.new("RGBA", (mv.w * ss, mv.h * ss), (SEA_P if pol else SEA_T) + (255,))
    d = ImageDraw.Draw(big)
    roles: Dict[str, str] = {}
    for fl in fills:
        feat = G.find_country(str(fl.get("iso3") or fl.get("name") or ""))
        if feat is not None:
            roles[feat.iso] = str(fl.get("role", "neutral"))
    lw = max(1, ss)
    for f in G.countries():
        role = roles.get(f.iso)
        only = None
        if f.iso == "RUS" and "UKR" in roles:
            only = lambda bb: not MP._in_crimea(bb)                   # noqa: E731  Crimea is drawn with Ukraine (recognised borders)
        if pol:
            fill = tuple(POL_FILL.get(role, NEIGH_P))[:3] if role else (CTX_P if ctx_fill else NEIGH_P)
            edge = (236, 238, 242, 255) if role else (150, 156, 170, 255)
            MP._draw_feature(d, f, mv, vb, fill, edge, (SEA_P + (255,)), ss, 2 * lw if role else lw, only=only)
        else:
            fill = LAND_TAC if f.iso in ("UKR", "RUS", "BLR") else NEIGH_TAC
            MP._draw_feature(d, f, mv, vb, fill + (255,), BORDER_TAC + (255,), (SEA_T + (255,)), ss, lw + (ss // 2 if f.iso in ("UKR", "RUS") else 0), only=only)
    if "UKR" in roles and MP._intersects(vb, (32.0, 44.0, 37.0, 46.3)):
        rus = G.find_country("RUS")
        if rus is not None:
            MP._draw_feature(d, rus, mv, vb, POL_FILL.get(roles["UKR"], POL_BLUE), (236, 238, 242, 255), SEA_P + (255,), ss, 2 * lw, only=MP._in_crimea)
    ctx = G.context()
    for lk in ctx.get("lakes", []) or []:                              # lakes and reservoirs in the colour of the sea
        for poly in lk.get("p", []):
            ring = poly[0]
            xs = [c[0] for c in ring]
            ys = [c[1] for c in ring]
            if min(xs) > vb[2] or max(xs) < vb[0] or min(ys) > vb[3] or max(ys) < vb[1]:
                continue
            import numpy as np

            a = np.asarray(ring, dtype=np.float64)
            x, y = mv.px(a[:, 0], G.merc(a[:, 1]), ss)
            if len(x) >= 3:
                MP._poly(d, [(float(i), float(j)) for i, j in zip(x, y)], (SEA_P if pol else LAKE_TAC) + (255,), None)
    if not pol:
        for f in G.theatre_admin1():                                  # oblast / region borders, faint
            if MP._intersects(f.bbox, vb):
                MP._draw_feature(d, f, mv, vb, None, OBL_TAC + (255,), None, ss, lw)
    for rv in ctx.get("rivers", []) or []:
        major = (rv.get("rank") or 9) <= 5 or rv.get("n") in G.RIVER_LABELS
        if not major:
            continue
        for line in rv.get("l", []):
            xs = [c[0] for c in line]
            ys = [c[1] for c in line]
            if min(xs) > vb[2] or max(xs) < vb[0] or min(ys) > vb[3] or max(ys) < vb[1]:
                continue
            _poly_line(d, mv, line, ss, (RIVER_TAC + (255,)) if not pol else (70, 112, 176, 255), max(1, int(round(ss * (1.6 if (rv.get("rank") or 9) <= 3 else 1.1)))))
    if grid:
        col = (255, 255, 255, 22) if pol else (86, 98, 114, 90)
        lay = Image.new("RGBA", big.size, (0, 0, 0, 0))
        MP._graticule(ImageDraw.Draw(lay), mv, col, ss, lw)
        big = Image.alpha_composite(big, lay)
    img = (big.reduce(ss) if ss > 1 else big).convert("RGB")
    import numpy as np

    sea = SEA_P if pol else SEA_T
    lit = FX.shade_coast(img, sea, look)
    land = np.abs(np.asarray(img, dtype=np.int16) - np.array(sea, dtype=np.int16)).sum(axis=2) > 10
    lit, _RELIEF["drawn"] = RL.shade(lit, mv, land, RELIEF_POL if pol else 1.0)
    return lit


RELIEF_POL = 0.62               # flat country colours keep their meaning: the ground under them is lit more gently
_RELIEF_OF: Dict[int, bool] = {}                  # id(base map in memory) -> it carries terrain (for the credit line)
_RELIEF: Dict[str, bool] = {"drawn": False}       # whether the last base map got its terrain (a plain one is not kept on disk)


# ---- on-disk mosaic cache (2026-11-12 owner: faster renders) ----------------------------------------------------------------------
# A map base (countries, lakes, rivers, graticule, coast shading) is the same picture every time for the same view and colours; planning,
# rendering and every later re-render reuse it. The key includes a fingerprint of the drawing code, so a change to the look rebuilds.
MOSAIC_DISK_MAX = 600


def _code_print() -> str:
    global _CODE_PRINT
    if _CODE_PRINT is None:
        import hashlib
        import inspect

        try:
            src = inspect.getsource(_build_mosaic) + (inspect.getsource(RL) if RL.enabled() else '') + inspect.getsource(FX.shade_coast) + repr(sorted(FX._PAL.items())) + repr(POL_FILL)
        except Exception:  # noqa: BLE001
            src = "unknown"
        _CODE_PRINT = hashlib.sha1(src.encode("utf-8")).hexdigest()[:12]
    return _CODE_PRINT


_CODE_PRINT: Optional[str] = None


def _disk_dir() -> Optional[Path]:
    try:
        from map_scene.render import cache_dir

        d = Path(cache_dir()) / "war_mosaics"
    except Exception:  # noqa: BLE001
        d = Path.home() / ".semantic_yt_studio" / "war_mosaics"
    try:
        d.mkdir(parents=True, exist_ok=True)
        return d
    except OSError:
        return None


def _disk_path(key: Any) -> Optional[Path]:
    import hashlib

    d = _disk_dir()
    if d is None:
        return None
    return d / (hashlib.sha1((repr(key) + _code_print()).encode("utf-8")).hexdigest() + ".png")


def _disk_read(p: Optional[Path], size: Tuple[int, int]) -> Optional[Image.Image]:
    if p is None or not p.is_file():
        return None
    try:
        im = Image.open(p)
        im.load()
        if im.size != tuple(size):
            return None
        return im.convert("RGB")
    except Exception:  # noqa: BLE001 - a broken cache file is rebuilt
        return None


def _disk_write(p: Optional[Path], img: Image.Image) -> None:
    if p is None:
        return
    try:
        tmp = p.with_suffix(f".{os.getpid()}.tmp")
        img.save(tmp, format="PNG", compress_level=1)
        os.replace(tmp, p)
        files = sorted(p.parent.glob("*.png"), key=lambda f: f.stat().st_mtime)
        for f in files[:-MOSAIC_DISK_MAX]:
            f.unlink(missing_ok=True)
    except Exception:  # noqa: BLE001 - the cache is an optimisation only
        pass


def _mosaic(views: List[MP.View], theme: str, fills: List[dict], grid: bool, look: str = "night", ctx_fill: bool = False) -> Tuple[Image.Image, MP.View]:
    mv = _mosaic_view(views)
    key = (mv.key(), theme, tuple((str(f.get("iso3") or f.get("name")), f.get("role")) for f in fills), grid, look, bool(ctx_fill))
    hit = _BASE.get(key)
    if hit is not None:
        _BASE.move_to_end(key)
        return hit
    disk = _disk_path(key)
    img = _disk_read(disk, (mv.w, mv.h))
    lit = img is not None and RL.enabled()                # only a base map that got its terrain is kept on disk
    if img is None:
        img = _build_mosaic(mv, theme, fills, grid, look, ctx_fill)
        lit = _RELIEF["drawn"]
        if lit or not RL.enabled():         # made offline: drawn plain now, tried again next time
            _disk_write(disk, img)
    _BASE[key] = (img, mv)
    _RELIEF_OF[id(img)] = lit
    while len(_BASE) > 1 and (len(_BASE) > _BASE_MAX or sum(v[0].width * v[0].height * 3 for v in _BASE.values()) > _BASE_MAX_BYTES):
        _BASE.popitem(last=False)
    return img, mv


_VIGS: Dict[Tuple[int, int], Image.Image] = {}

# ---- the tilted camera -------------------------------------------------------------------------------------------------------------
TILT = 0.34                     # how far the ground leans back at full tilt (0 = straight down)
TILT_FIT = 0.90                 # the picture draws back a little, so what the flat frame held is still inside the tilted one
TILT_IN = (0.2, 2.0)            # the camera tips over in this long after the map opens
TILT_ROOM = 1.45                # the base map reaches this much wider than the flat frame: the far edge shows more ground


class TiltView(MP.View):
    """A map view seen from an angle. Every marker, route, border and mask asks the view where a place is, so all of them lie on the same
    leaning ground; labels stay upright."""

    def __init__(self, v: MP.View, k: float):
        super().__init__(v.cx, v.cy, v.hw, v.w, v.h)
        self.p = TILT * k
        self.s = 1.0 + (TILT_FIT - 1.0) * k

    def key(self) -> tuple:
        return super().key() + ((round(self.p, 5),) if self.p else ())

    def px(self, lon, ym, scale: float = 1.0):
        import numpy as np

        x, y = super().px(lon, ym, 1.0)
        u, v = np.asarray(x) / self.w - 0.5, np.asarray(y) / self.h - 0.5
        den = np.maximum(0.15, 1.0 - self.p * v)          # ground behind the camera stays far outside the frame
        return (self.s * u / den + 0.5) * self.w * scale, (self.s * v / den + 0.5) * self.h * scale

    def ground(self) -> Tuple[float, float, float, float]:
        """The flat map rectangle that holds everything the tilted frame shows: half widths left / right, then above and below the centre."""
        far, near = self.s - 0.5 * self.p, self.s + 0.5 * self.p
        return 0.5 / far, 0.5 / far, 0.5 / far, 0.5 / near

    def bounds(self) -> G.BBox:
        l_, r_, up, dn = self.ground()
        lon0 = math.degrees(self.cx) - self.lon_span * l_
        return (lon0, G.unmerc(self.cy - 2 * self.hh * dn), lon0 + self.lon_span * (l_ + r_), G.unmerc(self.cy + 2 * self.hh * up))


def _tilt_on(params: dict) -> bool:
    return params.get("tilt", True) is not False and os.environ.get("VIDEOGEN_WAR_TILT", "1") != "0"


def _tilted(view: MP.View, params: dict, t: float, entered: bool) -> MP.View:
    """The view with the camera tipped over: eased in as the map opens, already leaning when the shot carries on from the map before."""
    if not _tilt_on(params):
        return view
    k = 1.0 if entered else M.ease_in_out(M.ramp(t, TILT_IN[0], TILT_IN[1] - TILT_IN[0]))
    return TiltView(view, k) if k > 0 else view


def _warp(mosaic: Image.Image, box: Tuple[float, float, float, float], view: "TiltView") -> Image.Image:
    """The leaning ground: `box` is the flat frame inside the mosaic (pixels, may reach past its edge)."""
    x0, y0, x1, y1 = box
    down = (x1 - x0) / W
    if down > 1.4:                                        # a wide shot of a dense map: brought to screen density first, or it shimmers
        l_, r_, up, dn = view.ground()
        cx, cy, bw, bh = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
        cut = (max(0, int(cx - bw * l_) - 2), max(0, int(cy - bh * up) - 2),
               min(mosaic.width, int(cx + bw * r_) + 3), min(mosaic.height, int(cy + bh * dn) + 3))
        f = 1.15 / down
        size = (max(1, round((cut[2] - cut[0]) * f)), max(1, round((cut[3] - cut[1]) * f)))
        fx, fy = size[0] / (cut[2] - cut[0]), size[1] / (cut[3] - cut[1])
        mosaic = mosaic.resize(size, Image.LANCZOS, box=cut)
        x0, x1, y0, y1 = (x0 - cut[0]) * fx, (x1 - cut[0]) * fx, (y0 - cut[1]) * fy, (y1 - cut[1]) * fy
    bw, bh, cx, cy = x1 - x0, y1 - y0, (x0 + x1) / 2, (y0 + y1) / 2
    d0, dy = view.s - 0.5 * view.p, view.p / H            # the divisor at the top edge, and what each row down adds
    a = [bw / W, cx * dy, cx * d0 - 0.5 * bw, 0.0, bh / H + cy * dy, cy * d0 - 0.5 * bh, 0.0, dy]
    return mosaic.transform((W, H), Image.PERSPECTIVE, [v / d0 for v in a], Image.BICUBIC, fillcolor=mosaic.getpixel((0, 0)))


_HAZE: List[Image.Image] = []


def _haze(img: Image.Image, k: float) -> Image.Image:
    """Air over the far edge of the leaning ground."""
    if not _HAZE:
        _HAZE.append(Image.linear_gradient("L").transpose(Image.FLIP_TOP_BOTTOM).resize((W, H)).point(lambda v: int(max(0, v - 150) * 0.95)))
    m = _HAZE[0] if k >= 1 else _HAZE[0].point(lambda v: int(v * k))
    return Image.composite(Image.new(img.mode, img.size, (74, 92, 116, 255)), img, m)


def _crop(mosaic: Image.Image, mv: MP.View, view: MP.View) -> Image.Image:
    """The frame's view out of the mosaic (linear in longitude and Mercator y), resampled to 1280x720 with a soft vignette."""
    mw, mh = mosaic.size
    x0 = (view.cx - view.hw) - (mv.cx - mv.hw)
    y0 = (mv.cy + mv.hh) - (view.cy + view.hh)
    sx = mw / (2 * mv.hw)
    sy = mh / (2 * mv.hh)
    box = (x0 * sx, y0 * sy, (x0 + 2 * view.hw) * sx, (y0 + 2 * view.hh) * sy)
    if isinstance(view, TiltView):
        img = _haze(_warp(mosaic, box, view).convert("RGBA"), view.p / TILT)
    else:
        box = (max(0.0, box[0]), max(0.0, box[1]), min(float(mw), box[2]), min(float(mh), box[3]))
        down = (box[2] - box[0]) / W
        img = mosaic.resize((W, H), Image.LANCZOS if down > 1.4 else Image.BILINEAR, box=box).convert("RGBA")
    if (W, H) not in _VIGS:
        _VIGS[(W, H)] = MP._vignette((W, H), 0.5)
    return Image.composite(Image.new("RGBA", img.size, (0, 0, 0, 255)), img, _VIGS[(W, H)])


# ---------------------------------------------------------------------------------------------------------------- context labels
_ANCH: Dict[tuple, Optional[Tuple[float, float]]] = {}


def _country_anchors(view: MP.View) -> List[Tuple[str, Tuple[float, float]]]:
    """(NAME, (lon, merc y)) label anchors of the theatre's countries visible in the view (cached per view)."""
    key = view.key()
    if key in _ANCH:
        return _ANCH[key] or []
    out = []
    vb = view.bounds()
    for f in G.countries():
        if f.iso not in G.THEATRE_ISO or not MP._intersects(f.bbox, vb):
            continue
        a = MP._anchor(f, view)
        if a and f.iso == "RUS" and 32.0 <= a[0] <= 37.0 and 44.0 <= G.unmerc(a[1]) <= 46.3:
            continue                          # the only visible piece of the polygon is the peninsula: a country name there would be a claim, so none
        if a:
            out.append((f.name.upper(), a))
    _ANCH[key] = out
    return out


def _is_sea(base: Image.Image, x: float, y: float, theme: str, look: str = "night") -> bool:
    """True when the bare map pixel at (x, y) is sea (a label for a sea must not sit on land)."""
    ix, iy = int(max(0, min(W - 1, x))), int(max(0, min(H - 1, y)))
    px = base.getpixel((ix, iy))[:3]
    ref = SEA_P if theme == "political" else FX.pal(look)["sea"]
    return all(abs(int(a) - int(b)) <= 24 for a, b in zip(px, ref))


def _nice_km(target: float) -> int:
    for v in (25, 50, 100, 200, 250, 500, 1000, 2000):
        if v >= target:
            return v
    return 2000


def _scale_bar(img: Image.Image, view: MP.View) -> Tuple[int, int, int, int]:
    d = ImageDraw.Draw(img)
    lat = G.unmerc(view.cy)
    km_per_px = (view.lon_span * 111.32 * math.cos(math.radians(lat))) / W / getattr(view, "s", 1.0)      # true at the middle of a tilted map
    km = _nice_km(150 * km_per_px)
    px = int(km / km_per_px)
    f = T.font("bold", 14)
    x, y = 26, H - 40
    d.line([(x, y), (x + px, y)], fill=WHITE, width=3)
    for xx in (x, x + px):
        d.line([(xx, y - 6), (xx, y + 1)], fill=WHITE, width=3)
    d.text((x, y - 24), f"{km} KM", font=f, fill=WHITE, stroke_width=2, stroke_fill=HALO)
    return (x - 4, y - 28, x + px + 8, y + 6)


# ---------------------------------------------------------------------------------------------------------------- glyphs and chips
def _rounded(d: ImageDraw.ImageDraw, box, fill, outline=None, width: int = 1, r: int = 8) -> None:
    d.rounded_rectangle(box, radius=r, fill=fill, outline=outline, width=width)


def _missile(d: ImageDraw.ImageDraw, cx: float, cy: float, ang: float, length: float) -> None:
    """A small white missile (body, nose, fins, exhaust glow) centred on (cx, cy), pointing along ang."""
    ca, sa = math.cos(ang), math.sin(ang)
    w = length * 0.16
    pt = lambda u, v: (cx + u * ca - v * sa, cy + u * sa + v * ca)   # noqa: E731 - u along the body, v across it
    d.polygon([pt(-length * 0.85, 0), pt(-length * 0.5, -w * 0.9), pt(-length * 0.5, w * 0.9)], fill=(255, 170, 70, 200))   # exhaust
    d.polygon([pt(-length * 0.5, -w), pt(length * 0.3, -w), pt(length * 0.5, 0), pt(length * 0.3, w), pt(-length * 0.5, w)],
              fill=(246, 246, 246, 255), outline=(40, 44, 52, 255))
    for sgn in (-1, 1):
        d.polygon([pt(-length * 0.5, sgn * w), pt(-length * 0.3, sgn * w), pt(-length * 0.55, sgn * w * 2.4)], fill=(220, 224, 230, 255))
    d.polygon([pt(length * 0.3, -w), pt(length * 0.5, 0), pt(length * 0.3, w)], fill=(220, 60, 50, 255))           # red nose


def _star(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float, fill, rot: float = 0.0) -> None:
    pts = []
    for i in range(16):
        a = rot + math.pi * i / 8
        rr = r if i % 2 == 0 else r * 0.42
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d.polygon(pts, fill=fill)


def _chevron(d: ImageDraw.ImageDraw, cx: float, cy: float, ang: float, size: float, fill) -> None:
    tip = (cx + size * math.cos(ang), cy + size * math.sin(ang))
    l = (cx + size * 0.8 * math.cos(ang + 2.5), cy + size * 0.8 * math.sin(ang + 2.5))
    r = (cx + size * 0.8 * math.cos(ang - 2.5), cy + size * 0.8 * math.sin(ang - 2.5))
    n = (cx - size * 0.25 * math.cos(ang), cy - size * 0.25 * math.sin(ang))
    d.polygon([tip, l, n, r], fill=fill)


_CHIP = {"dark": ((22, 24, 28, 245), (128, 134, 144, 255), WHITE, (190, 194, 200, 255)),
         "red": ((206, 40, 56, 250), (255, 150, 150, 255), WHITE, (255, 226, 226, 255)),
         "blue": ((36, 94, 196, 250), (150, 190, 255, 255), WHITE, (222, 234, 255, 255)),
         "white": ((244, 240, 230, 250), (255, 255, 255, 255), (24, 24, 28, 255), (70, 70, 76, 255))}


def _panel(img: Image.Image, t: float, first_start: float, bottom: int) -> Tuple[int, int, int, int]:
    """The bordered side panel the note chips live in: a dark column on the right 28 % of the frame, as tall as its chips."""
    k = M.ease_out(M.ramp(t, max(0.0, first_start - 0.25), 0.4))
    box = (W - 24 - PANEL_W - 14, 60, W - 14, min(H - 56, bottom + 16))
    if k > 0:
        lay = Image.new("RGBA", (box[2] - box[0], box[3] - box[1]), (0, 0, 0, 0))
        ld = ImageDraw.Draw(lay)
        ld.rectangle([0, 0, lay.width - 1, lay.height - 1], fill=(8, 10, 14, 176), outline=(120, 128, 140, 200), width=1)
        ld.rectangle([0, 0, 4, lay.height - 1], fill=AMBER)
        img.alpha_composite(L.fade(lay, k), (box[0] + int((1 - k) * 40), box[1]))
    return box


def _chip_stack(img: Image.Image, chips: List[dict], t: float, x_right: int, y0: int, draw: bool = True) -> List[Tuple[int, int, int, int]]:
    """Note chips stacked inside the side panel, each sliding in from the edge. Returns the rectangles drawn (full size) for label avoidance."""
    d = ImageDraw.Draw(img)
    ft, fs = T.font("bold", 18), T.font("regular", 15)
    width = PANEL_W - 20
    rects: List[Tuple[int, int, int, int]] = []
    y = y0
    for i, c in enumerate(chips):
        title = str(c.get("title") or "").upper()
        if not title:
            continue
        fill, line, tc, sc = _CHIP.get(str(c.get("variant") or "dark"), _CHIP["dark"])
        lines = MP._wrap(d, c.get("sub", ""), fs, width - 30)[:4] if c.get("sub") else []
        tl = MP._wrap(d, title, ft, width - 30)[:2]
        h = 16 + 24 * len(tl) + (6 + 21 * len(lines) if lines else 0) + 12
        box = (x_right - width, y, x_right, y + h)
        rects.append(box)
        k = M.ease_out(M.ramp(t, float(c.get("start", 1.0 + 0.45 * i)), 0.4))
        if k > 0 and draw:
            dx = int((1 - k) * 60)
            lay = Image.new("RGBA", (width + 8, h + 8), (0, 0, 0, 0))
            ld = ImageDraw.Draw(lay)
            _rounded(ld, (4, 4, width + 4, h + 4), fill, line, 2)
            yy = 4 + 14
            for s in tl:
                L.spaced(ld, (20, yy), s, ft, tc, 0.04)
                yy += 24
            if lines:
                yy += 4
                for s in lines:
                    ld.text((20, yy), s, font=fs, fill=sc)
                    yy += 21
            lay = L.fade(lay, k)
            img.alpha_composite(lay, (box[0] - 4 + dx, box[1] - 4))
        y += h + 14
    return rects


# ---------------------------------------------------------------------------------------------------------------- the renderer
def _flag_tile(iso: str, w: int = 46, h: int = 30) -> Optional[Image.Image]:
    """A small exact stripe flag (cards_kit.FLAGS) with a thin white border and a shadow; None for a flag the set cannot draw exactly."""
    try:
        from .cards_kit import FLAGS
    except Exception:
        return None
    if iso not in FLAGS:
        return None
    o, cols, wts = FLAGS[iso]
    im = Image.new("RGBA", (w + 12, h + 12), (0, 0, 0, 0))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rectangle([6, 8, 6 + w, 8 + h], fill=(0, 0, 0, 150))
    from PIL import ImageFilter
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(3)))
    d = ImageDraw.Draw(im)
    tot, pos = float(sum(wts)), 0.0
    for c, wt in zip(cols, wts):
        if o == "h":
            d.rectangle([6, 6 + int(h * pos / tot), 6 + w - 1, 6 + int(h * (pos + wt) / tot) - 1], fill=tuple(c) + (255,))
        else:
            d.rectangle([6 + int(w * pos / tot), 6, 6 + int(w * (pos + wt) / tot) - 1, 6 + h - 1], fill=tuple(c) + (255,))
        pos += wt
    d.rectangle([5, 5, 6 + w, 6 + h], outline=(240, 240, 236, 255), width=2)
    return im


_FLAG_TILES: Dict[str, Optional[Image.Image]] = {}
_CRIMEA_BOX = (31.6, 43.8, 37.4, 46.9)


def _flag_anchor(feat: Any, view: MP.View) -> Optional[Tuple[float, float]]:
    """(lon, merc y) for the flag: the label point of the visible part of the country; for Russia only its mainland (Crimea is drawn within
    Ukraine's recognised borders, so a Russian flag never lands there; when only Crimea is in view there is no flag)."""
    if feat.iso != "RUS":
        return MP._anchor(feat, view)
    import numpy as np

    vb = view.bounds()
    key = (feat.iso, tuple(round(v, 2) for v in vb))              # same rounding as maps._anchor: the grid point is the same
    if key in _FLAG_ANCHORS:
        return _FLAG_ANCHORS[key]
    out = _flag_anchor_rus(feat, vb)
    if len(_FLAG_ANCHORS) > 400:
        _FLAG_ANCHORS.clear()
    _FLAG_ANCHORS[key] = out
    return out


_FLAG_ANCHORS: Dict[Any, Optional[Tuple[float, float]]] = {}


def _flag_anchor_rus(feat: Any, vb: Any) -> Optional[Tuple[float, float]]:
    import numpy as np

    lo0, la0, lo1, la1 = max(vb[0], feat.bbox[0]), max(vb[1], feat.bbox[1]), min(vb[2], feat.bbox[2]), min(vb[3], feat.bbox[3])
    if lo1 <= lo0 or la1 <= la0:
        return None
    gx, gy = np.meshgrid(np.linspace(lo0, lo1, 22), np.linspace(G.merc(la0), G.merc(la1), 14))
    gx, gy = gx.ravel(), gy.ravel()
    m = MP._inside(feat, gx, gy)
    cb = _CRIMEA_BOX
    m &= ~((gx >= cb[0]) & (gx <= cb[2]) & (gy >= G.merc(cb[1])) & (gy <= G.merc(cb[3])))
    if m.sum() < 6:
        return None
    ix, iy = gx[m], gy[m]
    j = int(np.argmin((ix - ix.mean()) ** 2 + (iy - iy.mean()) ** 2))
    return float(ix[j]), float(iy[j])


def _map_flag(img: Image.Image, iso: str, cx: float, cy: float, age: float) -> None:
    """The country's flag pops in above its name when the narration names it (a little overshoot, then a gentle wave)."""
    if age <= 0:
        return
    if iso not in _FLAG_TILES:
        _FLAG_TILES[iso] = _flag_tile(iso)
    tile = _FLAG_TILES[iso]
    if tile is None:
        return
    k = min(1.0, age / 0.35)
    sc = 0.5 + 0.5 * (1 + 0.25 * math.sin(math.pi * k)) * k if k < 1 else 1.0
    tw, th = max(2, int(tile.width * sc)), max(2, int(tile.height * sc))
    im = tile.resize((tw, th), Image.BICUBIC).rotate(2.5 * math.sin(age * 2.4), resample=Image.BICUBIC, expand=True)
    x, y = int(cx - im.width / 2), int(cy - im.height / 2)
    if 0 <= x and 0 <= y and x + im.width <= img.width and y + im.height <= img.height:
        img.alpha_composite(im, (x, y))


def _movement(od: ImageDraw.ImageDraw, r: dict, xy: list, part: list, frac: float, t: float, col, under) -> None:
    """Movement styles (2026-11-07, the owner: "can show movements, follow narration"):
    advance  a broad tapered arrow (wide at the start, narrow at the head) that grows as the verb is spoken, chevrons flowing along it
    strike   a high arc with a bright projectile at its head; when it lands, an impact flash and a shock ring at the target
    retreat  a pale dashed line with open chevrons, drawn back from the front
    All of them are illustrative: a drawing between two named places, never a track."""
    style = r["style"]
    if style == "advance":
        n = len(part)
        if n >= 2:
            body_l, body_r = [], []
            for i, (x, y) in enumerate(part):
                x2, y2 = part[min(n - 1, i + 1)] if i < n - 1 else part[i]
                x1, y1 = part[max(0, i - 1)]
                ang = math.atan2(y2 - y1, x2 - x1)
                wdt = (16 - 9 * (i / max(1, n - 1))) * SS          # tapered: broad at the base
                body_l.append((x - math.sin(ang) * wdt, y + math.cos(ang) * wdt))
                body_r.append((x + math.sin(ang) * wdt, y - math.cos(ang) * wdt))
            poly = body_l + body_r[::-1]
            od.polygon([(x + 3 * SS, y + 4 * SS) for x, y in poly], fill=(0, 0, 0, 120))          # soft drop shadow
            od.polygon(poly, fill=col[:3] + (205,))
            od.line(body_l, fill=col[:3] + (255,), width=2 * SS)
            od.line(body_r, fill=col[:3] + (255,), width=2 * SS)
            tip, prev = part[-1], part[-3] if n > 3 else part[0]
            MP._arrow_head(od, tip, prev, 34 * SS, col[:3] + (255,))
            for j in range(4):                                      # chevrons flow from base to head along the drawn part
                u = ((t * 0.55 + j / 4.0) % 1.0) * 0.92
                cx, cy = M.point_on_polyline(part, u)
                ax, ay = M.point_on_polyline(part, min(1.0, u + 0.02))
                _chevron(od, cx, cy, math.atan2(ay - cy, ax - cx), 9 * SS, (255, 255, 255, 170))
    elif style == "strike":
        for seg in MP._dashes(part, 10 * SS, 7 * SS):
            od.line(seg, fill=under, width=6 * SS, joint="curve")
            od.line(seg, fill=col[:3] + (230,), width=3 * SS, joint="curve")
        hx, hy = part[-1]
        if frac < 0.999:
            tail = part[int(len(part) * 0.8):]
            if len(tail) >= 2:
                od.line(tail, fill=(255, 236, 200, 200), width=4 * SS, joint="curve")
            for gr, ga in ((18, 70), (10, 150)):
                od.ellipse([hx - gr * SS, hy - gr * SS, hx + gr * SS, hy + gr * SS], fill=(255, 190, 90, ga))
            # the missile itself rides the arc (reference 2026-11-10: white missiles fly from launch to target), nose along the path
            px, py = part[-2] if len(part) >= 2 else (hx - 1, hy)
            _missile(od, hx, hy, math.atan2(hy - py, hx - px), 40 * SS)
        else:
            age = t - r["start"] - r["length"]
            if age < 1.2:                                           # impact: a flash, then a shock ring opening out
                k = max(0.0, 1.0 - age / 1.2)
                _star(od, hx, hy, (14 + 22 * (1 - k)) * SS, (255, 196, 80, int(255 * k)))
                rr = (10 + 60 * (1 - k)) * SS
                od.ellipse([hx - rr, hy - rr, hx + rr, hy + rr], outline=(255, 210, 140, int(220 * k)), width=3 * SS)
            _star(od, hx, hy, (9 + 2 * math.sin(age * 6)) * SS, AMBER)
            for k_, base in enumerate((16, 27)):                    # the hit target keeps a pulsing double ring (reference: struck sites)
                rr = (base + 3 * math.sin(age * 4 - k_)) * SS
                od.ellipse([hx - rr, hy - rr, hx + rr, hy + rr], outline=(255, 255, 255, 210 - 70 * k_), width=max(2, int(2.5 * SS)))
    else:  # retreat
        pale = (214, 220, 228)
        for seg in MP._dashes(part, 12 * SS, 10 * SS):
            od.line(seg, fill=under, width=6 * SS, joint="curve")
            od.line(seg, fill=pale + (210,), width=3 * SS, joint="curve")
        for j in range(3):
            u = ((t * 0.4 + j / 3.0) % 1.0) * 0.95
            cx, cy = M.point_on_polyline(part, u)
            ax, ay = M.point_on_polyline(part, min(1.0, u + 0.02))
            _chevron(od, cx, cy, math.atan2(ay - cy, ax - cx), 8 * SS, pale + (200,))


def _km(a: Dict[str, Any], b: Dict[str, Any]) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371.0 * 2 * math.asin(min(1.0, math.sqrt(h)))


def _outlined(d: ImageDraw.ImageDraw, xy, text: str, font, fill, stroke: int = 3) -> None:
    d.text(xy, text, font=font, fill=fill, stroke_width=stroke, stroke_fill=HALO)


def _fill_in_view(fill: dict, vb: G.BBox) -> bool:
    """The filled country shows at least a sliver in the current view (a key for Russia on a map of Bulgaria says nothing)."""
    feat = G.find_country(str(fill.get("iso3") or fill.get("name") or ""))
    if feat is None:
        return False
    y0, y1 = G.merc(vb[1]), G.merc(vb[3])
    for p in feat.polys:                       # a border point inside the view (Russia's own box covers half the globe, so boxes say nothing)
        r = p[0]
        if MP._intersects(r.bbox, vb) and bool(((r.lon >= vb[0]) & (r.lon <= vb[2]) & (r.ym >= y0) & (r.ym <= y1)).any()):
            return True
    return False


def _render(params: dict, t: float, dur: float, extra_panel: Optional[dict] = None) -> Tuple[Image.Image, dict]:
    theme = "political" if str(params.get("theme") or "tactical") == "political" else "tactical"
    g = _gather(params)
    params["_skipped"] = list(g["skipped"])
    info: Dict[str, Any] = {"skipped": g["skipped"], "labels": [], "theme": theme, "warnings": [], "context_labels": []}
    panel_on = _has_panel(params, extra_panel)
    views = _views(params, g, (W, H), info["warnings"], theme, panel_on)
    look = str(params.get("look") or "night")
    look = look if look in FX.LOOKS else "night"
    ft = params.get("focus_times") if g["steps"] and len(params.get("focus_times") or []) == len(views) else None
    view, _moving = _camera(views, t, max(dur, 0.1), ft)
    enter = _enter_view(params)
    view = _tilted(_cine(view, g, t, dur, enter), params, t, enter is not None)
    info["view"], info["tilt"] = view.key()[:5], getattr(view, "p", 0.0)
    fills = _fills(params, theme)
    late = [f for f in fills if float(f.get("start") or 0.0) > 0.0]       # these light up when named; the rest are in the base map
    room = views + [_scaled(v, WIDE) for v in views] + ([enter] if enter is not None else [])
    if _tilt_on(params):
        room = room + [_scaled(v, TILT_ROOM) for v in room]
    mosaic, mv = _mosaic(room, theme, [f for f in fills if f not in late],
                         params.get("graticule", True) is not False, look, bool(params.get("context_fill")))
    img = _crop(mosaic, mv, view)
    basecrop = img.copy()                                                  # the bare map, to test whether a label anchor really is open water
    named_px = [view.pt(pl["lat"], pl["lon"]) for pl in g["places"]]
    if named_px:                                                           # the subject carries the frame: everything away from it falls into shadow
        img = FX.spotlight(img, sum(p[0] for p in named_px) / len(named_px), sum(p[1] for p in named_px) / len(named_px))
    img = FX.grain(img, int(round(t * 25)))
    k_in = 0.35 + 0.65 * M.ease_out(M.ramp(t, 0.0, 0.6))                  # the region establishes first: the map brightens in over 0.6 s
    if k_in < 1.0:
        img = Image.blend(Image.new("RGBA", img.size, (0, 0, 0, 255)), img, k_in)

    ov = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)

    def P(lat: float, lon: float) -> Tuple[float, float]:
        return view.pt(lat, lon, SS)

    vb_now = view.bounds()
    flag_marks: List[Tuple[str, Tuple[float, float], float]] = []
    for fl in late:                                                        # a country named later fills in with its colour
        k = M.ease_out(M.ramp(t, float(fl["start"]), 0.6))
        feat = G.find_country(str(fl.get("iso3") or fl.get("name") or ""))
        if k <= 0 or feat is None or not MP._intersects(feat.bbox, vb_now):
            continue
        if params.get("flags", True) is not False:                        # its flag pops in on the country as it is named
            c = _flag_anchor(feat, view)
            if c:
                flag_marks.append((feat.iso, view.px(c[0], c[1]), float(fl["start"])))
        col = tuple(POL_FILL.get(str(fl.get("role")), NEIGH_P + (255,)))[:3]
        only = (lambda bb: not MP._in_crimea(bb)) if feat.iso == "RUS" else None    # Crimea stays in Ukraine's recognised borders
        MP._draw_feature(od, feat, view, vb_now, col + (int(255 * k),), (236, 238, 242, int(235 * k)), (0, 0, 0, 0), SS, 2 * SS, only=only)

    # sourced front line (frontline.py): above the country fills, under regions, routes and markers; only when the params carry one
    fl_spec = params.get("frontline") if isinstance(params.get("frontline"), dict) else None
    fl_info: Optional[dict] = None
    if fl_spec:
        img = Image.alpha_composite(img, ov.reduce(SS))
        ov = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        img, fl_info = FL.draw(img, view, dict(fl_spec, alpha_boost=1.7) if theme == "political" else fl_spec, t)   # over flat country fills the area needs more weight
        info["frontline"] = fl_info
    # what the script says happened on the ground (map_events.py): a town / region changing hands, advance and withdrawal arrows
    ctl = [e for e in (params.get("control") or []) if isinstance(e, dict)]
    ctl_info: Optional[dict] = None
    if ctl:
        img = Image.alpha_composite(img, ov.reduce(SS))
        ov = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        img, ctl_info = ME.draw_control(img, view, ctl, t)
        info["control"] = ctl_info

    # region highlights (the first layer after the base map): a soft tint, a clean outline, a name tag
    region_tags: List[Tuple[str, Tuple[float, float], float]] = []
    for rg in g["regions"]:
        k = M.ease_out(M.ramp(t, rg["start"], 0.7))
        if k <= 0:
            continue
        col = rg["colour"]
        MP._draw_feature(od, rg["f"], view, vb_now, col[:3] + (int(46 * k),), col[:3] + (int(235 * k),), (0, 0, 0, 0), SS, 2 * SS)
        c = MP._anchor(rg["f"], view)
        if c:
            ax, ay = view.px(c[0], c[1])
            region_tags.append((rg["label"], (float(ax), float(ay)), k))

    # routes (under markers)
    route_marks: List[Tuple[str, Tuple[float, float], bool]] = []
    for r in g["routes"]:
        xy = MP._curve(P(r["a"]["lat"], r["a"]["lon"]), P(r["b"]["lat"], r["b"]["lon"]), 0.34 if r["style"] == "strike" else 0.12)
        frac = M.draw_fraction(t, r["start"], r["length"])
        if frac <= 0:
            continue
        part = M.partial_polyline(xy, frac)
        if len(part) < 2:
            continue
        style = r["style"]
        col = COLOURS.get(r.get("colour") or "", RED if style == "dashed_red" else BLUE if style == "dashed_blue" else WHITE)
        lw = 4 * SS
        under = tuple(HALO[:3]) + (200,)
        if style in ("advance", "strike", "retreat"):
            _movement(od, r, xy, part, frac, t, col, under)
            if frac >= 0.7 and style != "strike" and r["label"] and r["label"].upper() != "ILLUSTRATIVE":
                mid = M.point_on_polyline(xy, 0.5)
                route_marks.append((r["label"], (mid[0] / SS, mid[1] / SS), True))
            continue
        if style == "arrow":
            od.line(part, fill=under, width=lw + 3 * SS, joint="curve")
            od.line(part, fill=col, width=lw + SS, joint="curve")
            MP._arrow_head(od, part[-1], part[-2] if len(part) > 2 else part[0], 20 * SS, col)
        else:
            for seg in MP._dashes(part, 15 * SS, 9 * SS):
                od.line(seg, fill=under, width=lw + 3 * SS, joint="curve")
            for seg in MP._dashes(part, 15 * SS, 9 * SS):
                od.line(seg, fill=col, width=lw, joint="curve")
            MP._arrow_head(od, part[-1], part[-2] if len(part) > 2 else part[0], 16 * SS, col)
        hx, hy = part[-1]
        if frac < 0.999:                                           # the head of the line glows and leaves a bright trail
            tail = part[int(len(part) * 0.72):]
            if len(tail) >= 2:
                od.line(tail, fill=(255, 255, 255, 150), width=lw + SS, joint="curve")
            for gr, ga in ((20, 60), (12, 120)):
                od.ellipse([hx - gr * SS, hy - gr * SS, hx + gr * SS, hy + gr * SS], fill=col[:3] + (ga,))
            od.ellipse([hx - 5 * SS, hy - 5 * SS, hx + 5 * SS, hy + 5 * SS], fill=(255, 255, 255, 255))
        else:                                                      # once drawn, a light travels along it so the line stays alive
            for off in (0.0, 0.5):
                s_ = ((t - r["start"] - r["length"]) / 2.2 + off) % 1.0
                px_, py_ = M.point_on_polyline(xy, s_)
                for gr, ga in ((12, 70), (7, 150)):
                    od.ellipse([px_ - gr * SS, py_ - gr * SS, px_ + gr * SS, py_ + gr * SS], fill=(255, 255, 255, ga))
        if frac >= 0.7:
            mid = M.point_on_polyline(xy, 0.5)
            km = int(round(_km(r["a"], r["b"]) / 10.0) * 10)
            route_marks.append(((r["label"] + " · " if r["label"] and r["label"].upper() != "ILLUSTRATIVE" else "") + f"≈ {km:,} KM STRAIGHT LINE",
                                (mid[0] / SS, mid[1] / SS), True))

    # glyphs
    for gl in g["glyphs"]:
        if t < gl["start"]:
            continue
        cx, cy = P(gl["p"]["lat"], gl["p"]["lon"])
        off = (gl["dx"], gl["dy"]) if (gl["dx"] or gl["dy"]) else ((20, -20) if gl["kind"] == "drone" else (-38, -34) if gl["kind"] == "sticker" else (0, 0))   # beside the marker, not on it
        cx, cy = cx + off[0] * SS, cy + off[1] * SS
        k = M.ease_out(M.ramp(t, gl["start"], 0.35))
        if gl["kind"] == "explosion":
            _star(od, cx, cy, (17 + 3 * math.sin((t - gl["start"]) * 5)) * SS * k, AMBER)
            _star(od, cx, cy, 8 * SS * k, (255, 120, 40, 255), 0.4)
        elif gl["kind"] == "sticker":
            sx, sy = cx, cy
            rr = int(30 * SS * k)
            od.ellipse([sx - rr, sy - rr, sx + rr, sy + rr], fill=HALO[:3] + (int(215 * k),), outline=(200, 206, 216, int(230 * k)), width=SS)
            size = max(8, int(40 * SS * k))
            stk = ST.draw_sticker(gl["name"] or "question", size)
            ov.alpha_composite(stk, (int(sx - size / 2), int(sy - size / 2)))
        elif gl["kind"] == "swarm":
            ang = -0.6 + math.pi                                    # from the east unless a heading is given
            if gl["h"]:
                hx, hy = P(gl["h"]["lat"], gl["h"]["lon"])
                ang = math.atan2(cy - hy, cx - hx)
            for j in range(4):                                      # four arrows fly in toward the place, one after another, and repeat
                u = ((t - gl["start"]) / 2.6 + j * 0.23) % 1.0
                dist = (150 - 130 * M.ease_out(u)) * SS
                spread = (j - 1.5) * 16 * SS
                px_ = cx + math.cos(ang) * dist - math.sin(ang) * spread
                py_ = cy + math.sin(ang) * dist + math.cos(ang) * spread
                a_ = int(255 * k * min(1.0, 4 * (1 - u)) * min(1.0, 5 * u))
                _chevron(od, px_, py_, ang + math.pi, 9 * SS, (236, 214, 200, a_))
        elif gl["kind"] == "drone":
            ang = -0.6
            if gl["h"]:
                hx, hy = P(gl["h"]["lat"], gl["h"]["lon"])
                ang = math.atan2(hy - cy, hx - cx)
            _chevron(od, cx, cy, ang, 14 * SS * k, (214, 218, 224, 255))
        else:
            for off in (0.0, 0.5):
                sc, al = M.pulse(t - gl["start"] + off * T.PULSE_S)
                rr = 12 * sc * SS
                od.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=RED[:3] + (int(210 * al * k),), width=2 * SS)

    # markers: glow, ring, core
    for pl in g["places"]:
        if t < pl["start"]:
            continue
        cx, cy = P(pl["lat"], pl["lon"])
        k = M.ease_out(M.ramp(t, pl["start"], 0.35))
        cy -= (1 - k) * 18 * SS                                   # the marker drops in
        col = pl["colour"]
        if pl.get("site"):
            continue                                              # strategic sites get their own typed marker after this pass
        if pl["kind"] == "zone":
            rr = 30 * SS
            for seg in MP._dashes([(cx + rr * math.cos(a / 40 * 2 * math.pi), cy + rr * math.sin(a / 40 * 2 * math.pi)) for a in range(41)], 8 * SS, 6 * SS):
                od.line(seg, fill=col[:3] + (int(230 * k),), width=3 * SS)
        else:
            if theme == "tactical":
                for gr, ga in ((26, 26), (19, 44)):                # soft glow under the ring
                    rr = gr * SS
                    od.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=col[:3] + (int(ga * k),))
            if pl["kind"] == "ring":
                for off in (0.0, 0.5):
                    sc, al = M.pulse(t - pl["start"] + off * T.PULSE_S)
                    rr = 13 * sc * SS
                    od.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=col[:3] + (int(220 * al * k),), width=2 * SS)
            rr = 13 * SS
            od.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=HALO[:3] + (int(220 * k),), width=5 * SS)
            od.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=col[:3] + (int(240 * k),), width=3 * SS)
        age = t - pl["start"]
        if 0.0 < age < 1.0:                                       # one expanding ripple when the place is named
            kk = M.ease_out(age / 1.0)
            rr = (12 + 44 * kk) * SS
            od.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=col[:3] + (int(190 * (1 - kk)),), width=2 * SS)
        rr = 6 * SS * (0.4 + 0.6 * k)
        od.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=col[:3] + (int(255 * k),))
    img = Image.alpha_composite(img, ov.reduce(SS))
    for pl in g["places"]:
        if pl.get("site"):
            sx, sy = view.pt(pl["lat"], pl["lon"])
            ME.draw_site(img, sx, sy, pl["site"], t - pl["start"])
    def view_at_time(tt: float) -> MP.View:
        return _tilted(_cine(_camera(views, tt, max(dur, 0.1), ft)[0], g, tt, dur, enter), params, tt, enter is not None)

    _banner_and_inset(img, params, g, view, t, view_at_time, dur)       # map_events: count banner, round picture of the scene's own clip
    for iso, (fx, fy), fs in flag_marks:
        _map_flag(img, iso, fx, fy - 30, t - fs)

    # text layer
    d = ImageDraw.Draw(img)
    fb = T.font("bold", 13)
    badge_text = str(params.get("badge") or (FL_BADGE if fl_info and fl_info.get("drawn") else CTL_BADGE if ctl_info and ctl_info.get("events") else BADGE_DEFAULT)).upper()
    bw = int(L.spaced_width(d, badge_text, fb, 0.08)) + 22
    badge = (20, 16, 20 + bw, 16 + 28)
    d.rectangle(badge, fill=(10, 12, 16, 240), outline=(170, 176, 186, 255), width=1)
    L.spaced(d, (31, 22), badge_text, fb, (224, 228, 234, 255), 0.08)
    reserved = [badge]
    chips = _chip_defaults(params)
    if any("group" in c for c in chips):                                   # the stack clears: only the latest group that has started
        firsts: Dict[Any, float] = {}
        for c in chips:
            firsts[c.get("group")] = min(firsts.get(c.get("group"), 1e9), float(c["start"]))
        live = [gk for gk, s0 in firsts.items() if s0 <= t]
        cur = max(live, key=lambda gk: firsts[gk]) if live else min(firsts, key=lambda gk: firsts[gk])
        chips = [c for c in chips if c.get("group") == cur]
    if chips:
        first = min(float(c["start"]) for c in chips)
        layout = _chip_stack(img, chips, t, W - 24 - 14, 76, draw=False)
        if any("group" in c for c in chips):                               # building-map cards float on the map (no column behind them)
            reserved.append((min(r[0] for r in layout), 76, W - 24, max((r[3] for r in layout), default=200)))
        else:
            reserved.append(_panel(img, t, first, max((r[3] for r in layout), default=200)))
        reserved += _chip_stack(img, chips, t, W - 24 - 14, 76)
    if extra_panel:
        reserved.append(_number_panel(img, extra_panel, t))
    reserved.append(_scale_bar(img, view))
    loc = FX.locator(img, view, look, theme, [(pl["lat"], pl["lon"]) for pl in g["places"]], 20, 52, M.ease_out(M.ramp(t, 0.5, 0.5)))
    if loc:
        reserved.append(loc)
    if fl_info and fl_info.get("drawn"):                                  # the data stamp (what / when / who) beside the locator
        reserved.append(FL.draw_stamp(img, fl_info.get("current_spec") or fl_spec, (loc[2] + 8) if loc else 20, badge[3] + 6 if not loc else loc[1], t))
        if fl_info.get("ticker"):                                         # a sequence: the big date ticker sits above the scale bar
            if theme == "political":                                      # the colour key owns the bottom-left corner
                reserved.append(FL.draw_ticker(img, fl_info["ticker"], W - 24, H - 140, right=True))
            else:
                reserved.append(FL.draw_ticker(img, fl_info["ticker"], 24, H - 176))
        d = ImageDraw.Draw(img)
    if theme == "political":
        n_leg = min(4, len(_fills(params, theme)))
        reserved.append((20, H - 84 - 22 * n_leg, 330, H - 82))           # the fill legend
    for pl in g["places"]:                                                # labels never sit on any marker (placed or not yet dropped)
        mx0, my0 = view.pt(pl["lat"], pl["lon"])
        reserved.append((int(mx0 - 21), int(my0 - 21), int(mx0 + 21), int(my0 + 21)))
    placer = MP.Placer((24, 56, W - 24, H - 24), reserved)
    fl = T.font("display", 27)
    fs = T.font("bold", 13)
    marker_pts: List[Tuple[float, float]] = []
    for pl in g["places"]:
        cx, cy = view.pt(pl["lat"], pl["lon"])
        marker_pts.append((cx, cy))
        if t < pl["start"] + 0.15:
            continue
        if not (10 <= cx <= W - 10 and 10 <= cy <= H - 10):
            continue
        txt = pl["label"].upper()
        tb = d.textbbox((0, 0), txt, font=fl, stroke_width=3)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        r = placer.first_free(MP._side_candidates(cx, cy, tw + 8, th + 8, 25))
        if r is None:
            info["labels"].append((txt, None))
            continue
        placer.take(txt, r)
        k = M.ease_out(M.ramp(t, pl["start"] + 0.15, 0.3))
        lay = Image.new("RGBA", (tw + 20, th + 20), (0, 0, 0, 0))
        _outlined(ImageDraw.Draw(lay), (10 - tb[0], 10 - tb[1]), txt, fl, WHITE)
        img.alpha_composite(L.fade(lay, k), (r[0] - 6, r[1] - 6))
        info["labels"].append((txt, r))
        if pl.get("site") and ME.TYPE_LABEL.get(pl["site"]):                # a strategic site says what it is under its name
            tt = ME.TYPE_LABEL[pl["site"]]
            ftt = T.font("bold", 11)
            tr = (r[0], r[3] + 1, r[0] + int(L.spaced_width(d, tt, ftt, 0.2)) + 4, r[3] + 16)
            if placer.free(tr):
                placer.take(tt, tr)
                tl = Image.new("RGBA", img.size, (0, 0, 0, 0))
                L.spaced(ImageDraw.Draw(tl), (tr[0] + 2, tr[1] + 1), tt, ftt, AMBER[:3] + (255,), 0.2)
                img.alpha_composite(L.fade(tl, k))
    for label, (rx, ry), rk in region_tags:                               # region name tags, below the subject's own labels in priority
        txt = label.upper()
        rf = T.font("bold", 15)
        rw = int(L.spaced_width(d, txt, rf, 0.12)) + 18
        r = placer.first_free([(rx - rw / 2, ry - 12, rx + rw / 2, ry + 12)])
        if r is None:
            continue
        placer.take(txt, r)
        lay = Image.new("RGBA", (rw, 24), (0, 0, 0, 0))
        ld = ImageDraw.Draw(lay)
        ld.rectangle([0, 0, rw - 1, 23], fill=(10, 12, 16, 225), outline=(246, 196, 52, 255))
        L.spaced(ld, (9, 4), txt, rf, (246, 238, 214, 255), 0.12)
        img.alpha_composite(L.fade(lay, rk), (int(r[0]), int(r[1])))
    for text, (mx, my), _ill in route_marks:
        txt = (text.upper() + " · " if text and text.upper() != "ILLUSTRATIVE" else "") + "ILLUSTRATIVE"
        w_ = int(L.spaced_width(d, txt, fs, 0.08)) + 18
        r = placer.first_free([(mx - w_ / 2, my - 12, mx + w_ / 2, my + 12), (mx - w_ / 2, my - 38, mx + w_ / 2, my - 14),
                               (mx - w_ / 2, my + 14, mx + w_ / 2, my + 38)])
        if r is None:
            continue
        placer.take(txt, r)
        d.rectangle(r, fill=(10, 12, 16, 240), outline=(170, 176, 186, 255), width=1)
        L.spaced(d, (r[0] + 9, r[1] + 6), txt, fs, (224, 228, 234, 255), 0.08)

    if fl_info and fl_info.get("labels"):
        info["frontline_labels"] = FL.draw_labels(img, fl_info, placer)
        d = ImageDraw.Draw(img)
    if ctl_info and ctl_info.get("chips"):
        info["control_chips"] = ME.draw_chips(img, ctl_info, placer)
        d = ImageDraw.Draw(img)

    # quiet context: cities, countries, seas, rivers (never over the subject's own labels)
    fc, fcs = T.font("regular", 17), T.font("display", 24)
    k_ctx = M.ease_out(M.ramp(t, 0.2, 0.6))
    ctx = Image.new("RGBA", img.size, (0, 0, 0, 0))
    cd = ImageDraw.Draw(ctx)
    anchor_view = views[0]
    for name, (lon, ym) in _country_anchors(anchor_view):
        x, y = view.px(lon, ym)
        x, y = float(x), float(y)
        if not (40 <= x <= W - 40 and 70 <= y <= H - 50):
            continue
        sp = 0.22
        wtxt = int(L.spaced_width(cd, name, fcs, sp))
        r = placer.first_free([(x - wtxt / 2, y - 14, x + wtxt / 2, y + 14)])
        if r is None:
            continue
        placer.take(name, r)
        col = (200, 206, 216, 112) if theme == "tactical" else (255, 255, 255, 140)       # context stays quieter than the subject
        L.spaced(cd, (r[0], r[1]), name, fcs, col, sp)
        info["context_labels"].append(name)
    for sea, (la, lo) in G.SEAS.items():
        r = None
        wtxt = int(L.spaced_width(cd, sea, fc, 0.3))
        for (la2, lo2) in ((la, lo),) + tuple(G.SEA_ALT.get(sea, ())):
            x, y = view.pt(la2, lo2)
            if not (60 <= x <= W - 60 and 80 <= y <= H - 60):
                continue
            if not all(_is_sea(basecrop, x + dx, y, theme, look) for dx in (-wtxt / 2 + 4, 0, wtxt / 2 - 4)):
                continue
            r = placer.first_free([(x - wtxt / 2, y - 11, x + wtxt / 2, y + 11)])
            if r is not None:
                break
        if r is None:
            continue
        placer.take(sea, r)
        L.spaced(cd, (r[0], r[1]), sea, fc, (96, 140, 190, 190) if theme == "tactical" else (150, 186, 236, 200), 0.3)
        info["context_labels"].append(sea)
    named = {pl["label"].lower() for pl in g["places"]} | {pl["name"].lower() for pl in g["places"]}
    cities = sorted(G.context_cities(), key=lambda c: -float(c["w"]))
    shown = 0
    for c in cities:
        if shown >= 12 or str(c["n"]).lower() in named:
            continue
        x, y = view.pt(float(c["lat"]), float(c["lon"]))
        if not (30 <= x <= W - 30 and 70 <= y <= H - 50):
            continue
        if any(math.hypot(x - mx, y - my) < 34 for mx, my in marker_pts):
            continue
        name = str(c["n"])
        tb = cd.textbbox((0, 0), name, font=fc, stroke_width=2)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        r = placer.first_free(MP._side_candidates(x, y, tw + 6, th + 6, 8)[:4])
        if r is None:
            continue
        placer.take(name, r)
        cd.ellipse([x - 3.5, y - 3.5, x + 3.5, y + 3.5], fill=LABEL_CTX, outline=HALO, width=1)
        _outlined(cd, (r[0] + 3 - tb[0], r[1] + 3 - tb[1]), name, fc, LABEL_CTX, 2)
        info["context_labels"].append(name)
        shown += 1
    img = Image.alpha_composite(img, L.fade(ctx, k_ctx * 0.82))
    d = ImageDraw.Draw(img)
    if theme == "political":
        shown_f = [f for f in fills if float(f.get("start") or 0.0) <= t and _fill_in_view(f, vb_now)][:4]    # a key only for what is on screen
        lx, ly = 26, H - 80 - 22 * len(shown_f)
        fl2 = T.font("bold", 14)
        for i, fl in enumerate(shown_f):
            nm = str(fl.get("name") or fl.get("iso3") or "").title()
            feat = G.find_country(str(fl.get("iso3") or fl.get("name") or ""))
            nm = feat.name if feat is not None else nm
            d.rectangle([lx, ly + i * 22, lx + 16, ly + i * 22 + 14], fill=tuple(POL_FILL.get(str(fl.get("role")), NEIGH_P + (255,)))[:3] + (255,), outline=(236, 238, 242, 255))
            d.text((lx + 24, ly + i * 22 - 1), nm.upper(), font=fl2, fill=WHITE, stroke_width=2, stroke_fill=HALO)
    ft_ = T.font("regular", 12)
    src = FL.source_line(fl_info.get("current_spec") or fl_spec) if fl_info and fl_info.get("drawn") else "Map data: Natural Earth (public domain). Schematic."
    if RL.enabled() and _RELIEF_OF.get(id(mosaic)):
        src = "Terrain: Mapzen / Tilezen elevation (SRTM, GMTED, ETOPO).  " + src
    d.text((W - 24 - d.textlength(src, font=ft_), H - 22), src, font=ft_, fill=(150, 156, 166, 255), stroke_width=2, stroke_fill=HALO)
    img = Image.alpha_composite(Image.new("RGBA", img.size, (0, 0, 0, 255)), img)     # the card is opaque: boxes drawn with alpha settle on black
    return img, info


def _number_panel(img: Image.Image, spec: dict, t: float) -> Tuple[int, int, int, int]:
    """Black info panel bottom right: kicker, big figure, line (the tac_route distance panel)."""
    d = ImageDraw.Draw(img)
    fk, fn, fl = T.font("bold", 13), T.font("display", 62), T.font("regular", 16)
    w, h = 360, 142
    k = M.ease_out(M.ramp(t, float(spec.get("start", 1.6)), 0.4))
    box = (W - 28 - w, H - 44 - h, W - 28, H - 44)
    if k > 0:
        lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ld = ImageDraw.Draw(lay)
        ld.rectangle([0, 0, w, h], fill=(10, 12, 16, 245))
        ld.rectangle([0, 0, 5, h], fill=AMBER)
        L.spaced(ld, (20, 14), str(spec.get("kicker", "")).upper(), fk, AMBER, 0.1)
        ld.text((20, 30), str(spec.get("figure", "")), font=fn, fill=WHITE)
        ld.text((20, 108), str(spec.get("line", "")), font=fl, fill=(190, 194, 200, 255))
        img.alpha_composite(L.fade(lay, k), (box[0] - int((1 - k) * 40), box[1]))
    return box


def inset_side(pl: Dict[str, Any], start: float, dur: float, view_at_time: Optional[Callable[[float], Any]]) -> int:
    """+1 = the round picture sits right of its pin, -1 = left. Decided once for the whole map from where the pin sits on average while
    the picture is up, so a camera that drifts the pin across the middle of the screen never flips the picture from side to side each frame."""
    if view_at_time is None or dur <= start:
        return 1
    n = 6
    xs = [view_at_time(start + (dur - start) * i / (n - 1)).pt(pl["lat"], pl["lon"])[0] for i in range(n)]
    return -1 if sum(xs) / n > W / 2 else 1


def _banner_and_inset(img: Image.Image, params: dict, g: Dict[str, Any], view: Any, t: float,
                      view_at_time: Optional[Callable[[float], Any]] = None, dur: float = 0.0) -> None:
    """banner {text, sub, start}: the narration's count big at the top ('1,214 DRONES' / '29 OCTOBER').
    inset {place, video, at, start}: a round picture of the scene's own clip in a white ring, pinned to the named place by a short line;
    its side of the pin is fixed for the whole map (inset_side)."""
    bn = params.get("banner") if isinstance(params.get("banner"), dict) else None
    if bn and t >= float(bn.get("start", 0.6)):
        k = M.ease_out(M.ramp(t, float(bn.get("start", 0.6)), 0.35))
        lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        f, fs = T.font("display", 58), T.font("bold", 22)
        txt, sub = str(bn.get("text") or "").upper(), str(bn.get("sub") or "").upper()
        tw = d.textlength(txt, font=f)
        y = 64 + int(12 * (1 - k))
        d.text(((W - tw) / 2 + 3, y + 3), txt, font=f, fill=(0, 0, 0, 170))
        d.text(((W - tw) / 2, y), txt, font=f, fill=(255, 255, 255, 255))
        if sub:
            sw = d.textlength(sub, font=fs)
            d.text(((W - sw) / 2, y + 66), sub, font=fs, fill=(255, 255, 255, 230), stroke_width=2, stroke_fill=(0, 0, 0, 200))
        img.alpha_composite(L.fade(lay, k))
    ins = params.get("inset") if isinstance(params.get("inset"), dict) else None
    if not ins or t < float(ins.get("start", 1.0)):
        return
    pl = next((p for p in g["places"] if str(p["name"]).lower() == str(ins.get("place") or "").lower()), g["places"][0] if g["places"] else None)
    if pl is None:
        return
    from . import graphics_lib as GL

    fr_ = GL._still(str(ins.get("video") or ""), float(ins.get("at", 1.0)))
    if fr_ is None:
        return
    k = M.ease_out(M.ramp(t, float(ins.get("start", 1.0)), 0.4))
    R = int(110 * (0.6 + 0.4 * k))
    px, py = view.pt(pl["lat"], pl["lon"])
    side = inset_side(pl, float(ins.get("start", 1.0)), dur, view_at_time) if view_at_time is not None else (-1 if px > W / 2 else 1)
    cx = int(min(W - R - 30, max(R + 30, px + 190 * side)))
    cy = int(min(H - R - 40, max(R + 90, py - 120)))
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    d.line([(px, py), (cx, cy)], fill=(255, 255, 255, 220), width=3)
    d.ellipse([cx - R - 6, cy - R - 6, cx + R + 6, cy + R + 6], fill=(255, 255, 255, 255))
    disc = GL._cover(fr_, 2 * R, 2 * R, 1.0 + 0.05 * k).convert("RGBA")
    m = Image.new("L", (2 * R, 2 * R), 0)
    ImageDraw.Draw(m).ellipse([0, 0, 2 * R - 1, 2 * R - 1], fill=255)
    disc.putalpha(m)
    lay.alpha_composite(disc, (cx - R, cy - R))
    img.alpha_composite(L.fade(lay, k))


def tac_map(t: float, dur: float, params: dict) -> Optional[Image.Image]:
    p = params if isinstance(params, dict) else {}
    off, tot = float(p.get("t_offset") or 0.0), float(p.get("total_dur") or 0.0)
    return _render(p, t + off, tot if tot > 0 else dur)[0]


def tac_route(t: float, dur: float, params: dict) -> Optional[Image.Image]:
    p = dict(params if isinstance(params, dict) else {})
    a, _ = resolve_place(p.get("from"))
    b, _ = resolve_place(p.get("to"))
    sub = {"theme": p.get("theme", "tactical"), "places": [p.get("from"), p.get("to")] if a and b else [], "badge": p.get("badge"), "context_fill": p.get("context_fill")}
    if a and b:
        km = int(round(_km(a, b) / 10.0) * 10)
        sub["routes"] = [{"from": p["from"], "to": p["to"], "style": p.get("style", "dashed_red"), "label": p.get("label", ""), "start": 0.8,
                          "length": 1.4}]
        panel = {"kicker": "STRAIGHT-LINE DISTANCE", "figure": f"≈ {km:,} km", "line": f"{a['name']} to {b['name']} · not a flight path",
                 "start": 1.6}
    else:
        panel = None
        sub["frame"] = p.get("frame", "ukraine")
    img, _ = _render(sub, t, dur, panel)
    if sub.get("_skipped"):
        p["_skipped"] = sub["_skipped"]
    return img


def view_at(params: dict, t: float, dur: float) -> Tuple[float, float, float]:
    """(cx, cy, hw) of the camera at t without drawing anything (for map-to-map continuity)."""
    theme = "political" if str(params.get("theme") or "tactical") == "political" else "tactical"
    p = dict(params)
    g = _gather(p)
    views = _views(p, g, (W, H), [], theme, _has_panel(p, None))
    ft = p.get("focus_times") if g["steps"] and len(p.get("focus_times") or []) == len(views) else None
    v, _ = _camera(views, t, max(dur, 0.1), ft)
    v = _cine(v, g, t, dur, _enter_view(p))
    return (v.cx, v.cy, v.hw)


def render_info(params: dict, t: float, dur: float = 8.0) -> dict:
    """What a frame contains (resolved places, skipped names, label rectangles) for tests and the plan report."""
    p = dict(params)
    off, tot = float(p.get("t_offset") or 0.0), float(p.get("total_dur") or 0.0)
    return _render(p, t + off, tot if tot > 0 else dur)[1]


TACTICAL_CARDS = {"tac_map": tac_map, "tac_route": tac_route}
