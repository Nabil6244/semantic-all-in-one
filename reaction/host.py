"""The on-screen host for Reaction Compilation: short host lines (verdicts, hooks, outro) become Flow talking clips.

Reuses Prepper Host's host packs and Flow path (prepper_host.host / .flow / .flowvoice): one 5 s Omni clip per line of at
most 12 words, made once and kept in its library, the host's face and voice the same every time. A longer line stays on
the voice over a card (never a still of the host). A line Flow could not make also falls back to the voice.

    python -m reaction.host out/reaction/<slug>/plan.json [--host dale] [--no-flow]
writes "flow_clip" (+ "clip_in"/"clip_out" around the speech) into every host / verdict segment that has its clip.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def on_camera(seg: Dict, max_words: int) -> bool:
    if seg.get("kind") not in ("host", "verdict") or seg.get("on_camera") is False:
        return False
    return 0 < len(str(seg.get("say", "")).split()) <= max_words


def attach(plan_path: Path, host_name: str = "", use_flow: bool = True, log=print, cancel=None) -> int:
    from prepper_host import flow, flowvoice as fv, host as _host
    plan = json.loads(Path(plan_path).read_text())
    meta = _host.load(host_name or plan.get("host") or "dale")
    segs = [s for s in plan["segments"] if on_camera(s, fv.CLIP_WORDS)]
    jobs = {fv.clip_key(meta, s["say"]): fv.clip_prompt(meta, s["say"]) for s in segs}
    missing = {k: p for k, p in jobs.items() if not flow.have(k, "mp4") or not _host.fresh(flow.have(k, "mp4"), meta)}
    log(f"reaction host: {len(jobs)} on-camera line(s), {len(missing)} to make in Flow "
        f"(about {len(missing) * fv.CREDITS_PER_CLIP} credits)")
    if missing and use_flow:
        try:
            with flow.Session(log=log) as fs:
                fs.clips(missing, refs=_host.refs(meta), cancel=cancel, voice=fv.flow_voice(meta), clip=fv.ONE_CLIP)
        except Exception as e:  # noqa: BLE001 - those lines keep the voice
            log(f"reaction host: Flow trouble ({type(e).__name__}: {e}); those lines keep the voice")
    n = 0
    for s in plan["segments"]:
        s.pop("flow_clip", None)
        if not on_camera(s, fv.CLIP_WORDS):
            continue
        p = flow.have(fv.clip_key(meta, s["say"]), "mp4")
        if p and _host.fresh(p, meta):
            a, b = fv.speech_span(fv._read(p))
            s["flow_clip"], s["clip_in"], s["clip_out"] = str(p), round(a, 2), round(b + 0.25, 2)
            n += 1
    plan["host"] = meta["name"]
    Path(plan_path).write_text(json.dumps(plan, indent=1))
    log(f"reaction host: {n} line(s) on camera, the rest on the voice")
    return n


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m reaction.host")
    ap.add_argument("plan")
    ap.add_argument("--host", default="")
    ap.add_argument("--no-flow", action="store_true", help="only attach clips already made")
    a = ap.parse_args(argv)
    attach(Path(a.plan), a.host, not a.no_flow)
    return 0


if __name__ == "__main__":
    sys.exit(main())
