"""You Story, the storyteller: after the rows are correct, the code makes each one tell more, so a cheap AI does not have to think of it.

    ride, chat   "he steals a bus" -> he drives it; "he writes, ..." -> the phone chat goes on; "he hugs you" -> a hug
    set pieces   "the police kick the door open" -> a real door that flies off; "jump out of the window" -> glass; "opens her handbag" -> it opens
                 and what is inside comes out; two people running -> a chase
    pairs        two weights in a row -> the second one becomes bars that compare them; years in a row -> a line of years that slides on
    reactions    after a throw, a hit, a fall, a door kicked in: the face of whoever saw it
    whip         the camera is thrown after the thing that was thrown

Only pictures change here: words, times and the order of the story stay as the AI wrote them. Drawing: looks/you_story/stage.js."""

from __future__ import annotations

import re

STAGE = ("door", "window", "reveal", "chase", "ride")
STAGE_LIKE = {"doorway": "door", "opening": "reveal", "unbox": "reveal", "unboxing": "reveal", "pursuit": "chase", "hunt": "chase", "drive": "ride", "riding": "ride"}
DOOR = re.compile(r"\b(kick|burst|break|broke|smash|bash|slam|shut|clos|lock|open|knock|bang|enter|walk|come|came|step|storm|answer)\w*\b.{0,40}\bdoors?\b|\bdoors?\b.{0,24}\b(open|fl(?:y|ies|ew)|burst|slam|shut|clos|break|broke|smash|crash|knock)\w*\b")
GLASS = re.compile(r"\b(jump|leap|dive|climb|crash|fall|fell|fly|flies|escape|smash|burst)\w*\b.{0,30}\bwindow")
WAY = (("knock", r"knock|bang"), ("kick", r"kick|burst|break|broke|smash|bash|storm|fl(?:y|ies|ew)|crash"), ("close", r"slam|shut|clos|lock"), ("open", r"."))
PAINT = {"blue": "#3f7fd0", "red": "#c8402f", "green": "#4f9a55", "yellow": "#e9b83a", "white": "#ece6d8", "black": "#3a3850", "pink": "#e588a8", "purple": "#8a63b8", "orange": "#e58336", "grey": "#8d90a3", "gray": "#8d90a3"}
BIG = 1.2                                                    # metres: nobody holds it in a hand (engine.js: huge)
ROAD = re.compile(r"\b(steal|stole|stolen|take|took|drive|drove|driving|ride|rode|riding|race|raced|escape|jump(?:s|ed)? (?:on|in)|hop(?:s|ped)? (?:on|in))\w*\b")
WHEELS = re.compile(r"\b(bi(?:cycle|ke)|motor(?:cycle|bike)|scooter|moped|tricycle|skateboard|car|bus|truck|lorry|van|taxi|cab|tractor|jeep|ambulance|limo\w*|tank)\b")   # driven; a train or a plane goes on the head
WRITES = re.compile(r"\b(writes?|wrote|texts?|texted|answers?|answered|replies|replied|messages?|types?|typed)\b")
SHOCKED = {"throw", "hit", "drop", "fall", "catch"}


def _norm(w: str) -> str:
    return re.sub(r"[^\w]", "", str(w).lower())


def set_piece(kind: str, who: str, things: dict, alias: dict) -> tuple[str, str]:
    """Before the row is read: "police: kick door" means the door picture (unless the story has its own door). -> (kind, who without the door)."""
    own = lambda w: w in things or w in alias
    for w in ("door", "window"):
        if own(w) and kind != w:
            continue
        if re.search(rf"\b(kick|open|burst|break|smash|slam|close|shut|knock|enter|jump|climb|leap|hit|push|run|walk|come|crash|fall|fly)\w*\b[^;,]*\b{w}\b", who) and (kind == w or kind in ("", "wide", "medium", "low", "hand", "close")):
            kind = w
        if kind == w:
            who = re.sub(rf"\s*\b(?:(?:through|out|of|in|on|at|from|into|the|a|to)\s+)*{w}\b", "", who)
            who = re.sub(r":\s*(knock|enter|come|slam|close|shut|burst|smash|crash|climb|leap)\w*", lambda m: ": " + {"knock": "point", "enter": "stand", "come": "stand", "burst": "hit", "smash": "hit", "crash": "jump", "climb": "jump", "leap": "jump"}.get(m[1], "stand"), who)
            who = re.sub(r":\s*open\w*", ": stand", who)
    return kind, who


def boxes(rows: list, things: dict, alias: dict) -> None:
    """"Inside the cookie there is a diamond" as a picture of the diamond -> the cookie opens and the diamond comes out (before the check, so both are seen)."""
    for r in rows:
        said = " ".join(_norm(w["w"]) for w in r["said"])
        if r["kind"] != "thing" or not r["thing"] or r.get("inside") or "inside" not in said.split():
            continue
        after = said.split("inside", 1)[1]
        box = next((k for a, k in alias.items() if k != r["thing"] and k in things and re.match(rf"\s*(?:(?:the|a|an|his|her|your|my|its) )?{re.escape(a)}\b", after)), "")
        if box and things[box]["size"] < BIG:
            r.update(inside=r["thing"], thing=box, kind="reveal", move="", when=next((w["s"] - r["a"] for w in r["said"] if _norm(w["w"]) in ("there", "is", "was", "lies", "sits")), None))


def tell(rows: list, places: dict, things: dict, people: dict, alias: dict, bars) -> list:
    """Changes the rows in place. bars(text) reads a line of bars. Gives back what it did, in words (for tests and the log)."""
    done = []
    say = lambda r: " ".join(_norm(w["w"]) for w in r["said"])
    when = lambda r, rx: next((w["s"] - r["a"] for w in r["said"] if re.match(rx, _norm(w["w"]))), None)
    room = ""
    for r in rows:
        r.setdefault("fx", [])
        said, k = say(r), r["kind"]
        plain = k in ("wide", "medium", "low", "hand") and any(q["id"] in people for q in r["who"]) and not (r.get("crowd") or "table" in r["with"])
        busy = {q["thing"] for q in r["who"] if q["thing"]} | {r["thing"]} - {""}
        doors = any("door" in t or "window" in t for t in busy | {a for a in alias if a in said})
        if plain and not busy - {""} and not doors:
            if GLASS.search(said):
                k = r["kind"] = "window"
            elif DOOR.search(said):
                k = r["kind"] = "door"
        opened = next((q for q in r["who"] if q["do"] == "open" and q["thing"] and not re.search(r"door|window|gate|car\b", q["thing"])), None)
        if opened and k in ("hand", "medium", "close", "low", "wide") and things[opened["thing"]]["size"] < BIG:
            k, r["thing"] = "reveal", opened["thing"]
            r["kind"], r["who"], r["when"] = k, [q for q in r["who"] if q["id"] in people][:1], when(r, r"open|unlock|unzip|lift|tear|rip")
        runners = [q for q in r["who"] if q["do"] == "run"]
        if k in ("wide", "medium", "low") and len(runners) > 1 and len(runners) == len(r["who"]):
            k = r["kind"] = "chase"
        if k == "door":
            hot = " ".join([m[0] for m in [DOOR.search(said)] if m] + ["kick" for q in r["who"] if q["do"] in ("hit", "push")])
            r["act"] = next(w for w, rx in WAY if re.search(rf"\b(?:{rx})\w*" if rx != "." else rx, hot or "open"))
            named = next((f"{a} {things.get(alias.get(a, a), {}).get('draw', '')}" for a in [*things, *alias] if a.endswith("door")), "").lower()
            r["paint"] = next((h for w, h in PAINT.items() if re.search(rf"\b{w}\b", named)), "")            # "nice blue door": that door is blue when it is kicked in
            r["when"] = when(r, {"kick": r"kick|burst|break|broke|smash|bash|storm|fl(y|ies|ew)|crash", "open": r"open|enter|walk|come|came|step|answer|door", "close": r"slam|shut|clos|lock", "knock": r"knock|bang"}[r["act"]])
        if k == "window":
            r["from"] = r["place"] if not places[r["place"]]["outside"] else room or r["place"]
            r["view"] = r["place"] if places[r["place"]]["outside"] else ""
            r["when"] = when(r, r"jump|leap|dive|climb|crash|fall|fell|fly|flies|escape|smash|burst")
        if k == "chase":                                                 # all run one way; the angry ones are behind
            way = next((q["face"] for q in r["who"] if q["face"]), 1)
            r["who"] = [{**q, "face": way} for q in sorted(r["who"], key=lambda q: q["feel"] not in ("angry", "evil", "serious"))]
        if k in STAGE:
            done.append(f"{r['i']} {k}{' ' + r['act'] if r.get('act') else ''}")
        if not places[r["place"]]["outside"]:
            room = r["place"]
        for q in r["who"]:
            if q["do"] in ("stand", "hold", "wave", "love") and not q["thing"] and re.search(r"\bhug(s|ged|ging)?\b", said) and len(r["who"]) == 2 and q["id"] == next((x["id"] for x in r["who"] if x["id"] != "you"), ""):
                q["do"], r["kind"] = "hug", "medium" if k in ("close", "wide", "low") else r["kind"]
            if q["do"] in ("pull", "push") and q["thing"] and things[q["thing"]]["size"] >= BIG and re.search(r"\b(steal|stole|stolen|carr|took|take)", said):
                q["do"] = "carry"
        for q in r["who"]:                                              # a stolen train is carried on the head: the whole body must be seen
            if q["thing"] and q["id"] in people and things[q["thing"]]["size"] >= BIG and q["do"] in ("carry", "hold", "show", "take", "hide", "lift", "give") and things[q["thing"]]["made"] != "animal":
                q["do"] = "carry" if q["do"] in ("hide", "take") else q["do"]
                if r["kind"] in ("medium", "close", "hand"):
                    r["kind"] = "wide"
                    done.append(f"{r['i']} big")
        if k == "window" and r["view"] and r["b"] - r["a"] > 2.3:        # out of the window, and then they run outside
            r["then"] = {"kind": "chase" if len(r["who"]) > 1 else "medium", "place": r["view"], "who": [{**q, "do": "run", "thing": "", "face": 1} for q in r["who"] if q["id"] in people]}
    _rides(rows, things, people, done)
    _boxes_again(rows, done)
    _chats(rows, people, alias, done)
    _years(rows, done)
    _pairs(rows, done, bars)
    _faces(rows, people, done)
    return done


def _him(rows, j, people, said) -> str:
    """Who "he" or "she" is: a person named in the row, else "you", else the last other person seen."""
    words = said.split()
    named = next((w for w in words if w in people and w != "you"), "")
    if named or (words and words[0] in ("you", "so", "and", "then") and "you" in words[:2]):
        return named or ("you" if "you" in people else "")
    return next((q["id"] for x in reversed(rows[:j]) for q in x["who"] if q["id"] in people and q["id"] != "you"), "")


def _rides(rows, things, people, done) -> None:
    """"He steals a bus" is never an empty bus or a bus on a string: he drives it."""
    for j, r in enumerate(rows):
        said = " ".join(_norm(w["w"]) for w in r["said"])
        n = r["thing"] if r["kind"] == "thing" else next((q["thing"] for q in r["who"] if q["thing"] and q["id"] in people), "")
        if not n or not WHEELS.search(n) or not ROAD.search(said) or r["kind"] in STAGE or r.get("data") or r["move"] == "break" or r.get("crowd"):
            continue
        who = [q for q in r["who"] if q["id"] in people] or [{"id": x, "do": "stand", "thing": "", "feel": "excited" if x == "you" else "evil", "face": 0} for x in [_him(rows, j, people, said)] if x]
        if who:
            r.update(kind="ride", thing=n, move="", mark="", who=[{**q, "do": "drive" if things[n]["made"] == "engine" else "run", "thing": "", "back": 0} for q in who[:2]], **{"with": []})
            done.append(f"{r['i']} ride")


def _boxes_again(rows, done) -> None:
    """A bag that was full the first time is not empty the second time."""
    seen = {}
    for r in rows:
        if r["kind"] == "reveal":
            if not r.get("inside") and r["thing"] in seen:
                r["inside"] = seen[r["thing"]]
                done.append(f"{r['i']} inside {r['inside']}")
            seen[r["thing"]] = r.get("inside") or seen.get(r["thing"], "")


def _chats(rows, people, alias, done) -> None:
    """"He writes, nice blue door": not a sign on a phone but the chat itself, and it goes on from message to message."""
    items, last, end, other = [], -9, 0.0, None
    for j, r in enumerate(rows):
        raw = [_norm(w["w"]) for w in r["said"]]
        said = " ".join(raw)
        m = WRITES.search(said)
        if not (r["kind"] == "sign" and r["on"] == "phone" and r["text"] and m and len(r["text"]) <= 60):
            continue
        fresh = r["i"] - last > 2 or r["a"] - end > 4
        subject = said[:m.start()].split()
        me = "you" in subject and "you" in people
        named = next((alias.get(w, w) for w in subject if alias.get(w, w) in people and w != "you"), "")
        if fresh:
            items, other = [], None
        if not me and (other is None or named):                         # a stranger has no face yet; "she writes" is whoever was just named
            other = named or ("" if not {"he", "she", "they"} & set(subject) else _him(rows, j, people, " ".join(subject)))
        k = said[:m.end()].count(" ") + 1
        at = r["said"][k]["s"] - r["a"] if k < len(r["said"]) else 0.4
        text = r["text"].strip()
        say = text[:1].upper() + text[1:].lower() if text.isupper() else text
        d = r["b"] - r["a"]
        more = bool(items)
        items = [{**x, "at": -1.0} for x in items][-3:] + [{"id": "you" if me else other or "", "label": say, "at": round(max(0.12, min(at, d - 0.5)), 3)}]
        title = (other or "").title() or "Unknown number"
        r.update(kind="chat", data={"items": items, "title": title, "more": more}, text="", mark="", who=[], thing="", move="", fx=[f for f in r["fx"] if f != "shake"], **{"with": []})
        last, end = r["i"], r["b"]
        done.append(f"{r['i']} chat")


def _years(rows, done) -> None:
    """Scenes that each carry a year get one line of years under them; scenes of long ago look like old film."""
    run = []
    for r in [*rows, None]:
        y = r and re.fullmatch(r"(1[0-9]{3}|20[0-9]{2})", r["text"].strip()) and r["kind"] in ("wide", "medium", "low", "close", "thing", "hand", *STAGE)
        if y and (not run or (r["i"] - run[-1]["i"] <= 3 and r["a"] - run[-1]["a"] < 15 and int(r["text"]) > int(run[-1]["text"]) and len(run) < 5)):
            run.append(r)
            continue
        if r and run and r["i"] - run[-1]["i"] < 3 and not y:
            continue
        if len(run) > 1:
            all_ = [x["text"].strip() for x in run]
            for j, x in enumerate(run):
                x["years"], x["yi"], x["text"] = all_, j, ""
            done.append(f"{run[0]['i']}-{run[-1]['i']} years")
        run = [r] if y else []
    for r in rows:
        y = (r.get("years") or [r["text"].strip()])[r.get("yi") or 0]
        if re.fullmatch(r"1[0-9]{3}", y) and r["kind"] not in ("sign", "count") and not r.get("data") and re.search(rf"\b(in|back|year|since) (the year )?{y}\b", " ".join(_norm(w["w"]) for w in r["said"])) and "old" not in r["fx"]:
            r["fx"] = [*r["fx"], "old"]


def _pairs(rows, done, bars) -> None:
    """"She weighs 45 kilos. Her handbag weighs 90 kilos.": the second number stands beside the first one."""
    cut = lambda r: re.fullmatch(r"\s*([$\u00a3\u20ac]?)\s*(\d[\d,.]*)\s*([a-zA-Z%\u00b0][\w /%]{0,11})?\s*", r["text"])
    subject = lambda r: r["thing"] or next((q["thing"] or q["id"] for q in r["who"]), "")
    n = len(rows)
    for j in range(n - 1):
        a, b = rows[j], rows[j + 1]
        x, y = cut(a), cut(b)
        near = [rows[i].get("data") for i in (j, j + 2) if i < n]
        if not (x and y) or any(near) or a.get("years") or b.get("years") or b.get("data") or a["kind"] in STAGE or b["kind"] in STAGE or not subject(a) or not subject(b) or subject(a) == subject(b):
            continue
        u = (x[1] + (x[3] or "")).strip().lower()
        if not u or u != (y[1] + (y[3] or "")).strip().lower():
            continue
        data = bars(" / ".join(f"{subject(r)} {m[1]}{m[2]}{' ' + m[3].strip().lower() if m[3] else ''}" for r, m in ((a, x), (b, y))))
        if data and len(data["items"]) == 2:
            t = next((w["s"] - b["a"] for w in b["said"] if re.sub(r"[^\d.]", "", w["w"]).rstrip(".") == y[2].replace(",", "")), None)
            data["items"][0]["at"] = 0.05                               # the first one is already known: it only stands up again
            data["items"][1]["at"] = round(max(0.45, min((t if t is not None else 0.7), b["b"] - b["a"] - 0.5)), 3)
            b.update(kind="bars", data=data, fx=[f for f in b["fx"] if f not in ("shake", "impact")], move="", mark="", inside="")
            done.append(f"{b['i']} bars")


def _faces(rows, people, done) -> None:
    """Something big happens -> cut to the face of whoever saw it (in the same row, right after it happens)."""
    last = -9
    for j, r in enumerate(rows):
        d, acts = r["b"] - r["a"], {q["do"] for q in r["who"]}
        big = acts & SHOCKED or r["kind"] == "reveal" or (r["kind"] == "door" and r.get("act") == "kick") or (r["kind"] == "thing" and r["move"] in ("fall", "break"))
        if not big or d < (3.0 if r["kind"] == "door" else 2.15) or r.get("data") or "freeze" in r["fx"] or r["kind"] in ("close", "split", "top", "window") or r["a"] - last < 5:
            continue
        after = rows[j + 1] if j + 1 < len(rows) else None
        if after and after["kind"] == "close":                         # the AI already shows the face
            continue
        doer = {q["id"] for q in r["who"] if q["do"] not in ("stand", "look", "listen", "talk", "shiver", "scream", "stare", "point")}
        seen = [q["id"] for x in (r, *reversed(rows[max(0, j - 3):j]), *([after] if after else [])) if x["place"] == r["place"] for q in x["who"] if q["id"] in people]
        if "you" in people and "you" not in doer and "you" in [_norm(w["w"]) for w in r["said"]]:
            seen.insert(0, "you")                                      # "she smiles at you": then it is you who sees it
        who = next((x for x in seen if x not in doer), "you" if "you" in people and "you" not in doer else "")
        if who:
            r["face"], last = who, r["a"]
            done.append(f"{r['i']} face {who}")
