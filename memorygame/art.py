"""Storybook objects for the memory game, drawn in code (flat pastel shapes, warm charcoal outline, tiny faces).

obj(name, size) -> RGBA PIL image `size` x `size`; the object sits on the bottom edge. Cached on disk in memorygame/cache.
"""
import math
import os

from PIL import Image, ImageDraw

INK = (74, 63, 53)                 # warm charcoal brown #4A3F35
CHEEK = (246, 190, 168)
W, K = 600, 3                      # design canvas, supersampling
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache")

COL = {"yellow": (247, 215, 92), "red": (231, 98, 88), "blue": (112, 164, 226), "orange": (243, 160, 82),
       "green": (130, 196, 106), "pink": (247, 170, 190), "purple": (170, 132, 210), "cream": (255, 248, 238),
       "brown": (150, 100, 62), "grey": (190, 190, 196), "white": (255, 253, 249)}


def shade(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c)


class Pen:
    def __init__(self):
        self.im = Image.new("RGBA", (W * K, W * K), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def _p(self, pts):
        return [(x * K, y * K) for x, y in pts]

    def ell(self, cx, cy, rx, ry, fill, line=True, w=7):
        self.d.ellipse([(cx - rx) * K, (cy - ry) * K, (cx + rx) * K, (cy + ry) * K], fill=fill,
                       outline=INK if line else None, width=int(w * K) if line else 0)

    def poly(self, pts, fill, line=True, w=7):
        self.d.polygon(self._p(pts), fill=fill)
        if line:
            p = self._p(pts + [pts[0], pts[1]])
            self.d.line(p, fill=INK, width=int(w * K), joint="curve")
            for x, y in p:
                self.d.ellipse([x - w * K / 2, y - w * K / 2, x + w * K / 2, y + w * K / 2], fill=INK)

    def rr(self, x0, y0, x1, y1, r, fill, line=True, w=7):
        self.d.rounded_rectangle([x0 * K, y0 * K, x1 * K, y1 * K], r * K, fill=fill, outline=INK if line else None,
                                 width=int(w * K) if line else 0)

    def line(self, pts, w=7, fill=INK):
        p = self._p(pts)
        self.d.line(p, fill=fill, width=int(w * K), joint="curve")
        for x, y in (p[0], p[-1]):
            self.d.ellipse([x - w * K / 2, y - w * K / 2, x + w * K / 2, y + w * K / 2], fill=fill)

    def arc(self, cx, cy, rx, ry, a0, a1, w=7, fill=INK):
        pts = [(cx + rx * math.cos(math.radians(a)), cy + ry * math.sin(math.radians(a)))
               for a in [a0 + (a1 - a0) * i / 24 for i in range(25)]]
        self.line(pts, w, fill)

    def face(self, x, y, s=1.0, mouth=True):
        for dx in (-36, 36):
            self.ell(x + dx * s, y, 11 * s, 14 * s, INK, line=False)
            self.ell(x + dx * s - 3 * s, y - 5 * s, 4 * s, 5 * s, (255, 255, 255), line=False)
            self.ell(x + dx * 1.55 * s, y + 20 * s, 13 * s, 8 * s, CHEEK, line=False)
        if mouth:
            self.arc(x, y + 8 * s, 18 * s, 14 * s, 25, 155, w=5 * s)

    def out(self, size):
        return self.im.resize((size, size), Image.LANCZOS)


# ------------------------------------------------------------------ objects (600 x 600, ground at y = 570)
def duck(p):
    y, o = COL["yellow"], COL["orange"]
    p.poly([(120, 330), (60, 270), (130, 300)], shade(y, 0.95))
    p.ell(290, 400, 200, 140, y)
    p.ell(250, 410, 90, 60, shade(y, 0.93))
    p.ell(400, 240, 100, 95, y)
    p.poly([(480, 245), (580, 265), (480, 300)], o)
    p.face(385, 225, 0.8, mouth=False)
    p.line([(455, 292), (500, 284)], 5)


def apple(p):
    r = COL["red"]
    p.ell(300, 365, 195, 190, r)
    p.ell(300, 188, 34, 20, (255, 248, 238), line=False)
    p.line([(300, 205), (318, 130)], 14, COL["brown"])
    p.poly([(320, 150), (420, 90), (440, 160), (350, 175)], COL["green"])
    p.ell(210, 300, 20, 36, shade(r, 1.25), line=False)
    p.face(300, 370, 1.0)


def bus(p):
    b = COL["blue"]
    p.rr(40, 190, 560, 480, 60, b)
    p.rr(70, 225, 520, 330, 18, COL["cream"])
    for x in (80, 215, 350):
        p.rr(x, 235, x + 120, 320, 12, (205, 228, 248))
    p.rr(500, 235, 540, 320, 10, (205, 228, 248), w=5)
    for x in (150, 440):
        p.ell(x, 490, 62, 62, INK)
        p.ell(x, 490, 28, 28, COL["grey"])
    p.ell(535, 390, 15, 15, COL["yellow"])
    p.face(300, 385, 0.7)


def cat(p):
    o = COL["orange"]
    tail = [((1 - t) ** 3 * 430 + 3 * (1 - t) ** 2 * t * 600 + 3 * (1 - t) * t * t * 590 + t ** 3 * 540,
             (1 - t) ** 3 * 520 + 3 * (1 - t) ** 2 * t * 560 + 3 * (1 - t) * t * t * 380 + t ** 3 * 300) for t in [i / 16 for i in range(17)]]
    p.line(tail, 40, INK)
    p.line(tail, 27, o)
    p.ell(300, 430, 150, 130, o)
    p.ell(300, 470, 70, 80, COL["cream"], line=False)
    p.poly([(175, 215), (200, 90), (275, 170)], o)
    p.poly([(425, 215), (400, 90), (325, 170)], o)
    p.poly([(195, 190), (205, 130), (245, 170)], CHEEK, line=False)
    p.poly([(405, 190), (395, 130), (355, 170)], CHEEK, line=False)
    p.ell(300, 260, 140, 115, o)
    p.face(300, 262, 1.0)
    p.poly([(290, 290), (310, 290), (300, 304)], CHEEK, w=3)
    for s in (-1, 1):
        p.line([(300 + s * 75, 290), (300 + s * 135, 280)], 4)
        p.line([(300 + s * 75, 305), (300 + s * 135, 312)], 4)
    for x in (230, 340):
        p.ell(x, 555, 42, 22, o)


def frog(p):
    g = COL["green"]
    p.ell(300, 400, 220, 150, g)
    p.ell(300, 450, 130, 90, (212, 238, 190), line=False)
    for s in (-1, 1):
        p.ell(300 + s * 105, 235, 62, 62, g)
        p.ell(300 + s * 105, 235, 36, 40, (255, 255, 255))
        p.ell(300 + s * 100, 240, 17, 21, INK, line=False)
        p.ell(300 + s * 200, 535, 78, 36, g)
    p.arc(300, 355, 110, 62, 12, 168, w=8)
    for s in (-1, 1):
        p.ell(300 + s * 150, 385, 24, 14, CHEEK, line=False)
    p.ell(280, 322, 5, 5, INK, line=False)
    p.ell(320, 322, 5, 5, INK, line=False)


def pig(p):
    k = COL["pink"]
    p.line([(480, 400), (540, 360), (520, 310), (560, 300)], 12)
    p.ell(300, 410, 200, 140, k)
    p.poly([(190, 190), (180, 90), (270, 150)], shade(k, 0.92))
    p.poly([(410, 190), (420, 90), (330, 150)], shade(k, 0.92))
    p.ell(300, 270, 135, 120, k)
    p.ell(300, 310, 62, 44, shade(k, 0.9))
    p.ell(280, 310, 8, 12, INK, line=False)
    p.ell(320, 310, 8, 12, INK, line=False)
    for dx in (-36, 36):
        p.ell(300 + dx * 2.1, 246, 10, 13, INK, line=False)
        p.ell(300 + dx * 2.1, 285, 14, 9, CHEEK, line=False)
    for x in (200, 400):
        p.ell(x, 550, 36, 22, shade(k, 0.9))


def banana(p):
    y = COL["yellow"]
    pts = [(300 + 245 * math.cos(math.radians(a)), 110 + 360 * math.sin(math.radians(a))) for a in range(28, 153, 4)]
    p.line(pts, 112, INK)
    p.line(pts, 92, y)
    p.line(pts[:3], 92, COL["brown"])
    p.line(pts[-3:], 92, COL["brown"])
    p.line([(pts[0][0] + 10, pts[0][1] - 20), (pts[0][0] + 40, pts[0][1] - 60)], 22, COL["brown"])
    p.face(300, 462, 0.65)


def strawberry(p):
    r = COL["red"]
    p.poly([(100, 220), (500, 220), (330, 560), (270, 560)], r)
    p.ell(200, 230, 110, 70, r)
    p.ell(400, 230, 110, 70, r)
    for x, y in [(190, 280), (300, 270), (410, 280), (240, 360), (360, 360), (300, 450), (255, 310), (345, 310)]:
        p.ell(x, y, 6, 10, COL["yellow"], line=False)
    for pts in ([(300, 190), (210, 130), (240, 200)], [(300, 190), (390, 130), (360, 200)], [(300, 190), (300, 110), (330, 190)],
                [(300, 200), (180, 190), (230, 235)], [(300, 200), (420, 190), (370, 235)]):
        p.poly(pts, COL["green"], w=5)
    p.face(300, 345, 0.9)


def grapes(p):
    pu = COL["purple"]
    for x in (200, 300, 400, 250, 350):
        p.ell(x, 240, 52, 52, pu)
    for x in (200, 300, 400):
        p.ell(x, 295, 52, 52, pu)
    for x in (250, 350):
        p.ell(x, 370, 52, 52, pu)
    for x in (300,):
        p.ell(x, 450, 52, 52, pu)
    for x, y in ((185, 225), (285, 225), (385, 225), (235, 355), (335, 355), (285, 435)):
        p.ell(x, y, 9, 13, shade(pu, 1.3), line=False)
    p.line([(300, 190), (300, 100)], 14, COL["brown"])
    p.poly([(305, 120), (410, 80), (400, 160), (330, 150)], COL["green"])
    p.face(300, 330, 0.7)


def carrot(p):
    o = COL["orange"]
    for pts in ([(300, 160), (230, 40), (280, 30)], [(300, 160), (300, 20), (340, 40)], [(300, 160), (380, 50), (420, 90)]):
        p.poly(pts, COL["green"], w=6)
    p.poly([(130, 150), (470, 150), (330, 560), (270, 560)], o)
    p.ell(300, 160, 170, 48, o)
    for y, x in [(250, 80), (330, 60), (410, 40)]:
        p.line([(300 - x, y), (300 - x + 40, y + 6)], 6, shade(o, 0.8))
        p.line([(300 + x, y + 20), (300 + x - 40, y + 26)], 6, shade(o, 0.8))
    p.face(300, 255, 0.9)


def firetruck(p):
    r = COL["red"]
    p.rr(40, 230, 400, 470, 28, r)
    p.rr(380, 170, 560, 470, 36, r)
    p.rr(415, 195, 530, 285, 14, (205, 228, 248))
    p.line([(70, 200), (350, 160)], 10, COL["grey"])
    p.line([(70, 170), (350, 130)], 10, COL["grey"])
    for i in range(6):
        p.line([(80 + i * 46, 196 - i * 6), (80 + i * 46, 168 - i * 6)], 6, COL["grey"])
    p.ell(470, 150, 20, 20, COL["yellow"])
    for x in (140, 470):
        p.ell(x, 490, 62, 62, INK)
        p.ell(x, 490, 28, 28, COL["grey"])
    p.face(240, 360, 0.7)


def schoolbus(p):
    y = COL["yellow"]
    p.rr(30, 190, 570, 480, 50, y)
    p.rr(60, 225, 530, 330, 14, (205, 228, 248))
    for x in (175, 290, 405):
        p.line([(x, 225), (x, 330)], 6)
    p.rr(30, 360, 570, 385, 0, INK, line=False)
    for x in (150, 440):
        p.ell(x, 490, 62, 62, INK)
        p.ell(x, 490, 28, 28, COL["grey"])
    p.ell(552, 410, 14, 14, COL["red"])
    p.face(300, 425, 0.6)


def sailboat(p):
    b = COL["blue"]
    p.poly([(60, 400), (540, 400), (470, 500), (130, 500)], COL["red"])
    p.line([(300, 400), (300, 60)], 14, COL["brown"])
    p.poly([(315, 80), (315, 370), (480, 370)], COL["white"])
    p.poly([(285, 130), (285, 370), (150, 370)], (240, 236, 224))
    p.poly([(300, 60), (370, 85), (300, 110)], COL["yellow"], w=5)
    for x in range(10, 600, 90):
        p.arc(x + 40, 540, 45, 24, 180, 360, w=9, fill=b)
    p.face(300, 450, 0.55)


def train(p):
    g = COL["green"]
    p.rr(60, 240, 420, 470, 28, g)
    p.rr(330, 170, 540, 470, 28, g)
    p.rr(360, 200, 500, 290, 14, (205, 228, 248))
    p.rr(110, 150, 190, 250, 10, COL["grey"])
    p.ell(150, 120, 46, 30, COL["cream"])
    p.ell(210, 80, 32, 22, COL["cream"])
    p.poly([(540, 470), (590, 520), (540, 520)], COL["grey"], w=5)
    for x in (130, 260, 440):
        p.ell(x, 500, 56, 56, INK)
        p.ell(x, 500, 24, 24, COL["red"])
    p.face(220, 360, 0.75)


def heart(p):
    r = COL["red"]
    p.ell(210, 230, 130, 120, r)
    p.ell(390, 230, 130, 120, r)
    p.poly([(88, 300), (512, 300), (300, 560)], r)
    p.ell(210, 230, 124, 114, r, line=False)
    p.ell(390, 230, 124, 114, r, line=False)
    p.ell(190, 190, 22, 36, shade(r, 1.25), line=False)
    p.face(300, 300, 1.0)


def star(p):
    y = COL["yellow"]
    pts = []
    for i in range(10):
        a = math.radians(-90 + i * 36)
        r = 285 if i % 2 == 0 else 125
        pts.append((300 + r * math.cos(a), 320 + r * math.sin(a)))
    p.poly(pts, y, w=9)
    p.face(300, 330, 0.9)


def circle(p):
    p.ell(300, 330, 240, 240, COL["blue"])
    p.ell(210, 230, 38, 56, shade(COL["blue"], 1.25), line=False)
    p.face(300, 330, 1.2)


def triangle(p):
    p.poly([(300, 70), (560, 540), (40, 540)], COL["green"], w=9)
    p.face(300, 390, 1.1)


def square(p):
    p.rr(70, 90, 530, 550, 50, COL["purple"])
    p.rr(105, 125, 190, 210, 24, shade(COL["purple"], 1.25), line=False)
    p.face(300, 330, 1.25)


OBJECTS = {"duck": duck, "apple": apple, "bus": bus, "cat": cat, "frog": frog, "pig": pig, "banana": banana,
           "strawberry": strawberry, "grapes": grapes, "carrot": carrot, "firetruck": firetruck, "schoolbus": schoolbus,
           "sailboat": sailboat, "train": train, "heart": heart, "star": star, "circle": circle, "triangle": triangle,
           "square": square}


def obj(name, size=300):
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, f"{name}_{size}.png")
    if os.path.exists(path) and os.path.getmtime(path) > os.path.getmtime(__file__):
        return Image.open(path).convert("RGBA")
    pen = Pen()
    OBJECTS[name](pen)
    im = pen.out(size)
    im.save(path)
    return im


if __name__ == "__main__":
    names = list(OBJECTS)
    sheet = Image.new("RGB", (5 * 260, 4 * 260), (255, 248, 238))
    for i, n in enumerate(names):
        sheet.paste(obj(n, 250), ((i % 5) * 260, (i // 5) * 260), obj(n, 250))
    sheet.save(os.path.join(HERE, "cache", "sheet.png"))
    print("sheet", sheet.size)
