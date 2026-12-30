"""The host's own voice for the lines he speaks off camera: a Chatterbox clone of his Flow clips
(out/prepper_host/hosts/<name>/voice_sample.wav), so he sounds like one man on and off screen (owner, 2026-12-16)."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]


def sample_for(host: str) -> Optional[Path]:
    p = ROOT / "out" / "prepper_host" / "hosts" / (host or "").lower() / "voice_sample.wav"
    return p if p.is_file() else None


def _tokens(t: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", t.lower().replace("'", ""))


def _heard_ok(want: str, wav: Path) -> bool:
    """The clone sometimes skips or repeats words: at least 80% of the line is heard, and it is not much longer."""
    try:
        import whisper_backend as wb
        got = _tokens(" ".join(s.text for s in wb.transcribe(str(wav), "base.en")[0]))
    except Exception:  # noqa: BLE001 - no Whisper: keep the take
        return True
    w = [x for x in _tokens(want)]
    hit = sum(1 for x in w if x in set(got))
    return hit >= 0.8 * len(w) - 1 and len(got) <= 1.5 * len(w) + 3


def clone_lines(texts: List[str], sample: Path, wd: Path, log=print, tries: int = 3) -> Dict[str, str]:
    """{line: mp3 path}. All lines go to one worker run (the model loads once)."""
    from voice_clone import chatterbox_engine as ce
    if not ce.ensure_env(say=log):
        raise RuntimeError(f"the voice cloner (Chatterbox) could not be set up (details: {ce.setup_log()})")
    ref = hashlib.sha1(sample.read_bytes()).hexdigest()[:8]
    vd = wd / "voice"
    vd.mkdir(parents=True, exist_ok=True)
    out = {t: vd / f"clone_{hashlib.sha1(f'{ref}|{t}'.encode()).hexdigest()[:16]}.mp3" for t in dict.fromkeys(texts)}
    for k in range(tries):
        todo = [t for t, p in out.items() if not p.exists()]
        if not todo:
            break
        log(f"voice: cloning {len(todo)} line(s) in the host's voice (try {k + 1})")
        job = {"ref": str(sample), "device": "", "pieces": [{"text": t, "out": str(out[t].with_suffix(".wav"))} for t in todo]}
        jp = vd / "clone_job.json"
        jp.write_text(json.dumps(job), encoding="utf-8")
        with open(vd / "clone.log", "w") as err:
            subprocess.run(ce.speak_cmd() + [str(jp)], stdout=err, stderr=err,
                           stdin=subprocess.DEVNULL, env=ce._child_env(), timeout=3600)
        for t in todo:
            wav = out[t].with_suffix(".wav")
            if not wav.is_file() or wav.stat().st_size < 4000:
                continue
            if _heard_ok(t, wav) or k == tries - 1:
                subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-i", str(wav), "-af",
                                "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "44100", "-b:a", "192k", str(out[t])], check=True)
            wav.unlink()
    lost = [t for t, p in out.items() if not p.exists()]
    if lost:
        raise RuntimeError(f"the voice cloner did not make {len(lost)} line(s), e.g. {lost[0]!r}; see {vd / 'clone.log'}")
    return {t: str(p) for t, p in out.items()}
