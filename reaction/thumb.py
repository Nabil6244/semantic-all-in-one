"""Three-face thumbnail for a reaction video (1280x720): slanted panels, a label over each face, one big headline.

spec = {"faces": [{"path": video or picture, "t": seconds?, "box": [x0, y0, x1, y1] in 0..1 of the frame,
                   "span": [from, to] seconds? = pick the clearest moment in there}, x3],
        "labels": [["59 ·", "NEVER FIRED"], x3], "headline": ["TOO OLD ", "TO HIRE?"]}
The headline stays clear of YouTube's time label (bottom right corner; it hid "HIRE?" on 2026-12-17).
python -m reaction.thumb spec.json out.jpg
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, Optional, Tuple

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from reaction.look import BLACK, WHITE, YELLOW, font

W, H = 1280, 720
SLANT = 70
EDGES = [0, 440, 860, W]
FACE = 0.46                 # a found face (brows to chin) fills this much of the panel height
CLEAR = (104, 540)          # between the labels and the headline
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


def _window(size: Tuple[int, int], box, pw: int, share: float = 0.58) -> Tuple[float, float, float, float]:
    """(left, top, width, height) of the panel-shaped crop: the box fills `share` of its height, a little above the middle."""
    w, h = size
    x0, y0, x1, y1 = box[0] * w, box[1] * h, box[2] * w, box[3] * h
    ch = min((y1 - y0) / share, h)
    cw = ch * pw / H
    if cw > w:
        cw, ch = w, w * H / pw
    left = min(max(0, (x0 + x1) / 2 - cw / 2), w - cw)
    return left, min(max(0, (y0 + y1) / 2 - ch * 0.47), h - ch), cw, ch


def _score(size: Tuple[int, int], found: Dict, pw: int) -> Tuple[float, Optional[list]]:
    """How well this frame shows a face in its panel, and that face's box. The label sits above CLEAR, the headline below it."""
    best = (-9.0, None)
    for f in found.get("faces") or []:
        box = [f["x"], 1 - f["y"] - f["h"], f["x"] + f["w"], 1 - f["y"]]
        left, top, cw, ch = _window(size, box, pw, FACE)
        at = lambda b: ((b[0] * size[0] - left) / cw * pw, (b[1] * size[1] - top) / ch * H,
                        (b[2] * size[0] - left) / cw * pw, (b[3] * size[1] - top) / ch * H)
        x0, y0, x1, y1 = at(box)
        hidden = (max(0, CLEAR[0] - y0) + max(0, y1 - CLEAR[1])) / max(1, y1 - y0)
        s = (0.4 if f.get("quality") is None else f["quality"]) - 3 * hidden
        for tx, ty, tw, th in found.get("texts") or []:
            a0, b0, a1, b1 = at([tx, 1 - ty - th, tx + tw, 1 - ty])
            over = max(0, min(a1, x1) - max(a0, x0)) * max(0, min(b1, y1) - max(b0, y0)) / max(1, (x1 - x0) * (y1 - y0))
            seen = max(0, min(a1, pw) - max(a0, 0)) * max(0, min(b1, H) - max(b0, 0)) / (pw * H)
            s -= 4 * over + 3 * seen
        best = max(best, (s, box), key=lambda v: v[0])
    return best


def pick(face: Dict, pw: int, looks: int = 14) -> Tuple[Image.Image, list, float]:
    """(frame, box, share) for one panel: the clearest face in the span, with the least of the video's own text on it.
    Without a span, a face or Vision (Windows): the given moment and box, as before."""
    from podcast_cut import vision_faces
    a, b = face.get("span") or (0, 0)
    if b - a < 0.5 or not vision_faces.available():
        return _frame(face), face["box"], 0.58
    with tempfile.TemporaryDirectory() as d:
        def grab(k):
            p = Path(d) / f"{k:02d}.jpg"
            try:
                _frame({**face, "t": round(a + (b - a) * (k + 0.5) / looks, 2)}).save(p, quality=97, subsampling=0)
                return p
            except Exception:  # noqa: BLE001 - one moment that cannot be read
                return None
        with ThreadPoolExecutor(4) as ex:
            files = [p for p in ex.map(grab, range(looks)) if p]
        found = vision_faces.analyse(files)
        best = (-9.0, None, None)
        for p in files:
            with Image.open(p) as im:
                s, box = _score(im.size, found.get(str(p)) or {}, pw)
            if box and s > best[0]:
                best = (s, box, p)
        if best[1]:
            return Image.open(best[2]).convert("RGB"), best[1], FACE
    return _frame(face), face["box"], 0.58


def _crop(im: Image.Image, box, pw: int, share: float = 0.58) -> Image.Image:
    left, top, cw, ch = _window(im.size, box, pw, share)
    c = im.crop((int(left), int(top), int(left + cw), int(top + ch))).resize((pw, H), Image.LANCZOS)
    c = ImageEnhance.Contrast(ImageEnhance.Color(c).enhance(1.2)).enhance(1.1)
    return c.filter(ImageFilter.UnsharpMask(2, 70, 2))


def make(spec: dict, out: Path) -> Path:
    canvas = Image.new("RGB", (W, H), "black")
    for k, face in enumerate(spec["faces"][:3]):
        pw = EDGES[k + 1] - EDGES[k] + SLANT * 2
        im, box, share = pick(face, pw)
        crop = _crop(im, box, pw, share)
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
    # behind the headline the videos' own captions are blurred away (most have them all the time)
    low = Image.new("L", (W, H), 0)
    ImageDraw.Draw(low).rectangle((0, 575, W, H), fill=255)
    canvas = Image.composite(canvas.filter(ImageFilter.GaussianBlur(26)), canvas, low.filter(ImageFilter.GaussianBlur(8)))
    shade = Image.new("L", (W, H), 0)
    ImageDraw.Draw(shade).rectangle((0, 570, W, H), fill=255)
    shade = shade.filter(ImageFilter.GaussianBlur(55)).point(lambda v: int(v * 0.9))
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
