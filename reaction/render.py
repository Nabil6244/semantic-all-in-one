"""Render a Reaction Compilation plan (plan.json) into one 1920x1080 video.

Segment kinds (plan["segments"], in order):
    clip     {"path", "start", "end", "words"?, "tag"?, "counter_add"?, "counter_at"?, "stat"?}
    host     {"say", "stat"?: {"value", "caption", "source"}, "flow_clip"?}
    verdict  {"say", "question", "verdict", "good"?: false, "flow_clip"?}
    chapter  {"n", "of", "title"}
A host / verdict line is spoken by the host's Flow talking clip when "flow_clip" points at one (framed like a clip, its
own voice), otherwise by the Edge voice over the blurred last frame. The host is never shown as a still.

Each segment is rendered to its own mp4 (same codec settings), joined without re-encoding, then the music bed is laid
under it, ducked by the speech. Captions, cards, counter and progress bar are one transparent overlay track per segment.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional

from PIL import Image

from reaction import look

ROOT = Path(__file__).resolve().parents[1]
FPS = 30
VENC = ["-c:v", "h264_videotoolbox", "-b:v", "9M", "-pix_fmt", "yuv420p", "-r", str(FPS)]
AENC = ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]
SFX_DIR = ROOT / "assets" / "bundled-sfx"
SFX = {"stat": ["text/text_pop_01.opus", "ui/ui_002.opus"], "counter": ["ui/ui_001.opus", "ui/ui_003.opus"],
       "verdict": ["impact/impact_003.opus", "impact/impact_004.opus"],
       "chapter": ["transition/transition_001.opus", "transition/transition_01.opus"]}
MUSIC = ["dark_fog.opus", "lost_frontier.opus", "interloper.opus"]
TODO = re.compile(r"\bTODO\b|\[HOST", re.I)


def run(cmd: List[str], timeout: int = 1800) -> None:
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {p.stderr[-1500:]}")


def probe(path: str) -> Dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration",
                          "-of", "json", path], capture_output=True, text=True, timeout=60).stdout
    d = json.loads(out or "{}")
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), {})
    has_a = any(s.get("codec_type") == "audio" for s in d.get("streams", []))
    return {"w": v.get("width", 1080), "h": v.get("height", 1920), "dur": float(d.get("format", {}).get("duration", 0)),
            "audio": has_a}


def sfx(kind: str) -> Optional[Path]:
    blocked = lambda f: False  # noqa: E731
    try:
        sys.path.insert(0, str(ROOT))
        from agent_kit.kit import _sfx_blocked as blocked   # the app's by-ear ban list + blocked md5s
    except Exception:  # noqa: BLE001
        pass
    for rel in SFX.get(kind, []):
        f = SFX_DIR / rel
        if f.exists() and not blocked(f):
            return f
    return None


# ---------------------------------------------------------------- overlay track
def overlay_track(events: List[tuple], dur: float, wd: Path, name: str) -> Path:
    """events: (t0, t1, draw(img, local_t0)). Each stretch between event edges becomes one PNG; returns an ffconcat."""
    edges = sorted({0.0, round(dur, 3)} | {round(min(max(e[0], 0), dur), 3) for e in events}
                   | {round(min(max(e[1], 0), dur), 3) for e in events})
    d = wd / f"ov_{name}"
    d.mkdir(parents=True, exist_ok=True)
    lines = ["ffconcat version 1.0"]
    last = None
    for i in range(len(edges) - 1):
        a, b = edges[i], edges[i + 1]
        if b - a < 1 / FPS / 2:
            continue
        im = look.blank()
        for t0, t1, fn in events:
            if t0 <= a + 1e-3 and t1 >= b - 1e-3:
                fn(im, a - t0)
        p = d / f"{i:04d}.png"
        im.save(p, compress_level=1)
        lines += [f"file '{p.name}'", f"duration {b - a:.4f}"]
        last = p
    if last is not None:
        lines.append(f"file '{last.name}'")   # the concat demuxer drops the last duration without this
    f = d / "track.ffconcat"
    f.write_text("\n".join(lines) + "\n")
    return f


def pop_events(t0: float, t1: float, draw) -> List[tuple]:
    """A card that grows in over 3 frames (0.86 -> 0.95 -> 1.0) instead of just appearing."""
    f = 1 / FPS
    return [(t0, t0 + f, lambda im, lt: draw(im, 0.86)), (t0 + f, t0 + 2 * f, lambda im, lt: draw(im, 0.95)),
            (t0 + 2 * f, t1, lambda im, lt: draw(im, 1.0))]


# ---------------------------------------------------------------- segments
def _bg_chain(src_label: str, still: bool) -> str:
    # blur small, then scale up: same look as a big blur at a fraction of the cost
    return (f"[{src_label}]scale=480:270:force_original_aspect_ratio=increase,crop=480:270,gblur=sigma=9,"
            f"scale=1920:1080,eq=brightness=-0.10:saturation=0.85,fps={FPS},format=yuv420p" +
            (",loop=-1:1:0" if still else "") + "[bg]")


def render_segment(seg: Dict, i: int, wd: Path, state: Dict) -> Path:
    out = wd / f"seg_{i:04d}.mp4"
    if out.exists() and out.stat().st_size > 1000 and not seg.get("_dirty"):
        return out
    kind = seg["kind"]
    dur = float(seg["_dur"])
    events: List[tuple] = []
    sfx_at: List[tuple] = []          # (time, file)
    t_start = seg["_t"]
    events.append((0, dur, lambda im, lt: look.draw_progress(im, (t_start + lt) / state["total"])))
    if seg.get("_counter_show"):
        before, after, at = seg["_counter_before"], seg["_counter_after"], seg.get("_counter_at", 0.0)
        label = state["counter_label"]
        if after != before:
            if before:                       # nothing on screen until the first amount lands
                events.append((0, at, lambda im, lt: look.draw_counter(im, label, before)))
            events.append((at, at + 0.35, lambda im, lt: look.draw_counter(im, label, after, flash=True)))
            events.append((at + 0.35, dur, lambda im, lt: look.draw_counter(im, label, after)))
            if sfx("counter"):
                sfx_at.append((at, sfx("counter")))
        else:
            events.append((0, dur, lambda im, lt: look.draw_counter(im, label, before)))

    inputs: List[str] = []
    fg = seg.get("path") if kind == "clip" else seg.get("flow_clip")
    if fg and not Path(fg).exists():
        fg = None
    a_src = None
    if fg:
        info = probe(fg)
        box = look.fit_clip(info["w"], info["h"])
        start = float(seg.get("start", 0)) if kind == "clip" else float(seg.get("clip_in", 0))
        inputs += ["-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", fg]
        mask = wd / f"mask_{box[2]}x{box[3]}.png"
        if not mask.exists():
            look.clip_mask(box[2], box[3]).save(mask)
        inputs += ["-loop", "1", "-i", str(mask)]
        border = look.clip_border(box)
        events.insert(0, (0, dur, lambda im, lt: im.alpha_composite(border)))
        vf = [_bg_chain("0:v", False),
              f"[0:v]scale={box[2]}:{box[3]},fps={FPS},format=rgba[fg0]", f"[1:v]format=gray,scale={box[2]}:{box[3]}[m]",
              "[fg0][m]alphamerge[fg]", f"[bg][fg]overlay={box[0]}:{box[1]}:shortest=1[v1]"]
        a_src = "0:a" if info["audio"] else None
        ov_in = 2
    else:
        still = seg.get("_bg_still")
        inputs += ["-loop", "1", "-t", f"{dur:.3f}", "-i", still]
        vf = [_bg_chain("0:v", False).replace("[bg]", "[v1]")]
        ov_in = 1

    words = seg.get("_words") or []
    t0w = float(seg.get("start", 0)) if kind == "clip" else 0.0
    if kind == "clip":
        if seg.get("tag"):
            tag = seg["tag"]
            events.append((0, dur, lambda im, lt: look.draw_tag(im, tag)))
        if seg.get("stat"):
            st = seg["stat"]
            at = float(st.get("at", 0.5))
            side = "left"
            events += pop_events(at, dur, lambda im, sc: look.draw_stat(im, st["value"], st.get("caption", ""),
                                                                         st.get("source", ""), side, sc))
            if sfx("stat"):
                sfx_at.append((at, sfx("stat")))
    elif kind in ("host", "verdict"):
        if seg.get("stat"):
            st = seg["stat"]
            side = "left" if fg else "center"
            events += pop_events(0.15, dur, lambda im, sc: look.draw_stat(im, st["value"], st.get("caption", ""),
                                                                           st.get("source", ""), side, sc * (1.0 if fg else 1.25)))
            if sfx("stat"):
                sfx_at.append((0.15, sfx("stat")))
        if kind == "verdict":
            q, v, good = seg.get("question", "FAIR OR UNFAIR?"), seg["verdict"], bool(seg.get("good"))
            vt = float(seg.get("verdict_at", min(1.2, dur * 0.4)))
            events += pop_events(vt, dur, lambda im, sc: look.draw_verdict(im, q, v, good, sc))
            if sfx("verdict"):
                sfx_at.append((vt, sfx("verdict")))
    elif kind == "chapter":
        n, of, title = seg["n"], seg["of"], seg["title"]
        events += pop_events(0.0, dur, lambda im, sc: look.draw_chapter(im, n, of, title))
        if sfx("chapter"):
            sfx_at.append((0.0, sfx("chapter")))
    if words and kind != "chapter" and not (kind == "verdict"):
        for a, b, ws in look.caption_groups(words, t0w, t0w + dur):
            events.append((a, min(b, dur), lambda im, lt, ws=ws: look.draw_caption(im, ws)))

    track = overlay_track(events, dur, wd, f"{i:04d}")
    inputs += ["-f", "concat", "-safe", "0", "-i", str(track)]
    vf.append(f"[{ov_in}:v]format=rgba[ov]")
    vf.append("[v1][ov]overlay=0:0:eof_action=repeat,format=yuv420p[v]")

    # audio: the clip's own sound (or Flow host's) / the Edge voice, levelled; sfx on top
    a_inputs: List[str] = []
    nxt = ov_in + 1
    af = []
    if a_src:
        af.append(f"[{a_src}]aresample=48000,loudnorm=I=-16:TP=-1.5:LRA=11,aformat=channel_layouts=stereo[main]")
    elif seg.get("_voice"):
        a_inputs += ["-i", seg["_voice"]]
        af.append(f"[{nxt}:a]aresample=48000,loudnorm=I=-16:TP=-1.5:LRA=11,aformat=channel_layouts=stereo,"
                  f"adelay=150|150[main]")
        nxt += 1
    else:
        af.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{dur:.3f}[main]")
    mix = ["[main]"]
    for k, (t, f) in enumerate(sfx_at):
        a_inputs += ["-i", str(f)]
        ms = int(t * 1000)
        af.append(f"[{nxt}:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.45,adelay={ms}|{ms}[s{k}]")
        mix.append(f"[s{k}]")
        nxt += 1
    af.append(f"{''.join(mix)}amix=inputs={len(mix)}:normalize=0:duration=first,apad,atrim=0:{dur:.3f},"
              f"asetpts=N/SR/TB[a]")   # audio starts at 0 in every segment: no drift after the join
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *inputs, *a_inputs,
           "-filter_complex", ";".join(vf + af), "-map", "[v]", "-map", "[a]", "-t", f"{dur:.3f}",
           *VENC, *AENC, str(out)]
    run(cmd)
    return out


# ---------------------------------------------------------------- prepare: voices, durations, stills, counter
def _voice(text: str, wd: Path, voice: str) -> Dict:
    import hashlib
    sys.path.insert(0, str(ROOT))
    import edge_voiceover
    key = hashlib.sha1(f"{voice}|{text}".encode()).hexdigest()[:16]
    mp3 = wd / "voice" / f"{key}.mp3"
    mp3.parent.mkdir(parents=True, exist_ok=True)
    if not mp3.exists():
        edge_voiceover.synthesize(text, str(mp3), voice=voice)
    words = []
    wp = Path(str(mp3) + ".words.json")
    if wp.exists():
        raw = json.loads(wp.read_text())
        for w in raw if isinstance(raw, list) else raw.get("words", []):
            if isinstance(w, dict):
                words.append([w.get("word") or w.get("text"), float(w.get("start", 0)) + 0.15,
                              float(w.get("end", 0)) + 0.15])
            else:
                words.append([w[0], float(w[1]) + 0.15, float(w[2]) + 0.15])
    return {"path": str(mp3), "dur": probe(str(mp3))["dur"], "words": words}


def _still(path: str, t: float, wd: Path) -> str:
    out = wd / "stills" / f"{Path(path).stem}_{int(t * 10)}.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    if not out.exists():
        run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{max(0, t):.2f}", "-i", path, "-frames:v", "1",
             "-q:v", "3", str(out)])
    return str(out)


def check(plan: Dict) -> List[str]:
    probs = []
    for i, s in enumerate(plan["segments"]):
        k = s.get("kind")
        if k not in ("clip", "host", "verdict", "chapter"):
            probs.append(f"#{i}: unknown kind {k}")
        if k == "clip":
            if not Path(s.get("path", "")).exists():
                probs.append(f"#{i}: clip file missing {s.get('path')}")
            if float(s.get("end", 0)) - float(s.get("start", 0)) < 1.5:
                probs.append(f"#{i}: clip window too short")
        if k in ("host", "verdict") and (not s.get("say") or TODO.search(s.get("say", ""))):
            probs.append(f"#{i}: host line not written yet")
        if k == "verdict" and (not s.get("verdict") or TODO.search(str(s.get("verdict")))):
            probs.append(f"#{i}: verdict not chosen")
    if not any(s.get("kind") == "clip" for s in plan["segments"]):
        probs.append("no clips")
    return probs


def prepare(plan: Dict, wd: Path, log=print) -> Dict:
    voice = plan.get("voice", "en-US-AndrewNeural")
    segs = plan["segments"]
    todo = [s for s in segs if s["kind"] in ("host", "verdict") and not (s.get("flow_clip") and Path(s["flow_clip"]).exists())]
    with cf.ThreadPoolExecutor(6) as ex:
        res = list(ex.map(lambda s: _voice(s["say"], wd, voice), todo))
    for s, r in zip(todo, res):
        s["_voice"], s["_words"], s["_dur"] = r["path"], r["words"], r["dur"] + 0.45
    last_src = None
    for s in segs:
        if s["kind"] == "clip":
            s["_dur"] = float(s["end"]) - float(s["start"])
            if s.get("words") is None and s.get("clip_id"):
                s["words"] = _clip_words(s["clip_id"])
            s["_words"] = s.get("words") or []
            last_src = (s["path"], float(s["end"]) - 0.1)
        elif s.get("flow_clip") and Path(s["flow_clip"]).exists():
            full = probe(s["flow_clip"])["dur"]
            s["_dur"] = float(s.get("clip_out", full)) - float(s.get("clip_in", 0))
        elif s["kind"] == "chapter":
            s["_dur"] = float(s.get("seconds", 2.4))
    # backgrounds for card-only segments: the clip before (or, at the start, the clip after)
    for idx, s in enumerate(segs):
        if s["kind"] == "clip" or (s.get("flow_clip") and Path(s["flow_clip"]).exists()):
            continue
        src = None
        rng = (list(range(idx + 1, len(segs))) if s["kind"] == "chapter" else list(range(idx - 1, -1, -1))) \
            + list(range(idx + 1, len(segs)))
        for j in rng:
            if segs[j]["kind"] == "clip":
                src = (segs[j]["path"], float(segs[j]["start"]) + 0.2 if j > idx else float(segs[j]["end"]) - 0.1)
                break
        s["_bg_still"] = _still(*(src or last_src), wd)
    # timeline + counter
    t, total_money, shown = 0.0, 0, False
    for s in segs:
        s["_t"] = t
        t += s["_dur"]
        s["_counter_before"] = total_money
        add = int(s.get("counter_add") or 0)
        if add:
            shown = True
            total_money += add
            s["_counter_at"] = float(s.get("counter_at", s["_dur"] * 0.5))
        s["_counter_after"] = total_money
        s["_counter_show"] = shown and s["kind"] in ("clip", "host")
    return {"total": t, "counter_label": plan.get("counter_label", "Money lost in this video")}


def _clip_words(cid: str):
    try:
        from reaction import bank
        r = bank.db().execute("SELECT words FROM clips WHERE id=?", (cid,)).fetchone()
        return json.loads(r["words"]) if r and r["words"] else []
    except Exception:  # noqa: BLE001
        return []


def render(plan_path: Path, out: Optional[Path] = None, workers: int = 3, log=print) -> Path:
    plan = json.loads(Path(plan_path).read_text())
    probs = check(plan)
    if probs:
        raise SystemExit("Plan not ready:\n  " + "\n  ".join(probs))
    wd = Path(plan_path).parent / "work"
    wd.mkdir(exist_ok=True)
    state = prepare(plan, wd, log)
    log(f"{len(plan['segments'])} segments, {state['total'] / 60:.1f} min")
    segs = plan["segments"]
    with cf.ThreadPoolExecutor(workers) as ex:
        files = list(ex.map(lambda a: render_segment(a[1], a[0], wd, state), enumerate(segs)))
    lst = wd / "join.txt"
    lst.write_text("".join(f"file '{f.name}'\n" for f in files))
    body = wd / "body.mp4"
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(body)])
    out = out or Path(plan_path).parent / (plan.get("slug", "reaction") + ".mp4")
    music = next((ROOT / "assets" / "music" / m for m in ([plan.get("music")] if plan.get("music") else []) + MUSIC
                  if m and (ROOT / "assets" / "music" / m).exists()), None)
    if music:
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(body), "-stream_loop", "-1", "-i", str(music),
             "-filter_complex",
             "[0:a]asplit=2[main][key];[1:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.16[mus];"
             "[mus][key]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[duck];"
             "[main][duck]amix=inputs=2:normalize=0:duration=first[a]",
             "-map", "0:v", "-map", "[a]", "-c:v", "copy", *AENC, "-shortest", str(out)])
    else:
        shutil.copy(body, out)
    log(f"done: {out}")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m reaction.render")
    ap.add_argument("plan")
    ap.add_argument("--out")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    if a.check:
        probs = check(json.loads(Path(a.plan).read_text()))
        print("OK" if not probs else "\n".join(probs))
        return 1 if probs else 0
    render(Path(a.plan), Path(a.out) if a.out else None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
