#!/usr/bin/env python3
"""Semantic YT Studio as an MCP server, so Claude (Claude Code or Claude Desktop) can make videos from a chat.

    claude mcp add studio --scope project -- python3 /path/to/studio_mcp.py

It wraps make_video.py (same engine, same speed) and speaks MCP over stdin/stdout. Standard library only: nothing to install.
Videos and overnight batches are started in their own process group, so they keep going if Claude or this server closes.
Stop only touches the processes this server started (their pid is kept next to the job file)."""

from __future__ import annotations

import argparse
import csv
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_video as M  # noqa: E402

JOBS_DIR = Path(os.environ.get("SYT_JOBS_DIR", "") or Path.home() / ".videogen" / "jobs").expanduser()
PROTOCOL = "2025-06-18"


def _path(s: str) -> str:
    """Relative paths are read from the project folder, not from wherever Claude started the server."""
    if not s:
        return ""
    p = Path(s).expanduser()
    return str(p if p.is_absolute() else (HERE / p).resolve())


def _pid_file(job: Path) -> Path:
    return job.with_name(job.stem + ".mcp_pid")


def _spawn(cmd: list, env: dict | None = None, log: Path | None = None) -> subprocess.Popen:
    out = open(log, "a", encoding="utf-8") if log else subprocess.DEVNULL
    kw = {"creationflags": 0x00000200} if os.name == "nt" else {"start_new_session": True}   # survives this server closing
    proc = subprocess.Popen(cmd, env=env, cwd=str(HERE), stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, **kw)
    _STARTED[proc.pid] = proc
    return proc


_STARTED: dict = {}      # pid -> Popen: polled in _alive, or a finished child stays a zombie that looks alive


def _closed_state(p: Path, st: dict) -> dict:
    """A job whose app is gone never writes its own end: say so instead of "running" forever."""
    if st.get("state") in ("done", "failed"):
        return st
    pf = _pid_file(p)
    try:
        pid = int(pf.read_text().strip()) if pf.is_file() else int(st.get("pid") or 0)
        seen = float(st.get("updated") or p.stat().st_mtime)
    except (OSError, ValueError):
        return st
    gone = not _alive(pid) if pid else time.time() - seen > 24 * 3600      # a job file from before pids were saved
    if gone:
        again = M.read_status(p)                         # it may have finished between the two reads
        if again.get("state") in ("done", "failed"):
            return again
        return dict(st, state="failed", message="the app closed before the job finished; see the log")
    return st


def _tail(p: Path, n: int) -> list:
    try:
        return p.read_text(encoding="utf-8", errors="replace").splitlines()[-n:]
    except OSError:
        return []


def _job(job: str) -> Path:
    p = Path(job).expanduser()
    if not p.is_absolute():
        p = JOBS_DIR / p
    if p.suffix != ".json":
        p = p.with_suffix(".json")
    return p


# ---- tools ---------------------------------------------------------------------------------------------------------

def list_styles() -> str:
    rows = [f"{k}: CSV {c}, voiceover {v} ({card})" for k, (c, v, _, card) in M.STYLES.items()]
    return "Styles that run without clicks:\n" + "\n".join(rows)


def get_csv_prompt(style: str) -> str:
    s = M.norm_style(style)
    if s not in M.STYLES:
        raise ValueError(f"unknown style {style!r}; call list_styles")
    f = M.find_prompt(s, M.find_app(""))
    if f is None:
        raise ValueError(f"the CSV prompt file for {s} was not found")
    return f.read_text(encoding="utf-8")


def techhelp_script_prompt(topic: str, minutes: float = 10, platforms: str = "ios,oneui", format: str = "") -> str:   # noqa: A002
    from product_trailer import techhelp_script as TS
    return TS.prompt(topic, minutes=float(minutes or 10), platforms=[p.strip() for p in platforms.split(",") if p.strip()], fmt=format)


def techhelp_script_check(script: str, minutes: float = 0) -> str:
    from product_trailer import techhelp_script as TS
    p = Path(_path(script)) if len(script) < 400 and "\n" not in script else None
    text = p.read_text(encoding="utf-8") if p is not None and p.is_file() else script
    return TS.report(TS.check(text, minutes=float(minutes) or None))


def start_video(style: str, voice: str = "", script: str = "", csv: str = "", music: str = "", title: str = "", out: str = "",
                force: bool = False) -> str:
    a = argparse.Namespace(style=style, voice=_path(voice), script=_path(script), csv=_path(csv), music=_path(music), title=title,
                           out=_path(out), project="")
    bad = M.check_args(a)
    if bad:
        raise ValueError(bad)
    app = M.find_app("")
    if not app:
        raise ValueError(f"{M.APP_NAME} was not found")
    if M.other_app_running() and not force:
        raise ValueError(f"{M.APP_NAME} is already open (a render or an overnight batch may be running). Close it or wait; "
                         "pass force=true only if the user says to run alongside it.")
    job = M.write_job(a, JOBS_DIR)
    proc = _spawn(app, env=dict(os.environ, SYT_AUTORUN=str(job)))
    _pid_file(job).write_text(str(proc.pid), encoding="utf-8")
    return json.dumps({"job": job.name, "job_file": str(job), "log": str(job.with_name(job.stem + ".log")), "pid": proc.pid,
                       "next": "check it with job_status"}, indent=2)


def job_status(job: str, log_lines: int = 15) -> str:
    p = _job(job)
    if not p.is_file():
        raise ValueError(f"no such job: {job}")
    try:
        info = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        info = {}
    if info.get("kind") in ("ai_director", "home_countdown", "storm_desk"):
        return json.dumps(_ai_status(p, info, max(0, min(int(log_lines), 80))), indent=2)
    st = _closed_state(p, M.read_status(p) or {"state": "starting"})
    st["job"] = p.name
    st["log_tail"] = _tail(p.with_name(p.stem + ".log"), max(0, min(int(log_lines), 80)))
    return json.dumps(st, indent=2)


def list_jobs(limit: int = 10) -> str:
    jobs = sorted((p for p in JOBS_DIR.glob("job_*.json") if not p.name.endswith(".status.json")), key=lambda p: p.stat().st_mtime,
                  reverse=True)[:max(1, min(int(limit), 50))]
    rows = []
    for p in jobs:
        if p.name.startswith("ai_"):
            continue
        st = _closed_state(p, M.read_status(p))
        rows.append({"job": p.name, "state": st.get("state", "unknown"), "step": st.get("step", st.get("message", "")),
                     "video": st.get("video", "")})
    for p in sorted(JOBS_DIR.glob("ai_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:5]:
        try:
            st = _ai_status(p, json.loads(p.read_text(encoding="utf-8")), 0)
            rows.append({"job": p.name, "state": st["state"], "step": "Home Countdown" if p.name.startswith("ai_hc_") else "AI Director",
                         "video": st.get("video", "")})
        except (OSError, ValueError, KeyError):
            pass
    batches = sorted(JOBS_DIR.glob("batch_*_report.txt"), key=lambda p: p.stat().st_mtime, reverse=True)[:3]
    return json.dumps({"jobs": rows, "recent_batch_reports": [str(b) for b in batches]}, indent=2)


def stop_job(job: str) -> str:
    p = _job(job)
    pf = _pid_file(p)
    if not pf.is_file():
        raise ValueError("this job was not started by this server, so it is left alone; stop it in the app")
    pid = int(pf.read_text().strip())
    st = M.read_status(p) or {}
    if p.name.startswith("ai_") and not _alive(pid):
        pf.unlink(missing_ok=True)
        return f"{p.name} had already finished"
    if st.get("state") in ("done", "failed"):
        pf.unlink(missing_ok=True)                       # finished on its own: its pid may belong to another program now
        return f"{p.name} had already finished ({st.get('state')})"
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=30)
        else:
            os.killpg(pid, signal.SIGTERM)               # its own process group: the app and what it started, nothing else
    except ProcessLookupError:
        pf.unlink(missing_ok=True)
        return f"{p.name} had already finished"
    pf.unlink(missing_ok=True)
    try:                                                 # the killed app cannot say so itself: without this it shows "running" forever
        sp = p.with_name(p.stem + ".status.json")
        st.update(state="failed", message="stopped by user", updated=time.time())
        tmp = sp.with_name(sp.name + ".stop.tmp")
        tmp.write_text(json.dumps(st, indent=2), encoding="utf-8")
        os.replace(tmp, sp)
    except OSError:
        pass
    return f"stopped {p.name} (pid {pid})"


AI_PACKS = ("doodle_dark", "history_toon", "city_lens", "doc_teal", "geo_brief", "small_print", "money_desk", "prep_desk", "fed_case", "payback", "you_story")
AI_AGENTS = ("claude", "gemini", "antigravity")


def _ai_runner() -> list:
    """The command that runs the AI Director headless (no window): from a source folder a child Python with
    agent_kit.runner; else the installed app with --run-script on the runner bundled inside it (the app has every library
    it needs, which a plain Python on this Mac may not)."""
    if (HERE / "agent_kit" / "runner.py").is_file() and (HERE / "app.py").is_file():
        return [sys.executable, "-u", "-m", "agent_kit.runner"]
    app = M.find_app("")
    if not app:
        raise ValueError(f"{M.APP_NAME} was not found (install it in /Applications)")
    exe = Path(app[-1])
    for up in (exe.parent, exe.parent.parent, exe.parent.parent.parent):
        for f in (up / "agent_kit" / "runner.py", up / "Resources" / "agent_kit" / "runner.py", up / "_internal" / "agent_kit" / "runner.py"):
            if f.is_file():
                return [*app, "--run-script", str(f)]
    raise ValueError(f"the AI Director is not in this copy of {M.APP_NAME}; install the latest version")


def start_ai_director(script: str, voice: str = "", look_pack: str = "doodle_dark", agent: str = "claude", minutes: float = 0,
                      model: str = "fast", notes: str = "", out: str = "", shape: str = "16:9") -> str:
    script, voice = _path(script), _path(voice)
    if shape not in ("16:9", "9:16") or (shape == "9:16" and look_pack != "you_story"):
        raise ValueError("shape must be 16:9, or 9:16 (a Short / Reel) with look_pack you_story")
    if not script or not Path(script).is_file():
        raise ValueError(f"script file not found: {script or '(none)'}")
    if voice and (not Path(voice).is_file() or Path(voice).suffix.lower() not in M.VOICE_EXT):
        raise ValueError(f"voice must be an audio file ({', '.join(M.VOICE_EXT)})")
    if look_pack not in AI_PACKS:
        raise ValueError(f"look_pack must be one of {', '.join(AI_PACKS)}")
    if agent not in AI_AGENTS:
        raise ValueError(f"agent must be one of {', '.join(AI_AGENTS)}")
    # an empty model means the CLI plan default (Opus on Claude): slow and costly, so it stays Sonnet unless asked
    model = (model or "fast").strip() or "fast"
    JOBS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    project = Path(_path(out)) if out else Path.home() / "Downloads" / M.APP_NAME / f"AI_Director_{stamp}_{Path(script).stem[:40]}"
    cmd = [*_ai_runner(), "--agent", agent, "--script", script, "--out", str(project), "--pack", look_pack,
           "--model", model if agent != "gemini" else "", "--minutes", str(float(minutes or 0))]
    if voice:
        cmd += ["--voice", voice]
    if notes:
        cmd += ["--look", notes]
    if shape == "9:16":
        cmd += ["--shape", shape]
        project = project if project.name.endswith("_short") else project.with_name(project.name + "_short")
    job = JOBS_DIR / f"ai_{stamp}.json"
    log = job.with_suffix(".log")
    job.write_text(json.dumps({"kind": "ai_director", "project": str(project), "started": time.time(), "agent": agent,
                               "look_pack": look_pack, "command": cmd}, indent=2), encoding="utf-8")
    proc = _spawn(cmd, env=dict(os.environ, PYTHONUNBUFFERED="1"), log=log)
    _pid_file(job).write_text(str(proc.pid), encoding="utf-8")
    time.sleep(3)
    if proc.poll() not in (None, 0):
        raise ValueError("the AI Director did not start:\n" + "\n".join(_tail(log, 20)))
    return json.dumps({"job": job.name, "project": str(project), "video": str(project / "final.mp4"), "log": str(log),
                       "agent_log": str(project / "agent.log"), "pid": proc.pid,
                       "next": "check it with job_status (it takes a while: the AI plans, draws and renders every scene)"}, indent=2)


def start_home_countdown(topic: str = "", links: str = "", folder: str = "", count: int = 10, talking: str = "flow",
                         preview: bool = False, out: str = "") -> str:
    """Home Countdown headless: python -m home_countdown.runner (houses -> script -> voice -> host -> render)."""
    folder = _path(folder)
    if not (topic or links or folder):
        raise ValueError("give a topic (e.g. '10 cheapest homes in Texas'), Zillow links, or a folder of houses")
    if folder and not Path(folder).is_dir():
        raise ValueError(f"folder not found: {folder}")
    if talking not in ("flow", "clips", "off"):
        raise ValueError("talking must be flow, clips or off")
    if not folder:
        from home_countdown import listings
        if not listings.api_key():
            raise ValueError("no RealtyAPI key: the user adds it in the app (Research tab, RealtyAPI box), or give a folder of houses")
    JOBS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    name = "".join(c if c.isalnum() else "_" for c in (topic or "houses"))[:40]
    project = Path(_path(out)) if out else Path.home() / "Downloads" / M.APP_NAME / f"Home_Countdown_{stamp}_{name}"
    project.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "-u", "-m", "home_countdown.runner", topic, "--count", str(int(count or 10)), "--talking", talking,
           "--out", str(project / "final.mp4")]
    if links:
        cmd += ["--links", links]
    if folder:
        cmd += ["--folder", folder]
    if preview:
        cmd += ["--preview"]
    job = JOBS_DIR / f"ai_hc_{stamp}.json"
    log = job.with_suffix(".log")
    job.write_text(json.dumps({"kind": "home_countdown", "project": str(project), "started": time.time(), "command": cmd}, indent=2),
                   encoding="utf-8")
    proc = _spawn(cmd, env=dict(os.environ, PYTHONUNBUFFERED="1"), log=log)
    _pid_file(job).write_text(str(proc.pid), encoding="utf-8")
    time.sleep(3)
    if proc.poll() not in (None, 0):
        raise ValueError("Home Countdown did not start:\n" + "\n".join(_tail(log, 20)))
    return json.dumps({"job": job.name, "project": str(project), "video": str(project / "final.mp4"), "log": str(log), "pid": proc.pid,
                       "next": "check it with job_status (houses, voice, host clips, then the render)"}, indent=2)


def _alive(pid: int) -> bool:
    child = _STARTED.get(pid)
    if child is not None and child.poll() is not None:
        return False
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True, timeout=20).stdout
        return str(pid) in out
    try:
        os.killpg(pid, 0)
        return True
    except PermissionError:
        return True
    except ProcessLookupError:
        return False


def _ai_status(p: Path, info: dict, log_lines: int) -> dict:
    final = Path(info.get("result") or Path(info["project"]) / "final.mp4")
    pf = _pid_file(p)
    running = pf.is_file() and _alive(int(pf.read_text().strip() or 0))
    tail = _tail(p.with_suffix(".log"), log_lines)
    if final.is_file() and final.stat().st_mtime > info.get("started", 0) and not running:
        state = "done"
    elif running:
        state = "running"
    else:
        state = "failed"
    st = {"job": p.name, "state": state, "project": info["project"], "log_tail": tail,
          "agent_log_tail": _tail(Path(info["project"]) / "agent.log", min(log_lines, 10))}
    if state == "done":
        st["video"] = str(final)
    return st


BATCH_COLS = ("style", "voice", "script", "csv", "music", "title", "out", "channel", "description", "tags", "thumbnail", "publish_at")


def queue_overnight(videos: list, max_hours: float = 6.0, skip_bad: bool = False) -> str:
    if not videos:
        raise ValueError("videos is empty")
    JOBS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    src = JOBS_DIR / f"mcp_batch_{stamp}.csv"
    with open(src, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=BATCH_COLS)
        w.writeheader()
        for v in videos:
            row = {k: str(v.get(k, "") or "") for k in BATCH_COLS}
            for k in ("voice", "script", "csv", "music", "out", "thumbnail"):
                row[k] = _path(row[k])
            w.writerow(row)
    report = JOBS_DIR / f"batch_{stamp}_report.txt"
    log = JOBS_DIR / f"mcp_batch_{stamp}.log"
    cmd = [sys.executable, str(HERE / "make_video.py"), "batch", str(src), "--report", str(report), "--max-hours", str(max_hours)]
    if skip_bad:
        cmd.append("--skip-bad")
    proc = _spawn(cmd, log=log)
    time.sleep(2)
    if proc.poll() is not None:                          # bad rows or the app already open: nothing started
        raise ValueError("the batch did not start:\n" + "\n".join(_tail(log, 20)))
    (JOBS_DIR / f"mcp_batch_{stamp}.mcp_pid").write_text(str(proc.pid), encoding="utf-8")
    return json.dumps({"batch_file": str(src), "report": str(report), "log": str(log), "pid": proc.pid, "videos": len(videos),
                       "next": "read the report or call list_jobs to follow it"}, indent=2)


def _storm_job(cmd: list, project: Path, result: Path, tag: str) -> dict:
    JOBS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    job = JOBS_DIR / f"ai_sd_{tag}_{stamp}.json"
    log = job.with_suffix(".log")
    job.write_text(json.dumps({"kind": "storm_desk", "project": str(project), "result": str(result), "started": time.time(),
                               "command": cmd}, indent=2), encoding="utf-8")
    proc = _spawn(cmd, env=dict(os.environ, PYTHONUNBUFFERED="1"), log=log)
    _pid_file(job).write_text(str(proc.pid), encoding="utf-8")
    time.sleep(3)
    if proc.poll() not in (None, 0):
        raise ValueError("Storm Desk did not start:\n" + "\n".join(_tail(log, 20)))
    return {"job": job.name, "log": str(log), "pid": proc.pid}


def storm_desk_hunt(event: dict) -> str:
    """Storm Desk step 1: find the event's real material (articles, official photos, local TV clips). No stock ever."""
    need = [k for k in ("slug", "headline", "event_date", "must", "queries") if not event.get(k)]
    if need:
        raise ValueError("event needs: " + ", ".join(need) + " (see stormdesk/story_prompt.md and stormdesk/hunt.py EXAMPLE)")
    folder = HERE / "out" / "stormdesk" / "".join(c if c.isalnum() or c == "_" else "_" for c in event["slug"])
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "event.json").write_text(json.dumps(event, indent=1), encoding="utf-8")
    cmd = [sys.executable, "-u", "-m", "stormdesk.runner", "hunt", str(folder / "event.json")]
    info = _storm_job(cmd, folder, folder / "manifest.json", "hunt")
    info.update(folder=str(folder), next="when job_status says done: read manifest.json and look at contact.jpg, then write "
                "story.json in that folder with get_storm_desk_prompt's rules and call start_storm_desk")
    return json.dumps(info, indent=2)


def get_storm_desk_prompt() -> str:
    return (HERE / "stormdesk" / "story_prompt.md").read_text(encoding="utf-8")


def start_storm_desk(story: str) -> str:
    """Storm Desk step 2: render story.json (written from the hunt's articles) into the finished video."""
    sp = Path(_path(story))
    if not sp.is_file():
        raise ValueError(f"story.json not found: {story}")
    if not (sp.parent / "manifest.json").is_file():
        raise ValueError("no manifest.json next to the story: run storm_desk_hunt first")
    json.loads(sp.read_text(encoding="utf-8"))
    cmd = [sys.executable, "-u", "-m", "stormdesk.runner", "render", str(sp)]
    slug = json.loads(sp.read_text(encoding="utf-8")).get("slug", sp.parent.name)
    info = _storm_job(cmd, sp.parent, sp.parent / f"{slug}.mp4", "render")
    info.update(video=str(sp.parent / f"{slug}.mp4"), copy_to=str(Path.home() / "Downloads" / "Storm Desk"),
                next="check it with job_status")
    return json.dumps(info, indent=2)


def find_breakout_channels(queries: list, must: str = "", hit: int = 100_000, days: int = 90) -> str:
    from agent_kit import breakout_finder as BF
    return BF.report(BF.scan(queries, must, hit=hit, days=days, log=lambda m: None))


S, I, B, N = {"type": "string"}, {"type": "integer"}, {"type": "boolean"}, {"type": "number"}
TOOLS = {
    "list_styles": (list_styles, "List the video styles Semantic YT Studio can make without clicks, and whether each needs a CSV and a voiceover.", {}, []),
    "get_csv_prompt": (get_csv_prompt, "Get the CSV-writing rules for a style. Read them before writing that style's scene CSV.", {"style": S}, ["style"]),
    "start_video": (start_video, "Start rendering one video in the background (the app opens and presses its own buttons). Paths may be "
                    "absolute or relative to the project folder. Only call this when the user asked for the render. Returns a job id.",
                    {"style": S, "voice": S, "script": S, "csv": S, "music": S, "title": S, "out": S, "force": B}, ["style"]),
    "start_ai_director": (start_ai_director, "Start the AI Director (the app's Visual Director / AI Director page) headless, with "
                          "no window and no screen control: an AI agent (Claude Code by default) plans, draws and renders the whole "
                          "video from a script (.txt) and an optional voiceover (else a free Edge voice is made). look_pack: "
                          "doodle_dark (Doodle night story, drawn), history_toon, city_lens, doc_teal, geo_brief (geopolitics news, drawn from every line) small_print (the full story of a claim on old paper) payback (cartoon neighbour revenge stories, one voice per character from 'Name: line' scripts) fed_case (true-crime federal case files: FBI/DEA raids, subject files, court papers) or you_story (fast 'What if YOU...' cartoon stories: the AI only writes short rows, so it costs few credits; 'Name: line' in the script gives people their own voice. If you write its script, read agent_kit/looks/you_story/SCRIPT.md first: something must HAPPEN in every sentence). shape: 16:9, or 9:16 = a Short / Reel with big word captions (you_story only; the same script and out folder as a finished 16:9 story reuses it, no AI). minutes>0 = a test of the "
                          "first N minutes. model: fast (Sonnet, the default: use it) or best (Opus, many times slower and dearer: only when the user asks for Opus or best drawings). Only call this when the user asked for the video. Returns a job id "
                          "for job_status / stop_job.",
                          {"script": S, "voice": S, "look_pack": S, "agent": S, "minutes": N, "model": S, "notes": S, "shape": S, "out": S},
                          ["script"]),
    "start_home_countdown": (start_home_countdown, "Make a Home Countdown video ('Top 10 homes for sale' with a talking host) headless: "
                             "topic like '10 cheapest homes in Texas' (the app finds the listings with RealtyAPI), or links (Zillow listing "
                             "links, comma separated), or folder (one sub-folder per house: photos + facts.json). talking: flow (host says his "
                             "own lines, uses Flow video credits), clips, or off. Only call this when the user asked for the video. Returns a "
                             "job id for job_status / stop_job.",
                             {"topic": S, "links": S, "folder": S, "count": I, "talking": S, "preview": B, "out": S}, []),
    "storm_desk_hunt": (storm_desk_hunt, "Storm Desk (same-day US breaking disaster news, real event material only, never stock), step 1: "
                        "find the event's articles (screenshots + text), official photos and local-TV clips. event: {slug, headline, "
                        "event_date YYYY-MM-DD, state, place, must: [words a source must name, e.g. 'I-64', 'Afton'], queries: [news "
                        "searches], days}. Only call this when the user asked for the video. Returns a job id for job_status.",
                        {"event": {"type": "object"}}, ["event"]),
    "get_storm_desk_prompt": (get_storm_desk_prompt, "Storm Desk step 2 rules: how to write story.json (title, lower thirds, ticker, "
                              "lines with what each shows: footage, map, radar, number, quote, timeline, article, alert) from the "
                              "hunt's manifest.json articles. Read before writing story.json.", {}, []),
    "start_storm_desk": (start_storm_desk, "Storm Desk step 3: render story.json (path) into the finished video (Edge voice, maps, "
                         "radar, cards, HUD); a copy lands in ~/Downloads/Storm Desk. Only call this when the user asked for the video.",
                         {"story": S}, ["story"]),
    "techhelp_script_prompt": (techhelp_script_prompt, "The writer prompt for a long (8-15 min) Tech Help script in the Call Spencer style: the recipe "
                               "(hook with a payoff saved for the end, a tour of every related setting in order, re-hook, short outro), the word budget "
                               "and the exact settings stops the film can show for the topic. Write the script from it yourself, then call "
                               "techhelp_script_check. platforms: ios, oneui, tv, web (comma list). format: hunt (one question, every related "
                               "setting) or list (numbered fixes); empty picks by topic.",
                               {"topic": S, "minutes": N, "platforms": S, "format": S}, ["topic"]),
    "techhelp_script_check": (techhelp_script_check, "Check a Tech Help script (text or a file path) before making the video: length, hook and saved "
                              "payoff, how many settings the film will really show changing, lines naming a change the film cannot show, re-hook, "
                              "outro, tone. Fix every ISSUE line, then start_video with style Product Trailer.",
                              {"script": S, "minutes": N}, ["script"]),
    "find_breakout_channels": (find_breakout_channels, "Research a YouTube niche (about a minute, public lists only, no downloads): new channels that had a hit within "
                               "their first few uploads, how often they hit, which cases or stories several channels hit with, and near-copies. queries: 4-8 "
                               "searches a viewer would type or typical titles. must: comma list of words a title needs to count as this niche.",
                               {"queries": {"type": "array", "items": S}, "must": S, "hit": I, "days": I}, ["queries"]),
    "job_status": (job_status, "Where a video job is: state, current step, the finished video path or the failure, and the last log lines.",
                   {"job": S, "log_lines": I}, ["job"]),
    "list_jobs": (list_jobs, "Recent video jobs with their state, plus recent overnight batch reports.", {"limit": I}, []),
    "stop_job": (stop_job, "Stop a video job this server started (only when the user asks).", {"job": S}, ["job"]),
    "queue_overnight": (queue_overnight, "Start an overnight batch: several videos one after another with make_video.py batch (one failure "
                        "never stops the rest, the computer is kept awake, a report is written). Each video is an object with style, "
                        "voice, script, csv, music, title, out and optional channel/description/tags/thumbnail/publish_at for the upload queue.",
                        {"videos": {"type": "array", "items": {"type": "object"}}, "max_hours": N, "skip_bad": B}, ["videos"]),
}


# ---- MCP over stdio (JSON-RPC 2.0, one message per line) -----------------------------------------------------------

def handle(msg: dict) -> dict | None:
    mid, method, params = msg.get("id"), msg.get("method", ""), msg.get("params") or {}
    if mid is None:                                      # a notification (e.g. notifications/initialized): no reply
        return None
    ok = lambda result: {"jsonrpc": "2.0", "id": mid, "result": result}   # noqa: E731
    if method == "initialize":
        return ok({"protocolVersion": params.get("protocolVersion") or PROTOCOL, "capabilities": {"tools": {}},
                   "serverInfo": {"name": "semantic-yt-studio", "version": "1.1"},
                   "instructions": "Every Semantic YT Studio action is a tool here: CSV styles with start_video / queue_overnight, the "
                                   "AI Director (Visual Director page) with start_ai_director. Never control the screen or the app "
                                   "window (no computer use) to press its buttons."})
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": [{"name": n, "description": d, "inputSchema": {"type": "object", "properties": props, "required": req}}
                             for n, (_, d, props, req) in TOOLS.items()]})
    if method == "tools/call":
        name = params.get("name", "")
        if name not in TOOLS:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool {name}"}}
        fn, _, props, _ = TOOLS[name]
        args = {k: v for k, v in (params.get("arguments") or {}).items() if k in props}
        try:
            return ok({"content": [{"type": "text", "text": fn(**args)}], "isError": False})
        except Exception as exc:                         # the tool's own error goes back to Claude to read and fix
            return ok({"content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}], "isError": True})
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            reply = handle(msg)
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
