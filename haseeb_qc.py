"""Automatic check of a finished video, so nobody has to look at still frames.

One fast pass (hardware decode, small frames) finds black screens, frozen/still screens, silence, clipping and
loudness; ffprobe checks length, size and frame rate. Prints each fault with its time, then PASS or FAIL.

  python3 haseeb_qc.py VIDEO.mp4 [--voice VOICE.wav] [--min SECONDS] [--max SECONDS]
                                 [--still SECONDS] [--size 1920x1080] [--fps 30]
Exit code 0 = PASS, 1 = FAIL.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys


def probe(path: str) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
                         capture_output=True, text=True)
    if out.returncode:
        sys.exit(f"FAIL: cannot read {path}: {out.stderr.strip()[:200]}")
    return json.loads(out.stdout)


def clock(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:04.1f}"


def scan(path: str, still: float, has_audio: bool) -> str:
    vf = f"scale=320:-2,blackdetect=d=0.4:pix_th=0.08,freezedetect=n=0.002:d={still}"
    cmd = ["ffmpeg", "-hide_banner", "-nostats", "-hwaccel", "videotoolbox", "-i", path, "-vf", vf]
    if has_audio:
        cmd += ["-af", "silencedetect=n=-45dB:d=1.5,astats=metadata=0:reset=0,ebur128=framelog=quiet"]
    cmd += ["-f", "null", "-"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode and "videotoolbox" in r.stderr.lower():
        cmd.remove("-hwaccel"); cmd.remove("videotoolbox")
        r = subprocess.run(cmd, capture_output=True, text=True)
    return r.stderr


def check(path: str, voice: str | None = None, lo: float | None = None, hi: float | None = None,
          still: float = 8.0, size: str | None = "1920x1080", fps: float | None = None) -> list[str]:
    info = probe(path)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    dur = float(info["format"].get("duration", 0))
    bad: list[str] = []
    if not v:
        return ["no picture track"]
    if not a:
        bad.append("no sound track")
    if size and f"{v['width']}x{v['height']}" != size:
        bad.append(f"size is {v['width']}x{v['height']}, expected {size}")
    num, den = (v.get("avg_frame_rate") or "0/1").split("/")
    rate = float(num) / float(den or 1)
    if fps and abs(rate - fps) > 0.5:
        bad.append(f"frame rate is {rate:.2f}, expected {fps}")
    if voice:
        vd = float(probe(voice)["format"].get("duration", 0))
        if dur < vd - 0.5:
            bad.append(f"video {clock(dur)} is shorter than the voice {clock(vd)}: the end is cut")
        elif dur > vd + 20:
            bad.append(f"video {clock(dur)} is {dur - vd:.0f} s longer than the voice {clock(vd)}")
    if lo and dur < lo:
        bad.append(f"length {clock(dur)} is under {clock(lo)}")
    if hi and dur > hi:
        bad.append(f"length {clock(dur)} is over {clock(hi)}")

    log = scan(path, still, bool(a))
    for s, e in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", log):
        s, e = float(s), float(e)
        if s < 0.3 or e > dur - 1.5:          # a fade in at the start or out at the end is fine
            continue
        bad.append(f"black screen {clock(s)}-{clock(e)} ({e - s:.1f} s)")
    starts = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"freeze_end: ([\d.]+)", log)]
    for i, s in enumerate(starts):
        e = ends[i] if i < len(ends) else dur
        if e > dur - 1.5 and e - s < still + 6:   # a held end card is fine
            continue
        bad.append(f"picture frozen/still {clock(s)}-{clock(e)} ({e - s:.1f} s)")
    if a:
        ss = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", log)]
        se = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
        for i, s in enumerate(ss):
            e = se[i] if i < len(se) else dur
            if s < 0.5 or e > dur - 2:
                continue
            if e - s >= 3:
                bad.append(f"silence {clock(max(s, 0))}-{clock(e)} ({e - s:.1f} s)")
        peak = re.findall(r"Peak level dB: (-?[\d.]+|-inf)", log)
        if peak and peak[-1] != "-inf" and float(peak[-1]) > -0.3:
            bad.append(f"sound clips (peak {float(peak[-1]):.1f} dB)")
        lufs = re.findall(r"I:\s+(-?[\d.]+) LUFS", log)
        if lufs:
            i_lufs = float(lufs[-1])
            if i_lufs < -24 or i_lufs > -9:
                bad.append(f"overall loudness {i_lufs:.1f} LUFS (aim -16 to -14)")
    return bad


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--voice")
    ap.add_argument("--min", type=float)
    ap.add_argument("--max", type=float)
    ap.add_argument("--still", type=float, default=8.0, help="longest allowed still/frozen picture, seconds")
    ap.add_argument("--size", default="1920x1080")
    ap.add_argument("--fps", type=float)
    o = ap.parse_args()
    bad = check(o.video, o.voice, o.min, o.max, o.still, o.size or None, o.fps)
    for b in bad:
        print("FAULT:", b)
    print("PASS" if not bad else f"FAIL ({len(bad)} faults)")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
