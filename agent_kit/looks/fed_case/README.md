# fed_case — true-crime federal case files ("FBI raids…", "DEA agent arrested…", "the mayor who took $60M")

Learned from a 20–45 min federal-case channel (FBI/DEA/IRS raids, corrupt cops, politicians, Ponzi lawyers); our own
code, colours, fonts and brand name. Near-black charcoal cards, tall condensed white caps, **yellow tag chips**, red
accents, cream subject files and court papers, framed news/stock footage with a source line, and **word captions on
every scene** (3-5 words, the key word in yellow). A brand bug sits top right ("CASE FILES"; set `"brand"` in plan.json
to the owner's channel name, two words: the second goes in the red box). Captions and the bug are drawn FOR YOU on every
scene and overlay (`F.chrome`): never draw your own captions. `window.NO_CAPTIONS = true` / `window.NO_BUG = true` in a
scene turns one off (only for the subscribe card or a full-screen quote).

## The rules (measured on the reference)
- **Cold open (first 45-60 s)**: news footage of the raid with chips (who, how many, which date), then a statement card
  naming the twist ("NOT A CARTEL. / A DRUG TASK FORCE."), the title card (`F.title`, the nickname or case name), and a
  `F.list` of "WHAT A JURY WILL HEAR" teasers (3 items, the last red). Then the big `F.date` that starts the story.
- **A subscribe beat ~60-90 s in** (`F.subscribe`, kc turns it to SUBSCRIBED ✓ on "subscribe"), a **verdict card**
  (`F.verdict`, "YOUR VERDICT · COMMENT BELOW") every 4-6 minutes and at the end, **chapter cards** (`F.chapter`) at each
  act ("CASE FILE · CHAPTER 02 / THE FILING CABINET").
- **Every person**: a `F.file` subject file the first time (real photo when one is public and licensed, else the
  silhouette, which then says NO PUBLIC PHOTO USED), facts as "WHAT · SOURCE" lines, a stamped badge ("STAR AGENT",
  "NOT CHARGED · YET", "VETERAN", "ACTIVE"). Groups of people: `F.org` (leader in the middle, cards around).
- **Every document**: `F.doc` — the indictment / complaint / plea in its own words, the line being read highlighted
  (sweep `khl` across the spoken words), a red stamp on the lie ("FALSE"), the claim big on the right. Never invent case
  numbers or quotes: write paras as a summary ("CASE SUMMARY · AS CHARGED") unless the owner gave the real text.
- **Every date**: `F.date` (huge date + chip "THURSDAY · HAMMOND · TANGIPAHOA PARISH"). A period: `F.span`.
- **Every number**: `F.bigNum` counting up (K.countUp) in yellow with label + mono source; two numbers: `F.versus`.
- **Every place**: a dark map (`map` tool, then `B.map(svg, F.MAP)` + `B.pin` / `B.route` in yellow) with a chip
  ("DEA NEW ORLEANS · GROUP 10 · THE I-12 CORRIDOR").
- **Quotes** said by the narrator: `F.quote` with the source in mono. **Lists** of things said: `F.list`. **Processes**
  ("arrest → case ends → wait a year → nobody asks → kept"): `F.flow`. **Press**: `F.headline`.
- **Footage (~25-40 %) is REAL TV NEWS of this case**: call the `news` tool for every footage line (query = the case's
  names + place + year, `line` = that scene's narration, `after`/`before` = the raid / trial / sentencing week). It only
  takes station, network and newspaper uploads and cuts each clip where the report talks about that line; the channel
  and upload date are in media/news.json and the tool's answer: put them in `F.news({source: 'WMAR-2 NEWS', dateText:
  'MAR 1, 2017', who, chip, chip2})` (chips sit top left, clear of the station's lower third; captions get a dark box).
  The station's own logo and lower third stay, like the reference. A different clip or moment for every footage scene.
  Only when `news` finds nothing for a line: owner-supplied clips, else stock (`find`) with `F.fileTag()` ("FILE · STOCK
  FOOTAGE (NOT THIS CASE)") + `F.chip(...)`. Footage is ALWAYS an overlay page (`// overlay` first line). Up to 8 s a clip.
- **Statement cards** (`F.statement` / `F.question`) for the turns: "AND THEN / THEY WAITED.", "REMEMBER", "WHO WAS THE
  WHITE DEVIL?". 2-6 words, one word coloured on its spoken word.

## Pace
Scenes 2-8 s (a list or a document may run 10 s while items keep arriving). The main card is on screen in the first
0.3 s (`k` starts at 0, not on a late word); the reveals (list items, chips, badge, stamp, highlight) land ON their
words with `K.when`. Never the same card kind 3 times in a row. Camera: slow `K.drift` push on every card, `K.shake` on
stamps and verdicts, `K.punch` on the key word.

## Parts (`F` = case.js, `P` = palette.js; `B` = geo_brief brief.js for maps). Most take `k` 0..1. HTML goes in `h`:
`h.innerHTML = F.list([...], { kicker: 'WHAT A JURY WILL HEAR', shown })` — maps go in svg `s`.
- cards `statement question title date span grid list file quote verdict chapter flow doc bigNum versus org photo headline subscribe`
- pieces `chip kicker rule mark ent`
- footage overlays `news lowerThird fileTag`
- maps `F.MAP` (colours for `B.map`), then `B.pin(x, y, 'HAMMOND', { c: P.yellow, k })`, `B.route(...)`

## Sound
Automatic (`sound.json`): a quiet tense news bed. Pass effects about every 3-5 s: `whoosh` (card change), `tick` (list
items, chips, pins), `paper` (a document lands), `hit` (stamps, dates, verdicts, the big number).
