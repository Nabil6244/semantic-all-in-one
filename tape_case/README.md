# Tape Case: real internal-affairs tapes, cut into a narrated case film

Built from the best part of seven rivals (their screens were compared on 2026-12-28). Our own code, colours (ink, amber, red) and layout.

| Taken from | What works there | How we do it |
|---|---|---|
| Red Tape / Black Tape | Cold open, short narrator breaks that give the viewer a job ("Listen for...") | `say` segments; the check warns when a chapter opening has no job |
| Bleakfile | Cuts to the footage being discussed while the interview runs | several `sources` in one case |
| Case File Cam | Opens on the incident itself; sound-only interviews get a moving waveform; names the speaker | open on the bodycam; `audio_only`; name tag over each caption |
| Exhibit A Cam | A running clock ("+2:24 since she hit the ground") | `clock` |
| The Bodycam Disagrees | A source line under every picture; documents with the key line marked | `label` on every source; `paper` card |
| Badge Unmasked | Case facts on screen | short cards only; their fixed side panel makes the tape small |
| **Nobody** | The officer's statements listed and marked CONTRADICTED / BACKED UP as the film goes on | `claims` card, our signature |

Not taken: AI-made faces of real officers, made-up quotes on thumbnails, narrators who call people corrupt or evil, one tape for 50 minutes with nothing added.

## Automatic
`python -m tape_case.auto` takes the best unused San Diego Police case (the department posts tapes and papers itself) to a finished film.
It downloads up to 3 GB, uses the signed-in Claude on this computer to write and fact-check, renders once and uploads nothing.
`--case "IA 2021-0651"` picks one, `--until script` stops before the render. Films: `~/.videogen/tape_case/films/`. List: `python -m tape_case.sources scan`.
Watch the film before you upload it: no program can promise that every private detail is gone.

## Make a film by hand
1. `python -m tape_case.render transcript tape.mp4` -> `tape.words.json` and a page to read.
2. Write `case.json` (format at the top of `case.py`).
3. `python -m tape_case.render check case.json`: STOP lines must be fixed, note lines should be.
4. `python -m tape_case.render film case.json` once; `--only 3-6` renders a part. Then `extras` for the thumbnail and YouTube text.

## Writing the case
- **Length** 25-45 min, 6-9 parts. Title: `[Rank] Says [small excuse], Then Internal Affairs [does one thing]`.
- **0:00-0:20** the incident or the strongest lines, no narrator. **By 0:20** the narrator: what they said, and what they do not know.
- **Each part**: narrator 25-55 words = what we have heard, one new fact, the coming question, a job for the viewer. Then tape.
- **Every 2 minutes** something of ours: a note, a card or a 25-45 word insert that puts two answers side by side.
- **Claims card** 3-4 times: same statements, updated marks. **Ending**: ruling card, punishment, what the records do not show, last line of tape.
- Narrator: 5-14 word sentences, roles not names, says what the record shows, never what someone is.

## What the check stops
No origin or proof for the tape; no outcome or an outcome without a source; a quote that is not on the tape word for word; a private name or
detail on screen or left in the sound; the narrator judging; a film without narration.
