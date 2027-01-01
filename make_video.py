#!/usr/bin/env python3
"""Make a video with no clicks (for Claude Code, Claude Cowork, a script, or a person in a terminal).

    python3 make_video.py styles                                   the styles that run without clicks
    python3 make_video.py prompt --style explainer                 the CSV prompt to write the style's scene CSV with
    python3 make_video.py run --style explainer --voice vo.mp3 --script script.txt [--csv scenes.csv] [--title T] [--out film.mp4]
    python3 make_video.py status <job.json>                        where a running job is
    python3 make_video.py batch videos.csv                         several videos one after another (overnight): one failure never
                                                                   stops the rest; the computer is kept awake; a report is written
                                                                   after every video (columns: style,voice,script,csv,music,title,out;
                                                                   optional channel,description,tags,thumbnail,publish_at: the made video
                                                                   is queued for upload_videos.py)

`run` writes a job file, starts the app with SYT_AUTORUN=<job> and waits: the app opens, makes a new project, and presses its own buttons
(Direct with Explainer / Load CSV, Generate for the scenes, Generate again to render). Progress is printed and kept in <job>.status.json
and <job>.log; the app closes when the video is ready. Exit code 0 = video made, 1 = failed, 2 = bad arguments.

`batch` writes each created project path back into the batch file's `project` column as soon as the app opens/creates that
project, so a later re-run of the same CSV reuses those folders (assets already fetched) instead of creating new ones.

The app it starts: this folder's app.py (a development copy), else the installed "Semantic YT Studio" (or --app PATH). It must be signed
in once (the window asks; the job waits up to 30 minutes for the sign-in). Flow accounts and keys are the app's own settings.
Only this file is needed next to an installed app: it uses nothing outside the Python standard library."""

from __future__ import annotations

import argparse
import glob
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP_NAME = "Semantic YT Studio"
STYLES = {   # kept in step with autorun/job.py (test_autorun.py checks it): name -> (csv, voice, prompt file, card name in the app)
    "normal": ("required", "required", "composition_styles/normal_csv_prompt.txt", "Normal video"),
    "pk": ("required", "required", "composition_styles/normal_csv_prompt.txt", "PK"),
    "story-motion": ("required", "required", "composition_styles/normal_csv_prompt.txt", "Story Motion"),
    "modern-tech-news": ("required", "required", "composition_styles/normal_csv_prompt.txt", "Modern Tech News"),
    "overscaled": ("required", "required", "composition_styles/overscaled_csv_prompt.txt", "Overscaled"),
    "exp-solar": ("required", "required", "composition_styles/exp_solar_csv_prompt.txt", "Exp Solar"),
    "pakmap": ("required", "required", "composition_styles/pakmap_csv_prompt.txt", "pakMap"),
    "hybrid": ("required", "required", "composition_styles/hybrid_csv_prompt.txt", "Hybrid Map"),
    "explainer": ("optional", "required", "composition_styles/explainer_scene_csv_prompt.txt", "Explainer"),
    "hometown-countdown": ("required", "required", "hometown/csv_prompt.txt", "Hometown Countdown"),
    "voxel-map": ("required", "required", "voxelmap-engine/tools/story_prompt.md", "Voxel Map"),
    "city-timelapse": ("required", "optional", "citygrow-engine/tools/story_prompt.md", "City Timelapse"),
    "starmap": ("required", "required", "composition_styles/starmap_beats_prompt.txt", "StarMap"),
    "starmap-cinema": ("required", "required", "composition_styles/starmap_beats_prompt.txt", "StarMap Cinema"),
    "what-if": ("required", "required", "composition_styles/whatif_csv_prompt.txt", "What If"),
    "rep-theory": ("optional", "required", "reptheory/scenes_csv_prompt.txt", "Rep Theory"),
    "cat-theory": ("optional", "required", "reptheory/cat_scenes_csv_prompt.txt", "Cat Theory"),
    "carl-jung-theory": ("optional", "required", "reptheory/jung_scenes_csv_prompt.txt", "Carl Jung Theory"),
    "elder-health-theory": ("optional", "required", "reptheory/elder_scenes_csv_prompt.txt", "Elder Health Theory"),
    "survival": ("optional", "required", "reptheory/survival_scenes_csv_prompt.txt", "Survival"),
    "slate": ("required", "required", "reptheory/slate_scenes_csv_prompt.txt", "Slate"),
    "gym-diorama": ("required", "required", "reptheory/diorama_scenes_csv_prompt.txt", "Gym Diorama"),
    "product-trailer": ("required", "optional", "docs/product_trailer/CSV_prompt.txt", "Product Trailer"),
    "war": ("optional", "required", "cinematic_explainer/war/data/war_csv_prompt.txt", "War Documentary"),
    "enoch-template": ("required", "required", "composition_styles/enoch_template_csv_prompt.txt", "Enoch Template"),
    "roblox-cinema": ("optional", "required", "roblox-cinema-engine/docs/story_prompt.md", "Roblox Cinema"),
    "health-cinema": ("optional", "required", "composition_styles/health_cinema_csv_prompt.txt", "Health Cinema"),
    "weather": ("required", "required", "weather/prompts/forecast_csv_prompt.txt", "Weather"),
    "rules-horror": ("required", "required", "rules_horror/prompt.txt", "Rules Horror"),
    "kids-learn": ("required", "optional", "cartoon3d-engine/samples/chant_lesson.csv", "Kids Learn"),
    "aviation": ("optional", "required", "aviation/data/aviation_csv_prompt.txt", "Aviation"),
    "stickman": ("optional", "optional", "stickman/csv_prompt.txt", "Stickman"),
    "prepper-host": ("optional", "optional", "prepper_host/csv_prompt.txt", "Prepper Host"),
    "food-files": ("optional", "optional", "foodfiles/csv_prompt.txt", "Food Files"),
    "skin-care": ("optional", "optional", "foodfiles/csv_prompt.txt", "Skin Care"),
    "senior-trivia": ("required", "optional", "senior_trivia/csv_prompt.txt", "Senior Trivia"),
}
VOICE_EXT = (".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg")


def find_app(explicit: str = "") -> list:
    """The command that starts the app: [python, app.py] for a development folder, else the installed executable."""
    explicit = explicit or os.environ.get("SYT_APP", "")       # an app installed somewhere else, e.g. G:\\...\\Semantic YT Studio.exe
    if explicit:
        p = Path(explicit).expanduser()
        if p.suffix == ".app" and p.is_dir():
            exe = sorted((p / "Contents" / "MacOS").glob("*"))
            return [str(exe[0])] if exe else []
        if p.name == "app.py":
            return [sys.executable, str(p)]
        return [str(p)] if p.exists() else []
    if (HERE / "app.py").is_file() and (HERE / "autorun").is_dir():
        return [sys.executable, str(HERE / "app.py")]
    cands = []
    if sys.platform == "darwin":
        for root in ("/Applications", str(Path.home() / "Applications")):
            cands += glob.glob(f"{root}/{APP_NAME}.app/Contents/MacOS/*")
    elif os.name == "nt":
        for root in (os.environ.get("LOCALAPPDATA", ""), os.environ.get("PROGRAMFILES", ""), os.environ.get("PROGRAMFILES(X86)", "")):
            if root:
                cands += glob.glob(os.path.join(root, "**", f"{APP_NAME}.exe"), recursive=True)
    return [cands[0]] if cands else []


def find_prompt(style: str, app_cmd: list) -> Path | None:
    rel = STYLES[style][2]
    places = [HERE / rel]
    if app_cmd:   # an installed app: its bundled data folder
        exe = Path(app_cmd[-1])
        for up in (exe.parent, exe.parent.parent, exe.parent.parent.parent):
            places += [up / rel, up / "Resources" / rel, up / "_internal" / rel]
    return next((p for p in places if p.is_file()), None)


def norm_style(s: str) -> str:
    return (s or "").strip().lower().replace("_", "-").replace(" ", "-")


def check_args(a) -> str:
    a.style = norm_style(a.style)
    if a.style not in STYLES:
        return f"unknown style {a.style!r}; choose one of: {', '.join(STYLES)}"
    csv_need, voice_need = STYLES[a.style][0], STYLES[a.style][1]
    if getattr(a, "host", "") and (a.style not in ("hybrid", "hometown-countdown") or not Path(a.host).expanduser().is_file()):
        return "--host is a picture file, for the hybrid style"
    if not a.voice and voice_need == "required" and not (a.style in ("hybrid", "hometown-countdown") and getattr(a, "host", "")):
        return f"the {a.style} style needs --voice (the voiceover audio)"
    for flag in ("voice", "music"):
        val = getattr(a, flag, "")
        if val and (not Path(val).expanduser().is_file() or Path(val).suffix.lower() not in VOICE_EXT):
            return f"--{flag} must be an audio file ({', '.join(VOICE_EXT)})"
    for flag in ("script", "csv"):
        val = getattr(a, flag)
        if val and not Path(val).expanduser().is_file():
            return f"--{flag} file not found: {val}"
    if a.style == "stickman" and not a.csv and not a.script:
        return "the stickman style needs --script (the narration) or --csv (a Stickman CSV)"
    if a.style == "prepper-host" and not a.csv and not a.script:
        return "the prepper-host style needs --csv (a Prepper Host CSV) or --script (the narration)"
    if a.style == "food-files" and not a.csv and not a.script:
        return "the food-files style needs --csv (a Food Files CSV) or --script (the narration)"
    if a.style == "skin-care" and not a.csv and not a.script:
        return "the skin-care style needs --csv (a Skin Care CSV, Food Files columns) or --script (the narration)"
    if csv_need == "required" and not a.csv:
        return f"the {a.style} style needs --csv (write it with: make_video.py prompt --style {a.style})"
    if a.out and not a.out.lower().endswith(".mp4"):
        return "--out must end in .mp4"
    return ""


def read_status(job: Path) -> dict:
    try:
        return json.loads(job.with_name(job.stem + ".status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_job(a, jobs_dir: Path) -> Path:
    abspath = lambda s: str(Path(s).expanduser().resolve()) if s else ""   # noqa: E731
    jobs_dir.mkdir(parents=True, exist_ok=True)
    job = jobs_dir / f"job_{time.strftime('%Y%m%d-%H%M%S')}_{a.style}.json"
    n = 1
    while job.exists():                                  # two jobs in the same second (a batch)
        n += 1
        job = jobs_dir / f"job_{time.strftime('%Y%m%d-%H%M%S')}_{a.style}_{n}.json"
    job.write_text(json.dumps({"style": a.style, "voice": abspath(a.voice), "script": abspath(a.script), "csv": abspath(a.csv),
                               "music": abspath(a.music), "title": a.title or Path(a.voice or a.csv or a.script or a.style).stem,
                               "out": abspath(a.out), "project": abspath(getattr(a, "project", "")),
                               "host": abspath(getattr(a, "host", "")), "view_3d": bool(getattr(a, "view_3d", False)),
                               "host_setting": getattr(a, "host_setting", "")}, indent=2), encoding="utf-8")
    return job


def follow(job: Path, proc, *, max_s: float = 0, say=print, on_status=None) -> dict:
    """Wait for the job, printing each step. Returns its last status. max_s > 0: the app is closed after that long (a batch never hangs).
    on_status(st) is called whenever status is read (batch uses it to save the project path into the CSV early)."""
    t0, last, st = time.time(), None, {}
    while True:
        st = read_status(job)
        line = (st.get("state"), st.get("step"), st.get("message"))
        if st and line != last:
            say(f"[{time.strftime('%H:%M:%S')}] {line[0]}: {line[1]}" + (f" - {line[2]}" if line[2] else ""))
            last = line
        if on_status and st:
            try:
                on_status(st)
            except Exception as exc:
                say(f"status hook: {exc}")
        if st.get("state") in ("done", "failed"):
            break
        if proc.poll() is not None:
            time.sleep(2)
            st = read_status(job)
            if st.get("state") not in ("done", "failed"):
                st = dict(st, state="failed", message="the app closed before the job finished; see the log" + _app_log_tail(job))
            break
        if max_s and time.time() - t0 > max_s:
            stop_app(proc)
            st = dict(read_status(job), state="failed", message=f"stopped after {max_s / 3600:.1f} hours (--max-hours)")
            break
        time.sleep(5)
    if on_status and st:
        try:
            on_status(st)
        except Exception as exc:
            say(f"status hook: {exc}")
    if proc.poll() is None:                              # the app closes itself a few seconds after done/failed
        try:
            proc.wait(timeout=60)
        except subprocess.TimeoutExpired:
            stop_app(proc)
    return st


def stop_app(proc) -> None:
    """Closes only the app this command started (its own process), never another copy."""
    # The app runs in its own process group (start_app), so its ffmpeg/Blender/Chrome children stop with it.
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=30)
        else:
            os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(timeout=30)
    except Exception:
        try:
            if os.name == "nt":
                proc.kill()
            else:
                os.killpg(proc.pid, signal.SIGKILL)
        except Exception:
            pass


def start_app(app: list, job: Path):
    env = dict(os.environ, SYT_AUTORUN=str(job))
    with open(app_log(job), "ab") as out:                 # an app that dies while starting leaves its reason here
        proc = subprocess.Popen(app, env=env, cwd=str(Path(app[-1]).parent), stdout=out, stderr=subprocess.STDOUT,
                                **({"creationflags": 0x00000200} if os.name == "nt" else {"start_new_session": True}))
    _APPS.append(proc)
    return proc


_APPS: list = []      # the apps this command started


def app_log(job: Path) -> Path:
    return job.with_name(job.stem + ".app.log")


def _app_log_tail(job: Path, n: int = 6) -> str:
    try:
        lines = app_log(job).read_text(encoding="utf-8", errors="replace").strip().splitlines()[-n:]
    except OSError:
        return ""
    return "\n" + "\n".join(lines) if lines else ""


def _stop_with_app(signum, _frame) -> None:
    """Stopping this command stops the app it started: the app is in its own process group and would render (and spend) on."""
    for proc in _APPS:
        if proc.poll() is None:
            stop_app(proc)
    raise SystemExit(128 + signum)


def cmd_run(a) -> int:
    bad = check_args(a)
    if bad:
        print(f"make_video: {bad}", file=sys.stderr)
        return 2
    app = find_app(a.app)
    if not app:
        print(f"make_video: {APP_NAME} was not found; install it or pass --app PATH", file=sys.stderr)
        return 2
    job = write_job(a, Path(a.jobs_dir).expanduser() if a.jobs_dir else Path.home() / ".videogen" / "jobs")
    print(f"job: {job}")
    print(f"log: {job.with_name(job.stem + '.log')}")
    proc = start_app(app, job)
    if a.detach:
        print(f"started (pid {proc.pid}); follow it with: python3 {Path(__file__).name} status {job}")
        return 0
    st = follow(job, proc, say=lambda m: print(m, flush=True))
    if st.get("state") == "done":
        print(f"VIDEO: {st.get('video')}")
        for s in st.get("skipped_scenes") or []:
            print(f"  skipped (still missing after the retries): {s}")
        print(f"project: {st.get('project')}")
        return 0
    print(f"FAILED: {st.get('message')}", file=sys.stderr)
    for s in st.get("failed_scenes") or []:
        print(f"  {s}", file=sys.stderr)
    if st.get("project"):
        print(f"project (open it in the app to fix and Render): {st.get('project')}", file=sys.stderr)
    return 1


JOB_FIELDS = ("style", "voice", "script", "csv", "music", "title", "out", "project")
UPLOAD_FIELDS = ("channel", "description", "tags", "thumbnail", "publish_at")    # optional: a made video goes to that channel's upload queue


def queue_upload(row: dict, video: str, say) -> str:
    """Puts a finished video in its channel's queue (upload_videos.py, next to this file). Returns a line for the report."""
    if not row.get("channel") or not video:
        return ""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import upload_videos as U
        kit = U.enqueue(U.find_root(), row["channel"], video, row.get("title", ""), row.get("description", ""),
                        row.get("tags", ""), row.get("thumbnail", ""), publish_at=row.get("publish_at", ""))
        say(f"queued for upload to '{row['channel']}': {kit}")
        return f"queued for upload to {row['channel']}"
    except Exception as exc:
        say(f"could not queue the video for '{row['channel']}': {exc}")
        return f"NOT queued for upload: {exc}"


def read_batch(path: Path) -> list:
    """The videos of a batch file: a JSON list of {style, voice, script, csv, music, title, out}, or a CSV with those columns.
    Relative paths are read from the batch file's folder."""
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        rows = json.loads(text)
        if isinstance(rows, dict):
            rows = rows.get("videos") or rows.get("jobs") or []
    else:
        import csv as _csv
        import io
        rows = list(_csv.DictReader(io.StringIO(text, newline="")))
    out = []
    for r in rows:
        r = {k: str((r or {}).get(k) or "").strip() for k in JOB_FIELDS + UPLOAD_FIELDS}
        if not any(r[k] for k in JOB_FIELDS):
            continue
        for k in ("voice", "script", "csv", "music", "out", "project", "thumbnail"):
            if r[k] and not Path(r[k]).expanduser().is_absolute():
                r[k] = str((path.parent / r[k]).resolve())
        out.append(r)
    return out


def update_batch_project(path: Path, index: int, project: str) -> str:
    """Write `project` into row `index` (0-based among non-empty job rows) of the batch CSV/JSON. Returns the absolute path written.
    Other columns and relative paths are left as they were in the file."""
    project = str(Path(project).expanduser().resolve())
    if not path.is_file():
        raise FileNotFoundError(f"batch file not found: {path}")
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        wrapped = isinstance(data, dict)
        rows = (data.get("videos") or data.get("jobs") or []) if wrapped else data
        if not isinstance(rows, list):
            raise ValueError("batch JSON must be a list of videos, or {videos: [...]} / {jobs: [...]}")
        n = -1
        for r in rows:
            if not isinstance(r, dict):
                continue
            vals = {k: str(r.get(k) or "").strip() for k in JOB_FIELDS}
            if not any(vals[k] for k in JOB_FIELDS):
                continue
            n += 1
            if n == index:
                r["project"] = project
                break
        else:
            raise ValueError(f"batch row {index} not found")
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        return project

    import csv as _csv
    import io
    text = path.read_text(encoding="utf-8-sig")
    reader = _csv.DictReader(io.StringIO(text, newline=""))
    fieldnames = list(reader.fieldnames or [])
    if "project" not in fieldnames:
        fieldnames.append("project")
    raw_rows = list(reader)
    n = -1
    found = False
    for row in raw_rows:
        vals = {k: str((row or {}).get(k) or "").strip() for k in JOB_FIELDS}
        if not any(vals[k] for k in JOB_FIELDS):
            continue
        n += 1
        if n == index:
            row["project"] = project
            found = True
            break
    if not found:
        raise ValueError(f"batch row {index} not found")
    buf = io.StringIO()
    writer = _csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for row in raw_rows:
        writer.writerow({k: (row.get(k) or "") for k in fieldnames})
    path.write_text(buf.getvalue(), encoding="utf-8")
    return project


def keep_awake():
    """The computer stays awake while the batch runs (display may sleep). macOS: caffeinate tied to this process; Windows: the
    system-required flag. Returns something to undo it, or None."""
    if sys.platform == "darwin":
        try:
            return subprocess.Popen(["caffeinate", "-i", "-m", "-w", str(os.getpid())], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            return None
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)   # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
            return "windows"
        except Exception:
            return None
    return None


def other_app_running() -> bool:
    """Another copy of the app is open (a batch would share its settings and Flow accounts)."""
    try:
        if os.name == "nt":
            out = subprocess.run(["tasklist"], capture_output=True, text=True, timeout=20).stdout
            return f"{APP_NAME}.exe" in out
        out = subprocess.run(["ps", "-Ao", "command"], capture_output=True, text=True, timeout=20).stdout
        return any((line.rstrip().endswith("/app.py") and "python" in line) or f"{APP_NAME}.app/Contents/MacOS" in line for line in out.splitlines())
    except Exception:
        return False


def write_report(report: Path, started: float, results: list, total: int) -> None:
    done = [r for r in results if r["state"] == "done"]
    lines = [f"Video batch started {time.strftime('%Y-%m-%d %H:%M', time.localtime(started))}, updated {time.strftime('%H:%M')}",
             f"{len(done)} of {total} video(s) made" + (f", {len(results) - len(done)} failed" if len(results) > len(done) else "")
             + (f", {total - len(results)} still to do" if len(results) < total else ""), ""]
    for i, r in enumerate(results, 1):
        mins = r.get("minutes")
        lines.append(f"{i}. {r['title']} ({r['style']}): " + ("DONE" if r["state"] == "done" else "FAILED") + (f" in {mins:.0f} min" if mins else ""))
        if r["state"] == "done":
            lines.append(f"   video: {r.get('video')}")
            if r.get("upload"):
                lines.append(f"   upload: {r['upload']}")
            lines += [f"   skipped (still missing after the retries): {s}" for s in (r.get("skipped_scenes") or [])[:20]]
        else:
            lines.append(f"   why: {r.get('message')}")
            lines += [f"   {s}" for s in (r.get("failed_scenes") or [])[:20]]
            if r.get("project"):
                lines.append(f"   project (open it in the app to fix and Render): {r['project']}")
        if r.get("log"):
            lines.append(f"   log: {r['log']}")
    # A full disk while writing the report must not end the batch: log it and carry on with the next video.
    for path, text in ((report, "\n".join(lines) + "\n"), (report.with_suffix(".json"), json.dumps({"started": started, "total": total, "results": results}, indent=2))):
        tmp = path.with_name(path.name + ".tmp")
        try:
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, path)
        except OSError as exc:
            print(f"make_video: could not write {path.name} ({exc})", file=sys.stderr, flush=True)
            try:
                tmp.unlink()
            except OSError:
                pass


MIN_FREE_GB = 3.0   # below this a video is not started: it would fail midway and could take the next ones down with it


def free_gb(path: Path) -> float:
    import shutil
    try:
        return shutil.disk_usage(str(path)).free / 1e9
    except OSError:
        return float("inf")


def cmd_batch(a) -> int:
    src = Path(a.file).expanduser().resolve()
    if not src.is_file():
        print(f"make_video: batch file not found: {a.file}", file=sys.stderr)
        return 2
    try:
        rows = read_batch(src)
    except Exception as exc:
        print(f"make_video: the batch file could not be read: {exc}", file=sys.stderr)
        return 2
    if not rows:
        print("make_video: the batch file lists no videos", file=sys.stderr)
        return 2
    jobs = [argparse.Namespace(**{k: r[k] for k in JOB_FIELDS}, app=a.app, jobs_dir=a.jobs_dir, detach=False) for r in rows]
    problems = [(i, check_args(j)) for i, j in enumerate(jobs, 1)]
    problems = [(i, p) for i, p in problems if p]
    for i, p in problems:
        print(f"video {i}: {p}", file=sys.stderr)
    if problems and not a.skip_bad:
        print("make_video: fix the batch file first (nothing was started), or pass --skip-bad to run the others", file=sys.stderr)
        return 2
    app = find_app(a.app)
    if not app:
        print(f"make_video: {APP_NAME} was not found; install it or pass --app PATH", file=sys.stderr)
        return 2
    if other_app_running() and not a.force:
        print(f"make_video: {APP_NAME} is open. Close it first (the batch drives the app and its Flow accounts), or pass --force.", file=sys.stderr)
        return 2
    jobs_dir = Path(a.jobs_dir).expanduser() if a.jobs_dir else Path.home() / ".videogen" / "jobs"
    jobs_dir.mkdir(parents=True, exist_ok=True)
    report = Path(a.report).expanduser().resolve() if a.report else jobs_dir / f"batch_{time.strftime('%Y%m%d-%H%M%S')}_report.txt"
    awake = None if a.allow_sleep else keep_awake()
    started, results = time.time(), []
    bad = {i for i, _ in problems}
    say = lambda m: print(m, flush=True)   # noqa: E731
    say(f"batch: {len(jobs)} video(s); report: {report}" + ("; keeping the computer awake" if awake else ""))
    try:
        for i, j in enumerate(jobs, 1):
            title = j.title or Path(j.voice or j.csv or j.script or j.style).stem
            if i in bad:
                results.append({"title": title, "style": j.style, "state": "failed", "message": "not started: " + check_args(j)})
                write_report(report, started, results, len(jobs))
                continue
            say(f"\n=== video {i} of {len(jobs)}: {title} ({j.style}) ===")
            free = min(free_gb(jobs_dir), free_gb(Path.home()))
            if free < MIN_FREE_GB:
                results.append({"title": title, "style": j.style, "state": "failed", "message": f"not started: disk full ({free:.1f} GB free, needs {MIN_FREE_GB:.0f} GB)"})
                say(f"video {i}: SKIPPED, only {free:.1f} GB free on disk")
                write_report(report, started, results, len(jobs))
                continue
            try:
                job = write_job(j, jobs_dir)
            except OSError as exc:
                results.append({"title": title, "style": j.style, "state": "failed", "message": f"not started: could not write the job file ({exc})"})
                write_report(report, started, results, len(jobs))
                continue
            t0 = time.time()
            saved_project = [False]

            def save_project_path(st_now, *, _i=i, _title=title):
                proj = str(st_now.get("project") or "").strip()
                if not proj or saved_project[0]:
                    return
                # Only fill an empty project cell (never overwrite a path the user already set).
                if str(rows[_i - 1].get("project") or "").strip():
                    saved_project[0] = True
                    return
                try:
                    written = update_batch_project(src, _i - 1, proj)
                    rows[_i - 1]["project"] = written
                    saved_project[0] = True
                    say(f"batch file: saved project for {_title}: {written}")
                except Exception as exc:
                    say(f"batch file: could not save project for {_title}: {exc}")

            st = follow(job, start_app(app, job), max_s=a.max_hours * 3600, say=say, on_status=save_project_path)
            results.append({"title": title, "style": j.style, "state": st.get("state"), "message": st.get("message", ""), "video": st.get("video", ""),
                            "project": st.get("project", ""), "failed_scenes": st.get("failed_scenes") or [], "skipped_scenes": st.get("skipped_scenes") or [], "minutes": (time.time() - t0) / 60,
                            "log": str(job.with_name(job.stem + ".log"))})
            say(f"video {i}: " + (f"DONE {st.get('video')}" if st.get("state") == "done" else f"FAILED {st.get('message')}"))
            if st.get("state") == "done":
                up = queue_upload(rows[i - 1], st.get("video", ""), say)
                if up:
                    results[-1]["upload"] = up
            write_report(report, started, results, len(jobs))
            if i < len(jobs):
                time.sleep(10)                           # the app has closed; Flow's browsers are let go before the next start
    finally:
        if awake is not None and awake != "windows":
            awake.terminate()
    made = sum(1 for r in results if r["state"] == "done")
    say(f"\nBATCH DONE: {made} of {len(jobs)} video(s) made. Report: {report}")
    return 0 if made == len(jobs) else 1


def main(argv=None) -> int:
    if argv is None:                                     # the real command (tests pass argv): Ctrl+C or a stop closes the app too
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, _stop_with_app)
    p = argparse.ArgumentParser(prog="make_video.py", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("styles", help="styles that run without clicks")
    pp = sub.add_parser("prompt", help="print the CSV prompt for a style")
    pp.add_argument("--style", required=True)
    pp.add_argument("--app", default="")
    r = sub.add_parser("run", help="make a video")
    r.add_argument("--style", required=True)
    r.add_argument("--voice", default="", help="the voiceover audio (needed by most styles; see: styles)")
    r.add_argument("--script", default="", help="the narration script (.txt)")
    r.add_argument("--csv", default="", help="the style's scene CSV (see: prompt)")
    r.add_argument("--music", default="", help="a music track (Product Trailer, Kids Learn, City Timelapse, Roblox Cinema, Health Cinema)")
    r.add_argument("--title", default="")
    r.add_argument("--host-setting", default="", help="Hybrid Map: where the host sits in his clips, e.g. 'sitting in a desk chair in a study, a world map behind'")
    r.add_argument("--project", default="", help="an existing project folder to finish (its voice, host clips and fetched scenes are reused)")
    r.add_argument("--view-3d", action="store_true", help="Hybrid Map: the optional 3D view (tilted terrain, city buildings)")
    r.add_argument("--host", default="", help="Hybrid Map: a host picture; the host speaks the opening and chapter starts and voices the video (--voice not needed)")
    r.add_argument("--out", default="", help="copy the finished video here (.mp4)")
    r.add_argument("--app", default="", help="the app to run (app.py, the .app or the .exe)")
    r.add_argument("--jobs-dir", default="")
    r.add_argument("--detach", action="store_true", help="start and return; follow with: status")
    b = sub.add_parser("batch", help="make several videos one after another (e.g. overnight)")
    b.add_argument("file", help="a .json list or .csv with columns style,voice,script,csv,music,title,out (paths may be relative to it)")
    b.add_argument("--report", default="", help="where the report goes (default: ~/.videogen/jobs/batch_<time>_report.txt)")
    b.add_argument("--max-hours", type=float, default=6.0, help="a video still running after this long is stopped and the batch goes on")
    b.add_argument("--skip-bad", action="store_true", help="run the valid videos even if some lines of the file are wrong")
    b.add_argument("--allow-sleep", action="store_true", help="do not keep the computer awake")
    b.add_argument("--force", action="store_true", help="start even though the app is open")
    b.add_argument("--app", default="")
    b.add_argument("--jobs-dir", default="")
    s = sub.add_parser("status", help="state of a job")
    s.add_argument("job")
    a = p.parse_args(argv)
    if a.cmd == "styles":
        print(f"{'style':20s} {'CSV':9s} {'voiceover':9s} card in the app")
        for k, (csv, voice, _, card) in STYLES.items():
            print(f"{k:20s} {csv:9s} {voice:9s} {card}")
        return 0
    if a.cmd == "prompt":
        a.style = norm_style(a.style)
        if a.style not in STYLES:
            print(f"make_video: unknown style {a.style!r}", file=sys.stderr)
            return 2
        f = find_prompt(a.style, find_app(a.app))
        if f is None:
            print("make_video: the prompt file was not found", file=sys.stderr)
            return 1
        print(f.read_text(encoding="utf-8"))
        return 0
    if a.cmd == "status":
        print(json.dumps(read_status(Path(a.job).expanduser()), indent=2))
        return 0
    if a.cmd == "batch":
        return cmd_batch(a)
    return cmd_run(a)


if __name__ == "__main__":
    sys.exit(main())
