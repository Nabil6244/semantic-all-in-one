"""Toddler title 5 - "Find 5 Rainbow Fruits & Veggies" (Kids Channel 3 format, about 15 min, host Ms Molly).

Writes find5_ep05_fruits.json (script) + find5_ep05_fruits_render.json next to this file (cartoon2d/ch3.py).
Places: new Flow art find5e5_*.png. Stickers: rainbowfood_{red,orange,yellow,green,purple}.png (rainbowfood.png = red),
find5_{basket,fruitsalad,squirrel,spoon,juice}.png. Songs: ACE-Step v1.5 XL (acemusic.ai), toddler_find5/video05_fruits/songs/.

The story: Ms Molly's rainbow basket is empty, and the friends want a rainbow fruit salad for a picnic. They need one
food of every colour: red, orange, yellow, green and purple. Fizz loves sweet fruit but is scared of green food:
broccoli looks like tiny scary trees.
  market      - a red strawberry on top of a wobbly crate tower; the Eat a Rainbow song
  veggie patch- an orange carrot stuck in the ground: pull together; the Crunch Munch song
  setback     - a cheeky squirrel grabs the strawberry out of the basket and runs off
  strawberries- the squirrel swaps it back for a nut; red again
  banana grove- a yellow banana up high; the fruit train
  greenhouse  - green broccoli: Fizz tries a sniff, then a lick (tries)
  vineyard    - purple grapes; count them
Then the picnic: the rainbow fruit salad, Fizz tries a little bite of broccoli (Try a Little Bite song), calm recap,
teaser, goodbye.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ch3 import Episode, MOLLY, NIA, POPPY, TOBI, ROSIE, FIZZ, PIP, DOT  # noqa: E402

BG = "cartoon2d/art/bg/{}.png"
SONGS = "toddler_find5/video05_fruits/songs/"
ep = Episode("find5_ep05_fruits", goal=("rainbowfood", 5), music="sunny", hero=FIZZ, giver="find5_basket", host=MOLLY,
             learn=["red", "orange", "yellow", "green", "purple", "rainbow", "try"])
ep.place("kitchen", BG.format("find5e5_kitchen"), [MOLLY, FIZZ, ROSIE, DOT, PIP])
ep.place("market", BG.format("find5e5_market"), [MOLLY, FIZZ, NIA, POPPY, TOBI])
ep.place("vegpatch", BG.format("find5e5_vegpatch"), [MOLLY, FIZZ, DOT, ROSIE, PIP])
ep.place("berries", BG.format("find5e5_berries"), [MOLLY, FIZZ, NIA, TOBI])
ep.place("bananas", BG.format("find5e5_bananas"), [MOLLY, FIZZ, POPPY, DOT, PIP])
ep.place("greenhouse", BG.format("find5e5_greenhouse"), [MOLLY, FIZZ, ROSIE, NIA])
ep.place("vineyard", BG.format("find5e5_vineyard"), [MOLLY, FIZZ, TOBI, DOT, POPPY])
ep.place("home", BG.format("find5e5_picnic"), [MOLLY, FIZZ, ROSIE, DOT, NIA], music="calm")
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


# 1 ---------------------------------------------------------------- cold open: the goal, the hero, the fear (kitchen)
say(FIZZ, "Picnic day! Picnic day! I'm so hungry!", act="jump", place="kitchen", cam="cu:fizz", sfx="whoosh",
    pic="find5_basket", chapter="Picnic day")
say(MOLLY, "Our rainbow basket is empty! Let's find five rainbow foods for a rainbow fruit salad!",
    act="open", cam="host", pic="find5_basket", goal=True)
say(ROSIE, "One food for every colour! Red, orange, yellow, green and purple!", act="point", cam="kids",
    card="1 2 3 4 5")
ep.want(FIZZ, "I want the biggest rainbow salad ever! With sweet strawberries and bananas!", act="cheer")
ep.want(FIZZ, "But not green food. Broccoli looks like scary little trees! I'm not eating trees!", act="wobble",
        face="surprised")
say(MOLLY, "New foods can feel a bit scary, Fizz. We can try them one little step at a time.", act="open",
    cam="host", card="TRY")
say([MOLLY, FIZZ, ROSIE, DOT, PIP], "Rainbow picnic! Let's go!", act="yay", also=everyone("kitchen", "yay"),
    cam="group", title="Rainbow\nPicnic!", fx="confetti", sfx="success", gap_after=1.4)

# 2 ---------------------------------------------------------------- hello song + names
say(MOLLY, "Clap along with our hello song!", act="clap", also=everyone("kitchen", "clap"), cam="group",
    your_turn=True, chapter="Hello song", gap_after=0.4)
say([MOLLY, FIZZ, ROSIE, DOT, PIP], "Hello, hello, how do you do? Red and yellow, green and blue!", chant=True,
    act="dance", also=everyone("kitchen", "dance"), cam="group")
say(MOLLY, "Hi friends! I'm Ms Molly!", act="wave", cam="host", gap_after=0.4)
say(FIZZ, "I'm Fizz! I love sweet things! Yum yum!", act="jump", cam="cu:fizz")
say(ROSIE, "I'm Rosie! My favourite colour is red!", act="giggle", cam="kids")
say(DOT, "I'm Dot! Dinosaurs eat lots of leaves! Munch munch!", act="stomp", cam="cu:dot", sfx="boing")
say(PIP, "And I'm Pip! I eat flies! Just kidding. Ribbit!", act="frog", cam="cu:pip", funny=True)
ask(MOLLY, "What's your favourite food? Rub your tummy and say: yum yum yum!", act="open", cam="host",
    card="YUM", gap_after=1.6)
say(PIP, "Ooh! Let me carry the basket! Whoa! It's on my head! I'm a basket frog!", act="wobble", cam="cu:pip",
    funny=True, sfx="boing", pic="find5_basket")
say(ROSIE, "Silly Pip! Baskets go in your hands!", act="laugh", cam="kids")
say(MOLLY, "To the market! They have every colour there!", act="point", cam="host")

# 3 ---------------------------------------------------------------- stop 1: market (red strawberry, Eat a Rainbow song)
ep.arrive("market", "The market! Look at all the colours!", "The\nMarket!")
ep.stuck(NIA, "There's a red strawberry! But it's on top of that wobbly tower of crates!", pic="rainbowfood_red",
         act="point", at="back")
say(TOBI, "If we pull one crate, they'll all fall down! Crash!", act="wobble", cam="kids")
ask(MOLLY, "What colour is a strawberry? Red! Can you point to something red near you?", act="point", cam="host",
    pic="rainbowfood_red", card="RED", gap_after=1.8)
say(MOLLY, "Let's sing our rainbow song while Poppy climbs up, very carefully!", act="clap",
    also=everyone("market", "clap"), cam="group", chapter="Eat a rainbow song", gap_after=0.6)
song("market", "song_a_rainbow.mp3",
     "Red and orange, yellow and green, purple too, the best I've seen! Eat a rainbow, every day, yummy colours, hip "
     "hooray! Red strawberry, sweet and bright, orange carrot, crunchy bite, yellow banana, green peas, yum, purple "
     "grapes in my tum! Red and orange, yellow and green, purple too, the best I've seen! Eat a rainbow, every day, "
     "yummy colours, hip hooray!",
     104, word_cards={"red": "RED", "orange": "ORANGE", "yellow": "YELLOW", "green": "GREEN", "purple": "PURPLE"})
say(POPPY, "Step, step, stretch! Got it! Catch, Fizz!", act="point", cam="group",
    game={"type": "throw", "from": POPPY, "to": FIZZ, "pic": "rainbowfood_red", "bounces": 1})
found(FIZZ, "A red strawberry! The first rainbow food!", pic="rainbowfood_red", fx="stars")
say(MOLLY, "One! Red! Into the rainbow basket it goes!", act="cheer", also=everyone("market", "cheer"),
    cam="group", card="1", sfx="success")
ep.waiting("One food in the rainbow basket! Four to go!", act="point")
say(FIZZ, "Mmm, can I eat it now? Just a tiny bite?", act="giggle", cam="cu:fizz", funny=True)
say(NIA, "No, Fizz! It's for the picnic! Now we need something orange!", act="laugh", cam="group")

# 4 ---------------------------------------------------------------- stop 2: veggie patch (orange carrot, Crunch Munch)
ep.arrive("vegpatch", "The veggie patch! Vegetables grow here!", "Veggie\nPatch!")
ep.stuck(DOT, "I see orange! A carrot! But it's stuck deep in the ground!", pic="rainbowfood_orange", act="point",
         peek=0.5, mound=(150, 95, 50))
ep.tries(FIZZ, "Carrots are orange, not green. I can be brave with orange! I'll pull it!", act="squat")
say(FIZZ, "Pull, pull! Oof! It won't come out!", act="wobble", cam="cu:fizz", sfx="boing")
say(MOLLY, "Let's all pull together. Hold on to each other! Line up like a train!", act="open", cam="group",
    card="TOGETHER", game={"type": "train", "who": [FIZZ, DOT, ROSIE], "lines": 4})
ask(MOLLY, "Pull with us! Pull, pull, pull! One, two, three, POP!", act="hands_up",
    also=everyone("vegpatch", "hands_up"), cam="group", card="PULL", gap_after=1.8, sfx="pop")
found(DOT, "Pop! An orange carrot! The second rainbow food!", pic="rainbowfood_orange", fx="stars")
say(MOLLY, "Two! Orange! A crunchy carrot!", act="cheer", also=everyone("vegpatch", "cheer"), cam="group",
    card="2", sfx="success")
say(ROSIE, "Carrots go crunch! Let's sing the crunchy song!", act="clap", also=everyone("vegpatch", "clap"),
    cam="group", chapter="Crunch munch song", gap_after=0.6)
song("vegpatch", "song_b_crunch.mp3",
     "Crunch, munch, crunch, munch, yummy, yummy, lunch, lunch! Crunchy carrot, crunch, crunch, crunch! Squishy banana, "
     "munch, munch, munch! Juicy orange, slurp, slurp, slurp! Little peas go pop, pop, pop! Crunch, munch, crunch, "
     "munch, yummy, yummy, lunch, lunch!",
     108, word_cards={"crunch": "CRUNCH", "munch": "MUNCH", "slurp": "SLURP", "pop": "POP!"})
say(PIP, "Crunch, munch! I'm a crunchy frog! Ribbit!", act="frog", cam="cu:pip", funny=True)
say(DOT, "Uh oh. Who is that, in the bushes?", act="point", cam="cu:dot")
ep.setback(FIZZ, "A cheeky squirrel! It grabbed the strawberry out of the basket and ran away!", lost=True,
           pic="rainbowfood_red", act="hands_up", face="surprised")
ep.setback(ROSIE, "It ran to the strawberry field!", act="point")
say(MOLLY, "Oh dear. Only one food in the basket now. Let's go and ask the squirrel nicely.", act="open",
    cam="host", pic="find5_squirrel")
ask(MOLLY, "How do we ask nicely? Say it with me: please!", act="open", cam="host", card="PLEASE", gap_after=1.8)

# 5 ---------------------------------------------------------------- stop 3: strawberry field (get the red back)
ep.arrive("berries", "The strawberry field! Red berries everywhere!", "Straw-\nberries!")
ep.stuck(NIA, "There's the squirrel, up on the wheelbarrow, with our strawberry!", pic="rainbowfood_red",
         act="point", at="back")
ep.waiting("Our rainbow basket needs that red strawberry back!", act="point")
say(TOBI, "Please, little squirrel, may we have our strawberry back?", act="open", cam="kids", pic="find5_squirrel")
say(FIZZ, "Maybe the squirrel is hungry too. What do squirrels like?", act="think", cam="cu:fizz")
ask(MOLLY, "What do squirrels eat? Nuts and fruit! Can you pretend to nibble like a squirrel? Nibble, nibble!",
    act="open", cam="host", pic="find5_squirrel", card="NIBBLE", gap_after=1.8)
say(NIA, "Let's swap! A juicy apple for the squirrel! Pass it to Tobi!", act="point", cam="group",
    game={"type": "throw", "from": NIA, "to": TOBI, "pic": "apple", "bounces": 1})
say(TOBI, "The squirrel took the apple, and dropped the strawberry! Thank you, squirrel!", act="cheer", cam="kids")
found(TOBI, "The red strawberry is back! Red again!", pic="rainbowfood_red", fx="stars")
say(MOLLY, "Two again! Red and orange in the basket! Sharing made everyone happy.", act="cheer",
    also=everyone("berries", "cheer"), cam="group", card="2", sfx="success")
chant("berries", "Sharing song!", "Share a little, share a lot! Sharing is the best we've got!", act="dance",
      intro_by=TOBI)

# 6 ---------------------------------------------------------------- stop 4: banana grove (yellow, the fruit train)
ep.arrive("bananas", "The banana grove! Big green leaves!", "Banana\nGrove!")
ep.stuck(POPPY, "Yellow bananas! But they're way up at the top of the tree!", pic="rainbowfood_yellow", act="point",
         at="back")
say(PIP, "I'll hop up! Boing! Boing! Oh, I'm too little.", act="frog", cam="cu:pip", sfx="boing", funny=True)
say(DOT, "I'm the tallest! Let's take the fruit train around the tree to find the low branch!", act="cheer",
    cam="group", game={"type": "train", "who": [FIZZ, POPPY, DOT], "lines": 6, "off": True})
ask(MOLLY, "Choo choo! Pump your arms like a train! Choo choo!", act="march", also=everyone("bananas", "march"),
    cam="group", card="CHOO CHOO", gap_after=1.8)
say(DOT, "Here's a low branch! Stretch, stretch!", act="hands_up", cam="cu:dot")
found(DOT, "A bunch of yellow bananas! The third rainbow food!", pic="rainbowfood_yellow", fx="stars")
say(MOLLY, "Three! Yellow! Like the sunshine!", act="cheer", also=everyone("bananas", "cheer"), cam="group",
    card="3", sfx="success")
say(FIZZ, "Bananas! My favourite! Hello? Is anyone there? Oh, wait. It's a banana, not a phone!", act="catch",
    cam="cu:fizz", funny=True, sfx="pop")
ask(MOLLY, "Can you peel a pretend banana? Peel, peel, peel, and munch!", act="open", cam="host",
    pic="rainbowfood_yellow", card="PEEL", gap_after=1.8)
ep.waiting("Three foods in the basket! Red, orange, yellow!", act="point")
say(POPPY, "Next is green. Uh oh, Fizz.", act="point", cam="group")

# 7 ---------------------------------------------------------------- stop 5: greenhouse (green broccoli, Fizz tries)
ep.arrive("greenhouse", "The greenhouse! Warm and full of green plants!", "Green-\nhouse!")
ep.stuck(ROSIE, "Green broccoli! But it's in the tallest pot, up on the shelf!", pic="rainbowfood_green",
         act="point", at="back")
say(FIZZ, "Broccoli! The scary little trees! I don't want it!", act="wobble", cam="cu:fizz", face="surprised")
say(MOLLY, "You don't have to eat it, Fizz. Can you just look at it? Is it really scary?", act="open", cam="host",
    pic="rainbowfood_green")
ep.tries(FIZZ, "Okay. I'll just smell it. Sniff, sniff. Hmm. It smells like a garden.", act="think")
ask(MOLLY, "Can you sniff like Fizz? Sniff, sniff, sniff!", act="open", cam="host", card="SNIFF", gap_after=1.6)
ep.tries(FIZZ, "Now I'll touch it. It's bumpy, like a little tree. A cute little tree!", act="giggle")
say(NIA, "Broccoli makes you strong! Dinosaurs love trees!", act="cheer", cam="group")
say(ROSIE, "I'll reach the shelf with the watering can! Got it! Catch, Fizz, gently!", act="point", cam="group",
    game={"type": "throw", "from": ROSIE, "to": FIZZ, "pic": "rainbowfood_green", "bounces": 0})
ask(MOLLY, "Help Rosie! Stretch up tall, tall, tall!", act="hands_up", also=everyone("greenhouse", "hands_up"),
    cam="group", card="TALL", gap_after=1.6)
found(FIZZ, "I've got it! Green broccoli! The fourth rainbow food!", pic="rainbowfood_green", fx="stars")
say(MOLLY, "Four! Green! Fizz, you held the broccoli! That's very brave!", act="cheer",
    also=everyone("greenhouse", "cheer"), cam="group", card="4", sfx="success")
chant("greenhouse", "Green song!", "Green, green, broccoli trees! Strong and healthy, yes please!", act="dance",
      intro_by=NIA)

# 8 ---------------------------------------------------------------- stop 6: vineyard (purple grapes, counting)
ep.arrive("vineyard", "The vineyard! Lots and lots of grapes!", "Grape\nVines!")
ep.stuck(TOBI, "Purple grapes! But they're hanging behind the big wooden cart!", pic="rainbowfood_purple",
         act="point", at="back")
ep.waiting("The last colour for the rainbow basket! Purple!", who=FIZZ, cam="cu:fizz")
say(POPPY, "Let's push the cart together! Push train, go!", act="point", cam="group",
    game={"type": "train", "who": [POPPY, DOT, TOBI], "lines": 4})
ask(MOLLY, "Push with your hands! Push, push, push!", act="hands_up", also=everyone("vineyard", "hands_up"),
    cam="group", card="PUSH", gap_after=1.6)
found(TOBI, "Purple grapes! The fifth rainbow food!", pic="rainbowfood_purple", fx="stars")
say(MOLLY, "Five! Purple! Let's count the grapes. One, two, three, four, five!", act="count",
    also=everyone("vineyard", "count"), cam="group", card="5", sfx="success")
ask(MOLLY, "Count with your fingers! One, two, three, four, five!", act="count", cam="host", card="1 2 3 4 5",
    gap_after=1.6)
say(DOT, "Grapes are like little purple balls! Bounce, bounce!", act="bounce", cam="cu:dot", funny=True)
say(TOBI, "Our rainbow basket is full! To the picnic!", act="run", cam="kids", pic="find5_basket")

# 9 ---------------------------------------------------------------- picnic: fruit salad, Fizz's bite, goodbye
ep.arrive("home", "The picnic blanket! Time for our rainbow fruit salad!", "Picnic\nTime!", act="walk")
say(ROSIE, "Red, orange, yellow, green and purple! All mixed up!", act="giggle", cam="kids",
    pic="find5_fruitsalad", fx="hearts")
ask(MOLLY, "Stir the salad with me! Round and round with a big spoon!", act="spin", cam="host", pic="find5_spoon",
    card="STIR", gap_after=1.6)
say(FIZZ, "Mmm, strawberry! Banana! Grapes! Yum!", act="yay", cam="cu:fizz")
say(DOT, "And broccoli, Fizz? Just a little bite?", act="point", cam="cu:dot", pic="rainbowfood_green")
say(FIZZ, "Hmm. I smelled it. I touched it. Maybe... just a teeny tiny bite.", act="think", cam="cu:fizz")
say(MOLLY, "Let's sing the Try a Little Bite song for Fizz!", act="clap", also=everyone("home", "clap"), cam="group",
    chapter="Try a little bite song", gap_after=0.6)
song("home", "song_c_bite.mp3",
     "Try a little bite, just a little bite, a teeny tiny bite, that's all right! Brave little tummy, give it a go, "
     "mmm, yummy! Now I know! Broccoli trees, so green and small, I was scared, but not at all! One little bite, "
     "crunch, crunch, yay, I'm brave and strong today! Try a little bite, just a little bite, a teeny tiny bite, "
     "that's all right! Brave little tummy, give it a go, mmm, yummy! Now I know!",
     96, word_cards={"bite": "BITE", "brave": "BRAVE", "yummy": "YUMMY!", "crunch": "CRUNCH"})
ep.payoff(FIZZ, "Crunch! I ate the broccoli! It's yummy! I'm not scared of green food anymore!", act="yay",
          also=everyone("home", "yay"), sfx="success")
say(MOLLY, "Fizz! You were scared, and you tried it anyway. That's brave!", act="cheer", cam="host", card="BRAVE")
chant("home", "Rainbow cheer! Clap for Fizz!", "Red, orange, yellow, green, purple too! Fizz ate a rainbow, woo hoo hoo!",
      act="dance")
say(NIA, "And a glass of orange juice for everyone! Slurp!", act="giggle", cam="group", pic="find5_juice")
say(MOLLY, "Let's sit and rest. Take a big breath in... and out.", act="open", cam="host", calm=True,
    chapter="Quiet time and goodbye", gap_after=1.6)
say(ROSIE, "Red: a strawberry, from the market, and back from the squirrel.", act="count", cam="kids", calm=True,
    pic="rainbowfood_red")
say(DOT, "Orange: a crunchy carrot, we pulled together.", act="giggle", cam="cu:dot", calm=True,
    pic="rainbowfood_orange")
say(NIA, "Yellow: bananas, from the tall tree.", act="giggle", cam="group", calm=True, pic="rainbowfood_yellow")
say(FIZZ, "Green: broccoli. I smelled it, I touched it, and I tried it!", act="hands_up", cam="cu:fizz", calm=True,
    card="TRY", pic="rainbowfood_green")
say(MOLLY, "And purple: five little grapes.", act="open", cam="host", calm=True, pic="rainbowfood_purple")
ask(MOLLY, "Say it with Fizz, nice and proud: I can try new food!", act="open", cam="host", calm=True, card="TRY",
    gap_after=1.8)
say(DOT, "Next time... a visit to the doctor! Don't be scared, it's fun!", act="stomp", cam="cu:dot", teaser=True)
ask(MOLLY, "Wave goodbye with us! Let's sing our goodbye song!", act="wave", also=everyone("home", "wave"), cam="group",
    gap_after=0.6)
say([MOLLY, FIZZ, ROSIE, DOT, NIA], "Bye bye, bye bye, see you soon! Rainbow food from sun to moon!", chant=True,
    act="wave", also=everyone("home", "wave"), cam="group", gap_after=0.6)
say([MOLLY, FIZZ, ROSIE, DOT, NIA], "Bye bye, friends! See you next time!", act="wave", also=everyone("home", "wave"),
    cam="group", endcard="Bye bye!\nSee you next time!", sfx="success")

ep.write()
