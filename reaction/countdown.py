#!/usr/bin/env python3
"""Reaction Countdown: a second look for Reaction Compilations (numbered clips, side cards, HOA / homeowner cards,
stamps, progress strip). Its own renderer; reaction/render.py and its plans are unchanged.

    python -m reaction.countdown path/to/video1.json            # full render into path/to/out/video1/
    python -m reaction.countdown path/to/video1.json --check    # contact sheets, one still per 6 s
    python -m reaction.countdown path/to/video1.json --thumb    # thumbnail only
    python -m reaction.countdown path/to/video1.json --only 3   # re-render item n=3, then re-join

Clip paths in the data file are relative to the data file.
Data file: {title, voice, music?, cold_open{clip,start,end,quote,blur?}, intro, outro, thumb{clip,t,quote,crop},
  items:[{n,clip,url,creator,start,end,setup,label,vo,own_captions,hoa_says,owner_says,happened,
          stamp:"win"|"violation"|null, fine, fine_source, panels:[{at,hold,side,title,text,color,big}],
          zooms:[t], blur:[[x,y,w,h,t0,t1]] (fractions of the source frame)}]}
Only put in text what the clip or a source supports.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from reaction import bank, look, render as studio                       # noqa: E402
from reaction.render import overlay_track, probe as _probe, run          # noqa: E402

W, H, FPS = 1920, 1080, 30
# one palette: yellow = numbers/money, red = HOA/Karen, green = homeowner wins
Y, R, G = look.YELLOW, look.RED, look.GREEN
WHITE, INK = look.WHITE, (16, 18, 24, 255)
COL = {"yellow": Y, "red": R, "green": G, "white": WHITE}
SFX = {"pop": "stat", "whoosh": "chapter", "stamp": "verdict"}        # the Studio's own picks and ban list
VENC = ["-c:v", "libx264", "-crf", "16", "-preset", "slow", "-pix_fmt", "yuv420p", "-r", str(FPS)]
AENC = ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]
RED_W = re.compile(r"^(hoa|karen|fine[ds]?$|violation|president|board|illegal|lawsuit|sued)", re.I)
GREEN_W = re.compile(r"^(homeowner|won|wins?$|legal|legally|loophole|free|dropped|allowed|right)", re.I)
NUM_W = re.compile(r"[\d$%]|^(hundred|thousand|million|dollars)", re.I)


def probe(path):
    d = _probe(str(path))
    return d["w"], d["h"], d["dur"], d["audio"]


def word_color(w, default=WHITE):
    c = w.strip(".,!?\"'“”")
    if NUM_W.search(c):
        return Y
    if RED_W.match(c):
        return R
    if GREEN_W.match(c):
        return G
    return default


# ---------------------------------------------------------------- captions
def draw_words(im, words, y, size=66, cx=W / 2, maxw=1500):
    f = look.font(size)
    d = ImageDraw.Draw(im)
    text = [w.upper() for w in words]
    sp = d.textlength(" ", font=f)
    while sum(d.textlength(t, font=f) for t in text) + sp * len(text) > maxw and size > 34:
        size -= 4
        f, sp = look.font(size), d.textlength(" ", font=look.font(size))
    x = cx - (sum(d.textlength(t, font=f) for t in text) + sp * (len(text) - 1)) / 2
    for raw, t in zip(words, text):
        d.text((x, y), t, font=f, fill=word_color(raw), stroke_width=7, stroke_fill=INK)
        x += d.textlength(t, font=f) + sp


def caption_events(words, t0, t1, y, size=66, maxw=1500, n=3):
    ev, ws = [], [w for w in words if w[2] > t0 and w[1] < t1]
    for i in range(0, len(ws), n):
        g = ws[i:i + n]
        a = max(0, g[0][1] - t0)
        b = min(t1, ws[i + n][1] if i + n < len(ws) else g[-1][2] + 0.4) - t0
        txt = [w[0] for w in g]
        ev.append((a, b, lambda im, lt, txt=txt: draw_words(im, txt, y, size, maxw=maxw)))
    return ev


# ---------------------------------------------------------------- graphics
def wrap(d, text, f, maxw):
    lines, cur = [], ""
    for w in text.split():
        t = f"{cur} {w}".strip()
        if d.textlength(t, font=f) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    return lines + [cur]


def card(title, text, color, width=520, big=False):
    """A side panel as its own image: coloured title bar over a dark body."""
    d0 = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    size = 120 if big else 54
    f = look.font(size)
    lines = wrap(d0, text, f, width - 60)
    while big and (len(lines) > 1 or d0.textlength(text, font=f) > width - 60) and size > 46:
        size -= 6
        f = look.font(size)
        lines = wrap(d0, text, f, width - 60)
    lh = int(size * 1.18)
    h = 84 + lh * len(lines) + 40
    im = Image.new("RGBA", (width, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, width - 1, h - 1), 26, fill=(16, 18, 24, 240), outline=color, width=5)
    d.rounded_rectangle((0, 0, width - 1, 76), 26, fill=color)
    d.rectangle((0, 50, width - 1, 76), fill=color)
    ts = 44
    while d.textlength(title.upper(), font=look.font(ts)) > width - 50 and ts > 24:
        ts -= 2
    d.text((28, 38), title.upper(), font=look.font(ts), fill=INK if color == Y else WHITE, anchor="lm")
    for i, ln in enumerate(lines):
        x = 30
        for w in ln.split():
            d.text((x, 100 + i * lh), w, font=f, fill=color if big else word_color(w))
            x += d.textlength(w + " ", font=f)
    return im


def stamp(kind, angle=-11):
    color = G if kind == "win" else R
    text = "WIN" if kind == "win" else "VIOLATION"
    f = look.font(150 if kind == "win" else 78)
    w = int(ImageDraw.Draw(Image.new("L", (8, 8))).textlength(text, font=f)) + 70
    im = Image.new("RGBA", (w, f.size + 70), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((5, 5, w - 6, im.height - 6), 22, fill=(16, 18, 24, 200), outline=color, width=11)
    d.text((w / 2, im.height / 2), text, font=f, fill=color, anchor="mm")
    return im.rotate(angle, expand=True, resample=Image.BICUBIC)


def pop(t0, t1, img, cx, cy):
    """Paste img centred at (cx, cy), growing in over 4 frames."""
    def at(sc):
        def fn(im, lt):
            g = img if sc == 1 else img.resize((int(img.width * sc), int(img.height * sc)), Image.LANCZOS)
            x = min(max(int(cx - g.width / 2), 0), W - g.width)
            y = min(max(int(cy - g.height / 2), 0), H - g.height)
            im.alpha_composite(g, (x, y))
        return fn
    fr = 1 / FPS
    steps = [0.7, 0.92, 1.08, 1.03]
    ev = [(t0 + i * fr, t0 + (i + 1) * fr, at(s)) for i, s in enumerate(steps)]
    return ev + [(t0 + len(steps) * fr, t1, at(1))] if t1 > t0 + len(steps) * fr else ev


def chrome(dur, n, total, fines=None, creator=None):
    """Always-on layer: progress strip, rank badge, fines counter, creator credit."""
    def fn(im, lt):
        d = ImageDraw.Draw(im)
        if n is not None:
            done = RANKS.index(n) + 1
            seg = W / total
            for i in range(total):
                d.rectangle((i * seg + 3, 0, (i + 1) * seg - 3, 12), fill=Y if i < done else (255, 255, 255, 70))
            d.rounded_rectangle((34, 34, 190, 130), 22, fill=Y)
            d.text((112, 82), f"#{n}", font=look.font(66), fill=INK, anchor="mm")
        if fines:
            t = f"FINES SO FAR  ${fines:,.0f}"
            f = look.font(38)
            tw = d.textlength(t, font=f)
            d.rounded_rectangle((W - tw - 90, 34, W - 34, 100), 18, fill=(16, 18, 24, 230), outline=Y, width=4)
            d.text((W - 62, 67), t, font=f, fill=Y, anchor="rm")
        if creator:
            f = look.font(32, "b")
            t = f"clip: {creator}"
            tw = d.textlength(t, font=f)
            d.rounded_rectangle((W - tw - 74, H - 84, W - 34, H - 30), 14, fill=(16, 18, 24, 215))
            d.text((W - 54, H - 57), t, font=f, fill=WHITE, anchor="rm")
    return [(0, dur, fn)]


# ---------------------------------------------------------------- one segment
def segment(out, wd, *, clip, start, dur, events, height=1000, top=None, clip_audio=False, voice=None,
            sfx=(), zooms=(), blur=(), loop=False, dim=0.0, show_clip=True):
    """Blurred copy behind, the clip in the centre, one transparent overlay track on top."""
    sw, sh_, cdur, has_a = probe(clip)
    fh = height
    fw = int(round(sw * fh / sh_ / 2) * 2)
    if fw > 1180:
        fw = 1180
        fh = int(round(sh_ * fw / sw / 2) * 2)
    y = (H - fh) // 2 if top is None else top
    track = overlay_track(events, dur, wd, out.stem)
    inp = (["-stream_loop", "-1"] if loop else []) + ["-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(clip)]
    vf = [f"[0:v]fps={FPS},format=yuv420p[s0]"]
    last = "s0"
    for i, (bx, by, bw, bh, a, b) in enumerate(blur):
        cw, ch = max(16, int(bw * sw) // 2 * 2), max(16, int(bh * sh_) // 2 * 2)
        px, py = int(bx * sw), int(by * sh_)
        vf += [f"[{last}]split[k{i}][c{i}]", f"[c{i}]crop={cw}:{ch}:{px}:{py},gblur=sigma=22[b{i}]",
               f"[k{i}][b{i}]overlay={px}:{py}:enable='between(t,{a - start:.2f},{b - start:.2f})'[s{i + 1}]"]
        last = f"s{i + 1}"
    vf += [f"[{last}]split[bgs][fgs]",
           "[bgs]scale=480:270:force_original_aspect_ratio=increase,crop=480:270,gblur=sigma=9,"
           f"scale={W}:{H}:flags=lanczos,eq=brightness={-0.14 - dim:.2f}:saturation=0.9[bg]"]
    if show_clip:
        z = "+".join(f"0.06*between(t,{t:.2f},{t + 2.2:.2f})" for t in zooms)
        sc = f"scale={fw}:{fh}:flags=lanczos"
        if z:        # punch-in: scale up then crop back, so the frame never moves
            sc += f",scale=w='trunc({fw}*(1+{z})/2)*2':h=-2:eval=frame:flags=lanczos,crop={fw}:{fh}"
        vf += [f"[fgs]{sc},pad={fw + 10}:{fh + 10}:5:5:color=white[fg]",
               f"[bg][fg]overlay={(W - fw) // 2 - 5}:{y - 5}[v1]"]
    else:
        vf += ["[fgs]nullsink", "[bg]null[v1]"]
    inp += ["-f", "concat", "-safe", "0", "-i", str(track)]
    vf += ["[1:v]format=rgba[ov]", "[v1][ov]overlay=0:0:eof_action=repeat[v]"]

    mix, idx = [], 2
    if clip_audio and has_a:
        mix.append("[0:a]loudnorm=I=-16:TP=-1.5,aresample=48000[a0]")
    if voice:
        inp += ["-i", str(voice)]
        mix.append(f"[{idx}:a]adelay=150:all=1,loudnorm=I=-15:TP=-1.5,aresample=48000[a{idx}]")
        idx += 1
    for t, kind in sfx:
        f = studio.sfx(SFX[kind])
        if f and t < dur:
            inp += ["-i", str(f)]
            mix.append(f"[{idx}:a]adelay={int(t * 1000)}:all=1,volume=0.28,aresample=48000[a{idx}]")
            idx += 1
    inp += ["-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
    labels = "".join(m[m.rindex("["):] for m in mix) + f"[{idx}:a]"
    vf += mix + [f"{labels}amix=inputs={len(mix) + 1}:duration=longest:normalize=0,alimiter=limit=0.95[a]"]
    run(["ffmpeg", "-y", "-v", "error", "-sws_flags", "lanczos", *inp, "-filter_complex", ";".join(vf),
        "-map", "[v]", "-map", "[a]", *VENC, *AENC, "-t", f"{dur:.3f}", str(out)])
    return out


# ---------------------------------------------------------------- the plan
RANKS: list = []


def build(data, wd, base):
    """[(item_n, name, kwargs)] in play order."""
    voice = data.get("voice", "en-US-AndrewNeural")
    items = data["items"]
    RANKS[:] = [it["n"] for it in items]
    total = len(items)
    jobs = []
    co = data["cold_open"]
    d = co["end"] - co["start"]
    ev = [e for e in pop(0.3, d, card("COMING UP", co["quote"], R, 540), 330, 540)]
    jobs.append((None, "000_cold", dict(clip=base / co["clip"], start=co["start"], dur=d, events=ev,
                                        clip_audio=True, sfx=[(0.3, "pop")], blur=co.get("blur", []))))

    def talk(name, text, clip, start, extra, n=None, sfx=(), lead=0.0, **kw):
        v = studio._voice(text, wd, voice)
        mp3, words = v["path"], v["words"]
        dur = v["dur"] + 0.6 + lead
        ev = extra(dur, words) if extra else []
        jobs.append((n, name, dict(clip=clip, start=start, dur=dur, events=ev, voice=mp3,
                                   sfx=list(sfx(dur) if callable(sfx) else sfx), loop=True, **kw)))

    talk("001_intro", data["intro"], base / items[0]["clip"], 0,
         lambda dur, ws: caption_events(ws, 0, dur, 900, 84) +
         pop(0.2, dur, card("SUBURBAN CHAOS", data["title"], Y, 1100), W / 2, 420), show_clip=False,
         sfx=[(0.2, "whoosh")])

    fines = 0
    for i, it in enumerate(items):
        n, clip = it["n"], base / it["clip"]
        s, e = it.get("start", 0), it.get("end") or probe(clip)[2]
        tag = f"{i:02d}n{n:02d}"
        before = fines
        if it.get("fine") and it.get("fine_source"):
            fines += it["fine"]

        cw_, ch_, _, _ = probe(clip)
        wide = cw_ >= ch_ * 0.9
        sx = 185 if wide else 330                      # side-card centre from the edge
        sw_card = 340 if wide else 520

        def fit(img, wide=wide):
            return img if not wide or img.width <= 340 else img.resize((340, int(img.height * 340 / img.width)), Image.LANCZOS)

        # number card + one line of setup
        def numcard(dur, ws, n=n, it=it):
            big = Image.new("RGBA", (560, 400), (0, 0, 0, 0))
            d_ = ImageDraw.Draw(big)
            d_.rounded_rectangle((0, 0, 559, 399), 48, fill=[Y, R, G][n % 3])
            d_.text((280, 205), f"#{n}", font=look.font(250), fill=INK if n % 3 != 1 else WHITE, anchor="mm")
            return (pop(0, dur, big, W / 2, 360) + pop(0.5, dur, card("THE SETUP", it["label"], Y, 900), W / 2, 700)
                    + caption_events(ws, 0, dur, 940, 60))
        talk(f"{tag}a", it["setup"], clip, s, numcard, n=n, show_clip=False, dim=0.08,
             sfx=[(0.0, "whoosh"), (0.5, "pop")], blur=it.get("blur", []))

        # the clip itself
        dur = e - s
        ev = chrome(dur, n, total, before or None, it["creator"])
        if not it.get("own_captions"):
            ev += caption_events(bank.transcribe(clip), s, e, 930 if wide else 850, 62, maxw=900)
        pops = []
        for k, p in enumerate(it.get("panels", [])):
            side = p.get("side") or ("left" if (k + i) % 2 == 0 else "right")
            img = card(p["title"], p["text"], COL[p.get("color", "yellow")], 340 if wide else 560, p.get("big", False))
            a = p["at"]
            ev += pop(a, min(dur, a + p.get("hold", 6)), img, sx if side == "left" else W - sx, 460)
            pops.append((a, "pop"))
        jobs.append((n, f"{tag}b", dict(clip=clip, start=s, dur=dur, events=ev, clip_audio=True, sfx=pops,
                                        zooms=it.get("zooms", []), blur=it.get("blur", []))))

        # commentary: HOA SAYS / HOMEOWNER SAYS / what happened / stamp
        def verdict(dur, ws, n=n, it=it, before=before, after=fines, sx=sx, sw_card=sw_card, fit=fit):
            cut = dur * 0.4
            ev = chrome(dur, n, total, None, it["creator"])
            fc = lambda v: chrome(1, None, total, v)[0][2]
            if after != before:
                if before:
                    ev.append((0, cut, fc(before)))
                ev.append((cut, dur, fc(after)))
            elif after:
                ev.append((0, dur, fc(after)))
            ev += caption_events(ws, 0, dur, 950, 60)
            if it.get("hoa_says"):
                ev += pop(0.4, dur, card(it.get("red_title", "HOA says"), it["hoa_says"], R, sw_card), sx, 330)
            if it.get("owner_says"):
                ev += pop(dur * 0.28, dur, card(it.get("green_title", "Homeowner says"), it["owner_says"], G, sw_card), W - sx, 330)
            if it.get("happened"):
                ev += pop(dur * 0.55, dur, card("What happened", it["happened"], Y, sw_card), sx, 760 if wide else 690)
            if it.get("stamp"):
                ev += pop(dur * 0.75, dur, fit(stamp(it["stamp"])), W - sx, 700)
            return ev
        talk(f"{tag}c", it["vo"], clip, s, verdict, n=n, height=860, top=40, blur=it.get("blur", []),
             sfx=lambda dur, it=it: [(0.4, "pop"), (dur * 0.28, "pop"), (dur * 0.55, "pop")]
             + ([(dur * 0.75, "stamp")] if it.get("stamp") else []))

    last = items[-1]
    talk("999_outro", data["outro"], base / last["clip"], 0,
         lambda dur, ws: caption_events(ws, 0, dur, 500, 90), show_clip=False)
    return jobs


def thumbnail(data, out, base):
    t = data["thumb"]
    frame = out.with_suffix(".frame.png")
    run(["ffmpeg", "-y", "-v", "error", "-ss", str(t["t"]), "-i", str(base / t["clip"]), "-frames:v", "1", str(frame)])
    im = Image.open(frame).convert("RGB")
    x, y, w, h = t.get("crop", [0, 0, 1, 1])
    face = im.crop((int(x * im.width), int(y * im.height), int((x + w) * im.width), int((y + h) * im.height)))
    bg = face.resize((1280, int(face.height * 1280 / face.width)), Image.LANCZOS)
    bg = bg.crop((0, (bg.height - 720) // 2, 1280, (bg.height - 720) // 2 + 720)).filter(ImageFilter.GaussianBlur(20))
    canvas = Image.blend(bg, Image.new("RGB", bg.size, (0, 0, 0)), 0.45).convert("RGBA")
    k = max(720 / face.height, 720 / face.width)
    fg = face.resize((int(face.width * k), int(face.height * k)), Image.LANCZOS)
    fg = fg.crop(((fg.width - 720) // 2, 0, (fg.width - 720) // 2 + 720, 720))
    canvas.paste(fg, (560, 0))
    d = ImageDraw.Draw(canvas)
    d.rectangle((552, 0, 564, 720), fill=Y)
    words = t["quote"].upper().split()
    size = 170
    while max(d.textlength(w_, font=look.font(size)) for w_ in words) > 500:
        size -= 6
    y0 = 360 - len(words) * size * 1.05 / 2
    for i, w_ in enumerate(words):
        d.text((32, y0 + i * size * 1.05), w_, font=look.font(size), fill=word_color(w_, Y if i % 2 else WHITE),
               stroke_width=10, stroke_fill=INK)
    canvas.convert("RGB").save(out, quality=95)
    frame.unlink()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("data")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--thumb", action="store_true")
    ap.add_argument("--only", type=int)
    a = ap.parse_args(argv)
    spec = Path(a.data).resolve()
    base, name = spec.parent, spec.stem
    data = json.loads(spec.read_text(encoding="utf-8"))
    out = base / "out" / name
    wd = out / "work"
    wd.mkdir(parents=True, exist_ok=True)
    final = out / f"{name}.mp4"
    if a.check:
        ck = out / "check"
        ck.mkdir(exist_ok=True)
        run(["ffmpeg", "-y", "-v", "error", "-i", str(final), "-vf", "fps=1/6,scale=480:270,tile=4x5", str(ck / "sheet_%02d.png")])
        print(ck, f"{probe(final)[2] / 60:.1f} min")
        return 0
    thumbnail(data, out / f"{name}_thumbnail.jpg", base)
    if a.thumb:
        return 0
    credits = [f"{data['title']} - clips used", ""] + [f"#{i['n']}  {i['creator']}  {i['url']}" for i in data["items"]]
    (out / f"{name}_credits.txt").write_text("\n".join(credits) + "\n")
    jobs = build(data, wd, base)

    def one(job):
        n, seg, kw = job
        path = wd / f"{seg}.mp4"
        sig = wd / f"{seg}.sig"
        key = hashlib.sha1((json.dumps(data, sort_keys=True) + Path(__file__).read_text()
                            + f"{seg}{kw['dur']:.3f}").encode()).hexdigest()
        if (a.only is None and path.exists() and sig.exists() and sig.read_text() == key) or \
           (a.only is not None and n != a.only and path.exists()):
            return path
        segment(path, wd, **kw)
        sig.write_text(key)
        print("done", seg, f"{kw['dur']:.1f}s", flush=True)
        return path

    with cf.ThreadPoolExecutor(2) as ex:
        paths = list(ex.map(one, jobs))
    lst = wd / "all.txt"
    lst.write_text("".join(f"file '{p.name}'\n" for p in paths))
    body = wd / "body.mp4"
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(body)])
    music = next((ROOT / "assets" / "music" / m for m in ([data["music"]] if data.get("music") else []) + studio.MUSIC
                  if (ROOT / "assets" / "music" / m).exists()), None)
    mix = (["-stream_loop", "-1", "-i", str(music), "-filter_complex",
            "[0:a]asplit=2[main][key];[1:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.14[mus];"
            "[mus][key]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[duck];"
            "[main][duck]amix=inputs=2:normalize=0:duration=first[a]",
            "-map", "0:v", "-map", "[a]", "-c:v", "copy", *AENC, "-shortest"] if music else ["-c", "copy"])
    run(["ffmpeg", "-y", "-v", "error", "-i", str(body), *mix, "-movflags", "+faststart", str(final)], timeout=3600)
    print(final, f"{probe(final)[2] / 60:.1f} min")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
