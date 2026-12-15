"""Real photos for the countdown cards: Wikimedia Commons through Food Files' own Commons code (foodfiles/sources.py: only
public domain / CC0 / CC BY / CC BY-SA, the credit line from what Commons reports, each file fetched once and kept in the
shared library). When Commons has nothing (or refuses for a moment), Openverse, the app's keyless stock source
(providers/stock/openverse.py: CC0 / public domain / CC BY / CC BY-SA photos, Flickr included), is asked, and only a photo
whose title or tags name the search is taken. Nothing here raises for network trouble: a miss leaves the card without
that photo (it draws its own board or a plain panel instead)."""
from __future__ import annotations

import hashlib
from typing import Callable, Dict, List, Tuple


def lib_key(q: str) -> str:
    return "ht_" + hashlib.sha1(" ".join(str(q).lower().split()).encode()).hexdigest()[:14]


def openverse(key: str, q: str, *, log: Callable[[str], None] = print, search=None, get_bytes=None):
    """A CC photo from Openverse for `q`, kept in the shared library under `key` -> {"path", "credit"} or None."""
    from foodfiles import sources
    have, m = sources.flow.have(key), sources.meta(key)
    if have and m:
        return dict(m, path=have)
    try:
        if search is None:
            from providers.stock.openverse import OpenverseBackend
            search = OpenverseBackend().search
        for c in search(q, "image", 20):
            text = " ".join(str(c.extra.get(k, "")) for k in ("alt", "tags"))
            if c.width < 640 or not sources.matches(q, text, need=0.75):
                continue
            if get_bytes is None:
                import requests
                r = requests.get(c.url, timeout=30, headers={"User-Agent": "SemanticYTStudio/1.0"})
                r.raise_for_status()
                data = r.content
            else:
                data = get_bytes(c.url)
            lic = " ".join(x for x in (str(c.extra.get("license", "")).upper(), str(c.extra.get("license_version", ""))) if x)
            lic = lic.replace("PDM", "Public domain").replace("CC0", "CC0")
            if lic and not lic.startswith(("CC0", "Public")):
                lic = "CC " + lic
            info = {"source": "openverse", "query": q, "title": c.extra.get("alt", ""), "page_url": c.source_url, "creator": c.author,
                    "licence": lic, "credit": " / ".join(x for x in (c.author, lic) if x) or "Openverse",
                    "note": "licence and creator as reported by Openverse; not independently verified"}
            path = sources._store(key, data, "png", info)
            sources._to_png(path)
            return dict(info, path=path)
    except Exception as exc:  # noqa: BLE001 - a miss is not an error
        log(f"[HOMETOWN] Openverse search for '{q}' did not work ({type(exc).__name__}: {exc})")
    return None


def fetch(queries: Dict[str, str], *, log: Callable[[str], None] = print, commons=None, fallback=None) -> Tuple[Dict[str, str], List[str]]:
    """{card picture key: search words} -> ({key: file}, [credit lines]). `commons` / `fallback` are for tests
    (sources.commons and openverse by default)."""
    if commons is None:
        from foodfiles import sources
        commons = sources.commons
        fallback = fallback or openverse
    paths, credits = {}, []
    for key, q in (queries or {}).items():
        if not q:
            continue
        got = commons(lib_key(q), q, log=log)
        if not (got and got.get("path")) and fallback is not None:
            got = fallback(lib_key(q) + "_ov", q, log=log)
        if got and got.get("path"):
            paths[key] = got["path"]
            if got.get("credit") and got["credit"] not in credits:
                credits.append(got["credit"])
        else:
            log(f"[HOMETOWN] no Commons photo for '{q}': the card is drawn without it")
    return paths, credits


def credit_line(credits: List[str], limit: int = 110) -> str:
    if not credits:
        return ""
    text = "Photo: " + "; ".join(credits) if len(credits) == 1 else "Photos: " + "; ".join(credits)
    return text if len(text) <= limit else text[:limit - 1] + "…"
