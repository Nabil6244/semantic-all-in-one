"""Voice for the kitchen video: one clip per line, set down with real pauses. -> out/whatif_story/kitchen/{voice.wav,lines.json}"""
import json, sys
from pathlib import Path
import wave
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from kids_audio import library as L
from stickman import voice as V
N, G = "en-US-AndrewNeural", "en-GB-ThomasNeural"
LINES = [("breakfast", N, 0.15, "Every morning, Grandpa makes you breakfast."), ("never", N, 0.12, "But he never hands it to you."), ("throws", N, 0.4, "He throws it."),
         ("toast", N, 0.45, "First, the toast."), ("plate", N, 0.7, "Then, the plate."), ("teapot", N, 0.7, "Then... the teapot."), ("kilos", N, 0.35, "Eleven kilos of iron."),
         ("look", N, 0.3, "You don't even look up."), ("drop", N, 1.0, "Not one drop spilled."), ("watch", N, 0.3, "Grandpa checks his watch."), ("time", G, 0.3, "Zero point four seconds."),
         ("slow", G, 0.7, "You're getting slow.")]
O = ROOT / "out" / "whatif_story" / "kitchen"; SR = 48000; t = 0.0; parts, out = [], []
for k, who, gap, text in LINES:
    v = V.edge(text, voice=who, speed=1.12 if who == N else 1.0); a = L.read_audio(v["path"]); a = a.mean(0) if a.ndim == 2 else a
    r = np.abs(a) > 0.012; i, j = np.argmax(r), len(a) - np.argmax(r[::-1]); i = max(0, i - 700); j = min(len(a), j + 2400); a = a[i:j]; a = a / (np.sqrt((a ** 2).mean()) + 1e-9) * 0.09
    f = 300; a[:f] *= np.linspace(0, 1, f); a[-f * 4:] *= np.linspace(1, 0, f * 4)
    t += gap; off = i / SR; out.append({"id": k, "start": round(t, 3), "end": round(t + len(a) / SR, 3), "text": text, "words": [[w["word"], round(float(t + w["start"] - off), 3), round(float(t + w["end"] - off), 3)] for w in v["words"]]})
    parts.append((t, a)); t += len(a) / SR
T = round((t + 1.6) * 30) / 30; m = np.zeros(int(T * SR) + 1)
for s, a in parts: q = int(s * SR); m[q:q + len(a)] += a
w = wave.open(str(O / "voice.wav"), "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.stack([m, m], 1).clip(-1, 1) * 32767).astype("<i2").tobytes()); w.close()
lvl = [round(float(np.sqrt((m[int(i / 30 * SR):int((i + 1) / 30 * SR)] ** 2).mean() + 1e-12)), 4) for i in range(int(T * 30))]      # one loudness per frame: the mouths follow it
(O / "lines.json").write_text(json.dumps({"seconds": T, "lines": out, "level": lvl}))
for l in out: print(l["id"], l["start"], l["end"], [(w[0], w[1]) for w in l["words"]])
print("seconds", T, "SR", getattr(L, "SR", None))
