"""The video styles as the picker groups them, plus the styles that exist only as a card (StarMap Cinema: the StarMap engine with
its Cinema option on). Pure data and small helpers, no Tk: app.py keeps STYLE_CHOICES / STYLE_BLURBS / STYLE_CARDS and only adds
what is here."""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Tuple

# (group title, styles in the order they are shown). A style missing from the app's choices (Weather when it is off) is skipped.
GROUPS: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("General", ("Normal video", "Story Motion", "Modern Tech News", "Overscaled", "Exp Solar")),
    ("Maps", ("pakMap", "Hybrid Map")),
    ("Space", ("StarMap", "StarMap Cinema")),
    ("Explainers", ("What If", "Explainer", "Rep Theory", "Product Trailer")),
    ("Documentary", ("War Documentary", "Enoch Template")),
    ("Specialist", ("Health Cinema", "Weather")),
)

STARMAP_CINEMA = "StarMap Cinema"
EXPLAINER = "Explainer"
PRODUCT_TRAILER = "Product Trailer"
STORY_MOTION = "Story Motion"
# styles of their own engine that app.STYLE_CHOICES does not list (their page lives in ui/): appended after the app's choices
STANDALONE: Tuple[str, ...] = (PRODUCT_TRAILER,)
# card-only style -> the style whose engine it runs (with its look switched on)
BUILT_ON: Dict[str, str] = {STARMAP_CINEMA: "StarMap", EXPLAINER: "Hybrid Map", STORY_MOTION: "Normal video"}

EXTRA_BLURBS: Dict[str, str] = {
    STORY_MOTION: "Normal video where the pictures never sit still: one picture per narration phrase, layered depth parallax, short links "
                  "between pictures, and a quality check after the render. Needs a dense CSV (one row per picture).",
    STARMAP_CINEMA: "StarMap with the What If documentary look: diagram plates where the map cannot explain, the spacecraft up close, "
                    "numbers as type, documentary photos with a source line, cuts in the narration's pauses.",
    EXPLAINER: "Explainer videos on a board: drawn clips, a narrator, captions. Planned from your narration (Hybrid Map's engine "
               "with the Explainer look).",
    PRODUCT_TRAILER: "Phone launch trailers built in code: the phone in 3D on a star field, one feature at a time, cut to your "
                     "music, a disclaimer card at the end. From a short feature CSV.",
}

# icon, one-line pitch, what it needs, what it suits (the same shape as app.STYLE_CARDS)
EXTRA_CARDS: Dict[str, Tuple[str, str, str, str]] = {
    STORY_MOTION: ("\u25B6", "Moving pictures that follow the voice", "A dense CSV (one row per picture) + your voiceover", "Story videos from AI stills"),
    STARMAP_CINEMA: ("✸", "StarMap with the What If documentary look", "A StarMap beat CSV", "Space stories told like a documentary"),
    EXPLAINER: ("\u270E", "Board clips, a narrator and captions", "Your voiceover", "Explainers on any topic"),
    PRODUCT_TRAILER: ("\u25AF", "A phone launch trailer, cut to music", "A feature CSV (+ music)", "Phone launches, concept trailers"),
}

# Roblox Cinema (ui/roblox_cinema_section.py, roblox-cinema-engine/): appended here so nothing above changes
ROBLOX_CINEMA = "Roblox Cinema"
STANDALONE = STANDALONE + (ROBLOX_CINEMA,)
GROUPS = tuple((title, names + (ROBLOX_CINEMA,) if title == "Documentary" else names) for title, names in GROUPS)
EXTRA_BLURBS[ROBLOX_CINEMA] = ("History told in a block-toy 3D world: planned from your narration into scenes, cast, vehicles, cameras and "
                               "tabletop maps, cut to your voice, with music and sound. From a story CSV or plain narration.")
EXTRA_CARDS[ROBLOX_CINEMA] = ("\u25A6", "History as a block-world film", "A story CSV or narration (+ voice-over)", "War and history stories")

# Cat Theory: the Rep Theory engine with the white cat theme (reptheory/theme.py "cat"); appended here so nothing above changes
CAT_THEORY = "Cat Theory"
BUILT_ON[CAT_THEORY] = "Rep Theory"
GROUPS = tuple((title, tuple(x for n in names for x in ((n, CAT_THEORY) if n == "Rep Theory" else (n,)))) for title, names in GROUPS)
EXTRA_BLURBS[CAT_THEORY] = ("Cat behaviour explainers told the Rep Theory way (hook, roadmap, claim, proof, try-it test, comment payoff) on a white "
                            "canvas: soft storybook cat pictures through Flow, study cards, equations and charts. No 3D.")
EXTRA_CARDS[CAT_THEORY] = ("\u2665", "Cat explainers on a white canvas", "Voiceover (scenes file optional)", "Cat behaviour, health and care")

# Carl Jung Theory: the Rep Theory engine with the old-master theme (reptheory/theme.py "jung"): oil paintings of Jung from his reference images, ideas, quotes
JUNG_THEORY = "Carl Jung Theory"
BUILT_ON[JUNG_THEORY] = "Rep Theory"
GROUPS = tuple((title, tuple(x for n in names for x in ((n, JUNG_THEORY) if n == CAT_THEORY else (n,)))) for title, names in GROUPS)
EXTRA_BLURBS[JUNG_THEORY] = ("Carl Jung and psychology explainers told the Rep Theory way, as one painted film: oil paintings of Jung made from your reference "
                             "images (assets/jung/refs), paintings of the ideas, quote cards with their real source, study and versus cards. No 3D.")
EXTRA_CARDS[JUNG_THEORY] = ("\u262F", "Jung explainers as a painted film", "Voiceover (scenes file optional)", "Jung, psychology, the shadow, archetypes")

# Elder Health Theory: the Rep Theory engine with the calm clinic theme (reptheory/theme.py "elder"): soft-colour pictures of older people, organ illustrations, a handwriting board
ELDER_THEORY = "Elder Health Theory"
BUILT_ON[ELDER_THEORY] = "Rep Theory"
GROUPS = tuple((title, tuple(x for n in names for x in ((n, ELDER_THEORY) if n == JUNG_THEORY else (n,)))) for title, names in GROUPS)
EXTRA_BLURBS[ELDER_THEORY] = ("Health advice for older viewers told the Rep Theory way on a calm light canvas with large, easy type: soft-colour pictures of "
                              "older people and of the organs through Flow, tips written on a whiteboard, study, number and warning cards. No 3D.")
EXTRA_CARDS[ELDER_THEORY] = ("\u271A", "Elder health advice, calm and clear", "Voiceover (scenes file optional)", "Senior health, heart, joints, sleep, diet")


# Survival: the Rep Theory engine with the field-guide theme (reptheory/theme.py "survival"): ink-and-watercolour frontier and family pictures, countdown / ranking / timeline cards
SURVIVAL = "Survival"
BUILT_ON[SURVIVAL] = "Rep Theory"
GROUPS = tuple((title, tuple(x for n in names for x in ((n, SURVIVAL) if n == ELDER_THEORY else (n,)))) for title, names in GROUPS)
EXTRA_BLURBS[SURVIVAL] = ("Long-form survival and preparedness explainers (countdowns, one-secret myth busters, place rankings, hour-by-hour timelines, "
                          "old-timer stories, gear that lies) on white paper: ink-and-watercolour field-guide pictures through Flow, number, rule and versus cards. No 3D.")
EXTRA_CARDS[SURVIVAL] = ("\u26FA", "Survival explainers in a field guide", "Voiceover (scenes file optional)", "Blackouts, winter, water, food, frontier skills")

# Slate: the Rep Theory page with its own planner, checks and drawing (reptheory/slate.py): hand-inked technical illustrations on a matte slate wall, HUD graphics in the empty side
SLATE = "Slate"
BUILT_ON[SLATE] = "Rep Theory"
GROUPS = tuple((title, tuple(x for n in names for x in ((n, SLATE) if n == SURVIVAL else (n,)))) for title, names in GROUPS)
EXTRA_BLURBS[SLATE] = ("Biomechanics and strength explainers as hand-inked graphic-novel illustrations on a matte slate wall: headlines, ring timers, load meters, "
                       "checklists and wrong / right splits in the empty side of the picture, brick red for errors and sage teal for correct form. Checked before it renders. No 3D.")
EXTRA_CARDS[SLATE] = ("\u25A7", "Inked biomechanics on a slate wall", "Voiceover + a scenes CSV", "Biomechanics, strength, sports science")

# Gym Diorama: the Rep Theory page with its own planner, checks and drawing (reptheory/diorama.py): Fern / Hoog matte 3D gym dioramas, HUD telemetry, journal receipts
GYM_DIORAMA = "Gym Diorama"
BUILT_ON[GYM_DIORAMA] = "Rep Theory"
GROUPS = tuple((title, tuple(x for n in names for x in ((n, GYM_DIORAMA) if n == SLATE else (n,)))) for title, names in GROUPS)
EXTRA_BLURBS[GYM_DIORAMA] = ("Lifting and biomechanics explainers as matte 3D gym dioramas with faceless plaster mannequins in a charcoal studio void: headlines, ring gauges, load meters, "
                             "protocol cards, wrong / fix splits and printed journal receipts for every cited study. Shot scales rotate every beat; checked before it renders; 1080p30 CRF 16.")
EXTRA_CARDS[GYM_DIORAMA] = ("\u25A3", "Matte 3D gym dioramas with HUD telemetry", "Voiceover + a scenes CSV", "Lifting form, biomechanics, sports science")

def with_extras(choices: Tuple[str, ...]) -> Tuple[str, ...]:
    """The app's choices plus the card-only styles, each right after the style it is built on."""
    out: List[str] = []
    for name in choices:
        out.append(name)
        out.extend(extra for extra, base in BUILT_ON.items() if base == name and extra not in choices)
    out.extend(name for name in STANDALONE if name not in out)
    return tuple(out)


def grouped(choices: Iterable[str]) -> List[Tuple[str, List[str]]]:
    """[(group title, [style, ...]), ...] for the styles in `choices`; a style no group lists goes into a last "More" group."""
    have = list(choices)
    seen = set()
    out: List[Tuple[str, List[str]]] = []
    for title, names in GROUPS:
        row = [n for n in names if n in have]
        seen.update(row)
        if row:
            out.append((title, row))
    rest = [n for n in have if n not in seen]
    if rest:
        out.append(("More", rest))
    return out


def group_of(name: str) -> Optional[str]:
    for title, names in GROUPS:
        if name in names:
            return title
    return None


# Voxel Map (ui/voxelmap_section.py, voxelmap-engine/): appended here so nothing above changes
VOXEL_MAP = "Voxel Map"
STANDALONE = STANDALONE + (VOXEL_MAP,)
GROUPS = tuple((title, names + (VOXEL_MAP,) if title == "Maps" else names) for title, names in GROUPS)
EXTRA_BLURBS[VOXEL_MAP] = ("A block-world 3D history map from a story CSV: real terrain, the camera flying from the globe down to ground scenes, "
                           "territory colours, captions, music, sound effects and your voice-over.")
EXTRA_CARDS[VOXEL_MAP] = ("\u25A9", "History on a 3D block-world map", "A story CSV (+ voice-over)", "War and history map stories")


# Rules Horror (ui/rules_horror_section.py, rules_horror/): appended here so nothing above changes
RULES_HORROR = "Rules Horror"
STANDALONE = STANDALONE + (RULES_HORROR,)
GROUPS = GROUPS + (("Stories", (RULES_HORROR,)),)
EXTRA_BLURBS[RULES_HORROR] = ("Narrated survival-rules horror in nine looks taken from nine reference videos: white line art on black, navy cartoon "
                              "(plane, cinema), bright filled rooms (mall, store, school) and underwater teal. Auto picks the look from the story's places, "
                              "with that reference's pacing and rule card. Cartoon people, filled rooms, glitches and a low sound bed, cut to your voice-over.")
EXTRA_CARDS[RULES_HORROR] = ("\u25D0", "Survival-rules horror, nine looks", "A story CSV + voice-over", "Rules and creepypasta-style horror stories")


# Kids Learn (ui/kids_learn_section.py, cartoon3d-engine/ + kids_audio/): appended here so nothing above changes
KIDS_LEARN = "Kids Learn"
STANDALONE = STANDALONE + (KIDS_LEARN,)
GROUPS = GROUPS + (("Kids", (KIDS_LEARN,)),)
EXTRA_BLURBS[KIDS_LEARN] = ("Preschool lessons with a friendly 3D host in a toy playroom: she talks to the child, presents toys, counts, chants on the beat "
                            "and waits for 'your turn', with captions, word cards, music and sound effects. From a lesson CSV; the voice is free.")
EXTRA_CARDS[KIDS_LEARN] = ("\u2605", "A preschool lesson with a 3D host", "A lesson CSV", "First words, counting, colours, chants")


# City Timelapse (ui/city_timelapse_section.py, citygrow-engine/): appended here so nothing above changes
CITY_TIMELAPSE = "City Timelapse"
STANDALONE = STANDALONE + (CITY_TIMELAPSE,)
GROUPS = tuple((title, names + (CITY_TIMELAPSE,) if title == "Maps" else names) for title, names in GROUPS)
EXTRA_BLURBS[CITY_TIMELAPSE] = ("A low-poly 3D city growing over the centuries on its real ground and water: houses rise street by street, landmarks "
                                "appear in their year, the camera never stops, with the year, population, era flag, titles and captions over music.")
EXTRA_CARDS[CITY_TIMELAPSE] = ("▲", "A city growing through history", "A story CSV", "How a city grew, era by era")


# Aviation (ui/aviation_section.py, aviation/): appended here so nothing above changes
AVIATION = "Aviation"
STANDALONE = STANDALONE + (AVIATION,)
GROUPS = tuple((title, names + (AVIATION,) if title == "Documentary" else names) for title, names in GROUPS)
EXTRA_BLURBS[AVIATION] = ("Airline business stories and flight reconstructions, the look chosen per sentence from your narration: fast real clips "
                          "and blue article cards for the news, a dark flight map with the route, holds, storms and a fuel / clock display for "
                          "the flight, slow beauty shots for the aircraft. From your voice-over, optionally with an aviation scenes CSV.")
EXTRA_CARDS[AVIATION] = ("✈", "Airline stories and flight reconstructions", "Your voice-over (+ optional scenes CSV)",
                         "Airline business, aircraft programmes, incidents")


# Ocean Predators (ui/ocean_section.py, ocean/): appended here so nothing above changes
OCEAN = "Ocean Predators"
STANDALONE = STANDALONE + (OCEAN,)
GROUPS = tuple((title, names + (OCEAN,) if title == "Explainers" else names) for title, names in GROUPS)
EXTRA_BLURBS[OCEAN] = ("Sea-predator explainers drawn in code: flat 2D sharks, orcas, whales, seals and squid act every sentence in one moving "
                       "underwater world, numbers become cards (counts, dot grids, clocks, calendars), studies a paper card, 'what would "
                       "you do' the diver's view, with joke props and orange keyword captions over a music bed. From your voice-over only.")
EXTRA_CARDS[OCEAN] = ("\u25C9", "Sea predators, drawn and explained", "Your voice-over", "Ocean animals, 'what scares X', deep-sea lists")


# Toon Tales (ui/toon_tales_section.py, toontales/): appended here so nothing above changes
TOON_TALES = "Toon Tales"
STANDALONE = STANDALONE + (TOON_TALES,)
GROUPS = tuple((title, names + (TOON_TALES,) if title == "Stories" else names) for title, names in GROUPS)
EXTRA_BLURBS[TOON_TALES] = ("Walt and Pip, two flat cartoon puppets, act out a ~40 s 'How X worked' Short on painted places that change with the "
                            "story: hook card, punch-ins, yellow key-word captions, sweat/sparkle/anger reactions, a WAIT break and music that "
                            "follows the beats. From a story plan written with Claude's toon-tales skill; places are painted once with Flow.")
EXTRA_CARDS[TOON_TALES] = ("\u263A", "Cartoon history Shorts with Walt and Pip", "A story plan (plan.json)", "How X worked, cons, hoaxes, trading psychology")


# Game Launch (ui/game_launch_section.py, game_launch/): appended here so nothing above changes
GAME_LAUNCH = "Game Launch"
STANDALONE = STANDALONE + (GAME_LAUNCH,)
GROUPS = tuple((title, names + (GAME_LAUNCH,) if title == "Documentary" else names) for title, names in GROUPS)
EXTRA_BLURBS[GAME_LAUNCH] = ("A big game launch, game vs real life: the official trailers side by side with the real places they copy, a "
                             "satellite map of the game's regions, chapter cards, glitch cuts and a synthwave bed, plus Shorts (one per "
                             "chapter) and a thumbnail. From a scenes CSV and the trailer files; the voice is free.")
EXTRA_CARDS[GAME_LAUNCH] = ("\u25B6", "Game trailers vs the real places", "A scenes CSV + trailer files", "GTA 6 Leonida vs Florida, any game set in a real place")


# Toy Vehicles (ui/toy_vehicles_section.py, toycolors/): appended here so nothing above changes
TOY_VEHICLES = "Toy Vehicles"
STANDALONE = STANDALONE + (TOY_VEHICLES,)
GROUPS = tuple((title, names + (TOY_VEHICLES,) if title == "Kids" else names) for title, names in GROUPS)
EXTRA_BLURBS[TOY_VEHICLES] = ("Bright 3D toy cars and trucks with faces on a toy playground. Songs: one sung verse per colour as a vehicle "
                              "changes colour (surprise egg, paint pour, garage, magic portal, new wheels, convoy). Stories: Zip, Hooky, "
                              "Splash and friends with a narrator and their own voices: stuck in mud, tow, wash, race, ramp jump, flat "
                              "tyre, hide and seek. 720p preview or 1080p final; the voices are free.")
EXTRA_CARDS[TOY_VEHICLES] = ("◉", "3D toy vehicles: colour songs and stories", "A colour list or a story file", "Colours, vehicles, friendship adventures")


# Kids Stories (ui/kids_stories_section.py, cartoon2d/): appended here so nothing above changes
KIDS_STORIES = "Kids Stories"
STANDALONE = STANDALONE + (KIDS_STORIES,)
GROUPS = tuple((title, names + (KIDS_STORIES,) if title == "Kids" else names) for title, names in GROUPS)
EXTRA_BLURBS[KIDS_STORIES] = ("2D cartoon kids episodes from a story file written for you: Channel 3 play adventures with Ms Lina, "
                              "Tobi, Rosie, Fizz, Pip, Dot, Nia and Poppy (a goal to find, rides, games, songs, a hero who gets "
                              "brave), and Ms Molly learning episodes. Generate voices every line and checks the story; Render "
                              "draws, mixes and exports. The voices are free; no Gemini, no Flow.")
EXTRA_CARDS[KIDS_STORIES] = ("\u263A", "2D cartoon kids stories", "A story file (.kidstory)", "Play adventures, lost-and-found quests, learning songs")

# Stickman (ui/stickman_section.py, stickman/): appended here so nothing above changes
STICKMAN = "Stickman"
STANDALONE = STANDALONE + (STICKMAN,)
GROUPS = tuple((title, names + (STICKMAN,) if title == "Explainers" else names) for title, names in GROUPS)
EXTRA_BLURBS[STICKMAN] = ("Faceless stickman explainers drawn in code: two stick figures act out every spoken line with 40 poses, 77 "
                          "props and 8 places picked from the words, spoken-word captions, a calm bed and effects. Five looks (Ink "
                          "Paper, Chalk Dark, Colour Pop, Retro TV, Night Thriller), 16:9 or a native 9:16 Short. From a script, a "
                          "Stickman CSV, or both; the voice is free.")
EXTRA_CARDS[STICKMAN] = ("\u2659", "Stickman explainers and Shorts", "A script or a Stickman CSV", "Habits, money, psychology, 'why you...' explainers")


# Prepper Host (ui/prepper_host_section.py, prepper_host/): appended here so nothing above changes
PREPPER_HOST = "Prepper Host"
STANDALONE = STANDALONE + (PREPPER_HOST,)
GROUPS = tuple((title, names + (PREPPER_HOST,) if title == "Explainers" else names) for title, names in GROUPS)
EXTRA_BLURBS[PREPPER_HOST] = ("A talking-host prepper explainer, 'the exact cart I'd buy': the same AI host in every picture (Flow keeps his "
                              "face), split screen, a round host cam over b-roll, camera moves, product photo cards that pop in, math "
                              "rows that count up, checklists, bars, big numbers, chapter bumpers, his name bar and a thumbnail. "
                              "From a Prepper Host CSV or a script; the voice is free.")
EXTRA_CARDS[PREPPER_HOST] = ("\u2302", "Talking-host prepper explainers", "A Prepper Host CSV or a script",
                             "90 days without power, what to buy, store carts, emergency food and water")


# Food Files (ui/foodfiles_section.py, foodfiles/): appended here so nothing above changes
FOOD_FILES = "Food Files"
STANDALONE = STANDALONE + (FOOD_FILES,)
GROUPS = tuple((title, names + (FOOD_FILES,) if title == "Explainers" else names) for title, names in GROUPS)
EXTRA_BLURBS[FOOD_FILES] = ("A host-led countdown of real food stories, 'The Deadliest Candy Ever Sold': the same AI host (Theo) in every "
                            "clip, speaking his own lines in his Flow voice, #N item cards, maps that light up the place, rubber stamps, "
                            "case folders, headlines, big numbers that count up, flat icon explainers and word captions. From a Food "
                            "Files CSV or a script.")
EXTRA_CARDS[FOOD_FILES] = ("\u26a0", "Deadliest-food countdowns", "A Food Files CSV or a script",
                           "Deadliest candy, snacks, energy drinks, recalls, banned foods, chains that destroyed themselves")

# Skin Care (ui/skincare_section.py): the Food Files engine with a female host (Mia, Flow voice Aoede); appended here
SKIN_CARE = "Skin Care"
STANDALONE = STANDALONE + (SKIN_CARE,)
GROUPS = tuple((title, names + (SKIN_CARE,) if title == "Explainers" else names) for title, names in GROUPS)
EXTRA_BLURBS[SKIN_CARE] = ("A host-led skincare countdown, '7 Korean Anti-Aging Bottles Hiding at Walmart': the same female AI host "
                           "(Mia) opens the film and speaks her own lines in her Flow voice, #N product cards, price compares, "
                           "big numbers, ingredient explainers and word captions. From a Skin Care CSV (Food Files columns) or a script.")
EXTRA_CARDS[SKIN_CARE] = ("\u2728", "Skincare countdowns", "A Skin Care CSV or a script",
                          "Cheap vs luxury serums, anti-aging picks, ingredient label checks, best drugstore creams")


# PK (ui/pk_section.py): the Normal video engine with the Pakistan documentary recipe (Hybrid graphics + sound, CSV graphics, English
# on-screen text for Urdu narration, levelled voice and music); appended here so nothing above changes
from . import pk_section as _pk

PK = _pk.STYLE
BUILT_ON[PK] = "Normal video"
GROUPS = tuple((title, tuple(x for n in names for x in ((n, PK) if n == "Normal video" else (n,)))) for title, names in GROUPS)
EXTRA_BLURBS[PK] = _pk.BLURB
EXTRA_CARDS[PK] = _pk.CARD


# Motivation (ui/podcastcut_section.py, podcast_cut/): appended here so nothing above changes
MOTIVATION = "Motivation"
STANDALONE = STANDALONE + (MOTIVATION,)
GROUPS = tuple((title, names + (MOTIVATION,) if title == "General" else names) for title, names in GROUPS)
EXTRA_BLURBS[MOTIVATION] = ("A long podcast cut to a 30-38 min 'The Only N Minutes You Need To ...' motivation video: ads and small "
                             "talk left out, the strongest line first as a hook, a 'channel presents' card, the speaker's camera "
                             "alternating with dark mood b-roll matched to what is said, one-line captions, a watermark and a quiet "
                             "music bed. Titles, chapters, a thumbnail and optional 9:16 Shorts. From a YouTube link or a file.")
EXTRA_CARDS[MOTIVATION] = ("▶", "Podcast clips over mood b-roll", "A YouTube link or a podcast file",
                            "Huberman, Peterson, Dispenza, Shi Heng Yi style motivation cuts")


# Senior Trivia (ui/senior_trivia_section.py, senior_trivia/): appended here so nothing above changes
SENIOR_TRIVIA = "Senior Trivia"
STANDALONE = STANDALONE + (SENIOR_TRIVIA,)
GROUPS = tuple((title, names + (SENIOR_TRIVIA,) if title == "Explainers" else names) for title, names in GROUPS)
EXTRA_BLURBS[SENIOR_TRIVIA] = ("A calm, long quiz show for American viewers 60+ who play along on their TV: rounds that get harder, "
                               "a painted vintage picture per question, options that pop in as they are read, a countdown ring, "
                               "the answer reveal with a fun fact, score checks, a score ladder and a bonus question; the host Hal "
                               "in 5-6 Flow talking clips. Or an old-items picture quiz. From a Senior Trivia CSV; the voice is free.")
EXTRA_CARDS[SENIOR_TRIVIA] = ("\u2753", "Quiz shows for older viewers", "A Senior Trivia CSV",
                              "Could you pass a 1955 8th grade test, US history and civics tests, 50 states, old items")


# Doodle Survival (ui/doodle_section.py, doodle_ai/, agent_kit/looks/doodle_dark): appended here so nothing above changes
DOODLE_SURVIVAL = "Doodle Survival"
STANDALONE = STANDALONE + (DOODLE_SURVIVAL,)
GROUPS = tuple((title, names + (DOODLE_SURVIVAL,) if title == "Explainers" else names) for title, names in GROUPS)
EXTRA_BLURBS[DOODLE_SURVIVAL] = ("Day-by-day survival stories (zombie outbreak, end of the world) as a flat 2D cartoon at night. An AI "
                                 "signed in on this computer (Gemini CLI or Claude Code) makes the whole video through videokit: "
                                 "Scout the mascot, every scene drawn new from its sentence, lit rooms, line-icon cards, the DAY tag, "
                                 "music and effects. From a script; the voice is yours or free.")
EXTRA_CARDS[DOODLE_SURVIVAL] = ("☼", "AI-drawn survival story cartoons", "A script", "Zombie outbreak days, trapped in a farm, end-of-the-world nights")

# AI Director (ui/ai_director_section.py, agent_kit/): an AI agent (Claude Code or Gemini CLI) makes the video itself with the
# Video Kit; appended here so nothing above changes
AI_DIRECTOR = "AI Director"
STANDALONE = STANDALONE + (AI_DIRECTOR,)
GROUPS = tuple((title, names + (AI_DIRECTOR,) if title == "Documentary" else names) for title, names in GROUPS)
EXTRA_BLURBS[AI_DIRECTOR] = ("Claude or Gemini makes the whole video by itself from your script and voiceover: real 3D land and "
                             "seafloor (seas that drain or flood), 3D rock cut-aways, maps, real footage and animals, short "
                             "punchy text, every scene timed to the narration, music and sound effects. Test the first 2 minutes first.")
EXTRA_CARDS[AI_DIRECTOR] = ("\u2726", "Claude or Gemini directs the whole video", "A script (+ your voiceover, or a free voice)",
                            "Science and history documentaries, explainers")


# City Planning: the AI Director page with the city_lens look set (ui/ai_director_section.py PRESETS); appended so nothing above changes
CITY_PLANNING = "City Planning"
STANDALONE = STANDALONE + (CITY_PLANNING,)
GROUPS = tuple((title, names + (CITY_PLANNING,) if title == "Maps" else names) for title, names in GROUPS)
BUILT_ON[CITY_PLANNING] = AI_DIRECTOR
EXTRA_BLURBS[CITY_PLANNING] = ("Why a city is built the way it is (worst downtown, a freeway nobody can fix, a city with no zoning): "
                               "real satellite maps darkened with a glowing orange outline on the place being talked about, "
                               "rings and routes drawn on, big orange numbers, paper cards for laws, news and comparisons, a 3D "
                               "block city, plenty of real footage of that city with place tags, a calm bed and matching city "
                               "ambience. Claude or Gemini makes it from your script and voiceover; test the first 2 minutes first.")
EXTRA_CARDS[CITY_PLANNING] = ("🏙", "City planning documentaries on satellite maps", "A script (+ your voiceover, or a free voice)",
                              "Worst designed downtown, a highway that can't be fixed, why a state has no main city")


# Geo Brief: the AI Director page with the geo_brief look set (ui/ai_director_section.py PRESETS); appended so nothing above changes
GEO_BRIEF = "Geo Brief"
STANDALONE = STANDALONE + (GEO_BRIEF,)
GROUPS = tuple((title, names + (GEO_BRIEF,) if title == "Documentary" else names) for title, names in GROUPS)
BUILT_ON[GEO_BRIEF] = AI_DIRECTOR
EXTRA_BLURBS[GEO_BRIEF] = ("Geopolitics and war news analysis (why Russia wants the Donbas, Crimea just went dark, a deal nobody "
                           "mentions): every sentence is drawn as its own picture - the bridge losing its span, the tanker, the "
                           "fuel pump stuck at 20 litres, the Kremlin at night - plus dark maps with coloured countries, glowing "
                           "routes and strike marks, and briefing cards for people, quotes, documents and numbers. No ready "
                           "templates and no repeated pictures. Claude or Gemini makes it from your script and voiceover; "
                           "test the first 2 minutes first.")
EXTRA_CARDS[GEO_BRIEF] = ("🛰", "Geopolitics news, drawn from every line", "A script (+ your voiceover, or a free voice)",
                          "War, sanctions, summits, front lines, supply routes")


# Small Print: the AI Director page with the small_print look set (ui/ai_director_section.py PRESETS); appended so nothing above changes
SMALL_PRINT = "Small Print"
STANDALONE = STANDALONE + (SMALL_PRINT,)
GROUPS = tuple((title, names + (SMALL_PRINT,) if title == "Documentary" else names) for title, names in GROUPS)
BUILT_ON[SMALL_PRINT] = AI_DIRECTOR
EXTRA_BLURBS[SMALL_PRINT] = ("The full story behind a claim (why Russia wants Crimea, why Greenland belongs to Denmark), told in acts "
                             "on old paper: simple cartoon people act out every line in painted places, old decrees and treaties "
                             "with a wax seal and the one highlighted line, pinned handwritten notes, index cards, typewriter words "
                             "and vintage pastel maps. Every picture is drawn for its own sentence; no templates, no repeats. "
                             "Claude or Gemini makes it from your script and voiceover; test the first 2 minutes first.")
EXTRA_CARDS[SMALL_PRINT] = ("📜", "The full story on old paper", "A script (+ your voiceover, or a free voice)",
                            "Why X wants Y so badly, who really owns a place, a treaty's fine print")


# Reddit Shorts (ui/reddit_shorts_section.py, reddit_shorts/): appended here so nothing above changes
REDDIT_SHORTS = "Reddit Shorts"
STANDALONE = STANDALONE + (REDDIT_SHORTS,)
GROUPS = tuple((title, names + (REDDIT_SHORTS,) if title == "Stories" else names) for title, names in GROUPS)
EXTRA_BLURBS[REDDIT_SHORTS] = ("Reddit-style story Shorts (9:16, ~55 s): a post card while the title is read, then big word captions "
                               "with the spoken word in yellow, over cartoon pictures that match the narration, each cut in on "
                               "its words with a slow push-in, music and whooshes. Pick a ready story or paste your own; the "
                               "voice is free and Flow paints the pictures once.")
EXTRA_CARDS[REDDIT_SHORTS] = ("\U0001F4AC", "Reddit story Shorts", "A story (title + text)",
                              "Am I the jerk, petty revenge, work stories, today I messed up")


# Money Desk: the AI Director page with the money_desk look set (ui/ai_director_section.py PRESETS); appended so nothing above changes
MONEY_DESK = "Money Desk"
STANDALONE = STANDALONE + (MONEY_DESK,)
GROUPS = tuple((title, names + (MONEY_DESK,) if title == "Explainers" else names) for title, names in GROUPS)
BUILT_ON[MONEY_DESK] = AI_DIRECTOR
EXTRA_BLURBS[MONEY_DESK] = ("White finance explainers (why housing froze, the car loan you still pay, why you pay twice for health care): "
                            "a suited cartoon host with a mustache presents every line on a pure white screen, with bold drawn objects "
                            "that act it out (a house getting chained and locked, a loan bill printing, cash flying out), pinned notes "
                            "with a red underline, big red number cards, charts that draw themselves and red alert marks. Every "
                            "picture is drawn for its own sentence; no templates, no repeats. Claude or Gemini makes it from your "
                            "script and voiceover; test the first 2 minutes first.")
EXTRA_CARDS[MONEY_DESK] = ("$", "Finance explainers with a suited host", "A script (+ your voiceover, or a free voice)",
                           "Housing, loans, insurance, taxes, prices, how money works")


# Prep Desk UK: the AI Director page with the prep_desk look set (the Money Desk look for UK emergency prepping); appended
PREP_DESK = "Prep Desk UK"
STANDALONE = STANDALONE + (PREP_DESK,)
GROUPS = tuple((title, names + (PREP_DESK,) if title == "Explainers" else names) for title, names in GROUPS)
BUILT_ON[PREP_DESK] = AI_DIRECTOR
EXTRA_BLURBS[PREP_DESK] = ("White UK emergency-prep explainers (the first 72 hours after the grid fails, a £100 blackout kit, cheap "
                           "survival food, winters without power): the same white look and suited mustache host as Money Desk, "
                           "with drawn streets going dark, sparking pylons, torches, candles, tins stacking up, empty shelves, "
                           "rising flood water, a UK map and a day counter. Every picture is drawn for its own sentence; prices in "
                           "£. Claude or Gemini makes it from your script and voiceover; test the first 2 minutes first.")
EXTRA_CARDS[PREP_DESK] = ("\u26a1", "UK prepping explainers with a suited host", "A script (+ your voiceover, or a free voice)",
                          "Power cuts, blackouts, floods, food shortages, winters, off-grid homes")


# Fed Case Files: the AI Director page with the fed_case look set (true-crime federal cases); appended so nothing above changes
FED_CASE = "Fed Case Files"
STANDALONE = STANDALONE + (FED_CASE,)
GROUPS = tuple((title, names + (FED_CASE,) if title == "Documentary" else names) for title, names in GROUPS)
BUILT_ON[FED_CASE] = AI_DIRECTOR
EXTRA_BLURBS[FED_CASE] = ("True-crime federal case documentaries (FBI raids a police HQ, a DEA agent on the cartel's payroll, the "
                          "lawyer whose firm was a Ponzi scheme): dark case-file cards with tall white caps and yellow tag chips, "
                          "cream subject files for every person, the indictment with the spoken line highlighted and a red FALSE "
                          "stamp, huge date cards, numbered 'what a jury will hear' lists, dark maps with pins, framed news footage "
                          "with source lines, word captions with the key word in yellow, chapter, subscribe and verdict cards. "
                          "Claude or Gemini makes it from your script and voiceover; test the first 2 minutes first.")
EXTRA_CARDS[FED_CASE] = ("\u2696", "True-crime federal case files", "A script (+ your voiceover, or a free voice)",
                         "FBI/DEA raids, corrupt cops and politicians, bribery, fraud, Ponzi schemes")


# Payback Stories: the AI Director page with the payback look set (cartoon neighbour-justice stories); appended so nothing above changes
PAYBACK = "Payback Stories"
STANDALONE = STANDALONE + (PAYBACK,)
GROUPS = tuple((title, names + (PAYBACK,) if title == "Stories" else names) for title, names in GROUPS)
BUILT_ON[PAYBACK] = AI_DIRECTOR
EXTRA_BLURBS[PAYBACK] = ("Cartoon neighbour-justice stories (the neighbour who flooded my yard, the HOA president who towed my truck, "
                         "and the cheap legal trap that got them): 3D cartoon houses, yards and shops, a flat cartoon cast whose "
                         "mouths move as they speak, a different free voice for every character (write 'Preston: ...' in the "
                         "script), tilted yellow stamps, day cards, highlighted rules, receipts, phones, camera footage, the final "
                         "bill and word captions. Claude or Gemini makes it from your script; test the first 2 minutes first.")
EXTRA_CARDS[PAYBACK] = ("\u2692", "Cartoon revenge stories, one voice each", "A script with speaker names (+ your voiceover, or free voices)",
                        "Bad neighbours, HOA fights, landlords, bosses, legal traps")


# You Story: the AI Director page with the you_story look set (the AI writes rows, the code makes the film); appended so nothing above changes
YOU_STORY = "You Story"
STANDALONE = STANDALONE + (YOU_STORY,)
GROUPS = tuple((title, names + (YOU_STORY,) if title == "Stories" else names) for title, names in GROUPS)
BUILT_ON[YOU_STORY] = AI_DIRECTOR
EXTRA_BLURBS[YOU_STORY] = ("Fast 'What if YOU...' cartoon stories: painted places seen from several angles, round-headed cartoon people who act every phrase, "
                           "big close-ups of objects, numbers on real things, one sound for every action, a new picture about every two seconds. A low-cost AI "
                           "(Sonnet or Gemini Flash) only writes short rows; the app checks them, Flow paints the places and objects once, and the app draws, "
                           "voices and renders the film. Write 'Grandpa: ...' in the script for people who speak. Test the first 2 minutes first. "
                           "Shape: a normal 16:9 video, or a 9:16 Short / Reel with big word captions; a story you already made becomes a Short without AI credits.")
EXTRA_CARDS[YOU_STORY] = ("\u263a", "What if YOU... cartoon stories, low credits", "A script (+ your voiceover, or free voices)",
                          "What if you..., survival, spy, school and family comedy stories")


# Home Countdown (ui/home_countdown_section.py, home_countdown/): appended here so nothing above changes
HOME_COUNTDOWN = "Home Countdown"
STANDALONE = STANDALONE + (HOME_COUNTDOWN,)
GROUPS = tuple((title, names + (HOME_COUNTDOWN,) if title == "Explainers" else names) for title, names in GROUPS)
EXTRA_BLURBS[HOME_COUNTDOWN] = ("Automatic 'Top 10 homes for sale' countdowns with a talking host: type a topic (or paste Zillow links, or "
                                "choose your own folder) and the app finds the houses, writes the script and edits it: #N stickers that "
                                "slam on, price counters, a US map that flies to the state and drops a pin, beds / baths / sq ft "
                                "counters, photo tours with feature chips, price-per-square-foot bars, the full ranking board, the "
                                "host's name bar, a subscribe pop and a thumbnail. No Gemini; listings from RealtyAPI.")
EXTRA_CARDS[HOME_COUNTDOWN] = ("\u2302", "Homes-for-sale countdowns with a host", "A topic, Zillow links or your own houses",
                               "Cheapest homes, mansions, lake houses, homes under $100K")

# Reaction Compilation (ui/reaction_section.py, reaction/): appended here so nothing above changes
REACTION = "Reaction Compilation"
STANDALONE = STANDALONE + (REACTION,)
GROUPS = tuple((title, names + (REACTION,) if title == "Stories" else names) for title, names in GROUPS)
EXTRA_BLURBS[REACTION] = ("Real people's short clips on one subject (rent, layoffs, retirement, supermarket prices), for the USA or the UK, "
                          "joined by a narrator: a cold open, chapters, number cards, verdicts, a credit for every creator, bleeped "
                          "swearing, a thumbnail and the YouTube text. Paste clip links or use saved creators; Claude, Gemini or any AI "
                          "chat (copy and paste) picks the stories and writes the lines, and you can edit all of it before the render.")
EXTRA_CARDS[REACTION] = ("\u275D", "Real people's clips with a narrator", "Clip links (TikTok, Instagram, Shorts) or saved creators",
                         "Rent went up, laid off after 20 years, UK supermarket prices")

# Hometown Countdown: the Hybrid Map engine with the countdown cards (hometown/, ui/hometown_section.py); hybrid/ is not changed
HOMETOWN = "Hometown Countdown"
BUILT_ON[HOMETOWN] = "Hybrid Map"
GROUPS = tuple((title, tuple(x for n in names for x in ((n, HOMETOWN) if n == "Hybrid Map" else (n,)))) for title, names in GROUPS)
EXTRA_BLURBS[HOMETOWN] = ("US-state countdown videos on the Hybrid Map engine: every item opens with a map pin on its town, then a #N card with "
                          "progress dots over the item's photo; timeline, law-and-stamp, then-vs-now and 1970s archive cards from real "
                          "Wikimedia Commons photos. The optional host works as in Hybrid Map. From a beat CSV with countdown rows.")
EXTRA_CARDS[HOMETOWN] = ("#", "Countdowns with map pins and #N cards", "A beat CSV + your voiceover (host optional)", "State lists, lost chains, local laws")
