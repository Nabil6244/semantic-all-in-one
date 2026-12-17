"""Flow voice (owner, 2026-11-21): the host's own lines are spoken by his Flow talking clips, so his lips match the words.

Only the lines that land on a host / split / round-cam shot get a clip (one Flow video each, made once and kept in the library);
every other line keeps the Edge voice (or stays as it is). A host line longer than MAX_WORDS is cut into pieces, one clip each.
The speech is cut out of each clip, levelled to the Edge pieces and laid into one voice track; a clip Flow could not make
leaves that line on the Edge voice.
"""
import difflib
import hashlib
import json
import time
import re
import subprocess
from pathlib import Path

import numpy as np

from prepper_host import director, voice as pv

SAY_KINDS = ("host", "split", "pip")
MAX_WORDS = 18
# One 5 s clip per host line (owner, 2026-12-05: "make all host videos like Hybrid Map, one 5 s clip"): Flow makes it with
# Omni 1.2 Flash, whose Length slider gives 5 s (Veo is always 8 s); 5 s at 720p = 15 credits. The host says at most
# CLIP_WORDS words in it. Two clips joined back to back jump (his pose and hands change), so a longer host line is never cut
# into several clips: the rest of it is read in his copied voice over b-roll.
ONE_CLIP = {"seconds": 5, "model": "Omni 1.2 Flash"}
CLIP_WORDS = 12
CREDITS_PER_CLIP = 15
CLIP_PAUSE = 0.42   # tight mode: a pause inside a Flow clip longer than this is cut (and jump-cut on screen)
SR = 24000
TARGET_RMS_DB = -20.0
CACHE = pv.CACHE


# ------------------------------------------------------------------ which lines
def chunks(line, max_words=MAX_WORDS):
    """A host line in pieces of at most max_words, cut at sentence ends, then commas, then hard."""
    out = []
    for s in pv.sentences(line) or [line]:
        words = s.split()
        if len(words) <= max_words:
            out.append(s)
            continue
        n = -(-len(words) // max_words)            # even pieces, each cut at a comma near its mark when there is one
        cuts, prev = [], 0
        for j in range(1, n):
            mark = round(len(words) * j / n)
            near = [i for i in range(max(prev + 2, mark - 3), min(len(words) - 2, mark + 3) + 1) if words[i - 1][-1:] in ",;:"]
            c = min(near, key=lambda i: abs(i - mark)) if near else mark
            if c - prev > max_words:
                c = prev + max_words
            cuts.append(c)
            prev = c
        bounds = [0] + cuts + [len(words)]
        parts = [words[x:y] for x, y in zip(bounds, bounds[1:]) if y > x]
        out += [" ".join(p) for p in parts]
    merged = []                              # a lone short tail joins the piece before it when it still fits
    for c in out:
        if merged and len(c.split()) < 4 and len(merged[-1].split()) + len(c.split()) <= max_words:
            merged[-1] += " " + c
        else:
            merged.append(c)
    return merged


def first_clip(line, max_words=CLIP_WORDS):
    """(what the host says in his one clip, the rest): whole sentences while they fit max_words; a first sentence longer
    than that is cut at a comma near the end of the clip."""
    sents = pv.sentences(line) or [line]
    said, n = [], 0
    for x in sents:
        w = len(x.split())
        if said and n + w > max_words:
            break
        if not said and w > max_words:
            head = chunks(x, max_words)[0]
            rest = " ".join(line.split()[len(head.split()):])
            return head, rest
        said.append(x)
        n += w
    head = " ".join(said)
    return head, " ".join(line.split()[len(head.split()):])


def split_rows(rows, spec, one_clip=True):
    """Rows for the second pass: every row keeps the shot pass 1 gave it, host lines get their clip (r["say"] = True).
    one_clip (the default): the host says the first CLIP_WORDS words in ONE 5 s clip and the rest of his line becomes a b-roll
    row read in his copied voice. one_clip=False: the old way, the line cut into MAX_WORDS pieces, one clip each.
    Cards, products and chapters stay on the first piece."""
    first = {}
    for s in spec["shots"]:
        first.setdefault(s.get("row"), s["kind"])
    out = []
    for k, r in enumerate(rows):
        kind = first.get(k, r.get("shot") or "broll")
        if kind not in SAY_KINDS:
            out.append(dict(r, shot=r.get("shot") or kind))
            continue
        if one_clip:
            head, rest = first_clip(r["line"])
            out.append(dict(r, line=head, shot=kind, say=True))
            if rest:
                out.append(dict(r, line=rest, shot="broll", say=False, chapter="", title="", rows="", product=""))
            continue
        for i, c in enumerate(chunks(r["line"])):
            nr = dict(r, line=c, shot=kind if i == 0 or kind != "host" else "split", say=True)
            if i:
                nr.update(chapter="", title="", rows="", product="")
            out.append(nr)
    return out


def clip_key(meta, line):
    v = meta.get("voice") or ""
    asis = "|asis" if meta.get("background_as_is") else ""      # clips from before the as-is rule are made again
    return "say_" + director.key_of((f"{meta['name']}|{v}|{line}" if v else f"{meta['name']}|{line}") + asis)


def place_words(meta):
    """Where the host is, for a clip prompt: his set, or (his own uploaded picture) exactly the picture's background."""
    if meta.get("background_as_is") or not meta.get("set"):
        return (", exactly as in the picture: the same face, hair, clothes and the same background behind "
                + ("her" if meta.get("who") == "woman" else "him") + ", nothing in the room changed")
    return (f" {meta['set']}, exactly the room in the reference picture: the same wall, shelves, objects, colours and light, "
            "nothing in the room changed, added or removed")


def flow_voice(meta):
    # No "Customise performance" text (live 2026-12-14): Flow now turns a voice with that box filled into an unsaved
    # custom voice ("Charon custom") whose panel has "Save new voice" instead of "Add to prompt", so the voice never
    # attached and every clip failed. The plain voice attaches; the delivery goes into the clip prompt (clip_prompt).
    return {"name": meta["voice"], "performance": ""} if meta.get("voice") else None


def clip_prompt(meta, line):
    who = meta.get("who") or "man"                       # "woman" for a female host (host.json)
    he = "She" if who == "woman" else "He"
    return (f"Photorealistic video, 5 seconds long, static medium shot on a tripod. The {who} from the reference pictures "
            f"{place_words(meta).strip()}. {he} looks straight into the camera and, starting at once, says clearly at a natural "
            f"presenter pace, finishing within the 5 seconds: \"{line}\" "
            f"Then {he.lower()} stops talking and stays quiet. "
            + (f"{he} speaks in the attached voice, {meta['voice']}"
               + (f", with this delivery: {meta['voice_performance'].rstrip('.')}. " if meta.get("voice_performance") else ". ")
               if meta.get("voice")
               else ("Warm, clear American female voice, the same voice every time. " if who == "woman"
                     else "Deep, warm, slightly gravelly American male voice, the same voice every time. "))
            + "Small natural hand gestures. No music, quiet room tone. No text, no subtitles, no logos.")


# ------------------------------------------------------------------ audio
def _read(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True, timeout=300).stdout
    return np.frombuffer(raw, dtype="<f4").astype(np.float32)


def speech_span(y, frame=0.02, tail=0.12, head=0.06):
    """(start, end) seconds of the speech in a clip's sound: first/last 20 ms frame within 30 dB of the loudest."""
    n = int(SR * frame)
    if len(y) < n:
        return 0.0, len(y) / SR
    fr = y[: len(y) // n * n].reshape(-1, n)
    db = 20 * np.log10(np.sqrt((fr ** 2).mean(axis=1)) + 1e-9)
    on = np.where(db > max(-45.0, db.max() - 30.0))[0]
    if not len(on):
        return 0.0, len(y) / SR
    a = max(0.0, on[0] * frame - head)
    b = min(len(y) / SR, (on[-1] + 1) * frame + tail)
    return a, b


def pauses(y, frame=0.02, longer=0.32):
    """[(start, end)] seconds of the silences inside speech that last longer than `longer` (30 dB under the loudest)."""
    n = int(SR * frame)
    if len(y) < n * 4:
        return []
    fr = y[: len(y) // n * n].reshape(-1, n)
    db = 20 * np.log10(np.sqrt((fr ** 2).mean(axis=1)) + 1e-9)
    quiet = db < max(-45.0, db.max() - 30.0)
    out, i = [], 0
    while i < len(quiet):
        if quiet[i]:
            j = i
            while j < len(quiet) and quiet[j]:
                j += 1
            if 0 < i and j < len(quiet) and (j - i) * frame > longer:
                out.append((i * frame, j * frame))
            i = j
        else:
            i += 1
    return out


def squeeze(y, keep=0.14, longer=0.32, spare=()):
    """The speech with every long pause cut down to `keep` s -> (audio, [(time in the new audio, seconds removed)]).
    `spare`: indexes of pauses to leave as they are (their jump cut would make a flicker on screen)."""
    cuts, parts, pos, t_new = [], [], 0, 0.0
    for n, (a, b) in enumerate(pauses(y, longer=longer)):
        if n in spare:
            continue
        s0, s1 = int(a * SR), int(b * SR)
        parts.append(y[pos:s0])                       # the speech up to the pause
        k = int(keep * SR)
        parts.append(y[s0:s0 + k])                    # a short breath of the pause stays
        t_new += (s0 - pos + k) / SR
        cuts.append((round(t_new, 4), round((s1 - s0 - k) / SR, 4)))
        pos = s1
    parts.append(y[pos:])
    return (np.concatenate(parts) if parts else y), cuts


def _level(y):
    rms = float(np.sqrt((y ** 2).mean())) if len(y) else 0.0
    return y * (10 ** (TARGET_RMS_DB / 20) / rms) if rms > 1e-5 else y


def _spread(text, t0, t1):
    """Word times spread over a clip's speech by word length (a clip has no word times of its own)."""
    words = text.split()
    w8 = np.array([len(re.sub(r"\W", "", w)) + 1 for w in words], dtype=float)
    edges = t0 + (t1 - t0) * np.concatenate([[0], np.cumsum(w8)]) / max(1.0, w8.sum())
    return [{"word": w, "start": round(float(a), 4), "end": round(float(b) - 0.02, 4)} for w, a, b in zip(words, edges, edges[1:])]


# ------------------------------------------------------------------ only his own line out of a clip
def _tokn(w):
    return re.sub(r"[^a-z0-9]", "", str(w).lower())


def heard(clip):
    """[[token, start, end]] of the words in a clip's sound (Whisper), kept in the cache per clip file."""
    import sys
    p = Path(clip)
    st = p.stat()
    c = CACHE / f"heard_{hashlib.sha1(f'{p.resolve()}|{st.st_size}|{st.st_mtime_ns}'.encode()).hexdigest()[:16]}.json"
    if c.is_file():
        return json.loads(c.read_text())
    root = str(Path(__file__).resolve().parents[1])
    if root not in sys.path:
        sys.path.insert(0, root)
    import whisper_backend as wb
    segs, _ = wb.transcribe(str(clip), "base.en", log=lambda m: None)
    out = [[_tokn(w.word), round(float(w.start), 3), round(float(w.end), 3)]
           for sg in (segs or []) for w in (getattr(sg, "words", None) or []) if _tokn(w.word)]
    CACHE.mkdir(parents=True, exist_ok=True)
    c.write_text(json.dumps(out))
    return out


def match_line(words, line):
    """(start, end, floor, ceil) of `line` inside heard `words`. Flow sometimes has the host say other words before (or
    after) his line, often the narration just before it (owner, 2026-12-07: "host repeating the words that were spoken
    before his clip", every host style). floor = end of the last word before his line (0 = none), ceil = start of the first
    word after it (None = none). None when too little of the line is heard to tell."""
    want = [_tokn(w) for w in str(line).split() if _tokn(w)]
    toks = [w[0] for w in words]
    if not want or not toks:
        return None
    blocks = [b for b in difflib.SequenceMatcher(None, toks, want, autojunk=False).get_matching_blocks() if b.size]
    # a lone common word ("the", "and") matched far from the rest is not where his line is
    while len(blocks) > 1 and blocks[0].size < 2 and blocks[1].a - (blocks[0].a + blocks[0].size) > 2:
        blocks.pop(0)
    while len(blocks) > 1 and blocks[-1].size < 2 and blocks[-1].a - (blocks[-2].a + blocks[-2].size) > 2:
        blocks.pop()
    if sum(b.size for b in blocks) < max(2, (len(want) + 1) // 2):
        return None
    i = max(0, blocks[0].a - blocks[0].b)                    # his first words misheard: they sit just before the match
    j = min(len(toks) - 1, blocks[-1].a + blocks[-1].size - 1 + (len(want) - blocks[-1].b - blocks[-1].size))
    floor = words[i - 1][2] if i > 0 else 0.0
    ceil = words[j + 1][1] if j + 1 < len(words) else None
    return words[i][1], words[j][2], floor, ceil


def line_bounds(clip, line):
    """match_line on a clip file; None when Whisper is not there or cannot tell (the clip is then used as before)."""
    try:
        return match_line(heard(clip), line)
    except Exception:  # noqa: BLE001
        return None


def line_window(clip, line, length):
    """(lo, hi) seconds of the clip that hold only his line: everything else he says before / after it is left out.
    (0, length) when he says nothing but his line."""
    lb = line_bounds(clip, line)
    if not lb:
        return 0.0, length
    a, b, floor, ceil = lb
    lo = max(floor + 0.02, a - 0.14) if floor > 0 else 0.0      # Whisper often starts a word late: 0.08 s clipped its first sound
    hi = min(length, max(b + 0.04, ceil - 0.03)) if ceil is not None else length
    return (lo, hi) if hi - lo > 0.3 else (0.0, length)


def clip_fault(clip, line, words=None, length=None):
    """Why a host clip must not be used for its line, or "" when it is fine (owner, 2026-12-17, Survival: "words are cutting
    sometime, sometime repeating with Flow"). Bad: Flow stopped before his last words ("cut"); he is still talking when the
    clip ends ("cut"); his line cannot be found in what he says ("other words"); he says (part of) the line again ("repeat").
    "" when it cannot tell (no Whisper): the clip is then used as before."""
    try:
        words = heard(clip) if words is None else words
    except Exception:  # noqa: BLE001
        return ""
    want = [_tokn(w) for w in str(line).split() if _tokn(w)]
    if not words or len(want) < 3:
        return ""
    toks = [w[0] for w in words]

    def near(t):
        return any(t == x or (len(t) > 3 and difflib.SequenceMatcher(None, t, x).ratio() >= 0.75) for x in toks)
    if not any(near(t) for t in want[-2:]):
        return "cut"
    if length is None:
        try:
            length = len(_read(clip)) / SR
        except Exception:  # noqa: BLE001
            length = 0.0
    m = match_line(words, line)
    if m is None:
        return "other words"
    a, b, _floor, _ceil = m
    if length and b >= length - 0.08 and words[-1][0] != want[-1] and not near(want[-1]):
        return "cut"
    inside = [w for w in words if w[1] >= a - 0.05 and w[2] <= b + 0.05]
    if len(inside) > len(want) + max(3, len(want) // 3):      # far more words than the line inside its own window: said twice
        return "repeat"
    return ""


# ------------------------------------------------------------------ the same voice for the other lines
def voice_sample(meta, clip_paths, seconds=20.0):
    """Dale's own Flow voice as a clone sample: the speech of his clips, joined until ~20 s (kept in his host folder)."""
    dest = Path(meta["dir"]) / (f"flow_voice_sample_{meta['voice']}.wav" if meta.get("voice") else "flow_voice_sample.wav")
    if dest.is_file():
        return dest
    parts, total = [], 0.0
    for c in clip_paths:
        try:
            y = _read(c)
            a, b = speech_span(y)
            seg = _level(y[int(a * SR): int(b * SR)])
        except Exception:  # noqa: BLE001
            continue
        parts += [seg, np.zeros(int(SR * 0.3), dtype=np.float32)]
        total += len(seg) / SR
        if total >= seconds:
            break
    if total < 6.0:                      # too little of him to copy yet
        return None
    _write(np.concatenate(parts), dest)
    return dest


def clone_workers(n_lines: int) -> int:
    """How many Chatterbox workers to run at once: each holds the model (~1-2 GB), so by memory; never more than lines.
    FLOW_CLONE_WORKERS overrides."""
    import os
    try:
        forced = int(os.environ.get("FLOW_CLONE_WORKERS", "0"))
    except ValueError:
        forced = 0
    if forced > 0:
        return max(1, min(forced, n_lines))
    try:
        gb = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2 ** 30
    except (ValueError, OSError, AttributeError):
        gb = 8
    # Measured 2026-12-03 on a 16 GB Mac: 3 workers pushed 24 GB into swap, filled the disk and made ~1 line in 3 min
    # (one worker makes ~5 lines in 90 s). The model uses far more unified memory than its RSS shows: one worker below 32 GB.
    n = 3 if gb >= 60 else (2 if gb >= 30 else 1)
    return max(1, min(n, n_lines // 4 or 1))


def clone_lines(texts, sample, log=print, cancel=None):
    """{text: wav} spoken in the sample's voice by Chatterbox (one model load for all of them), cached per line."""
    import os
    import sys
    root = str(Path(__file__).resolve().parents[1])
    if root not in sys.path:
        sys.path.insert(0, root)
    cb = clone_ready(log)
    tag = hashlib.sha1(Path(sample).read_bytes()).hexdigest()[:10]
    out = {t: CACHE / f"clone_{tag}_{hashlib.sha1(t.encode()).hexdigest()[:12]}.wav" for t in texts}
    todo = [{"text": t, "out": str(w)} for t, w in out.items() if not (w.is_file() and w.stat().st_size > 1000)]
    if todo:
        log(f"prepper host: speaking {len(todo)} line(s) in his Flow voice (voice clone)")
    import os as _os
    device = _os.environ.get("FLOW_CLONE_DEVICE", "")      # "cpu" skips the GPU try when it is known to hang
    for attempt in (0, 1):
        todo = [it for it in todo if not (Path(it["out"]).is_file() and Path(it["out"]).stat().st_size > 1000)]
        if not todo:
            break
        if attempt and device == "cpu":
            break
        if attempt:
            # 2026-12-11: two runs cloning at once hung the Apple GPU (Metal waitUntilCompleted forever, 2 of 124
            # lines in 40 min): the lines still missing are made on the CPU, slower but they finish.
            device = "cpu"
            log(f"prepper host: the voice clone stalled on the GPU; making the last {len(todo)} line(s) on the CPU")
        if not _clone_pass(cb, sample, tag, todo, device, log, cancel):
            break
    bad = [t for t, w in out.items() if not (w.is_file() and w.stat().st_size > 1000)]
    if bad:
        log(f"prepper host: the voice clone missed {len(bad)} line(s); those use the Edge voice")
    return {t: w for t, w in out.items() if w.is_file() and w.stat().st_size > 1000}


CLONE_STALL_S = 900      # no new line for this long (after the first one) = the worker is stuck (a busy Mac: ~4 min a line)
CLONE_FIRST_S = 900      # model load + first line


def _clone_pass(cb, sample, tag, todo, device, log, cancel):
    """One round of Chatterbox workers over `todo`. -> True when it stalled (no new line for CLONE_STALL_S)."""
    import os
    if True:
        # Several workers at once (owner, 2026-12-03: "cloning ultra fast"): one worker speaks one line at a time and
        # leaves the Apple GPU half idle; the lines are dealt out round-robin, each worker loads the model once.
        n = clone_workers(len(todo))
        procs = []
        for k in range(n):
            job = CACHE / f"clone_job_{tag}_{k}.json"
            job.write_text(json.dumps({"ref": str(sample), "device": device, "pieces": todo[k::n]}))
            procs.append(subprocess.Popen([str(cb.env_python()), str(cb.worker_path()), str(job)], stdout=subprocess.PIPE,
                                          stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                                          errors="replace", env=cb._child_env()))
        if n > 1:
            log(f"prepper host: {n} voice-clone workers in parallel")
        errs = []
        last = {"t": time.time(), "done": 0}
        import threading

        def _read(proc):
            for line in proc.stdout:
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                if ev.get("error"):
                    errs.append(ev["error"])
                if "done" in ev:
                    last["t"], last["done"] = time.time(), last["done"] + 1
        readers = [threading.Thread(target=_read, args=(q,), daemon=True) for q in procs]
        for t in readers:
            t.start()
        stalled = False
        try:
            while any(q.poll() is None for q in procs):
                if cancel and cancel():
                    raise RuntimeError("stopped")
                limit = (CLONE_STALL_S if last["done"] else CLONE_FIRST_S) * (3 if device == "cpu" else 1)
                if time.time() - last["t"] > limit:     # the CPU takes 2-5 min a line: three times the room
                    stalled = True
                    break
                time.sleep(0.5)
            for t in readers:
                t.join(timeout=5)
        finally:
            for q in procs:
                if q.poll() is None:
                    q.kill()
                    q.wait()
        if errs:
            log(f"prepper host: voice clone said: {errs[-1][:200]}")
        _ = os
        return stalled


# ------------------------------------------------------------------ the owner's own cloned voice
FLOW_VOICE = "Flow voice"      # the host speaks in Flow's own voice (the default)
VOICEOVER_FILE = "My voiceover file"   # the owner's own voiceover (any tool, e.g. ElevenLabs) stays; only his clips change into it


def _clone_engine():
    import sys
    root = str(Path(__file__).resolve().parents[1])
    if root not in sys.path:
        sys.path.insert(0, root)
    from voice_clone import chatterbox_engine as cb, engine as ve
    return cb, ve


_CLONE_OK = False


def clone_ready(log=print):
    """The Chatterbox voice clone, installed on first need (one time, about 5 GB, 10-30 minutes, then never again):
    a user who never set it up in the Voiceover tab still gets the host in their voice. Raises when it cannot be set up."""
    global _CLONE_OK
    cb, _ve = _clone_engine()
    if _CLONE_OK or cb.is_ready():
        _CLONE_OK = True
        return cb
    log("host: the voice clone (Chatterbox) is not installed yet: installing it now, one time only "
        "(about 5 GB, 10-30 minutes; later videos skip this)")
    if not cb.ensure_env(say=log):
        raise RuntimeError(f"the voice clone could not be installed (details: {cb.setup_log()})")
    _CLONE_OK = True
    log("host: the voice clone is installed")
    return cb


def my_voices():
    """Names of the saved cloned voices (Voiceover tab) that have a sample to copy."""
    try:
        _cb, ve = _clone_engine()
        return [n for n, se in ve.list_voices() if (Path(se).parent / "sample.wav").is_file()]
    except Exception:  # noqa: BLE001
        return []


def my_voice_sample(name):
    """The saved cloned voice's sample.wav, or None (no name, "Flow voice", or the voice is gone)."""
    if not name or name in (FLOW_VOICE, VOICEOVER_FILE):
        return None
    try:
        _cb, ve = _clone_engine()
        for n, se in ve.list_voices():
            if n == name and (Path(se).parent / "sample.wav").is_file():
                return Path(se).parent / "sample.wav"
    except Exception:  # noqa: BLE001
        pass
    return None


def in_my_voice(clips, sample, log=print, cancel=None):
    """{k: clip.mp4} -> {k: the same clip with its speech changed into the sample's voice}. A voice change keeps every
    word at the same moment, so the lips still match. One model load for all clips; each result is kept next to its clip
    (Generate again reuses it). A clip that cannot be changed keeps Flow's voice."""
    if not clips:
        return {}
    cb = clone_ready(log)
    tag = hashlib.sha1(Path(sample).read_bytes()).hexdigest()[:10]
    out = {k: Path(c).with_name(f"{Path(c).stem}_my_{tag}.mp4") for k, c in clips.items()}
    todo = [k for k, o in out.items() if not (o.is_file() and o.stat().st_size > 1000)]
    if todo:
        log(f"host: changing {len(todo)} host clip(s) into your cloned voice (lips stay matched)")
        job_items = []
        for k in todo:
            src = CACHE / f"vc_src_{hashlib.sha1(str(clips[k]).encode()).hexdigest()[:12]}.wav"
            _write(_read(clips[k]), src)
            job_items.append({"src": str(src), "out": str(CACHE / f"vc_out_{tag}_{src.stem[7:]}.wav"), "k": k})
        job = CACHE / f"vc_job_{tag}.json"
        job.write_text(json.dumps({"ref": str(sample), "device": "", "convert": job_items}))
        proc = subprocess.Popen([str(cb.env_python()), str(cb.worker_path()), str(job)], stdout=subprocess.PIPE,
                                stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                                errors="replace", env=cb._child_env())
        err = ""
        try:
            for line in proc.stdout:
                if cancel and cancel():
                    raise RuntimeError("stopped")
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                err = ev.get("error") or err
            proc.wait()
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        for it in job_items:
            wav = Path(it["out"])
            if not (wav.is_file() and wav.stat().st_size > 1000):
                continue
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(clips[it["k"]]), "-i", str(wav), "-map", "0:v", "-map", "1:a",
                            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(out[it["k"]])],
                           check=False, timeout=300)
        bad = [k for k in todo if not (out[k].is_file() and out[k].stat().st_size > 1000)]
        if bad:
            log(f"host: {len(bad)} clip(s) kept Flow's voice{': ' + err if err else ''}")
    return {k: (str(out[k]) if out[k].is_file() and out[k].stat().st_size > 1000 else c) for k, c in clips.items()}


def host_voice(meta, clips, my_voice=None, log=print, cancel=None):
    """(clips, sample) for the voice of the whole video. my_voice = a saved cloned voice's name: his clips are changed into
    that voice and the other lines copy it; otherwise his Flow voice is copied from his clips (as before)."""
    mine = my_voice_sample(my_voice)
    if my_voice == VOICEOVER_FILE:
        log("host: 'My voiceover file' needs a voiceover file; the host keeps Flow's voice")
    elif my_voice and my_voice != FLOW_VOICE and not mine:
        log(f"host: the cloned voice '{my_voice}' was not found (Voiceover tab); the host keeps Flow's voice")
    if mine and clips:
        try:
            return in_my_voice(clips, mine, log=log, cancel=cancel), mine
        except Exception as e:  # noqa: BLE001 - the video never stops for this
            log(f"host: could not change the clips into your cloned voice ({e}); the host keeps Flow's voice")
            return clips, voice_sample(meta, list(clips.values()))
    if mine:
        return clips, mine
    return clips, (voice_sample(meta, list(clips.values())) if clips else None)


def _file_tag(path):
    st = Path(path).stat()
    return hashlib.sha1(f"{Path(path).resolve()}|{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest()[:10]


def voiceover_sample(path):
    """~20 s of clear speech from the owner's voiceover file: the voice his clips are changed into."""
    cb, _ve = _clone_engine()
    dest = CACHE / f"vofile_sample_{_file_tag(path)}.wav"
    if not (dest.is_file() and dest.stat().st_size > 1000):
        CACHE.mkdir(parents=True, exist_ok=True)
        cb.save_reference(str(path), dest)
    return dest


def line_spans(rows, words):
    """[(i0, i1) or None]: for each row, the indexes of its own first and last word in the recording, found by matching the
    whole script against what was heard (difflib), not by counting words. Counting drifted where the recording says a number
    or contraction differently, so a line next to a host clip began inside the line before it (owner 2026-12-17, food_test
    01:28: "Case closed" played twice) and the line after it lost its first sound."""
    script, owner = [], []
    for k, r in enumerate(rows):
        for x in str(r["line"]).split():
            t = _tokn(x)
            if t:
                script.append(t)
                owner.append(k)
    heard_t = [_tokn(w["word"]) for w in words]
    got = [None] * len(rows)
    sm = difflib.SequenceMatcher(None, script, heard_t, autojunk=False)
    for a, b, size in sm.get_matching_blocks():
        for d in range(size):
            k = owner[a + d]
            i = b + d
            got[k] = (i, i) if got[k] is None else (min(got[k][0], i), max(got[k][1], i))
    return got


def voiceover_pieces(rows, vo):
    """{line: wav}: each row's own stretch of the owner's voiceover file, from just before its first word to just after its
    last, never reaching into the lines before or after it, so build() puts the real recording under every line that has
    no host clip and nothing is heard twice next to a clip."""
    from prepper_host import director
    words = vo["words"]
    spans = director.align(rows, words, vo["duration"])
    own = line_spans(rows, words)
    y = _read(vo["path"])
    tag = _file_tag(vo["path"])
    out = {}
    for k, (r, sp) in enumerate(zip(rows, spans)):
        if r["line"] in out:
            continue
        t0, t1 = sp["t0"], sp["t1"]
        if sp["w1"] > sp["w0"] and sp["w1"] <= len(words):
            t1 = min(t1, words[sp["w1"] - 1]["end"] + 0.15)
        if own[k] is not None:
            i0, i1 = own[k]
            prev_end = next((words[own[j][1]]["end"] for j in range(k - 1, -1, -1) if own[j] is not None), 0.0)
            next_start = next((words[own[j][0]]["start"] for j in range(k + 1, len(rows)) if own[j] is not None), vo["duration"])
            # a little lead-in (Whisper often starts a word late) but never into the previous line's last word
            t0 = max(prev_end + 0.02, words[i0]["start"] - 0.12, 0.0)
            t1 = min(next_start - 0.02, words[i1]["end"] + 0.15)
        w = CACHE / f"vofile3_{tag}_{hashlib.sha1(r['line'].encode()).hexdigest()[:12]}.wav"
        if not (w.is_file() and w.stat().st_size > 1000):
            seg = y[int(t0 * SR): int(t1 * SR)]
            if len(seg) < SR // 10:
                continue
            _write(seg, w)
        out[r["line"]] = w
    return out


def with_voiceover_file(rows, clips, vo, log=print, cancel=None):
    """'My voiceover file': (clips, pieces, sample). The owner's voiceover stays the voice of the video; the host's Flow
    clips are changed into that voice (lips still match) and take the place of their lines' stretch of the recording."""
    CACHE.mkdir(parents=True, exist_ok=True)
    pieces = voiceover_pieces(rows, vo)
    log(f"host: your voiceover file is the voice; {len(pieces)} line(s) taken from it")
    sample = None
    if clips:
        try:
            sample = voiceover_sample(vo["path"])
            clips = in_my_voice(clips, sample, log=log, cancel=cancel)
        except Exception as e:  # noqa: BLE001 - the video never stops: his lines come from the recording without him
            log(f"host: could not change the clips into your voiceover's voice ({e}); those lines use your recording without the host")
            clips = {}
    return clips, pieces, sample


def _write(y, path):
    import wave
    pcm = (np.clip(y, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def build(rows, clips, edge_voice, log=print, cloned=None, tight=False, spare=None, whole=False):
    """rows from split_rows, clips {row index: mp4} -> {"path","duration","words","said": {row: (clip, clip_at)}}.

    tight (Food Files: fast, no dead air): trailing breaths trimmed, 0.05 s between lines, and long pauses inside a line cut
    to 0.14 s. Inside a Flow clip each cut is listed in "cuts" {row: [(voice time, seconds skipped)]} so the picture can
    jump the same amount there (a jump cut) and his lips stay in sync.
    whole (Hybrid host): a clip is already cut to its window, so its sound is used whole, never trimmed again."""
    sig = hashlib.sha1(json.dumps([[r["line"], clips.get(k, ""), str((cloned or {}).get(r["line"], ""))] for k, r in enumerate(rows)]
                                  + [edge_voice, "edges2"] + (["whole"] if whole else []) + (["tight", sorted((k, sorted(v)) for k, v in (spare or {}).items())] if tight else [])
                                  ).encode()).hexdigest()[:16]
    out = CACHE / f"flowvoice_{sig}.wav"
    CACHE.mkdir(parents=True, exist_ok=True)
    gap = np.zeros(int(SR * (0.05 if tight else pv.GAP)), dtype=np.float32)
    span = (lambda y: speech_span(y, tail=0.04, head=0.03)) if tight else speech_span
    parts, words, said, cuts, t = [], [], {}, {}, 0.0
    for k, r in enumerate(rows):
        clip = clips.get(k)
        seg = None
        if clip:
            try:
                y = _read(clip)
                if whole:
                    a, b = 0.0, len(y) / SR
                else:   # only his own line: words Flow had him say before / after it are cut off
                    lo, hi = line_window(clip, r["line"], len(y) / SR)
                    # his last word keeps its soft ending: tight mode's 0.04 s tail cut the final consonant off
                    # (owner, 2026-12-14: "host's words are cut"); Edge pieces stay tight
                    a, b = speech_span(y[int(lo * SR): int(hi * SR)], tail=0.18, head=0.04) if tight else speech_span(y[int(lo * SR): int(hi * SR)], tail=0.2, head=0.08)
                    a, b = a + lo, min(len(y) / SR, b + lo)
                seg = _level(y[int(a * SR): int(b * SR)])
                if tight:   # only real dead air: shorter pauses inside a clip stay (each cut is a jump cut on screen)
                    keep_ix = (spare or {}).get(k, ())
                    seg, cut = squeeze(seg, longer=CLIP_PAUSE, spare=keep_ix)
                    if cut:
                        ix = [n for n in range(len(cut) + len(keep_ix)) if n not in keep_ix][:len(cut)]
                        cuts[k] = [(round(t + ct, 4), skip, n) for (ct, skip), n in zip(cut, ix)]
                words += _spread(r["line"], t, t + len(seg) / SR)
                said[k] = (str(clip), round(a, 3), round(t, 3))
            except Exception as e:  # noqa: BLE001 - that line keeps the Edge voice
                log(f"prepper host: clip sound not usable ({e}); Edge voice for: {r['line'][:60]}")
                seg = None
        if seg is None and (cloned or {}).get(r["line"]):
            try:
                y = _read(cloned[r["line"]])
                a, b = span(y)
                seg = _level(y[int(a * SR): int(b * SR)])
                if tight:
                    seg, _ = squeeze(seg)      # no picture to keep in step: just shorter pauses
                words += _spread(r["line"], t, t + len(seg) / SR)
            except Exception as e:  # noqa: BLE001
                log(f"prepper host: cloned line not usable ({e}); Edge voice for: {r['line'][:60]}")
                seg = None
        if seg is None:
            ev = pv.edge(r["line"], edge_voice, log=lambda m: None)
            y = _read(ev["path"])
            a = 0.0
            if tight:                        # trim the Edge piece's lead-in / tail too; its word times move with it
                a, b = span(y)
                y = y[int(a * SR): int(b * SR)]
            seg = _level(y)
            words += [{"word": w["word"], "start": round(w["start"] - a + t, 4), "end": round(w["end"] - a + t, 4)} for w in ev["words"]]
        parts += [seg, gap]
        t += (len(seg) + len(gap)) / SR
    y = np.concatenate(parts) if parts else np.zeros(SR, dtype=np.float32)
    _write(y, out)
    return {"path": str(out), "duration": len(y) / SR, "words": words, "said": said, "cuts": cuts}


def attach(spec, rows, said):
    """Host shots of a spoken row play its own clip from the moment its speech starts."""
    for s in spec["shots"]:
        k = s.get("row")
        if k in said and s["kind"] in SAY_KINDS:
            clip, at, row_t0 = said[k]
            s["talk"] = clip
            s["talk_at"] = round(max(0.0, at + (s["t0"] - row_t0)), 3)
            s["talk_loop"] = False
    return spec
