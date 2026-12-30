"""Real terrain for the War maps: hill shading and a height tint from public elevation tiles (Terrarium: SRTM / GMTED / ETOPO, no key).

    shade(img, mosaic_view, land_mask, strength) -> (img, drawn)     drawn is False when the heights are not available (offline)

The tiles share the app's elevation cache (~/.videogen/terrarium, also used by agent_kit), so each one is fetched once per computer. Offline
or with VIDEOGEN_WAR_RELIEF=0 the map keeps its plain look: a missing tile never stops a plan or a render. During a test run nothing is
fetched. The relief is decoration of real ground: it makes no claim about positions, control or events.
"""

from __future__ import annotations

import logging
import math
import os
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from typing import Any, List, Optional, Tuple

import numpy as np
from PIL import Image

log = logging.getLogger("cinematic_explainer.war.relief")

TILE_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
TILE_CACHE = Path.home() / ".videogen" / "terrarium"
MIN_Z, MAX_Z = 3, 9
MAX_TILES = 160                 # one map never asks for more than this: the zoom drops until it fits
TIMEOUT_S = 6.0
RETRY_S = 300.0                 # after a failed fetch the network is left alone this long (an offline render must not wait tile by tile)
LIGHT = (-0.55, -0.62, 0.56)    # from the north-west, low enough for soft shadows
HYPSO = ((0.0, (0, 0, 0)), (180.0, (4, 5, 1)), (600.0, (16, 13, 4)), (1500.0, (34, 28, 16)), (3500.0, (62, 58, 52)))   # added to the land colour by height

_lock = threading.Lock()
_down_until = 0.0


def enabled() -> bool:
    return os.environ.get("VIDEOGEN_WAR_RELIEF", "1") != "0"


def _may_fetch() -> bool:
    if "pytest" in sys.modules or "unittest" in sys.modules and os.environ.get("VIDEOGEN_WAR_RELIEF") != "1":
        return False
    return time.time() >= _down_until


def _tile(z: int, x: int, y: int) -> Optional[Image.Image]:
    global _down_until
    n = 1 << z
    if not 0 <= y < n:
        return None
    x %= n
    p = TILE_CACHE / f"{z}_{x}_{y}.png"
    if p.is_file():
        try:
            im = Image.open(p)
            im.load()
            return im.convert("RGB")
        except Exception:  # noqa: BLE001 - a broken cache file is fetched again
            pass
    if not _may_fetch():
        return None
    try:
        req = urllib.request.Request(TILE_URL.format(z=z, x=x, y=y), headers={"User-Agent": "video-generator-maps"})
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            data = r.read()
        im = Image.open(BytesIO(data)).convert("RGB")
        TILE_CACHE.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_bytes(data)
        os.replace(tmp, p)
        return im
    except Exception as exc:  # noqa: BLE001
        with _lock:
            if time.time() >= _down_until:
                log.warning("terrain tiles not reachable (%s): maps keep their plain look for now", type(exc).__name__)
            _down_until = time.time() + RETRY_S
        return None


def _span(mv: Any, z: int) -> Tuple[float, float, float, float]:
    """The view in tile units at zoom z: x0, y0, x1, y1."""
    n = float(1 << z)
    x0 = ((mv.cx - mv.hw) / (2 * math.pi) + 0.5) * n
    x1 = ((mv.cx + mv.hw) / (2 * math.pi) + 0.5) * n
    y0 = (0.5 - (mv.cy + mv.hh) / (2 * math.pi)) * n
    y1 = (0.5 - (mv.cy - mv.hh) / (2 * math.pi)) * n
    return x0, y0, x1, y1


def _tiles_for(mv: Any) -> Tuple[int, List[Tuple[int, int]]]:
    z = int(round(math.log2(max(1e-6, 2 * math.pi * mv.w / (2 * mv.hw) / 256.0))))
    z = max(MIN_Z, min(MAX_Z, z))
    while True:
        x0, y0, x1, y1 = _span(mv, z)
        cells = [(x, y) for y in range(math.floor(y0), math.floor(y1) + 1) for x in range(math.floor(x0), math.floor(x1) + 1)]
        if len(cells) <= MAX_TILES or z <= MIN_Z:
            return z, cells
        z -= 1


def heights(mv: Any) -> Optional[np.ndarray]:
    """Metres above sea level on the view's own pixels (h x w), or None when any part of the ground is unknown."""
    z, cells = _tiles_for(mv)
    if not cells:
        return None
    with ThreadPoolExecutor(8) as ex:
        got = list(ex.map(lambda c: _tile(z, c[0], c[1]), cells))
    n = 1 << z
    if any(im is None and 0 <= c[1] < n for c, im in zip(cells, got)):
        return None
    cx0, cy0 = min(c[0] for c in cells), min(c[1] for c in cells)
    cx1, cy1 = max(c[0] for c in cells) + 1, max(c[1] for c in cells) + 1
    rgb = Image.new("RGB", ((cx1 - cx0) * 256, (cy1 - cy0) * 256), (128, 0, 0))
    for (x, y), im in zip(cells, got):
        if im is not None:
            rgb.paste(im, ((x - cx0) * 256, (y - cy0) * 256))
    a = np.asarray(rgb, dtype=np.float32)
    ele = Image.fromarray(a[..., 0] * 256.0 + a[..., 1] + a[..., 2] / 256.0 - 32768.0)
    x0, y0, x1, y1 = _span(mv, z)
    box = ((x0 - cx0) * 256, (y0 - cy0) * 256, (x1 - cx0) * 256, (y1 - cy0) * 256)
    box = (max(0.0, box[0]), max(0.0, box[1]), min(float(rgb.width), box[2]), min(float(rgb.height), box[3]))
    return np.asarray(ele.resize((mv.w, mv.h), Image.BICUBIC, box=box), dtype=np.float32)


def light(ele: np.ndarray) -> np.ndarray:
    """-1 (in shadow) .. 0 (flat ground) .. 1 (facing the light). The slope is scaled to the picture: plains keep their river valleys at any
    zoom and mountains do not burn out."""
    e = np.maximum(ele, -20.0)
    gy, gx = np.gradient(e)
    mag = np.hypot(gx, gy)
    ref = float(np.percentile(mag[::4, ::4], 92)) or 1.0
    k = 0.72 / max(ref, 0.25)
    nx, ny = -gx * k, -gy * k
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + 1.0)
    lx, ly, lz = LIGHT
    ln = math.sqrt(lx * lx + ly * ly + lz * lz)
    s = (nx * lx + ny * ly + lz) * inv / ln - lz / ln
    return np.clip(s * 1.35, -1.0, 1.0)


def shade(img: Image.Image, mv: Any, land: np.ndarray, strength: float = 1.0) -> Tuple[Image.Image, bool]:
    """The map picture with lit terrain on its land pixels (`land`: bool h x w). The sea keeps its exact colour, which the label placement tests."""
    if not enabled():
        return img, False
    ele = heights(mv)
    if ele is None:
        return img, False
    s = light(ele)
    a = np.asarray(img.convert("RGB"), dtype=np.float32)
    gain = 1.0 + strength * np.where(s >= 0, 0.85 * s, 0.70 * s)
    out = a * gain[..., None]
    hs = [h for h, _ in HYPSO]
    for c in range(3):
        out[..., c] += strength * np.interp(ele, hs, [v[c] for _, v in HYPSO]).astype(np.float32)
    out = np.where(land[..., None], out, a)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB"), True
