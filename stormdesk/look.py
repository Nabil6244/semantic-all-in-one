"""Storm Desk look: our own breaking-news design system (navy + amber), drawn with PIL at 1920x1080.

Two kinds of drawing:
  HUD (transparent, over everything): logo bug, place pin + clock, lower third (headline + sub-line), credit line, ticker.
  Cards (full screen, over a blurred + dimmed plate of the event): number count-up, quote, timeline, alert, article page,
  photo frame, opener sting.
Every function takes (t, d, params) with t the time inside the piece and d its length, and returns an RGBA image.
Motion is short eased slides and fades (0.3-0.5 s); no typewriter, stamp, sweep or underline effects (owner's taste rules).
"""

from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1920, 1080
ROOT = Path(__file__).resolve().parent
FONTS = ROOT.parent / "assets" / "fonts"

BRAND = {"name": "STORMLINE", "tag": "24", "short": "SL"}
try:
    BRAND.update(json.loads((ROOT / "brand.json").read_text()))
except (OSError, ValueError):
    pass

NAVY = (9, 22, 40)
PANEL = (14, 36, 64)
PANEL2 = (22, 52, 90)
AMBER = (255, 176, 0)
RED = (229, 53, 43)
WHITE = (255, 255, 255)
MUTED = (170, 190, 215)
ALERT = {"warning": (229, 53, 43), "watch": (255, 176, 0), "advisory": (90, 160, 255), "emergency": (190, 30, 120)}


@lru_cache(maxsize=64)
def font(kind: str, size: int):
    files = {"heavy": ["Outfit-ExtraBold.ttf", "Manrope-ExtraBold.ttf"], "bold": ["PlusJakartaSans-ExtraBold.ttf", "Inter-Bold.ttf"],
             "semi": ["Inter-SemiBold.ttf"], "regular": ["Inter-Regular.ttf"], "mono": ["SpaceGrotesk-Bold.ttf", "Inter-Bold.ttf"]}[kind]
    for f in files:
        try:
            return ImageFont.truetype(str(FONTS / f), size)
        except OSError:
            continue
    return ImageFont.load_default()


def ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def inout(t: float, d: float, a: float = 0.4, b: float = 0.35) -> float:
    """0..1 visibility: eased in over `a` s, out over the last `b` s."""
    return min(ease(t / a) if a > 0 else 1.0, ease((d - t) / b) if b > 0 else 1.0)


def blank() -> Image.Image:
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


def text_w(f, s: str) -> int:
    return int(f.getlength(s))


def fade(img: Image.Image, a: float) -> Image.Image:
    if a >= 0.999:
        return img
    r, g, b, al = img.split()
    return Image.merge("RGBA", (r, g, b, al.point(lambda v: int(v * max(0.0, a)))))


def shadow(img: Image.Image, radius: int = 14, strength: int = 140) -> Image.Image:
    al = img.split()[3].filter(ImageFilter.GaussianBlur(radius)).point(lambda v: min(255, v * strength // 255))
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sh.putalpha(al)
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    out.alpha_composite(sh, (0, 8))
    out.alpha_composite(img)
    return out


def wrap(f, words: Sequence[str], width: int) -> List[str]:
    lines, cur = [], ""
    for w in words:
        nxt = (cur + " " + w).strip()
        if cur and text_w(f, nxt) > width:
            lines.append(cur)
            cur = w
        else:
            cur = nxt
    if cur:
        lines.append(cur)
    return lines


def fit(kind: str, text: str, width: int, start: int, low: int = 28):
    s = start
    while s > low and text_w(font(kind, s), text) > width:
        s -= 2
    return font(kind, s)


# ============================================================================================================ HUD pieces
def logo(size: int = 64) -> Image.Image:
    """Our bug: amber rounded square with the short name, wordmark beside it."""
    f1, f2 = font("heavy", int(size * 0.46)), font("heavy", int(size * 0.42))
    name = BRAND["name"]
    wm = text_w(f2, name) + text_w(f2, " " + BRAND["tag"])
    img = Image.new("RGBA", (size + 16 + wm + 8, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, size, size), radius=size // 5, fill=AMBER)
    sw = text_w(f1, BRAND["short"])
    d.text(((size - sw) // 2, size * 0.22), BRAND["short"], font=f1, fill=NAVY)
    x = size + 16
    d.text((x, size * 0.24), name, font=f2, fill=WHITE, stroke_width=0)
    d.text((x + text_w(f2, name + " "), size * 0.24), BRAND["tag"], font=f2, fill=AMBER)
    return img


@lru_cache(maxsize=4)
def _logo_cached(size: int) -> Image.Image:
    return shadow(logo(size), 10, 120)


def bug(img: Image.Image, t: float, live: bool = True) -> None:
    lg = _logo_cached(56)
    img.alpha_composite(lg, (56, 44))
    if live:
        d = ImageDraw.Draw(img)
        x = 56 + lg.width + 14
        pulse = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(t * 4.0))
        d.rounded_rectangle((x, 56, x + 92, 92), radius=8, fill=(*RED, 235))
        d.ellipse((x + 12, 67, x + 26, 81), fill=(255, 255, 255, int(255 * pulse)))
        d.text((x + 34, 60), "LIVE", font=font("heavy", 24), fill=WHITE)


def pin(t: float, d: float, p: Dict) -> Image.Image:
    """Place pin under the bug: amber pin, place name, optional clock line."""
    img = blank()
    a = inout(t, d, 0.45, 0.35)
    if a <= 0:
        return img
    place, sub = p.get("place", ""), p.get("sub", "")
    f1, f2 = font("bold", 34), font("semi", 22)
    w = max(text_w(f1, place), text_w(f2, sub)) + 110
    x0 = 56 - int((1 - a) * 60)
    y0 = 124
    card = Image.new("RGBA", (w, 96 if sub else 64), (0, 0, 0, 0))
    cd = ImageDraw.Draw(card)
    cd.rounded_rectangle((0, 0, w, card.height), radius=12, fill=(*NAVY, 225))
    cd.rectangle((0, 0, 6, card.height), fill=AMBER)
    # pin glyph
    cx, cy = 42, 32
    cd.ellipse((cx - 15, cy - 17, cx + 15, cy + 13), fill=AMBER)
    cd.polygon([(cx - 12, cy + 2), (cx + 12, cy + 2), (cx, cy + 24)], fill=AMBER)
    cd.ellipse((cx - 6, cy - 8, cx + 6, cy + 4), fill=NAVY)
    cd.text((72, 12), place, font=f1, fill=WHITE)
    if sub:
        cd.text((72, 56), sub, font=f2, fill=MUTED)
    img.alpha_composite(fade(shadow(card, 10, 110), a), (x0, y0))
    return img


def lower_third(t: float, d: float, p: Dict) -> Image.Image:
    """Headline bar: amber kicker chip (BREAKING / UPDATE), big headline, navy sub-line strip."""
    img = blank()
    a = inout(t, d, 0.5, 0.35)
    if a <= 0:
        return img
    kicker, head, sub = p.get("kicker", "BREAKING"), p.get("headline", "").upper(), p.get("sub", "")
    maxw = 1480
    fh = fit("heavy", head, maxw - 60, 66, 40)
    hw = min(maxw, text_w(fh, head) + 60)
    x0, y0 = 120, 820
    slide = int((1 - ease(t / 0.5)) * 80) if t < 0.5 else 0
    layer = blank()
    ld = ImageDraw.Draw(layer)
    fk = font("heavy", 26)
    kw = text_w(fk, kicker) + 44
    ld.rounded_rectangle((x0, y0 - 46, x0 + kw, y0 + 2), radius=8, fill=AMBER)
    ld.text((x0 + 22, y0 - 41), kicker, font=fk, fill=NAVY)
    ld.rectangle((x0, y0, x0 + hw, y0 + 96), fill=(*WHITE, 250))
    ld.rectangle((x0, y0, x0 + 10, y0 + 96), fill=AMBER)
    ld.text((x0 + 34, y0 + (96 - fh.size) // 2 - 6), head, font=fh, fill=NAVY)
    if sub:
        fs = fit("semi", sub, hw - 50, 30, 22)
        sw = min(hw, text_w(fs, sub) + 60)
        ld.rectangle((x0, y0 + 96, x0 + sw, y0 + 146), fill=(*NAVY, 240))
        ld.text((x0 + 34, y0 + 105), sub, font=fs, fill=WHITE)
    layer = shadow(layer, 16, 130)
    img.alpha_composite(fade(layer, a), (-slide, 0))
    return img


def credit(t: float, d: float, p: Dict) -> Image.Image:
    img = blank()
    txt = p.get("text", "")
    if not txt:
        return img
    a = inout(t, d, 0.3, 0.25)
    f = font("semi", 22)
    w = text_w(f, txt) + 28
    layer = blank()
    ld = ImageDraw.Draw(layer)
    y = p.get("y", 742)
    ld.rounded_rectangle((W - 60 - w, y, W - 60, y + 38), radius=8, fill=(0, 0, 0, 150))
    ld.text((W - 60 - w + 14, y + 6), txt, font=f, fill=(235, 240, 248))
    img.alpha_composite(fade(layer, a))
    return img


def ticker(t: float, items: Sequence[str], speed: float = 130.0) -> Image.Image:
    """Bottom crawl of the day's real headlines (from the articles)."""
    img = blank()
    d = ImageDraw.Draw(img)
    y = H - 54
    d.rectangle((0, y, W, H), fill=(*NAVY, 245))
    f = font("semi", 26)
    lab = font("heavy", 24)
    seq = "     •     ".join(i.upper() for i in items) + "     •     "
    sw = max(1, text_w(f, seq))
    off = -((t * speed) % sw)
    x = 230 + off
    while x < W:
        d.text((x, y + 12), seq, font=f, fill=WHITE)
        x += sw
    d.rectangle((0, y, 220, H), fill=AMBER)
    d.text((22, y + 13), "LATEST", font=lab, fill=NAVY)
    d.polygon([(220, y), (244, y), (220, H)], fill=AMBER)
    return img


# ============================================================================================================ plates
def plate(bg: Optional[Image.Image], dim: float = 0.62, blur: int = 22) -> Image.Image:
    """Full-screen backdrop for cards: the event's own frame, blurred, darkened, navy-tinted."""
    base = Image.new("RGBA", (W, H), (*NAVY, 255))
    if bg is not None:
        b = cover(bg.convert("RGB"), W, H).filter(ImageFilter.GaussianBlur(blur)).convert("RGBA")
        base = Image.blend(base, b, 1 - dim)
    vg = Image.new("L", (W, H), 0)
    ImageDraw.Draw(vg).ellipse((-W * 0.25, -H * 0.35, W * 1.25, H * 1.35), fill=255)
    vg = vg.filter(ImageFilter.GaussianBlur(160))
    dark = Image.new("RGBA", (W, H), (4, 10, 20, 255))
    return Image.composite(base, dark, vg)


def cover(im: Image.Image, w: int, h: int) -> Image.Image:
    s = max(w / im.width, h / im.height)
    r = im.resize((max(w, round(im.width * s)), max(h, round(im.height * s))), Image.LANCZOS)
    l, t = (r.width - w) // 2, (r.height - h) // 2
    return r.crop((l, t, l + w, t + h))


def contain(im: Image.Image, w: int, h: int) -> Image.Image:
    s = min(w / im.width, h / im.height)
    return im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)


def kicker_line(d: ImageDraw.ImageDraw, x: int, y: int, label: str, color=AMBER) -> None:
    f = font("heavy", 28)
    d.rectangle((x, y + 6, x + 8, y + 34), fill=color)
    d.text((x + 22, y + 2), label.upper(), font=f, fill=color)


# ============================================================================================================ cards
def number_card(t: float, d: float, p: Dict, bg: Optional[Image.Image] = None) -> Image.Image:
    """Big count-up number + unit + label line (e.g. 59,000 / CUSTOMERS / without power in Maine)."""
    img = plate(bg)
    dr = ImageDraw.Draw(img)
    a = inout(t, d, 0.45, 0.3)
    try:
        v = float(p["value"])
    except (KeyError, TypeError, ValueError):     # a card with no clean number: pull one from its words, else 0
        import re as _re
        mm = _re.search(r"\d[\d,]*\.?\d*", " ".join(str(x) for x in p.values()))
        v = float(mm.group().replace(",", "").rstrip(".")) if mm else 0.0
    k = ease(min(1.0, t / max(0.8, min(1.6, d * 0.45))))
    cur = v * k
    dec = int(p.get("decimals", 0 if v >= 100 or float(v).is_integer() else 1))
    num = f"{cur:,.{dec}f}"
    pre, unit = p.get("prefix", ""), p.get("unit", "")
    fN = font("heavy", 230)
    fU = font("heavy", 88)
    s = pre + num
    tw = text_w(fN, pre + f"{v:,.{dec}f}") + (text_w(fU, " " + unit) if unit else 0)
    x = (W - tw) // 2
    y = 300 + int((1 - a) * 40)
    kicker_line(dr, x, y - 70, p.get("kicker", "BY THE NUMBERS"))
    layer = blank()
    ld = ImageDraw.Draw(layer)
    ld.text((x, y), s, font=fN, fill=WHITE)
    if unit:
        ld.text((x + text_w(fN, pre + f"{v:,.{dec}f}") + 20, y + 120), unit, font=fU, fill=AMBER)
    lab = p.get("label", "")
    fl = fit("bold", lab, 1500, 54, 32)
    ld.text(((W - text_w(fl, lab)) // 2, y + 290), lab, font=fl, fill=(225, 234, 245))
    # amber progress line under the label, grows with the count
    lw = int(560 * k)
    ld.rounded_rectangle(((W - 560) // 2, y + 380, (W - 560) // 2 + lw, y + 388), radius=4, fill=AMBER)
    img.alpha_composite(fade(shadow(layer, 18, 150), a))
    return img


def quote_card(t: float, d: float, p: Dict, bg: Optional[Image.Image] = None) -> Image.Image:
    """An official's words: big quote mark, the line (words light up in time), name + title strip."""
    img = plate(bg, 0.62)
    a = inout(t, d, 0.45, 0.3)
    layer = blank()
    ld = ImageDraw.Draw(layer)
    q = p["quote"].strip().strip('"“”')
    fq = font("bold", 60 if len(q) < 110 else 50)
    lines = wrap(fq, q.split(), 1400)
    y0 = (H - len(lines) * int(fq.size * 1.28) - 150) // 2
    ld.text((210, y0 - 150), "“", font=font("heavy", 260), fill=AMBER)
    words_total = sum(len(l.split()) for l in lines)
    lit = int(words_total * ease(t / max(1.0, d * 0.75)) + 0.999)
    n = 0
    for i, line in enumerate(lines):
        x = 260
        for w in line.split():
            col = WHITE if n < lit else (120, 140, 168)
            ld.text((x, y0 + i * int(fq.size * 1.28)), w, font=fq, fill=col)
            x += text_w(fq, w + " ")
            n += 1
    yb = y0 + len(lines) * int(fq.size * 1.28) + 40
    who, role = p.get("who", ""), p.get("role", "")
    fw, fr = font("heavy", 40), font("semi", 28)
    ww = max(text_w(fw, who), text_w(fr, role)) + 60
    ld.rectangle((260, yb, 268, yb + 96), fill=AMBER)
    ld.text((290, yb + 4), who.upper(), font=fw, fill=WHITE)
    ld.text((290, yb + 56), role, font=fr, fill=MUTED)
    img.alpha_composite(fade(shadow(layer, 16, 140), a), (0, int((1 - a) * 30)))
    return img


def timeline_card(t: float, d: float, p: Dict, bg: Optional[Image.Image] = None) -> Image.Image:
    """What happened, in order: time chips on a vertical rail, each line slides in on its turn."""
    img = plate(bg, 0.6)
    layer = blank()
    ld = ImageDraw.Draw(layer)
    a = inout(t, d, 0.4, 0.3)
    items = p["items"][:5]
    kicker_line(ld, 240, 150, p.get("title", "HOW IT UNFOLDED"))
    step = (d * 0.8) / max(1, len(items))
    rail_x, y = 420, 250
    gap = min(150, 640 // max(1, len(items)))
    ld.rectangle((rail_x - 3, y + 20, rail_x + 3, y + 20 + gap * (len(items) - 1)), fill=(60, 90, 130))
    ft, fx = font("mono", 34), font("bold", 40)
    for i, (when, what) in enumerate(items):
        k = ease((t - 0.3 - i * step) / 0.45)
        if k <= 0:
            continue
        yy = y + i * gap
        al = int(255 * k)
        ld.ellipse((rail_x - 16, yy + 6, rail_x + 16, yy + 38), fill=(*AMBER, al))
        tw = text_w(ft, when)
        ld.text((rail_x - 40 - tw, yy + 2), when, font=ft, fill=(*AMBER, al))
        lines = wrap(fx, what.split(), 1100)[:2]
        for j, ln in enumerate(lines):
            ld.text((rail_x + 50 + int((1 - k) * 40), yy + j * 48), ln, font=fx, fill=(255, 255, 255, al))
    img.alpha_composite(fade(shadow(layer, 14, 130), a))
    return img


def alert_card(t: float, d: float, p: Dict, bg: Optional[Image.Image] = None) -> Image.Image:
    """Official alert in its level's colour: level chip, alert name, area, until-time, issuer."""
    img = plate(bg, 0.6)
    a = inout(t, d, 0.4, 0.3)
    col = ALERT.get(p.get("level", "warning"), RED)
    layer = blank()
    ld = ImageDraw.Draw(layer)
    x0, y0, x1, y1 = 300, 250, W - 300, 830
    ld.rounded_rectangle((x0, y0, x1, y1), radius=26, fill=(*NAVY, 240), outline=(*col, 255), width=6)
    ld.rounded_rectangle((x0, y0, x1, y0 + 120), radius=26, fill=col)
    ld.rectangle((x0, y0 + 90, x1, y0 + 120), fill=col)
    pulse = 0.6 + 0.4 * (0.5 + 0.5 * math.sin(t * 5))
    ld.polygon([(x0 + 70, y0 + 92), (x0 + 110, y0 + 24), (x0 + 150, y0 + 92)], fill=(255, 255, 255, int(255 * pulse)))
    ld.text((x0 + 104, y0 + 40), "!", font=font("heavy", 46), fill=col)
    ld.text((x0 + 180, y0 + 28), p.get("name", "WARNING").upper(), font=fit("heavy", p.get("name", "").upper(), x1 - x0 - 220, 64, 36), fill=WHITE)
    fa = font("bold", 50)
    yy = y0 + 170
    for ln in wrap(fa, p.get("area", "").split(), x1 - x0 - 140)[:3]:
        ld.text((x0 + 70, yy), ln, font=fa, fill=WHITE)
        yy += 64
    fu = font("mono", 40)
    if p.get("until"):
        ld.text((x0 + 70, yy + 30), "UNTIL " + p["until"].upper(), font=fu, fill=col)
    if p.get("issuer"):
        ld.text((x0 + 70, y1 - 70), p["issuer"], font=font("semi", 28), fill=MUTED)
    sc = 0.94 + 0.06 * a
    layer = shadow(layer, 20, 150)
    if sc < 0.999:
        lw, lh = int(W * sc), int(H * sc)
        small = layer.resize((lw, lh), Image.BICUBIC)
        layer = blank()
        layer.alpha_composite(small, ((W - lw) // 2, (H - lh) // 2))
    img.alpha_composite(fade(layer, a))
    return img


def article_card(t: float, d: float, p: Dict, shot: Image.Image, bg: Optional[Image.Image] = None) -> Image.Image:
    """A real article page: tilted slightly, slow push in, the key line marked in amber, outlet + date chip."""
    img = plate(bg, 0.7)
    a = inout(t, d, 0.45, 0.3)
    box = p.get("crop")                       # (l, t, r, b) in screenshot pixels: headline + key paragraph
    page = shot.convert("RGB")
    if box:
        page = page.crop(tuple(int(v) for v in box))
    hl = p.get("highlight")                   # list of (l, t, r, b) in the cropped page's pixels
    page = page.convert("RGBA")
    if hl:
        k = ease((t - 0.8) / 0.6)
        if k > 0:
            ov = Image.new("RGBA", page.size, (0, 0, 0, 0))
            od = ImageDraw.Draw(ov)
            for (l, tt, r, b) in hl:
                od.rectangle((l - 6, tt - 4, l - 6 + (r - l + 12) * k, b + 4), fill=(255, 196, 0, 105))
            page = Image.alpha_composite(page, ov)
    zoom = 1.0 + 0.06 * (t / max(d, 0.1))
    pw = int(1240 * zoom)
    pg = contain(page, pw, int(860 * zoom))
    frame = Image.new("RGBA", (pg.width + 16, pg.height + 16), (255, 255, 255, 255))
    frame.paste(pg, (8, 8))
    frame = frame.rotate(-2.2 + 1.2 * (t / max(d, 0.1)), resample=Image.BICUBIC, expand=True)
    fx = (W - frame.width) // 2 + 120
    fy = (H - frame.height) // 2 + int((1 - a) * 60)
    layer = blank()
    layer.alpha_composite(frame, (fx, fy))
    layer = shadow(layer, 26, 170)
    ld = ImageDraw.Draw(layer)
    outlet, when = p.get("outlet", ""), p.get("date", "")
    fo, fd = font("heavy", 40), font("semi", 26)
    cw = max(text_w(fo, outlet), text_w(fd, when)) + 60
    ld.rounded_rectangle((100, 170, 100 + cw, 290), radius=14, fill=(*NAVY, 240))
    ld.rectangle((100, 170, 110, 290), fill=AMBER)
    ld.text((130, 186), outlet, font=fo, fill=WHITE)
    ld.text((130, 240), when, font=fd, fill=MUTED)
    img.alpha_composite(fade(layer, a))
    return img


def photo_card(t: float, d: float, p: Dict, photo: Image.Image) -> Image.Image:
    """An official / news photo: fills the frame with a slow push (Ken Burns), never stretched."""
    z = 1.0 + 0.08 * (t / max(d, 0.1))
    im = photo.convert("RGB")
    portrait = im.height > im.width * 0.9
    if portrait:
        img = plate(im, 0.35, 30)
        ph = contain(im, int(W * 0.5 * z), int(H * 0.92 * z))
        img.alpha_composite(shadow(ph.convert("RGBA"), 20, 150), ((W - ph.width) // 2, (H - ph.height) // 2))
        return img
    big = cover(im, int(W * z), int(H * z))
    dx = int((big.width - W) * (0.5 + 0.3 * (p.get("pan", 0))))
    dy = (big.height - H) // 2
    return big.crop((dx, dy, dx + W, dy + H)).convert("RGBA")


def opener(t: float, d: float, p: Dict, bg: Optional[Image.Image] = None) -> Image.Image:
    """2-3 s sting: logo slides in, amber wipe line, BREAKING + headline."""
    img = plate(bg, 0.5, 14)
    layer = blank()
    ld = ImageDraw.Draw(layer)
    k = ease(t / 0.6)
    lg = logo(120)
    layer.alpha_composite(lg, ((W - lg.width) // 2, 300 - int((1 - k) * 40)))
    lw = int(900 * ease((t - 0.3) / 0.6))
    ld.rectangle(((W - lw) // 2, 460, (W + lw) // 2, 468), fill=AMBER)
    k2 = ease((t - 0.6) / 0.5)
    if k2 > 0:
        fk = font("heavy", 44)
        kw = text_w(fk, p.get("kicker", "BREAKING NEWS"))
        ld.text(((W - kw) // 2, 500), p.get("kicker", "BREAKING NEWS"), font=fk, fill=(*AMBER, int(255 * k2)))
        head = p.get("headline", "").upper()
        fh = fit("heavy", head, 1600, 84, 44)
        for i, ln in enumerate(wrap(fh, head.split(), 1600)[:2]):
            ld.text(((W - text_w(fh, ln)) // 2, 570 + i * int(fh.size * 1.15)), ln, font=fh, fill=(255, 255, 255, int(255 * k2)))
    img.alpha_composite(fade(shadow(layer, 18, 150), inout(t, d, 0.01, 0.3)))
    return img
