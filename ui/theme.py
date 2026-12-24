"""Shared design tokens for Semantic YT Studio (Phase 2: dark/light/system).

Every existing named constant below (BG, PANEL, TEXT, ACCENT, ...) is kept —
nothing that already reads ``T.BG`` etc. needs to change — but each one is
now *derived* from a semantic token table (``LIGHT`` / ``DARK``) selected by
the persisted appearance mode, instead of being a single hardcoded hex
value. System (follow the OS light/dark setting) is the default when no
preference is saved yet.

Persistence reuses app.py's existing ``settings.json`` store (same file as
the Pexels/Gemini keys) under the ``"theme_mode"`` key — no new persistence
mechanism. To avoid a circular import with app.py, this module reads/writes
that one key with its own tiny, independent helpers.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

MODES = ("dark", "light", "system")


def _settings_path() -> Path:
    """Same file app.py's load_settings()/save_settings() use. Duplicated
    (not imported) deliberately: app.py imports ui.theme, so importing app
    from here would be circular."""
    try:
        frozen = bool(getattr(__import__("sys"), "frozen", False))
    except Exception:
        frozen = False
    base = Path.home() / ".videogen" if frozen else Path(__file__).resolve().parent.parent
    return base / "settings.json"


def _read_saved_mode() -> Optional[str]:
    try:
        path = _settings_path()
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        mode = data.get("theme_mode") if isinstance(data, dict) else None
        return mode if mode in MODES else None
    except (OSError, ValueError, TypeError):
        return None


def _write_saved_mode(mode: str) -> None:
    try:
        path = _settings_path()
        data = {}
        if path.is_file():
            try:
                loaded = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    data = loaded
            except (OSError, ValueError):
                data = {}
        data["theme_mode"] = mode
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".theme.tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        pass


def _detect_system_mode() -> str:
    """Best-effort OS appearance detection. Falls back to dark — the
    project's long-standing default — whenever detection isn't available,
    never guesses light."""
    try:
        import darkdetect  # optional; not a new hard dependency

        resolved = darkdetect.theme()
        if resolved and str(resolved).lower() == "light":
            return "light"
        return "dark"
    except Exception:
        pass
    try:
        import subprocess
        import sys

        if sys.platform == "darwin":
            out = subprocess.run(
                ["defaults", "read", "-g", "AppleInterfaceStyle"],
                capture_output=True, text=True, timeout=2,
            )
            # Key is absent entirely in Light mode -> non-zero exit, no stdout.
            return "dark" if "dark" in (out.stdout or "").strip().lower() else "light"
    except Exception:
        pass
    return "dark"


def _resolve(mode: str) -> str:
    return _detect_system_mode() if mode == "system" else mode


# ---------------------------------------------------------------------------
# Semantic token tables. Every group the Phase 2 spec calls for by name.
# ---------------------------------------------------------------------------

DARK = {
    "background": "#08090C",
    "surface": "#0E1015",
    "surface_alt": "#0B0C10",
    "surface_elevated": "#15171E",
    "surface_elevated_hover": "#1C1F28",
    "row_alt": "#111319",
    "border": "#22252E",
    "border_strong": "#323644",
    "text_primary": "#F4F5F8",
    "text_secondary": "#A7ADBC",
    "text_tertiary": "#8B92A3",
    "accent": "#5B5FEF",
    "accent_hover": "#4B4FDB",
    "accent_on_accent": "#FFFFFF",
    "accent_text": "#A3A9FF",
    "selected": "#191B36",
    "accent_border": "#3F43A3",
    "success": "#3DD68C",
    "success_bg": "#0D2118",
    "processing": "#5AA9FF",
    "queued": "#64748B",
    "warning": "#F5B544",
    "warning_bg": "#261D0C",
    "error": "#F26D6D",
    "error_bg": "#281416",
    "skipped": "#6B7280",
    "stepper_done": "#2F9E72",
    "hover": "#1C1F28",
    "disabled": "#363B4A",
    "timeline_bg": "#0B0C10",
    "track": "#13161C",
    "track_alt": "#101318",
    "clip_video": "#3D5080",
    "clip_image": "#3D5080",
    "clip_text": "#7C5CFA",
    "clip_graphics": "#C2664B",
    "clip_sfx": "#34A0A4",
    "clip_ambience": "#2F8F6E",
    "clip_music": "#B08900",
    "clip_voiceover": "#4F6BF6",
    "playhead": "#F26D6D",
    "family_general": "#161C30",
    "family_history": "#241F15",
    "family_space": "#1A1832",
    "family_theory": "#261C18",
    "family_stories": "#261824",
    "family_kids": "#14241C",
    "family_products": "#122229",
    "family_more": "#1A1C24",
    # family accent ink (icon glyphs, icon tiles, pills) from the Lovable mockup 2026-11-24
    "ink_general": "#8A93A8",
    "ink_history": "#D9785B",
    "ink_space": "#6C8CFF",
    "ink_theory": "#F5B748",
    "ink_stories": "#C46FD8",
    "ink_kids": "#4FC3E8",
    "ink_products": "#3DBE9C",
    "ink_more": "#8A93A8",
}

LIGHT = {
    "background": "#F4F5F7",
    "surface": "#FBFBFC",
    "surface_alt": "#F6F7F9",
    "surface_elevated": "#FFFFFF",
    "surface_elevated_hover": "#F0F1F5",
    "row_alt": "#F8F9FA",
    "border": "#E3E5EB",
    "border_strong": "#CDD1DA",
    "text_primary": "#0F1117",
    "text_secondary": "#4A5061",
    "text_tertiary": "#626879",
    "accent": "#4C55E0",
    "accent_hover": "#3E46C8",
    "accent_on_accent": "#FFFFFF",
    "accent_text": "#3F48D6",
    "selected": "#ECEEFE",
    "accent_border": "#B8BDF6",
    "success": "#0A7A55",
    "success_bg": "#E3F6EE",
    "processing": "#2F80D6",
    "queued": "#8891A0",
    "warning": "#8F5D0E",
    "warning_bg": "#FBF1DF",
    "error": "#BE3434",
    "error_bg": "#FBEAEA",
    "skipped": "#9AA1AD",
    "stepper_done": "#1F8F5E",
    "hover": "#F0F1F5",
    "disabled": "#C7CCD6",
    "timeline_bg": "#F6F7F9",
    "track": "#FFFFFF",
    "track_alt": "#F5F6F8",
    "clip_video": "#AAB8F0",
    "clip_image": "#AAB8F0",
    "clip_text": "#C8B8FA",
    "clip_graphics": "#F0B79F",
    "clip_sfx": "#9FE0E2",
    "clip_ambience": "#9FE0C0",
    "clip_music": "#F0D98C",
    "clip_voiceover": "#AAB8F0",
    "playhead": "#D64545",
    "family_general": "#E6EBFB",
    "family_history": "#F5EDDD",
    "family_space": "#ECE9FC",
    "family_theory": "#F7E9E3",
    "family_stories": "#F6E6F0",
    "family_kids": "#E2F2E8",
    "family_products": "#DFEFF4",
    "family_more": "#EBECF0",
    "ink_general": "#6B7386",
    "ink_history": "#C0583A",
    "ink_space": "#4766E0",
    "ink_theory": "#C68415",
    "ink_stories": "#A24BB8",
    "ink_kids": "#1F9BC4",
    "ink_products": "#1E9C7A",
    "ink_more": "#6B7386",
}

_TABLES = {"dark": DARK, "light": LIGHT}

# Resolved once at import time from the persisted preference — this is what
# lets app.py's own module-level color constants (copied from these at ITS
# import time) start correctly themed without any startup ordering hacks:
# ui.theme is always imported (and thus resolved) before app.py's later
# top-level lines copy these values. See ui/theme.py module docstring and
# the Phase 2 report's THEME section for the live-toggle scope note.
MODE = _read_saved_mode() or "light"  # white by default; the sun/moon button or Settings can still pick dark or system
_ACTIVE_MODE = _resolve(MODE)
_TOKENS = _TABLES[_ACTIVE_MODE]


def get_token(name: str) -> str:
    return _TOKENS.get(name, DARK.get(name, "#000000"))


_MIXES: set = set()   # every (color, base, amount) blended so far: a live light/dark switch remaps these too


def mix(color: str, base: str, amount: float, _record: bool = True) -> str:
    """``amount`` of ``color`` over ``base`` (both #RRGGBB): the tinted icon tiles and pills."""
    if _record and isinstance(color, str) and isinstance(base, str):
        _MIXES.add((color.upper(), base.upper(), amount))
    try:
        c = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
        b = [int(base[i:i + 2], 16) for i in (1, 3, 5)]
        return "#" + "".join(f"{round(b[k] + (c[k] - b[k]) * amount):02X}" for k in range(3))
    except (ValueError, IndexError, TypeError):
        return base


def family_ink(tint_token: str) -> str:
    """The accent ink for a family tint token (family_history -> ink_history)."""
    return get_token("ink_" + tint_token.replace("family_", "", 1))


def _apply_active_tokens() -> None:
    """(Re)bind every legacy T.XXX constant from the active token table."""
    global BG, PANEL, PANEL_ALT, CARD, CARD_HOVER, ROW_ALT, BORDER
    global TEXT, MUTED, ACCENT, ACCENT_HOV, ACCENT_DARK, ACCENT_SEL, ACCENT_BORDER
    global SUCCESS, PROCESSING, QUEUED, WARNING, DANGER, DANGER_BG, SKIPPED, STEPPER_DONE
    global HOVER, DISABLED, BORDER_STRONG, TEXT_TERTIARY, SUCCESS_BG, WARNING_BG
    global TIMELINE_BG, TRACK, TRACK_ALT, PLAYHEAD, ACCENT_TEXT
    global CLIP_VIDEO, CLIP_IMAGE, CLIP_TEXT, CLIP_GRAPHICS, CLIP_SFX, CLIP_AMBIENCE, CLIP_MUSIC, CLIP_VOICEOVER

    BG = _TOKENS["background"]
    PANEL = _TOKENS["surface"]
    PANEL_ALT = _TOKENS["surface_alt"]
    CARD = _TOKENS["surface_elevated"]
    CARD_HOVER = _TOKENS["surface_elevated_hover"]
    ROW_ALT = _TOKENS["row_alt"]
    BORDER = _TOKENS["border"]
    TEXT = _TOKENS["text_primary"]
    MUTED = _TOKENS["text_secondary"]
    ACCENT = _TOKENS["accent"]
    ACCENT_HOV = _TOKENS["accent_hover"]
    ACCENT_DARK = _TOKENS["accent_on_accent"]
    ACCENT_SEL = _TOKENS["selected"]
    ACCENT_BORDER = _TOKENS["accent_border"]
    # Accent-coloured TEXT (links, active labels): lighter than ACCENT in dark mode, which is a fill
    # colour tuned for white text on it. One colour cannot pass 4.5:1 in both roles.
    ACCENT_TEXT = _TOKENS["accent_text"]
    SUCCESS = _TOKENS["success"]
    PROCESSING = _TOKENS["processing"]
    QUEUED = _TOKENS["queued"]
    WARNING = _TOKENS["warning"]
    DANGER = _TOKENS["error"]
    DANGER_BG = _TOKENS["error_bg"]
    SKIPPED = _TOKENS["skipped"]
    STEPPER_DONE = _TOKENS["stepper_done"]
    HOVER = _TOKENS["hover"]
    DISABLED = _TOKENS["disabled"]
    BORDER_STRONG = _TOKENS["border_strong"]
    TEXT_TERTIARY = _TOKENS["text_tertiary"]
    SUCCESS_BG = _TOKENS["success_bg"]
    WARNING_BG = _TOKENS["warning_bg"]
    TIMELINE_BG = _TOKENS["timeline_bg"]
    TRACK = _TOKENS["track"]
    TRACK_ALT = _TOKENS["track_alt"]
    PLAYHEAD = _TOKENS["playhead"]
    CLIP_VIDEO = _TOKENS["clip_video"]
    CLIP_IMAGE = _TOKENS["clip_image"]
    CLIP_TEXT = _TOKENS["clip_text"]
    CLIP_GRAPHICS = _TOKENS["clip_graphics"]
    CLIP_SFX = _TOKENS["clip_sfx"]
    CLIP_AMBIENCE = _TOKENS["clip_ambience"]
    CLIP_MUSIC = _TOKENS["clip_music"]
    CLIP_VOICEOVER = _TOKENS["clip_voiceover"]


_apply_active_tokens()


def set_mode(mode: str) -> str:
    """Persist + apply a new appearance mode. Returns the *resolved* mode
    ("system" resolves to "dark"/"light" immediately).

    Mutates this module's constants in place, so any code that reads
    ``ui.theme.BG`` (etc.) *after* this call — including app.py's own
    module-level copies, which are re-synced by app.py's theme-apply helper
    — sees the new palette. Widgets already built with the old literal
    color baked in do not repaint themselves (CustomTkinter has no reactive
    binding to plain module globals); the caller is responsible for
    reconfiguring/rebuilding whatever chrome it wants to update live. See
    the Phase 2 report's THEME section for exactly what updates live vs.
    on next launch."""
    global MODE, _ACTIVE_MODE, _TOKENS
    if mode not in MODES:
        mode = "dark"
    MODE = mode
    _ACTIVE_MODE = _resolve(mode)
    _TOKENS = _TABLES[_ACTIVE_MODE]
    _apply_active_tokens()
    _write_saved_mode(mode)
    return _ACTIVE_MODE


def current_mode() -> str:
    return MODE


def active_tokens() -> dict:
    """A copy of the token table currently in effect."""
    return dict(_TOKENS)


# ---------------------------------------------------------------------------
# Live re-theme of ALREADY-BUILT widgets.
#
# Every themed widget was built with a literal hex from the active token table
# baked in (CustomTkinter has no reactive binding to module globals), so a
# toggle used to repaint only the shell chrome and left every view's content in
# the old palette — the half-dark/half-light window users saw. Because each of
# those literals IS a token value, the old palette can be mapped 1:1 onto the
# new one and every existing widget/canvas item reconfigured in place.
# ---------------------------------------------------------------------------

_CTK_COLOR_OPTIONS = (
    "fg_color", "bg_color", "text_color", "text_color_disabled", "border_color",
    "hover_color", "button_color", "button_hover_color", "progress_color",
    "scrollbar_button_color", "scrollbar_button_hover_color", "placeholder_text_color",
    "selected_color", "selected_hover_color", "unselected_color", "unselected_hover_color",
    "dropdown_fg_color", "dropdown_hover_color", "dropdown_text_color", "checkmark_color",
    "label_fg_color",
)
_TK_COLOR_OPTIONS = (
    "background", "foreground", "highlightbackground", "highlightcolor",
    "insertbackground", "selectbackground", "selectforeground", "activebackground",
    "activeforeground", "troughcolor",
)
_CANVAS_ITEM_COLOR_OPTIONS = ("fill", "outline", "activefill", "activeoutline")


_TEXT_TOKEN_PRIORITY = ("accent_on_accent", "text_primary", "text_secondary", "text_tertiary")


def color_remap(old_tokens: dict, new_tokens: dict, role: str = "fill") -> dict:
    """{OLD_HEX_UPPER: new_hex}. Several tokens can share one hex (light
    "#FFFFFF" is both the surface AND the text-on-accent color), so the
    winner depends on how the color is used: role="text" prefers the text
    tokens, role="fill" prefers surfaces (text-on-accent last). Timeline
    clip tokens always lose to UI tokens."""

    def rank(key: str) -> tuple:
        is_text_token = key in _TEXT_TOKEN_PRIORITY
        text_rank = _TEXT_TOKEN_PRIORITY.index(key) if is_text_token else len(_TEXT_TOKEN_PRIORITY)
        if role == "text":
            return (key.startswith("clip_"), text_rank)
        return (key.startswith("clip_"), key == "accent_on_accent", 0)

    mapping: dict = {}
    for key in sorted(old_tokens, key=rank):
        old, new = old_tokens.get(key), new_tokens.get(key)
        if isinstance(old, str) and isinstance(new, str):
            mapping.setdefault(old.upper(), new)
    # blended colours (mix()) are not tokens: map each to the same blend of the new tokens
    keys: dict = {}
    for key in sorted(old_tokens, key=rank):
        val = old_tokens.get(key)
        if isinstance(val, str):
            keys.setdefault(val.upper(), key)
    for color, base, amount in list(_MIXES):
        kc, kb = keys.get(color), keys.get(base)
        if kc and kb and isinstance(new_tokens.get(kc), str) and isinstance(new_tokens.get(kb), str):
            old_mix = mix(color, base, amount, _record=False).upper()
            mapping.setdefault(old_mix, mix(new_tokens[kc], new_tokens[kb], amount))   # recorded: switching back maps it again
    return mapping


def color_remaps(old_tokens: dict, new_tokens: dict) -> dict:
    return {role: color_remap(old_tokens, new_tokens, role) for role in ("fill", "text")}


_TEXT_ROLE_OPTIONS = frozenset({
    "text_color", "text_color_disabled", "placeholder_text_color", "dropdown_text_color",
    "checkmark_color", "foreground", "selectforeground", "activeforeground", "insertbackground",
})


def remap_color_value(value, mapping: dict):
    """Remap a hex string, or hexes nested in tuples/lists/dicts (module-level
    palettes like app.py's SOURCE_BADGE/STATUS_COLOR); anything else as-is."""
    if isinstance(value, str):
        return mapping.get(value.upper(), value)
    if isinstance(value, tuple):
        return tuple(remap_color_value(v, mapping) for v in value)
    if isinstance(value, list):
        return [remap_color_value(v, mapping) for v in value]
    if isinstance(value, dict):
        return {k: remap_color_value(v, mapping) for k, v in value.items()}
    return value


def _recolor_one(widget, maps: dict) -> None:
    # Try both vocabularies on every widget: CTk windows (the app root, CTk
    # dialogs) and CustomTkinter's own internal CTkCanvas only answer to some
    # of each; an option a widget doesn't support simply fails cget().
    is_ctk = type(widget).__module__.startswith("customtkinter") or hasattr(widget, "_fg_color")
    for opt in _CTK_COLOR_OPTIONS + _TK_COLOR_OPTIONS:
        try:
            current = widget.cget(opt)
        except Exception:
            continue  # widget doesn't have this option
        # (light, dark) tuples are CustomTkinter's own appearance-mode pairs —
        # ctk.set_appearance_mode() already handles those.
        mapping = maps["text" if opt in _TEXT_ROLE_OPTIONS else "fill"]
        if isinstance(current, str) and current.upper() in mapping:
            try:
                widget.configure(**{opt: mapping[current.upper()]})
            except Exception:
                pass
    if is_ctk:
        # A CTk widget's own tk background (set once from its master at
        # construction) is what shows through a "transparent" frame, and
        # CTk's configure(bg_color=...) never updates it — so transparent
        # panels stayed dark after switching to light mode.
        try:
            import tkinter

            current = tkinter.Misc.cget(widget, "background")
            if isinstance(current, str) and current.upper() in maps["fill"]:
                tkinter.Misc.configure(widget, background=maps["fill"][current.upper()])
        except Exception:
            pass
    if widget.winfo_class() == "Canvas" and not is_ctk:
        try:
            items = widget.find_all()
        except Exception:
            items = ()
        for item in items:
            try:
                mapping = maps["text" if widget.type(item) == "text" else "fill"]
            except Exception:
                mapping = maps["fill"]
            for opt in _CANVAS_ITEM_COLOR_OPTIONS:
                try:
                    current = widget.itemcget(item, opt)
                except Exception:
                    continue
                if isinstance(current, str) and current.upper() in mapping:
                    try:
                        widget.itemconfigure(item, **{opt: mapping[current.upper()]})
                    except Exception:
                        pass


def recolor_widget_tree(root, maps: dict) -> int:
    """Reconfigure every widget under (and including) ``root`` from the old
    palette to the new one (``maps`` from color_remaps()). Returns how many
    widgets were visited."""
    stack, seen = [root], 0
    while stack:
        widget = stack.pop()
        if getattr(widget, "_rebuilt_on_theme", False):
            continue        # rebuilt from the new palette right after this (the Visuals rows)
        seen += 1
        _recolor_one(widget, maps)
        try:
            stack.extend(widget.winfo_children())
        except Exception:
            pass
    return seen


def install_ctk_theme() -> None:
    """Point CustomTkinter's default widget colours at our tokens, as
    (light, dark) pairs so CustomTkinter itself flips them with the
    appearance mode. Any control built without explicit colours (entries,
    dropdowns, checkboxes, scrollbars, text boxes, dialogs) then matches
    the app instead of CustomTkinter's stock blue/grey. Call once after
    ctk.set_default_color_theme() and before building widgets."""
    try:
        import customtkinter as ctk
    except Exception:
        return
    th = ctk.ThemeManager.theme

    def pair(token: str) -> list:
        return [LIGHT[token], DARK[token]]

    def put(widget: str, **values) -> None:
        th.setdefault(widget, {}).update(values)

    # Windows: CustomTkinter's default "Roboto" is rarely installed, so every label fell back to Tk's plain default
    # font (blurry, wrong metrics). Segoe UI ships with every Windows since Vista and is what native apps use.
    import sys as _sys

    if _sys.platform.startswith("win"):
        th.setdefault("CTkFont", {})["family"] = WINDOWS_FONT
    put("CTk", fg_color=pair("background"))
    put("CTkToplevel", fg_color=pair("background"))
    put("CTkFrame", corner_radius=RADIUS, border_width=0, fg_color=pair("surface_alt"),
        top_fg_color=pair("surface_elevated"), border_color=pair("border"))
    put("CTkButton", corner_radius=RADIUS, border_width=0, fg_color=pair("accent"),
        hover_color=pair("accent_hover"), border_color=pair("border_strong"),
        text_color=pair("accent_on_accent"), text_color_disabled=pair("text_tertiary"))
    put("CTkLabel", text_color=pair("text_primary"))
    put("CTkEntry", corner_radius=RADIUS, border_width=1, fg_color=pair("background"),
        border_color=pair("border_strong"), text_color=pair("text_primary"),
        placeholder_text_color=pair("text_tertiary"))
    put("CTkTextbox", corner_radius=RADIUS, border_width=1, fg_color=pair("background"),
        border_color=pair("border_strong"), text_color=pair("text_primary"),
        scrollbar_button_color=pair("border"), scrollbar_button_hover_color=pair("border_strong"))
    put("CTkCheckBox", corner_radius=4, border_width=2, fg_color=pair("accent"),
        border_color=pair("border_strong"), hover_color=pair("accent_hover"),
        checkmark_color=pair("accent_on_accent"), text_color=pair("text_primary"),
        text_color_disabled=pair("text_tertiary"))
    put("CTkSwitch", fg_color=pair("border_strong"), progress_color=pair("accent"),
        button_color=pair("accent_on_accent"), button_hover_color=pair("accent_on_accent"),
        text_color=pair("text_primary"), text_color_disabled=pair("text_tertiary"))
    put("CTkRadioButton", fg_color=pair("accent"), border_color=pair("border_strong"),
        hover_color=pair("accent_hover"), text_color=pair("text_primary"))
    put("CTkProgressBar", fg_color=pair("border"), progress_color=pair("accent"))
    put("CTkSlider", fg_color=pair("border"), progress_color=pair("accent"),
        button_color=pair("accent"), button_hover_color=pair("accent_hover"))
    put("CTkOptionMenu", corner_radius=RADIUS, fg_color=pair("background"), button_color=pair("background"),
        button_hover_color=pair("surface_elevated_hover"), text_color=pair("text_primary"),
        text_color_disabled=pair("text_tertiary"))
    put("CTkComboBox", corner_radius=RADIUS, border_width=1, fg_color=pair("background"),
        border_color=pair("border_strong"), button_color=pair("border_strong"),
        button_hover_color=pair("accent"), text_color=pair("text_primary"))
    put("CTkScrollbar", button_color=pair("border"), button_hover_color=pair("border_strong"))
    put("CTkSegmentedButton", corner_radius=RADIUS, fg_color=pair("surface_alt"),
        # A segmented button has ONE text colour for every segment, so the selected segment uses the accent tint
        # (primary text on it is 7.6:1 dark / 9.2:1 light) instead of the solid accent (3.1-3.6:1).
        selected_color=pair("accent_border"), selected_hover_color=pair("accent_border"),
        unselected_color=pair("surface_elevated"), unselected_hover_color=pair("surface_elevated_hover"),
        text_color=pair("text_primary"), text_color_disabled=pair("text_tertiary"))
    put("CTkScrollableFrame", label_fg_color=pair("surface_elevated"))
    put("DropdownMenu", fg_color=pair("surface_elevated"), hover_color=pair("surface_elevated_hover"),
        text_color=pair("text_primary"))


def active_appearance() -> str:
    """The resolved dark/light in effect right now (never "system")."""
    return _ACTIVE_MODE


WINDOWS_FONT = "Segoe UI"

# Layout (unaffected by theme)
SIDEBAR_WIDTH = 204
INSPECTOR_WIDTH = 296
TOPBAR_HEIGHT = 52
STATUSBAR_HEIGHT = 28
PAD = 12
PAD_SM = 6
PAD_LG = 18
RADIUS = 8
RADIUS_LG = 12
# Readable measure for form/dashboard pages: wider windows centre the content
# instead of stretching labels and values to opposite edges of the screen.
CONTENT_MAX_W = 1040

# ---------------------------------------------------------------------------
# Design system: one spacing rhythm, one type scale and one control-size
# scale, so every page is built from the same parts.
# ---------------------------------------------------------------------------

SPACE_XXS = 2
SPACE_XS = 4
SPACE_SM = 8
SPACE_MD = 12
SPACE_LG = 16
SPACE_XL = 24
SPACE_XXL = 32

# (size, weight) pairs, consumed as ctk.CTkFont(size=..., weight=...).
FONT_PAGE_TITLE = (22, "bold")
FONT_APP_TITLE = (15, "bold")
FONT_WORKSPACE_TITLE = (15, "bold")
FONT_CARD_TITLE = (14, "bold")
FONT_SECTION_TITLE = (11, "bold")
FONT_BODY = (13, "normal")
FONT_CONTROL_LABEL = (12, "normal")
FONT_SECONDARY_LABEL = (12, "normal")
FONT_METADATA = (11, "normal")
FONT_TIMELINE_LABEL = (9, "normal")
FONT_STATUS = (11, "normal")
# Display sizes used by shared components (EmptyState, StatTile); named so the scale is complete.
FONT_EMPTY_TITLE = (16, "bold")
FONT_DISPLAY = (20, "bold")
FONT_EMPTY_ICON = (20, "normal")
FONT_STYLE_ICON = (28, "normal")   # the big glyph on a Visual Director style card
FONT_HERO_NUMBER = (52, "bold")   # the Quality Check score

CONTROL_H_SM = 26
CONTROL_H = 32
CONTROL_H_LG = 38
ICON_BTN_W = 32

FOCUS_RING_WIDTH = 2

# Sidebar navigation: the production flow first, supporting tools below.
NAV_ITEMS = (
    ("project", "Home", "workspace"),
    ("script", "Script", "workspace"),
    ("voiceover", "Voiceover", "workspace"),
    ("visual_director", "Visual Director", "workspace"),
    ("visual_plan", "Visuals", "workspace"),
    ("audio", "Audio & Effects", "workspace"),
    ("graphics", "Graphics", "workspace"),
    ("render", "Export", "workspace"),
    ("uploads", "Uploads", "workspace"),
    ("brand_style", "Brand & Style", "advanced"),
    ("research", "Research", "advanced"),
    ("music", "Music", "advanced"),
    ("editorial", "Editorial Stats", "advanced"),
    ("tools", "Tools", "advanced"),
    ("qa", "Quality Check", "advanced"),
    ("about", "About & Ownership", "advanced"),
)

NAV_GROUP_LABELS = {"workspace": "PRODUCTION", "advanced": "TOOLS"}

# The production steps, in the order a video is made. The sidebar numbers them and ticks each one once it is done.
STEP_KEYS = ("script", "voiceover", "visual_director", "visual_plan", "audio", "graphics", "render")

# One glyph per page; plain Unicode so it renders on macOS and Windows alike.
NAV_ICONS = {
    "project": "\u2302",          # ⌂
    "script": "\u270E",           # ✎
    "voiceover": "\u263A",        # smiley
    "visual_director": "\u25CE",  # ◎
    "visual_plan": "\u25A6",      # ▦
    "audio": "\u266A",            # ♪
    "graphics": "\u2726",         # ✦
    "render": "\u21EA",           # ⇪
    "uploads": "\u21E7",          # ⇧
    "brand_style": "\u25D0",      # ◐
    "research": "\u2315",         # ⌕
    "music": "\u266B",            # ♫
    "editorial": "\u2261",        # ≡
    "qa": "\u2713",               # ✓
    "tools": "\u2692",            # ⚒
    "about": "\u24D8",            # ⓘ
}

