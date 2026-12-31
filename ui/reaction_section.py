"""Reaction Compilation: its own style page. Real people's TikTok clips on one subject (USA or UK) + a narrator: cold open,
chapters, number cards, verdicts, creator credits, bleeped swearing, a thumbnail and the YouTube text.

Generate = get the clips (your links, saved creators, the clip bank), listen to them (Whisper, on this computer), then one AI
request: Claude (Claude Code, signed in), Gemini (the app's key or Gemini CLI), or no AI here at all: copy the prompt into any
AI chat and paste its answer. Review = every clip and line, to edit, move or remove. Render = the video. The AI only chooses
clips and writes lines. All work lives in reaction/runner.py, imported only inside the button handlers. Nothing starts until
Generate.

Each project remembers this page (state/reaction/settings.json; request.json, spec.json and the work files beside it).
app.py only calls in here: activate / deactivate / resume_on_open / sync_cta / cta, and reads `_rx_block` / `_rx_running` / `_rx_active`."""

from __future__ import annotations

import copy
import importlib
import json
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

import customtkinter as ctk

from . import theme as T
from .style_kit import render_panel, section
from .widgets import make_button

STYLE = "Reaction Compilation"
TAG = "[REACTION]"
OTHER = "Something else (my links)"
CATEGORIES = {"USA": ("Housing and rent", "Jobs and layoffs", "Retirement", "Cost of living", "Entitled people and rude customers", OTHER),
              "UK": ("Supermarkets and cost of living", OTHER)}          # the same names as reaction/runner.py REGIONS
SOURCES = {"Find clips for me (no links needed)": "auto", "My links only": "links", "My links + saved clips": "links+bank", "Newest from saved creators + saved clips": "creators+bank",
           "Saved clips only": "bank"}
ENGINES = {"Claude (signed in on this computer)": "claude", "Gemini (your key, or signed in)": "gemini",
           "No AI here: copy the prompt, paste the answer": "paste"}
LENGTHS = {"About 3 minutes (test)": 3.0, "About 8 minutes": 8.0, "About 15 minutes": 15.0, "About 25 minutes": 25.0}
VOICES = {"USA": {"Andrew (US, calm man)": "en-US-AndrewNeural", "Brian (US)": "en-US-BrianNeural", "Jenny (US, warm woman)": "en-US-JennyNeural"},
          "UK": {"Ryan (British man)": "en-GB-RyanNeural", "Sonia (British woman)": "en-GB-SoniaNeural", "Thomas (British man)": "en-GB-ThomasNeural"}}
_ROOT = Path(__file__).resolve().parent.parent
_PLAN_KEYS = ("region", "category", "topic", "links", "source", "creators", "minutes", "facts", "notes", "counter")


def _load(name: str):
    base = Path(getattr(sys, "_MEIPASS", _ROOT)) if getattr(sys, "frozen", False) else _ROOT
    if str(base) not in sys.path:
        sys.path.insert(0, str(base))
    return importlib.import_module(name)


def _runner():
    try:
        return _load("reaction.runner")
    except Exception as exc:  # noqa: BLE001
        from tkinter import messagebox

        messagebox.showerror("Reaction Compilation is not installed", f"The reaction folder could not be loaded:\n{type(exc).__name__}: {exc}")
        return None


def _label(parent, text, row, col=0, **kw):
    ctk.CTkLabel(parent, text=text, font=ctk.CTkFont(size=12), text_color=T.MUTED).grid(row=row, column=col, padx=(0, 8), sticky="w", **kw)


def _note(parent, text, row, **kw):
    lbl = ctk.CTkLabel(parent, text=text, font=ctk.CTkFont(size=11), text_color=T.MUTED, anchor="w", justify="left", wraplength=600)
    lbl.grid(row=row, column=0, sticky="w", pady=(6, 0), **kw)
    return lbl


def _box(app, parent, row, height):
    b = ctk.CTkTextbox(parent, height=height, corner_radius=6, border_width=1, border_color=T.BORDER, font=ctk.CTkFont(size=12), wrap="word")
    b.grid(row=row, column=0, sticky="ew", pady=(2, 0))
    for ev in ("<KeyRelease>", "<<Paste>>", "<<Cut>>"):
        b.bind(ev, lambda _e: app.after(30, lambda: _changed(app)))
    return b


def build(app: Any, parent: Any, *, row: int = 9) -> None:
    V = ctk.StringVar
    app._rx_vars = {"region": V(value="USA"), "category": V(value=CATEGORIES["USA"][0]), "topic": V(value=""), "source": V(value=next(iter(SOURCES))),
                    "creators": V(value="10"), "minutes": V(value="About 8 minutes"), "engine": V(value=next(iter(ENGINES))),
                    "voice": V(value=next(iter(VOICES["USA"]))), "notes": V(value=""), "captions": V(value="0"), "counter": V(value="0"),
                    "talking_host": V(value="0")}
    v = app._rx_vars
    app._rx_status_var = V(value="")
    app._rx_cancel = threading.Event()
    app._rx_running = getattr(app, "_rx_running", False)
    app._rx_planned = None

    block = ctk.CTkFrame(parent, fg_color="transparent")
    block.grid(row=row, column=0, sticky="ew", pady=(0, 12))
    block.grid_columnconfigure(0, weight=1)
    app._rx_block = block

    body = section(block, 0, 1, "Subject and clips", "whose stories, and where they come from")
    body.grid_columnconfigure(0, weight=1)
    r = ctk.CTkFrame(body, fg_color="transparent")
    r.grid(row=0, column=0, sticky="ew")
    r.grid_columnconfigure(3, weight=1)
    _label(r, "Country", 0)
    ctk.CTkOptionMenu(r, values=list(CATEGORIES), variable=v["region"], width=90, command=lambda _c: _region_changed(app)).grid(row=0, column=1, padx=(0, 16), sticky="w")
    _label(r, "Subject", 0, 2)
    app._rx_cat_menu = ctk.CTkOptionMenu(r, values=list(CATEGORIES["USA"]), variable=v["category"], width=260)
    app._rx_cat_menu.grid(row=0, column=3, sticky="w")
    _label(r, "Topic", 1)
    ctk.CTkEntry(r, textvariable=v["topic"], height=34, placeholder_text="what this video is about: rent went up again · laid off after 20 years"
                 ).grid(row=1, column=1, columnspan=3, sticky="ew", pady=(8, 0))
    _label(r, "Clips from", 2)
    ctk.CTkOptionMenu(r, values=list(SOURCES), variable=v["source"], width=300).grid(row=2, column=1, columnspan=3, sticky="w", pady=(8, 0))
    app._rx_creators_row = c = ctk.CTkFrame(r, fg_color="transparent")
    c.grid(row=3, column=1, columnspan=3, sticky="w", pady=(6, 0))
    _label(c, "How many creators to look at", 0)
    ctk.CTkOptionMenu(c, values=["5", "10", "20", "40"], variable=v["creators"], width=80).grid(row=0, column=1)
    app._rx_links_part = lp = ctk.CTkFrame(body, fg_color="transparent")
    lp.grid(row=1, column=0, sticky="ew", pady=(8, 0))
    lp.grid_columnconfigure(0, weight=1)
    _label(lp, "TikTok, Instagram or YouTube Shorts links, one per line", 0)
    app._rx_links_box = _box(app, lp, 1, 110)
    _note(body, "Paste the clips you like, or choose 'Find clips for me' above and the app finds them itself. Instagram "
                "links use the sign-in of your Chrome. The clips belong to the people who made them: every one is credited on screen and in the "
                "YouTube text, and using them is your decision.", 2)

    body = section(block, 1, 2, "Who chooses the clips and writes the lines")
    body.grid_columnconfigure(0, weight=1)
    r = ctk.CTkFrame(body, fg_color="transparent")
    r.grid(row=0, column=0, sticky="w")
    ctk.CTkOptionMenu(r, values=list(ENGINES), variable=v["engine"], width=330).grid(row=0, column=0, padx=(0, 10))
    app._rx_setup_btn = make_button(r, "Set up / sign in", lambda: _setup_ai(app), size="sm", width=130)
    app._rx_setup_btn.grid(row=0, column=1, padx=(0, 8))
    app._rx_check_btn = make_button(r, "Check", lambda: _check_ai(app), size="sm", width=80)
    app._rx_check_btn.grid(row=0, column=2)
    app._rx_ai_note = _note(body, "", 1)
    _label(body, "Facts and real cases, each with its source: 10 to 15 make the narrator worth hearing. Numbers in no clip and not here are flagged.", 2)
    app._rx_facts_box = _box(app, body, 3, 64)
    ctk.CTkEntry(body, textvariable=v["notes"], height=34, placeholder_text="Optional wish: focus on single parents · end on a hopeful story"
                 ).grid(row=4, column=0, sticky="ew", pady=(8, 0))

    body = section(block, 2, 3, "Video")
    r = ctk.CTkFrame(body, fg_color="transparent")
    r.grid(row=0, column=0, sticky="w")
    _label(r, "Length", 0)
    ctk.CTkOptionMenu(r, values=list(LENGTHS), variable=v["minutes"], width=200).grid(row=0, column=1, padx=(0, 16), sticky="w")
    _label(r, "Narrator", 0, 2)
    app._rx_voice_menu = ctk.CTkOptionMenu(r, values=list(VOICES["USA"]), variable=v["voice"], width=210)
    app._rx_voice_menu.grid(row=0, column=3, sticky="w")
    for k, (key, text) in enumerate((("captions", "Word captions on the clips (for clips without their own)"),
                                     ("counter", "Running money counter in the corner"),
                                     ("talking_host", "Talking host on camera for up to 8 lines (American man, made in Flow, uses Flow video credits)"))):
        ctk.CTkCheckBox(body, text=text, variable=v[key], onvalue="1", offvalue="0", font=ctk.CTkFont(size=12)).grid(row=1 + k, column=0, sticky="w", pady=(8, 0))

    body = section(block, 3, 4, "Generate, review, render", "Generate gets the clips and the script; look it over in Review; Render makes the video")
    go = ctk.CTkFrame(body, fg_color="transparent")
    go.grid(row=0, column=0, sticky="w")
    big = dict(width=120, height=40, corner_radius=6, fg_color=T.ACCENT, hover_color=T.ACCENT_HOV, text_color=T.ACCENT_DARK, font=ctk.CTkFont(size=13, weight="bold"))
    app._rx_generate_btn = ctk.CTkButton(go, text="Generate", command=lambda: on_generate(app), **big)
    app._rx_generate_btn.grid(row=0, column=0, padx=(0, 10))
    app._rx_paste_btn = make_button(go, "Paste answer", lambda: open_paste(app), width=110)
    app._rx_paste_btn.grid(row=0, column=1, padx=(0, 10))
    app._rx_review_btn = make_button(go, "Review", lambda: open_review(app), width=80)
    app._rx_review_btn.grid(row=0, column=2, padx=(0, 10))
    app._rx_render_btn = ctk.CTkButton(go, text="Render", command=lambda: on_render(app), state="disabled", **big)
    app._rx_render_btn.grid(row=0, column=3, padx=(0, 10))
    app._rx_stop_btn = make_button(go, "Stop", lambda: cancel(app), size="sm", width=70, state="disabled")
    app._rx_stop_btn.grid(row=0, column=4)
    ctk.CTkLabel(body, textvariable=app._rx_status_var, font=ctk.CTkFont(size=11), text_color=T.MUTED, anchor="w", justify="left",
                 wraplength=600).grid(row=1, column=0, sticky="ew", pady=(8, 0))
    render_panel(app, body, row=2)
    block.grid_remove()
    for x in v.values():
        x.trace_add("write", lambda *_a: _changed(app))
    _show_parts(app)


# ------------------------------------------------------------------ picks
def _region_changed(app: Any) -> None:
    v, reg = app._rx_vars, app._rx_vars["region"].get()
    app._rx_cat_menu.configure(values=list(CATEGORIES[reg]))
    app._rx_voice_menu.configure(values=list(VOICES[reg]))
    if v["category"].get() not in CATEGORIES[reg]:
        v["category"].set(CATEGORIES[reg][0])
    if v["voice"].get() not in VOICES[reg]:
        v["voice"].set(next(iter(VOICES[reg])))


def _show_parts(app: Any) -> None:
    v = app._rx_vars
    src, paste = SOURCES.get(v["source"].get(), "links"), ENGINES.get(v["engine"].get()) == "paste"
    for w, on in ((app._rx_creators_row, src == "creators+bank"), (app._rx_links_part, src in ("links", "links+bank")),
                  (app._rx_setup_btn, not paste), (app._rx_check_btn, not paste), (app._rx_paste_btn, paste)):
        w.grid() if on else w.grid_remove()


def _text(box: Any) -> str:
    return box.get("1.0", "end").strip()


def _picks(app: Any) -> Dict[str, str]:
    return {**{k: x.get().strip() for k, x in app._rx_vars.items()}, "links": _text(app._rx_links_box), "facts": _text(app._rx_facts_box)}


def _params(app: Any, rn: Any) -> Dict[str, Any]:
    p = _picks(app)
    src = SOURCES.get(p["source"], "links")
    return {"region": p["region"], "category": p["category"], "topic": p["topic"], "links": rn.links_in(p["links"]) if "links" in src else [],
            "source": src, "creators": int(p["creators"] or 10), "minutes": LENGTHS.get(p["minutes"], 8.0), "facts": p["facts"], "notes": p["notes"],
            "voice": VOICES[p["region"]].get(p["voice"], ""), "captions": p["captions"] == "1", "counter": p["counter"] == "1",
            "talking_host": p["talking_host"] == "1"}


def _sig(app: Any) -> List[str]:
    """What Generate depends on. Voice, captions and the talking host are read at Render, so changing them needs no new Generate."""
    p = _picks(app)
    return [p[k] for k in _PLAN_KEYS]


def _changed(app: Any) -> None:
    """A pick changed: remember it. Nothing starts here."""
    if getattr(app, "_rx_restoring", False):
        return
    _show_parts(app)
    p = app._rx_planned
    if p and p["sig"] != _sig(app) and not app._rx_running:
        app._rx_planned = None
        app._rx_status_var.set("You changed the subject, clips or length: click Generate again.")
        app._sync_primary_cta()
    _save(app)


def _folder(app: Any) -> Optional[Path]:
    ws = getattr(app, "_workspace", None)
    return Path(ws.state_dir) / "reaction" if ws is not None else None


def _read_settings(app: Any) -> dict:
    d = _folder(app)
    try:
        f = d / "settings.json" if d else None
        return json.loads(f.read_text(encoding="utf-8")) if f is not None and f.is_file() else {}
    except Exception:  # noqa: BLE001
        return {}


def _save(app: Any) -> None:
    d = _folder(app)
    if d is None or getattr(app, "_rx_restoring", False) or getattr(app, "_rx_vars", None) is None:
        return
    try:
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / "settings.tmp"
        tmp.write_text(json.dumps({"active": bool(getattr(app, "_rx_active", False)), "picks": _picks(app), "planned": app._rx_planned}, indent=1), encoding="utf-8")
        tmp.replace(d / "settings.json")
    except Exception:  # noqa: BLE001 - remembering is a convenience, never a failure
        pass


def _restore(app: Any) -> None:
    ws = getattr(app, "_workspace", None)
    key = str(getattr(ws, "state_dir", "")) if ws is not None else ""
    if key == getattr(app, "_rx_restored_for", None) or app._rx_running:
        return
    app._rx_restored_for = key
    app._rx_planned = None
    app._rx_status_var.set("")
    d = _read_settings(app)
    app._rx_restoring = True
    try:
        p = d.get("picks") or {}
        reg = p.get("region") if p.get("region") in CATEGORIES else "USA"
        allowed = {"region": CATEGORIES, "category": CATEGORIES[reg], "source": SOURCES, "engine": ENGINES, "minutes": LENGTHS, "voice": VOICES[reg]}
        for k, x in app._rx_vars.items():
            if p.get(k) is not None and (k not in allowed or p[k] in allowed[k]):
                x.set(p[k])
        _region_changed(app)
        for box, k in ((app._rx_links_box, "links"), (app._rx_facts_box, "facts")):
            box.delete("1.0", "end")
            box.insert("1.0", p.get(k) or "")
        pl = d.get("planned")
        need = "spec.json" if (pl or {}).get("ready") else "request.json"
        if pl and pl.get("sig") == _sig(app) and (_folder(app) / need).is_file():
            app._rx_planned = pl
            app._rx_status_var.set("Restored: the script is ready. Review it, or click Render." if pl.get("ready")
                                   else "Restored: the clips are ready. Paste the AI's answer.")
    finally:
        app._rx_restoring = False
    _show_parts(app)


def resume_on_open(app: Any) -> None:
    if _read_settings(app).get("active"):
        app.ui_call(lambda: app._on_style_pick(STYLE))


# ------------------------------------------------------------------ AI sign-in
def _settings(app: Any) -> dict:
    s = dict(getattr(app, "_settings", None) or {})
    var = getattr(app, "gemini_key_var", None)
    if var is not None and var.get().strip():
        s["gemini_api_key"] = var.get().strip()
    return s


def _engine(app: Any) -> str:
    return ENGINES.get(app._rx_vars["engine"].get(), "claude")


def _has_gemini_key(app: Any) -> bool:
    try:
        return bool(_load("visual_director.llm").gemini_configured(_settings(app)))
    except Exception:  # noqa: BLE001
        return False


def _setup_ai(app: Any) -> None:
    eng = _engine(app)
    if eng == "gemini" and _has_gemini_key(app):
        app._rx_ai_note.configure(text="Your Gemini key from Settings is used. There is nothing to set up.")
        return
    try:
        _load("agent_kit.runner").open_setup_terminal(eng)
    except Exception as exc:  # noqa: BLE001
        from tkinter import messagebox
        messagebox.showerror("Set up", str(exc))
        return
    app._rx_ai_note.configure(text="A Terminal window opened. In it type  /login , sign in in the browser that opens, then type  /exit . Back here, click Check."
                              if eng == "claude" else "A Terminal window opened. Choose Login with Google and sign in, then type  /quit . Back here, click Check. "
                              "(Or add a Gemini key in Settings.)")


def _check_ai(app: Any) -> None:
    eng = _engine(app)
    if eng == "gemini" and _has_gemini_key(app):
        app._rx_ai_note.configure(text="Ready: your Gemini key from Settings is used.")
        return
    app._rx_ai_note.configure(text="Checking…")

    def work() -> None:
        try:
            _ok, msg = _load("agent_kit.runner").check_ready(eng)
        except Exception as exc:  # noqa: BLE001
            msg = str(exc)
        app.ui_call(lambda: app._rx_ai_note.configure(text=msg))

    threading.Thread(target=work, name="reaction-ai-check", daemon=True).start()


# ------------------------------------------------------------------ page
def activate(app: Any) -> None:
    if getattr(app, "_rx_running", False):
        return
    app._war_deactivate()
    app._health_deactivate()
    app._pakmap_deactivate()
    if hasattr(app, "_overscaled_enabled_var") and app._overscaled_enabled_var.get():
        app._overscaled_enabled_var.set(False)
        app._overscaled_controls.grid_remove()
    app.generation_mode = "normal"
    if getattr(app, "_rx_block", None) is None:
        build(app, app._view_visual_director.content, row=9)
    app._rx_active = True
    _restore(app)
    _save(app)
    app._rx_block.grid()
    _sync_buttons(app)


def deactivate(app: Any, *, remember: bool = True) -> None:
    if getattr(app, "_rx_active", False):
        app._rx_active = False
        if remember:
            _save(app)
        if getattr(app, "_rx_block", None) is not None:
            app._rx_block.grid_remove()


def _ready(app: Any) -> bool:
    return bool(app._rx_planned and app._rx_planned.get("ready"))


def _sync_buttons(app: Any) -> None:
    if getattr(app, "_rx_generate_btn", None) is None:
        return
    run, on = app._rx_running, lambda ok: "normal" if ok else "disabled"
    app._rx_generate_btn.configure(state=on(not run))
    app._rx_paste_btn.configure(state=on(not run and bool(app._rx_planned)))
    app._rx_review_btn.configure(state=on(not run and _ready(app)))
    app._rx_render_btn.configure(state=on(not run and _ready(app)))
    app._rx_stop_btn.configure(state=on(run and not app._rx_cancel.is_set()))


def sync_cta(app: Any) -> None:
    _sync_buttons(app)

    def show(action, stage, hint, text, state="normal"):
        app._cta_action = action
        app.stage_var.set(stage)
        app.hint_var.set(hint)
        app._set_generate_btn(state=state, text=text)

    if app._rx_running:
        stopping = app._rx_cancel.is_set()
        show("rx_cancel", "GENERATING", "Stopping…" if stopping else "Working — click Stop to cancel.", "Stopping…" if stopping else "Stop",
             "disabled" if stopping else "normal")
    elif app._workspace is None:
        show("picker", "SETUP", "Choose a project to get started.", "Choose project")
    elif _ready(app):
        show("rx_render", "RENDER", "The script is ready. Look it over in Review, then click Render.", "Render")
    elif app._rx_planned:
        show("rx_paste", "SCRIPT", "The prompt is copied. Paste it in any AI chat, then bring its answer back here.", "Paste answer")
    else:
        show("rx_generate", "PLAN", "Pick the country and subject, paste the clip links, then click Generate.", "Generate")


def cta(app: Any, action: str) -> None:
    {"rx_cancel": cancel, "rx_render": on_render, "rx_paste": open_paste}.get(action, on_generate)(app)


def cancel(app: Any) -> None:
    if not getattr(app, "_rx_running", False) or app._rx_cancel.is_set():
        return
    app._rx_cancel.set()
    app._append_log(f"{TAG} Stop requested.\n")
    app._sync_primary_cta()


def _progress(app: Any):
    def cb(frac: float, msg: str = "") -> None:
        f = max(0.0, min(1.0, frac))
        app.ui_latest("style_progress", lambda: (app._rx_status_var.set(f"{int(f * 100)}%  {msg}".strip()), app.progress.set(f), app._export_progress(f, msg or "")))
    return cb


def _log(app: Any):
    return lambda m: app.ui_call(lambda: app._append_log(f"{TAG} {m}\n"))


def _start(app: Any, name: str, job, done, end=None) -> None:
    app._rx_cancel.clear()
    app._rx_running = True
    app._sync_primary_cta()

    def worker() -> None:
        result, error = None, ""
        try:
            result = job()
        except (Exception, SystemExit) as exc:  # noqa: BLE001 - shown to the user, never silent
            error = "Stopped." if app._rx_cancel.is_set() else (str(exc) or type(exc).__name__)

        def finish() -> None:
            app._rx_running = False
            if error:
                app._rx_status_var.set(error)
                app._append_log(f"{TAG} {error}\n")
            else:
                try:
                    done(result)
                except Exception as exc:  # noqa: BLE001
                    app._rx_status_var.set(f"{type(exc).__name__}: {exc}")
            if end is not None:
                end(error)
            app._sync_primary_cta()

        app.ui_call(finish)

    threading.Thread(target=worker, name=name, daemon=True).start()


def _planned_text(r: Dict[str, Any]) -> str:
    flags = len(r["problems"])
    return (f"'{r['title']}': {r['clips']} clips in {r['chapters']} chapter(s), about {r['seconds'] / 60:.1f} min. " + (r["note"] + " " if r.get("note") else "")
            + (f"{flags} thing(s) to check: open Review." if flags else "Look it over in Review, then click Render."))


def _take(app: Any, r: Dict[str, Any], sig: List[str]) -> None:
    app._rx_planned = {"sig": sig, "ready": True}
    msg = _planned_text(r)
    app._rx_status_var.set(msg)
    app._append_log(f"{TAG} {msg}\n" + "".join(f"{TAG}   check {_where(p)}{p['text']}\n" for p in r["problems"]))
    _save(app)


def _where(p: Dict[str, Any]) -> str:
    return f"part {p['at'] + 1}: " if p.get("at") is not None else ""


def on_generate(app: Any) -> None:
    from tkinter import messagebox

    if getattr(app, "_rx_running", False):
        return
    if app._workspace is None:
        messagebox.showerror("Cannot start", "Create or choose a project first.")
        return
    rn = _runner()
    if rn is None:
        return
    p = _params(app, rn)
    if p["source"] == "links" and len(p["links"]) < rn.MIN_CLIPS:
        messagebox.showerror("Cannot start", f"Paste at least {rn.MIN_CLIPS} clip links, one per line, or choose a source with saved clips.")
        return
    if p["category"] == OTHER and p["source"] != "links":
        messagebox.showerror("Cannot start", "For a subject of your own the clips come from your links: choose 'My links only' and paste them.")
        return
    if p["category"] == OTHER and not p["topic"]:
        messagebox.showerror("Cannot start", "Type the topic: what is this video about?")
        return
    eng, folder, sig, settings = _engine(app), _folder(app), _sig(app), _settings(app)
    app._rx_planned = None
    _save(app)
    app._rx_status_var.set("Getting the clips…")
    app._append_log(f"{TAG} Generate: {p['region']}, {p['topic'] or p['category']}\n")

    def job():
        kw = dict(log=_log(app), progress=_progress(app), cancel=app._rx_cancel.is_set)
        rn.gather(p, folder, **kw)
        if app._rx_cancel.is_set():
            raise RuntimeError("Stopped.")
        return None if eng == "paste" else rn.write(folder, eng, settings, **kw)

    def done(r) -> None:
        if r is not None:
            _take(app, r, sig)
            return
        app._rx_planned = {"sig": sig, "ready": False}
        _copy_prompt(app)
        app._rx_status_var.set("The clips are ready and the prompt is copied. Paste it in any AI chat, copy its whole answer, then click Paste answer.")
        _save(app)

    _start(app, "reaction-generate", job, done)


# ------------------------------------------------------------------ copy / paste
def _copy_prompt(app: Any) -> None:
    app.clipboard_clear()
    app.clipboard_append((_folder(app) / "prompt.txt").read_text(encoding="utf-8"))


def _window(app: Any, title: str, size: str) -> ctk.CTkToplevel:
    old = getattr(app, "_rx_win", None)
    if old is not None and old.winfo_exists():
        old.destroy()
    w = app._rx_win = ctk.CTkToplevel(app)
    w.title(title)
    w.geometry(size)
    w.configure(fg_color=T.BG)
    w.grid_columnconfigure(0, weight=1)
    w.after(150, lambda: w.winfo_exists() and w.lift())
    return w


def open_paste(app: Any) -> None:
    if app._rx_running or not app._rx_planned:
        return
    w = _window(app, "Paste the AI's answer", "720x520")
    w.grid_rowconfigure(1, weight=1)
    ctk.CTkLabel(w, text="Paste the whole answer here (it starts with { and ends with }).", text_color=T.TEXT).grid(row=0, column=0, padx=16, pady=(14, 6), sticky="w")
    box = ctk.CTkTextbox(w, wrap="word", font=ctk.CTkFont(size=12))
    box.grid(row=1, column=0, padx=16, sticky="nsew")
    msg = ctk.CTkLabel(w, text="", text_color=T.MUTED, wraplength=660, justify="left")
    msg.grid(row=2, column=0, padx=16, pady=(6, 0), sticky="w")
    row = ctk.CTkFrame(w, fg_color="transparent")
    row.grid(row=3, column=0, padx=16, pady=12, sticky="e")

    def use() -> None:
        rn = _runner()
        if rn is None:
            return
        try:
            r = rn.use_answer(_folder(app), box.get("1.0", "end"))
        except Exception as exc:  # noqa: BLE001
            msg.configure(text=f"This answer cannot be used: {exc}. Ask the AI to send the complete JSON again.")
            return
        _take(app, r, app._rx_planned["sig"])
        w.destroy()
        app._sync_primary_cta()

    make_button(row, "Copy the prompt again", lambda: (_copy_prompt(app), msg.configure(text="Copied.")), width=170).pack(side="left", padx=(0, 10))
    make_button(row, "Use this answer", use, variant="primary", width=150).pack(side="left")
    app._rx_paste_ui = {"box": box, "use": use, "msg": msg}


# ------------------------------------------------------------------ review
def _play(path: str) -> None:
    if sys.platform == "win32":
        import os
        os.startfile(path)  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])


class _Row:
    """One part of the video in the review window; .value() gives the part back with the edits."""

    def __init__(self, parent: Any, seg: Dict[str, Any], clips: Dict[str, Any], move, remove):
        self.seg, self.edits = copy.deepcopy(seg), {}
        self.frame = f = ctk.CTkFrame(parent, fg_color=T.CARD, corner_radius=8, border_width=1, border_color=T.BORDER)
        f.grid_columnconfigure(0, weight=1)
        head = ctk.CTkFrame(f, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 0))
        kind = "CLIP" if "clip" in seg else "CHAPTER" if "chapter" in seg else "VERDICT" if "verdict" in seg else "NARRATOR"
        self.title = ctk.CTkLabel(head, text="", font=ctk.CTkFont(size=12, weight="bold"), text_color=T.TEXT)
        self.title.pack(side="left")
        for text, cmd in (("✕", lambda: remove(self)), ("↓", lambda: move(self, 1)), ("↑", lambda: move(self, -1))):
            make_button(head, text, cmd, size="sm", width=34).pack(side="right", padx=(4, 0))
        self.kind = kind
        body = ctk.CTkFrame(f, fg_color="transparent")
        body.grid(row=1, column=0, sticky="ew", padx=10, pady=(4, 4))
        body.grid_columnconfigure(0, weight=1)
        if kind == "CLIP":
            c = clips.get(seg["clip"]) or {}
            self.kind = ("OPENING CLIP" if seg.get("cold") else "CLIP") + f"  @{c.get('handle', '?')}"
            make_button(head, "Play", lambda: _play(c["path"]), size="sm", width=60).pack(side="right", padx=(4, 6))
            said = " ".join(s["text"] for s in c.get("sentences", []) if s["start"] >= seg["start"] - 0.3 and s["end"] <= seg["end"] + 0.3)
            ctk.CTkLabel(body, text=said or "(nothing said here)", font=ctk.CTkFont(size=12), text_color=T.MUTED, wraplength=640, justify="left", anchor="w").grid(row=0, column=0, sticky="w")
            r = ctk.CTkFrame(body, fg_color="transparent")
            r.grid(row=1, column=0, sticky="w", pady=(4, 0))
            self._entry(r, "From second", "start", 0, 70)
            self._entry(r, "to", "end", 2, 70)
            if not seg.get("cold"):
                self._entry(r, "Name line", "who", 4, 220)
        elif kind == "CHAPTER":
            self._entry(body, "", "chapter", 0, 420)
        else:
            if kind == "VERDICT":
                r = ctk.CTkFrame(body, fg_color="transparent")
                r.grid(row=1, column=0, sticky="w", pady=(4, 0))
                self._entry(r, "Question", "question", 0, 220)
                self._entry(r, "Verdict", "verdict", 2, 160)
            self.key = "say" if kind == "VERDICT" else "host"
            self.box = ctk.CTkTextbox(body, height=58, wrap="word", font=ctk.CTkFont(size=12))
            self.box.grid(row=0, column=0, sticky="ew")
            self.box.insert("1.0", seg.get(self.key, ""))
        for k in ("stat", "fact", "compare"):
            if isinstance(seg.get(k), dict):
                r = ctk.CTkFrame(body, fg_color="transparent")
                r.grid(row=2, column=0, sticky="w", pady=(4, 0))
                ctk.CTkLabel(r, text="Card on screen:  " + "  ·  ".join(str(x) for x in seg[k].values()), font=ctk.CTkFont(size=11), text_color=T.MUTED,
                             wraplength=520, justify="left").pack(side="left")
                make_button(r, "Remove card", lambda k=k, r=r: (self.seg.pop(k, None), r.destroy()), size="sm", width=100).pack(side="left", padx=(8, 0))
        self.warn = ctk.CTkLabel(f, text="", font=ctk.CTkFont(size=11), text_color=T.DANGER, wraplength=640, justify="left", anchor="w")

    def _entry(self, parent, label, key, col, width):
        if label:
            _label(parent, label, 0, col)
        var = self.edits[key] = ctk.StringVar(value=str(self.seg.get(key, "")))
        ctk.CTkEntry(parent, textvariable=var, width=width, height=28).grid(row=0, column=col + (1 if label else 0), padx=(0, 12), sticky="w")

    def show(self, n: int, problems: List[str]) -> None:
        self.title.configure(text=f"{n}.  {self.kind}")
        self.warn.configure(text="Check: " + "; ".join(problems))
        if problems:
            self.warn.grid(row=2, column=0, sticky="w", padx=10, pady=(0, 6))
        else:
            self.warn.grid_remove()

    def value(self) -> Dict[str, Any]:
        s = dict(self.seg)
        for k, var in self.edits.items():
            t = var.get().strip()
            if k in ("start", "end"):
                try:
                    s[k] = max(0.0, float(t))
                except ValueError:
                    raise ValueError(f"'{t}' is not a number of seconds") from None
            elif t or k != "who":
                s[k] = t
            else:
                s.pop(k, None)
        if hasattr(self, "box"):
            s[self.key] = " ".join(self.box.get("1.0", "end").split())
        return s


def open_review(app: Any) -> None:
    if app._rx_running or not _ready(app):
        return
    rn = _runner()
    if rn is None:
        return
    folder = _folder(app)
    try:
        d = rn.load(folder)
    except Exception as exc:  # noqa: BLE001
        app._rx_status_var.set(f"The script could not be opened ({exc}). Click Generate again.")
        return
    clips = {c["id"]: c for c in d["req"]["clips"]}
    w = _window(app, "Review the video", "780x760")
    w.grid_rowconfigure(1, weight=1)
    top = ctk.CTkFrame(w, fg_color="transparent")
    top.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 6))
    top.grid_columnconfigure(1, weight=1)
    _label(top, "Title", 0)
    title = ctk.StringVar(value=d["spec"].get("title", ""))
    ctk.CTkEntry(top, textvariable=title, height=32).grid(row=0, column=1, sticky="ew")
    area = ctk.CTkScrollableFrame(w, fg_color="transparent")
    area.grid(row=1, column=0, sticky="nsew", padx=10)
    area.grid_columnconfigure(0, weight=1)
    msg = ctk.CTkLabel(w, text="", text_color=T.MUTED, font=ctk.CTkFont(size=11), wraplength=720, justify="left")
    msg.grid(row=2, column=0, sticky="w", padx=16, pady=(6, 0))
    rows: List[_Row] = []

    def place(problems=None) -> None:
        by: Dict[int, List[str]] = {}
        for p in problems or []:
            by.setdefault(p["at"], []).append(p["text"])
        for i, r in enumerate(rows):
            r.frame.grid(row=i, column=0, sticky="ew", pady=(0, 6))
            if problems is not None:
                r.show(i + 1, by.get(i, []))
            else:
                r.title.configure(text=f"{i + 1}.  {r.kind}")
        if problems is not None:
            other = "; ".join(by.get(None, []))
            msg.configure(text=(f"{len(problems)} thing(s) to check, marked in red. {other}" if problems else
                                "Nothing to check. Whisper can mishear a price: play a clip before you trust a number in it."))

    def move(r: _Row, step: int) -> None:
        i = rows.index(r)
        j = i + step
        if 0 <= j < len(rows):
            rows[i], rows[j] = rows[j], rows[i]
            place()

    def remove(r: _Row) -> None:
        rows.remove(r)
        r.frame.destroy()
        place()

    def save(close: bool = False) -> bool:
        try:
            spec = {**d["spec"], "title": title.get().strip() or d["spec"].get("title", ""), "segments": [r.value() for r in rows]}
            res = rn.save_spec(folder, spec)
        except Exception as exc:  # noqa: BLE001
            msg.configure(text=f"Not saved: {exc}")
            return False
        d["spec"] = spec
        place(res["problems"])
        app._rx_status_var.set(_planned_text(res))
        if close:
            w.destroy()
        return True

    for s in d["spec"]["segments"]:
        rows.append(_Row(area, s, clips, move, remove))
    place(d["problems"])
    foot = ctk.CTkFrame(w, fg_color="transparent")
    foot.grid(row=3, column=0, sticky="e", padx=16, pady=12)
    make_button(foot, "Save and check", save, width=140).pack(side="left", padx=(0, 10))
    make_button(foot, "Save and close", lambda: save(True), variant="primary", width=140).pack(side="left")
    app._rx_review_ui = {"rows": rows, "move": move, "remove": remove, "save": save, "msg": msg, "title": title}


# ------------------------------------------------------------------ render
def on_render(app: Any) -> None:
    from tkinter import messagebox

    if getattr(app, "_rx_running", False):
        return
    ws = app._workspace
    if ws is None or not _ready(app):
        messagebox.showerror("Cannot start", "Click Generate first: Render needs a script.")
        return
    rn = _runner()
    if rn is None:
        return
    folder = _folder(app)
    win = getattr(app, "_rx_win", None)
    ui = getattr(app, "_rx_review_ui", None)
    if win is not None and win.winfo_exists() and ui and win.title().startswith("Review"):
        if not ui["save"]():          # edits still open in the review window are part of the video
            return
    try:
        d = rn.load(folder)
    except Exception as exc:  # noqa: BLE001
        messagebox.showerror("Cannot start", f"The script could not be read ({exc}). Click Generate again.")
        return
    stop = [p for p in d["problems"] if p["kind"] in rn.ai.BLOCKING]
    if stop:
        messagebox.showerror("Not ready to render", "Fix these in Review first:\n\n" + "\n".join(_where(p) + p["text"] for p in stop[:8]))
        return
    nums = [p for p in d["problems"] if p["kind"] == "number"]
    if nums and not messagebox.askyesno("Check these numbers", "These numbers are in no clip and not in your facts:\n\n"
                                        + "\n".join(_where(p) + p["text"] for p in nums[:8]) + "\n\nRender with them anyway?"):
        return
    now = _params(app, rn)
    d["req"]["params"].update({k: now[k] for k in ("voice", "captions", "talking_host")})
    rn._write(folder / "request.json", d["req"])
    out_path = ws.next_final_path()
    app.output_var.set(str(out_path))
    app._rx_status_var.set("Rendering…")
    app._append_log(f"{TAG} Render -> {out_path.name}\n")
    run = app._track_generation_start("reaction")

    def end(error: str) -> None:
        from export_state import run_outcome

        done_ = run_outcome(error, out_path if Path(out_path).is_file() else None, stopped=app._rx_cancel.is_set())
        app._track_generation_end(run, done_, output_path=out_path if done_ == "completed" else None, validated=done_ == "completed",
                                  message=error or ("" if done_ != "failed" else "Render finished, but no video was written."))

    def job():
        return rn.render(folder, out_path, log=_log(app), progress=_progress(app), cancel=app._rx_cancel.is_set)

    def done(r) -> None:
        extra = [Path(r[k]).name for k in ("thumbnail", "youtube") if r.get(k)]
        msg = f"Done: {out_path.name} ({r['seconds'] / 60:.1f} min)." + (f" Beside it: {', '.join(extra)}." if extra else "")
        app._rx_status_var.set(msg)
        app._append_log(f"{TAG} {msg}\n")

    _start(app, "reaction-render", job, done, end)
