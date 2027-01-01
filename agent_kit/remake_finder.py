#!/usr/bin/env python3
"""Find topics worth remaking: an old video that was a hit, with no strong new version yet.

    python3 agent_kit/remake_finder.py "siege of eger 1552" "why nobody lives in nevada"
    python3 agent_kit/remake_finder.py --file topics.txt

For each topic it reads YouTube's public search lists (all time, this year, this month) and prints
the best OLD videos (6+ months), the best NEW ones (3 months or less) and a verdict:
  OPEN    old hit, no new version above 50K: make it
  PROVEN  old hit and a new version already did well: only with a clearly different look or angle
  WEAK    no old hit
Dates in search lists are approximate. Read the matches before trusting a verdict: search also
returns videos that only share a word with the topic.
"""
import argparse
import re
import subprocess
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

FILTERS = {"all": "EgIQAQ%3D%3D", "year": "CAMSBAgFEAE%3D", "month": "CAMSBAgEEAE%3D"}
FIELDS = "%(view_count)s\t%(upload_date)s\t%(duration)s\t%(channel)s\t%(title)s\t%(id)s"
STOP = set("a an the in of on to and or is are was were how why what when who did does do this that "
           "with for from by at vs battle siege almost nobody people lives live would you".split())
OLD_HIT, NEW_HIT = 200_000, 50_000


def words(text):
    return set(re.findall(r"\w+", text.lower())) - STOP


def parse(text, topic, min_seconds=300):
    """Search rows -> {id: (views, yyyymmdd, minutes, channel, title, id)}, on-topic long videos only."""
    want, out = words(topic), {}
    need = min(2, len(want))
    for line in text.splitlines():
        f = line.split("\t")
        try:
            views, secs = int(f[0]), float(f[2])
            if len(f) == 6 and f[1].isdigit() and secs >= min_seconds and len(words(f[4]) & want) >= need:
                out[f[5]] = (views, f[1], int(secs // 60), f[3], f[4], f[5])
        except (ValueError, IndexError):
            continue
    return out


def search(job):
    topic, sp = job
    url = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(topic)}&sp={sp}"
    cmd = ["yt-dlp", "--flat-playlist", "--no-warnings", "--extractor-args", "youtubetab:approximate_date",
           "--playlist-end", "18", "--print", FIELDS, url]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=25)
    except subprocess.TimeoutExpired:
        return topic, {}, False
    return topic, parse(r.stdout, topic), bool(r.stdout.strip())


def judge(rows, today=None):
    today = today or date.today()
    old_cut = (today - timedelta(days=180)).strftime("%Y%m%d")
    new_cut = (today - timedelta(days=95)).strftime("%Y%m%d")
    rows = sorted(rows, reverse=True)
    old = [r for r in rows if r[1] < old_cut]
    new = [r for r in rows if r[1] >= new_cut]
    if not old or old[0][0] < OLD_HIT:
        verdict = "WEAK"
    elif new and new[0][0] >= NEW_HIT:
        verdict = "PROVEN"
    else:
        verdict = "OPEN"
    return verdict, old, new


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("topics", nargs="*")
    ap.add_argument("--file", help="one topic per line")
    a = ap.parse_args()
    topics = list(a.topics)
    if a.file:
        with open(a.file, encoding="utf-8") as fh:
            topics += [t.strip() for t in fh if t.strip()]
    if not topics:
        ap.error("give at least one topic")
    topics = list(dict.fromkeys(topics))
    found, failed = {t: {} for t in topics}, {t: 0 for t in topics}
    with ThreadPoolExecutor(5) as pool:
        for topic, rows, ok in pool.map(search, [(t, sp) for t in topics for sp in FILTERS.values()]):
            found[topic].update(rows)
            failed[topic] += not ok
    for t in topics:
        verdict, old, new = judge(found[t].values())
        note = f"  ({failed[t]} of {len(FILTERS)} searches failed, verdict not reliable)" if failed[t] else ""
        print(f"\n[{verdict}] {t}{note}")
        for tag, group in (("old", old[:3]), ("new", new[:3])):
            for v, d, m, ch, title, vid in group:
                print(f"  {tag} {v:>11,}  {d[:4]}-{d[4:6]}  {m:>3} min  {ch[:22]} | {title[:80]} | {vid}")


if __name__ == "__main__":
    main()
