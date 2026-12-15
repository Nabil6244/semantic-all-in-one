"""The Hometown Countdown look: palette, timings and the archival (1970s print) photo treatment."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

INK = (16, 18, 24)
NIGHT = (20, 24, 34)
CHALK = (238, 234, 224)
WHITE = (255, 255, 255)
ACCENT = (232, 64, 44)          # the item-name bar
GOLD = (246, 190, 40)           # underline, highlighter, current dot
SKY = (70, 140, 220)
PAPER = (247, 243, 232)
STAMP_RED = (196, 30, 36)
HIGHLIGHT = (255, 226, 70)

# seconds each card wants on screen (the beat it lands in may give it less)
SECONDS = {"item": 3.6, "timeline": 8.0, "law": 7.0, "thenvsnow": 6.5, "archive": 5.0, "stat": 4.2, "headline": 5.0}
PIN_S = 2.6                     # the map pin beat carved in front of an item that has none
PIN_MAX_S = 2.4                 # the map pin: a quick fly-in to the town; the #N card takes the rest of that sentence
STREET_ZOOM = 17.0              # the #1 dive goes down to street level (about 1 km across), on US aerial photos
PIN_3D_S = 4.8                  # with the 3D view on: the pin keeps this long for the town's 3D dive (page needs ~3 s of it)
MAP_SHARE_MAX = 0.15            # the map is at most this share of the video (owner, 2026-12-15: 10-15 %)
CARD_GAP_S = 2.2                # at least this much footage between two cards (cards back to back read as a slideshow)
CARD_MIN_S = 3.0                # a card squeezed by that gap keeps at least this long
MIN_LEFT_S = 2.05   # (the Hybrid overlay gives a leftover under 2 s to the beat next to it: a card takes it instead)                # a beat a card is cut from keeps at least this much, or the card takes all of it


def texture(size, seed=7, base=NIGHT):
    """A dark, slightly mottled board (the timeline's background)."""
    W, H = size
    rng = np.random.default_rng(seed)
    low = rng.normal(0, 1, (max(2, H // 48), max(2, W // 48)))
    low = np.asarray(Image.fromarray(((low - low.min()) / (np.ptp(low) or 1) * 255).astype("uint8")).resize((W, H), Image.BICUBIC), "float32") / 255
    grain = rng.normal(0, 1, (H, W)).astype("float32")
    y, x = np.ogrid[0:H, 0:W]
    vig = np.clip(1.15 - np.sqrt(((x - W / 2) / (W * 0.7)) ** 2 + ((y - H / 2) / (H * 0.7)) ** 2), 0.35, 1.0)
    out = np.array(base, "float32")[None, None, :] * (0.75 + 0.45 * low[..., None]) + grain[..., None] * 4
    out = out * vig[..., None]
    return Image.fromarray(np.clip(out, 0, 255).astype("uint8"), "RGB")


def archival(im: Image.Image, strength: float = 1.0, seed: int = 3) -> Image.Image:
    """A real photo made to look like a 1970s colour print: faded, warm, lifted blacks, a magenta-ish cast, soft, grainy,
    darker corners. strength 0..1."""
    s = max(0.0, min(1.0, float(strength)))
    rgb = np.asarray(im.convert("RGB"), "float32")
    grey = rgb @ np.array([0.299, 0.587, 0.114], "float32")
    rgb = rgb * (1 - 0.45 * s) + grey[..., None] * 0.45 * s                 # faded colour
    curve = np.array([1.06, 0.97, 0.80], "float32")                            # warm, blue gone yellow
    lift = np.array([26, 18, 22], "float32")                                   # lifted, slightly magenta blacks
    rgb = rgb * (1 - s + s * curve * 0.86) + lift * s
    H, W = grey.shape
    rng = np.random.default_rng(seed)
    rgb += rng.normal(0, 7.5 * s, (H, W))[..., None]                           # grain
    y, x = np.ogrid[0:H, 0:W]
    vig = 1 - 0.32 * s * np.clip(np.sqrt(((x - W / 2) / (W * 0.62)) ** 2 + ((y - H / 2) / (H * 0.62)) ** 2) - 0.45, 0, 1)
    rgb *= vig[..., None]
    out = Image.fromarray(np.clip(rgb, 0, 255).astype("uint8"), "RGB")
    return out.filter(ImageFilter.GaussianBlur(0.7 * s)) if s > 0.05 else out


def print_frame(im: Image.Image, border: int, year: str = "") -> Image.Image:
    """A photo as a square-cornered colour print with a white border and, when given, an orange date stamp ('78)."""
    fr = Image.new("RGBA", (im.width + 2 * border, im.height + int(2.6 * border)), (250, 247, 238, 255))
    fr.paste(im.convert("RGB"), (border, border))
    if year:
        d = ImageDraw.Draw(fr)
        from foodfiles import cards as FC
        ft = FC.font("Inter-Bold.ttf", max(12, int(border * 0.9)))
        txt = "'" + str(year)[-2:] if str(year)[-2:].isdigit() else str(year)
        d.text((border + im.width - border * 0.6, border + im.height - border * 0.6), txt, font=ft, fill=(255, 140, 40, 230), anchor="rs")
    return fr
