"""Toddler title 2 - "Can You Find All 5 Baby Dinosaurs?" (Kids Channel 3 format, about 15 min; the piglet episode's
teaser promised this one: Dot's baby brothers and sisters are lost).

Writes find5_ep02_dinos.json (script) + find5_ep02_dinos_render.json next to this file (cartoon2d/ch3.py).
Places and stickers: Flow art find5e2_*.png / babydino_*.png, mama_dino.png, find5_*.png (warm, vibrant look).
Songs: ACE-Step v1.5 XL from acemusic.ai, toddler_find5/video02_dinos/songs/.

The story: Mama Dino's five eggs hatched this morning, and the babies (a green T-rex, a blue triceratops, a purple
long-neck, an orange stegosaurus and a yellow pterodactyl) wiggled off to explore. Dot is their big brother and wants
to be a GREAT big brother, but he is scared of the dark. Every baby is stuck for a reason, and the play at that stop is
how the friends get it back:
  ferns   - the green T-rex is tangled in a curly fern; follow the footprints, big and small, slide down a fern leaf
  lagoon  - the blue triceratops is stuck on a stepping stone; count the stones, catch the fruit, jump, jump, jump
  trees   - the purple long-neck has its head in the treetop and won't come down; Dinosaur Moves song, vine swing
  dig     - the orange stegosaurus is buried in the sand; dig and count the bones
  setback - Pip's giant ROAR echoes off the rocks; the orange baby gets scared and runs into the dark cave
  cliff   - the yellow pterodactyl is in a high nest and can't fly yet; up and down, flap, the train up the hill
  cave    - the orange baby is hiding in the dark cave; Dot is scared of the dark, but he goes in anyway
Then home to the nest at sunset: the counting song, every rescue remembered, a calm recap, a teaser, goodbye.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ch3 import Episode, LINA, NIA, POPPY, TOBI, ROSIE, FIZZ, PIP, DOT  # noqa: E402

BG = "cartoon2d/art/bg/find5e2_{}.png"
SONGS = "toddler_find5/video02_dinos/songs/"
ep = Episode("find5_ep02_dinos", goal=("babydino", 5), music="sunny", hero=DOT, giver="mama_dino",
             learn=["dinosaur", "roar", "count", "colours", "big", "brave"])
ep.place("nest", BG.format("nest"), [LINA, DOT, TOBI, ROSIE, FIZZ])
ep.place("ferns", BG.format("ferns"), [LINA, TOBI, DOT, PIP], rides={TOBI: "slide"})
ep.place("lagoon", BG.format("lagoon"), [LINA, NIA, DOT, ROSIE, TOBI])
ep.place("trees", BG.format("trees"), [LINA, ROSIE, DOT], rides={ROSIE: "swing"})
ep.place("dig", BG.format("dig"), [LINA, FIZZ, DOT, TOBI, PIP])
ep.place("cliff", BG.format("cliff"), [LINA, POPPY, DOT, ROSIE, TOBI])
ep.place("cave", BG.format("cave"), [LINA, DOT, TOBI, ROSIE, FIZZ])
ep.place("home", BG.format("sunset"), [LINA, DOT, TOBI, ROSIE, FIZZ], music="calm")
say, ask, found = ep.say, ep.ask, ep.found
KIDS = [TOBI, ROSIE]


def everyone(place, act):
    return {w: act for w in ep.places[place]["who"][1:]}


def chant(place, intro, words, act="dance", who=None, intro_by=LINA):
    who = who or ep.places[place]["who"]
    ask(intro_by, intro, act="clap", also=everyone(place, "clap"), cam="group", gap_after=0.4)
    say(who, words, chant=True, act=act, also=everyone(place, act), cam="group")


def song(place, file, lyrics, bpm, act="dance", who=None, **k):
    """A real sung song (ACE-Step): everybody here sings and dances along, the bed steps out under it."""
    who = who or ep.places[place]["who"]
    say(who, lyrics, chant=True, song=SONGS + file, song_bpm=bpm, act=act, also=everyone(place, act), cam="group",
        your_turn=True, gap_after=0.8, **k)                 # singing along is the child's turn


# 1 ---------------------------------------------------------------- cold open: the problem, the hero, the goal (nest)
say(DOT, "Oh no! Mama's eggs hatched, and my baby brothers and sisters are gone!", act="hands_up", place="nest",
    cam="cu:dot", pic="mama_dino", sfx="whoosh", face="surprised", chapter="The eggs hatched!")
say(TOBI, "Five baby dinosaurs wiggled away! Let's find all five and bring them home!", act="point",
    also={DOT: "wobble"}, cam="kids", pic="babydino_green", goal=True)
say(LINA, "Green, blue, purple, orange and yellow. Five baby dinos, five colours to learn!", act="open", cam="host",
    card="1 2 3 4 5")
ep.want(DOT, "I'm their big brother! I want to be the best big brother ever!", act="jump")
ep.want(DOT, "But... what if they went somewhere dark? I'm scared of the dark.", act="wobble", face="surprised")
say(LINA, "Lots of big dinos feel scared sometimes, Dot. Being brave means trying anyway.", act="open", cam="host",
    card="BRAVE")
say([LINA, DOT, TOBI, ROSIE, FIZZ], "Dino adventure! Let's go!", act="yay", also=everyone("nest", "yay"),
    cam="group", title="Dino\nAdventure!", fx="confetti", sfx="success", gap_after=1.4)

# 2 ---------------------------------------------------------------- hello song + names + the hunt song
say(LINA, "Stomp along with our hello song!", act="stomp", also=everyone("nest", "stomp"), cam="group",
    your_turn=True, chapter="Hello song", gap_after=0.4)
say([LINA, DOT, TOBI, ROSIE, FIZZ], "Hello, hello, stomp and play! It's a dino adventure day!", chant=True,
    act="dance", also=everyone("nest", "dance"), cam="group")
say(LINA, "Hi friends! I'm Ms Lina!", act="wave", cam="host", gap_after=0.4)
say(DOT, "I'm Dot! A big purple dinosaur! Rawr!", act="stomp", cam="cu:dot", sfx="boing")
say(TOBI, "I'm Tobi! I know all the dinosaur names!", act="jump", cam="kids")
say(ROSIE, "I'm Rosie! I love baby animals!", act="giggle", cam="kids")
say(FIZZ, "And I'm Fizz! I'm a dinosaur too! Rawr! Oh wait, I'm a fox.", act="cheer", cam="cu:fizz", funny=True)
ask(LINA, "Dinosaurs say ROAR! Can you do a big dino roar?", act="open", cam="host", card="ROAR", gap_after=1.6)
say(LINA, "Let's sing our dino hunt song, and stomp, stomp, stomp!", act="stomp", cam="host",
    chapter="Stomp Stomp song")
song("nest", "song_a_stomp.mp3",
     "Stomp, stomp! Where are the dinos? Stomp, stomp! Where did they go? Look in the ferns and look in the water. "
     "Roar, roar, dinos, hello! Five baby dinos hatched today. They wiggled out and ran away. Little green, blue, "
     "orange too. Purple and yellow, we'll find you! Stomp, stomp! Where are the dinos? Stomp, stomp! Where did they "
     "go? Look in the ferns and look in the water. Roar, roar, dinos, hello!",
     100, act="stomp", word_cards={"stomp": "STOMP!", "roar": "ROAR!", "green": "GREEN", "blue": "BLUE",
                                   "orange": "ORANGE", "purple": "PURPLE", "yellow": "YELLOW"})
say(TOBI, "Look! Little footprints in the mud! They go to the big ferns!", act="point", cam="kids",
    pic="find5_footprint", sfx="pop")

# 3 ---------------------------------------------------------------- stop 1: fern jungle (tangled, footprints, fern slide)
ep.arrive("ferns", "The fern jungle! Giant curly leaves!", "Fern\nJungle!")
ep.stuck(TOBI, "There! The green baby T-rex is tangled up in a curly fern! Its little arms are too short to get out!",
         pic="babydino_green", act="point", peek=0.55, mound=(70, 160, 50))
say(PIP, "Ribbit! Don't worry, little T-rex! Frogs are great at untangling! Oops, I'm tangled too!", act="frog",
    cam="cu:pip", sfx="boing", funny=True)
say(LINA, "Let's follow the footprints to find the way in. Look, a big footprint!", act="point", cam="host",
    pic="find5_footprint", card="BIG")
ask(LINA, "Is this footprint big, or small? Show me big with your arms!", act="hands_up", cam="host", card="BIG",
    gap_after=1.8)
say(DOT, "That one's mine! And the tiny ones are the baby's. Small!", act="point", cam="cu:dot", card="SMALL")
say(LINA, "The big fern leaf is a slide! It goes right down to the T-rex. Tobi?", act="point", cam="host")
say(TOBI, "Wheee! Down the fern slide!", act="cheer", game={"type": "slide", "who": TOBI}, cam="group",
    gap_after=0.8)
ask(LINA, "Now help Tobi pull! Pull, pull, pull the fern!", act="squat", also=everyone("ferns", "squat"),
    cam="group", gap_after=1.4)
found(TOBI, "The GREEN baby T-rex! You're free, little one!", pic="babydino_green", fx="stars")
say(LINA, "We followed the footprints, and we found one! One baby dino!", act="cheer",
    also=everyone("ferns", "cheer"), cam="group", card="1", sfx="success")
ask(LINA, "Colours time! It's a green T-rex. Can you say green?", act="point", cam="host", card="GREEN",
    gap_after=1.6)
ep.waiting("Mama Dino is waiting at the nest. One found, four to go, Mama!", act="wave")
say(DOT, "Listen! Splash, splash! Something's in the lagoon!", act="point", cam="cu:dot", sfx="pop")

# 4 ---------------------------------------------------------------- stop 2: lagoon (stepping stones, catch, jump)
ep.arrive("lagoon", "The dino lagoon! Splish, splash!", "Dino\nLagoon!", fx="bubbles")
ep.stuck(NIA, "The blue baby triceratops hopped out on the stepping stones. Now it's too scared to hop back!",
         pic="babydino_blue", act="point", at="back")
say(ROSIE, "Poor little thing. It's shaking its little horns!", act="wobble", cam="kids")
say(LINA, "We can show it how to hop back. First let's count the stepping stones.", act="open", cam="host")
ask(LINA, "Count the stones with me! One, two, three, four, five!", act="count", cam="host", card="1 2 3 4 5",
    gap_after=1.6)
say(NIA, "Five stones! It's hungry. I'll throw it a yummy fruit. Catch, Tobi, then pass it on!", act="point",
    cam="group", game={"type": "throw", "from": NIA, "to": TOBI, "pic": "find5_fruit", "bounces": 1})
say(TOBI, "Got it! Here, little triceratops! Come and get it!", act="catch", cam="kids", sfx="pop")
chant("lagoon", "Hop song! Jump with Nia!", "Jump, jump, stone to stone! Little blue dino, hop back home!",
      act="jump", intro_by=NIA)
ask(LINA, "Jump with the baby! Jump, jump, jump!", act="jump", also=everyone("lagoon", "jump"), cam="group",
    card="JUMP", gap_after=1.6)
found(ROSIE, "It hopped all the way back! The BLUE baby triceratops!", pic="babydino_blue", fx="hearts")
say(LINA, "Two baby dinos! Green and blue!", act="cheer", also=everyone("lagoon", "cheer"), cam="group", card="2",
    sfx="success")
ask(LINA, "More colours! Blue, like the water. Can you say blue?", act="point", cam="host", card="BLUE",
    gap_after=1.4)
say(DOT, "I see a long purple neck, up in the tall trees!", act="point", cam="cu:dot")

# 5 ---------------------------------------------------------------- stop 3: tall trees (head in the treetop + Dinosaur Moves)
ep.arrive("trees", "The tall, tall trees!", "Tall\nTrees!")
ep.stuck(ROSIE, "The purple baby long-neck has its head way up in the leaves! It's munching, and it won't come down!",
         pic="babydino_purple", act="point", at=("swing", ROSIE))
ep.tries(DOT, "It's shady and a little dark under these trees... but just a little. I can go under. I can do it!",
         act="march")
say(LINA, "Baby dinos love to dance! Let's do the Dinosaur Moves. Maybe she'll come down to dance with us!",
    act="clap", also=everyone("trees", "clap"), cam="group", chapter="Dinosaur Moves song", gap_after=0.6)
song("trees", "song_b_moves.mp3",
     "Move like a dino, move, move, move! Move like a dino, get in the groove! T-rex says stomp, stomp, stomp! "
     "Long-neck says munch, munch, munch! Pterodactyl says flap, flap, flap! Triceratops says swish, swish, swish! "
     "Move like a dino, move, move, move! Move like a dino, get in the groove! Big dinos say roar, roar, roar! "
     "Baby dinos say rawr, rawr, rawr! Now we all stomp on the floor! Stomp, stomp, stomp, and roar!",
     108, word_cards={"stomp": "STOMP", "munch": "MUNCH", "flap": "FLAP", "swish": "SWISH", "roar": "ROAR!"})
say(ROSIE, "Look! Her head is coming down! I'll swing up on the vine to say hello.", act="giggle",
    game={"type": "swing", "who": ROSIE, "lines": 8}, cam="group")
ask(LINA, "The long-neck is tall. Stretch up tall like a long-neck! Now curl up small!", act="hands_up",
    also={DOT: "hands_up"}, cam="group", card="TALL", gap_after=1.8)
ask(LINA, "Swing high! Swing low! Is Rosie up high, or down low?", act="point", cam="host", card="HIGH",
    gap_after=1.8)
found(DOT, "She came down to dance with me! My PURPLE baby sister! She's purple, just like me!",
      pic="babydino_purple", fx="hearts")
say(LINA, "Three baby dinos! Green, blue and purple!", act="cheer", also=everyone("trees", "cheer"), cam="group",
    card="3", sfx="success")
ep.waiting("Mama, we have three! Two more babies, then we're coming home.", act="wave")
say(TOBI, "Dot! There's a little orange tail sticking out of the sand pit!", act="point", cam="kids", sfx="pop")

# 6 ---------------------------------------------------------------- stop 4: dig pit (buried, count the bones) + setback
ep.arrive("dig", "The dino dig! Warm, sandy sand!", "Dino\nDig!")
ep.stuck(FIZZ, "The orange baby stegosaurus is buried in the sand! Only the tips of its back plates are showing!",
         pic="babydino_orange", act="point", peek=0.5, mound=(235, 190, 110))
say(FIZZ, "I'm a fox! Foxes are super diggers! Dig, dig, dig! Oops, sand in my nose! Achoo!", act="sneeze",
    cam="cu:fizz", funny=True)
say(LINA, "Gently, Fizz. Let's dig together, and count what we find.", act="open", cam="host")
say(TOBI, "Dinosaur bones! I found a bone!", act="squat", cam="kids", pic="find5_bone")
ask(LINA, "Count the bones with Tobi! One, two, three!", act="count", cam="host", pic="find5_bone", card="1 2 3",
    gap_after=1.6)
say(FIZZ, "I'll throw you my spade, Dot! Catch!", act="point", cam="group",
    game={"type": "throw", "from": FIZZ, "to": DOT, "pic": "ball"})
ask(DOT, "Got it! Dig with me! Scoop, scoop, scoop!", act="squat", also=everyone("dig", "squat"), cam="group",
    card="DIG", gap_after=1.4)
found(DOT, "The ORANGE baby stegosaurus! Hello, little brother!", pic="babydino_orange", fx="stars")
say(LINA, "Four baby dinos!", act="cheer", also=everyone("dig", "cheer"), cam="group", card="4", sfx="success")
say(PIP, "Four! That's the best! Big frog ROAR! RRROOOAAARRR!", act="frog", cam="cu:pip", sfx="boing")
ep.setback(DOT, "Oh no! The big roar echoed off the rocks! The orange baby got scared and ran away!", lost=True,
           pic="babydino_orange", act="hands_up", face="surprised")
ep.setback(TOBI, "It ran toward the big cave on the hill!", act="point")
say(PIP, "Oh no. My roar was too loud. I'm sorry, Dot.", act="wobble", cam="cu:pip")
say(LINA, "It's okay, Pip. Big roars are for dancing, quiet voices are for babies.", act="open", cam="host",
    card="QUIET")
ask(LINA, "Can you do a tiny, quiet baby roar? Rawr.", act="open", cam="host", card="QUIET", gap_after=1.8)
say(ROSIE, "Look up! Something yellow is flapping on the cliff!", act="point", cam="kids")

# 7 ---------------------------------------------------------------- stop 5: cliff (high nest, up and down, the train)
ep.arrive("cliff", "The rocky cliff! So high up!", "Rocky\nCliff!", act="walk")
ep.stuck(POPPY, "The yellow baby pterodactyl is in a nest way up high! Its wings are too little to fly down!",
         pic="babydino_yellow", act="point", at="back")
ep.waiting("Mama, we're at the cliff! We'll bring them home soon!", act="wave")
say(LINA, "Let's ride the little dino train up the hill to reach it!", act="point", cam="host")
say(TOBI, "All aboard! Choo choo, up the hill!", act="cheer", cam="group",
    game={"type": "train", "who": [TOBI, POPPY, DOT], "lines": 6, "off": True})
ask(LINA, "Is the nest up, or down? Point up! Now point down!", act="point", cam="host", card="UP", gap_after=1.8)
say(POPPY, "Little pterodactyl, flap your wings! We'll flap with you!", act="cheer", cam="group")
chant("cliff", "Flap song! Flap your arms!", "Flap, flap, up and down! Little yellow dino, flutter down!",
      act="dance", intro_by=POPPY)
ask(LINA, "Flap your arms like wings! Flap, flap, flap!", act="cheer", also=everyone("cliff", "cheer"),
    cam="group", card="FLAP", gap_after=1.6)
found(POPPY, "It fluttered down into my arms! The YELLOW baby pterodactyl!", pic="babydino_yellow", fx="stars")
say(LINA, "Four again! Green, blue, purple and yellow!", act="cheer", also=everyone("cliff", "cheer"),
    cam="group", card="4", sfx="success")
ask(LINA, "Yellow, like the sun! Can you say yellow?", act="point", cam="host", card="YELLOW", gap_after=1.4)
say(DOT, "Now we need my orange brother. And he's in the cave. The dark cave.", act="wobble", cam="cu:dot",
    face="surprised")

# 8 ---------------------------------------------------------------- stop 6: the dark cave (Dot's fear)
ep.arrive("cave", "The big cave. It's so dark inside.", "The Dark\nCave!", act="walk")
ep.stuck(TOBI, "Listen! A tiny little rawr. The orange baby is hiding deep in the cave!", pic="babydino_orange",
         act="point", at="back")
ep.waiting("Mama is waiting. This is the very last baby!", who=TOBI, cam="kids")
say(DOT, "I'm scared of the dark. What if it's spooky in there?", act="wobble", cam="cu:dot")
say(LINA, "Look, Dot. Shiny crystals are glowing inside. Purple and blue. It's not so dark!", act="point",
    cam="host", card="BRAVE")
ask(LINA, "Count the glowing crystals! One, two, three, four, five!", act="count", cam="host", card="5",
    gap_after=1.6)
say(FIZZ, "I'll throw you my glowing ball, Dot. Catch! Now you have a light!", act="point", cam="group",
    game={"type": "throw", "from": FIZZ, "to": DOT, "pic": "ball"})
say(DOT, "Got it. Okay. I'll try. Will you hold my hand, Rosie?", act="catch", cam="cu:dot")
ask(LINA, "Tiptoe in with Dot, and say it: I am brave!", act="march", also=everyone("cave", "march"), cam="group",
    card="BRAVE", gap_after=1.8)
found(DOT, "I found you, little brother! You were scared of the dark too, huh? I've got you!",
      pic="babydino_orange", fx="stars")
ep.payoff(DOT, "I went in the dark cave! I'm a brave big brother!", act="yay", also=everyone("cave", "yay"),
          sfx="success")
say(LINA, "Dot! You were scared, and you did it anyway. That's brave!", act="cheer", cam="host", card="BRAVE")
chant("cave", "Brave song! Stomp for Dot!", "Stomp, stomp, into the dark! Dot was brave, he's got a big heart!",
      act="dance")
say(LINA, "Five baby dinos! We found them all! Let's take them home to Mama!", act="cheer",
    also=everyone("cave", "cheer"), cam="group", card="5", fx="confetti")

# 9 ---------------------------------------------------------------- home: the counting song, every rescue remembered, goodbye
ep.arrive("home", "Here's the nest at sunset. Mama, look!", "Home Again!", act="walk")
say(DOT, "Mama says rawr! Thank you, friends!", act="giggle", cam="cu:dot", pic="mama_dino", fx="hearts")
say(LINA, "Let's count the baby dinos home with our counting song! Hold up your fingers!", act="count",
    also=everyone("home", "count"), cam="group", chapter="Counting song", your_turn=True, gap_after=0.6)
song("home", "song_c_count.mp3",
     "One little dino, two little dinos, three little dinos, rawr! Four little dinos, five little dinos, five little "
     "dinos, rawr! Hold up your fingers, one to five. Home in the nest, they're all inside. One, two, three, four, "
     "five. Five baby dinos, rawr, rawr, rawr!", 96,
     word_cards={"one": "1", "two": "2", "three": "3", "four": "4", "five": "5"})
say(LINA, "Let's sit and rest. Take a big breath in... and out.", act="open", cam="host", calm=True,
    chapter="Quiet time and goodbye", gap_after=1.6)
say(TOBI, "Green T-rex, in the ferns.", act="count", cam="kids", calm=True, pic="babydino_green")
say(ROSIE, "Blue triceratops, on the stepping stones.", act="giggle", cam="kids", calm=True, pic="babydino_blue")
say(DOT, "Purple long-neck, in the tall trees. Just like me!", act="giggle", cam="cu:dot", calm=True,
    pic="babydino_purple")
say(LINA, "Yellow pterodactyl, on the high cliff.", act="open", cam="host", calm=True, pic="babydino_yellow")
say(DOT, "And orange stegosaurus, in the dark cave. I was scared, but I tried. I'm brave!", act="hands_up",
    cam="cu:dot", calm=True, card="BRAVE", pic="babydino_orange")
ask(LINA, "Say it with Dot, nice and proud. I am brave!", act="open", cam="host", calm=True, card="BRAVE",
    gap_after=1.8)
say(TOBI, "Next time... I'm learning big-kid habits! Washing hands, brushing teeth, and the potty!", act="cheer",
    cam="kids", teaser=True)
ask(LINA, "Wave goodbye with us! Let's sing our goodbye song!", act="wave", also=everyone("home", "wave"), cam="group",
    gap_after=0.6)
say([LINA, DOT, TOBI, ROSIE, FIZZ], "Bye bye, bye bye, see you soon! Bye bye, bye bye, rawr rawr roo!", chant=True,
    act="wave", also=everyone("home", "wave"), cam="group", gap_after=0.6)
say([LINA, DOT, TOBI, ROSIE, FIZZ], "Bye bye, friends! See you next time!", act="wave", also=everyone("home", "wave"),
    cam="group", endcard="Bye bye!\nSee you next time!", sfx="success")

ep.write()
