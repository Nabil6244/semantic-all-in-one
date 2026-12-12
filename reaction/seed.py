"""Find creators from a reference compilation video: the TikTok watermark in each clip shows "@handle", so we
read the frames with the Mac's built-in text reader (Vision) and keep the handles seen in several frames.

    python -m reaction.seed <youtube link or channel/videos link> --niche housing [--max-videos 5]

The handles go into the bank and into reaction/creators.json. Mac only (Vision); nothing is sent anywhere.
"""
from __future__ import annotations

import argparse
import collections
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Counter, List

from reaction import bank

_HANDLE = re.compile(r"@([A-Za-z0-9_.]{3,24})")
_JUNK = {"tiktok", "instagram", "gmail", "yahoo", "icloud", "hotmail", "outlook"}


def ocr_lines(image: Path) -> List[str]:
    import Quartz
    import Vision
    from Foundation import NSURL
    src = Quartz.CGImageSourceCreateWithURL(NSURL.fileURLWithPath_(str(image)), None)
    cg = Quartz.CGImageSourceCreateImageAtIndex(src, 0, None) if src else None
    if cg is None:
        return []
    req = Vision.VNRecognizeTextRequest.alloc().init()
    req.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    req.setUsesLanguageCorrection_(False)
    handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(cg, None)
    ok, _ = handler.performRequests_error_([req], None)
    if not ok:
        return []
    out = []
    for obs in req.results() or []:
        cand = obs.topCandidates_(1)
        if cand and len(cand):
            out.append(str(cand[0].string()))
    return out


def handles_in_video(url: str, every_s: float = 2.0, log=print) -> Counter:
    import yt_dlp
    tmp = Path(tempfile.mkdtemp(prefix="reaction_seed_"))
    try:
        opts = {"outtmpl": str(tmp / "ref.%(ext)s"), "format": "bv*[height<=1080][ext=mp4]/bv*[height<=1080]",
                "quiet": True, "no_warnings": True, "noprogress": True, "noplaylist": True}
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.extract_info(url, download=True)
        vid = next(iter(tmp.glob("ref.*")))
        frames = tmp / "f"
        frames.mkdir()
        subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(vid), "-vf", f"fps=1/{every_s}",
                        "-q:v", "3", str(frames / "%05d.jpg")], check=True, timeout=1800)
        seen: Counter = collections.Counter()
        files = sorted(frames.glob("*.jpg"))
        for f in files:
            for line in ocr_lines(f):
                for h in _HANDLE.findall(line):
                    h = h.strip("._")
                    if h.lower() not in _JUNK and not h.isdigit():
                        seen[h] += 1
        log(f"  {url}: {len(files)} frames read, {len(seen)} handles seen")
        return seen
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def video_links(url: str, max_videos: int) -> List[str]:
    if "watch?v=" in url or "youtu.be/" in url or "/shorts/" in url:
        return [url]
    import yt_dlp
    with yt_dlp.YoutubeDL({"extract_flat": True, "playlistend": max_videos, "quiet": True}) as ydl:
        info = ydl.extract_info(url, download=False) or {}
    return [f"https://www.youtube.com/watch?v={e['id']}" for e in (info.get("entries") or [])][:max_videos]


def seed(url: str, niche: str, max_videos: int = 3, min_hits: int = 2, log=print) -> List[str]:
    total: Counter = collections.Counter()
    for v in video_links(url, max_videos):
        total.update(handles_in_video(v, log=log))
    keep = [h for h, k in total.most_common() if k >= min_hits]
    con = bank.db()
    added = [h for h in keep if bank.add_creator(con, h, niche, "tiktok", f"seed:{url}")]
    bank.save_creator_file(con)
    log(f"{len(keep)} handles seen {min_hits}+ times, {len(added)} new creators added to {niche}")
    return keep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m reaction.seed")
    ap.add_argument("url")
    ap.add_argument("--niche", required=True)
    ap.add_argument("--max-videos", type=int, default=3)
    ap.add_argument("--min-hits", type=int, default=2)
    a = ap.parse_args(argv)
    for h in seed(a.url, a.niche, a.max_videos, a.min_hits):
        print("@" + h)
    return 0


if __name__ == "__main__":
    sys.exit(main())
