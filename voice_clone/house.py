"""The owner's own narrators for German and French: every German or French video is read in a clone of the owner's recording.

    setup("de", "german recording.mp3")      once: keeps the sample as the saved voice "German" (it also shows in the Voiceover tab)
    pick(script) -> ("de", sample.wav)       the rule: a German or French script -> its narrator; any other language -> None

The Turbo model speaks only English, so these are read by Chatterbox Multilingual v3 on MLX (job["lang"], see
chatterbox_mlx_worker.py). Numbers are spelled out in the script's language first, and every piece is listened to afterwards:
one that does not say its words is read again. The recordings stay in this Mac's voice_clone data folder, never in the repo.
"""
from __future__ import annotations

import difflib
import os
import re
import unicodedata
from pathlib import Path
from typing import Callable, Optional

NAMES = {"de": "German", "fr": "French"}
GOOD_MATCH = 0.96          # share of a piece's words that must be heard back; under it the piece is read again
WARN_MATCH = 0.90          # still under this after the retakes: tell the maker to listen (a rare name alone does not get here)
RETAKES = 2

_WORDS = {
    "de": set("der die das und ist nicht ein eine einen einem einer mit auf für von den dem des sich auch wird werden sind war wie aber "
              "oder wenn nur noch nach bei aus durch über zum zur dass sie ich wir ihr kann hat haben wurde im am".split()),
    "fr": set("le la les et est une des du que qui dans pour pas sur avec ce cette ces sont était mais ou où il elle ils nous vous au aux "
              "par plus son sa ses leur leurs être fait comme tout très même ne se un en y a à dit quand sans deux".split()),
    "other": set("the and is not of to that with for on it was are this you they his her from have has be by at "      # English
                 "el los las y no es con para por una del como más pero su al lo "                                   # Spanish
                 "il di che non per sono della dei gli nel alla "                                                    # Italian
                 "o os as e não com uma da do em mais seu "                                                          # Portuguese
                 "het een van niet dat ook zijn wordt maar bij naar voor ik je "                                     # Dutch
                 "och att som är på för av inte ett".split()),                                                        # Swedish
}


def detect(text: str) -> str:
    """"de", "fr" or "" (anything else), from the small words every sentence needs."""
    words = re.findall(r"[^\W\d_]+", unicodedata.normalize("NFC", text or "").lower())
    if len(words) < 3:
        return ""
    n = {k: sum(w in v for w in words) for k, v in _WORDS.items()}
    best = max(("de", "fr"), key=n.get)
    rival = max(v for k, v in n.items() if k != best)
    return best if n[best] >= max(2, 0.15 * len(words)) and n[best] > 1.2 * rival else ""


def sample(lang: str) -> Path:
    from . import engine
    return engine.data_dir() / "voices" / NAMES[lang] / "sample.wav"


def pick(text: str) -> Optional[tuple]:
    """(language, sample) of the narrator this script must have, or None: another language, or no narrator set up here."""
    from . import chatterbox_engine as cb
    lang = detect(text)
    return (lang, sample(lang)) if lang and cb.use_mlx() and sample(lang).is_file() else None


def setup(lang: str, recording: str, ffmpeg: str = "ffmpeg") -> Path:
    from . import engine
    audio = engine.read_audio(str(recording), ffmpeg, seconds=engine.MAX_SAMPLE_SEC)
    if engine.speech_seconds(audio) < 4:           # Chatterbox learns a voice from ~5 s; OpenVoice's check asks for more
        raise ValueError("less than 4 s of speech in that recording")
    engine.make_voice(NAMES[lang], audio, None, source=str(recording), ffmpeg=ffmpeg)
    return sample(lang)


# ---- numbers in words -----------------------------------------------------------------------------------------------------

_DE = ("null ein zwei drei vier fünf sechs sieben acht neun zehn elf zwölf dreizehn vierzehn fünfzehn sechzehn siebzehn achtzehn "
       "neunzehn").split()
_DE10 = "_ _ zwanzig dreißig vierzig fünfzig sechzig siebzig achtzig neunzig".split()
_FR = ("zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize dix-sept dix-huit dix-neuf").split()
_FR10 = "_ _ vingt trente quarante cinquante soixante soixante quatre-vingt quatre-vingt".split()


def _de(n: int, end: bool = True) -> str:
    if n < 20:
        return "eins" if n == 1 and end else _DE[n]
    if n < 100:
        return (_DE[n % 10] + "und" if n % 10 else "") + _DE10[n // 10]
    if n < 1000:
        return _DE[n // 100] + "hundert" + (_de(n % 100, end) if n % 100 else "")
    if n < 10 ** 6:
        return _de(n // 1000, False) + "tausend" + (_de(n % 1000, end) if n % 1000 else "")
    for size, one, many in ((10 ** 9, "eine Milliarde", "Milliarden"), (10 ** 6, "eine Million", "Millionen")):
        if n >= size:
            head = one if n // size == 1 else f"{_de(n // size)} {many}"
            return head + (" " + _de(n % size, end) if n % size else "")
    return str(n)


def _de_year(n: int) -> str:
    return _de(n // 100, False) + "hundert" + (_de(n % 100) if n % 100 else "")


def _de_nth(n: int) -> str:
    """"dritten", "neunzehnten": the form after "am / im / des", by far the most common in narration."""
    odd = {1: "ersten", 3: "dritten", 7: "siebten", 8: "achten"}
    return odd.get(n) or _de(n) + ("ten" if n < 20 else "sten")


def _fr(n: int, last: bool = True) -> str:
    if n < 20:
        return _FR[n]
    if n < 100:
        t, u = divmod(n, 10)
        if t in (7, 9):
            u += 10
        if not u:
            return _FR10[t] + ("s" if t == 8 and last else "")
        return _FR10[t] + (" et " if u in (1, 11) and t < 8 else "-") + _FR[u]
    if n < 1000:
        h, r = divmod(n, 100)
        return ("" if h == 1 else _FR[h] + " ") + "cent" + ("s" if h > 1 and not r and last else "") + (" " + _fr(r, last) if r else "")
    if n < 10 ** 6:
        h, r = divmod(n, 1000)
        return ("" if h == 1 else _fr(h, False) + " ") + "mille" + (" " + _fr(r, last) if r else "")
    for size, name in ((10 ** 9, "milliard"), (10 ** 6, "million")):
        if n >= size:
            h, r = divmod(n, size)
            return f"{_fr(h)} {name}{'s' if h > 1 else ''}" + (" " + _fr(r, last) if r else "")
    return str(n)


_UNITS = {"de": {"%": "Prozent", "€": "Euro", "$": "Dollar", "£": "Pfund", "°C": "Grad Celsius", "°": "Grad", "km/h": "Kilometer pro Stunde", "km": "Kilometer",
                 "kg": "Kilogramm", "cm": "Zentimeter", "mm": "Millimeter", "m": "Meter", "g": "Gramm"},
          "fr": {"%": "pour cent", "€": "euros", "$": "dollars", "£": "livres", "°C": "degrés Celsius", "°": "degrés", "km/h": "kilomètres par heure",
                 "km": "kilomètres", "kg": "kilogrammes", "cm": "centimètres", "mm": "millimètres", "m": "mètres", "g": "grammes"}}
_MONTHS = "Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember"


def spell(text: str, lang: str) -> str:
    """Numbers and units as words, the way they are read aloud: "1912" -> "neunzehnhundertzwölf" / "mille neuf cent douze"."""
    text = unicodedata.normalize("NFC", text)
    say = _de if lang == "de" else _fr
    sp = "[ \\u00a0\\u202f]"
    text = re.sub(r"(?<![\w.,)])[-−–](?=\d)", "minus " if lang == "de" else "moins ", text)
    text = re.sub(r"(?<=\d)\s?[-–]\s?(?=\d)", " bis " if lang == "de" else " à ", text)          # 8-12 repetitions
    text = re.sub(r"(?<=\d)\s?[x×]\s?(?=\d)", " mal " if lang == "de" else " fois ", text)
    text = re.sub(r"([€$£])\s?(\d[\d.,]*\d|\d)", r"\2 \1", text)
    units = "|".join(re.escape(u) for u in sorted(_UNITS[lang], key=len, reverse=True))
    text = re.sub(rf"(?<=\d){sp}?({units})(?![\w/])", lambda m: " " + _UNITS[lang][m.group(1)], text)
    text = re.sub(r"[€$£%]", lambda m: _UNITS[lang][m.group()], text)
    if lang == "de":
        text = re.sub(rf"\b(\d{{1,2}})\.(?=\s+(?:{_MONTHS}|Jahrhundert|Jahrtausend)\w*)", lambda m: _de_nth(int(m.group(1))), text)
        text = re.sub(r"\b(\d{1,2}):(\d\d)(?:\s*Uhr)?", lambda m: _de(int(m.group(1)), False) + " Uhr" + (" " + _de(int(m.group(2))) if int(m.group(2)) else ""), text)
        text = re.sub(r"\b(1[1-9]\d\d)er\b", lambda m: _de_year(int(m.group(1))) + "er", text)
        text = re.sub(r"(?<![\d.,])(1[1-9]\d\d)\b(?![.,]\d)", lambda m: _de_year(int(m.group(1))), text)
        text = re.sub(r"\b\d{1,3}(?:\.\d{3})+(?!\d)", lambda m: m.group().replace(".", ""), text)
        text = re.sub(r"(?<![\d.,])1(?= [^\W\d_])", "ein", text)      # "ein Kilometer", never "eins Kilometer"
    else:
        text = re.sub(r"\b(\d{1,2})\s?h\s?(\d\d)?\b", lambda m: ("une" if m.group(1) == "1" else _fr(int(m.group(1)))) + " heure" + ("" if m.group(1) in "01" else "s")
                      + (" " + _fr(int(m.group(2))) if m.group(2) and int(m.group(2)) else ""), text)
        text = re.sub(r"\b1er\b", "premier", text)
        text = re.sub(r"\b1re\b", "première", text)
        text = re.sub(r"\b(\d+)(?:e|ème)\b", lambda m: _fr_nth(int(m.group(1))), text)
        text = re.sub(rf"\b\d{{1,3}}(?:{sp}\d{{3}})+(?!\d)", lambda m: re.sub(sp, "", m.group()), text)
    comma = " Komma " if lang == "de" else " virgule "
    text = re.sub(r"\b(\d+)[.,](\d+)\b", lambda m: say(int(m.group(1))) + comma + " ".join(say(int(d)) for d in m.group(2)), text)
    return re.sub(r"\d+", lambda m: say(int(m.group())), text)


def _fr_nth(n: int) -> str:
    w = _fr(n, False)
    return "premier" if n == 1 else w[:-1] + "vième" if w.endswith("neuf") else w + "uième" if w.endswith("cinq") else w.rstrip("e") + "ième"


# ---- listening back -------------------------------------------------------------------------------------------------------

def _plain(text: str, lang: str) -> list:
    t = unicodedata.normalize("NFKD", spell(text, lang).lower().replace("ß", "ss"))
    return re.findall(r"[a-z]+", "".join(c for c in t if not unicodedata.combining(c)))


def match(wanted: str, heard: str, lang: str) -> float:
    """1.0 = every word of the line was heard and nothing else ("depuis des mois" heard as "de plus des moins" costs three)."""
    a, b = _plain(wanted, lang), _plain(heard, lang)
    if "".join(a) == "".join(b):                       # only written apart or together ("Kraft Training")
        return 1.0
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def _hear(path: str, lang: str) -> str:
    from whisper_backend import transcribe
    segs, _ = transcribe(path, "large-v3-turbo", language=lang, log=lambda *_: None)
    return " ".join(s.text for s in segs)


def recheck(pieces: list, lang: str, speak: Callable[[list], None], log: Callable = print, hear: Callable = _hear) -> list:
    """Listen to new pieces ({"text", "out"}) and have the bad ones read again; the best take stays. Returns [(text, score)] still
    under WARN_MATCH. A check that cannot run (no Whisper here) never stops a voiceover."""
    def score(p):
        return match(p["text"], hear(p["out"], lang), lang)
    try:
        now = {p["out"]: score(p) for p in pieces}
    except Exception as exc:  # noqa: BLE001
        log(f"the voice was not listened back to: {type(exc).__name__}: {str(exc)[:120]}")
        return []
    for take in range(1, RETAKES + 1):
        bad = [p for p in pieces if now[p["out"]] < GOOD_MATCH]
        if not bad:
            break
        log(f"reading {len(bad)} unclear line(s) again")
        for p in bad:
            p["take"] = take                               # another seed: MLX would otherwise read it exactly the same again
            os.replace(p["out"], p["out"] + ".old")
        try:
            speak(bad)
        finally:
            for p in bad:                                  # a stopped retake gives the earlier take back
                old = p["out"] + ".old"
                if not os.path.isfile(p["out"]):
                    os.replace(old, p["out"])
        for p in bad:
            old = p["out"] + ".old"
            if not os.path.isfile(old):
                continue
            s = score(p)
            if s > now[p["out"]]:
                now[p["out"]] = s
                os.unlink(old)
            else:
                os.replace(old, p["out"])
    left = [(p["text"], round(now[p["out"]], 2)) for p in pieces if now[p["out"]] < WARN_MATCH]
    for t, s in left:
        log(f"WARNING: listen to this line, it may be unclear ({s:.0%}): {t[:90]}")
    return left
