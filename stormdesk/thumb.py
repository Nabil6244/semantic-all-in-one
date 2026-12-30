"""Storm Desk thumbnail: the strongest real frame + two lines of big text, in the style of the channels that do well.

    python -m stormdesk.thumb out/stormdesk/<slug>/story.json      -> writes <video name> THUMBNAIL.jpg next to the video

Text comes from story.json "thumb_text" (one line, 2-5 words, e.g. "NEVADA: I-80 CLOSED!"); without it, the title's first words. No AI is called here.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

from PIL import Image, ImageDraw, ImageEnhance, ImageStat

from . import look as L

W, H = 1280, 720


def _frames(folder: Path, manifest: dict) -> List[Path]:
    """Candidate pictures: frames from the landscape clips, then the landscape photos."""
    out: List[Path] = []
    tmp = folder / "_work" / "thumb"
    tmp.mkdir(parents=True, exist_ok=True)
    seen = []
    for c in manifest.get("clips", []):
        p = c.get("path")
        if p and p not in seen and Path(p).exists():
            seen.append(p)
    for i, p in enumerate(seen[:6]):
        for t in (1.5, 4, 9):
            f = tmp / f"c{i}_{t}.jpg"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", p, "-frames:v", "1", str(f)], capture_output=True)
            if f.exists():
                out.append(f)
    for ph in manifest.get("photos", []):
        p = Path(ph.get("path") or ph.get("file") or "")
        if p.exists():
            out.append(p)
    return out


def _score(p: Path) -> float:
    """Landscape, real scene (aerials, flooded streets), not a TV studio, text card or chyron-heavy frame."""
    try:
        im = Image.open(p).convert("RGB")
    except Exception:
        return -1
    w, h = im.size
    if w < 640 or w / h < 1.3:
        return -1
    small = im.resize((160, 90))
    px = list(small.getdata())
    n = len(px)
    white = sum(1 for r, g, b in px if r > 225 and g > 225 and b > 225) / n
    red = sum(1 for r, g, b in px if r > 170 and g < 80 and b < 80) / n
    blue = sum(1 for r, g, b in px if b > 170 and r < 70 and g < 120) / n
    graphic = white + red + blue                     # TV cards and studio sets are flat white / red / blue
    st = ImageStat.Stat(small)
    bright = sum(st.mean) / 3
    spread = sum(st.stddev) / 3
    if bright < 45 or bright > 215:
        return 0.1
    score = spread + min(w, 1920) / 200
    if graphic > 0.18:
        score *= 0.15
    elif graphic > 0.08:
        score *= 0.5
    return score


def _cover(p: Path) -> Image.Image:
    im = Image.open(p).convert("RGB")
    r = max(W / im.width, H / im.height)
    im = im.resize((int(im.width * r) + 1, int(im.height * r) + 1), Image.LANCZOS)
    x, y = (im.width - W) // 2, (im.height - H) // 2
    im = im.crop((x, y, x + W, y + H))
    im = ImageEnhance.Contrast(im).enhance(1.15)
    return ImageEnhance.Color(im).enhance(1.2).convert("RGBA")


def _fallback_text(story: dict) -> str:
    head = story.get("title", "").split("—")[0].strip()
    words = head.split()
    return (" ".join(words[:4]) if words else "BREAKING").upper().rstrip("!") + "!"


def _fit(text: str, max_w: int, start: int) -> tuple:
    size = start
    while size > 40 and L.text_w(L.font("heavy", size), text) > max_w:
        size -= 4
    return L.font("heavy", size), size


def make(story_path: Path, video: Optional[Path] = None) -> Optional[Path]:
    """The leading channels' layout: full uncovered picture, LIVE box top-left, red BREAKING NEWS tag,
    one line of navy caps text on a white box along the bottom."""
    folder = story_path.parent
    story = json.loads(story_path.read_text())
    manifest = json.loads((folder / "manifest.json").read_text())
    base = None
    if story.get("thumb_prompt"):      # the leading channels' look: one dramatic AI scene of the event (Google Flow, via Studio)
        from . import flowimg
        prompt = (story["thumb_prompt"].rstrip(". ") + ". Photorealistic news photograph, dramatic natural light, sharp detail, "
                  "16:9, no text, no words, no logos, no watermark, no captions.")
        base = flowimg.generate(prompt, folder / "_thumb", key=f"{story.get('slug', folder.name)}_thumb")
    if base is None:
        frames = _frames(folder, manifest)
        cands = sorted(frames, key=lambda f: _score(f) * (1.25 if f.name.startswith("c0_") else 1.0), reverse=True)
        if not cands or _score(cands[0]) <= 0:
            return None
        base = cands[0]
    text = (story.get("thumb_text") or "").upper().strip() or _fallback_text(story)
    if not text.endswith("!"):
        text += "!"
    im = _cover(base)
    d = ImageDraw.Draw(im)
    # LIVE box
    f1, f2 = L.font("heavy", 30), L.font("heavy", 62)
    d.rectangle((0, 0, 190, 120), fill=(*L.NAVY, 240))
    d.ellipse((18, 18, 34, 34), fill=(*L.RED, 255))
    d.text((42, 10), "LIVE", font=f1, fill=(255, 255, 255))
    d.text((16, 42), "WX", font=f2, fill=(255, 255, 255))
    # text box
    ft, size = _fit(text, W - 90, 92)
    tw = L.text_w(ft, text)
    box_h = int(size * 1.35)
    y1 = H - 30 - box_h
    d.rectangle((14, y1 - 4, 14 + tw + 52, H - 26), fill=(*L.NAVY, 255))
    d.rectangle((18, y1, 10 + tw + 52, H - 30), fill=(255, 255, 255, 255))
    d.text((40, y1 + (box_h - size) // 2 - int(size * 0.12)), text, font=ft, fill=(*L.NAVY, 255))
    # BREAKING NEWS tag
    fb = L.font("heavy", 30)
    bw = L.text_w(fb, "BREAKING NEWS") + 34
    d.polygon([(18, y1 - 50), (18 + bw + 16, y1 - 50), (18 + bw, y1 - 8), (18, y1 - 8)], fill=(*L.RED, 255))
    d.text((32, y1 - 47), "BREAKING NEWS", font=fb, fill=(255, 255, 255))
    out = (video.with_name(video.stem + " THUMBNAIL.jpg") if video else folder / "thumbnail.jpg")
    im.convert("RGB").save(out, quality=92)
    return out


if __name__ == "__main__":
    p = make(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None)
    print(p or "no usable picture")
