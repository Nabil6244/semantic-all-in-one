"""3 moments of every shot of the kitchen film -> stills/film_a.jpg, film_b.jpg.  python3 stickman/story/film_sheet.py [shot,shot]"""
import json, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PIL import Image, ImageDraw
R = Path(__file__).resolve().parents[2]; O = R / "out/whatif_story/kitchen"; F = O / "stills/film"
d = json.loads((O / "lines.json").read_text()); L = {l["id"]: l for l in d["lines"]}
s, e, w = (lambda i: L[i]["start"]), (lambda i: L[i]["end"]), (lambda i, n: L[i]["words"][n][1])
SH = [(m[1], eval(m[2])) for m in re.finditer(r"^  \['(\w+)', (.+?), \(u, k", (R / "stickman/story/kitchen_film.js").read_text(), re.M)]
ends = [x[1] for x in SH[1:]] + [d["seconds"]]; (O / "shots.json").write_text(json.dumps([[n, round(a, 3), round(b, 3)] for (n, a), b in zip(SH, ends)]))
only = sys.argv[1].split(",") if sys.argv[1:] else None
rows = [(n, [round(a + (b - a) * q, 2) for q in (0.12, 0.5, 0.92)]) for (n, a), b in zip(SH, ends) if not only or n in only]
ts = [t for r in rows for t in r[1]]
def go(part): return subprocess.run(["node", "agent_kit/scene.mjs", "--html", "stickman/story/kitchen_film.html", "--stills", ",".join(map(str, part)), "--outdir", str(F)], cwd=R, capture_output=True, text=True).stdout.strip().splitlines()[-1][-160:]
with ThreadPoolExecutor(3) as ex: print(list(ex.map(go, [ts[i::3] for i in range(3)])))
half = (len(rows) + 1) // 2 if len(rows) > 8 else len(rows)
for tag, part in (("a", rows[:half]), ("b", rows[half:])):
    if not part: continue
    im = Image.new("RGB", (3 * 564, len(part) * 320)); dr = ImageDraw.Draw(im)
    for y, (n, tt) in enumerate(part):
        for x, t in enumerate(tt): im.paste(Image.open(F / f"kitchen_film_t{t:.2f}.png").convert("RGB").resize((560, 315)), (x * 564, y * 320))
        dr.text((6, y * 320 + 4), f"{n} {tt[0]}", fill="red")
    im.save(O / f"stills/film_{tag}.jpg", quality=85)
