"""Painted cast for the payback look: Flow paints each character as pose sheets (four poses in one picture, so the person stays the
same), and this cuts them into transparent poses the actor() rig uses.

    python3 -m agent_kit.paint_cast <project> [--only preston] [--first]      reads <project>/cast_art.json

cast_art.json: {"preston": {"key": "green", "look": "who they are and what they wear",
                            "sheets": [[["mug_smug", "standing, holding a steel tumbler, smug"], ... 4 poses], ...]}}
"neck": 138 (optional) is where a very big head ends, in units from the top of a 400-high person.
Pose names are <pose>_<face> or <pose>; add _talk for the mouth-open twin used while that person speaks. The FIRST pose of every
sheet must be a plain standing one (arms down): it sets the scale. Sheets 2+ are painted with sheet 1 as a reference picture.
Writes scenes/cast/<name>_<pose>.png and scenes/cast/art.js (export const ART). A painted sheet is never painted twice."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
KEYS = {"green": ((0, 255, 0), "pure bright green #00FF00"), "magenta": ((255, 0, 255), "pure bright magenta #FF00FF")}
STYLE = ("Character pose sheet for a modern American animated TV sitcom: clean 2D cel-shaded cartoon, bold even black outlines, flat colours with "
         "one soft shadow tone, adult character with natural proportions, expressive face")


def prompt(c: dict, sheet: list, ref: bool) -> str:
    poses = " ".join(f"({i + 1}) {d}." for i, (_, d) in enumerate(sheet))
    same = ("The same people as in the reference picture, in the same order, identical faces, hair, clothes and colours. " if c.get("group") else
            "The same character as in the reference picture, identical face, hair, clothes and colours. ") if ref else ""
    return (f"{STYLE}. {same}{c['look']}. Exactly {len(sheet)} separate full-body {'drawings of this one character' if not c.get('group') else 'people'} in a single row, left to right, all the "
            f"same size, head to shoes fully visible, feet on the same line, wide empty gaps between them, nothing overlapping: {poses} "
            f"Background is one flat {KEYS[c.get('key', 'green')][1]}, no floor, no shadow, no gradient. No text, no letters, no numbers, no labels, "
            f"no frames, no other people.")


def cut(sheet_png: Path, names: list, key: str, out_dir: Path, who: str) -> dict:
    """One sheet -> transparent poses. Returns {pose: {src, w, h, cx}} in actor units (a standing person is 400 high, feet at 0)."""
    import numpy as np
    from PIL import Image
    from scipy import ndimage
    im = Image.open(sheet_png).convert("RGB")
    im = im.resize((im.width * 2, im.height * 2), Image.LANCZOS)            # smoother edges for close shots
    a = np.asarray(im).astype(float)
    k = np.median(np.concatenate([a[:12].reshape(-1, 3), a[-12:].reshape(-1, 3)]), axis=0)      # the painted background's real colour
    d = np.sqrt(((a - k) ** 2).sum(2))
    alpha = np.clip((d - 60) / 70, 0, 1)
    lab, n = ndimage.label(ndimage.binary_dilation(alpha > 0.5, iterations=5))
    size = ndimage.sum(alpha > 0.5, lab, range(1, n + 1))
    want = len(names)
    big = [i + 1 for i in np.argsort(size)[::-1][:want]]
    if len(big) < want or size[big[-1] - 1] < 0.25 * size[big[0] - 1]:
        raise ValueError(f"{sheet_png.name}: found {n} drawings, expected {want} separate people")
    found = ndimage.find_objects(lab)
    boxes = {i: found[i - 1] for i in big}
    big.sort(key=lambda i: boxes[i][1].start)
    # small loose bits (sweat drops, a thrown hat) go with the nearest person
    centre = {i: (boxes[i][1].start + boxes[i][1].stop) / 2 for i in big}
    owner = np.zeros(n + 1, int)
    for i in range(1, n + 1):
        if i in boxes:
            owner[i] = i
        elif size[i - 1] > 60:
            sl = found[i - 1]
            owner[i] = min(big, key=lambda b: abs(centre[b] - (sl[1].start + sl[1].stop) / 2))
    own = owner[lab]
    # key colour out of the soft edge pixels
    rgb = a.copy()
    edge = (alpha > 0) & (alpha < 1)
    rgb[edge] = np.clip((a[edge] - k * (1 - alpha[edge][:, None])) / np.maximum(alpha[edge][:, None], 0.15), 0, 255)
    spill = (rgb[..., 1] - np.maximum(rgb[..., 0], rgb[..., 2])) if key == "green" else (np.minimum(rgb[..., 0], rgb[..., 2]) - rgb[..., 1])
    near = ndimage.binary_dilation(alpha < 0.05, iterations=5) & (alpha > 0) & (spill > 25)
    rgb[near] *= 0.25                                                       # a rim still tinted becomes part of the ink line
    out, unit = {}, None
    out_dir.mkdir(parents=True, exist_ok=True)
    for i, pose in zip(big, names):
        m = (own == i) & (alpha > 0)
        ys, xs = np.where(m)
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        if unit is None:
            unit = 400.0 / (y1 - y0)
        px = np.dstack([rgb, np.where(m, alpha, 0) * 255])[y0:y1, x0:x1].clip(0, 255).astype("uint8")
        f = out_dir / f"{who}_{pose}.png"
        Image.fromarray(px, "RGBA").save(f)
        feet = np.where(m[y0 + int((y1 - y0) * 0.86):y1].any(0))[0]
        out[pose] = {"src": f"/@scene/cast/{f.name}", "w": round((x1 - x0) * unit, 1), "h": round((y1 - y0) * unit, 1),
                     "cx": round(((feet.min() + feet.max()) / 2 - x0) * unit, 1),
                     "v": hashlib.md5(px.tobytes()).hexdigest()[:8]}        # changes with the picture, so its scenes are drawn again
    return out


def steady_twins(art: dict, cast_dir: Path, who: str, neck: float = 0) -> None:
    """Every <pose>_talk becomes <pose> with only the talking mouth and jaw on it. The two are painted separately, so arms, clothes and
    place differ a little (or a lot), and swapping them as the mouth moves makes the whole person shake. `neck` = where the
    head ends, in actor units from the top (cast_art.json "neck"; about 95 for normal people, 138 for the round-headed hero)."""
    import numpy as np
    from PIL import Image
    lo, hi = (neck - 8, neck + 10) if neck else (84, 112)
    for name in [k for k in art if k.endswith("_talk") and k[:-5] in art]:
        base, talk = art[name[:-5]], art[name]
        A, B = (Image.open(cast_dir / Path(q["src"]).name).convert("RGBA") for q in (base, talk))
        u = A.height / base["h"]                                             # pixels in one actor unit
        size = (max(1, round(talk["w"] * u)), max(1, round(talk["h"] * u)))
        B = B if abs(B.width - size[0]) <= 2 and abs(B.height - size[1]) <= 2 else B.resize(size, Image.LANCZOS)
        pre = lambda im: (lambda q: np.dstack([q[..., :3] * q[..., 3:] / 255, q[..., 3]]))(np.asarray(im).astype(np.float32))
        a, b = pre(A), pre(B)
        h, w = a.shape[:2]

        def put(dx, dy):
            o = np.zeros_like(a)
            x0, y0, x1, y1 = max(0, dx), max(0, dy), min(w, dx + b.shape[1]), min(h, dy + b.shape[0])
            o[y0:y1, x0:x1] = b[y0 - dy:y1 - dy, x0 - dx:x1 - dx]
            return o
        top, step = int(lo * 0.62 * u), max(1, int(u))                       # line the two up on the cap, hair and eyes
        err = lambda dx, dy, q=1: float(np.abs(a[:top:q, ::q] - put(dx, dy)[:top:q, ::q]).mean())
        gx, gy, reach = round((base["cx"] - talk["cx"]) * u), round((base["h"] - talk["h"]) * u), round(6 * u)
        gx, gy = min(((gx + i, gy + j) for i in range(-reach, reach + 1, step) for j in range(-reach, reach + 1, step)), key=lambda q: err(*q, 3))
        gx, gy = min(((gx + i, gy + j) for i in range(-step, step + 1) for j in range(-step, step + 1)), key=lambda q: err(*q))
        t = put(gx, gy)
        cols = np.where(a[: int(lo * 0.5 * u), :, 3].max(0) > 128)[0]
        mid = (cols.min() + cols.max()) / 2
        x, y = np.arange(w), np.arange(h)
        near = np.abs(x - mid) < 34 * u
        row = np.abs(a - t)[:, near].mean((1, 2))
        row = np.convolve(row, np.ones(int(3 * u)) / int(3 * u), "same")
        best = lambda p, q: int(p * u) + int(np.argmin(row[int(p * u): int(q * u)]))      # join where the two agree best
        brow, seam = best(lo * 0.58, lo * 0.7), best(lo, hi)                  # under the eyes .. under the chin
        down = (np.clip((seam - y) / (2 * u) + 0.5, 0, 1) * np.clip((y - brow) / (2 * u) + 0.5, 0, 1))[:, None]
        side = np.clip((46 * u - np.abs(x - mid)) / (3 * u), 0, 1)[None, :]
        m = (down * side)[..., None]                                         # a raised hand beside the face stays as it was
        o = a * (1 - m) + t * m
        o[..., :3] = o[..., :3] * 255 / np.maximum(o[..., 3:], 1)
        px = o.clip(0, 255).round().astype("uint8")
        Image.fromarray(px, "RGBA").save(cast_dir / Path(talk["src"]).name)
        art[name] = {**base, "src": talk["src"], "v": hashlib.md5(px.tobytes()).hexdigest()[:8]}


def _flow_mode() -> str:
    """Settings -> Flow, as the app picks it: agent (default on: many pictures per request) > ui > rpc. FLOW_PAINT_MODE wins."""
    import json
    import os
    import sys
    if os.environ.get("FLOW_PAINT_MODE") in ("agent", "ui", "rpc"):
        return os.environ["FLOW_PAINT_MODE"]
    f = Path.home() / ".videogen" / "settings.json" if getattr(sys, "frozen", False) else REPO / "settings.json"
    try:
        s = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    except (OSError, ValueError):
        s = {}
    return "agent" if s.get("flow_agent_images", True) else ("ui" if s.get("flow_ui_mode", True) else "rpc")


def _run_flow(jf: Path, sheets: Path, log) -> int:
    """Send one job. Uses the running Flow engine, or starts one and stops only that one."""
    import os
    import time

    from toontales import runner as tt
    env, started = {**os.environ, "FLOW_ALLOW_REAL_CREDITS": "1", "FLOW_PAINT_MODE": _flow_mode()}, None
    if not tt._flow_up():
        log("starting the Flow engine")
        started = subprocess.Popen(["node", "server.js"], cwd=str(tt.FLOW), stdout=open(sheets / "engine.log", "ab"), stderr=subprocess.STDOUT,
                                   start_new_session=True)
        for _ in range(30):
            if tt._flow_up():
                break
            time.sleep(1)
    try:
        proc = subprocess.Popen(["node", str(HERE / "paint_sheets.mjs"), str(jf)], cwd=str(REPO), env=env, text=True,
                                encoding="utf-8", errors="replace", stdout=subprocess.PIPE, stderr=subprocess.STDOUT)   # node writes UTF-8; a Chinese/other-locale Windows would read it as GBK
        for ln in proc.stdout:
            if ln.startswith("SHEET "):
                _, name, path = ln.strip().split(" ", 2)
                shutil.copyfile(path, sheets / f"{name}.png")
                log(f"painted {name}")
            else:
                log(ln.rstrip()[:300])
        return proc.wait()
    finally:
        if started is not None:
            tt._stop(started)
            try:
                started.wait(60)                              # fully gone, so the next batch never talks to a closing engine
            except subprocess.TimeoutExpired:
                log("the Flow engine is still closing")


def paint(project: str | Path, only: str = "", first: bool = False, log=print) -> dict:
    P = Path(project).resolve()
    spec = json.loads((P / "cast_art.json").read_text(encoding="utf-8"))
    sheets = P / "cast"
    sheets.mkdir(exist_ok=True)
    who = [w for w in spec if not only or w in only.split(",")]
    for stage in (0, 1):                                      # sheet 1 of everyone, then the rest with sheet 1 as the reference
        if stage and first:
            break
        todo = []
        for w in who:
            for i, sh in enumerate(spec[w]["sheets"]):
                if (i > 0) != bool(stage) or (sheets / f"{w}_{i + 1}.png").exists():
                    continue
                ref = sheets / f"{w}_1.png"
                if stage and not ref.exists():
                    continue
                todo.append({"name": f"{w}_{i + 1}", "prompt": prompt(spec[w], sh, bool(stage)), "refs": [str(ref)] if stage else []})
        if not todo:
            continue
        log(f"painting {len(todo)} pose sheet(s) with Flow: {', '.join(t['name'] for t in todo)}")
        jf = sheets / "job.json"
        jf.write_text(json.dumps({"id": f"cast_{P.name}", "raw": str(sheets / "raw"), "sheets": todo}, indent=1), encoding="utf-8")
        code = _run_flow(jf, sheets, log)
        if code == 4:
            raise RuntimeError("Flow is busy with another job; nothing was sent. Try again when it is done.")
    art = {}
    for w in who if only else spec:
        for i, sh in enumerate(spec[w]["sheets"]):
            f = sheets / f"{w}_{i + 1}.png"
            if f.exists():
                try:
                    art.setdefault(w, {}).update(cut(f, [p for p, _ in sh], spec[w].get("key", "green"), P / "scenes" / "cast", w))
                except ValueError as exc:
                    log(f"PROBLEM {exc}: move that sheet away and paint it again")
    for w, poses in art.items():
        steady_twins(poses, P / "scenes" / "cast", w, float(spec[w].get("neck", 0)))
    af = P / "scenes" / "cast" / "art.js"
    if af.exists():                                           # keep the people this run did not touch
        old = json.loads(af.read_text(encoding="utf-8").split("=", 1)[1].rstrip().rstrip(";"))
        art = {**old, **{w: {**old.get(w, {}), **v} for w, v in art.items()}}
    af.parent.mkdir(parents=True, exist_ok=True)
    text = "export const ART = " + json.dumps(art, indent=1) + ";\n"
    if not af.exists() or af.read_text(encoding="utf-8") != text:      # untouched when nothing changed: finished clips stay valid
        af.write_text(text, encoding="utf-8")
    lost = [f"{w}_{i + 1}" for w in who for i in range(1 if first else len(spec[w]["sheets"])) if not (sheets / f"{w}_{i + 1}.png").exists()]
    if lost:
        log("NOT PAINTED: " + ", ".join(lost) + " (run the same command again)")
    log("poses: " + ", ".join(f"{w} {len(v)}" for w, v in art.items()))
    return art


def check_sheet(project: str | Path) -> str:
    """Every cut pose with its name, on sky blue, so a green rim or a missing hand shows."""
    from PIL import Image, ImageDraw
    P = Path(project).resolve()
    files = sorted((P / "scenes" / "cast").glob("*.png"))
    if not files:
        return ""
    o = Image.new("RGB", (1800, 340 * ((len(files) + 8) // 9)), (120, 170, 210))
    d = ImageDraw.Draw(o)
    for i, f in enumerate(files):
        q = Image.open(f).convert("RGBA")
        q.thumbnail((195, 300))
        x, y = (i % 9) * 200, (i // 9) * 340
        o.paste(q, (x, y + 20), q)
        d.text((x + 4, y + 4), f.stem, fill="black")
    out = P / "cast" / "check.jpg"
    o.save(out, quality=88)
    return str(out)


if __name__ == "__main__":
    a = sys.argv[1:]
    paint(a[0], only=a[a.index("--only") + 1] if "--only" in a else "", first="--first" in a)
