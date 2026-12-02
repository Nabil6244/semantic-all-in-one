"""What the viewer actually sees, measured on the rendered mp4 (no model, no plan): the classes of problem the owner keeps finding by eye.

    python3 -m cinematic_explainer.war.screen_audit <video.mp4> [report.json]

Samples 4 frames a second at 320x180 and finds:
  blur        the picture is soft or has almost no detail (a dimmed / blurred clip behind a card) for more than BLUR_MAX_S
  text_plate  a flat dark plate with only text on it (a kinetic / title card, no picture) for more than PLATE_MAX_S
  frozen      almost nothing moves on screen for more than FROZEN_MAX_S
  slow_cuts   fewer picture changes in a section than the reference films make there (8 Bastion Nations films, 2026-11-30)
Each finding has its time span and, with the plan report, the scene and the layers drawn there. Thresholds are the reference's own.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

FPS = 4
W, H = 320, 180
BLUR_MAX_S = 1.0
PLATE_MAX_S = 4.0
FROZEN_MAX_S = 8.0
# (section start, end, minimum cuts per minute): the reference cuts 13-23 times in its first minute, ~12-15 per minute after
SECTIONS = ((0.0, 45.0, 16.0), (45.0, 180.0, 11.0), (180.0, 1e9, 9.0))


def frames(path: str) -> np.ndarray:
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"fps={FPS},scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    n = len(raw) // (W * H * 3)
    return np.frombuffer(raw[: n * W * H * 3], dtype=np.uint8).reshape(n, H, W, 3)


def _sharp(g: np.ndarray) -> float:
    """Variance of a 4-neighbour Laplacian: low on a blurred or flat picture."""
    lap = -4 * g[1:-1, 1:-1] + g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:]
    return float(lap.var())


def measure(fr: np.ndarray) -> Dict[str, np.ndarray]:
    g = fr.astype(np.float32).mean(axis=3) / 255.0
    sharp = np.array([_sharp(x) for x in g])
    # a plate: most of the frame is one flat dark tone (text strokes are a small share of pixels)
    flat = np.array([float(((np.abs(x - np.median(x)) < 0.06) & (x < 0.35)).mean()) for x in g])
    sat = np.array([float((f.max(axis=2).astype(np.int16) - f.min(axis=2)).mean()) / 255.0 for f in fr])
    diff = np.concatenate([[1.0], np.abs(np.diff(g, axis=0)).mean(axis=(1, 2))])
    return {"sharp": sharp, "flat": flat, "sat": sat, "diff": diff}


def _runs(mask: np.ndarray, min_s: float) -> List[Tuple[float, float]]:
    out, i, n = [], 0, len(mask)
    while i < n:
        if mask[i]:
            j = i
            while j + 1 < n and mask[j + 1]:
                j += 1
            if (j - i + 1) / FPS > min_s:
                out.append((round(i / FPS, 2), round((j + 1) / FPS, 2)))
            i = j + 1
        else:
            i += 1
    return out


def find(m: Dict[str, np.ndarray]) -> List[Dict[str, Any]]:
    n = len(m["diff"])
    plate = (m["flat"] > 0.85) & (m["sat"] < 0.08)
    # blurred picture: low detail, yet not a plate (a plate is flat on purpose) and not black
    blur = (m["sharp"] < 0.004) & ~plate
    still = m["diff"] < 0.004
    out: List[Dict[str, Any]] = []
    for a, b in _runs(blur, BLUR_MAX_S):
        out.append({"kind": "blur", "start": a, "end": b, "text": f"{_mmss(a)}-{_mmss(b)}: blurred picture for {b - a:.1f} s"})
    for a, b in _runs(plate, PLATE_MAX_S):
        out.append({"kind": "text_plate", "start": a, "end": b, "text": f"{_mmss(a)}-{_mmss(b)}: text on a flat plate, no picture, {b - a:.1f} s"})
    for a, b in _runs(still & ~plate, FROZEN_MAX_S):
        out.append({"kind": "frozen", "start": a, "end": b, "text": f"{_mmss(a)}-{_mmss(b)}: nothing moves for {b - a:.1f} s"})
    d = m["diff"]
    cuts = [i / FPS for i in range(1, n) if d[i] > 0.10 and d[i] > 3.0 * float(np.median(d[max(0, i - 4):i + 5]))]
    total = n / FPS
    for s0, s1, per_min in SECTIONS:
        s1 = min(s1, total)
        if s1 - s0 < 20:
            continue
        k = sum(1 for c in cuts if s0 <= c < s1)
        want = per_min * (s1 - s0) / 60.0
        if k < 0.8 * want:
            out.append({"kind": "slow_cuts", "start": s0, "end": s1,
                        "text": f"{_mmss(s0)}-{_mmss(s1)}: {k} picture changes, the reference makes about {want:.0f}"})
    out.sort(key=lambda x: x["start"])
    return out


def attach_scenes(findings: List[Dict[str, Any]], report: Optional[Dict[str, Any]]) -> None:
    """Name the scene and its layers under each finding (the plan report written next to the video)."""
    if not report:
        return
    sc = report.get("scenes") or []
    for f in findings:
        mid = (f["start"] + f["end"]) / 2
        for s in sc:
            a, b = s.get("start"), s.get("end")
            if isinstance(a, (int, float)) and isinstance(b, (int, float)) and a <= mid < b:
                f["scene"] = s.get("scene_no")
                f["layers"] = s.get("layers")
                f["text"] += f"  [scene {s.get('scene_no')}: {', '.join(s.get('layers') or []) or 'footage only'}]"
                break


def audit(video: str, report_path: Optional[str] = None) -> Dict[str, Any]:
    m = measure(frames(video))
    found = find(m)
    rep = None
    if report_path and Path(report_path).is_file():
        try:
            rep = json.loads(Path(report_path).read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            rep = None
    attach_scenes(found, rep)
    counts: Dict[str, int] = {}
    for f in found:
        counts[f["kind"]] = counts.get(f["kind"], 0) + 1
    seconds = {k: round(sum(f["end"] - f["start"] for f in found if f["kind"] == k), 1) for k in counts if k != "slow_cuts"}
    return {"video": str(video), "duration": round(len(m["diff"]) / FPS, 1), "counts": counts, "seconds": seconds, "findings": found}


def _mmss(t: float) -> str:
    return f"{int(t // 60)}:{int(t % 60):02d}"


def text(res: Dict[str, Any]) -> str:
    lines = [f"SCREEN AUDIT {Path(res['video']).name} ({res['duration']:.0f} s): " +
             (", ".join(f"{k} x{v}" + (f" ({res['seconds'][k]} s)" if k in res['seconds'] else "") for k, v in res["counts"].items()) or "nothing found")]
    lines += ["  " + f["text"] for f in res["findings"]]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    r = audit(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
    sys.stdout.write(text(r))
