"""Draft a Reaction Compilation plan from the clip bank.

    python -m reaction.plan draft "section 8" --slug s8_caught --clips 36 [--niche housing]

Writes out/reaction/<slug>/plan.json + script.txt. The draft has the clips picked, cut to their best window, ordered
(cold open -> intro -> chapters that escalate -> verdicts -> outro), money amounts on the counter, and every host line
as a TODO with the facts it should use. Claude writes those lines (and the stats) into plan.json, then
`python -m reaction.render out/reaction/<slug>/plan.json` makes the video (it refuses while a TODO is left).

Shape of a video (from the American Tears / John Roberts study, plus what they lack):
    cold open: 3 one-line hooks (<= 7 s each) -> host intro (thesis + counter-stat + roadmap)
    6-8 chapters: chapter card -> 4-7 clips (weakest first, strongest last) -> a host bridge every 2 clips
                  -> verdict (FAIR OR UNFAIR? / WHO'S WRONG?) closing the chapter
    outro: callback to the opening + one debate question + subscribe
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List

from reaction import bank, peaks, topics

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / "reaction"
QUESTIONS = ["FAIR OR UNFAIR?", "WHO'S WRONG?", "WOULD YOU STAY?", "SHOULD THIS BE LEGAL?", "WHO PAYS?"]
_MONEY = re.compile(r"[$£]\s?(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|million)?|(\d[\d,]*)\s*(dollars|bucks|grand|quid)", re.I)
_LOSS = re.compile(r"\b(lost|lose|owe|owed|pay|paid|paying|charge|charged|fee|rent|bill|raised|increase|cost|"
                   r"debt|short|behind|took|spent|down)\b", re.I)


def amounts(text: str) -> List[int]:
    out = []
    for m in _MONEY.finditer(text or ""):
        num, mult, num2, unit = m.groups()
        try:
            v = float((num or num2).replace(",", ""))
        except (TypeError, ValueError):
            continue
        mult = (mult or "").lower()
        if mult in ("k", "thousand") or (unit or "").lower() == "grand":
            v *= 1000
        elif mult == "million":
            v *= 1_000_000
        if 5 <= v <= 5_000_000:
            out.append(int(v))
    return out


def money_moment(words: List[list], a: float, b: float) -> float:
    """Seconds into the window where the first dollar amount is said (for the counter tick)."""
    for w in words:
        if a <= w[1] <= b and re.search(r"\$|\d", str(w[0])) and amounts(str(w[0]) + " dollars"):
            return round(w[2] - a + 0.1, 2)
    return round((b - a) * 0.5, 2)


def hook_line(words: List[list], win: Dict, max_s: float = 7.0) -> Dict:
    """The single hottest sentence of a window, for the cold open."""
    sents = [s for s in peaks.sentences([w for w in words if win["start"] - 0.2 <= w[1] <= win["end"]])
             if s["end"] - s["start"] <= max_s]
    if not sents:
        return {"start": win["start"], "end": min(win["end"], win["start"] + max_s)}
    best = max(sents, key=lambda s: peaks.sentence_score(s["text"]))
    return {"start": round(max(0, best["start"] - 0.1), 2), "end": round(best["end"] + 0.2, 2), "text": best["text"]}


def _clip_seg(c: Dict, win: Dict, words: List[list], tag: str = "") -> Dict:
    seg = {"kind": "clip", "clip_id": c["id"], "path": c["path"], "handle": c["handle"],
           "start": win["start"], "end": win["end"], "says": win.get("text", "")[:300]}
    if tag:
        seg["tag"] = tag
    loss = [v for v in amounts(win.get("text", "")) if _LOSS.search(win.get("text", ""))]
    if loss:
        seg["counter_add"] = max(loss)
        seg["counter_at"] = money_moment(words, win["start"], win["end"])
    return seg


def draft(query: str, slug: str, n_clips: int = 36, niche: str = None, chapters: int = 6, log=print) -> Path:
    con = bank.db()
    found = bank.find(con, query, n=n_clips + 3, niche=niche)
    if len(found) < 6:
        raise SystemExit(f"Only {len(found)} ready clips match '{query}'. Pull or add more clips first.")
    rows = {r["id"]: r for r in con.execute("SELECT id, words, topics FROM clips WHERE id IN (%s)" %
                                            ",".join("?" * len(found)), [c["id"] for c in found])}
    for c in found:
        c["words"] = json.loads(rows[c["id"]]["words"] or "[]")
        c["topics"] = json.loads(rows[c["id"]]["topics"] or "{}")
        c["win"] = c["peaks"][0] if c["peaks"] else None
    found = [c for c in found if c["win"]]
    by_heat = sorted(found, key=lambda c: c["win"]["score"], reverse=True)
    cold, rest = by_heat[:3], [c for c in found if c not in by_heat[:3]]

    segs: List[Dict] = []
    for c in cold:
        segs.append(_clip_seg(c, hook_line(c["words"], c["win"]), c["words"]) | {"cold_open": True})
    segs.append({"kind": "host", "say": "TODO intro: react to the 3 hooks in one line, give the counter-stat "
                 "(a public number that makes it worse), then the roadmap of the chapters below, ending on the hopeful one.",
                 "stat": {"value": "TODO", "caption": "TODO", "source": "TODO"}})

    # chapters: group by each clip's strongest topic, biggest groups first
    groups: Dict[str, List[Dict]] = defaultdict(list)
    for c in rest:
        tops = sorted(c["topics"], key=c["topics"].get, reverse=True)
        groups[tops[0] if tops else "other"].append(c)
    order = sorted(groups, key=lambda g: len(groups[g]), reverse=True)
    small = [c for g in order[chapters:] for c in groups[g]]
    order = order[:chapters]
    if small and order:
        groups[order[-1]].extend(small)
    for n, g in enumerate(order, 1):
        clips = sorted(groups[g], key=lambda c: c["win"]["score"])       # escalate: strongest last
        segs.append({"kind": "chapter", "n": n, "of": len(order), "title": f"TODO title ({g.replace('_', ' ')})"})
        for k, c in enumerate(clips):
            segs.append(_clip_seg(c, c["win"], c["words"], tag=g.replace("_", " ") if k == 0 else ""))
            if k % 2 == 1 and k < len(clips) - 1:
                segs.append({"kind": "host", "say": f"TODO bridge after @{c['handle']}: one fact / rule / "
                             f"'by our math' line about what they said ({c['win'].get('text', '')[:120]!r})"})
        segs.append({"kind": "verdict", "question": QUESTIONS[(n - 1) % len(QUESTIONS)], "verdict": "TODO",
                     "say": f"TODO verdict on chapter {n} (<= 12 words for the Flow host)."})
    segs.append({"kind": "host", "say": "TODO outro: callback to the first hook, one yes/no debate question, "
                 "'tell me below and subscribe'."})

    d = OUT / slug
    d.mkdir(parents=True, exist_ok=True)
    plan = {"slug": slug, "query": query, "voice": "en-US-AndrewNeural", "counter_label": "Money lost in this video",
            "music": "dark_fog.opus", "segments": segs}
    p = d / "plan.json"
    p.write_text(json.dumps(plan, indent=1))
    write_script(plan, d / "script.txt")
    n_clip = sum(1 for s in segs if s["kind"] == "clip")
    secs = sum(s["end"] - s["start"] for s in segs if s["kind"] == "clip")
    log(f"{p}: {n_clip} clips ({secs / 60:.1f} min of clips), {len(order)} chapters, "
        f"{sum(1 for s in segs if 'TODO' in json.dumps(s))} lines to write")
    return p


def build(spec_path: Path, slug: str = "", log=print, out_dir: Path = None) -> Path:
    """Story-first plan: the spec is the story (written first), clips are placed into it.

    spec = {"slug", "title", "counter": false, "segments": [
        {"chapter": "TITLE"},
        {"clip": "<bank id>", "cold": true?, "start"?: s, "end"?: s, "who"?: "...", "fact"?: {...},
         "compare"?: {...}, "stat"?: {...}, "counter_add"?: n},
        {"host": "line", "stat"?: {...}, "prompt"?: "...", "subscribe"?: true},
        {"verdict": "UNFAIR", "question": "FAIR OR UNFAIR?", "say": "line", "good"?: false}]}
    Window: the spec's start/end, else the review's, else the clip's whole story (peaks.story_window).
    A cold-open clip plays only its sharpest line."""
    from reaction import peaks
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    slug = slug or spec.get("slug") or Path(spec_path).stem
    con = bank.db()
    chapters = [x for x in spec["segments"] if "chapter" in x]
    segs: List[Dict] = []
    n = 0
    for x in spec["segments"]:
        if "chapter" in x:
            n += 1
            segs.append({"kind": "chapter", "n": n, "of": len(chapters), "title": x["chapter"]})
        elif "host" in x:
            segs.append({"kind": "host", "say": x["host"], **{k: v for k, v in x.items() if k != "host"}})
        elif "verdict" in x:
            segs.append({"kind": "verdict", **x})
        elif "clip" in x:
            r = con.execute("SELECT * FROM clips WHERE id=?", (x["clip"],)).fetchone()
            if not r:
                raise SystemExit(f"clip {x['clip']} is not in the bank")
            words = json.loads(r["words"] or "[]")
            rv = json.loads(r["review"] or "{}") if r["review"] else {}
            if "start" in x and "end" in x:
                win = {"start": x["start"], "end": x["end"]}
            elif x.get("cold"):
                win = hook_line(words, (json.loads(r["peaks"] or "[]") or [peaks.story_window(words)])[0])
            elif rv.get("start") is not None and rv.get("end") is not None:
                win = {"start": rv["start"], "end": rv["end"]}
            else:
                win = peaks.story_window(words)
            win["text"] = " ".join(str(w[0]) for w in words if win["start"] - 0.05 <= w[1] <= win["end"])
            seg = {"kind": "clip", "clip_id": r["id"], "path": r["path"], "handle": r["handle"],
                   "start": win["start"], "end": win["end"], "says": win["text"][:300]}
            for k in ("who", "fact", "compare", "stat", "counter_add", "counter_at", "captions", "cold", "fix", "tag"):
                if k in x:
                    seg["cold_open" if k == "cold" else k] = x[k]
            if spec.get("credits"):
                seg["credit"] = True
            segs.append(seg)
    for s in segs:                                 # "bg": [clip id, start] -> the file that plays under this line
        if s.get("bg"):
            r = con.execute("SELECT path FROM clips WHERE id=?", (s["bg"][0],)).fetchone()
            if not r:
                raise SystemExit(f"background clip {s['bg'][0]} is not in the bank")
            s["bg"] = [r["path"], float(s["bg"][1])]
    d = Path(out_dir) if out_dir else OUT / slug
    d.mkdir(parents=True, exist_ok=True)
    plan = {"slug": slug, "title": spec.get("title", ""), "voice": spec.get("voice", ""),      # empty: the host's own cloned voice
            "currency": spec.get("currency", "$"), "counter": bool(spec.get("counter", False)), "counter_label": spec.get("counter_label", "Money lost in this video"),
            "music": spec.get("music", "dark_fog.opus"), "host": spec.get("host", "Tom"),
            "max_host_clips": int(spec.get("max_host_clips") or 0), "segments": segs}
    p = d / "plan.json"
    p.write_text(json.dumps(plan, indent=1))
    write_script(plan, d / "script.txt")
    secs = sum(s["end"] - s["start"] for s in segs if s["kind"] == "clip")
    log(f"{p}: {sum(1 for s in segs if s['kind'] == 'clip')} clips, {secs / 60:.1f} min of clips, {n} chapters")
    return p


def write_script(plan: Dict, path: Path) -> None:
    lines = []
    for i, s in enumerate(plan["segments"]):
        k = s["kind"]
        if k == "clip":
            lines.append(f"[{i}] CLIP @{s.get('handle', '')} {s['start']:.1f}-{s['end']:.1f}s"
                         + (f"  +${s['counter_add']:,}" if s.get("counter_add") else "") + f"\n     \"{s.get('says', '')}\"")
        elif k == "chapter":
            lines.append(f"\n[{i}] === PART {s['n']}/{s['of']}: {s['title']} ===")
        else:
            lines.append(f"[{i}] {k.upper()}: {s.get('say', '')}" +
                         (f"  [{s.get('question')} -> {s.get('verdict')}]" if k == "verdict" else ""))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m reaction.plan")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("draft"); p.add_argument("query"); p.add_argument("--slug", required=True)
    p.add_argument("--clips", type=int, default=36); p.add_argument("--niche"); p.add_argument("--chapters", type=int, default=6)
    p = sub.add_parser("script"); p.add_argument("plan")
    p = sub.add_parser("build"); p.add_argument("spec"); p.add_argument("--slug", default="")
    a = ap.parse_args(argv)
    if a.cmd == "draft":
        draft(a.query, a.slug, a.clips, a.niche, a.chapters)
    elif a.cmd == "build":
        build(Path(a.spec), a.slug)
    else:
        pl = json.loads(Path(a.plan).read_text(encoding="utf-8"))
        write_script(pl, Path(a.plan).with_name("script.txt"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
