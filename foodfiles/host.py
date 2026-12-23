"""The Food Files host: our own AI presenter, kept the same in every picture and clip by Flow reference pictures.

Not the reference channel's host: different face, clothes, set and light. The pack lives in out/foodfiles/hosts/<name>/
(installed app: the user's data folder, prepper_host.host.hosts_dir):
  portrait.png   waist-up anchor (face + clothes)         made by Flow on the first Generate (no references)
  set.png        the host at his desk in the studio set   made by Flow with the portrait as reference
  talk_*.mp4     optional silent talking loops            (Flow video credits, made once)
  host.json      name, look, set, Flow voice
A shipped pack in foodfiles/hosts/<name>/ (if any) is copied there once.
"""
import json
import re
from pathlib import Path

from prepper_host import host as _ph

ROOT = Path(__file__).resolve().parents[1]
HOSTS = _ph.hosts_dir("foodfiles")      # outside the installed app, so an update never deletes an uploaded host
SHIPPED = Path(__file__).resolve().parent / "hosts"

THEO = {
    "name": "Theo",
    "tagline": "reads the recall notices so you don't have to",
    "look": ("Theo, an American man in his early thirties, short wavy dark-brown hair, neat short beard, warm brown eyes, "
             "friendly expressive face, wearing a mustard-yellow crewneck sweatshirt over a white t-shirt collar, "
             "a thin silver watch, no hat, no glasses"),
    "set": ("seated at a dark walnut desk with a black podcast microphone on a boom arm in front of him, in a cosy small studio: "
            "behind him a wall of open wooden shelves with glass jars of colourful candy, vintage cereal boxes and old soda "
            "bottles, a warm orange practical lamp on one side and a soft teal glow on the other, shallow depth of field"),
    "voice": "Achird",   # must be a name in Flow's Voices tab (Puck is not)
    "voice_performance": "upbeat, quick and conversational American man in his early thirties, curious, a little sarcastic",
}
LOOK = ("Photorealistic photo, shot on a full-frame camera with a 35mm lens, soft cinematic light, shallow depth of field, "
        "true-to-life skin texture, no text, no logos, no watermark.")


def pack_dir(name):
    return HOSTS / name.lower()


def load(name="theo"):
    """The host meta (same keys as Prepper Host's, so its Flow voice and clip code work unchanged)."""
    name = (name or "theo").lower()
    d = pack_dir(name)
    src = SHIPPED / name
    if src.is_dir():
        # the shipped pack is the host's one face and set on every Mac: its pictures replace a pack another Mac's Flow
        # made on its own (a different face / background each machine); other files are copied only when missing
        try:
            d.mkdir(parents=True, exist_ok=True)
            for f in src.iterdir():
                if not f.is_file():
                    continue
                dst = d / f.name
                if not dst.exists() or (f.suffix == ".png" and dst.read_bytes() != f.read_bytes()):
                    dst.write_bytes(f.read_bytes())
        except OSError:
            pass
    meta = dict(THEO) if name == "theo" else {"name": name.title(), "tagline": "", "look": name, "set": THEO["set"]}
    jf = d / "host.json"
    if jf.is_file():
        meta.update(json.loads(jf.read_text(encoding="utf-8")))
    else:
        try:
            d.mkdir(parents=True, exist_ok=True)
            jf.write_text(json.dumps(meta, indent=1), encoding="utf-8")
        except OSError:
            pass
    meta["dir"] = str(d)
    meta["portrait"] = str(d / "portrait.png") if (d / "portrait.png").is_file() else None
    meta["set_image"] = str(d / "set.png") if (d / "set.png").is_file() else None
    stamp = None
    if meta.get("uploaded") and meta["portrait"] and meta.get("keep_background", True):
        # The owner's own picture is used as it is, background included (owner 2026-12-17, said many times): no Flow-made
        # studio (Theo's set) behind him. His picture is the set; clips and poses made before this rule are made again.
        meta["set"] = ""
        meta["set_image"] = meta["portrait"]
        meta["background_as_is"] = True
        stamp = d / ".background_as_is"
        try:
            if not stamp.is_file():
                stamp.write_text("1", encoding="utf-8")
        except OSError:
            stamp = None
    meta["talk_clips"] = [str(p) for p in sorted(d.glob("talk_*.mp4"))]
    meta["pack_time"] = max([Path(p).stat().st_mtime for p in (meta["portrait"], meta["set_image"], stamp) if p] or [0])
    return meta


def keeps_background(key):
    """True when an uploaded host's own picture background is kept (the default); False = Flow paints his studio set."""
    try:
        meta = json.loads((pack_dir(key) / "host.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return True
    return bool(meta.get("keep_background", True))


def set_keep_background(key, on):
    """The page's "Keep my picture's background" switch, saved in the host's host.json (uploaded hosts only)."""
    jf = pack_dir(key) / "host.json"
    try:
        meta = json.loads(jf.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not meta.get("uploaded"):
        return False
    meta["keep_background"] = bool(on)
    jf.write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return True


def place(meta):
    """Where the host is in a prompt: his set, or (his own uploaded picture) exactly that picture's background."""
    from prepper_host import flowvoice as _fv
    return _fv.place_words(meta).strip()


def fresh(path, meta):
    """False for a host clip / picture made before the current pack (an older face or set): it is made again."""
    try:
        return bool(path) and Path(path).stat().st_mtime >= float(meta.get("pack_time") or 0) - 1
    except OSError:
        return False


def import_picture(src, name, who="man", look="", set_text=None, voice=None):
    """A host from the owner's own picture: it becomes the pack's portrait (Flow then makes the set picture, poses and
    clips from it as the reference). Returns the new pack folder name. A taken name gets a number (Maya 2), because Flow
    keeps its pictures by host name and an old pack's set / poses / clips would show the old face."""
    import re
    from PIL import Image, ImageOps
    title = re.sub(r"\s+", " ", str(name or "").strip()) or "Host"
    base = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_") or "host"
    key, n = base, 1
    while pack_dir(key).exists() or (SHIPPED / key).exists() or key == "theo":
        n += 1
        key = f"{base}_{n}"
    if n > 1:
        title = f"{title} {n}"
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    d = pack_dir(key)
    d.mkdir(parents=True, exist_ok=True)
    im.save(d / "portrait.png", "PNG")
    woman = who == "woman"
    meta = {"name": title, "who": "woman" if woman else "man", "tagline": "",
            "look": look.strip() or (f"{title}, the {'woman' if woman else 'man'} in the reference picture: the same face, hair, "
                                     f"skin tone, age and clothes as in that picture"),
            "set": set_text or THEO["set"], "voice": voice or ("Aoede" if woman else "Achird"),
            "voice_performance": f"warm, clear and friendly {'woman' if woman else 'man'}, conversational and curious",
            "uploaded": True}
    (d / "host.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return key


def pack_jobs(meta):
    """Flow jobs for the missing pack pictures: [(stage, {key: prompt}, uses_portrait_ref)]."""
    jobs = []
    if not meta.get("portrait"):
        jobs.append(("portrait", {f"ff_host_{meta['name'].lower()}_portrait":
                                  f"{meta['look']}. Waist-up portrait facing the camera, relaxed friendly half-smile, plain warm "
                                  f"grey studio backdrop, even soft light. {LOOK}"}, False))
    if not meta.get("set_image"):
        fid = _ph.file_id(meta["portrait"]) if meta.get("portrait") else ""   # a new face never gets an old set picture
        jobs.append(("set", {f"ff_host_{meta['name'].lower()}_set" + (f"_{fid}" if fid and meta.get("uploaded") else ""):
                             f"The {meta.get('who') or 'man'} from the reference picture, {meta['look']}, {meta['set']}. Medium shot from the chest up, "
                             f"{'she' if meta.get('who') == 'woman' else 'he'} looks straight into the camera mid-sentence with one hand raised in a small gesture, centred "
                             f"framing, the microphone at the lower edge of the frame. {LOOK}"}, True))
    return jobs


def make_pack(meta, session, log=print, cancel=None):
    """Make the missing portrait / set pictures with an open prepper_host.flow.Session; returns the reloaded meta."""
    from prepper_host import flow
    d = Path(meta["dir"])
    d.mkdir(parents=True, exist_ok=True)
    for stage, job, needs_ref in pack_jobs(meta):
        if cancel and cancel():
            break
        k = next(iter(job))
        for _try in range(2):      # without the set picture every clip paints its own background: one more try
            if flow.have(k) or (cancel and cancel()):
                break
            refs = [meta["portrait"]] if needs_ref and meta.get("portrait") else None
            log(f"food files: making the host's {stage} picture with Flow" + (" (again)" if _try else ""))
            session.pictures(job, refs=refs, cancel=cancel)
        got = flow.have(k)
        if got:
            (d / f"{stage if stage == 'portrait' else 'set'}.png").write_bytes(Path(got).read_bytes())
            meta = load(Path(meta["dir"]).name)   # the pack folder (an uploaded "Saad Ali" lives in saad_ali)
    return meta


POSES = (   # free test mode (talking="stills"): Flow pictures of the host at his desk, no video credits
    "talking to the camera mid-sentence with one hand raised",
    "leaning in close to the camera with a serious face, elbows on the desk",
    "looking shocked, eyes wide, both hands up in disbelief",
    "laughing at something, head tilted back a little",
    "pointing straight at the camera, eyebrows raised",
    "shrugging with both palms up, a doubtful half-smile",
    "holding up an old glass soda bottle and looking at it suspiciously",
    "arms crossed, one eyebrow raised, skeptical",
)


def pose_jobs(meta):
    """{key: prompt} for the host's still poses (same face, clothes and set as his pack)."""
    return {f"ff_host_{meta['name'].lower()}_pose_{i + 1}":
            f"The {meta.get('who') or 'man'} from the reference pictures, {meta['look']}, {place(meta)}. Medium shot from the chest up, "
            f"{'she' if meta.get('who') == 'woman' else 'he'} is {pose}, "
            f"centred framing, the microphone at the lower edge of the frame. {LOOK}"
            for i, pose in enumerate(POSES)}


refs = _ph.refs            # unique reference file names for Flow's picker


# Host clips keep ONE background (owner, 2026-12-14: "why does the host's background keep changing"). The portrait (plain
# grey backdrop) sent beside the set picture let Flow paint a new studio for every clip; the set picture alone already shows
# his face, clothes, desk and shelves, so it is the clip's only reference and the prompt pins the set to it.
SET_LOCK = ("The background is exactly the studio in the reference picture: the same desk, microphone, shelves, lamps, colours "
            "and light, seen from the same camera position. Nothing in the set changes, nothing is added or removed, "
            "the camera does not move.")
CLIP_TAG = "set1"          # in the clip's library key: clips made before the set lock are made again, not reused


def clip_refs(meta):
    """Reference pictures for a host talking clip: the set picture alone when there is one (face + set), else the portrait."""
    if meta.get("set_image") and not meta.get("background_as_is"):
        return _ph.refs({k: v for k, v in meta.items() if k != "portrait"})
    return _ph.refs(meta)          # his own picture (as is) or the portrait alone


def clip_meta(meta):
    """The meta clip keys are made from: the host plus CLIP_TAG when his clips are made with the set lock."""
    return dict(meta, name=f"{meta['name']}|{CLIP_TAG}") if meta.get("set_image") else meta


def shows_host(prompt, meta=None):
    """Only an explicit {host} (or his name) puts the host in a picture: food stories are full of other men and women."""
    p = f" {str(prompt).lower()} "
    name = str((meta or THEO).get("name", "")).lower()
    return "{host}" in p or (bool(name) and f" {name} " in p)


def no_host(prompt, meta=None):
    """The prompt without the host in it ({host} / his name -> a plain person): video pictures never show him."""
    p = str(prompt or "")
    name = str((meta or THEO).get("name", "")).strip()
    p = p.replace("{host}", "a person")
    if name:
        p = re.sub(rf"\b{re.escape(name)}\b", "a person", p)
    return p


def expand(prompt, meta):
    p = str(prompt or "").strip()
    return p.replace("{host}", meta["look"]) if "{host}" in p else p
