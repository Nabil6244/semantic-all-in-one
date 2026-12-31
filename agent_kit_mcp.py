#!/usr/bin/env python3
"""Agent Kit as an MCP server: Claude (Claude Code / Desktop) or Gemini (Gemini CLI, Antigravity) makes a video itself
from a script and a voiceover, with five tools: align, find, scene, look, join. The how-to is the `guide` tool
(agent_kit/GUIDE.md). Standard library only on the MCP side; speaks JSON-RPC over stdin/stdout.

    claude mcp add videokit --scope project -- python3 /path/to/agent_kit_mcp.py
    gemini mcp add videokit python3 /path/to/agent_kit_mcp.py"""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from agent_kit import case_cards, case_pack, kit, score, you_story  # noqa: E402

PROTOCOL = "2025-06-18"


DRAWN = {"history_toon", "doodle_dark", "small_print", "money_desk", "prep_desk", "payback"}      # all-drawn packs: no 3D/footage rules, their own README instead
BASE_PACK = {"prep_desk": "money_desk"}   # packs that reuse another pack's parts and host
OWN_RULES = DRAWN | {"city_lens", "geo_brief", "fed_case"}   # packs whose README replaces the doc_teal "3D first" section


def guide(pack: str = "") -> str:
    """The guide. With pack=<look pack>: only the parts that pack needs, plus its README (shorter = fewer credits)."""
    text = (HERE / "agent_kit" / "GUIDE.md").read_text(encoding="utf-8")
    pack = (pack or "").strip()
    if pack == "you_story_script":      # for whoever writes the script, before the film is started
        return (HERE / "agent_kit" / "looks" / "you_story" / "SCRIPT.md").read_text(encoding="utf-8")
    if pack == "you_story":             # rows only, its own tools: none of the scene-writing guide is needed
        return (HERE / "agent_kit" / "looks" / pack / "README.md").read_text(encoding="utf-8")
    if not pack:
        return text
    parts = text.split("\n## ")
    keep = [parts[0]]
    for sec in parts[1:]:
        title = sec.split("\n", 1)[0]
        if title.startswith("Look packs") or (pack in OWN_RULES and title.startswith("3D first")):
            continue
        keep.append(sec)
    out = "\n## ".join(keep)
    readme = HERE / "agent_kit" / "looks" / pack / "README.md"
    if readme.exists():
        out += f"\n\n## Your look pack: {pack}\n" + readme.read_text(encoding="utf-8").split("\n", 1)[1]
    base = BASE_PACK.get(pack)          # a pack built on another one: that pack's README too (its parts are imported as well)
    if base and (HERE / "agent_kit" / "looks" / base / "README.md").exists():
        out += f"\n\n## The {base} pack it builds on (its parts M, the host, the look)\n" + \
            (HERE / "agent_kit" / "looks" / base / "README.md").read_text(encoding="utf-8").split("\n", 1)[1]
    out += (f"\n\n## Short scene files (use them)\nA scene file may hold ONLY its script: no <html>, <head>, layers or imports. "
            f"The kit wraps it in the {pack} page with the layers #cam (svg #s + div #h inside it), svg #tags (outside the camera), "
            f"#fl, vignette, grain, and these names already imported: {kit.SHORT_FORM_NAMES.get(pack, 'K')}. "
            "window.sceneReady is set to document.fonts.ready. Import only your own film's names, e.g. "
            "`import { CAST, city } from '/@scene/common.js';` (common.js must not re-export the names above). "
            "Start an overlay page with the comment `// overlay` for a transparent body.\n"
            "Make all scene files, run `audit_stills` and open its sheets, fix, then call `render_all` ONCE (it renders every drawn scene of plan.json "
            "and keeps clips that did not change), instead of one `scene` call per scene.")
    return out


def paint_cast(project: str, only: str = "", sample: bool = False) -> str:
    """Payback's painted cast. Nothing may be printed here (stdout is the JSON-RPC channel), so the log is returned."""
    from agent_kit import paint_cast as pc
    out: list = []
    pc.paint(project, only=only, first=sample, log=lambda m: None if str(m).startswith("FLOW ") else out.append(str(m)))
    sheet = pc.check_sheet(project)
    return "\n".join(out + ([f"Open this and check every pose: {sheet}"] if sheet else []))


def look(path: str, frames: int = 8, times: str = "", at: float | None = None, duration: float = 30.0, size: int = 960):
    text = kit.look(path, frames=frames, times=times, at=at, duration=duration, size=size)
    content = [{"type": "text", "text": text}]
    for line in text.splitlines():
        p = Path(line.split("  ")[0].strip())
        if p.suffix.lower() in (".jpg", ".png") and p.exists() and p.stat().st_size < 4_000_000:
            mime = "image/png" if p.suffix.lower() == ".png" else "image/jpeg"
            content.append({"type": "image", "data": base64.b64encode(p.read_bytes()).decode(), "mimeType": mime})
    return content


def story_stills(project: str, shots: str = ""):
    text, *sheets = you_story.stills(project, shots)
    return [{"type": "text", "text": text + "\n" + "\n".join(sheets)}] + [{"type": "image", "data": base64.b64encode(Path(f).read_bytes()).decode(), "mimeType": "image/jpeg"} for f in sheets[:12]]


def thumbnail(**kw):
    text = case_pack.thumbnail(**kw)
    f = Path(text.splitlines()[0])
    return [{"type": "text", "text": text}, {"type": "image", "data": base64.b64encode(f.read_bytes()).decode(), "mimeType": "image/jpeg"}]


S, I, N, A = {"type": "string"}, {"type": "integer"}, {"type": "number"}, {"type": "array"}
TOOLS = {
    "story_lines": (you_story.lines, "you_story, step 1: every spoken sentence with its time and how many shots to write (it aligns the voice in the project folder first).", {"project": S}, ["project"]),
    "story_check": (you_story.check, "you_story, step 3: check <project>/story.json (and shots_*.json): lists every mistake at once in plain words; says OK when the film can be drawn. "
                    "Call it again after every change.", {"project": S}, ["project"]),
    "story_fix": (you_story.fix, "you_story: change MANY shots in one step, then it checks again by itself. rows = JSON list: {\"row\": 5, ...the whole new shot} replaces, "
                  "{\"row\": 9, \"delete\": true} removes, {\"after\": 12, ...shot} adds. things = JSON object of things to add or change. Always send all fixes together.",
                  {"project": S, "rows": S, "things": S}, ["project"]),
    "story_paint": (you_story.paint, "you_story, step 4, after story_check says OK: Flow paints the missing places and things. Finished pictures are kept.", {"project": S}, ["project"]),
    "story_stills": (story_stills, "you_story, step 5: sheets with one picture of every shot and its words, to look at. shots=\"3,7\" shows only those rows.", {"project": S, "shots": S}, ["project"]),
    "story_render": (you_story.render, "you_story, only when you work without the app's AI Director page: draw the film with voice and sounds into <project>/final.mp4. "
                     "If it says NOT FINISHED, call it again.", {"project": S}, ["project"]),
    "guide": (guide, "Read this first: how to make a video with these tools (steps, scene page rules, look, pacing). Pass "
              "pack=<look pack> (doc_teal, history_toon, doodle_dark, city_lens, geo_brief, small_print, money_desk, prep_desk, fed_case, payback, you_story) to get only what that look needs.", {"pack": S}, []),
    "align": (kit.align, "Step 1. Transcribe the voiceover with word times into the project folder. Returns every sentence with its "
              "start and end time; word times are in <project>/voice/words.json.",
              {"project": S, "voice": S, "script": S, "language": S}, ["project", "voice"]),
    "find": (kit.find, "Find and download footage or photos into <project>/media: kind=video|photo (Pexels stock) or wiki "
             "(Wikimedia Commons: real people, places, history, science). place=<city> keeps only results whose own description "
             "names that place (use it for city footage). Returns file paths with size, length and source.",
             {"project": S, "query": S, "kind": S, "count": I, "min_seconds": N, "place": S}, ["project", "query"]),
    "news": (kit.news, "Real TV news clips of THIS case from YouTube (local stations, networks, papers; never re-uploads or other "
             "creators' edits) into <project>/media. query = the case in news words (names, place, year); line = the narration the "
             "clip goes under (the clip is cut where the report's own captions say it); after/before = YYYYMMDD upload-date limits. "
             "Returns each clip with its channel, upload date and what the report says there: show it with F.news({source, dateText}). "
             "Use it before `find` for any real case, person or event.",
             {"project": S, "query": S, "line": S, "count": I, "seconds": N, "after": S, "before": S}, ["project", "query"]),
    "bites": (score.bites, "fed_case, after align and before the plan: put real news SOUND BITES into the voiceover (people speaking with their own sound). "
              "bites = the FULL list [{after: sentence number or the last words of a sentence (0 = before the first), media: a news video in the project, "
              "start, end: seconds in that video (whole sentences), words: what is said, en: the English meaning when the person speaks another language (it becomes the captions)}]. Returns every sentence and bite with its new time; "
              "plan from those. Call it again with the full list to change them.", {"project": S, "bites": A}, ["project", "bites"]),
    "build_cards": (case_cards.build, "fed_case, after align (and bites): turn <project>/cards.json, one row per scene (the words it starts on + what the card shows), into "
                    "plan.json and every scene page, with times, word cues, backs and long cards cut into parts. The rows are in the look's README. It lists every wrong row "
                    "at once and writes nothing until all are right. Change a row and call it again; unchanged scenes keep their clips.", {"project": S}, ["project"]),
    "thumbnail": (thumbnail, "fed_case: youtube/thumbnail_<name>.jpg. picture = a bright scene (file or painted picture's name), lead + shock = the banner's 3-6 words "
                  "(shock in red), tag = the red label, strip = the bottom line, arrow = [x, y, degrees] on 1280x720, zoom/x/y = the crop, name = A, B. "
                  "real_photo=true only for a real photograph (else it is marked ILLUSTRATION).",
                  {"project": S, "picture": S, "lead": S, "shock": S, "tag": S, "strip": S, "name": S, "arrow": A, "zoom": N, "x": N, "y": N, "bright": N,
                   "real_photo": {"type": "boolean"}}, ["project", "picture", "lead", "shock"]),
    "youtube_text": (case_pack.metadata, "fed_case, after join: youtube/metadata.txt with titles, description, chapter times from the plan, sources, music credits, tags and a "
                     "pinned comment. titles = 1-3, best first; opening = the name of the part before the first chapter card; chapters = better names for the chapter cards, "
                     "in order (optional); credits = who the footage and photos belong to.",
                     {"project": S, "titles": A, "description": S, "sources": A, "tags": A, "pinned": S, "opening": S, "chapters": A, "credits": S, "hashtags": A},
                     ["project", "titles", "description", "sources", "tags", "pinned"]),
    "map": (kit.map_svg, "Make a sharp vector map of a region (west/south/east/north in degrees) into <project>/scenes/<name>.svg "
            "(land path #land, country borders #borders) + <name>.json (projection for K.lonlat(proj, lon, lat) to place pins, "
            "labels, routes). Use it for every place the narration names. fill=\"Russia, Ukraine, Crimea\" adds those countries or "
            "regions (provinces, oblasts, states) as their own shapes #f_russia, #f_ukraine, #f_crimea to colour or outline.",
            {"project": S, "name": S, "west": N, "south": N, "east": N, "north": N, "countries": {"type": "boolean"}, "fill": S},
            ["project", "name", "west", "south", "east", "north"]),
    "terrain": (kit.terrain, "Real 3D elevation of a region, land AND seafloor, into <project>/scenes/<name>_dem.png/.json. Draw it "
                "with /agent_kit/looks/doc_teal/terrain3d.js: 3D relief, a water level you can raise or lower (flood, drain), "
                "camera moves, T.screen(lon, lat) for pins. Use it for every sea, coast, valley or mountain the narration names.",
                {"project": S, "name": S, "west": N, "south": N, "east": N, "north": N, "zoom": I},
                ["project", "name", "west", "south", "east", "north"]),
    "satellite": (kit.satellite, "Real satellite picture of a city or place (west/south/east/north in degrees) into "
                  "<project>/scenes/<name>_sat.jpg + <name>_sat.json (projection in frame px for K.lonlat). Use it for every "
                  "downtown, freeway, district or river the narration names (city_lens maps sit on it). style=dark: the dark street "
                  "map instead (the navy line-map ground).",
                  {"project": S, "name": S, "west": N, "south": N, "east": N, "north": N, "zoom": I, "style": S},
                  ["project", "name", "west", "south", "east", "north"]),
    "paint_cast": (paint_cast, "Paint THIS story's own people with Flow (pictures) as pose sheets and cut them into transparent poses for the "
                   "payback look. Write <project>/cast_art.json first (format in the look's README). sample=true paints one sheet of `only` to "
                   "check first. Returns the pose names, what is missing, and a check sheet to open. Painted sheets are kept, so call it again "
                   "for what is missing. If Flow is busy or signed out it says so: go on with the drawn cast.",
                   {"project": S, "only": S, "sample": {"type": "boolean"}}, ["project"]),
    "check_plan": (kit.check_plan, "Step 3. Check <project>/plan.json against the voice before making scenes: timing, scene "
                   "lengths, graphics share (70 %+), bare footage, hooks on spoken words, and names/places/numbers said but not "
                   "shown. Fix every problem it lists, then check again.", {"project": S}, ["project"]),
    "scene": (kit.scene, "Make one clip, exactly `duration` seconds, into <project>/clips/<name>.mp4: from an HTML scene you wrote "
              "(html=scenes/<name>.html, defines window.renderAt(t)), or from media (a video cut from `start`, or a photo with a slow "
              "Ken Burns move), optionally with a transparent overlay_html page drawn on top. grade: doc_teal|city_lens|warm|bw|none. "
              "Always pass `at` (the scene's start in the voice): the page then gets window.WORDS for K.when('word').",
              {"project": S, "name": S, "duration": N, "html": S, "media": S, "start": N, "zoom": N, "pan": S, "grade": S,
               "overlay_html": S, "workers": I, "at": N, "inset": {"type": "boolean"}}, ["project", "name", "duration"]),
    "look": (look, "See your work: a contact sheet of a clip (frames spread over it, or at `times`), or stills of an HTML "
             "scene at `times` (e.g. \"0.5,2,4\") without rendering it, 960 px wide (size=1920 only when you need fine detail). "
             "Always look before moving on.",
             {"path": S, "frames": I, "times": S, "at": N, "duration": N, "size": I}, ["path"]),
    "audit_stills": (kit.audit_stills, "Before render_all (it refuses to start without one): a still of every drawn scene when its "
                     "reveals are done, contact sheets of all of them, and flags for empty frames and page errors. Open EVERY sheet "
                     "and fix what is empty, broken, repeated, wrong (a number or label that differs from the voice) or unrelated to "
                     "its line; then audit again. names=\"s001,s007\" checks only those (does not unlock render_all).",
                     {"project": S, "names": S, "at": N}, ["project"]),
    "render_all": (kit.render_all, "Render EVERY drawn scene of plan.json in one call (scenes/<name>.html, start/end from the plan, "
                   "word times included). Clips whose scene file did not change are kept, so after fixing a few scenes call it "
                   "again. Use it instead of one `scene` call per drawn scene.", {"project": S, "workers": I}, ["project"]),
    "join": (kit.join, "Last step. Join the clips (in order) with the voice, optional music (a file, ducked under the voice) and "
             "sound effects sfx=[{at, sound, db}] (sound: whoosh, impact, riser, transition, ui, text, cinematic, technology, "
             "ambience, or a file) into <project>/final.mp4 at -14 LUFS.",
             {"project": S, "clips": A, "voice": S, "music": S, "music_db": N, "sfx": {"type": "array", "items": {"type": "object"}},
              "out": S, "tail": N, "voice_end": N}, ["project", "clips"]),
}


def handle(msg: dict) -> dict | None:
    mid, method, params = msg.get("id"), msg.get("method", ""), msg.get("params") or {}
    if mid is None:
        return None
    ok = lambda result: {"jsonrpc": "2.0", "id": mid, "result": result}   # noqa: E731
    if method == "initialize":
        return ok({"protocolVersion": params.get("protocolVersion") or PROTOCOL, "capabilities": {"tools": {}},
                   "serverInfo": {"name": "videokit", "version": "1.0"},
                   "instructions": "Call `guide` first (with pack=<look pack>). You make the video yourself: align -> story + plan.json -> check_plan -> scene files -> audit_stills -> render_all -> join."})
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
            res = fn(**args)
            content = res if isinstance(res, list) else [{"type": "text", "text": str(res)}]
            return ok({"content": content, "isError": False})
        except Exception as exc:                         # the error goes back to the AI to read and fix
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
