"""The host: one AI character kept the same in every picture by Flow reference images.

A host pack lives in out/prepper_host/hosts/<name>/:
  portrait.png   waist-up reference (face + clothes anchor)       -> attached to every picture/video with the host
  set.png        the host seated in his talking set               -> host / split / pip shots (still mode) + 2nd reference
  talk_*.mp4     optional Flow clips of the host talking (muted)  -> host / split / pip shots (talking mode)
  host.json      name, look sentence, tagline
"""
import hashlib
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def hosts_dir(style):
    """Where a style's host packs live. Installed app: the user's own data folder, because ROOT is inside the app there and
    every update replaced it, uploaded hosts included (Saad's Mac 2026-12-23: his host was gone and Theo came instead)."""
    old = ROOT / "out" / style / "hosts"
    if not getattr(sys, "frozen", False):
        return old
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / "SemanticYTStudio"
    elif sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "SemanticYTStudio"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "semantic-yt-studio"
    return base / "hosts" / style


HOSTS = hosts_dir("prepper_host")

DALE = {
    "voice": "Algenib",   # Flow's own voice (Voices tab: "Male, gravelly, low pitch"), the same in every clip
    "voice_performance": "calm, warm, unhurried rancher in his late fifties, plain-spoken, a little dry humour",
    "name": "Dale",
    "tagline": "30 years on a working ranch",
    "look": ("Dale, a weathered American man in his late fifties, short grey hair, short salt-and-pepper beard, deep smile lines, "
             "kind pale-blue eyes, broad shoulders, wearing a dark olive-green canvas work jacket open over a red-and-black buffalo "
             "check flannel shirt, worn dark jeans, brown leather work boots, no hat"),
    "set": ("seated on a wooden stool in a cosy home workshop: weathered barn-wood wall behind him, wooden shelves of mason jars, "
            "canned food, stacked water jugs and a hanging oil lantern, warm tungsten light"),
}
# words that mean the host is in the picture
HOST_WORDS = ("{host}", "dale", " he ", " him ", " his ", " she ", " her ", "host", "man ")


SHIPPED = Path(__file__).resolve().parent / "hosts"   # the packs that ship with the app (Dale)


def names():
    found = set()
    for root in (HOSTS, SHIPPED):
        if root.is_dir():
            found |= {p.name for p in root.glob("*") if (p / "portrait.png").is_file()}
    return sorted(found)


def _seed(name):
    """A shipped pack is copied once into the writable host folder (talking clips and new pictures are added there)."""
    src, dst = SHIPPED / name, HOSTS / name
    if not (src / "portrait.png").is_file():
        return
    # the shipped face and set win over an older pack this Mac made or kept (else each Mac shows a different host)
    try:
        dst.mkdir(parents=True, exist_ok=True)
        for f in src.iterdir():
            if not f.is_file():
                continue
            t = dst / f.name
            if not t.exists() or (f.suffix == ".png" and t.read_bytes() != f.read_bytes()):
                t.write_bytes(f.read_bytes())
    except OSError:
        pass


def load(name="dale"):
    _seed(name)
    d = HOSTS / name if (HOSTS / name / "portrait.png").is_file() else SHIPPED / name
    meta = dict(DALE)
    jf = d / "host.json"
    if jf.is_file():
        meta.update(json.loads(jf.read_text(encoding="utf-8")))
    elif name == "dale":
        try:
            d.mkdir(parents=True, exist_ok=True)
            jf.write_text(json.dumps(DALE, indent=1), encoding="utf-8")
        except OSError:
            pass
    meta["dir"] = str(d)
    meta["portrait"] = str(d / "portrait.png") if (d / "portrait.png").is_file() else None
    meta["set_image"] = str(d / "set.png") if (d / "set.png").is_file() else None
    stamp = None
    if meta.get("uploaded") and meta["portrait"]:
        # The owner's own picture is used as it is (2026-12-16: "it lifts the host and changes his background"): no Flow-made
        # set picture, no set text. His picture is the set; clips and host pictures made before this rule are made again.
        meta["set"] = ""
        meta["set_image"] = meta["portrait"]
        meta["background_as_is"] = True
        stamp = d / ".background_as_is"
        try:
            if not stamp.is_file():
                stamp.write_text("1", encoding="utf-8")
        except OSError:
            stamp = None
    meta["pack_time"] = max([Path(p).stat().st_mtime for p in (meta["portrait"], meta["set_image"], stamp) if p] or [0])
    meta["talk_clips"] = [str(p) for p in sorted(d.glob("talk_*.mp4")) if fresh(p, meta)]
    return meta


def fresh(path, meta):
    """False for a host clip / picture made before the current pack (an older face or set): it is made again."""
    try:
        return bool(path) and Path(path).stat().st_mtime >= float(meta.get("pack_time") or 0) - 1
    except OSError:
        return False


def file_id(path):
    """A short fingerprint of a picture's bytes ('' when it cannot be read)."""
    try:
        return hashlib.md5(Path(path).read_bytes()).hexdigest()[:8]
    except OSError:
        return ""


def make_set(meta, session, log=print, cancel=None):
    """An uploaded host has only his portrait: without a set picture every Flow picture and clip paints its own studio.
    Makes set.png once from the portrait (key tied to this face, so a new upload never gets an old set); returns meta."""
    from prepper_host import flow
    if meta.get("set_image") or not meta.get("portrait"):
        return meta
    he = "she" if meta.get("who") == "woman" else "he"
    k = f"ph_host_{Path(meta['dir']).name}_set_{file_id(meta['portrait'])}"
    job = {k: f"The {meta.get('who') or 'man'} from the reference picture, {meta['look']}, {meta['set']}. Medium shot from the "
              f"chest up, {he} looks straight into the camera mid-sentence with one hand raised in a small gesture, centred "
              f"framing. Photorealistic photo, soft cinematic light, true-to-life skin texture, no text, no logos."}
    for _try in range(2):
        if flow.have(k) or (cancel and cancel()):
            break
        log("prepper host: making the host's set picture with Flow" + (" (again)" if _try else ""))
        session.pictures(job, refs=[meta["portrait"]], cancel=cancel)
    got = flow.have(k)
    if got:
        (Path(meta["dir"]) / "set.png").write_bytes(Path(got).read_bytes())
        return load(Path(meta["dir"]).name)
    log("prepper host: WARNING no set picture for the host, so his pictures and clips may each show a different background")
    return meta


def import_picture(src, name, who="man", look="", set_text=None, voice=None):
    """A host from the owner's own picture (Upload host): it becomes the pack's portrait, Flow's face reference for every
    picture and clip. who = "man" / "woman" (she/he in the prompts, the Flow voice). A taken name gets a number, because
    Flow keeps pictures by host name. Returns the new pack folder name."""
    import re
    from PIL import Image, ImageOps
    title = re.sub(r"\s+", " ", str(name or "").strip()) or "Host"
    base = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_") or "host"
    key, n = base, 1
    while (HOSTS / key).exists() or (SHIPPED / key).exists() or key == "dale":
        n += 1
        key = f"{base}_{n}"
    if n > 1:
        title = f"{title} {n}"
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    d = HOSTS / key
    d.mkdir(parents=True, exist_ok=True)
    im.save(d / "portrait.png", "PNG")
    woman = who == "woman"
    noun = "woman" if woman else "man"
    meta = {"name": title, "who": noun, "tagline": "",
            "look": look.strip() or (f"{title}, the {noun} in the reference picture: the same face, hair, skin tone, age and "
                                     f"clothes as in that picture"),
            "set": set_text or "", "voice": voice or ("Aoede" if woman else "Algenib"),
            "voice_performance": f"calm, warm, plain-spoken {noun}, unhurried, a little dry humour",
            "uploaded": True}
    (d / "host.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return key


def clip_refs(meta):
    """References for a talking clip. A host with a set picture: that picture alone (it shows his face, clothes and room);
    sent beside the portrait (plain backdrop) Flow painted a new room for every clip (Food Files 2026-12-14, owner again
    2026-12-17). An uploaded host: his own picture, as it is."""
    if meta.get("set_image") and not meta.get("background_as_is"):
        return refs({k: v for k, v in meta.items() if k != "portrait"})
    return refs(meta)


def refs(meta):
    """Reference pictures for a picture/video that shows the host (unique file names: Flow's picker finds them by name)."""
    out = []
    for key, fname in (("portrait", "portrait.png"), ("set_image", "set.png")):
        if key == "set_image" and meta.get("background_as_is"):
            continue                       # the set IS his picture: one reference, his own background
        if meta.get(key):
            src = Path(meta[key])
            home = HOSTS / meta["name"].lower()
            try:
                home.mkdir(parents=True, exist_ok=True)
            except OSError:
                import tempfile
                home = Path(tempfile.gettempdir())
            # the picture's own fingerprint in the name: Flow's picker finds references by file name, and a project that
            # already holds an older 'saad_portrait.png' (an earlier upload) would hand Flow the old face / set
            uniq = home / f"{meta['name'].lower()}_{file_id(src)}_{fname}"
            if not uniq.is_file() or uniq.stat().st_mtime < src.stat().st_mtime:
                uniq.write_bytes(src.read_bytes())
            out.append(str(uniq))
    return out


# Any person in a picture is the host (owner 2026-12-17: "the character is the same in the video but not in the pictures"):
# a prompt that shows a man, a person, a prepper, "you", "I", a family ... gets his look and his reference picture, so Flow
# never paints a stranger. Product shots and empty places ("no people") stay without him.
PERSON_RX = re.compile(r"\b(?:you|your|yourself|i|i'm|i've|i'd|me|my|myself|person|someone|somebody|man|men|woman|women|guy|he|she|"
                       r"him|his|her|hands?|prepper|survivor|homesteader|rancher|farmer|hunter|hiker|camper|neighbou?r|dad|father|"
                       r"husband|people|family|shopper|customer|driver|host)\b", re.I)
NO_PEOPLE_RX = re.compile(r"\b(?:no|without|empty of)\s+(?:people|people's faces|person|persons|humans?|faces?|one|host)\b|\bnobody\b|\bno-one\b", re.I)


def shows_host(prompt, meta=None):
    p = f" {NO_PEOPLE_RX.sub(' ', str(prompt).lower())} "
    if any(w in p for w in HOST_WORDS):
        return True
    name = str((meta or {}).get("name") or "").strip().lower()
    if name and re.search(rf"\b{re.escape(name)}\b", p):
        return True
    return bool(PERSON_RX.search(p))


def expand(prompt, meta):
    """'{host} carries water' -> the fixed look sentence in place, so every picture describes him the same way."""
    p = str(prompt or "").strip()
    if "{host}" in p:
        return p.replace("{host}", meta["look"])
    if shows_host(p, meta):
        return (f"{meta['look']}. The person in this picture is this host from the reference picture, the same face, hair "
                f"and clothes, never a different person. {p}")
    return p
