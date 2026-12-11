"""Hybrid Map: a picture asked for a named place must show that place (viewer comments, 2026-12-12).

Viewers of the Reno and Sacramento videos saw Las Vegas, Chicago, a Roanoke station, a Colorado courthouse and Gettysburg
where the narration named Reno or South Mountain. Stock sites hold almost no footage of most US towns, so a search for
"Reno downtown casino" came back with any casino, and the picker never asked whether the result was of Reno.

This module is that question. For a stock request that names a place:
  * strict  - the result's own text (title / tags / page link) names the place: picked first.
  * Commons - nothing strict: Wikimedia Commons (real, titled photos) is searched for the request, then for the place name.
  * loose   - still nothing: a result that names no OTHER known place may be used (a plain desert road, not another city).
A result that names a different city or state than the request is never used.

It is switched on only for Hybrid Map projects: `enable(images_dir)` leaves a marker file in the project's picture folder,
so a later Retry from the Visual Plan is checked the same way. Every other style is untouched.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

MARKER = ".place_check"
_WORD = re.compile(r"[A-Za-z][A-Za-z'\-]*|\d+")
_TOKEN = re.compile(r"[a-z0-9]+")

# words that are capitalised in a request but do not name a place
_NOT_PLACE = {
    "a", "an", "the", "of", "in", "on", "at", "and", "or", "with", "from", "by", "to", "for", "near", "over", "into", "through",
    "aerial", "drone", "timelapse", "time-lapse", "view", "views", "footage", "video", "photo", "photograph", "picture", "image", "shot",
    "close", "closeup", "close-up", "wide", "establishing", "cinematic", "night", "day", "sunset", "sunrise", "dawn", "dusk", "morning",
    "evening", "winter", "summer", "spring", "autumn", "fall", "snow", "rain", "old", "historic", "historical", "vintage", "antique",
    "modern", "early", "late", "black", "white", "colour", "color", "sepia", "archival", "archive", "map", "maps", "busy", "empty",
    "downtown", "people", "crowd", "crowds", "traffic", "cars", "car", "train", "trains", "railroad", "railway", "steam", "locomotive",
    "wagon", "wagons", "covered", "pioneer", "pioneers", "settlers", "miners", "mining", "gold", "silver", "rush", "boom", "town",
    "city", "street", "streets", "skyline", "neon", "casino", "casinos", "sign", "signs", "building", "buildings", "house", "houses",
    "bridge", "river", "lake", "mountains", "mountain", "desert", "valley", "highway", "road", "interstate", "freeway", "portrait",
    "painting", "engraving", "illustration", "drawing", "lithograph", "union", "confederate", "civil", "war", "soldiers", "soldier",
    "battle", "battlefield", "general", "major", "colonel", "captain", "president", "governor", "us", "u.s", "usa", "american",
    "native", "indian", "tribe", "state", "capitol", "university", "college", "hotel", "airport", "station", "dam", "canal",
}

# words in a place name that do not tell one place from another
_GENERIC = {
    "north", "south", "east", "west", "northern", "southern", "eastern", "western", "upper", "lower", "new", "old", "great", "little",
    "big", "grand", "central", "saint", "st", "san", "santa", "los", "las", "el", "la", "le", "de", "du", "fort", "mount", "mt", "port",
    "river", "lake", "lakes", "mountain", "mountains", "hill", "hills", "valley", "canyon", "desert", "pass", "summit", "peak", "falls",
    "bay", "beach", "island", "islands", "creek", "springs", "spring", "county", "city", "town", "state", "street", "avenue", "square",
    "bridge", "arch", "station", "park", "hall", "house", "courthouse", "building", "tower", "hotel", "casino", "museum", "church",
    "cathedral", "national", "memorial", "monument", "capitol", "dam", "basin", "range", "plains", "plain", "trail", "road", "highway",
    "railroad", "railway", "depot", "district", "downtown", "university", "college", "airport", "harbor", "harbour", "port", "point",
}

US_STATES = {
    "alabama", "alaska", "arizona", "arkansas", "california", "colorado", "connecticut", "delaware", "florida", "georgia", "hawaii",
    "idaho", "illinois", "indiana", "iowa", "kansas", "kentucky", "louisiana", "maine", "maryland", "massachusetts", "michigan",
    "minnesota", "mississippi", "missouri", "montana", "nebraska", "nevada", "new hampshire", "new jersey", "new mexico", "new york",
    "north carolina", "north dakota", "ohio", "oklahoma", "oregon", "pennsylvania", "rhode island", "south carolina", "south dakota",
    "tennessee", "texas", "utah", "vermont", "virginia", "washington", "west virginia", "wisconsin", "wyoming",
}
COUNTRIES = {
    "usa", "america", "canada", "mexico", "england", "britain", "scotland", "wales", "ireland", "france", "germany", "spain", "italy",
    "portugal", "netherlands", "belgium", "switzerland", "austria", "poland", "russia", "ukraine", "turkey", "egypt", "india", "pakistan",
    "china", "japan", "korea", "australia", "brazil", "argentina", "chile", "peru", "colombia", "kenya", "nigeria", "iran", "iraq",
}
REGIONS = US_STATES | COUNTRIES

# well-known places a stock result may name; one of them that the request does not name means the result is somewhere else
KNOWN_PLACES = US_STATES | COUNTRIES | {
    "las vegas", "new york", "manhattan", "brooklyn", "los angeles", "hollywood", "san francisco", "oakland", "san jose", "san diego",
    "sacramento", "fresno", "chicago", "houston", "dallas", "austin", "san antonio", "phoenix", "tucson", "denver", "pueblo",
    "colorado springs", "salt lake", "seattle", "portland", "spokane", "boise", "reno", "carson city", "elko", "tahoe", "miami",
    "orlando", "tampa", "atlanta", "nashville", "memphis", "new orleans", "boston", "philadelphia", "pittsburgh", "baltimore",
    "detroit", "cleveland", "cincinnati", "columbus", "indianapolis", "milwaukee", "minneapolis", "st louis", "kansas city", "omaha",
    "oklahoma city", "albuquerque", "santa fe", "el paso", "charlotte", "raleigh", "richmond", "roanoke", "norfolk", "gettysburg",
    "antietam", "honolulu", "anchorage", "buffalo", "louisville", "jacksonville", "savannah", "charleston", "washington dc",
    "london", "paris", "berlin", "rome", "madrid", "barcelona", "lisbon", "amsterdam", "vienna", "prague", "moscow", "istanbul",
    "dubai", "tokyo", "beijing", "shanghai", "hong kong", "singapore", "bangkok", "mumbai", "delhi", "karachi", "lahore", "sydney",
    "melbourne", "toronto", "vancouver", "montreal", "mexico city", "rio", "havana", "cairo",
}


def _tokens(text: str) -> List[str]:
    return _TOKEN.findall((text or "").lower())


def _flat(text: str) -> str:
    return " " + " ".join(_tokens(text)) + " "


def request_places(request: str) -> List[str]:
    """The place names in a stock request ("aerial of downtown Reno Nevada at night" -> ["Reno Nevada"]): runs of capitalised
    words that are not ordinary words. Empty when the request names no place."""
    words = _WORD.findall(request or "")
    out: List[str] = []
    run: List[str] = []
    for w in words:
        if w[:1].isupper() and (w.lower() not in _NOT_PLACE or (run and w.lower() in _GENERIC)):
            run.append(w)   # "Truckee River", "South Mountain", "Virginia City": an ordinary word inside a name stays in it
            continue
        if run:
            out.append(" ".join(run))
        run = []
    if run:
        out.append(" ".join(run))
    return out


def _region_split(phrase: str) -> Tuple[str, str]:
    """('Reno', 'Nevada') for 'Reno Nevada': the trailing state / country is cut off, unless it is the whole phrase."""
    low = " ".join(_tokens(phrase))
    for region in sorted(REGIONS, key=len, reverse=True):
        if low.endswith(" " + region) and low != region:
            return low[: -len(region) - 1].strip(), region
    return low, ""


def place_keys(request: str) -> List[str]:
    """What a result's text must contain to be of the requested place, most specific first. A place name gives its last
    distinctive word ("Truckee River" -> "truckee", "Jesse Lee Reno" -> "reno"); a name made only of ordinary words is kept
    whole ("South Mountain", "Virginia City"). A state or country counts only when nothing more specific is named."""
    keys: List[str] = []
    regions: List[str] = []
    for phrase in request_places(request):
        core, region = _region_split(phrase)
        if region:
            regions.append(region)
        if not core:
            continue
        if core in REGIONS and " " not in core:
            regions.append(core)
            continue
        distinct = [t for t in core.split() if t not in _GENERIC and t not in REGIONS and len(t) > 1]
        key = distinct[-1] if distinct else core
        if key in REGIONS:
            regions.append(key)
        elif key not in keys:
            keys.append(key)
    return keys or list(dict.fromkeys(regions))


def candidate_text(c) -> str:
    extra = getattr(c, "extra", {}) or {}
    return _flat(" ".join(str(x or "") for x in (getattr(c, "source_url", ""), extra.get("alt"), extra.get("tags"), extra.get("title"))))


def names_place(c, keys: Iterable[str]) -> bool:
    text = candidate_text(c)
    return any(f" {k} " in text for k in keys)


def names_other_place(c, request: str) -> Optional[str]:
    """A well-known place the result names that the request does not ('las vegas' for a Reno request), else None. A state or
    country counts only when the request names one itself and the result does not name the requested place (a Reno photo
    tagged 'nevada' is fine; a 'california' photo for a 'Reno Nevada' request is not)."""
    text = candidate_text(c)
    asked = _flat(request)
    asked_regions = [r for r in REGIONS if f" {r} " in asked]
    strict = names_place(c, place_keys(request))
    for place in KNOWN_PLACES:
        if f" {place} " not in text or f" {place} " in asked:
            continue
        if place in REGIONS and (strict or not asked_regions):
            continue
        if any(f" {place} " in f" {a} " for a in asked_regions):
            continue
        return place
    return None


def split(candidates, request: str):
    """(strict, loose): results that name the requested place, and results that at least name no other place."""
    keys = place_keys(request)
    strict, loose = [], []
    for c in candidates:
        if names_other_place(c, request):
            continue
        (strict if keys and names_place(c, keys) else loose).append(c)
    return strict, loose


def commons_queries(request: str, first_query: str) -> List[str]:
    """Wikimedia Commons searches for a place request: the sharp request, then the place name with its state."""
    out = [q for q in (first_query,) if q]
    places = request_places(request)
    if places:
        out.append(" ".join(places[:2]))
    return list(dict.fromkeys(" ".join(q.split()) for q in out if q.strip()))


# ---- switched on per project -------------------------------------------------------------------------------------

def enable(images_dir) -> None:
    try:
        d = Path(images_dir)
        d.mkdir(parents=True, exist_ok=True)
        (d / MARKER).write_text("Hybrid Map: pictures of a named place must show that place (place_check.py)\n", encoding="utf-8")
    except OSError:
        pass


def is_on(folder) -> bool:
    try:
        return folder is not None and (Path(folder) / MARKER).is_file()
    except OSError:
        return False


def active_for(provider) -> bool:
    """True when this stock provider is fetching for a Hybrid Map project (its picture folder carries the marker)."""
    f = getattr(getattr(provider, "cache", None), "used_ids_file", None)
    return f is not None and is_on(Path(f).parent)
