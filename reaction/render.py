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

from reaction import look, tools

ROOT = Path(__file__).resolve().parents[1]
FPS = 30
VENC = [*tools.encoder(), "-pix_fmt", "yuv420p", "-r", str(FPS)]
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


_CODE_REV = "2026-12-26b"   # bump when a change to the drawing must re-render cached segments
SWEAR = re.compile(r"^(mother)?(fuck|shit|bullshit|cunt|wank|twat|bollock|piss|bastard)", re.I)


def tidy_words(words: List[list], fixes: Optional[Dict[str, str]] = None) -> List[list]:
    """Whisper's pieces of one number joined ("£1" + ".55"), misheard words corrected ({"ATP": "80p"}), swearing starred."""
    out: List[list] = []
    for w in words or []:
        t = str(w[0]).strip()
        if out and re.match(r"^([.,]\d|%|&\w|-\w|['\u2019]\w)", t):
            out[-1] = [out[-1][0] + t, out[-1][1], w[2]]
        elif t:
            out.append([t, w[1], w[2]])
    low = {k.lower(): v for k, v in (fixes or {}).items()}
    for w in out:
        core = w[0].strip(".,!?")
        if core.lower() in low:
            w[0] = w[0].replace(core, low[core.lower()])
        if SWEAR.match(core):
            w[0] = core[0] + "***"
    return [w for w in out if w[0]]


def bleeps(words: List[list], t0: float, t1: float) -> List[tuple]:
    """(start, end) of every swear word inside the window, relative to it, a little wide so no edge is heard
    (Whisper ends a word up to 0.1 s early)."""
    return [(round(max(0.0, w[1] - t0 - 0.06), 3), round(min(t1 - t0, max(w[2], w[1] + 0.25) - t0 + 0.12), 3))
            for w in words or [] if SWEAR.match(str(w[0]).strip()) and w[2] > t0 and w[1] < t1]


SLIDE = 0.35          # seconds the clip takes to slide aside for a card


def border_events(border, xs: int, xt: int, slide, dur: float) -> List[tuple]:
    """The clip's border follows the clip: still, sliding (frame by frame), aside, sliding back."""
    def at(dx):
        def f(im, lt):
            if dx <= 0:
                im.alpha_composite(border)
            else:
                im.alpha_composite(border.crop((0, 0, look.W - dx, look.H)), dest=(dx, 0))
        return f
    if not slide:
        return [(0, dur, at(0))]
    a, b = slide
    ev, fr = [], 1 / FPS
    ev.append((0, min(a, dur), at(0)))
    def ramp(t0, up):
        k = 0
        while k * fr < SLIDE and t0 + k * fr < dur:
            x = (k + 1) / (SLIDE / fr)
            x = x if up else 1 - x
            ev.append((t0 + k * fr, min(dur, t0 + (k + 1) * fr), at(int((xt - xs) * min(1, max(0, x))))))
            k += 1
    ramp(a, True)
    ev.append((a + SLIDE, min(b, dur), at(xt - xs)))
    if b < dur:
        ramp(b, False)
        ev.append((b + SLIDE, dur, at(0)))
    return [e for e in ev if e[1] > e[0]]


_NUM = re.compile(r"(\d[\d,]*\.?\d*)")


def count_text(value: str, frac: float) -> str:
    """'22.6 MILLION' at 40% -> '9.0 MILLION': the first number counts up, its format kept."""
    m = _NUM.search(value)
    if not m or frac >= 1:
        return value
    raw = m.group(1)
    dec = len(raw.split(".")[1]) if "." in raw else 0
    v = float(raw.replace(",", "")) * frac
    txt = f"{v:,.{dec}f}" if "," in raw else f"{v:.{dec}f}"
    return value[:m.start()] + txt + value[m.end():]


def card_events(key: str, cd: Dict, t0: float, t1: float, kind: str, beside_clip: bool) -> List[tuple]:
    """Pop in (3 frames), numbers count up over 0.6 s, then hold; always on the left, the clip slid right."""
    fr, ev = 1 / FPS, []
    pops = [0.86, 0.95, 1.0]
    side = "left" if beside_clip else "center"
    def draw(sc, frac):
        if key == "stat":
            return lambda im, lt: look.draw_stat(im, count_text(cd["value"], frac), cd.get("caption", ""),
                                                 cd.get("source", ""), side, sc * (1.0 if beside_clip else 1.25))
        if key == "compare":
            return lambda im, lt: look.draw_compare(im, cd["label"], cd["a_label"], cd["a"], cd["b_label"],
                                                    count_text(cd["b"], frac), cd.get("delta", ""), sc, side="left")
        return lambda im, lt: look.draw_fact(im, cd["text"], cd.get("source", ""), "left", sc, cd.get("badge") or "FACT CHECK")
    n = 18 if key in ("stat", "compare") else 3
    for k in range(n):
        a = t0 + k * fr
        if a >= t1:
            break
        ev.append((a, min(t1, a + fr), draw(pops[min(k, 2)], (k + 1) / n if n > 3 else 1.0)))
    if t0 + n * fr < t1:
        ev.append((t0 + n * fr, t1, draw(1.0, 1.0)))
    return ev


# ---------------------------------------------------------------- segments
def _bg_chain(src_label: str, still: bool) -> str:
    # blur small, then scale up: same look as a big blur at a fraction of the cost
    return (f"[{src_label}]scale=480:270:force_original_aspect_ratio=increase,crop=480:270,gblur=sigma=9,"
            f"scale=1920:1080,eq=brightness=-0.10:saturation=0.85,fps={FPS},format=yuv420p" +
            (",loop=-1:1:0" if still else "") + "[bg]")


def render_segment(seg: Dict, i: int, wd: Path, state: Dict) -> Path:
    out = wd / f"seg_{i:04d}.mp4"
    import hashlib
    cut = bleeps(seg.get("_words") or [], float(seg["start"]), float(seg["end"])) if seg["kind"] == "clip" else []
    sig = hashlib.sha1(json.dumps([seg, state.get("total"), state.get("counter_on"), _CODE_REV] + ([cut] if cut else []),
                                  sort_keys=True, default=str).encode()).hexdigest()
    sig_f = out.with_suffix(".sig")
    if (out.exists() and out.stat().st_size > 1000 and not seg.get("_dirty")
            and sig_f.exists() and sig_f.read_text(encoding="utf-8") == sig):
        return out
    kind = seg["kind"]
    dur = float(seg["_dur"])
    events: List[tuple] = []
    sfx_at: List[tuple] = []          # (time, file)
    t_start = seg["_t"]
    events.append((0, dur, lambda im, lt: look.draw_progress(im, (t_start + lt) / state["total"])))
    if seg.get("_counter_show") and state.get("counter_on", True):
        before, after, at = seg["_counter_before"], seg["_counter_after"], seg.get("_counter_at", 0.0)
        label, cur = state["counter_label"], state.get("currency", "$")
        if after != before:
            if before:                       # nothing on screen until the first amount lands
                events.append((0, at, lambda im, lt: look.draw_counter(im, label, before, currency=cur)))
            events.append((at, at + 0.35, lambda im, lt: look.draw_counter(im, label, after, flash=True, currency=cur)))
            events.append((at + 0.35, dur, lambda im, lt: look.draw_counter(im, label, after, currency=cur)))
            if sfx("counter"):
                sfx_at.append((at, sfx("counter")))
        else:
            events.append((0, dur, lambda im, lt: look.draw_counter(im, label, before, currency=cur)))

    inputs: List[str] = []
    fg = seg.get("path") if kind == "clip" else seg.get("flow_clip")
    if fg and not Path(fg).exists():
        fg = None
    a_src = None
    muted_fg = False
    if not fg and seg.get("_bg_clip") and kind != "chapter":
        fg, muted_fg = seg["_bg_clip"][0], True      # never a still: the neighbouring clip keeps playing, muted

    # ---- the one card of this segment (stat / fact / compare), shown beside the clip
    card = None
    if kind in ("clip", "host"):
        for key in ("stat", "fact", "compare"):
            if seg.get(key):
                card = (key, seg[key])
                break
    if card:
        c_at = 0.15 if kind == "host" else min(max(0.2, float(card[1].get("at", 1.0))), max(0.2, dur - 2.5))
        c_end = dur if kind == "host" else min(dur, c_at + float(card[1].get("hold", 7.0)))
        if c_end > dur - 0.8:
            c_end = dur
    v_side = None
    if kind == "verdict" and fg and not muted_fg:          # Tom is talking: the card goes beside him, not on his face
        v_side = float(seg.get("verdict_at", min(1.2, dur * 0.4)))
    side_x = None
    slide = None
    if fg:
        info = probe(fg)
        box = look.fit_clip(info["w"], info["h"])
        if muted_fg:
            start = float(seg["_bg_clip"][1])
            inputs += ["-stream_loop", "-1"]
        else:
            start = float(seg.get("start", 0)) if kind == "clip" else float(seg.get("clip_in", 0))
        inputs += ["-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", fg]
        mask = wd / f"mask_{box[2]}x{box[3]}.png"
        if not mask.exists():
            look.clip_mask(box[2], box[3]).save(mask)
        inputs += ["-loop", "1", "-i", str(mask)]
        border = look.clip_border(box)
        xs = box[0]
        xt = look.W - box[2] - 110 if (card or v_side is not None) else xs
        if xt != xs:
            side_x = xt
        if (card or v_side is not None) and xt != xs:
            a_, b_ = (c_at, (c_end if c_end < dur else 1e9)) if card else (v_side, 1e9)
            slide = (a_, b_)
            xexpr = (f"{xs}+({xt - xs})*(min(max((t-{a_:.3f})/{SLIDE},0),1)-min(max((t-{b_:.3f})/{SLIDE},0),1))")
        else:
            xexpr = str(xs)
        events[0:0] = border_events(border, xs, xt, slide, dur)
        dim = ",eq=brightness=-0.06" if muted_fg else ""
        vf = [_bg_chain("0:v", False),
              f"[0:v]scale={box[2]}:{box[3]},fps={FPS}{dim},format=rgba[fg0]",
              f"[1:v]format=gray,scale={box[2]}:{box[3]}[m]",
              "[fg0][m]alphamerge[fg]", f"[bg][fg]overlay=x='{xexpr}':y={box[1]}:eval=frame[v1]"]
        a_src = "0:a" if info["audio"] and not muted_fg else None
        ov_in = 2
    else:
        src = seg.get("_bg_clip")
        inputs += ["-stream_loop", "-1", "-ss", f"{src[1]:.3f}", "-t", f"{dur:.3f}", "-i", src[0]]
        vf = [_bg_chain("0:v", False).replace("[bg]", "[v1]")]
        ov_in = 1

    if card:
        key, cd = card
        events += card_events(key, cd, c_at, c_end, kind, bool(fg))
        if sfx("stat"):
            sfx_at.append((c_at, sfx("stat")))

    words = tidy_words(seg.get("_words") or [], seg.get("fix"))
    beeps = bleeps(seg.get("_words") or [], float(seg["start"]), float(seg["end"])) if kind == "clip" else []
    t0w = float(seg.get("start", 0)) if kind == "clip" else 0.0
    if not words and kind == "host" and fg and not muted_fg and seg.get("say"):
        ws = seg["say"].split()
        span = max(0.5, dur - 0.35)
        words = [[w, 0.1 + span * k / len(ws), 0.1 + span * (k + 1) / len(ws)] for k, w in enumerate(ws)]
    if kind == "clip":
        if seg.get("tag"):
            tag = seg["tag"]
            events.append((0, min(dur, 4.5), lambda im, lt: look.draw_tag(im, tag)))
        if seg.get("who"):
            who, wy = seg["who"], (140 if seg.get("tag") else 60)
            events += pop_events(0.1, min(dur, 4.5), lambda im, sc: look.draw_who(im, who, wy))
        if seg.get("credit") and seg.get("handle"):
            handle = "@" + str(seg["handle"]).lstrip("@")
            events.append((0, dur, lambda im, lt: look.draw_credit(im, handle)))
        if not seg.get("captions"):
            words = []               # the clip keeps its own captions: never a second line of text over them
    elif kind == "verdict":
        q, v, good = seg.get("question", "FAIR OR UNFAIR?"), seg["verdict"], bool(seg.get("good"))
        vt = float(seg.get("verdict_at", min(1.2, dur * 0.4)))
        area = (0, side_x) if (v_side is not None and side_x) else None
        events += pop_events(vt, dur, lambda im, sc: look.draw_verdict(im, q, v, good, sc, area))
        if sfx("verdict"):
            sfx_at.append((vt, sfx("verdict")))
        pr = seg.get("prompt") or f"COMMENT BELOW: {q}"
        pt = min(dur - 0.4, vt + 0.8)
        events.append((pt, dur, lambda im, lt: look.draw_prompt(im, pr)))
    elif kind == "chapter":
        n, of, title = seg["n"], seg["of"], seg["title"]
        events += pop_events(0.0, dur, lambda im, sc: look.draw_chapter(im, n, of, title))
        if sfx("chapter"):
            sfx_at.append((0.0, sfx("chapter")))
    if kind in ("host", "verdict") and seg.get("subscribe"):
        events += pop_events(0.3, dur, lambda im, sc: look.draw_subscribe(im, sc))
    if kind == "host" and seg.get("prompt"):
        pr = seg["prompt"]
        events.append((0.3, dur, lambda im, lt: look.draw_prompt(im, pr, y=760)))
    if muted_fg:
        words = []                   # narrator over a muted clip: that clip's own captions stay the only text
    if words and kind in ("clip", "host"):
        for a, b, ws in look.caption_groups(words, t0w, t0w + dur):
            mid = (a + min(b, dur)) / 2
            cx = xt + box[2] / 2 if fg and slide and slide[0] <= mid <= slide[1] + SLIDE / 2 else look.W / 2
            events.append((a, min(b, dur), lambda im, lt, ws=ws, cx=cx: look.draw_caption(im, ws, cx=cx)))

    track = overlay_track(events, dur, wd, f"{i:04d}")
    inputs += ["-f", "concat", "-safe", "0", "-i", str(track)]
    vf.append(f"[{ov_in}:v]format=rgba[ov]")
    vf.append("[v1][ov]overlay=0:0:eof_action=repeat,format=yuv420p[v]")

    # audio: the clip's own sound (or Flow host's) / the Edge voice, levelled; sfx on top
    a_inputs: List[str] = []
    nxt = ov_in + 1
    af = []
    if a_src:
        said = f"[{a_src}]aresample=48000,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,aformat=channel_layouts=stereo"
        if beeps:
            on = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in beeps)
            # loudnorm hands over its last 3 s as one block, and a timed mute works per block: cut it into 10 ms pieces
            af.append(f"{said},asetnsamples=n=480:p=0,volume=0:enable='{on}'[clean]")
            af.append(f"sine=f=1000:r=48000:d={dur:.3f},aformat=channel_layouts=stereo,asetnsamples=n=480:p=0,volume=0.9,"
                      f"volume=0:enable='not({on})'[beep]")
            af.append("[clean][beep]amix=inputs=2:normalize=0:duration=first[main]")
        else:
            af.append(f"{said}[main]")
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
    sig_f.write_text(sig)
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
        raw = json.loads(wp.read_text(encoding="utf-8"))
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
        if k in ("host", "verdict") and len(str(s.get("say", "")).split()) > 24:
            probs.append(f"#{i}: host line too long for one shot ({len(s['say'].split())} words); "
                         f"run python -m reaction.host to split it")
        if k == "verdict" and (not s.get("verdict") or TODO.search(str(s.get("verdict")))):
            probs.append(f"#{i}: verdict not chosen")
    if not any(s.get("kind") == "clip" for s in plan["segments"]):
        probs.append("no clips")
    return probs


def prepare(plan: Dict, wd: Path, log=print) -> Dict:
    from reaction import voice as host_voice
    voice = plan.get("voice") or "en-US-AndrewNeural"
    sample = None if plan.get("voice") else host_voice.sample_for(plan.get("host", ""))     # his own voice, cloned
    segs = plan["segments"]
    todo = [s for s in segs if s["kind"] in ("host", "verdict") and not (s.get("flow_clip") and Path(s["flow_clip"]).exists())]
    if sample and todo:
        made = host_voice.clone_lines([s["say"] for s in todo], sample, wd, log=log)
        res = [{"path": made[s["say"]], "words": [], "dur": probe(made[s["say"]])["dur"]} for s in todo]
    else:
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
        if s.get("bg"):                       # the plan names the footage that fits this line: [path, start]
            s["_bg_clip"] = (s["bg"][0], float(s["bg"][1]))
            continue
        src = None
        rng = (list(range(idx + 1, len(segs))) if s["kind"] == "chapter" else list(range(idx - 1, -1, -1))) \
            + list(range(idx + 1, len(segs)))
        for j in rng:
            if segs[j]["kind"] == "clip":
                a_, b_ = float(segs[j]["start"]), float(segs[j]["end"])
                # moving footage: the next clip from its start, or the last seconds of the clip before (replayed)
                src = (segs[j]["path"], a_ if j > idx else max(a_, b_ - 6.0))
                break
        s["_bg_clip"] = src or (last_src[0], max(0.0, last_src[1] - 6.0))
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
    return {"total": t, "counter_label": plan.get("counter_label", "Money lost in this video"),
            "counter_on": bool(plan.get("counter", True)), "currency": plan.get("currency", "$")}


def _clip_words(cid: str):
    try:
        from reaction import bank
        r = bank.db().execute("SELECT words FROM clips WHERE id=?", (cid,)).fetchone()
        return json.loads(r["words"]) if r and r["words"] else []
    except Exception:  # noqa: BLE001
        return []


def render(plan_path: Path, out: Optional[Path] = None, workers: int = 3, log=print,
           progress=None, cancel=None) -> Path:
    """progress(fraction, message) and cancel() -> True are for the app page; the command line leaves them out."""
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    probs = check(plan)
    if probs:
        raise SystemExit("Plan not ready:\n  " + "\n  ".join(probs))
    wd = Path(plan_path).parent / "work"
    wd.mkdir(exist_ok=True)
    state = prepare(plan, wd, log)
    log(f"{len(plan['segments'])} segments, {state['total'] / 60:.1f} min")
    segs = plan["segments"]
    (wd / "timeline.json").write_text(json.dumps(
        [{"t": round(s["_t"], 2), "kind": s["kind"], "title": s.get("title", "")} for s in segs]), encoding="utf-8")
    done = []

    def one(a):
        if cancel and cancel():
            raise RuntimeError("Stopped.")
        f = render_segment(a[1], a[0], wd, state)
        done.append(1)
        if progress:
            progress(0.1 + 0.8 * len(done) / len(segs), f"{len(done)}/{len(segs)} pieces drawn")
        return f

    if progress:
        progress(0.1, "voice ready")
    with cf.ThreadPoolExecutor(workers) as ex:
        files = list(ex.map(one, enumerate(segs)))
    if progress:
        progress(0.92, "joining and adding music")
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
        probs = check(json.loads(Path(a.plan).read_text(encoding="utf-8")))
        print("OK" if not probs else "\n".join(probs))
        return 1 if probs else 0
    render(Path(a.plan), Path(a.out) if a.out else None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
