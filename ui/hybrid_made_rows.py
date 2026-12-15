"""Made-here clips in the Visuals tab (owner, 2026-12-15: "every style shows the clips in the Visuals tab so we can change them
or check live"). Kept outside hybrid/ (a protected folder).

Hybrid's Visuals list (hybrid.app_integration.visual_dicts) has a row only for footage that still has to be fetched. Clips this
app MAKES itself were therefore missing from it: the host's talking clips (hybrid_host.py, beats *_host) and Hometown
Countdown's cards (hometown/, beats *_ht). Here each of them gets a row of its own:

  * numbered from 901 up (never one of the fetched rows' numbers), asset type local_video, with the clip file as a complete
    record in the project's asset manifest, so the row shows READY with its preview and Generate never fetches it;
  * "Use local clip" (or Change source) on such a row replaces the clip: at the next Generate / Render (apply_swaps) the
    beat plays the file the row now has.

Only files that exist are listed (a card not drawn yet gets its row once it is)."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Optional

FIRST = 901
SUFFIXES = {"_host": "host clip", "_ht": "countdown card"}
MADE_BY = "made_rows"


def _kind(beat_id: str) -> Optional[str]:
    for suf, what in SUFFIXES.items():
        if beat_id.endswith(suf):
            return what
    return None


def _made(plan) -> List[tuple]:
    """(scene number, beat, clip index, what) for every made-here clip whose file exists, in plan order."""
    out, n = [], FIRST
    for b in getattr(plan, "beats", None) or []:
        what = _kind(b.id)
        if b.mode != "footage":
            continue
        for k, c in enumerate(b.clips):
            if what is None and "htflow_" not in Path(str(c.asset)).name:
                continue                              # only the host clips, the cards and the Flow pictures made here
            if Path(str(c.asset)).is_file():
                out.append((str(n), b, k, what or "Flow picture"))
                n += 1
    return out


def _span(t: float) -> str:
    return f"{int(t // 60)}:{int(t % 60):02d}"


def _manifest(app):
    from asset_manager import AssetManifest
    ws = getattr(app, "_workspace", None)
    if ws is None:
        return None
    d = Path(ws.hybrid_images_dir)
    d.mkdir(parents=True, exist_ok=True)
    return AssetManifest(d)


def rows(app, plan) -> List[Dict[str, Any]]:
    """Visual Plan rows for the made-here clips (and their manifest records, so they read READY)."""
    try:
        made = _made(plan)
        if not made:
            return []
        man = _manifest(app)
        out = []
        for sn, b, k, what in made:
            path = str(b.clips[k].asset)
            if man is not None:
                rec = man.get(sn) or {}
                theirs = (rec.get("status") == "complete" and rec.get(MADE_BY) is None and rec.get("local_path")
                          and rec["local_path"] != path and Path(rec["local_path"]).is_file())   # the user's "Use local clip": kept
                ours_now = rec.get(MADE_BY) == b.id and rec.get("plan_file") == path and rec.get("status") == "complete"
                if not theirs and not ours_now:
                    man.set(sn, {"source": "manual", "asset_type": "local_video", "type": "video", "prompt": path, "stock_query": "",
                                     "script_segment": b.narration or "", "local_path": path, "status": "complete", "resolved_at": time.time(),
                                     "error": None, MADE_BY: b.id, "plan_file": path, "clip": k})
            label = what if what in ("host clip", "Flow picture") else f"countdown card ({b.id.rsplit('_', 2)[-2] if b.id.count('_') >= 2 else 'card'})"
            words = (b.narration or "").strip()
            out.append({"scene_number": sn, "script_segment": f"{_span(b.start)}  {label} — {words[:90]}".strip(),
                        "asset_type": "local_video", "prompt": path})
        return out
    except Exception as exc:  # noqa: BLE001 - listing must never stop the plan from showing
        try:
            app._append_log(f"[HYBRID] The host clips / cards could not be listed in Visuals: {exc}\n")
        except Exception:
            pass
        return []


def mark_ready(app) -> int:
    """Show the made-here rows READY (the app's own manifest read skips a local_video row: its SceneRow has no text)."""
    try:
        from providers.base import AssetResult, AssetSource, MediaType, SceneStatus
        plan = getattr(app, "_hybrid_plan", None)
        man = _manifest(app)
        if plan is None or man is None:
            return 0
        n = 0
        for sn, b, k, _w in _made(plan):
            rec = man.get(sn) or {}
            path = Path(str(rec.get("local_path") or b.clips[k].asset))
            if not path.is_file():
                continue
            key = f"{int(sn):03d}"
            app._asset_results[key] = AssetResult(scene_number=sn, path=path, media_type=MediaType.VIDEO, source=AssetSource.MANUAL,
                                                  status=SceneStatus.READY, metadata=rec)
            n += 1
        try:
            app._sync_scene_statuses_from_results({f"{int(sn):03d}" for sn, *_ in _made(plan)})
        except Exception:
            pass
        return n
    except Exception:  # noqa: BLE001
        return 0


def numbers(plan) -> List[str]:
    """The made-here rows' numbers (the Visuals table lists them on top of Hybrid's own)."""
    try:
        return [sn for sn, _b, _k, _w in _made(plan)]
    except Exception:
        return []


def fetch_rows(rows):
    """The rows Hybrid fetches for: everything but the made-here rows (they are files already; giving them to the fetch
    shifted its row-to-picture mapping)."""
    out = []
    for r in rows or []:
        try:
            if int(str(r.scene_number)) >= FIRST:
                continue
        except ValueError:
            pass
        out.append(r)
    return out


def apply_swaps(app) -> int:
    """A made-here row the user replaced in the Visuals tab: its beat plays the new file. Returns how many."""
    plan = getattr(app, "_hybrid_plan", None)
    if plan is None:
        return 0
    man = _manifest(app)
    if man is None:
        return 0
    n = 0
    for sn, b, k, _what in _made(plan):
        rec = man.get(sn) or {}
        new = str(rec.get("local_path") or "")
        if rec.get("status") == "complete" and new and new != str(b.clips[k].asset) and Path(new).is_file():
            b.clips[k].asset = new
            man.set(sn, {**rec, MADE_BY: b.id, "plan_file": new})
            n += 1
    if n:
        try:
            app._append_log(f"[HYBRID] {n} host clip(s) / card(s) replaced in the Visuals tab: the video uses the new file(s).\n")
            app._hybrid_set_plan(plan, None)
        except Exception:
            pass
    return n
