"""War library from DVIDS (dvidshub.net): official military B-roll, clean (no anchors, subtitles or channel logos) and HD.

2026-12-04 owner: our War videos repeat clips because the library is thin (90 of 209 subjects had one clip); a reverse-engineered channel
takes its footage from DVIDS, NATO and MoD sites. This module fills the library from the DVIDS API.

Key        a free DVIDS API key (sign up at api.dvidshub.net): env DVIDS_API_KEY or settings.json "dvids_api_key". Never logged.
Licence    DVIDS media made by the U.S. DoD is public domain unless marked otherwise; credit is requested. Every clip keeps its DVIDS url,
           credit and unit, and footage that DVIDS hosts for other countries is noted as such ('credit' / 'unit' say who made it).

Harvest (one-time, reviewed by eye like friends' batches):
    python -m cinematic_explainer.war.dvids harvest "Challenger 2 tank" [--subject challenger_2_tank] [--videos 6]
    python -m cinematic_explainer.war.dvids gaps [--target 8] [--videos 4]     every real subject with fewer than --target clips, plus WEAPONS
    then look at <library>/_inbox/<batch>/sheet_*.jpg and:  python -m cinematic_explainer.war.library approve <batch> --reject name,name

Live (during Generate, setting war_dvids_live, default 30 searches per video, 0 = off): a search the library has nothing for, or has fewer source videos than rows wanting it, is searched
on DVIDS before YouTube; shots that pass the picture checks go straight into the library (source 'dvids live', reviewed False) and the
row takes one of them. Russian-side rows are never searched here (DVIDS has no Russian footage, and a US tank is no T-90).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

API = "https://api.dvidshub.net"
KEY_SETTING = "dvids_api_key"
LIVE_SETTING = "war_dvids_live"
LIVE_DEFAULT = 30          # 2026-12-04 owner: on demand while making the video; 15 -> 30 on 2026-12-29 (real footage instead of Flow)
TARGET_CLIPS = 8            # a subject with this many real clips no longer needs to repeat within a film (MAX_USES 2, 60 s gap)
SHOTS_PER_VIDEO = 6         # spread over the package: two shots of one upload count as one source in library.plan
SHOT_MIN_S = 3.4            # library.MIN_CLIP_S + the 0.2 s trimmed from each end
SHOT_MAX_S = 10.0
MAX_FILE_MB = 700
UA = "VideoGenerator-WarLibrary/1.0"

# Named things the reverse-engineered channel (and our scripts) keep needing; searched by `gaps` even when the library has no subject yet.
WEAPONS = ["Challenger 2 tank", "Challenger 3 tank", "AS90 howitzer", "Archer howitzer", "RCH 155", "M1 Abrams tank", "Leopard 2 tank",
           "Bradley fighting vehicle", "Stryker", "HIMARS", "M777 howitzer", "Paladin howitzer", "Patriot missile", "NASAMS", "Javelin missile",
           "Stinger missile", "F-16", "F-35", "A-10", "Apache helicopter", "Black Hawk helicopter", "Chinook helicopter", "B-52 bomber",
           "MQ-9 Reaper", "Switchblade drone", "artillery live fire", "tank live fire", "convoy military vehicles", "infantry training trench",
           "destroyer ship", "aircraft carrier", "submarine", "minesweeper ship", "ammunition factory", "artillery shells production"]

_RU = re.compile(r"\b(russian?s?|russia'?s|soviet|kremlin|t-?\d{2}\w*|su-?\d+|mig-?\d+|tu-?\d+|ka-?\d+|iskander|kalibr|wagner|shahed|geran)\b", re.I)
_STOP = {"the", "a", "an", "of", "in", "on", "at", "to", "for", "and", "or", "with", "from", "by", "footage", "video", "clip", "b-roll", "broll",
         "military", "news", "ai"}


# ---- API ----------------------------------------------------------------------------------------------------------------------------
def api_key(settings: Optional[Dict[str, Any]] = None) -> str:
    k = os.environ.get("DVIDS_API_KEY") or str((settings or {}).get(KEY_SETTING) or "")
    if k:
        return k.strip()
    root = Path(__file__).resolve().parents[2]
    for p in (root / "settings.json", Path.home() / ".videogen" / "settings.json"):
        try:
            k = str(json.loads(p.read_text(encoding="utf-8")).get(KEY_SETTING) or "")
        except (OSError, ValueError):
            continue
        if k:
            return k.strip()
    return ""


def _get(path: str, params: Sequence[Tuple[str, Any]], key: str, timeout: float = 30.0) -> Dict[str, Any]:
    q = urllib.parse.urlencode(list(params) + [("api_key", key)])
    req = urllib.request.Request(f"{API}{path}?{q}", headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def search(query: str, key: str, n: int = 20, page: int = 1) -> List[Dict[str, Any]]:
    """B-roll videos only (no interviews, newscasts, briefings), HD, landscape, longest first among the relevant."""
    params = [("q", query), ("type", "video"), ("category[]", "B-Roll"), ("hd", 1), ("aspect_ratio", "16:9"),
              ("max_results", max(1, min(50, n))), ("page", page), ("sort", "score")]
    try:
        return list(_get("/search", params, key).get("results") or [])
    except Exception:  # noqa: BLE001 - a failed search leaves the subject as it was
        return []


def asset(asset_id: str, key: str) -> Dict[str, Any]:
    try:
        return dict(_get("/asset", [("id", asset_id)], key).get("results") or {})
    except Exception:  # noqa: BLE001
        return {}


def best_file(files: Sequence[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The 1080p (else 720p) mp4 with the highest bitrate that is not a huge master: <= 1080 high, <= MAX_FILE_MB."""
    ok = [f for f in files or [] if str(f.get("src") or "").endswith(".mp4") and 720 <= int(f.get("height") or 0) <= 1080
          and int(f.get("width") or 0) > int(f.get("height") or 0) and int(f.get("size") or 0) <= MAX_FILE_MB * 1_000_000]
    return max(ok, key=lambda f: (int(f.get("height") or 0), int(f.get("bitrate") or 0)), default=None)


def proxy_file(files: Sequence[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The smallest mp4 rendition (DVIDS keeps a ~300 kbps one): the shot changes are found in it, not in the HD file."""
    ok = [f for f in files or [] if str(f.get("src") or "").endswith(".mp4") and int(f.get("size") or 0) > 0]
    return min(ok, key=lambda f: int(f.get("size") or 0), default=None)


# ---- what a result shows ---------------------------------------------------------------------------------------------------------
def _words(text: str) -> List[str]:
    return [w for w in re.findall(r"[a-z0-9][a-z0-9\-]*", str(text or "").lower()) if w not in _STOP]


def russian_side(query: str) -> bool:
    return bool(_RU.search(str(query or "")))


def fits(query: str, result: Dict[str, Any]) -> bool:
    """A DVIDS result shows the query's thing: every name-like word (has a digit, or is capitalised in the query) and at least two plain
    words (all of them when there are fewer) are in its title, keywords or description."""
    text = " ".join(str(result.get(k) or "") for k in ("title", "keywords", "description", "short_description")).lower()
    have = set(_words(text))
    title = str(result.get("title") or "").lower()
    names = [w for w in str(query).split() if re.search(r"\d", w) or (w[:1].isupper() and w.lower() not in _STOP)]
    names = [w.lower().strip(",.") for w in names]
    # 2026-12-04 live test: 'HIMARS' found a BM-21 package and 'Leopard 2' an Abrams one, because their descriptions named the other
    # weapon. A name must be in the TITLE (whole word): what the package is about, not what its text mentions.
    if any(not re.search(rf"(?<![a-z0-9]){re.escape(n)}(?![a-z0-9])", title) for n in names):
        return False
    plain = [w for w in _words(query) if w not in names]
    shared = sum(1 for w in plain if w in have or w.rstrip("s") in have or w + "s" in have)
    return shared >= min(2, len(plain))


def subject_for(query: str) -> str:
    """'Challenger 2 tank' -> 'challenger_2_tank'; a trailing single digit gets '_x' so library._subject_of never reads it as a batch marker."""
    s = re.sub(r"[^a-z0-9]+", "_", str(query).lower()).strip("_")
    return s + "_x" if re.search(r"_\d$", s) else s


# ---- cutting a package into shots --------------------------------------------------------------------------------------------------
def scene_cuts(path: Path, threshold: float = 0.3) -> List[float]:
    """Seconds where the package cuts to another shot (ffmpeg scene score on a 320 px proxy)."""
    try:
        r = subprocess.run(["ffmpeg", "-v", "info", "-i", str(path), "-an", "-vf", f"scale=320:-2,select='gt(scene,{threshold})',showinfo",
                            "-f", "null", "-"], capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired:
        return []
    return sorted({round(float(m), 2) for m in re.findall(r"pts_time:([0-9.]+)", r.stderr or "")})


def shots(cuts: Sequence[float], seconds: float, start: float = 0.0, most: int = SHOTS_PER_VIDEO) -> List[Tuple[float, float]]:
    """Up to `most` shots (t0, t1) long enough to use, spread over the whole package (not the first minute only), each trimmed 0.2 s at
    both ends and cut to SHOT_MAX_S from its middle. The slate / title before `start` (DVIDS time_start) is skipped."""
    edges = [max(0.0, start)] + [c for c in cuts if c > start + 0.1 and c < seconds - 0.1] + [seconds]
    spans = []
    for a, b in zip(edges, edges[1:]):
        a2, b2 = a + 0.2, b - 0.2
        if b2 - a2 >= SHOT_MIN_S - 0.4:
            if b2 - a2 > SHOT_MAX_S:
                mid = (a2 + b2) / 2
                a2, b2 = mid - SHOT_MAX_S / 2, mid + SHOT_MAX_S / 2
            spans.append((round(a2, 2), round(b2, 2)))
    if len(spans) <= most:
        return spans
    step = len(spans) / most
    return [spans[int(i * step)] for i in range(most)]


def cut(src: Any, t0: float, t1: float, dest: Path) -> bool:
    """One shot into dest. src is a file or the HD file's URL: ffmpeg then reads only the bytes of those seconds (DVIDS' CloudFront serves
    byte ranges), so a 10 s shot costs ~5 MB instead of the whole 300-700 MB package."""
    net = ["-reconnect", "1", "-reconnect_on_network_error", "1", "-reconnect_delay_max", "5", "-rw_timeout", "30000000"] \
        if str(src).startswith("http") else []
    try:
        r = subprocess.run(["ffmpeg", "-y", "-v", "error", *net, "-ss", f"{t0:.2f}", "-i", str(src), "-t", f"{t1 - t0:.2f}",
                            "-vf", "scale='min(1920,iw)':-2", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(dest)], capture_output=True, timeout=600)
    except subprocess.TimeoutExpired:
        return False
    return r.returncode == 0 and dest.is_file() and dest.stat().st_size > 10_000


def boxed(path: Path) -> bool:
    """True when the picture sits inside black bars (a small video inside the frame: live test 'BM-21' shot): ffmpeg cropdetect over the
    middle of the shot finds less than 85 % of the width or height in use."""
    try:
        r = subprocess.run(["ffmpeg", "-v", "info", "-ss", "1", "-i", str(path), "-t", "3", "-vf", "cropdetect=24:2:0", "-an", "-f", "null", "-"],
                           capture_output=True, text=True, timeout=120)
        crops = re.findall(r"crop=(\d+):(\d+):\d+:\d+", r.stderr or "")
        size = re.search(r"Stream.*Video.*?, (\d{3,4})x(\d{3,4})", r.stderr or "")
    except subprocess.TimeoutExpired:
        return False
    if not crops or not size:
        return False
    w, h = int(crops[-1][0]), int(crops[-1][1])
    W, H = int(size.group(1)), int(size.group(2))
    return w < 0.85 * W or h < 0.85 * H


def download(url: str, dest: Path, timeout: float = 900.0) -> bool:
    tmp = dest.with_suffix(".part")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as fh:
            t_end = time.time() + timeout
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                fh.write(chunk)
                if time.time() > t_end:
                    raise TimeoutError("download too slow")
        tmp.replace(dest)
        return True
    except Exception:  # noqa: BLE001
        tmp.unlink(missing_ok=True)
        return False


# ---- one query -> shots --------------------------------------------------------------------------------------------------------------
def _credit(a: Dict[str, Any]) -> str:
    c = a.get("credit")
    if isinstance(c, list):
        return ", ".join(" ".join(x for x in (str(p.get("rank") or ""), str(p.get("name") or "")) if x) for p in c if isinstance(p, dict))
    return str(c or "")


def fetch_query(query: str, out_dir: Path, key: str, subject: str = "", videos: int = 4, have_urls: Sequence[str] = (),
                log: Callable[[str], None] = print) -> List[Dict[str, Any]]:
    """Cut shots of up to `videos` fitting DVIDS B-roll packages into out_dir. Returns one item per shot (file + where it came from)."""
    subject = subject or subject_for(query)
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = out_dir / "_src"
    tmp_dir.mkdir(exist_ok=True)
    seen = set(have_urls)
    items: List[Dict[str, Any]] = []
    used = 0
    names = " ".join(w for w in str(query).split() if re.search(r"\d", w) or (w[:1].isupper() and w.lower() not in _STOP))
    results = search(query, key, n=30)
    if names and names != query and not any(fits(query, r) for r in results):
        results = search(names, key, n=30)          # DVIDS ANDs every word: 'HIMARS launcher firing' finds nothing, 'HIMARS' finds packages
    for res in results:
        if used >= videos:
            break
        if not (fits(query, res) or (names and fits(names, res))) or str(res.get("url") or "") in seen:
            continue
        a = asset(str(res.get("id") or ""), key)
        f = best_file(a.get("files") or [])
        if not f:
            continue
        vid = str(res.get("id") or "").split(":")[-1]
        px = proxy_file(a.get("files") or [])
        small = bool(px and int(px.get("size") or 0) < int(f.get("size") or 0) // 3)
        src = tmp_dir / f"dvids_{vid}{'_proxy' if small else ''}.mp4"
        log(f"  DVIDS {vid}: {str(a.get('title') or '')[:70]} ({int(f.get('height') or 0)}p; reading "
            f"{int((px if small else f).get('size') or 0) // 1_000_000} MB {'proxy' if small else 'file'})")
        if not src.is_file() and not download(str((px if small else f)["src"]), src):
            log(f"  DVIDS {vid}: download failed")
            continue
        secs = float(a.get("duration") or 0) or _seconds(src)
        spans = shots(scene_cuts(src), secs, float(a.get("time_start") or 0.0))
        loc = a.get("location") if isinstance(a.get("location"), dict) else {}
        hd = str(f["src"]) if small else src
        dests = [out_dir / f"{subject}__dv{vid}_{k:02d}.mp4" for k in range(1, len(spans) + 1)]
        with ThreadPoolExecutor(max_workers=3) as pool:          # three shots fetched at once
            done = list(pool.map(lambda sd: cut(hd, sd[0][0], sd[0][1], sd[1]), zip(spans, dests)))
        n0 = len(items)
        for (t0, t1), dest, ok in zip(spans, dests, done):
            if ok and boxed(dest):
                log(f"  dropped {dest.stem}: black bars around a small picture")
                dest.unlink(missing_ok=True)
                ok = False
            if ok:
                items.append({"raw": dest.name, "name": dest.stem, "subject": subject, "url": str(a.get("url") or res.get("url") or ""),
                              "title": str(a.get("title") or ""), "channel": str(a.get("unit_name") or "DVIDS"), "credit": _credit(a),
                              "upload_date": str(a.get("date") or "")[:10], "country": str(loc.get("country") or ""),
                              "words": " ".join(dict.fromkeys(_words(query))), "t0": t0, "t1": t1, "ai_generated": False})
        if len(items) > n0:
            used += 1
            seen.add(str(a.get("url") or ""))
        src.unlink(missing_ok=True)
    shutil.rmtree(tmp_dir, ignore_errors=True)
    return items


def _seconds(path: Path) -> float:
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                           capture_output=True, text=True, timeout=60)
        return float((r.stdout or "0").strip() or 0)
    except (subprocess.TimeoutExpired, ValueError):
        return 0.0


# ---- harvest into an inbox batch (reviewed by eye, then library.approve) -----------------------------------------------------------
def _index(lib: Path) -> Dict[str, Any]:
    try:
        return json.loads((lib / "index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"version": 1, "clips": []}


def harvest(queries: Sequence[Tuple[str, str]], lib: Optional[Path] = None, videos: int = 4, batch: str = "",
            log: Callable[[str], None] = print) -> Optional[Path]:
    """[(query, subject)] -> <library>/_inbox/<batch>/ with raw shots, pending.json and contact sheets, exactly like a friend batch."""
    from . import library as L

    key = api_key()
    if not key:
        log("No DVIDS API key: sign up free at https://api.dvidshub.net, then put it in settings.json as \"dvids_api_key\" "
            "(or the DVIDS_API_KEY environment variable).")
        return None
    lib = Path(lib) if lib else L.root()
    batch = batch or time.strftime("dvids_%Y%m%d_%H%M")
    box = lib / "_inbox" / batch
    raw = box / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    have = [str(c.get("url") or "") for c in _index(lib).get("clips") or [] if "dvidshub" in str(c.get("url") or "")]
    pending: List[Dict[str, Any]] = []
    ok_files: List[Tuple[str, Path]] = []
    for q, subject in queries:
        if russian_side(q):
            log(f"skip '{q}': Russian side, DVIDS has no such footage")
            continue
        log(f"DVIDS: {q} -> {subject}")
        for it in fetch_query(q, raw, key, subject, videos=videos, have_urls=have, log=log):
            p = raw / it["raw"]
            chk = L.check_clip(p)
            it.update(chk, source=f"DVIDS {it['credit'] or it['channel']}".strip())
            pending.append(it)
            if chk["ok"]:
                ok_files.append((it["name"], p))
            else:
                log(f"  dropped {it['name']}: {chk['why']}")
                p.unlink(missing_ok=True)
        have += [it["url"] for it in pending]
    sheets = []
    for k in range(0, len(ok_files), 12):
        s = L._sheet(ok_files[k:k + 12], box / f"sheet_{k // 12 + 1:02d}.jpg")
        if s:
            sheets.append(s.name)
    (box / "pending.json").write_text(json.dumps({"source": "DVIDS", "clips": pending, "sheets": sheets}, indent=1, ensure_ascii=False),
                                      encoding="utf-8")
    log(f"{len(ok_files)} of {len(pending)} DVIDS shots passed the picture checks. Look at {box}/sheet_*.jpg, then: "
        f"python -m cinematic_explainer.war.library approve {batch} --reject name,name")
    return box


def gap_queries(lib: Optional[Path] = None, target: int = TARGET_CLIPS) -> List[Tuple[str, str]]:
    """Every real subject (an AI subject counts as its real name) with fewer than `target` real clips, then WEAPONS not yet that deep."""
    from . import library as L

    lib = Path(lib) if lib else L.root()
    real: Dict[str, int] = {}
    words: Dict[str, str] = {}
    for c in _index(lib).get("clips") or []:
        s = re.sub(r"^ai_", "", str(c.get("subject") or ""))
        if not s:
            continue
        real[s] = real.get(s, 0) + (0 if c.get("ai_generated") else 1)
        if not c.get("ai_generated") and c.get("words"):
            words.setdefault(s, str(c["words"]))
    out: List[Tuple[str, str]] = []
    for s, n in sorted(real.items(), key=lambda kv: kv[1]):
        q = words.get(s) or s.replace("_", " ")
        if n < target and not russian_side(q) and not russian_side(s.replace("_", " ")):
            out.append((" ".join(q.split()[:4]), s))
    for w in WEAPONS:
        s = subject_for(w)
        if real.get(s, 0) < target and all(s != x for _, x in out):
            out.append((w, s))
    return out


# ---- live: during Generate, before YouTube ------------------------------------------------------------------------------------------
def live_cap(settings: Optional[Dict[str, Any]]) -> int:
    try:
        return max(0, int((settings or {}).get(LIVE_SETTING, LIVE_DEFAULT)))
    except (TypeError, ValueError):
        return LIVE_DEFAULT


def live_fill(queries: Sequence[str], lib: Path, settings: Optional[Dict[str, Any]] = None, log: Callable[[str], None] = lambda m: None,
              videos: int = 2) -> int:
    """Shots for searches the library has nothing for go straight into the library (picture checks only; source 'dvids live',
    reviewed False so a later look can drop them). Returns the number of clips added. No key / setting 0 / no network: 0, nothing changes."""
    from . import library as L

    cap = live_cap(settings)
    key = api_key(settings)
    todo = [q for q in dict.fromkeys(q.strip() for q in queries if q and q.strip()) if not russian_side(q)][:cap]
    if not key or not todo:
        return 0
    lib = Path(lib)
    idx_path = lib / "index.json"
    index = _index(lib)
    have = [str(c.get("url") or "") for c in index.get("clips") or [] if "dvidshub" in str(c.get("url") or "")]
    stage = lib / "_inbox" / "_dvids_live"
    added = 0
    def one(q: str) -> Tuple[str, List[Dict[str, Any]]]:
        try:
            return q, fetch_query(q, stage / subject_for(q), key, subject_for(q), videos=videos, have_urls=have, log=log)
        except Exception as exc:  # noqa: BLE001 - a failed live search leaves the row to YouTube
            log(f"DVIDS live '{q}': {type(exc).__name__}")
            return q, []
    with ThreadPoolExecutor(max_workers=3) as pool:              # three searches at once; the index is written here, on one thread
        results = list(pool.map(one, todo))
    for q, items in results:
        subject = subject_for(q)
        folder = stage / subject
        taken = set(have)                                          # packages earlier searches already filed (shots of one package all go)
        for it in items:
            p = folder / it["raw"]
            if it["url"] in taken:                                 # two searches found the same package
                continue
            chk = L.check_clip(p)
            if not chk["ok"]:
                p.unlink(missing_ok=True)
                continue
            sub = lib / subject
            sub.mkdir(parents=True, exist_ok=True)
            dest = sub / p.name
            shutil.move(str(p), dest)
            index.setdefault("clips", []).append({
                "file": f"{subject}/{dest.name}", "subject": subject, "words": it["words"], "seconds": chk["seconds"], "usable_s": chk["usable_s"],
                "size": chk["size"], "title": it["title"], "channel": it["channel"], "credit": it["credit"], "url": it["url"],
                "upload_date": it["upload_date"], "ai_generated": False, "added": time.strftime("%Y-%m-%d"), "source": "dvids live",
                "reviewed": False, "uses": 0, "note": ""})
            have.append(it["url"])
            added += 1
        log(f"DVIDS live '{q}': {sum(1 for it in items if (lib / subject / it['raw']).is_file())} clips added")
    if added:
        tmp = idx_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(index, indent=1, ensure_ascii=False), encoding="utf-8")
        tmp.replace(idx_path)
    shutil.rmtree(stage, ignore_errors=True)
    return added


# ---- CLI -------------------------------------------------------------------------------------------------------------------------
def _opt(argv: List[str], name: str, default: str = "") -> str:
    return argv[argv.index(name) + 1] if name in argv and len(argv) > argv.index(name) + 1 else default


def main(argv: List[str]) -> int:
    if len(argv) >= 2 and argv[0] == "harvest":
        q = argv[1]
        return 0 if harvest([(q, _opt(argv, "--subject") or subject_for(q))], videos=int(_opt(argv, "--videos", "6"))) else 1
    if argv and argv[0] == "gaps":
        qs = gap_queries(target=int(_opt(argv, "--target", str(TARGET_CLIPS))))
        lim = int(_opt(argv, "--limit", "0") or 0)
        qs = qs[:lim] if lim > 0 else qs
        print(f"{len(qs)} subjects to search on DVIDS")
        if "--list" in argv:
            for q, s in qs:
                print(f"  {s}: {q}")
            return 0
        return 0 if harvest(qs, videos=int(_opt(argv, "--videos", "4"))) else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
