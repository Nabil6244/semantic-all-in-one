"""One voice per character for story scripts (the payback look): a script with speaker tags -> one voiceover + who says each word.

    @cast                                  (optional block; without it voices are given out in order)
    Narrator = andrew
    Gus = andrew
    Preston = guy, rate +4%, pitch -2Hz
    @end
    @say                                   (optional) words the voice reads wrong; the captions keep the script's spelling
    Vale Aura = vail aura
    @end
    Turn it back on!                       a line without a tag = the narrator (the hero telling the story)
    Preston: I have forty guests out here!
    [DAY 1 - MONDAY]                       a stage note in square brackets: never spoken

make() writes <project>/voice.mp3, script.txt (only the spoken words), script_tagged.txt (the owner's file) and cast.json (the
spoken turns with their speaker). kit.align() then puts the speaker on every word, so mouths move for the right person."""

from __future__ import annotations

import difflib
import json
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

NARRATOR = "Narrator"
VOICES = {"andrew": "en-US-AndrewNeural", "brian": "en-US-BrianNeural", "guy": "en-US-GuyNeural", "christopher": "en-US-ChristopherNeural",
          "eric": "en-US-EricNeural", "roger": "en-US-RogerNeural", "steffan": "en-US-SteffanNeural", "ryan": "en-GB-RyanNeural",
          "william": "en-AU-WilliamNeural", "jenny": "en-US-JennyNeural", "aria": "en-US-AriaNeural", "ava": "en-US-AvaNeural",
          "emma": "en-US-EmmaNeural", "michelle": "en-US-MichelleNeural", "sonia": "en-GB-SoniaNeural", "ana": "en-US-AnaNeural"}
# sounds the natural voices can act inside a line: "Preston: [laugh] Send me a bill."
ACTS = {"[laugh]", "[chuckle]", "[sigh]", "[gasp]", "[groan]", "[cough]", "[sniff]", "[clear throat]"}
_MEN = ("guy", "roger", "eric", "christopher", "steffan", "brian")
_WOMEN = ("jenny", "aria", "michelle", "emma", "ava")
_TAG = re.compile(r"^\s*([A-Z][\w.'’ ]{0,28}?)\s*(?:\((man|woman)\))?\s*:\s+(\S.*)$")
_NOT_NAMES = {"note", "total", "warning", "rule", "lesson", "step", "part", "section", "chapter", "title", "remember", "ps"}


def parse(text: str) -> dict:
    """{"turns": [{"who", "text"}], "cast": {name: {"voice", "rate", "pitch"}}, "tagged": bool}."""
    cast, turns, in_cast, sex, say_as, in_say = {}, [], False, {}, {}, False
    lines_said = []
    lines = text.replace("\r", "").split("\n")
    counts: dict = {}
    for ln in lines:
        m = _TAG.match(ln)
        if m:
            counts[m.group(1).strip()] = counts.get(m.group(1).strip(), 0) + 1
    declared = {ln.split("=", 1)[0].strip() for ln in lines if "=" in ln and ":" not in ln.split("=", 1)[0]}
    for ln in lines:
        s = ln.strip()
        if s.lower() == "@cast":
            in_cast = True
            continue
        if s.lower() == "@say":
            in_say = True
            continue
        if s.lower() == "@end":
            in_cast = in_say = False
            continue
        if in_say:
            if "=" in s:
                a, b = (x.strip() for x in s.split("=", 1))
                say_as[a] = b
            continue
        if in_cast:
            if "=" in s:
                name, spec = (x.strip() for x in s.split("=", 1))
                bits = [b.strip() for b in spec.split(",")]
                c = {"voice": VOICES.get(bits[0].lower(), bits[0]), "rate": "+0%", "pitch": "+0Hz"}
                for b in bits[1:]:
                    k, _, v = b.partition(" ")
                    if k.lower() in ("rate", "pitch") and re.fullmatch(r"[+-]\d+(%|Hz)", v.strip()):
                        c[k.lower()] = v.strip()
                cast[name] = c
            continue
        if not s or re.fullmatch(r"\[[^\]]*\]", s):
            continue
        m = _TAG.match(ln)
        who, said = NARRATOR, s
        if m and m.group(1).strip().lower() not in _NOT_NAMES and (
                m.group(1).strip() in declared or m.group(2) or counts[m.group(1).strip()] > 1 or all(w[0].isupper() for w in m.group(1).split())):   # not "One rule: ..."
            who, said = m.group(1).strip(), m.group(3).strip()
            if m.group(2):
                sex[who] = m.group(2)
        acted = re.sub(r"\s+", " ", re.sub(r"\[[^\]]*\]", lambda b: b.group(0).lower() if b.group(0).lower() in ACTS else " ", said)).strip()
        said = re.sub(r"\s+", " ", re.sub(r"\[[^\]]*\]", " ", said)).strip()
        if not said:
            continue
        lines_said.append({"who": who, "text": said, "say": acted})
        if turns and turns[-1]["who"] == who:
            turns[-1]["text"] += " " + said
            turns[-1]["say"] += " " + acted
        else:
            turns.append({"who": who, "text": said, "say": acted})
    if len(turns) == 1 and len(lines_said) > 1:      # one narrator: every paragraph its own take (a breath between them; a misread number re-reads only its paragraph)
        turns = lines_said
    return {"turns": turns, "cast": cast, "sex": sex, "say_as": say_as, "tagged": any(t["who"] != NARRATOR for t in turns)}


def assign(parsed: dict, narrator_voice: str) -> dict:
    """Every speaker's voice. Undeclared people get the next free voice (women after "(woman)"), never the narrator's own."""
    cast = {k: dict(v) for k, v in parsed["cast"].items()}
    cast.setdefault(NARRATOR, {"voice": narrator_voice, "rate": "+0%", "pitch": "+0Hz"})
    used = {c["voice"] for c in cast.values()}
    for t in parsed["turns"]:
        if t["who"] in cast:
            continue
        pool = [VOICES[n] for n in (_WOMEN if parsed["sex"].get(t["who"]) == "woman" else _MEN)]
        v = next((x for x in pool if x not in used), pool[len(cast) % len(pool)])
        used.add(v)
        cast[t["who"]] = {"voice": v, "rate": "+4%", "pitch": "+0Hz"}
    return cast


def _say(turn: dict, c: dict, out: Path) -> Path:
    import asyncio
    import edge_tts
    last = None
    for _ in range(3):                     # the free service drops a request now and then
        try:
            asyncio.run(edge_tts.Communicate(turn["text"], STYLED.get(c["voice"], c)["voice"], rate=c["rate"], pitch=c["pitch"]).save(str(out)))
            if out.exists() and out.stat().st_size > 0:
                return out
        except Exception as exc:  # noqa: BLE001
            last = exc
    raise RuntimeError(f"the voice {c['voice']} failed on '{turn['text'][:60]}': {last or 'no audio'}")


_ONES = tuple(("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen").split())
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def _num(n: int) -> str:
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + ("-" + _ONES[n % 10] if n % 10 else "")
    if n < 1000:
        return _ONES[n // 100] + " hundred" + (" " + _num(n % 100) if n % 100 else "")
    for size, name in ((10 ** 9, "billion"), (10 ** 6, "million"), (1000, "thousand")):
        if n >= size:
            return _num(n // size) + f" {name}" + (" " + _num(n % size) if n % size else "")
    return str(n)


def spell_numbers(text: str) -> str:
    """Prices and numbers as words: a natural voice reads "$412" wrong now and then ("four twenty-four"), words it reads right."""
    def noun(m):                     # "a $9 timer" -> nine-dollar timer; "a $412." -> dollars
        return m.group(1) and re.match(r"\s+(?!(?:for|and|or|to|in|on|a|an|of|from|per|each|by|at|with|if|when|because|more|less|every|out|off|back)\b)[a-z]", text[m.end():])

    def money(m):
        whole, cents, unit = int(m.group(2).replace(",", "")), m.group(3), m.group(4)
        if unit:
            return f"{m.group(1) or ''}{_num(whole)}{' point ' + ' '.join(_ONES[int(c)] for c in cents) if cents else ''} {unit} dollar{'' if noun(m) else 's'}"
        if cents and len(cents) == 2 and int(cents):
            return f"{m.group(1) or ''}{_num(whole)} {'oh ' if int(cents) < 10 else ''}{_num(int(cents))}" if whole < 1000 else \
                   f"{m.group(1) or ''}{_num(whole)} dollars and {_num(int(cents))} cents"
        return f"{m.group(1) or ''}{_num(whole)}{'-dollar' if noun(m) else ' dollar' if whole == 1 else ' dollars'}"

    def plain(m):
        raw, dec, pct = m.group(1), m.group(2), m.group(3)
        n = int(raw.replace(",", ""))
        if raw in ("911", "311", "411"):
            return " ".join(_ONES[int(c)] for c in raw)
        if "," not in raw and not dec and not pct and 1100 <= n <= 2099 and len(raw) == 4 and not 2000 <= n <= 2009:      # a year
            return _num(n // 100) + (" hundred" if n % 100 == 0 else " oh " + _ONES[n % 100] if n % 100 < 10 else " " + _num(n % 100))
        return _num(n) + (" point " + " ".join(_ONES[int(c)] for c in dec) if dec else "") + (" percent" if pct else "")
    text = re.sub(r"\b(\d{1,2}):([0-5]\d)\b", lambda m: _num(int(m.group(1))) + ("" if m.group(2) == "00" else (" oh " if m.group(2)[0] == "0" else " ") + _num(int(m.group(2)))), text)
    text = re.sub(r"((?:\b(?:a|an|the|my|his|her|your|their|our|one|this|that|another)\s+)?)\$(\d[\d,]*)(?:\.(\d+))?(?:\s+(thousand|million|billion)\b)?", money, text, flags=re.I)
    return re.sub(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?(%)?(?![\w:])", plain, text)


# How the voice should read words it gets wrong. Only the voice sees these; captions and word times keep the script's spelling.
SAY = {"G-Wagon": "Gee-Wagon", "G-Wagons": "Gee-Wagons", "G Wagon": "Gee-Wagon", "HOA": "H O A", "HOAs": "H O A's", "HOA's": "H O A's", "GPS": "G P S", "SUV": "S U V", "SUVs": "S U Vs",
       "ATV": "A T V", "LLC": "L L C", "CCTV": "C C T V", "4K": "four K", "VIP": "V I P", "VIPs": "V I Ps", "COI": "C O I", "DIY": "D I Y", "Sq. Ft.": "square feet", "sq. ft.": "square feet"}


def spoken(text: str, say_as: dict | None = None) -> str:
    """The line as the voice should get it: awkward words spelled by sound, units, times and numbers in words."""
    for a, b in sorted({**SAY, **(say_as or {})}.items(), key=lambda q: -len(q[0])):
        text = re.sub(rf"(?<![\w-]){re.escape(a)}(?![\w])", lambda _m, b=b: b, text, flags=0 if a in SAY else re.I)
    text = re.sub(r"§\s*", "Section ", text)
    text = re.sub(r"\b(\d{1,2})-(1\d\d)\b", lambda m: f"{_num(int(m.group(1)))} dash one {_num(int(m.group(2)) - 100)}", text)      # Section 44-112
    text = re.sub(r"(\$[\d,]+(?:\.\d+)?)\s*/\s*(day|week|month|year|hour)\b", r"\1 a \2", text)
    text = re.sub(r"(\d(?::\d\d)?)\s*([AaPp])\.?\s?[Mm]\b(?:\.(?=\s+[a-z]|,))?", lambda m: f"{m.group(1)} {m.group(2).upper()} M", text)
    text = re.sub(r"\b([A-Za-z-]+) ([AaPp])\.?[Mm]\b(?:\.(?=\s+[a-z]|,))?(?=[\s,.!?]|$)", lambda m: f"{m.group(1)} {m.group(2).upper()} M" if m.group(1).lower().split("-")[0] in _ONES + tuple(_TENS) else m.group(0), text)
    return spell_numbers(text)


REF_TEXT = ("So here is the thing about my neighbour. He smiled at me, shook my hand, and then did exactly what he wanted. I mean, who does that? "
            "I stood there for a second, and I laughed. Fine. If that is how you want to play it, then we can play it that way, my friend.")


# Reading styles: the natural voice copies HOW its sample is read, so a crime story needs a crime-story sample ("Narrator = casefile").
STYLED = {"casefile": {"voice": VOICES["andrew"], "rate": "-6%", "pitch": "-3Hz", "text":
          "He was a decorated sergeant. Eighteen years on the force. And on a cold November night, in the back of a parked car, he took the money. "
          "Nobody saw it. That is what he believed. But three blocks away, federal agents were watching. They had the calls. They had the video. "
          "And they had been waiting for this moment for four years."}}


def natural_ready() -> bool:
    """The natural voices (Chatterbox, on this computer) are set up. They are set up from the Voiceover tab."""
    try:
        from voice_clone import chatterbox_engine as cb
        return cb.is_ready()
    except Exception:  # noqa: BLE001
        return False


def reference(voice: str) -> Path:
    """The recording a natural voice copies: an audio file, a voice saved in the Voiceover tab, or an Edge voice (a short sample is
    made once and kept)."""
    from voice_clone import chatterbox_engine as cb
    from voice_clone import engine
    f = Path(voice).expanduser()
    home = engine.data_dir() / "cast_refs"
    home.mkdir(parents=True, exist_ok=True)
    if f.suffix and f.is_file():
        import hashlib
        out = home / f"{f.stem}_{hashlib.md5(f.read_bytes()).hexdigest()[:8]}.wav"
        return out if out.exists() else cb.save_reference(str(f), out)
    saved = engine.data_dir() / "voices" / re.sub(r"\s+", "_", voice.strip()) / "sample.wav"
    if saved.is_file():
        return saved
    if voice not in STYLED and not re.fullmatch(r"[a-z]{2,3}-[A-Z]{2}-\w+Neural", voice):
        raise ValueError(f"no voice called '{voice}': use one of {', '.join(VOICES)}, a voice saved in the Voiceover tab, or an audio file")
    out = home / f"{voice}.wav"
    if not out.exists():
        st = STYLED.get(voice, {"voice": voice, "rate": "+0%", "pitch": "+0Hz", "text": REF_TEXT})
        with tempfile.TemporaryDirectory() as td:
            cb.save_reference(str(_say({"text": st["text"]}, st, Path(td) / "ref.mp3")), out)
    return out


def _natural(turns: list, cast: dict, keep: Path, log: Callable, say_as: dict | None = None) -> list:
    """Every turn read by Chatterbox in its speaker's voice -> [(turn index, wav)]. Pieces are kept, so only changed lines are read again."""
    import hashlib

    import edge_voiceover as ev
    from voice_clone import chatterbox_engine as cb
    from voice_clone import house
    keep.mkdir(parents=True, exist_ok=True)
    refs = {w: str(reference(cast[w]["voice"])) for w in dict.fromkeys(t["who"] for t in turns)}
    own = house.pick(" ".join(t["text"] for t in turns))
    lang = own[0] if own else ""
    if own:
        refs[NARRATOR] = str(own[1])
    pieces = []
    for i, t in enumerate(turns):
        line = t.get("say") or t["text"]
        if own:                                                # numbers in German / French words, never English ones
            for a, b in (say_as or {}).items():
                line = re.sub(rf"(?<![\w-]){re.escape(a)}(?![\w])", lambda _m, b=b: b, line, flags=re.I)
            line = house.spell(line, lang)
        else:
            line = spoken(line, say_as)
        for part in ev.split_script(line, cb.MAX_CHUNK_CHARS):
            key = hashlib.md5((lang + refs[t["who"]] + part).encode("utf-8")).hexdigest()[:12]
            pieces.append({"turn": i, "text": part, "ref": refs[t["who"]], "out": str(keep / f"{key}.wav")})

    def speak(todo: list) -> None:
        job = keep / "job.json"
        job.write_text(json.dumps({"ref": todo[0]["ref"], "device": "", "lang": lang, "pieces": todo}), encoding="utf-8")
        with open(keep / "run.log", "w", encoding="utf-8") as err:
            proc = subprocess.Popen(cb.speak_cmd() + [str(job)], stdout=subprocess.PIPE, stderr=err,
                                    stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", env=cb._child_env())
            why, done = "", 0
            for ln in proc.stdout:
                try:
                    e = json.loads(ln)
                except ValueError:
                    continue
                why = e.get("error", why)
                if "done" in e:
                    done += 1
                    log(f"natural voices: {done} of {len(todo)} lines")
            proc.wait()
        if any(not Path(p["out"]).exists() for p in todo):
            raise RuntimeError(f"the natural voices stopped early: {why or 'see ' + str(keep / 'run.log')}")

    todo = sorted({p["out"]: p for p in pieces if not Path(p["out"]).exists()}.values(), key=lambda p: p["ref"])
    if todo:
        speak(todo)
        if lang:
            house.recheck(todo, lang, speak, log)
    return [(p["turn"], Path(p["out"])) for p in pieces]


def _wrong_numbers(turns: list, takes: list) -> dict:
    """Listen back: {turn index: [script numbers the voice did not say]}. Captions show the script, so a misread price would be hidden."""
    from agent_kit.autodirect import words_to_numbers
    from whisper_backend import transcribe
    bad = {}
    for i, t in enumerate(turns):
        want = {float(x.replace(",", "")) for x in re.findall(r"(?<![\w.])\d[\d,]*(?:\.\d+)?(?![\w:])", t["text"])}
        if not want:
            continue
        heard = ""
        for n, f in takes:
            if n == i:
                segs, _ = transcribe(str(f), "small", log=lambda *_: None)
                heard += " " + " ".join(x.text for x in segs)
        heard = re.sub(r"(\d)\s*,\s*(?=\d{3}(?!\d))", r"\1", heard)       # "$5,200" (also heard as "$5 ,200") is one number, not 5 and 200
        got = {v for v, _, _ in words_to_numbers(heard.replace("$", " "))}
        plain = re.sub(r"[-\s]+", " ", heard.lower())                     # $8.99 comes back as "8.99", "899" or "eight ninety-nine"
        same = lambda w: w in got or (w % 1 and (w * 100 in got or re.sub(r"[-\s]+", " ", spell_numbers(f"${w:.2f}")) in plain))  # noqa: E731
        miss = sorted(w for w in want if not same(w))
        if miss:
            bad[i] = miss
    return bad


def _loudness(files: list) -> float:
    """Integrated loudness of several takes together (LUFS)."""
    args = [x for f in files for x in ("-i", str(f))]
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *args, "-filter_complex", "".join(f"[{i}:a]aresample=48000,aformat=channel_layouts=mono[a{i}];" for i in range(len(files)))
                        + "".join(f"[a{i}]" for i in range(len(files))) + f"concat=n={len(files)}:v=0:a=1,ebur128[o]", "-map", "[o]", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    return float(m[-1]) if m else -20.0


def make(tagged: Path, project: Path, narrator_voice: str = VOICES["andrew"], log: Callable = print, gap: float = 0.2, engine: str = "") -> Path:
    """The whole voiceover, one voice per speaker -> <project>/voice.mp3 (also script.txt, script_tagged.txt, cast.json).
    engine: "natural" (Chatterbox on this computer, the default when it is set up) or "edge" (free online voices, flatter)."""
    P = Path(project)
    p = split(tagged, P)
    if not p["turns"]:
        raise ValueError("the script has no spoken lines")
    cast = assign(p, narrator_voice)
    turns, say_as = p["turns"], ([p["say_as"]] if p.get("say_as") else [])
    from voice_clone import house
    own = house.pick(" ".join(t["text"] for t in turns))       # German / French: always the owner's own narrator
    if own:
        engine, cast[NARRATOR] = "natural", {**cast[NARRATOR], "voice": str(own[1])}
    engine = engine or ("natural" if natural_ready() else "edge")
    for who in dict.fromkeys(t["who"] for t in turns):
        log(f"voice for {who}: {cast[who]['voice']} ({engine})")
    if engine == "edge":
        log("these are the basic online voices; set up Chatterbox once in the Voiceover tab for natural ones")
    out = P / "voice.mp3"
    with tempfile.TemporaryDirectory() as td:
        if engine == "natural":
            takes = _natural(turns, cast, P / "voice" / "pieces", log, *say_as)
            for again in (1, 2, 3):
                bad = {} if own else _wrong_numbers(turns, takes)      # German / French lines were already listened back to
                if not bad:
                    break
                said = "; ".join(f"{cast_who} line {i + 1}: {', '.join(f'{x:g}' for x in v)}" for i, v in bad.items() for cast_who in [turns[i]["who"]])
                if again == 3:
                    log(f"WARNING: listen to these numbers, the voice may say them wrong: {said}")
                    break
                log(f"a number was not heard right, reading it again: {said}")
                for i, f in takes:
                    if i in bad:
                        f.unlink(missing_ok=True)
                takes = _natural(turns, cast, P / "voice" / "pieces", log, *say_as)
        else:
            takes = [(i, Path(td) / f"{i:04d}.mp3") for i in range(len(turns))]
            with ThreadPoolExecutor(6) as ex:
                list(ex.map(lambda a: _say({**turns[a[0]], "text": spoken(turns[a[0]]["text"], p.get("say_as"))}, cast[turns[a[0]]["who"]], a[1]), takes))
        # One steady gain per PERSON (never loudnorm per line: it rides the volume inside a short line and sounds squashed), a light
        # clean-up, then a breath: short inside a turn, a little longer when somebody else speaks.
        gain = {w: -18.0 - _loudness([f for i, f in takes if turns[i]["who"] == w]) for w in {t["who"] for t in turns}}
        args, fl = [], []
        for n, (i, f) in enumerate(takes):
            args += ["-i", str(f)]
            c = cast[turns[i]["who"]]
            rate = 1 + int(c["rate"].rstrip("%")) / 100 if engine == "natural" else 1.0      # Edge already spoke at its own rate
            pause = gap if n + 1 < len(takes) and takes[n + 1][0] != i else gap * 1.2
            fl.append(f"[{n}:a]aresample=48000:filter_size=64,aformat=channel_layouts=mono,silenceremove=start_periods=1:start_threshold=-50dB,areverse,"
                      f"silenceremove=start_periods=1:start_threshold=-50dB,areverse," + (f"atempo={rate:.3f}," if abs(rate - 1) > 0.01 else "")
                      + f"volume={gain[turns[i]['who']]:.2f}dB,afade=t=in:d=0.008,apad=pad_dur={pause:.3f}[a{n}]")
        graph = ";".join(fl) + ";" + "".join(f"[a{n}]" for n in range(len(takes))) + (
            f"concat=n={len(takes)}:v=0:a=1,highpass=f=70,equalizer=f=280:t=q:w=1:g=-1.5,equalizer=f=4200:t=q:w=1:g=1.5,"
            "acompressor=threshold=-24dB:ratio=3:attack=5:release=120:knee=6:makeup=2,alimiter=limit=0.5:level=0:attack=3:release=60[o]")
        r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args, "-filter_complex", graph,
                            "-map", "[o]", "-c:a", "libmp3lame", "-b:a", "320k", str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode or not out.exists():
            raise RuntimeError("joining the voices failed: " + r.stderr[-400:])
    return out


def split(tagged: Path, project: Path) -> dict:
    """Write script.txt (spoken words only), script_tagged.txt and cast.json from a tagged script; the owner's own voiceover
    uses only this part."""
    P = Path(project)
    text = Path(tagged).read_text(encoding="utf-8-sig")
    p = parse(text)
    (P / "script_tagged.txt").write_text(text, encoding="utf-8")
    (P / "script.txt").write_text("\n".join(t["text"] for t in p["turns"]) + "\n", encoding="utf-8")
    (P / "cast.json").write_text(json.dumps({"turns": p["turns"]}, ensure_ascii=False, indent=1), encoding="utf-8")
    return p


def tag_words(words: list, turns: list) -> list:
    """Line the heard words up with the tagged turns: every word gets "who", and where the listener misheard ("For $112" for
    "$412") the script's own words are used over the same moment. A voice that does not follow the script keeps its own words."""
    n = lambda s: re.sub(r"[^\w]", "", s.lower())  # noqa: E731
    said = [(w, t["who"]) for t in turns for w in t["text"].split() if n(w)]
    heard = [n(w["w"]) for w in words]
    ops = difflib.SequenceMatcher(None, heard, [n(w) for w, _ in said], autojunk=False).get_opcodes()
    follows = sum(i2 - i1 for op, i1, i2, _, _ in ops if op == "equal") >= 0.6 * max(1, len(said))
    out: list = []
    for op, i1, i2, j1, j2 in ops:
        if op == "insert":                                    # not heard at all: nothing to time it with
            continue
        if op == "delete" or not follows and op == "replace":
            near = said[min(j1, len(said) - 1)][1] if said else NARRATOR
            if not (follows and op == "delete" and i2 - i1 <= 2):       # a stray sound the script does not have is dropped
                out += [{**w, "who": near} for w in words[i1:i2]]
            continue
        if op == "equal":
            out += [{**words[i], "w": said[j1 + i - i1][0], "who": said[j1 + i - i1][1]} for i in range(i1, i2)]
            continue
        a, b, text = words[i1]["s"], words[i2 - 1]["e"], said[j1:j2]    # share the moment by word length
        size = [len(w) + 1 for w, _ in text]
        for (w, who), k in zip(text, range(len(text))):
            s0, s1 = a + (b - a) * sum(size[:k]) / sum(size), a + (b - a) * sum(size[:k + 1]) / sum(size)
            out.append({"w": w, "s": round(s0, 3), "e": round(s1, 3), "who": who})
    return out
