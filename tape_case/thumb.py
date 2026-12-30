"""Thumbnails for Tape Case: one real frame, 2-4 huge words, one contrast tag.

    python -m tape_case.thumb sheet out.jpg a.jpg b.jpg ...     compare versions at phone size

Rules (from the 16 rival winners studied on 2026-12-28 and the first film):
 1. The picture answers "what is happening?" without words: a person acting, never an empty street or a blurred back.
 2. At most 4 big words. The tag may add up to 4 more. The title says the other half, never the same words.
 3. A number, a short true quote or a yes/no beats a description.
 4. Only the people the story is about. Never the face of another officer.
 5. A hand or a move that is not the hit must not look like the hit.
 6. Keep the bottom right corner free (YouTube puts the length there).
 7. Judge it at 168 px wide next to rivals, not full size.
"""
from __future__ import annotations
import subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter
from .look import font, width

W, H = 1280, 720
YELLOW, RED, WHITE = "#FFD21F", "#E0201B", "#FFFFFF"


def grab(src, at: float, out: Path) -> Path:
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", str(at), "-i", str(src), "-frames:v", "1", str(out)], check=True)
    return out


def picture(frame, crop=(0, 0, 1, 1), light=1.5, dark_side="") -> Image.Image:
    """Crop (fractions), then brighten the shadows, add contrast, colour and sharpness. Nothing is added or removed."""
    im = Image.open(frame).convert("RGB")
    a, b, c, d = crop
    im = im.crop((int(a * im.width), int(b * im.height), int(c * im.width), int(d * im.height)))
    r = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * r), round(im.height * r)), Image.LANCZOS)
    x, y = (im.width - W) // 2, (im.height - H) // 2
    im = im.crop((x, y, x + W, y + H))
    im = im.point([min(255, round(255 * (i / 255) ** (1 / light))) for i in range(256)] * 3)
    y_, cb, cr = im.convert("YCbCr").split()              # night cameras: smooth only the coloured specks
    im = Image.merge("YCbCr", (y_.filter(ImageFilter.MedianFilter(3)), cb.filter(ImageFilter.GaussianBlur(7)), cr.filter(ImageFilter.GaussianBlur(7)))).convert("RGB")
    im = ImageEnhance.Contrast(im).enhance(1.15)
    im = ImageEnhance.Color(im).enhance(1.3)
    im = im.filter(ImageFilter.UnsharpMask(5, 70, 3))
    if dark_side:
        m = Image.new("L", (W, 1))
        m.putdata([int(150 * max(0, ((i if dark_side == "right" else W - i) - W * .35) / (W * .65))) for i in range(W)])
        im.paste("#04060A", (0, 0), m.resize((W, H)))
    return im


def big(im, text, x, y, size, fill=WHITE, max_w=1200, anchor="lm"):
    d = ImageDraw.Draw(im)
    while size > 40 and width(text, font("anton", size)) > max_w:
        size -= 4
    f = font("anton", size)
    sh = Image.new("L", (W, H))
    ImageDraw.Draw(sh).text((x + 6, y + 10), text, font=f, fill=230, anchor=anchor, stroke_width=16, stroke_fill=230)
    im.paste("#000000", (0, 0), sh.filter(ImageFilter.GaussianBlur(9)))
    d.text((x, y), text, font=f, fill=fill, anchor=anchor, stroke_width=max(6, size // 18), stroke_fill="#000000")


def tag(im, text, x, y, size, fill=WHITE, box=RED, anchor="lm"):
    d = ImageDraw.Draw(im)
    f = font("anton", size)
    l, t, r, b = d.textbbox((x, y), text, font=f, anchor=anchor)
    d.rounded_rectangle((l - 24, t - 16, r + 24, b + 18), 12, fill=box, outline="#000000", width=5)
    d.text((x, y), text, font=f, fill=fill, anchor=anchor)


def from_case(c: dict) -> Path | None:
    """thumbnail.jpg from case.json: big words on the empty side, the tag under them."""
    th, out = c.get("thumbnail"), Path(c["_dir"])
    if not th:
        return None
    im = picture(grab(c["sources"][th["src"]]["file"], th["at"], out / "work" / "thumb_frame.png"), th.get("crop", (0, 0, 1, 1)), th.get("light", 1.5))
    lines = [x.strip().upper() for x in th["words"].split("|")]
    x, size = (590 if th.get("side", "right") == "right" else 40), (250 if len(lines) == 1 else 180)
    y = 270 if len(lines) == 1 else 200
    for i, ln in enumerate(lines):
        big(im, ln, x, y, size, YELLOW if len(lines) == 1 else WHITE, 640)
        y += round(size * (1 if i < len(lines) - 1 else .83))
    if th.get("tag"):
        size = 108
        while size > 50 and width(th["tag"].upper(), font("anton", size)) > 560:
            size -= 4
        tag(im, th["tag"].upper(), x + 26, y, size)
    im.save(out / "thumbnail.jpg", quality=95)
    return out / "thumbnail.jpg"


def advice(c: dict) -> list[str]:
    """Notes about the title and the thumbnail words (never stops a film)."""
    W, t, th = [], c.get("title", ""), c.get("thumbnail") or {}
    if len(t) > 75:
        W.append(f"title has {len(t)} letters; phones cut it near 60-70, aim for 75 or less")
    if t and not any(w in t.lower() for w in (" then ", "no idea", "until", "but ", "didn't")):
        W.append("title has no turn (then / has no idea / until)")
    if th:
        main, extra = th.get("words", "").replace("|", " ").split(), th.get("tag", "").split()
        if len(main) > 4 or len(extra) > 4:
            W.append("thumbnail: at most 4 big words and 4 in the tag")
        same = {w.lower().strip(".,?!'\"") for w in main + extra} & {w.lower().strip(".,?!'\"") for w in t.split()} - {"i", "he", "she", "his", "her", "the", "a", "it"}
        if len(same) > 1:
            W.append(f"thumbnail repeats the title ({', '.join(sorted(same))}); let each tell one half")
    return W


def sheet(files, out):
    """Every version at the sizes people really see: phone list, computer list, and grey (is it still clear?)."""
    im = Image.new("RGB", (40 + 400 * len(files), 560), "#0F0F0F")
    for i, p in enumerate(files):
        t = Image.open(p).convert("RGB")
        x = 40 + 400 * i
        im.paste(t.resize((360, 202), Image.LANCZOS), (x, 20))
        im.paste(t.resize((168, 94), Image.LANCZOS), (x, 250))
        im.paste(t.resize((360, 202), Image.LANCZOS).convert("L").convert("RGB"), (x, 350))
    im.save(out, quality=94)


if __name__ == "__main__":
    if len(sys.argv) > 3 and sys.argv[1] == "sheet":
        sheet(sys.argv[3:], sys.argv[2])
    else:
        sys.exit(__doc__)
