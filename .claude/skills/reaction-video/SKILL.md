---
name: reaction-video
description: Make a TikTok reaction compilation from start to finish (American Tears / John Roberts style, UK supermarkets and cost of living, The Audacity Report style about Karens and entitled people): find topic clips without a VPN or TikTok login, write the narrator's script, get the owner's yes, render. Use when the user asks for an American Tears, UK tears, Audacity Report or TikTok compilation video, for more clips, or says the clip bank is empty or stuck.
---

# Reaction video, step by step

Run everything from the repo root with `/opt/miniconda3/bin/python` (called PY below; `.venv` cannot do it).
You write the script yourself in step 3.

## Hard rules
- Never ask the owner for a VPN, a TikTok login or links. Step 1 needs none of them.
- Show the plan and wait for the owner's yes before the first render. Any re-render needs a new yes.
- One collection at a time: TikTok refuses faster reading. Check with `pgrep -fl "m reaction.catalogue"`; never stop another chat's run.
- Never delete `out/reaction_bank`. Never commit or upload without being asked.
- `status='ready'` in the bank does NOT mean on topic. Only clips from `catalogue.fitting()` count.
- Do not work around a bot check, a login wall or a CAPTCHA.

## 1. Collect the clips

    PY -u -m reaction.catalogue "<topic>" --niche <niche> --want <minutes x 3, at most 60>

Run it in the background; it can take many minutes, longer while other videos render. Each creator's page is only read in full once.

| Video | --region | --category | --niche |
|---|---|---|---|
| American Tears | USA | "Housing and rent" | housing |
| | USA | "Jobs and layoffs" | work_money |
| | USA | "Retirement" | retirement |
| | USA | "Cost of living" | cost_of_living |
| Audacity Report | USA | "Entitled people and rude customers" | entitled |
| UK | UK | "Supermarkets and cost of living" | uk_cost |

- Word the topic the way people speak, with real names: "supermarket prices going up: Tesco, Asda, Aldi food shop".
- Keep the topic text IDENTICAL in every step: Claude's marks are stored per topic text.
- The last line says how many clips fit. Too few? Run it again once (left-over creators are read), then use a wider topic or make a
  shorter video. Tell the owner the real number; never fill up with clips that do not fit.
- A subject not in the table: add its topics and everyday phrases to `reaction/topics.py` (NICHES + TOPICS), and its category to REGIONS in
  `reaction/runner.py` and CATEGORIES in `ui/reaction_section.py` (the same names in both).

## 2. Gather

    PY -m reaction.runner "<same topic>" --region <r> --category "<c>" --source auto --minutes <m> --folder out/reaction/<slug> --only gather

This writes `prompt.txt` (the rules and every clip, sentence by sentence, with its views and comments) and `request.json`. If too few clips fit, it collects more first,
so the one-collection rule applies here too.

**Facts first: no facts, no script.** Before this step collect 10 to 15 facts in `out/reaction/<slug>/facts.txt` and pass `--facts` with it.
At least 4 of them are real cases told as a tiny story (who, what they did, what it cost them), the rest are rules viewers can use and
fresh official numbers. Open the source page itself for each (EEOC, HUD, BLS, court news, GOV.UK), write its name and date after the
fact, and say "a settlement" when no court decided. Without them the narrator can only repeat the clips, and that is why people leave.

## 3. Write the script

Read ALL of `prompt.txt` and follow its rules. Write the JSON reply to `out/reaction/<slug>/answer.txt`. Besides those rules:
- Leave out clips that only touch the topic (a Christmas dinner, a food bank vlog) even though they are in the list.
- The best full story comes first, right after the opening; the second best in the last fifth. Choose by story, then comments, then views.
- Keep the payoff of every story inside the cut. Split one or two strong stories: stop at the tense moment, come back later.
- The narrator is about a quarter of the video (10 to 30 seconds at a time) and never recaps: a fact, a real case, what happened next, the
  other side. No sums or estimates of your own. Take a position where the facts support one.
- Every host line has "about": the clip id of the person it talks about, or "other" (the story of somebody not in the clips, like a court case; put it in a line of its own). It decides whose
  picture is on screen; without a safe one the renderer shows a soft blurred picture with the narrator's words.
- One real disagreement: two clips that see it differently, the fact that tests both, then a yes/no question in the middle of the video.
- CHECK lines of kind "story" are about people leaving (a recap, a long stretch without the narrator, nobody who returns): fix them too.
- Every number must be said in a clip or be in the facts. Whisper mishears prices: leave out a number that looks odd.
- Two videos planned at the same time must not share clips (clips are only marked as used after a render).

Then check it, and correct `answer.txt` until no CHECK line is left:

    PY -m reaction.runner "<same topic>" --folder out/reaction/<slug> --only answer

## 4. Show the owner, then stop
Give the title, length, chapters, number of clips and people, the opening and the narrator's lines. Ask for a yes. Do not render before it.

## 5. Render once, after the yes

    PY -u -m reaction.runner "<same topic>" --folder out/reaction/<slug> --out out/reaction/<slug>/<slug>.mp4 --only render

In the background. It also makes the thumbnail (`.jpg`) and the YouTube text with every creator credited (`_youtube.txt`), and refuses when
the video exists already; `--again` is only for a re-render the owner said yes to.

## 6. Check and send
Check length, 1920x1080 and sound with ffprobe; look at about 8 frames (cards readable, nothing covering a face, no TODO text); listen for
swearing that was not bleeped. Send the mp4 to the owner and say honestly what you did not check. Report a fault, do not re-render it.

## When something is wrong
| You see | Do |
|---|---|
| "TikTok asked us to slow down" | Normal: what was read is kept. Run it again later. |
| "Your IP address is blocked from accessing this post" | That one post is closed here. It is skipped by itself. |
| "web search ... did not work" / "not signed in" | Claude Code is signed out on this Mac: the owner signs in. Saved creators still work. |
| Transcribing takes a minute a clip | Another job is using the Mac. Wait; never stop other people's jobs. |
