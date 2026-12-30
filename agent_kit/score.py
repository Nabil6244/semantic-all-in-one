"""Film sound for news-led looks (fed_case): news SOUND BITES inside the voiceover, and a film score instead of one looped bed.

bites(project, [...])   puts real news audio between two sentences of the voiceover (the interview line the story is about), levelled to the
                        narrator. The word times move with it and the bite's own words are captioned like the narrator's.
build(P, end)           the score: real composed tracks cut to the chapters, crossfaded, with a deep low end, a slow heartbeat and a wide
                        stereo picture; it drops out just before the title and the biggest reveals ("hush").
Both only read and write inside the project folder; the owner's voice file is kept as it is."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np

SR = 48000
REPO = Path(__file__).resolve().parent.parent
MUSIC = REPO / "assets" / "music"
AIR = 0.32                 # silence before and after a bite (s)


def _read(src, a: float = 0.0, d: float = 0.0, ch: int = 1, af: str = "") -> np.ndarray:
    cmd = ["ffmpeg", "-v", "error", *(["-ss", f"{a:.3f}"] if a else []), *(["-t", f"{d:.3f}"] if d else []), "-i", str(src), "-vn",
           *(["-af", af] if af else []), "-ac", str(ch), "-ar", str(SR), "-f", "f32le", "-"]
    r = subprocess.run(cmd, capture_output=True, timeout=600)
    if r.returncode or not r.stdout:
        raise RuntimeError(f"cannot read the sound of {Path(src).name}: {r.stderr.decode(errors='replace')[-200:] or 'it has no sound'}")
    x = np.frombuffer(r.stdout, dtype="<f4").astype(np.float64)
    return x if ch == 1 else x[: len(x) // ch * ch].reshape(-1, ch)


def _write(path: Path, x: np.ndarray) -> Path:
    x = np.clip(x, -1, 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1 if x.ndim == 1 else x.shape[1])
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    return path


def loud(x: np.ndarray) -> float:
    """Level of the spoken / played parts only (dBFS): the mean of the frames within 20 dB of the loud ones, so pauses do not count."""
    m = x if x.ndim == 1 else x.mean(1)
    n = SR // 20
    if len(m) < n:
        return -60.0
    p = (m[: len(m) // n * n].reshape(-1, n) ** 2).mean(1)
    top = np.percentile(p, 95)
    return float(10 * np.log10(max(1e-9, p[p > top / 100].mean()))) if top > 0 else -60.0


# ---- sound bites --------------------------------------------------------------------------------------------------------------------------
def _heard(wav: Path) -> list:
    import sys
    sys.path.insert(0, str(REPO))
    from whisper_backend import transcribe
    segs, _ = transcribe(str(wav), "small", log=lambda *_: None, word_timestamps=True)
    return [{"w": w.word.strip(), "s": float(w.start), "e": float(w.end)} for s in segs for w in (s.words or [])]


def _norm(s: str) -> str:
    return re.sub(r"[^\w ]", "", s.lower()).strip()


def _reword(heard: list, text: str) -> list:
    """The bite's captions in the words you checked, on the times the machine heard (it mishears old tape: "concentrated" for "incarcerated")."""
    import difflib
    import re
    n = lambda w: re.sub(r"[^a-z0-9$]", "", w.lower())      # noqa: E731
    want = text.split()
    if not heard or not want:
        return heard
    out = []
    for op, i0, i1, j0, j1 in difflib.SequenceMatcher(None, [n(h["w"]) for h in heard], [n(w) for w in want], autojunk=False).get_opcodes():
        if op == "equal":
            out += [{**heard[i], "w": want[j]} for i, j in zip(range(i0, i1), range(j0, j1))]
        elif j1 > j0:
            a = heard[i0]["s"] if i1 > i0 else (heard[i0 - 1]["e"] if i0 else heard[0]["s"])
            z = heard[i1 - 1]["e"] if i1 > i0 else (heard[i0]["s"] if i0 < len(heard) else a + 0.2 * (j1 - j0))
            step = max(0.05, (z - a) / (j1 - j0))
            out += [{"w": want[j], "s": a + step * (j - j0), "e": a + step * (j - j0 + 1)} for j in range(j0, j1)]
    return out


def _pause(voice: np.ndarray, near: float, reach: float = 1.6) -> float:
    """The middle of the real pause nearest to `near`: word times drift (a long number, a line said twice), and a cut must never land in a word."""
    hop = int(0.02 * SR)
    a = max(0, int((near - reach) * SR))
    x = np.abs(voice[a: int((near + reach) * SR)])
    lev = np.array([x[i: i + hop].max() for i in range(0, max(0, len(x) - hop), hop)])
    best, i = None, 0
    while i < len(lev):
        j = i
        while j < len(lev) and lev[j] < 0.004:
            j += 1
        if (j - i) * 0.02 >= 0.24:
            mid = a / SR + (i + j) * 0.01
            if best is None or abs(mid - near) < abs(best - near):
                best = mid
        i = max(j, i + 1)
    return near if best is None else best


def _spread(text: str, d: float) -> list:
    """English captions for a voice in another language: the words share the time the person speaks, longer words longer."""
    ws = text.split()
    total, a, out = sum(len(w) + 2 for w in ws), 0.1, []
    span = max(0.3, d - 0.25)
    for w in ws:
        n = span * (len(w) + 2) / total
        out.append({"w": w, "s": round(a, 3), "e": round(a + max(0.03, n - 0.02), 3)})
        a += n
    return out


def bites(project: str, bites: list) -> str:
    """Put real news sound bites into the voiceover. bites = [{"after": <sentence number, or the last words of a sentence; 0 = before the first
    sentence>, "media": <video in media/>, "start": s, "end": s, "words": "what is said" (optional: fixes the spelling), "en": "the English meaning" (a voice in another language: these are its captions)}]. Call it after `align`
    and before the plan; call it again with the full list to change them. Returns every sentence and bite with its new time: a bite's scene uses
    exactly that time, that media and media_start, kind footage, "bite": true."""
    P = Path(project).expanduser()
    V = P / "voice"
    keep = V / "clean"
    if not (V / "sentences.json").exists():
        raise RuntimeError("no voice yet: call align first")
    now = json.loads((V / "sentences.json").read_text(encoding="utf-8"))
    if not keep.exists() or not now.get("bites"):             # a fresh align: this is the voice without bites
        keep.mkdir(exist_ok=True)
        for f in ("sentences.json", "words.json"):
            shutil.copyfile(V / f, keep / f)
    meta = json.loads((keep / "sentences.json").read_text(encoding="utf-8"))
    words = json.loads((keep / "words.json").read_text(encoding="utf-8"))
    sent, voice = meta["sentences"], _read(meta["voice"])
    level = loud(voice)
    todo = []
    for b in bites:
        after = b.get("after", 0)
        if isinstance(after, str) and not after.strip().isdigit():
            hit = [s["n"] for s in sent if _norm(s["text"]).endswith(_norm(after))]
            if len(hit) != 1:
                raise ValueError(f"bite after '{after}': {len(hit)} sentences end with these words; give the sentence number")
            after = hit[0]
        after = int(after)
        if not 0 <= after <= len(sent):
            raise ValueError(f"bite after sentence {after}: the voice has {len(sent)}")
        media = Path(str(b["media"])).expanduser()
        media = media if media.is_absolute() else P / media
        a, z = float(b["start"]), float(b["end"])
        if not 0.8 <= z - a <= 20:
            raise ValueError(f"bite after {after}: {z - a:.1f}s; a sound bite is 1 to 20 s")
        cut = 0.0 if after == 0 else meta["duration"] if after == len(sent) else _pause(voice, (sent[after - 1]["end"] + sent[after]["start"]) / 2)
        todo.append({"after": after, "cut": cut, "media": media, "start": a, "end": z, "words": str(b.get("words", "")), "en": " ".join(str(b.get("en", "")).split())})
    todo.sort(key=lambda b: b["after"])
    for b in todo:                                            # the word times beside a cut: never on the wrong side of it
        if not 0 < b["after"] < len(sent):
            continue
        prev, nxt = sent[b["after"] - 1], sent[b["after"]]
        mine = [w for w in words if nxt["start"] - 0.01 <= w["s"] <= nxt["end"]]
        if nxt["start"] < b["cut"] and mine:
            a = b["cut"] + 0.2
            z = max(nxt["end"], a + 0.25 * len(mine))
            if b["after"] + 1 < len(sent):
                z = max(a + 0.12 * len(mine), min(sent[b["after"] + 1]["start"] - 0.05, max(z, a + 0.4 * len(mine))))
            for k, w in enumerate(mine):
                w["s"], w["e"] = a + (z - a) * k / len(mine), a + (z - a) * (k + 1) / len(mine)
            nxt["start"], nxt["end"] = a, z
        if prev["end"] > b["cut"]:
            for w in words:
                if prev["start"] - 0.01 <= w["s"] <= prev["end"]:
                    w["s"], w["e"] = min(w["s"], b["cut"] - 0.1), min(w["e"], b["cut"] - 0.05)
            prev["end"] = b["cut"] - 0.05
    out, new_words, new_sent, shift, last = [], [], [], 0.0, 0.0
    made = []

    def voice_part(a, z):
        x = voice[int(a * SR): int(z * SR)].copy()
        f = min(len(x) // 2, int(0.012 * SR))
        if f:
            x[:f] *= np.linspace(0, 1, f)
            x[-f:] *= np.linspace(1, 0, f)
        out.append(x)
        new_words.extend({**w, "s": round(w["s"] + shift, 3), "e": round(w["e"] + shift, 3)} for w in words if a <= (w["s"] + w["e"]) / 2 < z)
        new_sent.extend({**s, "start": round(s["start"] + shift, 3), "end": round(s["end"] + shift, 3)} for s in sent if a <= (s["start"] + s["end"]) / 2 < z)
    for n, b in enumerate(todo):
        voice_part(last, b["cut"])
        d = b["end"] - b["start"]
        x = _read(b["media"], b["start"], d, af="highpass=f=90,lowpass=f=11000,afftdn=nr=8:nf=-32,acompressor=threshold=-22dB:ratio=2.5:attack=8:release=160")
        x = x * 10 ** ((level - loud(x)) / 20)
        peak = np.abs(x).max()
        x = x if peak < 0.9 else x * 0.9 / peak
        f = int(0.05 * SR)
        x[:f] *= np.linspace(0, 1, f)
        x[-f:] *= np.linspace(1, 0, f)
        x = x[: int(d * SR)]
        x = np.pad(x, (0, int(d * SR) - len(x)))
        wav = _write(keep / f"bite_{n}.wav", x)
        at = sum(len(o) for o in out) / SR + (AIR if b["cut"] > 0 else 0.0)
        heard = _spread(b["en"], d) if b["en"] else _heard(wav)
        if b["words"] and not b["en"]:
            heard = _reword(heard, b["words"])
        new_words.extend({"w": w["w"], "s": round(at + w["s"], 3), "e": round(at + min(w["e"], d), 3), "bite": True} for w in heard)
        text = " ".join(w["w"] for w in heard)
        made.append({"at": round(at, 3), "end": round(at + d, 3), "media": str(b["media"]), "media_start": b["start"], "after": b["after"], "text": text, **({"translated": True} if b["en"] else {})})
        new_sent.append({"n": f"bite {n + 1}", "start": round(at, 3), "end": round(at + d, 3), "text": text, "bite": True})
        if b["cut"] > 0:
            out.append(np.zeros(int(AIR * SR)))
        out += [x, np.zeros(int(AIR * SR))]
        shift = sum(len(o) for o in out) / SR - b["cut"]
        last = b["cut"]
    voice_part(last, meta["duration"] + 1)
    whole = np.concatenate(out)
    dst = _write(V / "voice_bites.wav", whole)
    total = len(whole) / SR
    new_words.sort(key=lambda w: w["s"])
    new_sent.sort(key=lambda s: s["start"])
    (V / "words.json").write_text(json.dumps(new_words, ensure_ascii=False), encoding="utf-8")
    (V / "sentences.json").write_text(json.dumps({"voice": str(dst), "duration": total, "sentences": new_sent, "bites": made}, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = [f"voice with {len(made)} sound bites: {dst}  {total:.2f}s (the clean voice is kept)"]
    by_at = {b["at"]: b for b in made}
    for s in new_sent:
        b = by_at.get(s["start"]) if s.get("bite") else None
        lines.append(f"{s['n']:>7}  {s['start']:7.2f}-{s['end']:7.2f}  {s['text']}" + (f"   <- {Path(b['media']).name} media_start {b['media_start']}" if b else ""))
    return "\n".join(lines)


# ---- the score ----------------------------------------------------------------------------------------------------------------------------
def cues(plan: dict, prof: dict) -> list:
    """[{"at", "track", "from", "db", "beat"}]: plan.json "music" when the director wrote one, else a new track at every chapter."""
    own = plan.get("music")
    if isinstance(own, list) and own:
        return sorted(({"from": 0.0, "db": 0.0, "beat": True, **c} for c in own), key=lambda c: float(c["at"]))
    order = prof["score"]["tracks"]
    turns = [0.0] + [float(s["start"]) for s in plan.get("scenes", []) if str(s.get("tpl") or s.get("type") or "") in ("chapter", "title")]
    picked = []
    for t in turns:
        if not picked or t - picked[-1] >= 25:
            picked.append(t)
    return [{"at": t, "from": 8.0 + 11.0 * i, "db": 0.0, "beat": i % 3 != 2, "track": order[i % len(order)]} for i, t in enumerate(picked)]


def _beat(n: int, bpm: float = 46.0) -> np.ndarray:
    """A slow, soft double heartbeat around 45 Hz: felt more than heard."""
    x = np.zeros(n)
    t = np.arange(int(0.5 * SR)) / SR
    hit = np.sin(2 * np.pi * (43 * t + 7 * (1 - np.exp(-t * 16)) / 16 * 4)) * np.exp(-t * 8.5) * np.minimum(1, t / 0.006)
    step = int(60 / bpm * SR)
    for s in range(0, n, step):
        for off, g in ((0, 1.0), (int(0.27 * SR), 0.62)):
            a = s + off
            if a < n:
                x[a: a + len(hit)] += hit[: n - a] * g
    return x


def build(P: Path, end: float, prof: dict, plan: dict) -> Path:
    """clips/.score.wav: the whole film's music, `end` seconds, ready to go under the voice."""
    n = int((end + 0.5) * SR)
    mix, xf = np.zeros((n, 2)), 2.6
    C = cues(plan, prof)
    for i, c in enumerate(C):
        a = max(0.0, float(c["at"]) - (xf / 2 if i else 0))
        z = min(end + 0.5, float(C[i + 1]["at"]) + xf / 2) if i + 1 < len(C) else end + 0.5
        f = Path(str(c["track"])).expanduser()
        f = f if f.is_absolute() else MUSIC / (f.name if f.suffix else f.name + ".opus")
        want = z - a
        x = _read(f, float(c["from"]), want, ch=2, af="highpass=f=28,bass=g=5:f=85:w=0.7,equalizer=f=2600:t=q:w=1.1:g=-4,"
                                                      "acompressor=threshold=-24dB:ratio=3:attack=250:release=1200")
        while len(x) < want * SR - SR:                                  # the track ended: go round again with a soft join
            more = _read(f, 4.0, want, ch=2, af="highpass=f=28,bass=g=5:f=85:w=0.7,equalizer=f=2600:t=q:w=1.1:g=-4,acompressor=threshold=-24dB:ratio=3:attack=250:release=1200")
            k = min(len(x), len(more), 2 * SR)
            r = np.linspace(0, 1, k)[:, None]
            x = np.concatenate([x[:-k], x[-k:] * np.sqrt(1 - r) + more[:k] * np.sqrt(r), more[k:]])
        x = x[: int(want * SR)]
        x = x * 10 ** ((-22.0 + float(c["db"]) - loud(x)) / 20)
        mid, side = x.mean(1), (x[:, 0] - x[:, 1]) / 2                  # a wider picture: the narrator owns the middle
        side = side if side.std() > 0.05 * mid.std() else np.roll(mid, int(0.017 * SR))
        side = side * 0.5 * mid.std() / max(1e-6, side.std())           # every track equally wide: some are nearly all side and swam around the voice
        x = np.stack([mid * 0.86 + side, mid * 0.86 - side], 1)
        if c.get("beat"):
            b = _beat(len(x)) * 10 ** (float(prof["score"].get("beat_db", -21)) / 20)
            x += b[:, None]
        k = min(len(x) // 2, int(xf * SR))
        r = np.linspace(0, 1, k)[:, None]
        if i:
            x[:k] *= np.sqrt(r)
        x[-k:] *= np.sqrt(1 - r)
        s = int(a * SR)
        x = x[: max(0, n - s)]
        mix[s: s + len(x)] += x
    env = np.ones(n)
    for h in hush_times(plan):                                          # the music stops for a breath, then the hit lands
        a, b, up = int((h - 0.85) * SR), int((h - 0.05) * SR), int(0.12 * SR)
        d = int(0.3 * SR)
        if a > SR and b + up < n:
            env[a: a + d] = np.minimum(env[a: a + d], np.linspace(1, 0.05, d))
            env[a + d: b] = 0.05
            env[b: b + up] = np.linspace(0.05, 1, up)
    peak = np.abs(mix).max()
    if peak > 0.95:
        mix *= 0.95 / peak
    return _write(P / "clips" / ".score.wav", mix * env[:, None])


def hush_times(plan: dict) -> list:
    """The seconds the score drops out before: plan "hush", else the title card."""
    if isinstance(plan.get("hush"), list):
        return [float(x) for x in plan["hush"]]
    return [float(s["start"]) for s in plan.get("scenes", []) if str(s.get("tpl") or s.get("type") or "") == "title"]


def credit(plan: dict, prof: dict) -> str:
    """The credit lines the music licence asks for (Kevin MacLeod, CC BY 4.0): they belong in the video description."""
    import sys
    sys.path.insert(0, str(REPO))
    try:
        from starmap.music import TRACKS
    except Exception:  # noqa: BLE001
        TRACKS = {}
    seen = dict.fromkeys(Path(str(c["track"])).stem for c in cues(plan, prof))
    return "\n".join(f'Music: "{TRACKS[t][0]}" by Kevin MacLeod (incompetech.com), licensed under CC BY 4.0 (creativecommons.org/licenses/by/4.0/)' for t in seen if t in TRACKS)
