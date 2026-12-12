"""The Home Countdown host: our own made-up real-estate host, kept the same in every clip by Flow reference pictures.

Uses the Prepper Host host system (out/prepper_host/hosts/<name>/: portrait.png, set.png, host.json, talk_*.mp4), so the
Flow-voice clips, the voice clone and 'Upload host' all work the same. The first run makes his portrait and set in Flow
(free pictures); a pack already in home_countdown/hosts/<name>/ is copied in instead.
"""
import json
import shutil
from pathlib import Path

from prepper_host import director, flow
from prepper_host import host as phost

SHIPPED = Path(__file__).resolve().parent / "hosts"
MARCUS = {
    "name": "Marcus",
    "who": "man",
    "tagline": "Home hunter · every listing checked",
    "look": ("Marcus, a friendly American man in his late thirties, short dark-brown hair with a neat fade, a short trimmed "
             "beard, warm brown eyes, an easy confident smile, wearing a navy-blue blazer over a crisp white open-collar shirt"),
    "set": ("standing in a bright, modern open-plan living room of a house for sale: big windows with daylight, white walls, "
            "light oak floor, a grey sofa, a green plant and a kitchen island softly out of focus behind him"),
    "voice": "Charon",   # must be a name on Flow's Voices tab (Puck is not)
    "voice_performance": "upbeat, friendly, energetic American real-estate YouTuber in his late thirties, clear and quick, a little playful",
}
HOSTS = {"marcus": MARCUS}
TALK_LINES = (
    "Okay, this next one honestly surprised me, and I think it's going to surprise you too.",
    "Look at that price. In most of the country you can't even get a parking spot for that.",
    "Alright, let me know in the comments, would you actually live here? Because I would.",
)


FLOW_VOICES = ("Algenib", "Charon", "Achird", "Orus", "Fenrir", "Kore", "Aoede", "Leda", "Zephyr", "Sulafat")   # on Flow's Voices tab


def _checked_voice(meta, log=print):
    """A voice Flow does not have makes it refuse every clip: fall back before anything is sent."""
    v = (meta or {}).get("voice")
    if meta and v and v not in FLOW_VOICES:
        fb = "Aoede" if meta.get("who") == "woman" else "Charon"
        log(f"home countdown: Flow has no voice called {v}; {meta.get('name')} uses {fb}")
        meta["voice"] = fb
    return meta


def _pack(name):
    return phost.HOSTS / name


def ensure(name="marcus", use_flow=True, talking=False, log=print, cancel=None):
    """The host's meta (prepper_host.host.load). Makes his portrait / set / talking clips with Flow when they're missing.
    A host with no portrait (Flow off or failed) comes back with portrait=None: host shots then show the house photos."""
    name = (name or "marcus").lower()
    d = _pack(name)
    base = HOSTS.get(name)
    if not (d / "portrait.png").is_file():
        src = SHIPPED / name
        if (src / "portrait.png").is_file():
            d.mkdir(parents=True, exist_ok=True)
            for f in src.iterdir():
                if f.is_file() and not (d / f.name).exists():
                    shutil.copy2(f, d / f.name)
    if base and not (d / "host.json").is_file():
        d.mkdir(parents=True, exist_ok=True)
        (d / "host.json").write_text(json.dumps(base, indent=1), encoding="utf-8")
    meta = phost.load(name) if ((d / "portrait.png").is_file() or (phost.SHIPPED / name / "portrait.png").is_file()) else None
    if meta and (meta.get("set_image") and (not talking or len(meta.get("talk_clips") or []) >= 3)):
        return _checked_voice(meta, log)
    if not use_flow or not base or (cancel and cancel()):
        if meta:
            return meta
        log(f"home countdown: host {name} has no pictures yet (Flow off): host lines show the houses")
        return dict(base or MARCUS, dir=str(d), portrait=None, set_image=None, talk_clips=[])
    look, setting = base["look"], base["set"]
    portrait_p = (f"Photorealistic waist-up portrait photo of {look}, facing the camera, plain light-grey studio background, "
                  f"soft even light, sharp focus, natural skin texture, no text, no logos")
    set_p = (f"Photorealistic photo, medium shot: {look}, {setting}. He looks into the camera mid-sentence with a small hand "
             f"gesture, like a YouTube real-estate host. 16:9, natural light, no text, no logos, no watermark")
    try:
        with flow.Session(log=log) as fs:
            if not (d / "portrait.png").is_file():
                k = director.key_of(f"hc_portrait|{portrait_p}")
                if not flow.have(k):
                    fs.pictures({k: portrait_p}, refs=None, cancel=cancel)
                if flow.have(k):
                    d.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(flow.have(k), d / "portrait.png")
                    log(f"home countdown: {base['name']}'s portrait made")
            meta = phost.load(name) if (d / "portrait.png").is_file() else None
            if meta and not (d / "set.png").is_file():
                k = director.key_of(f"hc_set|{set_p}")
                if not flow.have(k):
                    fs.pictures({k: set_p}, refs=phost.refs(meta), cancel=cancel)
                if flow.have(k):
                    shutil.copy2(flow.have(k), d / "set.png")
                    log(f"home countdown: {base['name']}'s set picture made")
                meta = phost.load(name)
            if meta and talking and len(meta.get("talk_clips") or []) < 3:
                have = len(meta["talk_clips"])
                jobs = {f"talk_{name}_{i}": (
                    f"Photorealistic video, static medium shot on a tripod. The man from the reference pictures {setting}. "
                    f"He looks straight into the camera and talks with energy and small natural hand gestures. He says: \"{line}\" "
                    "No music, quiet room tone. No text, no subtitles, no logos.")
                    for i, line in enumerate(TALK_LINES[have:3], have + 1)}
                made = fs.clips(jobs, refs=phost.refs(meta), cancel=cancel)
                for i, (_k, pth) in enumerate(sorted(made.items()), have + 1):
                    dst = d / f"talk_{i}.mp4"
                    if not dst.exists():
                        shutil.copy2(pth, dst)
                meta = phost.load(name)
    except Exception as e:  # noqa: BLE001 - the video never stops for Flow
        log(f"home countdown: Flow trouble making the host ({type(e).__name__}: {e})")
    if meta:
        return _checked_voice(meta, log)
    log(f"home countdown: host {name} not made yet: host lines show the houses (Generate again to retry)")
    return dict(base, dir=str(d), portrait=None, set_image=None, talk_clips=[])
