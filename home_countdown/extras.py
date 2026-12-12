"""Home Countdown extras: the data behind the richer house segments. Free sources only, everything cached on disk.

  extra_of(raw)        RealtyAPI detail -> rent estimate, Zestimate, yearly tax, price history, listing text, schools
  enrich(h)            the same for a saved house that was fetched before these fields were kept (one detail call)
  satellite(lat, lon)  street-level satellite pictures around the address (Esri World Imagery tiles), 3 zoom levels
  climate(lat, lon)    last full year of daily weather (Open-Meteo archive): rain, rainy days, summer highs, winter lows
  town(city, state)    Wikipedia: population, county, one picture of the town
  nearest_city(h)      the nearest big US city and its distance in miles (for the bracket asides)
  stock_clip(...)      a Pexels clip ONLY when its own title names the town / state / weather asked for, else None
"""
import hashlib
import json
import math
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
GEO = ROOT / "out" / "home_countdown" / "geo"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
WIKI_UA = "HomeCountdown/1.0 (video research tool) python-requests"   # Wikimedia refuses scripts posing as a browser (429)
SAT_URL = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
SAT_ZOOMS = (6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18)    # every level of the fly-in from space to the street
SAT_TILES = (8, 5)          # tiles across / down per zoom level (2048 x 1280 px)
GLOBE_ZOOM = 4              # the whole Earth (4096 px Web-Mercator) wrapped on the globe the fly-in starts from
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
          "December")


def _cache(name):
    GEO.mkdir(parents=True, exist_ok=True)
    return GEO / name


def _get_json(url, params=None, timeout=30, tries=3, ua=UA):
    last = None
    if ua == WIKI_UA:
        time.sleep(1.0)        # gentle on Wikipedia: one call a second
    for k in range(tries):
        try:
            r = requests.get(url, params=params, timeout=timeout, headers={"User-Agent": ua})
            if r.status_code == 200:
                return r.json()
            last = RuntimeError(f"HTTP {r.status_code}")
            if r.status_code == 429:
                time.sleep(min(20.0, float(r.headers.get("Retry-After") or 0) or 6.0 * (k + 1)))
                continue
        except Exception as e:  # noqa: BLE001
            last = e
        time.sleep(1.5 * (k + 1))
    raise last


# ------------------------------------------------------------------ listing extras
def _dig(o, key):
    if isinstance(o, dict):
        if key in o:
            return o[key]
        for v in o.values():
            r = _dig(v, key)
            if r is not None:
                return r
    elif isinstance(o, list):
        for v in o:
            r = _dig(v, key)
            if r is not None:
                return r
    return None


def _n(v):
    try:
        f = float(v)
        return f if math.isfinite(f) and f > 0 else None
    except (TypeError, ValueError):
        return None


def extra_of(raw):
    """The fields the richer segments use, from a RealtyAPI detail response (missing ones stay None / empty)."""
    hist = []
    for e in _dig(raw, "priceHistory") or []:
        if not isinstance(e, dict):
            continue
        p = _n(e.get("price"))
        if p and e.get("date"):
            hist.append({"date": str(e["date"])[:10], "price": p, "event": str(e.get("event") or ""),
                         "rate": e.get("priceChangeRate")})
    schools = []
    for s in _dig(raw, "schools") or []:
        if isinstance(s, dict) and s.get("name"):
            schools.append({"name": str(s["name"]), "distance": _n(s.get("distance")), "level": str(s.get("level") or "")})
    reso = _dig(raw, "resoFacts") or {}
    return {
        "rent": _n(_dig(raw, "rentZestimate")),
        "zestimate": _n(_dig(raw, "zestimate")),
        "tax": _n(reso.get("taxAnnualAmount") if isinstance(reso, dict) else None),
        "tax_value": _n(reso.get("taxAssessedValue") if isinstance(reso, dict) else None),
        "history": hist[:12],
        "text": re.sub(r"\s+", " ", str(_dig(raw, "description") or ""))[:3000],
        "schools": schools[:3],
    }


def enrich(h, key=None, log=print):
    """Add extra_of() to a saved house (facts.json), with one detail call, only when it is not there yet."""
    if h.get("extra") is not None or not str(h.get("id") or "").isdigit():
        return h
    from home_countdown import listings
    key = key or listings.api_key()
    if not key:
        return h
    try:
        raw = listings._get("/pro/byzpid", {"zpid": h["id"]}, key)
    except Exception as e:  # noqa: BLE001
        log(f"home countdown: extra listing facts not read for {h.get('address')} ({type(e).__name__})")
        return h
    h["extra"] = extra_of(raw)
    jf = Path(h.get("dir") or "") / "facts.json"
    if jf.is_file():
        d = json.loads(jf.read_text(encoding="utf-8"))
        d["extra"] = h["extra"]
        jf.write_text(json.dumps(d, indent=1), encoding="utf-8")
    return h


# ------------------------------------------------------------------ satellite
def _tile_xy(lat, lon, z):
    n = 2 ** z
    x = (lon + 180.0) / 360.0 * n
    y = (1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n
    return x, y


def metres_per_px(lat, z):
    return 156543.03392 * math.cos(math.radians(lat)) / (2 ** z)


def _tile(z, x, y):
    p = _cache(f"tiles/{z}/{x}_{y}.jpg")
    if p.is_file() and p.stat().st_size > 500:
        return p
    p.parent.mkdir(parents=True, exist_ok=True)
    for k in range(4):         # a dropped connection or a busy server: try again, a bit later each time
        try:
            r = requests.get(SAT_URL.format(z=z, x=x, y=y), timeout=30, headers={"User-Agent": UA})
            r.raise_for_status()
            p.write_bytes(r.content)
            return p
        except requests.RequestException:
            if k == 3:
                raise
            time.sleep(1.5 * (k + 1))


def satellite(lat, lon, log=print):
    """[{zoom, path, cx, cy}] mosaics centred on the address (cx, cy = the address in mosaic pixels), or [] offline."""
    from PIL import Image
    out = []
    tx, ty = SAT_TILES
    for z in SAT_ZOOMS:
        name = f"sat{tx}x{ty}_{z}_{lat:.5f}_{lon:.5f}.jpg"
        p = _cache(name)
        fx, fy = _tile_xy(lat, lon, z)
        x0, y0 = int(fx) - tx // 2, int(fy) - ty // 2
        cx, cy = (fx - x0) * 256, (fy - y0) * 256
        if not p.is_file():
            try:
                with ThreadPoolExecutor(8) as ex:
                    tiles = list(ex.map(lambda xy: (xy, _tile(z, *xy)), [(x0 + i, y0 + j) for j in range(ty) for i in range(tx)]))
            except Exception as e:  # noqa: BLE001
                log(f"home countdown: satellite view not read ({type(e).__name__})")
                return []
            im = Image.new("RGB", (tx * 256, ty * 256))
            for (x, y), tp in tiles:
                try:
                    im.paste(Image.open(tp).convert("RGB"), ((x - x0) * 256, (y - y0) * 256))
                except Exception:  # noqa: BLE001
                    pass
            im.save(p, quality=90)
        out.append({"zoom": z, "path": str(p), "cx": round(cx, 1), "cy": round(cy, 1)})
    return out


def world_texture(log=print):
    """The whole Earth as one Web-Mercator satellite picture (zoom GLOBE_ZOOM), made once and shared by every video."""
    from PIL import Image
    p = _cache(f"world_{GLOBE_ZOOM}.jpg")
    if p.is_file():
        return str(p)
    n = 2 ** GLOBE_ZOOM
    try:
        with ThreadPoolExecutor(8) as ex:
            tiles = list(ex.map(lambda xy: (xy, _tile(GLOBE_ZOOM, *xy)), [(x, y) for y in range(n) for x in range(n)]))
    except Exception as e:  # noqa: BLE001
        log(f"home countdown: globe picture not read ({type(e).__name__})")
        return ""
    im = Image.new("RGB", (n * 256, n * 256))
    for (x, y), tp in tiles:
        im.paste(Image.open(tp).convert("RGB"), (x * 256, y * 256))
    im.save(p, quality=92)
    return str(p)


# ------------------------------------------------------------------ climate
def climate(lat, lon, year=2025, log=print):
    """{rain_in, rainy_days, hot_month, hot_high, cold_month, cold_low} for one full year, or None."""
    p = _cache(f"climate_{lat:.2f}_{lon:.2f}_{year}.json")
    if p.is_file():
        return json.loads(p.read_text())
    try:
        d = _get_json("https://archive-api.open-meteo.com/v1/archive", {
            "latitude": round(lat, 2), "longitude": round(lon, 2), "start_date": f"{year}-01-01", "end_date": f"{year}-12-31",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum", "temperature_unit": "fahrenheit",
            "precipitation_unit": "inch", "timezone": "auto"})
    except Exception as e:  # noqa: BLE001
        log(f"home countdown: climate not read ({type(e).__name__})")
        return None
    dd = d.get("daily") or {}
    days, hi, lo, pr = dd.get("time") or [], dd.get("temperature_2m_max") or [], dd.get("temperature_2m_min") or [], \
        dd.get("precipitation_sum") or []
    if len(days) < 300:
        return None
    mh, ml = {}, {}
    for t, a, b in zip(days, hi, lo):
        m = int(t[5:7])
        if a is not None:
            mh.setdefault(m, []).append(a)
        if b is not None:
            ml.setdefault(m, []).append(b)
    avg = lambda xs: sum(xs) / len(xs)  # noqa: E731
    hot = max(mh, key=lambda m: avg(mh[m]))
    cold = min(ml, key=lambda m: avg(ml[m]))
    res = {"rain_in": round(sum(x for x in pr if x), 1), "rainy_days": sum(1 for x in pr if x and x >= 0.04),
           "hot_month": MONTHS[hot - 1], "hot_high": round(avg(mh[hot])), "cold_month": MONTHS[cold - 1],
           "cold_low": round(avg(ml[cold])), "year": year}
    p.write_text(json.dumps(res))
    return res


# ------------------------------------------------------------------ town
STATE_FULL = {"AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
              "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho",
              "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine",
              "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi",
              "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey",
              "NM": "New Mexico", "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio",
              "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
              "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia",
              "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming", "DC": "District of Columbia"}


def town(city, state, log=print):
    """{name, population, county, image} from the town's Wikipedia page, or None."""
    if not city or not state:
        return None
    full = STATE_FULL.get(state.upper(), state)
    p = _cache(f"town_{re.sub(r'[^a-z0-9]+', '_', (city + '_' + state).lower())}.json")
    if p.is_file():
        return json.loads(p.read_text())
    title = f"{city}, {full}"
    try:
        d = _get_json("https://en.wikipedia.org/w/api.php", {
            "action": "query", "format": "json", "redirects": 1, "titles": title, "prop": "extracts|pageimages",
            "exintro": 1, "explaintext": 1, "piprop": "original"}, ua=WIKI_UA)
    except Exception as e:  # noqa: BLE001
        log(f"home countdown: town facts not read for {title} ({type(e).__name__})")
        return None
    page = next(iter((d.get("query") or {}).get("pages", {}).values()), {})
    text = page.get("extract") or ""
    if not text or "may refer to" in text[:200]:
        res = {"name": city, "state": state, "population": None, "county": None, "image": None}
        p.write_text(json.dumps(res))
        return res
    pop = None
    m = re.search(r"population[^.\d]{0,40}?\b(?:was|of|is|at)\b[^.\d]{0,20}?([\d,]{3,})", text)
    if m:
        pop = int(m.group(1).replace(",", ""))
    m = re.search(r"\b(?:in|of) ((?:[A-Z][a-z.']+ ){1,3}(?:County|Parish))", text)
    county = m.group(1).strip() if m else None
    img = None
    src = (page.get("original") or {}).get("source") or ""
    if not re.search(r"\.(jpe?g)(\?|$)", src, re.I) or re.search(r"(seal|flag|logo|map|locator|location|county)", src, re.I):
        src = _town_photo(page.get("title") or title, city)
    if src and re.search(r"\.(jpe?g|png)(\?|$)", src, re.I) and not re.search(r"(seal|flag|logo|map|locator|location)", src, re.I):
        ip = _cache(f"town_{hashlib.sha1(src.encode()).hexdigest()[:12]}.jpg")
        try:
            if not ip.is_file():       # one try: a rate-limited photo just leaves the town on its satellite view
                r = requests.get(src, timeout=40, headers={"User-Agent": WIKI_UA})
                if r.status_code == 200:
                    ip.write_bytes(r.content)
            if not ip.is_file():
                raise RuntimeError("town photo rate-limited")
            img = str(ip)
        except Exception:  # noqa: BLE001
            img = None
    res = {"name": city, "state": state, "population": pop, "county": county, "image": img}
    p.write_text(json.dumps(res))
    return res


def _town_photo(title, city):
    """A real photo of the town from its Wikipedia page's pictures (no maps, seals, flags), the town's name first."""
    try:
        d = _get_json("https://en.wikipedia.org/w/api.php", {
            "action": "query", "format": "json", "generator": "images", "titles": title, "gimlimit": 40,
            "prop": "imageinfo", "iiprop": "url|size", "iiurlwidth": 1920}, ua=WIKI_UA)
    except Exception:  # noqa: BLE001
        return ""
    best, score = "", -1
    for pg in (d.get("query") or {}).get("pages", {}).values():
        info = (pg.get("imageinfo") or [{}])[0]
        name, url = str(pg.get("title") or ""), (info.get("url") or "").split("?")[0]
        if not re.search(r"\.jpe?g$", url, re.I) or (info.get("width") or 0) < 1000 or (info.get("width") or 0) < (info.get("height") or 1):
            continue
        if re.search(r"(seal|flag|logo|map|locator|location|county|icon|census|diagram|chart|portrait|signature)", name, re.I):
            continue
        sc = (2 if city.lower() in name.lower() else 0) + (1 if re.search(r"(downtown|main st|courthouse|street|square|skyline|"
                                                                          r"aerial|historic|depot|lake)", name, re.I) else 0)
        if sc > score:
            best, score = (info.get("thumburl") or url).split("?")[0], sc    # the 1920 px copy: smaller, rarely rate-limited
    return best


# ------------------------------------------------------------------ nearest big city
BIG_CITIES = (
    ("New York", 40.71, -74.01), ("Los Angeles", 34.05, -118.24), ("Chicago", 41.88, -87.63), ("Houston", 29.76, -95.37),
    ("Phoenix", 33.45, -112.07), ("Philadelphia", 39.95, -75.17), ("San Antonio", 29.42, -98.49), ("San Diego", 32.72, -117.16),
    ("Dallas", 32.78, -96.80), ("Austin", 30.27, -97.74), ("Jacksonville", 30.33, -81.66), ("Fort Worth", 32.76, -97.33),
    ("Columbus", 39.96, -83.00), ("Charlotte", 35.23, -80.84), ("Indianapolis", 39.77, -86.16), ("San Francisco", 37.77, -122.42),
    ("Seattle", 47.61, -122.33), ("Denver", 39.74, -104.99), ("Nashville", 36.16, -86.78), ("Oklahoma City", 35.47, -97.52),
    ("El Paso", 31.76, -106.49), ("Boston", 42.36, -71.06), ("Portland", 45.52, -122.68), ("Las Vegas", 36.17, -115.14),
    ("Detroit", 42.33, -83.05), ("Memphis", 35.15, -90.05), ("Louisville", 38.25, -85.76), ("Baltimore", 39.29, -76.61),
    ("Milwaukee", 43.04, -87.91), ("Albuquerque", 35.08, -106.65), ("Tucson", 32.22, -110.97), ("Fresno", 36.74, -119.79),
    ("Sacramento", 38.58, -121.49), ("Kansas City", 39.10, -94.58), ("Atlanta", 33.75, -84.39), ("Omaha", 41.26, -95.93),
    ("Raleigh", 35.78, -78.64), ("Miami", 25.76, -80.19), ("Minneapolis", 44.98, -93.27), ("Tulsa", 36.15, -95.99),
    ("Tampa", 27.95, -82.46), ("New Orleans", 29.95, -90.07), ("Cleveland", 41.50, -81.69), ("Wichita", 37.69, -97.34),
    ("Corpus Christi", 27.80, -97.40), ("Lubbock", 33.58, -101.86), ("Amarillo", 35.22, -101.83), ("Laredo", 27.51, -99.51),
    ("Pittsburgh", 40.44, -79.99), ("St. Louis", 38.63, -90.20), ("Cincinnati", 39.10, -84.51), ("Orlando", 28.54, -81.38),
    ("Salt Lake City", 40.76, -111.89), ("Birmingham", 33.52, -86.80), ("Richmond", 37.54, -77.44), ("Boise", 43.62, -116.20),
    ("Spokane", 47.66, -117.43), ("Des Moines", 41.59, -93.62), ("Little Rock", 34.75, -92.29), ("Jackson", 32.30, -90.18),
    ("Buffalo", 42.89, -78.88), ("Charleston", 32.78, -79.93), ("Shreveport", 32.53, -93.75), ("Knoxville", 35.96, -83.92),
    ("Billings", 45.78, -108.50), ("Anchorage", 61.22, -149.90), ("Honolulu", 21.31, -157.86), ("Waco", 31.55, -97.15),
    ("Beaumont", 30.08, -94.10), ("Midland", 32.00, -102.08), ("Tyler", 32.35, -95.30), ("Abilene", 32.45, -99.73),
    ("Brownsville", 25.90, -97.50), ("McAllen", 26.20, -98.23), ("San Angelo", 31.46, -100.44), ("Wichita Falls", 33.91, -98.49),
)


def miles(lat1, lon1, lat2, lon2):
    r = 3958.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def nearest_city(h):
    """(name, miles) of the nearest big city that is not the house's own town, or None."""
    if h.get("lat") is None or h.get("lon") is None:
        return None
    own = str(h.get("city") or "").lower()
    best = min(((c, miles(h["lat"], h["lon"], la, lo)) for c, la, lo in BIG_CITIES if c.lower() != own), key=lambda x: x[1])
    return best if best[1] >= 8 else None


# ------------------------------------------------------------------ stock clips (only when clearly relevant)
def _pexels_key():
    for p in (ROOT / "settings.json", Path.home() / ".videogen" / "settings.json"):
        try:
            k = json.loads(p.read_text()).get("pexels_api_key")
            if k:
                return k
        except Exception:  # noqa: BLE001
            pass
    return None


def _slug_words(url):
    m = re.search(r"/video/([a-z0-9-]+?)-\d+/?$", url or "")
    return set((m.group(1) if m else "").split("-"))


def stock_clip(query, must_all, must_any=(), log=print, min_dur=5.0):
    """A landscape Pexels clip whose own page title has every word of must_all and one of must_any; else None.
    -> local mp4 path. Nothing loosely related is ever used: no match = no clip (the shot keeps its pictures)."""
    key = _pexels_key()
    if not key:
        return None
    tag = re.sub(r"[^a-z0-9]+", "_", f"{query}|{'_'.join(must_all)}|{'_'.join(must_any)}".lower())[:90]
    meta = _cache(f"stock/{tag}.json")
    if meta.is_file():
        d = json.loads(meta.read_text())
        return d.get("path") if d.get("path") and Path(d["path"]).is_file() else None
    meta.parent.mkdir(parents=True, exist_ok=True)
    try:
        r = requests.get("https://api.pexels.com/videos/search", params={"query": query, "per_page": 30, "orientation": "landscape"},
                         headers={"Authorization": key}, timeout=30)
        r.raise_for_status()
        vids = r.json().get("videos") or []
    except Exception as e:  # noqa: BLE001
        log(f"home countdown: stock search failed ({type(e).__name__})")
        return None
    need = [w.lower() for w in must_all]
    anyw = [w.lower() for w in must_any]
    for v in vids:
        words = _slug_words(v.get("url"))
        if not all(w in words for w in need) or (anyw and not any(w in words for w in anyw)):
            continue
        if (v.get("duration") or 0) < min_dur:
            continue
        files = [f for f in v.get("video_files") or [] if f.get("file_type") == "video/mp4" and (f.get("width") or 0) >= 1280
                 and (f.get("width") or 0) <= 2560 and (f.get("height") or 1) < (f.get("width") or 0)]
        if not files:
            continue
        f = min(files, key=lambda f: abs((f.get("width") or 0) - 1920))
        out = _cache(f"stock/pexels_{v['id']}.mp4")
        try:
            if not out.is_file():
                with requests.get(f["link"], timeout=120, stream=True, headers={"User-Agent": UA}) as rr:
                    rr.raise_for_status()
                    with open(out, "wb") as fh:
                        for chunk in rr.iter_content(1 << 16):
                            fh.write(chunk)
        except Exception as e:  # noqa: BLE001
            log(f"home countdown: stock clip not saved ({type(e).__name__})")
            continue
        meta.write_text(json.dumps({"path": str(out), "page": v.get("url"), "words": sorted(words)}))
        return str(out)
    meta.write_text(json.dumps({"path": None}))
    return None
