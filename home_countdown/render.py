"""Home Countdown renderer: the Prepper Host drawer (host / split / pip, Ken Burns, subscribe) + the countdown templates.

New shot kinds
  rank     the house's front photo pushes in, a big tilted "#7" sticker slams on, the town slides in under it
  map      lower-48 map (or the one state for AK / HI): the camera flies to the state, it fills gold, a pin drops on the house
  price    blurred photo, "ASKING PRICE" chip, the price counts up and slams (green), price per sq ft under it
  facts    photo left, dark panel right: BEDS / BATHS / SQ FT / LOT / BUILT rows pop in and count up
  tour     a listing photo with a camera move; feature chips pop in along the bottom on the house's first tour shot
  ppsf     price-per-square-foot bars of every house in the video, this house in gold
  montage  fast photo cuts with price tags (the hook)
  board    the final ranking board, #N .. #1, photo thumbs, town, price
Over the house shots: the corner #N badge and a price + town lower third (not over the cards that already say it).
"""
import gzip
import json
import math
import os
import subprocess
import tempfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from prepper_host import render as ph
from prepper_host.render import (Drawer, Stopped, back, clamp, cover, ease, ease_out, font, headroom, kenburns, load,
                                 paste_scaled, rounded, shadowed, voice_envelope)

ROOT = Path(__file__).resolve().parents[1]
GOLD, GREEN, NAVY, INK, WHITE, GREY = (255, 196, 0), (46, 204, 113), (12, 20, 36), (10, 10, 12), (255, 255, 255), (150, 158, 170)
RED = (232, 52, 52)
HEAVY, BOLD = "Outfit-ExtraBold.ttf", "Inter-Bold.ttf"
CARDS = ("rank", "map", "price", "facts", "ppsf", "board", "street", "listing", "history", "quote", "rent", "town", "climate",
         "grid", "end")
DGREEN, YELLOW = (18, 64, 44), (255, 214, 10)
# effects: none of the banned sounds (whoosh_010, impact_08, transition_02, impact 009/015/021/026)
SFX = {"whoosh": ("whoosh/whoosh_004.opus", -21.0), "swish": ("whoosh/whoosh_002.opus", -23.0),
       "tick": ("ui/ui_003.opus", -21.0), "pop": ("ui/ui_005.opus", -21.0), "slam": ("impact/impact_012.opus", -19.0),
       "cash": ("ui/ui_confirm_01.opus", -20.0), "pin": ("ui/ui_ping_01.opus", -21.0), "riser": ("riser/riser_001.opus", -25.0),
       "chapter": ("whoosh/whoosh_005.opus", -20.0), "end": ("impact/impact_005.opus", -21.0)}
MUSIC = ("motivation/inspired.opus", "motivation/heroic_age.opus", "motivation/dreams_become_real.opus")


# ------------------------------------------------------------------ US map
_STATES = None


def states():
    """postal -> list of rings [(lon, lat), ...] for the 50 states + DC."""
    global _STATES
    if _STATES is None:
        d = json.load(gzip.open(ROOT / "map_scene" / "data" / "admin1.json.gz"))
        out = {}
        for f in d["features"]:
            if f.get("iso") != "USA" or not f.get("postal"):
                continue
            g = f["g"]
            polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
            out[f["postal"]] = [ring for poly in polys for ring in poly[:1]]
        _STATES = out
    return _STATES


def proj(lon, lat):
    """A simple Albers-like look: x squeezed by cos(lat), lower 48 centred."""
    return (lon + 96.0) * math.cos(math.radians(38.0)) * (1 + (lat - 38) * -0.004), -(lat - 38.0)


def state_box(postal):
    rings = states().get(postal) or []
    pts = [proj(x, y) for r in rings for x, y in r]
    if not pts:
        return None
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def region_of(h):
    """'northern' / 'east Texas' style words from the house's place in its state."""
    if h.get("lat") is None or h.get("lon") is None or not h.get("state"):
        return ""
    rings = states().get(h["state"]) or []
    pts = [p for r in rings for p in r]
    if not pts:
        return ""
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    fx = (h["lon"] - min(xs)) / max(1e-6, max(xs) - min(xs))
    fy = (h["lat"] - min(ys)) / max(1e-6, max(ys) - min(ys))
    ns = "northern" if fy > 0.66 else ("southern" if fy < 0.33 else "")
    ew = "eastern" if fx > 0.66 else ("western" if fx < 0.33 else "")
    if ns and ew:
        return {"northern": "north", "southern": "south"}[ns] + {"eastern": "east", "western": "west"}[ew] + "ern"
    return ns or ew or "central"


LOWER48 = (-125.0, 24.0, -66.5, 49.5)


def extras_state(h):
    return h.get("state_name") or h.get("state") or ""


class HCDrawer(Drawer):
    def __init__(self, spec, assets):
        super().__init__(spec, assets)
        self.houses = spec.get("houses") or []

    # ---- sources
    def hpic(self, key):
        p = (self.a.get("pictures") or {}).get(key) if key else None
        if p and os.path.isfile(p):
            return p
        return super().pic(key)

    pic = hpic

    def photo_bg(self, key, f, blur=16, dark=0.55, move="drift"):
        p = self.pic(key)
        k = ("hcbg", p, self.size, blur, dark)
        if k not in ph._IMG_CACHE:
            im = headroom(p, self.size).filter(ImageFilter.GaussianBlur(blur * self.u))
            ph._IMG_CACHE[k] = Image.blend(im, Image.new("RGB", im.size, NAVY), dark)
        return kenburns(ph._IMG_CACHE[k], self.size, move, f).convert("RGBA")

    # ---- frame
    def frame(self, shot, t):
        kind = shot["kind"]
        if kind not in CARDS + ("tour", "montage", "con"):
            im = super().frame(shot, t).convert("RGBA")
            self.overlays(im, shot, t)
            if shot.get("sub"):     # the subscribe pop rides on the host's "hit subscribe" line
                self.subscribe(im, t - shot["t0"] - 0.8)
            return im.convert("RGB")
        tl, dur = t - shot["t0"], max(0.1, shot["t1"] - shot["t0"])
        f = clamp(tl / dur)
        W, H = self.size
        if kind in ("tour", "montage", "rank", "con"):
            base = kenburns(headroom(self.pic(shot["pic"]), self.size), self.size, shot.get("move", "push_in"), f).convert("RGBA")
            base.alpha_composite(self.vig)
        elif kind == "street":
            base = self.sat_frame(shot, f)
        elif kind in ("listing", "end"):
            base = Image.new("RGBA", self.size, ((246, 247, 249) if kind == "listing" else DGREEN) + (255,))
        elif kind == "grid":
            base = Image.new("RGBA", self.size, NAVY + (255,))
        elif kind in ("town", "climate"):
            base = self.place_bg(shot, f, tl)
        elif kind == "facts":
            base = self.photo_bg(shot["pic"], f, blur=22, dark=0.7)
        elif kind == "map":
            base = Image.new("RGBA", self.size, NAVY + (255,))
        elif kind == "board":
            base = self.photo_bg(shot.get("pic"), f, blur=26, dark=0.78)
        else:
            base = self.photo_bg(shot["pic"], f)
        getattr(self, "k_" + kind)(base, shot, tl, dur)
        self.overlays(base, shot, t)
        return base.convert("RGB")

    # ---- the house overlays: #N badge + price / town lower third
    def overlays(self, base, shot, t):
        hi = shot.get("house")
        if hi is None or hi >= len(self.houses) or shot["kind"] in CARDS or shot["kind"] in ("host", "montage"):
            return
        h = self.houses[hi]
        u = self.u
        seg_t = t - shot.get("seg_t0", shot["t0"])
        r = ease_out(seg_t / 0.4)
        d = ImageDraw.Draw(base)
        # badge
        D = int(118 * u)
        bx, by = int(56 * u - 200 * u * (1 - r)), int(48 * u)
        badge = Image.new("RGBA", (D, D), (0, 0, 0, 0))
        bd = ImageDraw.Draw(badge)
        bd.ellipse((0, 0, D - 1, D - 1), fill=GOLD + (255,))
        bd.text((D / 2, D / 2 + 2 * u), f"#{h['rank']}", font=font(HEAVY, 58 * u), fill=INK, anchor="mm")
        base.alpha_composite(shadowed(badge, int(8 * u)), (bx - int(24 * u), by - int(24 * u)))
        if shot["kind"] == "tour":
            if shot.get("plan"):
                self.chip(base, "FLOOR PLAN", t - shot["t0"], y=int(190 * u), colour=GOLD)
            if shot.get("aside"):
                self.aside(base, shot["aside"], t - shot["t0"])
            if not shot.get("lt"):        # later tour pieces: a small price tag in the corner instead of the lower third
                self.price_tag(base, h, t - shot["t0"])
                return
        # lower third
        if shot["kind"] in ("split",):
            return
        price = h.get("price_text") or ""
        town = h.get("place_text") or ""
        f1, f2 = font(HEAVY, 64 * u), font(BOLD, 30 * u)
        w1 = d.textlength(price, font=f1)
        w2 = d.textlength(town.upper(), font=f2)
        w = int(max(w1, w2) + 70 * u)
        x = int(56 * u - (w + 80 * u) * (1 - r))
        y = int(self.H - 200 * u)
        d.rectangle((x, y, x + int(12 * u), y + int(132 * u)), fill=GOLD + (255,))
        d.rectangle((x + int(12 * u), y, x + w, y + int(84 * u)), fill=(255, 255, 255, 245))
        d.text((x + int(34 * u), y + int(42 * u)), price, font=f1, fill=INK, anchor="lm")
        d.rectangle((x + int(12 * u), y + int(84 * u), x + w, y + int(132 * u)), fill=NAVY + (240,))
        d.text((x + int(34 * u), y + int(108 * u)), town.upper(), font=f2, fill=WHITE, anchor="lm")

    def chip(self, base, text, tl, x=None, y=None, colour=(250, 250, 250), ink=INK):
        u = self.u
        ft = font(BOLD, 30 * u)
        d = ImageDraw.Draw(base)
        tw = d.textlength(text, font=ft)
        w, h = int(tw + 36 * u), int(52 * u)
        x0 = int((60 * u if x is None else x) - (w + 80 * u) * (1 - ease_out(tl / 0.35)))
        y0 = int(54 * u if y is None else y)
        d.rectangle((x0, y0, x0 + w, y0 + h), fill=colour + (255,))
        d.text((x0 + 18 * u, y0 + h / 2), text, font=ft, fill=ink, anchor="lm")

    def price_tag(self, base, h, tl):
        u = self.u
        txt = h.get("price_text") or ""
        if not txt:
            return
        ft = font(HEAVY, 64 * u)
        d = ImageDraw.Draw(base)
        tw = d.textlength(txt, font=ft)
        r = ease_out(tl / 0.35)
        w, hh = tw + 48 * u, 96 * u
        x = self.W - w - 40 * u + (w + 60 * u) * (1 - r)
        y = 40 * u
        d.rectangle((x, y, x + w, y + hh), fill=DGREEN + (240,))
        d.text((x + w / 2, y + hh / 2), txt, font=ft, fill=WHITE, anchor="mm")

    def aside(self, base, text, tl):
        """A small '(built in 1952)' note at the top, the reference's bracket asides."""
        u = self.u
        r = clamp((tl - 0.5) / 0.3) * clamp((max(0.0, 3.4 - tl)) / 0.3 if tl > 3.1 else 1.0)
        if r <= 0:
            return
        ft = font(BOLD, 44 * u)
        lay = Image.new("RGBA", self.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        tw = d.textlength(text, font=ft)
        x, y = self.W / 2 - tw / 2, 60 * u
        d.rounded_rectangle((x - 22 * u, y - 12 * u, x + tw + 22 * u, y + 64 * u), radius=int(14 * u), fill=(255, 255, 255, int(225 * r)))
        d.text((x, y + 26 * u), text, font=ft, fill=(16, 110, 64, int(255 * r)), anchor="lm")
        base.alpha_composite(lay)

    # ---- Google-Earth fly-in: the globe in space, down through every zoom level to the street
    FLY_Z0, FLY_Z1, FLY_Z2 = 2.9, 18.55, 18.85     # globe, the street when the dive lands, the slow push after it

    @staticmethod
    def fly_time(dur):
        return min(5.0, max(2.4, dur * 0.6))

    def fly_zoom(self, tl, dur):
        tf = self.fly_time(dur)
        if tl < tf:
            x = clamp(tl / tf)
            x = (x * x * (3 - 2 * x)) ** 1.15      # a beat on the globe, then the dive, soft landing
            return self.FLY_Z0 + (self.FLY_Z1 - self.FLY_Z0) * x
        return self.FLY_Z1 + (self.FLY_Z2 - self.FLY_Z1) * clamp((tl - tf) / max(0.1, dur - tf))

    def _stars(self):
        if getattr(self, "_star_im", None) is None:
            rng = np.random.default_rng(7)
            a = np.zeros((self.H, self.W, 3), np.uint8)
            a[:] = (3, 5, 12)
            n = int(self.W * self.H / 2600)
            ys, xs = rng.integers(0, self.H, n), rng.integers(0, self.W, n)
            v = rng.integers(60, 230, n).astype(np.uint8)
            a[ys, xs] = np.stack([v, v, np.minimum(255, v.astype(int) + 20).astype(np.uint8)], 1)
            self._star_im = Image.fromarray(a)
        return self._star_im

    def globe_frame(self, lat, lon, zf, f_rot):
        """Orthographic Earth whose centre scale matches Web-Mercator zoom zf (so it hands over to the flat tiles)."""
        from home_countdown import extras
        W, H = self.W, self.H
        if getattr(self, "_world", None) is None:
            wp = extras.world_texture()
            self._world = np.asarray(load(wp).convert("RGB")) if wp else None
        tex = self._world
        R = 256 * 2 ** zf / (2 * math.pi * max(0.2, math.cos(math.radians(lat))))
        # the camera turns onto the address as it falls
        k = ease(f_rot)
        clat, clon = math.radians(lat - 14 * (1 - k)), math.radians(lon + 38 * (1 - k))
        cx, cy = W / 2, H / 2
        ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
        X, Y = (xs - cx) / R, -(ys - cy) / R
        rho2 = X * X + Y * Y
        inside = rho2 < 1.0
        Z = np.sqrt(np.clip(1 - rho2, 0, 1))
        sl, cl = math.sin(clat), math.cos(clat)
        la = np.arcsin(np.clip(Z * sl + Y * cl, -1, 1))
        lo = clon + np.arctan2(X, Z * cl - Y * sl)
        out = np.asarray(self._stars()).copy()
        if tex is not None:
            n = tex.shape[0]
            u_ = ((lo / (2 * math.pi) + 0.5) % 1.0) * n
            mla = np.clip(la, -1.484, 1.484)
            v_ = (1 - np.arcsinh(np.tan(mla)) / math.pi) / 2 * n
            px = tex[np.clip(v_.astype(np.int32), 0, n - 1), np.clip(u_.astype(np.int32), 0, n - 1)].astype(np.float32)
            shade = (0.55 + 0.45 * Z)[..., None]            # the limb darkens
            px = px * shade
            out = np.where(inside[..., None], px, out.astype(np.float32))
        # the blue air round the edge
        rho = np.sqrt(rho2)
        glow = np.clip(1 - np.abs(rho - 1.0) / 0.06, 0, 1) ** 2 * np.where(rho > 1, 1.0, 0.55)
        out = out * (1 - glow[..., None] * 0.6) + np.array([110, 170, 255], np.float32) * glow[..., None] * 0.6
        return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))

    def flat_frame(self, mos, zf):
        W, H = self.W, self.H
        m = min(mos, key=lambda q: abs(q["zoom"] - zf))
        src = load(m["path"])
        vw = 1440 * 2 ** (m["zoom"] - zf)
        vw = min(vw, src.width)
        vh = vw * H / W
        x0 = min(max(0.0, m["cx"] - vw / 2), src.width - vw)
        y0 = min(max(0.0, m["cy"] - vh / 2), src.height - vh)
        im = src.transform((W, H), Image.AFFINE, (vw / W, 0, x0, 0, vh / H, y0), resample=Image.BILINEAR)
        sc = W / vw
        return im, ((m["cx"] - x0) * sc, (m["cy"] - y0) * sc, sc, m["zoom"])

    def sat_frame(self, shot, f):
        h = self.houses[shot["house"]]
        mos = h.get("sat") or []
        dur = max(0.1, shot["t1"] - shot["t0"])
        tl = f * dur
        zf = self.fly_zoom(tl, dur)
        flat = [m for m in mos if m["zoom"] >= 6]
        z_hand = 6.0                       # the globe hands over to the flat tiles here
        if not flat or zf < z_hand - 0.8:
            im = self.globe_frame(h["lat"], h["lon"], zf, zf / z_hand) if h.get("lat") is not None else self._stars().copy()
            self._sat_pin = (self.W / 2, self.H / 2, 1, 6)
            return im.convert("RGBA")
        im, pin = self.flat_frame(flat, max(zf, flat[0]["zoom"] - 0.5))
        if zf < z_hand:
            g = self.globe_frame(h["lat"], h["lon"], zf, 1.0)
            im = Image.blend(g, im.convert("RGB"), clamp((zf - (z_hand - 0.8)) / 0.8))
        self._sat_pin = pin
        return im.convert("RGBA")

    def k_street(self, base, shot, tl, dur):
        h = self.houses[shot["house"]]
        W, H, u = self.W, self.H, self.u
        px, py, sc, z = getattr(self, "_sat_pin", (W / 2, H / 2, 1, 18))
        d = ImageDraw.Draw(base)
        tf = self.fly_time(dur)
        f = 0.5 + 0.5 * clamp((tl - tf) / max(0.1, dur - tf))    # 0.5 = the dive has landed
        # the lot, roughly: a dashed square of its area round the pin (the listing gives the size, not the shape)
        lot = h.get("lot_sqft")
        lr = clamp((tl - tf - 0.5) / 0.5)
        if lot and h.get("lat") is not None and lr > 0:
            from home_countdown import extras
            side_m = math.sqrt(lot * 0.0929)
            half = side_m / extras.metres_per_px(h["lat"], z) * sc / 2
            if 18 * u < half < H * 0.45:
                c = YELLOW + (int(255 * lr),)
                pts = [(px - half, py - half), (px + half, py - half), (px + half, py + half), (px - half, py + half), (px - half, py - half)]
                for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                    L = math.hypot(bx - ax, by - ay)
                    n = max(1, int(L / (22 * u)))
                    for k in range(0, n, 2):
                        d.line((ax + (bx - ax) * k / n, ay + (by - ay) * k / n, ax + (bx - ax) * (k + 1) / n,
                                ay + (by - ay) * (k + 1) / n), fill=c, width=int(5 * u))
                a = lot / 43560
                lab = f"~{a:.2f}-ACRE LOT" if a < 10 else f"~{a:.0f}-ACRE LOT"
                d.text((px, py + half + 34 * u), lab, font=font(HEAVY, 36 * u), fill=c, anchor="mm", stroke_width=int(4 * u),
                       stroke_fill=(0, 0, 0, int(220 * lr)))
        # pin
        pr = clamp((tl - tf) / 0.45)
        if pr > 0:
            drop = (1 - back(pr)) * 90 * u
            R = 26 * u
            top = py - 70 * u - drop
            d.polygon([(px - R * 0.8, top + R * 0.6), (px + R * 0.8, top + R * 0.6), (px, py - drop)], fill=RED + (255,))
            d.ellipse((px - R, top - R, px + R, top + R), fill=RED + (255,), outline=WHITE + (255,), width=int(4 * u))
            d.ellipse((px - R * 0.38, top - R * 0.38, px + R * 0.38, top + R * 0.38), fill=WHITE + (255,))
        # the address card, top left
        r = ease_out((tl - tf + 0.6) / 0.45)
        if r > 0:
            l1 = str(h.get("address") or "").strip() or (h.get("place_text") or "")
            l2 = ", ".join(x for x in (h.get("city"), f"{h.get('state') or ''} {h.get('zip') or ''}".strip()) if x)
            facts = [f"{int(h['beds'])} bd" if h.get("beds") else "", f"{h['baths']:g} ba" if h.get("baths") is not None else "",
                     f"{int(h['sqft']):,} sqft" if h.get("sqft") else ""]
            l3 = "  •  ".join(x for x in facts if x)
            f1, f2, f3 = font(HEAVY, 52 * u), font(BOLD, 32 * u), font(BOLD, 30 * u)
            w = max(d.textlength(l1, font=f1), d.textlength(l2, font=f2), d.textlength(l3, font=f3)) + 70 * u
            x = 50 * u - (w + 80 * u) * (1 - r)
            y = 50 * u
            d.rounded_rectangle((x, y, x + w, y + 190 * u), radius=int(18 * u), fill=(255, 255, 255, 245))
            d.text((x + 34 * u, y + 52 * u), l1, font=f1, fill=INK, anchor="lm")
            d.text((x + 34 * u, y + 104 * u), l2, font=f2, fill=(80, 88, 100), anchor="lm")
            d.text((x + 34 * u, y + 150 * u), l3, font=f3, fill=(16, 110, 64), anchor="lm")
        d.text((W - 24 * u, H - 22 * u), "Imagery: Esri, Maxar, Earthstar Geographics", font=font(BOLD, 18 * u),
               fill=(255, 255, 255, 170), anchor="rm")

    # ---- the listing card with the yellow box round its facts
    def k_listing(self, base, shot, tl, dur):
        h = self.houses[shot["house"]]
        W, H, u = self.W, self.H, self.u
        d = ImageDraw.Draw(base)
        keys = list(h.get("photo_keys") or [])
        r0 = ease_out(tl / 0.4)
        # photos: one big, three small, the last with "+N"
        px0, py0, pw, phh = W * 0.47, H * 0.12, W * 0.48, H * 0.52
        big = self.pic(shot.get("pic") or h.get("hero"))
        if big:
            im = cover(load(big), (int(pw), int(phh))).convert("RGBA")
            base.alpha_composite(im, (int(px0 + 60 * u * (1 - r0)), int(py0)))
        tw_ = (pw - 2 * 14 * u) / 3
        for j in range(3):
            k = keys[(j + 1) % len(keys)] if keys else None
            p = self.pic(k) if k else None
            if not p:
                continue
            a = ease_out((tl - 0.25 - 0.12 * j) / 0.35)
            if a <= 0:
                continue
            th = cover(load(p), (int(tw_), int(H * 0.2))).convert("RGBA")
            x = int(px0 + j * (tw_ + 14 * u))
            y = int(py0 + phh + 14 * u)
            if j == 2 and len(keys) > 4:
                th = Image.blend(th, Image.new("RGBA", th.size, (0, 0, 0, 255)), 0.45)
                ImageDraw.Draw(th).text((th.width / 2, th.height / 2), f"+{len(keys) - 4}", font=font(HEAVY, 60 * u), fill=WHITE,
                                        anchor="mm")
            base.alpha_composite(th, (x, y))
        # text column
        x = W * 0.06
        l1 = str(h.get("address") or h.get("place_text") or "")
        l2 = ", ".join(x_ for x_ in (h.get("city"), f"{h.get('state') or ''} {h.get('zip') or ''}".strip()) if x_)
        ft1 = font(HEAVY, 60 * u)
        while d.textlength(l1, font=ft1) > W * 0.38 and ft1.size > 30:
            ft1 = font(HEAVY, ft1.size - 4)
        d.text((x, H * 0.18), l1, font=ft1, fill=INK, anchor="lm")
        d.text((x, H * 0.25), l2, font=font(BOLD, 36 * u), fill=(90, 96, 108), anchor="lm")
        facts = [f"{int(h['beds'])} bd" if h.get("beds") else "", f"{h['baths']:g} ba" if h.get("baths") is not None else "",
                 f"{int(h['sqft']):,} sqft" if h.get("sqft") else "", (f"{h['lot_sqft'] / 43560:.2f} ac lot" if h.get("lot_sqft") else "")]
        row = "   |   ".join(x_ for x_ in facts if x_)
        fr = font(BOLD, 40 * u)
        rw = d.textlength(row, font=fr)
        ry = H * 0.36
        d.text((x, ry), row, font=fr, fill=INK, anchor="lm")
        hl = ease_out((tl - 0.9) / 0.5)
        if hl > 0:     # the yellow box draws round the facts
            bx0, by0, bx1, by1 = x - 18 * u, ry - 40 * u, x + rw + 18 * u, ry + 40 * u
            per = 2 * ((bx1 - bx0) + (by1 - by0))
            todo = per * hl
            segs = [((bx0, by0), (bx1, by0)), ((bx1, by0), (bx1, by1)), ((bx1, by1), (bx0, by1)), ((bx0, by1), (bx0, by0))]
            for (ax, ay), (cx_, cy_) in segs:
                L = math.hypot(cx_ - ax, cy_ - ay)
                if todo <= 0:
                    break
                k = min(1.0, todo / L)
                d.line((ax, ay, ax + (cx_ - ax) * k, ay + (cy_ - ay) * k), fill=YELLOW + (255,), width=int(8 * u))
                todo -= L
        d.text((x, H * 0.50), h.get("price_text") or "", font=font(HEAVY, 110 * u), fill=(16, 110, 64), anchor="lm")
        if h.get("year"):
            d.text((x, H * 0.62), f"Built {int(h['year'])}" + (f"  •  {h.get('ppsf_text', '').title()}" if h.get("ppsf_text") else ""),
                   font=font(BOLD, 34 * u), fill=(90, 96, 108), anchor="lm")
        d.text((x, H * 0.90), "Listing details: Zillow via RealtyAPI", font=font(BOLD, 22 * u), fill=(140, 146, 156), anchor="lm")

    def k_history(self, base, shot, tl, dur):
        h = self.houses[shot["house"]]
        W, H, u = self.W, self.H, self.u
        self.chip(base, "PRICE HISTORY", tl)
        hist = [e for e in ((h.get("extra") or {}).get("history") or []) if e.get("price")][::-1]
        d = ImageDraw.Draw(base)
        if len(hist) >= 2:
            ps = [e["price"] for e in hist]
            lo, hi_ = min(ps) * 0.9, max(ps) * 1.08
            x0, x1, y0, y1 = W * 0.14, W * 0.86, H * 0.30, H * 0.78
            n = len(hist)
            g = ease(clamp((tl - 0.3) / 1.2))
            pts = [(x0 + (x1 - x0) * j / (n - 1), y1 - (y1 - y0) * (e["price"] - lo) / (hi_ - lo)) for j, e in enumerate(hist)]
            d.line((x0, y1 + 10 * u, x1, y1 + 10 * u), fill=(255, 255, 255, 80), width=int(2 * u))
            upto = g * (n - 1)
            for j in range(n - 1):
                if j >= upto:
                    break
                k = min(1.0, upto - j)
                (ax, ay), (bx, by) = pts[j], pts[j + 1]
                d.line((ax, ay, bx, ay), fill=GOLD + (255,), width=int(7 * u))     # a step chart: the price holds, then moves
                if k > 0.5:
                    d.line((bx, ay, bx, by), fill=(RED if by > ay else GREEN) + (255,), width=int(7 * u))
            for j, (px, py) in enumerate(pts):
                if j <= upto:
                    d.ellipse((px - 11 * u, py - 11 * u, px + 11 * u, py + 11 * u), fill=WHITE + (255,))
                    d.text((px, py - 40 * u), f"${hist[j]['price'] / 1000:,.0f}K" if hist[j]["price"] >= 10000 else f"${hist[j]['price']:,.0f}",
                           font=font(BOLD, 30 * u), fill=WHITE, anchor="mm")
                    d.text((px, y1 + 44 * u), hist[j]["date"][:7], font=font(BOLD, 24 * u), fill=(190, 198, 210), anchor="mm")
        last = next((e for e in reversed(hist) if e.get("rate") is not None and e["rate"] < 0), None)
        if last:
            s = back(clamp((tl - 1.4) / 0.35))
            lay = Image.new("RGBA", (int(520 * u), int(130 * u)), (0, 0, 0, 0))
            ImageDraw.Draw(lay).rounded_rectangle((0, 0, lay.width - 1, lay.height - 1), radius=int(18 * u), fill=RED + (255,))
            ImageDraw.Draw(lay).text((lay.width / 2, lay.height / 2), f"PRICE CUT {-last['rate'] * 100:.0f}%", font=font(HEAVY, 60 * u),
                                     fill=WHITE, anchor="mm")
            paste_scaled(base, lay.rotate(-5, resample=Image.BICUBIC, expand=True), W * 0.74, H * 0.18, s)

    def _wrap(self, text, ft, maxw):
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        lines, cur = [], ""
        for w in text.split():
            t = (cur + " " + w).strip()
            if d.textlength(t, font=ft) > maxw and cur:
                lines.append(cur)
                cur = w
            else:
                cur = t
        if cur:
            lines.append(cur)
        return lines

    def k_quote(self, base, shot, tl, dur):
        W, H, u = self.W, self.H, self.u
        q = shot.get("quote") or ""
        ft = font(BOLD, 52 * u)
        lines = self._wrap(q, ft, W * 0.64)[:6]
        lh = 76 * u
        cw, ch = W * 0.74, lh * len(lines) + 210 * u
        r = ease_out(tl / 0.4)
        x0, y0 = (W - cw) / 2, (H - ch) / 2 + 40 * u * (1 - r)
        d = ImageDraw.Draw(base)
        d.rounded_rectangle((x0, y0, x0 + cw, y0 + ch), radius=int(22 * u), fill=(255, 255, 255, int(246 * r)))
        d.text((x0 + 40 * u, y0 + 52 * u), "THE LISTING SAYS", font=font(HEAVY, 30 * u), fill=(16, 110, 64, int(255 * r)), anchor="lm")
        total = sum(len(x) for x in lines) or 1
        done = clamp((tl - 0.6) / max(0.8, min(dur * 0.6, 4.0))) * total
        for j, line in enumerate(lines):
            y = y0 + 120 * u + j * lh
            lw = d.textlength(line, font=ft)
            k = clamp(done / max(1, len(line)))
            done -= len(line)
            if k > 0:      # the marker runs along under the words
                d.rectangle((x0 + 56 * u, y - 8 * u, x0 + 56 * u + (lw + 16 * u) * k, y + 50 * u), fill=YELLOW + (int(200 * r),))
            d.text((x0 + 64 * u, y), line, font=ft, fill=INK + (int(255 * r),), anchor="lt")
        d.text((x0 + cw - 40 * u, y0 + ch - 40 * u), "— the listing", font=font(BOLD, 28 * u), fill=(120, 126, 136, int(255 * r)), anchor="rm")

    def k_con(self, base, shot, tl, dur):
        W, H, u = self.W, self.H, self.u
        tag = shot.get("tag") or ""
        s = back(clamp((tl - 0.25) / 0.35))
        lay = Image.new("RGBA", (int(900 * u), int(230 * u)), (0, 0, 0, 0))
        dd = ImageDraw.Draw(lay)
        dd.rounded_rectangle((0, int(60 * u), lay.width - 1, lay.height - 1), radius=int(18 * u), fill=RED + (250,))
        dd.rounded_rectangle((int(30 * u), 0, int(330 * u), int(84 * u)), radius=int(14 * u), fill=WHITE + (255,))
        dd.text((int(180 * u), int(42 * u)), "THE CATCH", font=font(HEAVY, 40 * u), fill=RED, anchor="mm")
        ft = font(HEAVY, 84 * u)
        while dd.textlength(tag, font=ft) > lay.width - 80 * u and ft.size > 30:
            ft = font(HEAVY, ft.size - 4)
        dd.text((lay.width / 2, int(150 * u)), tag, font=ft, fill=WHITE, anchor="mm")
        paste_scaled(base, shadowed(lay.rotate(-3, resample=Image.BICUBIC, expand=True), int(10 * u)), W / 2, H * 0.30, s)

    def k_rent(self, base, shot, tl, dur):
        h = self.houses[shot["house"]]
        W, H, u = self.W, self.H, self.u
        ex = h.get("extra") or {}
        self.chip(base, "AS A RENTAL", tl)
        rent, price = ex.get("rent"), h.get("price")
        tiles = []
        if rent:
            tiles.append(("RENT ESTIMATE", rent, "${:,.0f}/mo"))
            tiles.append(("PER YEAR", rent * 12, "${:,.0f}"))
            if price:
                tiles.append(("GROSS RETURN", rent * 12 / price * 100, "{:,.0f}%"))
        if ex.get("tax"):
            tiles.append(("TAXES", ex["tax"], "${:,.0f}/yr"))
        if ex.get("zestimate"):
            tiles.append(("ZESTIMATE", ex["zestimate"], "${:,.0f}"))
        tiles = tiles[:4]
        if not tiles:
            return
        n = len(tiles)
        tw, th = W * 0.8 / n - 24 * u, 260 * u
        x0 = W * 0.1
        for j, (lab, val, fmt) in enumerate(tiles):
            r = back(clamp((tl - 0.5 - 0.45 * j) / 0.35))
            if r <= 0.02:
                continue
            g = ease_out(clamp((tl - 0.5 - 0.45 * j) / 0.8))
            lay = Image.new("RGBA", (int(tw), int(th)), (0, 0, 0, 0))
            dd = ImageDraw.Draw(lay)
            gold = lab == "GROSS RETURN"
            dd.rounded_rectangle((0, 0, lay.width - 1, lay.height - 1), radius=int(20 * u), fill=(GOLD if gold else WHITE) + (245,))
            dd.text((lay.width / 2, 70 * u), lab, font=font(BOLD, 30 * u), fill=(90, 96, 108) if not gold else INK, anchor="mm")
            txt = fmt.format(val * g)
            ft = font(HEAVY, 76 * u)
            while dd.textlength(txt, font=ft) > lay.width - 30 * u and ft.size > 24:
                ft = font(HEAVY, ft.size - 4)
            dd.text((lay.width / 2, 165 * u), txt, font=ft, fill=INK if gold else (16, 110, 64), anchor="mm")
            paste_scaled(base, shadowed(lay, int(8 * u)), x0 + j * (tw + 24 * u) + tw / 2, H * 0.52, r)
        d = ImageDraw.Draw(base)
        d.text((W / 2, H * 0.86), "Estimates: Zillow Rent Zestimate and county tax records", font=font(BOLD, 24 * u),
               fill=(220, 224, 232), anchor="mm")

    # ---- the town and its weather: a stock clip only when it names the place / the weather, else the town's own picture
    def _clip(self, shot, path):
        k = ("stock", shot.get("i"), path)
        rd = self._readers.get(k)
        if rd is None:
            rd = self._readers[k] = ph.ClipReader(path, self.size, (0.5, 0.5, 1.0, 1.0), start=1.0, fps=self.spec["fps"], loop=True)
        return rd.next()

    def place_bg(self, shot, f, tl):
        h = self.houses[shot["house"]]
        clip = h.get("town_clip") if shot["kind"] == "town" else h.get("climate_clip")
        if clip and os.path.isfile(clip):
            fr = self._clip(shot, clip)
            if fr is not None:
                im = fr.convert("RGBA")
                im.alpha_composite(self.vig)
                return im
        town = h.get("town") or {}
        if shot["kind"] == "town" and town.get("image") and os.path.isfile(town["image"]):
            return kenburns(headroom(town["image"], self.size), self.size, "push_in", f).convert("RGBA")
        sat = (h.get("sat") or [])[:1]
        if sat:
            im = kenburns(headroom(sat[0]["path"], self.size), self.size, "drift", f).convert("RGBA")
            if shot["kind"] == "climate":
                im = Image.blend(im, Image.new("RGBA", im.size, NAVY + (255,)), 0.35)
            return im
        return self.photo_bg(shot.get("pic"), f)

    def k_town(self, base, shot, tl, dur):
        h = self.houses[shot["house"]]
        t = h.get("town") or {}
        W, H, u = self.W, self.H, self.u
        r = ease_out((tl - 0.2) / 0.5)
        if r <= 0:
            return
        lay = Image.new("RGBA", self.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        grad = np.linspace(0, 1, H)[:, None] ** 2 * 210
        g = Image.fromarray(np.repeat(grad, W, axis=1).astype(np.uint8))
        shade = Image.new("RGBA", self.size, (0, 0, 0, 0))
        shade.putalpha(g)
        base.alpha_composite(shade)
        name = (h.get("city") or "").upper()
        sub = ", ".join(x for x in (t.get("county"), extras_state(h)) if x).upper()
        d.text((80 * u, H * 0.70 + 30 * u * (1 - r)), name, font=font(HEAVY, 120 * u), fill=(255, 255, 255, int(255 * r)), anchor="lm")
        if sub:
            d.text((84 * u, H * 0.79), sub, font=font(BOLD, 38 * u), fill=GOLD + (int(255 * r),), anchor="lm")
        stats = []
        if t.get("population"):
            stats.append(f"POP. {t['population']:,}")
        if h.get("near"):
            stats.append(f"{int(round(h['near'][1]))} MI TO {h['near'][0].upper()}")
        if stats:
            d.text((84 * u, H * 0.86), "   •   ".join(stats), font=font(BOLD, 34 * u), fill=(255, 255, 255, int(235 * r)), anchor="lm")
        base.alpha_composite(lay)
        self.chip(base, "THE TOWN", tl)

    def k_climate(self, base, shot, tl, dur):
        h = self.houses[shot["house"]]
        c = h.get("climate") or {}
        W, H, u = self.W, self.H, self.u
        self.chip(base, f"WEATHER IN {(h.get('city') or '').upper()}", tl)
        rows = []
        if c.get("rain_in") is not None:
            rows.append(("RAIN", f"{c['rain_in']:.0f} in / year"))
            rows.append(("RAINY DAYS", f"{c['rainy_days']}"))
        if c.get("hot_high") is not None:
            rows.append((f"SUMMER HIGH ({c['hot_month'][:3].upper()})", f"{c['hot_high']}°F"))
        if c.get("cold_low") is not None:
            rows.append((f"WINTER LOW ({c['cold_month'][:3].upper()})", f"{c['cold_low']}°F"))
        if not rows:
            return
        pw, ph_ = W * 0.40, 150 * u * len(rows) + 80 * u
        x0, y0 = W - pw - 70 * u, (H - ph_) / 2
        r = ease_out(tl / 0.4)
        d = ImageDraw.Draw(base)
        d.rounded_rectangle((x0 + 100 * u * (1 - r), y0, x0 + pw, y0 + ph_), radius=int(22 * u), fill=(8, 14, 26, int(225 * r)))
        for j, (lab, val) in enumerate(rows):
            a = ease_out((tl - 0.4 - 0.35 * j) / 0.35)
            if a <= 0:
                continue
            y = y0 + 70 * u + j * 150 * u
            d.text((x0 + 44 * u, y), lab, font=font(BOLD, 28 * u), fill=GOLD + (int(255 * a),), anchor="lm")
            d.text((x0 + 44 * u, y + 56 * u), val, font=font(HEAVY, 64 * u), fill=(255, 255, 255, int(255 * a)), anchor="lm")
        d.text((x0 + pw - 30 * u, y0 + ph_ - 26 * u), f"Open-Meteo, {c.get('year', '')}", font=font(BOLD, 20 * u),
               fill=(160, 168, 180), anchor="rm")

    def k_grid(self, base, shot, tl, dur):
        h = self.houses[shot["house"]]
        W, H, u = self.W, self.H, self.u
        keys = list(h.get("photo_keys") or [])
        cols, rows_ = 4, 3
        n = min(len(keys), cols * rows_)
        gw, gh = (W - 100 * u - (cols - 1) * 12 * u) / cols, (H - 100 * u - (rows_ - 1) * 12 * u) / rows_
        for j in range(n):
            a = ease_out((tl - 0.05 * j) / 0.3)
            if a <= 0:
                continue
            p = self.pic(keys[j])
            if not p:
                continue
            th = cover(load(p), (int(gw), int(gh))).convert("RGBA")
            if j == n - 1 and len(keys) > n:
                th = Image.blend(th, Image.new("RGBA", th.size, (0, 0, 0, 255)), 0.5)
                ImageDraw.Draw(th).text((th.width / 2, th.height / 2), f"+{len(keys) - n + 1}", font=font(HEAVY, 70 * u), fill=WHITE,
                                        anchor="mm")
            c, rr = j % cols, j // cols
            paste_scaled(base, th, 50 * u + c * (gw + 12 * u) + gw / 2, 50 * u + rr * (gh + 12 * u) + gh / 2, 0.85 + 0.15 * a, alpha=a)
        self.chip(base, f"{len(keys)} PHOTOS", tl, y=H - 110 * u)

    def k_end(self, base, shot, tl, dur):
        W, H, u = self.W, self.H, self.u
        hs = sorted(self.houses, key=lambda h: h["rank"])[:3]
        # collage left
        boxes = [(0, 0, W * 0.52, H * 0.62), (0, H * 0.62 + 8 * u, W * 0.26 - 4 * u, H), (W * 0.26 + 4 * u, H * 0.62 + 8 * u, W * 0.52, H)]
        for j, (h, b) in enumerate(zip(hs, boxes)):
            p = self.pic(h.get("hero"))
            a = ease_out((tl - 0.1 * j) / 0.4)
            if not p or a <= 0:
                continue
            im = cover(load(p), (int(b[2] - b[0]), int(b[3] - b[1]))).convert("RGBA")
            base.alpha_composite(im, (int(b[0] - 60 * u * (1 - a)), int(b[1])))
        d = ImageDraw.Draw(base)
        cx = W * 0.76
        r = ease_out((tl - 0.3) / 0.5)
        # logo: a house in a ring + the name
        R = 70 * u
        cy = H * 0.24
        d.ellipse((cx - R, cy - R, cx + R, cy + R), outline=(255, 255, 255, int(255 * r)), width=int(6 * u))
        d.polygon([(cx - 36 * u, cy + 4 * u), (cx, cy - 32 * u), (cx + 36 * u, cy + 4 * u)], fill=GOLD + (int(255 * r),))
        d.rectangle((cx - 26 * u, cy + 4 * u, cx + 26 * u, cy + 34 * u), fill=GOLD + (int(255 * r),))
        d.text((cx, H * 0.38), "HOME COUNTDOWN", font=font(HEAVY, 54 * u), fill=(255, 255, 255, int(255 * r)), anchor="mm")
        d.text((cx, H * 0.62), "Want to see the homes?", font=font(HEAVY, 46 * u), fill=(255, 255, 255, int(255 * r)), anchor="mm")
        d.text((cx, H * 0.69), "Links to every listing are in the description", font=font(BOLD, 28 * u),
               fill=(210, 228, 216, int(255 * r)), anchor="mm")
        # subscribe button, clicked at 2.2 s
        b = back(clamp((tl - 1.0) / 0.4))
        if b > 0.02:
            on = tl >= 2.2
            lay = Image.new("RGBA", (int(420 * u), int(110 * u)), (0, 0, 0, 0))
            dd = ImageDraw.Draw(lay)
            dd.rounded_rectangle((0, 0, lay.width - 1, lay.height - 1), radius=int(16 * u), fill=((205, 205, 205) if on else (230, 0, 0)) + (255,))
            dd.text((lay.width / 2, lay.height / 2), "SUBSCRIBED" if on else "SUBSCRIBE", font=font(HEAVY, 44 * u),
                    fill=INK if on else WHITE, anchor="mm")
            press = 0.92 if 2.1 <= tl < 2.3 else 1.0
            paste_scaled(base, shadowed(lay, int(8 * u)), cx, H * 0.84, b * press)
            if 1.5 <= tl < 2.6:     # the pointer
                mx = cx + 60 * u + 120 * u * clamp((2.1 - tl) / 0.6)
                my = H * 0.86 + 60 * u * clamp((2.1 - tl) / 0.6)
                d.polygon([(mx, my), (mx + 18 * u, my + 48 * u), (mx + 30 * u, my + 30 * u), (mx + 50 * u, my + 22 * u)], fill=WHITE + (255,),
                          outline=INK + (255,))

    # ---- templates
    def k_rank(self, base, shot, tl, dur):
        W, H, u = self.W, self.H, self.u
        h = self.houses[shot["house"]]
        # darken the lower half so the words read
        grad = np.linspace(0, 1, H)[:, None] ** 2 * 200
        g = Image.fromarray(np.repeat(grad, W, axis=1).astype(np.uint8))
        lay = Image.new("RGBA", self.size, (0, 0, 0, 0))
        lay.putalpha(g)
        base.alpha_composite(lay)
        s = back(clamp((tl - 0.1) / 0.45))
        k = ("rank_sticker", h["rank"], self.size)
        if k not in ph._IMG_CACHE:
            S = int(420 * u)
            st = Image.new("RGBA", (S, S), (0, 0, 0, 0))
            sd = ImageDraw.Draw(st)
            sd.ellipse((int(10 * u), int(10 * u), S - int(10 * u), S - int(10 * u)), fill=GOLD + (255,),
                       outline=INK + (255,), width=int(10 * u))
            sd.text((S / 2, S / 2 - 50 * u), "NUMBER", font=font(BOLD, 40 * u), fill=INK, anchor="mm")
            sd.text((S / 2, S / 2 + 40 * u), str(h["rank"]), font=font(HEAVY, 200 * u), fill=INK, anchor="mm")
            ph._IMG_CACHE[k] = shadowed(st.rotate(8, resample=Image.BICUBIC, expand=True), int(18 * u))
        st = ph._IMG_CACHE[k]
        paste_scaled(base, st, W * 0.5, H * 0.42, 0.62 + 0.38 * s + 0.015 * math.sin(tl * 3), alpha=clamp(tl / 0.15))
        r = ease_out((tl - 0.55) / 0.45)
        if r > 0:
            d = ImageDraw.Draw(base)
            town = (h.get("place_text") or "").upper()
            ft = font(HEAVY, 76 * u)
            d.text((W / 2, H * 0.80 + 40 * u * (1 - r)), town, font=ft, fill=(255, 255, 255, int(255 * r)), anchor="mm",
                   stroke_width=int(4 * u), stroke_fill=(0, 0, 0, int(200 * r)))
            if h.get("address"):
                d.text((W / 2, H * 0.80 + 70 * u + 40 * u * (1 - r)), str(h["address"]).upper(), font=font(BOLD, 32 * u),
                       fill=GOLD + (int(255 * r),), anchor="mm")

    def k_map(self, base, shot, tl, dur):
        W, H, u = self.W, self.H, self.u
        h = self.houses[shot["house"]]
        st = h.get("state") or ""
        allst = states()
        fly = ease(clamp((tl - 0.3) / 1.6))
        if st in ("AK", "HI") or st not in allst:
            boxes = [state_box(st)] if st in allst else []
            far = boxes[0] if boxes else (proj(-125, 49.5)[0], proj(-125, 49.5)[1], proj(-66.5, 24)[0], proj(-66.5, 24)[1])
        else:
            x0, y1 = proj(LOWER48[0], LOWER48[1])
            x1, y0 = proj(LOWER48[2], LOWER48[3])
            far = (x0, y0, x1, y1)
        near = state_box(st) or far
        pad = 0.35
        nw, nh = near[2] - near[0], near[3] - near[1]
        near = (near[0] - nw * pad, near[1] - nh * pad, near[2] + nw * pad, near[3] + nh * pad)
        box = [far[i] + (near[i] - far[i]) * fly for i in range(4)]
        bw, bh = box[2] - box[0], box[3] - box[1]
        sc = min(W * 0.9 / bw, H * 0.86 / bh)
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2

        def P(lon, lat):
            x, y = proj(lon, lat)
            return (W / 2 + (x - cx) * sc, H / 2 + (y - cy) * sc)

        lay = Image.new("RGBA", self.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        lit = ease_out(clamp((tl - 1.2) / 0.6))
        for code, rings in allst.items():
            if code in ("AK", "HI") and st not in ("AK", "HI"):
                continue
            for ring in rings:
                pts = [P(x, y) for x, y in ring[::2]] if len(ring) > 60 else [P(x, y) for x, y in ring]
                if len(pts) < 3:
                    continue
                if code == st:
                    c = tuple(int(a + (b - a) * lit) for a, b in zip((44, 58, 82), GOLD))
                    d.polygon(pts, fill=c + (255,), outline=(255, 255, 255, 255))
                else:
                    d.polygon(pts, fill=(34, 46, 68, 255), outline=(70, 86, 112, 255))
        base.alpha_composite(lay)
        # pin
        if h.get("lat") is not None and h.get("lon") is not None:
            px, py = P(h["lon"], h["lat"])
        else:
            nb = state_box(st)
            px, py = (W / 2, H / 2) if not nb else (W / 2 + ((nb[0] + nb[2]) / 2 - cx) * sc, H / 2 + ((nb[1] + nb[3]) / 2 - cy) * sc)
        pr = clamp((tl - 1.6) / 0.4)
        if pr > 0:
            d = ImageDraw.Draw(base)
            drop = (1 - back(pr)) * 120 * u
            for k in range(3):   # pulse rings
                ph_ = ((tl - 1.9) * 0.9 + k / 3) % 1.0
                if tl > 1.9:
                    rr = 18 * u + ph_ * 90 * u
                    d.ellipse((px - rr, py - rr * 0.45, px + rr, py + rr * 0.45), outline=GOLD + (int(200 * (1 - ph_)),), width=int(4 * u))
            R = 26 * u
            top = py - 70 * u - drop
            d.polygon([(px - R * 0.8, top + R * 0.6), (px + R * 0.8, top + R * 0.6), (px, py - drop)], fill=RED + (255,))
            d.ellipse((px - R, top - R, px + R, top + R), fill=RED + (255,), outline=WHITE + (255,), width=int(4 * u))
            d.ellipse((px - R * 0.38, top - R * 0.38, px + R * 0.38, top + R * 0.38), fill=WHITE + (255,))
            lr = ease_out((tl - 2.0) / 0.4)
            if lr > 0:
                town = (h.get("city") or h.get("place_text") or "").upper()
                ft = font(HEAVY, 52 * u)
                tw = d.textlength(town, font=ft)
                lx = px + 50 * u if px < W * 0.62 else px - 50 * u - tw - 40 * u
                ly = top - 40 * u
                d.rounded_rectangle((lx, ly, lx + tw + 40 * u, ly + 80 * u), radius=int(10 * u), fill=(255, 255, 255, int(245 * lr)))
                d.text((lx + 20 * u, ly + 40 * u), town, font=ft, fill=INK + (int(255 * lr),), anchor="lm")
        self.chip(base, (h.get("state_name") or st).upper(), tl)

    def k_price(self, base, shot, tl, dur):
        W, H, u = self.W, self.H, self.u
        h = self.houses[shot["house"]]
        self.chip(base, "ASKING PRICE", tl, x=W / 2 - 150 * u, y=H * 0.26)
        price = float(h.get("price") or 0)
        rt = min(0.9, max(0.35, dur * 0.4))       # a short price line still counts up and slams before it ends
        roll = clamp((tl - 0.15) / rt)
        cur = price * ease_out(roll)
        txt = (f"${cur / 1e6:,.2f}M" if price >= 1e6 else f"${cur:,.0f}") if roll < 1 else h.get("price_text", "")
        slam = clamp((tl - 0.15 - rt) / 0.25)
        s = 1.0 + 0.18 * (1 - back(slam)) if roll >= 1 else 0.92
        k = ("price_txt", txt, int(160 * u))
        ft = font(HEAVY, 170 * u)
        lay = Image.new("RGBA", (int(W * 0.95), int(230 * u)), (0, 0, 0, 0))
        ImageDraw.Draw(lay).text((lay.width / 2, lay.height / 2), txt, font=ft, fill=GREEN if roll >= 1 else WHITE, anchor="mm",
                                 stroke_width=int(6 * u), stroke_fill=INK)
        paste_scaled(base, lay, W / 2, H * 0.47, s)
        del k
        sub = h.get("ppsf_text")
        r = ease_out((tl - 0.45 - rt) / 0.4)
        if sub and r > 0:
            d = ImageDraw.Draw(base)
            d.text((W / 2, H * 0.63 + 20 * u * (1 - r)), sub, font=font(BOLD, 44 * u), fill=(255, 255, 255, int(255 * r)), anchor="mm")

    def k_facts(self, base, shot, tl, dur):
        W, H, u = self.W, self.H, self.u
        h = self.houses[shot["house"]]
        # the photo as a framed card on the left
        r0 = ease_out(tl / 0.45)
        cw, ch = int(W * 0.52), int(H * 0.62)
        k = ("factphoto", self.pic(shot["pic"]), cw, ch)
        if k not in ph._IMG_CACHE:
            card = cover(load(self.pic(shot["pic"])), (cw, ch)).convert("RGBA")
            m = rounded((cw, ch), int(22 * u), (255, 255, 255, 255)).split()[3]
            card.putalpha(m)
            ph._IMG_CACHE[k] = shadowed(card, int(20 * u))
        paste_scaled(base, ph._IMG_CACHE[k], W * 0.30 - 300 * u * (1 - r0), H * 0.52, 0.96 + 0.04 * ease(tl / dur), alpha=r0)
        rows = shot.get("facts") or []
        n = max(1, len(rows))
        gap = min(150 * u, 640 * u / n)
        y0 = H * 0.52 - gap * (n - 1) / 2
        x = W * 0.62
        d = ImageDraw.Draw(base)
        for j, it in enumerate(rows):
            r = ease_out((tl - it["at"]) / 0.35)
            if r <= 0:
                continue
            y = y0 + j * gap
            xx = x + 120 * u * (1 - r)
            d.text((xx, y - 34 * u), it["label"], font=font(BOLD, 30 * u), fill=GOLD + (int(255 * r),), anchor="lm")
            val = it["value"]
            if it.get("num") is not None:
                val = ph.fmt_count(val, it["num"], clamp((tl - it["at"]) / 0.7))
            d.text((xx, y + 18 * u), val, font=font(HEAVY, 78 * u), fill=(255, 255, 255, int(255 * r)), anchor="lm")
            d.line((xx, y + 66 * u, xx + 520 * u * r, y + 66 * u), fill=(255, 255, 255, int(60 * r)), width=int(2 * u))

    def k_tour(self, base, shot, tl, dur):
        chips = shot.get("chips") or []
        if not chips:
            return
        W, H, u = self.W, self.H, self.u
        d = ImageDraw.Draw(base)
        ft = font(BOLD, 34 * u)
        x = W - 60 * u
        y = H - 120 * u
        for j, c in enumerate(reversed(chips[:3])):
            r = back(clamp((tl - 0.4 - 0.35 * (len(chips[:3]) - 1 - j)) / 0.35))
            if r <= 0.02:
                continue
            text = c.upper()
            tw = d.textlength(text, font=ft)
            w, hh = tw + 50 * u, 64 * u
            lay = rounded((int(w), int(hh)), int(32 * u), (255, 255, 255, 240))
            ImageDraw.Draw(lay).text((w / 2, hh / 2), text, font=ft, fill=INK, anchor="mm")
            paste_scaled(base, shadowed(lay, int(6 * u)), x - w / 2, y, r)
            x -= w + 18 * u

    def k_montage(self, base, shot, tl, dur):
        hi = shot.get("house")
        if hi is None or hi >= len(self.houses):
            return
        h = self.houses[hi]
        W, H, u = self.W, self.H, self.u
        r = back(clamp(tl / 0.3))
        txt = h.get("price_text") or ""
        ft = font(HEAVY, 96 * u)
        lay = Image.new("RGBA", (int(W * 0.7), int(150 * u)), (0, 0, 0, 0))
        dd = ImageDraw.Draw(lay)
        tw = dd.textlength(txt, font=ft)
        dd.rounded_rectangle((lay.width / 2 - tw / 2 - 30 * u, 10 * u, lay.width / 2 + tw / 2 + 30 * u, lay.height - 10 * u),
                             radius=int(16 * u), fill=GOLD + (255,))
        dd.text((lay.width / 2, lay.height / 2), txt, font=ft, fill=INK, anchor="mm")
        paste_scaled(base, lay.rotate(-4, resample=Image.BICUBIC, expand=True), W / 2, H * 0.78, r)
        d = ImageDraw.Draw(base)
        d.text((W / 2, H * 0.64), (h.get("place_text") or "").upper(), font=font(HEAVY, 58 * u), fill=WHITE, anchor="mm",
               stroke_width=int(4 * u), stroke_fill=INK)

    def k_ppsf(self, base, shot, tl, dur):
        W, H, u = self.W, self.H, self.u
        me = shot["house"]
        vals = [(i, h["ppsf"]) for i, h in enumerate(self.houses) if h.get("ppsf")]
        if not vals:
            return
        vals.sort(key=lambda x: x[1])
        top = max(v for _, v in vals)
        n = len(vals)
        self.chip(base, "PRICE PER SQ FT", tl)
        area_h = H * 0.70
        gap = area_h / n
        bh = min(70 * u, gap * 0.72)
        y0 = H * 0.17 + (area_h - gap * n) / 2
        x0, maxw = W * 0.30, W * 0.55
        d = ImageDraw.Draw(base)
        for j, (i, v) in enumerate(vals):
            g = ease_out((tl - 0.2 - 0.06 * j) / 0.6)
            if g <= 0:
                continue
            h = self.houses[i]
            y = y0 + j * gap + (gap - bh) / 2
            mine = i == me
            col = GOLD if mine else (88, 100, 122)
            d.rounded_rectangle((x0, y, x0 + max(bh, maxw * v / top * g), y + bh), radius=int(bh / 2), fill=col + (255,))
            ft = font(BOLD if not mine else HEAVY, (30 if not mine else 36) * u)
            d.text((x0 - 24 * u, y + bh / 2), f"#{h['rank']}  {(h.get('city') or '')[:16].upper()}", font=ft,
                   fill=(WHITE if mine else (200, 206, 216)), anchor="rm")
            d.text((x0 + max(bh, maxw * v / top * g) + 18 * u, y + bh / 2), f"${v * g:,.0f}", font=ft,
                   fill=(GOLD if mine else (210, 214, 222)), anchor="lm")

    def k_board(self, base, shot, tl, dur):
        W, H, u = self.W, self.H, self.u
        hs = sorted(self.houses, key=lambda h: h["rank"])
        n = len(hs)
        cols = 1 if n <= 6 else 2
        per = math.ceil(n / cols)
        self.chip(base, "THE FULL COUNTDOWN", tl)
        area_top, area_h = H * 0.15, H * 0.78
        rh = min(150 * u, area_h / per)
        cw = (W - 160 * u) / cols
        order = sorted(range(n), key=lambda k: -hs[k]["rank"])   # reveal from #N up to #1
        for step, k in enumerate(order):
            h = hs[k]
            r = ease_out((tl - 0.3 - step * min(0.5, (dur - 2) / max(1, n))) / 0.4)
            if r <= 0:
                continue
            c, row = divmod(k, per)
            x = 80 * u + c * cw + 60 * u * (1 - r)
            y = area_top + row * rh
            box = Image.new("RGBA", (int(cw - 30 * u), int(rh - 16 * u)), (0, 0, 0, 0))
            bd = ImageDraw.Draw(box)
            gold = h["rank"] == 1
            bd.rounded_rectangle((0, 0, box.width - 1, box.height - 1), radius=int(16 * u),
                                 fill=(GOLD + (245,)) if gold else (255, 255, 255, 235))
            th_w = int(box.height * 1.5)
            p = self.pic(h.get("hero"))
            if p:
                thumb = cover(load(p), (th_w, box.height - int(16 * u))).convert("RGBA")
                thumb.putalpha(rounded(thumb.size, int(10 * u), (255, 255, 255, 255)).split()[3])
                box.alpha_composite(thumb, (int(8 * u) + int(96 * u), int(8 * u)))
            bd.text((int(52 * u), box.height / 2), f"#{h['rank']}", font=font(HEAVY, 52 * u), fill=INK, anchor="mm")
            tx = int(8 * u + 96 * u + th_w + 22 * u)
            bd.text((tx, box.height * 0.36), (h.get("place_text") or "")[:24].upper(), font=font(BOLD, 30 * u), fill=INK, anchor="lm")
            bd.text((tx, box.height * 0.70), h.get("price_text") or "", font=font(HEAVY, 40 * u),
                    fill=(INK if gold else (20, 120, 60)), anchor="lm")
            a = box.split()[3].point(lambda v: int(v * r))
            box.putalpha(a)
            base.alpha_composite(box, (int(x), int(y)))


# ------------------------------------------------------------------ encode (same as Prepper Host, with this drawer)
def _encode_shot(args):
    spec, assets, i, f0, f1, out, crf = args
    shot = dict(spec["shots"][i], i=i)
    dr = HCDrawer(spec, assets)
    W, H = spec["size"]
    fps = spec["fps"]
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
                          "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p",
                          "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", out], stdin=subprocess.PIPE)
    try:
        for fr in range(f0, f1):
            p.stdin.write(dr.frame(shot, fr / fps).tobytes())
    finally:
        p.stdin.close()
        p.wait()
        dr.close()
    if p.returncode:
        raise RuntimeError(f"ffmpeg failed on shot {i}")
    return i


def render_picture(spec, assets, out, workers=None, progress=None, cancel=None, crf=19):
    fps = spec["fps"]
    if spec.get("voice_path") and "env" not in assets:
        assets = dict(assets, env=voice_envelope(spec["voice_path"], fps, spec["duration"]))
    shots = spec["shots"]
    total = int(round(spec["duration"] * fps))
    starts = [int(round(s["t0"] * fps)) for s in shots] + [total]
    starts[0] = 0
    with tempfile.TemporaryDirectory() as wd:
        jobs = [(spec, assets, i, starts[i], max(starts[i] + 1, starts[i + 1]), os.path.join(wd, f"s{i:04d}.mp4"), crf)
                for i in range(len(shots))]
        workers = workers or max(1, min(6, (os.cpu_count() or 4) - 2))
        made = set()

        def tick():
            if progress:
                progress(len(made) / len(jobs), f"drawing shot {len(made)}/{len(jobs)}")
            if cancel and cancel():
                raise Stopped("Stopped.")

        if workers > 1:
            try:
                import multiprocessing as mp
                with ProcessPoolExecutor(max_workers=workers, mp_context=mp.get_context("spawn")) as ex:
                    futs = {ex.submit(_encode_shot, j): j[2] for j in jobs}
                    try:
                        for fu in as_completed(futs):
                            made.add(fu.result())
                            tick()
                    except Stopped:
                        for g in futs:
                            g.cancel()
                        raise
            except Stopped:
                raise
            except Exception as e:  # noqa: BLE001 - finish on this core
                if progress:
                    progress(len(made) / len(jobs), f"workers failed ({type(e).__name__}); drawing on one core")
        for j in jobs:
            if j[2] not in made:
                made.add(_encode_shot(j))
                tick()
        lst = os.path.join(wd, "list.txt")
        with open(lst, "w") as fh:
            for j in jobs:
                fh.write(f"file '{j[5]}'\n")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", str(out)], check=True)
    return out


# ------------------------------------------------------------------ sound
def mix(spec, out_wav, sound="music"):
    """Prepper Host's mix with the countdown effects and an upbeat bed."""
    old_sfx, old_bed, old_dir = dict(ph.SFX), ph.MUSIC_BED, ph.MUSIC_DIR
    try:
        ph.SFX.clear()
        ph.SFX.update(SFX)
        ph.MUSIC_DIR = ROOT / "assets" / "music"
        ph.MUSIC_BED = spec.get("music") or MUSIC[0]
        return ph.mix(spec, out_wav, sound=sound)
    finally:
        ph.SFX.clear()
        ph.SFX.update(old_sfx)
        ph.MUSIC_BED, ph.MUSIC_DIR = old_bed, old_dir


def host_cutout(host_dir):
    """The host's portrait with its plain studio background taken away (cached as cutout.png), or None.
    The background is found as the smooth, edge-free area joined to the top / left / right borders."""
    from scipy import ndimage as ndi
    d = Path(host_dir or "")
    out, src_p = d / "cutout.png", d / "portrait.png"
    if out.is_file():
        return out
    if not src_p.is_file():
        return None
    src = Image.open(src_p).convert("RGB")
    s = 900 / max(src.size)
    a = np.asarray(src.resize((int(src.width * s), int(src.height * s))).filter(ImageFilter.GaussianBlur(1.5))).astype(np.float32)
    g = sum(np.hypot(ndi.sobel(a[..., c], 0), ndi.sobel(a[..., c], 1)) for c in range(3))
    lab, _ = ndi.label(ndi.binary_erosion(g < 28, iterations=1))
    seeds = (set(np.unique(lab[:3, :])) | set(np.unique(lab[:, :3])) | set(np.unique(lab[:, -3:]))) - {0}
    fg = ~ndi.binary_dilation(np.isin(lab, list(seeds)), iterations=2)
    fg = ndi.binary_fill_holes(ndi.binary_opening(fg, iterations=3))
    lab2, n2 = ndi.label(fg)
    if n2 == 0:
        return None
    fg = lab2 == (1 + int(np.argmax(ndi.sum(fg, lab2, range(1, n2 + 1)))))
    m = Image.fromarray((fg * 255).astype(np.uint8)).resize(src.size, Image.BILINEAR).filter(ImageFilter.GaussianBlur(2.2))
    im = src.convert("RGBA")
    im.putalpha(m)
    im.crop(im.getbbox()).save(out)
    return out


def _place_name(spec):
    """'West Virginia' from the title ('13 Cheapest Homes in West Virginia Right Now (...)')."""
    import re
    t = str(spec.get("title") or "")
    m = re.search(r"\b(?:in|near|around)\s+([^()]+?)(?:\s+right now|\s+for sale)?\s*(?:\(|$)", t, re.I)
    return (m.group(1) if m else "").strip()


def thumbnail(spec, out):
    """Reference look: one bright full-bleed house photo, its price big in yellow on a navy glass box (top left),
    the place name huge in white (bottom left), and the host cut out of his background on the right."""
    from PIL import ImageEnhance
    W, H = 1280, 720
    hs = sorted(spec.get("houses") or [], key=lambda h: h["rank"])
    pics = spec["assets"]["pictures"]
    # the house the hook opens on (the biggest one that isn't number one) shows best; its own price goes on it
    if len(hs) > 1:
        big = max((h for h in hs[1:] if h.get("beds") and pics.get(h.get("hero"))),
                  key=lambda h: (h.get("beds") or 0) * 1000 + (h.get("sqft") or 0), default=None)
        if big is not None:
            hs = [big] + [h for h in hs if h is not big]
    p = pics.get(hs[0]["hero"]) if hs else None
    host = spec.get("host") or {}
    cut = host_cutout(host.get("dir")) if host.get("dir") else None
    # the house sits left of centre when the host stands on the right
    photo = Image.open(p or spec["assets"]["fallback"]).convert("RGB")
    photo = ImageEnhance.Color(photo).enhance(1.28)
    photo = ImageEnhance.Contrast(photo).enhance(1.08)
    photo = ImageEnhance.Brightness(photo).enhance(1.05)
    photo = ImageEnhance.Sharpness(photo).enhance(1.4)
    if cut:
        pw = int(W * 0.8)
        im = Image.new("RGBA", (W, H))
        im.paste(cover(photo, (W, H)).filter(ImageFilter.GaussianBlur(18)), (0, 0))
        im.paste(cover(photo, (pw, H)), (0, 0))
        fade = Image.linear_gradient("L").rotate(90).resize((120, H))    # soft join into the blurred right side
        edge = cover(photo, (pw, H)).crop((pw - 120, 0, pw, H))
        im.paste(edge, (pw - 120, 0), fade)
    else:
        im = cover(photo, (W, H)).convert("RGBA")
    d = ImageDraw.Draw(im)
    NAVYB = (16, 40, 86)
    # price, top left, with a question mark like the reference
    if hs:
        txt = (hs[0].get("price_text") or "").strip()
        if txt:
            txt += "?"
            ft = font(HEAVY, 132)
            tw = d.textlength(txt, font=ft)
            box = Image.new("RGBA", (int(tw + 64), 170), (0, 0, 0, 0))
            ImageDraw.Draw(box).rounded_rectangle((0, 0, box.width - 1, box.height - 1), radius=26, fill=NAVYB + (175,))
            ImageDraw.Draw(box).text((box.width / 2, box.height / 2 + 4), txt, font=ft, fill=GOLD, anchor="mm",
                                     stroke_width=4, stroke_fill=NAVYB)
            im.alpha_composite(box, (14, 22))
    # the host, right, bottom-anchored, white outline + soft shadow
    if cut:
        c = Image.open(cut).convert("RGBA")
        hh = int(H * 0.84)
        c = c.resize((int(c.width * hh / c.height), hh), Image.LANCZOS)
        a = c.getchannel("A")
        ring = a.filter(ImageFilter.MaxFilter(13))
        outline = Image.new("RGBA", c.size, WHITE + (0,))
        outline.putalpha(ring)
        shadow = Image.new("RGBA", c.size, (0, 0, 0, 0))
        shadow.putalpha(ring.filter(ImageFilter.GaussianBlur(14)).point(lambda v: int(v * 0.55)))
        x = W - c.width + int(c.width * 0.08)
        y = H - c.height + 6
        im.alpha_composite(shadow, (x - 10, y + 6))
        im.alpha_composite(outline, (x, y))
        im.alpha_composite(c, (x, y))
    # the place (over the host, like the reference), bottom left, huge white with a navy edge
    place = _place_name(spec).upper()
    if place:
        px = 150
        ft = font(HEAVY, px)
        limit = W * 0.94
        while d.textlength(place, font=ft) > limit and px > 60:
            px -= 4
            ft = font(HEAVY, px)
        d.text((22, H - 24), place, font=ft, fill=WHITE, anchor="ls", stroke_width=max(6, px // 18), stroke_fill=NAVYB)
    out = Path(out)
    im.convert("RGB").save(out, "JPEG", quality=92)
    return out
