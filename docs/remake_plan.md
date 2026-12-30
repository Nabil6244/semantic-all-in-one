# Remake plan: old hit topic, new style (2026-12-24)

Owner's idea: take a topic whose video did well about a year ago and bring it back with a new script and a new look.
Numbers are from YouTube search and channel pages on 2026-12-24; months are approximate.

## The example
| | Old video | Remake |
|---|---|---|
| Channel | Battle Archives | Verdane (13.9K subscribers, 13 videos) |
| Title | How Richard the Lionheart CRUSHED Saladin's 30,000 in Just 17 Minutes, Battle Of Arsuf | identical |
| Date, views | Dec 2025, 535K | 24 Nov 2026, 1.79M |
| Length | 32:44, about 5,750 words | 13:01, about 2,740 words |
| Look | AI-made realistic pictures | drawn 2D cut-out characters, illustrated map, 3D army scenes |
| Opening | promises ("by the end of this video...") | date, both armies, the danger and the outcome in 40 s |

## Same pattern elsewhere
| Topic | Old hit | New version |
|---|---|---|
| Battle of Dara | HistoryMarche 1.96M (2023); Ancient Warfare History 1.05M (Feb 2026) | Verdane 2.25M (Dec 2026) |
| Nobody lives in Western Australia | Geography By Geoff 2.70M (Dec 2025) | Geoff again 12.1M (Oct 2026); John Ryoko 1.20M (Nov 2026) |
| Spartans avenge the 300 (Plataea) | 607K, 533K, 459K (Dec 2025 - Mar 2026) | Aleksander Wolski 964K (Oct 2026) |
| German soldiers feared Americans | WW2 Explained 1.19M (Mar 2026) | History Haven 1.71M (Dec 2026) |
| Dying in every prehistoric era | Spinosnack 2.85M (Feb 2026) | BeyondTheBlue 4.28M (Oct), Ink Explainer 2.67M (Nov) |

## What the title does not do
- 24 videos in one search used the Arsuf "17 minutes" title. 4 passed 190K, one got 41K, **19 stayed under 2,500**.
- Verdane's own record: 8 of 13 above 180K, 4 under 20K. Montgisard was a 1.3M topic and its remake got 18K.
- So the topic gives a chance. The likely difference is the look, the tighter script and the thumbnail. We cannot see
  other channels' click rate or watch time, so this is a reading of the evidence, not proof.

## Rules for our remakes
1. Old hit: 200K+ views, 6+ months old, better if two or more channels hit with it.
2. Gap: no strong new version in English in the last 3 months.
3. A look the old video did not have. If we cannot name the difference in one line, skip the topic.
4. Own script from sources, never from the other video's transcript. About half the length, story starts in second one.
5. **Use the exact same title** (owner's rule, 2026-12-24). The video, script and thumbnail are ours.
6. Own thumbnail: one clear picture that shows HOW it happened. Never copy theirs.
7. Judge after 5 videos on one channel, not after one.

## First topics
### Geography, Hybrid Map (look is ready)
| # | Topic | Old hit | Direct new rivals | Working title |
|---|---|---|---|---|
| 1 | Eastern Oregon, Washington, Idaho | Geoff 2.15M (Dec 2024) | 16K | Why the Empty Side of Oregon Never Filled Up |
| 2 | Alaska | Map Pack 6.06M (Dec 2025) | 2K (one-town video 56K) | Alaska Pays People to Stay. Why Do They Leave? |
| 3 | Northern Maine / deep Northeast | Geoff 1.65M (Dec 2025) | 27K; a house-price video 221K | The Biggest Empty Space in the American East |
| 4 | Namibia | RealLifeLore 5.29M (2023) | 188K (different angle) | Why Almost All of Namibia Is Empty |

### Battles (needs a new look: paper cut-out characters + illustrated map + 3D army shots)
| # | Topic | Old hit | New rivals | Working title |
|---|---|---|---|---|
| 1 | Siege of Belgrade, 1456 | 890K, 356K, 250K | under 16K | The Fortress That Broke the Conqueror of Constantinople |
| 2 | Siege of Eger, 1552 | 785K, 405K | English under 1K; Hungarian 94K | How 2,000 Defenders Held Eger Against an Ottoman Army |
| 3 | Samurai vs Mongols | 829K (Dec 2025) | 107K | What Happened When the Mongols Met the Samurai |

Skip for now: Arsuf, Dara, Vienna, Gerdkuh, Carrhae (Verdane just did them), Plataea (964K remake in October),
prehistoric survival (several giant new versions).

The working titles above are replaced by rule 5: use the old hit's own title. Order: see Part 3.

## Finding more
`python3 agent_kit/remake_finder.py "topic one" "topic two"` prints old hits, new rivals and a verdict (OPEN, PROVEN,
WEAK). Always read the matches: it marked Patagonia OPEN because of an unrelated travel video.

---

# Part 2: why copies fail, why some work, and uncopied titles (2026-12-24)

## 27 videos with the Arsuf "17 minutes" title
| | Worked (5 above 40K, incl. the original) | Failed (22 under 2,500) |
|---|---|---|
| Channel's normal video | Verdane 264K; the other three measured 1.9K-6.2K | 1,000 or less on all 20 channels we could measure |
| Channel has had a hit | best video 141K or more on all four measured | best is 46K, most under 4K |
| Thumbnail | Verdane made a new one | 12 of the 19 we looked at reused the original's or Verdane's picture |
| Look | Verdane: drawn characters, map, 3D | the 3 we opened: AI pictures again, two with big captions |

Not proof of cause: Dose Of History (46K subscribers) reused the picture and still got 191K, and opened slowly like the
failures do. Channel strength matters most, then a visibly different video. We cannot see click rate or watch time.

Same on other topics: John Ryoko's Western Australia (1.20M) used a presenter at a road sign, not Geoff's red map.
Plataea's 964K version used its own picture; two others with stock layouts got 25K and 21K.

## Checklist (all must be yes)
1. Did the old video do at least 1.5x its own channel's normal views? (the topic won, not the channel)
2. No English version above 50K, also under OTHER titles?
3. Is our thumbnail a different picture, not the same one redrawn?
4. Is our look different in the first 5 seconds?
5. Does it fit the channel's other videos? One channel, one subject.
6. Dates, sides, danger and outcome within 40 s.

## Proven titles with no strong copy
"Strength" = views divided by the median of that channel's latest 30 videos.
| # | Original title | Channel, views | Strength | Best copy found | Our look |
|---|---|---|---|---|---|
| 1 | Here's Why So Many Pacific Islands Are Empty | Map Pack 546K (Jan 2026) | 14x | 15K | Hybrid Map |
| 2 | Why "Nobody" Lives In Eastern Oregon, Eastern Washington, or Idaho | Geography By Geoff 2.15M (Dec 2024) | 4.3x | 16K (one 71K travel film) | Hybrid Map |
| 3 | Why Nobody Is Moving to Japan's 4th Largest Island | Geography By Geoff 1.66M (Feb 2026) | 3.3x | 5K | Hybrid Map |
| 4 | When Two Destroyers Humiliated Hitler's Navy - Barents Sea 1942 | The Operations Room 940K (Jan 2026) | 1.7x | 564 (8K sleep video) | War |
| 5 | Why the Soviets never built a Blackbird | Found And Explained 695K (Mar 2026) | 1.7x | 295 | Aviation |
| 6 | Why Germany Has No Major Cities On The North Sea | Geography By Geoff 784K (Apr 2026) | 1.6x | 1K | Hybrid Map |

Idaho alone got a Geoff video (497K, Oct 2026), so keep #2 on Oregon and Washington.

Second row (weaker or less certain): Canadian snipers (615K, copies 4K, channel strength not measured); Blue whales
weren't the biggest (949K, 4.4x, same-title copies under 400, but similar whale videos are strong); Southern Illinois
(689K, 1.4x, copy 16K); Most of Brazil is empty (546K, 1.1x); HMS Beagle (657K, 0.7x, zero copies).

Already taken: wooden warships (Cutaway 937K this month under another title), submarine life, pirates' freezing nights,
Uruguay, how every Nazi general died, modern carrier vs Rome.

---

# Part 3: the formula and the first video (2026-12-24)

**Old hit + no strong copy + exact same title + a different style.**
Before choosing our style, open the old video and look. Never pick a style only because it is ready.
"Our look" = Hybrid Map in the Part 2 table is WRONG for map channels (Map Pack, Geography By Geoff): they already use
satellite maps, icons and stock photos, so Hybrid Map would look the same.

| Old look | Use instead |
|---|---|
| Satellite map, icons, stock photos | `small_print`: drawn characters acting on old paper maps |
| AI realistic pictures | drawn characters, illustrated map, 3D |

## Video 1: Here's Why So Many Pacific Islands Are Empty
- Old: Map Pack, 33 min, 546K. Satellite map with icons, stock photos, joking voice, a slow tour of island groups;
  the opening says "let's find out" and gives no answer. Thumbnail: a 3D island, a red arrow, "WHY NO ONE LIVES HERE".
- Ours: `small_print`, 12-14 min, one story: the "mystery islands", about 25 islands where people had lived and were
  gone before Europeans came. Opens on a dated moment. Different thumbnail: no arrow, no 3D island.
