"""fed_case: the thumbnail and the YouTube text (title, description, chapters, credits, tags) in the pattern the look was learned from."""
from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
TITLE = re.compile(r"^(FBI|DEA|IRS|ATF|Feds|ICE|U\.S\. Marshals|Secret Service|Homeland Security)\b.*\b(Arrests?|Raids?|Busts?|Catch(es)?|Charges?|Indicts?|Takes? Down)\b.+ [—–-] .+", re.I)
_HYPE = re.compile(r"breaking", re.I)

_PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
@font-face{font-family:Anton;src:url('/agent_kit/looks/fed_case/fonts/Anton-Regular.ttf')}*{box-sizing:border-box}
body{margin:0;width:1280px;height:720px;overflow:hidden;position:relative;font-family:Anton,Impact,sans-serif;text-transform:uppercase;background:#111}
.bg{position:absolute;inset:0;width:1280px;height:720px;object-fit:cover;filter:saturate(1.22) contrast(1.06) brightness(%(bright)s);transform-origin:%(x)s%% %(y)s%%;transform:scale(%(zoom)s)}
.tag{position:absolute;left:0;bottom:176px;background:#e01b22;color:#fff;font-size:44px;padding:0 44px 2px 26px;clip-path:polygon(0 0,100%% 0,95%% 100%%,0 100%%)}
.bar{position:absolute;left:0;right:0;bottom:40px;height:138px;background:#fff;display:flex;align-items:center;gap:24px;padding-left:24px;white-space:nowrap;line-height:1}
.bar b{font-weight:400;color:#0d1b3e}.bar i{font-style:normal;color:#e01b22}.fit{font-size:100px;transform-origin:left center}
.logo{background:#0d1b3e;color:#fff;font-size:35px;line-height:1.05;padding:12px 16px;text-align:center}.logo i{color:#ffd21a}
.st{position:absolute;left:0;right:0;bottom:0;height:40px;background:#a30f16;color:#fff;font:700 25px Arial;letter-spacing:2px;display:flex;align-items:center;justify-content:center;white-space:nowrap}
.il{position:absolute;right:0;top:0;background:#000;color:#fff;font:700 20px Arial;padding:6px 12px}
</style></head><body><img class="bg" id="bg" src=%(src)s>%(arrow)s%(tag)s
<div class="bar"><div class="logo">%(b1)s<br><i>%(b2)s</i></div><div class="fit"><b>%(lead)s</b> <i>%(shock)s</i></div></div>
<div class="st">%(strip)s</div>%(mark)s
<script>window.sceneReady = Promise.all([document.fonts.load('100px Anton'), document.getElementById('bg').decode()]);
window.renderAt = async () => { const e = document.querySelector('.fit'); e.style.transform = 'none'; const r = e.getBoundingClientRect(),
 k = Math.min((1256 - r.left) / r.width, 1.55); e.style.transform = `scale(${k}, ${Math.min(k, 1.32)})`; };</script></body></html>"""


def thumbnail(project: str, picture: str, lead: str, shock: str, tag: str = "", strip: str = "", name: str = "A", arrow: list | None = None,
              zoom: float = 1.1, x: float = 50, y: float = 40, bright: float = 1.05, real_photo: bool = False) -> str:
    """youtube/thumbnail_<name>.jpg (1280x720): a bright picture, a yellow arrow, a white news banner with 3-6 words."""
    P = Path(project).expanduser().resolve()
    f = Path(picture).expanduser()
    f = f if f.is_absolute() else next((q for q in (P / picture, P / "media" / picture, P / "media" / "paint" / f"{picture}.png") if q.is_file()), P / picture)
    if not f.is_file():
        raise FileNotFoundError(f"no picture: {f}")
    words = f"{lead} {shock}".split()
    if not lead.strip() or not shock.strip() or len(words) > 6:
        raise ValueError(f"the banner takes 3-6 words in two parts (lead + shock); got {len(words)}: {' '.join(words)}")
    if _HYPE.search(" ".join((lead, shock, tag, strip))):
        raise ValueError("no BREAKING NEWS on an old case: say what happened instead")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,20}", str(name)):
        raise ValueError("name: letters and numbers only, for example A")
    try:
        brand = str(json.loads((P / "plan.json").read_text(encoding="utf-8")).get("brand") or "CASE FILES")
    except (OSError, ValueError):
        brand = "CASE FILES"
    b1, _, b2 = brand.partition(" ")
    a = [float(v) for v in arrow] if arrow else []
    if a and len(a) != 3:
        raise ValueError("arrow = [x, y, degrees]: where it starts on 1280x720 and which way it points (0 = right)")
    svg = (f'<svg style="position:absolute;left:{a[0]}px;top:{a[1]}px;transform:rotate({a[2]}deg);filter:drop-shadow(0 4px 6px #000a)" width="190" height="110">'
           '<path d="M6 36H110V6L184 55L110 104V74H6Z" fill="#ffe100" stroke="#111" stroke-width="6" stroke-linejoin="round"/></svg>') if a else ""
    esc = html.escape
    Y = P / "youtube"
    Y.mkdir(exist_ok=True)
    page = Y / f".thumbnail_{name}.html"
    page.write_text(_PAGE % {"bright": float(bright), "x": float(x), "y": float(y), "zoom": float(zoom), "src": '"' + esc("/@fs" + f.resolve().as_posix()) + '"', "arrow": svg,
                             "tag": f'<div class="tag">{esc(tag)}</div>' if tag else "", "b1": esc(b1), "b2": esc(b2), "lead": esc(lead), "shock": esc(shock), "strip": esc(strip),
                             "mark": "" if real_photo else '<div class="il">ILLUSTRATION</div>'}, encoding="utf-8")
    tmp = Y / f".still_{name}"
    r = subprocess.run(["node", str(HERE / "scene.mjs"), "--html", str(page), "--stills", "0", "--outdir", str(tmp), "--w", "1280", "--h", "720"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    ev = [json.loads(l) for l in r.stdout.splitlines() if l.startswith("{")]
    if not ev or ev[-1].get("event") != "done" or ev[-1].get("errors"):
        raise RuntimeError(str((ev[-1] if ev else {}).get("message") or (ev[-1] if ev else {}).get("errors") or r.stderr[-500:]))
    from PIL import Image
    out = Y / f"thumbnail_{name}.jpg"
    with Image.open(ev[-1]["stills"][0]) as im:
        im = im.convert("RGB")
        for q in (93, 85, 75, 60):                      # YouTube takes 2 MB at most
            im.save(out, quality=q)
            if out.stat().st_size < 1_950_000:
                break
    shutil.rmtree(tmp, ignore_errors=True)
    page.unlink(missing_ok=True)
    return f"{out}\nOpen it, also at 246 px wide: can the banner be read, does the arrow point at the right thing, is the scene bright?"


def _clock(t: float, long: bool) -> str:
    t = int(t)
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if long else f"{t // 60}:{t % 60:02d}"


def metadata(project: str, titles: list, description: str, sources: list, tags: list, pinned: str, opening: str = "",
             chapters: list | None = None, credits: str = "", hashtags: list | None = None) -> str:
    """youtube/metadata.txt. Chapter times come from the finished plan, music credits from the tracks the film used."""
    P = Path(project).expanduser().resolve()
    plan = json.loads((P / "plan.json").read_text(encoding="utf-8"))
    scenes = plan["scenes"]
    turns = [s for s in scenes if s.get("tpl") == "chapter"]
    if chapters and len(chapters) != len(turns):
        raise ValueError(f"the film has {len(turns)} chapter cards, you gave {len(chapters)} chapter names (the opening's name goes in `opening`)")
    names = chapters or [s.get("chapter") or (s.get("shows") or ["Chapter"])[0] for s in turns]
    rows = [(0.0, opening or str(titles[0]).split(" — ")[0])] + [(float(s["start"]), str(n)) for s, n in zip(turns, names)]
    end, warn = float(scenes[-1]["end"]), []
    for (a, n), z in zip(rows, [r[0] for r in rows[1:]] + [end]):
        if z - a < 10:
            warn.append(f"chapter {n!r} is {z - a:.0f}s long; YouTube needs 10 s or more")
    if len(rows) < 3:
        warn.append("YouTube shows chapters only when there are three or more")
    for t in titles:
        if len(t) > 100:
            raise ValueError(f"title over 100 characters ({len(t)}): {t}")
        if _HYPE.search(t):
            raise ValueError(f"no BREAKING on an old case: {t}")
        if not TITLE.match(t):
            warn.append(f"title does not follow the channel's pattern (FBI/DEA Arrests|Raids|Busts <powerful person or place> — <one shocking detail>): {t}")
    if "<" in description or ">" in description:
        raise ValueError("YouTube refuses < and > in a description")
    tag_line = ",".join(x.strip() for x in tags if x.strip())
    if len(tag_line) + 2 * sum(" " in x for x in tag_line.split(",")) > 500:      # YouTube counts quotes round a tag with spaces
        raise ValueError(f"tags: {len(tag_line)} characters with their quotes over YouTube's 500; drop a few")
    if not sources:
        warn.append("no sources given: list the court and Justice Department pages the script was checked against")
    music = (P / "credits.txt").read_text(encoding="utf-8").strip() if (P / "credits.txt").exists() else ""
    if not music:
        warn.append("no credits.txt yet: join the film first, then call this again so the music is credited")
    notes = ["An indictment is not proof of guilt."] + ([credits.strip()] if credits.strip() else [])
    if any("ILLUSTRATION" in p.read_text(encoding="utf-8") for p in (P / "scenes").glob("*.html")):
        notes.append('Scenes and thumbnail pictures marked "Illustration" are computer-generated, not real photographs.')
    if json.loads((P / "voice" / "sentences.json").read_text(encoding="utf-8")).get("bites") and any(
            b.get("translated") for b in json.loads((P / "voice" / "sentences.json").read_text(encoding="utf-8"))["bites"]):
        notes.append("Voices in another language are translated in the captions.")
    notes.append("The narrator is a computer-generated voice.")
    long = end >= 3600
    line = "-" * 60
    body = "\n".join([description.strip(), "", "CHAPTERS", *(f"{_clock(t, long)} {n}" for t, n in rows), "", "SOURCES", *map(str, sources), "", *notes,
                      *(["", music] if music else []), "", " ".join("#" + h.lstrip("#") for h in (hashtags or ["TrueCrime", "FBI"]))])
    if len(body) > 5000:
        raise ValueError(f"the description is {len(body)} characters; YouTube takes 5,000")
    thumbs = [p.name for p in sorted((P / "youtube").glob("thumbnail_*.jpg"))]
    if not thumbs:
        warn.append("no thumbnail yet: call `thumbnail`")
    out = P / "youtube" / "metadata.txt"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(["TITLE (use the first; the others are for testing)", *(f"{i}. {t}" for i, t in enumerate(titles, 1)), "",
                              "THUMBNAIL", ", ".join(thumbs) or "none yet", "", "DESCRIPTION (copy everything between the lines)", line, body, line, "",
                              f"TAGS ({len(tag_line)} of 500 characters)", tag_line, "", "PINNED COMMENT", pinned.strip(), ""]), encoding="utf-8")
    return "\n".join([str(out), *(f"- check: {w}" for w in warn), "", body[:900]])
