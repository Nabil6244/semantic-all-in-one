"""Can You Spot Which One Is Missing? - 12:00 low-stimulation 2D memory game.

python3 -m memorygame.game --stills            contact sheet of key moments (no video)
python3 -m memorygame.game --render [--out F]  the full 1920x1080 30 fps video with the sung songs and narration

timeline (build) -> frame(t) (PIL) -> ffmpeg; narration = Edge TTS (cached), songs = memorygame/songs/*.mp3 (ACE-Step XL).
"""
import argparse
import hashlib
import json
import math
import os
import random
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from memorygame import art
from memorygame import script as S

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
W, H, FPS = 1920, 1080, 30
TOTAL = 720.0

CREAM, HONEY, HONEY_D, SAGE, TRIM = (255, 248, 238), (201, 154, 107), (179, 131, 84), (200, 222, 192), (255, 253, 249)
PEACH, BUTTER, INK = (246, 200, 168), (247, 220, 136), (74, 63, 53)
SHELF_Y, BASE_Y = 640, 655
VOICE = {"voice": "en-US-JennyNeural", "rate": "-14%", "pitch": "+0Hz"}
SONG = {"a": ("song_a2.mp3", 0, 22.0), "b": ("song_b2.mp3", 0, 8.5), "c": ("song_c2.mp3", 0, 29.0), "d": ("song_d2.mp3", 0, 32.5)}
STAR_COL = [(246, 200, 168), (247, 220, 136), (200, 222, 192), (214, 196, 238), (190, 220, 245)]


def ease(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


# ================================================================ narration
def speak(texts):
    """-> {text: (mp3, duration, words)}; one Edge job for every missing line (cached by text)."""
    vd = os.path.join(OUT, "voice")
    os.makedirs(vd, exist_ok=True)
    job, res = {"lines": []}, {}
    for t in sorted(set(texts)):
        key = hashlib.sha1(json.dumps([VOICE, t]).encode()).hexdigest()[:12]
        mp3 = os.path.join(vd, f"n_{key}.mp3")
        res[t] = mp3
        job["lines"].append({"text": t, "out": mp3, **VOICE})
    jp = os.path.join(vd, "tts.json")
    json.dump(job, open(jp, "w"))
    subprocess.run([sys.executable, os.path.join(ROOT, "cartoon3d-engine/tools/tts_words.py"), jp], check=True)
    out = {}
    for t, mp3 in res.items():
        words = json.load(open(mp3 + ".words.json"))
        dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", mp3]))
        out[t] = (mp3, dur, words)
    return out


def all_texts():
    t = list(S.INTRO_LINES) + list(S.STRETCH_LINES) + [S.OUTRO_LINE]
    for r in S.ROUNDS:
        for st in r["steps"]:
            if st[0] == "say":
                t.append(st[1])
            elif st[0] == "reveal":
                t.append(st[1])
    return t


# ================================================================ timeline
def slots(n, span=1020):
    gap = min(310, span / max(1, n - 1)) if n > 1 else 0
    return [960 + (i - (n - 1) / 2) * gap for i in range(n)]


def build(pad, vo):
    """Everything that happens, in seconds. pad = extra seconds added to every hold / think slot."""
    TL = {"lines": [], "rounds": [], "songs": [], "fx": [], "fizz": [], "fades": [], "stars": [], "segs": {}}
    t = 0.0

    def say(text, at):
        mp3, dur, words = vo[text]
        TL["lines"].append({"t": at, "mp3": mp3, "dur": dur, "words": [[w["t0"], w["t1"]] for w in words]})
        return at + dur, words

    def word_t(words, prefix, after=0.0):
        for w in words:
            if w["text"].lower().startswith(prefix.lower()) and w["t0"] >= after:
                return w["t0"]
        return 0.4

    # ---- chapter 1: song A, curtain tease, welcome lines
    TL["songs"].append({"stem": "a", "t": 0.0})
    TL["segs"]["intro"] = [0.0, 60.0]
    t = 24.0
    for i, line in enumerate(S.INTRO_LINES):
        end, _ = say(line, t)
        if i == 1:
            TL["fizz"].append((t, end + 1.8, "wave"))
        t = end + (2.5 if i in (1, 3) else 0.6)
    t = max(t, 59.2)

    # ---- rounds
    cur = t
    for ri, R in enumerate(S.ROUNDS):
        if ri == 3:                                           # chapter 5: halfway stretch break between round 3 and 4
            TL["fades"].append(cur)
            s0 = cur + 0.4
            TL["songs"].append({"stem": "c", "t": s0 + 0.3})
            TL["segs"]["stretch"] = [s0, s0 + 50.0]
            TL["fizz"].append((s0, s0 + 50.0, "stretch"))
            e, _ = say(S.STRETCH_LINES[0], s0 + 31.5)
            e, _ = say(S.STRETCH_LINES[1], e + 1.5 + 0.5 * pad)
            cur = max(e + 1.2, s0 + 50.0)
        TL["fades"].append(cur)
        n = len(R["items"])
        rd = {"t0": cur + 0.4, "items": R["items"], "n": n, "target": R["target"], "label": R["label"], "gap": R["gap"],
              "title": R["title"], "bounce": {i: [] for i in range(n)}, "spot": [], "think": [], "chin": []}
        t = rd["t0"] + 1.3
        for st in R["steps"]:
            k = st[0]
            if k == "say":
                end, words = say(st[1], t)
                after = 0.0
                for pref, idx in st[2]:
                    tb = t + word_t(words, pref, after)
                    after = tb - t + 0.05
                    rd["bounce"][idx].append(tb)
                    TL["fx"].append({"t": tb, "k": "note", "i": idx})
                t = end + 0.55
            elif k == "hold":
                rd["spot"].append((t, t + st[1] + pad))
                t += st[1] + pad
            elif k == "jingle":
                rd["t_cd"], rd["t_cu"] = t, t + 7.3
                rd["t_rm"] = t + 1.6
                TL["songs"].append({"stem": "b", "t": t + 0.2})
                TL["fx"] += [{"t": t, "k": "whoosh"}, {"t": t + 7.3, "k": "whoosh"}]
                TL["fizz"].append((t + 0.1, t + 7.4, "cover"))
                t += 8.6
            elif k == "think":
                rd["think"].append((t, t + st[1] + pad))
                TL["fizz"].append((t + 0.2, t + st[1] + pad, "chin"))
                for j in range(int(st[1] + pad)):
                    TL["fx"].append({"t": t + 0.5 + j, "k": "tick"})
                t += st[1] + pad
            elif k == "reveal":
                rd["t_reveal"], rd["t_float0"], rd["t_float1"] = t, t + 1.5, t + 2.7
                rd["t_label"] = t + 2.9
                end, _ = say(st[1], t + 0.4)
                TL["fizz"].append((t, t + 3.4, "peek"))
                TL["fx"] += [{"t": t + 2.7, "k": "chime"}, {"t": t + 2.8, "k": "sparkle"}]
                t = max(end + 0.5, t + 6.0)
                TL["stars"].append(t)
                TL["fx"].append({"t": t, "k": "starbell"})
                t += 0.3
        rd["t1"] = t + 1.2
        TL["rounds"].append(rd)
        cur = rd["t1"]

    # ---- finale
    TL["fades"].append(cur)
    f0 = cur + 0.4
    TL["segs"]["finale"] = [f0, f0 + 50.0]
    TL["songs"].append({"stem": "d", "t": f0 + 0.3})
    end, _ = say(S.OUTRO_LINE, f0 + 34.0)
    TL["total"] = f0 + 50.0
    TL["fades"].append(TL["total"] - 0.6)
    return TL


def timeline():
    texts = all_texts()
    vo = speak(texts)
    t0 = build(0.0, vo)["total"]
    nslots = sum(1 for r in S.ROUNDS for st in r["steps"] if st[0] in ("hold", "think")) + 1
    pad = max(-0.9, (TOTAL - t0) / nslots)
    tl = build(pad, vo)
    tl["pad"] = pad
    tl["fx"].sort(key=lambda e: e["t"])
    return tl


# ================================================================ drawing
def font(size):
    for p in ("/System/Library/Fonts/SFNSRounded.ttf", "/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf"):
        if os.path.exists(p):
            f = ImageFont.truetype(p, size)
            try:
                f.set_variation_by_name("Black")
            except Exception:
                pass
            return f
    return ImageFont.load_default()


def fizz_sprites():
    path = os.path.join(art.CACHE, "fizz_open.png")
    if not os.path.exists(path):
        import importlib.util
        spec = importlib.util.spec_from_file_location("rigmod", os.path.join(ROOT, "cartoon2d/rig.py"))
        rig = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rig)
        src = Image.open(os.path.join(ROOT, "cartoon2d/cast/fizz/source.png"))
        rgba = rig.cutout(src)
        rgba = rgba if isinstance(rgba, Image.Image) else Image.fromarray(rgba)
        rgba = rgba.crop((100, 100, 668, 1010))
        rgba.save(path)
    op = Image.open(path).convert("RGBA")
    cl = op.copy()
    d = ImageDraw.Draw(cl)
    for cx, cy, rx, ry in ((275, 446, 38, 30), (486, 446, 38, 30)):
        cx, cy = cx - 100, cy - 100
        d.ellipse([cx - rx - 4, cy - ry - 4, cx + rx + 4, cy + ry + 4], fill=(243, 131, 55))
        d.arc([cx - rx + 4, cy - 12, cx + rx - 4, cy + 16], 20, 160, fill=(60, 30, 20), width=7)
    return op, cl


class Painter:
    def __init__(self, tl):
        self.tl = tl
        self.rounds = tl["rounds"]
        self.fz_open, self.fz_closed = fizz_sprites()
        self.items = {}
        self.bg = self._bg()
        self.curtain = self._curtain()
        self.glow = self._glow()
        self.f_label, self.f_hud = font(96), font(40)
        self.motes = [(random.Random(i).uniform(0, W), random.Random(i + 99).uniform(0, H), random.Random(i + 7).uniform(0.3, 1.0))
                      for i in range(16)]
        self.stars_done = tl["stars"]
        self.words = sorted((ln["t"] + a, ln["t"] + b) for ln in tl["lines"] for a, b in ln["words"])
        self.word_starts = [w[0] for w in self.words]

    # ---------------- static art
    def _bg(self):
        im = Image.new("RGB", (W, H), CREAM)
        d = ImageDraw.Draw(im)
        for x in range(0, W, 160):                            # faint wallpaper stripes
            d.rectangle([x, 0, x + 80, 930], fill=(255, 245, 232))
        d.rectangle([0, 930, W, H], fill=(246, 226, 200))     # floor
        d.rectangle([0, 920, W, 932], fill=(232, 204, 170))
        d.rounded_rectangle([1470, 90, 1770, 390], 28, fill=(206, 228, 240), outline=HONEY, width=14)   # window
        d.line([(1620, 90), (1620, 390)], fill=HONEY, width=10)
        d.line([(1470, 240), (1770, 240)], fill=HONEY, width=10)
        d.ellipse([1500, 280, 1590, 330], fill=(255, 255, 255))
        d.ellipse([1540, 262, 1620, 320], fill=(255, 255, 255))
        beam = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(beam).polygon([(1470, 390), (1770, 390), (1500, 930), (700, 930)], fill=(255, 238, 190, 46))
        im.paste(beam, (0, 0), beam)
        d = ImageDraw.Draw(im)
        for x in (540, 1380):                                 # brackets
            d.polygon([(x, 700), (x + 70, 700), (x + 70, 790), (x, 700)], fill=HONEY_D)
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle([390, 706, 1530, 740], 18, fill=(160, 110, 70, 70))
        im.paste(sh, (0, 0), sh)
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([400, SHELF_Y, 1520, 704], 16, fill=HONEY, outline=HONEY_D, width=5)
        d.rounded_rectangle([400, SHELF_Y, 1520, SHELF_Y + 18], 14, fill=(214, 172, 124))
        d.rectangle([400, 684, 1520, 704], fill=HONEY_D)
        for x in (700, 1190):
            d.line([(x, SHELF_Y + 24), (x + 120, SHELF_Y + 24)], fill=(188, 140, 94), width=4)
        return im

    def _curtain(self):
        ch = H + 70
        im = Image.new("RGBA", (W, ch), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, W, H], fill=SAGE)
        for x in range(0, W, 120):                            # soft linen folds
            d.rectangle([x, 0, x + 55, H], fill=(190, 214, 182))
            d.rectangle([x + 55, 0, x + 66, H], fill=(214, 232, 206))
        for x in range(0, W + 90, 90):                        # scalloped trim
            d.pieslice([x - 45, H - 45, x + 45, H + 45], 0, 180, fill=SAGE)
            d.arc([x - 45, H - 45, x + 45, H + 45], 0, 180, fill=TRIM, width=14)
        d.rectangle([0, H - 12, W, H - 2], fill=TRIM)
        d.rectangle([0, 0, W, 34], fill=HONEY_D)
        return im

    def _glow(self):
        g = np.zeros((420, 700), np.uint8)
        yy, xx = np.mgrid[0:420, 0:700]
        r = np.sqrt(((xx - 350) / 350.0) ** 2 + ((yy - 210) / 210.0) ** 2)
        g[:] = (np.clip(1 - r, 0, 1) ** 1.5 * 90).astype(np.uint8)
        im = Image.new("RGBA", (700, 420), (255, 232, 170, 0))
        im.putalpha(Image.fromarray(g))
        return im

    def item(self, name, size):
        k = (name, size)
        if k not in self.items:
            self.items[k] = art.obj(name, 300).resize((size, size), Image.LANCZOS) if size != 300 else art.obj(name, 300)
        return self.items[k]

    # ---------------- state at time t
    def round_at(self, t):
        for r in self.rounds:
            if r["t0"] - 0.5 <= t < r["t1"] + 0.5:
                return r
        return None

    def item_xy(self, r, i, t):
        base = slots(r["n"])
        x = base[i]
        if r["gap"] == "recenter" and "t_rm" in r:
            others = [j for j in range(r["n"]) if j != r["target"]]
            rc = dict(zip(others, slots(len(others))))
            if i in rc:
                a = ease((t - (r["t_rm"] - 0.2)) / 0.7)           # slide together behind the curtain
                b = ease((t - r["t_float0"]) / 1.0) if "t_float0" in r else 0
                x = base[i] + (rc[i] - base[i]) * (a - b if t > r["t_rm"] else 0)
                x = base[i] + (rc[i] - base[i]) * max(0.0, min(1.0, a * (1 - b)))
        return x

    def bounce(self, r, i, t):
        for tb in r["bounce"][i]:
            u = (t - tb) / 0.6
            if 0 <= u <= 1:
                return 1 + 0.12 * math.sin(math.pi * ease(u)) * 1.0
        return 1.0

    def mouth_open(self, t):
        """0 = closed smile, up to 1 = wide open: opens on every spoken word, a little different each time."""
        import bisect
        k = bisect.bisect_right(self.word_starts, t) - 1
        if k < 0:
            return 0.0
        a, b = self.words[k]
        if t > b + 0.04:
            return 0.0
        u = (t - a) / max(0.12, b - a)
        return 0.35 + 0.65 * abs(math.sin(math.pi * u * (1.6 + 0.5 * (k % 3)))) * (0.7 + 0.3 * ((k * 7) % 5) / 4)

    def fizz_pose(self, t):
        x, bot, sc, rot, closed, hold = 205.0, 1105.0, 1.0, 0.0, False, False
        sc *= 1 + 0.012 * math.sin(t * 1.9)
        if (t % 3.7) < 0.14:
            closed = True
        for a, b, m in self.tl["fizz"]:
            if not (a <= t <= b):
                continue
            u = t - a
            if m == "wave":
                rot = 5 * math.sin(u * 8.8)
                bot -= 10 * abs(math.sin(u * 4.4))
            elif m == "cover":
                closed = True
                rot = -3 * ease(min(1, u / 0.6))
            elif m == "chin":
                rot = -4 * ease(min(1, u / 0.7))
            elif m == "peek":
                g = ease(u / 0.9) * (1 - ease((u - 2.5) / 0.9))
                x += (960 - 205) * g
                hold = u < 1.6
                sc *= 1 + 0.22 * g
            elif m == "stretch":
                p = u / (b - a)
                x, bot, sc = 960.0, 1090.0, 1.3
                if u < 6:
                    sc *= 1 + 0.06 * math.sin(math.pi * u / 6)
                elif u < 14:
                    rot = 7 * math.sin((u - 6) * 5)
                elif u < 22:
                    sc *= 1 + 0.025 * abs(math.sin((u - 14) * 4.2))
                    bot -= 14 * abs(math.sin((u - 14) * 4.2))
                elif u < 31:
                    sc *= 1 + 0.045 * math.sin(math.pi * (u - 22) / 9)
                else:
                    sc *= 1 + 0.02 * math.sin(u * 1.2)
        return x, bot, sc, rot, closed, hold

    # ---------------- frame
    def frame(self, t):
        tl = self.tl
        im = self.bg.copy()
        seg_s, seg_f = tl["segs"]["stretch"], tl["segs"]["finale"]
        intro = t < 60.0
        r = self.round_at(t)
        # stretch chapter: cream rug + floating clouds
        if seg_s[0] - 0.5 <= t < seg_s[1] + 0.5:
            self.stretch_scene(im, t - seg_s[0])
        if t < 24:                                            # dust motes in the sunbeam
            d = ImageDraw.Draw(im, "RGBA")
            for x, y, s in self.motes:
                xx, yy = (x + 14 * t * s) % W, (y - 9 * t * s) % H
                d.ellipse([xx - 3 * s, yy - 3 * s, xx + 3 * s, yy + 3 * s], fill=(255, 240, 200, 150))
        if r is not None:
            self.draw_round(im, r, t)
        if seg_f[0] <= t:
            self.draw_finale(im, t - seg_f[0])
        # fizz (in front of the curtain)
        self.draw_fizz(im, t, r)
        # curtain
        cy = self.curtain_y(t, r)
        if cy is not None:
            im.paste(self.curtain, (0, int(cy)), self.curtain)
            if r is not None and "t_cd" in r and r["t_cd"] + 1.2 < t < r["t_cu"]:
                self.draw_dots(im, t - r["t_cd"])
        # zoom
        z = self.zoom(t)
        if z > 1.0005:
            cw, chh = W / z, H / z
            im = im.crop((int((W - cw) / 2), int((H - chh) / 2), int((W + cw) / 2), int((H + chh) / 2))).resize((W, H), Image.BILINEAR)
        d = ImageDraw.Draw(im, "RGBA")
        self.draw_hud(im, t)
        # cross-dissolve through cream
        a = max([max(0.0, 1 - abs(t - f) / 0.45) for f in tl["fades"]] + [0.0])
        if a > 0:
            im = Image.blend(im, Image.new("RGB", (W, H), CREAM), ease(a))
        zo = ease((t - (self.tl["segs"]["finale"][1] - 15)) / 8)
        if zo > 0:                                            # gentle zoom-out: clean cream panels for the YouTube end cards
            k = 1 - 0.18 * zo
            small = im.resize((int(W * k), int(H * k)), Image.BILINEAR)
            back = Image.new("RGB", (W, H), CREAM)
            back.paste(small, ((W - small.width) // 2, (H - small.height) // 2))
            im = back
        return im

    def zoom(self, t):
        seg_f = self.tl["segs"]["finale"]
        if t < 60:
            z = 1.0 + 0.04 * ease((t - 10) / 12) if t < 34 else 1.04 - 0.04 * ease((t - 34) / 14)
            return z
        if t > seg_f[1] - 15:
            return 1.0
        return 1.0 + 0.012 * (1 + math.sin(t * 0.35))

    def curtain_y(self, t, r):
        if t < 22 and t >= 10:                                # tease: peeks down from the top edge
            return -(H + 70) + 150 * math.sin(math.pi * min(1, (t - 10) / 12)) ** 0.8
        if r is None or "t_cd" not in r:
            return None
        if r["t_cd"] <= t < r["t_cd"] + 1.2:
            return -(H + 70) + (H + 70) * ease((t - r["t_cd"]) / 1.2)
        if r["t_cd"] + 1.2 <= t < r["t_cu"]:
            return 0
        if r["t_cu"] <= t < r["t_cu"] + 1.2:
            return -(H + 70) * ease((t - r["t_cu"]) / 1.2)
        return None

    def draw_dots(self, im, u):
        d = ImageDraw.Draw(im, "RGBA")
        for k, x in enumerate((760, 960, 1160)):
            on = u - (1.9 + k * 1.0)
            if on > 0:
                pulse = 1 + 0.12 * math.sin(on * 5)
                rr = 46 * pulse * ease(on / 0.4)
                d.ellipse([x - rr * 1.5, 540 - rr * 1.5, x + rr * 1.5, 540 + rr * 1.5], fill=(255, 244, 214, 90))
                d.ellipse([x - rr, 540 - rr, x + rr, 540 + rr], fill=STAR_COL[k + 1] + (255,))

    def draw_fizz(self, im, t, r):
        x, bot, sc, rot, closed, hold = self.fizz_pose(t)
        sp = self.fz_closed if closed else self.fz_open
        h = int(sp.height * 0.70 * sc)
        w = int(sp.width * 0.70 * sc)
        s = sp.resize((w, h), Image.BILINEAR)
        if abs(rot) > 0.05:
            s = s.rotate(rot, resample=Image.BICUBIC, center=(w // 2, h - 4))
        mo = self.mouth_open(t)
        if mo > 0.05:                                          # talking: an open mouth over the smile
            f = 0.70 * sc
            mx, my = 284 * f, 436 * f
            ld = ImageDraw.Draw(s)
            rx, ry = 40 * f * (0.7 + 0.3 * mo), 34 * f * mo
            ld.ellipse([mx - rx - 3 * f, my - ry - 3 * f, mx + rx + 3 * f, my + ry + 3 * f], fill=(250, 240, 228, 255))
            ld.ellipse([mx - rx, my - ry * 0.55, mx + rx, my + ry], fill=(92, 36, 30, 255), outline=(60, 25, 20, 255), width=max(2, int(4 * f)))
            ld.ellipse([mx - rx * 0.55, my + ry * 0.25, mx + rx * 0.55, my + ry * 0.95], fill=(232, 120, 120, 255))
        im.paste(s, (int(x - w / 2), int(bot - h)), s)
        if hold and r is not None and "t_reveal" in r:       # holding the missing object at his chest
            o = self.item(r["items"][r["target"]], 220)
            im.paste(o, (int(x - 110), int(bot - h * 0.40 - 30)), o)

    def draw_round(self, im, r, t):
        n, tgt = r["n"], r["target"]
        size = 300 if n <= 4 else 250
        d = ImageDraw.Draw(im, "RGBA")
        t_rm, t_f1 = r.get("t_rm", 1e9), r.get("t_float1", 1e9)
        gone = t_rm <= t < t_f1
        # dotted silhouette where the target was (rounds 1-3 keep the gap)
        if gone and r["gap"] == "silhouette" and not (r["t_cd"] <= t < r["t_cu"] + 0.2):
            x = slots(n)[tgt]
            for k in range(28):
                a = k / 28 * 2 * math.pi
                d.ellipse([x + 130 * math.cos(a) - 4, BASE_Y - 140 + 130 * math.sin(a) - 4,
                           x + 130 * math.cos(a) + 4, BASE_Y - 140 + 130 * math.sin(a) + 4], fill=PEACH + (230,))
        # spotlight sweep during holds
        for a, b in r["spot"]:
            if a <= t <= b:
                u = (t - a) / (b - a)
                im.paste(self.glow, (int(300 + 1000 * u - 350 + 0), SHELF_Y - 330), self.glow)
        for i in range(n):
            if i == tgt and (t_rm <= t < r.get("t_float0", 1e9) or (r.get("t_float0") and t_rm <= t < t_f1)):
                if t < r["t_float0"]:
                    continue
            drop = ease((t - (r["t0"] + 0.15 * i)) / 0.9)
            if drop <= 0:
                continue
            x = self.item_xy(r, i, t) if not (i == tgt and t >= r.get("t_float0", 1e9)) else None
            sc = self.bounce(r, i, t)
            y_bot = BASE_Y - 120 * (1 - drop)
            if i == tgt and t >= r.get("t_float0", 1e9):
                u = ease((t - r["t_float0"]) / (r["t_float1"] - r["t_float0"]))
                fx, fy = self.fizz_pose(t)[0], 1010 - 340
                tx = slots(n)[tgt]
                x = fx + (tx - fx) * u
                y_bot = (fy + 110) + (BASE_Y - (fy + 110)) * u - 90 * math.sin(math.pi * u)
                sc *= 0.88 + 0.12 * u
            s = int(size * sc)
            spr = self.item(r["items"][i], s)
            if drop < 1:
                spr = spr.copy()
                spr.putalpha(spr.getchannel("A").point(lambda v, k=drop: int(v * k)))
            im.paste(spr, (int(x - s / 2), int(y_bot - s * 0.95)), spr)
        # stars twinkle around the returned object, label under it
        if "t_float1" in r and r["t_float1"] <= t < r["t_float1"] + 2.4:
            u = t - r["t_float1"]
            x = slots(n)[tgt]
            for k in range(5):
                a = k * 2 * math.pi / 5 + 0.4
                rad = 150 + 26 * math.sin(u * 2 + k)
                sx, sy = x + rad * math.cos(a) * 1.15, BASE_Y - 130 + rad * math.sin(a) * 0.9
                sz = 20 * (0.6 + 0.5 * math.sin(u * 4 + k)) * ease(u / 0.3) * (1 - ease((u - 1.9) / 0.5))
                self.star(d, sx, sy, max(0, sz), STAR_COL[k] + (235,))
        if "t_label" in r and r["t_label"] <= t < r["t_label"] + 2.5:
            u = t - r["t_label"]
            al = int(255 * min(ease(u / 0.4), 1 - ease((u - 2.1) / 0.4)))
            txt = r["label"]
            f = self.f_label
            tw = d.textlength(txt, font=f)
            x0, y0 = 960 - tw / 2 - 52, 770
            lay = Image.new("RGBA", (int(tw + 104), 150), (0, 0, 0, 0))
            ld = ImageDraw.Draw(lay)
            ld.rounded_rectangle([0, 0, lay.width - 1, 149], 75, fill=TRIM + (255,), outline=PEACH + (255,), width=10)
            ld.text((52, 22), txt, font=f, fill=INK + (255,))
            lay.putalpha(lay.getchannel("A").point(lambda v: int(v * al / 255)))
            im.paste(lay, (int(x0), int(y0)), lay)

    def star(self, d, cx, cy, r, fill):
        if r < 1:
            return
        pts = [(cx + (r if k % 2 == 0 else r * 0.45) * math.cos(math.radians(-90 + k * 36)),
                cy + (r if k % 2 == 0 else r * 0.45) * math.sin(math.radians(-90 + k * 36))) for k in range(10)]
        d.polygon(pts, fill=fill)

    def stretch_scene(self, im, u):
        d = ImageDraw.Draw(im, "RGBA")
        d.ellipse([560, 930, 1360, 1050], fill=(236, 214, 190, 255), outline=(220, 190, 160, 255), width=6)   # rug
        for k, (cx, cy) in enumerate(((420, 250), (1100, 190), (1500, 480), (700, 400))):
            ox = 22 * math.sin(u * 0.5 + k)
            oy = 8 * math.sin(u * 0.7 + k * 2)
            for dx, dy, rr in ((-50, 10, 44), (0, -14, 58), (56, 8, 46)):
                d.ellipse([cx + ox + dx - rr, cy + oy + dy - rr * 0.7, cx + ox + dx + rr, cy + oy + dy + rr * 0.7], fill=(255, 255, 255, 215))
        if u > 22:                                             # dandelion puffs drift on the deep breath
            for k in range(12):
                px = (200 + k * 150 + 70 * (u - 22)) % W
                py = 520 + 120 * math.sin(k * 1.7 + u)
                d.ellipse([px - 7, py - 7, px + 7, py + 7], fill=(255, 255, 255, 230))
                d.line([(px, py), (px - 18, py + 14)], fill=(255, 255, 255, 200), width=2)

    def draw_finale(self, im, u):
        d = ImageDraw.Draw(im, "RGBA")
        names = ["apple", "frog", "banana", "sailboat", "star"]
        zo = ease((u - 35) / 12)                              # gentle zoom out leaves clean cream side panels
        for k, nme in enumerate(names):
            a = math.pi * (0.12 + 0.76 * k / 4)
            x = 960 + 520 * math.cos(math.pi - a) * (1 - 0.15 * zo)
            y = 520 - 300 * math.sin(a) + 12 * math.sin(u * 1.1 + k)
            ap = ease((u - 0.5 - 0.5 * k) / 1.0)
            spr = self.item(nme, 220)
            if ap < 1:
                spr = spr.copy()
                spr.putalpha(spr.getchannel("A").point(lambda v, q=ap: int(v * q)))
            im.paste(spr, (int(x - 110), int(y + 100 - 220 + 110)), spr)
        self.tl["fizz"]                                       # fizz waves from the corner (handled in fizz modes)

    def draw_hud(self, im, t):
        a = ease((t - 22.0) / 0.6)
        if a <= 0:
            return
        n = sum(1 for s in self.stars_done if s <= t)
        lay = Image.new("RGBA", (372, 96), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        d.rounded_rectangle([0, 0, 371, 95], 48, fill=CREAM + (250,), outline=PEACH + (255,), width=6)
        for k in range(5):
            cx, cy = 52 + k * 46, 48
            on = k < n
            rr = 19
            if on:
                done_t = self.stars_done[k]
                rr = 19 * (1 + 0.35 * math.sin(math.pi * min(1, (t - done_t) / 0.7)))
            self.star(d, cx, cy, rr, (BUTTER + (255,)) if on else (233, 222, 205, 255))
        d.text((308, 48), f"{n}/5", font=self.f_hud, fill=INK + (255,), anchor="mm")
        lay.putalpha(lay.getchannel("A").point(lambda v: int(v * a)))
        im.paste(lay, (64, 48), lay)


# ================================================================ audio
def tone(freq, dur, amp=0.25, decay=6.0, sr=48000):
    x = np.arange(int(dur * sr)) / sr
    y = np.sin(2 * np.pi * freq * x) + 0.35 * np.sin(2 * np.pi * freq * 2.76 * x) * np.exp(-x * 14)
    return (y * np.exp(-x * decay) * amp).astype(np.float32)


def audio(tl, out):
    from kids_audio import library as L
    from kids_audio.mixer import mix
    from kids_audio.synth import SR
    N = int((tl["total"] + 1) * SR)
    voice = np.zeros((2, N))
    songs = np.zeros((2, N))
    duck = []
    for ln in tl["lines"]:
        y = L.read_audio(ln["mp3"])
        a = int(ln["t"] * SR)
        n = min(y.shape[1], N - a)
        voice[:, a:a + n] += y[:, :n]
    g = 10 ** ((-16.0 - L.lufs(voice)) / 20)
    voice *= g
    for s in tl["songs"]:
        f, a0, a1 = SONG[s["stem"]]
        y = L.read_audio(os.path.join(HERE, "songs", f))[:, int(a0 * SR):int(a1 * SR)].copy()
        fade = int(0.35 * SR)
        y[:, :fade] *= np.linspace(0, 1, fade) if s["t"] > 0.1 else 1
        y[:, -fade:] *= np.linspace(1, 0, fade)
        y = y * 10 ** ((-17.0 - L.lufs(y)) / 20)
        a = int(s["t"] * SR)
        n = min(y.shape[1], N - a)
        songs[:, a:a + n] += y[:, :n]
        duck.append({"t0": round(s["t"] - 0.3, 3), "t1": round(s["t"] + (a1 - a0) + 0.3, 3), "duck_db": -40})
    penta = [523.25, 587.33, 659.25, 783.99, 880.0]
    for e in tl["fx"]:                                         # marimba note per bounced item, soft kalimba tick in the thinking space
        if e["k"] in ("note", "tick"):
            y = tone(penta[e.get("i", 0) % 5], 0.7, 0.16, 5.0) if e["k"] == "note" else tone(1046.5, 0.5, 0.07, 9.0)
            a = int(e["t"] * SR)
            n = min(len(y), N - a)
            if n > 0:
                songs[0, a:a + n] += y[:n]
                songs[1, a:a + n] += y[:n]
    sfx = [{"t": round(e["t"], 3), "name": {"whoosh": "whoosh", "chime": "chime", "sparkle": "sparkle", "starbell": "chime"}[e["k"]],
            "gain_db": -11} for e in tl["fx"] if e["k"] in ("whoosh", "chime", "sparkle", "starbell")]
    vp = os.path.join(out, "voice.wav")
    L.write_wav(vp, np.clip(voice + songs, -1, 1))
    segs = [{"t0": 0, "t1": tl["segs"]["finale"][0] - 1, "bed": "calm"}, {"t0": tl["segs"]["finale"][0] - 1, "t1": tl["total"], "bed": "lullaby"}]
    mix({"voice": vp, "out": os.path.join(out, "mix.wav"), "duration": tl["total"],
         "music": {"segments": segs, "gap_db": -13, "duck_db": -11, "fade_in": 0.5, "fade_out": 2.0},
         "sfx": sfx, "voice_lufs": -16.5, "target_lufs": -16, "duck_regions": duck})
    return os.path.join(out, "mix.wav")


# ================================================================ render
_P = None


def _init(tl):
    global _P
    _P = Painter(tl)


def _frame(i):
    return _P.frame(i / FPS).tobytes()


def render(tl, path, limit=None):
    from multiprocessing import Pool
    os.makedirs(OUT, exist_ok=True)
    mixp = audio(tl, OUT)
    nfr = int(tl["total"] * FPS) if not limit else int(limit * FPS)
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "pipe:0",
           "-i", mixp, "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
           "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-c:a", "aac", "-ar", "48000", "-b:a", "192k",
           "-t", str(nfr / FPS), "-movflags", "+faststart", path]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    with Pool(int(os.environ.get("MG_JOBS", 5)), initializer=_init, initargs=(tl,)) as pool:
        for k, fr in enumerate(pool.imap(_frame, range(nfr), chunksize=6)):
            p.stdin.write(fr)
            if k % 600 == 0:
                print(f"frame {k}/{nfr}", flush=True)
    p.stdin.close()
    if p.wait():
        raise RuntimeError("ffmpeg failed")
    return path


def stills(tl):
    os.makedirs(OUT, exist_ok=True)
    P = Painter(tl)
    r = tl["rounds"]
    ts = [0.5, 16, 30, 50, r[0]["t0"] + 6, r[0]["t_cd"] + 0.6, r[0]["t_cd"] + 4, r[0]["t_cu"] + 3, r[0]["t_reveal"] + 1.2, r[0]["t_float1"] + 1.0,
          r[0]["t_label"] + 1, r[2]["t_float1"] + 1.0, tl["segs"]["stretch"][0] + 10, r[3]["t_cu"] + 3, r[3]["t_float0"] + 0.9,
          r[4]["t0"] + 5, r[4]["t_cu"] + 3, r[4]["t_label"] + 1, tl["segs"]["finale"][0] + 20, tl["total"] - 8]
    ims = []
    for t in ts:
        ims.append(P.frame(t).resize((480, 270)))
    cols = 4
    sheet = Image.new("RGB", (cols * 480, ((len(ims) + cols - 1) // cols) * 270), (0, 0, 0))
    for i, im in enumerate(ims):
        sheet.paste(im, ((i % cols) * 480, (i // cols) * 270))
    p = os.path.join(OUT, "stills_sheet.jpg")
    sheet.save(p, quality=88)
    print("sheet", p, [round(t) for t in ts])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stills", action="store_true")
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--out", default=os.path.join(OUT, "which_one_is_missing.mp4"))
    ap.add_argument("--limit", type=float)
    a = ap.parse_args()
    tl = timeline()
    json.dump(tl, open(os.path.join(OUT, "timeline.json"), "w"), indent=1)
    print(f"total {tl['total']:.1f}s pad {tl['pad']:.2f}s  rounds " + " ".join(f"{r['t0']:.0f}-{r['t1']:.0f}" for r in tl["rounds"]))
    if a.stills:
        stills(tl)
    if a.render:
        print("video:", render(tl, a.out, a.limit))
