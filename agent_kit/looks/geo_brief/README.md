# geo_brief — geopolitics / war news analysis ("Why Russia wants the Donbas so badly", "Crimea just went dark")

A dark navy night where **every sentence is drawn as its own flat picture** (the bridge losing its span, the tanker,
the fuel pump stuck at 20 litres, the Kremlin at night, the factory going dark, the map with the road being cut), and
near-black briefing cards for people, quotes, documents and numbers. Learned from studying 10 videos of a geopolitics
news-analysis channel (13-21 minutes each); our own code, colours and parts.

## THE HARD RULE: the narration draws the picture. No ready pictures, no repeats.
There are **no templates in this pack**. `brief.js` gives you *parts* (a bridge, a truck, a flag, a calendar, a stamp, a
map, 48 line icons...). Every scene is a **new picture built for its own sentence**. For every scene:
1. Read its words. Underline the concrete things: the place, the object, the number, the person, the action, the time.
2. Draw THOSE, literally, first: "a small river called Mius" → a calendar of the attacks + the river; "Neptune missiles
   struck the railway side of the bridge" → THE bridge with a rail deck, two glowing missile trails hitting it, a
   blast on the rail side. Then the meaning on top (a stamp, a number, a chip, a coloured word).
3. Write in plan.json what you drew in the narration's own words: `"draw": "arch bridge at night, two Neptune missile
   trails hit the railway deck, fire on the rail side"`.

`check_plan` refuses a geo_brief plan when:
- a graphic scene has no `draw`, or its `draw` shares no word with what is said over it (±1 s): a picture that is not
  about its line;
- two scenes anywhere in the video have nearly the same `draw` (the same picture again);
- a scene uses `tpl` (there are no templates here: draw it);
- scenes are longer than 7 s (one picture per idea: a long sentence gets two pictures) or the average is not 3-5.5 s;
- the same main drawing (the bridge from the side, the Kremlin, the same map, a calendar...) is in two scenes in a row,
  or in more than ~13 % of the scenes: when the whole video is about one thing, show it in its other views
  (`bridge(..., {view: 'low'})` from the water, `{view: 'top'}` from above), in real photos, on the map, close up;
- real photos/footage are under 10 % of the runtime (or fewer than one per 30 s).
`audit_stills` then shows every still: if two scenes look alike, or a scene shows nothing its sentence names, redo it.

Ideas seen in the study (**examples of the thinking, NOT a menu to repeat**; your script names other things, draw those):
| the line says | the picture |
|---|---|
| "petrol is limited to 20 litres" | a pump `readout('20.00', {label: 'LITRES'})` + `stamp('LIMIT · 20 L')` |
| "black-market petrol, up to 450 roubles" | a red price `readout('UP TO 450 ₽')` |
| "Crimea behaves like an island" | Crimea on the map, outlined in blue glow, `head('behaves like an island', {hl: ['island']})` |
| "the lights went out across the peninsula" | the night map of Crimea with lit town dots, then the dots going dark (`lit` falling) |
| "dozens of factories" | `iconGrid(..., 'factory', {cols: 7, rows: 5})` filling in |
| "four attacks in ten days" | `calendar` with the attack days X'd + `bigNum` 4 / 10 / 1 stacked beside it |
| "trucks were attacked on the road" | `road` in perspective, `truck`s on it, chips SLOW · EXPENSIVE · DANGEROUS |
| "the bridge's middle span fell" | `bridge(..., {broken: k})`: the span tilts and drops on the word "fell" |
| "the Kremlin says…" | `kremlin()` at night with the moon, kicker MOSCOW'S POSITION |
| "the governor said" | a faceless `person()` bust + `nameTag(name, role)`; a real photo card the first time a person is named |
| "the report says… 'unlikely'" | `doc({source: 'OSW ANALYSIS', title: '…', hl: ['unlikely']})`, sliding in, slightly rotated |
| "repairs could take a year or longer" | `bar`s on an `axis` of months: a short blue one, a long striped red one |
| "it is 650 km behind the front" | a distance `axis` in km, a red front line at 0, the place's pin far right |
| "missiles crossed into Polish airspace for 34 seconds" | `timer({value: '0:34', label: 'IN POLISH AIRSPACE'})` |
| "Trump, Putin and Xi at one table" | three `portrait`s linked with `link()` and "=" signs, or a `table` with their flags |
| "ships tracked off Finland" | dark map of the Gulf of Finland, a blue route, a red curved `arrow` to the hit ship |

## Pace (measured on the reference)
- Median shot 4.1 s (quartiles 2.7-10 s). Videos made of drawn places cut every ~3.5 s; card videos keep one dark
  canvas for longer but **change what is on it on every key word**. So: **one sentence or clause = one picture, 2.5-7 s**
  (average 3-5.5 s), and inside it something new on a spoken word about every 2 s (`hooks` with `K.when`).
- The main picture is there in the first 0.5 s (never a blank frame waiting for a word); reveals land ON their word.

## The four kinds of picture (mix them; never the same kind three times in a row)
1. **Drawn places at night (~35 %)**: `night({sky, moon})` + places and things: skylines (`lit` for power on/off),
   government buildings with flags, the Kremlin, factories with smoke, mines, pylons, bridges, roads with trucks, ships
   on `water`, planes, drones, missile `trail`s, `fire`/`smoke`/`blast`, crowds, soldiers, a negotiation `table`.
   Light is the drama: lit windows, a glow on the horizon (`sky: 'dusk'`), a moon, fog for the day (`sky: 'fog'`).
   A top-left `kicker(title, sub)` on these ("— KERCH STRAIT FERRIES", "— 19 NOVEMBER / NEPTUNE MISSILES").
2. **Dark maps (~25 %)**: the `map` tool with `fill="Russia, Ukraine, Crimea"` → `B.map(svg, {colors: {f_russia: P.enemy,
   f_ukraine: P.ally}, glow: ['f_crimea']})`. The place the sentence is about glows amber; the aggressor's / occupied land
   is maroon, the defender blue, water near-black. **Only the part really held** is coloured: when a front line cuts a
   region, colour it with `B.regionPart(M, 'f_kherson', frontPts, {fill: P.occupied})`, never the whole region. Routes glow amber (`route`), attacks are red `arrow`s, hits are
   `strike` marks and `pulse` rings, places are `pin`s with dark CAPS tags, dates are `stamp`s on the map. The camera
   pushes to the place named (`B.mapCam`).
3. **Briefing cards (~30 %)** on `hud()` (near-black with soft amber/blue glows): photo cards of people with flag, name
   and role; round portraits linked to each other; `doc` paper cards (reports, warrants, readouts) with the key words
   in red; `quote`s in serif; `iconTile` rows for lists ("ENERGY BRIDGE · POWER PLANTS · CRIMEAN BRIDGE"); `bigNum`,
   `readout`, `timer`, `gauge`, `bar` + `axis`, `timeline`, `calendar`, `tearDate`, `dotField` (1,118 vs 1,061), `iconGrid`.
   Headlines: `head('the year got worse', {hl: ['worse'], hlColor: P.red, k})`: tall caps, ONE coloured word. The whole
   line is on screen at once (never word by word); the key word turns colour when k reaches 1, so time k to end on it.
4. **Footage and photos (~10-15 %)**: real photos of the person, ship, bridge or place named (find kind=wiki/photo with
   THAT name), darkened (`grade=geo_brief`) inside a card or full frame with an overlay: an `iconTile` row, chips, a
   name tag. Never bare, never generic war footage for a specific claim.

## People, countries, colour
- The first time a person is named: a real photo (`find(kind='wiki', query='<full name>')`) in a `photoCard` with
  name, role and flag. Later: their portrait again, or a faceless `person()` bust with a `nameTag`.
- Every country named gets its `flag` (codes in brief.js) on its card, its seat, its map label or its pole.
- Amber = the thing this sentence is about. Red = attacks, damage, the bad number. Blue = water, allies, the calm
  number. Green only for "it worked / it's safe". One amber thing per frame.

## Type
- Tall condensed caps (`GB Head`) for headlines, names and numbers; small spaced CAPS for kickers and tags (`GB Sans`);
  serif (`GB Serif`) only for quotes and paper documents; mono (`GB Mono`) for readouts.
- Never write out the sentence being spoken. 1-6 words on screen, the key spoken word coloured. Quotes only when the
  narration quotes someone.

## Building blocks (`B` = brief.js, `P` = palette.js; both imported for you in short scene files)
`B.defs()` first in every `<svg>` (glows, hatch, stripes). Every part is an SVG string in frame pixels; most take `k`
(0..1) to draw on / pop / rise, so feed them `K.prog(t, K.when('word'), 0.6)`. Place and scale any part with
`B.at(svg, x, y, scale, rot)`. Put kickers and tags in `svg#tags` (outside the camera) so a camera push never cuts them.
- grounds `night hud glowSpot water groundBand starsField moon`
- type `kicker head sub chip readout stamp quote nameTag bigNum text`
- places `skyline building govBuilding kremlin factory mine pylons hangar defenceLine tower`
- things `bridge road truck train ship seaDrone barge crane plane missile trail drone tank soldier person crowd table flag flagPole fire smoke blast searchlight starShape`
- info `icon iconTile iconGrid dotField calendar tearDate timer gauge bar axis timeline doc photoCard portrait link hub`
- maps `map regionPart mapCam route front zone arrow pin placeTag pulse strike`
- depth `layers(t, dur, [[sky, 0.1], [water, 0.4], [bridge, 0.7], [boat, 1]])`: every drawn place moves in depth
- helpers `draw pop rise fade at wrap`; `B.ICONS` lists the 48 icon names.
- Something the parts do not have (a power plant, a pipeline, a tunnel, a submarine, a grain silo)? **Draw it** in SVG
  in the same flat style (dark silhouette shapes, one amber or red accent, soft glow). Never swap in an unrelated part.

## Camera and motion
- Always moving, in depth: drawn places are built in `B.layers` (sky far, water and bridge middle, boats/trucks near)
  so they slide at different speeds; plus a slow push (1.0 → 1.08), `mapCam` pushes on maps, cards rise in with a small
  stagger. Hooks on spoken words: `pop`, `rise`, `stamp` (slams), `draw` (routes, arrows), `blast`/`K.shake` on hits,
  counters counting up to land on their word. Flash is rare (one per 30 s).

## Sound
Automatic (`sound.json`): `join` lays this look's own tense, quiet news bed (`sound/bed.opus`, made by `make_bed.py`)
and light ambience (sea under ships and bridges, wind under night places). Pass only these effects, about one every
3-5 s: `whoosh` (card or camera move), `tick` (pins, chips, counters), `paper` (a document lands), `hit` (a stamp,
a strike, a big number). They are levelled for you. Do not pass `music`.
