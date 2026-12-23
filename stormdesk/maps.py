"""Storm Desk maps on real satellite imagery (Sentinel-2 cloudless, the tiles aviation/basemap.py already uses).

    zoom_card   US -> state -> place zoom ending on a pulsing pin (the opening locator)
    map_card    one place: road / route lines drawn on, town labels, main pin, title panel, source line
Places are found with OpenStreetMap Nominatim, road lines with the Overpass API; both are cached per place under out/stormdesk/_geo.
Anything missing (no network, no road found) still draws: the map is never what stops a video.
"""

from __future__ import annotations

import json
import math
import time
import urllib.parse
import urllib.request
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from aviation import basemap as bm

from . import look as L

GEO = Path(__file__).resolve().parent.parent / "out" / "stormdesk" / "_geo"
UA = "video-generator-maps/1.0"
SOURCE = "Imagery: Sentinel-2 cloudless (EOX) · Map data: OpenStreetMap"


def _cache(name: str) -> Path:
    GEO.mkdir(parents=True, exist_ok=True)
    return GEO / name


def geocode(q: str) -> Optional[Tuple[float, float]]:
    f = _cache("geocode.json")
    memo = json.loads(f.read_text()) if f.exists() else {}
    if q in memo:
        return tuple(memo[q]) if memo[q] else None
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode({"q": q, "format": "json", "limit": 1, "countrycodes": "us"})
    try:
        time.sleep(1.1)
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r:
            j = json.loads(r.read())
        memo[q] = [float(j[0]["lat"]), float(j[0]["lon"])] if j else None
    except Exception:
        return None
    f.write_text(json.dumps(memo, indent=1))
    return tuple(memo[q]) if memo[q] else None


def roads(ref: str, bb: Tuple[float, float, float, float]) -> List[List[Tuple[float, float]]]:
    """Polylines (lat, lon) of a road by its ref (e.g. 'I 64') inside the box (lon0, lat0, lon1, lat1)."""
    key = f"road_{ref}_{'_'.join(f'{v:.2f}' for v in bb)}".replace(" ", "")
    f = _cache(key + ".json")
    if f.exists():
        return [[tuple(p) for p in line] for line in json.loads(f.read_text())]
    lon0, lat0, lon1, lat1 = bb
    q = f'[out:json][timeout:60];way["highway"]["ref"~"(^|;)\\s*{ref}\\b"]({lat0},{lon0},{lat1},{lon1});out geom;'
    j = None
    for attempt, host in enumerate(["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
                                    "https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter"]):
        try:
            req = urllib.request.Request(host, data=urllib.parse.urlencode({"data": q}).encode(), headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=90) as r:
                j = json.loads(r.read())
            break
        except Exception:
            time.sleep(4 * (attempt + 1))      # busy public server: back off, then the next mirror
    if j is None:
        return []
    lines = [[(g["lat"], g["lon"]) for g in el.get("geometry", [])] for el in j.get("elements", []) if el.get("geometry")]
    f.write_text(json.dumps(lines))
    return lines


def bbox_around(lat: float, lon: float, km: float) -> Tuple[float, float, float, float]:
    """A 16:9 box about `km` wide centred on the point."""
    dlon = km / (111.32 * math.cos(math.radians(lat)))
    dlat = dlon * 9 / 16 * math.cos(math.radians(lat))
    return (lon - dlon / 2, lat - dlat / 2, lon + dlon / 2, lat + dlat / 2)


@lru_cache(maxsize=16)
def base(lat: float, lon: float, km: float, w: int = 2400, h: int = 1350) -> Image.Image:
    """Satellite picture of the box, graded to the channel look (a little dark, cool, contrasty). Larger than the frame for a slow push."""
    bb = bbox_around(lat, lon, km)
    try:
        a = bm.imagery(bb, (w, h), bm.sat_tile)
    except Exception:
        a = None
    if a is None:
        return Image.new("RGB", (w, h), (20, 34, 52))
    rgb = a[..., :3]
    rgb = np.clip((rgb / 255.0) ** 1.15 * 1.05, 0, 1)
    tint = np.array([0.92, 0.98, 1.06])
    rgb = np.clip(rgb * tint * 0.82, 0, 1)
    return Image.fromarray((rgb * 255).astype(np.uint8), "RGB")


def _px(lat: float, lon: float, clat: float, clon: float, km: float, w: int, h: int) -> Tuple[float, float]:
    return bm.to_px(bbox_around(clat, clon, km), lat, lon, w, h)


def _view(img: Image.Image, zoom: float) -> Image.Image:
    """Centre crop of the oversized base at `zoom` (1 = the whole base), resized to the frame."""
    w, h = img.size
    cw, ch = w / zoom, h / zoom
    l, t = (w - cw) / 2, (h - ch) / 2
    return img.resize((L.W, L.H), Image.BICUBIC, box=(l, t, l + cw, t + ch))


def _pin(d: ImageDraw.ImageDraw, x: float, y: float, t: float, color=L.AMBER) -> None:
    for k in range(2):
        ph = ((t * 0.9 + k * 0.5) % 1.0)
        r = 16 + ph * 60
        d.ellipse((x - r, y - r, x + r, y + r), outline=(*color, int(200 * (1 - ph))), width=4)
    d.ellipse((x - 16, y - 16, x + 16, y + 16), fill=(*color, 255), outline=(255, 255, 255, 255), width=4)


def _label(d: ImageDraw.ImageDraw, x: float, y: float, text: str, main: bool = False) -> None:
    f = L.font("heavy" if main else "bold", 34 if main else 26)
    tw = L.text_w(f, text.upper())
    bx, by = x + 22, y - 22
    if bx + tw + 28 > L.W - 40:
        bx = x - 22 - tw - 28
    d.rounded_rectangle((bx, by, bx + tw + 28, by + (50 if main else 42)), radius=8, fill=(*L.NAVY, 230))
    if main:
        d.rectangle((bx, by, bx + 6, by + 50), fill=L.AMBER)
    d.text((bx + 16, by + 6), text.upper(), font=f, fill=L.WHITE)
    if not main:
        d.ellipse((x - 7, y - 7, x + 7, y + 7), fill=(255, 255, 255, 255), outline=(*L.NAVY, 255), width=3)


def _title(d: ImageDraw.ImageDraw, p: Dict, a: float) -> None:
    title, sub, kick = p.get("title", "").upper(), p.get("sub", ""), p.get("kicker", "")
    if not title:
        return
    ft, fs, fk = L.fit("heavy", title, 1100, 58, 36), L.font("semi", 28), L.font("heavy", 24)
    w = max(L.text_w(ft, title), L.text_w(fs, sub)) + 70
    x, y = 120 - int((1 - a) * 50), 150
    if kick:
        kw = L.text_w(fk, kick.upper()) + 30
        d.rectangle((x, y - 40, x + kw, y), fill=(*L.RED, 240))
        d.text((x + 15, y - 36), kick.upper(), font=fk, fill=L.WHITE)
    d.rectangle((x, y, x + w, y + 130 if sub else y + 84), fill=(*L.NAVY, 235))
    d.rectangle((x, y, x + 8, y + 130 if sub else y + 84), fill=L.AMBER)
    d.text((x + 32, y + 12), title, font=ft, fill=L.WHITE)
    if sub:
        d.text((x + 32, y + 84), sub, font=fs, fill=L.MUTED)


def _source(d: ImageDraw.ImageDraw, text: str) -> None:
    f = L.font("regular", 20)
    d.text((L.W - 60 - L.text_w(f, text), L.H - 100), text, font=f, fill=(210, 220, 235))


def map_card(t: float, d: float, p: Dict) -> Image.Image:
    """p: lat, lon, km, title, sub, kicker, main ({name}), places [{name, lat, lon}], routes [{line:[(lat,lon)], color, label}]."""
    lat, lon, km = p["lat"], p["lon"], p.get("km", 40.0)
    b = base(round(lat, 4), round(lon, 4), km)
    zoom = 1.12 + 0.10 * (t / max(d, 0.1))
    img = _view(b, zoom).convert("RGBA")
    a = L.inout(t, d, 0.5, 0.3)
    layer = L.blank()
    ld = ImageDraw.Draw(layer)
    bw, bh = b.size

    def px(la, lo):
        x, y = _px(la, lo, lat, lon, km, bw, bh)
        cw, ch = bw / zoom, bh / zoom
        return (x - (bw - cw) / 2) * L.W / cw, (y - (bh - ch) / 2) * L.H / ch

    for r in p.get("routes", []):
        k = L.ease((t - 0.4 - r.get("delay", 0)) / 1.4)
        col = r.get("color", L.RED)
        for line in r["line"]:
            pts = [px(*q) for q in line]
            n = max(2, int(len(pts) * k))
            if k > 0 and len(pts) >= 2:
                ld.line(pts[:n], fill=(0, 0, 0, 140), width=16, joint="curve")
                ld.line(pts[:n], fill=(*col, 255), width=9, joint="curve")
    for pl in p.get("places", []):
        x, y = px(pl["lat"], pl["lon"])
        if 60 < x < L.W - 60 and 60 < y < L.H - 120 and not _under_panels(x, y):
            _label(ld, x, y, pl["name"])
    mx, my = px(*p.get("pin", (lat, lon)))
    if p.get("main"):
        _pin(ld, mx, my, t)
        _label(ld, mx, my, p["main"], main=True)
    _title(ld, p, a)
    _source(ld, p.get("source", SOURCE))
    img.alpha_composite(L.fade(layer, min(1.0, a * 1.4)))
    return img


def zoom_card(t: float, d: float, p: Dict) -> Image.Image:
    """From the whole US down to the place: three satellite scales, log-zoom between them, pin + name at the end."""
    lat, lon = p["lat"], p["lon"]
    scales = [2600.0, 320.0, p.get("km", 40.0)]
    k = L.ease(min(1.0, t / max(0.5, d * 0.75)))
    km = math.exp(math.log(scales[0]) + (math.log(scales[-1]) - math.log(scales[0])) * k)
    src = min(s for s in scales if s >= km - 1e-6)
    b = base(round(lat, 4), round(lon, 4), src)
    zoom = src / km
    img = _view(b, zoom).convert("RGBA")
    layer = L.blank()
    ld = ImageDraw.Draw(layer)
    if k > 0.92:
        _pin(ld, L.W / 2, L.H / 2, t)
        _label(ld, L.W / 2, L.H / 2, p.get("main", ""), main=True)
        if p.get("state"):
            f = L.font("heavy", 30)
            ld.text((L.W / 2 + 40, L.H / 2 + 36), p["state"].upper(), font=f, fill=(*L.AMBER, 255))
    _source(ld, p.get("source", SOURCE))
    img.alpha_composite(layer)
    return img


def route(points: Sequence[Tuple[float, float]]) -> List[Tuple[float, float]]:
    """Driving line (lat, lon) through the points with the public OSRM router: follows the real road (e.g. I-64 over Afton).
    Used for closure / detour lines, and when Overpass is busy. Cached; [] on failure."""
    key = "route_" + "_".join(f"{a:.3f},{b:.3f}" for a, b in points)
    f = _cache(key + ".json")
    if f.exists():
        return [tuple(p) for p in json.loads(f.read_text())]
    coords = ";".join(f"{lon},{lat}" for lat, lon in points)
    url = f"https://router.project-osrm.org/route/v1/driving/{coords}?overview=full&geometries=geojson"
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
                j = json.loads(r.read())
            line = [(c[1], c[0]) for c in j["routes"][0]["geometry"]["coordinates"]]
            f.write_text(json.dumps(line))
            return line
        except Exception:
            time.sleep(3 * (attempt + 1))
    return []


# ================================================================================================================ radar
RADAR_URL = "https://mesonet.agron.iastate.edu/c/tile.py/1.0.0/ridge::USCOMP-N0Q-{stamp}/{z}/{x}/{y}.png"
RADAR_SOURCE = "Radar: NEXRAD composite via Iowa Environmental Mesonet · Imagery: Sentinel-2 cloudless (EOX)"


def _radar_tile(stamp: str, z: int, x: int, y: int) -> Optional[Image.Image]:
    f = _cache(f"radar/{stamp}/{z}_{x}_{y}.png")
    if f.exists():
        try:
            return Image.open(f).convert("RGBA")
        except Exception:
            pass
    f.parent.mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(urllib.request.Request(RADAR_URL.format(stamp=stamp, z=z, x=x, y=y),
                                                           headers={"User-Agent": UA}), timeout=12) as r:
            f.write_bytes(r.read())
        return Image.open(f).convert("RGBA")
    except Exception:
        return None


def _radar_tiles(lat: float, lon: float, km: float, w: int):
    bb = bbox_around(lat, lon, km)
    z = min(8, bm.zoom_for(bb, w // 2))
    n = 2 ** z
    x0, y0, x1, y1 = bm.bbox_merc(bb)
    return z, [(tx, ty) for ty in range(int(y0 * n), int(y1 * n) + 1) for tx in range(int(x0 * n), int(x1 * n) + 1)]


def radar_ready(stamps: List[str], lat: float, lon: float, km: float, w: int = 2400, wait_s: float = 150.0) -> List[str]:
    """Fetch every scan's tiles at once (the archive is slow, one at a time takes minutes) and keep only the scans that came
    back whole, so a gap never shows as 'no rain'. Gives up after wait_s."""
    import concurrent.futures as cf
    import time as _t
    z, tiles = _radar_tiles(lat, lon, km, w)
    jobs = [(s_, tx, ty) for s_ in stamps for tx, ty in tiles]
    got: Dict[tuple, bool] = {}
    t0 = _t.time()
    for attempt in range(2):
        todo = [j for j in jobs if not got.get(j)]
        if not todo or _t.time() - t0 > wait_s:
            break
        with cf.ThreadPoolExecutor(12) as ex:
            futs = {ex.submit(_radar_tile, s_, z, tx, ty): (s_, tx, ty) for s_, tx, ty in todo}
            try:
                for fu in cf.as_completed(futs, timeout=max(5.0, wait_s - (_t.time() - t0))):
                    got[futs[fu]] = fu.result() is not None
            except cf.TimeoutError:
                for fu in futs:
                    fu.cancel()
    return [s_ for s_ in stamps if all(got.get((s_, tx, ty)) for tx, ty in tiles)]


def radar_image(stamp: str, lat: float, lon: float, km: float, w: int = 2400, h: int = 1350) -> Image.Image:
    """One radar scan (UTC stamp YYYYmmddHHMM, 5-minute steps) over the same box as base(), transparent where dry."""
    bb = bbox_around(lat, lon, km)
    z = min(8, bm.zoom_for(bb, w // 2))                   # radar is ~1 km: no finer tiles than zoom 8
    n = 2 ** z
    x0, y0, x1, y1 = bm.bbox_merc(bb)
    tx0, tx1, ty0, ty1 = int(x0 * n), int(x1 * n), int(y0 * n), int(y1 * n)
    mosaic = Image.new("RGBA", ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256), (0, 0, 0, 0))
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            t = _radar_tile(stamp, z, tx, ty)
            if t is not None:
                mosaic.paste(t, ((tx - tx0) * 256, (ty - ty0) * 256))
    px0, py0, px1, py1 = (x0 * n - tx0) * 256, (y0 * n - ty0) * 256, (x1 * n - tx0) * 256, (y1 * n - ty0) * 256
    out = mosaic.transform((w, h), Image.EXTENT, (px0, py0, px1, py1), Image.BILINEAR)
    return out.filter(ImageFilter.GaussianBlur(max(1, w // 900)))     # soften the 1 km radar cells


def radar_stamps(start_utc: str, end_utc: str, n: int = 16) -> List[str]:
    from datetime import datetime, timedelta
    a = datetime.strptime(start_utc, "%Y-%m-%dT%H:%M")
    b = datetime.strptime(end_utc, "%Y-%m-%dT%H:%M")
    step = max(5, int((b - a).total_seconds() / 60 / max(1, n - 1)) // 5 * 5)
    out, t = [], a
    while t <= b and len(out) < n:
        out.append(t.strftime("%Y%m%d%H%M"))
        t += timedelta(minutes=step)
    return out


_RADAR_MEMO: Dict[str, Image.Image] = {}


def _under_panels(x: float, y: float) -> bool:
    """A place label would sit under the title panel (top left) or the radar clock / legend (top right)."""
    return (x < 1300 and y < 330) or (x > L.W - 520 and y < 300)


def radar_card(t: float, d: float, p: Dict) -> Image.Image:
    """Real radar loop of the event window over the satellite map: scans play in order, clock chip, legend, pin, title."""
    lat, lon, km = p["lat"], p["lon"], p.get("km", 120.0)
    b = base(round(lat, 4), round(lon, 4), km)
    if "_stamps" not in p:
        p["_stamps"] = radar_ready(radar_stamps(p["start_utc"], p["end_utc"], p.get("frames", 16)), lat, lon, km, b.size[0])
    stamps = p["_stamps"]
    if not stamps:                      # the radar archive did not answer: the same place as a plain map
        return map_card(t, d, dict(p, title=p.get("title", ""), sub=p.get("sub", "")))
    k = min(len(stamps) - 1, int((t / max(d, 0.1)) * len(stamps) * 0.999))
    key = f"{stamps[k]}_{lat:.3f}_{lon:.3f}_{km}"
    if key not in _RADAR_MEMO:
        _RADAR_MEMO[key] = radar_image(stamps[k], lat, lon, km, *b.size)
    frame = b.convert("RGBA")
    frame.alpha_composite(L.fade(_RADAR_MEMO[key], 0.85))
    zoom = 1.08 + 0.06 * (t / max(d, 0.1))
    img = _view(frame, zoom).convert("RGBA")
    a = L.inout(t, d, 0.5, 0.3)
    layer = L.blank()
    ld = ImageDraw.Draw(layer)
    bw, bh = b.size

    def px(la, lo):
        x, y = _px(la, lo, lat, lon, km, bw, bh)
        cw, ch = bw / zoom, bh / zoom
        return (x - (bw - cw) / 2) * L.W / cw, (y - (bh - ch) / 2) * L.H / ch

    for pl in p.get("places", []):
        x, y = px(pl["lat"], pl["lon"])
        if 60 < x < L.W - 60 and 60 < y < L.H - 120 and not _under_panels(x, y):
            _label(ld, x, y, pl["name"])
    if p.get("main"):
        mx, my = px(*p.get("pin", (lat, lon)))
        _pin(ld, mx, my, t)
        _label(ld, mx, my, p["main"], main=True)
    _title(ld, p, a)
    # clock chip: scan time in the place's time zone
    from datetime import datetime, timedelta
    st = datetime.strptime(stamps[k], "%Y%m%d%H%M") + timedelta(hours=p.get("utc_offset", -5))
    chip = f"RADAR · {st.strftime('%a %-I:%M %p').upper()} {p.get('tz', 'EST')}"
    fc = L.font("mono", 30)
    cw = L.text_w(fc, chip) + 40
    ld.rounded_rectangle((L.W - 60 - cw, 150, L.W - 60, 204), radius=10, fill=(*L.NAVY, 235))
    ld.text((L.W - 60 - cw + 20, 158), chip, font=fc, fill=L.WHITE)
    # legend: light -> heavy
    cols = [(0, 236, 236), (0, 200, 0), (0, 144, 0), (255, 255, 0), (231, 192, 0), (255, 144, 0), (255, 0, 0), (214, 0, 0), (255, 0, 255)]
    lx, ly = L.W - 60 - 9 * 40, 222
    for i, c in enumerate(cols):
        ld.rectangle((lx + i * 40, ly, lx + (i + 1) * 40, ly + 16), fill=(*c, 255))
    fl = L.font("semi", 20)
    ld.text((lx, ly + 22), "LIGHT", font=fl, fill=L.WHITE)
    ld.text((lx + 9 * 40 - L.text_w(fl, "HEAVY"), ly + 22), "HEAVY", font=fl, fill=L.WHITE)
    _source(ld, RADAR_SOURCE)
    img.alpha_composite(L.fade(layer, min(1.0, a * 1.4)))
    return img
