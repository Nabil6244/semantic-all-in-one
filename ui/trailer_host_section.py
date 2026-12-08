"""Product Trailer page: the optional on-camera host for Review films (product_trailer/host.py on Hybrid's host engine).

  install(app, parent, row)   the "Host (optional)" row: picture, Remove, Flow voice, setting
  refresh(app)                show the current project's host
  on(app)                     a host picture is set for this project
  plan(app, o)                at Generate, on the main thread: None = no host; False = stop (the user said no / no script);
                              else the host job's inputs (Flow credits asked for here, before anything starts)
  make(plan, log, cancel)     in the Generate worker: his clips + the whole review in his voice -> the voiceover info

The host's picture/voice/setting are the project's (the same host.json Hybrid uses). Nothing starts on a pick: Flow runs on
Generate. The host never appears as a still: a line without a clip is narrated."""

from __future__ import annotations

from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

TAG = "[PRODUCT TRAILER]"


def _state(app):
    ws = getattr(app, "_workspace", None)
    return getattr(ws, "state_dir", None) if ws is not None else None


def setup(app) -> dict:
    import hybrid_host as hh
    return hh.load_setup(_state(app))


def on(app) -> bool:
    import hybrid_host as hh
    return _state(app) is not None and hh.enabled(setup(app))


def install(app, parent, row: int) -> None:
    import hybrid_host as hh
    from .widgets import make_button
    from . import theme as T

    frame = ctk.CTkFrame(parent, fg_color="transparent")
    frame.grid(row=row, column=0, sticky="ew", pady=(10, 0))
    frame.grid_columnconfigure(2, weight=1)
    ctk.CTkLabel(frame, text="Host (optional)", font=ctk.CTkFont(size=12, weight="bold"), anchor="w").grid(row=0, column=0, sticky="w", padx=(0, 10))
    make_button(frame, "Choose host picture…", lambda: _choose(app), size="sm", width=150).grid(row=0, column=1, padx=(0, 8))
    app._pthost_label = ctk.CTkLabel(frame, text="", font=ctk.CTkFont(size=11), text_color=T.MUTED, anchor="w")
    app._pthost_label.grid(row=0, column=2, sticky="ew")
    app._pthost_remove = make_button(frame, "Remove", lambda: _remove(app), size="sm", width=80)
    app._pthost_remove.grid(row=0, column=3, padx=(8, 8))
    labels = [f"{name} ({who})" for name, who in hh.VOICES]
    app._pthost_voice_var = ctk.StringVar(value=labels[0])
    ctk.CTkOptionMenu(frame, values=labels, variable=app._pthost_voice_var, width=150, command=lambda _v: _voice(app)).grid(row=0, column=4)
    ctk.CTkLabel(frame, text="Host setting", font=ctk.CTkFont(size=11), text_color=T.MUTED, anchor="w").grid(row=1, column=0, sticky="w", pady=(6, 0))
    app._pthost_setting_var = ctk.StringVar(value="")
    ent = ctk.CTkEntry(frame, textvariable=app._pthost_setting_var, height=30,
                       placeholder_text="optional: e.g. at a desk in a tech studio, LED strips and phones on a shelf behind")
    ent.grid(row=1, column=1, columnspan=4, sticky="ew", pady=(6, 0))
    ent.bind("<FocusOut>", lambda _e: _setting(app))
    ent.bind("<Return>", lambda _e: _setting(app))
    ctk.CTkLabel(frame, text="Review films: with a picture, the host opens the review, starts each chapter and gives the verdict on camera "
                            f"(Flow talking clips, about {hh.CREDITS_PER_CLIP} credits each); the whole review is read in his voice from the "
                            "script above. Without one, nothing changes.",
                 font=ctk.CTkFont(size=11), text_color=T.MUTED, anchor="w", wraplength=600, justify="left").grid(row=2, column=0, columnspan=5, sticky="w", pady=(4, 0))
    # Tech Help: the owner's own face recording (one take, face + voice) as the presenter (owner, 2026-12-08)
    ctk.CTkLabel(frame, text="My recording", font=ctk.CTkFont(size=11), text_color=T.MUTED, anchor="w").grid(row=3, column=0, sticky="w", pady=(8, 0))
    make_button(frame, "Choose recording…", lambda: _choose_rec(app), size="sm", width=150).grid(row=3, column=1, padx=(0, 8), pady=(8, 0))
    app._pthost_rec_label = ctk.CTkLabel(frame, text="", font=ctk.CTkFont(size=11), text_color=T.MUTED, anchor="w")
    app._pthost_rec_label.grid(row=3, column=2, sticky="ew", pady=(8, 0))
    app._pthost_rec_remove = make_button(frame, "Remove", lambda: _remove_rec(app), size="sm", width=80)
    app._pthost_rec_remove.grid(row=3, column=3, padx=(8, 8), pady=(8, 0))
    ctk.CTkLabel(frame, text="Tech Help reviews: a video of you saying the whole script (face + voice, one take). Its sound becomes the "
                            "voice-over; you are on the right beside every settings walk and full frame for the hook, between walks and "
                            "for the sign-off. It replaces the AI host for that film.",
                 font=ctk.CTkFont(size=11), text_color=T.MUTED, anchor="w", wraplength=600, justify="left").grid(row=4, column=0, columnspan=5, sticky="w", pady=(4, 0))
    refresh(app)


def refresh(app) -> None:
    import hybrid_host as hh
    label = getattr(app, "_pthost_label", None)
    if label is None:
        return
    st = setup(app)
    pic = st.get("picture") if _state(app) is not None else ""
    label.configure(text=Path(pic).name if pic else "No host: the review uses your voice-over as usual")
    app._pthost_remove.configure(state="normal" if pic else "disabled")
    want = next((f"{n} ({w})" for n, w in hh.VOICES if n == st.get("voice")), None)
    if want and app._pthost_voice_var.get() != want:
        app._pthost_voice_var.set(want)
    if app._pthost_setting_var.get() != (st.get("setting") or ""):
        app._pthost_setting_var.set(st.get("setting") or "")
    rec = recording(app)
    if getattr(app, "_pthost_rec_label", None) is not None:
        app._pthost_rec_label.configure(text=Path(rec).name if rec else "None: the AI host or the 3D phone presents")
        app._pthost_rec_remove.configure(state="normal" if rec else "disabled")


REC_FILE = "trailer_recording.json"


def recording(app) -> str:
    """This project's own face recording (Tech Help presenter), or ''."""
    import json
    state = _state(app)
    if state is None:
        return ""
    try:
        path = json.loads((Path(state) / REC_FILE).read_text(encoding="utf-8")).get("file") or ""
    except (OSError, ValueError, AttributeError):
        return ""
    return path if Path(path).is_file() else ""


def _save_rec(app, path: str) -> None:
    import json
    p = Path(_state(app)) / REC_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"file": path}), encoding="utf-8")


def _choose_rec(app) -> None:
    if _state(app) is None:
        messagebox.showerror("My recording", "Create or choose a project first.")
        return
    path = filedialog.askopenfilename(title="Choose your recording (you saying the whole script, face and voice)",
                                      filetypes=[("Videos", "*.mp4 *.mov *.m4v *.mkv *.webm"), ("All files", "*.*")])
    if not path:
        return
    _save_rec(app, path)
    app._append_log(f"{TAG} Your recording set: {Path(path).name}. Generate a Tech Help review: its sound is the voice-over.\n")
    refresh(app)


def _remove_rec(app) -> None:
    if _state(app) is None:
        return
    _save_rec(app, "")
    app._append_log(f"{TAG} Your recording removed.\n")
    refresh(app)


def recording_voice(rec: str, audio_dir, log=print) -> str:
    """The recording's sound as a wav (made once per file), used as the film's voice-over."""
    import hashlib
    import subprocess
    src = Path(rec)
    key = hashlib.sha1(f"{src.resolve()}|{src.stat().st_size}|{src.stat().st_mtime_ns}".encode()).hexdigest()[:10]
    out = Path(audio_dir) / f"my_recording_{key}.wav"
    if not out.is_file():
        out.parent.mkdir(parents=True, exist_ok=True)
        log(f"Your recording: taking its sound as the voice-over ({src.name})")
        subprocess.run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", "48000", str(out)],
                       check=True, stdin=subprocess.DEVNULL, capture_output=True, timeout=900)
    return str(out)


def _choose(app) -> None:
    import hybrid_host as hh
    if _state(app) is None:
        messagebox.showerror("Host", "Create or choose a project first.")
        return
    path = filedialog.askopenfilename(title="Choose the host's picture (face and upper body)",
                                      filetypes=[("Pictures", "*.png *.jpg *.jpeg *.webp"), ("All files", "*.*")])
    if not path:
        return
    hh.save_setup(_state(app), picture=path)
    app._append_log(f"{TAG} Host picture set: {Path(path).name}. Generate a Review: Flow makes the host clips and the voice first.\n")
    refresh(app)


def _remove(app) -> None:
    import hybrid_host as hh
    if _state(app) is None:
        return
    hh.save_setup(_state(app), clear=True)
    app._append_log(f"{TAG} Host removed. Choose your own voice-over again and Generate for a review without the host.\n")
    refresh(app)


def _setting(app) -> None:
    import hybrid_host as hh
    if _state(app) is not None:
        hh.save_setup(_state(app), setting=app._pthost_setting_var.get())


def _voice(app) -> None:
    import hybrid_host as hh
    if _state(app) is not None:
        hh.save_setup(_state(app), voice=app._pthost_voice_var.get().split(" ")[0])


def _done_info(state, spoken, st, said):
    """The host voiceover already made for this exact script/picture/voice, else None."""
    import hybrid_host as hh
    info = hh.load_info(state)
    if info and info.get("key") == hh.run_key(spoken, st, said) and Path(str(info.get("voice", ""))).is_file():
        return info
    return None


def plan(app, o: dict):
    """At Generate (main thread). None = no host for this film; False = stop here; else a dict for make()."""
    if o.get("film_type") != "Review" or not on(app):
        return None
    if o.get("style") == "techhelp" and recording(app):
        return None                                    # your own recording presents this film (and is its voice)
    import hybrid_host as hh
    from product_trailer import host as ph, review
    spoken = ph.spoken_script(review.review_source(o.get("script"), o.get("csv") or None))
    if not spoken.strip():
        messagebox.showerror("Host", "The host reads the whole review from its script.\n\nPaste the narration (or choose a review CSV) first.")
        return False
    st = setup(app)
    extra = ()
    if o.get("style") == "techhelp":                   # Tech Help: he also opens every settings walk, beside the drawn screen
        from product_trailer import techhelp as th
        extra = th.step_lines(spoken)
    said = ph.host_lines(spoken, extra)
    state = _state(app)
    job = {"spoken": spoken, "setup": st, "said": said, "state": state, "info": _done_info(state, spoken, st, said),
           "out_wav": str(Path(app._workspace.audio_dir) / f"host_review_{hh.run_key(spoken, st, said)}.wav")}
    if job["info"]:
        return job
    todo = hh.missing(spoken, st, said)
    if todo and not messagebox.askyesno(
            "Make the host with Flow?",
            f"Flow will make {len(todo)} talking clip(s) of the host (about {len(todo) * hh.CREDITS_PER_CLIP} credits) for the review's "
            f"opening, chapter starts and verdict ({len(said)} line(s)). The rest of the review is then read in the same voice, "
            "in place of the voice-over box.\n\nContinue?"):
        return False
    return job


def make(job: dict, log, cancel) -> dict:
    """In the Generate worker: the host voiceover info (made now, or the one already made)."""
    import hybrid_host as hh
    if job.get("info"):
        log("Host: his clips and voice for this script are already made")
        return job["info"]
    info = hh.make_voice(job["spoken"], job["setup"], job["out_wav"], log=log, cancel=cancel, starts=job["said"])
    hh.save_info(job["state"], info)
    return info
