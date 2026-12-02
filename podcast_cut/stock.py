"""Podcast Cut's own stock search: the same Pexels / Pixabay results as providers/stock, but each hit's ~720p file.

B-roll under the dark grade looks the same from a 1280x720 file, and the file is about a third of the 1080p one, so a
video's ~130 clips download about three times faster (2026-11-27: the 1080p files made b-roll the slowest step).
providers/stock is shared by other styles (and guarded), so this stays separate.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List

import requests

PEXELS = "https://api.pexels.com/videos/search"
PIXABAY = "https://pixabay.com/api/videos/"
TIMEOUT = 20
TARGET_W = 1280          # the file width we want (the nearest at or above 960 wins)


@dataclass
class Hit:
    asset_id: str
    url: str
    width: int
    height: int
    duration: float


def _nearest(files: List[dict]) -> dict:
    ok = [f for f in files if f.get("width") and f["width"] >= 960]
    pool = ok or files
    return min(pool, key=lambda f: abs(int(f["width"]) - TARGET_W))


class Pexels:
    name = "pexels"

    def __init__(self, key: str):
        self.key = key

    def search(self, query: str, per_page: int = 40) -> List[Hit]:
        r = requests.get(PEXELS, params={"query": query, "per_page": per_page, "orientation": "landscape"},
                         headers={"Authorization": self.key}, timeout=TIMEOUT)
        r.raise_for_status()
        out = []
        for v in r.json().get("videos", []):
            files = [f for f in v.get("video_files", []) if f.get("link") and f.get("width")]
            if not files:
                continue
            f = _nearest(files)
            out.append(Hit(str(v["id"]), f["link"], int(f["width"]), int(f.get("height") or 0), float(v.get("duration") or 0)))
        return out


class Pixabay:
    name = "pixabay"

    def __init__(self, key: str):
        self.key = key

    def search(self, query: str, per_page: int = 40) -> List[Hit]:
        r = requests.get(PIXABAY, params={"key": self.key, "q": query[:100], "per_page": per_page}, timeout=TIMEOUT)
        r.raise_for_status()
        out = []
        for h in r.json().get("hits", []):
            vids = [dict(v, width=int(v.get("width") or 0)) for v in (h.get("videos") or {}).values()
                    if isinstance(v, dict) and v.get("url")]
            if not vids:
                continue
            f = _nearest(vids)
            out.append(Hit(f"pixabay:{h['id']}", f["url"], int(f["width"]), int(f.get("height") or 0),
                           float(h.get("duration") or 0)))
        return out


def backends(keys: dict) -> list:
    return ([Pexels(keys["pexels"])] if keys.get("pexels") else []) + ([Pixabay(keys["pixabay"])] if keys.get("pixabay") else [])
