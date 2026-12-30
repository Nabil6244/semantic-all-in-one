#!/usr/bin/env python3
"""
Desktop GUI for video_generator.py (CustomTkinter).

Runs the existing pipeline functions in-process — no subprocess —
and streams their print() output into a log panel.
"""

from __future__ import annotations

import os
import platform
import sys

# Quiet Hugging Face / tokenizers; avoid worker processes re-launching the GUI.
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")

# darkdetect crashes on some macOS builds when mac_ver() returns "".
_original_mac_ver = platform.mac_ver


def _safe_mac_ver():
    result = _original_mac_ver()
    if not result[0]:
        return ("10.16", result[1], result[2])
    return result


platform.mac_ver = _safe_mac_ver

import contextlib
import csv
import dataclasses
import json
import multiprocessing
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
import traceback
from io import StringIO
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox

# Windows: hide black CMD flashes from ffmpeg / node / yt-dlp (must run before
# those libraries spawn children). No-op on macOS/Linux.
from providers import hidden_subprocess as _hidden_subprocess

_hidden_subprocess.install()

import customtkinter as ctk

import video_generator as vg
from asset_manager import AssetManager
from providers.base import AssetResult, AssetSource, MediaType, SceneRow, SceneStatus
from providers.router import SceneAssetRouter
from scene_recovery import SceneRecoveryTracker, summarize_assets
from scene_qa import RENDER_OK as _QA_RENDER_OK, render_gate as _qa_render_gate, weak_scenes_message as _weak_scenes_message, SceneQAState, preview_alternatives, save_qa_file, load_qa_file, summarize_alternative_preview, short_error
from manual_clip import FILE_DIALOG_TYPES, ManualClipError, validate_local_media
from project_picker import ProjectPickerDialog, project_dicts_from_workspaces
from project_workspace import (
    asset_belongs_to_project,
    create_project,
    default_projects_root,
    delete_project,
    find_project,
    list_projects,
    load_project,
    path_is_inside,
)
from smart_editing import (
    DEFAULT_SETTINGS,
    SmartEditingSettings,
    _audio_fingerprint,
    build_plan,
    get_cached_whisper_words,
    mix_sfx_with_narration,
    normalize_ambience_volume,
    scene_text_effects,
)
from editorial import (
    authoritative_transition_map,
    build_editorial_plan,
    build_music_plan,
    cache_settings_key as editorial_cache_settings_key,
    render_ducked_music,
    run_editorial_qa,
    save_editorial_plan,
    save_editorial_qa,
)
from editorial.persistence import clear_editorial_plan, load_cached_plan
from editorial.render_gate import editorial_timeline_for_render
from visual_director import parse_visual_plan
from ui.shell import AppShell
from ui import views as ui_views
from ui import theme as _ui_theme
from ui import scene_list as _scene_list
from ui.visuals_generate import generate_waiting_scenes, label_generate_button
from ui.widgets import make_button as _make_button
from ui import style_registry as _style_registry
from ui import style_pages as _style_pages
from ui import product_trailer_section as _pt_section
from ui import roblox_cinema_section as _rc_section   # Roblox Cinema (ui/roblox_cinema_section.py, roblox-cinema-engine/)
from ui import voxelmap_section as _vm_section   # Voxel Map (ui/voxelmap_section.py, voxelmap-engine/)
from ui import city_timelapse_section as _ct_section   # City Timelapse (ui/city_timelapse_section.py, citygrow-engine/)
from ui import toon_tales_section as _tt_section   # Toon Tales (ui/toon_tales_section.py, toontales/)
from ui import toy_vehicles_section as _tv_section   # Toy Vehicles (ui/toy_vehicles_section.py, toycolors/)
from ui import kids_stories_section as _ks_section   # Kids Stories (ui/kids_stories_section.py, cartoon2d/): .kidstory files
from ui import stickman_section as _sm_section   # Stickman (ui/stickman_section.py, stickman/)
from ui import prepper_host_section as _ph_section   # Prepper Host (ui/prepper_host_section.py, prepper_host/)
from ui import home_countdown_section as _hcd_section   # Home Countdown (ui/home_countdown_section.py, home_countdown/)
from ui import reaction_section as _rx_section   # Reaction Compilation (ui/reaction_section.py, reaction/)
from ui import doodle_section as _ds_section   # Doodle Survival (ui/doodle_section.py, doodle_ai/)
from ui import senior_trivia_section as _st_section   # Senior Trivia (ui/senior_trivia_section.py, senior_trivia/)
from ui import reddit_shorts_section as _rs_section   # Reddit Shorts (ui/reddit_shorts_section.py, reddit_shorts/)
from ui import ai_director_section as _ad_section   # AI Director (ui/ai_director_section.py, agent_kit/)
from ui import foodfiles_section as _ff_section   # Food Files (ui/foodfiles_section.py, foodfiles/)
from ui import skincare_section as _sk_section   # Skin Care (ui/skincare_section.py, the Food Files engine with host Mia)
from ui import aviation_section as _av_section   # Aviation (ui/aviation_section.py, aviation/)
from ui import game_launch_section as _gl_section   # Game Launch (ui/game_launch_section.py, game_launch/)
from ui import ocean_section as _oc_section   # Ocean Predators (ui/ocean_section.py, ocean/)
from ui import podcastcut_section as _pc_section   # Motivation (ui/podcastcut_section.py, podcast_cut/)
from ui import kids_learn_section as _kl_section   # Kids Learn (ui/kids_learn_section.py, cartoon3d-engine/ + kids_audio/)
from ui import rules_horror_section as _rh_section   # Rules Horror (ui/rules_horror_section.py, rules_horror/)
import editorial_timeline_edit as _tl_edit


def _is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


APP_DISPLAY_NAME = "Semantic YT Studio"


def _configure_macos_dock_name(name: str = APP_DISPLAY_NAME) -> None:
    """Dock hover name when running `python app.py` (not a .app bundle).

    Packaged builds already set CFBundleName in Info.plist via VideoGenerator.spec.
    Requires pyobjc-framework-Cocoa in the env (see requirements-build.txt).
    """
    if sys.platform != "darwin" or _is_frozen():
        return
    try:
        from Foundation import NSBundle  # type: ignore
    except ImportError:
        return
    try:
        info = NSBundle.mainBundle().infoDictionary()
        if info is not None:
            info["CFBundleName"] = name
            info["CFBundleDisplayName"] = name
    except Exception:
        pass


# Dev: project folder. Packaged: PyInstaller extract dir (read-only — don't save here).
SOURCE_DIR = Path(__file__).resolve().parent
APP_DIR = SOURCE_DIR


def _default_output_path() -> Path:
    """Writable default — Desktop when packaged, project folder when developing."""
    if _is_frozen():
        return Path.home() / "Desktop" / "final.mp4"
    return SOURCE_DIR / "final.mp4"


def _browse_start_dir() -> Path:
    if _is_frozen():
        desktop = Path.home() / "Desktop"
        return desktop if desktop.is_dir() else Path.home()
    return SOURCE_DIR


DEFAULTS = {
    "csv": SOURCE_DIR / "script.csv",
    "audio": SOURCE_DIR / "voiceover.mp3",
    "output": _default_output_path(),
    "bg_audio": SOURCE_DIR / "assets" / "bg_audio.mp3",
}


def _settings_path() -> Path:
    """Local, gitignored settings file (Pexels key, etc.) — never committed,
    never hardcoded. Lives next to Desktop when packaged, project folder in dev."""
    base = Path.home() / ".videogen" if _is_frozen() else SOURCE_DIR
    base.mkdir(parents=True, exist_ok=True)
    return base / "settings.json"


def load_settings() -> dict:
    import json

    path = _settings_path()
    if not path.is_file():
        _SETTINGS_CACHE.clear()
        return {}
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return {}
    cached = _SETTINGS_CACHE.get("data")
    if cached is not None and _SETTINGS_CACHE.get("mtime") == mtime:
        return dict(cached)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        # A broken file would otherwise read as {} and the next save would wipe every key: keep a copy first.
        try:
            import shutil
            shutil.copy2(path, path.with_name(path.name + ".bad"))
        except OSError:
            pass
        return {}
    except OSError:
        return {}
    if not isinstance(data, dict):
        return {}
    _SETTINGS_CACHE["mtime"] = mtime
    _SETTINGS_CACHE["data"] = dict(data)
    return data


def save_settings(data: dict) -> None:
    import json

    try:
        path = _settings_path()
        try:                                  # the theme switch writes theme_mode itself; an older dict must not undo it
            disk_mode = json.loads(path.read_text(encoding="utf-8")).get("theme_mode")
            if disk_mode:
                data["theme_mode"] = disk_mode
        except (OSError, ValueError, AttributeError):
            pass
        tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.replace(tmp, path)                 # a crash mid-write can no longer leave a half file
        try:
            _SETTINGS_CACHE["mtime"] = path.stat().st_mtime
            _SETTINGS_CACHE["data"] = dict(data)
        except OSError:
            _SETTINGS_CACHE.clear()
    except OSError:
        pass


_SETTINGS_CACHE: dict = {}


# Mirrors flow-engine/config.js exactly (models/aspectRatios/videoModels/
# videoDurations) — the ONLY Flow options this GUI offers, per the original
# Semantic Automator implementation. Do not add options that aren't actually
# supported there.
FLOW_IMAGE_MODELS = [("HARBOR_SEAL", "NB 2 Lite"), ("BELUGA", "NB 2"), ("GEM_PIX_2", "NB Pro")]
# Flow image ids Google has retired, and what replaced them (NARWHAL stopped working 2026-10-06; Nano Banana 2 is BELUGA).
RETIRED_FLOW_IMAGE_MODELS = {"NARWHAL": "BELUGA"}
FLOW_IMAGE_ASPECT_RATIOS = [
    ("IMAGE_ASPECT_RATIO_LANDSCAPE", "16:9"),
    ("IMAGE_ASPECT_RATIO_SQUARE", "1:1"),
    ("IMAGE_ASPECT_RATIO_PORTRAIT", "9:16"),
]
FLOW_VIDEO_MODELS = [
    ("abra", "Omni 1.1 Flash"),
    ("veo_3_1_t2v_lite", "Veo 3.1 – Lite"),
    ("veo_3_1_t2v_fast", "Veo 3.1 – Fast"),
    ("veo_3_1_t2v_quality", "Veo 3.1 – Quality"),
]
# Duration/resolution only apply to "abra" (Omni) — Veo models have no
# picker for either in Flow's own UI and always generate at a fixed length.
FLOW_VIDEO_DURATIONS = [(4, "4s"), (6, "6s"), (8, "8s"), (10, "10s")]
FLOW_VIDEO_RESOLUTIONS = [("720p", "720p"), ("360p", "360p")]

_SCENE_LOG_RE = re.compile(r"Scene\s+(\d+)\b\s*(?:->)?\s*(.+)$")


def _scene_key(scene_number) -> str:
    try:
        return f"{int(str(scene_number).strip()):03d}"
    except ValueError:
        return str(scene_number).strip()


def _classify_scene_status(tail: str) -> str | None:
    """Map an `[ASSET]`/`[STOCK]`/`[FLOW]` log line's tail text (after 'Scene N -> ')
    to a scene-table status word. Best-effort text matching against the exact
    strings those modules log — see asset_manager.py / providers/*."""
    t = tail.lower()
    if "(cached" in t or t.startswith("success"):
        return "ready"
    if "failed" in t or t.startswith("error"):
        return "failed"
    if "searching" in t:
        return "searching"
    if "selected" in t or "downloading" in t:
        return "downloading"
    if t.startswith("generated") or "generating" in t:
        return "generating"
    if "retry" in t:
        return "retrying"
    # Routing logs like "STOCK_VIDEO" / "FLOW_VIDEO" are not a status — they used
    # to paint every ready scene as Queued when Generate Final Video ran.
    return None


def _scene_busy_kind(source: AssetSource | None) -> str:
    if source in (AssetSource.STOCK, AssetSource.STOCK_IMAGE, AssetSource.STOCK_VIDEO):
        return "searching"
    if source == AssetSource.YOUTUBE_VIDEO:
        return "searching"
    if source in (AssetSource.FLOW_IMAGE, AssetSource.FLOW_VIDEO):
        return "generating"
    return "generating"


def _bundle_root() -> Path:
    """PyInstaller extract dir when frozen; otherwise the project folder."""
    if _is_frozen() and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return SOURCE_DIR


_LOGO_PATH_CACHE: Path | None | bool = False  # False = unset; None = missing
_LOGO_CTK_CACHE: dict[tuple[int, bool], tuple] = {}
_LOGO_ICON_CACHE: dict[int, object] = {}


def _logo_path() -> Path | None:
    """Return path to assets/logo.png if present (dev or bundled)."""
    global _LOGO_PATH_CACHE
    if _LOGO_PATH_CACHE is not False:
        return _LOGO_PATH_CACHE  # type: ignore[return-value]
    candidates = [
        _bundle_root() / "assets" / "logo.png",
        SOURCE_DIR / "assets" / "logo.png",
    ]
    for p in candidates:
        if p.is_file():
            _LOGO_PATH_CACHE = p
            return p
    _LOGO_PATH_CACHE = None
    return None


def _logo_ctk_image(diameter: int, *, circular: bool = True):
    """Load branding asset; UI uses a centered square crop of the rounded-square mark (no stretch)."""
    size = max(1, int(diameter))
    cache_key = (size, bool(circular))
    hit = _LOGO_CTK_CACHE.get(cache_key)
    if hit is not None:
        return hit
    logo_path = _logo_path()
    if logo_path is None:
        _LOGO_CTK_CACHE[cache_key] = (None, None)
        return None, None
    try:
        from PIL import Image

        img = Image.open(logo_path).convert("RGBA")
        w, h = img.size
        if h <= 0 or w <= 0:
            _LOGO_CTK_CACHE[cache_key] = (None, None)
            return None, None
        if circular:
            # The mark is a rounded square with its own transparent corners: centre-crop to a square, no extra mask.
            side = min(w, h)
            left = (w - side) // 2
            top = (h - side) // 2
            img = img.crop((left, top, left + side, top + side))
            img = img.resize((size, size), Image.Resampling.LANCZOS)
        else:
            scale = size / h
            disp_w = max(1, int(w * scale))
            img = img.resize((disp_w, size), Image.Resampling.LANCZOS)
        ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=(size, size if circular else img.size[1]))
        result = (ctk_img, img)
        _LOGO_CTK_CACHE[cache_key] = result
        return result
    except Exception:
        _LOGO_CTK_CACHE[cache_key] = (None, None)
        return None, None


def _logo_icon_photo(size: int = 64):
    """Window/dock icon — same centered square crop as the header."""
    size = max(1, int(size))
    if size in _LOGO_ICON_CACHE:
        return _LOGO_ICON_CACHE[size]
    logo_path = _logo_path()
    if logo_path is None:
        _LOGO_ICON_CACHE[size] = None
        return None
    try:
        from PIL import Image, ImageTk

        img = Image.open(logo_path).convert("RGBA")
        w, h = img.size
        if h <= 0 or w <= 0:
            _LOGO_ICON_CACHE[size] = None
            return None
        side = min(w, h)
        left = (w - side) // 2
        top = (h - side) // 2
        img = img.crop((left, top, left + side, top + side))
        img = img.resize((size, size), Image.Resampling.LANCZOS)
        photo = ImageTk.PhotoImage(img)
        _LOGO_ICON_CACHE[size] = photo
        return photo
    except Exception:
        _LOGO_ICON_CACHE[size] = None
        return None


def ensure_ffmpeg_on_path() -> Path | None:
    """
    Prefer a bundled ffmpeg (bin/ffmpeg or bin/ffmpeg.exe), then system PATH.
    Prepends the chosen binary's directory to PATH so video_generator's
    subprocess calls to bare "ffmpeg" resolve correctly.
    """
    name = "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"
    candidates: list[Path] = [
        _bundle_root() / "bin" / name,
        SOURCE_DIR / "bin" / name,
    ]
    if _is_frozen():
        exe_dir = Path(sys.executable).resolve().parent
        candidates = [
            exe_dir / "bin" / name,
            exe_dir / name,
            *candidates,
        ]

    found: Path | None = None
    for path in candidates:
        if path.is_file():
            found = path.resolve()
            break

    if found is None:
        which = shutil.which("ffmpeg")
        return Path(which).resolve() if which else None

    if sys.platform != "win32":
        mode = found.stat().st_mode
        if not (mode & 0o111):
            found.chmod(mode | 0o111)
        # Sibling ffprobe from the same bundle (packaged mac/Linux).
        probe = found.parent / ("ffprobe.exe" if sys.platform == "win32" else "ffprobe")
        if probe.is_file():
            pmode = probe.stat().st_mode
            if not (pmode & 0o111):
                probe.chmod(pmode | 0o111)

    bin_dir = str(found.parent)
    path_env = os.environ.get("PATH", "")
    parts = path_env.split(os.pathsep) if path_env else []
    if bin_dir not in parts:
        os.environ["PATH"] = bin_dir + (os.pathsep + path_env if path_env else "")
    return found


def _output_not_writable_reason(output_path: Path) -> str | None:
    """Return an error message if we shouldn't write here, else None."""
    resolved = output_path.resolve()
    for part in resolved.parts:
        if part.endswith(".app"):
            return (
                "Save location is inside the app (read-only).\n\n"
                "Choose your Desktop or Documents folder instead."
            )
    parent = resolved.parent
    if not parent.is_dir():
        return f"Output folder does not exist:\n{parent}"
    probe = parent / ".videogen_write_test"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
    except OSError:
        return (
            f"Cannot write to:\n{parent}\n\n"
            "That folder is read-only (for example a DMG). "
            "Save to Desktop or Documents instead."
        )
    return None

# ── Dark cinematic palette (ui.theme) ──────────────────────────────────────
_BG = _ui_theme.BG
_PANEL = _ui_theme.PANEL
_PANEL_ALT = _ui_theme.PANEL_ALT
_CARD = _ui_theme.CARD
_CARD_HOVER = _ui_theme.CARD_HOVER
_ROW_ALT = _ui_theme.ROW_ALT
_BORDER = _ui_theme.BORDER
_TEXT = _ui_theme.TEXT
_MUTED = _ui_theme.MUTED
_ACCENT = _ui_theme.ACCENT
_ACCENT_HOV = _ui_theme.ACCENT_HOV
_ACCENT_DARK = _ui_theme.ACCENT_DARK
_ACCENT_SEL = _ui_theme.ACCENT_SEL
_ACCENT_BORDER = _ui_theme.ACCENT_BORDER
_SUCCESS = _ui_theme.SUCCESS
_PROCESSING = _ui_theme.PROCESSING
_QUEUED = _ui_theme.QUEUED
_WARNING = _ui_theme.WARNING
_DANGER = _ui_theme.DANGER
_DANGER_BG = _ui_theme.DANGER_BG
_SKIPPED = _ui_theme.SKIPPED
_ACCENT_TEXT = _ui_theme.ACCENT_TEXT  # accent-coloured text (see ui.theme); _ACCENT is the fill
_COPPER = _ACCENT
# ───────────────────────────────────────────────────────────────────────────

# One vocabulary everywhere (badge, header counts, Change Source dialog):
# the source Generate will actually use. Stock image vs stock video used to
# share one "Stock" badge, and Flow read "AI Image/AI Video" here but
# "Flow Image/Flow Video" in Change Source.
SOURCE_BADGE = {
    AssetSource.FLOW_IMAGE: ("Flow Image", _MUTED, "transparent"),
    AssetSource.FLOW_VIDEO: ("Flow Video", _MUTED, "transparent"),
    AssetSource.STOCK: ("Stock", _MUTED, "transparent"),
    AssetSource.STOCK_IMAGE: ("Stock Image", _MUTED, "transparent"),
    AssetSource.STOCK_VIDEO: ("Stock Video", _MUTED, "transparent"),
    AssetSource.YOUTUBE_VIDEO: ("YouTube", _MUTED, "transparent"),
    AssetSource.ARCHIVE_VIDEO: ("Archive", _MUTED, "transparent"),
    AssetSource.NASA_VIDEO: ("NASA", _MUTED, "transparent"),
    AssetSource.MAP: ("Map", _MUTED, "transparent"),
    AssetSource.COMMONS_VIDEO: ("Commons Video", _MUTED, "transparent"),
    AssetSource.COMMONS_IMAGE: ("Commons Image", _MUTED, "transparent"),
    AssetSource.MANUAL: ("Local", _MUTED, "transparent"),
    AssetSource.LOCAL: ("Local", _MUTED, "transparent"),
}

_UNASSIGNED_BADGE = ("Unassigned", _WARNING, "transparent")


def _hydrated_failed_source(rec: dict, scene) -> AssetSource:
    """The source a failed or cancelled manifest record was fetched from (its own `source`, else the row's), never a blanket Local."""
    try:
        return AssetSource(str(rec.get("source") or ""))
    except ValueError:
        try:
            return SceneAssetRouter.classify(scene) or AssetSource.LOCAL
        except Exception:
            return AssetSource.LOCAL


def _manifest_record_matches_row(rec: dict, scene) -> bool:
    """True when an AssetManifest record was produced for the prompt/query
    this row requests NOW — the same rule AssetManager._cache_hit applies at
    Generate (a record for other text is re-resolved, not reused). Used by
    both manifest-hydration paths so the Visual Plan never shows READY (or a
    stale failure) for media Generate will not actually use. A record with
    no recorded text (older manifests) is accepted, as before."""
    if rec.get("user_override"):
        return True  # the user's own Alternative/Change Source pick (see AssetManager._mark_user_override)
    if (getattr(scene, "asset_type", "") or "").strip().lower() in ("local_video", "local_image"):
        # A local row is READY only with the user's own file (attached, or from the
        # Local Assets folder) — never a Flow/stock file made before the CSV changed.
        return str(rec.get("source") or "local") in (AssetSource.LOCAL.value, AssetSource.MANUAL.value)
    recorded = {str(rec.get("prompt") or "").strip(), str(rec.get("stock_query") or "").strip()} - {""}
    wanted = (getattr(scene, "prompt", "") or getattr(scene, "stock", "") or "").strip()
    return not recorded or not wanted or wanted in recorded


_SOURCE_OPTION_LABELS = {
    "stock_video": "Stock Video",
    "stock_image": "Stock Image",
    "flow_image": "Flow Image",
    "flow_video": "Flow Video",
    "youtube": "YouTube",
    "map": "Map…",
    "local": "Local file…",
}


def source_option_label(name: str, current_label: str = "") -> str:
    """Change Source button text — same vocabulary as the Visual Plan badge."""
    label = _SOURCE_OPTION_LABELS.get(name) or name.replace("_", " ").title()
    return f"{label}  (current)" if current_label and label == current_label else label


def scene_visual_text_summary(scene) -> str:
    """What the current source will run with, labelled by its KIND — a stock
    search query and a Flow generation prompt are different things."""
    asset_type = (getattr(scene, "asset_type", "") or "").lower()
    if asset_type in ("stock", "stock_image", "stock_video"):
        text, kind = getattr(scene, "stock", "") or getattr(scene, "prompt", ""), "Search"
    elif asset_type == "youtube_video":
        text, kind = getattr(scene, "prompt", ""), "YouTube search"
    elif asset_type in ("local", "local_image", "local_video"):
        return "Uses this scene's numbered local file."
    elif asset_type == "map":
        text, kind = getattr(scene, "prompt", ""), "Map"
    else:
        text, kind = getattr(scene, "prompt", "") or getattr(scene, "stock", ""), "Prompt"
    text = (text or "").strip()
    if not text:
        return "No prompt/query yet."
    return f"{kind}: {text if len(text) <= 140 else text[:137] + '…'}"


_PLAN_STRUCTURE_COLUMNS = frozenset({
    "node_id", "node_type", "beat", "chapter", "chapter_title", "relationship_to", "role",
    "edge_from", "edge_to", "caption",
})


def _csv_is_plain_narration(csv_path) -> bool:
    """True when a CSV has no Overscaled/Exp Solar structure columns — only
    narration (+ optional asset_type/prompt/visual_hint), i.e. a Local Visual
    Planner CSV."""
    import csv as _csv

    try:
        with open(csv_path, newline="", encoding="utf-8-sig") as f:
            header = next(_csv.reader(f), [])
    except (OSError, StopIteration):
        return False
    columns = {str(c).strip().lower() for c in header}
    return "script_segment" in columns and not (columns & _PLAN_STRUCTURE_COLUMNS)


def overscaled_failure_summary(errors) -> str:
    """Plain-language, actionable summary for an Overscaled/Exp Solar failure.
    The raw text (ffmpeg stderr can be ~2,000 characters) goes to the log
    and the dialog's collapsible Details, not the headline."""
    text = "\n".join(str(e) for e in (errors or [])).strip()
    low = text.lower()
    if "voiceover doesn't match" in low:
        return text.splitlines()[0]
    if "overlapping nodes" in low:
        return ("The layout couldn't fit every card of one chapter on screen at once. Your assets are "
                "kept — please report this with the log; splitting that chapter's rows usually avoids it.")
    if "scene_number" in low and "repeated" in low:
        return "Two or more CSV rows share a scene number. Give every row its own scene_number, then import it again."
    if "voiceover file not found" in low:
        return "The voiceover file can't be found. Re-import the voiceover, then Generate again."
    if "csv not found" in low or "could not read overscaled csv" in low:
        return "The plan's CSV file can't be read. Re-import it, then Generate again."
    if "csv adaptation failed" in low or "missing required column" in low:
        return "The CSV doesn't match this style's format. Check the log for the first problem row."
    if "media resolution failed" in low:
        return ("Some visuals couldn't be fetched. Your plan is unchanged — use Retry or Src on the "
                "affected scenes, then Generate again.")
    if "failed validation" in low:
        return "The rendered video is incomplete or unreadable, so it was not kept. Generate again."
    if "render failed" in low or "segment join failed" in low or "pipeline failed" in low:
        return ("The video encoder stopped before finishing. Your plan and downloaded visuals are kept — "
                "Generate again; if it repeats, check free disk space.")
    if "final export failed" in low:
        return "The final video couldn't be written. Check free disk space and the output folder, then Generate again."
    first = text.splitlines()[0] if text else "Unknown error"
    return first if len(first) <= 200 else first[:197] + "…"


def scene_source_badge(scene) -> tuple[str, str, str]:
    """Badge label for a scene row; unroutable AI rows are Unassigned, not Manual."""
    from providers.router import SceneAssetRouter

    asset_type = (getattr(scene, "asset_type", None) or "").strip().lower()
    if asset_type == "local_video":
        return ("Local Video", _MUTED, "transparent")
    if asset_type == "local_image":
        return ("Local Image", _MUTED, "transparent")

    source = SceneAssetRouter.classify(scene)
    if source is not None:
        return SOURCE_BADGE.get(
            source,
            (
                str(getattr(source, "value", source)).replace("_", " ").title(),
                _MUTED,
                "transparent",
            ),
        )
    if asset_type == "local":
        return SOURCE_BADGE[AssetSource.LOCAL]
    return _UNASSIGNED_BADGE

STATUS_COLOR = {
    "waiting": _QUEUED,
    "queued": _QUEUED,
    "searching": _PROCESSING,
    "matching": _PROCESSING,
    "extracting": _PROCESSING,
    "generating": _PROCESSING,
    "downloading": _PROCESSING,
    "cancelling": _PROCESSING,
    "ready": _SUCCESS,
    "success": _SUCCESS,
    "failed": _DANGER,
    "needs_action": _WARNING,
    "timeout": _WARNING,
    "cancelled": _SKIPPED,
    "skipped": _SKIPPED,
    "rendering": _PROCESSING,
    "retrying": _PROCESSING,
    "using_alternative": _PROCESSING,
    "adding_local": _PROCESSING,
}


def _status_display(status: str) -> tuple[str, str]:
    """Return (label with icon, color) for scene status."""
    mapping = {
        "ready": ("✓ READY", _SUCCESS),
        "success": ("✓ READY", _SUCCESS),
        "generating": ("⟳ PROCESSING", _PROCESSING),
        "searching": ("⟳ PROCESSING", _PROCESSING),
        "downloading": ("⟳ PROCESSING", _PROCESSING),
        "extracting": ("⟳ PROCESSING", _PROCESSING),
        "matching": ("⟳ PROCESSING", _PROCESSING),
        "retrying": ("⟳ PROCESSING", _PROCESSING),
        "using_alternative": ("⟳ PROCESSING", _PROCESSING),
        "adding_local": ("⟳ PROCESSING", _PROCESSING),
        "rendering": ("⟳ PROCESSING", _PROCESSING),
        "cancelling": ("⟳ PROCESSING", _PROCESSING),
        "waiting": ("◌ QUEUED", _QUEUED),
        "queued": ("◌ QUEUED", _QUEUED),
        "needs_action": ("⚠ NEEDS ACTION", _WARNING),
        "failed": ("⚠ NEEDS ACTION", _WARNING),
        "timeout": ("⚠ NEEDS ACTION", _WARNING),
        "skipped": ("— SKIPPED", _SKIPPED),
        "continues": ("↳ CONTINUES SHOT", _SKIPPED),
        "cancelled": ("⊘ CANCELLED", _SKIPPED),
    }
    if status in mapping:
        return mapping[status]
    label = status.replace("_", " ").upper()
    return (label, _MUTED)

# app.py-level copies of ui.theme's palette (the _X = _ui_theme.X block
# above) and the tables built from them. Re-derived on a live theme switch —
# plain constants by NAME from ui.theme, the badge/status tables (all text
# colors) through the text-role remap — so rows/labels built AFTER the switch
# use the new palette instead of the one captured at import.
_PALETTE_NAMES = (
    "BG", "PANEL", "PANEL_ALT", "CARD", "CARD_HOVER", "ROW_ALT", "BORDER", "TEXT", "MUTED",
    "ACCENT", "ACCENT_HOV", "ACCENT_DARK", "ACCENT_SEL", "ACCENT_BORDER", "SUCCESS",
    "PROCESSING", "QUEUED", "WARNING", "DANGER", "DANGER_BG", "SKIPPED",
)
_PALETTE_NAMES = _PALETTE_NAMES + ("ACCENT_TEXT",)


def _sync_palette_from_theme(text_remap: dict) -> None:
    global _COPPER, _STEPPER_DONE, SOURCE_BADGE, _UNASSIGNED_BADGE, STATUS_COLOR
    for name in _PALETTE_NAMES:
        globals()[f"_{name}"] = getattr(_ui_theme, name)
    _COPPER = _ui_theme.ACCENT
    _STEPPER_DONE = _ui_theme.STEPPER_DONE
    SOURCE_BADGE = _ui_theme.remap_color_value(SOURCE_BADGE, text_remap)
    _UNASSIGNED_BADGE = _ui_theme.remap_color_value(_UNASSIGNED_BADGE, text_remap)
    STATUS_COLOR = _ui_theme.remap_color_value(STATUS_COLOR, text_remap)


STAGE_PROGRESS = {
    "[0/4]": 5,
    "[1/4]": 25,
    "[2/4]": 50,
    "[3/4]": 70,
    "[4/4]": 95,
}

# PHASE 8: in-process preview-thumbnail memoization, keyed by the source
# video's (resolved path, size, mtime_ns) — same identity convention as
# media_metadata_cache.py. Re-showing the preview for an unchanged output
# file skips the ffmpeg frame-extraction subprocess entirely. Process-local
# only, never persisted, and any lookup/store failure just falls back to
# re-extracting, exactly as before this cache existed.
_THUMBNAIL_CACHE: dict[tuple, bytes] = {}


def _video_identity(path: Path) -> Optional[tuple]:
    try:
        st = path.stat()
        return (str(path.resolve()), st.st_size, st.st_mtime_ns)
    except OSError:
        return None


# Phase 2: scene-browser row thumbnails. Same identity-keyed, in-process,
# never-persisted cache convention as _THUMBNAIL_CACHE above — separate
# dict because these are small square CTkImage objects (not raw JPEG
# bytes) sized for a 28px table row, not the post-render preview panel.
_SCENE_THUMB_CACHE: dict[tuple, "ctk.CTkImage"] = {}
_SCENE_THUMB_SIZE = 22


def _scene_thumbnail_image(path, size: int = _SCENE_THUMB_SIZE) -> Optional["ctk.CTkImage"]:
    """Still-image scenes only (Flow/stock/manual PNG/JPG) — decoding a video
    frame per row via ffmpeg would not stay lazy-cheap at 200+ scenes, so
    video-sourced scenes simply show no thumbnail here (their badge/status
    already indicates type). Never raises: any decode failure just means no
    thumbnail for that row, never a broken scene list. ``size`` lets the
    same cache serve both the dense scene-row icon and the larger Inspector
    preview (Phase 2 item I) — each size is keyed separately."""
    if not path:
        return None
    p = Path(path)
    if p.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
        return None
    key = _video_identity(p)
    if key is None:
        return None
    key = key + (size,)
    cached = _SCENE_THUMB_CACHE.get(key)
    if cached is not None:
        return cached
    try:
        from PIL import Image

        img = Image.open(p).convert("RGB")
        img.thumbnail((size, size))
        ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=img.size)
        _SCENE_THUMB_CACHE[key] = ctk_img
        return ctk_img
    except Exception:
        return None


class _PipelineCancelled(Exception):
    """Raised inside _run_pipeline when asset resolution was cancelled by the user,
    so it can be routed to a distinct 'cancelled' outcome instead of 'error'."""


class _QueueWriter:
    """Redirect stdout/stderr into a thread-safe queue for the GUI log."""

    def __init__(self, q: queue.Queue, also: StringIO | None = None):
        self.q = q
        self.also = also
        self._buf = ""

    def write(self, text: str) -> int:
        if not text:
            return 0
        if self.also is not None:
            self.also.write(text)
        self._buf += text
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            self.q.put(("log", line + "\n"))
        return len(text)

    def flush(self) -> None:
        if self._buf:
            self.q.put(("log", self._buf))
            self._buf = ""


class _OutputRouter:
    """One permanent sys.stdout / sys.stderr. Each job's worker sends its prints to its own writer; any other thread
    (a job's helper threads) goes to the newest running job's writer, else the real terminal. Jobs that finish out of
    order (a Retry during Generate) can no longer leave output pointed at a finished job's log."""

    def __init__(self, base):
        self.base = base

    def _target(self):
        with _ROUTE_LOCK:
            w = _ROUTE_BY_THREAD.get(threading.get_ident())
            if w is None and _ROUTE_STACK:
                w = _ROUTE_STACK[-1]
        return w if w is not None else self.base

    def write(self, text):
        t = self._target()
        if t is None:                       # windowed exe: no terminal
            return len(text or "")
        return t.write(text)

    def flush(self):
        t = self._target()
        if t is not None:
            try:
                t.flush()
            except Exception:
                pass

    def __getattr__(self, name):            # encoding, isatty, fileno ... from the real stream
        return getattr(self.base, name)


_ROUTE_LOCK = threading.Lock()


class _ProgressTap:
    """A background Whisper thread's output: the last line is kept in slot["last"] ("[1/4] Transcribing… 40% …"), the text
    goes on to the newest running job's log, else the terminal."""

    def __init__(self, slot):
        self.slot = slot

    def write(self, text):
        line = (text or "").strip().splitlines()
        if line and "Transcribing" in line[-1]:
            self.slot["last"] = line[-1].replace("[1/4] ", "")
        with _ROUTE_LOCK:
            w = _ROUTE_STACK[-1] if _ROUTE_STACK else None
        w = w if w is not None else getattr(sys.stdout, "base", None)
        return w.write(text) if w is not None else len(text or "")

    def flush(self):
        pass


def _whisper_thread_setup(slot, model) -> None:
    """In a background Whisper thread: keep its latest progress line in slot["last"] (a Generate waiting for it shows it), and on a
    PC with 4 cores or fewer load the CPU model with one core fewer, so the window keeps a core (empty cards while it read, Windows)."""
    with _ROUTE_LOCK:
        _ROUTE_BY_THREAD[threading.get_ident()] = _ProgressTap(slot)
    try:
        import whisper_backend as _wb
        if not _wb.gpu_available() and (os.cpu_count() or 4) <= 4:
            with vg._WHISPER_LOCK:
                if vg._WHISPER_CACHE.get("size") != str(model):
                    from faster_whisper import WhisperModel
                    vg._WHISPER_CACHE.clear()
                    vg._WHISPER_CACHE.update(size=str(model), model=WhisperModel(str(model), device="cpu", compute_type="int8",
                                                                                cpu_threads=max(1, (os.cpu_count() or 4) - 1), num_workers=1))
    except Exception:
        pass
_ROUTE_BY_THREAD: dict = {}
_ROUTE_STACK: list = []


def _start_freeze_helpers(app) -> None:
    """Window freezes are recorded with the code that caused them (~/SYT_lag_report.txt, ui/lag_probe.py), and the graphics
    template library is read off the main thread (its first read froze the window 2.3 s on Windows during a plan check)."""
    try:
        import gfx_templates as _gfx_templates
        threading.Thread(target=_gfx_templates.load_library, name="gfx-library-warm", daemon=True).start()
    except Exception:
        pass
    try:
        from ui import lag_probe as _lag_probe
        _lag_probe.start(app)
        _lag_probe.install_error_log(app)   # errors inside the window (a page that fails to build) -> ~/SYT_error_log.txt
    except Exception:
        pass


def _install_output_router() -> None:
    if not isinstance(sys.stdout, _OutputRouter):
        sys.stdout = _OutputRouter(sys.stdout)  # type: ignore[assignment]
    if not isinstance(sys.stderr, _OutputRouter):
        sys.stderr = _OutputRouter(sys.stderr)  # type: ignore[assignment]


def _redirect_output(writer) -> None:
    """This thread's prints (and its helper threads') go to ``writer`` until _restore_output(writer)."""
    _install_output_router()
    with _ROUTE_LOCK:
        _ROUTE_BY_THREAD[threading.get_ident()] = writer
        _ROUTE_STACK.append(writer)


def _restore_output(writer) -> None:
    with _ROUTE_LOCK:
        for k in [k for k, w in _ROUTE_BY_THREAD.items() if w is writer]:
            del _ROUTE_BY_THREAD[k]
        while writer in _ROUTE_STACK:
            _ROUTE_STACK.remove(writer)


_STEPPER_STEPS = ("Script", "Scenes", "Assets", "Voice", "Render")
_STEPPER_DONE = _ui_theme.STEPPER_DONE
_PASTE_SCRIPT_MODES = frozenset({"Paste script", "Paste script", "AI Script"})
_VO_AWARE_MODES = frozenset({"VO-Aware plan", "VO-Aware Plan", "Option 3"})
_PROD_AI_CLOUD = "AI / Cloud Production"
_PROD_LOCAL_ASSETS = "Local Assets"
_LOCAL_ASSETS_PROD_MODES = frozenset({_PROD_LOCAL_ASSETS, "Local assets", "LOCAL ASSETS"})


# Pages built on first use: shell key -> ui.views class name.
_LAZY_VIEWS = {
    "project": "ProjectView",
    "brand_style": "BrandStyleView",
    "research": "ResearchView",
    "audio": "AudioView",
    "music": "MusicView",
    "editorial": "EditorialView",
    "render": "RenderView",
    "qa": "QAView",
    "about": "AboutOwnershipView",
    "tools": "ToolsView",
    "graphics": "GraphicsView",
    "voiceover": "VoiceoverView",   # free Edge neural voices (ui/voiceover_view.py, edge_voiceover.py)
    "uploads": "UploadsView",       # YouTube channels + the uploading computer (ui/uploads_view.py, upload_videos.py)
}


def _lazy_view(key: str) -> property:
    return property(lambda self: self._shell.view(key))


def _enoch_template_timeline(app, config: dict, timeline):
    """Enoch Template only: a card already IS the scene's text, so no lower third or callout is drawn over it."""
    if not config.get("enoch_template") or not timeline:
        return timeline
    try:
        from ancient_texts.integration import drop_graphics_on_cards

        return drop_graphics_on_cards(timeline, getattr(app, "_workspace", None))
    except Exception as exc:
        print(f"[ENOCH TEMPLATE] Card overlay filter skipped ({exc})")
        return timeline


def _enoch_template_active(app) -> bool:
    """Enoch Template is the open project's style. False for anything without the check (test doubles, other windows)."""
    check = getattr(app, "_enoch_template_on", None)
    return bool(check()) if callable(check) else False


class _StylePickerState:
    """What the style cards show as chosen (get/set like the segmented button they replace)."""

    def __init__(self, app) -> None:
        self._app, self._value = app, "Normal video"

    def get(self) -> str:
        return self._value

    def set(self, value: str) -> None:
        self._value = value
        self._app._paint_style_cards(value)

    def grid_info(self) -> dict:
        return self._app._style_grid.grid_info()


def _span_text(t: float) -> str:
    return f"{int(t // 60)}:{int(t % 60):02d}"


class VideoGeneratorApp(ctk.CTk):
    _view_project = _lazy_view("project")
    _view_brand_style = _lazy_view("brand_style")
    _view_research = _lazy_view("research")
    _view_audio = _lazy_view("audio")
    _view_music = _lazy_view("music")
    _view_editorial = _lazy_view("editorial")
    _view_render = _lazy_view("render")
    _view_qa = _lazy_view("qa")
    _view_about = _lazy_view("about")
    _view_graphics = _lazy_view("graphics")

    # Worker threads (every style's progress_cb, log and finish) call self.after(...). Tk only accepts that while the main thread
    # is inside mainloop; when a main-thread step runs longer than ~1 s (building a page on a slow Windows machine) the worker gets
    # RuntimeError('main thread is not in main loop') and the run fails ("Unexpected error"). A call from another thread is queued
    # here instead and scheduled by the main thread a few milliseconds later; calls from the main thread are unchanged.
    _THREAD_AFTER_PUMP_MS = 15

    def after(self, ms, func=None, *args):
        if func is not None and threading.current_thread() is not threading.main_thread():
            q = self.__dict__.get("_thread_after_queue")
            if q is None:
                q = self.__dict__.setdefault("_thread_after_queue", queue.SimpleQueue())
            q.put((ms, func, args))
            return ""
        if func is not None and not self.__dict__.get("_thread_after_pumping"):
            self.__dict__.setdefault("_thread_after_queue", queue.SimpleQueue())
            self._thread_after_pumping = True
            super().after(self._THREAD_AFTER_PUMP_MS, self._pump_thread_after)
        return super().after(ms, func, *args)

    def _pump_thread_after(self) -> None:
        q = self.__dict__.get("_thread_after_queue")
        try:
            while q is not None:
                ms, func, args = q.get_nowait()
                super().after(ms, func, *args)
        except queue.Empty:
            pass
        except tk.TclError:
            return   # the window is gone
        try:   # Tk objects a worker thread's garbage collection let go of: their Tcl cleanup runs here (tk_thread_guard)
            from tk_thread_guard import drain as _drain_tk_cleanups
            _drain_tk_cleanups()
        except Exception:
            pass
        try:
            super().after(self._THREAD_AFTER_PUMP_MS, self._pump_thread_after)
        except tk.TclError:
            pass

    def __init__(self) -> None:
        super().__init__()
        self.title("Semantic YT Studio")
        self.geometry("1280x820")
        self.minsize(900, 600)
        self._qa_ui_dirty = False
        self._qa_ui_scheduled = False
        # Scoped-repaint bookkeeping for _flush_qa_ui: a per-scene event
        # (scene_busy/scene_asset/etc.) only ever needs to repaint ITS OWN
        # row, but _sync_scene_statuses_from_results/_paint_qa_chrome used to
        # unconditionally re-walk every row on every debounced flush --
        # O(total scenes) per tick regardless of how many actually changed,
        # measured at ~330ms/flush at 130 scenes (see the Exp Solar header-
        # lag diagnostic). _mark_scene_dirty() records just the changed
        # key(s); any OTHER caller of _refresh_qa_ui() (bulk actions,
        # selection changes, CSV reload, ...) sets _qa_ui_full_repaint
        # instead, which keeps today's exact full-table-repaint behavior for
        # every path not specifically switched to the scoped one below.
        self._dirty_scene_keys: set[str] = set()
        self._qa_ui_full_repaint = False
        self._qa_persist_at = 0.0
        self._log_visible = False
        self._issues_visible = False
        self._log_backlog: list[str] = []
        self._log_ui_buf: list[str] = []
        self._log_ui_scheduled = False
        self._scene_row_signature: tuple = ()
        self._selected_scene_key: str | None = None
        self._cta_action = "picker"
        self._stepper_index = 0
        self._stepper_compact = False
        self._chip_ellipsis = False
        self._project_chip_full = "No project"
        self._project_picker = None
        self._optional_open = False
        # Single source of truth for which pipeline the shared Generate
        # button routes to — "normal" (existing Flow/Visual Director path,
        # unchanged) or "overscaled". See _on_generate/_sync_primary_cta.
        self.generation_mode = "normal"

        # Follow the saved theme (ui.theme resolves dark/light/system at
        # import). Hardcoding "Dark" here kept every CustomTkinter-default-
        # colored widget dark even when Light was saved.
        ctk.set_appearance_mode("Light" if _ui_theme.active_appearance() == "light" else "Dark")
        ctk.set_default_color_theme("blue")
        _ui_theme.install_ctk_theme()
        from ui import a11y as _ui_a11y

        _ui_a11y.install()  # every button: Tab-reachable, Space/Return to press, visible focus ring
        from ui import ctk_perf as _ui_ctk_perf

        _ui_ctk_perf.install()  # no full-app layout flush per scrollbar redraw (window builds ~40% faster)
        self.configure(fg_color=_BG)

        self._ui_queue: queue.Queue = queue.Queue()
        # ui_latest(): newest callback per key, applied once per _poll_queue drain (progress ticks coalesce).
        self._ui_latest: dict = {}
        self._ui_latest_lock = threading.Lock()
        self._worker: threading.Thread | None = None
        self._running = False
        self._last_output: str | None = None
        self._prev_image = None
        self._settings = load_settings()
        self._workspace = None
        self._project_menu_lock = False
        self._log_disk_buf: list[str] = []
        self._log_disk_scheduled = False
        self._scene_preview_cache_sig = None
        # Windows CustomTkinter freezes if we process hundreds of scene events
        # (each forcing a full QA rebuild) in one poll tick.
        self._UI_QUEUE_BATCH = 48
        self._UI_QUEUE_LOG_BATCH = 2000  # log lines drained per tick (one joined write), on top of the 48 events
        self._QA_UI_IDLE_MS = 50
        self._QA_UI_RUNNING_MS = 200
        raw_root = (self._settings.get("projects_root") or "").strip()
        self._projects_root = Path(raw_root) if raw_root else default_projects_root()

        # Asset pipeline state — built lazily on first use (main run or Regenerate)
        self._asset_manager: AssetManager | None = None
        self._flow_engine_manager = None
        # Guards the lazy-create-on-first-use below: Settings' auto-connect and a
        # user clicking Add Account can both race to create the FlowEngineManager
        # at nearly the same time. An unprotected "if None: create" here can create
        # TWO separate instances (each with its own internal lock, so neither one's
        # locking helps) — confirmed via a real concurrent-thread reproduction that
        # crashed the Flow engine with EADDRINUSE. See report.
        self._flow_engine_manager_lock = threading.Lock()
        self._auth_session = None  # licensing.AuthSession when signed in
        # Supabase video_generation_events telemetry (never affects a run).
        self._generation_tracker = None
        self._normal_tracking = None
        self._overscaled_tracking = None

        # Parent containers reused by helpers
        self._left_panel: ctk.CTkFrame | None = None
        self._right_panel: ctk.CTkFrame | None = None

        self._scene_render_gen = 0
        self._sfx_ready = False

        self._build_ui()
        self._apply_defaults()
        self._poll_queue()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        # Seed bundled SFX after first paint so startup isn't blocked on copy I/O.
        # ensure_sfx_library is idempotent; also re-checked before smart-editing mix.
        self.after_idle(self._ensure_sfx_ready)
        self.after_idle(self._ensure_licensed_then_picker)
        if str(os.environ.get("VIDEOGEN_DUMP_DIAGNOSTICS", "")).strip().lower() in (
            "1",
            "true",
            "yes",
        ):
            self.after_idle(self._dump_performance_diagnostics)
    # ---------- UI ----------

    def _build_ui(self) -> None:
        self._set_window_icon()
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._init_ui_vars()

        self._shell = AppShell(
            self,
            on_nav=self._on_shell_nav,
            on_switch_project=self._open_project_picker,
            on_settings=self._open_settings,
            on_close_instances=self._close_flow_instances,
            on_primary_cta=self._on_primary_cta,
            on_toggle_issues=self._toggle_issues,
            project_chip_var=self._project_chip_var,
            stage_var=self.stage_var,
            hint_var=self.hint_var,
            qa_counter_var=self.qa_counter_var,
            status_line_var=self.status_line_var,
            cache_var=self.cache_status_var,
            logo_image=self._logo_ctk,
            on_toggle_theme=self._on_toggle_theme,
            theme_label_var=self._theme_label_var,
            save_state_var=self._save_state_var,
        )
        self._shell.grid(row=0, column=0, sticky="nsew")
        self._topbar = self._shell.topbar
        self.progress = self._shell.progress
        self.generate_btn = self._shell.generate_btn
        self.issues_toggle_btn = self._shell.issues_toggle_btn
        self._settings_btn = self._shell.settings_btn
        self._close_instances_btn = self._shell.close_instances_btn
        self._project_chip_label = self._shell.project_chip_label
        self._project_menu = None
        self.top_analyze_btn = None
        self._stepper_labels = []
        self._stepper_full = ctk.CTkFrame(self, fg_color="transparent")
        self._stepper_compact_label = ctk.CTkLabel(self, text="")
        self._stepper_compact_label.grid_remove()

        # The three pages the app builds its own controls into are created now;
        # every other page is built the first time it is opened (or its
        # self._view_* attribute is read) — fewer widgets at startup, which is
        # what dominates launch time on Windows.
        self._view_script = ui_views.ScriptView(self._shell.center, self)
        self._view_visual_director = ui_views.VisualDirectorView(self._shell.center, self)
        self._view_visual = ui_views.VisualPlanView(self._shell.center, self)
        self._shell.center.grid_columnconfigure(0, weight=1)
        self._shell.center.grid_rowconfigure(0, weight=1)
        for key, view in (
            ("script", self._view_script),
            ("visual_director", self._view_visual_director),
            ("visual_plan", self._view_visual),
        ):
            self._shell.register_view(key, view)
        for key, cls in _LAZY_VIEWS.items():
            self._shell.register_view(key, lambda cls=cls: getattr(ui_views, cls)(self._shell.center, self))

        self._build_left_sections(parent=self._view_script.content)
        # Moved out of the Script tab into its own "Visual Director" tab —
        # this is the Exp Solar/Overscaled Local Visual Planner workflow's
        # dedicated home, so it has room to grow (optional Gemini
        # enhancement, manual overrides, prompt review, ...) without
        # crowding the plain-CSV script workflow. Always visible (never
        # grid_remove()'d) per spec — only its CSV picker/Generate button
        # are gated behind the switch.
        self._build_style_picker(self._view_visual_director.content, row=0)
        self._shell._on_renav = lambda _k: _style_pages.change_style(self)   # Visual Director clicked again: back to the style picker
        self._build_overscaled_section(self._view_visual_director.content, row=1)
        self._build_pakmap_section(self._view_visual_director.content, row=2)
        self._build_hybrid_section(self._view_visual_director.content, row=3)
        self._build_starmap_section(self._view_visual_director.content, row=4)
        if self._weather_on():
            self._build_weather_section(self._view_visual_director.content, row=5)
        self._build_whatif_section(self._view_visual_director.content, row=6)
        self._sync_style_picker()
        self._build_scenes_workspace(parent=self._view_visual.content)
        # Details panel is created inside inspector_body by _build_scenes_workspace.
        self._shell.navigate("script")
        try:   # Jobs drawer, sidebar step ticks, recent styles, Tools fold (ui/home.py; reads state only)
            from ui import home as _ui_home
            _ui_home.install(self)
        except Exception as exc:
            print(f"[UI] Home extras skipped ({exc})")
        self._refresh_cache_status()
        self._topbar.bind("<Configure>", self._on_topbar_configure, add="+")
        self._scene_window_first = 0
        self._scene_window_last = 0
        self._scene_window_bound = False
        self._scene_scroll_frac = 0.0
        self._editorial_plan_cache: dict | None = None
        self._editorial_plan_mtime = 0.0
        # PHASE 3: scene_number -> scene-dict index, built once per plan load
        # instead of _editorial_scene_lookup linearly rescanning plan["scenes"]
        # on every call. Invalidated everywhere _editorial_plan_cache is.
        self._editorial_scene_index: dict | None = None


    def _on_shell_nav(self, key: str) -> None:
        # Preserve Visual Plan scroll index across navigations.
        prev = getattr(self, "_shell_prev_view", None)
        if prev == "visual_plan" and key != "visual_plan":
            self._remember_scene_scroll()
        view = self._shell.views.get(key)
        if view is not None and hasattr(view, "on_show"):
            try:
                view.on_show()
            except Exception as exc:
                self._append_log(f"[UI] View refresh skipped ({exc})\n")
        if key == "visual_plan" and prev != "visual_plan":
            self.after_idle(self._restore_scene_scroll)
        self._shell_prev_view = key
        self._refresh_cache_status()

    def _goto_workflow_view(self, key: str) -> None:
        """Move the shell sidebar to the next workflow stage after a task completes."""
        shell = getattr(self, "_shell", None)
        if shell is None:
            return
        try:
            shell.navigate(key)
        except Exception:
            return

    # ---------- Phase 2: theme, undo/redo, save-state ----------

    def _theme_button_label(self) -> str:
        mode = _ui_theme.current_mode()
        return {"dark": "\u263E", "light": "\u2600", "system": "\u25D0"}.get(mode, "\u25D0")

    def _on_toggle_theme(self) -> None:
        """Cycle Dark -> Light -> System -> Dark. Persists immediately and
        re-themes the shell chrome live; full effect on already-built view
        content applies next launch (see ui/theme.py's set_mode docstring)."""
        order = ("dark", "light", "system")
        current = _ui_theme.current_mode()
        nxt = order[(order.index(current) + 1) % len(order)] if current in order else "dark"
        self._apply_theme_mode(nxt)

    def _apply_theme_mode(self, mode: str) -> None:
        """Switch the WHOLE window live, not just the shell chrome.

        Previously only the top bar/sidebar were repainted; every view's
        content (Visual Plan table, log, inspector, dialogs) kept the old
        palette baked into its widgets — a half-dark/half-light window with
        white-on-white text — and app.py's import-time color copies (_BG,
        _ROW_ALT, SOURCE_BADGE, STATUS_COLOR, ...) kept building NEW rows in
        the old palette too."""
        old_tokens = _ui_theme.active_tokens()
        _ui_theme.set_mode(mode)
        maps = _ui_theme.color_remaps(old_tokens, _ui_theme.active_tokens())
        ctk.set_appearance_mode("Light" if _ui_theme.active_appearance() == "light" else "Dark")
        _sync_palette_from_theme(maps["text"])
        _ui_theme.recolor_widget_tree(self, maps)
        self._theme_label_var.set(self._theme_button_label())
        shell = getattr(self, "_shell", None)
        if shell is not None:
            shell.apply_theme_chrome()
        # Rebuild the Visual Plan rows from the new palette (their badge/
        # status/zebra colors come from the module-level tables above).
        self._scene_row_signature = ()
        self._render_scene_rows()

    def _mark_saved(self) -> None:
        self._save_state_var.set("Saved")

    def _mark_saving(self) -> None:
        self._save_state_var.set("Saving…")

    def _mark_unsaved(self, _reason: str = "") -> None:
        self._save_state_var.set("Unsaved changes")

    def _open_issues_drawer(self) -> None:
        """Show Issues drawer when unresolved scenes exist (Need Attention / bulk retry)."""
        snap = self._qa_snapshot() if self._scene_rows else None
        if snap is None or not snap.needs_action:
            return
        drawer = getattr(self, "_issues_drawer", None)
        if drawer is None:
            return
        self._issues_visible = True
        try:
            drawer.grid(row=2, column=0, sticky="ew", padx=16, pady=(8, 0))
        except Exception:
            return
        self._rebuild_issues(snap)

    def _refresh_cache_status(self) -> None:
        ws = self._workspace
        if ws is None:
            self.cache_status_var.set("No project")
            return
        bits = []
        if (ws.state_dir / "editorial_plan.json").is_file():
            bits.append("Editorial")
        if (ws.state_dir / "smart_editing.json").is_file():
            bits.append("Smart")
        if (ws.state_dir / "editorial_qa.json").is_file():
            bits.append("QA")
        self.cache_status_var.set("Cached: " + ", ".join(bits) if bits else "Cache empty")

    def _mount_inspector_into_shell(self) -> None:
        """No-op: details are parented to inspector_body at build time."""
        return

    def _ensure_details_in_inspector(self) -> None:
        panel = getattr(self, "_details_panel", None)
        if panel is None:
            return
        try:
            panel.grid()
        except Exception:
            pass

    def _load_editorial_plan_cached(self) -> dict:
        """Read editorial_plan.json only when mtime changes (no rebuild)."""
        ws = self._workspace
        if ws is None:
            self._editorial_plan_cache = None
            self._editorial_scene_index = None
            return {}
        path = ws.state_dir / "editorial_plan.json"
        try:
            mtime = path.stat().st_mtime if path.is_file() else 0.0
        except OSError:
            return self._editorial_plan_cache or {}
        if self._editorial_plan_cache is not None and mtime == self._editorial_plan_mtime:
            return self._editorial_plan_cache
        data = {}
        if mtime:
            try:
                import json
                raw = json.loads(path.read_text(encoding="utf-8"))
                data = raw if isinstance(raw, dict) else {}
            except (OSError, ValueError):
                data = {}
        self._editorial_plan_cache = data
        self._editorial_plan_mtime = mtime
        self._editorial_scene_index = None  # stale — rebuilt lazily on next lookup
        return data

    def _editorial_scene_index_for(self, plan: dict) -> dict:
        """scene_number -> scene dict, built once per plan load (PHASE 3).

        Reachable by both a scene's raw string scene_number and its
        int-normalized form (e.g. "007" and "7" resolve to the same entry),
        matching _editorial_scene_lookup's original two-pass string-then-int
        comparison exactly — only the O(n)-per-call rescan is removed.
        """
        if self._editorial_scene_index is not None:
            return self._editorial_scene_index
        index: dict = {}
        for s in plan.get("scenes") or []:
            raw_key = str(s.get("scene_number"))
            index.setdefault(raw_key, s)
            try:
                index.setdefault(str(int(raw_key)), s)
            except (TypeError, ValueError):
                pass
        self._editorial_scene_index = index
        return index

    def _editorial_scene_lookup(self, scene_number) -> dict:
        plan = self._load_editorial_plan_cached()
        index = self._editorial_scene_index_for(plan)
        key = str(scene_number)
        if key in index:
            return index[key]
        try:
            return index.get(str(int(key)), {})
        except (TypeError, ValueError):
            return {}

    @staticmethod
    def _format_scene_timecode(seconds: float) -> str:
        s = max(0.0, float(seconds or 0.0))
        m = int(s // 60)
        rem = s - m * 60
        return f"{m}:{rem:04.1f}"

    def _scene_time_label(self, scene_number) -> str:
        """Timeline window for this scene (from editorial plan after align/render)."""
        ed = self._editorial_scene_lookup(scene_number)
        if ed.get("start") is None or ed.get("end") is None:
            return self._scene_segment_time_label(scene_number)
        try:
            start = float(ed.get("start"))
            end = float(ed.get("end"))
        except (TypeError, ValueError):
            return "—"
        if end <= 0 and start <= 0:
            return "—"
        if end < start:
            end = start
        return f"{self._format_scene_timecode(start)}–{self._format_scene_timecode(end)}"

    def _scene_segment_time_label(self, scene_number) -> str:
        """No editorial plan (What If, Hybrid, ... never write one): the row's own timecode, "0:05  What If shot s3 · 4.0 s — …"."""
        import re

        key = _scene_key(scene_number)
        row = next((r for r in (self._scene_rows or []) if _scene_key(r.scene_number) == key), None)
        m = re.match(r"\s*(\d+):(\d\d(?:\.\d+)?)(?!\d)", str(getattr(row, "script_segment", "") or ""))
        if m is None:
            return "—"
        start = int(m.group(1)) * 60 + float(m.group(2))
        dur = re.search(r"·\s*(\d+(?:\.\d+)?)\s*s\b", row.script_segment)
        if dur is None:
            return self._format_scene_timecode(start)
        return f"{self._format_scene_timecode(start)}–{self._format_scene_timecode(start + float(dur.group(1)))}"

    def _invalidate_stale_editorial_timeline(self) -> None:
        """Drop cached VO timeline so scene Time shows — until the next align.

        A fresh Visual Director plan changes beat structure; keeping
        editorial_plan.json would show stale windows (e.g. 0:00–0:10).
        """
        self._editorial_plan_cache = None
        self._editorial_plan_mtime = 0.0
        self._editorial_scene_index = None
        ws = self._workspace
        if ws is None:
            return
        if clear_editorial_plan(ws.state_dir):
            self._append_log(
                "[EDITORIAL] Cleared stale timeline — Time resets until voiceover align.\n"
            )
        self._refresh_cache_status()

    def _scene_asset_path(self, scene_number) -> Path | None:
        key = _scene_key(scene_number)
        result = self._asset_results.get(key)
        path = getattr(result, "path", None) if result is not None else None
        if path is not None and Path(path).is_file():
            return Path(path)
        images = self.images_var.get().strip()
        if not images:
            return None
        found = vg.find_image_for_scene(Path(images), scene_number)
        return found if found is not None and found.is_file() else None

    def _open_scene_asset(self, scene_number) -> None:
        path = self._scene_asset_path(scene_number)
        if path is None:
            messagebox.showinfo(
                "Open clip",
                f"No media file found for scene {scene_number} yet.",
            )
            return
        try:
            if sys.platform == "darwin":
                subprocess.Popen(["open", str(path)])
            elif sys.platform == "win32":
                os.startfile(str(path))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(path)])
            self.status_var.set(f"Opened scene {scene_number}: {path.name}")
        except Exception as exc:
            messagebox.showerror("Open clip", f"Scene {scene_number}'s clip could not be opened in your video player:\n{exc}\n\n"
                                              "The clip itself is fine and stays in the project. Try Open folder and open it from there.")

    def _init_ui_vars(self) -> None:
        self._theme_label_var = ctk.StringVar(value=self._theme_button_label())
        self._save_state_var = ctk.StringVar(value="")
        self._export_progress_var = ctk.StringVar(value="Idle")
        self._render_cache_hits = 0
        self.csv_var = ctk.StringVar()
        self.audio_var = ctk.StringVar()
        self.audio_var.trace_add("write", lambda *_: self._whisper_early_schedule())   # background word timing, see _whisper_early_run
        self.images_var = ctk.StringVar()
        self.local_assets_var = ctk.StringVar()
        self._local_check_var = ctk.StringVar(value="Select a CSV and local assets folder to check.")
        self.bg_var = ctk.StringVar()
        self.output_var = ctk.StringVar()
        # Remembered app-wide (they used to reset on every launch, so they were asked again every session).
        _whisper = str(self._settings.get("whisper_model") or "small")
        self.model_var = ctk.StringVar(value=_whisper if _whisper in ("tiny", "base", "small", "medium", "large-v3") else "small")
        self.model_var.trace_add("write", lambda *_: self._persist_setting("whisper_model", self.model_var.get()))
        self.captions_var = ctk.BooleanVar(value=bool(self._settings.get("captions", False)))
        self.captions_var.trace_add("write", lambda *_: self._persist_setting("captions", bool(self.captions_var.get())))
        # How the Captions switch draws them: "Classic" white outline, or "PakMap" (the map videos' yellow caption). Saved.
        self.caption_style_var = ctk.StringVar(value="PakMap" if self._settings.get("caption_style") == "pakmap" else "Classic")
        self.caption_style_var.trace_add("write", lambda *_: self._persist_caption_style())
        # Ken Burns zoom on still images (Smart Editing panel + Settings) —
        # saved like the other Smart Editing switches.
        self.zoom_var = ctk.BooleanVar(value=bool(self._settings.get("ken_burns", True)))
        self.ken_burns_intensity_var = ctk.StringVar(
            value=str(self._settings.get("ken_burns_intensity") or "Medium").title()
            if str(self._settings.get("ken_burns_intensity") or "Medium").title() in {"Low", "Medium", "High"}
            else "Medium"
        )
        self.zoom_var.trace_add("write", lambda *_: self._persist_ken_burns())
        self.smart_text_effects_var = ctk.BooleanVar(
            value=bool(self._settings.get("smart_text_effects", DEFAULT_SETTINGS["text_effects"]))
        )
        self.smart_sfx_var = ctk.BooleanVar(
            value=bool(self._settings.get("smart_sound_effects", DEFAULT_SETTINGS["sound_effects"]))
        )
        # Text is three switches: Smart Text Styles (smart_text_effects_var),
        # Graphics, Map Niche — the two new ones start where the old single
        # Text Effects switch was.
        _text_on = bool(self._settings.get("smart_text_effects", DEFAULT_SETTINGS["text_effects"]))
        self.smart_graphics_var = ctk.BooleanVar(value=bool(self._settings.get("smart_graphics", _text_on)))
        self.smart_map_niche_var = ctk.BooleanVar(value=bool(self._settings.get("smart_map_niche", _text_on)))
        self.smart_visual_transitions_var = ctk.BooleanVar(
            value=bool(
                self._settings.get(
                    "smart_visual_transitions",
                    DEFAULT_SETTINGS.get("visual_transitions", True),
                )
            )
        )
        self.smart_scene_ambience_var = ctk.BooleanVar(
            value=bool(
                self._settings.get(
                    "smart_scene_ambience",
                    DEFAULT_SETTINGS.get("scene_ambience", True),
                )
            )
        )
        def _smart_intensity_label(key: str, fallback_key: str = "intensity") -> str:
            raw = str(
                self._settings.get(key)
                or self._settings.get(f"smart_{fallback_key}", DEFAULT_SETTINGS.get(fallback_key, "medium"))
                or "medium"
            ).strip().title()
            return raw if raw in {"Low", "Medium", "High"} else "Medium"

        legacy = _smart_intensity_label("smart_intensity", "intensity")
        self.smart_text_intensity_var = ctk.StringVar(
            value=_smart_intensity_label("smart_text_effects_intensity") if self._settings.get("smart_text_effects_intensity") else legacy
        )
        self.smart_sfx_intensity_var = ctk.StringVar(
            value=_smart_intensity_label("smart_sound_effects_intensity") if self._settings.get("smart_sound_effects_intensity") else legacy
        )
        self.smart_transitions_intensity_var = ctk.StringVar(
            value=_smart_intensity_label("smart_visual_transitions_intensity") if self._settings.get("smart_visual_transitions_intensity") else legacy
        )
        self.smart_ambience_intensity_var = ctk.StringVar(
            value=_smart_intensity_label("smart_scene_ambience_intensity") if self._settings.get("smart_scene_ambience_intensity") else legacy
        )
        # Ambience bed level. -1.0 is the sentinel for "auto" (follow the
        # intensity step) because a Tk DoubleVar cannot hold None.
        _amb_vol = normalize_ambience_volume(
            self._settings.get("smart_scene_ambience_volume")
        )
        self.smart_ambience_volume_var = ctk.DoubleVar(
            value=-1.0 if _amb_vol is None else _amb_vol
        )
        # Keep legacy var in sync for any leftover reads.
        self.smart_intensity_var = self.smart_sfx_intensity_var
        self.smart_mode_var = ctk.StringVar(
            value=str(self._settings.get("smart_mode", DEFAULT_SETTINGS["mode"]))
        )
        self.pexels_key_var = ctk.StringVar(value=self._settings.get("pexels_api_key", ""))
        self.pixabay_key_var = ctk.StringVar(value=self._settings.get("pixabay_api_key", ""))
        self.gemini_key_var = ctk.StringVar(value=self._settings.get("gemini_api_key", ""))
        # Optional backup keys: Gemini switches to the next one when a key hits its quota or a transient limit (see visual_director.llm)
        self.gemini_backup_vars = [ctk.StringVar(value=self._settings.get(f"gemini_api_key_{i}", "")) for i in range(1, 5)]
        # AI routing: Groq as the second provider, which provider is on, and which model serves which job (empty = the built-in default)
        self.groq_key_var = ctk.StringVar(value=self._settings.get("groq_api_key", ""))
        self.gemini_enabled_var = ctk.BooleanVar(value=bool(self._settings.get("gemini_enabled", True)))
        self.groq_enabled_var = ctk.BooleanVar(value=bool(self._settings.get("groq_enabled", True)))
        _saved_models = self._settings.get("ai_models") or {}
        self.ai_model_vars = {k: ctk.StringVar(value=str(_saved_models.get(k, ""))) for k in
                              ("gemini_director", "gemini_second", "gemini_critic", "groq_director", "groq_critic", "groq_repair")}
        self._visual_plan = None
        self._manual_csv_backup = ""
        self.youtube_clip_duration_var = ctk.StringVar(
            value=str(self._settings.get("youtube_clip_duration", 3.5))
        )
        self.youtube_search_results_var = ctk.StringVar(
            value=str(self._settings.get("youtube_search_results", 5))
        )
        self.youtube_transcript_matching_var = ctk.BooleanVar(
            value=self._settings.get("youtube_transcript_matching", True)
        )
        self.current_project_title_var = ctk.StringVar(value="No project")
        self.current_project_meta_var = ctk.StringVar(value="Choose a project to start")
        self.project_menu_var = ctk.StringVar(value="(none)")
        self._project_chip_var = ctk.StringVar(value="No project")
        self._project_labels: dict[str, str] = {}
        self.stage_var = ctk.StringVar(value="SCRIPT")
        self.prod_ready_var = ctk.StringVar(value="")
        self.prod_processing_var = ctk.StringVar(value="")
        self.prod_queued_var = ctk.StringVar(value="")
        self.prod_needs_var = ctk.StringVar(value="")
        self.prod_mix_var = ctk.StringVar(value="")
        self.hint_var = ctk.StringVar(value="Choose a project to get started.")
        self.status_var = ctk.StringVar(value="Ready")
        self.status_line_var = ctk.StringVar(value="")
        self.cache_status_var = ctk.StringVar(value="Cache idle")
        self.qa_counter_var = ctk.StringVar(value="")
        self.prod_error_var = ctk.StringVar(value="")
        self.scenes_summary_var = ctk.StringVar(value="")
        self.qa_health_var = ctk.StringVar(value="")
        self.error_pos_var = ctk.StringVar(value="0 / 0")
        self.scene_search_var = ctk.StringVar(value="")
        self.qa_bulk_progress_var = ctk.StringVar(value="")
        self.issues_header_var = ctk.StringVar(value="No issues")
        self.details_text_var = ctk.StringVar(value="")
        self.voiceover_active_var = ctk.StringVar(value="No voiceover yet — needed to render")
        self.voice_play_progress_var = ctk.StringVar(value="")
        flow_saved = self._settings.get("flow_settings", {})
        _saved_model = flow_saved.get("model", FLOW_IMAGE_MODELS[1][0])
        self.flow_image_model_var = ctk.StringVar(value=RETIRED_FLOW_IMAGE_MODELS.get(_saved_model, _saved_model))
        self.flow_image_aspect_var = ctk.StringVar(
            value=flow_saved.get("aspectRatio", FLOW_IMAGE_ASPECT_RATIOS[0][0])
        )
        self._known_flow_accounts: list[dict] = []
        self._logo_ctk = None
        logo_path = _logo_path()
        if logo_path is not None:
            self._logo_ctk, _ = _logo_ctk_image(32)

    def _build_topbar(self) -> None:
        topbar = ctk.CTkFrame(self, fg_color=_PANEL, corner_radius=0)
        topbar.grid(row=0, column=0, columnspan=2, sticky="ew")
        topbar.grid_columnconfigure(1, weight=1)
        self._topbar = topbar

        left_zone = ctk.CTkFrame(topbar, fg_color="transparent")
        left_zone.grid(row=0, column=0, sticky="w", padx=(12, 8), pady=8)
        if self._logo_ctk is not None:
            ctk.CTkLabel(
                left_zone, image=self._logo_ctk, text="", fg_color="transparent",
            ).pack(side="left", padx=(0, 8))
        chip = ctk.CTkFrame(
            left_zone, fg_color=_CARD, corner_radius=8, border_width=1, border_color=_BORDER,
        )
        chip.pack(side="left", padx=(0, 6))
        self._project_chip_label = ctk.CTkLabel(
            chip, textvariable=self._project_chip_var,
            font=ctk.CTkFont(size=13, weight="bold"), text_color=_TEXT,
        )
        self._project_chip_label.pack(side="left", padx=10, pady=6)
        self._switch_btn = ctk.CTkButton(
            left_zone, text="Switch", width=72, height=30,
            fg_color="transparent", border_width=1, border_color=_BORDER,
            text_color=_TEXT, hover_color=_CARD_HOVER, font=ctk.CTkFont(size=12),
            command=self._open_project_picker,
        )
        self._switch_btn.pack(side="left")

        mid = ctk.CTkFrame(topbar, fg_color="transparent")
        mid.grid(row=0, column=1, sticky="ew", padx=8)
        mid.grid_columnconfigure(0, weight=1)
        self._stepper_full = ctk.CTkFrame(mid, fg_color="transparent")
        self._stepper_full.grid(row=0, column=0)
        self._stepper_labels: list[ctk.CTkLabel] = []
        for i, name in enumerate(_STEPPER_STEPS):
            if i:
                ctk.CTkLabel(
                    self._stepper_full, text="→", font=ctk.CTkFont(size=11),
                    text_color=_BORDER,
                ).pack(side="left", padx=4)
            lbl = ctk.CTkLabel(
                self._stepper_full, text=name,
                font=ctk.CTkFont(size=12, weight="bold"), text_color=_MUTED,
            )
            lbl.pack(side="left")
            self._stepper_labels.append(lbl)
        self._stepper_compact_label = ctk.CTkLabel(
            mid, text="Step 1 of 5 · Script",
            font=ctk.CTkFont(size=12, weight="bold"), text_color=_ACCENT_TEXT,
        )
        self._stepper_compact_label.grid(row=0, column=0)
        self._stepper_compact_label.grid_remove()

        right_zone = ctk.CTkFrame(topbar, fg_color="transparent")
        right_zone.grid(row=0, column=2, sticky="e", padx=(8, 12), pady=8)
        self.issues_toggle_btn = ctk.CTkButton(
            right_zone, textvariable=self.qa_counter_var, width=88, height=30,
            fg_color="transparent", border_width=1, border_color=_DANGER,
            text_color=_DANGER, hover_color=_DANGER_BG, font=ctk.CTkFont(size=11, weight="bold"),
            command=self._toggle_issues,
        )
        self.issues_toggle_btn.pack(side="left", padx=(0, 6))
        self.issues_toggle_btn.pack_forget()
        self._close_instances_btn = ctk.CTkButton(
            right_zone, text="Close instances", width=118, height=30,
            fg_color="transparent", border_width=1, border_color=_BORDER,
            text_color=_TEXT, hover_color=_CARD_HOVER, font=ctk.CTkFont(size=11),
            command=self._close_flow_instances,
        )
        self._close_instances_btn.pack(side="left", padx=(0, 6))
        self._settings_btn = ctk.CTkButton(
            right_zone, text="⚙", width=36, height=30,
            fg_color="transparent", border_width=1, border_color=_BORDER,
            text_color=_TEXT, hover_color=_CARD_HOVER, font=ctk.CTkFont(size=16),
            command=self._open_settings,
        )
        self._settings_btn.pack(side="left")

        # Compatibility no-ops: option menu and top Analyze were removed.
        self._project_menu = None
        self.top_analyze_btn = None

        self.progress = ctk.CTkProgressBar(
            topbar, height=4, progress_color=_ACCENT, fg_color=_BORDER, corner_radius=2,
        )
        self.progress.grid(row=1, column=0, columnspan=3, sticky="ew")
        self.progress.set(0)

        topbar.bind("<Configure>", self._on_topbar_configure, add="+")
        self._refresh_stepper()

    def _build_left_sections(self, parent=None) -> None:
        left = parent if parent is not None else ctk.CTkFrame(self, fg_color=_PANEL, corner_radius=0)
        if parent is None:
            left.grid(row=1, column=0, sticky="nsew")
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(0, weight=1)
        self._left_panel = left

        scroll = ctk.CTkScrollableFrame(
            left,
            fg_color="transparent",
            scrollbar_button_color=_BORDER,
            scrollbar_button_hover_color=_ACCENT,
        )
        scroll.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
        scroll.grid_columnconfigure(0, weight=1)
        self._scroll = scroll
        scroll._parent_canvas.bind("<Configure>", lambda e: self.after(30, self._recompute_scroll_fit), add="+")
        scroll.bind("<Configure>", lambda e: self.after(30, self._recompute_scroll_fit), add="+")

        mode_wrap = ctk.CTkFrame(scroll, fg_color="transparent")
        mode_wrap.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 0))
        mode_wrap.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            mode_wrap, text="PRODUCTION", font=ctk.CTkFont(size=11, weight="bold"),
            text_color=_ui_theme.TEXT_TERTIARY, anchor="w",
        ).grid(row=0, column=0, sticky="w")
        self._prod_mode_seg = ctk.CTkSegmentedButton(
            mode_wrap,
            values=[_PROD_AI_CLOUD, _PROD_LOCAL_ASSETS],
            
            
            
            font=ctk.CTkFont(size=12), height=32,
            command=self._on_production_mode,
        )
        self._prod_mode_seg.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        self._prod_mode_seg.set(_PROD_AI_CLOUD)

        self._script_mode_wrap = ctk.CTkFrame(mode_wrap, fg_color="transparent")
        self._script_mode_wrap.grid(row=2, column=0, sticky="ew", pady=(12, 0))
        self._script_mode_wrap.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            self._script_mode_wrap, text="SCRIPT SOURCE", font=ctk.CTkFont(size=11, weight="bold"),
            text_color=_ui_theme.TEXT_TERTIARY, anchor="w",
        ).grid(row=0, column=0, sticky="w")
        self._mode_seg = ctk.CTkSegmentedButton(
            self._script_mode_wrap,
            values=["Paste script", "Import CSV", "VO-Aware plan"],
            font=ctk.CTkFont(size=12), height=32,
        )
        self._mode_seg.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        self._mode_seg.set("Paste script")

        self._csv_block = ctk.CTkFrame(
            scroll, fg_color=_CARD, corner_radius=10, border_width=1, border_color=_BORDER,
        )
        self._csv_block.grid(row=1, column=0, sticky="ew", padx=16, pady=(8, 0))
        self._csv_block.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            self._csv_block, text="Visual plan CSV",
            font=ctk.CTkFont(size=14, weight="bold"), text_color=_TEXT, anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=12, pady=(10, 0))
        self._path_row(
            1, "", self.csv_var, self._browse_csv, parent=self._csv_block,
            placeholder_text="Choose a visual-plan CSV…",
        )
        self._csv_helper_label = ctk.CTkLabel(
            self._csv_block,
            text=(
                "One row per shot: scene_number, script_segment, asset_type, prompt. "
                "Copy the CSV prompt below, paste it into any AI, and load the CSV it writes."
            ),
            font=ctk.CTkFont(size=11), text_color=_MUTED, wraplength=220,
            justify="left", anchor="w",
        )
        self._csv_helper_label.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 4))
        self._bind_responsive_wrap(self._csv_helper_label, pad=24)
        self._build_csv_prompt_bar(self._csv_block, style="normal", status_var=None, row=3, padx=12, pady=(4, 12))
        self._build_enoch_template_bar(self._csv_block, row=4)
        ctk.CTkLabel(
            self._csv_block, text="Local video folder (optional)",
            font=ctk.CTkFont(size=11, weight="bold"), text_color=_TEXT, anchor="w",
        ).grid(row=5, column=0, sticky="w", padx=12, pady=(0, 0))
        self._path_row(
            6, "", self.local_assets_var, self._browse_csv_local_video_folder,
            parent=self._csv_block,
            placeholder_text="Folder with 001.mp4, 105.mp4, … for local_video rows",
        )
        local_folder_hint = ctk.CTkLabel(
            self._csv_block,
            text=(
                "Files match the CSV scene number (105.mp4 → scene 105), only for local_video / "
                "local_image rows. Clips you attached with Local clip are kept."
            ),
            font=ctk.CTkFont(size=11), text_color=_MUTED, wraplength=220,
            justify="left", anchor="w",
        )
        local_folder_hint.grid(row=7, column=0, sticky="ew", padx=12, pady=(2, 12))
        self._bind_responsive_wrap(local_folder_hint, pad=24)
        self._csv_block.grid_remove()

        self._ai_block = ctk.CTkFrame(
            scroll, fg_color=_CARD, corner_radius=10, border_width=1, border_color=_BORDER,
        )
        self._ai_block.grid(row=1, column=0, sticky="ew", padx=16, pady=(10, 0))
        self._ai_block.grid_columnconfigure(0, weight=1)
        self._gemini_status_var = ctk.StringVar(value="")
        self._gemini_status_label = ctk.CTkLabel(
            self._ai_block, textvariable=self._gemini_status_var, font=ctk.CTkFont(size=11),
            text_color=_MUTED, wraplength=200, justify="left", anchor="w",
        )
        self._gemini_status_label.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 0))
        self._bind_responsive_wrap(self._gemini_status_label, pad=24)

        script_host = ctk.CTkFrame(self._ai_block, fg_color="transparent")
        script_host.grid(row=1, column=0, sticky="ew", padx=12, pady=(6, 8))
        script_host.grid_columnconfigure(0, weight=1)
        self.script_box = ctk.CTkTextbox(
            script_host, height=220, 
            font=ctk.CTkFont(size=12), wrap="word",
        )
        self.script_box.grid(row=0, column=0, sticky="ew")
        # The placeholder sits ON the text box (place(in_=...)) but its master is script_host, so a
        # "transparent" label painted script_host's card colour: a white box on the grey text box in light
        # mode. It takes the text box's own fill instead (a light/dark pair, so it also follows a live
        # theme switch). Its muted text colour stays readable on that fill in both themes.
        self._script_watermark = ctk.CTkLabel(
            script_host,
            text="Paste your narration script here…",
            font=ctk.CTkFont(size=12),
            text_color=_MUTED,
            fg_color=self.script_box.cget("fg_color"),
            anchor="nw",
            justify="left",
        )
        self._script_watermark.place(in_=self.script_box, x=10, y=8)
        self.script_box.bind("<KeyRelease>", lambda _e: self._sync_script_watermark())
        self.script_box.bind("<ButtonRelease-1>", lambda _e: self._sync_script_watermark())
        self.script_box.bind("<FocusIn>", lambda _e: self._sync_script_watermark())
        self.script_box.bind("<FocusOut>", lambda _e: self._sync_script_watermark())
        self.script_box.bind("<FocusOut>", lambda _e: self._refresh_csv_prompt_script_boxes())
        # the script is the project's: saved as it is typed or pasted (it was only saved from a style panel's box, so a script pasted
        # here had to be pasted again every time the project was opened)
        self.script_box.bind("<KeyRelease>", lambda _e: self._save_main_script_soon(), add="+")
        self.script_box.bind("<FocusOut>", lambda _e: self._save_main_script_now(), add="+")
        self.script_box.bind("<<Paste>>", lambda _e: self._save_main_script_soon(), add="+")

        ai_btns = ctk.CTkFrame(self._ai_block, fg_color="transparent")
        ai_btns.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 12))
        ai_btns.grid_columnconfigure(0, weight=1)
        self.analyze_btn = _make_button(ai_btns, "Analyze Script", self._on_analyze_script, variant="primary", size="lg")
        self.analyze_btn.grid(row=0, column=0, sticky="ew")
        self._export_csv_btn = ctk.CTkButton(
            ai_btns, text="Export CSV", width=88, height=28, fg_color="transparent",
            border_width=0, text_color=_ACCENT_TEXT, hover_color=_CARD_HOVER,
            font=ctk.CTkFont(size=12, underline=True),
            command=self._export_ai_csv,
        )
        self._export_csv_btn.grid(row=1, column=0, sticky="w", pady=(6, 0))
        self._export_csv_btn.grid_remove()
        self._refresh_gemini_status()

        # Option 3: VO-Aware Visual Planner (isolated; does not alter Options 1/2)
        self._vo_block = ctk.CTkFrame(
            scroll, fg_color=_CARD, corner_radius=10, border_width=1, border_color=_BORDER,
        )
        self._vo_block.grid(row=1, column=0, sticky="ew", padx=16, pady=(10, 0))
        self._vo_block.grid_columnconfigure(0, weight=1)
        self._vo_status_var = ctk.StringVar(
            value="Paste script + upload voiceover, then Generate Claude Plan."
        )
        self._vo_status_label = ctk.CTkLabel(
            self._vo_block, textvariable=self._vo_status_var, font=ctk.CTkFont(size=11),
            text_color=_MUTED, wraplength=220, justify="left", anchor="w",
        )
        self._vo_status_label.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 0))
        self._bind_responsive_wrap(self._vo_status_label, pad=24)

        vo_script_host = ctk.CTkFrame(self._vo_block, fg_color="transparent")
        vo_script_host.grid(row=1, column=0, sticky="ew", padx=12, pady=(6, 4))
        vo_script_host.grid_columnconfigure(0, weight=1)
        self._vo_script_box = ctk.CTkTextbox(
            vo_script_host, height=120, 
            font=ctk.CTkFont(size=12), wrap="word",
        )
        self._vo_script_box.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(
            vo_script_host,
            text="Split into semantic beats by the Script Analyzer.",
            font=ctk.CTkFont(size=10),
            text_color=_MUTED,
            anchor="w",
        ).grid(row=1, column=0, sticky="w", pady=(4, 0))

        mix_frame = ctk.CTkFrame(self._vo_block, fg_color="transparent")
        mix_frame.grid(row=2, column=0, sticky="ew", padx=12, pady=(4, 0))
        mix_frame.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(
            mix_frame, text="Asset mix targets (quality always wins over the percentages)",
            font=ctk.CTkFont(size=11, weight="bold"), text_color=_TEXT, anchor="w",
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))
        self._vo_mix_vars = {
            "video_pct": ctk.StringVar(value="60"),
            "image_pct": ctk.StringVar(value="40"),
            "stock_video_pct": ctk.StringVar(value="35"),
            "flow_video_pct": ctk.StringVar(value="15"),
            "youtube_video_pct": ctk.StringVar(value="10"),
            "flow_image_pct": ctk.StringVar(value="15"),
            "stock_image_pct": ctk.StringVar(value="25"),
        }
        mix_labels = [
            ("Video %", "video_pct"),
            ("Image %", "image_pct"),
            ("Stock Video %", "stock_video_pct"),
            ("Flow Video %", "flow_video_pct"),
            ("YouTube Video %", "youtube_video_pct"),
            ("Flow Image %", "flow_image_pct"),
            ("Stock Image %", "stock_image_pct"),
        ]
        for i, (label, key) in enumerate(mix_labels):
            row = 1 + i // 2
            col = (i % 2) * 2
            ctk.CTkLabel(
                mix_frame, text=label, font=ctk.CTkFont(size=10), text_color=_MUTED, anchor="w",
            ).grid(row=row, column=col, sticky="w", padx=(0, 4), pady=2)
            ctk.CTkEntry(
                mix_frame, textvariable=self._vo_mix_vars[key], width=52, height=24,
            ).grid(row=row, column=col + 1, sticky="w", pady=2)

        # Voiceover upload (same audio_var as the shared Voiceover panel)
        vo_audio_host = ctk.CTkFrame(self._vo_block, fg_color="transparent")
        vo_audio_host.grid(row=3, column=0, sticky="ew", padx=12, pady=(8, 0))
        vo_audio_host.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            vo_audio_host, text="Voiceover",
            font=ctk.CTkFont(size=11, weight="bold"), text_color=_TEXT, anchor="w",
        ).grid(row=0, column=0, sticky="w")
        self._path_row(
            1, "", self.audio_var, self._on_upload_vo_for_plan, parent=vo_audio_host,
            placeholder_text="Upload narration audio (MP3, WAV, M4A)…",
        )

        vo_btns = ctk.CTkFrame(self._vo_block, fg_color="transparent")
        vo_btns.grid(row=4, column=0, sticky="ew", padx=12, pady=(8, 4))
        vo_btns.grid_columnconfigure(0, weight=2)
        vo_btns.grid_columnconfigure(1, weight=1)
        vo_btns.grid_columnconfigure(2, weight=1)
        self._vo_plan_btn = _make_button(vo_btns, "Generate Claude Plan", self._on_generate_claude_plan, variant="primary")
        self._vo_plan_btn.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self._vo_csv_btn = _make_button(vo_btns, "Upload Claude CSV", self._on_upload_claude_csv)
        self._vo_csv_btn.grid(row=0, column=1, sticky="ew", padx=(0, 4))
        self._vo_paste_csv_btn = _make_button(vo_btns, "Paste CSV Data", self._on_paste_claude_csv)
        self._vo_paste_csv_btn.grid(row=0, column=2, sticky="ew", padx=(4, 0))

        self._vo_result_title = ctk.CTkLabel(
            self._vo_block,
            text="Claude visual production plan",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=_TEXT,
            anchor="w",
        )
        self._vo_result_title.grid(row=5, column=0, sticky="w", padx=12, pady=(6, 0))

        self._vo_preview = ctk.CTkTextbox(
            self._vo_block, height=140, 
            font=ctk.CTkFont(size=11), wrap="word",
        )
        self._vo_preview.grid(row=6, column=0, sticky="ew", padx=12, pady=(4, 4))
        self._vo_preview.insert(
            "1.0",
            "Generate Claude Plan to build a compact handoff.\n"
            "Then copy/export it for Claude, and Upload or Paste Claude CSV when ready.",
        )
        self._vo_preview.configure(state="disabled")

        vo_export = ctk.CTkFrame(self._vo_block, fg_color="transparent")
        vo_export.grid(row=7, column=0, sticky="ew", padx=12, pady=(0, 12))
        self._vo_copy_btn = ctk.CTkButton(
            vo_export, text="Copy", width=72, height=26,
            fg_color="transparent", border_width=0, text_color=_ACCENT_TEXT, hover_color=_CARD_HOVER,
            font=ctk.CTkFont(size=11, underline=True),
            command=self._on_copy_vo_plan,
        )
        self._vo_copy_btn.pack(side="left")
        self._vo_export_btn = ctk.CTkButton(
            vo_export, text="Export JSON", width=90, height=26,
            fg_color="transparent", border_width=0, text_color=_ACCENT_TEXT, hover_color=_CARD_HOVER,
            font=ctk.CTkFont(size=11, underline=True),
            command=self._on_export_vo_plan,
        )
        self._vo_export_btn.pack(side="left", padx=(8, 0))
        self._vo_aware_plan = None
        self._vo_analysis = None
        self._vo_claude_plan_ready = False
        self._vo_block.grid_remove()

        # Local Assets production mode (isolated from AI / Cloud Script modes)
        self._local_assets_block = ctk.CTkFrame(
            scroll, fg_color=_CARD, corner_radius=10, border_width=1, border_color=_BORDER,
        )
        self._local_assets_block.grid(row=1, column=0, sticky="ew", padx=16, pady=(10, 0))
        self._local_assets_block.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            self._local_assets_block, text="Local assets",
            font=ctk.CTkFont(size=14, weight="bold"), text_color=_TEXT, anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=12, pady=(10, 0))
        ctk.CTkLabel(
            self._local_assets_block,
            text="Numbered folder assets only — no Flow, Stock, or YouTube.",
            font=ctk.CTkFont(size=11), text_color=_MUTED, anchor="w",
            wraplength=220, justify="left",
        ).grid(row=1, column=0, sticky="ew", padx=12, pady=(2, 0))

        ctk.CTkLabel(
            self._local_assets_block, text="CSV File",
            font=ctk.CTkFont(size=11, weight="bold"), text_color=_TEXT, anchor="w",
        ).grid(row=2, column=0, sticky="w", padx=12, pady=(8, 0))
        self._path_row(
            3, "", self.csv_var, self._browse_csv, parent=self._local_assets_block,
            placeholder_text="Choose a visual-plan CSV…",
        )

        ctk.CTkLabel(
            self._local_assets_block, text="Voiceover",
            font=ctk.CTkFont(size=11, weight="bold"), text_color=_TEXT, anchor="w",
        ).grid(row=4, column=0, sticky="w", padx=12, pady=(8, 0))
        self._path_row(
            5, "", self.audio_var, self._browse_audio, parent=self._local_assets_block,
            placeholder_text="Choose narration audio (MP3, WAV, M4A)…",
        )

        ctk.CTkLabel(
            self._local_assets_block, text="Local Assets Folder",
            font=ctk.CTkFont(size=11, weight="bold"), text_color=_TEXT, anchor="w",
        ).grid(row=6, column=0, sticky="w", padx=12, pady=(8, 0))
        self._path_row(
            7, "", self.local_assets_var, self._browse_local_assets_folder,
            parent=self._local_assets_block,
            placeholder_text="Folder with 001.mp4 or 1_clip.mp4, …",
        )

        ctk.CTkLabel(
            self._local_assets_block, text="Asset Check",
            font=ctk.CTkFont(size=11, weight="bold"), text_color=_TEXT, anchor="w",
        ).grid(row=8, column=0, sticky="w", padx=12, pady=(8, 0))
        self._local_check_label = ctk.CTkLabel(
            self._local_assets_block, textvariable=self._local_check_var,
            font=ctk.CTkFont(size=11), text_color=_MUTED, wraplength=220,
            justify="left", anchor="w",
        )
        self._local_check_label.grid(row=9, column=0, sticky="ew", padx=12, pady=(2, 12))
        self._bind_responsive_wrap(self._local_check_label, pad=24)
        self._local_assets_block.grid_remove()

        voice_panel = ctk.CTkFrame(
            scroll, fg_color=_CARD, corner_radius=10, border_width=1, border_color=_BORDER,
        )
        voice_panel.grid(row=2, column=0, sticky="ew", padx=16, pady=(10, 0))
        voice_panel.grid_columnconfigure(0, weight=1)
        self._voice_panel = voice_panel
        ctk.CTkLabel(
            voice_panel, text="Voiceover",
            font=ctk.CTkFont(size=14, weight="bold"), text_color=_TEXT, anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=12, pady=(10, 0))
        self._path_row(
            1, "", self.audio_var, self._browse_audio, parent=voice_panel,
            placeholder_text="Choose narration audio (MP3, WAV, M4A)…",
        )

        voice_play_row = ctk.CTkFrame(voice_panel, fg_color="transparent")
        voice_play_row.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 4))
        voice_play_row.grid_columnconfigure(0, weight=1)
        self._play_voice_btn = ctk.CTkButton(
            voice_play_row,
            text="▶  Play",
            height=_ui_theme.CONTROL_H,
            fg_color="transparent",
            border_width=1,
            border_color=_BORDER,
            text_color=_ACCENT_TEXT,
            hover_color=_BORDER,
            font=ctk.CTkFont(size=12),
            command=self._toggle_voice_playback,
            state="disabled",
        )
        self._play_voice_btn.grid(row=0, column=0, sticky="w")
        self._stop_voice_btn = None
        self._voice_play_proc: subprocess.Popen | None = None
        self._voice_play_t0: float | None = None
        self._voice_play_duration = 0.0
        self._voice_play_paused = False
        self._voice_play_paused_at = 0.0
        self._voice_play_path: Path | None = None

        self.voice_play_progress = ctk.CTkProgressBar(
            voice_panel,
            height=8,
            progress_color=_ACCENT,
            fg_color=_BORDER,
            corner_radius=4,
        )
        self.voice_play_progress.grid(row=3, column=0, sticky="ew", padx=12, pady=(0, 2))
        self.voice_play_progress.set(0)
        self.voice_play_progress.grid_remove()
        self.voice_play_progress_label = ctk.CTkLabel(
            voice_panel,
            textvariable=self.voice_play_progress_var,
            font=ctk.CTkFont(size=11),
            text_color=_MUTED,
            anchor="w",
        )
        self.voice_play_progress_label.grid(row=4, column=0, sticky="ew", padx=12, pady=(0, 4))
        self.voice_play_progress_label.grid_remove()
        self._voiceover_active_label = ctk.CTkLabel(
            voice_panel,
            textvariable=self.voiceover_active_var,
            font=ctk.CTkFont(size=11),
            text_color=_MUTED,
            wraplength=200,
            justify="left",
            anchor="w",
        )
        self._voiceover_active_label.grid(row=5, column=0, sticky="ew", padx=12, pady=(0, 10))
        self._bind_responsive_wrap(self._voiceover_active_label, pad=24)
        self._refresh_voice_playback_buttons()

        self._optional_toggle = ctk.CTkButton(
            scroll, text="Optional +", height=_ui_theme.CONTROL_H_SM, width=100, anchor="w",
            fg_color="transparent", hover_color=_CARD_HOVER,
            text_color=_MUTED, font=ctk.CTkFont(size=12),
            command=self._toggle_optional_section,
        )
        self._optional_toggle.grid(row=3, column=0, sticky="w", padx=16, pady=(8, 0))
        self._optional_block = ctk.CTkFrame(scroll, fg_color="transparent")
        self._optional_block.grid(row=4, column=0, sticky="ew", padx=16)
        self._optional_block.grid_columnconfigure(0, weight=1)
        self._path_row(
            0, "Background music", self.bg_var, self._browse_bg,
            clearable=True, parent=self._optional_block,
            placeholder_text="Optional background track…",
        )
        self._optional_block.grid_remove()



        # The next-step hint and the primary action live in the top bar; this
        # frame only hosts the (normally hidden) Cancel button.
        bottom = ctk.CTkFrame(left, fg_color="transparent", corner_radius=0, height=1)
        bottom.grid(row=1, column=0, sticky="ew")
        bottom.grid_columnconfigure(0, weight=1)

        cta_row = ctk.CTkFrame(bottom, fg_color="transparent", height=1)
        cta_row.grid(row=2, column=0, sticky="ew", padx=16)
        cta_row.grid_columnconfigure(0, weight=1)
        self._cta_row = cta_row
        # Reuse shell CTA if already created; otherwise create legacy button.
        if getattr(self, "generate_btn", None) is None:
            self.generate_btn = ctk.CTkButton(
                cta_row,
                text="Choose project",
                height=40,
                fg_color=_ACCENT,
                hover_color=_ACCENT_HOV,
                text_color=_ACCENT_DARK,
                font=ctk.CTkFont(size=14, weight="bold"),
                corner_radius=6,
                command=self._on_primary_cta,
            )
            self.generate_btn.grid(row=0, column=0, sticky="ew")
        self._mode_seg.configure(command=self._on_script_mode)

        self.cancel_btn = ctk.CTkButton(
            cta_row,
            text="Cancel",
            width=90,
            height=32,
            fg_color="transparent",
            border_width=1,
            border_color=_DANGER,
            text_color=_DANGER,
            hover_color=_DANGER_BG,
            font=ctk.CTkFont(size=12, weight="bold"),
            corner_radius=6,
            command=self._on_cancel,
        )
        # Cancel shown only while running via existing helpers; keep packed off by default.

    def _build_overscaled_section(self, parent, *, row: int) -> None:
        """Overscaled: an ADDITIVE mode toggle + its own CSV picker only.

        No second Generate button and no second Visual Plan here by design
        — importing a CSV sets self.generation_mode = "overscaled", feeds
        the EXISTING Visual Plan scene table (self._scene_rows /
        self._render_scene_rows(), see _browse_overscaled_csv), and the
        SAME shared self.generate_btn (routed through the existing
        _on_primary_cta -> _on_generate dispatch, see _sync_primary_cta's
        mode-aware branch) drives generation from here on. The existing
        voiceover control (self.audio_var / self._current_voiceover_path /
        the "Import voiceover" button elsewhere on this page) is reused
        as-is; Overscaled never gets a second voiceover importer.
        """
        self._overscaled_csv_var = ctk.StringVar()
        self._overscaled_status_var = ctk.StringVar(value="")
        self._overscaled_enabled_var = ctk.BooleanVar(value=False)
        self._overscaled_running = False
        # Set by the Stop button during an Overscaled/Exp Solar run; checked by
        # the worker at every stage boundary (see generate_overscaled_video).
        self._overscaled_cancel = threading.Event()
        self._overscaled_run_manager = None  # the AssetManager of the CURRENT run only
        self._overscaled_scene_graph = None  # last compiled plan; feeds self._scene_rows
        # Which composition_styles/*.json id compiling/rendering uses — the
        # ONLY thing that differs between "Overscaled" and "Exp Solar" today.
        # Both are the exact same generation_mode == "overscaled" workflow
        # (same CSV schema/parser, same Visual Plan, same asset pipeline,
        # same renderer); Exp Solar is Overscaled with a different style
        # preset id, per the Reference Editing Style plan.
        self._overscaled_style_preset_id = "overscaled"
        self._overscaled_style_labels = {"overscaled": "Overscaled", "exp_solar": "Exp Solar"}
        # Experimental, off by default: when set, the CSV only needs
        # scene_number/script_segment and scene_graph.generator's Local
        # Visual Planner infers node/role/relationship/group structure from
        # narration language instead of reading beat/node_id/relationship_to/
        # chapter columns. Same SceneGraph contract either way — nothing
        # downstream (media resolution, layout, composition, renderer)
        # changes based on this flag; see _load_overscaled_csv and
        # _run_overscaled_generation for the two call sites it affects.
        self._overscaled_use_local_planner_var = ctk.BooleanVar(value=False)

        block = ctk.CTkFrame(parent, fg_color=_CARD, corner_radius=10, border_width=1, border_color=_BORDER)
        block.grid(row=row, column=0, sticky="ew", pady=(0, 12))
        block.grid_columnconfigure(0, weight=1)
        self._overscaled_block = block

        self._overscaled_title_var = ctk.StringVar(value="Overscaled")
        ctk.CTkLabel(
            block, textvariable=self._overscaled_title_var,
            font=ctk.CTkFont(size=14, weight="bold"), text_color=_TEXT, anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=16, pady=(14, 0))

        self._overscaled_style_segmented = ctk.CTkSegmentedButton(
            block, values=["Overscaled", "Exp Solar"],
            command=self._on_overscaled_style_change,
            font=ctk.CTkFont(size=12),
        )
        self._overscaled_style_segmented.set("Overscaled")
        self._overscaled_style_segmented.grid(row=1, column=0, sticky="w", padx=16, pady=(8, 0))

        self._overscaled_toggle_label_var = ctk.StringVar(value="Use Overscaled for this generation")
        self._overscaled_switch = ctk.CTkSwitch(
            block, textvariable=self._overscaled_toggle_label_var,
            variable=self._overscaled_enabled_var, onvalue=True, offvalue=False,
            font=ctk.CTkFont(size=12),
            command=self._on_overscaled_toggle,
        )
        self._overscaled_switch.grid(row=2, column=0, sticky="w", padx=16, pady=(12, 0))
        ctk.CTkFrame(block, fg_color="transparent", height=1).grid(row=4, column=0, pady=(0, 6))

        controls = ctk.CTkFrame(block, fg_color="transparent")
        controls.grid(row=3, column=0, sticky="ew", padx=16, pady=(8, 10))
        controls.grid_columnconfigure(0, weight=1)
        self._overscaled_controls = controls

        # Label kept generic ("CSV", not "Overscaled CSV"/"Exp Solar CSV"):
        # _path_row's own `label` is a plain static string, not a live
        # variable — which style is active is already communicated by the
        # switch text above (self._overscaled_toggle_label_var) and the
        # status/hint line below, both of which DO update live.
        self._path_row(
            0, "CSV", self._overscaled_csv_var, self._browse_active_style_csv,
            parent=controls, placeholder_text="Choose a CSV (scene_number, script_segment, node_id, ...)",
        )

        # Experimental (off by default): swaps compile_overscaled_csv /
        # compile_exp_solar_csv for scene_graph.generator's Local Visual
        # Planner at both the preview step (_load_overscaled_csv) and the
        # real generation step (_run_overscaled_generation) — see
        # self._overscaled_use_local_planner_var's own comment above for
        # the full contract. Re-compiles the already-loaded CSV immediately
        # on toggle so the Visual Plan preview always reflects the current
        # choice, same as flipping the style segmented button above.
        ctk.CTkSwitch(
            controls, text="Local Visual Planner (experimental) — the CSV only needs scene_number and script_segment",
            variable=self._overscaled_use_local_planner_var, onvalue=True, offvalue=False,
            font=ctk.CTkFont(size=11),
            command=self._on_overscaled_local_planner_toggle,
        ).grid(row=1, column=0, sticky="w", pady=(8, 0))

        self._overscaled_hint_label = ctk.CTkLabel(
            controls,
            text="Uses the voiceover chosen on the Script page. After importing, review the scenes on "
                 "Visuals, then use the main action button in the top bar.",
            font=ctk.CTkFont(size=11), text_color=_MUTED, anchor="w", wraplength=420, justify="left",
        )
        self._overscaled_hint_label.grid(row=2, column=0, sticky="w", pady=(4, 0))

        self._overscaled_status_label = ctk.CTkLabel(
            controls, textvariable=self._overscaled_status_var,
            font=ctk.CTkFont(size=11), text_color=_MUTED, anchor="w", wraplength=420, justify="left",
        )
        self._overscaled_status_label.grid(row=3, column=0, sticky="ew", pady=(6, 0))
        # Copies the Overscaled or the Exp Solar prompt, whichever look is chosen above.
        self._build_csv_prompt_bar(controls, style="overscaled", status_var=self._overscaled_status_var, row=4)

        controls.grid_remove()

    def _save_overscaled_settings(self) -> None:
        if self._workspace is None:
            return
        try:
            self._workspace.set_overscaled_settings(
                style_preset_id=self._overscaled_style_preset_id,
                use_local_planner=bool(self._overscaled_use_local_planner_var.get()),
            )
        except OSError as exc:
            self._append_log(f"[OVERSCALED] Could not save the style/planner choice: {exc}\n")

    def _restore_overscaled_settings(self, csv_path: Path) -> None:
        """Apply the project's saved style/planner choice before its plan is
        reloaded. A project that never saved one (made before this existed)
        gets the planner ON when its CSV is plain narration — no
        node_id/beat/chapter structure columns — because the CSV compilers can
        only build a bare plan (no titles, captions, or groups) from that."""
        saved = self._workspace.overscaled_settings() if self._workspace is not None else {}
        style = saved.get("style_preset_id")
        if style in ("overscaled", "exp_solar"):
            self._overscaled_style_preset_id = style
            try:
                self._overscaled_style_segmented.set("Exp Solar" if style == "exp_solar" else "Overscaled")
                self._on_overscaled_style_label_sync()
            except Exception:
                pass
        planner = saved.get("use_local_planner")
        if planner is None:
            planner = _csv_is_plain_narration(csv_path)
        self._overscaled_use_local_planner_var.set(bool(planner))

    def _on_overscaled_style_label_sync(self) -> None:
        label = self._overscaled_style_labels[self._overscaled_style_preset_id]
        self._overscaled_toggle_label_var.set(f"Use {label} for this generation")

    def _refuse_plan_change_while_running(self) -> bool:
        """True (after telling the user) when an Overscaled/Exp Solar render
        is in flight: that run already compiled its CSV under a captured
        style/planner setting, so swapping the Visual Plan, style, or CSV
        now would make the table describe something other than what is
        being rendered — and live per-scene status events would land on
        rows from a different plan."""
        if not self._overscaled_running:
            return False
        messagebox.showinfo(
            "Generation running",
            "Wait for the current generation to finish before changing the plan, style, or CSV.",
        )
        return True

    def _on_overscaled_style_change(self, choice: str) -> None:
        """Segmented-button command: switches which style_preset_id the
        SAME Overscaled workflow (CSV parser, Visual Plan, asset pipeline,
        renderer) compiles/renders with. Does not change generation_mode,
        the CSV schema, or which functions run — only the preset id."""
        if self._refuse_plan_change_while_running():
            self._overscaled_style_segmented.set(
                "Exp Solar" if self._overscaled_style_preset_id == "exp_solar" else "Overscaled"
            )
            return
        self._overscaled_style_preset_id = "exp_solar" if choice == "Exp Solar" else "overscaled"
        self._save_overscaled_settings()
        label = self._overscaled_style_labels[self._overscaled_style_preset_id]
        self._overscaled_toggle_label_var.set(f"Use {label} for this generation")
        # Re-compile the already-loaded CSV (if any) under the newly chosen
        # style so the Visual Plan / render both reflect the current choice.
        csv_path = self._overscaled_csv_var.get().strip()
        if csv_path and Path(csv_path).is_file():
            self._load_overscaled_csv(csv_path)

    def _on_overscaled_local_planner_toggle(self) -> None:
        """Switch command for self._overscaled_use_local_planner_var — same
        re-compile-on-change pattern as _on_overscaled_style_change, so
        flipping this switch immediately shows the Local Visual Planner's
        own inferred structure in the Visual Plan table rather than only
        taking effect at the next full generation."""
        if self._refuse_plan_change_while_running():
            self._overscaled_use_local_planner_var.set(not self._overscaled_use_local_planner_var.get())
            return
        self._save_overscaled_settings()
        csv_path = self._overscaled_csv_var.get().strip()
        if csv_path and Path(csv_path).is_file():
            self._load_overscaled_csv(csv_path)

    def _on_overscaled_toggle(self) -> None:
        if self._overscaled_enabled_var.get():
            self._overscaled_controls.grid()
            self.generation_mode = "overscaled"
            self._pakmap_deactivate()
        else:
            self._overscaled_controls.grid_remove()
            self.generation_mode = "normal"
        self._sync_primary_cta()

    def _browse_overscaled_csv(self) -> None:
        """Overscaled's own CSV picker — unchanged file dialog, unchanged
        compile_overscaled_csv parser (see _load_overscaled_csv)."""
        if self._refuse_plan_change_while_running():
            return
        path = filedialog.askopenfilename(
            title="Select Overscaled CSV",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
            initialdir=str(_browse_start_dir()),
        )
        if not path:
            return
        self._overscaled_csv_var.set(path)
        if self._load_overscaled_csv(path):
            try:
                from learning.events import note_import as _lrn
                _lrn(self, "overscaled", path=path)
            except Exception:
                pass
            self._goto_workflow_view("visual_plan")
        else:
            try:
                from learning.events import note_import_failed as _lrn
                _lrn(self, "overscaled", path=path)
            except Exception:
                pass

    def _browse_exp_solar_csv(self) -> None:
        """Exp Solar's own CSV picker — same file-dialog pattern as
        Overscaled's, but a dedicated action per the Exp Solar CSV contract
        (see scene_graph/exp_solar_csv.py); routed to the Exp Solar parser
        by _load_overscaled_csv, never the raw Overscaled one."""
        if self._refuse_plan_change_while_running():
            return
        path = filedialog.askopenfilename(
            title="Select Exp Solar CSV",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
            initialdir=str(_browse_start_dir()),
        )
        if not path:
            return
        self._overscaled_csv_var.set(path)
        if self._load_overscaled_csv(path):
            try:
                from learning.events import note_import as _lrn
                _lrn(self, "overscaled", path=path)
            except Exception:
                pass
            self._goto_workflow_view("visual_plan")
        else:
            try:
                from learning.events import note_import_failed as _lrn
                _lrn(self, "overscaled", path=path)
            except Exception:
                pass

    def _browse_active_style_csv(self) -> None:
        """The single Visual Plan CSV path-row's browse command — routes to
        whichever dedicated picker matches the currently selected style."""
        if self._overscaled_style_preset_id == "exp_solar":
            self._browse_exp_solar_csv()
        else:
            self._browse_overscaled_csv()

    def _clear_overscaled_plan(self) -> None:
        """A failed (re)load must not leave the PREVIOUS plan on screen: the
        CSV path var already points at the new file (both pickers set it
        before loading) and a style switch has already changed
        _overscaled_style_preset_id, so Generate would compile something
        other than what the Visual Plan still showed. Clearing the plan
        makes the primary CTA fall back to "Import CSV" instead."""
        self._overscaled_scene_graph = None
        self._scene_rows = []
        self._render_scene_rows()
        self._sync_primary_cta()

    def _load_overscaled_csv(self, path: str) -> bool:
        """Compile ``path`` and populate the Visual Plan table from it —
        the shared body behind both pickers above (a freshly picked file)
        and _bind_workspace_paths (restoring a project's own saved CSV on
        reopen). Compile-only (no media resolution, no rendering, no
        FFmpeg) so the operator can review the plan BEFORE committing to a
        full generation — same principle as the normal CSV import, which
        only ever populates the scene table at this point too. Which
        parser runs depends on self._overscaled_style_preset_id: Exp Solar
        CSVs go through scene_graph.exp_solar_csv's dedicated adapter (its
        own schema/vocabulary), which itself compiles into a SceneGraph via
        the SAME compile_overscaled_csv Overscaled uses — no second
        SceneGraph, no second renderer. Returns True on success."""
        import csv as _csv

        from providers.base import SceneRow

        try:
            with open(path, newline="", encoding="utf-8-sig") as f:
                rows = list(_csv.DictReader(f))
        except OSError as exc:
            messagebox.showerror("Cannot read CSV", f"The CSV could not be read:\n{exc}" + "\n\nNothing in the project was changed. Check that the file still exists, is not open in another app and is saved as CSV (UTF-8), then load it again.")
            self._clear_overscaled_plan()
            return False

        from scene_graph.overscaled_csv import duplicate_scene_numbers

        dupes = duplicate_scene_numbers(rows)
        if dupes:
            messagebox.showerror(
                "Invalid CSV",
                "Each row needs its own scene_number. Repeated: " + ", ".join(dupes[:10]),
            )
            self._clear_overscaled_plan()
            return False

        if self._overscaled_use_local_planner_var.get():
            # Experimental path: bypasses BOTH CSV vocabularies entirely —
            # only scene_number/script_segment (asset_type/prompt optional)
            # feed the Local Visual Planner, which infers everything else
            # from narration language. Same SceneGraph contract as either
            # branch below, so nothing after this if/else needs to change.
            from scene_graph.generator import generate_scene_graph_local_planner, scene_rows_from_csv_rows

            result = generate_scene_graph_local_planner(
                # title="" exactly like Generate does (its app_integration entry
                # point's default) — the planner turns `title` into the visible
                # opening TitleCue, so the file's stem here made the plan's
                # opening title differ from the rendered one.
                Path(path).stem, scene_rows_from_csv_rows(rows), title="",
                style_preset=self._overscaled_style_preset_id,
            )
            if not result.ok:
                messagebox.showerror("Local Visual Planner failed", "\n".join(result.errors) or "Unknown error")
                self._clear_overscaled_plan()
                return False
        elif self._overscaled_style_preset_id == "exp_solar":
            from scene_graph.exp_solar_csv import compile_exp_solar_csv

            result = compile_exp_solar_csv(rows, segment_id=Path(path).stem, title=Path(path).stem)
            if not result.ok:
                messagebox.showerror("Invalid Exp Solar CSV", "\n".join(result.errors) or "Unknown error")
                self._clear_overscaled_plan()
                return False
            if result.warnings:
                self._append_log("[Exp Solar] " + "\n[Exp Solar] ".join(result.warnings) + "\n")
        else:
            from scene_graph.overscaled_csv import compile_overscaled_csv

            result = compile_overscaled_csv(
                rows, segment_id=Path(path).stem, title=Path(path).stem,
                style_preset=self._overscaled_style_preset_id,
            )
            if not result.ok:
                messagebox.showerror("Invalid Overscaled CSV", "\n".join(result.errors) or "Unknown error")
                self._clear_overscaled_plan()
                return False

        self._overscaled_scene_graph = result.scene_graph
        self.generation_mode = "overscaled"
        self._pakmap_deactivate()
        self._overscaled_enabled_var.set(True)
        self._overscaled_controls.grid()

        # Feed the EXISTING Visual Plan table (same self._scene_rows /
        # self._render_scene_rows() the normal CSV path uses) — reusing
        # SceneRow.from_csv_row verbatim, since the Overscaled CSV shares
        # the exact scene_number/script_segment/asset_type/prompt column
        # names (extra Overscaled-only columns are simply ignored by it).
        # A role prefix is added to script_segment for rows that define a
        # node — display-only enrichment; the SceneGraph itself is untouched.
        #
        # This is also where the compiled graph's OWN asset_type/prompt
        # decision gets surfaced, so the operator sees exactly what
        # scene_source_badge()/SceneAssetRouter.classify() (the EXISTING,
        # pure/no-network row->AssetSource classifier already used for
        # every row's badge — see app.py's scene_source_badge) will show
        # BEFORE Generate is ever clicked: with the Local Visual Planner on,
        # the raw CSV's own asset_type/prompt columns are typically blank
        # (that's the point — the planner infers a prompt from narration
        # instead), so without this the badge would show "Unassigned" for
        # every row even though the compiled SceneGraph already has a real
        # asset_reference. Only fills in what the raw CSV row left blank —
        # never overrides an author-specified asset_type/prompt/stock value,
        # so the existing CSV-compiler path's display is unaffected.
        # A scene_number with NO node in the compiled graph (an Exp Solar-
        # style group continuation row, or a Local Planner continuation —
        # see scene_graph.generator's PART 3) is labeled "[continues
        # previous]" instead, so it reads the same way in both paths.
        #
        # The Local Visual Planner is different: it REFINES a generic
        # "image"/"video"/blank row into a specific source + prompt, so its
        # compiled node — not the raw CSV cell — is what Generate will
        # actually resolve (media_resolution reads node.asset_source/
        # asset_reference). Showing the raw cell there made the badge
        # disagree with Generate. In that mode the node is authoritative;
        # normalized through SceneRow.from_csv_row exactly like
        # media_resolution's own rows are, so aliases/stock-query placement
        # match what the resolver sees. The FIRST node for a scene_number
        # represents the row (a compound-split row has several; the first
        # keeps the real scene_number in media_resolution too).
        node_by_scene_number: dict = {}
        for n in result.scene_graph.nodes:
            sn = str(n.metadata.get("scene_number") or "").strip()
            if sn:
                node_by_scene_number.setdefault(sn, n)
        planner_is_authoritative = bool(self._overscaled_use_local_planner_var.get())
        display_rows = [SceneRow.from_csv_row(r) for r in rows]
        for scene_row in display_rows:
            node = node_by_scene_number.get(scene_row.scene_number)
            if node is None:
                if scene_row.script_segment:
                    scene_row.script_segment = f"[continues previous] {scene_row.script_segment}"
                # Its narration plays over the previous scene's shot (the
                # compiled graph has no node, so Generate fetches nothing for
                # it): it needs no asset and must never hold up Render.
                scene_row.continues_previous = True
                if planner_is_authoritative:
                    # No node -> Generate requests no media for this row.
                    scene_row.asset_type = scene_row.prompt = scene_row.stock = ""
                continue
            if node.semantic_role:
                scene_row.script_segment = f"[{node.semantic_role}] {scene_row.script_segment}"
            if planner_is_authoritative or not (scene_row.asset_type or scene_row.prompt or scene_row.stock):
                resolved = SceneRow.from_csv_row({
                    "scene_number": scene_row.scene_number,
                    "asset_type": str(node.asset_source or ""),
                    "prompt": str(node.asset_reference or ""),
                })
                scene_row.asset_type = resolved.asset_type
                scene_row.prompt = resolved.prompt
                scene_row.stock = resolved.stock
                scene_row.search_queries = resolved.search_queries
        self._scene_rows = display_rows
        self._hydrate_overscaled_assets_from_manifest()
        self._render_scene_rows()
        self._sync_primary_cta()
        return True

    def _hydrate_overscaled_assets_from_manifest(self, images_dir: "Path | None" = None) -> None:
        """Restore Success/Needs-action into self._asset_results for
        Overscaled/Exp Solar rows from the SAME AssetManifest class and the
        SAME on-disk manifest.json format the normal CSV workflow's own
        _hydrate_assets_from_manifest() already reads — just pointed at
        this project's overscaled_images_dir instead of Images/.

        Without this, generate_overscaled_video()'s own AssetManager
        already skips re-resolving a scene whose manifest record is
        status=="complete" with a real file on disk (see AssetManager.
        _cache_hit/resolve_all — completely unmodified here), but nothing
        ever told the Visual Plan UI about that on project reopen, so every
        row showed QUEUED regardless of how much of the project was
        actually already done. This only restores UI state; it changes
        nothing about which scenes generation actually resolves."""
        if not self._scene_rows:
            return
        # Results from a PREVIOUS plan (an earlier CSV, style, or source
        # choice for the same scene numbers) must not survive a reload —
        # the manifest below is the persisted truth and is re-read fresh.
        for scene in self._scene_rows:
            key = _scene_key(scene.scene_number)
            if key not in self._busy_scenes:
                self._asset_results.pop(key, None)
        if self._workspace is None:
            return
        images_dir = images_dir or self._workspace.overscaled_images_dir  # pakMap passes its own folder; Overscaled/Exp Solar do not
        manifest_path = images_dir / ".asset_manifest.json"
        if not manifest_path.is_file():
            return
        from asset_manager import AssetManifest

        manifest = AssetManifest(images_dir)
        for scene in self._scene_rows:
            key = _scene_key(scene.scene_number)
            if key in self._busy_scenes:
                continue
            rec = manifest.get(scene.scene_number) or {}
            # Same rule AssetManager._cache_hit applies at Generate: a record
            # produced for a different prompt/query is NOT this row's asset
            # (it will be re-resolved), so showing it as READY/failed here
            # would disagree with what Generate actually does.
            if not (scene.prompt or scene.stock) or not _manifest_record_matches_row(rec, scene):
                continue
            raw_path = rec.get("local_path")
            path = Path(raw_path) if raw_path else None
            if rec.get("status") == "complete" and path is not None and path.is_file():
                media = MediaType.VIDEO if vg.is_video_file(path) else MediaType.IMAGE
                try:
                    source = AssetSource(str(rec.get("source") or "local"))
                except ValueError:
                    source = AssetSource.LOCAL
                self._asset_results[key] = AssetResult(
                    scene_number=scene.scene_number,
                    path=path,
                    media_type=media,
                    source=source,
                    status=SceneStatus.READY,
                    metadata=rec,
                )
            elif rec.get("status") == "failed":
                self._asset_results[key] = AssetResult(
                    scene_number=scene.scene_number,
                    path=path if path is not None and path.is_file() else None,
                    media_type=None,
                    source=AssetSource.LOCAL,
                    status=SceneStatus.NEEDS_ACTION,
                    error=str(rec.get("error") or "Previous attempt failed"),
                )
                # A reopened failed / cancelled scene keeps the source it was fetched from (a YouTube row read "Local — Cancelled").
                self._asset_results[key].source = _hydrated_failed_source(rec, scene)

    def _sync_primary_cta_overscaled(self) -> None:
        """Overscaled's own, independent branch of the SAME primary-CTA
        state machine _sync_primary_cta already runs for the normal
        workflow — normal mode's logic below is completely unaffected."""
        if self._overscaled_running:
            if self._overscaled_cancel.is_set():
                self._cta_action = "generate"
                self.stage_var.set("STOPPING")
                self.hint_var.set("Stopping — finishing the current step…")
                self._set_generate_btn(state="disabled", text="Stopping…")
                return
            # Was a permanently disabled "Generating…": a 40-minute render
            # could not be stopped at all.
            self._cta_action = "overscaled_cancel"
            self.stage_var.set("GENERATING")
            self.hint_var.set(
                "Generating — plan, style, and source changes are locked until it finishes. "
                "Click Stop to cancel."
            )
            self._set_generate_btn(state="normal", text="Stop")
            return
        if self._workspace is None:
            self._cta_action = "picker"
            self.stage_var.set("SETUP")
            self.hint_var.set("Choose a project to get started.")
            self._set_generate_btn(state="normal", text="Choose project")
            return
        csv_path = self._overscaled_csv_var.get().strip()
        has_csv = bool(csv_path) and Path(csv_path).is_file() and self._overscaled_scene_graph is not None
        if not has_csv:
            self._cta_action = "overscaled_import_csv"
            self.stage_var.set("PLAN")
            self.hint_var.set("Import an Overscaled CSV to load the plan.")
            self._set_generate_btn(state="normal", text="Import Overscaled CSV")
            return
        if self._current_voiceover_path() is None:
            self._cta_action = "import_audio"
            self.stage_var.set("PLAN")
            self.hint_var.set("Select or import a voiceover to continue.")
            self._set_generate_btn(state="normal", text="Import Voiceover")
            return
        self._cta_action = "generate"
        if self._scenes_all_ready(None):
            self.stage_var.set("RENDER")
            self.hint_var.set("Every scene is ready — click Render to draw the Overscaled video.")
            self._set_generate_btn(state="normal", text="Render")
            return
        self.stage_var.set("GENERATE")
        self.hint_var.set("Click Generate scenes: the pictures and clips are fetched first, then you click Render.")
        self._set_generate_btn(state="normal", text="Generate scenes")

    def _on_overscaled_cancel(self) -> None:
        """Stop an Overscaled/Exp Solar run: the worker sees the event at its
        next stage boundary (media resolution, each render segment, export);
        in-flight asset work and the running ffmpeg are stopped now. Whisper
        transcription, if running, finishes its current file first."""
        if not self._overscaled_running or self._overscaled_cancel.is_set():
            return
        self._overscaled_cancel.set()
        self._append_log("[OVERSCALED] Stop requested — cancelling the current step…\n")
        # Only THIS run's manager: self._asset_manager may still be an earlier
        # run's (Stop pressed during Whisper, before this run built its own),
        # and a run-level cancel flag left set there silently skipped B-roll
        # complements on later per-scene Retry/Alternative actions.
        run_manager = self._overscaled_run_manager
        if run_manager is not None:
            try:
                run_manager.request_cancel()
            except Exception as exc:
                self._append_log(f"[OVERSCALED] Could not signal the asset batch to stop: {exc}\n")
        try:
            from hardware.process_registry import get_registry

            get_registry().terminate_owned(owner="overscaled_render")
        except Exception as exc:
            self._append_log(f"[OVERSCALED] Could not stop the running encoder: {exc}\n")
        self._sync_primary_cta()

    def _overscaled_render_gate(self) -> "tuple[list[str], list[str]]":
        """(weak, blocked) scene keys of the Visual Plan: blocked = no readable file (a technical error),
        weak = a VQA WEAK/FAIL/MANUAL_REVIEW scene or an unconfirmed row whose file is on disk (the user decides)."""
        manifest = None
        if self._workspace is not None:
            try:
                from asset_manager import AssetManifest
                images_dir = self._workspace.overscaled_images_dir
                if (images_dir / ".asset_manifest.json").is_file():
                    manifest = AssetManifest(images_dir)
            except Exception:
                manifest = None

        def file_for(scene):
            rec = (manifest.get(scene.scene_number) or {}) if manifest is not None else {}
            return rec.get("local_path") if rec.get("status") == "complete" else None

        statuses = {_scene_key(r.scene_number): self._row_status_from_result(r) for r in self._scene_rows}
        return _qa_render_gate(self._scene_rows, statuses, self._asset_results, file_for)

    def _confirm_weak_render(self, n_weak: int) -> bool:
        """The one YES/NO question before Render when scenes are weak. NO keeps every file and returns to the Visual Plan."""
        if messagebox.askyesno("Weak scenes", _weak_scenes_message(n_weak)):
            self._append_log(f"[OVERSCALED] {n_weak} weak scene(s) accepted: rendering with the existing files.\n")
            return True
        self._overscaled_status_var.set(f"Render cancelled. {n_weak} weak scene(s) kept as they are: review them in the Visual Plan.")
        self._append_log(f"[OVERSCALED] Render cancelled by you. {n_weak} weak scene(s) kept; nothing was deleted or fetched again.\n")
        self._goto_workflow_view("visual_plan")
        return False

    def _run_overscaled_generation(self, weak_confirmed: bool = False) -> None:
        """The Overscaled branch of the SHARED _on_generate() entry point —
        reached only via the existing Generate button/(_on_primary_cta ->
        _on_generate) dispatch when self.generation_mode == "overscaled".
        Never a second button; never a second workflow."""
        if self._overscaled_running:
            return
        csv_path = self._overscaled_csv_var.get().strip()
        if not csv_path or not Path(csv_path).is_file():
            messagebox.showerror("Cannot start", "Choose a valid Overscaled CSV file first.")
            return
        if self._workspace is None:
            messagebox.showerror("Cannot start", "Create or choose a project first.")
            return

        # Mirror the normal workflow's persistence (_apply_ai_plan saves the
        # script + writes the CSV into the project): copy the chosen CSV into
        # this project's own csv/ folder before generating, so reopening the
        # project later still has the Overscaled source that drove it —
        # previously only the generated video was ever saved, never this.
        try:
            persisted_csv = self._workspace.copy_overscaled_csv_in(Path(csv_path))
        except OSError as exc:
            messagebox.showerror("Cannot start", f"Could not save the Overscaled CSV into the project:\n{exc}")
            return
        csv_path = str(persisted_csv)
        self._overscaled_csv_var.set(csv_path)

        voiceover_path = self._current_voiceover_path()
        if voiceover_path is None:
            messagebox.showerror(
                "Cannot start",
                "Select or import a voiceover first (same voiceover control used for the normal workflow).",
            )
            return

        output_path = self._workspace.next_overscaled_final_path()
        self.output_var.set(str(output_path))
        # The finished video goes to the project's final/ folder (same as the
        # normal workflow); the work/media cache stays under overscaled/_work
        # (= workspace.overscaled_images_dir) so downloaded visuals are reused.
        out_dir = Path(self._workspace.root) / "overscaled"

        # Same resolution the normal workflow already uses (app.py:6170/8160)
        # for stock_image/stock_video scenes — Overscaled must not require a
        # second, separately-configured API key.
        pexels_api_key = self.pexels_key_var.get().strip() or os.environ.get("PEXELS_API_KEY", "")
        # Same lazy, thread-safe singleton the normal workflow uses for
        # flow_image/flow_video scenes (safe to call from this background
        # thread too — _get_flow_engine_manager holds its own lock).
        flow_engine_manager = self._get_flow_engine_manager()
        # Read on the MAIN thread, like pexels_api_key/flow_engine_manager
        # above — self.model_var is a Tkinter variable, and reading it from
        # the background worker thread below is not safe (Tkinter widgets/
        # variables are main-thread-only, same reason thread_safe_log exists).
        whisper_model = self.model_var.get().strip() or "base"
        whisper_state_dir = getattr(self._workspace, "state_dir", None) if self._workspace is not None else None
        # Plain str attribute (not a Tk variable), but captured here anyway
        # to match the same main-thread-read convention as the values above.
        style_preset_id = self._overscaled_style_preset_id
        use_local_planner = self._overscaled_use_local_planner_var.get()
        pixel_scale = self._export_pixel_scale()

        self._overscaled_cancel.clear()
        self._overscaled_run_manager = None
        self._overscaled_running = True
        self._overscaled_tracking = self._track_generation_start(
            "exp_solar" if style_preset_id == "exp_solar" else "overscaled"
        )
        self._sync_primary_cta()
        self._overscaled_status_var.set("Starting Overscaled generation…")
        self._append_log("Starting Overscaled generation…\n")

        def progress_cb(message: str, fraction: float) -> None:
            def apply() -> None:
                self._overscaled_status_var.set(f"{message} ({int(fraction * 100)}%)")
                self.hint_var.set(f"{message} ({int(fraction * 100)}%)")
                self._export_progress(fraction, message)

            self.after(0, apply)

        _scene_log_re = re.compile(r"Scene (\d+)\s*(?:->\s*)?(.+)$")
        _scenes_ready_re = re.compile(r"(\d+)/(\d+)\s+scenes ready")

        def thread_safe_log(message: str) -> None:
            # resolve_scene_assets()/render_video() invoke `log` from THIS
            # background thread — Tkinter widgets are not thread-safe, so
            # every log line is bounced onto the main loop via after(0, ...),
            # exactly like progress_cb above.
            self.after(0, lambda: self._append_log(f"{message}\n"))

            # The Visual Plan table's Status column has no data source of
            # its own for Overscaled rows (they never go through the normal
            # per-scene asset-resolution loop that drives it) — it just sits
            # on "QUEUED" forever even while this exact log shows real,
            # scene-by-scene activity. Reuse the SAME status display the
            # normal workflow uses (_set_scene_status/_status_display) by
            # classifying these same log lines, instead of inventing a
            # second status system.
            done_match = _scenes_ready_re.search(message)
            if done_match and done_match.group(1) == done_match.group(2):
                scene_numbers = [s.scene_number for s in self._scene_rows]
                self.after(0, lambda nums=scene_numbers: [self._set_scene_status(n, "ready") for n in nums])
                return
            scene_match = _scene_log_re.search(message)
            if scene_match:
                status = _classify_scene_status(scene_match.group(2))
                if status:
                    scene_number = scene_match.group(1)
                    self.after(0, lambda n=scene_number, s=status: self._set_scene_status(n, s))

        # Real per-scene events, reusing the EXACT SAME _ui_queue / _poll_queue
        # machinery the normal CSV workflow's scene_busy/scene_asset handlers
        # already drive (app.py's _poll_queue, _set_scene_status,
        # _asset_results, _refresh_qa_ui/_flush_qa_ui, header counts) — the
        # log-line classifier above only recognizes "(cached, reusing ...)"
        # and the final "N/N scenes ready" sweep; a freshly-resolved (not
        # cached) scene's own "[ASSET] Scene N -> STOCK_IMAGE" routing line
        # matches none of _classify_scene_status's cases, so that scene's
        # row never left QUEUED/NEEDS_ACTION even after it genuinely
        # succeeded, and the header undercounted real progress (e.g.
        # "8 ready" while the log said "157/165 scenes ready"). These
        # callbacks are the SAME shape resolve_all() already calls for the
        # normal workflow (see _on_scene_start/_on_scene_complete/
        # _on_scene_generating elsewhere in this file) — no new event kind,
        # no new queue, no change to Flow/asset resolution itself.
        def _overscaled_on_scene_start(scene: SceneRow, source: AssetSource) -> None:
            if source in (AssetSource.FLOW_IMAGE, AssetSource.FLOW_VIDEO):
                self._ui_queue.put(("scene_busy", (scene.scene_number, "waiting")))
            else:
                self._ui_queue.put(("scene_busy", (scene.scene_number, _scene_busy_kind(source))))

        def _overscaled_on_scene_generating(scene: SceneRow) -> None:
            self._ui_queue.put(("scene_busy", (scene.scene_number, "generating")))

        def _overscaled_on_scene_complete(scene: SceneRow, result) -> None:
            self._ui_queue.put(("scene_asset", (scene.scene_number, result)))

        def _overscaled_on_manager_ready(manager) -> None:
            # Mirrors what the normal/simple CSV workflow's own generation
            # worker already does (see the plain self._asset_manager =
            # self._build_asset_manager(...) assignment elsewhere in this
            # file): expose the REAL, live AssetManager this batch is
            # running on, so a per-scene action taken WHILE this run is
            # still in progress (Change Source / Retry / Alternative /
            # Skip, all of which act on self._asset_manager via
            # _ensure_asset_manager) reaches the actual in-flight manager
            # instead of a separate, unrelated one -- request_cancel_scene()
            # then genuinely stops the real batch's work on that scene, and
            # the batch can no longer silently overwrite a manual override
            # by finishing later on a completely different object.
            self._apply_footage_quality(manager)   # called before any scene is fetched
            self._asset_manager = manager
            self._overscaled_run_manager = manager

        overscaled_media_only = bool(self._scene_rows) and not self._scenes_all_ready(None) and not weak_confirmed   # Generate fetches the scenes and stops; Render draws the video
        if self._scene_rows and not overscaled_media_only and not weak_confirmed:
            weak, blocked = self._overscaled_render_gate()   # Render click: weak scenes are the user's call (fetch-stage rows are asked in finish)
            if weak and not blocked and not self._confirm_weak_render(len(weak)):
                self._overscaled_running = False
                tracking_run, self._overscaled_tracking = self._overscaled_tracking, None
                self._track_generation_end(tracking_run, "cancelled", output_path=None, validated=False, message="weak scenes: render declined")
                self._sync_primary_cta()
                return
        self._append_log("[OVERSCALED] Getting the scenes: the video is drawn when you click Render once they are all ready.\n" if overscaled_media_only
                         else "[OVERSCALED] Every scene is ready: rendering the video.\n")

        def worker() -> None:
            from scene_graph.app_integration import generate_overscaled_video
            from scene_graph.app_integration import OverscaledGenerationResult

            prun = self._production_begin(style_preset_id or "overscaled")

            # A raise anywhere in here (planner, style preset, Whisper import,
            # an unguarded provider path) previously escaped the thread before
            # finish() ran — _overscaled_running stayed True and the Generate
            # button was stuck on "Generating…" until the app was restarted.
            try:
                # Reuse the EXISTING Whisper cache/transcribe pattern the normal
                # pipeline already uses (see get_cached_whisper_words call site
                # elsewhere in this file) so Overscaled retimes against real
                # per-word narration timing instead of placeholder word-count
                # pacing — never re-transcribes if a cached alignment for this
                # exact audio file already exists. Falls back to today's
                # unchanged behavior (whisper_words=None -> proportional
                # retiming) on any failure, so this can never break a render
                # that used to work.
                whisper_words = None
                try:
                    if whisper_state_dir is not None:
                        cached = get_cached_whisper_words(whisper_state_dir, voiceover_path)
                        if cached:
                            whisper_words = [(w, float(s), float(e)) for w, s, e in cached]
                            thread_safe_log("[Overscaled] Reusing cached word alignment for narration timing.")
                    if whisper_words is None:
                        whisper_words = vg.transcribe_audio(str(voiceover_path), whisper_model)
                except Exception as exc:
                    thread_safe_log(f"[Overscaled] Whisper alignment unavailable ({exc}); using placeholder pacing.")
                    whisper_words = None

                result = generate_overscaled_video(
                    csv_path, str(voiceover_path), str(output_path), media_only=overscaled_media_only,
                    resolution="1920x1080", fps=30, pixel_scale=pixel_scale,
                    segment_id="overscaled_segment", work_dir=str(out_dir / "_work"),
                    style_preset_id=style_preset_id,
                    pexels_api_key=pexels_api_key, flow_engine_manager=flow_engine_manager,
                    flow_video_account_ids=self._video_account_ids(),
                    whisper_words=whisper_words,
                    progress_cb=progress_cb, log=thread_safe_log,
                    on_scene_start=_overscaled_on_scene_start,
                    on_scene_complete=_overscaled_on_scene_complete,
                    on_scene_generating=_overscaled_on_scene_generating,
                    on_manager_ready=_overscaled_on_manager_ready,
                    use_local_planner=use_local_planner,
                    cancel_check=self._overscaled_cancel.is_set,
                )

            except Exception as exc:
                result = OverscaledGenerationResult(ok=False, errors=[f"Unexpected error: {exc!r}"])
            self._production_end(prun, result, self._overscaled_cancel.is_set())
            self.after(0, lambda: finish(result))

        def finish(result) -> None:
            if overscaled_media_only and result.ok and not self._overscaled_cancel.is_set():   # the scenes are fetched; nothing was drawn
                self._overscaled_running = False
                tracking_run, self._overscaled_tracking = self._overscaled_tracking, None
                self._track_generation_end(tracking_run, "completed", output_path=None, validated=False, message="scenes fetched")
                run_manager, self._overscaled_run_manager = self._overscaled_run_manager, None
                if run_manager is not None:
                    try:
                        run_manager.reset_cancel()
                    except Exception:
                        pass
                self._refresh_qa_ui(immediate=True)
                if self._scenes_all_ready(None):
                    self._overscaled_status_var.set("Every scene is ready. Check them in the Visual Plan, then click Render.")
                    self._append_log("[OVERSCALED] Every scene is ready. Nothing was rendered yet: click Render to draw the video.\n")
                    self._notify("Scenes ready. Click Render to draw the video.", tone="success")
                else:
                    weak, blocked = self._overscaled_render_gate()
                    if weak and not blocked:   # every file is there, only quality is in question: the user decides
                        self._sync_primary_cta()
                        if self._confirm_weak_render(len(weak)):
                            self.after(0, lambda: self._run_overscaled_generation(weak_confirmed=True))
                        return
                    n = len(blocked) or sum(1 for r in self._scene_rows if self._row_status_from_result(r) not in _QA_RENDER_OK)
                    self._overscaled_status_var.set(f"{n} scene(s) need attention: Retry, Change source or Skip them, then click Generate scenes.")
                    self._append_log(f"[OVERSCALED] {n} scene(s) have no usable file (missing, empty or failed). Fix or skip them in the Visual Plan, then click Generate scenes again.\n")
                self._sync_primary_cta()
                return
            result = self._export_verified(result)   # never "video ready" for a missing, empty or old file
            self._overscaled_running = False
            cancelled = bool(getattr(result, "cancelled", False)) or self._overscaled_cancel.is_set()
            self._overscaled_cancel.clear()
            tracking_run, self._overscaled_tracking = self._overscaled_tracking, None
            # result.ok is only True after validate_rendered_output passed.
            self._track_generation_end(
                tracking_run,
                "cancelled" if (cancelled and not result.ok) else ("completed" if result.ok else "failed"),
                output_path=result.output_path, validated=True,
                message="\n".join(str(e) for e in (result.errors or [])),
            )
            run_manager, self._overscaled_run_manager = self._overscaled_run_manager, None
            if run_manager is not None:
                try:
                    # The manager stays live for per-scene actions after the
                    # run; a leftover run-level cancel must not affect them.
                    run_manager.reset_cancel()
                except Exception:
                    pass
            if cancelled and not result.ok:
                self._overscaled_status_var.set("Cancelled")
                self._append_log("[OVERSCALED] Generation cancelled. Nothing was exported; Generate again to restart.\n")
                # Rows left mid-flight by the stopped batch go back to their
                # real persisted state instead of spinning forever.
                for scene in self._scene_rows:
                    key = _scene_key(scene.scene_number)
                    if key in self._busy_scenes or key in self._qa.busy:
                        self._busy_scenes.discard(key)
                        self._qa.busy.pop(key, None)
                        self._set_scene_status(scene.scene_number, self._row_status_from_result(scene) or "queued")
                self._sync_primary_cta()
                return
            if result.ok:
                self._overscaled_status_var.set(f"Done: {result.output_path}")
                self._append_log(f"[OVERSCALED] Final video: {result.output_path}\n")
                self._last_output = str(result.output_path)
                # Belt-and-braces: the whole segment rendered successfully,
                # so every scene's asset is provably resolved by now —
                # sweep the table to READY regardless of whether every
                # in-between log line was recognized above.
                for scene in self._scene_rows:
                    self._set_scene_status(scene.scene_number, "ready")
                try:
                    self._show_preview(str(result.output_path))
                except Exception:
                    pass  # preview is a bonus; a failure here must not hide the real result
                messagebox.showinfo("Overscaled video ready", f"Saved to:\n{result.output_path}")
            else:
                self._overscaled_status_var.set("Failed — see log")
                self._append_log("[OVERSCALED] Generation failed:\n" + "\n".join(result.errors) + "\n")
                self._show_error_dialog(
                    "Generation failed", overscaled_failure_summary(result.errors),
                    "\n".join(result.errors) or "Unknown error",
                )
            self._sync_primary_cta()

        threading.Thread(target=worker, daemon=True).start()

    # ---------- pakMap (a third, independent video style) ----------

    # ---- one picker for the video style ------------------------------------------------------------------------------
    STYLE_CHOICES = ("Normal video", "Modern Tech News", "Overscaled", "Exp Solar", "pakMap", "Hybrid Map", "StarMap", "Enoch Template", "What If", "War Documentary", "Health Cinema", "Rep Theory")
    STYLE_BLURBS = {
        "Rep Theory": "Gym and calisthenics explainers on a near-black canvas: original manga-style trainee art, anatomy highlights, props with orange rings, equations, tier lists.",
        "Health Cinema": "Full-length 16:9 health videos: cinematic 3D anatomy, evidence and statistic cards with sources, claims flagged for review.",
        "War Documentary": "Narration-driven war and geopolitics documentaries: maps, equipment cards, attributed statements, statistics, sources.",
        "Normal video": "The standard workflow: script, voiceover and the Visual Plan from the Script page.",
        "Modern Tech News": "Technology news: fast cuts, the real product, reports and UI footage, few effects. Same workflow as Normal.",
        "Overscaled": "Photo and video cards arranged around the narration, from a simple CSV.",
        "Exp Solar": "Overscaled's layout in the Exp Solar look (rows of cards), from the same CSV.",
        "pakMap": "One continuous satellite-map camera with titles, markers, numbers and photo cards.",
        "Hybrid Map": "The map explains where, full-screen footage shows what it is like.",
        "StarMap": "Space documentaries: the real sky in 3D, spacecraft on their paths, NASA footage between.",
        "What If": "Calm science explainers: real photos or clean illustrations for every sentence, diagrams, a survival clock, every number on screen as it is said.",
        "Enoch Template": "Evidence-first documentaries about ancient texts: real manuscripts and art, cards, few reconstructions, "
                          "checked claims. Same workflow as Normal.",
        "Weather": "US forecasts over the satellite map: National Weather Service data, full-screen footage between, your own voiceover.",
    }

    STYLE_CARDS = {
        # icon, one-line pitch, what it needs, what it suits
        "Rep Theory": ("\u25B2", "Trainee art, anatomy, props, equations and tier lists", "Voiceover (scenes file optional)", "Gym, calisthenics and fitness explainers"),
        "Health Cinema": ("\u271A", "3D anatomy, evidence cards and honest labels", "Voiceover (scenes file optional)", "Heart, diabetes, ageing and other health topics"),
        "War Documentary": ("\u25C8", "Maps, equipment, statements, statistics and sources", "Voiceover (scenes file optional)", "Conflict and geopolitics analysis"),
        "Normal video": ("\u25A4", "Scenes cut to your script", "Script + voiceover", "Explainers on any topic"),
        "Modern Tech News": ("\u25A3", "Fast, product-first tech edit", "Script + voiceover", "Launches, leaks, specs, comparisons"),
        "Overscaled": ("\u25A6", "A collage of photo and video cards", "A simple CSV", "Lists, rankings, comparisons"),
        "Exp Solar": ("\u2630", "Rows of cards with a checklist strip", "The same simple CSV", "Step-by-step and survival topics"),
        "pakMap": ("\u25C9", "One continuous satellite map", "A pakMap CSV", "Geography, borders, routes"),
        "Hybrid Map": ("\u25D0", "Map and full-screen footage in turns", "A beat CSV, or AI", "Place-based documentaries"),
        "StarMap": ("\u2737", "Space in 3D, spacecraft and NASA footage", "A StarMap beat CSV", "Space missions, planets, the universe"),
        "What If": ("\u2753", "Science explainers: shots, diagrams, a survival clock", "Your voiceover + script (a shot CSV is optional)", "What if... space and survival videos"),
        "Enoch Template": ("\u2766", "Manuscripts, art and cards; checked claims", "Script + voiceover", "Ancient texts, hidden books"),
        "Weather": ("\u2601", "Forecast maps, real data, footage", "A Weather plan + your voiceover", "US forecasts, weather news"),
    }
    # StarMap Cinema and Explainer are their own cards (StarMap / Hybrid Map with their look on); the picker groups the cards
    STYLE_CHOICES = _style_registry.with_extras(STYLE_CHOICES)
    STYLE_BLURBS.update(_style_registry.EXTRA_BLURBS)
    STYLE_CARDS.update(_style_registry.EXTRA_CARDS)

    def _build_style_picker(self, parent, *, row: int) -> None:
        """The one place a style is chosen: a card per style (what it makes, what it needs, what it suits). It drives the styles' own
        switches and handlers (which keep the styles exclusive, refuse a switch during a render, and save per-project state)."""
        block = ctk.CTkFrame(parent, fg_color=_CARD, corner_radius=10, border_width=1, border_color=_BORDER)
        block.grid(row=row, column=0, sticky="ew", pady=(0, 12))
        block.grid_columnconfigure(0, weight=1)

        # what to do next, in one line with one button (no project yet, no voiceover yet, or the style's own next step)
        self._style_next = ctk.CTkFrame(block, fg_color=_CARD_HOVER, corner_radius=8, border_width=1, border_color=_ACCENT)
        self._style_next.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 0))
        self._style_next.grid_columnconfigure(0, weight=1)
        self._style_next_label = ctk.CTkLabel(self._style_next, text="", font=ctk.CTkFont(size=13, weight="bold"), text_color=_TEXT, anchor="w",
                                              justify="left", wraplength=620)
        self._style_next_label.grid(row=0, column=0, sticky="ew", padx=14, pady=12)
        self._style_next_btn = ctk.CTkButton(self._style_next, text="", width=150, height=34, corner_radius=6, fg_color=_ACCENT, hover_color=_ACCENT_HOV,
                                             font=ctk.CTkFont(size=12, weight="bold"), command=self._on_primary_cta)
        self._style_next_btn.grid(row=0, column=1, padx=14, pady=10)

        ctk.CTkLabel(block, text="Choose a video style", font=ctk.CTkFont(size=15, weight="bold"), text_color=_TEXT, anchor="w").grid(
            row=1, column=0, sticky="w", padx=16, pady=(18, 0))
        ctk.CTkLabel(block, text="Each style makes a different kind of video. You can switch at any time before rendering; each keeps its own plan.",
                     font=ctk.CTkFont(size=11), text_color=_MUTED, anchor="w").grid(row=2, column=0, sticky="w", padx=16, pady=(2, 0))
        grid = ctk.CTkFrame(block, fg_color="transparent")
        grid.grid(row=3, column=0, sticky="ew", padx=12, pady=(10, 16))
        self._style_grid = grid
        self._style_cards = {}
        for name in self._style_choices():
            self._style_cards[name] = self._make_style_card(grid, name)
        self._style_grid_cols = 0
        grid.bind("<Configure>", lambda e: self._layout_style_cards(e.width))
        self._layout_style_cards(900)
        self._style_picker = _StylePickerState(self)
        self._style_blurb_var = ctk.StringVar(value=self.STYLE_BLURBS["Normal video"])
        self._style_picker.set("Normal video")
        _style_pages.build(self, block)   # the chosen style's own page: header + Change style (ui/style_pages.py)

    def _make_style_card(self, parent, name: str):
        icon, pitch, needs, suits = self.STYLE_CARDS[name]
        card = ctk.CTkFrame(parent, fg_color=_BG, corner_radius=10, border_width=2, border_color=_BORDER, cursor="hand2")
        card.grid_columnconfigure(0, weight=1)
        top = ctk.CTkFrame(card, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 0))
        top.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(top, text=icon, font=ctk.CTkFont(size=22), text_color=_ACCENT_TEXT, width=28).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(top, text=name, font=ctk.CTkFont(size=14, weight="bold"), text_color=_TEXT, anchor="w").grid(row=0, column=1, sticky="w", padx=(6, 0))
        badge = ctk.CTkLabel(top, text="  \u2713 Selected  ", font=ctk.CTkFont(size=10, weight="bold"), fg_color=_ACCENT, text_color=_ACCENT_DARK, corner_radius=8, height=20)
        badge.grid(row=0, column=2, sticky="e")
        ctk.CTkLabel(card, text=pitch, font=ctk.CTkFont(size=12), text_color=_TEXT, anchor="w", justify="left", wraplength=190).grid(
            row=1, column=0, sticky="ew", padx=12, pady=(8, 0))
        ctk.CTkLabel(card, text=f"Needs: {needs}", font=ctk.CTkFont(size=11), text_color=_MUTED, anchor="w", justify="left", wraplength=190).grid(
            row=2, column=0, sticky="ew", padx=12, pady=(6, 0))  # wraps like the lines around it, instead of being cut off
        ctk.CTkLabel(card, text=f"Good for: {suits}", font=ctk.CTkFont(size=11), text_color=_MUTED, anchor="w", justify="left", wraplength=190).grid(
            row=3, column=0, sticky="ew", padx=12, pady=(0, 12))

        def click(_e=None, n=name):
            self._on_style_pick(n)

        def hover(on, c=card, n=name):
            if self._style_picker.get() != n:
                c.configure(border_color=_ACCENT_HOV if on else _BORDER)

        for w in [card, top] + list(card.winfo_children()) + list(top.winfo_children()):
            w.bind("<Button-1>", click)
            w.bind("<Enter>", lambda _e: hover(True))
            w.bind("<Leave>", lambda _e: hover(False))
        card._badge = badge  # type: ignore[attr-defined]
        return card

    def _layout_style_cards(self, width: int) -> None:
        if _style_pages.layout(self, width):   # the cards under group titles (General, Maps, Space, ...)
            return
        cols = 6 if width >= 1250 else 3 if width >= 620 else 2
        if cols == self._style_grid_cols:
            return
        self._style_grid_cols = cols
        for c in range(6):
            self._style_grid.grid_columnconfigure(c, weight=1 if c < cols else 0, uniform="style" if c < cols else "")
        for k, name in enumerate(self._style_choices()):
            self._style_cards[name].grid(row=k // cols, column=k % cols, sticky="nsew", padx=4, pady=4)

    def _paint_style_cards(self, active: str) -> None:
        for name, card in getattr(self, "_style_cards", {}).items():
            on = name == active
            card.configure(border_color=_ACCENT if on else _BORDER, fg_color=_ACCENT_SEL if on else _BG)
            card._badge.grid() if on else card._badge.grid_remove()

    def _refresh_style_next(self) -> None:
        """The banner above the cards: the one thing to do next, with the same action as the main button."""
        if not hasattr(self, "_style_next_label"):
            return
        try:
            text = self.hint_var.get().strip()
            btn = self.generate_btn.cget("text") if hasattr(self, "generate_btn") else ""
            state = self.generate_btn.cget("state") if hasattr(self, "generate_btn") else "normal"
        except Exception:
            return
        if self._workspace is None:
            text, btn, state = "Start by choosing a project. Everything you make is saved in it.", "Choose project", "normal"
        self._style_next_label.configure(text=("Next: " + text) if text else "")
        self._style_next_btn.configure(text=btn or "Continue", state=state)

    def _active_style(self) -> str:
        if getattr(self, "_kl_active", False):   # Kids Learn (ui/kids_learn_section.py): opt-in, per session
            return "Kids Learn"
        if getattr(self, "_rh_active", False):   # Rules Horror (ui/rules_horror_section.py): opt-in, per session
            return "Rules Horror"
        if getattr(self, "_vm_active", False):   # Voxel Map (ui/voxelmap_section.py): opt-in, per session
            return "Voxel Map"
        if getattr(self, "_ct_active", False):   # City Timelapse (ui/city_timelapse_section.py): opt-in, per session
            return "City Timelapse"
        if getattr(self, "_tt_active", False):   # Toon Tales (ui/toon_tales_section.py): opt-in, per session
            return "Toon Tales"
        if getattr(self, "_tv_active", False):   # Toy Vehicles (ui/toy_vehicles_section.py): opt-in, per session
            return "Toy Vehicles"
        if getattr(self, "_ks_active", False):   # Kids Stories (ui/kids_stories_section.py): opt-in, per session
            return "Kids Stories"
        if getattr(self, "_sm_active", False):   # Stickman (ui/stickman_section.py): opt-in, per session
            return "Stickman"
        if getattr(self, "_ph_active", False):   # Prepper Host (ui/prepper_host_section.py): opt-in, per session
            return "Prepper Host"
        if getattr(self, "_hcd_active", False):   # Home Countdown (ui/home_countdown_section.py): opt-in, per session
            return "Home Countdown"
        if getattr(self, "_rx_active", False):   # Reaction Compilation (ui/reaction_section.py): opt-in, per session
            return "Reaction Compilation"
        if getattr(self, "_ds_active", False):   # Doodle Survival (ui/doodle_section.py): opt-in, per session
            return "Doodle Survival"
        if getattr(self, "_st_active", False):   # Senior Trivia (ui/senior_trivia_section.py): opt-in, per session
            return "Senior Trivia"
        if getattr(self, "_rs_active", False):   # Reddit Shorts (ui/reddit_shorts_section.py): opt-in, per session
            return "Reddit Shorts"
        if getattr(self, "_ad_active", False):   # AI Director (ui/ai_director_section.py): opt-in, per session
            return _ad_section.style_name(self)   # "AI Director", or a preset card on the same page ("City Planning")
        if getattr(self, "_sk_active", False):   # Skin Care (ui/skincare_section.py): opt-in, per session
            return "Skin Care"
        if getattr(self, "_ff_active", False):   # Food Files (ui/foodfiles_section.py): opt-in, per session
            return "Food Files"
        if getattr(self, "_av_active", False):   # Aviation (ui/aviation_section.py): opt-in, per session
            return "Aviation"
        if getattr(self, "_gl_active", False):   # Game Launch (ui/game_launch_section.py): opt-in, per session
            return "Game Launch"
        if getattr(self, "_oc_active", False):   # Ocean Predators (ui/ocean_section.py): opt-in, per session
            return "Ocean Predators"
        if getattr(self, "_pc_active", False):   # Motivation (ui/podcastcut_section.py): opt-in, per session
            return "Motivation"
        if getattr(self, "_rc_active", False):   # Roblox Cinema (ui/roblox_cinema_section.py): opt-in, per session
            return "Roblox Cinema"
        if getattr(self, "_pt_active", False):   # Product Trailer (ui/product_trailer_section.py): opt-in, per session
            return "Product Trailer"
        if getattr(self, "_rt_active", False):   # Rep Theory (reptheory/): opt-in, per session; Cat Theory is the same engine with its white cat theme
            return {"cat": "Cat Theory", "jung": "Carl Jung Theory", "elder": "Elder Health Theory", "survival": "Survival", "slate": "Slate", "diorama": "Gym Diorama"}.get(getattr(self, "_rt_theme", ""), "Rep Theory")
        if getattr(self, "_health_active", False):   # Health Cinema (health_cinema/): opt-in, per session
            return "Health Cinema"
        if getattr(self, "_war_active", False):   # War Documentary (cinematic_explainer/war): opt-in, per session
            return "War Documentary"
        _variant = _style_pages.active_variant(self, getattr(self, "generation_mode", "normal"))   # StarMap Cinema / Explainer
        if _variant:
            return _variant
        mode = getattr(self, "generation_mode", "normal")
        if mode == "overscaled":
            return "Exp Solar" if getattr(self, "_overscaled_style_preset_id", "overscaled") == "exp_solar" else "Overscaled"
        if mode == "normal" and _enoch_template_active(self):
            return "Enoch Template"
        if mode == "normal" and self._modern_tech_on():
            return "Modern Tech News"
        if mode == "weather":
            return "Weather"
        return {"pakmap": "pakMap", "hybrid": "Hybrid Map", "starmap": "StarMap", "whatif": "What If"}.get(mode, "Normal video")

    def _modern_tech_on(self) -> bool:
        """Modern Tech News is chosen for this project (explicit, per project; never auto-detected)."""
        ws = getattr(self, "_workspace", None)
        try:
            return ws is not None and ws.editing_system() == "modern_tech"
        except Exception:
            return False

    def _enoch_template_on(self) -> bool:
        """Enoch Template is this project's style (video_style.style_id == "enoch_template": chosen on its card or at project
        creation; never auto-detected)."""
        try:
            from ancient_texts.integration import is_active

            return is_active(getattr(self, "_workspace", None))
        except Exception:
            return False

    def _on_style_pick(self, choice: str) -> None:
        _style_pages.picked(self, choice)   # leave the picker for the chosen style's page
        if choice == self._active_style():
            return
        if (getattr(self, "_overscaled_running", False) or getattr(self, "_pakmap_running", False) or getattr(self, "_hybrid_running", False)
                or getattr(self, "_starmap_running", False)):
            messagebox.showinfo("Generation running", "Wait for the current generation to finish before switching style.")
            self._sync_style_picker()
            return
        if getattr(self, "_weather_running", False) or getattr(self, "_whatif_running", False) or getattr(self, "_war_running", False) or getattr(self, "_health_running", False) or getattr(self, "_rt_running", False):
            messagebox.showinfo("Generation running", "Wait for the current generation to finish before switching style.")
            self._sync_style_picker()
            return
        if getattr(self, "_pt_running", False):
            messagebox.showinfo("Generation running", "Wait for the current generation to finish before switching style.")
            self._sync_style_picker()
            return
        if getattr(self, "_rc_running", False):   # Roblox Cinema
            messagebox.showinfo("Generation running", "Wait for the current generation to finish before switching style.")
            self._sync_style_picker()
            return
        if getattr(self, "_vm_running", False):   # Voxel Map
            messagebox.showinfo("Generation running", "Wait for the current generation to finish before switching style.")
            self._sync_style_picker()
            return
        if getattr(self, "_ct_running", False):   # City Timelapse
            messagebox.showinfo("Generation running", "Wait for the current generation to finish before switching style.")
            self._sync_style_picker()
            return
        if getattr(self, "_tt_running", False):   # Toon Tales
            messagebox.showinfo("Generation running", "Wait for the current generation to finish before switching style.")
            self._sync_style_picker()
            return
        if getattr(self, "_tv_running", False):   # Toy Vehicles
            messagebox.showinfo("Generation running", "Wait for the current generation to finish before switching style.")
            self._sync_style_picker()
            return
        if getattr(self, "_ks_running", False):   # Kids Stories
            messagebox.showinfo("Generation running", "Wait for the current generation to finish before switching style.")
            self._sync_style_picker()
            return
        if getattr(self, "_av_running", False):   # Aviation
            messagebox.showinfo("Generation running", "Wait for the current generation to finish before switching style.")
            self._sync_style_picker()
            return
        if getattr(self, "_gl_running", False):   # Game Launch
            messagebox.showinfo("Generation running", "Wait for the current generation to finish before switching style.")
            self._sync_style_picker()
            return
        if getattr(self, "_oc_running", False):   # Ocean Predators
            messagebox.showinfo("Generation running", "Wait for the current generation to finish before switching style.")
            self._sync_style_picker()
            return
        if getattr(self, "_pc_running", False):   # Motivation
            messagebox.showinfo("Generation running", "Wait for the current generation to finish before switching style.")
            self._sync_style_picker()
            return
        if getattr(self, "_kl_running", False):   # Kids Learn
            messagebox.showinfo("Generation running", "Wait for the current generation to finish before switching style.")
            self._sync_style_picker()
            return
        if getattr(self, "_rh_running", False):   # Rules Horror
            messagebox.showinfo("Generation running", "Wait for the current generation to finish before switching style.")
            self._sync_style_picker()
            return
        choice, _look_only = _style_pages.pick_variant(self, choice)   # StarMap Cinema / Explainer: StarMap / Hybrid Map with their look on
        if _look_only:
            self._sync_style_picker()
            self._sync_primary_cta()
            return
        # every other own-page style off first: the chain below returns at the chosen style, so a style listed later in it
        # (Game Launch, Ocean Predators, Kids Learn, Roblox Cinema) stayed on after picking one listed earlier (Aviation)
        for _sec_name, _sec in (("Product Trailer", _pt_section), ("Rules Horror", _rh_section), ("Voxel Map", _vm_section),
                                ("City Timelapse", _ct_section), ("Toon Tales", _tt_section), ("Toy Vehicles", _tv_section),
                                ("Kids Stories", _ks_section), ("Stickman", _sm_section), ("Prepper Host", _ph_section),
                                ("Food Files", _ff_section), ("Aviation", _av_section), ("Game Launch", _gl_section), ("Ocean Predators", _oc_section),
                                ("Kids Learn", _kl_section), ("Roblox Cinema", _rc_section), ("Motivation", _pc_section)):
            if choice != _sec_name:
                _sec.deactivate(self)
        if choice != "Home Countdown":   # Home Countdown (ui/home_countdown_section.py) off too, whichever style is picked
            _hcd_section.deactivate(self)
        if choice != "Reaction Compilation":   # Reaction Compilation (ui/reaction_section.py) off too, whichever style is picked
            _rx_section.deactivate(self)
        if choice != "Skin Care":   # Skin Care (ui/skincare_section.py) off too, whichever style is picked
            _sk_section.deactivate(self)
        if choice != "Doodle Survival":   # Doodle Survival (ui/doodle_section.py) off too, whichever style is picked
            _ds_section.deactivate(self)
        if choice != "Senior Trivia":   # Senior Trivia (ui/senior_trivia_section.py) off too, whichever style is picked
            _st_section.deactivate(self)
        if choice != "Reddit Shorts":   # Reddit Shorts (ui/reddit_shorts_section.py) off too, whichever style is picked
            _rs_section.deactivate(self)
        if choice != "AI Director" and choice not in _ad_section.PRESETS:   # AI Director (ui/ai_director_section.py) off too, whichever style is picked
            _ad_section.deactivate(self)
        if choice != "War Documentary":
            self._war_deactivate()
        if choice != "Health Cinema":
            self._health_deactivate()
        if choice not in ("Rep Theory", "Cat Theory", "Carl Jung Theory", "Elder Health Theory", "Survival", "Slate", "Gym Diorama"):
            self._reptheory_deactivate()
        if choice != "Weather":
            self._weather_deactivate()
        if choice != "What If":
            self._whatif_deactivate()
        if choice != "Product Trailer":
            _pt_section.deactivate(self)
        if choice == "Product Trailer":   # its own page (ui/product_trailer_section.py); nothing runs until Generate
            _pt_section.activate(self)
            self._sync_primary_cta()
            return
        if choice != "Rules Horror":
            _rh_section.deactivate(self)
        if choice == "Rules Horror":   # its own page (ui/rules_horror_section.py); nothing runs until Generate
            _rh_section.activate(self)
            self._sync_primary_cta()
            return
        if choice != "Voxel Map":
            _vm_section.deactivate(self)
        if choice == "Voxel Map":   # its own page (ui/voxelmap_section.py); nothing runs until Generate
            _vm_section.activate(self)
            self._sync_primary_cta()
            return
        if choice != "City Timelapse":
            _ct_section.deactivate(self)
        if choice == "City Timelapse":   # its own page (ui/city_timelapse_section.py); nothing runs until Generate
            _ct_section.activate(self)
            self._sync_primary_cta()
            return
        if choice != "Toon Tales":
            _tt_section.deactivate(self)
        if choice == "Toon Tales":   # its own page (ui/toon_tales_section.py); nothing runs until Generate
            _tt_section.activate(self)
            self._sync_primary_cta()
            return
        if choice != "Toy Vehicles":
            _tv_section.deactivate(self)
        if choice == "Toy Vehicles":   # its own page (ui/toy_vehicles_section.py); nothing runs until Generate
            _tv_section.activate(self)
            self._sync_primary_cta()
            return
        if choice != "Kids Stories":
            _ks_section.deactivate(self)
        if choice == "Kids Stories":   # its own page (ui/kids_stories_section.py); nothing runs until Generate
            _ks_section.activate(self)
            self._sync_primary_cta()
            return
        if choice != "Stickman":
            _sm_section.deactivate(self)
        if choice == "Stickman":   # its own page (ui/stickman_section.py); nothing runs until Generate
            _sm_section.activate(self)
            self._sync_primary_cta()
            return
        if choice != "Prepper Host":
            _ph_section.deactivate(self)
        if choice != "Senior Trivia":
            _st_section.deactivate(self)
        if choice == "Senior Trivia":   # its own page (ui/senior_trivia_section.py); nothing runs until Generate
            _st_section.activate(self)
        if choice != "Reddit Shorts":
            _rs_section.deactivate(self)
        if choice == "Reddit Shorts":   # its own page (ui/reddit_shorts_section.py); nothing runs until Generate
            _rs_section.activate(self)
            self._sync_primary_cta()
            return
        if choice != "AI Director" and choice not in _ad_section.PRESETS:
            _ad_section.deactivate(self)
        if choice == "AI Director" or choice in _ad_section.PRESETS:   # its own page (ui/ai_director_section.py); City Planning = the same page with its look set; nothing runs until Generate
            _ad_section.activate(self, choice)
            self._sync_primary_cta()
            return
        if choice != "Food Files":
            _ff_section.deactivate(self)
        if choice == "Skin Care":   # its own page (ui/skincare_section.py); nothing runs until Generate
            _sk_section.activate(self)
            self._sync_primary_cta()
            return
        if choice == "Food Files":   # its own page (ui/foodfiles_section.py); nothing runs until Generate
            _ff_section.activate(self)
            self._sync_primary_cta()
            return
        if choice == "Prepper Host":   # its own page (ui/prepper_host_section.py); nothing runs until Generate
            _ph_section.activate(self)
            self._sync_primary_cta()
            return
        if choice == "Home Countdown":   # its own page (ui/home_countdown_section.py); nothing runs until Generate
            _hcd_section.activate(self)
            self._sync_primary_cta()
            return
        if choice == "Reaction Compilation":   # its own page (ui/reaction_section.py); nothing runs until Generate
            _rx_section.activate(self)
            self._sync_primary_cta()
            return
        if choice == "Doodle Survival":   # its own page (ui/doodle_section.py); nothing runs until Make video
            _ds_section.activate(self)
            self._sync_primary_cta()
            return
        if choice != "Aviation":
            _av_section.deactivate(self)
        if choice == "Aviation":   # its own page (ui/aviation_section.py); nothing runs until Generate scenes
            _av_section.activate(self)
            self._sync_primary_cta()
            return
        if choice != "Game Launch":
            _gl_section.deactivate(self)
        if choice == "Game Launch":   # its own page (ui/game_launch_section.py); nothing runs until Generate
            _gl_section.activate(self)
            self._sync_primary_cta()
            return
        if choice != "Ocean Predators":
            _oc_section.deactivate(self)
        if choice == "Ocean Predators":   # its own page (ui/ocean_section.py); nothing runs until Generate
            _oc_section.activate(self)
            self._sync_primary_cta()
            return
        if choice != "Motivation":
            _pc_section.deactivate(self)
        if choice == "Motivation":   # its own page (ui/podcastcut_section.py); nothing runs until Generate
            _pc_section.activate(self)
            self._sync_primary_cta()
            return
        if choice != "Kids Learn":
            _kl_section.deactivate(self)
        if choice == "Kids Learn":   # its own page (ui/kids_learn_section.py); nothing runs until Generate
            _kl_section.activate(self)
            self._sync_primary_cta()
            return
        if choice != "Roblox Cinema":
            _rc_section.deactivate(self)
        if choice == "Roblox Cinema":   # its own page (ui/roblox_cinema_section.py); nothing runs until Generate
            _rc_section.activate(self)
            self._sync_primary_cta()
            return
        if choice in ("Rep Theory", "Cat Theory", "Carl Jung Theory", "Elder Health Theory", "Survival", "Slate", "Gym Diorama"):   # its own branch (reptheory/app_section.py), loaded only now; Cat Theory = the white cat theme
            self._rt_theme = {"Cat Theory": "cat", "Carl Jung Theory": "jung", "Elder Health Theory": "elder", "Survival": "survival", "Slate": "slate", "Gym Diorama": "diorama"}.get(choice, "")
            self._reptheory_activate()
            ws = getattr(self, "_workspace", None)
            if ws is not None:
                try:
                    ws.set_editing_system("")
                except Exception:
                    pass
            self._sync_primary_cta()
            return
        if choice == "Health Cinema":   # its own branch (health_cinema/app_section.py), loaded only now
            self._health_activate()
            ws = getattr(self, "_workspace", None)
            if ws is not None:
                try:
                    ws.set_editing_system("")
                except Exception:
                    pass
            self._sync_primary_cta()
            return
        if choice == "War Documentary":   # its own branch (cinematic_explainer/war/app_section.py), loaded only now
            self._war_activate()
            ws = getattr(self, "_workspace", None)
            if ws is not None:
                try:
                    ws.set_editing_system("")
                except Exception:
                    pass
                try:
                    from ancient_texts import integration as _enoch

                    _enoch.deselect(ws)
                except Exception as exc:
                    self._append_log(f"[ENOCH TEMPLATE] Style not saved ({exc})\n")
            self._sync_primary_cta()
            return
        if choice == "Weather":   # its own branch: the chain below stays as it was
            self._weather_activate()
            ws = getattr(self, "_workspace", None)
            if ws is not None:
                try:
                    ws.set_editing_system("")
                except Exception:
                    pass
                try:
                    from ancient_texts import integration as _enoch

                    _enoch.deselect(ws)
                except Exception as exc:
                    self._append_log(f"[ENOCH TEMPLATE] Style not saved ({exc})\n")
            self._sync_primary_cta()
            return
        if choice == "What If":   # its own branch (whatif/app_section.py): the chain below stays as it was
            self._whatif_activate()
            ws = getattr(self, "_workspace", None)
            if ws is not None:
                try:
                    ws.set_editing_system("")
                except Exception:
                    pass
                try:
                    from ancient_texts import integration as _enoch

                    _enoch.deselect(ws)
                except Exception as exc:
                    self._append_log(f"[ENOCH TEMPLATE] Style not saved ({exc})\n")
            self._sync_primary_cta()
            return
        if choice in ("Overscaled", "Exp Solar"):
            if self._overscaled_style_segmented.get() != choice:
                self._overscaled_style_segmented.set(choice)
                self._on_overscaled_style_change(choice)
            if not self._overscaled_enabled_var.get():
                self._overscaled_enabled_var.set(True)
                self._on_overscaled_toggle()
        elif choice == "pakMap":
            self._pakmap_enabled_var.set(True)
            self._on_pakmap_toggle()
        elif choice == "Hybrid Map":
            self._hybrid_enabled_var.set(True)
            self._on_hybrid_toggle()
        elif choice == "StarMap":
            self._starmap_enabled_var.set(True)
            self._on_starmap_toggle()
        else:  # Normal video: every style steps aside
            if self._overscaled_enabled_var.get():
                self._overscaled_enabled_var.set(False)
                self._on_overscaled_toggle()
            self._pakmap_deactivate()  # also steps Hybrid and StarMap aside
            self.generation_mode = "normal"
        ws = getattr(self, "_workspace", None)
        if ws is not None:
            try:
                ws.set_editing_system("modern_tech" if choice == "Modern Tech News" else "")
            except Exception:
                pass  # a project that can't save the choice keeps working as Normal
            try:  # Enoch Template is the project's style; leaving its card puts back the style the project had before
                from ancient_texts import integration as _enoch

                _enoch.select(ws) if choice == "Enoch Template" else _enoch.deselect(ws)
            except Exception as exc:
                self._append_log(f"[ENOCH TEMPLATE] Style not saved ({exc})\n")
        self._sync_primary_cta()

    def _sync_style_picker(self) -> None:
        """Show the active style in the picker, and only that style's card (with its controls open)."""
        if not hasattr(self, "_style_picker") or not hasattr(self, "_hybrid_block") or not hasattr(self, "_starmap_block"):
            return
        active = self._active_style()
        if self._style_picker.get() != active:
            self._style_picker.set(active)
        self._style_blurb_var.set(self.STYLE_BLURBS[active])
        self._refresh_style_next()
        self._overscaled_title_var.set(active if active in ("Overscaled", "Exp Solar") else "Overscaled")
        for w in (self._overscaled_style_segmented, self._overscaled_switch, self._pakmap_switch, self._hybrid_switch, self._starmap_switch):
            w.grid_remove()  # the picker replaces the per-card switches (their variables and handlers still run the styles)
        bar = getattr(self, "_enoch_template_bar", None)
        if bar is not None:
            bar.grid() if active == "Enoch Template" else bar.grid_remove()
        for block, on in ((self._overscaled_block, active in ("Overscaled", "Exp Solar")), (self._pakmap_block, active == "pakMap"),
                          (self._hybrid_block, active == "Hybrid Map"), (self._starmap_block, active == "StarMap")):
            block.grid() if on else block.grid_remove()
        weather_block = getattr(self, "_weather_block", None)
        if weather_block is not None:
            weather_block.grid() if active == "Weather" else weather_block.grid_remove()
        whatif_block = getattr(self, "_whatif_block", None)
        if whatif_block is not None:
            whatif_block.grid() if active == "What If" else whatif_block.grid_remove()
        war_block = getattr(self, "_war_block", None)
        if war_block is not None:
            war_block.grid() if active == "War Documentary" else war_block.grid_remove()
        health_block = getattr(self, "_health_block", None)
        if health_block is not None:
            health_block.grid() if active == "Health Cinema" else health_block.grid_remove()
        rt_block = getattr(self, "_rt_block", None)
        if rt_block is not None:
            rt_block.grid() if active in ("Rep Theory", "Cat Theory", "Carl Jung Theory", "Elder Health Theory", "Survival", "Slate", "Gym Diorama") else rt_block.grid_remove()
        pt_block = getattr(self, "_pt_block", None)
        if pt_block is not None:
            pt_block.grid() if active == "Product Trailer" else pt_block.grid_remove()
        rc_block = getattr(self, "_rc_block", None)
        if rc_block is not None:
            rc_block.grid() if active == "Roblox Cinema" else rc_block.grid_remove()
        vm_block = getattr(self, "_vm_block", None)
        if vm_block is not None:
            vm_block.grid() if active == "Voxel Map" else vm_block.grid_remove()
        ct_block = getattr(self, "_ct_block", None)
        if ct_block is not None:
            ct_block.grid() if active == "City Timelapse" else ct_block.grid_remove()
        tt_block = getattr(self, "_tt_block", None)
        if tt_block is not None:
            tt_block.grid() if active == "Toon Tales" else tt_block.grid_remove()
        tv_block = getattr(self, "_tv_block", None)
        if tv_block is not None:
            tv_block.grid() if active == "Toy Vehicles" else tv_block.grid_remove()
        ks_block = getattr(self, "_ks_block", None)
        if ks_block is not None:
            ks_block.grid() if active == "Kids Stories" else ks_block.grid_remove()
        av_block = getattr(self, "_av_block", None)
        if av_block is not None:
            av_block.grid() if active == "Aviation" else av_block.grid_remove()
        gl_block = getattr(self, "_gl_block", None)
        if gl_block is not None:
            gl_block.grid() if active == "Game Launch" else gl_block.grid_remove()
        oc_block = getattr(self, "_oc_block", None)
        if oc_block is not None:
            oc_block.grid() if active == "Ocean Predators" else oc_block.grid_remove()
        pc_block = getattr(self, "_pc_block", None)
        if pc_block is not None:
            pc_block.grid() if active == "Motivation" else pc_block.grid_remove()
        kl_block = getattr(self, "_kl_block", None)
        if kl_block is not None:
            kl_block.grid() if active == "Kids Learn" else kl_block.grid_remove()
        rh_block = getattr(self, "_rh_block", None)
        if rh_block is not None:
            rh_block.grid() if active == "Rules Horror" else rh_block.grid_remove()
        _style_pages.sync(self, active)   # the picker or the active style's page

    def _style_card_header(self, block, title: str, description: str) -> None:
        """A style card's title with a one-line description under it (row 0 of the card), so a collapsed card says what it is."""
        head = ctk.CTkFrame(block, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 0))
        ctk.CTkLabel(head, text=title, font=ctk.CTkFont(size=14, weight="bold"), text_color=_TEXT, anchor="w").pack(anchor="w")
        ctk.CTkLabel(head, text=description, font=ctk.CTkFont(size=11), text_color=_MUTED, anchor="w", justify="left",
                     wraplength=640).pack(anchor="w", pady=(2, 0))

    def _build_pakmap_section(self, parent, *, row: int) -> None:
        """pakMap: continuous satellite-map videos from a one-row-per-event CSV.

        Same shape as the Overscaled block above and for the same reason: no second Generate button and no second
        voiceover importer. Turning the switch on sets self.generation_mode = "pakmap"; the SHARED Generate button
        (_on_primary_cta -> _on_generate, see _sync_primary_cta_pakmap) drives it. It is independent of the
        Visual Plan table (pakMap layers are not scenes with acquired assets); its own "plan" box shows what the
        compiler understood, row by row, before any rendering starts."""
        self._pakmap_csv_var = ctk.StringVar()
        self._pakmap_status_var = ctk.StringVar(value="")
        self._pakmap_enabled_var = ctk.BooleanVar(value=False)
        self._pakmap_channel_var = ctk.StringVar(value=str(self._settings.get("pakmap_channel_name", "") or ""))
        self._pakmap_sound_var = ctk.BooleanVar(value=bool(self._settings.get("pakmap_sound_design", True)))
        self._pakmap_auto_gfx_var = ctk.BooleanVar(value=bool(self._settings.get("pakmap_auto_templates", False)))
        self._pakmap_running = False
        self._pakmap_cancel = threading.Event()
        self._pakmap_base_dir: str = ""  # the folder the CSV was picked from: its media paths are relative to it
        self._pakmap_words = None  # (audio path, mtime, words) of the last transcription done for a plan check
        self._pakmap_checking = False
        self._pakmap_tracking = None

        block = ctk.CTkFrame(parent, fg_color=_CARD, corner_radius=10, border_width=1, border_color=_BORDER)
        block.grid(row=row, column=0, sticky="ew", pady=(0, 12))
        block.grid_columnconfigure(0, weight=1)
        self._pakmap_block = block

        self._style_card_header(block, "pakMap (satellite-map videos)",
                                "One continuous satellite-map camera with titles, markers, numbers and photo cards. "
                                "Load a CSV written by any AI with Copy the CSV prompt (below).")
        self._pakmap_switch = ctk.CTkSwitch(
            block, text="Use pakMap for this generation",
            variable=self._pakmap_enabled_var, onvalue=True, offvalue=False,
            font=ctk.CTkFont(size=12), command=self._on_pakmap_toggle,
        )
        self._pakmap_switch.grid(row=1, column=0, sticky="w", padx=16, pady=(12, 14))

        controls = ctk.CTkFrame(block, fg_color="transparent")
        controls.grid(row=2, column=0, sticky="ew", padx=16, pady=(8, 12))
        controls.grid_columnconfigure(0, weight=1)
        self._pakmap_controls = controls

        self._path_row(
            0, "CSV", self._pakmap_csv_var, self._browse_pakmap_csv,
            parent=controls, placeholder_text="Choose a pakMap script CSV (item_no, vo_anchor, layer_type, ...)",
        )
        name_row = ctk.CTkFrame(controls, fg_color="transparent")
        name_row.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        name_row.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(name_row, text="Channel name", font=ctk.CTkFont(size=11, weight="bold"), text_color=_MUTED, anchor="w").grid(
            row=0, column=0, sticky="w", padx=(0, 10))
        self._pakmap_channel_entry = ctk.CTkEntry(name_row, textvariable=self._pakmap_channel_var, height=32,
                                                  placeholder_text="Shown bottom right of the video (leave empty for none)")
        self._pakmap_channel_entry.grid(row=0, column=1, sticky="ew")
        self._pakmap_channel_var.trace_add("write", lambda *_: self._on_pakmap_channel_changed())

        # Same small secondary button as Hybrid's and StarMap's "Check plan".
        self._pakmap_check_btn = _make_button(controls, "Check plan", self._check_pakmap_plan, size="sm", width=110)
        self._pakmap_check_btn.grid(row=2, column=0, sticky="w", pady=(10, 0))
        self._pakmap_sound_switch = ctk.CTkSwitch(
            controls, text="pakMap sound design (effects + ambience)", variable=self._pakmap_sound_var,
            font=ctk.CTkFont(size=11), command=self._on_pakmap_sound_changed,
        )
        self._pakmap_sound_switch.grid(row=2, column=0, sticky="e", pady=(10, 0))
        self._pakmap_auto_gfx_switch = ctk.CTkSwitch(
            controls, text="Add graphics from the narration (shares, sizes, counts)", variable=self._pakmap_auto_gfx_var,
            font=ctk.CTkFont(size=11), command=self._on_pakmap_auto_gfx_changed,
        )
        self._pakmap_auto_gfx_switch.grid(row=3, column=0, sticky="w", pady=(8, 0))
        self._pakmap_hint_label = ctk.CTkLabel(
            controls,
            text="Uses the voiceover chosen on the Script page. Check plan reads the narration and shows where every layer "
                 "lands before anything is drawn; the main action button then renders the video.",
            font=ctk.CTkFont(size=11), text_color=_MUTED, anchor="w", wraplength=420, justify="left",
        )
        self._pakmap_hint_label.grid(row=4, column=0, sticky="w", pady=(6, 0))
        self._pakmap_plan_box = ctk.CTkTextbox(controls, height=220, font=ctk.CTkFont(family="Menlo", size=11), wrap="none")
        self._pakmap_plan_box.grid(row=5, column=0, sticky="ew", pady=(8, 0))
        self._pakmap_plan_box.configure(state="disabled")
        self._pakmap_status_label = ctk.CTkLabel(
            controls, textvariable=self._pakmap_status_var,
            font=ctk.CTkFont(size=11), text_color=_MUTED, anchor="w", wraplength=420, justify="left",
        )
        self._pakmap_status_label.grid(row=6, column=0, sticky="ew", pady=(6, 0))
        self._build_csv_prompt_bar(controls, style="pakmap", status_var=self._pakmap_status_var, row=7)
        controls.grid_remove()

    def _set_pakmap_plan_text(self, text: str) -> None:
        box = self._pakmap_plan_box
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.insert("1.0", text)
        box.configure(state="disabled")

    def _pakmap_deactivate(self) -> None:
        """Called when another style takes over (Overscaled/Exp Solar): pakMap steps aside, its CSV stays."""
        if not hasattr(self, "_pakmap_enabled_var"):
            return
        self._pakmap_enabled_var.set(False)
        self._pakmap_controls.grid_remove()
        if self.generation_mode == "pakmap":
            self.generation_mode = "normal"
        self._clear_pakmap_visual_plan()
        self._hybrid_deactivate()  # the styles are exclusive: whatever takes over from pakMap takes over from Hybrid too
        self._starmap_deactivate()  # ... and from StarMap

    def _on_pakmap_toggle(self) -> None:
        if self._pakmap_running:
            self._pakmap_enabled_var.set(True)
            messagebox.showinfo("Generation running", "Wait for the current generation to finish before switching style.")
            return
        if self._pakmap_enabled_var.get():
            self._hybrid_deactivate()
            self._pakmap_controls.grid()
            self.generation_mode = "pakmap"
            if hasattr(self, "_overscaled_enabled_var") and self._overscaled_enabled_var.get():
                self._overscaled_enabled_var.set(False)
                self._overscaled_controls.grid_remove()
            csv_now = self._pakmap_csv_var.get().strip()
            if csv_now and Path(csv_now).is_file():
                self._populate_pakmap_visual_plan(csv_now)
        else:
            self._pakmap_controls.grid_remove()
            self.generation_mode = "normal"
            self._clear_pakmap_visual_plan()
        self._sync_primary_cta()

    def _on_pakmap_channel_changed(self) -> None:
        name = self._pakmap_channel_var.get().strip()
        self._settings["pakmap_channel_name"] = name
        try:
            self._persist_global_settings()
        except Exception:
            pass
        self._save_pakmap_settings()

    def _on_pakmap_sound_changed(self) -> None:
        self._settings["pakmap_sound_design"] = bool(self._pakmap_sound_var.get())
        try:
            self._persist_global_settings()
        except Exception:
            pass
        self._save_pakmap_settings()

    def _on_pakmap_auto_gfx_changed(self) -> None:
        """When on, a number the narration states (60 percent, 9,984,670 square kilometres) gets the matching universal graphic
        (gfx_templates.auto_events), within a pacing budget; the CSV's own graphics are never touched."""
        self._settings["pakmap_auto_templates"] = bool(self._pakmap_auto_gfx_var.get())
        try:
            self._persist_global_settings()
        except Exception:
            pass

    def _save_pakmap_settings(self) -> None:
        if self._workspace is None:
            return
        try:
            self._workspace.set_pakmap_settings(channel_name=self._pakmap_channel_var.get().strip(), base_dir=self._pakmap_base_dir or None,
                                                sound_design=bool(self._pakmap_sound_var.get()))
        except OSError as exc:
            self._append_log(f"[PAKMAP] Could not save the channel name: {exc}\n")

    def _restore_pakmap_settings(self) -> None:
        saved = self._workspace.pakmap_settings() if self._workspace is not None else {}
        if "channel_name" in saved:
            self._pakmap_channel_var.set(str(saved.get("channel_name") or ""))
        else:  # a project that never chose one starts from the last name used
            self._pakmap_channel_var.set(str(self._settings.get("pakmap_channel_name", "") or ""))
        self._pakmap_sound_var.set(bool(saved["sound_design"]) if "sound_design" in saved else bool(self._settings.get("pakmap_sound_design", True)))
        self._pakmap_base_dir = str(saved.get("base_dir") or "")

    def _sound_failed_notice(self, tag: str, style: str, result) -> bool:
        """pakMap / Hybrid: sound design was on but is not in the video (the mix failed; the video has the narration only).
        Said in the log and in the finished-video dialog, never shown as a plain success. Returns True when it was said."""
        reason = getattr(result, "sound_failed", None)
        if not reason:
            return False
        self._append_log(f"[{tag}] WARNING: Video rendered, but sound design failed. The video contains narration only.\n[{tag}] Reason: {reason}\n")
        messagebox.showwarning(
            f"{style} video ready — without sound design",
            "Video rendered, but sound design failed. The video contains narration only.\n\n"
            f"Saved to:\n{result.output_path}\n\nReason: {reason}\n\nThe full message is in the log. Credits for the video description are saved next to it ('… - credits.txt').",
        )
        return True

    def _pakmap_watermark(self) -> "dict | None":
        name = self._pakmap_channel_var.get().strip()
        return {"text": name} if name else None

    # ---------- Hybrid Map (third style: map + footage, planned by the Hybrid Director) ----------

    def _build_hybrid_section(self, parent, *, row: int) -> None:
        """Hybrid Map: the plan (beats of MAP / FOOTAGE / MAP+FOOTAGE) is the editable source of truth. The SHARED Generate button
        drives it (see _sync_primary_cta_hybrid). Footage is rows of the EXISTING Visual Plan table, so replacing, retrying and
        skipping a clip is done there; the map beats stay in this block's plan view."""
        self._hybrid_enabled_var = ctk.BooleanVar(value=False)
        self._hybrid_sound_var = ctk.BooleanVar(value=bool(self._settings.get("pakmap_sound_design", True)))
        self._hybrid_auto_gfx_var = ctk.BooleanVar(value=bool(self._settings.get("hybrid_auto_templates", False)))
        self._hybrid_explainer_var = ctk.BooleanVar(value=bool(self._settings.get("explainer_style", False)))   # opt-in Explainer look: off unless the user turns it on
        self._hybrid_status_var = ctk.StringVar(value="")
        self._hybrid_file_var = ctk.StringVar(value="")     # the CSV or plan file the plan came from (shown like pakMap's CSV row)
        self._hybrid_running = False
        self._hybrid_busy = False
        self._hybrid_pending_csv = None   # a CSV chosen before the voiceover existed; loads once a voiceover is set
        self._hybrid_cancel = threading.Event()
        self._hybrid_plan = None
        self._hybrid_report = None
        self._hybrid_tracking = None
        self._hybrid_run_manager = None

        block = ctk.CTkFrame(parent, fg_color=_CARD, corner_radius=10, border_width=1, border_color=_BORDER)
        block.grid(row=row, column=0, sticky="ew", pady=(0, 12))
        block.grid_columnconfigure(0, weight=1)
        self._hybrid_block = block
        self._style_card_header(block, "Hybrid Map (map + footage)",
                                "The map explains where, full-screen footage shows what it is like. Load a beat CSV written by any AI "
                                "with Copy the CSV prompt, or let the app write the plan with AI.")
        self._hybrid_switch = ctk.CTkSwitch(
            block, text="Use Hybrid Map for this project", variable=self._hybrid_enabled_var, command=self._on_hybrid_toggle,
            font=ctk.CTkFont(size=12), text_color=_TEXT,
        )
        self._hybrid_switch.grid(row=1, column=0, sticky="w", padx=16, pady=(12, 14))
        controls = ctk.CTkFrame(block, fg_color="transparent")
        controls.grid(row=2, column=0, sticky="ew", padx=16, pady=(8, 12))
        controls.grid_columnconfigure(0, weight=1)
        self._hybrid_controls = controls

        # Top to bottom: where you are (4 steps), what is happening now (progress), what to do (two big choices), the plan as a timeline,
        # what needs attention, and the written details. The technical actions sit in one quiet row.
        self._hybrid_build_steps(controls, 0)
        self._hybrid_build_progress(controls, 1)

        actions = ctk.CTkFrame(controls, fg_color="transparent")
        actions.grid(row=2, column=0, sticky="ew", pady=(12, 0))
        # Shared button roles (ui.widgets): one primary action, the rest secondary, all on the large control height.
        self._hybrid_load_btn = _make_button(actions, "Load beat CSV…", self._hybrid_browse_file, variant="primary", size="lg", width=150)
        self._hybrid_load_btn.grid(row=0, column=0, padx=(0, 8))
        self._hybrid_plan_btn = _make_button(actions, "Write plan with AI", self._hybrid_plan_with_ai, size="lg", width=150)
        self._hybrid_plan_btn.grid(row=0, column=1, padx=(0, 8))
        _make_button(actions, "Copy the CSV prompt", self._hybrid_copy_prompt, size="lg", width=150).grid(row=0, column=2, padx=(0, 8))
        self._hybrid_copy_graphics_btn = _make_button(actions, "Copy graphics prompt", self._hybrid_copy_graphics_prompt, size="lg", width=170)
        self._hybrid_copy_graphics_btn.grid(row=0, column=3, padx=(0, 16))
        ctk.CTkSwitch(actions, text="Add graphics from the narration (shares, sizes, counts)", variable=self._hybrid_auto_gfx_var, command=self._on_hybrid_auto_gfx_changed,
                      font=ctk.CTkFont(size=11)).grid(row=0, column=4, sticky="w")
        self._build_csv_prompt_script_box(actions, row=1, columnspan=5)
        ctk.CTkSwitch(actions, text="Explainer look (board clips, narrator, captions)", variable=self._hybrid_explainer_var, command=self._on_hybrid_explainer_changed,
                      font=ctk.CTkFont(size=11)).grid(row=2, column=0, columnspan=3, sticky="w", pady=(8, 0))
        self._hybrid_explainer_btn = _make_button(actions, "Direct with Explainer", self._hybrid_explainer_direct, size="lg", width=170)
        self._hybrid_explainer_btn.grid(row=2, column=3, columnspan=2, sticky="w", pady=(8, 0))
        self._hybrid_explainer_btn.configure(state="normal" if self._hybrid_explainer_var.get() else "disabled")
        from explainer.ui_options import install as _install_explainer_options  # explainer/ui_options.py
        _install_explainer_options(self, actions)
        ctk.CTkLabel(
            controls, text="Load beat CSV: your own plan, written by any AI with the CSV prompt.   Write plan with AI: the app plans it from your narration.",
            font=ctk.CTkFont(size=11), text_color=_MUTED, anchor="w", wraplength=520, justify="left",
        ).grid(row=3, column=0, sticky="w", pady=(6, 0))

        self._path_row(
            4, "Loaded file", self._hybrid_file_var, self._hybrid_browse_file,
            parent=controls, placeholder_text="Nothing loaded yet: click Load beat CSV",
        )
        name_row = ctk.CTkFrame(controls, fg_color="transparent")
        name_row.grid(row=5, column=0, sticky="ew", pady=(10, 0))
        name_row.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(name_row, text="Channel name", font=ctk.CTkFont(size=11, weight="bold"), text_color=_MUTED, anchor="w").grid(
            row=0, column=0, sticky="w", padx=(0, 10))
        ctk.CTkEntry(name_row, textvariable=self._pakmap_channel_var, height=32,
                     placeholder_text="Shown bottom right of the video (leave empty for none)").grid(row=0, column=1, sticky="ew")   # the same setting as pakMap's
        from ui import hybrid_host_section as _hyhost   # ui/hybrid_host_section.py: the optional host (hybrid_host.py)
        _hyhost.install(self, name_row, row=1)

        more = ctk.CTkFrame(controls, fg_color="transparent")
        more.grid(row=6, column=0, sticky="ew", pady=(10, 0))
        more.grid_columnconfigure(3, weight=1)

        def _small(text, command, col):
            b = _make_button(more, text, command, size="sm", width=96)
            b.grid(row=0, column=col, padx=(0, 6))
            return b

        self._hybrid_check_btn = _small("Check plan", self._hybrid_check_plan, 0)
        self._hybrid_repair_btn = _small("Fix errors", self._hybrid_repair_errors, 1)
        self._hybrid_open_btn = _small("Edit in spreadsheet", self._hybrid_open_plan_file, 2)
        ctk.CTkSwitch(more, text="Sound effects + ambience", variable=self._hybrid_sound_var, command=self._save_hybrid_settings,
                      font=ctk.CTkFont(size=11)).grid(row=0, column=3, sticky="e")
        # optional 3D view (owner, 2026-12-02): tilted terrain on mountain/coast beats, OSM 3D buildings on city close-ups
        self._hybrid_view_3d_var = ctk.BooleanVar(value=bool(self._settings.get("hybrid_view_3d", False)))
        ctk.CTkSwitch(more, text="3D view (tilted terrain, city buildings)", variable=self._hybrid_view_3d_var,
                      command=lambda: self._persist_setting("hybrid_view_3d", bool(self._hybrid_view_3d_var.get())),
                      font=ctk.CTkFont(size=11)).grid(row=1, column=3, sticky="e", pady=(6, 0))

        self._hybrid_timeline = tk.Canvas(controls, height=54, highlightthickness=0, bd=0, bg=_CARD)
        self._hybrid_timeline.grid(row=7, column=0, sticky="ew", pady=(14, 0))
        self._hybrid_timeline.bind("<Configure>", lambda _e: self._hybrid_draw_timeline())
        self._hybrid_timeline.bind("<Button-1>", self._hybrid_timeline_click)
        self._hybrid_selected_beat = None
        self._hybrid_beat_label = ctk.CTkLabel(controls, text="", font=ctk.CTkFont(size=11), text_color=_MUTED, anchor="w", wraplength=520, justify="left")
        self._hybrid_beat_label.grid(row=8, column=0, sticky="ew", pady=(4, 0))
        self._hybrid_chips = ctk.CTkFrame(controls, fg_color="transparent")
        self._hybrid_chips.grid(row=9, column=0, sticky="ew", pady=(6, 0))
        self._hybrid_plan_box = ctk.CTkTextbox(controls, height=170, font=ctk.CTkFont(family="Menlo", size=11), wrap="none")
        self._hybrid_plan_box.grid(row=10, column=0, sticky="ew", pady=(8, 0))
        self._hybrid_plan_box.configure(state="disabled")
        ctk.CTkLabel(controls, textvariable=self._hybrid_status_var, font=ctk.CTkFont(size=11), text_color=_MUTED, anchor="w", wraplength=520,
                     justify="left").grid(row=11, column=0, sticky="ew", pady=(6, 0))
        controls.grid_remove()

    def _on_hybrid_auto_gfx_changed(self) -> None:
        """Same as pakMap's switch: a number the narration states gets the matching universal graphic when the video is rendered (never over footage)."""
        self._settings["hybrid_auto_templates"] = bool(self._hybrid_auto_gfx_var.get())
        try:
            self._persist_global_settings()
        except Exception:
            pass
        if self._workspace is not None:
            try:
                self._workspace.set_hybrid_settings(auto_graphics=bool(self._hybrid_auto_gfx_var.get()))
            except OSError as exc:
                self._append_log(f"[HYBRID] Could not remember the graphics switch for this project: {exc}\n")

    def _on_hybrid_explainer_changed(self) -> None:
        """Opt-in Explainer look (off by default): it only enables 'Direct with Explainer'. Nothing about the current plan or the render changes until that button is used."""
        on = bool(self._hybrid_explainer_var.get())
        self._settings["explainer_style"] = on
        try:
            self._persist_global_settings()
        except Exception:
            pass
        self._hybrid_explainer_btn.configure(state="normal" if on else "disabled")

    def _hybrid_explainer_direct(self) -> None:
        """Voiceover + script -> the Explainer director -> a Hybrid plan, installed through the same path as 'Write plan with AI'. Any failure keeps the current plan."""
        if self._hybrid_running or self._hybrid_busy or not self._hybrid_explainer_var.get():
            return
        if not self._require_workspace("direct a Hybrid plan with the Explainer look"):
            return
        voiceover_path = self._current_voiceover_path()
        if voiceover_path is None:
            messagebox.showinfo("Direct with Explainer", "Select or import a voiceover first: the plan is made from the narration's real timing.")
            return
        script = self._vo_script_text()
        whisper_model = self.model_var.get().strip() or "base"
        whisper_state_dir = getattr(self._workspace, "state_dir", None)
        work_dir = str(self._workspace.hybrid_dir)
        csv_text = ""
        csv_path = self._hybrid_file_var.get().strip()
        if csv_path.lower().endswith(".csv"):   # the CSV loaded in the Hybrid panel
            try:
                csv_text = Path(csv_path).read_text(encoding="utf-8-sig")
            except OSError:
                csv_text = ""
        if not csv_text:   # the project's scene CSV, kept in its folder: a plan made earlier shows in the file field instead, and the CSV was silently left out
            from explainer.ui_options import kept_scene_csv
            csv_text = kept_scene_csv(self)
        self._hybrid_busy = True
        self._hybrid_explainer_btn.configure(state="disabled", text="Directing…")
        self._append_log("[HYBRID] Directing with the Explainer look…\n")
        work = self._hybrid_progress_start("Directing the Explainer look", "Listening to the narration first (the first time can take a few minutes).")

        def post(fn) -> None:
            self.after(0, fn)

        def worker() -> None:
            try:
                from explainer.integration import direct_plan, full_look
                from pakmap.app_integration import voiceover_duration

                words = self._pakmap_get_words(voiceover_path, whisper_model, whisper_state_dir, lambda m: post(lambda: self._append_log(m + "\n")))
                dur = voiceover_duration(voiceover_path)
                hints = None
                if csv_text:   # a loaded CSV guides the footage and the places; a CSV that cannot be read never stops the Explainer plan
                    try:
                        from explainer import csv_hints

                        hints = csv_hints.read(csv_text, words, dur)
                    except BaseException as exc:
                        post(lambda e=exc: self._append_log(f"[HYBRID] The loaded CSV could not guide the Explainer ({str(e)[:200]}); directing from the narration alone.\n"))
                out = direct_plan(words, script or None, full_look(self._settings), work_dir=work_dir, duration=dur, places=(hints or {}).get("places") or (), scene_notes=(hints or {}).get("scene_notes") or (),
                                  log=lambda m: post(lambda: self._append_log(f"[HYBRID] {m}\n")))
                if hints and out.get("plan"):
                    for m in csv_hints.apply(out["plan"], hints):
                        post(lambda m=m: self._append_log(f"[HYBRID] {m}\n"))
                post(lambda: finish(out, None))
            except BaseException as exc:  # incl. SystemExit: the panel must never be left busy
                post(lambda e=exc: finish(None, e))

        def finish(out, exc) -> None:
            if work != self._hybrid_work_id:
                return   # stopped by the user: a late answer is ignored
            self._hybrid_busy = False
            self._hybrid_explainer_btn.configure(state="normal" if self._hybrid_explainer_var.get() else "disabled", text="Direct with Explainer")
            if exc is not None or out.get("plan") is None:
                why = str(exc) if exc is not None else "; ".join(out.get("problems") or ["no plan"])
                self._append_log(f"[HYBRID] The Explainer director could not make a plan: {why}. Your current plan is unchanged.\n")
                self._hybrid_progress_done(work, "The Explainer plan could not be made; your current plan is unchanged.")
                messagebox.showerror("Direct with Explainer", f"The plan could not be made. Your current plan is unchanged.\n\n{why[:600]}")
                return
            try:
                from hybrid.plan import HybridPlan

                plan = HybridPlan.from_dict(out["plan"])
            except Exception as exc2:      # a plan the Hybrid model cannot read: close the progress card, say so, keep the current plan
                self._append_log(f"[HYBRID] The Explainer plan could not be read: {exc2}. Your current plan is unchanged.\n")
                self._hybrid_progress_done(work, "The Explainer plan could not be read; your current plan is unchanged.")
                messagebox.showerror("Direct with Explainer", f"The plan could not be read. Your current plan is unchanged.\n\n{str(exc2)[:600]}")
                return
            self._hybrid_progress_done(work)
            self._hybrid_set_plan(plan, None)
            for w in out.get("warnings") or []:
                self._append_log(f"[HYBRID] {w}\n")
            self._hybrid_status_var.set(f"Explainer plan ready: {len(plan.beats)} beats. Check the plan, then get the scenes and render as usual.")
            from explainer.ui_options import status_after_plan  # explainer/ui_options.py
            status_after_plan(self, plan)
            self._append_log(f"[HYBRID] Explainer plan ready ({len(plan.beats)} beats).\n")

        threading.Thread(target=worker, daemon=True).start()

    def _set_hybrid_text(self, text: str) -> None:
        box = self._hybrid_plan_box
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.insert("1.0", text)
        box.configure(state="disabled")

    # ---- Hybrid panel: steps, progress, timeline, attention chips -------------------------------------------------------------------

    # Theme status tokens (readable in light and dark mode); beat colours below stay a fixed category palette.
    # Properties, not values: _sync_palette_from_theme swaps the module colours on a live theme switch.
    _HY_DONE = property(lambda self: _SUCCESS)
    _HY_NOW = property(lambda self: _ACCENT)
    _HY_WARN = property(lambda self: _WARNING)
    _HY_ERR = property(lambda self: _DANGER)
    _HY_BEAT = {"map": "#3B6EA8", "map_footage": "#2E8F8A", "footage": "#B8743A"}

    def _hybrid_build_steps(self, parent, row: int) -> None:
        strip = ctk.CTkFrame(parent, fg_color="transparent")
        strip.grid(row=row, column=0, sticky="ew")
        self._hybrid_step_labels = []
        for k, name in enumerate(("Narration", "Plan", "Pictures", "Render")):
            lab = ctk.CTkLabel(strip, text=f"{k + 1}  {name}", font=ctk.CTkFont(size=12, weight="bold"), corner_radius=12, height=26, padx=12,
                               fg_color=_BORDER, text_color=_MUTED)
            lab.grid(row=0, column=k, padx=(0, 6))
            self._hybrid_step_labels.append(lab)

    def _hybrid_refresh_steps(self) -> None:
        """Which of the four steps is done, which is next, and the one thing to do now."""
        try:
            from ui import hybrid_host_section as _hyhost
            _hyhost.refresh(self)
        except Exception:
            pass
        if not hasattr(self, "_hybrid_step_labels"):
            return
        has_vo = self._current_voiceover_path() is not None if self._workspace is not None else False
        plan = getattr(self, "_hybrid_plan", None)
        busy = bool(getattr(self, "_hybrid_busy", False) or getattr(self, "_hybrid_running", False))
        pictures_done = False
        if plan is not None:
            need = [r for r in getattr(self, "_scene_rows", []) if getattr(self, "_scene_rows_owner", None) == "hybrid"]
            if not need:
                pictures_done = True
            else:
                try:
                    pictures_done = all(str(self._row_status_from_result(r)).lower() in ("ready", "done", "complete", "completed", "ok", "skipped") for r in need)
                except Exception:
                    pictures_done = False
        done = [has_vo, plan is not None, pictures_done, False]
        now = next((k for k, d in enumerate(done) if not d), 3)
        for k, lab in enumerate(self._hybrid_step_labels):
            name = ("Narration", "Plan", "Pictures", "Render")[k]
            if done[k]:
                lab.configure(text=f"\u2713  {name}", fg_color=self._HY_DONE, text_color="#0B1F16")
            elif k == now:
                lab.configure(text=f"{k + 1}  {name}" + ("  \u2026" if busy else ""), fg_color=self._HY_NOW, text_color="#FFFFFF")
            else:
                lab.configure(text=f"{k + 1}  {name}", fg_color=_BORDER, text_color=_MUTED)

    def _hybrid_build_progress(self, parent, row: int) -> None:
        card = ctk.CTkFrame(parent, fg_color=_CARD_HOVER, corner_radius=8, border_width=1, border_color=_ACCENT)
        card.grid(row=row, column=0, sticky="ew", pady=(12, 0))
        card.grid_columnconfigure(0, weight=1)
        self._hybrid_progress_title = ctk.CTkLabel(card, text="", font=ctk.CTkFont(size=13, weight="bold"), text_color=_TEXT, anchor="w")
        self._hybrid_progress_title.grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 0))
        self._hybrid_progress_detail = ctk.CTkLabel(card, text="", font=ctk.CTkFont(size=11), text_color=_MUTED, anchor="w", wraplength=480, justify="left")
        self._hybrid_progress_detail.grid(row=1, column=0, sticky="ew", padx=14, pady=(2, 0))
        self._hybrid_progress_bar = ctk.CTkProgressBar(card, height=8, progress_color=_ACCENT)
        self._hybrid_progress_bar.grid(row=2, column=0, sticky="ew", padx=14, pady=(8, 0))
        self._hybrid_progress_time = ctk.CTkLabel(card, text="", font=ctk.CTkFont(size=11), text_color=_MUTED, anchor="w")
        self._hybrid_progress_time.grid(row=3, column=0, sticky="w", padx=14, pady=(4, 10))
        self._hybrid_progress_stop = ctk.CTkButton(card, text="Stop", width=70, height=26, corner_radius=4, fg_color="transparent", border_width=1,
                                                   border_color=_BORDER, text_color=_MUTED, hover_color=_ACCENT_SEL, font=ctk.CTkFont(size=11),
                                                   command=self._hybrid_stop_work)
        self._hybrid_progress_stop.grid(row=3, column=0, sticky="e", padx=14, pady=(4, 10))
        card.grid_remove()
        self._hybrid_progress_card = card
        self._hybrid_work_id = 0
        self._hybrid_work_started = 0.0
        self._hybrid_work_last = 0.0

    def _hybrid_progress_start(self, title: str, detail: str = "") -> int:
        """Show the progress card for a piece of work. Returns an id; results that arrive for an older id are ignored (Stop)."""
        import time as _time

        self._hybrid_work_id += 1
        self._hybrid_work_started = self._hybrid_work_last = _time.time()
        self._hybrid_progress_title.configure(text=title)
        self._hybrid_progress_detail.configure(text=detail)
        self._hybrid_progress_bar.configure(mode="indeterminate")
        self._hybrid_progress_bar.start()
        self._hybrid_progress_stop.configure(state="normal", text="Stop")
        self._hybrid_progress_card.grid()
        self.stage_var.set("PLANNING")
        self.hint_var.set(f"{title} Watch the progress on the Visual Director page.")
        self._set_generate_btn(state="disabled", text="Working…")
        self._set_scenes_empty_text()
        self._hybrid_refresh_steps()
        self._hybrid_tick(self._hybrid_work_id)
        return self._hybrid_work_id

    def _hybrid_progress_update(self, detail: str, work_id: int, fraction: "float | None" = None) -> None:
        import time as _time

        if work_id != self._hybrid_work_id:
            return
        self._hybrid_work_last = _time.time()
        self._hybrid_progress_detail.configure(text=detail)
        if fraction is not None:
            self._hybrid_progress_bar.stop()
            self._hybrid_progress_bar.configure(mode="determinate")
            self._hybrid_progress_bar.set(max(0.02, min(1.0, fraction)))

    def _hybrid_progress_done(self, work_id: int, text: str = "") -> None:
        if work_id != self._hybrid_work_id:
            return
        self._hybrid_work_id += 1
        try:
            self._hybrid_progress_bar.stop()
        except Exception:
            pass
        self._hybrid_progress_card.grid_remove()
        if text:
            self._hybrid_status_var.set(text)
        self._set_scenes_empty_text()
        self._sync_primary_cta()
        self._hybrid_refresh_steps()

    def _hybrid_tick(self, work_id: int) -> None:
        import time as _time

        if work_id != self._hybrid_work_id:
            return
        now = _time.time()
        secs = int(now - self._hybrid_work_started)
        quiet = int(now - self._hybrid_work_last)
        note = "   Still working: a long step can take a minute or two." if quiet >= 20 else ""
        self._hybrid_progress_time.configure(text=f"{secs // 60}:{secs % 60:02d} elapsed{note}")
        self.after(1000, lambda: self._hybrid_tick(work_id))

    def _hybrid_stop_work(self) -> None:
        """Stop waiting for the plan or import now. What the AI already finished is saved with the project; a late answer is ignored."""
        self._hybrid_busy = False
        self._hybrid_plan_btn.configure(state="normal", text="Write plan with AI")
        explainer_btn = getattr(self, "_hybrid_explainer_btn", None)     # the Explainer button is reset the same way; its late answer is ignored by the work id below
        if explainer_btn is not None:
            explainer_btn.configure(state="normal" if self._hybrid_explainer_var.get() else "disabled", text="Direct with Explainer")
        self._hybrid_progress_done(self._hybrid_work_id, "Stopped. Chapters already planned are saved, so planning again continues from there.")
        self._append_log("[HYBRID] Stopped by the user.\n")

    @staticmethod
    def _hybrid_friendly(message: str) -> "tuple[str, float | None]":
        """A technical progress line -> plain words, plus how far along it is when the line says so."""
        import re as _re

        text = message.replace("Hybrid Director: ", "").strip()
        m = _re.search(r"chapter (\d+)/(\d+)", text)
        frac = (int(m.group(1)) - 1) / max(1, int(m.group(2))) if m else None
        if m:
            text = f"Planning part {m.group(1)} of {m.group(2)} of the story. " + text.split("),")[-1].strip().rstrip("\u2026").strip().capitalize()
        elif text.lower().startswith("planning the beats"):
            text = "Planning where the story is on the map and where in footage."
        elif "redoing" in text:
            text = "Improving the beats that were weak. " + text
        return text, frac

    def _set_scenes_empty_text(self) -> None:
        """The Visuals page's empty message, in the words of the style in use."""
        label = getattr(self, "_scenes_empty_label", None)
        if label is None:
            return
        if getattr(self, "generation_mode", "") == "weather":
            label.configure(text="\u25A6\n\nNo footage yet\nOn the Visual Director page, load your Weather plan and click Check plan.\nEvery full-screen clip then appears here, ready to replace or retry.")
            return
        if getattr(self, "generation_mode", "") == "whatif":
            label.configure(text="\u25A6\n\nNo pictures yet\nOn the Visual Director page, click Plan the shots.\nEvery picture and clip then appears here, ready to replace or retry.")
            return
        if getattr(self, "generation_mode", "") == "starmap":
            label.configure(text="\u25A6\n\nNo pictures yet\nOn the Visual Director page, load your StarMap beat CSV.\nEvery photo card and footage clip then appears here, ready to replace or retry.")
        elif getattr(self, "generation_mode", "") != "hybrid":
            label.configure(text="\u25A6\n\nNo scenes yet\nAnalyze a script or import a visual-plan CSV on the Script page,\nand every scene appears here with its visual and status.")
        elif getattr(self, "_hybrid_busy", False):
            label.configure(text="\u25A6\n\nPlanning your Hybrid video\u2026\nThe progress is on the Visual Director page.\nThe footage and photo cards appear here when the plan is ready.")
        else:
            label.configure(text="\u25A6\n\nNo pictures yet\nOn the Visual Director page, load your beat CSV (or write a plan with AI).\nEvery photo card and footage clip then appears here, ready to replace or retry.")

    def _hybrid_copy_prompt(self) -> None:
        """Copy the beat-CSV prompt (with the script in it): paste it into any AI and load the CSV it gives back."""
        self._copy_csv_prompt("hybrid", self._hybrid_status_var, graphics=False)

    def _hybrid_copy_graphics_prompt(self) -> None:
        """Copy the beat-CSV prompt with the universal graphics (template list and example row) and the script in it."""
        self._copy_csv_prompt("hybrid", self._hybrid_status_var, graphics=True)

    # ---- "Copy the CSV prompt" and the script, in every style's panel ----------------------------------------------------
    # Every style that loads a CSV has the same button: it copies that style's prompt (app_csv_prompts.py) with the
    # project's script already in it. The script box under it IS the Script page's script (one script per project): typing
    # in any of them updates the others and is saved with the project.

    def _save_main_script_soon(self) -> None:
        if getattr(self, "_script_save_job", None):
            try:
                self.after_cancel(self._script_save_job)
            except Exception:
                pass
        self._script_save_job = self.after(800, self._save_main_script_now)

    def _save_main_script_now(self) -> None:
        """The Script page's text into the project's script file (only when it changed; an empty box never erases a saved script)."""
        self._script_save_job = None
        box, ws = getattr(self, "script_box", None), self._workspace
        if box is None or ws is None:
            return
        text = box.get("1.0", "end").strip()
        try:
            saved = ws.script_path.read_text(encoding="utf-8").strip() if ws.script_path.is_file() else ""
            if text and text != saved:
                ws.save_script(text)
        except OSError:
            pass

    def _main_script_text(self) -> str:
        box = getattr(self, "script_box", None)
        text = box.get("1.0", "end").strip() if box is not None else ""
        if text and callable(getattr(self, "_save_main_script_now", None)):
            self._save_main_script_now()          # every style reads the script here (Plan, Generate): it is kept with the project
        if not text and self._workspace is not None:
            try:
                if self._workspace.script_path.is_file():
                    text = self._workspace.script_path.read_text(encoding="utf-8").strip()
            except OSError:
                pass
        return text

    def _refresh_csv_prompt_script_boxes(self) -> None:
        """Show the project's script in every style panel's script box (the one being typed in is left alone)."""
        text = self._main_script_text()
        focused = self.focus_get() if hasattr(self, "focus_get") else None
        for box in getattr(self, "_csv_prompt_script_boxes", []):
            try:
                if getattr(box, "_textbox", None) is focused and box.get("1.0", "end").strip() != getattr(box, "_csv_synced", None):
                    continue   # being typed in right now: never overwrite the user's typing
                if box.get("1.0", "end").strip() != text:
                    box.delete("1.0", "end")
                    box.insert("1.0", text)
                box._csv_synced = text
            except Exception:
                pass

    def _on_csv_prompt_script_edited(self, box) -> None:
        """A script typed or pasted into a style panel becomes the project's script (the Script page shows it too). A box the
        user did not edit is only out of date, and is refreshed instead: it never overwrites a newer script."""
        text = box.get("1.0", "end").strip()
        if text == getattr(box, "_csv_synced", None):
            self._refresh_csv_prompt_script_boxes()
            return
        main = getattr(self, "script_box", None)
        current = main.get("1.0", "end").strip() if main is not None else ""
        box._csv_synced = text
        if text == current:
            return
        if main is not None:
            main.delete("1.0", "end")
            main.insert("1.0", text)
            self._sync_script_watermark()
        if self._workspace is not None and text:
            try:
                self._workspace.save_script(text)
            except OSError:
                pass
        self._refresh_csv_prompt_script_boxes()

    def _build_csv_prompt_script_box(self, parent, *, row: int, column: int = 0, columnspan: int = 1, pady=(8, 0)):
        wrap = ctk.CTkFrame(parent, fg_color="transparent")
        wrap.grid(row=row, column=column, columnspan=columnspan, sticky="ew", pady=pady)
        wrap.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(wrap, text="Your script (it goes into the copied prompt)", font=ctk.CTkFont(size=11, weight="bold"),
                     text_color=_MUTED, anchor="w").grid(row=0, column=0, sticky="w")
        box = ctk.CTkTextbox(wrap, height=84, wrap="word", font=ctk.CTkFont(size=11), border_width=1, border_color=_BORDER)
        box.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        box.insert("1.0", self._main_script_text())
        box._csv_synced = self._main_script_text()
        box.bind("<FocusOut>", lambda _e, b=box: self._on_csv_prompt_script_edited(b))
        if not hasattr(self, "_csv_prompt_script_boxes"):
            self._csv_prompt_script_boxes = []
        self._csv_prompt_script_boxes.append(box)
        return box

    def _build_csv_prompt_bar(self, parent, *, style: str, status_var, row: int, column: int = 0, columnspan: int = 1,
                              padx=0, pady=(10, 0)):
        """The button and the script box, for a style panel that does not have the button yet."""
        bar = ctk.CTkFrame(parent, fg_color="transparent")
        bar.grid(row=row, column=column, columnspan=columnspan, sticky="ew", padx=padx, pady=pady)
        bar.grid_columnconfigure(1, weight=1)
        # Same button as Hybrid's and StarMap's "Copy the CSV prompt" (secondary, large).
        _make_button(bar, "Copy the CSV prompt", lambda: self._copy_csv_prompt(style, status_var),
                     size="lg", width=150).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(bar, text="Paste it into any AI, then load the CSV it writes.", font=ctk.CTkFont(size=11), text_color=_MUTED,
                     anchor="w").grid(row=0, column=1, sticky="w", padx=(10, 0))
        self._build_csv_prompt_script_box(bar, row=1, columnspan=2)
        return bar

    def _build_enoch_template_bar(self, parent, *, row: int) -> None:
        """Enoch Template only: the two prompts that come before the CSV prompt (research -> claims ledger, script -> script
        map). Text to paste into any AI; the app sends nothing anywhere."""
        bar = ctk.CTkFrame(parent, fg_color="transparent")
        bar.grid(row=row, column=0, sticky="ew", padx=12, pady=(0, 12))
        bar.grid_columnconfigure(2, weight=1)
        for col, (label, kind) in enumerate((("Copy research prompt", "research"), ("Copy script prompt", "script"))):
            _make_button(bar, label, lambda k=kind: self._copy_enoch_template_prompt(k), width=150).grid(
                row=0, column=col, sticky="w", padx=(0, 8))
        ctk.CTkLabel(bar, text="Save the AI's answers as claims.json and script_map.json in the project's state/enoch_template folder.",
                     font=ctk.CTkFont(size=11), text_color=_MUTED, anchor="w", justify="left", wraplength=360).grid(
            row=1, column=0, columnspan=3, sticky="ew", pady=(4, 0))
        self._enoch_template_bar = bar
        bar.grid_remove()

    def _copy_enoch_template_prompt(self, kind: str) -> None:
        from ancient_texts import integration as _enoch
        from ancient_texts.prompts import research_prompt, script_prompt
        from ancient_texts.subjects import pack_for_style

        ws = self._workspace
        try:
            if kind == "research":
                topic = str((ws.read_meta() or {}).get("name") or "") if ws is not None else ""
                text = research_prompt(topic, pack_for_style("enoch_template"))
            else:
                ledger = ""
                if ws is not None and (_enoch.state_dir(ws) / "claims.json").is_file():
                    ledger = (_enoch.state_dir(ws) / "claims.json").read_text(encoding="utf-8")
                text = script_prompt(ledger)
        except OSError as exc:
            messagebox.showerror("Copy prompt", f"The prompt file could not be read: {exc}")
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        where = str(_enoch.state_dir(ws)) if ws is not None else "state/enoch_template"
        self.status_var.set(f"Enoch Template {kind} prompt copied. Paste it into any AI; save its answer in {where}.")

    def _copy_starmap_doctor_prompt(self) -> None:
        """StarMap: the script doctor prompt (retention: hook, open loop, re-hooks, payoff; titles; thumbnail text) with the
        script and the app's own check of it -- for BEFORE the voiceover is recorded."""
        from starmap.prompt import doctor_prompt
        from starmap.script_check import check_script

        script = self._main_script_text()
        if not script:
            self._starmap_status_var.set("Paste your script in the script box first: the doctor prompt checks and rewrites it.")
            return
        try:
            text = doctor_prompt(script)
        except OSError as exc:
            messagebox.showerror("Script doctor prompt", f"The prompt file could not be read: {exc}")
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        rep = check_script(script)
        self._starmap_status_var.set(f"Script score {rep.score}/100. Doctor prompt copied: paste it into any AI, record the voiceover from "
                                     "the script it returns, then copy the CSV prompt." + (f" First fix: {rep.findings[0]}" if rep.findings else ""))

    def _copy_csv_prompt(self, style: str, status_var=None, graphics: Optional[bool] = None) -> None:
        """Copy a style's CSV prompt with the project's script in it (Overscaled copies Exp Solar's when that look is chosen)."""
        from app_csv_prompts import STYLE_NAMES, build_prompt

        for box in getattr(self, "_csv_prompt_script_boxes", []):
            try:
                if box.get("1.0", "end").strip() != getattr(box, "_csv_synced", None):
                    self._on_csv_prompt_script_edited(box)   # typed in but not yet left: the button click must not lose it
                    break
            except Exception:
                pass
        if style == "overscaled" and getattr(self, "_overscaled_style_preset_id", "overscaled") == "exp_solar":
            style = "exp_solar"
        if style == "normal" and _enoch_template_active(self):
            style = "enoch_template"
        script = self._main_script_text()
        if style == "hybrid" and getattr(self, "generation_mode", "") == "hybrid":
            from ui import hometown_section as _ht   # Hometown Countdown (ui/hometown_section.py): its own rules on top of the Hybrid beat prompt
            if _ht.is_active(self):
                _ht.copy_prompt(self, status_var, graphics=graphics)
                return
        if style == "normal":
            from ui import story_motion_section as _story
            if _story.is_active(self):   # Story Motion's dense prompt: this is its one "Copy the CSV prompt" button
                text = _story.prompt_text()
                if script:
                    text = text.replace("<paste the full script here>", script)
                self.clipboard_clear()
                self.clipboard_append(text)
                (status_var or self.status_var).set("Story Motion prompt copied" + (" with your script" if script else "")
                                                    + ". Paste it into any AI, save the reply as a .csv, then load it above.")
                return
        try:
            text = build_prompt(style, script)
            if graphics is None:
                graphics = bool(getattr(self, "_settings", {}).get("doc_style", False))
            if graphics:
                text = build_prompt(style, script, graphics=True)   # the graphics switch is on: pakMap and Hybrid get the longer prompt with the template list
        except OSError as exc:
            messagebox.showerror("Copy the CSV prompt", f"The prompt file could not be read: {exc}")
            return
        try:   # learned, style-scoped guidance (only when an approved package exists; the user sees it before it is added)
            from learning.guidance import offer_guidance as _lrn
            text = _lrn(self, text, style)
        except Exception:
            pass
        self.clipboard_clear()
        self.clipboard_append(text)
        name = STYLE_NAMES.get(style, style)
        name = f"{name} graphics" if graphics and style in ("pakmap", "hybrid") else name
        msg = (f"{name} prompt copied with your script. Paste it into any AI, then load the CSV it writes." if script else
               f"{name} prompt copied. Paste it into any AI, replace its last line with your script, then load the CSV it writes.")
        (status_var or self.status_var).set(msg)

    def _hybrid_draw_timeline(self) -> None:
        cv = getattr(self, "_hybrid_timeline", None)
        if cv is None:
            return
        cv.delete("all")
        plan = getattr(self, "_hybrid_plan", None)
        w = max(cv.winfo_width(), 200)
        if plan is None or not plan.beats:
            cv.create_text(w // 2, 27, text="Your plan appears here as a timeline once you load a CSV", fill=_MUTED, font=("Helvetica", 11))
            return
        total = max(plan.duration, 1e-6)
        self._hybrid_beat_boxes = []
        for idx, b in enumerate(plan.beats):
            x0, x1 = 2 + (w - 4) * b.start / total, 2 + (w - 4) * b.end / total
            colour = self._HY_BEAT.get(b.mode, _BORDER)
            outline = "#FFFFFF" if idx == self._hybrid_selected_beat else _CARD
            cv.create_rectangle(x0, 6, max(x1 - 1, x0 + 1), 38, fill=colour, outline=outline, width=2 if idx == self._hybrid_selected_beat else 1)
            for card in b.cards:
                t = card.t if card.t is not None else min(b.start + 1.0, b.end - 2.0)
                cx = 2 + (w - 4) * t / total
                cv.create_oval(cx - 3, 40, cx + 3, 46, fill="#F5F5F5", outline="")
            if x1 - x0 > 22:
                cv.create_text((x0 + x1) / 2, 22, text=str(idx + 1), fill="#FFFFFF", font=("Helvetica", 10, "bold"))
            self._hybrid_beat_boxes.append((x0, x1, idx))
        cv.create_text(2, 50, anchor="w", text="map", fill=self._HY_BEAT["map"], font=("Helvetica", 9))
        cv.create_text(40, 50, anchor="w", text="map + cards", fill=self._HY_BEAT["map_footage"], font=("Helvetica", 9))
        cv.create_text(112, 50, anchor="w", text="footage", fill=self._HY_BEAT["footage"], font=("Helvetica", 9))
        cv.create_text(w - 2, 50, anchor="e", text="\u25CF photo card", fill=_MUTED, font=("Helvetica", 9))

    def _hybrid_timeline_click(self, event) -> None:
        for x0, x1, idx in getattr(self, "_hybrid_beat_boxes", []):
            if x0 <= event.x <= x1:
                self._hybrid_select_beat(idx)
                return

    def _hybrid_select_beat(self, idx: "int | None") -> None:
        plan = getattr(self, "_hybrid_plan", None)
        self._hybrid_selected_beat = idx
        self._hybrid_draw_timeline()
        if plan is None or idx is None or not (0 <= idx < len(plan.beats)):
            self._hybrid_beat_label.configure(text="")
            return
        b = plan.beats[idx]
        mode = {"map": "Map", "map_footage": "Map with photo cards", "footage": "Footage"}.get(b.mode, b.mode)
        bits = [f"Beat {idx + 1}  \u00B7  {_span_text(b.start)}-{_span_text(b.end)}  \u00B7  {mode}"]
        if b.purpose:
            bits.append(b.purpose)
        if b.layers:
            bits.append("On the map: " + ", ".join(sorted({l.type.replace("_", " ") for l in b.layers})))
        if b.cards:
            bits.append(f"{len(b.cards)} photo card(s): " + ", ".join(c.label or c.asset.split(":", 1)[-1][:28] for c in b.cards))
        if b.clips:
            bits.append(f"{len(b.clips)} clip(s)")
        self._hybrid_beat_label.configure(text="\n".join(bits))

    def _hybrid_csv_path(self) -> "Path | None":
        p = Path(self._hybrid_file_var.get().strip()) if self._hybrid_file_var.get().strip() else None
        return p if p is not None and p.suffix.lower() == ".csv" and p.is_file() else None

    def _hybrid_refresh_chips(self, import_problems: "tuple | None" = None) -> None:
        """What needs attention. Errors first, each naming its CSV row and column and opening that cell when clicked; warnings
        grouped (one line per kind) behind a toggle."""
        frame = getattr(self, "_hybrid_chips", None)
        if frame is None:
            return
        for child in frame.winfo_children():
            child.destroy()
        from hybrid import cell_fix

        if import_problems is not None:
            path, problems = import_problems
            try:
                text = Path(path).read_text(encoding="utf-8-sig")
            except OSError:
                text = ""
            for msg in problems[:8]:
                cell = cell_fix.cell_for_problem(text, msg) if text else None
                self._hybrid_chip(frame, msg, self._HY_ERR, cell, path)
            if len(problems) > 8:
                ctk.CTkLabel(frame, text=f"+ {len(problems) - 8} more: fix these first, the rest appear after.", font=ctk.CTkFont(size=11),
                             text_color=_MUTED).pack(anchor="w")
            return
        plan = getattr(self, "_hybrid_plan", None)
        if plan is None:
            return
        from hybrid.validate import validate as _val

        findings = _val(plan)
        errs = [f for f in findings if f.severity == "error"]
        warns = [f for f in findings if f.severity != "error"]
        path = self._hybrid_csv_path()
        text = ""
        if path is not None:
            try:
                text = path.read_text(encoding="utf-8-sig")
            except OSError:
                text = ""
        if not errs:
            ctk.CTkLabel(frame, text="\u2713  No errors: the plan can be rendered.", font=ctk.CTkFont(size=11, weight="bold"),
                         text_color=self._HY_DONE, anchor="w").pack(anchor="w")
        for f in errs[:8]:
            cell = cell_fix.cell_for_finding(text, plan, f) if text else None
            self._hybrid_chip(frame, f.message, self._HY_ERR, cell, str(path) if path else "", beat=f.beat)
        row = ctk.CTkFrame(frame, fg_color="transparent")
        row.pack(fill="x", pady=(4, 0))
        groups: dict = {}
        for f in warns:
            groups.setdefault(f.code, []).append(f)
        if groups:
            label = ("Hide suggestions" if getattr(self, "_hybrid_show_warnings", False) else f"Show {len(groups)} suggestion(s)")
            ctk.CTkButton(row, text=label, width=140, height=24, corner_radius=4, fg_color="transparent", border_width=1, border_color=_BORDER,
                          text_color=_MUTED, hover_color=_ACCENT_SEL, font=ctk.CTkFont(size=11), command=self._hybrid_toggle_warnings).pack(side="left")
        if errs:
            ctk.CTkButton(row, text="Fix with AI", width=110, height=24, corner_radius=4, fg_color="transparent", border_width=1, border_color=_BORDER,
                          text_color=_MUTED, hover_color=_ACCENT_SEL, font=ctk.CTkFont(size=11), command=self._hybrid_repair_errors).pack(side="right")
        if getattr(self, "_hybrid_show_warnings", False):
            for code, items in groups.items():
                more = f"   (and {len(items) - 1} more like this)" if len(items) > 1 else ""
                self._hybrid_chip(frame, items[0].message + more, self._HY_WARN, None, "", beat=items[0].beat)

    def _hybrid_toggle_warnings(self) -> None:
        self._hybrid_show_warnings = not getattr(self, "_hybrid_show_warnings", False)
        self._hybrid_refresh_chips()

    def _hybrid_chip(self, frame, message: str, colour: str, cell, path: str, beat: str = "") -> None:
        where = f"Row {cell.row}" + (f" \u00B7 {cell.column}" if cell.column else "") + "  \u2014  " if cell is not None else ""
        text = where + message
        text = (text[:118] + "\u2026") if len(text) > 120 else text
        line = ctk.CTkFrame(frame, fg_color="transparent")
        line.pack(fill="x", pady=1)
        ctk.CTkButton(line, text="\u25CF  " + text, anchor="w", height=24, corner_radius=4, fg_color="transparent", hover_color=_ACCENT_SEL,
                      text_color=colour, font=ctk.CTkFont(size=11),
                      command=(lambda: self._hybrid_open_cell_editor(path, cell)) if cell is not None else (lambda: self._hybrid_chip_click(message, beat))
                      ).pack(side="left", fill="x", expand=True)
        if cell is not None:
            ctk.CTkButton(line, text="Fix", width=52, height=22, corner_radius=4, fg_color=_ACCENT, hover_color=_ACCENT_HOV,
                          font=ctk.CTkFont(size=11, weight="bold"), command=lambda: self._hybrid_open_cell_editor(path, cell)).pack(side="right")

    def _hybrid_chip_click(self, message: str, beat_id: str) -> None:
        self._hybrid_status_var.set(message)
        plan = getattr(self, "_hybrid_plan", None)
        if plan is not None and beat_id:
            for idx, b in enumerate(plan.beats):
                if b.id == beat_id:
                    self._hybrid_select_beat(idx)
                    return

    # ---- fix one CSV cell inside the app ---------------------------------------------------------------------------------------------

    def _hybrid_cached_words(self):
        """The narration's words when they are already known (no new transcription), else None."""
        vo = self._current_voiceover_path()
        cached = getattr(self, "_pakmap_words", None)
        if vo is None or not cached or cached[0] != str(vo):
            return None
        try:
            if cached[1] != Path(vo).stat().st_mtime:
                return None
        except OSError:
            return None
        return cached[2]

    def _hybrid_try_text(self, text: str):
        """Read a changed CSV now (the narration is already known): (import result or None, problems). None, None when the narration's
        words are not known yet (the file is then loaded the usual way)."""
        from hybrid.beat_csv import import_beats, is_beat_csv, needs_words, plan_from_csv as beats_from_csv

        try:
            if is_beat_csv(text) and not needs_words(text):
                from hybrid.csv_import import CsvImport

                return CsvImport(plan=beats_from_csv(text), notes=[]), []
            words = self._hybrid_cached_words()
            if words is None:
                return None, None
            from hybrid.csv_import import plan_from_csv
            from pakmap.app_integration import voiceover_duration

            importer = import_beats if is_beat_csv(text) else plan_from_csv
            return importer(text, words, voiceover_duration(self._current_voiceover_path())), []
        except Exception as exc:  # a PlanError or the Hybrid CSV importer's error: both list their problems by row
            return None, list(getattr(exc, "problems", None) or [str(exc) or type(exc).__name__])

    def _hybrid_open_cell_editor(self, path: str, cell) -> None:
        from hybrid import cell_fix

        if not path or not Path(path).is_file():
            messagebox.showinfo("Fix this cell", "The CSV this plan came from is not available any more; load it again to fix it here.")
            return
        try:
            text = Path(path).read_text(encoding="utf-8-sig")
        except OSError as exc:
            messagebox.showerror("Fix this cell", f"The CSV could not be read: {exc}")
            return
        cols = [c for c in cell_fix.header(text) if c]
        win = ctk.CTkToplevel(self)
        win.title(f"Fix row {cell.row}")
        win.geometry("640x430")
        win.transient(self)
        win.grid_columnconfigure(0, weight=1)
        self._hybrid_cell_editor_open = True
        self._hybrid_cell_win = win

        def closed() -> None:
            self._hybrid_cell_editor_open = False
            win.destroy()

        win.protocol("WM_DELETE_WINDOW", closed)
        ctk.CTkLabel(win, text=f"Row {cell.row} of {Path(path).name}", font=ctk.CTkFont(size=15, weight="bold"), anchor="w").grid(
            row=0, column=0, sticky="ew", padx=18, pady=(16, 0))
        problem = ctk.CTkLabel(win, text=cell.message, font=ctk.CTkFont(size=12), text_color=self._HY_ERR, anchor="w", justify="left", wraplength=600)
        problem.grid(row=1, column=0, sticky="ew", padx=18, pady=(6, 0))
        context = "   ".join(f"{k}: {v}" for k, v in cell.cells.items() if v and k in ("beat", "row", "vo_anchor", "mode", "type", "place", "label", "text", "asset"))
        ctk.CTkLabel(win, text=context, font=ctk.CTkFont(size=11), text_color=_MUTED, anchor="w", justify="left", wraplength=600).grid(
            row=2, column=0, sticky="ew", padx=18, pady=(6, 0))
        pick = ctk.CTkFrame(win, fg_color="transparent")
        pick.grid(row=3, column=0, sticky="ew", padx=18, pady=(14, 0))
        pick.grid_columnconfigure(1, weight=1)
        col_var = ctk.StringVar(value=cell.column or (cols[0] if cols else ""))
        val_var = ctk.StringVar(value=cell.cells.get(col_var.get(), ""))
        ctk.CTkOptionMenu(pick, values=cols, variable=col_var, width=130,
                          command=lambda c: (val_var.set(cell_fix.row_cells(Path(path).read_text(encoding="utf-8-sig"), cell.row).get(c, "")), fill_tips())).grid(
            row=0, column=0, padx=(0, 8))
        entry = ctk.CTkEntry(pick, textvariable=val_var, height=34, font=ctk.CTkFont(size=13))
        entry.grid(row=0, column=1, sticky="ew")
        tips = ctk.CTkFrame(win, fg_color="transparent")
        tips.grid(row=4, column=0, sticky="ew", padx=18, pady=(10, 0))
        result = ctk.CTkLabel(win, text="", font=ctk.CTkFont(size=12), text_color=self._HY_ERR, anchor="w", justify="left", wraplength=600)
        result.grid(row=5, column=0, sticky="ew", padx=18, pady=(10, 0))

        def fill_tips() -> None:
            for c in tips.winfo_children():
                c.destroy()
            current = cell_fix.Cell(row=cell.row, column=col_var.get(), value=val_var.get(), cells=cell.cells, message=cell.message)
            try:
                options = cell_fix.suggestions(Path(path).read_text(encoding="utf-8-sig"), current, self._hybrid_cached_words() or ())
            except Exception:
                options = []
            if options:
                ctk.CTkLabel(tips, text="Try:", font=ctk.CTkFont(size=11), text_color=_MUTED).pack(side="left", padx=(0, 6))
            for o in options:
                ctk.CTkButton(tips, text=o, height=26, corner_radius=12, fg_color=_ACCENT_SEL, hover_color=_ACCENT_HOV, text_color=_TEXT,
                              font=ctk.CTkFont(size=11), command=lambda v=o: val_var.set(v)).pack(side="left", padx=(0, 6))

        def run(new_text: str, done_msg: str) -> None:
            cell_fix.backup(path)
            Path(path).write_text(new_text, encoding="utf-8")
            got, problems = self._hybrid_try_text(new_text)
            if got is None and problems is None:   # the narration is not transcribed yet: load the file the usual way
                closed()
                self._hybrid_import_csv_file(path)
                return
            if got is None:
                self._hybrid_show_import_problems(path, type("P", (), {"problems": problems})())
                same = [p for p in problems if p.startswith(f"row {cell.row}:")]
                if same:
                    result.configure(text="Still a problem: " + same[0])
                    return
                closed()
                self._hybrid_status_var.set(done_msg + " Another row needs fixing: see the list.")
                return
            self._hybrid_accept_import(got, path)
            from hybrid.validate import validate as _val

            left = [f for f in _val(got.plan) if f.severity == "error"]
            still = [f for f in left if (lambda c: c is not None and c.row == cell.row)(cell_fix.cell_for_finding(new_text, got.plan, f))]
            if still:
                result.configure(text="Still a problem: " + still[0].message)
                return
            closed()
            self._hybrid_status_var.set(done_msg + (f" {len(left)} error(s) left." if left else " No errors left."))

        def apply() -> None:
            try:
                new_text = cell_fix.set_cell(Path(path).read_text(encoding="utf-8-sig"), cell.row, col_var.get(), val_var.get().strip())
            except (OSError, ValueError) as exc:
                result.configure(text=str(exc))
                return
            run(new_text, f"Row {cell.row} updated in {Path(path).name} (the original is kept as a .original.csv).")

        def remove() -> None:
            try:
                new_text = cell_fix.remove_row(Path(path).read_text(encoding="utf-8-sig"), cell.row)
            except (OSError, ValueError) as exc:
                result.configure(text=str(exc))
                return
            run(new_text, f"Row {cell.row} removed from {Path(path).name} (the original is kept as a .original.csv).")

        buttons = ctk.CTkFrame(win, fg_color="transparent")
        buttons.grid(row=6, column=0, sticky="ew", padx=18, pady=(18, 16))
        # Shared roles: Apply is the primary action, removing a row is the destructive one (red), Cancel is secondary.
        _make_button(buttons, "Apply", apply, variant="primary", width=110).pack(side="left")
        _make_button(buttons, "Remove this row", remove, variant="danger", width=140).pack(side="left", padx=(8, 0))
        _make_button(buttons, "Cancel", closed, width=90).pack(side="right")
        fill_tips()
        entry.bind("<Return>", lambda _e: apply())
        win.after(100, lambda: (win.lift(), entry.focus_set()))

    def _hybrid_deactivate(self) -> None:
        """Another style takes over: Hybrid steps aside (its plan stays in the project)."""
        if not hasattr(self, "_hybrid_enabled_var"):
            return
        was = self._hybrid_enabled_var.get()
        self._hybrid_enabled_var.set(False)
        self._hybrid_controls.grid_remove()
        if self.generation_mode == "hybrid":
            self.generation_mode = "normal"
        self._clear_hybrid_visual_plan()
        self._set_scenes_empty_text()
        # remember "not active" for the project the Hybrid state belongs to (never for a project that is merely being opened)
        if was and self._workspace is not None and getattr(self, "_hybrid_for_project", None) == self._workspace.project_id:
            self._save_hybrid_settings(active=False)

    def _on_hybrid_toggle(self) -> None:
        if self._hybrid_running:
            self._hybrid_enabled_var.set(True)
            messagebox.showinfo("Generation running", "Wait for the current generation to finish before switching style.")
            return
        if self._hybrid_enabled_var.get():
            self._pakmap_deactivate()  # also clears the other styles' rows from the shared table
            if hasattr(self, "_overscaled_enabled_var") and self._overscaled_enabled_var.get():
                self._overscaled_enabled_var.set(False)
                self._overscaled_controls.grid_remove()
            self._hybrid_enabled_var.set(True)
            self._hybrid_controls.grid()
            self.generation_mode = "hybrid"
            self._populate_hybrid_visual_plan()
            self._hybrid_show_plan()
            self._set_scenes_empty_text()
            self._hybrid_draw_timeline()
            self._hybrid_refresh_chips()
            self._hybrid_refresh_steps()
            self._save_hybrid_settings(active=True)
        else:
            self._hybrid_deactivate()
        self._sync_primary_cta()

    def _save_hybrid_settings(self, active: "bool | None" = None) -> None:
        if self._workspace is None:
            return
        self._hybrid_for_project = self._workspace.project_id
        try:
            self._workspace.set_hybrid_settings(sound_design=bool(self._hybrid_sound_var.get()), active=active)
        except OSError as exc:
            self._append_log(f"[HYBRID] Could not save the Hybrid settings: {exc}\n")

    def _hybrid_follow_rows(self, plan) -> None:
        """When the plan's rows have changed, the files and records the user already made follow their logical rows instead of their numbers."""
        if plan is None or self._workspace is None:
            return
        try:
            from hybrid import identity

            ws = self._workspace
            new = identity.row_descriptors(plan)
            old = identity.load_descriptors(ws.hybrid_dir)
            if old is not None and old != new:
                done = identity.reconcile(ws.hybrid_images_dir, old, new)
                if done["moved"] or done["unattached"]:
                    self._append_log(f"[HYBRID] The plan changed: {done['moved']} saved clip(s) followed their rows"
                                     + (f"; {len(done['unattached'])} no longer have a row and were set aside in {identity.UNATTACHED}" if done["unattached"] else "") + "\n")
            identity.save_descriptors(ws.hybrid_dir, new)
        except Exception as exc:   # identity bookkeeping must never stop a plan from loading
            self._append_log(f"[HYBRID] Could not follow the saved clips to the new plan: {exc}\n")

    def _hybrid_set_plan(self, plan, report=None, *, save: bool = True) -> None:
        """Make `plan` the project's Hybrid plan: keep it on disk, put its footage in the Visual Plan table, show it."""
        self._hybrid_plan = plan
        self._hybrid_report = report
        if plan is None:
            self._hybrid_file_var.set("")
        elif report is not None:
            self._hybrid_file_var.set("Made with Plan with AI")
        elif not self._hybrid_file_var.get().strip() and self._workspace is not None:
            self._hybrid_file_var.set(str(self._workspace.hybrid_plan_path))      # a plan restored with the project
        self._hybrid_follow_rows(plan)
        if save and self._workspace is not None:
            try:
                if report is not None:
                    from hybrid.pipeline import save_bundle

                    save_bundle(self._workspace.hybrid_dir, report)
                else:
                    self._workspace.hybrid_dir.mkdir(parents=True, exist_ok=True)
                    plan.save(self._workspace.hybrid_plan_path)
            except OSError as exc:
                self._append_log(f"[HYBRID] Could not save the plan: {exc}\n")
        if self.generation_mode == "hybrid":
            self._populate_hybrid_visual_plan()
        self._hybrid_show_plan()
        self._hybrid_select_beat(None)
        self._hybrid_refresh_chips()
        self._hybrid_refresh_steps()
        self._sync_primary_cta()

    def _hybrid_all_scenes_ready(self) -> bool:
        """Every clip and card of the plan has its file (or was skipped by the author), so the next click renders instead of fetching."""
        plan = getattr(self, "_hybrid_plan", None)
        if plan is None or self._hybrid_table_is_stale(plan):
            return False
        try:
            return all(self._row_status_from_result(r) in _QA_RENDER_OK for r in self._scene_rows)
        except Exception:
            return False

    def _scenes_all_ready(self, owner: "str | None") -> bool:
        """Every row of the Visual Plan table (owned by `owner`'s style) has its file or was skipped by the author: the next click renders
        instead of fetching. False when the table is empty, belongs to another style, or any row is queued, failed or cancelled."""
        if (owner is not None and getattr(self, "_scene_rows_owner", None) != owner) or not self._scene_rows:
            return False
        try:
            return all(self._row_status_from_result(r) in _QA_RENDER_OK for r in self._scene_rows)
        except Exception:
            return False

    def _hybrid_table_is_stale(self, plan) -> bool:
        """True when the Visual Plan table does not list exactly this plan's clips and cards (by number: a source the user changed in the table is kept)."""
        if getattr(self, "_scene_rows_owner", None) != "hybrid":
            return True
        try:
            from hybrid.app_integration import visual_dicts

            want = [str(d["scene_number"]) for d in visual_dicts(plan)]
        except Exception:
            return False
        from ui import hybrid_made_rows as _made_rows
        want += _made_rows.numbers(plan)   # the host clips and countdown cards listed on top (ui/hybrid_made_rows.py)
        have = [str(r.scene_number) for r in self._scene_rows]
        return sorted(want) != sorted(have)

    def _hybrid_scene_status(self) -> dict:
        status = {}
        for row in getattr(self, "_scene_rows", []) if getattr(self, "_scene_rows_owner", None) == "hybrid" else []:
            status[str(row.scene_number)] = self._row_status_from_result(row)
        return status

    def _hybrid_show_plan(self) -> None:
        if not hasattr(self, "_hybrid_plan_box"):
            return
        plan = self._hybrid_plan
        if plan is None:
            self._set_hybrid_text("No plan yet.\n\n1. Choose your voiceover on the Script page.\n2. Click Load beat CSV (a plan written with the CSV prompt), or Write plan with AI.\n3. Check the timeline above, then click Generate.")
            return
        from hybrid.app_integration import plan_text

        self._set_hybrid_text(plan_text(plan, scene_status=self._hybrid_scene_status(), report=self._hybrid_report))

    def _populate_hybrid_visual_plan(self) -> None:
        """Put the plan's footage in the EXISTING Visual Plan table (one row per clip / supporting card). Map beats are not rows."""
        from providers.base import SceneRow

        dicts = []
        if self._hybrid_plan is not None:
            try:
                from hybrid.app_integration import visual_dicts
                from hybrid.local_fix import clamp_layers

                clamp_layers(self._hybrid_plan)   # a layer anchored just before its map beat would stop the plan compiling, and the table would stay empty

                dicts = visual_dicts(self._hybrid_plan)
                from ui import hybrid_made_rows as _made   # ui/hybrid_made_rows.py: the host's clips and the countdown cards get rows too (ready, swappable)
                dicts += _made.rows(self, self._hybrid_plan)
            except Exception as exc:
                self._append_log(f"[HYBRID] The plan cannot be listed for the Visual Plan yet: {exc}\n")
        self._scene_rows = [SceneRow.from_csv_row(d) for d in dicts]
        self._scene_rows_owner = "hybrid"
        self._scene_preview_cache_sig = None
        keep = {_scene_key(r.scene_number) for r in self._scene_rows}
        self._asset_results = {k: v for k, v in self._asset_results.items() if k in keep}
        if self._workspace is not None:
            self._hydrate_overscaled_assets_from_manifest(self._workspace.hybrid_images_dir)
            from ui import hybrid_made_rows as _made_rows
            _made_rows.mark_ready(self)   # host clips / countdown cards: READY rows (ui/hybrid_made_rows.py)
        self._render_scene_rows()
        self._refresh_assets_cta()

    def _clear_hybrid_visual_plan(self) -> None:
        if getattr(self, "_scene_rows_owner", None) != "hybrid":
            return
        self._scene_rows_owner = None
        self._scene_rows = []
        self._scene_preview_cache_sig = None
        self._render_scene_rows()

    def _restore_hybrid(self, ws) -> None:
        """Reopening a project: the saved plan, the sound switch and (if Hybrid was the active style) the style itself."""
        if not hasattr(self, "_hybrid_enabled_var"):
            return
        self._hybrid_pending_csv = None   # a CSV waiting for another project's voiceover never loads into this one
        saved = ws.hybrid_settings()
        self._hybrid_for_project = ws.project_id
        if "sound_design" in saved:
            self._hybrid_sound_var.set(bool(saved["sound_design"]))
        from hybrid_gfx_note import restored_switch

        self._hybrid_auto_gfx_var.set(restored_switch(saved, bool(self._settings.get("hybrid_auto_templates", False))))
        plan = None
        if ws.hybrid_plan_path.is_file():
            try:
                from hybrid.plan import HybridPlan

                plan = HybridPlan.load(ws.hybrid_plan_path)
            except Exception as exc:
                self._append_log(f"[HYBRID] The saved plan could not be read: {exc}\n")
        self._hybrid_plan, self._hybrid_report = plan, None
        if plan is not None and saved.get("active"):
            self._pakmap_deactivate()
            if hasattr(self, "_overscaled_enabled_var") and self._overscaled_enabled_var.get():
                self._overscaled_enabled_var.set(False)
                self._overscaled_controls.grid_remove()
            self._hybrid_enabled_var.set(True)
            self._hybrid_controls.grid()
            self.generation_mode = "hybrid"
            self._populate_hybrid_visual_plan()
            self._hybrid_show_plan()
        else:
            self._hybrid_deactivate()

    def _hybrid_browse_file(self) -> None:
        """One Browse for both kinds of file: a Hybrid CSV is imported against the narration, a plan (JSON) is loaded as it is."""
        if self._hybrid_running or self._hybrid_busy:
            messagebox.showinfo("Hybrid", "Still working: " + (self._hybrid_status_var.get().strip() or "a render or import is in progress") + "\n\nTry again when it has finished.")
            return
        if not self._require_workspace("load a Hybrid plan"):
            return
        path = filedialog.askopenfilename(title="Select a Hybrid CSV or plan", filetypes=[("Hybrid CSV or plan", "*.csv *.json"), ("Hybrid CSV", "*.csv"), ("Hybrid plan", "*.json"),
                                                                                       ("All files", "*.*")], initialdir=str(_browse_start_dir()))
        if not path:
            return
        from explainer.ui_options import take_scene_csv  # explainer/ui_options.py: an Explainer scene CSV is kept for Direct with Explainer, not imported
        if take_scene_csv(self, path):
            return
        if Path(path).suffix.lower() == ".json" or (self._hybrid_is_beat_csv(path) and not self._hybrid_beat_csv_needs_words(path)):
            self._hybrid_load_plan_file(path)  # a plan, as JSON or as a beat CSV in seconds (Open plan file): loaded exactly as written
        else:
            self._hybrid_import_csv_file(path)  # a Hybrid CSV, or a beat CSV timed by the narrator's words: read against the narration

    @staticmethod
    def _hybrid_is_beat_csv(path: str) -> bool:
        from hybrid.beat_csv import is_beat_csv

        try:
            with open(path, encoding="utf-8-sig") as f:
                return is_beat_csv(f.readline())
        except OSError:
            return False

    @staticmethod
    def _hybrid_beat_csv_needs_words(path: str) -> bool:
        from hybrid.beat_csv import needs_words

        try:
            return needs_words(Path(path).read_text(encoding="utf-8-sig"))
        except OSError:
            return False

    def _hybrid_import_csv_file(self, path: str) -> None:
        """A Hybrid CSV (see composition_styles/hybrid_csv_prompt.txt) read against this project's narration and loaded as the plan."""
        from ui import hybrid_host_section as _hyhost
        if _hyhost.hold_csv(self, path):   # with a host, Generate makes the voiceover first, then reads this CSV
            return
        voiceover_path = self._current_voiceover_path()
        if voiceover_path is None:
            # The rows are timed by the narrator's words, so the voiceover comes first. Never make the user pick the CSV twice:
            # choose the voiceover now and carry on with this CSV, or keep it waiting until a voiceover is set another way.
            if messagebox.askyesno("Load CSV", f"{Path(path).name} is timed by the narrator's words, so it needs the voiceover.\n\n"
                                               "Choose the voiceover file now? This CSV loads straight after."):
                if self._browse_audio(stay=True):
                    voiceover_path = self._current_voiceover_path()
            if voiceover_path is None:
                self._hybrid_pending_csv = str(path)
                self._hybrid_status_var.set(f"{Path(path).name} is waiting for the voiceover: it loads as soon as a voiceover is set.")
                return
        self._hybrid_pending_csv = None
        try:
            text = Path(path).read_text(encoding="utf-8-sig")
        except OSError as exc:
            messagebox.showerror("Load CSV", f"The CSV could not be read: {exc}")
            return
        import hybrid_host as _hyhost_mod
        text = _hyhost_mod.strip_host_rows(text)   # the host's own rows (row=host) are the host step's, not the importer's
        from ui import hometown_section as _ht   # ui/hometown_section.py: countdown rows (row=countdown) are Hometown Countdown's, kept for after the import
        text = _ht.take_rows(self, text)
        whisper_model = self.model_var.get().strip() or "base"
        whisper_state_dir = getattr(self._workspace, "state_dir", None)
        name = Path(path).name
        self._hybrid_busy = True
        self._hybrid_status_var.set("")
        work = self._hybrid_progress_start("Reading your CSV", "Listening to the narration so every row lands on the words it names (the first time can take a few minutes).")

        def post(fn) -> None:
            self.after(0, fn)

        def worker() -> None:
            try:
                from hybrid.beat_csv import import_beats, is_beat_csv
                from hybrid.csv_import import plan_from_csv
                from pakmap.app_integration import voiceover_duration

                words = self._pakmap_get_words(voiceover_path, whisper_model, whisper_state_dir, lambda m: post(lambda: self._append_log(m + "\n")))
                post(lambda: self._hybrid_progress_update("Placing every row on the narrator's words and checking the plan.", work))
                # a beat CSV (composition_styles/hybrid_beats_prompt.txt) is the plan itself; a Hybrid CSV is pakMap rows re-cut into beats
                importer = import_beats if is_beat_csv(text) else plan_from_csv
                got = importer(text, words, voiceover_duration(voiceover_path))
                post(lambda: finish(got, None))
            except BaseException as exc:  # incl. SystemExit: the panel must never be left busy
                post(lambda e=exc: finish(None, e))

        def finish(got, exc) -> None:
            if work != self._hybrid_work_id:
                return   # stopped by the user
            self._hybrid_busy = False
            if exc is not None:
                self._hybrid_progress_done(work)
                self._hybrid_show_import_problems(path, exc)
                return
            self._hybrid_progress_done(work)
            self._hybrid_accept_import(got, path)

        threading.Thread(target=worker, daemon=True).start()

    def _hybrid_show_import_problems(self, path, exc) -> None:
        """A CSV that cannot be loaded: list its problems as clickable rows (each opens that cell), keep the current plan."""
        try:
            from learning.events import note_import_failed as _lrn
            _lrn(self, "hybrid", path=path, error=exc)
        except Exception:
            pass
        problems = list(getattr(exc, "problems", [])) or [str(exc) or type(exc).__name__]
        self._set_hybrid_text(f"{Path(path).name} has problems:\n\n" + "\n".join(problems))
        self._hybrid_status_var.set("The CSV could not be loaded. Click a problem to fix that cell here; the file is updated for you.")
        self._hybrid_refresh_chips(import_problems=(str(path), problems))

    def _hybrid_accept_import(self, got, path) -> None:
        """A CSV read without problems becomes the plan; its notes go under the plan."""
        name = Path(path).name
        from ui import hybrid_host_section as _hyhost
        _hyhost.on_import(self, got.plan)   # host beats over the opening and chapter starts (only with a host)
        from ui import hometown_section as _ht
        _ht.on_import(self, got.plan)   # Hometown Countdown: map pins and countdown cards (only for a CSV with countdown rows)
        self._hybrid_set_plan(got.plan, None)
        try:   # after the plan is saved: the project's plan.json is the final imported representation
            from learning.events import note_import as _lrn
            _lrn(self, "hybrid", path=path, final_path=getattr(self._workspace, "hybrid_plan_path", None))
        except Exception:
            pass
        self._hybrid_file_var.set(str(path))
        self._hybrid_refresh_chips()
        extra = [f"note: {n}" for n in got.notes] + [f"warning: {w}" for w in got.warnings]
        if extra:
            self._hybrid_plan_box.configure(state="normal")
            self._hybrid_plan_box.insert("end", f"\n\nImported from {name}:\n" + "\n".join(extra))
            self._hybrid_plan_box.configure(state="disabled")
            for line in extra:
                self._append_log(f"[HYBRID] {line}\n")
        ne = sum(1 for f in self._hybrid_validate_now() if f.severity == "error")
        self._hybrid_status_var.set(f"Imported {name}: {len(got.plan.beats)} beats." + (f" {ne} error(s) must be fixed before rendering." if ne else " Open the Visual Plan tab to review the footage."))
        self._append_log(f"[HYBRID] Imported {name}: {len(got.plan.beats)} beats\n")
        if not ne and any(b.mode != "map" for b in got.plan.beats) and not getattr(self, "_hybrid_cell_editor_open", False):
            self._goto_workflow_view("visual_plan")
        if not ne:
            _hyhost.after_accept(self)

    def _hybrid_validate_now(self) -> list:
        from hybrid.validate import validate as _val

        return _val(self._hybrid_plan) if self._hybrid_plan is not None else []

    def _hybrid_load_plan_file(self, path: str) -> bool:
        from hybrid.plan import HybridPlan, PlanError

        try:
            if Path(path).suffix.lower() == ".csv":
                from hybrid.beat_csv import plan_from_csv

                plan = plan_from_csv(Path(path).read_text(encoding="utf-8-sig"))
            else:
                plan = HybridPlan.load(path)
        except (PlanError, OSError, ValueError) as exc:
            if Path(path).suffix.lower() == ".csv" and isinstance(exc, PlanError):
                self._hybrid_show_import_problems(path, exc)
                return False
            detail = "\n".join(getattr(exc, "problems", [])) or str(exc)
            self._set_hybrid_text("The plan file has problems:\n\n" + detail)
            self._hybrid_status_var.set("Fix the plan file and load it again.")
            return False
        self._hybrid_set_plan(plan, None)
        self._hybrid_file_var.set(str(path))
        self._hybrid_refresh_chips()
        self._hybrid_status_var.set(f"Loaded {Path(path).name}")
        return True

    def _gemini_settings(self) -> dict:
        """The Gemini keys the user has set: the main one, plus the backup keys (Settings). Environment keys GEMINI_API_KEY_1..4 are read by the client itself."""
        out = {"gemini_api_key": self.gemini_key_var.get().strip()}
        for _flag in ("ai_planning", "editorial_ai"):   # the central AI planning switch (semantic_intel/core.py) and the older editorial flag
            if self._settings.get(_flag) is not None:
                out[_flag] = self._settings[_flag]
        if str(out.get("ai_planning") or "").strip().lower() == "off":   # off means off for the original editorial director too
            out["editorial_ai"] = False
        for i, var in enumerate(self.gemini_backup_vars, 1):
            v = var.get().strip()
            if v:
                out[f"gemini_api_key_{i}"] = v
        return out

    def _ai_settings(self) -> dict:
        """Everything the AI router needs from the user's settings: the Gemini keys, the Groq key, what is switched on, and the model choices."""
        out = self._gemini_settings()
        out["groq_api_key"] = self.groq_key_var.get().strip()
        out["gemini_enabled"] = bool(self.gemini_enabled_var.get())
        out["groq_enabled"] = bool(self.groq_enabled_var.get())
        out["ai_models"] = {k: v.get().strip() for k, v in self.ai_model_vars.items() if v.get().strip()}
        return out

    def _hybrid_plan_with_ai(self) -> None:
        """Script + voiceover -> Hybrid Director -> validation -> critic -> repair of weak beats -> the plan."""
        if self._hybrid_running or self._hybrid_busy:
            return
        if not self._require_workspace("plan Hybrid Map"):
            return
        voiceover_path = self._current_voiceover_path()
        if voiceover_path is None:
            messagebox.showinfo("Write plan with AI", "Select or import a voiceover first: the plan is made from the narration's real timing.")
            return
        from ai_router import MISSING_AI_KEY, providers_configured

        settings = self._ai_settings()
        if not any(providers_configured(settings).values()):
            messagebox.showerror("Write plan with AI", MISSING_AI_KEY)
            return
        script = self._vo_script_text()
        whisper_model = self.model_var.get().strip() or "base"
        whisper_state_dir = getattr(self._workspace, "state_dir", None)
        self._hybrid_busy = True
        self._hybrid_plan_btn.configure(state="disabled", text="Planning…")
        self._hybrid_status_var.set("")
        self._append_log("[HYBRID] Planning with the Hybrid Director…\n")
        work = self._hybrid_progress_start("Planning your Hybrid video", "Listening to the narration first (the first time can take a few minutes).")

        def post(fn) -> None:
            self.after(0, fn)

        def progress(message: str) -> None:
            def show() -> None:
                text, frac = self._hybrid_friendly(message)
                self._hybrid_progress_update(text, work, frac)
                self._append_log(f"[HYBRID] {message}\n")
            post(show)

        def worker() -> None:
            try:
                from hybrid.app_integration import plan_with_ai
                from pakmap.app_integration import voiceover_duration

                words = self._pakmap_get_words(voiceover_path, whisper_model, whisper_state_dir, lambda m: post(lambda: self._append_log(m + "\n")))
                res = plan_with_ai(words, script or None, settings, duration=voiceover_duration(voiceover_path), on_progress=progress,
                                  checkpoint_dir=getattr(self._workspace, "hybrid_dir", None) and self._workspace.hybrid_dir / "_chapters",
                                  state_dir=getattr(self._workspace, "hybrid_dir", None) and self._workspace.hybrid_dir / "_ai")
                post(lambda: finish(res, None))
            except BaseException as exc:  # incl. SystemExit: the panel must never be left busy
                post(lambda e=exc: finish(None, e))

        def finish(res, exc) -> None:
            if work != self._hybrid_work_id:
                return   # stopped by the user: a late answer is ignored (the chapters it finished are saved)
            self._hybrid_busy = False
            self._hybrid_plan_btn.configure(state="normal", text="Write plan with AI")
            if exc is not None:
                self._append_log(f"[HYBRID] Planning failed: {exc}\n")
                self._hybrid_progress_done(work, "Planning could not finish. Click Write plan with AI to try again; finished chapters are kept.")
                messagebox.showerror("Write plan with AI", f"The Hybrid plan could not be made:\n\n{exc or type(exc).__name__}")
                return
            self._hybrid_progress_done(work)
            self._hybrid_set_plan(res.plan, res)
            ne = sum(1 for f in res.findings if f.severity == "error")
            self._hybrid_status_var.set(
                f"Plan ready: {len(res.plan.beats)} beats." + (f" {ne} error(s) must be fixed before rendering." if ne else " Open the Visual Plan tab to review the footage."))
            self._append_log(f"[HYBRID] Plan ready ({len(res.plan.beats)} beats, {res.repair_passes} repair pass(es)).\n")
            if ne == 0 and any(b.mode != "map" for b in res.plan.beats):
                self._goto_workflow_view("visual_plan")

        threading.Thread(target=worker, daemon=True).start()

    def _hybrid_open_plan_file(self) -> None:
        """Open the plan as a beat CSV (hybrid/beat_csv.py: one row per beat, camera step, layer, clip and card) in the system
        spreadsheet app: edit, save, then Browse (Plan / CSV) and choose it; it is read back exactly. The JSON stays the saved plan."""
        ws = self._workspace
        if ws is None or not ws.hybrid_plan_path.is_file() or self._hybrid_plan is None:
            messagebox.showinfo("Open plan file", "There is no saved Hybrid plan in this project yet.")
            return
        try:
            from hybrid.beat_csv import plan_to_csv

            target = ws.hybrid_dir / "hybrid_beats.csv"
            target.write_text(plan_to_csv(self._hybrid_plan), encoding="utf-8")
            if sys.platform == "darwin":
                subprocess.Popen(["open", str(target)])
            elif sys.platform == "win32":
                os.startfile(str(target))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(target)])
            self._hybrid_status_var.set(f"Opened {target.name}: edit and save it, then click Load beat CSV… and choose it again.")
        except Exception as exc:
            messagebox.showerror("Open plan file", f"The plan could not be opened as a spreadsheet:\n{exc}\n\n"
                                                   f"The saved plan is unchanged. Try again, or open hybrid_beats.csv from {ws.hybrid_dir} yourself.")

    def _hybrid_repair_errors(self) -> None:
        """Send ONLY the beats that have errors (an unfindable place, an unsupported source, footage too short ...) back to the Director."""
        if self._hybrid_running or self._hybrid_busy:
            return
        if self._hybrid_plan is None:
            messagebox.showinfo("Fix errors", "There is no Hybrid plan yet: click Load beat CSV… or Write plan with AI first.")
            return
        from hybrid.validate import errors as _errs, validate as _val

        if not _errs(_val(self._hybrid_plan)):
            self._hybrid_status_var.set("The plan has no errors to repair.")
            return
        voiceover_path = self._current_voiceover_path()
        if voiceover_path is None:
            messagebox.showinfo("Fix errors", "Select or import the voiceover first: the repair is made against the narration.")
            return
        from ai_router import MISSING_AI_KEY, providers_configured, router_from_settings

        settings = self._ai_settings()
        if not any(providers_configured(settings).values()):
            messagebox.showerror("Fix errors", MISSING_AI_KEY)
            return
        plan, script = self._hybrid_plan, self._vo_script_text()
        whisper_model = self.model_var.get().strip() or "base"
        whisper_state_dir = getattr(self._workspace, "state_dir", None)
        self._hybrid_busy = True
        self._hybrid_repair_btn.configure(state="disabled", text="Repairing…")
        self._hybrid_status_var.set("Repairing the beats with errors…")

        def post(fn) -> None:
            self.after(0, fn)

        def worker() -> None:
            try:
                from hybrid.pipeline import repair_errors
                from pakmap.app_integration import voiceover_duration

                words = self._pakmap_get_words(voiceover_path, whisper_model, whisper_state_dir, lambda m: post(lambda: self._append_log(m + "\n")))
                res = repair_errors(plan, words, router_from_settings(settings, state_dir=getattr(self._workspace, "hybrid_dir", None) and self._workspace.hybrid_dir / "_ai"), script=script or None, duration=voiceover_duration(voiceover_path),
                                    on_progress=lambda m: post(lambda: (self._hybrid_status_var.set(m), self._append_log(f"[HYBRID] {m}\n"))))
                post(lambda: finish(res, None))
            except Exception as exc:
                post(lambda e=exc: finish(None, e))

        def finish(res, exc) -> None:
            self._hybrid_busy = False
            self._hybrid_repair_btn.configure(state="normal", text="Fix errors")
            if exc is not None:
                self._hybrid_status_var.set("Repair failed.")
                messagebox.showerror("Fix errors", f"The plan could not be repaired:\n\n{exc}\n\nThe plan is unchanged. Try Fix errors again, or edit the rows with Edit in spreadsheet.")
                return
            self._hybrid_set_plan(res.plan, None)
            left = [f for f in res.findings if f.severity == "error"]
            self._hybrid_status_var.set("Repaired: the plan has no errors." if not left else f"{len(left)} error(s) are still there: edit the plan with Edit in spreadsheet, or run Fix errors again.")

        threading.Thread(target=worker, daemon=True).start()

    def _hybrid_check_plan(self) -> None:
        if self._hybrid_running or self._hybrid_busy:
            return
        if self._hybrid_plan is None:
            messagebox.showinfo("Check plan", "There is no Hybrid plan yet: click Load beat CSV… or Write plan with AI.")
            return
        plan, report, status = self._hybrid_plan, self._hybrid_report, self._hybrid_scene_status()
        graphics_on = bool(self._settings.get("doc_style", False))   # the graphics switch: its drawing check is part of the plan check only when on
        self._hybrid_busy = True
        self._hybrid_check_btn.configure(state="disabled")
        self._hybrid_status_var.set("Checking the plan…")

        def worker() -> None:
            try:
                from hybrid.app_integration import check_plan

                text, ok = check_plan(plan, report=report, scene_status=status, graphics=graphics_on)
            except Exception as exc:
                text, ok = f"Could not check the plan: {exc}", False
            self.after(0, lambda: finish(text, ok))

        def finish(text: str, ok: bool) -> None:
            self._hybrid_busy = False
            self._hybrid_check_btn.configure(state="normal")
            self._set_hybrid_text(text)
            self._hybrid_status_var.set("Plan is ready." if ok else "The plan has problems: see the list above.")
            self._sync_primary_cta()

        threading.Thread(target=worker, daemon=True).start()

    def _sync_primary_cta_hybrid(self) -> None:
        self._hybrid_refresh_steps()
        if self._hybrid_busy:
            self._cta_action = "none"
            self._set_generate_btn(state="disabled", text="Working…")
            return
        if self._hybrid_running:
            self._cta_action = "hybrid_cancel"
            self.stage_var.set("GENERATING")
            if self._hybrid_cancel.is_set():
                self.hint_var.set("Stopping…")
                self._set_generate_btn(state="disabled", text="Stopping…")
            else:
                self.hint_var.set("Generating — the plan is locked until it finishes. Click Stop to cancel.")
                self._set_generate_btn(state="normal", text="Stop")
            return
        if self._workspace is None:
            self._cta_action = "picker"
            self.stage_var.set("SETUP")
            self.hint_var.set("Choose a project to get started.")
            self._set_generate_btn(state="normal", text="Choose project")
            return
        from ui import hybrid_host_section as _hyhost
        if _hyhost.on(self) and self._hybrid_plan is None and getattr(self, "_hybrid_pending_csv", None):
            self._cta_action = "generate"
            self.stage_var.set("GENERATE")
            self.hint_var.set("Click Generate: the host's clips and voiceover are made first, then the CSV is read against them.")
            self._set_generate_btn(state="normal", text="Generate")
            return
        if _hyhost.on(self) and self._current_voiceover_path() is None and self._hybrid_plan is None:   # with a host the voiceover is made at Generate
            self._cta_action = "hybrid_load_csv"
            self.stage_var.set("PLAN")
            self.hint_var.set("Load your beat CSV. The host's voiceover is made when you click Generate.")
            self._set_generate_btn(state="normal", text="Load beat CSV")
            return
        if self._current_voiceover_path() is None:
            self._cta_action = "import_audio"
            self.stage_var.set("PLAN")
            self.hint_var.set("Select or import a voiceover to continue.")
            self._set_generate_btn(state="normal", text="Import Voiceover")
            return
        if self._hybrid_plan is None:
            self._cta_action = "hybrid_load_csv"
            self.stage_var.set("PLAN")
            self.hint_var.set("Load your beat CSV. (Or use Write plan with AI in the Hybrid panel to have the app plan it.)")
            self._set_generate_btn(state="normal", text="Load beat CSV")
            return
        self._cta_action = "generate"
        self.stage_var.set("GENERATE")
        self.hint_var.set("Ready — click Generate to render the Hybrid Map video.")
        self._set_generate_btn(state="normal", text="Generate")
        if self._hybrid_all_scenes_ready():
            self.stage_var.set("RENDER")
            self.hint_var.set("Every scene is ready — click Render to draw the Hybrid Map video.")
            self._set_generate_btn(state="normal", text="Render")
        else:
            self.hint_var.set("Click Generate scenes: the clips and pictures are fetched first, then you click Render.")
            self._set_generate_btn(state="normal", text="Generate scenes")

    def _on_hybrid_cancel(self) -> None:
        if not self._hybrid_running or self._hybrid_cancel.is_set():
            return
        self._hybrid_cancel.set()
        self._append_log("[HYBRID] Stop requested — cancelling the current step…\n")
        run_manager = getattr(self, "_hybrid_run_manager", None)
        if run_manager is not None:
            try:
                run_manager.request_cancel()
            except Exception as exc:
                self._append_log(f"[HYBRID] Could not signal the picture batch to stop: {exc}\n")
        try:
            from hardware.process_registry import get_registry

            get_registry().terminate_owned(owner="pakmap_render")
            get_registry().terminate_owned(owner="overscaled_render")
        except Exception as exc:
            self._append_log(f"[HYBRID] Could not stop the running renderer: {exc}\n")
        self._sync_primary_cta()

    def _run_hybrid_generation(self) -> None:
        """The Hybrid branch of the SHARED _on_generate() entry point (generation_mode == "hybrid")."""
        if self._hybrid_running or self._hybrid_busy:
            return
        if self._workspace is None:
            messagebox.showerror("Cannot start", "Create or choose a project first.")
            return
        from ui import hybrid_host_section as _hyhost
        if _hyhost.prepare(self):   # a host: his clips and voiceover first; that step continues Generate when it is done
            return
        from ui import hybrid_made_rows as _made
        _made.apply_swaps(self)   # a host clip / card replaced in the Visuals tab plays its new file
        _made.mark_ready(self)
        from ui import hometown_section as _ht
        if _ht.prepare(self):   # Hometown Countdown: the card MP4s are drawn first; that step continues Generate when it is done
            return
        plan = self._hybrid_plan
        if plan is not None and getattr(self, "_hybrid_view_3d_var", None) is not None:   # the 3D view switch, read at Generate
            plan.settings["view_3d"] = bool(self._hybrid_view_3d_var.get())
        if plan is None:
            messagebox.showerror("Cannot start", "There is no Hybrid plan yet: click Load beat CSV… or Write plan with AI.")
            return
        voiceover_path = self._current_voiceover_path()
        if voiceover_path is None:
            messagebox.showerror("Cannot start", "Select or import a voiceover first (same voiceover control used for the other styles).")
            return
        from explainer import ui_options as _xo  # explainer/ui_options.py

        if self._hybrid_explainer_var.get() and not _xo.is_explainer_plan(plan):   # Explainer is a look on the Hybrid engine: only its director makes the board/narrator plan
            messagebox.showerror("This plan is not an Explainer plan", "The Explainer style is on, but the current plan was not made by the Explainer director, so it would render as a plain Hybrid Map video.\n\nClick \"Direct with Explainer\" to make the Explainer plan (a loaded CSV is used to place the footage), then render again.")
            return
        from hybrid.validate import errors as _hy_errors, validate as _hy_validate

        from hybrid.local_fix import clamp_layers as _hy_clamp

        _timing_fixes = _hy_clamp(plan)   # a layer anchored just before its map beat appears with the beat, so the compile below cannot stop Generate
        for _m in _timing_fixes:
            self._append_log(f"[HYBRID] {_m}\n")
        if _timing_fixes:   # repaired, not just logged: say so where the user is looking
            self._notify(f"Fixed {len(_timing_fixes)} layer timing problem(s) before rendering. Details are in Activity.", tone="success")
        if _timing_fixes or not self._scene_rows:
            self._populate_hybrid_visual_plan()
        elif self._hybrid_table_is_stale(plan):   # the table was made from an older plan (or by another style): it lists this plan's clips before anything is fetched
            self._populate_hybrid_visual_plan()
        blocking = _hy_errors(_hy_validate(plan))
        if not blocking:
            from hybrid.plan import validate_plan as _hy_problems

            _compile_problems = _hy_problems(plan)
            if _compile_problems:
                self._hybrid_show_plan()
                messagebox.showerror("Fix the plan first", "The plan does not compile:\n\n" + "\n".join(f"- {m}" for m in _compile_problems[:8]))
                return
        if blocking:
            self._hybrid_show_plan()
            messagebox.showerror("Fix the plan first", "The plan has errors that would stop the render:\n\n" + "\n".join(f"- {f.message}" for f in blocking[:8]))
            return
        ws = self._workspace
        output_path = ws.next_final_path()
        self.output_var.set(str(output_path))
        whisper_model = self.model_var.get().strip() or "base"
        whisper_state_dir = getattr(ws, "state_dir", None)
        watermark = self._pakmap_watermark()
        sound_design = bool(self._hybrid_sound_var.get())
        pixel_scale = self._export_pixel_scale()
        title = getattr(ws, "title", "") or ""
        pexels_api_key = self.pexels_key_var.get().strip() or os.environ.get("PEXELS_API_KEY", "")
        flow_engine_manager = None
        flow_video_account_ids = None
        hybrid_flow_settings = None
        plan_rows = list(self._scene_rows) if getattr(self, "_scene_rows_owner", None) == "hybrid" else None
        from ui import hybrid_made_rows as _made_rows
        plan_rows = _made_rows.fetch_rows(plan_rows) if plan_rows is not None else None   # host clips / countdown cards are files already
        images_dir = ws.hybrid_images_dir
        try:
            from asset_manager import AssetManifest as _HyManifest

            _man = _HyManifest(images_dir) if images_dir.is_dir() else None
            _new_flow = [
                r for r in (plan_rows or [])
                if (SceneAssetRouter.classify(r) in (AssetSource.FLOW_IMAGE, AssetSource.FLOW_VIDEO))
                and not (_man is not None and (_man.get(r.scene_number) or {}).get("status") == "complete")
            ]
        except Exception:
            _new_flow = []
        if _new_flow:
            if not messagebox.askyesno(
                "Generate footage with Flow?",
                f"{len(_new_flow)} clip(s)/picture(s) in this plan will be generated with Flow, which uses Flow credits:\n\n"
                + "\n".join(f"- {(r.prompt or r.stock)[:70]}" for r in _new_flow[:6]) + ("\n- ..." if len(_new_flow) > 6 else "")
                + "\n\nFootage already saved (or replaced in the Visual Plan) is reused. Continue?",
            ):
                return
            flow_engine_manager = self._get_flow_engine_manager()
            flow_video_account_ids = self._video_account_ids()
            try:   # the Flow settings StarMap sends: with "Fast Flow images (agent mode)" on, the pictures go as batched agent requests, not one paste each
                hybrid_flow_settings = self._media_flow_run_settings()
            except Exception:
                hybrid_flow_settings = None

        self._hybrid_cancel.clear()
        self._hybrid_running = True
        self._hybrid_tracking = self._track_generation_start("hybrid")
        self._hybrid_run_manager = None
        self._sync_primary_cta()
        self._hybrid_status_var.set("Starting Hybrid Map generation…")
        self._append_log("Starting Hybrid Map generation…\n")

        def progress_cb(message: str, fraction: float) -> None:
            def apply() -> None:
                self._hybrid_status_var.set(f"{message} ({int(fraction * 100)}%)")
                self.hint_var.set(f"{message} ({int(fraction * 100)}%)")
                self._export_progress(fraction, message)
            self.after(0, apply)

        def thread_safe_log(message: str) -> None:
            self.after(0, lambda: self._append_log(f"{message}\n"))

        def _scene_start(scene, source) -> None:
            if source in (AssetSource.FLOW_IMAGE, AssetSource.FLOW_VIDEO):
                self._ui_queue.put(("scene_busy", (scene.scene_number, "waiting")))
            else:
                self._ui_queue.put(("scene_busy", (scene.scene_number, _scene_busy_kind(source))))

        def _scene_generating(scene) -> None:
            self._ui_queue.put(("scene_busy", (scene.scene_number, "generating")))

        def _scene_complete(scene, result) -> None:
            self._ui_queue.put(("scene_asset", (scene.scene_number, result)))

        def _manager_ready(manager) -> None:
            self._apply_footage_quality(manager)   # called before any scene is fetched
            self._asset_manager = manager
            self._hybrid_run_manager = manager

        hybrid_doc_style = bool(self._settings.get("doc_style", False))
        hybrid_auto_gfx = bool(self._hybrid_auto_gfx_var.get())
        hybrid_media_only = not self._hybrid_all_scenes_ready()   # Generate fetches the scenes and stops; Render (every scene ready) draws the video
        self._append_log("[HYBRID] Getting the scenes: the video is drawn when you click Render once they are all ready.\n" if hybrid_media_only
                         else "[HYBRID] Every scene is ready: rendering the video.\n")

        def worker() -> None:
            from hybrid.generate import generate_hybrid_video
            from pakmap.app_integration import PakmapResult

            if hybrid_media_only:
                import functools

                generate_hybrid_video = functools.partial(generate_hybrid_video, media_only=True)
            if hybrid_flow_settings is not None:
                import functools

                generate_hybrid_video = functools.partial(generate_hybrid_video, flow_settings=hybrid_flow_settings)
            prun = self._production_begin("hybrid")

            try:
                try:
                    words = self._pakmap_get_words(voiceover_path, whisper_model, whisper_state_dir, thread_safe_log)
                except Exception as exc:
                    result = PakmapResult(False, [f"Could not transcribe the narration: {exc}"])
                else:
                    result = generate_hybrid_video(
                        plan, voiceover_path, output_path, work_dir=ws.hybrid_work_dir, whisper_words=words, base_dir=str(ws.hybrid_dir),
                        watermark=watermark, title=title, progress_cb=progress_cb, log=thread_safe_log, cancel_check=self._hybrid_cancel.is_set,
                        sound_design=sound_design, pexels_api_key=pexels_api_key, flow_engine_manager=flow_engine_manager,
                        flow_video_account_ids=flow_video_account_ids, scene_rows=plan_rows, media_dir=images_dir, pixel_scale=pixel_scale, doc_style=hybrid_doc_style, guard=hybrid_doc_style, auto_templates=hybrid_auto_gfx,
                        media_callbacks=dict(on_scene_start=_scene_start, on_scene_complete=_scene_complete, on_scene_generating=_scene_generating,
                                             on_manager_ready=_manager_ready),
                    )
            except Exception as exc:
                result = PakmapResult(False, [f"Unexpected error: {exc!r}"])
            self._production_end(prun, result, self._hybrid_cancel.is_set())
            self.after(0, lambda: finish(result))

        def finish(result) -> None:
            if result.ok and getattr(result, "media_ready", 0) and not self._hybrid_cancel.is_set():   # the scenes are ready; nothing was drawn
                self._hybrid_running = False
                run, self._hybrid_tracking = self._hybrid_tracking, None
                self._track_generation_end(run, "completed", output_path=None, validated=False, message="scenes ready")
                self._hybrid_status_var.set(f"All {result.media_ready} scene(s) are ready. Check them in the Visual Plan, then click Render.")
                self._append_log(f"[HYBRID] All {result.media_ready} scene(s) are ready. Nothing was rendered yet: click Render to draw the video.\n")
                self._populate_hybrid_visual_plan()
                self._hybrid_show_plan()
                self._refresh_qa_ui(immediate=True)
                self._notify("Scenes ready. Click Render to draw the video.", tone="success")
                self._sync_primary_cta()
                return
            result = self._export_verified(result)   # never "video ready" for a missing, empty or old file
            self._hybrid_running = False
            cancelled = bool(getattr(result, "cancelled", False)) or self._hybrid_cancel.is_set()
            self._hybrid_cancel.clear()
            run, self._hybrid_tracking = self._hybrid_tracking, None
            self._track_generation_end(run, "cancelled" if (cancelled and not result.ok) else ("completed" if result.ok else "failed"),
                                       output_path=result.output_path, validated=True, message="\n".join(str(e) for e in (result.errors or [])))
            self._hybrid_show_plan()
            if cancelled and not result.ok:
                self._hybrid_status_var.set("Cancelled")
                self._append_log("[HYBRID] Generation cancelled. Nothing was exported; Generate again to restart.\n")
                self._sync_primary_cta()
                return
            if result.ok:
                self._hybrid_status_var.set(f"Done, but sound design failed (narration only): {result.output_path}" if getattr(result, "sound_failed", None)
                                            else f"Done: {result.output_path}")
                self._append_log(f"[HYBRID] Final video: {result.output_path}\n")
                from hybrid_gfx_note import narration_graphics_line

                self._append_log(narration_graphics_line(hybrid_auto_gfx, result.report))
                for credit in result.credits:
                    self._append_log(f"[HYBRID] Credit to include: {credit}\n")
                for w in result.warnings:
                    self._append_log(f"[HYBRID] note: {w}\n")
                self._last_output = str(result.output_path)
                try:
                    self._show_preview(str(result.output_path))
                except Exception:
                    pass
                if not self._sound_failed_notice("HYBRID", "Hybrid Map", result):
                    messagebox.showinfo("Hybrid Map video ready", f"Saved to:\n{result.output_path}\n\nCredits for the video description are saved next to it ('… - credits.txt').")
            else:
                self._append_log("[HYBRID] Generation failed:\n" + "\n".join(result.errors) + "\n")
                if getattr(result, "unresolved", None):
                    n = len(result.unresolved)
                    self._hybrid_status_var.set(f"{n} clip(s) need attention — fix them in the Visual Plan tab, then Generate again")
                    self._refresh_qa_ui(immediate=True)
                    self._goto_workflow_view("visual_plan")
                else:
                    self._hybrid_status_var.set("Failed — see the plan box and the log")
                self._show_error_dialog("Generation failed", overscaled_failure_summary(result.errors), "\n".join(result.errors) or "Unknown error")
            self._sync_primary_cta()

        threading.Thread(target=worker, daemon=True).start()

    # ---------- StarMap (space documentaries: the real sky in 3D, spacecraft and their paths, NASA footage) ----------

    def _build_starmap_section(self, parent, *, row: int) -> None:
        """StarMap: a beat CSV (written by any AI with Copy the CSV prompt) is the plan. Its pictures and clips are rows of the
        EXISTING Visual Plan table (replace, retry and skip there); the SHARED Generate button renders it (_sync_primary_cta_starmap)."""
        self._starmap_enabled_var = ctk.BooleanVar(value=False)
        self._starmap_sound_var = ctk.BooleanVar(value=bool(self._settings.get("pakmap_sound_design", True)))
        self._starmap_status_var = ctk.StringVar(value="")
        self._starmap_file_var = ctk.StringVar(value="")
        self._starmap_running = False
        self._starmap_busy = False
        self._starmap_cancel = threading.Event()
        self._starmap_ok = None               # the last Check plan's verdict for the loaded CSV (None = not checked yet)
        self._starmap_tracking = None
        self._starmap_run_manager = None

        block = ctk.CTkFrame(parent, fg_color=_CARD, corner_radius=10, border_width=1, border_color=_BORDER)
        block.grid(row=row, column=0, sticky="ew", pady=(0, 12))
        block.grid_columnconfigure(0, weight=1)
        self._starmap_block = block
        self._style_card_header(block, "StarMap (space documentaries)",
                                "The real Sun, planets, Moon and stars for the story's dates, a camera that flies from a launch pad to the "
                                "galaxy, spacecraft on their paths, and NASA footage between. Load a beat CSV written by any AI with Copy the CSV prompt.")
        self._starmap_switch = ctk.CTkSwitch(block, text="Use StarMap for this project", variable=self._starmap_enabled_var,
                                             command=self._on_starmap_toggle, font=ctk.CTkFont(size=12), text_color=_TEXT)
        self._starmap_switch.grid(row=1, column=0, sticky="w", padx=16, pady=(12, 14))
        controls = ctk.CTkFrame(block, fg_color="transparent")
        controls.grid(row=2, column=0, sticky="ew", padx=16, pady=(8, 12))
        controls.grid_columnconfigure(0, weight=1)
        self._starmap_controls = controls

        actions = ctk.CTkFrame(controls, fg_color="transparent")
        actions.grid(row=0, column=0, sticky="ew")
        self._starmap_load_btn = _make_button(actions, "Load beat CSV…", self._starmap_browse_file, variant="primary", size="lg", width=150)
        self._starmap_load_btn.grid(row=0, column=0, padx=(0, 8))
        _make_button(actions, "Import voiceover…", lambda: self._browse_audio(stay=True),
                     size="lg", width=150).grid(row=0, column=1, padx=(0, 8))
        _make_button(actions, "Copy the CSV prompt", lambda: self._copy_csv_prompt("starmap", self._starmap_status_var),
                     size="lg", width=150).grid(row=0, column=2, padx=(0, 8))
        _make_button(actions, "Script doctor prompt", self._copy_starmap_doctor_prompt,
                     size="lg", width=150).grid(row=0, column=3, padx=(0, 8))
        self._build_csv_prompt_script_box(actions, row=1, columnspan=4)
        ctk.CTkLabel(controls, text="Missions, spacecraft, planets and their dates are found from the CSV automatically (historical, current, "
                                    "planned or hypothetical): nothing to select. Check plan lists what it found.",
                     font=ctk.CTkFont(size=11), text_color=_MUTED, anchor="w", wraplength=560, justify="left").grid(row=1, column=0, sticky="w", pady=(6, 0))

        self._path_row(2, "Loaded file", self._starmap_file_var, self._starmap_browse_file, parent=controls,
                       placeholder_text="Nothing loaded yet: click Load beat CSV")
        name_row = ctk.CTkFrame(controls, fg_color="transparent")
        name_row.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        name_row.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(name_row, text="Channel name", font=ctk.CTkFont(size=11, weight="bold"), text_color=_MUTED, anchor="w").grid(
            row=0, column=0, sticky="w", padx=(0, 10))
        ctk.CTkEntry(name_row, textvariable=self._pakmap_channel_var, height=32,
                     placeholder_text="Shown bottom right of the video (leave empty for none)").grid(row=0, column=1, sticky="ew")   # shared with pakMap and Hybrid

        more = ctk.CTkFrame(controls, fg_color="transparent")
        more.grid(row=4, column=0, sticky="ew", pady=(10, 0))
        more.grid_columnconfigure(2, weight=1)
        for col, (text, cmd) in enumerate((("Check plan", self._starmap_check_plan), ("Edit in spreadsheet", self._starmap_open_csv))):
            _make_button(more, text, cmd, size="sm", width=110).grid(row=0, column=col, padx=(0, 6))
        ctk.CTkSwitch(more, text="Sound effects + ambience", variable=self._starmap_sound_var, command=self._save_starmap_settings,
                      font=ctk.CTkFont(size=11)).grid(row=0, column=2, sticky="e")
        self._starmap_plan_box = ctk.CTkTextbox(controls, height=190, font=ctk.CTkFont(family="Menlo", size=11), wrap="none")
        self._starmap_plan_box.grid(row=5, column=0, sticky="ew", pady=(10, 0))
        self._starmap_plan_box.configure(state="disabled")
        ctk.CTkLabel(controls, textvariable=self._starmap_status_var, font=ctk.CTkFont(size=11), text_color=_MUTED, anchor="w", wraplength=560,
                     justify="left").grid(row=6, column=0, sticky="ew", pady=(6, 0))
        self._build_starmap_cinema_tab(controls, row=7)
        controls.grid_remove()

    def _build_starmap_cinema_tab(self, controls, *, row: int) -> None:
        """StarMap's Cinema tab: the What If references' documentary grammar on top of StarMap (starmap/cinema.py), per project.
        Off by default -- Classic StarMap renders exactly as before."""
        from starmap.cinema import FEATURE_LABELS, FEATURES

        self._starmap_cinema_var = ctk.BooleanVar(value=False)
        self._starmap_cinema_feats = {k: ctk.BooleanVar(value=True) for k in FEATURES}
        tabs = ctk.CTkTabview(controls, height=250, fg_color=_CARD, border_width=1, border_color=_BORDER, corner_radius=8)
        tabs.grid(row=row, column=0, sticky="ew", pady=(12, 0))
        tabs.configure(height=120 + 30 * ((len(FEATURES) + 1) // 2))   # every feature box fits (the What If pieces added 5 more)
        tab = tabs.add("Cinema (What If visuals)")
        tab.grid_columnconfigure((0, 1), weight=1)
        ctk.CTkSwitch(tab, text="Use Cinema for this project", variable=self._starmap_cinema_var, command=self._save_starmap_cinema,
                      font=ctk.CTkFont(size=12, weight="bold"), text_color=_TEXT).grid(row=0, column=0, columnspan=2, sticky="w", padx=8, pady=(4, 2))
        ctk.CTkLabel(tab, text="Adds the What If references' documentary grammar on top of StarMap: diagram plates where the map cannot "
                               "explain, the real NASA 3D spacecraft up close, numbers as type moments, documentary photos with a citation "
                               "line, cuts in the narration's pauses, the references' loudness and grade. Off = Classic StarMap, unchanged.",
                     font=ctk.CTkFont(size=11), text_color=_MUTED, wraplength=540, justify="left", anchor="w").grid(
            row=1, column=0, columnspan=2, sticky="w", padx=8, pady=(0, 8))
        for i, key in enumerate(FEATURES):
            ctk.CTkCheckBox(tab, text=FEATURE_LABELS[key], variable=self._starmap_cinema_feats[key], command=self._save_starmap_cinema,
                            font=ctk.CTkFont(size=11), text_color=_TEXT).grid(row=2 + i // 2, column=i % 2, sticky="w", padx=8, pady=3)
        self._starmap_cinema_tabs = tabs   # shown only on the StarMap Cinema card's page (ui/style_pages.py)

    def _starmap_cinema_settings(self) -> "dict | None":
        """The Cinema option as Generate takes it: {"enabled": True, feature: on ...}, or None when it is off."""
        if not hasattr(self, "_starmap_cinema_var") or not self._starmap_cinema_var.get():
            return None
        return {"enabled": True, **{k: bool(v.get()) for k, v in self._starmap_cinema_feats.items()}}

    def _save_starmap_cinema(self) -> None:
        if self._workspace is None or not hasattr(self, "_starmap_cinema_var"):
            return
        try:
            self._workspace.set_starmap_settings(cinema={"enabled": bool(self._starmap_cinema_var.get()),
                                                         **{k: bool(v.get()) for k, v in self._starmap_cinema_feats.items()}})
        except OSError as exc:
            self._append_log(f"[STARMAP] Could not save the Cinema settings: {exc}\n")

    def _set_starmap_text(self, text: str) -> None:
        box = self._starmap_plan_box
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.insert("1.0", text)
        box.configure(state="disabled")

    def _starmap_reference_now(self) -> "str | None":
        """What "now" means for this project's StarMap video: fixed the first time the plan is checked (or generated) and
        saved with the project, so the same project renders the same sky on any machine, any day after. The plan row's date
        wins over it."""
        ws = self._workspace
        if ws is None:
            return None
        saved = ws.starmap_settings().get("reference_now")
        if saved:
            return saved
        from datetime import datetime, timezone

        today = datetime.now(timezone.utc).date().isoformat()
        try:
            ws.set_starmap_settings(reference_now=today)
        except OSError as exc:
            self._append_log(f"[STARMAP] Could not save the project's reference date: {exc}\n")
        return today

    def _starmap_csv_path(self) -> "Path | None":
        if self._workspace is not None and self._workspace.starmap_csv_path.is_file():
            return self._workspace.starmap_csv_path
        return None

    def _starmap_show_intro(self) -> None:
        self._set_starmap_text("No plan yet.\n\n1. Choose your voiceover on the Script page.\n2. Click Copy the CSV prompt, paste it with your script into any AI, "
                               "save the CSV it writes.\n3. Click Load beat CSV, then Check plan.\n4. Find or replace pictures and clips in the Visual Plan, then Generate.")

    def _starmap_deactivate(self) -> None:
        """Another style takes over: StarMap steps aside (its CSV stays in the project)."""
        if not hasattr(self, "_starmap_enabled_var"):
            return
        was = self._starmap_enabled_var.get()
        self._starmap_enabled_var.set(False)
        self._starmap_controls.grid_remove()
        if self.generation_mode == "starmap":
            self.generation_mode = "normal"
        self._clear_starmap_visual_plan()
        if was and self._workspace is not None and getattr(self, "_starmap_for_project", None) == self._workspace.project_id:
            self._save_starmap_settings(active=False)

    def _on_starmap_toggle(self) -> None:
        if self._starmap_running:
            self._starmap_enabled_var.set(True)
            messagebox.showinfo("Generation running", "Wait for the current generation to finish before switching style.")
            return
        if self._starmap_enabled_var.get():
            self._pakmap_deactivate()          # also steps Hybrid and StarMap aside and clears the shared table
            if hasattr(self, "_overscaled_enabled_var") and self._overscaled_enabled_var.get():
                self._overscaled_enabled_var.set(False)
                self._overscaled_controls.grid_remove()
            self._starmap_enabled_var.set(True)
            self._starmap_controls.grid()
            self.generation_mode = "starmap"
            self._populate_starmap_visual_plan()
            self._set_scenes_empty_text()
            path = self._starmap_csv_path()
            if path is not None:
                self._starmap_file_var.set(str(path))
                if not self._starmap_plan_box.get("1.0", "end").strip():
                    self._starmap_show_summary(path)
            else:
                self._starmap_show_intro()
            self._save_starmap_settings(active=True)
        else:
            self._starmap_deactivate()
        self._sync_primary_cta()

    def _save_starmap_settings(self, active: "bool | None" = None) -> None:
        if self._workspace is None or not hasattr(self, "_starmap_sound_var"):
            return
        self._starmap_for_project = self._workspace.project_id
        try:
            self._workspace.set_starmap_settings(sound_design=bool(self._starmap_sound_var.get()), active=active)
        except OSError as exc:
            self._append_log(f"[STARMAP] Could not save the StarMap settings: {exc}\n")

    def _restore_starmap(self, ws) -> None:
        """Reopening a project: the CSV, the switches and (if StarMap was the active style) the style itself."""
        if not hasattr(self, "_starmap_enabled_var"):
            return
        saved = ws.starmap_settings()
        self._starmap_for_project = ws.project_id
        self._starmap_ok = None
        if "sound_design" in saved:
            self._starmap_sound_var.set(bool(saved["sound_design"]))
        if hasattr(self, "_starmap_cinema_var"):
            c = saved.get("cinema") if isinstance(saved.get("cinema"), dict) else {}
            self._starmap_cinema_var.set(bool(c.get("enabled", False)))
            for k, v in self._starmap_cinema_feats.items():
                v.set(bool(c.get(k, True)))
        path = ws.starmap_csv_path if ws.starmap_csv_path.is_file() else None
        self._starmap_file_var.set(str(path) if path else "")
        if path is not None and saved.get("active"):
            self._pakmap_deactivate()
            if hasattr(self, "_overscaled_enabled_var") and self._overscaled_enabled_var.get():
                self._overscaled_enabled_var.set(False)
                self._overscaled_controls.grid_remove()
            self._starmap_enabled_var.set(True)
            self._starmap_controls.grid()
            self.generation_mode = "starmap"
            self._populate_starmap_visual_plan()
            self._starmap_show_summary(path)
        else:
            self._starmap_deactivate()
            self._starmap_show_intro()

    def _starmap_show_summary(self, path: Path) -> None:
        try:
            from starmap.app_integration import summary

            text = summary(Path(path).read_text(encoding="utf-8"))
        except Exception as exc:
            text = f"The CSV could not be read: {exc}"
        self._set_starmap_text(text + "\n\nClick Check plan to time it against the narration and check every row.")

    def _populate_starmap_visual_plan(self) -> None:
        """Put the plan's pictures and clips in the EXISTING Visual Plan table (one row per card / clip)."""
        from providers.base import SceneRow

        dicts = []
        path = self._starmap_csv_path()
        if path is not None:
            try:
                from starmap.app_integration import visual_dicts_from_csv

                dicts = visual_dicts_from_csv(path.read_text(encoding="utf-8"))
            except Exception as exc:
                self._append_log(f"[STARMAP] The plan's pictures cannot be listed yet: {exc}\n")
        self._scene_rows = [SceneRow.from_csv_row(d) for d in dicts]
        self._scene_rows_owner = "starmap"
        self._scene_preview_cache_sig = None
        keep = {_scene_key(r.scene_number) for r in self._scene_rows}
        self._asset_results = {k: v for k, v in self._asset_results.items() if k in keep}
        if self._workspace is not None:
            self._hydrate_overscaled_assets_from_manifest(self._workspace.starmap_images_dir)
        self._render_scene_rows()
        self._refresh_assets_cta()

    def _clear_starmap_visual_plan(self) -> None:
        if getattr(self, "_scene_rows_owner", None) != "starmap":
            return
        self._scene_rows_owner = None
        self._scene_rows = []
        self._scene_preview_cache_sig = None
        self._render_scene_rows()

    def _starmap_browse_file(self) -> None:
        if self._starmap_running or self._starmap_busy:
            messagebox.showinfo("StarMap", "Still working: wait for the current step to finish.")
            return
        if not self._require_workspace("load a StarMap plan"):
            return
        path = filedialog.askopenfilename(title="Select a StarMap beat CSV", filetypes=[("StarMap beat CSV", "*.csv"), ("All files", "*.*")],
                                          initialdir=str(_browse_start_dir()))
        if path:
            self._starmap_load_csv(path)

    def _starmap_load_csv(self, path: str) -> bool:
        """Copy the CSV into the project, list its pictures in the Visual Plan, and check it if the narration is ready."""
        from starmap.beat_csv import is_starmap_csv

        try:
            text = Path(path).read_text(encoding="utf-8")
        except OSError as exc:
            messagebox.showerror("Cannot read CSV", f"The CSV could not be read:\n{exc}" + "\n\nNothing in the project was changed. Check that the file still exists, is not open in another app and is saved as CSV (UTF-8), then load it again.")
            try:
                from learning.events import note_import_failed as _lrn
                _lrn(self, "starmap", path=path)
            except Exception:
                pass
            return False
        if not is_starmap_csv(text):
            messagebox.showerror("Not a StarMap beat CSV", "The first row must be the StarMap header (beat,row,vo_anchor,mode,...,date,...).\n\n"
                                 "Use Copy the CSV prompt to have an AI write one.")
            try:
                from learning.events import note_import_failed as _lrn
                _lrn(self, "starmap", path=path)
            except Exception:
                pass
            return False
        try:
            stored = self._workspace.copy_starmap_csv_in(Path(path))
        except OSError as exc:
            messagebox.showerror("StarMap", f"Could not save the CSV in the project: {exc}")
            try:
                from learning.events import note_import_failed as _lrn
                _lrn(self, "starmap", path=path)
            except Exception:
                pass
            return False
        try:
            from learning.events import note_import as _lrn
            _lrn(self, "starmap", path=path, final_path=stored)
        except Exception:
            pass
        self._starmap_file_var.set(str(stored))
        self._starmap_ok = None
        if not self._starmap_enabled_var.get():
            self._starmap_enabled_var.set(True)
            self._on_starmap_toggle()
        self._populate_starmap_visual_plan()
        self._starmap_show_summary(stored)
        self._starmap_status_var.set(f"Loaded {Path(path).name}")
        self._append_log(f"[STARMAP] Loaded {path}\n")
        if self._current_voiceover_path() is not None:
            self._starmap_check_plan()
        self._sync_primary_cta()
        return True

    def _starmap_open_csv(self) -> None:
        path = self._starmap_csv_path()
        if path is None:
            messagebox.showinfo("StarMap", "Load a beat CSV first.")
            return
        try:
            if sys.platform == "darwin":
                subprocess.Popen(["open", str(path)])
            elif sys.platform == "win32":
                os.startfile(str(path))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(path)])
            self._starmap_status_var.set("Edit and save the CSV, then click Load beat CSV again (or Check plan).")
        except Exception as exc:
            messagebox.showerror("StarMap", f"Could not open the CSV: {exc}")

    def _starmap_scene_status(self) -> dict:
        status = {}
        for row in getattr(self, "_scene_rows", []) if getattr(self, "_scene_rows_owner", None) == "starmap" else []:
            status[str(row.scene_number)] = self._row_status_from_result(row)
        return status

    def _starmap_check_plan(self) -> None:
        """Time the CSV against the narration and report every problem by row (no rendering)."""
        if self._starmap_busy or self._starmap_running:
            return
        path = self._starmap_csv_path()
        if path is None:
            messagebox.showinfo("StarMap", "Load a beat CSV first.")
            return
        voiceover = self._current_voiceover_path()
        if voiceover is None:
            messagebox.showinfo("StarMap", "Choose the voiceover first: the plan is timed by the narrator's words.")
            return
        ws = self._workspace
        model, state_dir, status = self.model_var.get().strip() or "base", getattr(ws, "state_dir", None), self._starmap_scene_status()
        reference_now = self._starmap_reference_now()
        self._starmap_busy = True
        self._starmap_status_var.set("Checking the plan against the narration…")
        self._sync_primary_cta()
        log = lambda m: self.after(0, lambda: self._append_log(f"{m}\n"))  # noqa: E731

        def worker() -> None:
            try:
                from pakmap.app_integration import voiceover_duration
                from starmap.app_integration import check_text

                words = self._pakmap_get_words(voiceover, model, state_dir, log)
                text, ok = check_text(path.read_text(encoding="utf-8"), words, voiceover_duration(voiceover), scene_status=status,
                                      reference_now=reference_now)
            except Exception as exc:
                text, ok = f"The plan could not be checked: {exc}", False
            self.after(0, lambda: done(text, ok))

        def done(text: str, ok: bool) -> None:
            self._starmap_busy = False
            self._starmap_ok = ok
            self._set_starmap_text(text)
            self._starmap_status_var.set("Plan OK: find the pictures in the Visual Plan (or let Generate find them), then Generate." if ok
                                         else "The plan has errors (see above): fix the CSV, save it, and Load it again.")
            self._sync_primary_cta()

        threading.Thread(target=worker, daemon=True).start()

    def _sync_primary_cta_starmap(self) -> None:
        if self._starmap_busy:
            self._cta_action = "none"
            self._set_generate_btn(state="disabled", text="Working…")
            return
        if self._starmap_running:
            self._cta_action = "starmap_cancel"
            self.stage_var.set("GENERATING")
            if self._starmap_cancel.is_set():
                self.hint_var.set("Stopping…")
                self._set_generate_btn(state="disabled", text="Stopping…")
            else:
                self.hint_var.set("Generating — click Stop to cancel.")
                self._set_generate_btn(state="normal", text="Stop")
            return
        if self._workspace is None:
            self._cta_action = "picker"
            self.stage_var.set("SETUP")
            self.hint_var.set("Choose a project to get started.")
            self._set_generate_btn(state="normal", text="Choose project")
            return
        if self._current_voiceover_path() is None:
            self._cta_action = "import_audio"
            self.stage_var.set("PLAN")
            self.hint_var.set("Select or import a voiceover to continue.")
            self._set_generate_btn(state="normal", text="Import Voiceover")
            return
        if self._starmap_csv_path() is None:
            self._cta_action = "starmap_load_csv"
            self.stage_var.set("PLAN")
            self.hint_var.set("Load your StarMap beat CSV (Copy the CSV prompt in the StarMap panel gives any AI the instructions).")
            self._set_generate_btn(state="normal", text="Load beat CSV")
            return
        self._cta_action = "generate"
        if self._scenes_all_ready("starmap"):
            self.stage_var.set("RENDER")
            self.hint_var.set("Every scene is ready — click Render to draw the StarMap video.")
            self._set_generate_btn(state="normal", text="Render")
            return
        self.stage_var.set("GENERATE")
        self.hint_var.set("Click Generate scenes: the pictures and clips are fetched first, then you click Render." if self._starmap_ok is not False
                          else "The last Check plan found problems: Generate scenes repairs or leaves out those rows and lists them in the log.")
        self._set_generate_btn(state="normal", text="Generate scenes")

    def _on_starmap_cancel(self) -> None:
        if not self._starmap_running or self._starmap_cancel.is_set():
            return
        self._starmap_cancel.set()
        self._append_log("[STARMAP] Stop requested — cancelling the current step…\n")
        manager = getattr(self, "_starmap_run_manager", None)
        if manager is not None:
            try:
                manager.request_cancel()
            except Exception as exc:
                self._append_log(f"[STARMAP] Could not signal the picture batch to stop: {exc}\n")
        try:
            from hardware.process_registry import get_registry

            get_registry().terminate_owned(owner="starmap_render")
        except Exception as exc:
            self._append_log(f"[STARMAP] Could not stop the running renderer: {exc}\n")
        self._sync_primary_cta()

    def _run_starmap_generation(self) -> None:
        """The StarMap branch of the SHARED _on_generate() entry point (generation_mode == "starmap")."""
        if self._starmap_running or self._starmap_busy:
            return
        if self._workspace is None:
            messagebox.showerror("Cannot start", "Create or choose a project first.")
            return
        csv_path = self._starmap_csv_path()
        if csv_path is None:
            messagebox.showerror("Cannot start", "There is no StarMap plan yet: click Load beat CSV.")
            return
        voiceover_path = self._current_voiceover_path()
        if voiceover_path is None:
            messagebox.showerror("Cannot start", "Select or import a voiceover first.")
            return
        ws = self._workspace
        output_path = ws.next_final_path()
        self.output_var.set(str(output_path))
        whisper_model = self.model_var.get().strip() or "base"
        whisper_state_dir = getattr(ws, "state_dir", None)
        watermark = self._pakmap_watermark()
        sound_design = bool(self._starmap_sound_var.get())
        cinema = self._starmap_cinema_settings()
        pixel_scale = self._export_pixel_scale()
        title = getattr(ws, "title", "") or ""
        reference_now = self._starmap_reference_now()
        pexels_api_key = self.pexels_key_var.get().strip() or os.environ.get("PEXELS_API_KEY", "")
        plan_rows = list(self._scene_rows) if getattr(self, "_scene_rows_owner", None) == "starmap" else None
        images_dir = ws.starmap_images_dir
        flow_engine_manager, flow_video_account_ids, flow_settings = None, None, None
        try:
            from asset_manager import AssetManifest as _SmManifest

            _man = _SmManifest(images_dir) if images_dir.is_dir() else None
            _new_flow = [r for r in (plan_rows or []) if SceneAssetRouter.classify(r) in (AssetSource.FLOW_IMAGE, AssetSource.FLOW_VIDEO)
                         and not (_man is not None and (_man.get(r.scene_number) or {}).get("status") == "complete")]
        except Exception:
            _new_flow = []
        if _new_flow:
            if not messagebox.askyesno("Generate pictures with Flow?",
                                       f"{len(_new_flow)} picture(s)/clip(s) in this plan will be generated with Flow, which uses Flow credits:\n\n"
                                       + "\n".join(f"- {(r.prompt or r.stock)[:70]}" for r in _new_flow[:6]) + ("\n- ..." if len(_new_flow) > 6 else "")
                                       + "\n\nPictures already saved (or replaced in the Visual Plan) are reused. Continue?"):
                return
            flow_engine_manager = self._get_flow_engine_manager()
            flow_video_account_ids = self._video_account_ids()
            try:
                flow_settings = self._media_flow_run_settings()
            except Exception:
                flow_settings = None

        self._starmap_cancel.clear()
        self._starmap_running = True
        self._starmap_tracking = self._track_generation_start("starmap")
        self._starmap_run_manager = None
        self._sync_primary_cta()
        self._starmap_status_var.set("Starting StarMap generation…")
        self._append_log("Starting StarMap generation…\n")

        def progress_cb(message: str, fraction: float) -> None:
            def apply() -> None:
                self._starmap_status_var.set(f"{message} ({int(fraction * 100)}%)")
                self.hint_var.set(f"{message} ({int(fraction * 100)}%)")
                self._export_progress(fraction, message)
            self.after(0, apply)

        def thread_safe_log(message: str) -> None:
            self.after(0, lambda: self._append_log(f"{message}\n"))

        def _scene_start(scene, source) -> None:
            kind = "waiting" if source in (AssetSource.FLOW_IMAGE, AssetSource.FLOW_VIDEO) else _scene_busy_kind(source)
            self._ui_queue.put(("scene_busy", (scene.scene_number, kind)))

        def _scene_generating(scene) -> None:
            self._ui_queue.put(("scene_busy", (scene.scene_number, "generating")))

        def _scene_complete(scene, result) -> None:
            self._ui_queue.put(("scene_asset", (scene.scene_number, result)))

        def _manager_ready(manager) -> None:
            self._apply_footage_quality(manager)
            self._asset_manager = manager
            self._starmap_run_manager = manager

        starmap_media_only = bool(plan_rows) and not self._scenes_all_ready("starmap")   # Generate fetches the scenes and stops; Render draws the video
        self._append_log("[STARMAP] Getting the scenes: the video is drawn when you click Render once they are all ready.\n" if starmap_media_only
                         else "[STARMAP] Every scene is ready: rendering the video.\n")

        def worker() -> None:
            from pakmap.app_integration import PakmapResult
            from starmap.app_integration import generate_starmap_video

            if starmap_media_only:
                import functools

                generate_starmap_video = functools.partial(generate_starmap_video, media_only=True)
            prun = self._production_begin("starmap")
            try:
                try:
                    words = self._pakmap_get_words(voiceover_path, whisper_model, whisper_state_dir, thread_safe_log)
                except Exception as exc:
                    result = PakmapResult(False, [f"Could not transcribe the narration: {exc}"])
                else:
                    result = generate_starmap_video(
                        csv_path, voiceover_path, output_path, work_dir=ws.starmap_work_dir, whisper_words=words, images_dir=images_dir,
                        scene_rows=plan_rows, reference_now=reference_now, watermark=watermark, title=title, sound_design=sound_design, pixel_scale=pixel_scale,
                        progress_cb=progress_cb, log=thread_safe_log, cancel_check=self._starmap_cancel.is_set,
                        media_callbacks=dict(on_scene_start=_scene_start, on_scene_complete=_scene_complete, on_scene_generating=_scene_generating,
                                             on_manager_ready=_manager_ready),
                        pexels_api_key=pexels_api_key, flow_engine_manager=flow_engine_manager, flow_settings=flow_settings,
                        flow_video_account_ids=flow_video_account_ids, cinema=cinema,
                    )
            except Exception as exc:
                result = PakmapResult(False, [f"Unexpected error: {exc!r}"])
            self._production_end(prun, result, self._starmap_cancel.is_set())
            self.after(0, lambda: finish(result))

        def finish(result) -> None:
            if starmap_media_only and result.ok and not self._starmap_cancel.is_set():   # the scenes are fetched; nothing was drawn
                self._starmap_running = False
                run, self._starmap_tracking = self._starmap_tracking, None
                self._track_generation_end(run, "completed", output_path=None, validated=False, message="scenes fetched")
                self._refresh_qa_ui(immediate=True)
                if self._scenes_all_ready("starmap"):
                    self._starmap_status_var.set("Every scene is ready. Check them in the Visual Plan, then click Render.")
                    self._append_log("[STARMAP] Every scene is ready. Nothing was rendered yet: click Render to draw the video.\n")
                    self._notify("Scenes ready. Click Render to draw the video.", tone="success")
                else:
                    n = sum(1 for r in self._scene_rows if self._row_status_from_result(r) not in _QA_RENDER_OK)
                    self._starmap_status_var.set(f"{n} scene(s) need attention: Retry, Change source or Skip them in the Visual Plan, then click Generate scenes.")
                    self._append_log(f"[STARMAP] {n} scene(s) need attention before Render. Fix or skip them in the Visual Plan, then click Generate scenes again.\n")
                    self._goto_workflow_view("visual_plan")
                self._sync_primary_cta()
                return
            result = self._export_verified(result)   # never "video ready" for a missing, empty or old file
            self._starmap_running = False
            cancelled = bool(getattr(result, "cancelled", False)) or self._starmap_cancel.is_set()
            self._starmap_cancel.clear()
            run, self._starmap_tracking = self._starmap_tracking, None
            self._track_generation_end(run, "cancelled" if (cancelled and not result.ok) else ("completed" if result.ok else "failed"),
                                       output_path=result.output_path, validated=True, message="\n".join(str(e) for e in (result.errors or [])))
            if cancelled and not result.ok:
                self._starmap_status_var.set("Cancelled")
                self._append_log("[STARMAP] Generation cancelled. Nothing was exported; Generate again to restart.\n")
                self._sync_primary_cta()
                return
            if result.ok:
                self._starmap_status_var.set(f"Done: {result.output_path}")
                self._append_log(f"[STARMAP] Final video: {result.output_path}\n")
                for credit in result.credits:
                    self._append_log(f"[STARMAP] Credit to include: {credit}\n")
                for w in result.warnings:
                    self._append_log(f"[STARMAP] note: {w}\n")
                self._last_output = str(result.output_path)
                try:
                    self._show_preview(str(result.output_path))
                except Exception:
                    pass
                left = list(getattr(result, "unresolved", None) or [])
                extra = (f"\n\n{len(left)} picture(s)/clip(s) could not be fetched and were left out (scene {', '.join(left[:8])}"
                         f"{' …' if len(left) > 8 else ''}). Fix them in the Visual Plan tab and Generate again to add them." if left else "")
                if left:
                    self._starmap_status_var.set(f"Done, {len(left)} picture(s)/clip(s) left out: {result.output_path}")
                    self._refresh_qa_ui(immediate=True)
                messagebox.showinfo("StarMap video ready", f"Saved to:\n{result.output_path}\n\nCredits for the video description are saved next to it ('… - credits.txt')." + extra)
            else:
                self._append_log("[STARMAP] Generation failed:\n" + "\n".join(result.errors) + "\n")
                self._set_starmap_text("Generation stopped:\n\n" + "\n".join(f"  {e}" for e in result.errors))
                if getattr(result, "unresolved", None):
                    self._starmap_status_var.set(f"{len(result.unresolved)} picture(s)/clip(s) need attention — fix them in the Visual Plan tab, then Generate again")
                    self._refresh_qa_ui(immediate=True)
                    self._goto_workflow_view("visual_plan")
                else:
                    self._starmap_status_var.set("Failed — see the plan box and the log")
                self._show_error_dialog("Generation failed", overscaled_failure_summary(result.errors), "\n".join(result.errors) or "Unknown error")
            self._sync_primary_cta()

        threading.Thread(target=worker, daemon=True).start()

    # ---------- Weather (US forecasts; off unless switched on in Settings > General; all of it lives in weather/) ----------

    def _weather_on(self) -> bool:
        """Weather is switched on in Settings (absent = off), decided once per app start. A Weather install that cannot load counts as off."""
        if not hasattr(self, "_weather_on_at_start"):
            on = bool(self._settings.get("weather_enabled", False))
            if on:
                try:
                    import weather.app_section  # noqa: F401
                    if not weather.app_section.enabled(self._settings):  # switched on without the Weather password: stays off
                        on = False
                except Exception as exc:
                    print(f"[WEATHER] Weather is switched on but could not load, so it stays off: {exc!r}")
                    on = False
            self._weather_on_at_start = on
        return self._weather_on_at_start

    def _style_choices(self) -> tuple:
        return self.STYLE_CHOICES + (("Weather",) if self._weather_on() else ())

    # ---------- What If (calm science explainers; all of it lives in whatif/) ----------

    def _build_whatif_section(self, parent, *, row: int) -> None:
        from whatif import app_section

        app_section.build(self, parent, row=row)

    def _whatif_activate(self) -> None:
        if getattr(self, "_whatif_block", None) is not None:
            from whatif import app_section

            app_section.activate(self)

    def _whatif_deactivate(self) -> None:
        if getattr(self, "_whatif_block", None) is not None:
            from whatif import app_section

            app_section.deactivate(self)

    def _restore_whatif(self, ws) -> None:
        if getattr(self, "_whatif_block", None) is not None:
            from whatif import app_section

            app_section.restore(self, ws)

    def _on_whatif_cancel(self) -> None:
        from whatif import app_section

        app_section.cancel(self)

    # ---------- War Documentary (opt-in; all of it lives in cinematic_explainer/war/, imported only when picked) ----------

    def _war_activate(self) -> None:
        from cinematic_explainer.war import app_section

        if getattr(self, "_war_running", False):
            return
        self._pakmap_deactivate()          # also steps Hybrid and StarMap aside, like What If
        if hasattr(self, "_overscaled_enabled_var") and self._overscaled_enabled_var.get():
            self._overscaled_enabled_var.set(False)
            self._overscaled_controls.grid_remove()
        self.generation_mode = "normal"
        if getattr(self, "_war_block", None) is None:
            app_section.build(self, self._view_visual_director.content, row=7)
        self._war_active = True
        app_section.activate(self)

    def _war_deactivate(self) -> None:
        if getattr(self, "_war_active", False):
            self._war_active = False
            block = getattr(self, "_war_block", None)
            if block is not None:
                block.grid_remove()

    # ---------- Health Cinema (opt-in; all of it lives in health_cinema/, imported only when picked) ----------

    def _health_activate(self) -> None:
        from health_cinema import app_section

        if getattr(self, "_health_running", False):
            return
        self._war_deactivate()
        self._pakmap_deactivate()          # also steps Hybrid and StarMap aside, like War Documentary
        if hasattr(self, "_overscaled_enabled_var") and self._overscaled_enabled_var.get():
            self._overscaled_enabled_var.set(False)
            self._overscaled_controls.grid_remove()
        self.generation_mode = "normal"
        if getattr(self, "_health_block", None) is None:
            app_section.build(self, self._view_visual_director.content, row=8)
        self._health_active = True
        app_section.activate(self)

    # ---------- Rep Theory (opt-in; all of it lives in reptheory/, imported only when picked) ----------

    def _reptheory_activate(self) -> None:
        from reptheory import app_section

        if getattr(self, "_rt_running", False):
            return
        self._war_deactivate()
        self._health_deactivate()
        self._pakmap_deactivate()          # also steps Hybrid and StarMap aside, like Health Cinema
        if hasattr(self, "_overscaled_enabled_var") and self._overscaled_enabled_var.get():
            self._overscaled_enabled_var.set(False)
            self._overscaled_controls.grid_remove()
        self.generation_mode = "normal"
        if getattr(self, "_rt_block", None) is None:
            app_section.build(self, self._view_visual_director.content, row=8)
        self._rt_active = True
        app_section.activate(self)

    def _reptheory_deactivate(self) -> None:
        if getattr(self, "_rt_active", False):
            self._rt_active = False
            import visual_bridge

            visual_bridge.clear(self, "reptheory")
            block = getattr(self, "_rt_block", None)
            if block is not None:
                block.grid_remove()

    def _health_deactivate(self) -> None:
        if getattr(self, "_health_active", False):
            self._health_active = False
            import visual_bridge

            visual_bridge.clear(self, "health_cinema")
            block = getattr(self, "_health_block", None)
            if block is not None:
                block.grid_remove()

    def _build_weather_section(self, parent, *, row: int) -> None:
        from weather import app_section

        app_section.build(self, parent, row=row)

    def _weather_activate(self) -> None:
        if getattr(self, "_weather_block", None) is not None:
            from weather import app_section

            app_section.activate(self)

    def _weather_deactivate(self) -> None:
        if getattr(self, "_weather_block", None) is not None:
            from weather import app_section

            app_section.deactivate(self)

    def _restore_weather(self, ws) -> None:
        if getattr(self, "_weather_block", None) is not None:
            from weather import app_section

            app_section.restore(self, ws)

    def _sync_primary_cta_weather(self) -> None:
        from weather import app_section

        app_section.sync_cta(self)

    def _weather_action(self, action: str) -> None:
        from weather import app_section

        {"weather_load": app_section.browse, "weather_fetch": app_section.fetch, "weather_cancel": app_section.cancel}[action](self)

    def _run_weather_generation(self) -> None:
        from weather import app_section

        app_section.run_generation(self)

    def _browse_pakmap_csv(self) -> None:
        if self._pakmap_running:
            messagebox.showinfo("Generation running", "Wait for the current generation to finish before changing the CSV.")
            return
        path = filedialog.askopenfilename(
            title="Select pakMap CSV", filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
            initialdir=str(_browse_start_dir()),
        )
        if not path:
            return
        self._pakmap_base_dir = str(Path(path).resolve().parent)
        self._pakmap_csv_var.set(path)
        if self._load_pakmap_csv(path):
            try:
                from learning.events import note_import as _lrn
                _lrn(self, "pakmap", path=path, final_path=self._workspace.pakmap_csv_path)
            except Exception:
                pass
            self._pakmap_enabled_var.set(True)
            self._on_pakmap_toggle()
        else:
            try:
                from learning.events import note_import_failed as _lrn
                _lrn(self, "pakmap", path=path)
            except Exception:
                pass

    def _load_pakmap_csv(self, path: str) -> bool:
        """Read the script (fast, no narration needed) and say what is in it. Timing and places are checked by
        Check plan / Generate, which need the voiceover."""
        from collections import Counter

        from pakmap.schema import CsvError, parse_csv

        try:
            rows, warns = parse_csv(path)
        except CsvError as exc:
            self._set_pakmap_plan_text("The CSV has problems:\n\n" + "\n".join(f"  {p}" for p in exc.problems))
            self._pakmap_status_var.set("Fix the CSV and choose it again.")
            self._sync_primary_cta()
            return False
        except OSError as exc:
            messagebox.showerror("Cannot read CSV", f"The CSV could not be read:\n{exc}" + "\n\nNothing in the project was changed. Check that the file still exists, is not open in another app and is saved as CSV (UTF-8), then load it again.")
            return False
        items = sorted({r.item_no for r in rows})
        kinds = Counter(r.layer_type for r in rows)
        lines = [f"{len(rows)} rows in {len(items)} item(s): " + ", ".join(f"{n} {k}" for k, n in sorted(kinds.items())), ""]
        lines += [f"WARNING: {w}" for w in warns]
        lines += ["", "Click Check plan to see where each layer lands in the narration."]
        self._set_pakmap_plan_text("\n".join(lines))
        self._pakmap_status_var.set(f"Loaded {Path(path).name}")
        self._populate_pakmap_visual_plan(path)
        self._sync_primary_cta()
        return True

    def _populate_pakmap_visual_plan(self, path: str) -> None:
        """Feed the EXISTING Visual Plan table with the pictures this script asks for (stock / Flow / YouTube references),
        one row per use, so they are inspected and changed with the table's own Retry / Change source / Skip / Local clip
        actions. Map layers (fills, markers, lines) are not rows: they have nothing to replace and stay in the plan text.
        Asset state comes back from the project's manifest, like the other styles."""
        from providers.base import SceneRow

        try:
            from pakmap.app_integration import visual_plan_dicts

            dicts = visual_plan_dicts(path)
        except Exception as exc:
            self._append_log(f"[PAKMAP] Could not list the script's pictures for the Visual Plan: {exc}\n")
            dicts = []
        self._scene_rows = [SceneRow.from_csv_row(d) for d in dicts]
        self._scene_rows_owner = "pakmap"
        self._pakmap_row_text = {str(d["scene_number"]): d["script_segment"] for d in dicts}
        self._scene_preview_cache_sig = None
        self._asset_results = {k: v for k, v in self._asset_results.items() if k in {_scene_key(r.scene_number) for r in self._scene_rows}}
        if self._workspace is not None:
            self._hydrate_overscaled_assets_from_manifest(self._workspace.pakmap_images_dir)
        self._render_scene_rows()
        self._refresh_assets_cta()

    def _clear_pakmap_visual_plan(self) -> None:
        """pakMap steps aside: take its pictures out of the shared table (the next style fills it itself)."""
        if getattr(self, "_scene_rows_owner", None) != "pakmap":
            return
        self._scene_rows_owner = None
        self._scene_rows = []
        self._scene_preview_cache_sig = None
        self._render_scene_rows()

    def _label_pakmap_rows(self, times: dict, lines: dict) -> None:
        """After Check plan: put the second each picture appears at the front of its Visual Plan row."""
        if getattr(self, "_scene_rows_owner", None) != "pakmap":
            return
        for scene in self._scene_rows:
            line = lines.get(str(scene.scene_number))
            base = self._pakmap_row_text.get(str(scene.scene_number), scene.script_segment)
            t = times.get(line)
            scene.script_segment = f"{int(t // 60)}:{int(t % 60):02d}  {base}" if t is not None else base
        self._render_scene_rows()

    def _pakmap_get_words(self, voiceover_path: Path, whisper_model: str, whisper_state_dir, log) -> list:
        """The narration's word times: the project's cached alignment when there is one, else Whisper (the same
        cache and call the other styles use). Raises RuntimeError with a plain message when there are none.

        Every source is checked against the voiceover's length: words that stop long before the audio ends are a broken
        transcription (an mp3 with a damaged frame was heard as its first 18 s, 2026-10-16), never reused or saved, and
        a fresh one that is still short stops with a message instead of squeezing the whole plan into those seconds."""
        from pakmap.app_integration import voiceover_duration

        try:
            mtime = Path(voiceover_path).stat().st_mtime
        except OSError:
            mtime = 0
        try:
            audio_len = float(voiceover_duration(voiceover_path) or 0.0)
        except Exception:
            audio_len = 0.0

        def short(ws) -> bool:
            """The words stop more than 30 s (or a quarter of the voiceover) before the audio does."""
            if not ws or audio_len <= 0:
                return False
            return float(ws[-1][2]) < audio_len - max(30.0, 0.25 * audio_len)

        if self._pakmap_words and self._pakmap_words[0] == str(voiceover_path) and self._pakmap_words[1] == mtime \
                and not short(self._pakmap_words[2]):
            return self._pakmap_words[2]
        words = None
        if whisper_state_dir is not None:
            cached = get_cached_whisper_words(whisper_state_dir, voiceover_path)
            if cached:
                cached = [(w, float(s), float(e)) for w, s, e in cached]
                if not short(cached):
                    words = cached
                    log("[pakMap] Reusing cached word alignment for narration timing.")
        # the narration's own word file: a restart (or another style) reuses it instead of transcribing a long voiceover again
        words_file = Path(whisper_state_dir) / "narration_words.json" if whisper_state_dir is not None else None
        from smart_editing import _audio_fingerprint
        key = f"{_audio_fingerprint(voiceover_path)}:{whisper_model}"
        if words is None and words_file is not None and words_file.is_file():
            try:
                saved = json.loads(words_file.read_text(encoding="utf-8"))
                if saved.get("key") == key and saved.get("words"):
                    got = [(str(w), float(s), float(e)) for w, s, e in saved["words"]]
                    if short(got):
                        log(f"[pakMap] The saved word timing covers only {got[-1][2]:.0f}s of a {audio_len:.0f}s voiceover: transcribing again.")
                    else:
                        words = got
                        log("[pakMap] Reusing this voiceover's saved word timing.")
            except (OSError, ValueError, TypeError):
                words = None
        # the voiceover is already being read in the background (_whisper_warm, started when it was picked): wait for that run instead of
        # starting a second Whisper on the same file (Load beat CSV right after picking a long voiceover ran two at once, each half as fast)
        _bg = getattr(self, "_whisper_job", None)
        if words is None and _bg and _bg["thread"] is not threading.current_thread() and _bg["thread"].is_alive() \
                and _bg["key"] == (_audio_fingerprint(voiceover_path), str(whisper_model)):
            log("Waiting for the voiceover reading that is already running in the background…")
            _bg_t0 = time.time()   # wait in short steps and say how far it is: a silent wait on a long voiceover looked frozen for 25 min
            while _bg["thread"].is_alive() and time.time() - _bg_t0 < 3600:
                _bg["thread"].join(timeout=30)
                if _bg["thread"].is_alive():
                    log(f"Still reading the voiceover ({int(time.time() - _bg_t0) // 60} min so far) {_bg.get('last') or ''}".rstrip())
            _bg["thread"].join(timeout=3600)
            if _bg.get("words") and not short(_bg["words"]):
                words = [(str(w), float(s), float(e)) for w, s, e in _bg["words"]]
        if words is None:
            log(f"Transcribing the narration with Whisper ({whisper_model}) to time the script: a long voiceover takes a few minutes…")
            try:
                words = vg.transcribe_audio(str(voiceover_path), whisper_model)
            except SystemExit as exc:
                # transcribe_audio ends the process on failure; in a worker thread that would skip every handler and leave the panel busy forever
                raise RuntimeError(str(exc.code or "the narration could not be transcribed")) from None
            log(f"Narration transcribed: {len(words or [])} words.")
            if short(words):
                raise RuntimeError(
                    f"the voiceover could only be heard up to {words[-1][2]:.0f}s of its {audio_len:.0f}s (the file is probably damaged "
                    f"there). Export it again as a new mp3 or wav, choose it as the voiceover, and Generate again.")
            if words and words_file is not None:
                try:
                    words_file.parent.mkdir(parents=True, exist_ok=True)
                    words_file.write_text(json.dumps({"key": key, "words": [[str(w), float(s), float(e)] for w, s, e in words]}), encoding="utf-8")
                except (OSError, TypeError, ValueError):
                    pass
        if not words:
            raise RuntimeError("the narration produced no words to anchor the script to")
        self._pakmap_words = (str(voiceover_path), mtime, words)
        return words

    def _check_pakmap_plan(self) -> None:
        """Compile the script against the narration and show the plan report (no rendering)."""
        if self._pakmap_running or self._pakmap_checking:
            return
        csv_path = self._pakmap_csv_var.get().strip()
        if not csv_path or not Path(csv_path).is_file():
            messagebox.showinfo("Check plan", "Choose a pakMap CSV first.")
            return
        voiceover_path = self._current_voiceover_path()
        if voiceover_path is None:
            messagebox.showinfo("Check plan", "Select or import a voiceover first (the same voiceover control as the other styles).")
            return
        whisper_model = self.model_var.get().strip() or "base"
        whisper_state_dir = getattr(self._workspace, "state_dir", None) if self._workspace is not None else None
        base_dir = self._pakmap_base_dir or str(Path(csv_path).resolve().parent)
        watermark = self._pakmap_watermark()
        sound_design = bool(self._pakmap_sound_var.get())
        auto_gfx = bool(self._pakmap_auto_gfx_var.get())
        doc_style = bool(self._settings.get("doc_style", False))   # Graphics tab "Doc Style": the News Doc look for tags, titles and numbers
        check_images_dir = self._workspace.pakmap_images_dir if self._workspace is not None else None
        self._pakmap_checking = True
        self._pakmap_check_btn.configure(state="disabled")
        self._pakmap_status_var.set("Reading the narration…")

        def post(fn) -> None:
            self.after(0, fn)

        def worker() -> None:
            from pakmap.app_integration import check_pakmap_plan, plan_pakmap_sound, voiceover_duration

            try:
                words = self._pakmap_get_words(voiceover_path, whisper_model, whisper_state_dir, lambda m: post(lambda: self._append_log(m + "\n")))
                res, report, problems = check_pakmap_plan(csv_path, words, duration=voiceover_duration(voiceover_path), base_dir=base_dir, watermark=watermark, images_dir=check_images_dir,
                                                          auto_templates=auto_gfx, doc_style=doc_style, guard=doc_style)
                if report is not None:
                    text = report.to_text()
                else:
                    from pakmap.app_integration import friendly_problems

                    nice = friendly_problems(csv_path, problems)
                    text = "\n".join(f"ERROR: {p}" for p in nice) + "\n\nTechnical details:\n" + "\n".join(f"  {p}" for p in problems)
                if res is not None:
                    try:
                        text += "\n\n" + plan_pakmap_sound(res, enabled=sound_design).to_text()
                    except Exception as exc:
                        text += f"\n\nSound design could not be planned: {exc}"
                status = "Plan is ready." if res is not None else "The plan has problems: fix the CSV."
                if report is not None:
                    from pakmap.app_integration import row_times
                    from pakmap.schema import parse_csv as _pcsv
                    from pakmap.sourcing import find_occurrences as _focc

                    _occ = _focc(_pcsv(csv_path)[0])
                    post(lambda t=row_times(report), ln={str(o.scene_number): o.line for o in _occ}: self._label_pakmap_rows(t, ln))
            except Exception as exc:
                text, status = f"Could not check the plan: {exc}", "Could not check the plan."
            post(lambda: finish(text, status))

        def finish(text: str, status: str) -> None:
            self._pakmap_checking = False
            self._pakmap_check_btn.configure(state="normal")
            self._set_pakmap_plan_text(text)
            self._pakmap_status_var.set(status)

        threading.Thread(target=worker, daemon=True).start()

    def _sync_primary_cta_pakmap(self) -> None:
        if self._pakmap_running:
            if self._pakmap_cancel.is_set():
                self._cta_action = "pakmap_cancel"
                self.stage_var.set("GENERATING")
                self.hint_var.set("Stopping…")
                self._set_generate_btn(state="disabled", text="Stopping…")
                return
            self._cta_action = "pakmap_cancel"
            self.stage_var.set("GENERATING")
            self.hint_var.set("Generating — the CSV and style are locked until it finishes. Click Stop to cancel.")
            self._set_generate_btn(state="normal", text="Stop")
            return
        if self._workspace is None:
            self._cta_action = "picker"
            self.stage_var.set("SETUP")
            self.hint_var.set("Choose a project to get started.")
            self._set_generate_btn(state="normal", text="Choose project")
            return
        csv_path = self._pakmap_csv_var.get().strip()
        if not csv_path or not Path(csv_path).is_file():
            self._cta_action = "pakmap_import_csv"
            self.stage_var.set("PLAN")
            self.hint_var.set("Import a pakMap CSV to load the plan.")
            self._set_generate_btn(state="normal", text="Import pakMap CSV")
            return
        if self._current_voiceover_path() is None:
            self._cta_action = "import_audio"
            self.stage_var.set("PLAN")
            self.hint_var.set("Select or import a voiceover to continue.")
            self._set_generate_btn(state="normal", text="Import Voiceover")
            return
        self._cta_action = "generate"
        self.stage_var.set("GENERATE")
        self.hint_var.set("Ready — click Generate to render the pakMap video.")
        self._set_generate_btn(state="normal", text="Generate")
        if getattr(self, "_scene_rows_owner", None) == "pakmap" and self._scene_rows:   # a plan with pictures: fetch them all, then Render
            if self._scenes_all_ready("pakmap"):
                self.stage_var.set("RENDER")
                self.hint_var.set("Every scene is ready — click Render to draw the pakMap video.")
                self._set_generate_btn(state="normal", text="Render")
            else:
                self.hint_var.set("Click Generate scenes: the pictures and clips are fetched first, then you click Render.")
                self._set_generate_btn(state="normal", text="Generate scenes")

    def _on_pakmap_cancel(self) -> None:
        if not self._pakmap_running or self._pakmap_cancel.is_set():
            return
        self._pakmap_cancel.set()
        self._append_log("[PAKMAP] Stop requested — cancelling the current step…\n")
        run_manager = getattr(self, "_pakmap_run_manager", None)
        if run_manager is not None:  # a picture batch in progress stops now, not at the next stage boundary
            try:
                run_manager.request_cancel()
            except Exception as exc:
                self._append_log(f"[PAKMAP] Could not signal the picture batch to stop: {exc}\n")
        try:
            from hardware.process_registry import get_registry

            get_registry().terminate_owned(owner="pakmap_render")
            get_registry().terminate_owned(owner="overscaled_render")  # the shared encoder step that adds the narration
        except Exception as exc:
            self._append_log(f"[PAKMAP] Could not stop the running renderer: {exc}\n")
        self._sync_primary_cta()

    def _run_pakmap_generation(self) -> None:
        """The pakMap branch of the SHARED _on_generate() entry point (generation_mode == "pakmap")."""
        if self._pakmap_running:
            return
        csv_path = self._pakmap_csv_var.get().strip()
        if not csv_path or not Path(csv_path).is_file():
            messagebox.showerror("Cannot start", "Choose a valid pakMap CSV file first.")
            return
        if self._workspace is None:
            messagebox.showerror("Cannot start", "Create or choose a project first.")
            return
        voiceover_path = self._current_voiceover_path()
        if voiceover_path is None:
            messagebox.showerror("Cannot start", "Select or import a voiceover first (same voiceover control used for the other styles).")
            return
        # The script lives in the project (like the Overscaled CSV), and so does the folder its pictures are relative to.
        base_dir = self._pakmap_base_dir or str(Path(csv_path).resolve().parent)
        try:
            persisted = self._workspace.copy_pakmap_csv_in(Path(csv_path))
        except OSError as exc:
            messagebox.showerror("Cannot start", f"Could not save the pakMap CSV into the project:\n{exc}")
            return
        self._pakmap_base_dir = base_dir
        self._pakmap_csv_var.set(str(persisted))
        self._save_pakmap_settings()

        output_path = self._workspace.next_pakmap_final_path()
        self.output_var.set(str(output_path))
        work_dir = self._workspace.pakmap_work_dir
        whisper_model = self.model_var.get().strip() or "base"
        whisper_state_dir = getattr(self._workspace, "state_dir", None)
        watermark = self._pakmap_watermark()
        sound_design = bool(self._pakmap_sound_var.get())
        auto_gfx = bool(self._pakmap_auto_gfx_var.get())
        doc_style = bool(self._settings.get("doc_style", False))   # Graphics tab "Doc Style": the News Doc look for tags, titles and numbers
        pixel_scale = self._export_pixel_scale()
        title = getattr(self._workspace, "title", "") or ""

        # Pictures named by source in the script are the Visual Plan table's rows and go through the existing providers. Read the
        # stock key and start Flow here on the main thread, and only when something would be generated with Flow (credits): ask
        # first. Pictures already saved, including the ones the user replaced in the table, are reused and cost nothing.
        pexels_api_key = self.pexels_key_var.get().strip() or os.environ.get("PEXELS_API_KEY", "")
        flow_engine_manager = None
        flow_video_account_ids = None
        plan_rows = list(self._scene_rows) if getattr(self, "_scene_rows_owner", None) == "pakmap" else None
        images_dir = self._workspace.pakmap_images_dir
        try:
            from asset_manager import AssetManifest as _PmManifest

            _man = _PmManifest(images_dir) if images_dir.is_dir() else None
            _new_flow = [
                r for r in (plan_rows or [])
                if (SceneAssetRouter.classify(r) in (AssetSource.FLOW_IMAGE, AssetSource.FLOW_VIDEO))
                and not (_man is not None and (_man.get(r.scene_number) or {}).get("status") == "complete")
            ]
        except Exception:
            _new_flow = []
        if _new_flow:
            if not messagebox.askyesno(
                "Generate pictures with Flow?",
                f"{len(_new_flow)} picture(s)/clip(s) in this script will be generated with Flow, which uses Flow credits:\n\n"
                + "\n".join(f"- {(r.prompt or r.stock)[:70]}" for r in _new_flow[:6]) + ("\n- ..." if len(_new_flow) > 6 else "")
                + "\n\nPictures already saved (or replaced in the Visual Plan) are reused. Continue?",
            ):
                return
            flow_engine_manager = self._get_flow_engine_manager()
            flow_video_account_ids = self._video_account_ids()

        self._pakmap_cancel.clear()
        self._pakmap_running = True
        self._pakmap_tracking = self._track_generation_start("pakmap")
        self._sync_primary_cta()
        self._pakmap_status_var.set("Starting pakMap generation…")
        self._append_log("Starting pakMap generation…\n")

        def progress_cb(message: str, fraction: float) -> None:
            def apply() -> None:
                self._pakmap_status_var.set(f"{message} ({int(fraction * 100)}%)")
                self.hint_var.set(f"{message} ({int(fraction * 100)}%)")
                self._export_progress(fraction, message)
            self.after(0, apply)

        def thread_safe_log(message: str) -> None:
            self.after(0, lambda: self._append_log(f"{message}\n"))

        # The Visual Plan rows update live, through the same queue messages the other styles' asset steps use.
        def _pm_scene_start(scene, source) -> None:
            if source in (AssetSource.FLOW_IMAGE, AssetSource.FLOW_VIDEO):
                self._ui_queue.put(("scene_busy", (scene.scene_number, "waiting")))
            else:
                self._ui_queue.put(("scene_busy", (scene.scene_number, _scene_busy_kind(source))))

        def _pm_scene_generating(scene) -> None:
            self._ui_queue.put(("scene_busy", (scene.scene_number, "generating")))

        def _pm_scene_complete(scene, result) -> None:
            self._ui_queue.put(("scene_asset", (scene.scene_number, result)))

        def _pm_manager_ready(manager) -> None:
            # per-picture actions taken in the table while this run is going reach this real manager
            self._apply_footage_quality(manager)   # called before any scene is fetched
            self._asset_manager = manager
            self._pakmap_run_manager = manager

        self._pakmap_run_manager = None
        # Generate fetches the scenes and stops; Render (every scene ready) draws the video. No pictures in the plan: draw at once.
        pakmap_media_only = bool(plan_rows) and not self._scenes_all_ready("pakmap")
        if pakmap_media_only:
            self._append_log("[PAKMAP] Getting the scenes: the video is drawn when you click Render once they are all ready.\n")

        def worker() -> None:
            from pakmap.app_integration import PakmapResult, generate_pakmap_video

            if pakmap_media_only:
                import functools

                generate_pakmap_video = functools.partial(generate_pakmap_video, media_only=True)
            prun = self._production_begin("pakmap")

            try:
                try:
                    words = self._pakmap_get_words(voiceover_path, whisper_model, whisper_state_dir, thread_safe_log)
                except Exception as exc:
                    result = PakmapResult(False, [f"Could not transcribe the narration: {exc}"])
                else:
                    result = generate_pakmap_video(
                        persisted, voiceover_path, output_path, work_dir=work_dir, whisper_words=words, base_dir=base_dir,
                        watermark=watermark, title=title, progress_cb=progress_cb, log=thread_safe_log,
                        cancel_check=self._pakmap_cancel.is_set, sound_design=sound_design, auto_templates=auto_gfx, doc_style=doc_style, guard=doc_style,
                        pexels_api_key=pexels_api_key, flow_engine_manager=flow_engine_manager,
                        flow_video_account_ids=flow_video_account_ids, scene_rows=plan_rows, media_dir=images_dir, pixel_scale=pixel_scale,
                        media_callbacks=dict(on_scene_start=_pm_scene_start, on_scene_complete=_pm_scene_complete,
                                             on_scene_generating=_pm_scene_generating, on_manager_ready=_pm_manager_ready),
                    )
            except Exception as exc:
                result = PakmapResult(False, [f"Unexpected error: {exc!r}"])
            self._production_end(prun, result, self._pakmap_cancel.is_set())
            self.after(0, lambda: finish(result))

        def finish(result) -> None:
            if pakmap_media_only and result.ok and not self._pakmap_cancel.is_set():   # the scenes were fetched; nothing was drawn
                self._pakmap_running = False
                run, self._pakmap_tracking = self._pakmap_tracking, None
                self._track_generation_end(run, "completed", output_path=None, validated=False, message="scenes fetched")
                self._refresh_qa_ui(immediate=True)
                if self._scenes_all_ready("pakmap"):
                    n = getattr(result, "media_ready", 0)
                    self._pakmap_status_var.set(f"All {n} scene(s) are ready. Check them in the Visual Plan, then click Render.")
                    self._append_log(f"[PAKMAP] All {n} scene(s) are ready. Nothing was rendered yet: click Render to draw the video.\n")
                    self._notify("Scenes ready. Click Render to draw the video.", tone="success")
                else:
                    bad = sum(1 for r in self._scene_rows if self._row_status_from_result(r) not in _QA_RENDER_OK)
                    self._pakmap_status_var.set(f"{bad} scene(s) need attention — fix them in the Visual Plan tab, then Generate scenes again")
                    self._append_log(f"[PAKMAP] {bad} scene(s) are not ready: Retry, Change source or Skip them in the Visual Plan, then Generate scenes again.\n")
                    self._goto_workflow_view("visual_plan")
                self._sync_primary_cta()
                return
            result = self._export_verified(result)   # never "video ready" for a missing, empty or old file
            self._pakmap_running = False
            cancelled = bool(getattr(result, "cancelled", False)) or self._pakmap_cancel.is_set()
            self._pakmap_cancel.clear()
            tracking_run, self._pakmap_tracking = self._pakmap_tracking, None
            self._track_generation_end(
                tracking_run, "cancelled" if (cancelled and not result.ok) else ("completed" if result.ok else "failed"),
                output_path=result.output_path, validated=True, message="\n".join(str(e) for e in (result.errors or [])),
            )
            if result.report is not None:
                self._set_pakmap_plan_text(result.report.to_text())
            if cancelled and not result.ok:
                self._pakmap_status_var.set("Cancelled")
                self._append_log("[PAKMAP] Generation cancelled. Nothing was exported; Generate again to restart.\n")
                self._sync_primary_cta()
                return
            if result.ok:
                self._pakmap_status_var.set(f"Done, but sound design failed (narration only): {result.output_path}" if getattr(result, "sound_failed", None)
                                            else f"Done: {result.output_path}")
                self._append_log(f"[PAKMAP] Final video: {result.output_path}\n")
                for credit in result.credits:
                    self._append_log(f"[PAKMAP] Credit to include: {credit}\n")
                plan = getattr(result, "audio", None)
                for sid, what in sorted((getattr(plan, "missing", None) or {}).items()):
                    self._append_log(f"[PAKMAP] Missing sound {sid}: {what}\n")
                self._last_output = str(result.output_path)
                try:
                    self._show_preview(str(result.output_path))
                except Exception:
                    pass
                if not self._sound_failed_notice("PAKMAP", "pakMap", result):
                    messagebox.showinfo(
                        "pakMap video ready",
                        f"Saved to:\n{result.output_path}\n\nCredits for the video description are saved next to it ('… - credits.txt').",
                    )
            else:
                self._append_log("[PAKMAP] Generation failed:\n" + "\n".join(result.errors) + "\n")
                if getattr(result, "unresolved", None):
                    # pictures that could not be found: fix them where every style fixes them, in the Visual Plan table
                    n = len(result.unresolved)
                    self._pakmap_status_var.set(f"{n} picture(s) need attention — fix them in the Visual Plan tab, then Generate again")
                    self._refresh_qa_ui(immediate=True)
                    self._goto_workflow_view("visual_plan")
                else:
                    self._pakmap_status_var.set("Failed — see the plan box and the log")
                from pakmap.app_integration import friendly_problems

                nice = friendly_problems(persisted, result.errors)
                self._show_error_dialog("Generation failed", overscaled_failure_summary(nice), "\n".join(result.errors) or "Unknown error")
            self._sync_primary_cta()

        threading.Thread(target=worker, daemon=True).start()

    def _build_scenes_workspace(self, parent=None) -> None:
        right = parent if parent is not None else ctk.CTkFrame(self, fg_color=_PANEL_ALT, corner_radius=0)
        if parent is None:
            right.grid(row=1, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(0, weight=0)
        right.grid_rowconfigure(1, weight=1)
        self._right_panel = right

        # Compact production toolbar — one line, no duplicate titles.
        act_header = ctk.CTkFrame(right, fg_color="transparent", height=44)
        act_header.grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 6))
        # grows when the summary wraps to a third line (minsize keeps the usual 44 px)
        act_header.grid_columnconfigure(1, weight=1)
        act_header.grid_rowconfigure(0, minsize=44)
        visuals_title = ctk.CTkLabel(
            act_header, text="Visuals",
            font=ctk.CTkFont(size=22, weight="bold"), text_color=_TEXT,
        )
        visuals_title.grid(row=0, column=0, sticky="w")
        self._scenes_counts_label = ctk.CTkLabel(
            act_header, textvariable=self.scenes_summary_var,
            font=ctk.CTkFont(size=11), text_color=_MUTED,
            wraplength=520, justify="left", anchor="w",
        )
        self._scenes_counts_label.grid(row=0, column=1, sticky="ew", padx=(10, 6))
        self._error_nav = ctk.CTkFrame(act_header, fg_color="transparent")
        self._error_nav.grid(row=0, column=2, sticky="e", padx=(0, 4))
        self.goto_error_btn = ctk.CTkButton(
            self._error_nav, text="Go to error", width=96, height=_ui_theme.CONTROL_H_SM,
            fg_color=_WARNING, hover_color="#D97706", text_color="#111317",  # fixed dark-on-amber, not a theme token
            font=ctk.CTkFont(size=11, weight="bold"), corner_radius=4,
            command=self._go_to_error,
        )
        self.goto_error_btn.pack(side="left", padx=(0, 4))
        self.prev_error_btn = _make_button(self._error_nav, "←", self._prev_error, size="sm", width=28)
        self.prev_error_btn.pack(side="left")
        ctk.CTkLabel(
            self._error_nav, textvariable=self.error_pos_var, font=ctk.CTkFont(size=11),
            text_color=_MUTED, width=44,
        ).pack(side="left", padx=2)
        self.next_error_btn = _make_button(self._error_nav, "→", self._next_error, size="sm", width=28)
        self.next_error_btn.pack(side="left")
        self._error_nav.grid_remove()

        self._select_by_source_btn = _make_button(act_header, "Select by source ▾", self._open_select_by_source_menu,
                                                  width=140, font=ctk.CTkFont(size=11))
        self._select_by_source_btn.grid(row=0, column=3, sticky="e", padx=(0, 4))

        self._overflow_btn = _make_button(act_header, "⋯", self._open_workspace_overflow, width=34,
                                          text_color=_MUTED, font=ctk.CTkFont(size=14))
        self._overflow_btn.grid(row=0, column=4, sticky="e")
        try:
            from ui.tooltip import attach as _attach_tip

            # Icon-only buttons say what they do on hover.
            _attach_tip(self._overflow_btn, "More: clear plan, clean up downloaded assets, activity log")
            _attach_tip(self.prev_error_btn, "Previous scene that needs attention")
            _attach_tip(self.next_error_btn, "Next scene that needs attention")
        except Exception:
            pass

        # The summary wraps to the space left beside the title and buttons. Measuring the label itself does not work:
        # its column is squeezed under the buttons, so it never learns it is too wide and the text runs behind them.
        def _fit_summary(_event=None) -> None:
            label = self._scenes_counts_label
            try:
                taken = visuals_title.winfo_reqwidth() + self._select_by_source_btn.winfo_reqwidth() + self._overflow_btn.winfo_reqwidth()
                if self._error_nav.winfo_ismapped():
                    taken += self._error_nav.winfo_reqwidth() + 4
                width = act_header.winfo_width()
                if width <= 1:
                    return   # not laid out yet
                scale = label._get_widget_scaling()   # CTk scales wraplength itself
                free = (width - taken - 10 - 6 - 4 - 8) / scale   # paddings of columns 1 and 3, plus a margin
                below = free < 160   # too narrow beside the buttons (small window, "Go to error" showing): own line under the title
                if below:
                    label.grid(row=1, column=0, columnspan=5, sticky="ew", padx=(0, 6), pady=(2, 0))
                    wrap = max(120, int((width - 8) / scale))
                else:
                    label.grid(row=0, column=1, columnspan=1, sticky="ew", padx=(10, 6), pady=0)
                    wrap = int(free)
                if int(label.cget("wraplength") or 0) != wrap:
                    label.configure(wraplength=wrap)
            except Exception:
                pass

        act_header.bind("<Configure>", _fit_summary, add="+")
        self._error_nav.bind("<Map>", _fit_summary, add="+")
        self._error_nav.bind("<Unmap>", _fit_summary, add="+")

        # Hidden compatibility widgets (state still updated by existing helpers).
        self.cleanup_assets_btn = ctk.CTkButton(
            right, text="Cleanup", width=1, height=1,
            command=self._on_cleanup_downloaded_assets, state="disabled",
        )
        self.log_toggle_btn = ctk.CTkButton(
            right, text="Activity ▸", width=1, height=1,
            command=self._toggle_activity_log,
        )

        scenes_wrap = ctk.CTkFrame(right, fg_color=_CARD, corner_radius=10, border_width=1, border_color=_BORDER)
        scenes_wrap.grid(row=1, column=0, sticky="nsew", padx=18, pady=(0, 14))
        scenes_wrap.grid_columnconfigure(0, weight=1)
        scenes_wrap.grid_rowconfigure(2, weight=1)
        self._scenes_wrap = scenes_wrap

        # Compatibility: filter API still exists but search UI was removed.
        self.scene_search_entry = None
        self.scene_search_var.set("")

        self._qa_bulk_progress_label = ctk.CTkLabel(
            scenes_wrap, textvariable=self.qa_bulk_progress_var,
            font=ctk.CTkFont(size=11), text_color=_COPPER, anchor="w",
        )
        self._qa_bulk_progress_label.grid(row=0, column=0, sticky="ew", padx=8, pady=0)
        self._qa_bulk_progress_label.grid_remove()

        self._scenes_empty_label = ctk.CTkLabel(
            scenes_wrap,
            text="\u25A6\n\nNo scenes yet\n"
                 "Analyze a script or import a visual-plan CSV on the Script page,\n"
                 "and every scene appears here with its visual and status.",
            text_color=_MUTED, font=ctk.CTkFont(size=13), justify="center", anchor="center",
            wraplength=440,  # the longest style hints were cut off at the edge on some fonts
        )
        self._scenes_empty_label.grid(row=1, column=0, sticky="ew", padx=12, pady=(80, 2))

        self._scenes_list = ctk.CTkScrollableFrame(
            scenes_wrap, fg_color="transparent",
            scrollbar_button_color=_BORDER, scrollbar_button_hover_color=_ACCENT,
        )
        self._scenes_list.grid(row=2, column=0, sticky="nsew", padx=4, pady=(0, 4))
        self._scenes_list.grid_columnconfigure(0, weight=1)

        # Details live in the shell inspector (cannot reparent into CTkScrollableFrame).
        insp_parent = getattr(getattr(self, "_shell", None), "inspector_body", None)
        details_col = ctk.CTkFrame(
            insp_parent if insp_parent is not None else scenes_wrap,
            fg_color="transparent", corner_radius=4, border_width=0,
        )
        self._details_panel = details_col
        if insp_parent is not None:
            details_col.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
            insp_parent.grid_rowconfigure(0, weight=1)
        # Phase 2 item I: lightweight selected-scene preview — a static
        # image of the resolved asset (still images only; see
        # _scene_thumbnail_image). No new media-playback engine: full
        # play/pause/seek over the rendered timeline stays deferred (see
        # the Phase 2 report's PREVIEW note).
        self._inspector_preview_label = ctk.CTkLabel(details_col, text="", height=120)
        self._inspector_preview_label.pack(fill="x", padx=8, pady=(6, 0))
        self._inspector_preview_label.pack_forget()

        self.details_title_var = ctk.StringVar(value="Selected scene")
        ctk.CTkLabel(
            details_col, textvariable=self.details_title_var, font=ctk.CTkFont(size=11, weight="bold"),
            text_color=_ui_theme.TEXT_TERTIARY, anchor="w",
        ).pack(fill="x", padx=8, pady=(4, 0))
        self._details_text_label = ctk.CTkLabel(
            details_col, textvariable=self.details_text_var, font=ctk.CTkFont(size=12),
            text_color=_TEXT, anchor="nw", justify="left", wraplength=200,
        )
        self._details_text_label.pack(fill="both", expand=True, padx=8, pady=(4, 10))
        ctk.CTkLabel(
            details_col, text="ACTIONS", font=ctk.CTkFont(size=11, weight="bold"),
            text_color=_ui_theme.TEXT_TERTIARY, anchor="w",
        ).pack(fill="x", padx=8, pady=(4, 2))
        self._bind_responsive_wrap(self._details_text_label, pad=24)
        details_actions = ctk.CTkFrame(details_col, fg_color="transparent")
        details_actions.pack(fill="x", padx=8, pady=(0, 6))
        self._details_actions = details_actions
        # Inspector actions use the shared roles at the standard control height: secondary for ordinary
        # actions, primary for Regenerate, danger (red outline) for Skip and Stop.
        self.details_source_btn = _make_button(details_actions, "Change source", lambda: self._details_action("change_source"),
                                               width=90, font=ctk.CTkFont(size=11))
        self.details_local_btn = _make_button(details_actions, "Use local clip", lambda: self._details_action("local_clip"),
                                              width=90, font=ctk.CTkFont(size=11))
        self.details_open_btn = _make_button(details_actions, "Open", lambda: self._details_action("open"),
                                             width=70, text_color=_SUCCESS, font=ctk.CTkFont(size=11, weight="bold"))
        self.details_open_btn._inspector_show = False
        self.details_retry_btn = _make_button(details_actions, "Regenerate", lambda: self._details_action("retry"),
                                              variant="primary", width=70, font=ctk.CTkFont(size=11, weight="bold"))
        self.details_alt_btn = _make_button(details_actions, "Alternative", lambda: self._details_action("alternative"),
                                            width=70, font=ctk.CTkFont(size=11))
        self.details_skip_btn = _make_button(details_actions, "Skip", lambda: self._details_action("skip"),
                                             variant="danger", width=70, font=ctk.CTkFont(size=11, weight="bold"))
        self.details_stop_btn = _make_button(details_actions, "Stop", lambda: self._details_action("cancel"),
                                             variant="danger", width=70, font=ctk.CTkFont(size=11, weight="bold"))
        self.details_stop_btn.configure(state="disabled")
        details_actions.bind("<Configure>", self._on_inspector_configure, add="+")
        self._layout_inspector_actions()


        self._issues_drawer = ctk.CTkFrame(right, fg_color=_CARD, corner_radius=10, border_width=1, border_color=_BORDER)
        qa_bulk = ctk.CTkFrame(self._issues_drawer, fg_color="transparent")
        qa_bulk.pack(fill="x", padx=10, pady=(8, 4))
        # first in the row so it is always visible: select every scene that needs attention, then change all their sources at once
        # One row of small (CONTROL_H_SM) buttons in the shared roles: primary for the two main moves,
        # danger for the skip actions, secondary for the rest.
        self.select_issues_btn = _make_button(qa_bulk, "Select all issues", self._select_all_failed,
                                              variant="primary", size="sm", width=130)
        self.select_issues_btn.pack(side="left", padx=(0, 4))
        self.source_selected_btn = _make_button(qa_bulk, "Change source…", self._change_source_for_focused,
                                                size="sm", width=130, state="disabled")
        self.source_selected_btn.pack(side="left", padx=(0, 4))
        self.retry_failed_btn = _make_button(qa_bulk, "Retry failed", lambda: self._bulk_recovery("retry", selected_only=False),
                                             size="sm", width=110)
        self.retry_failed_btn.pack(side="left", padx=(0, 4))
        self.alt_failed_btn = _make_button(qa_bulk, "Alternatives", lambda: self._bulk_recovery("alternative", selected_only=False),
                                           size="sm", width=110)
        self.alt_failed_btn.pack(side="left", padx=(0, 4))
        self.skip_failed_btn = _make_button(qa_bulk, "Skip failed", lambda: self._bulk_recovery("skip", selected_only=False),
                                            variant="danger", size="sm", width=100)
        self.skip_failed_btn.pack(side="left", padx=(0, 4))
        self.retry_selected_btn = _make_button(qa_bulk, "Retry selected", lambda: self._bulk_recovery("retry", selected_only=True),
                                               size="sm", width=110)
        self.retry_selected_btn.pack(side="left", padx=(8, 4))
        self.alt_selected_btn = _make_button(qa_bulk, "Alt selected", lambda: self._bulk_recovery("alternative", selected_only=True),
                                             size="sm", width=100)
        self.alt_selected_btn.pack(side="left", padx=(0, 4))
        self.skip_selected_btn = _make_button(qa_bulk, "Skip selected", lambda: self._bulk_recovery("skip", selected_only=True),
                                              variant="danger", size="sm", width=100)
        self.skip_selected_btn.pack(side="left")
        self.fix_all_vqa_btn = _make_button(qa_bulk, "Fix All Issues", self._on_fix_all_visual_issues,
                                            variant="primary", size="sm", width=110)
        self.fix_all_vqa_btn.pack(side="left", padx=(8, 4))
        _make_button(qa_bulk, "Select failed", self._select_all_failed, size="sm", width=100).pack(side="left", padx=(8, 4))
        _make_button(qa_bulk, "Clear", self._clear_failed_selection, variant="ghost", size="sm", width=60).pack(side="left")
        ctk.CTkLabel(
            self._issues_drawer, textvariable=self.issues_header_var,
            font=ctk.CTkFont(size=11), text_color=_DANGER, anchor="w",
        ).pack(fill="x", padx=12)
        self._issues_list = ctk.CTkScrollableFrame(
            self._issues_drawer, fg_color="transparent", height=120,
            scrollbar_button_color=_BORDER, scrollbar_button_hover_color=_ACCENT,
        )
        self._issues_list.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        self._scene_row_widgets: dict[str, dict] = {}
        self._scene_rows: list[SceneRow] = []
        self._asset_results: dict[str, object] = {}
        self._busy_scenes: set[str] = set()
        self._pending_source_after_cancel: dict[str, str] = {}
        self._scene_started: dict[str, float] = {}
        self._retry_queue: list[SceneRow] = []
        self._retry_pumping = False
        self._flow_retry_batch_busy = False
        self._qa = SceneQAState()
        self._hydrated_skipped: set[str] = set()
        self._recovery_queue: list[tuple[str, SceneRow]] = []
        self._recovery_total = 0
        self._recovery_done = 0
        self.retry_all_btn = self.retry_failed_btn

        self.log_box = ctk.CTkTextbox(
            right,
            wrap="word",
            font=ctk.CTkFont(family="Menlo", size=12),
            
            
            scrollbar_button_color=_BORDER,
            scrollbar_button_hover_color=_ACCENT,
        )
        self.log_box.configure(state="disabled")

        self._preview_panel = ctk.CTkFrame(right, fg_color=_CARD, corner_radius=6)

        prev_header = ctk.CTkFrame(self._preview_panel, fg_color="transparent")
        prev_header.pack(fill="x", padx=12, pady=(10, 4))

        ctk.CTkLabel(
            prev_header,
            text="Preview",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=_TEXT,
        ).pack(side="left")

        self._open_btn = ctk.CTkButton(
            prev_header,
            text="▶  Open",
            width=80,
            height=26,
            fg_color="transparent",
            border_width=1,
            border_color=_BORDER,
            text_color=_ACCENT_TEXT,
            hover_color=_BORDER,
            font=ctk.CTkFont(size=11),
            corner_radius=4,
            command=self._open_in_player,
        )
        self._open_btn.pack(side="right")

        self._open_folder_btn = ctk.CTkButton(
            prev_header,
            text="Open Folder",
            width=100,
            height=26,
            fg_color="transparent",
            border_width=1,
            border_color=_BORDER,
            text_color=_ACCENT_TEXT,
            hover_color=_BORDER,
            font=ctk.CTkFont(size=11),
            corner_radius=4,
            command=self._open_output_folder,
        )
        self._open_folder_btn.pack(side="right", padx=(0, 6))

        self._thumb_label = ctk.CTkLabel(
            self._preview_panel,
            text="",
            fg_color="transparent",
        )
        self._thumb_label.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        self._last_output: str | None = None

    def _bind_responsive_wrap(self, widget, pad: int = 24) -> None:
        def _on_configure(event, w=widget, p=pad):
            if event.widget is not w:
                return
            wrap = max(80, int(event.width) - int(p))
            try:
                current = int(w.cget("wraplength") or 0)
            except Exception:
                current = 0
            if current != wrap:
                try:
                    w.configure(wraplength=wrap)
                except Exception:
                    pass

        widget.bind("<Configure>", _on_configure, add="+")

    def _recompute_scroll_fit(self, event=None) -> None:
        # The Script panel's CTkScrollableFrame is gridded with weight=1 so it
        # can use the full window when content is genuinely long (many scene
        # rows, a big CSV plan). But on a tall window with short content (e.g.
        # the empty "Paste script" state), that same weight=1 stretches its
        # canvas to the full panel height, leaving a large dead-black gap
        # below the actual cards. Here we measure the real content height and
        # switch the panel to hug it instead, so the layout stays compact;
        # once content grows past the available height we switch back to
        # filling + the scrollable frame's own internal scrollbar.
        left = getattr(self, "_left_panel", None)
        scroll = getattr(self, "_scroll", None)
        if left is None or scroll is None:
            return
        try:
            available = left.winfo_height()
            bbox = scroll._parent_canvas.bbox("all")
            content_h = (bbox[3] - bbox[1]) if bbox else 0
        except Exception:
            return
        if available <= 1 or content_h <= 0:
            return
        pad = 8
        currently_fitted = getattr(self, "_scroll_fitted", None)
        if content_h < available - pad:
            target_h = content_h + pad
            if currently_fitted is not True or abs(getattr(self, "_scroll_fit_height", 0) - target_h) > 6:
                left.grid_rowconfigure(0, weight=0)
                scroll.grid(row=0, column=0, sticky="new", padx=0, pady=0)
                scroll.configure(height=target_h)
                self._scroll_fitted = True
                self._scroll_fit_height = target_h
        else:
            if currently_fitted is not False:
                left.grid_rowconfigure(0, weight=1)
                scroll.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
                self._scroll_fitted = False

    def _set_stepper_compact(self, compact: bool) -> None:
        compact = bool(compact)
        if compact == self._stepper_compact:
            return
        self._stepper_compact = compact
        self._refresh_stepper()

    def _refresh_stepper(self) -> None:
        # Shell uses ScriptView workflow strip; keep stubs out of the layout.
        view = getattr(self, "_view_script", None)
        if view is not None and hasattr(view, "on_show"):
            try:
                view.on_show()
            except Exception:
                pass
        idx = max(0, min(len(_STEPPER_STEPS) - 1, int(self._stepper_index)))
        name = _STEPPER_STEPS[idx]
        compact_lbl = getattr(self, "_stepper_compact_label", None)
        full = getattr(self, "_stepper_full", None)
        labels = getattr(self, "_stepper_labels", None) or []
        if not labels:
            # Shell mode — stage label already shows phase; optional compact hint
            return
        if self._stepper_compact:
            if full is not None:
                full.grid_remove()
            if compact_lbl is not None:
                compact_lbl.configure(text=f"Step {idx + 1} of 5 · {name}")
                compact_lbl.grid()
            return
        if compact_lbl is not None:
            compact_lbl.grid_remove()
        if full is not None:
            full.grid()
        for i, lbl in enumerate(labels):
            if i < idx:
                color = _STEPPER_DONE
                weight = "normal"
            elif i == idx:
                color = _ACCENT
                weight = "bold"
            else:
                color = _MUTED
                weight = "normal"
            lbl.configure(text_color=color, font=ctk.CTkFont(size=12, weight=weight))

    def _on_topbar_configure(self, event) -> None:
        if event.widget is not getattr(self, "_topbar", None):
            return
        width = int(event.width)
        self._set_stepper_compact(width < 1080)
        ellipsis = width < 900
        if ellipsis != self._chip_ellipsis:
            self._chip_ellipsis = ellipsis
            self._apply_chip_text()

    def _apply_chip_text(self) -> None:
        text = self._project_chip_full or "No project"
        if self._chip_ellipsis and len(text) > 22:
            text = text[:20].rstrip() + "…"
        self._project_chip_var.set(text)

    def _sync_script_watermark(self) -> None:
        mark = getattr(self, "_script_watermark", None)
        box = getattr(self, "script_box", None)
        if mark is None or box is None:
            return
        text = box.get("1.0", "end").strip()
        if text:
            mark.place_forget()
        else:
            try:  # keep the placeholder's fill identical to the text box's (see where it is built)
                fill = box.cget("fg_color")
                if mark.cget("fg_color") != fill:
                    mark.configure(fg_color=fill)
            except Exception:
                pass
            mark.place(in_=box, x=10, y=8)
        if not self._running:
            self._sync_primary_cta()

    def _sync_export_csv_link(self) -> None:
        btn = getattr(self, "_export_csv_btn", None)
        if btn is None:
            return
        if self._visual_plan is not None:
            btn.grid()
        else:
            btn.grid_remove()

    def _toggle_optional_section(self) -> None:
        self._optional_open = not self._optional_open
        if self._optional_open:
            self._optional_block.grid()
            self._optional_toggle.configure(text="Optional −")
        else:
            self._optional_block.grid_remove()
            self._optional_toggle.configure(text="Optional +")

    def _open_workspace_overflow(self) -> None:
        import tkinter as tk

        menu = tk.Menu(
            self, tearoff=0, bg=_CARD, fg=_TEXT, activebackground=_CARD_HOVER,
            activeforeground=_TEXT, bd=0,
        )
        cleanup = getattr(self, "cleanup_assets_btn", None)
        cleanup_label = "Cleanup"
        cleanup_state = "disabled"
        if cleanup is not None:
            try:
                cleanup_label = str(cleanup.cget("text") or "Cleanup")
                cleanup_state = str(cleanup.cget("state") or "disabled")
            except Exception:
                pass
        has_plan = bool(self._scene_rows) or bool(self.csv_var.get().strip())
        menu.add_command(
            label="Clear plan…",
            command=self._clear_visual_plan,
            state=tk.NORMAL if has_plan and not self._running else tk.DISABLED,
        )
        menu.add_separator()
        menu.add_command(
            label=cleanup_label,
            command=self._on_cleanup_downloaded_assets,
            state=tk.NORMAL if cleanup_state == "normal" else tk.DISABLED,
        )
        activity = "Hide activity" if self._log_visible else "Activity"
        menu.add_command(label=activity, command=self._toggle_activity_log)
        menu.add_command(label="Rate finished videos…", command=self._open_rating_history)
        menu.add_command(label="CSV Generator…", command=self._open_csv_generator)
        menu.add_command(label="Learning…", command=self._open_learning)
        try:
            menu.tk_popup(self._overflow_btn.winfo_rootx(),
                          self._overflow_btn.winfo_rooty() + max(28, self._overflow_btn.winfo_height()))
        finally:
            menu.grab_release()

    def _on_inspector_configure(self, event) -> None:
        if event.widget is not getattr(self, "_details_actions", None):
            return
        self._layout_inspector_actions(int(event.width))

    def _layout_inspector_actions(self, width: int | None = None) -> None:
        frame = getattr(self, "_details_actions", None)
        if frame is None:
            return
        buttons = [
            self.details_source_btn,
            self.details_local_btn,
            self.details_open_btn,
            self.details_retry_btn,
            self.details_alt_btn,
            self.details_skip_btn,
            self.details_stop_btn,
        ]
        use = [b for b in buttons if getattr(b, "_inspector_show", True)]
        if not use:
            use = buttons[:2]
        if width is None:
            try:
                width = int(frame.winfo_width())
            except Exception:
                width = 240
        # Narrow inspector (~260px): always 2 columns so labels stay readable.
        cols = 2 if width < 420 else 3
        for b in buttons:
            b.grid_forget()
        for i in range(cols):
            frame.grid_columnconfigure(i, weight=1, uniform="insp")
        col = 0
        row = 0
        for b in use:
            b.grid(row=row, column=col, sticky="ew", padx=(0, 4), pady=3)
            col += 1
            if col >= cols:
                col = 0
                row += 1

    def _set_inspector_button(self, btn, *, show: bool, state: str = "normal") -> None:
        btn._inspector_show = show
        if show:
            btn.configure(state=state)
        else:
            btn.configure(state="disabled")
        self._layout_inspector_actions()

    def _script_has_text(self) -> bool:
        box = getattr(self, "script_box", None)
        if box is None:
            return False
        return bool(box.get("1.0", "end").strip())

    # A Stop pressed this soon after the same button started a run is the second click of a double-click, not a decision to
    # cancel: the button turns into Stop the moment a run starts, and a double-click cancelled the run it had just started.
    _CTA_DOUBLE_PRESS_S = 1.0

    def _cta_double_press(self) -> bool:
        action = getattr(self, "_cta_action", "generate")
        now = time.monotonic()
        if action == "cancel" or str(action).endswith("_cancel"):
            if now - getattr(self, "_cta_last_start_press", -1e9) < self._CTA_DOUBLE_PRESS_S:
                self._notify("Already started. Press Stop again if you want to cancel it.")
                return True
            return False
        self._cta_last_start_press = now
        return False

    def _on_primary_cta(self) -> None:
        if self._cta_double_press():
            return
        action = getattr(self, "_cta_action", "generate")
        if action == "picker":
            self._open_project_picker()
        elif action == "analyze":
            self._on_analyze_script()
        elif action == "vo_plan":
            self._on_generate_claude_plan()
        elif action == "upload_claude_csv":
            self._on_upload_claude_csv()
        elif action == "import_csv":
            self._browse_csv()
        elif action == "overscaled_import_csv":
            self._browse_overscaled_csv()
        elif action == "import_audio":
            self._browse_audio()
        elif action == "cancel":
            self._on_cancel()
        elif action == "overscaled_cancel":
            self._on_overscaled_cancel()
        elif action == "pakmap_import_csv":
            self._browse_pakmap_csv()
        elif action == "pakmap_cancel":
            self._on_pakmap_cancel()
        elif action == "hybrid_load_csv":
            self._hybrid_browse_file()
        elif action == "hybrid_plan":
            self._hybrid_plan_with_ai()
        elif action == "hybrid_cancel":
            self._on_hybrid_cancel()
        elif action == "starmap_load_csv":
            self._starmap_browse_file()
        elif action == "starmap_cancel":
            self._on_starmap_cancel()
        elif action == "whatif_cancel":
            self._on_whatif_cancel()
        elif action in ("pt_generate", "pt_render", "pt_cancel"):
            _pt_section.cta(self, action)
        elif action in ("rc_generate", "rc_render", "rc_cancel"):
            _rc_section.cta(self, action)
        elif action in ("vm_generate", "vm_render", "vm_cancel"):
            _vm_section.cta(self, action)
        elif action in ("ct_generate", "ct_render", "ct_cancel"):
            _ct_section.cta(self, action)
        elif action in ("tt_generate", "tt_render", "tt_cancel"):
            _tt_section.cta(self, action)
        elif action in ("tv_generate", "tv_render", "tv_cancel"):
            _tv_section.cta(self, action)
        elif action in ("ks_generate", "ks_render", "ks_cancel"):
            _ks_section.cta(self, action)
        elif action in ("sm_generate", "sm_render", "sm_cancel"):
            _sm_section.cta(self, action)
        elif action in ("ph_generate", "ph_render", "ph_cancel"):
            _ph_section.cta(self, action)
        elif action in ("hcd_generate", "hcd_render", "hcd_cancel"):
            _hcd_section.cta(self, action)
        elif action in ("rx_generate", "rx_paste", "rx_render", "rx_cancel"):
            _rx_section.cta(self, action)
        elif action in ("ds_make", "ds_cancel"):
            _ds_section.cta(self, action)
        elif action in ("st_generate", "st_render", "st_cancel"):
            _st_section.cta(self, action)
        elif action in ("rs_generate", "rs_render", "rs_cancel"):
            _rs_section.cta(self, action)
        elif action in ("ad_generate", "ad_cancel"):
            _ad_section.cta(self, action)
        elif action in ("sk_generate", "sk_render", "sk_cancel"):
            _sk_section.cta(self, action)
        elif action in ("ff_generate", "ff_render", "ff_cancel"):
            _ff_section.cta(self, action)
        elif action in ("av_generate", "av_render", "av_cancel"):
            _av_section.cta(self, action)
        elif action in ("gl_generate", "gl_render", "gl_cancel"):
            _gl_section.cta(self, action)
        elif action in ("oc_generate", "oc_render", "oc_cancel"):
            _oc_section.cta(self, action)
        elif action in ("pc_generate", "pc_render", "pc_cancel"):
            _pc_section.cta(self, action)
        elif action in ("kl_generate", "kl_render", "kl_cancel"):
            _kl_section.cta(self, action)
        elif action in ("rh_generate", "rh_render", "rh_cancel"):
            _rh_section.cta(self, action)
        elif action in ("rt_render", "rt_cancel"):
            from reptheory import app_section as _rt

            _rt.cta(self, action)
        elif action in ("health_render", "health_cancel"):
            from health_cinema import app_section as _health

            _health.cta(self, action)
        elif action in ("war_render", "war_cancel"):
            from cinematic_explainer.war import app_section as _war

            _war.cta(self, action)
        elif action in ("weather_load", "weather_fetch", "weather_cancel"):
            self._weather_action(action)
        else:
            self._on_generate()

    # ---------- friend login gate ----------

    def _auth_required(self) -> bool:
        """Enforce login when Supabase is configured, or always in packaged builds."""
        from licensing.config import is_configured

        if is_configured():
            return True
        # Packaged builds without embedded secrets still show a login wall
        # (misconfigured) rather than silently opening the app.
        return _is_frozen()

    def _ensure_licensed_then_picker(self) -> None:
        if not self._auth_required():
            self._open_project_picker()
            return

        def open_picker():
            self._open_project_picker()

        def show_login(message: str = ""):
            self._show_login_dialog(message=message, then=open_picker)

        # Try restore session off the UI thread (network).
        def work():
            from licensing.auth_client import AuthError, get_auth_client
            from licensing.config import is_configured

            if not is_configured():
                self.after(0, lambda: show_login("App is not configured for login."))
                return
            try:
                session = get_auth_client().verify_stored_session()
                self.after(0, lambda: self._on_auth_ok(session, then=open_picker))
            except AuthError as exc:
                if exc.code == "unsigned":
                    self.after(0, lambda: show_login(""))
                elif exc.code in ("revoked", "disabled"):
                    # Definitive server-side deny — always show the login wall.
                    msg = exc.message
                    self.after(0, lambda m=msg: show_login(m))
                else:
                    # "network" (timeout/offline/etc.) is not a deny — we simply
                    # couldn't confirm anything against the server. Trust the
                    # last stored session rather than forcing offline
                    # Stock/Manual use behind a login wall.
                    self._continue_offline_or_login(open_picker, show_login, exc.message)
            except Exception as exc:
                self._continue_offline_or_login(open_picker, show_login, str(exc) or "Sign in required")

        threading.Thread(target=work, daemon=True).start()

    def _continue_offline_or_login(self, open_picker, show_login, message: str) -> None:
        """Called when session verification couldn't be confirmed against the
        server (network failure, timeout, or another non-deny error) — NOT a
        definitive revoke/disable. A transient network failure must not
        destroy a valid local session or force offline Stock/Manual use
        behind a login wall, so fall back to the last stored session when one
        exists; only show the login dialog when there is truly nothing to
        trust."""
        from licensing import session_store
        from licensing.auth_client import AuthSession

        stored = session_store.load_session()
        if stored:
            session = AuthSession.from_store(stored)
            self.after(0, lambda: self._on_auth_ok(session, then=open_picker))
        else:
            self.after(0, lambda m=message: show_login(m))

    def _on_auth_ok(self, session, *, then=None) -> None:
        self._auth_session = session
        self._require_terms_ack(session, then=then)

    def _require_terms_ack(self, session, *, then=None) -> None:
        """Onboarding gate layered ON TOP of licensing — never a replacement.

        Every successful auth path (fresh login, restored session, offline
        fallback) converges on _on_auth_ok, so this is the single enforcement
        point. A lookup that cannot be completed is NOT treated as
        acknowledged: the screen is shown, and the Supabase write must succeed
        before the workflow opens.
        """
        def proceed():
            if then:
                then()

        if not getattr(session, "user_id", ""):
            proceed()
            return

        def work():
            from licensing import terms as _terms

            try:
                done = bool(_terms.has_acknowledged(session))
            except Exception:
                done = False  # could not confirm -> ask, never assume yes
            self.after(
                0,
                lambda d=done: proceed() if d else self._show_terms_dialog(session, then=proceed),
            )

        threading.Thread(target=work, daemon=True).start()

    def _show_terms_dialog(self, session, *, then=None) -> None:
        from licensing.terms_dialog import TermsDialog

        existing = self.__dict__.get("_terms_dialog")
        if existing is not None and existing.winfo_exists():
            return

        def accepted():
            self._terms_dialog = None
            if then:
                then()

        def cancelled():
            # Declining is not acceptance — close instead of opening the app.
            self._terms_dialog = None
            self.destroy()

        self._terms_dialog = TermsDialog(
            self, session=session, on_accept=accepted, on_cancel=cancelled,
        )

    def _show_login_dialog(self, *, message: str = "", then=None) -> None:
        from licensing.login_dialog import LoginDialog
        from licensing.auth_client import get_auth_client

        existing = getattr(self, "_login_dialog", None)
        if existing is not None:
            try:
                if existing.winfo_exists():
                    existing.lift()
                    existing.focus_force()
                    return
            except Exception:
                pass

        def on_success(session):
            self._login_dialog = None
            self._on_auth_ok(session, then=then)

        def on_cancel():
            self._login_dialog = None
            self.destroy()

        self._login_dialog = LoginDialog(
            self,
            auth_client=get_auth_client(),
            on_success=on_success,
            on_cancel=on_cancel,
            message=message,
        )

    def _revalidate_license(self) -> tuple[bool, str]:
        """Refresh + active check. Returns (ok, error_message).

        Only a definitive server-side deny (revoked refresh token, disabled
        account) counts as "not ok" here. A network failure or any other
        error that isn't a positive deny means the server couldn't be
        reached to confirm anything either way — it must not be treated as a
        revoke, or a transient wifi blip while clicking Generate would
        force-logout an already-signed-in user and cancel in-flight work for
        no real security reason.
        """
        if not self._auth_required():
            return True, ""
        from licensing.auth_client import AuthError, get_auth_client
        from licensing.config import is_configured

        if not is_configured():
            return False, "App is not configured for login."
        try:
            session = get_auth_client().verify_stored_session()
            self._auth_session = session
            return True, ""
        except AuthError as exc:
            if exc.code in ("revoked", "disabled"):
                return False, exc.message
            # Not a deny (network/unsigned/misconfigured/etc.) — keep trusting
            # the session already held this run, if any.
            return (True, "") if self._auth_session is not None else (False, exc.message)
        except Exception:
            return (True, "") if self._auth_session is not None else (False, "Access check failed")

    # ---------- generation tracking (Supabase telemetry, never fatal) ----------

    def _get_generation_tracker(self):
        if self._generation_tracker is None:
            from licensing.generation_tracking import GenerationTracker

            def refresh_session():
                # Access tokens expire mid long render; same refresh the
                # licence check uses (also persists the rotated tokens).
                from licensing.auth_client import get_auth_client

                session = get_auth_client().verify_stored_session()
                self._auth_session = session
                return session

            self._generation_tracker = GenerationTracker(
                lambda: self._auth_session,
                refresh_session=refresh_session,
                log=lambda m: self.after(0, lambda: self._append_log(f"{m}\n")),
                on_terminal=self._learning_on_terminal,
            )
        return self._generation_tracker

    @staticmethod
    def _learning_on_terminal(payload) -> None:
        try:
            from learning.events import note_validation as _lrn
            _lrn(payload)
        except Exception:
            pass

    def _track_generation_start(self, render_engine: str):
        try:   # local learning ledger: freeze this render's style scope and imported CSV (works signed out too)
            from learning.events import begin_render_op as _lrn
            _lrn(self, render_engine, None)
        except Exception:
            pass
        try:   # the job the Export page shows for every style (export_state); started only once a run passed its checks
            from export_state import ExportJob as _ExportJob
            self._export_job = _ExportJob(render_engine)
        except Exception:
            pass
        try:
            project_id = getattr(self._workspace, "project_id", None) if self._workspace is not None else None
            return self._get_generation_tracker().start(render_engine=render_engine, project_id=project_id)
        except Exception:
            return None

    def _track_generation_end(self, run, outcome: str, *, output_path=None, validated: bool = False,
                              message: str = "", category: Optional[str] = None) -> None:
        try:   # local learning ledger first, so it also sees signed-out runs (run is None); never affects the tracker below
            from learning.events import note_render_outcome as _lrn
            from licensing.generation_tracking import categorize_error as _cat
            _lrn(self, run, outcome, category or (_cat(message) if outcome == "failed" else None))
            if outcome == "completed" and output_path:   # a real export, not the "scenes fetched/ready" asset step
                from learning.rating_ui import schedule_prompt as _sched
                _sched(self, output_path)
        except Exception:
            pass
        self._export_job_end(outcome, output_path, message)
        if run is None:
            return
        try:
            tracker = self._get_generation_tracker()
            if outcome == "completed":
                tracker.complete(run, output_path, validated=validated)
            elif outcome == "cancelled":
                tracker.cancel(run)
            else:
                tracker.fail(run, message, category=category)
        except Exception:
            pass

    def _export_progress(self, fraction, message: str = "") -> None:
        """A style's progress, for the Export page (main thread; every style's progress_cb calls it)."""
        try:      # a step that moves is activity: the stall watchdog and the "still working" line see it (Carl Jung's 40-min frame draw logged nothing and got false "No progress" reports, 2026-11-11)
            step = f"{int(float(fraction) * 100)}%  {message}".strip() if message else ""
            if step and step != getattr(self, "_last_progress_step", None):      # the same step repeated is not progress
                self._last_progress_step = step; self._last_real_log_at = time.monotonic(); self._last_log_line = step
        except Exception:
            pass
        job = getattr(self, "_export_job", None)
        if job is not None and job.running:
            job.progress(fraction, message)

    def _export_verified(self, result):
        """Before a style says "video ready": its output must exist, not be empty, and come from this run. A result that
        fails the check becomes a failure naming the problem, so the style's own failure branch runs instead."""
        if not getattr(result, "ok", False):
            return result
        try:
            from export_state import failed_copy, verify_output

            job = getattr(self, "_export_job", None)
            problem = verify_output(getattr(result, "output_path", None), job.started_at if job is not None else None)
            if not problem:
                return result
            self._append_log(f"[EXPORT] Not exported: {problem}\n")
            return failed_copy(result, problem)
        except Exception:
            return result

    def _export_job_end(self, outcome: str, output_path=None, message: str = "") -> None:
        """Every style's run ends here (from _track_generation_end): record the verified output and, for the styles, open
        the Export page on it. Normal video keeps its own end-of-render handling (it already shows Export)."""
        job = getattr(self, "_export_job", None)
        if job is None or not job.running:
            return
        job.running = False
        job.outcome = outcome
        try:
            if outcome == "completed":
                from export_state import verify_output

                problem = verify_output(output_path, job.started_at)
                if problem:
                    job.outcome, job.problem = "failed", problem
                    return
                job.output_path, job.fraction = str(output_path), 1.0
                if job.style != "normal":
                    self._last_output = str(output_path)
                    # only while this job is still the latest: a run started before this fires (a quick Generate again) keeps its page
                    self.after(0, lambda: self._goto_workflow_view("render") if getattr(self, "_export_job", None) is job else None)
            elif outcome == "failed":
                job.problem = next((l.strip() for l in str(message or "").splitlines() if l.strip()), "")[:160]
        except Exception:
            pass

    def _force_logout(self, reason: str = "") -> None:
        from licensing import session_store

        session_store.clear_session()
        self._auth_session = None
        if self._running and self._asset_manager is not None:
            try:
                self._asset_manager.request_cancel()
            except Exception:
                pass
        self._running = False
        try:
            self._set_generate_btn(state="disabled", text="Generate Assets")
        except Exception:
            pass
        msg = (
            reason
            if reason in (
                "Account disabled",
                "Access revoked — contact the owner.",
                "Access revoked or password changed",
            )
            else "Your access was removed or your password changed. Sign in again."
        )
        messagebox.showwarning("Access revoked", msg)

        def after_login():
            if self._workspace is None:
                self._open_project_picker()

        self._show_login_dialog(message="", then=after_login)

    def _sign_out(self) -> None:
        from licensing import session_store

        session_store.clear_session()
        self._auth_session = None
        messagebox.showinfo("Signed out", "You have been signed out.")
        self._show_login_dialog(message="", then=lambda: self._open_project_picker())

    def _auth_identity_label(self) -> str:
        session = self._auth_session
        if session is None:
            from licensing import session_store

            stored = session_store.load_session()
            if not stored:
                return "Not signed in"
            name = (stored.get("display_name") or "").strip()
            email = (stored.get("email") or "").strip()
            return name or email or "Signed in"
        name = (session.display_name or "").strip()
        email = (session.email or "").strip()
        return name or email or "Signed in"

    def _open_project_picker(self) -> None:
        existing = getattr(self, "_project_picker", None)
        if existing is not None:
            try:
                if existing.winfo_exists():
                    existing.lift()
                    existing.focus_force()
                    return
            except Exception:
                pass

        last_id = (self._settings.get("active_project_id") or "").strip()
        workspaces = list_projects(self._projects_root_path())
        projects = project_dicts_from_workspaces(workspaces, last_id=last_id)
        self._project_picker = ProjectPickerDialog(
            self,
            projects=projects,
            on_create=self._picker_on_create,
            on_select=self._picker_on_select,
            on_open_folder=self._picker_on_open_folder,
            on_delete=self._picker_on_delete,
            on_settings=self._open_settings,
            on_dismiss=self._picker_on_dismiss,
        )

    def _picker_on_create(
        self,
        title: str,
        *,
        brand_kit_id: str | None = None,
        style_mode: str = "",
        style_id: str | None = None,
    ) -> None:
        ws = create_project(title or "", projects_root=self._projects_root_path())
        # Optional brand/style — empty mode keeps legacy behavior.
        try:
            ws.set_video_style_settings(
                mode=str(style_mode or "").strip().lower(),
                style_id=style_id,
                brand_kit_id=brand_kit_id if brand_kit_id and brand_kit_id != "none" else None,
            )
        except Exception:
            pass
        self._activate_workspace(ws, persist=True, clear_session=True)

    def _resolve_project_style(
        self,
        *,
        script: str = "",
        visual_plan=None,
        rows=None,
        persist: bool = False,
    ):
        """Resolve Brand/Style for this project. None = legacy (unchanged heuristics)."""
        ws = self._workspace
        if ws is None:
            return None
        try:
            from style_engine import resolve_style, style_prompt_adornment

            resolved = resolve_style(
                script=script or (
                    self.script_box.get("1.0", "end").strip() if hasattr(self, "script_box") else ""
                ),
                visual_plan=visual_plan if visual_plan is not None else self._visual_plan,
                rows=rows if rows is not None else [
                    {
                        "scene_number": s.scene_number,
                        "script_segment": s.script_segment,
                        "asset_type": s.asset_type,
                        "prompt": s.prompt or s.stock,
                    }
                    for s in (getattr(self, "_scene_rows", None) or [])
                ],
                project_meta=ws.read_meta(),
                title=str((ws.read_meta() or {}).get("name") or ""),
                state_dir=getattr(ws, "state_dir", None) or (ws.path / "state" if hasattr(ws, "path") else None),
                gemini_settings=dict(getattr(self, "settings", None) or {}),
            )
            if persist and resolved is not None:
                ws.set_style_resolution(resolved.to_resolution_meta())
                # Keep AUTO detected id visible without forcing mode change
                vs = ws.video_style_settings()
                if vs.get("mode") == "auto" and not vs.get("style_id"):
                    ws.set_video_style_settings(
                        mode="auto",
                        style_id=resolved.detected_style_id or resolved.style_id,
                        brand_kit_id=vs.get("brand_kit_id"),
                    )
            # Stash for typography / prompt adornment in this session
            self._resolved_style = resolved
            self._style_prompt_adornment = style_prompt_adornment(resolved) if resolved else ""
            return resolved
        except Exception as exc:
            self._append_log(f"[STYLE] Resolve skipped ({exc})\n")
            return None

    def _picker_on_delete(self, project_id: str):
        """Delete one project folder. None means it is gone; a string is an error to show."""
        pid = str(project_id or "")
        if self._project_delete_blocked(pid):
            return "Wait until generation finishes before deleting this project."
        ws = find_project(self._projects_root_path(), pid)
        if ws is None:
            self._refresh_project_menu()
            return None
        if getattr(self, "_script_save_job", None) and self._workspace is not None and self._workspace.project_id == pid:
            try:
                self.after_cancel(self._script_save_job)
            except Exception:
                pass
            self._script_save_job = None
        try:
            delete_project(self._projects_root_path(), pid)
        except Exception as exc:
            return f"That project could not be deleted.\n\n{exc}"
        if self._workspace is not None and self._workspace.project_id == pid:
            self._workspace = None
            self._settings["active_project_id"] = ""
            try:
                save_settings(self._settings)
            except Exception:
                pass
            self._reset_project_session_ui()
            try:
                self.script_box.delete("1.0", "end")
                self._sync_script_watermark()
            except Exception:
                pass
            self._update_project_indicator()
            self._sync_primary_cta()
        self._refresh_project_menu()
        return None

    def _project_delete_blocked(self, project_id: str) -> bool:
        ws = self._workspace
        if ws is None or ws.project_id != project_id:
            return False
        if getattr(self, "_running", False):
            return True
        job = getattr(self, "_export_job", None)
        return bool(getattr(job, "running", False))

    def _picker_on_select(self, project_id: str) -> None:
        ws = find_project(self._projects_root_path(), project_id)
        if ws is None:
            messagebox.showerror("Open Project", "That project could not be found.")
            self.after_idle(self._open_project_picker)
            return
        self._activate_workspace(ws, persist=True, clear_session=True)

    def _picker_on_open_folder(self) -> None:
        self._on_open_project()
        if self._workspace is None:
            return
        win = getattr(self, "_project_picker", None)
        if win is not None:
            try:
                if win.winfo_exists():
                    win.destroy()
            except Exception:
                pass
            self._project_picker = None

    def _picker_on_dismiss(self) -> None:
        self._project_picker = None
        if self._workspace is None:
            self._sync_primary_cta()

    def _set_window_icon(self) -> None:
        """Taskbar / dock / window icon from assets (best-effort)."""
        try:
            self._icon_photo = _logo_icon_photo(64)
            if self._icon_photo is not None:
                self.iconphoto(True, self._icon_photo)
        except Exception:
            pass
        if sys.platform == "win32":
            ico = SOURCE_DIR / "assets" / "AppIcon.ico"
            if ico.is_file():
                try:
                    self.iconbitmap(str(ico))
                except Exception:
                    pass

    def _path_row(
        self,
        row: int,
        label: str,
        var: ctk.StringVar,
        browse_cmd,
        clearable: bool = False,
        parent=None,
        placeholder_text: str = "",
    ) -> None:
        """Styled input card inside the scrollable left panel."""
        host = parent if parent is not None else self._scroll
        pad_x = 0 if parent is not None else 16
        card = ctk.CTkFrame(host, fg_color=_CARD if parent is None or label else "transparent", corner_radius=6)
        card.grid(row=row, column=0, sticky="ew", padx=pad_x, pady=(8 if label else 4, 0))
        card.grid_columnconfigure(0, weight=1)

        if label:
            ctk.CTkLabel(
                card,
                text=label,
                font=ctk.CTkFont(size=11, weight="bold"),
                text_color=_MUTED,
                anchor="w",
            ).grid(row=0, column=0, sticky="w", padx=12, pady=(8, 2), columnspan=3)

        display = ctk.StringVar()

        def _sync_display(*_):
            raw = var.get().strip()
            name = Path(raw).name if raw else ""
            if display.get() != name:
                display.set(name)

        var.trace_add("write", lambda *_: _sync_display())
        _sync_display()

        # Entry and buttons share the standard control height (ui.theme.CONTROL_H) and the shared
        # secondary button style, so every file row on every page lines up the same way.
        entry = ctk.CTkEntry(
            card,
            textvariable=display,
            height=_ui_theme.CONTROL_H,
            placeholder_text=placeholder_text,
        )
        entry_row = 1 if label else 0
        entry.grid(row=entry_row, column=0, sticky="ew", padx=(10, 6), pady=(0, 10))

        _make_button(card, "Browse", browse_cmd, width=74).grid(
            row=entry_row, column=1, sticky="e", padx=(0, 4 if clearable else 10), pady=(0, 10))

        if clearable:
            clear_btn = _make_button(card, "✕", lambda: var.set(""), width=_ui_theme.CONTROL_H,
                                     text_color=_MUTED, hover_color=_DANGER_BG)
            clear_btn.grid(row=entry_row, column=2, sticky="e", padx=(0, 10), pady=(0, 10))
            try:
                from ui.tooltip import attach as _attach_tip

                _attach_tip(clear_btn, f"Clear {label.lower() if label else 'this file'} (the file itself is not deleted)")
            except Exception:
                pass

    def _open_folder_path(self, folder: Path) -> None:
        folder = Path(folder)
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        if not folder.is_dir():
            messagebox.showwarning("Not found", f"Folder not found:\n{folder}")
            return
        try:
            if sys.platform == "darwin":
                subprocess.Popen(["open", str(folder)])
            elif sys.platform == "win32":
                os.startfile(str(folder))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(folder)])
        except Exception as exc:
            messagebox.showerror("Cannot open folder", str(exc))

    def _toggle_issues(self) -> None:
        snap = self._qa_snapshot() if self._scene_rows else None
        if snap is None or not snap.needs_action:
            self._issues_visible = False
            self._issues_drawer.grid_remove()
            return
        self._issues_visible = not self._issues_visible
        if self._issues_visible:
            # The drawer lives in the inspector, which only the Visuals page shows.
            self._goto_workflow_view("visual_plan")
            self._issues_drawer.grid(row=2, column=0, sticky="ew", padx=16, pady=(8, 0))
            self._rebuild_issues()
        else:
            self._issues_drawer.grid_remove()

    def _show_activity_log(self) -> None:
        """Take the user to the activity log and open it (the Tools page's card). The log lives on the Visuals page, so a
        plain toggle pressed from another page changed nothing the user could see."""
        self._goto_workflow_view("visual_plan")
        if not self._log_visible:
            self._toggle_activity_log()

    def _toggle_activity_log(self) -> None:
        self._log_visible = not self._log_visible
        if self._log_visible:
            self.log_box.grid(row=3, column=0, sticky="nsew", padx=16, pady=(8, 0))
            self.log_toggle_btn.configure(text="Activity ▾")
            if self._log_backlog:
                chunk = "".join(self._log_backlog)
                self._log_backlog.clear()
                self.log_box.configure(state="normal")
                self.log_box.insert("end", chunk)
                self.log_box.see("end")
                self.log_box.configure(state="disabled")
        else:
            self.log_box.grid_remove()
            self.log_toggle_btn.configure(text="Activity ▸")

    def _selected_scenes(self) -> list:
        """Scenes checked in the list; falls back to the focused scene."""
        keys = list(self._qa.selected_failed)
        by_key = {_scene_key(s.scene_number): s for s in self._scene_rows}
        scenes = [by_key[k] for k in keys if k in by_key]
        if scenes:
            return scenes
        key = self._qa.focused_key
        if key and key in by_key:
            return [by_key[key]]
        return []

    def _change_source_for_focused(self) -> None:
        scenes = self._selected_scenes()
        if not scenes:
            return
        if len(scenes) == 1:
            self._change_source_dialog(scenes[0])
            return
        self._change_source_dialog_bulk(scenes)

    def _close_flow_instances(self) -> None:
        """Close all Flow Chrome windows (leftover from generate / sign-in)."""
        self.status_var.set("Closing Flow browsers…")
        self._append_log("[FLOW] Close instances requested…\n")

        def worker():
            parts: list[str] = []
            try:
                mgr = self._get_flow_engine_manager()
                closed_via_engine = False
                has_client = getattr(mgr, "_client", None) is not None
                proc_alive = (
                    getattr(mgr, "_proc", None) is not None
                    and mgr._proc.poll() is None  # type: ignore[union-attr]
                )
                if has_client or proc_alive:
                    client = mgr.ensure_running()
                    client.close_browsers()
                    time.sleep(0.35)
                    closed_n = None
                    try:
                        st = client.get_state() or {}
                        if "browsersClosed" in st:
                            closed_n = int(st.get("browsersClosed") or 0)
                    except Exception:
                        closed_n = None
                    if closed_n is not None:
                        parts.append(f"engine closed {closed_n} browser(s)")
                    else:
                        parts.append("engine browsers closed")
                    closed_via_engine = True
                else:
                    # Engine may still be running from a prior session — probe briefly.
                    try:
                        from providers.flow.client import FlowClient, FlowClientError

                        probe = FlowClient(mgr.url, log=lambda *_: None)
                        probe.connect(timeout=1.2)
                        probe.close_browsers()
                        time.sleep(0.3)
                        probe.close()
                        parts.append("engine browsers closed")
                        closed_via_engine = True
                    except Exception:
                        parts.append("Flow engine was not running")
                killed = self._kill_orphan_flow_browsers()
                if killed:
                    parts.append(f"stopped {killed} leftover Chrome/Chromium process(es)")
                elif closed_via_engine:
                    parts.append("no leftover profile processes")
                summary = "; ".join(parts) if parts else "done"
                self.after(
                    0,
                    lambda s=summary: (
                        self.status_var.set("Flow browsers closed"),
                        self._append_log(f"[FLOW] Close instances: {s}\n"),
                    ),
                )
            except Exception as exc:
                msg = str(exc)
                # Still try orphans if engine path failed.
                try:
                    killed = self._kill_orphan_flow_browsers()
                    if killed:
                        msg = f"{msg} (also stopped {killed} leftover process(es))"
                except Exception:
                    pass
                self.after(
                    0,
                    lambda m=msg: (
                        self.status_var.set("Close instances failed"),
                        messagebox.showerror("Close instances", m),
                    ),
                )

        threading.Thread(target=worker, daemon=True).start()

    @staticmethod
    def _kill_orphan_flow_browsers() -> int:
        """Stop leftover Chrome/Chromium using Flow profile user-data-dirs.

        Only targets processes whose command line references
        ~/.semantic-automator-desktop/profiles — never the user's normal Chrome.
        Only the main browser process is asked to quit (helpers carry
        ``--type=``): it then shuts down normally and saves its cookies. Killing
        every process at once ended the cookie-holding helper before it wrote
        Google's newest sign-in cookie, and the accounts came back signed out.
        Force is used only on a main process still running after the wait.
        """
        from providers.flow.chrome_close import close_flow_chrome

        return close_flow_chrome()

    def _sync_primary_cta(self, snap=None) -> None:
        self._sync_style_picker()  # every style change ends here: keep the one picker in step with the active style
        if getattr(self, "_kl_active", False) and getattr(self, "_kl_block", None) is not None:   # Kids Learn owns the button while its page is up
            return _kl_section.sync_cta(self)
        if getattr(self, "_rh_active", False) and getattr(self, "_rh_block", None) is not None:   # Rules Horror owns the button while its page is up
            return _rh_section.sync_cta(self)
        if getattr(self, "_vm_active", False) and getattr(self, "_vm_block", None) is not None:   # Voxel Map owns the button while its page is up
            return _vm_section.sync_cta(self)
        if getattr(self, "_ct_active", False) and getattr(self, "_ct_block", None) is not None:   # City Timelapse owns the button while its page is up
            return _ct_section.sync_cta(self)
        if getattr(self, "_tt_active", False) and getattr(self, "_tt_block", None) is not None:   # Toon Tales owns the button while its page is up
            return _tt_section.sync_cta(self)
        if getattr(self, "_tv_active", False) and getattr(self, "_tv_block", None) is not None:   # Toy Vehicles owns the button while its page is up
            return _tv_section.sync_cta(self)
        if getattr(self, "_ks_active", False) and getattr(self, "_ks_block", None) is not None:   # Kids Stories owns the button while its page is up
            return _ks_section.sync_cta(self)
        if getattr(self, "_sm_active", False) and getattr(self, "_sm_block", None) is not None:   # Stickman owns the button while its page is up
            return _sm_section.sync_cta(self)
        if getattr(self, "_ph_active", False) and getattr(self, "_ph_block", None) is not None:   # Prepper Host owns the button while its page is up
            return _ph_section.sync_cta(self)
        if getattr(self, "_hcd_active", False) and getattr(self, "_hcd_block", None) is not None:   # Home Countdown owns the button while its page is up
            return _hcd_section.sync_cta(self)
        if getattr(self, "_rx_active", False) and getattr(self, "_rx_block", None) is not None:   # Reaction Compilation owns the button while its page is up
            return _rx_section.sync_cta(self)
        if getattr(self, "_ds_active", False) and getattr(self, "_ds_block", None) is not None:   # Doodle Survival owns the button while its page is up
            return _ds_section.sync_cta(self)
        if getattr(self, "_st_active", False) and getattr(self, "_st_block", None) is not None:   # Senior Trivia owns the button while its page is up
            return _st_section.sync_cta(self)
        if getattr(self, "_rs_active", False) and getattr(self, "_rs_block", None) is not None:   # Reddit Shorts owns the button while its page is up
            return _rs_section.sync_cta(self)
        if getattr(self, "_ad_active", False) and getattr(self, "_ad_block", None) is not None:   # AI Director owns the button while its page is up
            return _ad_section.sync_cta(self)
        if getattr(self, "_sk_active", False) and getattr(self, "_sk_block", None) is not None:   # Skin Care owns the button while its page is up
            return _sk_section.sync_cta(self)
        if getattr(self, "_ff_active", False) and getattr(self, "_ff_block", None) is not None:   # Food Files owns the button while its page is up
            return _ff_section.sync_cta(self)
        if getattr(self, "_av_active", False) and getattr(self, "_av_block", None) is not None:   # Aviation owns the button while its page is up
            return _av_section.sync_cta(self)
        if getattr(self, "_gl_active", False) and getattr(self, "_gl_block", None) is not None:   # Game Launch owns the button while its page is up
            return _gl_section.sync_cta(self)
        if getattr(self, "_oc_active", False) and getattr(self, "_oc_block", None) is not None:   # Ocean Predators owns the button while its page is up
            return _oc_section.sync_cta(self)
        if getattr(self, "_pc_active", False) and getattr(self, "_pc_block", None) is not None:   # Motivation owns the button while its page is up
            return _pc_section.sync_cta(self)
        if getattr(self, "_rc_active", False) and getattr(self, "_rc_block", None) is not None:   # Roblox Cinema owns the button while its page is up
            return _rc_section.sync_cta(self)
        pt_on = getattr(self, "_pt_active", False) and getattr(self, "_pt_block", None) is not None
        if pt_on:   # Product Trailer (ui/product_trailer_section.py) owns the button while its page is up
            return _pt_section.sync_cta(self)
        if getattr(self, "_rt_active", False) and getattr(self, "_rt_block", None) is not None:
            from reptheory import app_section as _rt

            _rt.sync_cta(self)
            return
        if getattr(self, "_health_active", False) and getattr(self, "_health_block", None) is not None:
            from health_cinema import app_section as _health

            _health.sync_cta(self)
            return
        if getattr(self, "_war_active", False) and getattr(self, "_war_block", None) is not None:
            from cinematic_explainer.war import app_section as _war

            _war.sync_cta(self)
            return
        if self.generation_mode == "overscaled":
            self._sync_primary_cta_overscaled()
            return
        if self.generation_mode == "pakmap":
            self._sync_primary_cta_pakmap()
            return
        if self.generation_mode == "hybrid":
            self._sync_primary_cta_hybrid()
            return
        if self.generation_mode == "starmap":
            self._sync_primary_cta_starmap()
            return
        if self.generation_mode == "weather":
            self._sync_primary_cta_weather()
            return
        if self.generation_mode == "whatif":
            from whatif import app_section as _wi

            _wi.sync_cta(self)
            return

        snap = snap or (self._qa_snapshot() if self._scene_rows else None)
        audio_ok = bool(self.audio_var.get().strip()) and Path(self.audio_var.get().strip()).is_file()
        has_plan = bool(self.csv_var.get().strip()) and Path(self.csv_var.get().strip()).is_file()
        paste_mode = self._script_mode_is_ai()
        vo_mode = self._script_mode_is_vo()
        local_mode = self._production_mode_is_local()
        if self._running:
            self._cta_action = "cancel"
            self.stage_var.set("GENERATING")
            self.hint_var.set("Work is in progress. You can stop asset generation.")
            self._stepper_index = 4 if (snap is not None and snap.allow_render and audio_ok) else 2
            self._refresh_stepper()
            self.generate_btn.configure(
                state="normal",
                text="Stop",
                fg_color="transparent",
                hover_color=_DANGER_BG,
                text_color=_DANGER,
                border_width=1,
                border_color=_DANGER,
            )
            return
        if self._workspace is None:
            self._cta_action = "picker"
            self.stage_var.set("SETUP")
            self.hint_var.set("Choose a project to get started.")
            self._stepper_index = 0
            self._refresh_stepper()
            self._set_generate_btn(state="normal", text="Choose project")
            return
        if not has_plan or snap is None or snap.total == 0:
            self.stage_var.set("PLAN")
            self._stepper_index = 0
            if paste_mode:
                self._cta_action = "analyze"
                self.hint_var.set("Paste your script, then analyze it into scenes.")
                self._set_generate_btn(state="normal", text="Analyze Script")
            elif vo_mode:
                if getattr(self, "_vo_claude_plan_ready", False):
                    self._cta_action = "upload_claude_csv"
                    self.hint_var.set("Claude plan ready. Upload the CSV Claude generated.")
                    self._set_generate_btn(state="normal", text="Upload Claude CSV")
                else:
                    self._cta_action = "vo_plan"
                    self.hint_var.set("Paste script + voiceover, then Generate Claude Plan.")
                    self._set_generate_btn(state="normal", text="Generate Claude Plan")
            elif local_mode:
                self._cta_action = "import_csv"
                self.hint_var.set("Import a CSV with local_video / local_image rows.")
                self._set_generate_btn(state="normal", text="Import CSV")
            else:
                self._cta_action = "import_csv"
                self.hint_var.set("Import a visual-plan CSV to load scenes.")
                self._set_generate_btn(state="normal", text="Import CSV")
            self._refresh_stepper()
            return
        if snap.needs_action or not snap.allow_render:
            self._cta_action = "generate"
            self.stage_var.set("REVIEW" if snap.needs_action else "GENERATE")
            self.hint_var.set(
                "Fix scenes that need attention, then generate remaining assets."
                if snap.needs_action
                else "Generate visuals for every scene."
            )
            untouched = snap.ready == 0 and not snap.processing and not snap.needs_action
            self._stepper_index = 1 if untouched else 2
            self._refresh_stepper()
            self._set_generate_btn(state="normal", text="Generate Assets")
            return
        if not audio_ok:
            self._cta_action = "import_audio"
            self.stage_var.set("VOICE")
            self.hint_var.set("Scenes are ready. Import a voiceover audio file next.")
            self._stepper_index = 3
            self._refresh_stepper()
            self._set_generate_btn(state="normal", text="Import Voiceover")
            return
        self._cta_action = "generate"
        self.stage_var.set("EXPORT")
        self.hint_var.set("Everything is ready. Render the final video.")
        self._stepper_index = 4
        self._refresh_stepper()
        self._set_generate_btn(state="normal", text="Render Video")

    def _set_generate_btn(self, *, state: str, text: str) -> None:
        """Restore accent styling whenever the primary CTA leaves Stop / busy."""
        self.generate_btn.configure(
            state=state,
            text=text,
            fg_color=_ACCENT,
            hover_color=_ACCENT_HOV,
            text_color=_ACCENT_DARK,
            border_width=0,
        )
        self.after_idle(self._refresh_style_next)  # the Visual Director banner offers the same next step

    def _apply_defaults(self) -> None:
        # Fresh session: never auto-activate the last project or prefill bg music.
        self._refresh_project_menu()
        self._update_project_indicator()
        self._sync_images_dir()
        self._refresh_scene_preview()
        self._sync_primary_cta()

    def _sync_images_dir(self) -> None:
        """Assets live in the active project workspace. Legacy CSVs (no project)
        still use Images/ next to the CSV — existing files are never moved."""
        if self._workspace is not None:
            self._workspace.ensure_dirs()
            self.images_var.set(str(self._workspace.assets_dir))
            return
        csv_path = self.csv_var.get().strip()
        if csv_path:
            base = Path(csv_path).resolve().parent
            if base.name == "csv":
                base = base.parent
        else:
            out = self.output_var.get().strip()
            base = Path(out).resolve().parent if out else (Path.home() / ".videogen")
        images_dir = base / "Images"
        images_dir.mkdir(parents=True, exist_ok=True)
        self.images_var.set(str(images_dir))

    def _projects_root_path(self) -> Path:
        return Path(self._projects_root)

    def _require_workspace(self, action: str = "continue") -> bool:
        if self._workspace is not None:
            self._workspace.ensure_dirs()
            return True
        self._open_project_picker()
        return False

    def _on_new_project(self) -> None:
        dialog = ctk.CTkInputDialog(
            text="Video title (optional — used in the folder name):",
            title="New Project",
        )
        title = dialog.get_input()
        if title is None:
            return
        ws = create_project(title or "", projects_root=self._projects_root_path())
        self._activate_workspace(ws, persist=True, clear_session=True)

    def _on_project_menu(self, label: str) -> None:
        if self._project_menu_lock:
            return
        if label in ("＋ New Project", "+ New Project"):
            self._on_new_project()
            self._refresh_project_menu()
            return
        if label.startswith("Open Project"):
            self._on_open_project()
            self._refresh_project_menu()
            return
        pid = self._project_labels.get(label)
        if not pid:
            return
        if self._workspace is not None and self._workspace.project_id == pid:
            return
        ws = find_project(self._projects_root_path(), pid)
        if ws is None:
            return
        self._activate_workspace(ws, persist=True, clear_session=True)

    def _on_open_project(self) -> None:
        path = filedialog.askdirectory(title="Open project folder")
        if not path:
            return
        ws = load_project(Path(path))
        if ws is None:
            messagebox.showerror("Open Project", "That folder is not a video project (missing project.json).")
            return
        self._activate_workspace(ws, persist=True, clear_session=True)

    def _activate_workspace(self, ws, persist: bool = True, clear_session: bool = False, refresh_menu: bool = True) -> None:
        self._workspace = ws
        self._editorial_plan_cache = None
        self._editorial_plan_mtime = 0.0
        self._editorial_scene_index = None
        if hasattr(self, "_mark_saved"):
            self._mark_saved()
        ws.ensure_dirs()
        if clear_session:
            self._asset_manager = None
            self._asset_results.clear()
            self._busy_scenes.clear()
            self._pending_source_after_cancel.clear()
            self._hydrated_skipped.clear()
            self._qa = SceneQAState()
            self._visual_plan = None
            self._manual_csv_backup = ""
            self._reset_project_session_ui()
            self.csv_var.set("")
            self.audio_var.set("")
            self.bg_var.set("")
            try:
                self.script_box.delete("1.0", "end")
                self._sync_script_watermark()
            except Exception:
                pass
            self._sync_export_csv_link()
        if persist:
            self._settings["active_project_id"] = ws.project_id
            self._settings["projects_root"] = str(self._projects_root_path())
            save_settings(self._settings)
        self._bind_workspace_paths()
        self._resolve_project_style(persist=False)
        if refresh_menu:
            self._refresh_project_menu()
        self._update_project_indicator()
        self._refresh_scene_preview()
        # Non-critical FS scan — don't block project switch / first paint.
        self._refresh_cleanup_button(defer=True)
        self._load_smart_editing_settings_from_project(ws)
        __import__("reptheory.app_section", fromlist=["on_workspace"]).on_workspace_safe(self)   # the Rep Theory page shows this project's own choices (never raises)
        try:
            self._refresh_cache_status()
        except Exception:
            pass
        self._bind_production_layer(ws)

    def _open_learning(self) -> None:
        try:
            from learning.self_learning_ui import open_learning
            open_learning(self)
        except Exception as exc:
            messagebox.showinfo("Learning", f"The Learning window could not be opened: {exc}")

    def _open_csv_generator(self) -> None:
        try:
            from csv_generator.ui import open_generator
            open_generator(self)
        except Exception as exc:
            messagebox.showinfo("CSV Generator", f"The CSV Generator could not be opened: {exc}")

    def _open_rating_history(self) -> None:
        try:
            from learning.rating_ui import open_history
            open_history(self)
        except Exception as exc:
            messagebox.showinfo("Rate finished videos", f"The rating history could not be opened: {exc}")

    def _start_learning_sync(self) -> None:
        try:   # events are stamped with the signed-in account, and only that account's events are ever uploaded for it
            from learning.ledger import set_owner_provider
            set_owner_provider(lambda: getattr(self._auth_session, "user_id", None))
        except Exception:
            pass
        try:   # background, idempotent, off the UI thread; signed out / offline simply does nothing
            from learning.sync import ensure_worker
            ensure_worker(lambda: self._auth_session, refresh_session=self._learning_refresh_session,
                          enabled=lambda: bool(getattr(self, "_settings", {}).get("learning_sync", True)))
        except Exception:
            pass

    def _learning_refresh_session(self):
        from licensing.auth_client import get_auth_client
        session = get_auth_client().verify_stored_session()
        self._auth_session = session
        return session

    def _bind_production_layer(self, ws) -> None:
        self._start_learning_sync()
        """Point the production event log and job ledger at this project, then (in the background) clean up what an
        interrupted session left behind: half-written downloads and broken render-cache entries. Missing scene files
        and interrupted jobs are only reported — Generate / Retry fetch them through the usual providers."""
        try:
            from production import events as _pevents
            from production import jobs as _pjobs

            _pevents.bind_project(ws.state_dir)
            ledger = _pjobs.bind_project(ws.state_dir, ws.project_id)
        except Exception:
            return
        images_dir = Path(self.images_var.get().strip()) if self.images_var.get().strip() else ws.assets_dir

        def worker() -> None:
            try:
                from production import recovery as _precovery

                report = _precovery.scan_project(ws, images_dir=images_dir, ledger=ledger)
                if report.needs_attention:
                    _precovery.apply(report, ws)
                    self._ui_queue.put(("log", f"[RECOVERY] {report.summary()}\n"))
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True, name="production-recovery-scan").start()

    def _production_begin(self, mode: str) -> dict:
        """Start a run in the production event log + a job for the whole render (Overscaled, Exp Solar, Hybrid, pakMap:
        their own engines render, the ledger only records). Never raises."""
        try:
            from production import events as _pevents
            from production import jobs as _pjobs

            token = _pevents.start_run(mode)
            job = _pjobs.current().create(f"{mode}_render", reuse_active=False)
            _pjobs.current().start(job.id)
            token["job"] = job.id
            return token
        except Exception:
            return {}

    def _production_end(self, token: dict, result, cancelled: bool) -> None:
        try:
            from production import events as _pevents
            from production import jobs as _pjobs

            ledger = _pjobs.current()
            ok = bool(getattr(result, "ok", False))
            job_id = (token or {}).get("job")
            if job_id:
                if ok:
                    out = getattr(result, "output_path", None) or getattr(result, "video_path", None)
                    ledger.complete(job_id, outputs=[out] if out else [])
                elif cancelled or getattr(result, "cancelled", False):
                    ledger.cancel(job_id)
                else:
                    errors = getattr(result, "errors", None) or []
                    ledger.fail(job_id, "; ".join(str(e) for e in errors)[:800] or "failed")
            _pevents.end_run(token, "ok" if ok else ("cancelled" if cancelled else "error"))
        except Exception:
            pass

    def _refresh_cleanup_button(self, *, defer: bool = False) -> None:
        """Update Cleanup button label from a downloaded-assets scan.

        ``defer=True`` schedules the scan after idle (safe for project switch /
        post-run housekeeping). Explicit user actions keep the default sync path.
        """
        btn = getattr(self, "cleanup_assets_btn", None)
        if btn is None:
            return
        if defer:
            self.after_idle(lambda: self._refresh_cleanup_button(defer=False))
            return
        if self._workspace is None:
            btn.configure(text="Cleanup", state="disabled")
            return
        try:
            from downloaded_assets import scan_downloaded_assets

            report = scan_downloaded_assets(self._workspace)
        except Exception:
            btn.configure(text="Cleanup", state="disabled")
            return
        if report.is_empty:
            btn.configure(text="Cleanup", state="disabled", text_color=_MUTED)
        else:
            btn.configure(
                text=report.button_label(),
                state="normal",
                text_color=_ACCENT_TEXT,
            )

    def _on_cleanup_downloaded_assets(self) -> None:
        if not self._require_workspace("delete downloaded assets"):
            return
        if self._running:
            messagebox.showinfo(
                "Cleanup",
                "Wait for generation to finish before deleting downloaded assets.",
            )
            return
        from downloaded_assets import delete_downloaded_assets, scan_downloaded_assets

        report = scan_downloaded_assets(self._workspace)
        if report.is_empty:
            messagebox.showinfo("Cleanup", "No downloaded pipeline assets to delete.")
            self._refresh_cleanup_button()
            return
        if not messagebox.askyesno("Delete downloaded assets", report.confirmation_message()):
            return
        self._apply_downloaded_assets_cleanup(report)

    def _offer_cleanup_after_render(self) -> None:
        """Optional post-render cleanup — never auto-deletes."""
        if self._workspace is None:
            return
        try:
            from downloaded_assets import scan_downloaded_assets

            report = scan_downloaded_assets(self._workspace)
        except Exception:
            return
        if report.is_empty:
            self._refresh_cleanup_button()
            return
        if not messagebox.askyesno(
            "Delete downloaded assets?",
            "Video is ready.\n\n" + report.confirmation_message(),
        ):
            self._refresh_cleanup_button()
            return
        self._apply_downloaded_assets_cleanup(report)

    def _apply_downloaded_assets_cleanup(self, report) -> None:
        from downloaded_assets import delete_downloaded_assets

        result = delete_downloaded_assets(
            self._workspace, confirm=True, report=report,
        )
        # Silent: also remove edit_project/ handoff package (no dialog/UX change).
        try:
            from edit_project_export import delete_edit_project

            if delete_edit_project(self._workspace):
                self._append_log("[EDIT PROJECT] Removed edit_project/ with downloaded assets.\n")
        except Exception:
            pass
        # Drop in-memory results for files that no longer exist.
        for key, res in list(self._asset_results.items()):
            path = getattr(res, "path", None)
            if path is None:
                continue
            try:
                if not Path(path).is_file():
                    self._asset_results.pop(key, None)
            except OSError:
                self._asset_results.pop(key, None)
        if self._asset_manager is not None:
            try:
                self._asset_manager.manifest.load()
            except Exception:
                pass
        self._refresh_qa_ui(immediate=True)
        self._refresh_cleanup_button()
        self._sync_primary_cta()
        freed = ""
        try:
            from downloaded_assets import format_bytes

            freed = format_bytes(result.bytes_freed)
        except Exception:
            freed = f"{result.bytes_freed} B"
        if result.failed:
            lines = "\n".join(f"  • {p.name}: {err}" for p, err in result.failed[:12])
            more = "" if len(result.failed) <= 12 else f"\n  …and {len(result.failed) - 12} more"
            self._append_log(
                f"[CLEANUP] Deleted {len(result.deleted)} file(s) ({freed}); "
                f"{len(result.failed)} could not be removed.\n"
            )
            messagebox.showwarning(
                "Cleanup partially finished",
                f"Removed {len(result.deleted)} file(s) ({freed}).\n\n"
                f"Could not remove {len(result.failed)} file(s):\n{lines}{more}",
            )
        else:
            self._append_log(f"[CLEANUP] Deleted {len(result.deleted)} file(s) ({freed}).\n")
            messagebox.showinfo(
                "Cleanup complete",
                f"Removed {len(result.deleted)} downloaded asset file(s) ({freed}).",
            )

    def ambience_volume_override(self) -> Optional[float]:
        """Explicit ambience level, or None when the control is on Auto."""
        try:
            raw = float(self.smart_ambience_volume_var.get())
        except Exception:
            return None
        if raw < 0:
            return None
        return normalize_ambience_volume(raw)

    def effective_ambience_volume(self) -> float:
        """The level ambience beds will actually be planned at."""
        return self._smart_editing_settings().ambience_volume()

    def reset_ambience_volume_to_auto(self) -> None:
        self.smart_ambience_volume_var.set(-1.0)
        self._persist_smart_editing_settings()

    def _smart_editing_settings(self) -> SmartEditingSettings:
        def _lvl(var) -> str:
            return (var.get() or "Medium").strip().lower()

        mode_raw = (self.smart_mode_var.get() or "Smart").strip().lower()
        return SmartEditingSettings(
            text_effects=bool(self.smart_text_effects_var.get()),
            graphics=bool(self.smart_graphics_var.get()),
            map_niche=bool(self.smart_map_niche_var.get()),
            sound_effects=bool(self.smart_sfx_var.get()),
            visual_transitions=bool(self.smart_visual_transitions_var.get()),
            scene_ambience=bool(self.smart_scene_ambience_var.get()),
            intensity=_lvl(self.smart_sfx_intensity_var),
            text_effects_intensity=_lvl(self.smart_text_intensity_var),
            sound_effects_intensity=_lvl(self.smart_sfx_intensity_var),
            visual_transitions_intensity=_lvl(self.smart_transitions_intensity_var),
            scene_ambience_intensity=_lvl(self.smart_ambience_intensity_var),
            scene_ambience_volume=self.ambience_volume_override(),
            mode="automatic" if mode_raw.startswith("auto") else "smart",
        )

    def _render_smart_editing_settings(self) -> SmartEditingSettings:
        """The render's Smart Editing settings; Modern Tech News keeps VO + music first and hard cuts dominant."""
        settings = self._smart_editing_settings()
        if self._modern_tech_on():
            from modern_tech import smart_editing_settings

            settings = smart_editing_settings(settings)
        if _enoch_template_active(self):
            from ancient_texts.integration import smart_editing_settings as enoch_settings

            settings = enoch_settings(settings)
        from ui import pk_section as _pk

        if getattr(self, "generation_mode", "normal") == "normal" and _pk.is_active(self):   # PK: no word pop-ups, effects high (ui/pk_section.py)
            settings = _pk.smart_settings(settings)
        if self._normal_hybrid_style_on() and not settings.graphics:
            settings = dataclasses.replace(settings, graphics=True)   # Hybrid Map graphics need the Graphics switch; this render only, the saved switch is untouched
        return settings

    def _smart_editing_settings_dict(self) -> dict:
        payload = self._smart_editing_settings().to_settings_dict()
        payload["ken_burns"] = bool(self.zoom_var.get())
        payload["ken_burns_intensity"] = self.ken_burns_intensity_var.get().lower()
        return payload

    def caption_style(self) -> str:
        """The render's caption style id (video_generator.CAPTION_STYLES)."""
        return "pakmap" if self.caption_style_var.get() == "PakMap" else "classic"

    def _persist_caption_style(self) -> None:
        self._settings["caption_style"] = self.caption_style()
        save_settings(self._settings)

    def _persist_setting(self, key: str, value) -> None:
        """Save one app-wide choice (only when it actually changed)."""
        if self._settings.get(key) == value:
            return
        self._settings[key] = value
        try:
            save_settings(self._settings)
        except Exception:
            pass

    def _build_production_panel(self, parent) -> None:
        """Settings → This project → PRODUCTION: what is running, what failed and why, and what this project's
        production has cost and saved — computed from the project's production event log (production.analytics)."""
        ctk.CTkFrame(parent, fg_color=_BORDER, height=1).pack(fill="x", padx=20, pady=(8, 0))
        ctk.CTkLabel(
            parent, text="PRODUCTION", font=ctk.CTkFont(size=11, weight="bold"), text_color=_MUTED,
        ).pack(anchor="w", padx=20, pady=(16, 4))
        status_var = ctk.StringVar(value="")
        ctk.CTkLabel(
            parent, textvariable=status_var, font=ctk.CTkFont(size=12), text_color=_TEXT, anchor="w",
            justify="left", wraplength=430,
        ).pack(anchor="w", padx=20, pady=(0, 6))
        report_box = ctk.CTkTextbox(parent, height=260, wrap="word", font=ctk.CTkFont(family="Menlo", size=11))
        report_box.pack(fill="x", padx=20, pady=(0, 6))
        report_box.insert("1.0", "Open a project to see its production report." if self._workspace is None else "Loading…")
        report_box.configure(state="disabled")
        buttons = ctk.CTkFrame(parent, fg_color="transparent")
        buttons.pack(fill="x", padx=20, pady=(0, 16))
        report_text = {"text": ""}

        def show(text: str, status: str) -> None:
            try:
                report_text["text"] = text
                status_var.set(status)
                report_box.configure(state="normal")
                report_box.delete("1.0", "end")
                report_box.insert("1.0", text)
                report_box.configure(state="disabled")
            except Exception:
                pass  # the Settings window was closed meanwhile

        def refresh() -> None:
            ws = self._workspace
            if ws is None:
                return

            def worker() -> None:
                try:
                    from production import analytics as _pa
                    from production import jobs as _pj

                    st = _pj.current().status()
                    parts = []
                    if st["active"]:
                        parts.append(f"{st['active']} job(s) in progress")
                    if st["failed"]:
                        why = ", ".join(f"{k} {v}" for k, v in st["failed_by_class"].items())
                        parts.append(f"{st['failed']} failed ({why})" + (f" — {st['retryable']} can simply be retried" if st["retryable"] else ""))
                    status = "; ".join(parts) or "Nothing running and nothing failed."
                    text = _pa.format_report(_pa.project_report(ws))
                except Exception as exc:
                    status, text = "", f"The report could not be built: {exc}"
                self.after(0, lambda: show(text, status))

            threading.Thread(target=worker, daemon=True).start()

        def copy_report() -> None:
            if report_text["text"]:
                self.clipboard_clear()
                self.clipboard_append(report_text["text"])
                self._notify_saved("Production report copied", button=copy_btn)

        def recover() -> None:
            ws = self._workspace
            if ws is None:
                return

            def worker() -> None:
                try:
                    from production import jobs as _pj
                    from production import recovery as _pr

                    images = Path(self.images_var.get().strip()) if self.images_var.get().strip() else ws.assets_dir
                    report = _pr.apply(_pr.scan_project(ws, images_dir=images, ledger=_pj.current()), ws)
                    msg = report.summary()
                except Exception as exc:
                    msg = f"Recovery could not run: {exc}"
                self.after(0, lambda: (messagebox.showinfo("Clean up interrupted work", msg), refresh()))

            threading.Thread(target=worker, daemon=True).start()

        _make_button(buttons, "Refresh", refresh, width=90).pack(side="left", padx=(0, 8))
        copy_btn = _make_button(buttons, "Copy report", copy_report, width=110)
        copy_btn.pack(side="left", padx=(0, 8))
        _make_button(buttons, "Clean up interrupted work", recover).pack(side="left")
        ctk.CTkLabel(
            parent,
            text="Half-finished downloads and broken render-cache entries are also cleaned automatically when a "
                 "project opens. Finished media, CSVs, narration and final videos are never touched.",
            font=ctk.CTkFont(size=11), text_color=_MUTED, wraplength=430, justify="left",
        ).pack(anchor="w", padx=20, pady=(0, 16))
        refresh()

    def _persist_ken_burns(self) -> None:
        """Every Ken Burns switch (Smart Editing panel, Settings, Render
        options) shares zoom_var — save whichever one changed it."""
        if getattr(self, "_loading_smart_settings", False) or not hasattr(self, "smart_mode_var"):
            return
        try:
            self._persist_smart_editing_settings()
        except Exception:
            pass

    def ken_burns_zoom_amount(self) -> float:
        """How far a still image zooms over its shot: Low / Medium / High."""
        return {"low": 0.05, "medium": 0.10, "high": 0.16}.get(self.ken_burns_intensity_var.get().lower(), 0.10)

    def _persist_smart_editing_settings(self) -> None:
        payload = self._smart_editing_settings_dict()
        self._settings["smart_text_effects"] = payload["text_effects"]
        self._settings["smart_graphics"] = payload["graphics"]
        self._settings["smart_map_niche"] = payload["map_niche"]
        self._settings["smart_sound_effects"] = payload["sound_effects"]
        self._settings["smart_visual_transitions"] = payload["visual_transitions"]
        self._settings["smart_scene_ambience"] = payload["scene_ambience"]
        self._settings["smart_intensity"] = payload["intensity"]
        self._settings["smart_text_effects_intensity"] = payload["text_effects_intensity"]
        self._settings["smart_sound_effects_intensity"] = payload["sound_effects_intensity"]
        self._settings["smart_visual_transitions_intensity"] = payload["visual_transitions_intensity"]
        self._settings["smart_scene_ambience_intensity"] = payload["scene_ambience_intensity"]
        self._settings["smart_scene_ambience_volume"] = payload["scene_ambience_volume"]
        self._settings["smart_mode"] = payload["mode"]
        self._settings["ken_burns"] = payload["ken_burns"]
        self._settings["ken_burns_intensity"] = payload["ken_burns_intensity"]
        save_settings(self._settings)
        if self._workspace is not None:
            self._workspace.set_smart_editing_settings(payload)

    def _load_smart_editing_settings_from_project(self, ws) -> None:
        data = ws.smart_editing_settings()
        self.smart_text_effects_var.set(bool(data.get("text_effects", True)))
        self.smart_graphics_var.set(bool(data.get("graphics", data.get("text_effects", True))))
        self.smart_map_niche_var.set(bool(data.get("map_niche", data.get("text_effects", True))))
        self.smart_sfx_var.set(bool(data.get("sound_effects", True)))
        self.smart_visual_transitions_var.set(bool(data.get("visual_transitions", True)))
        self.smart_scene_ambience_var.set(bool(data.get("scene_ambience", True)))
        legacy = str(data.get("intensity") or "medium").title()
        if legacy not in {"Low", "Medium", "High"}:
            legacy = "Medium"

        def _set_intensity(var, key: str) -> None:
            val = str(data.get(key) or legacy).title()
            var.set(val if val in {"Low", "Medium", "High"} else legacy)

        _set_intensity(self.smart_text_intensity_var, "text_effects_intensity")
        _set_intensity(self.smart_sfx_intensity_var, "sound_effects_intensity")
        _set_intensity(self.smart_transitions_intensity_var, "visual_transitions_intensity")
        _set_intensity(self.smart_ambience_intensity_var, "scene_ambience_intensity")
        amb_vol = normalize_ambience_volume(data.get("scene_ambience_volume"))
        self.smart_ambience_volume_var.set(-1.0 if amb_vol is None else amb_vol)
        mode = str(data.get("mode") or "smart").title()
        self.smart_mode_var.set("Automatic" if mode.lower().startswith("auto") else "Smart")
        self._loading_smart_settings = True
        try:
            if "ken_burns" in data:
                self.zoom_var.set(bool(data.get("ken_burns")))
            kb = str(data.get("ken_burns_intensity") or self.ken_burns_intensity_var.get()).title()
            self.ken_burns_intensity_var.set(kb if kb in {"Low", "Medium", "High"} else "Medium")
        finally:
            self._loading_smart_settings = False

    def _clear_render_preview(self) -> None:
        """Drop final-render thumbnail/path so project switches don't show stale media."""
        self._last_output = None
        if not getattr(getattr(self, "_export_job", None), "running", False):
            self._export_job = None   # the Export page must not show another project's finished job
        self._prev_image = None
        panel = getattr(self, "_preview_panel", None)
        thumb = getattr(self, "_thumb_label", None)
        if thumb is not None:
            try:
                thumb.configure(image=None, text="")
            except Exception:
                pass
        if panel is not None:
            try:
                panel.grid_forget()
            except Exception:
                pass

    def _reset_project_session_ui(self) -> None:
        """Clear in-memory UI tied to the previous project (preview, log, scene chrome)."""
        self._clear_render_preview()
        self._clear_log()
        self._resolved_style = None
        self._style_prompt_adornment = ""
        self._scene_rows = []
        self._scene_row_signature = ()
        self._scene_row_widgets = {}
        self._editorial_plan_cache = None
        self._editorial_plan_mtime = 0.0
        self._editorial_scene_index = None
        if hasattr(self, "details_title_var"):
            self.details_title_var.set("Selected scene")
        if hasattr(self, "details_text_var"):
            self.details_text_var.set(
                "Select a scene in Visual Plan to inspect assets and editorial cues."
            )
        self.scenes_summary_var.set("")

    def _bind_workspace_paths(self) -> None:
        ws = self._workspace
        if ws is None:
            return
        ws.ensure_dirs()
        self.images_var.set(str(ws.assets_dir))
        if ws.csv_path.is_file():
            self.csv_var.set(str(ws.csv_path))
        elif not self.csv_var.get().strip() or not path_is_inside(Path(self.csv_var.get()), ws.root):
            self.csv_var.set("")
        found = ws.find_voiceover_audio()
        if found is not None:
            # Old projects may have active_voiceover_source "tts" — treat as imported.
            self._set_active_voiceover(found, source="imported")
        else:
            current = self.audio_var.get().strip()
            if current and (not path_is_inside(Path(current), ws.root) or not Path(current).is_file()):
                self.audio_var.set("")
            elif not current:
                self.audio_var.set("")
            self._refresh_voiceover_active_label()
            self._bind_voice_player_to(None)
        self.output_var.set(str(ws.next_final_path()))
        # the project's own script, whatever the script mode (it was only reloaded in the AI-script modes); a project with none
        # starts empty, so the previous project's script is never shown -- or saved -- as this one's
        try:
            text = ws.script_path.read_text(encoding="utf-8") if ws.script_path.is_file() else ""
        except OSError:
            text = ""
        if getattr(self, "_script_save_job", None):
            try:
                self.after_cancel(self._script_save_job)
            except Exception:
                pass
            self._script_save_job = None
        self.script_box.delete("1.0", "end")
        if text.strip():
            self.script_box.insert("1.0", text)
        self._sync_script_watermark()
        self._refresh_csv_prompt_script_boxes()
        if hasattr(self, "_overscaled_csv_var"):
            if ws.overscaled_csv_path.is_file():
                self._overscaled_csv_var.set(str(ws.overscaled_csv_path))
                self._restore_overscaled_settings(ws.overscaled_csv_path)
                self._load_overscaled_csv(str(ws.overscaled_csv_path))
            else:
                self._overscaled_csv_var.set("")
                self._overscaled_scene_graph = None
                self._overscaled_enabled_var.set(False)
                self._overscaled_controls.grid_remove()
                if self.generation_mode == "overscaled":
                    self.generation_mode = "normal"
        if hasattr(self, "_pakmap_csv_var"):
            self._restore_pakmap_settings()
            if ws.pakmap_csv_path.is_file():
                self._pakmap_csv_var.set(str(ws.pakmap_csv_path))
                if self.generation_mode != "overscaled" and self._load_pakmap_csv(str(ws.pakmap_csv_path)):
                    self._pakmap_enabled_var.set(True)
                    self._pakmap_controls.grid()
                    self.generation_mode = "pakmap"
            else:
                self._pakmap_csv_var.set("")
                self._pakmap_deactivate()
        self._restore_hybrid(ws)
        self._restore_starmap(ws)
        self._restore_weather(ws)
        self._restore_whatif(ws)
        self._war_deactivate()   # War Documentary is chosen per session, never restored with a project
        self._health_deactivate()   # Health Cinema likewise
        self._reptheory_deactivate()   # Rep Theory likewise
        _pt_section.deactivate(self)   # Product Trailer likewise
        _rc_section.deactivate(self)   # Roblox Cinema likewise
        _vm_section.deactivate(self, remember=False)   # Voxel Map likewise, until resume_on_open below
        _ct_section.deactivate(self, remember=False)   # City Timelapse likewise, until resume_on_open below
        _tt_section.deactivate(self, remember=False)   # Toon Tales likewise, until resume_on_open below
        _tv_section.deactivate(self, remember=False)   # Toy Vehicles likewise, until resume_on_open below
        _ks_section.deactivate(self, remember=False)   # Kids Stories likewise, until resume_on_open below
        _sm_section.deactivate(self, remember=False)   # Stickman likewise, until resume_on_open below
        _ph_section.deactivate(self, remember=False)   # Prepper Host likewise, until resume_on_open below
        _hcd_section.deactivate(self, remember=False)   # Home Countdown likewise, until resume_on_open below
        _rx_section.deactivate(self, remember=False)   # Reaction Compilation likewise, until resume_on_open below
        _ds_section.deactivate(self, remember=False)   # Doodle Survival likewise, until resume_on_open below
        _st_section.deactivate(self, remember=False)   # Senior Trivia likewise, until resume_on_open below
        _rs_section.deactivate(self, remember=False)   # Reddit Shorts likewise, until resume_on_open below
        _ad_section.deactivate(self, remember=False)   # AI Director likewise, until resume_on_open below
        _ff_section.deactivate(self, remember=False)   # Food Files likewise, until resume_on_open below
        _sk_section.deactivate(self, remember=False)   # Skin Care likewise, until resume_on_open below
        _av_section.deactivate(self, remember=False)   # Aviation likewise, until resume_on_open below
        _gl_section.deactivate(self, remember=False)   # Game Launch likewise, until resume_on_open below
        _oc_section.deactivate(self, remember=False)   # Ocean Predators likewise, until resume_on_open below
        _pc_section.deactivate(self, remember=False)   # Motivation likewise, until resume_on_open below
        _kl_section.deactivate(self)   # Kids Learn likewise
        _rh_section.deactivate(self)   # Rules Horror likewise
        _vm_section.resume_on_open(self)   # a project left on the Voxel Map page opens on it again; nothing runs until Generate
        _ct_section.resume_on_open(self)   # a project left on the City Timelapse page opens on it again; nothing runs until Generate
        _tt_section.resume_on_open(self)   # a project left on the Toon Tales page opens on it again; nothing runs until Generate
        _tv_section.resume_on_open(self)   # a project left on the Toy Vehicles page opens on it again; nothing runs until Generate
        _ks_section.resume_on_open(self)   # a project left on the Kids Stories page opens on it again; nothing runs until Generate
        _sm_section.resume_on_open(self)   # a project left on the Stickman page opens on it again; nothing runs until Generate
        _ph_section.resume_on_open(self)   # a project left on the Prepper Host page opens on it again; nothing runs until Generate
        _hcd_section.resume_on_open(self)   # a project left on the Home Countdown page opens on it again; nothing runs until Generate
        _rx_section.resume_on_open(self)   # a project left on the Reaction Compilation page opens on it again; nothing runs until Generate
        _ds_section.resume_on_open(self)   # a project left on the Doodle Survival page opens on it again; nothing runs until Make video
        _st_section.resume_on_open(self)   # a project left on the Senior Trivia page opens on it again; nothing runs until Generate
        _rs_section.resume_on_open(self)   # a project left on the Reddit Shorts page opens on it again; nothing runs until Generate
        _ad_section.resume_on_open(self)   # a project left on the AI Director page opens on it again; nothing runs until Generate
        _ff_section.resume_on_open(self)   # a project left on the Food Files page opens on it again; nothing runs until Generate
        _sk_section.resume_on_open(self)   # a project left on the Skin Care page opens on it again; nothing runs until Generate
        _av_section.resume_on_open(self)   # a project left on the Aviation page opens on it again; nothing runs until Generate scenes
        _gl_section.resume_on_open(self)   # a project left on the Game Launch page opens on it again; nothing runs until Generate
        _oc_section.resume_on_open(self)   # a project left on the Ocean Predators page opens on it again; nothing runs until Generate
        _pc_section.resume_on_open(self)   # a project left on the Motivation page opens on it again; nothing runs until Generate
        self._sync_export_csv_link()
        self._sync_primary_cta()
        self._refresh_voice_playback_buttons()
        self._rehydrate_visual_plan_from_workspace()

    def _rehydrate_visual_plan_from_workspace(self) -> None:
        """Restore rich VisualDirector fields from ai_visual_plan.json on project open."""
        ws = self._workspace
        if ws is None:
            return
        path = ws.visual_plan_json_path
        if not path.is_file():
            return
        try:
            import json

            payload = json.loads(path.read_text(encoding="utf-8"))
            self._visual_plan = parse_visual_plan(payload)
            print(f"[VISUAL] Rehydrated AI visual plan ({len(self._visual_plan.scenes)} scenes).")
        except Exception as exc:
            print(f"[VISUAL] Could not rehydrate ai_visual_plan.json ({exc}).")

    def _refresh_project_menu(self) -> None:
        """Keep label map in sync. Never show a project name with no workspace."""
        projects = list_projects(self._projects_root_path())
        self._project_labels = {}
        for p in projects:
            label = f"#{p.display_seq()}  {p.title}"
            self._project_labels[label] = p.project_id
        self._project_menu_lock = True
        try:
            if self._workspace is None:
                self.project_menu_var.set("(none)")
            else:
                current = next(
                    (lab for lab, pid in self._project_labels.items()
                     if pid == self._workspace.project_id),
                    "(none)",
                )
                self.project_menu_var.set(current)
            menu = getattr(self, "_project_menu", None)
            if menu is not None:
                values = ["(none)"] if self._workspace is None else (
                    [self.project_menu_var.get()] if self.project_menu_var.get() != "(none)" else ["(none)"]
                )
                menu.configure(values=values)
        finally:
            self._project_menu_lock = False

    def _update_project_indicator(self) -> None:
        ws = self._workspace
        if ws is None:
            self.current_project_title_var.set("No project")
            self.current_project_meta_var.set("Choose a project to start")
            self._project_chip_full = "No project"
            self._apply_chip_text()
            return
        chip = f"#{ws.display_seq()}  {ws.title}"
        self.current_project_title_var.set(ws.title)
        self.current_project_meta_var.set(f"#{ws.display_seq()}  ·  {ws.project_id}")
        self._project_chip_full = chip
        self._apply_chip_text()

    def _mirror_result_into_workspace(self, result, *, sync_state: bool = True) -> None:
        ws = self._workspace
        if ws is None or result is None or not getattr(result, "ok", False):
            return
        path = getattr(result, "path", None)
        if path is None:
            return
        source = getattr(result, "source", None)
        name = getattr(source, "value", None) or str(source or "")
        ws.mirror_provider_asset(name, getattr(result, "scene_number", ""), Path(path))
        if sync_state:
            ws.sync_state_copies()

    def _flush_log_disk(self) -> None:
        self._log_disk_scheduled = False
        if not self._log_disk_buf or self._workspace is None:
            self._log_disk_buf.clear()
            return
        chunk = "".join(self._log_disk_buf)
        self._log_disk_buf.clear()
        try:
            self._workspace.append_log(chunk)
        except Exception:
            pass

    def _schedule_log_disk_flush(self) -> None:
        if self._log_disk_scheduled:
            return
        self._log_disk_scheduled = True
        # Batch disk writes — open/append/close per line freezes Windows during Generate.
        self.after(400, self._flush_log_disk)

    # ---------- browse helpers ----------

    def _browse_csv(self) -> None:
        if not self._require_workspace("import a CSV"):
            return
        path = filedialog.askopenfilename(
            title="Select script CSV",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
            initialdir=str(_browse_start_dir()),
        )
        if path:
            dest = self._workspace.copy_csv_in(Path(path))
            try:
                from learning.events import note_import as _lrn
                _lrn(self, "normal", path=path, final_path=dest)
            except Exception:
                pass
            self.csv_var.set(str(dest))
            self._sync_images_dir()
            self._refresh_scene_preview()
            if self._production_mode_is_local():
                self._refresh_local_asset_check()
            self._goto_workflow_view("visual_plan")
            self._sync_primary_cta()

    def _script_mode_is_ai(self) -> bool:
        if self._production_mode_is_local():
            return False
        mode = getattr(self, "_mode_seg", None)
        if mode is None:
            return True
        return mode.get() in _PASTE_SCRIPT_MODES

    def _script_mode_is_vo(self) -> bool:
        if self._production_mode_is_local():
            return False
        mode = getattr(self, "_mode_seg", None)
        if mode is None:
            return False
        return mode.get() in _VO_AWARE_MODES

    def _production_mode_is_local(self) -> bool:
        seg = getattr(self, "_prod_mode_seg", None)
        if seg is None:
            return False
        return seg.get() in _LOCAL_ASSETS_PROD_MODES

    def _local_assets_dir(self) -> Path | None:
        raw = self.local_assets_var.get().strip() if hasattr(self, "local_assets_var") else ""
        if not raw:
            return None
        path = Path(raw)
        return path if path.is_dir() else None

    def _on_production_mode(self, value: str) -> None:
        local = value in _LOCAL_ASSETS_PROD_MODES
        if getattr(self, "_script_mode_wrap", None) is not None:
            if local:
                self._script_mode_wrap.grid_remove()
            else:
                self._script_mode_wrap.grid()
        # Hide AI/Cloud panels when entering Local Assets
        if getattr(self, "_csv_block", None) is not None:
            self._csv_block.grid_remove()
        if getattr(self, "_ai_block", None) is not None:
            self._ai_block.grid_remove()
        if getattr(self, "_vo_block", None) is not None:
            self._vo_block.grid_remove()
        if getattr(self, "_local_assets_block", None) is not None:
            if local:
                self._local_assets_block.grid(row=1, column=0, sticky="ew", padx=16, pady=(10, 0))
            else:
                self._local_assets_block.grid_remove()
        if getattr(self, "_voice_panel", None) is not None:
            if local:
                self._voice_panel.grid_remove()
            else:
                self._voice_panel.grid(row=2, column=0, sticky="ew", padx=16, pady=(10, 0))
        if local:
            self._refresh_local_asset_check()
        else:
            # Restore the previously selected AI/Cloud script mode panel
            try:
                self._on_script_mode(self._mode_seg.get())
            except Exception:
                pass
        self._sync_primary_cta()

    def _browse_local_assets_folder(self) -> None:
        if not self._require_workspace("choose a local assets folder"):
            return
        initial = self.local_assets_var.get().strip() or str(self._workspace.root)
        picked = filedialog.askdirectory(title="Choose Local Assets folder", initialdir=initial or None)
        if not picked:
            return
        self.local_assets_var.set(picked)
        self._refresh_local_asset_check()
        self._append_log(f"[LOCAL] Assets folder: {picked}\n")

    def _browse_csv_local_video_folder(self) -> None:
        """AI / Cloud → Import CSV: optional folder of numbered files for the CSV's local_video / local_image rows."""
        if not self._require_workspace("choose a local video folder"):
            return
        initial = self.local_assets_var.get().strip() or str(self._workspace.root)
        picked = filedialog.askdirectory(title="Choose local video folder", initialdir=initial or None)
        if not picked:
            return
        self.local_assets_var.set(picked)
        self._append_log(f"[LOCAL] Local video folder: {picked}\n")
        self._match_local_video_folder()

    def _match_local_video_folder(self) -> None:
        """Match the folder's numbered files to this plan's local rows now, by each row's own scene number.

        Only rows the CSV already marks local_video / local_image are touched; a clip attached with Local clip is kept
        (AssetManager reuses MANUAL records), and a scene with no file in the folder shows NEEDS ACTION."""
        if self._running:
            self._append_log("[LOCAL] Folder will be used for local scenes when this run resolves them.\n")
            return
        scenes = [
            s for s in self._scene_rows
            if s.wants_local_numbered and _scene_key(s.scene_number) not in self._busy_scenes
        ]
        if not scenes:
            return
        if not self.images_var.get().strip():
            self._sync_images_dir()
        images_dir = self._scene_action_images_dir()
        tokens: dict[str, int] = {}
        for scene in scenes:
            key = _scene_key(scene.scene_number)
            tokens[key] = self._qa.begin_job(key, "adding_local")
            self._busy_scenes.add(key)
            self._set_scene_status(scene.scene_number, "adding_local")
        self._paint_qa_chrome()
        self._append_log(f"[LOCAL] Matching {len(scenes)} local scene(s) to the folder by scene number…\n")

        def worker() -> None:
            old_out, old_err = sys.stdout, sys.stderr
            writer = _QueueWriter(self._ui_queue)
            _redirect_output(writer)
            try:
                try:
                    mgr = self._ensure_asset_manager(images_dir)
                except Exception as exc:
                    mgr, setup_error = None, str(exc)
                for scene in scenes:
                    key = _scene_key(scene.scene_number)
                    if mgr is None:
                        result = AssetResult(
                            scene.scene_number, None, None, AssetSource.LOCAL,
                            SceneStatus.NEEDS_ACTION, error=setup_error,
                        )
                    elif not mgr.with_source_override(scene).wants_local_numbered:
                        # Change Source moved this scene off local; leave it as it is.
                        result = self._asset_results.get(key)
                    else:
                        try:
                            result = mgr.resolve_scene(scene)
                        except Exception as exc:
                            result = AssetResult(
                                scene.scene_number, None, None, AssetSource.LOCAL,
                                SceneStatus.NEEDS_ACTION, error=str(exc),
                            )
                        try:
                            self._mirror_result_into_workspace(result, sync_state=False)
                        except Exception:
                            pass
                    self._ui_queue.put(("scene_result", (scene.scene_number, tokens.get(key, 0), result)))
            finally:
                writer.flush()
                _restore_output(writer)
                try:
                    if self._workspace is not None:
                        self._workspace.sync_state_copies()
                except Exception:
                    pass

        threading.Thread(target=worker, daemon=True).start()

    def _refresh_local_asset_check(self) -> None:
        """Lightweight CSV ↔ folder status for the Local Assets panel."""
        if getattr(self, "_local_check_var", None) is None:
            return
        folder = self._local_assets_dir()
        csv_path = self.csv_var.get().strip()
        if not csv_path or not Path(csv_path).is_file():
            self._local_check_var.set("Select a CSV and local assets folder to check.")
            return
        if folder is None:
            self._local_check_var.set("Choose a Local Assets folder to check numbered files.")
            return
        try:
            import csv as _csv
            from providers.local_assets import check_local_assets

            with open(csv_path, newline="", encoding="utf-8-sig") as fh:
                rows = list(_csv.DictReader(fh))
            scenes = [SceneRow.from_csv_row(r) for r in rows if str(r.get("scene_number", "")).strip()]
            checks, ready, needs = check_local_assets(folder, scenes)
            preview_lines = [c.label for c in checks[:8]]
            if len(checks) > 8:
                preview_lines.append(f"… +{len(checks) - 8} more")
            summary = f"{ready} / {len(checks)} READY"
            if needs:
                summary += f"\n{needs} NEEDS ACTION"
            body = "\n".join(preview_lines)
            self._local_check_var.set(f"{body}\n\n{summary}" if body else summary)
        except Exception as exc:
            self._local_check_var.set(f"Could not check assets: {exc}")

    def _refresh_gemini_status(self) -> None:
        from visual_director.llm import gemini_configured

        settings = self._gemini_settings()
        if gemini_configured(settings):
            self._gemini_status_var.set("Gemini 3.6 Flash is configured.")
            self.analyze_btn.configure(state="normal")
        else:
            self._gemini_status_var.set(
                "Gemini API key required. Add GEMINI_API_KEY in Settings (⚙) "
                "or as an environment variable to enable AI Script mode."
            )
            self.analyze_btn.configure(state="disabled")

    def _on_script_mode(self, value: str) -> None:
        if self._production_mode_is_local():
            return
        if getattr(self, "_csv_block", None) is None or getattr(self, "_ai_block", None) is None:
            return
        paste = value in _PASTE_SCRIPT_MODES
        vo = value in _VO_AWARE_MODES
        # Hide all mode panels first
        self._csv_block.grid_remove()
        self._ai_block.grid_remove()
        if getattr(self, "_vo_block", None) is not None:
            self._vo_block.grid_remove()
        if getattr(self, "_local_assets_block", None) is not None:
            self._local_assets_block.grid_remove()
        if paste:
            if not self._manual_csv_backup:
                self._manual_csv_backup = self.csv_var.get()
            self._ai_block.grid(row=1, column=0, sticky="ew", padx=16, pady=(10, 0))
            self._refresh_gemini_status()
            if self._visual_plan is not None:
                self._render_scene_rows()
        elif vo:
            if not self._manual_csv_backup:
                self._manual_csv_backup = self.csv_var.get()
            if getattr(self, "_vo_block", None) is not None:
                self._vo_block.grid(row=1, column=0, sticky="ew", padx=16, pady=(10, 0))
            # Sync script text from Option 1 box when VO box is empty
            try:
                vo_text = self._vo_script_box.get("1.0", "end").strip()
                ai_text = self.script_box.get("1.0", "end").strip()
                if not vo_text and ai_text:
                    self._vo_script_box.delete("1.0", "end")
                    self._vo_script_box.insert("1.0", ai_text)
            except Exception:
                pass
            self._refresh_gemini_status()
        else:
            self._csv_block.grid(row=1, column=0, sticky="ew", padx=16, pady=(8, 0))
            if self._manual_csv_backup:
                self.csv_var.set(self._manual_csv_backup)
            self._visual_plan = None
            self._sync_export_csv_link()
            self._refresh_scene_preview()
        self._sync_primary_cta()
        self.after(30, self._recompute_scroll_fit)

    def _on_analyze_script(self) -> None:
        if not self._require_workspace("analyze a script"):
            return
        script = self.script_box.get("1.0", "end").strip()
        if not script:
            messagebox.showerror("AI Script", "Paste your complete narration script first.")
            return
        from visual_director.llm import MISSING_GEMINI_KEY, gemini_configured

        settings = self._gemini_settings()
        if not gemini_configured(settings):
            messagebox.showerror("AI Script", MISSING_GEMINI_KEY)
            return
        self.analyze_btn.configure(state="disabled", text="Analyzing…")
        if getattr(self, "top_analyze_btn", None) is not None:
            self.top_analyze_btn.configure(state="disabled")
        self.status_var.set("Analyzing script…")
        self._append_log("\n[AI] Analyzing script with Gemini…\n")
        self.progress.set(0.02)

        def on_progress(message: str, fraction: float | None = None) -> None:
            def ui_update() -> None:
                self._append_log(f"[AI] {message}\n")
                self.status_var.set(message[:80])
                if fraction is not None:
                    self.progress.set(max(0.02, min(0.92, float(fraction))))

            self.after(0, ui_update)

        def work():
            try:
                from visual_director import VisualDirector
                from visual_director.director import gemini_plan_settings, script_word_count
                from style_engine import style_prompt_adornment
                from visual_allocation import (
                    apply_allocation_to_plan,
                    build_plan_validation_report,
                    load_allocation_settings,
                )

                words = script_word_count(script)
                opts = gemini_plan_settings(words)
                self.after(
                    0,
                    lambda: self._append_log(
                        f"[AI] Script ~{words} words — Gemini thinking={opts['thinking_level']}, "
                        f"timeout={int(opts['timeout'])}s\n"
                    ),
                )

                resolved = self._resolve_project_style(script=script, persist=True)
                guidance = style_prompt_adornment(resolved)
                modern_tech = self._modern_tech_on()
                if modern_tech:
                    from modern_tech import editorial_guidance

                    guidance = "\n".join(g for g in (guidance, editorial_guidance(script)) if g)
                    self.after(0, lambda: self._append_log("[MODERN TECH] Editorial guidance added.\n"))
                enoch_template = _enoch_template_active(self)
                if enoch_template:
                    from ancient_texts.integration import guidance as enoch_guidance

                    guidance = "\n".join(g for g in (guidance, enoch_guidance(script)) if g)
                state_dir = (
                    self._workspace.state_dir if self._workspace is not None else None
                )
                plan = VisualDirector(settings=settings).plan(
                    script,
                    style_guidance=guidance,
                    on_progress=on_progress,
                    state_dir=state_dir,
                )
                source = getattr(plan, "analyzer_source", "gemini")
                if source == "cache":
                    done_msg = "Script analysis complete (cached)."
                elif source == "backup":
                    done_msg = "Gemini unavailable — backup analysis completed."
                else:
                    done_msg = "Script analysis complete."
                self.after(0, lambda m=done_msg: self.status_var.set(m))
                self.after(0, lambda m=done_msg: self._append_log(f"[AI] {m}\n"))
                self.after(
                    0,
                    lambda: self._append_log("[ALLOC] Running visual allocation…\n"),
                )
                from vo_planner.preferences import (
                    allocation_settings_for_plan,
                    apply_asset_mix_to_plan,
                )

                mix = self._read_vo_asset_mix()
                base_alloc = load_allocation_settings(self._workspace)
                alloc_settings = allocation_settings_for_plan(
                    mix, len(plan.scenes), base_alloc
                )
                bundle = apply_allocation_to_plan(plan, alloc_settings, resolved)
                # Soft-enforce Asset mix % (Flow Video / Flow Image) onto the
                # executable plan so UI targets reach CSV generation.
                mixed = apply_asset_mix_to_plan(plan, mix)
                plan.scenes = list(mixed.scenes)
                plan.warnings = list(mixed.warnings)
                if modern_tech:
                    # last, after allocation and the asset mix (which reassign providers by quota): Modern Tech's
                    # routing survives, and it cannot add Flow work, so the user's Flow budget stays the ceiling
                    from modern_tech import refine_plan
                    from modern_tech.editorial import flow_generations

                    lines, flow_before = [], flow_generations(plan)
                    refine_plan(plan, on_log=lines.append)
                    self.after(0, lambda t="\n".join(lines), n=len(plan.scenes), b=flow_before, a=flow_generations(plan):
                               self._append_log(f"{t}\n[MODERN TECH] Refined plan — {n} scene(s); Flow video {b['video']}"
                                                f" -> {a['video']}, Flow image {b['image']} -> {a['image']}.\n"))
                if enoch_template:  # last, like Modern Tech's pass: it can only remove Flow work, never add it
                    self._enoch_template_refine(plan, script)
                self._enrich_entity_prompts(plan)
                n_flow_v = sum(
                    1
                    for s in plan.scenes
                    if (s.provider_preference or "") == "flow_video"
                    or (s.asset_type or "") in ("video", "flow_video")
                )
                self.after(
                    0,
                    lambda n=n_flow_v, pct=float(mix.flow_video_pct): self._append_log(
                        f"[ALLOC] Asset mix applied — {n} Flow video scene(s) "
                        f"(target {pct:.0f}% of video bucket)\n"
                    ),
                )
                plan.set_allocation(bundle.to_dict())
                report = build_plan_validation_report(plan, bundle)
                self.after(0, lambda r=report: self._append_log(f"\n{r}\n"))
                self.after(
                    0,
                    lambda: self._append_log(
                        f"[ALLOC] Visual allocation — {bundle.ai_assigned}/{bundle.ai_budget_limit} "
                        f"Flow video (credits), {bundle.flow_image_assigned} Flow image (free) "
                        f"({bundle.ai_opportunities} opportunities)\n"
                    ),
                )
                self.after(
                    0,
                    lambda: self._append_log(
                        f"[AI] Plan ready — {len(plan.scenes)} scene(s).\n"
                    ),
                )
                self.after(0, lambda p=plan: self._apply_ai_plan(p))
            except Exception as exc:
                msg = str(exc)
                self.after(0, lambda m=msg: self._analyze_failed(m))

        threading.Thread(target=work, daemon=True).start()

    def _analyze_failed(self, message: str) -> None:
        self.analyze_btn.configure(state="normal", text="Analyze Script")
        if getattr(self, "top_analyze_btn", None) is not None:
            self.top_analyze_btn.configure(state="normal")
        self.status_var.set("Ready")
        self.progress.set(0)
        self._refresh_gemini_status()
        messagebox.showerror("AI Script", message)

    def _apply_ai_plan(self, plan) -> None:
        # Full-screen map scenes where the narration places the story
        # somewhere real (see visual_director.map_pass) — AI plans only.
        try:
            from visual_director.map_pass import add_map_scenes

            maps = add_map_scenes(plan)
            if maps:
                self._append_log(f"[AI] {maps} scene(s) will show an animated map of the place named.\n")
        except Exception as exc:
            self._append_log(f"[AI] Map scenes skipped: {exc}\n")
        self._visual_plan = plan
        # New beat structure invalidates prior VO-aligned Time windows.
        self._invalidate_stale_editorial_timeline()
        if self._workspace is None:
            self._sync_images_dir()
            csv_path = Path(self.images_var.get()).resolve().parent / "ai_visual_plan.csv"
        else:
            script = self.script_box.get("1.0", "end").strip()
            if script:
                self._workspace.save_script(script)
            plan_payload = plan.to_dict()
            try:
                from vo_planner.bridge import merge_vo_aware_into_payload

                plan_payload = merge_vo_aware_into_payload(plan, plan_payload)
            except Exception:
                pass
            # Property Video only: scene_number -> property_id, stored beside
            # the plan so research candidates stay scoped to their own
            # listing. Absent (and inert) for the normal YouTube workflow.
            pending_scope = getattr(self, "_pending_property_scope", None)
            if pending_scope:
                plan_payload["property_scope"] = dict(pending_scope)
                self._pending_property_scope = None
            self._workspace.save_visual_plan_json(plan_payload)
            csv_path = self._workspace.csv_path
            csv_path.parent.mkdir(parents=True, exist_ok=True)
        plan.write_csv(csv_path)
        self.csv_var.set(str(csv_path))
        self._sync_images_dir()
        self._refresh_scene_preview()
        self._visual_plan = plan
        self._render_scene_rows()
        self.analyze_btn.configure(state="normal", text="Analyze Script")
        if getattr(self, "top_analyze_btn", None) is not None:
            self.top_analyze_btn.configure(state="normal")
        self.status_var.set("Review scenes, then generate assets")
        self.progress.set(1.0)
        self._sync_export_csv_link()
        self._sync_primary_cta()
        self._append_log("\n[AI] Visual plan ready — review scenes, then Generate Video.\n")
        self._append_log(plan.format_preview() + "\n")
        self._goto_workflow_view("visual_plan")

    def _export_ai_csv(self) -> None:
        if self._visual_plan is None:
            messagebox.showinfo("Export CSV", "Analyze a script first.")
            return
        path = filedialog.asksaveasfilename(
            title="Export visual plan CSV",
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
            initialfile="ai_visual_plan.csv",
        )
        if path:
            self._visual_plan.write_csv(Path(path))
            messagebox.showinfo("Export CSV", f"Saved:\n{path}")

    def _vo_script_text(self) -> str:
        box = getattr(self, "_vo_script_box", None)
        if box is not None:
            text = box.get("1.0", "end").strip()
            if text:
                return text
        return self.script_box.get("1.0", "end").strip()

    def _read_vo_asset_mix(self):
        from vo_planner import AssetMixPreferences

        vars_map = getattr(self, "_vo_mix_vars", None) or {}

        def _num(key: str, default: float) -> float:
            raw = vars_map.get(key)
            try:
                return float((raw.get() if raw is not None else default) or default)
            except (TypeError, ValueError):
                return default

        return AssetMixPreferences(
            video_pct=_num("video_pct", 60),
            image_pct=_num("image_pct", 40),
            stock_video_pct=_num("stock_video_pct", 35),
            flow_video_pct=_num("flow_video_pct", 15),
            youtube_video_pct=_num("youtube_video_pct", 10),
            flow_image_pct=_num("flow_image_pct", 15),
            stock_image_pct=_num("stock_image_pct", 25),
            quality_protection=True,
        ).normalized()

    def _set_vo_preview(self, text: str) -> None:
        preview = getattr(self, "_vo_preview", None)
        if preview is None:
            return
        preview.configure(state="normal")
        preview.delete("1.0", "end")
        preview.insert("1.0", text or "")
        preview.configure(state="disabled")

    def _on_upload_vo_for_plan(self) -> None:
        """Upload voiceover from Option 3 without leaving the Script / VO-Aware panel."""
        if not self._require_workspace("upload a voiceover"):
            return
        path = filedialog.askopenfilename(
            title="Select voiceover audio",
            filetypes=[
                ("Audio", "*.mp3 *.wav *.m4a *.webm *.aac *.flac"),
                ("All files", "*.*"),
            ],
            initialdir=str(_browse_start_dir()),
        )
        if not path:
            return False
        src = Path(path)
        dest = src
        if self._workspace is not None:
            self._workspace.ensure_dirs()
            dest = self._workspace.audio_dir / src.name
            try:
                if dest.resolve() != src.resolve():
                    shutil.copy2(src, dest)
            except OSError:
                dest = src
        if not self._confirm_voiceover_switch(dest, source="imported"):
            return
        self._set_active_voiceover(dest, source="imported")
        self._vo_analysis = None  # stale timing for previous audio
        self._vo_claude_plan_ready = False
        self._vo_status_var.set(f"Voiceover ready — {dest.name}")
        self.status_var.set(f"Voiceover set: {dest.name}")
        self._append_log(f"[VO] Voiceover uploaded for Claude plan: {dest.name}\n")
        self._sync_primary_cta()

    def _set_vo_busy(self, busy: bool, *, status: str = "") -> None:
        plan_btn = getattr(self, "_vo_plan_btn", None)
        csv_btn = getattr(self, "_vo_csv_btn", None)
        paste_btn = getattr(self, "_vo_paste_csv_btn", None)
        if plan_btn is not None:
            if busy:
                plan_btn.configure(state="disabled", text="Generating Claude Plan…")
            else:
                plan_btn.configure(state="normal", text="Generate Claude Plan")
        for btn in (csv_btn, paste_btn):
            if btn is not None:
                btn.configure(state="disabled" if busy else "normal")
        if status:
            self._vo_status_var.set(status)

    def _on_generate_claude_plan(self) -> None:
        """Single Option 3 action: script + VO → compact Claude Visual Production Plan."""
        if not self._require_workspace("generate a Claude plan"):
            return
        script = self._vo_script_text()
        if not script:
            messagebox.showerror("Script validation failed", "Paste your narration script first.")
            return
        audio = self.audio_var.get().strip()
        if not audio or not Path(audio).is_file():
            messagebox.showerror(
                "Voiceover validation failed",
                "Upload a voiceover audio file first.",
            )
            return
        from visual_director.llm import MISSING_GEMINI_KEY, gemini_configured

        settings = self._gemini_settings()
        if not gemini_configured(settings):
            messagebox.showerror("Script analysis failed", MISSING_GEMINI_KEY)
            return

        self._set_vo_busy(True, status="Generating Claude Plan…")
        self.status_var.set("Generating Claude Plan…")
        self._append_log("\n[CLAUDE-PLAN] Starting Generate Claude Plan…\n")
        self.progress.set(0.02)
        whisper_model = self.model_var.get().strip() or "base"
        mix = self._read_vo_asset_mix()
        state_dir = self._workspace.state_dir if self._workspace else None
        self.script_box.delete("1.0", "end")
        self.script_box.insert("1.0", script)

        def on_progress(message: str, fraction: float | None = None) -> None:
            def ui_update() -> None:
                self._append_log(f"[CLAUDE-PLAN] {message}\n")
                self.status_var.set(message[:80])
                self._vo_status_var.set(message[:120])
                if fraction is not None:
                    self.progress.set(max(0.02, min(0.92, float(fraction))))

            self.after(0, ui_update)

        def work():
            try:
                from style_engine import style_prompt_adornment
                from vo_planner import (
                    VoPlannerStageError,
                    compact_handoff_json,
                    format_plan_preview,
                    plan_from_voiceover,
                )

                resolved = self._resolve_project_style(script=script, persist=True)
                guidance = style_prompt_adornment(resolved)
                _visual, vo_plan = plan_from_voiceover(
                    script,
                    audio,
                    settings=settings,
                    state_dir=state_dir,
                    whisper_model=whisper_model,
                    style_guidance=guidance,
                    asset_mix=mix,
                    on_progress=on_progress,
                )
                # Keep mix-applied VisualPlan so Claude CSV import can enforce
                # Flow Video % even if Claude returns all stock/youtube.
                self._vo_mix_visual_plan = _visual
                # Mix preferences travel with the Claude handoff only (targets).
                handoff_obj = vo_plan.compact_handoff()
                if isinstance(handoff_obj.get("mix"), dict):
                    handoff_obj["mix"] = {
                        **mix.to_dict(),
                        "targets_only": True,
                        "quality_protection": True,
                    }
                self._vo_aware_plan = vo_plan
                self._vo_claude_handoff_json = json.dumps(
                    handoff_obj, indent=2, ensure_ascii=False
                )
                summary = format_plan_preview(vo_plan)
                # UI shows summary + truncated JSON (full JSON via Copy/Export)
                preview = summary + "\n\n--- COMPACT CLAUDE HANDOFF ---\n"
                raw = self._vo_claude_handoff_json
                if len(raw) > 12000:
                    preview += raw[:12000] + "\n… [truncated in preview — Copy/Export has full JSON]"
                else:
                    preview += raw

                def done():
                    self._vo_claude_plan_ready = True
                    self._set_vo_preview(preview)
                    warn_n = sum(
                        1 for i in vo_plan.qc_issues if i.severity in ("error", "warning")
                    )
                    self._vo_status_var.set(
                        f"Claude plan ready — {len(vo_plan.beats)} beats / "
                        f"{len(vo_plan.units)} units"
                        + (f" ({warn_n} warnings)" if warn_n else "")
                    )
                    self._set_vo_busy(False)
                    self.status_var.set("Claude plan ready — Copy, then Upload Claude CSV")
                    self.progress.set(1.0)
                    self._append_log(
                        f"[CLAUDE-PLAN] Ready — {len(vo_plan.beats)} beats, "
                        f"{len(vo_plan.units)} units. Copy for Claude, then upload CSV.\n"
                    )
                    self._sync_primary_cta()

                self.after(0, done)
            except Exception as exc:
                from vo_planner import VoPlannerStageError

                if isinstance(exc, VoPlannerStageError):
                    title = exc.title
                    msg = exc.user_message
                else:
                    title = "VisualPlan generation failed"
                    msg = str(exc) or "Unexpected error while generating Claude plan."

                def fail(t=title, m=msg):
                    self._vo_claude_plan_ready = False
                    self._set_vo_busy(False)
                    self.status_var.set("Ready")
                    self.progress.set(0)
                    self._vo_status_var.set(t)
                    self._append_log(f"[CLAUDE-PLAN] {t}: {m}\n")
                    messagebox.showerror(t, m)

                self.after(0, fail)

        threading.Thread(target=work, daemon=True).start()

    def _on_upload_claude_csv(self) -> None:
        """Import Claude-generated CSV through the existing CSV workflow."""
        if not self._require_workspace("import Claude CSV"):
            return
        path = filedialog.askopenfilename(
            title="Upload Claude CSV",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
            initialdir=str(_browse_start_dir()),
        )
        if not path:
            return
        self._import_claude_csv_path(Path(path), source_label="uploaded")

    def _on_paste_claude_csv(self) -> None:
        """Paste Claude CSV text and feed it into the existing CSV workflow."""
        if not self._require_workspace("paste Claude CSV"):
            return

        dialog = ctk.CTkToplevel(self)
        dialog.title("Paste Claude CSV Data")
        dialog.geometry("640x420")
        dialog.transient(self)
        dialog.grab_set()
        dialog.configure(fg_color=_BG)
        dialog.grid_columnconfigure(0, weight=1)
        dialog.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            dialog,
            text="Paste the CSV Claude generated (header + rows).",
            font=ctk.CTkFont(size=12),
            text_color=_MUTED,
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 6))

        box = ctk.CTkTextbox(
            dialog, 
            font=ctk.CTkFont(size=12), wrap="none",
        )
        box.grid(row=1, column=0, sticky="nsew", padx=14, pady=(0, 8))

        # Prefill from clipboard when it looks like CSV
        try:
            clip = self.clipboard_get()
            if clip and ("scene_number" in clip or "," in clip):
                box.insert("1.0", clip)
        except Exception:
            pass

        btn_row = ctk.CTkFrame(dialog, fg_color="transparent")
        btn_row.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 12))
        btn_row.grid_columnconfigure(0, weight=1)

        def cancel() -> None:
            dialog.destroy()

        def apply_paste() -> None:
            text = box.get("1.0", "end").strip()
            if not text:
                messagebox.showerror("CSV import failed", "Paste CSV content first.", parent=dialog)
                return
            try:
                self._import_claude_csv_text(text)
                dialog.destroy()
            except Exception as exc:
                try:
                    from learning.events import note_prerender_failure as _lrn
                    _lrn(self, "normal", "csv_import", error=exc, text=text)
                except Exception:
                    pass
                messagebox.showerror(
                    "CSV import failed",
                    str(exc) or "Could not import pasted CSV.",
                    parent=dialog,
                )

        ctk.CTkButton(
            btn_row, text="Cancel", width=90, height=30,
            fg_color="transparent", border_width=1, border_color=_BORDER,
            text_color=_TEXT, hover_color=_CARD_HOVER,
            command=cancel,
        ).pack(side="right")
        ctk.CTkButton(
            btn_row, text="Import CSV", width=110, height=30,
            fg_color=_ACCENT, hover_color=_ACCENT_HOV, text_color=_ACCENT_DARK,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=apply_paste,
        ).pack(side="right", padx=(0, 8))

        dialog.after(50, box.focus_set)

    def _import_claude_csv_text(self, text: str) -> None:
        """Write pasted CSV into the project and open the existing CSV path."""
        if self._workspace is None:
            raise RuntimeError("Open a project first.")
        self._workspace.ensure_dirs()
        dest = self._workspace.csv_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        # Normalize newlines; keep content as Claude provided
        normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip() + "\n"
        if "scene_number" not in normalized.split("\n", 1)[0].lower():
            # Still allow import — existing CSV path validates rows
            pass
        self._learning_pending = {"text": text}   # original text, hashed by _finish_claude_csv_import
        dest.write_text(normalized, encoding="utf-8")
        self._finish_claude_csv_import(dest, source_label="pasted")

    def _import_claude_csv_path(self, path: Path, *, source_label: str = "uploaded") -> None:
        try:
            self._learning_pending = {"path": path}
            dest = self._workspace.copy_csv_in(path)
            self._finish_claude_csv_import(dest, source_label=source_label)
        except Exception as exc:
            try:
                from learning.events import note_prerender_failure as _lrn
                _lrn(self, "normal", "csv_import", error=exc, path=path)
            except Exception:
                pass
            messagebox.showerror(
                "CSV import failed",
                str(exc) or "Could not import the Claude CSV into the existing pipeline.",
            )

    def _finish_claude_csv_import(self, dest: Path, *, source_label: str) -> None:
        _lpend, self._learning_pending = getattr(self, "_learning_pending", None) or {}, None
        self.csv_var.set(str(dest))
        self._sync_images_dir()
        # Enforce Asset mix % onto the imported CSV so Flow Video / Flow Image
        # targets are not lost when Claude returns a different provider mix.
        try:
            applied = self._enforce_asset_mix_on_csv(Path(dest))
            if applied:
                self._append_log(
                    f"[CLAUDE-PLAN] Asset mix enforced on CSV — "
                    f"{applied} Flow video scene(s)\n"
                )
        except Exception as exc:
            self._append_log(f"[CLAUDE-PLAN] Asset mix enforce skipped: {exc}\n")
        try:
            from learning.events import note_import as _lrn
            _lrn(self, "normal", path=_lpend.get("path"), text=_lpend.get("text"), final_path=dest)
        except Exception:
            pass
        self._refresh_scene_preview()
        self._goto_workflow_view("visual_plan")
        self._vo_status_var.set(f"Claude CSV {source_label} — {Path(dest).name}")
        self._append_log(f"[CLAUDE-PLAN] Claude CSV {source_label}: {Path(dest).name}\n")
        self._sync_primary_cta()

    def _visual_plan_from_csv_rows(self, rows: list) -> "VisualPlan":
        """Build a minimal VisualPlan from CSV so asset-mix can rewrite providers."""
        from visual_director.schema import VisualPlan, VisualScene

        scenes = []
        for row in rows:
            try:
                sid = int(str(row.get("scene_number") or "0").strip() or 0)
            except ValueError:
                continue
            if sid <= 0:
                continue
            asset = str(row.get("asset_type") or "stock_video").strip().lower()
            prompt = str(row.get("prompt") or "").strip()
            narr = str(row.get("script_segment") or "").strip()
            if asset in ("video", "flow_video"):
                pref, at = "flow_video", "video"
            elif asset in ("image", "flow_image"):
                pref, at = "flow_image", "image"
            elif asset in ("stock_image",):
                pref, at = "stock_image", "stock_image"
            elif asset in ("youtube_video", "youtube"):
                pref, at = "youtube", "youtube_video"
            else:
                pref, at = "stock_video", "stock_video"
            scenes.append(
                VisualScene(
                    scene_id=sid,
                    narration=narr,
                    visual_goal=prompt[:120],
                    visual_description=prompt,
                    asset_type=at,
                    provider_preference=pref,
                    search_queries=[prompt] if prompt else [],
                    timestamp_needed=False,
                    timestamp_hint="",
                    duration=4.0,
                    importance="medium",
                    fallbacks=[],
                    visual_treatment="",
                    transition="cut",
                )
            )
        return VisualPlan(topic="Claude CSV", scenes=scenes)

    def _enoch_template_refine(self, plan, script: str, csv_rows=None) -> None:
        """Enoch Template's own pass on either planning path (VisualDirector plan or imported CSV): relevance reasons, the
        AI ceiling and run limit, motifs, cards (installed in the project's Images folder), claim and structure checks.
        Writes state/enoch_template/plan_report.json. It never adds Flow work; a failure leaves the plan as it was."""
        ws = self._workspace
        lines: list = []
        try:
            from ancient_texts.integration import refine

            refine(plan, ws, script=script or "", images_dir=ws.assets_dir if ws is not None else None, csv_rows=csv_rows,
                   log=lines.append)
        except Exception as exc:
            lines.append(f"[ENOCH TEMPLATE] Refine skipped ({exc})")
        if lines:
            self.after(0, lambda t="\n".join(lines): self._append_log(t + "\n"))

    def _enrich_entity_prompts(self, plan) -> int:
        """Recurring figures (style_engine/entities.py): only for a project whose chosen style defines them (Book of
        Enoch); appends their canonical descriptions to the AI prompts of the scenes that name them, before the CSV is
        written. Any other project: nothing happens."""
        ws = self._workspace
        if ws is None or plan is None:
            return 0
        try:
            from style_engine.entities import enrich_plan
            from style_engine.loader import load_style

            sid = ws.video_style_settings().get("style_id")
            style = load_style(sid) if sid else None
            n = enrich_plan(plan, style.entities if style is not None else None)
        except Exception as exc:  # enrichment is an extra: it never blocks a plan
            self.after(0, lambda e=exc: self._append_log(f"[STYLE] Recurring figures skipped: {e}\n"))
            return 0
        if n:
            self.after(0, lambda n=n: self._append_log(f"[STYLE] Recurring figures: {n} AI prompt(s) given their canonical description.\n"))
        return n

    def _enforce_asset_mix_on_csv(self, csv_path: Path) -> int:
        """Rewrite CSV providers from current Asset mix preferences. Returns Flow video count."""
        # A BOM made the header read "﻿scene_number": every row was dropped and the CSV written back empty
        # (PK "PIA vs Emirates", 2026-11-26). And a CSV that names its own sources (map / archive / commons)
        # or carries gfx / on_screen_en columns is a finished plan: the rewrite below keeps 4 columns only.
        try:
            _raw = csv_path.read_bytes()
            if _raw.startswith(b"\xef\xbb\xbf"):
                csv_path.write_bytes(_raw[3:])
            with csv_path.open(newline="", encoding="utf-8") as _f:
                _rd = csv.DictReader(_f)
                _rows_own = list(_rd)
                _cols_own = set(_rd.fieldnames or [])
        except (OSError, csv.Error):
            _rows_own, _cols_own = [], set()
        _own_types = {"map", "archive_video", "nasa_video", "commons_image", "commons_video"}
        if _rows_own and ({"gfx", "on_screen_en"} & _cols_own
                          or any(str(r.get("asset_type") or "").strip().lower() in _own_types for r in _rows_own)):
            self._append_log("[CLAUDE-PLAN] CSV names its own sources/graphics - Asset mix left as written\n")
            return 0
        from vo_planner.preferences import apply_asset_mix_to_plan

        mix = self._read_vo_asset_mix()
        plan = getattr(self, "_vo_mix_visual_plan", None) or getattr(self, "_visual_plan", None)
        rows = []
        with csv_path.open(newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = list(reader)
        if not rows:
            return 0

        # Prefer mix-applied VO plan scene texts when scene counts match;
        # otherwise rebuild from the imported CSV itself.
        if plan is None or len(getattr(plan, "scenes", []) or []) != len(rows):
            plan = self._visual_plan_from_csv_rows(rows)
        else:
            # Overlay CSV prompts onto the mix plan so Claude's visual text wins
            # while mix can still reassign providers.
            by_num = {str(r.get("scene_number") or "").strip(): r for r in rows}
            for scene in plan.scenes:
                row = by_num.get(str(scene.scene_id))
                if not row:
                    continue
                prompt = str(row.get("prompt") or "").strip()
                narr = str(row.get("script_segment") or "").strip()
                if narr:
                    scene.narration = narr
                if prompt:
                    scene.visual_description = prompt

        mixed = apply_asset_mix_to_plan(plan, mix)
        if _enoch_template_active(self):
            self._enoch_template_refine(mixed, self._main_script_text(), csv_rows=rows)
        self._enrich_entity_prompts(mixed)
        mixed.write_csv(csv_path)
        self._visual_plan = mixed
        n_flow_v = sum(
            1
            for s in mixed.scenes
            if (s.provider_preference or "") == "flow_video"
            or (s.asset_type or "") in ("video", "flow_video")
        )
        return n_flow_v

    def _on_copy_vo_plan(self) -> None:
        plan = getattr(self, "_vo_aware_plan", None)
        raw = getattr(self, "_vo_claude_handoff_json", None)
        if not raw and plan is not None:
            from vo_planner import compact_handoff_json

            raw = compact_handoff_json(plan)
        if not raw:
            messagebox.showinfo("Copy", "Generate Claude Plan first.")
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(raw)
            self._vo_status_var.set("Compact Claude plan copied to clipboard.")
        except Exception as exc:
            messagebox.showerror("Copy", f"The plan could not be copied to the clipboard:\n{exc}\n\n"
                                         "The plan is kept. Try Copy again, or use Export JSON.")

    def _on_export_vo_plan(self) -> None:
        plan = getattr(self, "_vo_aware_plan", None)
        raw = getattr(self, "_vo_claude_handoff_json", None)
        if not raw and plan is not None:
            from vo_planner import compact_handoff_json

            raw = compact_handoff_json(plan)
        if not raw:
            messagebox.showinfo("Export JSON", "Generate Claude Plan first.")
            return
        path = filedialog.asksaveasfilename(
            title="Export Claude Visual Production Plan",
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
            initialfile="claude_visual_production_plan.json",
        )
        if path:
            Path(path).write_text(raw, encoding="utf-8")
            messagebox.showinfo("Export JSON", f"Saved:\n{path}")

    def _voiceover_source_label(self, path: Path | None = None) -> str:
        p = Path(path) if path is not None else None
        if p is None:
            raw = self.audio_var.get().strip()
            p = Path(raw) if raw else None
        if p is None or not p.is_file():
            return "none"
        # Legacy active_voiceover_source "tts" / narration.wav / voiceover_qwen* are
        # treated as normal imported audio (no special Qwen handling).
        return "imported file"

    def _refresh_voiceover_active_label(self) -> None:
        var = getattr(self, "voiceover_active_var", None)
        if var is None:
            return
        raw = self.audio_var.get().strip()
        path = Path(raw) if raw else None
        if path is None or not str(path):
            var.set("No voiceover yet — needed to render")
            return
        if not path.is_file():
            var.set(f"Missing file: {path.name} — re-import voiceover")
            return
        var.set(f"Using {path.name}")

    def _set_active_voiceover(self, path: Path | str, *, source: str) -> None:
        """Bind the single audio file the video pipeline will use."""
        p = Path(path)
        self.audio_var.set(str(p))
        if self._workspace is not None:
            try:
                self._workspace.set_active_voiceover(p, source=source)
            except OSError:
                pass
        self._refresh_voiceover_active_label()
        # Always re-point the Voice panel player — otherwise Play keeps a stale
        # path/duration from a previous longer voiceover.
        self._bind_voice_player_to(p)
        self._sync_primary_cta()
        pending = getattr(self, "_hybrid_pending_csv", None)
        if pending and p.is_file():
            # A Hybrid CSV chosen before the voiceover existed: load it now (after this call returns, on the UI thread).
            self._hybrid_pending_csv = None
            self.after(0, lambda: self._hybrid_import_csv_file(pending) if Path(pending).is_file() else None)

    def _bind_voice_player_to(self, path: Path | str | None) -> None:
        """Stop playback and lock the panel player to this file (or clear it)."""
        # Tear down any in-flight afplay/ffplay without wiping the path we set next.
        proc = self._voice_play_proc
        self._voice_play_proc = None
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=1.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

        self._voice_play_t0 = None
        self._voice_play_paused = False
        self._voice_play_paused_at = 0.0

        if path is None:
            self._voice_play_path = None
            self._voice_play_duration = 0.0
            self._set_voice_play_progress(0.0, "0:00 / 0:00")
            self._refresh_voice_playback_buttons()
            return

        p = Path(path)
        if not p.is_file():
            self._voice_play_path = None
            self._voice_play_duration = 0.0
            self._set_voice_play_progress(0.0, "0:00 / 0:00")
            self._refresh_voice_playback_buttons()
            return

        duration = self._audio_duration_seconds(p)
        self._voice_play_path = p
        self._voice_play_duration = duration
        clock = self._format_play_clock(duration) if duration > 0 else "0:00"
        self._set_voice_play_progress(0.0, f"0:00 / {clock}")
        self._refresh_voice_playback_buttons()

    def _confirm_voiceover_switch(self, new_path: Path, *, source: str) -> bool:
        current = self.audio_var.get().strip()
        if not current:
            return True
        cur = Path(current)
        try:
            if cur.resolve() == new_path.resolve():
                return True
        except OSError:
            pass
        if not cur.is_file():
            return True
        old_src = self._voiceover_source_label(cur)
        return bool(
            messagebox.askyesno(
                "Switch voiceover?",
                "Only ONE voiceover is used for the video.\n\n"
                f"Currently active:\n  {cur.name}  ({old_src})\n\n"
                f"Replace with:\n  {new_path.name}  (imported file)?\n\n"
                "The file shown in Voiceover Audio is what gets rendered.",
            )
        )

    def _browse_audio(self, *, stay: bool = False) -> bool:
        """Choose the voiceover file. True when one was set. `stay` keeps the current screen (Hybrid's CSV flow)."""
        path = filedialog.askopenfilename(
            title="Select voiceover audio (this file is used for the video)",
            filetypes=[
                ("Audio", "*.mp3 *.wav *.m4a *.webm *.aac *.flac"),
                ("All files", "*.*"),
            ],
            initialdir=str(_browse_start_dir()),
        )
        if not path:
            return
        src = Path(path)
        dest = src
        if self._workspace is not None:
            self._workspace.ensure_dirs()
            dest = self._workspace.audio_dir / src.name
            try:
                if dest.resolve() != src.resolve():
                    shutil.copy2(src, dest)
            except OSError:
                dest = src
        if not self._confirm_voiceover_switch(dest, source="imported"):
            return False
        self._set_active_voiceover(dest, source="imported")
        self.status_var.set(f"Voiceover set: {dest.name} (imported file)")
        self._append_log(f"[AUDIO] Video will use imported voiceover: {dest.name}\n")
        self._sync_primary_cta()
        if not stay:
            self._goto_workflow_view("music")
        return True

    def _current_voiceover_path(self) -> Path | None:
        """Return the bound voiceover path if the file exists."""
        raw = self.audio_var.get().strip()
        if not raw:
            return None
        path = Path(raw)
        return path if path.is_file() else None

    def _audio_duration_seconds(self, path: Path) -> float:
        path = Path(path)
        try:
            import wave

            if path.suffix.lower() == ".wav":
                with wave.open(str(path), "rb") as wf:
                    rate = float(wf.getframerate() or 0)
                    if rate > 0:
                        return wf.getnframes() / rate
        except Exception:
            pass
        ffprobe = shutil.which("ffprobe")
        if not ffprobe:
            return 0.0
        try:
            from providers import hidden_subprocess

            out = hidden_subprocess.check_output(
                [
                    ffprobe,
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    str(path),
                ],
                text=True,
                timeout=8,
            )
            return max(0.0, float((out or "").strip()))
        except Exception:
            return 0.0

    @staticmethod
    def _format_play_clock(seconds: float) -> str:
        seconds = max(0, int(seconds))
        mm, ss = divmod(seconds, 60)
        hh, mm = divmod(mm, 60)
        if hh:
            return f"{hh:d}:{mm:02d}:{ss:02d}"
        return f"{mm:d}:{ss:02d}"

    def _set_voice_play_progress(self, fraction: float, label: str = "") -> None:
        bar = getattr(self, "voice_play_progress", None)
        var = getattr(self, "voice_play_progress_var", None)
        if bar is not None:
            bar.set(max(0.0, min(1.0, float(fraction))))
        if var is not None:
            var.set(label or "")

    def _reset_voice_play_progress(self) -> None:
        self._voice_play_t0 = None
        self._voice_play_duration = 0.0
        self._voice_play_paused = False
        self._voice_play_paused_at = 0.0
        self._set_voice_play_progress(0.0, "0:00 / 0:00")

    def _refresh_voice_playback_buttons(self) -> None:
        play_btn = getattr(self, "_play_voice_btn", None)
        if play_btn is None:
            return
        has_audio = self._current_voiceover_path() is not None or self._voice_play_path is not None
        playing = (
            self._voice_play_proc is not None
            and self._voice_play_proc.poll() is None
        )
        paused = bool(getattr(self, "_voice_play_paused", False))
        play_btn.configure(
            state="normal" if has_audio else "disabled",
            text="⏸  Pause" if playing else "▶  Play",
        )
        stop_btn = getattr(self, "_stop_voice_btn", None)
        if stop_btn is not None:
            stop_btn.configure(state="normal" if (playing or paused or has_audio) else "disabled")
        self._sync_voice_progress_visibility(playing or paused)

    def _sync_voice_progress_visibility(self, visible: bool) -> None:
        bar = getattr(self, "voice_play_progress", None)
        label = getattr(self, "voice_play_progress_label", None)
        if bar is None:
            return
        if visible:
            bar.grid()
            if label is not None:
                label.grid()
        else:
            bar.grid_remove()
            if label is not None:
                label.grid_remove()

    def _stop_voice_playback(self) -> None:
        """Stop playback and reset the timestamp to 0:00."""
        proc = self._voice_play_proc
        self._voice_play_proc = None
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=1.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        self._reset_voice_play_progress()
        self._refresh_voice_playback_buttons()

    def _pause_voice_playback(self) -> None:
        proc = self._voice_play_proc
        elapsed = 0.0
        t0 = self._voice_play_t0
        if t0 is not None:
            elapsed = max(0.0, time.monotonic() - t0)
        self._voice_play_proc = None
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=1.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        self._voice_play_paused = True
        self._voice_play_paused_at = elapsed
        self._voice_play_t0 = None
        total = float(self._voice_play_duration or 0.0)
        if total > 0:
            frac = min(0.999, elapsed / total)
            self._set_voice_play_progress(
                frac,
                f"{self._format_play_clock(min(elapsed, total))} / {self._format_play_clock(total)}",
            )
        self._refresh_voice_playback_buttons()

    def _toggle_voice_playback(self) -> None:
        playing = (
            self._voice_play_proc is not None
            and self._voice_play_proc.poll() is None
        )
        if playing:
            self._pause_voice_playback()
            return

        active = self._current_voiceover_path()
        play_path = self._voice_play_path
        # Prefer the active video voiceover over a stale Play path (e.g. an older
        # 27‑minute import). Preview clips keep their own path until overwritten.
        if active is not None:
            if play_path is None or not play_path.is_file():
                play_path = active
                self._voice_play_paused_at = 0.0
            else:
                try:
                    same = play_path.resolve() == active.resolve()
                except OSError:
                    same = False
                if not same:
                    play_path = active
                    self._voice_play_paused_at = 0.0

        path = play_path or active
        if path is None:
            messagebox.showinfo(
                "Play Voice",
                "Import a voiceover audio file first, then you can play it here.",
            )
            self._refresh_voice_playback_buttons()
            return
        start_at = float(getattr(self, "_voice_play_paused_at", 0.0) or 0.0)
        if self._start_voice_playback(Path(path), start_at=start_at):
            self.status_var.set(f"Playing {Path(path).name}…")
            self._append_log(f"[AUDIO] Playing voiceover: {Path(path).name}\n")

    def _start_voice_playback(self, path: Path, *, start_at: float = 0.0) -> bool:
        path = Path(path)
        if not path.is_file():
            messagebox.showwarning("Play Voice", f"Audio not found:\n{path}")
            return False
        player = shutil.which("ffplay") or shutil.which("afplay")
        if not player:
            messagebox.showerror(
                "Play Voice",
                "No audio player found (afplay / ffplay).",
            )
            return False
        # Stop any active process without wiping the pause/seek state we want.
        proc = self._voice_play_proc
        self._voice_play_proc = None
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=1.0)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

        start_at = max(0.0, float(start_at or 0.0))
        player_name = Path(player).name
        if player_name.startswith("ffplay"):
            cmd = [
                player,
                "-nodisp",
                "-autoexit",
                "-loglevel",
                "quiet",
                "-ss",
                f"{start_at:.3f}",
                str(path),
            ]
        else:
            # afplay cannot seek; resume from pause restarts from the beginning.
            cmd = [player, str(path)]
            start_at = 0.0

        try:
            from providers import hidden_subprocess

            self._voice_play_proc = hidden_subprocess.popen(
                cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        except OSError as exc:
            messagebox.showerror("Play Voice", f"The voiceover could not be played:\n{exc}\n\n"
                                               "The voiceover file is fine; only the preview player failed to start.")
            self._voice_play_proc = None
            self._refresh_voice_playback_buttons()
            return False

        self._voice_play_path = path
        self._voice_play_paused = False
        self._voice_play_paused_at = 0.0
        self._voice_play_duration = self._audio_duration_seconds(path)
        self._voice_play_t0 = time.monotonic() - start_at
        total = self._voice_play_duration
        if total > 0:
            self._set_voice_play_progress(
                min(0.999, start_at / total) if total else 0.0,
                f"{self._format_play_clock(start_at)} / {self._format_play_clock(total)}",
            )
        else:
            self._set_voice_play_progress(0.02, "Playing…")
        self._refresh_voice_playback_buttons()
        self._watch_voice_playback()
        return True

    def _watch_voice_playback(self) -> None:
        proc = self._voice_play_proc
        if proc is None:
            return
        if proc.poll() is None:
            t0 = self._voice_play_t0
            total = float(self._voice_play_duration or 0.0)
            if t0 is not None:
                elapsed = max(0.0, time.monotonic() - t0)
                if total > 0:
                    frac = min(0.999, elapsed / total)
                    self._set_voice_play_progress(
                        frac,
                        f"{self._format_play_clock(min(elapsed, total))} / {self._format_play_clock(total)}",
                    )
                else:
                    cycle = elapsed % 1.8
                    pulse = 0.12 + (cycle / 1.8) * 0.5
                    self._set_voice_play_progress(pulse, f"Playing…  {self._format_play_clock(elapsed)}")
            self.after(250, self._watch_voice_playback)
            return
        self._voice_play_proc = None
        total = float(self._voice_play_duration or 0.0)
        if total > 0:
            self._set_voice_play_progress(1.0, f"{self._format_play_clock(total)} / {self._format_play_clock(total)}")
            self.after(800, self._reset_voice_play_progress)
        else:
            self._reset_voice_play_progress()
        self._refresh_voice_playback_buttons()

    def _browse_bg(self) -> None:
        path = filedialog.askopenfilename(
            title="Select background music (optional)",
            filetypes=[
                ("Audio", "*.mp3 *.wav *.m4a *.webm *.aac *.flac"),
                ("All files", "*.*"),
            ],
            initialdir=str(_browse_start_dir()),
        )
        if path:
            self.bg_var.set(path)

    def _browse_output(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Save video as",
            defaultextension=".mp4",
            filetypes=[("MP4 video", "*.mp4"), ("All files", "*.*")],
            initialdir=str(_browse_start_dir()),
            initialfile="final.mp4",
        )
        if path:
            self.output_var.set(path)

    # ---------- scenes preview / asset pipeline ----------

    def _scene_preview_disk_signature(self):
        """Cheap (2-stat) fingerprint of what _refresh_scene_preview's full
        reparse would read from disk, used to skip that reparse on a plain
        idle tab revisit. A directory's mtime changes when entries are added
        or removed inside it (true on both NTFS and APFS), which is how
        asset generation naturally invalidates this without special-casing."""
        csv_path = self.csv_var.get().strip()
        try:
            csv_mtime = Path(csv_path).stat().st_mtime if csv_path else None
        except OSError:
            return None
        images_raw = self.images_var.get().strip()
        try:
            images_mtime = Path(images_raw).stat().st_mtime if images_raw else None
        except OSError:
            return None
        return (csv_path, csv_mtime, images_raw, images_mtime)

    def _refresh_scene_preview(self) -> None:
        """Parse the chosen CSV (if any) and repaint the Scenes table with each
        row's routed source. Cheap — no network, no provider calls — just
        SceneAssetRouter.classify() against the CSV columns.

        Overscaled mode owns self._scene_rows itself (populated from the
        Overscaled CSV in _browse_overscaled_csv) — this function reads the
        NORMAL self.csv_var, so without this guard, VisualPlanView.on_show()
        (called on every navigation to Visual Plan, including the one
        _browse_overscaled_csv triggers) would immediately re-derive an
        empty row list from the empty normal csv_var and wipe out the
        Overscaled plan the user just navigated here to review. Normal mode
        is completely unaffected — this only ever short-circuits when
        Overscaled is the active generation mode.

        Idle re-navigation short-circuit: every visit to Visual Plan re-reads
        the CSV from disk and re-scans/re-hydrates the images directory (incl.
        JSON manifest parsing) even when nothing changed — on Windows this
        measured as a multi-second synchronous freeze on tab switch (repeated
        directory scans are slower there, e.g. under AV real-time scanning).
        Never disk not fully avoided during active generation (self._running),
        so in-flight progress still refreshes exactly as before; this only
        skips redundant re-parses on a plain, idle tab revisit."""
        if self.generation_mode == "overscaled":
            return
        if self.generation_mode == "pakmap":
            return  # pakMap owns self._scene_rows too (its pictures); see _populate_pakmap_visual_plan
        if self.generation_mode == "hybrid":
            return  # so does Hybrid Map (its footage); see _populate_hybrid_visual_plan
        if self.generation_mode == "starmap":
            return  # and StarMap (its pictures and clips); see _populate_starmap_visual_plan
        if self.generation_mode == "weather":
            return  # and Weather (its footage); see weather.app_section.populate_visual_plan
        if self.generation_mode == "whatif":
            return  # and What If (its pictures); see whatif.app_section.populate_visual_plan
        import visual_bridge

        if visual_bridge.owns(self):
            return  # and Health Cinema / Rep Theory / Product Trailer (their assets); see visual_bridge.fill
        if not self._running and self._scene_rows:
            sig = self._scene_preview_disk_signature()
            if sig is not None and sig == self._scene_preview_cache_sig:
                self._render_scene_rows()
                self._refresh_assets_cta()
                return
            self._scene_preview_cache_sig = sig
        csv_path = self.csv_var.get().strip()
        rows: list[dict] = []
        if csv_path and Path(csv_path).is_file():
            try:
                with open(csv_path, newline="", encoding="utf-8-sig") as f:
                    reader = csv.DictReader(f)
                    rows = list(reader)
                if not rows or "scene_number" not in reader.fieldnames:
                    rows = []
            except (OSError, csv.Error):
                rows = []
        self._scene_rows = [SceneRow.from_csv_row(r) for r in rows]
        self._hydrated_skipped.clear()
        self._qa.selected_failed.clear()
        self._render_scene_rows()
        self._hydrate_assets_from_manifest()
        self._refresh_assets_cta()

    def _hydrate_assets_from_manifest(self) -> None:
        """Restore Success/Needs-action from Images/.asset_manifest.json after a CSV load."""
        csv_path = self.csv_var.get().strip()
        images_raw = self.images_var.get().strip()
        if csv_path:
            self._sync_images_dir()
            images_raw = self.images_var.get().strip()
        if not images_raw:
            return
        images_dir = Path(images_raw)
        manifest_path = images_dir / ".asset_manifest.json"
        if not manifest_path.is_file():
            return
        from asset_manager import AssetManifest

        manifest = AssetManifest(images_dir)
        qa_data = load_qa_file(images_dir)
        for key, count in (qa_data.get("attempts") or {}).items():
            try:
                self._qa.attempts[_scene_key(key)] = int(count)
            except (TypeError, ValueError):
                pass
        for key in qa_data.get("skipped") or []:
            self._hydrated_skipped.add(_scene_key(key))
        restored: dict[str, AssetResult] = {}
        stale: list = []
        media_index = vg.build_scene_media_index(images_dir) if images_dir.is_dir() else {}
        for scene in self._scene_rows:
            key = _scene_key(scene.scene_number)
            rec = manifest.get(scene.scene_number) or {}
            if rec and not _manifest_record_matches_row(rec, scene):
                # Produced for a prompt/query this row no longer asks for (the
                # CSV was re-imported or edited) — not this row's asset.
                # Previously it showed READY and Generate reused it, putting
                # the OLD visual into the new video.
                stale.append(scene.scene_number)
                continue
            path = Path(rec["local_path"]) if rec.get("local_path") else None
            if path is not None and self._workspace is not None:
                if not asset_belongs_to_project(path, self._workspace):
                    continue
            if rec.get("status") == "complete" and path is not None and path.is_file():
                media = MediaType.VIDEO if vg.is_video_file(path) else MediaType.IMAGE
                try:
                    source = AssetSource(str(rec.get("source") or "local"))
                except ValueError:
                    source = SceneAssetRouter.classify(scene) or AssetSource.LOCAL
                restored[key] = AssetResult(
                    scene_number=scene.scene_number,
                    path=path,
                    media_type=media,
                    source=source,
                    status=SceneStatus.READY,
                    metadata=rec,
                )
            elif rec.get("status") == "failed":
                err = str(rec.get("error") or "Previous attempt failed")
                if "placeholder only" in err.lower() or err.lower().startswith("skipped"):
                    restored[key] = AssetResult(
                        scene_number=scene.scene_number,
                        path=path if path is not None and path.is_file() else None,
                        media_type=MediaType.IMAGE,
                        source=SceneAssetRouter.classify(scene) or AssetSource.LOCAL,
                        status=SceneStatus.SKIPPED,
                        error=err,
                    )
                    self._hydrated_skipped.add(key)
                else:
                    restored[key] = AssetResult(
                        scene_number=scene.scene_number,
                        path=None,
                        media_type=None,
                        source=SceneAssetRouter.classify(scene) or AssetSource.LOCAL,
                        status=SceneStatus.NEEDS_ACTION,
                        error=err,
                    )
            elif SceneAssetRouter.classify(scene) is None:
                existing = vg.find_image_for_scene(
                    images_dir, scene.scene_number, ext_cache=media_index
                )
                if existing is not None:
                    media = MediaType.VIDEO if vg.is_video_file(existing) else MediaType.IMAGE
                    restored[key] = AssetResult(
                        scene_number=scene.scene_number,
                        path=existing,
                        media_type=media,
                        source=AssetSource.LOCAL,
                        status=SceneStatus.READY,
                    )
        for scene in self._scene_rows:
            key = _scene_key(scene.scene_number)
            if key in restored:
                self._asset_results[key] = restored[key]
            elif key not in self._busy_scenes:
                self._asset_results.pop(key, None)
        if stale:
            shown = ", ".join(str(n) for n in stale[:12]) + (" …" if len(stale) > 12 else "")
            self._append_log(
                f"[ASSET] {len(stale)} scene(s) changed since their media was made (scene {shown}) — "
                "they will be generated again.\n"
            )
        self._sync_scene_statuses_from_results()
        self._refresh_qa_ui()

    def _skipped_set(self) -> set[str]:
        skipped = set(self._hydrated_skipped)
        if self._asset_manager is not None:
            skipped |= set(self._asset_manager.recovery.skipped)
        for key, result in self._asset_results.items():
            if getattr(result, "status", None) == SceneStatus.SKIPPED:
                skipped.add(key)
        return skipped

    def _qa_snapshot(self):
        return self._qa.snapshot(self._scene_rows, self._asset_results, self._skipped_set())

    def _row_status_from_result(self, scene: SceneRow) -> str:
        return self._qa.row_status(scene, self._asset_results, self._skipped_set())

    def _sync_scene_statuses_from_results(self, only_keys: set | None = None) -> None:
        for scene in self._scene_rows:
            key = _scene_key(scene.scene_number)
            if only_keys is not None and key not in only_keys:
                continue
            if key in self._busy_scenes:
                continue
            self._set_scene_status(scene.scene_number, self._row_status_from_result(scene))

    def _scenes_needing_retry(self) -> list[SceneRow]:
        snap = self._qa_snapshot()
        by_key = {_scene_key(s.scene_number): s for s in self._scene_rows}
        return [by_key[k] for k in snap.unresolved_keys if k in by_key]

    def _retry_all_attention_scenes(self) -> None:
        self._bulk_recovery("retry", selected_only=False)

    def _pump_retry_queue(self) -> None:
        # Prefer one batched Flow GENERATE for pending Flow retries (avoids N
        # parallel jobs all hitting a busy engine).
        self._try_start_flow_retry_batch()
        max_inflight = 4
        while self._recovery_queue and len(self._busy_scenes) < max_inflight:
            action, scene = self._recovery_queue[0]
            key = _scene_key(scene.scene_number)
            if key in self._busy_scenes:
                self._recovery_queue.pop(0)
                continue
            result = self._asset_results.get(key)
            if result is not None and getattr(result, "ok", False) and action != "skip":
                self._recovery_queue.pop(0)
                self._recovery_done += 1
                continue
            # Flow retries belong in the batch starter — wait if a batch is active.
            if action == "retry" and self._scene_is_flow(scene):
                if getattr(self, "_flow_retry_batch_busy", False):
                    break
                if self._try_start_flow_retry_batch():
                    continue
                # Fallback: single-scene Flow retry if batching could not start.
            self._recovery_queue.pop(0)
            self._scene_action(action, scene)
        if self._recovery_total:
            in_flight = len(self._busy_scenes)
            done = max(0, self._recovery_total - len(self._recovery_queue) - in_flight)
            if self._recovery_queue or in_flight:
                self._set_qa_bulk_progress(
                    f"RECOVERING FAILED SCENES  {done} / {self._recovery_total}"
                )
        if self._recovery_queue or (self._retry_pumping and self._busy_scenes and self._recovery_total):
            self.after(400, self._pump_retry_queue)
            return
        if self._recovery_total:
            snap = self._qa_snapshot()
            recovered = self._recovery_total - snap.needs_action
            if snap.needs_action:
                self._set_qa_bulk_progress(
                    f"{max(0, recovered)} / {self._recovery_total} recovered · "
                    f"{snap.needs_action} scene(s) still need attention"
                )
            else:
                self._set_qa_bulk_progress(f"{self._recovery_total} / {self._recovery_total} recovered")
            self._recovery_total = 0
        self._retry_pumping = False
        self._refresh_qa_ui()

    def _set_qa_bulk_progress(self, text: str = "") -> None:
        self.qa_bulk_progress_var.set(text or "")
        lbl = getattr(self, "_qa_bulk_progress_label", None)
        if lbl is None:
            return
        if text:
            lbl.grid()
        else:
            lbl.grid_remove()

    def _scene_is_flow(self, scene: SceneRow) -> bool:
        from providers.router import SceneAssetRouter

        # Route by the scene's current source: a saved Change Source choice wins over the CSV row (bulk Retry of a
        # stock row changed to Flow belongs in the Flow retry batch).
        if self._asset_manager is not None:
            try:
                scene = self._asset_manager.with_source_override(scene)
            except Exception:
                pass
        source = SceneAssetRouter.classify(scene)
        return source in (AssetSource.FLOW_IMAGE, AssetSource.FLOW_VIDEO)

    def _start_flow_batch(
        self,
        scenes: list,
        *,
        provider_name: str | None = None,
    ) -> bool:
        """Run one Flow GENERATE for many scenes (retry or bulk change source)."""
        if getattr(self, "_flow_retry_batch_busy", False):
            return False
        if not self._require_workspace("retry or change a scene"):
            return False
        ready: list = []
        for scene in scenes:
            key = _scene_key(scene.scene_number)
            if key in self._busy_scenes:
                continue
            ready.append(scene)
        if not ready:
            return False

        if provider_name:
            updated = [self._apply_scene_source_choice(s, provider_name) for s in ready]
            log_line = (
                f"[QA] Flow batch change source -> {provider_name} — "
                f"{len(updated)} scene(s) in one GENERATE\n"
            )
            job_kind = "generating"
        else:
            updated = ready
            log_line = f"[QA] Flow batch retry — {len(updated)} scene(s) in one GENERATE\n"
            job_kind = "retrying"

        if not self.images_var.get().strip():
            self._sync_images_dir()
        images_dir = self._scene_action_images_dir()
        tokens: dict[str, int] = {}
        for scene in updated:
            key = _scene_key(scene.scene_number)
            tokens[key] = self._qa.begin_job(key, job_kind)
            self._busy_scenes.add(key)
            # QUEUED, not job_kind — this scene hasn't necessarily gotten a
            # Flow worker yet (see _on_scene_generating below). Arming the
            # 12-minute watchdog here, before the scene is actually in
            # flight, is what let a big batch time out scenes that were
            # simply still waiting their turn.
            self._set_scene_status(scene.scene_number, "waiting")
        self._flow_retry_batch_busy = True
        self._paint_qa_chrome()
        self._append_log(log_line)

        def _on_scene_generating(scene: SceneRow) -> None:
            self._ui_queue.put(("scene_busy", (scene.scene_number, job_kind)))

        # Each scene is shown the moment it finishes, not when the WHOLE batch
        # returns. Otherwise every row sits on PROCESSING until the slowest
        # scene (e.g. one stuck behind a 2-minute detection timeout) is done,
        # even though its file was saved long before.
        delivered: dict = {}

        def _publish(scene: SceneRow, result) -> None:
            key = _scene_key(scene.scene_number)
            try:
                self._mirror_result_into_workspace(result, sync_state=False)
            except Exception:
                pass
            delivered[key] = result
            self._ui_queue.put(("scene_result", (scene.scene_number, tokens.get(key, 0), result)))

        def worker() -> None:
            old_out, old_err = sys.stdout, sys.stderr
            writer = _QueueWriter(self._ui_queue)
            _redirect_output(writer)
            results: dict = {}
            try:
                mgr = self._ensure_asset_manager(images_dir)
                if provider_name:
                    results = mgr.change_source_flow_batch(
                        updated, provider_name,
                        on_scene_generating=_on_scene_generating, on_scene_complete=_publish,
                    )
                else:
                    results = mgr.retry_flow_batch(
                        updated, on_scene_generating=_on_scene_generating, on_scene_complete=_publish,
                    )
            except Exception as exc:
                for scene in updated:
                    results[_scene_key(scene.scene_number)] = AssetResult(
                        scene.scene_number, None, None,
                        AssetSource.FLOW_IMAGE, SceneStatus.NEEDS_ACTION, error=str(exc),
                    )
            finally:
                writer.flush()
                _restore_output(writer)
                self._ui_queue.put(("flow_retry_batch_done", None))
                for scene in updated:
                    key = _scene_key(scene.scene_number)
                    result = results.get(scene.scene_number) or results.get(key)
                    if result is None:
                        result = AssetResult(
                            scene.scene_number, None, None,
                            AssetSource.FLOW_IMAGE, SceneStatus.NEEDS_ACTION,
                            error="Flow batch returned no result for this scene.",
                        )
                    if delivered.get(key) is result:
                        continue  # already shown when it finished
                    try:
                        self._mirror_result_into_workspace(result, sync_state=False)
                    except Exception:
                        pass
                    self._ui_queue.put(("scene_result", (scene.scene_number, tokens.get(key, 0), result)))
                try:
                    if self._workspace is not None:
                        self._workspace.sync_state_copies()
                except Exception:
                    pass

        threading.Thread(target=worker, daemon=True).start()
        return True

    def _try_start_flow_retry_batch(self) -> bool:
        """Drain queued Flow retries into one engine GENERATE. Returns True if started."""
        if getattr(self, "_flow_retry_batch_busy", False):
            return False
        if not self._require_workspace("retry or change a scene"):
            return False
        flow_items: list[tuple[str, SceneRow]] = []
        rest: list[tuple[str, SceneRow]] = []
        for action, scene in self._recovery_queue:
            if action == "retry" and self._scene_is_flow(scene):
                key = _scene_key(scene.scene_number)
                if key in self._busy_scenes:
                    continue
                result = self._asset_results.get(key)
                if result is not None and getattr(result, "ok", False):
                    continue
                flow_items.append((action, scene))
            else:
                rest.append((action, scene))
        if len(flow_items) < 1:
            return False
        self._recovery_queue = rest
        scenes = [s for _, s in flow_items]
        return self._start_flow_batch(scenes, provider_name=None)

    # Batches keep the event loop responsive for large visual plans without
    # changing row widgets / QA behavior once construction finishes.
    _SCENE_ROW_SYNC_LIMIT = _scene_list.SCENE_ROW_SYNC_LIMIT
    _SCENE_ROW_BATCH = _scene_list.SCENE_ROW_BATCH

    def _remember_scene_scroll(self) -> None:
        canvas = getattr(getattr(self, "_scenes_list", None), "_parent_canvas", None)
        if canvas is None:
            return
        try:
            self._scene_scroll_frac = float(canvas.yview()[0])
        except Exception:
            pass

    def _restore_scene_scroll(self) -> None:
        canvas = getattr(getattr(self, "_scenes_list", None), "_parent_canvas", None)
        if canvas is None:
            return
        try:
            canvas.yview_moveto(float(getattr(self, "_scene_scroll_frac", 0.0) or 0.0))
        except Exception:
            pass
        self._schedule_scene_window_refresh()

    def _bind_scene_list_scroll(self) -> None:
        if getattr(self, "_scene_window_bound", False):
            return
        canvas = getattr(getattr(self, "_scenes_list", None), "_parent_canvas", None)
        if canvas is None:
            return
        self._scene_window_bound = True

        def _on_scroll(*_args):
            self._schedule_scene_window_refresh()

        try:
            canvas.bind("<Configure>", lambda _e: self._schedule_scene_window_refresh(), add="+")
            # Mousewheel / trackpad often route through the canvas yview command.
            prev = canvas.cget("yscrollcommand")
            def _yscroll(*args):
                if callable(prev):
                    prev(*args)
                elif prev:
                    try:
                        self.tk.call(prev, *args)
                    except Exception:
                        pass
                self._schedule_scene_window_refresh()
            canvas.configure(yscrollcommand=_yscroll)
        except Exception:
            pass

    def _schedule_scene_window_refresh(self) -> None:
        if getattr(self, "_scene_window_pending", False):
            return
        if not _scene_list.should_window(len(getattr(self, "_scene_rows", None) or [])):
            return
        self._scene_window_pending = True

        def _run():
            self._scene_window_pending = False
            try:
                self._refresh_scene_window()
            except Exception:
                pass

        self.after(40, _run)

    def _scene_viewport_metrics(self) -> tuple[float, float]:
        canvas = getattr(getattr(self, "_scenes_list", None), "_parent_canvas", None)
        if canvas is None:
            return 0.0, 400.0
        try:
            top = float(canvas.canvasy(0))
            h = float(max(canvas.winfo_height(), 1))
            return top, h
        except Exception:
            return 0.0, 400.0

    def _fit_scene_scroll(self) -> None:
        """Once the table is drawn: the scroll area is the rows' real size and the view is inside it. After the plan shrank while
        scrolled down (What If's Generate re-lists it: 108 -> 0 -> 108) the scroll area kept the old, taller size and the view
        sat below the last row: an empty table for the rest of the run (live 2026-10-21, #027)."""
        lst = getattr(self, "_scenes_list", None)
        canvas = getattr(lst, "_parent_canvas", None)
        if canvas is None:
            return

        def _fit():
            try:
                lst.update_idletasks()
                box = canvas.bbox("all")
                if not box:
                    return
                canvas.configure(scrollregion=box)
                content_h = max(int(box[3] - box[1]), 1)
                view_h = max(int(canvas.winfo_height()), 1)
                top = float(canvas.canvasy(0))
                if top > max(0, content_h - view_h):
                    canvas.yview_moveto(max(0.0, (content_h - view_h) / content_h))
            except Exception:
                pass

        self.after_idle(_fit)

    def _render_scene_rows(self) -> None:
        # The fast path below may only skip rebuilding when the rows are the
        # SAME objects with the SAME displayed content. Keyed on scene_number
        # alone, any reload/recompile/source change that kept the same
        # scene numbers left every row's badge/visual label AND its
        # widgets["scene"]/callback-captured SceneRow pointing at the
        # previous plan's objects.
        signature = tuple(
            (_scene_key(s.scene_number), id(s), s.asset_type, s.prompt, s.stock, s.script_segment)
            for s in self._scene_rows
        )
        total = len(self._scene_rows)
        use_window = _scene_list.should_window(total)
        if (
            signature
            and signature == self._scene_row_signature
            and self._scene_row_widgets
            and (use_window or len(self._scene_row_widgets) == total)
        ):
            if use_window:
                self._schedule_scene_window_refresh()
            self._refresh_qa_ui(immediate=True)
            return

        if self._update_changed_scene_rows(signature, use_window):
            return

        self._scene_render_gen += 1
        gen = self._scene_render_gen

        for child in self._scenes_list.winfo_children():
            child.destroy()
        self._scene_row_widgets = {}
        self._scene_row_signature = ()
        self._scene_window_first = 0
        self._scene_window_last = 0
        self._scene_spacer_top = None
        self._scene_spacer_bottom = None
        self._scene_header = None

        empty = getattr(self, "_scenes_empty_label", None)
        if empty is not None:
            if not self._scene_rows:
                empty.grid()
            else:
                empty.grid_remove()

        if not self._scene_rows:
            self.scenes_summary_var.set("")
            self._refresh_qa_ui(immediate=True)
            self._fit_scene_scroll()
            return

        self._build_scene_list_header()
        self._bind_scene_list_scroll()

        if not use_window:
            if total <= self._SCENE_ROW_SYNC_LIMIT:
                for i, scene in enumerate(self._scene_rows):
                    self._decorate_scene_row(i, scene)
                self._scene_row_signature = signature
                self._refresh_qa_ui(immediate=True)
                self._fit_scene_scroll()
                return

            def _batch(start: int) -> None:
                if gen != self._scene_render_gen:
                    return
                end = min(start + self._SCENE_ROW_BATCH, total)
                for i in range(start, end):
                    self._decorate_scene_row(i, self._scene_rows[i])
                if end < total:
                    self.after(1, lambda: _batch(end))
                else:
                    self._scene_row_signature = signature
                    self._refresh_qa_ui(immediate=True)
                    self._fit_scene_scroll()

            self.after_idle(lambda: _batch(0))
            return

        # Windowed path: spacers + visible slice only (no per-scroll disk I/O).
        self._scene_spacer_top = ctk.CTkFrame(self._scenes_list, fg_color="transparent", height=1)
        self._scene_spacer_top.grid(row=1, column=0, sticky="ew")
        self._scene_spacer_bottom = ctk.CTkFrame(self._scenes_list, fg_color="transparent", height=1)
        self._scene_spacer_bottom.grid(row=2, column=0, sticky="ew")
        self._scene_row_signature = signature
        self._refresh_scene_window(force=True)
        self._refresh_qa_ui(immediate=True)
        self._fit_scene_scroll()

    def _update_changed_scene_rows(self, signature: tuple, use_window: bool) -> bool:
        """Incremental redraw when the SAME scene numbers are shown in the
        same order and only some rows' displayed content changed (a Change
        Source / Alternative reload). Rebuilds just those rows; every other
        row keeps its widgets and is re-pointed at the reloaded SceneRow
        object (so no widget ever references the previous plan's objects).
        A full rebuild of every row after a one-row change measured ~0.7 s of
        silent Tk work on a 26-scene plan — it felt stuck. Returns False
        (caller does a full rebuild) whenever the row set itself changed."""
        previous = self._scene_row_signature
        if not previous or len(previous) != len(signature) or not self._scene_row_widgets:
            return False
        if [p[0] for p in previous] != [n[0] for n in signature]:
            return False
        if not use_window and len(self._scene_row_widgets) != len(signature):
            return False  # a batched first build is still in progress
        content = lambda sig: sig[:1] + sig[2:]  # everything but object identity
        changed = [i for i, (a, b) in enumerate(zip(previous, signature)) if content(a) != content(b)]
        if len(changed) > max(8, len(signature) // 4):
            return False  # a broad change: the full rebuild path is no slower
        changed_set = set(changed)
        for i, scene in enumerate(self._scene_rows):
            key = signature[i][0]
            widgets = self._scene_row_widgets.get(key)
            if widgets is None:
                continue  # windowed and off-screen: built from current rows on scroll
            if i not in changed_set:
                widgets["scene"] = scene
                continue
            row = widgets.get("row")
            grid_row = None
            try:
                grid_row = int(row.grid_info().get("row")) if row is not None else None
            except Exception:
                grid_row = None
            try:
                if row is not None:
                    row.destroy()
            except Exception:
                pass
            self._scene_row_widgets.pop(key, None)
            self._decorate_scene_row(i, scene, grid_row=grid_row)
        self._scene_row_signature = signature
        self._refresh_qa_ui(immediate=True)
        return True

    def _build_scene_list_header(self) -> None:
        header = ctk.CTkFrame(self._scenes_list, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=0, pady=(0, 4))
        header.grid_columnconfigure(3, weight=1)
        self._scene_header = header
        self._scene_header_check_var = ctk.BooleanVar(value=False)
        self._scene_header_check = ctk.CTkCheckBox(
            header, text="", width=18, checkbox_width=14, checkbox_height=14,
            variable=self._scene_header_check_var,
            command=self._on_header_select_all,
        )
        self._scene_header_check.grid(row=0, column=0, sticky="w", padx=(6, 0), pady=2)
        cols = (
            ("#", 46),
            ("Time", 72),
            ("Narration", 110),
            ("Visual", 100),
            ("Src", 72),
            ("Cam", 52),
            ("Tr", 40),
            ("Amb", 48),
            ("Status", 118),
            ("", 44),
        )
        for i, (title, width) in enumerate(cols):
            ctk.CTkLabel(
                header, text=title, width=width, anchor="w",
                font=ctk.CTkFont(size=10, weight="bold"), text_color=_MUTED,
            ).grid(row=0, column=i + 1, sticky="w", padx=2)

    def _refresh_scene_window(self, force: bool = False) -> None:
        total = len(self._scene_rows)
        if not _scene_list.should_window(total):
            return
        top, vh = self._scene_viewport_metrics()
        first, last = _scene_list.window_bounds(
            total=total, scroll_top_px=top, viewport_h=vh,
        )
        if (
            not force
            and first == getattr(self, "_scene_window_first", -1)
            and last == getattr(self, "_scene_window_last", -1)
            and self._scene_row_widgets
        ):
            return
        # Destroy rows outside the new window
        keep = {_scene_key(self._scene_rows[i].scene_number) for i in range(first, last)}
        for key, widgets in list(self._scene_row_widgets.items()):
            if key not in keep:
                row = widgets.get("row")
                if row is not None:
                    try:
                        row.destroy()
                    except Exception:
                        pass
                self._scene_row_widgets.pop(key, None)
        rh = _scene_list.SCENE_ROW_HEIGHT
        top_sp = getattr(self, "_scene_spacer_top", None)
        bot_sp = getattr(self, "_scene_spacer_bottom", None)
        if top_sp is not None:
            top_sp.configure(height=max(1, first * rh))
            top_sp.grid(row=1, column=0, sticky="ew")
        # Materialize missing rows in window (grid after spacer)
        for i in range(first, last):
            scene = self._scene_rows[i]
            key = _scene_key(scene.scene_number)
            if key in self._scene_row_widgets:
                widgets = self._scene_row_widgets[key]
                row = widgets.get("row")
                if row is not None:
                    row.grid(row=i - first + 2, column=0, sticky="ew", pady=0)
                continue
            self._decorate_scene_row(i, scene, grid_row=i - first + 2)
        if bot_sp is not None:
            bot_sp.configure(height=max(1, (total - last) * rh))
            bot_sp.grid(row=last - first + 2, column=0, sticky="ew")
        self._scene_window_first = first
        self._scene_window_last = last

    def _decorate_scene_row(self, i: int, scene: SceneRow, grid_row: int | None = None) -> None:
        """Build one denser scene-table row (shared by sync / batch / window paths)."""
        from ui.scene_list import truncate as _trunc

        badge_text, badge_fg, badge_bg = self._scene_row_badge(scene)
        default_fg = _ROW_ALT if i % 2 else "transparent"
        row = ctk.CTkFrame(
            self._scenes_list, fg_color=default_fg, corner_radius=4, height=28,
        )
        row.grid(row=(grid_row if grid_row is not None else i + 1), column=0, sticky="ew", pady=0)
        row.grid_columnconfigure(3, weight=1)
        row.bind("<Button-3>", lambda e, s=scene: self._show_scene_context_menu(e, s))
        row.bind("<Button-2>", lambda e, s=scene: self._show_scene_context_menu(e, s))  # macOS trackpad right-click

        key = _scene_key(scene.scene_number)
        check_var = ctk.BooleanVar(value=key in self._qa.selected_failed)
        check = ctk.CTkCheckBox(
            row, text="", width=18, checkbox_width=14, checkbox_height=14,
            variable=check_var,
            command=lambda k=key, v=check_var: self._on_scene_check(k, v),
        )
        check.grid(row=0, column=0, sticky="w", padx=(6, 0), pady=1)

        num_cell = ctk.CTkFrame(row, fg_color="transparent", width=46)
        num_cell.grid(row=0, column=1, sticky="w", padx=2)
        thumb_label = ctk.CTkLabel(num_cell, text="", width=_SCENE_THUMB_SIZE)
        thumb_label.pack(side="left", padx=(0, 3))
        ctk.CTkLabel(
            num_cell, text=f"{scene.scene_number}",
            font=ctk.CTkFont(size=11, weight="bold"), text_color=_TEXT, anchor="w",
        ).pack(side="left")

        def _load_thumb(lbl=thumb_label, sn=scene.scene_number, gen=self._scene_render_gen):
            # Skipped if the row's whole render pass was superseded (project
            # switch, list rebuild) — never paints a thumbnail onto a stale
            # or already-destroyed row.
            if gen != self._scene_render_gen:
                return
            result = self._asset_results.get(_scene_key(sn))
            if result is None or not getattr(result, "ok", False):
                return
            if result.media_type != MediaType.IMAGE:
                return
            img = _scene_thumbnail_image(result.path)
            if img is not None:
                try:
                    lbl.configure(image=img)
                except Exception:
                    pass

        self.after_idle(_load_thumb)

        time_label = ctk.CTkLabel(
            row, text=self._scene_time_label(scene.scene_number), width=72, anchor="w",
            font=ctk.CTkFont(size=9), text_color=_MUTED,
        )
        time_label.grid(row=0, column=2, sticky="w", padx=2)

        narr_label = ctk.CTkLabel(
            row, text=_trunc(scene.script_segment, 36), width=110, anchor="w",
            font=ctk.CTkFont(size=10), text_color=_TEXT,
        )
        narr_label.grid(row=0, column=3, sticky="ew", padx=2)

        visual = scene.prompt or scene.stock or scene.visual_description or ""
        vis_label = ctk.CTkLabel(
            row, text=_trunc(visual, 32), width=100, anchor="w",
            font=ctk.CTkFont(size=10), text_color=_MUTED,
        )
        vis_label.grid(row=0, column=4, sticky="w", padx=2)

        badge = ctk.CTkLabel(
            row, text=badge_text, font=ctk.CTkFont(size=9),
            text_color=badge_fg, fg_color=badge_bg, corner_radius=4, width=72, anchor="w",
        )
        badge.grid(row=0, column=5, sticky="w", padx=2)

        ed = self._editorial_scene_lookup(scene.scene_number)
        cam = (ed.get("camera_style") or "—")[:10]
        tr = (ed.get("transition_in") or "cut")[:6]
        amb = (ed.get("ambience_profile") or "—")[:8]
        sfx_mark = "·" if (ed.get("sfx_events") or ed.get("sfx")) else ""
        cam_label = ctk.CTkLabel(
            row, text=cam, width=52, anchor="w", font=ctk.CTkFont(size=9), text_color=_MUTED,
        )
        cam_label.grid(row=0, column=6, sticky="w", padx=2)
        tr_label = ctk.CTkLabel(
            row, text=tr, width=40, anchor="w", font=ctk.CTkFont(size=9), text_color=_MUTED,
        )
        tr_label.grid(row=0, column=7, sticky="w", padx=2)
        amb_label = ctk.CTkLabel(
            row, text=f"{amb}{sfx_mark}", width=48, anchor="w",
            font=ctk.CTkFont(size=9), text_color=_MUTED,
        )
        amb_label.grid(row=0, column=8, sticky="w", padx=2)

        status_label = ctk.CTkLabel(
            row, text="◌ QUEUED", font=ctk.CTkFont(size=10, weight="bold"),
            text_color=_QUEUED, width=118, anchor="w",   # room for "✓ READY · 1080p"
        )
        status_label.grid(row=0, column=9, sticky="w", padx=2)

        open_btn = ctk.CTkButton(
            row, text="Open", width=44, height=20,
            fg_color="transparent", border_width=1, border_color=_BORDER,
            text_color=_SUCCESS, font=ctk.CTkFont(size=9),
            command=lambda n=scene.scene_number: self._open_scene_asset(n),
        )
        open_btn.grid(row=0, column=10, sticky="e", padx=(0, 2))
        open_btn.grid_remove()

        source_btn = ctk.CTkButton(
            row, text="Src", width=40, height=20,
            fg_color="transparent", border_width=1, border_color=_BORDER,
            text_color=_ACCENT_TEXT, font=ctk.CTkFont(size=9),
            command=lambda s=scene: self._change_source_dialog(s),
        )
        source_btn.grid(row=0, column=11, sticky="e", padx=(0, 4))

        preview_label = ctk.CTkLabel(row, text="", font=ctk.CTkFont(size=1))
        elapsed_label = ctk.CTkLabel(row, text="", font=ctk.CTkFont(size=10), text_color=_MUTED, width=1)
        error_label = ctk.CTkLabel(row, text="", font=ctk.CTkFont(size=1), text_color=_WARNING)
        self._scene_row_widgets[key] = {
            "status_label": status_label,
            "time_label": time_label,
            "elapsed_label": elapsed_label,
            "error_label": error_label,
            "badge": badge,
            "buttons": {"source": source_btn, "open": open_btn},
            "scene": scene,
            "row": row,
            "default_fg": default_fg,
            "check_var": check_var,
            "check": check,
            "index": i,
        }
        row.bind("<Button-1>", lambda _e, k=key: self._focus_scene(k, scroll=False))
        preview_label.bind("<Button-1>", lambda _e, k=key: self._focus_scene(k, scroll=False))
        for widget in (status_label, time_label, badge, narr_label, vis_label, cam_label, tr_label, amb_label):
            widget.bind("<Button-1>", lambda _e, k=key: self._focus_scene(k, scroll=False))

        if key in self._busy_scenes:
            busy = self._qa.busy.get(key) or "generating"
            self._set_scene_status(scene.scene_number, busy)
        elif key in self._asset_results or key in self._hydrated_skipped:
            self._set_scene_status(scene.scene_number, self._row_status_from_result(scene))
        else:
            self._sync_row_action_buttons(key)

    def _sync_row_action_buttons(self, key: str) -> None:
        widgets = self._scene_row_widgets.get(key)
        if not widgets:
            return
        busy = key in self._busy_scenes or key in self._qa.busy
        buttons = widgets.get("buttons") or {}
        cancel = buttons.get("cancel")
        if cancel is not None:
            cancel.configure(state="normal" if busy else "disabled")
        open_btn = buttons.get("open")
        if open_btn is not None:
            scene = widgets.get("scene")
            path_ok = False
            if scene is not None and not busy:
                status = self._row_status_from_result(scene)
                path_ok = status in ("ready", "success") and self._scene_asset_path(scene.scene_number) is not None
            if path_ok:
                open_btn.grid()
                open_btn.configure(state="normal")
            else:
                open_btn.grid_remove()
        for name, btn in buttons.items():
            if name in ("cancel", "open"):
                continue
            # Source stays available anytime — busy scenes cancel-then-switch.
            if name == "source":
                btn.configure(state="normal")
                continue
            btn.configure(state="disabled" if busy else "normal")

    def _scene_row_badge(self, scene) -> tuple[str, str, str]:
        """Src badge: where the scene's picture really came from once it is fetched (the same source the
        "Select by source" menu and the summary line count), else what the CSV row asks for. A War-library
        clip says so: "Lib · Flow" (made by Flow earlier) or "Lib · YouTube" (real footage)."""
        result = self._asset_results.get(_scene_key(scene.scene_number))
        source = getattr(result, "source", None) if result is not None else None
        if source is None or getattr(result, "status", None) != SceneStatus.READY:
            return scene_source_badge(scene)
        label, fg, bg = SOURCE_BADGE.get(source, scene_source_badge(scene))
        meta = getattr(result, "metadata", None) or {}
        if isinstance(meta, dict) and meta.get("library_file"):
            label = "Lib · " + ("Flow" if source == AssetSource.FLOW_VIDEO else label)
        return (label, fg, bg)

    def _set_scene_status(self, scene_number, status: str) -> None:
        widgets = self._scene_row_widgets.get(_scene_key(scene_number))
        if not widgets:
            return
        label, color = _status_display(status)
        widgets["status_label"].configure(text=label, text_color=color)
        badge, scene = widgets.get("badge"), widgets.get("scene")
        if badge is not None and scene is not None:   # Src follows the fetched source, not just the CSV type
            text, fg, bg = self._scene_row_badge(scene)
            badge.configure(text=text, text_color=fg, fg_color=bg)
        if status in ("ready", "success"):
            self._show_scene_resolution(scene_number, label)
        time_lbl = widgets.get("time_label")
        if time_lbl is not None:
            time_lbl.configure(text=self._scene_time_label(scene_number))
        key = _scene_key(scene_number)
        self._sync_row_action_buttons(key)
        if status in ("generating", "searching", "retrying", "extracting", "using_alternative", "adding_local"):
            self._scene_started.setdefault(key, time.time())
            self._tick_scene_elapsed(scene_number)
        elif status in ("ready", "needs_action", "failed", "cancelled", "skipped", "timeout"):
            self._scene_started.pop(key, None)
            if widgets.get("elapsed_label") is not None:
                widgets["elapsed_label"].configure(text="")
            err = ""
            result = self._asset_results.get(key)
            if status in ("needs_action", "failed", "timeout") and result is not None:
                msg = short_error(getattr(result, "error", None), 80)
                if msg:
                    err = f"⚠ {msg}"
            if widgets.get("error_label") is not None:
                widgets["error_label"].configure(text=err)
        self._paint_row_highlight(key)

    def _show_scene_resolution(self, scene_number, ready_text: str) -> None:
        """Append the scene file's real size to its READY status ("✓ READY · 720p ⚠"), measured off the UI thread."""
        key = _scene_key(scene_number)
        result = self._asset_results.get(key)
        path = getattr(result, "path", None) if result is not None and getattr(result, "ok", False) else None
        if path is None:
            return
        gen = self._scene_render_gen
        # The ⚠ marks a file smaller than the video it goes into: 4K when this project exports in 4K.
        export_height = 2160 if self._export_pixel_scale() == 2 else 1080

        def work() -> None:
            import media_size

            size = media_size.probe_size(path)
            if size is None:
                return

            def apply() -> None:
                widgets = self._scene_row_widgets.get(key)
                # The list was rebuilt, or the scene's status changed while measuring: leave it alone.
                if gen != self._scene_render_gen or not widgets or widgets["status_label"].cget("text") != ready_text:
                    return
                widgets["status_label"].configure(text=f"{ready_text} · {media_size.resolution_tag(*size, export_height=export_height)}")

            self.after(0, apply)

        if getattr(self, "_size_probe_pool", None) is None:
            from concurrent.futures import ThreadPoolExecutor

            self._size_probe_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="size-probe")
        self._size_probe_pool.submit(work)

    def _paint_row_highlight(self, key: str) -> None:
        widgets = self._scene_row_widgets.get(key)
        if not widgets or widgets.get("row") is None:
            return
        status = self._qa.busy.get(key) or (
            self._row_status_from_result(widgets["scene"]) if widgets.get("scene") else ""
        )
        if key == self._qa.focused_key:
            widgets["row"].configure(fg_color=_ACCENT_SEL, border_width=1, border_color=_ACCENT_BORDER)
        elif status in ("needs_action", "failed", "timeout"):
            widgets["row"].configure(fg_color=_DANGER_BG, border_width=0)
        else:
            widgets["row"].configure(fg_color=widgets.get("default_fg") or "transparent", border_width=0)

    def _tick_scene_elapsed(self, scene_number) -> None:
        key = _scene_key(scene_number)
        widgets = self._scene_row_widgets.get(key)
        started = self._scene_started.get(key)
        if not widgets or started is None:
            return
        elapsed = int(time.time() - started)
        widgets["elapsed_label"].configure(text=f"{elapsed}s")
        if elapsed >= 720:
            self._timeout_scene(scene_number)
            return
        self.after(1000, lambda n=scene_number: self._tick_scene_elapsed(n))

    def _timeout_scene(self, scene_number) -> None:
        key = _scene_key(scene_number)
        if key not in self._scene_started:
            return
        if self._asset_manager is not None:
            self._asset_manager.request_cancel_scene(str(scene_number))
        self._set_scene_status(scene_number, "timeout")
        self._append_log(
            f"[SCENE {scene_number}] TIMEOUT — waiting for the in-flight job to stop, "
            "then Retry will work again\n"
        )

    def _get_flow_engine_manager(self):
        """Thread-safe lazy singleton — see _flow_engine_manager_lock's comment."""
        if self._flow_engine_manager is not None:
            return self._flow_engine_manager
        with self._flow_engine_manager_lock:
            if self._flow_engine_manager is None:
                from providers.flow.engine_manager import FlowEngineManager

                self._flow_engine_manager = FlowEngineManager(log=print)
            return self._flow_engine_manager

    def _current_image_flow_settings(self) -> dict:
        return {
            "model": self.flow_image_model_var.get(),
            "aspectRatio": self.flow_image_aspect_var.get(),
        }

    def _doc_style_on(self) -> bool:
        """The app-wide "Doc Style" switch (Audio & Effects > Smart editing), saved in settings.json: graphics drawn in the News Doc look."""
        if self._story_motion_picked():   # Story Motion owns its look: no News Doc graphics over the glued pictures
            return False
        from ui import pk_section as _pk   # PK: its recipe decides (ui/pk_section.py)

        if _pk.is_active(self):
            return bool(_pk.RECIPE["doc_style"])
        return bool(self._settings.get("doc_style"))

    def _set_doc_style(self, on: bool) -> None:
        self._settings["doc_style"] = bool(on)
        save_settings(self._settings)

    def _normal_hybrid_style_on(self) -> bool:
        """The app-wide "Use Hybrid Map Graphics & Sound" switch (Audio & Effects > Smart editing, settings.json "normal_hybrid_style", off by
        default): a Normal Video drawn with Hybrid Map's graphics look and sound design. Not used by the Enoch Template or Modern Tech News."""
        if self._story_motion_picked():   # Story Motion owns its joins and sound: no glitch cuts, template graphics or Hybrid sound design
            return False
        from ui import pk_section as _pk   # PK: Hybrid graphics + sound always (ui/pk_section.py)

        if _pk.is_active(self):
            return bool(_pk.RECIPE["normal_hybrid_style"]) and not self._modern_tech_on() and not _enoch_template_active(self)
        return bool(self._settings.get("normal_hybrid_style", False)) and not self._modern_tech_on() and not _enoch_template_active(self)

    def _set_normal_hybrid_style(self, on: bool) -> None:
        self._settings["normal_hybrid_style"] = bool(on)
        save_settings(self._settings)

    def _set_puppet_stills(self, on: bool) -> None:
        """The "Paper-Cutout Characters" switch (Audio & Effects > Smart editing, settings.json "puppet_stills", off by default): puppet_stills.py."""
        self._settings["puppet_stills"] = bool(on)
        save_settings(self._settings)

    def _whisper_warm(self, audio, model: str, state_dir):
        """One background transcription per (audio, model), shared by the early start (voiceover picked) and the Generate step: the words
        go to the project's word cache (state/narration_words.json) through _pakmap_get_words. Returns its slot {key, words, thread}."""
        key = (_audio_fingerprint(audio), str(model))
        cur = getattr(self, "_whisper_job", None)
        if cur and cur["key"] == key and (cur["thread"].is_alive() or cur["words"]):
            return cur
        slot = {"key": key, "words": None}

        def _run() -> None:
            _whisper_thread_setup(slot, model)   # its progress line kept for a waiting Generate; one CPU core left for the window
            try:
                slot["words"] = self._pakmap_get_words(Path(str(audio)), str(model), state_dir, print)
            except BaseException:   # SystemExit included (no words): the render path reports it itself
                slot["words"] = None
            with _ROUTE_LOCK:
                _ROUTE_BY_THREAD.pop(threading.get_ident(), None)

        slot["thread"] = threading.Thread(target=_run, name="whisper-prefetch", daemon=True)
        slot["thread"].start()
        self._whisper_job = slot
        return slot

    def _whisper_prefetch_start(self, config: dict, mode: str, state_dir) -> None:
        """Generate step: transcribe the voiceover in a background thread while the assets are made (Flow/stock wait on the network, Whisper
        uses the CPU), so the render finds the words ready. Skipped when there is no render, no audio, or the words are cached. Any failure
        here is silent: the render transcribes as before."""
        self._whisper_prefetch = None
        try:
            audio = config.get("audio_path")
            if mode != "render" or not audio or not Path(str(audio)).is_file():
                return
            if state_dir is not None and get_cached_whisper_words(Path(state_dir), audio):
                return
            self._whisper_prefetch = self._whisper_warm(audio, str(config["model"]), state_dir)
            print("[WHISPER] Transcribing the voiceover now, while the assets are made.")
        except Exception:
            self._whisper_prefetch = None

    def _whisper_early_schedule(self) -> None:
        """The voiceover was picked: after a short pause, transcribe it in the background so Generate finds the words ready (owner-approved
        2026-10-30; settings.json "early_transcribe": false turns it off). Silent: no screen change, no plan. Only when nothing else is running
        (Whisper and a render fight for the CPU), a project is open, the file exists and its words are not saved yet."""
        if not self._settings.get("early_transcribe", True):
            return
        job = getattr(self, "_whisper_early_after", None)
        if job is not None:
            try:
                self.after_cancel(job)
            except Exception:
                pass
        self._whisper_early_after = self.after(2500, self._whisper_early_run)

    def _whisper_early_busy(self) -> bool:
        flags = ("_overscaled_running", "_pakmap_running", "_hybrid_running", "_starmap_running", "_whatif_running", "_weather_running",
                 "_war_running", "_rt_running", "_health_running", "_pt_running")
        worker = getattr(self, "_worker", None)
        return any(getattr(self, f, False) for f in flags) or (worker is not None and worker.is_alive())

    def _whisper_early_run(self) -> None:
        try:
            ws = getattr(self, "_workspace", None)
            raw = (self.audio_var.get() or "").strip()
            if ws is None or not raw or not Path(raw).is_file() or self._whisper_early_busy():
                return
            state_dir = Path(ws.state_dir)
            model = (self.model_var.get() or "").strip() or "base"
            if get_cached_whisper_words(state_dir, raw):
                return
            slot = self._whisper_warm(raw, model, state_dir)
            if slot["thread"].is_alive():
                self._append_log("[WHISPER] Reading the voiceover in the background; Generate will find the words ready.\n")
        except Exception:
            pass

    def _whisper_prefetch_take(self, config: dict):
        """The words the Generate step's background transcription made for this audio and model (waits for it), or None."""
        slot, self._whisper_prefetch = getattr(self, "_whisper_prefetch", None), None
        if not slot:
            return None
        try:
            if slot["key"] != (_audio_fingerprint(config["audio_path"]), str(config["model"])):
                return None
            slot["thread"].join(timeout=3600)      # never wait forever: a transcription still running after an hour is left, and Generate transcribes itself
            if slot["thread"].is_alive():
                return None
            return slot["words"] or None
        except Exception:
            return None

    def _story_on(self) -> bool:
        """Story pipeline for this render: the project's Story Motion style (saved in project.json), or settings.json "story_video" (advanced, off by default)."""
        from ui import story_motion_section as _sm

        return bool(_sm.is_active(self) or self._settings.get("story_video"))

    def _story_motion_picked(self) -> bool:
        """The Story Motion style itself is picked for this project (not just the advanced settings.json switch)."""
        from ui import story_motion_section as _sm

        return _sm.is_active(self)

    def _story_settings(self) -> dict:
        """What the Story Motion page adds to the story_pipeline settings (ui/story_motion_section.py); empty when the style is not picked."""
        from ui import story_motion_section as _sm

        if not _sm.is_active(self):
            return {}
        try:
            return _sm.pipeline_settings(self)
        except Exception:
            return {"story_video": True, "story_dry_run": False}

    def _set_story_video(self, on: bool) -> None:
        """The "Story Video (shots, links, motion)" switch (Audio & Effects > Smart editing, settings.json "story_video", off by default): story_pipeline.py."""
        self._settings["story_video"] = bool(on)
        save_settings(self._settings)

    def _flow_agent_images_on(self) -> bool:
        """The app-wide "Fast Flow images (agent mode)" switch (Settings → Flow), saved in settings.json.
        Default ON: a missing key means True, so every new install batches images through Flow's agent."""
        return bool(self._settings.get("flow_agent_images", True))

    def _flow_ui_mode_on(self) -> bool:
        """The app-wide "Flow UI mode" switch (Settings → Flow). Default ON: missing key means True.
        Drives Flow's real Generate button instead of the private RPC (which Google has been refusing)."""
        if "flow_ui_mode" not in self._settings:
            return True
        return bool(self._settings.get("flow_ui_mode"))

    def _flow_generation_mode(self, *, for_image: bool) -> str:
        """agent (images only) > ui (default) > rpc."""
        if for_image and self._flow_agent_images_on():
            return "agent"
        return "ui" if self._flow_ui_mode_on() else "rpc"

    def _image_flow_run_settings(self) -> tuple[dict, list[str] | None]:
        """Settings + accounts for Flow image runs: agent (default), UI or RPC mode, always on every
        signed-in account (None) so no account sits idle. The Video Profile's checkboxes only pick video accounts."""
        mode = self._flow_generation_mode(for_image=True)
        return {**self._current_image_flow_settings(), "generationMode": mode}, None

    # ---------- video profiles ----------
    # A Video Profile bundles the account/browser pool + model/dimension/duration
    # that AI VIDEO scenes use — kept separate from image settings since video is
    # a distinct Flow workflow with its own accounts and options (see
    # providers/flow/provider.py media_kind="video").

    def _get_video_profiles(self) -> list[dict]:
        profiles = self._settings.get("video_profiles")
        if not profiles:
            profiles = [{
                "id": "default",
                "name": "Default",
                "account_ids": [],
                "model": FLOW_VIDEO_MODELS[2][0],
                "aspectRatio": FLOW_IMAGE_ASPECT_RATIOS[0][0],
                "duration": 8,
                "resolution": FLOW_VIDEO_RESOLUTIONS[0][0],
            }]
            self._settings["video_profiles"] = profiles
        return profiles

    def _default_video_profile(self) -> dict:
        profiles = self._get_video_profiles()
        default_id = self._settings.get("default_video_profile_id")
        for p in profiles:
            if p["id"] == default_id:
                return p
        return profiles[0]

    def _save_video_profiles(self, profiles: list[dict], default_id: str | None = None) -> None:
        self._settings["video_profiles"] = profiles
        if default_id:
            self._settings["default_video_profile_id"] = default_id
        elif "default_video_profile_id" not in self._settings and profiles:
            self._settings["default_video_profile_id"] = profiles[0]["id"]
        save_settings(self._settings)

    def _video_flow_settings(self) -> dict:
        """The default Video Profile's model/dimension/duration/resolution, for
        the GENERATE call's `settings` payload."""
        getattr(self, "_note_low_res_flow_video", lambda: None)()   # never in the way of the settings themselves
        p = self._default_video_profile()
        return {
            "videoModel": p.get("model", FLOW_VIDEO_MODELS[2][0]),
            "aspectRatio": p.get("aspectRatio", FLOW_IMAGE_ASPECT_RATIOS[0][0]),
            "videoDuration": int(p.get("duration", 8)),
            "videoResolution": p.get("resolution", FLOW_VIDEO_RESOLUTIONS[0][0]),
            # Video never uses agent; ui (default) or rpc from the Flow tab switch.
            "generationMode": self._flow_generation_mode(for_image=False),
        }

    def _note_low_res_flow_video(self) -> None:
        """Once a session: a Video Profile set to Omni 360p makes 640x360 clips, which look soft in a 1080p video (What If render 024).
        Only a note in the log; the profile is the user's choice (Settings > Flow > Flow Video Profiles > Resolution)."""
        try:
            p = self._default_video_profile()
            if p.get("model") == "abra" and str(p.get("resolution", "")) == "360p" and not getattr(self, "_low_res_flow_noted", False):
                self._low_res_flow_noted = True
                self._append_log("[FLOW] Note: the Flow video profile is set to 360p, so Flow makes 640x360 clips that look soft in a 1080p "
                                 "video. Choose 720p in Settings > Flow > Flow Video Profiles > Resolution.\n")
        except Exception:
            pass

    def _media_flow_run_settings(self) -> dict:
        """One settings dict for runs that hand the same `flow_settings` to both the image and the video provider
        (StarMap, What If): the image settings plus the Video Profile's model/duration/resolution. Without the video
        keys the engine fell back to its default video model (Veo 3.1 Fast) whatever the profile chose.
        Keep the image generationMode (agent/ui/rpc); video ignores \"agent\" and falls back to the engine default."""
        settings, _accounts = self._image_flow_run_settings()
        video = self._video_flow_settings()
        return {**settings, **{k: v for k, v in video.items() if k not in ("aspectRatio", "generationMode")}}

    def _video_account_ids(self) -> list[str] | None:
        """The default Video Profile's checked accounts. None (= all signed-in
        accounts) only while the profile's checkboxes have never been touched;
        once the user has unchecked every account this is [] (= none), never
        a silent fallback to all of them."""
        profile = self._default_video_profile()
        ids = profile.get("account_ids") or []
        if ids:
            return ids
        return [] if profile.get("account_ids_explicit") else None

    def _coverage_map_from_workspace(self) -> dict:
        ws = self._workspace
        if ws is None:
            return {}
        try:
            import json

            raw = json.loads(ws.visual_plan_json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        alloc = raw.get("allocation") if isinstance(raw, dict) else None
        if not isinstance(alloc, dict):
            return {}
        out = {}
        for p in alloc.get("coverage_plans") or []:
            if not isinstance(p, dict):
                continue
            sid = str(p.get("scene_id", ""))
            key = _scene_key(sid)
            out[key] = p
        return out

    def _persist_global_settings(self) -> None:
        """Machine-level settings.json — same store as Pexels/Gemini keys.
        Used by ResearchView to save the (optional) research engine path."""
        save_settings(self._settings)

    def _build_research_provider(self, ws) -> Optional["ResearchAssetProvider"]:
        """Loads whatever research package already exists for this project
        (written by a prior Manual Research run) as candidate media for the
        asset pipeline. Never raises — a missing/unreadable/stale package
        just means no research candidates this run, exactly as if the
        feature were never used.

        Staleness: a research run performed WITH a script is bound to that
        exact script text (research_media.script_fingerprint) — if the
        current narration no longer matches, the package is treated as
        unavailable rather than silently offering media for a script it was
        never run against. A run performed URL/topic-only (no script at the
        time) has no fingerprint and is property-bound, not script-bound —
        it stays valid even after a script is written later."""
        if ws is None:
            return None
        try:
            from providers.research_asset_provider import ResearchAssetProvider
            from research.package_importer import load_research_result
            from research.settings import is_research_stale, load_project_research_settings

            research_json = ws.research_dir / "research.json"
            if not research_json.is_file():
                return None

            settings = load_project_research_settings(ws)
            if settings.script_fingerprint:
                current_script = ""
                if ws.script_path.is_file():
                    current_script = ws.script_path.read_text(encoding="utf-8")
                if is_research_stale(settings.script_fingerprint, current_script):
                    print("[ASSET] Research package predates the current script — "
                          "run Manual Research again to refresh it.")
                    return None

            # Multi-listing: every researched property is loaded, each
            # candidate still tagged with its own property_id, and the
            # scene->property_id map decides which listing a given scene may
            # draw from (hard filter inside the provider, before ranking).
            from research.library import load_research_library

            library = load_research_library(ws.research_dir)
            if library.has_media():
                return ResearchAssetProvider(
                    library.all_media(),
                    property_scope_by_scene=self._property_scope_from_workspace(),
                )

            result = load_research_result(ws.research_dir)
            if not result.ok or not result.media:
                return None
            return ResearchAssetProvider(
                result.media,
                property_scope_by_scene=self._property_scope_from_workspace(),
            )
        except Exception as exc:  # noqa: BLE001 - research must never block asset generation
            print(f"[ASSET] Research provider unavailable: {exc}")
            return None

    def _property_scope_from_workspace(self) -> dict:
        """scene_number -> property_id, stored beside the plan in
        ai_visual_plan.json (never in the CSV — that schema is unchanged).
        Same sidecar pattern as _coverage_map_from_workspace()."""
        # __dict__ (not getattr): this can run on an app instance built via
        # __new__ in tests, where a missing attribute on a Tk widget recurses
        # through Tk's own __getattr__ and raises RecursionError — which
        # getattr's default does NOT swallow.
        ws = self.__dict__.get("_workspace")
        if ws is None:
            return {}
        try:
            import json

            if not getattr(ws, "visual_plan_json_path", None) or not ws.visual_plan_json_path.is_file():
                return {}
            raw = json.loads(ws.visual_plan_json_path.read_text(encoding="utf-8"))
            scope = raw.get("property_scope") if isinstance(raw, dict) else None
            return {str(k): str(v) for k, v in (scope or {}).items()}
        except Exception:  # noqa: BLE001 - scope is an optimization, never fatal
            return {}

    def _build_asset_manager(
        self,
        images_dir: Path,
        scene_rows: list[SceneRow],
        *,
        local_only: bool = False,
    ) -> AssetManager:
        """Shared by the main pipeline and Regenerate — builds providers needed for
        planned scenes plus Change Source targets (YouTube/Stock/Flow video).

        ``local_only`` builds a lean manager for Local Assets mode: numbered
        local files only — no Flow/Chrome, Stock, or YouTube initialization.
        """
        local_dir = self._local_assets_dir()
        if local_only or self._production_mode_is_local():
            # Local Assets mode: never open Chrome / Flow / cloud providers.
            return AssetManager(
                images_dir,
                log=print,
                resolved_style=getattr(self, "_resolved_style", None),
                coverage_by_scene=self._coverage_map_from_workspace(),
                settings=self._settings,
                local_assets_dir=local_dir,
            )

        needs_stock = True  # Change Source can pick Stock even when the plan didn't
        # Always available: Skip-replace and Change Source can pick Flow image
        # even when the CSV row is still youtube_video / stock_video.
        needs_flow_image = True
        needs_flow_video = True  # Change Source can switch any scene to AI Video
        needs_youtube = True  # Change Source can switch any scene to YouTube

        stock_provider = None
        if needs_stock:
            pexels_key = self.pexels_key_var.get().strip() or os.environ.get("PEXELS_API_KEY", "")
            pixabay_key = self.pixabay_key_var.get().strip() or os.environ.get("PIXABAY_API_KEY", "")
            from providers.stock.factory import build_stock_provider

            stock_provider = build_stock_provider(
                images_dir,
                pexels_api_key=pexels_key,
                pixabay_api_key=pixabay_key,
                include_openverse=True,
            )
            if stock_provider is None and any(s.wants_stock for s in scene_rows):
                raise RuntimeError(
                    "This project has Stock scenes but no stock API key is set "
                    "(Pexels and/or Pixabay). Add one in Settings."
                )

        flow_image_provider = None
        flow_video_provider = None
        if needs_flow_image or needs_flow_video:
            self._get_flow_engine_manager()
            from providers.flow.provider import FlowProvider

            if needs_flow_image:
                image_settings, image_accounts = self._image_flow_run_settings()
                flow_image_provider = FlowProvider(
                    self._flow_engine_manager, media_kind="image",
                    account_ids=image_accounts, flow_settings=image_settings,
                )
            if needs_flow_video:
                # Video scenes always use the default Video Profile's account
                # pool + model/dimension/duration (see §7/§9 — no per-scene
                # profile column, one profile drives every video scene in a run).
                flow_video_provider = FlowProvider(
                    self._flow_engine_manager, media_kind="video",
                    account_ids=self._video_account_ids(),
                    flow_settings=self._video_flow_settings(),
                )

        youtube_provider = None
        try:
            clip_duration = float(self.youtube_clip_duration_var.get().strip() or 3.5)
        except ValueError:
            clip_duration = 3.5
        try:
            search_results = int(self.youtube_search_results_var.get().strip() or 5)
        except ValueError:
            search_results = 5
        try:
            from providers.youtube.base import YouTubeProvider
            from providers.youtube.ytdlp_backend import YtDlpBackend

            youtube_provider = YouTubeProvider(
                YtDlpBackend(),
                max_results=max(1, search_results),
                clip_duration=max(1.0, min(10.0, clip_duration)),
                transcript_matching=self.youtube_transcript_matching_var.get(),
            )
        except RuntimeError as exc:
            if any(s.wants_youtube for s in scene_rows):
                raise RuntimeError(f"This project has youtube_video scenes: {exc}") from exc
            print(f"[ASSET] YouTube provider unavailable for Change Source: {exc}")

        clip_duration = max(1.0, min(10.0, clip_duration))
        archive_provider = None
        nasa_provider = None
        try:
            from providers.archive.provider import ArchiveProvider
            from providers.nasa.provider import NasaProvider

            archive_provider = ArchiveProvider(clip_duration=clip_duration)
            nasa_provider = NasaProvider(clip_duration=clip_duration)
        except Exception as exc:
            needs_doc = any(s.wants_archive or s.wants_nasa for s in scene_rows)
            if needs_doc:
                raise RuntimeError(f"Documentary media providers failed to load: {exc}") from exc
            print(f"[ASSET] Archive/NASA providers unavailable: {exc}")

        if stock_provider is not None:
            stock_provider.set_uhd(self._uhd_footage_on())
        return AssetManager(
            images_dir,
            stock_provider=stock_provider,
            flow_image_provider=flow_image_provider,
            flow_video_provider=flow_video_provider,
            youtube_provider=youtube_provider,
            archive_provider=archive_provider,
            nasa_provider=nasa_provider,
            research_provider=self._build_research_provider(self._workspace),
            log=print,
            resolved_style=getattr(self, "_resolved_style", None),
            coverage_by_scene=self._coverage_map_from_workspace(),
            settings=self._settings,
            local_assets_dir=local_dir,
        )

    def _regenerate_scene(self, scene_row: SceneRow) -> None:
        self._scene_action("retry", scene_row)

    def _scene_action_images_dir(self) -> Path:
        """Where per-scene actions (Change Source, Retry, Alternative, Skip,
        Add Local Clip, Flow batch retry) read/write asset state via
        _ensure_asset_manager(). This MUST be the same directory the active
        generation mode's own resolve path actually reads from, or an
        action taken here is invisible to the next full Generate run.

        Overscaled/Exp Solar's real generation entry (scene_graph.
        app_integration.generate_overscaled_video -> resolve_scene_graph_
        media -> video_generator.resolve_scene_assets) always builds its
        OWN fresh AssetManager scoped to ProjectWorkspace.
        overscaled_images_dir -- never assets_dir, and never anything
        in self._asset_manager/self._scene_rows. Previously every one of
        these actions hardcoded assets_dir regardless of generation_mode,
        so e.g. picking "Change Source: stock_image" for an Overscaled
        scene downloaded the file and wrote its manifest record into the
        normal workflow's Images/ folder -- a location Overscaled's own
        resolver never looks at. The next full Generate re-parsed the
        CSV, saw asset_type=flow_image again (the CSV itself is
        untouched), found no manifest record in overscaled_images_dir,
        and asked Flow for it again, discarding the user's choice."""
        import visual_bridge

        bridged = visual_bridge.images_dir(self)   # Health Cinema / Rep Theory / Product Trailer: the style's own folder while it holds the table
        if bridged is not None:
            return bridged
        if self.generation_mode == "overscaled" and self._workspace is not None:
            return self._workspace.overscaled_images_dir
        if self.generation_mode == "pakmap" and self._workspace is not None:
            return self._workspace.pakmap_images_dir
        if self.generation_mode == "hybrid" and self._workspace is not None:
            return self._workspace.hybrid_images_dir
        if self.generation_mode == "starmap" and self._workspace is not None:
            return self._workspace.starmap_images_dir
        if self.generation_mode == "weather" and self._workspace is not None:
            from weather.app_section import images_dir

            return images_dir(self._workspace)
        if self.generation_mode == "whatif" and self._workspace is not None:
            from whatif.app_section import images_dir as _wi_images

            return _wi_images(self._workspace)
        return self._workspace.assets_dir

    def _ensure_asset_manager(self, images_dir: Path) -> AssetManager:
        images_dir.mkdir(parents=True, exist_ok=True)
        mgr = self._asset_manager
        need_rebuild = mgr is None or Path(mgr.images_dir) != images_dir
        if not need_rebuild and mgr is not None:
            # Rebuild once if Change Source targets were missing from an older run.
            if (
                mgr.youtube_provider is None
                or mgr.flow_video_provider is None
                or mgr.archive_provider is None
                or mgr.nasa_provider is None
            ):
                need_rebuild = True
        if need_rebuild:
            self._asset_manager = self._build_asset_manager(images_dir, self._scene_rows)
            self._asset_manager_local_only = bool(self._production_mode_is_local())
        elif self._asset_manager is not None:
            # Keep Local Assets folder in sync without rebuilding cloud providers.
            self._asset_manager.local_provider.library_dir = self._local_assets_dir()
            # If production mode flipped, rebuild so Local mode never keeps Flow/Stock.
            want_local = bool(self._production_mode_is_local())
            have_local = bool(getattr(self, "_asset_manager_local_only", False))
            if want_local != have_local:
                self._asset_manager = self._build_asset_manager(images_dir, self._scene_rows)
                self._asset_manager_local_only = want_local
        # Retry / Change source / Alternative on a style's Visuals rows use the style's own downloader rules (War Documentary: 8 s YouTube
        # cuts, no Gemini because its CSV directs). A manager set up for one style is rebuilt when another style is active.
        style_tag = "war" if getattr(self, "_war_active", False) else ""
        if self._asset_manager is not None and getattr(self._asset_manager, "_style_tag", "") != style_tag:
            self._asset_manager = self._build_asset_manager(images_dir, self._scene_rows)
            self._asset_manager_local_only = bool(self._production_mode_is_local())
        if self._asset_manager is not None and style_tag == "war":
            from cinematic_explainer.war import app_section as _war_rules
            _war_rules.war_manager(self._asset_manager)
        if self._asset_manager is not None:
            self._asset_manager._style_tag = style_tag
        # The cached manager's video provider captured the checked accounts
        # when it was built; Retry / Alternatives / Fix All reuse it, so
        # re-read the current checkboxes or accounts unchecked since the last
        # Generate would still be sent to Flow.
        video_provider = getattr(self._asset_manager, "flow_video_provider", None)
        if video_provider is not None and hasattr(video_provider, "account_ids"):
            video_provider.account_ids = self._video_account_ids()
        # Same for images: the project's agent-mode switch and the image model may have changed since it was built.
        image_provider = getattr(self._asset_manager, "flow_image_provider", None)
        if image_provider is not None and hasattr(image_provider, "flow_settings"):
            image_provider.flow_settings, image_provider.account_ids = self._image_flow_run_settings()
        self._asset_manager.recovery.skipped |= set(self._hydrated_skipped)
        # The cached manager's stock provider may predate a flip of this project's 4K switch (or another project).
        self._apply_footage_quality(self._asset_manager)
        return self._asset_manager

    def _uhd_footage_on(self) -> bool:
        """This project's "Accept Ultra HD (4K) footage" switch (off with no project)."""
        try:
            return bool(self._workspace is not None and self._workspace.quality_settings().get("uhd_footage"))
        except Exception:
            return False

    def _export_pixel_scale(self) -> int:
        """2 when this project's "Export in 4K" switch is on (every style renders 3840x2160), else 1."""
        try:
            return 2 if self._workspace is not None and self._workspace.quality_settings().get("export_4k") else 1
        except Exception:
            return 1

    def _uhd_disk_ok(self) -> bool:
        """With 4K footage on, warn before a run when the project's disk looks too small for it. True = go ahead."""
        if self._workspace is None or not self._uhd_footage_on():
            return True
        from providers.stock.downloader import free_bytes, uhd_space_needed

        clips = sum(1 for r in (self._scene_rows or []) if r.wants_stock and r.stock_media_type != "image")
        need, free = uhd_space_needed(clips), free_bytes(self._workspace.root)
        if free >= need:
            return True
        gb = lambda n: f"{n / 2**30:.1f} GB"  # noqa: E731
        return messagebox.askyesno(
            "Low disk space for 4K footage",
            f"This project accepts Ultra HD (4K) footage. Its {clips} stock video clip(s) and the render may need about "
            f"{gb(need)}, but only {gb(free)} is free.\n\nWhen space runs low, clips are downloaded in 1080p instead.\n\n"
            "Continue anyway?",
        )

    def _apply_footage_quality(self, manager) -> None:
        """Push the project's 4K footage switch into a manager's stock provider (4K files, 1 GB cap, HD fallback)."""
        stock = getattr(manager, "stock_provider", None)
        if stock is not None and hasattr(stock, "set_uhd"):
            stock.set_uhd(self._uhd_footage_on())

    def _scene_by_number(self, scene_row: SceneRow) -> SceneRow:
        for row in self._scene_rows:
            if _scene_key(row.scene_number) == _scene_key(scene_row.scene_number):
                return row
        return scene_row

    def _add_local_clip(self, scene_row: SceneRow) -> None:
        scene_row = self._scene_by_number(scene_row)
        key = _scene_key(scene_row.scene_number)
        if key in self._busy_scenes:
            return
        if self._generation_blocks_scene_actions():
            return
        previous = self.status_var.get()
        self.status_var.set("Selecting local media…")
        try:
            picked = filedialog.askopenfilename(
                title=f"Add local clip — Scene {scene_row.scene_number}",
                filetypes=FILE_DIALOG_TYPES,
            )
        except Exception as exc:
            self.status_var.set("Ready")
            messagebox.showerror("Could not add local clip", str(exc))
            return
        if not picked:
            self.status_var.set(previous or "Ready")
            return
        self.status_var.set("Validating…")
        try:
            validate_local_media(picked)
        except ManualClipError as exc:
            self.status_var.set("Ready")
            messagebox.showerror("Could not use this file.", str(exc))
            self._append_log(f"[QA] Could not add local clip for scene {scene_row.scene_number}: {exc}\n")
            return
        if not self._require_workspace("add a local clip"):
            return
        if not self.images_var.get().strip():
            self._sync_images_dir()
        images_dir = self._scene_action_images_dir()
        token = self._qa.begin_job(key, "adding_local")
        self._busy_scenes.add(key)
        self._set_scene_status(scene_row.scene_number, "adding_local")
        self._paint_qa_chrome()
        self.status_var.set("Copying asset…")
        threading.Thread(
            target=self._scene_action_worker,
            args=("local_clip", scene_row, images_dir, picked, token),
            daemon=True,
        ).start()

    def _generation_blocks_scene_actions(self) -> bool:
        """A Generate run fetches the same scenes: a Retry at the same time overwrote one with the other's file and record
        (the Voyager run, 2026-10-16). Scene actions wait until Generate finishes or is stopped."""
        if not any(getattr(self, f, False) for f in ("_running", "_overscaled_running", "_hybrid_running", "_starmap_running",
                                                     "_pakmap_running", "_weather_running", "_whatif_running")):
            return False
        messagebox.showinfo("Generate is running",
                            "Scene actions are paused while Generate runs (both would fetch the same scene at once).\n\n"
                            "Wait for it to finish, or press Stop, then Retry, Change source or Skip this scene.")
        return True

    def _scene_action(self, action: str, scene_row: SceneRow) -> None:
        if not self._require_workspace("retry or change a scene"):
            return
        scene_row = self._scene_by_number(scene_row)
        key = _scene_key(scene_row.scene_number)
        if key in self._busy_scenes:
            return
        if self._generation_blocks_scene_actions():
            return
        if not self.images_var.get().strip():
            self._sync_images_dir()
        images_dir = self._scene_action_images_dir()
        kind = {"retry": "retrying", "alternative": "using_alternative", "skip": "generating"}.get(action, "generating")
        token = self._qa.begin_job(key, kind)
        self._busy_scenes.add(key)
        self._set_scene_status(scene_row.scene_number, kind)
        self._paint_qa_chrome()
        threading.Thread(
            target=self._scene_action_worker, args=(action, scene_row, images_dir, None, token), daemon=True
        ).start()

    def _cancel_one_scene(self, scene_row: SceneRow) -> None:
        if self._asset_manager is None:
            return
        key = _scene_key(scene_row.scene_number)
        self._asset_manager.request_cancel_scene(scene_row.scene_number)
        self._qa.begin_job(key, "cancelling")
        self._set_scene_status(scene_row.scene_number, "cancelling")
        self._append_log(f"[SCENE {scene_row.scene_number}] Cancel requested for this scene only\n")
        self._update_details_panel()
        self._paint_qa_chrome()

    def _skip_scene_dialog(self, scene_row: SceneRow) -> None:
        win = ctk.CTkToplevel(self)
        win.title(f"Scene {scene_row.scene_number}")
        win.geometry("360x220")  # room for three standard-height (CONTROL_H) buttons
        win.transient(self)
        ctk.CTkLabel(
            win,
            text=(
                f"Scene {scene_row.scene_number} has no usable clip.\n"
                "Generate a Flow image instead of skipping."
            ),
            justify="left",
        ).pack(padx=16, pady=(16, 12))
        _make_button(
            win, "Generate Flow image",
            lambda: (win.destroy(), self._scene_action_with_source(scene_row, "flow_image")),
            variant="primary",
        ).pack(fill="x", padx=16, pady=3)
        # Skipping leaves a black frame in the video: shown in the destructive (red) role.
        _make_button(
            win, "Skip (black frame)",
            lambda: (win.destroy(), self._scene_action("skip", scene_row)),
            variant="danger",
        ).pack(fill="x", padx=16, pady=3)
        _make_button(win, "Cancel", win.destroy, variant="ghost", text_color=_TEXT).pack(pady=8)

    def _apply_scene_source_choice(self, scene_row: SceneRow, provider_name: str) -> SceneRow:
        """Update in-memory scene + Source badge when the user picks a new provider."""
        from providers.router import SceneAssetRouter

        updated = scene_row.as_fallback(provider_name)
        key = _scene_key(updated.scene_number)
        for i, row in enumerate(self._scene_rows):
            if _scene_key(row.scene_number) == key:
                self._scene_rows[i] = updated
                break
        widgets = self._scene_row_widgets.get(key)
        if widgets is not None:
            widgets["scene"] = updated
            badge = widgets.get("badge")
            if badge is not None:
                text, fg, bg = scene_source_badge(updated)
                badge.configure(text=text, text_color=fg, fg_color=bg)
        return updated

    def _maybe_resume_pending_source_change(self, key: str) -> None:
        provider = self._pending_source_after_cancel.pop(key, None)
        if not provider:
            return
        scene = next((s for s in self._scene_rows if _scene_key(s.scene_number) == key), None)
        if scene is None:
            return
        self.after(40, lambda s=scene, p=provider: self._scene_action_with_source(s, p))

    def _change_source_dialog(self, scene_row: SceneRow) -> None:
        scene_row = self._scene_by_number(scene_row)
        # Local Assets mode: only the existing Local-file replace path — never
        # offer cloud providers that would mix acquisition backends.
        if self._production_mode_is_local():
            options = ["local"]
        else:
            options = ["stock_video", "youtube", "map", "flow_video", "flow_image", "stock_image", "local"]
            if self._asset_manager is not None:
                options = self._asset_manager.recovery.change_source_options(scene_row) or options
            if "local" not in options:
                options = list(options) + ["local"]
        busy = _scene_key(scene_row.scene_number) in self._busy_scenes
        current_label = scene_source_badge(scene_row)[0]
        win = ctk.CTkToplevel(self)
        win.title(f"Change source — Scene {scene_row.scene_number}")
        win.geometry("340x420")
        win.transient(self)
        # A plain CTkToplevel with no explicit stacking request can open
        # BEHIND the main window on some window arrangements (a maximized
        # main window, multi-monitor setups) -- indistinguishable from "the
        # button did nothing". Force it to the front and give it focus.
        win.lift()
        win.after(10, win.lift)
        win.focus_force()
        title = "Choose a source for this scene only"
        if busy:
            title = "Scene is busy — it will Stop, then switch source"
        ctk.CTkLabel(win, text=title).pack(pady=(12, 4))
        ctk.CTkLabel(
            win, text=f"Current: {current_label}\n{scene_visual_text_summary(scene_row)}",
            font=ctk.CTkFont(size=11), text_color=_MUTED, wraplength=300, justify="left",
        ).pack(padx=16, pady=(0, 8), anchor="w")

        def pick(name: str) -> None:
            win.destroy()
            if self.generation_mode == "overscaled" and name == "local":
                messagebox.showinfo(
                    "Change source",
                    "Local-file override isn't supported yet for Overscaled/Exp Solar — "
                    "set asset_type=local/local_image/local_video directly in the CSV instead.",
                )
                return
            if name == "local":
                self._add_local_clip(scene_row)
            elif name == "map":
                place = self._ask_map_place(scene_row)
                if place:
                    self._scene_action_with_source(
                        dataclasses.replace(scene_row, asset_type="map", prompt=place, stock=""), "map")
            else:
                self._scene_action_with_source(scene_row, name)

        for name in options:
            # Every option is an equal choice, so none of them is drawn as the primary action.
            _make_button(win, source_option_label(name, current_label), lambda n=name: pick(n)).pack(fill="x", padx=16, pady=3)
        _make_button(win, "Cancel", win.destroy, variant="ghost", text_color=_TEXT).pack(pady=8)

    def _ask_map_place(self, scene_row: SceneRow) -> Optional[str]:
        """Which place should this scene's map show? Checked before anything
        renders, so a typo is reported here rather than as a failed scene."""
        from map_scene.places import PlaceNotFound
        from map_scene.render import resolve_places
        from map_scene.spec import MapPromptError, parse_map_prompt

        current = scene_row.prompt if (scene_row.asset_type or "").lower() == "map" else ""
        win = ctk.CTkToplevel(self)
        win.title(f"Map — Scene {scene_row.scene_number}")
        win.geometry("460x230")
        win.transient(self)
        win.lift()
        win.after(10, win.lift)
        ctk.CTkLabel(
            win, justify="left", wraplength=420,
            text=("Place to show, big to small (only the last one is required):\n"
                  "Florida > Florida Panhandle\n"
                  "Options after |, e.g.  | camera: zoom_out | label: First Capital"),
        ).pack(padx=16, pady=(14, 8), anchor="w")
        entry = ctk.CTkEntry(win, width=420)
        entry.pack(padx=16)
        if current:
            entry.insert(0, current)
        entry.focus_force()
        error = ctk.CTkLabel(win, text="", text_color=_DANGER, wraplength=420, justify="left")
        error.pack(padx=16, pady=(6, 0), anchor="w")
        chosen: list[str] = []

        def ok(_event=None) -> None:
            text = entry.get().strip()
            try:
                spec = parse_map_prompt(text)
                try:
                    resolve_places(spec)
                except PlaceNotFound:
                    from visual_director.llm import gemini_configured

                    if not gemini_configured(getattr(self, "_settings", None) or {}):
                        raise
                    # Not in the bundled data: Gemini gets a try at render time.
            except (MapPromptError, PlaceNotFound) as exc:
                error.configure(text=str(exc))
                return
            chosen.append(text)
            win.destroy()

        entry.bind("<Return>", ok)
        buttons = ctk.CTkFrame(win, fg_color="transparent")
        buttons.pack(pady=12)
        _make_button(buttons, "Use this map", ok, variant="primary", width=140).pack(side="left", padx=6)
        _make_button(buttons, "Cancel", win.destroy, width=100).pack(side="left", padx=6)
        win.grab_set()
        self.wait_window(win)
        return chosen[0] if chosen else None

    def _change_source_dialog_bulk(self, scenes: list) -> None:
        if not scenes:
            return
        if self._production_mode_is_local():
            options = ["local"]
        else:
            options = ["stock_video", "youtube", "flow_video", "flow_image", "stock_image", "local"]
            if self._asset_manager is not None:
                opts = self._asset_manager.recovery.change_source_options(scenes[0])
                if opts:
                    options = list(opts)
            if "local" not in options:
                options = list(options) + ["local"]
            # Each map scene needs its own place: Map is a per-scene choice.
            options = [o for o in options if o != "map"]
        win = ctk.CTkToplevel(self)
        win.title(f"Change source — {len(scenes)} scenes")
        win.geometry("320x360")
        win.transient(self)
        win.lift()
        win.after(10, win.lift)
        win.focus_force()
        ctk.CTkLabel(
            win, text=f"Apply one source to {len(scenes)} selected scenes",
        ).pack(pady=(12, 8))

        def apply(name: str) -> None:
            win.destroy()
            if self.generation_mode == "overscaled":
                if name == "local":
                    messagebox.showinfo(
                        "Change source",
                        "Local-file override isn't supported yet for Overscaled/Exp Solar — "
                        "set asset_type=local/local_image/local_video (and the file's scene "
                        "number) directly in the CSV instead.",
                    )
                    return
                self._apply_overscaled_source_override([s.scene_number for s in scenes], name)
                return
            if name == "local":
                self._add_local_clip_bulk(scenes)
                return
            if name in ("flow_image", "flow_video") and len(scenes) >= 2:
                self._start_flow_batch(scenes, provider_name=name)
            else:
                for scene in scenes:
                    self._scene_action_with_source(scene, name)

        for name in options:
            _make_button(win, source_option_label(name), lambda n=name: apply(n)).pack(fill="x", padx=16, pady=3)
        _make_button(win, "Cancel", win.destroy, variant="ghost", text_color=_TEXT).pack(pady=8)

    def _apply_overscaled_source_override(self, scene_numbers, provider_name: str, map_prompt: str = "") -> None:
        """Overscaled/Exp Solar's own Change Source: unlike the normal
        per-scene workflow (which resolves immediately against a live
        AssetManager), Generate here always re-reads and recompiles the CSV
        file from disk (see _run_overscaled_generation -> generate_overscaled_
        video -> run_overscaled_pipeline) — a bulk/per-scene source choice
        that only mutated self._scene_rows in memory was silently discarded
        at Generate time, and Flow's Chrome automation still launched for
        every row the Local Visual Planner had left with a blank asset_type
        (its legacy-format default is Flow, never stock). This writes the
        chosen provider's asset_type/prompt directly into the CSV file for
        the selected scene_number(s) — the ONE thing both compile_overscaled_
        csv and generate_scene_graph_local_planner already always respect
        verbatim and never override — then reloads the Visual Plan so the
        preview reflects it immediately, before Generate ever runs."""
        import csv as _csv

        if self._overscaled_running:
            # The in-flight run already compiled the CSV and its AssetManager
            # would later write a "complete" manifest record for the OLD
            # source over the one this override clears — which the next
            # Generate's cache check would then happily reuse, silently
            # undoing the user's choice.
            messagebox.showinfo(
                "Change source",
                "Generation is running. Change sources after it finishes.",
            )
            return
        csv_path = self._overscaled_csv_var.get().strip()
        if not csv_path or not Path(csv_path).is_file():
            messagebox.showerror("Change source", "No Overscaled/Exp Solar CSV is loaded.")
            return
        if self._workspace is not None:
            # Edit the PROJECT's own copy (the same one Generate persists and
            # compiles), never the user's original file picked from disk.
            try:
                csv_path = str(self._workspace.copy_overscaled_csv_in(Path(csv_path)))
            except OSError as exc:
                messagebox.showerror("Change source", f"Could not copy CSV into the project: {exc}")
                return
            self._overscaled_csv_var.set(csv_path)
        try:
            with open(csv_path, newline="", encoding="utf-8-sig") as f:
                reader = _csv.DictReader(f)
                fieldnames = list(reader.fieldnames or [])
                rows = list(reader)
        except OSError as exc:
            messagebox.showerror("Change source", f"Could not read CSV: {exc}")
            return

        for col in ("asset_type", "prompt"):
            if col not in fieldnames:
                fieldnames.append(col)

        # A bare (scene_number, script_segment[, visual_hint]) row has no
        # existing prompt/stock for as_fallback() to reuse as its search
        # query — it only falls back to script_segment for the youtube/
        # archive/nasa branches, not stock. Use the ALREADY-COMPILED
        # SceneGraph's own derived prompt (the Local Visual Planner's or
        # compile_overscaled_csv's) when present — it's already the best
        # available description of that row's visual — before falling back
        # to the raw narration text itself.
        derived_prompt_by_scene_number = {}
        if self._overscaled_scene_graph is not None:
            for node in self._overscaled_scene_graph.nodes:
                sn = node.metadata.get("scene_number")
                if sn and node.asset_reference:
                    derived_prompt_by_scene_number.setdefault(str(sn), node.asset_reference)

        scene_numbers = self._overscaled_override_targets(scene_numbers, rows)
        if not scene_numbers:
            messagebox.showinfo(
                "Change source",
                "The selected row(s) have no visual of their own (they narrate over "
                "the previous visual). Change the source on the row that shows it.",
            )
            return
        wanted_keys = {_scene_key(sn) for sn in scene_numbers}
        changed = 0
        for row in rows:
            scene_number = row.get("scene_number", "")
            if _scene_key(scene_number) not in wanted_keys:
                continue
            if provider_name == "map" and map_prompt:
                # The place the user typed in the Map dialog is the prompt.
                row["asset_type"] = "map"
                row["prompt"] = map_prompt
                changed += 1
                continue
            source_row = SceneRow.from_csv_row(row)
            if not (source_row.prompt or source_row.stock):
                # No author prompt: derive one suited to the TARGET source
                # (the same planner helpers the Local Visual Planner uses) —
                # the previously compiled node's reference was written for
                # the OLD source (a cinematic Flow prompt is a poor stock
                # search query, and a 4-word stock query a poor Flow prompt).
                from scene_graph.generator import _derive_source_aware_prompt

                target_type = SceneRow(scene_number="", script_segment="", prompt="x").as_fallback(provider_name).asset_type
                segment = (row.get("script_segment") or "").strip()
                derived = _derive_source_aware_prompt(target_type, segment, source_row.visual_description)
                source_row.prompt = (
                    derived
                    or derived_prompt_by_scene_number.get(str(scene_number).strip())
                    or segment
                )
            fallback = source_row.as_fallback(provider_name)
            row["asset_type"] = fallback.asset_type
            row["prompt"] = (fallback.prompt or fallback.stock or "").strip()
            changed += 1

        if not changed:
            messagebox.showerror("Change source", "None of the selected scenes were found in the CSV.")
            return

        try:
            with open(csv_path, "w", newline="", encoding="utf-8") as f:
                writer = _csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                for row in rows:
                    writer.writerow({k: row.get(k, "") for k in fieldnames})
        except OSError as exc:
            messagebox.showerror("Change source", f"Could not write CSV: {exc}")
            return

        # A scene switched away from a source that previously FAILED (e.g. a
        # Flow RPC rejection) must not keep showing that old error: both the
        # on-disk manifest AND the in-memory self._asset_results still carry
        # it, and _load_overscaled_csv below re-runs
        # _hydrate_overscaled_assets_from_manifest, which would otherwise
        # resurrect the stale "failed"/NEEDS_ACTION record on every reload —
        # the CSV/plan updates correctly, but the table looks unchanged.
        for sn in scene_numbers:
            self._asset_results.pop(_scene_key(sn), None)
        if self._workspace is not None:
            images_dir = self._workspace.overscaled_images_dir
            if images_dir.is_dir():
                from asset_manager import AssetManifest

                manifest = AssetManifest(images_dir)
                for sn in scene_numbers:
                    if manifest.get(sn) is not None:
                        manifest.set(sn, {})

        self._append_log(
            f"[OVERSCALED] Changed source to {provider_name} for {changed} scene(s); reloading plan.\n"
        )
        # Immediate feedback before the reload (it re-plans and redraws).
        try:
            self.configure(cursor="watch")
            self._overscaled_status_var.set("Updating plan…")
            self.update_idletasks()
        except Exception:
            pass
        # (_render_scene_rows' cache key now includes each row's identity and
        # displayed content, so this reload always repaints every badge.)
        try:
            self._load_overscaled_csv(csv_path)
        finally:
            try:
                self.configure(cursor="")
                self._overscaled_status_var.set("")
            except Exception:
                pass

    def _persist_overscaled_action_result(self, scene_number) -> None:
        """A per-scene action (Alternative's new YouTube query, a declared
        fallback provider, ...) can complete with a DIFFERENT asset_type/
        prompt than the CSV row. Overscaled/Exp Solar Generate always
        recompiles the CSV and AssetManager._cache_hit then rejects the
        manifest record (its prompt no longer matches) — silently re-fetching
        the original and discarding what the user just picked. Write the
        record's asset_type/prompt back into the project CSV so the plan,
        the Visual Plan row, and Generate all agree on the chosen asset."""
        import csv as _csv
        from asset_manager import AssetManifest

        if self._workspace is None:
            return
        rec = AssetManifest(self._workspace.overscaled_images_dir).get(scene_number) or {}
        if rec.get("status") != "complete":
            return
        rec_type = str(rec.get("asset_type") or "").strip()
        rec_text = str(rec.get("prompt") or rec.get("stock_query") or "").strip()
        csv_path = self._overscaled_csv_var.get().strip()
        if not (rec_type and rec_text and csv_path and Path(csv_path).is_file()):
            return
        try:
            csv_path = str(self._workspace.copy_overscaled_csv_in(Path(csv_path)))
            with open(csv_path, newline="", encoding="utf-8-sig") as f:
                reader = _csv.DictReader(f)
                fieldnames = list(reader.fieldnames or [])
                rows = list(reader)
        except OSError as exc:
            self._append_log(f"[OVERSCALED] Could not persist scene {scene_number}'s new asset: {exc}\n")
            return
        row = next((r for r in rows if _scene_key(r.get("scene_number", "")) == _scene_key(scene_number)), None)
        if row is None:
            return
        current = SceneRow.from_csv_row(row)
        if current.asset_type == rec_type and (current.prompt or current.stock) == rec_text:
            return  # already what Generate will request — nothing to do
        for col in ("asset_type", "prompt"):
            if col not in fieldnames:
                fieldnames.append(col)
        row["asset_type"], row["prompt"] = rec_type, rec_text
        try:
            with open(csv_path, "w", newline="", encoding="utf-8") as f:
                writer = _csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                for r in rows:
                    writer.writerow({k: r.get(k, "") for k in fieldnames})
        except OSError as exc:
            self._append_log(f"[OVERSCALED] Could not persist scene {scene_number}'s new asset: {exc}\n")
            return
        self._overscaled_csv_var.set(csv_path)
        self._append_log(f"[OVERSCALED] Scene {scene_number}: kept the new {rec_type} asset for Generate.\n")
        self._load_overscaled_csv(csv_path)

    def _overscaled_override_targets(self, scene_numbers, csv_rows=()) -> list:
        """Map selected Visual Plan rows to the CSV rows that actually DEFINE
        the visual each one shows.

        Local Visual Planner: every row is its own target (an override on a
        continuation row gives it its own node — see generator's
        has_explicit_asset). CSV compilers (Overscaled / Exp Solar): a row
        that only REFERENCES an earlier node_id re-reveals that node, so
        writing asset_type/prompt onto it turned it into a conflicting
        redefinition and the whole CSV stopped compiling; a narration-only
        row (no node at all) was silently ignored at Generate. Redirect the
        former to the node's defining row; drop the latter."""
        if self._overscaled_use_local_planner_var.get() or self._overscaled_scene_graph is None:
            return list(scene_numbers)
        graph = self._overscaled_scene_graph
        defining: dict = {}
        for node in graph.nodes:
            sn = str(node.metadata.get("scene_number") or "").strip()
            # Exp Solar checklist items are drawn from their label, never from
            # media (media_resolution skips them) — a source on them is inert.
            if sn and node.type != "checklist_item":
                defining.setdefault(node.id, sn)
        defined_rows = {_scene_key(sn) for sn in defining.values()}
        referenced_node = {
            _scene_key(r.get("scene_number", "")): str(r.get("node_id") or "").strip()
            for r in csv_rows
        }
        targets: list = []
        for sn in scene_numbers:
            if _scene_key(sn) in defined_rows:
                target = str(sn).strip()
            else:
                target = defining.get(referenced_node.get(_scene_key(sn), ""))
            if target and _scene_key(target) not in {_scene_key(t) for t in targets}:
                targets.append(target)
        return targets

    def _scene_action_with_source(self, scene_row: SceneRow, provider_name: str) -> None:
        if self.generation_mode == "overscaled":
            map_prompt = scene_row.prompt if provider_name == "map" and (scene_row.asset_type or "").lower() == "map" else ""
            self._apply_overscaled_source_override([scene_row.scene_number], provider_name, map_prompt=map_prompt)
            return
        if not self._require_workspace("change a scene source"):
            return
        scene_row = self._scene_by_number(scene_row)
        key = _scene_key(scene_row.scene_number)
        if key in self._busy_scenes:
            self._pending_source_after_cancel[key] = provider_name
            self._apply_scene_source_choice(scene_row, provider_name)
            if self._asset_manager is not None:
                self._asset_manager.request_cancel_scene(scene_row.scene_number)
            style_mgr = getattr(self, "_style_fetch_manager", None)   # a style fetching into the Visuals tab with its own manager (War Documentary)
            if style_mgr is not None and style_mgr is not self._asset_manager:
                style_mgr.request_cancel_scene(scene_row.scene_number)
            # Don't bump the job token — wait for the in-flight job to finish,
            # then resume Change Source with the original completion event.
            self._qa.busy[key] = "cancelling"
            self._set_scene_status(scene_row.scene_number, "cancelling")
            self._append_log(
                f"[SCENE {scene_row.scene_number}] Stop then Change source -> {provider_name}\n"
            )
            self._update_details_panel()
            self._paint_qa_chrome()
            return
        scene_row = self._apply_scene_source_choice(scene_row, provider_name)
        if not self.images_var.get().strip():
            self._sync_images_dir()
        images_dir = self._scene_action_images_dir() if self._workspace is not None else Path(self.images_var.get().strip())
        self._busy_scenes.add(key)
        token = self._qa.begin_job(key, "generating")
        self._set_scene_status(scene_row.scene_number, "generating")
        self._paint_qa_chrome()
        threading.Thread(
            target=self._scene_action_worker,
            args=("change_source", scene_row, images_dir, provider_name, token),
            daemon=True,
        ).start()

    def _scene_action_worker(self, action: str, scene_row: SceneRow, images_dir: Path, extra, token: int = 0) -> None:
        old_out, old_err = sys.stdout, sys.stderr
        writer = _QueueWriter(self._ui_queue)
        _redirect_output(writer)
        key = _scene_key(scene_row.scene_number)
        result = None
        try:
            mgr = self._ensure_asset_manager(images_dir)
            if action == "retry":
                result = mgr.retry_scene(scene_row)
            elif action == "alternative":
                result = mgr.alternative_scene(scene_row)
            elif action == "skip":
                result = mgr.skip_scene(scene_row)
            elif action == "change_source":
                result = mgr.change_source(scene_row, str(extra))
            elif action == "local_clip":
                result = mgr.attach_manual_clip(scene_row, Path(str(extra)))
            else:
                result = mgr.regenerate_scene(scene_row)
        except Exception as exc:
            result = AssetResult(
                scene_row.scene_number, None, None,
                SceneAssetRouter.classify(scene_row) or AssetSource.LOCAL,
                SceneStatus.NEEDS_ACTION, error=str(exc),
            )
        finally:
            writer.flush()
            _restore_output(writer)
            try:
                self._mirror_result_into_workspace(result)
            except Exception:
                pass
            self._ui_queue.put(("scene_result", (scene_row.scene_number, token, result)))

    def _refresh_assets_cta(self) -> None:
        self._refresh_qa_ui(immediate=True)

    def _persist_qa(self, force: bool = False) -> None:
        raw = self.images_var.get().strip()
        if not raw:
            return
        now = time.time()
        if not force and now - self._qa_persist_at < 1.0:
            return
        self._qa_persist_at = now
        save_qa_file(Path(raw), self._qa.attempts, self._skipped_set())
        if self._workspace is not None:
            self._workspace.sync_state_copies()

    def _refresh_qa_ui(self, immediate: bool = False) -> None:
        # Unscoped callers (bulk actions, selection changes, CSV reload, ...)
        # don't know which specific row(s) changed, so the next flush must
        # repaint everything -- exactly today's existing behavior, preserved
        # for every caller except _refresh_qa_ui_for_scene below.
        self._qa_ui_full_repaint = True
        self._schedule_qa_ui_flush(immediate)

    def _refresh_qa_ui_for_scene(self, scene_number, immediate: bool = False) -> None:
        """Same debounced flush as _refresh_qa_ui, but scoped: only the named
        scene's row is guaranteed to be repainted on the next flush (unless
        some other, unscoped _refresh_qa_ui() call also happened in the same
        debounce window, which still forces a full repaint)."""
        self._dirty_scene_keys.add(_scene_key(scene_number))
        self._schedule_qa_ui_flush(immediate)

    def _schedule_qa_ui_flush(self, immediate: bool) -> None:
        self._qa_ui_dirty = True
        if immediate:
            self._flush_qa_ui()
            return
        if self._qa_ui_scheduled:
            return
        self._qa_ui_scheduled = True
        delay = self._QA_UI_RUNNING_MS if self._running else self._QA_UI_IDLE_MS
        self.after(delay, self._flush_qa_ui)

    def _flush_qa_ui(self) -> None:
        self._qa_ui_scheduled = False
        if not self._qa_ui_dirty:
            return
        self._qa_ui_dirty = False
        # None = repaint every row (today's original behavior, used whenever
        # any unscoped _refresh_qa_ui() call happened since the last flush);
        # otherwise only the specific scene(s) a scoped per-scene event
        # touched need their row repainted this tick.
        only_keys = None if self._qa_ui_full_repaint else set(self._dirty_scene_keys)
        self._qa_ui_full_repaint = False
        self._dirty_scene_keys.clear()
        snap = self._qa_snapshot()
        self._qa.prune_selection([_scene_key(s.scene_number) for s in self._scene_rows])
        self._qa.clear_focus_if_resolved(snap.unresolved_keys)
        self._sync_scene_statuses_from_results(only_keys=only_keys)
        self._paint_qa_chrome(snap, only_keys=only_keys)
        # Rebuilding hundreds of issue cards mid-run freezes Windows — defer until idle.
        if self._issues_visible and not self._running:
            self._rebuild_issues(snap)
        self._update_details_panel(snap)
        self._persist_qa()
        self._update_project_indicator()
        self._sync_primary_cta(snap)
        if snap.total == 0:
            self.prod_ready_var.set("")
            self.prod_processing_var.set("")
            self.prod_queued_var.set("")
            self.prod_needs_var.set("")
            self.prod_mix_var.set("")
            self.prod_error_var.set("")
            return
        self.prod_ready_var.set(f"{snap.ready} / {snap.total} READY")
        self.prod_processing_var.set(f"{snap.processing} PROCESSING" if snap.processing else "")
        self.prod_queued_var.set(f"{snap.waiting} QUEUED" if snap.waiting else "")
        self.prod_needs_var.set(f"{snap.needs_action} NEEDS ACTION" if snap.needs_action else "")
        self.prod_mix_var.set(self._scene_source_mix_label())
        self.prod_error_var.set(
            f"⚠ {snap.needs_action} scene(s) need attention" if snap.needs_action else ""
        )
        if snap.total:
            self.progress.set(snap.progress)
            if self._running:
                self.status_var.set(snap.header)

    def _scene_keys_by_source_bucket(self) -> dict[str, list[str]]:
        """Same per-scene source classification as _scene_source_mix_label
        (resolved source when available, else what the CSV/router would
        route it to), grouped into scene_number keys per bucket instead of
        just counted -- feeds the "Select by source" menu so its entries and
        counts always match the summary line exactly."""
        from providers.router import SceneAssetRouter

        by_bucket: dict[str, list[str]] = {}
        for scene in self._scene_rows:
            key = _scene_key(scene.scene_number)
            result = self._asset_results.get(key)
            source = getattr(result, "source", None) if result is not None else None
            if source is None:
                source = SceneAssetRouter.classify(scene)
            label = self._source_mix_bucket(source)
            by_bucket.setdefault(label, []).append(key)
        return by_bucket

    def _open_select_by_source_menu(self) -> None:
        import tkinter as tk

        by_bucket = self._scene_keys_by_source_bucket()
        if not by_bucket:   # the button is always enabled: say why nothing opens instead of doing nothing
            self._notify("No scenes yet: load a plan or CSV first, then select scenes by their source.")
        if not by_bucket:
            return
        order = (
            "Stock Video", "Flow Image", "Stock Image", "Flow Video", "Stock",
            "YouTube", "Archive", "NASA", "Map", "Commons", "Local", "Unassigned",
        )
        extras = [name for name in by_bucket if name not in order]
        menu = tk.Menu(
            self, tearoff=0, bg=_CARD, fg=_TEXT, activebackground=_CARD_HOVER,
            activeforeground=_TEXT, bd=0,
        )
        issues = list(self._qa_snapshot().unresolved_keys)
        if issues:            # every scene that needs attention, whatever its source (then Change source… for all of them)
            menu.add_command(label=f"All issues ({len(issues)})", command=lambda ks=issues: self._select_scenes_by_source_bucket(ks))
            menu.add_separator()
        # by state: still waiting for its picture, or a picture/clip with an error (failed, needs action, or failed the picture check)
        snap = self._qa_snapshot()
        queued, errors, cancelled = [], [], []
        bad_visual = {i.key for i in getattr(snap, "visual_issues", []) if getattr(i, "severity", "") != "warning"}
        for scene in self._scene_rows:
            key = _scene_key(scene.scene_number)
            st = self._row_status_from_result(scene)
            if st in ("waiting", "queued", "pending"):
                queued.append(key)
            elif st == "cancelled":
                cancelled.append(key)
            elif st == "needs_action" or key in bad_visual:
                errors.append(key)
        if queued:
            menu.add_command(label=f"Queued ({len(queued)})", command=lambda ks=queued: self._select_scenes_by_source_bucket(ks))
        if cancelled:
            menu.add_command(label=f"Cancelled ({len(cancelled)})", command=lambda ks=cancelled: self._select_scenes_by_source_bucket(ks))
        if errors:
            menu.add_command(label=f"With error ({len(errors)})", command=lambda ks=errors: self._select_scenes_by_source_bucket(ks))
        if queued or errors or cancelled:
            menu.add_separator()
        for name in (*order, *sorted(extras)):
            keys = by_bucket.get(name)
            if not keys:
                continue
            menu.add_command(
                label=f"{name} ({len(keys)})",
                command=lambda ks=keys: self._select_scenes_by_source_bucket(ks),
            )
        menu.tk_popup(
            self._select_by_source_btn.winfo_rootx(),
            self._select_by_source_btn.winfo_rooty() + max(28, self._select_by_source_btn.winfo_height()),
        )

    def _select_scenes_by_source_bucket(self, keys: list[str]) -> None:
        """Replaces the current selection with exactly this source bucket's
        scenes -- reuses the SAME selection set (self._qa.selected_failed)
        and repaint path as _select_all_failed, so the existing bulk actions
        (Retry selected, bulk Change Source, ...) work on it unmodified."""
        self._qa.selected_failed = set(keys)
        for key, widgets in self._scene_row_widgets.items():
            if widgets.get("check_var") is not None:
                widgets["check_var"].set(key in self._qa.selected_failed)
        self._paint_qa_chrome()
        self._update_details_panel()

    def _scene_source_mix_label(self) -> str:
        """Counts by resolved source (post-generate when available), one label per provider."""
        from collections import Counter

        from providers.router import SceneAssetRouter

        counts: Counter[str] = Counter()
        for scene in self._scene_rows:
            key = _scene_key(scene.scene_number)
            result = self._asset_results.get(key)
            source = getattr(result, "source", None) if result is not None else None
            if source is None:
                source = SceneAssetRouter.classify(scene)
            label = self._source_mix_bucket(source)
            counts[label] += 1
        order = (
            "Stock Video",
            "Flow Image",
            "Stock Image",
            "Flow Video",
            "Stock",
            "YouTube",
            "Archive",
            "NASA",
            "Map",
            "Commons",
            "Local",
            "Unassigned",
        )
        extras = [name for name in counts if name not in order]
        return " · ".join(
            f"{name} {counts[name]}"
            for name in (*order, *sorted(extras))
            if counts.get(name)
        )

    @staticmethod
    def _source_mix_bucket(source: AssetSource | None) -> str:
        if source is None:
            return "Unassigned"
        if source == AssetSource.FLOW_IMAGE:
            return "Flow Image"
        if source == AssetSource.FLOW_VIDEO:
            return "Flow Video"
        if source == AssetSource.STOCK_IMAGE:
            return "Stock Image"
        if source == AssetSource.STOCK_VIDEO:
            return "Stock Video"
        if source == AssetSource.STOCK:
            return "Stock"
        if source == AssetSource.YOUTUBE_VIDEO:
            return "YouTube"
        if source == AssetSource.ARCHIVE_VIDEO:
            return "Archive"
        if source == AssetSource.NASA_VIDEO:
            return "NASA"
        if source == AssetSource.MAP:
            return "Map"
        if source in (AssetSource.COMMONS_VIDEO, AssetSource.COMMONS_IMAGE):
            return "Commons"
        if source in (AssetSource.MANUAL, AssetSource.LOCAL):
            return "Local"
        badge = SOURCE_BADGE.get(source)
        if badge:
            return badge[0]
        return str(getattr(source, "value", source)).replace("_", " ").title()

    def _paint_qa_chrome(self, snap=None, only_keys: set | None = None) -> None:
        snap = snap or self._qa_snapshot()
        if snap.total:
            parts = [f"{snap.total} scene{'s' if snap.total != 1 else ''}", f"{snap.ready} ready"]
            if snap.needs_action:
                parts.append(f"{snap.needs_action} need attention")
            elif snap.processing:
                parts.append(f"{snap.processing} processing")
            mix = self._scene_source_mix_label()
            if mix:
                parts.append(mix)
            if getattr(snap, "visual_summary", ""):
                parts.append(snap.visual_summary)
            self.scenes_summary_var.set(" · ".join(parts))
        else:
            self.scenes_summary_var.set("")
        self.qa_health_var.set(snap.health_label)
        n = snap.needs_action
        if n:
            self.qa_counter_var.set(f"Issues {n}")
            self.issues_toggle_btn.configure(text_color=_DANGER, border_color=_DANGER)
            # Pack Issues before Close instances (or settings) when shell topbar is active.
            anchor = (
                getattr(self, "_close_instances_btn", None)
                or getattr(self, "_settings_btn", None)
            )
            pack_kw = {"side": "left", "padx": (0, 6)}
            if anchor is not None:
                pack_kw["before"] = anchor
            self.issues_toggle_btn.pack(**pack_kw)
            nav = getattr(self, "_error_nav", None)
            if nav is not None:
                nav.grid()
        else:
            self.qa_counter_var.set("")
            self.issues_toggle_btn.pack_forget()
            self._issues_visible = False
            self._issues_drawer.grid_remove()
            nav = getattr(self, "_error_nav", None)
            if nav is not None:
                nav.grid_remove()
        self.goto_error_btn.configure(
            text="Go to error" if n else snap.go_to_error_label,
            state="normal" if n else "disabled",
        )
        nav_state = "normal" if n else "disabled"
        self.prev_error_btn.configure(state=nav_state)
        self.next_error_btn.configure(state=nav_state)
        self.error_pos_var.set(self._qa.error_position(snap.unresolved_keys))
        n = snap.needs_action
        bulk = "normal" if n else "disabled"
        self.retry_failed_btn.configure(text=f"Retry all ({n})" if n else "Retry all", state=bulk)
        self.alt_failed_btn.configure(text=f"Use alternatives ({n})" if n else "Use alternatives", state=bulk)
        self.skip_failed_btn.configure(text=f"Skip all ({n})" if n else "Skip all", state=bulk)
        sel = len(self._qa.selected_failed)
        sel_state = "normal" if sel else "disabled"
        self.select_issues_btn.configure(text=f"Select all issues ({n})" if n else "Select all issues", state=bulk)
        self.source_selected_btn.configure(text=f"Change source ({sel})…" if sel else "Change source…", state=sel_state)
        self.retry_selected_btn.configure(state=sel_state)
        self.alt_selected_btn.configure(state=sel_state)
        self.skip_selected_btn.configure(state=sel_state)
        self.issues_header_var.set(f"NEEDS ATTENTION — {n}")
        row_items = (
            self._scene_row_widgets.items()
            if only_keys is None
            else ((k, self._scene_row_widgets[k]) for k in only_keys if k in self._scene_row_widgets)
        )
        for key, widgets in row_items:
            self._paint_row_highlight(key)
            check = widgets.get("check")
            if check is not None:
                check.configure(state="normal")
                if widgets.get("check_var") is not None:
                    widgets["check_var"].set(key in self._qa.selected_failed)
            self._sync_row_action_buttons(key)
        self._sync_header_select_all(snap)

    def _rebuild_issues(self, snap=None) -> None:
        snap = snap or self._qa_snapshot()
        for child in self._issues_list.winfo_children():
            child.destroy()
        if not snap.issues:
            ctk.CTkLabel(
                self._issues_list, text="No unresolved scenes.", text_color=_MUTED, font=ctk.CTkFont(size=11),
            ).pack(anchor="w", padx=4, pady=4)
            return
        for issue in snap.issues:
            card = ctk.CTkFrame(self._issues_list, fg_color="transparent")
            card.pack(fill="x", pady=2)
            btn = ctk.CTkButton(
                card,
                text=f"Scene {issue.scene_number}\n{issue.provider} — {issue.error}",
                anchor="w", height=40, fg_color="transparent", border_width=0,
                text_color=_TEXT, hover_color=_DANGER_BG, font=ctk.CTkFont(size=11),
                command=lambda k=issue.key: self._focus_scene(k, scroll=True),
            )
            btn.pack(fill="x")

            # A low QA score on a generated still is a judgement call, not a
            # defect: regenerating uses the same prompt, so it may well come
            # back scored the same. Offer the choice instead of acting.
            if getattr(issue, "needs_decision", False):
                row = ctk.CTkFrame(card, fg_color="transparent")
                row.pack(fill="x", padx=(8, 0))
                score = getattr(issue, "score", 0.0)
                ctk.CTkLabel(
                    row, text=f"Low score {score:.2f} — keep this asset or regenerate?",
                    text_color=_MUTED, font=ctk.CTkFont(size=10), anchor="w",
                ).pack(side="left")
                ctk.CTkButton(
                    row, text="Retry", width=58, height=22,
                    fg_color=_BORDER, hover_color=_ACCENT, text_color=_TEXT,
                    font=ctk.CTkFont(size=10),
                    command=lambda k=issue.key: self._on_qa_decision(k, "retry"),
                ).pack(side="right", padx=(6, 0))
                ctk.CTkButton(
                    row, text="Keep", width=58, height=22,
                    fg_color=_BORDER, hover_color=_ACCENT, text_color=_TEXT,
                    font=ctk.CTkFont(size=10),
                    command=lambda k=issue.key: self._on_qa_decision(k, "keep"),
                ).pack(side="right")

    def _on_qa_decision(self, scene_key: str, decision: str) -> None:
        """Operator's answer to a low QA score on a generated still.

        Keep  -> accept the asset as-is and stop listing it as an issue.
        Retry -> the existing per-scene retry path, unchanged.
        """
        row = next(
            (r for r in (self._scene_rows or []) if _scene_key(r.scene_number) == scene_key),
            None,
        )
        if row is None:
            return
        if decision == "retry":
            self._scene_action("retry", row)
            return
        # Keep: mark the QA verdict as accepted by the operator so the scene
        # stops appearing in Issues. The asset and its score are untouched.
        result = (self._asset_results or {}).get(scene_key)
        meta = getattr(result, "metadata", None)
        if isinstance(meta, dict) and isinstance(meta.get("visual_qa"), dict):
            meta["visual_qa"]["operator_accepted"] = True
            meta["visual_qa"]["status"] = "PASS"
        self._refresh_qa_ui()

    def _update_inspector_preview(self, selected: list) -> None:
        lbl = getattr(self, "_inspector_preview_label", None)
        if lbl is None:
            return
        try:
            if len(selected) != 1:
                lbl.pack_forget()
                return
            key = _scene_key(selected[0].scene_number)
            result = self._asset_results.get(key)
            if result is None or not getattr(result, "ok", False) or result.media_type != MediaType.IMAGE:
                lbl.pack_forget()
                return
            img = _scene_thumbnail_image(result.path, size=200)
            if img is None:
                lbl.pack_forget()
                return
            lbl.configure(image=img, text="")
            lbl.pack(fill="x", padx=8, pady=(6, 0), before=self._details_text_label)
        except Exception:
            lbl.pack_forget()

    def _update_details_panel(self, snap=None) -> None:
        snap = snap or self._qa_snapshot()
        selected = self._selected_scenes()
        panel = getattr(self, "_details_panel", None)
        self._ensure_details_in_inspector()
        self._update_inspector_preview(selected)
        if not selected:
            self.details_title_var.set("Selected scene")
            self.details_text_var.set("Select a scene in Visual Plan to inspect assets and editorial cues.")
            if getattr(self, "details_open_btn", None) is not None:
                self._set_inspector_button(self.details_open_btn, show=False)
            return

        if len(selected) > 1:
            self.details_title_var.set(f"{len(selected)} scenes selected")
            by_source: dict[str, int] = {}
            failed_n = 0
            busy_n = 0
            waiting_n = 0      # rows never tried yet (QUEUED): Generate makes them
            for scene in selected:
                key = _scene_key(scene.scene_number)
                status = snap.statuses.get(key, self._row_status_from_result(scene))
                if status in ("needs_action", "failed", "timeout"):
                    failed_n += 1
                if key in self._busy_scenes or key in self._qa.busy:
                    busy_n += 1
                if status == "waiting":
                    waiting_n += 1
                src = SceneAssetRouter.classify(scene) or AssetSource.LOCAL
                label = SOURCE_BADGE.get(src, ("Local", _MUTED, "transparent"))[0]
                by_source[label] = by_source.get(label, 0) + 1
            lines = [
                f"Scenes    {', '.join(str(s.scene_number) for s in selected)}",
                f"Sources   " + ", ".join(f"{k} {v}" for k, v in by_source.items()),
            ]
            if failed_n:
                lines.append(f"Need help {failed_n}")
            if busy_n:
                lines.append(f"Busy      {busy_n}")
            lines.append("Actions apply to every checked scene.")
            self.details_text_var.set("\n".join(lines))
            any_failed = failed_n > 0
            any_busy = busy_n > 0
            self._set_inspector_button(self.details_source_btn, show=True, state="normal")
            self._set_inspector_button(self.details_local_btn, show=True, state="normal")
            self._set_inspector_button(self.details_open_btn, show=False)
            self._set_inspector_button(
                self.details_retry_btn, show=True,
                state="normal" if any_failed and not any_busy else "disabled",
            )
            self._set_inspector_button(
                self.details_alt_btn, show=True,
                state="normal" if any_failed and not any_busy else "disabled",
            )
            self._set_inspector_button(
                self.details_skip_btn, show=True,
                state="normal" if any_failed and not any_busy else "disabled",
            )
            self._set_inspector_button(
                self.details_stop_btn, show=any_busy,
                state="normal" if any_busy else "disabled",
            )
            if waiting_n and not any_busy:      # queued rows can be made from here too, not only failed ones
                self._set_inspector_button(self.details_retry_btn, show=True, state="normal")
            label_generate_button(self, bool(waiting_n) and not any_failed)
            return

        scene = selected[0]
        key = _scene_key(scene.scene_number)
        self.details_title_var.set(f"Selected scene · #{scene.scene_number}")
        status = snap.statuses.get(key, self._row_status_from_result(scene))
        tracker = self._asset_manager.recovery if self._asset_manager is not None else None
        info = self._qa.details(scene, self._asset_results.get(key), status, tracker)
        lines = [
            info["title"],
            f"Status    {info['status']}",
            f"Provider  {info['provider']}",
        ]
        time_txt = self._scene_time_label(scene.scene_number)
        if time_txt and time_txt != "—":
            lines.append(f"Time      {time_txt}")
        if info["search"]:
            lines.append(f"Search    {info['search']}")
        if info["error"]:
            lines.append(f"Error     {info['error']}")
        lines.append(f"Attempt   {info['attempt']}")
        if info["duration"]:
            lines.append(f"Duration  {info['duration']}")
        if info["fallback"]:
            lines.append(f"Fallback  {info['fallback']}")
        narr = (scene.script_segment or "").strip()
        if narr:
            lines.append(f"Narration {narr[:160]}{'…' if len(narr) > 160 else ''}")
        prompt = (scene.prompt or scene.stock or scene.visual_description or "").strip()
        if prompt:
            lines.append(f"Visual    {prompt[:160]}{'…' if len(prompt) > 160 else ''}")
        ed = self._editorial_scene_lookup(scene.scene_number)
        if ed:
            lines.append("— Editorial —")
            lines.append(f"Camera    {ed.get('camera_style') or '—'}")
            lines.append(f"Transition {ed.get('transition_in') or 'cut'}")
            lines.append(f"Ambience  {ed.get('ambience_profile') or '—'}")
            if ed.get("sfx_events"):
                lines.append(f"SFX       {len(ed.get('sfx_events') or [])} events")
            elif ed.get("allow_silence"):
                lines.append("SFX       (allow silence)")
            att = ed.get("attention_score")
            if att is not None:
                lines.append(f"Attention {float(att):.2f}")
            purpose = ed.get("purpose")
            if purpose:
                lines.append(f"Purpose   {purpose}")
        self.details_text_var.set("\n".join(lines))
        actions = set(info["actions"])
        busy = key in self._busy_scenes or key in self._qa.busy
        failed = status in ("needs_action", "failed", "timeout")
        can_open = status in ("ready", "success") and self._scene_asset_path(scene.scene_number) is not None
        self._set_inspector_button(self.details_source_btn, show=True, state="normal")
        self._set_inspector_button(
            self.details_local_btn, show=True,
            state="normal" if not busy else "disabled",
        )
        self._set_inspector_button(
            self.details_open_btn, show=can_open,
            state="normal" if can_open and not busy else "disabled",
        )
        self._set_inspector_button(
            self.details_retry_btn, show=failed,
            state="normal" if "retry" in actions and not busy else "disabled",
        )
        self._set_inspector_button(
            self.details_alt_btn, show=failed,
            state="normal" if "alternative" in actions and not busy else "disabled",
        )
        self._set_inspector_button(
            self.details_skip_btn, show=failed,
            state="normal" if "skip" in actions and not busy else "disabled",
        )
        self._set_inspector_button(
            self.details_stop_btn, show=busy,
            state="normal" if busy or "cancel" in actions else "disabled",
        )
        if status == "waiting" and not busy:      # a queued row (never tried): the button makes it
            self._set_inspector_button(self.details_retry_btn, show=True, state="normal")
        label_generate_button(self, status == "waiting")

    def _focus_scene(self, key: str, scroll: bool = True) -> None:
        self._qa.focused_key = key
        if scroll:
            self._scroll_scene_into_view(key)
        self._paint_qa_chrome()
        self._update_details_panel()

    def _scroll_scene_into_view(self, key: str) -> None:
        canvas = getattr(self._scenes_list, "_parent_canvas", None)
        total = len(self._scene_rows)
        idx = next(
            (i for i, s in enumerate(self._scene_rows) if _scene_key(s.scene_number) == key),
            None,
        )
        if idx is not None and _scene_list.should_window(total) and canvas is not None:
            # Jump by index so off-window rows get materialized first.
            frac = min(1.0, max(0.0, idx / max(total, 1)))
            try:
                canvas.yview_moveto(frac)
            except Exception:
                pass
            self._refresh_scene_window(force=True)
        widgets = self._scene_row_widgets.get(key)
        if not widgets or widgets.get("row") is None:
            return
        row = widgets["row"]
        self._scenes_list.update_idletasks()
        if canvas is None:
            return
        inner_h = max(int(self._scenes_list.winfo_reqheight()), 1)
        canvas_h = max(int(canvas.winfo_height()), 1)
        y = int(row.winfo_y())
        frac = min(1.0, max(0.0, y / max(inner_h - canvas_h, 1)))
        canvas.yview_moveto(frac)

    def _go_to_error(self) -> None:
        snap = self._qa_snapshot()
        key = self._qa.go_to_error(snap.unresolved_keys)
        if key:
            self._focus_scene(key, scroll=True)

    def _next_error(self) -> None:
        snap = self._qa_snapshot()
        key = self._qa.next_error(snap.unresolved_keys)
        if key:
            self._focus_scene(key, scroll=True)

    def _prev_error(self) -> None:
        snap = self._qa_snapshot()
        key = self._qa.prev_error(snap.unresolved_keys)
        if key:
            self._focus_scene(key, scroll=True)

    def _show_scene_context_menu(self, event, scene: SceneRow) -> None:
        """Right-click menu (spec item H) — reuses the exact same
        _details_action dispatch the Inspector buttons use, so there is
        never a second copy of any action's business logic."""
        import tkinter as tk

        self._focus_scene(_scene_key(scene.scene_number), scroll=False)
        menu = tk.Menu(self, tearoff=0)
        entries = [
            ("Replace Visual…", "change_source"),
            ("Regenerate Visual", "retry"),
            ("Alternative", "alternative"),
            ("Open", "open"),
            ("Add Local Clip…", "local_clip"),
            (None, None),
            ("Skip…", "skip"),
        ]
        for label, action in entries:
            if label is None:
                menu.add_separator()
                continue
            menu.add_command(label=label, command=lambda a=action: self._details_action(a))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _details_action(self, action: str) -> None:
        scenes = self._selected_scenes()
        if not scenes:
            return
        if action == "retry" and generate_waiting_scenes(self, scenes):      # ui/visuals_generate.py: QUEUED rows are made too
            return
        if action == "change_source":
            self._change_source_for_focused()
            return
        if action == "open":
            self._open_scene_asset(scenes[0].scene_number)
            return
        if len(scenes) > 1:
            if action in ("retry", "alternative", "skip"):
                self._bulk_recovery(action, selected_only=True)
                return
            if action == "cancel":
                for scene in scenes:
                    key = _scene_key(scene.scene_number)
                    if key in self._busy_scenes or key in self._qa.busy:
                        self._cancel_one_scene(scene)
                return
            if action == "local_clip":
                self._add_local_clip_bulk(scenes)
                return
        scene = scenes[0]
        if action == "cancel":
            self._cancel_one_scene(scene)
            return
        if action == "skip":
            self._skip_scene_dialog(scene)
            return
        if action == "local_clip":
            self._add_local_clip(scene)
            return
        self._scene_action(action, scene)

    def _add_local_clip_bulk(self, scenes: list) -> None:
        if not scenes:
            return
        previous = self.status_var.get()
        self.status_var.set("Selecting local media…")
        try:
            picked = filedialog.askopenfilename(
                title=f"Add local clip — {len(scenes)} scenes",
                filetypes=FILE_DIALOG_TYPES,
            )
        except Exception as exc:
            self.status_var.set("Ready")
            messagebox.showerror("Could not add local clip", str(exc))
            return
        if not picked:
            self.status_var.set(previous or "Ready")
            return
        try:
            validate_local_media(picked)
        except ManualClipError as exc:
            self.status_var.set("Ready")
            messagebox.showerror("Could not use this file.", str(exc))
            return
        if not self._require_workspace("add a local clip"):
            return
        if not self.images_var.get().strip():
            self._sync_images_dir()
        images_dir = self._scene_action_images_dir()
        self.status_var.set("Copying asset…")
        for scene_row in scenes:
            scene_row = self._scene_by_number(scene_row)
            key = _scene_key(scene_row.scene_number)
            if key in self._busy_scenes:
                continue
            token = self._qa.begin_job(key, "adding_local")
            self._busy_scenes.add(key)
            self._set_scene_status(scene_row.scene_number, "adding_local")
            threading.Thread(
                target=self._scene_action_worker,
                args=("local_clip", scene_row, images_dir, picked, token),
                daemon=True,
            ).start()
        self._paint_qa_chrome()
        self._update_details_panel()

    def _on_scene_check(self, key: str, var) -> None:
        if var.get():
            self._qa.selected_failed.add(key)
        else:
            self._qa.selected_failed.discard(key)
        self._focus_scene(key, scroll=False)
        self._paint_qa_chrome()

    def _on_failed_check(self, key: str, var) -> None:
        self._on_scene_check(key, var)

    def _visible_scene_keys(self, snap=None) -> list:
        """Keys for scene rows currently shown after the search filter."""
        snap = snap or self._qa_snapshot()
        keys = []
        for scene in self._scene_rows:
            key = _scene_key(scene.scene_number)
            if key not in self._scene_row_widgets:
                continue
            if self._qa.scene_matches(
                scene, snap.statuses.get(key, ""), self._asset_results.get(key),
            ):
                keys.append(key)
        return keys

    def _sync_header_select_all(self, snap=None) -> None:
        var = getattr(self, "_scene_header_check_var", None)
        if var is None:
            return
        visible = self._visible_scene_keys(snap)
        if not visible:
            var.set(False)
            return
        var.set(all(k in self._qa.selected_failed for k in visible))

    def _on_header_select_all(self) -> None:
        visible = self._visible_scene_keys()
        if getattr(self, "_scene_header_check_var", None) is not None and self._scene_header_check_var.get():
            self._qa.selected_failed.update(visible)
        else:
            for key in visible:
                self._qa.selected_failed.discard(key)
        for key, widgets in self._scene_row_widgets.items():
            if widgets.get("check_var") is not None:
                widgets["check_var"].set(key in self._qa.selected_failed)
        self._paint_qa_chrome()
        self._update_details_panel()

    def _select_all_failed(self) -> None:
        self._qa.select_all_failed(self._qa_snapshot().unresolved_keys)
        for key, widgets in self._scene_row_widgets.items():
            if widgets.get("check_var") is not None:
                widgets["check_var"].set(key in self._qa.selected_failed)
        self._paint_qa_chrome()
        self._update_details_panel()

    def _clear_failed_selection(self) -> None:
        self._qa.clear_selection()
        for widgets in self._scene_row_widgets.values():
            if widgets.get("check_var") is not None:
                widgets["check_var"].set(False)
        self._paint_qa_chrome()
        self._update_details_panel()

    def _apply_scene_filter(self) -> None:
        """Search UI removed — keep all rows visible and sync select-all."""
        self._qa.filter_query = ""
        for widgets in self._scene_row_widgets.values():
            row = widgets.get("row")
            if row is not None:
                row.grid()
        self._sync_header_select_all()

    def _clear_visual_plan(self) -> None:
        """Undo an import/analyze: clear the scene queue so the user can start over."""
        if self._running:
            messagebox.showinfo(
                "Clear plan",
                "Wait for generation to finish before clearing the plan.",
            )
            return
        if not self._scene_rows and not self.csv_var.get().strip() and self._visual_plan is None:
            messagebox.showinfo("Clear plan", "There is no scene plan to clear.")
            return
        if not messagebox.askyesno(
            "Clear plan",
            "Remove the current scene list so you can paste or import again?\n\n"
            "Your project folder and any downloaded assets are kept. "
            "Past narration text (if any) stays in the script box.",
        ):
            return
        self._visual_plan = None
        self._manual_csv_backup = ""
        self.csv_var.set("")
        self._scene_rows = []
        self._asset_results.clear()
        self._busy_scenes.clear()
        self._pending_source_after_cancel.clear()
        self._hydrated_skipped.clear()
        self._qa = SceneQAState()
        self._qa.filter_query = ""
        self._selected_scene_key = None
        ws = self._workspace
        if ws is not None:
            for path in (ws.csv_path, ws.visual_plan_json_path):
                try:
                    if path.is_file():
                        path.unlink()
                except OSError:
                    pass
        self._sync_export_csv_link()
        self._render_scene_rows()
        self._refresh_assets_cta()
        self._sync_primary_cta()
        self._append_log("Cleared visual plan — paste a script or import a CSV to continue.\n")

    def _bulk_recovery(self, action: str, selected_only: bool) -> None:
        if self._generation_blocks_scene_actions():
            return
        snap = self._qa_snapshot()
        keys = self._qa.targets(snap.unresolved_keys, selected_only=selected_only)
        if not keys:
            messagebox.showinfo("Recovery", "No unresolved scenes in this selection.")
            return
        by_key = {_scene_key(s.scene_number): s for s in self._scene_rows}
        scenes = [by_key[k] for k in keys if k in by_key]
        if action == "skip":
            ok = messagebox.askokcancel(
                "Skip failed scenes",
                f"Skip {len(scenes)} unresolved scene(s)?\n\n"
                "Skipped scenes may result in missing visuals in the final video.\n"
                "Ready scenes are not touched.",
            )
            if not ok:
                return
        if action == "alternative":
            if not self._confirm_alternatives(scenes):
                return
        self._recovery_queue = []
        seen = set()
        for scene in scenes:
            key = _scene_key(scene.scene_number)
            result = self._asset_results.get(key)
            if result is not None and getattr(result, "ok", False):
                continue
            if key in seen:
                continue
            seen.add(key)
            self._recovery_queue.append((action, scene))
        self._recovery_total = len(self._recovery_queue)
        self._recovery_done = 0
        self._append_log(f"\n[QA] {action} {self._recovery_total} unresolved scene(s) — ready scenes untouched\n")
        self._set_qa_bulk_progress(f"RECOVERING FAILED SCENES  0 / {self._recovery_total}")
        if not self._retry_pumping:
            self._retry_pumping = True
            self._pump_retry_queue()

    def _confirm_alternatives(self, scenes: list[SceneRow]) -> bool:
        tracker = SceneRecoveryTracker()
        if self._asset_manager is not None:
            tracker = self._asset_manager.recovery
        previews = preview_alternatives(scenes, tracker)
        counts = summarize_alternative_preview(previews)
        lines = [f"{len(scenes)} scenes selected"] + [f"{v} → {k}" for k, v in counts.items()]
        return bool(messagebox.askokcancel(
            "Alternative Recovery",
            "\n".join(lines) + "\n\nEach scene switches to its existing fallback source.\nScenes that are already ready are not touched.",
        ))

    # ---------- settings ----------

    def _notify_saved(self, message: str, *, button=None) -> None:
        """Non-blocking confirmation for a saved setting instead of a modal
        "Saved" box: the button itself reads "Saved ✓" for a moment (it sits
        in a dialog that can cover the main window's toast), plus the toast
        and status bar."""
        try:
            self.status_var.set(message)
        except Exception:
            pass
        if button is not None:
            try:
                original = button.cget("text")
                button.configure(text="Saved \u2713", state="disabled")

                def restore(b=button, t=original):
                    try:
                        b.configure(text=t, state="normal")
                    except Exception:
                        pass

                button.after(1400, restore)
            except Exception:
                pass
        shell = getattr(self, "_shell", None)
        if shell is not None:
            shell.notify(message, tone="success")

    def _raise_settings_window(self, win) -> None:
        """Bring an existing Settings window back (un-minimize + front), never spawn another."""
        try:
            win.deiconify()
        except Exception:
            pass
        try:
            # macOS sometimes leaves an iconified toplevel in "withdrawn" after
            # deiconify alone — force a normal state before stacking.
            if str(win.state()) != "normal":
                win.state("normal")
        except Exception:
            pass
        try:
            win.lift()
            win.attributes("-topmost", True)
            win.after(50, lambda: win.attributes("-topmost", False))
            win.focus_force()
        except Exception:
            pass
        try:
            # Re-assert stacking after the WM finishes restoring an iconified window.
            win.after(10, win.lift)
            win.after(10, win.focus_force)
        except Exception:
            pass

    def _open_settings(self) -> None:
        existing = getattr(self, "_settings_window", None)
        if existing is not None:
            try:
                if existing.winfo_exists():
                    self._raise_settings_window(existing)
                    return
            except Exception:
                pass
            self._settings_window = None

        win = ctk.CTkToplevel(self)
        self._settings_window = win
        win.title("Settings")
        win.geometry("640x720")  # 540 px cut off the longest setting rows (found by scripts/ui_audit.py)
        win.minsize(420, 320)
        win.configure(fg_color=_BG)
        # No grab_set: a modal grab greys out / blocks the main window, and on
        # macOS that grab survives minimize — ⚙ looked disabled and could not
        # restore Settings. Singleton raise (above) is enough.

        # Everything lives inside one scrollable body so content can never get
        # squeezed invisible by a fixed window height (confirmed bug: with a plain
        # pack() directly on `win`, the last widget — Add Account — was silently
        # compressed to ~1px when content exceeded the window's fixed size). A
        # scrollable outer frame makes this correct regardless of content length,
        # font size, or OS display scaling.
        # One tab per SCOPE, so it is always clear where a choice is saved: General and Keys & AI and Flow apply to
        # the whole app, "This project" only to the open project (saved in its project.json).
        tabview = ctk.CTkTabview(
            win, fg_color=_BG, segmented_button_selected_color=_ACCENT_BORDER,  # tab text is _TEXT: tint, not solid accent
            segmented_button_selected_hover_color=_ACCENT_BORDER, text_color=_TEXT,
        )
        tabview.pack(fill="both", expand=True, padx=8, pady=(4, 8))
        tab_scope = {
            "General": "Applies to the whole app.",
            "Keys & AI": "Applies to the whole app. Keys are stored on this computer only.",
            "Flow": "Applies to the whole app: every project uses these Flow accounts and options.",
            "This project": (f"Saved with the open project ({self._workspace.title})." if self._workspace is not None
                             else "Open a project to see its settings."),
        }
        tab_bodies: dict = {}
        for _tab_name, _scope in tab_scope.items():
            _tab = tabview.add(_tab_name)
            _scroll = ctk.CTkScrollableFrame(
                _tab, fg_color=_BG, scrollbar_button_color=_BORDER, scrollbar_button_hover_color=_ACCENT,
            )
            _scroll.pack(fill="both", expand=True)
            ctk.CTkLabel(
                _scroll, text=_scope, font=ctk.CTkFont(size=11), text_color=_MUTED, anchor="w", justify="left",
                wraplength=430,
            ).pack(anchor="w", padx=20, pady=(8, 0))
            tab_bodies[_tab_name] = _scroll
        _last_tab = str(self._settings.get("settings_tab") or "")
        if _last_tab in tab_bodies:
            tabview.set(_last_tab)

        def _remember_tab(*_a) -> None:
            try:
                self._settings["settings_tab"] = tabview.get()
                save_settings(self._settings)
            except Exception:
                pass

        def _on_settings_destroy(e) -> None:
            if e.widget is not win:
                return
            if getattr(self, "_settings_window", None) is win:
                self._settings_window = None
            _remember_tab()

        win.bind("<Destroy>", _on_settings_destroy, add="+")
        self._raise_settings_window(win)
        body = tab_bodies["General"]

        ctk.CTkLabel(
            body, text="APPEARANCE", font=ctk.CTkFont(size=11, weight="bold"), text_color=_MUTED,
        ).pack(anchor="w", padx=20, pady=(20, 4))
        appearance_row = ctk.CTkFrame(body, fg_color="transparent")
        appearance_row.pack(anchor="w", padx=20, pady=(0, 8), fill="x")

        def _set_theme(mode: str) -> None:
            self._apply_theme_mode(mode)
            _refresh_theme_buttons()

        theme_btns = {}
        for mode, label in (("dark", "Dark"), ("light", "Light"), ("system", "System")):
            b = ctk.CTkButton(
                appearance_row, text=label, width=90, height=_ui_theme.CONTROL_H,
                fg_color="transparent", border_width=1, border_color=_BORDER,
                text_color=_TEXT, hover_color=_CARD_HOVER, font=ctk.CTkFont(size=12),
                command=lambda m=mode: _set_theme(m),
            )
            b.pack(side="left", padx=(0, 6))
            theme_btns[mode] = b

        def _refresh_theme_buttons() -> None:
            current = _ui_theme.current_mode()
            for mode, b in theme_btns.items():
                if mode == current:
                    b.configure(fg_color=_ACCENT, border_color=_ACCENT_BORDER, text_color=_ACCENT_DARK)
                else:
                    b.configure(fg_color="transparent", border_color=_BORDER, text_color=_TEXT)

        _refresh_theme_buttons()
        ctk.CTkLabel(
            body,
            text="System (follows your computer's light/dark setting) is the default. "
                 "Changing this recolors the whole workspace immediately.",
            font=ctk.CTkFont(size=11), text_color=_MUTED, justify="left", anchor="w",
            wraplength=420,
        ).pack(anchor="w", padx=20, pady=(0, 12))

        if self._auth_required():
            ctk.CTkLabel(
                body, text="ACCOUNT", font=ctk.CTkFont(size=11, weight="bold"), text_color=_MUTED,
            ).pack(anchor="w", padx=20, pady=(20, 4))
            ctk.CTkLabel(
                body,
                text=self._auth_identity_label(),
                font=ctk.CTkFont(size=13),
                text_color=_TEXT,
            ).pack(anchor="w", padx=20, pady=(0, 8))

            def do_sign_out():
                try:
                    win.destroy()
                except Exception:
                    pass
                self._sign_out()

            ctk.CTkButton(
                body, text="Sign out", height=32, fg_color="transparent",
                hover_color=_DANGER_BG, text_color=_DANGER, border_width=1, border_color=_DANGER,
                command=do_sign_out,
            ).pack(anchor="w", padx=20, pady=(0, 16))

        body = tab_bodies["Keys & AI"]
        ctk.CTkLabel(
            body, text="STOCK PROVIDERS", font=ctk.CTkFont(size=11, weight="bold"), text_color=_MUTED,
        ).pack(anchor="w", padx=20, pady=(20, 4))
        ctk.CTkLabel(
            body, text="Pexels — primary stock source for stock_image / stock_video scenes.",
            font=ctk.CTkFont(size=12), text_color=_TEXT,
        ).pack(anchor="w", padx=20)
        ctk.CTkEntry(
            body, textvariable=self.pexels_key_var, show="•", height=34,
            placeholder_text="Pexels API key", 
        ).pack(fill="x", padx=20, pady=(8, 4))

        pexels_status_var = ctk.StringVar(
            value="Configured" if self.pexels_key_var.get().strip() else "Not configured"
        )
        ctk.CTkLabel(body, textvariable=pexels_status_var, font=ctk.CTkFont(size=12), text_color=_MUTED).pack(
            anchor="w", padx=20
        )

        ctk.CTkLabel(
            body, text="Pixabay — secondary stock source (used when Pexels misses).",
            font=ctk.CTkFont(size=12), text_color=_TEXT,
        ).pack(anchor="w", padx=20, pady=(12, 0))
        ctk.CTkEntry(
            body, textvariable=self.pixabay_key_var, show="•", height=34,
            placeholder_text="Pixabay API key", 
        ).pack(fill="x", padx=20, pady=(8, 4))

        pixabay_status_var = ctk.StringVar(
            value="Configured" if self.pixabay_key_var.get().strip() else "Not configured"
        )
        ctk.CTkLabel(body, textvariable=pixabay_status_var, font=ctk.CTkFont(size=12), text_color=_MUTED).pack(
            anchor="w", padx=20
        )
        ctk.CTkLabel(
            body,
            text="Openverse (no key) is also searched for stock images when stock providers run.",
            font=ctk.CTkFont(size=11), text_color=_MUTED, wraplength=410, justify="left",
        ).pack(anchor="w", padx=20, pady=(4, 0))

        def save_key():
            self._settings["pexels_api_key"] = self.pexels_key_var.get().strip()
            self._settings["pixabay_api_key"] = self.pixabay_key_var.get().strip()
            save_settings(self._settings)
            pexels_status_var.set("Configured" if self.pexels_key_var.get().strip() else "Not configured")
            pixabay_status_var.set("Configured" if self.pixabay_key_var.get().strip() else "Not configured")
            self._notify_saved("Stock API keys saved", button=stock_save_btn)

        stock_save_btn = _make_button(body, "Save Stock Keys", save_key, variant="primary")
        stock_save_btn.pack(anchor="w", padx=20, pady=(0, 12))

        ctk.CTkLabel(
            body, text="AI SCRIPT (GEMINI)", font=ctk.CTkFont(size=11, weight="bold"), text_color=_MUTED,
        ).pack(anchor="w", padx=20, pady=(8, 4))
        ctk.CTkLabel(
            body,
            text="Gemini 3.6 Flash plans visuals from a pasted narration. "
                 "You can also set GEMINI_API_KEY.",
            font=ctk.CTkFont(size=12), text_color=_TEXT, wraplength=410, justify="left",
        ).pack(anchor="w", padx=20)
        ctk.CTkLabel(body, text="Main Gemini API key", font=ctk.CTkFont(size=11), text_color=_MUTED).pack(anchor="w", padx=20, pady=(8, 0))
        gemini_entries = [ctk.CTkEntry(
            body, textvariable=self.gemini_key_var, show="•", height=34,
            placeholder_text="Gemini API key",
        )]
        gemini_entries[0].pack(fill="x", padx=20, pady=(2, 4))

        ctk.CTkLabel(
            body,
            text="Backup keys (optional): used one after another when the main key runs out of quota or is rate-limited.",
            font=ctk.CTkFont(size=12), text_color=_MUTED, wraplength=410, justify="left",
        ).pack(anchor="w", padx=20, pady=(6, 0))
        for n, var in enumerate(self.gemini_backup_vars, 1):
            ctk.CTkLabel(body, text=f"Backup Gemini key {n}", font=ctk.CTkFont(size=11), text_color=_MUTED).pack(anchor="w", padx=20, pady=(6, 0))
            entry = ctk.CTkEntry(body, textvariable=var, show="•", height=34, placeholder_text=f"Backup Gemini key {n}")
            entry.pack(fill="x", padx=20, pady=(2, 0))
            gemini_entries.append(entry)

        keys_note = ctk.StringVar(value="")

        def refresh_keys_note(*_a) -> None:
            vals = [self.gemini_key_var.get().strip()] + [v.get().strip() for v in self.gemini_backup_vars]
            names = ["main key"] + [f"backup {i}" for i in range(1, 5)]
            seen: dict = {}
            dup = []
            for name, v in zip(names, vals):
                if not v:
                    continue
                if v in seen:
                    dup.append(f"{name} is the same as {seen[v]}")
                else:
                    seen[v] = name
            note = f"{len(seen)} different key(s) set." if seen else "No key set."
            if dup:
                note += " Duplicates: " + "; ".join(dup) + " (a repeated key adds nothing)."
            keys_note.set(note)

        _key_traces = []
        for var in [self.gemini_key_var] + list(self.gemini_backup_vars):
            _key_traces.append((var, var.trace_add("write", refresh_keys_note)))
        refresh_keys_note()

        def _drop_key_traces(event) -> None:
            # The key variables outlive this window: without this, every Settings open added 5 more traces.
            if event.widget is not win:
                return
            for _var, _tid in _key_traces:
                try:
                    _var.trace_remove("write", _tid)
                except Exception:
                    pass
            _key_traces.clear()

        win.bind("<Destroy>", _drop_key_traces, add="+")

        def toggle_show_keys() -> None:
            for entry in gemini_entries:
                entry.configure(show="" if show_keys.get() else "•")

        show_keys = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(body, text="Show keys", variable=show_keys, command=toggle_show_keys).pack(anchor="w", padx=20, pady=(8, 0))
        ctk.CTkLabel(body, textvariable=keys_note, font=ctk.CTkFont(size=12), text_color=_MUTED, wraplength=410, justify="left").pack(anchor="w", padx=20, pady=(4, 0))

        ctk.CTkLabel(
            body, text="AI PROVIDERS", font=ctk.CTkFont(size=11, weight="bold"), text_color=_MUTED,
        ).pack(anchor="w", padx=20, pady=(14, 2))
        ctk.CTkLabel(
            body,
            text="Long documentaries use Gemini for the creative plan and Groq for reviews and repairs, so both free allowances are used. "
                 "Without a Groq key everything runs on Gemini.",
            font=ctk.CTkFont(size=12), text_color=_MUTED, wraplength=410, justify="left",
        ).pack(anchor="w", padx=20)
        sw_row = ctk.CTkFrame(body, fg_color="transparent")
        sw_row.pack(fill="x", padx=20, pady=(6, 0))
        ctk.CTkCheckBox(sw_row, text="Use Gemini", variable=self.gemini_enabled_var).pack(side="left", padx=(0, 18))
        ctk.CTkCheckBox(sw_row, text="Use Groq", variable=self.groq_enabled_var).pack(side="left")
        ctk.CTkLabel(body, text="Groq API key (starts with gsk_)", font=ctk.CTkFont(size=11), text_color=_MUTED).pack(anchor="w", padx=20, pady=(8, 0))
        groq_entry = ctk.CTkEntry(body, textvariable=self.groq_key_var, show="•", height=34, placeholder_text="Groq API key")
        groq_entry.pack(fill="x", padx=20, pady=(2, 0))
        gemini_entries.append(groq_entry)               # "Show keys" reveals it too
        ctk.CTkLabel(
            body, text="Models for each job (leave empty for the defaults; names can change as providers change theirs):",
            font=ctk.CTkFont(size=12), text_color=_MUTED, wraplength=410, justify="left",
        ).pack(anchor="w", padx=20, pady=(8, 0))
        model_hints = (("gemini_director", "Gemini model for the plan (Director)"), ("gemini_second", "Second Gemini model (used when the first is out of quota)"),
                       ("gemini_critic", "Gemini model for reviews/repairs (only if Groq cannot)"), ("groq_director", "Groq model as Director fallback"),
                       ("groq_critic", "Groq model for the Critic"), ("groq_repair", "Groq model for Repairs"))
        for key, hint in model_hints:
            # a visible label, not only a placeholder: once a box has text its hint is gone, and these sit right under the Groq key box
            ctk.CTkLabel(body, text=hint + " (model name, not a key)", font=ctk.CTkFont(size=11), text_color=_MUTED).pack(anchor="w", padx=20, pady=(6, 0))
            ctk.CTkEntry(body, textvariable=self.ai_model_vars[key], height=30, placeholder_text="empty = default").pack(fill="x", padx=20, pady=(2, 0))
        ai_results = ctk.CTkTextbox(body, height=120, wrap="word", font=ctk.CTkFont(size=12))
        ai_results.insert("1.0", "Press Test keys to check each key with one tiny request.")
        ai_results.configure(state="disabled")

        def run_key_test() -> None:
            test_btn.configure(state="disabled", text="Testing…")

            def show(text: str) -> None:
                try:
                    ai_results.configure(state="normal"); ai_results.delete("1.0", "end"); ai_results.insert("1.0", text); ai_results.configure(state="disabled")
                    test_btn.configure(state="normal", text="Test keys")
                except Exception:
                    pass

            def worker() -> None:
                try:
                    from ai_router.config import model_settings
                    from ai_router.providers import GeminiProvider, GroqProvider
                    from visual_director.llm import DEFAULT_GEMINI_MODEL

                    st = self._ai_settings()
                    m = model_settings(st)
                    rows = []
                    if st.get("gemini_enabled", True):
                        rows += [("Gemini", r) for r in GeminiProvider(st).test(m["gemini_director"] or os.environ.get("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL)]
                    if st.get("groq_enabled", True) and st.get("groq_api_key"):
                        rows += [("Groq", r) for r in GroqProvider(st["groq_api_key"]).test(m["groq_critic"])]
                    lines = [f"{p} {r['alias']}: {r['state']} · {r['model']} · {r['latency_ms']} ms · {r['tested']}" + (f" · {r['summary']}" if r["state"] != "READY" else "") for p, r in rows]
                    seen = {}
                    vals = [self.gemini_key_var.get().strip()] + [v.get().strip() for v in self.gemini_backup_vars]
                    if len([v for v in vals if v]) != len(set(v for v in vals if v)):
                        lines.append("Some Gemini keys are the same key: they add no extra capacity.")
                    lines.append("Keys from the same Google project share one quota, so only keys from different projects add capacity.")
                    text = "\n".join(lines) if rows else "No key is set up (or the provider is switched off)."
                except Exception as exc:
                    text = f"The test could not run: {exc}"
                self.after(0, lambda: show(text))

            threading.Thread(target=worker, daemon=True).start()

        test_btn = _make_button(body, "Test keys", run_key_test)  # shared secondary style: readable in both themes
        test_btn.pack(anchor="w", padx=20, pady=(8, 4))
        ai_results.pack(fill="x", padx=20, pady=(0, 4))

        def save_gemini():
            from ai_router.config import looks_like_key

            wrong = [hint for key, hint in model_hints if looks_like_key(self.ai_model_vars[key].get())]
            if wrong:
                messagebox.showerror("Save AI Settings", "These model boxes hold an API key, not a model name:\n\n- " + "\n- ".join(wrong)
                                     + "\n\nPut keys in the key boxes above (the Groq key goes in \"Groq API key\") and leave a model box empty for its default.")
                return
            self._settings["gemini_api_key"] = self.gemini_key_var.get().strip()
            for n, var in enumerate(self.gemini_backup_vars, 1):
                self._settings[f"gemini_api_key_{n}"] = var.get().strip()
            self._settings["groq_api_key"] = self.groq_key_var.get().strip()
            self._settings["gemini_enabled"] = bool(self.gemini_enabled_var.get())
            self._settings["groq_enabled"] = bool(self.groq_enabled_var.get())
            self._settings["ai_models"] = {k: v.get().strip() for k, v in self.ai_model_vars.items() if v.get().strip()}
            save_settings(self._settings)
            self._refresh_gemini_status()
            self._notify_saved("AI provider settings saved", button=gemini_save_btn)

        gemini_save_btn = _make_button(body, "Save AI Settings", save_gemini, variant="primary")
        gemini_save_btn.pack(anchor="w", padx=20, pady=(10, 16))

        body = tab_bodies["General"]
        ctk.CTkLabel(
            body, text="CAPTIONS & NARRATION TIMING", font=ctk.CTkFont(size=11, weight="bold"), text_color=_MUTED,
        ).pack(anchor="w", padx=20, pady=(16, 4))
        out_row = ctk.CTkFrame(body, fg_color="transparent")
        out_row.pack(fill="x", padx=20, pady=(0, 8))
        ctk.CTkLabel(out_row, text="Timing model", font=ctk.CTkFont(size=12), text_color=_TEXT).pack(side="left")
        ctk.CTkOptionMenu(
            out_row, variable=self.model_var,
            values=["tiny", "base", "small", "medium", "large-v3"],
            width=130, 
        ).pack(side="left", padx=10)

        cap_row = ctk.CTkFrame(body, fg_color="transparent")
        cap_row.pack(fill="x", padx=20, pady=(2, 8))
        ctk.CTkSwitch(
            cap_row, text="Captions", variable=self.captions_var,
            onvalue=True, offvalue=False, 
            font=ctk.CTkFont(size=12),
        ).pack(side="left")
        ctk.CTkSegmentedButton(
            cap_row, values=["Classic", "PakMap"], variable=self.caption_style_var, font=ctk.CTkFont(size=11),
        ).pack(side="left", padx=(12, 0))
        ctk.CTkLabel(
            body,
            text="The timing model (Whisper) lines the narration up with the scenes: larger models are more accurate "
                 "and slower; an alignment is reused until the narration changes. Both choices are remembered. "
                 "Text styles, graphics, Ken Burns zoom, transitions, sound effects and ambience are on the "
                 "Audio & Effects page.",
            font=ctk.CTkFont(size=11), text_color=_MUTED, wraplength=410, justify="left",
        ).pack(anchor="w", padx=20, pady=(0, 12))
        try:  # Weather's switch and NWS contact (app-wide); nothing is shown if the Weather files are missing
            from weather.app_section import build_settings as _weather_settings

            _weather_settings(self, body, save_settings)
        except Exception as exc:
            print(f"[WEATHER] Settings section not shown: {exc!r}")

        # ── Video quality — saved with the open project (ProjectWorkspace.quality_settings), not app-wide.
        body = tab_bodies["This project"]
        ctk.CTkLabel(
            body, text="VIDEO QUALITY", font=ctk.CTkFont(size=11, weight="bold"), text_color=_MUTED,
        ).pack(anchor="w", padx=20, pady=(16, 4))
        quality = self._workspace.quality_settings() if self._workspace is not None else {}
        uhd_var = ctk.BooleanVar(value=bool(quality.get("uhd_footage")))

        def _toggle_uhd() -> None:
            if self._workspace is None:
                return
            self._workspace.set_quality_settings(uhd_footage=uhd_var.get())
            if self._asset_manager is not None:
                self._apply_footage_quality(self._asset_manager)

        uhd_switch = ctk.CTkSwitch(
            body, text="Accept Ultra HD (4K) footage", variable=uhd_var,
            onvalue=True, offvalue=False, command=_toggle_uhd, font=ctk.CTkFont(size=12),
        )
        uhd_switch.pack(anchor="w", padx=20, pady=(2, 2))
        ctk.CTkLabel(
            body,
            text="Stock clips download in 4K when the site has them (up to 1 GB each). If a 4K file is too big or fails, "
                 "the same clip's 1080p file is used. Downloads are bigger and slower. Scenes already saved are kept.",
            font=ctk.CTkFont(size=11), text_color=_MUTED, wraplength=410, justify="left",
        ).pack(anchor="w", padx=20, pady=(0, 6))
        export_var = ctk.BooleanVar(value=bool(quality.get("export_4k")))

        def _toggle_export() -> None:
            if self._workspace is not None:
                self._workspace.set_quality_settings(export_4k=export_var.get())

        export_switch = ctk.CTkSwitch(
            body, text="Export in 4K", variable=export_var,
            onvalue=True, offvalue=False, command=_toggle_export, font=ctk.CTkFont(size=12),
        )
        export_switch.pack(anchor="w", padx=20, pady=(2, 2))
        ctk.CTkLabel(
            body,
            text="Videos render at 3840x2160 with the same layout as 1080p (every style). Renders take about 3-4x longer "
                 "and files are about 3-4x bigger.",
            font=ctk.CTkFont(size=11), text_color=_MUTED, wraplength=410, justify="left",
        ).pack(anchor="w", padx=20, pady=(0, 6))
        if self._workspace is None:
            uhd_switch.configure(state="disabled")
            export_switch.configure(state="disabled")
            ctk.CTkLabel(
                body, text="Open a project to change these.", font=ctk.CTkFont(size=11), text_color=_MUTED,
            ).pack(anchor="w", padx=20, pady=(0, 6))
        ctk.CTkFrame(body, fg_color="transparent", height=6).pack()

        ctk.CTkFrame(body, fg_color=_BORDER, height=1).pack(fill="x", padx=20)

        # ── Cache & Storage — thin UI over cache_manager.py's existing,
        # already-project-scoped helpers (downloaded_assets/preview_engine).
        # No new cache system: this only exposes size + clear controls.
        ctk.CTkLabel(
            body, text="CACHE & STORAGE", font=ctk.CTkFont(size=11, weight="bold"), text_color=_MUTED,
        ).pack(anchor="w", padx=20, pady=(16, 4))

        cache_size_var = ctk.StringVar(value="Current Project Cache: —")

        def _refresh_cache_size_label() -> None:
            # project_cache_bytes() recursively walks+stats flow/youtube/stock/
            # tmp/proxy dirs (cache_manager._dir_size uses Path.rglob("*")) —
            # on Windows, with many accumulated flow/runs/* folders, this was
            # measured taking tens of seconds synchronously on Settings open
            # (no threading wrapper here previously). Backgrounded like every
            # other disk-scan in this app; result unchanged, just non-blocking.
            if self._workspace is None:
                cache_size_var.set("Current Project Cache: no active project")
                return
            ws = self._workspace
            cache_size_var.set("Current Project Cache: calculating…")

            def worker(ws=ws):
                try:
                    import cache_manager as _cm

                    size = _cm.project_cache_bytes(ws)
                    text = f"Current Project Cache: {_cm.format_bytes(size)}"
                except Exception:
                    text = "Current Project Cache: unavailable"
                self.after(0, lambda t=text: cache_size_var.set(t))

            threading.Thread(target=worker, daemon=True).start()

        _refresh_cache_size_label()
        ctk.CTkLabel(
            body, textvariable=cache_size_var, font=ctk.CTkFont(size=12), text_color=_TEXT,
        ).pack(anchor="w", padx=20, pady=(0, 8))

        def _cache_btn(parent, text, command, *, danger: bool = False):
            return _make_button(parent, text, command, variant="danger" if danger else "secondary")

        def _cache_busy() -> bool:
            """Temporary and preview files may be in use by a running generation or render: deleting them
            mid-run would break it, so wait (nothing is deleted)."""
            run_flags = getattr(self, "_RUN_FLAGS", ("_running", "_overscaled_running", "_hybrid_running", "_starmap_running",
                                                     "_pakmap_running", "_weather_running", "_whatif_running"))
            if not any(getattr(self, f, False) for f in run_flags):
                return False
            messagebox.showinfo(
                "Cache & Storage",
                "A generation or render is running and may be using these files right now.\n\n"
                "Nothing was deleted. Clear the cache when it has finished.",
            )
            return True

        def _clear_temp_cache() -> None:
            if not self._require_workspace("clear temporary cache"):
                return
            if _cache_busy():
                return
            import cache_manager as _cm

            freed = _cm.clear_temp_cache(self._workspace)
            messagebox.showinfo("Temporary cache cleared", f"Freed {_cm.format_bytes(freed)}.")
            _refresh_cache_size_label()

        def _clear_preview_cache() -> None:
            if not self._require_workspace("clear preview/proxy cache"):
                return
            if _cache_busy():
                return
            import cache_manager as _cm

            freed = _cm.clear_preview_cache(self._workspace)
            messagebox.showinfo("Preview/proxy cache cleared", f"Freed {_cm.format_bytes(freed)}.")
            _refresh_cache_size_label()

        def _clear_generated_cache() -> None:
            # Reuses the EXISTING downloaded-assets cleanup entry point
            # verbatim (same confirmation dialog, same manifest/QA/asset-
            # manager bookkeeping) rather than a second code path.
            self._on_cleanup_downloaded_assets()
            _refresh_cache_size_label()

        def _clear_all_cache() -> None:
            if _cache_busy():
                return
            if not messagebox.askyesno(
                "Clear All Cache",
                "This clears temporary, preview/proxy, and generated-asset "
                "cache for EVERY project.\n\n"
                "Scripts, CSVs, narration, final renders, and project files "
                "are never touched.\n\nContinue?",
            ):
                return
            import cache_manager as _cm

            result = _cm.clear_all_cache()
            msg = (
                f"Cleared cache for {result.projects_scanned} project(s), "
                f"freed {_cm.format_bytes(result.bytes_freed)}."
            )
            if result.failures:
                msg += f"\n\n{len(result.failures)} project(s) had errors (see logs)."
            messagebox.showinfo("Clear All Cache", msg)
            _refresh_cache_size_label()
            self._refresh_cleanup_button()

        cache_row1 = ctk.CTkFrame(body, fg_color="transparent")
        cache_row1.pack(fill="x", padx=20, pady=(0, 4))
        _cache_btn(cache_row1, "Clear Temporary Cache", _clear_temp_cache).pack(side="left", padx=(0, 8))
        _cache_btn(cache_row1, "Clear Preview/Proxy Cache", _clear_preview_cache).pack(side="left")

        cache_row2 = ctk.CTkFrame(body, fg_color="transparent")
        cache_row2.pack(fill="x", padx=20, pady=(0, 16))
        _cache_btn(cache_row2, "Clear Generated Asset Cache", _clear_generated_cache).pack(side="left", padx=(0, 8))
        _cache_btn(cache_row2, "Clear All Cache", _clear_all_cache, danger=True).pack(side="left")

        ctk.CTkFrame(body, fg_color=_BORDER, height=1).pack(fill="x", padx=20)

        self._build_production_panel(tab_bodies["This project"])

        # ── Flow Settings — Image + Video (exact options flow-engine supports) ──
        body = tab_bodies["Flow"]
        ctk.CTkLabel(
            body, text="FLOW SETTINGS", font=ctk.CTkFont(size=11, weight="bold"), text_color=_MUTED,
        ).pack(anchor="w", padx=20, pady=(16, 8))

        def _option_row(parent, label_text, var, options, on_change=None):
            """options: list[(value, label)]. The OptionMenu shows/edits labels;
            `var` (the real backing StringVar, e.g. holding "BELUGA") is updated
            via `command` whenever the user picks a different label. Optional
            `on_change` runs after the value is set (used to auto-persist)."""
            row = ctk.CTkFrame(parent, fg_color="transparent")
            row.pack(fill="x", pady=3)
            ctk.CTkLabel(
                row, text=label_text, font=ctk.CTkFont(size=12), text_color=_TEXT, width=110, anchor="w",
            ).pack(side="left")
            labels = [label for _, label in options]
            current_label = next((lbl for val, lbl in options if val == var.get()), labels[0])
            display = ctk.StringVar(value=current_label)

            def on_choice(chosen, o=options, v=var, cb=on_change):
                v.set(next((val for val, lbl in o if lbl == chosen), o[0][0]))
                if cb is not None:
                    cb()

            ctk.CTkOptionMenu(
                row, variable=display, values=labels, command=on_choice,
                width=200, 
            ).pack(side="left")

        image_card = ctk.CTkFrame(body, fg_color=_CARD, corner_radius=10, border_width=1, border_color=_BORDER)
        image_card.pack(fill="x", padx=20, pady=(0, 8))
        ctk.CTkLabel(
            image_card, text="Image", font=ctk.CTkFont(size=11, weight="bold"), text_color=_TEXT,
        ).pack(anchor="w", padx=12, pady=(10, 2))

        def persist_image_flow_settings(silent=True):
            self._settings["flow_settings"] = self._current_image_flow_settings()
            save_settings(self._settings)
            if not silent:
                messagebox.showinfo(
                    "Saved",
                    "Flow image settings saved. They apply to newly generated scenes.",
                )

        _option_row(
            image_card, "Model", self.flow_image_model_var, FLOW_IMAGE_MODELS,
            on_change=persist_image_flow_settings,
        )
        _option_row(
            image_card, "Dimension", self.flow_image_aspect_var, FLOW_IMAGE_ASPECT_RATIOS,
            on_change=persist_image_flow_settings,
        )
        ctk.CTkFrame(image_card, fg_color="transparent", height=6).pack()
        ctk.CTkLabel(
            body,
            text="Image model & dimension save automatically when you change them.",
            font=ctk.CTkFont(size=11), text_color=_MUTED,
        ).pack(anchor="w", padx=20, pady=(0, 8))

        ui_mode_var = ctk.BooleanVar(value=self._flow_ui_mode_on())

        def _toggle_ui_mode() -> None:
            self._settings["flow_ui_mode"] = bool(ui_mode_var.get())
            save_settings(self._settings)

        ctk.CTkSwitch(
            body, text="Flow UI mode (images & videos)", variable=ui_mode_var,
            onvalue=True, offvalue=False, command=_toggle_ui_mode, font=ctk.CTkFont(size=12),
        ).pack(anchor="w", padx=20, pady=(2, 2))
        ctk.CTkLabel(
            body,
            text="Default on. Uses Flow's real Generate button instead of the private API. Needed when Google refuses "
                 "automated requests (unusual activity). Applies to every project for both images and videos.",
            font=ctk.CTkFont(size=11), text_color=_MUTED, wraplength=410, justify="left",
        ).pack(anchor="w", padx=20, pady=(0, 10))

        agent_var = ctk.BooleanVar(value=self._flow_agent_images_on())

        def _toggle_agent() -> None:
            # App-wide and saved at once: it stays on for every project until switched off.
            self._settings["flow_agent_images"] = bool(agent_var.get())
            save_settings(self._settings)

        ctk.CTkSwitch(
            body, text="Fast Flow images (agent mode)", variable=agent_var,
            onvalue=True, offvalue=False, command=_toggle_agent, font=ctk.CTkFont(size=12),
        ).pack(anchor="w", padx=20, pady=(2, 2))
        ctk.CTkLabel(
            body,
            text="Pastes up to 24 scene prompts into Flow's Agent panel in one go (UI Agent), much faster than one at a "
                 "time. On by default and uses every signed-in Flow account. Scenes the agent can't make use single "
                 "Generate (Flow UI mode). Applies to every project and is remembered. "
                 "When both are on, agent wins for images; videos still use UI mode.",
            font=ctk.CTkFont(size=11), text_color=_MUTED, wraplength=410, justify="left",
        ).pack(anchor="w", padx=20, pady=(0, 16))

        ctk.CTkFrame(body, fg_color=_BORDER, height=1).pack(fill="x", padx=20)

        ctk.CTkLabel(
            body, text="AI / FLOW ACCOUNTS", font=ctk.CTkFont(size=11, weight="bold"), text_color=_MUTED,
        ).pack(anchor="w", padx=20, pady=(16, 4))
        ctk.CTkLabel(
            body,
            text="Used for scenes with an AI prompt. Each account gets its own browser "
                 "profile. Chrome count matches prompts (1 for a single scene); batches "
                 "of 15+ prompts split across all signed-in accounts.",
            font=ctk.CTkFont(size=11), text_color=_MUTED, wraplength=410, justify="left",
        ).pack(anchor="w", padx=20)

        # Plain (non-scrolling) frame — it sits inside `body`, which already scrolls;
        # nesting a second CTkScrollableFrame here causes unreliable mouse-wheel/
        # sizing behavior in CustomTkinter, so account rows just stack naturally.
        accounts_list = ctk.CTkFrame(body, fg_color=_CARD)
        accounts_list.pack(fill="x", padx=20, pady=(8, 8))
        status_var = ctk.StringVar(value="Not connected")
        ctk.CTkLabel(body, textvariable=status_var, font=ctk.CTkFont(size=11), text_color=_MUTED).pack(
            anchor="w", padx=20
        )

        # Theme status tokens, so the dots match the rest of the app in light and dark mode.
        WORKER_DOT = {
            "idle": _QUEUED, "ready": _SUCCESS, "preparing": _WARNING,
            "running": _PROCESSING, "waiting": _PROCESSING, "done": _SUCCESS,
            "login": _WARNING, "checking": _WARNING, "error": _DANGER,
        }

        # Rebuild video-profile cards only when the set of account IDs changes —
        # every Flow STATE ping used to destroy Model/Duration dropdowns and
        # snap Fast↔Lite back to the last saved value mid-edit.
        _profiles_account_ids: list | None = [None]

        def render_accounts(accounts):
            # The FlowClient STATE subscription below outlives this window (it's
            # only torn down on <Destroy>, and a message can already be in
            # flight via self.after() when the user closes Settings) — without
            # this guard, redrawing into a destroyed CTkToplevel's widgets
            # raises "bad window path name".
            if not win.winfo_exists():
                return
            self._known_flow_accounts = accounts
            account_ids = tuple(a.get("id") for a in accounts)
            if account_ids != _profiles_account_ids[0]:
                _profiles_account_ids[0] = account_ids
                render_profiles()
            for c in accounts_list.winfo_children():
                c.destroy()
            if not accounts:
                ctk.CTkLabel(
                    accounts_list, text="No accounts yet — click \"+ Add Google Account\" below.",
                    text_color=_MUTED, font=ctk.CTkFont(size=11),
                ).pack(anchor="w", padx=8, pady=8)
                return
            # Two profiles signed into one Gmail share its quota (the second adds no capacity): say so on those rows.
            gmail_owners: dict = {}
            for a in accounts:
                if a.get("email"):
                    gmail_owners.setdefault(str(a["email"]).lower(), []).append(a.get("label", "?"))
            for a in accounts:
                row = ctk.CTkFrame(accounts_list, fg_color="transparent")
                row.pack(fill="x", pady=3, padx=4)

                signed_in = bool(a.get("authenticated"))
                progress = a.get("progress") or {}
                worker_status = str(progress.get("status") or ("idle" if signed_in else "login")).lower()
                dot_color = WORKER_DOT.get(worker_status, _MUTED)
                scene_hint = ""
                idx = progress.get("index")
                if idx is not None and worker_status in ("running", "waiting"):
                    scene_hint = f"  ·  scene {int(idx) + 1:03d}"

                ctk.CTkLabel(row, text="●", text_color=dot_color, font=ctk.CTkFont(size=13)).pack(
                    side="left", padx=(4, 4)
                )
                # Buttons are packed before the text so a long address is cut short instead of pushing them off the row.
                # Same row actions as the Flow desktop HUD: signed-in → Refresh + Remove;
                # signed-out → Sign in + Remove (Refresh re-checks that Chrome profile's session).
                ctk.CTkButton(
                    row, text="Remove", width=64, height=22, font=ctk.CTkFont(size=10),
                    fg_color="transparent", border_width=1, border_color=_BORDER,
                    text_color=_DANGER, hover_color=_DANGER_BG,
                    command=lambda aid=a["id"]: connect_and(lambda c: c.delete_account(aid)),
                ).pack(side="right", padx=(4, 4))
                if signed_in:
                    ctk.CTkButton(
                        row, text="Refresh", width=70, height=22, font=ctk.CTkFont(size=10),
                        fg_color="transparent", border_width=1, border_color=_BORDER,
                        text_color=_TEXT, hover_color=_CARD_HOVER,
                        command=lambda aid=a["id"]: connect_and(lambda c: c.refresh(aid)),
                    ).pack(side="right", padx=4)
                else:
                    ctk.CTkButton(
                        row, text="Sign in", width=70, height=22, font=ctk.CTkFont(size=10),
                        fg_color=_ACCENT, hover_color=_ACCENT_HOV, text_color=_ACCENT_DARK,
                        command=lambda aid=a["id"]: connect_and(lambda c: c.login(aid)),
                    ).pack(side="right", padx=4)

                label = a.get("label", "?")
                detail = progress.get("message") or ("Signed in" if signed_in else "Not signed in")
                email = str(a.get("email") or "")
                ctk.CTkLabel(
                    row, text=f"{label}", font=ctk.CTkFont(size=12, weight="bold"), text_color=_TEXT, anchor="w",
                ).pack(side="left")
                if email:
                    # signed out: the last Gmail this profile used, so you know which address to sign back in with
                    ctk.CTkLabel(
                        row, text=f"  ·  {email}" if signed_in else f"  ·  was {email}", font=ctk.CTkFont(size=12),
                        text_color=_TEXT if signed_in else _MUTED, anchor="w",
                    ).pack(side="left")
                ctk.CTkLabel(
                    row, text=f"  {detail}{scene_hint}", font=ctk.CTkFont(size=11), text_color=_MUTED, anchor="w",
                ).pack(side="left")
                others = [n for n in gmail_owners.get(email.lower(), []) if n != label] if email else []
                if others:
                    ctk.CTkLabel(
                        row, text=f"  ⚠ same Gmail as {', '.join(others)}", font=ctk.CTkFont(size=11),
                        text_color=_WARNING, anchor="w",
                    ).pack(side="left")

        _state_unsubscribers: list = []
        _state_subscribed = [False]

        def _on_settings_closed(event):
            if event.widget is not win:
                return  # <Destroy> also fires for every child widget; only act once
            for unsub in _state_unsubscribers:
                try:
                    unsub()
                except Exception:
                    pass
            _state_unsubscribers.clear()
            _state_subscribed[0] = False

        win.bind("<Destroy>", _on_settings_closed, add="+")  # without add="+" this replaced the remember-tab handler

        def connect_and(fn):
            def worker():
                try:
                    client = self._get_flow_engine_manager().ensure_running()
                    fn(client)

                    # One STATE subscription per Settings window. Adding another on
                    # every Sign in / Add Account used to redraw the panel N times
                    # per engine ping (and wipe unsaved model picks).
                    if not _state_subscribed[0]:
                        def on_state(msg):
                            if msg.get("type") == "STATE":
                                accounts = msg.get("accounts", [])
                                self.after(
                                    0,
                                    lambda a=accounts: (
                                        status_var.set("Connected"),
                                        render_accounts(a),
                                    ),
                                )

                        _state_unsubscribers.append(client.subscribe(on_state))
                        _state_subscribed[0] = True

                    state = client.get_state()
                    self.after(
                        0,
                        lambda: (
                            status_var.set("Connected"),
                            render_accounts(state.get("accounts", [])),
                        ),
                    )
                except Exception as exc:
                    # Capture the message as a plain string now — `exc` itself is
                    # auto-deleted by Python when this except block exits, so the
                    # lambda below (which runs later, via self.after) would otherwise
                    # raise NameError instead of showing the real error.
                    error_msg = str(exc)
                    self.after(0, lambda m=error_msg: status_var.set(f"Error: {m}"))

            threading.Thread(target=worker, daemon=True).start()

        btn_row = ctk.CTkFrame(body, fg_color="transparent")
        btn_row.pack(fill="x", padx=20, pady=(0, 20))
        _make_button(
            btn_row, "+ Add Google Account",
            lambda: connect_and(
                lambda c: c.add_account(f"Account {len(c.get_state().get('accounts', [])) + 1}")
            ),
            variant="primary",
        ).pack(side="left")
        # Same name as the top bar's button for the same action ("Close browsers").
        _close_btn = _make_button(btn_row, "Close browsers", self._close_flow_instances, width=130)
        _close_btn.pack(side="left", padx=(8, 0))
        try:
            from ui.tooltip import attach as _attach_tip

            _attach_tip(_close_btn, "Close every Flow Chrome window left open by generation or sign-in")
        except Exception:
            pass

        ctk.CTkFrame(body, fg_color=_BORDER, height=1).pack(fill="x", padx=20)

        # ── Flow Video Profiles — each bundles its own account pool + model/
        # dimension/duration, since video is a separate Flow workflow from image
        # (see providers/flow/provider.py, media_kind="video") and every video
        # scene in a run uses the one selected/default profile (§7/§9). ──────────
        ctk.CTkLabel(
            body, text="FLOW VIDEO PROFILES", font=ctk.CTkFont(size=11, weight="bold"), text_color=_MUTED,
        ).pack(anchor="w", padx=20, pady=(16, 4))
        ctk.CTkLabel(
            body,
            text="Used for scenes with a video prompt. Each profile has its own "
                 "accounts, model, dimension, and duration — the default profile "
                 "drives every AI VIDEO scene in a run.",
            font=ctk.CTkFont(size=11), text_color=_MUTED, wraplength=410, justify="left",
        ).pack(anchor="w", padx=20)

        profiles_list = ctk.CTkFrame(body, fg_color="transparent")
        profiles_list.pack(fill="x", padx=20, pady=(8, 4))

        def set_default_profile(pid):
            self._settings["default_video_profile_id"] = pid
            save_settings(self._settings)
            render_profiles()

        def delete_profile(pid):
            profs = [p for p in self._get_video_profiles() if p["id"] != pid]
            if not profs:
                return
            if self._settings.get("default_video_profile_id") == pid:
                self._settings["default_video_profile_id"] = profs[0]["id"]
            self._save_video_profiles(profs)
            render_profiles()

        def save_profile(pid, name_var, model_var, aspect_var, duration_var, resolution_var, *, silent=False):
            for p in self._get_video_profiles():
                if p["id"] == pid:
                    p["name"] = name_var.get().strip() or p["name"]
                    p["model"] = model_var.get()
                    p["aspectRatio"] = aspect_var.get()
                    try:
                        p["duration"] = int(duration_var.get())
                    except (TypeError, ValueError):
                        p["duration"] = int(p.get("duration", 8))
                    p["resolution"] = resolution_var.get()
            self._save_video_profiles(self._get_video_profiles())
            if not silent:
                messagebox.showinfo("Saved", "Video profile saved.")

        def toggle_account(pid, aid, var):
            for p in self._get_video_profiles():
                if p["id"] == pid:
                    ids = set(p.get("account_ids") or [])
                    ids.add(aid) if var.get() else ids.discard(aid)
                    p["account_ids"] = sorted(ids)
                    p["account_ids_explicit"] = True
            self._save_video_profiles(self._get_video_profiles())

        def render_profiles():
            if not win.winfo_exists():
                return
            for c in profiles_list.winfo_children():
                c.destroy()
            profiles = self._get_video_profiles()
            default_id = self._settings.get("default_video_profile_id") or profiles[0]["id"]

            for profile in profiles:
                card = ctk.CTkFrame(profiles_list, fg_color=_CARD, corner_radius=10, border_width=1, border_color=_BORDER)
                card.pack(fill="x", pady=(0, 8))

                header = ctk.CTkFrame(card, fg_color="transparent")
                header.pack(fill="x", padx=12, pady=(10, 2))
                name_var = ctk.StringVar(value=profile.get("name", "Profile"))
                ctk.CTkEntry(
                    header, textvariable=name_var, height=26, width=140,
                ).pack(side="left")
                is_default = profile["id"] == default_id
                if is_default:
                    ctk.CTkLabel(
                        header, text="Default", font=ctk.CTkFont(size=10, weight="bold"), text_color=_ACCENT_TEXT,
                    ).pack(side="left", padx=8)
                else:
                    ctk.CTkButton(
                        header, text="Set Default", width=90, height=24, font=ctk.CTkFont(size=10),
                        fg_color="transparent", border_width=1, border_color=_BORDER, text_color=_TEXT,
                        hover_color=_ACCENT_SEL, command=lambda pid=profile["id"]: set_default_profile(pid),
                    ).pack(side="left", padx=8)
                if len(profiles) > 1:
                    ctk.CTkButton(
                        header, text="Delete", width=64, height=24, font=ctk.CTkFont(size=10),
                        fg_color="transparent", border_width=1, border_color=_BORDER,
                        text_color=_DANGER, hover_color=_DANGER_BG,
                        command=lambda pid=profile["id"]: delete_profile(pid),
                    ).pack(side="right")

                model_var = ctk.StringVar(value=profile.get("model", FLOW_VIDEO_MODELS[2][0]))
                aspect_var = ctk.StringVar(value=profile.get("aspectRatio", FLOW_IMAGE_ASPECT_RATIOS[0][0]))
                duration_var = ctk.StringVar(value=str(profile.get("duration", 8)))
                resolution_var = ctk.StringVar(value=profile.get("resolution", FLOW_VIDEO_RESOLUTIONS[0][0]))

                def _autosave_profile(
                    pid=profile["id"], nv=name_var, mv=model_var, av=aspect_var, dv=duration_var, rv=resolution_var,
                ):
                    save_profile(pid, nv, mv, av, dv, rv, silent=True)

                _option_row(card, "Model", model_var, FLOW_VIDEO_MODELS, on_change=_autosave_profile)
                _option_row(card, "Dimension", aspect_var, FLOW_IMAGE_ASPECT_RATIOS, on_change=_autosave_profile)
                _option_row(
                    card, "Duration", duration_var,
                    [(str(v), lbl) for v, lbl in FLOW_VIDEO_DURATIONS],
                    on_change=_autosave_profile,
                )
                _option_row(
                    card, "Resolution", resolution_var, FLOW_VIDEO_RESOLUTIONS,
                    on_change=_autosave_profile,
                )
                ctk.CTkLabel(
                    card, text="Duration/resolution only apply to Omni 1.1 Flash — Veo models generate at a fixed length.",
                    font=ctk.CTkFont(size=10), text_color=_MUTED,
                ).pack(anchor="w", padx=12, pady=(0, 2))

                ctk.CTkLabel(
                    card, text="Accounts", font=ctk.CTkFont(size=11, weight="bold"), text_color=_TEXT,
                ).pack(anchor="w", padx=12, pady=(8, 2))
                assigned = set(profile.get("account_ids") or [])
                if not self._known_flow_accounts:
                    ctk.CTkLabel(
                        card, text="No accounts yet — add one above.",
                        font=ctk.CTkFont(size=11), text_color=_MUTED,
                    ).pack(anchor="w", padx=12, pady=(0, 8))
                else:
                    for acc in self._known_flow_accounts:
                        cb_var = ctk.BooleanVar(value=acc["id"] in assigned)
                        ctk.CTkCheckBox(
                            card, text=acc.get("label", "?"), variable=cb_var,
                            command=lambda pid=profile["id"], aid=acc["id"], v=cb_var: toggle_account(pid, aid, v),
                            font=ctk.CTkFont(size=11), 
                        ).pack(anchor="w", padx=12, pady=1)

                ctk.CTkLabel(
                    card,
                    text="Model / dimension / duration save when changed. Use Save Profile for the name.",
                    font=ctk.CTkFont(size=10), text_color=_MUTED,
                ).pack(anchor="w", padx=12, pady=(6, 0))
                _make_button(
                    card, "Save Profile",
                    lambda pid=profile["id"], nv=name_var, mv=model_var, av=aspect_var, dv=duration_var, rv=resolution_var: (
                        save_profile(pid, nv, mv, av, dv, rv)
                    ),
                    variant="primary", size="sm",
                ).pack(anchor="w", padx=12, pady=(8, 10))

        def add_profile():
            import uuid as _uuid

            profs = self._get_video_profiles()
            profs.append({
                "id": _uuid.uuid4().hex[:8],
                "name": f"Profile {len(profs) + 1}",
                "account_ids": [],
                "model": FLOW_VIDEO_MODELS[2][0],
                "aspectRatio": FLOW_IMAGE_ASPECT_RATIOS[0][0],
                "duration": 8,
                "resolution": FLOW_VIDEO_RESOLUTIONS[0][0],
            })
            self._save_video_profiles(profs)
            render_profiles()

        _make_button(body, "+ Add Video Profile", add_profile, variant="primary").pack(anchor="w", padx=20, pady=(0, 20))

        render_profiles()

        # Auto-connect on open (best-effort — a missing Node/engine just shows the
        # status line below rather than an alarming popup, since most users opening
        # Settings just want to check/add a Pexels key and haven't touched Flow yet).
        connect_and(lambda c: None)

    # ---------- validation ----------

    def _validate(self, *, require_audio: bool = True) -> tuple[dict | None, str | None]:
        if self._workspace is None:
            return None, (
                "Create a New Project first.\n\n"
                "Each video is stored in its own folder under Downloads/Semantic YT Studio."
            )
        if ensure_ffmpeg_on_path() is None:
            return None, (
                "ffmpeg was not found.\n\n"
                "For development: put a binary at bin/ffmpeg (Mac) or "
                "bin/ffmpeg.exe (Windows), or install ffmpeg on your PATH.\n"
                "Packaged builds should already include ffmpeg — if you see "
                "this message, the install is incomplete."
            )

        csv_path = Path(self.csv_var.get().strip())
        audio_raw = self.audio_var.get().strip()
        audio_path = Path(audio_raw) if audio_raw else self._workspace.audio_path
        images_dir = Path(self.images_var.get().strip())
        self._workspace.ensure_dirs()
        self.images_var.set(str(self._workspace.assets_dir))
        images_dir = self._workspace.assets_dir
        output_path = self._workspace.next_final_path()
        self.output_var.set(str(output_path))
        bg_raw = self.bg_var.get().strip()
        bg_path = Path(bg_raw) if bg_raw else None

        if not self.csv_var.get().strip():
            if self._script_mode_is_ai():
                return None, (
                    "Analyze Script first so Gemini can create a visual plan.\n\n"
                    "Then review the scene table and click Generate Assets."
                )
            return None, "Please choose a script CSV file."
        if not csv_path.is_file():
            return None, f"Script CSV not found:\n{csv_path}"
        if not path_is_inside(csv_path, self._workspace.root):
            csv_path = self._workspace.copy_csv_in(csv_path)
            self.csv_var.set(str(csv_path))

        if require_audio:
            if not audio_raw:
                return None, (
                    "Import a voiceover audio file before Render Video.\n\n"
                    "You can Generate Assets before adding voiceover."
                )
            if not audio_path.is_file():
                return None, (
                    f"Voiceover audio not found:\n{audio_path}\n\n"
                    "Choose an audio file under Voiceover Audio.\n"
                    "Generate Assets does not need voiceover yet."
                )
            if not path_is_inside(audio_path, self._workspace.root):
                dest = self._workspace.audio_dir / audio_path.name
                self._workspace.ensure_dirs()
                if dest.resolve() != audio_path.resolve():
                    shutil.copy2(audio_path, dest)
                audio_path = dest
                self._set_active_voiceover(audio_path, source="imported")
            else:
                # Keep the locked active voiceover in sync with what we render.
                try:
                    self._workspace.set_active_voiceover(audio_path, source="imported")
                except OSError:
                    pass
                self._refresh_voiceover_active_label()
        else:
            # Assets-only: keep a project-owned destination path.
            # Whisper is not used in this mode.
            if not audio_raw:
                audio_path = self._workspace.audio_path
                self.audio_var.set(str(audio_path))
            elif audio_path.is_file() and not path_is_inside(audio_path, self._workspace.root):
                dest = self._workspace.audio_dir / audio_path.name
                self._workspace.ensure_dirs()
                if dest.resolve() != audio_path.resolve():
                    shutil.copy2(audio_path, dest)
                audio_path = dest
                self._set_active_voiceover(audio_path, source="imported")

        # Images/ is internal/automatic (see _sync_images_dir) — just make sure it
        # exists rather than asking the user to pick it.
        if not self.images_var.get().strip():
            self._sync_images_dir()
            images_dir = Path(self.images_var.get().strip())
        images_dir.mkdir(parents=True, exist_ok=True)

        if not self.output_var.get().strip():
            return None, "Please choose where to save the output MP4."
        if output_path.suffix.lower() != ".mp4":
            output_path = output_path.with_suffix(".mp4")
        writable_err = _output_not_writable_reason(output_path)
        if writable_err:
            return None, writable_err

        if bg_path is not None and not bg_path.is_file():
            return None, f"Background music not found:\n{bg_path}"

        try:
            with open(csv_path, newline="", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                if not reader.fieldnames:
                    return None, "CSV has no header row."
                missing_cols = [c for c in ("scene_number", "script_segment") if c not in reader.fieldnames]
                if missing_cols:
                    return None, (
                        "CSV is missing required column(s):\n"
                        + ", ".join(missing_cols)
                        + "\n\nExpected: scene_number, script_segment"
                    )
                rows = list(reader)
        except Exception as exc:
            return None, f"Could not read CSV:\n{exc}"

        if not rows:
            return None, "CSV has no data rows."

        empty_scenes = [
            i + 2 for i, r in enumerate(rows)
            if not str(r.get("scene_number", "")).strip()
            or not str(r.get("script_segment", "")).strip()
        ]
        if empty_scenes:
            preview = ", ".join(str(n) for n in empty_scenes[:8])
            more = "…" if len(empty_scenes) > 8 else ""
            return None, (
                "CSV has empty scene_number or script_segment on row(s): "
                f"{preview}{more}"
            )

        # Fail before transcription: route every scene (AI / stock / manual) and make
        # sure it's actually resolvable — either it has a prompt/stock query (resolved
        # during the run, before rendering) or an existing local file.
        n_scenes = len(rows)
        scene_rows = [SceneRow.from_csv_row(r) for r in rows]

        # Local Assets production mode is built around the folder, so it stays
        # required there. In AI / Cloud mode local_video rows are per scene: an
        # attached clip (Local clip) already covers its scene, and a scene with no
        # file yet becomes NEEDS ACTION when assets resolve — it must not stop
        # the Flow / stock scenes from generating. Render still refuses to start
        # until every scene is ready (summarize_assets → allow_render).
        if self._production_mode_is_local():
            if self._local_assets_dir() is None:
                return None, (
                    "Choose a Local Assets folder containing numbered files "
                    "(001.mp4 or 1_Realistic_….mp4, …).\n\n"
                    "Missing files become NEEDS ACTION in the Visual Plan — "
                    "the app will not fall back to Flow, Stock, or YouTube."
                )

        has_subfolders = any(
            p.is_dir() and not p.name.startswith(".")
            for p in images_dir.iterdir()
        )
        if not has_subfolders:
            routing_errors = SceneAssetRouter.validate(scene_rows, images_dir)
            if routing_errors:
                preview = "\n".join(f"  {e}" for e in routing_errors[:10])
                more = f"\n  …and {len(routing_errors) - 10} more" if len(routing_errors) > 10 else ""
                return None, "Some scene(s) can't be resolved:\n\n" + preview + more

        if any(s.wants_stock for s in scene_rows):
            key = self.pexels_key_var.get().strip() or os.environ.get("PEXELS_API_KEY", "")
            if not key:
                return None, (
                    "This CSV has scene(s) using 'stock' keywords, but no Pexels API "
                    "key is set.\n\nAdd one in Settings (⚙) before generating."
                )

        return {
            "csv_path": csv_path,
            "audio_path": audio_path,
            "images_dir": images_dir,
            "output_path": output_path,
            "bg_path": bg_path,
            "rows": rows,
            "model": self.model_var.get().strip() or "small",
            "captions": bool(self.captions_var.get()),
            "caption_style": self.caption_style(),
            "zoom": bool(self.zoom_var.get()),
            "zoom_amount": self.ken_burns_zoom_amount(),
            "smart_editing": self._render_smart_editing_settings(),
            "resolution": "3840x2160" if self._export_pixel_scale() == 2 else "1920x1080",
            "enoch_template": _enoch_template_active(self),
            "hybrid_style": self._normal_hybrid_style_on(),
        }, None

    # ---------- generate ----------

    def _on_generate(self) -> None:
        if not self._uhd_disk_ok():
            return
        busy = sorted(getattr(self, "_busy_scenes", set()) or ())
        if busy:            # a Retry / Alternative still fetching: Generate would fetch the same scene at the same time
            messagebox.showinfo("A scene is still being fetched",
                                f"Scene {', '.join(busy[:6])}{' …' if len(busy) > 6 else ''} is still being retried or replaced.\n\n"
                                "Generate once it shows READY (or Stop it), so the two never fetch the same scene at once.")
            return
        if self.generation_mode == "overscaled":
            self._run_overscaled_generation()
            return
        if self.generation_mode == "pakmap":
            self._run_pakmap_generation()
            return
        if self.generation_mode == "hybrid":
            self._run_hybrid_generation()
            return
        if self.generation_mode == "starmap":
            self._run_starmap_generation()
            return
        if self.generation_mode == "weather":
            self._run_weather_generation()
            return
        if self.generation_mode == "whatif":
            from whatif import app_section as _wi

            _wi.run_generation(self)
            return

        if self._running:
            self._on_cancel()
            return

        # Revoke / password-change must bite before Generate Assets or Render,
        # even if the app has been open since before access was removed.
        ok, err = self._revalidate_license()
        if not ok:
            self._force_logout(err or "Access revoked or password changed")
            return

        snap = self._qa_snapshot() if self._scene_rows else None
        audio_ok = bool(self.audio_var.get().strip()) and Path(self.audio_var.get().strip()).is_file()
        # Match the CTA: Generate Assets stops after visuals; Render Video continues.
        mode = "render" if (snap is not None and snap.allow_render and audio_ok) else "assets"

        config, err = self._validate(require_audio=(mode == "render"))
        if err:
            try:
                from learning.events import note_prerender_failure as _lrn
                _lrn(self, "normal", "generate_validation")
            except Exception:
                pass
            messagebox.showerror("Cannot start", err)
            return

        # Only NON-Flow-image QA failures can stop a render. Flow stills are
        # regenerated assets: their QA is advisory and still fully reported
        # (visual_fail / visual_issues / the VQA summary all still count them),
        # but they must never halt production behind a modal prompt.
        if mode == "render" and snap is not None and getattr(snap, "visual_fail_blocking", 0) > 0:
            if not messagebox.askyesno(
                "Visual QA",
                f"{snap.visual_fail} scene(s) failed visual QA.\n"
                f"{snap.visual_weak} weak.\n\nRender anyway?",
            ):
                return

        self._running = True
        self.generate_btn.configure(
            state="normal",
            text="Stop",
            fg_color="transparent",
            hover_color=_DANGER_BG,
            text_color=_DANGER,
            border_width=1,
            border_color=_DANGER,
        )
        self.cancel_btn.grid_forget()
        # Only a render produces a video; asset-only runs are not tracked.
        self._normal_tracking = self._track_generation_start("normal") if mode == "render" else None
        self.progress.set(0)
        if mode == "assets":
            self.status_var.set("Generating assets…")
        else:
            self.status_var.set("Rendering…")
        self.stage_var.set("GENERATING")
        self._clear_log()
        self._append_log(
            "Starting asset generation…\n"
            if mode == "assets"
            else "Starting render pipeline…\n"
        )
        if getattr(self, "_shell", None) is not None:
            self._shell.notify(
                "Generating assets…" if mode == "assets" else "Export started", tone="info",
            )
            if mode == "render":
                # Follow the render on the Export page (live progress lives there).
                try:
                    self._shell.navigate("render")
                except Exception as exc:
                    self._append_log(f"[UI] Could not open the Export page ({exc})\n")
        # Hide stale preview from a previous run
        self._preview_panel.grid_forget()
        self._right_panel.grid_rowconfigure(4, weight=0)

        self._worker = threading.Thread(
            target=self._run_pipeline,
            args=(config, mode),
            daemon=True,
        )
        self._worker.start()

    def _on_cancel(self) -> None:
        """Cancels the asset-resolution phase (AI/stock scenes not yet started, plus
        signals the in-flight Flow batch to stop). Whisper transcription and FFmpeg
        rendering are not interruptible — see the pre-existing pipeline, unchanged."""
        if not self._running:
            return
        self.generate_btn.configure(state="disabled", text="Stopping…")
        if self._asset_manager is not None:
            self._asset_manager.request_cancel()
            self._append_log("\n[ASSET] Stop requested — finishing in-flight work, skipping the rest…\n")
        else:
            self._append_log(
                "\n[ASSET] Stop requested, but nothing cancellable is running yet "
                "(Whisper/render can't be interrupted).\n"
            )

    def _run_pipeline(self, config: dict, mode: str = "render") -> None:
        old_out, old_err = sys.stdout, sys.stderr
        writer = _QueueWriter(self._ui_queue)
        _redirect_output(writer)

        # PHASE 2: perf instrumentation for this run. Failure-safe by design
        # (see perf_instrumentation.py) — never able to break the pipeline.
        try:
            from perf_instrumentation import PerfRecorder

            perf = PerfRecorder()
        except Exception:
            perf = None

        def _progress_cb(evt) -> None:
            # PHASE 9: structured progress, pushed through the existing
            # _ui_queue — never a new threading/communication mechanism.
            try:
                self._ui_queue.put(("progress", evt))
            except Exception:
                pass

        # video_generator writes _vg_render_clips / concat_list.txt relative to cwd.
        # Packaged .app bundles are read-only — use a temp work dir instead.
        #
        # Default scratch is the OS temp dir, NOT project/tmp under Downloads.
        # Project folders in Downloads/OneDrive/iCloud often lose or lock files
        # mid-mux (macOS AppleDouble cleanup of ``._*``, Windows cloud hydrate).
        # Set VIDEOGEN_WORK_IN_PROJECT_TMP=1 to keep the old location for debug.
        # Setup runs AFTER stdout/stderr were redirected but BEFORE the main
        # try below: a failure here (unresolvable path, disk full on
        # mkdtemp) used to kill the worker without ever sending "done" or
        # "error" — the UI stayed on "running" and stdout stayed hijacked.
        try:
            for key in ("csv_path", "audio_path", "images_dir", "output_path"):
                config[key] = Path(config[key]).resolve()
            if config["bg_path"] is not None:
                config["bg_path"] = Path(config["bg_path"]).resolve()

            scratch_parent = None
            if os.environ.get("VIDEOGEN_WORK_IN_PROJECT_TMP", "").strip().lower() in (
                "1",
                "true",
                "yes",
            ):
                if self._workspace is not None:
                    scratch_parent = str(self._workspace.tmp_dir)
            work_dir = Path(
                tempfile.mkdtemp(
                    prefix=(
                        f"videogen_{self._workspace.project_id}_"
                        if self._workspace
                        else "videogen_"
                    ),
                    dir=scratch_parent,
                )
            )
        except Exception as exc:
            writer.flush()
            _restore_output(writer)
            self._ui_queue.put(("error", f"Could not prepare the render: {exc}"))
            return
        old_cwd = os.getcwd()
        try:
            from production import events as _pevents
            from production import jobs as _pjobs
            from production import regeneration as _pregen

            prun = _pevents.start_run(mode, scenes=len(config.get("rows") or []))
            ledger = _pjobs.current()
        except Exception as exc:                   # without this the UI stayed on "running" with no error shown
            writer.flush()
            _restore_output(writer)
            shutil.rmtree(work_dir, ignore_errors=True)
            self._ui_queue.put(("error", f"Could not prepare the render: {exc}"))
            return
        poutcome = "error"
        state_dir_p = self._workspace.state_dir if self._workspace is not None else None
        prod_settings = None
        try:
            from production.graph import settings_fingerprint

            prod_settings = settings_fingerprint(config)
        except Exception:
            pass

        try:
            os.chdir(work_dir)
            print(f"CSV:    {config['csv_path']}")
            print(f"Audio:  {config['audio_path']}")
            print(
                f"[AUDIO] Video pipeline locked to voiceover: "
                f"{Path(config['audio_path']).name}"
            )
            print(f"Images: {config['images_dir']}")
            print(f"Output: {config['output_path']}")
            if config["bg_path"]:
                print(f"BG:     {config['bg_path']}")
            print(f"Model:  {config['model']}")
            print(f"Zoom:     {'ON' if config['zoom'] else 'OFF'}")
            print(f"Captions: {'ON (' + config['caption_style'] + ')' if config['captions'] else 'OFF'}")
            smart_cfg: SmartEditingSettings = config.get("smart_editing") or SmartEditingSettings()
            print(
                f"Smart Editing: text={'ON' if smart_cfg.text_effects else 'OFF'} "
                f"sfx={'ON' if smart_cfg.sound_effects else 'OFF'} "
                f"transitions={'ON' if smart_cfg.visual_transitions else 'OFF'} "
                f"ambience={'ON' if smart_cfg.scene_ambience else 'OFF'} "
                f"(text={smart_cfg.text_intensity()}/sfx={smart_cfg.sfx_intensity()}/"
                f"transitions={smart_cfg.transitions_intensity()}/"
                f"ambience={smart_cfg.ambience_intensity()}, {smart_cfg.mode})"
            )
            print(
                f"Smart Text Styles: {'ON' if smart_cfg.text_effects else 'OFF'}  "
                f"Graphics: {'ON' if smart_cfg.graphics else 'OFF'}  "
                f"Map Niche: {'ON' if smart_cfg.map_niche else 'OFF'}"
            )
            print(f"Work:   {work_dir}")
            # Fingerprint so Support can tell old vs new installs from the log alone.
            # Old builds: clips under project/.../tmp/.../._render_clips
            # This build: OS temp + _vg_render_clips
            print(
                f"[MUX] clips_dir_name={vg.RENDER_CLIPS_DIRNAME} "
                f"scratch={'project_tmp' if scratch_parent else 'os_temp'}"
            )
            print("")

            scene_rows = [SceneRow.from_csv_row(r) for r in config["rows"]]
            if getattr(self, "_visual_plan", None) is not None:
                scene_rows = self._visual_plan.to_scene_rows()
            if config.get("enoch_template"):  # a card is the scene's own numbered file: its CSV `local` row, never a stock search
                from ancient_texts.integration import csv_local_rows_win

                scene_rows = csv_local_rows_win(scene_rows, config["rows"])
            # Surgical regeneration: what this run has to rebuild, from the dependency graph (narration timing is only
            # known after alignment — refined below before rendering).
            _pgraph, _pplan = _pregen.prepare(
                config["rows"], images_dir=config["images_dir"], state_dir=state_dir_p,
                audio_key=_audio_fingerprint(config["audio_path"]), settings=prod_settings,
            )
            if _pplan is not None:
                for _line in _pplan.lines():
                    print(f"[PLAN] {_line}")
            self._whisper_prefetch_start(config, mode, state_dir_p)   # transcribe while the assets are made (CPU vs network)
            wants_numbered_local = any(s.wants_local_numbered for s in scene_rows)
            needs_asset_resolve = any(
                s.wants_flow or s.wants_stock or s.wants_youtube
                or s.wants_archive or s.wants_nasa or s.wants_research
                or s.wants_map or s.wants_local_numbered
                for s in scene_rows
            ) or self._production_mode_is_local()
            if needs_asset_resolve:
                print(
                    "[ASSET] Resolving scene assets (local numbered)..."
                    if wants_numbered_local and not any(
                        s.wants_flow or s.wants_stock or s.wants_youtube for s in scene_rows
                    )
                    else "[ASSET] Resolving scene assets (AI / stock / manual)..."
                )
                # Scenes the author skipped (Visuals tab Skip) stay skipped: the fresh manager below would forget them
                # and the render would send them back to Flow and stop at "needs attention" (Car Mechanic, 2026-11-28).
                _prev_mgr = getattr(self, "_asset_manager", None)
                _kept_skips = set(getattr(getattr(_prev_mgr, "recovery", None), "skipped", None) or ())
                _kept_skips |= set(getattr(self, "_hydrated_skipped", None) or ())   # skips saved with the project (app reopened)
                self._asset_manager = self._build_asset_manager(
                    config["images_dir"],
                    scene_rows,
                    local_only=bool(self._production_mode_is_local() or (
                        wants_numbered_local
                        and not any(
                            s.wants_flow or s.wants_stock or s.wants_youtube
                            or s.wants_archive or s.wants_nasa or s.wants_map
                            for s in scene_rows
                        )
                    )),
                )
                # Keep library_dir in sync if the folder was chosen after manager build.
                if self._local_assets_dir() is not None:
                    self._asset_manager.local_provider.library_dir = self._local_assets_dir()
                from asset_manager import ResolveSummary
                from providers.base import AssetError
                from providers.router import SceneAssetRouter

                # Do NOT enqueue scene_busy for every row up front — that floods the
                # UI thread (especially Windows) and looks like a system hang. Rows
                # flip to busy only when work actually starts via on_scene_start.
                # Restart Generate: keep READY scenes with files on disk; only resolve
                # missing / failed / cancelled scenes.
                pre_resolved: dict = {}
                rows_to_resolve: list[SceneRow] = []
                if _kept_skips:
                    self._asset_manager.recovery.skipped.update(_kept_skips)
                for scene in scene_rows:
                    key = _scene_key(scene.scene_number)
                    existing = self._asset_results.get(key)
                    path = getattr(existing, "path", None) if existing is not None else None
                    record = self._asset_manager.manifest.get(scene.scene_number) or {}
                    if key in _kept_skips and existing is not None and getattr(existing, "status", None) == SceneStatus.SKIPPED:
                        pre_resolved[str(scene.scene_number)] = existing
                        print(f"[ASSET] Scene {scene.scene_number} -> skipped by the author (kept)")
                        continue
                    if (
                        existing is not None
                        and getattr(existing, "ok", False)
                        and path is not None
                        and Path(path).is_file()
                        # Same rule as READY hydration: never reuse media made
                        # for a prompt/query this row no longer asks for.
                        and (not record or _manifest_record_matches_row(record, scene))
                    ):
                        pre_resolved[str(scene.scene_number)] = existing
                        self._asset_manager._note_reused(scene, existing)
                        print(
                            f"[ASSET] Scene {scene.scene_number} -> already ready "
                            f"(reusing {Path(path).name})"
                        )
                        continue
                    # Manifest/disk cache (covers app restart with empty in-memory results).
                    source = SceneAssetRouter.classify(scene) or AssetSource.LOCAL
                    cached = self._asset_manager._cache_hit(scene, source)
                    if cached is not None:
                        pre_resolved[str(scene.scene_number)] = cached
                        self._asset_manager._note_reused(scene, cached)
                        self._asset_results[key] = cached
                        print(
                            f"[ASSET] Scene {scene.scene_number} -> {source.value.upper()} "
                            f"(cached, reusing {cached.path.name})"
                        )
                        continue
                    rows_to_resolve.append(scene)

                pending_count = len(rows_to_resolve)
                if pending_count:
                    print(
                        f"[ASSET] {pending_count} scene(s) to resolve "
                        f"({len(pre_resolved)} already ready, skipped)…"
                    )
                    self._ui_queue.put(("assets_status", None))
                elif pre_resolved:
                    print(f"[ASSET] All {len(pre_resolved)} scene(s) already ready — nothing to resolve.")

                def _on_scene_start(scene: SceneRow, source: AssetSource) -> None:
                    # Flow batches report "start" the moment the WHOLE batch is
                    # queued, not when this specific scene gets a worker — with
                    # a handful of accounts and hundreds of scenes, a scene near
                    # the back of the queue can wait well past the 12-minute
                    # watchdog before it ever runs. Mark it QUEUED (no timer)
                    # here; _on_scene_generating flips it to the real busy state
                    # (and starts the watchdog) only once Flow confirms this
                    # scene actually began generating.
                    if source in (AssetSource.FLOW_IMAGE, AssetSource.FLOW_VIDEO):
                        self._ui_queue.put(("scene_busy", (scene.scene_number, "waiting")))
                    else:
                        self._ui_queue.put(
                            ("scene_busy", (scene.scene_number, _scene_busy_kind(source)))
                        )

                def _on_scene_generating(scene: SceneRow) -> None:
                    self._ui_queue.put(("scene_busy", (scene.scene_number, "generating")))

                def _on_scene_complete(scene: SceneRow, result: AssetResult) -> None:
                    # File copies on the worker — never on the Tk UI thread.
                    try:
                        self._mirror_result_into_workspace(result, sync_state=False)
                    except Exception:
                        pass
                    self._ui_queue.put(("scene_asset", (scene.scene_number, result)))

                try:
                    if rows_to_resolve:
                        summary = self._asset_manager.resolve_all(
                            rows_to_resolve,
                            on_scene_start=_on_scene_start,
                            on_scene_complete=_on_scene_complete,
                            on_scene_generating=_on_scene_generating,
                        )
                    else:
                        summary = ResolveSummary(results={}, warnings=[])
                    summary.results.update(pre_resolved)
                except AssetError as exc:
                    raise RuntimeError(exc.reason) from exc
                try:
                    if self._workspace is not None:
                        self._workspace.sync_state_copies()
                except Exception:
                    pass
                for number, result in summary.results.items():
                    key = _scene_key(number)
                    self._asset_results[key] = result
                    if result.ok:
                        print(f"[ASSET] Scene {number} SUCCESS")
                    elif getattr(result.status, "value", "") == "skipped":
                        print(f"[ASSET] Scene {number} SKIPPED")
                    else:
                        print(f"[SCENE {number}] Needs action: {result.error}")
                skipped = set(self._asset_manager.recovery.skipped)
                stats = summarize_assets(
                    [s.scene_number for s in scene_rows], self._asset_results, skipped
                )
                print(f"[ASSET] {stats['ready']}/{stats['total']} scenes ready.")
                if not stats["allow_render"]:
                    poutcome = "partial"
                    self._ui_queue.put(("assets_partial", stats))
                    return
                if mode == "assets":
                    poutcome = "ok"
                    self._ui_queue.put(("assets_complete", stats))
                    return
                print("")
            elif mode == "assets":
                # No remote providers — local/manual assets already on disk.
                poutcome = "ok"
                self._ui_queue.put(("assets_complete", {"ready": len(scene_rows), "total": len(scene_rows)}))
                return

            vg.arrange_images(config["images_dir"])
            vg.validate_prerequisites(
                config["rows"],
                config["images_dir"],
                str(config["audio_path"]),
                bg_audio=str(config["bg_path"]) if config["bg_path"] else None,
            )
            whisper_words = None
            state_dir = self._workspace.state_dir if self._workspace is not None else None
            if smart_cfg.enabled() and state_dir is not None:
                cached = get_cached_whisper_words(state_dir, config["audio_path"])
                if cached:
                    whisper_words = [(w, float(s), float(e)) for w, s, e in cached]
                    print("[SMART] Reusing cached word alignment.")
                _pevents.emit("cache", cache="whisper", hit=bool(cached))
            if whisper_words is not None and any(str(r.get("on_screen_en") or "").strip() for r in config["rows"]):
                # The smart cache keeps the words saved after the EN TEXT swap below (English stand-ins), not the voice:
                # an Urdu re-render aligned 0/146 rows on them (PIA vs Emirates, 2026-11-26). Take the real transcript instead.
                whisper_words = None
                print("[SMART] English on-screen lines: cached words skipped, using the voice transcript.")
            if whisper_words is None:
                whisper_words = self._whisper_prefetch_take(config)   # started with the asset step, same audio + model
            if whisper_words is None:
                with ledger.track("align"), (perf.timer("whisper") if perf is not None else contextlib.nullcontext()):
                    whisper_words = vg.transcribe_audio(
                        str(config["audio_path"]),
                        config["model"],
                    )
            aligned, audio_end = vg.align_rows(config["rows"], whisper_words)
            if self._story_on():   # Story Motion: story_align (phonetic, Hindi-safe) instead of exact-word matching; any failure keeps the app's aligner
                import story_align as _story_align

                with _story_align.applied(vg):
                    aligned, audio_end = vg.align_rows(config["rows"], whisper_words)
            try:   # English on-screen text over an Urdu/Hindi voice: the CSV's on_screen_en column drives pop-ups, graphics and cues; timing stays on the voice
                import english_overlay as _en_overlay

                _en_plan = _en_overlay.apply(config["rows"], aligned, whisper_words, vg.split_words)
                if _en_plan is not None:
                    config["rows"], aligned, whisper_words = _en_plan
                    print(f"[EN TEXT] On-screen text and graphics planned from the English lines of "
                          f"{len(_en_overlay.english_lines(config['rows']))} scene(s); timing stays on the voice.")
            except Exception as _en_exc:
                print(f"[EN TEXT] English on-screen text skipped ({_en_exc})")
            # settings.json "normal_hybrid_fill": Hybrid graphics also fill the footage clips with text cards (normal_gfx/planner._fill_on)
            os.environ["SYT_NORMAL_GFX_FILL"] = "1" if self._settings.get("normal_hybrid_fill") else "0"
            from ui import pk_section as _pk

            if _pk.is_active(self):   # PK: its recipe decides (ui/pk_section.py)
                os.environ["SYT_NORMAL_GFX_FILL"] = "1" if _pk.RECIPE["normal_hybrid_fill"] else "0"

            visual_plan = getattr(self, "_visual_plan", None)
            resolved_style = self._resolve_project_style(
                script=self.script_box.get("1.0", "end").strip() if hasattr(self, "script_box") else "",
                visual_plan=visual_plan,
                rows=config["rows"],
                persist=True,
            )
            style_fp = resolved_style.fingerprint() if resolved_style is not None else None
            editorial_settings_key = editorial_cache_settings_key(
                config["rows"],
                visual_plan_dict=visual_plan.to_dict() if visual_plan is not None else None,
                style_fingerprint=style_fp,
            )
            audio_key = _audio_fingerprint(config["audio_path"])
            editorial_plan = None
            if state_dir is not None:
                editorial_plan = load_cached_plan(
                    state_dir,
                    audio_key=audio_key,
                    settings_key=editorial_settings_key,
                )
            _pevents.emit("cache", cache="editorial", hit=editorial_plan is not None)
            if editorial_plan is None:
                with ledger.track("editorial"), (perf.timer("editorial") if perf is not None else contextlib.nullcontext()):
                    editorial_plan = build_editorial_plan(
                        config["rows"],
                        aligned,
                        audio_end,
                        visual_plan=visual_plan,
                        settings_key=editorial_settings_key,
                        audio_key=audio_key,
                        resolved_style=resolved_style,
                        # Resolved assets carry the measured length of the delivered
                        # file, so the editor plans from the real source rather than
                        # assuming the configured duration was honoured.
                        asset_results=self._asset_results,
                    )
                if state_dir is not None:
                    save_editorial_plan(state_dir, editorial_plan)
                    print(f"[EDITORIAL] Saved plan for {len(editorial_plan.scenes)} scene(s).")
            else:
                print(f"[EDITORIAL] Reusing cached plan ({len(editorial_plan.scenes)} scenes).")

            # The operator's Editor / first-cut timeline, read BEFORE the
            # compile below rewrites editorial_plan.json — reloading it after
            # that save got the fresh engine timeline instead, so a first
            # cut's sounds (and any Editor edits) never reached the render.
            pre_compile_timeline = None
            if state_dir is not None:
                try:
                    import editorial_timeline_edit as _tl_pre

                    pre_compile_timeline = _tl_pre.load_timeline(state_dir)
                except Exception:
                    pre_compile_timeline = None

            # Editorial Decision Engine — always recompile from current on-disk
            # assets so dual/complement coverage stays in sync with the manifest.
            try:
                from editorial import compile_editorial_plan, decision_map_from_plan

                # Full scene narrations (the plan keeps only excerpts) for
                # countdown detection — "34. The Roof of Florida" fact tags.
                from editorial.countdown import narrations_by_scene

                editorial_plan.narrations_by_scene = narrations_by_scene(config["rows"])
                # AI editorial director through the Semantic Intelligence Engine (semantic_intel/): every scene's answer is cached on its own
                # input, only changed scenes are asked, batches run side by side and fail alone, and a scene Gemini cannot answer uses the
                # editorial rules. settings.json "ai_planning": "off" (or "editorial_ai": false, or no key) never calls Gemini here.
                _gs = self._gemini_settings()   # carries "ai_planning" / "editorial_ai": the original director honours editorial_ai false too
                _sem_reasoner = None
                try:
                    from semantic_intel import core as _sem_core
                    from semantic_intel.editorial import SceneCachedEditorialReasoner

                    if _sem_core.ai_allowed(_gs, "editorial"):
                        _sem_reasoner = SceneCachedEditorialReasoner(
                            _gs, cache_dir=(Path(state_dir) / "semantic_cache") if state_dir is not None else None, style_key=str(style_fp or ""))
                except Exception as _sem_exc:
                    print(f"[SEMANTIC] editorial engine unavailable ({_sem_exc}); using the original director")
                editorial_plan = compile_editorial_plan(
                    editorial_plan,
                    images_dir=Path(config["images_dir"]),
                    gemini_settings=self._gemini_settings(),
                    reasoner=_sem_reasoner,
                )
                if state_dir is not None:
                    save_editorial_plan(state_dir, editorial_plan)
                n_dec = len(getattr(editorial_plan, "edit_decisions", None) or [])
                dual = sum(
                    1
                    for d in (getattr(editorial_plan, "edit_decisions", None) or [])
                    if isinstance(d, dict) and d.get("strategy") == "DUAL_ASSET"
                )
                multi = sum(
                    1
                    for d in (getattr(editorial_plan, "edit_decisions", None) or [])
                    if isinstance(d, dict) and len(d.get("shots") or []) > 1
                )
                n_ai = len(getattr(editorial_plan, "editorial_intents", None) or [])
                gplan = getattr(editorial_plan, "graphics_plan", None) or {}
                n_gfx = len(gplan.get("specs") or []) if isinstance(gplan, dict) else 0
                print(
                    f"[EDITORIAL] Compiled {n_dec} edit decision(s) "
                    f"({dual} dual-asset, {multi} multi-shot"
                    + (f", {n_ai} AI intent(s)" if n_ai else ", AI off/fallback")
                    + (f", {n_gfx} graphic(s)" if n_gfx else "")
                    + ")."
                )
                edit_decision_map = decision_map_from_plan(editorial_plan)
            except Exception as exc:
                print(f"[EDITORIAL] Compile skipped ({exc})")
                edit_decision_map = {}

            # Editor integration: if the operator opened the CapCut-style
            # Editor and edited the timeline (trim/split/delete/reorder/
            # replace/speed on VIDEO_1/VIDEO_2/IMAGE, or moved/added/edited
            # TEXT/GRAPHICS/SFX/AMBIENCE/MUSIC), that edited timeline is the
            # operator's authoritative intent — reconcile it back into
            # edit_decisions/plan.timeline so THIS render (and the
            # first-cut's own future re-opens) reflect it exactly. A
            # project that was never opened in the Editor renders exactly
            # as before this feature existed (no saved timeline -> no-op).
            if state_dir is not None:
                try:
                    import editorial_timeline_edit as _tl_edit
                    from editorial.edit_decision import EditDecision as _EditDecision
                    from editorial.engine import edit_decisions_from_plan as _decisions_from_plan

                    operator_timeline = pre_compile_timeline
                    if operator_timeline is not None and operator_timeline.events:
                        base_decisions = _decisions_from_plan(editorial_plan)
                        reconciled = _tl_edit.reconcile_timeline_into_decisions(
                            base_decisions, operator_timeline,
                        )
                        editorial_plan.edit_decisions = [
                            d.to_dict() if isinstance(d, _EditDecision) else d for d in reconciled
                        ]
                        editorial_plan.timeline = operator_timeline.to_dict()
                        save_editorial_plan(state_dir, editorial_plan)
                        edit_decision_map = decision_map_from_plan(editorial_plan)
                        print(
                            f"[EDITORIAL] Reconciled {len(operator_timeline.events)} "
                            "operator-edited timeline event(s) into this render."
                        )
                except Exception as exc:
                    print(f"[EDITORIAL] Timeline reconciliation skipped ({exc})")

            # Zoom-blur cuts (the reference style's fast zoom + red/blue blur +
            # whoosh) — marked BEFORE the first cut, so its SFX plan (and the
            # Editor timeline it saves, which the final mix then uses) has the
            # whoosh on every one of them. into/out of map scenes and at each countdown fact. Map
            # scenes are recognized by their rendered clip, so a scene switched
            # to Map with Change Source counts too.
            try:
                from editorial.zoom_blur import mark_zoom_blur_transitions
                from map_scene.clip import is_map_clip

                map_scenes = set()
                for _row in config["rows"]:
                    _sn = str(_row.get("scene_number") or "")
                    _clip = vg.find_image_for_scene(Path(config["images_dir"]), _sn)
                    if _clip is not None and is_map_clip(_clip):
                        map_scenes.add(_sn)
                zoom_cuts = mark_zoom_blur_transitions(
                    editorial_plan, map_scene_numbers=map_scenes,
                    narrations_by_scene=getattr(editorial_plan, "narrations_by_scene", None),
                )
                if zoom_cuts:
                    print(f"[EDITORIAL] Zoom-blur transition into scene(s): {', '.join(zoom_cuts)}")
            except Exception as exc:
                print(f"[EDITORIAL] Zoom-blur transitions skipped ({exc})")

            # Brand accent → typography theme for this render only.
            try:
                from typography.theme import get_theme, set_theme
                from style_engine import typography_theme_for_resolved

                self._pipeline_prev_theme = get_theme()
                set_theme(typography_theme_for_resolved(resolved_style, base=self._pipeline_prev_theme))
            except Exception:
                self._pipeline_prev_theme = None

            # Pacing Director: single authoritative transition + camera energy map
            # The Visual Transitions switch + intensity decide how many survive
            # (zoom-blur cuts included); the SFX plan below follows this plan.
            from editorial.pacing import apply_transition_settings

            transition_map = apply_transition_settings(
                editorial_plan, enabled=bool(smart_cfg.visual_transitions),
                intensity=smart_cfg.transitions_intensity(),
            )
            if self._story_motion_picked() and transition_map:   # the glued travel / push-through / torn wipe joins are the transitions: no fades or flashes on top
                print(f"[STORY] {len(transition_map)} app transition(s) left out: Story Motion makes its own joins.")
                transition_map = {}
            print(f"[EDITORIAL] Visual Transitions "
                  f"{smart_cfg.transitions_intensity() if smart_cfg.visual_transitions else 'OFF'}: "
                  f"{len(transition_map)} transition(s) kept.")
            camera_map = editorial_plan.camera_style_map()
            if transition_map:
                print(
                    f"[EDITORIAL] Pacing transitions: "
                    + ", ".join(f"{k}={v}" for k, v in list(transition_map.items())[:12])
                    + (f" (+{len(transition_map) - 12} more)" if len(transition_map) > 12 else "")
                )

            # Music Director on manual track (optional)
            bg_path = config.get("bg_path")
            bg_volume = 0.15
            music_cues_for_qa: list = []
            if bg_path:
                import audio_level   # every music track at one standard loudness first (audio_level.py): a -9 LUFS bed blasted the opening

                bg_path = audio_level.level_music(bg_path, work_dir)
                music_plan = build_music_plan(
                    editorial_plan,
                    music_path=bg_path,
                    narration_path=config["audio_path"],
                )
                editorial_plan.music = music_plan.to_dict()
                editorial_plan.film_sections = [s.to_dict() for s in music_plan.sections]
                if state_dir is not None:
                    save_editorial_plan(state_dir, editorial_plan)
                if music_plan.enabled and music_plan.cues:
                    ducked = work_dir / "music_ducked.wav"
                    ok = render_ducked_music(
                        bg_path,
                        music_plan.cues,
                        ducked,
                        duration=float(audio_end),
                    )
                    if ok and ducked.is_file():
                        bg_path = ducked
                        bg_volume = 1.0  # envelope already applied
                        music_cues_for_qa = [c.to_dict() for c in music_plan.cues]
                        print(
                            f"[EDITORIAL] Music ducked stem ({len(music_plan.cues)} cues, "
                            f"{len(music_plan.sections)} sections)."
                        )
                    else:
                        print("[EDITORIAL] Music ducking failed — using flat bed volume.")
                        bg_volume = 0.15
                # settings.json "music_boost_db": the background music louder (or quieter) than the Music Director's level, in dB.
                # A loud narration (a phone recording near -8 LUFS) buried the music about 30 dB down.
                _music_boost_db = float(self._settings.get("music_boost_db") or 0.0)
                from ui import pk_section as _pk   # PK sets its own music level (ui/pk_section.py RECIPE)

                if _pk.is_active(self):
                    _music_boost_db = float(_pk.RECIPE["music_boost_db"] or 0.0)
                if _music_boost_db:
                    bg_volume = bg_volume * (10 ** (_music_boost_db / 20.0))
                    print(f"[EDITORIAL] Music {_music_boost_db:+.1f} dB (music_boost_db): volume x{bg_volume:.2f}.")

            scene_text_fx = None
            render_audio = str(config["audio_path"])
            import audio_level   # the narration at -16 LUFS before effects and music go on (audio_level.py); same length, gain only

            render_audio = audio_level.level_narration(render_audio, work_dir)
            smart_plan = None
            if smart_cfg.enabled():
                smart_plan = build_plan(
                    config["rows"],
                    aligned,
                    whisper_words,
                    smart_cfg,
                    state_dir=state_dir,
                    audio_path=config["audio_path"],
                    gemini_settings=self._gemini_settings(),
                    editorial_plan=editorial_plan,
                )
                plan = smart_plan
                if smart_cfg.text_effects and plan.text_effects:
                    display_timeline = vg._scene_display_timeline(aligned, audio_end)
                    scene_text_fx = []
                    for i, row in enumerate(aligned):
                        scene_text_fx.append(
                            scene_text_effects(
                                plan,
                                row["scene_number"],
                                display_timeline[i][0],
                            )
                        )
                    print(f"[SMART] {len(plan.text_effects)} text effect(s) planned.")
                if smart_cfg.sound_effects and plan.sfx_events:
                    print(f"[SMART] {len(plan.sfx_events)} SFX event(s) planned.")
                if smart_cfg.scene_ambience and plan.scene_ambience:
                    mix = ", ".join(
                        f"{b['scene_number']}={b.get('profile', '?')}" for b in plan.scene_ambience[:8]
                    )
                    if len(plan.scene_ambience) > 8:
                        mix += f", +{len(plan.scene_ambience) - 8} more"
                    print(f"[SMART] {len(plan.scene_ambience)} scene ambience bed(s): {mix}")
                sfx_for_mix = plan.sfx_events if smart_cfg.sound_effects else []
                ambience_for_mix = plan.scene_ambience if smart_cfg.scene_ambience else []
                # If the operator opened the Editor, their SFX/AMBIENCE
                # clips (moved/trimmed/deleted/volume/muted) are what
                # should actually be heard — not a fresh smart_editing plan
                # that knows nothing about those edits. See
                # editorial_timeline_edit.sfx_ambience_events_for_export.
                if state_dir is not None:
                    try:
                        import editorial_timeline_edit as _tl_edit2
                        from editorial.timeline import EditorialTimeline as _ET2

                        op_tl = _ET2.from_dict(getattr(editorial_plan, "timeline", None) or {})
                        op_sfx, op_amb = _tl_edit2.sfx_ambience_events_for_export(
                            op_tl,
                            muted_tracks=frozenset(op_tl.muted_tracks),
                            solo_tracks=frozenset(op_tl.solo_tracks),
                        )
                        if op_tl.audio_materialized or op_sfx or op_amb:
                            # The operator timeline is authoritative for
                            # these tracks once it exists, even if every
                            # event was deleted (op_sfx/op_amb empty on
                            # purpose) — an empty list is a real "operator
                            # removed all SFX/ambience", not "no plan yet".
                            sfx_for_mix = op_sfx if smart_cfg.sound_effects else []
                            ambience_for_mix = op_amb if smart_cfg.scene_ambience else []
                    except Exception as exc:
                        print(f"[EDITORIAL] Operator SFX/ambience reconciliation skipped ({exc})")

                # Every zoom-blur cut has its whoosh — including projects whose
                # Editor timeline (authoritative above) was saved before the cut
                # existed. Only missing ones are added; nothing is doubled.
                if smart_cfg.sound_effects:
                    try:
                        from editorial.zoom_blur import ZOOM_BLUR
                        from smart_editing import apply_zoom_blur_whooshes

                        cuts = [(str(sc.scene_number), float(sc.start)) for sc in editorial_plan.scenes
                                if str(getattr(sc, "transition_in", "") or "") == ZOOM_BLUR]
                        sfx_for_mix, zb_added, zb_raised = apply_zoom_blur_whooshes(sfx_for_mix, cuts, smart_cfg)
                        if zb_added or zb_raised:
                            print(f"[SMART] Zoom-blur whooshes: {zb_added} added, {zb_raised} raised to full level.")
                    except Exception as exc:
                        print(f"[SMART] Zoom-blur whooshes skipped ({exc})")
                if smart_cfg.sound_effects and sfx_for_mix:
                    try:
                        from smart_editing import limit_sfx_density

                        before = len(sfx_for_mix)
                        sfx_for_mix, dropped = limit_sfx_density(
                            sfx_for_mix, float(audio_end), smart_cfg.sfx_intensity())
                        if dropped:
                            print(f"[SMART] Sound density ({smart_cfg.sfx_intensity()}): kept "
                                  f"{len(sfx_for_mix)} of {before} sound effects.")
                    except Exception as exc:
                        print(f"[SMART] Sound density limit skipped ({exc})")

                if config.get("hybrid_style") and sfx_for_mix:
                    # One sound layer in every video: Hybrid Map's sound design replaces the generic effects (mixed in
                    # video_generator.render_video); ambience stays. Both together (PK and the old "hybrid_keep_sfx" setting)
                    # put an effect every ~3 s under a whole video (owner, 2026-12-04), so they are never stacked any more.
                    print(f"[SMART] One sound layer: the Hybrid sound design replaces {len(sfx_for_mix)} normal sound effect(s).")
                    sfx_for_mix = []
                needs_audio_mix = bool(sfx_for_mix) or bool(ambience_for_mix)
                if needs_audio_mix:
                    mixed = work_dir / "narration_with_sfx.wav"
                    from sfx.seed import ensure_sfx_library
                    from smart_editing import sfx_library_root

                    ensure_sfx_library()
                    mix_stats: dict = {}
                    mix_sfx_with_narration(
                        config["audio_path"],
                        sfx_for_mix,
                        mixed,
                        sfx_root=sfx_library_root(),
                        ambience_beds=ambience_for_mix,
                        stats=mix_stats,
                    )
                    render_audio = str(mixed)
                    if mix_stats.get("used_fallback"):
                        print("[SMART] WARNING: audio mix failed — using plain narration.")
                    sfx_m = mix_stats.get("sfx_mixed", 0)
                    sfx_p = mix_stats.get("sfx_planned", 0)
                    amb_m = mix_stats.get("ambience_mixed", 0)
                    amb_p = mix_stats.get("ambience_planned", 0)
                    chunks = mix_stats.get("mix_chunks", 0)
                    print(
                        f"[SMART] Mixed audio: {sfx_m}/{sfx_p} SFX, "
                        f"{amb_m}/{amb_p} ambience beds"
                        + (f" ({chunks} ffmpeg pass(es))" if chunks else "")
                        + " under narration."
                    )
                # SFX may still use smart transition picks; visual map stays pacing-authoritative.
                if plan.scene_transitions:
                    print(
                        f"[SMART] Transition SFX cues: {len(plan.scene_transitions)} "
                        "(visual map owned by Editorial Pacing)."
                    )

            # Alignment is known now: re-plan with every scene's real length, so only scenes whose length (or inputs)
            # changed are counted as re-rendered.
            try:
                from production.graph import timings_from_editorial_plan

                _pgraph, _pplan = _pregen.prepare(
                    config["rows"], images_dir=config["images_dir"], state_dir=state_dir_p,
                    audio_key=audio_key, settings=prod_settings, timings=timings_from_editorial_plan(editorial_plan),
                )
                if _pplan is not None:
                    _pregen.emit_plan(_pplan)
                    if not _pplan.changes.first_run and not _pplan.nothing_changed:
                        print(f"[PLAN] Rendering: {len(_pplan.clips_render)} clip(s) to render, "
                              f"{len(_pplan.clips_reuse)} expected from the render cache.")
            except Exception as exc:
                print(f"[PLAN] Skipped ({exc})")
            _gfx_prepared = None   # the gfx-core graphics of the "Use Hybrid Map Graphics & Sound" switch, when it is on and something was drawn
            _hybrid_stack = contextlib.ExitStack()   # holds the Hybrid sound hook for the render only; closed right after it and in the finally below
            if config.get("hybrid_style"):
                from normal_hybrid_style import finishing as _hybrid_finishing

                _display = vg._scene_display_timeline(aligned, audio_end)
                _starts = [w[0] for w in _display]
                _by_idx = {i: transition_map[str(r.get("scene_number") or "")] for i, r in enumerate(aligned)
                           if transition_map and transition_map.get(str(r.get("scene_number") or ""))}
                try:   # the gfx-core template graphics (animated, drawn by gfx-overlay-engine) planned from the narration; never stops the render
                    from graphics import graphics_from_timeline as _gfx_from_timeline
                    from normal_gfx.pipeline import prepare as _gfx_prepare

                    _gw, _gh = (int(x) for x in str(config.get("resolution") or "1920x1080").split("x"))
                    _gtl = editorial_timeline_for_render(editorial_plan, graphics=bool(smart_cfg.graphics), map_niche=bool(smart_cfg.map_niche))
                    _vis_rows = {str(r.get("scene_number") or "").strip(): r for r in config["rows"]}   # each scene's picture kind, for the face-safe text rule
                    for _a in aligned:
                        _a.setdefault("_visual", {k: (_vis_rows.get(str(_a.get("scene_number") or "").strip()) or {}).get(k) for k in ("asset_type", "prompt")})
                    _gfx_prepared = _gfx_prepare(whisper_words, float(audio_end), aligned, _display, _gfx_from_timeline(_gtl) if _gtl else [],
                                                 width=_gw, height=_gh, captions=bool(config["captions"]),
                                                 caption_style=config.get("caption_style", "classic"))
                    _gfx_prepared.filter_smart_text(scene_text_fx, _display)
                except Exception as exc:
                    _gfx_prepared = None
                    print(f"[GFX] gfx-core graphics skipped ({exc})")
                _hybrid_stack.enter_context(_hybrid_finishing(
                    vg, render_audio, work_dir / "hybrid_style_sound.wav", float(audio_end), _starts, _by_idx,
                    template_events=_gfx_prepared.events if _gfx_prepared else (), spec_filter=_gfx_prepared.hook_specs if _gfx_prepared else None))
                print("[HYBRID STYLE] Hybrid Map graphics & sound: ON (Doc Style look, Hybrid Map sound design).")
            try:   # paper-cutout characters on some stills: off unless settings.json "puppet_stills" is true; a failure leaves every still as it is
                if self._settings.get("puppet_stills"):
                    import puppet_stills as _puppet_stills

                    _puppet_map = _puppet_stills.prepare(aligned, vg._scene_durations(aligned, audio_end), config["images_dir"], state_dir, self._settings, log=print)
                    _hybrid_stack.enter_context(_puppet_stills.applied(vg, _puppet_map))
            except Exception as exc:
                print(f"[PUPPET] skipped ({exc})")
            _story_run = None
            try:   # story video: shots + links + motion; off unless settings.json "story_video" is true; a failure leaves the normal render
                if self._story_on():
                    import story_pipeline as _story_pipeline

                    _story_run = _story_pipeline.build_story(
                        Path(state_dir).parent,
                        {**self._settings, **self._story_settings(), "rows": config["rows"], "words": whisper_words, "aligned": aligned, "audio_end": float(audio_end),
                         "images_dir": str(config["images_dir"]), "audio_path": str(config["audio_path"]),
                         "resolution": config.get("resolution") or "1920x1080"},
                        log=print, cancel=None,
                        dry_run=bool({**self._settings, **self._story_settings()}.get("story_dry_run", True)))
                    _hybrid_stack.enter_context(_story_pipeline.applied_story(vg, _story_run))
                elif (Path(state_dir) / "story" / "shots.json").exists():   # a motion project must never quietly turn into a plain Ken Burns video
                    raise RuntimeError("This project has Story Motion shots but the Story Motion style is not picked, so the render would have no motion. "
                                       "Pick the Story Motion card and render again.")
            except Exception as exc:
                if not self._story_motion_picked() and isinstance(exc, RuntimeError) and "Story Motion style is not picked" in str(exc):
                    raise
                if self._story_motion_picked():
                    raise RuntimeError(f"Story Motion could not be built, so the render was stopped instead of making a video without motion: {exc}") from exc
                print(f"[STORY] skipped ({exc})")
            if config.get("enoch_template"):  # fast final join: only clips around a soft transition are re-encoded, the rest stream-copied
                try:
                    from ancient_texts import fast_mux as _enoch_fast_mux

                    _hybrid_stack.enter_context(_enoch_fast_mux.applied(vg))
                except Exception as exc:
                    print(f"[ENOCH TEMPLATE] Fast join skipped ({exc})")
            _render_job = ledger.create("render", reuse_active=False)
            ledger.start(_render_job.id)
            vg.render_video(
                aligned,
                audio_end,
                config["images_dir"],
                render_audio,
                str(config["output_path"]),
                resolution=config.get("resolution") or "1920x1080",
                fps=30,
                zoom=config["zoom"],
                zoom_amount=float(config.get("zoom_amount") or 0.10),
                bg_audio=str(bg_path) if bg_path else None,
                bg_volume=bg_volume,
                captions=config["captions"],
                caption_style=config.get("caption_style", "classic"),
                scene_text_effects=scene_text_fx,
                visual_transitions=bool(transition_map),
                transition_by_scene=transition_map if transition_map else None,
                camera_by_scene=camera_map if camera_map else None,
                edit_decisions_by_scene=edit_decision_map or None,
                editorial_timeline=_enoch_template_timeline(self, config, editorial_timeline_for_render(
                    editorial_plan, graphics=bool(smart_cfg.graphics), map_niche=bool(smart_cfg.map_niche),
                )),
                render_cache_state_dir=state_dir,
                perf=perf,
                progress_cb=_progress_cb,
                graphics_look=("doc_looks" if (config.get("enoch_template") or _gfx_prepared) else "doc") if (self._doc_style_on() or config.get("hybrid_style")) else "",
                doc_channel=str(self._settings.get("pakmap_channel_name", "") or "") if (self._doc_style_on() or config.get("hybrid_style")) else "",
            )
            _hybrid_stack.close()
            if config.get("hybrid_style"):
                _gfx_done = bool(_gfx_prepared) and _gfx_prepared.composite(config["output_path"])
                print(_gfx_prepared.final_line(_gfx_done) if _gfx_prepared is not None
                      else "[GFX] RESULT: the animated template graphics could not be planned; the video uses the Doc Style look.")
            if self._story_on() and _story_run is not None and self._story_settings().get("story_audit", True):
                try:
                    import story_audit
                    story_audit.audit_all(config["output_path"], plan=_story_run.plan, aligned=aligned, words=whisper_words, print_fn=print,
                                          sheets_dir=Path(state_dir).parent / "state" / "story")
                except Exception as exc:
                    print(f"[STORY AUDIT] skipped ({exc})")
            ledger.complete(_render_job.id, outputs=[config["output_path"]])
            if config.get("enoch_template"):  # opt-in audio finishing + QC report, this style only
                try:
                    from ancient_texts.integration import finish_render as _enoch_finish

                    _enoch_finish(config["output_path"], self._workspace, log=print)
                except Exception as exc:
                    print(f"[ENOCH TEMPLATE] Finishing skipped ({exc})")
            if perf is not None:
                _pevents.emit("render", **_pregen.render_stats(perf, video_s=float(audio_end), fps=30,
                                                                 clips_total=len(aligned)))
            _pregen.commit(_pgraph, state_dir_p)

            if perf is not None:
                try:
                    print(perf.summary())
                except Exception:
                    pass

            # Editorial QA (never blocks render)
            if state_dir is not None:
                try:
                    ambience_beds = (
                        smart_plan.scene_ambience
                        if smart_plan is not None
                        else []
                    )
                    qa = run_editorial_qa(
                        editorial_plan,
                        output_video=Path(config["output_path"]),
                        narration_path=Path(config["audio_path"]),
                        ambience_beds=ambience_beds,
                        music_cues=music_cues_for_qa,
                        images_dir=Path(config["images_dir"]),
                        transition_map=transition_map,
                    )
                    save_editorial_qa(state_dir, qa)
                    print(f"[EDITORIAL QA] {qa.verdict} — score {qa.score:.0f}/100")
                    for issue in qa.issues[:6]:
                        print(f"  [{issue.severity}] Scene {issue.scene_number} @ {issue.timestamp:.1f}s — {issue.message}")
                except Exception as exc:
                    print(f"[EDITORIAL QA] Skipped ({exc})")

            # Silent edit_project/ handoff for Semantic Cut (never fails the render; no UI).
            try:
                from edit_project_export import export_edit_project as _export_edit_project

                _warn = []
                if config.get("hybrid_style"):
                    _warn.append("hybrid_gfx_post_composite")
                if self._story_on():
                    _warn.append("story_motion_baked")
                _export_edit_project(
                    workspace=self._workspace,
                    aligned=aligned,
                    audio_end=float(audio_end),
                    config=config,
                    editorial_plan=editorial_plan,
                    transition_map=transition_map,
                    camera_map=camera_map,
                    edit_decision_map=edit_decision_map or {},
                    scene_text_fx=scene_text_fx,
                    sfx_events=locals().get("sfx_for_mix") or [],
                    ambience_beds=locals().get("ambience_for_mix") or (
                        list(smart_plan.scene_ambience) if smart_plan is not None else []
                    ),
                    voiceover_path=config["audio_path"],
                    music_path=config.get("bg_path"),
                    music_cues=music_cues_for_qa,
                    warnings=_warn,
                    settings=self._settings,
                    log=print,
                )
            except Exception as exc:
                print(f"[EDIT PROJECT] Skipped ({exc})")

            self._ui_queue.put(("done", str(config["output_path"])))
            poutcome = "ok"
        except SystemExit as exc:
            # video_generator uses sys.exit("ERROR: ...") on failures
            msg = str(exc) if exc.code not in (0, None) else "Pipeline aborted."
            if isinstance(exc.code, str):
                msg = exc.code
            self._ui_queue.put(("error", msg))
        except _PipelineCancelled as exc:
            poutcome = "cancelled"
            self._ui_queue.put(("cancelled", str(exc)))
        except RuntimeError as exc:
            # Asset-resolution failures (Pexels/Flow) — a clean message, not a traceback.
            self._ui_queue.put(("error", str(exc)))
        except Exception:
            self._ui_queue.put(("error", traceback.format_exc()))
        finally:
            try:
                _hybrid_stack.close()
            except Exception:
                pass
            try:
                for _job in ledger.jobs(state="running"):
                    if _job.type in ("render", "align", "editorial"):
                        ledger.fail(_job.id, "Cancelled." if poutcome == "cancelled" else "The run stopped before this finished.")
                ledger.flush()
            except Exception:
                pass
            try:                                   # a failed run record must not skip the cwd / temp folder / log clean-up below
                _pevents.end_run(prun, poutcome)
            except Exception:
                pass
            try:
                prev = getattr(self, "_pipeline_prev_theme", None)
                if prev is not None:
                    from typography.theme import set_theme

                    set_theme(prev)
                    self._pipeline_prev_theme = None
            except Exception:
                pass
            try:
                os.chdir(old_cwd)
            except OSError:
                pass
            keep_work = os.environ.get("VIDEOGEN_KEEP_WORK", "").strip().lower() in ("1", "true", "yes")
            if keep_work:
                print(f"[DEBUG] Keeping render work dir: {work_dir}")
            else:
                shutil.rmtree(work_dir, ignore_errors=True)
            writer.flush()
            _restore_output(writer)

    # ---------- UI queue / log ----------

    def _poll_queue(self) -> None:
        logs: list[str] = []
        processed = 0
        batch_limit = self._UI_QUEUE_BATCH
        latest_progress = None
        try:
            try:
                while processed < batch_limit:
                    kind, payload = self._ui_queue.get_nowait()
                    processed += 1
                    if kind == "log":
                        logs.append(payload)
                        self._maybe_update_progress(payload)
                        # Log lines are joined into ONE write below, so they get their own, larger budget: counted
                        # against the 48-event limit, worker logs reached the screen at ~1,100 lines/s and a
                        # backlog delayed "scene done"/"finished" events queued behind it.
                        if len(logs) <= self._UI_QUEUE_LOG_BATCH:
                            processed -= 1
                    elif kind == "progress":
                        # PHASE 9/10: coalesce — only the latest structured
                        # progress event in this drain is applied to the UI,
                        # matching the existing batch/debounce convention
                        # (_UI_QUEUE_BATCH, _refresh_qa_ui) rather than
                        # repainting once per event.
                        latest_progress = payload
                    else:
                        if logs:
                            self._append_log("".join(logs))
                            logs.clear()
                        if kind == "call":
                            self._drain_ui_latest()   # progress queued before this call lands first (no stale % after "finish")
                            payload()
                            continue
                        if kind == "done":
                            self._on_finished(success=True, message=payload)
                        elif kind == "error":
                            self._on_finished(success=False, message=payload)
                        elif kind == "cancelled":
                            self._on_finished(success=False, message=payload, cancelled=True)
                        elif kind == "assets_partial":
                            self._on_assets_partial(payload)
                        elif kind == "assets_complete":
                            self._on_assets_complete(payload)
                        elif kind == "assets_status":
                            self._refresh_qa_ui()
                        elif kind == "scene_busy":
                            scene_number, status = payload
                            key = _scene_key(scene_number)
                            self._busy_scenes.add(key)
                            self._qa.busy[key] = status
                            self._set_scene_status(scene_number, status)
                            # Deferred — immediate flush per scene freezes Windows on large projects.
                            self._refresh_qa_ui_for_scene(scene_number)
                        elif kind == "scene_asset":
                            scene_number, result = payload
                            key = _scene_key(scene_number)
                            self._busy_scenes.discard(key)
                            self._qa.busy.pop(key, None)
                            if result is not None:
                                self._asset_results[key] = result
                                # Mirror already done on the worker thread when possible.
                                if getattr(result, "status", None) == SceneStatus.SKIPPED:
                                    self._hydrated_skipped.add(key)
                                elif getattr(result, "ok", False):
                                    self._hydrated_skipped.discard(key)
                                    self._qa.selected_failed.discard(key)
                            scene = next(
                                (s for s in self._scene_rows if _scene_key(s.scene_number) == key),
                                None,
                            )
                            if scene is not None:
                                self._set_scene_status(scene.scene_number, self._row_status_from_result(scene))
                            self._refresh_qa_ui_for_scene(scene_number)
                            self._maybe_resume_pending_source_change(key)
                        elif kind == "scene_result":
                            scene_number, token, result = payload
                            key = _scene_key(scene_number)
                            if not self._qa.apply_result(scene_number, token):
                                continue
                            self._busy_scenes.discard(key)
                            if result is not None:
                                self._asset_results[key] = result
                                if getattr(result, "status", None) == SceneStatus.SKIPPED:
                                    self._hydrated_skipped.add(key)
                                elif getattr(result, "ok", False):
                                    self._hydrated_skipped.discard(key)
                                    self._qa.selected_failed.discard(key)
                                    if getattr(result, "source", None) == AssetSource.MANUAL:
                                        self.status_var.set(f"✓ Scene {scene_number} ready")
                                        self._append_log(f"[ASSET] Scene {scene_number} → MANUAL ({Path(result.path).name})\n")
                                    if self.generation_mode == "overscaled" and not self._overscaled_running:
                                        self._persist_overscaled_action_result(scene_number)
                            if self._recovery_total:
                                self._recovery_done += 1
                            if result is not None and not getattr(result, "ok", False):
                                err = getattr(result, "error", None) or "Needs action"
                                self._append_log(f"[SCENE {scene_number}] {err}\n")
                                if getattr(result, "source", None) == AssetSource.MANUAL:
                                    self.status_var.set("⚠ Could not add local clip")
                                    messagebox.showerror("Could not add local clip", err)
                            self._refresh_qa_ui_for_scene(scene_number)
                            self._maybe_resume_pending_source_change(key)
                        elif kind == "flow_retry_batch_done":
                            self._flow_retry_batch_busy = False
                            if self._retry_pumping:
                                self.after(50, self._pump_retry_queue)
                        elif kind == "scene_done":
                            key = _scene_key(payload)
                            self._busy_scenes.discard(key)
                            self._refresh_qa_ui_for_scene(payload)
                            self._maybe_resume_pending_source_change(key)
                        elif kind == "scene_skipped":
                            key = _scene_key(payload)
                            self._busy_scenes.discard(key)
                            self._hydrated_skipped.add(key)
                            self._refresh_qa_ui_for_scene(payload)
                        elif kind == "scene_cancelled":
                            key = _scene_key(payload)
                            self._busy_scenes.discard(key)
                            self._refresh_qa_ui_for_scene(payload)
                            self._maybe_resume_pending_source_change(key)
                        elif kind == "scene_failed":
                            scene_number, error = payload
                            self._busy_scenes.discard(_scene_key(scene_number))
                            self._append_log(f"[SCENE {scene_number}] {error}\n")
                            self._refresh_qa_ui_for_scene(scene_number)
            except queue.Empty:
                pass
            if logs:
                self._append_log("".join(logs))
            if latest_progress is not None:
                self._apply_progress_event(latest_progress)
            self._drain_ui_latest()
        except Exception:
            # Never let a handler crash stop the poll loop.
            try:
                self._append_log(f"[UI] Queue handler error:\n{traceback.format_exc()}\n")
            except Exception:
                pass
        finally:
            # Drain faster while the worker is flooding the queue (generation start).
            delay = 40 if processed >= batch_limit else 80
            self.after(delay, self._poll_queue)

    def ui_call(self, fn) -> None:
        """Run fn on the UI thread, in order with worker log lines.

        From a worker this goes through _ui_queue (drained in batches by _poll_queue) instead of
        Tk's after(), which costs a cross-thread round trip per call and floods the event loop.
        """
        if threading.current_thread() is threading.main_thread():
            self.after(0, fn)
        else:
            self._ui_queue.put(("call", fn))

    def ui_latest(self, key: str, fn) -> None:
        """Like ui_call, but only the newest fn per key runs (once per drain, ~every 80 ms).

        For progress bars/status text: a render reporting hundreds of ticks a second repaints once per drain.
        """
        with self._ui_latest_lock:
            self._ui_latest[key] = fn

    def _drain_ui_latest(self) -> None:
        if not self._ui_latest:
            return
        with self._ui_latest_lock:
            pending = list(self._ui_latest.values())
            self._ui_latest.clear()
        for fn in pending:
            try:
                fn()
            except Exception:
                self._append_log(f"[UI] Progress update error:\n{traceback.format_exc()}\n")

    def _end_generate_run(self) -> None:
        self._running = False
        self.cancel_btn.grid_forget()
        self._flush_log_disk()
        # Force issues drawer rebuild now that the run is idle.
        self._qa_ui_dirty = True
        self._flush_qa_ui()
        if self._issues_visible:
            self._rebuild_issues()
        self._sync_primary_cta()

    def _on_assets_partial(self, payload: dict) -> None:
        try:
            from learning.events import note_assets_outcome as _lrn
            _lrn(self, False, (payload or {}).get("ready"), (payload or {}).get("total"))
        except Exception:
            pass
        tracking_run, self._normal_tracking = self._normal_tracking, None
        self._track_generation_end(
            tracking_run, "failed", category="asset",
            message=f"Render stopped: {payload.get('ready', '?')}/{payload.get('total', '?')} scenes ready",
        )
        self._end_generate_run()
        snap = self._qa_snapshot()
        self.progress.set(snap.progress)
        self.status_var.set(snap.header)
        self._append_log(
            f"\n⚠ {snap.header}. Use Go to error, Retry all or Use alternatives. "
            "Successful assets were kept. History log is not current status.\n"
        )
        self._refresh_cleanup_button(defer=True)
        self._goto_workflow_view("visual_plan")
        self._open_issues_drawer()
        messagebox.showinfo(
            "Scenes need attention",
            f"{snap.header}\n{snap.health_label}\n\n"
            "Successful assets were kept. Open Issues for Retry failed / Retry selected.",
        )

    def _on_assets_complete(self, payload: dict) -> None:
        try:
            from learning.events import note_assets_outcome as _lrn
            _lrn(self, True, (payload or {}).get("ready"), (payload or {}).get("total"))
        except Exception:
            pass
        self._end_generate_run()
        snap = self._qa_snapshot()
        ready = int((payload or {}).get("ready") or (snap.ready if snap else 0))
        total = int((payload or {}).get("total") or (snap.total if snap else 0))
        self.progress.set(1.0 if total and ready >= total else (snap.progress if snap else 1.0))
        self.status_var.set(f"Assets ready — {ready}/{total}")
        self._append_log(
            f"\n✓ Assets ready ({ready}/{total}). "
            "Import a voiceover if needed, then click Render Video.\n"
        )
        self._refresh_cleanup_button(defer=True)
        self._log_visual_qa_report()
        self._goto_workflow_view("audio")

    def _log_visual_qa_report(self) -> None:
        try:
            from visual_qa import build_project_report

            mgr = getattr(self, "_asset_manager", None)
            report = build_project_report(
                self._scene_rows,
                self._asset_results,
                images_dir=mgr.images_dir if mgr else None,
                coverage_by_scene=getattr(mgr, "coverage_by_scene", None) if mgr else None,
                selection_history=getattr(mgr, "selection_history", None) if mgr else None,
                resolved=getattr(self, "_resolved_style", None),
                settings=self._gemini_settings(),
            )
            self._append_log("\n" + "\n".join(report.summary_lines()) + "\n")
            from scene_recovery import scene_key as _sk

            self._visual_qa_results = {
                _sk(str(qa.scene_number)): qa
                for qa in report.results
            }
        except Exception as exc:
            self._append_log(f"\n[VQA] Report skipped: {exc}\n")

    def _on_fix_all_visual_issues(self) -> None:
        if not self._scene_rows:
            return
        if self.generation_mode == "weather":
            messagebox.showinfo("Fix All Issues", "Not available for Weather. Use Retry or Change source on the affected clip(s) instead.")
            return
        if self.generation_mode in ("pakmap", "hybrid", "starmap", "whatif"):
            messagebox.showinfo(
                "Fix All Issues",
                "Not available for pakMap, Hybrid Map, StarMap or What If. Use Retry or Change source on the affected picture(s) instead.",
            )
            return
        if self.generation_mode == "overscaled":
            # This button's VQA/report system (visual_qa.build_project_report
            # below) is normal-CSV-workflow-only and has no scene_graph
            # concept — it also used self.images_var here (never populated
            # for Overscaled/Exp Solar) instead of the overscaled-aware
            # _scene_action_images_dir(), so it silently built an
            # AssetManager rooted at an empty path. Rather than doing
            # something wrong against the wrong directory, tell the
            # operator plainly instead: Change Source (Src) already covers
            # per-scene/bulk source fixes for this workflow today.
            messagebox.showinfo(
                "Fix All Issues",
                "Not available yet for Overscaled/Exp Solar. Use Src (Change Source) "
                "on the affected scene(s) instead.",
            )
            return
        mgr = self._ensure_asset_manager(Path(self.images_var.get()))

        self.status_var.set("Fixing visual QA issues…")
        self.fix_all_vqa_btn.configure(state="disabled")

        def work():
            try:
                from scene_recovery import scene_key as _sk
                from visual_qa import build_project_report, fix_all_issues

                report = build_project_report(
                    self._scene_rows,
                    self._asset_results,
                    images_dir=mgr.images_dir,
                    coverage_by_scene=mgr.coverage_by_scene,
                    selection_history=mgr.selection_history,
                    resolved=getattr(self, "_resolved_style", None),
                )
                qa_map = {_sk(str(qa.scene_number)): qa for qa in report.results}
                allocation = None
                if self._visual_plan and getattr(self._visual_plan, "allocation", None):
                    allocation = self._visual_plan.allocation
                elif self._workspace is not None:
                    plan = self._workspace.read_visual_plan_json()
                    if isinstance(plan, dict):
                        allocation = plan.get("allocation")

                fix_report = fix_all_issues(
                    mgr,
                    self._scene_rows,
                    qa_map,
                    self._asset_results,
                    allocation=allocation,
                    max_attempts=2,
                    log=lambda m: self._ui_queue.put(("log", m + "\n")),
                )
                self.after(0, lambda a=allocation: self._persist_qa_flow_spend(a))
                self.after(0, lambda: self._on_fix_all_visual_issues_done(fix_report))
            except Exception as exc:
                msg = str(exc)
                self.after(0, lambda m=msg: self._on_fix_all_visual_issues_failed(m))

        threading.Thread(target=work, daemon=True).start()

    def _persist_qa_flow_spend(self, allocation) -> None:
        """Write the cumulative QA Flow-video spend back to the saved plan.

        Without this the paid ceiling would reset on the next app launch and
        a stubborn project could keep buying fresh credits, one session at a
        time. Best-effort: never let bookkeeping break the fix itself.
        """
        if not isinstance(allocation, dict) or self._workspace is None:
            return
        try:
            plan = self._workspace.read_visual_plan_json()
            if not isinstance(plan, dict):
                return
            stored = plan.get("allocation")
            if not isinstance(stored, dict):
                return
            from visual_qa.fix_engine import QA_FLOW_SPEND_KEY

            spend = allocation.get(QA_FLOW_SPEND_KEY)
            if spend is None or stored.get(QA_FLOW_SPEND_KEY) == spend:
                return
            stored[QA_FLOW_SPEND_KEY] = spend
            self._workspace.save_visual_plan_json(plan)
        except Exception as exc:
            self._append_log(f"[VQA] Could not record Flow credit spend: {exc}\n")

    def _on_fix_all_visual_issues_done(self, fix_report) -> None:
        self._sync_scene_statuses_from_results()
        self._refresh_qa_ui()
        self._log_visual_qa_report()
        self.status_var.set(
            f"VQA fix — {fix_report.fixed} fixed, "
            f"{fix_report.still_weak} weak, {fix_report.still_fail} fail"
        )
        if getattr(self, "fix_all_vqa_btn", None) is not None:
            self.fix_all_vqa_btn.configure(state="normal")
        messagebox.showinfo(
            "Fix All Issues",
            f"Targeted {fix_report.targeted} scene(s).\n"
            f"Fixed: {fix_report.fixed}\n"
            f"Still weak: {fix_report.still_weak}\n"
            f"Still fail: {fix_report.still_fail}\n"
            f"Flow regenerations: {fix_report.flow_regenerations}\n"
            f"Paid Flow video credits used: {getattr(fix_report, 'flow_credits_spent', 0)}",
        )

    def _on_fix_all_visual_issues_failed(self, message: str) -> None:
        self.status_var.set("Ready")
        if getattr(self, "fix_all_vqa_btn", None) is not None:
            self.fix_all_vqa_btn.configure(state="normal")
        messagebox.showerror("Fix All Issues", message)

    def _apply_progress_event(self, evt) -> None:
        """PHASE 9: consume a structured ProgressEvent (see progress_events.py),
        mapping it onto the existing progress bar / status label rather than
        adding new UI. Rendering/mux are the only producers today (per-scene
        granularity); other phases still rely on the marker-based
        ``_maybe_update_progress`` below. Also feeds the Export workspace's
        plain-language progress text (Phase 2 spec item P)."""
        try:
            phase = getattr(evt, "phase", None)
            percent = getattr(evt, "percent", None)
            message = getattr(evt, "message", "") or ""
            scene_id = getattr(evt, "scene_id", None)
            eta = getattr(evt, "eta_seconds", None)
            current = getattr(evt, "current", None)
            total = getattr(evt, "total", None)
            status = getattr(evt, "status", None)
            if phase == "rendering" and percent is not None:
                # Interpolate within the existing [3/4]→[4/4] band (70%-95%).
                self.progress.set((70 + 0.25 * percent) / 100.0)
            elif phase == "mux" and percent is not None:
                self.progress.set((95 + 0.05 * percent) / 100.0)
            text = message
            if scene_id is not None:
                text = f"{text} (scene {scene_id})"
            if eta is not None and eta > 1:
                text = f"{text} — ~{int(eta)}s left"
            if text:
                self.status_var.set(text.strip())
            self._update_export_progress_text(phase, current, total, message, status)
        except Exception:
            pass

    def _update_export_progress_text(self, phase, current, total, message, status) -> None:
        """Plain-language Export workspace copy, e.g.:
            Rendering
            37 / 82 scenes
            Cache: 36 reused
        then "Finalizing video..." during mux — never raw FFmpeg output."""
        var = getattr(self, "_export_progress_var", None)
        if var is None:
            return
        if "(cached)" in (message or ""):
            self._render_cache_hits = getattr(self, "_render_cache_hits", 0) + 1
        if phase == "rendering" and current is not None and total is not None:
            hits = getattr(self, "_render_cache_hits", 0)
            cache_line = f"\nCache: {hits} reused" if hits else ""
            var.set(f"Rendering\n{int(current)} / {int(total)} scenes{cache_line}")
        elif phase == "mux":
            self._render_cache_hits = 0
            var.set("Finalizing video…" if status != "done" else "Done")

    def _maybe_update_progress(self, line: str) -> None:
        for marker, value in STAGE_PROGRESS.items():
            if marker in line:
                self.progress.set(value / 100.0)
                self.status_var.set(line.strip())
                break
        if "Done. Output:" in line:
            self.progress.set(1.0)

    def _on_finished(self, success: bool, message: str, cancelled: bool = False) -> None:
        tracking_run, self._normal_tracking = self._normal_tracking, None
        # The normal pipeline has no final-output check of its own, so the
        # tracker runs validate_rendered_output before counting (telemetry
        # only — this run's result shown below is unchanged).
        self._track_generation_end(
            tracking_run,
            "completed" if success else ("cancelled" if cancelled else "failed"),
            output_path=message if success else None, validated=False, message=message,
        )
        self._end_generate_run()
        shell = getattr(self, "_shell", None)
        if success:
            self.progress.set(1.0)
            self.status_var.set(f"Done — {message}")
            self._append_log(f"\n✓ Finished: {message}\n")
            self._last_output = message
            self._show_preview(message)
            self._goto_workflow_view("render")
            if shell is not None:
                shell.notify("Export completed", tone="success")
            messagebox.showinfo("Done", f"Video saved to:\n{message}")
            self._offer_cleanup_after_render()
        elif cancelled:
            self.status_var.set("Cancelled")
            self._append_log(f"\n○ Cancelled: {message}\n")
            if shell is not None:
                shell.notify("Export cancelled", tone="warning")
            messagebox.showinfo("Cancelled", message)
            self._refresh_cleanup_button(defer=True)
        else:
            self.status_var.set("Failed")
            self._append_log(f"\n✗ Error: {message}\n")
            if shell is not None:
                shell.notify("Export failed", tone="error")
            self._show_error_dialog(
                "Export failed",
                "The render could not finish. You can try again, or view technical details below.",
                message,
            )
            self._refresh_cleanup_button(defer=True)

    def _notify(self, message: str, *, tone: str = "info", duration_ms: int = 5000) -> None:
        """A short notice at the bottom of the window (the shell's Toast): what the app fixed or did on its own.
        Never raises: the same text is always in the Activity log too."""
        try:
            self._shell.toast.show(message, tone=tone, duration_ms=duration_ms)
        except Exception:
            pass

    def _show_error_dialog(self, title: str, summary: str, details: str) -> None:
        """Professional error UX (spec item 19): a plain-language summary
        up front, raw technical text (paths, exception text) tucked behind
        a collapsible Details section rather than shown as the primary
        experience. Falls back to the plain messagebox if the dialog
        itself can't be built for any reason."""
        try:
            from ui.widgets import CollapsibleSection
            import ui.theme as T

            win = ctk.CTkToplevel(self)
            win.title(title)
            win.geometry("480x320")
            win.minsize(380, 220)
            win.configure(fg_color=T.BG)
            win.grab_set()
            ctk.CTkLabel(
                win, text=title, font=ctk.CTkFont(size=T.FONT_WORKSPACE_TITLE[0], weight="bold"),
                text_color=T.DANGER, anchor="w",
            ).pack(fill="x", padx=T.SPACE_LG, pady=(T.SPACE_LG, T.SPACE_XS))
            ctk.CTkLabel(
                win, text=summary, font=ctk.CTkFont(size=T.FONT_CONTROL_LABEL[0]),
                text_color=T.TEXT, anchor="w", justify="left", wraplength=430,
            ).pack(fill="x", padx=T.SPACE_LG, pady=(0, T.SPACE_MD))
            section = CollapsibleSection(win, "Details", expanded=False)
            section.pack(fill="both", expand=True, padx=T.SPACE_LG)
            details_box = ctk.CTkTextbox(
                section.body, height=140, 
                font=ctk.CTkFont(size=T.FONT_METADATA[0]), wrap="word",
            )
            details_box.pack(fill="both", expand=True, pady=(T.SPACE_XS, 0))
            details_box.insert("1.0", details or "(no further details)")
            details_box.configure(state="disabled")
            actions = ctk.CTkFrame(win, fg_color="transparent")
            actions.pack(fill="x", padx=T.SPACE_LG, pady=T.SPACE_LG)
            from ui.error_actions import fix_prompt as _fix_prompt, is_plan_error as _is_plan_error, needs_attention as _needs_attention

            _kind = "attention" if _needs_attention([details]) else ("plan" if _is_plan_error([details]) else "")
            if _kind == "attention":
                # Missing pictures are fixed per scene in the Visual Plan; Retry alone re-fetches the same not-found searches.
                def _to_visual_plan() -> None:
                    win.destroy()
                    self._goto_workflow_view("visual_plan")
                    self._open_issues_drawer()

                ctk.CTkButton(
                    actions, text="Fix in Visual Plan", height=T.CONTROL_H, width=140,
                    fg_color=T.ACCENT, hover_color=T.ACCENT_HOV, text_color=T.ACCENT_DARK, command=_to_visual_plan,
                ).pack(side="left")
            elif _kind == "plan":
                # The CSV must change: Retry would fail the same way (real logs: the same anchor error three presses in a row).
                copied = ctk.StringVar(value="")

                def _copy_fix() -> None:
                    try:
                        style = self._active_style()
                    except Exception:
                        style = ""
                    self.clipboard_clear()
                    self.clipboard_append(_fix_prompt(style, [details]))
                    copied.set("Copied: paste it into the AI with your CSV, then load the fixed CSV.")

                ctk.CTkButton(
                    actions, text="Copy fix prompt", height=T.CONTROL_H, width=130,
                    fg_color=T.ACCENT, hover_color=T.ACCENT_HOV, text_color=T.ACCENT_DARK, command=_copy_fix,
                ).pack(side="left")
                ctk.CTkLabel(win, textvariable=copied, font=ctk.CTkFont(size=T.FONT_METADATA[0]), text_color=T.MUTED,
                             anchor="w", justify="left", wraplength=430).pack(fill="x", padx=T.SPACE_LG, before=actions)
            ctk.CTkButton(
                actions, text="Retry", height=T.CONTROL_H, width=100,
                fg_color=T.ACCENT, hover_color=T.ACCENT_HOV, text_color=T.ACCENT_DARK,
                command=lambda: (win.destroy(), self._on_generate()),
            ).pack(side="left")
            _retry = actions.winfo_children()[-1]
            if _kind == "plan":
                _retry.destroy()   # the CSV must change first: Retry would fail the same way
            elif _kind == "attention":   # still useful after a network hiccup, but no longer the main action
                _retry.configure(fg_color="transparent", border_width=1, border_color=T.BORDER, text_color=T.TEXT)
                _retry.pack_configure(padx=(T.SPACE_SM, 0))
            ctk.CTkButton(
                actions, text="Dismiss", height=T.CONTROL_H, width=100,
                fg_color="transparent", border_width=1, border_color=T.BORDER,
                text_color=T.TEXT, command=win.destroy,
            ).pack(side="left", padx=(T.SPACE_SM, 0))
        except Exception:
            messagebox.showerror(title, details or summary)
        self._refresh_qa_ui(immediate=True)

    def _show_preview(self, video_path: str) -> None:
        """Extract a thumbnail frame via ffmpeg and reveal the preview panel.

        PHASE 8: checks the in-process thumbnail cache first — if this exact
        file (by path/size/mtime) was already thumbnailed this session, its
        bytes are reused and ffmpeg is not re-invoked.

        The ffmpeg extraction + PIL decode run on a background thread — this
        was previously synchronous on the GUI thread and ran on every
        completed render (cache miss every time, since the output file is
        new each render), freezing the UI right after every successful
        render/preview. Only the final CTkImage creation + widget layout
        (Tk calls, must stay on the GUI thread) are posted back via after(0)."""
        import io
        import tempfile as _tmp

        video_p = Path(video_path)
        cache_key = _video_identity(video_p)
        thumb_bytes: Optional[bytes] = (
            _THUMBNAIL_CACHE.get(cache_key) if cache_key is not None else None
        )

        def worker(thumb_bytes=thumb_bytes):
            thumb = Path(_tmp.mktemp(suffix=".jpg"))
            if thumb_bytes is None:
                ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
                try:
                    from providers import hidden_subprocess

                    hidden_subprocess.run(
                        [
                            ffmpeg, "-y",
                            "-ss", "1",           # seek to 1 s for a more interesting frame
                            "-i", video_path,
                            "-vframes", "1",
                            "-q:v", "3",
                            str(thumb),
                        ],
                        capture_output=True, timeout=15,
                    )
                except Exception:
                    return

                if not thumb.is_file():
                    return

                try:
                    thumb_bytes = thumb.read_bytes()
                    if cache_key is not None and thumb_bytes:
                        _THUMBNAIL_CACHE[cache_key] = thumb_bytes
                except OSError:
                    thumb_bytes = None

            try:
                from PIL import Image

                img = (
                    Image.open(io.BytesIO(thumb_bytes)).convert("RGB")
                    if thumb_bytes
                    else Image.open(thumb).convert("RGB")
                )
                thumb.unlink(missing_ok=True)
            except Exception:
                thumb.unlink(missing_ok=True)
                return

            self.after(0, lambda img=img: self._apply_preview_image(img))

        threading.Thread(target=worker, daemon=True).start()

    def _apply_preview_image(self, img) -> None:
        """GUI-thread half of _show_preview: CTkImage creation + layout."""
        try:
            # Determine display size: fill available width keeping 16:9 ratio
            panel_w = self._right_panel.winfo_width() - 40
            if panel_w < 100:
                panel_w = 520   # fallback before widget is measured
            vid_w, vid_h = img.size
            ratio = vid_h / max(vid_w, 1)
            disp_w = min(panel_w, 600)
            disp_h = int(disp_w * ratio)

            self._prev_image = ctk.CTkImage(
                light_image=img,
                dark_image=img,
                size=(disp_w, disp_h),
            )
            self._thumb_label.configure(image=self._prev_image)

            # Grid the preview panel (row=4) so the log (row=3) shrinks to ~50%
            self._preview_panel.grid(
                row=4, column=0, sticky="nsew", padx=16, pady=(8, 12)
            )
            # Ensure equal row weights so log and preview each get ~half
            self._right_panel.grid_rowconfigure(3, weight=1)
            self._right_panel.grid_rowconfigure(4, weight=1)
        except Exception:
            pass

    def _latest_final_video(self) -> Optional[Path]:
        """The newest finished video in the open project's final folder (every style saves there), or None."""
        ws = self._workspace
        if ws is None:
            return None
        try:
            vids = [p for p in Path(ws.final_dir).glob("*.mp4") if p.is_file() and p.stat().st_size >= 1024]
        except OSError:
            return None
        return max(vids, key=lambda p: p.stat().st_mtime) if vids else None

    def _open_in_player(self) -> None:
        """Open the generated video in the system default player."""
        if not self._last_output:
            # The Export page enables Play for its "Last output" too (this session's output path, or the newest video in the
            # project's final folder after reopening a project): play that one instead of doing nothing.
            cand = self.output_var.get().strip()
            latest = self._latest_final_video()
            if cand and Path(cand).is_file():
                self._last_output = cand
            elif latest is not None:
                self._last_output = str(latest)
            else:
                messagebox.showinfo("Play video", "There is no finished video in this project yet: render one first.")
        if not self._last_output:
            return
        p = Path(self._last_output)
        if not p.is_file():
            messagebox.showwarning("Not found", f"File not found:\n{self._last_output}")
            return
        try:
            if sys.platform == "darwin":
                subprocess.Popen(["open", str(p)])
            elif sys.platform == "win32":
                os.startfile(str(p))   # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(p)])
        except Exception as exc:
            messagebox.showerror("Cannot open", f"No app could open:\n{p}\n\n{exc}")

    def _open_uploads(self) -> None:
        """The Uploads page (ui/uploads_view.py): YouTube channels and the uploading computer. Opened from Tools, not the sidebar."""
        self._shell.navigate("uploads")

    def _open_output_folder(self) -> None:
        """Open the folder that contains the generated video (selects the file when possible)."""
        if not self._last_output:
            # Nothing rendered in this session yet: the button used to do nothing although it looks enabled. Open the
            # project's finished-videos folder (final/), where every style saves its video; without a project, say why.
            if self._workspace is None:
                messagebox.showinfo("Open output folder", "Open or create a project first: its videos are saved in its final folder.")
                return
            self._open_folder_path(Path(self._workspace.final_dir))
            return
        if not self._last_output:
            return
        p = Path(self._last_output)
        folder = p.parent if p.exists() else Path(self._last_output).parent
        if not folder.is_dir():
            messagebox.showwarning("Not found", f"Folder not found:\n{folder}")
            return
        try:
            if sys.platform == "darwin":
                if p.is_file():
                    subprocess.Popen(["open", "-R", str(p)])
                else:
                    subprocess.Popen(["open", str(folder)])
            elif sys.platform == "win32":
                if p.is_file():
                    # Two-arg form: "/select," + path — survives spaces in the path.
                    subprocess.Popen(["explorer", "/select,", str(p)])
                else:
                    os.startfile(str(folder))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(folder)])
        except Exception as exc:
            messagebox.showerror("Cannot open folder", str(exc))

    def _clear_log(self) -> None:
        self._log_backlog.clear()
        self._log_ui_buf.clear()
        self._log_disk_buf.clear()
        self._log_disk_scheduled = False
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")

    _RUN_FLAGS = ("_running", "_overscaled_running", "_hybrid_running", "_starmap_running", "_pakmap_running", "_weather_running", "_whatif_running",
                  "_war_running", "_health_running")
    _RUN_FLAGS = _RUN_FLAGS + ("_pt_running", "_rt_running")   # Product Trailer: the stall watchdog and quit guard see it too
    _RUN_FLAGS = _RUN_FLAGS + ("_rc_running",)   # Roblox Cinema likewise
    _RUN_FLAGS = _RUN_FLAGS + ("_vm_running",)   # Voxel Map likewise
    _RUN_FLAGS = _RUN_FLAGS + ("_ct_running",)   # City Timelapse likewise
    _RUN_FLAGS = _RUN_FLAGS + ("_tt_running",)   # Toon Tales likewise
    _RUN_FLAGS = _RUN_FLAGS + ("_tv_running",)   # Toy Vehicles likewise
    _RUN_FLAGS = _RUN_FLAGS + ("_av_running",)   # Aviation likewise
    _RUN_FLAGS = _RUN_FLAGS + ("_gl_running",)   # Game Launch likewise
    _RUN_FLAGS = _RUN_FLAGS + ("_oc_running",)   # Ocean Predators likewise
    _RUN_FLAGS = _RUN_FLAGS + ("_pc_running",)   # Motivation likewise
    _RUN_FLAGS = _RUN_FLAGS + ("_kl_running",)   # Kids Learn likewise
    _RUN_FLAGS = _RUN_FLAGS + ("_rh_running",)   # Rules Horror likewise
    _RUN_FLAGS = _RUN_FLAGS + ("_rs_running",)   # Reddit Shorts likewise
    _RUN_FLAGS = _RUN_FLAGS + ("_rx_running",)   # Reaction Compilation likewise
    # Food Files, Skin Care, Kids Stories, Prepper Host, Home Countdown, Doodle, Stickman, Senior Trivia, AI Director likewise
    _RUN_FLAGS = _RUN_FLAGS + ("_ff_running", "_sk_running", "_ks_running", "_ph_running", "_hcd_running", "_ds_running", "_sm_running", "_st_running", "_ad_running")

    def _heartbeat(self) -> None:
        """Every 30 s while a Generate runs: when nothing was logged for 30 s, say it is still working and for how long
        (transcribing a long voiceover, a big download or a render step can be quiet for minutes and look frozen)."""
        try:
            now = time.monotonic()
            running = any(getattr(self, f, False) for f in self._RUN_FLAGS)
            if not running:
                self._run_started_at = None
            else:
                if getattr(self, "_run_started_at", None) is None:
                    self._run_started_at = now
                if now - getattr(self, "_last_log_at", now) >= 30:
                    el = int(now - self._run_started_at)
                    step = (getattr(self, "_last_log_line", "") or "").strip()[:90]
                    self._append_log(f"… still working ({el // 60}:{el % 60:02d} so far){': ' + step if step else ''}\n")
                    self._last_log_line = step          # the heartbeat itself is not the step
        finally:
            self.after(30000, self._heartbeat)

    def _append_log(self, text: str) -> None:
        if threading.current_thread() is not threading.main_thread():
            # Tk is single-threaded: hand a worker's line to the UI queue (drained in order by _poll_queue).
            self._ui_queue.put(("log", text))
            return
        line = (text or "").strip().split("\n")[-1].strip()
        self._last_log_at = time.monotonic()
        if not getattr(self, "_heartbeat_on", False):     # started by the first log line (every Generate begins with one)
            self._heartbeat_on = True
            self.after(30000, self._heartbeat)
        if line and not line.startswith("… still working"):
            self._last_log_line = line
            self._last_real_log_at = self._last_log_at   # the stall watchdog's "quiet since" (heartbeat lines do not count)
        if line:
            try:
                self.status_line_var.set(line[:140])
            except Exception:
                pass
        if self._workspace is not None:
            self._log_disk_buf.append(text)
            if len(self._log_disk_buf) >= 40:
                self._flush_log_disk()
            else:
                self._schedule_log_disk_flush()
        if not self._log_visible:
            self._log_backlog.append(text)
            if len(self._log_backlog) > 400:
                self._log_backlog = self._log_backlog[-300:]
            return
        # Batch widget writes: Text.see("end") re-lays out the whole log, so one
        # insert per ~50 ms instead of one per line keeps the UI responsive while
        # style pipelines stream hundreds of lines.
        self._log_ui_buf.append(text)
        if not self._log_ui_scheduled:
            self._log_ui_scheduled = True
            self.after(self._LOG_UI_FLUSH_MS, self._flush_log_ui)

    _LOG_UI_FLUSH_MS = 50
    # On-screen log cap. Only applied when the project log on disk has every
    # line (a workspace is open); the full log stays in the project folder.
    _LOG_VIEW_MAX_LINES = 20000
    _LOG_VIEW_KEEP_LINES = 15000

    def _flush_log_ui(self) -> None:
        self._log_ui_scheduled = False
        if not self._log_ui_buf:
            return
        chunk = "".join(self._log_ui_buf)
        self._log_ui_buf.clear()
        if not self._log_visible:
            self._log_backlog.append(chunk)
            return
        self.log_box.configure(state="normal")
        self.log_box.insert("end", chunk)
        if self._workspace is not None:
            try:
                lines = int(str(self.log_box.index("end-1c")).split(".")[0])
            except (ValueError, tk.TclError):
                lines = 0
            if lines > self._LOG_VIEW_MAX_LINES:
                cut = lines - self._LOG_VIEW_KEEP_LINES
                self.log_box.delete("1.0", f"{cut + 1}.0")
                self.log_box.insert("1.0", "… earlier lines are in the project log file …\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _dump_performance_diagnostics(self) -> None:
        """Hidden support hook — set VIDEOGEN_DUMP_DIAGNOSTICS=1."""
        try:
            from hardware.diagnostics import format_diagnostics_text

            text = format_diagnostics_text()
            self._append_log(text + "\n")
        except Exception as exc:
            self._append_log(f"[DIAG] unavailable ({exc})\n")

    def _ensure_sfx_ready(self) -> None:
        """Copy bundled SFX + ambience into ~/.videogen/sfx when empty/incomplete."""
        if self._sfx_ready:
            return
        try:
            from sfx.seed import bundled_sfx_inventory, count_resolvable_sfx, ensure_sfx_library

            inv = bundled_sfx_inventory()
            ensure_sfx_library()
            n = count_resolvable_sfx()
            self._sfx_ready = True
            if inv.get("ok"):
                self._append_log(
                    f"[SFX] Library ready: {n} sounds "
                    f"(bundled {inv.get('wav_count')} wavs incl. ambience)\n"
                )
            elif n == 0:
                self._append_log(
                    "[SFX] Warning: no bundled SFX/ambience found — "
                    "Smart Editing sounds will be silent.\n"
                )
            else:
                self._append_log(f"[SFX] Library ready: {n} sounds\n")
        except Exception as exc:
            self._append_log(f"[SFX] Seed skipped ({exc})\n")
            # Allow retry next time
            self._sfx_ready = False

    def _on_close(self) -> None:
        try:
            from ui import jobs as _jobs
            busy_bits = [j.label for j in _jobs.running(self)]   # every style's job, not only Generate
        except Exception:
            _jobs = None
            busy_bits = ["asset generation / render"] if self._running else []
        if busy_bits:
            if not messagebox.askyesno(
                "Quit?",
                "Still running: " + ", ".join(busy_bits) + ".\n\n"
                "Quit anyway? In-flight work will be interrupted.",
            ):
                return
            if _jobs is not None:
                _jobs.stop_all(self)            # let each style stop its own workers before the window goes
        try:
            self._flush_log_disk()
        except Exception:
            pass
        try:
            if self._running and self._asset_manager is not None:
                self._asset_manager.request_cancel()
        except Exception:
            pass
        try:
            self._stop_voice_playback()
        except Exception:
            pass
        # Lifecycle only — do not change Flow API / concurrency / GENERATE lock.
        try:
            mgr = self._flow_engine_manager
            if mgr is not None:
                mgr.stop()
        except Exception:
            pass
        try:
            from providers.youtube.acquisition import shutdown_client

            shutdown_client()
        except Exception:
            pass
        # Terminate owned FFmpeg/helper children registered during this session.
        try:
            from hardware.process_registry import get_registry

            get_registry().terminate_all(grace_s=1.5)
        except Exception:
            pass
        self.destroy()


_SINGLE_INSTANCE_MUTEX = None  # kept alive for the process lifetime


def _acquire_single_instance_lock_windows() -> bool:
    """Windows-only guard against duplicate launches.

    Each instance independently starts its own Flow engine + Chrome fleet
    (confirmed: a single leftover instance accumulated ~50 orphaned chrome.exe
    processes). A double-click while the app is still opening is the common
    trigger on Windows. No-op elsewhere — macOS behavior is unchanged.
    """
    if sys.platform != "win32":
        return True
    global _SINGLE_INSTANCE_MUTEX
    try:
        import ctypes

        ERROR_ALREADY_EXISTS = 183
        handle = ctypes.windll.kernel32.CreateMutexW(
            None, False, "Global\\SemanticYTStudio_SingleInstance"
        )
        if ctypes.windll.kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
            return False
        _SINGLE_INSTANCE_MUTEX = handle
        return True
    except Exception:
        return True  # never block launch over a guard failing


def main() -> None:
    # Re-assert Windows console hiding (frozen builds / late imports of yt-dlp).
    _hidden_subprocess.install()
    if os.environ.get("SYT_STARTUP_CHECK"):   # packaged-build check (CI): imports, ffmpeg, Node, templates, SFX; no window
        from startup_check import run as _startup_check
        raise SystemExit(_startup_check(os.environ["SYT_STARTUP_CHECK"], ffmpeg=ensure_ffmpeg_on_path))
    try:   # no worker thread ever waits on Tk to clean up a variable or image (a deadlock froze the app, 2026-10-19)
        from tk_thread_guard import install as _guard_tk_cleanups
        _guard_tk_cleanups()
    except Exception:
        pass
    _configure_macos_dock_name()
    _install_output_router()                   # before any job: one permanent stdout/stderr that routes by thread
    if not _acquire_single_instance_lock_windows():
        if os.environ.get("SYT_AUTORUN"):   # no one can click a dialog here: say why in the job's status and quit
            try:
                from autorun.job import Status as _AutorunStatus
                _AutorunStatus(os.environ["SYT_AUTORUN"]).set(state="failed", message="the app is already open; close it and start again")
            except Exception:
                pass
            return
        messagebox.showwarning(
            "Semantic YT Studio",
            "Semantic YT Studio is already running.\n\n"
            "Check your taskbar for the existing window.",
        )
        return
    ensure_ffmpeg_on_path()
    app = VideoGeneratorApp()
    _start_freeze_helpers(app)
    try:   # a stuck download or media tool never freezes a Generate: stopped after minutes with no progress, report saved
        from stall_guard import install_for_app as _install_stall_watchdog
        app._stall_watchdog = _install_stall_watchdog(app)
    except Exception:
        pass
    if os.environ.get("SYT_AUTORUN"):   # make_video.py: a job file (style, voiceover, script, CSV) run through the app's own buttons (autorun/driver.py)
        from autorun.driver import attach as _autorun_attach
        _autorun_attach(app, os.environ["SYT_AUTORUN"])
    app.mainloop()


if __name__ == "__main__":
    # Frozen .app: Whisper/ctranslate2 may spawn workers. Without freeze_support,
    # those children re-run this file and open a second GUI window.
    multiprocessing.freeze_support()
    if multiprocessing.current_process().name != "MainProcess":
        raise SystemExit(0)
    import script_runner as _script_runner   # `<app> --run-script tool.py ...`: a tool script in its own process, no window
    _script_runner.dispatch()
    main()
