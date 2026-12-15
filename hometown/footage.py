"""Accurate footage for the countdown (owner, 2026-12-15: "stock should be very very accurate"). Run at Generate, before the
Hybrid engine fetches its scenes. The stock code itself (providers/stock/, a protected folder) is only called, not changed.

The Hybrid engine broadens a search that finds nothing until a single word is left ("crowd walking at a small town street
festival" ended as blurry bokeh lights). Here every `stock_video:` / `stock_image:` clip of the plan is looked up first:

  1. Pexels and Pixabay are searched with the clip's whole description (and its sharp short form, never one word);
     a result is taken only when its own words (Pexels: the page name; Pixabay: its tags) name most of the description's
     key words, including its main subject (the last key word before "in/at/of/on...").
  2. Nothing fits and the description names a real place or thing (a capitalised word): a real photo of it from Wikimedia
     Commons / Openverse (pictures.py), shown with a slow push in.
  3. Still nothing: the clip is left to the Hybrid engine as before (said in the log).

A file found goes into the Visuals tab like any fetched clip (owner rule: every style's clips are listed there, to check
live and change): it is written as that row's fetched file in the project's asset manifest, exactly as the Hybrid fetch
writes one, so the row shows it, Retry / Change source / Local clip work on it, and Generate reuses it instead of the
loose search. A row the user already has a file for is never touched. A result is never used twice in one video."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from . import ID_SUFFIX

KINDS = ("stock_video", "stock_image")
STOP = {"the", "a", "an", "of", "in", "on", "and", "or", "with", "for", "to", "at", "by", "from", "its", "it", "into", "over",
        "under", "near", "along", "through", "is", "are", "shot", "footage", "video", "clip", "view", "scene", "close", "up",
        "closeup", "slow", "motion", "aerial", "drone", "4k", "hd", "photo", "picture", "image", "real", "very", "some"}
SPLIT = {"in", "at", "of", "on", "with", "near", "along", "from", "under", "over", "during", "by", "through", "into"}
NEED = 0.7          # share of the description's key words the result must name
VERSION = 2         # picks made by an older (looser) picker are looked at again
MEMORY = f"footage_v{VERSION}.json"
# a US hometown video never shows another country (owner, 2026-12-15: Osaka's Dotonbori for a Kentucky burger chain)
FOREIGN = {"japan", "japanese", "tokyo", "osaka", "kyoto", "dotonbori", "shibuya", "china", "chinese", "beijing", "shanghai", "hong", "kong",
           "taiwan", "korea", "korean", "seoul", "thailand", "bangkok", "vietnam", "hanoi", "india", "indian", "mumbai", "delhi", "dubai",
           "singapore", "malaysia", "indonesia", "bali", "philippines", "london", "england", "british", "uk", "scotland", "ireland", "paris",
           "france", "french", "italy", "italian", "rome", "venice", "germany", "german", "berlin", "spain", "spanish", "madrid", "barcelona",
           "portugal", "lisbon", "netherlands", "amsterdam", "europe", "european", "russia", "moscow", "turkey", "istanbul", "egypt", "cairo",
           "mexico", "mexican", "brazil", "rio", "argentina", "peru", "australia", "sydney", "melbourne", "zealand", "canada", "toronto",
           "vancouver", "morocco", "africa", "kenya", "nigeria", "blackpool", "prague", "vienna", "budapest", "warsaw", "poland", "greece"}


def words(text: str) -> List[str]:
    return [w for w in re.findall(r"[a-z0-9']+", str(text or "").lower().replace("'s", "")) if w not in STOP and len(w) > 1]


def subject(desc: str) -> str:
    """The main subject of a description: the last noun-like key word before the first place/how word
    ("bourbon barrels stacked in a rickhouse" -> "barrels", "crowd walking at a street festival" -> "crowd")."""
    head = []
    for w in re.findall(r"[A-Za-z0-9']+", str(desc or "")):
        if w.lower() in SPLIT and head:
            break
        if w.lower() not in STOP:
            head.append(w.lower())
    nouns = [w for w in head if not w.endswith(("ing", "ed", "ly"))]
    return (nouns or head or [""])[-1]


def _has(word: str, have: set) -> bool:
    return word in have or (word.endswith("s") and word[:-1] in have) or f"{word}s" in have or (word.endswith("es") and word[:-2] in have)


def head(desc: str) -> List[str]:
    """The key words of the description's main phrase (before its first place/how word): "burger restaurant neon sign"."""
    out = []
    for w in re.findall(r"[A-Za-z0-9']+", str(desc or "")):
        if w.lower() in SPLIT and out:
            break
        if w.lower() not in STOP and len(w) > 1:
            out.append(w.lower().replace("'s", ""))
    return out


def score(desc: str, text: str, us_only: bool = True) -> float:
    """0..1: how much of the description the result's own words name. 0 when its main subject is missing, when more than one
    word of the main phrase is missing ("neon sign at night" is not a "burger restaurant neon sign"), or (US videos) when the
    result is from another country the description does not name."""
    want = words(desc)
    if not want:
        return 0.0
    have = set(words(text))
    if not _has(subject(desc), have):
        return 0.0
    main = head(desc)
    if sum(1 for w in main if not _has(w, have)) > (1 if len(main) >= 3 else 0):
        return 0.0
    if us_only and (have & FOREIGN) - set(words(desc)):
        return 0.0
    return sum(1 for w in want if _has(w, have)) / len(want)


def candidate_text(c) -> str:
    extra = getattr(c, "extra", {}) or {}
    slug = re.sub(r"[-_/]+", " ", re.sub(r"https?://[^/]+/", "", str(getattr(c, "source_url", "") or "")))
    slug = re.sub(r"\b\d+\b", " ", slug)
    return " ".join([slug, str(extra.get("alt", "")), str(extra.get("tags", ""))])


def proper_names(desc: str) -> List[str]:
    toks = re.findall(r"[A-Za-z][A-Za-z']+", str(desc or ""))
    return [t for i, t in enumerate(toks) if t[0].isupper() and (i or len(toks) == 1)]


class Picker:
    """Strict footage for one project. `backends` and `download` are for tests (Pexels / Pixabay from the app's keys by default)."""

    def __init__(self, out_dir, *, pexels_key: str = "", pixabay_key: str = "", backends=None, download=None, photo=None,
                 log: Callable[[str], None] = print):
        self.dir = Path(out_dir)
        self.log = log
        self.used: set = set()
        if backends is None:
            backends = []
            try:
                if pexels_key:
                    from providers.stock.pexels import PexelsBackend
                    backends.append(PexelsBackend(pexels_key))
                if pixabay_key:
                    from providers.stock.pixabay import PixabayBackend
                    backends.append(PixabayBackend(pixabay_key))
            except Exception as exc:  # noqa: BLE001
                log(f"[HOMETOWN] stock search is not available ({type(exc).__name__}: {exc})")
        self.backends = backends
        self.download = download or _download
        self.photo = photo
        self.memory_path = self.dir / MEMORY
        try:
            self.memory: Dict[str, str] = json.loads(self.memory_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.memory = {}
        self.why: Dict[str, str] = {}

    def _queries(self, desc: str) -> List[str]:
        out = [desc]
        try:
            from providers.stock.query import clean_query, sharp_queries
            out = [clean_query(desc) or desc] + [q for q in sharp_queries(desc) if len(q.split()) >= 2]
        except Exception:  # noqa: BLE001
            pass
        seen, uniq = set(), []
        for q in out:
            if q.lower() not in seen:
                seen.add(q.lower())
                uniq.append(q)
        return uniq[:3]

    def find(self, kind: str, desc: str, dur: float = 0.0) -> Tuple[Optional[str], str]:
        """-> (local file, why). (None, why) = nothing accurate enough."""
        key = f"{kind}:{desc.strip().lower()}"
        have = self.memory.get(key)
        if have and Path(have).is_file():
            return have, self.why.get(key) or "kept from the last Generate"
        if have == "":
            return None, "nothing accurate found at the last Generate"
        best = None
        for media in (("video", "image") if kind == "stock_video" else ("image",)):   # a matching still beats a loose video
            got = self._search(desc, media, dur)
            if got is not None:
                best = (got[0], got[1], media)
                break
        return self._take(key, desc, best)

    def _search(self, desc: str, media: str, dur: float):
        best = None
        for q in self._queries(desc):
            for be in self.backends:
                try:
                    cands = be.search(q, media, 20)
                except Exception as exc:  # noqa: BLE001
                    self.log(f"[HOMETOWN] {getattr(be, 'name', 'stock')} search '{q}' failed ({type(exc).__name__})")
                    continue
                for c in cands:
                    if c.asset_id in self.used or (c.width and c.width < 1280):
                        continue
                    s = score(desc, candidate_text(c))
                    if s < NEED:
                        continue
                    s += 0.05 if (c.duration or 0) >= dur else 0.0
                    s += 0.03 if c.width and c.height and c.width > c.height else 0.0
                    if best is None or s > best[0]:
                        best = (s, c)
            if best is not None and best[0] >= 0.85:
                break
        return best

    def _take(self, key: str, desc: str, best) -> Tuple[Optional[str], str]:
        if best is not None:
            c = best[1]
            ext = "mp4" if best[2] == "video" else "jpg"
            dst = self.dir / f"{hashlib.sha1((c.provider + c.asset_id).encode()).hexdigest()[:14]}.{ext}"
            try:
                if not dst.is_file():
                    self.download(c.url, dst)
                self.used.add(c.asset_id)
                why = f"{c.provider} '{' '.join(candidate_text(c).split())[:60]}' ({min(best[0], 1):.0%} of the words)"
                return self._keep(key, str(dst), why), why
            except Exception as exc:  # noqa: BLE001
                self.log(f"[HOMETOWN] download failed for '{desc}' ({type(exc).__name__})")
        if proper_names(desc):
            got = (self.photo or _photo)(desc, self.log)
            if got:
                return self._keep(key, got), "a real photo of the named place or thing"
        self._keep(key, "")
        return None, "no result names it"

    def _keep(self, key: str, path: str, why: str = "") -> str:
        self.memory[key] = path
        if why:
            self.why[key] = why
        self.dir.mkdir(parents=True, exist_ok=True)
        self.memory_path.write_text(json.dumps(self.memory, indent=1), encoding="utf-8")
        return path


def _download(url: str, dst: Path) -> None:
    import requests
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(dst.suffix + ".part")
    with requests.get(url, stream=True, timeout=60, headers={"User-Agent": "SemanticYTStudio/1.0"}) as r:
        r.raise_for_status()
        with open(tmp, "wb") as fh:
            for chunk in r.iter_content(1 << 20):
                fh.write(chunk)
    tmp.replace(dst)


def _photo(desc: str, log) -> Optional[str]:
    from . import pictures
    paths, _credits = pictures.fetch({"p": desc}, log=log)
    return paths.get("p")


def flow_prompt(desc: str, state: str = "") -> str:
    """The Flow picture for a clip nothing accurate was found for (owner, 2026-12-15: zero tolerance for an irrelevant clip;
    Flow pictures allowed): exactly the clip's words, as a real photo, in the video's state."""
    where = f" in {state}, USA" if state else " in the United States"
    return (f"{desc.strip().rstrip('.')}{where}. A realistic documentary photograph, natural light, true to life, landscape 16:9, "
            "no text, no logos, no watermark")


def to_flow(plan, picker: Picker, state: str = "") -> List[str]:
    """Every stock clip with no accurate match becomes a Flow picture of exactly its words (never the loose stock search)."""
    from .rows import query
    notes = []
    for b in plan.beats:
        if b.mode != "footage" or b.id.endswith(ID_SUFFIX) or b.id.endswith("_host"):
            continue
        for c in b.clips:
            kind, _, desc = str(c.asset).partition(":")
            if kind not in KINDS or not desc.strip():
                continue
            if picker.memory.get(f"{kind}:{query(desc).strip().lower()}") == "":
                c.asset = f"flow_image:{flow_prompt(query(desc), state)}"
                c.kenburns = True
                notes.append(f"beat {b.id}: no stock clip or real photo shows '{query(desc)}' exactly, so Flow makes it")
    return notes


def make_flow_pictures(plan, log=print, cancel=None, session=None) -> List[str]:
    """The plan's flow_image clips made HERE (the host's Flow code, prepper_host.flow), so each becomes a finished file like the
    host clips: Hybrid's own fetch never needs a Flow engine for them (it is started before this step runs)."""
    jobs, where = {}, []
    for b in plan.beats:
        for c in b.clips:
            kind, _, prompt = str(c.asset).partition(":")
            if kind == "flow_image" and prompt.strip():
                key = "htflow_" + hashlib.sha1(prompt.strip().encode("utf-8")).hexdigest()[:14]
                jobs[key] = prompt.strip()
                where.append((c, key))
    if not jobs:
        return []
    from prepper_host import flow
    if session is None:
        with flow.Session(log=log) as fs:
            got = fs.pictures(jobs, cancel=cancel)
    else:
        got = session.pictures(jobs, cancel=cancel)
    notes = []
    for c, key in where:
        p = (got or {}).get(key)
        if p and Path(p).is_file():
            c.asset, c.kenburns = str(p), True
            notes.append(f"Flow picture made: {jobs[key][:60]}")
        else:
            notes.append(f"Flow could not make: {jobs[key][:60]} (it stays a Flow row in the Visuals tab)")
    return notes


def query_key(row) -> str:
    from .rows import query
    return query(str(getattr(row, "stock", "") or getattr(row, "prompt", "") or "")).strip().lower()


def undecided(plan, picker: Picker) -> int:
    """Stock clips not looked at yet (found or missed clips are remembered)."""
    from .rows import query
    n = 0
    for b in plan.beats:
        if b.mode != "footage" or b.id.endswith(ID_SUFFIX) or b.id.endswith("_host"):
            continue
        for c in b.clips:
            kind, _, desc = str(c.asset).partition(":")
            if kind in KINDS and desc.strip() and f"{kind}:{query(desc).strip().lower()}" not in picker.memory:
                n += 1
    return n


def fill_rows(rows, picker: Picker, images_dir, *, log: Callable[[str], None] = print) -> List[str]:
    """The Visuals tab rows (SceneRow) of stock clips that have no file yet get the accurate pick as their fetched file."""
    import shutil
    import time
    from asset_manager import AssetManifest
    from .rows import query
    images_dir = Path(images_dir)
    images_dir.mkdir(parents=True, exist_ok=True)
    man = AssetManifest(images_dir)
    notes = []
    for r in rows or []:
        kind = str(getattr(r, "asset_type", "") or "").lower()
        desc = str(getattr(r, "stock", "") or getattr(r, "prompt", "") or "").strip()
        if kind not in KINDS or not desc:
            continue
        rec = man.get(r.scene_number) or {}
        ours_old = rec.get("provider") == "hometown accurate pick" and rec.get("picker") != VERSION
        if not ours_old and rec.get("status") == "complete" and rec.get("local_path") and Path(rec["local_path"]).is_file():
            continue                                                   # fetched already, or the user's own pick
        path, why = picker.find(kind, query(desc), float(getattr(r, "duration", 0) or 0))
        if not path:
            if rec and rec.get("source") != "manual" and not rec.get("user_override"):
                man.set(r.scene_number, {})   # an older (loose) file for it must not count as done: the row goes to Flow
            notes.append(f"row {r.scene_number}: '{desc[:50]}' has no accurate stock clip or photo ({why}): Flow makes it")
            continue
        src = Path(path)
        dst = images_dir / f"{str(r.scene_number).zfill(3)}_ht{src.suffix.lower()}"
        if src.resolve() != dst.resolve():
            shutil.copy2(src, dst)
        video = dst.suffix.lower() in (".mp4", ".mov", ".webm", ".m4v")
        man.set(r.scene_number, {"source": kind, "asset_type": kind, "type": "video" if video else "image",
                                 "prompt": getattr(r, "prompt", "") or "", "script_segment": getattr(r, "script_segment", "") or "",
                                 "stock_query": getattr(r, "stock", "") or "", "local_path": str(dst), "status": "complete",
                                 "resolved_at": time.time(), "error": None, "provider": "hometown accurate pick", "picker": VERSION, "why": why})
        notes.append(f"row {r.scene_number}: '{desc[:50]}' -> {why}")
    return notes


def place(plan, picker: Picker, *, log: Callable[[str], None] = print) -> List[str]:
    """Every stock clip of the plan's footage beats gets an accurate local file where one exists. Returns what was done."""
    from .rows import query
    notes = []
    for b in plan.beats:
        if b.mode != "footage" or b.id.endswith(ID_SUFFIX) or b.id.endswith("_host"):
            continue
        for c in b.clips:
            kind, _, desc = str(c.asset).partition(":")
            if kind not in KINDS or not desc.strip():
                continue
            path, why = picker.find(kind, query(desc), float(c.dur or 0))
            if path:
                was = c.asset
                c.asset = path
                if not path.endswith(".mp4"):
                    c.kenburns = True
                notes.append(f"beat {b.id}: '{desc[:50]}' -> {why}")
                c.reason = (c.reason + " | " if c.reason else "") + f"was {was[:80]}"
            else:
                notes.append(f"beat {b.id}: '{desc[:50]}' left to the Hybrid search ({why})")
    return notes
