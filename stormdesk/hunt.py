"""Storm Desk material hunt: real articles, official photos and event footage for one event. No stock, ever.

    python -m stormdesk.hunt event.json            (event.json: see EXAMPLE below; writes <out>/manifest.json + contact.jpg)

Sources (docs/weather/storm_desk_plan.md):
  articles  Google News RSS (public feed) -> each article opened in headless Chrome (stormdesk/pages.mjs): screenshot, text,
            big photos with captions, embedded TikTok / X / YouTube / Facebook clips. Bot-check pages are dropped, never bypassed.
  footage   YouTube uploads of local TV stations (yt-dlp search) + clips embedded in the articles. Copycat channels are skipped.
            Each upload is cut at its own scene changes; talking heads (anchor, reporter, interview) and full-screen text
            are dropped with Apple Vision, so what is kept is the event itself. Near-identical shots across uploads are dropped.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
_CK = Path.home() / "Downloads/Storm Desk/_autopilot" / "yt_cookies.txt"   # user's YouTube sign-in
from typing import Dict, List, Optional

from . import news

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
VISION_PY = "/opt/miniconda3/bin/python"          # has PyObjC Vision (the app venv does not)
FFMPEG, FFPROBE = "ffmpeg", "ffprobe"

STATION = re.compile(r"\b(K[A-Z]{2,3}|W[A-Z]{2,3}|NBC|CBS|ABC|FOX|CNN|AP|Reuters|NewsChannel|News\s?\d+|\d+\s?News|"
                     r"Channel\s?\d+|First Alert|On Your Side|Eyewitness|Action News|Local \d+)\b")
COPYCAT = re.compile(r"disaster watch|global storm desk|weather (system|network|wire|hq|desk)|storm[- ]?(hq|desk|network)|global storm|disaster|breaking weather", re.I)
MAX_SOURCE_S = 600        # a source longer than 10 minutes is a show or a livestream, not a report of the event
SKIP_TITLE = re.compile(r"\b(live|livestream|24/7|compilation|reaction|podcast|full episode|music|game)\b", re.I)
EXAMPLE = {
    "slug": "i64_rockslide",
    "headline": "I-64 closed indefinitely after Afton Mountain rockslide",
    "event_date": "2026-12-15",
    "state": "Virginia",
    "place": "Afton Mountain",
    "must": ["I-64", "Interstate 64", "Afton", "rockslide", "Nelson County"],   # a source must name at least one
    "queries": ["I-64 rockslide Afton Mountain", "Afton Mountain rockslide", "Nelson County rockslide I-64"],
    "footage_words": ["rockslide", "rock", "boulder", "slope", "crash", "truck", "I-64", "Afton"],
}


@dataclass
class Clip:
    path: str
    source: str           # url
    credit: str           # shown on screen
    title: str
    t0: float
    t1: float
    portrait: bool = False
    kind: str = "footage"

    @property
    def dur(self) -> float:
        return round(self.t1 - self.t0, 2)


@dataclass
class Photo:
    path: str
    source: str
    credit: str
    caption: str


@dataclass
class ArticleShot:
    path: str
    url: str
    outlet: str
    title: str
    published: str
    paras: List[str] = field(default_factory=list)


@dataclass
class Manifest:
    event: Dict
    clips: List[Clip] = field(default_factory=list)
    photos: List[Photo] = field(default_factory=list)
    articles: List[ArticleShot] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    def save(self, out: Path) -> Path:
        d = {"event": self.event, "clips": [dict(asdict(c), dur=c.dur) for c in self.clips],
             "photos": [asdict(p) for p in self.photos], "articles": [asdict(a) for a in self.articles], "notes": self.notes,
             "totals": {"clips": len(self.clips), "footage_s": round(sum(c.dur for c in self.clips), 1),
                        "photos": len(self.photos), "articles": len(self.articles)}}
        (out / "manifest.json").write_text(json.dumps(d, indent=1))
        return out / "manifest.json"


# ------------------------------------------------------------------------------------------------------------- helpers
def names_event(text: str, must: List[str]) -> bool:
    t = text.lower()
    return any(w.lower() in t for w in must)


def _get(url: str, dest: Path, timeout: int = 40) -> bool:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": news.UA, "Referer": url})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
        if len(data) < 20000:
            return False
        dest.write_bytes(data)
        return True
    except Exception:
        return False


def media_info(path: Path):
    try:
        r = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration",
                            "-of", "json", str(path)], capture_output=True, text=True, timeout=60)
        j = json.loads(r.stdout)
        s = (j.get("streams") or [{}])[0]
        return float(j["format"]["duration"]), int(s.get("width", 0)), int(s.get("height", 0))
    except Exception:
        return 0.0, 0, 0


def scene_cuts(path: Path) -> List[float]:
    p = subprocess.run([FFMPEG, "-hide_banner", "-nostats", "-i", str(path), "-vf", "scale=320:-2,select='gt(scene,0.28)',showinfo",
                        "-an", "-f", "null", "-"], capture_output=True, text=True, timeout=300)
    return [float(x) for x in re.findall(r"pts_time:([0-9.]+)", p.stderr)]


SHOW_CROP = "crop=iw*0.74:ih*0.74:iw*0.13:ih*0.07"   # what Storm Desk shows of a station upload: no lower third, no corner bugs


def grab(path: Path, t: float, dest: Path, width: int = 640, crop: str = "") -> bool:
    vf = (crop + "," if crop else "") + f"scale={width}:-2"
    subprocess.run([FFMPEG, "-v", "error", "-ss", f"{t:.2f}", "-i", str(path), "-frames:v", "1", "-vf", vf, "-y",
                    str(dest)], capture_output=True, timeout=60)
    return dest.is_file() and dest.stat().st_size > 0


def vision(paths: List[Path]) -> Dict[str, tuple]:
    """path -> (biggest face height share, faces, text area share). Empty when Vision is unavailable."""
    if not paths:
        return {}
    try:
        r = subprocess.run([VISION_PY, str(ROOT / "vision_probe.py"), *map(str, paths)], capture_output=True, text=True, timeout=900)
    except Exception:
        return {}
    out = {}
    for line in r.stdout.splitlines():
        p, b, n, a = line.split("\t")
        out[p] = (float(b), int(n), float(a))
    return out


def drawn_graphic(path: Path) -> bool:
    """A station map / traffic graphic: a few flat colours fill most of the picture (camera footage never does)."""
    import numpy as np
    from PIL import Image
    im = Image.open(path).convert("RGB").resize((320, 180))
    a = np.asarray(im).astype(np.int32) // 16
    _, cnt = np.unique(a[..., 0] * 256 + a[..., 1] * 16 + a[..., 2], return_counts=True)
    # a grey night camera has few colours too, but no colour of its own (a station bar along the top does not count)
    colour = (np.asarray(im.convert("HSV"))[30:150, :, 1] > 120).mean()
    return np.sort(cnt)[::-1][:8].sum() / cnt.sum() > 0.68 and colour > 0.02


def saturated_red(path: Path) -> bool:
    """A station 'BREAKING NEWS' slate: most of the picture is strong red / blue graphic colour."""
    from PIL import Image
    im = Image.open(path).convert("HSV").resize((96, 54))
    px = list(im.getdata())
    strong = sum(1 for h, s_, v in px if s_ > 170 and v > 120 and (h < 12 or h > 240 or 140 < h < 175))
    return strong / len(px) > 0.35


def luma(path: Path) -> float:
    from PIL import Image, ImageStat
    return ImageStat.Stat(Image.open(path).convert("L")).mean[0]


def dhash(path: Path) -> int:
    from PIL import Image
    im = Image.open(path).convert("L").resize((9, 8))
    px = list(im.get_flattened_data()) if hasattr(im, 'get_flattened_data') else list(im.getdata())
    return sum(1 << i for i in range(64) if px[(i // 8) * 9 + i % 8] > px[(i // 8) * 9 + i % 8 + 1])


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


# ------------------------------------------------------------------------------------------------------------- articles
def outlet_name(outlet: str, url: str = "") -> str:
    """'https://www.12onyourside.com' -> '12 On Your Side' style plain names when the feed gives a web address."""
    o = (outlet or "").strip()
    if not re.match(r"https?://|www\.", o):
        return o
    host = re.sub(r"^(https?://)?(www\.)?", "", o).split("/")[0].rsplit(".", 1)[0]
    known = {"12onyourside": "12 On Your Side", "wtvr": "CBS 6 WTVR", "nbc12": "NBC12", "wric": "WRIC 8News",
             "wvir": "29News", "wset": "WSET", "wsls": "WSLS", "wdbj7": "WDBJ7"}
    return known.get(host.lower(), host.upper() if len(host) <= 5 else host.replace("-", " ").title())


def hunt_articles(ev: Dict, out: Path, m: Manifest, limit: int = 14) -> List[dict]:
    items = news.gather(ev["queries"], days=ev.get("days", 5), limit=40)
    items = [a for a in items if names_event(a.title, ev["must"])][:limit]
    m.notes.append(f"articles: {len(items)} in Google News naming the event")
    if not items:
        return []
    work = out / "_work"
    work.mkdir(parents=True, exist_ok=True)
    import time as _t
    fresh = (work / "pages.json").exists() and (work / "items.json").exists() and _t.time() - (work / "pages.json").stat().st_mtime < 3 * 3600
    if fresh:
        items = [news.Article(**a) for a in json.loads((work / "items.json").read_text())]
    (work / "items.json").write_text(json.dumps([a.as_dict() for a in items]))
    want = [{"id": f"a{i:02d}", "url": a.link} for i, a in enumerate(items)]
    same = fresh or ((work / "pages_in.json").exists() and json.loads((work / "pages_in.json").read_text()) == want and (work / "pages.json").exists())
    (work / "pages_in.json").write_text(json.dumps(want))
    if not same:
        r = subprocess.run(["node", str(ROOT / "pages.mjs"), str(work / "pages_in.json"), str(work / "pages.json"), str(out / "articles")],
                           capture_output=True, text=True, timeout=60 * 20, cwd=str(ROOT))
        if r.returncode:
            m.notes.append("page reader error: " + (r.stderr or r.stdout).strip()[-300:].replace("\n", " "))
    try:
        pages = json.loads((work / "pages.json").read_text())
    except (OSError, ValueError):
        m.notes.append("articles: the page reader failed")
        return []
    photo_dir = out / "photos"
    photo_dir.mkdir(exist_ok=True)
    seen_photos = set()
    for a, pg in zip(items, pages):
        if news.is_social(a):                          # an X / Facebook / TikTok post: its video is footage, not an article
            if pg.get("final") and not re.search(r"news\.google\.com|login|consent", pg["final"]):
                pg.setdefault("embeds", []).append(pg["final"])
                m.notes.append(f"social post found: {a.outlet}: {a.title[:60]}")
            continue
        bot = re.search(r"before we continue|captcha|just a moment|are you a robot|access denied|challenge", (pg.get("title", "") + pg.get("final", "")), re.I)
        if pg.get("error") or bot or len(pg.get("paras") or []) < 3 or not news.english(" ".join(pg.get("paras") or [])) \
                or not news.english_title(a.title):
            Path(pg.get("shot") or "/nonexistent").unlink(missing_ok=True)
            m.notes.append(f"article skipped ({'bot check' if bot else 'no text'}): {a.outlet}")
            continue
        if not shot_has_page(Path(pg["shot"])):
            m.notes.append(f"article skipped (blank screenshot): {a.outlet}")
            continue
        m.articles.append(ArticleShot(str(Path(pg["shot"]).resolve()), pg.get("final", ""), outlet_name(a.outlet or pg.get("site", "")), a.title,
                                      a.published, pg.get("paras", [])[:12]))
        for k, im in enumerate(pg.get("imgs") or []):
            key = re.sub(r"[?#].*$", "", im["src"]).rsplit("/", 1)[-1][:60]
            if key in seen_photos:
                continue
            seen_photos.add(key)
            cap = im.get("cap", "")
            credit = ""
            mm = re.search(r"\((?:photo\s*)?(?:courtesy(?: of)?|credit:?|photo:?)\s*([^)]+)\)", cap, re.I) or \
                re.search(r"(?:courtesy(?: of)?|photo by|credit:?)\s+([A-Z][\w .&'-]{2,40})", cap)
            if mm:
                credit = mm.group(1).strip()
            credit = (credit or a.outlet).strip(" /")
            credit = {"VSP": "Virginia State Police", "VDOT": "Virginia Department of Transportation"}.get(credit, credit) + " / photo"
            dest = photo_dir / f"{pg['id']}_{k}.jpg"
            if _get(im["src"], dest):
                m.photos.append(Photo(str(dest.resolve()), pg.get("final", ""), credit, cap[:200]))
    return pages


def black_box(im) -> bool:
    """An article screenshot with an empty video player (a big black rectangle where the page's video never loaded).
    im: greyscale 240x300. Rows with a near-black run over 40 % of the width, below the site header, 6 %+ of the height."""
    w, h = im.size
    px = im.load()
    rows = 0
    for y in range(int(h * 0.08), h):
        run = best = 0
        for x in range(w):
            run = run + 1 if px[x, y] < 22 else 0
            best = max(best, run)
        if best >= 0.4 * w:
            rows += 1
    return rows >= 0.06 * h


def shot_has_page(path: Path) -> bool:
    """A screenshot that shows an article: light page with text, not a blank / dark / unloaded one."""
    from PIL import Image, ImageStat
    try:
        im = Image.open(path).convert("L").resize((240, 300))
    except Exception:
        return False
    st = ImageStat.Stat(im)
    if st.mean[0] < 120 or st.stddev[0] < 25:
        return False
    if black_box(im):
        return False
    v = vision([path])
    return v.get(str(path), (0, 0, 0.0))[2] >= 0.03


# ------------------------------------------------------------------------------------------------------------- footage
def search_youtube(ev: Dict, m: Manifest, per_query: int = 20) -> List[dict]:
    import yt_dlp
    found: Dict[str, dict] = {}
    for q in ev["queries"]:
        try:
            with yt_dlp.YoutubeDL({"extract_flat": True, "quiet": True, "no_warnings": True, "playlistend": per_query,
                                   **({"cookiefile": str(_CK)} if _CK.exists() else {})}) as y:
                info = {"entries": []}
                from urllib.parse import quote_plus
                newest = f"https://www.youtube.com/results?search_query={quote_plus(q)}&sp=CAI%253D"   # sorted by upload date
                for src in (newest, f"ytsearch{per_query}:{q}"):     # newest first, then best match
                    got = y.extract_info(src, download=False) or {}
                    info["entries"] += list(got.get("entries") or [])[:per_query]
        except Exception as exc:  # noqa: BLE001
            m.notes.append(f"youtube search failed for {q!r}: {str(exc)[:80]}")
            continue
        for e in info.get("entries") or []:
            ch, title, dur = e.get("channel") or "", e.get("title") or "", float(e.get("duration") or 0)
            if not e.get("id") or e["id"] in found:
                continue
            if COPYCAT.search(ch) or SKIP_TITLE.search(title) or not STATION.search(ch):
                continue
            if not (15 <= dur <= 420) or not names_event(title, ev["must"]):
                continue
            found[e["id"]] = {"id": e["id"], "url": f"https://www.youtube.com/watch?v={e['id']}", "channel": ch, "title": title, "dur": dur}
    m.notes.append(f"youtube: {len(found)} local-station uploads naming the event")
    return list(found.values())


def download(url: str, dest_dir: Path, m: Manifest, meta: Optional[dict] = None, ev: Optional[Dict] = None) -> Optional[tuple]:
    import yt_dlp
    dest_dir.mkdir(parents=True, exist_ok=True)
    opts = {"outtmpl": str(dest_dir / "%(id)s.%(ext)s"), "format": "bv*[height<=1080]+ba/b[height<=1080]/b",
            "merge_output_format": "mp4", "quiet": True, "no_warnings": True, "noprogress": True, "noplaylist": True,
            "socket_timeout": 30, "retries": 3}
    _ck = Path.home() / "Downloads/Storm Desk/_autopilot" / "yt_cookies.txt"
    if _ck.exists() and ("youtube.com" in url or "youtu.be" in url):
        opts["cookiefile"] = str(_ck)     # the user's own YouTube sign-in, exported from Chrome (chosen 2026-12-26)
    vid = re.search(r"(?:v=|youtu\.be/|shorts/)([\w-]{11})", url)
    if vid:
        cached = dest_dir / f"{vid.group(1)}.info.json"
        files = [p for p in dest_dir.glob(f"{vid.group(1)}.*") if p.suffix in (".mp4", ".mkv", ".webm", ".mov")]
        if cached.exists() and files:
            return max(files, key=lambda p: p.stat().st_size), json.loads(cached.read_text())
        if files and meta:
            return max(files, key=lambda p: p.stat().st_size), {"id": vid.group(1), "title": meta.get("title", ""),
                                                                 "uploader": meta.get("channel", ""), "extractor_key": "Youtube"}
    opts["writeinfojson"] = True
    opts["sleep_interval"], opts["max_sleep_interval"] = 2, 5
    info = {}
    try:
        with yt_dlp.YoutubeDL(opts) as y:
            info = y.extract_info(url, download=False) or {}
            dur = float(info.get("duration") or 0)
            if info.get("is_live") or info.get("was_live") or dur > MAX_SOURCE_S:
                m.notes.append(f"skipped (livestream or {dur / 60:.0f} min long): {url}")
                return None
            if ev and info.get("upload_date") and not in_window(info["upload_date"], ev):
                m.notes.append(f"skipped (posted outside the event days): {str(info.get('title', ''))[:60]}")
                return None
            info = y.process_ie_result(info, download=True) or info
    except Exception as exc:  # noqa: BLE001
        # YouTube refused the file but told us the video's facts (date, title): the app's browser playback capture.
        # Without those facts (a sign-in wall) the date cannot be checked, so the video is skipped.
        if vid and meta and info.get("upload_date"):
            got = capture(vid.group(1), dict(meta, upload_date=info["upload_date"], dur=info.get("duration") or meta.get("dur")),
                          dest_dir, m)
            if got:
                return got
        m.notes.append(f"download failed {url}: {str(exc)[:100]}")
        return None
    files = [p for p in dest_dir.glob(f"{info.get('id')}.*") if p.suffix in (".mp4", ".mkv", ".webm", ".mov")]
    return (max(files, key=lambda p: p.stat().st_size), info) if files else None


def capture(video_id: str, meta: dict, dest_dir: Path, m: Manifest) -> Optional[tuple]:
    """Up to 3 pieces of a report through the app's YouTube browser playback capture (providers/youtube), joined in order."""
    try:
        sys.path.insert(0, str(REPO))
        from providers.youtube.base import VideoCandidate
        from providers.youtube.ytdlp_backend import YtDlpBackend
    except Exception:
        return None
    dur = float(meta.get("dur") or 0) or 90.0
    cand = VideoCandidate(video_id=video_id, url=f"https://www.youtube.com/watch?v={video_id}", title=meta.get("title", ""),
                          channel=meta.get("channel", ""), duration=dur)
    be = YtDlpBackend()
    pieces = []
    for k, start in enumerate([5.0, dur * 0.35, dur * 0.65]):
        if start + 8 > dur:
            continue
        piece = dest_dir / f"{video_id}.cap{k}.mp4"
        try:
            be.download_segment(cand, start, min(25.0, dur - start - 1), piece, log=lambda *_: None)
            if piece.exists() and piece.stat().st_size > 50000:
                pieces.append(piece)
        except Exception:
            continue
    if not pieces:
        return None
    out = dest_dir / f"{video_id}.mp4"
    lst = dest_dir / f"{video_id}.cap.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in pieces))
    r = subprocess.run([FFMPEG, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:v", "libx264", "-preset",
                        "veryfast", "-crf", "18", "-an", str(out)], capture_output=True, timeout=600)
    for p in pieces + [lst]:
        p.unlink(missing_ok=True)
    if r.returncode != 0 or not out.exists():
        return None
    info = {"id": video_id, "title": meta.get("title", ""), "uploader": meta.get("channel", ""), "extractor_key": "Youtube",
            "upload_date": meta.get("upload_date", "")}
    (dest_dir / f"{video_id}.info.json").write_text(json.dumps(info))
    m.notes.append(f"captured in the browser (YouTube refused the download): {meta.get('title', '')[:60]}")
    return out, info


def in_window(upload_date: str, ev: Dict) -> bool:
    if not upload_date:
        return True
    try:
        d = datetime.strptime(upload_date, "%Y%m%d").date()
        e = date.fromisoformat(ev["event_date"])
    except ValueError:
        return True
    return e - timedelta(days=1) <= d <= e + timedelta(days=ev.get("days", 5))


def event_runs(path: Path, frames_dir: Path, tag: str, social: bool = False) -> List[tuple]:
    """(t0, t1, frame) runs of the upload that show the event: talking heads and full-screen text cut out.
    social: an eyewitness post. Its own caption text is fine and nothing is cropped; only selfie talk and black frames go."""
    dur, w, h = media_info(path)
    if dur <= 0:
        return []
    cuts = [0.0] + [c for c in scene_cuts(path) if 0.4 < c < dur - 0.4] + [dur]
    scenes = [(a, z) for a, z in zip(cuts, cuts[1:]) if z - a >= 1.2]
    frames = []
    for i, (a, z) in enumerate(scenes):
        shots = []
        for j, q in enumerate((0.3, 0.75)):          # two looks per scene: a graphic or a face can come in mid-scene
            f = frames_dir / f"{tag}_{i:03d}_{j}.jpg"
            if grab(path, a + (z - a) * q, f, crop=SHOW_CROP if w > h and not social else ""):
                shots.append(f)
        if shots:
            frames.append((a, z, shots))
    v = vision([f for _, _, sh in frames for f in sh])
    keep = []
    for a, z, shots in frames:
        bad = False
        for f in shots:
            big, n, text = v.get(str(f), (0.0, 0, 0.0))
            # anchor desk, weather wall, reporter, interview, split screen: any face that is not tiny; station graphics,
            # maps and text screens; night or near-black frames
            if social:
                if big >= 0.12 or luma(f) < 30 or drawn_graphic(f):
                    bad = True
            elif big >= 0.075 or n >= 2 and big >= 0.05 or text >= 0.05 or luma(f) < 42 or saturated_red(f) or drawn_graphic(f):
                bad = True
        if not bad:
            keep.append((a, z, shots[0]))
    runs: List[list] = []
    for a, z, f in keep:                         # neighbouring kept scenes become one run (the station's own cut stays)
        if runs and a - runs[-1][1] < 0.05 and z - runs[-1][0] <= 30:
            runs[-1][1] = z
        else:
            runs.append([a, z, f])
    return [(round(a, 2), round(min(z, a + 30), 2), f) for a, z, f in runs if z - a >= 2.5]


def hunt_social(ev: Dict, out: Path, m: Manifest, hashes: List[int]) -> float:
    """Eyewitness / storm-chaser posts first (stormdesk/social.py). Returns the seconds of footage they gave."""
    from . import social
    urls = social.read_links(out, ev)
    if not urls:
        m.notes.append("social posts: no links (collect them in Chrome into social_links.txt)")
        return 0.0
    raw, frames = out / "_work" / "social", out / "_work" / "frames"
    got = social.fetch(social.pick(urls, ev, m.notes, in_window, names_event), raw, m.notes)
    total = 0.0
    for path, info in got:
        _, w, h = media_info(path)
        for a, z, f in event_runs(path, frames, "s" + str(info.get("id", path.stem)), social=True):
            hsh = dhash(f)
            if any(hamming(hsh, x) <= 10 for x in hashes):
                continue                               # the same video re-posted by another page
            hashes.append(hsh)
            m.clips.append(Clip(str(path.resolve()), info["_url"], social.credit(info), social.clean_title(info.get("title", ""))[:120],
                                a, z, h > w))
            total += z - a
    m.notes.append(f"social footage: {len(got)} posts downloaded, {total:.0f} s usable")
    return total


def hunt_footage(ev: Dict, out: Path, m: Manifest, pages: List[dict], max_uploads: int = 12) -> None:
    raw, frames = out / "_work" / "raw", out / "_work" / "frames"
    frames.mkdir(parents=True, exist_ok=True)
    hashes: List[int] = []
    got_social = hunt_social(ev, out, m, hashes)
    if got_social >= 120:          # enough eyewitness footage: local TV only as a light top-up (stations claim their clips)
        max_uploads = 3
    cands = search_youtube(ev, m)
    one_video = re.compile(r"tiktok\.com/@[^/]+/video/\d+|(twitter|x)\.com/\w+/status/\d+|youtube\.com/(embed/|watch\?v=|shorts/)[\w-]{11}|"
                           r"youtu\.be/[\w-]{11}|facebook\.com/.+/videos/(?:[^/]+/)?\d{6,}|facebook\.com/(reel|watch/\?v=)\d+|"
                           r"instagram\.com/(p|reel)/[\w-]+|\.mp4(\?|$)")
    embedded = sorted({u for pg in pages for u in (pg.get("embeds") or []) if one_video.search(u)})
    for u in embedded:
        cands.append({"id": "", "url": u, "channel": "", "title": "", "dur": 0})
    m.notes.append(f"embedded clips in articles: {len(embedded)}")
    cands = [c for c in cands if c["id"] == ""] + [c for c in cands if c["id"] != ""]      # clips the articles chose come first
    used, tried = 0, 0
    for c in cands:
        if used >= max_uploads + len(embedded) or tried >= 3 * max_uploads + len(embedded):
            break
        tried += 1
        got = download(c["url"], raw, m, c, ev)
        if not got:
            continue
        path, info = got
        said = " ".join(str(info.get(k) or "") for k in ("title", "description", "fulltitle")) + " " + c.get("title", "")
        if not names_event(said, ev["must"]):
            m.notes.append(f"skipped (does not name the event): {str(info.get('title', ''))[:60]}")
            continue
        if not in_window(info.get("upload_date", ""), ev):
            m.notes.append(f"skipped (posted outside the event days): {info.get('title', '')[:60]}")
            continue
        handle = info.get("uploader") or info.get("channel") or c["channel"] or ""
        site = info.get("extractor_key", "").replace("Youtube", "YouTube").replace("TikTok", "TikTok")
        credit = f"{handle} / {site}" if handle else site
        used += 1
        _, w, h = media_info(path)
        for a, z, f in event_runs(path, frames, info.get("id", path.stem)):
            hsh = dhash(f)
            if any(hamming(hsh, x) <= 10 for x in hashes):
                continue                               # the same shot from another station (pool footage)
            hashes.append(hsh)
            m.clips.append(Clip(str(path.resolve()), c["url"], credit, info.get("title", "")[:120], a, z, h > w))
    m.clips.sort(key=lambda c: -c.dur)


# ------------------------------------------------------------------------------------------------------------- contact sheet
def contact(out: Path, m: Manifest) -> Path:
    from PIL import Image, ImageDraw
    tiles = []
    for c in m.clips[:40]:
        f = out / "_work" / "sheet" / f"{len(tiles):02d}.jpg"
        f.parent.mkdir(parents=True, exist_ok=True)
        if grab(Path(c.path), (c.t0 + c.t1) / 2, f, 384, "" if c.portrait else SHOW_CROP):
            tiles.append((f, f"{c.dur:.0f}s {c.credit[:30]}"))
    for p in m.photos[:12]:
        tiles.append((Path(p.path), f"PHOTO {p.credit[:30]}"))
    for a in m.articles[:8]:
        tiles.append((Path(a.path), f"ARTICLE {a.outlet[:28]}"))
    cols, tw, th = 6, 384, 216
    sheet = Image.new("RGB", (cols * tw, ((len(tiles) + cols - 1) // cols) * (th + 22) or 1), "black")
    d = ImageDraw.Draw(sheet)
    for i, (f, label) in enumerate(tiles):
        try:
            im = Image.open(f).convert("RGB")
            im.thumbnail((tw, th))
        except Exception:
            continue
        x, y = (i % cols) * tw, (i // cols) * (th + 22)
        sheet.paste(im, (x + (tw - im.width) // 2, y))
        d.text((x + 4, y + th + 4), label, fill="white")
    path = out / "contact.jpg"
    sheet.save(path, quality=80)
    return path


def clean_photos(m: Manifest) -> None:
    """Event photos only: no file / stock / archive pictures, no aggregator re-posts, no near-duplicates (same photo, other outlet)."""
    keep, hashes = [], []
    for p in m.photos:
        if not names_event(p.caption, m.event["must"]):
            continue                     # a picture of another story on the same page (no caption naming the place / event)
        if re.search(r"\bfile\b|archive|stock photo|getty|shutterstock|istock|courtesy of the company", p.caption, re.I):
            continue
        if news.JUNK_OUTLET.search(p.credit):
            continue
        if re.search(r"[‹›↗]", p.caption) or len([x for x in p.caption.splitlines() if x.strip()]) >= 3:
            continue                     # a carousel of other stories, not the article's own picture
        try:
            h = dhash(Path(p.path))
        except Exception:
            continue
        if any(hamming(h, x) <= 12 for x in hashes):
            continue
        hashes.append(h)
        keep.append(p)
    # pages also carry pictures of other stories (related-video carousels): drop portraits, press conferences, anchor promos and
    # station graphics the same way as clip scenes
    v = vision([Path(p.path) for p in keep])
    scene = []
    for p in keep:
        big, n, text = v.get(str(Path(p.path)), (0.0, 0, 0.0))
        if big >= 0.12 or n >= 2 and big >= 0.07 or text >= 0.06 or drawn_graphic(Path(p.path)) or saturated_red(Path(p.path)):
            continue
        scene.append(p)
    if len(scene) < len(m.photos):
        m.notes.append(f"photos: {len(m.photos) - len(scene)} dropped (file photo, aggregator, duplicate, people or graphics)")
    m.photos = scene


def run(ev: Dict, out: Path) -> Manifest:
    out.mkdir(parents=True, exist_ok=True)
    m = Manifest(event=ev)
    pages = hunt_articles(ev, out, m)
    clean_photos(m)
    m.articles = [a for a in m.articles if not news.JUNK_OUTLET.search(a.outlet)]
    hunt_footage(ev, out, m, pages)
    m.save(out)
    contact(out, m)
    return m


def main(argv=None) -> int:
    argv = argv or sys.argv[1:]
    ev = json.loads(Path(argv[0]).read_text()) if argv else EXAMPLE
    out = Path(argv[1]) if len(argv) > 1 else REPO / "out" / "stormdesk" / ev["slug"]
    m = run(ev, out)
    print(json.dumps({"clips": len(m.clips), "footage_s": round(sum(c.dur for c in m.clips), 1), "photos": len(m.photos),
                      "articles": len(m.articles)}))
    for n in m.notes:
        print(" -", n)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
