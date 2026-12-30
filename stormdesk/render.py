"""Storm Desk video builder: story.json + the hunt's manifest.json -> finished mp4.

    python -m stormdesk.render out/stormdesk/<slug>/story.json [--preview SECONDS]

story.json (written by Claude from the articles; every line says what is on screen while it is spoken):
  {"slug", "title", "headline", "kicker", "place", "pin_sub", "subs": [lower-third sub-lines], "ticker": [real headlines],
   "voice": "en-US-BrianNeural", "rate": "+4%", "music": "stormfront.opus",
   "lines": [{"text": "...", "show": "footage" | "photo" | "number" | "quote" | "timeline" | "article" | "alert" | "map" | "zoom",
              ...card params}]}
Rules kept here, not in the story: no stock ever (footage lines use only the manifest's event clips, then its photos);
graphics never run longer than ~12 s back to back (a long card line is split with event footage); every clip / photo / article
carries its credit on screen; the HUD (bug, pin, lower third, ticker) rides over everything except the opener.
"""

from __future__ import annotations

import json
import math
import random
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image

from . import look as L

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
EDGE_PY = "/opt/miniconda3/bin/python"
FPS = 30
GAP = 0.32               # pause between lines
SHOW_OPENER = False      # owner, 2026-12-25: no channel-name intro sting
SHOW_LOGO = False        # owner, 2026-12-25: no channel logo bug on screen
OPEN_S = 2.4 if SHOW_OPENER else 0.0   # opener sting before the first word
LT_EVERY_S = 30.0        # owner, 2026-12-25: facts in lower thirds about every 30 s over footage (reference channels)
LT_DUR_S = 8.0
SHOW_PLACE_TAG = True
VOICE, VOICE_RATE = "en-US-BrianNeural", "+4%"   # chosen 2026-12-26; overrides story.json    # place + date tag top-right for the whole video (like American Weather System)
MAX_CARD_RUN = 12.0      # longest stretch of graphics without event footage between
SFX = REPO / "assets" / "bundled-sfx"


# ================================================================================================================ helpers
def ff(*args, timeout=1800) -> subprocess.CompletedProcess:
    return subprocess.run(["ffmpeg", "-y", "-v", "error", *map(str, args)], capture_output=True, text=True, timeout=timeout)


def dur_of(path: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True, timeout=60)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def frame_at(path: str, t: float) -> Optional[Image.Image]:
    import io
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", path, "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"],
                       capture_output=True, timeout=60)
    try:
        return Image.open(io.BytesIO(r.stdout)).convert("RGB")
    except Exception:
        return None


def sfx_ok(path: Path) -> bool:
    try:
        sys.path.insert(0, str(REPO))
        from smart_editing import EXCLUDED_SFX_IDS
    except Exception:
        EXCLUDED_SFX_IDS = {"transition_02", "whoosh_010", "impact_08", "whoosh_004"}
    if path.stem in EXCLUDED_SFX_IDS:
        return False
    blocked = Path.home() / ".videogen" / "sfx_removed" / "BLOCKED_MD5.txt"
    if blocked.exists():
        import hashlib
        if hashlib.md5(path.read_bytes()).hexdigest() in blocked.read_text():
            return False
    return path.exists()


# ================================================================================================================ timeline
@dataclass
class Seg:
    kind: str                 # footage | photo | card
    t0: float
    t1: float
    card: str = ""            # look / maps function name
    params: Dict = field(default_factory=dict)
    clip: Optional[dict] = None
    src_t: float = 0.0        # start inside the clip
    photo: Optional[dict] = None
    credit: str = ""
    hud: bool = True          # lower third + pin allowed over it

    @property
    def d(self) -> float:
        return round(self.t1 - self.t0, 3)

    @property
    def frames(self) -> int:
        """Frames of this piece counted on the whole timeline, so rounding never drifts from the voice."""
        return max(1, round(self.t1 * FPS) - round(self.t0 * FPS))


class Pool:
    """The event's clips, handed out in pieces; each clip continues where it stopped, least-used first, sources mixed."""

    def __init__(self, clips: List[dict], photos: List[dict], seed: int = 7):
        self.clips = [dict(c, used=0.0, n=0) for c in clips if c["dur"] >= 2.5]
        self.photos = [dict(p, n=0) for p in photos]
        self.rng = random.Random(seed)
        self.last_src = ""

    def take(self, want: float, most: float = 1e9) -> Tuple[Optional[dict], float, float]:
        if not self.clips:
            return None, 0.0, 0.0
        fresh = [c for c in self.clips if c["dur"] - c["used"] >= 2.5]
        if not fresh:                                    # everything shown once: start again, other windows
            for c in self.clips:
                c["used"] = (c["used"] * 0.37) % max(0.1, c["dur"] - 2.5)
            fresh = self.clips
        fresh.sort(key=lambda c: (c["n"], c["path"] == self.last_src, -c["dur"]))
        c = fresh[0]
        start = c["t0"] + c["used"]
        length = min(want, c["dur"] - c["used"])
        if c["dur"] - c["used"] - length < 2.0 and c["dur"] - c["used"] <= most:   # do not leave a scrap behind
            length = c["dur"] - c["used"]
        length = min(length, most)
        c["used"] += length
        c["n"] += 1
        self.last_src = c["path"]
        return c, start, length

    def photo(self) -> Optional[dict]:
        if not self.photos:
            return None
        self.photos.sort(key=lambda p: p["n"])
        p = self.photos[0]
        p["n"] += 1
        return p


def fill_footage(pool: Pool, t0: float, t1: float, out: List[Seg], rng: random.Random) -> None:
    """Event footage from t0 to t1 in 3.5-9 s pieces; a photo every few pieces when clips run thin."""
    t, k = t0, 0
    thin = sum(c["dur"] for c in pool.clips) < 90
    while t1 - t > 0.05:
        left = t1 - t
        want = min(left, rng.uniform(4.0, 8.5))
        if left - want < 2.5:
            want = left
        use_photo = pool.photos and (not pool.clips or (thin and k % 3 == 2))
        if not use_photo:
            c, s, n = pool.take(want, most=left)
            if c is not None and n > 0.5 or (c is not None and out and n > 0):
                out.append(Seg("footage", t, t + n, clip=c, src_t=s, credit=c["credit"]))
                t += n
                k += 1
                continue
        p = pool.photo()
        if p is None:                                   # nothing at all: hold the last picture (never stock)
            if out:
                out[-1].t1 = t1
            return
        n = min(want, 5.5)
        out.append(Seg("photo", t, t + n, photo=p, credit=p["credit"], params={"pan": rng.uniform(-1, 1)}))
        t += n
        k += 1
    if out and 0 < t1 - out[-1].t1 <= 0.05 + 1e-9:      # close the last sliver so pieces tile exactly
        out[-1].t1 = t1


def card_ok(show: str, params: Dict, cards: "Cards") -> bool:
    """Draw one frame of the card now; a card with missing fields is replaced by footage instead of a blank plate."""
    try:
        cards.draw(Seg("card", 0.0, 4.0, card=show, params=dict(params), hud=False), 1.0, 0)
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"  card '{show}' broken: {exc!r}", flush=True)
        return False


def build_timeline(story: Dict, man: Dict, durs: List[float]) -> Tuple[List[Seg], List[Tuple[float, float]], float]:
    rng = random.Random(11)
    pool = Pool(man["clips"], man["photos"])
    cards_probe = Cards(man)
    segs: List[Seg] = []
    first = man["clips"][0] if man["clips"] else None
    if SHOW_OPENER:
      segs.append(Seg("card", 0.0, OPEN_S, card="opener", params={"headline": story.get("title_short", story["headline"]),
                                                                 "kicker": "BREAKING NEWS", "_bg": first}, hud=False))
    t = OPEN_S
    spans = []
    card_run = 0.0
    for line, d in zip(story["lines"], durs):
        a, z = t, t + d + GAP
        spans.append((a, a + d))
        show = line.get("show", "footage")
        if show == "footage" or (show == "photo" and not man["photos"]):
            fill_footage(pool, a, z, segs, rng)
            card_run = 0.0
        elif show == "photo":
            p = pool.photo()
            segs.append(Seg("photo", a, z, photo=p, credit=p["credit"], params={"pan": rng.uniform(-1, 1)}))
            card_run = 0.0
        else:
            params = {k: v for k, v in line.items() if k not in ("text", "show", "chapter", "params")}
            if isinstance(line.get("params"), dict):     # Sonnet sometimes nests the card's fields under "params"
                params = {**line["params"], **params}
            if not card_ok(show, params, cards_probe):
                print(f"  line card '{show}' cannot be drawn -> footage instead", flush=True)
                fill_footage(pool, a, z, segs, rng)
                card_run = 0.0
                t = z
                continue
            length = z - a
            # break a long graphics run with the event itself, but give the card at least 5 s to be read
            cut = min(max(5.0, MAX_CARD_RUN - card_run), length - 2.5)
            if card_run + length > MAX_CARD_RUN and cut >= 3.5:
                segs.append(Seg("card", a, a + cut, card=show, params=params, hud=show not in ("zoom", "map", "radar")))
                fill_footage(pool, a + cut, z, segs, rng)
                card_run = 0.0
            else:
                segs.append(Seg("card", a, z, card=show, params=params, hud=show not in ("zoom", "map", "radar")))
                card_run += length
            if show == "article":
                segs[-1].credit = ""
        t = z
    end = t + 1.2
    fill_footage(pool, t, end, segs, rng)
    return segs, spans, end


# ================================================================================================================ drawing
class Cards:
    def __init__(self, man: Dict):
        self.man = man
        self.bg_cache: Dict[str, Image.Image] = {}
        self.img_cache: Dict[str, Image.Image] = {}

    def bg(self, i: int) -> Optional[Image.Image]:
        clips = self.man["clips"]
        if not clips:
            return None
        c = clips[i % len(clips)]
        key = f"{c['path']}@{c['t0']}"
        if key not in self.bg_cache:
            self.bg_cache[key] = frame_at(c["path"], (c["t0"] + c["t1"]) / 2)
        return self.bg_cache[key]

    def image(self, path: str) -> Image.Image:
        if path not in self.img_cache:
            self.img_cache[path] = Image.open(path).convert("RGB")
        return self.img_cache[path]

    def draw(self, seg: Seg, t: float, i: int) -> Image.Image:
        from . import maps as M
        p, d = seg.params, seg.d
        if seg.kind == "photo":
            return L.photo_card(t, d, p, self.image(seg.photo["path"]))
        bg = self.bg(i)
        k = seg.card
        if k == "opener":
            return L.opener(t, d, p, bg)
        if k == "number":
            return L.number_card(t, d, p, bg)
        if k == "quote":
            return L.quote_card(t, d, p, bg)
        if k == "timeline":
            return L.timeline_card(t, d, p, bg)
        if k == "alert":
            return L.alert_card(t, d, p, bg)
        if k == "article":
            arts = self.man["articles"]
            want = p.get("article", 0)
            if isinstance(want, str):              # by outlet name: "CBS News"
                art = next((a for a in arts if want.lower() in a["outlet"].lower()), arts[0])
            else:
                art = arts[want % max(1, len(arts))]
            key = f"art:{art['path']}:{p.get('mark', '')}"
            if key not in self.img_cache:
                self.img_cache[key] = article_layout(art, p.get("mark", ""))
            crop, hl, pic = self.img_cache[key]
            pp = dict(p, outlet=p.get("outlet") or art["outlet"], date=p.get("date") or pretty_date(art["published"]),
                      crop=crop, highlight=hl)
            return L.article_card(t, d, pp, self.image(str(pic)), bg)
        if k == "map":
            if p.get("route_pts") and not p.get("routes"):
                line = M.route([tuple(x) for x in p["route_pts"]])
                p["routes"] = [{"line": [line], "color": L.AMBER if p.get("route_color") == "amber" else L.RED}] if line else []
            return M.map_card(t, d, p)
        if k == "zoom":
            return M.zoom_card(t, d, p)
        if k == "radar":
            return M.radar_card(t, d, p)
        raise ValueError(f"unknown card {k}")


def pretty_date(iso: str) -> str:
    from datetime import datetime
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).strftime("%b %-d, %Y")
    except ValueError:
        return iso[:10]


def tight_shot(path: Path, x0: int = 0, x1: int = 0):
    """The screenshot with long empty bands inside the story column (a lead photo that never loaded, ad gaps) shrunk to a
    small gap, so the headline sits right above the story text. Returns (new path, old y -> new y)."""
    import numpy as np
    im = Image.open(path).convert("RGB")
    a = np.asarray(im).astype(np.int16)
    x1 = x1 or a.shape[1]
    col = a[:, x0:x1]
    edges = (np.abs(np.diff(col, axis=1)).max(axis=2) > 18).sum(axis=1)
    flat = edges <= max(6, col.shape[1] // 200)          # an empty row inside the column (a plain box border is allowed)
    keep, ymap, run = [], [], 0
    for y, f in enumerate(flat):
        run = run + 1 if f else 0
        if run <= 40:
            keep.append(y)
        ymap.append(len(keep) - 1 if keep else 0)
    out = path.with_name(f"{path.stem}.tight{x0}_{x1}.png")
    if not out.exists():
        Image.fromarray(a[keep].astype("uint8")).save(out)
    return out, ymap


def article_layout(art: Dict, mark: str):
    """Crop box (headline down to the key paragraph), the key line boxes and the picture to use, from Vision OCR."""
    import re
    shot = Path(art["path"])
    cache = shot.with_suffix(".lines.json")
    if not cache.exists():
        r = subprocess.run([EDGE_PY, str(ROOT / "vision_probe.py"), "--lines", str(shot)], capture_output=True, text=True, timeout=300)
        try:
            cache.write_text(json.dumps(json.loads(r.stdout)[str(shot)]))
        except (ValueError, KeyError):
            cache.write_text("[]")
    lines = json.loads(cache.read_text())
    W0, H0 = Image.open(shot).size
    if not lines:
        return (0, 0, W0, min(H0, int(W0 * 0.7))), [], shot
    words = lambda s: set(re.findall(r"[a-z0-9]{3,}", s.lower()))
    tw = words(art.get("title", ""))
    head = max(lines, key=lambda l: (len(words(l["text"]) & tw) * 3 + (l["box"][3] - l["box"][1]) / 10) if l["box"][1] < H0 * 0.6 else -1)
    head_h = head["box"][3] - head["box"][1]
    while True:                    # a headline over several lines: start at its first line
        up = [l for l in lines if abs((l["box"][3] - l["box"][1]) - head_h) < head_h * 0.3 and abs(l["box"][0] - head["box"][0]) < 40
              and -0.3 * head_h <= head["box"][1] - l["box"][3] < head_h * 0.8 and l["box"][1] < head["box"][1] - head_h * 0.5]
        if not up:
            break
        head = max(up, key=lambda l: l["box"][1])
    hx0, hy0 = head["box"][0], head["box"][1]
    body = [l for l in lines if l["box"][1] > hy0 - 10 and l["box"][0] >= hx0 - 60 and l["box"][0] < hx0 + 400]
    x0 = max(0, hx0 - 50)
    x1 = min(W0, max(l["box"][2] for l in body) + 50) if body else W0
    tight, ymap = tight_shot(shot, x0, x1)
    H1 = Image.open(tight).size[1]
    my = lambda y: ymap[max(0, min(len(ymap) - 1, int(y)))]
    body = [dict(l, box=[l["box"][0], my(l["box"][1]), l["box"][2], my(l["box"][3])]) for l in body]
    hy0 = my(hy0)
    y0 = max(0, hy0 - 60)
    y1 = min(H1, y0 + int((x1 - x0) * 0.72))
    want = words(mark) or (words(" ".join(art.get("paras", [])[:1])))
    best, score = None, 0
    for l in body:
        if l["box"][3] > y1 - 10 or l["box"][1] < hy0 + 5:
            continue
        sc = len(words(l["text"]) & want)
        wide = (l["box"][2] - l["box"][0]) >= 0.45 * (x1 - x0)          # a story line, not a thumbnail caption
        if sc > score and wide and (l["box"][3] - l["box"][1]) < min(60, 0.8 * head_h):      # story text, not the headline
            best, score = l, sc
    hl = []
    if best and score >= 2:
        b = best["box"]
        hl.append((b[0] - x0, b[1] - y0, b[2] - x0, b[3] - y0))
    return (x0, y0, x1, y1), hl, tight


def pipe_writer(out: Path, size=(L.W, L.H), alpha: bool = False, fast: bool = True) -> subprocess.Popen:
    pix = "rgba" if alpha else "rgb24"
    args = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", pix, "-s", f"{size[0]}x{size[1]}", "-r", str(FPS), "-i", "-"]
    if alpha:
        args += ["-c:v", "qtrle", str(out)]
    else:
        args += ["-c:v", "h264_videotoolbox", "-b:v", "16M", "-pix_fmt", "yuv420p", str(out)]
    return subprocess.Popen(args, stdin=subprocess.PIPE)


def render_card(cards: Cards, seg: Seg, i: int, out: Path) -> None:
    n = seg.frames
    pr = pipe_writer(out)
    broken = False
    for f in range(n):
        if not broken:
            try:
                img = cards.draw(seg, f / FPS, i).convert("RGB")
            except Exception as exc:  # noqa: BLE001  a card with missing fields never kills the video
                broken = True
                print(f"  card {i} ({seg.kind}) broken: {exc!r} -> plain text card", flush=True)
                words = " ".join(str(v) for v in (seg.params or {}).values() if isinstance(v, str))[:140]
                fb = {"quote": words or " ", "who": "", "source": ""}
        if broken:
            try:
                img = L.quote_card(f / FPS, seg.d, fb).convert("RGB")
            except Exception:  # noqa: BLE001
                img = L.plate(None).convert("RGB")
        pr.stdin.write(img.tobytes())
    pr.stdin.close()
    pr.wait()


def render_footage(seg: Seg, out: Path) -> bool:
    c = seg.clip
    n = seg.frames
    d = n / FPS
    if c.get("portrait"):
        vf = ("[0:v]split[a][b];[a]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,boxblur=28:2,"
              "eq=brightness=-0.12:saturation=0.8[bg];[b]scale=-2:1080[fg];[bg][fg]overlay=(W-w)/2:0,fps=30,format=yuv420p")
    else:
        z0, z1 = 1.04, 1.11
        vf = (f"[0:v]crop=iw*0.74:ih*0.74:iw*0.13:ih*0.07,scale=2112:1188:force_original_aspect_ratio=increase,crop=2112:1188,"
              f"scale=w='trunc(2112*({z0}+({z1}-{z0})*t/{d:.3f})/2)*2':h=-2:eval=frame,"
              f"crop=1920:1080:(iw-1920)/2:(ih-1080)/2,fps=30,format=yuv420p")
    r = ff("-ss", f"{seg.src_t:.3f}", "-t", f"{d:.3f}", "-i", c["path"], "-filter_complex", vf, "-an", "-frames:v", n,
           "-c:v", "h264_videotoolbox", "-b:v", "16M", out)
    if r.returncode != 0:
        r = ff("-ss", f"{seg.src_t:.3f}", "-t", f"{d:.3f}", "-i", c["path"], "-vf",
               "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30,format=yuv420p", "-an",
               "-frames:v", n, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", out)
    return r.returncode == 0 and out.exists()


# ================================================================================================================ HUD
class Hud:
    def __init__(self, story: Dict, segs: List[Seg], spans: List[Tuple[float, float]], end: float):
        self.story, self.segs, self.end = story, segs, end
        self.bug = L._logo_cached(56)
        items = story.get("ticker") or [story["headline"]]
        self.tick = self._ticker_strip(items)
        subs = story.get("subs") or [""]
        # lower third: from the start, then every LT_EVERY_S with the next sub-line (facts ride over the footage)
        self.lt = []
        t, k = OPEN_S + 0.4, 0
        while t < end - LT_DUR_S - 1:
            s0 = self._clear_from(t, LT_DUR_S)        # lower thirds only over footage / photos, never over a card
            if s0 is None or s0 > end - LT_DUR_S - 1:
                break
            self.lt.append((s0, s0 + LT_DUR_S, subs[k % len(subs)]))
            t = max(t + LT_EVERY_S, s0 + LT_DUR_S + 12.0)
            k += 1
        self.pin = [(a + 0.6, a + 7.0) for a, b, _ in self.lt[:1]]   # the big place pin once; the corner tag stays
        self.tag = self._place_tag() if SHOW_PLACE_TAG else None
        self.cache: Dict[str, Image.Image] = {}

    def _place_tag(self):
        """Small top-right tag: PLACE · DATE, on every footage frame."""
        from PIL import ImageDraw
        place = str(self.story.get("place", "")).upper()
        sub = str(self.story.get("pin_sub", "")).split("·")[-1].strip().upper()
        text = f"{place}  ·  {sub}" if sub else place
        f = L.font("semi", 22)
        w = L.text_w(f, text) + 44
        img = Image.new("RGBA", (w, 40), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((0, 0, w - 1, 39), radius=6, fill=(*L.NAVY, 215))
        d.rectangle((0, 0, 6, 39), fill=L.AMBER)
        d.text((22, 7), text, font=f, fill=L.WHITE)
        return img

    def _ticker_strip(self, items):
        f = L.font("semi", 26)
        seq = "     •     ".join(i.upper() for i in items) + "     •     "
        w = L.text_w(f, seq) + 2
        strip = Image.new("RGBA", (w * 2, 54), (*L.NAVY, 245))
        from PIL import ImageDraw
        d = ImageDraw.Draw(strip)
        d.text((0, 12), seq, font=f, fill=L.WHITE)
        d.text((w, 12), seq, font=f, fill=L.WHITE)
        return strip, w

    def seg_at(self, t: float) -> Seg:
        for s in self.segs:
            if s.t0 <= t < s.t1:
                return s
        return self.segs[-1]

    def _clear_from(self, t: float, d: float):
        """First time >= t with d seconds of footage / photos and no card."""
        while t < self.end - d:
            if all(self.seg_at(t + x * 0.25).kind in ("footage", "photo") for x in range(int(d * 4) + 1)):
                return t
            t += 0.25
        return None

    def frame(self, t: float) -> Image.Image:
        img = L.blank()
        seg = self.seg_at(t)
        if seg.card == "opener":
            return img
        if seg.credit:
            key = "cr:" + seg.credit
            if key not in self.cache:
                self.cache[key] = L.credit(1, 2, {"text": seg.credit, "y": 742})
            ct = t - seg.t0
            if ct < 0.3 or seg.t1 - t < 0.25:
                img.alpha_composite(L.credit(ct, seg.d, {"text": seg.credit, "y": 742}))
            else:
                img.alpha_composite(self.cache[key])
        if seg.hud:
            for a, b, sub in self.lt:
                if a <= t < b:
                    p = {"kicker": self.story.get("kicker", "BREAKING"), "headline": self.story["headline"], "sub": sub}
                    lt_t = t - a
                    if 0.5 < lt_t < (b - a) - 0.35:
                        key = "lt:" + sub
                        if key not in self.cache:
                            self.cache[key] = L.lower_third(1.0, 9.0, p)
                        img.alpha_composite(self.cache[key])
                    else:
                        img.alpha_composite(L.lower_third(lt_t, b - a, p))
            for a, b in self.pin:
                if a <= t < b:
                    img.alpha_composite(L.pin(t - a, b - a, {"place": self.story["place"], "sub": self.story.get("pin_sub", "")}))
        if SHOW_LOGO:
            img.alpha_composite(self.bug, (56, 44))
        from PIL import ImageDraw
        d = ImageDraw.Draw(img)
        x = (56 + self.bug.width + 14) if SHOW_LOGO else 56
        pulse = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(t * 4.0))
        d.rounded_rectangle((x, 56, x + 92, 92), radius=8, fill=(*L.RED, 235))
        d.ellipse((x + 12, 67, x + 26, 81), fill=(255, 255, 255, int(255 * pulse)))
        d.text((x + 34, 60), "LIVE", font=L.font("heavy", 24), fill=L.WHITE)
        if self.tag is not None and self.seg_at(t).kind in ("footage", "photo"):
            img.alpha_composite(self.tag, (L.W - self.tag.width - 56, 52))
        strip, w = self.tick
        off = int((t * 130) % w)
        img.alpha_composite(strip.crop((off, 0, off + L.W - 230, 54)), (230, L.H - 54))
        d.rectangle((0, L.H - 54, 220, L.H), fill=L.AMBER)
        d.text((22, L.H - 41), "LATEST", font=L.font("heavy", 24), fill=L.NAVY)
        d.polygon([(220, L.H - 54), (244, L.H - 54), (220, L.H)], fill=L.AMBER)
        return img


# ================================================================================================================ audio
def voice(story: Dict, work: Path) -> List[float]:
    vdir = work / "voice"
    lines = [l["text"] for l in story["lines"]]
    stamp = vdir / "lines.json"
    if stamp.exists() and json.loads(stamp.read_text()) == lines and all((vdir / f"l{i:03d}.mp3").exists() for i in range(len(lines))):
        pass
    else:
        vdir.mkdir(parents=True, exist_ok=True)
        for f in vdir.glob("l*.mp3"):
            f.unlink()
        (vdir / "in.json").write_text(json.dumps(lines))
        r = subprocess.run([EDGE_PY, str(ROOT / "voice_edge.py"), str(vdir / "in.json"), str(vdir), VOICE, VOICE_RATE], capture_output=True, text=True, timeout=1800)
        if r.returncode != 0:
            raise RuntimeError("voice failed: " + (r.stdout + r.stderr)[-400:])
        stamp.write_text(json.dumps(lines))
    return [dur_of(vdir / f"l{i:03d}.mp3") for i in range(len(lines))]


def mix(story: Dict, work: Path, spans, segs: List[Seg], end: float, out: Path) -> None:
    vdir = work / "voice"
    inputs, filters = [], []
    for i, (a, _) in enumerate(spans):
        inputs += ["-i", str(vdir / f"l{i:03d}.mp3")]
        filters.append(f"[{i}:a]aresample=48000,adelay={int(a * 1000)}|{int(a * 1000)},volume=1.0[v{i}]")
    n = len(spans)
    vo = "".join(f"[v{i}]" for i in range(n)) + f"amix=inputs={n}:normalize=0,apad=whole_dur={end:.2f}[vo]"
    filters.append(vo)
    k = n
    music = REPO / "assets" / "music" / story.get("music", "stormfront.opus")
    extra = []
    if music.exists():
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        filters.append(f"[{k}:a]aresample=48000,volume=0.16,afade=t=in:d=1.5,afade=t=out:st={end - 2.5:.2f}:d=2.5,atrim=0:{end:.2f}[mu]")
        filters.append("[vo]asplit[vo1][vo2]")
        filters.append("[mu][vo2]sidechaincompress=threshold=0.04:ratio=6:attack=40:release=500[mud]")
        extra.append("[mud]")
        vo_tag = "[vo1]"
        k += 1
    else:
        vo_tag = "[vo]"
    hit, swish = SFX / "impact" / "impact_001.opus", SFX / "whoosh" / "whoosh_01.opus"
    cues = []
    if sfx_ok(hit):
        cues.append((hit, 0.05, 0.55))
    if sfx_ok(swish):
        cues += [(swish, max(0.0, s.t0 - 0.12), 0.35) for s in segs if s.kind == "card" and s.card != "opener"]
    for j, (f, at, vol) in enumerate(cues):
        inputs += ["-i", str(f)]
        filters.append(f"[{k}:a]aresample=48000,volume={vol},adelay={int(at * 1000)}|{int(at * 1000)}[s{j}]")
        extra.append(f"[s{j}]")
        k += 1
    filters.append(f"{vo_tag}{''.join(extra)}amix=inputs={1 + len(extra)}:normalize=0,atrim=0:{end:.2f},"
                   f"loudnorm=I=-15:TP=-1.5:LRA=9[aout]")
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(filters), "-map", "[aout]",
                        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", str(out)], capture_output=True, text=True, timeout=1800)
    if r.returncode != 0:
        raise RuntimeError("audio mix failed: " + r.stderr[-600:])


# ================================================================================================================ main
def probe_dur(f: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return -1.0


def build(story_path: Path, preview: float = 0.0, reuse_segments: bool = False) -> Path:
    story_path = Path(story_path).resolve()
    story = json.loads(story_path.read_text())
    work = story_path.parent / "_build"
    work.mkdir(exist_ok=True)
    man = json.loads((story_path.parent / story.get("manifest", "manifest.json")).read_text())
    if preview:
        keep, acc = [], 0.0
        for l in story["lines"]:
            if acc > preview:
                break
            keep.append(l)
            acc += len(l["text"].split()) / 2.7
        story = dict(story, lines=keep)
    durs = voice(story, work)
    segs, spans, end = build_timeline(story, man, durs)
    # start time of every spoken line, for the YouTube chapters in the description
    (work / "line_times.json").write_text(json.dumps([{"start": round(a, 2), "chapter": l.get("chapter", "")}
                                                       for l, (a, _) in zip(story["lines"], spans)]))
    print(f"timeline: {len(segs)} pieces, {end:.1f} s; footage {sum(s.d for s in segs if s.kind == 'footage') / end:.0%}, "
          f"photos {sum(s.d for s in segs if s.kind == 'photo') / end:.0%}, cards {sum(s.d for s in segs if s.kind == 'card') / end:.0%}",
          flush=True)
    cards = Cards(man)
    seg_dir = work / "segs"
    seg_dir.mkdir(exist_ok=True)
    if not reuse_segments:
        for f in seg_dir.glob("*.mp4"):
            f.unlink()
    files = []
    for i, s in enumerate(segs):
        out = seg_dir / f"s{i:03d}.mp4"
        if reuse_segments and out.exists() and abs(probe_dur(out) - s.frames / FPS) < 0.1:      # a whole piece of the right length
            files.append(out)
            continue
        ok = s.kind == "footage" and render_footage(s, out)
        if not ok:
            if s.kind == "footage":            # a clip that will not decode: its first frame as a still, never stock
                s.kind, s.photo = "photo", {"path": str(work / f"still_{i}.jpg"), "credit": s.credit}
                (frame_at(s.clip["path"], s.src_t) or Image.new("RGB", (L.W, L.H), L.NAVY)).save(s.photo["path"])
            render_card(cards, s, i, out)
        files.append(out)
        print(f"  piece {i + 1}/{len(segs)} {s.kind}:{s.card or ''} {s.d:.1f}s", flush=True)
    (work / "concat.txt").write_text("".join(f"file '{f}'\n" for f in files))
    base = work / "base.mp4"
    r = ff("-f", "concat", "-safe", "0", "-i", work / "concat.txt", "-c", "copy", base)
    if r.returncode != 0:
        raise RuntimeError("join failed: " + r.stderr[-400:])
    audio = work / "audio.m4a"
    mix(story, work, spans, segs, end, audio)
    hud = Hud(story, segs, spans, end)
    out = story_path.parent / (story["slug"] + ("_preview" if preview else "") + ".mp4")
    n = int(round(end * FPS))
    args = ["ffmpeg", "-y", "-v", "error", "-i", str(base), "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{L.W}x{L.H}", "-r", str(FPS), "-i", "-",
            "-i", str(audio), "-filter_complex", "[0:v][1:v]overlay=0:0:format=auto,format=yuv420p[v]", "-map", "[v]", "-map", "2:a",
            "-frames:v", str(n), "-c:v", "h264_videotoolbox", "-b:v", "14M", "-profile:v", "high", "-color_primaries", "bt709",
            "-color_trc", "bt709", "-colorspace", "bt709", "-c:a", "copy", "-movflags", "+faststart", str(out)]
    p = subprocess.Popen(args, stdin=subprocess.PIPE)
    for f in range(n):
        p.stdin.write(hud.frame(f / FPS).tobytes())
    p.stdin.close()
    p.wait()
    if p.returncode != 0:
        raise RuntimeError("final encode failed")
    print("video:", out, f"{dur_of(out):.1f} s")
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    pv = float(a[a.index("--preview") + 1]) if "--preview" in a else 0.0
    build(Path(a[0]), pv, reuse_segments="--reuse" in a)
