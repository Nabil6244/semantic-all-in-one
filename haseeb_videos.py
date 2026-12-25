#!/usr/bin/env python3
"""Queue for the briefs Haseeb drops in a shared Google Drive folder. The hourly Claude task makes the videos; this script only keeps
the queue honest: one brief at a time, never the same brief twice, and nothing half-made reaches the shared folder.

Shared folder "Haseeb Videos" (Google Drive):
    inbox/    Haseeb drops .md briefs here       working/  the brief being made now
    done/     finished videos                    made/     briefs whose video is finished
    waiting/  needs the owner's OK (credits)     problem/  failed, with a note saying why

After a video is delivered, every later check asks macOS whether Google Drive has finished uploading it. Only then are its files on this
Mac deleted (video, clips, voice, sources); small scripts and plans stay, so the next episode can reuse them.

Haseeb gets one email (from this Mac's Mail app) for each new video in done/, also only after the upload has finished.

While review is on, finished videos go to ~/Downloads/Haseeb Review (only on this Mac); drag them to done/ to send them.

    python3 haseeb_videos.py status
    python3 haseeb_videos.py next                          a line: NO_FOLDER | EMPTY | BUSY | LOW_DISK | START | RESUME
    python3 haseeb_videos.py pending                       WORK | NONE | LOW_DISK | NO_FOLDER, without taking a brief (free helper)
    python3 haseeb_videos.py beat                          "still working"
    python3 haseeb_videos.py finish VIDEO.mp4 [extra files]
    python3 haseeb_videos.py problem "why it failed"
    python3 haseeb_videos.py hold "what needs the OK"
    python3 haseeb_videos.py allow "brief.md"              owner's OK: back to the inbox, Flow video credits allowed
    python3 haseeb_videos.py notify                        email about uploaded videos not announced yet (next does this too)
    python3 haseeb_videos.py email ADDRESS|off             who gets the email (kept in the local state, never in the code)
    python3 haseeb_videos.py review on|off
    python3 haseeb_videos.py credits on|off                on: every brief may use Flow video credits, no asking
"""
from __future__ import annotations

import fcntl
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

NAME = "Haseeb Videos"
FOLDERS = ("inbox", "working", "waiting", "problem", "done", "made")
BASE = Path(os.environ.get("HASEEB_BASE") or Path(__file__).resolve().parent / "out" / "haseeb_auto")
REVIEW = Path(os.environ.get("HASEEB_REVIEW") or Path.home() / "Downloads" / "Haseeb Review")
MIN_FREE_GB = 20
SETTLE_S = int(os.environ.get("HASEEB_SETTLE", 120))          # a brief still being synced is left for the next check
STALE_S = 3 * 3600      # no sign of life for this long: the run died, pick the job up again
MAX_TRIES = 2
KEEP = {".py", ".js", ".mjs", ".json", ".md", ".txt", ".csv", ".html", ".css", ".sh"}    # kept after clean-up when under 1 MB
FLOW_RULE = ("Make only the Flow video clips this brief needs. Reuse clips already made, check one sample clip before a batch, never remake "
             "a good clip, never stop a batch once it is sent. If credits run out, finish with pictures and footage and say so.")


def find_root() -> Path | None:
    if os.environ.get("HASEEB_ROOT"):
        p = Path(os.environ["HASEEB_ROOT"])
        return p if p.is_dir() else None
    home = str(Path.home())
    for pattern in (f"{home}/Library/CloudStorage/GoogleDrive-*/*/{NAME}", f"{home}/My Drive*/{NAME}", f"{home}/Google Drive*/{NAME}",
                    f"{home}/Google Drive*/*/{NAME}"):
        for hit in sorted(glob.glob(pattern)):
            if os.path.isdir(hit):
                return Path(hit)
    return None


def load() -> dict:
    try:
        return json.loads((BASE / "state.json").read_text())
    except FileNotFoundError:
        return {"job": None, "done": {}, "credits_ok": [], "review": True}


def save(st: dict) -> None:
    tmp = BASE / "state.json.tmp"
    tmp.write_text(json.dumps(st, indent=1, ensure_ascii=False))
    os.replace(tmp, BASE / "state.json")


def free_name(folder: Path, name: str) -> Path:
    p, n = folder / name, 2
    while p.exists():
        p = folder / f"{Path(name).stem} ({n}){Path(name).suffix}"
        n += 1
    return p


def deliver(src: Path, folder: Path) -> Path:
    """Copy under a temporary name first, so nobody opens a half-copied video."""
    folder.mkdir(parents=True, exist_ok=True)
    out = free_name(folder, src.name)
    part = folder / f".{out.name}.part"
    shutil.copyfile(src, part)
    os.replace(part, out)
    return out


def uploaded(p: Path, size: int) -> bool:
    """True only when Drive has given the file a cloud id and macOS reports the upload as finished."""
    try:
        if p.stat().st_size != size:
            return False
        cloud_id = subprocess.run(["xattr", "-p", "com.google.drivefs.item-id#S", str(p)], capture_output=True, text=True, timeout=20)
        state = subprocess.run(["fileproviderctl", "evaluate", str(p)], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return cloud_id.returncode == 0 and bool(cloud_id.stdout.strip()) and "isUploaded = 1" in state.stdout


EVICT_JS = """ObjC.import("Foundation"); function run(a) {
  return $.NSFileManager.defaultManager.evictUbiquitousItemAtURLError($.NSURL.fileURLWithPath(a[0]), Ref()) ? "ok" : "failed"; }"""


def drop_local_copy(p: Path) -> None:
    """Free Drive's own cached copy on this Mac; the file stays in Google Drive."""
    try:
        subprocess.run(["osascript", "-l", "JavaScript", "-e", EVICT_JS, str(p)], capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        pass


MAIL_JS = """function run(a) {
  const m = Application("Mail");
  const msg = m.OutgoingMessage({subject: a[1], content: a[2], visible: false});
  m.outgoingMessages.push(msg);
  msg.toRecipients.push(m.Recipient({address: a[0]}));
  if (!msg.send()) throw new Error("Mail did not send it");
  return "sent"; }"""


def cloud_link(p: Path) -> str:
    r = subprocess.run(["xattr", "-p", "com.google.drivefs.item-id#S", str(p)], capture_output=True, text=True)
    return f"https://drive.google.com/file/d/{r.stdout.replace(chr(0), '').strip()}/view"


def send_mail(to: str, subject: str, body: str) -> bool:
    try:
        r = subprocess.run(["osascript", "-l", "JavaScript", "-e", MAIL_JS, to, subject, body], capture_output=True, text=True, timeout=90)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0 and "sent" in r.stdout


def notify(root: Path, st: dict) -> None:
    """One email for the videos in done/ that Drive has finished uploading and Haseeb has not been told about."""
    if not st.get("email"):
        return
    told = st.setdefault("notified", [])
    fresh = [p for p in sorted((root / "done").iterdir()) if p.suffix.lower() == ".mp4" and not p.name.startswith(".")
             and p.name not in told and uploaded(p, p.stat().st_size)]
    if not fresh:
        return
    subject = f"Your video is ready: {fresh[0].stem}" if len(fresh) == 1 else f"{len(fresh)} videos are ready"
    body = ('Hi Haseeb,\n\nReady in the "done" folder:\n\n' + "\n\n".join(f"{p.stem}\n{cloud_link(p)}" for p in fresh)
            + "\n\nPlease download and leave the original in the folder.\nIf there is a music credits file next to a video, paste that text "
              "into its YouTube description.\n")
    if send_mail(st["email"], subject, body):
        told.extend(p.name for p in fresh)
        save(st)
        print("EMAILED Haseeb: " + ", ".join(p.stem for p in fresh))
    else:
        print("EMAIL FAILED, will try again at the next check")


def clean_uploaded(st: dict) -> None:
    left = []
    for item in st.get("to_clean", []):
        job = Path(item["dir"])
        if job.is_symlink() or job.resolve().parent != (BASE / "jobs").resolve():
            continue                                             # never touch anything but this script's own job folders
        if not all(uploaded(Path(f), size) for f, size in item["files"]):
            left.append(item)
            continue
        for d, dirs, files in os.walk(job, topdown=False):
            for f in files:
                q = Path(d) / f
                if q.is_symlink() or q.suffix.lower() not in KEEP or q.stat().st_size > 1_000_000:
                    q.unlink()
            for name in dirs:
                q = Path(d) / name
                if q.is_symlink():
                    q.unlink()
                elif not any(q.iterdir()):
                    q.rmdir()
        for f, _ in item["files"]:
            drop_local_copy(Path(f))
        print(f"CLEANED {job.name}: uploaded to Drive, files on this Mac deleted")
    st["to_clean"] = left
    save(st)


def last_sign(job: dict) -> float:
    newest = job["beat"]
    for d, _, files in os.walk(job["dir"]):
        for f in files:
            try:
                newest = max(newest, os.lstat(os.path.join(d, f)).st_mtime)
            except OSError:
                pass
    return newest


def move_brief(root: Path, job: dict, folder: str) -> Path:
    out = free_name(root / folder, job["brief"])
    here = root / "working" / job["working_name"]
    if not here.exists():
        here = root / "inbox" / job["brief"]     # the run died between saving the state and moving the brief
    if here.exists():
        shutil.move(str(here), str(out))
    else:
        shutil.copyfile(Path(job["dir"]) / "brief.md", out)
    return out


def close_with_note(root: Path, st: dict, folder: str, why: str) -> None:
    out = move_brief(root, st["job"], folder)
    out.with_name(out.stem + " - NOTE.txt").write_text(why.strip() + "\n")
    st["job"] = None
    save(st)


def show(word: str, job: dict) -> None:
    print(word)
    print(json.dumps({"brief": str(Path(job["dir"]) / "brief.md"), "job_dir": job["dir"], "temp_dir": job["dir"] + "/tmp",
                      "original_name": job["brief"], "try": job["tries"], "flow_video_credits_ok": job["credits_ok"],
                      "flow_rule": FLOW_RULE if job["credits_ok"] else "No Flow video clips."}, indent=1))


def pick(root: Path, st: dict):
    """The oldest settled brief as (path, bytes, sha), a LOW_DISK message, or None. Briefs made before go to problem/."""
    waiting = []
    for p in (root / "inbox").iterdir():
        if p.is_file() and p.suffix.lower() == ".md" and not p.name.startswith("."):
            s = p.stat()
            if s.st_size and time.time() - max(s.st_mtime, s.st_ctime) >= SETTLE_S:
                waiting.append((s.st_mtime, p))
    for _, p in sorted(waiting):
        data = p.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        if sha in st["done"]:
            out = free_name(root / "problem", p.name)
            shutil.move(str(p), str(out))
            out.with_name(out.stem + " - NOTE.txt").write_text(f"This brief was already made: {st['done'][sha]['video']}\n")
            continue
        free = shutil.disk_usage(BASE).free / 1e9
        if free < MIN_FREE_GB:
            return f"LOW_DISK\n{free:.0f} GB free, {MIN_FREE_GB} GB needed; {p.name} is still in the inbox"
        return p, data, sha
    return None


def cmd_next(root: Path, st: dict) -> None:
    job = st["job"]
    if job:
        quiet = time.time() - last_sign(job)
        dead = job.pop("agent_dead", False)              # set by haseeb_helper.py when its Claude run has ended
        if quiet < STALE_S and not dead:
            print(f"BUSY\n{job['brief']} is being made (last sign of life {quiet / 60:.0f} min ago)")
            return
        free_try = job.pop("free_try", False)            # stopped by a usage limit or sign-in: not the video's fault
        if free_try or job["tries"] < MAX_TRIES:
            job["tries"] += 0 if free_try else 1
            job["beat"] = time.time()
            save(st)
            show("RESUME", job)
            return
        close_with_note(root, st, "problem", f"The video stopped {MAX_TRIES} times before it was finished.")
    picked = pick(root, st)
    if isinstance(picked, str):
        print(picked)
        return
    if picked:
        p, data, sha = picked
        slug = re.sub(r"[^a-z0-9]+", "_", p.stem.lower()).strip("_")[:50] or "brief"
        jobdir = BASE / "jobs" / f"{slug}_{sha[:8]}"
        (jobdir / "tmp").mkdir(parents=True, exist_ok=True)
        (jobdir / "brief.md").write_bytes(data)
        target = free_name(root / "working", p.name)
        st["job"] = {"brief": p.name, "working_name": target.name, "sha": sha, "dir": str(jobdir), "tries": 1, "beat": time.time(),
                     "credits_ok": bool(st.get("credits_all")) or sha in st["credits_ok"]}
        save(st)
        shutil.move(str(p), str(target))
        show("START", st["job"])
        return
    print("EMPTY")


def check_video(p: Path) -> None:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type:format=duration", "-of", "json", str(p)],
                       capture_output=True, text=True)
    info = json.loads(r.stdout or "{}") if r.returncode == 0 else {}
    kinds = {s.get("codec_type") for s in info.get("streams", [])}
    if not {"video", "audio"} <= kinds or float(info.get("format", {}).get("duration", 0)) < 5:
        sys.exit(f"Not delivered: {p} is not a complete video with sound. {r.stderr.strip()}")


def cmd_finish(root: Path, st: dict, files: list[str]) -> None:
    job = st["job"]
    paths = [Path(f).resolve() for f in files]
    if not paths or paths[0].suffix.lower() != ".mp4":
        sys.exit("finish needs the finished .mp4 first")
    for p in paths:
        if not p.is_file():
            sys.exit(f"Missing file: {p}")
    check_video(paths[0])
    folder = REVIEW if st["review"] else root / "done"
    sent = [deliver(p, folder) for p in paths]
    move_brief(root, job, "made")
    st["done"][job["sha"]] = {"brief": job["brief"], "video": sent[0].name, "at": time.strftime("%Y-%m-%d %H:%M")}
    if not st["review"]:
        st.setdefault("to_clean", []).append({"dir": job["dir"], "files": [[str(p), p.stat().st_size] for p in sent]})
    st["job"] = None
    save(st)
    tmp = Path(job["dir"]) / "tmp"           # only this job's own rebuildable files
    if tmp.is_dir() and not tmp.is_symlink():
        shutil.rmtree(tmp)
    print("REVIEW" if st["review"] else "DONE")
    print("\n".join(map(str, sent)))


def cmd_allow(root: Path, st: dict, name: str) -> None:
    p = root / "waiting" / Path(name).name
    if not p.is_file():
        sys.exit(f"Not in waiting: {name}")
    sha = hashlib.sha256(p.read_bytes()).hexdigest()
    if sha not in st["credits_ok"]:
        st["credits_ok"].append(sha)
    save(st)
    p.with_name(p.stem + " - NOTE.txt").unlink(missing_ok=True)
    print(f"Back in the inbox: {shutil.move(str(p), str(free_name(root / 'inbox', p.name)))}")


def main(argv: list[str]) -> None:
    cmd, args = (argv[0] if argv else "status"), argv[1:]
    if cmd not in ("status", "next", "beat", "finish", "problem", "hold", "allow", "review", "credits", "notify", "email", "pending"):
        sys.exit(__doc__)
    BASE.mkdir(parents=True, exist_ok=True)
    with open(BASE / "lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        st = load()
        if cmd == "email":
            if len(args) != 1 or (args[0] != "off" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", args[0])):
                sys.exit("email ADDRESS|off")
            st["email"] = "" if args[0] == "off" else args[0]
            save(st)
            print("email " + ("off" if args[0] == "off" else "on"))
            return
        if cmd in ("review", "credits"):
            if args not in (["on"], ["off"]):
                sys.exit(f"{cmd} on|off")
            st["review" if cmd == "review" else "credits_all"] = args == ["on"]
            save(st)
            print(f"{cmd} {args[0]}")
            return
        if cmd in ("beat", "finish", "problem", "hold") and not st["job"]:
            sys.exit("No video is being made")
        if cmd == "beat":
            st["job"]["beat"] = time.time()
            save(st)
            print("ok")
            return
        root = find_root()
        if not root:
            print(f'NO_FOLDER\nNo "{NAME}" folder in Google Drive on this Mac')
            return
        for f in FOLDERS:
            (root / f).mkdir(exist_ok=True)
        if cmd == "pending":
            found = "WORK" if st["job"] else pick(root, st)
            print(found if isinstance(found, str) else "WORK" if found else "NONE")
            return
        if cmd in ("next", "notify"):
            notify(root, st)
            if cmd == "notify":
                return
        if cmd in ("next", "status"):
            clean_uploaded(st)
        if cmd == "next":
            cmd_next(root, st)
        elif cmd == "finish":
            cmd_finish(root, st, args)
        elif cmd in ("problem", "hold"):
            if not args:
                sys.exit("Say why")
            close_with_note(root, st, "problem" if cmd == "problem" else "waiting", " ".join(args))
            print("ok")
        elif cmd == "allow":
            if not args:
                sys.exit("Which brief?")
            cmd_allow(root, st, args[0])
        else:
            print(f"Folder: {root}\nReview first: {'on' if st['review'] else 'off'}\nFlow credits for every brief: "
                  f"{'on' if st.get('credits_all') else 'off'}\nEmail to Haseeb: {'on' if st.get('email') else 'off'}\nWaiting for upload before deleting from this Mac: {len(st.get('to_clean', []))}\nNow making: {(st['job'] or {}).get('brief', 'nothing')}")
            for f in ("inbox", "waiting", "problem", "done"):
                print(f"{f}: {sum(1 for p in (root / f).iterdir() if not p.name.startswith('.') and not p.name.endswith('NOTE.txt'))}")


if __name__ == "__main__":
    main(sys.argv[1:])
