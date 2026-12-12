"""Toddler title 6 - "Don't Be Scared of the Doctor" (Kids Channel 3 format, about 15 min; the fruits episode's teaser
promised it). Host Ms Molly; Ms Lina (the earlier host) plays the friendly children's doctor, Dr Lina.

Writes find5_ep06_doctor.json (script) + find5_ep06_doctor_render.json next to this file (cartoon2d/ch3.py).
Places: new Flow art find5e6_*.png. Stickers: doctool_{stethoscope,thermometer,torch,plaster,hammer}.png (goal family
"doctool"), find5_{doctorbag,brave,teddy,bird,lollipop}.png. Songs: ACE-Step v1.5 XL (acemusic.ai),
toddler_find5/video06_doctor/songs/.

The story: today Pip has his check-up with Dr Lina, and Pip is scared of the doctor. On her way to work Dr Lina's bike
hit a bump, her doctor's bag popped open and her five doctor tools flew all over town. No tools, no check-up! The friends
find them, and at each stop they practise one part of the check-up, so Pip learns there is nothing to be scared of:
  town square - the stethoscope is in the fountain: listen to your heart (Check-Up song)
  pond        - the thermometer is on a lily pad: Pip hops out to get it (Boom Boom Heartbeat song)
  playground  - the torch is at the top of the slide: say aah, peek in ears
  setback     - a cheeky bird grabs the shiny torch and flies to the clinic garden
  garden      - swap the bird a cookie crumb for the torch; take a big calm breath
  waiting room- the plaster is under a block tower: plasters help boo-boos
  check-up    - the reflex hammer on top of the cabinet; Pip's real check-up (I Am Brave song), the brave sticker
Then bedtime: calm recap, a teaser for Bobo's episode, goodbye.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ch3 import Episode, MOLLY, LINA, NIA, POPPY, TOBI, ROSIE, FIZZ, PIP, DOT  # noqa: E402

BG = "cartoon2d/art/bg/{}.png"
SONGS = "toddler_find5/video06_doctor/songs/"
ep = Episode("find5_ep06_doctor", goal=("doctool", 5), music="sunny", hero=PIP, giver="find5_doctorbag", host=MOLLY,
             learn=["doctor", "heart", "aah", "brave", "check-up"])
ep.place("home", BG.format("find5e6_home"), [MOLLY, PIP, ROSIE, LINA, DOT])
ep.place("square", BG.format("find5e6_square"), [MOLLY, PIP, TOBI, NIA, FIZZ])
ep.place("pond", BG.format("find5e6_pond"), [MOLLY, PIP, ROSIE, FIZZ, DOT])
ep.place("playground", BG.format("find5e6_playground"), [MOLLY, PIP, ROSIE, POPPY], rides={ROSIE: "slide"})
ep.place("garden", BG.format("find5e6_garden"), [MOLLY, PIP, NIA, TOBI])
ep.place("waiting", BG.format("find5e6_waiting"), [MOLLY, PIP, POPPY, DOT, FIZZ])
ep.place("checkup", BG.format("find5e6_checkup"), [MOLLY, PIP, LINA, ROSIE, TOBI])
ep.place("bedtime", BG.format("find5e6_bedtime"), [MOLLY, PIP, ROSIE, DOT, FIZZ], music="calm")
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


# 1 ---------------------------------------------------------------- cold open: the goal, the hero, the fear (home)
say(PIP, "Ribbit! Today is my check-up day. Ribbit... oh dear.", act="wobble", place="home", cam="cu:pip",
    sfx="whoosh", pic="find5_teddy", chapter="Check-up day")
say(LINA, "Hello, Pip! I'm Dr Lina. Oh no! My bike hit a bump and my doctor's bag popped open!", act="open",
    cam="group", pic="find5_doctorbag")
say(MOLLY, "Dr Lina's five doctor tools flew all over town! Let's find all five, so Pip can have his check-up!",
    act="open", cam="host", pic="find5_doctorbag", goal=True)
say(ROSIE, "Five doctor tools! Let's count them! One, two, three, four, five!", act="count", cam="kids",
    card="1 2 3 4 5")
ep.want(PIP, "I want to be big and strong, like a big jumping frog!", act="frog")
ep.want(PIP, "But I'm scared of the doctor. What if the check-up hurts?", act="wobble", face="surprised")
say(LINA, "A check-up doesn't hurt, Pip. I just look and listen, to help you grow big and strong.", act="open",
    cam="group", card="DOCTOR")
say(MOLLY, "Feeling a bit scared is okay, Pip. We'll find out about every tool, one little step at a time.",
    act="open", cam="host", card="BRAVE")
say([MOLLY, PIP, ROSIE, DOT], "Doctor tools! Let's go!", act="yay", also=everyone("home", "yay"),
    cam="group", title="Check-up\nDay!", fx="confetti", sfx="success", gap_after=1.4)

# 2 ---------------------------------------------------------------- hello song + names
say(MOLLY, "Clap along with our hello song!", act="clap", also=everyone("home", "clap"), cam="group",
    your_turn=True, chapter="Hello song", gap_after=0.4)
say([MOLLY, PIP, ROSIE, DOT], "Hello, hello, how are you? Let's be brave the whole day through!", chant=True,
    act="dance", also=everyone("home", "dance"), cam="group")
say(MOLLY, "Hi friends! I'm Ms Molly!", act="wave", cam="host", gap_after=0.4)
say(PIP, "I'm Pip! I'm a little frog. Ribbit!", act="frog", cam="cu:pip", sfx="boing")
say(ROSIE, "I'm Rosie! I'll hold your hand, Pip!", act="giggle", cam="kids")
say(DOT, "I'm Dot! Dinosaurs go to the doctor too! Rawr!", act="stomp", cam="cu:dot", sfx="boing")
ask(MOLLY, "Can you say hello to Dr Lina? Wave and say: hello, doctor!", act="wave", cam="host", card="HELLO",
    gap_after=1.6)
say(DOT, "Pip, look at your teddy! He has a plaster on his arm!", act="point", cam="cu:dot", pic="find5_teddy")
say(PIP, "Teddy went to the doctor once. He was a bit brave. Maybe I can be a bit brave too.", act="think",
    cam="cu:pip", pic="find5_teddy")
say(DOT, "Teddy is brave! But his ear is upside down! Silly teddy!", act="laugh", cam="cu:dot", funny=True)
ask(MOLLY, "Give your teddy a big squeezy hug! Squeeze!", act="hands_up", also=everyone("home", "hands_up"),
    cam="group", card="HUG", gap_after=1.6)
say(ROSIE, "I saw something shiny fly to the town square! Let's go!", act="run", cam="kids", sfx="pop")

# 3 ---------------------------------------------------------------- stop 1: town square (stethoscope, Check-Up song)
ep.arrive("square", "The town square! There's a big fountain!", "Town\nSquare!")
ep.stuck(NIA, "There's the stethoscope! It's hanging on the fountain, right in the splashy water!",
         pic="doctool_stethoscope", act="point", at="back")
ep.waiting("Dr Lina needs all five tools for Pip's check-up!", act="point")
say(TOBI, "I can reach it with my long arms! Got it! Catch, Pip!", act="hands_up", cam="group",
    game={"type": "throw", "from": TOBI, "to": PIP, "pic": "doctool_stethoscope", "bounces": 1})
found(PIP, "I caught it! A stethoscope! The first doctor tool!", pic="doctool_stethoscope", fx="stars")
say(MOLLY, "One! The stethoscope! The doctor uses it to listen to your heart!", act="cheer",
    also=everyone("square", "cheer"), cam="group", card="1", sfx="success")
ask(MOLLY, "Put your hand on your chest. Can you feel your heart? Boom, boom, boom!", act="open", cam="host",
    pic="doctool_stethoscope", card="BOOM BOOM", gap_after=1.8)
say(FIZZ, "Let me listen to Tobi's heart! Hmm. I hear... a tummy rumble! He's hungry!", act="giggle", cam="cu:fizz",
    funny=True, sfx="boing")
say(MOLLY, "Let's sing the Check-Up song! It tells us everything the doctor does!", act="clap",
    also=everyone("square", "clap"), cam="group", chapter="Check-up song", gap_after=0.6)
song("square", "song_a_checkup.mp3",
     "Check-up, check-up, the doctor is my friend! Check-up, check-up, from beginning to the end! Listen to my heart, "
     "boom, boom, boom! Open wide and say aah, in the room! Peek inside my ears, with a little light, tap tap on my "
     "knee, I'm feeling all right! Check-up, check-up, the doctor is my friend! Check-up, check-up, from beginning to "
     "the end!",
     104, word_cards={"heart": "HEART", "boom": "BOOM!", "aah": "AAH!", "ears": "EARS", "knee": "KNEE"})
ep.tries(PIP, "Listening to my heart didn't hurt at all! Boom, boom. That's one thing I'm not scared of!",
         act="frog")
say(NIA, "Something is floating on the pond! Let's go and see!", act="point", cam="group")

# 4 ---------------------------------------------------------------- stop 2: the pond (thermometer, Boom Boom song)
ep.arrive("pond", "The duck pond! Look at the big lily pads!", "Duck\nPond!")
ep.stuck(DOT, "The thermometer is on a lily pad, out in the middle of the pond! Too far to reach!",
         pic="doctool_thermometer", act="point", at="back")
say(ROSIE, "I can't swim that far. Who can hop on lily pads?", act="think", cam="kids")
say(PIP, "Me! Frogs hop on lily pads! Hop, hop, hop!", act="frog", cam="cu:pip", sfx="boing")
ask(MOLLY, "Hop like Pip! Hop, hop, hop, on the lily pads!", act="jump", also=everyone("pond", "jump"), cam="group",
    card="HOP", gap_after=1.8)
say(PIP, "Got it! Here you go, Fizz! Catch!", act="point", cam="group",
    game={"type": "throw", "from": PIP, "to": FIZZ, "pic": "doctool_thermometer", "bounces": 1})
found(FIZZ, "A thermometer! The second doctor tool!", pic="doctool_thermometer", fx="stars")
say(MOLLY, "Two! The thermometer checks if you're warm or hot. It just beeps!", act="cheer",
    also=everyone("pond", "cheer"), cam="group", card="2", sfx="success")
ask(MOLLY, "Hold it under your arm, like this. Wait for the beep! Beep!", act="open", cam="host",
    pic="doctool_thermometer", card="BEEP", gap_after=1.8)
say(FIZZ, "Beep! It says... I'm a cool cat! Ha ha!", act="giggle", cam="cu:fizz", funny=True, sfx="pop")
say(DOT, "Pip, all that hopping made your heart go fast! Let's sing the heartbeat song!", act="clap",
    also=everyone("pond", "clap"), cam="group", chapter="Heartbeat song", gap_after=0.6)
song("pond", "song_b_heartbeat.mp3",
     "Boom boom, boom boom, hear my heart go, boom boom, boom boom, fast and slow! Jump up high and my heart goes fast, "
     "boom boom boom, run run run! Sit down quiet and my heart goes slow, boom, boom, nice and low. Boom boom, boom "
     "boom, hear my heart go, boom boom, boom boom, fast and slow!",
     108, word_cards={"boom": "BOOM!", "fast": "FAST", "slow": "SLOW", "jump": "JUMP"})
ep.tries(PIP, "The thermometer just beeps. That doesn't hurt either! Two things I'm not scared of!", act="frog")
ep.waiting("Two tools for Dr Lina's bag! Three to go!", act="point")

# 5 ---------------------------------------------------------------- stop 3: playground (torch at the top of the slide)
ep.arrive("playground", "The playground! A big red slide!", "Play-\nground!")
ep.stuck(POPPY, "The little torch is right at the top of the slide!", pic="doctool_torch", act="point",
         at=("slide", ROSIE))
say(ROSIE, "I'll climb up, and slide down with it! Wheee!", act="giggle", cam="group",
    game={"type": "slide", "who": ROSIE})
found(ROSIE, "I got it! A little torch! The third doctor tool!", pic="doctool_torch", fx="stars")
say(MOLLY, "Three! The doctor's torch helps her look inside your mouth and your ears!", act="cheer",
    also=everyone("playground", "cheer"), cam="group", card="3", sfx="success")
ask(MOLLY, "Open your mouth wide, and say aah! Aaaaah!", act="open", cam="host", pic="doctool_torch", card="AAH",
    gap_after=1.8)
say(POPPY, "Let me look in Pip's ear with the torch. Hello in there! Is anyone home?", act="point", cam="group",
    funny=True)
say(PIP, "Ha ha! That tickles! Say aah! That's easy!", act="giggle", cam="cu:pip")
ask(MOLLY, "Touch your ears! Now touch your nose! Now open your mouth! Aah!", act="point",
    also=everyone("playground", "point"), cam="group", card="EARS", gap_after=1.8)
say(POPPY, "Uh oh. What's that flapping by the slide?", act="point", cam="group")
ep.setback(PIP, "A cheeky little bird! It grabbed the shiny torch and flew away!", lost=True, pic="doctool_torch",
           act="hands_up", face="surprised")
ep.setback(ROSIE, "It flew to the garden by the doctor's clinic!", act="point", pic="find5_bird")
say(MOLLY, "Oh dear. Only two tools now. Don't worry, let's follow the bird, nice and calm.", act="open",
    cam="host", pic="find5_bird")
ask(MOLLY, "Flap your arms like a little bird! Flap, flap, flap!", act="hands_up", also=everyone("playground", "hands_up"),
    cam="group", card="FLAP", gap_after=1.8)

# 6 ---------------------------------------------------------------- stop 4: clinic garden (get the torch back)
ep.arrive("garden", "The clinic garden! There's Dr Lina's clinic, with a red heart!", "Clinic\nGarden!")
ep.stuck(NIA, "There's the bird, on the bird bath! It's playing with our torch!", pic="doctool_torch", act="point",
         at="back")
say(PIP, "There's the doctor's clinic. Oh. My tummy feels wobbly again.", act="wobble", cam="cu:pip",
    face="surprised")
say(MOLLY, "When we feel wobbly, we take a big breath. In through your nose, and out through your mouth.",
    act="open", cam="host", card="BREATHE")
ask(MOLLY, "Breathe with Pip. Smell the flower, blow out the candle. In, and out.", act="open", cam="host",
    card="IN... OUT", gap_after=2.2)
say(TOBI, "Birds love crumbs! Let's swap! A cookie crumb for the bird! Pass it, Nia!", act="point", cam="group",
    game={"type": "throw", "from": TOBI, "to": NIA, "pic": "cookie", "bounces": 1})
say(NIA, "The bird took the crumb, and dropped the torch! Thank you, birdie!", act="cheer", cam="group")
found(NIA, "The torch is back! Three doctor tools again!", pic="doctool_torch", fx="stars")
say(MOLLY, "Three again! Sharing made the bird happy too.", act="cheer", also=everyone("garden", "cheer"),
    cam="group", card="3", sfx="success")
chant("garden", "Calm song!", "Big breath in, big breath out! Calm and brave, that's what it's about!",
      act="dance", intro_by=NIA)
say(PIP, "The breathing made my wobbly tummy feel better. Let's go inside!", act="frog", cam="cu:pip")

# 7 ---------------------------------------------------------------- stop 5: waiting room (plaster under the blocks)
ep.arrive("waiting", "The waiting room! Toys, and a fish tank!", "Waiting\nRoom!", act="walk")
ep.stuck(POPPY, "The plaster is stuck under the big block tower! If we pull it, it all falls down!",
         pic="doctool_plaster", act="point", peek=0.5, mound=(230, 120, 60))
say(FIZZ, "I'll just... pull it really fast! Whoa! Wobble wobble! Bump!", act="wobble", cam="cu:fizz",
    sfx="boing", funny=True)
say(DOT, "Let's take the blocks off one at a time. Then pass the ball into the toy box! Catch, Fizz!",
    act="point", cam="group", game={"type": "throw", "from": DOT, "to": FIZZ, "pic": "ball", "bounces": 1})
ask(MOLLY, "Count the blocks with us! One, two, three, four, five!", act="count", cam="host", card="1 2 3 4 5",
    gap_after=1.6)
found(POPPY, "A star plaster! The fourth doctor tool!", pic="doctool_plaster", fx="stars")
say(MOLLY, "Four! A plaster covers a boo-boo, so it can get better.", act="cheer",
    also=everyone("waiting", "cheer"), cam="group", card="4", sfx="success")
ask(MOLLY, "Pretend to stick a plaster on your arm. Pat, pat! All better!", act="point", cam="host",
    pic="doctool_plaster", card="PLASTER", gap_after=1.8)
say(FIZZ, "I put a plaster on my nose! Now I'm a doctor cat!", act="giggle", cam="cu:fizz", funny=True)
say(POPPY, "Look at the fish in the tank! They're waiting for the doctor too!", act="point", cam="group")
ask(MOLLY, "Swim like a little fish while we wait! Swish, swish!", act="dance", also=everyone("waiting", "dance"),
    cam="group", card="SWISH", gap_after=1.8)
ep.waiting("Four tools! Just one more, and then it's Pip's turn!", act="point")

# 8 ---------------------------------------------------------------- stop 6: the check-up room (hammer, Pip's check-up)
ep.arrive("checkup", "The check-up room! A bed, a height chart, and Dr Lina!", "Check-up\nRoom!", act="walk")
ep.stuck(TOBI, "The last tool, the little hammer, is way up on top of the cabinet!", pic="doctool_hammer",
         act="point", at="back")
say(LINA, "Hello again, Pip! You found four of my tools! Thank you!", act="wave", cam="group",
    pic="find5_doctorbag")
say(PIP, "It's my turn now. I'm a bit scared. But I'll hold my teddy.", act="wobble", cam="cu:pip",
    pic="find5_teddy")
say(ROSIE, "Stand on the height chart, Pip! Stretch up tall, and reach the hammer!", act="point", cam="group")
ask(MOLLY, "Stretch up tall with Pip! Tall, tall, tall!", act="hands_up", also=everyone("checkup", "hands_up"),
    cam="group", card="TALL", gap_after=1.6)
say(PIP, "I reached it! Catch, Dr Lina!", act="hands_up", cam="group",
    game={"type": "throw", "from": PIP, "to": LINA, "pic": "doctool_hammer", "bounces": 0})
found(LINA, "My little hammer! The fifth doctor tool!", pic="doctool_hammer", fx="stars")
say(MOLLY, "Five! All five doctor tools are back in the bag!", act="cheer", also=everyone("checkup", "cheer"),
    cam="group", card="5", sfx="success", fx="confetti")
say(LINA, "Now, Pip. You already know every part of the check-up. Let's sing it together!", act="open",
    cam="group")
song("checkup", "song_c_brave.mp3",
     "I am brave, I am brave, little steps are how I'm brave! Hold my teddy, take a breath, I can do it, I'm the "
     "best! Doctor helps me grow up strong, a little check, it won't take long! Listen, look, and say aah too, a "
     "sticker for me, and one for you! I am brave, I am brave, little steps are how I'm brave! Hold my teddy, take a "
     "breath, I can do it, I'm the best!",
     96, chapter="I am brave song", word_cards={"brave": "BRAVE", "breath": "BREATHE", "aah": "AAH!"})
say(LINA, "Boom, boom, a strong heart! Beep, no fever! Aah, a lovely mouth! And a little tap on your knee!",
    act="point", cam="group", pic="doctool_stethoscope")
say(PIP, "Tap! My leg went boing! Ha ha! Like a jumpy frog!", act="frog", cam="cu:pip", sfx="boing", funny=True)
ep.payoff(PIP, "That was my check-up? It didn't hurt at all! I'm not scared of the doctor anymore!", act="yay",
          also=everyone("checkup", "yay"), sfx="success")
say(LINA, "You were so brave, Pip. Here's your brave sticker!", act="open", cam="group", pic="find5_brave",
    fx="stars")
say(MOLLY, "Pip! You were scared, and you did it anyway. That's brave!", act="cheer", cam="host", card="BRAVE")
chant("checkup", "Brave song! Clap for Pip!", "Boom, beep, aah, tap, hooray! Pip was brave at the doctor today!",
      act="dance")

# 9 ---------------------------------------------------------------- home at bedtime: calm recap, goodbye
ep.arrive("bedtime", "Home again. It's nearly bedtime.", "Bedtime!", act="walk")
say(ROSIE, "Look, Pip! Your brave sticker, right on your pyjamas!", act="giggle", cam="kids", pic="find5_brave",
    fx="hearts")
say(MOLLY, "Let's sit and rest. Take a big breath in... and out.", act="open", cam="host", calm=True,
    chapter="Quiet time and goodbye", gap_after=1.6)
say(PIP, "Tool one: the stethoscope listens to my heart. Boom, boom.", act="count", cam="cu:pip", calm=True,
    pic="doctool_stethoscope")
say(DOT, "Tool two: the thermometer goes beep.", act="giggle", cam="cu:dot", calm=True, pic="doctool_thermometer")
say(ROSIE, "Tool three: the torch looks in your mouth. Aah.", act="giggle", cam="kids", calm=True,
    pic="doctool_torch")
say(FIZZ, "Tool four: the plaster helps a boo-boo get better.", act="giggle", cam="cu:fizz", calm=True,
    pic="doctool_plaster")
say(MOLLY, "And tool five: the little hammer goes tap, on your knee.", act="open", cam="host", calm=True,
    pic="doctool_hammer")
say(PIP, "The doctor is my friend. I was scared, but I tried. I'm brave!", act="hands_up", cam="cu:pip",
    calm=True, card="BRAVE", pic="find5_teddy")
ask(MOLLY, "Say it with Pip, nice and proud. The doctor is my friend!", act="open", cam="host", calm=True,
    card="FRIEND", gap_after=1.8)
say(DOT, "Next time... Bobo has lost his happy! Can we help him find it?", act="stomp", cam="cu:dot", teaser=True)
ask(MOLLY, "Wave goodbye with us! Let's sing our goodbye song!", act="wave", also=everyone("bedtime", "wave"),
    cam="group", gap_after=0.6)
say([MOLLY, PIP, ROSIE, DOT, FIZZ], "Bye bye, bye bye, see you soon! Bye bye, bye bye, sleepy moon!", chant=True,
    act="wave", also=everyone("bedtime", "wave"), cam="group", gap_after=0.6)
say([MOLLY, PIP, ROSIE, DOT, FIZZ], "Bye bye, friends! See you next time!", act="wave",
    also=everyone("bedtime", "wave"), cam="group", endcard="Bye bye!\nSee you next time!", sfx="success")

ep.write()
