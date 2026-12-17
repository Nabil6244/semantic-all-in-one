"""Strict scene checks for cartoon2d episodes (owner audit 2026-12-16, "Potty Training & Good Habits").

The build fails (render.py load, when the render json has "strict_places": true, as every ch3 Episode writes) on:
  - a missing background, a default / placeholder picture, or two places sharing one picture (a fallback to a previous
    place's background)
  - a background that is not in the manifest art/bg/tags.json and whose file name names no kind of place (unmapped)
  - a place whose name / title card / arrival line says what it is (bathroom, kitchen, bedroom, playground, garden,
    playroom, park) on a background not tagged as that kind: "Park Bathroom!" on an outdoor park picture
  - a bathroom with no toilet / potty set prop (ep.place(..., set=[...]))
  - a goal item whose words name a landmark the background has an anchor for ("on top of the fridge", "on the big
    toilet") but that is not put on that anchor
  - "I swung up high" said by somebody who is not riding the swing (the rider follows the script's beat)
  - the title's promise ("promise": {"kind": "bathroom", "song": true, "within": 90}) not kept: the first scene of that kind
    and the first real song must start inside the first `within` seconds

problems(render_json_dict, timeline_dict) -> [str]
python3 cartoon2d/scene_guard.py <render.json>
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "cartoon2d" / "art" / "bg" / "tags.json"
KINDS = {
    "bathroom": ["bathroom", "toilet", "potty", "loo", "restroom", "washroom"],
    "kitchen": ["kitchen", "breakfast", "fridge"],
    "bedroom": ["bedroom", "bedtime"],
    "playground": ["playground", "swings?", "slide"],
    "garden": ["garden"],
    "playroom": ["playroom"],
}
DEFAULT_WORDS = ("default", "placeholder", "fallback", "missing", "blank")
TOILET_WORDS = ("toilet", "potty")
ANCHOR_WORDS = {"fridge": "fridge_top", "toilet": "toilet", "potty": "potty", "sink": "sink", "tree": "tree"}


def manifest():
    return json.loads(MANIFEST.read_text()) if MANIFEST.is_file() else {}


def bg_info(path, man=None):
    """{"tags": [...], "anchors": {...}} of a background: the manifest's entry, else kinds read off the file name."""
    man = manifest() if man is None else man
    name = Path(path).name
    if name in man:
        return dict(man[name], mapped=True)
    stem = Path(path).stem.lower()
    tags = [k for k, ws in KINDS.items() if any(re.search(rf"(^|_){w}($|_)", stem) for w in ws)]
    return {"tags": tags, "anchors": {}, "mapped": bool(tags)}


def kind_of(words):
    low = " ".join(words).lower()
    found = []
    for k, ws in KINDS.items():
        if any(re.search(rf"\b{w}\b", low) for w in ws):
            found.append(k)
    if "bathroom" in found:                           # "the potty in the bathroom": a bathroom, not a kitchen
        return "bathroom"
    return found[0] if found else None


def place_words(name, lines):
    """What a place says it is: its name, its title card and the arrival line that opens it."""
    words = [name]
    for ln in lines:
        if ln.get("place") == name:
            words += [str(ln.get("title") or "").replace("-\n", "").replace("\n", " "), ln.get("text", "")]
            break
    return words


def problems(st, tl):
    out = []
    man = manifest()
    places = st.get("places") or {}
    lines = tl["lines"]
    seen = {}
    for name, pl in places.items():
        bg = pl["background"]
        f = ROOT / bg
        if not f.is_file():
            out.append(f"place '{name}': background {bg} is missing")
            continue
        if any(w in f.stem.lower() for w in DEFAULT_WORDS):
            out.append(f"place '{name}': background {bg} is a default / placeholder picture")
        if bg in seen:
            out.append(f"place '{name}': uses the same background as '{seen[bg]}' ({bg}): a fallback, paint its own")
        seen.setdefault(bg, name)
        info = bg_info(bg, man)
        if not info["mapped"]:
            out.append(f"place '{name}': background {Path(bg).name} is unmapped (add it to art/bg/tags.json)")
        kind = kind_of(place_words(name, lines))
        if kind and kind not in info["tags"]:
            out.append(f"place '{name}' is a {kind} but its background {Path(bg).name} shows {info['tags'] or 'nothing known'}")
        painted = any(w in info["tags"] for w in TOILET_WORDS)          # a toilet painted into the picture (tagged)
        if kind == "bathroom" and not painted and not any(any(w in sp["pic"] for w in TOILET_WORDS)
                                                          for sp in pl.get("set") or []):
            out.append(f"place '{name}' is a bathroom with no toilet / potty (paint one, tag it, or ep.place(..., set=[...]))")
    # goal items on the landmark their words name
    cur = st.get("start_place")
    for ln in lines:
        cur = ln.get("place") or cur
        f = ln.get("find")
        if not f or cur not in places:
            continue
        anchors = bg_info(places[cur]["background"], man).get("anchors", {})
        sets = {sp["pic"] for sp in places[cur].get("set") or []}
        low = ln["text"].lower()
        for word, an in ANCHOR_WORDS.items():
            if not re.search(rf"\b{word}\b", low):
                continue
            has = an in anchors or any(word in p for p in sets)
            if has and f.get("anchor") not in (an, *[p for p in sets if word in p]):
                out.append(f"{ln['start']:.1f}s '{ln['text'][:50]}': the item must sit on the {word} "
                           f"(stuck(..., at='{an}'), got {f.get('anchor') or 'a free spot'})")
            break
    # the rider follows the script: "I swung up high" needs the speaker on the swing
    rides = []
    for ln in lines:
        g = ln.get("game") or {}
        if g.get("type") in ("swing", "slide"):
            who = g["who"] if isinstance(g["who"], list) else [g["who"]]
            rides += [(w, g["type"], ln["start"]) for w in who]
    for ln in lines:
        m = re.search(r"\bI (swung|slid|went down the slide|rode)\b", ln["text"])
        if m:
            kind = "swing" if m.group(1) == "swung" else "slide"
            if not any(w == ln["who"] and k == kind and t0 <= ln["start"] + 0.5 and ln["start"] - t0 < 60
                       for w, k, t0 in rides):
                out.append(f"{ln['start']:.1f}s {ln['who']} says '{m.group(0)}' but never rides the {kind} "
                           f"(game={{'type': '{kind}', 'who': '{ln['who']}'}})")
    # the title's promise early
    pr = st.get("promise") or {}
    if pr:
        within = float(pr.get("within", 90))
        if pr.get("kind"):
            first = next((ln["start"] for ln in lines if ln.get("place") and
                          kind_of(place_words(ln["place"], lines)) == pr["kind"]), None)
            if first is None or first > within:
                out.append(f"the title promises a {pr['kind']} scene: the first one starts at "
                           f"{'never' if first is None else f'{first:.0f}s'} (must be by {within:.0f}s)")
        if pr.get("song"):
            first = next((ln["start"] for ln in lines if ln.get("song")), None)
            if first is None or first > within:
                out.append(f"the title promises a song: the first real song starts at "
                           f"{'never' if first is None else f'{first:.0f}s'} (must be by {within:.0f}s)")
    return out


if __name__ == "__main__":
    st = json.loads(Path(sys.argv[1]).read_text())
    tl = json.loads((ROOT / st["timeline"]).read_text())
    ps = problems(st, tl)
    for p in ps:
        print("SCENE", p)
    print("SCENE CHECK", "OK" if not ps else f"{len(ps)} problems")
    sys.exit(1 if ps else 0)
