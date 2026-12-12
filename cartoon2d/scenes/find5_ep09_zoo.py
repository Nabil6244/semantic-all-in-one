"""Toddler title 9 - "Hide & Seek at the Zoo" (Kids Channel 3 format, about 15 min; the freeze dance episode's teaser
promised it). Host Ms Molly; hero Rosie, the smallest friend, who is shy of big loud animals.

Writes find5_ep09_zoo.json (script) + find5_ep09_zoo_render.json next to this file (cartoon2d/ch3.py).
Places: new Flow art find5e9_*.png. Stickers: zoobaby_{lion,elephant,giraffe,monkey,penguin}.png (goal family
"zoobaby"), find5_{zoomap,zookeeper_hat,peanut,fish_bucket,binoculars}.png. Songs: ACE-Step v1.5 XL (acemusic.ai),
toddler_find5/video09_zoo/songs/.

The story: it's Baby Animal Day at the zoo. Five baby animals are playing hide and seek, and the friends have to find
them all before the zoo's baby party. Rosie loves babies, but the big grown-up animals are so big and loud!
  lion rocks     - baby lion hides behind a rock; Mama Lion ROARS (Peekaboo Zoo song). Rosie hides behind Ms Molly
  elephant pool  - baby elephant hides in the tall grass; an elephant splash (Stomp Like an Elephant song)
  giraffe trees  - baby giraffe hides behind a tall tree trunk; stretch tall, count the spots
  monkey jungle  - baby monkey up a vine by the swing; swing and ooh-ooh
  setback        - the baby monkey swings away again, to the penguin pool
  penguin pool   - baby penguin hides behind the ice; waddle; the baby monkey comes back too
  zoo train      - a zoo train ride home; Rosie says hello to a big animal all by herself (I'm Not Scared of the Zoo song)
Then sunset at the zoo picnic: calm recap, a teaser for the one-hour compilation, goodbye.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ch3 import Episode, MOLLY, NIA, POPPY, TOBI, ROSIE, FIZZ, PIP, DOT  # noqa: E402

BG = "cartoon2d/art/bg/{}.png"
SONGS = "toddler_find5/video09_zoo/songs/"
ep = Episode("find5_ep09_zoo", goal=("zoobaby", 5), music="sunny", hero=ROSIE, giver="find5_zoomap", host=MOLLY,
             learn=["lion", "elephant", "giraffe", "monkey", "penguin", "roar", "brave"])
ep.place("gate", BG.format("find5e9_gate"), [MOLLY, ROSIE, TOBI, NIA, PIP])
ep.place("lions", BG.format("find5e9_lions"), [MOLLY, ROSIE, TOBI, DOT])
ep.place("elephants", BG.format("find5e9_elephants"), [MOLLY, ROSIE, NIA, FIZZ, PIP])
ep.place("giraffes", BG.format("find5e9_giraffes"), [MOLLY, ROSIE, POPPY, DOT])
ep.place("monkeys", BG.format("find5e9_monkeys"), [MOLLY, ROSIE, TOBI], rides={TOBI: "swing"})
ep.place("penguins", BG.format("find5e9_penguins"), [MOLLY, ROSIE, NIA, PIP, POPPY])
ep.place("station", BG.format("find5e9_station"), [MOLLY, ROSIE, TOBI, DOT, FIZZ])
ep.place("picnic", BG.format("find5e9_picnic"), [MOLLY, ROSIE, NIA, DOT, PIP], music="calm")
say, ask, found = ep.say, ep.ask, ep.found


def everyone(place, act):
    return {w: act for w in ep.places[place]["who"][1:]}


def chant(place, intro, words, act="dance", who=None, intro_by=MOLLY):
    who = who or ep.places[place]["who"]
    ask(intro_by, intro, act="clap", also=everyone(place, "clap"), cam="group", gap_after=0.4)
    say(who, words, chant=True, act=act, also=everyone(place, act), cam="group")


def song(place, file, lyrics, bpm, act="dance", who=None, **k):
    """A real sung song (ACE-Step): everybody here sings and dances along, the bed steps out under it."""
    who = who or ep.places[place]["who"]
    say(who, lyrics, chant=True, song=SONGS + file, song_bpm=bpm, act=act, also=everyone(place, act), cam="group",
        your_turn=True, gap_after=0.8, **k)


# 1 ---------------------------------------------------------------- cold open: the goal, the hero, the fear (zoo gate)
say(ROSIE, "The zoo! The zoo! It's Baby Animal Day!", act="jump", place="gate", cam="kids", sfx="whoosh",
    pic="find5_zoomap", chapter="Baby Animal Day")
say(MOLLY, "Five baby animals are playing hide and seek! Let's find all five before the baby party!", act="open",
    cam="host", pic="find5_zoomap", goal=True)
say(NIA, "A baby lion, elephant, giraffe, monkey and penguin! One, two, three, four, five!", act="count",
    cam="group", card="1 2 3 4 5")
ep.want(ROSIE, "I love baby animals! I want to find all five and give them a little wave!", act="cheer")
ep.want(ROSIE, "But the grown-up animals are so big. And so loud. What if they roar at me?", act="wobble",
        face="surprised")
say(MOLLY, "Big animals can feel a bit scary, Rosie. We'll stay together and say hello, one step at a time.",
    act="open", cam="host", card="TOGETHER")
say([MOLLY, ROSIE, TOBI, NIA, PIP], "Ready or not, here we come!", act="yay", also=everyone("gate", "yay"),
    cam="group", title="Zoo Hide\nand Seek!", fx="confetti", sfx="success", gap_after=1.4)

# 2 ---------------------------------------------------------------- hello song + names
say(MOLLY, "Clap along with our hello song!", act="clap", also=everyone("gate", "clap"), cam="group",
    your_turn=True, chapter="Hello song", gap_after=0.4)
say([MOLLY, ROSIE, TOBI, NIA, PIP], "Hello, hello, zoo friends too! Hide and seek, we'll find you!", chant=True,
    act="dance", also=everyone("gate", "dance"), cam="group")
say(MOLLY, "Hi friends! I'm Ms Molly!", act="wave", cam="host", gap_after=0.4)
say(ROSIE, "I'm Rosie! I'm the smallest, but I'm a good finder!", act="giggle", cam="kids")
say(TOBI, "I'm Tobi! I have the zoo map!", act="point", cam="kids", pic="find5_zoomap")
say(NIA, "I'm Nia! I brought binoculars! Look far, far away!", act="hands_up", cam="group", pic="find5_binoculars")
say(PIP, "And I'm Pip! I'm a frog. Am I in the zoo too? Ribbit!", act="frog", cam="cu:pip", funny=True, sfx="boing")
ask(MOLLY, "Make binoculars with your hands, and look! What can you see?", act="open", cam="host",
    pic="find5_binoculars", card="LOOK", gap_after=1.8)
say(TOBI, "The map says lions first! This way!", act="run", cam="kids", sfx="pop")

# 3 ---------------------------------------------------------------- stop 1: lion rocks (ROAR, Peekaboo Zoo song)
ep.arrive("lions", "The lion rocks! Big sunny rocks!", "Lion\nRocks!")
ep.stuck(DOT, "I see a fluffy tail! The baby lion is hiding behind the big rock, at the back!",
         pic="zoobaby_lion", act="point", at="back")
say(DOT, "ROAR! That was Mama Lion! So loud!", act="stomp", cam="cu:dot", sfx="boing")
say(ROSIE, "Eek! I'm hiding behind Ms Molly!", act="wobble", cam="kids", face="surprised")
say(MOLLY, "Mama Lion is just saying hello, Rosie. A roar is how lions talk. Let's roar back, nicely!",
    act="open", cam="host", card="ROAR")
ask(MOLLY, "Make your lion claws, and give a big friendly ROAR!", act="hands_up", also=everyone("lions", "hands_up"),
    cam="group", card="ROAR!", gap_after=1.8)
say(MOLLY, "Let's sing the Peekaboo Zoo song to find the baby!", act="clap", also=everyone("lions", "clap"),
    cam="group", chapter="Peekaboo zoo song", gap_after=0.6)
song("lions", "song_a_peekaboo.mp3",
     "Peekaboo, peekaboo, who is hiding in the zoo? Peekaboo, peekaboo, I can see you! A fluffy lion with a little "
     "roar, an elephant stomping on the floor, a tall giraffe and a monkey too, a waddly penguin says how do you do! "
     "Peekaboo, peekaboo, who is hiding in the zoo? Peekaboo, peekaboo, I can see you!",
     104, word_cards={"peekaboo": "PEEKABOO!", "lion": "LION", "elephant": "ELEPHANT", "giraffe": "GIRAFFE",
                      "penguin": "PENGUIN"})
say(TOBI, "Peekaboo, baby lion! Come and play! Here's a ball, catch, Rosie!", act="point", cam="group",
    game={"type": "throw", "from": TOBI, "to": ROSIE, "pic": "ball", "bounces": 1})
found(ROSIE, "Peekaboo! I found the baby lion! The first baby!", pic="zoobaby_lion", fx="stars")
say(MOLLY, "One! The baby lion! Lions roar!", act="cheer", also=everyone("lions", "cheer"), cam="group",
    card="1", sfx="success")
ep.tries(ROSIE, "The roar was loud, but it was only hello. Hello, Mama Lion! I waved!", act="wave")
ep.waiting("One baby found! Four more are hiding!", act="point")

# 4 ---------------------------------------------------------------- stop 2: elephant pool (STOMP, elephant song)
ep.arrive("elephants", "The elephant pool! Splashy water!", "Elephant\nPool!")
ep.stuck(NIA, "I see a little grey trunk! The baby elephant is hiding in the tall grass, over there!",
         pic="zoobaby_elephant", act="point", at="back")
say(FIZZ, "Splash! Mama Elephant sprayed me with her trunk! I'm a wet cat!", act="giggle", cam="cu:fizz",
    funny=True, sfx="pop")
say(ROSIE, "Elephants are SO big. Their feet go stomp, stomp!", act="wobble", cam="kids")
say(MOLLY, "Big, but gentle. Let's stomp like elephants and swing our trunks!", act="open", cam="host",
    card="STOMP", chapter="Elephant song", gap_after=0.6)
song("elephants", "song_b_stomp.mp3",
     "Stomp, stomp, like an elephant, swing your trunk, so elegant! Stomp, stomp, big and slow, spray the water, here "
     "we go! Big ears flap, flap, flap, big feet tap, tap, tap, trumpet loud, toot toot toot, a baby elephant is so "
     "cute! Stomp, stomp, like an elephant, swing your trunk, so elegant!",
     100, act="stomp", word_cards={"stomp": "STOMP", "trunk": "TRUNK", "ears": "EARS", "toot": "TOOT!"})
say(PIP, "I'll hop through the grass! Hop, hop! Here you go, Nia! Catch the peanut!", act="frog", cam="group",
    game={"type": "throw", "from": PIP, "to": NIA, "pic": "find5_peanut", "bounces": 1})
found(NIA, "The baby elephant followed the peanut! The second baby!", pic="zoobaby_elephant", fx="stars")
say(MOLLY, "Two! The baby elephant! Elephants stomp and toot!", act="cheer", also=everyone("elephants", "cheer"),
    cam="group", card="2", sfx="success")
ask(MOLLY, "Make a trunk with your arm, and trumpet! Toot, toot!", act="hands_up",
    also=everyone("elephants", "hands_up"), cam="group", card="TOOT", gap_after=1.6)

# 5 ---------------------------------------------------------------- stop 3: giraffe trees (TALL, count the spots)
ep.arrive("giraffes", "The giraffe trees! Look up, up, up!", "Giraffe\nTrees!")
ep.stuck(POPPY, "The baby giraffe is hiding behind the tallest tree trunk! I only see its spots!",
         pic="zoobaby_giraffe", act="point", at="back")
say(DOT, "Mama Giraffe is so tall! Her head is in the clouds! Hello up there!", act="hands_up", cam="cu:dot",
    funny=True)
say(ROSIE, "She's tall, but she's munching leaves. Munch, munch. She's not scary. She's gentle!", act="giggle",
    cam="kids")
ask(MOLLY, "Stretch your neck up tall like a giraffe! Tall, tall, tall!", act="hands_up",
    also=everyone("giraffes", "hands_up"), cam="group", card="TALL", gap_after=1.8)
ask(MOLLY, "Let's count the baby's spots! One, two, three, four, five!", act="count", cam="host", card="1 2 3 4 5",
    gap_after=1.6)
say(POPPY, "Baby giraffe, catch the leaf! Here, Dot, throw it to the baby!", act="point", cam="group",
    game={"type": "throw", "from": POPPY, "to": DOT, "pic": "find5_leaf", "bounces": 1})
found(DOT, "The baby giraffe came out for the leaf! The third baby!", pic="zoobaby_giraffe", fx="stars")
say(MOLLY, "Three! The baby giraffe! Giraffes are tall!", act="cheer", also=everyone("giraffes", "cheer"),
    cam="group", card="3", sfx="success")
ep.tries(ROSIE, "I said hello to Mama Giraffe all by myself! She's so big, and I'm so small, but I did it!",
         act="yay")

# 6 ---------------------------------------------------------------- stop 4: monkey jungle (swing, OOH OOH) + setback
ep.arrive("monkeys", "The monkey jungle! Vines and swings!", "Monkey\nJungle!")
ep.stuck(ROSIE, "The baby monkey is hiding by the swing, in the leaves!", pic="zoobaby_monkey", act="point",
         at=("swing", TOBI))
say(TOBI, "Ooh ooh, ah ah! I'm a cheeky monkey! Scratch, scratch!", act="giggle", cam="kids", funny=True,
    sfx="boing")
say(TOBI, "Wheee! I'll swing high, like a monkey, and look in the leaves!", act="cheer", cam="group",
    game={"type": "swing", "who": TOBI, "lines": 8})
ask(MOLLY, "Scratch like a monkey! Ooh ooh, ah ah! Swing your arms!", act="dance",
    also=everyone("monkeys", "dance"), cam="group", card="OOH OOH", gap_after=1.8)
ask(MOLLY, "Count Tobi's swings! One, two, three, four, five!", act="count", cam="host", card="5", gap_after=1.6)
found(TOBI, "I see you! The baby monkey! The fourth baby!", pic="zoobaby_monkey", fx="stars")
say(MOLLY, "Four! The baby monkey! Monkeys swing and say ooh ooh!", act="cheer", also=everyone("monkeys", "cheer"),
    cam="group", card="4", sfx="success")
say(TOBI, "Uh oh. The baby monkey grabbed a vine... wheee!", act="point", cam="kids")
ep.setback(ROSIE, "Oh no! The baby monkey swung away again! It wants to keep playing hide and seek!", lost=True,
           pic="zoobaby_monkey", act="hands_up", face="surprised")
ep.setback(TOBI, "It swung towards the penguin pool!", act="point", pic="find5_zoomap")
say(MOLLY, "Silly baby monkey! That's okay. Let's follow, and find the baby penguin too.", act="open",
    cam="host", card="TRY AGAIN")

# 7 ---------------------------------------------------------------- stop 5: penguin pool (WADDLE, two babies)
ep.arrive("penguins", "The penguin pool! Icy rocks and cold water!", "Penguin\nPool!")
ep.stuck(NIA, "The baby penguin is hiding behind the big ice block, at the back!", pic="zoobaby_penguin",
         act="point", at="back")
say(PIP, "Brrr! It's chilly! My froggy toes are cold!", act="frog", cam="cu:pip", funny=True)
ask(MOLLY, "Waddle like a penguin! Arms down, feet out. Waddle, waddle!", act="walk",
    also=everyone("penguins", "walk"), cam="group", card="WADDLE", gap_after=1.8)
say(POPPY, "Penguins love fish! Here's the fish bucket! Catch, Rosie!", act="point", cam="group",
    game={"type": "throw", "from": POPPY, "to": ROSIE, "pic": "find5_fish_bucket", "bounces": 0})
found(ROSIE, "The baby penguin waddled out for a fish! The fifth baby!", pic="zoobaby_penguin", fx="stars")
say(NIA, "And look who's on the ice! The baby monkey, eating a banana!", act="point", cam="group")
found(NIA, "We found the baby monkey again! Peekaboo!", pic="zoobaby_monkey", fx="stars")
say(MOLLY, "Five! All five baby animals are found!", act="cheer", also=everyone("penguins", "cheer"),
    cam="group", card="5", sfx="success", fx="confetti")
chant("penguins", "Penguin song!", "Waddle, waddle, slide on the ice! Baby penguin, isn't it nice!", act="dance",
      intro_by=PIP)
ep.waiting("All five babies! Now to the zoo train, for the baby party!", act="point")

# 8 ---------------------------------------------------------------- stop 6: zoo train (Rosie's brave hello)
ep.arrive("station", "The zoo train station! All aboard!", "Zoo\nTrain!", act="walk")
ep.stuck(DOT, "The party bag is on the train's front seat, by the big rhino's fence!", pic="find5_zookeeper_hat",
         act="point", at="back")
say(ROSIE, "The rhino is the biggest of all. Hmm. Can I say hello to him by myself?", act="think", cam="kids")
say(MOLLY, "You can do it, Rosie. We're right here with you.", act="open", cam="host", card="BRAVE")
say(TOBI, "All aboard the zoo train! Choo choo! Hold on, everybody!", act="cheer", cam="group",
    game={"type": "train", "who": [TOBI, DOT, FIZZ], "lines": 6, "off": True})
ep.payoff(ROSIE, "Hello, big rhino! He... he smiled at me! I'm not scared of the zoo anymore!", act="wave",
          also=everyone("station", "wave"), sfx="success")
say(MOLLY, "Rosie! You were a little bit scared, and you said hello anyway. That's brave!", act="cheer",
    cam="host", card="BRAVE")
say(MOLLY, "Let's sing Rosie's song! All the zoo animals are dancing!", act="clap", also=everyone("station", "clap"),
    cam="group", chapter="Not scared of the zoo song", gap_after=0.6)
song("station", "song_c_zoo.mp3",
     "I'm not scared of the zoo, of the zoo, of the zoo! Big animals say hello, and I say hello too! The lion roars, "
     "it's just hello, the elephant stomps so big and slow, the giraffe is tall, the monkey's small, I can wave to "
     "them all! I'm not scared of the zoo, of the zoo, of the zoo! Big animals say hello, and I say hello too!",
     100, word_cards={"zoo": "ZOO", "hello": "HELLO!", "lion": "LION", "monkey": "MONKEY"})
say(FIZZ, "Ooh ooh! The baby monkey is waving at me! Or is he picking my fur? Ha ha!", act="giggle", cam="cu:fizz",
    funny=True)

# 9 ---------------------------------------------------------------- sunset picnic: calm recap, goodbye
ep.arrive("picnic", "The zoo picnic lawn, at sunset. The baby party!", "Baby\nParty!", act="walk")
say(ROSIE, "All five baby animals are playing together! So cute!", act="giggle", cam="kids", pic="find5_zoomap",
    fx="hearts")
say(MOLLY, "Let's sit on the blanket and rest. Take a big breath in... and out.", act="open", cam="host", calm=True,
    chapter="Quiet time and goodbye", gap_after=1.6)
say(ROSIE, "Baby one: the lion. Roar means hello.", act="wave", cam="kids", calm=True, pic="zoobaby_lion")
say(NIA, "Baby two: the elephant. Stomp, and toot.", act="giggle", cam="group", calm=True, pic="zoobaby_elephant")
say(DOT, "Baby three: the giraffe. So tall!", act="hands_up", cam="cu:dot", calm=True, pic="zoobaby_giraffe")
say(PIP, "Baby four: the monkey. Ooh ooh!", act="frog", cam="cu:pip", calm=True, pic="zoobaby_monkey")
say(MOLLY, "And baby five: the penguin. Waddle, waddle.", act="open", cam="host", calm=True, pic="zoobaby_penguin")
say(ROSIE, "Big animals are gentle friends. I'm small, but I'm brave!", act="yay", cam="kids", calm=True,
    card="BRAVE")
ask(MOLLY, "Wave goodnight to the zoo animals. Goodnight, lion! Goodnight, penguin!", act="wave", cam="host",
    calm=True, card="GOODNIGHT", gap_after=1.8)
say(DOT, "Next time... a whole hour of our songs and stories! Rawr!", act="stomp", cam="cu:dot", teaser=True)
ask(MOLLY, "Wave goodbye with us! Let's sing our goodbye song!", act="wave", also=everyone("picnic", "wave"),
    cam="group", gap_after=0.6)
say([MOLLY, ROSIE, NIA, DOT, PIP], "Bye bye, bye bye, see you soon! Bye bye, bye bye, sleepy moon!", chant=True,
    act="wave", also=everyone("picnic", "wave"), cam="group", gap_after=0.6)
say([MOLLY, ROSIE, NIA, DOT, PIP], "Bye bye, friends! See you next time!", act="wave",
    also=everyone("picnic", "wave"), cam="group", endcard="Bye bye!\nSee you next time!", sfx="success")

ep.write()
