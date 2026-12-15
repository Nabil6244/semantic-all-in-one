"""The beat CSV's `countdown` rows (composition_styles/hybrid_beats_prompt_hometown.txt). They use the beat CSV's own columns,
so one file still loads in a spreadsheet; the Hybrid importer never sees them (strip_rows blanks them first, the way
hybrid_host.strip_host_rows blanks the host rows).

  beat,row,vo_anchor,mode,type,id,place,frame,label,sub,text,role,kind,value_from,value_to,format,anchor,until,hold,asset,dur,why

  type=setup      place = the state (an area the atlas knows), value_to = how many items the full countdown has, label = optional brand
  type=item       id = the item's number, label = its name, sub = the town (as shown), place = the town for the map pin (a known
                  city or "lat,lon"), asset = its photo (photo:<what to search on Wikimedia Commons> or stock_image:<...>),
                  kind = archival for a 1970s print look, format = an optional year shown after the town
  type=timeline   label = title, text = "1923=Opened on Main Street; 1956=Second store; 1989=Closed", asset = photos "q1; q2; q3"
                  (one per year, in order; leave a slot empty with nothing between the semicolons)
  type=law        label = the section ("IC 35-46-3-12"), sub = the code ("INDIANA CODE"), text = the rule with the key words in
                  [square brackets] (highlighted), kind = the stamp ("ILLEGAL", "BANNED", "NEW LAW")
  type=thenvsnow  label = the title, asset = "then photo | now photo", sub = "1978 | 2024", text = "then caption | now caption"
  type=archive    asset = the old photo, sub = its year, text = a short caption

Every row's beat = the beat it opens (item: the map pin beat; the others: the beat the card covers); vo_anchor (optional,
card rows only) = words of that beat the card starts on; dur = optional seconds on screen."""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

KINDS = ("setup", "item", "timeline", "law", "thenvsnow", "archive", "stat", "headline")
ROW = "countdown"


@dataclass
class CountdownRow:
    kind: str
    beat: str
    n: int                      # the CSV row number (header = 1), for messages
    cells: Dict[str, str] = field(default_factory=dict)

    def get(self, col: str) -> str:
        return (self.cells.get(col) or "").strip()

    @property
    def dur(self) -> Optional[float]:
        try:
            return float(self.get("dur")) if self.get("dur") else None
        except ValueError:
            return None


@dataclass
class Countdown:
    rows: List[CountdownRow] = field(default_factory=list)
    problems: List[str] = field(default_factory=list)
    clip_anchors: Dict[str, List[str]] = field(default_factory=dict)   # beat -> each clip row's vo_anchor ("" = none), in order

    @property
    def state(self) -> str:
        return next((r.get("place") for r in self.rows if r.kind == "setup" and r.get("place")), "")

    @property
    def items(self) -> List[CountdownRow]:
        return [r for r in self.rows if r.kind == "item"]

    @property
    def total(self) -> int:
        for r in self.rows:
            if r.kind == "setup":
                try:
                    return int(float(r.get("value_to")))
                except ValueError:
                    pass
        nums = [number(r) for r in self.items]
        return max([n for n in nums if n] + [len(self.items)])

    def __bool__(self) -> bool:
        return bool(self.rows)      # clip words alone do not make a countdown


def number(r: CountdownRow) -> int:
    m = re.search(r"\d+", r.get("id") or r.get("label"))
    return int(m.group(0)) if m else 0


def split(cell: str, sep: str) -> List[str]:
    return [p.strip() for p in str(cell or "").split(sep)]


def query(asset: str) -> str:
    """'photo:Bardstown courthouse' / 'stock_image:...' / a bare description -> the search words."""
    a = str(asset or "").strip()
    return re.sub(r"^(photo|stock_image|stock_video|commons|image)\s*:\s*", "", a, flags=re.I).strip()


def _table(text: str):
    rows = list(csv.reader(io.StringIO(str(text or "").lstrip("﻿"))))
    if not rows:
        return [], []
    return [c.strip().lower() for c in rows[0]], rows


def read(text: str) -> Countdown:
    """Every countdown row of a beat CSV, in order (an empty Countdown when there are none)."""
    head, rows = _table(text)
    out = Countdown()
    if "row" not in head:
        return out
    for n, cells in enumerate(rows[1:], start=2):
        r = {h: (cells[i] if i < len(cells) else "") for i, h in enumerate(head) if h}
        if (r.get("row") or "").strip().lower() == "clip":   # the Hybrid importer ignores a clip's words; the countdown times clips by them
            out.clip_anchors.setdefault((r.get("beat") or "").strip(), []).append((r.get("vo_anchor") or "").strip())
            continue
        if (r.get("row") or "").strip().lower() != ROW:
            continue
        kind = (r.get("type") or "").strip().lower().replace("-", "").replace("_", "").replace(" ", "")
        if kind not in KINDS:
            out.problems.append(f"row {n}: countdown type must be one of {', '.join(KINDS)} (got {r.get('type')!r})")
            continue
        beat = (r.get("beat") or "").strip()
        if kind != "setup" and not beat:
            out.problems.append(f"row {n}: a countdown {kind} row needs the beat it belongs to")
            continue
        out.rows.append(CountdownRow(kind=kind, beat=beat, n=n, cells=r))
    return out


def strip_rows(text: str) -> str:
    """The beat CSV with its countdown rows blanked (blank, not removed, so the importer's "row N" still points at the right line)."""
    head, rows = _table(text)
    if "row" not in head:
        return text
    col = head.index("row")
    hit = False
    for i, cells in enumerate(rows[1:], start=1):
        if col < len(cells) and cells[col].strip().lower() == ROW:
            rows[i] = [""] * len(head)
            hit = True
    if not hit:
        return text
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(rows)
    return buf.getvalue()
