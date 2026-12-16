"""Pre-export QA for cartoon2d episodes (owner audit 2026-12-16): no render counts as done until this passes.

python3 cartoon2d/qa.py <render.json> <video.mp4> [--from S --to S] [--video-start S]  (a clip: where it starts)
mix.py --mux runs it on the finished video (and the app's Kids Stories render goes through mix.py too).

Samples one frame every 5 s plus one just after every scene boundary, and checks:
  black      the real video frame: solid black (mean luma < 16) or more than 30 % of it black (luma < 20)
  mount      the camera window inside the place picture at full frame (scale >= 1920/2560, origin inside): the
             09:36 bug drew the place shrunk into a corner over black
  clipped    a drawn character's body past x < 0 or x > 1920 (characters riding off on purpose are left out)
  background a missing / default / shared / unmapped / wrong-kind background (scene_guard)
  voices     overlapping TTS during a song cue: a sung / chanted line made of more than one voice clip, or any other
             line speaking over it
Prints a short PASS / FAIL report with timestamps (video time, the hook teaser included).
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

C2D = Path(__file__).resolve().parent
ROOT = C2D.parent
sys.path.insert(0, str(C2D))
STEP = 5.0
BLACK_MEAN, BLACK_LUMA, BLACK_SHARE = 16.0, 20, 0.30


def mmss(t):
    t = max(0.0, t)
    return f"{int(t // 60):02d}:{t % 60:04.1f}"


def sample_times(tl, lo, hi):
    ts = set(round(x, 2) for x in np.arange(max(0.0, lo), hi, STEP))
    for ln in tl["lines"]:                             # just after each scene boundary (the wipe is 0.8 s, centred)
        if ln.get("place"):
            tb = max(0.0, ln["start"] - 0.45) + 0.5
            if lo <= tb < hi:
                ts.add(round(tb, 2))
    return sorted(ts)


def video_frame(video, t, w=192, h=108):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1",
                          "-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(h, w) if len(raw) == w * h else None


def black_problem(luma):
    if luma is None:
        return "no frame decoded"
    if luma.mean() < BLACK_MEAN:
        return "solid black frame"
    share = float((luma < BLACK_LUMA).mean())
    if share > BLACK_SHARE:
        return f"{share:.0%} of the frame is black"
    return None


def voice_problems(tl):
    out = []
    lines = tl["lines"]
    for ln in lines:
        if not (ln.get("chant") or ln.get("song")):
            continue
        if len(ln.get("wavs") or []) > 1:
            out.append((ln["start"], f"song cue '{ln['text'][:40]}' layers {len(ln['wavs'])} TTS voices"))
        for o in lines:
            if o is not ln and o["start"] < ln["end"] - 0.05 and o["end"] > ln["start"] + 0.05:
                out.append((max(o["start"], ln["start"]), f"'{o['text'][:30]}' speaks over the song cue '{ln['text'][:30]}'"))
    return out


def run(render_json, video, lo=None, hi=None, video_start=0.0):
    """video_start: episode+hook second where the video file begins (a test clip), 0 for the whole film."""
    import render as R
    import hook
    import scene_guard
    import places as place_rules
    R.load(str(render_json))
    st, tl = R.G["story"], R.G["tl"]
    L = hook.length(R.G["hook"])                      # video time = episode time + the hook teaser in front
    total = tl["total"]
    lo = 0.0 if lo is None else lo
    hi = total if hi is None else min(hi, total)
    probs = []
    try:
        bg = scene_guard.problems(st, tl) if st.get("strict_places") else []
    except Exception as e:  # noqa: BLE001
        bg = [f"scene check crashed: {e}"]
    probs += [(None, "background", p) for p in bg]
    if not st.get("strict_places"):
        seen = {}
        for n, pl in (st.get("places") or {}).items():
            if pl["background"] in seen:
                probs.append((None, "background", f"place '{n}' falls back to '{seen[pl['background']]}''s background"))
            seen.setdefault(pl["background"], n)
    del place_rules
    probs += [(t + L, "voices", m) for t, m in voice_problems(tl) if lo - 1 <= t <= hi]
    ts = sample_times(tl, lo, hi)
    for t in ts:
        R.layout(t, R.place_at(t))
        fi = R.G["frame_info"]
        x0, y0, w = fi["rect"]
        h_ = w * R.OUT_H / R.OUT_W
        if w > R.WORLD_W + 0.5 or x0 < -0.5 or y0 < -0.5 or x0 + w > R.WORLD_W + 0.5 or y0 + h_ > R.WORLD_H + 0.5:
            probs.append((t + L, "mount", f"scene not at full frame (camera {x0:.0f},{y0:.0f} w {w:.0f} in a "
                                         f"{R.WORLD_W}x{R.WORLD_H} place)"))
        for who, (a, b, leaving) in fi["chars"].items():
            if not leaving and ((a < -1 < b) or (a < R.OUT_W + 1 < b)):    # the edge cuts through the body
                probs.append((t + L, "clipped", f"{who} cut by the frame edge (x {a:.0f}..{b:.0f}) in the {fi['cam']} shot"))
        if video is not None:
            m = black_problem(video_frame(video, t + L - video_start))
            if m:
                probs.append((t + L, "black", m))
    ok = not probs
    rows = [f"QA {'PASS' if ok else 'FAIL'}: {len(ts)} frames checked ({mmss(lo + L)}-{mmss(hi + L)}, every {STEP:.0f} s + "
            f"{sum(1 for ln in tl['lines'] if ln.get('place') and lo <= ln['start'] < hi)} scene boundaries)"]
    for t, kind, m in sorted(probs, key=lambda p: (p[0] is not None, p[0] or 0)):
        rows.append(f"  {'--:--' if t is None else mmss(t)}  {kind:<10} {m}")
    return {"ok": ok, "problems": probs, "frames": len(ts), "text": "\n".join(rows)}


if __name__ == "__main__":
    a = sys.argv[1:]
    lo = float(a[a.index("--from") + 1]) if "--from" in a else None
    hi = float(a[a.index("--to") + 1]) if "--to" in a else None
    vid = a[1] if len(a) > 1 and not a[1].startswith("--") else None
    vs = float(a[a.index("--video-start") + 1]) if "--video-start" in a else 0.0
    rep = run(a[0], vid, lo, hi, vs)
    print(rep["text"])
    sys.exit(0 if rep["ok"] else 1)
