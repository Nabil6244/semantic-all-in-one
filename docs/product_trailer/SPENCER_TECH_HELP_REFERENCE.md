# Spencer tech-help reference study → "Tech Help" look for Review films (Semantic Tech channel)

Studied 2026-12-08: 8 videos downloaded (480p + auto-captions). 5 contact sheets (24 frames each) and 5 transcripts read:
rExDQd6hsMU (7M, phone is listening), WDFlNYcwhAY (1.4M, setting should be illegal), U2XSIHXO24g (592K, AI storage),
19UyZDrRgJg (243K, document scanner), DOeJGxEPQ7U (363K, spam calls), Vp8PiQpHKoA (131K, 1:53 hacker charger),
TddR51ncCkA (Spencer Knows, 2.1M, YouTube on TV). I2c38T0kTKw (Gmail AI) was downloaded but not studied.
Rule: adopt the PATTERNS, never their footage, face, branding or wording.

## What the editing actually is

**There are almost no cuts.** ffmpeg scene detection finds 0–1 cuts in 7 of 8 videos, and 14 in the TV one. Each video is one continuous
talking take, and the picture changes by moving **layouts** over it, not by cutting between shots. That's the core difference from
our Review films, which use 2–4 s shots.

### Five layouts they rotate between
| # | Layout | When it's used |
|---|---|---|
| L1 | **Full-frame presenter** (soft room, warm lamp, shallow focus) | hook (first 5–15 s), opinion and "why it matters", outro |
| L2 | **Split: screen panel left (~40 % width, full height), presenter right** | most of the video, the step-by-step |
| L3 | **Panel zoomed**: the same screen recording scaled to 120–160 % on the setting being talked about, cropped by the frame edge | at the moment of "this one here", the toggle |
| L4 | **Stage**: gradient background, phone mockup centred, rounded-square face-cam bottom-left | older Call Spencer style (7M video), the whole tutorial |
| L5 | **Full-screen TV/desktop capture + round face bubble bottom-right** + mouse cursor | non-phone devices (TV, Gmail on web) |

### Graphic system (very small)
- **Tap ring**: a soft grey/white circle shows every touch (iOS "show touches" style). It's the only animated graphic on the screens.
- **Toggle as the payoff**: the camera holds on the toggle flipping green→grey, and that's the climax of every section.
- **News clipping card** (bottom-left, white card, headline with **yellow highlighter** on the key words) is the proof for the fear hook
  ("Malicious chargers accessed pictures…").
- **Comment card**: a viewer's comment shown as a white card to open a video ("people asked…").
- No lower thirds, no big kinetic text, no music stings. Clean white iOS UI on a dark/warm frame does all the work.
- Both platforms: iPhone first, then "on Android…" (Samsung One UI), with the same panel treatment.

### Script grammar (from the captions)
- Pace **180–220 wpm**: fast, casual, first person ("I'd select one of these", "you see that little button down there?").
- Hook = **fear/benefit + promise of control** in 1–3 sentences: "Is our phone listening? Yes, it actually is… you should be
  empowered to know how to change those settings." Or with a source: "Researchers discovered that… so before you…"
- A roadmap line straight after the hook: "we'll look at iPhone and Android", "and the last thing… a little orange dot".
- Steps are spoken as a path: "Settings → scroll down → Privacy & Security → slide to the end → Wired Accessories".
- A recommendation after each toggle: "I would select one of those two instead of…"
- Outro: a recap of the answer, then "share it with someone who…", like/comment, and an end-screen video ("a video up here").
- Length 2–17 min; short ones (2–4 min) = one setting, long ones (8–15 min) = a list of 5–10 settings.

## The mix: Spencer layouts + Trailer Review engine

The Review film keeps everything it has (3D phones, glass cards, word-timed builds, callouts, sides, tweet/source card, macro,
balance pass), and a new **"Tech Help" review look** adds Spencer's layouts as scene kinds the director can choose:

| Spencer pattern | Built from what we have | New work |
|---|---|---|
| L2 split screen+presenter | `ui` scene (uikit settings screens) on the left | right half = **3D hero phone** (Review) when there's no host, or host talking clip (Prepper Host engine) when a host is on |
| L3 zoom onto toggle | uikit demo move + `ring` layer | zoom-to-row move with a 1.4× punch-in, toggle flip as the beat's last word |
| Tap ring | `demo` cursor in uikit | iOS-style grey touch circle + ripple, on the spoken step word (`wordcue`) |
| Settings path | — | **breadcrumb chip** "Settings › Privacy › Wired Accessories" building word by word |
| News clipping card | `tweet` scene / source card v2 | white paper card, yellow highlighter sweep on the quoted words |
| Comment card | tweet card | viewer-comment variant (avatar circle, likes) |
| iPhone → Android switch | `sides` + subject.py | Samsung One UI skin in uikit (dark-blue rounded rows) |
| L4 stage | Review glass background | purple-gradient stage preset |
| L5 TV/desktop | — | uikit "tv" and "web" skins (left nav menu / Google settings page) |
| Hook full-frame | Review 3D hero / macro / footage | fear hook → 3D phone with red "listening" glow or a news card, never a still |
| Verdict "turn it OFF" | callout | big OFF/ON stamp beside the toggle (sparing: once per section) |

### Pacing rule for the mix
Spencer's one-take calm + the Review energy: **one layout holds for a whole step (6–20 s), and the motion inside it comes from word-timed
builds** (tap ring, zoom, breadcrumb, toggle), not from cuts. Review's 2–4 s shot rotation is only used in the hook (first 15 s) and in the
"why it matters" stretches between steps.

### Inputs (CSV/script)
- Script + voiceover as now (180–200 wpm voice).
- An optional `steps` column per section: `iphone: Settings > Privacy & Security > Wired Accessories = Always Ask` and the same for
  `android:`. If it's missing, the planner reads the spoken path ("go to Settings… then Privacy…").
- Optional real screen recordings (`rec:file.mp4`): when given, the panel plays the recording instead of the uikit mockup.

## Owner decisions (2026-12-08)
- **Presenter (right half / bubble):** both sources must work: **AI host clips** (Flow talking clips, Prepper Host engine, one clip per host line)
  **and the owner's own face recordings** (a file per video, cut to the host lines). Never a still or frozen host (see the no-host-stills rule).
  When neither is given, fall back to the Review 3D phone.
- **Phone screens (left panel):** uikit **mockups by default, real screen recordings used instead when supplied** (`rec:` per section).

## Build order (proposed)
1. ✅ 2026-12-08: `whatif-engine/lib/uikit_ios.mjs`, with `ui.skin = "ios"` and **`"oneui"` (Samsung, added at the owner's request)**. One page model for both skins: push/pop, auto-scroll + swipe dot,
   show-touches tap dot, toggle flip, radio/check, One UI master pill, real default icon colours, and `iosFocus()` for the zoom shot. Tests: test/uikit_ios.test.mjs;
   preview: whatif-engine/tools/ui_skin_preview.html (serve whatif-engine over http).
2. ✅ 2026-12-08: `product_trailer/techhelp.py` `plan_steps(text, words, a, b, platform=, steps=)` → a uikit_ios `ui` (pages + timed taps), with
   `product_trailer/settings_tree.py` (the real iPhone iOS 18/26 and Samsung One UI 7 menus, aliases). Fills skipped pages (Wired Accessories → via
   Privacy & Security), sets switch start states from "turn it on/off", flips a page's same-name master switch, ignores "your phone"-style words,
   reads the written `steps` cell. Tested on 3 real Spencer transcripts (clean walks) + test_product_trailer_techhelp.py (7).
3. ✅ 2026-12-08: Review style **"techhelp"** (app picker "Tech Help"; studio maps it to Mixed + `techhelp=True`). `techhelp.walk_runs/apply_runs`
   find runs of step lines (one explaining line bridged, the explaining line after the last step kept, never the outro), clear that stretch and lay
   `whatif-engine/layers/pt_screen.mjs` (screen panel left, follow-pan, centred punch-in on taps) over a 3D iPhone 17 Pro / Galaxy S25 Ultra framed right
   (new move every ~6 s); `captions_beside` puts subtitles under the phone (pt_subtitle chunk cx/maxw). Test render: out/techhelp_test/techhelp_test.mp4.
   Not yet: AI host / own recording on the right (planned with the presenter step), real screen recordings (`rec:`).
4. ✅ 2026-12-08: `pt_path` (settings path chip over the 3D phone, item per tap, ON/OFF tag), `pt_clipping` (news clipping: kicker, serif
   headline from the sentence's claim, yellow highlighter on the threat words as they are said; `kind: comment` = viewer question card),
   `techhelp.clipping_for / comment_for / path_chip`. X-ray scans banned in Tech Help (`swap_banned`, owner rejected them).
5. ✅ TV/web skins (One UI moved into step 1).
6. ✅ Hook + outro rules; balance pass keeps 3D/glass cards in rotation (no feature dropped).
7. Test on 3 unseen scripts (spam calls, Gmail AI, iMessage) before any full render.

### ✅ Presenter wired in (2026-12-08)
- **AI host** (Product Trailer → Host picture, Review + Tech Help): besides the opening / chapters / verdict, the host also says the first line of every settings walk (`techhelp.step_lines` → `host.host_lines(extra=)`). When his clip falls on a screen panel or clipping card (`host.beside_screen`), he sits on the RIGHT (`frame_side: "right"` video shot) and the panel, path chip and card stay on the left; elsewhere he is full screen as before.
- **Own recording** (Host row → "My recording", Tech Help only; replaces the AI host for that film): one take of the owner saying the script. Its sound is extracted as the voice-over (`trailer_host_section.recording_voice`); `techhelp.apply_recording` puts it beside every walk and card, full frame for the hook, after each walk (5 s, then every 20 s in long talk stretches) and for the sign-off; never over another graphic. Film time = recording time (`in_s` = shot start).
- Renderer: `page.js` video shots take `frame_side` / `frame_shift` (clip shifted into that half over a blurred copy of itself).

### ✅ Step 5: TV and web screens (2026-12-08)
- `whatif-engine/lib/uikit_wide.mjs`: `ui.skin "tv"` (left rail, the list on the left, the opened page on the right, a white focus pill the remote glides) and `"web"` (browser window with plain tab/URL text, sidebar = root page, opened page as cards with a breadcrumb, a gliding mouse cursor that clicks). Same page model + script as the phone skins; plain titles, no brand marks.
- `pt_screen` draws them full frame (L5) with a punch-in toward the row; `bubble_at` opens a round face bubble bottom-right for exactly the presenter's windows (`host.place_beside` / `techhelp.apply_recording`, shot `frame_side: "bubble"`).
- `settings_tree.py`: `TV` (Privacy: Viewing Information Services with ACR / Live Plus / Viewing Data aliases, ads, voice) and `WEB` (General: Smart features; Data & Privacy: activity + ads; Security). `platform_of` picks tv / web from TV / remote / Gmail / computer / browser words.
- A TV / web run puts a plain plate under the screen (no unseen 3D phone) and no path chip (the screen shows its own path).
- Parser fixes found on the way: hyphenated names ("Interest-Based") match either way; a line only counts settings it says itself (the +3 s window had pulled the next line's "Privacy" into the hook); a setting named at the very end of a walk is tapped a little early instead of dropped.

### ✅ Step 6: hook, outro, balance (2026-12-08)
- **Roadmap** (`techhelp.hook_and_outro`): a hook line that promises the walks ("we'll look at the iPhone and the Samsung Galaxy", "first… then", or naming 2+ platforms) gets an "In this video" chip row (`pt_list` chips, left half), one chip per platform in walk order, each on its spoken word; with one platform, the settings themselves.
- **Recap**: the outro line ("that's it", "so…", "to recap", else the first line after the last walk) gets a "What we changed" checklist, one tick per walk's result (`run_result`: "Auto Blocker: ON", "Wired Accessories: Always Ask"). A "that's it" line is never swallowed into the last walk; the walk may run 1.5 s into it so its last tap lands.
- Both lists sit in the left half (`pt_list` now takes x / w / y; `side: "left"`) over a dark 3D phone on the right; the presenter (`host.left_card`) sits beside them. They never replace one of Review's own cards: a line that already has a graphic is skipped.
- **Hook rotation**: before the first walk (max 15 s) no 3D hold is longer than ~4 s (cut into ~3 s beats with new moves).
- **Balance pass**: no two 3D shots in a row with the same move; a note gives the mix (screen %, 3D %, Review cards kept). Slivers left by the cuts go to their neighbour.
- Not done on purpose: the "OFF/ON stamp" from the mix table (the owner rejected stamp-style text; the path chip already shows ON/OFF).

### Narration-match fixes (2026-12-08, owner: "narration saying x you are showing z")
- **Subject 3D** (`techhelp.subject_move`): a card line about a cable / charger / USB / port / accessories shows the USB-C port close-up (`port`); camera / photo → `lens_push`; screen / notifications → `screen`; buttons → `buttons`. The balance pass never overwrites these.
- **Right phone** (`techhelp.phone_for`): a line outside the walks shows the phone it names, else the first walk's phone (the hook had shown a Galaxy because the next line named Samsung).
- **Roadmap** switches the 3D phone on each chip's word (iPhone, then the Galaxy).
- **Switch timing**: when a tap opens a page whose switch the narrator then turns on/off, the row is tapped as its name ends and the switch 0.7 s later (`FOLLOW_GAP`), so it flips on "on", not in the next sentence.
- **Settings checked against today's software**: iOS 26 Settings › Privacy & Security › Wired Accessories (default "Automatically Allow When Unlocked", fixed in the tree; it was drawn as "Ask for New Accessories"); Samsung Settings › Security and privacy › Auto Blocker (blocks commands by USB cable) is current.

## Step 7: unseen scripts (2026-12-08)

Three new scripts (stop spam calls on iPhone + Samsung, turn off Gmail AI on the web, iMessage spam filter) went through planning with no hand fixes, and every line was checked. The fixes are general, in `product_trailer/techhelp.py` and `settings_tree.py`:

- Only lines with an action word tap. Explaining lines ("AI features will be gone") no longer flip settings back.
- Same-name rows (e.g. "Messages") are picked by context: the current page, then a descendant, then a linked row, then the shortest chain.
- "Open the Phone app" starts the walk at that app's page. The path chip then reads "Phone › Call settings ›…", not "Settings ›…".
- Opener lines ("First, on iPhone…") join their walk, on the same platform only. "So that's it" closing lines stay out of the walk.
- The recap lists every toggle and check change, named by page title or section header, and lands on the closing line.
- The roadmap is no longer blocked by word cards. The web tree gained the final "Save Changes" row.
- With a text-only voice-over, each line gets its own synthetic word timing.

Result: taps land 0.25–0.6 s after the word and the recaps are correct on all three. The spam film was rendered to `out/techhelp_unseen/spam_calls/`.

Still open:
- `rec:` real screen recordings.
- The Samsung Auto Blocker sub-options show ON while the master is Off; they should be greyed.

Hook fix (owner: "first 7 sec narration saying something else showing something else"):
- A hook line that names the problem now shows it on the phone's lock screen. Calls show missed spam calls, texts show scam texts, and email shows Gmail AI notices. The count follows the narration ("five spam calls" gives five), 3 by default.
- A follow-up line ("here's how to stop them") keeps the same screen.
- The notifications float just above the glass the whole shot, since a real phone model's glass would hide them if they settled.
- Tech Help's roadmap and recap lists are marked `cued`, so the general word-timing pass no longer re-times them. "Samsung Galaxy" is never said, so that pass used to light the chip early instead of on "Android".

## Graphics pass (2026-12-08, from docs/semantic_tech_growth_plan.md)

1. **Hook screens.** `techhelp.problem_of` / `problem_ui` add four new kinds:
   - listening: pulsing camera/mic dots card (uikit `indicator`)
   - tracking: map with pins dropping one by one (`map`)
   - storage: filling storage bar with "Almost Full" (`storage`)
   - battery: battery use by app (`storage` with %)
   Each sits over 2 notifications. Calls, texts and mail stay notifications only. All cards are opaque (`ui.solid`), and the 3D cards redraw each frame (product.mjs `LIVE_CARDS`).
2. **Zoom + red ring on the exact toggle.** `uikit_ios.iosTarget` gives the switch (or check row) being changed. In pt_screen:
   - a marker-style red ring draws round it from 0.5 s before the tap to 1.7 s after
   - a deeper punch-in (`zoom_toggle` 0.3)
   - the zoom centre is solved so the row's name and the ring always fit the panel (the zoom shrinks for long names)
   TV and web screens keep their own punch-in, with no ring yet.
3. **News card for money hooks.** `clipping_for` writes a spoken amount the way a headline prints it ("ninety-five million dollars" → "$95 million"). The card has `highlights` (several runs, money first, then the fear words), each swept on its own spoken word.

Proof: `out/techhelp_unseen/siri_money/`.

## How Spencer writes long scripts (2026-12-08)

Studied from captions: "phone is listening" (15:24, ~3,000 words, 7M views) and "iPhone battery" (17:34, ~3,400 words).
- **Pace:** about 195 words a minute, one take, no script read aloud. He narrates what his thumb does.
- **No intro:** no channel name and no "subscribe" at the start. "First off, we're going to go to Settings" comes at 0:31.

**Two long formats:**
1. **The hunt.** One question ("is my phone listening?") turned into a tour of every setting on the phone connected to it. That's 17 stops:
   - Talk to Siri, side button, Siri history
   - keyboard dictation, auto-punctuation
   - Voice Control, Sound & Name Recognition, Live Listen, Vocal Shortcuts, Always Listen for Siri
   - Tracking, Microphone, Speech Recognition, Analytics, Apple Advertising
   - App Privacy Report, Safety Check
   - the orange dot
2. **The list.** "25+ tips". Tip 1 is the instant fix for someone with the problem right now ("if you're losing battery right now, here's tip number one: Low Power Mode"). After that, every section starts "Another one…".

**Each stop is the same ~45 s loop:**
1. Spoken path, live: "if we scroll down a little bit… tap on that…"
2. The setting's name, read off the screen.
3. What it does, in plain words.
4. Why it fits the video's theme ("in order for that to work, it's always listening for that keyword").
5. A small real moment ("sometimes I accidentally hit it and it almost sends a text").
6. The choice, never an order: "if you don't use it, you can turn that off right here" (78 "you can / if you" in 15 minutes).

**Shape:**
- **Hook (0:00–0:30):** the title's question, an honest answer at once ("Yes, it actually is"), calm ("not in the scary way"), control ("you should be empowered"), and a roadmap that **saves one payoff for the end** ("the last thing… a little orange dot").
- **Order of stops:** easy and known (Siri), then hidden ("this is an interesting one"), then "probably the most important" (Privacy & Security), then a power tool (Safety Check), then the promised payoff.
- **Re-hook at about 60%:** "…ads that you think you just talked about. Isn't that weird? Is my phone listening to me?"
- **Outro, under 30 s:** answer the title again ("The answer's yes, but you can control it"), ask for questions in the comments, end.
- Small slips stay in ("accessibility, not accessories"), which feels human and trustworthy.

**Why long works here:** older viewers follow along with their phone in hand, pause and rewatch, so watch time grows naturally. Past 8 minutes, YouTube allows mid-roll ads.

**For our scripts:** 8–12 minutes = 1,600–2,300 words.
- Hook (5–6 lines with a saved payoff), then straight into "First, open Settings".
- 12–20 stops, each in the 6-beat loop.
- A re-hook at about 60%, and a 3-line outro.
- Every stop must exist in `settings_tree.py`, or the walk can't show it.

### Long-script writer (built 2026-12-08)

`product_trailer/techhelp_script.py`:
- **THEMES:** the stops for six topics (listening, tracking, battery, ai, spam, tv) on iPhone, Samsung, TV and web, in Spencer's order (easy, hidden, important, power, payoff). Every path is tested against `settings_tree.py`.
- **`prompt(topic, minutes, platforms)`:** the writer prompt (recipe, word budget, exact stops).
- **`check(text, minutes)`:** runs the real walk planner on the script and reports:
  - length
  - hook with a saved payoff, and no intro
  - how many settings the film will show changing
  - lines that name a change but get no screen
  - re-hook and outro
  - tone

To use it:
- **Studio MCP tools:** `techhelp_script_prompt`, `techhelp_script_check`.
- **Command line:** `python -m product_trailer.techhelp_script prompt|check`.

The settings tree gained the listening tour:
- **iPhone:** Talk to Siri, Keyboard dictation, the Accessibility listeners (Voice Control, Sound/Name Recognition, Live Listen, Vocal Shortcuts, Always Listen for Siri), Speech Recognition, App Privacy Report, Safety Check.
- **Samsung:** Bixby wake-up, Hey Google, keyboard voice input, Privacy controls, mic permissions.

Sample script: `out/techhelp_long/listening/script.txt`. Checker result: OK, 17 settings changed, 16 walks. Edge Andrew at +8% speaks ~220 wpm, so 1,550 words ran 7.1 min.

### Matching the reference in long films (2026-12-08)

The owner said the long sample didn't match the reference: the screen was cut at the corners, and an off-topic clip played at 4 s. Spencer's 7M video uses layout L4 for the whole tour: the whole phone with its bezel on a gradient stage, never cropped, one take. The fixes:

- **Stage (STAGE_MIN_S = 150 s and longer):**
  - `stage_runs` joins each phone's walks into one continuous take. The screen holds on the page between stops, so there are no cut-aways.
  - pt_screen `layout: "stage"` draws the whole phone at x = 0.4 on our own violet-blue gradient, with no zoom or crop. The red ring stays on each change, and the path chip sits on the right.
  - Screens cover 88% of the sample film (62% before).
- **No re-tapping:** `_once` never walks back to a switch already changed in the same walk. "If you turned off Talk to Siri earlier…" had flipped it back ON.
- **`on_topic`:** Review's colour line-up shot (three phone backs on a shelf, the 4 s clip) becomes the phone. Review's one-word cards ("Display", "Design", "Make It Yours") stay only where the narrator says them.
- **Path chip per change:** `path_chips` starts a new chip each time the path stops extending the last one (Settings > Privacy & Security > Microphone), so sibling pages never pile up in one chip.
- **Takes run through the explanation:** a take carries on for up to `STAGE_TAIL_S` (25 s) after its last tap, on the same phone, until the outro, "the last thing", or the next take. This stops a 3D gap opening while the narrator still explains a page.
- **Places are not settings:** `_not_places` drops "your/the home screen" and "lock screen", so "go to your home screen" no longer taps Samsung's Home screen row.
- Sample re-plan: iPhone stage 21–334 s (34 taps, 19 screens), Samsung stage 339–418 s (12 taps, 9 screens). Screens 92%, no Review cards kept.
- **Not built yet:** the presenter's rounded-square bubble bottom-left on the stage (reference L4). The host/own-recording placement still uses the side or round bubble.

### Every second matches its words (2026-12-08)

The owner rejected 3.6–9.8 s of the long sample: Review's three-colour phone backs and a turning phone played under "not in the scary way… when it's listening, what it does with that, and how to control it". `match_lines` (techhelp.py) now runs last in `apply_runs`:

- **Finding gaps:** it finds every stretch that only a Review 3D shot covers, meaning no walk, card, list or problem screen, and no close-up of the thing the words name.
- **Beats on the words** (`CUES` plus `problem_of`), each starting on its first word:
  - "a little colored dot", "in use", "starts recording": the mic-in-use card
  - "what it does with that", "history", "recordings": the History row ringed on its page
  - "how to control it", "turn it off": the walk's first switch flipping on its page
  - a problem word ("listening", "tracking"…): its lock-screen screen
  - "not … scary" (`_CALM`): the calm card ("Messages · Dictation", no alarming feed)
- **Short beats:** a beat under 0.9 s merges into the one before it.
- **Lead-ins:** "So let's take a look", or a line naming the next phone ("if you have a Samsung Galaxy…"), open the next take early.
- **No cue:** a stretch with no cue holds the screen before it.
- **Check:** the last note lists the stretches still unmatched. The sample shows none.
- **Unchanged:** plates (the presenter or the owner's recording) are never touched, and the screen dollies keep their move in `balance_pass`.

### Graphics on the stage (2026-12-08)

The owner asked why the style's graphics weren't used. The stage take removed every graphic except the subtitles. The Review graphics planner also only reads phone-review lines: it found 1 of 128 lines here, and that one was wrong. `stage_cards` now fills the empty right half of a stage take, using only what each line says:

- **Explainer card** (`pt_evidence`, new side-card position via `x`/`w`/`y`/`h`/`px`) on lines with no tap in them. The kicker comes from the line:
  - REPORTED: a source is named
  - BY THE NUMBERS: a number with a unit
  - WHAT IT DOES: a risk word such as sent, recording, stored or listening. "Always on" is lit first, and a negated word ("not recording") is never lit.
  - WHAT THIS DOES: "lets you", "this is the setting"
  - KEEP IT ON IF: "if you use…"

  The card shows the line's clause (at most 22 words), and its words build on the voice. Cards are at least 1.2 s apart.
- **Section tag** (`pt_tag`, bottom left) on each section of the main Settings page that the walk enters. A section visited again keeps its number.
- **Subtitles** on the stage sit under the cards (cx 0.755, maxw 0.37), clear of the phone.
- **Sample:** 10 cards and 9 tags.

### The presenter on the stage (2026-12-08)

This is the reference L4 bubble.
- **Where he appears:** during a stage take, the AI host's clip plays in a rounded square at the bottom left (`stageBubble`, side 0.34 H). The stage cuts a hole for it only while his clip is on (`bubble_at`, 0.3 s grow).
  - Engine: `page.js` frames the video shot (`frame_side: "stage_bubble"`) so his head and shoulders fill the square.
  - Planner: `host.place_beside` puts him there whenever a stage covers his line.
- **What stays on screen:** the explainer cards and section tag stay beside him (`STAGE_KEEP`). The section tag moves to the top left (`pt_tag top`).
- **Outside the stage:** in the hook and outro, the host stays full frame.
- **Sample:**
  - picture: the owner's front-on selfie
  - Flow set picture: a purple/blue tech studio, to match the stage
  - 21 host lines (the opening, each walk's first line, and "I would turn off…" lines)
  - output: `out/techhelp_long/listening_host/`

### Opening and flash fixes (2026-12-08, owner: "saying Samsung but showing Apple, flashes stars / purple")

- **Opening list:** the "In this video" list (the roadmap) now times each phone to the word that names it. Names the narrator doesn't say get no chip. The list may run past the 15 s hook, up to the first walk, so the Galaxy appears on "Samsung" (15.7 s) and no longer on "iPhone".
- **No flashes:**
  - Stage layers hard-cut (`fade_in`/`fade_out` 0). The engine's default layer fade showed the plate's starfield at each take start and between back-to-back hook screens.
  - Lead-ins open the take exactly on the word, with no 0.15 s sliver of an old shot left behind.
  - `_seal` leaves no holes or overlaps between shots.
  - Host clips end one frame early, so a clip never runs out of frames.
- **Check:** a frame audit (every 1/30 s: a shot exists, and a plate is always under a screen) found 0 bad frames.

### Motion and type on the stage (2026-12-09, owner: "the screen is stuck, no animation, no graphics, no typography")
- **Hook to the first walk:** a long film's hook now runs up to its first walk (at most 45 s, `HOOK_MAX_LONG_S`), so the problem screen and the roadmap fill it instead of one Settings page.
- **Search hook screen:** `problem_of` → "search": a uikit `search` card types a private query letter by letter, each letter flying to "Google" and "Apple" chips whose counters tick up.
- **One-phone roadmap:** the "In this video" chips are the parts of Settings the walks enter (`_walk_sections`: "Search · Safari · Privacy & Security"), each on its spoken word.
- **Camera:** the stage phone breathes (a slow push, `stage_breathe`) and punches in onto the exact switch as it flips (`stage_zoom`, 0.55), the switch drawn toward the frame's centre-left.
- **Cards:** an explaining line with nothing else to show gets a "GOOD TO KNOW" card; data words (typed, profile, cookies, location, ads…) count as risk words.
- **Big type:** a short punchy or data line (at most 9 words, not a step) slams in as 2-3 lines of italic display type beside the phone, a line per beat, the last in yellow (`pt_bigtype` `lines`).
- **Engine fixes:** clip footage numbers are fixed before the page sorts shots (a host clip added at the end showed stars); a setting name split across two lines ("Duck Duck | Go") still taps.
