"""Storm Desk headless runner (Studio MCP jobs and overnight batches).

    python -m stormdesk.runner hunt  <event.json> [--out DIR]      material for one event -> DIR/manifest.json + contact.jpg
    python -m stormdesk.runner render <story.json> [--copy DIR]    finished video (copied to DIR, default ~/Downloads/Storm Desk)
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from . import hunt, render

REPO = Path(__file__).resolve().parent.parent


def main(argv=None) -> int:
    a = list(argv or sys.argv[1:])
    if len(a) < 2 or a[0] not in ("hunt", "render"):
        print(__doc__)
        return 2
    mode, path = a[0], Path(a[1])
    if mode == "hunt":
        ev = json.loads(path.read_text())
        out = Path(a[a.index("--out") + 1]) if "--out" in a else (path.parent if path.name == "event.json" else REPO / "out" / "stormdesk" / ev["slug"])
        m = hunt.run(ev, out)
        print(json.dumps({"step": "hunt done", "manifest": str(out / "manifest.json"), "contact": str(out / "contact.jpg"),
                          "clips": len(m.clips), "footage_s": round(sum(c.dur for c in m.clips), 1), "photos": len(m.photos),
                          "articles": len(m.articles), "notes": m.notes}, indent=1))
        if not m.clips and not m.photos:
            print("NO EVENT FOOTAGE OR PHOTOS FOUND: not enough material for a video (Storm Desk never uses stock)")
            return 3
        return 0
    video = render.build(path)
    dest = Path(a[a.index("--copy") + 1]) if "--copy" in a else Path.home() / "Downloads" / "Storm Desk"
    dest.mkdir(parents=True, exist_ok=True)
    story = json.loads(path.read_text())
    final = dest / (story.get("title", story["slug"]).replace("/", "-")[:120] + ".mp4")
    shutil.copy2(video, final)
    print(json.dumps({"step": "done", "video": str(final)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
