"""fed_case: every scene of the film from one list (<project>/cards.json) instead of one hand-written page per scene.

Each row says WHICH WORDS it starts on ("say") and what the card shows. The start and end times, the word cues, the moving
backs, the long cards cut into parts, plan.json and scenes/<name>.html are made here, so a 17-minute film (230 scenes) is
one file to write and a changed line is one row to change. The format is in looks/fed_case/README.md ("cards.json")."""
from __future__ import annotations

import json
import re
import statistics
from pathlib import Path

LONG = 7.8                       # a drawn card longer than this is rendered as joined parts of one picture
CARDS = ("picture", "evidence", "number", "statement", "list", "checklist", "versus", "quote", "verdict", "date", "chapter",
         "title", "file", "doc", "timeline", "map", "footage", "news", "bite", "bite_photo", "own")
_STOP = set("the and that this with from they were have what when then their there been would which your into them just over about "
            "after before because very could only than more".split())
_R, _E = "window.renderAt = async (t) => {\n", "\n};"
_CAM = ("\n  const cq = 1 - Math.exp(-t / 7);\n  cam.style.transform = `scale(${(1 + 0.055 * cq + 0.0012 * t).toFixed(5)}) "
        "translate(${(-9 * cq).toFixed(2)}px, ${(-5 * cq).toFixed(2)}px)`;")          # keeps moving, never slides out of the frame


def _q(x) -> str:
    return json.dumps(x, ensure_ascii=False).replace("</", "<\\/")


def _n(s) -> str:
    return re.sub(r"[^\w$]", "", str(s).lower())


def _nn(s) -> str:
    return re.sub(r"[^\w]", "", str(s).lower())


class _Film:
    def __init__(self, P: Path, data: dict):
        self.P, self.data = P, data
        self.words = json.loads((P / "voice" / "words.json").read_text(encoding="utf-8"))
        self.voice = json.loads((P / "voice" / "sentences.json").read_text(encoding="utf-8"))
        self.bites = self.voice.get("bites") or []
        self.lengths: dict = {}
        self.reset()

    def reset(self):
        self.pos, self.bn, self.scenes, self.pages, self.own, self.problems = 0, 0, [], {}, {}, []

    # ---- times, files, small pieces
    def at(self, name: str, phrase: str) -> float:
        want = [x for x in (_n(w) for w in str(phrase).split()) if x]
        spoken = [(i, w) for i, w in enumerate(self.words) if i >= self.pos and not w.get("bite") and _n(w["w"])]
        for k in range(len(spoken) - len(want) + 1):
            if want and all(_n(spoken[k + j][1]["w"]) == x for j, x in enumerate(want)):
                self.pos = spoken[k][0] + 1
                return float(spoken[k][1]["s"])
        near = " ".join(w["w"] for _, w in spoken[:14])
        self.problems.append(f"{name}: the voice does not say {phrase!r} after the row before it (it goes on: {near} …)")
        return float(spoken[0][1]["s"]) if spoken else float(self.voice["duration"])

    def media(self, m: str) -> str:
        """'cash' = media/paint/cash.png; 'gal/swat.jpg' = media/gal/swat.jpg; 'src/a.mp4' and absolute paths as they are."""
        m = str(m)
        f = Path(m) if Path(m).is_absolute() else self.P / m if m.startswith(("src/", "media/")) else \
            self.P / "media" / (m if "." in m or "/" in m else f"paint/{m}.png")
        if not f.exists():
            self.problems.append(f"no such picture or clip: {f}")
        return f.as_posix()

    def img(self, m: str) -> str:
        return f"K.file({_q(self.media(m))})"

    def add(self, r: dict, tpl: str, js: str, shows=(), start: float | None = None, **kw):
        name = r["name"]
        a = round(max(0.0, self.at(name, r["say"]) - 0.12), 3) if start is None else start
        hooks = [":".join(map(str, h)) if isinstance(h, (list, tuple)) else str(h) for h in r.get("hooks", [])]
        self.scenes.append({"name": name, "start": a, "kind": "graphic", "tpl": tpl, "shows": [str(x) for x in r.get("shows") or shows if x],
                            "hooks": hooks, **kw})
        if js:
            self.pages[name] = js.strip() + "\n"

    def when(self, r: dict, fb: float) -> str:
        return f"K.when({_q(r['on'])}, {fb})" if r.get("on") else str(fb)

    def backs(self, r: dict, light: float) -> str:
        b = r.get("back") or []
        b = [b] if isinstance(b, str) else b
        rows = [x if isinstance(x, (list, tuple)) else [0, x] for x in b]
        if not rows:
            self.problems.append(f"{r['name']}: no \"back\" picture; a card never sits on plain black")
            return "F.grid(t)"
        light = round(min(0.8, float(r.get("light", light)) * 1.75), 2)
        cuts = ", ".join(f"[{0 if not w else f'K.when({_q(w)}, {i * 1.6}) - 0.1'}, {self.img(m)}]" for i, (w, m) in enumerate(rows))
        return f"F.backs(t, [{cuts}], {{ light: {light} }})"

    def card(self, r: dict, tpl: str, body: str, shows, pre: str = "", light: float = 0.36):
        self.add(r, tpl, pre + "\n" + _R + "  h.innerHTML = " + self.backs(r, light) + " + " + body + " + F.leak(t, { op: 0.4 });" + _CAM + _E, shows)

    def source(self, r: dict) -> dict:
        s = (self.data.get("sources") or {}).get(r.get("from"))
        if not s:
            self.problems.append(f"{r['name']}: \"from\": {r.get('from')!r} is not in \"sources\"")
            return {"media": "", "outlet": "", "date": ""}
        self.media(s["media"])
        return s

    def bite(self, r: dict) -> dict | None:
        if self.bn >= len(self.bites):
            self.problems.append(f"{r['name']}: there are only {len(self.bites)} sound bites in the voice")
            return None
        b = self.bites[self.bn]
        self.bn += 1
        return b

    # ---- the cards
    def c_picture(self, r):
        cuts = [[None, r["picture"], r.get("tag", "ILLUSTRATION")]] + [[*x, "ILLUSTRATION"][:3] for x in r.get("then", [])]
        cam = r.get("cam") or [[50, 50, 1.06], [50, 50, 1.22]]
        d = round(self.lengths.get(r["name"], 5) / len(cuts) + 0.5, 1)
        rows = []
        for i, (word, m, tag) in enumerate(cuts):
            a, z = cam if i % 2 == 0 else ([cam[1][0], cam[1][1], 1.3], [50, 50, 1.1])
            rows.append(f"[{0 if not word else f'K.when({_q(word)}, {i * 3}) - 0.1'}, {self.img(m)}, {{ tag: {_q(tag)}, from: {{ x: {a[0]}, y: {a[1]}, z: {a[2]} }}, "
                        f"to: {{ x: {z[0]}, y: {z[1]}, z: {z[2]} }}, d: {d}, dark: {r.get('dark', 0.22)} }}]")
        chip = f" + F.chip(110, 800, {_q(r['chip'])}, {{ k: K.prog(t, c0 - 0.1, 0.3), size: 44, red: {str(bool(r.get('red'))).lower()} }})" if r.get("chip") else ""
        self.add(r, f"picture:{r['picture']}", f"const c0 = {self.when(r, 0.5)}, PX = [{', '.join(rows)}];\n" + _R +
                 "  const p = PX.filter((x) => t >= x[0]).pop() || PX[0];\n"
                 f"  h.innerHTML = F.picture(t - p[0], p[1], p[2]){chip} + F.leak(t - p[0], {{ op: 0.35 }});" + _E, [r.get("chip") or r["say"]])

    def c_evidence(self, r):
        then = r.get("then") or []
        second = self.img(then[0][1]) if then else self.img(r["picture"])
        e1 = f"K.when({_q(then[0][0])}, 3) - 0.1" if then else "999"
        rot = float(r.get("rot", -1.2))
        chip = f" + F.chip(960, 850, {_q(r['chip'])}, {{ k: K.prog(t, c0 - 0.1, 0.3), anchor: 'center', size: 40 }})" if r.get("chip") else ""
        if not r.get("source"):
            self.problems.append(f"{r['name']}: an evidence photo needs its \"source\" line")
        self.add(r, f"photo:{r['picture']}", f"const c0 = {self.when(r, 0.5)}, e1 = {e1};\n" + _R + "  const q = t >= e1 ? 1 : 0, u = t - q * e1;\n"
                 f"  h.innerHTML = F.evidence(u, q ? {second} : {self.img(r['picture'])}, {{ source: {_q(r.get('source', ''))}, k: K.prog(u, 0, 0.4), "
                 f"ratio: {r.get('ratio', 0.7)}, rot: q ? {-rot} : {rot}, w: 1130 }}){chip};" + _E, [r.get("chip") or r["say"]])

    def c_number(self, r):
        pre, post, v = r.get("pre", ""), r.get("post", ""), r["value"]
        body = (f"F.bigNum(t < m - 0.15 ? {_q(pre + '?')} : {_q(pre)} + K.countUp(t, m - 0.15, 0.7, {r.get('count_from', 0)}, {v}).toLocaleString('en-US') + {_q(post)}, "
                f"{{ label: {_q(r.get('label', ''))}, sub: {_q(r.get('sub', ''))}, k: K.prog(t, 0, 0.25), size: {r.get('size', 250)}" + (", c: '#e0322b'" if r.get("red") else "") + " })")
        self.card(r, "bigNum", body, [f"{pre}{v:,}{post}", r.get("label")], f"const m = {self.when(r, 0.6 if r.get('on') else 0.2)};", 0.3)

    def c_statement(self, r):
        self.card(r, "statement", f"F.statement({_q(r['lines'])}, {{ k: K.prog(t, 0, 0.3), hl: {_q(r.get('hl', []))}, hlc: {_q(r.get('hlc', 'y'))}, size: {r.get('size', 130)}, "
                  f"chip: {_q(r.get('chip', ''))}, kc: K.prog(t, c0, 0.3) }})", r["lines"], f"const c0 = {self.when(r, 1.2 if r.get('on') else 0.7)};")

    def _list(self, r, fn):
        words = r.get("words") or []
        if len(words) != len(r["items"]):
            self.problems.append(f"{r['name']}: {len(r['items'])} items but {len(words)} \"words\"; give the spoken word each item appears on")
        extra = "" if fn == "checklist" else ", redLast: false"
        self.card(r, fn, f"F.{fn}({_q(r['items'])}, {{ kicker: {_q(r.get('kicker', ''))}, shown: w.reduce((n, a) => n + K.prog(t, a - 0.1, 0.35), 0), size: {r.get('size', 66)}, x: {r.get('x', 230)}{extra} }})",
                  r["items"], f"const w = {_q(words)}.map((x, i) => K.when(x, i * 1.2));", 0.3)

    def c_list(self, r):
        self._list(r, "list")

    def c_checklist(self, r):
        self._list(r, "checklist")

    def c_timeline(self, r):
        words = r.get("words") or []
        self.card(r, "timeline", f"F.timeline({_q(r['events'])}, {{ kicker: {_q(r.get('kicker', ''))}, shown: w.reduce((n, a) => n + K.prog(t, a - 0.1, 0.35), 0) }})",
                  [" ".join(str(v) for v in (e.values() if isinstance(e, dict) else e if isinstance(e, list) else [e]) if v) for e in r["events"]],
                  f"const w = {_q(words)}.map((x, i) => K.when(x, i * 1.2));", 0.3)

    def c_versus(self, r):
        self.card(r, "versus", f"F.versus({_q(r['a'])}, {_q(r['b'])}, {{ kicker: {_q(r.get('kicker', ''))}, k: K.prog(t, 0, 0.3), kb: K.prog(t, m - 0.1, 0.3) }})",
                  [r["a"].get("value"), r["b"].get("value")], f"const m = {self.when(r, 1.5)};", 0.3)

    def c_quote(self, r):
        if not r.get("source"):
            self.problems.append(f"{r['name']}: a quote needs its \"source\"; words that are not exact are a statement card marked IN SHORT")
        self.card(r, "quote", f"F.quote({_q(r['text'])}, {{ source: {_q(r.get('source', ''))}, k: K.prog(t, 0, 0.35), hl: {_q(r.get('hl', []))}, size: {r.get('size', 92)} }})",
                  [r["text"]], "", 0.34)

    def c_verdict(self, r):
        self.card(r, "verdict", f"F.verdict({_q(r['text'])}, {{ k: K.prog(t, 0, 0.35) }})", [r["text"]], "", 0.4)

    def c_file(self, r):
        keys = {k: r[k] for k in ("aka", "role", "facts", "badge", "label") if k in r}
        photo = f", photo: {self.img(r['photo'])}" if r.get("photo") else ""
        self.card(r, "file", f"F.file({{ name: {_q(r['person'])}, ...{_q(keys)}{photo}, k: K.prog(t, 0, 0.35), kb: K.prog(t, m - 0.1, 0.3) }})",
                  [r["person"], r.get("role"), *r.get("facts", [])], f"const m = {self.when(r, 1.2)};", 0.3)

    def c_doc(self, r):
        keys = {k: r[k] for k in ("court", "caseNo", "heading", "paras", "hl", "stamp", "side") if k in r}
        self.card(r, "doc", f"F.doc({{ ...{_q(keys)}, k: K.prog(t, 0, 0.35), khl: K.prog(t, m - 0.1, 1.2), kst: K.prog(t, m + 1, 0.3) }})",
                  [r.get("heading"), r.get("hl")], f"const m = {self.when(r, 1)};", 0.3)

    def c_date(self, r):
        self.add(r, "date", _R + f"  h.innerHTML = F.date({_q(r['text'])}, {{ chip: {_q(r.get('chip', ''))}, k: K.prog(t, 0, 0.25), kc: K.prog(t, 0.7, 0.3), t }}) + F.leak(t);" + _CAM + _E, [r["text"], r.get("chip")])

    def c_chapter(self, r):
        r.setdefault("number", 1 + sum(s.get("tpl") == "chapter" for s in self.scenes))
        self.add(r, "chapter", _R + f"  h.innerHTML = F.grid(t) + F.chapter({r['number']}, {_q(r['text'])}, {{ k: K.prog(t, 0, 0.3), t }}) + F.leak(t);" + _CAM + _E, [r["text"]],
                 chapter=str(r.get("youtube") or r["text"]))

    def c_title(self, r):
        self.add(r, "title", _R + f"  h.innerHTML = F.titleWall({_q(r['text'])}, {{ sub: {_q(r.get('sub', ''))}, k: K.prog(t, 0.05, 0.4), t, d: 3 }});" + _CAM + _E, [r["text"], r.get("sub")])

    def c_map(self, r):
        m = r["map"]
        for ext in ("jpg", "json"):
            if not (self.P / "scenes" / f"{m}_sat.{ext}").exists():
                self.problems.append(f"{r['name']}: no scenes/{m}_sat.{ext}; call `satellite` with name={m} first")
        a, z = r["start_view"], r.get("end_view") or [r["start_view"][0], r["start_view"][1], r["start_view"][2] * 1.3]
        pins = "".join(f" + F.mapPin(...M.pt(...L({p['lon']}, {p['lat']})), {_q(p['label'])}, {{ sub: {_q(p.get('sub', ''))}, "
                       f"k: K.prog(t, {self.when(p, 0.5 + i)} - 0.1, 0.35), t, side: {_q(p.get('side', 'right'))} }})" for i, p in enumerate(r.get("pins", [])))
        chip = f" + F.chip(110, 830, {_q(r['chip'])}, {{ k: K.prog(t, 0.3, 0.3), size: 36 }})" if r.get("chip") else ""
        self.add(r, "map", f"window.PR = await (await fetch('/@scene/{m}_sat.json')).json();\n" + _R +
                 f"  const L = (a, b) => K.lonlat(window.PR, a, b), P0 = L({a[0]}, {a[1]}), P1 = L({z[0]}, {z[1]}), M = F.mapCam('/@scene/{m}_sat.jpg', t, {self.lengths.get(r['name'], 5)}, "
                 f"{{ from: {{ x: P0[0], y: P0[1], z: {a[2]} }}, to: {{ x: P1[0], y: P1[1], z: {z[2]} }}, dark: {r.get('dark', 0.3)} }});\n  h.innerHTML = M.html{pins}{chip};" + _E,
                 [p["label"] for p in r.get("pins", [])] or [r.get("chip")])

    def _clip(self, r, page, **kw):
        s = self.source(r)
        self.add(r, "", "// overlay\n" + page(s), [r.get("chip"), r.get("chip2")] if r.get("chip") else [s["outlet"]],
                 media=s["media"], media_start=float(r["media_start"]), overlay=True, **kw)
        self.scenes[-1].update(kind="footage")
        self.scenes[-1].pop("tpl")

    def c_footage(self, r):                 # the report full frame, the narrator speaks
        side = "left" if len(self.scenes) % 2 else "right"
        self._clip(r, lambda s: f"window.renderAt = async (t) => {{ h.innerHTML = F.news({{ source: {_q(s['outlet'])}, dateText: {_q(s['date'])}, live: true, frame: false, top: false, "
                   f"chip: {_q(r.get('chip', ''))}, kc: K.prog(t, 0.25, 0.35), chip2: {_q(r.get('chip2', ''))}, kc2: K.prog(t, 1.0, 0.35) }}) + F.leak(t, {{ op: 0.5, side: '{side}' }}); }};",
                   zoom=float(r.get("zoom", 1.24)))

    def c_news(self, r):                    # the report in the news window, the narrator speaks
        self._clip(r, lambda s: f"window.renderAt = async (t) => {{ h.innerHTML = F.newsFrame({{ source: {_q(s['outlet'])}, dateText: {_q(s['date'])}, k: K.prog(t, 0, 0.25), "
                   f"chip: {_q(r.get('chip', ''))}, kc: K.prog(t, 0.4, 0.3) }}); }};", inset=True, grade="fed_case_bite")

    def c_bite(self, r):                    # a real person speaks, in the news window
        b, s = self.bite(r), self.source(r)
        if not b:
            return
        if Path(str(b["media"])).name != Path(s["media"]).name:
            self.problems.append(f"{r['name']}: this bite is from {Path(str(b['media'])).name}, not {Path(s['media']).name}; bite rows go in the order they are heard")
        a = round(b["at"] - min(0.16, b["media_start"], b["at"]), 3)
        who, here = str(r.get("who", "")), r.get("on_screen", "")
        if who and here == "others" and not who.upper().startswith("VOICE"):
            who = f"VOICE: {who}"
        cut = r.get("cutaways", [])
        srcs = [(self.data.get("sources") or {}).get(c.get("from")) or s for c in cut]
        cu = _q([[c["at"], round(c["at"] + c["dur"], 2), x["outlet"], x["date"]] for c, x in zip(cut, srcs)])
        off = min([5.2] + [c["at"] - 0.45 for c in cut])
        page = (f"// overlay\nconst CU = {cu};\nwindow.renderAt = async (t) => {{ const c = CU.find((x) => t >= x[0] && t < x[1]); h.innerHTML = F.newsFrame({{ "
                f"source: c ? c[2] : {_q(s['outlet'])}, dateText: c ? c[3] : {_q(s['date'])}, who: {_q(who)}, role: {_q(r.get('role', ''))}, k: K.prog(t, 0, 0.3), "
                f"kw: K.prog(t, 0.5, 0.4) * (1 - K.prog(t, {off:.2f}, 0.3)), chip: {_q(r.get('chip', ''))}, kc: K.prog(t, 1.2, 0.35) }}); }};")
        self.add(r, "", page, [who or r.get("chip") or s["outlet"]], start=a, media=s["media"], media_start=round(max(0, b["media_start"] - (b["at"] - a)), 3), overlay=True,
                 bite=True, inset=True, grade="fed_case_bite", who=who, on_screen=here, cutaways=[{"at": c["at"], "dur": c["dur"], "media": x["media"], "start": c["start"]} for c, x in zip(cut, srcs)])
        self.scenes[-1].update(kind="footage")
        self.scenes[-1].pop("tpl")

    def c_bite_photo(self, r):              # a real voice over a real photo of the person who speaks
        b = self.bite(r)
        if not b:
            return
        if not r.get("source"):
            self.problems.append(f"{r['name']}: the photo needs its \"source\" line")
        self.add(r, f"photo:{r['picture']}", _R + f"  h.innerHTML = F.evidence(t, {self.img(r['picture'])}, {{ source: {_q(r.get('source', ''))}, k: K.prog(t, 0, 0.4), ratio: {r.get('ratio', 0.74)}, "
                 f"rot: {r.get('rot', -1.2)}, w: 1130 }}) + F.chip(960, 850, {_q(r['chip'])}, {{ k: K.prog(t, 0.3, 0.3), anchor: 'center', size: 36 }});" + _E, [r["chip"]],
                 start=round(b["at"] - 0.12, 3), bite=True)

    def c_own(self, r):                     # a page the director wrote by hand: scenes/<name>.html
        page = self.P / "scenes" / f"{r['name']}.html"
        if page.exists():
            self.own[r["name"]] = page.read_text(encoding="utf-8")
        else:
            self.problems.append(f"{r['name']}: card \"own\" needs scenes/{r['name']}.html, written by you")
        self.add(r, str(r.get("tpl", "own")), "", [r["say"]])

    # ---- the whole film
    def run(self):
        self.reset()
        for i, raw in enumerate(self.data["cards"], 1):
            r = dict(raw)
            kind = r.get("card")
            if kind not in CARDS or not r.get("name"):
                self.problems.append(f"row {i}: needs \"name\" and \"card\" ({', '.join(CARDS)}); got {kind!r}")
                continue
            if "say" not in r and kind not in ("bite", "bite_photo"):
                self.problems.append(f"{r['name']}: needs \"say\", the spoken words it starts on")
                continue
            try:
                getattr(self, f"c_{kind}")(r)
            except (KeyError, TypeError, ValueError, IndexError) as e:
                self.problems.append(f"{r['name']} ({kind}): {'missing ' if isinstance(e, KeyError) else ''}{e}")
        if self.bn < len(self.bites):
            self.problems.append(f"{len(self.bites) - self.bn} sound bite(s) in the voice have no bite or bite_photo row")
        names = [s["name"] for s in self.scenes]
        self.problems += [f"two rows are called {n}" for n in sorted({n for n in names if names.count(n) > 1})]
        self.scenes.sort(key=lambda s: s["start"])
        for i, s in enumerate(self.scenes):
            s["end"] = self.scenes[i + 1]["start"] if i + 1 < len(self.scenes) else round(float(self.voice["duration"]) + 1.6, 3)
            self.lengths[s["name"]] = round(s["end"] - s["start"], 2)

    def said(self, s: dict) -> list:
        return [w for w in self.words if s["start"] - 0.05 <= w["s"] < s["end"] and not w.get("bite")]

    def hooks(self, s: dict, words: list):
        """Only hooks on words that are really spoken in this scene, two at least."""
        spoken = [_nn(w["w"]) for w in words if _nn(w["w"])]
        ok = lambda h: any(x == w or (len(x) > 3 and w.startswith(x)) for w in spoken for x in [_nn(h.split(":", 1)[-1])])      # noqa: E731
        s["hooks"] = [h for h in s["hooks"] if ok(h)]
        have = {_nn(h.split(":", 1)[-1]) for h in s["hooks"]}
        for x in sorted(dict.fromkeys(spoken), key=len, reverse=True):
            if len(s["hooks"]) >= 2:
                break
            if x not in have and x not in _STOP:
                s["hooks"].append(f"pop:{x}")
                have.add(x)

    def split_long(self):
        """A long card becomes joined parts of the same picture on the same clock, cut on a word: quicker to draw, nothing jumps."""
        out = []
        for s in self.scenes:
            d, words = s["end"] - s["start"], self.said(s)
            js = self.pages.get(s["name"]) or self.own.get(s["name"], "")
            if s["kind"] != "graphic" or s.get("bite"):
                out.append(s)
                continue
            if d <= LONG or len(words) < 4 or "window.renderAt = async (t) => {" not in js:
                self.hooks(s, words)
                out.append(s)
                continue
            k = int(d // 7.6) + 1
            cuts = sorted({0.0, d, *(min((w["s"] - s["start"] - 0.12 for w in words[1:]), key=lambda x: abs(x - d * i / k)) for i in range(1, k))})
            wx = _q([{"w": w["w"], "s": round(w["s"] - s["start"], 3), "e": round(w["e"] - s["start"], 3)} for w in words])
            pre = (f"const WX = {wx};\nconst KW = (x, fb = 0) => {{ const z = (q) => String(q).toLowerCase().replace(/[^\\p{{L}}\\p{{N}}]/gu, ''), y = z(x), "
                   "f = WX.find((w) => z(w.w) === y) || WX.find((w) => y.length > 2 && z(w.w).startsWith(y)); return f ? f.s : fb; };\n")
            self.pages.pop(s["name"], None)
            body = js.replace("K.when(", "KW(").replace("window.WORDS || []", "WX")
            for i, (a, z) in enumerate(zip(cuts, cuts[1:]), 1):
                part = {**s, "part_of": s["name"], "name": f"{s['name']}_p{i}", "start": round(s["start"] + a, 3), "end": round(s["start"] + z, 3)}
                self.hooks(part, self.said(part))
                self.pages[part["name"]] = pre + body.replace("window.renderAt = async (t) => {", f"window.renderAt = async (t0) => {{ const t = t0 + {a:.3f};")
                out.append(part)
        self.scenes = out


def build(project: str) -> str:
    """cards.json -> plan.json + scenes/*.html. Nothing is written while a row is wrong; every wrong row is listed at once."""
    P = Path(project).expanduser().resolve()
    if not (P / "voice" / "words.json").exists():
        raise RuntimeError("no voice yet: call align (and bites) first")
    if not (P / "cards.json").exists():
        raise RuntimeError(f"write {P / 'cards.json'} first (format: the look's README, \"cards.json\")")
    data = json.loads((P / "cards.json").read_text(encoding="utf-8"))
    F = _Film(P, data)
    F.run()
    F.run()                                 # twice: the first pass finds each card's length, the cameras need it
    if F.problems or not F.scenes:
        return f"{len(F.problems)} row(s) to fix in cards.json (nothing was written):\n" + "\n".join(f"- {x}" for x in dict.fromkeys(F.problems))
    F.scenes[0]["start"] = 0.0
    F.split_long()
    (P / "scenes").mkdir(exist_ok=True)
    changed = 0
    for name, js in F.pages.items():        # an unchanged page keeps its file, so its finished clip is kept too
        f = P / "scenes" / f"{name}.html"
        if not f.exists() or f.read_text(encoding="utf-8") != js:
            f.write_text(js, encoding="utf-8")
            changed += 1
    nj = P / "media" / "news.json"
    try:
        news = json.loads(nj.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        news = {}
    for s in (data.get("sources") or {}).values():
        news.setdefault(Path(s["media"]).name, {"channel": s["outlet"], "date": s["date"]})
    nj.parent.mkdir(exist_ok=True)
    nj.write_text(json.dumps(news, ensure_ascii=False, indent=1), encoding="utf-8")
    first = lambda n: next((s["start"] for s in F.scenes if n in (s["name"], s.get("part_of"))), None)      # noqa: E731
    plan = {"look": "fed_case", "brand": data.get("brand", "CASE FILES"), **{k: data[k] for k in ("story", "music") if data.get(k)},
            "hush": [t for t in map(first, data.get("hush", [])) if t is not None], "scenes": F.scenes}
    (P / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    d = [s["end"] - s["start"] for s in F.scenes]
    note = [f"{len(d)} scenes, {F.scenes[-1]['end']:.1f}s, middle length {statistics.median(d):.1f}s, {changed} page(s) new or changed; plan.json written. Next: check_plan, audit_stills."]
    note += [f"- {s['name']} is only {x:.1f}s: join it with its neighbour" for s, x in zip(F.scenes, d) if x < 1.2]
    return "\n".join(note)
