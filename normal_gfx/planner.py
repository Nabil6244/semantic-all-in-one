"""Narration -> gfx-core template events for a Normal Video (nothing is drawn here).

    plan_graphics(words, total, rows, display_timeline, existing_specs, *, captions=False) -> Plan

Two sources, both limited to the templates allowlist.json lets through:
  auto   gfx_templates.auto_events (the Hybrid Map planner): quotes, numbers, shares, records, versions, dates, named people. Each template's
         own extractor fills its slots from the sentence, so a graphic shows only what was said; its pacing rules apply (nothing in the first 4 s,
         6 s apart, 3 a minute, no repeated fact). Every scene is footage, so each graphic is made for footage: a full-screen plate becomes a soft
         backing under the type only (gfx_templates._footage_backing) and nothing opaque ever covers the picture.
  doc    graphics/doc_plan.plan_doc_extras (the Doc Style detectors: a list, three items, day values, a reason, a strong line, the case file, a glitch
         cut) with each look drawn by its gfx-core template (animated) instead of the still PNG.
Reservations: the windows of the graphics the Normal Video's own planner already placed (names, stats, titles), and of each other; a gfx-core number
replaces a plain stat that shows the same number (its id is in Plan.replaced_graphic_ids, for the caller to leave out of the render).
Geographic templates never appear (allowlist), and a template whose required slots the narration does not fill is skipped, never invented.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import gfx_templates as G


@dataclass
class Plan:
    events: List[Dict[str, Any]] = field(default_factory=list)       # gfx-core map_template events (t_in/t_out in narration time)
    replaced_graphic_ids: List[str] = field(default_factory=list)    # plain stats a template replaced
    notes: List[str] = field(default_factory=list)


def allowlist() -> Dict[str, Any]:
    from map_scene.render import _find

    found = _find("normal_gfx/allowlist.json")
    path = found if found is not None else Path(__file__).with_name("allowlist.json")
    return json.loads(Path(path).read_text(encoding="utf-8"))


def allowed(mode: str, data: Optional[dict] = None) -> List[str]:
    data = data or allowlist()
    out = [t for t, v in data["templates"].items() if v["mode"] == mode or (v["mode"] == "full_frame" and data.get("full_frame_enabled") and mode == "doc" and t in data["doc_looks"].values())]
    return sorted(out)


def _enabled(tid: str, data: Optional[dict] = None) -> bool:
    """May this template be drawn at all: auto / doc, or a full-frame card once the switch for those is on."""
    data = data or allowlist()
    mode = data["templates"].get(tid, {}).get("mode")
    return mode in ("auto", "doc") or (mode == "full_frame" and bool(data.get("full_frame_enabled")))


_NUM = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def _stat_events(specs: Sequence[Any]) -> List[Dict[str, Any]]:
    """The plain number graphics (graphics/schema.py STATISTIC / DATA) as the stat dicts the template planner compares against."""
    out = []
    for s in specs:
        if str(getattr(s, "role", "")).upper() not in ("STATISTIC", "DATA"):
            continue
        text = str(getattr(getattr(s, "text", None), "text", "") or "")
        m = _NUM.search(text)
        if not m:
            continue
        try:
            value = float(m.group(0).replace(",", ""))
        except ValueError:
            continue
        sub = str(getattr(getattr(s, "text", None), "secondary_text", "") or "")
        out.append({"id": s.graphic_id, "t_in": float(s.start), "t_out": float(s.end), "value_to": value, "format": text, "sub": sub})
    return out


class _Window:
    """A stand-in with the start/end the Doc Style planner reads (a gfx-core event another planner already placed)."""
    def __init__(self, a: float, b: float):
        self.start, self.end = a, b


def _doc_slots(look: str, params: dict, text: str, t0: float, t1: float) -> Tuple[str, Dict[str, Any]]:
    """(template id, slots) for one Doc Style look, or raises KeyError when the look has no animated twin."""
    tid = allowlist()["doc_looks"][look]
    if look == "checklist":
        return tid, {"title": params["title"], "items": list(params["items"])}
    if look == "rings":
        return tid, {"items": list(params["items"])}
    if look == "forecast":
        rows = [{"label": d, "text": v} for d, v in zip(params["days"], params["values"])]
        return tid, {"title": params["title"], "rows": rows, "unit": params.get("unit", "")}
    if look == "panel":
        return tid, {"title": params["title"], "bullets": list(params["bullets"])}
    if look in ("quote", "quote_card"):
        return tid, {"text": str(params["text"]).upper()}
    if look == "dossier":
        return tid, {"title": params["title"], "rows": [{"label": k.title(), "text": v} for k, v in params["fields"]]}
    if look == "glitch":
        return tid, {}
    raise KeyError(look)


_ONE_LINE_TEXT = ("text_slam", "text_glow", "text_outline")  # one big line: wider than this many characters runs off both edges
_ONE_LINE_MAX = 22
_HEADLINE_MAX = 42  # tag_headline wraps a line up to this long


def _fit_text_template(tid: str, spec: dict, data: dict, notes: Optional[List[str]], scene: Any) -> str:
    """A CSV line too long for a one-line text look ("HOW DID VIETNAM GET SO FAR AHEAD?" as text_slam) is shown with a look that
    wraps instead: tag_headline up to 42 characters, text_word_pop beyond. The words stay the same."""
    text = str(spec.get("text") or "")
    if tid not in _ONE_LINE_TEXT or len(text) <= _ONE_LINE_MAX:
        return tid
    for alt in (("tag_headline",) if len(text) <= _HEADLINE_MAX else ()) + ("text_word_pop",):
        if alt in data["templates"] and data["templates"][alt].get("mode") != "excluded":
            if notes is not None:
                notes.append(f"scene {scene}: {tid} text is {len(text)} characters, shown as {alt} so it fits the screen")
            return alt
    return tid


def csv_events(rows: Sequence[dict], display_timeline: Sequence[Tuple[float, float]], words: Sequence[Tuple[str, float, float]],
               data: Optional[dict] = None, *, notes: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """Events for the rows whose `gfx` cell names a template: {"t": "<template id>", "span": <scenes, default 1>, "<slot>": ...}.
    Shown from just after the scene starts to the end of its span (at least 3 s); a template the allowlist does not let through, or one
    whose slots are wrong, is skipped with a note."""
    data = data or allowlist()
    out: List[Dict[str, Any]] = []
    n = min(len(rows or []), len(display_timeline or []))
    for i in range(n):
        raw = str((rows[i] or {}).get("gfx") or "").strip()
        if not raw:
            continue
        try:
            spec = json.loads(raw)
            tid = str(spec.pop("t"))
            span = max(1, int(spec.pop("span", 1)))
            tid = _fit_text_template(tid, spec, data, notes, (rows[i] or {}).get("scene_number"))
            if tid not in data["templates"] or data["templates"][tid].get("mode") == "excluded":
                raise KeyError(f"template {tid!r} is not allowed in a Normal Video")
            t0 = float(display_timeline[i][0]) + 0.3
            t1 = float(display_timeline[min(n - 1, i + span - 1)][1]) - 0.2
            t1 = max(t1, t0 + 3.0)
            ev, _hold = G.event_for(tid, {}, event_id=f"ngfx_csv_{i + 1}", t_in=t0, t_out=t1, extra=spec, words=words)
        except Exception as exc:
            if notes is not None:
                notes.append(f"scene {(rows[i] or {}).get('scene_number')}: CSV graphic skipped ({exc})")
            continue
        ev["template"] = G._footage_backing(ev["template"])
        ev["over_footage"] = True
        ev["from_csv"] = True
        if out and ev["t_in"] < out[-1]["t_out"]:
            if notes is not None:
                notes.append(f"scene {(rows[i] or {}).get('scene_number')}: CSV graphic skipped (overlaps the one before)")
            continue
        out.append(ev)
    return out


def _fill_on() -> bool:
    """The Hybrid clip-fill (text cards and layouts over about 60 % of the clips) for a Normal Video whose scenes are all real footage
    clips: settings.json "normal_hybrid_fill", passed by the app as SYT_NORMAL_GFX_FILL=1. Off by default (the look of other videos stays)."""
    import os

    return os.environ.get("SYT_NORMAL_GFX_FILL") == "1"


def plan_graphics(words: Sequence[Tuple[str, float, float]], total: float, rows: Sequence[dict], display_timeline: Sequence[Tuple[float, float]],
                  existing_specs: Sequence[Any], *, captions: bool = False, log=print) -> Plan:
    data = allowlist()
    plan = Plan()
    taken: List[Tuple[float, float]] = [(float(s.start), float(s.end)) for s in existing_specs or []
                                        if str(getattr(s, "decision", "")) != "WATERMARK"]
    # ---- csv: the graphics the scene CSV asks for (a `gfx` column), on their own scenes, before anything is planned ----
    try:
        for ev in csv_events(rows, display_timeline, words, data, notes=plan.notes):
            plan.events.append(ev)
            taken.append((ev["t_in"], ev["t_out"]))
    except Exception as exc:
        plan.notes.append(f"CSV graphics skipped ({exc})")
    # ---- auto: the narration's own facts, through the Hybrid planner ----
    try:
        replaced: List[str] = []
        autos = G.auto_events(words, niche="map", taken=taken, total=total, id_prefix="ngfx", enabled=allowed("auto", data),
                              stats=_stat_events(existing_specs), replaced=replaced, footage=[(0.0, float(total))],
                              narration_fill=_fill_on())   # the Hybrid clip-fill and dates recap are for real footage clips: off unless asked
        for ev in autos:
            if str(ev.get("template", {}).get("id")) in data["templates"] and data["templates"][ev["template"]["id"]]["mode"] == "excluded":
                continue
            plan.events.append(ev)
        stats = _stat_events(existing_specs)
        for ev in plan.events:      # which plain stats each template replaces (so a stat goes only when its replacement is really drawn)
            ids = [st["id"] for st in stats if st["id"] in replaced and G.stat_is_redundant(st, ev["template"].get("id"), ev.get("slots") or {})
                   and st["t_in"] - 1.0 < ev["t_out"] and ev["t_in"] < st["t_out"] + 1.0]
            if ids:
                ev["replaces"] = ids
        plan.replaced_graphic_ids = sorted(set(replaced))
    except Exception as exc:
        plan.notes.append(f"narration graphics skipped ({exc})")
    # ---- rules.py: a question the narrator asks, a part title ("Part two"); they take their time before the Doc Style detectors look ----
    try:
        from . import rules as R

        busy = sorted(list(taken) + [(e["t_in"], e["t_out"]) for e in plan.events])
        plan.events += R.new_events(words, total, busy, plan.events, len(plan.events))
    except Exception as exc:
        plan.notes.append(f"question and part-title rules skipped ({exc})")
    # ---- doc: the Doc Style detectors, drawn by their animated templates ----
    try:
        from graphics.doc_plan import plan_doc_extras

        reserved = list(existing_specs or []) + [_Window(e["t_in"], e["t_out"]) for e in plan.events]
        extras = plan_doc_extras(list(rows), list(display_timeline), [r for r in reserved if r not in ()], lambda _k: None, channel="")
        wanted = set(data["doc_looks"])
        for spec in extras:
            look = str((spec.payload or {}).get("doc_look") or "")
            if look not in wanted or not _enabled(data["doc_looks"][look], data):
                continue
            if look in ("quote", "quote_card") and re.search(r"[\"“”]|\b(?:Dr|Mr|Mrs|Ms|Prof|St)\.\s*$", str(getattr(spec.text, "text", "") or "")):
                plan.notes.append(f"{look} skipped: the sentence holds a quotation or was cut at an abbreviation")
                continue                       # a quotation has its own template (quote_card); half a sentence is never shown
            try:
                tid, slots = _doc_slots(look, (spec.payload or {}).get("doc_params") or {}, str(getattr(spec.text, "text", "") or ""), spec.start, spec.end)
                ev, _hold = G.event_for(tid, {}, event_id=f"ngfx_doc_{look}_{len(plan.events) + 1}", t_in=float(spec.start), t_out=float(spec.end), extra=slots, words=words)
            except (KeyError, ValueError) as exc:
                plan.notes.append(f"{look} skipped ({exc})")
                continue
            ev["template"] = G._footage_backing(ev["template"])
            ev["over_footage"] = True
            plan.events.append(ev)
    except Exception as exc:
        plan.notes.append(f"Doc Style graphics skipped ({exc})")
    # ---- the variants (normal_gfx/rules.py): the same facts in the least-used look ----
    try:
        from . import rules as R

        rot = R.Rotation()
        plan.events.sort(key=lambda e: e["t_in"])
        plan.events = [e if e.get("from_csv") else R.adapt(e, rot) for e in plan.events]   # a graphic the CSV names keeps its look
    except Exception as exc:
        plan.notes.append(f"template variants skipped ({exc})")
    plan.events.sort(key=lambda e: e["t_in"])
    # never two at once (the planners reserve each other's windows; this is the guarantee)
    kept: List[Dict[str, Any]] = []
    for e in plan.events:
        if kept and e["t_in"] < kept[-1]["t_out"] - 1e-6:
            plan.notes.append(f"{e['id']} skipped: overlaps {kept[-1]['id']}")
            continue
        kept.append(e)
    plan.events = kept
    moved = keep_text_off_faces(plan.events, rows, display_timeline)
    if moved:
        plan.notes.append(f"{moved} centred text graphic(s) moved to the lower third: they were over a talking-head clip's face")
    return plan


_TALKING_HEAD = re.compile(r"\b(host|presenter|anchor|talking|lip.?sync(?:ed)?|speaker|selfie|vlog|to camera|piece to camera|interview)\b", re.I)
_HOST_TYPES = {"host", "host_clip", "host_video", "talking_head"}
FACE_SAFE_Y = 0.80       # where centred text goes on a talking head: the lower third, under the chin
FACE_SAFE_SCALE = 0.72   # and smaller, so a two-line headline still fits under the face
FACE_SAFE_TEMPLATE = "name_bar"   # a centred text look on a talking head becomes this small lower-left bar (owner, 2026-12-04)


def is_talking_head(row: dict) -> bool:
    """A scene whose picture is a person talking to camera (the host clip): its middle is the face.
    Aligned rows carry only timing and narration; app.py puts the CSV row's asset_type and prompt under "_visual"."""
    row = {**(row.get("_visual") or {}), **{k: v for k, v in row.items() if v not in (None, "")}}
    kind = str(row.get("asset_type") or "").strip().lower()
    if kind in _HOST_TYPES:
        return True
    if kind not in ("local_video", "video", "youtube_video", "flow_video", "manual"):
        return False
    blob = " ".join(str(row.get(k) or "") for k in ("prompt", "visual", "visual_description", "notes"))
    return bool(_TALKING_HEAD.search(blob))


def keep_text_off_faces(events: List[Dict[str, Any]], rows: Sequence[dict], display_timeline: Sequence[Tuple[float, float]]) -> int:
    """In place: nothing big is drawn over a talking head's face. A centred text look (text_slam, text_word_pop ...) on a talking-head
    scene becomes the small lower-left name bar with the same words and timing (owner's choice, 2026-12-04); any other graphic keeps its
    corner and lower-third parts, and its text items in the middle band move down to the lower third and shrink.
    Returns how many graphics were changed."""
    heads = [(float(a), float(b)) for (a, b), r in zip(display_timeline or [], rows or []) if is_talking_head(r or {})]
    if not heads:
        return 0
    moved = 0
    for e in events:
        t0, t1 = float(e["t_in"]), float(e["t_out"])
        if not any(min(t1, b) - max(t0, a) > 0.25 * max(0.01, t1 - t0) for a, b in heads):
            continue
        tpl = e.get("template") or {}
        words = str((e.get("slots") or {}).get("text") or "").strip()
        if tpl.get("family") == "text" and words:
            bar, _hold = G.event_for(FACE_SAFE_TEMPLATE, {"label": words.upper()}, event_id=e["id"], t_in=t0, t_out=t1)
            bar["template"] = G._footage_backing(bar["template"])     # the same soft lower-left backing as a CSV name bar, never at the centre
            for k in ("template", "slots"):
                e[k] = bar[k]
            e.pop("cues", None)
            e["face_safe"] = True
            moved += 1
            continue
        items, changed = [], False
        for it in tpl.get("items") or []:
            at = it.get("at") if isinstance(it, dict) else None
            if (isinstance(at, (list, tuple)) and len(at) == 2 and 0.3 <= float(at[1]) <= 0.7 and ("text" in it or it.get("p") == "text")):
                it = dict(it, at=[at[0], FACE_SAFE_Y], size=round(float(it.get("size", 100)) * FACE_SAFE_SCALE))
                changed = True
            items.append(it)
        shade = tpl.get("shade")
        if changed or (isinstance(shade, dict) and 0.3 <= float((shade.get("at") or [0.5, 0.5])[1]) <= 0.7):
            new = dict(tpl, items=items, dim=min(float(tpl.get("dim", 0) or 0), 0.2))
            if isinstance(shade, dict):       # the soft dark backing goes with the text: a backing left at the centre is a dark patch on the face
                at = shade.get("at") or [0.5, 0.5]
                new["shade"] = dict(shade, at=[at[0], FACE_SAFE_Y], ry=min(float(shade.get("ry", 0.26)), 0.13))
            e["template"] = new
            e["face_safe"] = True
            moved += 1
    return moved
