"""A picture of the War graphics without rendering a film: every sample card on real library footage, on one contact sheet.

    python3 -m cinematic_explainer.war.sheet <out.jpg> [--kinds kit_chart,tac_map] [--at 0.6] [--cols 3] [--plan plan.pkl]

--at     the moment shown, as a share of the card's time (0.6 = settled)
--plan   a pickled (shots, layers, ...) plan: its own cards are shown with their real text instead of the samples
Nothing is fetched except map tiles that are not on this computer yet, and no Flow credits are used.
"""

from __future__ import annotations

import argparse
import pickle
import subprocess
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageEnhance

DATA = Path(__file__).resolve().parent / "data"
DUR = 6.0


def _pic(folder: str, name: str) -> str:
    return next((str(p) for p in sorted((DATA / folder).glob("*")) if name in p.name.lower()), "")


def samples() -> List[Tuple[str, Dict[str, Any]]]:
    """(kind, params): the wording of real films, one entry for each look worth seeing."""
    z = _pic("portraits", "zelensk")
    return [
        ("tac_map", {"places": ["Kharkiv", "Lyman", "Pokrovsk"], "regions": [{"name": "Donetsk"}], "chips": [{"title": "Attacks continue", "sub": "4-5 November"}]}),
        ("tac_map", {"theme": "political", "places": ["Kyiv", "Moscow"]}),
        ("tac_map", {"places": ["Sevastopol", "Odesa"], "look": "blueprint", "routes": [{"from": "Odesa", "to": "Sevastopol", "style": "strike"}]}),
        ("lay_stat_split", {"value": 104.5, "label": "sq km seized", "sub": "Zaporizhzhia Oblast", "text": "Between September 1 and mid-October, according to ISW.",
                            "panel_title": "What it means", "status": "attributed", "claimant": "ISW"}),
        ("lay_stat_split", {"value": 51, "suffix": "%", "label": "refining capacity", "colour": "red", "status": "attributed"}),
        ("kit_versus", {"a": "184", "b": "206", "a_label": "assaults on 5 November", "b_label": "daily average", "title": "Russian assaults"}),
        ("stat_compare", {"title": "Share of Donetsk Oblast", "unit": "%", "items": [{"label": "Putin", "value": 10, "shown": "10"}, {"label": "ISW", "value": 20.4, "shown": "20.4"}]}),
        ("kit_counter", {"a": {"value": 11, "shown": "11", "label": "2022"}, "b": {"value": 78, "shown": "78", "label": "since 2 November"}, "unit": "strikes on power plants",
                         "title": "DTEK's count"}),
        ("kit_chart", {"kind": "line", "items": [{"label": "2021", "value": 7, "display": "7%"}, {"label": "March 2022", "value": 22, "display": "22%"},
                                                 {"label": "2024", "value": 18, "display": "18%"}], "title": "Land under occupation"}),
        ("kit_chart", {"kind": "bars", "items": [{"label": "Putin", "value": 6500, "display": "6,500"}, {"label": "DeepState", "value": 2000, "display": "2,000"}],
                       "title": "Square kilometres gained"}),
        ("lay_timeline", {"title": "Key dates", "items": [{"date": "2014", "text": "Crimea annexed"}, {"date": "Feb 2022", "text": "Full-scale invasion"},
                                                          {"date": "2023", "text": "The front barely moves"}]}),
        ("kit_datecard", {"date": "4 November", "sub": "Russian forces keep attacking"}),
        ("kit_title", {"text": "The offensive slows", "sub": "Warfront Brief"}),
        ("kit_quote", {"quote": "I need ammunition, not a ride.", "speaker": "Volodymyr Zelensky"}),
        ("kit_kinetic", {"text": "Is the offensive really stalling", "key": ["stalling"]}),
        ("lay_figure_hero", {"name": "Volodymyr Zelensky", "role": "President of Ukraine", "image": z, "status": "attributed",
                             "statement": "Ukraine freed 96.2 square kilometres in October."}),
        ("lay_speaker_quote", {"name": "Volodymyr Zelensky", "role": "President of Ukraine", "portrait": z, "quote": "I need ammunition, not a ride."}),
        ("lay_equipment_hero", {"name": "Iskander-M", "icon": "missile", "class_label": "Ballistic missile", "role": "short-range ballistic missile", "operator": "Russia",
                                "confidence": "stated", "image": _pic("equipment_images", "iskander"), "status": "attributed",
                                "specs": [{"label": "Range", "value": "500 km"}, {"label": "Warhead", "value": "480 kg"}]}),
        ("lay_claim", {"claim": "Russia seized about 6,500 square kilometres of Ukraine this year.", "claimant": "Vladimir Putin", "highlight": "6,500 square kilometres",
                       "source": "ISW", "confirmed": ["DeepState shows a net gain of about 2,000"], "claimed": ["6,500 sq km this year"]}),
    ]


def still(path: str, at: float = 1.0) -> Optional[Image.Image]:
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{at:.2f}", "-i", path, "-frames:v", "1", "-vf",
                        "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080", "-f", "image2pipe", "-c:v", "png", "-"], capture_output=True, timeout=60)
    try:
        return Image.open(BytesIO(r.stdout)).convert("RGBA")
    except Exception:  # noqa: BLE001
        return None


def _grounds() -> List[Image.Image]:
    from . import library

    lib = library.root()
    out = []
    for name in ("ukrainian_soldiers", "ai_frontline", "artillery", "power_lines"):
        f = next(iter(sorted((lib / name).glob("*.mp4"))), None)
        im = still(str(f)) if f else None
        if im is not None:
            out.append(im)
    return out or [Image.new("RGBA", (1920, 1080), (96, 108, 116, 255))]


def frame(kind: str, params: Dict[str, Any], t: float, dur: float, ground: Image.Image, dim: bool = True) -> Image.Image:
    """One film frame (1920 x 1080): the footage, dimmed as the renderer dims it, and the card as the renderer composes it."""
    from .. import render as PR
    from . import segments as S

    cards = S.all_cards()
    ly = PR.Layer(kind, 0.0, dur, params)
    errors: List[str] = []
    over = S._compose(t, [ly], cards, lambda _l, e: errors.append(f"{type(e).__name__}: {e}"), True)
    base = ImageEnhance.Brightness(ground).enhance(S.DIM_BRIGHTNESS) if dim else ground
    out = Image.alpha_composite(base.convert("RGBA"), over).convert("RGB")
    if errors:
        ImageDraw.Draw(out).text((40, 40), errors[0][:160], fill=(255, 60, 60))
        print(f"[sheet] {kind}: {errors[0]}")
    return out


def sheet(entries: Sequence[Tuple[str, Dict[str, Any], float]], out: Path, at: float = 0.6, cols: int = 3, cell: int = 860) -> Path:
    from . import tokens as T

    grounds, ch = _grounds(), cell * 9 // 16
    rows = (len(entries) + cols - 1) // cols
    img = Image.new("RGB", (cols * (cell + 10) + 10, rows * (ch + 40) + 10), (24, 26, 30))
    d = ImageDraw.Draw(img)
    for i, (kind, params, dur) in enumerate(entries):
        x, y = 10 + (i % cols) * (cell + 10), 10 + (i // cols) * (ch + 40)
        img.paste(frame(kind, params, dur * at, dur, grounds[i % len(grounds)]).resize((cell, ch), Image.LANCZOS), (x, y))
        d.text((x + 4, y + ch + 5), kind, font=T.font("bold", 20), fill=(230, 232, 236))
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, quality=90)
    return out


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out")
    ap.add_argument("--kinds", default="")
    ap.add_argument("--at", type=float, default=0.6)
    ap.add_argument("--cols", type=int, default=3)
    ap.add_argument("--plan", default="")
    a = ap.parse_args(argv)
    if a.plan:
        layers = pickle.loads(Path(a.plan).read_bytes())[1]
        entries = [(ly.kind, ly.params, ly.end - ly.start) for ly in sorted(layers, key=lambda l_: l_.start) if ly.end - ly.start >= 1.0]
    else:
        entries = [(k, p, DUR) for k, p in samples()]
    want = {k.strip() for k in a.kinds.split(",") if k.strip()}
    entries = [e for e in entries if not want or e[0] in want]
    if not entries:
        print("[sheet] no card of those kinds")
        return 1
    print(f"[sheet] {len(entries)} cards -> {sheet(entries, Path(a.out), a.at, a.cols)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
