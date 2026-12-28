"""Gym Diorama (theme "diorama"): Fern / Hoog documentary matte 3D gym dioramas with value-first biomechanical HUD telemetry and printed journal-receipt citation cards.

Built from the owner's production spec (CLAUDE.md, 2026-12-28). Like Slate (slate.py) it shares the Rep Theory page, voice alignment, Flow pictures, sound mix and frame
workers, but plans, checks and draws on its own. Everything on screen comes from the scenes CSV; the CSV is required.

  plan()            rows -> beats, then check(): a broken rule (shot rotation, framing layout, numbers the narration never says, a study without its receipt, the end-screen
                    zone...) stops the run BEFORE any picture is made, with every problem and its CSV row at once
  check_pictures()  every picture is there, 16:9, full bleed, with a clean #16191C void on its HUD side and the right accent colour: a broken rule stops the run before a frame is drawn
  draw_frame()      one frame from the plan alone (parallel_draw.py calls it through engine.draw_frame)

The final master is always 1920x1080 at 30 fps, H.264 CRF 16 preset slow (parallel_draw.encode_args), plates scaled with Lanczos only, 2.5% grain and a PI/6 vignette over everything."""
from __future__ import annotations
import hashlib, json, math, os, re, shutil, tempfile, time
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
from PIL import Image, ImageDraw

from . import theme as T
from .slate import DANGLING, NUM, _art, _cap, _mix, _norm_num, _number_at, _over, _said_at, _text, _w, _wrap, numbers, spoken_numbers

# ---- locked tokens (spec section 2) ------------------------------------------------------------------------------------------------------------------------------------------
VOID, CONCRETE = (22, 25, 28), (58, 63, 66)
PANEL, STROKE = (22, 25, 28, 214), (234, 230, 223, 46)            # hud-panel rgba(22,25,28,0.84), hud-stroke rgba(234,230,223,0.18)
BONE, MUTED, RED, TEAL = (234, 230, 223), (154, 165, 171), (201, 74, 56), (67, 133, 128)
PAPER, INK, HILITE = (239, 236, 228), (28, 32, 35), (230, 194, 90)
TRACK = (234, 230, 223, 36)
SEM = {"bad": RED, "good": TEAL, "neutral": BONE}
BODY_FONT = "Inter-SemiBold.ttf"                                  # eyebrows, checklists, protocol lines, citations; headlines and rings are DIN Condensed (theme HEAD_FONT)

EYEBROWS = {"MECHANISM": None, "TEST": None, "TRAP": "bad", "DATA": None, "CUE": "good", "PROTOCOL": "good", "SAFETY": "bad", "NEXT VIDEO": None}      # the tone an eyebrow demands

# ---- the 8 framing layouts (spec section 4) and the 6 shot scales (section 3) --------------------------------------------------------------------------------------------
LAYOUTS = ("diorama_right", "diorama_left", "wide_diorama", "split_diorama", "cutaway_right", "cutaway_left", "macro_clay_right", "macro_clay_left")
LAYOUT_ALIAS = {"wide": "wide_diorama", "split": "split_diorama", "macro_right": "macro_clay_right", "macro_left": "macro_clay_left"}
def hud_side(layout: str) -> Optional[str]:
    """Where the open void (and so the HUD) is: a subject on the right leaves the left side open."""
    return "left" if layout.endswith("_right") else "right" if layout.endswith("_left") else None

SHOTS = ("topdown", "specimen", "grip_macro", "pad_macro", "split", "wide")
SHOT_ALIAS = {"top": "topdown", "top-down": "topdown", "birdseye": "topdown", "overhead": "topdown", "cutaway": "specimen", "anatomy": "specimen", "grip": "grip_macro",
              "equipment": "grip_macro", "macro": "grip_macro", "pad": "pad_macro", "body": "pad_macro", "establishing": "wide", "payoff": "wide"}
SHOT_LAYOUTS = {"topdown": ("diorama_right", "diorama_left"), "specimen": ("cutaway_right", "cutaway_left"), "grip_macro": ("macro_clay_right", "macro_clay_left"),
                "pad_macro": ("cutaway_right", "cutaway_left", "macro_clay_right", "macro_clay_left"), "split": ("split_diorama",), "wide": ("wide_diorama", "diorama_right", "diorama_left")}
SHOT_TEXT = {"topdown": "Bird's-eye top-down camera looking straight down from 90 degrees overhead", "specimen": "Anatomical specimen cutaway resting on a beveled dark concrete specimen plinth",
             "grip_macro": "Extreme macro close-up of the equipment and the grip", "pad_macro": "Tight body-part macro close-up", "split": "Overhead side-by-side split comparison",
             "wide": "Wide establishing view of the whole floating gym diorama"}
_V = "clean, completely empty deep matte charcoal (#16191C) studio void with nothing in it"
FRAME = {"diorama_right": f"Framing: the gym diorama and mannequin sit on the right 55% of the 16:9 frame; the left 45% is {_V}.",
         "diorama_left": f"Framing: the gym diorama and mannequin sit on the left 55% of the 16:9 frame; the right 45% is {_V}.",
         "wide_diorama": "Framing: one centered full-frame floating gym diorama with soft floor shadows inside the studio void.",
         "split_diorama": ("Framing: two symmetrical side-by-side lifting platforms separated by a thin recessed steel strip down the exact center; the left platform shows the wrong form with a "
                           "subtle matte muted brick-red (#C94A38) accent, the right platform shows the fixed form with a subtle matte muted teal (#438580) accent, same mannequin, same camera angle."),
         "cutaway_right": f"Framing: the tight anatomical cutaway or body-part macro fills the right 55% of the 16:9 frame; the left 45% is {_V}.",
         "cutaway_left": f"Framing: the tight anatomical cutaway or body-part macro fills the left 55% of the 16:9 frame; the right 45% is {_V}.",
         "macro_clay_right": f"Framing: the extreme equipment, grip or fiber macro fills the right 55% of the 16:9 frame; the left 45% is {_V}.",
         "macro_clay_left": f"Framing: the extreme equipment, grip or fiber macro fills the left 55% of the 16:9 frame; the right 45% is {_V}."}
TONE_TEXT = {"bad": "Only the strained part carries a subtle matte muted brick-red (#C94A38) tint; no teal anywhere.",
             "good": "Only the stable, correctly aligned part carries a subtle matte muted teal (#438580) tint; no red anywhere.",
             "neutral": "No coloured accents: only matte black steel, off-white plaster, rubber and charcoal."}
NO_MARKS = "No arrows, no guide lines, no measuring lines, no crosshairs, no construction marks."
GYM_SUFFIX = ("16:9 Fern and Hoog documentary style stylized matte 3D Blender diorama render, floating cutaway dark interlocking rubber gym floor over a thin raw concrete subfloor slab against a "
              "deep matte charcoal studio backdrop (#16191C), realistic matte-black steel gym equipment with fine knurling and subtle chalk dust, faceless smooth matte off-white plaster anatomical "
              "mannequin with a completely blank featureless oval head (zero eyes, zero nose, zero mouth), single dramatic soft overhead volumetric spotlight casting grounded shadows, muted "
              "desaturated cinematic color grading, crisp sharp focus, subtle 35mm film grain, zero plastic gloss, zero neon glow, no text, no labels, no numbers, no watermarks.")
ANATOMY_SUFFIX = ("16:9 Fern and Hoog documentary style stylized matte 3D Blender diorama render, beveled dark concrete specimen plinth against a deep matte charcoal studio backdrop (#16191C), "
                  "sculptural matte off-white plaster bone and clay tissue cutaway, single dramatic soft overhead volumetric spotlight casting crisp architectural shadows, muted desaturated "
                  "cinematic color grading, crisp sharp focus, subtle 35mm film grain, zero plastic gloss, zero neon glow, no text, no labels, no numbers, no watermarks.")
METER_LABELS, METER_LEVELS = ("LOAD", "BAR SPEED", "CLEARANCE", "EFFORT"), {"low": 0.25, "optimal": 0.58, "high": 0.8, "overload": 0.95}

# ---- limits (spec section 7) -------------------------------------------------------------------------------------------------------------------------------------------------
WORDS_MIN, WORDS_CEIL = 8, 17          # 10-15 words a beat is the target (the CSV prompt asks for it); fewer than 8 or more than 17 is refused
MIN_BEAT, TARGET_MAX, HOLD_MAX = 4.0, 6.0, 7.0
WIDE_MAX, WIDE_WINDOW = 2, 6          # wide establishing / payoff shots: at most 2 in any 6 beats in a row
CHAPTER_S, NEXT_S = 3.5, 3.0
BANNED_STYLE = re.compile(r"\b(photo(?:s|graph\w*|real\w*)?|stock (?:footage|image|photo)|stick[- ]?figures?|cartoon\w*|comic\w*|anime|vector|clip[- ]?art|icons?|emoji|"
                          r"glossy|shiny|neon|plastic|concrete (?:blocks?|pillars?|cubes?))\b", re.I)
FACE_WORDS = re.compile(r"\b(faces?|eyes?|nose|mouth|lips|smil\w*|frown\w*|hair\w*|beard\w*|expression)\b", re.I)
DRAWN_TEXT = re.compile(r"\b(arrows?|labels?|letters?|captions?|writing|words? on)\b", re.I)
SIDE_WORDS = re.compile(r"\b(?:on|in|to|at) the (?:left|right)(?: (?:side|third|half|\d+%))?(?: of the (?:frame|picture|image))?\b", re.I)
CITE_WORDS = re.compile(r"\b(stud(?:y|ies)|trials?|meta-?analys[ie]s|researchers?|journal|published|randomi[sz]ed|participants)\b", re.I)
HL_NUM = re.compile(r"[+\-\u2212]?\d+(?:[.,]\d+)?(?:\s*[-\u2013]\s*\d+(?:[.,]\d+)?)?\s*(?:%|\u00b0|\u00d7|x\b)?")


class DioramaError(ValueError):
    """The video breaks the Gym Diorama rules: nothing was made. The message lists every problem with its CSV row."""


# ---- rows -> beats -----------------------------------------------------------------------------------------------------------------------------------------------------------
def parse_widget(cell: str) -> Optional[dict]:
    """"ring: 45°" | "ring: 60 SEC" | "ring: 2-3 RIR" | "meter: CLEARANCE | low" | "protocol: 45° ELBOW TUCK | 3 × 8 REPS | 2 MIN REST" | "split: 90° FLARE | 45° TUCK"."""
    cell = (cell or "").strip()
    if not cell: return None
    kind, sep, rest = cell.partition(":"); kind = kind.strip().lower(); parts = [re.sub(r"\s+", " ", p).strip().upper() for p in rest.split("|") if p.strip()]
    if not sep or not parts: raise ValueError(f'graphic "{cell}" is not "kind: content"')
    if kind == "ring":
        m = re.fullmatch(r"(" + NUM.pattern + r")\s*(\u00b0|DEG(?:REES?)?|%|SEC(?:ONDS?)?|S|MIN(?:UTES?)?|RIR)", parts[0])
        if len(parts) != 1 or not m: raise ValueError(f'ring "{rest.strip()}" must be one angle, hold time, RIR target or percentage, like "45°", "60 SEC", "2-3 RIR" or "80 %"')
        u = m.group(2); unit = "\u00b0" if u.startswith(("\u00b0", "DEG")) else "%" if u == "%" else "RIR" if u == "RIR" else "MIN" if u.startswith("MIN") else "SEC"
        return {"kind": "ring", "value": m.group(1).replace("-", "\u2013").replace(" ", ""), "unit": unit}
    if kind == "meter":
        if len(parts) != 2 or parts[0] not in METER_LABELS or parts[1].lower() not in METER_LEVELS: raise ValueError(f'meter must be one of {", ".join(METER_LABELS)} | one of {", ".join(METER_LEVELS)}')
        return {"kind": "meter", "label": parts[0], "level": parts[1].lower()}
    if kind == "protocol":
        if not 1 <= len(parts) <= 3 or any(not 2 <= len(p.split()) <= 7 for p in parts): raise ValueError("a protocol card has at most 3 lines of 2 to 7 words each")
        if not any(NUM.search(p) for p in parts): raise ValueError("a protocol card needs an exact number: an angle, sets x reps, a hold, a tempo or a rest")
        return {"kind": "protocol", "items": parts}
    if kind == "split":
        if len(parts) != 2 or any(not 1 <= len(p.split()) <= 4 for p in parts): raise ValueError('split needs the wrong tag and the fix tag (at most 4 words each), like "90° FLARE | 45° TUCK"')
        return {"kind": "split", "heads": [re.sub(r"^(WRONG|FIX)\s*[\u00b7:\-]\s*", "", p) for p in parts]}
    raise ValueError(f'unknown graphic "{kind}" (ring, meter, protocol or split)')

def parse_receipt(cell: str) -> Optional[dict]:
    """"2017 · SCHOENFELD META-ANALYSIS | n = 34 | 10+ weekly sets grew 39% more muscle": the trial, the sample size, the one finding (its number is highlighted)."""
    cell = (cell or "").strip()
    if not cell: return None
    parts = [p.strip() for p in cell.split("|")]
    if len(parts) != 3: raise ValueError('receipt must be "YEAR · TRIAL NAME | n = 34 | the finding with its number"')
    src, n, find = parts
    if not re.search(r"\b(?:19|20)\d{2}\b", src): raise ValueError(f'receipt source "{src}" needs the study year')
    m = re.fullmatch(r"n\s*=\s*([\d,]+)", n, re.I)
    if not m: raise ValueError(f'receipt sample size "{n}" must be like "n = 34"')
    hm = HL_NUM.search(find)
    if not hm: raise ValueError(f'receipt finding "{find}" needs its exact number')
    if len(find.split()) > 12: raise ValueError(f'receipt finding "{find}" is over 12 words')
    a, b = hm.span(); a += len(hm.group(0)) - len(hm.group(0).lstrip()); b -= len(hm.group(0)) - len(hm.group(0).rstrip())
    return {"source": re.sub(r"\s+", " ", src).upper(), "n": m.group(1).replace(",", ""), "finding": find, "hl": (a, b)}

def headline_problem(head: str, text: str) -> str:
    """Why this headline is not a complete 2 to 5 word mechanical idea ("" = fine)."""
    ws = head.split()
    if not 2 <= len(ws) <= 5: return f'headline "{head}" must be 2 to 5 words'
    if "/" in head: return f'headline "{head}" joins two scraps with a slash'
    if ws[0].strip(".,") in DANGLING - {"IF", "IN", "ON", "NO"} or ws[-1].strip(".,") in DANGLING: return f'headline "{head}" is a cut-off fragment'
    if not any(re.search(r"[A-Z]{3,}", w) for w in ws): return f'headline "{head}" has no idea in it, only numbers or short words'
    if re.fullmatch(r"(TRAIN HARD|BE CONSISTENT|NO PAIN,? NO GAIN|STAY STRONG|PUSH HARDER|NEVER GIVE UP|LET'?S GO)", head): return f'headline "{head}" is filler, not a mechanism or a cue'
    return ""

def beats(rows: List[dict]) -> tuple:
    """(beats, problems, notes) from the timed CSV rows, before any joining."""
    out, bad, notes = [], [], []; section = ""
    for i, r in enumerate(rows):
        no = i + 1; g = lambda k: str(r.get(k) or "").strip()
        say = lambda m: bad.append(f"row {no}: {m}")
        ch = g("chapter"); section = ch or section; text = g("text")
        tone = g("tone").lower() or "neutral"; eb = g("eyebrow").upper(); head = re.sub(r"\s+", " ", g("headline")).upper()
        shot = g("shot").lower().replace(" ", "_"); shot = SHOT_ALIAS.get(shot, shot); layout = g("layout").lower().replace(" ", "_").replace("-", "_"); layout = LAYOUT_ALIAS.get(layout, layout)
        nw = len(text.split())
        if not text: say("no narration in text")
        elif nw > WORDS_CEIL: say(f"{nw} words: a beat is 10 to 15 words, never over {WORDS_CEIL}; split this row")
        elif nw < WORDS_MIN: say(f"{nw} words: a beat is 10 to 15 words; join this row with its neighbour")
        elif not 10 <= nw <= 15: notes.append(f"row {no}: {nw} words (10 to 15 is the target)")
        if tone not in SEM: say(f'tone "{tone}" must be bad, good or neutral'); tone = "neutral"
        if shot not in SHOTS: say(f'shot "{g("shot")}" must be one of {", ".join(SHOTS)}'); shot = "topdown"
        if layout not in LAYOUTS: say(f'layout "{g("layout")}" must be one of {", ".join(x.upper() for x in LAYOUTS)}'); layout = SHOT_LAYOUTS[shot][0]
        if layout not in SHOT_LAYOUTS[shot]: say(f"a {shot} shot is framed {' or '.join(x.upper() for x in SHOT_LAYOUTS[shot])}, not {layout.upper()}")
        if eb and eb not in EYEBROWS: say(f'eyebrow "{eb}" is not allowed (only {", ".join(EYEBROWS)})'); eb = ""
        try: w = parse_widget(g("graphic"))
        except ValueError as ex: say(str(ex)); w = None
        try: rc = parse_receipt(g("receipt"))
        except ValueError as ex: say(str(ex)); rc = None
        prompt = g("prompt")
        if not prompt: say("no picture described (prompt is empty): every beat is a diorama, never a blank or text-only screen")
        for rx, why in ((BANNED_STYLE, "asks for another look"), (FACE_WORDS, "gives the mannequin a face or hair (its head is blank)"), (DRAWN_TEXT, "asks for drawn arrows, labels or words")):
            m = rx.search(re.sub(r"\bbird(?:'|\u2019)?s[- ]eye\b", "overhead", prompt, flags=re.I))      # a bird's-eye camera is not the mannequin's eye
            if m: say(f'the picture {why} ("{m.group(0)}")')
        if SIDE_WORDS.search(prompt): notes.append(f"row {no}: left / right wording taken out of the prompt (the layout column places the subject)")
        split = layout == "split_diorama"
        if split and not (w and w["kind"] == "split"): say('a split comparison needs its two tags in graphic, like "split: 90° FLARE | 45° TUCK"')
        if w and w["kind"] == "split" and not split: say("a split graphic needs the SPLIT_DIORAMA layout and the split shot")
        if split and (head or rc): say("a split comparison has no open void for a headline or a receipt: use the two tags")
        if layout == "wide_diorama" and (head or w or rc): say("a WIDE_DIORAMA carries only the chapter bar: use DIORAMA_LEFT / DIORAMA_RIGHT for a headline, graphic or receipt")
        if eb and not head: say(f"eyebrow {eb} has no headline under it")
        if head:
            p = headline_problem(head, text)
            if p: say(p)
        key = g("key").upper()
        if key and key not in head.split(): say(f'key word "{key}" is not in the headline "{head}"')
        if EYEBROWS.get(eb) and tone != EYEBROWS[eb]:
            if g("tone"): say(f"{eb} is always {'red (bad)' if EYEBROWS[eb] == 'bad' else 'teal (good)'}, but the tone is {tone}")
            else: tone = EYEBROWS[eb]
        if w and w["kind"] == "protocol" and tone == "bad": say("a protocol card is the fix: its tone is good, never bad")
        if w and w["kind"] == "meter" and w["level"] == "overload" and tone != "bad": say(f"a meter at overload must have the tone bad, not {tone}")
        if w and rc: say("a receipt and a graphic on one screen: the receipt takes the whole void, put the graphic on the next row")
        for word, t2 in (("teal", "bad"), ("red", "good")):
            if tone == t2 and not split and re.search(rf"\b{word}\b", prompt, re.I): say(f"the picture asks for {word} in a {tone} beat")
        out.append({"rows": [no], "text": text, "chapter": ch, "section": section, "tone": tone, "shot": shot, "layout": layout, "eyebrow": eb, "headline": head, "key": key, "widget": w,
                    "receipt": rc, "prompt": prompt, "start": float(r["start"]), "end": float(r["end"]), "words": list(r.get("words") or [])})
    return out, bad, notes

def _has_hud(b: dict) -> bool: return bool(b["headline"] or b["widget"] or b["receipt"])

def join_short(bs: List[dict], notes: List[str]) -> List[dict]:
    """A beat under 4 s joins a neighbour of its chapter when the two stay within 7 s, only one carries graphics, and no shot scale repeats next to the joined beat.
    The final (end-screen) beat is never joined."""
    i = 0
    while i < len(bs):
        b = bs[i]
        if b["end"] - b["start"] >= MIN_BEAT: i += 1; continue
        def fits(p):
            a, c = bs[p], bs[p + 1]
            if c is bs[-1] or c["end"] - a["start"] > HOLD_MAX or c["chapter"] or (_has_hud(a) and _has_hud(c)) or "split_diorama" in (a["layout"], c["layout"]) or a["tone"] != c["tone"]: return False
            keep = c if _has_hud(c) and not _has_hud(a) else a
            return not ((p and bs[p - 1]["shot"] == keep["shot"]) or (p + 2 < len(bs) and bs[p + 2]["shot"] == keep["shot"]))
        pair = i - 1 if i and fits(i - 1) else i if i + 1 < len(bs) and fits(i) else None
        if pair is None: i += 1; continue
        a, c = bs[pair], bs[pair + 1]; keep = c if _has_hud(c) and not _has_hud(a) else a
        m = dict(keep, rows=a["rows"] + c["rows"], text=f"{a['text']} {c['text']}".strip(), chapter=a["chapter"], section=a["section"], start=a["start"], end=c["end"], words=a["words"] + c["words"])
        notes.append(f"rows {m['rows'][0]}-{m['rows'][-1]}: too short on their own, one picture for both"); bs[pair:pair + 2] = [m]; i = pair
    return bs

def picture_prompt(b: dict) -> str:
    """The locked prompt of one picture: shot scale, the CSV's description, the framing layout, the tone, then the matching text-free style lock."""
    desc = re.sub(r"\s+", " ", SIDE_WORDS.sub("", b["prompt"])).strip().rstrip(".")
    parts = [f"{SHOT_TEXT[b['shot']]}: {desc}.", FRAME[b["layout"]]] + ([] if b["layout"] == "split_diorama" else [TONE_TEXT[b["tone"]]]) + [NO_MARKS]
    return " ".join(parts + [ANATOMY_SUFFIX if b["shot"] == "specimen" else GYM_SUFFIX])

def layout_of_prompt(prompt: str) -> str: return next((k for k, v in FRAME.items() if v in prompt), "wide_diorama")

def _shown_numbers(b: dict) -> tuple:
    """(headline numbers, graphic / receipt numbers) on this beat's screen. The receipt's year is the citation, not a stat."""
    w, rc = b["widget"] or {}, b["receipt"] or {}
    g = ([_norm_num(w["value"])] if w.get("kind") == "ring" else []) + [n for it in w.get("items", []) + w.get("heads", []) for n in numbers(it)]
    if rc: g += [rc["n"]] + numbers(rc["finding"])
    return numbers(b["headline"]), g

def check(bs: List[dict]) -> List[str]:
    """The checklist that can be read from the plan alone. Every line is a broken rule."""
    bad = []
    for i, b in enumerate(bs):
        say = lambda m: bad.append(f"row {b['rows'][0]}: {m}")
        heard = spoken_numbers(" ".join(x["text"] for x in bs[max(0, i - 1):i + 2]))      # the number may be said in the beat just before or after
        head, shown = _shown_numbers(b); w = b["widget"] or {}
        if len(set(head)) > 1: say(f"more than one number in the headline ({', '.join(head)})")
        if w.get("kind") == "ring" and head and set(head) != {_norm_num(w["value"])}: say(f"two different numbers on one screen ({_norm_num(w['value'])} and {', '.join(head)})")
        elif head and shown and not set(head) <= set(shown): say(f"the headline's number {', '.join(head)} is not the graphic's or the receipt's")
        for n in set(head + shown):
            if not all(p in heard for p in n.split("-")): say(f"the number {n} is never said in the narration here")
        if CITE_WORDS.search(b["text"]) and not b["receipt"] and not any(CITE_WORDS.search(x["text"]) and x["receipt"] for x in bs[max(0, i - 1):i + 2]):
            say(f'the narration cites a study ("{CITE_WORDS.search(b["text"]).group(0)}") but no receipt shows it: fill the receipt column')
        if i and b["shot"] == bs[i - 1]["shot"]: say(f"the same shot scale ({b['shot']}) two beats in a row: rotate to another of {', '.join(SHOTS)}")
        win = bs[max(0, i - WIDE_WINDOW + 1):i + 1]
        if b["shot"] == "wide" and sum(x["shot"] == "wide" for x in win) > WIDE_MAX: say(f"more than {WIDE_MAX} wide shots in {WIDE_WINDOW} beats (keep wides for chapter openers and payoffs)")
        if i and b["prompt"].strip().lower() == bs[i - 1]["prompt"].strip().lower(): say("the same picture as the row before: every beat shows a new angle")
    if bs:
        e = bs[-1]
        if e["layout"] != "diorama_left" or _has_hud(e): bad.append(f"row {e['rows'][0]}: the final beat is the end screen: DIORAMA_LEFT with no headline, graphic or receipt (the right 45% stays open for the end card)")
    seen: Dict[str, int] = {}
    for b in bs:
        k = b["prompt"].strip().lower()
        if k in seen and seen[k] != b["rows"][0] and b["rows"][0] - seen[k] > 1: bad.append(f"row {b['rows'][0]}: the same picture is described as on row {seen[k]}")
        seen.setdefault(k, b["rows"][0])
    return bad

def _fail(problems: List[str], when: str) -> None:
    if problems: raise DioramaError(f"Gym Diorama check: {len(problems)} problem(s), {when}.\n" + "\n".join(f"- {p}" for p in problems))

def _time_hud(b: dict) -> None:
    dur = b["end"] - b["start"]; b["head_at"] = 0.35; b["widget_at"] = 0.7 if b["headline"] else 0.35; w = b["widget"]; rc = b["receipt"]
    if rc:
        b["receipt_at"] = b["widget_at"]; v = rc["finding"][rc["hl"][0]:rc["hl"][1]]
        b["hl_at"] = min(max(b["receipt_at"] + 0.6, _number_at(b, numbers(v)[0]) if numbers(v) else 0.0), max(b["receipt_at"] + 0.6, dur - 1.0))
    if not w: return
    if w["kind"] == "protocol":
        n = len(w["items"]); last = b["widget_at"]; ats = []
        for k, it in enumerate(w["items"]):
            t = max(_said_at(b, it, b["widget_at"] + 0.3 + k * max(0.5, (dur - 1.8) / n)), last + 0.35); t = min(t, dur - 0.8 - 0.35 * (n - 1 - k)); ats.append(max(0.3, t)); last = ats[-1]
        b["item_at"] = ats
    elif w["kind"] == "ring": b["widget_at"] = min(max(0.35, _number_at(b, w["value"])), max(0.35, dur - 1.6))
    elif w["kind"] == "split": b["turn_at"] = min(max(1.2, _said_at(b, w["heads"][1], dur * 0.5)), dur - 0.8)

MOVES = ({"z": (1.0, 1.04), "dx": (0.0, 0.0)}, {"z": (1.03, 1.03), "dx": (-0.0075, 0.0075)}, {"z": (1.04, 1.0), "dx": (0.0, 0.0)}, {"z": (1.03, 1.03), "dx": (0.0075, -0.0075)})
def _shots(b: dict, i: int) -> List[dict]:
    """Grounded documentary moves (push-in 1.00->1.04, horizontal drift 1.5%, pull-out 1.04->1.00), a different direction every beat; a beat over 6 s cuts once to a
    closer framing at a pause, so no framing is held over 7 s."""
    dur = b["end"] - b["start"]; mv = MOVES[i % len(MOVES)]
    if dur <= TARGET_MAX or b["layout"] == "split_diorama": return [dict(mv, a=0.0, b=dur)]
    n = math.ceil(dur / TARGET_MAX); cuts = [0.0]
    for k in range(1, n):
        ideal = dur * k / n; gaps = [(abs(float(w["t0"]) - b["start"] - ideal), float(w["t0"]) - b["start"]) for w in b["words"][1:] if cuts[-1] + 2.0 < float(w["t0"]) - b["start"] < dur - 2.0]
        cuts.append(min(gaps)[1] if gaps and min(gaps)[0] < 0.9 else ideal)
    cuts.append(dur)
    return [dict(mv if k % 2 == 0 else {"z": (1.10, 1.13), "dx": (0.0, 0.0)}, a=a, b=c) for k, (a, c) in enumerate(zip(cuts, cuts[1:]))]

def plan(rows: List[dict], log=lambda m: None) -> List[dict]:
    """The whole video from the timed CSV rows. Raises DioramaError with every problem at once; nothing has been drawn or requested then."""
    if not rows or not any(str(r.get("prompt") or "").strip() for r in rows):
        raise DioramaError("Gym Diorama needs its scenes CSV: every diorama, headline, graphic and receipt comes from it. Click Copy the CSV prompt, then choose the saved file as the Scenes file.")
    bs, bad, notes = beats(rows); _fail(bad, "fix these rows in the CSV; no picture was made")
    bs = join_short(bs, notes); _fail(check(bs), "fix these rows in the CSV; no picture was made")
    order = list(dict.fromkeys(b["section"] for b in bs if b["section"])); tone_of = {}
    for s in order:
        t = [b["tone"] for b in bs if b["section"] == s]; tone_of[s] = "bad" if t.count("bad") > t.count("good") else "good"
    for i, b in enumerate(bs):
        prev = bs[i - 1] if i else None
        b["no"] = b["rows"][0]; b["kind"] = "diorama"; b["art"] = ""; b["decisions"] = [f"{b['layout']}, {b['shot']}, {b['tone']}"]
        b["pic_prompt"] = picture_prompt(b); b["shots"] = _shots(b, i)
        new = bool(b["chapter"]) and b["section"] in order and (i == 0 or b["section"] != prev["section"])
        b["chapter_card"] = {"n": order.index(b["section"]) + 1, "of": len(order), "title": b["section"].upper()} if new else None
        b["part"] = {"n": order.index(b["section"]) + 1, "of": len(order)} if b["section"] in order else None
        b["cut"] = "hard" if not i else "wipe" if new else "dissolve" if b["tone"] != prev["tone"] or b["shot"] == "specimen" else "hard"
        b["accent"] = tone_of.get(b["section"], "good"); _time_hud(b)
        nxt = next((x for x in bs[i + 1:] if x["section"] != b["section"]), None)
        b["next"] = {"at": nxt["start"] - NEXT_S - b["start"], "title": nxt["section"].upper(), "accent": tone_of.get(nxt["section"], "good")} if nxt else None
    for n in notes: log(f"[GYM DIORAMA] {n}")
    d = [b["end"] - b["start"] for b in bs]; short = [str(b["rows"][0]) for b in bs if b["end"] - b["start"] < MIN_BEAT]
    log(f"[GYM DIORAMA] {len(bs)} beats, {len({b['pic_prompt'] for b in bs})} pictures, {sum(d) / len(d):.1f} s a beat; checks passed" + (f"; under {MIN_BEAT:.0f} s (nothing to join them with): rows {', '.join(short)}" if short else ""))
    return bs

# ---- pictures ----------------------------------------------------------------------------------------------------------------------------------------------------------------
def art_id(prompt: str) -> str: return "diorama_" + hashlib.sha1(prompt.encode("utf-8")).hexdigest()[:12]

def picture_problems(path: str, prompt: str) -> List[str]:
    """What the pixels say against the rules (no model, milliseconds): 16:9, full bleed, a clean dark void on the HUD side, the right accent colour."""
    try: im = Image.open(path).convert("RGB")
    except Exception as ex: return [f"the picture cannot be read ({type(ex).__name__})"]
    w, h = im.size; out = []
    if w / h < 1.55: out.append(f"not a 16:9 picture ({w}x{h})")
    a = np.asarray(im.resize((320, 180), Image.LANCZOS)).astype(np.float32); lum = a.mean(axis=2); lay = layout_of_prompt(prompt)
    edges = {"left": lum[:, :4], "right": lum[:, -4:], "top": lum[:4], "bottom": lum[-4:]}
    dark = [k for k, e in edges.items() if (e < 6).mean() > 0.92]
    if dark: out.append(f"pure black letterbox border ({', '.join(dark)})")
    side = hud_side(lay)
    if side:
        z = lum[22:158, 8:130] if side == "left" else lum[22:158, 190:312]
        g = np.abs(np.diff(z, axis=1))[:-1] + np.abs(np.diff(z, axis=0))[:, :-1]
        if (g > 26).mean() > 0.08: out.append(f"the {side} side is not an empty studio void")
        if z.mean() > 80: out.append(f"the {side} void is too light for the HUD (it should be the deep #16191C charcoal)")
    near = lambda c, r: float((np.sqrt(((a - np.array(c, np.float32)) ** 2).sum(axis=2)) < r).mean())
    if TONE_TEXT["good"] in prompt and near(RED, 34) > 0.012: out.append("red accent in a correct-form picture")
    if TONE_TEXT["bad"] in prompt and near(TEAL, 26) > 0.03: out.append("teal accent in a strain picture")
    return out

def stronger(prompt: str, problems: List[str]) -> str:
    """The one redraw's wording."""
    s = " ".join(problems); add = []
    if "border" in s or "16:9" in s: add.append("The render fills the whole landscape frame to every edge, no black bars.")
    if "void" in s: add.append(f"The {hud_side(layout_of_prompt(prompt)) or 'empty'} 45% of the frame is only the bare deep matte charcoal (#16191C) studio backdrop: no equipment, no floor, no light spill, nothing.")
    if "red accent" in s: add.append("Absolutely no red anywhere.")
    if "teal accent" in s: add.append("Absolutely no teal or green anywhere.")
    return " ".join([prompt] + add)

def pictures(bs: List[dict], table: Optional[Dict[int, dict]], generate: bool, settings: Optional[dict], accounts, mode: str, log) -> None:
    """Every beat's picture file (b["art"], a path): the Visuals tab's choice, the library, or (command line only) Flow."""
    from . import library as L
    todo: Dict[str, str] = {}
    for b in bs:
        aid = art_id(b["pic_prompt"]); pick = (table or {}).get(b["no"]); b["supplied"] = False
        if pick and pick.get("ok") and pick.get("path") and Path(pick["path"]).is_file():
            b["art"] = str(pick["path"]); b["supplied"] = str(pick.get("source")) not in ("flow_image", "image")
            if not b["supplied"] and " ".join(str(pick.get("query") or "").split()) == b["pic_prompt"] and not L.find(aid):
                L.register(b["art"], id=aid, kind="scene", subject=b["prompt"][:120], prompt=b["pic_prompt"], source="flow", style="diorama-v1", notes="from the Visuals tab")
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
                                                        Path(tempfile.mkdtemp(prefix="diorama_")), log=log) or {}
            for n, k in enumerate(keys):
                p = getattr(res.get(str(n + 1)), "path", None); old = L.find(k)
                if p and Path(p).is_file() and (not old or len(picture_problems(p, ids[k])) < len(picture_problems(old["path"], ids[k]))):
                    L.register(p, id=k, kind="scene", subject=k, prompt=ids[k], source="flow", style="diorama-v1")
        log(f"[GYM DIORAMA] asking Flow for {len(todo)} picture(s)"); make(todo, todo)
        redo = {k: stronger(p, picture_problems(L.find(k)["path"], p)) if L.find(k) else p for k, p in todo.items() if not L.find(k) or picture_problems(L.find(k)["path"], p)}
        if redo: log(f"[GYM DIORAMA] {len(redo)} picture(s) missing or off the rules, asked once more"); make(redo, todo)
    for b in bs:
        if not b["art"]: got = L.find(art_id(b["pic_prompt"])); b["art"] = got["path"] if got else ""

def check_pictures(bs: List[dict], log=lambda m: None) -> List[str]:
    bad = []; seen: Dict[str, int] = {}
    for b in bs:
        if not b["art"] or not Path(b["art"]).is_file(): bad.append(f"scene {b['no']}: no picture"); continue
        bad += [f"scene {b['no']}: {p}" for p in picture_problems(b["art"], b["pic_prompt"])]
        k = hashlib.sha1(Path(b["art"]).read_bytes()).hexdigest()
        if k in seen: bad.append(f"scene {b['no']}: the same picture as scene {seen[k]}")
        seen.setdefault(k, b["no"])
        if b.get("supplied"): log(f"[GYM DIORAMA] scene {b['no']}: your own picture; its look cannot be checked by code")
    return bad

# ---- drawing -----------------------------------------------------------------------------------------------------------------------------------------------------------------
def _head(px: float): return T.font(T.HEAD_FONT, max(8, round(px)))
def _body(px: float): return T.font(BODY_FONT, max(8, round(px)))
def _panel(d, box, r: float, a: float, s: float, fill=PANEL) -> None: d.rounded_rectangle(box, r, fill=_mix(fill, a), outline=_mix(STROKE, a), width=max(1, round(1 * s)))

def _picture(b: dict, t: float, W: int, H: int) -> Image.Image:
    """The plate (cut to 16:9, never boxed) under the beat's camera move, scaled with Lanczos only."""
    src = _art(b["art"], W, H); sh = next((s for s in b["shots"] if t < s["b"]), b["shots"][-1]); p = T.ease_in_out(min(1.0, max(0.0, (t - sh["a"]) / max(0.1, sh["b"] - sh["a"]))))
    z = sh["z"][0] + (sh["z"][1] - sh["z"][0]) * p; dx = sh["dx"][0] + (sh["dx"][1] - sh["dx"][0]) * p; w, h = src.size; cw, ch = w / z, h / z
    side = hud_side(b["layout"]); ax = 0.5 if dx or not side else 0.0 if side == "left" else 1.0      # a push holds the void side still: the empty void only ever gets wider
    x = min(max(0.0, (w - cw) * ax + dx * w), w - cw); y = (h - ch) * 0.5
    return src.resize((W, H), Image.LANCZOS, box=(x, y, x + cw, y + ch))

COL_W, MARGIN, METER_GAP = 700, 64, 110
def _column(b: dict) -> tuple:
    """(x, width) of the HUD column at 1080p: inside the open 45% void; narrower when the load meter stands at the outer edge."""
    meter = METER_GAP if (b["widget"] or {}).get("kind") == "meter" else 0
    if hud_side(b["layout"]) == "left": return MARGIN + 16 + meter, COL_W - meter
    return 1920 - MARGIN - 16 - COL_W, COL_W - meter

def _headline(b: dict, width: float, s: float) -> tuple:
    for px in range(72, 39, -2):
        f = _head(px * s); lines = _wrap(b["headline"].split(), f, width * s)
        if lines: return f, lines
    return f, [b["headline"].split()]

def _receipt_h(rc: dict, width: float, s: float) -> tuple:
    f = _body(32 * s); lines = _wrap(rc["finding"].split(), f, (width - 60 * s)) or [rc["finding"].split()]
    if len(lines) == 2 and max(_w(f, " ".join(l)) for l in lines) > width - 60 * s: f = _body(26 * s); lines = _wrap(rc["finding"].split(), f, width - 60 * s) or [rc["finding"].split()]
    return f, lines, (30 + 24 + 12 + 24 + 22 + 16) * s + len(lines) * f.size * 1.25 + 26 * s

def _hud_layer(b: dict, t: float, W: int, H: int, img: Image.Image) -> None:
    s = W / 1920; sem = SEM[b["tone"]]; acc = sem if sem != BONE else MUTED; w = b["widget"] or {}; rc = b["receipt"]
    if w.get("kind") == "split": _split(b, t, W, H, img); return
    if not _has_hud(b): return
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(layer); x0, cw = _column(b); x = x0 * s; cwp = cw * s
    f, lines = _headline(b, cw, s) if b["headline"] else (None, []); lh = f.size * 1.02 if f else 0
    head_h = ((44 * s if b["eyebrow"] else 0) + lh * len(lines) + 22 * s) if lines else 0
    rec = _receipt_h(rc, min(cwp, 640 * s), s) if rc else None
    body_h = rec[2] if rec else {"ring": 330 * s, "protocol": (52 + 74 * len(w.get("items", []))) * s}.get(w.get("kind"), 0); gap = 40 * s if head_h and body_h else 0
    y = max(150 * s, (H - head_h - gap - body_h) / 2)
    if hud_side(b["layout"]) == "left" and b["chapter_card"]: y = max(150 * s, min(y, 820 * s - head_h - gap - body_h))      # clear of the chapter entry bar, bottom left
    if lines:      # HeadlineStack: eyebrow, condensed headline, thin accent underline
        k = T.ease_out((t - b["head_at"]) / 0.4); yy = y + (1 - k) * 14 * s
        if b["eyebrow"]:
            d.rectangle((x, yy, x + 3 * s, yy + 22 * s), fill=_mix(acc, k)); fe = _body(20 * s); _text(d, x + 16 * s, yy + (22 * s - _cap(fe)) / 2, b["eyebrow"], fe, _mix(MUTED, k), 0.14); yy += 44 * s
        widest = 0.0
        for ln in lines:
            xx = x
            for word in ln:
                wd = _text(d, xx, yy, word, f, _mix(sem if word == b["key"] and sem != BONE else BONE, k), 0.01); xx += wd + f.getlength(" ")
            widest = max(widest, xx - f.getlength(" ") - x); yy += lh
        u = T.ease_in_out((t - b["head_at"] - 0.3) / 0.45)
        if u > 0: d.rectangle((x, yy + 6 * s, x + widest * u, yy + 8 * s), fill=_mix(acc, k))
        y += head_h + gap
    if rec: _receipt(layer, d, rc, rec, t, x, y, min(cwp, 640 * s), s, hud_side(b["layout"]), b)
    elif w.get("kind") == "ring": _ring(layer, d, w, t - b["widget_at"], x + 150 * s, y + 160 * s, s, acc)
    elif w.get("kind") == "protocol": _protocol(d, w, b, t, x, y, cwp, s)
    elif w.get("kind") == "meter": _meter(d, w, t - b["widget_at"], W, H, s, acc, hud_side(b["layout"]))
    _over(img, layer)

def _ring(layer, d, w: dict, t: float, cx: float, cy: float, s: float, acc) -> None:
    """RingGauge / RingTimer: an angle draws its own sweep, a percentage its share, a hold time or an RIR target the full ring. The number itself never counts."""
    k = T.ease_out(t / 0.35)
    if k <= 0: return
    S = 3; R = 146 * s; size = math.ceil((R + 8 * s) * 2); im = Image.new("RGBA", (size * S, size * S), (0, 0, 0, 0)); dd = ImageDraw.Draw(im); c = size * S / 2; r = R * S; lw = round(6 * s * S)
    dd.ellipse((c - r, c - r, c + r, c + r), outline=_mix(TRACK, k), width=lw)
    top = float(_norm_num(w["value"]).split("-")[-1]); full = min(360.0, top) / 360 if w["unit"] == "\u00b0" else min(100.0, top) / 100 if w["unit"] == "%" else 1.0
    p = T.ease_in_out((t - 0.1) / 1.4) * full
    if p > 0: dd.arc((c - r, c - r, c + r, c + r), -90, -90 + 360 * p, fill=_mix(acc if acc != MUTED else TEAL, k), width=lw)
    layer.alpha_composite(im.resize((size, size), Image.LANCZOS), (round(cx - size / 2), round(cy - size / 2)))
    v = w["value"] + ("\u00b0" if w["unit"] == "\u00b0" else ""); px = 124 if len(v) <= 3 else 100 if len(v) <= 4 else 80; f = _head(px * s); fu = _body(26 * s)
    cell = max(f.getlength(ch) for ch in "0123456789"); ws = [cell if ch.isdigit() else f.getlength(ch) for ch in v]      # tabular figures
    unit = "" if w["unit"] == "\u00b0" else w["unit"]; x = cx - sum(ws) / 2; hh = _cap(f); y = cy - (hh + (18 * s + _cap(fu) if unit else 0)) / 2
    for ch, cwid in zip(v, ws): _text(d, x + (cwid - f.getlength(ch)) / 2, y, ch, f, _mix(BONE, k)); x += cwid
    if unit: _text(d, cx - _w(fu, unit, 0.12) / 2, y + hh + 18 * s, unit, fu, _mix(MUTED, k), 0.12)

def _meter(d, w: dict, t: float, W: int, H: int, s: float, acc, side: Optional[str]) -> None:
    """LoadMeter: a slim vertical bar on the far outer edge of the void side."""
    k = T.ease_out(t / 0.35)
    if k <= 0: return
    if side == "left": x0 = MARGIN * s; x1 = x0 + 20 * s
    else: x1 = W - MARGIN * s; x0 = x1 - 20 * s
    y0, y1 = H / 2 - 170 * s, H / 2 + 170 * s; f = _body(17 * s)
    d.rounded_rectangle((x0, y0, x1, y1), 10 * s, fill=_mix(PANEL, k), outline=_mix(STROKE, k), width=max(1, round(1 * s)))
    p = METER_LEVELS[w["level"]] * T.ease_in_out((t - 0.15) / 1.3); pad = 4 * s; full = y1 - y0 - 2 * pad
    if p * full > 12 * s: d.rounded_rectangle((x0 + pad, y1 - pad - full * p, x1 - pad, y1 - pad), 6 * s, fill=_mix(acc, k))
    lw = _w(f, w["label"], 0.12); lx = x0 if side == "left" else x1 - lw
    _text(d, lx, y0 - 18 * s - _cap(f), w["label"], f, _mix(BONE, k), 0.12); _text(d, lx if side == "left" else x1 - _w(f, w["level"].upper(), 0.12), y1 + 16 * s, w["level"].upper(), f, _mix(MUTED, k), 0.12)

def _protocol(d, w: dict, b: dict, t: float, x: float, y: float, width: float, s: float) -> None:
    """ProtocolCard: at most 3 concrete lines in a matte panel, each appearing when it is said."""
    k = T.ease_out((t - b["widget_at"]) / 0.35)
    if k <= 0: return
    n = len(w["items"]); h = (52 + 74 * n) * s - 22 * s; _panel(d, (x, y, x + width, y + h), 10 * s, k, s); d.rectangle((x, y + 18 * s, x + 3 * s, y + h - 18 * s), fill=_mix(TEAL, k))
    fi = _body(28 * s); fn = _head(30 * s); room = width - 110 * s
    while fi.size > 18 and max(_w(fi, it, 0.01) for it in w["items"]) > room: fi = _body(fi.size - 2)
    for i, it in enumerate(w["items"]):
        q = T.ease_out((t - b["item_at"][i]) / 0.35)
        if q <= 0: continue
        cy = y + 26 * s + 37 * s + i * 74 * s; xx = x + 30 * s + (1 - q) * 10 * s
        _text(d, xx, cy - _cap(fn) / 2, f"{i + 1:02d}", fn, _mix(TEAL, q * k), 0.04); _text(d, xx + 64 * s, cy - _cap(fi) / 2, it, fi, _mix(BONE, q * k), 0.01)
        if i < n - 1: d.line((x + 30 * s, cy + 37 * s, x + width - 30 * s, cy + 37 * s), fill=_mix(STROKE, q * k), width=max(1, round(s)))

def _receipt(layer, d, rc: dict, rec: tuple, t: float, x: float, y: float, width: float, s: float, side: Optional[str], b: dict) -> None:
    """JournalReceipt: a printed #EFECE4 paper excerpt sliding in from the outer edge, with the trial, the sample size and one #E6C25A highlighter swipe across the finding's number."""
    k = T.ease_out((t - b["receipt_at"]) / 0.45)
    if k <= 0: return
    f, lines, h = rec; x += (1 - k) * (-60 if side == "left" else 60) * s
    sh = Image.new("RGBA", layer.size, (0, 0, 0, 0)); ImageDraw.Draw(sh).rounded_rectangle((x + 8 * s, y + 10 * s, x + width + 8 * s, y + h + 10 * s), 6 * s, fill=(0, 0, 0, round(110 * k))); layer.alpha_composite(sh)
    d.rounded_rectangle((x, y, x + width, y + h), 6 * s, fill=_mix(PAPER, k)); px = x + 30 * s; yy = y + 30 * s
    f1, f2 = _body(19 * s), _body(19 * s); _text(d, px, yy, rc["source"], f1, _mix(INK, k), 0.06); yy += 24 * s + 12 * s
    _text(d, px, yy, f"n = {int(rc['n']):,}", f2, _mix((96, 100, 104), k), 0.04); yy += 24 * s + 22 * s
    d.line((px, yy - 11 * s, x + width - 30 * s, yy - 11 * s), fill=_mix((28, 32, 35, 70), k), width=max(1, round(s)))
    a, bb = rc["hl"]; pos = 0; u = T.ease_in_out((t - b["hl_at"]) / 0.4); lh = f.size * 1.25
    for ln in lines:      # the highlighter goes under the words of the number, then the ink on top
        xx = px; marks = []
        for word in ln:
            start = rc["finding"].find(word, pos); end = start + len(word); pos = end; wd = _w(f, word)
            if start < bb and end > a: marks.append((xx, xx + wd))
            xx += wd + f.getlength(" ")
        if marks and u > 0:
            m0, m1 = marks[0][0] - 6 * s, marks[-1][1] + 6 * s; d.rectangle((m0, yy - 4 * s, m0 + (m1 - m0) * u, yy + _cap(f) + 8 * s), fill=_mix(HILITE, k))
        xx = px
        for word in ln: _text(d, xx, yy, word, f, _mix(INK, k)); xx += _w(f, word) + f.getlength(" ")
        yy += lh

def _split(b: dict, t: float, W: int, H: int, img: Image.Image) -> None:
    """SplitDivider: a 2px bone divider, the red WRONG tag top-left and the teal FIX tag top-right; the side being talked about stays bright."""
    s = W / 1920; q = T.ease_in_out(t / 0.35); right = T.ease_in_out((t - b["turn_at"]) / 0.4); on = T.ease_in_out((t - 0.4) / 0.4); half = W // 2
    for box, dim in (((0, 0, half, H), right), ((half, 0, W, H), 1 - right)):
        a = 0.36 * dim * on
        if a > 0.004: part = img.crop(box); img.paste(Image.blend(part, Image.new("RGB", part.size, VOID), a), box[:2])
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(layer); d.rectangle((half - 1 * s, 0, half + 1 * s, H * q), fill=BONE + (255,))
    f = _head(34 * s)
    for i, (word, h, col) in enumerate(zip(("WRONG", "FIX"), b["widget"]["heads"], (RED, TEAL))):
        k = T.ease_out((t - 0.35 - 0.2 * i) / 0.35)
        if k <= 0: continue
        label = f"{word} \u00b7 {h}"; tw = _w(f, label, 0.03); bw = tw + 44 * s; y0 = 110 * s - (1 - k) * 10 * s
        x0 = half - 28 * s - bw if i == 0 else half + 28 * s
        d.rounded_rectangle((x0, y0, x0 + bw, y0 + 58 * s), 6 * s, fill=_mix(col, k), outline=_mix(STROKE, k), width=max(1, round(s)))
        _text(d, x0 + 22 * s, y0 + (58 * s - _cap(f)) / 2, label, f, _mix(BONE, k), 0.03)
    _over(img, layer)

def _chrome(bs: List[dict], i: int, t: float, W: int, H: int, img: Image.Image) -> None:
    """ChapterTag (top left, always), ChapterEntryBar (bottom left, first 3.5 s of a chapter), NextTeaser (top right, last 3 s of a chapter)."""
    b = bs[i]; s = W / 1920
    if not b["section"] or not b["part"]: return
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(layer); f = _head(22 * s); x, y = 56 * s, 44 * s; hh = 38 * s
    tag = f"PART {b['part']['n']:02d} / {b['part']['of']:02d} \u00b7 {b['section'].upper()}"
    _panel(d, (x, y, x + 40 * s + _w(f, tag, 0.08), y + hh), 6 * s, 1.0, s); d.rectangle((x + 12 * s, y + 10 * s, x + 15 * s, y + hh - 10 * s), fill=SEM[b["accent"]] + (255,))
    _text(d, x + 27 * s, y + (hh - _cap(f)) / 2, tag, f, BONE + (255,), 0.08)
    j = i
    while j > 0 and not bs[j]["chapter_card"]: j -= 1
    c = bs[j]["chapter_card"]; tc = b["start"] + t - bs[j]["start"]
    if c and tc < CHAPTER_S:
        a = min(T.ease_out(tc / 0.35), 1 - T.ease_in_out((tc - CHAPTER_S + 0.3) / 0.3)); f1, f2 = _body(17 * s), _head(46 * s); wd = max(460 * s, _w(f2, c["title"], 0.02)); x0, y0 = 56 * s, H - 56 * s - 140 * s
        _panel(d, (x0, y0, x0 + wd + 64 * s, y0 + 140 * s), 10 * s, a, s); x1 = x0 + 32 * s
        _text(d, x1, y0 + 26 * s, f"CHAPTER {c['n']:02d} / {c['of']:02d}", f1, _mix(MUTED, a), 0.14); _text(d, x1, y0 + 56 * s, c["title"], f2, _mix(BONE, a), 0.02)
        d.rectangle((x1, y0 + 112 * s, x1 + wd * T.ease_in_out((tc - 0.2) / 0.8), y0 + 115 * s), fill=_mix(SEM[b["accent"]], a))
    n = b["next"]
    if n and t >= n["at"]:
        a = T.ease_out((t - n["at"]) / 0.35); f1 = _body(17 * s); label = f"NEXT \u00b7 {n['title']}"; tw = _w(f1, label, 0.12); x1 = W - 56 * s; x0 = x1 - tw - 52 * s
        _panel(d, (x0, y, x1, y + hh), 6 * s, a, s); d.rectangle((x0 + 12 * s, y + 10 * s, x0 + 15 * s, y + hh - 10 * s), fill=_mix(SEM[n["accent"]], a))
        _text(d, x0 + 30 * s, y + (hh - _cap(f1)) / 2, label, f1, _mix(BONE, a), 0.12)
    _over(img, layer)

GRAIN = 0.025
@lru_cache(maxsize=2)
def _finish_maps(W: int, H: int) -> tuple:
    """35mm grain (2.5%) and the PI/6 vignette, one fixed sheet for the whole video: it lies on top of plates and HUD alike, never blurs, never shimmers."""
    rng = np.random.default_rng(29); fine = rng.normal(0, 1, (H, W)).astype(np.float32)
    soft = np.asarray(Image.fromarray(rng.normal(0, 1, (H // 2 + 1, W // 2 + 1)).astype(np.float32)).resize((W, H), Image.BICUBIC)); soft = soft / soft.std()
    grain = (0.9 * fine + 0.44 * soft) * 255 * GRAIN * 0.5      # two standard deviations = 2.5% of full scale
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); r = np.hypot(xx - W / 2, yy - H / 2) / math.hypot(W / 2, H / 2); vig = np.cos(r * math.pi / 6) ** 4
    return np.repeat((vig * 256).astype(np.uint16)[..., None], 3, axis=2), np.repeat(np.round(grain).astype(np.int16)[..., None], 3, axis=2)

def finish(img: Image.Image) -> Image.Image:
    v, g = _finish_maps(*img.size); a = np.multiply(np.asarray(img), v, dtype=np.uint16); a >>= 8; a = a.view(np.int16); a += g; np.clip(a, 0, 255, out=a)
    return Image.fromarray(a.astype(np.uint8))

def _beat(bs: List[dict], i: int, t: float, W: int, H: int) -> Image.Image:
    img = _picture(bs[i], t, W, H); _hud_layer(bs[i], t, W, H, img); return img

DISSOLVE_F, WIPE_F = 6, 14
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

# ---- sound -------------------------------------------------------------------------------------------------------------------------------------------------------------------
def cues(bs: List[dict]) -> List[dict]:
    """Quiet, few: a soft transition at a chapter, a soft sound when a graphic or a receipt lands. Nothing on a plain cut."""
    out = []
    for i, b in enumerate(bs):
        s, w = b["start"], b["widget"] or {}
        if b["chapter_card"] and i: out.append((s, "soft_transition", "chapter"))
        elif b["headline"]: out.append((s + b["head_at"], "subtle_pop", "headline"))
        if b["receipt"]: out.append((s + b["receipt_at"], "ui_click", "receipt"))
        if w.get("kind") == "protocol": out += [(s + t, "ui_click", "steps item") for t in b["item_at"]]
        elif w.get("kind") in ("ring", "meter"): out.append((s + b["widget_at"], "marker_pop", "ring"))
        elif w.get("kind") == "split": out.append((s + 0.05, "marker_clack", "versus item"))
    kept = []
    for t, sfx, src in sorted(out):
        if not kept or t - kept[-1]["t"] >= 0.6: kept.append({"t": t, "sfx": sfx, "source": src})
    return kept

# ---- the run -----------------------------------------------------------------------------------------------------------------------------------------------------------------
def run(sents: List[dict], voiceover: str, out_path, *, quality: str, title: str, cancelled, prog, log, media_only: bool, table, generate: bool, flow_mode: str, flow_settings, flow_accounts,
        max_seconds: float, sound: bool, write_report: bool, ff: str) -> dict:
    from . import engine as E, parallel_draw as PD
    t0 = time.time()
    if quality != "final": log("[GYM DIORAMA] the master is always full 1920x1080 at 30 fps (the spec allows no 720p or draft export); the preview setting is not used")
    W, H = T.SIZES["final"]; prog(0.01, "planning and checking the scenes"); bs = plan(sents, log)
    if media_only:
        from . import library as L
        return {"ok": True, "media_only": True, "scenes": len(bs), "requests": [{"no": b["no"], "text": b["text"], "prompt": b["pic_prompt"], "cached": (L.find(art_id(b["pic_prompt"])) or {}).get("path"),
                                                                              "refs": False, "qc": True} for b in bs]}
    prog(0.05, "pictures"); pictures(bs, table, generate, flow_settings, flow_accounts, flow_mode, log)
    if cancelled(): raise E.Cancelled("cancelled")
    _fail(check_pictures(bs, log), "change these pictures in the Visuals tab, then Render again; no video was made")
    log("[GYM DIORAMA] all pictures passed the checks")
    end = min(bs[-1]["end"], max_seconds) if max_seconds else bs[-1]["end"]; bs = [b for b in bs if b["start"] < end]; n = round(end * T.FPS); starts = [round(b["start"] * T.FPS) for b in bs] + [n]
    out_path = Path(out_path); out_path.parent.mkdir(parents=True, exist_ok=True); tmp = out_path.with_name(out_path.name + ".part"); work = Path(tempfile.mkdtemp(prefix="diorama_run_"))
    try:
        audio = voiceover
        if voiceover and sound:
            prog(0.09, "sound mix"); from . import sound as SND
            audio, notes = SND.mix(bs, voiceover, work, end, title=title, ffmpeg=ff, log=log)
            for m in notes: log(f"[GYM DIORAMA SOUND] {m}")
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
    rep = {"ok": True, "out": str(out_path), "style": "gym_diorama", "quality": "final", "size": [W, H], "fps": T.FPS, "frames": n, "video_seconds": round(n / T.FPS, 2), "seconds": round(time.time() - t0, 2),
           "encode": "libx264 crf 16 preset slow yuv420p, aac 192k", "not_implemented": [], "scenes": [{k: v for k, v in b.items() if k != "words"} for b in bs]}
    if write_report: Path(str(out_path) + ".rep_theory.json").write_text(json.dumps(rep, indent=1, default=str), encoding="utf-8")
    prog(1.0, "done"); return rep
