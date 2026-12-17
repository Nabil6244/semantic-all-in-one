"""Toddler title 10 - "Guess the Animal! Learn Farm & Zoo Animal Names and Sounds for Toddlers!" (about 11 min).

The mechanic (render.py guess stage): a dark mystery silhouette in the middle of a clean farm / zoo backdrop, the real
animal sound (cartoon2d/art/sounds/animals/<animal>.wav), a 3-2-1 countdown, then the silhouette pops into the
full-colour animal with a sparkle chime; the name said slowly twice, then one quick action with the friends.
Pacing: hook guess at 0:00 -> hello + theme song -> 6 farm animals -> 45 s Animal Freeze Dance (barn) -> 6 zoo animals ->
lightning-round recap -> goodbye song.

Songs (ACE-Step v1.5 XL on acemusic.ai, owner makes them from toddler_find5/video10_guess/SONGS.md): when an MP3 is in
toddler_find5/video10_guess/songs/ it is used as a real sung song; until then the same lyrics run as beat-locked chants.
Writes find5_ep10_guess.json + find5_ep10_guess_render.json next to this file.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from ch3 import Episode, MOLLY, NIA, TOBI, ROSIE, FIZZ  # noqa: E402

ROOT = HERE.parent.parent
BG = "cartoon2d/art/bg/{}.png"
SONGS = "toddler_find5/video10_guess/songs/"
ep = Episode("find5_ep10_guess", goal=("goldstar", 12), music="sunny", host=MOLLY, kids=(TOBI, ROSIE),
             learn=["cow", "pig", "sheep", "horse", "duck", "rooster", "lion", "elephant", "monkey", "penguin", "frog",
                    "bird", "moo", "oink", "baa", "neigh", "quack", "roar"],
             # the title promises a real song inside 90 s once the owner's ACE-Step MP3s are in (until then: chants)
             promise={"song": True, "within": 90} if (ROOT / SONGS / "song_a_guess.mp3").is_file() else None)
ep.place("farm", BG.format("farm"), [MOLLY, TOBI, ROSIE, NIA])
ep.place("barn", BG.format("find5e8_barn"), [MOLLY, TOBI, ROSIE, NIA, FIZZ], music="playroom")
ep.place("zoo", BG.format("find5e9_gate"), [MOLLY, TOBI, ROSIE, NIA, FIZZ])
ep.place("zoo2", BG.format("ep05_zoo"), [MOLLY, TOBI, ROSIE, NIA, FIZZ])
ep.place("sunset", BG.format("find5e1_sunset"), [MOLLY, TOBI, ROSIE, NIA, FIZZ], music="calm")
say, ask = ep.say, ep.ask
KIDS = {"farm": [TOBI, ROSIE, NIA], "barn": [TOBI, ROSIE, NIA, FIZZ], "zoo": [TOBI, ROSIE, NIA, FIZZ],
        "zoo2": [TOBI, ROSIE, NIA, FIZZ],
        "sunset": [TOBI, ROSIE, NIA, FIZZ]}
WHERE = {"p": "farm"}


def everyone(act):
    return {w: act for w in KIDS[WHERE["p"]]}


def song(file, lyrics, bpm, act="dance", **k):
    """A real sung song when its MP3 is there; until then the same words as a beat-locked chant."""
    who = [MOLLY] + KIDS[WHERE["p"]]
    f = ROOT / SONGS / file
    extra = {"song": SONGS + file, "song_bpm": bpm} if f.is_file() else {}
    say(who, lyrics, chant=True, act=act, also=everyone(act), cam="group", your_turn=True, gap_after=0.8, **extra, **k)


def guess(pic, name, sound_word, action, act, who_guess=TOBI, first=False, chapter=None):
    """One animal: listen to the real sound with the dark shape, guess, 3-2-1, reveal + name twice, sound, action."""
    g = {"pic": pic, "name": name, "sound": pic.replace("zoobaby_", "")}
    say(MOLLY, "Shhh... listen!" if not first else "Shhh! Listen! Who's that?", cam="host",
        guess={**g, "phase": "listen"}, gap_after=4.4, chapter=chapter or f"Guess: {name}")
    say(MOLLY, "Who's that animal? Can you guess?", cam="host", guess={**g, "phase": "listen", "play": False}, your_turn=True,
        gap_after=2.2)
    say([MOLLY] + KIDS[WHERE["p"]], "Three... two... one!", cam="group", guess={**g, "phase": "count"}, gap_after=0.1)
    say(MOLLY, f"It's a {name.lower()}! {name}... {name.lower()}!", cam="host", guess={**g, "phase": "reveal"},
        found="goldstar", gap_after=0.9)
    say(who_guess, f"The {name.lower()} says {sound_word}!", act="cheer", cam="kids", card=sound_word.upper())
    ask(MOLLY, f"Can you say {sound_word}?", act="point", cam="host")
    say([MOLLY] + KIDS[WHERE["p"]], f"{action}", act=act, also=everyone(act), cam="group", your_turn=True,
        gap_after=1.6)


def quick(pic, name, sound_word):
    """Lightning round: the sound, the shape, straight to the reveal."""
    g = {"pic": pic, "name": name, "sound": pic.replace("zoobaby_", "")}
    say(MOLLY, "Who's this?", cam="host", guess={**g, "phase": "listen"}, gap_after=4.3)
    say([MOLLY] + KIDS[WHERE["p"]], f"{name}! {sound_word}!", cam="group", guess={**g, "phase": "reveal"},
        gap_after=0.5)


# 1 ---------------------------------------------------------------- the hook: a guess straight away (farm)
say(MOLLY, "Hi friends! Let's play Guess the Animal!", act="wave", place="farm", cam="host", goal=True,
    title="Guess the\nAnimal!", sfx="success", chapter="Guess the Animal!", gap_after=0.6)
guess("cow", "Cow", "moo", "Swish your tail like a cow! Swish, swish!", "wobble", who_guess=ROSIE, first=True,
      chapter="Guess: Cow")

# 2 ---------------------------------------------------------------- hello + the theme song (inside 90 s)
say(MOLLY, "Yay! One star! Twelve animals are hiding today. Six on the farm, and six at the zoo!", act="open",
    cam="host", card="12", chapter="Hello song")
say(TOBI, "I'm Tobi! I love loud animals!", act="jump", cam="kids")
say(ROSIE, "I'm Rosie! I love fluffy animals!", act="giggle", cam="kids")
say(NIA, "And I'm Nia! Let's listen with our big ears!", act="touch_head", cam="kids")
song("song_a_guess.mp3", "Who's that animal, who can it be? Listen to the sound and guess with me! "
     "Three, two, one, now look and see! Who's that animal? Yippee!", 104)

# 3 ---------------------------------------------------------------- the farm: pig, sheep, horse, duck, rooster
guess("pig", "Pig", "oink oink", "Roll in the mud like a pig! Roll, roll, roll!", "tumble", who_guess=TOBI)
say(NIA, "Pigs love mud! Squishy, squishy!", act="laugh", cam="kids", funny=True)
guess("sheep", "Sheep", "baa", "Bounce like a fluffy sheep! Boing, boing!", "bounce", who_guess=ROSIE)
guess("horse", "Horse", "neigh", "Gallop like a horse! Clip, clop, clip, clop!", "march", who_guess=NIA)
guess("duck", "Duck", "quack", "Flap your wings like a duck! Flap, flap, flap!", "hands_up", who_guess=TOBI)
guess("chicken", "Rooster", "cock-a-doodle-doo", "Stand up tall and crow like a rooster! Cock-a-doodle-doo!", "yay",
      who_guess=ROSIE)
say(MOLLY, "Six farm animals! Six stars! Great listening!", act="clap", also=everyone("cheer"), cam="group",
    fx="confetti", sfx="success")

# 4 ---------------------------------------------------------------- Animal Freeze Dance (45 s, barn)
WHERE["p"] = "barn"
say(MOLLY, "Animal Freeze Dance! Dance when the music plays, and freeze when it stops!", act="dance",
    also=everyone("dance"), place="barn", cam="group", title="Freeze\nDance!", sfx="whoosh",
    chapter="Animal Freeze Dance", gap_after=0.5)
FULL = ROOT / SONGS / "song_b_freeze.mp3"                  # the owner's one freeze-dance song -> four dance parts
if FULL.is_file():
    import subprocess
    for i in range(4):
        part = ROOT / SONGS / f"song_b_freeze_{i + 1}.mp3"
        if not part.is_file():
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(2 + 9.5 * i), "-t", "9.5", "-i", str(FULL), "-af",
                            "afade=t=in:d=0.15,afade=t=out:st=9.2:d=0.3", str(part)], check=True)
FREEZE = ["Wiggle like a piggy, wiggle, wiggle, wiggle!", "Hop like a bunny, hop, hop, hop!",
          "Stomp like an elephant, stomp, stomp, stomp!", "Flap like a duck, flap, flap, flap!"]
FREEZE_ACTS = ["dance", "bunny", "stomp", "hands_up"]
FREEZE_POSE = ["Freeze! Be a statue!", "Freeze! Don't move!", "Freeze! Hold it, hold it!", "Freeze! Wow!"]
for i, (line, a) in enumerate(zip(FREEZE, FREEZE_ACTS)):
    song(f"song_b_freeze_{i + 1}.mp3", line, 120, act=a)
    say(MOLLY, FREEZE_POSE[i], act="freeze", also=everyone("freeze"), cam="group", sfx="drumroll" if i == 3 else "boing",
        gap_after=1.2)
say(KIDS["barn"], "Hee hee! That was fun!", act="laugh", cam="kids", funny=True)

# 5 ---------------------------------------------------------------- the zoo: lion, elephant, monkey, penguin, frog, bird
WHERE["p"] = "zoo"
say(MOLLY, "Now let's go to the zoo! Six more animals are hiding there!", act="run", also=everyone("run"),
    place="zoo", cam="group", title="Zoo\nAnimals!", sfx="whoosh", chapter="Zoo animals", gap_after=0.6)
guess("zoobaby_lion", "Lion", "roar", "Show your claws and roar like a lion! Roar!", "hands_up", who_guess=TOBI)
say(ROSIE, "Ooh, that was loud! But I'm brave!", act="wobble", cam="kids")
guess("elephant", "Elephant", "a big trumpet", "Stomp like an elephant! Stomp, stomp, stomp!", "stomp", who_guess=NIA)
guess("monkey", "Monkey", "ooh ooh aah aah", "Jump like a monkey! Ooh ooh aah aah!", "jump", who_guess=FIZZ)
WHERE["p"] = "zoo2"
say(MOLLY, "Let's walk to the penguin pool! More animals are hiding here!", act="walk", also=everyone("walk"),
    place="zoo2", cam="group", title="Penguin\nPool!", sfx="whoosh", gap_after=0.6)
guess("zoobaby_penguin", "Penguin", "squawk", "Waddle like a penguin! Waddle, waddle!", "wobble", who_guess=ROSIE)
guess("frog", "Frog", "ribbit", "Hop like a frog! Ribbit, ribbit!", "frog", who_guess=TOBI)
guess("bird", "Bird", "tweet tweet", "Flap your wings and fly like a bird! Tweet, tweet!", "hands_up", who_guess=NIA)
say(MOLLY, "Twelve animals! Twelve stars! You guessed them all!", act="yay", also=everyone("yay"), cam="group",
    fx="confetti", sfx="success", beat="payoff")

# 6 ---------------------------------------------------------------- lightning round recap
say(MOLLY, "Lightning round! Super fast! Ready?", act="point", cam="host", title="Lightning\nRound!", sfx="whoosh",
    chapter="Lightning round", gap_after=0.4)
for pic, name, snd in (("cow", "Cow", "Moo"), ("pig", "Pig", "Oink"), ("sheep", "Sheep", "Baa"),
                       ("horse", "Horse", "Neigh"), ("duck", "Duck", "Quack"), ("chicken", "Rooster", "Cock-a-doodle-doo"),
                       ("zoobaby_lion", "Lion", "Roar"), ("elephant", "Elephant", "Toot"),
                       ("monkey", "Monkey", "Ooh ooh"), ("zoobaby_penguin", "Penguin", "Squawk"),
                       ("frog", "Frog", "Ribbit"), ("bird", "Bird", "Tweet")):
    quick(pic, name, snd)

# 7 ---------------------------------------------------------------- goodbye (sunset)
WHERE["p"] = "sunset"
say(MOLLY, "What a fun day! Which animal was your favourite?", act="open", place="sunset", cam="host", calm=True,
    your_turn=True, gap_after=2.2, chapter="Goodbye song")
say(ROSIE, "The fluffy sheep!", act="giggle", cam="kids", calm=True)
say(TOBI, "The big loud lion! Roar!", act="hands_up", cam="kids", calm=True)
song("song_c_goodbye.mp3", "Goodbye cow and goodbye pig, goodbye lion, big, big, big! "
     "Moo and roar and quack, quack, quack, see you soon, we'll all come back!", 92, act="wave", calm=True)
say(MOLLY, "Bye bye, friends! See you next time!", act="wave", also=everyone("wave"), cam="group", endcard="Bye bye!\nSee you next time!",
    calm=True)

sp, rp = ep.write()
r = json.loads(rp.read_text())
r.update({"storycheck": False, "adventure": False})
# Flow's picture downloads answer HTTP 401 (2026-12-16/17), so no new backgrounds could be painted: this episode reuses
# approved ones until they can be (places rule 2 off for it only)
r["rules"] = {**r.get("rules", {}), "unique_backgrounds": False}            # a guessing game, not a find-the-5 adventure
rp.write_text(json.dumps(r, indent=1))
