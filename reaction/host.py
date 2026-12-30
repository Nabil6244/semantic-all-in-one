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
import re
import sys
from pathlib import Path
from typing import Dict

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


# the channel's own host: not Dale (the prepper rancher) or Marcus (the real-estate host)
TOM = {
    "name": "Tom",
    "who": "man",
    "tagline": "Real stories, real numbers",
    "look": ("Tom, an American man in his early fifties, short neatly combed greying brown hair, clean-shaven, a calm "
             "trustworthy face with kind, slightly tired eyes and crow's feet, wearing a charcoal crew-neck sweater over a "
             "light-blue collared shirt"),
    "set": ("seated at a wooden table in a modest suburban American kitchen in the evening: a small stack of opened "
            "envelopes and bills and a closed laptop on the table beside him, a warm pendant light above, white kitchen "
            "cabinets and a window with dusk light softly out of focus behind him"),
    "voice": "Charon",       # on Flow's Voices tab (Orus is not, 2026-12-14)
    "voice_performance": ("calm, measured, reasonable American man in his early fifties, like a trusted local news anchor: "
                          "warm but serious, unhurried, never mocking"),
}
DEFAULT_HOST = "tom"


def ensure_host(name: str = DEFAULT_HOST, log=print, cancel=None):
    """The channel host's pack (portrait + set made once in Flow, free pictures). Returns prepper_host meta or None."""
    import shutil
    from prepper_host import director, flow
    from prepper_host import host as _host
    name = (name or DEFAULT_HOST).lower()
    if name != "tom":
        return _host.load(name)
    d = _host.HOSTS / name
    d.mkdir(parents=True, exist_ok=True)
    if not (d / "host.json").is_file():
        (d / "host.json").write_text(json.dumps(TOM, indent=1), encoding="utf-8")
    if (d / "portrait.png").is_file() and (d / "set.png").is_file():
        return _host.load(name)
    look, setting = TOM["look"], TOM["set"]
    portrait_p = (f"Photorealistic waist-up portrait photo of {look}, facing the camera, plain light-grey studio background, "
                  "soft even light, sharp focus, natural skin texture, no text, no logos")
    set_p = (f"Photorealistic photo, medium shot, 16:9: {look}, {setting}. He looks into the camera mid-sentence with a "
             "small open-hand gesture, like a calm YouTube commentary host. Natural light, no text, no logos, no watermark")
    with flow.Session(log=log) as fs:
        if not (d / "portrait.png").is_file():
            k = director.key_of(f"rx_portrait|{portrait_p}")
            if not flow.have(k):
                fs.pictures({k: portrait_p}, refs=None, cancel=cancel)
            if flow.have(k):
                shutil.copy2(flow.have(k), d / "portrait.png")
                log("reaction host: Tom's portrait made")
        if (d / "portrait.png").is_file() and not (d / "set.png").is_file():
            meta = _host.load(name)
            k = director.key_of(f"rx_set|{set_p}")
            if not flow.have(k):
                fs.pictures({k: set_p}, refs=_host.refs(meta), cancel=cancel)
            if flow.have(k):
                shutil.copy2(flow.have(k), d / "set.png")
                log("reaction host: Tom's set made")
    return _host.load(name) if (d / "portrait.png").is_file() else None


def on_camera(seg: Dict, max_words: int) -> bool:
    if seg.get("kind") not in ("host", "verdict") or seg.get("on_camera") is False:
        return False
    return 0 < len(str(seg.get("say", "")).split()) <= max_words


_JOINS = {"before", "after", "and", "but", "because", "when", "while", "until", "so", "or", "which", "that", "who",
          "since", "then", "if", "unless", "though", "although"}


def pieces(text: str, max_words: int = 12) -> list:
    """A long host line as on-camera pieces of at most max_words: sentence ends first, then commas, then halves."""
    out = []
    for sent in re.split(r"(?<=[.?!])\s+", text.strip()):
        if not sent:
            continue
        if len(sent.split()) <= max_words:
            out.append(sent)
            continue
        cur = []
        for part in re.split(r"(?<=[,;:])\s+", sent):
            pw = part.split()
            if cur and len(cur) + len(pw) > max_words:
                out.append(" ".join(cur))
                cur = []
            while len(pw) > max_words:              # one clause too long: cut before a joining word near the middle
                n = -(-len(pw) // -(-len(pw) // max_words))
                joins = [k for k, w in enumerate(pw) if 3 <= k <= max_words and w.lower().strip(",") in _JOINS]
                if joins:
                    n = min(joins, key=lambda k: abs(k - n))
                out.append(" ".join(pw[:n]))
                pw = pw[n:]
            cur += pw
        if cur:
            out.append(" ".join(cur))
    # join short sentences into one clip while they fit ("Fifty-nine. Ten years at one company. Never fired once.")
    merged = []
    for piece in out:
        if merged and len(merged[-1].split()) + len(piece.split()) <= max_words:
            merged[-1] += " " + piece
        else:
            merged.append(piece)
    return merged


def split_long(plan: Dict, max_words: int) -> int:
    """Every host line longer than one Flow clip becomes several host segments (the host stays on camera).
    The stat card rides on the first piece, a prompt / subscribe nudge on the last."""
    segs, n = [], 0
    for s in plan["segments"]:
        if s.get("kind") != "host" or len(str(s.get("say", "")).split()) <= max_words or s.get("on_camera") is False:
            segs.append(s)
            continue
        ps = pieces(s["say"], max_words)
        n += 1
        numeric = re.compile(r"\d|percent|half|third|quarter|million|billion|thousand|hundred|days|months|years", re.I)
        stat_k = next((k for k, t in enumerate(ps) if numeric.search(t) and k > 0 and not numeric.search(ps[0])), 0)
        if s.get("stat") and numeric.search(ps[0]) and len(ps) > 1:
            # the first piece only counts ages / years of a story; the stat sits on the piece with a share or a rule
            share = re.compile(r"percent|half|third|quarter|million|billion|more than|of (all|older|us)", re.I)
            stat_k = next((k for k, t in enumerate(ps) if share.search(t)), stat_k)
        for k, t in enumerate(ps):
            seg = {"kind": "host", "say": t, "_group": n}
            if k == stat_k and s.get("stat"):
                seg["stat"] = s["stat"]
            if k == len(ps) - 1:
                for key in ("prompt", "subscribe"):
                    if s.get(key):
                        seg[key] = s[key]
            segs.append(seg)
    plan["segments"] = segs
    return n


def pick_on_camera(plan: Dict, max_clips: int, max_words: int) -> None:
    """Only max_clips host lines go on camera (Flow clips cost credits); the rest stay on the voice over moving footage.
    Priority: the first host line (the hook reaction), every verdict, the turn into the last chapter, the closing
    question, then lines carrying a stat card, then the rest in order."""
    segs = plan["segments"]
    cands = [i for i, x in enumerate(segs) if x.get("kind") in ("host", "verdict")
             and 0 < len(str(x.get("say", "")).split()) <= max_words and x.get("on_camera") is not False]
    hosts = [i for i in cands if segs[i]["kind"] == "host"]
    chapters = [i for i, x in enumerate(segs) if x.get("kind") == "chapter"]
    order = []
    if hosts:
        order.append(hosts[0])
    order += [i for i in cands if segs[i]["kind"] == "verdict"]
    if chapters:
        order += [i for i in hosts if i > chapters[-1]][:1]
    order += [i for i in reversed(hosts) if str(segs[i]["say"]).rstrip().endswith("?")][:1]
    order += [i for i in hosts if segs[i].get("stat")]
    order += cands
    keep = []
    for i in order:
        if i not in keep:
            keep.append(i)
    keep = set(keep[:max_clips])
    for i in cands:
        if i not in keep:
            segs[i]["on_camera"] = False


def rejoin_off_camera(plan: Dict) -> None:
    """Pieces of one split line that all stay off camera become one voice line again (no pause mid-sentence)."""
    out = []
    for x in plan["segments"]:
        prev = out[-1] if out else None
        if (prev and x.get("_group") and prev.get("_group") == x["_group"]
                and prev.get("on_camera") is False and x.get("on_camera") is False):
            prev["say"] += " " + x["say"]
            for key in ("prompt", "subscribe"):
                if x.get(key):
                    prev[key] = x[key]
            continue
        out.append(x)
    for x in out:
        x.pop("_group", None)
    plan["segments"] = out


def attach(plan_path: Path, host_name: str = "", use_flow: bool = True, log=print, cancel=None,
           max_clips: int = 0) -> int:
    from prepper_host import flow, flowvoice as fv, host as _host
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    name = (host_name or plan.get("host") or DEFAULT_HOST).lower()
    if name == "dale":
        name = DEFAULT_HOST           # the prepper rancher never hosts this channel
    meta = ensure_host(name, log=log, cancel=cancel)
    if not meta:
        raise SystemExit("reaction host: no host pictures yet (Flow could not make them)")
    if split_long(plan, fv.CLIP_WORDS):
        log("reaction host: long lines split into on-camera pieces")
    max_clips = max_clips or int(plan.get("max_host_clips") or 0)
    if max_clips:
        pick_on_camera(plan, max_clips, fv.CLIP_WORDS)
        plan["max_host_clips"] = max_clips
    rejoin_off_camera(plan)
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
    ap.add_argument("--pack-only", action="store_true", help="only make the host's portrait and set")
    ap.add_argument("--max-clips", type=int, default=0, help="at most this many Flow host clips; the rest stay on the voice")
    a = ap.parse_args(argv)
    if a.pack_only:
        print(ensure_host(a.host or DEFAULT_HOST))
        return 0
    attach(Path(a.plan), a.host, not a.no_flow, max_clips=a.max_clips)
    return 0


if __name__ == "__main__":
    sys.exit(main())
