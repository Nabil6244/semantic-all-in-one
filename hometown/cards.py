"""Hometown Countdown cards, drawn frame by frame (PIL) on Food Files' card drawer (foodfiles/cards.py FoodDrawer), so the
fonts, the rubber stamp, the framed photo, the credit line and the Ken Burns code are shared, not copied.

Every card is one full-screen shot; the Hybrid engine shows it as a footage beat. Card kinds (shot["kind"]):
  ht_item       #N item card: a small NUMBER label, the big numeral, the item's name in a coloured bar, the town under it and
                a row of progress dots (where this item sits in the countdown), over the item's own photo
  ht_timeline   dark textured board, a title with an underline, years on a line with dots, a caption under each year and
                taped photos above them
  ht_law        a document page: the rule typed in, its key words highlighted, then a rubber stamp
  ht_thenvsnow  old photo left (archival treatment), today right, a wipe between, THEN / NOW bars
  ht_archive    one real old photo as a faded 1970s print with its year, for nostalgia items
  ht_stat       one big number counting up (value_from -> value_to) over a blurred, darkened photo, its unit and a caption
  ht_headline   an old newspaper clipping: masthead, date, the headline typed in and a photo, slid in at an angle
Every card builds piece by piece and drifts, so no frame is ever still."""
from __future__ import annotations

import re

from PIL import Image, ImageDraw

from foodfiles import cards as FC
from foodfiles.cards import FoodDrawer, clamp, ease, ease_out, back, fit_font, font, wrap
from prepper_host import render as R

from . import look as L

TITLE = "Anton-Regular.ttf"
BODY = "Inter-Bold.ttf"
SEMI = "Inter-SemiBold.ttf"
HAND = "Kalam-Bold.ttf"
KINDS = ("ht_item", "ht_timeline", "ht_law", "ht_thenvsnow", "ht_archive", "ht_stat", "ht_headline")

_CACHE: dict = {}


def tracked(d, xy, text, ft, fill, spacing):
    """Letter-spaced small caps (the NUMBER label)."""
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=ft, fill=fill, anchor="ls")
        x += d.textlength(ch, font=ft) + spacing
    return x


def highlight_words(text):
    """'Owners may not [dig a well] here' -> [(word, highlighted), ...]."""
    out, on = [], False
    for tok in re.findall(r"\[|\]|[^\s\[\]]+", str(text or "")):
        if tok == "[":
            on = True
        elif tok == "]":
            on = False
        else:
            out.append((tok, on))
    return out


class HometownDrawer(FoodDrawer):
    """FoodDrawer with the Hometown Countdown cards. Its own kinds draw their whole frame; anything else is Food Files'."""

    def __init__(self, spec, assets):
        super().__init__(spec, assets)
        self.brand = spec.get("brand", "")

    def frame(self, shot, t):
        if shot["kind"] not in KINDS:
            return super().frame(shot, t)
        tl, dur = t - shot["t0"], max(0.1, shot["t1"] - shot["t0"])
        f = clamp(tl / dur)
        base = getattr(self, "b_" + shot["kind"][3:])(shot, f)
        lay = Image.new("RGBA", self.size, (0, 0, 0, 0))
        getattr(self, "c_" + shot["kind"])(lay, shot, t, tl, f)
        z = 1.0 + 0.02 * ease(f)                      # the card layer drifts in a touch
        W, H = self.size
        w, h = W / z, H / z
        lay = lay.transform(self.size, Image.EXTENT, ((W - w) / 2, (H - h) / 2, (W + w) / 2, (H + h) / 2), Image.BILINEAR)
        base.alpha_composite(lay)
        credit = (shot.get("card") or {}).get("credit")
        if credit:
            self.source(base, credit, tl)
        return base.convert("RGB")

    # ---------------------------------------------------------------- pictures
    def photo(self, key, size, archival=False):
        """The picture for `key` covering `size` (12 % headroom for the Ken Burns), archival-treated when asked; None = no picture."""
        p = self.pic_path(key)
        if not p:
            return None
        k = ("ht", p, size, bool(archival))
        if k not in _CACHE:
            im = R.cover(Image.open(p).convert("RGB"), (round(size[0] * 1.12), round(size[1] * 1.12)))
            _CACHE[k] = L.archival(im) if archival else im
        return _CACHE[k]

    def board(self, seed=7, tone=L.NIGHT):
        k = ("board", self.size, seed, tone)
        if k not in _CACHE:
            _CACHE[k] = L.texture(self.size, seed, tone).convert("RGBA")
        return _CACHE[k].copy()

    def placeholder(self, size, text="PHOTO"):
        im = Image.new("RGBA", size, (58, 62, 72, 255))
        d = ImageDraw.Draw(im)
        d.text((size[0] / 2, size[1] / 2), text, font=font(TITLE, size[1] * 0.12), fill=(120, 124, 134, 255), anchor="mm")
        return im

    # ---------------------------------------------------------------- backgrounds
    def b_item(self, shot, f):
        c = shot["card"]
        src = self.photo(c.get("pic"), self.size, c.get("archival"))
        if src is None:
            base = self.board(11, (28, 34, 52))
        else:
            base = R.kenburns(src, self.size, c.get("move", "push_in"), f).convert("RGBA")
        k = ("itemshade", self.size)
        if k not in _CACHE:      # dark on the left (the number and the name sit there), clear on the right
            import numpy as np
            W, H = self.size
            x = np.linspace(1, 0, W, dtype="float32") ** 1.6
            y = np.linspace(0, 1, H, dtype="float32") ** 3
            a = np.clip(x[None, :] * 215 + y[:, None] * 120, 0, 225).astype("uint8")
            sh = Image.new("RGBA", self.size, (8, 10, 16, 255))
            sh.putalpha(Image.fromarray(a, "L"))
            _CACHE[k] = sh
        base.alpha_composite(_CACHE[k])
        return base

    def b_timeline(self, shot, f):
        return self.board(7)

    def b_law(self, shot, f):
        return self.board(5, (22, 30, 46))

    def b_thenvsnow(self, shot, f):
        return Image.new("RGBA", self.size, L.INK + (255,))

    def b_archive(self, shot, f):
        return self.board(9, (46, 34, 26))

    def b_stat(self, shot, f):
        c = shot["card"]
        src = self.photo(c.get("pic"), self.size)
        if src is None:
            return self.board(13, (30, 22, 40))
        k = ("statbg", id(src), self.size)
        if k not in _CACHE:
            from PIL import ImageEnhance, ImageFilter
            im = ImageEnhance.Brightness(src.filter(ImageFilter.GaussianBlur(18))).enhance(0.42)
            _CACHE[k] = im
        return R.kenburns(_CACHE[k], self.size, "push_in", f).convert("RGBA")

    def b_headline(self, shot, f):
        return self.board(3, (34, 30, 28))

    # ---------------------------------------------------------------- #N item card
    def c_ht_item(self, lay, shot, t, tl, f):
        W, H, u = self.W, self.H, self.u
        c = shot["card"]
        d = ImageDraw.Draw(lay)
        x0 = W * 0.07
        a = ease_out(clamp((tl - 0.05) / 0.3))
        if a > 0:
            tracked(d, (x0 - 40 * u * (1 - a), H * 0.24), "NUMBER", font(BODY, 34 * u), L.GOLD + (int(255 * a),), 9 * u)
        num = str(c.get("num", ""))
        nr = back(clamp((tl - 0.18) / 0.4))
        if nr > 0.02 and num:
            nft = font(TITLE, 360 * u)
            k = ("num", num, self.size)
            if k not in _CACHE:
                tmp = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
                bw = int(tmp.textlength(num, font=nft) + 40 * u)
                img = Image.new("RGBA", (bw, int(400 * u)), (0, 0, 0, 0))
                di = ImageDraw.Draw(img)
                di.text((16 * u, 12 * u), num, font=nft, fill=(0, 0, 0, 150), anchor="lt")
                di.text((4 * u, 0), num, font=nft, fill=L.WHITE + (255,), anchor="lt")
                _CACHE[k] = img
            img = _CACHE[k]
            R.paste_scaled(lay, img, x0 + img.width / 2 - 8 * u, H * 0.27 + img.height / 2, 0.75 + 0.25 * nr, clamp(nr))
        name = str(c.get("name", "")).upper()
        if name:
            ba = ease_out(clamp((tl - 0.5) / 0.4))
            ft = fit_font(d, name, TITLE, 84 * u, W * 0.62)
            tw = d.textlength(name, font=ft)
            by, bh = H * 0.665, ft.size * 1.25
            bw = (tw + 56 * u) * ba
            if bw > 2:
                d.rectangle((x0 - 28 * u, by, x0 - 28 * u + bw, by + bh), fill=L.ACCENT + (255,))
                txt = Image.new("RGBA", (int(tw + 4), int(bh)), (0, 0, 0, 0))
                ImageDraw.Draw(txt).text((0, bh / 2), name, font=ft, fill=L.WHITE + (255,), anchor="lm")
                lay.alpha_composite(txt.crop((0, 0, max(1, int(bw - 28 * u)), int(bh))), (int(x0), int(by)))
            place = str(c.get("place", "")).upper()
            if c.get("year"):
                place = f"{place}  ·  {c['year']}" if place else str(c["year"])
            pa = clamp((tl - 0.85) / 0.3)
            if place and pa > 0:
                py = by + bh + 44 * u
                self.pin(lay, x0 + 6 * u, py - 10 * u, pa * 0.8)
                d.text((x0 + 40 * u, py), place, font=font(BODY, 32 * u), fill=L.CHALK + (int(255 * pa),), anchor="lm")
        total, pos = int(c.get("total") or 0), int(c.get("pos") or 0)
        if total > 1:
            r, gap = 11 * u, 44 * u
            gap = min(gap, (W * 0.86) / max(1, total))
            y = H * 0.905
            for j in range(total):
                da = clamp((tl - 0.65 - 0.035 * j) / 0.2)
                if da <= 0:
                    continue
                x = x0 + j * gap
                if j == pos - 1:
                    rr = r * (1.45 + 0.12 * abs(((tl * 2.2) % 2) - 1))
                    d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=L.GOLD + (int(255 * da),))
                elif j < pos - 1:
                    d.ellipse((x - r, y - r, x + r, y + r), fill=L.CHALK + (int(200 * da),))
                else:
                    d.ellipse((x - r, y - r, x + r, y + r), outline=L.CHALK + (int(200 * da),), width=max(2, int(3 * u)))

    # ---------------------------------------------------------------- timeline
    def taped(self, key, box, tilt, seed):
        """A photo as a white-bordered print with two strips of tape across its top corners."""
        p = self.pic_path(key)
        k = ("taped", p, int(box[0]), int(box[1]), tilt)
        if k in _CACHE:
            return _CACHE[k]
        u = self.u
        if p:
            src = Image.open(p).convert("RGB")
            s = min(box[0] / src.width, box[1] / src.height)
            im = src.resize((max(1, int(src.width * s)), max(1, int(src.height * s))), Image.LANCZOS)
        else:
            im = self.placeholder((int(box[0]), int(box[1] * 0.75))).convert("RGB")
        b = int(12 * u)
        fr = Image.new("RGBA", (im.width + 2 * b, im.height + 2 * b), (250, 248, 240, 255))
        fr.paste(im, (b, b))
        tw, th = int(fr.width * 0.30), int(30 * u)
        canvas = Image.new("RGBA", (fr.width + tw, fr.height + th), (0, 0, 0, 0))
        canvas.alpha_composite(fr, (tw // 2, th // 2))
        for sx, rot in ((0, 32), (fr.width, -32)):
            strip = Image.new("RGBA", (tw, th), (236, 224, 190, 190))
            strip = strip.rotate(rot if seed % 2 else -rot, expand=True, resample=Image.BICUBIC)
            canvas.alpha_composite(strip, (max(0, min(canvas.width - strip.width, sx + tw // 2 - strip.width // 2)), 0))
        out = R.shadowed(canvas, int(12 * u)).rotate(tilt, expand=True, resample=Image.BICUBIC)
        _CACHE[k] = out
        return out

    def c_ht_timeline(self, lay, shot, t, tl, f):
        W, H, u = self.W, self.H, self.u
        c = shot["card"]
        d = ImageDraw.Draw(lay)
        title = str(c.get("title", "")).upper()
        x0, ty = W * 0.07, H * 0.075
        ta = ease_out(clamp(tl / 0.35))
        if title:
            ft = fit_font(d, title, TITLE, 78 * u, W * 0.86)
            d.text((x0, ty + 30 * u * (1 - ta)), title, font=ft, fill=L.CHALK + (int(255 * ta),), anchor="lt")
            tw = d.textlength(title, font=ft)
            ua = ease_out(clamp((tl - 0.25) / 0.5))
            uy = ty + ft.size * 1.18
            d.rectangle((x0, uy, x0 + tw * ua, uy + 8 * u), fill=L.GOLD + (255,))
        items = list(c.get("items") or [])[:6]
        n = max(1, len(items))
        ly = H * 0.71
        lx0, lx1 = W * 0.06, W * 0.94
        la = ease(clamp((tl - 0.3) / 0.8))
        d.line((lx0, ly, lx0 + (lx1 - lx0) * la, ly), fill=L.CHALK + (210,), width=max(3, int(5 * u)))
        colw = (lx1 - lx0) / n
        for j, it in enumerate(items):
            a = clamp((tl - float(it.get("at", 1.0))) / 0.35)
            if a <= 0:
                continue
            x = lx0 + colw * (j + 0.5)
            r = 15 * u * back(a)
            d.ellipse((x - r, ly - r, x + r, ly + r), fill=L.GOLD + (255,), outline=L.INK + (255,), width=max(2, int(3 * u)))
            year = str(it.get("year", ""))
            yft = fit_font(d, year, TITLE, 64 * u, colw * 0.92)
            d.text((x, ly - 30 * u - 14 * u * (1 - ease_out(a))), year, font=yft, fill=L.WHITE + (int(255 * a),), anchor="ms")
            cap = str(it.get("text", ""))
            if cap:
                cft = font(SEMI, 27 * u)
                yy = ly + 34 * u
                for line in wrap(d, cap, cft, colw * 0.9)[:3]:
                    d.text((x, yy), line, font=cft, fill=L.CHALK + (int(235 * a),), anchor="mt")
                    yy += cft.size * 1.22
            if it.get("pic"):
                box = (min(colw * 0.82, W * 0.26), H * 0.30)
                img = self.taped(it["pic"], box, (-4 if j % 2 else 3), j)
                pa = back(clamp((tl - float(it.get("at", 1.0)) - 0.1) / 0.45))
                R.paste_scaled(lay, img, x, H * 0.43 - 40 * u * (1 - pa), (0.85 + 0.15 * pa) * (1 + 0.025 * ease(f)), clamp(pa))

    # ---------------------------------------------------------------- law / document card
    def c_ht_law(self, lay, shot, t, tl, f):
        W, H, u = self.W, self.H, self.u
        c = shot["card"]
        dur = max(0.1, shot["t1"] - shot["t0"])
        pw, ph = W * 0.56, H * 0.80
        cx, cy = W * 0.5, H * 0.53
        r = ease_out(clamp(tl / 0.45))
        k = ("paper", self.size)
        if k not in _CACHE:
            im = Image.new("RGBA", (int(pw), int(ph)), L.PAPER + (255,))
            dd = ImageDraw.Draw(im)
            for yy in range(int(150 * u), int(ph), int(46 * u)):      # faint ruled lines
                dd.line((50 * u, yy, pw - 50 * u, yy), fill=(226, 220, 204, 255), width=1)
            _CACHE[k] = R.shadowed(im, int(18 * u))
        sheet = _CACHE[k]
        R.paste_scaled(lay, sheet, cx, cy + 120 * u * (1 - r), 1.0, clamp(r * 1.5))
        if r < 0.7:
            return
        d = ImageDraw.Draw(lay)
        left, top = cx - pw / 2 + 64 * u, cy - ph / 2 + 50 * u
        inner = pw - 128 * u
        head = str(c.get("header", "")).upper()
        if head:
            d.text((cx, top), head, font=fit_font(d, head, BODY, 26 * u, inner), fill=(120, 110, 96, 255), anchor="mt")
        sec = str(c.get("section", "")).upper()
        y = top + 46 * u
        if sec:
            sft = fit_font(d, sec, TITLE, 64 * u, inner)
            d.text((cx, y), sec, font=sft, fill=L.INK + (255,), anchor="mt")
            y += sft.size * 1.25
        d.line((left, y, left + inner, y), fill=L.INK + (255,), width=max(2, int(3 * u)))
        y += 34 * u
        words = highlight_words(c.get("text", ""))
        bft = font(SEMI, 50 * u)
        type_t0, type_t1 = 0.6, 0.6 + dur * 0.36
        shown = int(len(words) * clamp((tl - type_t0) / max(0.1, type_t1 - type_t0)))
        hl = ease(clamp((tl - type_t1 - 0.15) / 0.55))
        lines, cur, cw = [], [], 0.0
        space = d.textlength(" ", font=bft)
        for w, on in words:
            ww = d.textlength(w, font=bft)
            if cur and cw + space + ww > inner:
                lines.append(cur)
                cur, cw = [], 0.0
            cur.append((w, on, ww))
            cw += (space if len(cur) > 1 else 0) + ww
        if cur:
            lines.append(cur)
        lh = bft.size * 1.45
        n = 0
        for line in lines[:9]:
            x = left
            for w, on, ww in line:
                if n >= shown:
                    break
                if on and hl > 0:
                    d.rectangle((x - 4 * u, y + 2 * u, x + (ww + space) * hl, y + bft.size * 1.18), fill=L.HIGHLIGHT + (235,))
                d.text((x, y + bft.size * 0.92), w, font=bft, fill=L.INK + (255,), anchor="ls")
                x += ww + space
                n += 1
            y += lh
        stamp = str(c.get("stamp", "")).upper()
        at = type_t1 + 0.9
        sa = clamp((tl - at) / 0.18)
        if stamp and sa > 0:
            im = FC.stamp_image(stamp, int(104 * u), L.STAMP_RED)
            scale = 1.0 + 1.3 * (1 - ease_out(sa))
            shake = 0.0
            if sa >= 1:
                import math
                shake = math.sin((tl - at) * 60) * 6 * u * max(0.0, 1 - (tl - at) / 0.3)
            R.paste_scaled(lay, im, cx + pw * 0.26 + shake, cy + ph * 0.30, scale, clamp(sa * 1.4))

    # ---------------------------------------------------------------- then vs now
    def c_ht_thenvsnow(self, lay, shot, t, tl, f):
        W, H, u = self.W, self.H, self.u
        c = shot["card"]
        half = (W // 2, H)
        wipe = ease(clamp((tl - 0.9) / 0.7))
        for j, side in enumerate(("then", "now")):
            s = c.get(side) or {}
            src = self.photo(s.get("pic"), half, archival=(j == 0 and c.get("archival", True)))
            if src is None:
                im = self.placeholder(half, "THEN" if j == 0 else "TODAY")
            else:
                im = R.kenburns(src, half, "pan_right" if j == 0 else "push_in", f).convert("RGBA")
            if j == 0:
                a = ease_out(clamp(tl / 0.4))
                R.paste_scaled(lay, im, W / 4, H / 2, 1.0, a)
            elif wipe > 0:
                m = Image.new("L", half, 0)
                ImageDraw.Draw(m).rectangle((0, 0, int(half[0] * wipe), H), fill=255)
                im = im.copy()
                im.putalpha(m)
                lay.alpha_composite(im, (W // 2, 0))
        d = ImageDraw.Draw(lay)
        if wipe > 0:
            x = W / 2 + (W / 2) * wipe if wipe < 1 else W / 2
            d.rectangle((W / 2 - 4 * u, 0, W / 2 + 4 * u, H), fill=L.WHITE + (255,))
            if wipe < 1:
                d.rectangle((x - 3 * u, 0, x + 3 * u, H), fill=L.GOLD + (255,))
        for j, side in enumerate(("then", "now")):
            s = c.get(side) or {}
            a = ease_out(clamp((tl - (0.35 if j == 0 else 1.5)) / 0.35))
            if a <= 0:
                continue
            lab = ("THEN" if j == 0 else "NOW") + (f"  ·  {s['year']}" if s.get("year") else "")
            ft = font(TITLE, 54 * u)
            tw = d.textlength(lab, font=ft)
            bx = (W * 0.04) if j == 0 else (W * 0.54)
            by = H * 0.82 + 60 * u * (1 - a)
            fg, bg = ((L.INK, L.GOLD) if j == 0 else (L.WHITE, L.ACCENT))
            d.rectangle((bx, by, bx + tw + 48 * u, by + 80 * u), fill=bg + (int(255 * a),))
            d.text((bx + 24 * u, by + 40 * u), lab, font=ft, fill=fg + (int(255 * a),), anchor="lm")
            cap = str(s.get("caption", ""))
            if cap:
                cft = fit_font(d, cap, BODY, 32 * u, W * 0.42)
                d.text((bx + 4 * u, by - 18 * u), cap, font=cft, fill=L.WHITE + (int(240 * a),), anchor="ls", stroke_width=int(3 * u), stroke_fill=(0, 0, 0, int(200 * a)))
        title = str(c.get("title", "")).upper()
        if title:
            ta = back(clamp((tl - 0.1) / 0.4))
            ft = fit_font(d, title, TITLE, 62 * u, W * 0.7)
            p = Image.new("RGBA", (int(W * 0.8), int(110 * u)), (0, 0, 0, 0))
            FC.pill(ImageDraw.Draw(p), (p.width / 2, p.height / 2), title, ft, L.WHITE, L.INK + (235,), radius=0.15)
            R.paste_scaled(lay, p, W / 2, 80 * u, 0.85 + 0.15 * ta, clamp(ta))

    # ---------------------------------------------------------------- archival photo
    def c_ht_archive(self, lay, shot, t, tl, f):
        W, H, u = self.W, self.H, self.u
        c = shot["card"]
        p = self.pic_path(c.get("pic"))
        k = ("print", p, str(c.get("year", "")), self.size)
        if k not in _CACHE:
            box = (W * 0.62, H * 0.64)
            if p:
                src = Image.open(p).convert("RGB")
                s = min(box[0] / src.width, box[1] / src.height)
                im = L.archival(src.resize((max(1, int(src.width * s)), max(1, int(src.height * s))), Image.LANCZOS))
            else:
                im = self.placeholder((int(box[0]), int(box[1]))).convert("RGB")
            pr = L.print_frame(im, int(22 * u), str(c.get("year", "")))
            _CACHE[k] = R.shadowed(pr, int(20 * u)).rotate(-2.5, expand=True, resample=Image.BICUBIC)
        img = _CACHE[k]
        a = back(clamp(tl / 0.5))
        R.paste_scaled(lay, img, W / 2, H * 0.45 - 50 * u * (1 - a), (0.9 + 0.1 * a) * (1 + 0.04 * ease(f)), clamp(a))
        cap = " · ".join(x for x in (str(c.get("year", "")), str(c.get("caption", ""))) if x)
        ca = clamp((tl - 0.7) / 0.4)
        if cap and ca > 0:
            d = ImageDraw.Draw(lay)
            ft = fit_font(d, cap, HAND, 56 * u, W * 0.8)
            d.text((W / 2, H * 0.91), cap, font=ft, fill=L.CHALK + (int(255 * ca),), anchor="mm")


    # ---------------------------------------------------------------- big number
    def c_ht_stat(self, lay, shot, t, tl, f):
        W, H, u = self.W, self.H, self.u
        c = shot["card"]
        d = ImageDraw.Draw(lay)
        a, b = float(c.get("from") or 0), float(c.get("to") or 0)
        run = clamp((tl - 0.3) / max(0.8, min(2.2, (shot["t1"] - shot["t0"]) * 0.45)))
        v = a + (b - a) * ease_out(run)
        dec = int(c.get("decimals") or 0)
        txt = f"{c.get('prefix', '')}{v:,.{dec}f}{c.get('suffix', '')}"
        pop = back(clamp(tl / 0.45))
        ft = fit_font(d, f"{c.get('prefix', '')}{b:,.{dec}f}{c.get('suffix', '')}", TITLE, 300 * u, W * 0.82)
        size = max(8, int(ft.size * (0.75 + 0.25 * pop)))
        ft = font(TITLE, size)
        cy = H * 0.46
        d.text((W / 2 + 6 * u, cy + 8 * u), txt, font=ft, fill=(0, 0, 0, int(140 * clamp(pop))), anchor="mm")
        d.text((W / 2, cy), txt, font=ft, fill=L.CHALK + (int(255 * clamp(pop)),), anchor="mm")
        if run >= 1.0:                                     # a flash of the accent as the count lands
            g = clamp(1 - (tl - 0.3 - max(0.8, min(2.2, (shot["t1"] - shot["t0"]) * 0.45))) / 0.35)
            if g > 0:
                d.text((W / 2, cy), txt, font=ft, fill=L.ACCENT + (int(200 * g),), anchor="mm")
        unit = str(c.get("unit") or "")
        ua = clamp((tl - 0.5) / 0.35)
        if unit and ua > 0:
            uf = fit_font(d, unit.upper(), BODY, 52 * u, W * 0.7)
            w = d.textlength(unit.upper(), font=uf) + 60 * u
            y = cy + ft.size * 0.62
            d.rounded_rectangle((W / 2 - w / 2 * ua, y, W / 2 + w / 2 * ua, y + 84 * u), radius=int(8 * u), fill=L.ACCENT + (255,))
            if ua >= 1:
                d.text((W / 2, y + 42 * u), unit.upper(), font=uf, fill=(255, 255, 255, 255), anchor="mm")
        cap = str(c.get("caption") or "")
        ca = clamp((tl - 1.0) / 0.4)
        if cap and ca > 0:
            cf = fit_font(d, cap, SEMI, 46 * u, W * 0.78)
            d.text((W / 2, H * 0.86 + 20 * u * (1 - ca)), cap, font=cf, fill=L.CHALK + (int(230 * ca),), anchor="mm")

    # ---------------------------------------------------------------- newspaper clipping
    def c_ht_headline(self, lay, shot, t, tl, f):
        W, H, u = self.W, self.H, self.u
        c = shot["card"]
        k = ("clip", self.size, c.get("masthead"), c.get("date"), self.pic_path(c.get("pic")))
        pw, ph = int(W * 0.56), int(H * 0.80)
        if k not in _CACHE:
            import numpy as np
            rng = np.random.default_rng(5)
            paper = np.full((ph, pw, 3), L.PAPER, dtype="float32") * np.array([0.97, 0.94, 0.86], dtype="float32")
            paper += rng.normal(0, 5, (ph, pw, 1)).astype("float32")
            yy, xx = np.mgrid[0:ph, 0:pw].astype("float32")
            edge = np.minimum.reduce([xx, yy, pw - 1 - xx, ph - 1 - yy]) / (0.08 * pw)
            paper *= (0.86 + 0.14 * np.clip(edge, 0, 1))[..., None]
            im = Image.fromarray(np.clip(paper, 0, 255).astype("uint8"), "RGB").convert("RGBA")
            d = ImageDraw.Draw(im)
            m = 36 * u
            mf = fit_font(d, str(c.get("masthead") or "THE HOMETOWN HERALD"), "Anton-Regular.ttf", 92 * u, pw - 2 * m)
            d.text((pw / 2, m + 50 * u), str(c.get("masthead") or "THE HOMETOWN HERALD"), font=mf, fill=(26, 24, 22, 255), anchor="mm")
            y = m + 112 * u
            d.line((m, y, pw - m, y), fill=(26, 24, 22, 255), width=max(1, int(4 * u)))
            df = font(SEMI, 26 * u)
            d.text((m, y + 26 * u), str(c.get("date") or ""), font=df, fill=(60, 56, 50, 255), anchor="lm")
            d.text((pw - m, y + 26 * u), "PRICE 10 CENTS", font=df, fill=(60, 56, 50, 255), anchor="rm")
            d.line((m, y + 50 * u, pw - m, y + 50 * u), fill=(26, 24, 22, 255), width=max(1, int(2 * u)))
            p = self.pic_path(c.get("pic"))
            if p:
                box = (int(pw - 2 * m), int(ph * 0.36))
                ph_im = L.archival(R.cover(Image.open(p).convert("RGB"), box), 0.8).convert("L").convert("RGBA")
                im.alpha_composite(ph_im, (int(m), int(ph - m - box[1] - 40 * u)))
            _CACHE[k] = im
        paper = _CACHE[k].copy()
        d = ImageDraw.Draw(paper)
        head = str(c.get("headline") or "")
        n = int(len(head) * clamp((tl - 0.6) / max(0.6, min(1.8, len(head) / 28))))
        m = 36 * u
        hf = fit_font(d, "W" * 9, TITLE, 96 * u, pw - 2 * m)
        lines = wrap(d, head.upper(), hf, pw - 2 * m)[:3]
        y, left = m + 200 * u, n
        for ln in lines:
            part = ln[:max(0, left)]
            left -= len(ln) + 1
            if part:
                d.text((pw / 2, y), part, font=hf, fill=(18, 16, 14, 255), anchor="mt")
            y += hf.size * 1.08
        a = ease_out(clamp(tl / 0.6))
        rot = -4 + 2.5 * a
        img = R.shadowed(paper, int(24 * u)).rotate(rot, expand=True, resample=Image.BICUBIC)
        R.paste_scaled(lay, img, W / 2 + W * 0.45 * (1 - a), H / 2, 0.96 + 0.06 * ease(f), clamp(a * 1.5))
