"""The Hometown Countdown CSV prompt: its own rules (hometown/csv_prompt.txt; composition_styles/ is a protected folder) on top of the Hybrid
beat prompt, with the host's rules (hybrid_host_prompt.txt) in between when the video has a host, and the script in it."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

FILE = "csv_prompt.txt"


def _root() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))


def rules_path() -> Path:
    return _root() / "hometown" / FILE


def build_prompt(script: Optional[str] = None, *, host: bool = False, graphics: bool = False) -> str:
    from app_csv_prompts import build_prompt as hybrid_prompt
    parts = [rules_path().read_text(encoding="utf-8").strip()]
    if host:
        parts.append((_root() / "hybrid_host_prompt.txt").read_text(encoding="utf-8").strip())
    parts.append(hybrid_prompt("hybrid", script, graphics=graphics))
    return "\n\n".join(parts)
