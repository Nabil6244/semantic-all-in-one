"""You Story motion graphics: one short line of text ("Paris > London", "Dad 80 kg / You 3 kg") -> the data gfx.js draws, timed on the spoken words."""
from __future__ import annotations

import functools
import gzip
import json
import math
import re
from pathlib import Path

GFX = ("count", "bars", "race", "map", "timeline", "chat", "news", "steps")
MARKS = ("circle", "arrow", "underline", "cross")
KIND_LIKE = {"counter": "count", "number": "count", "chart": "bars", "graph": "bars", "compare": "bars", "bar": "bars", "route": "map", "journey": "map", "years": "timeline", "messages": "chat", "message": "chat",
             "texts": "chat", "newspaper": "news", "headline": "news", "diagram": "steps", "flow": "steps", "process": "steps"}
HOW = {"count": '"text": "11 KG" (or "100 > 3" to count from one number to another)', "bars": '"text": "grandpa 80 kg / you 3 kg", 2 to 5 of them', "map": '"text": "Paris > London", 1 to 5 places',
       "timeline": '"text": "1987 first job / 1999 caught", 2 to 5 of them', "chat": '"text": "grandpa: Where are you? / you: Hiding", 1 to 4 messages', "news": '"text": the headline, up to 45 letters', "race": '"text": "1990: cats 5, dogs 9 / 2020: cats 12, dogs 8", 2 to 6 dates', "steps": '"text": "soap > secret door > spy base", 2 to 5 of them'}
SPLIT = re.compile(r"\s*[|;\n]\s*|\s+/\s+|\s*(?:->|\u2192|>)\s*")
NUM = re.compile(r"([$\u20ac\u00a3]?)\s*(\d[\d,]*(?:\.\d+)?)\s*(.*)$")
WEAK = {"the", "and", "you", "are", "for", "was", "his", "her", "has", "your", "with", "from", "that", "this", "not", "who", "what", "where", "how", "why", "did", "but"}
MAP_W, MAP_H = 1500, 830
# lat, lon of places stories go to; every country is known too, anything else can carry its own numbers
CITY = {"london": (51.5, -.12), "paris": (48.86, 2.35), "berlin": (52.52, 13.4), "madrid": (40.42, -3.7), "rome": (41.9, 12.5), "venice": (45.44, 12.33), "milan": (45.46, 9.19), "lisbon": (38.72, -9.14), "amsterdam": (52.37, 4.9),
        "brussels": (50.85, 4.35), "vienna": (48.21, 16.37), "prague": (50.08, 14.43), "warsaw": (52.23, 21.01), "budapest": (47.5, 19.04), "athens": (37.98, 23.73), "istanbul": (41.01, 28.98), "moscow": (55.75, 37.62), "kyiv": (50.45, 30.52),
        "stockholm": (59.33, 18.07), "oslo": (59.91, 10.75), "copenhagen": (55.68, 12.57), "helsinki": (60.17, 24.94), "dublin": (53.35, -6.26), "edinburgh": (55.95, -3.19), "zurich": (47.37, 8.54), "geneva": (46.2, 6.14), "barcelona": (41.39, 2.17),
        "new york": (40.71, -74.0), "washington": (38.9, -77.04), "boston": (42.36, -71.06), "chicago": (41.88, -87.63), "miami": (25.76, -80.19), "houston": (29.76, -95.37), "dallas": (32.78, -96.8), "denver": (39.74, -104.99), "las vegas": (36.17, -115.14),
        "los angeles": (34.05, -118.24), "san francisco": (37.77, -122.42), "seattle": (47.61, -122.33), "toronto": (43.65, -79.38), "vancouver": (49.28, -123.12), "mexico city": (19.43, -99.13), "havana": (23.11, -82.37), "rio": (-22.91, -43.17),
        "rio de janeiro": (-22.91, -43.17), "sao paulo": (-23.55, -46.63), "buenos aires": (-34.6, -58.38), "lima": (-12.05, -77.04), "bogota": (4.71, -74.07), "cairo": (30.04, 31.24), "casablanca": (33.57, -7.59), "lagos": (6.52, 3.38),
        "nairobi": (-1.29, 36.82), "cape town": (-33.92, 18.42), "johannesburg": (-26.2, 28.05), "dubai": (25.2, 55.27), "riyadh": (24.71, 46.68), "mecca": (21.39, 39.86), "medina": (24.47, 39.61), "jerusalem": (31.77, 35.21), "tehran": (35.69, 51.39),
        "baghdad": (33.31, 44.36), "karachi": (24.86, 67.0), "lahore": (31.55, 74.34), "islamabad": (33.68, 73.05), "delhi": (28.61, 77.21), "new delhi": (28.61, 77.21), "mumbai": (19.08, 72.88), "dhaka": (23.81, 90.41), "bangkok": (13.76, 100.5),
        "singapore": (1.35, 103.82), "jakarta": (-6.21, 106.85), "manila": (14.6, 120.98), "hong kong": (22.32, 114.17), "shanghai": (31.23, 121.47), "beijing": (39.9, 116.4), "seoul": (37.57, 126.98), "tokyo": (35.68, 139.69), "osaka": (34.69, 135.5),
        "sydney": (-33.87, 151.21), "melbourne": (-37.81, 144.96), "auckland": (-36.85, 174.76), "honolulu": (21.31, -157.86), "north pole": (84.0, 0.0), "south pole": (-80.0, 0.0), "hawaii": (20.8, -156.3), "siberia": (62.0, 100.0), "california": (36.8, -119.4),
        "texas": (31.0, -99.0), "florida": (28.0, -81.7), "alaska": (64.0, -152.0)}
CALLED = {"usa": "united states of america", "us": "united states of america", "america": "united states of america", "united states": "united states of america", "uk": "united kingdom", "england": "united kingdom", "britain": "united kingdom", "czech republic": "czechia"}


def _low(s: str) -> str:
    return re.sub(r"[^\w ]", "", str(s).lower()).strip()


@functools.lru_cache(maxsize=1)
def _lands() -> list:
    f = Path(__file__).resolve().parent.parent / "map_scene" / "data" / "countries.json.gz"
    out = []
    for q in json.loads(gzip.decompress(f.read_bytes()))["features"]:
        g = q["g"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        out.append({"names": {_low(x) for x in [q["n"], *(q.get("alt") or [])]}, "iso": q["iso"], "polys": [[[(p[0], p[1]) for p in r] for r in poly] for poly in polys]})
    return out


def _inside(x: float, y: float, ring: list) -> bool:
    hit, j = False, len(ring) - 1
    for i, (xi, yi) in enumerate(ring):
        xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            hit = not hit
        j = i
    return hit


def _middle(ring: list) -> tuple:
    a = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        k = x0 * y1 - x1 * y0
        a, cx, cy = a + k, cx + (x0 + x1) * k, cy + (y0 + y1) * k
    return (abs(a) / 2, cx / (3 * a), cy / (3 * a)) if a else (0, *ring[0])


def spot(name: str):
    """"Paris", "Japan" or "Hook (51.28, -0.96)" -> {label, lon, lat, iso} or None."""
    m = re.search(r"\(?\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*\)?\s*$", name)
    label = (name[:m.start()] if m else name).strip()
    k = _low(label)
    if m and abs(float(m[1])) <= 85 and abs(float(m[2])) <= 180:
        lat, lon = float(m[1]), float(m[2])
    elif k in CITY:
        lat, lon = CITY[k]
    else:
        land = next((q for q in _lands() if CALLED.get(k, k) in q["names"]), None)
        if not land:
            return None
        _, lon, lat = max(_middle(p[0]) for p in land["polys"])
        return {"label": label, "lon": lon, "lat": lat, "iso": land["iso"]}
    land = next((q for q in _lands() if any(_inside(lon, lat, p[0]) for p in q["polys"])), None)
    return {"label": label, "lon": lon, "lat": lat, "iso": land["iso"] if land else ""}


def _thin(ring: list, tol: float) -> list:
    """Fewer points, same outline (Douglas-Peucker without recursion)."""
    keep, todo = {0, len(ring) - 1}, [(0, len(ring) - 1)]
    while todo:
        a, b = todo.pop()
        (x0, y0), (x1, y1) = ring[a], ring[b]
        n, best, at = math.hypot(x1 - x0, y1 - y0), 0.0, 0
        for i in range(a + 1, b):
            x, y = ring[i]
            d = abs((x1 - x0) * (y0 - y) - (x0 - x) * (y1 - y0)) / n if n > 1e-9 else math.hypot(x - x0, y - y0)
            if d > best:
                best, at = d, i
        if best > tol:
            keep.add(at)
            todo += [(a, at), (at, b)]
    return [ring[i] for i in sorted(keep)]


def _chart(items: list) -> dict:
    """Stops -> their pixels on the map card and the countries around them."""
    for a, b in zip(items, items[1:]):                      # the short way round the world
        while b["lon"] - a["lon"] > 180:
            b["lon"] -= 360
        while b["lon"] - a["lon"] < -180:
            b["lon"] += 360
    merc = lambda lat: math.degrees(math.log(math.tan(math.pi / 4 + math.radians(max(-80, min(84, lat))) / 2)))
    xs, ys = [i["lon"] for i in items], [merc(i["lat"]) for i in items]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    span = max((max(xs) - min(xs)) / 0.62, (max(ys) - min(ys)) / 0.5 * MAP_W / MAP_H, 30 if len(items) == 1 else 12)
    k = MAP_W / min(span, 350)
    px = lambda lon, lat: (round((lon - cx) * k, 1), round((cy - merc(lat)) * k, 1))
    for i in items:
        i["x"], i["y"] = px(i["lon"], i["lat"])
    used = [(i["x"], i["y"] - 50, 84, i) for i in items]                    # every pin first, so no name lies on a pin or on another name
    for i in items:
        w = len(i["label"]) * 30 + 50
        lx = max(-MAP_W / 2 + w / 2 + 16, min(MAP_W / 2 - w / 2 - 16, i["x"]))
        spots = [(lx, i["y"] - 158), (lx, i["y"] + 54), (i["x"] + w / 2 + 56, i["y"] - 60), (i["x"] - w / 2 - 56, i["y"] - 60), (i["x"] + w / 2 + 30, i["y"] + 60), (i["x"] - w / 2 - 30, i["y"] + 60),
                 (i["x"] + w / 2 + 30, i["y"] - 170), (i["x"] - w / 2 - 30, i["y"] - 170), (lx, i["y"] + 140), (lx, i["y"] - 245)]
        ok = lambda p: abs(p[0]) + w / 2 < MAP_W / 2 and abs(p[1]) + 40 < MAP_H / 2 and all(o is i or abs(p[0] - x) > (w + v) / 2 + 8 or abs(p[1] - y) > (84 if o is None else 78) for x, y, v, o in used)
        i["lx"], i["ly"] = (round(v, 1) for v in next((p for p in spots if ok(p)), spots[0]))
        i["w"] = w
        used.append((i["lx"], i["ly"], w, None))
    land = []
    for q in _lands():
        rings = []
        for off in (-360, 0, 360):
            for poly in q["polys"]:
                lo, hi = min(p[0] for p in poly[0]) + off, max(p[0] for p in poly[0]) + off
                if (hi - cx) * k < -MAP_W * 0.55 or (lo - cx) * k > MAP_W * 0.55:
                    continue
                for r in poly:
                    p = [px(x + off, y) for x, y in r]
                    if max(b for _, b in p) < -MAP_H * 0.55 or min(b for _, b in p) > MAP_H * 0.55 or (max(a for a, _ in p) - min(a for a, _ in p)) + (max(b for _, b in p) - min(b for _, b in p)) < 9:
                        continue
                    p = _thin(p, 1.6)
                    if len(p) > 3:
                        rings.append(p)
        if rings:
            land.append({"iso": q["iso"], "rings": rings})
    return {"w": MAP_W, "h": MAP_H, "k": round(k, 1), "land": land}


def _number(s: str) -> dict:
    m = NUM.search(s)
    if not m:
        return {}
    raw = m[2].replace(",", "")
    return {"v": float(raw), "pre": m[1], "dec": len(raw.split(".")[1]) if "." in raw else 0, "unit": m[3].strip(), "label": s[:m.start()].strip(" :-="), "year": "," not in m[2] and raw.isdigit() and 1000 <= int(raw) <= 2100 and not m[3].strip()}


def read(kind: str, text: str, tag: str, people: dict, things: dict, alias: dict, bad: list, icon=lambda s: "") -> tuple[dict, str]:
    """The line of a graphic -> (its data, the text without map numbers). Mistakes go to `bad` with the right form."""
    parts = [p.strip() for p in SPLIT.split(text) if p.strip()]
    few, many = {"count": (1, 2), "bars": (2, 5), "race": (2, 6), "map": (1, 5), "timeline": (2, 5), "chat": (1, 4), "news": (1, 1), "steps": (2, 5)}[kind]
    if kind == "news":
        parts = [text] if text else []
    if not few <= len(parts) <= many:
        bad.append(f"{tag}: a {kind} shot needs {HOW[kind]}")
        return {"items": []}, text

    def owner(s: str) -> dict:
        k = s.strip().lower()
        k = k if k in people or k in things else alias.get(re.sub(r"^(the|a|an|your|his|her) ", "", k), k)
        return {"id": k} if k in people else {"thing": k} if k in things else {}

    def pictured(it: dict, name: str) -> dict:
        """A label with no person or thing of the story gets a ready object when one has exactly its name."""
        o, k = owner(name), name.strip().lower()
        if not o and icon(k):
            things[k] = {"draw": k, "size": 0.4, "made": "plastic", "ready": 1, "icon": icon(k)}
            o = {"thing": k}
        return {**it, **o}
    if kind == "race":
        rows, dates = {}, []
        for p in parts:
            head, _, rest = p.partition(":")
            got = [(_number(x), x) for x in re.split(r",\s+", rest) if x.strip()]
            if not got or any(not n or not n["label"] for n, _ in got):
                bad.append(f"{tag}: \"{p}\": a race shot needs {HOW['race']}")
                return {"items": []}, text
            dates.append({"head": head.strip(), "label": ""})
            for n, _ in got:
                r = rows.setdefault(n["label"].lower(), pictured({"label": n["label"], "unit": n["unit"], "pre": n["pre"], "v": []}, n["label"]))
                r["v"] += [r["v"][-1] if r["v"] else 0] * (len(dates) - 1 - len(r["v"])) + [n["v"]]
        for r in rows.values():
            r["v"] += [r["v"][-1]] * (len(dates) - len(r["v"]))
        return {"items": dates, "rows": list(rows.values())[:6]}, text
    items, limit = [], {"chat": 60, "news": 45, "timeline": 34}.get(kind, 26)
    for p in parts:
        if kind == "count":
            it = _number(p)
        elif kind == "bars":
            it = _number(p)
            if it and not it["label"]:
                bad.append(f"{tag}: \"{p}\": write whose number it is first, like {HOW[kind]}")
            it = it and pictured({**it, "year": False}, it["label"])
        elif kind == "map":
            it = spot(p)
            if not it:
                bad.append(f"{tag}: I do not know where \"{p}\" is; write its latitude and longitude after it, like \"{p} (51.3, -1.1)\"")
                continue
        elif kind == "timeline":
            m = re.match(r"((?:in |day |year |age )?\S*\d\S*(?: ?(?:bc|ad|am|pm)\b)?)\s*[:\-\u2013]?\s*(.*)$", p, re.I)
            it = {"head": m[1], "label": m[2] or m[1]} if m and m[2] else {"head": "", "label": p}
            it = pictured(it, it["label"])
        elif kind == "chat":
            who, _, say = p.partition(":")
            o = owner(who) if say else {}
            if "id" not in o:
                bad.append(f"{tag}: \"{p}\": start a message with who writes it, like {HOW[kind]}")
                continue
            it = {"id": o["id"], "label": say.strip()}
        else:
            it = pictured({"label": p}, p) if kind == "steps" else {"label": p}
        if not it:
            bad.append(f"{tag}: \"{p}\" has no number; a {kind} shot needs {HOW[kind]}")
            continue
        if len(it.get("label") or "") > limit:
            bad.append(f"{tag}: \"{it['label'][:30]}...\" is too long for a {kind} shot; keep it under {limit} letters")
        items.append(it)
    if kind == "count" and items:
        items = [{**items[-1], "from": items[0]["v"] if len(items) == 2 else 0}]
        if items[0]["year"] and len(parts) == 1:
            items[0]["from"] = items[0]["v"] - 40
    data = {"items": items}
    if kind == "map" and items:
        data |= _chart(items)
        text = " > ".join(i["label"] for i in items)
    if kind == "chat":
        data["title"] = next((i["id"].title() for i in items if i["id"] != "you"), "Messages")
    return data, text


def time(kind: str, data: dict, said: list, a: float, d: float, numbers) -> None:
    """Every part of a graphic arrives on its own words; parts nobody names are spread evenly."""
    norm, items = lambda w: re.sub(r"[^\w]", "", str(w).lower()), data["items"]
    raws = [(v, raw.split()[0]) for v, _, raw in numbers(" ".join(w["w"] for w in said))]
    n, last = len(items), 0.0
    for i, it in enumerate(items):
        hear = [t for t in re.findall(r"\w+", str(it.get("label") or "").lower()) if len(t) > 2] + ([str(it["id"])] if it.get("id") and kind != "chat" else [])
        hear = [h for h in hear if h not in WEAK] or hear
        val = it.get("v") if "v" in it else next((float(x) for x in re.findall(r"\d+", it.get("head") or "")), None)
        first = {norm(r) for v, r in raws if val is not None and abs(v - val) < 1e-6} | ({f"{val:g}", str(int(val))} if val is not None else set())
        t = None
        if kind != "news":
            t = next((w["s"] - a for w in said if norm(w["w"]) in first and w["s"] - a > last), None) if kind in ("count", "timeline", "race") else None
            t = t if t is not None else next((w["s"] - a for w in said if norm(w["w"]).rstrip("s") in {h.rstrip("s") for h in hear} and w["s"] - a > last), None)
        if kind == "count":
            it["at"] = round(max(0.55, min((t + 0.12) if t is not None else 0.9, d - 0.35)), 3)
            continue
        lo = last + 0.28 if i else 0.12
        hi = max(lo, d - 0.4 - 0.3 * (n - 1 - i))
        even = 0.12 + (d * 0.68) * i / max(1, n - 1) if n > 1 else 0.12
        it["at"] = round(0.15 if i == 0 else max(lo, min(t if t is not None else even, hi)), 3)
        last = it["at"]


def sounds(s: dict) -> list:
    """The sounds of a graphic shot (seconds from its row's start)."""
    I, k = s["data"]["items"], s["kind"]
    if k == "count":
        return [(0.05, "ticks", -13), (I[0]["at"], "boom", -8), (I[0]["at"] + 0.02, "pop", -9)]
    if k == "news":
        return [(0.0, "heavy", -8), (0.48, "slap", -7)] if s["on"] != "screen" else [(0.0, "pop", -10), (0.22, "swish", -9)]
    if k == "map":
        return [(0.0, "paper", -10)] + [x for i, it in enumerate(I) for x in ([(it["at"] - 0.5, "swish", -11)] if i else []) + [(it["at"] + 0.2, "pop", -9)]]
    return [(it["at"], {"bars": "swish", "race": "swish", "timeline": "click", "chat": "pop", "steps": "pop"}[k], -9) for it in I if it["at"] >= 0]
