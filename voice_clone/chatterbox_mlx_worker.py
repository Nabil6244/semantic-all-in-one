"""Chatterbox Turbo on Apple's MLX (the Mac's graphics chip): the same voice as chatterbox_worker.py, faster on Apple Silicon.

Runs inside the MLX environment (its own Python, <voice_clone data>/mlx_env with mlx-audio), never imported by the app.
Same job file and the same JSON lines on stdout as chatterbox_worker.py, so chatterbox_engine.synthesize can use either:
  python chatterbox_mlx_worker.py job.json
  job = {"ref": sample.wav, "pieces": [{"text": ..., "out": piece.wav, "ref"?: other_sample.wav}, ...]}
  prints {"ready": "mlx", "model": "turbo"}, {"done": i, "seconds": s}, {"error": msg}
A job with "lang" ("de", "fr", ...) is read by Chatterbox Multilingual v3 instead (Turbo speaks only English).
Voice change jobs ("convert") are done here too, by the Turbo decoder.
"""
import json
import os
import sys
import wave

MODEL = os.environ.get("CHATTERBOX_MLX_MODEL", "mlx-community/chatterbox-turbo-fp16")   # 8-bit is ~2x faster but misread a word in tests

MODEL_MULTI = os.environ.get("CHATTERBOX_MLX_MULTI", "mlx-community/chatterbox-multilingual-v3")


def say(**kw):
    print(json.dumps(kw), flush=True)


def write_wav(path, samples, rate):
    import numpy as np
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2").tobytes()
    tmp = path + ".part"
    with wave.open(tmp, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    os.replace(tmp, path)                       # a piece is either whole or missing, so a stopped run resumes cleanly


def expected_seconds(text, lang=""):
    if lang:                                  # German words are long: letters say more than words
        return max(1.0, len(text) / 15.0)
    return max(1.0, len(text.split()) / 2.6)      # ~156 words a minute


def speak(model, text, ref, lang=""):
    import numpy as np
    if lang:
        parts = [np.array(r.audio, dtype="float32").reshape(-1) for r in
                 model.generate(text=text, ref_audio=ref, lang_code=lang, exaggeration=0.5, cfg_weight=0.5, temperature=0.7, verbose=False)]
        return np.concatenate(parts) if parts else np.zeros(0, dtype="float32")
    parts = [np.array(r.audio, dtype="float32").reshape(-1) for r in model.generate(text=text, ref_audio=ref)]
    return np.concatenate(parts) if parts else np.zeros(0, dtype="float32")


WINDOW_S = 20.0        # the speech tokenizer reads at most ~30 s at once; longer clips are changed in windows


def convert(model, job):
    """Voice change on MLX, the way Chatterbox's own voice changer works: the source speech becomes speech tokens (what is
    said and when), and the Turbo decoder speaks those tokens in the sample's voice. The length stays the source's length."""
    import mlx.core as mx
    import numpy as np
    from mlx_audio.utils import load_audio
    from mlx_audio.tts.models.chatterbox_turbo.models.s3tokenizer import log_mel_spectrogram
    conds = model._build_conditionals(job["ref"])
    say(ready="mlx", model="vc")
    rate = model.sample_rate
    for i, piece in enumerate(job["convert"]):
        if os.path.isfile(piece["out"]) and os.path.getsize(piece["out"]) > 1000:
            say(done=i, seconds=0.0)
            continue
        src = np.array(load_audio(piece["src"], sample_rate=16000)).reshape(-1)
        step = int(WINDOW_S * 16000)
        parts = []
        for at in range(0, max(1, src.size), step):
            chunk = src[at:at + step]
            if chunk.size < 1600:                         # under 0.1 s: keep the length with silence
                parts.append(np.zeros(int(chunk.size * rate / 16000), dtype="float32"))
                continue
            mel = mx.expand_dims(log_mel_spectrogram(mx.array(chunk)), 0)
            tokens, _ = model._s3tokenizer(mel, mx.array([mel.shape[2]]))
            wav, _ = model.s3gen.inference(speech_tokens=tokens, ref_dict=conds.gen, n_cfm_timesteps=2)
            wav = np.array(wav, dtype="float32").reshape(-1)
            want = int(round(chunk.size * rate / 16000))   # keep each window exactly as long as the source (lips)
            wav = wav[:want] if wav.size >= want else np.concatenate([wav, np.zeros(want - wav.size, dtype="float32")])
            parts.append(wav)
            mx.clear_cache()
        out = np.concatenate(parts)
        write_wav(piece["out"], out, rate)
        say(done=i, seconds=round(out.size / rate, 2))


def main():
    job = json.load(open(sys.argv[1], encoding="utf-8"))
    from mlx_audio.tts.utils import load_model
    lang = job.get("lang") or ""
    model = load_model(MODEL_MULTI if lang else MODEL)
    if job.get("convert"):
        return convert(model, job)
    rate = model.sample_rate
    say(ready="mlx", model="multilingual" if lang else "turbo")
    for i, piece in enumerate(job["pieces"]):
        text = piece["text"]
        if os.path.isfile(piece["out"]) and os.path.getsize(piece["out"]) > 1000:   # already spoken
            say(done=i, seconds=0.0)
            continue
        ref = piece.get("ref") or job["ref"]
        if piece.get("take"):                   # a retake must not repeat the first reading
            import mlx.core as mx
            mx.random.seed(1000 * int(piece["take"]) + i)
        best, want = None, expected_seconds(text, lang)
        for _attempt in range(3):               # a piece that comes out far too long or empty is made again
            samples = speak(model, text, ref, lang)
            sec = samples.size / rate
            if best is None or abs(sec - want) < abs(best.size / rate - want):
                best = samples
            if 0.3 < sec < want * 2.5 + 3:
                best = samples
                break
        write_wav(piece["out"], best, rate)
        say(done=i, seconds=round(best.size / rate, 2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        say(error=f"{type(exc).__name__}: {str(exc)[:300]}")
        sys.exit(1)
