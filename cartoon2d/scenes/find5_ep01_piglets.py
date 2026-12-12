"""Toddler title 1 - "Can You Find All 5 Little Piglets? | Farm Animals, Animal Sounds & Counting for Toddlers!"
(Kids Channel 3 format, about 15 min; the duckling episode's teaser promised this farm trip).

Writes find5_ep01_piglets.json (script) + find5_ep01_piglets_render.json next to this file (cartoon2d/ch3.py).
Places and animals: Flow art find5e1_*.png / piglet_*.png, mama_pig.png, find5_*.png (warm, vibrant look).
Songs: ACE-Step from acemusic.ai, toddler_find5/video01_piglets/songs/ (the model skips song A's first verse,
so Ms Lina speaks it just before the song).

The story: the farm gate was left open, and Mama Pig's five piglets (red, blue, yellow, green and purple bows) ran
off to play. Rosie wants to help most of all, but she does NOT like getting muddy. Every piglet is stuck for a reason,
and the play at that stop is how the friends get it back:
  hay      - the red piglet is buried in the hay; listen for the right animal sound, then slide down the hay slide
  coop     - the blue piglet is in the hen house and the hen won't move off the door; count her eggs, cluck to her
  pond     - the yellow piglet floats away on a lily pad; Mama Duck's ducklings push it back while we count them
  setback  - Dot stomps a happy dinosaur stomp; the yellow piglet gets scared and runs into the orchard
  orchard  - it hides behind the apple basket; tiptoe softly (Dot learns gentle feet), red / green / yellow apples
  garden   - the green piglet hides in the green cabbages; the farm animals come to sing the Farm Sounds song
  mud      - the purple piglet is stuck in the deepest mud; Rosie steps into the mud to save it
Then home to Mama Pig at sunset: the counting song, every rescue remembered, a calm recap, a teaser, goodbye.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ch3 import Episode, LINA, NIA, POPPY, TOBI, ROSIE, FIZZ, PIP, DOT  # noqa: E402

BG = "cartoon2d/art/bg/find5e1_{}.png"
SONGS = "toddler_find5/video01_piglets/songs/"
ep = Episode("find5_ep01_piglets", goal=("piglet", 5), music="sunny", hero=ROSIE, giver="mama_pig",
             learn=["piglet", "oink", "moo", "count", "colours", "gentle", "brave"])
ep.place("gate", BG.format("gate"), [LINA, NIA, TOBI, ROSIE, FIZZ])
ep.place("hay", BG.format("hay"), [LINA, TOBI, ROSIE, PIP], rides={TOBI: "slide"})
ep.place("coop", BG.format("coop"), [LINA, ROSIE, POPPY, FIZZ])
ep.place("pond", BG.format("pond"), [LINA, TOBI, ROSIE, NIA, DOT])
ep.place("orchard", BG.format("orchard"), [LINA, ROSIE, DOT], rides={ROSIE: "swing"})
ep.place("garden", BG.format("garden"), [LINA, TOBI, ROSIE, POPPY, PIP])
ep.place("mud", BG.format("mud"), [LINA, ROSIE, TOBI, FIZZ, DOT])
ep.place("home", BG.format("sunset"), [LINA, TOBI, ROSIE, FIZZ, DOT], music="calm")
say, ask, found = ep.say, ep.ask, ep.found
KIDS = [TOBI, ROSIE]


def everyone(place, act):
    return {w: act for w in ep.places[place]["who"][1:]}


def chant(place, intro, words, act="dance", who=None, intro_by=LINA, reps=1):
    who = who or ep.places[place]["who"]
    ask(intro_by, intro, act="clap", also=everyone(place, "clap"), cam="group", gap_after=0.4)
    for _ in range(reps):
        say(who, words, chant=True, act=act, also=everyone(place, act), cam="group")


def song(place, file, lyrics, bpm, act="dance", who=None, **k):
    """A real sung song (ACE-Step): everybody here sings and dances along, the bed steps out under it."""
    who = who or ep.places[place]["who"]
    say(who, lyrics, chant=True, song=SONGS + file, song_bpm=bpm, act=act, also=everyone(place, act), cam="group",
        your_turn=True, gap_after=0.8, **k)                 # singing along is the child's turn


# 1 ---------------------------------------------------------------- cold open: the problem, the hero, the goal (gate)
say(TOBI, "Oh no! The farm gate is wide open! And Mama Pig is crying!", act="hands_up", place="gate", cam="group",
    pic="mama_pig", sfx="whoosh", face="surprised", chapter="Mama Pig needs help")
say(ROSIE, "Her five little piglets ran away! Let's find all five and bring them home!", act="point",
    also={TOBI: "wobble"}, cam="kids", pic="piglet_red", goal=True)
say(LINA, "Five piglets with five colour bows. Red, blue, yellow, green and purple. Let's learn our colours too!",
    act="open", cam="host", card="1 2 3 4 5")
ep.want(ROSIE, "I want to help! I'll find every single piglet!", act="jump")
ep.want(ROSIE, "But... piglets love mud. And I do NOT like getting muddy. Yucky!", act="wobble", face="surprised")
say(LINA, "That's okay, Rosie. Being brave means trying, one little step at a time.", act="open", cam="host",
    card="BRAVE")
say([LINA, NIA, TOBI, ROSIE, FIZZ], "Farm adventure! Let's go!", act="yay", also=everyone("gate", "yay"),
    cam="group", title="Farm\nAdventure!", fx="confetti", sfx="success", gap_after=1.4)

# 2 ---------------------------------------------------------------- hello song + names + the piglet song
say(LINA, "Clap along with our hello song!", act="clap", also=everyone("gate", "clap"), cam="group", your_turn=True,
    chapter="Hello song", gap_after=0.4)
for _ in range(1):
    say([LINA, NIA, TOBI, ROSIE, FIZZ], "Hello, hello, come and play! It's a farm adventure day!", chant=True,
        act="dance", also=everyone("gate", "dance"), cam="group")
say(LINA, "Hi friends! I'm Ms Lina!", act="wave", cam="host", gap_after=0.4)
say(TOBI, "I'm Tobi! I love tractors!", act="jump", cam="kids")
say(ROSIE, "I'm Rosie! I love pink things. Like piglets!", act="giggle", cam="kids")
say(FIZZ, "And I'm Fizz the fox! I can say every animal sound! Moo! Oops, that's a cow!", act="cheer", cam="cu:fizz",
    sfx="boing")
ask(LINA, "Piglets say oink oink. Can you say oink oink?", act="open", cam="host", pic="piglet_red", gap_after=1.6)
song("gate", "song_a_where.mp3",
     "Oink oink! Where are the piglets? Where, oh where? Under the hay or over there? Look up high and look down low. "
     "Oink oink, oink oink, here we go! Little pink noses, curly tails, hiding by the buckets and the pails. "
     "Point with your finger, shout it out! Find a piglet, wiggle about! Where are the piglets? Where, oh where? "
     "Under the hay or over there? Look up high and look down low. Oink oink, oink oink, here we go! Here we go!",
     104, word_cards={"oink": "OINK!", "high": "HIGH", "low": "LOW"})
say(TOBI, "Shh! Listen! Oink... oink... It's coming from the hay!", act="point", cam="kids", sfx="pop")

# 3 ---------------------------------------------------------------- stop 1: hay yard (buried in hay, the right sound)
ep.arrive("hay", "The hay yard! Big round hay bales!", "Hay\nYard!")
ep.stuck(TOBI, "I see a little pink ear in the hay! A piglet is buried! Only its ears are peeking out!",
         pic="piglet_red", act="point", peek=0.5, mound=(232, 190, 90))
say(LINA, "First we listen, to be sure it's a piglet. Lots of animals live on a farm. Listen! Moo!", act="think", cam="host", pic="find5_cow", card="MOO")
ask(LINA, "Who says moo? Is it a cow, or a piglet?", act="think", cam="host", pic="find5_cow", gap_after=2.0)
say(KIDS, "A cow!", act="yay", cam="kids", sfx="ding_5")
say(TOBI, "And this one... oink! Oink!", act="point", cam="kids", card="OINK")
say(ROSIE, "That's a piglet! It IS in the hay!", act="jump", cam="kids", sfx="pop")
say(LINA, "The hay slide goes right down next to it. Tobi, do you want to slide?", act="point", cam="host")
say(TOBI, "Yes! Wheee! Down the hay slide!", act="cheer", game={"type": "slide", "who": TOBI}, cam="group",
    gap_after=0.8)
ask(LINA, "Now dig with Tobi! Dig, dig, dig in the hay!", act="squat", also=everyone("hay", "squat"), cam="group",
    gap_after=1.4)
found(TOBI, "A little piglet with a RED bow! Hello, little piggy!", pic="piglet_red", fx="stars")
say(LINA, "We listened first, and we found it! That's one piglet!", act="cheer", also=everyone("hay", "cheer"),
    cam="group", card="1", sfx="success")
ask(LINA, "Colours time! What colour is its bow? Red! Can you say red?", act="point", cam="host", card="RED", gap_after=1.6)
ep.waiting("Mama Pig is waiting by the barn. One found, four to go, Mama Pig!", act="wave")
say(ROSIE, "Listen! Cluck cluck... and a little oink! It's the hen house!", act="point", cam="kids", sfx="pop")

# 4 ---------------------------------------------------------------- stop 2: hen house (count the eggs, cluck nicely)
ep.arrive("coop", "The chicken coop! The yellow hen house!", "Hen\nHouse!")
ep.stuck(POPPY, "The blue piglet is in the hen house! But Mrs Hen is sitting on the door, and she won't move!",
         pic="piglet_blue", act="point", at="back")
say(LINA, "Mrs Hen is keeping her eggs warm. Let's ask her very nicely.", act="open", cam="host", pic="find5_hen")
ask(LINA, "Hens say cluck cluck. Can you say cluck cluck?", act="open", cam="host", pic="find5_hen", card="CLUCK",
    gap_after=1.8)
say(FIZZ, "Let's count her eggs, so she knows they're safe!", act="point", cam="cu:fizz")
ask(LINA, "Count the eggs with me! One, two, three, four, five!", act="count", cam="host", card="1 2 3 4 5",
    gap_after=1.6)
say(ROSIE, "Five eggs! All safe, Mrs Hen!", act="count", cam="kids", card="5")
say(POPPY, "Let's give Mrs Hen some corn, for a treat. Catch, Fizz!", act="point", cam="group",
    game={"type": "throw", "from": POPPY, "to": FIZZ, "pic": "ball", "bounces": 1})
say(FIZZ, "Got it! Here you go, Mrs Hen! Yummy corn!", act="catch", cam="group", sfx="pop")
chant("coop", "Hen song! Flap your wings!", "Cluck, cluck, little hen! Hop off the door and say amen... I mean, cluck!",
      act="dance", intro_by=POPPY)
say(LINA, "Look! Mrs Hen is hopping down to eat the corn. The door is open!", act="point", cam="host", sfx="sparkle")
ask(LINA, "Can you call the piglet? Oink, oink, come out!", act="open", cam="host", your_turn=True, gap_after=1.6)
found(ROSIE, "A piglet with a BLUE bow! It was having a nap in the straw!", pic="piglet_blue", fx="hearts")
say(LINA, "We were kind to Mrs Hen, and she helped us. Two piglets!", act="cheer", also=everyone("coop", "cheer"),
    cam="group", card="2", sfx="success")
ask(LINA, "More colours! Red and blue. Can you say blue?", act="point", cam="host", card="BLUE", gap_after=1.4)
ep.waiting("Mama Pig, we found two! Three more to go!", act="wave")
say(NIA, "Quick! I can see something yellow floating on the duck pond!", act="point", cam="group")

# 5 ---------------------------------------------------------------- stop 3: duck pond (a lily pad drifts away)
ep.arrive("pond", "The duck pond! Splish, splash!", "Duck\nPond!", fx="bubbles")
ep.stuck(NIA, "The yellow piglet is on a lily pad, and it's floating away! Piglets can't swim very well!",
         pic="piglet_yellow", act="point", at="back")
ep.tries(ROSIE, "I'll go to the edge of the pond. It's a little bit muddy... but just a little. I can do it!",
         act="jump")
say(LINA, "Mama Duck has ducklings. Ducklings are good at pushing things in the water!", act="point", cam="host",
    pic="find5_duck")
ask(LINA, "Ducks say quack quack! Can you say quack quack, to call the ducklings?", act="open", cam="host",
    pic="find5_duck", card="QUACK", gap_after=1.8)
say(TOBI, "Here they come! Five little ducklings!", act="point", cam="kids", card="5")
say(NIA, "I'll throw them the ball to push! Catch, Tobi, then into the water!", act="point", cam="group",
    game={"type": "throw", "from": NIA, "to": TOBI, "pic": "ball", "bounces": 1})
ask(LINA, "Five ducklings! Push, ducklings, push! Paddle with your hands!", act="dance", also=everyone("pond", "dance"),
    cam="group", gap_after=1.6)
found(NIA, "The lily pad is at the edge! I've got the YELLOW piglet!", pic="piglet_yellow", fx="stars")
say(LINA, "Three piglets! Red, blue and yellow!", act="cheer", also=everyone("pond", "cheer"), cam="group",
    card="3", sfx="success")
say(DOT, "Three piglets! I'm SO happy! Big happy dinosaur stomp! STOMP STOMP STOMP!", act="stomp", cam="cu:dot",
    sfx="boing")
ep.setback(ROSIE, "Oh no! The big stomp scared the yellow piglet! It jumped down and ran away!", lost=True,
           pic="piglet_yellow", act="hands_up", face="surprised")
ep.setback(TOBI, "It's running into the apple trees!", act="point")
say(DOT, "Oh no... that was my fault. My feet were too big and loud.", act="wobble", cam="cu:dot")
say(LINA, "It's okay, Dot. Everybody makes mistakes. We can fix it together.", act="open", cam="host")
ask(LINA, "Can you show Dot gentle feet? Tiptoe, tiptoe, very quietly.", act="march", cam="host", card="TIPTOE",
    gap_after=1.8)

# 6 ---------------------------------------------------------------- stop 4: orchard (gentle feet, apple colours)
ep.arrive("orchard", "The apple orchard! So many apple trees!", "Apple\nOrchard!", act="march")
ep.stuck(DOT, "There! Behind the apple basket! The yellow piglet is shaking. It's still scared!",
         pic="piglet_yellow", act="point", at=("swing", ROSIE))
say(ROSIE, "I'll swing very slowly, and sing softly, so it feels safe.", act="giggle",
    game={"type": "swing", "who": ROSIE, "lines": 10}, cam="group")
say(LINA, "While Rosie swings, let's look at the apples. This apple is red!", act="point", cam="host", pic="apple",
    card="RED")
ask(LINA, "Can you see a green apple? Point to the green one!", act="think", cam="host", card="GREEN", gap_after=1.8)
say(ROSIE, "Green, like Pip! And there's a yellow apple, like the piglet's bow!", act="point", cam="kids",
    card="YELLOW", sfx="pop")
ask(LINA, "Swing high! Swing low! Reach up high, then crouch down low!", act="hands_up", also={DOT: "hands_up"},
    cam="group", card="HIGH LOW", gap_after=1.8)
say(DOT, "I'll go with gentle feet. Tiptoe... tiptoe... tiptoe...", act="march", cam="cu:dot")
ask(LINA, "Tiptoe with Dot! Shhh, quiet, quiet.", act="march", also=everyone("orchard", "march"), cam="group",
    your_turn=True, gap_after=1.8)
chant("orchard", "Whisper with us!", "Tiptoe, tiptoe, soft and slow. Little piggy, here we go.", act="sway",
      intro_by=DOT)
found(DOT, "It came to me! It's snuggling my tail! I'm sorry I was loud, little piggy.", pic="piglet_yellow",
      fx="hearts")
say(LINA, "Dot used gentle feet and fixed it! Three piglets again!", act="cheer",
    also=everyone("orchard", "cheer"), cam="group", card="3", sfx="success")
say(DOT, "Gentle feet for piglets. Big stomps... for dancing!", act="giggle", cam="cu:dot", funny=True)
ep.waiting("Mama Pig, we have three! Two more piglets, then we're coming home.", act="wave")
say(POPPY, "I hear lots of animals in the garden! Moo, baa, neigh... and a little oink!", act="point", cam="group",
    sfx="pop")

# 7 ---------------------------------------------------------------- stop 5: vegetable garden (green in green + Farm Sounds song)
ep.arrive("garden", "The vegetable garden! Carrots, pumpkins and cabbages!", "Veggie\nGarden!")
ep.stuck(POPPY, "The green piglet is hiding in the cabbages! But the cabbages are green, and its bow is green too! "
         "It's so hard to see!", pic="piglet_green", act="think", peek=0.55, mound=(70, 150, 50))
say(LINA, "All the farm animals came to help us look! Here is the cow.", act="point", cam="host", pic="find5_cow")
ask(TOBI, "And the horse! Can you say neigh?", act="point", cam="kids", pic="find5_horse", card="NEIGH", gap_after=1.6)
say(LINA, "Let's sing the Farm Sounds song, and make every animal sound. Maybe the piglet will oink back!",
    act="clap", also=everyone("garden", "clap"), cam="group", chapter="Farm Sounds song", your_turn=True,
    gap_after=0.6)
song("garden", "song_b_farm_sounds.mp3",
     "Who is that behind the barn? Who is singing on the farm? The cow says moo, moo, moo. The duck says quack, quack, "
     "quack. The sheep says baa, baa, baa. And the piglet says oink, oink, oink! Who is that beside the gate? "
     "Who is waiting, who can't wait? The horse says neigh, neigh, neigh. The hen says cluck, cluck, cluck. "
     "The dog says woof, woof, woof. And the piglet says oink, oink, oink! Can you say it? Say it loud! "
     "Moo! Quack! Baa! Oink! Oink, oink, oink!", 110,
     word_cards={"moo": "MOO", "quack": "QUACK", "baa": "BAA", "neigh": "NEIGH", "cluck": "CLUCK", "woof": "WOOF",
                 "oink": "OINK!"})
say(ROSIE, "Listen! The cabbages are oinking!", act="point", cam="kids", sfx="pop")
say(TOBI, "Let's ride the little farm train down the rows to get there! Choo choo!", act="cheer", cam="group",
    game={"type": "train", "who": [TOBI, POPPY, PIP], "lines": 6, "off": True})
ask(LINA, "Can you find the green bow in the green cabbages? Where is it?", act="think", cam="host", card="GREEN",
    gap_after=2.0)
found(POPPY, "There! The GREEN piglet! It was eating a carrot!", pic="piglet_green", fx="stars")
say(LINA, "Four piglets! Just one more!", act="cheer", also=everyone("garden", "cheer"), cam="group", card="4",
    sfx="success")
say(ROSIE, "Oink... oink... It's coming from the big muddy pig pen. Oh no.", act="think", cam="kids")

# 8 ---------------------------------------------------------------- stop 6: the mud pen (Rosie's fear)
ep.arrive("mud", "The pig pen. And the biggest mud puddle on the farm.", "The Mud\nPuddle!", act="walk")
ep.stuck(TOBI, "There it is! The purple piglet is stuck in the deep, deep mud! It can't get out by itself!",
         pic="piglet_purple", act="point", peek=0.5, mound=(120, 70, 30))
ep.waiting("Mama Pig is waiting. This is the very last one!", who=TOBI, cam="kids")
say(ROSIE, "It's scared. And I'm scared of the mud. It's so squishy.", act="wobble", cam="kids")
ask(LINA, "Squish your hands like mud! Squishy, squishy!", act="squat", also=everyone("mud", "squat"), cam="group",
    card="SQUISH", gap_after=1.6)
say(LINA, "Remember the pond, Rosie? You tried a little bit of mud, and you were okay. One little step at a time.",
    act="open", cam="host", card="BRAVE")
say(FIZZ, "I'll throw you the rope, Rosie! Catch!", act="point", cam="group",
    game={"type": "throw", "from": FIZZ, "to": ROSIE, "pic": "ball"})
say(ROSIE, "Got it! Okay. I'll try. Will you count my steps with me?", act="catch", cam="kids")
ask(LINA, "Count Rosie's steps! One, two, three, four, five!", act="march", also={ROSIE: "march"}, cam="host", card="5", gap_after=1.6)
say(ROSIE, "Squelch! Squelch! I'm in the mud! I've got you, little piglet. Hold on!", act="squat", cam="group",
    sfx="boing")
found(ROSIE, "The PURPLE piglet! The last piglet is safe!", pic="piglet_purple", fx="stars")
ep.payoff(ROSIE, "Splat! I'm all muddy... and I don't mind! I did it!", act="yay", also=everyone("mud", "yay"),
          sfx="success")
say(LINA, "Rosie! You were scared, and you did it anyway. That's brave!", act="cheer", cam="host", card="BRAVE")
chant("mud", "Brave song! Clap for Rosie!", "Squish and squelch and splat, hooray! Rosie was brave in the mud today!",
      act="dance")
say(LINA, "Five piglets! We found them all! Let's take them home to Mama Pig!", act="cheer",
    also=everyone("mud", "cheer"), cam="group", card="5", fx="confetti")

# 9 ---------------------------------------------------------------- home: the counting song, every rescue remembered, goodbye
ep.arrive("home", "Here's the barn at sunset. Mama Pig, look!", "Home Again!", act="walk")
say(ROSIE, "Mama Pig says oink oink! Thank you, friends!", act="giggle", cam="kids", pic="mama_pig", fx="hearts")
say(LINA, "Let's count the piglets home with our counting song! Hold up your fingers!", act="count",
    also=everyone("home", "count"), cam="group", chapter="Counting song", your_turn=True, gap_after=0.6)
song("home", "song_c_count.mp3",
     "We found the piglets, every one. Now let's count them, this is fun! One little piglet, two little piglets, "
     "three little piglets, oink! Four little piglets, five little piglets, five little piglets, oink! "
     "Hold up your fingers, one to five. Clap your hands and do a jive! One, two, three, four, five, five little "
     "piglets, oink! One, two, three, four, five, thank you for helping, oink, oink! Bye bye!", 100,
     word_cards={"one": "1", "two": "2", "three": "3", "four": "4", "five": "5"})
say(LINA, "Let's sit and rest. Take a big breath in... and out.", act="open", cam="host", calm=True,
    chapter="Quiet time and goodbye", gap_after=1.6)
say(TOBI, "Red piglet, in the hay.", act="count", cam="kids", calm=True,
    pic="piglet_red")
say(ROSIE, "Blue piglet, in the hen house.", act="sway", cam="kids", calm=True,
    pic="piglet_blue")
say(DOT, "Yellow piglet, on the pond. I learned gentle feet.", act="march", cam="cu:dot", calm=True,
    pic="piglet_yellow")
say(LINA, "Green piglet, in the green cabbages. Same colours!", act="open",
    cam="host", calm=True, pic="piglet_green")
say(ROSIE, "Purple piglet, in the mud. I was scared, but I tried. I'm brave!", act="hands_up",
    cam="kids", calm=True, card="BRAVE", pic="piglet_purple")
ask(LINA, "Say it with Rosie, nice and proud. I am brave!", act="open", cam="host", calm=True, card="BRAVE",
    gap_after=1.8)
say(DOT, "Next time... MY baby dinosaurs are lost! Five baby dinos! Rawr!", act="stomp", cam="cu:dot", teaser=True)
ask(LINA, "Wave goodbye with us! Let's sing our goodbye song!", act="wave", also=everyone("home", "wave"), cam="group",
    gap_after=0.6)
say([LINA, TOBI, ROSIE, FIZZ, DOT], "Bye bye, bye bye, see you soon! Bye bye, bye bye, oink oink oo!", chant=True,
    act="wave", also=everyone("home", "wave"), cam="group", gap_after=0.6)
say([LINA, TOBI, ROSIE, FIZZ, DOT], "Bye bye, friends! See you next time!", act="wave", also=everyone("home", "wave"),
    cam="group", endcard="Bye bye!\nSee you next time!", sfx="success")

ep.write()
