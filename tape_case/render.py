"""case.json -> one 1920x1080 film. Each segment becomes its own file (cached by content), then they are joined.

    python -m tape_case.render transcript TAPE.mp4            words + a readable page for the script writer
    python -m tape_case.render check  case.json
    python -m tape_case.render film   case.json [--only 1-8] [--draft]
    python -m tape_case.render extras case.json               thumbnail + YouTube text
"""
from __future__ import annotations

import argparse
import asyncio
import concurrent.futures as cf
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

from tape_case import case as C
from tape_case import look as L

FPS, SR = 30, 48000
VOICE = ("en-US-AndrewNeural", "-4%", "-3Hz")
LUFS = -15.0


def run(cmd: list, timeout: int = 7200) -> str:
    p = subprocess.run([str(x) for x in cmd], capture_output=True, text=True, timeout=timeout)
    if p.returncode:
        raise RuntimeError(p.stderr[-1200:])
    return p.stdout + p.stderr


def duration(path) -> float:
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path]).strip())


def loudness(path, a: float = 0, d: float = 0) -> float:
    cut = ["-ss", a, "-t", d] if d else []
    m = re.findall(r"I:\s*(-?[\d.]+) LUFS", run(["ffmpeg", "-hide_banner", *cut, "-i", path, "-vn", "-af", "ebur128", "-f", "null", "-"]))
    return float(m[-1]) if m else -70.0


def transcript(path: Path) -> Path:
    import whisper_backend
    segs, _ = whisper_backend.transcribe(str(path), "small", language="en", vad_filter=True, condition_on_previous_text=False)
    words, page = [], []
    for s in segs:
        ws = [{"w": w.word.strip(), "s": round(w.start, 2), "e": round(w.end, 2)} for w in s.words or [] if w.word.strip()]
        words += ws
        if ws:
            page.append(f"[{ws[0]['s']:.1f}-{ws[-1]['e']:.1f}] " + " ".join(w["w"] for w in ws))
    out = path.with_suffix(".words.json")
    out.write_text(json.dumps({"words": words}))
    path.with_suffix(".transcript.txt").write_text("\n".join(page))
    return out


def speak(text: str, work: Path) -> tuple:
    """(audio, words): the narrator, with the time of every word from the voice service itself."""
    key = hashlib.md5((text + str(VOICE)).encode()).hexdigest()[:12]
    mp3, js = work / f"say_{key}.mp3", work / f"say_{key}.json"
    if not js.exists():
        import edge_tts

        async def go():
            words = []
            with open(mp3, "wb") as f:
                async for ch in edge_tts.Communicate(text, VOICE[0], rate=VOICE[1], pitch=VOICE[2], boundary="WordBoundary").stream():
                    if ch["type"] == "audio":
                        f.write(ch["data"])
                    elif ch["type"] == "WordBoundary":
                        words.append({"w": ch["text"], "s": ch["offset"] / 1e7, "e": (ch["offset"] + ch["duration"]) / 1e7})
            return words
        for k in range(3):
            try:
                words = asyncio.run(go())
                break
            except Exception as exc:  # noqa: BLE001 - the free service drops a request now and then
                if k == 2:
                    raise RuntimeError(f"the narrator voice failed: {exc}") from exc
        js.write_text(json.dumps(spell(text, words)))
    return mp3, json.loads(js.read_text())


def spell(text: str, words: list) -> list:
    """The script's own spelling and punctuation on the voice's times."""
    toks = text.split()
    out, i = [], 0
    for w in words:
        key = "".join(C.norm(w["w"]))
        j = next((j for j in range(i, min(i + 6, len(toks))) if key and key in "".join(C.norm(toks[j]))), None)
        if j is None:
            continue
        if j > i and out:
            out[-1]["w"] += " " + " ".join(toks[i:j])
        out.append({**w, "w": toks[j]}) if j >= i else None
        i = j + 1
    if out and i < len(toks):
        out[-1]["w"] += " " + " ".join(toks[i:])
    return out


def phrases(words: list, limit: int = 40) -> list:
    """Caption lines. A sentence longer than `limit` characters is cut into even parts, so no word is left alone."""
    runs, cur = [], []
    for w in words:
        if cur and (w["s"] - cur[-1]["e"] > 0.9 or cur[-1]["w"][-1:] in ".?!" or w.get("who") != cur[-1].get("who")):
            runs.append(cur)
            cur = []
        cur.append(w)
    out = []
    for r in runs + ([cur] if cur else []):
        size = len(" ".join(w["w"] for w in r))
        want = size / -(-size // limit)
        line = []
        for w in r:
            if line and len(" ".join(x["w"] for x in line)) + len(w["w"]) / 2 >= want:
                out.append(line)
                line = []
            line.append(w)
        if len(line) == 1 and out and out[-1][-1] is r[len(r) - 2] and len(r) > 2:
            out[-1] += line
        else:
            out.append(line)
    return out


def overlay(work: Path, dur: float, words: list, narrator: bool, notes: list, source: str = "", chap: dict | None = None,
            card: dict | None = None, clock: dict | None = None) -> Path:
    """The drawn layer as a list of still pictures with their durations: one per change, so it is quick to make."""
    ps = phrases(words)
    ends = [min(p[-1]["e"] + 0.35, ps[i + 1][0]["s"] if i + 1 < len(ps) else dur, dur) for i, p in enumerate(ps)]
    n = L.card_lines(card) if card else 0
    speech = words[-1]["e"] if words else dur
    shows = [min(dur, (card.get("at") or [])[i] if i < len(card.get("at") or []) else 0.25 + i * max(0.6, speech * 0.75 / n)) for i in range(n)] if card else []
    T = {0.0, dur, *shows}
    for p, e in zip(ps, ends):
        T |= {w["s"] for w in p} | {e} if not narrator else {p[0]["s"], e}
    for x in notes:
        T |= {x["at"], x["at"] + x.get("for", 4)}
    if chap:
        T |= {0.3, min(dur, 3.8)}
    if clock:
        T |= set(range(int(dur) + 1))
    T = sorted({round(t * FPS) / FPS for t in T if 0 <= t <= dur})
    key = hashlib.md5(json.dumps([dur, words, notes, source, chap, card, clock, narrator, Path(L.__file__).read_text()], sort_keys=True).encode()).hexdigest()[:12]
    d = work / f"ov_{key}"
    d.mkdir(exist_ok=True)
    lst = []
    for k, (a, b) in enumerate(zip(T, T[1:])):
        t = (a + b) / 2
        img = Image.new("RGBA", (L.W, L.H), (0, 0, 0, 0))
        dr = ImageDraw.Draw(img)
        if card and shows and t >= shows[0]:
            L.card(img, card, sum(t >= s for s in shows))
        elif chap and 0.3 <= t < 3.8:
            L.chapter(dr, chap["n"], chap["name"])
        for x in notes:
            if x["at"] <= t < x["at"] + x.get("for", 4):
                L.tag(dr, x["text"], x.get("type", "fact"))
        if clock:
            L.clock(dr, clock["start"] + a, clock["label"])
        if source:
            L.source_line(dr, source)
        for p, e in zip(ps, ends):
            if p[0]["s"] <= t < e:
                now = max((i for i, w in enumerate(p) if w["s"] <= t), default=0)
                L.caption(dr, [w["w"] for w in p], now, p[0].get("who", ""), narrator)
        f = d / f"{k:05d}.png"
        img.save(f, compress_level=1)
        lst.append(f"file '{f}'\nduration {b - a:.4f}")
    lst.append(f"file '{f}'")
    (d / "list.txt").write_text("\n".join(lst))
    return d / "list.txt"


def venc(draft: bool) -> list:
    v = ["-c:v", "libx264", "-crf", "16", "-preset", "veryfast" if draft else "slow"]
    return [*v, "-pix_fmt", "yuv420p", "-r", FPS, "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "pcm_s16le", "-ar", SR, "-ac", 2]


def frame_expr(zoom, dark: bool = False) -> str:
    fit = f"scale={L.W}:{L.H}:force_original_aspect_ratio=decrease:flags=lanczos,pad={L.W}:{L.H}:(ow-iw)/2:(oh-ih)/2:color=0x0B0E12,setsar=1"
    if zoom:
        cx, cy, z = zoom
        fit += f",crop=w=iw/{z}:h=ih/{z}:x='clip(iw*{cx}-ow/2,0,iw-ow)':y='clip(ih*{cy}-oh/2,0,ih-oh)',scale={L.W}:{L.H}:flags=lanczos"
    return fit + (",eq=brightness=-0.10:saturation=0.75,vignette=PI/3.6" if dark else "")


def tape_piece(c: dict, seg: dict, a: float, b: float, gain: float, work: Path, out: Path, draft: bool) -> None:
    src = c["sources"][seg["src"]]
    N = max(1, round((b - a) * FPS))
    dur = N / FPS
    words = [{**w, "s": max(0, w["s"] - a), "e": min(dur, w["e"] - a), "who": C.speaker(src, w["s"])} for w in C.words_in(src, a, b)]
    for w in words:
        if any(x <= w["s"] + a and w["e"] + a <= y for x, y in seg.get("mute", [])):
            w["w"] = "[removed]"
    notes = [{**n, "at": n["at"] - a} for n in seg.get("notes") or [] if a <= n["at"] < b]
    ck = seg.get("clock")
    pic = seg.get("picture") if src.get("audio_only") else None      # a sound-only interview can run over another tape's silent picture
    shown = c["sources"][pic["src"]] if pic else {}
    label = f"SOUND: {src.get('who', 'interview')}   PICTURE: {shown.get('label', '')}" if pic else "" if src.get("audio_only") else src.get("label", "")
    ov = overlay(work, dur, words, False, notes, label, clock={"start": a - ck["zero"], "label": ck["label"]} if ck else None)
    mute = "".join(f",volume=0:enable='between(t,{x - a:.3f},{y - a:.3f})'" for x, y in seg.get("mute", []))
    af = f"[0:a]aresample={SR},volume={gain:.2f}dB{mute},alimiter=limit=0.84:level=0,afade=t=in:d=0.02,afade=t=out:st={max(0, dur - 0.02):.3f}:d=0.02,apad,atrim=0:{dur:.4f}"
    cmd = ["ffmpeg", "-y", "-v", "error", "-ss", f"{a:.3f}", "-t", f"{dur + 0.2:.3f}", "-i", src["file"], "-f", "concat", "-safe", 0, "-i", ov]
    last = "[v0]"
    if pic:
        at = pic["at"] + sum(y - x for x, y in C.spans(seg) if y <= a)
        cmd += ["-ss", f"{at:.3f}", "-t", f"{dur + 0.2:.3f}", "-i", shown["file"]]
        vf = (f"{af},asplit[a][w];[w]volume=6dB,showwaves=s=380x76:mode=cline:rate={FPS}:colors=white:draw=full,format=gray,split[wa][wm];"
              f"[wa]drawbox=c=white:t=fill,format=rgb24,lutrgb=r=245:g=184:b=46[wc];[wc][wm]alphamerge[wv];"
              f"[2:v]fps={FPS},{frame_expr(pic.get('zoom'))},eq=brightness=-0.03:saturation=0.85,drawbox=x=1450:y=112:w=420:h=96:color=0x0E1116@0.85:t=fill[pv];"
              f"[pv][wv]overlay=1470:122:eof_action=pass,format=yuv420p[v0]")
    elif src.get("audio_only"):
        plate = work / f"plate_{hashlib.md5((src.get('label', '') + src.get('who', '')).encode()).hexdigest()[:8]}.png"
        L.tape_plate(src.get("label", ""), src.get("who", "Interview")).save(plate)
        cmd += ["-loop", 1, "-framerate", FPS, "-i", plate]
        vf = (f"{af},asplit[a][w];[w]volume=6dB,showwaves=s=1300x220:mode=cline:rate={FPS}:colors=white:draw=full,format=gray,split[wa][wm];"
              f"[wa]drawbox=c=white:t=fill,format=rgb24,lutrgb=r=245:g=184:b=46[wc];[wc][wm]alphamerge[wv];[2:v][wv]overlay=310:510:eof_action=pass,format=yuv420p[v0]")
    else:
        vf = f"{af}[a];[0:v]fps={FPS},{frame_expr(seg.get('zoom'))}[v0]"
        for k, (x, y, w, h, t0, t1) in enumerate(z for z in seg.get("hide", []) if z[4] < b and z[5] > a):
            box = f"{int(x * L.W) // 2 * 2}:{int(y * L.H) // 2 * 2}"
            size = f"{int(w * L.W) // 2 * 2}:{int(h * L.H) // 2 * 2}"
            vf += (f";{last}split[p{k}][q{k}];[q{k}]crop={size}:{box},scale=8:8,scale={size}:flags=bilinear[r{k}];"
                   f"[p{k}][r{k}]overlay={box}:enable='between(t,{t0 - a:.2f},{t1 - a:.2f})'[h{k}]")
            last = f"[h{k}]"
    vf += f";{last}tpad=stop_mode=clone:stop_duration=1[vv];[1:v]fps={FPS},format=rgba[o];[vv][o]overlay=0:0:eof_action=repeat[v]"
    run([*cmd, "-filter_complex", vf, "-map", "[v]", "-map", "[a]", "-frames:v", N, *venc(draft), out])


def say_piece(c: dict, seg: dict, work: Path, out: Path, draft: bool) -> None:
    """The narrator: the tape goes silent, dark and close; it cuts closer half way. A card may sit on top."""
    mp3, words = speak(seg["text"], work)
    lead, tail = 0.35, 0.45
    N = round((lead + (words[-1]["e"] if words else duration(mp3)) + tail) * FPS)
    dur = N / FPS
    words = [{**w, "s": w["s"] + lead, "e": w["e"] + lead} for w in words]
    ov = overlay(work, dur, words, True, seg.get("notes") or [], chap=seg.get("chapter"), card=seg.get("card"))
    o = seg.get("over") or {}
    src = c["sources"].get(o.get("src", ""), {})
    cmd = ["ffmpeg", "-y", "-v", "error"]
    if src and not src.get("audio_only"):
        cx, cy, z = o.get("face") or (0.5, 0.45, 1.5)
        cmd += ["-ss", f"{o.get('at', 0):.3f}", "-t", f"{dur + 0.2:.3f}", "-i", src["file"]]
        half = dur / 2
        vf = (f"[0:v]fps={FPS},split[x][y];[x]{frame_expr((cx, cy, z), True)}[p];[y]{frame_expr((cx, cy, z * 1.35), True)}[q];"
              f"[p][q]overlay=enable='gte(t,{half:.2f})'[b0];[b0]tpad=stop_mode=clone:stop_duration=30")
        if seg.get("card"):
            vf += ",boxblur=14:2,eq=brightness=-0.06"
    else:
        cmd += ["-f", "lavfi", "-i", f"color=c=0x0B0E12:s={L.W}x{L.H}:r={FPS}:d={dur + 1:.2f}"]
        vf = "[0:v]vignette=PI/4"
    gain = LUFS - loudness(mp3)
    vf += (f"[vv];[1:v]fps={FPS},format=rgba[o];[vv][o]overlay=0:0:eof_action=repeat[v];"
           f"[2:a]aresample={SR},volume={gain:.2f}dB,alimiter=limit=0.84:level=0,adelay={int(lead * 1000)}:all=1,apad,atrim=0:{dur:.4f}[a]")
    run([*cmd, "-f", "concat", "-safe", 0, "-i", ov, "-i", mp3, "-filter_complex", vf, "-map", "[v]", "-map", "[a]", "-frames:v", N, *venc(draft), out])


def film(c: dict, out: Path, only=None, draft: bool = False, log=print) -> list:
    """Renders and joins. Returns [(segment number, start, chapter name)] for the YouTube chapters."""
    work = c["_dir"] / "work"
    work.mkdir(exist_ok=True)
    used = {s["src"] for s in c["segments"] if s["kind"] == "tape"}
    gains = {}
    for k in used:
        g = work / f"gain_{hashlib.md5(c['sources'][k]['file'].encode()).hexdigest()[:8]}_{Path(c['sources'][k]['file']).stat().st_size}.txt"
        if not g.exists():
            g.write_text(str(max(-20.0, min(20.0, LUFS - loudness(c["sources"][k]["file"])))))
        gains[k] = float(g.read_text())
    code = "".join((Path(__file__).parent / f).read_text() for f in ("render.py", "look.py"))
    jobs = []
    for i, s in enumerate(c["segments"], 1):
        if only and not only[0] <= i <= only[1]:
            continue
        for j, sp in enumerate(C.spans(s) if s["kind"] == "tape" else [None]):
            src = {k: v for k, v in c["sources"].get(s.get("src") or (s.get("over") or {}).get("src", ""), {}).items() if k != "words"}
            ws = C.words_in(c["sources"][s["src"]], *sp) if sp else 0
            key = hashlib.md5(json.dumps([s, sp, src, ws, gains.get(s.get("src")), draft, code], sort_keys=True, default=str).encode()).hexdigest()[:14]
            jobs.append((i, s, sp, work / f"seg_{key}.mkv"))

    def one(job):
        i, s, sp, f = job
        if not f.exists():
            tmp = f.with_suffix(".part.mkv")
            tape_piece(c, s, *sp, gains[s["src"]], work, tmp, draft) if sp else say_piece(c, s, work, tmp, draft)
            tmp.replace(f)
        log(f"  segment {i} ready")
    with cf.ThreadPoolExecutor(3) as ex:
        list(ex.map(one, jobs))
    at, marks = 0.0, []
    for i, s, _sp, f in jobs:
        if s.get("chapter"):
            marks.append((i, at, s["chapter"]["name"]))
        at += duration(f)
    (work / "join.txt").write_text("".join(f"file '{f}'\n" for *_, f in jobs))
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", 0, "-i", work / "join.txt", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])
    (work / "chapters.json").write_text(json.dumps(marks))
    return marks


def stamp(t: float) -> str:
    t = int(t)
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60:02d}:{t % 60:02d}"


def youtube_text(c: dict, marks: list) -> str:
    y = c.get("youtube", {})
    parts = [c["title"], "", y.get("story", ""), "", "This film uses the original recording with our own narration, captions and notes.",
             "", y.get("question", ""), "", "CHAPTERS", "00:00 The tape"] + [f"{stamp(t)} {n}" for _, t, n in marks if t >= 10]
    parts += ["", "CASE OUTCOME"] + [f"- {o['text']}" for o in c["outcome"]]
    parts += ["", "RECORDS USED"] + [f"- {r}" for r in c["records"]] + [f"- {o['source']}" for o in c["outcome"]]
    parts += ["", "People shown are described as the records describe them. An allegation is not a finding.", "", " ".join(y.get("hashtags", []))]
    return "\n".join(parts)


def extras(c: dict, log=print) -> None:
    out, th = c["_dir"], c.get("thumbnail")
    marks = json.loads((out / "work" / "chapters.json").read_text()) if (out / "work" / "chapters.json").exists() else []
    (out / "youtube.txt").write_text(youtube_text(c, marks))
    if th:
        fr = out / "work" / "thumb_frame.png"
        run(["ffmpeg", "-y", "-v", "error", "-ss", th["at"], "-i", c["sources"][th["src"]]["file"], "-frames:v", 1, fr])
        L.thumbnail(fr, th["words"], th.get("red", ""), out / "thumbnail.jpg", th.get("side", "right"), th.get("face"))
    log(f"wrote {out / 'youtube.txt'}" + (" and thumbnail.jpg" if th else ""))


def main() -> int:
    ap = argparse.ArgumentParser(prog="tape_case")
    ap.add_argument("do", choices=["transcript", "check", "film", "extras"])
    ap.add_argument("path", type=Path)
    ap.add_argument("--only")
    ap.add_argument("--draft", action="store_true")
    a = ap.parse_args()
    if a.do == "transcript":
        print("wrote", transcript(a.path))
        return 0
    c = C.load(a.path)
    E, W = C.check(c, {k: duration(s["file"]) for k, s in c["sources"].items() if Path(s["file"]).exists()})
    print("\n".join([f"STOP  {e}" for e in E] + [f"note  {w}" for w in W]) or "All checks pass.")
    if E or a.do == "check":
        return int(bool(E))
    if a.do == "extras":
        extras(c)
        return 0
    only = tuple(int(x) for x in (a.only + "-" + a.only).split("-")[:2]) if a.only else None
    out = a.path.parent / ("part.mp4" if only else "film.mp4")
    film(c, out, only, a.draft)
    print("wrote", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
