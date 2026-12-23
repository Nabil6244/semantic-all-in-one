"""Auto-director: narration -> a first scene plan by rules, so the AI only fixes what the checks flag.

Reads <project>/voice/sentences.json + words.json (from align), media/about.json (footage descriptions),
media/w_credits.json (photo captions) and optional build/auto.json:
    {"subject": "burmese python", "subject_tpl": "snake", "subject_params": {...}, "kick_default": "...",
     "names": {"Johan Herve Linio": "Jehan-Hervé Lignot"}}
Writes build/auto_spec.json: one entry per scene {s, e, text, kind, fn, params | media+overlay, shows}.
build_project() turns it into scenes/*.html + plan.json the same way the hand-made films do.

Rules (from the hand-made wildlife films):
  numbers with "times"      -> bars (1x vs Nx)          numbers with percent  -> gauge
  number + unit             -> counter                  year + a name         -> card
  "X, Y and Z" lists        -> icons (3 items)          a question            -> question
  very short line (<= 4 w)  -> stamp over a photo       a named animal/thing  -> footage or photo whose
                                                           description shares its words (cutout that moves if clean)
  anything else             -> the film's subject drawing (subject_tpl), else a photo still
Then: no template twice in a row, any template at most 14 times, footage <= 10 s, a clip not reused within 60 s.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ONES = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
                                    "sixteen seventeen eighteen nineteen".split())}
TENS = {w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
UNITS = {"hours": "h", "hour": "h", "days": " days", "day": " days", "months": " months", "month": " months", "years": " years",
         "year": " years", "feet": " ft", "foot": " ft", "pounds": " lb", "pound": " lb", "degrees": "°", "minutes": " min",
         "meters": " m", "kilometers": " km", "miles": " mi", "weeks": " weeks"}
STOP = set("the a an and or but of to in on at for with from that this these those is are was were be been it its they them their "
           "there then than when what which who your you his her he she we our us not no so as by up down out into over just "
           "even more most very can could would should will has have had do does did about after before while also all any "
           "each every some one two three only like how why here where until".split())
MONTHS = "january february march april may june july august september october november december".split()


def clean(w: str) -> str:
    return re.sub(r"[^\w]", "", str(w).lower())


def words_to_numbers(text: str) -> list:
    """[(value, word_index, raw)] for '44', 'forty-four', 'one hundred and thirty-two', '1.5', 'one point five'."""
    toks = re.findall(r"[\w.%-]+", text.lower())
    out, i = [], 0
    while i < len(toks):
        t = toks[i].strip(".")
        m = re.fullmatch(r"(\d+(?:\.\d+)?)%?", t.replace(",", ""))
        if m:
            out.append((float(m.group(1)), i, toks[i])); i += 1; continue
        val, used, cur = 0, 0, None
        j = i
        while j < len(toks):
            parts = toks[j].strip(".").split("-")
            ok = True
            for p in parts:
                if p in ONES: cur = (cur or 0) + ONES[p]
                elif p in TENS: cur = (cur or 0) + TENS[p]
                elif p == "hundred" and cur is not None: cur *= 100
                elif p == "thousand" and cur is not None: val += cur * 1000; cur = 0
                elif p == "and" and cur is not None and j + 1 < len(toks) and (toks[j + 1].split("-")[0] in ONES or toks[j + 1].split("-")[0] in TENS): pass
                else: ok = False; break
            if not ok: break
            j += 1; used += 1
        if used and cur is not None:
            v = val + cur
            if j + 1 < len(toks) and toks[j] == "point" and toks[j + 1] in ONES:
                v += ONES[toks[j + 1]] / 10; j += 2
            out.append((float(v), i, " ".join(toks[i:j])))
            i = j
        else:
            i += 1
    return out


def content(text: str) -> list:
    return [clean(w) for w in text.split() if clean(w) and clean(w) not in STOP and len(clean(w)) > 2]


def names_in(text: str) -> list:
    """Capitalised runs that are not the first word: people, places, institutions."""
    ws = text.replace("—", " ").split()
    out, run = [], []
    for k, w in enumerate(ws):
        c = re.sub(r"[^\w'-]", "", w)
        if c[:1].isupper() and k > 0 and c.lower() not in STOP | {"i"}:
            run.append(c)
        elif c.lower() in ("of", "de", "von") and run:
            run.append(c)
        else:
            if run:
                while run and run[-1].lower() in ("of", "de", "von"): run.pop()
                if run: out.append(" ".join(run))
            run = []
        if re.search(r"[,.;:]$", w) and run:
            out.append(" ".join(run)); run = []
    if run: out.append(" ".join(run))
    return [n for n in out if n.lower() not in MONTHS]


def takeaway(text: str, n: int = 3) -> str:
    """2-5 words that are not the sentence: the strongest content words, title case."""
    ws = sorted(set(content(text)), key=lambda w: (-len(w), w))[:n]
    order = [w for w in content(text) if w in ws]
    seen, out = set(), []
    for w in order:
        if w not in seen: seen.add(w); out.append(w)
    return " · ".join(x.capitalize() for x in out[:n]) or text.split()[0]


class Media:
    def __init__(self, P: Path):
        self.P = P
        ab = P / "media" / "about.json"
        self.clips = {}
        if ab.exists():
            for k, v in json.loads(ab.read_text()).items():
                if k.endswith(".mp4") and (P / "media" / k).exists():
                    self.clips[str(P / "media" / k)] = set(content(v if isinstance(v, str) else json.dumps(v)))
        self.photos = {}
        cr = P / "media" / "w_credits.json"
        if cr.exists():
            for k, v in json.loads(cr.read_text()).items():
                f = next((x for x in (P / "media").glob(f"w_{k}.*") if x.suffix in (".jpg", ".png")), None)
                if f:
                    desc = " ".join([k.replace("_", " "), v.get("file", ""), v.get("caption", "")])
                    self.photos[str(f)] = (set(content(desc.replace("_", " ").replace(".", " "))), v)
        self.used = {}

    def best(self, text: str, at: float, kind: str):
        want = set(content(text))
        pool = self.clips if kind == "clip" else {k: v[0] for k, v in self.photos.items()}
        best, score = None, 0
        for f, desc in pool.items():
            if at - self.used.get(f, -999) < 60: continue
            sc = sum(2 if len(w) > 5 else 1 for w in want & desc)
            if sc > score: best, score = f, sc
        return (best, score) if score >= 2 else (None, 0)


def plan_scenes(project: str) -> list:
    P = Path(project)
    S = json.loads((P / "voice" / "sentences.json").read_text())
    W = json.loads((P / "voice" / "words.json").read_text())
    cfg = json.loads((P / "build" / "auto.json").read_text()) if (P / "build" / "auto.json").exists() else {}
    media = Media(P)
    sents, VEND = S["sentences"], S["duration"]
    # 1) pieces: one per sentence, long ones split at the biggest word gap near the middle; tiny ones merge back
    pieces = []
    for i, se in enumerate(sents):
        a = 0.0 if i == 0 else se["start"]; b = sents[i + 1]["start"] if i + 1 < len(sents) else VEND + 1.0
        ws = [w for w in W if a - 0.05 <= w["s"] < b]
        if pieces and b - a < 1.6:
            pieces[-1]["e"] = b; pieces[-1]["text"] += " " + se["text"]; continue
        k = max(1, round((b - a) / 5.0))
        cuts = [a]
        for j in range(1, k):
            tgt = a + (b - a) * j / k
            g = min((w for w in ws[1:] if a + 1.8 < w["s"] < b - 1.8), key=lambda w: abs(w["s"] - tgt), default=None)
            if g and g["s"] > cuts[-1] + 1.8: cuts.append(g["s"])
        cuts.append(b)
        for x, y in zip(cuts, cuts[1:]):
            tx = " ".join(w["w"] for w in ws if x - 0.05 <= w["s"] < y) or se["text"]
            pieces.append({"s": x, "e": y, "text": tx, "sent": se["text"]})
    # 2) one visual per piece by rule
    subj = set(content(cfg.get("subject", "")))
    subj_photos = [f for f, (d, _) in media.photos.items() if subj and len(subj & d) >= 1 and any(w in d for w in subj)]
    fix = cfg.get("names", {})
    out = []
    from collections import Counter as _C
    use = _C()
    for pc in pieces:
        t, sent = pc["text"], pc["sent"]
        nums = words_to_numbers(t)
        names = [fix.get(n, n) for n in names_in(t)]
        low = t.lower()
        cw = content(t)
        kick = cfg.get("kick_default", "")
        first_w = (cw or [""])[0]
        v = None
        years = [n for n in nums if 1800 <= n[0] <= 2100 and n[0] == int(n[0])]
        if years and names:
            y = int(years[0][0])
            v = dict(fn="card", params=dict(icon="doc", name=names[0], role=names[1] if len(names) > 1 else "", place="", year=str(y),
                                            word=clean(names[0].split()[-1]), side="left", big=str(y), bigWord=str(y)),
                     shows=[str(y)] + names)
        elif nums and re.search(r"\btimes\b", low):
            n = nums[0][0]
            v = dict(fn="bars", params=dict(max=n, unit="×", kick=kick or "Compared",
                                            items=[dict(label="Normal", value=1, text="1×", word=first_w),
                                                   dict(label=takeaway(t, 2), value=n, text=f"{n:g}×", word=clean(nums[0][2].split()[0]), hot=True)]),
                     shows=[f"{n:g} times"])
        elif nums and re.search(r"percent|%", low):
            n = nums[0][0]
            v = dict(fn="gauge", params=dict(to=min(100, n), max=100, unit="%", label=takeaway(t, 2), word=clean(nums[0][2].split()[0]),
                                             note=f"{n:g}%", noteSub="", noteWord=first_w), shows=[f"{n:g} percent"])
        elif nums:
            n, idx, raw = nums[0]
            after = re.findall(r"[\w-]+", low)
            unit = next((UNITS[x] for x in after[idx + 1: idx + 4] if x in UNITS), "")
            w0 = clean(raw.split()[0])
            if unit == "h" and n <= 24 and use["clock"] < 8:
                v = dict(fn="clock", params=dict(hours=n, word=w0, label=takeaway(t, 2), kick=kick), shows=[f"{n:g} hours"])
            elif unit == " months" and n <= 12 and use["waitcal"] < 8:
                v = dict(fn="waitcal", params=dict(months=[dict(n=int(n), word=w0)], kick=takeaway(t, 2)), shows=[f"{n:g} months"])
            elif not unit and n == int(n) and 2 <= n <= 60 and use["dots"] < 8:
                v = dict(fn="dots", params=dict(total=int(n), word=w0, unit=takeaway(t, 2).upper(), groups=[], kick=kick), shows=[f"{n:g}"])
            else:
                v = dict(fn="counter", params=dict(to=n, unit=unit, label=takeaway(t, 2), word=w0, sub="", subWord=first_w), shows=[f"{n:g}{unit}"])
        elif "?" in t:
            v = dict(fn="question", params=dict(text=t.strip() if len(t.split()) <= 7 else takeaway(t, 3) + "?", hl=first_w, word=first_w,
                                                hlWord=first_w), shows=[takeaway(t, 3)])
        elif re.search(r"\w+, [\w ]+,? and \w+", t):
            items = re.split(r",\s*(?:and\s+)?|\s+and\s+", re.search(r"([\w -]+, [\w ,-]+,? and [\w -]+)", t).group(1))[-3:]
            items = [" ".join(i.split()[-2:]) for i in items]
            v = dict(fn="icons", params=dict(kick=kick or takeaway(sent, 2), items=[dict(icon="check", text=x.capitalize(), word=clean(x.split()[-1]),
                                                                                       hot=k == 2) for k, x in enumerate(items)]), shows=items)
        if v is None:
            clip, cs = media.best(t, pc["s"], "clip")
            photo, ps = media.best(t, pc["s"], "photo")
            if clip and cs >= ps:
                media.used[clip] = pc["s"]
                v = dict(kind="footage", media=clip, overlay=dict(text=takeaway(t, 2), sub="", word=first_w, side="left"), shows=[takeaway(t, 2)])
            elif photo:
                media.used[photo] = pc["s"]
                cap = media.photos[photo][1]
                cut = ""
                try:
                    from agent_kit import kit
                    cut = kit.cutout(str(P), photo) if len(content(t)) > 3 else ""
                    face = kit.cutout_facing(cut) if cut else 1
                except Exception:
                    cut = ""
                if cut:
                    v = dict(fn="cutmove", params=dict(cut=cut, bg=photo, face=face, h=560, mode="slither", label=takeaway(t, 2), word=first_w, kick=kick),
                             shows=[takeaway(t, 2)])
                else:
                    v = dict(fn="still", params=dict(photo=photo, caption=takeaway(t, 3), source=f"{cap.get('license', '')} · Wikimedia Commons", word=first_w),
                             shows=[takeaway(t, 3)])
            elif len(t.split()) <= 4 and media.photos:
                ph = next(iter(media.photos))
                v = dict(fn="stamp", params=dict(text=" ".join(t.split()[:2]).strip(".,"), image=ph, word=first_w, sub=""), shows=[t.strip()])
            elif not any(k in low for k in cfg.get("subject_actions", {})) and subj_photos and (use.update(["subjpic"]) or use["subjpic"] % 2 == 1):
                ph = subj_photos[use["subjpic"] // 2 % len(subj_photos)]
                cut = ""
                try:
                    from agent_kit import kit
                    cut = kit.cutout(str(P), ph)
                except Exception:
                    pass
                if cut and use["cutmove"] < 10:
                    v = dict(fn="cutmove", params=dict(cut=cut, bg=ph, face=kit.cutout_facing(cut), h=560, mode="slither", label=takeaway(t, 2), word=first_w),
                             shows=[takeaway(t, 2)])
                else:
                    v = dict(fn="still", params=dict(photo=ph, caption=takeaway(t, 3), source="Wikimedia Commons", word=first_w), shows=[takeaway(t, 3)])
            elif cfg.get("subject_tpl"):
                pr = dict(cfg.get("subject_params", {}), kick=takeaway(t, 2))
                for key, act in cfg.get("subject_actions", {}).items():      # e.g. "heart": {"zoom": {"organ": "heart"}}
                    if key in low:
                        act = json.loads(json.dumps(act).replace('"@w"', json.dumps(key)))
                        for k2, v2 in act.items():
                            pr[k2] = dict(pr.get(k2, {}), **v2) if isinstance(v2, dict) and isinstance(pr.get(k2), dict) else v2
                v = dict(fn=cfg["subject_tpl"], params=pr, shows=[takeaway(t, 2)])
            else:
                v = dict(fn="question", params=dict(text=takeaway(t, 3), hl=first_w, word=first_w, hlWord=first_w), shows=[takeaway(t, 3)])
        v.setdefault("kind", "graphic")
        if v["kind"] == "graphic":
            use[v["fn"]] += 1
            if use[v["fn"]] > 14 and v["fn"] not in ("still",) and subj_photos:   # overused: a subject photo instead
                use["still"] += 1
                v = dict(kind="graphic", fn="still", shows=[takeaway(t, 3)], params=dict(photo=subj_photos[use["still"] % len(subj_photos)],
                         caption=takeaway(t, 3), source="Wikimedia Commons", word=first_w))
            elif use[v["fn"]] > 14 and v["fn"] not in ("still",):                  # overused: fall back to a takeaway card
                v = dict(kind="graphic", fn="stamp" if media.photos else "question", shows=[takeaway(t, 3)],
                         params=dict(text=takeaway(t, 1), image=next(iter(media.photos), ""), word=first_w, sub=takeaway(t, 3)) if media.photos
                         else dict(text=takeaway(t, 3), hl=first_w, word=first_w, hlWord=first_w))
        # every number said is on screen (the first drives the picture, the rest ride in a sub line)
        allnums = [f"{n[0]:g}" for n in nums]
        if v["kind"] == "graphic" and len(allnums) > 1:
            v["params"]["sub"] = " · ".join(allnums[1:])
        v["shows"] = (v.get("shows") or []) + [n[2] for n in nums] + allnums
        v["shows"] = list(dict.fromkeys((v.get("shows") or []) + names))
        out.append(dict(pc, **v))
    # 3) variety: no template twice in a row (2-alias), none over 14, footage <= 10 s
    from collections import Counter
    cnt, prev = Counter(), None
    for sc in out:
        if sc["kind"] == "graphic":
            if sc["fn"] == prev: sc["fn"] += "2"
            cnt[sc["fn"]] += 1
            prev = sc["fn"]
        else:
            prev = None
            if sc["e"] - sc["s"] > 10: sc["e"] = sc["s"] + 10      # the next scene starts earlier
    for i in range(1, len(out)):
        out[i]["s"] = out[i - 1]["e"]
    (P / "build").mkdir(exist_ok=True)
    (P / "build" / "auto_spec.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    return out


def build_project(project: str, look: str = "doc_teal", genre: str = "wildlife", story: dict | None = None) -> str:
    """auto_spec.json -> scenes/sNNN_<fn>.html + plan.json (same layout as the hand-made films)."""
    P = Path(project)
    spec = json.loads((P / "build" / "auto_spec.json").read_text())
    SD = P / "scenes"
    for f in SD.glob("s[0-9][0-9][0-9]_*.html"): f.unlink()
    W = json.loads((P / "voice" / "words.json").read_text())
    plan = {"look": look, "genre": genre, "story": story or {"question": "", "beats": [], "threads": []}, "scenes": []}
    for i, sc in enumerate(spec, 1):
        d = round(sc["e"] - sc["s"], 3)
        if sc["kind"] == "graphic":
            name = f"s{i:03d}_{sc['fn']}"
            pr = dict(sc["params"], dur=d)
            (SD / f"{name}.html").write_text(f"window.SCENE_DUR = {d};\nimport {{ {sc['fn']} }} from '/@scene/common.js';\n"
                                             f"await {sc['fn']}({json.dumps(pr, ensure_ascii=False)});\n")
            spoken = [clean(w["w"]) for w in W if sc["s"] - 0.05 <= w["s"] < sc["e"]]
            pw = [v for k, v in _walk(pr) if k in ("word", "hlWord", "subWord", "noteWord", "bigWord", "roleWord") and isinstance(v, str)]
            hw = [w for w in pw if any(x.startswith(clean(w)) for x in spoken if clean(w))]
            hw += [w for w in sorted(set(x for x in spoken if x not in STOP and len(x) > 4), key=len, reverse=True) if w not in hw]
            hooks = [f"{['wipe', 'punch', 'highlight', 'slam'][k % 4]}:{w}" for k, w in enumerate(list(dict.fromkeys(hw))[:3])]
            plan["scenes"].append(dict(name=name, start=round(sc["s"], 3), end=round(sc["e"], 3), kind="graphic", tpl=sc["fn"], shows=sc["shows"], hooks=hooks))
        else:
            name = f"s{i:03d}_foot"
            ov = dict({k: v for k, v in sc["overlay"].items() if v}, dur=d)
            (SD / f"{name}_over.html").write_text(f"import {{ tag }} from '/@scene/common.js';\ntag({json.dumps(ov, ensure_ascii=False)});\n")
            plan["scenes"].append(dict(name=name, start=round(sc["s"], 3), end=round(sc["e"], 3), kind="footage", tpl="foot", media=sc["media"],
                                       start_in=1.0, overlay=True, shows=sc["shows"]))
    (P / "plan.json").write_text(json.dumps(plan, indent=1, ensure_ascii=False))
    return f"{len(plan['scenes'])} scenes"


def _walk(o):
    if isinstance(o, dict):
        for k, v in o.items():
            yield k, v
            yield from _walk(v)
    elif isinstance(o, list):
        for x in o: yield from _walk(x)
