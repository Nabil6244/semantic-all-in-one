"""Cinematic Explainer prototype renderer: footage in ffmpeg, cards drawn by cards.py and piped in as RGBA frames.

The dim + blur backdrop is made by ffmpeg itself (footage scaled down and back up, brightness x0.24, vignette) and blended with the clear
footage by one expression K(T), so it moves with the footage, costs no per-frame Python work and is the same on every run.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PIL import Image

from . import cards, look as L
from .look import FPS, H, W


@dataclass
class Shot:
    path: str
    start: float
    end: float
    seek: float = 0.0
    treat: Optional[dict] = None      # War Documentary only (see war/segments.py): slow push/pan, grade, vignette, grain; None = untouched
    dissolve_in: float = 0.0          # War Documentary only: seconds the previous shot cross-fades into this one


@dataclass
class Layer:
    kind: str                    # key of cards.CARDS
    start: float
    end: float
    params: dict = field(default_factory=dict)
    dim: bool = False            # footage dims under this layer


def dim_spans(layers: Sequence[Layer]) -> List[Tuple[float, float]]:
    """Merged (start, end) spans where footage is dimmed; overlapping or touching spans become one."""
    spans = sorted((ly.start, ly.end) for ly in layers if ly.dim)
    merged: List[Tuple[float, float]] = []
    for a, b in spans:
        if merged and a - L.DIM_IN_S <= merged[-1][1] + L.DIM_IN_S:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


_FILTER_SCRIPT_OPT: Optional[str] = None


def filter_script_option() -> str:
    """The ffmpeg option that reads a filter graph from a file: -/filter_complex since ffmpeg 7 (9 dropped -filter_complex_script),
    the old option on builds that predate it. Asked once per process."""
    global _FILTER_SCRIPT_OPT
    if _FILTER_SCRIPT_OPT is None:
        try:
            err = subprocess.run(["ffmpeg", "-hide_banner", "-filter_complex_script", os.devnull], capture_output=True, text=True, timeout=30).stderr
        except (OSError, subprocess.SubprocessError):
            err = ""
        _FILTER_SCRIPT_OPT = "-/filter_complex" if "Unrecognized option" in err else "-filter_complex_script"
    return _FILTER_SCRIPT_OPT


class StderrTail:
    """Reads an ffmpeg process's stderr on a thread while frames are written to its stdin. An undrained stderr fills its pipe (about
    4 KB on Windows) and ffmpeg then blocks on it while Python blocks on stdin: a silent hang that ends in a BrokenPipeError with
    ffmpeg's real error never read (War render, 16:48 film, 2026-12-09). text() is ffmpeg's last output, after the process ended."""

    def __init__(self, proc: subprocess.Popen, keep: int = 64 * 1024):
        self._buf = bytearray()
        self._keep = keep
        self._stream = proc.stderr
        self._t = threading.Thread(target=self._run, name="ffmpeg-stderr", daemon=True)
        self._t.start()

    def _run(self) -> None:
        if self._stream is None:
            return
        try:
            for chunk in iter(lambda: self._stream.read1(4096) if hasattr(self._stream, "read1") else self._stream.read(4096), b""):
                self._buf += chunk
                if len(self._buf) > 2 * self._keep:
                    del self._buf[:-self._keep]
        except (OSError, ValueError):
            pass

    def text(self, timeout: float = 10.0) -> str:
        self._t.join(timeout)
        return bytes(self._buf[-self._keep:]).decode("utf-8", "replace")


def filter_graph(shots: Sequence[Shot], layers: Sequence[Layer]) -> str:
    n = len(shots)
    parts = []
    for i, s in enumerate(shots):
        # each shot owns exactly the frames between its start and end on the film's frame grid: trim=duration rounded every
        # shot UP to a whole frame, so the footage drifted up to a frame later per shot and a full-frame card's black base
        # showed for 1-5 frames after the card had ended (Aviation Gimli render). A clip that runs short holds its last frame.
        n_frames = max(1, int(round(s.end * FPS)) - int(round(s.start * FPS)))
        parts.append(f"[{i}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setpts=PTS-STARTPTS,fps={FPS},setsar=1,"
                     f"tpad=stop_mode=clone:stop={2 * FPS},trim=end_frame={n_frames},setpts=PTS-STARTPTS[v{i}]")
    parts.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[base]")
    spans = dim_spans(layers)
    last = "base"
    if spans:
        m = len(spans)
        parts.append(f"[base]split={m + 1}[clear]" + "".join(f"[t{j}]" for j in range(m)))
        # the dimmed plate: footage scaled down and back up (blur), luma x0.24, chroma slightly desaturated, then a vignette
        last = "clear"
        for j, (a, b) in enumerate(spans):
            a0, b0 = max(0.0, a - L.DIM_IN_S), b + L.DIM_IN_S
            parts.append(f"[t{j}]trim=start={a0:.3f}:end={b0:.3f},setpts=PTS-STARTPTS+{a0:.3f}/TB,"
                         f"scale=iw/{L.BACKDROP_SHRINK}:ih/{L.BACKDROP_SHRINK},scale={W}:{H}:flags=bicubic,"
                         f"lutyuv=y='val*{L.BACKDROP_BRIGHTNESS}':u='(val-128)*0.8+128':v='(val-128)*0.8+128',vignette=PI/5,"
                         f"format=yuva420p,fade=t=in:st={a0:.3f}:d={L.DIM_IN_S}:alpha=1,fade=t=out:st={b:.3f}:d={L.DIM_IN_S}:alpha=1[dm{j}]")
            parts.append(f"[{last}][dm{j}]overlay=enable='between(t,{a0:.3f},{b0:.3f})':eof_action=pass[o{j}]")
            last = f"o{j}"
    parts.append(f"[{last}][{n}:v]overlay=format=auto,format=yuv420p[out]")
    return ";\n".join(p for p in parts if p)


def _frame_bytes(t: float, layers: Sequence[Layer], blank: bytes, table: Optional[Dict[str, Any]] = None) -> Tuple[bytes, int]:
    active = [ly for ly in layers if ly.start <= t < ly.end]
    if not active:
        return blank, 0
    img = L.blank()
    for ly in active:
        fn = (table or cards.CARDS).get(ly.kind)
        if fn is None:
            continue
        try:
            out = fn(t - ly.start, ly.end - ly.start, ly.params)
        except Exception:      # one card that fails never stops the film (the segmented War renderer does the same)
            out = None
        if out is not None:
            img = Image.alpha_composite(img, out)
    return img.tobytes(), len(active)


def render(shots: Sequence[Shot], layers: Sequence[Layer], out_path: str, *, crf: int = 20, card_table: Optional[Dict[str, Any]] = None,
           progress_cb: Optional[Any] = None) -> Dict[str, float]:
    """Render the timeline. Returns timing stats {frames, seconds, fps_render, card_frames}."""
    import time

    total = shots[-1].end
    frames = int(round(total * FPS))
    blank = bytes(W * H * 4)
    graph = filter_graph(shots, layers)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as fh:
        fh.write(graph)
        script = fh.name
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for s in shots:
        cmd += ["-ss", f"{s.seek:.3f}", "-t", f"{s.end - s.start + 0.5:.3f}", "-i", s.path]
    cmd += ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
            filter_script_option(), script, "-map", "[out]", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
            "-movflags", "+faststart", "-frames:v", str(frames), out_path]
    t0 = time.time()
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    tail = StderrTail(proc)
    card_frames = 0
    try:
        assert proc.stdin is not None
        for f in range(frames):
            data, n = _frame_bytes(f / FPS, layers, blank, card_table)
            card_frames += 1 if n else 0
            try:
                proc.stdin.write(data)
            except (BrokenPipeError, OSError) as exc:      # ffmpeg exited: say why (its own error), never a bare "Broken pipe"
                try: proc.wait(timeout=30)
                except subprocess.TimeoutExpired: proc.kill()
                raise RuntimeError(f"ffmpeg stopped at frame {f}/{frames} (rc {proc.returncode}, {len(shots)} inputs): "
                                   f"{tail.text()[-800:].strip() or type(exc).__name__}") from exc
            if progress_cb and f % (FPS * 10) == 0:
                try: progress_cb(f / frames, f"single-pass render {f * 100 // max(1, frames)}%")
                except Exception: pass
        try: proc.stdin.close()
        except (BrokenPipeError, OSError): pass
        try: rc = proc.wait(timeout=3600)
        except subprocess.TimeoutExpired: proc.kill(); proc.wait(timeout=30); raise RuntimeError('ffmpeg timed out after 3600 s')
        err = tail.text()
    except BaseException:
        if proc.poll() is None:
            proc.kill()
        raise
    finally:
        Path(script).unlink(missing_ok=True)
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed: {err[-800:]}")
    dt = time.time() - t0
    return {"frames": frames, "seconds": dt, "fps_render": frames / dt if dt else 0.0, "card_frames": card_frames}
