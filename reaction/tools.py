"""Things the reaction engine needs from the computer it runs on: where files may be written, a downloader new enough
for TikTok, and a video encoder that exists here."""
from __future__ import annotations

import datetime as _dt
import hashlib
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable, List

ROOT = Path(__file__).resolve().parents[1]
RELEASE = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/"
MAX_AGE_DAYS = 30            # TikTok changes its pages often; an older downloader is replaced by the newest one
RETRY_S = 12 * 3600          # after a failed try, not again for this long
_LOCK = threading.Lock()


def data_dir() -> Path:
    """The clip bank's folder: out/reaction_bank from source; the user's own folder in the installed app (its files are read-only)."""
    env = os.environ.get("REACTION_BANK", "").strip()
    if env:
        return Path(env).expanduser()
    if getattr(sys, "frozen", False):
        return Path.home() / ".videogen" / "reaction_bank"
    return ROOT / "out" / "reaction_bank"


def tools_dir() -> Path:
    return Path.home() / ".videogen" / "tools"


def encoder() -> List[str]:
    """The Mac's hardware encoder, libx264 on every other computer."""
    if sys.platform == "darwin":
        return ["-c:v", "h264_videotoolbox", "-b:v", "9M"]
    return ["-c:v", "libx264", "-preset", "medium", "-crf", "18"]


def version(text: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", text or "")[:3])


def _cli_version(exe: str) -> tuple:
    try:
        return version(subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=60).stdout)
    except (OSError, subprocess.SubprocessError):
        return ()


def _age_days(v: tuple) -> float:
    try:
        return (_dt.date.today() - _dt.date(*v[:3])).days
    except (TypeError, ValueError):
        return 1e9


def _asset() -> tuple:
    """(file name on the release page, file name here)."""
    if sys.platform == "win32":
        return "yt-dlp.exe", "yt-dlp.exe"
    if sys.platform == "darwin":
        return "yt-dlp_macos", "yt-dlp"
    return "yt-dlp_linux", "yt-dlp"


def _install(log: Callable[[str], None]) -> str:
    """yt-dlp's own newest release, checked against the checksum list published with it."""
    import requests
    name, local = _asset()
    d = tools_dir()
    d.mkdir(parents=True, exist_ok=True)
    log("getting the newest video downloader (yt-dlp, about 40 MB)...")
    sums = requests.get(RELEASE + "SHA2-256SUMS", timeout=30)
    sums.raise_for_status()
    want = next((ln.split()[0] for ln in sums.text.splitlines() if ln.split()[1:] == [name]), "")
    if not want:
        raise RuntimeError("no checksum published for " + name)
    part, h = d / (local + ".part"), hashlib.sha256()
    with requests.get(RELEASE + name, stream=True, timeout=60) as r, open(part, "wb") as f:
        r.raise_for_status()
        for block in r.iter_content(1 << 20):
            h.update(block)
            f.write(block)
    if h.hexdigest() != want.lower():
        part.unlink()
        raise RuntimeError("the downloaded file does not match its checksum")
    part.chmod(0o755)
    part.replace(d / local)
    return str(d / local)


_FOUND: dict = {}


def ytdlp(log: Callable[[str], None] = print) -> str:
    """The newest yt-dlp program on this computer, refreshed when it is over MAX_AGE_DAYS old. '' when there is none."""
    with _LOCK:
        if "exe" in _FOUND:
            return _FOUND["exe"]
        mine = tools_dir() / _asset()[1]
        have = [(v, exe) for exe in (shutil.which("yt-dlp"), str(mine) if mine.is_file() else "") if exe
                for v in [_cli_version(exe)] if v]
        best = max(have) if have else ((), "")
        stamp = tools_dir() / "yt-dlp.tried"
        tried = stamp.is_file() and time.time() - stamp.stat().st_mtime < RETRY_S
        if _age_days(best[0]) > MAX_AGE_DAYS and not tried:
            try:
                exe = _install(log)
                best = (_cli_version(exe), exe)
                if not best[0]:
                    raise RuntimeError("the new downloader does not start")
            except Exception as exc:  # noqa: BLE001 - offline / blocked: work with what is here
                best = max(have) if have else ((), "")
                log(f"could not update the video downloader ({str(exc)[:120]})")
                tools_dir().mkdir(parents=True, exist_ok=True)
                stamp.write_text("")
        _FOUND["exe"], _FOUND["version"] = best[1], best[0]
        return best[1]
