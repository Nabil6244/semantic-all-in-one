"""Person cards for documentary videos: the War figure-hero card (framed portrait, glow, big name, red rule, role) as a clip.

A real person's photo is often a small archive portrait that looks soft full-screen. Shown as the War card instead: the
portrait framed on the right, the name and role on the left, over a darkened, blurred copy of the same photo that slowly
pushes in. The card is drawn by cinematic_explainer/war/layouts.lay_figure_hero, unchanged; only War's verification chip
(CONFIRMED / ATTRIBUTED ...) is left out, since a history portrait is not a claim.

    render_person_card(photo, out_mp4, name=..., role=..., kicker=..., duration=4.0)  -> out_mp4
    python3 person_cards.py photo.jpg out.mp4 "NAME" "ROLE" [KICKER] [DURATION]
"""

from __future__ import annotations

import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

from PIL import Image, ImageEnhance, ImageFilter

OUT_W, OUT_H, OUT_FPS = 1920, 1080, 30


@contextmanager
def _no_status_chip():
    from cinematic_explainer.war import layouts as LY

    orig = LY._chip_el
    LY._chip_el = lambda status, text=None: Image.new("RGBA", (1, 1), (0, 0, 0, 0))
    try:
        yield LY
    finally:
        LY._chip_el = orig


def _backdrop(photo: Image.Image, w: int, h: int, zoom: float) -> Image.Image:
    """The photo itself, covering the frame, blurred and darkened (a slow push with `zoom`)."""
    sc = max(w / photo.width, h / photo.height) * zoom
    im = photo.resize((max(w, int(photo.width * sc)), max(h, int(photo.height * sc))), Image.BICUBIC)
    x, y = (im.width - w) // 2, (im.height - h) // 3
    im = im.crop((x, y, x + w, y + h)).filter(ImageFilter.GaussianBlur(18))
    im = ImageEnhance.Brightness(ImageEnhance.Color(im).enhance(0.55)).enhance(0.38)
    return im.convert("RGBA")


def render_person_card(photo: "str | Path", out_mp4: "str | Path", *, name: str, role: str = "", kicker: str = "",
                       duration: float = 4.0, side: str = "right") -> Path:
    from cinematic_explainer.war import tokens as T

    src = Image.open(photo).convert("RGB")
    out = Path(out_mp4)
    out.parent.mkdir(parents=True, exist_ok=True)
    w, h, fps = T.W, T.H, T.FPS
    n = max(1, int(round(duration * fps)))
    params = {"name": name, "role": role, "kicker": kicker, "image": str(photo), "side": side, "status": "confirmed"}
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
           "-vf", f"scale={OUT_W}:{OUT_H}:flags=lanczos,fps={OUT_FPS},format=yuv420p", "-c:v", "libx264", "-preset", "medium",
           "-crf", "17", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-an", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    with _no_status_chip() as LY:
        for i in range(n):
            t = i / fps
            frame = _backdrop(src, w, h, 1.0 + 0.05 * (t / max(duration, 0.1)))
            card: Optional[Image.Image] = LY.lay_figure_hero(t, duration, params)
            if card is not None:
                frame.alpha_composite(card.convert("RGBA").resize((w, h)) if card.size != (w, h) else card.convert("RGBA"))
            proc.stdin.write(frame.convert("RGB").tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(f"ffmpeg failed for {out}")
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 4:
        sys.exit(__doc__)
    render_person_card(a[0], a[1], name=a[2], role=a[3], kicker=a[4] if len(a) > 4 else "",
                       duration=float(a[5]) if len(a) > 5 else 4.0)
