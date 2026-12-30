"""Cases that a police department has already published for download, so a film can start today.

San Diego Police post every sustained internal affairs case themselves (California SB 1421 / SB 16): the officer's recorded interview,
body camera video and the discipline papers, already redacted. The agency's own files are the origin our check asks for.

    python -m tape_case.sources scan              every case with the files a film needs, best first
    python -m tape_case.sources show "IA 2021-0651"
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import html
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

PAGE = "https://www.sandiego.gov/police/data-transparency/mandated-disclosures/"
FILES = "sdpdsb1421.sandiego.gov"
AGENCY = "San Diego Police Department"
STORE = Path.home() / ".videogen" / "tape_case"
WORKERS = 3            # a small public site: three at a time is enough


def fetch(url: str, method: str = "GET"):
    for k in range(3):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}, method=method), timeout=40)
        except Exception as exc:  # noqa: BLE001 - a dropped connection is retried
            err = exc
            time.sleep(1 + k)
    raise RuntimeError(f"could not open {url[:120]}: {err}")


def text(url: str) -> str:
    return fetch(url).read().decode("utf-8", "ignore")


def tidy(url: str) -> str:
    """The page's links hold spaces and line breaks. A browser drops the line breaks and keeps the spaces, so we do too."""
    u = re.sub(r"[\r\n\t]", "", html.unescape(url))
    head, _, path = u.partition(FILES)
    return head + FILES + urllib.parse.quote(path, safe="/%+")


def listing(category: str = "Sustained Findings", get=text) -> list:
    out, page = {}, 0
    while page < 40:
        t = get(f"{PAGE}sb16-sb1421-ab748?page={page}")
        links = re.findall(r'href="([^"]*/mandated-disclosures/case\?[^"]+)"', t)
        if not links:
            break
        for h in links:
            q = urllib.parse.parse_qs(urllib.parse.urlparse(html.unescape(h).replace("\n", "%0A").replace("\r", "")).query)
            cid, cat = q.get("id", [""])[0], q.get("cat", [""])[0].strip()
            if cat == category:
                out[cid.strip()] = PAGE + "case?" + urllib.parse.urlencode({"id": cid.strip(), "cat": cat})
        page += 1
    return [{"id": k, "page": v} for k, v in out.items()]


def files(page_html: str) -> list:
    out = []
    for h, name in re.findall(r'<a[^>]+href="(https?://' + re.escape(FILES) + r'/[^"]+)"[^>]*>(.*?)</a>', page_html, re.S):
        n = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", name))).strip()
        ext = n.rsplit(".", 1)[-1].lower()
        kind = {"pdf": "paper", "mp4": "video", "mov": "video", "wav": "audio", "mp3": "audio", "m4a": "audio"}.get(ext)
        if kind:
            role = "subject" if re.search(r"subject|accused", n, re.I) else "complainant" if re.search(r"complain", n, re.I) else "other"
            out.append({"name": n, "url": tidy(h), "kind": kind, "role": role, "interview": bool(re.search(r"interview|statement", n, re.I)),
                        "discipline": bool(re.search(r"disciplin", n, re.I))})
    return out


def score(c: dict) -> int:
    """How ready a case is for our film: the officer's own interview first, then pictures, then the ruling."""
    F = c["files"]
    voice = [f for f in F if f["interview"] and f["role"] == "subject"]
    film = [f for f in F if f["kind"] == "video" and not f["interview"]]
    return (50 if voice else 0) + (20 if film else 0) + (10 if any(f["role"] == "subject" for f in film) else 0) \
        + (10 if any(f["discipline"] for f in F) else 0) + (5 if any(f["role"] == "complainant" and f["interview"] for f in F) else 0) \
        + min(5, len([f for f in F if f["interview"]]))


def scan(log=print, get=text) -> list:
    cases = listing(get=get)
    log(f"{len(cases)} sustained cases listed")

    def one(c):
        try:
            c["files"] = files(get(c["page"]))
        except Exception as exc:  # noqa: BLE001
            c["files"], c["error"] = [], str(exc)
        c["score"] = score(c)
        return c
    with cf.ThreadPoolExecutor(WORKERS) as ex:
        cases = sorted(ex.map(one, cases), key=lambda c: -c["score"])
    STORE.mkdir(parents=True, exist_ok=True)
    (STORE / "san_diego.json").write_text(json.dumps(cases, indent=1))
    return cases


def saved() -> list:
    f = STORE / "san_diego.json"
    return json.loads(f.read_text()) if f.exists() else []


def find(cid: str) -> dict:
    hit = [c for c in saved() or scan() if cid.lower() in c["id"].lower()]
    if len(hit) != 1:
        raise SystemExit(f"{len(hit)} cases match {cid!r}")
    return hit[0]


def size(f: dict) -> int:
    return int(fetch(f["url"], "HEAD").headers.get("Content-Length") or 0)


def main() -> int:
    ap = argparse.ArgumentParser(prog="tape_case.sources")
    ap.add_argument("do", choices=["scan", "show"])
    ap.add_argument("case", nargs="?")
    a = ap.parse_args()
    if a.do == "scan":
        for c in scan():
            n = [f["kind"] for f in c["files"]]
            print(f"{c['score']:3d}  {c['id']:34s} audio {n.count('audio'):2d}  video {n.count('video'):2d}  papers {n.count('paper')}  {c.get('error', '')[:60]}")
    else:
        c = find(a.case)
        with cf.ThreadPoolExecutor(WORKERS) as ex:
            for f, s in zip(c["files"], ex.map(size, c["files"])):
                print(f"{s / 1e6:8.1f} MB  {f['kind']:5s} {f['role']:11s} {f['name']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
