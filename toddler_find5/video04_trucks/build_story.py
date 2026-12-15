"""Find 5 Construction & Rescue Trucks: writes toycolors/stories/find5_trucks.json (Toy Vehicles 3D story).

python3 toddler_find5/video04_trucks/build_story.py
Zip (little green car) finds the five big trucks for the Big Truck Show: Diggy the digger, Bumpy the dump truck,
Mixie the cement mixer, Rolly the fire truck and Medi the ambulance. Songs are real ACE-Step songs (acemusic.ai).
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SONGS = "toddler_find5/video04_trucks/songs"
A, B, C = f"{SONGS}/song_a_where.mp3", f"{SONGS}/song_b_work.mp3", f"{SONGS}/song_c_count.mp3"

shots = []


def S(action, cast, lines=(), args=None, cam=None, title=None, count=None, song=None, set=None, min=None):
    sh = {"action": action, "cast": cast, "lines": [list(l) for l in lines]}
    for k, v in (("args", args), ("camera", cam), ("title", title), ("count", count), ("song", song), ("set", set),
                 ("min", min)):
        if v is not None:
            sh[k] = v
    shots.append(sh)


N = "narrator"
TRUCKS = ["fire", "dump", "digger", "car", "mixer"]      # rainbow convoy: red, orange, yellow, green, blue
WIDE = {"aim": [0.0, 0, 0.9], "dist": 15, "side": 12, "push": 0.08, "lens": 45}
PARADE = {"aim": [-5.0, 0, 0.9], "dist": 11, "side": 18, "push": 0.0, "pan": 12, "lens": 40}
Z = {"zip": {"x": -2.4}}
CLOSE = {"dist": 5.6, "side": 50, "height": 1.3, "push": 0.12, "lens": 50}


def close(who, x=0.0, lines=(), **kw):
    S("idle", {who: {"x": x}}, lines, cam={"aim": who, **CLOSE}, **kw)


def two(a, b, lines=(), action="idle", args=None, **kw):
    S(action, {a: {"x": -2.0}, b: {"x": 2.0, "yaw": 180}}, lines, args=args, **kw)


# ---------------------------------------------------------------- opening song + set-up
S("parade", {k: {} for k in ("diggy", "bumpy", "mixie", "rolly", "medi", "zip")},
  args={"order": ["diggy", "bumpy", "mixie", "rolly", "medi", "zip"]},
  cam=PARADE,
  song={"file": A, "from": 0.0, "to": 23.5}, title="Find 5 Big Trucks!")
S("template", {}, args={"name": "convoy", "colour": "rainbow", "kind": "fire", "kinds": TRUCKS}, song={"file": A, "from": 23.5, "to": 46.0, "at": 0.0})
S("drive_in", {"zip": {"x": 0.0}}, [(N, "Beep beep! Here comes Zip, the little green car!", 1.0), ("zip", "Hello, friends! I'm Zip!")],
  args={"who": "zip", "to": 0.0}, cam={"dist": 9, "side": 30, "push": 0.14}, count=0)
close("zip", lines=[("zip", "Today is the Big Truck Show!"), ("zip", "But oh no! Where are the big trucks?")])
S("spot", {"zip": {"x": 0.0}}, [(N, "The five big trucks are hiding!"), (N, "Can you help Zip find them?"), (N, "Yes? Hooray!")],
  args={"who": "zip"})
close("zip", lines=[("zip", "Let's count them! We need five big trucks!"), (N, "Hold up five fingers. One, two, three, four, five!")], min=8)

# ---------------------------------------------------------------- truck 1: Diggy the digger
S("idle", {"zip": {"x": -3.0}}, [(N, "Zip drives to the big green bush."), (N, "Look! Something yellow is peeking out!"),
                                  (N, "What can it be?")], cam={"aim": [0, 1.5, 0.9], "dist": 10, "side": 20, "push": 0.15},
  title="Truck Number One!")
S("hide", {"zip": {"x": -2.5}, "diggy": {}}, [("zip", "Is it behind the bush?"), (N, "Let's call it! Hello, truck!")],
  args={"who": "diggy", "seeker": "zip", "bush_x": 1.2}, min=7)
close("diggy", 1.2, [("diggy", "Peekaboo! I'm Diggy the digger!"), (N, "Diggy is yellow. Can you say yellow?")], count=1, min=7)
S("dig", {"diggy": {"x": 0.0}}, [("diggy", "Dig, dig, dig! I dig big holes!", 0.5), (N, "Scoop, lift, and drop!")],
  args={"who": "diggy"}, cam={"dist": 8.5, "side": 35, "push": 0.1})
S("dig", {"diggy": {"x": 0.0}}, [(N, "Your turn! Can you dig like Diggy?"), (N, "Dig, dig, dig! Great digging!")],
  args={"who": "diggy", "scoops": 3}, cam={"dist": 8, "side": -30, "push": 0.1}, min=8)
two("zip", "diggy", [("zip", "Diggy, come to the Big Truck Show!"), ("diggy", "Yes please! Let's go!"),
                     (N, "One truck found! One!")], action="dance")

# ---------------------------------------------------------------- truck 2: Bumpy the dump truck (egg)
close("zip", lines=[(N, "Zip and Diggy drive on."), (N, "Look! A great big orange egg!")], title="Truck Number Two!")
S("template", {}, [(N, "What is inside? Let's count. One, two, three... crack!", 0.5)],
  args={"name": "egg", "colour": "orange", "kind": "dump"})
close("bumpy", lines=[("bumpy", "Ta-da! I'm Bumpy the dump truck!"), (N, "Bumpy is orange. Orange like an orange!")],
      count=2)
two("bumpy", "diggy", [("bumpy", "Diggy digs the dirt..."), ("diggy", "And Bumpy carries it away!"),
                       (N, "They work together. Good teamwork!")], action="dance")
S("race", {"zip": {}, "bumpy": {}}, [("bumpy", "Race you, Zip!", 0.2), (N, "Ready, steady, go!"), ("zip", "Vroom vroom!", 4.4)],
  args={"a": "zip", "b": "bumpy", "winner": "bumpy"})
close("bumpy", lines=[("bumpy", "Bumpy wins! Bump, bump, hooray!"), ("zip", "Well done, Bumpy!"),
                      (N, "Two trucks found! One, two!")])

# ---------------------------------------------------------------- setback: Zip stuck in the mud
S("spot", {"zip": {"x": -3.5}}, [("zip", "A shortcut! Through the puddle!"), (N, "Wait, Zip! That is sticky mud!")],
  args={"who": "zip"}, set="mud", title="Oh No, Mud!")
S("stuck", {"zip": {"x": -5.0}}, [(N, "Squelch! Zip is stuck!", 1.6), ("zip", "Help! My wheels go round, but I can't move!")],
  args={"who": "zip"}, set="mud", cam={"aim": [2.0, 0, 0.6], "dist": 8, "side": 30})
S("idle", {"zip": {"x": 2.0, "z": -0.22, "muddy": True}}, [(N, "Can you shout for help? Help!"), (N, "Louder! Help!")],
  set="mud", cam={"aim": [2.0, 0, 0.6], "dist": 7, "side": 40}, min=7)
S("tow", {"bumpy": {"x": 5.4}, "zip": {"x": 2.0, "z": -0.22, "muddy": True}},
  [("bumpy", "I'm coming, Zip! Pull, pull, pull!", 0.3), (N, "Pull! Pull! Pull!")],
  args={"helper": "bumpy", "who": "zip"}, set="mud", cam={"aim": [3.6, 0, 0.8], "dist": 10, "side": 20})
two("zip", "bumpy", [("zip", "Thank you, Bumpy! But I'm all muddy!"), (N, "Silly Zip! Brown and muddy!")],
    set="mud")

# ---------------------------------------------------------------- truck 3: Mixie the cement mixer (garage)
close("zip", lines=[(N, "Look at all these garages!"), (N, "Which door is blue? Can you point to it?")],
      title="Truck Number Three!", min=7)
S("template", {}, [(N, "The blue door goes up, up, up!", 0.6)], args={"name": "garage", "colour": "blue", "kind": "mixer"})
close("mixie", lines=[("mixie", "Hi! I'm Mixie the cement mixer!"), (N, "Mixie is blue, like the sky!")], count=3)
S("mix", {"mixie": {"x": 0.0}}, [("mixie", "Round and round goes my drum!", 0.4), (N, "Round and round and round!")],
  args={"who": "mixie"}, cam={"dist": 8.5, "side": 40, "push": 0.1})
S("mix", {"mixie": {"x": 0.0}}, [(N, "Your turn! Roll your arms round and round!"), (N, "Faster! Round and round! Wheee!")],
  args={"who": "mixie"}, cam={"dist": 8, "side": -35, "push": 0.1}, min=8)
two("zip", "mixie", [("mixie", "My cement makes roads and houses!"), ("zip", "Wow! Come to the show, Mixie!"),
                     (N, "Three trucks found! One, two, three!")], action="dance")

# ---------------------------------------------------------------- truck 4: Rolly the fire truck
S("idle", {"zip": {"x": -3.0, "muddy": True}}, [(N, "Listen! What is that sound?"), (N, "Nee-naw, nee-naw! Something red is behind the bush!")],
  cam={"aim": [0, 1.5, 0.9], "dist": 10, "side": 20, "push": 0.15}, title="Truck Number Four!")
S("hide", {"zip": {"x": -2.5, "muddy": True}, "rolly": {}}, [("zip", "Is it a fire truck?"), (N, "Let's say: come out, fire truck!")],
  args={"who": "rolly", "seeker": "zip", "bush_x": 1.2}, min=7)
close("rolly", 1.2, [("rolly", "Here I am! I'm Rolly the fire truck!"), (N, "Rolly is red, red like a strawberry!")], count=4)
S("siren", {"rolly": {"x": 0.0}}, [(N, "Rolly's light goes flash, flash, flash!", 0.4), (N, "Can you say nee-naw?")],
  args={"who": "rolly"}, cam={"dist": 7.5, "side": 35, "push": 0.12}, min=6)
S("wash", {"zip": {"x": -1.6, "muddy": True}, "rolly": {"x": 1.8, "yaw": 180}},
  [("rolly", "Muddy Zip! My hose can help! Whoosh!", 0.4), (N, "Splish, splash! Wash, wash, wash!", 3.2)],
  args={"helper": "rolly", "who": "zip"}, cam={"aim": [0.0, 0, 0.9], "dist": 8.5, "side": 8, "push": 0.15})
two("zip", "rolly", [("zip", "I'm green again! Thank you, Rolly!"), ("rolly", "Let's go to the show!"),
                     (N, "Four trucks found! One, two, three, four!")], action="dance")

# ---------------------------------------------------------------- truck 5: Medi the ambulance
S("idle", {"zip": {"x": 0.0}}, [(N, "One more truck to find!"), (N, "How many fingers is that? Just one!")], title="Truck Number Five!")
S("flat", {"zip": {"x": 0.0}}, [(N, "Pop! Oh no!", 1.1), ("zip", "Ouch! My tyre is flat!")], args={"who": "zip"})
close("zip", lines=[("zip", "Who can help me?"), (N, "Shh... listen! Nee-naw, nee-naw!")])
S("drive_in", {"zip": {"x": -1.8}, "medi": {"x": 1.8, "yaw": 180}}, [(N, "Here comes a white truck with a red cross!", 1.0)],
  args={"who": "medi", "to": 1.8, "from": "right"}, cam={"dist": 9.5, "side": 28, "push": 0.14})
close("medi", 1.8, [("medi", "Hello! I'm Medi the ambulance! I help when you're hurt."),
                    (N, "Medi is white, white like snow!")], count=5)
S("flat", {"zip": {"x": -1.6}, "medi": {"x": 1.8, "yaw": 180}}, [("medi", "Let me pump your tyre. Puff, puff, puff!", 3.0),
                                                                  (N, "All better!", 5.4)],
  args={"who": "zip", "helper": "medi"}, min=8)
S("siren", {"medi": {"x": 0.0}}, [(N, "Five trucks! We found them all!"), (N, "Let's count: one, two, three, four, five!")],
  args={"who": "medi"}, cam={"dist": 8, "side": 35, "push": 0.12})

# ---------------------------------------------------------------- song C: counting
S("parade", {k: {} for k in ("diggy", "bumpy", "mixie", "rolly", "medi")}, args={"order": ["diggy", "bumpy", "mixie", "rolly", "medi"]},
  cam=PARADE, song={"file": C, "from": 0.0, "to": 22.1},
  title="Five Big Trucks!")
S("dance", {"diggy": {"x": -5.6}, "bumpy": {"x": -2.8}, "mixie": {"x": 0.0}, "rolly": {"x": 2.8}, "medi": {"x": 5.6}},
  song={"file": C, "from": 22.1, "to": 41.0, "at": 0.0}, cam=WIDE)

# ---------------------------------------------------------------- to the show: quiz + jobs
close("zip", lines=[("zip", "Now, to the Big Truck Show!"), (N, "But first, a truck quiz!")], title="Truck Quiz!")
close("diggy", lines=[(N, "Who digs big holes?"), (N, "Diggy the digger! What colour is he? Yellow!")], min=8)
close("rolly", lines=[(N, "Who puts out fires with water?"), (N, "Rolly the fire truck! He is red!")], min=8)
close("mixie", lines=[(N, "Who goes round and round?"), (N, "Mixie the cement mixer! She is blue!")], min=8)
close("bumpy", lines=[(N, "Who carries the dirt away?"), (N, "Bumpy the dump truck! He is orange!")], min=8)
close("medi", lines=[(N, "Who helps when we get hurt?"), (N, "Medi the ambulance! She is white!")], min=8)

# ---------------------------------------------------------------- song B: trucks at work
S("dig", {"diggy": {"x": 0.0}}, args={"who": "diggy"}, cam={"dist": 8.5, "side": 35}, song={"file": B, "from": 0.0, "to": 9.3, "at": 0.0},
  title="Trucks at Work!")
S("mix", {"mixie": {"x": 0.0}}, args={"who": "mixie"}, cam={"dist": 8.5, "side": 40}, song={"file": B, "from": 9.3, "to": 14.5, "at": 0.0})
S("siren", {"rolly": {"x": -1.8}, "medi": {"x": 1.8}}, args={"who": "medi"}, song={"file": B, "from": 14.5, "to": 22.3, "at": 0.0})
S("dance", {"diggy": {"x": -5.6}, "bumpy": {"x": -2.8}, "mixie": {"x": 0.0}, "rolly": {"x": 2.8}, "medi": {"x": 5.6}},
  song={"file": B, "from": 22.3, "to": 31.0, "at": 0.0}, cam=WIDE)

# ---------------------------------------------------------------- hide and seek, round two
close("zip", lines=[("zip", "Let's play hide and seek!"), (N, "The trucks hide. Zip counts. One, two, three, four, five!"),
                    (N, "Ready or not, here I come!")], title="Hide and Seek!")
for who, col, hint, found in (("diggy", "yellow", "I see a yellow arm!", "It's Diggy! Dig, dig, dig!"),
                              ("mixie", "blue", "Something blue goes round and round!", "It's Mixie! Round and round!"),
                              ("rolly", "red", "I hear nee-naw!", "It's Rolly! Splash, splash!"),
                              ("bumpy", "orange", "Something orange goes bump, bump!", "It's Bumpy! Bump, bump!"),
                              ("medi", "white", "I see a red cross!", "It's Medi! Nee-naw!")):
    S("hide", {"zip": {"x": -2.5}, who: {}}, [(N, f"{hint} Who is it?"), (N, found, 4.6)],
      args={"who": who, "seeker": "zip", "bush_x": 1.2}, min=8)
two("zip", "medi", [("zip", "I found everybody!"), ("medi", "You are a super finder, Zip!")], action="dance")

S("template", {}, args={"name": "convoy", "colour": "rainbow", "kind": "fire", "kinds": TRUCKS}, song={"file": B, "from": 0.0, "to": 14.5, "at": 0.0},
  title="Sing Along!")
S("dig", {"diggy": {"x": -2.0}, "mixie": {"x": 2.4}}, args={"who": "diggy"}, song={"file": B, "from": 14.5, "to": 31.0, "at": 0.0})
close("medi", lines=[("medi", "Oh! My wheels are wobbly!"), (N, "Medi needs new wheels! Let's watch!")], title="New Wheels!")
S("template", {}, [(N, "Off come the old wheels... on go the new ones!", 0.5)], args={"name": "wheels", "colour": "red", "kind": "ambulance"})
S("template", {}, [(N, "Diggy gets new wheels too! Spin, spin, spin!", 0.5)], args={"name": "wheels", "colour": "yellow", "kind": "digger"})
# ---------------------------------------------------------------- mud rescue: Mixie stuck
S("spot", {"mixie": {"x": -3.5}}, [("mixie", "I'll take the muddy road!"), (N, "Oh no, Mixie! Not the mud!")],
  args={"who": "mixie"}, set="mud", title="Mixie Is Stuck!")
S("stuck", {"mixie": {"x": -5.0}}, [(N, "Squelch! Mixie is stuck too!", 1.6), ("mixie", "Help! I'm too heavy!")],
  args={"who": "mixie"}, set="mud", cam={"aim": [2.0, 0, 0.6], "dist": 8, "side": 30})
S("dig", {"diggy": {"x": -2.0}, "mixie": {"x": 2.6, "z": -0.22, "muddy": True}},
  [("diggy", "I'll dig the mud away!", 0.4), (N, "Dig, dig, dig, Diggy!")], args={"who": "diggy"}, set="mud",
  cam={"aim": [0.4, 0, 0.8], "dist": 10, "side": 30})
S("tow", {"bumpy": {"x": 6.0}, "mixie": {"x": 2.6, "z": -0.22, "muddy": True}},
  [("bumpy", "Now I pull! Ready?", 0.3), (N, "Help Bumpy pull! Pull! Pull! Pull!")],
  args={"helper": "bumpy", "who": "mixie"}, set="mud", cam={"aim": [4.2, 0, 0.8], "dist": 10, "side": 20})
S("wash", {"mixie": {"x": -1.6, "muddy": True}, "rolly": {"x": 1.8, "yaw": 180}},
  [("rolly", "And I wash! Whoosh!", 0.4), (N, "Splish, splash! Clean and blue again!", 3.2)],
  args={"helper": "rolly", "who": "mixie"}, cam={"aim": [0.0, 0, 0.9], "dist": 8.5, "side": 8, "push": 0.15})
close("mixie", lines=[("mixie", "Thank you, friends!"), (N, "Diggy dug, Bumpy pulled, Rolly washed. Teamwork!")])

# ---------------------------------------------------------------- colour splash
close("zip", lines=[("zip", "The trucks need fresh paint for the show!"), (N, "Let's say the colours together!")],
      title="Colour Splash!")
for col, kind, line in (("yellow", "digger", "Yellow paint for Diggy! Yellow!"), ("orange", "dump", "Orange paint for Bumpy! Orange!"),
                        ("blue", "mixer", "Blue paint for Mixie! Blue!"), ("red", "fire", "Red paint for Rolly! Red!"),
                        ("green", "car", "And green paint for Zip! Green!")):
    S("template", {}, [(N, line, 3.0)], args={"name": "pour", "colour": col, "kind": kind})
S("template", {}, [(N, "Now let's sing the counting song again!", 0.5)], args={"name": "convoy", "colour": "rainbow", "kind": "fire", "kinds": TRUCKS})
S("parade", {k: {} for k in ("diggy", "bumpy", "mixie", "rolly", "medi")}, args={"order": ["medi", "rolly", "mixie", "bumpy", "diggy"]},
  cam=PARADE, song={"file": C, "from": 0.0, "to": 22.1})
S("dance", {"medi": {"x": -5.6}, "rolly": {"x": -2.8}, "zip": {"x": 0.0}, "mixie": {"x": 2.8}, "bumpy": {"x": 5.6}},
  song={"file": C, "from": 22.1, "to": 41.0, "at": 0.0}, cam=WIDE)

# ---------------------------------------------------------------- the Big Truck Show
S("drive_in", {"zip": {"x": 0.0}}, [(N, "Welcome to the Big Truck Show!", 1.0), ("zip", "First, the big jump!")],
  args={"who": "zip", "to": 0.0}, title="The Big Truck Show!")
S("jump", {"rolly": {"x": 0.0}}, [("rolly", "Watch me jump!", 0.2), (N, "Up, up, and... boing!")], args={"who": "rolly"},
  cam={"aim": [4.0, 0, 1.4], "dist": 15.0, "side": 18, "push": 0.08})
S("jump", {"bumpy": {"x": 0.0}}, [("bumpy", "My turn! Bump, bump, jump!", 0.2), (N, "Hooray, Bumpy! Can you jump too?")],
  args={"who": "bumpy"}, cam={"aim": [4.0, 0, 1.4], "dist": 15.0, "side": 18, "push": 0.08}, min=7)
S("race", {"mixie": {}, "medi": {}}, [(N, "Next, a race! Mixie and Medi!", 0.2), (N, "Ready, steady, go!"), (N, "Medi wins!", 4.6)],
  args={"a": "medi", "b": "mixie", "winner": "medi"})
S("dig", {"diggy": {"x": -2.0}, "zip": {"x": 2.4, "yaw": 180}}, [("diggy", "Look what I can do! The biggest dirt hill!"),
                                                                  ("zip", "Wow, Diggy! So big!")], args={"who": "diggy"})
S("hide", {"medi": {"x": -2.5}, "zip": {}}, [(N, "Now Zip hides! Where is Zip?"), (N, "Peekaboo, Zip!")],
  args={"who": "zip", "seeker": "medi", "bush_x": 1.2}, min=7)
S("idle", {"diggy": {"x": -5.6}, "bumpy": {"x": -2.8}, "zip": {"x": 0.0}, "mixie": {"x": 2.8}, "rolly": {"x": 5.6}},
  [(N, "Zip found all five big trucks!"), ("zip", "Thank you for helping me!"), (N, "Give yourself a big clap! Clap, clap, clap!")],
  min=9, cam=WIDE)
S("parade", {k: {} for k in ("diggy", "bumpy", "mixie", "rolly", "medi", "zip")},
  args={"order": ["diggy", "bumpy", "mixie", "rolly", "medi", "zip"]},
  cam=PARADE, song={"file": A, "from": 0.0, "to": 23.5})
S("dance", {"diggy": {"x": -5.6}, "bumpy": {"x": -2.8}, "zip": {"x": 0.0}, "mixie": {"x": 2.8}, "rolly": {"x": 5.6}},
  song={"file": A, "from": 23.5, "to": 46.0, "at": 0.0}, cam=WIDE)
close("zip", lines=[("zip", "Bye bye, friends! Beep beep!"), (N, "Next time: let's find five rainbow fruits! See you soon!")],
      title="Bye Bye!", min=7)

story = {
    "title": "Find 5 Construction & Rescue Trucks",
    "set": "park",
    "goal_total": 5,
    "voices": {
        N: {"voice": "en-US-JennyNeural", "rate": "-8%", "pitch": "+0Hz"},
        "zip": {"voice": "en-US-AnaNeural", "rate": "+0%", "pitch": "+4Hz"},
        "diggy": {"voice": "en-US-GuyNeural", "rate": "-4%", "pitch": "+6Hz"},
        "bumpy": {"voice": "en-GB-RyanNeural", "rate": "-2%", "pitch": "+4Hz"},
        "mixie": {"voice": "en-US-AriaNeural", "rate": "-2%", "pitch": "+8Hz"},
        "rolly": {"voice": "en-US-ChristopherNeural", "rate": "-4%", "pitch": "+6Hz"},
        "medi": {"voice": "en-GB-SoniaNeural", "rate": "-4%", "pitch": "+6Hz"},
    },
    "cast": {
        "zip": {"kind": "car", "colour": "green"},
        "diggy": {"kind": "digger", "colour": "yellow"},
        "bumpy": {"kind": "dump", "colour": "orange"},
        "mixie": {"kind": "mixer", "colour": "blue"},
        "rolly": {"kind": "fire", "colour": "red"},
        "medi": {"kind": "ambulance", "colour": "white"},
    },
    "shots": shots,
}
p = os.path.join(ROOT, "toycolors/stories/find5_trucks.json")
json.dump(story, open(p, "w"), indent=1)
print(p, len(shots), "shots")
