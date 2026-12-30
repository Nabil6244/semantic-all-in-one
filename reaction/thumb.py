"""Three-face thumbnail for a reaction video (1280x720): slanted panels, a label over each face, one big headline.

spec = {"faces": [{"path": video or picture, "t": seconds?, "box": [x0, y0, x1, y1] in 0..1 of the frame}, x3],
        "labels": [["59 ·", "NEVER FIRED"], x3], "headline": ["TOO OLD ", "TO HIRE?"]}
The headline stays clear of YouTube's time label (bottom right corner; it hid "HIRE?" on 2026-12-17).
python -m reaction.thumb spec.json out.jpg
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from reaction.look import BLACK, WHITE, YELLOW, font

W, H = 1280, 720
SLANT = 70
EDGES = [0, 440, 860, W]
TIME_LABEL_W = 210          # kept free at the bottom right


def _frame(face) -> Image.Image:
    p = Path(face["path"])
    if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
        return Image.open(p).convert("RGB")
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "f.png"
        subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-ss", str(face.get("t", 1)), "-i", str(p),
                        "-frames:v", "1", str(f)], check=True)
        return Image.open(f).convert("RGB")


def _crop(im: Image.Image, box, pw: int) -> Image.Image:
    """The panel-shaped crop around the face box: the face fills about half the height, centred, eyes above the middle."""
    x0, y0, x1, y1 = box[0] * im.width, box[1] * im.height, box[2] * im.width, box[3] * im.height
    ch = min((y1 - y0) / 0.58, im.height)
    cw = ch * pw / H
    if cw > im.width:
        cw, ch = im.width, im.width * H / pw
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    left = min(max(0, cx - cw / 2), im.width - cw)
    top = min(max(0, cy - ch * 0.47), im.height - ch)
    c = im.crop((int(left), int(top), int(left + cw), int(top + ch))).resize((pw, H), Image.LANCZOS)
    c = ImageEnhance.Contrast(ImageEnhance.Color(c).enhance(1.2)).enhance(1.1)
    return c.filter(ImageFilter.UnsharpMask(2, 70, 2))


def make(spec: dict, out: Path) -> Path:
    canvas = Image.new("RGB", (W, H), "black")
    for k, face in enumerate(spec["faces"][:3]):
        pw = EDGES[k + 1] - EDGES[k] + SLANT * 2
        crop = _crop(_frame(face), face["box"], pw)
        mask = Image.new("L", (W, H), 0)
        a, b = EDGES[k], EDGES[k + 1]
        ls, rs = (SLANT if k else 0), (SLANT if k < 2 else 0)
        ImageDraw.Draw(mask).polygon([(a + ls, 0), (b + rs, 0), (b - rs, H), (a - ls, H)], fill=255)
        layer = Image.new("RGB", (W, H))
        layer.paste(crop, (a - SLANT, 0))
        canvas.paste(layer, (0, 0), mask)
    d = ImageDraw.Draw(canvas)
    for x in EDGES[1:3]:
        d.polygon([(x + SLANT - 6, 0), (x + SLANT + 6, 0), (x - SLANT + 6, H), (x - SLANT - 6, H)], fill="white")
    shade = Image.new("L", (W, H), 0)
    ImageDraw.Draw(shade).rectangle((0, 570, W, H), fill=255)
    shade = shade.filter(ImageFilter.GaussianBlur(55)).point(lambda v: int(v * 0.75))
    canvas = Image.composite(Image.new("RGB", (W, H)), canvas, shade)
    d = ImageDraw.Draw(canvas)
    for (a, b), cx in zip(spec["labels"], (225, 650, 1075)):
        size = 40
        while d.textlength(f"{a} {b}", font=font(size)) > 350:
            size -= 2
        f = font(size)
        tw = d.textlength(f"{a} {b}", font=f)
        x = cx - tw / 2 - 16
        d.rounded_rectangle((x, 34, x + tw + 32, 34 + size + 22), 8, fill=(10, 10, 12))
        d.text((x + 16, 40), a + " ", font=f, fill=WHITE)
        d.text((x + 16 + d.textlength(a + " ", font=f), 40), b, font=f, fill=YELLOW)
    a, b = spec["headline"]
    room, size = W - 40 - TIME_LABEL_W, 130
    while d.textlength(a + b, font=font(size)) > room:
        size -= 2
    f = font(size)
    y = H - 28 - int(size * 1.15)
    d.text((40, y), a, font=f, fill=WHITE, stroke_width=11, stroke_fill=BLACK)
    d.text((40 + d.textlength(a, font=f), y), b, font=f, fill=YELLOW, stroke_width=11, stroke_fill=BLACK)
    canvas.save(out, quality=93)
    return Path(out)


if __name__ == "__main__":
    print(make(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")), Path(sys.argv[2])))
