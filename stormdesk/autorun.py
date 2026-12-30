"""Storm Desk autopilot: one run = pick the hottest weather story -> hunt its footage -> Claude writes story.json -> render -> queue
the upload. Every step is plain code except the script, which is ONE Claude call per video (no tools, a short fact sheet, not the
raw pages), so Claude credit stays small.

    python -m stormdesk.autorun once            one full run (what the timer calls)
    python -m stormdesk.autorun once --dry      pick + hunt + fact sheet only (no Claude, no render)
    python -m stormdesk.autorun install [--every-min 120]   write + load the macOS timer (LaunchAgent)
    python -m stormdesk.autorun uninstall
    python -m stormdesk.autorun status          last runs

Settings: ~/Downloads/Storm Desk/_autopilot/config.json (created with defaults on first run):
    channel        uploader channel name (upload_videos.py); empty = leave the video in ~/Downloads/Storm Desk
    claude_model   "sonnet" (cheaper) or "opus"
    claude_bin     path to the claude CLI; empty = the newest one the Claude app installed
    words_min/max  script length for a story with plenty of footage
Log: ~/Downloads/Storm Desk/_autopilot/runs.log
"""

from __future__ import annotations

import glob
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from . import autopick

REPO = Path(__file__).resolve().parent.parent
AUTO = Path.home() / "Downloads/Storm Desk/_autopilot"     # kept outside out/ so other projects cannot wipe it
CONFIG = AUTO / "config.json"
LOG = AUTO / "runs.log"
LOCK = AUTO / "run.lock"
PY = sys.executable
LABEL = "com.videogenerator.stormdesk"
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
DEFAULTS = {"channel": "", "claude_model": "sonnet", "claude_bin": "", "words_min": 1300, "words_max": 1600,
            "words_min_short": 1200, "words_max_short": 1450, "notify": True}


def log(msg: str) -> None:
    AUTO.mkdir(parents=True, exist_ok=True)
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    print(line, flush=True)
    with LOG.open("a") as f:
        f.write(line + "\n")


def config() -> dict:
    AUTO.mkdir(parents=True, exist_ok=True)
    try:
        cfg = {**DEFAULTS, **json.loads(CONFIG.read_text())}
    except (OSError, ValueError):
        cfg = dict(DEFAULTS)
        CONFIG.write_text(json.dumps(cfg, indent=1))
    return cfg


def notify(cfg: dict, text: str) -> None:
    if cfg.get("notify"):
        subprocess.run(["osascript", "-e", f'display notification {json.dumps(text)} with title "Storm Desk"'], capture_output=True)


# ---------------------------------------------------------------- fact sheet

NUM = re.compile(r"\d")
JUNK = re.compile(r"cookie|subscribe|newsletter|sign up|create a website account|all rights reserved|advertis|download our app|"
                  r"click here|terms of (use|service)|privacy policy|follow us|share this", re.I)


def fact_sheet(event: dict, manifest: dict, cfg: dict) -> str:
    """Everything Claude needs, short: the event, the material on hand, and only the sentences that carry facts."""
    footage_s = round(sum(c.get("dur", 0) for c in manifest.get("clips", [])), 1)
    rich = footage_s >= 240 and len(manifest.get("articles", [])) >= 3
    wmin, wmax = (cfg["words_min"], cfg["words_max"]) if rich else (cfg["words_min_short"], cfg.get("words_max_short", 1200))
    a = event.get("auto", {})
    out = [f"# Event: {event['headline']}",
           f"State: {event['state']}   Main place: {event['place']}   Event date: {event['event_date']}   Today: {datetime.now():%Y-%m-%d}",
           f"Story type: {a.get('family')}   Title word: {a.get('title_word')}   NWS alerts in force: {a.get('alerts') or 'none'}"]
    if a.get("famous"):
        out.append(f"FAMOUS PLACE in the headlines: {', '.join(a['famous'])}. Put it in the title before the dash and in line 1.")
    if a.get("rival"):
        out.append("A LEADING WEATHER CHANNEL already posted on this story: " + " | ".join(a["rival"]) +
                   ". Do NOT copy their title or wording. Find the angle they missed or the newer fact, and make our title sharper.")
    if a.get("followup"):
        out.append(f"FOLLOW-UP #{a['followup']}: earlier videos covered this story. Lead with what is NEW since then (see newest headlines); "
                   "the title names the NEW development as a new event, the way the leading channels do: "
                   "SEDONA ORDERED TO EVACUATE -> next day SEDONA RESIDENTS AIRLIFTED OFF ROOFTOPS — Oak Creek Smashes 1993 Record; "
                   "I-80 TUNNEL CAVES IN -> NEVADA DECLARES EMERGENCY AT I-80 TUNNEL -> NEVADA I-80 STILL CLOSED — 14 Vehicles Burned. "
                   "Never the old title again; (Latest Updates) may end it but is never the only change. Line 1 is the new fact; recap the old facts in 3 to 5 lines later.")
    else:
        out.append("First video on this story.")
    out += [f"Length: {wmin} to {wmax} words.",
            f"Material: {len(manifest.get('clips', []))} clips ({footage_s} s of event footage), {len(manifest.get('photos', []))} photos, "
            f"{len(manifest.get('articles', []))} article screenshots.",
            ("THIN FOOTAGE: under 2 minutes of clips, so up to 8 full-screen graphics are allowed." if footage_s < 120 else
             "Footage is enough: about 90 % footage, 3 to 5 full-screen graphics, facts in the lower thirds (subs)."), "",
            "## Articles (index = manifest.articles index, for show=article)"]
    seen = set()
    words = 0
    for i, art in enumerate(manifest.get("articles", [])):
        out.append(f"\n### [{i}] {art.get('outlet')} — {art.get('title')} ({(art.get('published') or '')[:16]})")
        for p in art.get("paras", []):
            p = re.sub(r"\s+", " ", p).strip()
            k = p.lower()[:80]
            if k in seen or JUNK.search(p) or len(p) < 50:
                continue
            if not (NUM.search(p) or '"' in p or "“" in p or "said" in p.lower()):
                continue
            seen.add(k)
            out.append(f"- {p}")
            words += len(p.split())
            if words > 3500:
                break
        if words > 3500:
            break
    out += ["", "## Newest headlines (for the ticker and what is new)"] + [f"- {h}" for h in a.get("headlines", [])[:20]]
    return "\n".join(out)


# ---------------------------------------------------------------- Claude: one call, no tools

def claude_bin(cfg: dict) -> str:
    if cfg.get("claude_bin"):
        return cfg["claude_bin"]
    found = sorted(glob.glob(str(Path.home() / "Library/Application Support/Claude/claude-code/*/*/claude.app/Contents/MacOS/claude")),
                   key=os.path.getmtime)
    if found:
        return found[-1]
    return "claude"


REQUIRED = ("slug", "title", "headline", "place", "lines")


def check_story(s: dict, slug: str) -> List[str]:
    errs = [f"missing {k}" for k in REQUIRED if not s.get(k)]
    lines = s.get("lines") or []
    for i, l in enumerate(lines):
        if not isinstance(l, dict) or not str(l.get("text", "")).strip() or not l.get("show"):
            errs.append(f"line {i} needs text and show")
    if s.get("slug") and s["slug"] != slug:
        s["slug"] = slug
    return errs


def write_story(cfg: dict, folder: Path, sheet: str) -> Optional[Path]:
    prompt_rules = (REPO / "stormdesk" / "story_prompt.md").read_text()
    slug = folder.name
    ask = (f"{prompt_rules}\n\n---\n\n{sheet}\n\n---\n\nWrite the story.json for this event now. slug must be \"{slug}\". "
           "Include \"description\" and \"tags\" as the rules say. Follow the script structure in order (hook with a picture, "
           "teaser by line 5 with its payoff later, time anchor, re-hooks, ending with question + subscribe line). "
           "Reply with the JSON object only, no other text.")
    (folder / "claude_prompt.txt").write_text(ask)
    err = ""
    for attempt in range(2):
        msg = ask if not err else ask + f"\n\nYour last answer was not usable: {err}. Reply with the corrected JSON only."
        try:
            r = subprocess.run([claude_bin(cfg), "-p", "--model", cfg["claude_model"], "--tools", "", "--strict-mcp-config",
                                "--disable-slash-commands", "--no-session-persistence", "--output-format", "text"],
                               input=msg, capture_output=True, text=True, timeout=900, cwd=str(folder))
        except (OSError, subprocess.TimeoutExpired) as e:
            log(f"  claude: could not run ({e})")
            return None
        text = r.stdout.strip()
        (folder / f"claude_reply{attempt}.txt").write_text(text + ("\n\nSTDERR:\n" + r.stderr if r.stderr else ""))
        if r.returncode != 0:
            log(f"  claude: exit {r.returncode}: {(r.stderr or text)[:300]}")
            return None
        try:
            story = json.loads(text[text.index("{"): text.rindex("}") + 1])
        except ValueError as e:
            err = f"not valid JSON ({e})"
            continue
        fix_title(story)                       # free: swaps in a backup title, never a second Claude call
        errs = check_story(story, slug)
        if errs:
            err = "; ".join(errs[:5])
            continue
        p = folder / "story.json"
        p.write_text(json.dumps(story, indent=1, ensure_ascii=False))
        log(f"  story: {len(story['lines'])} lines, {sum(len(l['text'].split()) for l in story['lines'])} words — {story['title']}")
        return p
    log(f"  claude: gave up ({err})")
    return None


# ---------------------------------------------------------------- upload

CHANNEL = ""    # set by batch(): which channel this video goes to (config "channels" alternates)
QUEUED = 0      # uploads queued by THIS process (the batch counts these, not log lines)


def queue_upload(cfg: dict, video: Path, story: dict, thumb: Optional[Path] = None, publish_utc: str = "") -> None:
    global QUEUED
    QUEUED += 1
    ch = CHANNEL or cfg.get("channel")
    if not ch:
        log(f"  upload: no channel set in {CONFIG} — video left in {video.parent}")
        return
    cfg = {**cfg, "channel": ch}
    cmd = [PY, str(REPO / "upload_videos.py"), "enqueue", ch, str(video), "--title", story["title"][:100],
           "--description", story.get("description", ""), "--tags", ",".join(story.get("tags", []))[:480]]
    if thumb:
        cmd += ["--thumbnail", str(thumb)]
    if publish_utc:
        cmd += ["--publish-at", publish_utc]     # the channel clock is UTC
        log(f"  upload: goes public {publish_utc} UTC")
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600, cwd=str(REPO))
    log(f"  upload: {'queued for ' + cfg['channel'] if r.returncode == 0 else 'FAILED ' + (r.stderr or r.stdout)[-300:]}")


# ---------------------------------------------------------------- strict titles: no alert or forecast titles

BANNED_TITLE = re.compile(r"\b(ALERTS?|WARNINGS?|WATCH(ES)?|ADVISORY|FORECASTS?|BRACES?|BRACING|COULD|MAY|MIGHT|EXPECTED|POSSIBLE|"
                          r"THREATS?|THREATENS?|THREATENING|LOOMS?|ON TRACK|AT RISK|PREPARES?|PREPARING)\b", re.I)


def title_ok(t: str) -> bool:
    head = t.split("—")[0]
    return bool(t) and len(t) <= 100 and not BANNED_TITLE.search(head) and \
        not re.search(r"\b(could|may|might|expected|possible)\b", t, re.I)


def fix_title(story: dict) -> None:
    t = story.get("title", "")
    if title_ok(t):
        return
    for alt in story.get("title_alts") or []:
        if title_ok(alt):
            log(f"  title: '{t}' broke the title rules, using '{alt}'")
            story["title"] = alt
            return
    # last resort: drop the forecast part after the dash, keep the event
    log(f"  title: '{t}' broke the title rules and no backup passed; kept, check it")


# ---------------------------------------------------------------- description like the leading channels

def _ts(sec: float) -> str:
    sec = int(sec)
    return f"{sec // 60:02d}:{sec % 60:02d}"


def package_description(story: dict, folder: Path, manifest: dict) -> str:
    """Story paragraphs + CHAPTERS (real times from the render) + SOURCES + hashtags + footage credits."""
    out = [story.get("description", "").strip()]
    try:
        times = json.loads((folder / "_build" / "line_times.json").read_text())
    except (OSError, ValueError):
        times = []
    ch, last = [], -99.0
    for i, t in enumerate(times):
        name = (t.get("chapter") or "").strip()
        if i == 0 and not name:
            name = story.get("title_short") or story.get("headline") or "The latest"
        if name and t["start"] - last >= 12:           # YouTube needs 10 s+ per chapter
            ch.append((0.0 if not ch else t["start"], name))
            last = t["start"]
    if len(ch) >= 3:
        out.append("CHAPTERS\n" + "\n".join(f"{_ts(a)} — {n}" for a, n in ch))
    src = story.get("sources") or []
    if src:
        out.append("SOURCES\n" + "\n".join(src[:10]))
    tags = [h if h.startswith("#") else "#" + re.sub(r"[^A-Za-z0-9]", "", h) for h in story.get("hashtags", [])][:6]
    if tags:
        out.append(" ".join(t for t in tags if len(t) > 1))
    credits = []
    for c in manifest.get("clips", []) + manifest.get("photos", []):
        cr = (c.get("credit") or "").strip()
        if cr and cr not in credits:
            credits.append(cr)
    if credits:
        out.append("Footage credits: " + ", ".join(credits[:30]))
    return "\n\n".join(x for x in out if x)[:4900]


# ---------------------------------------------------------------- one run

def once(dry: bool = False, publish_utc: str = "") -> int:
    cfg = config()
    AUTO.mkdir(parents=True, exist_ok=True)
    if LOCK.exists() and time.time() - LOCK.stat().st_mtime < 3 * 3600:
        log("another run is still going: skipped")
        return 0
    LOCK.write_text(str(os.getpid()))
    try:
        return _once(cfg, dry, publish_utc)
    finally:
        LOCK.unlink(missing_ok=True)


def _once(cfg: dict, dry: bool, publish_utc: str = "") -> int:
    log("run: picking stories")
    paths = autopick.pick_many(k=cfg.get("parallel_hunts", 3), log=lambda m: log("  " + m))
    if not paths:
        return 0
    # hunt the top stories side by side (network-bound), reusing a hunt from the last 3 hours
    procs = {}
    for ev_path in paths:
        folder = ev_path.parent
        man = folder / "manifest.json"
        if man.exists() and time.time() - man.stat().st_mtime < 3 * 3600:
            log(f"  hunt: {folder.name} already hunted {int((time.time() - man.stat().st_mtime) // 60)} min ago, reusing")
            continue
        log(f"  hunt: {folder.name} (in parallel)")
        procs[ev_path] = subprocess.Popen([PY, "-m", "stormdesk.runner", "hunt", str(ev_path)], stdout=open(folder / "hunt.log", "w"),
                                          stderr=subprocess.STDOUT, cwd=str(REPO))
    deadline = time.time() + 3600
    for ev_path, pr in procs.items():
        try:
            pr.wait(timeout=max(1, deadline - time.time()))
        except subprocess.TimeoutExpired:
            pr.kill()
    chosen = None
    for ev_path in paths:                                 # best score first
        folder = ev_path.parent
        event = json.loads(ev_path.read_text())
        pr = procs.get(ev_path)
        if (pr and pr.returncode != 0) or not (folder / "manifest.json").exists():
            log(f"  hunt: {folder.name}: no usable material — skipped for 3 h")
            autopick.mark_tried(event)
            continue
        m = json.loads((folder / "manifest.json").read_text())
        log(f"  hunt: {folder.name}: {len(m['clips'])} clips, {len(m['photos'])} photos, {len(m['articles'])} articles")
        if len(m["clips"]) < 3 and len(m["clips"]) + len(m["photos"]) < 5:
            log(f"  hunt: {folder.name}: too little footage — skipped for 3 h (no Claude call)")
            autopick.mark_tried(event)
            (folder / "manifest.json").unlink(missing_ok=True)
            continue
        if not m["articles"]:
            log(f"  hunt: {folder.name}: no articles — skipped for 3 h")
            autopick.mark_tried(event)
            continue
        if chosen is None:
            chosen = (ev_path, event, m)                  # the others with footage stay hunted for the next run
    if chosen is None:
        return 1
    ev_path, event, manifest = chosen
    folder = ev_path.parent
    titles = set(json.loads((folder / "_titles.json").read_text()))
    log(f"  chosen: {event['slug']}")
    sheet = fact_sheet(event, manifest, cfg)
    (folder / "fact_sheet.md").write_text(sheet)
    log(f"  fact sheet: {len(sheet.split())} words -> {folder / 'fact_sheet.md'}")
    if dry:
        log("  dry run: stopping before Claude")
        return 0

    story_path = write_story(cfg, folder, sheet)
    if not story_path:
        autopick.mark_tried(event)
        return 1

    log("  render")
    r = subprocess.run([PY, "-m", "stormdesk.runner", "render", str(story_path)], capture_output=True, text=True, timeout=3 * 3600,
                       cwd=str(REPO))
    (folder / "render.log").write_text(r.stdout + r.stderr)
    m = re.search(r'"video":\s*"([^"]+)"', r.stdout)
    if r.returncode != 0 or not m:
        log(f"  render: FAILED (exit {r.returncode}) — see {folder / 'render.log'}")
        autopick.mark_tried(event)
        return 1
    video = Path(json.loads('"' + m.group(1) + '"'))
    log(f"  video: {video}")
    story = json.loads(story_path.read_text())
    story["description"] = package_description(story, folder, manifest)
    thumb = None
    try:
        from . import thumb as TH
        thumb = TH.make(story_path, video)
        log(f"  thumbnail: {thumb}" if thumb else "  thumbnail: no usable picture (YouTube will pick a frame)")
    except Exception as e:  # noqa: BLE001
        log(f"  thumbnail: failed ({e})")
    queue_upload(cfg, video, story, thumb, publish_utc)
    autopick.record(event, titles)
    notify(cfg, f"New video: {story['title'][:80]}")
    return 0


# ---------------------------------------------------------------- batch: N videos, scheduled hours apart

def batch(n: int, first_local: str, every_h: float, tz: str = "Asia/Karachi", channels=None) -> int:
    """Make n videos one after another; video k goes public at first_local + k*every_h (local time in tz)."""
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    start = datetime.strptime(first_local, "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(tz))
    made, tries = 0, 0
    cfg_b = config()
    give_up = start + timedelta(hours=every_h * (n - 1))        # past the last slot: stop
    while made < n and tries < n * 6:
        tries += 1
        when = start + timedelta(hours=every_h * made)
        if datetime.now(ZoneInfo(tz)) > give_up:
            log("batch: past the last publish slot, stopping")
            break
        # a slot already passed: move it to 30 min from now
        when = max(when, datetime.now(ZoneInfo(tz)) + timedelta(minutes=45))
        utc = when.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%d %H:%M")
        log(f"batch: video {made + 1} of {n}, public at {when:%a %d %b %H:%M} {tz}")
        global CHANNEL
        chans = channels or cfg_b.get("channels") or [cfg_b.get("channel")]
        CHANNEL = chans[made % len(chans)]
        log(f"batch: this one goes to channel '{CHANNEL}'")
        before = QUEUED
        once(publish_utc=utc)
        after = QUEUED
        if after > before:
            made += 1
        elif "nothing to make" in LOG.read_text()[-600:] or "skipped for 3 h" in LOG.read_text()[-400:]:
            log("batch: no ready story right now, waiting 30 min for news to move")
            time.sleep(1800)
    log(f"batch: done, {made} of {n} videos queued")
    return 0 if made == n else 1


# ---------------------------------------------------------------- timer

def install(every_min: int) -> None:
    AUTO.mkdir(parents=True, exist_ok=True)
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    PLIST.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
 <key>Label</key><string>{LABEL}</string>
 <key>ProgramArguments</key><array><string>{PY}</string><string>-m</string><string>stormdesk.autorun</string><string>once</string></array>
 <key>WorkingDirectory</key><string>{REPO}</string>
 <key>StartInterval</key><integer>{every_min * 60}</integer>
 <key>RunAtLoad</key><true/>
 <key>EnvironmentVariables</key><dict><key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/opt/miniconda3/bin:/usr/bin:/bin</string></dict>
 <key>StandardOutPath</key><string>{AUTO / 'launchd.out'}</string>
 <key>StandardErrorPath</key><string>{AUTO / 'launchd.err'}</string>
</dict></plist>
""")
    subprocess.run(["launchctl", "unload", str(PLIST)], capture_output=True)
    subprocess.run(["launchctl", "load", str(PLIST)], check=True)
    print(f"installed: runs every {every_min} min ({PLIST})")


def uninstall() -> None:
    subprocess.run(["launchctl", "unload", str(PLIST)], capture_output=True)
    PLIST.unlink(missing_ok=True)
    print("timer removed")


def main(argv=None) -> int:
    a = list(argv if argv is not None else sys.argv[1:])
    if not a or a[0] not in ("once", "batch", "install", "uninstall", "status"):
        print(__doc__)
        return 2
    if a[0] == "once":
        return once(dry="--dry" in a)
    if a[0] == "batch":       # batch 4 --first "2026-12-27 18:00" --every-h 3
        n = int(a[1]) if len(a) > 1 and a[1].isdigit() else 4
        first = a[a.index("--first") + 1]
        every = float(a[a.index("--every-h") + 1]) if "--every-h" in a else 3.0
        chans = a[a.index("--channels") + 1].split(",") if "--channels" in a else None   # e.g. "Weather 2,Weather"
        return batch(n, first, every, channels=chans)
    if a[0] == "install":
        install(int(a[a.index("--every-min") + 1]) if "--every-min" in a else 120)
        return 0
    if a[0] == "uninstall":
        uninstall()
        return 0
    print(LOG.read_text()[-4000:] if LOG.exists() else "no runs yet")
    return 0


if __name__ == "__main__":
    sys.exit(main())
