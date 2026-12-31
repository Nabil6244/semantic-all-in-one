"""Sound for the kitchen video: one sound per action, almost silent between lines, silence right after the big catch. -> mix.wav"""
import json, sys, wave
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from kids_audio import mixer
O = ROOT / "out/whatif_story/kitchen"; F = O / "sfx"; F.mkdir(exist_ok=True); SR = 48000; R = np.random.default_rng(7)
d = json.loads((O / "lines.json").read_text()); T = d["seconds"]; S = {n: a for n, a, b in json.loads((O / "shots.json").read_text())}
tt = lambda s: np.arange(int(s * SR)) / SR
def low(x, k):                                                    # soft low-pass: k samples wide, twice
    w = np.hanning(k + 2)[1:-1]; w /= w.sum(); return np.convolve(np.convolve(x, w, "same"), w, "same")
def save(n, x, pk=0.7):
    x = x / (np.abs(x).max() + 1e-9) * pk; x[-240:] *= np.linspace(1, 0, 240); w = wave.open(str(F / f"{n}.wav"), "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.stack([x, x], 1) * 32767).astype("<i2").tobytes()); w.close(); return str(F / f"{n}.wav")
t = tt(0.12); step = save("step", np.sin(6.283 * (95 - 200 * t) * t) * np.exp(-t * 45) + 0.35 * low(R.normal(size=len(t)), 30) * np.exp(-t * 70))
t = tt(0.06); tap = save("tap", np.sin(6.283 * 320 * t) * np.exp(-t * 90) + 0.3 * low(R.normal(size=len(t)), 9) * np.exp(-t * 140))
t = tt(0.05); tick = save("tick", (np.sin(6.283 * 2100 * t) + 0.6 * np.sin(6.283 * 3350 * t)) * np.exp(-t * 130))
def air(sec, k0, k1): t = tt(sec); n = R.normal(size=len(t)); a, b = low(n, k0), low(n, k1); q = t / sec; e = np.sin(np.pi * q ** 0.8) ** 2; return ((a / a.std()) * (1 - q) + (b / b.std()) * q) * e
swish = save("swish", air(0.34, 22, 9)); heavy = save("heavy", air(0.62, 90, 34)); spin = save("spin", air(0.66, 16, 12) * (0.55 + 0.45 * np.sin(6.283 * 11 * tt(0.66))))
t = tt(0.2); slap = save("slap", low(R.normal(size=len(t)), 7) * np.exp(-t * 48) * 1.4 + np.sin(6.283 * 170 * t) * np.exp(-t * 34))
t = tt(1.5); ring = save("ring", sum(a * np.sin(6.283 * f * t + i) * np.exp(-t * k) for i, (f, a, k) in enumerate([(412, 1, 3.6), (1093, .7, 5), (1870, .45, 7), (2960, .3, 10), (4300, .16, 15)])))
t = tt(0.7); boom = save("boom", np.sin(6.283 * (46 * t + 5.5 * (1 - np.exp(-t * 16)))) * np.exp(-t * 6.5) + 0.5 * low(R.normal(size=len(t)), 40) * np.exp(-t * 26), 0.95)
t = tt(0.55); slide = save("slide", low(R.normal(size=len(t)), 5) * np.sin(np.pi * t / 0.55) ** 1.3 * (0.6 + 0.4 * np.sin(6.283 * 19 * t)))
t = tt(0.4); china = save("china", sum(a * np.sin(6.283 * f * t) * np.exp(-t * k) for f, a, k in [(2380, 1, 15), (3710, .6, 20), (5240, .3, 28)]))
t = tt(0.16); drip = save("drip", np.sin(6.283 * (520 * t + 2600 * t * t)) * np.exp(-t * 24)); sip = save("sip", np.sin(6.283 * (1250 * t - 2700 * t * t)) * np.exp(-t * 20))
t = tt(0.09); beep = save("beep", np.sign(np.sin(6.283 * 1760 * t)) * 0.4 + np.sin(6.283 * 1760 * t)); t = tt(0.5); sad = save("sad", np.sin(6.283 * (330 * t - 170 * t * t)) * np.exp(-t * 4) * (1 + 0.4 * np.sin(6.283 * 7 * t)))
room = low(R.normal(size=int(T * SR)), 60); room = room / room.std() * 0.010; N = len(room)
for b in [0.35, 1.2, 1.38, 7.3, 13.75, 16.95, 17.1, 19.0, 19.2]:   # a bird in the garden now and then, never in the pause after the catch
    for j in range(3): q = tt(0.07); y = np.sin(6.283 * (3300 + 500 * R.random()) * q + 9 * np.sin(6.283 * 24 * q)) * np.sin(np.pi * q / 0.07) ** 2 * 0.022; i = int((b + j * 0.11) * SR); y = y[:max(0, N - i)]; room[i:i + len(y)] += y
c0, c1 = int((S["catch"] + 0.1) * SR), int((S["drop"] + 0.1) * SR); room[c0:c1] *= 0.25; rm = save("room", room, float(np.abs(room).max()))
E = [(0.1, step, -12), (0.42, step, -11), (0.76, step, -12), (S["wait"] + .1, tap, -13), (S["wait"] + .42, tap, -13), (S["never"] + .05, swish, -16), (S["throw1"] + .24, swish, -4), (S["toastfly"], spin, -8), (S["toastcatch"] + .08, slap, -1),
     (S["plate"] + .4, slide, -7), (S["plate"] + 1.0, china, -7), (S["plated"] + .15, slap, -11), (S["plated"] + .16, china, -15), (S["plan"] + .1, ring, -17), (S["throw2"], heavy, -9), (S["throw2"] + .2, heavy, 0), (S["kilos"] + .1, heavy, -9), (S["kilos"] + .13, china, -14), (S["kilos"] + .7, heavy, -8),
     (S["nolook"] + .42, swish, -9), (S["catch"] - .12, heavy, -4), (S["catch"] + .07, boom, 3), (S["catch"] + .07, slap, 0), (S["catch"] + .08, ring, -4), (S["drop"] + .22, drip, -8), (S["drop"] + .82, sip, -9), (S["check"] + .22, swish, -12),
     (S["watch"] + .05, tick, -8), (S["watch"] + .18, tick, -8), (S["watch"] + .3, beep, -12), (S["watch"] + .42, beep, -12), (S["smile"] + .03, china, -14), (S["end"] + .2, sad, -8), (S["end"] + .3, ring, -19)]
print(mixer.mix({"voice": str(O / "voice.wav"), "out": str(O / "mix_dry.wav"), "duration": T, "sfx": [{"t": max(0, a), "name": "", "file": f, "gain_db": g} for a, f, g in E], "voice_lufs": -14, "voice_gain_db": 0, "target_lufs": -14}))
print("sounds", len(E))
