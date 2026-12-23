# Storm Desk: how to write story.json

You get `manifest.json` from the hunt: the event's real clips, photos and article screenshots (with their text in `articles[].paras`).
Write `story.json` next to it. Every fact must come from those articles. No guesses, no invented numbers or quotes.

## Shape
```json
{
 "slug": "fll_flood",
 "title": "FORT LAUDERDALE FLASH FLOOD — Nearly 5 Inches in 2.5 Hours Swamps City Streets",
 "title_short": "Fort Lauderdale under water",
 "headline": "Flash flooding in Fort Lauderdale",
 "kicker": "BREAKING",
 "place": "Fort Lauderdale, Florida",
 "pin_sub": "Broward County · Dec 17",
 "subs": ["4 to 6 sub-lines for the lower third, one fact each, under 60 characters"],
 "ticker": ["5 to 8 real headlines from the articles"],
 "voice": "en-US-AndrewNeural", "rate": "+6%", "music": "stormfront.opus",
 "lines": [{"text": "one or two spoken sentences", "show": "footage"}]
}
```

## Title
`STATE/CITY + EVENT — one hard number or the most surprising fact`. All caps before the dash, Title Case after it.

## Script
- 3 to 9 minutes: 450 to 1,400 words. Each line is 1 or 2 sentences (5 to 14 seconds spoken).
- Line 1 is the hook: what happened and where, in one sentence. No greeting.
- Put the hard numbers early: rainfall, how many hurt, cubic yards, customers without power, closure length.
- Then: where it happened (zoom + map), how big, who got hurt, what officials say (quote), how it unfolded (timeline),
  what happens next (reopening, forecast), what drivers or residents should do, sign-off.
- Spell out numbers the way they should be spoken ("six thousand cubic yards", "exit ninety-nine").

## What each line shows (`show`)
| show | when | params |
|---|---|---|
| footage | the default: about 60 % of lines | none. The event's real clips (or photos) are picked for you |
| photo | an official photo fits better (crews, damage close-up) | none |
| zoom | once, early: the US down to the place | lat, lon, km (30 to 60), main, state |
| map | where, road closures, detours, flood zone | lat, lon, km, pin [lat,lon], main, title, sub, kicker, places [{name,lat,lon}], route_pts [[lat,lon],...], route_color "amber" for detours |
| radar | weather events: the storm over the place | lat, lon, km (80 to 150), start_utc, end_utc ("YYYY-MM-DDTHH:MM"), utc_offset (-5 EST), tz, title, sub, kicker, main, places |
| number | one hard number | value, unit, label, kicker, prefix, decimals |
| quote | an official's exact words from an article | quote, who, role |
| timeline | how it unfolded, 3 to 5 steps | title, items [["TUE 3 PM", "what happened"], ...] |
| article | "outlets are reporting..." | article (index in manifest.articles), mark (words of the line to highlight) |
| alert | an NWS warning / watch in force | name, area, until, issuer, level (warning / watch / advisory / emergency) |

Rules: no two graphics lines in a row more than twice; at least one footage line between any three graphics.
At most 1 zoom, 2 to 4 maps, 1 to 2 radar (weather only), 3 to 5 numbers, 1 to 2 quotes, 1 timeline, 1 to 2 articles.
Look up coordinates with care (town centres; mile markers from the articles).
