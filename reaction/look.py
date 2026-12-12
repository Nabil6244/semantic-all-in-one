"""Reaction Compilation look: every graphic drawn with PIL as a transparent 1920x1080 layer.

Layers: the clip frame (rounded mask + border), word captions (numbers in yellow), the topic tag, the running money
counter, stat cards, verdict cards, chapter cards with a progress bar. Dense, bold text; no typewriter, no stamps.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1920, 1080
FONTS = Path(__file__).resolve().parents[1] / "assets" / "fonts"
YELLOW = (255, 210, 31, 255)
RED = (226, 35, 42, 255)
GREEN = (28, 190, 100, 255)
WHITE = (255, 255, 255, 255)
BLACK = (12, 12, 14, 255)
ACCENT = (43, 59, 217, 255)          # clip frame border
RADIUS = 28
_MONEYISH = re.compile(r"(\$|\d|percent|%|k\b)", re.I)


@lru_cache(maxsize=64)
def font(size: int, weight: str = "xb") -> ImageFont.FreeTypeFont:
    name = {"xb": "Outfit-ExtraBold.ttf", "b": "Outfit-Bold.ttf", "m": "DMSans-Medium.ttf"}[weight]
    try:
        return ImageFont.truetype(str(FONTS / name), size)
    except OSError:
        return ImageFont.truetype(str(FONTS / "Inter-Bold.ttf"), size)


def blank() -> Image.Image:
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


def _shadow(layer: Image.Image, box, radius=RADIUS, blur=18, alpha=150):
    sh = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle(box, radius, fill=(0, 0, 0, alpha))
    layer.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))


# ---------------------------------------------------------------- the clip frame
def fit_clip(w: int, h: int) -> Tuple[int, int, int, int]:
    """Where the clip sits: (x, y, w, h). Vertical clips fill the height, wide ones take 62% of the width."""
    w, h = max(w, 2), max(h, 2)
    if h >= w:
        fh = 1000
        fw = int(round(w * fh / h / 2) * 2)
    else:
        fw = 1180
        fh = int(round(h * fw / w / 2) * 2)
        if fh > 1000:
            fh = 1000
            fw = int(round(w * fh / h / 2) * 2)
    return (W - fw) // 2, (H - fh) // 2, fw, fh


def clip_mask(fw: int, fh: int) -> Image.Image:
    m = Image.new("L", (fw, fh), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, fw - 1, fh - 1), RADIUS, fill=255)
    return m


def clip_border(box: Tuple[int, int, int, int], color=ACCENT, width: int = 5) -> Image.Image:
    x, y, fw, fh = box
    im = blank()
    _shadow(im, (x - 6, y - 6, x + fw + 6, y + fh + 6), RADIUS + 6, 26, 170)
    hole = Image.new("L", im.size, 255)            # the shadow stays outside: the clip itself is never darkened
    ImageDraw.Draw(hole).rounded_rectangle((x, y, x + fw - 1, y + fh - 1), RADIUS, fill=0)
    a = im.getchannel("A")
    im.putalpha(Image.composite(a, Image.new("L", im.size, 0), hole))
    ImageDraw.Draw(im).rounded_rectangle((x - width, y - width, x + fw + width - 1, y + fh + width - 1),
                                         RADIUS + width, outline=color, width=width)
    return im


# ---------------------------------------------------------------- pieces drawn onto a layer
def draw_caption(im: Image.Image, words: List[str], y: int = 860, size: int = 64) -> None:
    """3-5 words, big and outlined; money / numbers in yellow."""
    d = ImageDraw.Draw(im)
    f = font(size)
    parts = [(w.upper(), YELLOW if _MONEYISH.search(w) else WHITE) for w in words]
    space = d.textlength(" ", font=f)
    total = sum(d.textlength(t, font=f) for t, _ in parts) + space * (len(parts) - 1)
    if total > W - 200:          # too wide: smaller
        return draw_caption(im, words, y, int(size * (W - 200) / total))
    x = (W - total) / 2
    for t, col in parts:
        d.text((x, y), t, font=f, fill=col, stroke_width=7, stroke_fill=BLACK)
        x += d.textlength(t, font=f) + space


def draw_tag(im: Image.Image, text: str, xy=(60, 60), bg=RED, fg=WHITE, size: int = 40) -> Tuple[int, int]:
    d = ImageDraw.Draw(im)
    f = font(size)
    tw = d.textlength(text.upper(), font=f)
    x, y = xy
    box = (x, y, x + tw + 40, y + size + 26)
    _shadow(im, box, 10, 10, 120)
    d.rounded_rectangle(box, 10, fill=bg)
    d.text((x + 20, y + 10), text.upper(), font=f, fill=fg)
    return box[2], box[3]


def draw_counter(im: Image.Image, label: str, value: int, flash: bool = False) -> None:
    """Top-right running tally: small label over a big red number."""
    d = ImageDraw.Draw(im)
    fl, fv = font(26, "b"), font(58)
    val = f"${value:,}"
    w = max(d.textlength(label.upper(), font=fl), d.textlength(val, font=fv)) + 48
    x1, y0 = W - 60, 52
    box = (x1 - w, y0, x1, y0 + 124)
    _shadow(im, box, 16, 14, 150)
    d.rounded_rectangle(box, 16, fill=(255, 255, 255, 245) if not flash else YELLOW)
    d.text((box[0] + 24, y0 + 14), label.upper(), font=fl, fill=(90, 90, 96, 255))
    d.text((box[0] + 24, y0 + 46), val, font=fv, fill=RED)


def draw_stat(im: Image.Image, value: str, caption: str, source: str = "", side: str = "left",
              scale: float = 1.0) -> None:
    """Big number card beside the clip (or centred when side='center')."""
    d = ImageDraw.Draw(im)
    fv, fc, fs = font(int(96 * scale)), font(int(34 * scale), "b"), font(int(24 * scale), "m")
    lines = _wrap(d, caption, fc, int(520 * scale))
    w = max([d.textlength(value, font=fv)] + [d.textlength(l, font=fc) for l in lines]) + 70 * scale
    h = 96 * scale + 40 * scale + len(lines) * 44 * scale + (40 * scale if source else 0) + 40 * scale
    x = {"left": 80, "right": W - 80 - w, "center": (W - w) / 2}[side]
    y = (H - h) / 2
    box = (x, y, x + w, y + h)
    _shadow(im, box, 22, 20, 170)
    d.rounded_rectangle(box, 22, fill=(255, 255, 255, 250))
    d.rounded_rectangle((x, y, x + 14 * scale, y + h), 7, fill=YELLOW)
    cx, cy = x + 40 * scale, y + 26 * scale
    d.text((cx, cy), value, font=fv, fill=BLACK)
    cy += 96 * scale + 22 * scale
    for l in lines:
        d.text((cx, cy), l, font=fc, fill=(40, 40, 44, 255))
        cy += 44 * scale
    if source:
        d.text((cx, cy + 8 * scale), source.upper(), font=fs, fill=(120, 120, 128, 255))


def draw_verdict(im: Image.Image, question: str, verdict: str, good: bool = False, pop: float = 1.0) -> None:
    d = ImageDraw.Draw(im)
    fq, fv = font(int(54 * pop)), font(int(190 * pop))
    col = GREEN if good else RED
    vw = d.textlength(verdict.upper(), font=fv)
    qw = d.textlength(question.upper(), font=fq)
    w = max(vw, qw) + 140
    h = 54 * pop + 190 * pop + 120
    x, y = (W - w) / 2, (H - h) / 2
    _shadow(im, (x, y, x + w, y + h), 30, 30, 190)
    d.rounded_rectangle((x, y, x + w, y + h), 30, fill=(255, 255, 255, 252))
    d.text(((W - qw) / 2, y + 36), question.upper(), font=fq, fill=(60, 60, 66, 255))
    d.text(((W - vw) / 2, y + 36 + 54 * pop + 6), verdict.upper(), font=fv, fill=col)


def draw_chapter(im: Image.Image, n: int, of: int, title: str) -> None:
    d = ImageDraw.Draw(im)
    fp, ft = font(40, "b"), font(110)
    lines = _wrap(d, title.upper(), ft, 1500)
    d.text(((W - d.textlength(f"PART {n}", font=fp)) / 2, 300), f"PART {n}", font=fp, fill=YELLOW,
           stroke_width=4, stroke_fill=BLACK)
    y = 370
    for l in lines:
        d.text(((W - d.textlength(l, font=ft)) / 2, y), l, font=ft, fill=WHITE, stroke_width=9, stroke_fill=BLACK)
        y += 124
    # progress: one bar per part, done parts filled
    seg, gap = 120, 16
    total = of * seg + (of - 1) * gap
    x = (W - total) / 2
    for i in range(of):
        d.rounded_rectangle((x, y + 40, x + seg, y + 58), 9, fill=YELLOW if i < n else (255, 255, 255, 110))
        x += seg + gap


def draw_progress(im: Image.Image, frac: float) -> None:
    """Thin bar along the bottom: how far through the video."""
    d = ImageDraw.Draw(im)
    d.rectangle((0, H - 8, W, H), fill=(255, 255, 255, 60))
    d.rectangle((0, H - 8, int(W * max(0.0, min(1.0, frac))), H), fill=YELLOW)


def _wrap(d, text, f, maxw) -> List[str]:
    out, cur = [], ""
    for w in str(text).split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= maxw or not cur:
            cur = t
        else:
            out.append(cur)
            cur = w
    if cur:
        out.append(cur)
    return out


def caption_groups(words: List[list], t0: float, t1: float, n: int = 4) -> List[Tuple[float, float, List[str]]]:
    """Words inside [t0, t1] in groups of up to n (split early at sentence ends), times relative to t0."""
    ws = [w for w in words if w[1] >= t0 - 0.05 and w[2] <= t1 + 0.3]
    out, cur = [], []
    for w in ws:
        cur.append(w)
        if len(cur) >= n or str(w[0]).endswith((".", "?", "!", ",")):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    groups = []
    for i, g in enumerate(out):
        a = max(0.0, g[0][1] - t0)
        b = (out[i + 1][0][1] - t0) if i + 1 < len(out) else min(t1 - t0, g[-1][2] - t0 + 0.4)
        if b - a > 2.2:
            b = a + max(0.6, g[-1][2] - g[0][1] + 0.3)
        groups.append((round(a, 2), round(max(a + 0.2, b), 2), [str(x[0]).strip(".,!?") for x in g]))
    return groups
