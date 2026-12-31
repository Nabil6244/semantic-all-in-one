"""Reaction Compilation from start to finish: what the app page and the command line call.

    gather(params, folder)      links / saved creators / the clip bank -> transcribed clips -> <folder>/request.json + prompt.txt
    write(folder, engine)       the AI's choice and lines -> <folder>/spec.json (what the review window edits)
    use_answer(folder, text)    the same from an answer pasted from any AI chat
    render(folder, out)         spec.json -> the video, its thumbnail (.jpg) and its YouTube text (_youtube.txt)

params: {"region", "category", "topic", "links": [..], "source", "creators": n, "minutes", "voice", "facts", "notes",
         "captions", "counter", "talking_host"}

  python -m reaction.runner "rent went up" --region USA --category "Housing and rent" --links links.txt --minutes 10 --ai claude
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from reaction import ai, bank, catalogue, peaks, plan as rplan, tools  # noqa: E402

OTHER = "Something else (my links)"
REGIONS: Dict[str, Dict[str, Any]] = {
    "USA": {"country": "the United States", "currency": "$", "spelling": "American", "voice": "en-US-AndrewNeural",
            "categories": {"Housing and rent": "housing", "Jobs and layoffs": "work_money", "Retirement": "retirement",
                           "Cost of living": "cost_of_living", "Entitled people and rude customers": "entitled", OTHER: ""}},
    "UK": {"country": "the United Kingdom", "currency": "£", "spelling": "British", "voice": "en-GB-RyanNeural",
           "categories": {"Supermarkets and cost of living": "uk_cost", OTHER: ""}},
}
SOURCES = ("auto", "links", "links+bank", "creators+bank", "bank")
MIN_CLIPS = 3
USABLE = ("ready", "not_personal", "landscape")       # a link the user pasted is used even if it looks like an explainer
WHY = {"not_english": "not in English", "no_speech": "almost no speech", "skipped": "too long (over 4 minutes)", "failed": "could not be downloaded or read"}

Log = Callable[[str], None]


def _NO() -> bool:
    return False


def _read(p: Path) -> Any:
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _write(p: Path, d: Any) -> Path:
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)
    return p


def links_in(text: str) -> List[str]:
    out = re.findall(r"https?://[^\s,;<>\"']+", text or "")
    return list(dict.fromkeys(u.rstrip(").]") for u in out))


# ------------------------------------------------------------------ clips
def _clip(r) -> Optional[Dict]:
    from reaction.render import tidy_words
    words = tidy_words(json.loads(r["words"] or "[]"))
    sents = [{"start": round(s["start"], 2), "end": round(s["end"], 2), "text": s["text"]} for s in peaks.sentences(words)]
    if not sents or not Path(r["path"] or "").is_file():
        return None
    return {"id": r["id"], "handle": r["handle"] or "unknown", "url": r["url"], "path": r["path"], "caption": r["caption"] or "",
            "views": int(r["views"] or 0), "comments": int(r["comments"] or 0), "duration": float(r["duration"] or 0), "sentences": sents}


def _rows(con, ids: List[str]) -> List:
    if not ids:
        return []
    got = {r["id"]: r for r in con.execute(f"SELECT * FROM clips WHERE id IN ({','.join('?' * len(ids))})", ids)}
    return [got[i] for i in ids if i in got]


def gather(params: Dict, folder: Path, log: Log = print, progress=lambda f, m="": None, cancel=_NO) -> Dict:
    region = REGIONS[params["region"]]
    niche = region["categories"].get(params["category"], "")
    topic = (params.get("topic") or "").strip() or params["category"]
    links, source = list(params.get("links") or []), params.get("source") or "links"
    if source == "auto":
        links = []
    want = min(60, max(12, round(float(params["minutes"]) * 3)))
    con = bank.db()

    def stop():
        if cancel():
            raise RuntimeError("Stopped.")

    ids = [bank.clip_id(u) for u in links]
    if source != "bank":
        tools.ytdlp(log)
    for k, u in enumerate(links):
        stop()
        progress(0.02 + 0.28 * k / len(links), f"clip {k + 1} of {len(links)}")
        bank.add_links(con, [u], niche, log=log)
    if source == "creators+bank" and niche:
        t0 = time.time()
        progress(0.05, "newest videos of the saved creators")
        n = bank.pull(con, niche, per_creator=3, max_creators=int(params.get("creators") or 10), log=log, cancel=cancel)
        log(f"{n} new clip(s) from saved creators")
        ids += [r["id"] for r in con.execute("SELECT id FROM clips WHERE niche=? AND added>=? AND status='downloaded'", (niche, t0))]
    if source == "auto" and niche:
        ids += catalogue.collect(con, topic, niche, want, log=log, cancel=cancel, progress=lambda f, m="": progress(0.02 + 0.28 * f, m))
        stop()
    use_bank = source != "links" and bool(niche)
    if use_bank:          # clips already here but never listened to: enough of them to choose from
        ready = con.execute("SELECT COUNT(*) FROM clips WHERE status='ready' AND used_in='' AND niche=?", (niche,)).fetchone()[0]
        ids += [r["id"] for r in con.execute("SELECT id FROM clips WHERE status='downloaded' AND niche=? ORDER BY views DESC LIMIT ?",
                                             (niche, max(0, want - ready)))]
    ids = list(dict.fromkeys(ids))
    todo = [r["id"] for r in _rows(con, ids) if r["status"] == "downloaded"]
    for k, i in enumerate(todo):
        stop()
        progress(0.3 + 0.35 * k / len(todo), f"listening to clip {k + 1} of {len(todo)}")
        bank.process(con, ids=[i], log=log)
    stop()

    mine = [bank.clip_id(u) for u in links]
    clips, seen = [], set()
    for r in _rows(con, mine):
        if r["status"] in USABLE:
            c = _clip(r)
            if c:
                clips.append(c)
                seen.add(c["id"])
        else:
            log(f"left out {r['url']}: {WHY.get(r['status'], r['status'])}" + (f" ({(r['error'] or '')[:100]})" if r["error"] else ""))
    if source == "auto" and use_bank:          # only clips that were read and really are about the topic
        for r in _rows(con, catalogue.fitting(con, topic, niche)[:want]):
            c = _clip(r)
            if c:
                clips.append(c)
                seen.add(c["id"])
    elif use_bank:
        found = bank.find(con, topic, n=want, niche=niche) + bank.find(con, niche.replace("_", " "), n=want, niche=niche)
        for r in _rows(con, list(dict.fromkeys(c["id"] for c in found))):
            if len(clips) >= max(want, len(seen & set(mine))):
                break
            if r["id"] not in seen:
                c = _clip(r)
                if c:
                    clips.append(c)
                    seen.add(c["id"])
    if len(clips) < MIN_CLIPS:
        raise RuntimeError(f"Only {len(clips)} usable clip(s): at least {MIN_CLIPS} are needed. Paste more links, or choose a wider topic.")
    talk = sum(min(ai.MAX_CLIP_S, c["sentences"][-1]["end"] - c["sentences"][0]["start"]) for c in clips) / 60
    minutes = float(params["minutes"])
    if talk < minutes * 0.75:
        log(f"these {len(clips)} clips hold about {talk:.0f} minutes of talk: the video will be shorter than {minutes:g} minutes")
        minutes = max(1.0, round(talk * 1.1, 1))
    req = {"country": region["country"], "currency": region["currency"], "spelling": region["spelling"], "topic": topic, "minutes": minutes,
           "facts": params.get("facts") or "", "notes": params.get("notes") or "", "counter": bool(params.get("counter")),
           "params": params, "clips": clips}
    folder = Path(folder)
    _write(folder / "request.json", req)
    (folder / "prompt.txt").write_text(ai.prompt(req), encoding="utf-8")
    progress(0.65, f"{len(clips)} clips ready")
    log(f"{len(clips)} clips to choose from (about {talk:.0f} minutes of talk)")
    if not req["facts"].strip():
        log("No facts were given: the narrator can then only repeat the clips. Add 10 to 15 sourced facts and real cases first.")
    return req


# ------------------------------------------------------------------ the AI's part
def _keep(folder: Path, spec: Dict, problems: List[Dict]) -> Dict:
    _write(Path(folder) / "spec.json", spec)
    return {"spec": spec, "problems": problems, "note": _short(spec, _read(Path(folder) / "request.json")), **summary(spec)}


def _short(spec: Dict, req: Dict) -> str:
    """Said when the video came out much shorter than asked, or all its clips are one person's."""
    secs, want = summary(spec)["seconds"], float((req.get("params") or {}).get("minutes") or req["minutes"]) * 60
    ids = {s["clip"] for s in spec["segments"] if "clip" in s}
    if secs >= 0.6 * want:
        who = {c["handle"] for c in req["clips"] if c["id"] in ids}
        return f"All the clips are from @{who.pop()}: add links from other people for a real compilation." if len(who) == 1 else ""
    used = len(ids)
    return f"Only {used} of {len(req['clips'])} clips fitted the topic: add more links for a video of {want / 60:g} minutes."


def summary(spec: Dict) -> Dict:
    clips = [s for s in spec["segments"] if "clip" in s]
    words = sum(len(str(s.get("host", s.get("say", ""))).split()) for s in spec["segments"])
    secs = sum(s["end"] - s["start"] for s in clips) + words / 2.6
    return {"title": spec.get("title", ""), "clips": len(clips), "chapters": sum(1 for s in spec["segments"] if "chapter" in s), "seconds": secs}


def write(folder: Path, engine: str, settings: Optional[Dict] = None, log: Log = print, progress=lambda f, m="": None, cancel=_NO,
          asker=None) -> Dict:
    asker = asker or ai.ask
    folder = Path(folder)
    req = _read(folder / "request.json")
    text = ai.prompt(req)
    progress(0.7, "the AI is choosing the clips and writing the lines")
    answer = asker(engine, text, settings, log=log, cancel=cancel)
    (folder / "answer.txt").write_text(answer, encoding="utf-8")
    try:
        spec, problems = ai.read_answer(answer, req)
    except ValueError as exc:
        spec, problems = None, [{"at": None, "kind": "line", "text": str(exc)}]
    if problems:                       # one more try, with the problems named; the better of the two answers is kept
        log(f"{len(problems)} thing(s) to fix in the answer; asking once more")
        progress(0.85, "the AI is fixing its answer")
        again = asker(engine, ai.fix_request(text, answer, problems), settings, log=log, cancel=cancel)
        (folder / "answer2.txt").write_text(again, encoding="utf-8")
        try:
            s2, p2 = ai.read_answer(again, req)
            if spec is None or len(p2) <= len(problems):
                spec, problems = s2, p2
        except ValueError as exc:
            if spec is None:
                raise RuntimeError(f"The AI's answer could not be used: {exc}. Click Generate to try again.") from None
    return _keep(folder, spec, problems)


def use_answer(folder: Path, text: str) -> Dict:
    spec, problems = ai.read_answer(text, _read(Path(folder) / "request.json"))
    return _keep(folder, spec, problems)


def load(folder: Path) -> Dict:
    folder = Path(folder)
    req, spec = _read(folder / "request.json"), _read(folder / "spec.json")
    return {"req": req, "spec": spec, "problems": ai.check(spec, req), **summary(spec)}


def save_spec(folder: Path, spec: Dict) -> Dict:
    return _keep(folder, spec, ai.check(spec, _read(Path(folder) / "request.json")))


# ------------------------------------------------------------------ the video
def _short_lines(plan: Dict, top: int = 24) -> None:
    """A voice line longer than one shot becomes several, cut at sentence ends. The card stays with its number."""
    from reaction.host import pieces
    out = []
    for s in plan["segments"]:
        s.pop("_group", None)
        if s["kind"] != "host" or s.get("flow_clip") or len(s["say"].split()) <= top:
            out.append(s)
            continue
        ps = pieces(s["say"], top)
        want = set(ai.numbers((s.get("stat") or {}).get("value", "")))
        at = next((k for k, t in enumerate(ps) if want & set(ai.numbers(t))), 0)
        for k, t in enumerate(ps):
            seg = {a: b for a, b in s.items() if a not in ("stat", "prompt", "subscribe", "host")}
            seg["say"] = t
            if k == at and s.get("stat"):
                seg["stat"] = s["stat"]
            if k == len(ps) - 1:
                seg.update({a: s[a] for a in ("prompt", "subscribe") if s.get(a)})
            out.append(seg)
    plan["segments"] = out


def build(folder: Path, log: Log = print, cancel=_NO) -> Path:
    folder = Path(folder)
    d = load(folder)
    stop = [p for p in d["problems"] if p["kind"] in ai.BLOCKING]
    if stop:
        raise RuntimeError("Not ready to render: " + "; ".join(f"line {p['at'] + 1 if p['at'] is not None else '-'}: {p['text']}" for p in stop[:4]))
    params = d["req"]["params"]
    talking = bool(params.get("talking_host"))
    segs = [dict(s) for s in d["spec"]["segments"]]
    if params.get("captions"):
        for s in segs:
            if "clip" in s:
                s["captions"] = True
    spec = {"title": d["spec"]["title"], "slug": "reaction", "credits": True, "voice": params.get("voice") or REGIONS[params["region"]]["voice"],
            "currency": d["req"]["currency"], "counter": bool(params.get("counter")), "segments": segs}
    if talking:
        from reaction import voice as hv
        try:
            from voice_clone import chatterbox_engine as ce
            if hv.sample_for("tom") and ce.is_ready():
                spec["voice"] = ""               # his own voice, also for the lines he speaks off camera
        except Exception:  # noqa: BLE001 - no voice cloner here: those lines keep the free voice
            pass
    p = _write(folder / "build_spec.json", spec)
    out = rplan.build(p, log=log, out_dir=folder)
    if talking:
        from reaction import host
        host.attach(out, "tom", log=log, cancel=cancel, max_clips=8)
    plan = _read(out)
    _short_lines(plan)
    _write(out, plan)
    return out


def _clock(t: float) -> str:
    t = int(t)
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


def youtube_text(d: Dict, timeline: List[Dict]) -> str:
    spec, clips = d["spec"], {c["id"]: c for c in d["req"]["clips"]}
    marks = [(x["t"], x["title"]) for x in timeline if x["kind"] == "chapter"]
    lines = [spec["title"], ""] + ([f"Other titles: {' | '.join(spec['titles'])}", ""] if spec.get("titles") else []) + [spec.get("description", ""), ""]
    if len(marks) >= 2:
        lines += ["0:00 Intro"] + [f"{_clock(t)} {name.title()}" for t, name in marks if t >= 10] + [""]
    used = list(dict.fromkeys(s["clip"] for s in spec["segments"] if "clip" in s))
    lines += ["Clips by:"] + [f"@{clips[i]['handle']} {clips[i]['url']}" for i in used if i in clips]
    if spec.get("tags"):
        lines += ["", "Tags: " + ", ".join(spec["tags"])]
    return "\n".join(lines) + "\n"


def thumbnail(d: Dict, out: Path) -> Optional[Path]:
    from reaction import thumb
    spec, clips = d["spec"], {c["id"]: c for c in d["req"]["clips"]}
    first: Dict[str, float] = {}
    for s in spec["segments"]:
        if "clip" in s:
            first.setdefault(s["clip"], (s["start"] + min(s["end"], s["start"] + 3)) / 2)
    th = spec.get("thumbnail") or {}
    ids = list(dict.fromkeys([i for i in th.get("faces") or [] if i in first] + list(first)))[:3]
    if any(i not in clips for i in ids):
        return None
    # where the clearest moment of each person is looked for: the longest part of theirs that the video shows
    long = {i: max(((s["start"], s["end"]) for s in spec["segments"] if s.get("clip") == i), key=lambda p: p[1] - p[0]) for i in ids}
    spans = [long[i] for i in ids]
    at, named = [first[i] for i in ids], len([i for i in dict.fromkeys(th.get("faces") or []) if i in first])
    for s in [s for s in spec["segments"] if "clip" in s and not s.get("cold")] * 3:      # fewer than 3 people: other moments of them
        if len(ids) < 3:
            ids.append(s["clip"])
            at.append(s["start"] + (s["end"] - s["start"]) * (0.4 + 0.2 * len(ids)) * 0.9)
            spans.append((max(s["start"], at[-1] - 1.5), min(s["end"], at[-1] + 1.5)))
    if len(ids) < 3:
        return None
    labels = th.get("labels") or []
    if len(labels) != 3 or any(len(x) != 2 for x in labels):
        labels, named = [["", ""]] * 3, 0
    labels = [labels[k] if k < named else ["", "@" + clips[i]["handle"][:16]] for k, i in enumerate(ids)]     # a label only on its own face
    head = th.get("headline") or []
    if len(head) != 2:
        w = spec["title"].upper().split()[:5]
        head = [" ".join(w[:len(w) // 2 + 1]) + " ", " ".join(w[len(w) // 2 + 1:])]
    if not head[0].endswith(" "):
        head = [head[0] + " ", head[1]]
    # a phone video: the face is in the upper middle
    return thumb.make({"faces": [{"path": clips[i]["path"], "t": t, "box": [0.2, 0.14, 0.8, 0.5], "span": list(sp)}
                                 for i, t, sp in zip(ids, at, spans)],
                       "labels": labels, "headline": head}, Path(out))


def render(folder: Path, out: Path, log: Log = print, progress=lambda f, m="": None, cancel=_NO) -> Dict:
    from reaction import render as rr
    folder, out = Path(folder), Path(out)
    try:
        progress(0.02, "placing the clips")
        p = build(folder, log=log, cancel=cancel)
        if cancel():
            raise RuntimeError("Stopped.")
        progress(0.05, "making the voice")
        rr.render(p, out, log=log, progress=progress, cancel=cancel)
    except SystemExit as exc:                      # the engine's own "not ready" messages
        raise RuntimeError(str(exc)) from None
    d = load(folder)
    res = {"video": str(out), "seconds": rr.probe(str(out))["dur"], "thumbnail": "", "youtube": ""}
    timeline = _read(folder / "work" / "timeline.json")
    yt = out.with_name(out.stem + "_youtube.txt")
    yt.write_text(youtube_text(d, timeline), encoding="utf-8")
    res["youtube"] = str(yt)
    try:
        t = thumbnail(d, out.with_suffix(".jpg"))
        res["thumbnail"] = str(t or "")
    except Exception as exc:  # noqa: BLE001 - the video is what matters
        log(f"no thumbnail: {str(exc)[:160]}")
    con = bank.db()                                # these clips are not offered again for another video
    con.executemany("UPDATE clips SET used_in=? WHERE id=? AND used_in=''",
                    [(d["title"][:80] or "used", s["clip"]) for s in d["spec"]["segments"] if "clip" in s])
    con.commit()
    progress(1.0, "done")
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m reaction.runner")
    ap.add_argument("topic")
    ap.add_argument("--region", default="USA", choices=list(REGIONS))
    ap.add_argument("--category", default="")
    ap.add_argument("--links", default="", help="a text file with links")
    ap.add_argument("--source", default="", choices=["", *SOURCES])
    ap.add_argument("--creators", type=int, default=10)
    ap.add_argument("--minutes", type=float, default=10)
    ap.add_argument("--facts", default="", help="a text file with facts and their sources")
    ap.add_argument("--ai", default="claude", choices=["claude", "gemini"])
    ap.add_argument("--folder", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--only", default="", choices=["", "gather", "answer", "render"],
                    help="one step: gather = clips + prompt.txt; answer = check <folder>/answer.txt; render = the video")
    ap.add_argument("--again", action="store_true", help="render although this video exists (only after the owner's yes)")
    a = ap.parse_args(argv)
    folder = Path(a.folder)
    out = Path(a.out) if a.out else folder / "final.mp4"
    if a.only != "gather" and a.only != "answer" and out.exists() and not a.again:
        print(f"{out} exists already. Rendering it again needs the owner's yes first, then --again.")
        return 2
    if a.only == "answer":
        r = use_answer(folder, (folder / "answer.txt").read_text(encoding="utf-8"))
        for p in r["problems"]:
            print("CHECK", p)
        print(f"{r['title']!r}: {r['clips']} clips, {r['chapters']} chapters, about {r['seconds'] / 60:.1f} minutes. {r['note']}")
        return 1 if r["problems"] else 0
    if a.only == "render":
        print(render(folder, out, progress=lambda f, m="": print(f"{int(f * 100)}% {m}")))
        return 0
    links = links_in(Path(a.links).read_text(encoding="utf-8")) if a.links else []
    params = {"region": a.region, "category": a.category or next(iter(REGIONS[a.region]["categories"])), "topic": a.topic, "links": links,
              "source": a.source or ("links" if links else "bank"), "creators": a.creators, "minutes": a.minutes,
              "facts": Path(a.facts).read_text(encoding="utf-8") if a.facts else ""}
    gather(params, folder)
    if a.only == "gather":
        print(f"Now read {folder / 'prompt.txt'} and write the reply to {folder / 'answer.txt'}")
        return 0
    r = write(folder, a.ai)
    for p in r["problems"]:
        print("CHECK", p)
    print(render(folder, out, progress=lambda f, m="": print(f"{int(f * 100)}% {m}")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
