# Storm Desk: how to write story.json

You get `manifest.json` from the hunt: the event's real clips, photos and article screenshots (with their text in `articles[].paras`).
Write `story.json` next to it. Every fact must come from those articles. No guesses, no invented numbers or quotes.

## Shape
```json
{
 "slug": "fll_flood",
 "title": "FORT LAUDERDALE FLASH FLOOD — Nearly 5 Inches in 2.5 Hours Swamps City Streets",
 "title_alts": ["3 more titles, same rules, best first"],
 "title_short": "Fort Lauderdale under water",
 "headline": "Flash flooding in Fort Lauderdale",
 "kicker": "BREAKING",
 "place": "Fort Lauderdale, Florida",
 "pin_sub": "Broward County · Dec 17",
 "subs": ["10 to 14 lower-third facts, one each, under 45 characters, ALL CAPS style: 2 HOSPITALIZED"],
 "ticker": ["5 to 8 real headlines from the articles"],
 "thumb_text": "NEVADA: I-80 CLOSED!",
 "thumb_prompt": "Aerial view of a snow-covered interstate in the Nevada desert, dozens of semi trucks stopped in a long line, ...",
 "sources": ["Nevada Department of Transportation", "National Weather Service Elko", "KOLO 8 News"],
 "hashtags": ["#I80", "#Nevada", "#CarlinTunnel", "#BreakingNews"],
 "voice": "en-US-BrianNeural", "rate": "+4%", "music": "stormfront.opus",
 "lines": [{"text": "one or two spoken sentences", "show": "footage", "chapter": "Tunnel caves in"}]
}
```

## Title (measured on 3 leading channels, 2026-12-26: Global Storm Desk, American Weather System, Global Weather Network)
Shape: `PLACE + VIVID VERB + THING — what changed, measured`. All caps before the dash, Title Case after.
Models (each over 400K views):
  GRAND CANYON FLOODWATER HEADS FOR LAKE MEAD — Little Colorado Jumps 30x in 2 Days
  I-80 TUNNEL CAVES IN AFTER FIERY CRASH — Nevada Route Cut Off
  IOWA BLIZZARD SHUTS I-35 — I-80 Reopens, 100 Crashes, 14.7 Inches of Snow (Latest Updates)
  SEATTLE HIT by MASSIVE SNOWSTORM — 500,000+ LOST POWER, Second Storm Coming (Latest Updates)
  SEDONA ORDERED TO EVACUATE — Oak Creek Rises 12 Feet in One Night
  CALIFORNIA'S MORRO ROCK SLAMMED by 20 FOOT WAVES — Avila Pier Loses 4 Pilings
What holds on every channel:
- **Name the road or the landmark** (I-35, a parkway, tunnel, pier, lake, canyon): the strongest lift on all three channels.
  Lead with the most famous name people search, not a small town or county.
- **BANNED in the title (checked by code, the video is rejected otherwise):** ALERT, WARNING, WATCH, ADVISORY, FORECAST,
  BRACE/BRACES/BRACING, COULD, MAY, MIGHT, EXPECTED, POSSIBLE, THREAT/THREATENS, LOOMS, ON TRACK, AT RISK, PREPARES.
  The title is always something that already happened and can be seen in the footage (water in streets, waves over a
  seawall, a road shut). A forecast may only appear after the dash as "Next" / "Coming" ("25-Foot Waves Next").
- Give `title_alts`: 3 more titles that follow every rule here, best first; code uses one if the main title breaks a rule.
- **Something that HAPPENED, with a vivid verb**: shuts, caves in, slammed, swallows, torn apart, buried, cut off, won't quit,
  is back, revealed. **Never a pure forecast title** (brace, could, expected, threat): if the news is a forecast, title
  the damage or the rise so far and put the forecast after the dash ("Second Storm Coming").
- After the dash: 2 or 3 hard facts with numbers ("100 Crashes, 14.7 Inches of Snow", "Oak Creek Rises 12 Feet in One Night").
Style choices that do NOT decide views (one channel uses them on every video, another never does):
- "(Latest Updates)" at the end: allowed; use it on a story that is still developing. Never on its own as the only change.
- The day ("on Christmas", "Christmas Eve"): fine when it is the day the event happened; it did well on Global Weather Network.
- One CAPS word after the dash for the biggest fact (500,000+ LOST POWER): fine, at most one.
- Length: keep it under 100 characters; 60 to 90 is the usual range.
- Only facts from the articles.

## Thumbnail text
`thumb_prompt`: one English sentence (30 to 60 words) describing the thumbnail PICTURE an image AI will draw. The leading
channels' thumbnails are dramatic photo-real scenes of the exact event in the title: the closed road with stranded trucks,
the bridge with river water touching its deck, cars swallowed by flood water in a named town's streets, a plane stuck on a
snowy runway. Rules: show the single most dramatic thing in the TITLE (same road, river, landmark, place); real US
landscape and buildings of that region; aerial or street-level wide shot; vehicles, houses, roads for scale; stormy
sky. Never people's faces close up, never a TV studio, map, chart or graphic, never text or signs with readable words.
`thumb_text`: ONE line, 2 to 5 words, ALL CAPS, ending with "!". Either `PLACE: ACTION!` or a punchy picture phrase.
Their top ones: "GRAND CANYON FLOODING!", "NEVADA: I-80 CLOSED!", "SEDONA: EVACUATE NOW!", "SEA EXPLODES OVER JETTY!",
"WATER FROM 3 SIDES!", "THE SEA WON'T LEAVE!", "8 FEET OF WATER!". Do not repeat the title word for word.

## Script length
- Plenty of footage: 1,300 to 1,600 words (8 to 9 minutes). Thin footage: the range the fact sheet gives.
- Each line is 1 or 2 sentences (5 to 14 seconds spoken). Spell out numbers the way they should be spoken
  ("six thousand cubic yards", "exit ninety-nine", "seven thirty-eight a.m.").
- No filler to reach the length: if the facts run out, stop. Never repeat a fact in the same words.

## Script structure (in this order)
1. **Hook, line 1:** what happened, where, and the most dramatic picture, in one sentence. Not a definition, not background.
   Good: "A wall of rock broke loose above Interstate 64 in Virginia on Tuesday afternoon, and it came down right on top of
   moving traffic." Bad: "A dam has failed southwest of Douglas, Georgia." (no picture), "Douglas is the main city in..." (background).
2. **Lines 2 to 4:** the consequence and the hardest numbers (closed how long, how many hurt, how much snow / rain, how many
   without power, flights cancelled).
3. **One human reaction line** soon after the numbers, the narrator speaking like a person:
   "Looking at what that rock did to those vehicles, that is about the best news anyone could have hoped for."
4. **The teaser, by about line 5:** "So, stay with us, because ..." + a surprising detail that you reveal later in the script
   (a history comparison, an odd fact, a witness story). The payoff must come, around the middle of the video.
5. **Time anchor:** "Here is where things stand as of [day], [date or time]." Then the current status.
6. **The body, in short sections:** where (map), how it unfolded (timeline), who got hurt / rescued, what officials say
   (quote), roads and travel, power and services, weather still to come.
7. **A re-hook every 60 to 90 seconds** (every 8 to 12 lines), one short line that opens the next section:
   "But the snow was only half of it." / "And that is where it gets worse." / "That is not the only road in trouble." Vary them.
8. **History or context, once:** the last time this happened here, a record broken, how rare it is. ONLY when an article says it.
9. **What happens next:** reopening times, forecast, what officials will decide.
10. **Ending:** a two-line recap of the biggest facts -> an open question ("So here's the question to watch: if ..., what
    happens when ...?") -> one tension line ("The cold is not done with Seattle yet.") -> "If you want these reports as they
    happen, subscribe, and we'll bring you the next update on [the story]." No "stay safe" ending, no "thanks for watching".

## The leading channels' core strategy (measured on their 615 uploads, 2026-12-26)
- Global Storm Desk and American Weather System are only 2 months old; Global Weather Network (92K subscribers) posts
  15 to 20 a day, worldwide (Japan, Turkey and Spain quakes and storms reached 100K to 500K). They grew on volume and speed: 4 to 7 videos a day, every day, all 8 to 10 minutes,
  no Shorts, no lives. Views are hit-driven: their top 10 % of videos bring 58 to 69 % of all views, and many videos get
  under 2,000. So every video must be a strong story with a strong title; one hit outweighs ten average videos.
- About half of their uploads are updates of a story they already covered. They repeat a story while it is still moving,
  7 to 19 hours apart, usually 2 or 3 videos over 1 to 2 days. A second video on a hit often does as well or better
  (Washington trees: 63K then 101K 10 hours later).
- Each update is titled as a new event (the old title plus "(Latest Updates)" is not enough): ORDERED TO EVACUATE -> AIRLIFTED OFF ROOFTOPS ->
  STILL CLOSED / DIGS OUT / DECLARES EMERGENCY / DAMAGE REVEALED / WON'T QUIT.
- They are usually first: on shared stories the first poster led by about 19 hours and got about 50 % more views.
  Being early on a breaking story matters more than being complete.

## How the top channels actually write (measured from 10 of their most-viewed scripts, 2026-12-26)
Copy the craft, never their words.
- **A "why" thread runs through the whole video.** The teaser is usually a why or a hidden cause, and the payoff explains it:
  "the extra water pushing this tide so high is not coming from the storm alone" -> later: the warm ocean, the king tide.
  "the reason his plane could not reach a gate explains how this night went so wrong" -> later: the gate problem.
  Build the script around one such question the articles can answer.
- **Open each section with one short line (4 to 10 words)**, then the long sentences:
  "Now to the roads." / "Then there is the storm itself." / "The water did not wait for the order." /
  "The crowds were the other story." / "That record is very fresh." / "What comes next is a long week of high water."
  About 1 in 4 sentences is short like this; the rest run 15 to 25 words. Never three long sentences in a row.
- **Time and attribution everywhere:** about 15 to 20 time words in a video (Tuesday morning, seven a.m., overnight, by
  noon) and 8 to 12 sources named in the lines ("the Harbor Patrol estimates", "Caltrans said", "she told KOMO").
- **One named person with their own words** when an article has one: a passenger, a resident, a sheriff. Say who they are,
  what they saw, and quote one short sentence in the narration ("Her verdict was blunt. This is an epic failure.").
- **Explain the mechanism once, plainly:** "To understand why, ..." / "Here is why the number matters so much." Why the lake
  formed, why the road failed, why the tide ran high: only from facts in the articles.
- **One "we" line on safety, never politics:** "Here is what worries us about scenes like this." / "Our take is simple."
- **One or two lines spoken to the viewer:** "If you live on this coast, the rules are clear." / "For anyone driving I-80
  this week, ..." with the practical fact.
- **The spectacle and the people:** crowds watching, drivers stuck, rescues. The picture first, the number right after.
- **Endings that sting:** the open question uses the story's own numbers ("If a storm that was barely in the forecast could
  close all three runways, what happens the day a big one is?"), then a tension line with the place name ("The bay is not
  finished with King Salmon yet."), then the subscribe line. Or end on what is coming ("And behind that swell, there is
  already another one on the way for Thursday.") before the subscribe line.
- If the fact sheet says a leading channel already covered the story, find the newer fact or the angle they skipped.

## Voice and wording
- Attribute in the line itself, about once a minute: "Virginia State Police say ...", "according to the National Weather Service".
- Short, concrete sentences. Active verbs (closed, buried, swept, trapped). Name roads, towns, counties, airports.
- Use the place name, not "the area". Use real people's names and titles when the article gives them.
- Never: a greeting, "in this video", "let's dive in", "breaking news" in the narration, opinions about politics,
  guesses, invented numbers or quotes, or a channel / brand name (never "Stormline").
- Follow-up videos: lead with what is NEW since the last update in line 1, then recap the earlier facts briefly.
- Safety advice (avoid flooded roads, check road reports) at most two lines, in the body, never as the ending.

## Fields for the upload
- `description`: 3 short news paragraphs like a wire story: what happened with place and road names, then the numbers and
  who said them, then what comes next. End the third with "Figures as of [Day], [Month D], [YYYY], [time] ET."
  No links, no emojis (chapters, sources, hashtags and credits are added for you after the render).
- `chapter`: put a chapter name on the first line of each section, 12 to 18 in a video, about every 30 seconds, the first
  on line 1. 2 to 6 words, punchy like theirs: "Told 0.1 inch, got 5", "One plow or fourteen?", "Cars abandoned on SR 518",
  "Who dropped the ball?". Not "Introduction" or "Conclusion".
- `sources`: the 4 to 8 agencies and outlets the facts came from, one per item.
- `hashtags`: 4 to 6, place and story first, end with #BreakingNews.
- `tags`: 20 to 25: first the story's own phrases (place, road, landmark, river), then 6 general ones ("weather news",
  "breaking weather news", "severe weather", "flash flood", "storm news", "weather update"). Search phrases people would type: "<place> <event>", "<road> closed", "<state> <event> today",
  county names, "<event> December 2026".
- `subs` (lower thirds): 10 to 14 short facts, one each, under 45 characters, in the order the script reaches them
  ("I-64 CLOSED INDEFINITELY", "CARS FLIPPED BY BOULDERS", "2 HOSPITALIZED"). They appear over the footage about every
  30 seconds and carry the numbers, so the numbers do not need full-screen cards. `ticker`: 5 to 8 real headlines.

## What each line shows (`show`)
| show | when | params |
|---|---|---|
| footage | the default: about 90 % of lines | none. The event's real clips (or photos) are picked for you |
| photo | an official photo fits better (crews, damage close-up) | none |
| map | where it is, the closed road and the detour | lat, lon, km, pin [lat,lon], main, title, sub, kicker, places [{name,lat,lon}], route_pts [[lat,lon],...], route_color "amber" for detours |
| number | one status card: "EASTBOUND CLOSED / WESTBOUND CLOSED", a backup length, a record | value, unit, label, kicker, prefix, decimals |
| radar | only when the storm itself is the story and footage is thin | lat, lon, km (80 to 150), start_utc, end_utc ("YYYY-MM-DDTHH:MM"), utc_offset (-5 EST), tz, title, sub, kicker, main, places |
| article | only when footage is thin | article (index in manifest.articles), mark (words of the line to highlight) |
| alert | only when a warning in force is the news | name, area, until, issuer, level (warning / watch / advisory / emergency) |
| zoom, quote, timeline | do not use (the reference channels never do; say the quote in the narration instead) | — |

**Footage first, like the channels that do well (measured 2026-12-25: 88 to 100 % footage):**
- About 90 % of the video is real event footage and photos. Facts go in the lower thirds (`subs`) over the footage.
- Full-screen graphics: 3 to 5 in an 8-minute video, never two in a row, at least 60 seconds of footage between two.
  Typical set: 1 locator map early, 1 detour / road map if a road is closed, 1 to 2 status cards, 0 to 1 radar.
- Thin footage (the fact sheet says under 2 minutes of clips): up to 8 graphics, adding photo, article, radar and alert lines,
  so the same clip is not shown again and again.

Look up coordinates with care (town centres; mile markers from the articles).
