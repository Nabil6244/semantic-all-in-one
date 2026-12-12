"""Toddler title 8 - "Head, Shoulders, Knees & Toes" freeze dance (Kids Channel 3 format, about 15 min; the Bobo
episode's teaser promised it). Host Ms Molly; hero Fizz, who loves dancing but can never FREEZE.

Writes find5_ep08_dance.json (script) + find5_ep08_dance_render.json next to this file (cartoon2d/ch3.py).
Places: new Flow art find5e8_*.png. Stickers: musicnote_{red,orange,yellow,green,purple}.png (goal family "musicnote"),
find5_{musicbox,trophy,maracas,headband,shoes}.png. Songs: ACE-Step v1.5 XL (acemusic.ai),
toddler_find5/video08_dance/songs/.

The story: tonight is the Big Freeze Dance Show, but the music box is silent: its five music notes bounced out and
hid. Every stop wakes one body part with a freeze dance, and Fizz practises stopping when the music stops:
  dance studio - HEAD and SHOULDERS: nod and shrug (Head, Shoulders, Knees and Toes song)
  bandstand    - KNEES: bend and bounce; the first freeze dance (Freeze Dance song)
  sprinklers   - TOES: wiggle and tiptoe through the splashes
  setback      - Fizz can't stop dancing and bumps the music box: a note pops out into the ball pit
  softplay     - EYES and EARS: listen for the music, find the note in the ball pit
  barn         - ARMS and HANDS: clap, wave, a barn dance train
  stage        - the whole body: Fizz freezes at last (Wiggle and Freeze song), the trophy
Then bedtime: a calm body scan, a teaser for the zoo episode, goodbye.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ch3 import Episode, MOLLY, NIA, POPPY, TOBI, ROSIE, FIZZ, PIP, DOT  # noqa: E402

BG = "cartoon2d/art/bg/{}.png"
SONGS = "toddler_find5/video08_dance/songs/"
ep = Episode("find5_ep08_dance", goal=("musicnote", 5), music="sunny", hero=FIZZ, giver="find5_musicbox", host=MOLLY,
             learn=["head", "shoulders", "knees", "toes", "eyes", "ears", "freeze"])
ep.place("home", BG.format("find5e8_home"), [MOLLY, FIZZ, ROSIE, DOT, PIP])
ep.place("studio", BG.format("find5e8_studio"), [MOLLY, FIZZ, NIA, POPPY, TOBI])
ep.place("bandstand", BG.format("find5e8_bandstand"), [MOLLY, FIZZ, ROSIE, DOT, PIP])
ep.place("sprinklers", BG.format("find5e8_sprinklers"), [MOLLY, FIZZ, NIA, TOBI])
ep.place("softplay", BG.format("find5e8_softplay"), [MOLLY, FIZZ, TOBI, ROSIE], rides={TOBI: "pit", ROSIE: "pit"})
ep.place("barn", BG.format("find5e8_barn"), [MOLLY, FIZZ, POPPY, DOT, PIP])
ep.place("stage", BG.format("find5e8_stage"), [MOLLY, FIZZ, NIA, ROSIE, TOBI])
ep.place("bedtime", BG.format("find5e8_bedtime"), [MOLLY, FIZZ, ROSIE, DOT, PIP], music="calm")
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


def freeze(place, intro="Dance, dance, dance! And... FREEZE!"):
    """A freeze-dance moment: everybody dances, then holds still on FREEZE (the child at home too)."""
    ask(MOLLY, intro, act="dance", also=everyone(place, "dance"), cam="group", card="FREEZE!", gap_after=1.0)
    say(ep.places[place]["who"], "Freeze!", act="hands_up", also=everyone(place, "hands_up"), cam="group",
        sfx="pop", gap_after=1.6)


# 1 ---------------------------------------------------------------- cold open: the goal, the hero, the problem (home)
say(FIZZ, "Wiggle, wiggle, shake, shake! I love dancing!", act="dance", place="home", cam="cu:fizz", sfx="whoosh",
    pic="find5_musicbox", chapter="Freeze dance day")
say(ROSIE, "Tonight is the Big Freeze Dance Show! But listen. The music box is silent!", act="point", cam="kids",
    pic="find5_musicbox")
say(MOLLY, "Its five music notes bounced out and hid! Let's find all five, so the music can play again!", act="open",
    cam="host", pic="find5_musicbox", goal=True)
say(DOT, "Five notes! Red, orange, yellow, green and purple! One, two, three, four, five!", act="count",
    cam="cu:dot", card="1 2 3 4 5")
ep.want(FIZZ, "I want to win the Freeze Dance Show! I want the golden trophy!", act="cheer", pic="find5_trophy")
ep.want(FIZZ, "But when the music stops, I can't freeze! My tail keeps wiggling! I always lose.", act="wobble",
        face="surprised")
say(MOLLY, "Freezing is tricky, Fizz. We'll practise with every body part, one little step at a time.",
    act="open", cam="host", card="FREEZE")
say([MOLLY, FIZZ, ROSIE, DOT, PIP], "Freeze dance! Let's go!", act="yay", also=everyone("home", "yay"),
    cam="group", title="Freeze\nDance!", fx="confetti", sfx="success", gap_after=1.4)

# 2 ---------------------------------------------------------------- hello song + names
say(MOLLY, "Clap along with our hello song!", act="clap", also=everyone("home", "clap"), cam="group",
    your_turn=True, chapter="Hello song", gap_after=0.4)
say([MOLLY, FIZZ, ROSIE, DOT, PIP], "Hello, hello, wiggle and play! Freeze and dance the whole of the day!",
    chant=True, act="dance", also=everyone("home", "dance"), cam="group")
say(MOLLY, "Hi friends! I'm Ms Molly!", act="wave", cam="host", gap_after=0.4)
say(FIZZ, "I'm Fizz! The wiggliest dancer in town!", act="dance", cam="cu:fizz")
say(ROSIE, "I'm Rosie! I love twirling!", act="spin", cam="kids")
say(PIP, "I'm Pip! I do the froggy hop dance! Ribbit!", act="frog", cam="cu:pip", sfx="boing")
say(DOT, "I'm Dot! I do the dino stomp! Rawr!", act="stomp", cam="cu:dot", sfx="boing")
ask(MOLLY, "Let's warm up! Stretch up high to the sky. Now touch the floor!", act="hands_up",
    also=everyone("home", "hands_up"), cam="group", card="STRETCH", gap_after=1.8)
freeze("home", "Let's try a tiny freeze dance! Wiggle, wiggle... FREEZE!")
say(FIZZ, "Oops! My tail is still wiggling! Wiggle wiggle!", act="giggle", cam="cu:fizz", funny=True, sfx="boing")
say(ROSIE, "I hear a little ding at the dance studio! Let's go!", act="run", cam="kids", sfx="pop")

# 3 ---------------------------------------------------------------- stop 1: dance studio (HEAD and SHOULDERS)
ep.arrive("studio", "The dance studio! Big mirrors and a shiny floor!", "Dance\nStudio!")
ep.stuck(NIA, "The red music note is up on the top of the tall mirror!", pic="musicnote_red", act="point",
         at="back")
say(MOLLY, "Let's wake up our heads! Nod your head yes. Shake your head no.", act="open", cam="host", card="HEAD")
ask(MOLLY, "Now shrug your shoulders up, and down! Up, and down!", act="hands_up",
    also=everyone("studio", "hands_up"), cam="group", card="SHOULDERS", gap_after=1.8)
say(MOLLY, "Let's sing Head, Shoulders, Knees and Toes! Touch each one!", act="clap",
    also=everyone("studio", "clap"), cam="group", chapter="Head shoulders knees and toes", gap_after=0.6)
song("studio", "song_a_head.mp3",
     "Head, shoulders, knees and toes, knees and toes! Head, shoulders, knees and toes, knees and toes! And eyes and "
     "ears and mouth and nose! Head, shoulders, knees and toes, knees and toes! Touch your head, and touch your toes, "
     "wiggle wiggle, there it goes! Touch your ears, and touch your nose, now we freeze! And off it goes! Head, "
     "shoulders, knees and toes, knees and toes!",
     104, word_cards={"head": "HEAD", "shoulders": "SHOULDERS", "knees": "KNEES", "toes": "TOES", "nose": "NOSE"})
say(TOBI, "All that bouncing shook the note loose! Catch it, Fizz!", act="point", cam="group",
    game={"type": "throw", "from": TOBI, "to": FIZZ, "pic": "musicnote_red", "bounces": 1})
found(FIZZ, "A red music note! The first one!", pic="musicnote_red", fx="stars")
say(MOLLY, "One! A red note, from our heads and shoulders!", act="cheer", also=everyone("studio", "cheer"),
    cam="group", card="1", sfx="success")
say(POPPY, "Fizz! In the mirror there are two Fizzes! Double wiggles!", act="giggle", cam="group", funny=True)
ep.waiting("One note back in the music box! Four to go!", act="point")

# 4 ---------------------------------------------------------------- stop 2: park bandstand (KNEES, freeze dance song)
ep.arrive("bandstand", "The park bandstand! A stage for music!", "Band-\nstand!")
ep.stuck(DOT, "The orange note is caught in the bandstand roof! Too high!", pic="musicnote_orange", act="point",
         at="back")
say(MOLLY, "Knees are for bending and bouncing! Bend your knees, and bounce, bounce, bounce!", act="squat",
    cam="host", card="KNEES")
ask(MOLLY, "Bend your knees like a spring. Bounce, bounce! Now jump up high!", act="jump",
    also=everyone("bandstand", "jump"), cam="group", card="BOUNCE", gap_after=1.8)
say(MOLLY, "Time for the Freeze Dance song! When the music stops, you FREEZE!", act="clap",
    also=everyone("bandstand", "clap"), cam="group", chapter="Freeze dance song", gap_after=0.6)
song("bandstand", "song_b_freeze.mp3",
     "Dance, dance, dance around, wiggle wiggle, up and down! When the music stops, you freeze! Freeze like a statue, "
     "if you please! Shake your arms and shake your knees, sway like a tree in the breeze! Spin around and touch the "
     "ground, freeze! Don't make a sound! Dance, dance, dance around, wiggle wiggle, up and down! When the music stops, "
     "you freeze!",
     112, word_cards={"dance": "DANCE", "freeze": "FREEZE!", "knees": "KNEES", "spin": "SPIN"})
ep.tries(FIZZ, "I froze! For one, two... oops, my tail wiggled. But that was longer than before!", act="giggle")
say(PIP, "I'll jump on Dot's back and reach the roof! Hop! Catch, Rosie!", act="frog", cam="group",
    game={"type": "throw", "from": PIP, "to": ROSIE, "pic": "musicnote_orange", "bounces": 1})
found(ROSIE, "An orange music note! The second one!", pic="musicnote_orange", fx="stars")
say(MOLLY, "Two! An orange note, from our bendy bouncy knees!", act="cheer", also=everyone("bandstand", "cheer"),
    cam="group", card="2", sfx="success")

# 5 ---------------------------------------------------------------- stop 3: sprinklers (TOES, tiptoe)
ep.arrive("sprinklers", "The splash garden! Water sprinklers everywhere!", "Splash\nGarden!")
ep.stuck(NIA, "The yellow note is right behind the splashing water jets!", pic="musicnote_yellow", act="point",
         at="back")
say(TOBI, "If we run, we'll slip! Splash!", act="wobble", cam="kids", sfx="boing")
say(MOLLY, "Toes can tiptoe, very quietly and carefully. Wiggle your toes first!", act="open", cam="host",
    card="TOES")
ask(MOLLY, "Wiggle your toes! Now tiptoe, tiptoe, very quiet. Shh!", act="walk", also=everyone("sprinklers", "walk"),
    cam="group", card="TIPTOE", gap_after=1.8)
say(FIZZ, "Tiptoe, tiptoe... splash! A sprinkler got my tail! Ha ha!", act="giggle", cam="cu:fizz", funny=True,
    sfx="pop")
say(NIA, "I tiptoed past the jets! Got it! Catch, Tobi!", act="point", cam="group",
    game={"type": "throw", "from": NIA, "to": TOBI, "pic": "musicnote_yellow", "bounces": 1})
found(TOBI, "A yellow music note! The third one!", pic="musicnote_yellow", fx="stars")
say(MOLLY, "Three! A yellow note, from our tiptoeing toes!", act="cheer", also=everyone("sprinklers", "cheer"),
    cam="group", card="3", sfx="success")
freeze("sprinklers", "Splash dance! Jump in the puddles! Splash, splash... FREEZE!")
say(FIZZ, "Splash, splash, I can't stop! Whoops! Bump!", act="wobble", cam="cu:fizz", sfx="boing")
ep.setback(TOBI, "Oh no! Fizz bumped the music box, and the yellow note popped out again!", lost=True,
           pic="musicnote_yellow", act="hands_up", face="surprised")
ep.setback(NIA, "It bounced all the way to the soft play, into the ball pit!", act="point")
say(FIZZ, "I'm sorry. My wiggles are too wiggly.", act="wobble", cam="cu:fizz")
say(MOLLY, "It's okay, Fizz. Stopping is hard. Let's practise listening. That's the secret of freezing!",
    act="open", cam="host", card="LISTEN")

# 6 ---------------------------------------------------------------- stop 4: soft play (EYES and EARS, ball pit)
ep.arrive("softplay", "The soft play! A big ball pit!", "Soft\nPlay!")
ep.stuck(ROSIE, "There's the yellow note, deep in the ball pit! Only the top is showing!", pic="musicnote_yellow",
         act="point", peek=0.5, mound=(80, 160, 230))
say(MOLLY, "Ears help us listen. Eyes help us look. Point to your ears! Point to your eyes!", act="point",
    cam="host", card="EARS")
ask(MOLLY, "Cup your hands round your ears. Can you hear the music? Shh, listen!", act="open", cam="host",
    card="LISTEN", gap_after=2.0)
say(TOBI, "Into the ball pit! Look with your eyes! Splash in the balls!", act="cheer", cam="group",
    game={"type": "pit", "who": [TOBI, ROSIE], "lines": 8})
say(FIZZ, "I'll listen with my big ears. When the music stops, I'll stop. One, two, three, freeze!", act="think",
    cam="cu:fizz")
ep.tries(FIZZ, "I did it! I froze for a whole count of three! Listening helps!", act="yay")
found(ROSIE, "I see it with my eyes! The yellow note is back! Three again!", pic="musicnote_yellow", fx="stars")
say(MOLLY, "Three again! Our eyes and ears found it!", act="cheer", also=everyone("softplay", "cheer"),
    cam="group", card="3", sfx="success")
ask(MOLLY, "Close your eyes. Now open them! Peekaboo!", act="open", cam="host", card="PEEKABOO", gap_after=1.6)
ep.waiting("Three notes in the music box! Two more to go!", act="point")

# 7 ---------------------------------------------------------------- stop 5: barn (ARMS and HANDS, barn dance train)
ep.arrive("barn", "The big red barn! A barn dance!", "Barn\nDance!")
ep.stuck(POPPY, "The green note is up in the hay loft! Up the wooden ladder!", pic="musicnote_green", act="point",
         at="back")
say(MOLLY, "Arms swing, and hands clap! Clap your hands! Wave your arms!", act="clap", cam="host", card="CLAP")
ask(MOLLY, "Clap high, clap low, clap clap clap! Now wave your arms like a windmill!", act="clap",
    also=everyone("barn", "clap"), cam="group", card="CLAP", gap_after=1.8)
say(DOT, "Barn dance train! Hold on, everybody! Round and round the barn!", act="cheer", cam="group",
    game={"type": "train", "who": [DOT, POPPY, PIP], "lines": 6, "off": True})
chant("barn", "Barn dance song!", "Clap your hands and stamp your feet! Swing your partner to the beat!",
      act="dance", intro_by=POPPY)
say(PIP, "I'll hop up the ladder! Hop, hop! Got it! Catch, Fizz!", act="frog", cam="group",
    game={"type": "throw", "from": PIP, "to": FIZZ, "pic": "musicnote_green", "bounces": 1})
found(FIZZ, "A green music note! The fourth one!", pic="musicnote_green", fx="stars")
say(MOLLY, "Four! A green note, from our clapping hands and swinging arms!", act="cheer",
    also=everyone("barn", "cheer"), cam="group", card="4", sfx="success")
say(DOT, "Moo! I mean, rawr! The cows want to dance too!", act="stomp", cam="cu:dot", funny=True)

# 8 ---------------------------------------------------------------- stop 6: the show stage (whole body, the freeze)
ep.arrive("stage", "The Big Freeze Dance Show! Lights and a red curtain!", "The Big\nShow!", act="walk")
ep.stuck(NIA, "The last note, the purple one, is on top of the golden trophy, way up on the stand!",
         pic="musicnote_purple", act="point", at="back")
say(FIZZ, "This is it. The big show. My tail is nervous.", act="wobble", cam="cu:fizz", face="surprised")
say(MOLLY, "Remember, Fizz. Listen with your ears, and when the music stops, freeze your whole body.",
    act="open", cam="host", card="LISTEN")
say(MOLLY, "Let's sing Wiggle and Freeze! Wiggle every body part!", act="clap", also=everyone("stage", "clap"),
    cam="group", chapter="Wiggle and freeze song", gap_after=0.6)
song("stage", "song_c_wiggle.mp3",
     "Wiggle your head, wiggle your nose, wiggle your knees, and wiggle your toes! Wiggle it all, from top to the "
     "floor, and freeze! And now wiggle some more! Shoulders up and shoulders down, arms go swinging round and round, "
     "listen close, the music stops, freeze like ice! Then hop, hop, hop! Wiggle your head, wiggle your nose, wiggle "
     "your knees, and wiggle your toes!",
     100, word_cards={"head": "HEAD", "nose": "NOSE", "knees": "KNEES", "toes": "TOES", "freeze": "FREEZE!"})
ep.payoff(FIZZ, "I froze! Head, shoulders, knees, toes, and even my tail! Like a statue!", act="hands_up",
          also=everyone("stage", "hands_up"), sfx="success")
say(ROSIE, "Fizz froze the longest! Fizz is the freeze champion!", act="cheer", cam="kids", pic="find5_trophy")
say(TOBI, "And the purple note slid down the trophy! Catch, Nia!", act="point", cam="group",
    game={"type": "throw", "from": TOBI, "to": NIA, "pic": "musicnote_purple", "bounces": 1})
found(NIA, "A purple music note! The fifth one!", pic="musicnote_purple", fx="stars")
say(MOLLY, "Five! The music box is full! Listen... it's playing!", act="cheer", also=everyone("stage", "cheer"),
    cam="group", card="5", sfx="success", fx="confetti")
say(MOLLY, "Fizz, you practised, you listened, and you did it. Here's your golden trophy!", act="cheer", cam="host",
    pic="find5_trophy", card="CHAMPION")
freeze("stage", "One last freeze dance, everybody! Dance, dance, dance... FREEZE!")
say(FIZZ, "Frozen! Look, not one wiggle! Hee hee!", act="giggle", cam="cu:fizz", funny=True)

# 9 ---------------------------------------------------------------- bedtime: calm body scan, goodbye
ep.arrive("bedtime", "Home again. Time to rest our dancing bodies.", "Bedtime!", act="walk")
say(ROSIE, "The music box is playing a lullaby. So soft.", act="giggle", cam="kids", pic="find5_musicbox",
    fx="hearts")
say(MOLLY, "Let's lie still and say goodnight to every body part. Take a big breath in... and out.", act="open",
    cam="host", calm=True, chapter="Quiet time and goodbye", gap_after=1.6)
say(FIZZ, "Goodnight, head. Goodnight, shoulders.", act="hands_up", cam="cu:fizz", calm=True, pic="musicnote_red")
say(DOT, "Goodnight, knees.", act="squat", cam="cu:dot", calm=True, pic="musicnote_orange")
say(ROSIE, "Goodnight, toes. Wiggle, wiggle, still.", act="giggle", cam="kids", calm=True, pic="musicnote_yellow")
say(PIP, "Goodnight, eyes and ears.", act="frog", cam="cu:pip", calm=True, pic="musicnote_yellow")
say(MOLLY, "Goodnight, hands and arms. Clap, clap... and rest.", act="open", cam="host", calm=True,
    pic="musicnote_green")
say(FIZZ, "I listened, and I froze. Practising helps. I'm a freeze champion!", act="yay", cam="cu:fizz", calm=True,
    pic="find5_trophy")
ask(MOLLY, "Touch your head, shoulders, knees and toes, slowly, slowly. Goodnight, body!", act="hands_up",
    cam="host", calm=True, card="GOODNIGHT", gap_after=1.8)
say(DOT, "Next time... hide and seek at the zoo! Lions and elephants! Rawr!", act="stomp", cam="cu:dot",
    teaser=True)
ask(MOLLY, "Wave goodbye with us! Let's sing our goodbye song!", act="wave", also=everyone("bedtime", "wave"),
    cam="group", gap_after=0.6)
say([MOLLY, FIZZ, ROSIE, DOT, PIP], "Bye bye, bye bye, see you soon! Bye bye, bye bye, sleepy moon!", chant=True,
    act="wave", also=everyone("bedtime", "wave"), cam="group", gap_after=0.6)
say([MOLLY, FIZZ, ROSIE, DOT, PIP], "Bye bye, friends! See you next time!", act="wave",
    also=everyone("bedtime", "wave"), cam="group", endcard="Bye bye!\nSee you next time!", sfx="success")

ep.write()
