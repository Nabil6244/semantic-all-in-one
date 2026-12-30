#!/usr/bin/env python3
"""Free helper for Haseeb's videos: macOS runs one "tick" every 5 minutes. A tick uses no AI. It emails Haseeb about uploaded videos,
deletes their files from this Mac, and looks in the inbox. Only when there is a brief to make does it start Claude, which runs the task
in out/haseeb_auto/task.md and stops when that one video is done. Up to PARALLEL videos are made at the same time, each by its own
Claude run (HASEEB_JOB tells it which); haseeb_videos.py heavy lets only one of them do a full render at a time.

    python3 haseeb_helper.py tick          one check (what macOS runs)
    python3 haseeb_helper.py status
    python3 haseeb_helper.py on | off      switch the 5-minute checks on or off
    python3 haseeb_helper.py parallel N    how many videos may be made at the same time (default 2)
"""
from __future__ import annotations

import fcntl
import json
import os
import plistlib
import re
import subprocess
import sys
import time
from pathlib import Path

import haseeb_videos as hv

REPO = Path(__file__).resolve().parent
LABEL = "local.haseeb-videos.helper"
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
EVERY_S = 300
PARALLEL = 2                         # 16 GB Mac: two runs at once, and only one full render at a time
RETRY_S = 1800                       # after a run that ended without finishing; doubles each time, at most 6 hours
MARK = "haseeb-helper-run"           # in the command line, so a reused process number is never mistaken for our run
LIMIT = re.compile(r"hit your .{0,30}limit|usage limit|out of usage credits|rate.?limit", re.I)
SIGNIN = re.compile(r"not logged in|please run /login|invalid api key|authentication_error|oauth token|can.t use your Claude subscription|plan has ended|payment is past due", re.I)


def files() -> tuple[Path, Path, Path]:
    return hv.BASE / "helper.json", hv.BASE / "helper.log", hv.BASE / "task.md"


def load() -> dict:
    try:
        return json.loads(files()[0].read_text())
    except (FileNotFoundError, ValueError):
        return {}


def save(st: dict) -> None:
    f = files()[0]
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=1))
    os.replace(tmp, f)


def log(text: str) -> None:
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {text}"
    print(line)
    files()[1].parent.mkdir(parents=True, exist_ok=True)
    with open(files()[1], "a") as f:
        f.write(line + "\n")


def queue(*args: str) -> str:
    r = subprocess.run([sys.executable, str(REPO / "haseeb_videos.py"), *args], capture_output=True, text=True, cwd=REPO, timeout=900)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip()[-300:])
    return r.stdout


def alive(pid: int | None, started: float = 0) -> bool:
    """Our run is still going: that process exists, is not a zombie, and started when we started it (a reused number would not)."""
    if not pid:
        return False
    r = subprocess.run(["ps", "-o", "stat=,lstart=", "-p", str(pid)], capture_output=True, text=True, env={**os.environ, "LC_ALL": "C"})
    stat, _, when = r.stdout.strip().partition(" ")
    if not stat or stat.startswith("Z"):
        return False
    try:
        began = time.mktime(time.strptime(" ".join(when.split()), "%a %b %d %H:%M:%S %Y"))
    except ValueError:
        return False
    return not started or abs(began - started) < 10


def claude() -> str:
    from agent_kit.runner import find_agent
    return find_agent("claude") or ""


def signed_in(exe: str) -> bool:
    r = subprocess.run([exe, "auth", "status"], capture_output=True, text=True, timeout=60)
    try:
        return bool(json.loads(r.stdout).get("loggedIn"))
    except ValueError:
        return False


def command(exe: str) -> list[str]:
    """Same permission mode (auto) as the scheduled task it replaces. caffeinate keeps the Mac awake while the video is made."""
    return ["/usr/bin/caffeinate", "-i", "/bin/sh", "-c", 'exec "$@"', MARK, exe, "-p", files()[2].read_text(), "--model", "sonnet",
            "--permission-mode", "auto", "--mcp-config", str(REPO / ".mcp.json"), "--output-format", "stream-json", "--verbose"]


def launch(exe: str, run: dict, jid: str) -> None:
    out = hv.BASE / "runs" / f"{time.strftime('%Y%m%d_%H%M%S')}_{jid}.jsonl"
    out.parent.mkdir(exist_ok=True)
    env = {**os.environ, "BASH_MAX_TIMEOUT_MS": "7200000", "HASEEB_JOB": jid}
    with open(out, "w") as f:
        p = subprocess.Popen(command(exe), stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=REPO, env=env,
                             start_new_session=True)
    run.update(pid=p.pid, out=str(out), started=time.time())


def stop_reason(run: dict) -> bool:
    """True when the run's last words say a usage limit or sign-in stopped it, which is not the video's fault."""
    try:
        last = "\n".join(Path(run["out"]).read_text(errors="replace").splitlines()[-2:])
    except (OSError, KeyError):
        return False
    return bool(LIMIT.search(last) or SIGNIN.search(last))


def keep_drive_open() -> None:
    """Uploads, emails and new briefs all stop while the Google Drive app is closed, so open it again."""
    if subprocess.run(["pgrep", "-f", "Google Drive.app/Contents/MacOS/Google Drive"], capture_output=True).returncode == 1:
        subprocess.run(["open", "-g", "-a", "Google Drive"], capture_output=True)
        log("Google Drive was closed: opened it again")


def tree(roots: set[int], words: list[str]) -> set[int]:
    """The run's processes: everything under its Claude process, plus orphans (nohup, setsid) that name its job folder."""
    kids, found = {}, set(roots)
    for line in subprocess.run(["ps", "-A", "-o", "pid=,ppid=,command="], capture_output=True, text=True).stdout.splitlines():
        parts = line.split(None, 2)
        if len(parts) < 2:
            continue
        pid, ppid = int(parts[0]), int(parts[1])
        kids.setdefault(ppid, []).append(pid)
        if len(parts) == 3 and any(w in parts[2] for w in words):
            found.add(pid)
    todo = list(found)
    while todo:
        for k in kids.get(todo.pop(), []):
            if k not in found:
                found.add(k)
                todo.append(k)
    return found


def prioritise(st: dict, q: dict) -> None:
    """The oldest video gets the Mac's full power; the others run in the background (spare power, efficiency cores). Everything a
    background run starts later inherits it. When the oldest finishes, the next one is moved to the front."""
    live = sorted(((r["started"], jid, r) for jid, r in st.get("runs", {}).items()
                   if r.get("pid") and jid in q["jobs"] and alive(r["pid"], r.get("started", 0))), key=lambda x: x[0])
    for n, (_, jid, run) in enumerate(live):
        back = n > 0
        if not back and not run.get("bg"):
            continue                                     # front run that was never moved back: nothing to do
        name = Path(q["jobs"][jid]["dir"]).name
        for pid in tree({run["pid"]}, [name]):
            subprocess.run(["taskpolicy", "-b" if back else "-B", "-p", str(pid)], capture_output=True)
        if run.get("bg") != back:
            log(f"{q['jobs'][jid]['brief']}: {'spare power only' if back else 'full power now'}")
        run["bg"] = back


def tick() -> None:
    hv.BASE.mkdir(parents=True, exist_ok=True)
    with open(hv.BASE / "helper.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        if not os.environ.get("HASEEB_ROOT"):            # tests use a plain folder, not Drive
            keep_drive_open()
        for line in (queue("notify") + queue("status")).splitlines():
            if line.startswith(("EMAIL", "CLEANED", "NO_FOLDER")):
                log(line)
        st = load()
        runs = st.setdefault("runs", {})
        old = {k: st[k] for k in ("pid", "out", "started") if k in st}     # one-run state from before videos were made side by side
        for k in ("pid", "sha", "out", "started", "fails", "not_before"):
            st.pop(k, None)
        root = hv.find_root()
        exe = claude()
        ready = bool(exe) and signed_in(exe)             # asked before taking the queue's lock: it can take a few seconds
        if root:
            with open(hv.BASE / "lock", "w") as qlock:
                fcntl.flock(qlock, fcntl.LOCK_EX)
                q = hv.load()
                if old.get("pid"):
                    mine = [j for j, job in q["jobs"].items() if not job.get("env")]
                    if len(mine) == 1:
                        runs[mine[0]] = {**old, "brief": q["jobs"][mine[0]]["brief"]}
                fill(st, q, root, exe if ready else "")
                prioritise(st, q)
        save(st)


def fill(st: dict, q: dict, root: Path, exe: str) -> None:
    """Notice runs that ended, then start runs until PARALLEL videos are being made."""
    runs, jobs, now = st["runs"], q["jobs"], time.time()
    for jid, run in list(runs.items()):
        if run.get("pid") and alive(run["pid"], run.get("started", 0)):
            continue
        if jid not in jobs:
            if run.pop("pid", None):
                log(f"Video finished ({run.get('brief', jid)})")
            del runs[jid]
        elif run.pop("pid", None):
            outside = stop_reason(run)
            run["fails"] = 1 if outside else run.get("fails", 0) + 1
            run["not_before"] = now + min(RETRY_S * 2 ** (run["fails"] - 1), 6 * 3600)
            jobs[jid]["free_try"] = outside
            log(("Stopped by a usage limit or sign-in" if outside else "Claude stopped before the video was finished")
                + f" ({jobs[jid]['brief']}); next try after {time.strftime('%H:%M', time.localtime(run['not_before']))}")
    busy = sum(1 for r in runs.values() if r.get("pid"))
    for jid, job in jobs.items():                         # made by a run we did not start (the old hourly task)
        if jid not in runs:
            if now - hv.last_sign(job) < hv.STALE_S:
                busy += 1
            else:
                runs[jid] = {"brief": job["brief"]}
    slots = int(st.get("parallel", PARALLEL)) - busy
    if slots <= 0:
        hv.save(q)
        return
    if not exe:
        if now - st.get("told_signin", 0) > 6 * 3600 and (runs or hv.pick(root, q)):
            subprocess.run(["osascript", "-e", 'display notification "Claude needs you to sign in before it can make the next video." '
                            'with title "Haseeb videos"'], capture_output=True)
            st["told_signin"] = now
            log("a brief is waiting, but Claude is not signed in for the helper")
        hv.save(q)
        return
    for jid, run in list(runs.items()):                   # unfinished videos first
        if slots <= 0:
            break
        if run.get("pid") or now < run.get("not_before", 0):
            continue
        job = jobs[jid]
        if not job.get("free_try") and job["tries"] >= hv.MAX_TRIES:
            hv.close_with_note(root, q, job, "problem", f"The video stopped {hv.MAX_TRIES} times before it was finished.")
            log(f"Gave up on {job['brief']}: moved to problem/")
            del runs[jid]
            continue
        job["env"], job["shown"] = True, True
        launch(exe, run, jid)
        log(f"Claude started again for {job['brief']}")
        slots -= 1
    while slots > 0:
        got = hv.claim(root, q)
        if isinstance(got, str):
            if now - st.get("told_disk", 0) > 6 * 3600:
                log(got.replace("\n", " "))
                subprocess.run(["osascript", "-e", 'display notification "Not enough free disk space to make the next video." '
                                'with title "Haseeb videos"'], capture_output=True)
                st["told_disk"] = now
            break
        if not got:
            break
        jid = got["sha"][:8]
        runs[jid] = {"brief": got["brief"]}
        launch(exe, runs[jid], jid)
        log(f"Claude started for {got['brief']}")
        slots -= 1
    hv.save(q)


def safe_tick() -> None:
    """tick(), but a failure is remembered for "status", logged once, and shown on screen at most every 6 hours."""
    try:
        tick()
    except Exception as exc:
        text = (str(exc).strip().splitlines() or [repr(exc)])[-1][:200]
        st = load()
        old = st.get("error") or {}
        if old.get("text") != text:
            log("CHECK FAILED: " + text)
        told = old.get("told", 0)
        if time.time() - told > 6 * 3600:
            subprocess.run(["osascript", "-e", 'display notification "The helper could not check the inbox. Ask Claude to look at it." '
                            'with title "Haseeb videos"'], capture_output=True)
            told = time.time()
        st["error"] = {"text": text, "since": old.get("since") or time.time(), "told": told}
        save(st)
        raise
    st = load()
    if st.pop("error", None):
        save(st)
        log("Checks work again")


def plist() -> dict:
    path = "/opt/homebrew/bin:/opt/miniconda3/bin:" + str(Path.home() / ".local/bin") + ":/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
    err = str(hv.BASE / "helper_errors.log")
    return {"Label": LABEL, "ProgramArguments": [sys.executable, str(REPO / "haseeb_helper.py"), "tick"], "WorkingDirectory": str(REPO),
            "StartInterval": EVERY_S, "RunAtLoad": True, "AbandonProcessGroup": True,
            "MaterializeDatalessFiles": True,            # else macOS refuses to download online-only Drive files for us (Errno 11)
            "EnvironmentVariables": {"PATH": path},
            "StandardOutPath": "/dev/null", "StandardErrorPath": err}


def main(argv: list[str]) -> None:
    cmd = argv[0] if argv else "status"
    gui = f"gui/{os.getuid()}"
    if cmd == "tick":
        safe_tick()
    elif cmd == "on":
        if not files()[2].is_file():
            sys.exit(f"Missing {files()[2]}")
        PLIST.write_bytes(plistlib.dumps(plist()))
        subprocess.run(["launchctl", "bootout", f"{gui}/{LABEL}"], capture_output=True)
        subprocess.run(["launchctl", "bootstrap", gui, str(PLIST)], check=True)
        print("on: checks every 5 minutes")
    elif cmd == "off":
        subprocess.run(["launchctl", "bootout", f"{gui}/{LABEL}"], capture_output=True)
        PLIST.unlink(missing_ok=True)
        print("off (a video being made now keeps going)")
    elif cmd == "parallel":
        if len(argv) != 2 or not argv[1].isdigit() or not 1 <= int(argv[1]) <= 4:
            sys.exit("parallel N  (1 to 4)")
        st = load()
        st["parallel"] = int(argv[1])
        save(st)
        print(f"up to {argv[1]} videos at the same time")
    elif cmd == "status":
        st = load()
        on = subprocess.run(["launchctl", "print", f"{gui}/{LABEL}"], capture_output=True).returncode == 0
        print(f"Checks every 5 minutes: {'on' if on else 'off'}")
        if st.get("error"):
            print(f"NOT WORKING since {time.strftime('%H:%M', time.localtime(st['error']['since']))}: {st['error']['text']}")
        jobs = hv.load()["jobs"]
        runs = st.get("runs", {})
        print(f"Videos at the same time: up to {st.get('parallel', PARALLEL)}")
        for jid, job in jobs.items():
            run = runs.get(jid, {})
            word = ("Claude is making it now" if alive(run.get("pid"), run.get("started", 0)) else
                    f"waiting, next try {time.strftime('%H:%M', time.localtime(run['not_before']))}" if run.get("not_before", 0) > time.time()
                    else "made by another run")
            print(f"  {job['brief']}: {word}")
        if not jobs:
            print("  nothing is being made")
        root = hv.find_root()
        print(f"Briefs waiting in the inbox: {sum(p.suffix.lower() == '.md' for p in (root / 'inbox').iterdir()) if root else 'folder not found'}")
        if files()[1].is_file():
            print("Last events:\n  " + "\n  ".join(files()[1].read_text().splitlines()[-6:]))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
