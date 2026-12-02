# small_print — the full story behind a claim, told on old paper ("Why does Russia want Crimea so badly?")

A long-form history explainer (15-25 minutes) told in ACTS on aged paper: simple flat cartoon people act out each line
in a painted place (a Viking on a fjord, Catherine the Great in her palace, a coal miner by the spoil heaps, a
diplomat at a desk), old documents with a wax seal and ONE highlighted line (the small print), pinned handwritten
notes, index cards, typewriter words, big numbers, thin timelines, and vintage pastel maps with a compass rose. Warm
sepia grade, grain and a brown vignette on everything. Learned from studying all 3 videos of a history channel
(20-23 minutes each); our own code and drawings.

## THE HARD RULE: the narration draws the picture. No ready pictures, no repeats.
There are **no templates in this pack**. `sp.js` (`S`) gives parts (places, papers, notes, cards, maps), the cast
comes from `person()` (history_toon's person.js with `skin`), and `H` (history_toon props) adds more set pieces. Every
scene is a **new picture built for its own sentence**:
1. Underline the concrete things the line names: the person, the place, the year, the document, the number, the act.
2. Draw THOSE, literally: "In 1795 Catherine signed a decree for a foundry by the Lugan River" → `S.decree({title:
   'Decree', year: '1795', line: '...a foundry by the Lugan River...'})`, then Catherine in her `S.palace` holding it.
   "Greeks came, Germans came, then Ukrainians in their thousands" → three `S.cards`, one landing on each word.
3. Write it in plan.json `draw`, in the line's own words. `check_plan` refuses (same rules as geo_brief): no `draw`
   or a draw unrelated to its line, nearly the same picture twice anywhere, `tpl`, pictures over 7 s, the same main
   setting (palace, parliament, decree, the same map...) twice in a row or in more than ~13 % of the scenes, and
   copied scene code. There is no photo rule here: everything is drawn.

## The first 45-60 seconds: the cold open (highest retention; follow it exactly)
Measured on all 3 reference videos: they never start with a title, a greeting or Act 1. They start in the middle:
1. **0-3 s: one precise, dated moment, drawn moving.** "On the 17th of November 2026, a piece of a bridge fell into
   the sea" (the arch drops on screen, `dateTag('Kerch Strait · 17 Nov 2026')`), or one startling contrast ("Greenland
   is about 50 times bigger than Denmark"). The first picture is moving within half a second.
2. **3-30 s: stack 4-6 hard facts, one picture each** (a number, a size, a distance, a price, a population):
   `S.stat`, a map with the place glowing, a size comparison (Texas laid over Alaska), a price on a warrant.
3. **The stakes today**: one power quote or demand on a paper slip (`S.quote`), the present-day conflict.
4. **The paradox**, then **the title question spoken and shown** (a pinned note or `S.line`) by about 30-60 s.
5. **Right after it: the roadmap and the open loops.** A thin `S.timeline` of the years ahead (1783 · 1854 · 1941 ·
   2014 · 2026), and/or the myth-bust + teasers: "Most people think… None of that is right. The real answer is in the
   small print: a war just lost, a navy it could not beat, one line nobody read twice." Pin each teaser as its own
   note on its word. **Every teaser is an open loop that the video pays off later** (plan.json `story.loops`).
6. **Only then `S.act(1, …)`.** A short subscribe ask, if any, only after the hook has landed (after ~20 s), 1-2 lines.
Pace stays about one picture per 4 s (never over 4.5 s in the opening) and every opening picture has 2+ hooks on its
words. If the script itself opens slowly (a greeting, background first, Act 1 in the first 40 s, fewer than 4 hard
facts), rewrite its opening in this shape before planning, and tell the owner.

plan.json `story` for this look also has `"question_at"` (seconds) and `"loops": [{"tease": "a war just lost",
"tease_at": 41.2, "payoff_at": 63.0}]`. `check_plan` refuses: an act card before 40 s, a first scene with no date,
number or name in its line, the question later than 65 s, fewer than 2 loops teased in the first 75 s, a loop with no
payoff (or paid off before its tease), fewer than 4 hard facts (numbers, dates, names) spoken in the first 45 s, and an
opening picture over 4.5 s.

## The cast: every video designs its own
- One recurring **narrator character** (a plain figure in a red jacket) who opens the video, reacts ("Which
  world?", "Stuck."), shrugs and points, so the viewer has a guide. Keep his look the same all video.
- Every historical person gets an **outfit for their era and role**, written once in `scenes/common.js`
  (`export const CATHERINE = { outfit: {...OUTFITS.noble, coat: '#f0ece2'}, skin: P.skin }`): crown and sash for
  monarchs, hard hat for miners, helmets for soldiers, dark suits and glasses for diplomats, a Viking helmet and red
  beard for Erik. Real skin tones: `skin: P.skin` (or `P.skinDark` with `skinShade: P.skinDarkShade`).
- Faces carry the story: `face: 'worried' | 'angry' | 'smug' | 'sad' | 'determined'`, poses `point`, `shrug`,
  `armsup`, `hold`, `wave`, `think` on the spoken words (`personAt` keys).

## The picture kinds (mix them; the same main setting never twice in a row)
1. **Acted scenes (~45 %)**: a person in a place from `S` (sky, mountains, fjord, field, ice, nightSky, water,
   palace, parliament, study, court, village, blocks, factory, heaps, hut, ruins, forest, trench, sailShip, warship,
   flagPole, fire, smoke) plus `H` pieces. A black `S.dateTag('Saint Petersburg · 1795')` top-left when the time or
   place changes. A pinned `S.note()` for the one-line thought ("Back to Denmark.", "VOID.", "Russian citizen").
2. **Vintage maps (~20 %)**: the `map` tool with `fill="Russia, Ukraine, Crimea"` → `S.vmap(svg, {fills: {f_russia:
   P.mapTan, f_ukraine: P.mapYellow, f_crimea: P.mapPink}})`, `S.compass()`, `S.mapLabel` for empires and seas
   (italic for seas), `S.dot` + handwriting for towns, thin red `S.route` lines for invasions and claims,
   `S.regionPart` when only part of a region is held. Give the `map` tool a box about 16:9 on screen (in Mercator, the
   east-west span about 1.8x the north-south span times 1/cos(latitude)), or the land ends in straight edges at the sides.
3. **Papers (~15 %)**: `S.decree` (treaties, decrees, leases: the small print is the ONE highlighted line), `S.letter`,
   `S.quote` (typed on a slip, key words highlighted, who said it under).
4. **Paper cards (~20 %)**: `S.cards` (three ideas), `S.stat` (626,500), `S.typeWord` (a typewriter word; with
   `S.panel` for a contrast "Ukraine | Loyal"), `S.timeline` (1944 · 1989 · 1990s), `S.line` (one short sentence alone,
   rare), `S.act(n, title, sub)` at each act.

## Structure and pace (measured on the reference)
- **Acts**: 4-5 acts in a 20-minute video, each opened by `S.act(n, 'The vote and the war', '1991 to 2021')`. The cold
  open (above) ends on the question and the teasers; the last line pays it off with the clause, letter or vote nobody noticed: the small print.
- **A new picture every ~4 s** (quartiles 3-6 s), and the hard cuts are hidden: each scene fades in from paper over
  0.35 s (`cam.style.opacity = S.enter(t)`), so it feels like one continuous drawing. Inside a scene something new
  arrives on its spoken word about every 2 s.
- Slow camera: a gentle push or drift (`K.drift`), never shaky.

## Type
`SP Head` (tall condensed caps) for act titles, numbers and card words; `SP Hand` (handwriting) for notes and map
towns; `SP Serif` for document titles; `SP Type` (typewriter) for typed lines and quotes; `SP Sans` small spaced caps
for kickers. 1-6 words on screen; never write out the narration.

## Building blocks
`S.defs()` first in every `<svg>`; most parts take `k` (0..1) to rise, pop, type or draw on, so feed them
`K.prog(t, K.when('word'), 0.5)`. Place and scale anything with `S.at(svg, x, y, scale, rot)`. Put `dateTag`s in
`svg#tags` (outside the camera). People: `person(t, {outfit, face, pose, x, y, scale, skin: P.skin, talking})`.
Something no part has (a church, a printing press, an igloo, a border post)? **Draw it** in the same flat outlined style
(ink outline 3-4 px, flat fill, one shade) instead of swapping in an unrelated part.

## Sound
Automatic (`sound.json`): a warm, quiet documentary bed (`sound/bed.opus`, `make_bed.py`) and soft effects. Pass
`whoosh` (a new picture or map move), `tick` (cards, dots, notes), `paper` (a document lands), `hit` (a seal or a big
number). Do not pass `music`.
