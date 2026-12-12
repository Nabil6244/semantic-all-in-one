# Video 1 — Can You Find All 5 Little Piglets?

Song pack for **ACE-Step 1.5** (acemusic.ai, or the Hugging Face Space as backup).
For each song: paste **Style** into the tags/style box, **Lyrics** into the lyrics box,
set **Length**, make 2–3 takes, keep the clearest one.

Save the MP3s here (exact names, so the pipeline finds them):

```
toddler_find5/video01_piglets/songs/song_a_where.mp3
toddler_find5/video01_piglets/songs/song_b_farm_sounds.mp3
toddler_find5/video01_piglets/songs/song_c_count.mp3
```

Where each song plays in the video:

| Song | Use | Time in video |
|---|---|---|
| A — Where Are the Little Piglets? | opening hook, and the chorus returns before each hunt round | 0:00–0:50, then 8 s chorus bits |
| B — Farm Sounds | middle: the other farm animals the piglets hide behind | after piglet 3 |
| C — Count With Me, One to Five | finale, all 5 piglets together | last 45 s |

**What makes a take good:** every word is clear, the singer stays slow,
no long instrumental intro (under 2 s), and the song ends cleanly (no fade
cut-off). If the words are mumbled, make another take; don't keep a mumbled one.

---

## Song A — Where Are the Little Piglets?

**Length:** 50 s

**Style:**
```
children's song, preschool, nursery, happy, playful, bright clear female vocal, slow clear singing, ukulele, glockenspiel, hand claps, light percussion, major key, 104 bpm, simple melody, clean mix
```

**Lyrics:**
```
[intro]
Oink oink!

[verse]
Down on the farm, the sun is high
Five little piglets say goodbye
They ran away to play and hide
Can you help me look outside?

[chorus]
Where are the piglets? Where, oh where?
Under the hay or over there?
Look up high and look down low
Oink oink, oink oink, here we go!

[verse]
Little pink noses, curly tails
Hiding by the buckets and the pails
Point with your finger, shout it out
Find a piglet, wiggle about!

[chorus]
Where are the piglets? Where, oh where?
Under the hay or over there?
Look up high and look down low
Oink oink, oink oink, here we go!

[outro]
Here we go!
```

---

## Song B — Farm Sounds

**Length:** 65 s

**Style:**
```
children's song, preschool, nursery, cheerful, bouncy, bright clear female vocal, slow clear singing, acoustic guitar, banjo, hand claps, light drums, major key, 110 bpm, call and response, simple melody, clean mix
```

**Lyrics:**
```
[verse]
Who is that behind the barn?
Who is singing on the farm?

[chorus]
The cow says moo, moo, moo
The duck says quack, quack, quack
The sheep says baa, baa, baa
And the piglet says oink, oink, oink!

[verse]
Who is that beside the gate?
Who is waiting, who can't wait?

[chorus]
The horse says neigh, neigh, neigh
The hen says cluck, cluck, cluck
The dog says woof, woof, woof
And the piglet says oink, oink, oink!

[bridge]
Can you say it? Say it loud!
Moo! Quack! Baa! Oink!

[outro]
Oink, oink, oink!
```

---

## Song C — Count With Me, One to Five

**Length:** 45 s

**Style:**
```
children's song, preschool, nursery, joyful, celebration, bright clear female vocal, slow clear singing, ukulele, xylophone, hand claps, tambourine, major key, 100 bpm, counting song, simple melody, clean mix
```

**Lyrics:**
```
[verse]
We found the piglets, every one
Now let's count them, this is fun!

[chorus]
One little piglet, two little piglets
Three little piglets, oink!
Four little piglets, five little piglets
Five little piglets, oink!

[verse]
Hold up your fingers, one to five
Clap your hands and do a jive!

[chorus]
One, two, three, four, five
Five little piglets, oink!
One, two, three, four, five
Thank you for helping, oink, oink!

[outro]
Bye bye!
```

---

## Made 2026-12-10 (acemusic.ai, model ACE-Step v1.5 XL — free download + commercial use)

| Final file | Take | Length | Whisper check |
|---|---|---|---|
| song_a_where.mp3 | t3 (70 s run) | 70 s | both choruses + verse 2 clear; **verse 1 skipped by the model in every take** → host SPEAKS verse 1 over the intro |
| song_b_farm_sounds.mp3 | t1 | 70 s | every line sung |
| song_c_count.mp3 | t2 | 50 s | every line sung (t1 only sang "one, two, three") |

Rejected takes stay in `songs/takes/`. Don't use the default "ACE Music v1" model: its downloads need Upgrade.

## Notes for the pipeline (no action needed from you)

- Whisper word timing on each MP3 → host lip-sync, claps on beats, karaoke words.
- Song C: each number sung (one…five) triggers the matching piglet hop + number card.
- Song B: each animal line cues that animal's 3D pop-in; the sung sound plays, no extra SFX on top.
- Songs are mixed by `kids_audio` under the host's speaking parts (music never covers speech).
