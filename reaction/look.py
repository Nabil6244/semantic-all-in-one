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
_MONEYISH = re.compile(r"(\$|£|€|\d|percent|%|k\b)", re.I)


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
def draw_caption(im: Image.Image, words: List[str], y: int = 860, size: int = 64, cx: float = W / 2) -> None:
    """3-5 words, big and outlined; money / numbers in yellow. cx: the middle of the clip it belongs to (kept on screen)."""
    d = ImageDraw.Draw(im)
    f = font(size)
    parts = [(w.upper(), YELLOW if _MONEYISH.search(w) else WHITE) for w in words]
    space = d.textlength(" ", font=f)
    total = sum(d.textlength(t, font=f) for t, _ in parts) + space * (len(parts) - 1)
    if total > W - 200:          # too wide: smaller
        return draw_caption(im, words, y, int(size * (W - 200) / total), cx)
    x = min(max(40, cx - total / 2), W - 40 - total)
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


def draw_counter(im: Image.Image, label: str, value: int, flash: bool = False,
                 currency: str = "$") -> None:
    """Top-right running tally: small label over a big red number."""
    d = ImageDraw.Draw(im)
    fl, fv = font(26, "b"), font(58)
    val = f"{currency}{value:,}"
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


def draw_verdict(im: Image.Image, question: str, verdict: str, good: bool = False, pop: float = 1.0,
                 area=None) -> None:
    """The verdict card: centred on the frame, or inside area=(x0, x1) beside the host when he is talking, never on his face."""
    d = ImageDraw.Draw(im)
    col = GREEN if good else RED
    x0, x1 = area if area else (0, W)
    fit = 1.0
    for _ in range(2):
        fq, fv = font(int(54 * pop * fit)), font(int(190 * pop * fit))
        vw = d.textlength(verdict.upper(), font=fv)
        qw = d.textlength(question.upper(), font=fq)
        w = max(vw, qw) + 140 * fit
        room = (x1 - x0) - 80
        if w <= room:
            break
        fit *= room / w
    h = (54 + 190) * pop * fit + 120 * fit
    cx = (x0 + x1) / 2
    x, y = cx - w / 2, (H - h) / 2
    _shadow(im, (x, y, x + w, y + h), 30, 30, 190)
    d.rounded_rectangle((x, y, x + w, y + h), 30, fill=(255, 255, 255, 252))
    d.text((cx - qw / 2, y + 36 * fit), question.upper(), font=fq, fill=(60, 60, 66, 255))
    d.text((cx - vw / 2, y + (36 + 54 * pop + 6) * fit), verdict.upper(), font=fv, fill=col)


def draw_part(im: Image.Image, n: int, of: int, title: str) -> int:
    """Which part of the video starts here: a small label top-left over the moving picture. Returns its lower edge."""
    d = ImageDraw.Draw(im)
    text, size = title.upper(), 36
    while size > 22 and d.textlength(text, font=font(size)) > 520:
        size -= 2
    fp, ft = font(26, "b"), font(size)
    w = max(d.textlength(text, font=ft), d.textlength(f"PART {n} OF {of}", font=fp)) + 44
    box = (60, 60, 60 + w, 60 + 64 + size)
    _shadow(im, box, 10, 10, 120)
    d.rounded_rectangle(box, 10, fill=(16, 16, 20, 235))
    d.rectangle((60, 70, 66, box[3] - 10), fill=YELLOW)
    d.text((82, 70), f"PART {n} OF {of}", font=fp, fill=YELLOW)
    d.text((82, 104), text, font=ft, fill=WHITE)
    return int(box[3])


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


# ---------------------------------------------------------------- engagement layer (who / compare / fact / prompts)
def draw_who(im: Image.Image, text: str, y: int = 60, width: int = 560) -> Tuple[int, int]:
    """Who this person is, in a few words ("59 · CAN'T RETIRE"): yellow label top-left, black text. Never wider than `width`:
    a long one goes on two lines, then gets smaller."""
    d, text, width = ImageDraw.Draw(im), text.upper(), max(width, 280)
    wide = lambda t, s: d.textlength(t, font=font(s)) + 40
    lines, size, ws = [text], 36, text.split()
    if wide(text, size) > width and len(ws) > 1:
        k = min(range(1, len(ws)), key=lambda k: max(wide(" ".join(ws[:k]), size), wide(" ".join(ws[k:]), size)))
        lines = [" ".join(ws[:k]), " ".join(ws[k:])]
    while size > 16 and max(wide(t, size) for t in lines) > width:
        size -= 2
    box = (60, y, 60 + max(wide(t, size) for t in lines), y + len(lines) * (size + 8) + 18)
    _shadow(im, box, 10, 10, 120)
    d.rounded_rectangle(box, 10, fill=YELLOW)
    for k, t in enumerate(lines):
        d.text((80, y + 10 + k * (size + 8)), t, font=font(size), fill=BLACK)
    return int(box[2]), int(box[3])


def draw_credit(im: Image.Image, text: str) -> None:
    """Whose clip this is: small, bottom left, for as long as the clip plays."""
    d = ImageDraw.Draw(im)
    d.text((60, H - 74), text, font=font(30, "b"), fill=(255, 255, 255, 225), stroke_width=3, stroke_fill=BLACK)


def draw_compare(im: Image.Image, label: str, a_label: str, a: str, b_label: str, b: str, delta: str = "",
                 scale: float = 1.0, side: str = "right") -> None:
    """Before -> after money card on the right of the clip: old value grey and struck, new value big red, the jump."""
    d = ImageDraw.Draw(im)
    s = scale
    fl, fs, fa, fb, fd = font(int(30 * s), "b"), font(int(26 * s), "b"), font(int(64 * s)), font(int(92 * s)), font(int(40 * s))
    w = int(430 * s)
    h = int((36 + 34 + 70 + 22 + 34 + 96 + (64 if delta else 0) + 40) * s)
    x, y = (80 if side == "left" else W - 80 - w), (H - h) / 2
    _shadow(im, (x, y, x + w, y + h), 22, 20, 170)
    d.rounded_rectangle((x, y, x + w, y + h), 22, fill=(255, 255, 255, 250))
    d.rounded_rectangle((x, y, x + w, y + 14 * s), 7, fill=RED)
    cx, cy = x + 34 * s, y + 30 * s
    d.text((cx, cy), label.upper(), font=fl, fill=BLACK)
    cy += 46 * s
    d.text((cx, cy), a_label.upper(), font=fs, fill=(120, 120, 128, 255))
    cy += 30 * s
    d.text((cx, cy), a, font=fa, fill=(120, 120, 128, 255))
    aw = d.textlength(a, font=fa)
    d.line((cx - 4, cy + 40 * s, cx + aw + 4, cy + 40 * s), fill=RED, width=max(4, int(6 * s)))
    cy += 84 * s
    d.text((cx, cy), b_label.upper(), font=fs, fill=RED)
    cy += 30 * s
    d.text((cx, cy), b, font=fb, fill=RED)
    if delta:
        cy += 104 * s
        tw = d.textlength(delta, font=fd)
        d.rounded_rectangle((cx, cy, cx + tw + 30 * s, cy + 56 * s), 12, fill=RED)
        d.text((cx + 15 * s, cy + 6 * s), delta, font=fd, fill=WHITE)


def draw_fact(im: Image.Image, text: str, source: str = "", side: str = "left", scale: float = 1.0, badge: str = "FACT CHECK") -> None:
    """'FACT CHECK' context box beside the clip: the narrator's fact while the person keeps talking."""
    d = ImageDraw.Draw(im)
    s = scale
    fh, ft, fs = font(int(30 * s)), font(int(36 * s), "b"), font(int(23 * s), "m")
    lines = _wrap(d, text, ft, int(420 * s))
    w = int(500 * s)
    h = int((26 + 50 + 30) * s + len(lines) * 46 * s + (40 * s if source else 0))
    x = 80 if side == "left" else W - 80 - w
    y = (H - h) / 2
    _shadow(im, (x, y, x + w, y + h), 22, 20, 170)
    d.rounded_rectangle((x, y, x + w, y + h), 22, fill=(20, 22, 30, 240))
    hw = d.textlength(badge, font=fh) + 36 * s
    d.rounded_rectangle((x + 30 * s, y + 26 * s, x + 30 * s + hw, y + 70 * s), 10, fill=YELLOW)
    d.text((x + 48 * s, y + 31 * s), badge, font=fh, fill=BLACK)
    cy = y + 90 * s
    for l in lines:
        d.text((x + 34 * s, cy), l, font=ft, fill=WHITE)
        cy += 46 * s
    if source:
        d.text((x + 34 * s, cy + 6 * s), source.upper(), font=fs, fill=(170, 170, 180, 255))


def draw_prompt(im: Image.Image, text: str, y: int = 900, bg=YELLOW, fg=BLACK, size: int = 46) -> None:
    """Centred pill along the bottom ("COMMENT BELOW: FAIR OR UNFAIR?")."""
    d = ImageDraw.Draw(im)
    f = font(size)
    t = text.upper()
    tw = d.textlength(t, font=f)
    box = ((W - tw) / 2 - 34, y, (W + tw) / 2 + 34, y + size + 34)
    _shadow(im, box, 40, 14, 150)
    d.rounded_rectangle(box, (size + 34) // 2, fill=bg)
    d.text(((W - tw) / 2, y + 14), t, font=f, fill=fg)


def draw_subscribe(im: Image.Image, pop: float = 1.0) -> None:
    """Bottom-right subscribe nudge: red button + bell line."""
    d = ImageDraw.Draw(im)
    f, fs = font(int(44 * pop)), font(int(26 * pop), "b")
    t = "SUBSCRIBE"
    tw = d.textlength(t, font=f)
    x1, y1 = W - 70, H - 190
    box = (x1 - tw - 70, y1 - 80 * pop, x1, y1)
    _shadow(im, box, 14, 14, 160)
    d.rounded_rectangle(box, 14, fill=RED)
    d.text((box[0] + 35, box[1] + 12 * pop), t, font=f, fill=WHITE)
    sub = "NEW STORIES EVERY DAY"
    d.text((x1 - d.textlength(sub, font=fs), y1 + 10), sub, font=fs, fill=WHITE, stroke_width=4, stroke_fill=BLACK)
