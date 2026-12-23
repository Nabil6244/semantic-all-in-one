"""Food Files runner: what the app page, make_video and the command line call.

plan(...)   = Generate: voice + word times, director, checker, then Flow makes what is missing (the host pack on the
              first run, scene / photo pictures, icon stickers, the thumbnail picture) and, if asked, the host's talking clips.
render(...) = Render: draw every shot, mix voice + effects + music, write the mp4 and a thumbnail .jpg next to it.
No Gemini. Flow pictures are free; talking clips use Flow video credits (made once, kept in the library).

talking:
  False   the host's set picture with a slow push (no credits)
  "stills" 8 Flow pictures of the host in different poses, cycled on the host shots (no credits: for tests)
  True    3 silent talking loops of the host, reused on every host shot (lips don't follow the words)
  "flow"  every host line spoken by its own Flow clip in his Flow voice (lips match; one clip per <=18 words)

  python -m foodfiles.runner my.csv [--voice file.mp3] [--preview] [--no-flow] [--talking | --flow-voice] [--out video.mp4]
"""
import json
import os
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from prepper_host import flow  # noqa: E402
from foodfiles import check as _check, csvplan, director, host as _host, render as _render, sources  # noqa: E402

EDGE_VOICES = ("en-US-AndrewNeural", "en-US-BrianNeural", "en-US-ChristopherNeural", "en-US-EricNeural", "en-US-GuyNeural")
OUT = ROOT / "out" / "foodfiles"
Stopped = _render.Stopped
TALK_LINES = (
    "Okay, so this one sounds completely made up, but I promise you it is real, and it gets so much worse.",
    "And here's the part nobody tells you, because the company really hoped you would never find out.",
    "So yeah, that actually happened. But believe it or not, this next one is even crazier.",
)
EXTRA_COLS = ("item", "title", "name", "year", "place", "stamp", "note", "rows", "source", "visual")


def size_for(preview):
    return (1280, 720) if preview else (1920, 1080)


def _rows_from_script(text):
    from prepper_host import director as PD
    return [dict({c: "" for c in csvplan.COLS}, line=s, n=i + 1) for i, s in enumerate(PD.sentences(text))]


def _voice(body, voice_file, edge_voice, log):
    from prepper_host import voice as pv
    return pv.from_file(voice_file, log=log) if voice_file else pv.edge(body, edge_voice or EDGE_VOICES[0], log=log)


def _flow_voice(rows, spec, meta, edge_voice, size, title, use_flow, log, cancel, budget=None, my_voice=None, file_vo=None,
                metas=None):
    """Host lines spoken by his own Flow clips (Prepper Host's Flow voice), the rest by Edge or his cloned voice.
    budget: at most this many Flow clips, spent mostly at the start (front_load).
    metas: {pack key: host meta} when the CSV names several hosts; each host line is spoken by its row's host."""
    from prepper_host import flowvoice as fv
    metas = metas or {}
    m_of = lambda r: metas.get(r.get("host")) or meta      # noqa: E731 - the row's own host (CSV host column), else the main one
    rows2 = fv.split_rows(rows, spec)
    prev_n = None
    for r in rows2:                       # pieces after the first keep only the words (cards stay on the first piece)
        if r.get("n") == prev_n and not r.get("say"):     # the rest of a host line after his one 5 s clip: words only
            r.update({c: "" for c in EXTRA_COLS})
        elif r.get("say") and r.get("n") == prev_n:
            r.update({c: "" for c in EXTRA_COLS})
            r["shot"] = "host"
        elif r.get("say") and r.get("shot") == "split" and not r.get("visual"):
            r["shot"] = "host"
        prev_n = r.get("n")
    if budget is not None:
        rows2 = front_load(rows2, rows, spec, budget, log=log)
    jobs, job_host = {}, {}
    for r in rows2:
        if r.get("say"):
            mr = m_of(r)
            k = fv.clip_key(_host.clip_meta(mr), r["line"])
            jobs[k] = fv.clip_prompt(mr, r["line"]) + (" " + _host.SET_LOCK if mr.get("set_image") and not mr.get("background_as_is") else "")
            job_host[k] = mr
    stale = [k for k in jobs if flow.have(k, "mp4") and not _host.fresh(flow.have(k, "mp4"), job_host[k])]
    if stale:
        log(f"food files: {len(stale)} host clip(s) were made with an older face/set of the host; they are made again")
    missing = {k: p for k, p in jobs.items() if not flow.have(k, "mp4") or k in stale}
    log(f"food files: Flow voice: {len(jobs)} host line(s), {len(jobs) - len(missing)} already spoken, {len(missing)} to make")
    if missing and os.environ.get("FOOD_FILES_NO_NEW_CLIPS") == "1":
        log(f"food files: no new Flow clips this run (FOOD_FILES_NO_NEW_CLIPS=1); {len(missing)} line(s) keep his copied voice")
        missing = {}
    if missing and use_flow and not (cancel and cancel()):
        try:
            with flow.Session(log=log) as fs:
                for name in dict.fromkeys(job_host[k]["name"] for k in missing):      # each host's clips with his own pictures and voice
                    if cancel and cancel():
                        break
                    group = {k: p for k, p in missing.items() if job_host[k]["name"] == name}
                    mh = job_host[next(iter(group))]
                    if len(metas) > 1:
                        log(f"food files: {len(group)} clip(s) for host {name}")
                    fs.clips(group, refs=_host.clip_refs(mh), cancel=cancel, voice=fv.flow_voice(mh),
                             clip=fv.ONE_CLIP if not mh.get("background_as_is") else {**fv.ONE_CLIP, "keepBackground": True})   # one 5 s Omni clip per line
        except Exception as e:  # noqa: BLE001 - a missing clip leaves its line on the Edge voice
            log(f"food files: Flow trouble ({type(e).__name__}: {e}); those lines keep the Edge voice")
    clips = {k: flow.have(fv.clip_key(_host.clip_meta(m_of(r)), r["line"]), "mp4") for k, r in enumerate(rows2) if r.get("say")}
    clips = {k: v for k, v in clips.items() if v and _host.fresh(v, m_of(rows2[k]))}     # never a clip with an older face
    cut = [k for k, v in clips.items() if not says_whole(v, rows2[k]["line"])]
    if cut:      # owner, 2026-12-14: "host's words are cut": Flow ran out of time mid-line; his voice reads it whole instead
        log(f"food files: {len(cut)} host clip(s) stop before the end of the line; those lines are read whole in his voice "
            f"over a picture instead of a clip with cut words")
        for k in cut:
            clips.pop(k, None)
    left = sum(1 for r in rows2 if r.get("say")) - len(clips)
    if left:
        log(f"food files: {left} host line(s) on the Edge voice (no Flow clip yet; Generate again to retry)")
    cloned = {}
    if file_vo is not None:     # 'My voiceover file': the owner's recording under every line, his clips changed into it
        clips, cloned, sample = fv.with_voiceover_file(rows2, clips, file_vo, log=log, cancel=cancel)
    else:     # Flow's voice, or the owner's cloned voice: only the main host's clips (another host keeps his own voice)
        others = {k: v for k, v in clips.items() if m_of(rows2[k])["name"] != meta["name"]}
        mine, sample = fv.host_voice(meta, {k: v for k, v in clips.items() if k not in others}, my_voice, log=log, cancel=cancel)
        clips = {**others, **mine}
    if sample and file_vo is None and os.environ.get("FOOD_FILES_NO_CLONE") == "1":
        log("food files: voice clone off (FOOD_FILES_NO_CLONE=1); every line without a clip uses the Edge voice")
    elif sample and file_vo is None:
        try:
            cloned = fv.clone_lines([r["line"] for k, r in enumerate(rows2) if k not in clips], sample, log=log, cancel=cancel)
        except Exception as e:  # noqa: BLE001
            log(f"food files: voice clone not used ({e}); the other lines use the Edge voice")
    # no dead air (owner, 2026-11-22): pauses squeezed, each one inside a clip jump-cut on screen; a pause whose cut would
    # leave a sliver of picture is spared and the voice is built again without cutting it
    spare = {}
    for _pass in range(3):
        vo = fv.build(rows2, clips, edge_voice, log=log, cloned=cloned, tight=True, spare=spare)
        spec = director.direct(rows2, vo["words"], vo["duration"], size=size, host_meta=meta, title=title or "",
                               brand=spec.get("brand") or meta.get("brand") or "FOOD TALKS")
        fv.attach(spec, rows2, vo["said"])
        bad = sliver_cuts(spec, vo.get("cuts") or {})
        if not bad:
            break
        for k, n in bad:
            spare.setdefault(k, set()).add(n)
    n_cuts = jump_cuts(spec, vo["said"], vo.get("cuts") or {})
    if n_cuts:
        log(f"food files: {n_cuts} long pause(s) inside host clips cut out as jump cuts (lips stay in sync)")
    spec["flow_voice"] = {"lines": len(jobs), "spoken": len(clips), "cloned": len(cloned)}
    return rows2, spec, vo


def plan(csv_path=None, script=None, voice_file=None, edge_voice=None, host="theo", talking=False, preview=False,
         sound="music", use_flow=True, title=None, log=print, cancel=None, clip_budget=15, wall_pct=10.0, my_voice=None,
         brand=None):
    problems, rows, thumb_row, text = [], None, None, ""
    if script:
        sp = Path(str(script))
        text = sp.read_text(encoding="utf-8-sig") if "\n" not in str(script) and sp.is_file() else str(script)
        lines = [l.strip() for l in text.strip().splitlines()]
        if title is None and len(lines) > 1 and lines[0] and lines[0][-1] not in ".?!":
            title, text = lines[0], " ".join(lines[1:])
    if csv_path:
        rows, problems = csvplan.read(csv_path)
        thumb_row = next((r for r in rows if r["shot"] == "thumbnail"), None)
        rows = [r for r in rows if r["shot"] != "thumbnail"]
        if title is None:
            title = Path(str(csv_path)).stem.replace("_", " ")
    if not rows:
        if not text.strip():
            raise ValueError("no narration: choose a Food Files CSV or a script")
        rows = _rows_from_script(text)
    main_key, metas = csv_hosts(rows, host or "theo", log=log)     # the CSV's host column: which host says each line
    meta = _host.load(main_key)
    size = size_for(preview)
    placed = bool(csv_path) and csv_places_host(rows, log=log)      # in every host mode, clips or not
    if talking in ("flow", "budget", True) and not placed:
        rows = host_rhythm(rows, log=log, only_empty=bool(csv_path))

    # the host pack comes first: every host picture and clip is made from it
    metas = {k: (meta if k == main_key else _host.load(k)) for k in metas}
    log(f"food files: host: {meta.get('name')}" + (" (his own picture's background)" if meta.get("background_as_is") else ""))
    for k in list(metas):
        mk = metas[k]
        if (not mk.get("portrait") or not mk.get("set_image")) and use_flow and not (cancel and cancel()):
            try:
                with flow.Session(log=log) as fs:
                    metas[k] = _host.make_pack(mk, fs, log=log, cancel=cancel)
            except Exception as e:  # noqa: BLE001
                log(f"food files: Flow could not make the host pack of {mk.get('name')} yet ({type(e).__name__}: {e})")
        if use_flow and metas[k].get("portrait") and not metas[k].get("set_image"):
            log(f"food files: WARNING no set picture for host {metas[k].get('name')} yet, so his clips may each show a different background")
    meta = metas.get(main_key) or meta
    stills = talking == "stills"
    budgeted = talking == "budget"
    if stills:
        talking = False                # no clips at all; the free Edge voice reads every line
    poses = stills or budgeted         # host shots without a clip show his still poses
    if talking and not meta.get("portrait"):
        log("food files: no host portrait yet, so no talking clips this run (host shots use a stand-in)")
        talking = False

    vo = _voice(csvplan.script_of(rows), voice_file, edge_voice, log)
    spec = director.direct(rows, vo["words"], vo["duration"], size=size, host_meta=meta, title=title or "",
                           brand=brand or meta.get("brand") or "FOOD TALKS")
    if talking in ("flow", "budget"):
        from prepper_host import flowvoice as fv
        if voice_file and my_voice == fv.VOICEOVER_FILE:     # the owner's own voiceover stays; his clips change into it
            rows, spec, vo = _flow_voice(rows, spec, meta, edge_voice or EDGE_VOICES[0], size, title, use_flow, log, cancel,
                                         budget=clip_budget if budgeted else None, my_voice=my_voice, file_vo=vo, metas=metas)
        elif voice_file:
            log("food files: your voice file is used as it is, without host clips (pick Host voice: My voiceover file to "
                "have the host speak in it)")
        else:
            rows, spec, vo = _flow_voice(rows, spec, meta, edge_voice or EDGE_VOICES[0], size, title, use_flow, log, cancel,
                                         budget=clip_budget if budgeted else None, my_voice=my_voice, metas=metas)
    if talking not in (True, "stills"):
        n_fit = fit_talk(spec, meta)
        if n_fit:
            log(f"food files: {n_fit} host shot(s) ran past his clip; a picture of the words takes the rest")
        n_still = no_host_stills(spec, meta)
        if n_still:
            log(f"food files: {n_still} host shot(s) without a talking clip show a Flow picture of the line instead of a still of him")
    rep = _check.check(spec)
    for m in rep["repaired"]:
        log(f"  check: {m}")
    for m in rep["problems"]:
        log(f"  check: {m}")
    spec["check"] = rep
    spec["voice_path"] = vo["path"]
    spec["sound"] = sound
    spec["host"] = {k: meta.get(k) for k in ("name", "tagline", "look", "set_image", "portrait", "dir")}

    # thumbnail picture
    if thumb_row:
        tprompt = thumb_row["visual"] or "{host} looking shocked, holding a strange old candy up to the camera"
        tlines = [x.strip() for x in (thumb_row["title"] or title or "").split("|")]
    else:
        tprompt = "{host} looking shocked at the camera, holding up a strange old snack, the studio shelves behind"
        words = re.sub(r"(?i)^the\s+", "", title or "").split()
        tlines = [" ".join(words[:1]).upper(), " ".join(words[1:3]).upper()] if words else ["", ""]
    tfull = _host.expand(tprompt, meta) + ". Photorealistic, bright, high contrast YouTube thumbnail photo, no text."
    tkey = director.key_of(f"{meta['name']}|{tfull}")
    spec["pictures"][tkey] = {"prompt": tfull, "host": True}
    spec["thumbnail"] = {"pic": tkey, "lines": tlines, "visual": tprompt}

    if poses and meta.get("portrait"):
        for k, prompt in _host.pose_jobs(meta).items():
            spec["pictures"].setdefault(k, {"prompt": prompt, "host": True, "pose": True})
    for p in spec["pictures"].values():
        if p.get("prompt"):
            p["prompt"] = _host.expand(p["prompt"], meta)
    real = fetch_real(spec, use_net=use_flow, log=log, cancel=cancel)
    # Flow paints only what has no real source: not pages / clips, not optional photos, not what Commons found
    missing = {k: p for k, p in spec["pictures"].items()
               if p.get("prompt") and not p.get("optional") and not p.get("page") and not p.get("clip")
               and (not flow.have(k) or (p.get("host") and not _host.fresh(flow.have(k), meta)))}
    clips = list(meta.get("talk_clips") or [])
    want_loops = talking is True and len(clips) < 3
    if use_flow and (missing or want_loops) and not (cancel and cancel()):
        try:
            with flow.Session(log=log) as fs:
                hosty = {k: p["prompt"] for k, p in missing.items() if p.get("host")}
                plain = {k: p["prompt"] for k, p in missing.items() if not p.get("host")}
                if hosty and meta.get("portrait"):
                    fs.pictures(hosty, refs=_host.refs(meta), cancel=cancel)
                if plain:
                    fs.pictures(plain, refs=None, cancel=cancel)
                if want_loops:
                    jobs = {f"ff_talk_{meta['name'].lower()}_{i}": (
                        f"Photorealistic video, static medium shot on a tripod. The {meta.get('who') or 'man'} from the reference pictures {_host.place(meta)}. "
                        f"{'She' if meta.get('who') == 'woman' else 'He'} looks straight into the camera and talks with lively natural hand gestures. He says: \"{line}\" "
                        "No music, quiet room tone. No text, no subtitles, no logos.")
                        for i, line in enumerate(TALK_LINES[len(clips):3], len(clips) + 1)}
                    made = fs.clips(jobs, refs=_host.clip_refs(meta), cancel=cancel,
                                    clip={"keepBackground": True} if meta.get("background_as_is") else None)
                    for i, (_k, pth) in enumerate(sorted(made.items()), 1):
                        dst = Path(meta["dir"]) / f"talk_{len(clips) + i}.mp4"
                        if not dst.exists():
                            dst.write_bytes(Path(pth).read_bytes())
                    clips = [str(p) for p in sorted(Path(meta["dir"]).glob("talk_*.mp4"))]
        except Exception as e:  # noqa: BLE001 - the video never stops for Flow
            log(f"food files: Flow trouble ({type(e).__name__}: {e}); stand-ins are used for what is missing")
    have = {k: flow.have(k) for k in spec["pictures"] if flow.have(k)
            and not (spec["pictures"][k].get("host") and not _host.fresh(flow.have(k), meta))}   # older face: left out
    clips = {k: flow.have(k, "mp4") for k, p in spec["pictures"].items() if p.get("clip") and flow.have(k, "mp4")}
    left = [k for k, p in spec["pictures"].items() if k not in have and k not in clips and not p.get("optional")]
    credits(spec)
    if poses:
        assign_stills(spec, sorted(k for k, p in spec["pictures"].items() if p.get("pose") and k in have))
    if talking is True and clips:
        rnd = random.Random(11)
        for s in spec["shots"]:
            if s["kind"] in ("host", "split", "pip") and not s.get("talk"):
                s["talk"] = clips[rnd.randrange(len(clips))]
                s["talk_at"] = round(rnd.uniform(0, 1.0), 2)
    n_fill = fill_missing(spec, have)
    if n_fill:
        log(f"food files: {n_fill} shot(s) without their own picture show a nearby picture (never the host's)")
    # a missing picture never shows the host's set picture or portrait: that is a still of him (owner, 2026-12-07)
    spec["assets"] = {"pictures": have, "clips": clips, "fallback": _stand_in(size)}
    spec["real"] = real
    try:   # Wall Moments (as in War / Aviation): about 10 % of the film on the evidence wall, where numbers and twists pile up
        from . import wall_moments as _wall
        _wall.plan(spec, vo["words"], pct=wall_pct, log=log, theme=meta.get("wall_theme"))
    except Exception as e:  # noqa: BLE001 - the video never stops for the wall
        spec.pop("wall", None)
        log(f"food files: wall moments skipped ({type(e).__name__}: {e})")
    for p in problems:
        log(f"  CSV: {p}")
    if left:
        log(f"food files: {len(left)} picture(s) not made by Flow yet: stand-ins used (Generate again to retry)")
    kinds = {}
    for s in spec["shots"]:
        kinds[s["kind"]] = kinds.get(s["kind"], 0) + 1
    return {"spec": spec, "title": title or "", "seconds": spec["duration"], "shots": len(spec["shots"]), "kinds": kinds,
            "pictures": len(have), "missing": len(left), "problems": problems + rep["problems"], "check": rep["stats"],
            "talking": bool(talking and (clips or spec.get("flow_voice")))}


EDGE = 0.6   # a cut this close to a shot's edge moves the edge instead of making a sliver


ZONE_A = (150.0, 0.18)    # the opening: the first 150 s (or 18 %) - most of the clip budget goes here
ZONE_C = 0.60             # the last 40 %: almost no clips
SHARES = (0.6, 0.3, 0.1)  # how the budget is split between the opening, the middle and the end
GRAVE = re.compile(r"\b(died|dead|death|deaths|dying|killed|kill|sick|ill|poison\w*|hospital\w*|cancer|paraly\w*|"
                   r"suicide|life|lives|coffin|agony|kidney|failure|jaw|skull|choked|funeral|murder\w*|damage\w*|harm\w*|hurt|"
                   r"injur\w*|victim\w*|tragic|tragedy|blind\w*|burn\w*|toxic|ruin\w*|suffer\w*|lost|crippl\w*|"
                   r"vomit\w*|seizure\w*|scar\w*|disaster|outbreak|epidemic|grief|mourn\w*|buried|bury)\b", re.I)
TWIST = re.compile(r"(here'?s the|it gets worse|but then|turned out|weird|nobody knew|shock|!)", re.I)


OPEN_WORDS = 170          # about the first minute of speech (172 wpm)
OPEN_GAP = 50             # in it, the host is back on screen at least every ~50 words (~18 s)


def says_whole(clip, line, heard=None, length=None):
    """False when a Flow clip cuts the host's line: the last words of the line are not heard, or he is still speaking when
    the clip ends. True when it cannot tell (no Whisper): the clip is then used as before."""
    from prepper_host import flowvoice as fv
    try:
        words = fv.heard(clip) if heard is None else heard
    except Exception:  # noqa: BLE001
        return True
    want = [fv._tokn(w) for w in str(line).split() if fv._tokn(w)]
    if not words or len(want) < 3:
        return True
    toks = [w[0] for w in words]
    tail = want[-2:]
    import difflib
    def near(t):
        return any(t == x or (len(t) > 3 and difflib.SequenceMatcher(None, t, x).ratio() >= 0.75) for x in toks)
    if not any(near(t) for t in tail):      # neither of his last two words is in the clip: he never got there
        return False
    if length is None:
        length = _clip_len(clip)
    if length and words[-1][2] >= length - 0.08 and near(want[-1]) is False:
        return False                        # still talking at the very end of the clip
    return True


def _host_key(name):
    """A CSV host cell ("Mia", "mia", "Saad Ali") -> the host's pack key, or None when no such host is on this Mac."""
    raw = str(name or "").strip()
    if not raw:
        return None
    key = re.sub(r"[^a-z0-9]+", "_", raw.lower()).strip("_")
    if key == "theo" or _host.pack_dir(key).is_dir() or (_host.SHIPPED / key).is_dir():
        return key
    for root in (_host.HOSTS, _host.SHIPPED):
        for d in sorted(root.glob("*")) if root.is_dir() else []:
            try:
                nm = json.loads((d / "host.json").read_text(encoding="utf-8")).get("name", "") if (d / "host.json").is_file() else ""
            except (OSError, ValueError):
                nm = ""
            if nm and re.sub(r"\s+", " ", nm).strip().lower() == re.sub(r"\s+", " ", raw).lower():
                return d.name
    return None


def csv_hosts(rows, default="theo", log=print):
    """The CSV drives the hosts (owner, 2026-12-14): a `host` column names who says each line, so the CSV decides how many
    hosts the video has. Rows without a name get the first host the CSV names (the page's host when it names none).
    Every row gets r["host"] = its pack key. -> (main key, {key: None} of every host used, in order)."""
    rows = rows or []
    named, unknown = [], []
    for r in rows:
        cell = str(r.get("host") or "").strip()
        if not cell:
            continue
        k = _host_key(cell)
        if k:
            named.append(k)
            r["host"] = k
        else:
            if cell not in unknown:
                unknown.append(cell)
            r["host"] = ""
    if unknown:
        log(f"food files: host(s) not found on this Mac: {', '.join(unknown)} (upload them on the page); "
            f"their lines go to the main host")
    main = named[0] if named else (default or "theo")
    for r in rows:
        if not r.get("host"):
            r["host"] = main
    used = list(dict.fromkeys([main] + named))
    if len(used) > 1:
        log(f"food files: {len(used)} hosts from the CSV: {', '.join(used)}")
    return main, {k: None for k in used}


HOSTY = ("host", "split", "pip")


def csv_places_host(rows, log=print):
    """True when the CSV itself decides where the host is (it has a host / split / pip row, or names every shot): he is then
    on screen ONLY on those rows (owner 2026-12-23: a `scene` row had become a third host clip). The other rows are marked
    no_host, so an empty shot becomes a picture."""
    placed = sum(1 for r in rows if r.get("shot") in HOSTY)
    if not placed and not all(r.get("shot") for r in rows):
        return False
    for r in rows:
        if r.get("shot") not in HOSTY:
            r["no_host"] = True
    log(f"food files: the host is on the CSV's own {placed} host row(s) only")
    return True


def host_rhythm(rows, log=print, only_empty=False):
    """Retention rhythm for host-led films (owner, 2026-11-30): the host's face opens the film, comes back every ~18 s in
    the first minute, and right after every #N item card. Only rows with no card of their own (an empty shot or a plain
    scene picture) become host rows; a first line that carries a card is cut in two at a comma or dash, the host saying
    the first half, the card staying on the second. The words never change.
    only_empty (a CSV): a shot the CSV names is never changed; only empty ones can become host rows."""
    if not rows:
        return rows
    first = rows[0]
    if first.get("shot") != "host" and not (only_empty and first.get("shot")):
        bare = not first.get("shot") and not any(first.get(c) for c in EXTRA_COLS)
        if bare or first.get("shot") == "scene":
            first.update({c: "" for c in EXTRA_COLS}) if not bare else None
            first["shot"] = "host"
        else:
            words = first["line"].split()
            cuts = [i + 1 for i, w in enumerate(words[:-4]) if i >= 4 and w[-1:] in (",", "—", ";", ":")]
            if cuts:
                k = min(cuts, key=lambda i: abs(i - len(words) / 2))
                head = dict({c: "" for c in first}, line=" ".join(words[:k]), shot="host", host=first.get("host", ""))
                first["line"] = " ".join(words[k:])
                rows.insert(0, head)
            else:
                log("food files: the first line keeps its card (no place to cut it for the host)")
    said, last_host, fixed = 0, 0, 0
    teasers = director.teaser_rows(rows)      # cold-open lines that name an item show its photo, not the host
    for i, r in enumerate(rows):
        n = len(r["line"].split())
        free = r.get("shot") in (("",) if only_empty else ("", "scene")) and not r.get("item") and not (r.get("shot") == "" and any(
            r.get(c) for c in ("title", "rows", "stamp", "place"))) and i not in teasers
        after_item = i > 0 and bool(rows[i - 1].get("item"))
        if r.get("shot") == "host":
            last_host = said
        elif free and (after_item or (said < OPEN_WORDS and said - last_host >= OPEN_GAP)):
            r.update({c: "" for c in EXTRA_COLS if c not in ("note", "name")})
            r["shot"] = "host"
            last_host = said
            fixed += 1
        said += n
    if fixed:
        log(f"food files: host rhythm: the host opens the film and {fixed} more line(s) became host lines "
            f"(every ~{OPEN_GAP} words in the first minute, and after each #N card)")
    return rows


def front_load(rows2, rows, spec, budget, log=print):
    """Spend at most `budget` Flow clips, mostly at the start (owner, 2026-11-22: fewest Flow videos, more at the start,
    less at the end). Opening lines in order, then the shortest punchiest lines of the middle and the end. A host line
    without a clip keeps his voice (copied from his clips); in the second half it becomes a free Flow picture of what the
    line says, earlier it shows a still pose of him."""
    dur = max(1.0, float(spec.get("duration") or 1.0))
    t_of_n = {}
    for s in spec["shots"]:
        n = rows[s["row"]].get("n") if s.get("row") is not None and s["row"] < len(rows) else None
        if n is not None:
            t_of_n.setdefault(n, s["t0"])
    last_t = 0.0                                  # a line whose shot was merged into its neighbour: the time before it
    for r in rows:
        if r.get("n") in t_of_n:
            last_t = t_of_n[r["n"]]
        else:
            t_of_n[r.get("n")] = last_t
    lines = {}                                    # one choice per spoken line (all of its clip pieces together)
    for i, r in enumerate(rows2):
        if r.get("say"):
            lines.setdefault(r.get("n"), []).append(i)
    a_end = max(ZONE_A[0], dur * ZONE_A[1])

    def zone(n):
        t = t_of_n.get(n, 0.0)
        return 0 if t < a_end else (2 if t > dur * ZONE_C else 1)

    quota = [int(round(budget * x)) for x in SHARES]
    quota[0] += budget - sum(quota)
    chosen, spent = set(), 0
    for z in (0, 1, 2):
        cands = [n for n in lines if zone(n) == z]
        cands.sort(key=(lambda n: t_of_n.get(n, 0)) if z == 0 else (lambda n: (len(lines[n]), len(" ".join(
            rows2[i]["line"] for i in lines[n]).split()))))
        room = quota[z] + (budget - spent - sum(quota[z:]))      # what an earlier zone did not use rolls forward
        for n in cands:
            cost = len(lines[n])
            if cost <= room and spent + cost <= budget:
                chosen.add(n)
                room -= cost
                spent += cost
    late = 0
    for n, idx in lines.items():
        if n in chosen:
            continue
        z = zone(n)
        for i in idx:
            rows2[i]["say"] = False
        if z == 2 or (z == 1 and late % 2):       # the second half (and every other middle line): a picture of the words
            first = rows2[idx[0]]
            if not first.get("visual") and first.get("shot") in ("", "host", "split", "pip"):
                for i in idx:
                    rows2[i]["shot"] = "scene"
        if z >= 1:
            late += 1
    log(f"food files: Flow clip budget {budget}: {spent} clip(s) for {len(chosen)} of {len(lines)} host line(s) "
        f"(opening first); the other host lines keep his voice")
    return rows2


def pose_for(line, poses, last=None, near=""):
    """A host pose that fits the line: never laughing on deaths or illness. `near` = the lines around it: a short line
    inside a grave story ("Still, the damage was done.") is grave too, even with no grave word of its own."""
    by = {int(re.search(r"(\d+)$", k).group(1)) - 1: k for k in poses if re.search(r"(\d+)$", k)}
    if not by:
        return poses[0] if poses else None
    l = str(line or "")
    grave = bool(GRAVE.search(l) or GRAVE.search(str(near or "")))
    if grave:
        pref = [1, 7, 0]                 # leaning in serious, arms crossed, plain talking
    elif TWIST.search(l):
        pref = [2, 4, 1]                 # shocked, pointing, leaning in
    elif l.strip().endswith("?"):
        pref = [5, 0, 2]                 # shrug, talking, shocked
    elif len(l.split()) <= 8:
        pref = [3, 4, 0]                 # a short dry line: laughing, pointing, talking
    else:
        pref = [0, 6, 4, 1]              # talking, holding the bottle, pointing, leaning in
    opts = [by[i] for i in pref if i in by]
    if not grave:                          # any other pose before repeating one (never a laugh on a grave line)
        opts += [k for i, k in sorted(by.items()) if k not in opts]
    else:
        opts += [k for i, k in sorted(by.items()) if k not in opts and i != 3]
    opts = opts or list(by.values())
    for k in opts:
        if k != last:
            return k
    return opts[0]


def no_host_stills(spec, meta=None):
    """Owner (2026-11-23, said many times): never a still picture of the host, it looks fake. He is on screen only in his own
    talking clips; every other host shot shows a Flow picture of what the line says."""
    rows = spec.get("rows") or []
    n = 0
    seen = {}                       # pictures already used per row: each piece of a line gets a new one
    for s in spec["shots"]:
        if s.get("pic") and s.get("row") is not None:
            seen.setdefault(s["row"], set()).add(s["pic"])
    for s in spec["shots"]:
        if s["kind"] in ("host", "split", "pip") and not s.get("talk"):
            r = rows[s["row"]] if s.get("row") is not None and s["row"] < len(rows) else None
            if r is None:
                continue
            s["kind"] = "scene"
            s["pic"] = _new_pic(spec, s["row"], r, meta, seen)
            s.pop("punch", None)
            s.pop("still", None)
            n += 1
    return n


def _new_pic(spec, k, r, meta, seen):
    """A Flow picture of row r's words that row k has not shown yet."""
    return director.fresh_pic(r, spec.setdefault("pictures", {}), meta, seen.setdefault(k, set()))


def _clip_len(path, _memo={}):
    if path not in _memo:
        try:
            out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                                 capture_output=True, text=True, timeout=30).stdout.strip()
            _memo[path] = float(out)
        except (ValueError, OSError, subprocess.SubprocessError):
            _memo[path] = None
    return _memo[path]


def fit_talk(spec, meta=None, clip_len=_clip_len):
    """A host shot never runs past the end of his clip: the renderer would then show a frozen frame or his set picture,
    a still of him (owner, 2026-12-07: "host images are also showing in the video"). The part after his clip ends
    shows a Flow picture of the words instead; a shot that starts after the clip's end becomes that picture whole."""
    rows = spec.get("rows") or []
    seen = {}
    for s in spec["shots"]:
        if s.get("pic") and s.get("row") is not None:
            seen.setdefault(s["row"], set()).add(s["pic"])
    out, n = [], 0
    for s in spec["shots"]:
        clip = s.get("talk")
        if not clip or s.get("talk_loop", True) or s["kind"] not in ("host", "split", "pip"):
            out.append(s)
            continue
        length = clip_len(clip)
        k = s.get("row")
        r = rows[k] if k is not None and k < len(rows) else None
        if length is None or r is None:
            out.append(s)
            continue
        left = length - float(s.get("talk_at") or 0.0)
        if s["t1"] - s["t0"] <= left + 0.1:
            out.append(s)
            continue
        cut = round(s["t0"] + max(0.0, left), 3)
        pic = _new_pic(spec, k, r, meta, seen)
        if cut - s["t0"] < 0.4:            # nothing of the clip left: the whole shot is the picture
            for x in ("talk", "talk_at", "talk_loop", "punch"):
                s.pop(x, None)
            s.update(kind="scene", pic=pic)
            out.append(s)
        else:
            tail = {k2: v for k2, v in s.items() if k2 not in ("talk", "talk_at", "talk_loop", "punch", "banner", "person")}
            tail.update(t0=cut, kind="scene", pic=pic, caps=[c for c in s.get("caps", []) if c["t1"] > cut])
            s["caps"] = [c for c in s.get("caps", []) if c["t0"] < cut]
            s["t1"] = cut
            out += [s, tail]
        n += 1
    spec["shots"] = out
    return n


def fill_missing(spec, have):
    """A shot whose picture Flow / Commons did not make shows the nearest picture that was made (not the one right
    before or after it), never the host's set picture."""
    shots = spec["shots"]
    n = 0
    for i, s in enumerate(shots):
        if not s.get("pic") or s["pic"] in have or s["kind"] not in ("scene", "photo", "split", "pip"):
            continue
        near = [shots[j].get("pic") for j in (i - 1, i + 1) if 0 <= j < len(shots)]
        for d in range(2, len(shots)):
            got = next((shots[j]["pic"] for j in (i - d, i + d) if 0 <= j < len(shots) and shots[j].get("pic") in have
                        and shots[j]["pic"] not in near), None)
            if got:
                s["pic"] = got
                n += 1
                break
    return n


def assign_stills(spec, poses):
    """Host shots without a talking clip show one of the host's pose pictures, matched to the line's mood and never the
    same one twice in a row."""
    if not poses:
        return 0
    rows = spec.get("rows") or []
    last, n = None, 0
    for s in spec["shots"]:
        if s["kind"] in ("host", "split", "pip") and not s.get("talk"):
            r = s.get("row")
            line = rows[r]["line"] if r is not None and r < len(rows) else ""
            near = " ".join(str(rows[j].get("line") or "") for j in ((r - 1, r + 1) if r is not None else ())
                            if 0 <= j < len(rows))
            k = pose_for(line, poses, last, near)
            s["still"] = k
            last = k
            n += 1
    return n


MIN_PIECE = 1.2   # no jump-cut piece of the host shorter than this


def sliver_cuts(spec, cuts):
    """[(row, pause index)] of cuts that would leave a host piece between EDGE and MIN_PIECE long (a flicker)."""
    bad = []
    for k, row_cuts in cuts.items():
        last = {}
        for tc, _skip, n in row_cuts:
            s = next((s for s in spec["shots"] if s.get("row") == k and s.get("talk") and s["t0"] < tc < s["t1"]), None)
            if s is None:
                continue
            if id(s) in last and tc - last[id(s)] < MIN_PIECE:   # two cuts too close inside one shot: a flicker between them
                bad.append((k, n))
            else:
                last[id(s)] = tc
    return bad


def jump_cuts(spec, said, cuts):
    """Pauses squeezed out of a host clip's sound are cut out of its picture too: the host shot splits at each cut, the
    piece after it starts the clip that much later and is framed tighter (a jump cut), so his lips match his words."""
    shots = spec["shots"]
    made = 0
    for k, row_cuts in cuts.items():
        if k not in said:
            continue
        _clip, at, row_t0 = said[k]
        for tc, _skip, *_n in row_cuts:
            i = next((j for j, s in enumerate(shots) if s.get("row") == k and s.get("talk") and s["t0"] < tc < s["t1"]), None)
            if i is None:
                continue
            s = shots[i]
            if tc - s["t0"] < MIN_PIECE and i > 0:     # near the start: the shot before runs on to the cut
                shots[i - 1]["t1"] = round(tc, 3)
                s["t0"] = round(tc, 3)
            elif s["t1"] - tc < MIN_PIECE and i + 1 < len(shots):   # near the end: the next shot starts at the cut
                shots[i + 1]["t0"] = round(tc, 3)
                s["t1"] = round(tc, 3)
            else:
                tail = dict(s, t0=round(tc, 3), punch=not s.get("punch"))
                tail["caps"] = [c for c in s.get("caps", []) if c["t1"] > tc]
                s["caps"] = [c for c in s.get("caps", []) if c["t0"] < tc]
                s["t1"] = round(tc, 3)
                shots.insert(i + 1, tail)
            made += 1
        # every talking shot of the row plays its clip from where the squeezed sound is
        for s in shots:
            if s.get("row") == k and s.get("talk"):
                skipped = sum(c[1] for c in row_cuts if c[0] <= s["t0"] + 1e-3)
                s["talk_at"] = round(max(0.0, at + (s["t0"] - row_t0) + skipped), 3)
    return made


def fetch_real(spec, use_net=True, log=print, cancel=None):
    """Real imagery first (Phase 1): Commons photos, page screenshots, news / TV clips; each kept in the library."""
    got = {"commons": 0, "pages": 0, "clips": 0, "misses": 0}
    if not use_net:
        return got
    for k, p in spec["pictures"].items():
        if cancel and cancel():
            break
        r = None
        if p.get("page"):
            r = sources.page(k, p["page"], log=log)
            got["pages" if r else "misses"] += 1
        elif p.get("clip"):
            r = sources.clip(k, p["clip"], p.get("words", ""), log=log)
            got["clips" if r else "misses"] += 1
        elif p.get("find"):
            r = sources.commons(k, p["find"], log=log)
            got["commons" if r else "misses"] += 1
    log(f"food files: real imagery: {got['commons']} Commons photo(s), {got['pages']} page(s), {got['clips']} clip(s); "
        f"{got['misses']} not found (Flow or the typed card stands in)")
    return got


def credits(spec):
    """Each shot that shows a real photo / page / clip carries its credit line (unless the CSV wrote one)."""
    for s in spec["shots"]:
        if s.get("source"):
            continue
        for key, ext in ((s.get("clip"), "mp4"), (s.get("page"), "png"), (s.get("pic"), "png"),
                         ((s.get("card") or {}).get("pic"), "png")):
            m = sources.meta(key, ext) if key else None
            if m and m.get("credit") and flow.have(key, ext):
                s["source"] = m["credit"]
                break


def _stand_in(size):
    """A plain studio-coloured frame used where a picture is missing (so the video never stops)."""
    p = OUT / "stand_in.png"
    if not p.is_file():
        from foodfiles import cards
        OUT.mkdir(parents=True, exist_ok=True)
        cards.background(size, "dark").convert("RGB").save(p)
    return str(p)


def save(spec, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(spec, indent=1), encoding="utf-8")
    tmp.replace(path)
    return path


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def refresh_assets(spec):
    pics = spec.setdefault("assets", {}).setdefault("pictures", {})
    clips = spec["assets"].setdefault("clips", {})
    for k, p in spec.get("pictures", {}).items():
        if k not in pics and flow.have(k):
            pics[k] = flow.have(k)
        if p.get("clip") and not p.get("still_chosen") and k not in clips and flow.have(k, "mp4"):   # still_chosen: picked in the Visuals tab
            clips[k] = flow.have(k, "mp4")
    credits(spec)
    return spec


def render(spec, out, progress=None, cancel=None, log=print, workers=None):
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    say = progress or (lambda f, m="": None)
    spec = refresh_assets(spec)
    with tempfile.TemporaryDirectory() as wd:
        silent, wav = Path(wd) / "picture.mp4", Path(wd) / "mix.wav"
        _render.render_picture(spec, spec["assets"], silent, workers=workers, cancel=cancel,
                               progress=lambda f, m: say(0.02 + 0.9 * f, m))
        if cancel and cancel():
            raise Stopped("Stopped.")
        say(0.93, "mixing the sound")
        rep = _render.mix(spec, wav, sound=spec.get("sound", "music"))
        log(f"food files: mix peak {rep['peak_db']} dBFS")
        say(0.97, "writing the video")
        part = out.with_name(out.stem + ".part.mp4")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent), "-i", str(wav), "-map", "0:v", "-map", "1:a",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(part)],
                       check=True, timeout=3600)
        part.replace(out)
    th = spec.get("thumbnail") or {}
    tp = spec["assets"]["pictures"].get(th.get("pic"))
    thumb = None
    try:
        thumb = str(_render.thumbnail(tp, th.get("lines") or [], out.with_suffix(".jpg")))
    except Exception as e:  # noqa: BLE001
        log(f"food files: thumbnail not made ({e})")
    say(1.0, "done")
    return {"video": str(out), "seconds": spec["duration"], "thumbnail": thumb}


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Food Files video from a CSV or a script")
    ap.add_argument("source")
    ap.add_argument("--voice")
    ap.add_argument("--edge", default=EDGE_VOICES[0])
    ap.add_argument("--host", default="theo")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--talking", action="store_true", help="3 silent talking loops on host shots")
    ap.add_argument("--flow-voice", action="store_true", help="host lines spoken by his own Flow clips (lips match)")
    ap.add_argument("--stills", action="store_true", help="free test mode: Flow pictures of the host instead of clips")
    ap.add_argument("--clips", type=int, help="Flow voice with at most this many clips, most of them at the start")
    ap.add_argument("--no-flow", action="store_true")
    ap.add_argument("--plan-only", action="store_true")
    ap.add_argument("--brand", help="the title card's bottom line (default FOOD TALKS)")
    ap.add_argument("--sound", default="music", choices=("voice", "fx", "music"))
    ap.add_argument("--out")
    ap.add_argument("--wall", type=float, default=10.0, help="Wall Moments share of the film in %% (0 = off)")
    a = ap.parse_args(argv)
    src = Path(a.source)
    is_csv = src.suffix.lower() == ".csv"
    r = plan(csv_path=str(src) if is_csv else None, script=None if is_csv else str(src), voice_file=a.voice, edge_voice=a.edge,
             host=a.host, talking=("budget" if a.clips else "flow") if (a.flow_voice or a.clips) else ("stills" if a.stills else a.talking),
             clip_budget=a.clips or 15, preview=a.preview, sound=a.sound,
             use_flow=not a.no_flow, wall_pct=a.wall, brand=a.brand)
    print(json.dumps({k: v for k, v in r.items() if k != "spec"}))
    out = a.out or str(OUT / f"{re.sub(r'[^A-Za-z0-9]+', '_', src.stem)}.mp4")
    save(r["spec"], Path(out).with_suffix(".plan.json"))
    if a.plan_only:
        return
    res = render(r["spec"], out, progress=lambda f, m="": print(f"{int(f * 100)}% {m}", flush=True))
    print(json.dumps(res))


if __name__ == "__main__":
    main()
