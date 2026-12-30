"""Clip review: Claude reads each transcript and decides if the clip is a real first-person story worth a place.

    python -m reaction.review dump [--query Q] [--niche N] [--all] [--n 40]   transcripts to read (unreviewed by default)
    python -m reaction.review set verdicts.json                                write the verdicts

verdicts.json: [{"id": "...", "keep": true|false, "kind": "story|skit|ai_storytime|promo|advice|off_topic|news",
                 "topic": "rent_renewal", "story": "one line: who, what happened, the number",
                 "start": 3.2?, "end": 41.0?}]   start/end override the automatic story window.
Only real people telling their own (or a close one's) money trouble are kept: no skits, no AI voice-over stories,
no gurus, no promo. The clip finder skips every clip marked keep=false.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from reaction import bank, peaks


def dump(query: str = "", niche: str = "", only_new: bool = True, n: int = 40, chars: int = 900) -> str:
    con = bank.db()
    rows = con.execute("SELECT * FROM clips WHERE status='ready'" + (" AND niche=?" if niche else "") +
                       " ORDER BY peak_score DESC", (niche,) if niche else ()).fetchall()
    q = [w for w in query.lower().split() if len(w) > 2]
    out = []
    for r in rows:
        if only_new and json.loads(r["review"] or "{}").get("kind"):     # marks by reaction.catalogue have no kind
            continue
        text = (r["transcript"] or "")
        if q and not any(w in (text + " " + (r["caption"] or "")).lower() for w in q):
            continue
        sw = peaks.story_window(json.loads(r["words"] or "[]"))
        out.append(f"## {r['id']}  {r['duration'] or 0:.0f}s  {r['views'] or 0:,} views  niche={r['niche']}\n"
                   f"caption: {(r['caption'] or '')[:160]}\n"
                   f"story window: {sw.get('start', 0):.1f}-{sw.get('end', 0):.1f}s\n{text[:chars]}\n")
        if len(out) >= n:
            break
    return "\n".join(out)


def set_verdicts(path: Path) -> int:
    con = bank.db()
    items = json.loads(Path(path).read_text(encoding="utf-8"))
    for v in items:
        cid = v.pop("id")
        con.execute("UPDATE clips SET review=? WHERE id=?", (json.dumps(v), cid))
    con.commit()
    return len(items)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m reaction.review")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("dump"); d.add_argument("--query", default=""); d.add_argument("--niche", default="")
    d.add_argument("--all", action="store_true"); d.add_argument("--n", type=int, default=40)
    s = sub.add_parser("set"); s.add_argument("file")
    a = ap.parse_args(argv)
    if a.cmd == "dump":
        print(dump(a.query, a.niche, not a.all, a.n))
    else:
        print(f"{set_verdicts(Path(a.file))} verdicts saved")
    return 0


if __name__ == "__main__":
    sys.exit(main())
