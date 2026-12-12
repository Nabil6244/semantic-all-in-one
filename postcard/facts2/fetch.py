"""Fetch one Pexels clip per fact for the DID YOU KNOW? batch and write shorts.csv.

python3 -m postcard.facts2.fetch          (needs pexels_api_key in settings.json)
Skips Pexels ids already used in earlier Post Card batches, and never uses one id twice.
"""
from __future__ import annotations

import csv
import subprocess
import json
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
CLIPS = HERE / "clips"
USED_FILES = [ROOT / "out/postcard/clips/picked.json",
              *sorted((ROOT / "postcard").glob("facts*/picked.json")),
              *sorted((ROOT / "postcard").glob("facts*/rejected.json"))]

# (slug, pexels queries, caption, title, description)
FACTS = [
    ("starfish", ["starfish", "sea star underwater"],
     "A *starfish* has *no brain* and *no blood*. It pumps *seawater* through its body instead.",
     "Starfish Have No Brain and No Blood ⭐", "Sea stars move nutrients around with a water vascular system instead of blood."),
    ("elephant", ["elephant walking", "elephant"],
     "*Elephants* are the only mammals that *can't jump*. Their legs are built to carry *6 tonnes*, not to leave the ground.",
     "Elephants Can't Jump 🐘", "An elephant always keeps at least one foot on the ground, even when moving fast."),
    ("shark", ["shark swimming", "shark underwater"],
     "*Sharks* are *older than trees*. They were swimming the oceans about *450 million years* ago.",
     "Sharks Are Older Than Trees 🦈", "The first trees appeared roughly 385 million years ago, long after the first sharks."),
    ("horse", ["horse running", "horse"],
     "*Horses can't throw up.* A strong valve at their stomach only lets food go *one way*.",
     "Horses Can't Throw Up 🐴", "This is why colic is so dangerous for horses."),
    ("crow", ["crow bird", "raven bird"],
     "*Crows* can recognise *human faces* and remember people who were *mean* to them for *years*.",
     "Crows Never Forget a Face 🐦‍⬛", "Researchers found crows scolded masked 'dangerous' people years after one encounter, and taught other crows too."),
    ("hippo", ["hippo", "hippopotamus water"],
     "*Hippos* make their own *sunscreen*. Their skin oozes a *red liquid* that blocks the sun and fights germs.",
     "Hippos Make Their Own Sunscreen 🦛", "The red-orange secretion is often called 'blood sweat', but it isn't blood or sweat."),
    ("polar_bear", ["polar bear", "polar bear snow"],
     "A *polar bear* has *black skin*, and its fur isn't white. Each hair is *see-through*.",
     "Polar Bears Have Black Skin 🐻‍❄️", "Clear hollow hairs scatter light, which makes the coat look white."),
    ("kangaroo", ["kangaroo", "kangaroo jumping"],
     "*Kangaroos* can't *walk backwards*. Their big tail and feet only let them move *forward*.",
     "Kangaroos Can't Walk Backwards 🦘", "That is one reason the kangaroo appears on Australia's coat of arms: a nation that only moves forward."),
    ("zebra", ["zebra", "zebras"],
     "No two *zebras* have the *same stripes*. Every pattern is as *unique* as a fingerprint.",
     "No Two Zebras Are the Same 🦓", "Scientists identify individual zebras from photos of their stripes."),
    ("peanut", ["peanuts", "peanut shells"],
     "*Peanuts* aren't nuts. They're *legumes*, like *peas* and *beans*, and they grow *underground*.",
     "Peanuts Aren't Actually Nuts 🥜", "Peanut pods develop below the soil after the flower stalk bends down into the ground."),
    ("pineapple", ["pineapple", "pineapple plant"],
     "One *pineapple* takes about *two years* to grow, and each plant usually makes *just one* at a time.",
     "A Pineapple Takes 2 Years to Grow 🍍", "A pineapple is actually many berries fused together around a core."),
    ("everest", ["mount everest", "himalaya mountains"],
     "*Mount Everest* is still *growing*. It rises about *4 mm every year* as two tectonic plates push together.",
     "Mount Everest Is Still Growing 🏔️", "The Indian plate keeps pushing under the Eurasian plate, lifting the Himalayas."),
    ("liberty", ["statue of liberty", "statue of liberty new york"],
     "The *Statue of Liberty* used to be *copper brown*. It took about *30 years* to turn *green*.",
     "The Statue of Liberty Was Once Brown 🗽", "Air and water reacted with the copper skin to form a green patina that now protects it."),
    ("sun", ["sun sky", "sunset sun"],
     "*Sunlight* takes about *8 minutes* to reach Earth. You always see the Sun as it was *8 minutes ago*.",
     "You're Seeing the Sun 8 Minutes Late ☀️", "Light covers the 150 million km from the Sun to Earth in about 8 minutes 20 seconds."),
    ("moon", ["full moon", "moon night"],
     "The *Moon* is drifting away from Earth by about *3.8 cm every year*, about as fast as your *fingernails* grow.",
     "The Moon Is Moving Away From Us 🌕", "Laser reflectors left by Apollo astronauts let scientists measure the distance precisely."),
    ("ocean", ["ocean waves", "deep ocean"],
     "*More than 80%* of the *ocean* has *never been explored*. We have better maps of *Mars*.",
     "Most of the Ocean Is Unexplored 🌊", "Only a small part of the seafloor has been mapped in high detail."),
    ("rainbow", ["rainbow", "rainbow sky"],
     "Every *rainbow* is a *full circle*. From the ground we only see the *top half*.",
     "Rainbows Are Actually Circles 🌈", "From a plane, pilots can sometimes see the whole circular rainbow."),
    ("ants", ["ants", "ants close up"],
     "*Ants* don't have *lungs*. Air goes in through *tiny holes* along the sides of their bodies.",
     "Ants Don't Have Lungs 🐜", "These holes are called spiracles and connect to tubes that carry air through the body."),
    ("chameleon", ["chameleon", "chameleon eyes"],
     "A *chameleon's eyes* move *separately*, so it can look in *two directions* at the same time.",
     "Chameleons Look Two Ways at Once 🦎", "When it spots prey, both eyes lock on together to judge the distance."),
    ("coffee", ["coffee cherries", "coffee beans"],
     "*Coffee beans* aren't beans. They're the *seeds* of a red fruit called the *coffee cherry*.",
     "Coffee Beans Aren't Beans ☕", "Each coffee cherry usually holds two seeds, which are dried and roasted."),
]


def _key() -> str:
    return json.loads((ROOT / "settings.json").read_text())["pexels_api_key"]


def _get(url: str, key: str) -> dict:
    req = urllib.request.Request(url, headers={"Authorization": key, "User-Agent": "postcard-fetch"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def _pick_file(video: dict) -> dict | None:
    files = [f for f in video.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("height")]
    def score(f):
        short = min(f["width"], f["height"])
        return (short >= 720, -abs(short - 1080))
    files.sort(key=score, reverse=True)
    return files[0] if files else None


def main():
    key = _key()
    CLIPS.mkdir(parents=True, exist_ok=True)
    used = set()
    for p in USED_FILES:
        if p.exists():
            used |= {d["id"] for d in json.loads(p.read_text())}
    picked = json.loads((HERE / "picked.json").read_text()) if (HERE / "picked.json").exists() else []
    have = {d["slug"]: d for d in picked}
    rows = []
    for i, (slug, queries, cap, title, desc) in enumerate(FACTS, 1):
        if slug not in have:
            best = None
            for q in queries:
                for orient in ("portrait", "landscape"):
                    url = "https://api.pexels.com/videos/search?" + urllib.parse.urlencode(
                        {"query": q, "orientation": orient, "per_page": 15, "size": "medium"})
                    for v in _get(url, key).get("videos", []):
                        if v["id"] in used or v["duration"] < 8:
                            continue
                        best = (q, v)
                        break
                    if best:
                        break
                if best:
                    break
            if not best:
                print("NO CLIP", slug)
                continue
            q, v = best
            f = _pick_file(v)
            dest = CLIPS / f"{i:02d}_{slug}_{v['id']}.mp4"
            subprocess.run(["curl", "-sfL", "-A", "Mozilla/5.0", "-o", str(dest), f["link"]], check=True)
            used.add(v["id"])
            have[slug] = {"slug": slug, "query": q, "id": v["id"], "page": v["url"],
                          "author": v["user"]["name"], "w": v["width"], "h": v["height"],
                          "duration": v["duration"], "file": str(dest.relative_to(HERE))}
            picked.append(have[slug])
            (HERE / "picked.json").write_text(json.dumps(picked, indent=1))
            print(f"{i:02d} {slug}: {v['id']} {v['width']}x{v['height']} {v['duration']}s")
        d = have[slug]
        rows.append({"video": d["file"], "credit": "", "caption": cap, "title": title,
                     "description": desc, "look": "fact", "start": "1", "out": f"{i:02d}_{slug}.mp4"})
    cols = ["video", "credit", "caption", "title", "description", "look", "start", "end",
            "parts", "split_sec", "crop_y", "fit", "out"]
    with open(HERE / "shorts.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print(len(rows), "rows ->", HERE / "shorts.csv")


if __name__ == "__main__":
    main()
