"""Podcast Cut runner: what the app page, make_video and the command line call.

plan(...)    = Generate: get the episode (audio download, cached), its word times (Whisper, or YouTube captions with
               captions=True), pick the clips (or read the user's clip CSV), check them, then the footage director lays
               out the film (film.json). Writes clips.csv, plan_report.txt and film.json into the episode's work folder.
               The film's literal stock searches come back as `rows` for the app's Visuals tab.
fetch_broll  = the command line's stand-in for the Visuals tab: the first good stock clip for each literal row.
render(...)  = Render: download only the video sections the camera shots use, mix the sound, draw the pieces in
               parallel, join, then the title choices, chapters, thumbnail and (optional) 9:16 Shorts next to the mp4.
No Gemini, ever: with a clip CSV the CSV is the plan; without one the picker is local scoring.

  python -m podcast_cut.runner <link | file> [--minutes 35] [--clips my.csv] [--captions] [--channel NAME]
                               [--render] [--preview] [--shorts 3] [--out video.mp4]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Callable, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from podcast_cut import check as _check, clipcsv, director, fetch, picker  # noqa: E402

Stopped = fetch.Stopped
FILM = "film.json"
VIDEO_EXT = (".mp4", ".mkv", ".webm", ".mov", ".m4v")


def report_text(meta: dict, clips, errors, warns, notes, target_min: float) -> str:
    tot = _check.total_length(clips)
    lines = [f"Podcast Cut plan: {meta.get('title') or meta.get('id')}",
             f"Episode {meta.get('duration', 0) / 60:.0f} min  ->  cut {tot / 60:.1f} min (target {target_min:g})  "
             f"in {len(clips)} clips", ""]
    lines += [f"NOTE  {n}" for n in notes]
    lines += [f"ERROR {e}" for e in errors]
    lines += [f"WARN  {w}" for w in warns]
    lines.append("")
    for k, c in enumerate(clips, 1):
        txt = c.text if len(c.text) <= 150 else c.text[:110] + " … " + c.text[-35:]
        lines.append(f"{k:>3} {c.role:<8} {clipcsv.fmt_time(c.start)} -> {clipcsv.fmt_time(c.end)} "
                     f"({c.length:5.1f}s) {c.score:5.2f}  {txt}")
    return "\n".join(lines) + "\n"


def has_video(src: str) -> bool:
    return fetch.is_url(src) or Path(src).suffix.lower() in VIDEO_EXT


def plan(src: str, target_min: float = 35.0, clip_csv: Optional[str] = None, captions: bool = False,
         model_size: str = "small", workdir: Optional[Path] = None, channel: str = "", speaker: str = "", shorts: int = 0,
         log: Callable[[str], None] = print, cancel=None) -> dict:
    """Returns {'ok', 'workdir', 'clips_csv', 'report', 'clips', 'errors', 'warnings', 'notes', 'meta', 'length', 'rows',
    'film'}."""
    wd = Path(workdir) if workdir else fetch.workdir_for(src)
    wd.mkdir(parents=True, exist_ok=True)
    media, meta = fetch.get_source(src, wd, video=False, captions=captions, log=log, cancel=cancel)
    words = fetch.get_words(src, media, wd, captions=captions, model_size=model_size, log=log, cancel=cancel)
    if not meta.get("duration"):
        meta["duration"] = words[-1][2] if words else 0.0
    notes = []
    if clip_csv:
        log(f"Using your clip CSV {Path(clip_csv).name} (the picker is skipped)")
        clips = clipcsv.read(Path(clip_csv))
    else:
        fetch._check(cancel)
        log(f"Picking about {target_min:g} min from {meta['duration'] / 60:.0f} min of talk …")
        res = picker.pick(words, target_min=target_min, sponsor=meta.get("sponsor") or ())
        clips, notes = res["clips"], res["notes"]
    errors, warns = _check.check(clips, duration=meta.get("duration", 0.0), target_min=target_min, words=words)
    out_csv = clipcsv.write(clips, wd / "clips.csv")
    rep = report_text(meta, clips, errors, warns, notes, target_min)
    (wd / "plan_report.txt").write_text(rep, encoding="utf-8")
    log(f"Plan: {len(clips)} clips, {_check.total_length(clips) / 60:.1f} min -> {out_csv}")
    for e in errors:
        log(f"ERROR {e}")
    for w in warns[:12]:
        log(f"WARN  {w}")
    film = None
    if not errors:
        vid = has_video(src)
        avoid = recent_library(load_history(), fetch.source_id(src))
        film = director.build(clips, words, has_video=vid, channel=channel, avoid=avoid)
        short_clips = picker.shorts(words, n=shorts, sponsor=meta.get("sponsor") or ()) if shorts else []
        film.update({"source": src, "workdir": str(wd), "media": str(media), "channel": channel, "speaker": speaker,
                     "target_min": target_min, "clips": [c.__dict__ for c in clips], "meta": meta,
                     "shorts": [c.__dict__ for c in short_clips]})
        (wd / FILM).write_text(json.dumps(film, indent=1), encoding="utf-8")
        lib_n = len({s["file"] for s in film["shots"] if s.get("file")})
        log(f"Film: {len(film['shots'])} shots, camera {film['camera_share'] * 100:.0f}% of the time, {len(film['rows'])} "
            f"stock searches for the Visuals tab, {lib_n} mood-library clips"
            + ("" if vid else " (audio-only source: b-roll the whole way)"))
    return {"ok": not errors, "workdir": wd, "clips_csv": out_csv, "report": wd / "plan_report.txt", "clips": clips,
            "errors": errors, "warnings": warns, "notes": notes, "meta": meta, "length": _check.total_length(clips),
            "rows": (film or {}).get("rows", []), "film": film}


def load_film(wd: Path) -> Optional[dict]:
    try:
        return json.loads((Path(wd) / FILM).read_text(encoding="utf-8"))
    except Exception:
        return None


HISTORY = "used_history.json"      # in the mood library folder: the stock clips every earlier video used


def _history_path() -> Path:
    from podcast_cut import library as LIB
    return Path(LIB.library_dir()) / HISTORY


def load_history() -> Dict[str, dict]:
    """{'stock': {"pexels:123": source_id}, 'library': {file: [source ids, newest last]}}"""
    try:
        h = json.loads(_history_path().read_text(encoding="utf-8"))
    except Exception:
        h = {}
    h.setdefault("stock", {})
    h.setdefault("library", {})
    return h


def save_history(h: Dict[str, dict]) -> None:
    p = _history_path()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(h, indent=0), encoding="utf-8")
        os.replace(tmp, p)
    except Exception:
        pass


def recent_library(h: Dict[str, dict], source_id: str, videos: int = 4) -> set:
    """Library clips one of the last few OTHER videos showed (the stand-ins skip them first)."""
    keep = set([i for i in h.get("order", []) if i != source_id][-videos:])
    return {f for f, ids in h.get("library", {}).items() if set(ids) & keep}


BANK_SHARE = 0.6        # at most this share of a video's b-roll comes from the bank; the rest is downloaded new
BANK_RECENT = 1         # bank clips the last other video showed are left out (two videos in a row never share one)


def bank_dir() -> Path:
    from podcast_cut import library as LIB
    return Path(LIB.library_dir()) / "bank"


def load_bank() -> List[dict]:
    """Every stock clip a Motivation video ever downloaded: [{file, query, key, seconds, used: [source ids]}]."""
    try:
        items = json.loads((bank_dir() / "index.json").read_text(encoding="utf-8"))
    except Exception:
        return []
    return [it for it in items if (bank_dir() / it["file"]).is_file()]


def save_bank(items: List[dict]) -> None:
    d = bank_dir()
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / "index.tmp"
    tmp.write_text(json.dumps(items, indent=0), encoding="utf-8")
    os.replace(tmp, d / "index.json")


def _slug(text: str) -> str:
    import re
    return re.sub(r"[^a-z0-9]+", "_", str(text).lower()).strip("_")[:60] or "clip"


def bank_pick(bank: List[dict], rows: List[dict], sid: str, recent: set, share: float = BANK_SHARE) -> Dict[int, dict]:
    """{row: bank item} for up to `share` of the rows, spread through the film (not all at the start): same search,
    never twice in this video, never one the last few other videos showed; long clips first (each row is shown twice)."""
    by_q: Dict[str, List[dict]] = {}
    for it in bank:
        if not (set(it.get("used", [])) & recent):
            by_q.setdefault(it["query"], []).append(it)
    for v in by_q.values():
        v.sort(key=lambda it: (float(it.get("seconds") or 0) < 16, len(it.get("used", []))))
    out: Dict[int, dict] = {}
    taken = set()
    for i, r in enumerate(rows):
        if len(out) >= share * (i + 1):
            continue
        for it in by_q.get(r["stock"], []):
            if it["key"] not in taken:
                taken.add(it["key"])
                out[int(r["scene_no"])] = it
                break
    return out


def fetch_broll(film: dict, wd: Path, log: Callable = print, cancel=None, workers: int = 10) -> Dict[int, str]:
    """The command line's Visuals tab: every b-roll row gets its OWN stock clip (18 s, shown twice: start, then end; ungraded): one search per query,
    a different result for each row that shares it, nothing this video already shows and nothing an earlier video used."""
    from concurrent.futures import ThreadPoolExecutor
    from podcast_cut import library as LIB
    from podcast_cut import stock as ST
    bes = ST.backends(LIB._keys())
    found: Dict[int, str] = {}
    rows = film.get("rows", [])
    if not bes:
        log("No stock keys: b-roll uses the mood-library stand-ins.")
        return found
    sid = fetch.source_id(film.get("source", "")) if film.get("source") else Path(wd).name
    hist = load_history()
    taken = {k for k, v in hist["stock"].items() if v != sid}       # earlier videos' clips
    todo = []
    for r in rows:
        dest = Path(wd) / "broll" / f"row_{int(r['scene_no']):03d}.mp4"
        if dest.is_file() and dest.stat().st_size > 20000:
            found[int(r["scene_no"])] = str(dest)
        else:
            todo.append(r)
    # the bank first: up to BANK_SHARE of the rows reuse clips earlier videos downloaded (no download at all)
    bank = load_bank()
    recent = set([i for i in hist.get("order", []) if i != sid][-BANK_RECENT:])
    picked = bank_pick(bank, todo, sid, recent, share=max(0.0, BANK_SHARE * len(rows) - len(found)) / max(1, len(todo)))
    for n, it in picked.items():
        found[n] = str(bank_dir() / it["file"])
        if sid not in it.setdefault("used", []):
            it["used"].append(sid)
    todo = [r for r in todo if int(r["scene_no"]) not in picked]
    bank_keys = {it["key"] for it in bank}
    taken |= bank_keys                       # never download again what the bank already has
    # one search per query (both sources, 40 results each), shuffled per video so two videos never start alike
    import random
    import zlib
    pools: Dict[str, list] = {}
    for q in dict.fromkeys(r["stock"] for r in todo):
        fetch._check(cancel)
        cands = []
        for be in bes:
            try:
                cands += [(be.name, c) for c in be.search(q, per_page=40) if c.width >= c.height and c.height >= 540]
            except Exception as exc:
                log(f"  {be.name} '{q}': {exc}")
        random.Random(zlib.crc32((sid + q).encode())).shuffle(cands)
        cands.sort(key=lambda x: 0 if float(getattr(x[1], "duration", 0) or 0) >= 20 else 1)   # long enough for two shots
        pools[q] = [x for x in cands if f"{x[0]}:{x[1].asset_id}" not in taken]
    # hand out distinct candidates (a few spares per row in case one fails to download)
    used: set = set()
    plan = []
    for r in todo:
        mine = []
        for be_name, c in pools.get(r["stock"], []):
            k = f"{be_name}:{c.asset_id}"
            if k not in used:
                mine.append((k, c))
            if len(mine) >= 3:
                break
        if mine:
            used.add(mine[0][0])
            plan.append((r, mine))
    lock = __import__("threading").Lock()

    def job(item):
        r, mine = item
        if cancel and cancel():
            return
        for k, c in mine:
            dest = bank_dir() / _slug(r["stock"]) / f"{_slug(k)}.mp4"
            dest.parent.mkdir(parents=True, exist_ok=True)
            with lock:
                if k in found_keys and found_keys[k] != r["scene_no"]:
                    continue
                found_keys[k] = r["scene_no"]
            dur = float(getattr(c, "duration", 0) or 0)
            want = float(r.get("seconds") or 7.0)
            secs = min(want, dur - 1.0) if dur else want
            if secs < 5.0:
                secs = min(want, 7.0)
            start = 0.5 if dur < secs + 4 else min(dur * 0.25, dur - secs - 0.5)   # not always the opening seconds
            try:
                LIB.grab(c.url, dest, start=start, seconds=secs, w=1280, h=720, graded=False)   # kept at 720p: smaller, quicker
                with lock:
                    found[int(r["scene_no"])] = str(dest)
                    hist["stock"][k] = sid
                    bank.append({"file": str(dest.relative_to(bank_dir())), "query": r["stock"], "key": k,
                                 "seconds": secs, "used": [sid]})
                return
            except Exception as exc:
                log(f"  skipped {k}: {str(exc)[-100:]}")
                with lock:
                    found_keys.pop(k, None)

    found_keys: Dict[str, int] = {}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(job, plan))
    fetch._check(cancel)
    hist.setdefault("order", [])
    if sid not in hist["order"]:
        hist["order"].append(sid)
    save_history(hist)
    save_bank(bank)
    miss = len(rows) - len(found)
    log(f"  b-roll: {len(picked)} from the bank, {len(found) - len(picked)} downloaded or already here, of {len(rows)} rows"
        + (f"; {miss} use a mood-library stand-in" if miss else ""))
    return found


def record_library(film: dict, found: Dict[int, str]) -> None:
    """Remember which library stand-ins this video really showed (the next videos skip them first)."""
    sid = fetch.source_id(film.get("source", "")) if film.get("source") else ""
    if not sid:
        return
    h = load_history()
    for s in film.get("shots", []):
        if s.get("kind") in ("broll", "card") and s.get("file") and not (s.get("row") and found.get(int(s["row"]))):
            ids = h["library"].setdefault(s["file"], [])
            if sid not in ids:
                ids.append(sid)
                del ids[:-8]
    save_history(h)


def _camera_spans(film: dict, segs: List[dict]) -> List[tuple]:
    """The source spans whose segment shows the camera at least once (only those are downloaded)."""
    cams = [s for s in film["shots"] if s["kind"] == "camera"]
    out = []
    for g in segs:
        if any(g["src_start"] - 0.05 <= s["src_t"] <= g["src_end"] for s in cams):
            out.append((g["src_start"], g["src_end"]))
    return out


def render(wd: Path, out_path: Path, *, channel: Optional[str] = None, preview: bool = False, found: Optional[Dict[int, str]] = None,
           shorts: bool = True, music: bool = True, progress: Optional[Callable] = None, cancel=None,
           log: Callable = print) -> dict:
    from podcast_cut import render as R, titles as TT
    film = load_film(wd)
    if not film:
        raise RuntimeError("Generate first: there is no planned film in this folder.")
    channel = film.get("channel", "") if channel is None else channel
    src, wd, out_path = film["source"], Path(wd), Path(out_path)
    prog = progress or (lambda f, m="": None)
    spans = _camera_spans(film, film["segments"]) if film.get("has_video") else []
    prog(0.01, "Getting the video sections and the b-roll")
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=2) as ex:      # both at once: they wait on different servers
        fb = ex.submit(fetch_broll, film, wd, log, cancel) if found is None else None
        fs = ex.submit(fetch.fetch_sections, src, wd, spans, log=log, cancel=cancel) if spans else None
        sections = fs.result() if fs else {}
        if fb:
            found = fb.result()
    found = {int(k): v for k, v in (found or {}).items()}
    size = (1280, 720) if preview else (1920, 1080)

    def sub(a, b):
        return lambda f, m="": prog(a + (b - a) * f, m)

    has_shorts = shorts and film.get("shorts")
    res = R.render(film, Path(film["media"]), sections, out_path, channel=channel, found=found, size=size, preview=preview,
                   music=music, progress=sub(0.03, 0.85 if has_shorts else 0.95), cancel=cancel, log=log)
    record_library(film, found)
    clips = [picker.Clip(**{k: v for k, v in c.items() if k in ("role", "start", "end", "text", "score")}) for c in film["clips"]]
    speaker = film.get("speaker") or TT.speaker_from(film.get("meta") or {})
    tl = TT.titles(film.get("meta") or {}, clips, res["seconds"], speaker)
    chs = TT.chapters(film, clips)
    stem = out_path.with_suffix("")
    credits = R.music_credits(res.get("music") or [])
    Path(str(stem) + "_titles.txt").write_text("\n".join(tl) + "\n\nChapters:\n" + TT.chapters_text(chs)
                                               + ("\n\n" + "\n".join(credits) if credits else ""), encoding="utf-8")
    frames = []
    cams = [x for x in film["shots"] if x["kind"] == "camera"]
    for s in cams[::max(1, len(cams) // 40)][:40]:
        for (a, b), (f, f0) in sections.items():
            if a - 0.05 <= s["src_t"] <= b:
                frames.append((f, s["src_t"] - f0 + min(1.0, s["dur"] / 2)))
                break
    words = TT.thumb_words(TT.theme(" ".join(c.text for c in clips)))
    thumb = TT.thumbnail(frames, words, speaker, Path(str(stem) + "_thumbnail.jpg"), wd / "thumb_frames") if frames else None
    shorts_out = []
    if has_shorts:
        words_all = [tuple(w) for w in json.loads((wd / "words.json").read_text())]
        sc = [picker.Clip(**{k: v for k, v in c.items() if k in ("role", "start", "end", "text", "score")}) for c in film["shorts"]]
        sec_s = fetch.fetch_sections(src, wd, [(c.start, c.end) for c in sc], log=log, cancel=cancel) if film.get("has_video") else {}
        for k, c in enumerate(sc, 1):
            sf = director.build([c], words_all, has_video=film.get("has_video", False), seed=100 + k, channel=channel)
            p = Path(f"{stem}_short{k}.mp4")
            R.render(sf, Path(film["media"]), sec_s, p, channel=channel, size=(1080, 1920), preview=preview, short=True,
                     music=music, progress=sub(0.85 + 0.15 * (k - 1) / len(sc), 0.85 + 0.15 * k / len(sc)), cancel=cancel, log=log)
            shorts_out.append(p)
    prog(1.0, "Done")
    log(f"Done: {out_path.name} ({res['seconds'] / 60:.1f} min)" + (f" + {len(shorts_out)} Short(s)" if shorts_out else ""))
    return {"path": out_path, "seconds": res["seconds"], "titles": tl, "chapters": chs, "thumbnail": thumb, "shorts": shorts_out}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Podcast Cut: a long podcast -> a 30-38 min motivation cut over mood b-roll.")
    ap.add_argument("source", help="YouTube link or a local video/audio file")
    ap.add_argument("--minutes", type=float, default=35.0)
    ap.add_argument("--clips", help="your own clip CSV (then nothing is picked)")
    ap.add_argument("--captions", action="store_true", help="use YouTube's automatic captions instead of Whisper (faster)")
    ap.add_argument("--model", default="small", help="Whisper model size")
    ap.add_argument("--workdir", help="work folder (default out/podcast_cut/<video id>)")
    ap.add_argument("--channel", default="", help="channel name for the 'presents' card and the watermark")
    ap.add_argument("--speaker", default="", help="speaker name for the titles (default: from the video title)")
    ap.add_argument("--render", action="store_true", help="render the video after planning")
    ap.add_argument("--preview", action="store_true", help="720p fast render")
    ap.add_argument("--shorts", type=int, default=0, help="also make this many 9:16 Shorts")
    ap.add_argument("--no-music", action="store_true")
    ap.add_argument("--out", help="output mp4")
    a = ap.parse_args(argv)
    res = plan(a.source, target_min=a.minutes, clip_csv=a.clips, captions=a.captions, model_size=a.model,
               workdir=Path(a.workdir) if a.workdir else None, channel=a.channel, speaker=a.speaker, shorts=a.shorts)
    print(Path(res["report"]).read_text(encoding="utf-8"))
    if not res["ok"]:
        return 1
    if a.render:
        out = Path(a.out) if a.out else res["workdir"] / "podcast_cut.mp4"
        render(res["workdir"], out, preview=a.preview, shorts=bool(a.shorts), music=not a.no_music)
        print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
