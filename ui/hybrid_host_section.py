"""Hybrid Map panel: the optional host (hybrid_host.py). The UI side only; app.py calls these hooks:

  install(app, parent, row)      the "Host (optional)" row: picture, Remove, Flow voice
  refresh(app)                   show the current project's host (called with the panel's step refresh)
  on(app)                        a host picture is set for this project
  hold_csv(app, path)            True = the CSV waits: Generate makes the host's voiceover first, then reads it
  prepare(app)                   at Generate: True = the host step started (it continues Generate when it is done)
  on_import(app, plan)           a CSV was read against the host voiceover: put the host beats in

Per the app's rule nothing starts on a pick: choosing a picture only remembers it; Flow runs on Generate."""

from __future__ import annotations

import threading
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk


def _state(app):
    ws = getattr(app, "_workspace", None)
    return getattr(ws, "state_dir", None) if ws is not None else None


def setup(app) -> dict:
    import hybrid_host as host
    return host.load_setup(_state(app))


def on(app) -> bool:
    import hybrid_host as host
    return _state(app) is not None and host.enabled(setup(app))


def install(app, parent, row: int) -> None:
    import hybrid_host as host
    from ui.widgets import make_button

    frame = ctk.CTkFrame(parent, fg_color="transparent")
    frame.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(8, 0))
    frame.grid_columnconfigure(2, weight=1)
    ctk.CTkLabel(frame, text="Host (optional)", font=ctk.CTkFont(size=11, weight="bold"), anchor="w").grid(row=0, column=0, sticky="w", padx=(0, 10))
    make_button(frame, "Choose host picture…", lambda: _choose(app), size="sm", width=150).grid(row=0, column=1, padx=(0, 8))
    app._hyhost_label = ctk.CTkLabel(frame, text="", font=ctk.CTkFont(size=11), anchor="w")
    app._hyhost_label.grid(row=0, column=2, sticky="ew")
    app._hyhost_remove = make_button(frame, "Remove", lambda: _remove(app), size="sm", width=80)
    app._hyhost_remove.grid(row=0, column=3, padx=(8, 8))
    make_button(frame, "Copy host CSV prompt", lambda: copy_prompt(app), size="sm", width=160).grid(row=0, column=5, padx=(8, 0))
    labels = [f"{name} ({who})" for name, who in host.VOICES]
    app._hyhost_voice_var = ctk.StringVar(value=labels[0])
    ctk.CTkOptionMenu(frame, values=labels, variable=app._hyhost_voice_var, width=150, command=lambda _v: _voice(app)).grid(row=0, column=4)
    ctk.CTkLabel(frame, text="Host voice", font=ctk.CTkFont(size=11), anchor="w").grid(row=1, column=0, sticky="w", pady=(6, 0))
    app._hyhost_myvoice_var = ctk.StringVar(value="Flow voice")
    app._hyhost_myvoice_menu = ctk.CTkOptionMenu(frame, values=_my_voice_choices(), variable=app._hyhost_myvoice_var, width=260,
                                                 command=lambda _v: _my_voice(app))
    app._hyhost_myvoice_menu.grid(row=1, column=1, columnspan=2, sticky="w", pady=(6, 0))
    app._hyhost_myvoice_menu.bind("<Enter>", lambda _e: app._hyhost_myvoice_menu.configure(values=_my_voice_choices()))
    lab = ctk.CTkLabel(frame, text="Host setting", font=ctk.CTkFont(size=11), anchor="w")
    lab.grid(row=2, column=0, sticky="w", pady=(6, 0))
    app._hyhost_setting_var = ctk.StringVar(value="")
    ent = ctk.CTkEntry(frame, textvariable=app._hyhost_setting_var, height=30,
                       placeholder_text="optional: e.g. sitting in a desk chair in a study, a world map on the wall behind")
    ent.grid(row=2, column=1, columnspan=5, sticky="ew", pady=(6, 0))
    ent.bind("<FocusOut>", lambda _e: _setting(app))
    ent.bind("<Return>", lambda _e: _setting(app))
    app._hyhost_setting_widgets = (lab, ent)   # Hometown Countdown hides them: his own picture's background, never changed
    ctk.CTkLabel(frame, text="With a picture, the host speaks the opening and each chapter start (Flow talking clips, about "
                            f"{host.CREDITS_PER_CLIP} credits each) and the whole video is voiced in the host's voice from the "
                            "Voiceover tab's script. Without one, nothing changes.",
                 font=ctk.CTkFont(size=11), anchor="w", wraplength=520, justify="left").grid(row=3, column=0, columnspan=6, sticky="w", pady=(4, 0))
    refresh(app)


def refresh(app) -> None:
    label = getattr(app, "_hyhost_label", None)
    if label is None:
        return
    st = setup(app)
    pic = st.get("picture") if _state(app) is not None else ""
    label.configure(text=Path(pic).name if pic else "No host: the video uses your voiceover as usual")
    app._hyhost_remove.configure(state="normal" if pic else "disabled")
    import hybrid_host as host
    want = next((f"{n} ({w})" for n, w in host.VOICES if n == st.get("voice")), None)
    if hasattr(app, "_hyhost_setting_var") and app._hyhost_setting_var.get() != (st.get("setting") or ""):
        app._hyhost_setting_var.set(st.get("setting") or "")
    if want and app._hyhost_voice_var.get() != want:
        app._hyhost_voice_var.set(want)
    mine = st.get("my_voice") or "Flow voice"
    if hasattr(app, "_hyhost_myvoice_var") and app._hyhost_myvoice_var.get() != mine:
        app._hyhost_myvoice_var.set(mine)


def _choose(app) -> None:
    import hybrid_host as host
    if not app._require_workspace("add a host"):
        return
    path = filedialog.askopenfilename(title="Choose the host's picture (face and upper body)",
                                      filetypes=[("Pictures", "*.png *.jpg *.jpeg *.webp"), ("All files", "*.*")])
    if not path:
        return
    host.save_setup(_state(app), picture=path)
    app._append_log(f"[HYBRID] Host picture set: {Path(path).name}. Click Generate: Flow makes the host clips and the voiceover first.\n")
    refresh(app)
    app._sync_primary_cta()


def _remove(app) -> None:
    import hybrid_host as host
    if _state(app) is None:
        return
    host.save_setup(_state(app), clear=True)
    plan = getattr(app, "_hybrid_plan", None)
    if plan is not None and any(b.id.endswith(host.HOST_ID_SUFFIX) for b in plan.beats):
        app._append_log("[HYBRID] Host removed. Load your voiceover and beat CSV again for a video without the host.\n")
    refresh(app)
    app._sync_primary_cta()


def _setting(app) -> None:
    """Where the host sits in his clips (text); the face and clothes still come from the picture. Only remembered."""
    import hybrid_host as host
    if _state(app) is None:
        return
    try:
        from ui import hometown_section as _ht
        if _ht.is_active(app):   # Hometown Countdown: the uploaded picture is used as it is, background included (owner, 2026-12-15)
            app._hyhost_setting_var.set("")
    except Exception:  # noqa: BLE001
        pass
    host.save_setup(_state(app), setting=app._hyhost_setting_var.get())


def _my_voice_choices() -> list:
    """Flow's own voice, or a cloned voice saved in the Voiceover tab: the host's clips are changed into it (lips still
    match) and the rest of the script is read in it."""
    try:
        from prepper_host import flowvoice as fv
        return [fv.FLOW_VOICE, fv.VOICEOVER_FILE] + fv.my_voices()
    except Exception:  # noqa: BLE001
        return ["Flow voice"]


def _my_voice(app) -> None:
    import hybrid_host as host
    if _state(app) is None:
        return
    host.save_setup(_state(app), my_voice=app._hyhost_myvoice_var.get())


def _voice(app) -> None:
    import hybrid_host as host
    if _state(app) is None:
        return
    host.save_setup(_state(app), voice=app._hyhost_voice_var.get().split(" ")[0])


def _script(app, csv_path) -> str:
    import hybrid_host as host
    text = (app._vo_script_text() or "").strip()
    if text:
        return text
    if csv_path:
        try:
            return host.script_from_beat_csv(Path(csv_path).read_text(encoding="utf-8-sig"))
        except OSError:
            return ""
    return ""


def _starts(csv_path) -> list:
    """The beat CSV's `host` rows (the exact lines the host says); without any, its PART titles (where the host comes back
    when the script has no chapter headings)."""
    from hybrid_host import chapter_starts_from_csv, host_lines_from_csv
    try:
        text = Path(csv_path).read_text(encoding="utf-8-sig") if csv_path else ""
    except OSError:
        return []
    return host_lines_from_csv(text) or chapter_starts_from_csv(text)


def copy_prompt(app) -> None:
    """The host's CSV prompt: the host rules (hybrid_host_prompt.txt) on top of the Hybrid beat prompt, with the script in it."""
    from app_csv_prompts import build_prompt
    from . import hometown_section as _ht
    if _ht.is_active(app):   # Hometown Countdown: its rules, then the host's, then the Hybrid beat prompt
        _ht.copy_prompt(app)
        return
    rules = Path(__file__).resolve().parents[1] / "hybrid_host_prompt.txt"
    try:
        script = app._main_script_text()
        graphics = bool(getattr(app, "_settings", {}).get("doc_style", False))
        text = rules.read_text(encoding="utf-8").strip() + "\n\n" + build_prompt("hybrid", script, graphics=graphics)
    except OSError as exc:
        messagebox.showerror("Copy host CSV prompt", f"The prompt file could not be read: {exc}")
        return
    app.clipboard_clear()
    app.clipboard_append(text)
    app._hybrid_status_var.set("Host CSV prompt copied" + (" with your script" if script else "")
                               + ". Paste it into any AI, save the reply as a .csv, then Load beat CSV. Generate makes the host.")


def _csv(app) -> str:
    for p in (getattr(app, "_hybrid_pending_csv", None), app._hybrid_file_var.get().strip()):
        if p and str(p).lower().endswith(".csv") and Path(p).is_file():
            return str(p)
    return ""


def _ask_picture(app, path) -> bool:
    """The CSV has host rows but this project has no host picture (new project, other computer): the host rows would be
    dropped without a word. Ask for the picture now. True = a picture is set now."""
    import hybrid_host as host
    try:
        with open(path, encoding="utf-8-sig") as fh:          # a quick look of its own; the import reads the file as before
            lines = host.host_lines_from_csv(fh.read())
    except OSError:
        return False
    if not lines or _state(app) is None:
        return False
    if not messagebox.askyesno(
            "Host picture needed",
            f"{Path(path).name} has {len(lines)} host line(s), but this project has no host picture, so the video "
            "would be made without the host.\n\nChoose the host picture now?\n\n(No = make the video without the host.)"):
        app._append_log(f"[HYBRID] {Path(path).name}: {len(lines)} host line(s) skipped, no host picture in this project.\n")
        return False
    _choose(app)
    return on(app)


def hold_csv(app, path) -> bool:
    """With a host the CSV is read against the host's voiceover, which Generate makes: until then it only waits."""
    import hybrid_host as host
    if not on(app) and not _ask_picture(app, path):
        return False
    if host.ready(_state(app), _script(app, path), setup(app), app._current_voiceover_path(), starts=_starts(path)):
        return False
    app._hybrid_pending_csv = str(path)
    app._hybrid_file_var.set(str(path))
    app._hybrid_status_var.set(f"{Path(path).name} is waiting: click Generate. The host's clips and voiceover are made first, then this CSV is read against them.")
    app._sync_primary_cta()
    return True


def on_import(app, plan) -> None:
    import hybrid_host as host
    if not on(app) or plan is None:
        return
    info = host.load_info(_state(app))
    if not info or not host.ready(_state(app), _script(app, _csv(app)), setup(app), app._current_voiceover_path(), starts=_starts(_csv(app))):
        return
    try:
        notes = host.apply(plan, info, Path(app._workspace.hybrid_dir) / "host")
    except Exception as exc:  # noqa: BLE001 - the plan stays without the host rather than failing the import
        app._append_log(f"[HYBRID] Host beats could not be added ({exc}); the plan stays without them.\n")
        return
    for n in notes:
        app._append_log(f"[HYBRID] {n}\n")


def _step_text(line: str) -> str:
    """What the host card says for a log line of the host step ("" = no change)."""
    m = str(line or "").strip()
    low = m.lower()
    if "set picture" in low or "picture(s) with the host" in low:
        return "Step 1 of 3: Flow is making the host's set picture."
    if "making" in low and "clip" in low:
        return "Step 2 of 3: Flow is making the host's talking clips."
    if "speaking" in low or "voice clone" in low or "chatterbox" in low:
        import re
        n = re.search(r"speaking (\d+) line", low)
        return f"Step 3 of 3: the clips are made; now voicing {'the other ' + n.group(1) + ' lines' if n else 'the rest of the script'} in his voice."
    if "joined" in low or "voiceover" in low and "ready" in low:
        return "Host done: joining his voiceover."
    return ""


def prepare(app) -> bool:
    """At Generate. False = nothing to do here (no host, or his voiceover is ready): Generate goes on as usual."""
    import hybrid_host as host
    if not on(app):
        return False
    st, csv_path = setup(app), _csv(app)
    script = _script(app, csv_path)
    if not script:
        messagebox.showerror("Host", "The host voices the whole video from the script.\n\nPaste the narration in the Voiceover tab's script box first.")
        return True
    starts = _starts(csv_path)
    if st.get("my_voice") == "My voiceover file":      # remember the owner's own voiceover (not a host-made one)
        cur = app._current_voiceover_path()
        if cur and Path(str(cur)).is_file() and not Path(str(cur)).name.startswith("host_voiceover_"):
            if str(cur) != st.get("voiceover_file"):
                st = host.save_setup(_state(app), voiceover_file=str(cur))
        if not (st.get("voiceover_file") and Path(st["voiceover_file"]).is_file()):
            messagebox.showerror("Host", "Host voice is 'My voiceover file': load your voiceover in the Voiceover tab first.")
            return True
    if host.ready(_state(app), script, st, app._current_voiceover_path(), starts=starts):
        plan = app._hybrid_plan
        if plan is not None and not any(b.id.endswith(host.HOST_ID_SUFFIX) for b in plan.beats):
            on_import(app, plan)          # a plan made or loaded after the voiceover: the host goes in now
            app._hybrid_set_plan(plan, None)
        return False
    if not csv_path:
        messagebox.showerror("Host", "Load your beat CSV first: with a host it is read against the host's voiceover, which Generate makes now.")
        return True
    todo = host.missing(script, st, starts)
    if todo and not messagebox.askyesno(
            "Make the host with Flow?",
            f"Flow will make {len(todo)} talking clip(s) of the host (about {len(todo) * host.CREDITS_PER_CLIP} credits) for "
            + ("the CSV's host lines." if isinstance(starts, host.Said) and starts else "the opening and the chapter starts.") + " The rest of the script is then read in the same voice.\n\nContinue?"):
        return True
    ws = app._workspace
    out_wav = Path(ws.audio_dir) / f"host_voiceover_{host.run_key(script, st, starts)}.wav"
    app._hybrid_busy = True
    work = app._hybrid_progress_start("Making the host", "Flow is making the host's talking clips, then the whole script is voiced in his voice.")
    cancel = lambda: work != app._hybrid_work_id  # noqa: E731

    def log(m):   # the log line, and the card says which step it is on (owner, 2026-12-15: it said "making clips" after they were made)
        app.after(0, lambda: app._append_log(m.rstrip() + "\n"))
        step = _step_text(m)
        if step:
            app.after(0, lambda: app._hybrid_progress_update(step, work))

    def worker():
        try:
            info = host.make_voice(script, st, out_wav, log=log, cancel=cancel, starts=starts)
            host.save_info(_state(app), info)
            app.after(0, lambda: finish(info, None))
        except BaseException as exc:  # noqa: BLE001 - the panel must never stay busy
            app.after(0, lambda e=exc: finish(None, e))

    def finish(info, exc):
        if work != app._hybrid_work_id:
            return
        app._hybrid_busy = False
        app._hybrid_progress_done(work)
        if exc is not None:
            messagebox.showerror("Host", f"The host's voiceover could not be made:\n\n{exc}")
            return
        if not info.get("groups") and not messagebox.askyesno(
                "Host missing",
                "Flow made no talking clips of the host (the reason is in the activity log: usually Flow is not signed in "
                "or out of credits on this computer).\n\nMake the video WITHOUT the host?\n\n"
                "(No = stop here; fix Flow and click Generate again. Clips already made are kept.)"):
            app._append_log("[HYBRID] Host: stopped, no host clips. Fix Flow and click Generate again.\n")
            return
        app._append_log(f"[HYBRID] Host voiceover set: {Path(info['voice']).name}. Reading the CSV against it.\n")
        app._hybrid_host_continue = True
        app._hybrid_pending_csv = csv_path        # _set_active_voiceover reads a waiting CSV as soon as the voiceover is set
        app._set_active_voiceover(Path(info["voice"]), source="imported")

    threading.Thread(target=worker, daemon=True).start()
    return True


def after_accept(app) -> None:
    """The CSV read after the host step: go straight on with Generate (one click for the user)."""
    if getattr(app, "_hybrid_host_continue", False):
        app._hybrid_host_continue = False
        app.after(300, app._run_hybrid_generation)
