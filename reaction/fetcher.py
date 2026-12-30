"""TikTok search through the private GitHub repo `tiktok-fetcher` (a US Actions runner).

TikTok search does not work from this Mac (Pakistan IP, yt-dlp search broken), so the
search runs on GitHub; only the video links come back. Downloads then run here with
bank.download_clip, since single TikTok links download fine from anywhere.

    python -m reaction.fetcher "laid off after 20 years" "rent went up" --niche work_money
    python -m reaction.fetcher --tags layoffs,rentincrease --niche housing
"""
from __future__ import annotations

import argparse
import calendar
import json
import subprocess
import time
from pathlib import Path
from typing import Callable, List, Optional

REPO = "Nabil6244/tiktok-fetcher"
WORKFLOW = "search.yml"
MIN_S, MAX_S = 8, 240
FETCH_DIR = Path("out/reaction_bank/fetch")

LogFn = Callable[[str], None]


def _gh(*args: str, timeout: int = 120) -> str:
    r = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=timeout)
    if r.returncode:
        raise RuntimeError(f"gh {' '.join(args[:3])}: {(r.stderr or r.stdout).strip()[:300]}")
    return r.stdout


def _latest_run_id(after: float) -> Optional[int]:
    out = _gh("run", "list", "-R", REPO, "-w", WORKFLOW, "-L", "5",
              "--json", "databaseId,createdAt,event")
    for r in json.loads(out or "[]"):
        t = calendar.timegm(time.strptime(r["createdAt"], "%Y-%m-%dT%H:%M:%SZ"))
        if r["event"] == "workflow_dispatch" and t >= after - 5:
            return int(r["databaseId"])
    return None


def search(queries: List[str], tags: List[str] = (), count: int = 30, method: str = "pages",
           browser: str = "chromium", log: LogFn = print, wait_s: int = 1800) -> dict:
    """Run one search job on GitHub and return {"items": [...], "errors": [...]}."""
    start = time.time()
    _gh("workflow", "run", WORKFLOW, "-R", REPO,
        "-f", "queries=" + "|".join(queries), "-f", "tags=" + ",".join(tags),
        "-f", f"count={count}", "-f", f"method={method}", "-f", f"browser={browser}")
    run_id = None
    for _ in range(30):
        time.sleep(3)
        run_id = _latest_run_id(start)
        if run_id:
            break
    if not run_id:
        raise RuntimeError("search job did not start on GitHub")
    log(f"GitHub search job {run_id} started")
    while time.time() - start < wait_s:
        st = json.loads(_gh("run", "view", str(run_id), "-R", REPO, "--json", "status,conclusion"))
        if st["status"] == "completed":
            break
        time.sleep(10)
    else:
        raise RuntimeError(f"search job {run_id} still running after {wait_s}s")
    td = FETCH_DIR / str(run_id)          # results.json + page screenshots, kept for checking
    td.mkdir(parents=True, exist_ok=True)
    try:
        _gh("run", "download", str(run_id), "-R", REPO, "-n", "results", "-D", str(td))
        data = json.loads((td / "results.json").read_text(encoding="utf-8"))
    except (RuntimeError, FileNotFoundError) as exc:
        raise RuntimeError(f"search job {run_id} ({st['conclusion']}) left no results: {exc}")
    log(f"job {run_id}: {len(data.get('items', []))} videos, {len(data.get('errors', []))} errors")
    for e in data.get("errors", [])[:5]:
        log("  " + e)
    return data


def keep(item: dict) -> bool:
    d = float(item.get("duration") or 0)
    return MIN_S <= d <= MAX_S


def fetch(queries: List[str], tags: List[str] = (), niche: str = "", count: int = 30,
          download: bool = True, method: str = "pages", browser: str = "chromium",
          log: LogFn = print) -> int:
    """Search on GitHub, then download the kept links into the bank. Returns clips added."""
    from reaction import bank
    data = search(queries, tags, count, method, browser, log=log)
    items = sorted((i for i in data.get("items", []) if keep(i)),
                   key=lambda i: i.get("views", 0), reverse=True)
    log(f"{len(items)} videos between {MIN_S}-{MAX_S} s")
    if not download:
        for i in items:
            log(f"  {i['views']:>9,} {i['url']}  {i['desc'][:60]}")
        return 0
    con = bank.db()
    n = 0
    for i in items:
        if bank.download_clip(con, i["url"], niche, handle=i.get("handle", ""), log=log):
            n += 1
    log(f"added {n} clips to the bank")
    return n


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m reaction.fetcher")
    ap.add_argument("queries", nargs="*")
    ap.add_argument("--tags", default="")
    ap.add_argument("--niche", default="")
    ap.add_argument("--count", type=int, default=30)
    ap.add_argument("--list", action="store_true", help="only list the links, download nothing")
    ap.add_argument("--method", default="pages", choices=["pages", "api"])
    ap.add_argument("--browser", default="chromium", choices=["chromium", "webkit", "firefox"])
    a = ap.parse_args(argv)
    tags = [t.strip().lstrip("#") for t in a.tags.split(",") if t.strip()]
    if not a.queries and not tags:
        ap.error("give search phrases or --tags")
    fetch(a.queries, tags, a.niche, a.count, download=not a.list, method=a.method, browser=a.browser)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
