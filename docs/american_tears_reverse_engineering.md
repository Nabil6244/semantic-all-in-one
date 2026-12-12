# American Tears (@AmericanTearsYT): reverse engineered (2026-12-12)

Studied: all 10 uploads (titles, stats, descriptions, auto-transcripts), 4 thumbnails,
and the 518K-view video frame by frame (`RrgyoPvO7w4`).

## 1. What the channel is
A **faceless TikTok-reaction compilation channel about US housing money pain**
(Section 8, rent hikes, mortgages, HOAs, downsizing retirees, contractors, food stamps).
About **90% of every video is other people's TikTok / news clips**. A narrator (no face)
adds 1-2 sentence bridges between clips, each carrying a public fact, a rule or a
"by our math" figure.

| Fact | Value |
|---|---|
| First upload | 2026-12-02 (channel is 10 days old) |
| Cadence | 1 long video **every day** |
| Length | 28:00-28:45, every time (about 1,700 s) |
| Words per video | about 5,100 (clips + narrator) |
| Subscribers | 1,760 |
| Views | 518K, 363K, 161K, 41K, 41K, 19K, 17K, 12K, 8K, 5.5K |
| Category | People & Blogs, 1080p30, no tags, no chapters |

The two Section 8 videos (518K + 363K) carried the channel. Section 8 + "getting caught /
evicted" is the proven topic. Comments are high (3,000 on 518K = 0.6%), so the videos
trigger arguments, and the outro asks for them.

## 2. Title formula
`[Group] [did/was supposed to X]… Now [Group] Are [Getting CAUGHT / EVICTED / Walking Out]`

- "Section 8 Was Supposed to Be a HAND UP… Now Tenants Are Getting CAUGHT"
- "Section 8 Was Supposed to Be TEMPORARY… Now Millions Are Getting EVICTED"
- "Retirees Sold the Big House to Downsize… Now It's BACKFIRING"
- "[Thing] Got WAY Too Expensive… Now [Owners/Buyers/Renters] [bad outcome]"

Rules: promise → reversal, an ellipsis in the middle, 1-2 words in CAPS, no numbers,
no question marks.

## 3. Thumbnail formula
- **3 faces side by side**, split by **slanted white diagonal lines**.
- Each face shows a strong emotion (shock, anger, crying), cropped from chest up. They look like
  **AI-regenerated photoreal versions** of people from the clips, not raw screenshots.
- Above each face, a small black label with one word in yellow: `ALL MY **PICTURES**`, `LOST MY **VOUCHER**`, `14 PEOPLE?!`.
- Along the bottom: a **red tag** (`SECTION 8`, `DOWNSIZING TRAP`) on top of a **white bar** with a huge
  black condensed serif headline (`TENANTS GETTING CAUGHT!`, `RETIREES ARE BROKE`).
- The thumbnail text is **different from the title** and finishes the story the title starts.

## 4. Structure of one 28-minute video
| Time | Beat |
|---|---|
| 0:00-0:20 | **Cold open**: 3 fast clip pieces cut mid-sentence (the strongest lines in the video: "$155 for rent", "all my pictures laid out on a table") |
| 0:20-0:45 | **Narrator thesis**: reacts to the hook in one line, gives the big stat ("The average household waits close to 30 months…"), then a **roadmap**: "We'll go through A, B, C, D… and end on [hopeful person]." |
| 0:45-27:00 | **6-8 chapters**, each with 4-8 clips (one per sub-topic in the roadmap). Clips run 20-90 s, uncut. After every 1-3 clips: a narrator bridge. |
| | **Open loop** early: "Keep that 2-year number in mind. We're coming back to it." |
| | Escalation lines: "And it gets worse." / "That's the version where people get a warning." |
| 27:00-28:30 | **Ending**: a hopeful or self-improvement clip ("I want off Section 8, tell me how"), then the narrator asks a **yes/no debate question** + "Tell me below and hit subscribe so you hear when that rule gets settled." |

About 45-60 clips per video (46 hard cuts measured on the 518K video, about 1 every 36 s).

## 5. The narrator (the only original writing)
- Only **250-550 words per video** (5-10%). One sample video has about 1,000.
- Every bridge does **one** of these jobs:
  1. **Fact-check / context**: "Agencies haven't been allowed to reissue these since the fall of 2023."
  2. **Rule citation**: "The regulations say whoever lives in the unit has to be approved by the housing agency."
  3. **Named source stat**: AARP, Turner Center at Berkeley, Foundation for Community Association Research, HUD.
  4. **"By our math"**: "about 16 times what those owners started out paying."
  5. **Tie-together**: "All three ran into the same rule."
  6. **A short human sum-up**: "She'd rather have a place to sleep than one more person calling her resilient."
  7. **Mild opinion / advice**: "I'd want the whole fee history in writing before listing anything."
- Tone: calm, neutral, a little dry. It never mocks the person in the clip. The **clips** carry the anger and opinions;
  the narrator stays the reasonable adult. Calm, likely TTS male/neutral voice.
- The description has a long legal disclaimer (fair use, "by our math", not advice, takedown offer).

## 6. Visual layout (measured from frames)
- 1920x1080 canvas. **Background = the same clip, scaled to fill, heavy Gaussian blur**.
- Clip in the centre in a rounded rectangle with a **thin royal-blue border (about #2B3BD9, 3-4 px)**:
  - vertical TikTok clip: height about 96% of the frame;
  - landscape/selfie clip: width about 55%, centred.
- The TikTok's own burned-in captions and watermark are kept.
- **Stat callouts** appear on the left of the clip while the narrator speaks:
  yellow tag (#FFD21F, black bold condensed text, chevron on the left) `30 MONTHS`
  + small white caption below ("average wait to lease with a voucher");
  a second stat in a **red tag** (`40,000+`). The number counts up (23 → 30 MONTHS).
- **Document screenshots** (state agency web pages, notices) shown in the same vertical frame when a clip mentions them.
- Cuts between clips: hard cuts or a short crossfade (one overlap dissolve in the first 10 s).
- No b-roll, no maps, no music video. The whole video is just the blurred clip frame plus callouts.

## 7. Audio
- Clip audio as it was recorded, levelled. Narrator over a paused or ducked clip.
- At most a very quiet music bed under the narrator; no SFX on cuts.

## 8. Why it works
1. **Topic = money fear + moral argument** (Section 8 "abuse" vs "need"). Both sides comment.
2. **Real people in real trouble**: high emotion, costs nothing to make.
3. **28 min every day**: long watch time, and a new channel gets a lot of tries quickly.
4. Narrator facts make it look like education, which is the defence for fair use and the reused-content rule.

## 9. How we would build it (new app style, "Reaction Compilation")
Most of it fits existing pieces (stock/footage finder, Whisper alignment, Edge/Chatterbox voice, card templates).
1. **Clip finder**: topic → search TikTok/YouTube Shorts/news (yt-dlp) → Whisper transcript → rank
   clips by hook strength + topic match → group into 6-8 roadmap chapters.
2. **Script writer**: hook (3 best lines) → thesis + stat + roadmap → one bridge per 1-3 clips using
   the 7 bridge jobs above (facts from public sources) → open loop → debate question outro.
3. **Renderer**: blurred same-clip background + blue rounded frame + yellow/red stat tags with count-up,
   document card, hard cuts; clip audio levelled, narrator ducks the clip.
4. **Thumbnail maker**: 3 emotion faces + diagonal slants + yellow-word labels + red tag + white headline bar.
5. **Title maker**: the promise → reversal formula in section 2.

## 10. Risks (read before copying the model)
- **Reused / inauthentic content**: about 90% of the runtime is other people's clips. YouTube can refuse or
  remove monetization for "reused content" even with commentary; 5-10% narration is thin. Our
  network plan's rule ("every video has a real, original script") is **not met** by this model as-is.
  To be safe: raise original narration to 30-40%, cut clips to the key 10-20 s, and add our own
  graphics and analysis between them.
- **Copyright claims / strikes** from clip owners; three strikes ends the channel. Their disclaimer
  does not stop a strike.
- **AI faces of real people** in thumbnails: a likeness and misleading-thumbnail risk.
  Use real frames from the clips (under fair-use commentary) or generic illustrated faces.
- The channel is only 10 days old; 2 hits out of 10 is promising but not proven yet.
