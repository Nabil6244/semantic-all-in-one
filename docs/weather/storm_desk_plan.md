# Storm Desk style: plan (2026-12-18)

Reference: Global Storm Desk (US breaking disasters, ~54 uploads/week, 3–9 min, real event footage only).
Goal: one event in, a finished breaking-news video out, with **no stock footage at all**.

## Why our earlier attempts missed

| Theirs | Ours (Weather / News Doc) |
|---|---|
| Eyewitness TikTok / Facebook / X clips + official photos of *that* event | Pexels stock + YouTube news search only; stock as the fallback |
| One map, one lower third, one place pin | 24 required graphic kinds, map 25–79 % |
| Clips held 8–30 s | ~8 s browser captures cut into 5–12 s runs |
| Same-day, ~8 videos/day | CSV + own voiceover + data fetch + checks per video |

## Design rules

1. **No stock, ever.** Remove `stock` from the shot kinds. Uncovered gap → in order: another clip of the event, an
   official photo (slow push-in), radar loop, an article screenshot, a map, a still frame of a used clip with the place pin.
2. **Every clip names the event.** Caption/title must contain the place (town, road, county) or a unique event word
   (e.g. "I-64", "Chimney Rock"), and the post date must fall in the event window (−1 … +3 days). Otherwise dropped.
3. **Credit on screen** for every clip/photo (bottom-right: "Virginia State Police / official photo", "@handle / TikTok").
4. **Own branding.** Our own channel name, logo and colours. Same structure as the reference, never their look.

## Pipeline

```
event (headline, link, or auto feed)
  -> facts: place, road, date, hard numbers      (from the link / news text)
  -> script: STATE + EVENT hook, numbers early   (Claude writes it, 3-9 min)
  -> voice                                       (open question below)
  -> clip hunt  -> clip check -> clip plan
  -> render (16:9, blurred-sides for vertical clips, pin, breaking bar, credits, one map)
  -> title: "STATE EVENT — one hard number" + thumbnail frame
```

### Clip hunt (new: `stormdesk/hunt.py`)
- **Social:** Google `site:tiktok.com` / `site:facebook.com` / `site:x.com` + `"<place>" <event word>`, last 3 days.
  This search already works from here (Reaction Compilation, 2026-12-13). Downloads via `reaction.bank.download_clip`
  (yt-dlp); IP-blocked posts are skipped with a note.
- **Official:** state police, DOT, county emergency, NWS office pages / posts for the place → photos and clips.
- **Local TV:** existing `weather.newsdoc.harvest` (YouTube, upload-date filter), but pieces up to 30 s, not 8–12 s.
- All three run in parallel; results cached per event so a re-render asks nothing again.

### Clip check (`stormdesk/check.py`)
- Rule 2 above (place/event words + date window), dedupe by perceptual hash (the same TikTok gets reposted).
- Picture check with the existing `weather/footage_look.py` (CLIP): drop black/near-black and off-subject frames.
- Keep the 8–30 s best window per clip (`reaction/peaks.py` already finds windows).

### Graphics (owner, 2026-12-18): radar, newspaper screenshots, maps, high-end news graphics
**Mix target:** footage ~60 %, graphics ~40 % (radar + maps + articles + full-screen cards). No stretch of graphics
longer than ~12 s without a clip between, so it never turns into the old map-heavy Weather look.

1. **Radar** (weather events only): real past radar loop of the event window over the place, with warning polygons
   in their real issue times and storm-report dots. Already built: `weather/layers/radar.py` (IEM / NOAA loops),
   `warnings_archive`, `storm_reports`, `radar_legend.mjs`, `weather/autodata.ensure_storm_data` (picks window + states
   from the script). Storm Desk calls these through `python -m weather render`-style one-beat renders; no edits.
2. **Newspaper / article screenshots** (every event type): real screenshots of the news articles about the event,
   not drawn fakes. `stormdesk/articles.py`: search the place + event (last 3 days), open each article in headless
   Chrome, crop to masthead + headline + the key paragraph, then the card: page tilted slightly in 3D, slow push,
   the key sentence highlighted in yellow as the voice says it, outlet name + date in the credit.
   Look reference: `cinematic_explainer/war/graphics_lib.py` (article highlight, blurred clip backdrop) and
   `hometown/cards.py` `ht_headline` (clipping). Up to 3 outlets stacked/fanned for "everyone is reporting this".
3. **Maps** (several per video, not one):
   - satellite locator: US → state → place zoom with pin (opening);
   - route/closure map: road line in red, detour in yellow, mile marker, town labels (roads, rockslides, floods);
   - area map: flood zone / snow totals / outage counties shaded with values;
   - storm track: path line + time stamps (tornado, storm front).
   Sources: videokit `satellite` / `map` / `terrain`, pakMap stills, OpenStreetMap + USGS; source line on every map.
4. **High-end news graphics** (`stormdesk/look/`, our own design system, one style across all cards):
   breaking-news open sting, animated lower third with headline + sub-line, place pin with live clock,
   number cards (count-up: "59,000 customers", "4.9 inches in 2.5 h"), quote card with the official's name/title,
   timeline card (what happened hour by hour), side-by-side "then vs now" clip split, warning/alert card in NWS colours,
   ticker along the bottom with the other headlines of the day. Motion: 0.3–0.5 s eased slides, light glow, subtle
   grain; no typewriter / stamp / sweep / underline effects (owner rejected them, see graphics taste memory).

### Render (`stormdesk/render.py`)
- Vertical clips on a blurred, dimmed copy of themselves; credit line bottom-right on every clip/photo/article.
- Graphics drawn as an overlay track (PIL / weather-engine mjs) + full-screen card segments; ffmpeg join like
  `reaction/render.py` (videotoolbox, one encode).
- SFX: soft hits on card entries, news-bed music ducked under the voice (banned-SFX list applies).

### Speed
- One button / one Studio MCP call: `start_video(style="storm_desk", event=...)`; overnight queue for batches.
- Target: an 8-min video in ≤ 20 min wall time on this Mac.

## Isolation
New folder `stormdesk/` + a new app page. Imports from `weather/newsdoc`, `reaction`, `weather/footage_look.py`;
**no edits** to those (check `test_fixtures/*_protected.json` before touching anything shared).

## Build order
1. `hunt` + `check` + `articles` as a CLI on one real event (I-64 rockslide): report usable clips / photos / articles.
2. Look: the graphics set (lower third, pin, number, quote, timeline, alert, ticker, article card) as a one-frame-each
   sheet for the owner to approve before any video.
3. Maps + radar wiring; 2-min test video from step 1's material (one weather event too, e.g. a Florida flood, for radar).
4. Script + voice + titles; full 8-min video.
5. App page + Studio MCP `start_video` + overnight queue.

## Open questions for the owner
1. **Voice:** Chatterbox clone (which sample?), Edge voice, or you record?
2. **Channel name / logo / colours** for the branding.
3. **Event input:** you paste a headline/link, or the tool picks events itself from a feed (`weather/post/feed.py`)?
4. **Non-weather events** (plane landings, pileups, sinkholes) too, as the reference does?

## Status (built overnight 2026-12-18, uncommitted)
| Step | State | Where |
|---|---|---|
| 1 Hunt: articles + photos + clips | done | `stormdesk/news.py` (Google News RSS), `stormdesk/pages.mjs` (headless Chrome), `stormdesk/hunt.py` |
| 2 Look: HUD + cards | done | `stormdesk/look.py` (STORMLINE 24 placeholder brand, `stormdesk/brand.json` to rename) |
| 3 Maps + radar | done | `stormdesk/maps.py`: satellite zoom, road/detour maps (OSRM lines), real NEXRAD radar loops (IEM archive) |
| 4 Script + voice + video | done | `stormdesk/render.py` (story.json -> Edge voice per line -> pieces -> HUD -> mp4), `stormdesk/story_prompt.md` |
| 5 Studio one-call | done | Studio MCP: `storm_desk_hunt`, `get_storm_desk_prompt`, `start_storm_desk`; CLI `python -m stormdesk.runner` |

How the hunt keeps footage clean (no stock, ever): local-station uploads only (copycat weather channels skipped), each upload cut
at its own scene changes, two frames per scene checked with Apple Vision (faces = studio / reporter, text = graphics, red slates,
dark frames dropped), station lower third + corner bugs cropped away, near-duplicate shots across stations dropped.
Search engines block scripted searches, so sources come from the Google News feed and the clips and posts the articles link.
Tests: `test_stormdesk.py` (timeline tiles exactly = voice sync, no stock, graphics broken up, outlet / copycat filters).

### Filters added after looking at the first renders (2026-12-18)
- Station map / traffic graphics (few flat colours + colour in the middle band) and red BREAKING slates are vetoed; grey night cameras pass.
- Every source must name the event (title/description); clips the articles embed are tried first; livestreams and >10 min sources skipped.
- Upload date is checked before downloading (old floods in the same city used up the budget); YouTube is searched newest-first too.
- Photos: carousel / related-story pictures skipped in the page reader, multi-headline captions dropped, portraits and graphics vetoed.
- Article screenshots: empty bands (a lead photo that never loaded) collapsed; crop starts at the headline's first line.
- Radar: all scans fetched in parallel with short timeouts; partial scans dropped; no radar at all -> plain map card.
- Lower thirds only over footage/photos; a card split by the 12 s graphics rule keeps 3.5-5 s.
- Global Storm Desk and copycats (American Weather System, Global Weather Network, Disaster Watch Channel) had the Fort Lauderdale
  flood up within hours: speed matters; an automatic event feed (open question) is the next lever.
