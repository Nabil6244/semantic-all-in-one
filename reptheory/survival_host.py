"""Survival's own host (optional): a picture the user uploads on the Survival page. While it is set, every Survival picture that shows a person is drawn as
that person (the prompt carries HOST_SHEET and Flow gets the picture as its reference), so one face runs through the whole video. Without it nothing changes:
the prompts are word for word what they were, so pictures made before are reused. Saved in the Rep Theory library; nothing runs until Generate scenes."""
from __future__ import annotations
import hashlib, re, shutil
from pathlib import Path
from typing import Optional

EXT = (".png", ".jpg", ".jpeg", ".webp"); MIN_SIDE = 256; MAX_BYTES = 10 * 1024 * 1024      # Flow's reference limits (same as the Elder upload)
NAME = "survival_host"
HOST_SHEET = ("The main person in this picture is the host from the attached reference picture: the same face, hair, skin tone and build, "
              "drawn in this ink-and-watercolour style and dressed for the scene")
# a picture that shows one person: "you", a person, a hunter ... (groups and crowds too: the host is the one in front)
PERSON_RX = re.compile(r"\b(?:you|your|yourself|person|someone|man|woman|he|she|him|his|her|hunter|prepper|survivor|hiker|camper|farmer|homesteader|old[- ]timer|"
                       r"traveller|traveler|guy|father|mother|dad|mom|people|family|host)\b", re.I)

def _root() -> Path:
    from . import library as L
    return L.root()

def picture() -> Optional[str]:
    for ext in EXT:
        p = _root() / f"{NAME}{ext}"
        if p.is_file(): return str(p)
    return None

def set_picture(src: str) -> str:
    """Copies the chosen picture in as the host (any earlier one replaced). Returns "" when done, else what is wrong with it."""
    from PIL import Image
    p = Path(src); ext = p.suffix.lower()
    if ext not in EXT: return "Choose a PNG, JPG or WEBP picture."
    if not p.is_file(): return "That file could not be found."
    if p.stat().st_size > MAX_BYTES: return "That picture is over 10 MB: choose a smaller one."
    try:
        with Image.open(p) as im: im.verify()
        with Image.open(p) as im: w, h = im.size
    except Exception: return "That file is not a picture the app can read."
    if min(w, h) < MIN_SIDE: return f"That picture is too small ({w}x{h}): at least {MIN_SIDE} pixels on each side."
    clear(); _root().mkdir(parents=True, exist_ok=True)
    shutil.copyfile(p, _root() / f"{NAME}{ext}"); return ""

def clear() -> None:
    for ext in EXT:
        try: (_root() / f"{NAME}{ext}").unlink()
        except OSError: pass

def shows_person(text: str) -> bool: return bool(PERSON_RX.search(text or ""))

def add(prompt: str, text: str) -> str:
    """The prompt with the host in it when a host is set and the picture shows a person; else unchanged."""
    if not picture() or not shows_person(text) or HOST_SHEET in prompt: return prompt
    return f"{HOST_SHEET}. {prompt}"

def wants_ref(prompt: str) -> bool: return HOST_SHEET in prompt and picture() is not None

def ref_key() -> str:
    pic = picture()
    return "survhost:" + hashlib.sha1(Path(pic).read_bytes()).hexdigest()[:8] if pic else ""
