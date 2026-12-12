"""Fetch one Pexels clip per fact for the DID YOU KNOW? batch and write shorts.csv.

python3 -m postcard.facts1.fetch          (needs pexels_api_key in settings.json)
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
USED_FILES = [ROOT / "out/postcard/clips/picked.json", HERE / "picked.json", HERE / "rejected.json"]

# (slug, pexels queries, caption, title, description)
FACTS = [
    ("octopus", ["octopus underwater", "octopus"],
     "An *octopus* has *three hearts* and *blue blood*. Two hearts pump blood to the gills, and the third pumps it around the body.",
     "Octopuses Have Three Hearts 🐙", "Octopus blood is blue because it carries oxygen with copper-based hemocyanin instead of iron."),
    ("honey", ["honey dripping", "honey dipper"],
     "*Honey never spoils.* Archaeologists found pots of honey in *Egyptian tombs* over *3,000 years* old, and it was still edible.",
     "Honey That Is 3,000 Years Old Is Still Edible 🍯", "Honey is low in water and acidic, so bacteria cannot grow in it."),
    ("otters", ["sea otter floating", "sea otters", "otter"],
     "*Sea otters* hold hands while they sleep so they *don't drift apart* on the water. A group of them is called a *raft*.",
     "Why Sea Otters Hold Hands 🦦", "Sea otters link paws or wrap themselves in kelp so the current doesn't carry them away while they sleep."),
    ("hummingbird", ["hummingbird", "hummingbird flying"],
     "*Hummingbirds* are the only birds that can *fly backwards*. Their wings beat up to *80 times a second*.",
     "The Only Bird That Flies Backwards 🐦", "Hummingbirds can hover, fly backwards and even briefly upside down."),
    ("lightning", ["lightning bolt night", "thunderstorm lightning"],
     "*Lightning* strikes the Earth about *45 times every second*. That's nearly *4 million* strikes a day.",
     "Lightning Hits Earth 45 Times a Second ⚡", "Around 1.4 billion lightning flashes happen across the planet every year."),
    ("cows", ["cows field", "cow grazing"],
     "*Cows have best friends.* A study found cows get *stressed* when they're separated from their favourite companion.",
     "Cows Have Best Friends 🐄", "Researchers measured heart rate and cortisol: cows were calmer when penned with their preferred partner."),
    ("sloth", ["sloth", "sloth tree"],
     "A *sloth* can hold its breath for up to *40 minutes*, longer than a dolphin. They slow their *heart rate* underwater.",
     "Sloths Can Hold Their Breath for 40 Minutes 🦥", "Sloths are surprisingly good swimmers and slow their heart to save oxygen."),
    ("flamingo", ["flamingo", "flamingos"],
     "*Flamingos* are born *grey*. They only turn *pink* from the shrimp and algae they eat.",
     "Flamingos Are Born Grey 🦩", "Carotenoid pigments in their food turn flamingo feathers pink over time."),
    ("jellyfish", ["jellyfish", "jellyfish aquarium"],
     "*Jellyfish* have *no brain*, *no heart* and *no bones*, and they've been drifting through the oceans for over *500 million years*.",
     "Jellyfish Have No Brain and No Heart 🪼", "Jellyfish are older than dinosaurs and even older than trees."),
    ("butterfly", ["butterfly flower", "butterfly"],
     "*Butterflies taste with their feet.* They land on a leaf to check whether it's *safe for their eggs*.",
     "Butterflies Taste With Their Feet 🦋", "Taste sensors on their feet let butterflies test plants before laying eggs."),
    ("eiffel", ["eiffel tower paris skyline", "eiffel tower"],
     "In summer the *Eiffel Tower* grows up to *15 cm taller*. The heat makes its *iron expand*.",
     "The Eiffel Tower Grows Every Summer 🗼", "Thermal expansion stretches the tower's 7,300 tonnes of iron on hot days."),
    ("owl", ["owl", "owl head"],
     "An *owl* can turn its head *270 degrees*, because its eyes are fixed in place and *can't move*.",
     "Why Owls Turn Their Heads So Far 🦉", "Extra neck bones and special blood vessels let owls rotate their heads without cutting off blood flow."),
    ("koala", ["koala", "koala tree"],
     "*Koalas* sleep up to *22 hours a day*. Their diet of *eucalyptus leaves* gives them very little energy.",
     "Koalas Sleep 22 Hours a Day 🐨", "Eucalyptus is low in nutrients and hard to digest, so koalas save energy by sleeping."),
    ("bees", ["bees honeycomb", "honey bees hive"],
     "*Honeybees* tell each other where flowers are with a *waggle dance* that shows the *direction* and *distance*.",
     "Bees Talk by Dancing 🐝", "The angle of the waggle run points toward the food and its length shows how far it is."),
    ("penguin", ["penguin", "penguins"],
     "Some *penguins* search for the *perfect pebble* and give it to the penguin they want as a *partner*.",
     "Penguins Propose With Pebbles 🐧", "Gentoo and Adélie penguins build nests from pebbles, so a good stone is a valuable gift."),
    ("dolphin", ["dolphins swimming", "dolphin"],
     "*Dolphins* sleep with *half their brain* at a time, keeping *one eye open* to watch for danger.",
     "Dolphins Sleep With One Eye Open 🐬", "Unihemispheric sleep lets dolphins keep breathing and stay alert while resting."),
    ("cat", ["cat sleeping", "sleeping kitten"],
     "*Cats* spend about *two-thirds* of their lives *asleep*. A 9-year-old cat has been awake for only *3 years*.",
     "Cats Sleep Two-Thirds of Their Lives 🐱", "Most cats sleep 12 to 16 hours a day."),
    ("great_wall", ["great wall of china", "great wall"],
     "The *Great Wall of China* is *not visible from space* with the naked eye. China's first astronaut confirmed it in *2003*.",
     "You Can't See the Great Wall From Space 🧱", "Yang Liwei said he could not see the wall from orbit; it is long but very narrow."),
    ("giraffe", ["giraffe eating", "giraffe"],
     "A *giraffe's tongue* is about *50 cm long* and *dark purple-blue*, which may protect it from *sunburn*.",
     "Why a Giraffe's Tongue Is Blue 🦒", "Giraffes use their long tongues to strip leaves from thorny acacia trees."),
    ("banana", ["bananas", "banana bunch"],
     "*Bananas* are *berries*, but *strawberries* are not. A true berry grows from *one flower with one ovary*.",
     "Bananas Are Berries, Strawberries Aren't 🍌", "Botanically, berries include bananas, grapes, tomatoes and even avocados."),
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
