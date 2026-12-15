"""Hybrid Map panel: the Hometown Countdown look (hometown/). The UI side only; app.py and ui/style_pages.py call these hooks:

  is_active(app) / set_active(app, on)   the style card (Hybrid Map with the countdown cards); remembered in the settings
  take_rows(app, text)                    a beat CSV is being read: keep its countdown rows, give the importer the CSV without them
  on_import(app, plan)                    the CSV became the plan (after the host beats): put the map pins and cards in
  prepare(app)                            at Generate: True = the cards are being drawn first (Generate continues when they are)
  copy_prompt(app)                        "Copy the CSV prompt" while the style is on (with the host's rules when there is a host)

A beat CSV with countdown rows gets the cards whichever Hybrid card is picked: the rows say it is a countdown. Per the app's
rule nothing is fetched or drawn on a pick or a load: the photos and the card MP4s are made at Generate."""
from __future__ import annotations

import threading
from pathlib import Path
from tkinter import messagebox

SETTING = "hometown_countdown_style"


def is_active(app) -> bool:
    return bool(getattr(app, "_settings", {}).get(SETTING, False))


def keep_picture_background(app, on: bool) -> None:
    """Hometown Countdown (owner, 2026-12-15): the host picture is uploaded per video and used as it is, background included:
    no "Host setting" (that makes Flow redraw him in another room). The field is hidden and any saved setting cleared."""
    for w in getattr(app, "_hyhost_setting_widgets", ()) or ():
        try:
            (w.grid_remove() if on else w.grid())
        except Exception:  # noqa: BLE001
            pass
    if not on:
        return
    if getattr(app, "_hyhost_setting_var", None) is not None:
        app._hyhost_setting_var.set("")
    ws = getattr(app, "_workspace", None)
    if ws is not None:
        try:
            import hybrid_host as host
            if (host.load_setup(ws.state_dir).get("setting") or "").strip():
                host.save_setup(ws.state_dir, setting="")
        except Exception:  # noqa: BLE001
            pass


def set_active(app, on: bool) -> None:
    keep_picture_background(app, on)
    settings = getattr(app, "_settings", None)
    if settings is None or bool(settings.get(SETTING, False)) == bool(on):
        return
    settings[SETTING] = bool(on)
    if on and getattr(app, "_hybrid_view_3d_var", None) is not None:   # the countdown's pins dive into the town in 3D (the switch stays the owner's)
        app._hybrid_view_3d_var.set(True)
        settings["hybrid_view_3d"] = True
    try:
        app._persist_global_settings()
    except Exception:
        pass


def _dir(app) -> Path:
    return Path(app._workspace.hybrid_dir) / "hometown"


def take_rows(app, text: str) -> str:
    from hometown import rows
    app._hometown_rows = rows.read(text)
    keep_picture_background(app, True)
    if app._hometown_rows:
        app._append_log(f"[HOMETOWN] countdown CSV: {len(app._hometown_rows.items)} item(s)"
                        + (f", state {app._hometown_rows.state}" if app._hometown_rows.state else "") + "\n")
    return rows.strip_rows(text)


def on_import(app, plan) -> None:
    cd = getattr(app, "_hometown_rows", None)
    if plan is None or not cd or getattr(app, "_workspace", None) is None:
        return
    from hometown.apply import apply
    try:
        notes = apply(plan, cd, _dir(app))
    except Exception as exc:  # noqa: BLE001 - the plan stays a plain Hybrid plan rather than failing the import
        app._append_log(f"[HOMETOWN] The countdown cards could not be added ({type(exc).__name__}: {exc}); the plan stays without them.\n")
        return
    for n in notes:
        app._append_log(f"[HOMETOWN] {n}\n")


def prepare(app) -> bool:
    """At Generate. False = nothing to draw (no countdown, or every card is drawn): Generate goes on as usual."""
    plan = getattr(app, "_hybrid_plan", None)
    if plan is None or getattr(app, "_workspace", None) is None:
        return False
    from hometown import apply as A, footage, render
    if not A.has_countdown(plan):
        return False
    out = _dir(app)
    keys = {"pexels_key": _key(app, "pexels_key_var", "pexels_api_key"), "pixabay_key": _key(app, "pixabay_key_var", "pixabay_api_key")}
    picker = footage.Picker(out / "footage", **keys, log=lambda m: app.after(0, lambda: app._append_log(m.rstrip() + "\n")))
    rows = [r for r in (getattr(app, "_scene_rows", None) or []) if getattr(app, "_scene_rows_owner", None) == "hybrid"]
    images = app._workspace.hybrid_images_dir
    from asset_manager import AssetManifest
    man = AssetManifest(images) if Path(images).is_dir() else None
    for r in rows:   # a row that is a Flow picture now: an older stock file for it is not "done" (Generate would skip Flow)
        rec = (man.get(r.scene_number) or {}) if man is not None else {}
        if str(getattr(r, "asset_type", "")).lower() in ("flow_image", "flow_video") and rec.get("status") == "complete" \
                and str(rec.get("source")) in footage.KINDS and rec.get("source") != "manual" and not rec.get("user_override"):
            man.set(r.scene_number, {})

    def settled(r):   # a file that is the user's or this picker's current pick; anything else goes through the picker (or to Flow)
        rec = (man.get(r.scene_number) or {}) if man is not None else {}
        if rec.get("status") != "complete" or not rec.get("local_path") or not Path(rec["local_path"]).is_file():
            return False
        return rec.get("provider") != "hometown accurate pick" or rec.get("picker") == footage.VERSION

    todo = [r for r in rows if str(getattr(r, "asset_type", "")).lower() in footage.KINDS and not settled(r)]
    if not render.missing(out, plan) and not todo:
        return False
    app._hybrid_busy = True
    work = app._hybrid_progress_start("Countdown footage and cards", "Accurate footage for every clip, real photos from Wikimedia Commons, then every countdown card.")
    log = lambda m: app.after(0, lambda: app._append_log(m.rstrip() + "\n"))  # noqa: E731
    cancel = lambda: work != app._hybrid_work_id  # noqa: E731

    flow_notes: list = []

    def worker():
        try:
            for n in footage.fill_rows(rows, picker, images, log=log):    # into the Visuals tab rows, never around them
                log(f"[HOMETOWN] {n}")
            from hometown.rows import Countdown  # noqa: F401
            state = getattr(getattr(app, "_hometown_rows", None), "state", "") or ""
            flow_notes[:] = footage.to_flow(plan, picker, state)   # zero tolerance: no match -> a Flow picture, never the loose search
            flow_notes.extend(footage.make_flow_pictures(plan, log=log, cancel=cancel))
            for n in flow_notes:
                log(f"[HOMETOWN] {n}")
            render.render_all(out, plan, log=log, cancel=cancel)
            app.after(0, lambda: finish(None))
        except BaseException as exc:  # noqa: BLE001 - the panel must never stay busy
            app.after(0, lambda e=exc: finish(e))

    def finish(exc):
        if work != app._hybrid_work_id:
            return
        app._hybrid_busy = False
        app._hybrid_progress_done(work)
        if exc is not None:
            messagebox.showerror("Hometown Countdown", f"The countdown cards could not be drawn:\n\n{exc}")
            return
        left = render.missing(out, plan)
        if left:
            messagebox.showerror("Hometown Countdown", f"{len(left)} countdown card(s) are still missing; the reason is in Activity.")
            return
        if flow_notes:
            app._hybrid_set_plan(plan, None)    # the Flow pictures become rows of the Visuals tab (Generate asks before using credits)
            app._populate_hybrid_visual_plan()  # the rows themselves (Generate starts Flow from them)
        app._append_log("[HOMETOWN] footage placed and every countdown card drawn; going on with Generate.\n")
        try:
            app._populate_hybrid_visual_plan()   # the cards (and the accurate picks) show in the Visuals tab now
        except Exception:
            pass
        app.after(300, app._run_hybrid_generation)

    threading.Thread(target=worker, daemon=True).start()
    return True


def _key(app, var: str, setting: str) -> str:
    import os
    try:
        v = getattr(app, var).get().strip()
    except Exception:
        v = ""
    return v or str(getattr(app, "_settings", {}).get(setting, "") or "") or os.environ.get(setting.upper(), "")


def copy_prompt(app, status_var=None, graphics=None) -> None:
    from hometown.prompt import build_prompt
    from . import hybrid_host_section as _hyhost
    try:
        script = app._main_script_text()
        if graphics is None:
            graphics = bool(getattr(app, "_settings", {}).get("doc_style", False))
        text = build_prompt(script, host=_hyhost.on(app), graphics=graphics)
    except OSError as exc:
        messagebox.showerror("Copy the CSV prompt", f"The prompt file could not be read: {exc}")
        return
    app.clipboard_clear()
    app.clipboard_append(text)
    (status_var or app._hybrid_status_var).set("Hometown Countdown prompt copied" + (" with your script" if script else "")
                                              + ". Paste it into any AI, save the reply as a .csv, then Load beat CSV.")
