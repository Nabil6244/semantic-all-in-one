"""2D overlay layer for Toy Vehicles Colours: big outlined titles, coloured numbers and comic burst lines.
Each function returns a transparent RGBA PIL image the size of the frame; composite it over a rendered frame.

    from toycolors import overlay as O
    O.title("5 RED BALLS", (230, 20, 15)).save("title.png")
    O.number(3, (250, 200, 10)).save("three.png")
    O.burst((250, 210, 20), center=(960, 600)).save("burst.png")
"""
import math
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from toycolors.paths import font as _font_path

FONT = _font_path()
W, H = 1920, 1080


def _font(size):
    return ImageFont.truetype(FONT, size)


def _lighter(c, k=0.45):
    return tuple(int(v + (255 - v) * k) for v in c)


def _darker(c, k=0.45):
    return tuple(int(v * (1 - k)) for v in c)


def _chunky_text(text, colour, size, pos, size_wh=(W, H), anchor="mm"):
    """Cartoon title text: drop shadow, dark outer outline, white outline, colour fill with a light top shine."""
    img = Image.new("RGBA", size_wh, (0, 0, 0, 0))
    f = _font(size)
    s = max(4, size // 14)
    # shadow
    sh = Image.new("RGBA", size_wh, (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((pos[0] + s, pos[1] + s * 1.3), text, font=f, anchor=anchor, fill=(0, 0, 0, 150),
                            stroke_width=s * 3, stroke_fill=(0, 0, 0, 150))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(s * 0.8)))
    d = ImageDraw.Draw(img)
    d.text(pos, text, font=f, anchor=anchor, fill=_darker(colour, 0.7) + (255,), stroke_width=s * 3,
           stroke_fill=_darker(colour, 0.7) + (255,))
    d.text(pos, text, font=f, anchor=anchor, fill=(255, 255, 255, 255), stroke_width=s * 2,
           stroke_fill=(255, 255, 255, 255))
    # fill with a vertical gradient: light shine on top, full colour below
    mask = Image.new("L", size_wh, 0)
    ImageDraw.Draw(mask).text(pos, text, font=f, anchor=anchor, fill=255)
    box = mask.getbbox()
    grad = Image.new("RGBA", size_wh, colour + (255,))
    if box:
        gd = ImageDraw.Draw(grad)
        top, bot = box[1], box[3]
        for y in range(top, bot + 1):
            k = (y - top) / max(1, bot - top)
            c = _lighter(colour, 0.5 * max(0.0, 0.55 - k) / 0.55) if k < 0.55 else _darker(colour, 0.18 * (k - 0.55) / 0.45)
            gd.line([(box[0], y), (box[2], y)], fill=c + (255,))
    img.paste(grad, (0, 0), mask)
    return img


def title(text, colour, y=110, size=110):
    """Big outlined title across the top of the frame, in the verse colour."""
    return _chunky_text(text.upper(), tuple(colour), size, (W // 2, y))


def count_badge(n, total, colour=(255, 200, 30)):
    """Top-right 'found' counter for Find 5 stories: n of total, with a star for each truck found."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    x1, y0 = W - 40, 30
    x0, y1 = x1 - 120 - 86 * total, y0 + 120
    d.rounded_rectangle((x0, y0, x1, y1), 60, fill=(255, 255, 255, 230), outline=(60, 40, 10, 255), width=6)
    for i in range(total):
        cx, cy, r = x0 + 90 + i * 86, (y0 + y1) // 2, 36
        pts = [(cx + (r if k % 2 == 0 else r * 0.45) * math.cos(math.radians(-90 + k * 36)),
                cy + (r if k % 2 == 0 else r * 0.45) * math.sin(math.radians(-90 + k * 36))) for k in range(10)]
        d.polygon(pts, fill=(colour + (255,)) if i < n else (205, 205, 205, 255), outline=(60, 40, 10, 255))
    img.alpha_composite(_chunky_text(f"{n}", colour, 90, (x1 - 50, (y0 + y1) // 2)))
    return img


def number(n, colour, pos=(260, 430), size=380):
    """Huge counting number in the colour, at the side of the frame."""
    return _chunky_text(str(n), tuple(colour), size, pos)


def burst(colour, center=(W // 2, H // 2), r0=170, r1=330, seed=1):
    """Comic impact burst: jagged colour spikes with white speed strokes, like a cartoon 'pop'."""
    rng = random.Random(seed)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, cy = center
    n = 16
    for i in range(n):
        a = 2 * math.pi * (i + rng.uniform(-0.2, 0.2)) / n
        ra, rb = r0 * rng.uniform(0.9, 1.1), r1 * rng.uniform(0.75, 1.15)
        w = rng.uniform(0.06, 0.1)
        pts = [(cx + math.cos(a - w) * ra, cy + math.sin(a - w) * ra), (cx + math.cos(a) * rb, cy + math.sin(a) * rb),
               (cx + math.cos(a + w) * ra, cy + math.sin(a + w) * ra)]
        d.polygon(pts, fill=tuple(colour) + (255,), outline=_darker(tuple(colour), 0.5) + (255,))
    for i in range(10):                                   # white curved speed strokes between spikes
        a = 2 * math.pi * (i + 0.5) / 10 + rng.uniform(-0.1, 0.1)
        r = rng.uniform(r0 * 1.05, r1 * 0.9)
        bb = [cx - r, cy - r, cx + r, cy + r]
        d.arc(bb, math.degrees(a) - 8, math.degrees(a) + 8, fill=(255, 255, 255, 255), width=7)
    return img


def compose(frame_path, layers, out_path):
    base = Image.open(frame_path).convert("RGBA")
    for L in layers:
        base.alpha_composite(L.resize(base.size, Image.LANCZOS) if L.size != base.size else L)
    base.convert("RGB").save(out_path, quality=95)


# ================================================================ animated text track (2026-12-17)
# Text that moves like the reference: titles pop in letter by letter and bob, counting numbers spring in over a
# spinning burst, everything springs out at the end. A story shot lists {"texts": [{"t", "text", "kind", "colour",
# "dur"}]}; story.render() pipes this track over the video in one pass.
TITLE_FONT = "/System/Library/Fonts/SFNSRounded.ttf"        # SF Rounded Black: chunky, round, kid friendly (Mac)
RGB = {"red": (235, 30, 25), "orange": (255, 140, 10), "yellow": (255, 214, 20), "green": (60, 200, 40),
       "blue": (30, 120, 255), "purple": (150, 60, 230), "pink": (255, 90, 170), "white": (250, 250, 250)}


def _tfont(size):
    import os
    if not os.path.exists(TITLE_FONT):
        return _font(size)
    f = ImageFont.truetype(TITLE_FONT, size)
    try:
        f.set_variation_by_name("Black")
    except Exception:
        pass
    return f


def _glyph(ch, colour, size):
    """One letter as its own sprite: soft shadow, dark rim, thick white rim, colour fill with a shine on top."""
    f = _tfont(size)
    s = max(3, size // 13)
    pad = s * 5
    l, t, r, b = f.getbbox(ch)
    w, h = max(1, r - l) + pad * 2, max(1, b - t) + pad * 2
    pos = (pad - l, pad - t)
    rim = Image.new("RGBA", (w, h), (0, 0, 0, 0))     # rims of all letters go down first, so they merge into one
    sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((pos[0] + s * 0.6, pos[1] + s * 1.6), ch, font=f, fill=(0, 0, 0, 120),
                            stroke_width=s * 3, stroke_fill=(0, 0, 0, 120))
    rim.alpha_composite(sh.filter(ImageFilter.GaussianBlur(s * 0.7)))
    d = ImageDraw.Draw(rim)
    dark = _darker(colour, 0.72) + (255,)
    d.text(pos, ch, font=f, fill=dark, stroke_width=int(s * 2.9), stroke_fill=dark)
    d.text(pos, ch, font=f, fill=(255, 255, 255, 255), stroke_width=int(s * 1.9), stroke_fill=(255, 255, 255, 255))
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).text(pos, ch, font=f, fill=255)
    box = mask.getbbox()
    if box:
        grad = Image.new("RGBA", (w, h), colour + (255,))
        gd = ImageDraw.Draw(grad)
        for y in range(box[1], box[3] + 1):
            k = (y - box[1]) / max(1, box[3] - box[1])
            c = _lighter(colour, 0.55 * (0.5 - k) / 0.5) if k < 0.5 else _darker(colour, 0.22 * (k - 0.5) / 0.5)
            gd.line([(0, y), (w, y)], fill=c + (255,))
        img.paste(grad, (0, 0), mask)
        hl = Image.new("L", (w, h), 0)                       # a glossy highlight stripe across the top third
        ImageDraw.Draw(hl).rounded_rectangle((box[0] + s, box[1] + s * 0.6, box[2] - s, box[1] + (box[3] - box[1]) * 0.3),
                                             s * 2, fill=70)
        hl = Image.composite(hl, Image.new("L", (w, h), 0), mask)
        img.alpha_composite(Image.merge("RGBA", (Image.new("L", (w, h), 255),) * 3 + (hl,)))
    return rim, img, pos[0], pos[1]                 # rim sprite, fill sprite, pen x and text top in the sprite


def _back(x):
    """Ease-out with overshoot: 0 -> 1.15 -> 1."""
    x = min(1.0, max(0.0, x))
    c = 2.2
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


def _paste(img, sp, xy):
    img.paste(sp, xy, sp)          # alpha_composite refuses negative offsets; paste clips them


class TextTrack:
    """Builds every overlay frame of a video from a list of timed texts (seconds on the video timeline).

    kinds: "title" (top line, letters pop in one by one and bob), "number" (huge number at the side with a burst),
    "big" (centre word, like HORE!), "label" (lower line, smaller title)."""

    def __init__(self, texts, size=(1920, 1080), fps=24):
        self.W, self.H = size
        self.k = self.W / 1920
        self.fps = fps
        self.items = []
        for x in texts:
            col = RGB.get(x.get("colour"), x.get("colour")) if isinstance(x.get("colour"), str) else tuple(x.get("colour") or RGB["yellow"])
            kind = x.get("kind", "title")
            it = dict(x, colour=tuple(col), kind=kind, t1=x["t"] + x.get("dur", 3.0))
            size_px = {"title": 118, "label": 92, "number": 400, "big": 230}[kind]
            text = str(x["text"]).upper() if kind != "number" else str(x["text"])
            fit = (self.W * 0.9) / max(1, _tfont(int(size_px * self.k)).getlength(text))
            size_px = int(size_px * self.k * min(1.0, fit))
            f = _tfont(size_px)
            track = size_px * 0.06                          # a little air between letters for the thick rims
            it["glyphs"] = []
            for i, ch in enumerate(text):
                if ch == " ":
                    continue
                rim, g, ox, oy = _glyph(ch, it["colour"], size_px)
                it["glyphs"].append((i, rim, g, f.getlength(text[:i]) + track * i - ox, -oy))
            it["width"] = f.getlength(text) + track * (len(text) - 1)
            it["asc"] = size_px
            if kind == "number":
                it["burst"] = burst(it["colour"], center=(400, 400), r0=150, r1=330, seed=len(text)).crop((0, 0, 800, 800))
            self.items.append(it)

    def _anchor(self, it):
        k = self.k
        return {"title": (self.W / 2, 70 * k), "label": (self.W / 2, self.H - 220 * k),
                "number": (330 * k, self.H / 2 - 260 * k), "big": (self.W / 2, self.H / 2 - 150 * k)}[it["kind"]]

    def frame(self, t):
        live = [it for it in self.items if it["t"] <= t < it["t1"] + 0.01]
        if not live:
            return None
        img = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        for it in live:
            age, left = t - it["t"], it["t1"] - t
            out = min(1.0, max(0.0, left / 0.22))             # 1 while shown, -> 0 over the last 0.22 s
            ax, ay = self._anchor(it)
            if it["kind"] == "number":
                s = _back(age / 0.32) * (0.4 + 0.6 * out) if out < 1 else _back(age / 0.32)
                if s <= 0.02:
                    continue
                bs = s
                b = it["burst"]                                 # still burst, no spin
                bw = max(1, int(800 * bs * self.k))
                b = b.resize((bw, bw), Image.BILINEAR)
                if out < 1:
                    b.putalpha(b.getchannel("A").point(lambda a: int(a * out)))
                img.alpha_composite(b, (int(ax - bw / 2), int(ay + it["asc"] * 0.62 - bw / 2)))
            placed = []
            for j, (i, rim, g, gx, gy) in enumerate(it["glyphs"]):
                if it["kind"] in ("title", "label"):
                    s = _back((age - j * 0.045) / 0.28)
                    bob = 0                                        # letters settle and stay still (owner: moving text irritates)
                else:
                    s = _back(age / 0.32)
                    bob = 0
                if out < 1:                                  # leave: shrink a little and fade, the word stays whole
                    s *= 0.7 + 0.3 * out
                if s <= 0.02:
                    continue
                gw, gh = g.size
                sw, shh = max(1, int(gw * s)), max(1, int(gh * s))
                x0 = ax - it["width"] / 2 + gx
                cx, cy = x0 + gw / 2, ay + gy + gh / 2 + bob        # scale each letter about its own centre
                xy = (int(cx - sw / 2), int(cy - shh / 2))
                sp = [L.resize((sw, shh), Image.BILINEAR) if (sw, shh) != (gw, gh) else L for L in (rim, g)]
                if out < 1:
                    sp = [L.copy() for L in sp]
                    for L in sp:
                        L.putalpha(L.getchannel("A").point(lambda a: int(a * out)))
                placed.append((xy, sp))
            for layer in (0, 1):
                for xy, sp in placed:
                    if xy[0] >= 0 and xy[1] >= 0:
                        img.alpha_composite(sp[layer], xy)
                    else:
                        _paste(img, sp[layer], xy)
        return img

    def pipe(self, dur, proc_stdin):
        """Writes raw RGBA frames for the whole video into an ffmpeg stdin."""
        blank = bytes(self.W * self.H * 4)
        for n in range(int(round(dur * self.fps)) + 1):
            fr = self.frame(n / self.fps)
            proc_stdin.write(blank if fr is None else fr.tobytes())
