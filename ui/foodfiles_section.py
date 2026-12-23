"""Food Files: its own style page. A Food Files CSV (or a script) -> a host-led countdown of real food stories ("The
Deadliest Candy Ever Sold"): the same AI host (Theo) in every clip, #N item cards, maps with pins, rubber stamps, case
folders, headlines, big numbers, flat icon explainers, word captions with a yellow keyword, a thumbnail.

Generate = voice + director + plan check + Flow (the host pack once, pictures, and, if picked, the host's talking clips:
Flow video credits, made once and kept). Render = the video + thumbnail in the project's final folder. All work lives in
foodfiles/runner.py, imported only inside the button handlers. Nothing starts until Generate. No Gemini.

Each project remembers this page (state/foodfiles/settings.json, the plan in state/foodfiles/plan.json).
app.py only calls in here: activate / deactivate / resume_on_open / sync_cta / cta, and reads `_ff_block` / `_ff_running` / `_ff_active`."""

from __future__ import annotations

import importlib
import json
import sys
import threading
from pathlib import Path
from typing import Any, Optional

import customtkinter as ctk

from . import theme as T
from .style_kit import render_panel, section
from .widgets import make_button

STYLE = "Food Files"
TAG = "[FOOD FILES]"
VOICES = {"Andrew (US)": "en-US-AndrewNeural", "Brian (US)": "en-US-BrianNeural", "Christopher (US)": "en-US-ChristopherNeural",
          "Eric (US)": "en-US-EricNeural", "Guy (US)": "en-US-GuyNeural"}
TALKING = {"Flow voice, fewest clips: ~15, most at the start (recommended)": "budget",
           "Flow voice: he speaks his own lines, lips match (one Flow clip per host line)": "flow",
           "Talking clips from Flow (3 loops, made once)": True, "Host stills from Flow, 8 poses (free, for tests)": "stills",
           "Host picture with a slow push (free)": False}
SOUND = {"Voice + effects + soft music": "music", "Voice + effects": "fx", "Voice only": "voice"}
RESOLUTIONS = {"1080p final": False, "720p fast preview": True}
HOSTS = {"Theo (food host, mustard sweatshirt)": "theo"}
GENDERS = {"Man": "man", "Woman": "woman"}   # the uploaded host's gender: she/he in the prompts and the Flow voice
_ROOT = Path(__file__).resolve().parent.parent


VB_OWNER = "foodfiles"   # its Flow pictures in the Visuals tab (visual_bridge.OWNERS)


def _fill_visuals(app: Any, spec: dict) -> None:
    """Main thread: the plan's pictures into the Visuals tab (Retry / Change source / Local clip there are used at Render)."""
    try:
        import visual_bridge

        if app._workspace is not None:
            visual_bridge.fill(app, VB_OWNER, visual_bridge.spec_rows(visual_bridge.folder(VB_OWNER, app._workspace), spec))
    except Exception as exc:  # noqa: BLE001 - the Visuals list never stops a video
        app._append_log(f"{TAG} Visuals tab: {type(exc).__name__}: {exc}\n")


def _load_hosts() -> None:
    try:
        from foodfiles import host as _h
        for d in sorted(_h.HOSTS.glob("*")) if _h.HOSTS.is_dir() else []:
            if (d / "portrait.png").is_file() and d.name not in HOSTS.values():
                HOSTS[_h.load(d.name).get("name") or d.name.title()] = d.name
    except Exception:  # noqa: BLE001
        pass


def copy_prompt(app: Any, kind: str = "csv") -> None:
    """Put foodfiles/csv_prompt.txt (or script_prompt.txt) on the clipboard, to paste into any AI chat with the script/topic."""
    from tkinter import messagebox

    base = Path(getattr(sys, "_MEIPASS", _ROOT)) if getattr(sys, "frozen", False) else _ROOT
    p = base / "foodfiles" / f"{kind}_prompt.txt"
    try:
        text = p.read_text(encoding="utf-8")
        app.clipboard_clear()
        app.clipboard_append(text)
        app.update()   # keeps the clipboard after the click on macOS
    except Exception as exc:  # noqa: BLE001
        messagebox.showerror("Could not copy", f"{p.name}: {type(exc).__name__}: {exc}")
        return
    what = "CSV prompt" if kind == "csv" else "script prompt"
    tip = "your script" if kind == "csv" else "your topic"
    app._append_log(f"{TAG} {what} copied ({len(text):,} characters): paste it into your AI chat with {tip}\n")
    try:
        messagebox.showinfo("Copied", f"The {what} is on the clipboard. Paste it into your AI chat with {tip}.")
    except Exception:  # noqa: BLE001
        pass


def my_voice_choices() -> list:
    """Host voice choices: Flow's own voice, or a cloned voice saved in the Voiceover tab (the host's Flow clips are changed
    into it, lips still matching, and the other lines are read in it). Shared with Prepper Host and Skin Care."""
    try:
        from prepper_host import flowvoice as fv
        return [fv.FLOW_VOICE, fv.VOICEOVER_FILE] + fv.my_voices()
    except Exception:  # noqa: BLE001
        return ["Flow voice"]


def upload_host(app: Any, *, hosts: Optional[dict] = None, var: Any = None, menu: Any = None, who: Optional[str] = None,
                set_text: Optional[str] = None, gender_var: Any = None, importer: Any = None) -> None:
    """Upload host: the owner's own picture becomes a new host (portrait). Nothing else starts: on the next Generate Flow
    makes the set picture, poses and clips with this picture as the face reference. Shared with the Skin Care page."""
    from tkinter import filedialog, messagebox

    hosts = HOSTS if hosts is None else hosts
    var = app._ff_host_var if var is None else var
    menu = getattr(app, "_ff_host_menu", None) if menu is None else menu
    path = filedialog.askopenfilename(title="Choose the host's picture (face and clothes, waist-up is best)",
                                      filetypes=[("Pictures", "*.png *.jpg *.jpeg *.webp *.heic *.bmp"), ("All files", "*.*")])
    if not path:
        return
    name = ctk.CTkInputDialog(title="Host name", text="The host's name (shown in the Host list):").get_input()
    if name is None or not name.strip():
        return
    if who is None and gender_var is None:
        gender_var = getattr(app, "_ff_gender_var", None)
    if who is None and gender_var is not None:
        who = GENDERS.get(gender_var.get(), "man")
    if who is None:
        who = "woman" if messagebox.askyesno("Host", f"Is {name.strip()} a woman?\n(Yes = woman, No = man: sets she/he and the Flow voice)") else "man"
    try:
        if importer is None:
            from foodfiles import host as importer
        _h = importer
        key = _h.import_picture(path, name, who=who, set_text=set_text)
        label = _h.load(key).get("name") or key.title()
    except Exception as exc:  # noqa: BLE001
        messagebox.showerror("Could not add the host", f"{type(exc).__name__}: {exc}")
        return
    hosts[label] = key
    if menu is not None:
        menu.configure(values=list(hosts))
    var.set(label)
    app._append_log(f"{TAG} new host {label} from {Path(path).name}; Flow makes the set and clips on the next Generate\n")


def _runner():
    try:
        base = Path(getattr(sys, "_MEIPASS", _ROOT)) if getattr(sys, "frozen", False) else _ROOT
        if str(base) not in sys.path:
            sys.path.insert(0, str(base))
        return importlib.import_module("foodfiles.runner")
    except Exception as exc:  # noqa: BLE001
        from tkinter import messagebox

        messagebox.showerror("Food Files is not installed", f"The foodfiles folder could not be loaded:\n{type(exc).__name__}: {exc}")
        return None


DEFAULT_BRAND = "FOOD TALKS"      # owner 2026-12-23 (was FOOD FILES)


def _host_key(app: Any) -> str:
    return HOSTS.get(app._ff_host_var.get(), "theo")


def _last_host_file() -> Path:
    from foodfiles import host as _h
    return _h.HOSTS.parent / "foodfiles_last_host.txt"


def _last_host() -> str:
    """The Host list label used last on this Mac (a new project starts with it), else the first one."""
    try:
        key = _last_host_file().read_text(encoding="utf-8").strip()
        return next(label for label, k in HOSTS.items() if k == key)
    except Exception:  # noqa: BLE001
        return next(iter(HOSTS))


def _remember_host(key: str) -> None:
    try:
        f = _last_host_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(key, encoding="utf-8")
    except Exception:  # noqa: BLE001 - remembering is a convenience
        pass


def _show_keep_background(app: Any) -> None:
    """The switch follows the picked host: on/off from his host.json; greyed out for a built-in host (his studio is fixed)."""
    box = getattr(app, "_ff_keepbg_box", None)
    if box is None:
        return
    try:
        from foodfiles import host as _h
        key = _host_key(app)
        uploaded = bool(json.loads((_h.pack_dir(key) / "host.json").read_text(encoding="utf-8")).get("uploaded"))
        app._ff_keepbg_var.set(_h.keeps_background(key) if uploaded else False)
        box.configure(state="normal" if uploaded else "disabled")
    except Exception:  # noqa: BLE001
        box.configure(state="disabled")


def _set_keep_background(app: Any) -> None:
    """On: his own picture, background and all. Off: Flow paints a studio set behind him (made once, then reused)."""
    from foodfiles import host as _h
    if _h.set_keep_background(_host_key(app), bool(app._ff_keepbg_var.get())):
        app._append_log(f"{TAG} host background: " + ("his own picture's background" if app._ff_keepbg_var.get()
                                                     else "a studio set made by Flow") + " (Generate again to use it)\n")
        _changed(app)


def brand_of(app: Any) -> str:
    """The title card's bottom line from the page; empty = the default."""
    v = getattr(app, "_ff_brand_var", None)
    return " ".join(str(v.get() if v is not None else "").split()) or DEFAULT_BRAND


def _label(parent, text, row, col=0):
    ctk.CTkLabel(parent, text=text, font=ctk.CTkFont(size=12), text_color=T.MUTED).grid(row=row, column=col, padx=(0, 8), sticky="w")


def build(app: Any, parent: Any, *, row: int = 9) -> None:
    app._ff_csv_var = ctk.StringVar(value="")
    app._ff_script_var = ctk.StringVar(value="")
    app._ff_voice_var = ctk.StringVar(value="")
    app._ff_edge_var = ctk.StringVar(value=next(iter(VOICES)))
    _load_hosts()
    app._ff_host_var = ctk.StringVar(value=_last_host())
    app._ff_talk_var = ctk.StringVar(value=next(iter(TALKING)))
    app._ff_sound_var = ctk.StringVar(value=next(iter(SOUND)))
    app._ff_res_var = ctk.StringVar(value=next(iter(RESOLUTIONS)))
    app._ff_myvoice_var = ctk.StringVar(value="Flow voice")   # or a saved cloned voice: the host clips are changed into it
    app._ff_brand_var = ctk.StringVar(value=DEFAULT_BRAND)    # the title card's bottom line (owner 2026-12-17: editable)
    app._ff_status_var = ctk.StringVar(value="")
    app._ff_cancel = threading.Event()
    app._ff_running = getattr(app, "_ff_running", False)
    app._ff_planned = None

    block = ctk.CTkFrame(parent, fg_color="transparent")
    block.grid(row=row, column=0, sticky="ew", pady=(0, 12))
    block.grid_columnconfigure(0, weight=1)
    app._ff_block = block

    body = section(block, 0, 1, "Narration", "a Food Files CSV (best) or a script")
    rows = ctk.CTkFrame(body, fg_color="transparent")
    rows.grid(row=0, column=0, sticky="ew")
    rows.grid_columnconfigure(0, weight=1)
    app._path_row(0, "Food Files CSV", app._ff_csv_var, lambda: _browse(app, "csv"), parent=rows,
                  placeholder_text="line, shot, item, title, name, year, place, visual, stamp, note, rows, source (foodfiles/csv_prompt.txt)")
    app._path_row(1, "Or a script (.txt)", app._ff_script_var, lambda: _browse(app, "script"), parent=rows,
                  placeholder_text="Only if there is no CSV: each sentence becomes a host shot (foodfiles/script_prompt.txt writes one)")
    app._path_row(2, "Your voice", app._ff_voice_var, lambda: _browse(app, "voice"), parent=rows,
                  placeholder_text="Optional: your voiceover file; empty = a free voice below")
    vrow = ctk.CTkFrame(body, fg_color="transparent")
    vrow.grid(row=1, column=0, sticky="w", pady=(8, 0))
    _label(vrow, "Free voice", 0)
    ctk.CTkOptionMenu(vrow, values=list(VOICES), variable=app._ff_edge_var, width=180).grid(row=0, column=1, padx=(0, 16))
    make_button(vrow, "Copy the CSV prompt", lambda: copy_prompt(app, "csv"), size="sm", width=150).grid(row=0, column=2, padx=(0, 10))
    make_button(vrow, "Copy the script prompt", lambda: copy_prompt(app, "script"), size="sm", width=160).grid(row=0, column=3)
    ctk.CTkLabel(body, text="Every CSV line is one shot: host, title, number, next, photo, scene, map, folder, headline, quote, "
                            "tweet, big, flow, explain, timeline, split or pip (empty = the director picks). A year + place gets "
                            "a map, a lawsuit gets a case folder and stamp, every item opens on its #N card.",
                 font=ctk.CTkFont(size=11), text_color=T.MUTED, anchor="w", justify="left", wraplength=600).grid(row=2, column=0, sticky="w", pady=(6, 0))

    body = section(block, 1, 2, "Host and look")
    out = ctk.CTkFrame(body, fg_color="transparent")
    out.grid(row=0, column=0, sticky="w")
    _label(out, "Host", 0)
    app._ff_host_menu = ctk.CTkOptionMenu(out, values=list(HOSTS), variable=app._ff_host_var, width=240)
    app._ff_host_menu.grid(row=0, column=1, padx=(0, 16), sticky="w")
    make_button(out, "Upload host", lambda: upload_host(app), size="sm", width=120).grid(row=0, column=2, sticky="w")
    app._ff_gender_var = ctk.StringVar(value="Man")
    ctk.CTkSegmentedButton(out, values=list(GENDERS), variable=app._ff_gender_var).grid(row=0, column=3, padx=(8, 0), sticky="w")
    _label(out, "Host on screen", 1)
    ctk.CTkOptionMenu(out, values=list(TALKING), variable=app._ff_talk_var, width=380).grid(row=1, column=1, pady=(8, 0), sticky="w")
    _label(out, "Sound", 2)
    ctk.CTkOptionMenu(out, values=list(SOUND), variable=app._ff_sound_var, width=260).grid(row=2, column=1, pady=(8, 0), sticky="w")
    _label(out, "Resolution", 3)
    ctk.CTkOptionMenu(out, values=list(RESOLUTIONS), variable=app._ff_res_var, width=180).grid(row=3, column=1, pady=(8, 0), sticky="w")
    _label(out, "Host voice", 4)
    app._ff_myvoice_menu = ctk.CTkOptionMenu(out, values=my_voice_choices(), variable=app._ff_myvoice_var, width=260)
    app._ff_myvoice_menu.grid(row=4, column=1, pady=(8, 0), sticky="w")
    app._ff_myvoice_menu.bind("<Enter>", lambda _e: app._ff_myvoice_menu.configure(values=my_voice_choices()))
    app._ff_keepbg_var = ctk.BooleanVar(value=True)
    app._ff_keepbg_box = ctk.CTkCheckBox(out, text="Keep my picture's background (uploaded host)", variable=app._ff_keepbg_var,
                                         command=lambda: _set_keep_background(app), font=ctk.CTkFont(size=12))
    app._ff_keepbg_box.grid(row=6, column=1, columnspan=3, pady=(8, 0), sticky="w")
    app._ff_host_var.trace_add("write", lambda *_a: _show_keep_background(app))
    _show_keep_background(app)
    _label(out, "Title card text", 5)
    ctk.CTkEntry(out, textvariable=app._ff_brand_var, width=260,
                 placeholder_text=DEFAULT_BRAND).grid(row=5, column=1, pady=(8, 0), sticky="w")
    ctk.CTkLabel(body, text="Theo keeps the same face in every clip: Flow gets his reference pictures each time (made by Flow on "
                            "the first Generate). Flow voice uses one Flow video per host line (about 10 credits each); clips and "
                            "pictures are kept for later videos, and a missing one gets a stand-in so the video never stops.",
                 font=ctk.CTkFont(size=11), text_color=T.MUTED, anchor="w", justify="left", wraplength=600).grid(row=1, column=0, sticky="w", pady=(6, 0))

    body = section(block, 2, 3, "Generate, then Render", "Generate plans the shots and makes the pictures; Render draws the video")
    go = ctk.CTkFrame(body, fg_color="transparent")
    go.grid(row=0, column=0, sticky="w")
    app._ff_generate_btn = ctk.CTkButton(go, text="Generate", width=170, height=40, corner_radius=6, fg_color=T.ACCENT, hover_color=T.ACCENT_HOV,
                                         text_color=T.ACCENT_DARK, font=ctk.CTkFont(size=13, weight="bold"), command=lambda: on_generate(app))
    app._ff_generate_btn.grid(row=0, column=0, padx=(0, 10))
    app._ff_render_btn = ctk.CTkButton(go, text="Render", width=170, height=40, corner_radius=6, fg_color=T.ACCENT, hover_color=T.ACCENT_HOV,
                                       text_color=T.ACCENT_DARK, font=ctk.CTkFont(size=13, weight="bold"), command=lambda: on_render(app), state="disabled")
    app._ff_render_btn.grid(row=0, column=1, padx=(0, 10))
    app._ff_stop_btn = make_button(go, "Stop", lambda: cancel(app), size="sm", width=90, state="disabled")
    app._ff_stop_btn.grid(row=0, column=2, padx=(0, 10))
    app._ff_csv_btn = make_button(go, "Save plan as CSV", lambda: save_csv(app), size="sm", width=150, state="disabled")
    app._ff_csv_btn.grid(row=0, column=3)
    ctk.CTkLabel(body, textvariable=app._ff_status_var, font=ctk.CTkFont(size=11), text_color=T.MUTED, anchor="w", justify="left",
                 wraplength=600).grid(row=1, column=0, sticky="ew", pady=(8, 0))
    render_panel(app, body, row=2)
    block.grid_remove()
    for v in (app._ff_csv_var, app._ff_script_var, app._ff_voice_var, app._ff_edge_var, app._ff_host_var, app._ff_talk_var,
              app._ff_sound_var, app._ff_res_var, app._ff_myvoice_var):
        v.trace_add("write", lambda *_a: _changed(app))
    # the title card text only changes the picture at Render: saved, but no new Generate needed
    app._ff_brand_var.trace_add("write", lambda *_a: None if getattr(app, "_ff_restoring", False) else _save(app))


# ------------------------------------------------------------------ picks
def _fsig(path: str):
    try:
        st = Path(path).stat()
        return [str(Path(path).resolve()), st.st_size, st.st_mtime_ns]
    except Exception:  # noqa: BLE001
        return None


def _picks(app: Any) -> dict:
    return {"csv": app._ff_csv_var.get().strip(), "script": app._ff_script_var.get().strip(), "voice": app._ff_voice_var.get().strip(),
            "edge": app._ff_edge_var.get(), "host": app._ff_host_var.get(), "talk": app._ff_talk_var.get(),
            "sound": app._ff_sound_var.get(), "res": app._ff_res_var.get(), "myvoice": app._ff_myvoice_var.get(),
            "brand": brand_of(app), "brand_v": 2}


def _sig(app: Any) -> list:
    p = _picks(app)
    return [p["edge"], p["host"], p["talk"], p["sound"], p["res"]] + ([p["myvoice"]] if p.get("myvoice") not in (None, "Flow voice") else []) + [_fsig(p[k]) if p[k] else None for k in ("csv", "script", "voice")]


def _changed(app: Any) -> None:
    """A pick changed: remember it; a Generate made for other picks no longer counts. Nothing starts here."""
    p = getattr(app, "_ff_planned", None)
    if p and p["sig"] != _sig(app) and not getattr(app, "_ff_restoring", False):
        app._ff_planned = None
        _sync_buttons(app)
        app._sync_primary_cta()
    _save(app)


def _state_dir(app: Any) -> Optional[Path]:
    ws = getattr(app, "_workspace", None)
    return Path(ws.state_dir) / "foodfiles" if ws is not None else None


def _read_settings(app: Any) -> dict:
    d = _state_dir(app)
    try:
        f = d / "settings.json" if d else None
        return json.loads(f.read_text(encoding="utf-8")) if f is not None and f.is_file() else {}
    except Exception:  # noqa: BLE001
        return {}


def _save(app: Any) -> None:
    d = _state_dir(app)
    if d is None or getattr(app, "_ff_restoring", False) or getattr(app, "_ff_csv_var", None) is None:
        return
    try:
        data = {"active": bool(getattr(app, "_ff_active", False)), "picks": _picks(app), "planned": getattr(app, "_ff_planned", None)}
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / "settings.tmp"
        tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
        tmp.replace(d / "settings.json")
    except Exception:  # noqa: BLE001 - remembering is a convenience, never a failure
        pass


def _restore(app: Any) -> None:
    ws = getattr(app, "_workspace", None)
    key = str(getattr(ws, "state_dir", "")) if ws is not None else ""
    if key == getattr(app, "_ff_restored_for", None) or getattr(app, "_ff_running", False):
        return
    app._ff_restored_for = key
    app._ff_planned = None
    d = _read_settings(app)
    if not d:
        return
    app._ff_restoring = True
    try:
        p = d.get("picks") or {}
        for var, k, allowed in ((app._ff_csv_var, "csv", None), (app._ff_script_var, "script", None), (app._ff_voice_var, "voice", None),
                                (app._ff_edge_var, "edge", VOICES), (app._ff_host_var, "host", HOSTS), (app._ff_talk_var, "talk", TALKING),
                                (app._ff_sound_var, "sound", SOUND), (app._ff_res_var, "res", RESOLUTIONS), (app._ff_myvoice_var, "myvoice", None),
                                (app._ff_brand_var, "brand", None)):
            v = p.get(k)
            if k == "brand" and p.get("brand_v") != 2 and v == "FOOD FILES":
                continue            # the old default, saved without being typed: the new default takes its place
            if k == "host" and v and v not in HOSTS:
                var.set(v)          # an uploaded host that is gone stays named, so Generate asks for him (never Theo instead)
                continue
            if v is not None and (allowed is None or v in allowed):
                var.set(v)
        pl = d.get("planned")
        if pl and pl.get("sig") == _sig(app) and Path(pl.get("plan", "")).is_file():
            app._ff_planned = pl
            app._ff_status_var.set("Restored: planned and ready. Click Render.")
    finally:
        app._ff_restoring = False


def resume_on_open(app: Any) -> None:
    if _read_settings(app).get("active"):
        app.ui_call(lambda: app._on_style_pick(STYLE))


def _browse(app: Any, kind: str) -> None:
    from tkinter import filedialog

    types = {"csv": [("Food Files CSV", "*.csv"), ("All files", "*.*")], "script": [("Script", "*.txt"), ("All files", "*.*")],
             "voice": [("Audio", "*.mp3 *.wav *.m4a *.aac *.flac *.ogg"), ("All files", "*.*")]}[kind]
    path = filedialog.askopenfilename(title={"csv": "Choose the Food Files CSV", "script": "Choose the script",
                                             "voice": "Choose your voiceover"}[kind], filetypes=types)
    if path:   # remembered only: nothing is read until Generate
        {"csv": app._ff_csv_var, "script": app._ff_script_var, "voice": app._ff_voice_var}[kind].set(path)


# ------------------------------------------------------------------ page
def activate(app: Any) -> None:
    if getattr(app, "_ff_running", False):
        return
    app._war_deactivate()
    app._health_deactivate()
    app._pakmap_deactivate()
    if hasattr(app, "_overscaled_enabled_var") and app._overscaled_enabled_var.get():
        app._overscaled_enabled_var.set(False)
        app._overscaled_controls.grid_remove()
    app.generation_mode = "normal"
    if getattr(app, "_ff_block", None) is None:
        build(app, app._view_visual_director.content, row=9)
    app._ff_active = True
    _restore(app)
    _save(app)
    try:
        import visual_bridge

        visual_bridge.restore(app, VB_OWNER)      # this project's pictures back in the Visuals tab
    except Exception:  # noqa: BLE001
        pass
    app._ff_block.grid()
    _sync_buttons(app)


def deactivate(app: Any, *, remember: bool = True) -> None:
    if getattr(app, "_ff_active", False):
        app._ff_active = False
        try:
            import visual_bridge

            visual_bridge.clear(app, VB_OWNER)
        except Exception:  # noqa: BLE001
            pass
        if remember:
            _save(app)
        block = getattr(app, "_ff_block", None)
        if block is not None:
            block.grid_remove()


def _sync_buttons(app: Any) -> None:
    if getattr(app, "_ff_generate_btn", None) is None:
        return
    running = getattr(app, "_ff_running", False)
    app._ff_generate_btn.configure(state="disabled" if running else "normal")
    app._ff_render_btn.configure(state="normal" if (app._ff_planned and not running) else "disabled")
    app._ff_stop_btn.configure(state="normal" if running and not app._ff_cancel.is_set() else "disabled")
    app._ff_csv_btn.configure(state="normal" if (app._ff_planned and not running) else "disabled")


def sync_cta(app: Any) -> None:
    _sync_buttons(app)
    if getattr(app, "_ff_running", False):
        app._cta_action = "ff_cancel"
        app.stage_var.set("GENERATING")
        stopping = app._ff_cancel.is_set()
        app.hint_var.set("Stopping…" if stopping else "Working — click Stop to cancel.")
        app._set_generate_btn(state="disabled" if stopping else "normal", text="Stopping…" if stopping else "Stop")
        return
    if app._workspace is None:
        app._cta_action = "picker"
        app.stage_var.set("SETUP")
        app.hint_var.set("Choose a project to get started.")
        app._set_generate_btn(state="normal", text="Choose project")
        return
    if app._ff_planned:
        app._cta_action = "ff_render"
        app.stage_var.set("RENDER")
        app.hint_var.set("Planned. Click Render to draw the video.")
        app._set_generate_btn(state="normal", text="Render")
        return
    app._cta_action = "ff_generate"
    app.stage_var.set("PLAN")
    app.hint_var.set("Choose a Food Files CSV or a script, then click Generate.")
    app._set_generate_btn(state="normal", text="Generate")


def cta(app: Any, action: str) -> None:
    if action == "ff_cancel":
        cancel(app)
    elif action == "ff_render":
        on_render(app)
    else:
        on_generate(app)


def cancel(app: Any) -> None:
    if not getattr(app, "_ff_running", False) or app._ff_cancel.is_set():
        return
    app._ff_cancel.set()
    app._append_log(f"{TAG} Stop requested.\n")
    app._sync_primary_cta()


def _progress(app: Any):
    def cb(frac: float, msg: str = "") -> None:
        app.ui_latest("style_progress", lambda: (app._ff_status_var.set(f"{int(frac * 100)}%  {msg}".strip()), app.progress.set(max(0.0, min(1.0, frac))),
                              app._export_progress(max(0.0, min(1.0, frac)), msg or "")))
    return cb


def _log(app: Any):
    return lambda m: app.ui_call(lambda: app._append_log(f"{TAG} {m}\n"))


def _start(app: Any, name: str, job, done, end=None) -> None:
    app._ff_cancel.clear()
    app._ff_running = True
    app._sync_primary_cta()

    def worker() -> None:
        result, error = None, ""
        try:
            result = job()
        except Exception as exc:  # noqa: BLE001 - shown to the user, never silent
            error = "Stopped." if app._ff_cancel.is_set() else f"{type(exc).__name__}: {exc}"

        def finish() -> None:
            app._ff_running = False
            if error:
                app._ff_status_var.set(error)
                app._append_log(f"{TAG} {error}\n")
            else:
                try:
                    done(result)
                except Exception as exc:  # noqa: BLE001
                    app._ff_status_var.set(f"{type(exc).__name__}: {exc}")
            if end is not None:
                end(error)
            app._sync_primary_cta()

        app.ui_call(finish)

    threading.Thread(target=worker, name=name, daemon=True).start()


def on_generate(app: Any) -> None:
    from tkinter import messagebox

    if getattr(app, "_ff_running", False):
        return
    if app._workspace is None:
        messagebox.showerror("Cannot start", "Create or choose a project first.")
        return
    p = _picks(app)
    if not p["csv"] and not p["script"]:
        messagebox.showerror("Cannot start", "Choose a Food Files CSV (or a script) first.")
        return
    for k, what in (("csv", "Food Files CSV"), ("script", "script"), ("voice", "voice file")):
        if p[k] and not Path(p[k]).is_file():
            messagebox.showerror("Cannot start", f"The {what} is not there: {p[k]}")
            return
    if p["host"] not in HOSTS:
        messagebox.showerror("Host not found", f"The host \"{p['host']}\" is not on this computer any more. Click Upload host "
                                               "and add his picture again, or pick another host.")
        return
    rn = _runner()
    if rn is None:
        return
    _remember_host(HOSTS[p["host"]])
    app._ff_planned = None
    _save(app)
    sig = _sig(app)
    plan_path = _state_dir(app) / "plan.json"
    app._ff_status_var.set("Planning: voice, shots, cards, check; Flow makes the host, pictures and clips…")
    app._append_log(f"{TAG} Generate: voice, shots and pictures\n")

    def job():
        r = rn.plan(csv_path=p["csv"] or None, script=p["script"] or None, voice_file=p["voice"] or None,
                    edge_voice=VOICES.get(p["edge"]), host=HOSTS[p["host"]], talking=TALKING.get(p["talk"], False),
                    preview=RESOLUTIONS.get(p["res"], False), sound=SOUND.get(p["sound"], "music"), log=_log(app),
                    cancel=app._ff_cancel.is_set, my_voice=p.get("myvoice"), brand=p.get("brand"))
        rn.save(r["spec"], plan_path)
        return r

    def ready(r) -> None:
        app._ff_planned = {"sig": sig, "plan": str(plan_path)}
        _fill_visuals(app, r["spec"])
        kinds = ", ".join(f"{n} {k}" for k, n in sorted(r["kinds"].items(), key=lambda x: -x[1]))
        miss = f"; {r['missing']} picture(s) Flow did not make yet (stand-ins; Generate again to retry)" if r["missing"] else ""
        notes = f"; {len(r['problems'])} CSV / check note(s) in the log" if r["problems"] else ""
        talk = ", talking host" if r.get("talking") else ""
        chk = r.get("check") or {}
        pace = f"; host {chk['host_share']:.0%} of the time, median shot {chk['median_shot']:.1f} s" if chk else ""
        msg = f"{r['shots']} shots, ~{r['seconds']:.0f} s ({kinds}){talk}{pace}{miss}{notes}. Click Render."
        app._ff_status_var.set(msg)
        app._append_log(f"{TAG} {msg}\n")
        _save(app)

    _start(app, "food-files-plan", job, ready)


def on_render(app: Any) -> None:
    from tkinter import messagebox

    if getattr(app, "_ff_running", False):
        return
    ws, planned = app._workspace, app._ff_planned
    if ws is None or not planned:
        messagebox.showerror("Cannot start", "Click Generate first: Render needs a plan.")
        return
    if planned["sig"] != _sig(app):
        messagebox.showinfo("Click Generate first", "You changed the CSV, script, voice or options after Generate. Click Generate again, then Render.")
        return
    rn = _runner()
    if rn is None:
        return
    out_path = ws.next_final_path()
    app.output_var.set(str(out_path))
    app._ff_status_var.set("Rendering…")
    app._append_log(f"{TAG} Render -> {out_path.name}\n")
    run = app._track_generation_start("foodfiles")

    def end(error: str) -> None:
        from export_state import run_outcome

        done = run_outcome(error, out_path if Path(out_path).is_file() else None, stopped=app._ff_cancel.is_set())
        app._track_generation_end(run, done, output_path=out_path if done == "completed" else None, validated=done == "completed",
                                  message=error or ("" if done != "failed" else "Render finished, but no video was written."))

    import visual_bridge

    vb_dir, vb_rows = visual_bridge.folder(VB_OWNER, ws), visual_bridge.rows(app, VB_OWNER)   # read on the main thread
    brand = brand_of(app)

    def job():
        spec = rn.load(planned["plan"])
        if hasattr(rn, "refresh_assets"):
            spec = rn.refresh_assets(spec)
        spec["brand"] = brand        # the title card's bottom line as the page says now, without a new Generate
        n = visual_bridge.apply_spec(vb_dir, vb_rows, spec) if vb_rows else 0
        if n:
            _log(app)(f"{TAG} {n} picture(s) from the Visuals tab")
        return rn.render(spec, str(out_path), progress=_progress(app), cancel=app._ff_cancel.is_set, log=_log(app))

    def done(r) -> None:
        thumb = f" Thumbnail: {Path(r['thumbnail']).name}." if r.get("thumbnail") else ""
        msg = f"Done: {out_path.name} ({r['seconds']:.0f} s).{thumb}"
        app._ff_status_var.set(msg)
        app._append_log(f"{TAG} {msg}\n")

    _start(app, "food-files-render", job, done, end)


def save_csv(app: Any) -> None:
    """The planned shots as a Food Files CSV in the project, to tune by hand and Generate again."""
    planned = getattr(app, "_ff_planned", None)
    rn = _runner()
    if not planned or rn is None:
        return
    try:
        from foodfiles import csvplan

        dest = _state_dir(app) / "plan.csv"
        dest.write_text(csvplan.from_plan(rn.load(planned["plan"])), encoding="utf-8")
        app._ff_status_var.set(f"Saved {dest}. Edit it, choose it as the Food Files CSV, then Generate again.")
        app._append_log(f"{TAG} plan saved as CSV: {dest}\n")
    except Exception as exc:  # noqa: BLE001
        app._ff_status_var.set(f"Could not save the CSV: {type(exc).__name__}: {exc}")
