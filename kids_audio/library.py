"""The preschool audio library: one musical identity, a few seamless beds and reusable sound effects.

Everything is synthesised deterministically from this file, written once to kids_audio/library/ (git-ignored) and
rebuilt only when this file or synth.py changes. Lessons pick beds and effects by name; nothing is random per lesson.
"""
import hashlib
import json
import os
import subprocess

import numpy as np

from . import synth as S
from .synth import SR, hz

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "library")
BED_LUFS = -20.0          # beds are stored at this loudness; the mixer sets the final level
SFX_PEAK_DB = -3.0

# ---- musical identity: C major, a bright I-V-vi-IV world, one signature motif every bed quotes
CHORDS = {"C": ["C4", "E4", "G4", "C5"], "G": ["B3", "D4", "G4", "B4"], "Am": ["C4", "E4", "A4", "C5"], "F": ["C4", "F4", "A4", "C5"],
          "Dm": ["D4", "F4", "A4", "D5"], "Em": ["B3", "E4", "G4", "B4"]}
ROOT = {"C": "C3", "G": "G2", "Am": "A2", "F": "F2", "Dm": "D3", "Em": "E3"}
MOTIF = [("E5", 0, 0.5), ("G5", 0.5, 0.5), ("A5", 1, 0.5), ("G5", 1.5, 1.5)]            # (note, beat, length): the "hello" motif
ANSWER = [("E5", 0, 0.5), ("D5", 0.5, 0.5), ("C5", 1, 0.5), ("D5", 1.5, 1.5)]


def _bed(name, bpm, prog, *, uke=True, drums=True, glock_arp=False, melody=True, bars=8):
    beat = 60 / bpm; L = S.Loop(bars * 4 * beat)
    for bar in range(bars):
        ch = prog[bar % len(prog)]; t0 = bar * 4 * beat
        L.add(S.bass(hz(ROOT[ch]), 0.55, dur=beat * 1.8), t0, pan=0)
        L.add(S.bass(hz(ROOT[ch]), 0.4, dur=beat * 1.6), t0 + 2 * beat, pan=0)
        if uke:                                                                  # down on 1, 2&, 3, 4: a happy strum
            for k, b in enumerate((0, 1.5, 2, 3)):
                for s, nt in enumerate(CHORDS[ch]):
                    L.add(S.pluck(hz(nt), 0.22 if k else 0.3, dur=beat * 1.5, bright=0.55, seed=bar * 17 + k), t0 + b * beat + s * 0.012, pan=-0.35)
        if glock_arp:
            for k in range(8):
                nt = CHORDS[ch][k % 4]; L.add(S.glock(hz(nt[:-1] + str(int(nt[-1]) + 1)), 0.12), t0 + k * beat / 2, pan=0.4)
        if drums:
            for b in (0, 2):
                L.add(S.kick(0.5), t0 + b * beat)
            for b in (1, 3):
                L.add(S.snap(0.25, seed=bar), t0 + b * beat, pan=0.1)
            for k in range(8):
                L.add(S.shaker(0.12 if k % 2 else 0.07, seed=bar * 8 + k), t0 + k * beat / 2, pan=0.45)
        if melody and bar % 2 == 0:                                              # the motif on odd phrases, its answer on even ones
            for nt, b, ln in (MOTIF if bar % 4 == 0 else ANSWER):
                L.add(S.marimba(hz(nt), 0.42, dur=max(0.6, ln * beat * 1.4)), t0 + b * beat, pan=0.25)
    L.reverb(0.16)
    return L.buf


def _lullaby(bpm=72, bars=8):
    """A soft music-box lullaby for the closing recap / bedtime: glockenspiel melody over warm low plucks, no drums."""
    beat = 60 / bpm; L = S.Loop(bars * 3 * beat)                                 # 3/4 time, a cradle sway
    prog = ["C", "Am", "F", "G", "C", "F", "G", "C"]
    tune = [("E5", "G5", "E5"), ("C5", "E5", "A5"), ("A5", "G5", "F5"), ("D5", "G5", "B4"),
            ("E5", "G5", "C6"), ("A5", "F5", "C5"), ("D5", "B4", "G4"), ("C5", "E5", "C5")]
    for bar in range(bars):
        ch = prog[bar]; t0 = bar * 3 * beat
        L.add(S.bass(hz(ROOT[ch]), 0.3, dur=beat * 2.6), t0, pan=0)
        for k in (1, 2):
            for s, nt in enumerate(CHORDS[ch][:3]):
                L.add(S.pluck(hz(nt), 0.1, dur=beat * 1.4, bright=0.3, seed=bar * 5 + k), t0 + k * beat + s * 0.02, pan=-0.3)
        for k, nt in enumerate(tune[bar]):
            L.add(S.glock(hz(nt), 0.3, dur=beat * 2.2), t0 + k * beat, pan=0.3)
    L.reverb(0.3, seconds=1.4)
    return L.buf


BPM = {"playroom": 104, "calm": 84, "sunny": 112, "lullaby": 72}
BEDS = {
    "playroom": lambda: _bed("playroom", 104, ["C", "G", "Am", "F"]),
    "calm": lambda: _bed("calm", 84, ["C", "Am", "F", "G"], uke=False, drums=False, glock_arp=True),
    "sunny": lambda: _bed("sunny", 112, ["C", "F", "G", "C", "Am", "F", "G", "C"]),
    "lullaby": _lullaby,
}


def _sfx():
    out = {}
    b = S.one_shot(0.25); n = int(0.09 * SR); t = np.arange(n) / SR                   # pop: a quick bubble
    f = 300 + 700 * np.exp(-t / 0.02); S.place(b, np.sin(2 * np.pi * np.cumsum(f) / SR) * S._env(n, 0.001, 0.03), 0)
    out["pop"] = b
    b = S.one_shot(1.4)                                                                # sparkle: tiny glockenspiel run upward
    for k, nt in enumerate(["C6", "E6", "G6", "C7", "E7"]):
        S.place(b, S.glock(hz(nt), 0.35, dur=1.0), k * 0.035, pan=-0.3 + k * 0.15)
    out["sparkle"] = S.reverb_tail(b, 0.3)
    b = S.one_shot(1.8)                                                                # chime: "your turn"
    S.place(b, S.glock(hz("E6"), 0.6), 0); S.place(b, S.glock(hz("G6"), 0.6), 0.16)
    out["chime"] = S.reverb_tail(b, 0.25)
    scale = ["C6", "D6", "E6", "G6", "A6", "C7", "D7", "E7", "G7", "A7"]            # ding_1..ding_10 climb the pentatonic scale
    for i, nt in enumerate(scale, 1):
        b = S.one_shot(1.3); S.place(b, S.glock(hz(nt), 0.7, dur=1.2), 0); S.place(b, S.marimba(hz(nt[:-1] + "5"), 0.3), 0)
        out[f"ding_{i}"] = S.reverb_tail(b, 0.2)
    b = S.one_shot(2.2)                                                                # success: arpeggio + strum
    for k, nt in enumerate(["C5", "E5", "G5", "C6"]):
        S.place(b, S.marimba(hz(nt), 0.6), k * 0.09); S.place(b, S.glock(hz(nt[:-1] + str(int(nt[-1]) + 1)), 0.3), k * 0.09 + 0.01, pan=0.3)
    for s, nt in enumerate(CHORDS["C"]):
        S.place(b, S.pluck(hz(nt), 0.35, dur=1.6, seed=s), 0.36 + s * 0.015, pan=-0.3)
    out["success"] = S.reverb_tail(b, 0.25)
    b = S.one_shot(1.9); hits = np.cumsum(np.linspace(0.07, 0.03, 30))                 # drumroll: speeding soft snare + a cymbal tap
    for k, at in enumerate(hits[hits < 1.25]):
        S.place(b, S.snap(0.15 + 0.4 * at, seed=k), at)
    S.place(b, S.shaker(0.9, seed=99) * 1.0, 1.3); S.place(b, S.kick(0.6), 1.3)
    out["drumroll"] = S.reverb_tail(b, 0.2)
    b = S.one_shot(0.6); n = int(0.42 * SR); t = np.arange(n) / SR                  # boing: a spring - pitch dips, wobbles back
    f = 170 + 90 * np.exp(-t / 0.12) * np.cos(2 * np.pi * 14 * t) + 60 * (1 - np.exp(-t / 0.05))
    S.place(b, np.sin(2 * np.pi * np.cumsum(f) / SR) * S._env(n, 0.002, 0.16), 0)
    out["boing"] = b
    b = S.one_shot(0.5); n = int(0.12 * SR); r = np.random.default_rng(5)             # burst: a balloon popping
    S.place(b, r.standard_normal(n) * S._env(n, 0.0005, 0.025), 0)
    S.place(b, S.glock(hz("G6"), 0.25, dur=0.4), 0.03)
    out["burst"] = b
    b = S.one_shot(0.9); n = int(0.62 * SR); t = np.arange(n) / SR                    # horn: a friendly two-note truck honk
    env = S._env(n, 0.01, 0.5) * (t < 0.55)
    tone = sum(np.sign(np.sin(2 * np.pi * f * t)) * 0.22 + np.sin(2 * np.pi * f * t) * 0.5 for f in (311.1, 392.0))
    S.place(b, tone * env * 0.5, 0)
    out["horn"] = S.reverb_tail(b, 0.15)
    b = S.one_shot(1.9); n = int(1.6 * SR); t = np.arange(n) / SR                     # siren: a soft toy nee-naw, two times
    f = np.where((t % 0.8) < 0.4, 660.0, 880.0)
    ph = 2 * np.pi * np.cumsum(f) / SR
    S.place(b, (np.sin(ph) * 0.6 + np.sin(2 * ph) * 0.15) * S._env(n, 0.02, 0.2) * 0.45, 0)
    out["siren"] = S.reverb_tail(b, 0.15)
    b = S.one_shot(0.6)                                                                # thud: a heavy wheel landing
    S.place(b, S.kick(1.0), 0); S.place(b, S.kick(0.6), 0.012)
    n = int(0.16 * SR); S.place(b, np.random.default_rng(21).standard_normal(n) * S._env(n, 0.001, 0.05) * 0.25, 0)
    out["thud"] = b
    b = S.one_shot(0.9)                                                                # clank: a toy car hitting the road
    for k, f in enumerate((523.3, 740.0, 1046.5)):
        S.place(b, S._modal(f, 0.6, [(1, 1.0, 0.25), (2.76, 0.5, 0.12), (5.4, 0.25, 0.06)], vel=0.5), k * 0.03, pan=-0.2 + k * 0.2)
    S.place(b, S.kick(0.7), 0)
    out["clank"] = S.reverb_tail(b, 0.15)
    b = S.one_shot(0.7); n = int(0.5 * SR); t = np.arange(n) / SR                    # whoosh: filtered air sweeping up
    x = np.random.default_rng(9).standard_normal(n)
    k = np.clip((200 + 3500 * (t / 0.5) ** 2) / SR * 2 * np.pi, 0, 1)
    y = np.zeros(n)
    for i in range(1, n):
        y[i] = y[i - 1] + k[i] * (x[i] - y[i - 1])
    S.place(b, y * np.sin(np.pi * t / 0.5) ** 2, 0)
    out["whoosh"] = b
    b = S.one_shot(0.4); n = int(0.28 * SR); t = np.arange(n) / SR                    # chuff: one toy-train steam puff
    x = np.random.default_rng(11).standard_normal(n)
    y = np.zeros(n); k = 2 * np.pi * 900 / SR
    for i in range(1, n):                                                              # soft low-passed hiss
        y[i] = y[i - 1] + k * (x[i] - y[i - 1])
    S.place(b, y * S._env(n, 0.01, 0.16), 0)
    out["chuff"] = b
    b = S.one_shot(1.3); n = int(1.0 * SR); t = np.arange(n) / SR                     # whistle: a cheerful two-note toot-toot
    for at, f0 in ((0.0, 880.0), (0.48, 1047.0)):
        m = int(0.42 * SR); tt = np.arange(m) / SR
        f = f0 * (1 + 0.006 * np.sin(2 * np.pi * 6 * tt))
        ph = 2 * np.pi * np.cumsum(f) / SR
        tone = np.sin(ph) + 0.35 * np.sin(2 * ph) + 0.12 * np.sin(3 * ph)
        tone += 0.05 * np.random.default_rng(int(f0)).standard_normal(m)                 # a little breath
        S.place(b, tone * S._env(m, 0.03, 0.1), at)
    out["whistle"] = S.reverb_tail(b, 0.2)
    out.update(_home_sfx())
    return out


def _lowpass(x, fc):
    y = np.zeros_like(x); k = 1 - np.exp(-2 * np.pi * fc / SR)
    for i in range(1, len(x)):
        y[i] = y[i - 1] + k * (x[i] - y[i - 1])
    return y


def _bubble(f0, dur, vel):
    """One small water bubble: a sine whose pitch rises fast as it pops (the classic bubble chirp)."""
    n = int(dur * SR); t = np.arange(n) / SR
    f = f0 * (1 + 2.2 * (t / dur) ** 1.5)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * S._env(n, 0.002, dur / 3) * vel


def _home_sfx():
    """Everyday cue sounds for the kids habits episodes (2026-12-16 audit: 14 minutes had almost no SFX):
    toilet flush, apple crunch, water splash, bubbles and an applause/cheer. All synthesized here, no samples."""
    out = {}
    r = np.random.default_rng(31)
    b = S.one_shot(2.8); n = int(2.5 * SR); t = np.arange(n) / SR                     # flush: a rushing swirl that drains away
    x = _lowpass(r.standard_normal(n), 1400) * 0.9 + _lowpass(r.standard_normal(n), 300) * 2.2
    swirl = 1 + 0.35 * np.sin(2 * np.pi * (3 + 2 * t) * t)
    env = np.clip(t / 0.08, 0, 1) * np.where(t < 1.4, 1.0, np.exp(-(t - 1.4) / 0.4))
    S.place(b, x * swirl * env, 0, pan=-0.1)
    for k, at in enumerate(np.linspace(1.3, 2.3, 7)):                                   # the gurgle as it empties
        S.place(b, _bubble(160 + 40 * (k % 3), 0.12, 0.5), float(at), pan=0.2 * ((-1) ** k))
    out["flush"] = S.reverb_tail(b, 0.25)
    b = S.one_shot(0.7)                                                                # crunch: a crisp apple bite
    for k, at in enumerate((0.0, 0.035, 0.07, 0.11, 0.16, 0.24)):
        m = int(0.05 * SR)
        S.place(b, S._noise_band(m, 1800, 9000, 40 + k) * S._env(m, 0.0005, 0.012) * (1.0 - 0.1 * k), at)
    m = int(0.3 * SR); S.place(b, _lowpass(r.standard_normal(m), 900) * S._env(m, 0.002, 0.06) * 1.5, 0.0)
    out["crunch"] = b
    b = S.one_shot(1.6); n = int(1.2 * SR); t = np.arange(n) / SR                     # splash: water poured / splashed in a sink
    x = S._noise_band(n, 500, 7000, 52); x /= np.abs(x).max() + 1e-9
    S.place(b, x * np.clip(t / 0.02, 0, 1) * np.exp(-t / 0.35) * 0.8, 0)
    for k in range(10):
        S.place(b, _bubble(float(r.uniform(500, 1300)), float(r.uniform(0.05, 0.11)), 0.35), float(r.uniform(0.05, 1.0)),
                pan=float(r.uniform(-0.5, 0.5)))
    out["splash"] = S.reverb_tail(b, 0.2)
    b = S.one_shot(1.5)                                                                # bubbles: soapy pops for hand washing
    for k in range(16):
        S.place(b, _bubble(float(r.uniform(700, 1800)), float(r.uniform(0.04, 0.09)), float(r.uniform(0.3, 0.6))),
                float(r.uniform(0.0, 1.3)), pan=float(r.uniform(-0.6, 0.6)))
    out["bubbles"] = S.reverb_tail(b, 0.15)
    b = S.one_shot(3.0); n = int(2.8 * SR); t = np.arange(n) / SR                     # applause: a small crowd of claps + a cheer
    for k in range(220):
        at = float(r.uniform(0.0, 2.3)) * (1 if r.random() < 0.8 else 0.6)
        S.place(b, S.snap(float(r.uniform(0.25, 0.6)), seed=200 + k), at, pan=float(r.uniform(-0.8, 0.8)))
    for k, f0 in enumerate((520.0, 610.0, 700.0, 780.0)):                              # a soft "yay!" swell from the kids
        m = int(0.9 * SR); tt = np.arange(m) / SR
        f = f0 * (1 + 0.25 * np.sin(np.pi * tt / 0.9)) * (1 + 0.01 * np.sin(2 * np.pi * 5.5 * tt))
        ph = 2 * np.pi * np.cumsum(f) / SR
        v = (np.sin(ph) + 0.4 * np.sin(2 * ph) + 0.2 * np.sin(3 * ph)) * np.sin(np.pi * tt / 0.9) ** 2
        S.place(b, _lowpass(v, 2500) * 0.12, 0.1 + 0.05 * k, pan=-0.4 + 0.27 * k)
    out["applause"] = S.reverb_tail(b, 0.3)
    return out


# ---- files, loudness and the cache
def _src_hash():
    h = hashlib.sha1()
    for f in ("synth.py", "library.py"):
        h.update(open(os.path.join(HERE, f), "rb").read())
    return h.hexdigest()[:12]


def write_wav(path, x):
    x = np.ascontiguousarray(np.asarray(x, np.float32).T)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", "-c:a", "pcm_f32le", path], input=x.tobytes(), check=True, timeout=600)


def read_audio(path, channels=2):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-f", "f32le", "-ac", str(channels), "-ar", str(SR), "-"], capture_output=True, check=True, timeout=600).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, channels).T.astype(np.float64)


def lufs(x):
    """Integrated loudness (EBU R128) of a stereo array, via ffmpeg."""
    x = np.ascontiguousarray(np.asarray(x, np.float32).T)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", "-af", "ebur128", "-f", "null", "-"], input=x.tobytes(), capture_output=True, timeout=600)
    import re
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr.decode())
    return float(m[-1]) if m else -70.0


def build(force=False):
    """Make sure the library exists and is current. Returns the manifest."""
    man_path = os.path.join(LIB, "manifest.json"); h = _src_hash()
    if not force and os.path.exists(man_path):
        man = json.load(open(man_path))
        if man.get("hash") == h and all(os.path.exists(os.path.join(LIB, e["file"])) for e in list(man["beds"].values()) + list(man["sfx"].values())):
            return man
    os.makedirs(LIB, exist_ok=True); man = {"hash": h, "sr": SR, "bed_lufs": BED_LUFS, "beds": {}, "sfx": {}}
    for name, make in BEDS.items():
        x = make(); g = 10 ** ((BED_LUFS - lufs(np.concatenate([x, x], 1))) / 20); x = x * g
        f = f"bed_{name}.wav"; write_wav(os.path.join(LIB, f), x); man["beds"][name] = {"file": f, "seconds": round(x.shape[1] / SR, 4), "lufs": BED_LUFS, "bpm": BPM[name]}
    for name, x in _sfx().items():
        x = x * (10 ** (SFX_PEAK_DB / 20) / (np.abs(x).max() + 1e-9))
        f = f"sfx_{name}.wav"; write_wav(os.path.join(LIB, f), x); man["sfx"][name] = {"file": f, "seconds": round(x.shape[1] / SR, 4), "peak_db": SFX_PEAK_DB}
    json.dump(man, open(man_path, "w"), indent=1)
    return man
