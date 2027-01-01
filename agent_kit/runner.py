"""AI Director runner: a script (+ a voiceover, or a free Edge voice made here) -> an AI agent (Claude Code or Gemini CLI)
makes the whole video itself with the Video Kit tools (agent_kit_mcp.py), headless, in a project folder -> final.mp4.

    python3 -m agent_kit.runner --agent claude --script s.txt [--voice v.mp3] --out ~/Downloads/agent_videos/name [--minutes 2]

What the agent may do, and nothing else:
  Claude Code: the videokit tools + Read/Write/Edit/Glob/Grep (edits only in the project folder: --permission-mode acceptEdits,
               cwd = the project). No shell.
  Gemini CLI:  the videokit tools (server trusted in the project's .gemini/settings.json) + file edits (--approval-mode auto_edit).
               Shell commands need approval, which a headless run cannot give, so they are refused.
  Antigravity CLI (agy, Google's successor to Gemini CLI; signs in with a Google AI Pro account): the videokit tools (project
               .agents/mcp_config.json, allowed by an mcp(videokit/*) rule in ~/.gemini/antigravity-cli/settings.json) + file
               edits in the project (--mode accept-edits). Shell commands still need approval, so a headless run refuses them.
The app's AI Director page (ui/ai_director_section.py) calls prepare() and run(); both also work from the command line."""

from __future__ import annotations

import glob
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, Optional

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
SERVER = REPO / "agent_kit_mcp.py"
AGENTS = ("claude", "gemini", "antigravity")
EXE_NAME = {"claude": "claude", "gemini": "gemini", "antigravity": "agy"}


def _win_node_on_path() -> None:
    """Windows: Node.js installed after the app started is not on the app's PATH yet; gemini.cmd needs node."""
    if sys.platform != "win32":
        return
    dirs = [Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "nodejs",
            Path(os.environ.get("APPDATA", str(Path.home() / "AppData/Roaming"))) / "npm"]
    cur = os.environ.get("PATH", "")
    add = [str(d) for d in dirs if d.is_dir() and str(d).lower() not in cur.lower()]
    if add:
        os.environ["PATH"] = os.pathsep.join(add + [cur])


def find_agent(agent: str) -> Optional[str]:
    """The agent's command: on PATH, else (Claude) the copy bundled with the Claude desktop app, newest first."""
    _win_node_on_path()
    hit = shutil.which(EXE_NAME.get(agent, agent))
    if hit:
        return hit
    home, appdata = Path.home(), Path(os.environ.get("APPDATA", str(Path.home() / "AppData/Roaming")))
    local = Path(os.environ.get("LOCALAPPDATA", str(home / "AppData/Local")))
    extra = {"claude": [home / ".local/bin/claude", home / ".local/bin/claude.exe", appdata / "npm/claude.cmd"],
             "gemini": [appdata / "npm/gemini.cmd"],
             "antigravity": [home / ".local/bin/agy", local / "agy/bin/agy.exe"]}.get(agent, [])
    for p in extra:
        if p.exists():
            return str(p)
    if agent == "claude":
        local = Path(os.environ.get("LOCALAPPDATA", str(home / "AppData/Local")))
        pats = [str(appdata / "Claude/claude-code/**/claude.exe"), str(local / "AnthropicClaude/**/claude-code/**/claude.exe"),
                str(local / "Claude/claude-code/**/claude.exe")] if sys.platform == "win32" else []
        found = [p for pat in pats for p in glob.glob(pat, recursive=True) if os.path.isfile(p)]
        if found:
            return max(found, key=os.path.getmtime)
        pats = [str(Path.home() / ".claude/local/claude"),
                str(Path.home() / "Library/Application Support/Claude/claude-code/*/*/claude.app/Contents/MacOS/claude")]
        found = [p for pat in pats for p in glob.glob(pat) if os.access(p, os.X_OK)]
        if found:
            def ver(p):
                parts = [x for x in Path(p).parts if x[:1].isdigit() and "." in x]
                return tuple(int(n) for n in parts[0].split(".") if n.isdigit()) if parts else (0,)
            return max(found, key=ver)
    if agent == "gemini":
        for p in (Path.home() / ".npm-global/bin/gemini", Path("/opt/homebrew/bin/gemini"), Path("/usr/local/bin/gemini")):
            if p.exists():
                return str(p)
    return None


def setup_command(agent: str) -> str:
    """One shell line that installs the agent if it is missing, then starts it once (its first start asks you to sign in)."""
    win = sys.platform == "win32"
    exe = find_agent(agent)
    if exe:
        return f'"{exe}"'
    if agent == "gemini":
        return "npm install -g @google/gemini-cli && gemini"
    if agent == "antigravity":
        if win:
            return ('powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://antigravity.google/cli/install.ps1 | iex" && '
                    '"%LOCALAPPDATA%\\agy\\bin\\agy.exe"')
        return 'curl -fsSL https://antigravity.google/cli/install.sh | bash && "$HOME/.local/bin/agy"'
    if win:
        return ('powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://claude.ai/install.ps1 | iex" && '
                '"%USERPROFILE%\\.local\\bin\\claude.exe"')
    return 'curl -fsSL https://claude.ai/install.sh | bash && "$HOME/.local/bin/claude"'


def open_setup_terminal(agent: str) -> str:
    """Open a visible Terminal / Command Prompt window that installs (if needed) and starts the agent so you can sign in."""
    cmd = setup_command(agent)
    if sys.platform == "darwin":
        # A .command file opens in Terminal by itself. (Telling Terminal what to run with AppleScript needs the Automation
        # permission, which macOS often refuses silently: "Not authorized to send Apple events to Terminal".)
        f = Path.home() / ".videogen" / f"setup_{agent}.command"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("#!/bin/zsh -l\n"
                     'export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$HOME/.npm-global/bin:$PATH"\n'
                     f'echo "Setting up {agent} for AI Director…"\n'
                     "if ! command -v npm >/dev/null 2>&1 && [[ \"" + agent + "\" == gemini ]]; then\n"
                     '  echo "Gemini CLI needs Node.js. Install it from https://nodejs.org (LTS), then click Set up again."; exit 1\n'
                     "fi\n"
                     f"{cmd}\n", encoding="utf-8")
        f.chmod(0o755)
        r = subprocess.run(["open", "-a", "Terminal", str(f)], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            raise RuntimeError(f"could not open Terminal ({(r.stderr or r.stdout).strip()}). Open Terminal and run:  {cmd}")
    elif sys.platform == "win32":
        if agent == "gemini" and not find_agent("gemini"):
            # Gemini CLI comes from npm. A PC without Node.js got "'npm' is not recognized": install Node.js LTS with
            # winget first, then npm by its full path (this window's PATH does not refresh after the install).
            f = Path.home() / ".videogen" / "setup_gemini.bat"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("@echo off\r\n"
                         "echo Setting up Gemini CLI for AI Director...\r\n"
                         'set "PATH=%ProgramFiles%\\nodejs;%APPDATA%\\npm;%PATH%"\r\n'
                         "where npm >nul 2>nul\r\n"
                         "if errorlevel 1 (\r\n"
                         "  echo Node.js is not installed. Installing Node.js LTS with winget...\r\n"
                         "  winget install -e --id OpenJS.NodeJS.LTS --accept-source-agreements --accept-package-agreements\r\n"
                         ")\r\n"
                         "where npm >nul 2>nul\r\n"
                         "if errorlevel 1 (\r\n"
                         "  echo Could not install Node.js. Install the LTS from https://nodejs.org then click Set up again.\r\n"
                         "  goto :eof\r\n"
                         ")\r\n"
                         "call npm install -g @google/gemini-cli\r\n"
                         "call gemini\r\n", encoding="utf-8")
            subprocess.Popen(f'start "Set up gemini" cmd /k "{f}"', shell=True)
        else:
            subprocess.Popen(f'start "Set up {agent}" cmd /k {cmd}', shell=True)
    else:
        term = shutil.which("x-terminal-emulator") or shutil.which("gnome-terminal")
        if not term:
            raise RuntimeError(f"open a terminal and run:  {cmd}")
        subprocess.Popen([term, "--", "bash", "-lc", cmd + "; exec bash"])
    return cmd


def check_ready(agent: str, timeout: float = 120) -> tuple:
    """(ok, message): installed AND signed in, tested with one tiny request."""
    exe = find_agent(agent)
    if not exe:
        return False, "not installed yet: click Set up / sign in"
    try:
        r = subprocess.run([exe, "-p", "Reply with the single word READY."], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                           stdin=subprocess.DEVNULL, cwd=str(Path.home()))
    except subprocess.TimeoutExpired:
        return False, "no answer in time: click Set up / sign in and finish signing in"
    except OSError as exc:
        return False, f"could not start it ({exc})"
    out = (r.stdout or "") + (r.stderr or "")
    if "READY" in out.upper() and r.returncode == 0:
        return True, "ready: installed and signed in"
    low = out.lower()
    if any(k in low for k in ("login", "log in", "sign in", "api key", "auth", "credential")):
        return False, "installed but not signed in: click Set up / sign in and sign in there"
    return False, "it answered with an error: " + out.strip()[-200:]


def install_hint(agent: str) -> str:
    if agent == "antigravity":
        return ("Antigravity CLI is not installed yet. Click Set up / sign in: it installs it and asks you to sign in with Google "
                "(a Google AI Pro account works).")
    if agent == "gemini":
        return "Gemini CLI is not installed yet. Click Set up / sign in: it installs it and asks you to sign in with Google."
    return "Claude Code is not installed yet. Click Set up / sign in: it installs it and opens the Claude sign-in."


def make_voice(script: Path, out: Path, voice: str = "en-US-AndrewNeural", rate: str = "-4%", log: Callable = print) -> Path:
    """The free Edge voice for the whole script (edge-tts)."""
    log(f"making the voiceover with {voice} (free Edge voice)…")
    # In-process (the installed app has no Python to run `-m edge_tts` with: sys.executable would open the app again).
    import asyncio
    import edge_tts
    try:
        asyncio.run(edge_tts.Communicate(Path(script).read_text(encoding="utf-8"), voice, rate=rate).save(str(out)))
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"the Edge voice failed: {exc}") from exc
    if not out.exists() or out.stat().st_size == 0:
        raise RuntimeError("the Edge voice failed: no audio was written")
    return out


TASK = """You are the director, editor and motion designer of a YouTube documentary video. Make the whole video yourself with
the videokit tools, from start to finish, without asking me anything: if something fails, fix it and carry on.

Project folder (work only inside it): {project}
Script: {project}/script.txt
Voiceover: {project}/voice{voice_ext}
{scope}
Look and notes from the owner: {look}

1. Call the videokit `guide` tool first with pack="{pack}" and follow it exactly: align -> story pass -> plan.json (with
   "look": "{pack}") -> check_plan until it says OK -> write every scene as a SHORT scene file (script only, the guide says how),
   -> `audit_stills` and open EVERY sheet it returns: fix pictures that are empty, broken, repeated, wrong (a number or label
   that differs from the voice) or unrelated to their line, audit again -> `render_all` once for all drawn scenes (`scene` only
   for footage/photo scenes) -> join -> look. Every picture is drawn for its own sentence: never fill time with a generic map.
   Save credits: do not re-read files you wrote.
2. {pack_rules}
3. Write every file inside the project folder. Scene pages go in scenes/. Do not run shell commands: the tools do everything.
4. The finished video must be {project}/final.mp4 (join with out="{project}/final.mp4"{voice_end_hint}).
5. End with a short report: scenes made, length, anything you could not do.
"""


# you_story: the AI writes rows, the code makes the film, so a low-cost model is enough and it never waits for a render
STORY_TASK = """You are the director of a fast, funny cartoon story. The app draws, paints, cuts, adds the sounds and renders everything; you only write
short rows that say what is seen. Work alone, without asking me anything.

Project folder (work only inside it): {project}
Script: {project}/script.txt   Voice: already there
{scope}
Notes from the owner: {look}

1. Call the videokit `guide` tool with pack="you_story" and follow its steps exactly, in order.
2. Pass project="{project}" to every tool. Write story.json (and shots_1.json, shots_2.json, ... for a long film) in that folder.
3. Every row shows exactly what its own words say. Fix everything `story_check` lists with `story_fix` until it says OK, then `story_paint`, then `story_stills`.
4. When the pictures are right, stop and report in two sentences. Do not call story_render and do not write HTML or code: the app renders the film.
   Save credits: do not re-read files you wrote, and send all fixes of a round together in one `story_fix` call instead of editing the file.
"""


PACKS = {
    "you_story": ("fast cartoon story starring YOU (you_story): painted places from many angles, cartoon people who act every line", "Use the you_story look pack."),
    "doc_teal": ("teal documentary (doc_teal), calm and cinematic",
                 "Use the doc_teal look pack: 3D first (terrain3d for seas, coasts and lands named; block3d for anything underground or\n"
                 "   underwater; globe for the planet), at most 6 words on screen, real animal footage whenever an animal is named or the\n"
                 "   narration is about the sea or nature. What is said is what is seen."),
    "history_toon": ("illustrated cartoon history (history_toon)",
                     "Use the history_toon look pack (its rules come with the guide). Everything\n"
                     "   is drawn in SVG: no footage, no photos. This video is NEW: design its own cast (era, clothes, colours) from the\n"
                     "   script in scenes/common.js and draw every place fresh from its sentence. Mix story shots, paper inserts, maps,\n"
                     "   cards, object metaphors and titles, never the same kind twice in a row. What is said is what is seen."),
    "city_lens": ("city planning documentary (city_lens): satellite maps with glowing outlines, paper infographics, footage",
                  "Use the city_lens look pack (its rules come with the guide). Every downtown, freeway, river or district\n"
                  "   named gets the `satellite` tool + a glowing orange outline/route on it; numbers become big orange counters;\n"
                  "   comparisons, laws and news become paper cards; 3D block city (city3d.js) for 'from above' shots. Plenty\n"
                  "   of real footage of THAT city (drone, street, archive): a clip about every 20 s, 25-40 % of the runtime.\n"
                  "   Build the layer stack as the causes add up.\n"
                  "   What is said is what is seen."),
    "geo_brief": ("geopolitics / war news analysis (geo_brief): every sentence drawn as its own flat night picture, dark maps, briefing cards",
                  "Use the geo_brief look pack (its rules come with the guide). There are NO templates: every scene is a NEW\n"
                  "   picture of exactly what its own sentence says, built from the brief.js parts (or drawn fresh when no part fits),\n"
                  "   and plan.json says what each scene draws in `draw`, in the line's own words. Countries get flags and coloured\n"
                  "   map fills (map tool fill=...), people get real photo cards, numbers become readouts, calendars, bars or icon\n"
                  "   grids. Never the same picture twice. What is said is what is seen."),
    "small_print": ("illustrated full-story history on old paper (small_print): cartoon cast acting each line, decrees, maps, acts",
                    "Use the small_print look pack (its rules come with the guide). There are NO templates: every scene is a NEW\n"
                    "   drawing of exactly what its own sentence says, from the sp.js parts and person() (design this video's own cast\n"
                    "   with real skin tones in scenes/common.js), and plan.json says what each scene draws in `draw`. Tell it in ACTS\n"
                    "   (S.act cards), documents with the one highlighted line, pinned notes, index cards, vintage maps (map tool fill=).\n"
                    "   Everything is drawn, no footage. Never the same picture twice. What is said is what is seen."),
    "money_desk": ("white finance explainer (money_desk): the suited mustache host presents bold drawn objects, pinned notes, red numbers, charts",
                   "Use the money_desk look pack (its rules come with the guide). Pure white screen, everything drawn, no footage.\n"
                   "   There are NO templates: every scene is a NEW picture of exactly what its own sentence says (the house, the car loan,\n"
                   "   the bill, the rate), built from the md.js parts and the host (host.js), and plan.json says what each scene draws\n"
                   "   in `draw`. Every number said counts up on screen; red marks the one thing that matters. Keep it moving: the host\n"
                   "   changes pose/face on words and objects act (chains wrap, bills print, cash flies). Never the same picture twice.\n"
                   "   Sound: the voice + short pops/clicks/whooshes only. NO music, NO ambience, no background sound at all."),
    "prep_desk": ("white UK emergency-prep explainer (prep_desk): the money_desk look and host, drawn torches, candles, tins, pylons, blackouts, £ numbers",
                  "Use the prep_desk look pack (its rules come with the guide). The money_desk look exactly (pure white, the suited\n"
                  "   mustache host, bold outlined objects, pinned notes, red numbers) for UK prepping: power cuts, blackouts, floods,\n"
                  "   food shortages, winters, off-grid homes. There are NO templates: every scene is a NEW picture of exactly what its\n"
                  "   own sentence says, built from the md.js (M) and prep.js (R) parts and the host, and plan.json says what each scene\n"
                  "   draws in `draw`. Every number said counts up on screen (in £); red marks the one thing that matters. Keep it\n"
                  "   moving: windows go dark, pylons spark, candles light, tins stack, water rises, the host reacts on words. Never the\n"
                  "   same picture twice. Sound: the voice + short pops/clicks/whooshes only. NO music, NO ambience."),
    "fed_case": ("true-crime federal case files (fed_case): dark cards, yellow chips, subject files, court papers, news footage, word captions",
                 "Use the fed_case look pack (its rules come with the guide). Every person named gets a subject file, every\n"
                 "   document an F.doc with the spoken line highlighted, every date an F.date, every number an F.bigNum, every place\n"
                 "   a dark map with a yellow pin; lists of charges and teasers are F.list, turns are F.statement cards. Footage is\n"
                 "   REAL TV news of this case from the `news` tool (stock only when it finds nothing), always an overlay with F.news. Chapter cards per act, a subscribe card ~1 min in, a verdict\n"
                 "   question every 4-6 min and at the end. Captions and the brand bug are automatic. Never invent case numbers or\n"
                 "   quotes. Write the scenes as rows in cards.json and call build_cards (it makes plan.json and every page). After\n"
                 "   join, make two pictures with `thumbnail` and the YouTube text with `youtube_text`. What is said is what is seen."),
    "payback": ("cartoon neighbour-justice story (payback): 3D cartoon places, a flat cartoon cast that talks, yellow stamps, evidence papers",
                "Use the payback look pack (its rules come with the guide). First design THIS story's own cast (each person's look and\n"
                "   colours) and its places (makeSet functions) in scenes/common.js, then use the SAME people and places in every scene.\n"
                "   Every person, place and object comes from this script: never reuse the example's names, houses or hot tub. A place with\n"
                "   no ready part (court, office, hospital) is built from S.room, S.box, S.table, S.sign with the things that place has.\n"
                "   Paint the cast once the plan is checked: write cast_art.json with the poses the shots need, call paint_cast with\n"
                "   sample=true for the main person, look at it, then paint_cast for everyone. If Flow cannot paint, keep the drawn cast.\n"
                "   A new shot every 2-5 s: wide, medium, close on whoever is speaking (align says who says each sentence), inserts of the\n"
                "   thing named, evidence papers, receipts, phones, day cards. Numbers and facts are V.stamp (1-4 words). Open on the\n"
                "   payoff moment, then go back to day one. Captions and moving mouths are automatic. All drawn, no footage.\n"
                "   Faces and extras fit the feeling of the line (`mood`), a bill stays on screen while its amounts are read, and every\n"
                "   MUST FIX that audit_stills lists is fixed before render_all."),
    "doodle_dark": ("flat doodle story at night (doodle_dark)",
                    "Use the doodle_dark look pack (its rules come with the guide). Everything is\n"
                    "   drawn, no footage; draw every sentence new. What is said is what is seen."),
}


def server_command() -> dict:
    """How the agent starts the videokit server. From source: this Python + agent_kit_mcp.py. In the installed app
    sys.executable is the app itself, so a bare `<app> agent_kit_mcp.py` opened a SECOND app window (its project picker)
    and the agent got no tools, then "finished but did not write final.mp4". There the app runs the server with
    --run-script (script_runner.dispatch), which opens no window and has every library the kit needs."""
    sys.path.insert(0, str(REPO))
    from script_runner import command
    cmd = command(SERVER)
    return {"command": cmd[0], "args": cmd[1:]}


def prepare(project: str | Path, script: str | Path, voice: str | Path = "", edge_voice: str = "en-US-AndrewNeural", look: str = "",
            minutes: float = 0.0, log: Callable = print, pack: str = "doc_teal", model: str = "", shape: str = "16:9") -> dict:
    """Set up the project folder: script.txt, the voice (copied, or made with Edge), TASK.md, and the kit's server config for
    Claude (mcp.json) and Gemini (.gemini/settings.json, GEMINI.md). Returns the job description run() needs."""
    P = Path(project).expanduser().resolve()
    if shape == "9:16" and pack != "you_story":
        raise ValueError("9:16 Shorts are only for the You Story look")
    if shape == "9:16" and not P.name.endswith("_short"):      # its own folder, so the normal video of the same script stays as it is
        P = P.with_name(P.name + "_short")
    P.mkdir(parents=True, exist_ok=True)
    src = Path(script).expanduser()
    if not src.is_file():
        raise FileNotFoundError(f"no script file: {src}")
    if shape == "9:16":
        from agent_kit import you_story
        made = you_story.short_of(P, src, minutes)
        if made and voice:                  # another voice file than the normal video had: a new story, not the same one
            had = next(iter(made.glob("voice.*")), None)
            made = made if had and Path(voice).is_file() and had.read_bytes() == Path(voice).read_bytes() else None
        if made:
            you_story.make_short(made, P, log=log)
            return {"project": str(P), "task": "", "minutes": minutes, "model": model, "pack": pack, "ready": True}
    if src.resolve() != (P / "script.txt").resolve():
        shutil.copyfile(src, P / "script.txt")
    tagged = src
    if pack in ("payback", "you_story"):   # "Preston: ..." lines: keep who speaks (cast.json), take the tags out of the spoken script
        from agent_kit import voices
        if src.resolve() == (P / "script.txt").resolve() and (P / "script_tagged.txt").exists():
            tagged = P / "script_tagged.txt"      # this project again: script.txt has no tags any more
        voices.split(tagged, P)
    if voice:
        v = Path(voice).expanduser()
        if not v.is_file():
            raise FileNotFoundError(f"no voice file: {v}")
        dst = P / ("voice" + v.suffix.lower())
        if v.resolve() != dst.resolve():
            shutil.copyfile(v, dst)
    else:
        from voice_clone import house
        dst = next((P / f"voice{e}" for e in (".mp3", ".wav", ".m4a") if (P / f"voice{e}").exists()), None)
        if dst is None and pack == "payback":
            log("making the voiceover, one free Edge voice per character…")
            dst = voices.make(tagged, P, edge_voice or voices.VOICES["andrew"], log=log)
        elif dst is None and pack == "you_story" and voices.parse(tagged.read_text(encoding="utf-8-sig"))["tagged"]:
            log("making the voiceover, one voice per character…")
            dst = voices.make(tagged, P, edge_voice or voices.VOICES["andrew"], log=log)
        elif dst is None and pack == "fed_case" and not edge_voice:      # the serious crime-film narrator, one take a paragraph
            from agent_kit import voices
            log("making the voiceover with the case-file narrator…")
            dst = voices.make(src, P, "casefile", log=log, gap=0.36)
        elif dst is None and house.pick((P / "script.txt").read_text(encoding="utf-8-sig")):
            from agent_kit import voices
            log("making the voiceover with your own German / French narrator…")
            dst = voices.make(P / "script_tagged.txt" if (P / "script_tagged.txt").exists() else P / "script.txt", P, log=log)
        elif dst is None:
            dst = make_voice(P / "script.txt", P / "voice.mp3", edge_voice, log=log)
    scope = ("Scope: the WHOLE script and voice." if not minutes else
             f"Scope: a TEST of the first ~{minutes:g} minutes only. Plan and make scenes only up to the end of the sentence "
             f"nearest {minutes:g}:00 in the voice, set plan.json \"end\" to that time + 0.6 s, and join with voice_end at that "
             f"sentence's end so the voice stops cleanly.")
    task = TASK.format(project=P, voice_ext=dst.suffix, scope=scope, look=look.strip() or PACKS.get(pack, PACKS["doc_teal"])[0],
                       pack_rules=PACKS.get(pack, PACKS["doc_teal"])[1], pack=pack if pack in PACKS else "doc_teal",
                       voice_end_hint=", voice_end=<the last sentence's end>" if minutes else "")
    if pack == "you_story":
        (P / "you_story.json").write_text(json.dumps({"minutes": minutes, "shape": shape}), encoding="utf-8")
        task = STORY_TASK.format(project=P, look=look.strip() or "none", scope="Scope: the whole script." if not minutes else
                                 f"Scope: a test of the first ~{minutes:g} minutes. story_lines shows only the sentences to film; write shots for those.")
    (P / "TASK.md").write_text(task, encoding="utf-8")
    server = server_command()
    (P / "mcp.json").write_text(json.dumps({"mcpServers": {"videokit": {"type": "stdio", **server}}}, indent=1), encoding="utf-8")
    (P / ".gemini").mkdir(exist_ok=True)
    (P / ".gemini" / "settings.json").write_text(json.dumps({"mcpServers": {"videokit": {**server, "trust": True, "timeout": 3600000}}},
                                                            indent=1), encoding="utf-8")
    (P / ".agents").mkdir(exist_ok=True)
    (P / ".agents" / "mcp_config.json").write_text(json.dumps({"mcpServers": {"videokit": {**server, "timeoutSeconds": 3600}}},
                                                              indent=1), encoding="utf-8")
    (P / "GEMINI.md").write_text("Read TASK.md and do it with the videokit tools. Call the videokit `guide` tool first.\n", encoding="utf-8")
    log(f"project ready: {P}")
    return {"project": str(P), "task": task, "minutes": minutes, "model": model, "pack": pack}


def _agy_model(exe: str, tier: str) -> str:
    """Antigravity model slug for a tier: "fast" = the newest Gemini Flash (High), "best" = the top Gemini (High).
    Read from `agy models` each time, since Google renames models; '' (the account's default) if none matches."""
    if tier not in ("fast", "best"):
        return tier
    try:
        out = subprocess.run([exe, "models"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, stdin=subprocess.DEVNULL).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""
    slugs = [l.split()[0] for l in out.splitlines() if l.strip().startswith("gemini-")]
    flash = [m for m in slugs if "flash" in m]
    pick = [m for m in (flash if tier == "fast" else [m for m in slugs if m not in flash]) if m.endswith("-high")]
    return pick[0] if pick else ""


def _cmd(agent: str, exe: str, job: dict) -> list:
    P = job["project"]
    prompt = f"Read {P}/TASK.md and do exactly what it says. The task, in full:\n\n{job['task']}"
    if agent == "claude":
        m = {"fast": "sonnet", "best": "opus"}.get(job.get("model", ""), job.get("model", ""))
        model = ["--model", m] if m else []
        return [exe, "-p", prompt, *model, "--mcp-config", str(Path(P) / "mcp.json"), "--strict-mcp-config",
                "--allowedTools", "mcp__videokit", "Read", "Write", "Edit", "Glob", "Grep",
                "--permission-mode", "acceptEdits", "--output-format", "stream-json", "--verbose"]
    if agent == "antigravity":
        model = _agy_model(exe, job.get("model", ""))
        return [exe, "-p", prompt, *(["--model", model] if model else []), "--mode", "accept-edits", "--output-format", "stream-json"]
    return [exe, "-p", prompt, "--approval-mode", "auto_edit", "--allowed-mcp-server-names", "videokit", "--output-format", "stream-json"]


def _say(agent: str, line: str) -> str:
    """One readable log line from the agent's stream-json output ('' to skip)."""
    try:
        ev = json.loads(line)
    except ValueError:
        return line.strip()[:300]
    t = ev.get("type", "")
    if agent == "antigravity":
        e = ev.get("event", "")
        if e == "result":
            r = ev.get("result") or {}
            return f"finished: {r.get('status', '')} {str(r.get('error') or r.get('response') or '')[:400]}"
        su = ev.get("step_update") or {}
        if e != "step_update":
            return ""
        if su.get("step_type") == "agent_response":   # partial ACTIVE deltas are skipped; DONE carries the text
            return str(su.get("text_delta", "")).strip()[:300] if su.get("state") == "DONE" else ""
        if su.get("step_type") != "tool" or su.get("state") != "ACTIVE":   # one line per tool, when it starts
            return ""
        prm = (su.get("tool_info") or {}).get("parameters") or {}
        if su.get("tool_name") == "call_mcp_tool":    # {"ServerName", "ToolName", "Arguments"}
            args = {k: v for k, v in (prm.get("Arguments") or {}).items() if k != "project"}
            return f"→ {prm.get('ToolName', '?')} {json.dumps(args)[:140]}"
        if prm.get("Path"):
            return f"→ {su.get('tool_name', '')} {Path(str(prm['Path'])).name}"
        return f"→ {su.get('tool_name', '')}"
    if agent == "claude":
        if t == "assistant":
            out = []
            for c in (ev.get("message") or {}).get("content") or []:
                if c.get("type") == "text" and c.get("text", "").strip():
                    out.append(c["text"].strip()[:300])
                elif c.get("type") == "tool_use":
                    args = json.dumps(c.get("input") or {})[:140]
                    out.append(f"→ {c.get('name', '').replace('mcp__videokit__', '')} {args}")
            return "\n".join(out)
        if t == "result":
            return f"finished: {ev.get('subtype', '')} {str(ev.get('result', ''))[:400]}"
        return ""
    if t == "tool_use":
        return f"→ {ev.get('tool_name') or ev.get('name', '')} {json.dumps(ev.get('parameters') or ev.get('args') or {})[:140]}"
    if t == "message" and ev.get("role") == "assistant":
        return str(ev.get("content", "")).strip()[:300]
    if t in ("error", "result"):
        return f"{t}: {json.dumps(ev)[:400]}"
    return ""


def _agy_allow_videokit(log: Callable = print) -> None:
    """Antigravity asks before every MCP tool, and a headless run cannot answer, so it would refuse the videokit tools.
    Permission rules live only in the global settings file: add the one rule mcp(videokit/*) there, keep everything else."""
    f = Path.home() / ".gemini" / "antigravity-cli" / "settings.json"
    rule = "mcp(videokit/*)"
    try:
        data = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except (OSError, ValueError):
        log(f"note: could not read {f}; if videokit tools are refused, add \"{rule}\" to permissions.allow there")
        return
    if not isinstance(data, dict):
        return
    perms = data.setdefault("permissions", {})
    allow = perms.setdefault("allow", []) if isinstance(perms, dict) else None
    if not isinstance(allow, list) or rule in allow:
        return
    allow.append(rule)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, indent=2), encoding="utf-8")
    log(f"allowed the videokit tools for Antigravity CLI ({f})")


def _videokit_down(line: str) -> str:
    """Claude's stream-json init event lists each MCP server's status: the reason videokit is not connected, or ''."""
    try:
        ev = json.loads(line)
    except ValueError:
        return ""
    for srv in ev.get("mcp_servers") or []:
        if srv.get("name") == "videokit":
            st = str(srv.get("status", ""))
            return "" if st in ("connected", "pending", "") else st
    return "not listed"


def _cmd_server(P: Path) -> list:
    try:
        srv = json.loads((P / "mcp.json").read_text(encoding="utf-8"))["mcpServers"]["videokit"]
        return [srv["command"], *srv.get("args", [])]
    except (OSError, ValueError, KeyError):
        return ["?"]


def run(agent: str, job: dict, log: Callable = print, cancel: Callable[[], bool] = lambda: False) -> Path:
    """Run the agent headless until it finishes (or Stop). Returns final.mp4. The agent's own log: <project>/agent.log."""
    if agent not in AGENTS:
        raise ValueError(f"agent must be one of {AGENTS}")
    if job.get("ready"):                    # a Short of a story that is already made: no AI at all
        from agent_kit import you_story
        you_story.finish(job["project"], log=log, cancel=cancel)
        return Path(job["project"]) / "final.mp4"
    exe = find_agent(agent)
    if not exe:
        raise RuntimeError(install_hint(agent))
    P = Path(job["project"])
    final = P / "final.mp4"
    before = final.stat().st_mtime if final.exists() else 0
    if agent == "antigravity":
        _agy_allow_videokit(log)
    cmd = _cmd(agent, exe, job)
    log(f"starting {agent} ({Path(exe).name}) in {P}")
    env = dict(os.environ)
    kw = {"creationflags": 0x00000200} if os.name == "nt" else {"start_new_session": True}
    with open(P / "agent.log", "a", encoding="utf-8") as raw:
        raw.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} {agent}\n")
        proc = subprocess.Popen(cmd, cwd=str(P), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace", bufsize=1, **kw)
        try:
            for line in proc.stdout:
                raw.write(line)
                raw.flush()
                msg = _say(agent, line)
                if msg:
                    log(msg)
                if agent == "claude" and '"subtype":"init"' in line.replace(" ", ""):
                    bad = _videokit_down(line)
                    if bad:
                        raise RuntimeError(f"the Video Kit tools did not start for Claude Code ({bad}), so it cannot make the "
                                           f"video. Server command: {' '.join(_cmd_server(P))}. See {P / 'agent.log'}")
                if agent == "claude" and ("Not logged in" in line or "Please run /login" in line):
                    raise RuntimeError(f"Claude Code is not signed in. Once, in Terminal, run:\n  \"{exe}\"\nthen type /login, sign in, "
                                       "and type /exit. After that the AI Director page works.")
                if agent == "antigravity" and "authentication required" in line.lower():
                    raise RuntimeError(f"Antigravity CLI is not signed in. Once, in Terminal, run:\n  \"{exe}\"\nsign in with "
                                       "Google, then type /quit. After that the AI Director page works.")
                if agent == "gemini" and ("GEMINI_API_KEY" in line or "Please set an Auth method" in line):
                    raise RuntimeError("Gemini CLI is not signed in. Once, in Terminal, run:  gemini   and choose Login with Google.")
                if cancel():
                    break
        finally:
            if proc.poll() is None:        # Stop: only this agent's own process group
                try:
                    os.killpg(proc.pid, signal.SIGTERM) if os.name != "nt" else proc.terminate()
                    proc.wait(timeout=15)
                except Exception:  # noqa: BLE001
                    proc.kill()
    if cancel():
        raise RuntimeError("Stopped.")
    if proc.returncode not in (0, None):
        tail = (P / "agent.log").read_text(encoding="utf-8", errors="replace").splitlines()[-6:]
        raise RuntimeError(f"{agent} exited with code {proc.returncode}:\n" + "\n".join(tail))
    if job.get("pack") == "you_story":        # the AI wrote and checked the rows; painting what is missing, drawing and sound need no AI
        from agent_kit import you_story
        you_story.finish(str(P), log=log, cancel=cancel)
    if not final.exists() or final.stat().st_mtime <= before:
        raise RuntimeError(f"{agent} finished but did not write final.mp4; see {P / 'agent.log'}")
    return final


def main() -> int:
    import argparse
    signal.signal(signal.SIGTERM, lambda n, _f: sys.exit(128 + n))      # Stop: run()'s finally then ends the agent too
    ap = argparse.ArgumentParser(description="An AI agent makes the video itself with the Video Kit.")
    ap.add_argument("--agent", choices=AGENTS, default="claude")
    ap.add_argument("--script", required=True)
    ap.add_argument("--voice", default="")
    ap.add_argument("--edge-voice", default="en-US-AndrewNeural")
    ap.add_argument("--look", default="")
    ap.add_argument("--pack", choices=list(PACKS), default="doc_teal", help="look pack")
    ap.add_argument("--model", default="fast", help="fast (Sonnet / Gemini Flash), best (Opus / top Gemini), a model name, "
                    "or empty = the account's default")
    ap.add_argument("--minutes", type=float, default=0.0, help="test only the first N minutes (0 = all)")
    ap.add_argument("--shape", choices=("16:9", "9:16"), default="16:9", help="9:16 = a Short / Reel (you_story only)")
    ap.add_argument("--out", required=True, help="the project folder")
    ap.add_argument("--prepare-only", action="store_true")
    a = ap.parse_args()
    job = prepare(a.out, a.script, a.voice, a.edge_voice, a.look, a.minutes, pack=a.pack, model=a.model if a.agent != "gemini" else "", shape=a.shape)
    if a.prepare_only:
        print(json.dumps({"project": job["project"], "command": _cmd(a.agent, find_agent(a.agent) or a.agent, job)[:1]}))
        return 0
    print(run(a.agent, job))
    return 0


if __name__ == "__main__":
    sys.exit(main())
