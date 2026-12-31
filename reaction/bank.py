"""The clip bank: creators per niche, their newest TikToks pulled automatically, Instagram / any links added by hand,
every clip transcribed (Whisper, Apple GPU when there is one), tagged by topic and given its best 8-25 s windows.

Folder: out/reaction_bank/
    bank.sqlite             creators + clips
    clips/<platform>/<id>.mp4, <id>.words.json

Nothing is downloaded twice: a clip's id is checked before any download. No Gemini anywhere.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional

from reaction import peaks, tools, topics

ROOT = Path(__file__).resolve().parents[1]
BANK = tools.data_dir()
CREATORS_FILE = Path(__file__).with_name("creators.json")
LogFn = Callable[[str], None]

FORMAT = "bv*[height<=1920][ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b"
MAX_CLIP_S = 240          # longer uploads are lives / podcasts, not reaction clips

SCHEMA = """
CREATE TABLE IF NOT EXISTS creators(
    platform TEXT, handle TEXT, niche TEXT, source TEXT, added REAL, last_pull REAL DEFAULT 0,
    clips INTEGER DEFAULT 0, PRIMARY KEY(platform, handle));
CREATE TABLE IF NOT EXISTS clips(
    id TEXT PRIMARY KEY, platform TEXT, url TEXT, handle TEXT, niche TEXT, caption TEXT, duration REAL,
    upload_date TEXT, views INTEGER, likes INTEGER, comments INTEGER, width INTEGER, height INTEGER,
    path TEXT, words TEXT, transcript TEXT, topics TEXT, peaks TEXT, peak_score REAL DEFAULT 0,
    status TEXT DEFAULT 'new', error TEXT, added REAL, used_in TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS clips_status ON clips(status);
"""


# ---------------------------------------------------------------- database
def db(path: Path = BANK / "bank.sqlite") -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path), timeout=30)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    cols = {r[1] for r in con.execute("PRAGMA table_info(clips)")}
    if "review" not in cols:          # Claude's read of the transcript: {"keep", "kind", "story", "topic", "start", "end"}
        con.execute("ALTER TABLE clips ADD COLUMN review TEXT DEFAULT ''")
        con.commit()
    return con


def platform_of(url: str) -> str:
    u = url.lower()
    for p in ("tiktok", "instagram", "youtube", "facebook", "twitter", "x.com"):
        if p in u:
            return "youtube" if p == "youtube" else ("x" if p in ("twitter", "x.com") else p)
    return "web"


def clip_id(url: str) -> str:
    """Stable id from the link alone, so a known clip is skipped before anything is fetched."""
    pats = [r"tiktok\.com/@[^/]+/(?:video|photo)/(\d+)", r"instagram\.com/(?:reel|reels|p|tv)/([A-Za-z0-9_-]+)",
            r"(?:v=|youtu\.be/|/shorts/)([A-Za-z0-9_-]{11})"]
    for p in pats:
        m = re.search(p, url)
        if m:
            return f"{platform_of(url)}_{m.group(1)}"
    return "web_" + re.sub(r"[^A-Za-z0-9]+", "_", url)[-60:]


# ---------------------------------------------------------------- creators
def load_creator_file() -> Dict[str, List[dict]]:
    if CREATORS_FILE.exists():
        return json.loads(CREATORS_FILE.read_text(encoding="utf-8"))
    return {}


def sync_creators(con: sqlite3.Connection) -> int:
    """Creators listed in reaction/creators.json go into the bank (the file is the hand-edited list)."""
    n = 0
    for niche, items in load_creator_file().items():
        for c in items:
            n += add_creator(con, c["handle"], niche, c.get("platform", "tiktok"), c.get("source", "file"))
    return n


def add_creator(con, handle: str, niche: str, platform: str = "tiktok", source: str = "manual") -> int:
    handle = handle.strip().lstrip("@")
    if not handle:
        return 0
    cur = con.execute("INSERT OR IGNORE INTO creators(platform, handle, niche, source, added) VALUES(?,?,?,?,?)",
                      (platform, handle, niche, source, time.time()))
    con.commit()
    return cur.rowcount


_FILE_LOCK = threading.Lock()


def save_creator_file(con) -> None:
    """Write the bank's creators back to reaction/creators.json, so new ones (seeded, found) survive a fresh bank."""
    out: Dict[str, List[dict]] = {}
    for r in con.execute("SELECT * FROM creators ORDER BY niche, handle"):
        out.setdefault(r["niche"], []).append({"platform": r["platform"], "handle": r["handle"], "source": r["source"]})
    # the installed app cannot write into itself: there the list is kept beside the bank
    own = getattr(sys, "frozen", False) or os.environ.get("REACTION_BANK")
    target = BANK / "creators.json" if own else CREATORS_FILE
    with _FILE_LOCK:                 # clips arrive several at a time; a half-written list would lose every creator
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
        tmp.replace(target)


# ---------------------------------------------------------------- downloading
def _ydl_opts(dest: Path, cookies_browser: Optional[str]) -> dict:
    o = {"outtmpl": str(dest / "%(id)s.%(ext)s"), "format": FORMAT, "merge_output_format": "mp4",
         "quiet": True, "no_warnings": True, "noprogress": True, "noplaylist": True, "socket_timeout": 30,
         "retries": 3, "match_filter": None}
    if cookies_browser:
        o["cookiesfrombrowser"] = (cookies_browser,)
    return o


_version = tools.version


def _newer_cli() -> str:
    """A yt-dlp program on this computer newer than the bundled library, or ''. TikTok changes its pages often, and
    the library in the app's Python can be too old to read them."""
    from yt_dlp.version import __version__ as lib
    exe = tools.ytdlp()
    return exe if exe and tools._FOUND.get("version", ()) > _version(lib) else ""


def _cli_fetch(exe: str, url: str, dest: Path, cookies_browser: Optional[str]) -> dict:
    """The library's two steps (read the info, then download) with the yt-dlp program. Too-long clips aren't fetched."""
    base = [exe, "-q", "--no-warnings", "--no-playlist", "--socket-timeout", "30", "--retries", "3", "-f", FORMAT]
    if cookies_browser:
        base += ["--cookies-from-browser", cookies_browser]
    r = subprocess.run(base + ["-J", url], capture_output=True, text=True, timeout=90)
    if r.returncode or not r.stdout.strip():
        raise RuntimeError((r.stderr or "no info").strip()[-250:])
    info = json.loads(r.stdout)
    if float(info.get("duration") or 0) <= MAX_CLIP_S:
        r = subprocess.run(base + ["--merge-output-format", "mp4", "-o", str(dest / "%(id)s.%(ext)s"), url],
                           capture_output=True, text=True, timeout=300)
        if r.returncode:
            raise RuntimeError(r.stderr.strip()[-250:])
    return info


def list_creator(handle: str, platform: str = "tiktok", limit: int = 15, log: LogFn = print) -> List[str]:
    """Newest video links on a creator's page (TikTok works; Instagram profile listing is broken in yt-dlp)."""
    import yt_dlp
    if platform != "tiktok":
        log(f"  {platform} profile listing isn't supported; add @{handle}'s links by hand or by browser search")
        return []
    url = f"https://www.tiktok.com/@{handle}"
    exe = _newer_cli()
    if exe:
        try:
            r = subprocess.run([exe, "-q", "--no-warnings", "--flat-playlist", "--playlist-end", str(limit),
                                "--socket-timeout", "30", "--print", "url", url], capture_output=True, text=True, timeout=120)
        except subprocess.SubprocessError as exc:
            log(f"  @{handle}: listing failed ({str(exc)[:120]})")
            return []
        found = [u for u in r.stdout.split() if "/video/" in u]
        if not found and r.returncode:
            log(f"  @{handle}: listing failed ({r.stderr.strip()[-160:]})")
        return found
    opts = {"extract_flat": True, "playlistend": limit, "quiet": True, "no_warnings": True, "socket_timeout": 30}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False) or {}
    except Exception as exc:  # noqa: BLE001 - one bad creator must not stop the pull
        log(f"  @{handle}: listing failed ({str(exc)[:120]})")
        return []
    links = []
    for e in info.get("entries") or []:
        u = e.get("url") or e.get("webpage_url") or ""
        if "/video/" in u:
            links.append(u)
    return links


def download_clip(con, url: str, niche: str = "", handle: str = "", cookies_browser: Optional[str] = None,
                  log: LogFn = print) -> Optional[str]:
    """Download one clip into the bank. Returns its id, or None when skipped / failed."""
    import yt_dlp
    cid = clip_id(url)
    if con.execute("SELECT 1 FROM clips WHERE id=? AND status<>'failed'", (cid,)).fetchone():
        return None                    # a failed one has no file, so asking for it again tries again
    plat = platform_of(url)
    dest = BANK / "clips" / plat
    dest.mkdir(parents=True, exist_ok=True)
    if plat == "instagram" and not cookies_browser:
        cookies_browser = "chrome"     # Instagram serves reels only to a signed-in browser session
    exe = _newer_cli() if plat == "tiktok" else ""
    try:
        if exe:
            info = _cli_fetch(exe, url, dest, cookies_browser)
        else:
            with yt_dlp.YoutubeDL(_ydl_opts(dest, cookies_browser)) as ydl:
                info = ydl.extract_info(url, download=False) or {}
                if float(info.get("duration") or 0) <= MAX_CLIP_S:
                    info = ydl.process_ie_result(info, download=True)
        dur = float(info.get("duration") or 0)
        if dur > MAX_CLIP_S:
            con.execute("INSERT OR REPLACE INTO clips(id, platform, url, niche, status, error, added) "
                        "VALUES(?,?,?,?,?,?,?)",
                        (cid, plat, url, niche, "skipped", f"too long ({dur:.0f}s)", time.time()))
            con.commit()
            return None
    except Exception as exc:  # noqa: BLE001
        con.execute("INSERT OR REPLACE INTO clips(id, platform, url, niche, status, error, added) VALUES(?,?,?,?,?,?,?)",
                    (cid, plat, url, niche, "failed", str(exc)[:300], time.time()))
        con.commit()
        log(f"  failed {url}: {str(exc)[:120]}")
        return None
    files = sorted(dest.glob(f"{info.get('id')}.*"), key=lambda p: p.stat().st_size, reverse=True)
    files = [p for p in files if p.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov")]
    if not files:
        log(f"  no video in {url} (a photo post, or taken down)")
        return None
    m = re.search(r"tiktok\.com/@([^/?]+)/", url)
    handle = handle or (m.group(1) if m else "")       # yt-dlp's uploader_id is a number now; credits need the @name
    caption = " ".join(x for x in [info.get("title") or "", info.get("description") or "",
                                   " ".join("#" + t for t in (info.get("tags") or []))] if x)
    con.execute("""INSERT OR REPLACE INTO clips(id, platform, url, handle, niche, caption, duration, upload_date, views,
                   likes, comments, width, height, path, status, added) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (cid, plat, url, handle or info.get("uploader_id") or info.get("uploader") or "", niche, caption[:2000],
                 float(info.get("duration") or 0), info.get("upload_date") or "", info.get("view_count") or 0,
                 info.get("like_count") or 0, info.get("comment_count") or 0, info.get("width") or 0,
                 info.get("height") or 0, str(files[0]), "downloaded", time.time()))
    con.commit()
    if m and niche and add_creator(con, m.group(1), niche, "tiktok", "link"):
        save_creator_file(con)     # every TikTok link we use makes its creator followed from now on
    return cid


def pull(con, niche: Optional[str] = None, per_creator: int = 8, log: LogFn = print, cancel=None,
         max_creators: int = 0) -> int:
    """Newest videos of every TikTok creator (in one niche, or all). Returns how many clips were added."""
    sync_creators(con)
    q = "SELECT * FROM creators WHERE platform='tiktok'" + (" AND niche=?" if niche else "") + " ORDER BY last_pull" + \
        (f" LIMIT {int(max_creators)}" if max_creators else "")
    rows = con.execute(q, (niche,) if niche else ()).fetchall()
    added = 0
    for r in rows:
        if cancel and cancel():
            break
        links = list_creator(r["handle"], r["platform"], limit=per_creator * 2, log=log)
        new = [u for u in links if not con.execute("SELECT 1 FROM clips WHERE id=?", (clip_id(u),)).fetchone()]
        got = 0
        for u in new[:per_creator]:
            if download_clip(con, u, r["niche"], r["handle"], log=log):
                got += 1
        con.execute("UPDATE creators SET last_pull=?, clips=clips+? WHERE platform=? AND handle=?",
                    (time.time(), got, r["platform"], r["handle"]))
        con.commit()
        log(f"@{r['handle']} ({r['niche']}): {len(links)} listed, {got} new")
        added += got
    return added


def search_youtube(con, query: str, n: int = 15, niche: str = "", log: LogFn = print) -> int:
    """YouTube search for short first-person clips (many TikTokers repost to Shorts). Fully automatic, no login."""
    import yt_dlp
    opts = {"extract_flat": True, "quiet": True, "no_warnings": True, "socket_timeout": 30}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"ytsearch{n * 3}:{query} #shorts", download=False) or {}
    except Exception as exc:  # noqa: BLE001
        log(f"  search failed: {str(exc)[:120]}")
        return 0
    got = 0
    for e in info.get("entries") or []:
        dur = float(e.get("duration") or 0)
        if not e.get("id") or not (5 <= dur <= 180):
            continue
        if download_clip(con, f"https://www.youtube.com/shorts/{e['id']}", niche, e.get("channel") or "", log=log):
            got += 1
        if got >= n:
            break
    log(f"'{query}': {got} new clips")
    return got


def search_hashtag(con, tag: str, n: int = 20, niche: str = "", log: LogFn = print) -> int:
    """A YouTube hashtag's Shorts page (#laidoff, #rentincrease...): real people reposting their TikToks.
    No login. Junk (other languages, explainers) is dropped later by personal_check."""
    import yt_dlp
    tag = tag.strip().lstrip("#").lower()
    opts = {"extract_flat": True, "playlistend": n * 2, "quiet": True, "no_warnings": True, "socket_timeout": 30}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"https://www.youtube.com/hashtag/{tag}/shorts", download=False) or {}
    except Exception as exc:  # noqa: BLE001
        log(f"  #{tag}: failed ({str(exc)[:120]})")
        return 0
    got = 0
    for e in info.get("entries") or []:
        if not e.get("id"):
            continue
        if download_clip(con, f"https://www.youtube.com/shorts/{e['id']}", niche, log=log):
            got += 1
        if got >= n:
            break
    log(f"#{tag}: {got} new clips")
    return got


def add_links(con, urls: Iterable[str], niche: str = "", cookies_browser: Optional[str] = None,
              log: LogFn = print) -> int:
    n = 0
    for u in urls:
        u = u.strip()
        if u.startswith("http") and download_clip(con, u, niche, cookies_browser=cookies_browser, log=log):
            n += 1
    return n


# ---------------------------------------------------------------- transcribe, tag, peaks
def _audio(path: Path) -> Path:
    wav = path.with_suffix(".16k.wav")
    if not wav.exists():
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000", str(wav)],
                       check=True, timeout=300)
    return wav


class NotEnglish(Exception):
    pass


# Whisper hears a strong British accent as Welsh and writes nonsense Welsh; those clips are heard again as English
_MISHEARD_ENGLISH = {"cy"}


def transcribe(path: Path, log: LogFn = print) -> List[list]:
    cache = path.with_suffix(".words.json")
    if cache.exists():
        data = json.loads(cache.read_text(encoding="utf-8"))
        lang = data.get("lang") if isinstance(data, dict) else "en"
        if lang not in _MISHEARD_ENGLISH:
            if lang not in ("", "en", None):
                raise NotEnglish(lang)
            return data if isinstance(data, list) else data["words"]
    sys.path.insert(0, str(ROOT))
    import whisper_backend
    wav = _audio(path)
    # language left open: a forced "en" makes Whisper translate Hindi / Spanish clips into fake English
    segs, info = whisper_backend.transcribe(wav, "small", log=log, condition_on_previous_text=False, vad_filter=True)
    segs = list(segs)
    lang = str(getattr(info, "language", "") or "")
    if lang in _MISHEARD_ENGLISH:
        segs, _ = whisper_backend.transcribe(wav, "small", log=log, language="en", condition_on_previous_text=False,
                                             vad_filter=True)
        segs, lang = list(segs), "en"
    words = []
    for s in segs:
        for w in (getattr(s, "words", None) or []):
            words.append([str(w.word).strip(), round(float(w.start), 2), round(float(w.end), 2)])
    cache.write_text(json.dumps({"lang": lang, "words": words}))
    if lang and lang != "en":
        raise NotEnglish(lang)
    try:
        wav.unlink()
    except OSError:
        pass
    return words


_FIRST_PERSON = {"i", "i'm", "i've", "i'd", "i'll", "my", "me", "mine", "myself", "we", "our", "us"}


def personal_check(words: List[list], width: int, height: int, niche: str = "") -> str:
    """'ready' for a real person telling their own story on a phone; 'not_personal' for explainers, news reads and
    faceless channels (they talk about 'people', rarely 'I / my'); 'landscape' for wide videos."""
    if width and height and width > height * 1.05:
        return "landscape"
    toks = [re.sub(r"[^a-z']", "", str(w[0]).lower()) for w in words]
    toks = [t for t in toks if t]
    fp = sum(1 for t in toks if t in _FIRST_PERSON) / max(1, len(toks))
    need = 0.01 if niche in topics.PRICE_CHECK_NICHES else 0.035
    return "ready" if fp >= need else "not_personal"


def process(con, limit: int = 0, log: LogFn = print, cancel=None, ids: Optional[List[str]] = None) -> int:
    """Transcribe + tag + mark peaks for every downloaded clip not yet processed (or only for these ids)."""
    rows = con.execute("SELECT * FROM clips WHERE status='downloaded' ORDER BY added" +
                       (f" LIMIT {int(limit)}" if limit else "")).fetchall()
    if ids is not None:
        rows = [r for r in rows if r["id"] in set(ids)]
    done = 0
    for r in rows:
        if cancel and cancel():
            break
        try:
            words = transcribe(Path(r["path"]), log=lambda *_: None)
        except NotEnglish as exc:
            con.execute("UPDATE clips SET status='not_english', error=? WHERE id=?", (f"language {exc}", r["id"]))
            con.commit()
            continue
        except Exception as exc:  # noqa: BLE001
            con.execute("UPDATE clips SET status='failed', error=? WHERE id=?", (f"transcribe: {exc}"[:300], r["id"]))
            con.commit()
            continue
        text = " ".join(w[0] for w in words)
        tags = topics.score_topics(text)
        for k, v in topics.score_topics(r["caption"] or "").items():
            if k in tags:
                tags[k] += v * 0.5
        niche = r["niche"] or topics.niche_of(tags)[0]
        wins = peaks.best_windows(words)
        status = "ready" if len(words) >= 12 else "no_speech"
        if status == "ready":
            status = personal_check(words, r["width"] or 0, r["height"] or 0, niche)
        con.execute("UPDATE clips SET words=?, transcript=?, topics=?, peaks=?, peak_score=?, niche=?, status=? WHERE id=?",
                    (json.dumps(words), text, json.dumps(tags), json.dumps(wins), wins[0]["score"] if wins else 0,
                     niche, status, r["id"]))
        con.commit()
        done += 1
        top = ", ".join(sorted(tags, key=tags.get, reverse=True)[:3])
        log(f"  {r['id']}: {len(words)} words, topics [{top}], best {wins[0]['end'] - wins[0]['start']:.0f}s"
            if wins else f"  {r['id']}: {len(words)} words, no peak")
    return done


# ---------------------------------------------------------------- search
def find(con, query: str, n: int = 20, niche: Optional[str] = None, unused_only: bool = True) -> List[dict]:
    """Ready clips ranked for a topic: topic match first, then the strength of the best window, then comments, then views."""
    want = topics.query_topics(query)
    qwords = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) > 2]
    out = []
    sql = "SELECT * FROM clips WHERE status='ready'" + (" AND niche=?" if niche else "")
    for r in con.execute(sql, (niche,) if niche else ()):
        if unused_only and r["used_in"]:
            continue
        rv = json.loads(r["review"] or "{}") if "review" in r.keys() else {}
        if rv and not rv.get("keep"):
            continue                    # reviewed: a skit, promo, AI storytime or off-topic
        tags = json.loads(r["topics"] or "{}")
        match = sum(tags.get(t, 0) * w for t, w in want.items())
        text = (r["transcript"] or "").lower() + " " + (r["caption"] or "").lower()
        match += sum(1.5 for w in qwords if w in text)
        if match <= 0:
            continue
        views = r["views"] or 0
        score = match * 2 + (r["peak_score"] or 0) + min(views, 2_000_000) ** 0.25 / 4 \
            + min(r["comments"] or 0, 5_000) ** 0.5 / 10
        out.append({"id": r["id"], "score": round(score, 2), "match": round(match, 1), "handle": r["handle"],
                    "url": r["url"], "path": r["path"], "duration": r["duration"], "views": views,
                    "peaks": json.loads(r["peaks"] or "[]"), "niche": r["niche"]})
    out.sort(key=lambda x: x["score"], reverse=True)
    return out[:n]


def stats(con) -> dict:
    s = {r["status"]: r["n"] for r in con.execute("SELECT status, COUNT(*) n FROM clips GROUP BY status")}
    s["creators"] = con.execute("SELECT COUNT(*) FROM creators").fetchone()[0]
    s["by_niche"] = {r["niche"] or "?": r["n"] for r in
                     con.execute("SELECT niche, COUNT(*) n FROM clips WHERE status='ready' GROUP BY niche")}
    return s


# ---------------------------------------------------------------- CLI
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m reaction.bank")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pull"); p.add_argument("--niche"); p.add_argument("--per-creator", type=int, default=8)
    p.add_argument("--no-process", action="store_true")
    p = sub.add_parser("add-links"); p.add_argument("file"); p.add_argument("--niche", default="")
    p.add_argument("--cookies-browser", default=None)
    p = sub.add_parser("add-creator"); p.add_argument("handles", nargs="+"); p.add_argument("--niche", required=True)
    p.add_argument("--platform", default="tiktok")
    p = sub.add_parser("search"); p.add_argument("queries", nargs="+"); p.add_argument("--niche", default="")
    p.add_argument("-n", type=int, default=15)
    p = sub.add_parser("hashtag"); p.add_argument("tags", nargs="+"); p.add_argument("--niche", default="")
    p.add_argument("-n", type=int, default=20)
    p = sub.add_parser("process"); p.add_argument("--limit", type=int, default=0)
    p = sub.add_parser("find"); p.add_argument("query"); p.add_argument("-n", type=int, default=20)
    p.add_argument("--niche")
    sub.add_parser("stats")
    a = ap.parse_args(argv)
    con = db()
    if a.cmd == "pull":
        n = pull(con, a.niche, a.per_creator)
        print(f"{n} new clips")
        if not a.no_process:
            print(f"{process(con)} processed")
    elif a.cmd == "add-links":
        urls = Path(a.file).read_text(encoding="utf-8").split()
        print(f"{add_links(con, urls, a.niche, a.cookies_browser)} new clips; {process(con)} processed")
    elif a.cmd == "add-creator":
        n = sum(add_creator(con, h, a.niche, a.platform) for h in a.handles)
        save_creator_file(con)
        print(f"{n} creators added")
    elif a.cmd == "search":
        n = sum(search_youtube(con, q, a.n, a.niche) for q in a.queries)
        print(f"{n} new clips; {process(con)} processed")
    elif a.cmd == "hashtag":
        n = sum(search_hashtag(con, t, a.n, a.niche) for t in a.tags)
        print(f"{n} new clips; {process(con)} processed")
    elif a.cmd == "process":
        print(f"{process(con, a.limit)} processed")
    elif a.cmd == "find":
        for c in find(con, a.query, a.n, a.niche):
            pk = c["peaks"][0] if c["peaks"] else {}
            print(f"{c['score']:6.1f} @{c['handle']:<22} {c['views']:>9} views  "
                  f"{pk.get('start', 0):5.1f}-{pk.get('end', 0):5.1f}s  {pk.get('text', '')[:90]}")
    elif a.cmd == "stats":
        print(json.dumps(stats(con), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
