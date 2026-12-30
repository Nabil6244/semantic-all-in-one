"""The War cards drawn at the film's own size (1920 x 1080), 2026-12-24.

The other card modules draw at 1280 x 720 and the renderer enlarges them, which softens every letter. The kinds here take the same params as
the card they replace (planning, sound, the CSV names and the checks do not change) and draw at 1920 x 1080:

    HD_CARDS = {kind: draw}         draw(t, dur, params) -> RGBA 1920 x 1080, or None when the params hold nothing to show
    wrap(kind, draw)                the registry's function: returns 1280 x 720 like every card, with the full-size drawing on .native

segments._compose asks for .native when a piece carries one of these kinds; every other caller (plan checks, tests) gets the usual size.
A kind drawn over footage stays see-through (kit_bignum, lay_stat_split, ...); a full-frame kind stays opaque, on the topographic plate.
No text is added that the params do not carry, and a fact the catalogue does not hold is left out, never shown as "not stated".
"""

from __future__ import annotations

import logging
import math
from collections import OrderedDict
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from . import cards as C
from . import cards_kit as K
from . import graphics_lib as GL
from . import icons as I
from . import layouts as LY
from . import motion as M
from . import tokens as T
from .. import look as L

W, H = 1920, 1080
MX, MY = 104, 92                              # safe margins
YELLOW, RED, CREAM = (255, 210, 26, 255), (232, 56, 52, 255), (246, 242, 232, 255)
DIM, LINE, INK, PAPER = (178, 188, 202, 255), (92, 110, 134, 255), (20, 22, 27, 255), (243, 238, 226, 255)
COL = {"yellow": YELLOW, "red": RED, "cream": CREAM, "blue": (98, 164, 244, 255)}
RGBA = Tuple[int, int, int, int]

_MEMO: "OrderedDict[Any, Any]" = OrderedDict()


def _memo(key: Any, build: Callable[[], Any]) -> Any:
    if key in _MEMO:
        _MEMO.move_to_end(key)
        return _MEMO[key]
    v = _MEMO[key] = build()
    while len(_MEMO) > 48:
        _MEMO.popitem(last=False)
    return v


# ------------------------------------------------------------------------------------------------ timing
def _e(t: float, start: float, length: float = 0.5) -> float:
    return M.ease_out(M.ramp(t, start, length))


def _end(t: float, dur: float) -> float:
    return K._out_alpha(t, dur) if dur > 0 else 1.0


def _a(col: Sequence[int], k: float) -> RGBA:
    return (col[0], col[1], col[2], int((col[3] if len(col) > 3 else 255) * M.clamp01(k)))


# ------------------------------------------------------------------------------------------------ type
def _w(text: str, f, sp: float = 0.0) -> float:
    return sum(f.getlength(ch) + f.size * sp for ch in text) if sp else f.getlength(text)


def _wrap(text: str, f, width: float, sp: float = 0.0, max_lines: int = 3) -> List[str]:
    lines: List[str] = []
    for w in str(text).split():
        if lines and _w(lines[-1] + " " + w, f, sp) <= width:
            lines[-1] += " " + w
        else:
            lines.append(w)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        while lines[-1] and _w(lines[-1] + "…", f, sp) > width:
            lines[-1] = lines[-1][:-1].rstrip()
        lines[-1] += "…"
    return lines


def _fit(text: str, kind: str, sizes: Sequence[int], width: float, max_lines: int, sp: float = 0.0):
    """The largest size at which the whole text fits the width in max_lines."""
    f = T.font(kind, sizes[-1])
    for s in sizes:
        f = T.font(kind, s)
        ls = _wrap(text, f, width, sp, 99)
        if len(ls) <= max_lines and max(_w(x, f, sp) for x in ls) <= width:
            return f, ls
    return f, _wrap(text, f, width, sp, max_lines)


def _put(d: ImageDraw.ImageDraw, x: float, y: float, text: str, f, fill, sp: float = 0.0, shadow: int = 0) -> None:
    for dx, dy, col in (((3, 4, (0, 0, 0, shadow * fill[3] // 255)),) if shadow else ()) + ((0, 0, tuple(fill)),):
        if sp:
            L.spaced(d, (x + dx, y + dy), text, f, col, sp)
        else:
            d.text((x + dx, y + dy), text, font=f, fill=col)


def _cap(f) -> Tuple[float, float]:
    """(top, bottom) of the capitals inside the font's line: condensed faces sit high in it, so blocks and gaps are set by the letters."""
    b = f.getbbox("H")
    return float(b[1]), float(b[3])


def _layer() -> Tuple[Image.Image, ImageDraw.ImageDraw]:
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def _halo(text: str, f, col: RGBA, sp: float = 0.0, r: int = 34, power: float = 0.55) -> Image.Image:
    """Light spilling from big figures: a blurred copy, drawn under them. Offset (-2r, -2r) from the text."""
    def build() -> Image.Image:
        w_, h_ = int(_w(text, f, sp)) + 4 * r, int(f.size * 1.3) + 4 * r
        im = Image.new("L", (max(1, w_ // 4), max(1, h_ // 4)), 0)
        full = Image.new("L", (w_, h_), 0)
        _d = ImageDraw.Draw(full)
        if sp:
            L.spaced(_d, (2 * r, 2 * r), text, f, 255, sp)
        else:
            _d.text((2 * r, 2 * r), text, font=f, fill=255)
        im = full.resize(im.size, Image.BOX).filter(ImageFilter.GaussianBlur(r / 4)).resize((w_, h_), Image.BICUBIC)
        out = Image.new("RGBA", (w_, h_), col[:3] + (0,))
        out.putalpha(im.point(lambda v: int(v * power)))
        return out
    return _memo(("halo", text, f.size, getattr(f, "path", ""), col, sp, r, power), build)


def _paste(img: Image.Image, el: Image.Image, x: float, y: float, k: float = 1.0) -> None:
    """alpha_composite that accepts any position."""
    if k <= 0.003:
        return
    el = L.fade(el, k)
    x, y = int(round(x)), int(round(y))
    sx, sy = max(0, -x), max(0, -y)
    if sx >= el.width or sy >= el.height or x >= W or y >= H:
        return
    img.alpha_composite(el, (max(0, x), max(0, y)), (sx, sy, min(el.width, W - x), min(el.height, H - y)))


# ------------------------------------------------------------------------------------------------ surfaces
def _topo() -> Image.Image:
    """The plate: contour lines of an invented landscape (noise; it is no real place), softly lit from the upper left."""
    w, h = W + 200, H + 120
    rng = np.random.RandomState(1944)
    z = np.zeros((h, w), dtype=np.float32)
    for cells, amp in ((3, 1.0), (6, 0.5), (12, 0.2), (26, 0.06)):
        g = Image.fromarray(rng.rand(cells + 3, int(cells * w / h) + 3).astype(np.float32))
        z += amp * np.asarray(g.resize((w, h), Image.BICUBIC), dtype=np.float32)
    gy, gx = np.gradient(z)
    slope = np.hypot(gx, gy) + 1e-6
    lines = np.zeros((h, w), dtype=np.float32)
    for step, width, power in ((0.0625, 0.8, 0.15), (0.25, 1.3, 0.28)):
        off = np.abs((z / step + 0.5) % 1.0 - 0.5) * step / slope               # distance to the nearest contour, in pixels
        lines = np.maximum(lines, np.clip(width + 0.5 - off, 0, 1) * power)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    pool = np.exp(-(((xx - w * 0.40) / (w * 0.62)) ** 2 + ((yy - h * 0.42) / (h * 0.70)) ** 2))
    relief = np.clip((gx * 0.6 + gy * 0.8) * -9.0, -0.35, 0.35)
    base = np.array((1, 2, 4), dtype=np.float32) + pool[..., None] * np.array((6, 11, 19), dtype=np.float32)
    base *= (1.0 + relief)[..., None]
    base += (lines * (0.35 + 0.65 * pool))[..., None] * np.array((120, 160, 205), dtype=np.float32)
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").convert("RGBA")


def _plate(t: float) -> Image.Image:
    """The opaque plate; it slides slowly, so a full-frame card never stands still."""
    big = _memo("topo", _topo)
    x = 100 + 92 * math.sin(t * 0.055 - 0.9)
    y = 60 + 52 * math.cos(t * 0.047)
    return big.transform((W, H), Image.AFFINE, (1, 0, x, 0, 1, y), Image.BILINEAR)


def _scrim(side: str = "left", power: int = 214, reach: float = 0.86) -> Image.Image:
    """Darkness behind the words over footage: solid at one side, gone at the other ('full': an even veil, darker at the edges)."""
    def build() -> Image.Image:
        xx = np.linspace(0, 1, W, dtype=np.float32)[None, :].repeat(H, 0)
        yy = np.linspace(-1, 1, H, dtype=np.float32)[:, None]
        if side == "full":
            r = np.clip(np.hypot((xx - 0.5) * 2 * 0.9, yy * 0.8), 0, 1.4)
            a = power * (0.62 + 0.38 * np.clip(r, 0, 1))
        else:
            s = np.clip(1 - (xx if side == "left" else 1 - xx) / reach, 0, 1)
            a = power * s * s * (3 - 2 * s)
        im = Image.new("RGBA", (W, H), (8, 12, 19, 0))
        im.putalpha(Image.fromarray(a.astype(np.uint8), "L"))
        return im
    return _memo(("scrim", side, power, reach), build)


def _ground(t: float, p: dict, side: str = "full") -> Image.Image:
    """Opaque plate, or the veil alone when the card plays over its clip (params['over'])."""
    if (p or {}).get("over"):
        im, _ = _layer()
        im.alpha_composite(_scrim(side, 188))
        return im
    return _plate(t)


def _panel(w: int, h: int, accent: Optional[RGBA] = None, alpha: int = 226) -> Image.Image:
    """Dark glass with a lit top edge and a soft shadow; 40 px of padding all round for the shadow."""
    def build() -> Image.Image:
        im = Image.new("RGBA", (w + 80, h + 80), (0, 0, 0, 0))
        ImageDraw.Draw(im).rectangle([40, 52, 40 + w, 52 + h], fill=(0, 0, 0, 150))
        im = im.filter(ImageFilter.GaussianBlur(16))
        g = Image.linear_gradient("L").resize((w, h))
        body = Image.composite(Image.new("RGBA", (w, h), (15, 21, 31, alpha)), Image.new("RGBA", (w, h), (32, 42, 57, alpha)), g)
        d = ImageDraw.Draw(body)
        d.rectangle([0, 0, w - 1, h - 1], outline=(116, 136, 162, 110), width=1)
        d.line([(0, 0), (w, 0)], fill=(190, 208, 232, 150), width=2)
        if accent:
            d.rectangle([0, 0, w, 5], fill=accent)
        im.paste(body, (40, 40))
        return im
    return _memo(("panel", w, h, accent, alpha), build)


def _chip(status: str, text: Optional[str] = None) -> Image.Image:
    """The honesty chip (ATTRIBUTED, DISPUTED, ...): a coloured dot and its word."""
    def build() -> Image.Image:
        f = T.font("bold", 21)
        s = (text or T.STATUS_LABEL.get(status, status)).upper()
        w_ = int(_w(s, f, 0.08)) + 58
        im = Image.new("RGBA", (w_, 42), (10, 14, 21, 226))
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, w_ - 1, 41], outline=(120, 138, 162, 170), width=1)
        d.ellipse([16, 15, 28, 27], fill=T.STATUS_COLOUR.get(status, T.GREY))
        L.spaced(d, (42, 8), s, f, CREAM, 0.08)
        return im
    return _memo(("chip", status, text), build)


def _rule(d: ImageDraw.ImageDraw, x: float, y: float, w: float, k: float, col: RGBA = RED, h: int = 6) -> None:
    if k > 0:
        d.rectangle([x, y, x + w * k, y + h], fill=col)


def _title(d: ImageDraw.ImageDraw, t: float, text: str, date: str = "") -> None:
    """The heading of a full-frame data card: large caps that slide in, a red rule that draws under them; an optional date on the right."""
    k = _e(t, 0.05, 0.45)
    if text:
        f, ls = _fit(text.upper(), "display", (92, 82, 72, 62), W - 2 * MX - (320 if date else 0), 1, 0.02)
        _put(d, MX - 40 * (1 - k), MY - 14, ls[0], f, _a(CREAM, k), 0.02)
        _rule(d, MX, MY - 14 + _cap(f)[1] + 22, 150, _e(t, 0.25, 0.5))
    if date:
        f = T.font("display", 44)
        s = date.upper()
        _put(d, W - MX - _w(s, f, 0.05), MY + 14, s, f, _a(YELLOW, k), 0.05)


def _bar(w: int, h: int, col: RGBA) -> Image.Image:
    """A lit bar: brighter toward its far end."""
    def build() -> Image.Image:
        g = Image.linear_gradient("L").rotate(90, expand=True).resize((max(1, w), h))
        lo = tuple(int(c * 0.62) for c in col[:3]) + (255,)
        im = Image.composite(Image.new("RGBA", g.size, col), Image.new("RGBA", g.size, lo), g)
        ImageDraw.Draw(im).line([(0, 0), (w, 0)], fill=tuple(min(255, int(c * 1.2) + 24) for c in col[:3]) + (255,), width=2)
        return im
    return _memo(("bar", w, h, col), build)


def _source(d: ImageDraw.ImageDraw, text: str, k: float, y: int = H - 74) -> None:
    if text:
        f = T.font("regular", 23)
        _put(d, MX, y, _wrap(text, f, W - 2 * MX, 0, 1)[0], f, _a(DIM, k), 0, 150)


# ------------------------------------------------------------------------------------------------ figures
def _figure(img: Image.Image, x: float, y: float, shown: str, final: str, f, col: RGBA, k: float) -> None:
    """A big number with its light: the light swells as the count lands."""
    r = max(20, int(f.size * 0.13))
    _paste(img, _halo(final, f, col, 0.0, r), x - 2 * r, y - 2 * r, k * k)
    lay, d = _layer()
    _put(d, x, y, shown, f, col, 0.0, 170)
    _paste(img, lay, 0, 0, min(1.0, k * 2.5))


def kit_bignum(t: float, dur: float, p: dict) -> Optional[Image.Image]:
    p = p or {}
    if p.get("value") in (None, ""):
        return None
    shown, final = LY._count_text(p["value"], t, 0.1, 0.9) if p.get("count", True) else (str(p["value"]),) * 2
    col = COL.get(str(p.get("colour") or "yellow"), YELLOW)
    ob, k = _end(t, dur), _e(t, 0.0, 0.5)
    img, _ = _layer()
    img.alpha_composite(L.fade(_scrim("left"), k))
    f, _ls = _fit(final, "display", (400, 360, 320, 280, 240, 200, 160, 130), W * 0.62, 1)
    x, y = W * K._num(p.get("x"), 0.055), H * K._num(p.get("y"), 0.42) - f.size * 0.56
    _figure(img, x - 60 * (1 - k), y, shown, final, f, col, k)
    lay, d = _layer()
    ty = y + _cap(f)[1] + 34
    if str(p.get("label") or "").strip():
        fl, ls = _fit(str(p["label"]).upper(), "display", (80, 70, 60), W * 0.55, 2, 0.03)
        kl = _e(t, 0.4)
        for i, ln in enumerate(ls):
            _put(d, x, ty + i * fl.size * 1.04 + 24 * (1 - kl), ln, fl, _a(CREAM, kl), 0.03, 170)
        ty += len(ls) * fl.size * 1.04 + 8
    if str(p.get("sub") or "").strip():
        fs = T.font("bold", 36)
        _put(d, x, ty + 8, _wrap(str(p["sub"]), fs, W * 0.55, 0, 1)[0], fs, _a(DIM, _e(t, 0.6)), 0, 170)
        ty += 58
    _rule(d, x, ty + 22, 390, _e(t, 0.35, 0.6), col, 7)
    img.alpha_composite(lay)
    return L.fade(img, ob)


def lay_stat_split(t: float, dur: float, p: dict) -> Optional[Image.Image]:
    p = p if isinstance(p, dict) else {}
    if p.get("value") in (None, ""):
        return None
    col = COL.get(str(p.get("colour") or "yellow"), YELLOW)
    rows = [r for r in (p.get("rows") or []) if isinstance(r, dict)][:4]
    text = str(p.get("text") or "").strip()
    side = bool(text or rows)
    lw = 930 if side else 1500
    v = p["value"]
    if p.get("prefix") or p.get("suffix"):
        v = f"{p.get('prefix') or ''}{(f'{v:,}' if isinstance(v, int) and v >= 1000 else v)}{p.get('suffix') or ''}"
    shown, final = LY._count_text(v, t, 0.15, 0.9)
    f, _ls = _fit(final, "display", (430, 390, 350, 310, 270, 230, 190, 150, 120), lw, 1)
    label = str(p.get("label") or "").strip()
    fl, ll = _fit(label.upper(), "display", (92, 80, 70, 60), lw, 2, 0.02) if label else (None, [])
    sub = str(p.get("sub") or "").strip()
    fs = T.font("bold", 36)
    sl = _wrap(sub, fs, lw, 0, 2) if sub else []
    ct, cb = _cap(f)
    total = cb - ct + 44 + (len(ll) * fl.size * 1.04 + 8 if ll else 0) + len(sl) * 48 + 110
    y = max(MY + 40, (H - total) / 2 - 20)
    img, _ = _layer()
    img.alpha_composite(L.fade(_scrim("left", 200, 0.95), _e(t, 0, 0.4)))
    _figure(img, MX, y - ct, shown, final, f, col, _e(t, 0.0, 0.5))
    lay, d = _layer()
    y += cb - ct + 44
    for i, ln in enumerate(ll):
        k = _e(t, 0.5 + 0.1 * i)
        _put(d, MX, y + 26 * (1 - k), ln, fl, _a(CREAM, k), 0.02, 170)
        y += fl.size * 1.04
    y += 8 if ll else 0
    for ln in sl:
        _put(d, MX, y, ln, fs, _a(DIM, _e(t, 0.7)), 0, 170)
        y += 48
    _rule(d, MX, y + 18, min(lw, 700), _e(t, 0.5, 0.7), col, 7)
    img.alpha_composite(lay)
    chip = _chip(T.status_of(p) if p.get("status") else "attributed", C._claim_text(p))
    _paste(img, chip, MX, y + 50, _e(t, 0.9))
    if p.get("as_of"):
        lay, d = _layer()
        _put(d, MX + chip.width + 22, y + 55, f"AS OF {str(p['as_of']).upper()}", T.font("bold", 26), _a(DIM, _e(t, 1.0)), 0, 150)
        img.alpha_composite(lay)
    if side:
        px, pw = 1100, W - MX - 1100
        ft, fr, fv = T.font("regular", 41), T.font("bold", 27), T.font("display", 60)
        tl = _wrap(text, ft, pw - 88, 0, 6) if text else []
        pt = str(p.get("panel_title") or "").strip().upper()
        ph = 40 + (52 if pt else 0) + (len(tl) * 56 + 26 if tl else 0) + len(rows) * 118 + 12
        py = max(MY, (H - ph) / 2 - 20)
        k = _e(t, 0.45)
        _paste(img, _panel(pw, ph, col), px - 40 + 50 * (1 - k), py - 40, k)
        lay, d = _layer()
        yy = py + 40
        if pt:
            _put(d, px + 44, yy, pt, T.font("bold", 25), _a(DIM, _e(t, 0.7)), 0.1)
            yy += 52
        for i, ln in enumerate(tl):
            ki = _e(t, 0.8 + 0.12 * i, 0.4)
            _put(d, px + 44, yy + 14 * (1 - ki), ln, ft, _a(CREAM, ki))
            yy += 56
        yy += 26 if tl else 0
        vals = [max(0.0, GL._num(r.get("value")) or 0.0) for r in rows]
        top = max(vals + [1e-9])
        for i, r in enumerate(rows):
            ki, g = _e(t, 1.1 + 0.25 * i, 0.3), _e(t, 1.1 + 0.25 * i, 0.9)
            sv = str(r.get("shown") if r.get("shown") is not None else C._fmt(r.get("value")))
            _put(d, px + 44, yy + 10, _wrap(str(r.get("label", "")).upper(), fr, pw - 280, 0.04, 1)[0] if r.get("label") else "", fr, _a(CREAM, ki), 0.04)
            _put(d, px + pw - 44 - _w(sv, fv), yy - 12, sv, fv, _a(CREAM, ki))
            d.rectangle([px + 44, yy + 62, px + pw - 44, yy + 82], fill=(70, 86, 108, int(120 * ki)))
            bw = int((pw - 88) * vals[i] / top * g)
            if bw > 2:
                lay.alpha_composite(L.fade(_bar(pw - 88, 20, COL.get(str(r.get("colour") or ""), col)), ki).crop((0, 0, bw, 20)), (px + 44, int(yy + 62)))
            yy += 118
        img.alpha_composite(lay)
    return L.fade(img, _end(t, dur))


def kit_versus(t: float, dur: float, p: dict) -> Optional[Image.Image]:
    p = p or {}
    a, b = str(p.get("a") or "").strip(), str(p.get("b") or "").strip()
    if not a or not b:
        return None
    img, _ = _layer()
    img.alpha_composite(L.fade(_scrim("full", 140), _e(t, 0, 0.4)))
    lay, d = _layer()
    title = str(p.get("title") or "").strip().upper()
    if title:
        f, ls = _fit(title, "display", (76, 66, 56), W - 2 * MX, 1, 0.03)
        k = _e(t, 0.0)
        _put(d, (W - _w(ls[0], f, 0.03)) / 2, 170 - 20 * (1 - k), ls[0], f, _a(CREAM, k), 0.03, 170)
    colw = W / 2 - MX - 110
    fa, _x = _fit(a, "display", (330, 290, 250, 210, 170, 140, 110, 90), colw, 1)
    fb, _x = _fit(b, "display", (330, 290, 250, 210, 170, 140, 110, 90), colw, 1)
    f = fa if fa.size <= fb.size else fb
    ct, cb = _cap(f)
    y = H * 0.47 - (ct + cb) / 2
    fl = T.font("display", 60)
    for i, (val, lab, col, cx) in enumerate(((a, p.get("a_label"), YELLOW, MX + colw / 2), (b, p.get("b_label"), CREAM, W - MX - colw / 2))):
        k = _e(t, 0.15 + 0.4 * i)
        if k <= 0:
            continue
        shown, final = LY._count_text(val, t, 0.15 + 0.4 * i, 0.8)
        dx = (-70 if i == 0 else 70) * (1 - k)
        _figure(img, cx - _w(final, f) / 2 + dx, y, shown, final, f, col, k)
        for j, ln in enumerate(_wrap(str(lab or "").upper(), fl, colw, 0.03, 2)):
            _put(d, cx - _w(ln, fl, 0.03) / 2 + dx, y + cb + 50 + j * 62, ln, fl, _a(CREAM, k), 0.03, 170)
    k = _e(t, 0.45, 0.4)
    if k > 0:                                              # the divider grows from the middle, VS sits on it
        mid, half = H * 0.47, 250 * k
        d.line([(W / 2, mid - half), (W / 2, mid - 62)], fill=_a(RED, k), width=5)
        d.line([(W / 2, mid + 62), (W / 2, mid + half)], fill=_a(RED, k), width=5)
        fv = T.font("display", 88)
        _put(d, W / 2 - _w("VS", fv) / 2, mid - sum(_cap(fv)) / 2, "VS", fv, _a(RED, k), 0, 170)
    if str(p.get("sub") or "").strip():
        fs = T.font("bold", 34)
        ln = _wrap(str(p["sub"]), fs, W - 2 * MX, 0, 1)[0]
        _put(d, (W - _w(ln, fs)) / 2, H * 0.80, ln, fs, _a(DIM, _e(t, 0.9)), 0, 170)
    img.alpha_composite(lay)
    return L.fade(img, _end(t, dur))


def kit_counter(t: float, dur: float, p: dict) -> Optional[Image.Image]:
    from . import graphics_ref as R

    p = p or {}
    try:
        va, vb = float(p["a"]["value"]), float(p["b"]["value"])
    except (KeyError, TypeError, ValueError):
        return None
    if va == vb or max(abs(va), abs(vb)) == 0:
        return None
    sa, sb = str(p["a"].get("shown") or R._fmt_num(va)), str(p["b"].get("shown") or R._fmt_num(vb))
    img = _plate(t)
    lay, d = _layer()
    _title(d, t, str(p.get("title") or ""), str(p.get("date") or ""))
    roll = min(1.8, max(0.8, dur * 0.3))
    k = M.ease_in_out(M.ramp(t, 0.6, roll))
    v = va + (vb - va) * k
    txt = sb if k >= 1 else R._fmt_num(v, sb)
    f, _x = _fit(max((sa, sb), key=len), "display", (380, 330, 280, 230, 190, 150), W * 0.62, 1)
    ct, cb = _cap(f)
    y = 262 - ct
    up = vb > va
    col = YELLOW if up else COL["blue"]
    _figure(img, MX, y, txt, sb, f, col, _e(t, 0.25))
    unit = str(p.get("unit") or "").upper()
    if unit:
        fu, ul = _fit(unit, "display", (72, 62, 52), W * 0.6, 1, 0.04)
        _put(d, MX, y + cb + 34, ul[0], fu, _a(CREAM, _e(t, 0.4)), 0.04)
    kc = _e(t, 0.6 + roll, 0.35)
    if kc > 0:
        r = vb / va if va else 0
        if "%" in sb and "%" in sa:
            chg = f"{vb - va:+,.0f} PTS"
        elif r >= 3:
            chg = f"×{r:.0f}" if abs(r - round(r)) < 0.05 else f"×{r:.1f}"
        else:
            chg = f"{(r - 1) * 100:+,.0f}%" if va else ""
        if chg:
            fc = T.font("display", 104)
            cw = _w(chg, fc)
            x, (c0, c1) = W - MX - cw - 72, _cap(fc)
            by = y + (ct + cb) / 2 - (c1 - c0) / 2 + 30 * (1 - kc)
            d.rectangle([x, by - 34, x + cw + 72, by + c1 - c0 + 34], fill=_a(RED if up else (44, 104, 190, 255), kc))
            _put(d, x + 36, by - c0, chg, fc, _a((255, 255, 255, 255), kc))
    mx, bw = max(abs(va), abs(vb)), W - 2 * MX
    fl, fn = T.font("bold", 30), T.font("display", 58)
    for i, (lab, val, c_, s_) in enumerate(((p["a"].get("label") or "", va, (142, 156, 176, 255), sa), (p["b"].get("label") or "", v, col, txt))):
        yy = 742 + i * 132
        a2 = _e(t, 0.35 + 0.2 * i, 0.3)
        _put(d, MX, yy, str(lab).upper(), fl, _a(CREAM, a2), 0.05)
        _put(d, W - MX - _w(s_, fn), yy - 24, s_, fn, _a(CREAM, a2))
        d.rectangle([MX, yy + 50, MX + bw, yy + 82], fill=(120, 145, 175, int(46 * a2)))
        n = int(bw * abs(val) / mx * (_e(t, 0.35, 0.6) if i == 0 else 1))
        if n > 2:
            lay.alpha_composite(L.fade(_bar(bw, 32, c_), a2).crop((0, 0, n, 32)), (MX, yy + 50))
    img.alpha_composite(lay)
    return R_wipe(img, t, dur)


def R_wipe(img: Image.Image, t: float, dur: float) -> Image.Image:
    """In over 0.2 s; out on a slanted cut that uncovers the next shot (the reference cards' exit)."""
    if dur > 0 and t > dur - 0.45:
        k = M.ease_in_out((t - (dur - 0.45)) / 0.45)
        e = -W * 0.35 + W * 1.7 * k
        mask = Image.new("L", (W, H), 255)
        ImageDraw.Draw(mask).polygon([(-10, -10), (e + H * 0.18, -10), (e - H * 0.18, H + 10), (-10, H + 10)], fill=0)
        img.putalpha(ImageChops.multiply(img.getchannel("A"), mask))
        return img
    return L.fade(img, M.clamp01(t / 0.2))


# ------------------------------------------------------------------------------------------------ charts and time
def kit_chart(t: float, dur: float, p: dict) -> Optional[Image.Image]:
    p = p or {}
    items = [(str(i.get("label") or ""), GL._num(i.get("value")), str(i.get("display") or i.get("value") or "")) for i in p.get("items") or []
             if isinstance(i, dict) and GL._num(i.get("value")) is not None]
    if len(items) < 2:
        return None
    kind, hi, n = str(p.get("kind") or "bars"), p.get("highlight"), len(items)
    title = str(p.get("title") or "")
    img = _plate(t)
    lay, d = _layer()
    _title(d, t, title)
    top_y = MY + (170 if title else 40)
    vmax = max(v for _, v, _ in items) or 1.0
    fl, fv = T.font("bold", 32), T.font("display", 76)
    is_hi = lambda i, v: hi == i or (hi is None and v == vmax)          # noqa: E731
    grey = (150, 166, 188, 255)
    if kind == "percent" or (kind == "bars" and (n > 3 or max(len(l_) for l_, _, _ in items) > 16)):
        area = H - 120 - top_y
        slot = min(190, area / n)
        y0 = top_y + (area - slot * n) / 2
        for i, (lab, v, disp) in enumerate(items):
            k, g = _e(t, 0.3 + 0.15 * i, 0.35), _e(t, 0.4 + 0.15 * i, 1.0)
            y, col = y0 + slot * i, YELLOW if is_hi(i, v) else grey
            bh = int(min(46, slot * 0.34))
            txt = GL._fmt(v * g, disp or str(v))
            _put(d, MX, y + slot * 0.42 - 44, _wrap(lab.upper(), fl, W * 0.6, 0.04, 1)[0] if lab else "", fl, _a(CREAM, k), 0.04)
            _put(d, W - MX - _w(txt, fv), y + slot * 0.42 - 84, txt, fv, _a(col, k))
            d.rectangle([MX, y + slot * 0.42 + 4, W - MX, y + slot * 0.42 + 4 + bh], fill=(120, 145, 175, int(46 * k)))
            w_ = int((W - 2 * MX) * min(1.0, v / (100.0 if kind == "percent" else vmax)) * g)
            if w_ > 2:
                lay.alpha_composite(L.fade(_bar(W - 2 * MX, bh, col), k).crop((0, 0, w_, bh)), (MX, int(y + slot * 0.42 + 4)))
    elif kind == "line":
        x0, x1, y0, y1 = MX + 60, W - MX - 60, H - 190, top_y + 90
        vmin = min(0.0, min(v for _, v, _ in items))
        P = [(x0 + (x1 - x0) * i / (n - 1), y0 - (y0 - y1) * (v - vmin) / ((vmax - vmin) or 1)) for i, (_, v, _) in enumerate(items)]
        for j in range(5):
            gy = y0 - (y0 - y1) * j / 4
            d.line([(MX, gy), (W - MX, gy)], fill=(150, 175, 205, 130 if j == 0 else 40), width=2)
        frac = M.ease_in_out(M.ramp(t, 0.35, min(2.0, max(1.0, dur * 0.35))))
        part = M.partial_polyline(P, frac)
        if len(part) > 1:
            fill = Image.new("L", (W, H), 0)                             # light under the line, fading to the axis
            ImageDraw.Draw(fill).polygon([(part[0][0], y0)] + list(part) + [(part[-1][0], y0)], fill=255)
            grad = _memo("chartfade", lambda: ImageChops.invert(Image.linear_gradient("L")).resize((W, H)).point(lambda v: int(v * 0.42)))
            shade = Image.new("RGBA", (W, H), YELLOW[:3] + (0,))
            shade.putalpha(ImageChops.multiply(fill, grad))
            img.alpha_composite(shade)
            d.line(part, fill=(0, 0, 0, 170), width=18, joint="curve")
            d.line(part, fill=YELLOW, width=9, joint="curve")
            if frac < 1:
                hx, hy = part[-1]
                for r, a in ((34, 50), (20, 110), (10, 255)):
                    d.ellipse([hx - r, hy - r, hx + r, hy + r], fill=(255, 244, 190, a))
        for i, ((lab, v, disp), (px, py)) in enumerate(zip(items, P)):
            k = _e(t, 0.35 + min(2.0, max(1.0, dur * 0.35)) * (0.5 - math.sin(math.asin(1 - 2 * i / (n - 1)) / 3)) if n > 1 else 0, 0.3)
            if frac * (n - 1) + 1e-6 < i or k <= 0:
                continue
            d.ellipse([px - 15, py - 15, px + 15, py + 15], fill=YELLOW, outline=(16, 20, 28, 255), width=5)
            txt = disp or GL._fmt(v, str(v))
            _put(d, px - _w(txt, fv) / 2, py - 112, txt, fv, _a(CREAM, k), 0, 200)
            s = _wrap(lab.upper(), fl, (x1 - x0) / max(1, n - 1) - 20, 0.04, 1)[0] if lab else ""
            _put(d, px - _w(s, fl, 0.04) / 2, y0 + 28, s, fl, _a(CREAM, k), 0.04)
    elif kind == "donut":
        cx, cy, R0 = W * 0.31, (top_y + H - 90) / 2, 300
        tot = sum(v for _, v, _ in items) or 1.0
        cols = [YELLOW, CREAM, RED, COL["blue"], grey]
        a0, g = -90.0, M.ease_in_out(M.ramp(t, 0.3, 1.3))
        ring = Image.new("RGBA", (1240, 1240), (0, 0, 0, 0))
        rd = ImageDraw.Draw(ring)
        for i, (lab, v, disp) in enumerate(items):
            sw = 360 * v / tot * g
            rd.arc([20, 20, 1220, 1220], a0 + 0.8, a0 + max(0.8, sw - 0.8), fill=cols[i % 5], width=190)
            a0 += sw
            k = _e(t, 0.6 + 0.2 * i)
            y = cy - n * 66 + i * 132
            d.rectangle([W * 0.55, y + 12, W * 0.55 + 14, y + 104], fill=_a(cols[i % 5], k))
            _put(d, W * 0.55 + 42, y - 6, disp or GL._fmt(v, str(v)), fv, _a(CREAM, k))
            _put(d, W * 0.55 + 42, y + 74, _wrap(lab.upper(), fl, W * 0.36, 0.04, 1)[0] if lab else "", fl, _a(DIM, k), 0.04)
        _paste(img, ring.resize((2 * R0, 2 * R0), Image.LANCZOS), cx - R0, cy - R0)
    else:
        base, slot = H - 190, (W - 2 * MX) / n
        area, bw = base - top_y - 110, int(min(330, slot * 0.6))
        for i, (lab, v, disp) in enumerate(items):
            k, g = _e(t, 0.3 + 0.2 * i, 0.3), _e(t, 0.4 + 0.2 * i, 1.0)
            cx, col = MX + slot * (i + 0.5), YELLOW if is_hi(i, v) else grey
            bh = int(area * max(0.0, v) / vmax * g)
            if bh > 2:
                bar = _memo(("vbar", bw, int(area), col), lambda: _bar(int(area), bw, col).rotate(90, expand=True))
                lay.alpha_composite(L.fade(bar.crop((0, bar.height - bh, bw, bar.height)), k), (int(cx - bw / 2), int(base - bh)))
            f, _x = _fit(GL._fmt(v, disp or str(v)), "display", (130, 110, 90, 76), slot - 20, 1)
            txt = GL._fmt(v * g, disp or str(v))
            _put(d, cx - _w(txt, f) / 2, base - bh - f.size * 1.12, txt, f, _a(col, k), 0, 170)
            s = _wrap(lab.upper(), fl, slot - 20, 0.04, 1)[0] if lab else ""
            _put(d, cx - _w(s, fl, 0.04) / 2, base + 26, s, fl, _a(CREAM, k), 0.04)
        d.line([(MX, base), (W - MX, base)], fill=(170, 190, 215, 190), width=3)
    _source(d, str(p.get("source") or ""), _e(t, 0.8))
    img.alpha_composite(lay)
    return L.fade(img, min(M.ramp(t, 0.0, 0.2), GL._out(t, dur)))


def lay_timeline(t: float, dur: float, p: dict) -> Optional[Image.Image]:
    p = p if isinstance(p, dict) else {}
    items = [q for q in (p.get("items") or []) if isinstance(q, dict) and str(q.get("date") or "").strip()][:8]
    n = len(items)
    if n < 2:
        return None
    times = list(p.get("times") or [])
    if len(times) < n:
        span = max(1.0, dur - 1.6)
        times = [0.5 + span * i / n for i in range(n)]
    img, _ = _layer()
    img.alpha_composite(L.fade(_scrim("full", 160), _e(t, 0, 0.4)))
    lay, d = _layer()
    _title(d, t, str(p.get("title") or ""))
    chip = _chip(T.status_of(p) if p.get("status") else "confirmed")
    _paste(lay, chip, W - MX - chip.width, MY + 18, _e(t, 0.2))
    step = (W - 2 * MX - 120) / (n - 1)
    x0, ly = MX + 60, 590
    done = max([i + M.ease_in_out(M.ramp(t, times[i], 0.5)) for i in range(n) if t >= times[i]] + [0.0])
    d.line([(MX, ly), (W - MX, ly)], fill=(150, 172, 200, 90), width=3)
    xe = x0 + step * min(n - 1, done)
    if done > 0:
        d.line([(MX, ly), (xe, ly)], fill=RED, width=8)
    now = max([i for i in range(n) if t >= times[i]] + [-1])
    colw = min(420, step - 36)
    for i, it in enumerate(items):
        cx, k = x0 + step * i, _e(t, times[i], 0.45)
        if k <= 0:
            d.ellipse([cx - 7, ly - 7, cx + 7, ly + 7], fill=(150, 172, 200, 150))
            continue
        cur = i == now                                                    # the date being told is lit; the ones before step back
        r = 19 * (0.4 + 0.6 * k)
        if cur:
            sc, al = M.pulse(t - times[i], 1.6)
            d.ellipse([cx - r * sc - 8, ly - r * sc - 8, cx + r * sc + 8, ly + r * sc + 8], outline=_a(RED, al * 0.8), width=4)
        d.ellipse([cx - r - 7, ly - r - 7, cx + r + 7, ly + r + 7], fill=(12, 16, 24, 255))
        d.ellipse([cx - r, ly - r, cx + r, ly + r], fill=RED if cur else (170, 184, 204, 255), outline=CREAM, width=4)
        f, dl = _fit(str(it["date"]).upper(), "display", (170, 150, 130, 112, 96, 80, 66), colw, 1, 0.01)
        w_ = _w(dl[0], f, 0.01)
        x = min(max(cx - w_ / 2, MX - 20), W - MX + 20 - w_)
        yd = ly - 62 - _cap(f)[1] - 24 * (1 - k)
        if cur:
            _paste(img, _halo(dl[0], f, YELLOW, 0.01, 26, 0.4), x - 52, yd - 52, k)
        _put(d, x, yd, dl[0], f, _a(YELLOW if cur else (214, 196, 130, 255), k), 0.01, 170)
        cap = str(it.get("text") or "").strip()
        if cap:
            fc = T.font("bold", 26)
            for sz in (38, 34, 30, 26):
                fc = T.font("bold", sz)
                if max(fc.getlength(w) for w in cap.split()) <= colw and len(_wrap(cap, fc, colw, 0, 9)) <= 4:
                    break
            kc = _e(t, times[i] + 0.15, 0.4)
            for j, ln in enumerate(_wrap(cap, fc, colw, 0, 4)):
                lw = _w(ln, fc)
                xx = min(max(cx - lw / 2, MX - 20), W - MX + 20 - lw)
                _put(d, xx, ly + 56 + j * fc.size * 1.3 + 16 * (1 - kc), ln, fc, _a(CREAM if cur else DIM, kc), 0, 170)
    img.alpha_composite(lay)
    return L.fade(img, _end(t, dur))


# ------------------------------------------------------------------------------------------------ words
def _bars(img: Image.Image, t: float, dur: float) -> None:
    """Cinema bars close in and open again."""
    k = _e(t, 0.0, 0.6) * (1.0 - _e(t, max(0.0, dur - 0.4), 0.4) if dur > 1.0 else 1.0)
    h = int(H * 0.095 * k)
    if h > 0:
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, W, h], fill=(0, 0, 0, 255))
        d.rectangle([0, H - h, W, H], fill=(0, 0, 0, 255))


def kit_title(t: float, dur: float, p: dict) -> Optional[Image.Image]:
    p = p or {}
    text = str(p.get("text") or "").strip().upper()
    if not text:
        return None
    img = _ground(t, p)
    f, ls = _fit(text, "display", (220, 190, 164, 140, 120, 100), W * 0.84, 2, 0.02)
    lh = f.size * 1.04
    sub = str(p.get("sub") or "").strip().upper()
    ct, cb = _cap(f)
    y = H * 0.49 - ((len(ls) - 1) * lh + ct + cb) / 2 - (46 if sub else 0)
    lay, d = _layer()
    for i, ln in enumerate(ls):                                           # each line rises out of its own baseline
        k = _e(t, 0.25 + 0.16 * i, 0.7)
        x = (W - _w(ln, f, 0.02)) / 2
        _paste(img, _halo(ln, f, (120, 170, 230, 255), 0.02, 40, 0.35), x - 80, y - 80, k * k)
        row = Image.new("RGBA", (W, int(lh) + 14), (0, 0, 0, 0))
        _put(ImageDraw.Draw(row), x, lh * (1 - k), ln, f, CREAM, 0.02, 150)
        _paste(lay, row, 0, y, min(1.0, k * 2))
        y += lh
    y += cb - lh + 12                                                     # from the feet of the last line
    k = _e(t, 0.8, 0.6)
    d.rectangle([W / 2 - 170 * k, y + 26, W / 2 + 170 * k, y + 34], fill=_a(RED, min(1, k * 3)))
    if sub:
        fs = T.font("bold", 38)
        ln = _wrap(sub, fs, W * 0.76, 0.06, 1)[0]
        _put(d, (W - _w(ln, fs, 0.06)) / 2, y + 62, ln, fs, _a(DIM, _e(t, 1.1)), 0.06, 150)
    img.alpha_composite(lay)
    _bars(img, t, dur)
    return L.fade(img, _end(t, dur))


def kit_datecard(t: float, dur: float, p: dict) -> Optional[Image.Image]:
    p = p or {}
    date = str(p.get("date") or "").strip().upper()
    if not date:
        return None
    img = _ground(t, p)
    f, ls = _fit(date, "display", (330, 290, 250, 210, 180, 150), W * 0.84, 1, 0.01)
    ct, cb = _cap(f)
    y = H * (0.44 if str(p.get("sub") or "").strip() else 0.49) - (ct + cb) / 2
    w_ = _w(ls[0], f, 0.01)
    x = (W - w_) / 2
    lay, d = _layer()
    _paste(img, _halo(ls[0], f, YELLOW, 0.01, 44, 0.42), x - 88, y - 88, _e(t, 0.3, 0.9))
    for i, ch in enumerate(ls[0]):                                        # the characters drop into place one after another, like a counter
        k = _e(t, 0.12 + i * min(0.06, 0.5 / len(ls[0])), 0.4)
        if k > 0:
            _put(d, x, y - 70 * (1 - k), ch, f, _a(YELLOW, k), 0, 150)
        x += f.getlength(ch) + f.size * 0.01
    k = _e(t, 0.6, 0.6)
    ry = y + cb + 48
    d.rectangle([W / 2 - w_ / 2 * k, ry, W / 2 + w_ / 2 * k, ry + 5], fill=_a(CREAM, min(1, k * 3)))
    sub = str(p.get("sub") or "").strip().upper()
    if sub:
        fs, sl = _fit(sub, "display", (72, 64, 56, 48), W * 0.8, 2, 0.04)
        for i, ln in enumerate(sl):
            ks = _e(t, 0.75 + 0.12 * i)
            _put(d, (W - _w(ln, fs, 0.04)) / 2, ry + 34 + i * fs.size * 1.1 + 22 * (1 - ks), ln, fs, _a(CREAM, ks), 0.04, 170)
    img.alpha_composite(lay)
    _bars(img, t, dur)
    return L.fade(img, _end(t, dur))


def kit_quote(t: float, dur: float, p: dict) -> Optional[Image.Image]:
    p = p or {}
    quote = str(p.get("quote") or "").strip().strip('"“”')
    if not quote:
        return None
    img = _ground(t, p)
    lay, d = _layer()
    f, ls = _fit(quote, "serif", (104, 92, 80, 70, 60), W * 0.74, 4)
    lh = f.size * 1.28
    who = str(p.get("speaker") or "").strip().upper()
    x0, y = W * 0.13, H / 2 - (len(ls) * lh + (80 if who else 0)) / 2
    km = _e(t, 0.1, 0.6)
    d.rectangle([x0 - 56, y + 14, x0 - 48, y + 14 + (len(ls) * lh - 20) * km], fill=_a(RED, km))
    n = len(quote.split())
    step, wi = min(0.30, max(0.07, max(dur, 3.0) * 0.55 / max(1, n))), 0
    for ln in ls:
        x = x0
        for w in ln.split():
            k = M.ramp(t, 0.35 + wi * step, 0.3)
            _put(d, x, y, w, f, _a(CREAM, 0.24 + 0.76 * k), 0, 150)
            x += _w(w + " ", f)
            wi += 1
        y += lh
    if who:
        _put(d, x0, y + 28, who, T.font("display", 58), _a(YELLOW, _e(t, 0.5 + n * step * 0.4)), 0.04, 150)
    img.alpha_composite(lay)
    _bars(img, t, dur)
    return L.fade(img, _end(t, dur))


def kit_kinetic(t: float, dur: float, p: dict) -> Optional[Image.Image]:
    p = p or {}
    words = [w for w in str(p.get("text") or "").upper().split() if w][:18]                 # direction.WHOLE_LINE_MAX: a line is never cut short
    if not words:
        return None
    key = {str(k).upper().strip(".,;:!?") for k in (p.get("key") or [])}
    img = _ground(t, p)
    f, ls = _fit(" ".join(words), "display", (230, 200, 176, 154, 134, 116, 104, 92), W * 0.84, 4 if len(words) > 10 else 3 if len(words) > 5 else 2, 0.01)
    lh = f.size * 1.14
    step = min(0.24, max(0.08, max(dur, 2.0) * 0.45 / len(words)))
    ct, cb = _cap(f)
    y, wi = H / 2 - ((len(ls) - 1) * lh + ct + cb) / 2, 0
    lay, d = _layer()
    space = _w(" ", f, 0.01)
    for ln in ls:
        ws = ln.split()
        x = (W - sum(_w(w, f, 0.01) for w in ws) - space * (len(ws) - 1)) / 2
        for w in ws:
            k = _e(t, 0.12 + wi * step, 0.34)
            ww = _w(w, f, 0.01)
            if k > 0:
                if w.strip(".,;:!?") in key:                              # the key word stands on a red block that opens under it
                    kb = _e(t, 0.2 + wi * step, 0.35)
                    d.rectangle([x - 18, y + ct - 17, x - 18 + (ww + 34) * kb, y + cb + 17], fill=RED)
                _put(d, x, y + 60 * (1 - k), w, f, _a((255, 255, 255, 255) if w.strip(".,;:!?") in key else CREAM, k * 1.4), 0.01, 0 if w in key else 150)
            x += ww + space
            wi += 1
        y += lh
    y += cb - lh + 26
    k = _e(t, 0.3 + len(words) * step, 0.6)
    d.rectangle([W / 2 - 210 * k, y + 28, W / 2 + 210 * k, y + 37], fill=_a(YELLOW, min(1, k * 3)))
    img.alpha_composite(lay)
    return L.fade(img, _end(t, dur))


# ------------------------------------------------------------------------------------------------ people and equipment
def _feather(w: int, h: int, left: bool) -> Image.Image:
    """Portrait edges that melt into the shot: the text side and the foot fade out."""
    def build() -> Image.Image:
        x = np.linspace(0, 1, w, dtype=np.float32)[None, :]
        y = np.linspace(0, 1, h, dtype=np.float32)[:, None]
        x = x if left else 1 - x
        a = np.clip(x / 0.42, 0, 1) * np.clip((1 - x) / 0.22, 0, 1) * np.clip((1 - y) / 0.26, 0, 1) * np.clip(y / 0.16, 0, 1)
        r = np.hypot((x - 0.54) / 0.56, (y - 0.50) / 0.62)          # a bright studio wall behind the head shows no box
        a = a * np.clip((1.12 - r) / 0.5, 0, 1)
        a = a * a * (3 - 2 * a)
        return Image.fromarray((a * 255).astype(np.uint8), "L")
    return _memo(("feather", w, h, left), build)


def lay_figure_hero(t: float, dur: float, p: dict) -> Optional[Image.Image]:
    p = p if isinstance(p, dict) else {}
    name = str(p.get("name") or "").strip()
    src = LY._photo(p.get("image"))
    if not name or src is None:                   # no portrait: the dossier card of layouts.py, enlarged
        out = LY.lay_figure_hero(t, dur, p)
        return out.resize((W, H), Image.LANCZOS) if out is not None else None
    right = str(p.get("side") or "right").lower() != "left"
    img, _ = _layer()
    img.alpha_composite(L.fade(_scrim("left" if right else "right", 236, 1.05), _e(t, 0, 0.4)))
    pw, ph = 860, 1000
    k = _e(t, 0.0, 0.7)
    ph_im = LY._cover(src, pw, ph, 1.0 + 0.06 * M.clamp01(t / max(dur, 0.1)), 0.5, 0.22).convert("RGBA")
    ph_im.putalpha(_feather(pw, ph, right))
    px = W - pw - 30 if right else 30
    glow = _memo("heroglow", lambda: Image.radial_gradient("L").resize((1100, 1100)).point(lambda v: int(max(0, 170 - v) * 0.62)))
    gl = Image.new("RGBA", glow.size, (96, 150, 220, 0))
    gl.putalpha(glow)
    _paste(img, gl, px - 120, -40, k)
    _paste(img, ph_im, px + (60 if right else -60) * (1 - k), H - ph + 30, k)
    tx, tw = (MX, W - pw - MX - 30) if right else (pw + 80, W - pw - 80 - MX)
    f, nl = _fit(name.upper(), "display", (208, 184, 160, 140, 120, 104), tw, 2, 0.01)
    role = str(p.get("role") or "").strip()
    fr = T.font("bold", 41)
    rl = _wrap(role, fr, tw, 0, 2) if role else []
    words = list(p.get("words") or str(p.get("statement") or "").split())
    fs = T.font("serif_regular", 50)
    rows: List[List[int]] = [[]]
    for i, w in enumerate(words):
        if rows[-1] and _w(" ".join(words[j] for j in rows[-1] + [i]), fs) > tw:
            rows.append([])
        rows[-1].append(i)
    rows = rows[:4] if words else []
    total = 66 + len(nl) * f.size * 0.98 + 44 + len(rl) * 54 + (len(rows) * 68 + 40 if rows else 0)
    y = max(MY, (H - total) / 2 - 10)
    chip = _chip(T.status_of(p) if p.get("status") else "attributed")
    kick = str(p.get("kicker") or "").strip().upper()
    x = tx
    lay, d = _layer()
    if kick:
        fk = T.font("bold", 24)
        kw = _w(kick, fk, 0.06) + 32
        kk = _e(t, 0.2)
        d.rectangle([x, y, x + kw * kk, y + 42], fill=RED)
        _put(d, x + 16, y + 6, kick, fk, _a((255, 255, 255, 255), kk), 0.06)
        x += kw + 14
    _paste(lay, chip, x, y, _e(t, 0.3))
    y += 66
    for i, ln in enumerate(nl):
        kn = _e(t, 0.25 + 0.14 * i, 0.55)
        row = Image.new("RGBA", (int(tw) + 60, int(f.size * 1.12)), (0, 0, 0, 0))
        _put(ImageDraw.Draw(row), 0, f.size * (1 - kn), ln, f, CREAM, 0.01, 170)
        _paste(lay, row, tx, y, min(1.0, kn * 2))
        y += f.size * 0.98
    _rule(d, tx, y + 16, 240, _e(t, 0.6, 0.6), RED, 8)
    y += 44
    for ln in rl:
        kr = _e(t, 0.7)
        _put(d, tx, y + 14 * (1 - kr), ln, fr, _a(DIM, kr), 0, 170)
        y += 54
    if rows:
        times = list(p.get("times") or [])
        if len(times) < len(words):
            t1 = max(1.8, dur - 1.2)
            times = [1.2 + (t1 - 1.2) * i / max(1, len(words)) for i in range(len(words))]
        y += 40
        _rule(d, tx, y + 8, 6, 1.0 if t > 1.0 else 0.0, YELLOW, int(len(rows) * 68 - 16))
        for r in rows:
            x = tx + 34
            for i in r:
                _put(d, x, y, words[i], fs, _a(CREAM, 0.22 + 0.78 * M.ramp(t, times[i], 0.25)) if t > 1.0 else _a(CREAM, 0), 0, 170)
                x += _w(words[i] + " ", fs)
            y += 68
    if p.get("credit"):
        fc = T.font("regular", 21)
        s = _wrap(str(p["credit"]), fc, 760, 0, 1)[0]
        _put(d, W - MX / 2 - _w(s, fc) if right else MX / 2, H - 48, s, fc, _a(DIM, _e(t, 0.6)), 0, 200)
    img.alpha_composite(lay)
    return L.fade(img, _end(t, dur))


def lay_speaker_quote(t: float, dur: float, p: dict) -> Optional[Image.Image]:
    p = p or {}
    name, quote = str(p.get("name") or "").strip(), str(p.get("quote") or "").strip().strip('"“”')
    if not name or not quote:
        return None
    img = _plate(t)
    ph = GL._load(p.get("portrait"))
    k = _e(t, 0.0, 0.6)
    tw = 1500
    if ph is not None:
        pw, ph_h, tw = 760, H, 1010
        pic = GL._cover(ph, pw, ph_h, 1.0 + 0.05 * M.clamp01(t / max(dur, 0.1)), 0.5, 0.3).convert("RGBA")
        edge = _memo(("edge", pw), lambda: Image.fromarray((np.clip(np.linspace(0, 1, pw, dtype=np.float32) / 0.42, 0, 1) ** 1.6 * 255)
                                                           .astype(np.uint8)[None, :].repeat(H, 0), "L"))
        pic.putalpha(edge)
        _paste(img, pic, W - pw + 70 * (1 - k), 0, k)
    lay, d = _layer()
    f, ls = _fit(quote, "serif", (88, 78, 70, 62, 54, 48), tw - 40, 6)
    lh = f.size * 1.26
    role = str(p.get("role") or "").strip()
    y = max(MY, H / 2 - (len(ls) * lh + 170) / 2)
    d.rectangle([MX, y + 12, MX + 8, y + 12 + (len(ls) * lh - 14) * k], fill=_a(RED, k))
    words = quote.split()
    wt = [float(v) for v in (p.get("words_t") or [])]
    if len(wt) != len(words):
        run = max(0.8, min(3.4, 0.24 * len(words)))
        wt = [0.45 + run * i / len(words) for i in range(len(words))]
    wi = 0
    for ln in ls:
        x = MX + 48
        for w in ln.split():
            if wi < len(wt):
                _put(d, x, y, w, f, _a(CREAM, 0.2 + 0.8 * M.ramp(t, wt[wi], 0.25)), 0, 150)
            x += _w(w + " ", f)
            wi += 1
        y += lh
    kn = _e(t, 0.35)
    fn, nl = _fit(name.upper(), "display", (92, 80, 68), tw - 40, 1, 0.02)
    _put(d, MX + 48 - 30 * (1 - kn), y + 26, nl[0], fn, _a(YELLOW, kn), 0.02, 150)
    if role:
        fr = T.font("bold", 34)
        _put(d, MX + 48, y + 26 + _cap(fn)[1] + 22, _wrap(role, fr, tw - 40, 0, 1)[0], fr, _a(DIM, _e(t, 0.55)), 0, 150)
    img.alpha_composite(lay)
    return L.fade(img, min(M.ramp(t, 0.0, 0.2), GL._out(t, dur)))


def lay_equipment_hero(t: float, dur: float, p: dict) -> Optional[Image.Image]:
    p = p if isinstance(p, dict) else {}
    st = LY._eq_state(p)
    src = LY._photo(p.get("image"))
    img, _ = _layer()
    img.alpha_composite(L.fade(_scrim("full", 130), _e(t, 0, 0.35)))
    rows = [r for r in st["specs"] if str(r.get("value") or "").strip()]
    if not rows and st["operator"]:
        rows = [{"label": "Country", "value": st["operator"]}]
    cw = 560
    pw, ph = W - 2 * MX - cw + 60, 760
    px, py = MX - 40, 128
    k = _e(t, 0.0, 0.55)
    if src is not None:
        pic = LY._cover(src, pw, ph, 1.0 + 0.07 * M.clamp01(t / max(dur, 0.1)), 0.5, 0.5).convert("RGBA")
    else:
        pic = _plate(t).crop((300, 160, 300 + pw, 160 + ph))
        sz = min(ph - 170, pw - 200)
        ic = _memo(("eqicon", st["icon"], sz), lambda: I.draw_icon(st["icon"], sz, (206, 216, 230, 255)))
        pic.alpha_composite(ic, ((pw - ic.width) // 2, (ph - ic.height) // 2 - 10))
    foot = _memo(("foot", pw), lambda: Image.linear_gradient("L").resize((pw, 260)).point(lambda v: int(v * 0.72)))
    dark = Image.new("RGBA", (pw, 260), (6, 9, 14, 0))
    dark.putalpha(foot)
    pic.alpha_composite(dark, (0, ph - 260))
    ks = M.ramp(t, 0.5, 0.9)
    if src is not None and 0 < ks < 1:                                    # one pass of light over the photo
        band = _memo("eqband", lambda: Image.new("L", (520, ph + 200), 0))
        glint = _memo("eqglint", lambda: (lambda b: (ImageDraw.Draw(b).polygon([(240, 0), (330, 0), (230, b.height), (140, b.height)], fill=70),
                                                     b.filter(ImageFilter.GaussianBlur(38)))[1])(band.copy()))
        g = Image.new("RGBA", glint.size, (255, 255, 255, 0))
        g.putalpha(glint)
        gx = int(-520 + ks * (pw + 560))
        x0 = max(0, gx)
        if x0 < pw:
            pic.alpha_composite(g.crop((x0 - gx, 100, min(520, pw - gx), 100 + ph)), (x0, 0))
    sh = _memo(("eqshadow", pw, ph), lambda: K._shadowed(Image.new("RGBA", (pw, ph), (0, 0, 0, 255)), 22, (0, 16), 170))
    dx = -60 * (1 - k)
    _paste(img, sh, px - (sh.width - pw) / 2 + dx, py - (sh.height - ph) / 2 + 8, k)
    _paste(img, pic, px + dx, py, k)
    lay, d = _layer()
    d.rectangle([px + dx, py, px + dx + pw, py + ph], outline=_a((214, 226, 242, 255), 0.35 * k), width=2)
    if src is None:
        _paste(lay, _chip("illustrative", "ILLUSTRATIVE SILHOUETTE"), px + 24, py + ph - 66, _e(t, 0.4))
    elif str(p.get("image_credit") or "").strip():
        fc = T.font("regular", 22)
        _put(d, px + 26, py + ph - 44, _wrap(str(p["image_credit"]), fc, pw - 60, 0, 1)[0], fc, _a(CREAM, 0.85 * _e(t, 0.5)), 0, 200)
    # the name stands across the photo's edge: the picture and its facts read as one card
    x = px + pw - 70
    bw = W - 60 - x
    line = " · ".join(s for s in (st["role"], st["operator"] if not any(r.get("value") == st["operator"] for r in rows) else "") if s)
    f, nl = _fit(st["name"].upper(), "display", (140, 122, 106, 92, 78, 66), bw - 92, 2, 0.01)
    fr = T.font("bold", 34)
    rl = _wrap(line, fr, bw - 92, 0, 3) if line else []
    bh = int(62 + 42 + len(nl) * f.size * 1.0 + 36 + len(rl) * 45 + 24 + len(rows) * 122 + 18)
    by = py + max(40, (ph - bh) / 2)
    kp = _e(t, 0.2, 0.5)
    _paste(img, _panel(bw, bh, RED, 238), x - 40 + 60 * (1 - kp), by - 40, kp)
    y = by + 40
    _put(d, x + 46, y, st["class_label"].upper(), T.font("bold", 26), _a(YELLOW, _e(t, 0.35)), 0.08)
    y += 46
    for i, ln in enumerate(nl):
        kn = _e(t, 0.35 + 0.12 * i)
        _put(d, x + 46 + 30 * (1 - kn), y, ln, f, _a(CREAM, kn), 0.01)
        y += f.size * 1.0
    y += 22
    for ln in rl:
        _put(d, x + 46, y, ln, fr, _a(DIM, _e(t, 0.6)))
        y += 45
    y += 24
    fl = T.font("bold", 25)
    for i, r in enumerate(rows):
        kr = _e(t, 0.8 + 0.22 * i, 0.4)
        lab, val = str(r.get("label", "")).upper(), str(r.get("value", ""))
        d.line([(x + 46, y), (x + 46 + (bw - 92) * kr, y)], fill=(130, 150, 176, 150), width=2)
        _put(d, x + 46, y + 16, lab, fl, _a(DIM, kr), 0.06)
        fv, vl = _fit(val, "display", (58, 50, 44, 38), bw - 92, 1)
        sv = LY._count_text(val, t, 0.8 + 0.22 * i, 0.7)[0]
        _put(d, x + 46, y + 54 - _cap(fv)[0] + 6, sv if _w(sv, fv) <= bw - 92 else vl[0], fv, _a(CREAM, kr))
        y += 122
    chip = _chip(st["status"])
    _paste(lay, chip, px + 24, py + 24, _e(t, 0.4))
    if p.get("source"):
        _source(d, f"Source: {p['source']}", _e(t, 0.7), py + ph + 26)
    img.alpha_composite(lay)
    return L.fade(img, _end(t, dur))


def lay_claim(t: float, dur: float, p: dict) -> Optional[Image.Image]:
    p = p if isinstance(p, dict) else {}
    claim = str(p.get("claim") or "").strip()
    if not claim:
        return None
    status = str(p.get("status") or "claimed").lower()
    status = status if status in K._STAMP_TXT else "claimed"
    conf = [str(x) for x in (p.get("confirmed") or []) if str(x).strip()][:3]
    clm = [str(x) for x in (p.get("claimed") or []) if str(x).strip()][:3]
    side = bool(conf or clm)
    cw = 1040 if side else 1360
    f, ls = _fit(claim, "serif", ((66, 60, 54, 48) if side else (80, 72, 64, 56)), cw - 128, 6)
    lh = int(f.size * 1.34)
    src, who = str(p.get("source") or "").strip(), str(p.get("claimant") or "Claim").upper()
    ch = 128 + len(ls) * lh + (100 if src else 56)
    cx, cy = MX if side else (W - cw) // 2, max(MY, (H - ch) // 2 - 10)
    img, _ = _layer()
    img.alpha_composite(L.fade(_scrim("full", 120), _e(t, 0, 0.35)))

    def paper() -> Image.Image:
        rng = np.random.RandomState(7)
        g = rng.normal(0, 3.2, (ch, cw)).astype(np.float32)
        a = np.clip(np.array(PAPER[:3], dtype=np.float32) + g[..., None], 0, 255).astype(np.uint8)
        im = Image.fromarray(a, "RGB").convert("RGBA")
        d_ = ImageDraw.Draw(im)
        d_.rectangle([0, 0, cw, 10], fill=RED)
        hf, hl_ = _fit(who, "display", (58, 50, 42), cw - 400, 1, 0.03)
        _put(d_, 64, 36, hl_[0], hf, INK, 0.03)
        if p.get("date"):
            df = T.font("bold", 26)
            s = str(p["date"]).upper()
            w_ = _w(s, df, 0.05)
            d_.rectangle([cw - 64 - w_ - 32, 38, cw - 64, 82], fill=INK)
            _put(d_, cw - 64 - w_ - 16, 44, s, df, PAPER, 0.05)
        d_.line([(64, 108), (cw - 64, 108)], fill=(176, 166, 146, 255), width=2)
        if src:
            sf = T.font("regular", 27)
            _put(d_, 64, ch - 66, _wrap(f"Source: {src}", sf, cw - 128, 0, 1)[0], sf, (92, 86, 76, 255))
        return im

    card = _memo(("claim", cw, ch, who, src, str(p.get("date"))), paper).copy()
    d = ImageDraw.Draw(card)
    words, hl = claim.split(), str(p.get("highlight") or "").strip().lower().split()
    norm = lambda w: w.strip(".,;:!?\"'“”").lower()                     # noqa: E731
    hit: set = set()
    for i in range(len(words) - len(hl) + 1 if hl else 0):
        if [norm(w) for w in words[i:i + len(hl)]] == [norm(w) for w in hl]:
            hit = set(range(i, i + len(hl)))
            break
    run = M.ease_in_out(M.ramp(t, 0.7, 0.9)) * sum(_w(words[i] + " ", f) for i in hit)
    y, wi = 134, 0
    for ln in ls:
        x = 64.0
        for w in ln.split():
            ww = _w(w + " ", f)
            if wi in hit and run > 0:
                d.rectangle([x - 5, y + f.size * 0.10, x - 5 + min(run, ww), y + f.size * 1.18], fill=(255, 214, 38, 255))
                run -= ww
            _put(d, x, y, w, f, INK)
            x += ww
            wi += 1
        y += lh
    k = _e(t, 0.0, 0.55)
    sh = _memo(("claimsh", cw, ch), lambda: K._shadowed(Image.new("RGBA", (cw, ch), (0, 0, 0, 255)), 24, (0, 18), 180))
    yy = cy + 60 * (1 - k) - 10 * M.clamp01(t / max(dur, 0.1))
    _paste(img, sh, cx - (sh.width - cw) / 2, yy - (sh.height - ch) / 2 + 9, k)
    _paste(img, card, cx, yy, k)
    if t > 0.95:                                                          # the stamp lands on the paper's corner
        ks = M.ramp(t, 0.95, 0.22)
        st = _memo(("claimstamp", status), lambda: K._rotated_cache("hdst" + status, K._stamp_element(K._STAMP_TXT[status], "", K._STAMP_COL[status], 92), -6.0))
        sc = 1.5 - 0.5 * M.ease_out(ks)
        el = st if sc <= 1.001 else st.resize((int(st.width * sc), int(st.height * sc)), Image.BILINEAR)
        _paste(img, el, cx + cw - 60 - el.width / 2 - (st.width / 2 - 90 if not side else 70), yy + ch - 14 - el.height / 2, ks)
    if side:
        x, w_ = cx + cw + 70, W - MX - cx - cw - 70
        fb, fh = T.font("bold", 34), T.font("display", 44)
        blocks = [(n_, [_wrap(s, fb, w_ - 80, 0, 3) for s in it], c_, s0) for n_, it, c_, s0 in
                  (("WHAT IS CONFIRMED", conf, (92, 190, 134, 255), 1.1), ("WHAT IS CLAIMED", clm, YELLOW, 1.5)) if it]
        hs = [96 + sum(len(b) * 45 + 16 for b in bl) + 14 for _, bl, _, _ in blocks]
        y = max(MY, (H - sum(hs) - 40 * (len(hs) - 1)) / 2 - 10)
        for (n_, bl, c_, s0), hh in zip(blocks, hs):
            kb = _e(t, s0, 0.45)
            if kb > 0:
                pn = _panel(int(w_), int(hh), c_).copy()
                pd = ImageDraw.Draw(pn)
                _put(pd, 80, 68, n_, fh, c_, 0.03)
                ty = 134
                for b in bl:
                    for ln in b:
                        _put(pd, 80, ty, ln, fb, CREAM)
                        ty += 45
                    ty += 16
                _paste(img, pn, x - 40 + 50 * (1 - kb), y - 40, kb)
            y += hh + 40
    return L.fade(img, _end(t, dur))


def kit_field(t: float, dur: float, p: dict) -> Optional[Image.Image]:
    """The text-free backing under a card with no footage: the same plate as the full-frame cards, entered at another place each time."""
    return _plate(t + 17.0 * (int((p or {}).get("seed") or 0) % 13))


def stat_compare(t: float, dur: float, p: dict) -> Optional[Image.Image]:
    """Two stated values: the versus screen; three or more: the bar chart. Same params as the 720p panel."""
    p = p if isinstance(p, dict) else {}
    unit = str(p.get("unit") or "").strip()
    tail = unit if unit == "%" else ""
    items = [dict(i, display=str(i.get("shown") or i.get("value")) + tail) for i in (p.get("items") or []) if isinstance(i, dict) and i.get("value") is not None]
    title = str(p.get("title") or "").strip()
    title = "" if title in ("%", unit) and unit == "%" else title
    if len(items) != 2:
        return kit_chart(t, dur, {"kind": "bars", "items": items, "title": title or unit})
    plain = {"first figure", "second figure"}
    la, lb = (("" if str(i.get("label") or "").lower() in plain else str(i.get("label") or "")) for i in items)
    return kit_versus(t, dur, {"a": items[0]["display"], "b": items[1]["display"], "a_label": la, "b_label": lb, "title": title or ("" if tail else unit)})


HD_CARDS: Dict[str, Callable[[float, float, dict], Optional[Image.Image]]] = {
    "stat_compare": stat_compare,
    "kit_field": kit_field,
    "kit_bignum": kit_bignum, "lay_stat_split": lay_stat_split, "kit_versus": kit_versus, "kit_counter": kit_counter, "kit_chart": kit_chart,
    "lay_timeline": lay_timeline, "kit_title": kit_title, "kit_datecard": kit_datecard, "kit_quote": kit_quote, "kit_kinetic": kit_kinetic,
    "lay_figure_hero": lay_figure_hero, "lay_speaker_quote": lay_speaker_quote, "lay_equipment_hero": lay_equipment_hero, "lay_claim": lay_claim}


_FAILED: set = set()


class Card:
    """A registry entry: called like every card it returns 1280 x 720; .native is the full-size drawing. When the full-size drawing fails,
    the card it replaces is drawn instead, so a card is never lost."""

    def __init__(self, kind: str, native: Callable, plain: Optional[Callable]):
        self.kind, self._native, self._plain = kind, native, plain

    def native(self, t: float, dur: float, p: dict) -> Optional[Image.Image]:
        try:
            return self._native(t, dur, p)
        except Exception as exc:
            if self._plain is None:
                raise
            if self.kind not in _FAILED:
                _FAILED.add(self.kind)
                logging.getLogger("cinematic_explainer.war.cards_hd").warning("%s could not be drawn at full size (%s: %s): its 720p card is used",
                                                                              self.kind, type(exc).__name__, exc)
            out = self._plain(t, dur, p)
            return out.resize((W, H), Image.LANCZOS) if out is not None else None

    def __call__(self, t: float, dur: float, p: dict) -> Optional[Image.Image]:
        out = self.native(t, dur, p)
        return out.resize((L.W, L.H), Image.BOX if W % L.W == 0 else Image.LANCZOS) if out is not None else None


def wrap(plain: Dict[str, Callable]) -> Dict[str, Card]:
    return {k: Card(k, fn, plain.get(k)) for k, fn in HD_CARDS.items()}
