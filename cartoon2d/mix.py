"""Music + sound effects under the voiced dialogue, then mux with the silent render at -14 LUFS.

python3 cartoon2d/mix.py <story_render.json> [--mux]
Music follows the place (story "music": {place: bed}); songs keep the playroom bed (their beat grid) and duck less.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from kids_audio.mixer import mix  # noqa: E402
from kids_audio.library import read_audio, write_wav, lufs  # noqa: E402
from kids_audio.synth import SR  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hook  # noqa: E402
import games  # noqa: E402
import numpy as np  # noqa: E402

import re  # noqa: E402

# Music stems (owner audit 2026-12-16: one marimba loop played flat for all 14 minutes): a calm bed under the talking, an
# upbeat bed on the songs' beat grid (the chants are timed on the script bpm from t = 0, and every bed runs in time from
# t = 0, so the song stem must be the bed with that same bpm), and a soft lullaby from the closing recap ("calm" lines).
STEMS = {"dialogue": "calm", "song": "playroom", "recap": "lullaby"}


def music_segments(st, tl):
    total = tl["total"]
    if st.get("stems") is False:                         # the old way: one bed per place
        beds = st.get("music", {})
        place = st.get("start_place", "main")
        segs, t_prev = [], 0.0
        for ln in tl["lines"]:
            if ln.get("place") and ln["place"] != place:
                tc = max(0.0, ln["start"] - 0.45)
                segs.append({"t0": t_prev, "t1": tc, "bed": beds.get(place, "playroom")})
                place, t_prev = ln["place"], tc
        segs.append({"t0": t_prev, "t1": total, "bed": beds.get(place, "playroom")})
        return [s_ for s_ in segs if s_["t1"] - s_["t0"] > 0.05]
    from kids_audio.library import BPM
    stems = dict(STEMS, **(st.get("stems") if isinstance(st.get("stems"), dict) else {}))
    bpm = float(tl.get("bpm", 104))
    if BPM.get(stems["song"]) != bpm:                    # keep the upbeat stem on the chants' grid
        stems["song"] = next((b for b, v in BPM.items() if v == bpm and b != stems["recap"]), stems["song"])
    lines = tl["lines"]
    recap = next((ln["start"] - 1.0 for ln in lines if ln.get("calm")), None)
    marks = []
    for i, ln in enumerate(lines):
        if ln.get("chant") or ln.get("song"):
            t0 = ln["start"] - 1.2
            if i and lines[i - 1].get("your_turn") and lines[i - 1]["end"] > ln["start"] - 4:
                t0 = lines[i - 1]["start"] - 0.3         # the "clap along with our song!" intro already swings
            marks.append((max(0.0, t0), ln["end"] + 1.5))
    segs, t = [], 0.0
    for a, b in marks:
        if recap is not None and a >= recap:
            break
        if a > t:
            segs.append({"t0": t, "t1": a, "bed": stems["dialogue"]})
        segs.append({"t0": max(a, t), "t1": b, "bed": stems["song"]})
        t = b
    end = recap if recap is not None else total
    if end > t:
        segs.append({"t0": t, "t1": end, "bed": stems["dialogue"]})
    if recap is not None:
        segs.append({"t0": max(recap, t), "t1": total, "bed": stems["recap"]})
    out = []
    for s_ in segs:                                      # merge: same bed back to back, and talk gaps under 4 s between songs
        if out and (out[-1]["bed"] == s_["bed"] or (s_["t1"] - s_["t0"] < 4.0 and s_["bed"] == stems["dialogue"])):
            out[-1]["t1"] = s_["t1"]
        else:
            out.append(dict(s_))
    return [s_ for s_ in out if s_["t1"] - s_["t0"] > 0.05]


# Sound effects on the script's own cue words (owner audit 2026-12-16: almost no SFX in 14 minutes). Placed at the word's
# share of the line; never inside a real sung song (it has its own sound); one of a kind per line, 1.5 s apart.
CUES = [(r"\bflush", "flush", -4), (r"\b(crunch|munch|bite)", "crunch", -3), (r"\b(splash|rinse|water|glug)", "splash", -6),
        (r"\b(bubbles?|soap|scrub)", "bubbles", -6), (r"\b(hooray|clap for)", "applause", -6)]


def cue_sfx(tl):
    out, last = [], {}
    def add(t, name, g):
        if t - last.get(name, -9) >= 1.5:
            out.append({"t": round(max(0.0, t), 3), "name": name, "gain_db": g})
            last[name] = t
    for ln in tl["lines"]:
        if ln.get("song"):
            continue
        low, d = ln["text"].lower(), ln["end"] - ln["start"]
        for pat, name, g in CUES:
            m = re.search(pat, low)
            if m:
                add(ln["start"] + d * m.start() / max(1, len(low)), name, g)
        if ln.get("found"):                              # a star earned: a chime, then the friends clap
            add(ln["start"] + 0.25, "chime", -4)
            add(ln["end"] - 0.2, "applause", -8)
        if ln.get("beat") == "payoff" or ln.get("endcard"):
            add(ln["end"] - 0.3, "applause", -6)
    return out


st = json.loads(Path(sys.argv[1]).read_text())
tl = json.loads((ROOT / st["timeline"]).read_text())
build = ROOT / st["build"]
total = tl["total"]
beds = st.get("music", {})
segs = music_segments(st, tl)
sfx, duck = [], []
for ln in tl["lines"]:
    if ln.get("sfx"):
        sfx.append({"t": max(0.0, ln["start"] - 0.05), "name": ln["sfx"], "gain_db": -2})
    if ln.get("pic"):
        sfx.append({"t": ln["start"] + 0.3, "name": "pop", "gain_db": -5})
    if ln.get("card") and not ln.get("sfx"):
        t0 = ln["start"] + float(ln.get("card_at", 0)) * (ln["end"] - ln["start"])
        sfx.append({"t": t0, "name": "pop", "gain_db": -6})
    if ln.get("give"):
        sfx.append({"t": ln["start"] + 0.35, "name": "sparkle", "gain_db": -6})
    if ln.get("song"):                                   # a real sung song brings its own music: the bed steps out
        duck.append({"t0": ln["start"] - 0.3, "t1": ln["end"] + 0.3, "duck_db": -40})
    elif ln.get("chant"):
        duck.append({"t0": ln["start"], "t1": ln["end"], "duck_db": -4})
ANIMALS = ROOT / "cartoon2d" / "art" / "sounds" / "animals"
for ln in tl["lines"]:                                   # guess the animal: its real sound, 3-2-1 ticks, the reveal chime
    g_ = ln.get("guess")
    if not g_:
        continue
    if g_.get("phase") == "listen" and g_.get("play", True):     # the sound plays in the pause after "listen!"
        f_ = ANIMALS / f"{g_.get('sound', g_['pic'])}.wav"
        if not f_.is_file():
            raise SystemExit(f"guess: no animal sound {f_}")
        sfx.append({"t": ln["end"] + float(g_.get("sound_at", 0.25)), "file": str(f_), "name": f_.stem, "gain_db": 0})
    elif g_.get("phase") == "count":
        third = max(0.6, (ln["end"] - ln["start"]) / 3)
        for i, nm in enumerate(("ding_3", "ding_5", "ding_8")):
            sfx.append({"t": ln["start"] + i * third, "name": nm, "gain_db": -6})
    elif g_.get("phase") == "reveal":
        sfx.append({"t": ln["start"] - 0.02, "name": "burst", "gain_db": -6})
        sfx.append({"t": ln["start"] + 0.05, "name": "chime", "gain_db": -3})
        sfx.append({"t": ln["start"] + 0.3, "name": "sparkle", "gain_db": -6})
for ln in tl["lines"]:                                   # sort the colours: pop in, a hop, the swoosh, the basket chime
    s_ = ln.get("sort")
    if not s_:
        continue
    if s_.get("phase") == "drop":
        sfx.append({"t": ln["start"] + 0.05, "name": "boing", "gain_db": -9})
        sfx.append({"t": ln["start"] + 1.2, "name": "chime", "gain_db": -4})
        sfx.append({"t": ln["start"] + 1.25, "name": "sparkle", "gain_db": -7})
if st.get("cue_sfx", True):
    sfx += cue_sfx(tl)
sfx += games.sfx(tl)
# the mixer sets the music and the effects relative to voice_lufs, so it must be the voice's real level: Edge dialogue
# with the voice chain sits near -30 LUFS, and with an assumed -14 the bed came out ~16 dB too loud (it swelled to the
# voice's level in every pause and covered words under speech). Lift the voice to -16 LUFS, or as far as its peaks allow.
dlg = build / "audio" / "dialogue.wav"
_v = read_audio(str(dlg))
v_lufs = lufs(_v)
v_gain = min(-16.0 - v_lufs, -1.5 - 20 * float(np.log10(np.abs(_v).max() + 1e-9)))
del _v
job = {"voice": str(dlg), "voice_gain_db": round(v_gain, 2), "out": str(build / "final_mix.wav"), "duration": total,
       "music": {"segments": segs, "gap_db": -12, "duck_db": -10, "fade_in": 1.5, "fade_out": 3.0, "crossfade": 1.2},
       "sfx": sfx, "duck_regions": duck, "voice_lufs": round(v_lufs + v_gain, 2), "target_lufs": -14}
(build / "mix_job.json").write_text(json.dumps(job, indent=1))
print(json.dumps(mix(job)))
# hook teaser: the same moments render.py puts in front of the cold open, cut from the finished mix, each with short
# fades and a whoosh on the cut, then the episode
win = hook.windows(st, tl)
final = build / "final_mix.wav"
if win:
    x = read_audio(str(final))
    parts = []
    for t0, d in win:
        seg = x[:, int(t0 * SR):int((t0 + d) * SR)].copy()
        f = int(0.04 * SR)
        seg[:, :f] *= np.linspace(0, 1, f)
        seg[:, -f:] *= np.linspace(1, 0, f)
        parts.append(seg)
    hk = np.concatenate(parts, 1)
    pop = read_audio(str(ROOT / "kids_audio" / "library" / "sfx_pop.wav"))   # a pop on every cut, a sparkle on the first
    spk = read_audio(str(ROOT / "kids_audio" / "library" / "sfx_sparkle.wav"))
    pos = 0
    for i, seg in enumerate(parts):
        for fx, g in ((pop, 0.5),) + (((spk, 0.35),) if i == 0 else ()):
            n = min(fx.shape[1], hk.shape[1] - pos)
            hk[:, pos:pos + n] += fx[:, :n] * g
        pos += seg.shape[1]
    final = build / "final_mix_hook.wav"
    write_wav(str(final), np.concatenate([hk, x], 1))
    L = sum(d for _, d in win)
    import chapters as chap                           # YouTube chapters from the scene timeline, moved by the hook length
    (build / "chapters.txt").write_text(chap.text(chap.from_timeline(tl, L, lead="Coming up!")))
    print("HOOK", win, round(L, 2), "s")
else:                                                 # no teaser: the chapters are the episode's own
    import chapters as chap
    (build / "chapters.txt").write_text(chap.text(chap.from_timeline(tl)))
    (build / "final_mix_hook.wav").unlink(missing_ok=True)
if "--mux" in sys.argv:
    name = st.get("name", build.name)
    out = build / f"{name}.mp4"
    # master: a gentle slow compressor (3:1 above -22 dBFS, soft knee, 8 ms attack) evens the Edge voice's peaks, one
    # plain gain for the whole film brings it to -15 LUFS, and a look-ahead limiter at -1 dBFS catches the few peaks
    # left (about 1 dB on a typical one). The old chain -- a -6 dB limiter before loudnorm -- squashed every syllable by
    # ~10 dB and loudnorm then fell back to its dynamic mode: the voice crackled and broke up between words.
    comp = "acompressor=threshold=0.08:ratio=3:attack=8:release=200:knee=8"
    meas = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(final), "-af", comp + ",loudnorm=I=-15:TP=-1.5:print_format=json",
                           "-f", "null", "-"], capture_output=True, text=True).stderr
    m = json.loads(meas[meas.rindex("{"):meas.rindex("}") + 1])
    gain = -15.0 - float(m["input_i"])
    ln = f"{comp},volume={gain:.2f}dB,alimiter=limit=0.794:attack=5:release=100:level=disabled"
    print("MASTER", json.dumps({"input_lufs": m["input_i"], "input_tp": m["input_tp"], "gain_db": round(gain, 2)}))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(build / "video_silent.mp4"), "-i", str(final),
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af", ln, "-ar", "48000",
                    "-c:a", "aac", "-b:a", "256k", "-shortest", str(out)], check=True)
    print("MUXED", out)
    print("CHAPTERS", build / "chapters.txt")
    if "--no-qa" not in sys.argv:                     # pre-export QA: no render is done until this passes
        import qa
        rep = qa.run(sys.argv[1], out)
        print(rep["text"], flush=True)
        if not rep["ok"]:
            sys.exit("QA FAILED: fix the problems above before this video is exported")
