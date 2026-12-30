"""One 16:9 image from Google Flow through Semantic YT Studio's own Flow engine (the accounts signed in there).

    from stormdesk import flowimg
    path = flowimg.generate("prompt...", out_dir, key="ga_flood_1228_thumb")   # Path or None

Uses the engine the Studio app runs (127.0.0.1:8787); starts it if it is not running. Model NB 2 (BELUGA), 16:9.
`key` makes the engine recognise the same request again, so a crash never pays twice for one thumbnail.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import Optional

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

MODEL = "BELUGA"                       # "NB 2" in Studio's Flow settings
ASPECT = "IMAGE_ASPECT_RATIO_LANDSCAPE"


def generate(prompt: str, out_dir: Path, key: str, log=print) -> Optional[Path]:
    from providers.base import SceneRow
    from providers.flow.engine_manager import FlowEngineManager
    from providers.flow.provider import FlowProvider
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        mgr = FlowEngineManager(log=log)
        prov = FlowProvider(mgr, media_kind="image", flow_settings={"model": MODEL, "aspectRatio": ASPECT})
        import hashlib, time
        num = str(int(hashlib.md5(key.encode()).hexdigest()[:7], 16) % 900000 + 100000)   # engine wants a number; stable per key
        t0 = time.time()
        scene = SceneRow(scene_number=num, script_segment="", asset_type="image", prompt=prompt)
        res = prov.resolve(scene, out_dir, log=log)
        path = res.path if res.ok else None
    except Exception as exc:  # noqa: BLE001
        log(f"  flow image: failed ({exc!r})")
        path, t0 = None, locals().get("t0", 0)
    if not path:      # the image may be on disk even when the copy step failed: never lose a paid image
        runs = out_dir.parent / "flow" / "runs"
        fresh = [f for f in runs.rglob("*") if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") and f.stat().st_mtime >= t0] if runs.exists() else []
        path = max(fresh, key=lambda f: f.stat().st_mtime) if fresh else None
    if not path or not Path(path).exists():
        log("  flow image: no image")
        return None
    dest = out_dir / f"{key}{Path(path).suffix or '.png'}"
    if Path(path) != dest:
        shutil.copy2(path, dest)
    return dest


if __name__ == "__main__":
    p = generate(sys.argv[1], Path(sys.argv[2]), sys.argv[3])
    print("IMAGE", p)
