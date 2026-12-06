# money_desk — how to make a white finance explainer

Housing, loans, insurance, taxes, prices, salaries, how a business makes money. Pure white screen, a suited cartoon host
with a mustache, big bold objects with thick navy outlines, red for what matters. Everything is drawn in SVG, no footage.

## THE HARD RULE: the script draws the picture
- Read each sentence, list every concrete thing it names (house, car, rate, bill, bank, buyer, number, month) and draw
  exactly that, new, for that sentence. "Your car loan is still $1,249 a month" → the car, the loan paper printing, the red
  "$1,249/mo" box slamming in. The next sentence gets its own new picture.
- plan.json: every graphic has `draw` = what this scene draws, in its line's own words. check_plan refuses repeats and
  pictures that share nothing with their line. There are NO templates: `md.js` gives parts; you compose the scene.
- Every number said is shown (counting up), every place/thing named is on screen within 0.5 s of its word.

## Building blocks
| file | what it gives you |
|---|---|
| `look.css` | white page, Outfit ExtraBold font (`.title .label .accent`) |
| `palette.js` | `P` colours: ink `#1a2236`, red `#e3141b`, blue, green, gold, cash, the host's colours |
| `host.js` | `host(t, {...})`, `hostAt(t, keys, base)`, `OUTFITS` — the host and other people |
| `md.js` | `M`: cards, objects, charts and motion helpers (below) |

### The host (`host.js`)
- `host(t, { pose, face, item, mark, talking, x, y, scale, facing, outfit })`. Feet at (x, y); ~570 px tall at scale 1.
  Wide shots scale 0.7–0.9 at the left or right edge; reaction close-ups `closeup:true, scale 2.5–3.5`.
- poses: stand, present, presentL, point, pointL, both, explain, notepad, think, shrug, shocked, celebrate, wave, hold,
  crossed, stop, walk
- faces: smile, happy, talk, surprised, shocked, worried, sad, thinking, smug, angry, wink, laugh (`talking:true` moves the mouth)
- items (right hand, with `hold`/`present`): cash, card, phone, coin, bag, magnifier, key, pointer, calculator, receipt
- marks by his head: alert (red ticks), alertL, question, sweat, idea, sparkle, money. Pop in on the key word.
- `hostAt(t, [{at, pose, face, mark}...], base)`: change pose/face on spoken words (`K.when('word')`), blends with a dip.
  Set `talking:true` in base while he speaks a long stretch; switch to a reaction face on the punch word.
- Other people (buyers, a banker, a seller, a worker): `host(t, { outfit: OUTFITS.buyer, ... })` (buyer, banker, worker,
  woman, seller) or your own `{ suit, tie, hair, skin, stache: '' }`. `M.person()` is a tiny icon person for crowds.
- The host presents: he stands at one side and `present`s / `point`s at the main object. He is in about half the scenes,
  never in two scenes with the same pose and side in a row.

### Parts (`md.js`, all return SVG strings; `k` = entry 0..1)
- Start every svg with `M.defs()` (shadows) and `M.bg()` (white).
- **Text cards (the signature):** `pinNote(x,y,'Locked Out',{k, underK, ticks})` (white card, red pin, red underline),
  `numCard(x,y,'7.2%','Mortgage\nRate',{k, size, underK})`, `headline('HOUSING FROZE','FROZE')`, `stamp(x,y,'DENIED',{k})`,
  `chip(x,y,'+48%')`, `tag(x,y,'$489K',{t})`, `alert(x,y,t,side)` ticks, `badge(x,y,'pause'|'up'|'down'|'x'|'check'|'warn'|'percent'|'dollar')`.
- **Objects (bottom centre x,y):** `house(x,y,{chainK, lockK})`, `chainWrap(x1,y1,x2,y2,k)`, `padlock`, `sign(x,y,'FOR','SALE')`,
  `car(x,y,{ghost, drive, t})`, `bill(x,y,{title, icon:'car'|'house'|'cross', rows:[['Monthly Payment','$1,249/mo',true]], due, dueVal, k})`
  (prints line by line), `card(x,y,{label:'HEALTH\nINSURANCE', icon:'shield'})`, `cash(x,y,{n, grow})`, `note`, `flyingCash(x1,y1,x2,y2,k)`,
  `coins`, `piggy(x,y,{crackK, coinK})`, `bank`, `wallet(x,y,{k, empty})`, `calendar(x,y,{pages, big, flip})`, `cart`, `clock`,
  `doc(x,y,{title, hl, stampText, stampK})`, `person`.
- **Charts:** `bars(x,y,[{v,label,hot}],{k,title,fmt})`, `lineChart(x,y,[[u,v]...],{k,title,end,marks})`,
  `donut(x,y,pct,{k,label})`, `split(y,[{label,v}],{k,title})` (where each $1 goes), `versus('THEN','NOW',{kL,kR})`,
  `checklist(x,y,[[text,ok]],{k})`, `steps(y,['Rates jump','Owners stay put','No homes\nfor sale'],{k,hot})` (the trap chain).
- **Motion:** `M.enter(t, at, dur)`, `pop`, `rise`, `slide`, `stampIn`, `bob(svg,t)`, `jolt(svg,t,at)`, `draw(d,k)`, `arrow(x1,y1,x2,y2,k)`,
  `count(t,t0,dur,a,b,{dec,pre,post})` → "$1,249".
- Anything missing (a tax form, a store, a truck, a boat, an oil barrel, a factory): draw it yourself in the same style —
  flat fills, `stroke="#1a2236"` 6–8 px, round joins, white highlights, a soft grey shadow ellipse under it.

## The look (from the owner's own pictures)
- **Pure white background, always.** No textures, no gradients, no dark scenes. Colour only on objects and cards.
- Thick navy outlines (6–8 px), flat fills, one white highlight stroke on glass/metal, soft grey shadow under objects.
- **Red = the point.** The number that matters, the underline, the alert ticks, the stamp, the hot bar. Blue for neutral
  objects (cards, cars, bars). Green only for cash and "good". One red focus per screen.
- Text is big and short: a pinned note of 1–3 words at the top, a number card, 1–3 word labels. At most ~6 words on screen
  besides numbers. Never write out what the narrator says.
- Composition like the owner's pictures: pinned note top-centre, host left (presenting), main object centre, number card
  right. Then vary it: host right, object close-up alone, full-screen chart, split screen, headline card.

## Keep it moving (this is what makes it better than still pictures)
- Something changes every 2–3 s: the host's pose/face on a word, an object acting (chains wrap, lock snaps, bill prints,
  car drives in, cash flies out, piggy cracks, calendar flips), a number counting, a chart drawing on, a camera push.
- Every scene has 2+ hooks on spoken words: entry (pop/slide/rise of the main object) + reveal (number slam, stamp, lock
  snap, red underline). The pinned note pops in with its underline drawing on right after.
- Camera: `#cam` slow drift (`K.drift`), `K.punch` on the reveal word, `K.shake` on stamps/locks/crashes. No flashes except
  the one biggest reveal.
- Scenes 2.5–6 s, about one per sentence. Mix the kinds and never the same twice in a row:
  1. host + object + pinned note + number card (the signature)
  2. object acting alone, big, centre (house getting chained, bill printing, card swiping)
  3. chart (bars / line / donut / split) with the host pointing or no host
  4. then vs now / versus split
  5. the trap chain (`steps`) or a checklist
  6. headline card (giant black words + red underline + one icon) — for hooks, turns and chapter starts
  7. host close-up reaction (shocked / worried / smug) with a mark, 2–3 s, on punchlines
  8. people scene: buyers, sellers, the banker (OUTFITS) acting the line
- The first 3 s: a headline card or the most shocking number slamming in, the host reacting.

## Sound
**No background sound, ever: no music, no ambience** (no room tone, crowds, city, nature or cinematic beds — join drops
them for this look). Only the voice and short one-shot effects:
Pops on every card/object entry (`ui`), `impact` on stamps, lock snaps and number slams, `whoosh` on slides and the camera
moving to a new layout, coins/cash `ui` ticks while counting, a `riser` before the biggest reveal.
