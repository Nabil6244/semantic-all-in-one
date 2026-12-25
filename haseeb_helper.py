#!/usr/bin/env python3
"""Free helper for Haseeb's videos: macOS runs one "tick" every 5 minutes. A tick uses no AI. It emails Haseeb about uploaded videos,
deletes their files from this Mac, and looks in the inbox. Only when there is a brief to make does it start Claude, which runs the task
in out/haseeb_auto/task.md and stops when that one video is done.

    python3 haseeb_helper.py tick          one check (what macOS runs)
    python3 haseeb_helper.py status
    python3 haseeb_helper.py on | off      switch the 5-minute checks on or off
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
RETRY_S = 1800                       # after a run that ended without finishing; doubles each time, at most 6 hours
MARK = "haseeb-helper-run"           # in the command line, so a reused process number is never mistaken for our run
LIMIT = re.compile(r"hit your .{0,30}limit|usage limit|out of usage credits|rate.?limit", re.I)
SIGNIN = re.compile(r"not logged in|please run /login|invalid api key|authentication_error|oauth token", re.I)


def files() -> tuple[Path, Path, Path]:
    return hv.BASE / "helper.json", hv.BASE / "helper.log", hv.BASE / "task.md"


def load() -> dict:
    try:
        return json.loads(files()[0].read_text())
    except (FileNotFoundError, ValueError):
        return {}


def save(st: dict) -> None:
    f = files()[0]
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=1))
    os.replace(tmp, f)


def log(text: str) -> None:
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {text}"
    print(line)
    with open(files()[1], "a") as f:
        f.write(line + "\n")


def queue(*args: str) -> str:
    r = subprocess.run([sys.executable, str(REPO / "haseeb_videos.py"), *args], capture_output=True, text=True, cwd=REPO, timeout=900)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip()[-300:])
    return r.stdout


def alive(pid: int | None) -> bool:
    if not pid:
        return False
    r = subprocess.run(["ps", "-o", "stat=,command=", "-p", str(pid)], capture_output=True, text=True)
    return MARK in r.stdout and not r.stdout.strip().startswith("Z")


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
    return ["/usr/bin/caffeinate", "-i", "/bin/sh", "-c", 'exec "$@"', MARK, exe, "-p", files()[2].read_text(), "--model", "opus",
            "--permission-mode", "auto", "--mcp-config", str(REPO / ".mcp.json"), "--output-format", "stream-json", "--verbose"]


def start(st: dict) -> None:
    exe = claude()
    if not exe or not signed_in(exe):
        if time.time() - st.get("told_signin", 0) > 6 * 3600:
            subprocess.run(["osascript", "-e", 'display notification "Claude needs you to sign in before it can make the next video." '
                            'with title "Haseeb videos"'], capture_output=True)
            st["told_signin"] = time.time()
        log("a brief is waiting, but Claude is not signed in for the helper")
        return
    out = hv.BASE / "runs" / f"{time.strftime('%Y%m%d_%H%M%S')}.jsonl"
    out.parent.mkdir(exist_ok=True)
    env = {**os.environ, "BASH_MAX_TIMEOUT_MS": "7200000"}
    with open(out, "w") as f:
        p = subprocess.Popen(command(exe), stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=REPO, env=env,
                             start_new_session=True)
    st.update(pid=p.pid, out=str(out), started=time.time())
    log(f"Claude started for a brief (run {out.stem})")


def current() -> tuple[str, bool]:
    """(id of the brief that is being made or is next, is it already being made). Takes nothing."""
    root = hv.find_root()
    with open(hv.BASE / "lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        q = hv.load()
        if q["job"]:
            return q["job"]["sha"], True
        found = hv.pick(root, q) if root else None
    return (found[2], False) if isinstance(found, tuple) else ("", False)


def ended(st: dict) -> None:
    """Our Claude run is over. If its brief is still there, hand it back; a usage limit or sign-in does not count as a failed try."""
    st.pop("pid", None)
    sha, making = current()
    if not making and sha != st.get("sha"):
        st["fails"], st["not_before"] = 0, 0
        log("Claude run finished")
        return
    try:
        last = "\n".join(Path(st["out"]).read_text(errors="replace").splitlines()[-2:])
    except OSError:
        last = ""
    outside = bool(LIMIT.search(last) or SIGNIN.search(last))
    st["fails"] = 1 if outside else st.get("fails", 0) + 1
    st["not_before"] = time.time() + min(RETRY_S * 2 ** (st["fails"] - 1), 6 * 3600)
    with open(hv.BASE / "lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        q = hv.load()
        if q["job"]:
            q["job"].update(agent_dead=True, free_try=outside)
            hv.save(q)
    log(("Stopped by a usage limit or sign-in" if outside else "Claude stopped before the video was finished")
        + f"; next try after {time.strftime('%H:%M', time.localtime(st['not_before']))}")


def tick() -> None:
    hv.BASE.mkdir(parents=True, exist_ok=True)
    with open(hv.BASE / "helper.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        for line in (queue("notify") + queue("status")).splitlines():
            if line.startswith(("EMAIL", "CLEANED", "NO_FOLDER")):
                log(line)
        st = load()
        if st.get("pid"):
            if alive(st["pid"]):
                return
            ended(st)
            save(st)
        if time.time() < st.get("not_before", 0):
            return
        state = queue("pending").split("\n", 1)
        if state[0] == "LOW_DISK" and time.time() - st.get("told_disk", 0) > 6 * 3600:
            log("LOW_DISK " + state[1].strip())
            subprocess.run(["osascript", "-e", 'display notification "Not enough free disk space to make the next video." '
                            'with title "Haseeb videos"'], capture_output=True)
            st["told_disk"] = time.time()
        if state[0].strip() == "WORK":
            job = hv.load()["job"]
            if job and not job.get("agent_dead") and time.time() - hv.last_sign(job) < hv.STALE_S:
                return                                  # another run (the old hourly task) is making it
            st["sha"] = current()[0]
            start(st)
        save(st)


def plist() -> dict:
    path = "/opt/homebrew/bin:/opt/miniconda3/bin:" + str(Path.home() / ".local/bin") + ":/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
    err = str(hv.BASE / "helper_errors.log")
    return {"Label": LABEL, "ProgramArguments": [sys.executable, str(REPO / "haseeb_helper.py"), "tick"], "WorkingDirectory": str(REPO),
            "StartInterval": EVERY_S, "RunAtLoad": True, "AbandonProcessGroup": True, "EnvironmentVariables": {"PATH": path},
            "StandardOutPath": "/dev/null", "StandardErrorPath": err}


def main(argv: list[str]) -> None:
    cmd = argv[0] if argv else "status"
    gui = f"gui/{os.getuid()}"
    if cmd == "tick":
        tick()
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
    elif cmd == "status":
        st = load()
        on = subprocess.run(["launchctl", "print", f"{gui}/{LABEL}"], capture_output=True).returncode == 0
        print(f"Checks every 5 minutes: {'on' if on else 'off'}\nClaude is making a video: {'yes' if alive(st.get('pid')) else 'no'}")
        if st.get("not_before", 0) > time.time():
            print("Next try: " + time.strftime("%H:%M", time.localtime(st["not_before"])))
        if files()[1].is_file():
            print("Last events:\n  " + "\n  ".join(files()[1].read_text().splitlines()[-6:]))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
