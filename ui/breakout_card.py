"""Research page: new channels in a niche that took off within their first few videos (agent_kit/breakout_finder.py)."""
from __future__ import annotations

import threading
import webbrowser

import customtkinter as ctk

from . import theme as T
from .widgets import Card, StatusPill, make_button, switch_style

TONES = {"REPEATING": "ok", "RISING": "run", "ONE HIT": "muted"}
MAX_ROWS = 12


class BreakoutCard(Card):
    def __init__(self, master, **kwargs):
        super().__init__(master, **kwargs)
        self.grid_columnconfigure(1, weight=1)
        self._stop, self._busy, self._res = threading.Event(), False, {}
        self._label("CHANNELS THAT JUST TOOK OFF", bold=True).grid(row=0, column=0, columnspan=2, sticky="w", padx=T.PAD, pady=(10, 2))
        self._label("New channels with a hit in this niche, how often they hit, and the stories several of them hit with. "
                    "Reads YouTube's public lists; takes about a minute.").grid(row=1, column=0, columnspan=2, sticky="w", padx=T.PAD, pady=(0, 6))
        self._queries, self._must, self._hit = ctk.StringVar(), ctk.StringVar(), ctk.StringVar(value="100000")
        for i, (name, var, hint) in enumerate((("Searches", self._queries, "internal affairs interview, cop interrogation, deputy fired"),
                                               ("Title must have", self._must, "optional: internal affairs, interrogation, deputy"),
                                               ("A hit is (views)", self._hit, "100000")), 2):
            self._label(name, size=12).grid(row=i, column=0, sticky="w", padx=T.PAD, pady=4)
            e = ctk.CTkEntry(self, textvariable=var, placeholder_text=hint)
            e.grid(row=i, column=1, sticky="ew", padx=T.PAD, pady=4)
            e.bind("<Return>", lambda _e: self._start())
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=5, column=0, columnspan=2, sticky="ew", padx=T.PAD, pady=(8, 4))
        self._btn = make_button(bar, "Find channels", self._start, variant="primary", width=140)
        self._btn.pack(side="left")
        self._pill = StatusPill(bar, text="Idle", tone="muted")
        self._pill.pack(side="left", padx=(T.PAD_SM, 0))
        self._early = ctk.BooleanVar(value=True)
        ctk.CTkSwitch(bar, text="Hit within first 3 videos", variable=self._early, command=self._show_rows, **switch_style()).pack(side="right")
        self._status = self._label("")
        self._status.grid(row=6, column=0, columnspan=2, sticky="ew", padx=T.PAD, pady=(0, 6))
        self._out = ctk.CTkFrame(self, fg_color="transparent")
        self._out.grid(row=7, column=0, columnspan=2, sticky="ew", padx=T.PAD, pady=(0, 10))
        self._out.grid_columnconfigure(0, weight=1)
        self._out.grid_remove()
        self._loaded = False
        self.bind("<Map>", self._show_last, add="+")

    def _label(self, text, size=11, bold=False, master=None, color=None):
        return ctk.CTkLabel(master or self, text=text, font=ctk.CTkFont(size=size, weight="bold" if bold else "normal"), text_color=color or T.MUTED,
                            wraplength=560, justify="left", anchor="w")

    def _show_last(self, _e=None) -> None:
        """The last saved scan, read from disk the first time the page opens. Never searches by itself."""
        if self._loaded or self._busy:
            return
        self._loaded = True
        from agent_kit import breakout_finder as BF
        res = BF.latest()
        if res:
            self._queries.set(", ".join(res.get("queries", [])))
            self._must.set(", ".join(res.get("must", [])) if res.get("must") != res.get("queries") else "")
            self._hit.set(str(res.get("hit", 100_000)))
            self._finish(res)

    def _start(self) -> None:
        if self._busy:
            self._stop.set()
            self._status.configure(text="Stopping after the current step…")
            return
        queries = [q.strip() for q in self._queries.get().split(",") if q.strip()]
        try:
            hit = max(1000, int(self._hit.get().replace(",", "").strip()))
        except ValueError:
            hit = 0
        if not queries or not hit:
            self._status.configure(text="Type at least one search." if not queries else "Views must be a number, for example 100000.")
            return
        must, self._busy = self._must.get(), True
        self._stop.clear()
        self._btn.configure(text="Stop")
        self._pill.set_tone("Searching…", "run")

        def work():
            from agent_kit import breakout_finder as BF
            try:
                res = BF.scan(queries, must, hit=hit, log=lambda m: self.after(0, lambda: self._status.configure(text=m)), cancel=self._stop.is_set)
                self.after(0, lambda: self._finish(res))
            except Exception as exc:   # noqa: BLE001 - shown on the page; the button must come back
                self.after(0, lambda e=exc: self._finish({}, str(e) or type(e).__name__))
        threading.Thread(target=work, daemon=True).start()

    def _finish(self, res: dict, error: str = "") -> None:
        self._busy = False
        self._btn.configure(text="Find channels")
        if error:
            self._pill.set_tone("Failed", "fail")
            self._status.configure(text=f"The search failed: {error}")
            return
        self._res = res
        self._pill.set_tone("Stopped early" if res.get("blocked") else "Done", "warn" if res.get("blocked") else "ok")
        self._status.configure(text=res.get("blocked") or f"{len(res['channels'])} new channels with a hit, from {res['checked']} checked ({res['date']}).")
        self._show_rows()

    def _show_rows(self) -> None:
        for w in self._out.winfo_children():
            w.destroy()
        rows = [r for r in self._res.get("channels", []) if r["early"] or not self._early.get()]
        cases = self._res.get("cases", [])
        if not rows and not cases:
            self._out.grid_remove()
            return
        self._out.grid()
        n = 0
        for r in rows[:MAX_ROWS]:
            gained = " · new since last scan" if r.get("new") else f" · +{r['gained']:,} views since last scan" if r.get("gained") else ""
            n = self._row(n, r["label"], TONES[r["label"]], f"{r['channel']}  ·  {r['hits']} of {r['videos']} videos hit",
                          f"First hit: video {r['first_hit']} · about {r['age_days']} days old · usual video {r['median']:,} views · {r['minutes']} min{gained}\n"
                          f"Best {r['best']['views']:,}: {r['best']['title']}", r["url"])
        if cases:
            self._label("STORIES SEVERAL CHANNELS HIT WITH (matched by title)", bold=True, master=self._out).grid(row=n, column=0, columnspan=3, sticky="w", pady=(14, 2))
            n += 1
        for c in cases[:6]:
            n = self._row(n, f"{c['hits']} of {c['channels']}", "ok" if c["hits"] > 1 else "muted", c["title"],
                          " · ".join(f"{v['channel']} {v['views']:,}" for v in c["videos"][:4]), f"https://www.youtube.com/watch?v={c['videos'][0]['id']}")

    def _row(self, n: int, tag: str, tone: str, head: str, body: str, url: str) -> int:
        self._label(head, 13, True, self._out, T.TEXT).grid(row=n, column=0, sticky="w", pady=(10, 0))
        StatusPill(self._out, text=tag, tone=tone).grid(row=n, column=1, padx=6, pady=(10, 0))
        make_button(self._out, "Open", lambda: webbrowser.open(url), size="sm", width=60).grid(row=n, column=2, pady=(10, 0))
        self._label(body, master=self._out).grid(row=n + 1, column=0, columnspan=3, sticky="w")
        return n + 2
