#!/usr/bin/env python3
"""Find NEW channels in a niche that took off within their first few videos.

    python3 agent_kit/breakout_finder.py "internal affairs interview" "cop interrogation" --must "internal affairs,interrogation"

How: YouTube's public search lists (this month by views, this month, this year) give the channels; each channel's own
public video list gives its age, number of uploads and views. The best titles found are searched again, which is how
the copies of a winning format turn up. Nothing is downloaded and no login is used.

Labels
  REPEATING  3+ hits and at least 3 in 10 videos hit: the format works, not one lucky video
  RISING     2 hits
  ONE HIT    1 hit so far: watch it, do not copy it yet
EARLY is added when one of its first 3 uploads was a hit.
A hit = `--hit` views (100,000; YouTube rounds, so 95,000 counts). New = first upload within `--days` (90) and at most `--max-videos` (60) uploads.
Upload dates in public lists are rounded by YouTube ("3 weeks ago"), so ages are approximate.
Each run is kept, so the next run of the same niche shows what every channel gained since.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, List, Optional

HISTORY = Path.home() / ".videogen" / "research" / "breakouts"
FILTERS = {"month by views": "CAMSBAgEEAE%3D", "month": "EgQIBBAB", "year by views": "CAMSBAgFEAE%3D"}
ORDER = {"REPEATING": 0, "RISING": 1, "ONE HIT": 2}
DAY = 86400
# words every title in this kind of niche shares: they say nothing about WHICH case a video is about
STOCK = set("a an and are as at be by for from has have he her him his how i in into is it its my no not of off on or she so that the their them then they this to was were "
            "what when who why with after before about already idea know knows thinks thought gets get got full part video videos footage tape tapes camera cam bodycam dashcam "
            "cop cops police officer officers deputy deputies sheriff sheriffs trooper sergeant lieutenant captain detective detectives chief internal affairs ia interrogation "
            "interview investigation arrest arrests arrested arresting big huge mistake caught lying watch watched watching plays played asks asked says said".split())


class Blocked(RuntimeError):
    """YouTube asked for a sign-in or bot check. We stop; we never work around it."""


def _list(url: str, n: int) -> dict:
    import yt_dlp
    opts = {"quiet": True, "no_warnings": True, "extract_flat": True, "skip_download": True, "playlistend": n, "socket_timeout": 12,
            "retries": 1, "extractor_retries": 1, "extractor_args": {"youtubetab": {"approximate_date": [""]}}, "logger": _Quiet()}
    try:
        with yt_dlp.YoutubeDL(opts) as y:
            return y.extract_info(url, download=False) or {}
    except yt_dlp.utils.DownloadError as e:
        if re.search(r"not a bot|sign in to confirm|HTTP Error 429", str(e), re.I):
            raise Blocked("YouTube asked for a sign-in check. Wait an hour and run it again.") from e
        return {}


class _Quiet:
    def debug(self, m): pass
    info = warning = error = debug


def search_url(q: str, sp: str) -> str:
    return f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(q)}&sp={sp}"


def terms(must: str | list, queries: list) -> list:
    """Words or phrases that make a title on-topic. Without `must`: the queries themselves."""
    got = must if isinstance(must, list) else re.split(r"[,;\n]", must or "")
    return [t.strip().lower() for t in (got if any(str(t).strip() for t in got) else queries) if t.strip()]


def on_topic(title: str, want: list) -> bool:
    """A phrase counts when all its words are in the title, in any order ('internal affairs' also matches 'IA')."""
    t = set(re.findall(r"[a-z0-9]+", title.lower()))
    if "ia" in t:
        t |= {"internal", "affairs"}
    return any(set(re.findall(r"[a-z0-9]+", w)) <= t for w in want)


def judge(ch: dict, want: list, now: float, hit: int = 100_000, days: int = 90, max_videos: int = 60, min_minutes: float = 3) -> Optional[dict]:
    """One channel's public video list (newest first) -> its row, or None when it is not a new, on-topic channel with a hit."""
    vids = [v for v in ch.get("entries") or [] if v and v.get("view_count") is not None and (v.get("duration") or 0) >= min_minutes * 60]
    if not vids or len(ch.get("entries") or []) > max_videos:
        return None
    dates = [v["timestamp"] for v in vids if v.get("timestamp")]
    if not dates or (now - min(dates)) / DAY > days:
        return None
    match = sum(on_topic(v.get("title") or "", want) for v in vids) / len(vids)
    if match < 0.3:
        return None
    first = list(reversed(vids))
    hits = [i for i, v in enumerate(first, 1) if v["view_count"] >= hit * 0.95]
    if not hits:
        return None
    age = max(1.0, (now - min(dates)) / DAY)
    views = [v["view_count"] for v in vids]
    best = max(vids, key=lambda v: v["view_count"])
    label = "REPEATING" if len(hits) >= 3 and len(hits) / len(vids) >= 0.3 else "RISING" if len(hits) >= 2 else "ONE HIT"
    return {"label": label, "channel": ch.get("channel") or ch.get("title") or "", "id": ch.get("channel_id") or "",
            "handle": ch.get("uploader_id") or "", "url": ch.get("uploader_url") or ch.get("channel_url") or "", "videos": len(vids), "hits": len(hits),
            "first_hit": hits[0], "early": hits[0] <= 3, "age_days": round(age), "median": int(statistics.median(views)), "total": sum(views),
            "minutes": round(statistics.median([v["duration"] for v in vids]) / 60), "on_topic": round(match, 2), "description": ch.get("description") or "",
            "best": {"title": best.get("title"), "views": best["view_count"], "id": best.get("id")},
            "list": [{"title": v.get("title"), "views": v["view_count"], "minutes": round(v["duration"] / 60), "id": v.get("id"),
                      "date": time.strftime("%Y-%m-%d", time.gmtime(v["timestamp"])) if v.get("timestamp") else ""} for v in vids]}


def case_words(title: str) -> set:
    return {w for w in re.findall(r"[a-z0-9]+", title.lower()) if len(w) > 1 and w not in STOCK}


def shared_cases(pool: dict, hit: int) -> list:
    """Stories told by two or more channels. pool: {video id: {title, views, channel}}. Judged on titles, so check that it is one case."""
    vids = sorted(({**v, "id": i, "w": case_words(v["title"])} for i, v in pool.items()), key=lambda v: -v["views"])
    groups = []
    for v in vids:
        for g in groups:
            both = len(v["w"] & g[0]["w"])
            if both >= 3 and both / min(len(v["w"]), len(g[0]["w"])) >= 0.6:
                g.append(v)
                break
        else:
            groups.append([v])
    out = []
    for g in groups:
        best = {}
        for v in g:
            best.setdefault(v["channel"], v)
        hits = sum(v["views"] >= hit * 0.95 for v in best.values())
        if len(best) >= 2 and hits:
            out.append({"title": g[0]["title"], "channels": len(best), "hits": hits,
                        "videos": [{k: v[k] for k in ("channel", "views", "title", "id")} for v in best.values()]})
    return sorted(out, key=lambda c: (-c["hits"], -c["channels"], -c["videos"][0]["views"]))


def same_hands(rows: list) -> list:
    """Pairs of channels with much the same description text: one owner, or one copied the other. A hint, not proof."""
    def runs(t):
        w = re.findall(r"[a-z']+", t.lower())
        return {" ".join(w[i:i + 3]) for i in range(len(w) - 2)}
    R, out = [(r["channel"], runs(r["description"])) for r in rows], []
    for i, (a, x) in enumerate(R):
        for b, y in R[i + 1:]:
            if x and y and len(x & y) >= 15:
                out.append({"a": a, "b": b, "shared": round(len(x & y) / min(len(x), len(y)), 2)})
    return sorted(out, key=lambda p: -p["shared"])


def _file(want: list) -> Path:
    return HISTORY / (re.sub(r"[^a-z0-9]+", "_", " ".join(sorted(want))).strip("_")[:80] + ".json")


def scan(queries: List[str], must: str | list = "", hit: int = 100_000, days: int = 90, max_videos: int = 60, rounds: int = 2, max_channels: int = 90,
         log: Callable = print, cancel: Callable[[], bool] = lambda: False, fetch: Callable = _list, now: Optional[float] = None, save: bool = True) -> dict:
    queries = list(dict.fromkeys(q.strip() for q in queries if q.strip()))
    if not queries:
        raise ValueError("Give at least one search, for example: internal affairs interview")
    now, want = now or time.time(), terms(must, queries)
    seen_q, cand, done, rows, blocked, vids = set(), {}, set(), [], "", {}
    todo = queries
    with ThreadPoolExecutor(6) as pool:
        for rnd in range(1, rounds + 1):
            todo = [q for q in todo if q.lower() not in seen_q]
            if not todo or cancel() or blocked:
                break
            seen_q |= {q.lower() for q in todo}
            log(f"Round {rnd}: {len(todo)} searches…")
            jobs = [pool.submit(fetch, search_url(q, sp), 30) for q in todo for sp in FILTERS.values()]
            for j in jobs:
                try:
                    for v in j.result().get("entries") or []:
                        if v and v.get("channel_id") and on_topic(v.get("title") or "", want):
                            cand[v["channel_id"]] = max(cand.get(v["channel_id"], 0), v.get("view_count") or 0)
                            if (v.get("duration") or 0) >= 180:
                                vids[v["id"]] = {"title": v["title"], "views": v.get("view_count") or 0, "channel": v.get("channel") or ""}
                except Blocked as e:
                    blocked = str(e)
            # the most-viewed first; a channel whose best find is far below a hit is still looked at when there is room
            ids = [c for c, _ in sorted(cand.items(), key=lambda x: -x[1]) if c not in done][: max(0, round(max_channels * rnd / rounds) - len(done))]
            if cancel() or blocked:
                break
            log(f"Round {rnd}: checking {len(ids)} channels…")
            done |= set(ids)
            for j in [pool.submit(fetch, f"https://www.youtube.com/channel/{c}/videos", max_videos + 1) for c in ids]:
                try:
                    r = judge(j.result(), want, now, hit, days, max_videos)
                except Blocked as e:
                    blocked = str(e)
                    continue
                if r:
                    rows.append(r)
            todo = [r["best"]["title"] for r in sorted(rows, key=lambda r: -r["best"]["views"])[:10]]
    for r in rows:
        vids.update({v["id"]: {"title": v["title"], "views": v["views"], "channel": r["channel"]} for v in r["list"]})
    rows.sort(key=lambda r: (ORDER[r["label"]], not r["early"], -r["hits"], -r["median"]))
    f, old = _file(want), {}
    try:
        old = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    before = {r["id"]: r for r in old.get("channels", [])}
    for r in rows:
        r["new"] = bool(before) and r["id"] not in before
        r["gained"] = r["total"] - before[r["id"]]["total"] if r["id"] in before else None
    res = {"date": time.strftime("%Y-%m-%d %H:%M", time.localtime(now)), "queries": queries, "must": want, "hit": hit, "days": days, "checked": len(done),
           "previous": old.get("date", ""), "blocked": blocked, "channels": rows, "cases": shared_cases(vids, hit), "same_hands": same_hands(rows)}
    if save and rows and not blocked and not cancel():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


def latest() -> dict:
    """The newest saved scan, or {}."""
    try:
        return json.loads(max(HISTORY.glob("*.json"), key=lambda p: p.stat().st_mtime).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def report(res: dict) -> str:
    L = [f"{len(res['channels'])} new channels with a hit, from {res['checked']} checked ({res['date']})"]
    if res["blocked"]:
        L.append("STOPPED EARLY: " + res["blocked"])
    for r in res["channels"]:
        extra = "  NEW since last scan" if r["new"] else f"  +{r['gained']:,} views since {res['previous']}" if r["gained"] else ""
        L += [f"\n[{r['label']}{' · EARLY' if r['early'] else ''}] {r['channel']} {r['handle']}{extra}",
              f"  {r['hits']} hit{'s' * (r['hits'] != 1)} in {r['videos']} videos, first hit = video {r['first_hit']}, about {r['age_days']} days old, usual video {r['median']:,} views, {r['minutes']} min",
              f"  best {r['best']['views']:,}: {r['best']['title']}"]
    if res["cases"]:
        L.append("\nThe same case on several channels (judged by title):")
        for c in res["cases"][:15]:
            L.append(f"  {c['hits']} of {c['channels']} channels hit: " + "; ".join(f"{v['channel']} {v['views']:,}" for v in c["videos"][:5]))
            L.append(f"      {c['title']}")
    if res["same_hands"]:
        L.append("\nVery similar channel descriptions (same owner, or a copy):")
        L += [f"  {p['a']} / {p['b']}  {p['shared']:.0%} shared" for p in res["same_hands"]]
    return "\n".join(L)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("queries", nargs="+")
    ap.add_argument("--must", default="", help="comma-separated words a title needs, for example 'internal affairs,interrogation'")
    ap.add_argument("--hit", type=int, default=100_000)
    ap.add_argument("--days", type=int, default=90)
    ap.add_argument("--max-videos", type=int, default=60)
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    res = scan(a.queries, a.must, a.hit, a.days, a.max_videos, a.rounds, log=lambda m: None if a.json else print(m, flush=True))
    print(json.dumps(res, ensure_ascii=False, indent=1) if a.json else report(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
