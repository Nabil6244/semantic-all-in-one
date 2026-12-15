"""Home Countdown runner: what the app page, make_video, the Studio tool and the command line call.

plan(...)   = Generate: houses (search / links / folder) -> countdown script -> voice + word times -> Prepper Host director
              (host lines, Flow-voice host clips if asked) -> countdown shots. -> a plan dict.
render(...) = Render: draw every shot, mix voice + effects + music, write the mp4 and a thumbnail .jpg next to it.
No Gemini. Listing data: RealtyAPI (key in Settings) or your own folder.

  python -m home_countdown.runner "10 cheapest homes in Texas"  [--links a,b] [--folder dir] [--count 8]
                                  [--talking flow|clips|off] [--preview] [--no-flow] [--out video.mp4]
"""
import hashlib
import json
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from home_countdown import listings, script as hscript, render as hr  # noqa: E402
from home_countdown import host as hchost  # noqa: E402
from home_countdown import extras  # noqa: E402
from prepper_host import director, flow  # noqa: E402
from prepper_host import runner as phr  # noqa: E402

OUT = ROOT / "out" / "home_countdown"
EDGE_VOICE = "en-US-AndrewNeural"
Stopped = hr.Stopped
CAP = {"rank": 5.5, "map": 6.0, "price": 5.0, "facts": 7.5, "ppsf": 7.0, "board": 14.0, "history": 5.5, "quote": 8.5,
       "con": 6.5, "rent": 9.0, "town": 9.0, "climate": 9.5}
END_CARD = 6.0          # the branded end screen after the last word
TOUR_PIECE = 3.2
MOVES = ("push_in", "pan_right", "pull_out", "pan_left", "push_in_low", "drift")


def pic_key(path):
    return "hc_" + hashlib.sha1(str(path).encode()).hexdigest()[:12]


def prepare_houses(houses, topic=""):
    """Countdown order + the words and keys every template needs."""
    ordered = hscript.rank_houses(houses, topic)
    n = len(ordered)
    for i, h in enumerate(ordered):
        h["rank"] = n - i
        h["price_text"] = hscript.money_short(h.get("price")) if (h.get("price") or 0) >= 1e6 else hscript.money(h.get("price"))
        h["place_text"] = hscript.place(h)
        h["state_name"] = hscript.state_name(h)
        h["ppsf"] = hscript.ppsf(h)
        h["ppsf_text"] = f"${h['ppsf']:,.0f} PER SQ FT" if h.get("ppsf") else ""
        h["photo_keys"] = [pic_key(p) for p in h.get("photo_paths") or []]
        h["hero"] = h["photo_keys"][0] if h["photo_keys"] else None
    return ordered


def _is_plan(path):
    """A floor plan picture: mostly white, almost no colour."""
    try:
        from PIL import Image, ImageStat
        im = Image.open(path).convert("RGB").resize((96, 64))
        hsv = im.convert("HSV")
        sat = ImageStat.Stat(hsv).mean[1]
        white = sum(1 for px in im.getdata() if min(px) > 225) / (96 * 64)
        return sat < 22 and white > 0.55
    except Exception:  # noqa: BLE001
        return False


def _asides(h):
    """Short bracket notes for the tour: '(built in 1952)', '(about 70 miles from Houston)', '(that's a 0.34-acre lot)'."""
    out = []
    near = h.get("near")
    if near:
        out.append(f"(about {int(round(near[1], -1) if near[1] >= 20 else round(near[1]))} miles from {near[0]})")
    a = hscript.acres(h)
    if a and a >= 0.2:
        out.append(f"(that's {a:.2f} acres)" if a < 10 else f"(that's {a:.0f} acres)")
    if h.get("year") and 1800 < h["year"] < 2030:
        out.append(f"(built in {int(h['year'])})")
    sch = ((h.get("extra") or {}).get("schools") or [])
    if sch and sch[0].get("distance") is not None and sch[0]["distance"] <= 2:
        out.append(f"({sch[0]['name']} is {sch[0]['distance']:.1f} miles away)")
    return out[:3]


def gather_extras(houses, log=print, stock=True):
    """The data the richer segments use: listing extras, satellite around the address, nearest city, floor plans,
    and for the top 3 the town (Wikipedia), its weather (Open-Meteo) and only clearly relevant stock clips."""
    for h in houses:
        extras.enrich(h, log=log)
        h["near"] = extras.nearest_city(h)
        h["sat"] = extras.satellite(h["lat"], h["lon"], log=log) if h.get("lat") is not None and h.get("lon") is not None else []
        h["plans"] = [k for k, p in zip(h.get("photo_keys") or [], h.get("photo_paths") or []) if _is_plan(p)]
        h["asides"] = _asides(h)
        if True:     # every house gets its town + weather (the long-form channels spend minutes per house on the place)
            h["town"] = extras.town(h.get("city"), h.get("state"), log=log)
            if h.get("lat") is not None:
                h["climate"] = extras.climate(h["lat"], h["lon"], log=log)
            if stock and h.get("city"):
                full = extras.STATE_FULL.get(h.get("state") or "", "")
                words = [w for w in re.findall(r"[a-z]+", h["city"].lower()) if len(w) > 2]
                # only a clip whose own title names this town; else one naming the state with a town / aerial word
                h["town_clip"] = (extras.stock_clip(f"{h['city']} {full}", words, log=log) if words else None) or (
                    extras.stock_clip(f"{full} small town", full.lower().split(), ("town", "city", "downtown", "aerial", "street",
                                                                                   "neighborhood", "houses"), log=log) if full else None)
            c = h.get("climate") or {}
            if stock and c:
                if c.get("rain_in", 0) >= 45:
                    h["climate_clip"] = extras.stock_clip("rain falling on street", [], ("rain", "rainy", "raining", "rainfall"), log=log)
                elif c.get("hot_high", 0) >= 92:
                    h["climate_clip"] = extras.stock_clip("hot summer sun sky", [], ("sun", "sunny", "heat", "summer", "sunlight"), log=log)
                elif c.get("cold_low", 99) <= 28:
                    h["climate_clip"] = extras.stock_clip("snow falling winter", [], ("snow", "snowing", "snowfall"), log=log)
    return houses


def _facts_rows(h):
    rows = []
    if h.get("beds"):
        rows.append({"label": "BEDROOMS", "value": hscript.num_words(h["beds"]), "num": h["beds"]})
    if h.get("baths"):
        rows.append({"label": "BATHROOMS", "value": hscript.num_words(h["baths"]), "num": h["baths"]})
    if h.get("sqft"):
        rows.append({"label": "SQUARE FEET", "value": f"{int(h['sqft']):,}", "num": h["sqft"]})
    a = hscript.acres(h)
    if a and a >= 0.15:
        rows.append({"label": "LOT", "value": f"{a:.2f} ACRES" if a < 10 else f"{a:.0f} ACRES", "num": a})
    if h.get("year") and 1800 < h["year"] < 2030:
        rows.append({"label": "BUILT", "value": str(int(h["year"])), "num": None})
    for j, r in enumerate(rows[:5]):
        r["at"] = round(0.35 + 0.42 * j, 2)
    return rows[:5]


def countdown(spec, rows, houses, seed=11, words=None):
    """The director's shots -> countdown shots. Host rows keep the director's host / split / pip shots (and their Flow
    clips), with the house photo beside the host; every house row becomes its template; sound cues are redone."""
    rnd = random.Random(seed)
    by_row = {}
    for s in spec["shots"]:
        by_row.setdefault(s.get("row"), []).append(s)
    # every row's own time from the spoken words (the director merges short rows into the one before; a price must stay)
    if words:
        spans = [(sp["t0"], sp["t1"]) for sp in director.align(rows, words, spec["duration"])]
    else:
        spans = [None] * len(rows)
    for k in range(len(spans) - 1):
        if spans[k] and spans[k + 1]:
            spans[k] = (spans[k][0], spans[k + 1][0])
    ptr = {i: 1 for i in range(len(houses))}
    first_tour = set()
    out, sfx = [], []
    seg = None
    mv = 0

    def photo(hi, step=True):
        keys = houses[hi]["photo_keys"]
        if not keys:
            return None
        k = keys[ptr[hi] % len(keys)] if len(keys) > 1 else keys[0]
        if step:
            ptr[hi] += 1
            if len(keys) > 1 and ptr[hi] % len(keys) == 0:
                ptr[hi] += 1          # the hero comes back last
        return k

    def add(kind, a, b, hi=None, **kw):
        nonlocal mv
        s = {"t0": round(a, 3), "t1": round(b, 3), "kind": kind, "house": hi, "move": MOVES[mv % len(MOVES)], **kw}
        mv += 1
        if hi is not None and seg == hi:
            s["seg_t0"] = seg_t0
        out.append(s)
        return s

    aside_at = {}

    def tour(a, b, hi, chips=None):
        n = max(1, int(round((b - a) / TOUR_PIECE)))
        for j in range(n):
            x, y = a + (b - a) * j / n, a + (b - a) * (j + 1) / n
            s = add("tour", x, y, hi, pic=photo(hi), chips=(chips if j == 0 else None))
            if chips is not None and j == 0:
                s["lt"] = True          # the price + town lower third on the house's first tour piece; a corner tag after
            if s["pic"] in (houses[hi].get("plans") or []):
                s["plan"] = True
            k = aside_at.get(hi, 0)
            notes = houses[hi].get("asides") or []
            if not chips and k < len(notes) and y - x >= 2.4:
                s["aside"] = notes[k]
                aside_at[hi] = k + 1
            if j == 0 and chips:
                for c in range(min(3, len(chips))):
                    sfx.append({"t": x + 0.4 + 0.35 * c, "name": "pop"})
            elif j > 0:
                sfx.append({"t": x, "name": "swish"})

    def montage(a, b, only=None):
        idx = [i for i in range(len(houses)) if houses[i]["hero"]]
        rnd.shuffle(idx)
        n = max(1, int(round((b - a) / 1.9)))
        keys = [k for k in (houses[only].get("photo_keys") or [houses[only]["hero"]]) if k] if only is not None else []
        for j in range(n):
            x, y = a + (b - a) * j / n, a + (b - a) * (j + 1) / n
            if keys:       # a tease of one house: its own photos, one after another
                add("montage", x, y, only, pic=keys[j % len(keys)])
            else:
                h_i = idx[j % len(idx)] if idx else None
                add("montage", x, y, h_i, pic=houses[h_i]["hero"] if h_i is not None else None)
            sfx.append({"t": x, "name": "swish"})

    seg_t0 = 0.0
    for k, r in enumerate(rows):
        shots = by_row.get(k) or []
        hc = r.get("hc") or {}
        kind, hi = hc.get("kind") or "host", hc.get("house")
        if spans[k]:
            a, b = spans[k]
        elif shots:
            a, b = min(s["t0"] for s in shots), max(s["t1"] for s in shots)
        else:
            continue
        if b - a < 0.05:
            continue
        if kind == "host":     # the director's host shots, cut to this row's own time
            pairs = [(s, dict(s, t0=max(s["t0"], a), t1=min(s["t1"], b))) for s in shots if s["t1"] > a and s["t0"] < b]
            if not pairs:
                pairs = [(None, {"t0": a, "t1": b, "kind": "host", "row": k, "move": "push_in"})]
            pairs[0][1]["t0"], pairs[-1][1]["t1"] = a, b
            for s0, s1 in pairs:   # a talking clip keeps its words on the lips when the shot's start moves
                if s0 is not None and s1.get("talk") and "talk_at" in s1:
                    s1["talk_at"] = round(max(0.0, s1["talk_at"] + (s1["t0"] - s0["t0"])), 3)
            shots = [s1 for _s0, s1 in pairs]
        if kind == "rank":
            seg, seg_t0 = hi, a
        if kind == "host":
            for s in shots:
                s = dict(s)
                if s["kind"] in ("host", "split", "pip") and not s.get("talk"):
                    # never a still of the host (owner 2026-12-11): a line with no Flow clip of him plays over moving
                    # house pictures instead -- this house's tour inside its segment, else a montage of the homes
                    if hi is not None and hi == seg:
                        tour(s["t0"], s["t1"], hi)
                    else:
                        montage(s["t0"], s["t1"])
                    if "subscribe" in r["line"].lower():
                        out[-1]["sub"] = True
                    continue
                if "subscribe" in r["line"].lower() and s is not None:
                    s["sub"] = True
                if s["kind"] in ("split", "pip", "broll") and hi is not None:
                    s["pic"] = photo(hi)
                s["house"] = hi if hi == seg else None
                if s["house"] is not None:
                    s["seg_t0"] = seg_t0
                out.append(s)
            continue
        cap = CAP.get(kind)
        if kind == "montage":
            montage(a, b, hc.get("only") if isinstance(hc.get("only"), int) and hc["only"] < len(houses) else None)
            continue
        if kind == "tour":
            chips = None
            if hi not in first_tour:
                first_tour.add(hi)
                chips = [c for c in (houses[hi].get("features") or [])][:3]
                chips = [re.sub(r"^(a|an)\s+", "", c) for c in chips]
                if len(houses[hi].get("photo_keys") or []) >= 6 and b - a >= 4.5:   # the photo wall opens the walk-through
                    g = min(b - 1.5, a + 3.4)
                    add("grid", a, g, hi)
                    sfx.append({"t": a, "name": "whoosh"})
                    a = g
            tour(a, b, hi, chips)
            continue
        if kind == "map" and houses[hi].get("sat") and b - a >= 3.0:
            # Google-Earth fly-in: the globe in space, down to the street at the address
            from home_countdown.render import HCDrawer as _HD
            add("street", a, b, hi)
            sfx += [{"t": a, "name": "whoosh"}, {"t": a + _HD.fly_time(b - a), "name": "pin"}]
            continue
        end = min(b, a + cap) if cap else b
        if b - end < 1.6:       # a short remainder stays on the card
            end = b
        if kind == "board":
            one = next((h for h in houses if h["rank"] == 1), houses[-1])
            add("board", a, end, None, pic=one["hero"])
            sfx.append({"t": a, "name": "whoosh"})
            step = min(0.5, (end - a - 2) / max(1, len(houses)))
            for j in range(len(houses)):
                sfx.append({"t": a + 0.3 + j * step, "name": "pop"})
        elif kind == "rank":
            add("rank", a, end, hi, pic=houses[hi]["hero"])
            sfx += [{"t": a, "name": "whoosh"}, {"t": a + 0.32, "name": "slam"}]
            if houses[hi]["rank"] == 1:
                sfx.append({"t": max(0.0, a - 2.2), "name": "riser"})
        elif kind == "map":
            add("map", a, end, hi)
            sfx += [{"t": a, "name": "swish"}, {"t": a + 1.75, "name": "pin"}]
        elif kind == "price":
            add("price", a, end, hi, pic=houses[hi]["hero"])
            hit = a + 0.15 + min(0.9, max(0.35, (end - a) * 0.4))     # when the count lands (render.k_price)
            sfx += [{"t": a, "name": "whoosh"}, {"t": hit, "name": "cash"}, {"t": hit, "name": "slam"}]
        elif kind == "facts":
            fr = _facts_rows(houses[hi])
            # every other house gets the listing card with the yellow box round its facts instead of the fact rows
            add("listing" if houses[hi]["rank"] % 2 == 0 else "facts", a, end, hi, pic=photo(hi), facts=fr)
            sfx.append({"t": a, "name": "whoosh"})
            sfx += [{"t": a + it["at"], "name": "tick"} for it in fr]
        elif kind == "ppsf":
            add("ppsf", a, end, hi, pic=photo(hi, step=False) or houses[hi]["hero"])
            sfx.append({"t": a, "name": "whoosh"})
        elif kind == "history":
            add("history", a, end, hi, pic=houses[hi]["hero"])
            sfx += [{"t": a, "name": "whoosh"}, {"t": a + 1.2, "name": "slam"}]
        elif kind == "quote":
            add("quote", a, end, hi, pic=photo(hi), quote=hc.get("quote") or "")
            sfx.append({"t": a, "name": "whoosh"})
        elif kind == "con":
            add("con", a, end, hi, pic=photo(hi), tag=hc.get("tag") or "")
            sfx += [{"t": a + 0.3, "name": "slam"}]
        elif kind == "rent":
            add("rent", a, end, hi, pic=photo(hi, step=False) or houses[hi]["hero"])
            sfx.append({"t": a, "name": "whoosh"})
            sfx += [{"t": a + 0.6 + 0.45 * j, "name": "tick"} for j in range(4)]
        elif kind in ("town", "climate"):
            add(kind, a, end, hi, pic=houses[hi]["hero"])
            sfx.append({"t": a, "name": "chapter" if kind == "town" else "whoosh"})
        else:
            add("tour", a, end, hi, pic=photo(hi) if hi is not None else None)
        if end < b:
            if hi is not None:
                tour(end, b, hi)
            else:
                out[-1]["t1"] = round(b, 3)
    out.sort(key=lambda s: s["t0"])
    if out:     # the branded end screen after the last word
        voice_end = spec["duration"]
        spec["duration"] = round(voice_end + END_CARD, 3)
        out.append({"t0": round(voice_end, 3), "t1": spec["duration"], "kind": "end", "house": None, "move": "drift"})
        sfx += [{"t": voice_end + 0.1, "name": "whoosh"}, {"t": voice_end + 2.2, "name": "pop"}, {"t": voice_end + 2.5, "name": "cash"}]
    # no gaps / overlaps
    for i in range(1, len(out)):
        out[i]["t0"] = out[i - 1]["t1"]
    if out:
        out[0]["t0"] = 0.0
        out[-1]["t1"] = spec["duration"]
    spec["shots"] = [s for s in out if s["t1"] - s["t0"] > 0.02]
    spec["sfx"] = sorted(sfx, key=lambda e: e["t"])
    spec["chapters"] = []
    # only the Flow pictures a shot still uses
    used = {s.get("pic") for s in spec["shots"]} | {s.get("bg") for s in spec["shots"]}
    spec["pictures"] = {k: v for k, v in spec["pictures"].items() if k in used}
    return spec


def _compact(h):
    keep = ("rank", "price", "price_text", "place_text", "city", "state", "state_name", "lat", "lon", "address", "ppsf",
            "ppsf_text", "hero", "features", "beds", "baths", "sqft", "url", "id", "zip", "lot_sqft", "year", "photo_keys",
            "sat", "town", "climate", "town_clip", "climate_clip", "plans", "asides", "near")
    out = {k: h.get(k) for k in keep}
    ex = h.get("extra") or {}
    out["extra"] = {k: ex.get(k) for k in ("rent", "zestimate", "tax", "tax_value", "history")}
    return out


def plan(topic="", links=None, folder=None, houses=None, count=None, host="marcus", talking="flow", preview=False,
         use_flow=True, edge_voice=None, voice_file=None, title=None, log=print, cancel=None, sound="music", seed=7, stock=True):
    """talking: "flow" = the host's lines are his own Flow clips (lips match, uses Flow video credits once per line),
    "clips" = three silent talking clips of him looped under the Edge voice, "off" = his still set picture."""
    if houses is None:
        houses = listings.gather(topic=topic, links=links, folder=folder, count=count, log=log)
    houses = [h for h in houses if h.get("photo_paths")]
    if len(houses) < 3:
        raise ValueError(f"only {len(houses)} house(s) with photos: a countdown needs at least 3")
    houses = prepare_houses(houses, topic)
    gather_extras(houses, log=log, stock=stock)
    title_s, rows = hscript.write(houses, topic=topic, host_name=host, seed=seed, region_of=hr.region_of)
    title = title or title_s
    meta = hchost.ensure(host, use_flow=use_flow, talking=(talking == "clips"), log=log, cancel=cancel)
    size = phr.size_for(preview)
    vo = phr._voice(" ".join(r["line"] for r in rows), voice_file, edge_voice or EDGE_VOICE, log)
    spec = director.direct(rows, vo["words"], vo["duration"], size=size, host_meta=meta, title=title)
    if talking == "flow" and meta.get("portrait"):
        rows, spec, vo = phr._flow_voice(rows, spec, meta, edge_voice or EDGE_VOICE, size, title, use_flow, log, cancel)
    spec = countdown(spec, rows, houses, seed=seed, words=vo["words"])
    spec["voice_path"] = vo["path"]
    spec["sound"] = sound
    spec["subscribe"] = False      # the button pops on the "hit subscribe" line instead of over the board
    spec["music"] = hr.MUSIC[seed % len(hr.MUSIC)]
    spec["host"] = {k: meta.get(k) for k in ("name", "tagline", "look", "set_image", "portrait", "dir")}
    spec["houses"] = [_compact(h) for h in houses]
    first_host = next((s for s in spec["shots"] if s["kind"] in ("host", "split")), None)
    if first_host and meta.get("portrait"):
        first_host["namebar"] = True
    clips = list(meta.get("talk_clips") or [])
    if talking == "clips" and clips:
        rnd = random.Random(seed)
        for s in spec["shots"]:
            if s["kind"] in ("host", "split", "pip") and not s.get("talk"):
                s["talk"] = clips[rnd.randrange(len(clips))]
                s["talk_at"] = round(rnd.uniform(0, 1.0), 2)
    pics = {k: p for h in houses for k, p in zip(h["photo_keys"], h["photo_paths"])}
    for k in spec["pictures"]:
        if flow.have(k):
            pics[k] = flow.have(k)
    spec["assets"] = {"pictures": pics, "fallback": meta.get("set_image") or houses[-1]["photo_paths"][0]}
    words = title.split()
    m = re.match(r"\s*(\d+\s+\S+\s+\S+)\s+((?:in|near|around)\s+[^()]+?)(?:\s+right now|\s+for sale)?\s*(?:\(|$)", title, re.I)
    # "13 Cheapest Homes" / "in West Virginia": whole words only, never a line cut mid-phrase
    spec["thumb_lines"] = [m.group(1), m.group(2)] if m else [" ".join(words[:3]), " ".join(words[3:7])]
    kinds = {}
    for s in spec["shots"]:
        kinds[s["kind"]] = kinds.get(s["kind"], 0) + 1
    spoken = (spec.get("flow_voice") or {}).get("spoken", 0)
    return {"spec": spec, "title": title, "seconds": spec["duration"], "shots": len(spec["shots"]), "kinds": kinds,
            "houses": len(houses), "host": meta.get("name"), "host_ready": bool(meta.get("portrait")), "host_clips": spoken}


def save(spec, path):
    return phr.save(spec, path)


def load(path):
    return phr.load(path)


def render(spec, out, progress=None, cancel=None, log=print, workers=None):
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    say = progress or (lambda f, m="": None)
    with tempfile.TemporaryDirectory() as wd:
        silent, wav = Path(wd) / "picture.mp4", Path(wd) / "mix.wav"
        hr.render_picture(spec, spec["assets"], silent, workers=workers, cancel=cancel,
                          progress=lambda f, m: say(0.02 + 0.9 * f, m))
        if cancel and cancel():
            raise Stopped("Stopped.")
        say(0.93, "mixing the sound")
        rep = hr.mix(spec, wav, sound=spec.get("sound", "music"))
        log(f"home countdown: mix peak {rep['peak_db']} dBFS")
        say(0.97, "writing the video")
        part = out.with_name(out.stem + ".part.mp4")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent), "-i", str(wav), "-map", "0:v", "-map", "1:a",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(part)],
                       check=True, timeout=3600)
        part.replace(out)
    thumb = None
    try:
        thumb = str(hr.thumbnail(spec, out.with_suffix(".jpg")))
    except Exception as e:  # noqa: BLE001
        log(f"home countdown: thumbnail not made ({e})")
    say(1.0, "done")
    return {"video": str(out), "seconds": spec["duration"], "thumbnail": thumb}


def slug(text):
    return re.sub(r"[^A-Za-z0-9]+", "_", str(text)).strip("_")[:60] or "home_countdown"


def make(topic="", links=None, folder=None, count=None, out=None, log=print, progress=None, cancel=None, **kw):
    """Generate + Render in one go (autorun / Studio / command line)."""
    r = plan(topic=topic, links=links, folder=folder, count=count, log=log, cancel=cancel, **kw)
    out = Path(out or OUT / f"{slug(r['title'])}.mp4")
    save(r["spec"], out.with_suffix(".plan.json"))
    log(f"home countdown: {r['houses']} houses, {r['shots']} shots, {r['seconds']:.0f} s; rendering")
    res = render(r["spec"], out, progress=progress, cancel=cancel, log=log)
    return {**{k: v for k, v in r.items() if k != "spec"}, **res}


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Home Countdown: Top N homes for sale video with a host")
    ap.add_argument("topic", nargs="?", default="")
    ap.add_argument("--links", help="Zillow links, comma or newline separated")
    ap.add_argument("--folder", help="a folder of your own houses (one sub-folder per house)")
    ap.add_argument("--count", type=int)
    ap.add_argument("--host", default="marcus")
    ap.add_argument("--talking", default="flow", choices=("flow", "clips", "off"))
    ap.add_argument("--edge", default=EDGE_VOICE)
    ap.add_argument("--voice", help="your own voiceover file (the script is printed first; read it as written)")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--no-flow", action="store_true")
    ap.add_argument("--sound", default="music", choices=("voice", "fx", "music"))
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    links = [x for x in re.split(r"[,\s]+", a.links or "") if x.startswith("http")] or None
    res = make(topic=a.topic, links=links, folder=a.folder, count=a.count, out=a.out, host=a.host, talking=a.talking,
               preview=a.preview, use_flow=not a.no_flow, edge_voice=a.edge, voice_file=a.voice, sound=a.sound,
               progress=lambda f, m="": print(f"{int(f * 100)}% {m}", flush=True))
    print(json.dumps(res))


if __name__ == "__main__":
    main()
