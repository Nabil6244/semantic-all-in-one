"""Mix + render the 15 s comparison.  python3 stickman/story/make_test.py code flow hybrid"""
import json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from kids_audio import mixer
O = ROOT / "out" / "whatif_story"
v = json.loads((O / "voice.json").read_text())
SFX = [(0.05, "horn", -10), (1.62, "whoosh", -10), (1.95, "crunch", -5), (2.85, "crunch", -6), (3.15, "whoosh", -6), (4.88, "thud", -1), (5.35, "thud", 0),
       (6.33, "boing", -6), (7.0, "whoosh", -12), (7.52, "ding_5", -9), (9.14, "pop", -6), (9.62, "ding_8", -8), (11.18, "thud", -2), (13.45, "whoosh", -7), (13.95, "clank", -10)]
wav = O / "mix.wav"
print(mixer.mix({"voice": v["path"], "out": str(wav), "duration": 15.0, "music": {"bed": "sunny", "gap_db": -13, "duck_db": -9, "fade_in": 0.3, "fade_out": 0.9},
                 "sfx": [{"t": t, "name": n, "gain_db": g} for t, n, g in SFX], "voice_lufs": -14, "target_lufs": -14}))
for k, m in enumerate(sys.argv[1:]):
    silent = O / f"{m}_silent.mp4"
    subprocess.run(["node", "agent_kit/scene.mjs", "--html", f"stickman/story/{m}.html", "--out", str(silent), "--duration", "15", "--fps", "30", "--workers", "3", "--hq"], cwd=ROOT, check=True)
    out = O / f"whatif_{['code','flow','hybrid'].index(m)+1}_{m}.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent), "-i", str(wav), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", "15", "-movflags", "+faststart", str(out)], check=True)
    print("VIDEO", out)
