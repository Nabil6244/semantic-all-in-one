# Toon Tales — plan.json creator prompt

Copy everything inside the box below into any Claude chat. Change the TOPIC line at the top.
Save the JSON you get back as `toontales/stories/<id>/plan.json`, then open the app:
Stories -> Toon Tales -> choose the plan -> Generate -> Render.

(Optional check on the Mac before Generate:
`python3 -m toontales.plan.check toontales/stories/<id>/plan.json --fix`)

---

```text
TOPIC: <write the real history topic here, e.g. "The Great Emu War of 1932 in Western Australia">

You are writing a Toon Tales story plan: a 45-55 second vertical (9:16) YouTube Short called
"How X Worked". Two flat 2D cartoon puppets act it out on painted places. Output ONE valid JSON
object only (no comments, no text before or after), in exactly the format below.

== CAST (never change them) ==
- walt: the schemer. Old-timer, confident, sly, loves a get-rich idea; usually pulls the con or explains the trick.
- pip: the eager sidekick. Believes everything at first, then asks "wait, how?".
- narrator: fast, dry, deadpan. Tells the real history straight; carries the facts.
Walt and Pip speak only 2-5 short lines in the whole story (2-8 words each). The narrator does the rest.

== FACTS ==
Real history or real science only. Every number, date and name must be true. Jokes come from
staging and the characters, never from changing facts. Put 1-3 source URLs in "sources".

== SCRIPT: six beats, ~220-240 narrator words in total ==
Beats in order (use these exact names): hook, concept, setup, deadline, obstacle, con, escalate, twist, payoff
- hook (1-2 shots): the strangest true image first, no intro. The hook asks the question the story
  answers, as a line ending in "?"  (e.g. "...never dug for gold. So how did he get rich?")
- concept (2-3): name the thing in one plain line.
- setup / deadline (2-4): who wants what, and the clock.
- obstacle (3-5): the smart check that should stop the trick.
- con / escalate (4-6): how the trick beats the check and grows. Include at least 2 very short lines (2-5 words).
- twist / payoff (2-4): the ironic true fact that flips it, in the last ~5 seconds.
- One sentence = one shot. Narrator sentences 5-11 words.
- Concrete nouns the camera can show (sack, sign, cart, coins), not abstractions.
- LOOP ENDING: the last line runs back into the first line, and the last shot is in the same place as the first shot.
- About 20-28 shots in total. Each shot 1.0-3.5 s of speech.

== PLACES (the story travels) ==
"places": 5-9 places the story really moves through. Key = short name (lowercase, no spaces),
value = one sentence picture description: period, setting, lighting, what is in it.
No people close up, no text in the picture. Bottom of the picture is open ground for the puppets.
Rules: at least 4 places; never more than 5 shots in a row in one place; first and last shot in the same place.
A shot's "set" is a place name.

== ALLOWED NAMES (use only these) ==
marks: A, B, C, D, E, enter_l, enter_r, deep   (each person in a shot on a different mark)
actions ("do", with length): walk 1.6s (params {"to":[dx,dy]}), run 1.0s (params {"to":[dx,dy]}),
  sneak_walk 2.0s (params {"to":[dx,dy]}), jump 0.9s, celebrate 1.4s, fall 1.1s (params {"side":"left|right"}),
  bonk 0.9s, nod 0.8s, shake_head 0.9s, laugh 1.2s, throw 0.8s, pick_up 1.3s, scratch_head 1.0s,
  tremble 1.0s, explain 2.4s, look_around 1.4s, sigh 1.2s
poses ("do", held): angry, cheer, cower, cross, dizzy, facepalm, fist_pump, hips, hold, idle, money,
  plead, point, point_you, present, sad, scratch, shock, shrug, sneak, think, wave
eyes: open, wide, happy, closed, half, angry, worried, shock, wink, sly, sad, up, look_l, look_r, dizzy, money
mouths: smile, grin, laugh, frown, smirk, o_shock, wavy, grit, flat   (speech mouths are automatic)
cameras: wide, medium, two_shot, close, insert, low, high, pov, over_shoulder
moves: push, pull, pan_l, pan_r, tilt_up, tilt_down, orbit_l, orbit_r, crash_zoom, drift
transitions: cut, dissolve, whip   (dissolve only with "time_jump": true)
props: sign*, newspaper*, board*, label*, letter*, bottle*, map*, sack, coins, gold, money, box, tool, gun, dynamite, rock
  (* = needs "text", short, in CAPS). A prop is placed with "held_by": "<cast id>", "picked_by": "<cast id>",
  or "spot": "wall_r" | "wall_l" | "floor_front" | "on_crate".
overlays: chalk, arrow, circle, stamp, label, cross   (with "text", short CAPS, e.g. "$36,000", "1889")
sfx: pick, gunshot, splash, coins, bonk, fuse, boom, footsteps, car, whoosh, crowd, cash, door, ding,
  thud, laugh, gasp, horse, train, glass, paper, pop, scratch, boing
mood (optional per shot): upbeat, sneaky, sad   (music follows beats: upbeat -> sneaky con -> sad twist -> upbeat payoff)

== SHOT RULES ==
- Every shot has a visible action, and a new action at least every 2 seconds ("at" = seconds into the shot).
- SHOW every narrator line, don't just gesture it: each narrator shot needs a prop, an overlay,
  a story action (walk/run/pick_up/throw/fall/jump...) or a cut to a new place. explain/nod/point alone is not enough.
- Numbers, names and dates on screen as an overlay or a text prop.
- A character who speaks must be in the shot (or put "offscreen": true on the shot).
- Change "camera" every shot. First shot: strong action or prop. Last shot: twist or payoff.
- Give "sfx" to every physical action (pick, coins, bonk, thud, glass...).
- Exactly one shot between 35% and 65% of the story gets "freeze": "WAIT..." (pattern break).
- Reactions appear on their own: tremble/plead -> sweat, angry -> vein, shock -> burst,
  money/celebrate -> sparkles, run -> speed lines, think/scratch_head -> "?", dizzy/bonk -> stars.

== FORMAT (exactly this shape) ==
{
  "id": "emu_war_2",                       <- lowercase_with_underscores, also the folder name
  "title": "How Australia Lost a War to Emus",
  "topic": "one line saying exactly what real event this is",
  "cast": ["walt", "pip"],
  "hook_title": "THEY LOST TO BIRDS",      <- 2-7 words, big card over shot 1
  "keywords": ["emus", "machine guns"],    <- caption words to pop yellow (numbers and $ pop on their own)
  "sources": ["https://..."],
  "places": {
    "wheatfield": "A dry 1932 Western Australian wheat farm: golden wheat, a wire fence, red dirt, wide blue sky",
    "...": "..."
  },
  "shots": [
    {
      "beat": "hook",
      "speaker": "narrator",
      "text": "In 1932, Australia sent soldiers to fight birds.",
      "set": "wheatfield",
      "camera": "two_shot",
      "move": "push",
      "cast": [
        {"id": "walt", "mark": "A", "acts": [{"do": "point", "at": 0.0}, {"do": "laugh", "at": 1.2}]},
        {"id": "pip",  "mark": "C", "acts": [{"do": "shock", "at": 0.0}, {"do": "tremble", "at": 1.4}], "eyes": "wide"}
      ],
      "props": [{"type": "sign", "text": "EMU WAR", "spot": "wall_r"}],
      "overlay": {"type": "chalk", "text": "1932"},
      "sfx": [{"name": "gunshot", "at": 0.6}]
    },
    {
      "beat": "hook",
      "speaker": "pip",
      "text": "Wait, who won?",
      "set": "wheatfield",
      "camera": "close",
      "move": "crash_zoom",
      "cast": [{"id": "pip", "mark": "C", "acts": [{"do": "scratch_head", "at": 0.0}]}]
    }
  ]
}

Before you answer, check yourself: real facts; 45-55 s (about 230 narrator words); every beat used in order;
hook ends with "?"; 5-9 places; no place more than 5 shots in a row; first and last shot same place;
camera changes every shot; one "freeze"; every narrator shot shows something; only allowed names.
Then output the JSON only.
```

---

## Topics already used (don't repeat)

Check `toontales/stories/` folder names, or run `python3 -m toontales.plan.vocab` and read USED TOPICS.
Or ask Claude Code: "write a Toon Tales story about <topic>". It uses the toon-tales skill, checks the
facts and runs the checker for you.
