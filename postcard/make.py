"""Post Card Shorts (History Seeker look).

A 1080x1920 black screen with:
  - an X-post header: round logo, NAME in caps, blue tick, @handle
  - a 2-5 line caption; words inside *stars* are highlighted (bold white, bold yellow,
    or red/orange under a lime DID YOU KNOW? headline in the fact look)
  - the source clip cropped to fill a rounded box under the caption

The clip can be trimmed (start/end), cleaned of black bars, and split into parts.

One Short:
  python -m postcard.make --video clip.mp4 --caption "A *lever linkage* opens it" \
      --name "My Channel" --handle my_channel --avatar logo.png --out out/postcard/x.mp4

A batch from a CSV (columns: video, caption, look, headline, start, end, parts, split_sec,
crop_y, fit, title, description, credit, out). look = gadget | yellow | fact:
  python -m postcard.make --csv shorts.csv --name "My Channel" --handle my_channel --avatar logo.png
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "assets" / "fonts"

W, H = 1080, 1920
MARGIN = 48
HEADER_Y = 150
AVATAR = 100
CAPTION_GAP = 34
BOX_GAP = 34
BOTTOM = 90
RADIUS = 36
YELLOW = (255, 210, 31)
GREY = (139, 152, 165)
TICK_BLUE = (29, 155, 240)
# Fact-look text keeps this far from the sides: taller phones crop ~8% off each side of a
# Shorts frame, and text at 64 px was cut off on YouTube.
FACT_SAFE_X = 150


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    path = FONTS / name
    if path.exists():
        return ImageFont.truetype(str(path), size)
    return ImageFont.load_default(size)


# ---------------------------------------------------------------- probing

def probe(video: str) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,width,height:format=duration", "-of", "json", video],
        capture_output=True, text=True, check=True).stdout
    info = json.loads(out)
    v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    return {
        "w": int(v.get("width") or 0),
        "h": int(v.get("height") or 0),
        "duration": float(info.get("format", {}).get("duration") or 0),
        "audio": any(s.get("codec_type") == "audio" for s in info.get("streams", [])),
    }


def detect_bars(video: str, start: float, length: float) -> str | None:
    """Find black bars around the picture; returns an ffmpeg crop=w:h:x:y or None."""
    t = max(0.5, min(length, 6.0))
    res = subprocess.run(
        ["ffmpeg", "-hide_banner", "-ss", f"{start + min(1.0, length / 4):.2f}", "-i", video,
         "-t", f"{t:.2f}", "-vf", "cropdetect=24:2:0", "-an", "-f", "null", "-"],
        capture_output=True, text=True)
    found = re.findall(r"crop=(\d+):(\d+):(\d+):(\d+)", res.stderr)
    if not found:
        return None
    cw, ch, cx, cy = map(int, found[-1])
    info = probe(video)
    # only worth it when a real bar is cut (>2% of a side)
    if cw >= info["w"] * 0.98 and ch >= info["h"] * 0.98:
        return None
    if cw < info["w"] * 0.3 or ch < info["h"] * 0.3:
        return None
    return f"crop={cw}:{ch}:{cx}:{cy}"


# ---------------------------------------------------------------- card art

def _tick(size: int) -> Image.Image:
    """Blue verified badge: a scalloped disc with a white check."""
    s = size * 4
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c, r_out, r_in, n = s / 2, s / 2, s * 0.40, 12
    pts = []
    for i in range(n * 2):
        a = math.pi * i / n - math.pi / 2
        r = r_out if i % 2 == 0 else r_in
        pts.append((c + r * math.cos(a), c + r * math.sin(a)))
    d.polygon(pts, fill=TICK_BLUE)
    d.ellipse([c - r_in * 1.02, c - r_in * 1.02, c + r_in * 1.02, c + r_in * 1.02], fill=TICK_BLUE)
    d.line([(s * 0.30, s * 0.52), (s * 0.44, s * 0.66), (s * 0.71, s * 0.37)],
           fill="white", width=int(s * 0.09), joint="curve")
    return img.resize((size, size), Image.LANCZOS)


def _avatar(path: str | None, name: str, size: int) -> Image.Image:
    if path and Path(path).exists():
        src = Image.open(path).convert("RGB")
        side = min(src.size)
        src = src.crop(((src.width - side) // 2, (src.height - side) // 2,
                        (src.width + side) // 2, (src.height + side) // 2)).resize((size, size), Image.LANCZOS)
    else:
        src = Image.new("RGB", (size, size), (40, 44, 52))
        d = ImageDraw.Draw(src)
        initials = "".join(w[0] for w in name.split()[:2]).upper() or "?"
        f = _font("Inter-Bold.ttf", int(size * 0.42))
        d.text((size / 2, size / 2), initials, font=f, fill="white", anchor="mm")
    mask = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, size * 4 - 1, size * 4 - 1], fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(src, (0, 0), mask.resize((size, size), Image.LANCZOS))
    return out


LOOKS = ("gadget", "yellow", "fact")
LIME = (198, 244, 50)
FACT_COLORS = [(255, 92, 110), (255, 176, 46)]  # red/pink, orange


def _caption_words(caption: str) -> list[tuple[str, int]]:
    """'A *travel chess block* opens' -> [(A,0),(travel,1),(chess,1),(block,1),(opens,0)].

    The number is the highlight span (0 = plain), so the fact look can alternate colours."""
    words, span, on, prev = [], 0, False, ""
    for part in re.split(r"(\*)", caption.strip()):
        if part == "*":
            on = not on
            if on:
                span += 1
            continue
        toks = part.split()
        # "*years*." -> the "." stays glued to "years" instead of becoming its own word,
        # but "This *'Fat Mac'*" keeps its space: glue only when no space came before
        if (toks and words and part[:1].strip() and not part[:1].isalnum()
                and prev[-1:].strip()):
            words[-1] = (words[-1][0] + toks.pop(0), words[-1][1])
        for w in toks:
            words.append((w, span if on else 0))
        if part:
            prev = part
    return words


def _wrap(words, reg, bold, width):
    lines, line, x = [], [], 0.0
    space = reg.getlength(" ")
    for w, b in words:
        f = bold if b else reg
        wl = f.getlength(w)
        add = wl if not line else space + wl
        if line and x + add > width:
            lines.append(line)
            line, x = [(w, b)], wl
        else:
            line.append((w, b))
            x += add
    if line:
        lines.append(line)
    return lines


def _bubble(text: str = "Oh!") -> Image.Image:
    """Small white speech bubble that sits above the logo in the fact look."""
    f = _font("Inter-Bold.ttf", 26)
    tw = int(f.getlength(text))
    w, h = tw + 28, 44
    img = Image.new("RGBA", (w, h + 12), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=14, fill="white")
    d.polygon([(w // 2 - 9, h - 2), (w // 2 + 9, h - 2), (w // 2, h + 10)], fill="white")
    d.text((w / 2, h / 2), text, font=f, fill="black", anchor="mm")
    return img


def build_card(caption: str, name: str, handle: str, avatar: str | None,
               verified: bool, look: str = "gadget",
               headline: str = "DID YOU KNOW?") -> tuple[Image.Image, tuple[int, int, int, int]]:
    """Black card with header + caption. Returns (image, video box x,y,w,h).

    gadget: left-aligned caption, highlights bold white, box nearly full width to the bottom.
    yellow: same, highlights bold yellow.
    fact:   lime headline, centred caption, highlights red/orange, narrower box."""
    look = look if look in LOOKS else "gadget"
    fact = look == "fact"
    img = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(img)
    margin = FACT_SAFE_X if fact else MARGIN

    # header: logo, NAME + tick, @handle (centred as a block in the fact look)
    f_name = _font("Inter-Bold.ttf", 40)
    f_handle = _font("Inter-Regular.ttf", 32)
    name_w = f_name.getlength(name.upper()) + (52 if verified else 0)
    block_w = AVATAR + 24 + max(name_w, f_handle.getlength("@" + handle))
    hx = int((W - block_w) / 2) if fact else margin
    av = _avatar(avatar, name, AVATAR)
    img.paste(av, (hx, HEADER_Y), av)
    if fact:
        bub = _bubble()
        img.paste(bub, (hx + AVATAR // 2 - bub.width // 2, HEADER_Y - bub.height + 6), bub)
    nx = hx + AVATAR + 24
    d.text((nx, HEADER_Y + 10), name.upper(), font=f_name, fill="white")
    if verified:
        t = _tick(40)
        img.paste(t, (nx + int(f_name.getlength(name.upper())) + 12, HEADER_Y + 12), t)
    d.text((nx, HEADER_Y + 60), "@" + handle.lstrip("@"), font=f_handle, fill=GREY)

    y = HEADER_Y + AVATAR + CAPTION_GAP
    if fact and headline:
        f_head = _font("Inter-Bold.ttf", 62)
        d.text((W / 2, y), headline.upper(), font=f_head, fill=LIME, anchor="mt")
        y += 62 + 30

    # caption, shrinking the font if it runs past 5 lines
    words = _caption_words(caption)
    width = W - 2 * margin
    size = 46 if fact else 48
    while True:
        reg = _font("Inter-Regular.ttf" if fact else "Inter-Medium.ttf", size)
        if not (FONTS / "Inter-Medium.ttf").exists():
            reg = _font("Inter-Regular.ttf", size)
        bold = reg if fact else _font("Inter-Bold.ttf", size)
        lines = _wrap(words, reg, bold, width)
        if len(lines) <= 5 or size <= 34:
            break
        size -= 2
    lh = int(size * 1.22)
    space = reg.getlength(" ")
    for line in lines:
        lw = sum((bold if b else reg).getlength(w) for w, b in line) + space * (len(line) - 1)
        x = (W - lw) / 2 if fact else margin
        for w, b in line:
            f = bold if b else reg
            if not b:
                col = "white"
            elif fact:
                col = FACT_COLORS[(b - 1) % len(FACT_COLORS)]
            else:
                col = YELLOW if look == "yellow" else "white"
            d.text((x, y), w, font=f, fill=col)
            x += f.getlength(w) + space
        y += lh

    box_y = y + BOX_GAP - int(lh - size)
    if fact:
        bx = 110
        return img, (bx, box_y, W - 2 * bx, H - box_y + RADIUS)
    bx = 24
    # runs past the bottom edge, so only the top corners show rounded
    return img, (bx, box_y, W - 2 * bx, H - box_y + RADIUS)


def build_mask(w: int, h: int) -> Image.Image:
    m = Image.new("L", (w * 2, h * 2), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w * 2 - 1, h * 2 - 1], radius=RADIUS * 2, fill=255)
    return m.resize((w, h), Image.LANCZOS)


# ---------------------------------------------------------------- render

def _even(n: int) -> int:
    return n - (n % 2)


def render_one(video: str, out: str, card: Image.Image, box, *, start: float, length: float,
               crop_y: float = 0.5, fit: bool = False, bars: str | None = None,
               has_audio: bool = True, music: str | None = None, music_vol: float = 0.15) -> str:
    bx, by, bw, bh = box
    bw, bh = _even(bw), _even(bh)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="postcard_") as tmp:
        bg_png, mask_png = os.path.join(tmp, "bg.png"), os.path.join(tmp, "mask.png")
        card.save(bg_png)
        build_mask(bw, bh).save(mask_png)

        pre = (bars + ",") if bars else ""
        if fit:
            # whole picture, centred in the box on black
            vf = (f"[0:v]{pre}scale={bw}:{bh}:force_original_aspect_ratio=decrease,"
                  f"pad={bw}:{bh}:(ow-iw)/2:(oh-ih)/2:black,setsar=1,fps=30,format=yuva420p[v]")
        else:
            # fill the box; crop_y 0=top, 0.5=centre, 1=bottom
            cy = max(0.0, min(1.0, crop_y))
            vf = (f"[0:v]{pre}scale={bw}:{bh}:force_original_aspect_ratio=increase,"
                  f"crop={bw}:{bh}:(iw-{bw})/2:(ih-{bh})*{cy:.3f},setsar=1,fps=30,format=yuva420p[v]")
        graph = (vf + ";[2:v]format=gray[m];[v][m]alphamerge[vm];"
                 f"[1:v]format=yuv420p[bg];[bg][vm]overlay={bx}:{by}:shortest=1,format=yuv420p[out]")

        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
               "-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", video,
               "-loop", "1", "-framerate", "30", "-i", bg_png,
               "-loop", "1", "-framerate", "30", "-i", mask_png]
        amap = []
        if music and Path(music).exists():
            cmd += ["-stream_loop", "-1", "-i", music]
            if has_audio:
                graph += (f";[3:a]volume={music_vol}[mu];"
                          "[0:a][mu]amix=inputs=2:duration=first:normalize=0[a]")
            else:
                graph += f";[3:a]volume={music_vol}[a]"
            amap = ["-map", "[a]"]
        elif has_audio:
            amap = ["-map", "0:a"]

        cmd += ["-filter_complex", graph, "-map", "[out]", *amap,
                "-t", f"{length:.3f}",
                "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
                "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out]
        subprocess.run(cmd, check=True)
    return out


def plan_parts(start: float, end: float, parts: int = 1, split_sec: float = 0) -> list[tuple[float, float]]:
    """Cut [start, end] into pieces: N equal parts, or pieces of at most split_sec."""
    total = max(0.0, end - start)
    if split_sec and split_sec > 0:
        parts = max(1, math.ceil(total / split_sec - 1e-6))
    parts = max(1, int(parts or 1))
    step = total / parts
    return [(start + i * step, step) for i in range(parts)]


def make_short(video: str, caption: str, out: str, *, name: str, handle: str,
               avatar: str | None = None, verified: bool = True,
               start: float = 0.0, end: float | None = None, parts: int = 1,
               split_sec: float = 0.0, crop_y: float = 0.5, fit: bool = False,
               trim_bars: bool = True, music: str | None = None,
               music_vol: float = 0.15, part_label: bool = True,
               look: str = "gadget", headline: str = "DID YOU KNOW?", max_len: float = 8.0,
               title: str = "", description: str = "", credit: str = "") -> list[str]:
    """max_len: with no end and no split, keep only this many seconds (competitor Shorts are ~7 s)."""
    info = probe(video)
    if not end and not split_sec and (parts or 1) <= 1 and max_len:
        end = start + max_len
    end = info["duration"] if not end or end > info["duration"] else end
    if end <= start:
        raise ValueError(f"{video}: end {end} is not after start {start}")
    bars = detect_bars(video, start, end - start) if trim_bars else None
    pieces = plan_parts(start, end, parts, split_sec)
    outs = []
    stem, ext = os.path.splitext(out)
    for i, (s, ln) in enumerate(pieces, 1):
        cap = caption
        if len(pieces) > 1 and part_label:
            cap = f"*Part {i}:* " + caption
        card, box = build_card(cap, name, handle, avatar, verified, look=look, headline=headline)
        path = out if len(pieces) == 1 else f"{stem}_part{i}{ext or '.mp4'}"
        render_one(video, path, card, box, start=s, length=ln, crop_y=crop_y, fit=fit,
                   bars=bars, has_audio=info["audio"], music=music, music_vol=music_vol)
        outs.append(path)
        write_post_text(path, title, description, credit, part=i if len(pieces) > 1 else 0)
        print(f"  done {path}  ({ln:.1f}s)", flush=True)
    return outs


def write_post_text(video_path: str, title: str, description: str, credit: str, part: int = 0):
    """Upload text next to the video: title line, then description with the creator credit first."""
    if not (title or description or credit):
        return
    t = title + (f" (Part {part})" if part and title else "")
    lines = [t, ""] if t else []
    body = []
    if credit:
        c = credit.strip()
        body.append(c if c.lower().startswith("original video credit") else f"Original video credit: {c}")
    if description:
        body.append(description.strip())
    lines.append(" ".join(body))
    Path(video_path).with_suffix(".txt").write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


# ---------------------------------------------------------------- CLI

def _f(row, key, default=0.0):
    v = (row.get(key) or "").strip()
    return float(v) if v else default


def run_csv(csv_path: str, out_dir: str, look: str = "gadget", **chan) -> list[str]:
    base = Path(csv_path).resolve().parent
    made = []
    with open(csv_path, newline="", encoding="utf-8-sig") as fh:
        for n, row in enumerate(csv.DictReader(fh), 1):
            row = {k.strip().lower(): v for k, v in row.items() if k}
            vid = (row.get("video") or "").strip()
            if not vid:
                continue
            vp = Path(vid) if Path(vid).is_absolute() else base / vid
            out = (row.get("out") or "").strip() or f"{n:03d}_{vp.stem}.mp4"
            outp = str(Path(out_dir) / out) if not Path(out).is_absolute() else out
            print(f"[{n}] {vp.name}", flush=True)
            try:
                made += make_short(
                    str(vp), row.get("caption", ""), outp,
                    start=_f(row, "start"), end=_f(row, "end", 0) or None,
                    parts=int(_f(row, "parts", 1)), split_sec=_f(row, "split_sec"),
                    crop_y=_f(row, "crop_y", 0.5),
                    fit=(row.get("fit") or "").strip().lower() in ("1", "yes", "true", "y"),
                    look=(row.get("look") or "").strip().lower() or look,
                    headline=(row.get("headline") or "").strip() or "DID YOU KNOW?",
                    title=row.get("title") or "", description=row.get("description") or "",
                    credit=row.get("credit") or "",
                    **chan)
            except Exception as e:  # keep the batch going
                print(f"  FAILED {vp.name}: {e}", flush=True)
    return made


VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
CSV_COLS = ["video", "credit", "caption", "title", "description", "look", "start", "end",
            "parts", "split_sec", "crop_y", "fit", "out"]


def credit_from_name(stem: str) -> str:
    """'slipstreamvtg__y2k jacket' or '@slipstreamvtg - jacket' -> 'IG/@slipstreamvtg'."""
    m = re.match(r"@?([A-Za-z0-9_.]{2,30}?)(?:__| - |$)", stem.strip())
    return f"IG/@{m.group(1)}" if m else ""


def draft_csv(inbox: str, csv_path: str) -> str:
    """List every clip in the inbox as a CSV row (credit read from the file name).

    Rows already in the CSV keep what was written; only new clips are added."""
    inbox_p, csv_p = Path(inbox), Path(csv_path)
    rows = []
    if csv_p.exists():
        with open(csv_p, newline="", encoding="utf-8-sig") as fh:
            rows = list(csv.DictReader(fh))
    have = {r.get("video", "") for r in rows}
    for f in sorted(inbox_p.iterdir()):
        if f.suffix.lower() not in VIDEO_EXT:
            continue
        rel = os.path.relpath(f, csv_p.parent)
        if rel in have:
            continue
        rows.append({"video": rel, "credit": credit_from_name(f.stem), "look": "gadget"})
    csv_p.parent.mkdir(parents=True, exist_ok=True)
    with open(csv_p, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_COLS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in CSV_COLS})
    return str(csv_p)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Post Card Shorts")
    ap.add_argument("--video")
    ap.add_argument("--caption", default="")
    ap.add_argument("--out", default=str(ROOT / "out" / "postcard" / "short.mp4"))
    ap.add_argument("--csv")
    ap.add_argument("--out-dir", default=str(ROOT / "out" / "postcard"))
    ap.add_argument("--draft", metavar="INBOX", help="list the clips in INBOX into --csv, then stop")
    ap.add_argument("--name")
    ap.add_argument("--handle")
    ap.add_argument("--avatar")
    ap.add_argument("--no-verified", action="store_true")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--end", type=float)
    ap.add_argument("--parts", type=int, default=1)
    ap.add_argument("--split-sec", type=float, default=0.0)
    ap.add_argument("--crop-y", type=float, default=0.5)
    ap.add_argument("--fit", action="store_true", help="show the whole clip instead of filling the box")
    ap.add_argument("--keep-bars", action="store_true", help="don't cut black bars off the clip")
    ap.add_argument("--music")
    ap.add_argument("--music-vol", type=float, default=0.15)
    ap.add_argument("--look", default="gadget", choices=LOOKS)
    ap.add_argument("--headline", default="DID YOU KNOW?")
    ap.add_argument("--max-len", type=float, default=8.0, help="seconds kept when no end/split is given")
    ap.add_argument("--title", default="")
    ap.add_argument("--description", default="")
    ap.add_argument("--credit", default="", help="e.g. IG/@creator")
    a = ap.parse_args(argv)

    if a.draft:
        print("draft:", draft_csv(a.draft, a.csv or str(Path(a.draft) / "shorts.csv")))
        return 0
    if not (a.name and a.handle):
        ap.error("--name and --handle are needed to render")
    chan = dict(name=a.name, handle=a.handle, avatar=a.avatar, verified=not a.no_verified,
                trim_bars=not a.keep_bars, music=a.music, music_vol=a.music_vol)
    if a.csv:
        made = run_csv(a.csv, a.out_dir, look=a.look, max_len=a.max_len, **chan)
    elif a.video:
        made = make_short(a.video, a.caption, a.out, start=a.start, end=a.end, parts=a.parts,
                          split_sec=a.split_sec, crop_y=a.crop_y, fit=a.fit, look=a.look,
                          headline=a.headline, max_len=a.max_len, title=a.title,
                          description=a.description, credit=a.credit, **chan)
    else:
        ap.error("give --video or --csv")
    print(f"{len(made)} short(s) made")
    return 0 if made else 1


if __name__ == "__main__":
    sys.exit(main())
