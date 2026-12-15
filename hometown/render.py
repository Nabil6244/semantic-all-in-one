"""The countdown cards drawn to MP4 at Generate (never on a pick or a CSV load): one short MP4 per card, listed in
cards.json by apply.py. Photos are fetched first (pictures.py), then every missing card is drawn by HometownDrawer and
encoded by ffmpeg, several at once in spawn workers (the way Food Files and Prepper Host draw their shots); a card already
drawn is kept (its file name is the hash of everything on it)."""
from __future__ import annotations

import json
import os
import subprocess
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Callable, Dict, List, Optional

from .apply import CARDS_FILE

SIZE = (1920, 1080)
FPS = 30


class Stopped(Exception):
    pass


def jobs(out_dir) -> Dict[str, dict]:
    p = Path(out_dir) / CARDS_FILE
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    except (OSError, ValueError):
        return {}


def missing(out_dir, plan=None) -> List[str]:
    """Card files the plan needs that are not drawn yet (all of cards.json when no plan is given)."""
    from .apply import card_files
    want = card_files(plan) if plan is not None else [str(Path(out_dir) / n) for n in jobs(out_dir)]
    return [p for p in want if not (Path(p).is_file() and Path(p).stat().st_size > 0)]


def draw_card(spec: dict, pictures: Dict[str, str], out: str, size=SIZE, fps: int = FPS) -> str:
    """One card to `out` (H.264, BT.709, like the rest of the app's footage)."""
    from .cards import HometownDrawer
    W, H = size
    dur = float(spec["duration"])
    shot = {"kind": "ht_" + spec["kind"], "t0": 0.0, "t1": dur, "card": spec["card"], "i": 0}
    dr = HometownDrawer({"size": [W, H], "fps": fps, "duration": dur, "shots": [shot], "subscribe": False}, {"pictures": pictures})
    tmp = str(out) + ".part.mp4"
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
                          "-c:v", "libx264", "-preset", os.environ.get("HOMETOWN_PRESET", "veryfast"), "-crf", "19", "-pix_fmt", "yuv420p",
                          "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart", tmp],
                         stdin=subprocess.PIPE)
    try:
        for fr in range(max(1, int(round(dur * fps)))):
            p.stdin.write(dr.frame(shot, fr / fps).tobytes())
    finally:
        p.stdin.close()
        p.wait()
        try:
            dr.close()
        except Exception:
            pass
    if p.returncode:
        raise RuntimeError(f"ffmpeg could not encode {Path(out).name}")
    os.replace(tmp, out)
    return str(out)


def _one(args):
    spec, pictures, out = args
    return draw_card(spec, pictures, out)


def render_all(out_dir, plan=None, *, log: Callable[[str], None] = print, cancel: Optional[Callable[[], bool]] = None,
               workers: Optional[int] = None, fetch=None) -> List[str]:
    """Fetch the photos and draw every missing card. Returns the files drawn. `fetch` is for tests (pictures.fetch by default)."""
    from . import pictures as P
    fetch = fetch or P.fetch
    listed = jobs(out_dir)
    todo = []
    for path in missing(out_dir, plan):
        spec = listed.get(Path(path).name)
        if spec is None:
            log(f"[HOMETOWN] {Path(path).name} is not in {CARDS_FILE}: load the beat CSV again")
            continue
        if cancel and cancel():
            raise Stopped("Stopped.")
        pics, credits = fetch(spec.get("queries") or {}, log=log)
        spec = dict(spec, card=dict(spec["card"], credit=P.credit_line(credits)))
        todo.append((spec, pics, path))
    if not todo:
        return []
    log(f"[HOMETOWN] drawing {len(todo)} countdown card(s)")
    done: List[str] = []
    workers = workers or max(1, min(4, (os.cpu_count() or 4) - 2, len(todo)))
    if workers > 1:
        try:
            import multiprocessing as mp
            with ProcessPoolExecutor(max_workers=workers, mp_context=mp.get_context("spawn")) as ex:
                futs = [ex.submit(_one, j) for j in todo]
                for fu in as_completed(futs):
                    done.append(fu.result())
                    log(f"[HOMETOWN] card {len(done)}/{len(todo)} drawn")
                    if cancel and cancel():
                        for g in futs:
                            g.cancel()
                        raise Stopped("Stopped.")
        except Stopped:
            raise
        except Exception as exc:  # noqa: BLE001 - finish on this core
            log(f"[HOMETOWN] workers failed ({type(exc).__name__}: {exc}); drawing on one core")
    for j in todo:
        if j[2] in done or (Path(j[2]).is_file() and Path(j[2]).stat().st_size > 0):
            continue
        if cancel and cancel():
            raise Stopped("Stopped.")
        done.append(_one(j))
        log(f"[HOMETOWN] card {len(done)}/{len(todo)} drawn")
    return done
