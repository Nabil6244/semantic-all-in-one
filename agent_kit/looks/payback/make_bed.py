"""The payback music bed, made here from nothing (no samples, no licence): a sneaky plucked bass line, soft mallets, finger snaps.
    python3 agent_kit/looks/payback/make_bed.py     -> sound/bed.opus (about 77 s, loops)"""
import subprocess
from pathlib import Path

import numpy as np

SR, BPM = 48000, 100
beat = 60 / BPM
BARS = 32
out = np.zeros(int(SR * beat * 4 * BARS))
rng = np.random.default_rng(4)


def hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def put(at, sig, g):
    i = int(at * beat * SR)
    idx = (i + np.arange(len(sig))) % len(out)          # tails wrap round, so the loop has no seam
    np.add.at(out, idx, sig * g)


def pluck(m, d=0.42):
    t = np.arange(int(SR * d)) / SR
    s = sum(np.sin(2 * np.pi * hz(m) * k * t) * np.exp(-t * (7 + 5 * k)) / k ** 1.3 for k in range(1, 7))
    return s * np.minimum(1, t / 0.004) * np.minimum(1, (d - t) / 0.03)


def mallet(m, d=0.7):
    t = np.arange(int(SR * d)) / SR
    s = np.sin(2 * np.pi * hz(m) * t) * np.exp(-t * 6) + 0.25 * np.sin(2 * np.pi * hz(m) * 3.93 * t) * np.exp(-t * 22)
    return s * np.minimum(1, t / 0.003) * np.minimum(1, (d - t) / 0.05)


def snap():
    t = np.arange(int(SR * 0.09)) / SR
    n = np.convolve(rng.standard_normal(len(t)), [1, -0.9], "same")
    return n * np.exp(-t * 70)


CHORDS = [(38, (62, 65, 69)), (38, (62, 65, 69)), (43, (62, 67, 70)), (45, (61, 64, 69))]      # Dm Dm Gm A
RIFFS = [[0, 1.5, 2, 3.5], [0, 1, 2.5, 3], [0, 1.67, 2, 3], [0, 0.67, 2, 2.67]]
for b in range(BARS):
    root, ch = CHORDS[b % 4]
    walk = [root, root + 7, root + 12, root + 7]
    for i, p in enumerate(RIFFS[(b // 2) % 4]):
        put(b * 4 + p, pluck(walk[i]), 0.5)
    if b % 8 >= 2:
        for i, p in enumerate([0.5, 1.5, 2.67] if b % 2 else [1, 3.33]):
            put(b * 4 + p, mallet(ch[(i + b) % 3] + (12 if b % 8 > 5 else 0)), 0.20)
    for p in (1, 3):
        put(b * 4 + p, snap(), 0.07 if b % 8 else 0.0)
out *= 0.5 / np.abs(out).max()
f = Path(__file__).resolve().parent / "sound" / "bed.opus"
subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-af", "lowpass=f=5200,loudnorm=I=-18:TP=-2",
                "-ar", "48000", "-c:a", "libopus", "-b:a", "96k", str(f)], input=out.astype("<f4").tobytes(), check=True)
print(f, round(len(out) / SR, 1), "s")
