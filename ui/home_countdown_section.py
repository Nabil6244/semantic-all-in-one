"""Home Countdown: its own style page. A topic ('10 cheapest homes in Texas'), Zillow links, or a folder of your own houses
-> an automatic 'Top N homes for sale' video with a host: #N stickers, price slams, facts counters, a US map pin, photo
tours with feature chips, price-per-square-foot bars, the full ranking board, the host's name bar, a subscribe pop and a
thumbnail.

Generate = houses (RealtyAPI, the key from the Research tab's RealtyAPI box; or your folder) + the countdown script + the
voice + the host (Flow; his clips use Flow video credits once per line). Render = the video + thumbnail in the project's
final folder. All work lives in home_countdown/runner.py, imported only inside the button handlers. Nothing starts until
Generate. No Gemini.

Each project remembers this page (state/home_countdown/settings.json, the plan in state/home_countdown/plan.json).
app.py only calls in here: activate / deactivate / resume_on_open / sync_cta / cta, and reads `_hcd_block` / `_hcd_running`
/ `_hcd_active`."""

from __future__ import annotations

import importlib
import json
import re
import sys
import threading
from pathlib import Path
from typing import Any, Optional

import customtkinter as ctk

from . import theme as T
from .style_kit import render_panel, section
from .widgets import make_button

STYLE = "Home Countdown"
TAG = "[HOME COUNTDOWN]"
VOICES = {"Andrew (US)": "en-US-AndrewNeural", "Brian (US)": "en-US-BrianNeural", "Guy (US)": "en-US-GuyNeural",
          "Christopher (US)": "en-US-ChristopherNeural", "Eric (US)": "en-US-EricNeural"}
TALKING = {"Flow voice: he says his own lines, lips match (one Flow clip per host line)": "flow",
           "Three talking clips looped under the free voice (Flow, made once)": "clips",
           "Host picture with a slow push (free)": "off"}
COUNTS = {"10 houses": 10, "8 houses": 8, "12 houses": 12, "15 houses": 15, "5 houses": 5}
SOUND = {"Voice + effects + music": "music", "Voice + effects": "fx", "Voice only": "voice"}
RESOLUTIONS = {"1080p final": False, "720p fast preview": True}
HOSTS = {"Marcus (real-estate host, navy blazer)": "marcus"}
_ROOT = Path(__file__).resolve().parent.parent


def _runner():
    try:
        base = Path(getattr(sys, "_MEIPASS", _ROOT)) if getattr(sys, "frozen", False) else _ROOT
        if str(base) not in sys.path:
            sys.path.insert(0, str(base))
        return importlib.import_module("home_countdown.runner")
    except Exception as exc:  # noqa: BLE001
        from tkinter import messagebox

        messagebox.showerror("Home Countdown is not installed", f"The home_countdown folder could not be loaded:\n{type(exc).__name__}: {exc}")
        return None


def _load_hosts() -> None:
    try:
        from prepper_host import host as _h
        for n in _h.names():
            if n not in HOSTS.values() and n != "dale":
                HOSTS[_h.load(n).get("name") or n.title()] = n
    except Exception:  # noqa: BLE001
        pass


def _label(parent, text, row, col=0):
    ctk.CTkLabel(parent, text=text, font=ctk.CTkFont(size=12), text_color=T.MUTED).grid(row=row, column=col, padx=(0, 8), sticky="w")


def build(app: Any, parent: Any, *, row: int = 9) -> None:
    app._hcd_topic_var = ctk.StringVar(value="")
    app._hcd_links_var = ctk.StringVar(value="")
    app._hcd_folder_var = ctk.StringVar(value="")
    app._hcd_voice_var = ctk.StringVar(value="")
    app._hcd_count_var = ctk.StringVar(value=next(iter(COUNTS)))
    app._hcd_edge_var = ctk.StringVar(value=next(iter(VOICES)))
    _load_hosts()
    app._hcd_host_var = ctk.StringVar(value=next(iter(HOSTS)))
    app._hcd_talk_var = ctk.StringVar(value=next(iter(TALKING)))
    app._hcd_sound_var = ctk.StringVar(value=next(iter(SOUND)))
    app._hcd_res_var = ctk.StringVar(value=next(iter(RESOLUTIONS)))
    app._hcd_status_var = ctk.StringVar(value="")
    app._hcd_cancel = threading.Event()
    app._hcd_running = getattr(app, "_hcd_running", False)
    app._hcd_planned = None

    block = ctk.CTkFrame(parent, fg_color="transparent")
    block.grid(row=row, column=0, sticky="ew", pady=(0, 12))
    block.grid_columnconfigure(0, weight=1)
    app._hcd_block = block

    body = section(block, 0, 1, "Houses", "a topic (the app finds the listings), Zillow links, or your own folder")
    rows = ctk.CTkFrame(body, fg_color="transparent")
    rows.grid(row=0, column=0, sticky="ew")
    rows.grid_columnconfigure(1, weight=1)
    _label(rows, "Topic", 0)
    ctk.CTkEntry(rows, textvariable=app._hcd_topic_var, height=34,
                 placeholder_text="10 cheapest homes in Texas  ·  mansions under $1M in Florida  ·  lake houses in Michigan"
                 ).grid(row=0, column=1, sticky="ew", pady=(0, 6))
    _label(rows, "Or Zillow links", 1)
    ctk.CTkEntry(rows, textvariable=app._hcd_links_var, height=34,
                 placeholder_text="paste listing links, separated by spaces or commas (the topic is then only the title)"
                 ).grid(row=1, column=1, sticky="ew", pady=(0, 6))
    app._path_row(2, "Or your own houses", app._hcd_folder_var, lambda: _browse(app, "folder"), parent=rows,
                  placeholder_text="a folder: one sub-folder per house, photos + facts.json (price, city, state, beds, baths, sqft…)")
    app._path_row(3, "Your voice", app._hcd_voice_var, lambda: _browse(app, "voice"), parent=rows,
                  placeholder_text="Optional: your voiceover file; empty = a free voice below")
    vrow = ctk.CTkFrame(body, fg_color="transparent")
    vrow.grid(row=1, column=0, sticky="w", pady=(8, 0))
    _label(vrow, "How many", 0)
    ctk.CTkOptionMenu(vrow, values=list(COUNTS), variable=app._hcd_count_var, width=120).grid(row=0, column=1, padx=(0, 16))
    _label(vrow, "Free voice", 2)
    ctk.CTkOptionMenu(vrow, values=list(VOICES), variable=app._hcd_edge_var, width=160).grid(row=0, column=3)
    ctk.CTkLabel(body, text="Finding houses by topic or link uses your RealtyAPI key (Research tab → RealtyAPI). The countdown "
                            "builds to number one: cheapest topics end on the cheapest house, luxury topics on the priciest. "
                            "Listing photos belong to their agents, so keep the commentary on top of them.",
                 font=ctk.CTkFont(size=11), text_color=T.MUTED, anchor="w", justify="left", wraplength=600).grid(row=2, column=0, sticky="w", pady=(6, 0))

    body = section(block, 1, 2, "Host and look")
    out = ctk.CTkFrame(body, fg_color="transparent")
    out.grid(row=0, column=0, sticky="w")
    _label(out, "Host", 0)
    app._hcd_host_menu = ctk.CTkOptionMenu(out, values=list(HOSTS), variable=app._hcd_host_var, width=280)
    app._hcd_host_menu.grid(row=0, column=1, padx=(0, 16), sticky="w")
    _label(out, "Host on screen", 1)
    ctk.CTkOptionMenu(out, values=list(TALKING), variable=app._hcd_talk_var, width=420).grid(row=1, column=1, pady=(8, 0), sticky="w")
    _label(out, "Sound", 2)
    ctk.CTkOptionMenu(out, values=list(SOUND), variable=app._hcd_sound_var, width=240).grid(row=2, column=1, pady=(8, 0), sticky="w")
    _label(out, "Resolution", 3)
    ctk.CTkOptionMenu(out, values=list(RESOLUTIONS), variable=app._hcd_res_var, width=180).grid(row=3, column=1, pady=(8, 0), sticky="w")
    ctk.CTkLabel(body, text="The host is made once in Flow (portrait and set picture, free) and kept for every video. With the Flow "
                            "voice each host line is one Flow clip, made once and reused if the line comes back.",
                 font=ctk.CTkFont(size=11), text_color=T.MUTED, anchor="w", justify="left", wraplength=600).grid(row=1, column=0, sticky="w", pady=(6, 0))

    body = section(block, 2, 3, "Generate, then Render", "Generate finds the houses, writes the script and plans the shots; Render draws the video")
    go = ctk.CTkFrame(body, fg_color="transparent")
    go.grid(row=0, column=0, sticky="w")
    app._hcd_generate_btn = ctk.CTkButton(go, text="Generate", width=170, height=40, corner_radius=6, fg_color=T.ACCENT, hover_color=T.ACCENT_HOV,
                                          text_color=T.ACCENT_DARK, font=ctk.CTkFont(size=13, weight="bold"), command=lambda: on_generate(app))
    app._hcd_generate_btn.grid(row=0, column=0, padx=(0, 10))
    app._hcd_render_btn = ctk.CTkButton(go, text="Render", width=170, height=40, corner_radius=6, fg_color=T.ACCENT, hover_color=T.ACCENT_HOV,
                                        text_color=T.ACCENT_DARK, font=ctk.CTkFont(size=13, weight="bold"), command=lambda: on_render(app), state="disabled")
    app._hcd_render_btn.grid(row=0, column=1, padx=(0, 10))
    app._hcd_stop_btn = make_button(go, "Stop", lambda: cancel(app), size="sm", width=90, state="disabled")
    app._hcd_stop_btn.grid(row=0, column=2, padx=(0, 10))
    ctk.CTkLabel(body, textvariable=app._hcd_status_var, font=ctk.CTkFont(size=11), text_color=T.MUTED, anchor="w", justify="left",
                 wraplength=600).grid(row=1, column=0, sticky="ew", pady=(8, 0))
    render_panel(app, body, row=2)
    block.grid_remove()
    for v in (app._hcd_topic_var, app._hcd_links_var, app._hcd_folder_var, app._hcd_voice_var, app._hcd_count_var, app._hcd_edge_var,
              app._hcd_host_var, app._hcd_talk_var, app._hcd_sound_var, app._hcd_res_var):
        v.trace_add("write", lambda *_a: _changed(app))


# ------------------------------------------------------------------ picks
def _links(text: str) -> list:
    return [x for x in re.split(r"[,\s]+", text or "") if x.startswith("http")]


def _picks(app: Any) -> dict:
    return {"topic": app._hcd_topic_var.get().strip(), "links": app._hcd_links_var.get().strip(), "folder": app._hcd_folder_var.get().strip(),
            "voice": app._hcd_voice_var.get().strip(), "count": app._hcd_count_var.get(), "edge": app._hcd_edge_var.get(),
            "host": app._hcd_host_var.get(), "talk": app._hcd_talk_var.get(), "sound": app._hcd_sound_var.get(), "res": app._hcd_res_var.get()}


def _sig(app: Any) -> list:
    p = _picks(app)
    return [p[k] for k in ("topic", "links", "folder", "voice", "count", "edge", "host", "talk", "sound", "res")]


def _changed(app: Any) -> None:
    """A pick changed: remember it; a Generate made for other picks no longer counts. Nothing starts here."""
    p = getattr(app, "_hcd_planned", None)
    if p and p["sig"] != _sig(app) and not getattr(app, "_hcd_restoring", False):
        app._hcd_planned = None
        _sync_buttons(app)
        app._sync_primary_cta()
    _save(app)


def _state_dir(app: Any) -> Optional[Path]:
    ws = getattr(app, "_workspace", None)
    return Path(ws.state_dir) / "home_countdown" if ws is not None else None


def _read_settings(app: Any) -> dict:
    d = _state_dir(app)
    try:
        f = d / "settings.json" if d else None
        return json.loads(f.read_text(encoding="utf-8")) if f is not None and f.is_file() else {}
    except Exception:  # noqa: BLE001
        return {}


def _save(app: Any) -> None:
    d = _state_dir(app)
    if d is None or getattr(app, "_hcd_restoring", False) or getattr(app, "_hcd_topic_var", None) is None:
        return
    try:
        data = {"active": bool(getattr(app, "_hcd_active", False)), "picks": _picks(app), "planned": getattr(app, "_hcd_planned", None)}
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / "settings.tmp"
        tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
        tmp.replace(d / "settings.json")
    except Exception:  # noqa: BLE001 - remembering is a convenience, never a failure
        pass


def _restore(app: Any) -> None:
    ws = getattr(app, "_workspace", None)
    key = str(getattr(ws, "state_dir", "")) if ws is not None else ""
    if key == getattr(app, "_hcd_restored_for", None) or getattr(app, "_hcd_running", False):
        return
    app._hcd_restored_for = key
    app._hcd_planned = None
    d = _read_settings(app)
    if not d:
        return
    app._hcd_restoring = True
    try:
        p = d.get("picks") or {}
        for var, k, allowed in ((app._hcd_topic_var, "topic", None), (app._hcd_links_var, "links", None),
                                (app._hcd_folder_var, "folder", None), (app._hcd_voice_var, "voice", None),
                                (app._hcd_count_var, "count", COUNTS), (app._hcd_edge_var, "edge", VOICES),
                                (app._hcd_host_var, "host", HOSTS), (app._hcd_talk_var, "talk", TALKING),
                                (app._hcd_sound_var, "sound", SOUND), (app._hcd_res_var, "res", RESOLUTIONS)):
            v = p.get(k)
            if v is not None and (allowed is None or v in allowed):
                var.set(v)
        pl = d.get("planned")
        if pl and pl.get("sig") == _sig(app) and Path(pl.get("plan", "")).is_file():
            app._hcd_planned = pl
            app._hcd_status_var.set("Restored: planned and ready. Click Render.")
    finally:
        app._hcd_restoring = False


def resume_on_open(app: Any) -> None:
    if _read_settings(app).get("active"):
        app.ui_call(lambda: app._on_style_pick(STYLE))


def _browse(app: Any, kind: str) -> None:
    from tkinter import filedialog

    if kind == "folder":
        path = filedialog.askdirectory(title="Choose the folder of houses")
        if path:
            app._hcd_folder_var.set(path)
        return
    path = filedialog.askopenfilename(title="Choose your voiceover", filetypes=[("Audio", "*.mp3 *.wav *.m4a *.aac *.flac *.ogg"), ("All files", "*.*")])
    if path:   # remembered only: nothing is read until Generate
        app._hcd_voice_var.set(path)


# ------------------------------------------------------------------ page
def activate(app: Any) -> None:
    if getattr(app, "_hcd_running", False):
        return
    app._war_deactivate()
    app._health_deactivate()
    app._pakmap_deactivate()
    if hasattr(app, "_overscaled_enabled_var") and app._overscaled_enabled_var.get():
        app._overscaled_enabled_var.set(False)
        app._overscaled_controls.grid_remove()
    app.generation_mode = "normal"
    if getattr(app, "_hcd_block", None) is None:
        build(app, app._view_visual_director.content, row=9)
    app._hcd_active = True
    _restore(app)
    _save(app)
    app._hcd_block.grid()
    _sync_buttons(app)


def deactivate(app: Any, *, remember: bool = True) -> None:
    if getattr(app, "_hcd_active", False):
        app._hcd_active = False
        if remember:
            _save(app)
        block = getattr(app, "_hcd_block", None)
        if block is not None:
            block.grid_remove()


def _sync_buttons(app: Any) -> None:
    if getattr(app, "_hcd_generate_btn", None) is None:
        return
    running = getattr(app, "_hcd_running", False)
    app._hcd_generate_btn.configure(state="disabled" if running else "normal")
    app._hcd_render_btn.configure(state="normal" if (app._hcd_planned and not running) else "disabled")
    app._hcd_stop_btn.configure(state="normal" if running and not app._hcd_cancel.is_set() else "disabled")


def sync_cta(app: Any) -> None:
    _sync_buttons(app)
    if getattr(app, "_hcd_running", False):
        app._cta_action = "hcd_cancel"
        app.stage_var.set("GENERATING")
        stopping = app._hcd_cancel.is_set()
        app.hint_var.set("Stopping…" if stopping else "Working — click Stop to cancel.")
        app._set_generate_btn(state="disabled" if stopping else "normal", text="Stopping…" if stopping else "Stop")
        return
    if app._workspace is None:
        app._cta_action = "picker"
        app.stage_var.set("SETUP")
        app.hint_var.set("Choose a project to get started.")
        app._set_generate_btn(state="normal", text="Choose project")
        return
    if app._hcd_planned:
        app._cta_action = "hcd_render"
        app.stage_var.set("RENDER")
        app.hint_var.set("Planned. Click Render to draw the video.")
        app._set_generate_btn(state="normal", text="Render")
        return
    app._cta_action = "hcd_generate"
    app.stage_var.set("PLAN")
    app.hint_var.set("Type a topic (or paste Zillow links, or choose your folder), then click Generate.")
    app._set_generate_btn(state="normal", text="Generate")


def cta(app: Any, action: str) -> None:
    if action == "hcd_cancel":
        cancel(app)
    elif action == "hcd_render":
        on_render(app)
    else:
        on_generate(app)


def cancel(app: Any) -> None:
    if not getattr(app, "_hcd_running", False) or app._hcd_cancel.is_set():
        return
    app._hcd_cancel.set()
    app._append_log(f"{TAG} Stop requested.\n")
    app._sync_primary_cta()


def _progress(app: Any):
    def cb(frac: float, msg: str = "") -> None:
        app.ui_latest("style_progress", lambda: (app._hcd_status_var.set(f"{int(frac * 100)}%  {msg}".strip()), app.progress.set(max(0.0, min(1.0, frac))),
                              app._export_progress(max(0.0, min(1.0, frac)), msg or "")))
    return cb


def _log(app: Any):
    return lambda m: app.ui_call(lambda: app._append_log(f"{TAG} {m}\n"))


def _start(app: Any, name: str, job, done, end=None) -> None:
    app._hcd_cancel.clear()
    app._hcd_running = True
    app._sync_primary_cta()

    def worker() -> None:
        result, error = None, ""
        try:
            result = job()
        except Exception as exc:  # noqa: BLE001 - shown to the user, never silent
            error = "Stopped." if app._hcd_cancel.is_set() else f"{type(exc).__name__}: {exc}"

        def finish() -> None:
            app._hcd_running = False
            if error:
                app._hcd_status_var.set(error)
                app._append_log(f"{TAG} {error}\n")
            else:
                try:
                    done(result)
                except Exception as exc:  # noqa: BLE001
                    app._hcd_status_var.set(f"{type(exc).__name__}: {exc}")
            if end is not None:
                end(error)
            app._sync_primary_cta()

        app.ui_call(finish)

    threading.Thread(target=worker, name=name, daemon=True).start()


def on_generate(app: Any) -> None:
    from tkinter import messagebox

    if getattr(app, "_hcd_running", False):
        return
    if app._workspace is None:
        messagebox.showerror("Cannot start", "Create or choose a project first.")
        return
    p = _picks(app)
    links = _links(p["links"])
    if not p["topic"] and not links and not p["folder"]:
        messagebox.showerror("Cannot start", "Type a topic, paste Zillow links, or choose a folder of houses first.")
        return
    if p["folder"] and not Path(p["folder"]).is_dir():
        messagebox.showerror("Cannot start", f"The folder is not there: {p['folder']}")
        return
    if p["voice"] and not Path(p["voice"]).is_file():
        messagebox.showerror("Cannot start", f"The voice file is not there: {p['voice']}")
        return
    rn = _runner()
    if rn is None:
        return
    if not p["folder"]:
        from home_countdown import listings
        if not listings.api_key():
            messagebox.showerror("RealtyAPI key needed", "Finding houses by topic or link needs your RealtyAPI key: open the Research "
                                 "tab, paste it in the RealtyAPI box and save. Or choose a folder of your own houses.")
            return
    app._hcd_planned = None
    _save(app)
    sig = _sig(app)
    plan_path = _state_dir(app) / "plan.json"
    app._hcd_status_var.set("Finding the houses, writing the countdown, making the host…")
    app._append_log(f"{TAG} Generate: houses, script, voice and host\n")

    def job():
        r = rn.plan(topic=p["topic"], links=links or None, folder=p["folder"] or None, count=COUNTS.get(p["count"], 10),
                    host=HOSTS.get(p["host"], "marcus"), talking=TALKING.get(p["talk"], "flow"), preview=RESOLUTIONS.get(p["res"], False),
                    edge_voice=VOICES.get(p["edge"]), voice_file=p["voice"] or None, sound=SOUND.get(p["sound"], "music"),
                    log=_log(app), cancel=app._hcd_cancel.is_set)
        rn.save(r["spec"], plan_path)
        return r

    def ready(r) -> None:
        app._hcd_planned = {"sig": sig, "plan": str(plan_path)}
        host = f"; host {r['host']} with {r['host_clips']} spoken clip(s)" if r.get("host_ready") else "; no host pictures yet (Flow)"
        msg = f"'{r['title']}': {r['houses']} houses, {r['shots']} shots, ~{r['seconds'] / 60:.1f} min{host}. Click Render."
        app._hcd_status_var.set(msg)
        app._append_log(f"{TAG} {msg}\n")
        _save(app)

    _start(app, "home-countdown-plan", job, ready)


def on_render(app: Any) -> None:
    from tkinter import messagebox

    if getattr(app, "_hcd_running", False):
        return
    ws, planned = app._workspace, app._hcd_planned
    if ws is None or not planned:
        messagebox.showerror("Cannot start", "Click Generate first: Render needs a plan.")
        return
    if planned["sig"] != _sig(app):
        messagebox.showinfo("Click Generate first", "You changed the houses, voice or options after Generate. Click Generate again, then Render.")
        return
    rn = _runner()
    if rn is None:
        return
    out_path = ws.next_final_path()
    app.output_var.set(str(out_path))
    app._hcd_status_var.set("Rendering…")
    app._append_log(f"{TAG} Render -> {out_path.name}\n")
    run = app._track_generation_start("home_countdown")

    def end(error: str) -> None:
        from export_state import run_outcome

        done = run_outcome(error, out_path if Path(out_path).is_file() else None, stopped=app._hcd_cancel.is_set())
        app._track_generation_end(run, done, output_path=out_path if done == "completed" else None, validated=done == "completed",
                                  message=error or ("" if done != "failed" else "Render finished, but no video was written."))

    def job():
        return rn.render(rn.load(planned["plan"]), str(out_path), progress=_progress(app), cancel=app._hcd_cancel.is_set, log=_log(app))

    def done(r) -> None:
        thumb = f" Thumbnail: {Path(r['thumbnail']).name}." if r.get("thumbnail") else ""
        msg = f"Done: {out_path.name} ({r['seconds'] / 60:.1f} min).{thumb}"
        app._hcd_status_var.set(msg)
        app._append_log(f"{TAG} {msg}\n")

    _start(app, "home-countdown-render", job, done, end)
