# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec for Semantic YT Studio (onedir, windowed).

Build:
  # Put ffmpeg in bin/ first (see bin/README.md), then:
  pyinstaller VideoGenerator.spec

Outputs:
  Mac:    dist/Semantic YT Studio.app  (then scripts/make_dmg.sh)
  Windows: dist/Semantic YT Studio/Semantic YT Studio.exe

Icons are generated from assets/logo.png (the square S mark) → AppIcon.ico / AppIcon.icns.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PyInstaller.building.api import COLLECT, EXE, PYZ
from PyInstaller.building.build_main import Analysis
from PyInstaller.building.osx import BUNDLE
from PyInstaller.utils.hooks import collect_all, collect_dynamic_libs

try:
    ROOT = Path(SPECPATH).resolve()  # noqa: F821 — injected by PyInstaller
except NameError:
    ROOT = Path(__file__).resolve().parent if "__file__" in dir() else Path.cwd()

BIN = ROOT / "bin"

datas: list = []
binaries: list = []
hiddenimports: list = []

for pkg in ("customtkinter", "faster_whisper", "ctranslate2", "tokenizers", "onnxruntime", "PIL",
            "requests", "websockets", "yt_dlp", "sounddevice"):
    try:
        pkg_datas, pkg_binaries, pkg_hidden = collect_all(pkg)
        datas += pkg_datas
        binaries += pkg_binaries
        hiddenimports += pkg_hidden
    except Exception:
        pass

binaries += collect_dynamic_libs("ctranslate2")
binaries += collect_dynamic_libs("onnxruntime")

# Bundle ffmpeg from bin/ (required for packaged builds)
if sys.platform == "win32":
    ffmpeg_src = BIN / "ffmpeg.exe"
else:
    ffmpeg_src = BIN / "ffmpeg"

if not ffmpeg_src.is_file():
    raise SystemExit(
        f"Missing {ffmpeg_src.name} — place it at {ffmpeg_src} before building.\n"
        "See bin/README.md"
    )

binaries += [(str(ffmpeg_src), "bin")]

# ffprobe probes audio/video metadata (required on Windows; also ship on mac/Linux
# when present so packaged builds never depend on a system ffprobe).
ffprobe_name = "ffprobe.exe" if sys.platform == "win32" else "ffprobe"
ffprobe_src = BIN / ffprobe_name
if ffprobe_src.is_file():
    binaries += [(str(ffprobe_src), "bin")]
else:
    raise SystemExit(
        f"Missing {ffprobe_src.name} — place it at {ffprobe_src} before building "
        "(same release zip / brew prefix as ffmpeg).\nSee bin/README.md"
    )

# generation with zero Node.js install required. Optional: Stock and Manual scenes
# work fine without it, so we only warn (not fail the build) if it's missing.
node_src = BIN / ("node.exe" if sys.platform == "win32" else "node")
if node_src.is_file():
    binaries += [(str(node_src), "bin")]
else:
    print(f"WARNING: {node_src} not found — packaged app will not have Flow/AI "
          f"generation available (Stock and Manual scenes are unaffected). "
          f"See bin/README.md.")

# Chatterbox voice clone (Voiceover tab): the packaged app builds Chatterbox's own Python 3.11 env on first use with a
# bundled `uv` (from the `uv` pip package in requirements-build.txt), then runs this worker script with that env's Python.
datas.append((str(ROOT / "voice_clone" / "chatterbox_worker.py"), "voice_clone"))
for _f in ("chatterbox_mlx_worker.py", "mlx_requirements.txt"):      # the same voice on Apple-chip Macs (MLX), also set up on first use
    datas.append((str(ROOT / "voice_clone" / _f), "voice_clone"))
datas.append((str(ROOT / "upload_videos.py"), "."))   # Uploads page: "Start here" runs it as its own process (--run-script)
# OpenVoice clone: the app carries no PyTorch, so OpenVoice runs in its own uv env from these plain source files
for _f in ("__init__.py", "engine.py", "chatterbox_engine.py", "house.py", "openvoice_worker.py"):
    datas.append((str(ROOT / "voice_clone" / _f), "voice_clone"))
for _f in sorted((ROOT / "voice_clone" / "ov").glob("*.py")):
    datas.append((str(_f), "voice_clone/ov"))
try:
    import uv as _uv
    binaries += [(str(_uv.find_uv_bin()), "bin")]
except Exception as _e:
    print(f"WARNING: uv not found ({_e}) — packaged app cannot set up Chatterbox. pip install -r requirements-build.txt")

# Bundle flow-engine/ (server.js, lib/*.js, config.js, package.json, and its
# pre-installed node_modules) as plain data files — Node/PyInstaller runs it
# with the bundled `node` binary above, no npm install needed at runtime.
# Skip docs / Vite trace UI / agent skills — unused at runtime (~few MB).
_SKIP_NODE_MODULE_PARTS = (
    "/README",
    "/CHANGELOG",
    "/LICENSE",
    "/NOTICE",
    "/ThirdPartyNotices",
    "/lib/vite/",
    "/lib/tools/skills/",
    "/.github/",
    "/docs/",
)


def _should_bundle_data_file(path: Path, root: Path) -> bool:
    rel = path.relative_to(root).as_posix()
    if "/node_modules/" not in f"/{rel}":
        return True
    lowered = f"/{rel}"
    if any(part in lowered for part in _SKIP_NODE_MODULE_PARTS):
        return False
    # Drop markdown / typescript declaration bloat inside node_modules.
    if path.suffix.lower() in {".md", ".map", ".ts"} and "/node_modules/" in lowered:
        # Keep .d.ts out; keep package.json / js / mjs / cjs.
        if path.name.endswith(".d.ts") or path.suffix.lower() in {".md", ".map"}:
            return False
    return True


FLOW_ENGINE_DIR = ROOT / "flow-engine"
if FLOW_ENGINE_DIR.is_dir():
    for f in FLOW_ENGINE_DIR.rglob("*"):
        if f.is_file() and _should_bundle_data_file(f, ROOT):
            rel_dir = f.parent.relative_to(ROOT)
            datas.append((str(f), str(rel_dir)))
else:
    print(f"WARNING: {FLOW_ENGINE_DIR} not found — Flow/AI generation will not be available.")

YT_ACQ_DIR = ROOT / "providers" / "youtube" / "acquisition"
if YT_ACQ_DIR.is_dir():
    for f in YT_ACQ_DIR.rglob("*"):
        if f.is_file():
            rel_dir = f.parent.relative_to(ROOT)
            datas.append((str(f), str(rel_dir)))
else:
    print(f"WARNING: {YT_ACQ_DIR} not found — YouTube browser capture will not be available.")

# Map scenes: map-engine/ (the Node renderer + its page) with only the four
# MapLibre runtime files it loads, and map_scene/data (bundled place borders,
# read next to map_scene/places.py at runtime).
MAP_ENGINE_DIR = ROOT / "map-engine"
_MAPLIBRE_FILES = ("package.json", "dist/maplibre-gl.mjs", "dist/maplibre-gl-shared.mjs",
                   "dist/maplibre-gl-worker.mjs", "dist/maplibre-gl.css")
for _name in ("render.mjs", "page.html", "page.js", "package.json"):
    _p = MAP_ENGINE_DIR / _name
    if not _p.is_file():
        raise SystemExit(f"Missing {_p} — map scenes must ship with the app.")
    datas.append((str(_p), "map-engine"))
for _name in _MAPLIBRE_FILES:
    _p = MAP_ENGINE_DIR / "node_modules" / "maplibre-gl" / _name
    if not _p.is_file():
        raise SystemExit(f"Missing {_p} — run `npm ci --omit=dev` in map-engine/ before building.")
    datas.append((str(_p), str(_p.parent.relative_to(ROOT))))
_MAP_DATA_DIR = ROOT / "map_scene" / "data"
for _p in list(_MAP_DATA_DIR.glob("*.json.gz")) + list(_MAP_DATA_DIR.glob("*.json")):
    datas.append((str(_p), "map_scene/data"))
if not (_MAP_DATA_DIR / "admin1.json.gz").is_file():
    raise SystemExit(f"Missing {_MAP_DATA_DIR} place data — run scripts/build_map_data.py.")
# War Documentary: the files its package reads at run time from cinematic_explainer/war/data (catalog, equipment images,
# portraits, the CSV prompt), kept at the same relative path in the bundle.
_WAR_DATA_DIR = ROOT / "cinematic_explainer" / "war" / "data"
for _p in sorted(_WAR_DATA_DIR.rglob("*")):
    if _p.is_file() and "__pycache__" not in _p.parts:
        datas.append((str(_p), str(_p.parent.relative_to(ROOT))))

# pakMap: pakmap-engine/ (the Node renderer for continuous satellite-map videos) with exactly the files it loads at
# run time (see pakmap/packaging.py, which is unit-tested). It shares map_scene/data (country outlines) and
# flow-engine's Playwright with the map scenes above.
sys.path.insert(0, str(ROOT))
from pakmap.packaging import engine_data_files  # noqa: E402

datas += engine_data_files(ROOT)
hiddenimports += ["gfx_templates"]   # pakmap.compile imports the universal template planner inside functions (gfx-core ships through engine_data_files)
hiddenimports += ["place_focus", "boundary_source", "gfx_extractors"]   # imported inside functions (pakmap.compile) or by gfx_templates: place-boundary highlighting
hiddenimports += ["normal_hybrid_style"]   # imported inside a function (app.py): Normal Video "Use Hybrid Map Graphics & Sound"
from normal_gfx.packaging import engine_data_files as normal_gfx_data_files  # noqa: E402

datas += normal_gfx_data_files(ROOT)   # gfx-overlay-engine/ (draws the gfx-core templates for Normal Video; gfx-core and Playwright ship above)
hiddenimports += ["normal_gfx", "normal_gfx.pipeline", "normal_gfx.planner", "normal_gfx.runner", "normal_gfx.composite"]   # imported inside functions (app.py)
hiddenimports += ["export_state", "hybrid_gfx_note"]   # imported inside functions (app.py, weather/whatif app_section): the Export job and the Hybrid graphics note
hiddenimports += ["startup_check"]   # imported inside app.main: the packaged-build startup check CI runs on the built app
hiddenimports += ["tk_thread_guard"]   # imported inside app.main / the main-thread pump: Tk cleanups from worker threads run on the main thread
hiddenimports += ["game_launch", "game_launch.runner", "game_launch.plan", "game_launch.look"]   # imported inside the Game Launch page's handlers
datas.append((str(ROOT / "game_launch" / "example_scenes.csv"), "game_launch"))   # the page's Example CSV
hiddenimports += ["stall_guard", "psutil"]   # imported inside app.main: the stall watchdog for stuck downloads / media tools
# Stickman: stickman/ (fonts, CSV prompt) + the kids_audio mixer it uses for the bed and effects; imported inside the Stickman page's handlers
for _p in sorted((ROOT / "stickman" / "assets").rglob("*.ttf")):
    datas.append((str(_p), str(_p.parent.relative_to(ROOT))))
datas.append((str(ROOT / "stickman" / "csv_prompt.txt"), "stickman"))
for _p in sorted((ROOT / "kids_audio" / "library").glob("*.*")):
    datas.append((str(_p), "kids_audio/library"))
hiddenimports += ["stickman", "stickman.runner", "stickman.rig", "stickman.poses", "stickman.looks", "stickman.timeline",
                  "stickman.draw", "stickman.render", "stickman.props", "stickman.places", "stickman.director",
                  "stickman.checker", "stickman.voice", "stickman.csvplan", "edge_voiceover",
                  "kids_audio", "kids_audio.mixer", "kids_audio.library", "kids_audio.synth", "kids_audio.lyric_align"]
# Prepper Host: prepper_host/ (CSV + script prompts, the shipped Dale host pack); imported inside the Prepper Host page's handlers
for _p in ("csv_prompt.txt", "script_prompt.txt"):
    if (ROOT / "prepper_host" / _p).is_file():
        datas.append((str(ROOT / "prepper_host" / _p), "prepper_host"))
for _p in sorted((ROOT / "prepper_host" / "hosts").rglob("*")):
    if _p.is_file():
        datas.append((str(_p), str(_p.parent.relative_to(ROOT))))
hiddenimports += ["prepper_host", "prepper_host.runner", "prepper_host.csvplan", "prepper_host.director", "prepper_host.flow",
                  "prepper_host.host", "prepper_host.render", "prepper_host.voice", "prepper_host.flowvoice"]
# Home Countdown: home_countdown/ (on the Prepper Host spine; the host pack, once made, ships from home_countdown/hosts)
if (ROOT / "home_countdown" / "hosts").is_dir():
    for _p in sorted((ROOT / "home_countdown" / "hosts").rglob("*")):
        if _p.is_file():
            datas.append((str(_p), str(_p.parent.relative_to(ROOT))))
hiddenimports += ["home_countdown", "home_countdown.runner", "home_countdown.listings", "home_countdown.script",
                  "home_countdown.render", "home_countdown.host", "ui.home_countdown_section"]
# Reaction Compilation: reaction/ (imported inside its page's handlers); its saved creators ship next to it, the clips never do
datas.append((str(ROOT / "reaction" / "creators.json"), "reaction"))
hiddenimports += ["reaction", "reaction.runner", "reaction.ai", "reaction.bank", "reaction.catalogue", "reaction.tools", "reaction.topics", "reaction.peaks",
                  "reaction.plan", "reaction.render", "reaction.look", "reaction.thumb", "reaction.host", "reaction.voice",
                  "agent_kit", "agent_kit.runner", "agent_kit.kit", "ui.reaction_section"]
# Hybrid Map host (hybrid_host.py, on the Prepper Host spine): its CSV prompt ships at the app root, next to the module
datas.append((str(ROOT / "hybrid_host_prompt.txt"), "."))
hiddenimports += ["hybrid_host", "ui.hybrid_host_section", "flow_shared_engine"]   # flow_shared_engine: host clips use the app's own Flow engine
# Hometown Countdown (hometown/, ui/hometown_section.py): Hybrid Map + countdown cards, imported inside the Hybrid panel's handlers;
hiddenimports += ["hometown", "hometown.apply", "hometown.cards", "hometown.look", "hometown.pictures", "hometown.prompt",
                  "hometown.render", "hometown.rows", "hometown.footage", "ui.hometown_section", "ui.hybrid_made_rows"]
datas.append((str(ROOT / "hometown" / "csv_prompt.txt"), "hometown"))   # its CSV prompt (read at runtime, never imported)
for _p in sorted((ROOT / "hometown" / "samples").glob("*")):
    datas.append((str(_p), "hometown/samples"))
hiddenimports += ["product_trailer.host", "ui.trailer_host_section"]   # Product Trailer Review host (same engine), imported inside handlers

# Senior Trivia: senior_trivia/ (CSV prompt, sample and episode CSVs); imported inside the Senior Trivia page's handlers
for _p in ("csv_prompt.txt",):
    if (ROOT / "senior_trivia" / _p).is_file():
        datas.append((str(ROOT / "senior_trivia" / _p), "senior_trivia"))
for _p in sorted((ROOT / "senior_trivia").glob("*/*.csv")):
    datas.append((str(_p), str(_p.parent.relative_to(ROOT))))
hiddenimports += ["senior_trivia", "senior_trivia.runner", "senior_trivia.csvplan", "senior_trivia.timeline", "senior_trivia.pictures",
                  "senior_trivia.host", "senior_trivia.render", "ui.senior_trivia_section"]
# Reddit Shorts: reddit_shorts/ (stories, picture beats, renderer); the ready stories' painted pictures ship with it
for _p in sorted((ROOT / "reddit_shorts" / "stories").glob("*/places/b*.png")):
    datas.append((str(_p), str(_p.parent.relative_to(ROOT))))
hiddenimports += ["reddit_shorts", "reddit_shorts.runner", "reddit_shorts.render", "reddit_shorts.paint", "reddit_shorts.story",
                  "reddit_shorts.stories", "reddit_shorts.beats", "ui.reddit_shorts_section"]
# Doodle Survival: doodle_ai/ runs the user's Gemini CLI / Claude Code with videokit (agent_kit_mcp.py + agent_kit/, the
# doodle_dark look pack); the MCP server needs a real Python on the machine, so the kit ships as plain files
for _p in sorted((ROOT / "agent_kit").rglob("*")):
    if _p.is_file() and "node_modules" not in _p.parts and _p.suffix in (".py", ".js", ".mjs", ".css", ".md", ".json", ".html", ".ttf", ".txt"):
        datas.append((str(_p), str(_p.parent.relative_to(ROOT))))
datas.append((str(ROOT / "agent_kit_mcp.py"), "."))
# AI Director: each look pack's preview pictures (preview.jpg sheet + thumb.png beside the Look pack choice)
for _p in sorted((ROOT / "agent_kit" / "looks").glob("*/*.*")):
    if _p.is_file() and _p.suffix in (".jpg", ".png"):
        datas.append((str(_p), str(_p.parent.relative_to(ROOT))))
for _p in sorted((ROOT / "agent_kit" / "looks").glob("*/icons.zip")):      # you_story's ready objects (Fluent Emoji, MIT)
    datas.append((str(_p), str(_p.parent.relative_to(ROOT))))
for _p in sorted((ROOT / "agent_kit" / "looks").glob("*/art/*.webp")):     # you_story's ready table and chair
    datas.append((str(_p), str(_p.parent.relative_to(ROOT))))
# ...and each look pack's own music bed (join reads <pack>/sound/bed.opus)
for _p in sorted((ROOT / "agent_kit" / "looks").glob("*/sound/*.opus")):
    datas.append((str(_p), str(_p.parent.relative_to(ROOT))))
hiddenimports += ["doodle_ai", "doodle_ai.runner", "ui.doodle_section"]
# Food Files: foodfiles/ (CSV + script prompts, samples, the Anton font) on the Prepper Host spine; imported inside its page's handlers
for _p in sorted((ROOT / "foodfiles").rglob("*")):
    if _p.is_file() and _p.suffix in (".txt", ".csv", ".ttf"):
        datas.append((str(_p), str(_p.parent.relative_to(ROOT))))
hiddenimports += ["foodfiles", "foodfiles.runner", "foodfiles.csvplan", "foodfiles.director", "foodfiles.check", "foodfiles.cards",
                  "foodfiles.icons", "foodfiles.maps", "foodfiles.look", "foodfiles.host", "foodfiles.render",
                  "foodfiles.wall_moments", "foodfiles.scene2d", "foodfiles.sources", "foodfiles.scriptcheck"]
# Skin Care: the Food Files engine with host Mia; her host.json, face and set pictures ship (same host on every Mac)
for _p in sorted(q for q in (ROOT / "foodfiles" / "hosts").rglob("*") if q.suffix in (".json", ".png")):   # face + set ship: same host on every Mac
    datas.append((str(_p), str(_p.parent.relative_to(ROOT))))
hiddenimports += ["ui.skincare_section"]
# Kids Stories: cartoon2d/ (the 2D cartoon engine) loaded by path from the page's handlers; every piece of a render runs as
# `<app> --run-script cartoon2d/render.py ...` (script_runner.dispatch), so its .py files ship as files, with the cast, props,
# hands, brand art and the packed stories. Backgrounds travel inside each .kidstory file, so art/bg does not ship.
for _p in sorted((ROOT / "cartoon2d").glob("*.py")):
    datas.append((str(_p), "cartoon2d"))
for _sub in ("cast", "art/props", "art/hands", "brand"):
    for _p in sorted((ROOT / "cartoon2d" / _sub).rglob("*")):
        if _p.is_file() and "__pycache__" not in _p.parts:
            datas.append((str(_p), str(_p.parent.relative_to(ROOT))))
for _p in sorted((ROOT / "cartoon2d" / "stories").glob("*.kidstory")):
    datas.append((str(_p), "cartoon2d/stories"))
hiddenimports += ["script_runner", "edge_tts", "kids_audio.chant"]
hiddenimports += ["autorun", "autorun.job", "autorun.driver"]   # imported inside app.main (SYT_AUTORUN): make_video.py jobs run by the installed app

# StarMap: starmap-engine/ (the Node renderer for space documentaries: three.js in the same Playwright browser) with exactly the
# files it loads, and the starmap package's catalogs and mission packs (see starmap/packaging.py, which is unit-tested).
from starmap.packaging import engine_data_files as starmap_data_files  # noqa: E402

datas += starmap_data_files(ROOT)

# What If: whatif-engine/ (shot renderer: 2D canvas + three.js models, the NASA models and textures it draws) and the whatif package
# (app.py imports it only inside methods, so every module is named; see whatif/packaging.py, which is unit-tested).
from whatif.packaging import data_files as whatif_data_files, python_modules as whatif_modules  # noqa: E402

datas += whatif_data_files(ROOT)

# Health Cinema: health_cinema/ (opt-in style; the Three.js anatomy renderer reuses StarMap's three.js, flow-engine's Playwright and the bundled Node/ffmpeg).
# The 3D model is NOT shipped (licence review pending): without it every 3D scene falls back to a text card. See health_cinema/packaging.py.
from health_cinema.packaging import data_files as health_data_files, python_modules as health_modules  # noqa: E402

datas += health_data_files(ROOT)
hiddenimports += health_modules(ROOT)   # app.py imports it only inside methods

# Rep Theory: reptheory/ (opt-in style; reuses the bundled ffmpeg, Pillow, numpy and fonts; its pictures ship in assets/reptheory; a user library in ~/RepTheoryAssets is optional). See reptheory/packaging.py.
from reptheory.packaging import data_files as reptheory_data_files, model_data_files as reptheory_model_files, python_modules as reptheory_modules  # noqa: E402

datas += reptheory_data_files(ROOT)   # the four bundled pictures (assets/reptheory)
datas += reptheory_model_files(ROOT)   # the 3D gym body for muscle clips (assets/reptheory_3d, Z-Anatomy CC BY-SA 4.0 with its notice)
from reptheory.packaging import prompt_files as reptheory_prompt_files  # noqa: E402
datas += reptheory_prompt_files(ROOT)   # its "Copy the CSV prompt" text
hiddenimports += reptheory_modules(ROOT)   # app.py imports it only inside methods

# Weather: weather-engine/ (its own page + weather layers; imports pakmap-engine/lib and MapLibre, which ship above) and the
# weather package's data and prompts (see weather/packaging.py, which is unit-tested).
from weather.packaging import data_files as weather_data_files, python_modules as weather_modules  # noqa: E402

datas += weather_data_files(ROOT)
hiddenimports += whatif_modules(ROOT)
hiddenimports += weather_modules(ROOT)   # app.py imports Weather only inside methods: name every module so none is missed

# Explainer: the narrator layers and the two OFL handwriting fonts (explainer/packaging.py, tested by explainer/spike/verify_m4.py) and every module of the package.
from explainer.packaging import data_files as explainer_data_files, python_modules as explainer_modules  # noqa: E402

datas += explainer_data_files(ROOT)
hiddenimports += explainer_modules(ROOT)   # app.py imports the Explainer director only inside methods

# Roblox Cinema, Voxel Map, Kids Learn (cartoon3d-engine): engine folders loaded by path at run time, the music beds they mix in,
# the Rules Horror prompts/samples and the extra three.js add-ons (engine_packaging.py, tested by test_engine_packaging.py).
from engine_packaging import data_files as engine_data_files_new, HIDDEN_IMPORTS as engine_hidden_new  # noqa: E402

datas += engine_data_files_new(ROOT)
hiddenimports += engine_hidden_new

# App logo (UI) + platform icons
# logo.png  = square "S" mark (topbar avatar + icon source)
# logo_wordmark.png = full lockup (login dialog, About & Ownership); _light = the light-theme lettering
# They must ship, or those surfaces silently fall back to plain text.
for _brand_asset in ("logo.png", "logo_wordmark.png", "logo_wordmark_light.png"):
    _p = ROOT / "assets" / _brand_asset
    if _p.is_file():
        datas += [(str(_p), "assets")]
    elif _brand_asset == "logo.png":
        raise SystemExit(f"Missing brand asset: {_p}")
# Doc Style's full style sheet (Audio & Effects > Smart editing): opened from the switch's picture.
if (ROOT / "assets" / "doc_style_preview.jpg").is_file():
    datas += [(str(ROOT / "assets" / "doc_style_preview.jpg"), "assets")]
# Smart editing previews (Audio & Effects): a picture beside each on-screen text switch.
for _p in sorted((ROOT / "assets" / "smart_previews").glob("*.*")):
    datas += [(str(_p), "assets/smart_previews")]

# Brand Kit + Video Style JSON (required for Brand & Style in packaged builds)
for _data_dir_name in ("styles", "brand_kits"):
    _data_dir = ROOT / _data_dir_name
    if _data_dir.is_dir():
        for f in _data_dir.glob("*.json"):
            datas.append((str(f), _data_dir_name))
    else:
        print(f"WARNING: {_data_dir} missing — packaged Brand & Style menus may be empty.")

# Overscaled/Exp Solar composition style presets (scene_graph/style_presets.py
# reads these from _PKG_ROOT/"composition_styles", where _PKG_ROOT is
# sys._MEIPASS in a frozen build — PyInstaller has no way to discover this
# directory on its own since it's read at runtime via Path, never imported.
# Without it, load_style_preset() finds zero presets and even the built-in
# "overscaled" style fails with "unknown style preset: 'overscaled'".
_COMPOSITION_STYLES_DIR = ROOT / "composition_styles"
if _COMPOSITION_STYLES_DIR.is_dir():
    for f in _COMPOSITION_STYLES_DIR.glob("*.json"):
        datas.append((str(f), "composition_styles"))
    # Every prompt read at runtime (never imported): the Hybrid Director's and critic's prompts, and each style's
    # "Copy the CSV prompt" text (app_csv_prompts.py).
    for f in sorted(_COMPOSITION_STYLES_DIR.glob("*_prompt.txt")):
        datas.append((str(f), "composition_styles"))
    for f in sorted(_COMPOSITION_STYLES_DIR.glob("*_prompt_*.txt")):    # the "Copy graphics prompt" texts (hybrid_beats_prompt_graphics.txt, pakmap_csv_prompt_graphics.txt): missing from every build until 2026-10-19
        datas.append((str(f), "composition_styles"))
else:
    raise SystemExit(
        f"Missing {_COMPOSITION_STYLES_DIR} — Overscaled/Exp Solar style "
        "presets must ship with the app."
    )

# Enoch Template: the ancient-texts subject packs and reference profile (read at runtime from ancient_texts/, never imported).
for _at_sub in ("packs", "reference_profiles"):
    for f in sorted((ROOT / "ancient_texts" / _at_sub).glob("*.json")):
        datas.append((str(f), f"ancient_texts/{_at_sub}"))

# Bundled typography fonts
_FONTS_DIR = ROOT / "assets" / "fonts"
if _FONTS_DIR.is_dir():
    for f in _FONTS_DIR.rglob("*"):
        if f.is_file():
            rel_dir = f.parent.relative_to(ROOT)
            datas.append((str(f), str(rel_dir)))
else:
    print(f"WARNING: {_FONTS_DIR} missing — typography will fall back to system fonts.")

# Bundled SFX + ambience library — REQUIRED for packaged builds.
# Categories: whoosh, impact, ui, text, transition, riser, cinematic,
# technology, ambience. Seeded into ~/.videogen/sfx on first launch.
BUNDLED_SFX_DIR = ROOT / "assets" / "bundled-sfx"
_REQUIRED_SFX_CATS = (
    "whoosh",
    "impact",
    "ui",
    "text",
    "transition",
    "riser",
    "cinematic",
    "technology",
    "ambience",
)
if not BUNDLED_SFX_DIR.is_dir() or not (BUNDLED_SFX_DIR / "catalog.json").is_file():
    raise SystemExit(
        f"Missing {BUNDLED_SFX_DIR} (catalog.json + wavs). "
        "SFX/ambience must ship with the app — see assets/bundled-sfx/."
    )
# The gate is CATALOG-driven, not extension-driven: the runtime resolves every
# asset through catalog.json, so a WAV, FLAC or Opus library must all be able
# to pass. Extension is a container detail and must never decide validity.
import json as _json
import re as _re
from pathlib import PurePosixPath

try:
    _sfx_catalog = _json.loads((BUNDLED_SFX_DIR / "catalog.json").read_text(encoding="utf-8"))
except Exception as _exc:
    raise SystemExit(f"Bundled SFX catalog.json is unreadable: {_exc}")
_sfx_entries = _sfx_catalog.get("sfx") or []
if len(_sfx_entries) < 40:
    raise SystemExit(
        f"Incomplete bundled SFX library: catalog lists {len(_sfx_entries)} assets "
        f"under {BUNDLED_SFX_DIR} (need >= 40 including ambience)."
    )

# Every catalog entry must map to a real bundled file, or the app ships a
# catalog that references audio it does not have.
_sfx_files = set()
_sfx_broken = []
for _e in _sfx_entries:
    _rel = str(_e.get("file") or "")
    # Platform-independent: Path("/x").is_absolute() is False on Windows and
    # Path("C:/x").is_absolute() is False on POSIX, so pathlib alone lets an
    # absolute path through on one platform. Catalog paths are POSIX-relative.
    _bad = (
        not _rel
        or _rel.startswith("/")
        or _rel.startswith("\\\\")
        or bool(_re.match(r"^[A-Za-z]:", _rel))
        or "\\" in _rel
        or ".." in PurePosixPath(_rel).parts
    )
    if _bad:
        _sfx_broken.append(f"{_e.get('id')}: bad path {_rel!r}")
        continue
    if not (BUNDLED_SFX_DIR / _rel).is_file():
        _sfx_broken.append(f"{_e.get('id')}: missing {_rel}")
    else:
        _sfx_files.add(_rel)
if _sfx_broken:
    raise SystemExit(
        f"Bundled SFX catalog does not match the files on disk "
        f"({len(_sfx_broken)} problems): " + "; ".join(_sfx_broken[:5])
    )

# Both classes must actually ship. audio_type is the v2 signal; fall back to
# the category folder so a v1 WAV library still validates.
def _is_ambience(entry):
    return (entry.get("audio_type") or "").lower() == "ambience" or \
           (entry.get("category") or "").lower() == "ambience"
_amb = [e for e in _sfx_entries if _is_ambience(e)]
_sfx_only = [e for e in _sfx_entries if not _is_ambience(e)]
if not _amb:
    raise SystemExit(f"No ambience assets in {BUNDLED_SFX_DIR} — ambience must ship.")
if not _sfx_only:
    raise SystemExit(f"No SFX assets in {BUNDLED_SFX_DIR} — SFX must ship.")

_missing_cats = [c for c in _REQUIRED_SFX_CATS if not (BUNDLED_SFX_DIR / c).is_dir()]
if _missing_cats:
    raise SystemExit(
        f"Bundled SFX missing category folders: {', '.join(_missing_cats)}"
    )

# The packaged app must never depend on a developer or source-library path.
_leaks = [t for t in ("videogen-sfx-source", "/Users/", "/tmp/", "/opt/homebrew", "C:\\")
          if t in _json.dumps(_sfx_entries)]
if _leaks:
    raise SystemExit(f"Bundled SFX catalog leaks source/developer paths: {_leaks}")

for f in BUNDLED_SFX_DIR.rglob("*"):
    if f.is_file() and f.name != ".DS_Store":
        rel_dir = f.parent.relative_to(ROOT)
        datas.append((str(f), str(rel_dir)))
print(
    f"Bundled SFX: {len(_sfx_entries)} assets "
    f"({len(_sfx_only)} sfx + {len(_amb)} ambience), "
    f"format={_sfx_catalog.get('format', 'wav')} + catalog.json"
)

if sys.platform == "win32":
    icon_file = ROOT / "assets" / "AppIcon.ico"
else:
    icon_file = ROOT / "assets" / "AppIcon.icns"
icon_path = str(icon_file) if icon_file.is_file() else None

a = Analysis(
    ["app.py"],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports + [
        "video_generator",
        "app_version",
        "app_csv_prompts",
        "licensing.generation_tracking",
        "map_scene",
        "map_scene.render",
        "map_scene.places",
        "map_scene.spec",
        "map_scene.clip",
        "map_scene.ai_places",
        "providers.map.provider",
        "customtkinter",
        "darkdetect",
        "faster_whisper",
        "ctranslate2",
        "av",
        "PIL",
        "PIL.Image",
        "PIL.ImageDraw",
        "PIL.ImageFont",
        "multiprocessing",
        "asset_manager",
        "providers",
        "providers.base",
        "providers.router",
        "providers.local_provider",
        "providers.stock",
        "providers.stock.base",
        "providers.stock.pexels",
        "providers.stock.query",
        "providers.stock.ranking",
        "providers.stock.cache",
        "providers.stock.downloader",
        "providers.flow",
        "providers.flow.client",
        "providers.flow.engine_manager",
        "providers.flow.provider",
        "providers.hidden_subprocess",
        "providers.ffmpeg_runner",
        "providers.playwright_chromium",
        "hardware",
        "hardware.governor",
        "hardware.process_registry",
        "hardware.diagnostics",
        "providers.youtube",
        "providers.youtube.base",
        "providers.youtube.matching",
        "providers.youtube.ranking",
        "providers.youtube.strategies",
        "providers.youtube.ytdlp_backend",
        "providers.youtube.acquisition",
        "providers.youtube.acquisition.browser_client",
        "visual_director",
        "visual_director.director",
        "visual_director.llm",
        "visual_director.schema",
        "yt_dlp",
        "requests",
        "websockets",
        "licensing",
        "licensing.auth_client",
        "licensing.config",
        "licensing.device",
        "licensing.embedded",
        "licensing.login_dialog",
        "licensing.session_store",
        "project_picker",
        "style_engine",
        "style_engine.apply",
        "style_engine.detect",
        "style_engine.loader",
        "style_engine.profile",
        "style_engine.resolver",
        "style_engine.schema",
        "style_engine.typography_map",
        "editorial",
        "editorial.builder",
        "editorial.schema",
        "editorial.persistence",
        "editorial.audio_director",
        "editorial.music_director",
        "editorial.pacing",
        "editorial.qa",
        "editorial.engine",
        "editorial.shot_planner",
        "editorial.media_analysis",
        "editorial.complements",
        "editorial.edit_decision",
        "editorial.continuity",
        "editorial.intent",
        "editorial.timeline",
        "editorial.render_gate",
        "graphics",
        "graphics.backgrounds",
        "graphics.composition",
        "graphics.conflicts",
        "graphics.design_system",
        "graphics.director",
        "graphics.engine",
        "graphics.extract",
        "graphics.lifecycle",
        "graphics.lower_third",
        "graphics.memory",
        "graphics.motion",
        "graphics.qc",
        "graphics.render",
        "graphics.schema",
        "graphics.semantics",
        "graphics.statistic",
        "graphics.text_overlay",
        "graphics.dataviz",
        "production",
        "production.analytics",
        "production.events",
        "production.graph",
        "production.jobs",
        "production.map_director",
        "production.recovery",
        "production.regeneration",
        "media_duration",
        "media_metadata_cache",
        "perf_instrumentation",
        "progress_events",
        "render_cache",
        "editorial_timeline_edit",
        "preview_engine",
        "waveform_cache",
        "ui",
        "ui.views",
        "ui.theme",
        "ui.shell",
        "ui.widgets",
        "ui.scene_list",
        "ui.undo_stack",
        "ui.icons",
        "ui.tooltip",
        "ui.a11y",  # imported inside VideoGeneratorApp.__init__
        "ui.ctk_perf",
        "typography",
        "typography.fonts",
        "typography.render",
        "smart_editing",
        "sfx",
        "sfx.seed",
        "sfx.catalog_io",
        "sfx.ambience_profiles",
        "sfx.audio_probe",
        "cache_manager",
        "downloaded_assets",
        "scene_graph",
        "scene_graph.app_integration",
        "scene_graph.composition",
        "scene_graph.exp_solar_audio",
        "scene_graph.exp_solar_csv",
        "scene_graph.generator",
        "scene_graph.layout",
        "scene_graph.media_resolution",
        "scene_graph.overscaled_csv",
        "scene_graph.pipeline",
        "scene_graph.render",
        "scene_graph.routing",
        "scene_graph.schema",
        "scene_graph.style_presets",
        "scene_graph.timeline",
        "scene_graph.voiceover_sync",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

# Packaged-build startup check (startup_check.py, run by CI on the built app): the project's own modules the app imports only
# inside functions. Third-party submodules from collect_all are left out (their optional parts, e.g. PIL.ImageQt, need extras).
def _own_module(name: str) -> bool:
    top = name.split(".")[0]
    if not ((ROOT / f"{top}.py").is_file() or (ROOT / top / "__init__.py").is_file()):
        return False
    if name.split(".")[-1] == "__main__":
        return False
    # a script is never imported by the check (weather/automation/record.py fetches live data and writes a file when imported); a module
    # that prints at its top level is a script, while top-level calls like register(...) or UNITS.sort(...) are ordinary module set-up
    import ast as _ast
    rel = Path(*name.split("."))
    src = next((p for p in (ROOT / rel.with_suffix(".py"), ROOT / rel / "__init__.py") if p.is_file()), None)
    if src is None:
        return True
    try:
        tree = _ast.parse(src.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError):
        return True
    return not any(isinstance(n, _ast.Expr) and isinstance(n.value, _ast.Call) and isinstance(n.value.func, _ast.Name) and n.value.func.id == "print"
                   for n in tree.body)


_check_list = Path(globals().get("workpath", str(ROOT / "build"))) / "startup_check_modules.json"
_check_list.parent.mkdir(parents=True, exist_ok=True)
_check_list.write_text(json.dumps(sorted({m for m in list(a.hiddenimports) + ["startup_check"] if _own_module(m)})), encoding="utf-8")
a.datas += [("startup_check_modules.json", str(_check_list), "DATA")]
# ... and the runtime-read files it must find in the bundle (every prompt text in composition_styles/: two were missing from builds)
_check_files = Path(globals().get("workpath", str(ROOT / "build"))) / "startup_check_files.json"
_check_files.write_text(json.dumps(sorted(f"composition_styles/{_p.name}" for _p in (ROOT / "composition_styles").glob("*.txt"))), encoding="utf-8")
a.datas += [("startup_check_files.json", str(_check_files), "DATA")]

pyz = PYZ(a.pure)

APP_NAME = "Semantic YT Studio"
_version_ns: dict = {}
exec((ROOT / "app_version.py").read_text(encoding="utf-8"), _version_ns)
APP_VERSION = _version_ns["APP_VERSION"]

exe = EXE(
    pyz,
    a.scripts,
    # Python UTF-8 mode in the built app: on a Chinese / other-locale Windows (GBK etc.) every open() and tool output
    # would otherwise be read in that locale and break (Flow painting failed with "'gbk' codec can't decode").
    [("X utf8_mode=1", None, "OPTION")],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,  # windowed — no terminal
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon_path,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=APP_NAME,
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name=f"{APP_NAME}.app",
        icon=icon_path,
        bundle_identifier="com.semantictystudio.app",
        info_plist={
            "CFBundleDisplayName": APP_NAME,
            "CFBundleName": APP_NAME,
            "CFBundleShortVersionString": APP_VERSION,
            "CFBundleVersion": APP_VERSION,
            "NSHighResolutionCapable": True,
        },
    )
