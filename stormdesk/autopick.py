"""Storm Desk auto-pick: which US/Canada weather event to cover next, with no AI.

Signal = how many different outlets wrote about it in the last 24 h (Google News RSS), boosted when the NWS has a matching
warning in force. A story already covered gets a follow-up ("Latest Updates") once enough NEW headlines appeared since the last
video, so a big storm gets several videos while it is hot, the way the channels that do well cover it.

    python -m stormdesk.autopick              print the ranked events (writes nothing)
    python -m stormdesk.autopick --write      write out/stormdesk/<slug>/event.json for the best one and print its path

State (what was covered, which headlines were seen): ~/Downloads/Storm Desk/_autopilot/state.json
"""

from __future__ import annotations

import json
import os
import math
import re
import sys
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

from . import news

REPO = Path(__file__).resolve().parent.parent
AUTO = Path.home() / "Downloads/Storm Desk/_autopilot"
STATE = AUTO / "state.json"

# ---- Settings you can change ----
MIN_OUTLETS = 8              # a story needs at least this many different outlets in 24 h
FOLLOWUP_MIN_NEW = 4         # new headlines since the last video before a follow-up
FOLLOWUP_GAP_H = 8           # hours between two videos of the same story (leaders: 7 h and 19 h median)
MAX_VIDEOS_PER_STORY_24H = 3
FOLLOWUP_BOOST = 1.25        # a story that already worked is worth more than a fresh small one

FAMILIES: Dict[str, dict] = {
    "blizzard": dict(weight=1.3, news='blizzard OR snowstorm OR "winter storm" OR whiteout OR "lake effect snow"',
                     nws=("Blizzard", "Winter Storm Warning", "Snow Squall", "Lake Effect Snow"),
                     words=["blizzard", "snow", "snowstorm", "whiteout", "snowdrift", "plow", "stranded", "crash", "pileup", "closed"],
                     title_word="BLIZZARD"),
    "tornado": dict(weight=1.5, news='tornado OR "tornado damage" OR "tornado warning"', nws=("Tornado",),
                    words=["tornado", "damage", "debris", "funnel", "destroyed", "storm"], title_word="TORNADO"),
    "flood": dict(weight=1.2, news='flooding OR "flash flood" OR floodwaters OR "water rescue"', nws=("Flash Flood", "Flood Warning", "Coastal Flood Warning"),
                  words=["flood", "flooding", "flooded", "water", "rescue", "underwater", "high water", "rain"], title_word="FLOODING"),
    "hurricane": dict(weight=1.6, news='hurricane OR "tropical storm" OR "storm surge"', nws=("Hurricane", "Tropical Storm", "Storm Surge"),
                      words=["hurricane", "storm surge", "wind", "damage", "flooding", "landfall"], title_word="HURRICANE"),
    "ice": dict(weight=1.2, news='"ice storm" OR "freezing rain" OR "black ice"', nws=("Ice Storm",),
                words=["ice", "icy", "freezing rain", "power lines", "outage", "crash"], title_word="ICE STORM"),
    "wildfire": dict(weight=1.3, news='wildfire OR "brush fire" OR "fire evacuations"', nws=("Fire Warning", "Extreme Fire"),
                     words=["fire", "wildfire", "flames", "smoke", "evacuation", "burned"], title_word="WILDFIRE"),
    "wind": dict(weight=0.9, news='"wind damage" OR "damaging winds" OR "high winds"', nws=("High Wind Warning", "Extreme Wind"),
                 words=["wind", "gust", "damage", "trees down", "power outage"], title_word="WINDSTORM"),
    "cold": dict(weight=0.8, news='"extreme cold" OR "wind chill" OR "arctic blast"', nws=("Extreme Cold",),
                 words=["cold", "frozen", "freeze", "wind chill", "ice"], title_word="ARCTIC BLAST"),
    "quake": dict(weight=1.3, news='earthquake magnitude', nws=(),
                  words=["earthquake", "quake", "shaking", "damage"], title_word="EARTHQUAKE"),
    # added 2026-12-25 from the reference channels: these topics get the most views per video
    "collapse": dict(weight=1.7, news='rockslide OR landslide OR mudslide OR sinkhole OR "road collapse" OR "tunnel collapse" OR "bridge collapse"',
                     nws=("Debris Flow",),
                     words=["rockslide", "landslide", "mudslide", "sinkhole", "collapse", "caves in", "gives way", "boulders", "slide"],
                     title_word="LANDSLIDE"),
    "coast": dict(weight=1.4, news='"king tide" OR "high surf" OR "sneaker waves" OR "coastal flooding" OR "record tide"',
                  nws=("High Surf Warning", "Coastal Flood Warning", "Beach Hazards"),
                  words=["tide", "surf", "waves", "coastal", "beach", "pier", "sea", "erosion"], title_word="HIGH SURF"),
    "travel": dict(weight=1.4, news='"interstate closed" OR pileup OR "ground stop" OR "stranded drivers" OR "highway closed"',
                   nws=(),
                   words=["interstate", "i-", "highway", "pileup", "stranded", "closed", "airport", "flights", "runway", "tunnel"],
                   title_word="INTERSTATE CLOSED"),
}

# Region weight from the reference channels' median views per video (2026-12-25, 617 videos):
# the desert Southwest and Pacific Northwest earn the most, the Northeast and outside the US the least.
REGION_WEIGHT = {**{s: 1.8 for s in ("AZ", "NV", "UT", "NM", "CO")}, **{s: 1.4 for s in ("WA", "OR", "ID")},
                 **{s: 1.3 for s in ("AR", "OK", "LA", "MS", "AL", "KY", "TN")},
                 **{s: 1.2 for s in ("IA", "MN", "WI", "MI", "IL", "OH", "IN", "KS", "NE", "MO", "ND", "SD", "NC", "SC", "GA", "VA", "WV")},
                 "FL": 1.1, "CA": 1.0, "TX": 0.8, "AK": 0.9, "HI": 0.9,
                 **{s: 0.6 for s in ("NY", "NJ", "PA", "MA", "CT", "RI", "VT", "NH", "ME", "MD", "DE")},
                 **{s: 0.5 for s in ("AB", "BC", "SK", "MB", "ON", "QC", "NS", "NB")}}
# Famous places: their videos that name one get about 3.5x the views of those that do not.
FAMOUS = ["grand canyon", "lake mead", "death valley", "sedona", "las vegas", "lake powell", "zion", "yosemite", "lake tahoe", "tahoe",
          "key west", "miami", "seattle", "san diego", "san francisco", "los angeles", "malibu", "big sur", "morro bay", "yellowstone",
          "great smoky", "gatlinburg", "chimney rock", "asheville", "outer banks", "new orleans", "phoenix", "palm springs",
          "mount rainier", "crater lake", "glacier national", "niagara", "route 66", "hoover dam", "colorado river", "national park"]
FAMOUS_BOOST = 1.6

STATES = {"AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado", "CT": "Connecticut",
          "DE": "Delaware", "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa",
          "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan",
          "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire",
          "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
          "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee",
          "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin",
          "WY": "Wyoming",
          # Canada (no NWS; news only). Calgary snow did well for the reference channel.
          "AB": "Alberta", "BC": "British Columbia", "SK": "Saskatchewan", "MB": "Manitoba", "ON": "Ontario", "QC": "Quebec",
          "NS": "Nova Scotia", "NB": "New Brunswick"}
# big cities named in headlines without their state
CITY_STATE = {"Houston": "TX", "Dallas": "TX", "Austin": "TX", "San Antonio": "TX", "Chicago": "IL", "Detroit": "MI", "Denver": "CO",
              "Minneapolis": "MN", "Des Moines": "IA", "Omaha": "NE", "Kansas City": "MO", "St. Louis": "MO", "Atlanta": "GA",
              "Miami": "FL", "Tampa": "FL", "Orlando": "FL", "Fort Lauderdale": "FL", "Phoenix": "AZ", "Las Vegas": "NV",
              "Los Angeles": "CA", "San Diego": "CA", "San Francisco": "CA", "Seattle": "WA", "Portland": "OR", "Boston": "MA",
              "Philadelphia": "PA", "Pittsburgh": "PA", "Buffalo": "NY", "Nashville": "TN", "Memphis": "TN", "New Orleans": "LA",
              "Oklahoma City": "OK", "Tulsa": "OK", "Salt Lake City": "UT", "Charlotte": "NC", "Wilmington": "NC", "Calgary": "AB",
              "Edmonton": "AB", "Toronto": "ON", "Vancouver": "BC", "Winnipeg": "MB", "Regina": "SK", "Saskatoon": "SK", "Montreal": "QC"}
STOP = set("""The A An And Or Of In On At To For With From By As After Before Over Under Into Amid During Near Up Out Off Is Are Was Were Be
Been Has Have Had Will Could Would May Might Can New More Most Some Many Live Latest Update Updates Watch Video Photos Here How What Why
When Where Who Map Maps Breaking Weather Storm Storms Snow Rain Flood Flooding Tornado Blizzard Winter Christmas Eve Day Night Morning
Monday Tuesday Wednesday Thursday Friday Saturday Sunday December January February March April NWS National Service County Counties City
State Officials Police Residents People Drivers Roads Road Highway Interstate Warning Watch Advisory Emergency Forecast Holiday Travel
Several Dozens Hundreds Thousands Its Their Our Your This That These Those Not No Yes AccuWeather FOX CBS NBC ABC CNN AP News Today
Power Outages Crash Crashes Closed Closure Record Inches Feet Miles""".split())
ROAD = re.compile(r"\b(?:I-\d{1,3}|Interstate \d{1,3}|(?:US|U\.S\.|Highway|Hwy|Route|SR|State Route) \d{1,4})\b")


_last_call = [0.0]


def feed(query: str, days: int = 1) -> List[news.Article]:
    """news.feed, spaced out (Google News answers 429 to quick bursts) with one slow retry."""
    import time
    for attempt in range(3):
        wait = 2.5 - (time.time() - _last_call[0])
        if wait > 0:
            time.sleep(wait)
        _last_call[0] = time.time()
        try:
            return news.feed(query, days)
        except Exception as e:  # noqa: BLE001
            if "429" not in str(e) or attempt == 2:
                raise
            time.sleep(20 * (attempt + 1))
    return []


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _load_state() -> dict:
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {"stories": {}}


def _save_state(st: dict) -> None:
    AUTO.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=1))
    tmp.replace(STATE)


def _norm_title(t: str) -> str:
    return re.sub(r"\W+", " ", t.lower()).strip()[:60]


def states_in(text: str) -> List[str]:
    found = []
    for ab, name in STATES.items():
        if re.search(rf"\b{re.escape(name)}\b", text):
            found.append(ab)
    for city, ab in CITY_STATE.items():
        if re.search(rf"\b{re.escape(city)}\b", text) and ab not in found:
            found.append(ab)
    # "Wilmington, N.C." / ", NC" style
    for ab in re.findall(r",\s*([A-Z]{2})\b", text):
        if ab in STATES and ab not in found:
            found.append(ab)
    return found


# ---------------------------------------------------------------- NWS (boost only)

def nws_alerts(contact: str) -> List[dict]:
    if not contact:
        return []
    req = urllib.request.Request("https://api.weather.gov/alerts/active?status=actual",
                                 headers={"User-Agent": f"VideoGenerator StormDesk ({contact})", "Accept": "application/geo+json"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return [f["properties"] for f in json.load(r).get("features", [])]
    except Exception:  # noqa: BLE001 - no alerts is a weaker pick, not a stop
        return []


def alert_index(alerts: List[dict]) -> Dict[tuple, dict]:
    """(family, state) -> {n, events, counties, cities, until}"""
    idx: Dict[tuple, dict] = defaultdict(lambda: {"n": 0, "events": Counter(), "counties": Counter(), "cities": Counter(), "until": ""})
    for p in alerts:
        ev = p.get("event", "")
        fam = next((f for f, d in FAMILIES.items() if any(ev.startswith(k) or k in ev for k in d["nws"])), None)
        if not fam:
            continue
        sts = sorted({u[:2] for u in (p.get("geocode") or {}).get("UGC", []) if u[:2] in STATES})
        desc = (p.get("description") or "")
        cities = re.findall(r"(?:including the cities of|Locations impacted include|cities of)\s*\.{0,3}\s*([^\n*]+(?:\n[^\n*]+)?)", desc, re.I)
        names = [c.strip(" .\n") for chunk in cities for c in re.split(r",|\band\b|\n", chunk) if 2 < len(c.strip(" .\n")) < 30]
        for s in sts:
            d = idx[(fam, s)]
            d["n"] += 1
            d["events"][ev] += 1
            for a in (p.get("areaDesc") or "").split(";"):
                a = re.sub(r"^(Coastal|Inland|Northern|Southern|Eastern|Western|Central|Northeast|Northwest|Southeast|Southwest|Upper|Lower)\s+", "", a.strip())
                if a:
                    d["counties"][a] += 1
            for c in names:
                d["cities"][c] += 1
            d["until"] = max(d["until"], p.get("ends") or p.get("expires") or "")
    return idx


# ---------------------------------------------------------------- news (the main signal)

# ---------------------------------------------------------------- what the leading channels are covering right now

RIVALS = {"WeatherUSUpdates": "UCotNGZefYIcJuaszSKeVsrA", "GlobalStormDeskNews": "UCc26uLaFgKP2HtbHglBm8og",
          "AmericanWeatherSystem": "UClV6fKPzI4wUrp-XTNrR-FQ"}
RIVAL_BOOST = 1.0          # was 1.5: chasing what rivals already posted made us 12th-16th on every story (Dec 28 check)


def _yt_key() -> str:
    k = os.environ.get("YOUTUBE_API_KEY", "")
    for env in (Path.home() / "Downloads/research/.env", Path(__file__).resolve().parents[1] / ".env"):
        if not k and env.exists():
            for line in env.read_text().splitlines():
                if line.startswith("YOUTUBE_API_KEY="):
                    k = line.split("=", 1)[1].strip().strip('"')
    return k


def rival_titles(hours: int = 48, log=print) -> List[str]:
    """Titles the competitor channels uploaded recently (3 API units in all, free key)."""
    key = _yt_key()
    if not key:
        return []
    import urllib.parse
    import urllib.request
    cutoff = _now() - timedelta(hours=hours)
    out = []
    for name, cid in RIVALS.items():
        q = urllib.parse.urlencode({"part": "snippet", "playlistId": "UU" + cid[2:], "maxResults": 15, "key": key})
        try:
            with urllib.request.urlopen(f"https://www.googleapis.com/youtube/v3/playlistItems?{q}", timeout=20) as r:
                items = json.load(r).get("items", [])
        except Exception as e:  # noqa: BLE001
            log(f"rivals: {name} failed ({e})")
            continue
        for it in items:
            sn = it["snippet"]
            when = datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00"))
            if when >= cutoff:
                out.append(sn["title"])
    log(f"rivals: {len(out)} competitor videos in the last {hours} h")
    return out


# "Miami Hurricanes" football, a match at Hurricane (Utah) and an airport security scare are not weather
NOT_WEATHER = re.compile(r"\b(vs\.?|football|basketball|baseball|volleyball|soccer|wrestling|hockey|softball|playoffs?|quarterback|touchdown|"
                         r"kickoff|recruit(s|ing)?|coach|picks|odds|box score|how to watch|bowl game|ncaa|nfl|nba|nhl|acc|hurricanes|"
                         r"(security|bomb|potential|credible) threat (involving|prompts|against|to flight|on (a )?(flight|plane))|bomb threat|security threat|tsa|hijack\w*)\b", re.I)


def candidates(contact: str = "", log=print) -> List[dict]:
    rivals = [t.lower() for t in rival_titles(log=log)]
    alerts = alert_index(nws_alerts(contact))
    log(f"nws: {sum(v['n'] for v in alerts.values())} matching alerts in {len(alerts)} family/state groups")
    groups: Dict[tuple, List[news.Article]] = defaultdict(list)
    for fam, d in FAMILIES.items():
        try:
            items = feed(d["news"], days=1)
        except Exception as e:  # noqa: BLE001
            log(f"news: {fam} feed failed ({e})")
            continue
        for a in items:
            if not news.us_outlet(a) or news.is_social(a) or not news.english_title(a.title) or NOT_WEATHER.search(a.title):
                continue
            for s in states_in(a.title)[:2]:
                groups[(fam, s)].append(a)
    # a strong NWS group the generic feed missed still gets a look
    for k, v in alerts.items():
        if v["n"] >= 3 and k not in groups:
            groups[k] = []
    out = []
    for (fam, st), arts in groups.items():
        if len(arts) < 3 and alerts.get((fam, st), {}).get("n", 0) < 3:
            continue
        # a focused query for this state measures the story better than the generic feed
        word = FAMILIES[fam]["news"].split(" OR ")[0].strip('"')
        try:
            more = feed(f'"{STATES[st]}" {word}', days=1)
        except Exception:  # noqa: BLE001
            more = []
        seen, merged = set(), []
        for a in arts + more:
            k = (a.outlet.lower(), _norm_title(a.title)[:40])
            if k in seen or not news.us_outlet(a) or news.is_social(a) or not news.english_title(a.title) or NOT_WEATHER.search(a.title):
                continue
            if STATES[st].lower() not in a.title.lower() and st not in states_in(a.title):
                continue
            if not any(w in a.title.lower() for w in FAMILIES[fam]["words"] + [word.lower()]):
                continue
            seen.add(k)
            merged.append(a)
        outlets = {a.outlet.lower() for a in merged}
        al = alerts.get((fam, st))
        boost = 1.0 + (0.5 if al and al["n"] >= 1 else 0) + (0.5 if al and al["n"] >= 8 else 0)
        text = " ".join(a.title.lower() for a in merged)
        famous = sorted({f for f in FAMOUS if f in text}, key=lambda f: -text.count(f))
        rival = [t for t in rivals if STATES[st].lower() in t or any(f in t for f in famous)]
        score = FAMILIES[fam]["weight"] * len(outlets) * boost * REGION_WEIGHT.get(st, 1.0) * (FAMOUS_BOOST if famous else 1.0)
        score *= RIVAL_BOOST if rival else 1.0
        out.append({"family": fam, "state": st, "articles": merged, "outlets": len(outlets), "alerts": al, "score": round(score, 1),
                    "famous": famous[:2], "rival": rival[:2]})
    out.sort(key=lambda c: -c["score"])
    return out


# ---------------------------------------------------------------- places, queries, event.json

AP_STATE = {"AL": "Ala.", "AZ": "Ariz.", "AR": "Ark.", "CA": "Calif.", "CO": "Colo.", "CT": "Conn.", "DE": "Del.", "FL": "Fla.",
            "GA": "Ga.", "IL": "Ill.", "IN": "Ind.", "KS": "Kan.", "KY": "Ky.", "LA": "La.", "MD": "Md.", "MA": "Mass.", "MI": "Mich.",
            "MN": "Minn.", "MS": "Miss.", "MO": "Mo.", "MT": "Mont.", "NE": "Neb.", "NV": "Nev.", "NH": "N.H.", "NJ": "N.J.",
            "NM": "N.M.", "NY": "N.Y.", "NC": "N.C.", "ND": "N.D.", "OK": "Okla.", "OR": "Ore.", "PA": "Pa.", "RI": "R.I.",
            "SC": "S.C.", "SD": "S.D.", "TN": "Tenn.", "VT": "Vt.", "VA": "Va.", "WA": "Wash.", "WV": "W.Va.", "WI": "Wis.", "WY": "Wyo."}
NOT_PLACE = STOP | set("Governor Gov Mayor Sheriff Red Cross Dam Failure Partial Extensive Impacted Flooded Floodwater Floodwaters Flash "
                       "Urged Evacuate Evacuations Declares Closes Closures Forces Deluge Threatens Year Old Rainfall Fall Rescue "
                       "Rescues Homes Families Crews Volunteers Shelter Damage Water Rain North South East West Central Northern Southern Eastern "
                       "Western Northeast Northwest Southeast Southwest Upstate Downstate Coastal Across Statewide Parts Areas Region Much".split())


def _counties(state_name: str) -> Dict[str, str]:
    """county name -> its own spelling, for one state (map_scene/data/us_counties.json.gz)."""
    import gzip
    try:
        data = json.load(gzip.open(REPO / "map_scene" / "data" / "us_counties.json.gz"))
    except (OSError, ValueError):
        return {}
    return {f["n"].lower(): f["n"] for f in data.get("features", []) if f.get("state") == state_name}


def places_from(c: dict) -> List[str]:
    """Real place names only: counties of the state, names right before the state ("Douglas, Ga."), names after "in" seen in 2+
    headlines, big known cities, and the cities / counties the NWS alerts list. Title Case headlines make every word look like a
    name, so a capital letter alone proves nothing."""
    st = c["state"]
    name = STATES[st]
    counties = _counties(name)
    titles = [a.title for a in c["articles"]]
    cnt: Counter = Counter()
    after_in: Counter = Counter()
    state_pat = "|".join(re.escape(x) for x in {name, AP_STATE.get(st, name), st})
    W = r"[A-Z][a-z]+(?:[ -][A-Z][a-z]+){0,2}"
    for t in titles:
        for m, cty in re.findall(rf"\b({W})( County)?,? (?:{state_pat})(?![a-z])", t):
            m = " ".join(w for w in m.split() if w not in NOT_PLACE or w in ("County", "Parish"))
            if m and m != name:
                cnt[m + cty] += 2
        for m in re.findall(rf"\b({W}) (?:County|Parish)\b", t):
            if m.lower() in counties:
                cnt[counties[m.lower()] + " County"] += 2
        for m in re.findall(rf"\b(?:in|near|across|around|outside) ({W})\b", t):
            if m.split()[0] not in NOT_PLACE and m not in STATES.values():
                after_in[m] += 1
        for word in re.findall(rf"\b{W}\b", t):
            if word.lower() in counties and word.split()[0] not in NOT_PLACE:
                cnt[counties[word.lower()]] += 1          # "Douglas" may be the town, not the county: keep the bare name
        for city, ab in CITY_STATE.items():
            if ab == st and city in t:
                cnt[city] += 3
        for r in ROAD.findall(t):
            cnt[r] += 1
    for m, n in after_in.items():
        if n >= 2 or m.lower() in counties:
            cnt[m] += n
    al = c.get("alerts") or {}
    for city, n in (al.get("cities") or Counter()).most_common(15):
        cnt[city.title() if city.isupper() else city] += 1
    for county, n in (al.get("counties") or Counter()).most_common(20):
        if county.lower() in counties:
            cnt[counties[county.lower()] + " County"] += 0.5
    return [p for p, n in cnt.most_common(40) if p not in STATES.values()]


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:40]


def story_key(c: dict) -> str:
    return f"{c['family']}:{c['state']}"


def decide(cands: List[dict], st: dict, log=print) -> Optional[dict]:
    ok = decide_all(cands, st, log)
    return ok[0] if ok else None


def decide_all(cands: List[dict], st: dict, log=print) -> List[dict]:
    """Every story that may be made now, best first."""
    now = _now()
    ok: List[dict] = []
    for c in cands:
        # the leaders also post smaller stories when a famous place is in them or a rival already covered it
        if c["outlets"] < (4 if (c.get("famous") or c.get("rival")) else MIN_OUTLETS):
            continue
        key = story_key(c)
        tried = (st.get("tried") or {}).get(key)
        if tried and now - datetime.fromisoformat(tried) < timedelta(hours=3):
            log(f"skip {key}: tried {(now - datetime.fromisoformat(tried)).seconds // 60} min ago and it failed")
            continue
        s = st["stories"].get(key)
        titles = {_norm_title(a.title) for a in c["articles"]}
        c["new_titles"] = titles
        if s:
            last = datetime.fromisoformat(s["videos"][-1]["at"])
            recent = [v for v in s["videos"] if now - datetime.fromisoformat(v["at"]) < timedelta(hours=24)]
            new = titles - set(s.get("seen_titles", []))
            if now - last < timedelta(hours=FOLLOWUP_GAP_H):
                log(f"skip {key}: last video {(now - last).seconds // 60} min ago")
                continue
            if len(recent) >= MAX_VIDEOS_PER_STORY_24H:
                log(f"skip {key}: {len(recent)} videos in 24 h already")
                continue
            if len(new) < FOLLOWUP_MIN_NEW:
                log(f"skip {key}: only {len(new)} new headlines since the last video")
                continue
            c["followup"] = len(s["videos"]) + 1
            # the leaders repeat a story while it is still moving: still in their uploads = still worth an update
            c["score"] = round(c["score"] * FOLLOWUP_BOOST * (1.3 if c.get("rival") else 0.8), 1)
        ok.append(c)
    ok.sort(key=lambda c: -c["score"])
    ok = ok[:CROWD_CHECK_TOP]
    # be early, not 12th: rescore the top few by how fresh the news is and how crowded YouTube already is
    for c in ok[:CROWD_CHECK_TOP]:
        fresh = freshness(c)
        n, big = yt_crowd(c, log)
        mult = (0.6 + 0.8 * fresh) * crowd_mult(n, big)
        c["fresh"], c["yt_videos"], c["yt_big"] = round(fresh, 2), n, big
        c["score"] = round(c["score"] * mult, 1)
        log(f"  early-check {story_key(c)} [{c.get('crowd_place')}]: {int(fresh * 100)}% of headlines < {FRESH_H} h old, "
            f"{n} YouTube videos in 24 h ({big} over 5K views) -> x{mult:.2f}")
    ok.sort(key=lambda c: -c["score"])
    # quiet stories first; the crowded ones stay behind them as a fallback, so a big-storm day never ends with no video
    quiet = [c for c in ok if c.get("yt_videos", 0) < CROWD_SKIP]
    return quiet + [c for c in ok if c.get("yt_videos", 0) >= CROWD_SKIP]


CROWD_CHECK_TOP = 8      # stories checked on YouTube each run (101 quota units each, free key has 10,000/day)
FRESH_H = 6              # a headline this new counts as fresh
CROWD_SKIP = 20          # 20+ YouTube videos on it already: used only when no quiet story has footage


def freshness(c: dict) -> float:
    """Share of the story's headlines published in the last FRESH_H hours (0..1)."""
    now, n, fresh = _now(), 0, 0
    for a in c["articles"]:
        try:
            when = datetime.fromisoformat(a.published.replace("Z", "+00:00"))
        except Exception:  # noqa: BLE001
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        n += 1
        fresh += (now - when) < timedelta(hours=FRESH_H)
    return fresh / n if n else 0.5


def crowd_mult(n: int, big: int) -> float:
    m = 1.5 if n <= 3 else 1.0 if n <= 8 else 0.6 if n <= 14 else 0.3
    return m * (0.7 if big >= 2 else 1.0)          # local TV / big channels already own the search results


def yt_crowd(c: dict, log=print) -> tuple:
    """How many YouTube videos about this story went up in the last 24 h, and how many already passed 5K views."""
    key = _yt_key()
    if not key:
        return 0, 0
    import urllib.parse
    import urllib.request
    towns = [x for x in places_from(c) if not ROAD.fullmatch(x)]
    place = (c.get("famous") or towns or [STATES[c["state"]]])[0]
    c["crowd_place"] = place
    q = f'{place} {FAMILIES[c["family"]].get("title_word", c["family"]).lower()}'
    after = (_now() - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        u = "https://www.googleapis.com/youtube/v3/search?" + urllib.parse.urlencode(
            {"part": "id", "type": "video", "maxResults": 50, "q": q, "publishedAfter": after, "regionCode": "US", "key": key})
        with urllib.request.urlopen(u, timeout=20) as r:
            ids = [i["id"]["videoId"] for i in json.load(r).get("items", [])]
        if not ids:
            return 0, 0
        u = f"https://www.googleapis.com/youtube/v3/videos?part=statistics&id={','.join(ids)}&key={key}"
        with urllib.request.urlopen(u, timeout=20) as r:
            views = [int(v["statistics"].get("viewCount", 0)) for v in json.load(r).get("items", [])]
        return len(ids), sum(v > 5000 for v in views)
    except Exception as e:  # noqa: BLE001
        log(f"  early-check '{q}' failed ({e})")
        return 0, 0


def event_json(c: dict) -> dict:
    fam, st = c["family"], c["state"]
    d = FAMILIES[fam]
    today = _now().date()
    places = places_from(c)
    main_place = next((p for p in places if not ROAD.fullmatch(p) and "County" not in p), next((p for p in places if "County" in p), STATES[st]))
    arts = sorted(c["articles"], key=lambda a: a.published, reverse=True)
    word = {"flood": "flooding", "ice": "ice storm", "wind": "wind damage", "collapse": "landslide", "coast": "high surf",
            "travel": "interstate closed"}.get(fam, d["words"][0])
    queries = [f"{main_place} {word}", f"{STATES[st]} {word}"]
    for p in places[1:6]:
        queries.append(f"{p} {word}")
    seen_q, qs = set(), []
    for q in queries:
        if q.lower() not in seen_q:
            seen_q.add(q.lower())
            qs.append(q)
    base = f"{st.lower()}_{fam}_{today:%m%d}"
    slug = base + (f"_u{c['followup']}" if c.get("followup") else "")
    return {
        "slug": slug,
        "headline": arts[0].title if arts else f"{STATES[st]} {fam}",
        "event_date": (today - timedelta(days=1)).isoformat(),
        "days": 2,
        "state": STATES[st],
        "place": main_place,
        "must": list(dict.fromkeys(places + [STATES[st]]))[:40],
        "queries": qs[:8],
        "footage_words": d["words"],
        "local_pages": list(dict.fromkeys(a.outlet for a in arts))[:10],
        "auto": {"family": fam, "state_code": st, "score": c["score"], "outlets": c["outlets"], "followup": c.get("followup", 0),
                 "title_word": d["title_word"], "famous": c.get("famous", []), "rival": c.get("rival", []), "picked_at": _now().isoformat(timespec="seconds"),
                 "alerts": dict((c.get("alerts") or {}).get("events") or {}),
                 "headlines": [f"{a.title} — {a.outlet}" for a in arts[:25]]},
    }


def record(event: dict, titles: set) -> None:
    """Mark a story as covered (call after the video is made)."""
    st = _load_state()
    key = f"{event['auto']['family']}:{event['auto']['state_code']}"
    s = st["stories"].setdefault(key, {"videos": [], "seen_titles": []})
    s["videos"].append({"at": _now().isoformat(timespec="seconds"), "slug": event["slug"]})
    s["seen_titles"] = sorted(set(s["seen_titles"]) | set(titles))[-400:]
    _save_state(st)


def mark_tried(event: dict) -> None:
    """A run for this story failed (no footage, render error): leave it alone for 3 hours."""
    st = _load_state()
    st.setdefault("tried", {})[f"{event['auto']['family']}:{event['auto']['state_code']}"] = _now().isoformat(timespec="seconds")
    _save_state(st)


def contact_from_settings() -> str:
    try:
        return str(json.loads((REPO / "settings.json").read_text()).get("weather_nws_contact") or "")
    except (OSError, ValueError):
        return ""


def pick(write: bool = False, log=print) -> Optional[Path]:
    cands = candidates(contact_from_settings(), log=log)
    for c in cands[:10]:
        log(f"  {c['score']:>6}  {c['family']:<9} {c['state']}  outlets={c['outlets']:<3} alerts={(c['alerts'] or {}).get('n', 0)} famous={','.join(c.get('famous') or []) or '-'} rival={'yes' if c.get('rival') else '-'}"
            f"  e.g. {c['articles'][0].title[:70] if c['articles'] else '-'}")
    best = decide(cands, _load_state(), log=log)
    if not best:
        log(f"nothing to make: no story with {MIN_OUTLETS}+ outlets that is new or has enough new headlines")
        return None
    ev = event_json(best)
    log(f"pick: {ev['slug']}  ({best['family']} {best['state']}, score {best['score']}{', follow-up ' + str(best['followup']) if best.get('followup') else ''})")
    if not write:
        return None
    out = REPO / "out" / "stormdesk" / ev["slug"]
    out.mkdir(parents=True, exist_ok=True)
    (out / "event.json").write_text(json.dumps(ev, indent=1))
    (out / "_titles.json").write_text(json.dumps(sorted(best["new_titles"])))
    return out / "event.json"


def pick_many(k: int = 3, log=print) -> List[Path]:
    """The k best stories that may be made now, each with its event.json written (for hunting them side by side)."""
    cands = candidates(contact_from_settings(), log=log)
    for c in cands[:10]:
        log(f"  {c['score']:>6}  {c['family']:<9} {c['state']}  outlets={c['outlets']:<3} famous={','.join(c.get('famous') or []) or '-'} "
            f"rival={'yes' if c.get('rival') else '-'}  e.g. {c['articles'][0].title[:60] if c['articles'] else '-'}")
    out = []
    for c in decide_all(cands, _load_state(), log=log)[:k]:
        ev = event_json(c)
        d = REPO / "out" / "stormdesk" / ev["slug"]
        d.mkdir(parents=True, exist_ok=True)
        (d / "event.json").write_text(json.dumps(ev, indent=1))
        (d / "_titles.json").write_text(json.dumps(sorted(c["new_titles"])))
        log(f"pick: {ev['slug']}  ({c['family']} {c['state']}, score {c['score']}{', follow-up ' + str(c['followup']) if c.get('followup') else ''})")
        out.append(d / "event.json")
    if not out:
        log(f"nothing to make: no story with enough outlets that is new or has enough new headlines")
    return out


if __name__ == "__main__":
    p = pick(write="--write" in sys.argv)
    if p:
        print(p)
