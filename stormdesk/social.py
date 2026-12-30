"""Eyewitness clips from social posts (Facebook reels, TikTok, Instagram, X): the footage Global Storm Desk is built on.

Search engines block scripted searches of these sites, so the post links are collected in the owner's own Chrome
(Claude in Chrome: Facebook video search "<place> flooding" etc.) or pasted by the owner, one per line, into
<out>/social_links.txt. Event fields "social" (list of links) work too.

Here every link is read for its details (no download), kept only if it was posted in the event days, is short, not
live, and names the event (or at least the kind of event), then the most-watched ones are downloaded.
"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List

LINKS = "social_links.txt"
MAX_S = 240                       # a post longer than 4 minutes is a show or a livestream
SITE = {"Facebook": "Facebook", "TikTok": "TikTok", "Instagram": "Instagram", "Twitter": "X", "FacebookReel": "Facebook"}


def read_links(out: Path, ev: Dict) -> List[str]:
    got = list(ev.get("social") or [])
    f = out / LINKS
    if f.exists():
        got += [x.strip() for x in f.read_text().splitlines() if x.strip() and not x.startswith("#")]
    seen, keep = set(), []
    for u in got:
        if re.fullmatch(r"\d{9,20}", u):
            u = f"https://www.facebook.com/reel/{u}"          # bare Facebook video id
        if u not in seen:
            seen.add(u)
            keep.append(u)
    return keep


def views(info: dict) -> int:
    if info.get("view_count"):
        return int(info["view_count"])
    mm = re.match(r"\s*([\d.,]+)\s*([KkMm]?)\s+views", info.get("title") or "")
    if not mm:
        return 0
    n = float(mm.group(1).replace(",", ""))
    return int(n * {"k": 1e3, "m": 1e6}.get(mm.group(2).lower(), 1))


def clean_title(t: str) -> str:
    """'56K views · 489 reactions | Wilmington's Greenfield Lake ...' -> 'Wilmington's Greenfield Lake ...'"""
    return re.sub(r"^\s*[\d.,]+[KkMm]?\s+views(\s*·\s*[\d.,]+[KkMm]?\s+reactions)?\s*\|\s*", "", t or "").strip()


def credit(info: dict) -> str:
    who = info.get("uploader") or info.get("channel") or info.get("uploader_id") or ""
    site = SITE.get(info.get("extractor_key", ""), info.get("extractor_key", "") or "social")
    if site in ("TikTok", "Instagram", "X") and who and not who.startswith("@") and " " not in who:
        who = "@" + who
    return f"{who} / {site}" if who else site


def _probe(url: str) -> dict:
    import yt_dlp
    try:
        with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "skip_download": True, "noplaylist": True,
                               "socket_timeout": 25}) as y:
            info = y.extract_info(url, download=False) or {}
        info.pop("formats", None)
        info.pop("thumbnails", None)
        info["_url"] = url
        return info
    except Exception as exc:  # noqa: BLE001
        return {"_url": url, "_error": str(exc)[:120]}


def pick(urls: List[str], ev: Dict, notes: List[str], in_window, names_event, keep: int = 24) -> List[dict]:
    """Post details for every link, in parallel; the event's own posts, most-watched first."""
    with ThreadPoolExecutor(6) as ex:
        infos = list(ex.map(_probe, urls))
    # a post must name a place of the event (a flood word alone let in Georgia, Virginia and Connecticut floods of the same day),
    # unless it comes from a page of the event's own area (ev["local_pages"], e.g. the Wilmington TV station)
    words = list(ev["must"])
    local = [x.lower() for x in ev.get("local_pages") or []]
    good, why = [], {"unreadable": 0, "old": 0, "long/live": 0, "off-topic": 0, "repost": 0}
    seen_ids = set()
    for i in infos:
        if i.get("_error"):
            why["unreadable"] += 1
            continue
        if not in_window(i.get("upload_date", ""), ev):
            why["old"] += 1
            continue
        if i.get("is_live") or i.get("was_live") or float(i.get("duration") or 0) > MAX_S:
            why["long/live"] += 1
            continue
        said = " ".join(str(i.get(k) or "") for k in ("title", "description"))
        who = str(i.get("uploader") or i.get("channel") or "").lower()
        if not names_event(said, words) and not any(x in who for x in local):
            why["off-topic"] += 1
            continue
        if i.get("id") in seen_ids:
            why["repost"] += 1
            continue
        seen_ids.add(i.get("id"))
        good.append(i)
    good.sort(key=lambda i: -views(i))
    notes.append(f"social posts: {len(urls)} links, {len(good)} from the event days naming it "
                 f"(dropped: {', '.join(f'{v} {k}' for k, v in why.items() if v)})")
    return good[:keep]


def fetch(infos: List[dict], dest_dir: Path, notes: List[str]) -> List[tuple]:
    """(path, info) for each post whose video downloads."""
    import yt_dlp
    dest_dir.mkdir(parents=True, exist_ok=True)

    def one(i):
        have = [p for p in dest_dir.glob(f"{i['id']}.*") if p.suffix in (".mp4", ".mkv", ".webm", ".mov")]
        if have:
            return max(have, key=lambda p: p.stat().st_size), i
        opts = {"outtmpl": str(dest_dir / "%(id)s.%(ext)s"), "format": "bv*[height<=1920]+ba/b",
                "merge_output_format": "mp4", "quiet": True, "no_warnings": True, "noprogress": True, "noplaylist": True,
                "socket_timeout": 30, "retries": 3}
        _ck = Path.home() / "Downloads/Storm Desk/_autopilot" / "yt_cookies.txt"
        if _ck.exists() and ("youtube.com" in i["_url"] or "youtu.be" in i["_url"]):
            opts["cookiefile"] = str(_ck)
        try:
            with yt_dlp.YoutubeDL(opts) as y:
                y.download([i["_url"]])
        except Exception as exc:  # noqa: BLE001
            notes.append(f"social download failed {i['_url']}: {str(exc)[:80]}")
            return None
        have = [p for p in dest_dir.glob(f"{i['id']}.*") if p.suffix in (".mp4", ".mkv", ".webm", ".mov")]
        return (max(have, key=lambda p: p.stat().st_size), i) if have else None

    with ThreadPoolExecutor(4) as ex:
        return [r for r in ex.map(one, infos) if r]
