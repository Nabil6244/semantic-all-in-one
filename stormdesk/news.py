"""Articles about an event from the Google News RSS feed (a public feed: no scraping of search pages)."""

from __future__ import annotations

import html
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from email.utils import parsedate_to_datetime
from typing import List

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


@dataclass
class Article:
    title: str
    outlet: str
    outlet_url: str
    link: str          # news.google.com redirect link
    published: str     # ISO time

    def as_dict(self):
        return asdict(self)


def feed(query: str, days: int = 4) -> List[Article]:
    q = urllib.parse.quote_plus(f"{query} when:{days}d")
    url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        root = ET.fromstring(r.read())
    out = []
    for it in root.iter("item"):
        src = it.find("source")
        outlet = (src.text or "").strip() if src is not None else ""
        title = html.unescape(it.findtext("title") or "")
        if outlet and title.endswith(" - " + outlet):
            title = title[: -len(outlet) - 3]
        try:
            pub = parsedate_to_datetime(it.findtext("pubDate") or "").isoformat()
        except (TypeError, ValueError):
            pub = ""
        out.append(Article(title.strip(), outlet, src.get("url", "") if src is not None else "", it.findtext("link") or "", pub))
    return out


SOCIAL = {"x", "twitter", "facebook", "tiktok", "instagram", "youtube", "reddit"}
JUNK_OUTLET = re.compile(r"nacionale|newsbreak|hoodline|cedar news|thetravel|msn|yahoo|ground news|bsinews|beritajejaring|cwibc|peradaban|demokratis|limapagi", re.I)


def is_social(a: "Article") -> bool:
    return a.outlet.strip().lower() in SOCIAL


def us_outlet(a: "Article") -> bool:
    """Real US news (or a social post): no foreign re-post / aggregator sites."""
    if is_social(a):
        return True
    if JUNK_OUTLET.search(a.outlet + " " + a.outlet_url):
        return False
    host = urllib.parse.urlparse(a.outlet_url).netloc.lower()
    return not host or host.endswith((".com", ".org", ".net", ".gov", ".us", ".tv", ".news", ".edu"))


def gather(queries: List[str], days: int = 4, limit: int = 30) -> List[Article]:
    """Several queries, merged, duplicates (same outlet + same headline start) removed, newest first."""
    seen, out = set(), []
    for q in queries:
        try:
            items = feed(q, days)
        except Exception:  # noqa: BLE001 - one failed query is a note, not a stop
            continue
        for a in items:
            k = (a.outlet.lower(), re.sub(r"\W+", " ", a.title.lower())[:40])
            if k not in seen and us_outlet(a):
                seen.add(k)
                out.append(a)
    out.sort(key=lambda a: a.published, reverse=True)
    return out[:limit]


EN = set("the and of to in a is that for on with was as at by from it are be this have has were after said".split())


def english(text: str) -> bool:
    """Mostly English text (a Spanish edition of a station's story is skipped)."""
    w = re.findall(r"[a-z']+", text.lower())
    return len(w) < 20 or sum(1 for x in w if x in EN) / len(w) > 0.12


ES = set("de la el en por que los las una unas varias del al con para tras se su sus obligan inundaciones lluvias".split())


def english_title(title: str) -> bool:
    w = re.findall(r"[a-záéíóúñ']+", title.lower())
    return sum(1 for x in w if x in ES) < 2
