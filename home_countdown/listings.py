"""Houses for the countdown: found by topic, read from Zillow links, or taken from a folder you made.

Every house ends up as a folder out/home_countdown/listings/<id>/ with facts.json + photo_01.jpg ...; a run reads only those.

Sources
  search(topic, ...)   RealtyAPI /search/byaddress (a place + filters) or /search/byaiprompt (a sentence)  [needs the key]
  from_links([...])    Zillow listing links -> /pro/byurl                                                   [needs the key]
  from_folder(path)    your own houses: one sub-folder per house, photos + facts.json (or facts.txt "key: value")
The RealtyAPI key: Settings 'realtyapi_api_key' (the same one the Research tab uses) or REALTYAPI_API_KEY.
The response shape is not published, so every field is looked for by name anywhere in the answer.
"""
import hashlib
import json
import os
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "out" / "home_countdown" / "listings"
BASE = "https://zillow.realtyapi.io"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
MAX_PHOTOS = 12
STATE_NAMES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado", "CT": "Connecticut",
    "DE": "Delaware", "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana",
    "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina", "ND": "North Dakota",
    "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming", "DC": "Washington D.C.",
}
FACT_KEYS = ("id", "price", "address", "city", "state", "zip", "beds", "baths", "sqft", "lot_sqft", "year", "type", "lat", "lon",
             "description", "days_on_market", "url", "source", "hoa", "features")


class NoKey(RuntimeError):
    pass


# ------------------------------------------------------------------ key + http
def api_key(settings=None):
    if settings is None:
        settings = {}
        for p in (ROOT / "settings.json", Path.home() / ".videogen" / "settings.json"):
            try:
                settings = {**json.loads(p.read_text(encoding="utf-8")), **settings}
            except (OSError, ValueError):
                pass
    return str(settings.get("realtyapi_api_key") or "").strip() or os.environ.get("REALTYAPI_API_KEY", "").strip()


def _get(path, params, key, timeout=40, tries=3):
    url = f"{BASE}{path}?{urllib.parse.urlencode({k: v for k, v in params.items() if v not in (None, '')})}"
    last = None
    for n in range(tries):
        req = urllib.request.Request(url, headers={"x-realtyapi-key": key, "User-Agent": UA, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (401, 403):
                raise NoKey(f"RealtyAPI refused the key (HTTP {e.code}); check it in Settings") from None
            if e.code not in (429, 500, 502, 503, 504):
                break
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            last = e
        time.sleep(1.5 * (n + 1))
    raise RuntimeError(f"RealtyAPI {path} failed: {last}")


# ------------------------------------------------------------------ reading any answer
def _walk(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from _walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v)


def _find(o, *names):
    """First non-empty value of any of these keys, searched breadth-first (the top level wins)."""
    queue = [o]
    while queue:
        cur = queue.pop(0)
        if isinstance(cur, dict):
            for n in names:
                v = cur.get(n)
                if v not in (None, "", [], {}):
                    return v
            queue.extend(v for v in cur.values() if isinstance(v, (dict, list)))
        elif isinstance(cur, list):
            queue.extend(v for v in cur if isinstance(v, (dict, list)))
    return None


def _num(v):
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, dict):
        return _num(v.get("value") or v.get("amount"))
    m = re.search(r"[\d,.]+", str(v or ""))
    if not m:
        return None
    try:
        x = float(m.group(0).replace(",", ""))
    except ValueError:
        return None
    s = str(v).lower()
    if re.search(r"\d\s*m\b", s):
        x *= 1e6
    elif re.search(r"\d\s*k\b", s):
        x *= 1e3
    return x


def _photo_urls(o):
    """Biggest jpeg/webp of every photo, in listing order."""
    out = []
    for d in _walk(o):
        mixed = d.get("mixedSources") if isinstance(d, dict) else None
        if isinstance(mixed, dict):
            cands = []
            for fmt in ("jpeg", "webp"):
                for c in mixed.get(fmt) or []:
                    if isinstance(c, dict) and c.get("url"):
                        cands.append((int(c.get("width") or 0), c["url"]))
            if cands:
                out.append(max(cands)[1])
    if not out:
        for d in _walk(o):
            for k in ("highResolutionLink", "url", "imgSrc", "image", "href"):
                v = d.get(k) if isinstance(d, dict) else None
                if isinstance(v, str) and re.search(r"\.(jpe?g|webp|png)(\?|$)", v, re.I) and "photos.zillowstatic" in v:
                    out.append(v)
    if not out:   # a plain list of url strings (propimages)
        for v in (o.get("images") or o.get("photos") or []) if isinstance(o, dict) else []:
            if isinstance(v, str) and v.startswith("http"):
                out.append(v)
    seen, uniq = set(), []
    for u in out:
        base = re.sub(r"-[a-z_]*\d*[a-z_]*\.(jpe?g|webp)$", "", u)
        if base not in seen:
            seen.add(base)
            uniq.append(u)
    return uniq


def normalise(raw, source="realtyapi", url=""):
    """Any listing-shaped dict -> our facts dict (missing facts stay None)."""
    addr = _find(raw, "address")
    street = city = state = zipc = ""
    if isinstance(addr, dict):
        street = addr.get("streetAddress") or addr.get("street") or addr.get("line") or ""
        city, state, zipc = addr.get("city") or "", addr.get("state") or "", addr.get("zipcode") or addr.get("zip") or ""
    elif isinstance(addr, str):
        street = addr.split(",")[0].strip()
        m = re.search(r",\s*([^,]+),\s*([A-Z]{2})\s*(\d{5})?", addr)
        if m:
            city, state, zipc = m.group(1).strip(), m.group(2), m.group(3) or ""
    street = street or _find(raw, "streetAddress") or ""
    city = city or _find(raw, "city") or ""
    state = state or _find(raw, "state") or ""
    zipc = zipc or _find(raw, "zipcode", "zip") or ""
    zpid = _find(raw, "zpid", "id")
    lat, lon = _find(raw, "latitude", "lat"), _find(raw, "longitude", "lng", "lon")
    f = {
        "id": str(zpid or hashlib.sha1(f"{street}|{city}|{state}".encode()).hexdigest()[:10]),
        "price": _num(_find(raw, "price", "listPrice", "unformattedPrice")),
        "address": str(street).strip(), "city": str(city).strip(), "state": str(state).strip().upper()[:2], "zip": str(zipc),
        "beds": _num(_find(raw, "bedrooms", "beds")), "baths": _num(_find(raw, "bathrooms", "baths")),
        "sqft": _num(_find(raw, "livingArea", "livingAreaValue", "sqft", "area")),
        "lot_sqft": _num(_find(raw, "lotAreaValue", "lotSize", "lot_sqft")),
        "year": _num(_find(raw, "yearBuilt", "year")),
        "type": str(_find(raw, "homeType", "propertyType", "type") or "").replace("_", " ").lower(),
        "lat": _num(lat), "lon": _num(lon),
        "description": str(_find(raw, "description") or "")[:3000],
        "days_on_market": _num(_find(raw, "daysOnZillow", "days_on_market")),
        "hoa": _num(_find(raw, "monthlyHoaFee", "hoaFee", "hoa")),
        "url": url or str(_find(raw, "hdpUrl", "detailUrl", "url") or ""),
        "source": source,
    }
    if f["url"].startswith("/"):
        f["url"] = "https://www.zillow.com" + f["url"]
    if f["lot_sqft"] and str(_find(raw, "lotAreaUnits") or "").lower().startswith("acre"):
        f["lot_sqft"] *= 43560
    f["features"] = features_of(f["description"])
    return f


FEATURE_WORDS = (
    ("pool", "a pool"), ("hot tub", "a hot tub"), ("waterfront", "water frontage"), ("lake", "a lake view"),
    ("ocean", "ocean views"), ("mountain view", "mountain views"), ("fireplace", "a fireplace"), ("acre", "acreage"),
    ("barn", "a barn"), ("workshop", "a workshop"), ("basement", "a basement"), ("garage", "a garage"),
    ("deck", "a deck"), ("porch", "a porch"), ("renovated", "a renovation"), ("updated", "updates"),
    ("hardwood", "hardwood floors"), ("granite", "granite counters"), ("quartz", "quartz counters"),
    ("vaulted", "vaulted ceilings"), ("fenced", "a fenced yard"), ("solar", "solar panels"), ("dock", "a dock"),
    ("guest house", "a guest house"), ("theater", "a home theater"), ("wine", "a wine room"), ("elevator", "an elevator"),
    ("fixer", "fixer-upper potential"), ("as-is", "an as-is sale"), ("cash only", "a cash-only sale"),
)


def features_of(text):
    t = str(text or "").lower()
    return [nice for w, nice in FEATURE_WORDS if w in t][:6]


# ------------------------------------------------------------------ saving
def folder_of(fid):
    return CACHE / re.sub(r"[^A-Za-z0-9_-]+", "_", str(fid))


def _download(url, dst, timeout=40):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
    if len(data) < 4000:
        raise ValueError("too small")
    dst.write_bytes(data)
    return dst


def save(facts, photo_urls, log=print, max_photos=MAX_PHOTOS):
    d = folder_of(facts["id"])
    d.mkdir(parents=True, exist_ok=True)
    have = sorted(d.glob("photo_*.jpg"))
    if len(have) < min(len(photo_urls), max_photos):
        for i, u in enumerate(photo_urls[:max_photos], 1):
            dst = d / f"photo_{i:02d}.jpg"
            if dst.is_file():
                continue
            try:
                _download(u, dst)
            except Exception as e:  # noqa: BLE001 - one missing photo never stops a house
                log(f"home countdown: photo {i} of {facts.get('address') or facts['id']} not saved ({type(e).__name__})")
    facts = dict(facts, photos=[p.name for p in sorted(d.glob("photo_*.jpg"))])
    (d / "facts.json").write_text(json.dumps(facts, indent=1), encoding="utf-8")
    return load(d)


def load(d):
    d = Path(d)
    jf = d / "facts.json"
    facts = {}
    if jf.is_file():
        facts = json.loads(jf.read_text(encoding="utf-8"))
    elif (d / "facts.txt").is_file():
        for line in (d / "facts.txt").read_text(encoding="utf-8").splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                facts[k.strip().lower().replace(" ", "_")] = v.strip()
    for k in FACT_KEYS:
        facts.setdefault(k, None)
    for k in ("price", "beds", "baths", "sqft", "lot_sqft", "year", "lat", "lon", "days_on_market", "hoa"):
        if facts.get(k) is not None and not isinstance(facts[k], (int, float)):
            facts[k] = _num(facts[k])
    facts["id"] = str(facts.get("id") or d.name)
    facts["state"] = (facts.get("state") or "").strip().upper()[:2]
    if not facts.get("features"):
        facts["features"] = features_of(facts.get("description"))
    pics = [p for p in sorted(d.iterdir()) if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") and not p.name.startswith(".")]
    facts["photo_paths"] = [str(p) for p in pics]
    facts["dir"] = str(d)
    return facts


# ------------------------------------------------------------------ sources
def details(zpid=None, url=None, key=None, log=print):
    key = key or api_key()
    if not key:
        raise NoKey("no RealtyAPI key: add it in Settings (RealtyAPI key) or use a folder of your own houses")
    raw = _get("/pro/byurl", {"url": url}, key) if url else _get("/pro/byzpid", {"zpid": zpid}, key)
    facts = normalise(raw, url=url or "")
    from home_countdown import extras
    facts["extra"] = extras.extra_of(raw)      # rent estimate, Zestimate, tax, price history, listing text, schools
    photos = _photo_urls(raw)
    if len(photos) < 4:
        try:
            more = _get("/propimages", {"byzpid": facts["id"]} if not url else {"byurl": url}, key)
            photos = photos + [u for u in _photo_urls(more) if u not in photos]
        except Exception as e:  # noqa: BLE001
            log(f"home countdown: extra photos not read ({e})")
    return save(facts, photos, log=log)


def from_links(links, log=print, key=None):
    out = []
    for u in links:
        u = u.strip()
        if not u:
            continue
        m = re.search(r"/(\d{6,})_zpid", u)
        cached = folder_of(m.group(1)) if m else None
        if cached and (cached / "facts.json").is_file() and list(cached.glob("photo_*.jpg")):
            out.append(load(cached))
            continue
        try:
            out.append(details(url=u, key=key, log=log))
            log(f"home countdown: read {out[-1].get('address') or u}")
        except NoKey:
            raise
        except Exception as e:  # noqa: BLE001
            log(f"home countdown: link skipped ({e}): {u}")
    return out


SORTS = {"cheapest": "Price_Low_to_High", "most expensive": "Price_High_to_Low", "newest": "Newest", "biggest": "Square_Feet",
         "largest lot": "Lot_Size", "oldest": "Year_Built"}


def parse_topic(topic):
    """'10 cheapest homes in Texas under $150k' -> search filters (anything not understood goes to the AI search)."""
    t = str(topic or "").strip()
    low = t.lower()
    q = {"count": 10, "sort": "", "location": "", "max_price": None, "min_price": None, "keywords": "", "status": "For_Sale"}
    m = re.match(r"\s*(?:top\s*)?(\d{1,2})\b", low)
    if m:
        q["count"] = max(3, min(20, int(m.group(1))))
    for w, s in SORTS.items():
        if w in low:
            q["sort"] = s
            break
    if re.search(r"\bcheap|\baffordable|\blowest price|\bbudget", low) and not q["sort"]:
        q["sort"] = "Price_Low_to_High"
    if re.search(r"\bmansion|\bluxury|\bexpensive", low) and not q["sort"]:
        q["sort"] = "Price_High_to_Low"
    m = re.search(r"under\s*\$?\s*([\d.,]+\s*[km]?)", low)
    if m:
        q["max_price"] = int(_num(m.group(1)))
    m = re.search(r"(?:over|above)\s*\$?\s*([\d.,]+\s*[km]?)", low)
    if m:
        q["min_price"] = int(_num(m.group(1)))
    m = re.search(r"\b(?:in|near|around)\s+([A-Za-z .,'-]+?)(?:\s+(?:under|over|above|for|with|that|right now|\$)|[?!.]|$)", t, re.I)
    if m:
        q["location"] = m.group(1).strip(" ,.")
    q["home_type"] = "Houses"
    for w, ht in (("condo", "Condos/Co-ops"), ("townhome", "Townhomes"), ("townhouse", "Townhomes"), ("mobile", "Manufactured"),
                  ("manufactured", "Manufactured"), ("land", "Lots-Land"), ("lot ", "Lots-Land"), ("multi", "Multi-family")):
        if w in low:
            q["home_type"] = ht
            break
    for w in ("pool", "waterfront", "acre", "barn", "horse", "lake", "fixer", "mountain", "ocean", "farm", "cabin", "log"):
        if w in low:
            q["keywords"] = (q["keywords"] + " " + w).strip()
    return q


def _usable(d):
    """A search hit worth a details call: for sale, a real price, a real photo."""
    lst = d.get("listing") if isinstance(d.get("listing"), dict) else {}
    if str(lst.get("marketingStatus") or "").lower() == "offmarket":
        return False
    if (_num(d.get("price") if "price" in d else d.get("unformattedPrice")) or 0) <= 0:
        return False
    media = d.get("media")
    if isinstance(media, dict) and "nophoto" in json.dumps(media.get("propertyPhotoLinks") or {}):
        return False
    return True


def _results(raw):
    """The house dicts inside a search answer."""
    hits = []
    for d in _walk(raw):
        if isinstance(d, dict) and d.get("zpid") and not _usable(d):
            continue
        if isinstance(d, dict) and d.get("zpid") and (d.get("price") is not None or d.get("bedrooms") is not None
                                                      or d.get("unformattedPrice") is not None):
            hits.append(d)
    seen, out = set(), []
    for h in hits:
        z = str(h.get("zpid"))
        if z not in seen:
            seen.add(z)
            out.append(h)
    return out


def search(topic, count=None, log=print, key=None, extra=2):
    """Houses for a topic. Returns facts with photos saved (a few spare houses in case one has no photos)."""
    key = key or api_key()
    if not key:
        raise NoKey("no RealtyAPI key: add it in Settings (RealtyAPI key) or use a folder of your own houses")
    q = parse_topic(topic)
    n = count or q["count"]
    if q["location"]:
        pr = ""
        if q["max_price"] or q["min_price"]:
            pr = ",".join(x for x in (f"min:{q['min_price']}" if q["min_price"] else "", f"max:{q['max_price']}" if q["max_price"] else "") if x)
        if not q["min_price"] and q["sort"] == "Price_Low_to_High":
            pr = ",".join(x for x in ("min:20000", f"max:{q['max_price']}" if q["max_price"] else "") if x)   # no $1 auctions / lots
        # without these filters a whole-state search ignores the sort and mixes in land, foreclosures and $0 listings
        params = {"location": q["location"], "listingStatus": q["status"], "sortOrder": q["sort"] or "Homes_for_you",
                  "listPriceRange": pr, "keywords": q["keywords"], "homeType": q["home_type"],
                  "listingTypeOptions": "Agent listed,Owner Posted,New Construction", "page": 1}
        log(f"home countdown: searching {q['location']} ({params['sortOrder'].replace('_', ' ').lower()})")
        raw = _get("/search/byaddress", params, key)
    else:
        log(f"home countdown: AI search: {topic}")
        raw = _get("/search/byaiprompt", {"ai_search_prompt": topic, "sortOrder": q["sort"], "page": 1}, key)
    hits = _results(raw)
    if q["sort"] == "Price_Low_to_High":   # skip land / tiny lots / $1 auctions that the cheapest sort brings first
        hits = [h for h in hits if (_num(h.get("price") or h.get("unformattedPrice")) or 0) >= 15000 and h.get("bedrooms")]
    log(f"home countdown: {len(hits)} house(s) found, reading the first {n + extra}")
    out = []
    for h in hits:
        if len(out) >= n:
            break
        z = str(h.get("zpid"))
        cached = folder_of(z)
        try:
            if (cached / "facts.json").is_file() and len(list(cached.glob("photo_*.jpg"))) >= 4:
                f = load(cached)
            else:
                f = details(zpid=z, key=key, log=log)
            if not f.get("price"):          # the search answer has the price when the details do not
                f["price"] = _num(h.get("price") if "price" in h else h.get("unformattedPrice"))
        except NoKey:
            raise
        except Exception as e:  # noqa: BLE001
            log(f"home countdown: house {z} skipped ({e})")
            continue
        if len(f["photo_paths"]) < 3 or not f.get("price"):
            log(f"home countdown: {f.get('address') or z} skipped (only {len(f['photo_paths'])} photos)")
            continue
        out.append(f)
        log(f"home countdown: {len(out)}/{n} {f.get('address')}, {f.get('city')} {f.get('state')}  ${f['price']:,.0f}")
    return out


def from_folder(path):
    """Your own houses: every sub-folder with photos is a house (a folder with photos right inside is one house)."""
    p = Path(path)
    subs = [d for d in sorted(p.iterdir()) if d.is_dir() and not d.name.startswith(".")] if p.is_dir() else []
    houses = [load(d) for d in subs]
    if not houses and p.is_dir():
        houses = [load(p)]
    return [h for h in houses if h["photo_paths"]]


def gather(topic="", links=None, folder=None, count=None, log=print, key=None):
    """One call for the runner: folder > links > topic search."""
    if folder:
        houses = from_folder(folder)
        log(f"home countdown: {len(houses)} house(s) from your folder")
    elif links:
        houses = from_links(links, log=log, key=key)
    else:
        houses = search(topic, count=count, log=log, key=key)
    if count:
        houses = houses[:count]
    return houses
