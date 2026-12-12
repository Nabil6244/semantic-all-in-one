"""Toddler title 3 - "Potty Training & Good Habits" (Kids Channel 3 format, about 15 min; the dino episode's teaser
promised it: Tobi learns big-kid habits).

Writes find5_ep03_potty.json (script) + find5_ep03_potty_render.json next to this file (cartoon2d/ch3.py).
Places: new Flow art find5e3_*.png plus the earlier living room (ep07_livingroom), garden and swings park.
Stickers: goldstar.png, find5_{potty,toothbrush,soap,water,toybox,toiletroll}.png, apple/banana.
Songs: ACE-Step v1.5 XL from acemusic.ai, toddler_find5/video03_potty/songs/.

The story: today is Tobi's Big Kid Day. Five gold stars for his sticker chart are hiding around the house and the
park, one for each big-kid habit. Tobi wants to be a big kid, but he is scared of the BIG toilet: it goes WHOOSH.
Each star is stuck somewhere, and doing the habit is how the friends get it:
  bathroom   - a star on the little potty: Tobi tries the little potty, then the hand-washing song
  kitchen    - a star on top of the fridge: a healthy breakfast and water make strong bodies, Dot reaches up
  playroom   - a star under the toy mess: tidy-up time, throw the toys in the toy box
  setback    - Pip's giant sneeze blows the star out of the window
  garden     - the star is in the flowers; Tobi needs a wee, and tells a grown-up straight away
  playground - a star in the tree by the swings: take turns on the swing
  park loo   - only a BIG toilet here; the Potty Song, and Tobi flushes it himself, whoosh, bye bye!
Then bedtime: teeth brushing, the Big Kid song with all five stars, a calm recap, a teaser, goodbye.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ch3 import Episode, MOLLY, NIA, POPPY, TOBI, ROSIE, FIZZ, PIP, DOT  # noqa: E402

BG = "cartoon2d/art/bg/{}.png"
SONGS = "toddler_find5/video03_potty/songs/"
ep = Episode("find5_ep03_potty", goal=("goldstar", 5), music="sunny", hero=TOBI, giver="find5_chart", host=MOLLY,
             learn=["potty", "wash", "hands", "big kid", "brave"])
ep.place("bedroom", BG.format("find5e3_bedroom"), [MOLLY, TOBI, ROSIE, DOT, FIZZ])
ep.place("bathroom", BG.format("find5e3_bathroom"), [MOLLY, TOBI, ROSIE, POPPY])
ep.place("kitchen", BG.format("find5e3_kitchen"), [MOLLY, TOBI, NIA, DOT, FIZZ])
ep.place("playroom", BG.format("find5e3_playroom"), [MOLLY, TOBI, ROSIE, PIP, DOT])
ep.place("garden", BG.format("find5e3_garden"), [MOLLY, TOBI, NIA, FIZZ, PIP])
ep.place("playground", BG.format("find5e3_playground"), [MOLLY, TOBI, ROSIE], rides={ROSIE: "swing"})
ep.place("parkloo", BG.format("find5e3_parkloo"), [MOLLY, TOBI, DOT, FIZZ])
ep.place("home", BG.format("find5e3_bedtime"), [MOLLY, TOBI, ROSIE, DOT, FIZZ], music="calm")
say, ask, found = ep.say, ep.ask, ep.found
KIDS = [TOBI, ROSIE]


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
        your_turn=True, gap_after=0.8, **k)                 # singing along is the child's turn


# 1 ---------------------------------------------------------------- cold open: the goal, the hero, the fear (bedroom)
say(TOBI, "Wake up, wake up! It's my Big Kid Day!", act="jump", place="bedroom", cam="kids", sfx="whoosh",
    pic="goldstar", chapter="Big Kid Day")
say(MOLLY, "Five gold stars are hiding at home and in the park. Let's find all five for Tobi's sticker chart!",
    act="open", cam="host", pic="find5_chart", goal=True)
say(ROSIE, "Every star is for a big-kid habit! Like the potty, and washing hands!", act="point", cam="kids",
    card="1 2 3 4 5")
ep.want(TOBI, "I want to be a big kid! I want all five stars!", act="cheer")
ep.want(TOBI, "But... the big toilet goes WHOOSH! It's so loud. I'm scared of it.", act="wobble",
        face="surprised")
say(MOLLY, "Lots of kids feel that way, Tobi. Being brave means trying, one little step at a time.", act="open",
    cam="host", card="BRAVE")
say([MOLLY, TOBI, ROSIE, DOT, FIZZ], "Big Kid Day! Let's go!", act="yay", also=everyone("bedroom", "yay"),
    cam="group", title="Big Kid\nDay!", fx="confetti", sfx="success", gap_after=1.4)

# 2 ---------------------------------------------------------------- hello song + names
say(MOLLY, "Clap along with our hello song!", act="clap", also=everyone("bedroom", "clap"), cam="group",
    your_turn=True, chapter="Hello song", gap_after=0.4)
say([MOLLY, TOBI, ROSIE, DOT, FIZZ], "Hello, hello, rise and shine! Big kid habits, one at a time!", chant=True,
    act="dance", also=everyone("bedroom", "dance"), cam="group")
say(MOLLY, "Hi friends! I'm Ms Molly!", act="wave", cam="host", gap_after=0.4)
say(TOBI, "I'm Tobi! Today I'm a big kid!", act="jump", cam="kids")
say(ROSIE, "I'm Rosie! I'm Tobi's helper!", act="giggle", cam="kids")
say(DOT, "I'm Dot! Big dinosaurs have big habits! Rawr!", act="stomp", cam="cu:dot", sfx="boing")
say(FIZZ, "And I'm Fizz! My big-kid habit is... napping! Zzz.", act="giggle", cam="cu:fizz", funny=True)
ask(MOLLY, "Are you a big kid too? Stand up tall and say: I'm a big kid!", act="hands_up", cam="host",
    card="BIG KID", gap_after=1.6)
say(ROSIE, "First, big kids get dressed! Socks, then shoes!", act="point", cam="kids", pic="hat")
ask(MOLLY, "Let's pretend! Pull on your socks. Now stamp into your shoes! Stamp, stamp!", act="stomp",
    also=everyone("bedroom", "stomp"), cam="group", card="SHOES", gap_after=1.6)
say(FIZZ, "Ta-da! I'm dressed! Oops, my sock is on my ear!", act="giggle", cam="cu:fizz", funny=True, sfx="boing")
say(DOT, "Fizz! Socks go on your feet, silly!", act="laugh", cam="cu:dot")
say(TOBI, "Oh! I need to go potty! Where's the first star?", act="hands_up", cam="kids", sfx="pop")

# 3 ---------------------------------------------------------------- stop 1: bathroom (little potty + wash hands song)
ep.arrive("bathroom", "The bathroom! Little potty, big toilet, and a sink!", "Bath-\nroom!")
ep.stuck(POPPY, "There's the first gold star! It's stuck right on the little potty!", pic="goldstar", act="point",
         at="back")
ep.tries(TOBI, "The big toilet is too loud. But I'll try the little potty. It doesn't whoosh!", act="squat")
ask(MOLLY, "Where do wee wee and poo poo go? In the potty! Can you say potty?", act="point", cam="host",
    pic="find5_potty", card="POTTY", gap_after=1.6)
say(MOLLY, "Good trying, Tobi! Take your time. Sit, and wait.", act="open", cam="host", pic="find5_potty")
say(TOBI, "I did a wee wee in the potty! I did it!", act="yay", cam="kids", sfx="sparkle")
say(ROSIE, "Wipe, flush the little potty, and then... wash our hands!", act="point", cam="kids",
    pic="find5_toiletroll")
say(POPPY, "Here's the soap! Catch, Tobi!", act="point", cam="group",
    game={"type": "throw", "from": POPPY, "to": TOBI, "pic": "find5_soap", "bounces": 1})
say(MOLLY, "Let's sing our hand-washing song! Rub your hands with me!", act="clap",
    also=everyone("bathroom", "clap"), cam="group", chapter="Wash your hands song", gap_after=0.6)
song("bathroom", "song_a_wash.mp3",
     "Wash, wash, wash your hands. Bubbles, bubbles, scrub, scrub, scrub! Wash, wash, wash your hands. Rinse them "
     "clean, rub-a-dub-dub! Soap on the front and soap on the back. Wiggle your fingers, clap, clap, clap! In between "
     "and round your thumbs. Shake, shake, shake, and dry them, yum! Wash, wash, wash your hands. Bubbles, bubbles, "
     "scrub, scrub, scrub! Wash, wash, wash your hands. Rinse them clean, rub-a-dub-dub!",
     104, word_cards={"wash": "WASH", "bubbles": "BUBBLES", "scrub": "SCRUB", "clap": "CLAP"})
found(TOBI, "Clean hands! And the first GOLD STAR!", pic="goldstar", fx="stars")
say(MOLLY, "One gold star for using the potty and washing hands!", act="cheer", also=everyone("bathroom", "cheer"),
    cam="group", card="1", sfx="success")
ep.waiting("One star on the sticker chart! Four to go!", act="point")
say(NIA, "Breakfast time! And something shiny is on top of the fridge!", act="point", cam="group")

# 4 ---------------------------------------------------------------- stop 2: kitchen (star on the fridge, healthy food)
ep.arrive("kitchen", "The kitchen! Yummy breakfast time!", "Break-\nfast!")
ep.stuck(NIA, "The second gold star is way up on top of the fridge! Nobody can reach it!", pic="goldstar",
         act="point", at="back")
say(DOT, "I'm tall! But not tall enough. I need a big breakfast to grow big and strong!", act="hands_up",
    cam="cu:dot")
say(MOLLY, "Healthy food makes strong bodies. An apple is red and crunchy!", act="point", cam="host", pic="apple",
    card="RED")
ask(MOLLY, "Can you take a big pretend bite? Crunch, crunch!", act="open", cam="host", pic="apple", card="CRUNCH",
    gap_after=1.8)
say(NIA, "And a banana! Catch, Fizz!", act="point", cam="group",
    game={"type": "throw", "from": NIA, "to": FIZZ, "pic": "banana", "bounces": 1})
say(FIZZ, "Got it! Yellow banana! Yum! Hello? Hello? Oh, it's not a phone.", act="catch", cam="cu:fizz", sfx="pop",
    funny=True)
say(NIA, "Fizz! You peel a banana, you don't call it!", act="laugh", cam="group")
ask(MOLLY, "And a glass of water. Glug, glug, glug! Can you pretend to drink?", act="open", cam="host",
    pic="find5_water", card="WATER", gap_after=1.6)
chant("kitchen", "Yummy song!", "Crunch the apple, munch munch munch! Big strong bodies, eat your lunch!",
      act="dance", intro_by=NIA)
say(DOT, "I feel so strong! Let me stretch up, up, up!", act="hands_up", cam="cu:dot")
found(DOT, "I can reach it! The second GOLD STAR!", pic="goldstar", fx="stars")
say(MOLLY, "Two gold stars! For eating healthy food and drinking water!", act="cheer",
    also=everyone("kitchen", "cheer"), cam="group", card="2", sfx="success")
say(TOBI, "Now let's play! To the playroom!", act="run", cam="kids")

# 5 ---------------------------------------------------------------- stop 3: playroom (tidy up) + setback
ep.arrive("playroom", "The playroom! Oh my. Toys everywhere!", "Play-\nroom!")
ep.stuck(ROSIE, "I see a gold star under all the messy toys! We can't get it out!", pic="goldstar", act="point",
         peek=0.5, mound=(230, 120, 60))
ep.waiting("Look at the sticker chart! Two stars on it already!", act="point")
say(PIP, "Ribbit! I'll just hop on top of the mess! Whoa! Wobble wobble! Bump!", act="frog", cam="cu:pip",
    sfx="boing", funny=True)
say(MOLLY, "Big kids tidy up. Every toy goes back in the toy box!", act="point", cam="host", pic="find5_toybox")
say(DOT, "I'll throw the ball in the toy box! Catch it, Tobi!", act="point", cam="group",
    game={"type": "throw", "from": DOT, "to": TOBI, "pic": "ball", "bounces": 1})
chant("playroom", "Tidy up song!", "Tidy up, tidy up, toys away! Tidy up, tidy up, then we play!", act="dance",
      intro_by=ROSIE)
ask(MOLLY, "Count the blocks as we tidy! One, two, three, four, five!", act="count", cam="host", card="1 2 3 4 5",
    gap_after=1.6)
found(ROSIE, "The floor is tidy! The third GOLD STAR!", pic="goldstar", fx="stars")
say(MOLLY, "Three gold stars! For tidying up!", act="cheer", also=everyone("playroom", "cheer"), cam="group",
    card="3", sfx="success")
say(PIP, "Three stars! Ah... ah... AH-CHOOO!", act="frog", cam="cu:pip", sfx="boing")
ep.setback(TOBI, "Oh no! Pip's big sneeze blew the star right out of the window!", lost=True, pic="goldstar",
           act="hands_up", face="surprised")
ep.setback(ROSIE, "It floated down into the garden!", act="point")
say(PIP, "Oh no. I'm sorry, Tobi.", act="wobble", cam="cu:pip")
say(MOLLY, "It's okay, Pip. And look, here's another big-kid habit: cover your sneeze with your elbow!",
    act="open", cam="host", card="ELBOW")
ask(MOLLY, "Can you show me? Sneeze into your elbow! Ah-choo!", act="point", cam="host", card="ELBOW",
    gap_after=1.8)

# 6 ---------------------------------------------------------------- stop 4: garden (find the star, tell a grown-up)
ep.arrive("garden", "The garden! Flowers everywhere!", "The\nGarden!")
ep.stuck(NIA, "There's the star! It landed in the flowers, but the bushes are too prickly to reach in!",
         pic="goldstar", act="point", at="back")
say(FIZZ, "Let's ride the garden train around to the other side! Choo choo!", act="cheer", cam="group",
    game={"type": "train", "who": [TOBI, NIA, FIZZ], "lines": 6, "off": True})
say(TOBI, "Wait! Uh oh. I need a wee!", act="wobble", cam="kids", face="surprised")
say(MOLLY, "What do big kids do when they need to go?", act="think", cam="host")
ask(MOLLY, "Tell a grown-up straight away! Can you say: I need the potty?", act="open", cam="host", card="POTTY",
    gap_after=1.8)
say(TOBI, "Ms Molly! I need the potty, please!", act="hands_up", cam="kids")
say(MOLLY, "Good telling, Tobi! Quick, to the little potty. And wash your hands after!", act="cheer", cam="host",
    pic="find5_potty")
say(TOBI, "I made it in time! And I washed my hands!", act="yay", cam="kids", sfx="sparkle")
chant("garden", "Telling song!", "I need to go, I tell right away! Big kids say it, hooray, hooray!",
      act="dance", intro_by=NIA)
found(NIA, "From this side the flowers are soft! Here's the gold star again!", pic="goldstar", fx="stars")
say(MOLLY, "Three gold stars again! For telling a grown-up!", act="cheer", also=everyone("garden", "cheer"),
    cam="group", card="3", sfx="success")
say(PIP, "Ribbit! And I'll sneeze into my elbow from now on!", act="frog", cam="cu:pip", funny=True)
ep.waiting("Three stars back on the chart! Two more to go!", act="point")

# 7 ---------------------------------------------------------------- stop 5: playground (take turns on the swing)
ep.arrive("playground", "The playground! Swings and a big tree!", "Play-\nground!")
ep.stuck(TOBI, "The fourth gold star is up in the tree! You can only reach it from the top of the swing!",
         pic="goldstar", act="point", at=("swing", ROSIE))
say(TOBI, "Me first! Me first!", act="jump", cam="kids")
say(MOLLY, "Big kids take turns. Rosie is on the swing now. Then it's your turn, Tobi.", act="open", cam="host",
    card="TURNS")
say(ROSIE, "Wheee! Swinging high! Your turn soon, Tobi!", act="giggle",
    game={"type": "swing", "who": ROSIE, "lines": 8}, cam="group")
ask(MOLLY, "Let's count Rosie's swings while we wait! One, two, three, four, five!", act="count", cam="host",
    card="5", gap_after=1.6)
ask(MOLLY, "Swing high! Swing low! Reach up high, then crouch down low!", act="hands_up", also={TOBI: "hands_up"},
    cam="group", card="HIGH", gap_after=1.8)
say(ROSIE, "Your turn now, Tobi! Thank you for waiting!", act="point", cam="kids")
found(TOBI, "I swung up high and grabbed it! The fourth GOLD STAR!", pic="goldstar", fx="stars")
say(MOLLY, "Four gold stars! For taking turns!", act="cheer", also=everyone("playground", "cheer"), cam="group",
    card="4", sfx="success")
say(TOBI, "Uh oh. I need the potty again. But we're at the park. There's no little potty here.", act="wobble",
    cam="kids", face="surprised")

# 8 ---------------------------------------------------------------- stop 6: the park bathroom (the BIG toilet)
ep.arrive("parkloo", "The park bathroom. Only a big toilet in here.", "Park\nBathroom!", act="walk")
ep.stuck(DOT, "Look! The last gold star is on the big toilet!", pic="goldstar", act="point", at="back")
ep.waiting("This is the very last star for the chart!", who=TOBI, cam="kids")
say(TOBI, "But the big toilet goes WHOOSH! I'm scared.", act="wobble", cam="kids")
say(MOLLY, "Remember the little potty, Tobi? You tried, and you did it. A big toilet works the same way.",
    act="open", cam="host", card="BRAVE")
say(FIZZ, "Here's the toilet paper! Catch, Tobi!", act="point", cam="group",
    game={"type": "throw", "from": FIZZ, "to": TOBI, "pic": "find5_toiletroll"})
say(MOLLY, "Let's sing the Potty Song together. It tells us every step!", act="clap",
    also=everyone("parkloo", "clap"), cam="group", chapter="Potty song", gap_after=0.6)
song("parkloo", "song_b_potty.mp3",
     "I need to go, I need to go! Tell a grown-up, don't be slow! Sit on the potty, take your time. Wee wee, poo poo, "
     "that's just fine! Wipe, wipe, front to back. Flush the toilet, whoosh, that's that! Wash your hands, scrub, "
     "scrub, scrub. Now I'm a big kid, rub-a-dub! I need to go, I need to go! Tell a grown-up, don't be slow! Sit on "
     "the potty, take your time. Wee wee, poo poo, that's just fine!",
     108, word_cards={"go": "GO!", "potty": "POTTY", "flush": "FLUSH", "whoosh": "WHOOSH!", "wash": "WASH"})
say(TOBI, "I sat on the big toilet. I did it! Now... I'll press the flush. Cover my ears!", act="hands_up",
    cam="kids")
ask(MOLLY, "Cover your ears with Tobi! Ready? Whoosh!", act="hands_up", also=everyone("parkloo", "hands_up"),
    cam="group", card="WHOOSH", gap_after=1.6, sfx="whoosh")
found(TOBI, "Bye bye, wee wee! And there's the fifth GOLD STAR!", pic="goldstar", fx="stars")
ep.payoff(TOBI, "I used the big toilet! I'm not scared of the whoosh anymore! I'm a big kid!", act="yay",
          also=everyone("parkloo", "yay"), sfx="success")
say(MOLLY, "Tobi! You were scared, and you did it anyway. That's brave!", act="cheer", cam="host", card="BRAVE")
chant("parkloo", "Brave song! Clap for Tobi!", "Whoosh, whoosh, bye bye, hooray! Tobi was brave on the potty today!",
      act="dance")
say(MOLLY, "Five gold stars! Let's go home and put them on the chart!", act="cheer",
    also=everyone("parkloo", "cheer"), cam="group", card="5", fx="confetti")

# 9 ---------------------------------------------------------------- home at bedtime: teeth, the Big Kid song, goodbye
ep.arrive("home", "Home again. It's nearly bedtime.", "Bedtime!", act="walk")
say(ROSIE, "Five gold stars on the sticker chart! It's full!", act="giggle", cam="kids", pic="find5_chart",
    fx="hearts")
ask(MOLLY, "One more big-kid habit before bed. Brush your teeth! Brush, brush, brush!", act="open", cam="host",
    pic="find5_toothbrush", card="BRUSH", gap_after=1.6)
say(ROSIE, "Up and down, and round and round, every tooth gets clean!", act="dance", cam="kids")
chant("home", "Brushing song!", "Brush, brush, up and down! Brush, brush, round and round!", act="dance",
      intro_by=ROSIE)
say(TOBI, "All clean! Look at my shiny teeth!", act="giggle", cam="kids", pic="find5_toothbrush")
say(MOLLY, "Let's sing the Big Kid song and count all five stars! Hold up your fingers!", act="count",
    also=everyone("home", "count"), cam="group", chapter="Big Kid song", your_turn=True, gap_after=0.6)
song("home", "song_c_bigkid.mp3",
     "I'm a big kid now, I'm a big kid now! One, two, three, four, five gold stars, wow! I used the potty, I washed my "
     "hands. I ate my breakfast, I tidied my things. I told a grown-up, I took my turn. Look at all the stars I "
     "earned! I'm a big kid now, I'm a big kid now! One, two, three, four, five gold stars, wow!", 98,
     word_cards={"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "wow": "WOW!"})
say(MOLLY, "Let's sit and rest. Take a big breath in... and out.", act="open", cam="host", calm=True,
    chapter="Quiet time and goodbye", gap_after=1.6)
say(TOBI, "Star one: the little potty, and washing hands.", act="count", cam="kids", calm=True, pic="find5_soap")
say(DOT, "Star two: a healthy breakfast and water.", act="giggle", cam="cu:dot", calm=True, pic="apple")
say(ROSIE, "Star three: tidying up, and telling a grown-up.", act="giggle", cam="kids", calm=True,
    pic="find5_toybox")
say(MOLLY, "Star four: taking turns.", act="open", cam="host", calm=True, pic="goldstar")
say(TOBI, "And star five: the big toilet. I was scared, but I tried. I'm brave!", act="hands_up", cam="kids",
    calm=True, card="BRAVE", pic="find5_potty")
ask(MOLLY, "Say it with Tobi, nice and proud. I am a big kid!", act="open", cam="host", calm=True, card="BIG KID",
    gap_after=1.8)
say(DOT, "Next time... five big trucks! Diggers, fire trucks, beep beep!", act="stomp", cam="cu:dot", teaser=True)
ask(MOLLY, "Wave goodbye with us! Let's sing our goodbye song!", act="wave", also=everyone("home", "wave"), cam="group",
    gap_after=0.6)
say([MOLLY, TOBI, ROSIE, DOT, FIZZ], "Bye bye, bye bye, see you soon! Bye bye, bye bye, sleepy moon!", chant=True,
    act="wave", also=everyone("home", "wave"), cam="group", gap_after=0.6)
say([MOLLY, TOBI, ROSIE, DOT, FIZZ], "Bye bye, friends! See you next time!", act="wave", also=everyone("home", "wave"),
    cam="group", endcard="Bye bye!\nSee you next time!", sfx="success")

ep.write()
