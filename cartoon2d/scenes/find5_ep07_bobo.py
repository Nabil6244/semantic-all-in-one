"""Toddler title 7 - "Help Bobo Find His Happy" (Kids Channel 3 format, about 15 min; the doctor episode's teaser
promised it). Host Ms Molly; hero Bobo the Bear (Ch1/Ch2 sidekick).

Writes find5_ep07_bobo.json (script) + find5_ep07_bobo_render.json next to this file (cartoon2d/ch3.py).
Places: new Flow art find5e7_*.png. Stickers: happyheart_{red,orange,yellow,green,purple}.png (goal family
"happyheart"), find5_{happyjar,balloon_pop,sandcastle,umbrella_rainbow,cupcake}.png. Songs: ACE-Step v1.5 XL
(acemusic.ai), toddler_find5/video07_bobo/songs/.

The story: Bobo wakes up and his happy is gone. His happy jar is empty! Five happy hearts are hiding, and each stop
meets a big feeling and a little way to help it:
  garden     - SAD: Bobo's balloon popped; a hug helps (Feelings song). The red heart is in a flower pot
  beach      - CROSS: a wave knocked his sandcastle; stamp your feet and count to five (Stamp and Count song)
  meadow     - SCARED: thunder rumbles; hold hands and wait for the rainbow
  setback    - a gust of wind blows the green heart away, Bobo feels sad again; friends help him try again
  park       - the leaf pile: kick leaves, find the green heart again (silly is a feeling too!)
  playroom   - SILLY: giggles and a dance party
  bakery     - KIND: bake cupcakes and share one; the purple heart
Then home: the happy jar is full, Bobo found his happy: it was with his friends all along (I Found My Happy song),
calm recap, a teaser for the freeze dance episode, goodbye.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ch3 import Episode, MOLLY, BOBO, NIA, POPPY, TOBI, ROSIE, FIZZ, PIP, DOT  # noqa: E402

BG = "cartoon2d/art/bg/{}.png"
SONGS = "toddler_find5/video07_bobo/songs/"
ep = Episode("find5_ep07_bobo", goal=("happyheart", 5), music="sunny", hero=BOBO, giver="find5_happyjar", host=MOLLY,
             learn=["happy", "sad", "cross", "scared", "silly", "kind", "hug"])
ep.place("cottage", BG.format("find5e7_cottage"), [MOLLY, BOBO, ROSIE, FIZZ])
ep.place("garden", BG.format("find5e7_garden"), [MOLLY, BOBO, ROSIE, NIA, PIP])
ep.place("beach", BG.format("find5e7_beach"), [MOLLY, BOBO, TOBI, DOT])
ep.place("meadow", BG.format("find5e7_meadow"), [MOLLY, BOBO, NIA, ROSIE, FIZZ])
ep.place("park", BG.format("find5e7_park"), [MOLLY, BOBO, PIP, TOBI, DOT])
ep.place("playroom", BG.format("find5e7_playroom"), [MOLLY, BOBO, POPPY, FIZZ])
ep.place("bakery", BG.format("find5e7_bakery"), [MOLLY, BOBO, NIA, ROSIE, TOBI])
ep.place("home", BG.format("find5e7_home"), [MOLLY, BOBO, ROSIE, DOT, FIZZ], music="calm")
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


# 1 ---------------------------------------------------------------- cold open: the goal, the hero, the problem (cottage)
say(BOBO, "Good morning... Hmm. I don't feel happy today.", act="wobble", place="cottage", cam="cu:bobo",
    sfx="whoosh", pic="find5_happyjar", chapter="Bobo's happy")
say(ROSIE, "Bobo's happy jar is empty! His happy hearts are gone!", act="point", cam="kids", pic="find5_happyjar")
say(MOLLY, "Five happy hearts are hiding! Let's find all five and fill Bobo's happy jar!", act="open", cam="host",
    pic="find5_happyjar", goal=True)
say(FIZZ, "Five hearts! Red, orange, yellow, green and purple! One, two, three, four, five!", act="count",
    cam="cu:fizz", card="1 2 3 4 5")
ep.want(BOBO, "I want my happy back! I want to bounce and giggle again!", act="cheer")
ep.want(BOBO, "But my tummy feels grey and heavy. What if my happy never comes back?", act="wobble",
        face="surprised")
say(MOLLY, "Everybody has big feelings, Bobo. Feelings come and go, like clouds. We'll help you, one step at a time.",
    act="open", cam="host", card="FEELINGS")
say([MOLLY, BOBO, ROSIE, FIZZ], "Happy hearts! Let's go!", act="yay", also=everyone("cottage", "yay"),
    cam="group", title="Find Bobo's\nHappy!", fx="confetti", sfx="success", gap_after=1.4)

# 2 ---------------------------------------------------------------- hello song + names
say(MOLLY, "Clap along with our hello song!", act="clap", also=everyone("cottage", "clap"), cam="group",
    your_turn=True, chapter="Hello song", gap_after=0.4)
say([MOLLY, BOBO, ROSIE, FIZZ], "Hello, hello, how do you feel? Every feeling, big or small, is real!", chant=True,
    act="dance", also=everyone("cottage", "dance"), cam="group")
say(MOLLY, "Hi friends! I'm Ms Molly!", act="wave", cam="host", gap_after=0.4)
say(BOBO, "I'm Bobo the bear. Hello.", act="wave", cam="cu:bobo")
say(ROSIE, "I'm Rosie! I'm Bobo's friend!", act="giggle", cam="kids")
say(FIZZ, "And I'm Fizz! I'll make Bobo giggle! Look, I'm a teapot! Whistle!", act="giggle", cam="cu:fizz",
    funny=True, sfx="boing")
say(BOBO, "Hmm. That's a little bit funny.", act="think", cam="cu:bobo")
ask(MOLLY, "How do you feel today? Show me a happy face! Now a sad face!", act="open", cam="host", card="FEELINGS",
    gap_after=1.8)
ask(MOLLY, "Put your hand on your tummy. Is it a happy tummy?", act="open", cam="host", card="TUMMY",
    gap_after=1.6)
say(ROSIE, "I see something red, out in the garden! Let's go!", act="run", cam="kids", sfx="pop")

# 3 ---------------------------------------------------------------- stop 1: garden (SAD, a hug, the Feelings song)
ep.arrive("garden", "The garden! Flowers and butterflies!", "The\nGarden!")
ep.stuck(NIA, "There's a red heart! It's deep inside the big flower pot!", pic="happyheart_red", act="point",
         peek=0.5, mound=(190, 90, 60))
say(BOBO, "And look. My red balloon got caught on the rose bush. Pop! It's gone. Now I feel sad.", act="wobble",
    cam="cu:bobo", pic="find5_balloon_pop", face="surprised")
say(MOLLY, "Sad is a feeling. It's okay to feel sad. What helps when we feel sad?", act="open", cam="host",
    card="SAD")
say(ROSIE, "A big hug! Come here, Bobo!", act="hands_up", cam="group")
ask(MOLLY, "Give yourself a big hug. Squeeze! A hug helps sad feel better.", act="hands_up",
    also=everyone("garden", "hands_up"), cam="group", card="HUG", gap_after=1.8)
say(PIP, "I'll dig the heart out with my froggy feet! Catch it, Bobo!", act="frog", cam="group",
    game={"type": "throw", "from": PIP, "to": BOBO, "pic": "happyheart_red", "bounces": 1})
found(BOBO, "A red happy heart! The first one!", pic="happyheart_red", fx="stars")
say(MOLLY, "One! A red heart, from a big hug!", act="cheer", also=everyone("garden", "cheer"), cam="group",
    card="1", sfx="success")
say(MOLLY, "Let's sing the Feelings song! Make a face for every feeling!", act="clap",
    also=everyone("garden", "clap"), cam="group", chapter="Feelings song", gap_after=0.6)
song("garden", "song_a_feelings.mp3",
     "Happy, sad, cross and scared, all my feelings, everywhere! Big or small, it's okay, feelings come and go away! "
     "When I'm happy, I smile wide! When I'm sad, I cry inside. When I'm cross, I stamp my feet. When I'm scared, a "
     "hug is sweet! Happy, sad, cross and scared, all my feelings, everywhere! Big or small, it's okay, feelings come "
     "and go away!",
     104, word_cards={"happy": "HAPPY", "sad": "SAD", "cross": "CROSS", "scared": "SCARED", "hug": "HUG"})
ep.tries(BOBO, "The hug helped. My tummy is a tiny bit less grey.", act="think")
ep.waiting("One heart in the happy jar! Four to go!", act="point")

# 4 ---------------------------------------------------------------- stop 2: beach (CROSS, stamp and count)
ep.arrive("beach", "The beach! Sand, sea and seagulls!", "The\nBeach!")
ep.stuck(DOT, "The orange heart is on top of the tall rock, by the sea!", pic="happyheart_orange", act="point",
         at="back")
say(BOBO, "I'll build a sandcastle first. Pat, pat... SPLASH! A wave knocked it down!", act="wobble", cam="cu:bobo",
    pic="find5_sandcastle", sfx="boing")
say(BOBO, "Grrr! I'm CROSS! I'm so cross!", act="stomp", cam="cu:bobo", face="surprised")
say(MOLLY, "Cross is a feeling too. When we feel cross, we can stamp our feet, and count to five.", act="open",
    cam="host", card="CROSS")
say(DOT, "Dinosaurs stamp best! Let's sing the stamp song!", act="stomp", cam="cu:dot",
    chapter="Stamp and count song", gap_after=0.6)
song("beach", "song_b_stamp.mp3",
     "Stamp, stamp, stamp your feet, when you're cross, feel the beat! Count to five, and breathe it out, now we don't "
     "need to shout! One, two, three, four, five, big breath in, I feel alive! Shake your hands and roll your arms, now "
     "I'm calm and I'm warm! Stamp, stamp, stamp your feet, when you're cross, feel the beat! Count to five, and "
     "breathe it out, now we don't need to shout!",
     108, act="stomp", word_cards={"stamp": "STAMP", "five": "5", "breathe": "BREATHE", "calm": "CALM"})
say(BOBO, "Phew. I'm not cross anymore. Let's build it again, together!", act="cheer", cam="cu:bobo")
say(TOBI, "I'll climb the rock! Got the heart! Catch, Bobo!", act="hands_up", cam="group",
    game={"type": "throw", "from": TOBI, "to": BOBO, "pic": "happyheart_orange", "bounces": 1})
found(BOBO, "An orange happy heart! The second one!", pic="happyheart_orange", fx="stars")
say(MOLLY, "Two! An orange heart, from stamping and counting!", act="cheer", also=everyone("beach", "cheer"),
    cam="group", card="2", sfx="success")
say(TOBI, "Look! Our new sandcastle has a seagull on top! He's the king!", act="giggle", cam="group", funny=True)
ask(MOLLY, "Count to five with your fingers. One, two, three, four, five!", act="count", cam="host", card="5",
    gap_after=1.6)

# 5 ---------------------------------------------------------------- stop 3: meadow (SCARED, hold hands, the rainbow)
ep.arrive("meadow", "The meadow! Oh, big grey clouds!", "The\nMeadow!")
ep.stuck(NIA, "The yellow heart is way over there, by the old tree, across the long grass!", pic="happyheart_yellow",
         act="point", at="back")
say(FIZZ, "Rumble, rumble! Was that my tummy? No! It's thunder!", act="wobble", cam="cu:fizz", sfx="boing",
    funny=True)
say(BOBO, "Thunder is loud. I feel scared.", act="wobble", cam="cu:bobo", face="surprised")
say(MOLLY, "Scared is a feeling. When we feel scared, we hold a friend's hand.", act="open", cam="host",
    card="SCARED")
say(ROSIE, "Hold my hand, Bobo! Let's walk in a line, like a train! Choo choo!", act="cheer", cam="group",
    game={"type": "train", "who": [BOBO, ROSIE, NIA], "lines": 6, "off": True})
ask(MOLLY, "Hold hands with someone next to you. Squeeze, and say: I'm with you!", act="open", cam="host",
    card="HOLD HANDS", gap_after=1.8)
say(NIA, "Look! The clouds are going. There's a rainbow!", act="point", cam="group", pic="find5_umbrella_rainbow",
    fx="hearts")
found(NIA, "And under the rainbow, a yellow happy heart! The third one!", pic="happyheart_yellow", fx="stars")
say(MOLLY, "Three! A yellow heart, from holding hands!", act="cheer", also=everyone("meadow", "cheer"),
    cam="group", card="3", sfx="success")
ep.tries(BOBO, "I was scared, but holding hands helped. I feel a bit brighter now. Like the sun!", act="cheer")
say(FIZZ, "Uh oh. Feel that? Whooo! The wind!", act="hands_up", cam="cu:fizz")
ep.setback(BOBO, "Oh no! The wind blew the lid off my happy jar, and the yellow heart flew away!", lost=True,
           pic="happyheart_yellow", act="hands_up", face="surprised")
ep.setback(ROSIE, "It blew all the way to the park, into the leaves!", act="point")
say(BOBO, "Now I feel sad again. Grey and heavy.", act="wobble", cam="cu:bobo")
say(MOLLY, "Feelings come and go, Bobo. We know what helps now. Let's try again, together.", act="open",
    cam="host", card="TRY AGAIN")
ask(MOLLY, "Blow like the wind! Whooo!", act="hands_up", also=everyone("meadow", "hands_up"), cam="group",
    card="WHOOO", gap_after=1.6)

# 6 ---------------------------------------------------------------- stop 4: park (the leaf pile, get the yellow back)
ep.arrive("park", "The park! Big piles of crunchy leaves!", "The\nPark!")
ep.stuck(DOT, "The yellow heart is in the big leaf pile! Only a little bit is sticking out!", pic="happyheart_yellow",
         act="point", peek=0.5, mound=(214, 120, 40))
say(PIP, "Let's kick the leaves! Kick, kick! Crunch, crunch!", act="frog", cam="cu:pip", sfx="boing")
ask(MOLLY, "Kick the leaves with Pip! Kick, kick, crunch!", act="stomp", also=everyone("park", "stomp"),
    cam="group", card="KICK", gap_after=1.8)
say(TOBI, "Leaves everywhere! Catch the ball, Dot, it was under the leaves too!", act="point", cam="group",
    game={"type": "throw", "from": TOBI, "to": DOT, "pic": "ball", "bounces": 1})
say(BOBO, "Ha! A leaf landed on Dot's head! Dot, you look like a tree! Ha ha ha!", act="laugh", cam="cu:bobo",
    funny=True)
found(DOT, "The yellow heart is back! Three again!", pic="happyheart_yellow", fx="stars")
say(MOLLY, "Three again! And Bobo, you laughed! I heard a giggle!", act="cheer", also=everyone("park", "cheer"),
    cam="group", card="3", sfx="success")
chant("park", "Leaf song!", "Crunch, crunch, leaves go round! Happy giggles all around!", act="dance",
      intro_by=PIP)
ep.waiting("Three hearts back in the jar! Two more to go!", act="point")

# 7 ---------------------------------------------------------------- stop 5: playroom (SILLY, the dance party)
ep.arrive("playroom", "The playroom! Toys and a dress-up box!", "Play-\nroom!")
ep.stuck(POPPY, "The green heart is on top of the tall toy shelf! Too high to reach!", pic="happyheart_green",
         act="point", at="back")
say(FIZZ, "Silly is a feeling too! Look, I'm wearing a pot on my head! I'm a robot! Beep boop!", act="giggle",
    cam="cu:fizz", funny=True, sfx="pop")
say(BOBO, "Ha ha! Fizz, you're so silly!", act="laugh", cam="cu:bobo")
say(MOLLY, "Silly feels bubbly and giggly! Let's have a silly dance party!", act="open", cam="host", card="SILLY")
ask(MOLLY, "Wiggle your arms! Wobble your legs! Make the silliest face you can!", act="dance",
    also=everyone("playroom", "dance"), cam="group", card="WIGGLE", gap_after=2.0)
say(FIZZ, "Let's bounce the ball up to the shelf and knock the heart down! Catch, Poppy!", act="point", cam="group",
    game={"type": "throw", "from": FIZZ, "to": POPPY, "pic": "ball", "bounces": 1})
found(POPPY, "It fell down! A green happy heart! The fourth one!", pic="happyheart_green", fx="stars")
say(MOLLY, "Four! A green heart, from being silly together!", act="cheer", also=everyone("playroom", "cheer"),
    cam="group", card="4", sfx="success")
say(BOBO, "I'm bouncing! I'm a bouncy bear again! Boing!", act="jump", cam="cu:bobo", sfx="boing")
ask(MOLLY, "Bounce like Bobo! Boing, boing, boing!", act="jump", also=everyone("playroom", "jump"), cam="group",
    card="BOING", gap_after=1.6)

# 8 ---------------------------------------------------------------- stop 6: bakery (KIND, share a cupcake)
ep.arrive("bakery", "The bakery! Mmm, it smells yummy!", "The\nBakery!", act="walk")
ep.stuck(TOBI, "The purple heart is inside the oven window! We have to wait for the timer!", pic="happyheart_purple",
         act="point", at="back")
say(NIA, "Let's bake cupcakes while we wait! Mix, mix, stir!", act="spin", cam="group", pic="find5_cupcake")
ask(MOLLY, "Stir the bowl with us! Round and round and round!", act="spin", also=everyone("bakery", "spin"),
    cam="group", card="STIR", gap_after=1.8)
say(ROSIE, "Ding! The cupcakes are ready! Here's one for you, Tobi! Catch!", act="point", cam="group",
    game={"type": "throw", "from": ROSIE, "to": TOBI, "pic": "find5_cupcake", "bounces": 0})
say(BOBO, "Tobi didn't get a cupcake yesterday. I'll give him mine. Sharing is kind.", act="open", cam="cu:bobo",
    pic="find5_cupcake")
say(TOBI, "Thank you, Bobo! That makes me so happy!", act="cheer", cam="kids")
found(BOBO, "And the oven is open! A purple happy heart! The fifth one!", pic="happyheart_purple", fx="stars")
say(MOLLY, "Five! A purple heart, from being kind! The happy jar is full!", act="cheer",
    also=everyone("bakery", "cheer"), cam="group", card="5", sfx="success", fx="confetti")
say(BOBO, "Being kind made ME feel happy too! My tummy feels warm and sunny!", act="yay", cam="cu:bobo")
chant("bakery", "Kind song!", "Share a little, help a friend! Kindness goes round and round again!", act="dance",
      intro_by=NIA)

# 9 ---------------------------------------------------------------- home: the happy jar, I Found My Happy, goodbye
ep.arrive("home", "Back home, with a full happy jar!", "Happy\nHome!", act="walk")
say(ROSIE, "Five hearts! Red, orange, yellow, green and purple! The jar is glowing!", act="giggle", cam="kids",
    pic="find5_happyjar", fx="hearts")
ep.payoff(BOBO, "I found my happy! It wasn't lost. It was with my friends, all along!", act="yay",
          also=everyone("home", "yay"), sfx="success")
say(MOLLY, "Bobo! You had big feelings today, and you found ways to help them. Well done!", act="cheer",
    cam="host", card="HAPPY")
say(MOLLY, "Let's sing the happy song! Jump and twirl with Bobo!", act="clap", also=everyone("home", "clap"),
    cam="group", chapter="I found my happy song", gap_after=0.6)
song("home", "song_c_happy.mp3",
     "I found my happy, I found my happy, it was with my friends all along! I found my happy, I found my happy, now "
     "I'm singing my happy song! A hug for sad, a stamp for cross, a hand to hold when I feel lost. A giggle, a "
     "wiggle, a share with you, now my happy's shining through! I found my happy, I found my happy, it was with my "
     "friends all along!",
     98, word_cards={"happy": "HAPPY", "hug": "HUG", "friends": "FRIENDS", "giggle": "GIGGLE"})
say(MOLLY, "Let's sit and rest. Take a big breath in... and out.", act="open", cam="host", calm=True,
    chapter="Quiet time and goodbye", gap_after=1.6)
say(BOBO, "Sad: a big hug helps.", act="hands_up", cam="cu:bobo", calm=True, pic="happyheart_red")
say(DOT, "Cross: stamp your feet and count to five.", act="count", cam="cu:dot", calm=True, pic="happyheart_orange")
say(ROSIE, "Scared: hold a friend's hand.", act="giggle", cam="kids", calm=True, pic="happyheart_yellow")
say(FIZZ, "Silly: a wiggly dance party!", act="giggle", cam="cu:fizz", calm=True, pic="happyheart_green")
say(MOLLY, "And kind: share with a friend. It makes everybody happy.", act="open", cam="host", calm=True,
    pic="happyheart_purple")
ask(MOLLY, "Give yourself one more big hug. You are loved!", act="hands_up", cam="host", calm=True, card="HUG",
    gap_after=1.8)
say(DOT, "Next time... a freeze dance! Head, shoulders, knees and toes! Rawr!", act="stomp", cam="cu:dot",
    teaser=True)
ask(MOLLY, "Wave goodbye with us! Let's sing our goodbye song!", act="wave", also=everyone("home", "wave"),
    cam="group", gap_after=0.6)
say([MOLLY, BOBO, ROSIE, DOT, FIZZ], "Bye bye, bye bye, see you soon! Bye bye, bye bye, sleepy moon!", chant=True,
    act="wave", also=everyone("home", "wave"), cam="group", gap_after=0.6)
say([MOLLY, BOBO, ROSIE, DOT, FIZZ], "Bye bye, friends! See you next time!", act="wave",
    also=everyone("home", "wave"), cam="group", endcard="Bye bye!\nSee you next time!", sfx="success")

ep.write()
