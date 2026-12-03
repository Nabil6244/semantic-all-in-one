# Food Files — gaps vs the Happy Meal toys video (2026-12-02)

Reference: Steve Talks Food, *The Most Controversial Happy Meal Toys Ever Sold* (youtube 2P87ieWQpRU,
17:05, 10 items). Same channel we built Food Files from, but a newer edit. 120 frames compared
against `foodfiles/cards.py`, `director.py` and `csv_prompt.txt`. No new style: every gap goes into Food Files.

## Already covered (no work)
#N item card + hazard tape, NEXT UP "?" sting, title card, word captions with a yellow keyword,
handwritten side note on the host, red banner, stamps, source line, case folder (fields fill in),
quote with highlighted words + portrait, headline/page with highlighter, tweet, big number, timeline,
flow, explain, tally, evidence, compare, before/after, scale, map + states, framed clip with strap,
blurred-copy background behind photos/clips, 70 icons (gavel, calendar, court, store, kid...).
Card items already land on their spoken word (`director._items` / `_when`).

## Gaps

### A. The big one — later steps change earlier ones — BUILT 2026-12-02 (uncommitted)
Today a card only **adds** items. The reference keeps one card up and **changes what is already there**
on a word: red X over SUN 10 / MON 11, "FREE" struck out and "10¢" stamped on, a red X over Tim Burton's
photo, a green tick on a filled meter, "LITTLE KIDS" card gets a red stamp, the step tracker turns red.
- Add item actions `x`, `strike→new`, `tick`, `stamp`, `recolour` with their own word time (`at`).
- CSV: `rows` item can carry `!x@word`, `!strike=10¢@word`, `!tick@word` (exact grammar in csv_prompt).
- Applies to every card kind that has items, so old cards get it too.
- Built: `csvplan.split_acts`, `director._time_acts` + `act_sfx`, `cards.FoodDrawer.acts/act` (boxes registered by
  compare, evidence, symptoms, folder, big, flow, explain, timeline, photo). Tests: `TestItemChanges` (3).

### B. Missing card kinds (all code-drawn) — B1-B6 BUILT 2026-12-02 (uncommitted): shot = calendar, price, tag, ruler,
meter, xlist; dates auto-pick calendar; TestStoryCards (2). B7-B12 still to do.
| # | Card | Reference moment | Close to today's |
|---|------|------------------|------------------|
| B1 | `calendar` — torn calendar pages, arrow + "2 weeks later" between two dates | SAT 9 · SUN 10 · MON 11; JUNE 19 → JULY 4 | timeline (but a line, not pages) |
| B2 | `price` — thing + price, "= $3.40", then "→ $1,000+" resale | Happy Set ¥510 + card | big (number only) |
| B3 | `tag` — paper price tag, word struck, new price stamped, arrow to a 2nd card | FREE → 10¢ → donated | — (needs gap A) |
| B4 | `ruler` — 1..N scale, coloured range bar, people icons, marker arrow dropping | ages 1–10 vs PG-13 | — |
| B5 | `meter` — tube with a limit line, fills, tick or cross | 600 cal limit, 590 ✓ | scale (dial, no limit) |
| B6 | `xlist` — 2-4 white rows with a red X each, under a red header | THE NEW RULES | symptoms (needs a person) |
| B7 | `steps` — 2-3 cards left→right, each with an icon or mini bar chart | WAVE 1 → RESALE 6-7× → WAVE 3 CANCELED | flow (arrows, no cards/charts) |
| B8 | `takes` — two quote cards with company header + VS badge | McDonald's VS Warner Bros | compare (halves, no quotes) |
| B9 | `audience` — 2 icon cards, one stamped "not this time" | TEENS & ADULTS / LITTLE KIDS | — |
| B10 | `viral` — video thumbnails multiply 3 → 9, then a big VIRAL stamp | Minion videos | browser |
| B11 | `doc` — drawn paper document, a line highlighted, pull-quote stamp beside it | class-action complaint "...go after kids" | page (real screenshot only) |
| B12 | `tv` — old TV set "talk show segment" with silhouettes + red lower-third | daytime talk show | — |

### C. Photo and clip extras — C1-C2 BUILT 2026-12-02 (uncommitted): `note` on photo/clip rows = several notes and
"quoted" speech bubbles beside the picture, each `@word`; TestSideNotes (2). C3-C5 still to do.
- C1 **Several handwritten notes on a photo**, placed beside it, written on one after another
  ("BRIGHTER", "MORE COLORFUL", "KID-FRIENDLY"); today one note per shot.
- C2 **Comic speech bubbles on a clip/photo** ("WHAT THE F–?!", "I'LL BE DAMNED"), popping in on words.
- C3 **Tilted polaroid** photo variant (white frame, slight angle, caption in hand font under it).
- C4 **Label pill under the clip** centred ("LISTEN FOR YOURSELF", "TAP IT ON A TABLE") — strap exists
  but sits bottom-left; add a centred option.
- C5 **Two photos side by side with labels** that arrive one by one (Returns 1992: DARK / Forever 1995)
  — before/after does a wipe; add a "pair" mode with no wipe.

### D. Tiny animated object scenes
The opening shows a **wrist with the step tracker** (number counting, timer 0:12 → 7:49, band glowing red,
heat lines) and a **restaurant with a rioting crowd** (chairs flying). `scene2d` has flat places + a people
rig but no object-state animation.
- Add 4-6 reusable props with states: wrist tracker / timer / storefront + crowd shake / gavel bang /
  box opening. Driven by CSV `visual=prop:wrist_heat` etc. Start small; more later.

### E. Edit rhythm (director rules) — BUILT 2026-12-02 (uncommitted)
Built: `director.host_bounds` (host lines > 5.5 s: 4 s host / up to 3 s Flow picture of the words / host...),
`alternate_tones` (no two neighbouring drawn cards on one background), `teaser_rows` (cold-open lines naming a later
item show its real photo; `runner.host_rhythm` leaves them alone), checker host aim ~30 % (20-50 %) + "nothing new for
> 5 s" report + `longest_still` stat; csv_prompt rhythm text. Dry plan of Dangerous Breakfast (fake timing): host 26 % -> 24 %,
same-tone neighbours 4 -> 0, +10 Flow pictures for 14 min, 4 still reports (were there before, now named).
Measured in the reference: host ~30 % (ours is told 35-40 %), host never > ~4 s at a time, something
new on screen every ≤ 3 s, cream and dark backgrounds alternate shot to shot, the cold open shows
**graphics from the coming items** (riot card, wrist card) before the title — not only host.
- Lower host target to ~30 % and cap a host stay at 4 s (rest of a long line → a card/picture).
- Tone alternation check in `check.py` (no two neighbouring cards on the same tone).
- Cold open: use the teaser items' cards (from their rows) under the teaser lines.
- `csv_prompt.txt`: rows with dates, prices, ages, limits, lists of 3 → the new cards above.

## Order
A (changes on words) → B1-B6 (most used in the reference) → C1-C2 → E → B7-B12 → C3-C5 → D.
Tests: one frame test per new card + one test per action in A. Then re-cut *Dangerous Breakfast*
with the new cards and send it (code-drawn cards cost no Flow credits).
