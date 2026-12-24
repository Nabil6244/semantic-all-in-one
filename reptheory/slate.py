"""Slate (theme "slate"): hand-inked graphic-novel technical illustrations on a matte slate wall, with HUD graphics printed into the empty side of the picture.

Built from the owner's spec (2026-12-24). It shares the Rep Theory page, voice alignment, Flow pictures, sound mix and frame workers, but plans, checks and draws on its own: none of Rep Theory's
automatic cards, arrows, transcript words, trainee art or 3D body can appear here. Everything on screen comes from the scenes CSV; the CSV is required.

  plan()            rows -> beats (short rows joined, sides alternated, long beats re-framed), then check(): a broken rule stops the run BEFORE any picture is made
  check_pictures()  every picture is there, landscape, without black borders, with a clean HUD side: a broken rule stops the run before a frame is drawn
  draw_frame()      one frame from the plan alone (parallel_draw.py calls it through engine.draw_frame)"""
from __future__ import annotations
import hashlib, json, math, os, re, shutil, subprocess, tempfile, time
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
from PIL import Image, ImageDraw

from . import theme as T

# ---- tokens -------------------------------------------------------------------------------------------------------------------------------------------------------------
SLATE, PANEL, STROKE = (47, 54, 58), (36, 42, 46, 219), (234, 230, 223, 46)
BONE, MUTED, RED, TEAL = (234, 230, 223), (154, 165, 171), (196, 75, 59), (92, 142, 137)
TRACK = (234, 230, 223, 36)
SEM = {"bad": RED, "good": TEAL, "neutral": BONE}
EYEBROWS = {"MECHANISM": None, "TEST": None, "DATA": None, "TRAP": "bad", "PROTOCOL": "good"}      # the tone an eyebrow demands
SHOTS = ("wide", "medium", "close", "xray", "split", "macro")
SHOT_TEXT = {"wide": "Wide establishing shot of the whole scene", "medium": "Medium shot of the posture or action in profile", "close": "Tight close-up of the detail",
             "xray": "Medium shot", "split": "", "macro": ""}
METER_LABELS, METER_LEVELS = ("LOAD", "TORQUE", "TENSION", "FATIGUE"), {"low": 0.28, "optimal": 0.58, "high": 0.8, "overload": 0.95}

BASE_PROMPT = ("16:9 full-bleed graphic-novel technical illustration, clean varied-weight black ink outlines, fine anatomical cross-hatching, muted flat cel shading, subtle matte paper grain "
               "texture, desaturated charcoal-slate background (#2F363A), realistic grounded proportions, muted brick-red (#C44B3B) highlight ONLY for strain/error, muted sage-teal (#5C8E89) "
               "highlight ONLY for stability/correct mechanics, no text, no watermarks, no pure black borders.")
MOD = {"hud_right": "Subject positioned on the left third of the 16:9 frame; right 40% is clean, open, uncluttered matte charcoal-slate wall texture for graphic overlays.",
       "hud_left": "Subject positioned on the right third of the 16:9 frame; left 40% is clean, open, uncluttered matte charcoal-slate wall texture for graphic overlays.",
       "split": ("Side-by-side 16:9 split-screen composition divided cleanly down the center; left panel shows strained/wrong posture with subtle brick-red tension highlight, right panel shows "
                 "upright/correct posture with subtle sage-teal stability highlight."),
       "wide": "Subject centered in a low-contrast monochrome environment that fills the whole frame edge to edge.",
       "macro": "Tight scientific cross-section diagram in the exact same hand-inked comic illustration style on matte charcoal-slate background."}
XRAY = "Translucent anatomical X-ray cutaway painted directly over the clothed figure showing bone-white spine/joints and {c} deep muscle fibers."
TONE_TEXT = {"bad": "This beat shows strain or an error: any highlight is brick-red, no teal.", "good": "This beat shows correct mechanics: any highlight is sage-teal, no red.",
             "neutral": "No coloured highlight in this beat."}

NO_MARKS = "No guide lines, no alignment or measuring lines, no arrows, no crosshairs, no construction marks: only the drawn figure and its setting."      # the first Flow samples (2026-12-24) drew plumb lines and small arrows on their own

# ---- limits -------------------------------------------------------------------------------------------------------------------------------------------------------------
MIN_BEAT, TARGET_MAX, HOLD_MAX = 4.0, 6.0, 7.0
SIDE_RUN = 3            # the HUD never stays on one side for more than this many HUD beats
CHAPTER_S, NEXT_S = 3.5, 3.0
BANNED_STYLE = re.compile(r"\b(photo(?:s|graph\w*|real\w*)?|stock (?:footage|image|photo)|stick[- ]?figures?|vector|clip[- ]?art|icons?|emoji|3d|cgi|octane|z-anatomy|render(?:ed|ing)?)\b", re.I)
SIDE_WORDS = re.compile(r"\b(?:on|in|to|at) the (?:left|right)(?: (?:side|third|half))?(?: of the (?:frame|picture|image))?\b", re.I)
DANGLING = {"A", "AN", "THE", "OF", "TO", "AND", "OR", "BUT", "WITH", "FOR", "FROM", "IN", "ON", "AT", "BY", "AS", "THAT", "THIS", "IS", "ARE", "WAS", "IF", "SO", "THAN", "THEN", "BECAUSE", "WHEN",
            "TYPICALLY", "USUALLY", "VERY", "JUST"}
NUM = re.compile(r"\d+(?:[.,]\d+)?(?:\s*[-\u2013]\s*\d+(?:[.,]\d+)?)?")
_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = {w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}

class SlateError(ValueError):
    """The video breaks the Slate rules: nothing was made. The message lists every problem with its CSV row."""

def _norm_num(s: str) -> str: return re.sub(r"\s*[-\u2013]\s*", "-", s.replace(",", "")).strip()
def numbers(s: str) -> List[str]: return [_norm_num(m) for m in NUM.findall(s or "")]

def spoken_numbers(text: str) -> set:
    """Every number the narration says, digits or words ("twenty five" -> 25, "a hundred" -> 100)."""
    out = {p for n in numbers(text) for p in n.split("-")}; cur = None
    for w in re.findall(r"[a-z]+", (text or "").lower()) + [""]:
        if w in _TENS: out |= {str(cur)} if cur is not None else set(); cur = _TENS[w]; out.add(str(cur))
        elif w in _ONES:
            v = _ONES.index(w); cur = cur + v if cur and cur % 10 == 0 and cur < 100 and 0 < v < 10 else v; out.add(str(cur))
        elif w == "hundred": cur = (cur or 1) * 100; out.add(str(cur))
        elif w == "thousand": cur = (cur or 1) * 1000; out.add(str(cur))
        elif w == "half": out.add("50"); cur = None
        elif w != "and": cur = None
    return out

# ---- rows -> beats -----------------------------------------------------------------------------------------------------------------------------------------------------
def parse_widget(cell: str) -> Optional[dict]:
    """"ring: 20 SEC" | "meter: TORQUE | overload" | "check: LEVEL SHOULDERS | TIGHT CORE" | "split: WRONG | RIGHT". Raises ValueError with what is wrong."""
    cell = (cell or "").strip()
    if not cell: return None
    kind, sep, rest = cell.partition(":"); kind = kind.strip().lower(); parts = [p.strip().upper() for p in rest.split("|") if p.strip()]
    if not sep or not parts: raise ValueError(f'graphic "{cell}" is not "kind: content"')
    if kind == "ring":
        m = re.fullmatch(r"(" + NUM.pattern + r")\s*(%|SEC|MIN|SECONDS?|MINUTES?)", parts[0])
        if len(parts) != 1 or not m: raise ValueError(f'ring "{rest.strip()}" must be one time or percentage, like "20 SEC", "4-8 MIN" or "80 %"')
        return {"kind": "ring", "value": m.group(1).replace("-", "\u2013").replace(" ", ""), "unit": {"%": "%", "S": "SEC", "M": "MIN"}[m.group(2)[0]]}
    if kind == "meter":
        if len(parts) != 2 or parts[0] not in METER_LABELS or parts[1].lower() not in METER_LEVELS: raise ValueError(f'meter must be one of {", ".join(METER_LABELS)} | one of {", ".join(METER_LEVELS)}')
        return {"kind": "meter", "label": parts[0], "level": parts[1].lower()}
    if kind == "check":
        if len(parts) > 3 or any(not 2 <= len(p.split()) <= 4 for p in parts): raise ValueError("a checklist has at most 3 items of 2 to 4 words each")
        return {"kind": "check", "items": parts}
    if kind == "split":
        if len(parts) != 2 or any(len(p.split()) > 3 for p in parts): raise ValueError('split needs two headers of at most 3 words, like "WRONG | RIGHT"')
        return {"kind": "split", "heads": parts}
    raise ValueError(f'unknown graphic "{kind}" (ring, meter, check or split)')

def headline_problem(head: str, text: str) -> str:
    """Why this headline is not a complete 2 to 4 word idea ("" = fine)."""
    ws = head.split()
    if not 2 <= len(ws) <= 4: return f'headline "{head}" must be 2 to 4 words'
    if "/" in head: return f'headline "{head}" joins two scraps with a slash'
    if ws[0].strip(".,") in DANGLING - {"IF", "IN", "ON", "NO"} or ws[-1].strip(".,") in DANGLING: return f'headline "{head}" is a cut-off fragment'
    if not any(re.search(r"[A-Z]{3,}", w) for w in ws): return f'headline "{head}" has no idea in it, only numbers or short words'
    m = re.search(r"\b" + r"\W+".join(re.escape(w) for w in ws) + r"-\w", text.upper())
    return f'headline "{head}" cuts a word of the narration in half' if m else ""

def beats(rows: List[dict]) -> tuple:
    """(beats, problems, notes) from the timed CSV rows, before any repair."""
    out, bad, notes = [], [], []; section = ""
    for i, r in enumerate(rows):
        no = i + 1; g = lambda k: str(r.get(k) or "").strip()
        say = lambda m: bad.append(f"row {no}: {m}")
        ch = g("chapter"); section = ch or section
        tone = g("tone").lower() or "neutral"; shot = g("shot").lower() or "medium"; layout = g("layout").lower() or "hud"; eb = g("eyebrow").upper(); head = re.sub(r"\s+", " ", g("headline")).upper()
        if tone not in SEM: say(f'tone "{tone}" must be bad, good or neutral'); tone = "neutral"
        if shot not in SHOTS: say(f'shot "{shot}" must be one of {", ".join(SHOTS)}'); shot = "medium"
        if layout not in ("hud", "hud_left", "hud_right", "wide", "split"): say(f'layout "{layout}" must be hud, wide or split'); layout = "hud"
        if eb and eb not in EYEBROWS: say(f'eyebrow "{eb}" is not allowed (only {", ".join(EYEBROWS)})'); eb = ""
        try: w = parse_widget(g("graphic"))
        except ValueError as ex: say(str(ex)); w = None
        prompt = g("prompt"); same = prompt.lower() == "same"
        if same and not out: say('the first row cannot use the picture "same"'); same = False
        if same and out and out[-1]["same"]: say("the same picture is used on more than two rows in a row")
        if not prompt: say("no picture described (prompt is empty): a beat without an illustration is not allowed")
        if BANNED_STYLE.search(prompt): say(f'the picture asks for another art style ("{BANNED_STYLE.search(prompt).group(0)}")')
        if shot == "split" or layout == "split" or (w and w["kind"] == "split"): shot = layout = "split"
        if layout == "split":
            if not (w and w["kind"] == "split"): say('a split comparison needs its headers in graphic, like "split: WRONG | RIGHT"')
            if head: say("a split comparison has no empty wall for a headline: use the two headers")
        if layout == "wide" and (head or w): layout = "hud"; notes.append(f"row {no}: wide shot with graphics gets an empty wall side")
        if eb and not head: say(f"eyebrow {eb} has no headline under it")
        if head:
            p = headline_problem(head, g("text"))
            if p: say(p)
        key = g("key").upper()
        if key and key not in head.split(): say(f'key word "{key}" is not in the headline "{head}"')
        if EYEBROWS.get(eb) and tone != EYEBROWS[eb]:
            if g("tone"): say(f"{eb} is always {'red (bad)' if EYEBROWS[eb] == 'bad' else 'teal (good)'}, but the tone is {tone}")
            else: tone = EYEBROWS[eb]
        if w and w["kind"] == "meter":
            want = {"overload": "bad", "high": "bad", "optimal": "good", "low": "neutral"}[w["level"]]
            if want != tone and want != "neutral": say(f"a meter at {w['level']} must have the tone {want}, not {tone}")
        for word, t2 in (("teal", "bad"), ("red", "good")):
            if tone == t2 and layout != "split" and re.search(rf"\b{word}\b", prompt, re.I): say(f"the picture asks for {word} in a {tone} beat")
        out.append({"rows": [no], "text": g("text"), "chapter": ch, "section": section, "tone": tone, "shot": shot, "layout": layout, "eyebrow": eb, "headline": head, "key": key, "widget": w,
                    "prompt": prompt, "same": same, "start": float(r["start"]), "end": float(r["end"]), "words": list(r.get("words") or [])})
    return out, bad, notes

def _has_hud(b: dict) -> bool: return bool(b["headline"] or b["widget"])

def join_short(bs: List[dict], notes: List[str]) -> List[dict]:
    """A beat under 4 s joins a neighbour of its chapter when the two stay within 7 s and only one of them carries graphics; its own picture is then not drawn."""
    i = 0
    while i < len(bs):
        b = bs[i]
        if b["end"] - b["start"] >= MIN_BEAT: i += 1; continue
        def fits(a, c): return c["end"] - a["start"] <= HOLD_MAX and not c["chapter"] and not (_has_hud(a) and _has_hud(c)) and a["layout"] != "split" and c["layout"] != "split" and a["tone"] == c["tone"]
        pair = i - 1 if i and fits(bs[i - 1], b) else i if i + 1 < len(bs) and fits(b, bs[i + 1]) and not (i + 2 < len(bs) and bs[i + 2]["same"]) else None
        if pair is None or (pair == i - 1 and i + 1 < len(bs) and bs[i + 1]["same"] and not b["same"]): i += 1; continue
        a, c = bs[pair], bs[pair + 1]; keep = a if (_has_hud(a) or c["same"] or not _has_hud(c)) else c
        m = dict(keep, rows=a["rows"] + c["rows"], text=f"{a['text']} {c['text']}".strip(), chapter=a["chapter"], section=a["section"], start=a["start"], end=c["end"], words=a["words"] + c["words"])
        if keep is c: m["same"] = c["same"]
        notes.append(f"rows {m['rows'][0]}-{m['rows'][-1]}: too short on their own, one picture for both"); bs[pair:pair + 2] = [m]; i = pair
    return bs

def picture_prompt(b: dict) -> str:
    """The locked prompt of one picture: base template, shot, the CSV's description, the layout's modifier, the tone."""
    desc = re.sub(r"\s+", " ", SIDE_WORDS.sub("", b["prompt"])).strip().rstrip(".")
    mods = [MOD[b["layout"]]]
    if b["shot"] == "xray": mods.append(XRAY.format(c="sage-teal" if b["tone"] == "good" else "brick-red" if b["tone"] == "bad" else "muted grey"))
    if b["shot"] == "macro": mods.append(MOD["macro"])
    lead = SHOT_TEXT[b["shot"]]
    return " ".join([BASE_PROMPT, f"{lead}: {desc}." if lead else f"{desc}."] + mods + ([] if b["layout"] == "split" else [TONE_TEXT[b["tone"]]]) + [NO_MARKS])

def layout_of_prompt(prompt: str) -> str: return next((k for k in ("hud_right", "hud_left", "split") if MOD[k] in prompt), "wide")

def _arrange(bs: List[dict], notes: List[str]) -> None:
    """Sides alternate every two HUD beats (never more than 3 on one side), the third medium shot in a row becomes a close-up."""
    side, run = "hud_right", 0
    for i, b in enumerate(bs):
        if b["same"] and b["layout"] != "split": b["layout"] = bs[i - 1]["layout"] if bs[i - 1]["layout"] != "wide" or not _has_hud(b) else "wide"; b["shot"] = bs[i - 1]["shot"]; continue
        if b["layout"] in ("hud", "hud_left", "hud_right"):
            asked = b["layout"]; meter = bool(b["widget"] and b["widget"]["kind"] == "meter")
            if meter: want = "hud_right"      # the meter stands at the far right margin
            elif asked != "hud" and not (asked == side and run >= SIDE_RUN): want = asked
            else: want = side if run < 2 and asked == "hud" else ("hud_left" if side == "hud_right" else "hud_right")
            run = run + 1 if want == side else 1; side = want; b["layout"] = want
    for i in range(2, len(bs)):
        if all(x["shot"] == "medium" for x in bs[i - 2:i + 1]) and not bs[i]["same"]: bs[i]["shot"] = "close"; notes.append(f"row {bs[i]['rows'][0]}: third medium shot in a row, drawn as a close-up")

def check(bs: List[dict]) -> List[str]:
    """The checklist that can be read from the plan alone. Every line is a broken rule."""
    bad = []
    for i, b in enumerate(bs):
        say = lambda m: bad.append(f"row {b['rows'][0]}: {m}")
        heard = spoken_numbers(" ".join(x["text"] for x in bs[max(0, i - 1):i + 2]))      # the number may be said in the beat just before or after
        w = b["widget"] or {}; shown = numbers(b["headline"]); val = _norm_num(w["value"]) if w.get("kind") == "ring" else ""
        extra = [n for it in w.get("items", []) for n in numbers(it)]
        if val and any(n != val for n in shown + extra): say(f"two different numbers on one screen ({val} and {', '.join(shown + extra)})")
        elif len(set(shown + extra)) > 1: say(f"more than one number on one screen ({', '.join(shown + extra)})")
        for n in set(shown + extra + ([val] if val else []) + [n for h in w.get("heads", []) for n in numbers(h)]):
            if not all(p in heard for p in n.split("-")): say(f"the number {n} is never said in the narration here")
        if _has_hud(b) and b["layout"] not in ("hud_right", "hud_left", "split"): say("graphics on a picture without an empty wall side (it repeats a wide picture)")
        if w.get("kind") == "meter" and b["layout"] != "hud_right": say("the meter stands on the right, but this picture's empty side is on the left")
        if b["same"] and b["tone"] != bs[i - 1]["tone"]: say("the same picture cannot change from one tone to another")
        if not b["same"] and not b["prompt"].strip(): say("no illustration")
        if b["layout"] in ("hud_right", "hud_left") and i >= SIDE_RUN and all(x["layout"] == b["layout"] and not x["same"] for x in bs[i - SIDE_RUN:i + 1]) and w.get("kind") != "meter":
            say(f"the graphics stay on the same side for more than {SIDE_RUN} beats")
    return bad

def _fail(problems: List[str], when: str) -> None:
    if problems: raise SlateError(f"Slate check: {len(problems)} problem(s), {when}.\n" + "\n".join(f"- {p}" for p in problems))

def _said_at(b: dict, phrase: str, default: float) -> float:
    """Seconds into the beat at which the narration says the phrase's first content word it shares."""
    want = [re.sub(r"\W", "", w).lower() for w in phrase.split()]; want = [w[:5] for w in want if len(w) > 3]
    for w in b["words"]:
        k = re.sub(r"\W", "", str(w.get("w", ""))).lower()[:5]
        if k and k in want: return max(0.3, float(w["t0"]) - b["start"] - 0.1)
    return default

def _time_hud(b: dict) -> None:
    dur = b["end"] - b["start"]; b["head_at"] = 0.35; b["widget_at"] = 0.7 if b["headline"] else 0.35; w = b["widget"]
    if not w: return
    if w["kind"] == "check":
        n = len(w["items"]); last = 0.0; ats = []
        for k, it in enumerate(w["items"]):
            t = max(_said_at(b, it, 0.6 + k * max(0.5, (dur - 1.8) / n)), last + 0.35); t = min(t, dur - 0.8 - 0.35 * (n - 1 - k)); ats.append(max(0.3, t)); last = ats[-1]
        b["item_at"] = ats
    elif w["kind"] == "ring": b["widget_at"] = min(max(0.35, _number_at(b, w["value"])), max(0.35, dur - 1.6))
    elif w["kind"] == "split": b["turn_at"] = min(max(1.2, _said_at(b, w["heads"][1], dur * 0.5)), dur - 0.8)

def _number_at(b: dict, value: str) -> float:
    first = _norm_num(value).split("-")[0]; run = ""
    for w in b["words"]:
        run = (run + " " + str(w.get("w", ""))).strip()
        if first in spoken_numbers(run): return float(w["t0"]) - b["start"] - 0.2
    return 0.7

def _shots(b: dict) -> List[dict]:
    """The beat's camera: one slow move, or for a beat over 6 s a cut to a closer framing at a pause, so no framing is held over 7 s."""
    dur = b["end"] - b["start"]
    if dur <= TARGET_MAX or b["layout"] == "split": return [{"a": 0.0, "b": dur, "z": (1.0, 1.05)}]
    n = math.ceil(dur / TARGET_MAX); cuts = [0.0]
    for k in range(1, n):
        ideal = dur * k / n; gaps = [(abs(float(w["t0"]) - b["start"] - ideal), float(w["t0"]) - b["start"]) for w in b["words"][1:] if cuts[-1] + 2.0 < float(w["t0"]) - b["start"] < dur - 2.0]
        cuts.append(min(gaps)[1] if gaps and min(gaps)[0] < 0.9 else ideal)
    cuts.append(dur)
    return [{"a": a, "b": c, "z": (1.0, 1.05) if k % 2 == 0 else (1.16, 1.2)} for k, (a, c) in enumerate(zip(cuts, cuts[1:]))]

def plan(rows: List[dict], log=lambda m: None) -> List[dict]:
    """The whole video from the timed CSV rows. Raises SlateError with every problem at once; nothing has been drawn or requested then."""
    if not rows or not any(str(r.get("prompt") or "").strip() for r in rows):
        raise SlateError("Slate needs its scenes CSV: every picture, headline and graphic comes from it. Click Copy the CSV prompt, then choose the saved file as the Scenes file.")
    bs, bad, notes = beats(rows); _fail(bad, "fix these rows in the CSV; no picture was made")
    bs = join_short(bs, notes); _arrange(bs, notes); _fail(check(bs), "fix these rows in the CSV; no picture was made")
    order = list(dict.fromkeys(b["section"] for b in bs if b["section"])); tone_of = {}
    for s in order:
        t = [b["tone"] for b in bs if b["section"] == s]; tone_of[s] = "bad" if t.count("bad") > t.count("good") else "good"
    for i, b in enumerate(bs):
        prev = bs[i - 1] if i else None
        b["no"] = b["rows"][0]; b["kind"] = "slate"; b["art"] = prev["art"] if b["same"] else ""; b["decisions"] = [f"{b['layout']}, {b['shot']}, {b['tone']}"]
        b["pic_prompt"] = prev["pic_prompt"] if b["same"] else picture_prompt(b)
        b["shots"] = _shots(b)
        if b["same"]: b["shots"] = [dict(s, z=(1.16, 1.2) if s["z"][0] == 1.0 else (1.0, 1.05)) for s in b["shots"]]
        elif i % 2 and len(b["shots"]) == 1 and b["layout"] != "split": b["shots"][0]["z"] = (1.04, 1.0)
        new = bool(b["chapter"]) and b["section"] in order and (i == 0 or b["section"] != prev["section"])
        b["chapter_card"] = {"n": order.index(b["section"]) + 1, "of": len(order), "title": b["section"].upper()} if new else None
        b["cut"] = "hard" if not i or b["same"] else "wipe" if new else "dissolve" if (b["tone"] != prev["tone"] or b["shot"] in ("macro", "xray")) and prev["shot"] != b["shot"] else "hard"
        b["accent"] = tone_of.get(b["section"], "good"); _time_hud(b)
        nxt = next((x for x in bs[i + 1:] if x["section"] != b["section"]), None)
        b["next"] = {"at": nxt["start"] - NEXT_S - b["start"], "title": nxt["section"].upper(), "accent": tone_of.get(nxt["section"], "good")} if nxt else None
    for n in notes: log(f"[SLATE] {n}")
    d = [b["end"] - b["start"] for b in bs]; short = [str(b["rows"][0]) for b in bs if b["end"] - b["start"] < MIN_BEAT]
    log(f"[SLATE] {len(bs)} beats, {len({b['pic_prompt'] for b in bs})} pictures, {sum(d) / len(d):.1f} s a beat; checks passed" + (f"; under {MIN_BEAT:.0f} s (nothing to join them with): rows {', '.join(short)}" if short else ""))
    return bs

# ---- pictures ----------------------------------------------------------------------------------------------------------------------------------------------------------
def art_id(prompt: str) -> str: return "slate_" + hashlib.sha1(prompt.encode("utf-8")).hexdigest()[:12]

def picture_problems(path: str, prompt: str) -> List[str]:
    """What the pixels say against the rules (no model, milliseconds): shape, black border or black half, a busy HUD side, the wrong accent colour."""
    try: im = Image.open(path).convert("RGB")
    except Exception as ex: return [f"the picture cannot be read ({type(ex).__name__})"]
    w, h = im.size; out = []
    if w / h < 1.55: out.append(f"not a 16:9 picture ({w}x{h})")
    a = np.asarray(im.resize((320, 180), Image.BILINEAR)).astype(np.float32); lum = a.mean(axis=2); lay = layout_of_prompt(prompt)
    edges = {"left": lum[:, :4], "right": lum[:, -4:], "top": lum[:4], "bottom": lum[-4:]}
    dark = [k for k, e in edges.items() if (e < 9).mean() > 0.92]
    if dark: out.append(f"pure black border ({', '.join(dark)})")
    col = (lum < 9).mean(axis=0) > 0.97
    if col.mean() > 0.2: out.append("a black empty part instead of a full picture")
    if lay in ("hud_right", "hud_left"):
        z = lum[22:158, 200:312] if lay == "hud_right" else lum[22:158, 8:120]
        g = np.abs(np.diff(z, axis=1))[:-1] + np.abs(np.diff(z, axis=0))[:, :-1]
        if (g > 26).mean() > 0.10: out.append(f"the {'right' if lay == 'hud_right' else 'left'} side is not an empty wall")
        if z.mean() > 125: out.append("the wall side is too light for the text")
    near = lambda c, r: float((np.sqrt(((a - np.array(c, np.float32)) ** 2).sum(axis=2)) < r).mean())
    if TONE_TEXT["good"] in prompt and near(RED, 34) > 0.012: out.append("red highlight in a correct-form picture")
    if TONE_TEXT["bad"] in prompt and near(TEAL, 26) > 0.03: out.append("teal highlight in a strain picture")
    return out

def stronger(prompt: str, problems: List[str]) -> str:
    """The one redraw's wording."""
    s = " ".join(problems); add = []
    if "border" in s or "black" in s or "16:9" in s: add.append("The drawing fills the whole landscape frame to every edge, no black bars, no black areas.")
    if "empty wall" in s or "too light" in s: add.append(f"The {'left' if layout_of_prompt(prompt) == 'hud_left' else 'right'} 40% of the frame is only a bare dark slate wall: no person, no object, no lines, no marks there.")
    if "red highlight" in s: add.append("Absolutely no red anywhere.")
    if "teal highlight" in s: add.append("Absolutely no teal or green anywhere.")
    return " ".join([prompt] + add)

def pictures(bs: List[dict], table: Optional[Dict[int, dict]], generate: bool, settings: Optional[dict], accounts, mode: str, log) -> None:
    """Every beat's picture file (b["art"], a path): the Visuals tab's choice, the library, or (command line only) Flow."""
    from . import library as L
    todo: Dict[str, str] = {}
    for i, b in enumerate(bs):
        if b["same"]: continue
        aid = art_id(b["pic_prompt"]); pick = (table or {}).get(b["no"]); b["supplied"] = False
        if pick and pick.get("ok") and pick.get("path") and Path(pick["path"]).is_file():
            b["art"] = str(pick["path"]); b["supplied"] = str(pick.get("source")) not in ("flow_image", "image")
            if not b["supplied"] and " ".join(str(pick.get("query") or "").split()) == b["pic_prompt"] and not L.find(aid):
                L.register(b["art"], id=aid, kind="scene", subject=b["prompt"][:120], prompt=b["pic_prompt"], source="flow", style="slate-v1", notes="from the Visuals tab")
            continue
        got = L.find(aid)
        if got: b["art"] = got["path"]
        elif generate: todo[aid] = b["pic_prompt"]
    if todo:
        from flow_shared_engine import shared_or_new
        from providers.base import SceneRow
        from providers.flow.provider import FlowProvider
        fs = {"model": "GEM_PIX_2", "aspectRatio": "IMAGE_ASPECT_RATIO_LANDSCAPE", "generationMode": mode}; fs.update(settings or {})
        prov = FlowProvider(shared_or_new(log=log), media_kind="image", account_ids=accounts, flow_settings=fs)
        def make(want: Dict[str, str], ids: Dict[str, str]) -> None:
            keys = list(want); res = prov.resolve_batch([SceneRow(scene_number=str(n + 1), script_segment=want[k][:200], asset_type="image", prompt=want[k]) for n, k in enumerate(keys)],
                                                        Path(tempfile.mkdtemp(prefix="slate_")), log=log) or {}
            for n, k in enumerate(keys):
                p = getattr(res.get(str(n + 1)), "path", None); old = L.find(k)
                if p and Path(p).is_file() and (not old or len(picture_problems(p, ids[k])) < len(picture_problems(old["path"], ids[k]))):
                    L.register(p, id=k, kind="scene", subject=k, prompt=ids[k], source="flow", style="slate-v1")
        log(f"[SLATE] asking Flow for {len(todo)} picture(s)"); make(todo, todo)
        redo = {k: stronger(p, picture_problems(L.find(k)["path"], p)) if L.find(k) else p for k, p in todo.items() if not L.find(k) or picture_problems(L.find(k)["path"], p)}
        if redo: log(f"[SLATE] {len(redo)} picture(s) missing or off the rules, asked once more"); make(redo, todo)
    for i, b in enumerate(bs):
        if b["same"]: b["art"] = bs[i - 1]["art"]; b["supplied"] = bs[i - 1].get("supplied", False)
        elif not b["art"]:
            got = L.find(art_id(b["pic_prompt"])); b["art"] = got["path"] if got else ""

def check_pictures(bs: List[dict], log=lambda m: None) -> List[str]:
    bad = []; seen: Dict[str, int] = {}
    for b in bs:
        if b["same"]: continue
        if not b["art"] or not Path(b["art"]).is_file(): bad.append(f"scene {b['no']}: no picture"); continue
        bad += [f"scene {b['no']}: {p}" for p in picture_problems(b["art"], b["pic_prompt"])]
        k = hashlib.sha1(Path(b["art"]).read_bytes()).hexdigest()
        if k in seen: bad.append(f"scene {b['no']}: the same picture as scene {seen[k]}")
        seen.setdefault(k, b["no"])
        if b.get("supplied"): log(f"[SLATE] scene {b['no']}: your own picture; its drawing style cannot be checked by code")
    return bad

# ---- drawing -----------------------------------------------------------------------------------------------------------------------------------------------------------
def _font(px: float): return T.font(T.HEAD_FONT, max(8, round(px)))
def _mix(c, a: float) -> tuple: return tuple(c[:3]) + (round((c[3] if len(c) > 3 else 255) * max(0.0, min(1.0, a))),)
def _w(f, s: str, track: float = 0.0) -> float: return f.getlength(s) + track * f.size * max(0, len(s) - 1)
def _cap(f) -> float: b = f.getbbox("H"); return b[3] - b[1]

def _text(d, x: float, y: float, s: str, f, col, track: float = 0.0) -> float:
    """Capitals with their top at y; returns the width."""
    top = f.getbbox("H")[1]
    if not track: d.text((x, y - top), s, font=f, fill=col); return f.getlength(s)
    x0 = x
    for ch in s: d.text((x, y - top), ch, font=f, fill=col); x += f.getlength(ch) + track * f.size
    return x - x0

def _over(img: Image.Image, layer: Image.Image, xy=(0, 0)) -> None:
    box = layer.getchannel("A").getbbox()
    if box: part = layer.crop(box); img.paste(part.convert("RGB"), (int(xy[0]) + box[0], int(xy[1]) + box[1]), part.getchannel("A"))

def _pill(d, box, r: float, a: float, s: float) -> None: d.rounded_rectangle(box, r, fill=_mix(PANEL, a), outline=_mix(STROKE, a), width=max(1, round(1.5 * s)))

@lru_cache(maxsize=6)
def _art(path: str, W: int, H: int) -> Image.Image:
    """The picture cut to 16:9 (never boxed, never padded), a little larger than the frame so the camera moves stay sharp."""
    im = Image.open(path).convert("RGB"); w, h = im.size; r = W / H
    if w / h > r: nw = round(h * r); im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
    else: nh = round(w / r); im = im.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
    return im.resize((round(W * 1.2), round(H * 1.2)), Image.LANCZOS)

def _picture(b: dict, t: float, W: int, H: int) -> Image.Image:
    src = _art(b["art"], W, H); sh = next((s for s in b["shots"] if t < s["b"]), b["shots"][-1]); p = min(1.0, max(0.0, (t - sh["a"]) / max(0.1, sh["b"] - sh["a"])))
    z = sh["z"][0] + (sh["z"][1] - sh["z"][0]) * p; w, h = src.size; cw, ch = w / z, h / z
    ax = {"hud_right": 1.0, "hud_left": 0.0}.get(b["layout"], 0.5)      # the zoom holds the wall side still: the empty wall only ever gets wider
    x, y = (w - cw) * ax, (h - ch) * (0.5 if b["shot"] != "medium" else 0.4)
    return src.resize((W, H), Image.BILINEAR, box=(x, y, x + cw, y + ch))

COL_W, MARGIN = 640, 56
def _column(b: dict) -> tuple:
    """(x, width) of the HUD column at 1080p: inside the wall side, at most 35% of the width; narrower when the meter stands at the margin."""
    if b["layout"] == "hud_left": return MARGIN + 24, COL_W - 24
    w = COL_W - (150 if b["widget"] and b["widget"]["kind"] == "meter" else 0); return 1920 - MARGIN - COL_W, w

def _wrap(words: List[str], f, width: float) -> Optional[List[List[str]]]:
    if _w(f, " ".join(words), 0.02) <= width: return [words]
    cand = [(max(_w(f, " ".join(p), 0.02) for p in (words[:k], words[k:])), k) for k in range(1, len(words))]
    if not cand or min(cand)[0] > width: return None
    k = min(cand)[1]; return [words[:k], words[k:]]

def _headline(b: dict, width: float, s: float) -> tuple:
    for px in range(68, 39, -2):      # 54-68 px as asked; smaller only for a word too long for the column
        f = _font(px * s); lines = _wrap(b["headline"].split(), f, width * s)
        if lines: return f, lines
    return f, [b["headline"].split()]

def _hud_layer(b: dict, t: float, W: int, H: int, img: Image.Image) -> None:
    s = W / 1920; sem = SEM[b["tone"]]; w = b["widget"] or {}
    if w.get("kind") == "split": _split(b, t, W, H, img); return
    if not _has_hud(b): return
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(layer); x0, cw = _column(b); x = x0 * s
    f, lines = _headline(b, cw, s) if b["headline"] else (None, []); lh = f.size * 1.05 if f else 0
    head_h = (44 * s if b["eyebrow"] else 0) + lh * len(lines) + 14 * s if lines else 0
    body_h = {"ring": 330 * s, "check": 76 * s * len(w.get("items", []))}.get(w.get("kind"), 0); gap = 44 * s if head_h and body_h else 0
    y = max(150 * s, (H - head_h - gap - body_h) / 2)
    if b["layout"] == "hud_left" and b["chapter_card"]: y = max(150 * s, min(y, 800 * s - head_h - gap - body_h))      # clear of the chapter card, bottom left
    if lines:
        k = T.ease_out((t - b["head_at"]) / 0.4); yy = y + (1 - k) * 14 * s
        if b["eyebrow"]:      # small type stays bone: red and teal at this size are hard to read on slate; the colour is the bar
            d.rectangle((x, yy, x + 5 * s, yy + 22 * s), fill=_mix(sem, k)); fe = _font(22 * s); _text(d, x + 18 * s, yy + (22 * s - _cap(fe)) / 2, b["eyebrow"], fe, _mix(BONE, k), 0.08); yy += 44 * s
        for ln in lines:
            xx = x
            for word in ln:
                key = word == b["key"]; wd = _text(d, xx, yy, word, f, _mix(sem if key else BONE, k), 0.02)
                if key: u = T.ease_out((t - b["head_at"] - 0.35) / 0.35); d.rectangle((xx, yy + _cap(f) + 8 * s, xx + (wd - 0.02 * f.size) * u, yy + _cap(f) + 11 * s), fill=_mix(sem, k)) if u > 0 else None
                xx += wd + f.getlength(" ")
            yy += lh
        y += head_h + gap
    if w.get("kind") == "ring": _ring(layer, d, w, t - b["widget_at"], x + 150 * s, y + 160 * s, s, sem)
    elif w.get("kind") == "check":
        fi = _font(38 * s)
        for i, it in enumerate(w["items"]):
            k = T.ease_out((t - b["item_at"][i]) / 0.35)
            if k <= 0: continue
            yy = y + i * 76 * s + (1 - k) * 10 * s; r = 19 * s; cx, cy = x + r, yy + r; col = RED if b["tone"] == "bad" else TEAL
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=_mix(col, k)); lw = max(2, round(4 * s))
            if b["tone"] == "bad": q = 7 * s; d.line((cx - q, cy - q, cx + q, cy + q), fill=_mix(BONE, k), width=lw); d.line((cx - q, cy + q, cx + q, cy - q), fill=_mix(BONE, k), width=lw)
            else: d.line((cx - 9 * s, cy, cx - 2 * s, cy + 7 * s, cx + 10 * s, cy - 8 * s), fill=_mix(BONE, k), width=lw, joint="curve")
            _text(d, x + 58 * s, cy - _cap(fi) / 2, it, fi, _mix(BONE, k), 0.02)
    elif w.get("kind") == "meter": _meter(d, w, t - b["widget_at"], W, H, s, sem)
    _over(img, layer)

def _ring(layer, d, w: dict, t: float, cx: float, cy: float, s: float, sem) -> None:
    k = T.ease_out(t / 0.35)
    if k <= 0: return
    S = 3; R = 146 * s; size = math.ceil((R + 8 * s) * 2); im = Image.new("RGBA", (size * S, size * S), (0, 0, 0, 0)); dd = ImageDraw.Draw(im); c = size * S / 2; r = R * S; lw = round(8 * s * S)
    dd.ellipse((c - r, c - r, c + r, c + r), outline=_mix(TRACK, k), width=lw)
    full = min(100.0, float(_norm_num(w["value"]).split("-")[-1])) / 100 if w["unit"] == "%" else 1.0; p = T.ease_in_out((t - 0.1) / 1.4) * full
    if p > 0: dd.arc((c - r, c - r, c + r, c + r), -90, -90 + 360 * p, fill=_mix(sem if sem != BONE else TEAL, k), width=lw)
    layer.alpha_composite(im.resize((size, size), Image.LANCZOS), (round(cx - size / 2), round(cy - size / 2)))
    v = w["value"]; px = 120 if len(v) <= 2 else 96 if len(v) <= 3 else 76; f = _font(px * s); fu = _font(34 * s)      # the number itself never counts: a rolling value would contradict the headline for a second
    cell = max(f.getlength(ch) for ch in "0123456789"); ws = [cell if ch.isdigit() else f.getlength(ch) for ch in v]; x = cx - sum(ws) / 2; hh = _cap(f); y = cy - (hh + 18 * s + _cap(fu)) / 2
    for ch, cwid in zip(v, ws): _text(d, x + (cwid - f.getlength(ch)) / 2, y, ch, f, _mix(BONE, k)); x += cwid
    _text(d, cx - _w(fu, w["unit"], 0.08) / 2, y + hh + 18 * s, w["unit"], fu, _mix(MUTED, k), 0.08)

def _meter(d, w: dict, t: float, W: int, H: int, s: float, sem) -> None:
    k = T.ease_out(t / 0.35)
    if k <= 0: return
    x1 = W - 56 * s; x0 = x1 - 22 * s; y0, y1 = H / 2 - 160 * s, H / 2 + 160 * s; f = _font(22 * s); lw = _w(f, w["label"], 0.08)
    d.rounded_rectangle((x0, y0, x1, y1), 11 * s, fill=_mix(PANEL, k), outline=_mix(STROKE, k), width=max(1, round(1.5 * s)))
    p = METER_LEVELS[w["level"]] * T.ease_in_out((t - 0.15) / 1.3); pad = 4 * s; full = y1 - y0 - 2 * pad
    if p * full > 14 * s: d.rounded_rectangle((x0 + pad, y1 - pad - full * p, x1 - pad, y1 - pad), 7 * s, fill=_mix(sem if sem != BONE else MUTED, k))
    _text(d, x1 - lw, y0 - 20 * s - _cap(f), w["label"], f, _mix(BONE, k), 0.08)

def _split(b: dict, t: float, W: int, H: int, img: Image.Image) -> None:
    s = W / 1920; q = T.ease_in_out(t / 0.35); right = T.ease_in_out((t - b["turn_at"]) / 0.4); on = T.ease_in_out((t - 0.4) / 0.4); half = W // 2
    for box, dim in (((0, 0, half, H), right), ((half, 0, W, H), 1 - right)):      # the side being talked about stays bright
        a = 0.38 * dim * on
        if a > 0.004: part = img.crop(box); img.paste(Image.blend(part, Image.new("RGB", part.size, SLATE), a), box[:2])
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(layer); d.rectangle((half - 1.5 * s, 0, half + 1.5 * s, H * q), fill=BONE + (255,))
    f = _font(40 * s)
    for i, (h, col) in enumerate(zip(b["widget"]["heads"], (RED, TEAL))):
        k = T.ease_out((t - 0.35 - 0.2 * i) / 0.35)
        if k <= 0: continue
        tw = _w(f, h, 0.02); bw = tw + 56 * s; cx = half / 2 + i * half; y1 = H - 64 * s; y0 = y1 - 72 * s + (1 - k) * 12 * s
        d.rounded_rectangle((cx - bw / 2, y0, cx + bw / 2, y0 + 72 * s), 8 * s, fill=_mix(col, k), outline=_mix(STROKE, k), width=max(1, round(1.5 * s)))
        _text(d, cx - tw / 2, y0 + (72 * s - _cap(f)) / 2, h, f, _mix(BONE, k), 0.02)
    _over(img, layer)

def _chrome(bs: List[dict], i: int, t: float, W: int, H: int, img: Image.Image) -> None:
    """Chapter tag (always), chapter progress card (first 3.5 s of a chapter), NEXT pill (3 s before the next chapter)."""
    b = bs[i]; s = W / 1920
    if not b["section"]: return
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(layer); f = _font(20 * s); f18 = _font(18 * s); x, y = 56 * s, 44 * s; name = b["section"].upper(); hh = 38 * s
    _pill(d, (x, y, x + 38 * s + _w(f, name, 0.08), y + hh), 6 * s, 1.0, s); d.rectangle((x + 10 * s, y + 11 * s, x + 14 * s, y + hh - 11 * s), fill=SEM[b["accent"]] + (255,))
    _text(d, x + 26 * s, y + (hh - _cap(f)) / 2, name, f, BONE + (255,), 0.08)
    j = i
    while j > 0 and not bs[j]["chapter_card"]: j -= 1
    c = bs[j]["chapter_card"]; tc = b["start"] + t - bs[j]["start"]
    if c and c["of"] > 1 and tc < CHAPTER_S:
        a = min(T.ease_out(tc / 0.35), 1 - T.ease_in_out((tc - CHAPTER_S + 0.3) / 0.3)); f1, f2 = _font(16 * s), _font(36 * s); wd = max(380 * s, _w(f2, c["title"], 0.02)); x0, y0 = 56 * s, H - 56 * s - 130 * s
        _pill(d, (x0, y0, x0 + wd + 56 * s, y0 + 130 * s), 10 * s, a, s); x1 = x0 + 28 * s
        _text(d, x1, y0 + 24 * s, f"PART {c['n']:02d} / {c['of']:02d}", f1, _mix(MUTED, a), 0.08); _text(d, x1, y0 + 50 * s, c["title"], f2, _mix(BONE, a), 0.02)
        d.rectangle((x1, y0 + 100 * s, x1 + wd, y0 + 104 * s), fill=_mix((234, 230, 223, 38), a)); d.rectangle((x1, y0 + 100 * s, x1 + wd * c["n"] / c["of"] * T.ease_in_out(tc / 0.9), y0 + 104 * s), fill=_mix(SEM[b["accent"]], a))
    n = b["next"]
    if n and t >= n["at"]:
        a = T.ease_out((t - n["at"]) / 0.35); f1 = _font(18 * s); tw, nw = _w(f18, n["title"], 0.08), _w(f1, "NEXT", 0.08); x1 = W - 56 * s; x0 = x1 - tw - nw - 72 * s
        _pill(d, (x0, y, x1, y + hh), 6 * s, a, s); d.rounded_rectangle((x0 + 8 * s, y + 8 * s, x0 + 28 * s + nw, y + hh - 8 * s), 4 * s, fill=_mix(SEM[n["accent"]], a))
        _text(d, x0 + 18 * s, y + (hh - _cap(f1)) / 2, "NEXT", f1, _mix(BONE, a), 0.08); _text(d, x0 + 46 * s + nw, y + (hh - _cap(f18)) / 2, n["title"], f18, _mix(BONE, a), 0.08)
    _over(img, layer)

GRAIN = 0.04
@lru_cache(maxsize=2)
def _finish_maps(W: int, H: int) -> tuple:
    """Paper grain (4%) and the PI/5 vignette, one fixed sheet for the whole video: it lies on top of art and graphics alike, and never shimmers."""
    rng = np.random.default_rng(11); fine = rng.normal(0, 1, (H, W)).astype(np.float32)
    soft = np.asarray(Image.fromarray(rng.normal(0, 1, (H // 3 + 1, W // 3 + 1)).astype(np.float32)).resize((W, H), Image.BICUBIC)); soft = soft / soft.std()
    grain = (0.85 * fine + 0.53 * soft) * 255 * GRAIN * 0.5      # two standard deviations = 4% of full scale
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); r = np.hypot(xx - W / 2, yy - H / 2) / math.hypot(W / 2, H / 2); vig = np.cos(r * math.pi / 5) ** 4
    return np.repeat((vig * 256).astype(np.uint16)[..., None], 3, axis=2), np.repeat(np.round(grain).astype(np.int16)[..., None], 3, axis=2)

def finish(img: Image.Image) -> Image.Image:
    v, g = _finish_maps(*img.size); a = np.multiply(np.asarray(img), v, dtype=np.uint16); a >>= 8; a = a.view(np.int16); a += g; np.clip(a, 0, 255, out=a)
    return Image.fromarray(a.astype(np.uint8))

def _beat(bs: List[dict], i: int, t: float, W: int, H: int) -> Image.Image:
    img = _picture(bs[i], t, W, H); _hud_layer(bs[i], t, W, H, img); return img

DISSOLVE_F, WIPE_F = 5, 14
def draw_frame(f: int, bs: List[dict], starts: List[int], W: int, H: int) -> Image.Image:
    import bisect
    i = max(0, min(len(bs) - 1, bisect.bisect_right(starts, f, 0, len(bs)) - 1)); b = bs[i]; k = f - starts[i]; t = k / T.FPS
    img = _beat(bs, i, t, W, H); n = {"dissolve": DISSOLVE_F, "wipe": WIPE_F}.get(b["cut"], 0)
    if i and k < n:
        old = _beat(bs, i - 1, (f - starts[i - 1]) / T.FPS, W, H); p = (k + 1) / (n + 1)
        if b["cut"] == "dissolve": img = Image.blend(old, img, p)
        else:
            x = round(W * T.ease_in_out(p)); out = old.copy(); out.paste(img.crop((0, 0, x, H)), (0, 0)); ImageDraw.Draw(out).rectangle((x - 3 * W / 1920, 0, x, H), fill=SEM[b["accent"]]); img = out
    _chrome(bs, i, t, W, H, img)
    return finish(img)

# ---- sound -------------------------------------------------------------------------------------------------------------------------------------------------------------
def cues(bs: List[dict]) -> List[dict]:
    """Quiet, few: a whoosh at a chapter, a soft sound when a graphic lands. Nothing on a plain cut."""
    out = []
    for i, b in enumerate(bs):
        s, w = b["start"], b["widget"] or {}
        if b["chapter_card"] and i: out.append((s, "soft_transition", "chapter"))
        elif b["headline"]: out.append((s + b["head_at"], "subtle_pop", "headline"))
        if w.get("kind") == "check": out += [(s + t, "ui_click", "steps item") for t in b["item_at"]]
        elif w.get("kind") in ("ring", "meter"): out.append((s + b["widget_at"], "marker_pop", "ring"))
        elif w.get("kind") == "split": out.append((s + 0.05, "marker_clack", "versus item"))
    kept = []
    for t, sfx, src in sorted(out):
        if not kept or t - kept[-1]["t"] >= 0.6: kept.append({"t": t, "sfx": sfx, "source": src})
    return kept

# ---- the run -----------------------------------------------------------------------------------------------------------------------------------------------------------
def run(sents: List[dict], voiceover: str, out_path, *, quality: str, title: str, cancelled, prog, log, media_only: bool, table, generate: bool, flow_mode: str, flow_settings, flow_accounts,
        max_seconds: float, sound: bool, write_report: bool, ff: str) -> dict:
    from . import engine as E, parallel_draw as PD
    t0 = time.time(); W, H = T.SIZES[quality]; prog(0.01, "planning and checking the scenes"); bs = plan(sents, log)
    if media_only:
        from . import library as L
        return {"ok": True, "media_only": True, "scenes": len(bs), "requests": [{"no": b["no"], "text": b["text"], "prompt": b["pic_prompt"], "cached": (L.find(art_id(b["pic_prompt"])) or {}).get("path"),
                                                                              "refs": False, "qc": True} for b in bs if not b["same"]]}
    prog(0.05, "pictures"); pictures(bs, table, generate, flow_settings, flow_accounts, flow_mode, log)
    if cancelled(): raise E.Cancelled("cancelled")
    _fail(check_pictures(bs, log), "change these pictures in the Visuals tab, then Render again; no video was made")
    log("[SLATE] all pictures passed the checks")
    end = min(bs[-1]["end"], max_seconds) if max_seconds else bs[-1]["end"]; bs = [b for b in bs if b["start"] < end]; n = round(end * T.FPS); starts = [round(b["start"] * T.FPS) for b in bs] + [n]
    out_path = Path(out_path); out_path.parent.mkdir(parents=True, exist_ok=True); tmp = out_path.with_name(out_path.name + ".part"); work = Path(tempfile.mkdtemp(prefix="slate_run_"))
    try:
        audio = voiceover
        if voiceover and sound:
            prog(0.09, "sound mix"); from . import sound as SND
            audio, notes = SND.mix(bs, voiceover, work, end, title=title, ffmpeg=ff, log=log)
            for m in notes: log(f"[SLATE SOUND] {m}")
        if not PD.render(bs, starts, n, n, None, W, H, audio or None, tmp, cancelled, prog, log, ff):      # one core: the same worker code, here, in stretches so Stop is seen
            import pickle
            state = work / "plan.pkl"; state.write_bytes(pickle.dumps({"scenes": bs, "starts": starts, "n_narr": n, "card": None, "W": W, "H": H, "theme": T.THEME})); parts = []
            for a in range(0, n, 150):
                if cancelled(): raise E.Cancelled("cancelled")
                p = work / f"p{a:07d}.mp4"; PD.draw_chunk(str(state), a, min(n, a + 150), str(p), str(work / "prog"), str(work / "STOP"), ff); parts.append(p); prog(0.10 + 0.85 * min(n, a + 150) / n, f"drawing {min(n, a + 150)}/{n} frames")
            lst = work / "parts.txt"; lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
            cmd = [ff, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst)] + (["-i", str(audio), "-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", "192k", "-af", "apad", "-t", f"{n / T.FPS:.3f}"] if audio else [])
            r = PD._run(cmd + ["-c:v", "copy", "-movflags", "+faststart", "-f", "mp4", str(tmp)], capture_output=True, timeout=3600)
            if r.returncode: raise RuntimeError("joining the video failed: " + (r.stderr or b"").decode(errors="replace")[-400:])
        os.replace(tmp, out_path)
    finally:
        shutil.rmtree(work, ignore_errors=True); tmp.unlink(missing_ok=True)
    rep = {"ok": True, "out": str(out_path), "style": "slate", "quality": quality, "size": [W, H], "fps": T.FPS, "frames": n, "video_seconds": round(n / T.FPS, 2), "seconds": round(time.time() - t0, 2), "not_implemented": [],
           "scenes": [{k: v for k, v in b.items() if k != "words"} for b in bs]}
    if write_report: Path(str(out_path) + ".rep_theory.json").write_text(json.dumps(rep, indent=1, default=str), encoding="utf-8")
    prog(1.0, "done"); return rep
