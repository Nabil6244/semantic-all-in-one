"""Make geo_brief's music bed once: a quiet, tense news-analysis underscore (dark pads in D minor, a low pulsing bass, a soft
ticking clock, a sparse piano motif, a deep swell every 16 bars). Plain synthesis, so no download and no licence. It
changes every 8 bars, sits under a voice at about -20 dB and loops cleanly (join loops it for long videos).

    python3 agent_kit/looks/geo_brief/make_bed.py            -> agent_kit/looks/geo_brief/sound/bed.opus
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

_spec = importlib.util.spec_from_file_location("cl_bed", Path(__file__).resolve().parent.parent / "city_lens" / "make_bed.py")
cl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cl)            # reuse city_lens's pad / piano / filter voices
SR, lp, pad_note, keys_note, pluck, hz = cl.SR, cl.lp, cl.pad_note, cl.keys_note, cl.pluck, cl.hz

BPM = 84
BEAT = 60 / BPM
BAR = 4 * BEAT
# D minor, unresolved: Dm(add9) - Bbmaj7 - Gm7 - A7sus, two bars each
CHORDS = [[50, 57, 62, 65, 64], [46, 53, 57, 62, 65], [43, 50, 53, 58, 62], [45, 52, 55, 62, 64]]
ROOTS = [38, 34, 43, 33]
SECTIONS = ["pad", "pad+tick", "pad+tick+pulse", "full", "pad+tick+pulse", "full", "pad+tick", "pad"]   # 8 bars each
MOTIF = [(0, 4), (1.5, 3), (3, 2)]       # a falling three-note figure, once every two bars


def main(out: Path) -> Path:
    rng = np.random.default_rng(11)
    bars = 8 * len(SECTIONS)
    n = int(bars * BAR * SR) + SR * 4
    pad, keys, bass, tick, swell = (np.zeros(n) for _ in range(5))
    for b in range(bars):
        sec, ci, t0 = SECTIONS[b // 8], (b // 2) % 4, int(b * BAR * SR)
        if b % 2 == 0:
            for m in CHORDS[ci][:4]:
                x = pad_note(hz(m), 2 * BAR + 1.4, rng)
                pad[t0:t0 + len(x)] += x
        if "pulse" in sec or sec == "full":            # low bass 8ths, the second of each pair softer
            for e in range(8):
                x = pluck(hz(ROOTS[ci]), BEAT * 0.5) * (0.9 if e % 2 == 0 else 0.5)
                s = t0 + int(e * BEAT / 2 * SR)
                bass[s:s + len(x)] += x[: max(0, n - s)]
        else:
            tb = np.arange(int(BAR * SR)) / SR
            bx = np.sin(2 * np.pi * hz(ROOTS[ci]) * tb) * np.minimum(1, tb / 0.4) * np.minimum(1, (BAR - tb) / 0.4)
            bass[t0:t0 + len(bx)] += bx * 0.6
        if "tick" in sec or sec == "full":              # a soft clock: short high noise ticks on every 8th
            for e in range(8):
                ln = int(0.03 * SR)
                nz = rng.standard_normal(ln) * np.exp(-np.arange(ln) / SR * 160) * (1.0 if e % 2 == 0 else 0.5)
                s = t0 + int(e * BEAT / 2 * SR)
                tick[s:s + ln] += nz
        if sec == "full" and b % 2 == 0:               # the piano motif, an octave up
            for beat, ni in MOTIF:
                x = keys_note(hz(CHORDS[ci][ni] + 12), 3.0) * 0.7
                s = t0 + int(beat * BEAT * SR)
                keys[s:s + len(x)] += x[: max(0, n - s)]
        if b % 16 == 15:                               # a deep swell into the next section
            tw = np.arange(int(BAR * SR)) / SR
            w = np.sin(2 * np.pi * 36 * tw) * (tw / BAR) ** 2
            swell[t0:t0 + len(w)] += w
    pad, keys, bass = lp(pad, 1100), lp(keys, 3000, 1), lp(bass, 600)
    tick = lp(tick - lp(tick, 4000, 1), 11000, 1)
    mixL = 0.24 * pad + 0.12 * keys + 0.24 * bass + 0.010 * tick + 0.10 * swell
    d = int(0.013 * SR)
    mixR = 0.24 * pad + 0.12 * np.roll(keys, d) + 0.24 * bass + 0.010 * np.roll(tick, int(BEAT * 0.25 * SR)) + 0.10 * swell
    st = np.stack([mixL, mixR], 1)
    st /= np.abs(st).max() * 1.12
    with tempfile.TemporaryDirectory() as td:
        w = Path(td) / "bed.wav"
        with wave.open(str(w), "wb") as f:
            f.setnchannels(2)
            f.setsampwidth(2)
            f.setframerate(SR)
            f.writeframes((st * 32767).astype(np.int16).tobytes())
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(w), "-af",
                        "aecho=0.8:0.5:120|260:0.25|0.14,highpass=f=35,loudnorm=I=-20:TP=-2:LRA=8,"
                        f"atrim=0:{bars * BAR:.2f}", "-c:a", "libopus", "-b:a", "160k", str(out)], check=True)
    return out


if __name__ == "__main__":
    print(main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "sound" / "bed.opus"))
