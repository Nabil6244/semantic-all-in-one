"""YouTube chapter timestamps (MM:SS) from an episode's scene timeline (timeline.json lines carrying "chapter").

from_timeline(tl, offset=0.0, lead=None) -> [(seconds, title)]   YouTube's rules kept: the first chapter at 00:00, at least
                                                                  10 s between chapters, at least 3 chapters (else none)
text(rows) -> "00:00 Big Kid Day\n01:05 Bathroom\n..."
python3 cartoon2d/chapters.py <timeline.json> [offset_s]  prints them
"""
import json
import re
import sys
from pathlib import Path

MIN_GAP = 10.0


def clean(title):
    """Title-card text as a chapter name: "Bath-\nroom!" / "Bath- room!" -> "Bathroom!", line breaks -> spaces."""
    t = re.sub(r"-\s*\n\s*|-\s+(?=[a-z])", "", str(title))
    return re.sub(r"\s+", " ", t.replace("\n", " ")).strip()


def from_timeline(tl, offset=0.0, lead=None):
    rows = [(round(float(ln["start"]) + offset, 2), clean(ln["chapter"])) for ln in tl["lines"] if ln.get("chapter")]
    rows.sort()
    if lead:                                          # e.g. a hook teaser in front: "Coming up!" at 00:00
        rows.insert(0, (0.0, lead))
    if not rows:
        return []
    rows[0] = (0.0, rows[0][1])                       # YouTube needs the first one at 00:00
    out = [rows[0]]
    for t, name in rows[1:]:
        if t - out[-1][0] < MIN_GAP:                  # too close to the last one: keep the later name, the earlier time
            if out[-1][0] > 0 or len(out) > 1:
                out[-1] = (out[-1][0], name)
            continue
        out.append((t, name))
    total = float(tl.get("total", 0)) + offset
    if total and total - out[-1][0] < MIN_GAP and len(out) > 1:
        out.pop()
    return out if len(out) >= 3 else []


def stamp(t):
    t = int(t)
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60:02d}:{t % 60:02d}"


def text(rows):
    return "".join(f"{stamp(t)} {name}\n" for t, name in rows)


if __name__ == "__main__":
    tl = json.loads(Path(sys.argv[1]).read_text())
    print(text(from_timeline(tl, float(sys.argv[2]) if len(sys.argv) > 2 else 0.0)), end="")
