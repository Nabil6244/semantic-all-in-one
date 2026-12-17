"""An optional on-camera host for Hybrid Map (owner, 2026-12-02). Kept outside hybrid/ (a protected folder).

The host is a picture the user uploads for each video (Hybrid panel -> Host). With a picture set, Generate first:
  1. splits the script (Voiceover tab) into sentences; the host speaks the OPENING and the first lines of each CHAPTER,
  2. has Flow make one talking clip per host line from the picture (Flow's own voice, so the lips match),
  3. speaks every other sentence in that same voice (Chatterbox clone of the clips; Edge only if the clone is not set up),
  4. joins it all into ONE voiceover, which becomes the project's voiceover (the beat CSV is then read against it as usual),
and after the CSV is imported `apply` puts a full-screen host beat over each host line, cut exactly to its speech.

No picture = nothing here runs and Hybrid works exactly as before. The talking-clip, clone and voice-track code is
Prepper Host's (prepper_host.flow / flowvoice), shared, not copied.

CSV host rows (the usual way, from "Copy host CSV prompt"): a beat CSV row `row=host` whose `text` is the exact script words
the host says on camera. With such rows the host says those lines and only those; the rows are blanked before the Hybrid
importer reads the CSV (strip_host_rows). Without them the host's lines are picked as below.

Chapters: a line "Chapter 2 ...", "Part 3 ..." or a markdown "# ..." heading in the script starts a chapter (the heading is
not spoken). Without headings (the usual single paragraph), the beat CSV's "PART n" titles mark them; with neither, a
chapter about every CHAPTER_WORDS words. The host's own CSV prompt (hybrid_host_prompt.txt) asks for host rows and PART titles."""

from __future__ import annotations

import copy
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

# Flow's voices (Gemini TTS names on Flow's Voices tab) with who speaks them; the first is the default
VOICES = (("Algenib", "man"), ("Charon", "man"), ("Achird", "man"), ("Orus", "man"), ("Fenrir", "man"),
          ("Kore", "woman"), ("Aoede", "woman"), ("Leda", "woman"), ("Zephyr", "woman"), ("Sulafat", "woman"))
EDGE_FALLBACK = {"man": "en-US-AndrewNeural", "woman": "en-US-AvaNeural"}
HOST_MAX_WORDS = 12        # the most the host says in one appearance: ONE ~5 s Flow clip (at most 12 words)
# A 5 s host clip (owner, 2026-12-04): his line is short enough to be said inside 5 s, and the clip goes into the video as
# one whole 5 s window from where he starts talking (longer only if he is still talking), so no word of it is cut off.
HOST_CLIP_S = 5.0
HOST_LEAD_S = 0.15
HOST_TAIL_S = 0.3   # the piece ends this long after his last word (owner, 2026-12-09: "says it in 3 s but stays on for 5" -- no silent tail)
# Flow makes the host clip itself 5 s long: Omni 1.2 Flash has a Length slider (Veo is always 8 s). 5 s at 720p = 15 credits
# (Veo 8 s was 10); the owner chose it for its quality (2026-12-04).
HOST_FLOW_CLIP = {"seconds": 5, "model": "Omni 1.2 Flash"}
# His own picture, background and all (owner 2026-12-16): without a setting, Flow is told to keep the picture's background.
HOST_FLOW_CLIP_AS_IS = {**HOST_FLOW_CLIP, "keepBackground": True}
# One clip per appearance (owner, 2026-12-03): two Flow clips joined back to back jump (his pose and hands change at
# the join). Whatever is left of a longer host line is read by the narrator voice over the map / footage.
CLIPS_PER_APPEARANCE = 1
CHAPTER_WORDS = 650        # no headings: a new chapter (and a host appearance) about every 4-5 minutes of speech
LAST_CHAPTER_MIN = 250     # ...but never one this close to the end
CREDITS_PER_CLIP = 15       # one 5 s Omni 1.2 Flash clip at 720p (owner, 2026-12-04)
MIN_MOVE_S = 0.8          # a camera move shorter than this is not worth making
SETUP_DIR = "hybrid_host"
HOST_ID_SUFFIX = "_host"

_HEADING = re.compile(r"^\s*(?:#{1,6}\s+\S|(?:chapter|part)\s+(?:\d+|[ivxlc]+|one|two|three|four|five|six|seven|eight|nine|ten)\b)", re.I)


# ------------------------------------------------------------------ setup (per project)
def voice_who(name: str) -> str:
    return dict(VOICES).get(str(name or ""), "man")


def setup_path(state_dir) -> Path:
    return Path(state_dir) / SETUP_DIR / "host.json"


def load_setup(state_dir) -> Dict[str, Any]:
    """{"picture": path or "", "voice": Flow voice name, "setting": scene text or ""}; no picture = no host."""
    out = {"picture": "", "voice": VOICES[0][0], "setting": "", "my_voice": ""}
    if state_dir is None:
        return out
    try:
        out.update(json.loads(setup_path(state_dir).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    if out.get("picture") and not Path(out["picture"]).is_file():
        # the saved full path is from another computer (project copied) or an old folder: the picture itself is kept in
        # the project (save_setup copies it there), so find it there before deciding there is no host
        name = Path(str(out["picture"]).replace("\\", "/")).name
        d = Path(state_dir) / SETUP_DIR
        here = [p for p in ([d / name] if name else []) + sorted(d.glob("host.*")) if p.suffix.lower() != ".json" and p.is_file()]
        out["picture"] = str(here[0]) if here else ""
    elif not out.get("picture"):
        d = Path(state_dir) / SETUP_DIR      # a picture in the project but host.json lost or never written
        here = [p for p in sorted(d.glob("host.*")) if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")]
        if here:
            out["picture"] = str(here[0])
    return out


def save_setup(state_dir, *, picture: Optional[str] = None, voice: Optional[str] = None, clear: bool = False,
               setting: Optional[str] = None, my_voice: Optional[str] = None,
               voiceover_file: Optional[str] = None) -> Dict[str, Any]:
    """Remember the host for this project. A new picture is copied into the project, so the original file may move."""
    cur = load_setup(state_dir)
    d = Path(state_dir) / SETUP_DIR
    d.mkdir(parents=True, exist_ok=True)
    if clear:
        cur["picture"] = ""
        for old in d.glob("host.*"):            # gone for good: load_setup would otherwise find it in the folder again
            if old.suffix != ".json":
                old.unlink(missing_ok=True)
    elif picture:
        src = Path(picture)
        dst = d / f"host{src.suffix.lower() or '.png'}"
        if src.resolve() != dst.resolve():
            for old in d.glob("host.*"):
                if old.suffix != ".json":
                    old.unlink(missing_ok=True)
            shutil.copyfile(src, dst)
        cur["picture"] = str(dst)
    if voice:
        cur["voice"] = voice
    if my_voice is not None:                   # "" = Flow's voice; a saved cloned voice's name = his clips in that voice
        cur["my_voice"] = "" if my_voice == "Flow voice" else my_voice
    if voiceover_file is not None:             # the owner's own voiceover ('My voiceover file'), never the host-made one
        cur["voiceover_file"] = str(voiceover_file)
    if setting is not None:                    # where he sits ("" = the picture's own background)
        cur["setting"] = " ".join(str(setting).split())
    setup_path(state_dir).write_text(json.dumps(cur, indent=1), encoding="utf-8")
    return cur


def enabled(setup: Dict[str, Any]) -> bool:
    return bool(setup.get("picture")) and Path(setup["picture"]).is_file()


def _pic_hash(setup) -> str:
    return hashlib.sha1(Path(setup["picture"]).read_bytes()).hexdigest()[:12]


def _meta(setup) -> Dict[str, Any]:
    """A Prepper Host style host record for the shared clip / clone code (one folder per picture)."""
    from prepper_host import flow
    tag = _pic_hash(setup)
    d = flow.LIB / "hybrid_host" / tag
    d.mkdir(parents=True, exist_ok=True)
    voice = setup.get("voice") or VOICES[0][0]
    return {"name": f"hyhost_{tag}", "voice": voice, "voice_performance": "", "who": voice_who(voice), "dir": str(d), "tag": tag,
            "setting": (setup.get("setting") or "").strip()}


def refs(setup) -> List[str]:
    """The picture under a unique name (Flow's picker finds references by file name)."""
    from prepper_host import flow
    tag = _pic_hash(setup)
    src = Path(setup["picture"])
    dst = flow.LIB / "hybrid_host" / tag / f"hyhost_{tag}{src.suffix.lower() or '.png'}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not dst.is_file():
        shutil.copyfile(src, dst)
    return [str(dst)]


# ------------------------------------------------------------------ which lines the host says
def _norm(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", str(text or "").lower())


def chapter_starts_from_csv(text: str) -> List[str]:
    """The beat CSV's parts: the narration of each beat (after the first) that has a "PART n" / "CHAPTER n" title on it,
    the way the beat prompt marks a new part. These are where the host comes back."""
    import csv
    import io
    beats, parts = {}, []
    for r in csv.DictReader(io.StringIO(str(text or "").lstrip("\ufeff"))):
        kind, b = (r.get("row") or "").strip().lower(), (r.get("beat") or "").strip()
        if kind == "beat":
            beats.setdefault(b, (r.get("text") or "").strip())
        elif kind == "layer" and (r.get("type") or "").strip().lower() == "hud_title" \
                and re.match(r"\s*(part|chapter)\b", r.get("label") or "", re.I) and b not in parts:
            parts.append(b)
    order = list(beats)
    return [beats[b] for b in parts if b in beats and order.index(b) > 0 and beats[b]]


class Said(list):
    """The host's own words, from the beat CSV's `host` rows (host_lines_from_csv). Passed where `starts` goes: with it the
    host says exactly these lines and nothing is picked for him (no opening / chapter guessing)."""


def host_lines_from_csv(text: str) -> "Said":
    """The text of every `host` row of a beat CSV, in order: the words the host says on camera."""
    import csv
    import io
    out = Said()
    for r in csv.DictReader(io.StringIO(str(text or "").lstrip("\ufeff"))):
        if (r.get("row") or "").strip().lower() == "host" and (r.get("text") or "").strip():
            out.append(" ".join(r["text"].split()))
    return out


def strip_host_rows(text: str) -> str:
    """The beat CSV with its `host` rows blanked (the Hybrid importer does not know them). Blank, not removed, so the
    importer's "row N" in a problem still points at the right line of the file."""
    import csv
    import io
    rows = list(csv.reader(io.StringIO(str(text or "").lstrip("\ufeff"))))
    if not rows:
        return text
    head = [c.strip().lower() for c in rows[0]]
    if "row" not in head:
        return text
    col = head.index("row")
    hit = False
    for i, cells in enumerate(rows[1:], start=1):
        if col < len(cells) and cells[col].strip().lower() == "host":
            rows[i] = [""] * len(head)
            hit = True
    if not hit:
        return text
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(rows)
    return buf.getvalue()


def _said_index(sentence: str, said) -> Optional[int]:
    """Which of the host's CSV lines this sentence is (None: not his). The sentence's first 8 words inside a line, or a line
    (4+ words) that opens the sentence: a host row written as part of a longer sentence still gives him that sentence."""
    sw_all = _norm(sentence)
    sw = sw_all[:8]
    if not sw:
        return None
    for n, line in enumerate(said):
        hw = _norm(line)
        if any(hw[i:i + len(sw)] == sw for i in range(len(hw) - len(sw) + 1)):
            return n
        if len(hw) >= 4 and sw_all[:len(hw[:8])] == hw[:8]:
            return n
    return None


def _is_said(sentence: str, said) -> bool:
    return _said_index(sentence, said) is not None


def _split_script(script: str, starts=()):
    """[(sentence, starts_chapter)]: headings are dropped (not spoken) and mark the next sentence as a chapter start.
    `starts`: the narration that opens each part (chapter_starts_from_csv), used when the script has no headings."""
    from prepper_host import voice as pv
    out, mark = [], False
    for line in str(script or "").splitlines():
        s = line.strip()
        if not s:
            continue
        if _HEADING.match(s) and len(s.split()) <= 14:
            mark = bool(out)            # a heading before the first sentence is just the opening
            continue
        for sent in pv.sentences(s):
            out.append((sent, mark))
            mark = False
    if isinstance(starts, Said):                 # the CSV names the host's lines: no chapters are guessed
        return out
    if out and not any(m for _, m in out) and starts:   # no headings: the beat CSV's PART titles
        want = [_norm(x) for x in starts if _norm(x)]
        for i, (s, _) in enumerate(out):
            sw = _norm(s)[:6]
            if i and sw and any(w[:len(sw)] == sw for w in want):
                out[i] = (s, True)
    if out and not any(m for _, m in out):     # no headings, no parts: a chapter about every CHAPTER_WORDS words
        total = sum(len(s.split()) for s, _ in out)
        n, since = 0, 0
        for i, (s, _) in enumerate(out):
            if i and since >= CHAPTER_WORDS and total - n >= LAST_CHAPTER_MIN:
                out[i] = (s, True)
                since = 0
            n += len(s.split())
            since += len(s.split())
    return out


def script_from_beat_csv(text: str) -> str:
    """The narration of a beat CSV (its beat rows' text, in order): the script when the script box is empty."""
    import csv
    import io
    out = []
    for r in csv.DictReader(io.StringIO(str(text or "").lstrip("\ufeff"))):
        kind, t = (r.get("row") or "").strip().lower(), (r.get("text") or "").strip()
        if kind == "beat" and t:
            out.append(t)
        elif kind == "host" and t:
            # a host line the beats do not already say is spoken where its row stands (else the host never says it)
            hw = _norm(t)
            have = _norm(" ".join(out[-3:]))
            if hw and not any(have[i:i + len(hw)] == hw for i in range(len(have) - len(hw) + 1)):
                out.append(t)
    return " ".join(out)


def script_text(script: str, starts=()) -> str:
    """The words that are spoken (headings left out)."""
    return " ".join(s for s, _ in _split_script(script, starts))


def script_rows(script: str, starts=()) -> List[Dict[str, Any]]:
    """Voice rows in order: {"line", "say" (a host clip), "group" (host appearance number or None)}.
    The host takes the opening and each chapter's first sentences, up to HOST_MAX_WORDS (a longer first sentence is
    still his, cut into at most three clips)."""
    from prepper_host import flowvoice as fv
    sents = _split_script(script, starts)
    if isinstance(starts, Said) and starts:
        return _said_rows(sents, starts)
    rows: List[Dict[str, Any]] = []
    group = -1
    i = 0
    while i < len(sents):
        s, chapter = sents[i]
        if i == 0 or chapter:
            group += 1
            taken, words = [], 0
            while i < len(sents) and (not taken or (not sents[i][1] and words + len(sents[i][0].split()) <= HOST_MAX_WORDS)):
                taken.append(sents[i][0])
                words += len(sents[i][0].split())
                i += 1
            pieces = _one_clip(taken)
            said = " ".join(pieces).split()
            rest = " ".join(taken).split()[len(said):]
            rows += [{"line": p, "say": True, "group": group} for p in pieces]
            if rest:
                rows.append({"line": " ".join(rest), "say": False, "group": None})
            continue
        rows.append({"line": s, "say": False, "group": None})
        i += 1
    return rows


def _one_clip(sentences) -> List[str]:
    """What the host says in one appearance, as its clip line(s): whole sentences while they fit one clip (HOST_MAX_WORDS),
    else the first clip-sized piece of the first sentence. The rest is read by the narrator voice."""
    from prepper_host import flowvoice as fv
    out, n = [], 0
    for t in sentences:
        w = len(t.split())
        if out and n + w > HOST_MAX_WORDS:
            break
        if not out and w > HOST_MAX_WORDS:
            return fv.chunks(t, HOST_MAX_WORDS)[:CLIPS_PER_APPEARANCE]
        out.append(t)
        n += w
    return [" ".join(out)] if out else []


def _said_rows(sents, said) -> List[Dict[str, Any]]:
    """Voice rows when the CSV names the host's lines: each run of his sentences is one appearance (ONE clip;
    any more of it is read by the narrator voice)."""
    from prepper_host import flowvoice as fv
    rows: List[Dict[str, Any]] = []
    group, prev = -1, False
    run: List[str] = []

    def flush():
        if not run:
            return
        pieces = _one_clip(run)
        said_words = " ".join(pieces).split()
        rest = " ".join(run).split()[len(said_words):]
        rows.extend({"line": p, "say": True, "group": group} for p in pieces)
        if rest:
            rows.append({"line": " ".join(rest), "say": False, "group": None})
        run.clear()

    prev_n = None
    for s, chapter in sents:
        n = _said_index(s, said)
        his = n is not None
        # a new host row is a new appearance, even right after another one (owner 2026-12-16: three host rows in the CSV
        # came out as one host scene when two of them sat next to each other)
        if his and (not prev or chapter or n != prev_n):
            flush()
            group += 1
        if his:
            run.append(s)
        else:
            flush()
            rows.append({"line": s, "say": False, "group": None})
        prev, prev_n = his, n
    flush()
    return rows


def clip_key(meta, line: str) -> str:
    where = f"|set2|{meta['setting']}" if meta.get("setting") else ""   # a new setting = new clips; none = the keys as before
    return "hyhost_" + hashlib.sha1(f"{meta['tag']}|{meta['voice']}{where}|{line}".encode()).hexdigest()[:16]


def clip_prompt(meta, line: str) -> str:
    who = meta.get("who") or "man"
    he = "She" if who == "woman" else "He"
    # with a setting the reference IS the set picture (set_picture): the same room in every clip, so "exactly as in the
    # picture" holds for the background too. No camera gear is ever named (owner, 2026-12-02: "on a tripod" put a tripod in shot).
    look = f"The {who} from the reference picture, exactly as in the picture: the same face, hair, clothes and background. "
    return (f"Photorealistic video, static medium shot, the camera perfectly still. {look}{he} looks straight into the camera "
            f"and, starting at once, says clearly at a natural presenter pace, finishing within the 5 seconds: \"{line}\" "
            f"Then {he.lower()} stops talking, keeps looking into the camera and stays quiet. {he} speaks in the attached voice, {meta['voice']}. Small natural hand gestures. "
            "No cameras, tripods, microphones, lights on stands or any film equipment in the picture. "
            "No music, quiet room tone. No text, no subtitles, no logos.")


def set_key(meta) -> str:
    return "hyset_" + hashlib.sha1(f"{meta['tag']}|{meta['setting']}".encode()).hexdigest()[:16]


def set_prompt(meta) -> str:
    who = meta.get("who") or "man"
    him = "her" if who == "woman" else "him"
    return (f"Photorealistic photograph, landscape 16:9. The {who} from the reference picture, with exactly the same face, hair "
            f"and clothes, {meta['setting']}. Seen from the waist up, facing the camera, looking into the lens, the room clearly "
            f"visible behind {him}. Natural documentary-presenter look, soft realistic light. "
            "No cameras, tripods, microphones, lights on stands or any film equipment anywhere in the picture. No text, no logos.")


def set_picture(setup, fs=None, log=print, cancel=None) -> Optional[str]:
    """The host sitting in his setting, made ONCE by Flow from his picture and reused as the reference of every clip,
    so the room is the same in all of them. None without a setting (his own picture is the reference then)."""
    from prepper_host import flow
    meta = _meta(setup)
    if not meta.get("setting"):
        return None
    key = set_key(meta)
    have = flow.have(key)
    if not have and fs is not None and not (cancel and cancel()):
        log("[HYBRID] Host: Flow is making his set picture (him in the setting, once; every clip uses it)")
        got = fs.pictures({key: set_prompt(meta)}, refs=refs(setup), cancel=cancel)
        have = got.get(key)
    if not have:
        return None
    dst = Path(meta["dir"]) / f"{key}.png"      # unique name: Flow's picker finds references by file name
    if not dst.is_file():
        shutil.copyfile(have, dst)
    return str(dst)


def jobs(script: str, setup, starts=()) -> Dict[str, str]:
    meta = _meta(setup)
    return {clip_key(meta, r["line"]): clip_prompt(meta, r["line"]) for r in script_rows(script, starts) if r["say"]}


def missing(script: str, setup, starts=()) -> Dict[str, str]:
    """The host clips Flow still has to make (each ~CREDITS_PER_CLIP credits)."""
    from prepper_host import flow
    return {k: p for k, p in jobs(script, setup, starts).items() if not flow.have(k, "mp4")}


def run_key(script: str, setup, starts=()) -> str:
    """Same script + picture + voice -> the same host voiceover (Generate again reuses it)."""
    marks = "|".join(r["line"] for r in script_rows(script, starts) if r["say"])
    # the whole script too: the narrator lines are voiced in his clone, so a changed narration must not reuse the old voiceover
    # (owner, 2026-12-15: two new sentences were silently left out); the Flow clips are keyed by their own lines and are kept
    marks += "|s:" + hashlib.sha1(" ".join(str(script).split()).encode("utf-8")).hexdigest()[:12]
    where = f"|{setup.get('setting')}" if setup.get("setting") else ""
    mine = f"|my:{setup.get('my_voice')}" if setup.get("my_voice") else ""
    if setup.get("my_voice") == "My voiceover file" and setup.get("voiceover_file"):
        try:
            st = Path(setup["voiceover_file"]).stat()
            mine += f"|{Path(setup['voiceover_file']).name}|{st.st_size}|{st.st_mtime_ns}"
        except OSError:
            mine += "|no-file"
    return hashlib.sha1(f"{_pic_hash(setup)}|{setup.get('voice')}{where}{mine}|{script_text(script, starts)}|{marks}".encode()).hexdigest()[:16]


# ------------------------------------------------------------------ making the voice
def make_voice(script: str, setup, out_wav, *, log: Callable[[str], None] = print, cancel=None, use_flow: bool = True, starts=()) -> Dict[str, Any]:
    """Host clips (Flow) + the rest in the same voice -> one wav at out_wav. Returns the info `apply` needs:
    {"key", "voice", "groups": [{"t0", "pieces": [[clip, from, seconds]], "text"}]}."""
    from prepper_host import flow, flowvoice as fv, voice as pv
    rows = script_rows(script, starts)
    if not rows:
        raise RuntimeError("there is no script: paste the narration in the Voiceover tab's script box first")
    meta = _meta(setup)
    todo = missing(script, setup, starts)
    n_say = sum(1 for r in rows if r["say"])
    log(f"[HYBRID] Host: {n_say} host line(s) in {1 + max((r['group'] or 0) for r in rows if r['say'])} appearance(s), "
        f"{n_say - len(todo)} already made, {len(todo)} for Flow to make")
    if todo and use_flow and not (cancel and cancel()):
        try:
            with flow.Session(log=log) as fs:
                set_ref = set_picture(setup, fs, log=log, cancel=cancel) if meta.get("setting") else None
                if meta.get("setting") and not set_ref:
                    log("[HYBRID] Host: no set picture yet; his clips use his own picture's background this time")
                fs.clips(todo, refs=[set_ref] if set_ref else refs(setup), cancel=cancel, voice=fv.flow_voice(meta),
                         clip=HOST_FLOW_CLIP if set_ref else HOST_FLOW_CLIP_AS_IS)
        except Exception as e:  # noqa: BLE001 - a missing clip leaves its line to the narrator voice, without the host
            log(f"[HYBRID] Host: Flow trouble ({type(e).__name__}: {e}); lines without a clip are read without the host")
    clips = {k: flow.have(clip_key(meta, r["line"]), "mp4") for k, r in enumerate(rows) if r["say"]}
    clips = {k: v for k, v in clips.items() if v}
    for k in list(clips):                    # one 5 s window from where he starts talking: every word of his line is in it
        try:
            clips[k] = _speech_clip(clips[k], meta["dir"], rows[k]["line"])
        except Exception as e:  # noqa: BLE001
            log(f"[HYBRID] Host: could not cut a clip to its words ({e}); it is used whole")
    if n_say and not clips:
        log("[HYBRID] Host: Flow made no host clips; the video is voiced without the host (Generate again to retry)")
    cloned: Dict[str, Any] = {}
    file_vo = None
    if setup.get("my_voice") == fv.VOICEOVER_FILE:   # the owner's own voiceover stays the voice; his clips change into it
        src = setup.get("voiceover_file") or ""
        if src and Path(src).is_file():
            file_vo = pv.from_file(src, log=log)
        else:
            log("[HYBRID] Host: 'My voiceover file' is picked but no voiceover file is loaded; the host keeps Flow's voice")
    if file_vo is not None:
        clips, cloned, sample = fv.with_voiceover_file(rows, clips, file_vo, log=log, cancel=cancel)
    else:
        clips, sample = fv.host_voice(meta, clips, setup.get("my_voice"), log=log, cancel=cancel)   # Flow's or a saved clone
    if sample and file_vo is None:
        try:
            cloned = fv.clone_lines([r["line"] for k, r in enumerate(rows) if k not in clips], sample, log=log, cancel=cancel)
        except Exception as e:  # noqa: BLE001
            log(f"[HYBRID] Host: the voice clone is not available ({e}); the other lines use an Edge voice")
    elif clips and file_vo is None:
        log("[HYBRID] Host: too little host speech to copy his voice yet; the other lines use an Edge voice")
    vo = fv.build(rows, clips, EDGE_FALLBACK[meta["who"]], log=log, cloned=cloned, whole=True)
    Path(out_wav).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(vo["path"], out_wav)
    groups: Dict[int, Dict[str, Any]] = {}
    broken = set()
    for k, r in enumerate(rows):
        if not r["say"] or r["group"] in broken:
            continue
        g = r["group"]
        if k not in vo["said"]:          # no clip: the appearance stops here (the rest of it is read by the narrator)
            broken.add(g)
            continue
        clip, a, t = vo["said"][k]
        y = fv._read(clip)                # the whole window, as in the voice (build(whole=True))
        piece = [clip, 0.0, round(len(y) / fv.SR + pv.GAP, 3)]
        grp = groups.setdefault(g, {"t0": t, "pieces": [], "text": ""})
        grp["pieces"].append(piece)
        grp["text"] = (grp["text"] + " " + r["line"]).strip()
    info = {"key": run_key(script, setup, starts), "voice": str(out_wav), "groups": [groups[g] for g in sorted(groups)]}
    log(f"[HYBRID] Host: voiceover ready ({vo['duration']:.0f} s), host on screen {len(info['groups'])} time(s)")
    return info


def _speech_bounds(clip):
    """(start, end) seconds of what he actually says. Flow clips carry room noise only ~25 dB under his voice, so the
    shared speech finder (30 dB) took a 3 s line for 7 s (owner, 2026-12-02). The start is where his voice comes in
    (20 dB under its loudest); the end is Whisper's last word, else the last run of voice that lasts."""
    import numpy as np
    from prepper_host import flowvoice as fv
    y = fv._read(clip)
    sr, step = fv.SR, 0.02
    n = int(sr * step)
    fr = y[: len(y) // n * n].reshape(-1, n)
    if not len(fr):
        return 0.0, len(y) / sr
    db = 20 * np.log10(np.sqrt((fr ** 2).mean(axis=1)) + 1e-9)
    loud = db > db.max() - 20.0
    on = np.where(loud)[0]
    if not len(on):
        return 0.0, len(y) / sr
    runs, a = [], on[0]                         # runs of voice; a blip under 0.2 s is not speech
    for i, j in zip(on, list(on[1:]) + [None]):
        if j is None or j - i > 3:
            if (i - a + 1) * step >= 0.2:
                runs.append((a * step, (i + 1) * step))
            if j is not None:
                a = j
    if not runs:
        runs = [(on[0] * step, (on[-1] + 1) * step)]
    start = max(0.0, runs[0][0] - 0.08)
    end = runs[-1][1]
    try:
        import whisper_backend as wb
        segs, _ = wb.transcribe(str(clip), "base.en", log=lambda m: None)
        words = [w for sg in segs for w in (getattr(sg, "words", None) or [])]
        if words:
            last = float(words[-1].end) + 0.25
            end = max([r[1] for r in runs if r[1] <= last + 0.15] or [last])
    except Exception:  # noqa: BLE001 - no Whisper: the voice runs decide
        pass
    return round(start, 3), round(min(len(y) / sr, end + 0.12), 3)


def _clip_window(a: float, b: float, length: float, floor: float = 0.0, ceil: Optional[float] = None) -> tuple:
    """(start, end) of the piece used in the video: from just before he starts talking to just after his last word (HOST_TAIL_S),
    so the picture and the voice move on as his sentence ends -- never a silent tail to fill the 5 s clip (owner, 2026-12-09);
    never past the clip's end. floor / ceil: where other words he says before / after his line end / start; the window never reaches them."""
    lo = floor + 0.02 if floor > 0 else 0.0
    start = max(lo, a - HOST_LEAD_S)
    end = b + HOST_TAIL_S
    if ceil is not None:
        end = min(end, max(b + 0.04, ceil - 0.03))
    end = min(end, length)
    return round(start, 3), round(max(end, min(length, start + 0.5)), 3)


def _speech_clip(clip, folder, line: str = "") -> str:
    """The clip's window around his words (picture and sound), kept beside the host's other files. With `line`, any
    words Flow had him say before / after his own line stay out of the window (owner, 2026-12-07: the host repeated the
    narration that came just before his clip)."""
    out = Path(folder) / f"{Path(clip).stem}_w{'_l' if line else ''}.mp4"   # (_w: the speech window; the old _5s pieces kept a silent tail)
    if out.is_file() and out.stat().st_size > 0:
        return str(out)
    from prepper_host import flowvoice as fv
    a, b = _speech_bounds(clip)
    floor, ceil = 0.0, None
    lb = fv.line_bounds(clip, line) if line else None
    if lb:
        la, lb_end, floor, ceil = lb
        if floor > 0:
            a = max(a, la - 0.08, floor + 0.02)
        if ceil is not None:
            b = min(b, max(lb_end + 0.12, a + 0.3))
    a, b = _clip_window(a, b, len(fv._read(clip)) / fv.SR, floor=floor, ceil=ceil)
    tmp = out.with_name(out.stem + ".part.mp4")
    cmd = ["ffmpeg", "-nostdin", "-y", "-v", "error", "-ss", f"{a:.3f}", "-i", str(clip), "-t", f"{b - a:.3f}", "-c:v", "libx264",
           "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", str(tmp)]
    # an 8 s clip cuts in under a second; one run inside the app sat idle for minutes (2026-12-02), so a short limit and a retry
    for attempt in range(2):
        try:
            subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=45)
            tmp.replace(out)
            return str(out)
        except subprocess.TimeoutExpired:
            if attempt:
                raise
    return str(out)


def save_info(state_dir, info) -> None:
    p = Path(state_dir) / SETUP_DIR / "made.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(info, indent=1), encoding="utf-8")


def load_info(state_dir) -> Optional[Dict[str, Any]]:
    try:
        return json.loads((Path(state_dir) / SETUP_DIR / "made.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None


def ready(state_dir, script: str, setup, voiceover, starts=()) -> bool:
    """The host voiceover for this script/picture/voice is made and is the project's voiceover."""
    info = load_info(state_dir)
    return bool(info and info.get("key") == run_key(script, setup, starts) and voiceover
                and Path(str(voiceover)).resolve() == Path(info.get("voice", "")).resolve() and Path(info["voice"]).is_file())


# ------------------------------------------------------------------ host beats in the plan
def _host_mp4(pieces, lead: float, tail: float, out: Path) -> Path:
    """The host's pieces joined into one silent clip: `lead` s of his first frame before (the dissolve in), then each
    piece's speech, then `tail` s of his last frame (the dissolve out). His lips land on the voiceover's words."""
    # reused only when it was made from these same pieces: a name can stay the same while his pieces change (owner, 2026-12-09: the pieces
    # were cut to his last word, the voice followed, but the film kept the old 5 s copies under the same name -- his lips out of sync)
    stamp = out.with_name(out.name + ".src")
    src = json.dumps([[str(c), round(float(a), 3), round(float(d), 3), (Path(c).stat().st_mtime if Path(c).is_file() else 0)] for c, a, d in pieces]
                     + [round(lead, 3), round(tail, 3)])
    if out.is_file() and out.stat().st_size > 0 and stamp.is_file() and stamp.read_text() == src:
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-nostdin", "-y", "-v", "error"]
    for clip, a, dur in pieces:
        cmd += ["-ss", f"{float(a):.3f}", "-t", f"{float(dur):.3f}", "-i", str(clip)]
    n = len(pieces)
    chain = "".join(f"[{i}:v]fps=30,scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,setsar=1[v{i}];" for i in range(n))
    chain += "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[c];"
    chain += f"[c]tpad=start_duration={lead:.3f}:start_mode=clone:stop_duration={tail:.3f}:stop_mode=clone[out]"
    cmd += ["-filter_complex", chain, "-map", "[out]", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            "-pix_fmt", "yuv420p", str(out)]
    subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL, capture_output=True, timeout=600)
    stamp.write_text(src)
    return out


def _shift_start(b, t: float, clear: float = 0.3, after_split: bool = False) -> None:
    """Beat b now starts at t: layers and cards timed earlier appear at t. Of the camera moves that would have happened
    under the host only the last one stays (moved clear of the dissolve), so the map still ends up where it should;
    a split copy drops them (its first half already made them)."""
    b.start = round(t, 3)
    for l in b.layers:
        if l.t < t:
            l.t = round(t, 3)
    for s in b.cards:
        if s.t is not None and s.t < t:
            s.t = round(t, 3)
    early = [c for c in b.camera if c.action != "start" and c.t < t + clear]
    late = [c for c in b.camera if c.action == "start" or c.t >= t + clear]
    if early and not after_split:
        last = early[-1]
        last.t = round(t + clear, 3)
        late = [c for c in late if c.action == "start"] + [last] + [c for c in late if c.action != "start"]
    b.camera = late
    _fit_camera(b, clear)


def _fit_camera(b, clear: float) -> None:
    """Camera moves stay inside the part of the beat clear of dissolves: a move that runs over is shortened (it still
    gets there, a little faster); one with less than MIN_MOVE_S left goes and the map simply holds."""
    keep = []
    for c in b.camera:
        if c.action == "start":
            keep.append(c)
            continue
        lo, hi = b.start + clear, b.end - clear
        if c.t < lo:
            c.t = round(lo, 3)
        room = hi - c.t
        if c.dur is not None and float(c.dur) > room:
            if room < MIN_MOVE_S:
                continue
            c.dur = round(room, 3)
        elif c.dur is None and room < MIN_MOVE_S:
            continue
        keep.append(c)
    b.camera = keep


def _cut_end(b, t: float, clear: float = 0.3) -> None:
    """Beat b now ends at t: anything that would start after it is dropped."""
    b.end = round(t, 3)
    b.layers = [l for l in b.layers if l.t < t - 0.3]
    b.camera = [c for c in b.camera if c.action == "start" or c.t < t - 0.3]
    _fit_camera(b, clear)
    if b.support is not None and b.support.t is not None and b.support.t >= t - 0.3:
        b.support = None
    b.more_cards = [s for s in b.more_cards if s.t is None or s.t < t - 0.3]
    _settle_cards(b)


def _settle_cards(b) -> None:
    """A map_footage piece left without its supporting card (its cards all come later, or were shown before the host):
    the next card takes the support slot, and with none left the piece is a plain map beat (2026-12-02 Ohio: a split
    beat stopped the render with "needs a supporting card")."""
    if b.mode != "map_footage" or b.support is not None:
        return
    if b.more_cards:
        b.support, b.more_cards = b.more_cards[0], b.more_cards[1:]
    else:
        b.mode = "map"


def apply(plan, info, out_dir, *, min_beat: float = 2.0) -> List[str]:
    """Put a full-screen host beat over each host appearance (times from the host voiceover). Beats it overlaps are cut
    around it, a beat that spans it is split in two, a sliver shorter than min_beat (a flash of map) goes. Returns what was done."""
    from hybrid.plan import EPS, Beat, Clip
    notes: List[str] = []
    if not info or not info.get("groups"):
        return notes
    plan.beats = [b for b in plan.beats if not b.id.endswith(HOST_ID_SUFFIX)]   # a second apply starts clean
    start_step = next((copy.deepcopy(c) for b in plan.beats for c in b.camera if c.action == "start"), None)
    half = float(plan.setting("dissolve_s")) / 2 if plan.setting("dissolve_centered") else 0.0
    clear = float(plan.setting("dissolve_s")) / 2 + 0.05     # the camera never moves under a dissolve
    for n, g in enumerate(info["groups"], 1):
        t0 = max(0.0, float(g["t0"]))
        t1 = min(plan.duration, t0 + sum(float(p[2]) for p in g["pieces"]))
        if t1 - t0 < 1.5:
            continue
        beats = []
        for b in plan.beats:
            if b.end <= t0 + EPS or b.start >= t1 - EPS:
                beats.append(b)
                continue
            if b.start < t0 - EPS and b.end > t1 + EPS:          # spans the host: split
                right = copy.deepcopy(b)
                right.id = f"{b.id}b"
                _cut_end(b, t0, clear)
                moved = any(c.action != "start" for c in b.camera)   # the first half still makes the move: the copy need not
                if right.support is not None and right.support.t is not None and right.support.t < t0 - 0.3:
                    right.support = None                                # shown in the first half: not again after the host
                right.more_cards = [s for s in right.more_cards if s.t is None or s.t >= t0 - 0.3]
                _settle_cards(right)
                _shift_start(right, t1, clear, after_split=moved)
                beats += [b, right]
            elif b.start < t0 - EPS:
                _cut_end(b, t0, clear)
                beats.append(b)
            elif b.end > t1 + EPS:
                _shift_start(b, t1, clear)
                beats.append(b)
            # else: wholly under the host, gone
        host_at = next((i for i, b in enumerate(beats) if b.start >= t0 - EPS), len(beats))
        lead = half if t0 > EPS else 0.0
        tail = (half if t1 < plan.duration - EPS else 0.0) + 0.1
        mp4 = Path(out_dir) / f"host_{info.get('key', 'x')}_{n:02d}.mp4"
        _host_mp4(g["pieces"], lead, tail, mp4)
        # keep_overlays: his footage is not "cover_ui" footage, so the narration's number graphics never land on his face
        host = Beat(id=f"h{n}{HOST_ID_SUFFIX}", mode="footage", start=round(t0, 3), end=round(t1, 3), purpose="host on camera",
                    narration=g.get("text", ""), clips=[Clip(asset=str(mp4), dur=round(t1 - t0 + lead + tail, 3), reason="the host talking to camera")],
                    footage_intent="the host speaks to the viewer", keep_overlays=True, chapter=(beats[host_at].chapter if host_at < len(beats) else 0))
        beats.insert(host_at, host)
        plan.beats = _tidy(beats, min_beat)
        notes.append(f"host on camera {t0:.1f}-{t1:.1f}s: {g.get('text', '')[:60]}")
    _one_start(plan, start_step)
    for i, b in enumerate(plan.beats):        # a beat beside the host now meets a dissolve it may not have had
        near = [x for x in plan.beats[max(0, i - 1):i + 2] if x is not b]
        if b.mode != "footage" and any(x.id.endswith(HOST_ID_SUFFIX) for x in near):
            _fit_camera(b, clear)
    return notes


def _one_start(plan, start_step) -> None:
    """The map has exactly one camera 'start': a split copy loses its duplicate, a beat hidden by the host hands it on."""
    seen = False
    for b in plan.beats:
        keep = []
        for c in b.camera:
            if c.action == "start":
                if seen:
                    continue
                seen = True
            keep.append(c)
        b.camera = keep
    if not seen and start_step is not None:
        first_map = next((b for b in plan.beats if b.mode != "footage"), None)
        if first_map is not None:
            first_map.camera.insert(0, start_step)


def _tidy(beats, min_beat):
    """Slivers left by the cuts go: the neighbour that is not the host takes their time (a host beat never moves)."""
    out = list(beats)
    i = 0
    while i < len(out):
        b = out[i]
        if b.id.endswith(HOST_ID_SUFFIX) or b.end - b.start >= min_beat:
            i += 1
            continue
        prev = out[i - 1] if i else None
        nxt = out[i + 1] if i + 1 < len(out) else None
        if prev is not None and not prev.id.endswith(HOST_ID_SUFFIX):
            prev.end = b.end
        elif nxt is not None and not nxt.id.endswith(HOST_ID_SUFFIX):
            nxt.start = b.start
        else:
            i += 1
            continue
        del out[i]
    return out
