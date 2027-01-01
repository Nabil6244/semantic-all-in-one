"""Agent Kit: the small set of tools an AI (Claude, Gemini) uses to make a video itself from a script and a voiceover.

    align(project, voice, script)      voice -> words and sentences with times
    find(project, query, kind)         stock video / photo (Pexels) or a Wikimedia photo, downloaded into the project
    scene(project, name, ...)          an HTML scene the AI wrote (window.renderAt(t)) -> clip; or a video/photo -> clip
    look(path)                         a contact sheet of a clip (or stills of an HTML scene) to check the work
    join(project, clips, voice, ...)   clips + voice + music + sound effects -> final.mp4 at -14 LUFS

Every clip is 1920x1080 (or the project's size), 30 fps, H.264, cut to its exact length, so join only concatenates.
A project is a folder: voice/, media/, scenes/, clips/, look/ and final.mp4 live inside it."""

from __future__ import annotations

import hashlib
import json
import time
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
SFX_ROOT = Path.home() / ".videogen" / "sfx"
MUSIC_ROOT = REPO / "assets" / "music"
UA = "VideoGenerator/1.0 (agent kit; contact via project page)"
W, H, FPS = 1920, 1080, 30


def _project(project: str) -> Path:
    p = Path(project).expanduser().resolve()
    for sub in ("voice", "media", "scenes", "clips", "look"):
        (p / sub).mkdir(parents=True, exist_ok=True)
    return p


def _run(cmd: list, timeout: int = 3600) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"{Path(cmd[0]).name} failed: " + (r.stderr or r.stdout).strip()[-800:])
    return r.stdout


def duration(path: str | Path) -> float:
    out = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)])
    return float(out.strip() or 0)


_probe = duration      # scene() has a `duration` argument, so it calls this name


def _settings() -> dict:
    try:
        return json.loads((Path.home() / ".videogen" / "settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


# ---- align ------------------------------------------------------------------------------------------------------

def _mix_loudness(cmd: list, filters: list, mix: list, end: float) -> float | None:
    """Loudness (LUFS) of the finished mix before its level is set; None when it cannot be measured."""
    graph = ";".join(filters + [f"{''.join(mix)}amix=inputs={len(mix)}:normalize=0:duration=longest,ebur128[a]"])
    r = subprocess.run([*cmd, "-nostats", "-filter_complex", graph, "-map", "[a]", "-t", f"{end:.3f}", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    return float(m[-1]) if r.returncode == 0 and m and float(m[-1]) > -60 else None


def align(project: str, voice: str, script: str = "", language: str = "") -> str:
    """Transcribe the voice with word times. Writes voice/words.json and voice/sentences.json; returns the sentences."""
    P = _project(project)
    src = Path(voice).expanduser().resolve()
    if not src.exists():
        raise FileNotFoundError(f"no voice file: {src}")
    dst = P / "voice" / ("voice" + src.suffix.lower())
    if src != dst:
        shutil.copyfile(src, dst)
    script_text = ""
    if script:
        sp = Path(script).expanduser()
        script_text = sp.read_text(encoding="utf-8") if sp.exists() else script
        (P / "voice" / "script.txt").write_text(script_text, encoding="utf-8")
    sys.path.insert(0, str(REPO))
    from whisper_backend import transcribe
    kw = {"word_timestamps": True}
    if language:
        kw["language"] = language
    # No initial_prompt: a long script prompt makes mlx-whisper (Apple GPU) invent a different text with wrong times.
    # The script is used AFTER transcription instead, to fix spellings and punctuation word by word (times kept).
    segs, _info = transcribe(str(dst), "small", log=lambda *_: None, **kw)
    words = []
    for s in segs:
        for w in (s.words or []):
            words.append({"w": w.word.strip(), "s": round(float(w.start), 3), "e": round(float(w.end), 3)})
    match = _respell(words, script_text) if script_text else None
    if (P / "cast.json").exists():          # a script with speakers (payback): who says each word, for mouths and captions
        from agent_kit.voices import tag_words
        words = tag_words(words, json.loads((P / "cast.json").read_text(encoding="utf-8"))["turns"])
    sentences, cur = [], []
    for w in words:
        cur.append(w)
        if re.search(r"[.!?…]['\"”’)]?$", w["w"]):
            sentences.append(cur)
            cur = []
    if cur:
        sentences.append(cur)
    sent = [{"n": i + 1, "start": c[0]["s"], "end": c[-1]["e"], "text": " ".join(x["w"] for x in c)} for i, c in enumerate(sentences)]
    total = duration(dst)
    (P / "voice" / "words.json").write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
    (P / "voice" / "sentences.json").write_text(json.dumps({"voice": str(dst), "duration": total, "sentences": sent},
                                                           ensure_ascii=False, indent=1), encoding="utf-8")
    lines = [f"voice {dst}  length {total:.2f}s  {len(words)} words  {len(sent)} sentences",
             f"word times: {P / 'voice' / 'words.json'}"]
    if match is not None:
        lines.insert(1, f"script match {match:.0%}" + ("  WARNING: the voice does not follow the script well; check the times"
                                                       if match < 0.6 else ""))
    said_by = {s["n"]: c[0]["who"] + ": " for s, c in zip(sent, sentences) if c[0].get("who")}
    lines += [f"{s['n']:>3}  {s['start']:7.2f}-{s['end']:7.2f}  {said_by.get(s['n'], '')}{s['text']}" for s in sent]
    return "\n".join(lines)


def _respell(words: list, script_text: str) -> float:
    """Replace heard words with the script's words where they line up (same count in a block), so names, numbers and
    sentence punctuation come from the script while the times stay Whisper's. Returns the share of words matched."""
    import difflib
    norm = lambda s: re.sub(r"[^\w]", "", s.lower())
    sw = script_text.split()
    a, b = [norm(w["w"]) for w in words], [norm(x) for x in sw]
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    same = 0
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            same += i2 - i1
        if op in ("equal", "replace") and i2 - i1 == j2 - j1:
            for i, j in zip(range(i1, i2), range(j1, j2)):
                words[i]["w"] = sw[j]
    return same / max(1, len(b))


# ---- find -------------------------------------------------------------------------------------------------------

def _get(url: str, **kw):
    import requests
    headers = {"User-Agent": UA, **kw.pop("headers", {})}
    for wait in (0, 6, 20):          # Wikipedia / Commons answer a burst with 429: wait, then ask again
        time.sleep(wait)
        r = requests.get(url, timeout=(15, 60), headers=headers, **kw)
        if r.status_code != 429:
            break
    r.raise_for_status()
    return r


def _download(url: str, dst: Path, headers: dict | None = None, max_mb: int = 400) -> Path:
    """Download to <dst>.part, then rename: a broken connection never leaves a half file that looks finished.
    One retry on a dropped connection."""
    import requests
    part = dst.with_name(dst.name + ".part")
    for attempt in (1, 2):
        try:
            with requests.get(url, stream=True, timeout=(15, 120), headers={"User-Agent": UA, **(headers or {})}) as r:
                r.raise_for_status()
                n = 0
                with open(part, "wb") as fh:
                    for chunk in r.iter_content(1 << 20):
                        n += len(chunk)
                        if n > max_mb << 20:
                            raise IOError(f"file over {max_mb} MB")
                        fh.write(chunk)
            part.replace(dst)
            return dst
        except (requests.ConnectionError, requests.exceptions.ChunkedEncodingError, requests.Timeout):
            part.unlink(missing_ok=True)
            if attempt == 2:
                raise
        except Exception:
            part.unlink(missing_ok=True)
            raise
    return dst


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:40] or "item"



def _remember_about(P: Path, f: Path, text: str) -> None:
    """media/about.json: what each fetched file actually shows (its own title / description), so check_plan can tell
    a label that names something the picture is not of."""
    af = P / "media" / "about.json"
    try:
        d = json.loads(af.read_text(encoding="utf-8")) if af.exists() else {}
    except ValueError:
        d = {}
    d[f.name] = " ".join(text.split())[:400]
    af.write_text(json.dumps(d, indent=0), encoding="utf-8")


def find(project: str, query: str, kind: str = "video", count: int = 3, min_seconds: float = 0, place: str = "") -> str:
    """kind: video | photo (Pexels) | wiki (Wikimedia Commons photo: people, places, history, science).
    Downloads up to `count` results into media/ and lists them with size, length and source.
    place: keep only results whose own title/description names this place (e.g. "houston"), so a clip of a hospital
    in another country never stands in for the city's medical center. Pexels is searched over 3 pages for it."""
    P = _project(project)
    kind = (kind or "video").lower()
    out = []
    plc = [w for w in re.split(r"[\s,]+", place.lower()) if w]
    if kind in ("video", "photo"):
        key = os.environ.get("PEXELS_API_KEY") or _settings().get("pexels_api_key", "")
        if not key:
            raise RuntimeError("no Pexels key: add it in the app's settings or set PEXELS_API_KEY")
        hdr = {"Authorization": key}
        named = lambda url: all(w in url.lower() for w in plc)   # noqa: E731 - the Pexels page slug is its description
        if kind == "video":
            vids = []
            for page in range(1, 4 if plc else 2):
                data = _get("https://api.pexels.com/videos/search", headers=hdr,
                            params={"query": query, "per_page": 40 if plc else 15, "page": page, "orientation": "landscape", "size": "medium"}).json()
                vids += data.get("videos", [])
                if not plc or sum(named(v.get("url", "")) for v in vids) >= count:
                    break
            for v in vids:
                if len(out) >= count:
                    break
                if (v.get("duration") or 0) < min_seconds or (plc and not named(v.get("url", ""))):
                    continue
                files = [f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and (f.get("height") or 0) >= 720]
                if not files:
                    continue
                f = min(files, key=lambda f: abs((f.get("height") or 0) - 1080))   # the 1080p file, not 4K
                dst = P / "media" / f"{_slug(query)}_pexels{v['id']}.mp4"
                _remember_about(P, dst, re.sub(r"[-/]", " ", v.get("url", "").rstrip("/").split("/")[-1]))   # the Pexels slug describes the clip
                if not dst.exists():
                    _download(f["link"], dst)
                out.append(f"{dst}  video {f.get('width')}x{f.get('height')} {v.get('duration')}s  pexels.com/video/{v['id']} by {v.get('user', {}).get('name', '')}")
        else:
            data = _get("https://api.pexels.com/v1/search", headers=hdr,
                        params={"query": query, "per_page": 40 if plc else 15, "orientation": "landscape"}).json()
            for ph in [p for p in data.get("photos", []) if not plc or named(p.get("url", "") + " " + (p.get("alt") or ""))][:count]:
                dst = P / "media" / f"{_slug(query)}_pexels{ph['id']}.jpg"
                if not dst.exists():
                    _download(ph["src"].get("large2x") or ph["src"]["original"], dst)
                out.append(f"{dst}  photo {ph.get('width')}x{ph.get('height')}  pexels.com/photo/{ph['id']} by {ph.get('photographer', '')}")
    elif kind == "wiki":
        api = "https://commons.wikimedia.org/w/api.php"
        ii_p = {"prop": "imageinfo", "iiprop": "url|size|extmetadata|mime", "iiurlwidth": 1920}
        try:
            data = _get(api, params={"action": "query", "format": "json", "generator": "search", "gsrsearch": f"{query} filetype:bitmap",
                                     "gsrnamespace": 6, "gsrlimit": 12, **ii_p}).json()
            pages = sorted((data.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
        except Exception:   # noqa: BLE001 - Commons blocked on some networks: the pictures of the best Wikipedia articles instead
            wp = "https://en.wikipedia.org/w/api.php"
            hits = _get(wp, params={"action": "query", "format": "json", "list": "search", "srsearch": query, "srlimit": 3}).json()
            titles = "|".join(h["title"] for h in (hits.get("query") or {}).get("search", []))
            data = _get(wp, params={"action": "query", "format": "json", "generator": "images", "titles": titles, "gimlimit": 60, **ii_p}).json() if titles else {}
            pages = [pg for pg in (data.get("query") or {}).get("pages", {}).values()
                     if not re.search(r"logo|map|icon|flag|seal|symbol|locator|svg|diagram|chart|coat|signature", pg.get("title", ""), re.I)]
            qw = [w for w in re.split(r"\W+", query.lower()) if len(w) > 3]
            pages.sort(key=lambda pg: -sum(w in pg.get("title", "").lower() for w in qw))
        for pg in pages:
            if len(out) >= count:
                break
            ii = (pg.get("imageinfo") or [{}])[0]
            if ii.get("mime") not in ("image/jpeg", "image/png") or (ii.get("width") or 0) < 900:
                continue
            meta = ii.get("extmetadata") or {}
            if plc and not all(w in (pg.get("title", "") + " " + re.sub(r"<[^>]+>", "", (meta.get("ImageDescription") or {}).get("value", ""))).lower() for w in plc):
                continue
            lic = re.sub(r"<[^>]+>", "", (meta.get("LicenseShortName") or {}).get("value", ""))
            artist = re.sub(r"<[^>]+>", "", (meta.get("Artist") or {}).get("value", ""))[:60]
            ext = ".png" if ii.get("mime") == "image/png" else ".jpg"
            dst = P / "media" / f"{_slug(query)}_wiki{pg.get('pageid') or int(hashlib.md5(pg.get('title', '').encode()).hexdigest()[:8], 16)}{ext}"
            if not dst.exists():
                for wait in (0, 4, 12):                 # upload.wikimedia.org rate-limits bursts (429): wait, then skip the file
                    time.sleep(wait)
                    try:
                        _download(ii.get("thumburl") or ii["url"], dst)
                        break
                    except Exception:   # noqa: BLE001
                        continue
                if not dst.exists():
                    continue
            _remember_about(P, dst, pg.get("title", "") + " " + re.sub(r"<[^>]+>", "", (meta.get("ImageDescription") or {}).get("value", ""))[:300])
            out.append(f"{dst}  photo {ii.get('width')}x{ii.get('height')}  {lic}  {artist}  {ii.get('descriptionurl', '')}")
    else:
        raise ValueError("kind must be video, photo or wiki")
    if not out:
        return f"nothing found for '{query}' ({kind}); try other words"
    (P / "media" / "CREDITS.txt").open("a", encoding="utf-8").write("\n".join(out) + "\n")
    return "\n".join(out)


# ---- scene ------------------------------------------------------------------------------------------------------

GRADES = {
    "": "",
    "none": "",
    "doc_teal": "eq=contrast=1.05:saturation=0.82:brightness=-0.02,colorbalance=rs=-0.05:gs=0.01:bs=0.06:rm=-0.03:bm=0.04,vignette=PI/5",
    "warm": "eq=contrast=1.04:saturation=1.05,colorbalance=rs=0.05:bs=-0.04,vignette=PI/5",
    "bw": "hue=s=0,eq=contrast=1.12,vignette=PI/5",
    "city_lens": "eq=contrast=1.06:saturation=0.9:brightness=-0.01,colorbalance=rs=0.02:bs=-0.02,vignette=PI/6",
    "geo_brief": "eq=contrast=1.08:saturation=0.6:brightness=-0.09,colorbalance=rs=-0.03:bs=0.05:bm=0.03,vignette=PI/4.5",
    "small_print": "eq=contrast=0.98:saturation=0.72:brightness=0.01,colorbalance=rs=0.06:gs=0.02:bs=-0.07,vignette=PI/4",
    "money_desk": "",   # pure white: no grade
    "prep_desk": "",    # pure white: no grade
    "payback": "",     # drawn bright already
    "fed_case_bite": "eq=contrast=1.04:saturation=0.92",      # a sound bite in its window keeps natural colour
    "fed_case": "eq=contrast=1.06:saturation=0.78:brightness=-0.04,colorbalance=rs=0.02:bs=-0.02,vignette=PI/5",
}


def _encode_args(out: Path) -> list:
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-r", str(FPS), "-an",
            "-movflags", "+faststart", str(out)]


def _scene_words(P: Path, name: str, at: float | None, dur: float) -> list:
    """The voice's words inside [at, at + dur], with times relative to the scene start: given to the page as window.WORDS."""
    wf = P / "voice" / "words.json"
    if at is None or not wf.exists():
        return []
    words = json.loads(wf.read_text(encoding="utf-8"))
    rel = [{"w": w["w"], "s": round(w["s"] - at, 3), "e": round(w["e"] - at, 3), **({"who": w["who"]} if w.get("who") else {})}
           for w in words if at - 0.05 <= w["s"] < at + dur]
    f = P / "clips" / f".words_{_slug(name)}.json"
    f.write_text(json.dumps(rel, ensure_ascii=False), encoding="utf-8")
    return ["--words", str(f)]


# ---- short scene files ------------------------------------------------------------------------------------------
# A scene file may hold ONLY the scene's script (no <html>, <head>, layers or imports): the kit wraps it in the look pack's
# page. Fewer lines for the AI to write per scene = fewer credits. Layers: #cam (camera: svg #s + div #h inside), svg #tags
# (outside the camera: date tags, counters), #fl flash, vignette, grain.
_PACK_IMPORTS = {
    "doc_teal": "",
    "history_toon": ("import * as H from '/agent_kit/looks/history_toon/props.js';\n"
                     "import { P, shade } from '/agent_kit/looks/history_toon/palette.js';\n"
                     "import { person, personAt, OUTFITS } from '/agent_kit/looks/history_toon/person.js';\n"),
    "doodle_dark": ("import { hero, heroAt, SPEED } from '/agent_kit/looks/doodle_dark/hero.js';\n"
                    "import * as L from '/agent_kit/looks/doodle_dark/light.js';\n"
                    "import { P } from '/agent_kit/looks/doodle_dark/palette.js';\n"),
    "city_lens": ("import * as C from '/agent_kit/looks/city_lens/city.js';\n"
                  "import { P, shade } from '/agent_kit/looks/city_lens/palette.js';\n"
                  "import { makeCity } from '/agent_kit/looks/city_lens/city3d.js';\n"),
    "geo_brief": ("import * as B from '/agent_kit/looks/geo_brief/brief.js';\n"
                  "import { P, shade } from '/agent_kit/looks/geo_brief/palette.js';\n"),
    "small_print": ("import * as S from '/agent_kit/looks/small_print/sp.js';\n"
                    "import { P, shade } from '/agent_kit/looks/small_print/palette.js';\n"
                    "import * as H from '/agent_kit/looks/history_toon/props.js';\n"
                    "import { person, personAt, OUTFITS } from '/agent_kit/looks/history_toon/person.js';\n"),
    "money_desk": ("import * as M from '/agent_kit/looks/money_desk/md.js';\n"
                   "import { P } from '/agent_kit/looks/money_desk/palette.js';\n"
                   "import { host, hostAt, OUTFITS } from '/agent_kit/looks/money_desk/host.js';\n"),
    "prep_desk": ("import * as M from '/agent_kit/looks/money_desk/md.js';\n"
                  "import * as R from '/agent_kit/looks/prep_desk/prep.js';\n"
                  "import { P } from '/agent_kit/looks/prep_desk/palette.js';\n"
                  "import { host, hostAt, OUTFITS } from '/agent_kit/looks/prep_desk/host.js';\n"),
    "payback": ("import { makeSet } from '/agent_kit/looks/payback/set3d.js';\n"
                "import { actor, cast, crowd, issue, LOOKS, PROPS, speaking } from '/agent_kit/looks/payback/actor.js';\n"
                "import * as V from '/agent_kit/looks/payback/pay.js';\n"
                "import { P, shade } from '/agent_kit/looks/payback/palette.js';\n"),
    "fed_case": ("import * as F from '/agent_kit/looks/fed_case/case.js';\n"
                 "import { P, shade } from '/agent_kit/looks/fed_case/palette.js';\n"
                 "import * as B from '/agent_kit/looks/geo_brief/brief.js';\n"),
}
SHORT_FORM_NAMES = {"doc_teal": "K", "history_toon": "K, H, P, shade, person, personAt, OUTFITS",
                    "doodle_dark": "K, hero, heroAt, SPEED, L (light.js), P",
                    "city_lens": "K, C (city.js), P, shade, makeCity (city3d.js)",
                    "geo_brief": "K, B (brief.js parts), P, shade",
                    "small_print": "K, S (sp.js parts), P, shade, H (history_toon props), person, personAt, OUTFITS",
                    "money_desk": "K, M (md.js parts), P, host, hostAt, OUTFITS",
                    "prep_desk": "K, M (md.js parts), R (prep.js parts), P, host, hostAt, OUTFITS",
                    "payback": "K, makeSet (set3d.js), actor, cast, crowd, LOOKS, PROPS, speaking (actor.js), V (pay.js parts), P, shade",
                    "fed_case": "K, F (case.js parts), P, shade, B (geo_brief brief.js: maps, pins, routes)"}


def _pack_of(P: Path) -> str:
    try:
        lk = str(json.loads((P / "plan.json").read_text(encoding="utf-8")).get("look", "")).strip()
    except Exception:
        lk = ""
    return lk if lk in _PACK_IMPORTS else "doc_teal"


def _amounts(words: list) -> list:
    """Every number said, with its time and whether it is money: [{"v": 45950.0, "s": 710.6, "money": True}]."""
    from agent_kit.autodirect import words_to_numbers
    toks, own = [], []
    for i, w in enumerate(words):
        for part in re.split(r"[\u2014\u2013]", w["w"]):
            q = re.sub(r"[$,]", "", part).strip(".!?:;'\"\u201c\u201d\u2018\u2019()")
            for x in re.findall(r"[\w.%-]+", q):
                toks.append(x)
                own.append(i)
            if re.search(r"[.,!?:;]$", part) and not re.search(r"(thousand|million)[,]$", part, re.I) and part:
                toks.append("|")
                own.append(i)
    out, a = [], 0
    for b in [k for k, x in enumerate(toks) if x == "|"] + [len(toks)]:         # a comma ends a number: "seven, seven" is two of them
        for v, k, raw in words_to_numbers(" ".join(toks[a:b])):
            i = own[a + k]
            after = " ".join(toks[a + k + len(raw.split()):a + k + len(raw.split()) + 2]).lower()
            out.append({"v": v, "s": round(words[i]["s"], 3), "money": "$" in words[i]["w"] or "dollar" in raw + " " + after
                        or (v >= 100 and not 1900 <= v <= 2099)})
        a = b + 1
    return out


def _pack_head(pack: str, P: Path, name: str = "") -> str:
    """fed_case: the channel name for the brand bug (plan.json "brand"), set before the scene's own script.
    payback: what the plan says about this scene (its mood, the amounts read aloud), so the page can check itself."""
    if pack == "payback":
        try:
            sc = next(s for s in json.loads((P / "plan.json").read_text(encoding="utf-8")).get("scenes", [])
                      if name in (s.get("name"), Path(str(s.get("html") or "")).stem))
            words = [{**w, "s": w["s"] - float(sc["start"])} for w in json.loads((P / "voice" / "words.json").read_text(encoding="utf-8"))
                     if float(sc["start"]) - 0.05 <= w["s"] < float(sc["end"])]
        except (OSError, ValueError, KeyError, StopIteration):
            return ""
        facts = {"mood": sc.get("mood", ""), "hero": bool(sc.get("hero")), "amounts": _amounts(words)}
        return f"window.PB_PLAN = {json.dumps(facts)};\n"
    if pack != "fed_case":
        return ""
    try:
        brand = str(json.loads((P / "plan.json").read_text(encoding="utf-8")).get("brand", "")).strip()
    except Exception:
        brand = ""
    return f"window.BRAND = {json.dumps(brand or 'CASE FILES')};\n"


def _pack_tail(pack: str) -> str:
    """fed_case: the brand bug and the word captions (key word in yellow) on every scene, drawn after the scene's frame."""
    if pack == "payback":                  # word captions, the spoken word in yellow
        return "\n{ const _scene = window.renderAt; if (_scene) window.renderAt = async (t) => { await _scene(t); V.chrome(t); }; }"
    if pack != "fed_case":
        return ""
    return ("\n{ const _scene = window.renderAt; if (_scene) window.renderAt = async (t) => { await _scene(t); F.chrome(t); }; }")


def _page(hp: Path, P: Path | None = None) -> Path:
    """The page to render: the file itself when it is a full HTML page, else a wrapped copy next to it (scenes/.<name>.full.html)."""
    src = hp.read_text(encoding="utf-8")
    head = src.lstrip()[:200].lower()
    if head.startswith("<") or "<html" in head:
        return hp
    pack = _pack_of(P if P is not None else hp.parent.parent)
    over = "over" if "// overlay" in src[:200].lower() else ""
    page = (f'<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="/agent_kit/looks/{pack}/look.css"></head>\n'
            f'<body class="{over}"><div id="cam" class="abs" style="inset:0;transform-origin:50% 50%"><svg id="s" width="{W}" height="{H}" '
            f'class="abs" style="inset:0"></svg><div id="h" class="abs" style="inset:0"></div></div>\n'
            f'<svg id="tags" width="{W}" height="{H}" class="abs" style="inset:0"></svg><div class="flash" id="fl"></div>'
            + ("" if over else '<div class="vignette"></div><div class="grain"></div>') + '\n'
            "<script type=\"module\">\nimport * as K from '/agent_kit/lib/kit.js';\n" + _PACK_IMPORTS[pack] +
            "window.sceneReady = document.fonts.ready;\n" + _pack_head(pack, P if P is not None else hp.parent.parent, hp.stem) + src
            + _pack_tail(pack) + "\n</script></body></html>\n")
    out = hp.with_name(f".{hp.stem}.full.html")
    if not out.exists() or out.read_text(encoding="utf-8") != page:
        out.write_text(page, encoding="utf-8")
    return out


def scene(project: str, name: str, duration: float, html: str = "", media: str = "", start: float = 0.0,
          zoom: float = 1.08, pan: str = "center", grade: str = "doc_teal", overlay_html: str = "", workers: int = 3,
          at: float | None = None, inset: bool = False, cutaways: list | None = None) -> str:
    """Make clips/<name>.mp4, exactly `duration` seconds.
    inset: show the media in a window (1500x844 at 210,78) on a dark ground: a news sound bite under F.newsFrame.
    cutaways: [{"at": s in the clip, "dur": s, "media", "start"}]: b-roll laid over part of it while the person keeps speaking.
    html: an HTML scene file (scenes/<name>.html) defining window.renderAt(t).
    media: a video (cut from `start`) or a photo (slow Ken Burns move to `zoom`, pan left|right|up|down|center).
    overlay_html: a transparent HTML page drawn over the media (labels, lower thirds).
    at: where this scene starts in the film (voice seconds): the page then gets window.WORDS, its spoken words with
    scene-relative times, so K.when('word') syncs a reveal to the narrator."""
    P = _project(project)
    out = P / "clips" / f"{_slug(name)}.mp4"
    dur = float(duration)
    if dur <= 0:
        raise ValueError("duration must be > 0")
    if html:
        hp = Path(html).expanduser()
        hp = hp if hp.is_absolute() else P / "scenes" / hp
        if not hp.exists():
            raise FileNotFoundError(f"no scene file: {hp}")
        hp = _page(hp, P)
        r = subprocess.run(["node", str(HERE / "scene.mjs"), "--html", str(hp), "--out", str(out), "--duration", f"{dur:.3f}",
                            "--fps", str(FPS), "--w", str(W), "--h", str(H), "--workers", str(workers), *_scene_words(P, name, at, dur)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3600)
        events = [json.loads(l) for l in r.stdout.splitlines() if l.startswith("{")]
        last = events[-1] if events else {"event": "error", "message": r.stderr[-600:]}
        if last.get("event") != "done":
            raise RuntimeError(last.get("message", "scene failed"))
        note = f"  page errors: {last['errors']}" if last.get("errors") else ""
        return f"{out}  {_probe(out):.2f}s  drawn in {last.get('seconds')}s{note}"
    if not media:
        raise ValueError("give html or media")
    mp = Path(media).expanduser().resolve()
    if not mp.exists():
        raise FileNotFoundError(f"no media file: {mp}")
    g = GRADES.get(grade, grade or "")
    is_photo = mp.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
    base = out if not overlay_html else P / "clips" / f".{_slug(name)}_base.mp4"
    fill = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"
    if not is_photo and not inset and float(zoom) >= 1.12:      # full-frame b-roll from a report: cropped from the top, so the station's ticker is out of the picture
        zw, zh = int(W * float(zoom)) // 2 * 2, int(H * float(zoom)) // 2 * 2
        fill = f"scale={zw}:{zh}:force_original_aspect_ratio=increase,crop={W}:{H}:(iw-{W})/2:0"
    if inset:
        fill = f"scale=1500:844:force_original_aspect_ratio=increase,crop=1500:844"
        g = (g.replace(",vignette=PI/5", "") + "," if g else "") + f"pad={W}:{H}:210:78:color=0x101010"      # padded after the grade, so the surround stays a true grey
    if is_photo:
        n = max(1, round(dur * FPS))
        # Ken Burns on a 2x-sized frame so the move is smooth (zoompan works in whole pixels)
        px = {"left": f"(iw-iw/zoom)*(1-on/{n})", "right": f"(iw-iw/zoom)*on/{n}"}.get(pan, "iw/2-(iw/zoom/2)")
        py = {"up": f"(ih-ih/zoom)*(1-on/{n})", "down": f"(ih-ih/zoom)*on/{n}"}.get(pan, "ih/2-(ih/zoom/2)")
        vf = (f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2},"
              f"zoompan=z='1+({zoom}-1)*on/{n}':x='{px}':y='{py}':d={n}:s={W}x{H}:fps={FPS}")
        vf += ("," + g) if g else ""
        _run(["ffmpeg", "-hide_banner", "-y", "-loop", "1", "-i", str(mp), "-vf", vf, "-frames:v", str(n), *_encode_args(base)])
    else:
        have = _probe(mp)
        if have - start < dur - 0.05:
            # too short: slow it down a little (up to 1.5x) rather than freeze
            slow = min(1.5, dur / max(0.1, have - start))
            vf = f"setpts={slow:.4f}*PTS,{fill},fps={FPS}"
        else:
            vf = f"{fill},fps={FPS}"
        vf += ("," + g) if g else ""
        _run(["ffmpeg", "-hide_banner", "-y", "-ss", f"{start:.3f}", "-i", str(mp), "-vf", vf, "-t", f"{dur:.3f}", *_encode_args(base)])
    if cutaways:                    # another picture over part of the clip while its sound goes on (a person keeps speaking)
        cut_in, graph, prev = ["-i", str(base)], [], "0:v"
        cw, chh, cx, cy = (1500, 844, 210, 78) if inset else (W, H, 0, 0)
        for n, c in enumerate(cutaways, 1):
            cm, ca, cz = Path(str(c["media"])).expanduser(), float(c["at"]), float(c["at"]) + float(c["dur"])
            cut_in += ["-ss", f"{float(c['start']):.3f}", "-t", f"{float(c['dur']) + 0.1:.3f}", "-i", str(cm if cm.is_absolute() else P / cm)]
            zz = max(1.0, float(c.get("zoom", 1.3)))
            graph.append(f"[{n}:v]fps={FPS},scale={int(cw * zz) // 2 * 2}:{int(chh * zz) // 2 * 2}:force_original_aspect_ratio=increase,crop={cw}:{chh}:(iw-{cw})/2:0,"
                         f"{GRADES.get(_pack_of(P), 'null').replace(',vignette=PI/5', '')},setpts=PTS-STARTPTS+{ca:.3f}/TB[c{n}]")
            graph.append(f"[{prev}][c{n}]overlay={cx}:{cy}:enable='between(t,{ca:.3f},{cz - 0.5 / FPS:.3f})':eof_action=pass[o{n}]")
            prev = f"o{n}"
        cutf = base.with_name(base.stem + "_cut.mp4")
        _run(["ffmpeg", "-hide_banner", "-y", *cut_in, "-filter_complex", ";".join(graph), "-map", f"[{prev}]", "-t", f"{dur:.3f}", *_encode_args(cutf)])
        cutf.replace(base)
    if overlay_html:
        hp = Path(overlay_html).expanduser()
        hp = _page(hp if hp.is_absolute() else P / "scenes" / hp, P)
        r = subprocess.run(["node", str(HERE / "scene.mjs"), "--html", str(hp), "--over", str(base), "--out", str(out),
                            "--duration", f"{dur:.3f}", "--fps", str(FPS), "--w", str(W), "--h", str(H), "--workers", str(workers),
                            *_scene_words(P, name, at, dur)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3600)
        events = [json.loads(l) for l in r.stdout.splitlines() if l.startswith("{")]
        if not events or events[-1].get("event") != "done":
            raise RuntimeError((events[-1] if events else {}).get("message") or r.stderr[-600:])
        base.unlink(missing_ok=True)
    return f"{out}  {_probe(out):.2f}s"


def _ink(img) -> float:
    """Share of the frame that is drawn: saturated colour, or dark ink on a light ground. An empty map or card is ~0."""
    sm = img.convert("RGB").resize((320, 180))     # small text survives at this size
    hsv = list(sm.convert("HSV").getdata())
    light = sum(v for _, _, v in hsv) / len(hsv) > 150
    n = sum(1 for _, s_, v in hsv if (s_ > 100 and v > 100) or (light and v < 90) or (not light and v > 175 and s_ < 70))
    return n / len(hsv)


def _blank(img) -> bool:
    """A frame that is one flat ground with nothing on it (a satellite map or a document card is not blank)."""
    from PIL import ImageStat
    g = img.convert("L").resize((320, 180))
    return ImageStat.Stat(g).stddev[0] < 14 and _ink(img) < 0.002


def audit_stills(project: str, names: str = "", at: float = 0.85, workers: int = 3) -> str:
    """Before render_all: a still of EVERY drawn scene at `at` of its length (when its reveals are done) into
    look/audit/, contact sheets look/audit_sheet_<n>.jpg (36 a sheet, named), and automatic flags: a frame with almost
    nothing drawn on it (empty map/card), page errors, a scene that fails. Open every sheet and fix what looks broken,
    repeated or unrelated to its line; render_all refuses to start until an audit is newer than the plan and scenes."""
    from PIL import Image, ImageDraw
    P = _project(project)
    plan = json.loads((P / "plan.json").read_text(encoding="utf-8"))
    want = {n.strip() for n in names.split(",") if n.strip()}
    od = P / "look" / "audit"
    od.mkdir(parents=True, exist_ok=True)
    flags, shots, must = [], [], []
    todo = [sc for sc in plan.get("scenes", []) if sc.get("kind", "graphic") == "graphic" and not (want and sc.get("name", "") not in want)]
    checked = str(plan.get("look", "")).strip() == "payback"      # its scenes check themselves all the way through, not only on two stills

    def stills(sc: dict):
        hp, d = P / "scenes" / (sc.get("html") or f"{sc.get('name', '')}.html"), float(sc["end"]) - float(sc["start"])
        if not hp.exists():
            return None
        try:      # one still a third of the way in (the viewer must not wait on an empty frame) and one when reveals are done
            return look(str(hp), times=f"{max(0.3, d * 0.3):.2f},{max(0.4, d * at):.2f}", at=float(sc["start"]), duration=d, size=480, check=checked)
        except Exception as exc:   # noqa: BLE001
            return exc
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max(1, int(workers))) as ex:
        got = list(ex.map(stills, todo))
    for sc, r in zip(todo, got):
        name, d = sc.get("name", ""), float(sc["end"]) - float(sc["start"])
        if r is None:
            flags.append(f"{name}: no scene file"); continue
        if isinstance(r, Exception):
            flags.append(f"{name}: FAILED {str(r)[:160]}"); continue
        for ln in r.splitlines():
            if ln.startswith("must fix: "):
                must.append(f"{name}: {ln[10:]}")
        paths = [Path(x) for x in r.splitlines() if x.endswith(".jpg")]
        if len(paths) < 2:
            flags.append(f"{name}: no stills"); continue
        early = od / f"{name}_early.jpg"
        dst = od / f"{name}.jpg"
        shutil.move(str(paths[0]), early)
        shutil.move(str(paths[1]), dst)
        if "page errors" in r:
            flags.append(f"{name}: " + next(x for x in r.splitlines() if x.startswith("page errors"))[:200])
        ink = _ink(Image.open(dst))
        if ink < 0.003:
            flags.append(f"{name} ({sc.get('tpl', '')}): almost nothing drawn ({ink:.1%} of the frame); an empty map or card says nothing")
        elif _blank(Image.open(early)):
            flags.append(f"{name} ({sc.get('tpl', '')}): still empty {d * 0.3:.1f}s in; show the main picture within the first second "
                         "(reveal details on words, not the whole picture)")
        early.unlink(missing_ok=True)
        shots.append((name, sc.get("tpl", ""), dst))
    if str(plan.get("look", "")).strip() in DRAW_PER_LINE:   # the same picture again, whatever its code looks like
        import numpy as np
        thumbs = [(n, np.asarray(Image.open(fp).convert("L").resize((48, 27)), dtype=float)) for n, _, fp in shots]
        for i, (n1, a1) in enumerate(thumbs):
            for n2, a2 in thumbs[i + 1:]:
                if float(np.abs(a1 - a2).mean()) < 6.0:
                    flags.append(f"{n2}: looks the same as {n1}; draw this line's own picture")
                    break
    sheets = []
    for k in range(0, len(shots), 36):
        part = shots[k:k + 36]
        sh = Image.new("RGB", (480 * 6, 270 * ((len(part) + 5) // 6)))
        dr = ImageDraw.Draw(sh)
        for j, (n, t, fp) in enumerate(part):
            x, y = (j % 6) * 480, (j // 6) * 270
            sh.paste(Image.open(fp).resize((480, 270)), (x, y))
            dr.rectangle([x, y + 248, x + 200, y + 270], fill=(0, 0, 0))
            dr.text((x + 4, y + 252), f"{n} {t}", fill=(255, 220, 0))
        out = P / "look" / f"audit_sheet_{k // 36 + 1}.jpg"
        sh.save(out, quality=80)
        sheets.append(str(out))
    if not want:
        (P / "look" / "audit.json").write_text(json.dumps({"time": time.time(), "flags": flags, "must": must, "sheets": sheets}), encoding="utf-8")
    return (f"{len(shots)} stills; {len(flags)} flag(s)" + ("".join(f"\n- {x}" for x in flags)) +
            (f"\nMUST FIX before render_all ({len(must)}):" + "".join(f"\n- {x}" for x in must) if must else "") +
            "\nOpen every sheet and look for: empty or broken pictures, the same picture again, numbers or labels that do not "
            "match the voice, overlapping text, pictures unrelated to their line:\n" + "\n".join(sheets))


def _audit_ok(P: Path) -> str:
    af = P / "look" / "audit.json"
    deps = [P / "plan.json"] + list((P / "scenes").glob("*.html")) + list((P / "scenes").glob("*.js")) + [P / "scenes" / "cast" / "art.js"]
    newest = max((f.stat().st_mtime for f in deps if f.exists()), default=0)
    if not af.exists() or json.loads(af.read_text()).get("time", 0) < newest - 1:
        return ("no still audit newer than the plan and scene files: run audit_stills first, open its sheets and fix what is "
                "empty, broken, repeated or unrelated to its line (then render_all)")
    must = json.loads(af.read_text()).get("must") or []
    if must:
        return (f"the last audit found {len(must)} thing(s) that must be fixed first (then audit_stills again): " + "; ".join(must[:12])
                + (f"; and {len(must) - 12} more" if len(must) > 12 else ""))
    return ""


def render_all(project: str, workers: int = 3) -> str:
    """Render every drawn scene in plan.json (scenes/<name>.html, timed by its start/end) in ONE call. A clip newer than
    its scene file, scenes/common.js and the word times is kept, so call it again after fixing a few scenes."""
    P = _project(project)
    why = _audit_ok(P)
    if why:
        raise RuntimeError(why)
    plan = json.loads((P / "plan.json").read_text(encoding="utf-8"))
    common = [f for f in (P / "scenes").glob("*.js")] + [P / "voice" / "words.json", P / "scenes" / "cast" / "art.js"]    # art.js: a repainted cast
    pack = HERE / "looks" / _pack_of(P)       # a change to the look pack's own parts (brief.js, look.css) redraws its scenes too
    common += [f for ext in ("*.js", "*.css") for f in pack.glob(ext)] + [HERE / "lib" / "kit.js"]
    newest_dep = max((f.stat().st_mtime for f in common if f.exists()), default=0)
    lines, made, kept = [], 0, 0
    for sc in plan.get("scenes", []):
        name = sc.get("name", "")
        hp = P / "scenes" / (sc.get("html") or f"{name}.html")
        if sc.get("kind") in ("footage", "photo") and sc.get("media") and "media_start" in sc:      # the plan says which moment: rendered here too
            dur, med = round(float(sc["end"]) - float(sc["start"]), 3), Path(str(sc["media"])).expanduser()
            med, out = med if med.is_absolute() else P / med, P / "clips" / f"{_slug(name)}.mp4"
            over = str(hp) if sc.get("overlay") and hp.exists() else ""
            stamp = f"{sc['media']}|{sc['media_start']}|{dur}|{sc.get('inset')}|{sc.get('grade')}|{sc.get('zoom')}" + (json.dumps(sc["cutaways"]) if sc.get("cutaways") else "")
            sf = P / "clips" / f".{_slug(name)}.cut"
            if out.exists() and sf.exists() and sf.read_text(encoding="utf-8") == stamp and (not over or out.stat().st_mtime > max(hp.stat().st_mtime, newest_dep)):
                kept += 1
                continue
            try:
                lines.append(scene(project, name, dur, media=str(med), start=float(sc["media_start"]), grade=str(sc.get("grade") or _pack_of(P)),
                                   overlay_html=over, at=float(sc["start"]), workers=workers, inset=bool(sc.get("inset")), zoom=float(sc.get("zoom") or 1.08), cutaways=sc.get("cutaways")))
                sf.write_text(stamp, encoding="utf-8")
                made += 1
            except Exception as exc:
                lines.append(f"FAILED {name}: {exc}")
            continue
        if sc.get("kind", "graphic") != "graphic" or not hp.exists():
            if sc.get("kind", "graphic") == "graphic":
                lines.append(f"MISSING {name}: no {hp.name}")
            continue
        dur = round(float(sc["end"]) - float(sc["start"]), 3)
        out = P / "clips" / f"{_slug(name)}.mp4"
        if out.exists() and out.stat().st_mtime > max(hp.stat().st_mtime, newest_dep) and abs(_probe(out) - dur) < 0.06:
            kept += 1
            continue
        try:
            lines.append(scene(project, name, dur, html=str(hp), at=float(sc["start"]), workers=workers))
            made += 1
        except Exception as exc:                          # one broken scene never stops the others
            lines.append(f"FAILED {name}: {exc}")
    still = motion_check(project)
    return f"rendered {made}, kept {kept} unchanged\n" + (still + "\n" if still else "") + "\n".join(lines)


def motion_check(project: str, hold: float = 1.5, thresh: float = 1.0) -> str:
    """Flag drawn clips that stop moving: after the first second, the picture must keep changing (a camera move, the
    subject acting, a counter ticking). Compares 96x54 grey frames 0.25 s apart; a run of near-identical frames longer
    than `hold` seconds is reported. Background specks alone stay under `thresh` (mean level change, 0-255)."""
    P = _project(project)
    plan = json.loads((P / "plan.json").read_text(encoding="utf-8"))
    bad = []
    for sc in plan.get("scenes", []):
        if sc.get("kind", "graphic") != "graphic":
            continue
        clip = P / "clips" / f"{_slug(sc.get('name', ''))}.mp4"
        if not clip.exists():
            continue
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(clip), "-vf", "fps=4,scale=96:54,format=gray",
                              "-f", "rawvideo", "-"], capture_output=True).stdout
        n = len(raw) // (96 * 54)
        frames = [raw[i * 5184:(i + 1) * 5184] for i in range(n)]
        run = best = 0.0
        for i in range(5, n):
            a, b = frames[i - 1], frames[i]
            d = sum(abs(x - y) for x, y in zip(a, b)) / 5184
            run = run + 0.25 if d < thresh else 0.0
            best = max(best, run)
        if best > hold:
            bad.append(f"{sc['name']} ({best:.1f} s)")
    return ("STILL (no movement for too long; make the subject act, add a camera move or a live readout): "
            + ", ".join(bad)) if bad else ""


# ---- map --------------------------------------------------------------------------------------------------------

def map_svg(project: str, name: str, west: float, south: float, east: float, north: float, width: int = W, height: int = H,
            countries: bool = True, fill: str = "") -> str:
    """A sharp vector map of a region (Mercator, fitted to width x height): scenes/<name>.svg with land as <path id="land">
    and country borders as <path id="borders">, plus scenes/<name>.json with the projection. In a scene:
    const proj = await (await fetch('/@scene/<name>.json')).json();  const [x, y] = K.lonlat(proj, lon, lat);
    fill = "Russia, Ukraine, Crimea, Donetsk": those countries or regions (provinces, oblasts, states) as their own
    <path id="f_<name>" class="fill"> shapes on top, so a scene can colour them (Russia maroon, Ukraine blue, Crimea glowing)."""
    import gzip
    import math
    P = _project(project)
    data = REPO / "map_scene" / "data"
    mx = lambda lon: math.radians(lon)                                                   # noqa: E731
    my = lambda lat: math.log(math.tan(math.pi / 4 + math.radians(max(-85, min(85, lat))) / 2))   # noqa: E731
    x0, x1, y0, y1 = mx(west), mx(east), my(south), my(north)
    s = min(width / (x1 - x0), height / (y1 - y0))
    ox, oy = (width - s * (x1 - x0)) / 2, (height - s * (y1 - y0)) / 2
    proj = {"type": "mercator", "west": west, "south": south, "east": east, "north": north, "scale": s, "ox": ox, "oy": oy,
            "x0": x0, "y1": y1, "width": width, "height": height}

    def pt(lon, lat):
        return ((mx(lon) - x0) * s + ox, (y1 - my(lat)) * s + oy)

    pad = 3.0

    def rings(geom):
        polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
        for poly in polys:
            for ring in poly:
                lons = [c[0] for c in ring]
                lats = [c[1] for c in ring]
                if max(lons) < west - pad or min(lons) > east + pad or max(lats) < south - pad or min(lats) > north + pad:
                    continue
                yield ring

    def path_of(feats):
        out = []
        for g in feats:
            for ring in rings(g):
                pts, last = [], None
                for lon, lat in ring:
                    # points far outside the frame are pulled to its padded edge: same picture, a fraction of the size
                    x, y = pt(min(max(lon, west - pad), east + pad), min(max(lat, south - pad), north + pad))
                    q = (round(x, 1), round(y, 1))
                    if q != last:
                        pts.append(q)
                        last = q
                if len(pts) > 2:
                    out.append("M" + "L".join(f"{x:g},{y:g}" for x, y in pts) + "Z")
        return "".join(out)

    land = path_of(f["g"] for f in json.load(gzip.open(data / "land.json.gz"))["features"])
    borders = path_of(f["g"] for f in json.load(gzip.open(data / "countries.json.gz"))["features"]) if countries else ""
    fills, missing = [], []
    for want in [w.strip() for w in str(fill or "").split(",") if w.strip()]:
        key = want.lower()
        hit = None
        for src in ("countries", "admin1"):
            feats = json.load(gzip.open(data / f"{src}.json.gz"))["features"]
            hit = next((f for f in feats if key in (str(f.get("n", "")).lower(), str(f.get("iso", "")).lower() if src == "countries" else "")
                        or key in [str(a).lower() for a in f.get("alt") or []]), None)
            if hit:
                break
        d = path_of([hit["g"]]) if hit else ""
        if d:
            fills.append(f'<path id="f_{_slug(want).replace("-", "_")}" class="fill" d="{d}"/>')
        else:
            missing.append(want)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
           f'<path id="land" d="{land}"/>' + (f'<path id="borders" d="{borders}" fill="none"/>' if borders else "") + "".join(fills) + "</svg>")
    (P / "scenes" / f"{name}.svg").write_text(svg, encoding="utf-8")
    (P / "scenes" / f"{name}.json").write_text(json.dumps(proj), encoding="utf-8")
    kb = len(svg) // 1024
    return (f"{P / 'scenes' / (name + '.svg')} ({kb} KB) and {name}.json (projection). Inline the SVG with fetch('/@scene/{name}.svg') "
            f"or use it as <img>; style #land (fill) and #borders (stroke). Place things with K.lonlat(proj, lon, lat)."
            + (f" Filled shapes: {', '.join(re.findall(r'id=\"(f_[^\"]+)\"', ''.join(fills)))}." if fills else "")
            + (f" Not found (try another spelling): {', '.join(missing)}." if missing else ""))


# ---- terrain (real 3D relief, land and seafloor) ---------------------------------------------------------------

TILE_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
TILE_CACHE = Path.home() / ".videogen" / "terrarium"


def terrain(project: str, name: str, west: float, south: float, east: float, north: float, zoom: int = 6) -> str:
    """Real elevation of a region, land AND seafloor (Terrarium tiles, cached in ~/.videogen/terrarium), into
    scenes/<name>_dem.png (Terrarium-encoded, Web-Mercator, cropped to the box) + scenes/<name>_dem.json.
    Draw it with /agent_kit/looks/doc_teal/terrain3d.js (makeTerrain): 3D relief with a water level you can move
    (drain or flood a sea), lighting, and screen positions for pins. zoom 5-8: 6 suits a sea or a country."""
    import math
    from PIL import Image
    P = _project(project)
    TILE_CACHE.mkdir(parents=True, exist_ok=True)

    def tx(lon, z):
        return (lon + 180) / 360 * 2 ** z

    def ty(lat, z):
        r = math.radians(lat)
        return (1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * 2 ** z

    z = int(zoom)
    x0, x1 = tx(west, z), tx(east, z)
    y0, y1 = ty(north, z), ty(south, z)
    tiles = [(x, y) for x in range(int(x0), int(math.ceil(x1))) for y in range(int(y0), int(math.ceil(y1)))]
    if len(tiles) > 400:
        raise ValueError(f"{len(tiles)} tiles: use a lower zoom or a smaller box")
    canvas = Image.new("RGB", ((int(math.ceil(x1)) - int(x0)) * 256, (int(math.ceil(y1)) - int(y0)) * 256))
    for x, y in tiles:
        f = TILE_CACHE / f"{z}_{x}_{y}.png"
        if not f.exists():
            _download(TILE_URL.format(z=z, x=x, y=y), f, max_mb=5)
        canvas.paste(Image.open(f).convert("RGB"), ((x - int(x0)) * 256, (y - int(y0)) * 256))
    box = (round((x0 - int(x0)) * 256), round((y0 - int(y0)) * 256), round((x1 - int(x0)) * 256), round((y1 - int(y0)) * 256))
    img = canvas.crop(box)
    img.save(P / "scenes" / f"{name}_dem.png")
    px = img.load()
    lo, hi = 1e9, -1e9
    for j in range(0, img.height, 4):
        for i in range(0, img.width, 4):
            r, g, b = px[i, j]
            e = r * 256 + g + b / 256 - 32768
            lo, hi = min(lo, e), max(hi, e)
    meta = {"west": west, "south": south, "east": east, "north": north, "zoom": z, "width": img.width, "height": img.height,
            "min": round(lo), "max": round(hi), "mx0": x0, "my0": y0, "mx1": x1, "my1": y1}
    (P / "scenes" / f"{name}_dem.json").write_text(json.dumps(meta), encoding="utf-8")
    return (f"{P / 'scenes' / (name + '_dem.png')} {img.width}x{img.height}, {len(tiles)} tiles, elevation {meta['min']} to "
            f"{meta['max']} m. Use: const T = await makeTerrain(canvas, '/@scene/{name}_dem'); T.render({{water, cam}}); "
            f"T.screen(lon, lat) for pins.")


# ---- satellite (city maps: real aerial picture of a city, darkened in the scene) --------------------------------------

SAT_URL = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
DARK_URL = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}"   # the dark street map
SAT_CACHE = Path.home() / ".videogen" / "satellite"


def satellite(project: str, name: str, west: float, south: float, east: float, north: float, zoom: int = 0, style: str = "",
              _depth: int = 0) -> str:
    """A real satellite picture of a place (Esri World Imagery tiles, cached in ~/.videogen/satellite) into
    scenes/<name>_sat.jpg (2880x1620, so the camera can push in 1.5x and stay sharp) + scenes/<name>_sat.json, a
    projection in FRAME pixels (1920x1080) like the map tool: K.lonlat(proj, lon, lat). The box is widened to 16:9.
    zoom 0 = pick the sharpest that fits (a downtown: 15-16; a whole metro: 11-12).
    style="dark": the dark grey street map instead (every street drawn faintly; the navy line-map ground of city_lens)."""
    url = DARK_URL if style == "dark" else SAT_URL
    pre = "d" if style == "dark" else ""
    import math
    from PIL import Image
    P = _project(project)
    SAT_CACHE.mkdir(parents=True, exist_ok=True)
    rad = math.radians
    mx0, mx1 = rad(west), rad(east)
    my = lambda lat: math.log(math.tan(math.pi / 4 + rad(max(-85, min(85, lat))) / 2))   # noqa: E731
    my0, my1 = my(south), my(north)
    cx, cy, w, h = (mx0 + mx1) / 2, (my0 + my1) / 2, mx1 - mx0, my1 - my0
    if w / h < W / H:
        w = h * W / H
    else:
        h = w * H / W
    mx0, mx1, my0, my1 = cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2
    OW, OH = int(W * 1.5), int(H * 1.5)
    if not zoom:   # sharpest zoom whose tiles cover OW px across, within 400 tiles
        zoom = max(1, min(18, int(math.ceil(math.log2(OW * 2 * math.pi / w / 256))) + 1))   # one level sharper, then scaled down
    z = int(zoom)
    while True:
        tx0, tx1 = (mx0 + math.pi) / (2 * math.pi) * 2 ** z, (mx1 + math.pi) / (2 * math.pi) * 2 ** z
        ty0, ty1 = (1 - my1 / math.pi) / 2 * 2 ** z, (1 - my0 / math.pi) / 2 * 2 ** z
        n = (int(math.ceil(tx1)) - int(tx0)) * (int(math.ceil(ty1)) - int(ty0))
        if n <= 900 or z <= 1:
            break
        z -= 1
    canvas = Image.new("RGB", ((int(math.ceil(tx1)) - int(tx0)) * 256, (int(math.ceil(ty1)) - int(ty0)) * 256), (40, 42, 40))
    def fetch(xy: tuple) -> None:         # eight at a time first: one by one, a 900-tile map took a quarter of an hour
        f = SAT_CACHE / f"{pre}{z}_{xy[0]}_{xy[1]}.jpg"
        if not f.exists():
            try:
                _download(url.format(z=z, x=xy[0], y=xy[1]), f, max_mb=5)
            except Exception:   # noqa: BLE001 - tried once more below, then patched from a lower zoom
                pass
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(fetch, [(x, y) for x in range(int(tx0), int(math.ceil(tx1))) for y in range(int(ty0), int(math.ceil(ty1)))]))
    missing = []          # tiles with no picture at this zoom (open water, edges): patched from a lower zoom below
    for x in range(int(tx0), int(math.ceil(tx1))):
        for y in range(int(ty0), int(math.ceil(ty1))):
            f = SAT_CACHE / f"{pre}{z}_{x}_{y}.jpg"
            if not f.exists():
                try:
                    _download(url.format(z=z, x=x, y=y), f, max_mb=5)
                except Exception:   # noqa: BLE001 - a missing tile stays dark grey
                    continue
            try:
                tile = Image.open(f).convert("RGB")
            except Exception:   # noqa: BLE001
                f.unlink(missing_ok=True); tile = None
            if tile is None or (tile.getextrema()[1][1] - tile.getextrema()[1][0]) < (1 if style == 'dark' else 6):   # missing / blank: the parent tile, scaled up
                missing.append((x, y))
                pf = SAT_CACHE / f"{pre}{z - 1}_{x // 2}_{y // 2}.jpg"
                try:
                    if not pf.exists():
                        _download(url.format(z=z - 1, x=x // 2, y=y // 2), pf, max_mb=5)
                    tile = Image.open(pf).convert("RGB").crop(((x % 2) * 128, (y % 2) * 128, (x % 2) * 128 + 128, (y % 2) * 128 + 128)).resize((256, 256), Image.BICUBIC)
                except Exception:   # noqa: BLE001
                    tile = None
            if tile is not None:
                canvas.paste(tile, ((x - int(tx0)) * 256, (y - int(ty0)) * 256))
    box = tuple(round(v) for v in ((tx0 - int(tx0)) * 256, (ty0 - int(ty0)) * 256, (tx1 - int(tx0)) * 256, (ty1 - int(ty0)) * 256))
    img = canvas.crop(box).resize((OW, OH), Image.LANCZOS)
    if _depth == 0 and z > 3 and (missing or (z >= 11 and style != "dark")):
        # Patch from a lower zoom with a soft edge: (1) tiles with no picture (a parent tile scaled up shows as a hard
        # square), (2) at high zoom, tiles whose colour differs clearly from the same spot two zooms down: open water and
        # edges are mosaics of photos from other dates, which show as big mismatched blocks. Two zooms down is one picture.
        from PIL import ImageDraw, ImageFilter, ImageStat
        lz = z - 2 if z >= 11 else z - 1
        satellite(project, name + "__lo", west, south, east, north, zoom=lz, style=style, _depth=1)
        lo_f = P / "scenes" / f"{name}__lo_sat.jpg"
        lo_img = Image.open(lo_f).convert("RGB")
        bw, bh = box[2] - box[0], box[3] - box[1]
        ref = Image.new("RGB", canvas.size)
        ref.paste(lo_img.resize((bw, bh), Image.LANCZOS), (box[0], box[1]))
        if z >= 11 and style != "dark":
            diffs = {}
            for x in range(int(tx0), int(math.ceil(tx1))):
                for y in range(int(ty0), int(math.ceil(ty1))):
                    r = ((x - int(tx0)) * 256, (y - int(ty0)) * 256, (x - int(tx0) + 1) * 256, (y - int(ty0) + 1) * 256)
                    r = (max(r[0], box[0]), max(r[1], box[1]), min(r[2], box[2]), min(r[3], box[3]))
                    if r[2] - r[0] < 16 or r[3] - r[1] < 16 or (x, y) in missing:
                        continue
                    m1 = ImageStat.Stat(canvas.crop(r)).mean
                    m2 = ImageStat.Stat(ref.crop(r)).mean
                    diffs[(x, y)] = sum(abs(u - v) for u, v in zip(m1, m2)) / 3
            if diffs:                       # the lower zoom is graded a little differently everywhere: only clear outliers
                med = sorted(diffs.values())[len(diffs) // 2]
                missing += [k for k, v in diffs.items() if v > med + 6]
        if missing:
            mask = Image.new("L", canvas.size, 0)
            dr = ImageDraw.Draw(mask)
            for (x, y) in missing:
                dr.rectangle([(x - int(tx0)) * 256 - 64, (y - int(ty0)) * 256 - 64, (x - int(tx0) + 1) * 256 + 64, (y - int(ty0) + 1) * 256 + 64], fill=255)
            mask = mask.crop(box).resize((OW, OH)).filter(ImageFilter.GaussianBlur(70))
            img = Image.composite(lo_img.resize((OW, OH), Image.LANCZOS), img, mask)
        lo_f.unlink(missing_ok=True)
        (P / "scenes" / f"{name}__lo_sat.json").unlink(missing_ok=True)
    img.save(P / "scenes" / f"{name}_sat.jpg", quality=90)
    proj = {"type": "mercator", "west": math.degrees(mx0), "east": math.degrees(mx1), "scale": W / w, "ox": 0, "oy": 0,
            "x0": mx0, "y1": my1, "width": W, "height": H, "zoom": z}
    (P / "scenes" / f"{name}_sat.json").write_text(json.dumps(proj), encoding="utf-8")
    return (f"{P / 'scenes' / (name + '_sat.jpg')} {OW}x{OH}, zoom {z}, {n} tiles"
            f"{f' ({len(missing)} empty or mismatched tiles blended from a lower zoom)' if missing else ''}. Draw it full frame: C.sat('{name}') "
            f"(city_lens) or <img class=\"sat\" src=\"/@scene/{name}_sat.jpg\" style=\"width:1920px;height:1080px\">. "
            f"const proj = await (await fetch('/@scene/{name}_sat.json')).json(); K.lonlat(proj, lon, lat) -> frame px. "
            "Credit line: 'Imagery: Esri, Maxar, Earthstar Geographics'.")


# ---- check_plan -------------------------------------------------------------------------------------------------

_NUM_WORDS = set("one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
                 "eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million billion "
                 "trillion half dozen percent".split())
_SMALL = set("a an the and or but so of to in on at by for from with as is are was were be been it its this that these those "
             "he she they we you i his her their our my your not no".split())


def _norm(w: str) -> str:
    return re.sub(r"[^\w]", "", w.lower())


def _named(words: list) -> list:
    """Words a viewer expects to see: proper names (capitalised, not starting a sentence), digits and number words.
    Neighbouring ones are joined ("Mikhail Budyko", "fifty seven million")."""
    out, cur, prev_end = [], [], True
    for w in words:
        raw = w["w"].strip()
        tok = _norm(raw)
        named = bool(tok) and (re.search(r"\d", tok) or tok in _NUM_WORDS or (raw[:1].isupper() and not prev_end and tok not in _SMALL))
        if not named and tok == "and" and cur and _norm(cur[-1]) in _NUM_WORDS:
            named = True                                     # "seven hundred and seventeen" stays one number
        if named:
            cur.append(raw.strip(",.;:!?\"'”“’"))
        elif cur:
            out.append(" ".join(cur)); cur = []
        prev_end = bool(re.search(r"[.!?…]['\"”’)]?$", raw))
    if cur:
        out.append(" ".join(cur))
    return [x for x in out if _norm(x) not in ("one", "i")]


_UNITS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                                     "fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
_SCALES = {"thousand": 10 ** 3, "million": 10 ** 6, "billion": 10 ** 9, "trillion": 10 ** 12}


def _as_numbers(item: str) -> set:
    """'seven hundred and seventeen million' -> {'717000000', '717'}: the digits a screen would show for it."""
    total = cur = 0
    seen = False
    for t in (_norm(x) for x in item.split()):
        if t in _UNITS:
            cur += _UNITS[t]; seen = True
        elif t in _TENS:
            cur += _TENS[t]; seen = True
        elif t == "hundred":
            cur = max(cur, 1) * 100; seen = True
        elif t in _SCALES:
            total += max(cur, 1) * _SCALES[t]; cur = 0; seen = True
        elif t.isdigit():
            cur += int(t); seen = True
    if not seen:
        return set()
    v = total + cur
    out = {str(v)}
    for sc in (10 ** 12, 10 ** 9, 10 ** 6, 10 ** 3):
        if v >= sc and v % sc == 0:
            out.add(str(v // sc))
    return out


def _shown(item: str, shows: list) -> bool:
    toks = [_norm(t) for t in item.split() if _norm(t)]
    blob = " ".join(_norm(s) for s in " ".join(shows).split())
    if any(n in blob.split() for n in _as_numbers(item)):
        return True
    return any(t in blob or (len(t) > 4 and t[:5] in blob) for t in toks)


_TEXT_ONLY = {"title", "text", "sub", "quote_only"}
_CITY_LENS_KINDS = set("sat tilt night foot framed num title card bars chart vs compare timeline list cycle table icons lanes "
                       "stack3d city3d lot cross sub street grid".split())


_FILLER_STOP = set("that this these those with have has had more than into from just what when where which while will would could "
                   "should about every other also only even still very much many most some such then there their them they your "
                   "here like over under after before because through across around being been were does did done make made "
                   "look looks keep going gets get got says said know right left back down away each again ever never".split())
_TEXTY = {"num", "title", "title_map", "list", "card", "bars", "vs", "timeline", "chart", "text", "table", "compare", "quote"}   # "sub" looks the same whatever it says
_GEO_STOP = set("north south east west northern southern eastern western earth world america american americans gulf ocean "
                "coast state states country nation city cities county region metro".split())
_MAPLIKE = {"sat", "tilt", "night", "map", "title", "title_map", "list", "num", "card", "text", "foot", "sub"}


def _tokens(text: str) -> set:
    return {t for t in (_norm(x) for x in re.split(r"[\s_\-/,.;:()]+", text)) if len(t) > 3 and t not in _SMALL
            and t not in _FILLER_STOP and not t.isdigit()}


def _scene_args(P: Path, name: str, kind: str = "graphic") -> dict | None:
    """The template call a scene file makes (T.go({...})), or None for a hand-written scene. A footage scene reads its
    overlay file (o_<name>.html), never a stale drawn file of the same name."""
    fs = [P / "scenes" / f"{name}.html"] if kind == "graphic" else [P / "scenes" / f"o_{name}.html"]
    for f in fs:
        if f.exists():
            m = re.search(r"\.go\((\{.*\})\)\s*;?\s*$", f.read_text(encoding="utf-8"), re.S)
            if m:
                try:
                    return json.loads(m.group(1))
                except ValueError:
                    return None
    return None


def _visual_sig(a: dict) -> str:
    """What a picture LOOKS like (template, ground, place, drawn things), ignoring its caption text. For a card whose
    words ARE the picture (a number, title, list, chart) the words count too: two different numbers are two pictures."""
    if str(a.get("tpl", "")) in _TEXTY:
        return json.dumps({k: v for k, v in a.items() if k not in ("dur", "beats", "stack", "yaw0", "yaw1")}, sort_keys=True, default=str)
    keep = {k: a.get(k) for k in ("tpl", "map", "ground", "focus", "loop", "ring", "pins", "places", "rings", "lines",
                                  "zones", "v", "split", "band", "legend") if a.get(k) not in (None, [], "")}
    # a random seed, a distance or a camera angle does not make a new picture: the same 3D city is the same picture
    if a.get("dots"):
        keep["dots"] = a["dots"][0]
    if isinstance(a.get("items"), list) and a["items"] and isinstance(a["items"][0], dict):
        keep["items"] = [i.get("kind") for i in a["items"]]
    for k in ("pins", "places", "rings", "lines", "zones"):
        if isinstance(keep.get(k), list):
            keep[k] = sorted(map(str, keep[k]))
    return json.dumps(keep, sort_keys=True)



def _about(P: Path) -> dict:
    """What each media file shows: media/about.json (written by find) plus, for older downloads, the Commons file
    title from media/CREDITS.txt ("File:Houston_Fire_Station_3.jpg" -> "Houston Fire Station 3")."""
    from urllib.parse import unquote
    af = P / "media" / "about.json"
    try:
        d = json.loads(af.read_text(encoding="utf-8")) if af.exists() else {}
    except ValueError:
        d = {}
    cf = P / "media" / "CREDITS.txt"
    if cf.exists():
        txt = cf.read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(r"(\S+?\.(?:jpg|png|mp4))\s.*?(?:wiki/File:(\S+)|(?=\n\S+?\.(?:jpg|png|mp4)\s)|$)", txt, re.S):
            name = Path(m.group(1)).name
            if name not in d and m.group(2):
                d[name] = re.sub(r"\.(jpe?g|png|tiff?)$", "", unquote(m.group(2)).replace("_", " "), flags=re.I)
    return d


_PHOTO_WORDS = set("photo image file view jpeg pexels wiki shot footage video clip stock".split())
# words that name the same subject: a freeway photo fits "highway", a townhouse fits "homes"
_FAMILY = {}
for _fam in ("freeway highway interstate parkway beltway lanes lane traffic commute road roads cars drivers loop expressway tollway",
             "house houses home homes townhomes townhouses townhouse neighborhood neighborhoods residential suburb suburbs suburban bungalow bungalows",
             "flood flooding floods flooded rain rainfall storm hurricane harvey water bayou bayous reservoir",
             "construction building build builds built builders developer developers development",
             "skyline skyscraper skyscrapers towers tower downtown high-rise highrise",
             "mall malls strip shopping store stores retail",
             "refinery refineries petrochemical petrochemicals oil port ship channel tanker",
             "parking asphalt pavement paved concrete lots",
             "prairie grass grassland wetlands fields",
             "damage damaged collapse collapsed fell fallen destroyed broken wrecked"):
    for _w in _fam.split():
        _FAMILY[_w] = _fam.split()[0]
_ESTABLISHING = set("skyline aerial drone sunset night downtown cityscape city panorama".split())


def _fam(tokens: set) -> set:
    return {_FAMILY.get(t, t) for t in tokens}


# ---- real TV news clips (fed_case and any news-led film) --------------------------------------------------------
_NEWS_CHANNEL = re.compile(r"news|\bw[a-z]{2,3}\b|\bk[a-z]{2,3}\b|abc|cbs|nbc|fox|cnn|msnbc|pbs|npr|reuters|associated press|\bap\b|"
                           r"c-span|wbal|wjz|wmar|wdsu|wwl|sun|times|post|tribune|herald|gazette|journal|channel \d+|\d+ news", re.I)
_NEWS_OUTLET = re.compile(r"\b[wk][a-z]{2,3}\b|abc|cbs|nbc|fox ?\d|fox news|cnn|msnbc|pbs|npr|reuters|associated press|c-span|"
                          r"\bwbal|\bwjz|\bwmar|\bwdsu|\bwwl|sun\b|times|post\b|tribune|herald|gazette|journal|\d+ news|news ?\d+|channel \d+", re.I)
_GENERIC_NEWS = re.compile(r"^\W*(breaking|latest|daily|top|world|usa|us|today'?s?|live|hot|viral|trending)\b.*news\W*$|news (today|now|daily|live)\W*$", re.I)
_NOT_NEWS = re.compile(r"documentar|explained|full story|true crime|reacts?\b|reaction|podcast|compilation|top \d+|\btrailer\b|"
                       r"#shorts|music video|lyrics|\bepisode\b|netflix|hbo|we own this city", re.I)


def _vtt_segments(vtt: Path) -> list:
    """[(start, end, text)] from a YouTube .vtt; the rolling auto-caption repeats (each line shown twice) are removed by
    keeping only the words a block adds to the end of what was said before."""
    import html as _html
    segs, acc = [], []
    for blk in re.split(r"\n\s*\n", vtt.read_text(encoding="utf-8", errors="ignore")):
        m = re.search(r"(\d+):(\d+):(\d+\.\d+)\s+-->\s+(\d+):(\d+):(\d+\.\d+)", blk)
        if not m:
            continue
        a = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
        b = int(m[4]) * 3600 + int(m[5]) * 60 + float(m[6])
        txt = _html.unescape(" ".join(re.sub(r"<[^>]+>", "", ln).strip() for ln in blk.splitlines()[1:] if "-->" not in ln))
        words = txt.replace(">>", " ").split()
        if not words:
            continue
        low, tail = [w.lower() for w in words], [w.lower() for w in acc[-40:]]
        k = next((n for n in range(min(len(low), len(tail)), 0, -1) if tail[-n:] == low[:n]), 0)
        new = words[k:]
        if new:
            segs.append((a, b, " ".join(new)))
            acc += new
    return segs


def _ytdlp_cmd() -> list:
    """yt-dlp as a command: the installed binary, else this Python's yt_dlp module (not in the frozen app, whose
    sys.executable would open the app again)."""
    exe = shutil.which("yt-dlp")
    if exe:
        return [exe]
    try:
        import yt_dlp  # noqa: F401
    except ImportError:
        raise RuntimeError("yt-dlp is not installed (pip install yt-dlp)") from None
    if getattr(sys, "frozen", False):
        raise RuntimeError("yt-dlp is not installed on this computer")
    return [sys.executable, "-m", "yt_dlp"]


def news(project: str, query: str, line: str = "", count: int = 2, seconds: float = 8.0, after: str = "", before: str = "") -> str:
    """Real TV news clips of THIS case from YouTube (local stations, networks, press conferences), not stock footage.
    query: the case in news words ("Gun Trace Task Force officers arrested Baltimore"). line: the narration this clip goes
    under; the clip is cut where the report's own captions say the most of it (else ~20 % in, past the intro).
    after / before: YYYYMMDD limits on the upload date (the raid's week, the trial). Downloads `count` clips of `seconds` s
    into media/ and returns each with its channel and upload date: put them on screen with F.news({source, dateText}).
    The news audio is not used (the narrator speaks over it)."""
    P = _project(project)
    ytdlp = _ytdlp_cmd()
    r = subprocess.run([*ytdlp, "--flat-playlist", "-J", "--no-warnings", f"ytsearch25:{query}"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    try:
        entries = json.loads(r.stdout or "{}").get("entries") or []
    except ValueError:
        entries = []
    want = _tokens(query + " " + line)
    used = set(json.loads((P / "media" / "news.json").read_text(encoding="utf-8")).keys()) if (P / "media" / "news.json").exists() else set()
    cands = []
    for e in entries:
        title, chan, dur = e.get("title") or "", e.get("channel") or e.get("uploader") or "", e.get("duration") or 0
        if not e.get("id") or not (25 <= dur <= 2400) or _NOT_NEWS.search(title + " " + chan):
            continue
        if not _NEWS_CHANNEL.search(chan) or _GENERIC_NEWS.search(chan.strip()):   # a real station, network or paper;
            continue                                                              # never a re-upload or another creator's edit
        score = 4 * bool(_NEWS_OUTLET.search(chan)) + len(want & _tokens(title)) - (dur > 900)
        cands.append((score, e))
    cands.sort(key=lambda x: -x[0])
    out, tmp = [], P / "media" / ".news_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    for _, e in cands:
        if len(out) >= count:
            break
        vid = e["id"]
        url = f"https://www.youtube.com/watch?v={vid}"
        meta = subprocess.run([*ytdlp, "-J", "--no-simulate", "--no-warnings", "--skip-download", "--write-auto-subs", "--write-subs", "--sub-langs", "en.*",
                               "--sub-format", "vtt", "-o", str(tmp / vid), url], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        try:
            info = json.loads(meta.stdout or "{}") or {}
        except ValueError:
            continue
        if not info:                            # private, age-gated or removed
            continue
        day = str(info.get("upload_date") or "")
        if (after and day and day < after) or (before and day and day > before):
            continue
        dur = float(info.get("duration") or e.get("duration") or 0)
        segs = []
        for v in sorted(tmp.glob(f"{vid}*.vtt")):
            segs = _vtt_segments(v)
            break
        start, said = max(4.0, dur * 0.2), ""
        if segs and line:
            lt = _tokens(line)
            best = max(((len(lt & _tokens(" ".join(t for a, b, t in segs if s0 <= a < s0 + seconds + 4))), s0) for s0, _, _ in segs
                        if 3 <= s0 <= max(3.0, dur - seconds - 1)), default=(0, start))
            if best[0] >= 2:
                start = best[1]
        start = min(start, max(0.0, dur - seconds - 0.5))
        said = " ".join(t for a, b, t in segs if start <= a < start + seconds)
        dst = P / "media" / f"news_{_slug(query)[:40]}_{vid}_{int(start)}.mp4"
        if dst.name in used:
            continue
        if not dst.exists():
            subprocess.run([*ytdlp, "--no-warnings", "-q", "-f", "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080]/b",
                            "--download-sections", f"*{start:.1f}-{start + seconds:.1f}", "--force-keyframes-at-cuts",
                            "--merge-output-format", "mp4", "-o", str(dst), url], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        if not dst.exists() or _probe(dst) < min(2.0, seconds * 0.5):
            dst.unlink(missing_ok=True)
            continue
        chan = info.get("channel") or e.get("channel") or info.get("uploader") or ""
        date = f"{day[:4]}-{day[4:6]}-{day[6:]}" if len(day) == 8 else ""
        _remember_about(P, dst, f"{info.get('title') or e.get('title')} {said}")
        nf = P / "media" / "news.json"
        d = json.loads(nf.read_text(encoding="utf-8")) if nf.exists() else {}
        d[dst.name] = {"channel": chan, "date": date, "title": info.get("title") or e.get("title"), "url": url, "start": round(start, 1), "said": said[:300]}
        nf.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
        out.append(f"{dst}  news {_probe(dst):.1f}s  {chan} · {date} · \"{(info.get('title') or '')[:80]}\"  at {start:.0f}s of {url}"
                   + (f"\n    the report says here: {said[:160]}" if said else ""))
    shutil.rmtree(tmp, ignore_errors=True)
    if not out:
        return f"no news clip found for '{query}'; try the case's names, the place and the year, or other words"
    (P / "media" / "CREDITS.txt").open("a", encoding="utf-8").write("\n".join(o.split("\n")[0] for o in out) + "\n")
    return "\n".join(out)


def clip_fits(project: str, media: str, text: str, about: dict | None = None, region: set | None = None) -> bool:
    """True when what a clip or photo SHOWS (its own title / description, else its file name) shares a word with the
    narration `text`. A photo of the right town but the wrong subject (a fire station for 'no strip clubs') is False.
    Use it when picking clips: a clip that does not fit its line is worse than a drawn graphic of that line."""
    P = _project(project) if isinstance(project, str) else project
    ab = about if about is not None else _about(P)
    own = ab.get(Path(media).name, "")
    own = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Za-z])(?=\d)", " ", own)        # "HoustonFireStation3" -> "Houston Fire Station 3"
    # its own title says what it shows; the file name only says what was searched for (a fire station found by "river oaks house")
    desc = _tokens(own if own.strip() and not own.startswith(("pexels", "http")) else Path(media).stem) - _PHOTO_WORDS - (region or set())
    said = _tokens(text) - (region or set())
    if desc and desc <= _ESTABLISHING:
        return True                      # a skyline / aerial / night shot of the city itself is b-roll for any line about it
    desc, said = _fam(desc), _fam(said)
    return any(x == y or (len(x) > 4 and len(y) > 4 and x[:5] == y[:5]) for x in desc for y in said)


def _visual_rules(P: Path, scenes: list, words: list) -> list:
    """Filler and repeats: every picture must come from what is said over it (not a generic map of the city), the
    same-looking picture never comes back within 90 s or more than twice, and no drawn showpiece is used over and over."""
    probs = []
    from collections import Counter
    df = Counter(t for s in scenes for t in _tokens(" ".join(map(str, s.get("shows") or []))))
    common = {t for t, n in df.items() if n >= 5 and n > 0.25 * len(scenes)}            # the city's own name etc. is no evidence
    said_all = sorted(words, key=lambda w: w["s"])
    filler = []
    for s in scenes:
        a, b = float(s["start"]), float(s["end"])
        said = [w for w in said_all if a - 1.0 <= w["s"] < b + 1.0]
        st = _tokens(" ".join(w["w"] for w in said)) - common
        if not st:
            continue
        on = _tokens(" ".join(map(str, s.get("shows") or [])) + " " + Path(str(s.get("media") or "")).stem) - common
        hit = any(x == y or (len(x) > 4 and len(y) > 4 and x[:5] == y[:5]) for x in st for y in on)
        if not hit and not s.get("bite") and not any(_shown(it, [str(x) for x in s.get("shows") or []]) for it in _named(said)):   # a sound bite shows its speaker
            filler.append(s)
            probs.append(f"{s.get('name')}: nothing on screen comes from what is said here ('{' '.join(w['w'] for w in said)[:70]}'); "
                         "draw or show THIS line (its place, number, object, action), never a generic filler picture")
    about = _about(P)
    moment = lambda s, m: " ".join(map(str, s.get("shows") or [])) if s.get("media_start") is not None else (about.get(Path(m).name) or Path(m).stem)   # noqa: E731 - one moment cut from a long report: the file's name says nothing, what was looked at does
    stems = [_tokens(Path(str(s.get("media"))).stem) for s in scenes if s.get("media")]
    rc = Counter(t for st in stems for t in st)
    region = {t for t, n in rc.items() if stems and n >= 3 and n > 0.2 * len(stems)}   # the city / state every clip names
    for s in scenes:                     # a clip's label must name what the clip shows, not a nearby place or topic
        m = str(s.get("media") or "")
        if s.get("kind") not in ("footage", "photo") or not m or s.get("bite"):
            continue
        a, b = float(s["start"]), float(s["end"])
        line = " ".join(w["w"] for w in said_all if a - 2.0 <= w["s"] < b + 2.0)
        # geo_brief: the subject every scene names (the bridge, the pipeline) and the words every photo search shared are what
    # its photos show, so they count there
        if s.get("media_start") is not None:       # a moment of a report: its `shows` was compared with the line above
            continue
        if not clip_fits(P, m, line, about, set() if _pack_of(P) == "geo_brief" else region | common):
            probs.append(f"{s.get('name')}: the clip shows '{moment(s, m)[:60]}', which is not what is "
                         f"said here ('{line[:60]}'); use a clip of THIS line or draw it (its overlay text does not change the picture)")
            continue
        names = set()
        for sh in map(str, s.get("shows") or []):
            ws = sh.split()
            if any(_norm(w) in common or _norm(w) in region for w in ws) and "," in sh:
                continue                     # "Houston, Texas": the city and its state, not a subject
            title = len(ws) <= 4 and all(w[:1].isupper() or w.lower() in _SMALL for w in ws)
            names |= {_norm(w) for k, w in enumerate(ws) if w[:1].isupper() and (k or title) and len(_norm(w)) > 3}
        names -= common | _SMALL | _FILLER_STOP | _GEO_STOP | region
        desc = _tokens(Path(m).stem + " " + about.get(Path(m).name, ""))
        if names and not any(x == y or (len(x) > 4 and len(y) > 4 and x[:5] == y[:5]) for x in names for y in desc):
            probs.append(f"{s.get('name')}: its label names {', '.join(sorted(names))} but the picture is "
                         f"'{moment(s, m)[:60]}'; use a clip OF that, or label what the clip shows")
    for s in scenes:                     # a number card is a picture of its number, never big text on an empty ground
        args = _scene_args(P, s.get("name", ""), "graphic") if s.get("kind", "graphic") == "graphic" else None
        if not args or args.get("tpl") != "num":
            continue
        val = str(args.get("pre", "")) + str(args.get("to", args.get("v", "")))
        if not re.search(r"\d", val):
            probs.append(f"{s.get('name')}: number card '{val}' has no number in it; words like 'thousands' go on a map, "
                         "photo or icons, not a big-number card")
        elif not (args.get("map") or args.get("img") or (args.get("icon") and args.get("n"))):
            probs.append(f"{s.get('name')}: number card {val}{args.get('unit', '')} on an empty ground; give it a picture of what it "
                         "counts: map (the place), img (a photo or still of the thing) or icon + n (a row of icons)")
    seen, count = {}, Counter()
    for s in scenes:
        if s.get("kind", "graphic") != "graphic":
            continue
        args = _scene_args(P, s.get("name", ""), "graphic")
        if not args:
            continue
        sig = _visual_sig(args)
        count[sig] += 1
        a = float(s["start"])
        if sig in seen and a - seen[sig][1] < 90:
            probs.append(f"{s.get('name')}: looks the same as {seen[sig][0]} ({a - seen[sig][1]:.0f}s ago: same template, place and "
                         "drawing); show something new for this line")
        elif count[sig] == 3:
            probs.append(f"{s.get('name')}: the same-looking picture a 3rd time ({json.loads(sig).get('tpl')}); at most twice per video")
        seen[sig] = (s.get("name"), a)
    gr = [s for s in scenes if s.get("kind", "graphic") == "graphic"]
    kinds = Counter((s.get("tpl") or s.get("type") or "") for s in gr)
    cap = max(3, int(len(gr) * 0.12))
    for k, n in kinds.items():
        if k and k not in _MAPLIKE and n > cap:
            probs.append(f"variety: the '{k}' drawing is used {n} times; at most {cap}: past that it reads as the same picture again")
    return probs


def i_last(s: dict, scenes: list) -> bool:
    """False for the last scene (an end card may be short)."""
    return s is not scenes[-1]


def _mix_rules(scenes: list, total: float, look: str, wild: bool = False) -> list:
    """Mixing and repetition: footage never in long runs (a clip, then graphics, then a clip), the same graphic
    template never twice in a row or overused, the same clip file never shown twice within a minute, few text-only
    screens. city_lens pace: 3-6 s per picture (2-3 s filler cuts were rejected as too fast and meaningless)."""
    probs, run, grun = [], 0, 0
    tp = lambda s: s.get("tpl") or s.get("type") or ""   # noqa: E731
    is_clip = lambda s: s.get("kind") in ("footage", "photo")   # noqa: E731
    seen_media = {}
    for i, s in enumerate(scenes):
        nm, a = s.get("name", f"#{i + 1}"), float(s["start"])
        run = run + (0 if s.get("bite") else 1) if is_clip(s) else 0      # a person speaking is not a stock clip
        grun = 0 if is_clip(s) else grun + 1
        if run == (5 if wild else 3):   # a wildlife film may follow one behaviour over a few shots
            probs.append(f"{nm}: {run} footage scenes in a row; mix them: at most {run - 1} clips, then a graphic (no 'stock block, graphics block' pattern)")
        if look == "city_lens" and grun == 6:
            probs.append(f"{nm}: 6 graphics in a row with no footage; put a clip of that city between them")
        if i and not is_clip(s) and tp(s) and tp(s) == tp(scenes[i - 1]) and not (s.get("part_of") and s.get("part_of") == scenes[i - 1].get("part_of")):   # one long card cut in parts
            probs.append(f"{nm}: the same template '{tp(s)}' twice in a row; use another kind of picture")
        m = str(s.get("media") or "")
        if m and "media_start" in s:             # another moment of a long report is another picture
            m = f"{m} at {round(float(s['media_start']) / 3) * 3}s"
        if is_clip(s) and m:
            if m in seen_media and a - seen_media[m] < 60:
                probs.append(f"{nm}: clip {Path(m).name} was already shown {a - seen_media[m]:.0f}s ago; use another clip")
            seen_media[m] = a
    gr = [s for s in scenes if not is_clip(s) and tp(s)]
    if gr:
        from collections import Counter
        cnt = Counter(tp(s) for s in gr)
        top, n = cnt.most_common(1)[0]
        if len(gr) >= 20 and n / len(gr) > 0.25:
            probs.append(f"variety: '{top}' is {n} of {len(gr)} graphics ({n / len(gr):.0%}); keep any one template under 25 %")
        if len(gr) >= 40 and len(cnt) < 10:
            probs.append(f"variety: only {len(cnt)} kinds of graphic in {len(gr)} graphics; use at least 10 (maps, tilted map, line map, cards, "
                         "charts, lanes, compare, cycle, table, icons, 3D city, cross-section, archive photo...)")
        texts = [s for s in gr if tp(s) in _TEXT_ONLY]
        if total and len(texts) > max(1, total // 40):
            probs.append(f"variety: {len(texts)} text-only screens; at most one per 40 s (put words on a map or card instead)")
    if look == "city_lens":
        for s in scenes:
            d = float(s["end"]) - float(s["start"])
            lim = 6.5 if is_clip(s) else 8.0
            if d > lim + 0.05:
                probs.append(f"{s.get('name')}: {d:.1f}s; too long for one picture (max {lim} s for this kind); give the line a second picture of what it says")
            if d < 2.5 and i_last(s, scenes):
                probs.append(f"{s.get('name')}: {d:.1f}s; too short to read; one picture per idea, 3-6 s each (the owner found 2-3 s cuts too fast)")
            if not is_clip(s) and len(s.get("hooks") or []) < max(2, int(d / 2.5)):
                probs.append(f"{s.get('name')}: something new must appear every ~2.5 s; {len(s.get('hooks') or [])} hooks in {d:.1f}s")
        custom = [s for s in scenes if s.get("kind") == "graphic" and (s.get("tpl") or "").split("_")[0] not in _CITY_LENS_KINDS]
        if total > 90 and len(custom) < total // 60:
            probs.append(f"custom: {len(custom)} graphics drawn for this video's own lines; draw at least one per minute "
                         f"({int(total // 60)}) with tpl.js register(): a picture of exactly what that sentence says, not a ready kind")
        if scenes and not 3.8 <= total / len(scenes) <= 6.0:
            probs.append(f"pace: {total / len(scenes):.1f}s per scene on average; city_lens wants 3.8-6 s (one picture per idea, never filler cuts)")
    return probs


def _code_shape(src: str) -> set:
    """A scene file's drawing code with its words and numbers taken out, as 6-token shingles: two scenes with the same
    shape are the same picture with other labels."""
    src = re.sub(r"//[^\n]*|/\*.*?\*/", " ", src, flags=re.S)
    src = re.sub(r"`(?:[^`\\]|\\.)*`|'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"", "S", src)
    toks = re.findall(r"[A-Za-z_]\w*|\S", re.sub(r"\d+(?:\.\d+)?", "0", src))
    return {" ".join(toks[i:i + 6]) for i in range(max(0, len(toks) - 5))}


_HERO = ("bridge", "kremlin", "skyline", "govBuilding", "factory", "mine", "road", "calendar", "tearDate", "iconGrid",
         "table", "pylons", "dotField",
         # small_print settings and papers
         "palace", "parliament", "study", "court", "village", "blocks", "heaps", "ruins", "decree", "letter", "quote",
         "cards", "timeline", "stat", "typeWord", "act",
         # money_desk objects and charts
         "house", "car", "bill", "card", "piggy", "bank", "wallet", "cart", "bars", "lineChart", "donut", "split", "versus",
         "steps", "headline",
         # prep_desk objects
         "terrace", "pylon", "generator", "torch", "candle", "radio", "tins", "shelf", "waterBottles", "stove", "fire",
         "crops", "ukMap", "jam", "siren", "blastCloud")
DRAW_PER_LINE = ("geo_brief", "small_print", "money_desk", "prep_desk")   # looks where every line is drawn new (no templates, no repeats)


def _hero_parts(src: str) -> set:
    """The big drawn subjects a geo_brief scene uses ('bridge:side', 'bridge:low', 'kremlin', 'map:region', ...)."""
    out = set()
    for m in re.finditer(r"\b[BSMR]\.(" + "|".join(_HERO) + r")\(", src):
        name = m.group(1)
        if name == "bridge":
            call = src[m.end():m.end() + 240].split("B.", 1)[0]
            v = re.search(r"view:\s*['\"](\w+)['\"]", call)
            name = f"bridge:{v.group(1) if v else 'side'}"
        out.add(name)
    out |= {f"map:{n}" for n in re.findall(r"/@scene/([\w-]+)\.svg", src)}
    return out


def _cold_open_rules(P: Path, plan: dict, scenes: list, words: list, total: float) -> list:
    """small_print's cold open (the first 45-60 s, measured on the reference): a dated or numbered moment first, 4+ hard
    facts in 45 s, the title question by 65 s, 2+ open loops teased early and paid off later, no act card before 40 s,
    and no opening picture over 4.5 s."""
    probs, story = [], plan.get("story") or {}
    said = sorted(words, key=lambda w: w["s"])
    if scenes:
        a, b = float(scenes[0]["start"]), float(scenes[0]["end"])
        if not _named([w for w in said if a - 0.05 <= w["s"] < b]):
            probs.append(f"opening: the first picture's line has no date, number or name ('{' '.join(w['w'] for w in said if w['s'] < b)[:70]}'); "
                         "start on one precise, dated moment or a startling number (see the cold open in the README)")
    for s in scenes:
        f = P / "scenes" / f"{s.get('name', '')}.html"
        if float(s["start"]) < 40 and f.exists() and "S.act(" in f.read_text(encoding="utf-8"):
            probs.append(f"{s.get('name')}: an act card at {float(s['start']):.0f}s; the cold open (facts, stakes, the question, the teasers) "
                         "comes first, Act 1 only after about 45-60 s")
        if float(s["start"]) < 45 and float(s["end"]) - float(s["start"]) > 4.55:
            probs.append(f"{s.get('name')}: {float(s['end']) - float(s['start']):.1f}s in the opening; keep opening pictures to 4.5 s")
    facts = _named([w for w in said if w["s"] < 45])
    if total > 60 and len(facts) < 4:
        probs.append(f"opening: only {len(facts)} hard facts (dates, numbers, names) in the first 45 s ({', '.join(facts)}); stack 4-6, one picture "
                     "each. If the script opens slowly, rewrite its opening in the cold-open shape and tell the owner")
    qa = story.get("question_at")
    if total > 60 and (qa is None or float(qa) > 65):
        probs.append("opening: story.question_at is missing or after 65 s; ask the title question (spoken and shown) by 30-60 s")
    loops = story.get("loops") or []
    early = [l for l in loops if float(l.get("tease_at", 1e9)) < 75]
    if total > 60 and len(early) < 2:
        probs.append(f"opening: {len(early)} open loops teased in the first 75 s; tease 2-3 hidden answers right after the question "
                     "(story.loops [{tease, tease_at, payoff_at}]) and pay each one off later")
    for l in loops:
        ta, pa = float(l.get("tease_at", 0)), l.get("payoff_at")
        if pa is None or float(pa) <= ta or float(pa) > total + 0.5:
            probs.append(f"opening: the loop '{l.get('tease', '?')}' has no payoff after its tease (payoff_at {pa}); pay it off later in the video")
    return probs


def _geo_brief_rules(P: Path, scenes: list, words: list, total: float, look: str = "geo_brief") -> list:
    """geo_brief and small_print: the narration draws the picture. Every graphic says in `draw` what was drawn for its own line (in the
    line's words), no two scenes draw nearly the same thing, there are no templates, one picture per idea (2.5-7 s,
    3-5.5 s on average), and no scene file is a copy of another with new labels."""
    from collections import Counter
    probs = []
    said_all = sorted(words, key=lambda w: w["s"])
    draws = []
    for s in scenes:
        nm, a, b = s.get("name", "?"), float(s["start"]), float(s["end"])
        d = b - a
        if s.get("tpl"):
            probs.append(f"{nm}: uses tpl '{s['tpl']}'; geo_brief has no templates: draw THIS line from the brief.js parts")
        if d > 7.05:
            probs.append(f"{nm}: {d:.1f}s for one picture (max 7 s); give the rest of the sentence its own picture")
        if s.get("kind", "graphic") != "graphic":
            continue
        dr = str(s.get("draw") or "").strip()
        if len(dr.split()) < 4:
            probs.append(f"{nm}: `draw` is missing or too short; write what this scene draws for its line, in the line's words "
                         "(\"arch bridge at night, two missile trails hit the rail deck, fire on the rail side\")")
            continue
        line = " ".join(w["w"] for w in said_all if a - 1.0 <= w["s"] < b + 1.0)
        st, dt = _tokens(line), _tokens(dr)
        if st and not any(x == y or (len(x) > 4 and len(y) > 4 and x[:5] == y[:5]) for x in st for y in dt) \
                and not any(_shown(it, [dr]) for it in _named([w for w in said_all if a - 1.0 <= w["s"] < b + 1.0])):
            probs.append(f"{nm}: what it draws ('{dr[:60]}') has nothing from its line ('{line[:70]}'); draw what THIS line says")
        draws.append((nm, a, dt))
    for i, (n1, a1, t1) in enumerate(draws):
        for n2, a2, t2 in draws[i + 1:]:
            if t1 and t2 and len(t1 & t2) / len(t1 | t2) >= 0.6:
                probs.append(f"{n2}: draws nearly the same picture as {n1} ({a2 - a1:.0f}s earlier); every line gets its own picture")
                break
    body = [s for s in scenes if look != "small_print" or float(s["start"]) >= 45] or scenes   # small_print's cold open is quicker
    btotal = sum(float(s["end"]) - float(s["start"]) for s in body)
    if body and btotal and not 3.0 <= btotal / len(body) <= 5.5:
        probs.append(f"pace: {btotal / len(body):.1f}s per picture on average; {look} wants 3-5.5 s (one picture per sentence or clause)")
    clips = [s for s in scenes if s.get("kind") in ("footage", "photo")]
    share = sum(float(s["end"]) - float(s["start"]) for s in clips) / total if total else 0
    if look == "geo_brief" and total > 60 and (share < 0.10 or len(clips) < int(total // 30)):
        probs.append(f"photos: {len(clips)} real photo/footage scenes, {share:.0%} of the runtime; geo_brief wants at least "
                     f"{max(1, int(total // 30))} and 10 %+: a real photo of each person, ship, bridge, place or attack named "
                     "(find kind=wiki with its exact name), darkened, with an overlay")
    prev, count = set(), Counter()
    graphics = [s for s in scenes if s.get("kind", "graphic") == "graphic"]
    for s in graphics:
        f = P / "scenes" / f"{s.get('name', '')}.html"
        parts = _hero_parts(f.read_text(encoding="utf-8")) if f.exists() else set()
        for part in sorted(parts & prev):
            if not part.startswith("map:"):
                probs.append(f"{s.get('name')}: the same {part} as the scene before; show it another way (another view, a photo, "
                             "a map, a close-up) or show something else from this line")
        count.update(parts)
        prev = parts
    places = [s for s in graphics if (P / "scenes" / f"{s.get('name', '')}.html").exists()
              and "B.night(" in (P / "scenes" / f"{s.get('name', '')}.html").read_text(encoding="utf-8")]
    flat = [s.get("name") for s in places if "B.layers(" not in (P / "scenes" / f"{s.get('name', '')}.html").read_text(encoding="utf-8")]
    if look == "geo_brief" and len(places) >= 4 and len(flat) > len(places) / 2:
        probs.append(f"depth: {len(flat)} of {len(places)} drawn places are flat ({', '.join(flat[:6])}); build at least half of them in "
                     "B.layers (sky far, water middle, bridge/boats near) so the camera moves through the place")
    for part, n in count.items():
        cap = max(3, round(len(graphics) * (0.15 if part.startswith("map:") else 0.13)))
        if n > cap:
            probs.append(f"variety: {part} is drawn in {n} scenes (at most {cap}); the viewer sees the same picture again: use "
                         "its other views (bridge view 'low' or 'top'), real photos, maps, or draw what else the line names")
    shapes = []
    for s in scenes:
        f = P / "scenes" / f"{s.get('name', '')}.html"
        if s.get("kind", "graphic") == "graphic" and f.exists() and "S.act(" not in f.read_text(encoding="utf-8"):
            sh = _code_shape(f.read_text(encoding="utf-8"))           # (act title cards are meant to match: they are the chapters)
            for n0, sh0 in shapes:
                if sh and sh0 and len(sh & sh0) / len(sh | sh0) >= 0.85:
                    probs.append(f"{s.get('name')}: its scene file is {n0}'s drawing with new labels; draw this line's own picture")
                    break
            shapes.append((s.get("name"), sh))
    return probs


_TEXT_KEYS = {"text", "title", "label", "sub", "caption", "big", "hl", "kick", "quote"}


def _scene_texts(P: Path, s: dict) -> tuple:
    """The on-screen strings of a scene's page (from the JSON params in scenes/<name>.html or _over.html) and whether it
    draws a stand-in person icon."""
    texts, icon_person = [], False
    for f in (P / "scenes" / f"{s.get('name')}.html", P / "scenes" / f"{s.get('name')}_over.html"):
        if not f.exists():
            continue
        src = f.read_text(encoding="utf-8", errors="ignore")
        icon_person |= bool(re.search(r'"icon"\s*:\s*"person"', src))
        for k, v in re.findall(r'"(\w+)"\s*:\s*"((?:[^"\\]|\\.)*)"', src):
            if k in _TEXT_KEYS and len(v.split()) >= 4:
                texts.append(v)
    return texts, icon_person


def _copy_run(text: str, spoken: list) -> int:
    """Longest run of words in `text` that the narrator says in the same order."""
    t = [w for w in (_norm(x) for x in text.split()) if w]
    best = 0
    for i in range(len(t)):
        for j in range(len(spoken)):
            k = 0
            while i + k < len(t) and j + k < len(spoken) and t[i + k] == spoken[j + k]:
                k += 1
            best = max(best, k)
    return best


def _wildlife_rules(P: Path, scenes: list, words: list, total: float) -> list:
    """plan.genre == "wildlife" (the owner's documentary rules, 2026-12-15): the best visual per line instead of a fixed
    graphics share. Real people as real photos (never a person icon), on-screen text that never repeats the narration,
    and enough real pictures (footage, or photo stills inside graphics) that the film is not all drawings."""
    probs, real = [], 0.0
    for s in scenes:
        a, b, name = float(s["start"]), float(s["end"]), s.get("name")
        spoken = [_norm(w["w"]) for w in words if a - 0.05 <= w["s"] < b]
        texts, icon_person = _scene_texts(P, s)
        if icon_person:
            probs.append(f"{name}: a person icon stands in for a real person; use a real, licensed photo of them (Wikimedia "
                         "Commons, an official or press page, or one the owner supplies), a different one each time they return")
        for t in texts:
            ws = [w for w in t.split() if w[:1].isalpha() and w.lower() not in _SMALL]
            if ws and sum(w[0].isupper() for w in ws) >= 0.8 * len(ws) and not t.isupper():
                continue                                  # a proper name or title (a journal, a person): showing it is fine
            n, run = len(t.split()), _copy_run(t, spoken)
            if run >= 5 or (n >= 4 and run >= 0.8 * n):
                probs.append(f"{name}: on-screen text '{t[:60]}' repeats the narration; show the takeaway in 2-5 words "
                             "(a keyword, a comparison or an analogy), not the sentence")
        src = "".join(f.read_text(encoding="utf-8", errors="ignore") for f in
                      (P / "scenes" / f"{name}.html",) if f.exists())
        if s.get("kind") in ("footage", "photo") or re.search(r'"(image|photo)"\s*:\s*"[^"]+\.(jpe?g|png|webp)"', src, re.I):
            real += b - a
    if total > 60 and real / total < 0.25:
        probs.append(f"real pictures: {real / total:.0%} of the runtime is real footage or photos; a wildlife film wants about "
                     "25 %+ (behaviour, hunting, habitat and features as real footage of THAT action; animation only for "
                     "what a camera cannot see; charts for numbers)")
    return probs


def _fed_case_rules(P: Path, scenes: list) -> list:
    """fed_case: the footage is real TV news of the case (the `news` tool), not stock. At most a third of the footage
    scenes may be stock, and never two news scenes on the same moment of the same report."""
    try:
        nj = json.loads((P / "media" / "news.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        nj = {}
    foot = [s for s in scenes if s.get("kind") in ("footage", "photo") and s.get("media")]
    stock = [s for s in foot if Path(str(s["media"])).name not in nj and not str(s.get("source", "")).strip()]
    probs = []
    if foot and len(stock) > len(foot) / 3:
        probs.append(f"footage: {len(stock)} of {len(foot)} footage scenes are stock ({', '.join(s['name'] for s in stock[:6])}); fed_case "
                     "footage is real TV news of this case: call `news` with the case's names, place and year and that scene's line "
                     "(stock only where it finds nothing; set \"source\" on a scene that uses the owner's own clip)")
    seen = {}
    for s in foot:
        nm = Path(str(s["media"])).name + (f" at {round(float(s['media_start']) / 3) * 3}s" if "media_start" in s else "")
        if nm in seen and not s.get("bite"):
            probs.append(f"{s['name']}: the same news clip as {seen[nm]}; fetch another moment (`news` with this line) or another report")
        if not s.get("bite"):                       # a bite plays its own moment; another moment of that report may be b-roll
            seen[nm] = s["name"]
    try:
        made = json.loads((P / "voice" / "sentences.json").read_text(encoding="utf-8")).get("bites") or []
    except (OSError, ValueError):
        made = []
    total = sum(float(s.get("end", 0)) - float(s.get("start", 0)) for s in scenes)
    if total > 90 and len(made) < int(total // 60):
        probs.append(f"sound bites: {len(made)} in {total:.0f}s; the look lets real people speak about once a minute (interviews, prosecutors, anchors): "
                     "call `bites` with moments from the news clips, right after the line that sets each one up")
    for b in made:
        on = next((s for s in scenes if s.get("bite") and float(s["start"]) - 0.6 <= b["at"] and b["end"] <= float(s["end"]) + 0.6), None)
        if not on:
            probs.append(f"sound bite at {b['at']}s ('{b['text'][:50]}'): no scene with \"bite\": true covers it")
        elif on.get("kind") == "graphic":           # a voice over a real photo of the speaker: no lips to match
            continue
        elif Path(str(on.get("media"))).name != Path(b["media"]).name or abs((float(on.get("media_start", -9)) - float(on["start"])) - (b["media_start"] - b["at"])) > 0.05:
            probs.append(f"{on['name']}: lips and sound do not match; use media {b['media']} with media_start {b['media_start'] - b['at'] + float(on['start']):.2f}")
    return probs + _name_plates(P, scenes)


_PLATE = re.compile(r"""\bwho:\s*(["'`])((?:(?!\1).)+)\1""")


def _name_plates(P: Path, scenes: list) -> list:
    """fed_case: a name on news footage is read as the name of whoever is on screen. An official's name over pictures of an arrested
    person calls that person a criminal official (Guard Shack, 2026-12-26), so every named clip says who is on screen."""
    probs = []
    for s in scenes:
        if s.get("kind") != "footage":
            continue
        page = P / "scenes" / f"{s.get('name')}.html"
        hit = _PLATE.search(page.read_text(encoding="utf-8")) if page.exists() else None
        who = str(s.get("who") or (hit.group(2) if hit else "")).strip()
        if not who:
            continue
        seen = s.get("on_screen")
        if seen not in ("speaker", "others"):
            probs.append(f"{s['name']}: the name plate {who!r} is on news footage; open its frames and set \"on_screen\": \"speaker\" (that person is the one "
                         "we see, all the time the name is up) or \"others\" (anyone else is seen)")
        elif seen == "others" and not who.upper().startswith("VOICE"):
            probs.append(f"{s['name']}: {who} is heard while other people are on screen; write \"VOICE: {who}\", or put the voice over a real photo of them (card bite_photo)")
    return probs


_SHOTS = ("wide", "medium", "close", "insert", "top", "low", "card", "cctv")


_MOODS = ("calm", "funny", "smug", "tense", "angry", "disaster", "sad", "win")
_SAD = re.compile(r"\b(passed away|before (he|she|they|clara|mom|dad|my \w+) (died|passed)|(he|she|they) (died|passed)|funeral|grave|buried|widow(er)?|"
                  r"my late (wife|husband|mother|father|mom|dad|son|daughter|brother|sister)|cancer|hospice|in (loving )?memory)\b", re.I)
_BILL = re.compile(r"^(receipt|scoreboard|tab|total|tally|bill|cost|invoice)s?$")


def _scoreboards(words: list) -> list:
    """The moments a list of amounts is read out ("forty thousand for..., thirty-five hundred in..."): [[amount, ...], ...]."""
    runs, run = [], []
    for q in [x for x in _amounts(words) if x["money"]]:
        if run and q["s"] - run[-1]["s"] > 6.5:
            runs.append(run)
            run = []
        run.append(q)
    runs.append(run)
    near = lambda r: any(_BILL.match(_norm(w["w"])) for w in words if r[0]["s"] - 7 <= w["s"] <= r[-1]["s"] + 3)      # noqa: E731
    return [r for r in runs if len(r) >= 3 and near(r)]


def _noted_cards(P: Path, scenes: list, words: list) -> list:
    """Cards the script itself asks for in square brackets ("[SPLIT-SCREEN RECEIPT: ...]"): each needs a card scene where it stands."""
    try:
        lines = (P / "script_tagged.txt").read_text(encoding="utf-8").split("\n")
    except OSError:
        return []
    from agent_kit import voices
    total, probs = max(1, len((P / "script.txt").read_text(encoding="utf-8").split())) if (P / "script.txt").exists() else 1, []
    for i, ln in enumerate(lines):
        m = re.fullmatch(r"\s*\[(.*\b(receipt|scoreboard|split.?screen|card|phone|email|citation|notice|bill)\b.*)\]\s*", ln, re.I)
        if not m or not words:
            continue
        n = sum(len(t["text"].split()) for t in voices.parse("\n".join(lines[:i]))["turns"])
        t = words[min(len(words) - 1, round(n * len(words) / total))]["s"]
        if not any(s.get("shot") == "card" and float(s["start"]) < t + 8 and float(s["end"]) > t - 3 for s in scenes):
            probs.append(f"script: it asks for [{m.group(1)[:70]}] at {t:.0f}s but no card scene is there; a scripted card is never skipped")
    return probs


def _payback_rules(scenes: list, words: list, total: float) -> list:
    """payback: all drawn, a new shot every few seconds, cut to whoever speaks, and the payoff shown first."""
    probs = []
    for run in _scoreboards(words):              # the closing receipt stays up while its numbers are read
        for q in run:
            sc = next((s for s in scenes if float(s["start"]) - 0.05 <= q["s"] < float(s["end"])), None)
            if sc and not (sc.get("shot") == "card" and sc.get("hero")):
                probs.append(f"{sc.get('name')}: {q['v']:,.10g} is read out as part of a bill ({run[0]['s']:.0f}-{run[-1]['s']:.0f}s) but the bill is not on screen; "
                             "one card (`\"shot\": \"card\", \"hero\": true`, V.finalBill or V.splitBill with V.rowsSaid) must stay up from the first amount to the last")
    for s in scenes:
        said = " ".join(w["w"] for w in words if float(s["start"]) - 0.05 <= w["s"] < float(s["end"]))
        if s.get("who") and s.get("mood") not in _MOODS:
            probs.append(f"{s.get('name')}: give it `mood` ({'|'.join(_MOODS)}): what its line feels like; the faces must fit it")
        elif _SAD.search(said) and s.get("who") and s.get("mood") != "sad":
            probs.append(f"{s.get('name')}: a sad line (\"{said[:60]}\") needs `mood`: sad, and calm, sad or worried faces")
    foot = [s["name"] for s in scenes if s.get("kind", "graphic") != "graphic"]
    if foot:
        probs.append(f"footage: {', '.join(foot[:6])}: payback is drawn only (3D set + cast + cards), no stock clips or photos")
    for i, s in enumerate(scenes):
        nm, d = s.get("name", f"#{i + 1}"), float(s["end"]) - float(s["start"])
        if s.get("shot") not in _SHOTS or not s.get("place"):
            probs.append(f"{nm}: give it `shot` ({'|'.join(_SHOTS)}) and `place` (the set it is in)")
            continue
        if s.get("hero") and s["shot"] == "card":
            if len(s.get("hooks") or []) < d / 3:
                probs.append(f"{nm}: a bill on screen for {d:.0f}s needs a new row, stamp or push every 2-3 s ({len(s.get('hooks') or [])} hooks)")
        elif d > 5.5:
            probs.append(f"{nm}: {d:.1f}s on one shot; cut to a new angle, a face or an insert (2-5 s a shot)")
        prev = scenes[i - 1] if i else {}
        if i and (s["shot"], s["place"], s.get("who")) == (prev.get("shot"), prev.get("place"), prev.get("who")) and s["shot"] != "card":
            probs.append(f"{nm}: the same shot of the same place and people as the scene before; change the size, the angle or the person")
        if i > 1 and s["shot"] == "card" == prev.get("shot") == scenes[i - 2].get("shot"):
            probs.append(f"{nm}: a third card in a row; go back to the people")
        on = {str(x).lower() for x in ([s["who"]] if isinstance(s.get("who"), str) else s.get("who") or [])}
        talk = [w.get("who") for w in words if float(s["start"]) - 0.05 <= w["s"] < float(s["end"]) and w.get("who") not in (None, "Narrator")]
        for name in dict.fromkeys(talk):
            if talk.count(name) > 3 and name.lower() not in on:
                probs.append(f"{nm}: {name} is speaking but is not in `who`; show the person who talks")
    if total > 240:
        days = [s for s in scenes if s.get("day")]
        if len(days) < 3:
            probs.append(f"acts: {len(days)} day cards; open each new day with V.dayCard (set \"day\": \"DAY 1\" on that scene), at least 3")
        if not any(s.get("payoff") for s in scenes if float(s["start"]) < 15):
            probs.append("cold open: start with 5-12 s of the payoff moment (set \"payoff\": true on it), then go back to day one")
    return probs


def check_plan(project: str) -> str:
    """Check <project>/plan.json against the voice before any scene is made: timing (gaps, overlaps, coverage, scene
    lengths), graphics share, bare footage, hooks on spoken words, and names/places/numbers that are said but not shown.
    Also prints each scene's spoken words next to what it shows, to check animals and objects by eye."""
    P = _project(project)
    pf = P / "plan.json"
    if not pf.exists():
        raise FileNotFoundError(f"no plan: write {pf} first (format in the guide)")
    plan = json.loads(pf.read_text(encoding="utf-8"))
    words = json.loads((P / "voice" / "words.json").read_text(encoding="utf-8")) if (P / "voice" / "words.json").exists() else []
    meta = P / "voice" / "sentences.json"
    vlen = json.loads(meta.read_text())["duration"] if meta.exists() else (words[-1]["e"] if words else 0)
    scenes = sorted(plan.get("scenes", []), key=lambda s: float(s.get("start", 0)))
    probs, rows = [], []
    story = plan.get("story") or {}
    if not story.get("question") or len(story.get("beats") or []) < 3:
        probs.append("story: write the question the video answers and at least 3 beats (hook, turns, payoff)")
    if not scenes:
        return "no scenes in plan.json"
    if abs(float(scenes[0]["start"])) > 0.05:
        probs.append(f"timing: the first scene starts at {scenes[0]['start']}, not 0")
    wild = str(plan.get("genre", "")).strip().lower() == "wildlife"   # the owner's wildlife-documentary rules
    total = graphics = 0.0
    for i, s in enumerate(scenes):
        name, a, b = s.get("name", f"#{i + 1}"), float(s["start"]), float(s["end"])
        d = b - a
        total += max(0, d)
        kind = s.get("kind", "graphic")
        if kind == "graphic" or (kind in ("footage", "photo") and s.get("overlay")):
            graphics += d if kind == "graphic" else d * 0.5
        if i + 1 < len(scenes) and abs(float(scenes[i + 1]["start"]) - b) > 0.05:
            gap = float(scenes[i + 1]["start"]) - b
            probs.append(f"{name}: {'gap' if gap > 0 else 'overlap'} of {abs(gap):.2f}s before {scenes[i + 1].get('name')}")
        if d < 1.5:
            probs.append(f"{name}: {d:.2f}s is too short to read; merge it with a neighbour")
        if d > (18.0 if s.get("hero") or s.get("bite") else 8.0 if kind == "graphic" else 10.0 if wild else 6.0):
            probs.append(f"{name}: {d:.2f}s is too long for one {kind} scene; split it or add new events every 2-3 s")
        if kind in ("footage", "photo") and not s.get("overlay") and d > 2.5:
            probs.append(f"{name}: bare {kind} for {d:.2f}s; add an overlay (label, number, pin, caption)")
        shows = [str(x) for x in s.get("shows") or []]
        if not shows:
            probs.append(f"{name}: `shows` is empty; list what is on screen in the narration's words")
        said = [w for w in words if a - 0.05 <= w["s"] < b]
        spoken = {_norm(w["w"]) for w in said}
        hooks = s.get("hooks") or []
        if kind == "graphic" and len(hooks) < 2 and not s.get("bite"):       # a real voice over a photo: the person speaks, nothing is hooked
            probs.append(f"{name}: {len(hooks)} hook move(s); a graphic needs at least 2 on spoken words")
        for h in hooks:
            word = str(h).split(":", 1)[-1].strip()
            if word and not any(_norm(word) == x or (len(_norm(word)) > 3 and x.startswith(_norm(word))) for x in spoken):
                probs.append(f"{name}: hook '{h}' is on a word not spoken in this scene")
        nxt = scenes[i + 1].get("shows") or [] if i + 1 < len(scenes) else []
        for item in _named(said) if not s.get("bite") else []:       # a sound bite: the speaker is on screen, the captions carry the words
            if not _shown(item, shows) and not _shown(item, [str(x) for x in nxt]):
                probs.append(f"{name}: says '{item}' but does not show it")
        rows.append(f"{name:<18} {a:6.2f}-{b:6.2f} {kind:<8} says: {' '.join(w['w'] for w in said)[:110]}\n"
                    f"{'':<41}shows: {', '.join(shows)}")
    end = float(scenes[-1]["end"])
    if plan.get("end"):                                  # a part of the voice only (a test or one section): its own end
        if end < float(plan["end"]) - 0.05:
            probs.append(f"timing: the last scene ends at {end:.2f}s, before the plan's end {plan['end']}s")
    elif end < vlen + 0.3:
        probs.append(f"timing: the last scene ends at {end:.2f}s but the voice runs to {vlen:.2f}s (end at voice + 1 s)")
    flashes = sum(1 for s in scenes for h in (s.get("hooks") or []) if str(h).split(":", 1)[0].strip().lower() == "flash")
    allowed = max(1, int(total // 30))
    if flashes > allowed:
        probs.append(f"flash: {flashes} flash hooks in {total:.0f}s; at most {allowed} (one per 30 s, only the biggest reveal). "
                     "Use punch, slam, wipe or highlight instead")
    if str(plan.get("look", "")).strip() == "city_lens":        # the owner wants plenty of real footage between the maps
        clips = [s for s in scenes if s.get("kind") in ("footage", "photo")]
        need, fshare = max(2, int(total // 20)), sum(float(s["end"]) - float(s["start"]) for s in clips) / total if total else 0
        if len(clips) < need or fshare < 0.25:
            probs.append(f"footage: {len(clips)} footage/photo scenes, {fshare:.0%} of the runtime; city_lens wants at least {need} "
                         "(one every ~20 s) and 25-40 % of the runtime: drone, street and archive footage of THAT city (search with "
                         "its name), each with a place tag or number on it")
    probs += _mix_rules(scenes, total, str(plan.get("look", "")).strip(), wild)
    if str(plan.get("look", "")).strip() in DRAW_PER_LINE:
        probs += _geo_brief_rules(P, scenes, words, total, str(plan.get("look", "")).strip())
    if str(plan.get("look", "")).strip() == "fed_case":
        probs += _fed_case_rules(P, scenes)
    if str(plan.get("look", "")).strip() == "payback":
        probs += _payback_rules(scenes, words, total) + _noted_cards(P, scenes, words)
    if str(plan.get("look", "")).strip() == "small_print":
        probs += _cold_open_rules(P, plan, scenes, words, total)
    probs += _visual_rules(P, scenes, words)
    share = graphics / total if total else 0
    if wild:
        probs += _wildlife_rules(P, scenes, words, total)
    elif share < 0.7:
        probs.append(f"graphics: {share:.0%} of the runtime is graphics (half credit for footage with an overlay); aim for 70 %+")
    for i in range(1, len(scenes)):
        if scenes[i].get("type") and scenes[i].get("type") == scenes[i - 1].get("type"):
            probs.append(f"{scenes[i].get('name')}: the same graphic type '{scenes[i]['type']}' twice in a row")
    head = f"plan: {len(scenes)} scenes, {total:.1f}s, graphics {share:.0%}, voice {vlen:.2f}s"
    verdict = "OK: no problems found" if not probs else f"{len(probs)} problem(s) to fix:\n- " + "\n- ".join(probs)
    return (f"{head}\n{verdict}\n\nNow check by eye that every animal, person, object and action said below is in its "
            f"`shows`:\n" + "\n".join(rows))


# ---- look -------------------------------------------------------------------------------------------------------

def look(path: str, frames: int = 8, times: str = "", at: float | None = None, duration: float = 30.0, size: int = 960,
         check: bool = False) -> str:
    """A contact sheet (one JPG) of a clip: `frames` frames spread over it, or the given times ("0.5,2,4").
    For an HTML scene file, JPG stills at `times`, `size` px wide (960 default; 1920 for full detail; no video is made).
    Returns the image path(s) to open."""
    p = Path(path).expanduser().resolve()
    if p.suffix.lower() == ".html":
        ts = times or "0.5,2,4"
        outdir = p.parent.parent / "look" if p.parent.name == "scenes" else p.parent
        extra = _scene_words(p.parent.parent, p.stem, at, duration) if p.parent.name == "scenes" else []
        page = _page(p)
        r = subprocess.run(["node", str(HERE / "scene.mjs"), "--html", str(page), "--stills", ts, "--outdir", str(outdir),
                            "--w", str(W), "--h", str(H), *(["--check", f"{duration:.2f}"] if check else []), *extra], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        ev = [json.loads(l) for l in r.stdout.splitlines() if l.startswith("{")]
        if not ev or ev[-1].get("event") != "done":
            raise RuntimeError((ev[-1] if ev else {}).get("message") or r.stderr[-600:])
        note = f"\npage errors: {ev[-1]['errors']}" if ev[-1].get("errors") else ""
        note += "".join(f"\nmust fix: {x}" for x in ev[-1].get("issues") or [])
        # half-size JPGs: plenty to spot cut-off text, overlaps and wrong pictures, at about a quarter of the image cost
        small = []
        for f in ev[-1]["stills"]:
            fp = Path(f)
            jp = outdir / (p.stem + fp.stem[len(page.stem):] + ".jpg") if fp.stem.startswith(page.stem) else fp.with_suffix(".jpg")
            if size and size < W:
                _run(["ffmpeg", "-hide_banner", "-y", "-i", str(fp), "-vf", f"scale={int(size)}:-2", "-q:v", "3", str(jp)])
                fp.unlink(missing_ok=True)
                small.append(str(jp))
            else:
                small.append(str(fp))
        return "\n".join(small) + note
    d = _probe(p)
    ts = [float(x) for x in times.split(",")] if times else [d * (i + 0.5) / frames for i in range(frames)]
    outdir = p.parent.parent / "look" if p.parent.name == "clips" else p.parent
    outdir.mkdir(parents=True, exist_ok=True)
    sheet = outdir / f"{p.stem}_sheet.jpg"
    tmp = outdir / f".{p.stem}_f"
    tmp.mkdir(exist_ok=True)
    for i, t in enumerate(ts):
        _run(["ffmpeg", "-hide_banner", "-y", "-ss", f"{min(t, max(0, d - 0.05)):.3f}", "-i", str(p), "-frames:v", "1",
              "-vf", "scale=480:-2", str(tmp / f"{i:03d}.jpg")])      # no drawtext: many ffmpeg builds lack it
    cols = min(4, len(ts))
    rows = (len(ts) + cols - 1) // cols
    _run(["ffmpeg", "-hide_banner", "-y", "-i", str(tmp / "%03d.jpg"), "-vf", f"tile={cols}x{rows}:padding=4:color=black",
          "-frames:v", "1", "-q:v", "3", str(sheet)])
    shutil.rmtree(tmp, ignore_errors=True)
    return f"{sheet}  ({len(ts)} frames of {d:.2f}s, left to right, top to bottom, at {', '.join(f'{t:.1f}s' for t in ts)})"


# ---- join -------------------------------------------------------------------------------------------------------

# sounds the owner banned (a woman's moan hidden in an 'impact', ...): their md5s, one per line. A banned file is
# never played, even if the library is refilled or a copy turns up under another name.
BLOCKED_SFX = Path.home() / ".videogen" / "sfx_removed" / "BLOCKED_MD5.txt"
_MD5: dict = {}


def _excluded_ids() -> set:
    """smart_editing.EXCLUDED_SFX_IDS (the app's by-ear ban list), read from its source so the kit stays light."""
    try:
        src = (REPO / "smart_editing.py").read_text(encoding="utf-8")
        m = re.search(r"EXCLUDED_SFX_IDS\s*=\s*frozenset\(\{([^}]*)\}", src)
        return set(re.findall(r'"([^"]+)"', m.group(1))) if m else set()
    except OSError:
        return set()


def _sfx_blocked(f: Path) -> bool:
    if f.stem in _excluded_ids():
        return True
    try:
        bad = {x.strip() for x in BLOCKED_SFX.read_text().split() if x.strip()}
    except OSError:
        return False
    if not bad:
        return False
    if f not in _MD5:
        import hashlib
        try:
            _MD5[f] = hashlib.md5(f.read_bytes()).hexdigest()
        except OSError:
            _MD5[f] = ""
    return _MD5[f] in bad


def _sfx_file(name: str, i: int) -> Path:
    p = Path(name).expanduser()
    if p.suffix and p.exists():
        if _sfx_blocked(p.resolve()):
            raise ValueError(f"sound effect {p.name} is banned (see {BLOCKED_SFX})")
        return p.resolve()
    d = SFX_ROOT / name
    files = [f for f in sorted(d.glob("*.*")) if f.suffix != ".json" and not _sfx_blocked(f)] if d.is_dir() else []
    if not files:
        cats = sorted(x.name for x in SFX_ROOT.iterdir() if x.is_dir()) if SFX_ROOT.exists() else []
        raise ValueError(f"no sound effect '{name}'; give a file path or one of: {', '.join(cats)}")
    # some library files are long beds (a 24 s 'ui', a 16 s 'impact'): pick only short one-shots unless the
    # category is a bed itself, so an effect never turns into background noise under the voice
    if name not in ("ambience", "cinematic"):
        short = [f for f in files if 0 < _sfx_len(f) <= 6.0]
        files = short or files
    return files[i % len(files)]


_SFX_LENS: dict = {}


def _sfx_len(f: Path) -> float:
    if f not in _SFX_LENS:
        try:
            _SFX_LENS[f] = duration(f)
        except Exception:
            _SFX_LENS[f] = 0.0
    return _SFX_LENS[f]


# longest an effect may ring (s); a short fade-out ends it. 0 = play the whole file. Override per effect with "len".
_SFX_MAX = {"riser": 5.0, "impact": 2.5, "transition": 2.0, "whoosh": 1.6, "ambience": 0, "cinematic": 0}


_RMS: dict = {}


def _rms_db(f: Path, seconds: float = 20.0) -> float:
    """Measured loudness (RMS dBFS over the first `seconds`) of a sound file, cached."""
    if f not in _RMS:
        try:
            out = subprocess.run(["ffmpeg", "-v", "error", "-t", str(seconds), "-i", str(f), "-ac", "1", "-ar", "11025", "-f", "f32le", "-"],
                                 capture_output=True, timeout=60).stdout
            import array
            a = array.array("f", out[: len(out) // 4 * 4])
            ms = sum(v * v for v in a) / max(1, len(a))
            _RMS[f] = 10 * math.log10(ms) if ms > 0 else -60.0
        except Exception:  # noqa: BLE001
            _RMS[f] = -25.0
    return _RMS[f]


# looks whose owner wants no ambience at all: join drops every ambience/cinematic bed for them
NO_AMBIENCE_LOOKS = ("money_desk", "prep_desk")
# looks whose owner wants no background music either: only the voice and short effects
NO_MUSIC_LOOKS = ("money_desk", "prep_desk")


def _plan_look(P: Path) -> str:
    try:
        return str(json.loads((P / "plan.json").read_text(encoding="utf-8")).get("look", "")).strip()
    except Exception:  # noqa: BLE001
        return ""


def _sound_profile(P: Path) -> tuple[dict, Path] | None:
    """The look pack's sound.json (music, levelled effects, matching ambience) when plan.json names a look that has one."""
    try:
        look = str(json.loads((P / "plan.json").read_text(encoding="utf-8")).get("look", "")).strip()
    except Exception:  # noqa: BLE001
        return None
    f = HERE / "looks" / look / "sound.json" if look else None
    if not f or not f.exists():
        return None
    return json.loads(f.read_text(encoding="utf-8")), f.parent


def _profile_sfx(prof: dict, name: str, i: int):
    """(file, gain dB, max length) for an effect name under a sound profile, or None when the profile drops it."""
    cat = name
    if cat not in prof["sfx"]:
        if cat in prof.get("alias", {}):
            cat = prof["alias"][cat]
        if cat is None:
            return None
        if cat not in prof["sfx"]:
            cat = "tick"
    c = prof["sfx"][cat]
    f = SFX_ROOT / c["files"][i % len(c["files"])]
    if not f.exists() or _sfx_blocked(f):
        return None
    return f, max(-30.0, min(12.0, float(c["rms"]) - _rms_db(f, 6))), float(c.get("len", 1.0))


def _profile_ambience(prof: dict, P: Path, plan_scenes: list, end: float) -> list:
    """Ambience segments [(file, start, dur, gain)] that match what each scene shows; neighbours with the same bed merge."""
    amb = prof.get("ambience") or {}
    segs = []
    for sc in plan_scenes:
        kind = sc.get("kind")
        hp = P / "scenes" / f"{sc.get('name')}.html"
        src = hp.read_text(encoding="utf-8") if kind == "graphic" and hp.exists() else ""
        is_map = kind == "graphic" and any(k in src for k in ("C.sat(", "makeCity(", "_sat.json", "B.night(", "B.water("))   # geo_brief: drawn places
        if kind == "graphic" and not is_map:
            continue
        words = " ".join([str(sc.get("name", "")), str(sc.get("media", "")), str(sc.get("draw", ""))] + [str(x) for x in sc.get("shows") or []]).lower()
        pick = None
        for r in amb.get("rules", []):
            if any((w == "*footage" and kind in ("footage", "photo")) or (w != "*footage" and w in words) for w in r["words"]):
                pick = r
                break
        if not pick:
            continue
        files = [SFX_ROOT / f for f in pick["files"] if (SFX_ROOT / f).exists()]
        if not files:
            continue
        f = files[len(segs) % len(files)]
        lvl = float(amb.get("footage_rms" if kind in ("footage", "photo") else "graphic_rms", -46))
        a, b = float(sc["start"]), min(float(sc["end"]), end)
        if segs and segs[-1][0] == f and abs(segs[-1][1] + segs[-1][2] - a) < 0.05:
            segs[-1] = (f, segs[-1][1], b - segs[-1][1], max(segs[-1][3], lvl - _rms_db(f)))
        elif b > a:
            segs.append((f, a, b - a, lvl - _rms_db(f)))
    return segs


EXPORT_CRF = {"payback": 21}       # flat cartoons: a quality target, not a fixed 14 Mbit/s (12 minutes = 100-200 MB, not 1 GB)


def _aac() -> str:
    """Apple's AAC encoder where ffmpeg has it: ffmpeg's own one left single-sample clicks up to +2.6 dB over the limiter (2026-12-26)."""
    if sys.platform != "darwin":
        return "aac"
    got = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    return "aac_at" if " aac_at " in got else "aac"


def join(project: str, clips: list, voice: str = "", music: str = "", music_db: float = -20.0, sfx: list | None = None,
         out: str = "", tail: float = 1.0, voice_end: float = 0.0) -> str:
    """Join clips (paths or names in clips/, in order) into final.mp4 with the voice, music under it (ducked while the voice
    speaks) and sound effects: sfx = [{"at": 12.4, "sound": "whoosh", "db": -8}, ...] (sound: a file or a category folder).
    The picture must cover the voice; `tail` seconds of picture after the voice ends are kept. voice_end: use the voice only up
    to this time (a test of the first minutes: end it at a sentence's end)."""
    P = _project(project)
    files = []
    for c in clips:
        f = Path(str(c)).expanduser()
        if not f.is_absolute():
            f = P / "clips" / (f.name if f.suffix else f.name + ".mp4")
        if not f.exists():
            raise FileNotFoundError(f"no clip: {f}")
        files.append(f.resolve())
    if not files:
        raise ValueError("no clips")
    lst = P / "clips" / ".join_list.txt"
    lst.write_text("".join(f"file '{f}'\n" for f in files), encoding="utf-8")
    pic = P / "clips" / ".joined_picture.mp4"
    _run(["ffmpeg", "-hide_banner", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(pic)])
    vid_len = duration(pic)
    if not voice:
        meta = P / "voice" / "sentences.json"
        voice = json.loads(meta.read_text())["voice"] if meta.exists() else ""
    inputs, filters, mix = ["-i", str(pic)], [], []
    k = 1
    voice_len = 0.0
    if voice:
        voice_len = duration(voice)
        inputs += ["-i", str(Path(voice).expanduser())]
        cut = ""
        if voice_end and 0 < voice_end < voice_len:      # a part of the voice only (a test): end cleanly with a short fade
            voice_len = float(voice_end)
            cut = f"atrim=0:{voice_len:.3f},afade=t=out:st={max(0, voice_len - 0.3):.3f}:d=0.3,"
        filters.append(f"[{k}:a]{cut}aresample=48000,aformat=channel_layouts=stereo,asplit=2[vo][vkey]")
        mix.append("[vo]")
        k += 1
    end = min(vid_len, (voice_len + tail) if voice_len else vid_len)
    prof = _sound_profile(P)                 # a look pack with its own sound (city_lens): its bed, soft effects, ambience
    scored = ""
    if prof and prof[0].get("score") and not music:      # fed_case: a score cut to the chapters, not one looped bed
        from agent_kit import score as _score
        pl = json.loads((P / "plan.json").read_text(encoding="utf-8"))
        music, music_db = str(_score.build(P, end, prof[0], pl)), float(prof[0]["score"].get("db", 0))
        scored = _score.credit(pl, prof[0])
    if _plan_look(P) in NO_MUSIC_LOOKS:
        music, prof = "", None
    if prof and not music:
        music, music_db = str(prof[1] / prof[0]["music"]), float(prof[0].get("music_db", music_db))
    if music:
        mp = Path(music).expanduser()
        if not mp.exists() and (MUSIC_ROOT / music).exists():
            mp = MUSIC_ROOT / music
        inputs += ["-stream_loop", "-1", "-i", str(mp)]
        filters.append(f"[{k}:a]aresample=48000,aformat=channel_layouts=stereo,volume={music_db}dB,"
                       f"afade=t=in:d=1.5,afade=t=out:st={max(0, end - 2.5):.2f}:d=2.5[mu0]")
        if voice:
            duck = (prof[0].get("duck") if prof else "") or "threshold=0.03:ratio=6:attack=40:release=600"
            filters.append(f"[mu0][vkey]sidechaincompress={duck}[mu]")
        else:
            filters.append("[mu0]anull[mu]")
        mix.append("[mu]")
        k += 1
    elif voice:
        filters.append("[vkey]anullsink")
    dropped = 0
    no_amb = _plan_look(P) in NO_AMBIENCE_LOOKS
    for i, s in enumerate(sfx or []):
        name = str(s.get("sound", "whoosh"))
        if no_amb and (name in ("ambience", "cinematic") or "/ambience/" in name or "/cinematic/" in name):
            dropped += 1
            continue
        ms = int(float(s.get("at", 0)) * 1000)
        if prof and not Path(name).suffix:
            got = _profile_sfx(prof[0], name, i)
            if not got:
                dropped += 1
                continue
            f, gain, cap = got
            gain += max(-8.0, min(3.0, float(s.get("db", -14)) + 14))      # the agent's db nudges it a little, never loud
        else:
            f = _sfx_file(name, i)
            gain = float(s.get("db", -10))
            cap = float(s.get("len", _SFX_MAX.get(name, 1.2 if not Path(name).suffix else 0)))
        inputs += ["-i", str(f)]
        trim = f"atrim=0:{cap:.2f},afade=t=out:st={max(0.0, cap - 0.25):.2f}:d=0.25," if cap > 0 else ""
        filters.append(f"[{k}:a]{trim}aresample=48000,aformat=channel_layouts=stereo,volume={gain:.2f}dB,adelay={ms}|{ms}[s{i}]")
        mix.append(f"[s{i}]")
        k += 1
    if prof and not no_amb:
        try:
            plan_scenes = json.loads((P / "plan.json").read_text(encoding="utf-8")).get("scenes", [])
        except Exception:  # noqa: BLE001
            plan_scenes = []
        for j, (f, a, d, gain) in enumerate(_profile_ambience(prof[0], P, plan_scenes, end)):
            ms, off = int(a * 1000), (j * 13) % 25
            inputs += ["-stream_loop", "-1", "-ss", str(off), "-i", str(f)]
            fd = min(0.6, d / 3)
            filters.append(f"[{k}:a]atrim=0:{d:.3f},aresample=48000,aformat=channel_layouts=stereo,volume={max(-40.0, min(12.0, gain)):.2f}dB,"
                           f"afade=t=in:d={fd:.2f},afade=t=out:st={max(0.0, d - fd):.3f}:d={fd:.2f},adelay={ms}|{ms}[am{j}]")
            mix.append(f"[am{j}]")
            k += 1
    final = Path(out).expanduser() if out else P / "final.mp4"
    cmd = ["ffmpeg", "-hide_banner", "-y", *inputs]
    if mix:
        level = "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000"
        if prof and prof[0].get("steady_mix"):       # one measured gain for the whole film: loudnorm rides the volume under a talking voice
            got = _mix_loudness(cmd, filters, mix, end)
            if got is not None:
                level = f"volume={-14.0 - got:.2f}dB,alimiter=limit=0.84:level=0:attack=4:release=80,aresample=48000"
        filters.append(f"{''.join(mix)}amix=inputs={len(mix)}:normalize=0:duration=longest,{level}[a]")
        cmd += ["-filter_complex", ";".join(filters), "-map", "0:v", "-map", "[a]"]
    else:
        cmd += ["-map", "0:v"]
    vt, look_ = sys.platform == "darwin", _plan_look(P)
    venc = ["-c:v", "libx264", "-crf", str(EXPORT_CRF[look_]), "-preset", "medium", "-r", str(FPS),
            "-vf", "scale=out_range=tv,format=yuv420p", "-color_range", "tv"] if look_ in EXPORT_CRF else \
           ["-c:v", "h264_videotoolbox", "-b:v", "14M", "-maxrate", "20M", "-bufsize", "28M"] if vt else \
           ["-c:v", "libx264", "-preset", "medium", "-crf", "18"]
    cmd += ["-t", f"{end:.3f}", *venc, "-pix_fmt", "yuv420p", "-c:a", _aac(), "-b:a", "256k", "-movflags", "+faststart", str(final)]
    _run(cmd)
    pic.unlink(missing_ok=True)
    lst.unlink(missing_ok=True)
    warn = ""
    if voice_len and vid_len < voice_len - 0.05:
        warn = f"\nWARNING: the picture ({vid_len:.2f}s) is shorter than the voice ({voice_len:.2f}s); the end of the voice is cut"
    note = f"\nsound: the look's own bed, levelled effects and matching ambience" if prof else ""
    if dropped:
        note += f" ({dropped} effect(s) this look does not use were left out)"
    if scored:
        (P / "clips" / ".score.wav").unlink(missing_ok=True)
        (P / "credits.txt").write_text(scored + "\n", encoding="utf-8")
        note += f"\nput these music credits in the video description (also in credits.txt):\n{scored}"
    return f"{final}  {duration(final):.2f}s  ({len(files)} clips, picture {vid_len:.2f}s, voice {voice_len:.2f}s){warn}{note}"


if __name__ == "__main__":       # quick manual use:  python3 agent_kit/kit.py look clip.mp4
    fn = {"align": align, "find": find, "scene": scene, "look": look, "join": join, "check_plan": check_plan}[sys.argv[1]]
    print(fn(*sys.argv[2:]))

# ---- cutout (rembg, MIT: github.com/danielgatis/rembg) -----------------------------------------------------------

_REMBG = None
def cutout(project: str, photo: str, min_cover: float = 0.3) -> str:
    """Cut the subject out of a photo (rembg, isnet model) -> media/cut/<name>.png (transparent, cropped), cached.
    Returns the png path, or "" when the cut is weak (camouflaged or busy photos: the subject covers < min_cover of
    its box, or bits are scattered), so a scene never shows a ragged cutout."""
    global _REMBG
    from PIL import Image
    P = _project(project)
    src = Path(photo) if Path(photo).is_absolute() else P / "media" / photo
    out = P / "media" / "cut" / (src.stem + ".png")
    if out.exists():
        return str(out) if out.stat().st_size > 0 else ""
    from rembg import remove, new_session
    if _REMBG is None:
        _REMBG = new_session("isnet-general-use")
    im = Image.open(src).convert("RGB"); im.thumbnail((1600, 1600))
    o = remove(im, session=_REMBG)
    a = o.getchannel("A").point(lambda v: 255 if v > 140 else 0)     # hard edge: no ghost haze
    import numpy as np
    from scipy import ndimage
    m = np.array(a) > 0
    lab, n = ndimage.label(ndimage.binary_closing(m, iterations=3))
    if n:                                                                     # keep the biggest piece only (no scraps)
        sizes = ndimage.sum(m, lab, range(1, n + 1)); big = int(np.argmax(sizes)) + 1
        main = sizes.max() / max(1, m.sum())
        if main < 0.8:                                                         # subject broken into pieces: reject
            out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(b""); return ""
        a = Image.fromarray(((lab == big) & m).astype("uint8") * 255)
    o.putalpha(a)
    box = a.getbbox()
    out.parent.mkdir(parents=True, exist_ok=True)
    if not box:
        out.write_bytes(b""); return ""
    o = o.crop(box); a = o.getchannel("A")
    cover = sum(a.histogram()[255:]) / max(1, a.width * a.height)
    small = a.resize((64, 64)); rows = [sum(1 for x in range(64) if small.getpixel((x, y)) > 0) for y in range(64)]
    gaps = sum(1 for y in range(1, 63) if rows[y] == 0 and rows[y - 1] > 0)  # separate horizontal islands
    if cover < min_cover or gaps > 2:
        out.write_bytes(b""); return ""
    o.save(out)
    return str(out)


def cutout_facing(png: str) -> int:
    """+1 when the cut animal's head points right, -1 left: the head end of a side-on animal is taller (head, body)
    than the tail end. A guess; scenes pass it as face so the animal travels head first."""
    from PIL import Image
    a = Image.open(png).getchannel("A").resize((64, 32))
    col = [sum(1 for y in range(32) if a.getpixel((x, y)) > 0) for x in range(64)]
    return 1 if sum(col[40:]) > sum(col[:24]) else -1
