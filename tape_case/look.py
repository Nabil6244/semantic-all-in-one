"""Everything drawn over the tape, as transparent 1920x1080 pictures: captions, name tags, notes, chapter labels, cards."""
from __future__ import annotations

import re
import textwrap
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
WHITE, INK, AMBER, RED, GREEN, GREY = "#FFFFFF", "#0E1116", "#F5B82E", "#E23B2E", "#3FA37A", "#A9B2BC"
FONTS = Path(__file__).parent / "fonts"
SWEARS = re.compile(r"\b\w*(?:fuck|shit|bitch|asshole|cunt)\w*", re.I)


@lru_cache(None)
def font(kind: str, size: int):
    return ImageFont.truetype(str(FONTS / {"anton": "Anton-Regular.ttf", "bold": "Inter-Bold.ttf", "semi": "Inter-SemiBold.ttf"}[kind]), size)


def clean(s: str) -> str:
    """Swears lose their vowel on screen; the sound stays as recorded."""
    return SWEARS.sub(lambda m: re.sub(r"(?i)(f)u(ck)|(sh)i(t)|(b)i(tch)|(a)s(shole)|(c)u(nt)",
                                       lambda k: "*".join(g for g in k.groups() if g), m.group(0)), s)


def width(s: str, f) -> float:
    return f.getlength(s)


def wrap(s: str, f, w: int) -> list:
    out, line = [], ""
    for word in s.split():
        t = (line + " " + word).strip()
        if line and width(t, f) > w:
            out.append(line)
            line = word
        else:
            line = t
    return out + ([line] if line else [])


def caption(d, words: list, now: int, who: str = "", narrator: bool = False) -> None:
    """One line low in the frame. Tape: the spoken word is amber and the speaker is named. Narrator: plain white."""
    f = font("semi", 44)
    words = [clean(w) for w in words]
    gap = width(" ", f)
    total = sum(width(w, f) for w in words) + gap * (len(words) - 1)
    x, y = (W - total) / 2, 948
    if who and not narrator:
        t = font("bold", 24)
        tw = width(who.upper(), t)
        d.rounded_rectangle([W / 2 - tw / 2 - 14, y - 48, W / 2 + tw / 2 + 14, y - 10], 5, fill=(14, 17, 22, 215))
        d.text((W / 2, y - 29), who.upper(), font=t, fill=AMBER, anchor="mm")
    for i, w in enumerate(words):
        d.text((x, y), w, font=f, fill=AMBER if (i == now and not narrator) else WHITE, stroke_width=4, stroke_fill="#000000")
        x += width(w, f) + gap


def source_line(d, s: str) -> None:
    """Where this picture comes from, small, all the time: the viewer (and YouTube) can see it is a record."""
    f = font("semi", 22)
    d.rectangle([40, 1030, 40 + width(s, f) + 24, 1062], fill=(0, 0, 0, 170))
    d.text((52, 1046), s, font=f, fill="#DDE2E8", anchor="lm")


def chapter(d, n: int, name: str) -> None:
    d.rectangle([110, 716, 118, 862], fill=AMBER)
    d.text((144, 716), f"PART {n}", font=font("bold", 30), fill=AMBER)
    d.text((142, 752), name.upper(), font=font("anton", 84), fill=WHITE)


def tag(d, s: str, kind: str = "fact") -> None:
    """A note over running tape, top left: fact (white) or clash (red: the record says something else)."""
    f = font("anton", 46)
    lines = wrap(clean(s).upper(), f, 900)
    y = 70
    for ln in lines:
        w = width(ln, f)
        d.rectangle([70, y, 70 + w + 40, y + 66], fill=RED if kind == "clash" else WHITE)
        d.text((90, y + 33), ln, font=f, fill=WHITE if kind == "clash" else INK, anchor="lm")
        y += 70


def clock(d, secs: float, label: str) -> None:
    s = max(0, int(secs))
    t = f"{s // 60}:{s % 60:02d}"
    d.rounded_rectangle([1480, 60, 1850, 190], 10, fill=(14, 17, 22, 225))
    d.text((1665, 104), t, font=font("anton", 62), fill=AMBER, anchor="mm")
    d.text((1665, 162), label.upper(), font=font("bold", 21), fill=WHITE, anchor="mm")


def _panel(d, box, head: str, color=INK):
    d.rounded_rectangle(box, 14, fill=(18, 22, 28, 240))
    d.text((box[0] + 40, box[1] + 34), head.upper(), font=font("bold", 28), fill=AMBER)


def card(img, c: dict, shown: int) -> None:
    """shown = how many of the card's lines are out yet (they arrive with the voice)."""
    d = ImageDraw.Draw(img)
    k = c["type"]
    if k == "versus":            # what they said | what the record shows
        rows = max(len(wrap(clean(c[x]), font("anton", 62), 740)[:5]) for x in ("said", "record"))
        top = 525 - (190 + rows * 82) // 2
        for i, (key, color) in enumerate((("said", WHITE), ("record", AMBER))):
            if i >= shown:
                break
            x = 110 + i * 870
            d.rounded_rectangle([x, top, x + 830, top + 160 + rows * 82], 14, fill=(18, 22, 28, 242))
            d.rectangle([x, top, x + 830, top + 12], fill=RED if i else GREY)
            d.text((x + 44, top + 46), c.get(key + "_label", ["WHAT WAS SAID", "WHAT THE RECORD SHOWS"][i]).upper(), font=font("bold", 28), fill=GREY)
            f = font("anton", 62)
            for j, ln in enumerate(wrap(clean(c[key]), f, 740)[:5]):
                d.text((x + 44, top + 104 + j * 82), ln, font=f, fill=color)
    elif k == "claims":          # the running list: statements, each still open / backed up / contradicted
        items = c["items"][:5]
        _panel(d, [260, 190, 1660, 270 + 122 * len(items)], c.get("title", "On the record so far"))
        for i, it in enumerate(items[:shown]):
            y = 270 + i * 122
            mark, col = {"no": ("CONTRADICTED", RED), "yes": ("BACKED UP", GREEN)}.get(it.get("state"), ("NOT CHECKED YET", GREY))
            d.text((300, y + 44), str(i + 1), font=font("anton", 56), fill=AMBER, anchor="lm")
            f = font("semi", 36)
            ls = wrap(clean(it["text"]), f, 850)[:2]
            for j, ln in enumerate(ls):
                d.text((366, y + 44 + (j - (len(ls) - 1) / 2) * 46), ln, font=f, fill=WHITE, anchor="lm")
            t = font("bold", 24)
            w = width(mark, t)
            d.rounded_rectangle([1610 - w - 32, y + 20, 1610, y + 68], 6, fill=col)
            d.text((1610 - w / 2 - 16, y + 44), mark, font=t, fill=WHITE, anchor="mm")
    elif k == "paper":           # the document itself, with the line that matters marked
        f = font("semi", 38)
        tall = 190 + sum(58 * len(wrap(ln, f, 1050)) + 14 for ln in c["lines"])
        top = max(60, 490 - tall // 2)
        d.rectangle([360, top, 1560, top + tall], fill="#F1EDE2")
        d.text((430, top + 50), c["title"], font=font("bold", 36), fill=INK)
        d.line([430, top + 110, 1490, top + 110], fill="#B9B3A3", width=2)
        y = top + 146
        for i, ln in enumerate(c["lines"]):
            for part in wrap(ln, f, 1050):
                if i == c.get("mark") and shown > 1:
                    d.rectangle([424, y - 4, 436 + width(part, f), y + 48], fill="#F7D560")
                d.text((430, y), part, font=f, fill=INK)
                y += 58
            y += 14
    elif k == "ruling":          # the outcome, one finding at a time
        items = c["items"][:5]
        _panel(d, [260, 190, 1660, 280 + 112 * len(items)], c.get("title", "What internal affairs decided"))
        for i, it in enumerate(items[:shown]):
            y = 280 + i * 112
            col = RED if it.get("bad", True) else GREEN
            d.text((300, y + 40), clean(it["text"]), font=font("semi", 38), fill=WHITE, anchor="lm")
            f = font("anton", 42)
            d.text((1620, y + 40), it["result"].upper(), font=f, fill=col, anchor="rm")
    elif k == "days":            # two dates and the time between them
        d.rounded_rectangle([200, 330, 1720, 740], 14, fill=(18, 22, 28, 242))
        d.line([360, 560, 1560, 560], fill=GREY, width=6)
        for i, x in enumerate((360, 1560)):
            if i < shown:
                p = c["points"][i]
                d.ellipse([x - 16, 544, x + 16, 576], fill=AMBER)
                d.text((x, 510), p[0], font=font("bold", 34), fill=WHITE, anchor="mm")
                for j, ln in enumerate(textwrap.wrap(p[1], 20)[:2]):
                    d.text((x, 618 + 42 * j), ln, font=font("semi", 32), fill=GREY, anchor="mm")
        if shown > 1:
            d.text((960, 480), c["between"].upper(), font=font("anton", 76), fill=AMBER, anchor="mm")
    elif k == "question":
        f = font("anton", 78)
        ls = wrap(c["text"].upper(), f, 1400)
        for i, ln in enumerate(ls):
            d.text((W / 2, 430 + (i - (len(ls) - 1) / 2) * 104), ln, font=f, fill=WHITE, anchor="mm", stroke_width=3, stroke_fill="#000")


def card_lines(c: dict) -> int:
    return {"versus": 2, "claims": len(c.get("items", [])[:5]), "ruling": len(c.get("items", [])[:5]), "paper": 2, "days": 2}.get(c["type"], 1)


def tape_plate(label: str, who: str) -> Image.Image:
    """The picture for an interview that exists only as sound."""
    img = Image.new("RGB", (W, H), "#0B0E12")
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([260, 250, 1660, 790], 18, fill="#151A21", outline="#2B333D", width=2)
    d.ellipse([310, 304, 334, 328], fill=RED)
    d.text((352, 316), "AUDIO RECORDING", font=font("bold", 28), fill=RED, anchor="lm")
    d.text((310, 386), who, font=font("anton", 60), fill=WHITE, anchor="lm")
    d.text((310, 444), label, font=font("semi", 30), fill=GREY, anchor="lm")
    return img


def thumbnail(frame: Path, words: str, red: str, out: Path, side: str = "right", face=None) -> Path:
    """A real frame of the tape, 2-4 words, one arrow to the face. `red` = the words drawn in red."""
    img = Image.open(frame).convert("RGB")
    r = max(1280 / img.width, 720 / img.height)
    img = img.resize((round(img.width * r), round(img.height * r)), Image.LANCZOS)
    x0, y0 = (img.width - 1280) // 2, (img.height - 720) // 2
    img = img.crop((x0, y0, x0 + 1280, y0 + 720))
    shade = Image.new("L", (1280, 1))
    shade.putdata([int(190 * max(0, (x if side == "right" else 1279 - x) - 560) / 720) for x in range(1280)])
    img.paste(Image.new("RGB", img.size, "#05070A"), (0, 0), shade.resize(img.size))
    d = ImageDraw.Draw(img)
    cx, size = (950 if side == "right" else 330), 150
    lines = words.upper().split("|")
    while size > 60 and max(width(x, font("anton", size)) for x in lines) > 580:
        size -= 4
    f = font("anton", size)
    y = 340 - (len(lines) - 1) * size * 0.6
    for ln in lines:
        d.text((cx, y), clean(ln).upper(), font=f, fill=RED if ln.strip().lower() == red.strip().lower() else WHITE, anchor="mm", stroke_width=9, stroke_fill="#000")
        y += size * 1.2
    if face:                     # one curved arrow that stops short of the face
        fx, fy = face
        x0, y0 = (cx - 60 if side == "right" else cx + 60), min(660, y + 20)
        mx, my = (x0 + fx) / 2, max(y0, fy) + 60
        pts = [((1 - t) ** 2 * x0 + 2 * t * (1 - t) * mx + t * t * fx, (1 - t) ** 2 * y0 + 2 * t * (1 - t) * my + t * t * fy) for t in [k / 60 for k in range(61)]]
        keep = [p for p in pts if (p[0] - fx) ** 2 + (p[1] - fy) ** 2 > 105 ** 2] or pts[:40]
        ex, ey = keep[-1]
        n = ((fx - ex) ** 2 + (fy - ey) ** 2) ** 0.5 or 1
        ux, uy = (fx - ex) / n, (fy - ey) / n
        head = [(ex + ux * 46, ey + uy * 46), (ex - uy * 34, ey + ux * 34), (ex + uy * 34, ey - ux * 34)]
        for col, grow in (("#000000", 8), (RED, 0)):
            d.line(keep, fill=col, width=18 + grow * 2, joint="curve")
            d.polygon(head, fill=col, outline=col, width=grow)
    img.save(out, quality=94)
    return out
