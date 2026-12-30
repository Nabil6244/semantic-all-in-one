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
- **SOUND BITES (the thing that makes it feel real): about one a minute, real people speaking with their own sound.** After `align`,
  pick moments from the downloaded reports (a victim, a prosecutor, a lawyer, an anchor's one line; 2-13 s, whole sentences) and call
  `bites` with the full list: each goes right after the narrator's line that sets it up ("One woman says she had only stepped outside to
  buy a snack." -> her own words). It returns new times for everything: build the plan from those. A bite's scene is
  `kind: footage, "bite": true, "inset": true, "grade": "fed_case_bite", "media", "media_start", "overlay": true` and its page is
  `F.newsFrame({source, dateText, who, role})`; its words are captioned for you. check_plan checks lips against sound. Never let the
  narrator repeat what the bite says, and never cut a bite so it changes the meaning.
- **Name a speaker only from the station's own name plate** (open the frames of that bite and read it) or a source that identifies them;
  no plate = `role` only ("CITY LAWYER"). A wrong name on a real person is the worst mistake this look can make.
- **An official's name never sits over pictures of an arrested person.** Every named clip says `"on_screen": "speaker"` (the named person is the
  one we see, all the time the name is up) or `"others"` (then the plate reads "VOICE: NAME"); better, play the voice over a real photo of them
  (`bite_photo`). check_plan refuses a named clip without it. Never play "guilty", "clean sweep" or "it worked" over arrested people we can recognise.
- **A voice in another language** is a real sound bite too: give `bites` the English meaning in `en`; it becomes the captions. Say TRANSLATED on its label.
- **No card on plain black**: cut 6-10 stills from the reports (cell door, courtroom, courthouse, badge, fence, court paper) into `media/bk_*.jpg`
  and start number / quote / versus / statement / list cards with `F.back(t, K.file('.../bk_cell.jpg'), {light: 0.3})` + the card.
- **Pace: 20+ picture changes in the first 60 s, about 11 a minute after.** A bite over 6 s gets 1-2 `"cutaways": [{"at": s, "dur": 2, "media", "start"}]`
  (what the person talks about, while they keep speaking; fade the name plate out before the first one, and show the cutaway's own source line).
  A card over 4 s cuts its background on the words: `F.backs(t, [[0, url], [K.when('refused'), url2], ...])`; with `F.subscribe` pass `ground: false`.
- **Nothing ever stops:** move `cam` with an open-ended drift (`scale(1 + 0.0115 * t)`), not one that ends before the scene does.
- **B-roll from the same reports** plays full frame between cards: give `"media_start"` and `"zoom": 1.24` (crops the station's ticker away),
  chip bottom left (`F.news({..., frame: false, top: false})`). Scenes with `media_start` are rendered by `render_all` too.
- **Statement cards** (`F.statement` / `F.question`) for the turns: "AND THEN / THEY WAITED.", "REMEMBER", "WHO WAS THE
  WHITE DEVIL?". 2-6 words, one word coloured on its spoken word.

## cards.json: the quick way to make every scene (use it for any film over 2 minutes)
Write ONE file, `<project>/cards.json`, and call `build_cards`: it makes plan.json and every page (times, word cues, moving backs, long cards cut
into `part_of` parts). Rows go in spoken order. `say` = the first 2-4 spoken words the scene starts on, exactly as in the voice, long enough to be
unique; `on` = the word its reveal lands on. A changed line = change its row and call it again.
```json
{"brand": "CASE FILES", "story": {"question": "...", "beats": ["..."]}, "hush": ["s13"],
 "sources": {"PH": {"media": "src/raid.mp4", "outlet": "PRIMERA HORA", "date": "OCT 6, 2010"}},
 "cards": [
  {"card": "picture", "name": "s01", "say": "October 6, 2010.", "picture": "sanjuan", "chip": "3:00 A.M.", "on": "three", "hooks": ["pop:three"]},
  {"card": "number", "name": "s02", "say": "The FBI paid", "value": 1400, "pre": "$", "label": "A MONTH", "sub": "PER THE APPEALS COURT", "on": "1400", "back": ["cash"]},
  {"card": "bite_photo", "name": "s03", "picture": "holder.jpg", "chip": "THE VOICE OF ERIC HOLDER", "source": "JUSTICE DEPARTMENT PHOTO"}]}
```
Every row may also carry `shows` (what is on screen, in the narration's words) and `hooks` (`"slam:guilty"`; two are filled in for you). The kinds:
- `picture` picture, chip, red, tag (default ILLUSTRATION; a real photo gets its own tag), cam [[x,y,zoom],[x,y,zoom]], then [[word, picture, tag]] (cuts on that word)
- `evidence` picture, source (required), chip, ratio, rot, then · `file` person, role, facts, badge, photo · `doc` heading, paras, hl, stamp, side {kicker, big, size}
- `number` value, pre, post, label, sub, count_from, size, red · `versus` a {value, label, red}, b, kicker · `timeline` events [{date, text, red}], words
- `statement` lines, hl, hlc, chip, size · `list` / `checklist` items, words (the spoken word each item lands on), kicker · `quote` text, source (required), hl · `verdict` text
- `date` text, chip · `chapter` text, youtube (its name in the YouTube chapters) · `title` text, sub
- `map` map (the name you gave `satellite`), start_view [lon, lat, zoom], end_view, pins [{lon, lat, label, sub, on, side}], chip
- `news` from, media_start, chip (the report in a window) · `footage` from, media_start, chip, chip2 (full frame)
- `bite` from, who, role, on_screen, chip, cutaways [{at, dur, from, start}] · `bite_photo` picture, chip, source — in the order they are heard, no `say`
- `own` a page you wrote yourself (scenes/<name>.html), with tpl
All cards except picture, evidence, date, chapter, title, map and clips need `back`: a picture, or [[0, "cash"], ["refused", "door"]] to cut on a word.
A picture is `cash` = media/paint/cash.png, or a file under media/ (`gal/swat.jpg`).

## Pace
Scenes 2-8 s (a list or a document may run 10 s while items keep arriving). The main card is on screen in the first
0.3 s (`k` starts at 0, not on a late word); the reveals (list items, chips, badge, stamp, highlight) land ON their
words with `K.when`. Never the same card kind 3 times in a row. Camera: slow `K.drift` push on every card, `K.shake` on
stamps and verdicts, `K.punch` on the key word.

## Parts (`F` = case.js, `P` = palette.js; `B` = geo_brief brief.js for maps). Most take `k` 0..1. HTML goes in `h`:
`h.innerHTML = F.list([...], { kicker: 'WHAT A JURY WILL HEAR', shown })` — maps go in svg `s`.
- `picture(t, url, {tag, from, to, d, dark})` a full moving picture with its tag; `evidence(t, url, {source, k, ratio, rot})` a real photo as a framed print
- cards `statement question title date span grid list file quote verdict chapter flow doc bigNum versus org photo headline subscribe`
- story pictures (HTML for `h`): `titleWall` (title found by a flashlight on brick) `checklist` (the method, red X per step) `lineup`
  (people + red ARRESTED / GUILTY stamps) `crowd` (one figure per person, up to 400) `timeline` `receipt` (the bill, line by line, total slams)
  `wiretap` (recorded call, live waveform; quote only words from the record) `mapCam` + `mapPin` + `route` (push over a real `satellite` map, places in order)
- reconstruction: `s.innerHTML = F.street(t, {walk, car, take})` + `F.camHud(t, {...})` (always tagged RECONSTRUCTION)
- accents: `leak(t)` (warm light leak on a cut; at most one card in three)
- pieces `chip kicker rule mark ent`
- footage overlays `news lowerThird fileTag`
- maps `F.MAP` (colours for `B.map`), then `B.pin(x, y, 'HAMMOND', { c: P.yellow, k })`, `B.route(...)`

## Sound
**Voice:** `Narrator = casefile` in the script's `@cast` block: the natural voice reading like a crime film, not like a chat. Short sentences; one
paragraph per thought (each paragraph gets a breath).
**Music:** a film score, cut to the chapters automatically (`agent_kit/score.py`): another track at each `tpl: "chapter"`, deep low end, slow heartbeat,
wide stereo, and it falls silent just before the title. Choose it yourself with plan.json `"music": [{"at": s, "track": "dark_fog", "from": s,
"beat": true}]` (tracks: dark_fog interloper stormfront despair_and_triumph lost_frontier echoes_of_time_v2) and `"hush": [s, ...]` (the seconds it stops
before: the key quote, the arrest date). `join` writes credits.txt: those lines go in the video description (licence).
**Effects:** Pass effects about every 3-5 s: `whoosh` (card change), `boom` (title, chapter), `riser` (2.2 s before a reveal), `click` (camera, subscribe), `tick` (list
items, chips, pins), `paper` (a document lands), `hit` (stamps, dates, verdicts, the big number).

## Title and thumbnail (13 RAID Reports videos and their clones studied, 2026-12-26)
- Title: `FBI/DEA Arrests|Raids|Busts <powerful person or place> — <ONE shocking detail>`, under 100 characters, every word true.
- Thumbnail = a bright daylight arrest SCENE, not a dark portrait beside numbers: agents in FBI jackets, the suspect in the middle, a yellow arrow, cash or
  evidence, and a white news banner with 3-6 words (navy, last words red) across the bottom. Make two with `thumbnail` (name A and B) and open them.
- After `join`, call `youtube_text`: titles, description, chapters timed from the plan, sources, music credits, tags, pinned comment.
- Never a made-up picture of a real person being arrested: painted people are unnamed, seen from behind and marked ILLUSTRATION; a real face only as a real,
  framed photo. No "BREAKING NEWS" on old cases.
- Length 22-29 minutes = about 3,700-4,900 words with the case-file narrator (about 170 words a minute, pauses included). Cases about corrupt police made 78% of that channel's views.
