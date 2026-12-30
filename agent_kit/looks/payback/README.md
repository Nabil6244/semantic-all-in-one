# payback — cartoon neighbour-justice stories ("Rich neighbour flooded my yard, so I built a $140 legal trap")

Learned from a 9-13 min cartoon revenge channel; our own code, hero, colours and names. Bright toon 3D places with ink
outlines, flat cartoon people standing in them who talk with their own voices, tilted yellow stamps, day cards, paper
evidence, and word captions (the spoken word in yellow). Captions and moving mouths are drawn FOR YOU: never draw captions.
Never use the reference channel's hero (white ball head, orange backwards cap, green hoodie) or its characters' names.

## The story shape (measured on the reference)
1. **Payoff first, 5-12 s** (`"payoff": true`): the bad neighbour mid-meltdown, in their own words. Then the hero: who that
   is, what they did, and the tiny price of the fix ("a $25 map, $140 of blocks, an ounce of dye") as `V.priceCards`.
2. "Back up 12 days." A `V.dayCard` for each new day (`"day": "DAY 1"`), 3-6 in a full film.
3. The hero's quiet life (what they stand to lose) -> the damage, with its price -> polite knock, the smug answer ->
   authority takes the wrong side -> **the low point** (the bill, the threat, "a hothead would have...") -> the hero reads
   the rule nobody read (`V.paper`, the line marked as it is read) -> a cheap, legal trap -> the neighbour's ego springs it
   -> officials arrive, the proof, the reversal -> `V.finalBill` line by line -> one calm last joke -> a question to viewers.
4. Plant a line early and pay it back at the end ("water flows downhill"). Every price and rule said is shown.

## Every scene
- **A new shot every 2-5 s.** plan.json needs `shot` (wide|medium|close|insert|top|low|card|cctv), `place`, `who` (the people
  in it), `mood`. Cut to a **close of whoever is speaking** (align prints the speaker of each sentence); a quick reaction shot of
  the other one after a hard line. Never the same shot of the same people twice in a row, never 3 cards in a row.
- **Name the thing -> show the thing**: "a six-inch pipe" is a close insert of that pipe, not a man standing.
- **V.stamp on facts**: 1-4 words, on the spoken word, yellow; `bad: true` (red) for a loss or a threat. About one scene in
  two; never repeat what the caption already says word for word when it is not a fact.
- New person: `V.nameBar` once. Camera is never still: ease `pos`/`look` a little every frame, a push on the key word.
- Weather and light carry the mood: `time: 'rain'` for damage, `'night'` at the kitchen table, `'day'` for the win.

## Build it
`scenes/common.js` first: the cast and the places, once, then the same in every scene:
```js
import { makeSet } from '/agent_kit/looks/payback/set3d.js';
import { LOOKS } from '/agent_kit/looks/payback/actor.js';
export const GUS = { ...LOOKS.hero };                                   // or a new hero for this channel
export const PRESTON = { ...LOOKS.richguy, top: 'robe', color: '#7a2a3a' };
export function yard(time) { const S = makeSet({ time }); S.house({ x: -9, z: -6 }); S.hedge([[0,-7],[0,3]]); return S; }
```
A scene (script only):
```js
import { yard, GUS, PRESTON } from '/@scene/common.js';
const S = yard('day'), at = K.when('hot');
window.renderAt = async (t) => {
  S.render(t, { pos: [K.lerp(-1, 0, t / 3), 1.7, 7], look: [0, 1.3, 0], fov: 34 });
  s.innerHTML = cast(S, t, [{ who: 'Gus', look: GUS, at: [-1.2, 1], pose: 'mug', face: 'smirk' },
                            { who: 'Preston', look: PRESTON, at: [1.2, 1], pose: 'hips', face: 'smug', facing: -1 }]);
  tags.innerHTML = V.stamp(t, at, 'HIS HOT TUB');
};
```
- **Places** `makeSet({ time, ground })`: `house shed barn fence hedge wall tree(kind:'pine') patch road puddle pool hotTub truck
  mailbox pipe pile cord sign room table shelves counter box cyl`; `S.add(group, geometry, S.mat(color), x, y, z)` for
  anything else (S.THREE). Metres; a person is 1.78 tall. Move things with `S.move(obj, {...})`. Close shot of a face:
  camera ~2.2 m away at y 1.5, fov 30, and `blur: 5` in S.render. Keep people clear of the caption line (y 960-1030).
- **Cast** `cast(S, t, [{ who, look, at: [x, z], pose, face, facing, prop, cut, size }])`. `who` must be the script's speaker
  name, or the mouth does not move. poses: stand hips crossed phone mug point shrug handsup headgrab hold think wave
  clipboard smash walk run sit lean show. faces: calm smirk smug happy laugh angry rage shock panic sad worried suspicious
  bored. Change pose/face on words (`t < K.when('nine') ? 'mug' : 'point'`). walk: move `at` ~1.4 m a second. `cut: 1.05`
  hides the body below 1.05 m (in a pool, behind a hedge or counter). Speech over the phone or off screen: `V.bubble`.
- `look` = `{ skin, hair: swept|short|ring|bob|long|bun|curly, hairColor, hat: trucker|cap|beanie|hardhat|ranger, top:
  shirt|polo|hoodie|plaid|puffer|robe|blazer|uniform|hivis|overalls, color, under, pants, shoes, glasses, shades, mustache,
  beard, badge, tie, female, build }`. `look.art = { default, hips, ... }` uses painted transparent PNGs instead.
- **On top**: svg in `tags`: `V.stamp nameBar tag bubble cctv rain steam sparks`. html through `V.over(...)`: `V.dim() + V.paper({...})`,
  `V.receipt V.priceCards V.phone V.finalBill V.dayCard`. A card sits over the dimmed, blurred place it belongs to.

## What must be right in every scene (checked: `check_plan`, then `audit_stills`; render_all refuses to start while a MUST FIX is open)
1. **Cards are never empty.** Text and pictures are there when the card pops in; later words only add rows or a yellow line. A camera phone shows
   the camera picture: `V.phone({ title: 'PORCH CAM', view: '<svg 444x250>', msgs })`. Homemade cards use `class="card"` so they are checked too.
2. **Extras fit the moment.** `crowd(6, { role: 'linen', mood: 'disaster', at: [3, 2], seed: 2 })` inside cast(): roles guest, linen (white party), valet,
   worker, police, neighbor; moods party, cheer, calm, annoyed, shocked, panic, filming, disaster, sneaky, working, sad. New `seed` = new people.
   Never show the cheering set in a disaster, and never use guests as workers. Painted extras: one `"group": true` sheet per mood (`a_happy`, `a_shock`).
3. **Faces fit the line.** plan.json gives every scene with people a `mood`: calm|funny|smug|tense|angry|disaster|sad|win. A line about someone who died is `sad`: calm,
   sad or worried faces, no smile, no smirk, no wave. Paint the sad and worried faces the story needs (`stand_sad`, `mug_sad_talk`).
4. **Things in front cover people.** cast() does this by itself with S: stand people at their real `at`, never inside a thing, never behind a truck. A driver is IN the
   cab: `{ who, look, at: [0, 0], in: truck, elbow: true }` filmed from the side. `S.garage({ open: 0 })` hides the car inside; when the line says locked, the door is shut.
5. **Ready parts at real size** (metres): `S.car({ kind: 'sedan|suv|van|pickup', color, text })`, `S.bigTruck({ kind: 'flatbed|claw|dump|garbage|tow|box' })` (a car on a flatbed:
   `S.car({ parent: truck, x: -1.6, y: truck.deck })`), `S.garage deck ladder flowers gravel cone velvetRope freezer`. Black paint is drawn as charcoal by itself. Use
   round shapes for plants and stones, never cones or spikes.
6. **A bill stays up while it is read.** One card scene (`"shot": "card", "hero": true`, up to 18 s, a hook per row) from the first amount to the total:
   `V.finalBill({ title, rows, total, ...V.rowsSaid(t, rows, total) })`, or two sides: `V.splitBill({ left: {...}, right: {...} })`. Each row lights up on its own amount.
   A card asked for in the script (`[SPLIT-SCREEN RECEIPT]`) is never skipped.
7. **Hard words.** `@say` ... `@end` at the top of the script (`Vale = vail`) changes only what the voice reads, never the captions. Prices, times, HOA, GPS, 4K, G-Wagon, § are done.

## Script and voices
`Name: line` gives a line to a person; a line without a name is the narrator (the hero). Voices are free and different per
person; `@cast ... @end` at the top picks them (`Preston = roger, rate +6%`). A voice is a name from `agent_kit/voices.py`, a voice
saved in the Voiceover tab, or an audio file (10-20 s of one person, with permission). They are read by Chatterbox on this computer
(natural acting); without it, by the flatter online voices. `[laugh] [chuckle] [sigh] [gasp] [groan]` inside a line are acted.
Never level a voice line by line with loudnorm: one steady gain per person. `[DAY 1]` in square brackets is never spoken. Write
prices as digits ($412). Officials, companies, laws and people are invented: never use a real person, and say in the video's
description that it is a fictional story and not legal advice.

## Sound
Automatic (`sound.json`). Effects every 3-5 s: `whoosh` (new place), `tick` (stamps, name bars), `paper` (letters, receipts),
`hit` (the big reveal, day cards).

## Painted cast (Flow pictures; use the `paint_cast` tool)
Flow paints each person as pose sheets, four poses in one picture, so the face and clothes stay the same.
1. After `plan.json`, list the pose and face every shot needs, and write `cast_art.json` (format in step 2).
   Names are `<pose>_<face>`; add `_talk` for the mouth-open twin of any pose the person speaks in. First pose of every sheet = plain
   standing, arms down: it sets the size. Someone who wears green gets `"key": "magenta"`. Four small parts in one sheet: `"group": true`.
2. One sample first: `paint_cast(project, only=<name>, sample=true)`. Open the check sheet. Then `paint_cast(project)` for everyone.
   `cast_art.json`: `{"dana": {"key": "green", "look": "age, build, hair, clothes, colours", "sheets": [[["stand_calm", "standing, arms
   down, calm closed mouth"], ["stand_calm_talk", "the same pose, mouth open talking"], ... 4 poses], ... more sheets]}}`
3. In `common.js`: `import { ART } from '/@scene/cast/art.js'`, then `look: { ...LOOKS.hero, art: ART.gus }`. Props are painted in, so pass no `prop`.
Mouths switch between the pose and its `_talk` twin on that person's own words; walk = `walk_a`, `walk_b`, `walk_c`. A pose nobody painted
falls back to the closest painted one. Painted sheets are kept in `<project>/cast/` and never painted twice. If Flow is busy with another
job, nothing is sent. Never copy a character from a real channel or show.

**Steady picture (owner's rule, 2026-12-24).** Never zoom, bump or shake the whole picture on a word: one slow 3D camera
move per shot is the only camera motion. Talking moves the mouth, not the body. Bring energy with cuts, stamps, new poses
and the lit caption word. The still check refuses a scene that transforms the page body.
