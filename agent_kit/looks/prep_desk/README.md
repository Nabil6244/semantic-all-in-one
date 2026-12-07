# prep_desk — how to make a white UK emergency-prep explainer

Power cuts, grid failure, blackouts, floods, food shortages, UK winters, cheap survival food, off-grid homes, "what
happens after X days", safest places, nuclear/WW3 first 72 hours, forgotten skills British grandparents knew. Calm,
practical, British: useful advice on being a bit more prepared. **The look is money_desk exactly**: pure white screen,
the same suited cartoon host with a mustache, big bold objects with thick navy outlines, red for what matters. Prices in
**£**. Everything is drawn in SVG, no footage.

## THE HARD RULE: the script draws the picture
- Read each sentence, list every concrete thing it names (torch, candles, tins, water, fridge, pylon, street, day 3,
  £100, Aldi, the loft, the neighbour) and draw exactly that, new, for that sentence. "On day three the tap water stops"
  → the tap, the last drip, a red "DAY 3" tile flipping in. The next sentence gets its own new picture.
- plan.json: every graphic has `draw` = what this scene draws, in its line's own words. check_plan refuses repeats and
  pictures that share nothing with their line. There are NO templates: md.js + prep.js give parts; you compose the scene.
- Every number said is shown (counting up: £100, 72 hours, 30 days, 3 litres), every place/thing named is on screen
  within 0.5 s of its word.

## Building blocks
| file | what it gives you |
|---|---|
| `look.css` | white page, Outfit ExtraBold font (`.title .label .accent`) |
| `palette.js` | `P`: money_desk colours + glow, flame, water, tin, khaki, brick, slate, night, ice, soil, ukRed, ukBlue |
| `host.js` | `host`, `hostAt`, `OUTFITS` — the money_desk host (draws £), extra people, extra hand items |
| `../money_desk/md.js` | `M`: cards, money_desk objects, charts and motion — read `agent_kit/looks/money_desk/README.md` for them |
| `prep.js` | `R`: the prep objects below |

### The host
Everything in money_desk's README applies (poses, faces, marks, `hostAt` on spoken words, close-ups, never the same
pose + side twice in a row, in about half the scenes). Extra hand items: `torch`, `candle`, `radio`, `tin`, `water`
(plus cash/card/phone/coin/bag/magnifier/key/pointer/calculator/receipt). Extra people: `OUTFITS.neighbour`, `mum`,
`grandad`, `gran` (for the "British grandparents knew" stories), `soldier`, `warden` (hi-vis).

### Prep parts (`prep.js`, all return SVG strings; bottom centre x,y unless noted)
- **Power:** `terrace(x,y,{n, dark, lit, snow, flood, t})` (UK terraced houses; `dark` 0..1 puts the windows out one by
  one, `lit` = one candle-lit window), `pylon(x,y,{off, fall, t})` (sparks then dead wires), `spark(x,y,t)`,
  `socket(x,y,{dead})` (red X draws on), `bulb(x,y,{on, t})` (hangs from y), `meter(x,y,'£2.41',{t,label})`,
  `battery(x,y,{level, kind:'bank'|'car'})`, `generator(x,y,{run, t, kind:'petrol'|'solar'})`.
- **Light and heat:** `torch(x,y,{on, rot, t})` (beam), `candle(x,y,{n, h, lit, t})`, `glow(x,y,r,op)`, `stove(x,y,{lit,t})`
  (camping stove + pan + steam), `fire(x,y,{lit, burner, t})` (wood burner), `thermometer(x,y,{level, temp:'-5°C', k})`.
- **Water and food:** `water(x,y,{w,h,t})` (rising flood band), `waterBottles(x,y,{n, level, kind:'bottle'|'jerry', label})`,
  `tins(x,y,{rows, grow, label})` (stack builds up), `shelf(x,y,{stock, sign:'SOLD OUT', t})` (stock 0 = empty
  shelves), `kit(x,y,{kind:'crate'|'bag'|'aid'|'box', label, open})` (stockpile crate, grab bag, first aid kit),
  `crops(x,y,{kind:'potato'|'carrot'|'cabbage'|'kale'|'bean'|'onion', grow, label})`.
- **Weather:** `snowfall(t,{drift})`, `rain(t,{x,y,w,h,slant})` — full-screen overlays.
- **Places and warnings:** `ukMap(x,y,{pins:[[u,v,'London',hot]], k, t})` (centred at x,y; u,v 0..1 across the map:
  London ≈ [0.78,0.86], Manchester ≈ [0.55,0.62], Birmingham ≈ [0.58,0.74], Glasgow ≈ [0.38,0.36], Edinburgh ≈ [0.5,0.33],
  Cardiff ≈ [0.4,0.85], Belfast ≈ [0.12,0.5]), `roadSign(x,y,{kind:'triangle'|'circle', word})`, `siren(x,y,{on,t})`,
  `hazard(x,y,{kind:'radiation'|'warn', k, t})`, `blastCloud(x,y,{k})` (far away, small, never gory), `jam(x,y,{n, move, t})`
  (queue of cars leaving the city), `dayCounter(x,y,'DAY 3',{k, sub:'NO POWER'})` (the timeline tile).
- **Blackout:** `blackout(dark, [[x,y,r]...])` goes LAST in the svg: the screen goes night-navy except soft holes of light
  (a torch beam, a candle). This is the one dark moment the look allows: use it on "the lights go out", for 1–3 s, then
  back to white. Never a whole dark scene.
- Still from md.js: `pinNote`, `numCard`, `headline`, `stamp`, `chip`, `tag`, `badge`, `alert`, `arrow`, `calendar`,
  `clock`, `cart` (the Aldi shop), `wallet`, `cash`/`coins` (now £), `bars`, `lineChart`, `donut`, `split`, `versus`,
  `checklist` (what to buy / do), `steps` (the chain: grid fails → pumps stop → taps run dry), `house`, `car`, `bill`, `doc`.
- Anything missing (a tap, a fridge, a loft, a shed, a bike, a petrol pump, a phone mast, a tin opener, a hot water
  bottle): draw it yourself in the same style — flat fills, `stroke="#1a2236"` 6–8 px, round joins, white highlights, a
  soft grey shadow ellipse under it.

## The look
Exactly money_desk's (see its README "The look"): pure white always, thick navy outlines, flat fills, red = the point,
blue neutral, green = good/safe/cash, one red focus per screen, big short text (≤ 6 words besides numbers), pinned note
top-centre, host left presenting, main object centre, number card right — then vary it.
Niche colour cues: torch/candle glow gold, water blue, cold blue + ice, danger red. "Do this" items get a green
`badge(...,'check')`, "don't" gets red `stamp('DON\'T')` or `badge(...,'x')`.

## Keep it moving
Same as money_desk: something changes every 2–3 s (a window goes dark, the pylon sparks, candles light, tins stack,
shelves empty, water rises, the day tile flips, the host reacts on a word), 2+ hooks per scene on spoken words, camera
drift + punch on reveals, scenes 2.5–6 s, one per sentence, never the same kind twice in a row:
1. host + object + pinned note + number card (the signature)
2. object acting alone, big, centre (street going dark, torch clicking on, generator starting, flood rising)
3. chart (bars / line / donut / split) — costs, days of food, how long water lasts
4. then vs now / versus (city vs countryside, grandparents vs today)
5. the chain (`steps`: grid fails → pumps stop → taps dry) or a checklist (the £100 kit)
6. headline card ("DAY 3", "GRID DOWN", "72 HOURS") — hooks, turns and chapter starts
7. host close-up reaction (worried / shocked / smug) with a mark, 2–3 s, on punchlines
8. people scene: the family, the neighbour, gran and grandad, the warden acting the line
9. UK map with pins (places, safest areas, cities)
- The first 3 s: a headline card or the most shocking number (`DAY 30`, `£100`, `72 HOURS`) slamming in, the host reacting.
- Long timelines ("90 days after…", "first 72 hours"): a `dayCounter` tile in a corner that flips at each new stage.

## Sound
**No background sound, ever: no music, no ambience** (join drops them for this look). Only the voice and short
one-shot effects: pops on every card/object entry (`ui`), `impact` on stamps, the lights going out and number slams,
`whoosh` on slides and layout changes, `ui` ticks while counting, a `riser` before the biggest reveal.
