"""Bounded-memory, segment-compatible renderer for the War Documentary style (isolated: reads Phase 1 constants, edits nothing).

One ffmpeg process per shot piece (a shot, or a 10 s piece of a long shot, never cutting through a card or a dim ramp). The dimmed plate
comes from a second decode of the same clip, so no filter branch ever waits for another (the Phase 1 single graph queued every clear frame
before its first dim span: 2.5 GB at 25 s). Card frames are drawn in Python with GLOBAL time and piped in as RGBA, so a card is the same
pixels whichever segment draws it. Pieces are joined with the concat demuxer (-c copy); audio is attached once at the end.

Measured fixes (agent R, lossless): setparams bt709/tv after setsar=1 on every clip (the Phase 1 graph silently re-tagged and darkened the
bt709 clips), and format=yuva420p before the last overlay when a piece has no dim span, so segments equal the single-graph frames.

    render_segmented(shots, layers, out_path, *, audio_path=None, state_dir=None, cancel_check=None, progress_cb=None) -> dict

FOOTAGE TREATMENT (optional, per shot; a shot without it renders exactly as before)
    Shot.treat = {"motion": "push_in" | "push_out" | "pan_left" | "pan_right" | "none",   # slow camera move over the whole shot
                  "z0": 1.0, "z1": 1.06,         # zoom at the start / end of the shot (clamped to 1.0..1.08; 1.0..1.03 for sources under 540 px high)
                  "grade": "cold" | "warm_archive" | "neutral" | "film",
                  "vignette": 0..1,              # 0 = none (0.85 is about the dim plates' own vignette)
                  "grain": 0..1,                 # fine deterministic noise (0.5 = noise strength 6)
                  "blur_fill": "auto" | True | False}   # contained foreground over a blurred copy instead of a centre crop (auto: only for odd aspects)
    Shot.dissolve_in = seconds (0 = hard cut): the previous shot's clip fades out under this shot's first frames, inside the first piece of the shot.
    The treatment is applied identically to the clear clip and every dim plate (the cross-fade stays seamless), zoom is one continuous
    eased curve over the whole shot even when the shot is cut into 10 s pieces, and it is part of the segment cache key.
    Non-16:9 sources (4:3, portrait, ultra-wide) get blur-fill by default (blur_fill "auto" works with no treat dict at all).
"""

from __future__ import annotations

import concurrent.futures as cf
import dataclasses
import hashlib
import json
import logging
import math
import os
import sys
import shutil
import subprocess
import tempfile
import threading
import time
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from .. import look as L
from ..render import Layer, Shot, StderrTail, dim_spans, filter_script_option
from .. import cards as _phase1_cards

log = logging.getLogger("cinematic_explainer.war.segments")

W, H, FPS = L.W, L.H, L.FPS          # the card canvas: every card is drawn at this size
OW, OH = 1920, 1080                  # the video: clips, grade and dims at full HD; the card layer is scaled up once, at the overlay
PIECE_S = 10.0                      # longest piece of a long shot
MAX_INPUTS = 8                      # clip decodes per piece: 1 clear + one per dim span
PACK_VERSION = "war-seg-3"          # 3: full-size cards, terrain maps, tilted camera (older cached segments are not reused)
REUSE_BYTES = False                 # an unchanged card frame re-sends the previous bytes object
HOLD_STEP = 4                       # once a picture holds still, frames are drawn this far apart (exact: any change redraws each frame)
GOP = 50                            # closed GOP, a keyframe every 2 s and at every piece start
CRF = 18                            # 2026-11-09 (owner: footage looked low quality): 20 -> 18, one less step of loss on every clip
DIM_SHRINK = 3                      # ...and only softened. Was 32 (blurred so far burned-in words could not be read); the owner rejected the
                                    # blur behind cards (2026-11-30: 18 blurred stretches in the Kharkiv film, 0 in the reference films)
DIM_BRIGHTNESS = 0.5                # the footage behind a card: dimmed, never near-black (0.34 + a strong vignette read as burnt)
TAG = "setsar=1,setparams=colorspace=bt709:range=tv:color_primaries=bt709:color_trc=bt709"


class RenderError(RuntimeError):
    """A segment could not be rendered (ffmpeg text included)."""


class RenderCancelled(RuntimeError):
    """cancel_check returned True."""


class MissingInput(RenderError):
    """A footage file named by a shot does not exist."""


class JoinError(RenderError):
    """Every piece was rendered, but joining them with the sound (or a check on the joined film) failed. The single-pass fallback would
    redo the whole film in one ffmpeg with an input per shot (it died with a bare BrokenPipeError on a 312-shot film), so this is raised
    as it is, with ffmpeg's own words."""


# --------------------------------------------------------------------------- planning
def _frame(t: float) -> int:
    return int(round(t * FPS))


@dataclasses.dataclass(frozen=True)
class Piece:
    index: int
    path: str
    f0: int              # first global frame
    f1: int              # one past the last global frame
    seek: float          # seconds into the clip where this piece starts
    treat: Optional[str] = None        # canonical JSON of the shot's treatment plus its global frame span (see _shot_treat); None = untreated
    dissolve: float = 0.0              # seconds of cross-fade from the previous shot at the start of this piece
    prev_path: str = ""
    prev_seek: float = 0.0
    prev_treat: Optional[str] = None

    @property
    def frames(self) -> int:
        return self.f1 - self.f0

    @property
    def start(self) -> float:
        return self.f0 / FPS

    @property
    def end(self) -> float:
        return self.f1 / FPS


SPLIT_CARDS = os.environ.get("VIDEOGEN_WAR_SPLIT_CARDS", "1") != "0"


def _protected(layers: Sequence[Layer]) -> List[Tuple[float, float]]:
    """Intervals a cut must never fall inside: every dim ramp (merged span widened by the ramp), which ffmpeg draws per piece. Cards and maps
    are drawn in Python from the film's own clock, so a cut inside one changes no frame (2026-11-12 speed pass: a 82 s map stretch was one
    piece on one core; it now splits every PIECE_S like footage). VIDEOGEN_WAR_SPLIT_CARDS=0 restores the old rule (every layer protected)."""
    spans = [] if SPLIT_CARDS else [(ly.start, ly.end) for ly in layers]
    spans += [(a - L.DIM_IN_S, b + L.DIM_IN_S) for a, b in dim_spans(layers)]
    return spans


def plan_pieces(shots: Sequence[Shot], layers: Sequence[Layer]) -> List[Piece]:
    """Frame-exact pieces: boundaries are whole frames, shot i ends where shot i+1 starts, long shots split at PIECE_S without cutting a card."""
    prot = _protected(layers)
    pieces: List[Piece] = []
    # One continuous timeline from frame 0 to the last shot's end. A planner may hand over shots that overlap (a scene's picture starts 0.2 s
    # before its first word while the previous scene runs to the word) or leave the start at 0.4 s: rendering each shot over its own
    # [start, end) would repeat those frames and shift every later card against the narration (audio starts at 0). So shot i runs from its own
    # start to the next shot's start; the first shot starts at frame 0; a gap is absorbed by the shot before it.
    live = [s for s in shots if _frame(s.end) > _frame(s.start)]
    if not live:
        return pieces
    starts = [_frame(s.start) for s in live]
    bounds = [0]
    for i in range(1, len(live)):
        bounds.append(max(starts[i], bounds[-1] + 1))
    bounds.append(max(_frame(live[-1].end), bounds[-1] + 1))
    prev: Optional[Tuple[str, float, Optional[str], int]] = None      # (path, seek at its first frame, treatment, first frame) of the shot before
    for i, s in enumerate(live):
        f0, f1 = bounds[i], bounds[i + 1]
        if f1 <= f0:
            continue
        # the clip position at f0: unchanged when the shot starts where planned; later when an overlap pushed its start forward
        s = dataclasses.replace(s, seek=s.seek + max(0, f0 - starts[i]) / FPS)
        tr = _shot_treat(s, f0, f1)
        extra: Dict[str, Any] = {}
        d_in = float(getattr(s, "dissolve_in", 0.0) or 0.0)
        if d_in > 0 and prev is not None:        # the first piece of the shot fades the previous clip out under its first frames
            extra = {"dissolve": min(d_in, (f1 - f0) / FPS / 2), "prev_path": prev[0], "prev_seek": prev[1] + (f0 - prev[3]) / FPS, "prev_treat": prev[2]}
        cut_from = f0
        while (f1 - cut_from) / FPS > PIECE_S + 1.0:
            target = (cut_from + int(PIECE_S * FPS)) / FPS
            for a, b in prot:                       # move a cut out of any protected interval (later, so the piece only grows)
                if a < target < b:
                    target = b
            cut = _frame(target)
            if cut >= f1 - FPS // 2 or cut <= cut_from:
                break
            pieces.append(Piece(len(pieces), s.path, cut_from, cut, s.seek + (cut_from - f0) / FPS, tr, **(extra if cut_from == f0 else {})))
            cut_from = cut
        pieces.append(Piece(len(pieces), s.path, cut_from, f1, s.seek + (cut_from - f0) / FPS, tr, **(extra if cut_from == f0 else {})))
        prev = (s.path, s.seek, tr, f0)
    return pieces


# --------------------------------------------------------------------------- cards
def all_cards() -> Dict[str, Callable]:
    """War cards and maps when their modules exist, else only the Phase 1 kinds (lazy: nothing is imported until a render)."""
    try:
        from . import registry  # type: ignore

        out = dict(registry.all_cards())
    except Exception:
        out = dict(_phase1_cards.CARDS)
    try:                                   # Wall Moments (docs/wall/PLAN.md): the evidence-wall layer
        from wall import engine as _wall

        out.update(_wall.CARDS)
    except Exception:
        pass
    return out


CARD_BLACK_LIFT = 24       # 2026-11-09 "no colour burn": the darkest pixel a card or map can have (0 crushed maps and title plates to black)
CARD_GAMMA = 0.9           # ... and a slight mid-tone lift; white text and bright colours barely move


@lru_cache(maxsize=4)
def _lift_lut(floor: int, gamma: float) -> List[int]:
    one = [int(round(255 * ((floor / 255.0) + (1 - floor / 255.0) * (v / 255.0)) ** gamma)) for v in range(256)]
    return one * 3


def lift_blacks(img):
    """Lift a card frame's blacks, blended by its own opacity: solid dark plates and maps get the floor, soft edges and scrims fade into it,
    transparent pixels are untouched (one table lookup and one composite, a few ms a frame)."""
    from PIL import Image

    if not CARD_BLACK_LIFT and CARD_GAMMA == 1.0:
        return img
    a = img.getchannel("A")
    if a.getbbox() is None:
        return img
    lifted = img.convert("RGB").point(_lift_lut(CARD_BLACK_LIFT, CARD_GAMMA))
    lifted.putalpha(a)
    return Image.composite(lifted, img, a)


_FULL_FALLBACK_KINDS = {"map_card", "timeline", "split_compare", "tac_map", "tac_route", "stat_compare", "kit_icons", "lay_satellite", "lay_document",
                        "kit_chart", "lay_speaker_quote", "kit_dossier", "kit_radar", "kit_title", "kit_datecard", "kit_quote", "sat_map", "kit_chain", "sat_range", "sat_quote", "kit_counter", "kit_forces"}


def _fallback_card(ly: Layer, t: float, active: Sequence[Layer], on_error, exc: Exception):
    """A full-frame card that cannot be loaded or drawn (another machine, a missing module) must not leave the bare grid on screen: a full-frame
    motion card (kinetic text, else keywords) from the layer's own words takes its place, and the swap is logged (docs/war/FOOTAGE_DIRECTOR_PLAN.md,
    problem 11). Not for marks and corner cards, and not when another opaque layer already covers the frame."""
    if ly.kind not in _FULL_FALLBACK_KINDS or (ly.params or {}).get("over"):
        return None
    try:
        from . import cards_motion as CM

        p = ly.params or {}
        words = " ".join(str(p.get(k) or "") for k in ("text", "title", "headline", "label", "name", "value", "caption", "subtitle", "place"))
        words = words.strip() or ly.kind.replace("_", " ").replace("kit ", "")
        fb = dict(p, text=" ".join(words.split()[:10]))
        out = CM.kit_kinetic(t - ly.start, ly.end - ly.start, fb)
        if out is not None:
            if on_error is not None:                      # logged once per distinct message by on_error
                on_error(ly, RuntimeError(f"{exc}; replaced by a full-frame motion card"))
        return out
    except Exception:
        return None


WALL_KIND = "wall.lay_wall"


def _is_hd(layers: Sequence[Layer], cards: Dict[str, Callable]) -> bool:
    """Whether any of these layers is a card drawn at the film's own size (cards_hd.py)."""
    return (OW, OH) != (W, H) and any(hasattr(cards.get(ly.kind), "native") for ly in layers)


def _compose(t: float, active: Sequence[Layer], cards: Dict[str, Callable], on_error: Callable[[Layer, Exception], None], hd: bool = False):
    """The frame's cards on one transparent canvas: W x H, or OW x OH with `hd` (full-size cards as drawn, the others enlarged in place)."""
    from PIL import Image

    size = (OW, OH) if hd else (W, H)

    def fit(im):
        return im if im is None or im.size == size else im.resize(size, Image.LANCZOS)

    def draw(fn, ly):
        return fit((fn.native if hd and hasattr(fn, "native") else fn)(t - ly.start, ly.end - ly.start, ly.params))

    img = Image.new("RGBA", size, (0, 0, 0, 0))
    walls = [ly for ly in active if ly.kind == WALL_KIND]
    if walls:                              # the wall is opaque and carries the shot's own look: drawn last, outside the black lift
        active = [ly for ly in active if ly.kind != WALL_KIND]
    for ly in active:
        fn = cards.get(ly.kind)
        if fn is None:
            out = _fallback_card(ly, t, active, on_error, KeyError(f"card kind '{ly.kind}' not loaded"))
            if out is not None:
                img = Image.alpha_composite(img, fit(out))
            continue
        try:
            out = draw(fn, ly)
        except Exception as exc:       # one broken card never stops the render
            on_error(ly, exc)
            out = fit(_fallback_card(ly, t, active, None, exc))
            if out is None:
                continue
        if out is not None:
            img = Image.alpha_composite(img, out)
    img = lift_blacks(img)
    for ly in walls:
        fn = cards.get(ly.kind)
        try:
            out = draw(fn, ly) if fn is not None else None
        except Exception as exc:  # noqa: BLE001 - a wall frame that fails shows what is under it
            on_error(ly, exc)
            out = None
        if out is not None:
            img = Image.alpha_composite(img, out)
    return img


# --------------------------------------------------------------------------- probing
@lru_cache(maxsize=256)
def _color_tags(path: str) -> Tuple[str, str]:
    """(colour space, range) as tagged in the file; '' when untagged."""
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=color_space,color_range",
                            "-of", "default=nw=1:nk=0", path], capture_output=True, text=True, timeout=30)
        d = dict(line.split("=", 1) for line in r.stdout.splitlines() if "=" in line)
        return d.get("color_space", "") if d.get("color_space") != "unknown" else "", d.get("color_range", "") if d.get("color_range") != "unknown" else ""
    except Exception:
        return "", ""


@lru_cache(maxsize=256)
def clip_duration(path: str) -> float:
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                           capture_output=True, text=True, timeout=30)
        return float(r.stdout.strip())
    except Exception:
        return 0.0


def _scale_args(path: str) -> str:
    """Untagged and bt709 clips are only re-labelled (what Phase 1 pixels need); a bt601 / bt2020 clip is converted properly."""
    cs, rng = _color_tags(path)
    extra = ""
    if cs in ("smpte170m", "bt470bg", "smpte240m"):
        extra = ":in_color_matrix=bt601:out_color_matrix=bt709"
    elif cs.startswith("bt2020"):
        extra = ":in_color_matrix=bt2020:out_color_matrix=bt709"
    if rng == "pc":
        extra += ":in_range=full:out_range=limited"
    return extra


def _base_chain(path: str, duration: float) -> str:
    return (f"scale={OW}:{OH}:force_original_aspect_ratio=increase{_scale_args(path)},crop={OW}:{OH},fps={FPS},tpad=stop_mode=clone:stop_duration=60,{TAG},"
            f"trim=duration={duration:.3f},setpts=PTS-STARTPTS")


@lru_cache(maxsize=256)
def _dims(path: str) -> Tuple[int, int]:
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", path],
                           capture_output=True, text=True, timeout=30)
        w, h = r.stdout.strip().split("x")[:2]
        return int(w), int(h)
    except Exception:
        return 0, 0


MOTIONS = ("push_in", "push_out", "pan_left", "pan_right", "none")
GRADES = ("cold", "warm_archive", "neutral", "film")
ZOOM_MAX, ZOOM_MAX_LOWRES = 1.08, 1.03
FILL_BELOW, FILL_ABOVE = 1.5, 2.1       # source aspect ratios outside this band get blur-fill instead of a hard centre crop (16:9 = 1.78)


def _shot_treat(shot: Shot, f0: int, f1: int) -> Optional[str]:
    """Canonical JSON of a shot's treatment (clamped to what the source can carry) with the shot's global frame span, or None when the shot is
    plain and needs nothing: then every graph and cache key is exactly what it was before treatments existed."""
    t = dict(getattr(shot, "treat", None) or {})
    w, h = _dims(shot.path)
    motion = str(t.get("motion") or "none")
    motion = motion if motion in MOTIONS else "none"
    grade = str(t.get("grade") or "neutral")
    grade = grade if grade in GRADES else "neutral"
    try:
        vig, grain = min(1.0, max(0.0, float(t.get("vignette") or 0.0))), min(1.0, max(0.0, float(t.get("grain") or 0.0)))
    except (TypeError, ValueError):
        vig = grain = 0.0
    bf = t.get("blur_fill", "auto")
    aspect = (w / h) if (w and h) else 1.7778
    fill = bool(bf) if bf in (True, False) else (aspect < FILL_BELOW or aspect > FILL_ABOVE)
    zmax = ZOOM_MAX_LOWRES if (h and h < 540) else ZOOM_MAX
    try:
        z0 = min(zmax, max(1.0, float(t.get("z0", 1.0))))
        z1 = min(zmax, max(1.0, float(t.get("z1", 1.06))))
    except (TypeError, ValueError):
        z0, z1 = 1.0, 1.06
    if motion == "push_in" and z1 <= z0:
        z0, z1 = 1.0, max(z1, 1.0)
    if motion == "push_out" and z0 <= z1:
        z0, z1 = max(z0, z1, 1.04), 1.0
    if motion.startswith("pan"):
        z0 = z1 = min(zmax, max(z0, z1, 1.05))
    if motion == "none" and not (fill or grade != "neutral" or vig or grain):
        return None
    d: Dict[str, Any] = {"m": motion, "g": grade, "v": round(vig, 3), "n": round(grain, 3), "fill": fill}
    if motion != "none":
        d.update({"z0": round(z0, 4), "z1": round(z1, 4), "sf0": int(f0), "sf1": int(f1)})
    return json.dumps(d, sort_keys=True)


def _grade_filters(g: str) -> str:
    # 2026-11-09: no "colour burn". The old grades (contrast up, gamma down) crushed 14-31 % of the frame to black against the reference's
    # 15 %; these keep the source's brightness, lift only the deepest shadows and keep a light documentary tint.
    if g == "cold":
        return "eq=contrast=1.02:gamma=1.03,lutyuv=u='(val-128)*0.8+128+3':v='(val-128)*0.8+128-2',"
    if g == "film":       # one documentary look for every source: slightly muted colour, a hint of teal in the shadows (REFERENCE_PATTERNS item 17)
        return "eq=contrast=1.02:brightness=0.005:gamma=1.03:saturation=0.9,lutyuv=u='(val-128)*0.9+128+3':v='(val-128)*0.9+128-2',"
    if g == "warm_archive":
        return "eq=contrast=1.02:gamma=1.02,lutyuv=u='(val-128)*0.65+128-3':v='(val-128)*0.65+128+4',"
    return ""


def _zoompan(tr: Dict[str, Any], off: int) -> str:
    """Zoom/pan on the 2x canvas: one eased (smoothstep) curve over the whole shot, evaluated from the global frame (off = frames since the
    shot began when this piece starts), so cutting a long shot into pieces never restarts or jumps the move."""
    n1 = max(1, int(tr["sf1"]) - int(tr["sf0"]) - 1)
    f = f"min(1,(on+{off})/{n1})"
    e = f"(({f})*({f})*(3-2*({f})))"
    z0, z1 = tr["z0"], tr["z1"]
    if tr["m"] in ("pan_left", "pan_right"):
        g = e if tr["m"] == "pan_right" else f"(1-{e})"
        return f"zoompan=z='{z1}':x='(iw-iw/zoom)*{g}':y='(ih-ih/zoom)/2':d=1:s={OW}x{OH}:fps={FPS},"
    return f"zoompan=z='{z0}+({z1}-{z0})*{e}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={OW}x{OH}:fps={FPS},"


def _stage(path: str, src: str, out: str, duration: float, treat: Optional[str], off: int, uid: str, plate: bool = False) -> str:
    """`[src]...[out]`: the clip scaled to the canvas, trimmed to `duration`. No treatment: exactly the original _base_chain."""
    if not treat:
        return f"[{src}]{_base_chain(path, duration)}[{out}]"
    tr = json.loads(treat)
    moving = tr["m"] != "none"
    cw, ch = (OW * 3 // 2, OH * 3 // 2) if moving else (OW, OH)
    sa = _scale_args(path)
    if tr["fill"]:
        q = (OW // 4, OH // 4)
        head = (f"[{src}]split[bs{uid}][fs{uid}];[bs{uid}]scale={q[0]}:{q[1]}:force_original_aspect_ratio=increase{sa},crop={q[0]}:{q[1]},"
                f"boxblur=5:2,scale={cw}:{ch}:flags=bicubic,lutyuv=y='val*0.6':u='(val-128)*0.8+128':v='(val-128)*0.8+128'[bb{uid}];"
                f"[fs{uid}]scale={cw}:{ch}:force_original_aspect_ratio=decrease{sa}[ff{uid}];[bb{uid}][ff{uid}]overlay=(W-w)/2:(H-h)/2,")
    else:
        head = f"[{src}]scale={cw}:{ch}:force_original_aspect_ratio=increase{sa},crop={cw}:{ch},"
    chain = head + f"fps={FPS},tpad=stop_mode=clone:stop_duration=60,"
    if moving:
        chain += _zoompan(tr, off)
    chain += _grade_filters(tr["g"])
    if tr["v"] and not plate:           # a dim plate is blurred and carries its own vignette: grain and a second one would be invisible work
        chain += f"vignette={0.12 + 0.6 * tr['v']:.4f},"   # ffmpeg's angle grows with the effect: 0.63 (PI/5) is already a strong vignette, so v=0.25 is about 0.27
    if tr["n"] and not plate:
        chain += f"noise=alls={max(1, int(round(12 * tr['n'])))}:allf=t:all_seed=11,"
    chain += f"{TAG},trim=duration={duration:.3f},setpts=PTS-STARTPTS"
    return f"{chain}[{out}]"


def _card_scale() -> str:
    """The card layer (W x H RGBA) to the video size; lanczos keeps the type crisp."""
    return "null" if (OW, OH) == (W, H) else f"scale={OW}:{OH}:flags=lanczos"


def _sf0(treat: Optional[str], default: int) -> int:
    try:
        return int(json.loads(treat).get("sf0", default)) if treat else default
    except (ValueError, TypeError):
        return default


def _dissolving(piece: Piece) -> bool:
    return piece.dissolve > 0 and bool(piece.prev_path)


def piece_graph(piece: Piece, spans_local: Sequence[Tuple[float, float]], hd: bool = False) -> str:
    """Inputs: 0 clear clip, 1..m the same clip again (dim plates), then the previous shot's clip when this piece dissolves from it, then the overlay pipe."""
    m = len(spans_local)
    d = piece.frames / FPS
    base = _base_chain(piece.path, d)
    off = piece.f0 - _sf0(piece.treat, piece.f0)
    plain = not piece.treat
    parts = [_stage(piece.path, "0:v", "c0", d, piece.treat, off, "c")]
    last = "c0"
    dis = _dissolving(piece)
    if dis:
        poff = piece.f0 - _sf0(piece.prev_treat, piece.f0)
        parts.append(_stage(piece.prev_path, f"{m + 1}:v", "pv", d, piece.prev_treat, poff, "p"))
        parts.append(f"[pv]format=yuv420p[pvf];[c0]format=yuva420p,fade=t=in:st=0:d={piece.dissolve:.3f}:alpha=1[c0f];[pvf][c0f]overlay=format=yuv420[c0m]")
        last = "c0m"
    if m == 0:
        parts.append(f"[{last}]format=yuva420p[c0a]")        # same pixel path as the single graph's pass-through overlays
        last = "c0a"
    for j, (a, b) in enumerate(spans_local):
        a0, b0 = max(0.0, a - L.DIM_IN_S), min(d, b + L.DIM_IN_S)
        # the ramps sit at the span's real start/end (which may lie outside this piece): timestamps are shifted by SH while fading so a
        # ramp that began in the previous piece continues at the right level, and a span already fully in at frame 0 never fades in
        SH = 2.0 * L.DIM_IN_S + 1.0
        tail = (f"setpts=PTS+{a0:.3f}/TB,trim=start={a0:.3f}:end={b0:.3f},"
                f"scale=iw/{DIM_SHRINK}:ih/{DIM_SHRINK},scale={OW}:{OH}:flags=bicubic,"
                f"lutyuv=y='val*{DIM_BRIGHTNESS}':u='(val-128)*0.8+128':v='(val-128)*0.8+128',vignette=PI/7,"
                f"format=yuva420p,setpts=PTS+{SH:.3f}/TB,"
                f"fade=t=in:st={max(0.0, a - L.DIM_IN_S + SH):.3f}:d={L.DIM_IN_S}:alpha=1,"
                f"fade=t=out:st={max(0.0, b + SH):.3f}:d={L.DIM_IN_S}:alpha=1,setpts=PTS-{SH:.3f}/TB[dm{j}]")
        if plain:
            parts.append(f"[{j + 1}:v]{base},{tail}")
        else:
            parts.append(_stage(piece.path, f"{j + 1}:v", f"pb{j}", d, piece.treat, off, f"d{j}", plate=True) + f";[pb{j}]{tail}")
        parts.append(f"[{last}][dm{j}]overlay=enable='between(t,{a0:.3f},{b0:.3f})':eof_action=pass[o{j}]")
        last = f"o{j}"
    parts.append(f"[{m + 1 + (1 if dis else 0)}:v]{'null' if hd else _card_scale()}[cards]")
    parts.append(f"[{last}][cards]overlay=format=auto,format=yuv420p[out]")
    return ";\n".join(parts)


def _spans_local(piece: Piece, layers: Sequence[Layer]) -> List[Tuple[float, float]]:
    t0, t1 = piece.start, piece.end
    if os.path.basename(str(piece.path)).startswith("war_backdrop"):
        return []                       # the atmosphere plate is already a quiet backdrop: dimming it again only turns it black
    # Spans are merged over the WHOLE film and kept in piece-local time without clipping (a < 0: the dim began in an earlier piece,
    # b > duration: it carries on into the next). piece_graph ramps only where a span really starts or ends, so a card that crosses a
    # piece join stays dimmed straight through it instead of re-fading from clear footage (a 2-5 frame flash of the bare clip).
    out = []
    for a, b in dim_spans([ly for ly in layers if ly.dim]):
        if b + L.DIM_IN_S > t0 and a - L.DIM_IN_S < t1:
            out.append((a - t0, b - t0))
    return out[:MAX_INPUTS - 1 - (1 if _dissolving(piece) else 0)]


# --------------------------------------------------------------------------- cache key
_HASH_HEAD = 16 * 1024 * 1024


def _file_identity(path: str) -> list:
    try:
        p = Path(path)
        st = p.stat()
        h = hashlib.sha256()
        with open(p, "rb") as fh:
            h.update(fh.read(_HASH_HEAD))
        return ["sha256-head:" + h.hexdigest(), st.st_size]
    except OSError:
        return [str(path), None]


def _canon(v: Any) -> Any:
    """Canonical JSON-able form of layer params: floats rounded, dicts sorted, pictures and existing files by content."""
    try:
        from PIL import Image

        if isinstance(v, Image.Image):
            return ["img", v.size, hashlib.sha1(v.convert("RGBA").tobytes()).hexdigest()]
    except Exception:
        pass
    if isinstance(v, dict):
        return {str(k): _canon(x) for k, x in sorted(v.items(), key=lambda kv: str(kv[0]))}
    if isinstance(v, (list, tuple)):
        return [_canon(x) for x in v]
    if isinstance(v, float):
        return round(v, 4)
    if isinstance(v, Path):
        v = str(v)
    if isinstance(v, str) and 0 < len(v) < 400 and "\n" not in v and os.path.isfile(v):
        return [v, _file_identity(v)]
    if isinstance(v, (int, bool)) or v is None or isinstance(v, str):
        return v
    return repr(v)


def _constants_hash() -> str:
    from . import tokens as T

    snap: Dict[str, Any] = {}
    for mod in (L, T):
        for k in dir(mod):
            val = getattr(mod, k)
            if k.isupper() and isinstance(val, (int, float, str, tuple)):
                snap[f"{mod.__name__}.{k}"] = val
    try:
        snap["fonts"] = T.fonts_in_use()
    except Exception:
        pass
    return hashlib.sha256(json.dumps(snap, sort_keys=True, default=repr).encode()).hexdigest()[:16]


def segment_key(piece: Piece, layers: Sequence[Layer], spans_local: Sequence[Tuple[float, float]], codec: str, consts: str) -> str:
    t0, t1 = piece.start, piece.end
    sel = [{"kind": ly.kind, "f0": _frame(ly.start), "f1": _frame(ly.end), "dim": bool(ly.dim), "params": _canon(ly.params)}
           for ly in layers if ly.end > t0 and ly.start < t1]
    payload = {"pack": PACK_VERSION, "consts": consts, "canvas": [W, H, FPS, OW, OH], "enc": [codec, CRF, GOP],
               "clip": _file_identity(piece.path), "seek": round(piece.seek, 4), "frames": piece.frames, "f0": piece.f0,
               "spans": [[round(a, 4), round(b, 4)] for a, b in spans_local], "layers": sel}
    if piece.treat:
        payload["treat"] = piece.treat
    if _dissolving(piece):
        payload["dissolve"] = [round(piece.dissolve, 4), _file_identity(piece.prev_path), round(piece.prev_seek, 4), piece.prev_treat]
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=repr).encode()).hexdigest()


# --------------------------------------------------------------------------- rendering
WORKER_MB = 700          # 2026-11-12 owner ("use more render workers when the Mac is free"): about this much free memory per War render worker
MAX_WORKERS = 6


def _free_mb() -> float:
    try:
        from hardware.governor import _ram_bytes

        _total, avail = _ram_bytes()
        return float(avail) / (1024 * 1024)
    except Exception:  # noqa: BLE001
        return 0.0


def _workers(requested: Optional[int]) -> int:
    if requested:
        return max(1, int(requested))
    base = 0
    try:
        from hardware.governor import get_governor

        base = max(1, int(get_governor().recommend_ffmpeg_workers()))
    except Exception:  # noqa: BLE001
        base = max(1, min(4, (os.cpu_count() or 2) // 2))
    # War pieces are drawn in Python threads and piped to ffmpeg: with the machine free, more pieces run at once (never fewer than the
    # app-wide governor gives, never more than the CPUs minus two or the free memory allows)
    free = _free_mb()
    extra = min(MAX_WORKERS, max(1, (os.cpu_count() or 2) - 2), int(free // WORKER_MB)) if free > 0 else base
    return max(base, extra)


def _encoder_args(codec: str) -> List[str]:
    if codec == "ffv1":
        return ["-c:v", "ffv1", "-pix_fmt", "yuv420p"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(CRF), "-g", str(GOP), "-keyint_min", str(GOP), "-sc_threshold", "0",
            "-video_track_timescale", "12800", "-pix_fmt", "yuv420p"]


def _render_piece(piece: Piece, layers: Sequence[Layer], out_path: Path, codec: str, cards: Dict[str, Callable],
                  cancel: Callable[[], bool], errors: List[str], procs: "set[subprocess.Popen]", procs_lock: threading.Lock,
                  stats: Dict[str, float]) -> None:
    have = clip_duration(piece.path)
    if have and piece.seek > have - 0.1:           # a seek past the clip's end would decode nothing: hold the clip's last frame instead
        piece = dataclasses.replace(piece, seek=max(0.0, have - 0.1))
    if _dissolving(piece) and not os.path.isfile(piece.prev_path):
        piece = dataclasses.replace(piece, dissolve=0.0)      # the previous clip vanished: a hard cut, never a failed render
    spans = _spans_local(piece, layers)
    active_all = [ly for ly in layers if ly.end > piece.start and ly.start < piece.end]
    hd = _is_hd(active_all, cards)             # a piece with a full-size card is piped at the film's size; the others stay at W x H (faster)
    cw, ch = (OW, OH) if hd else (W, H)
    graph = piece_graph(piece, spans, hd) if hd else piece_graph(piece, spans)
    script = out_path.with_suffix(".graph.txt")
    script.write_text(graph, encoding="utf-8")
    d = piece.frames / FPS
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for _ in range(1 + len(spans)):
        cmd += ["-ss", f"{piece.seek:.3f}", "-t", f"{d + 0.5:.3f}", "-i", piece.path]
    if _dissolving(piece):
        pseek = piece.prev_seek
        phave = clip_duration(piece.prev_path)
        if phave and pseek > phave - 0.1:
            pseek = max(0.0, phave - 0.1)
        cmd += ["-ss", f"{pseek:.3f}", "-t", f"{piece.dissolve + 0.5:.3f}", "-i", piece.prev_path]
    cmd += ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{cw}x{ch}", "-r", str(FPS), "-i", "-", filter_script_option(), str(script),
            "-map", "[out]", "-an"] + _encoder_args(codec) + ["-frames:v", str(piece.frames), str(out_path)]
    blank = bytes(cw * ch * 4)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    tail = StderrTail(proc)                    # read while frames are written: a full stderr pipe would stall ffmpeg and this writer
    with procs_lock:
        procs.add(proc)
    prev_img_sig: Optional[bytes] = None
    prev_bytes: Optional[bytes] = None
    reused = 0

    def on_error(ly: Layer, exc: Exception) -> None:
        msg = f"card '{ly.kind}' failed at piece {piece.index}: {exc}"
        if msg not in errors:
            errors.append(msg)
            log.warning(msg)

    def frame_bytes(f: int) -> Tuple[bytes, Tuple[int, ...]]:
        t = f / FPS
        active = [ly for ly in active_all if ly.start <= t < ly.end]
        ids = tuple(id(ly) for ly in active)
        if not active:
            return blank, ids
        return _compose(t, active, cards, on_error, hd).tobytes(), ids

    try:
        assert proc.stdin is not None
        f = piece.f0
        still = 0                              # how many frames in a row came out identical (the picture has stopped moving)
        prev_ids: Optional[Tuple[int, ...]] = None
        while f < piece.f1:
            if cancel():
                raise RenderCancelled()
            # 2026-11-12 speed pass: once the picture holds still, draw only every HOLD_STEP-th frame; the frames between are the same
            # bytes when the drawn one is identical and the same layers are on screen throughout (else they are each drawn: exact output)
            if still >= 2 and prev_bytes is not None and f + HOLD_STEP - 1 < piece.f1:
                tgt = f + HOLD_STEP - 1
                ids_ok = all(tuple(id(ly) for ly in active_all if ly.start <= g / FPS < ly.end) == prev_ids for g in range(f, tgt + 1))
                if ids_ok:
                    data, _ids = frame_bytes(tgt)
                    if data == prev_bytes:
                        for _ in range(HOLD_STEP):
                            proc.stdin.write(prev_bytes)
                        reused += HOLD_STEP - 1
                        f = tgt + 1
                        continue
            data, ids = frame_bytes(f)
            still = still + 1 if (prev_bytes is not None and data == prev_bytes and ids == prev_ids) else 0
            prev_bytes, prev_ids = data, ids
            proc.stdin.write(data)
            f += 1
        proc.stdin.close()
        try: rc = proc.wait(timeout=900)
        except subprocess.TimeoutExpired: raise RenderError(f"ffmpeg timed out on piece {piece.index}")   # the BaseException handler below kills it
        err = tail.text()
    except (BrokenPipeError, ConnectionResetError):
        try: rc = proc.wait(timeout=60)
        except subprocess.TimeoutExpired: proc.kill(); rc = -9
        raise RenderError(f"ffmpeg stopped early on piece {piece.index} (rc {rc}): {tail.text()[-600:]}")
    except RenderCancelled:
        _kill(proc)
        raise
    except BaseException:
        _kill(proc)
        raise
    finally:
        with procs_lock:
            procs.discard(proc)
        script.unlink(missing_ok=True)
    stats["reused_frames"] = stats.get("reused_frames", 0) + reused
    if rc != 0:
        raise RenderError(f"ffmpeg failed on piece {piece.index} (rc {rc}): {err[-600:]}")
    if not out_path.is_file() or out_path.stat().st_size == 0:
        raise RenderError(f"ffmpeg wrote nothing for piece {piece.index}")
    got = _probe_duration(out_path)
    if got and abs(got - piece.frames / FPS) > 1.5 / FPS:
        raise RenderError(f"piece {piece.index} has {got:.3f}s, expected {piece.frames / FPS:.3f}s (source clip too short or unreadable?)")


# ---- one process per piece (2026-11-12 owner: "make it ultra fast") ------------------------------------------------------------------
PROCESS_DRAW = os.environ.get("VIDEOGEN_WAR_PROCESS_DRAW", "1") != "0"


def _process_draw_ok() -> bool:
    """Pieces are drawn in separate Python processes (every core draws) unless switched off, running frozen (the packaged app has no
    `python -m`), or this process has replaced the renderer's own functions (a test patch a worker process could not see): then the
    threads draw as before."""
    g = globals()
    patched = g.get("_render_piece") is not _ORIGINALS.get("_render_piece") or g.get("piece_graph") is not _ORIGINALS.get("piece_graph")
    return PROCESS_DRAW and not patched and not getattr(sys, "frozen", False) and bool(sys.executable)


def _render_piece_any(piece: Piece, layers: Sequence[Layer], out_path: Path, codec: str, cards: Dict[str, Callable],
                      cancel: Callable[[], bool], errors: List[str], procs: "set[subprocess.Popen]", procs_lock: threading.Lock,
                      stats: Dict[str, float]) -> None:
    """_render_piece, drawn in its own process (same function there, so the same frames); falls back to this thread if a process cannot start."""
    if not _process_draw_ok():
        return _render_piece(piece, layers, out_path, codec, cards, cancel, errors, procs, procs_lock, stats)
    import pickle

    near = [ly for ly in layers if ly.end > piece.start - 2.0 and ly.start < piece.end + 2.0]
    job = out_path.with_suffix(".job.pkl")
    flag = out_path.with_suffix(".cancel")
    res_path = job.with_suffix(".result.json")
    try:
        job.write_bytes(pickle.dumps({"piece": piece, "layers": near, "out": str(out_path), "codec": codec, "cancel_flag": str(flag),
                                      "cards": cards}))
    except Exception as exc:  # noqa: BLE001 - a layer that cannot be pickled: draw here
        log.warning("piece %d drawn in-thread (job not picklable: %s)", piece.index, exc)
        return _render_piece(piece, layers, out_path, codec, cards, cancel, errors, procs, procs_lock, stats)
    root = str(Path(__file__).resolve().parents[2])
    env = dict(os.environ, PYTHONPATH=root + (os.pathsep + os.environ["PYTHONPATH"] if os.environ.get("PYTHONPATH") else ""))
    proc = subprocess.Popen([sys.executable, "-m", "cinematic_explainer.war.segment_worker", str(job)], cwd=root, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    with procs_lock:
        procs.add(proc)
    try:
        while True:
            try:
                proc.wait(timeout=0.05)
                break
            except subprocess.TimeoutExpired:
                if cancel():
                    flag.touch()
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        _kill(proc)
                    raise RenderCancelled()
        err = proc.stderr.read().decode("utf-8", "replace") if proc.stderr else ""
        try:
            res = json.loads(res_path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            res = {"ok": False, "kind": "crash", "msg": err[-1500:] or f"worker exited with {proc.returncode}"}
    finally:
        with procs_lock:
            procs.discard(proc)
        for f in (job, res_path, flag):
            f.unlink(missing_ok=True)
    for e in res.get("errors") or []:
        if e not in errors:
            errors.append(e)
    for k, v in (res.get("stats") or {}).items():
        stats[k] = stats.get(k, 0) + v
    if res.get("ok"):
        return None
    if res.get("kind") == "cancelled":
        raise RenderCancelled()
    if res.get("kind") == "render":
        raise RenderError(str(res.get("msg") or "piece failed"))
    log.warning("piece %d worker failed (%s); drawing it in-thread", piece.index, str(res.get("msg"))[-300:])
    return _render_piece(piece, layers, out_path, codec, cards, cancel, errors, procs, procs_lock, stats)


@lru_cache(maxsize=1)
def ffmpeg_version() -> str:
    try:
        out = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True, timeout=20).stdout
        return (out.splitlines() or ["ffmpeg (unknown)"])[0][:120]
    except (OSError, subprocess.SubprocessError):
        return "ffmpeg (unknown)"


CHECK_W, CHECK_H = 160, 90  # the frame is compared at this size
CHECK_ALPHA = 230          # only the card's solid pixels are checked: soft edges and glass panels depend on what is under them
CHECK_CONTRAST = 40.0      # ... and of those only the ones that stand out from the card's own body (its words, figures and rules), so a dark
                           # card over a dimmed clip is still told apart from the dimmed clip alone
CHECK_MIN_PX = 12          # a card needs this many such pixels to be checked at all (a badge or a thin rule is not)
CHECK_MAX_DIFF = 45.0      # mean RGB difference over those pixels above which the card is called missing (encode noise is about 3-10)


def _check_times(piece: Piece, layers: Sequence[Layer]) -> List[float]:
    """At most two global times inside the piece where a card is fully in (the middle of each of the two longest card stretches)."""
    spans = []
    for ly in layers:
        a, b = max(ly.start, piece.start), min(ly.end, piece.end)
        if b - a >= 0.6:
            spans.append((b - a, a, b))
    spans.sort(reverse=True)
    out = []
    for _, a, b in spans[:2]:
        t = round(((a + b) / 2) * FPS) / FPS
        if piece.f0 <= int(round(t * FPS)) < piece.f1 and t not in out:
            out.append(t)
    return out


def _frame_small(path: Path, index: int) -> Optional[Any]:
    import numpy as np

    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"select=eq(n\\,{index}),scale={CHECK_W}:{CHECK_H}:flags=area", "-frames:v", "1",
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, timeout=120)
    if len(r.stdout) != CHECK_W * CHECK_H * 3:
        return None
    return np.frombuffer(r.stdout, np.uint8).reshape(CHECK_H, CHECK_W, 3).astype(np.float32)


def verify_cards(piece: Piece, layers: Sequence[Layer], out_path: Path, cards: Dict[str, Callable]) -> List[str]:
    """Card kinds missing from the encoded piece: one frame per long card stretch is compared with the card that was sent, on the card's
    solid pixels only. Empty when everything is there or nothing can be checked."""
    import numpy as np
    from PIL import Image

    missing: List[str] = []
    for t in _check_times(piece, layers):
        active = [ly for ly in layers if ly.start <= t < ly.end]
        if not active:
            continue
        img = _compose(t, active, cards, lambda ly, exc: None)
        small = np.asarray(img.resize((CHECK_W, CHECK_H), Image.BOX), dtype=np.float32)
        solid = small[..., 3] >= CHECK_ALPHA
        if int(solid.sum()) < CHECK_MIN_PX:
            continue
        lum = small[..., :3].mean(axis=2)
        mask = solid & (np.abs(lum - float(np.median(lum[solid]))) > CHECK_CONTRAST)
        if int(mask.sum()) < CHECK_MIN_PX:
            continue
        got = _frame_small(out_path, int(round(t * FPS)) - piece.f0)
        if got is None:
            continue
        diff = float(np.abs(got[mask] - small[..., :3][mask]).mean())
        if diff > CHECK_MAX_DIFF:
            missing += [ly.kind for ly in active if ly.kind not in missing]
    return missing


def bake_cards(piece: Piece, layers: Sequence[Layer], out_path: Path, codec: str, cards: Dict[str, Callable],
               cancel: Callable[[], bool], errors: List[str], procs: "set[subprocess.Popen]", procs_lock: threading.Lock,
               stats: Dict[str, float]) -> None:
    """The piece again without ffmpeg's card overlay: its picture alone (clip, grade, dims), decoded, the cards painted on in Python and
    encoded. Slower, so only used when verify_cards finds a card missing."""
    from PIL import Image

    bg = out_path.with_name(out_path.stem + ".bg" + out_path.suffix)
    bg_layers = [dataclasses.replace(ly, kind="__no_card__") for ly in layers]      # same dim plates, no card frames
    _render_piece(piece, bg_layers, bg, codec, {}, cancel, errors, procs, procs_lock, stats)
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(bg), "-vf", "scale=in_color_matrix=bt709:in_range=tv", "-f", "rawvideo",
                            "-pix_fmt", "rgba", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{OW}x{OH}", "-r", str(FPS), "-i", "-",
                            "-vf", f"scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,{TAG}", "-an"] + _encoder_args(codec)
                           + ["-frames:v", str(piece.frames), str(out_path)], stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    tail = StderrTail(enc)
    with procs_lock:
        procs.update((dec, enc))
    try:
        assert dec.stdout is not None and enc.stdin is not None
        n = OW * OH * 4
        last = None
        for f in range(piece.f0, piece.f1):
            if cancel():
                raise RenderCancelled()
            raw = dec.stdout.read(n)
            if len(raw) == n:
                last = raw
            elif last is None:
                raise RenderError(f"piece {piece.index}: its picture could not be decoded to paint the cards on")
            frame = Image.frombytes("RGBA", (OW, OH), last)
            t = f / FPS
            active = [ly for ly in layers if ly.start <= t < ly.end]
            if active:
                over = _compose(t, active, cards, lambda ly, exc: None, _is_hd(active, cards))
                if over.size != frame.size:
                    over = over.resize(frame.size, Image.LANCZOS)
                frame = Image.alpha_composite(frame, over)
            try:
                enc.stdin.write(frame.tobytes())
            except (BrokenPipeError, ConnectionResetError):
                try: enc.wait(timeout=30)
                except subprocess.TimeoutExpired: pass
                raise RenderError(f"painting the cards on piece {piece.index}: ffmpeg stopped (rc {enc.returncode}): {tail.text()[-400:]}")
        enc.stdin.close()
        rc = enc.wait(timeout=900)
        err = tail.text()
        if rc != 0:
            raise RenderError(f"painting the cards on piece {piece.index} failed: {err[-400:]}")
    except BaseException:
        _kill(enc)
        raise
    finally:
        _kill(dec)
        with procs_lock:
            procs.discard(dec)
            procs.discard(enc)
        bg.unlink(missing_ok=True)


def _kill(proc: subprocess.Popen) -> None:
    try:
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=10)
    except Exception:
        pass


def _concat_path_text(p: Path) -> str:
    """Absolute, forward slashes, quote-escaped: what the app's ffmpeg_concat_path_text does (copied so video_generator is not imported)."""
    text = Path(p).resolve().as_posix()
    return text.replace("\\", "\\\\").replace("'", r"'\''")


def _join(parts: Sequence[Path], out_path: Path, audio: Optional[str] = None, duration: Optional[float] = None) -> None:
    """Pieces joined with the concat demuxer (video copied). With `audio`, the sound is attached in the same pass (AAC, padded or cut to
    `duration`): one write of the film, never a silent copy plus a muxed copy (_mux_audio's settings)."""
    lst = out_path.with_suffix(".list.txt")
    lst.write_text("".join(f"file '{_concat_path_text(p)}'\n" for p in parts), encoding="utf-8")
    if audio:
        cmd = ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0",
               "-c:v", "copy", "-af", "apad", "-c:a", "aac", "-b:a", "192k"] + (["-t", f"{float(duration):.4f}"] if duration else []) + \
              ["-movflags", "+faststart", str(out_path)]
    else:
        cmd = ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out_path)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=900 if not audio else 1800)
    except subprocess.TimeoutExpired:
        lst.unlink(missing_ok=True); raise RenderError("join timed out")
    lst.unlink(missing_ok=True)
    if r.returncode != 0:
        raise RenderError(f"join failed: {r.stderr[-600:]}")


def _mux_audio(video: Path, audio: str, out_path: Path, duration: float) -> None:
    """Attach the voiceover/music once: video stream copied, audio AAC, padded or cut to the exact video length."""
    try:
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-i", audio, "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                            "-af", "apad", "-c:a", "aac", "-b:a", "192k", "-t", f"{duration:.4f}", "-movflags", "+faststart", str(out_path)],
                           capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired:
        raise RenderError("audio mux timed out")
    if r.returncode != 0:
        raise RenderError(f"audio mux failed: {r.stderr[-600:]}")


class _Heartbeat:
    """Says `msg (N s)` every `every` seconds while a long ffmpeg step runs, so the last stage never sits silent at 100%."""

    def __init__(self, say: Callable[[str], None], msg: str, every: float = 15.0):
        self._say, self._msg, self._every = say, msg, every
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._run, name="war-join-heartbeat", daemon=True)

    def _run(self) -> None:
        t0 = time.time()
        while not self._stop.wait(self._every):
            self._say(f"{self._msg} ({int(time.time() - t0)} s)")

    def __enter__(self) -> "_Heartbeat":
        self._say(self._msg)
        self._t.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        self._stop.set()


def _joined_problems(part: Path, duration: float, total_frames: int, audio: Optional[str]) -> Tuple[List[str], bool]:
    """What is wrong with a joined film (empty list: nothing), and whether the problems are small enough to keep the film (within half a
    second of the plan, sound within 0.1 s of the picture and starting with it)."""
    got = _probe_duration(part)
    frames_out, v_dur, a_dur, v_start, a_start = _probe_sync(part)
    probs: List[str] = []
    if got and abs(got - duration) > 2.5 / FPS:
        probs.append(f"output duration {got:.3f}s differs from the plan {duration:.3f}s")
    if frames_out and frames_out != total_frames:
        probs.append(f"output has {frames_out} frames, the plan has {total_frames}")
    if audio and not a_dur:
        probs.append("the joined film has no sound")
    elif audio and (abs(a_dur - v_dur) > 1.0 / FPS or abs(v_start) > 1e-3 or abs(a_start) > 1e-3):
        probs.append(f"audio and video are out of step: video {v_dur:.3f}s from {v_start:.3f}, audio {a_dur:.3f}s from {a_start:.3f}")
    small = bool(part.is_file() and part.stat().st_size > 0 and (got or v_dur)
                 and abs((got or v_dur) - duration) <= 0.5 and (not frames_out or abs(frames_out - total_frames) <= FPS / 2)
                 and (not audio or (a_dur and abs(a_dur - v_dur) <= 0.1 and abs(a_start - v_start) <= 0.05)))
    return probs, small


def finish_film(outs: Sequence[Path], part: Path, duration: float, total_frames: int, audio_path: Optional[str] = None,
                audio_fallback: Optional[str] = None, say: Callable[[str], None] = lambda m: None) -> Dict[str, Any]:
    """Join the rendered pieces into `part` with the sound and check it. Tries, in order: the mixed sound in one pass, the plain voiceover
    in one pass, then picture joined first and the sound attached in a second pass. The first attempt that passes every check wins; if
    none does, the best one that is only slightly off (_joined_problems' `small`) is kept with a warning. Otherwise JoinError, carrying
    each attempt's own ffmpeg error. Returns {audio, attempt, warnings}."""
    n = len(outs)
    attempts: List[Tuple[str, Optional[str], bool]] = [("mixed sound", audio_path, False)] if audio_path else [("no sound", None, False)]
    if audio_fallback and audio_fallback != audio_path:
        attempts.append(("plain voiceover", audio_fallback, False))
    if audio_path or audio_fallback:
        attempts.append(("picture first, sound attached after", audio_fallback or audio_path, True))
    failures: List[str] = []
    kept: Optional[Tuple[str, Optional[str], List[str]]] = None
    for label, audio, two_pass in attempts:
        try:
            with _Heartbeat(say, f"joining {n} pieces ({label})"):
                if two_pass:
                    silent = part.with_name(part.stem + ".video" + part.suffix)
                    try:
                        _join(outs, silent)
                        _mux_audio(silent, str(audio), part, duration)
                    finally:
                        silent.unlink(missing_ok=True)
                else:
                    _join(outs, part, audio=audio, duration=duration)
        except (RenderError, OSError, subprocess.SubprocessError) as exc:
            failures.append(f"{label}: {str(exc)[-400:]}")
            log.warning("join (%s) failed: %s", label, str(exc)[-400:])
            continue
        say(f"checking the joined film ({label})")
        probs, small = _joined_problems(part, duration, total_frames, audio)
        if not probs:
            return {"audio": audio, "attempt": label, "warnings": [f"{f} (then fixed)" for f in failures]}
        failures.append(f"{label}: {'; '.join(probs)}")
        log.warning("joined film (%s) failed its check: %s", label, "; ".join(probs))
        if small and kept is None:
            kept = (label, audio, probs)
            keep_copy = part.with_name(part.stem + ".kept" + part.suffix)
            os.replace(part, keep_copy)
    if kept is not None:
        os.replace(part.with_name(part.stem + ".kept" + part.suffix), part)
        log.warning("keeping the joined film (%s) although: %s", kept[0], "; ".join(kept[2]))
        return {"audio": kept[1], "attempt": kept[0], "warnings": failures}
    raise JoinError(f"all {n} pieces rendered, but joining them failed: " + " | ".join(failures))


def _probe_duration(path: Path) -> float:
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=duration", "-of", "csv=p=0", str(path)],
                           capture_output=True, text=True, timeout=60)
        return float(r.stdout.strip())
    except Exception:
        return 0.0


def _probe_sync(path: Path) -> Tuple[int, float, float, float, float]:
    """(video packets, video duration, audio duration, video start, audio start); zeros when a stream or the probe is missing."""
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-show_entries", "stream=codec_type,start_time,duration,nb_read_packets",
                            "-of", "json", str(path)], capture_output=True, text=True, timeout=120)
        streams = json.loads(r.stdout).get("streams", [])
    except Exception:
        return 0, 0.0, 0.0, 0.0, 0.0
    v = next((x for x in streams if x.get("codec_type") == "video"), {})
    a = next((x for x in streams if x.get("codec_type") == "audio"), {})
    f = lambda d, k: float(d.get(k) or 0.0)
    return int(v.get("nb_read_packets") or 0), f(v, "duration"), f(a, "duration"), f(v, "start_time"), f(a, "start_time")


@lru_cache(maxsize=512)
def _video_probe(path: str, size: int, mtime: float) -> bool:
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_type,width", "-of", "csv=p=0", path],
                           capture_output=True, text=True, timeout=30)
        return "video" in r.stdout and r.returncode == 0
    except Exception:
        return True                      # ffprobe missing or stuck: never drop footage on a probe failure


def has_video(path: str) -> bool:
    """The file has a real video stream (an MP4 shell of a few hundred bytes has none and stops a render)."""
    try:
        st = os.stat(path)
    except OSError:
        return False
    if st.st_size < 4096:
        return False
    return _video_probe(path, st.st_size, st.st_mtime)


def is_empty_container(path: str) -> bool:
    """A readable media file that holds no video stream (the empty MP4 shell a cut past the source's end leaves). An unreadable file is
    not judged here (the render-time check handles it)."""
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", path], capture_output=True,
                           text=True, timeout=30)
    except Exception:
        return False
    return r.returncode == 0 and "video" not in r.stdout


def swap_pictureless(shots: Sequence[Shot], backdrop: Optional[str]) -> List[Shot]:
    """Shots whose clip has no picture play the backdrop instead (their graphics stay), so one empty download never stops the render."""
    if not backdrop or not os.path.isfile(backdrop):
        return list(shots)
    out = []
    for s in shots:
        if s.path and os.path.isfile(s.path) and not has_video(s.path):
            log.warning("clip %s has no picture: the backdrop plays there", Path(s.path).name)
            out.append(dataclasses.replace(s, path=backdrop, seek=s.start % 20.0, treat=None, dissolve_in=0.0))
        else:
            out.append(s)
    return out


def validate_inputs(shots: Sequence[Shot]) -> None:
    for s in shots:
        if not s.path or not Path(s.path).is_file():
            raise MissingInput(f"footage file not found: {s.path!r}")
        have = clip_duration(s.path)
        if have and s.seek + (s.end - s.start) > have + 0.05:
            # the shot is longer than its clip: the last frame is held (exact duration kept); the planner should pick a longer clip
            log.warning("clip %s is %.1fs but the shot needs %.1fs from %.1fs: last frame held", Path(s.path).name, have, s.end - s.start, s.seek)


def render_segmented(shots: Sequence[Shot], layers: Sequence[Layer], out_path: str, *, audio_path: Optional[str] = None,
                     state_dir: Optional[str] = None, cancel_check: Optional[Callable[[], bool]] = None,
                     progress_cb: Optional[Callable[[float, str], None]] = None, workers: Optional[int] = None, codec: str = "x264",
                     temp_dir: Optional[str] = None, audio_fallback: Optional[str] = None, backdrop_path: Optional[str] = None,
                     check_cards: bool = True) -> Dict[str, Any]:
    """Render shots + layers to out_path. Raises RenderCancelled / MissingInput / RenderError. Never leaves a temp folder behind.
    audio_fallback: the plain voiceover, used when the mixed sound (audio_path) fails a check. backdrop_path: the plate a piece falls back to."""
    t_start = time.time()
    cancel = cancel_check or (lambda: False)
    shots = swap_pictureless(shots, backdrop_path)
    validate_inputs(shots)
    pieces = plan_pieces(shots, layers)
    if not pieces:
        raise RenderError("nothing to render: no shots with a duration")
    total_frames = pieces[-1].f1 - pieces[0].f0
    cards = all_cards()
    consts = _constants_hash()
    n_workers = min(_workers(workers), len(pieces))
    cache = None
    if state_dir:
        try:
            from render_cache import RenderCache

            cache = RenderCache(Path(state_dir) / "ce_segments")
        except Exception as exc:
            log.warning("segment cache unavailable: %s", exc)
    work = Path(tempfile.mkdtemp(prefix="ce_war_", dir=temp_dir))
    errors: List[str] = []
    stats: Dict[str, float] = {}
    procs: "set[subprocess.Popen]" = set()
    procs_lock = threading.Lock()
    hits = misses = 0
    retried: List[int] = []
    baked: List[Dict[str, Any]] = []
    done = [0]
    lock = threading.Lock()
    ext = "mkv" if codec == "ffv1" else "mp4"
    outs = [work / f"seg_{p.index:05d}.{ext}" for p in pieces]

    def one(p: Piece) -> None:
        nonlocal hits, misses
        if cancel():
            raise RenderCancelled()
        out = outs[p.index]
        spans = _spans_local(p, layers)
        key = segment_key(p, layers, spans, codec, consts) if cache else ""
        skey = f"ce_{p.f0}"
        if cache:
            hit = cache.get(skey, key)
            if hit is not None and cache.reuse(hit, out):
                with lock:
                    hits += 1
                    done[0] += p.frames
                _progress()
                return
        try:
            _render_piece_any(p, layers, out, codec, cards, cancel, errors, procs, procs_lock, stats)
        except RenderCancelled:
            raise
        except RenderError as exc:                  # one awkward clip never costs the whole film its graphics: simpler, then the backdrop
            simple = dataclasses.replace(p, treat=None, dissolve=0.0)
            log.warning("piece %d failed (%s); retrying as a plain cut", p.index, str(exc)[-200:])
            try:
                _render_piece_any(simple, layers, out, codec, cards, cancel, errors, procs, procs_lock, stats)
            except RenderError as exc2:
                plate = backdrop_path or ""
                if not plate or not os.path.isfile(plate):
                    raise
                log.warning("piece %d failed again (%s); its graphics play over the backdrop", p.index, str(exc2)[-200:])
                _render_piece_any(dataclasses.replace(simple, path=plate, seek=(p.f0 / FPS) % 20.0), layers, out, codec, cards, cancel, errors,
                              procs, procs_lock, stats)
            with lock:
                retried.append(p.index)
        lost = verify_cards(p, layers, out, cards) if check_cards else []
        if lost:                                    # ffmpeg dropped the card layer without an error: paint the cards on in Python instead
            log.warning("piece %d came out without its card(s) %s (%s); painting them on directly", p.index, ", ".join(lost), ffmpeg_version())
            bake_cards(p, layers, out, codec, cards, cancel, errors, procs, procs_lock, stats)
            still = verify_cards(p, layers, out, cards)
            with lock:
                baked.append({"piece": p.index, "start": round(p.start, 2), "cards": lost, "fixed": not still})
        if cache:
            cache.put(skey, key, out)
        with lock:
            misses += 1
            done[0] += p.frames
        _progress()

    def _progress() -> None:
        if progress_cb:
            try:
                progress_cb(min(1.0, done[0] / total_frames), f"segments {sum(1 for o in outs if o.exists())}/{len(outs)}")
            except Exception:
                pass

    result: Dict[str, Any] = {}
    try:
        with cf.ThreadPoolExecutor(max_workers=n_workers) as ex:
            futs = [ex.submit(one, p) for p in pieces]
            try:
                for f in cf.as_completed(futs):
                    f.result(timeout=60)   # as_completed only yields finished futures
            except BaseException:
                for f in futs:
                    f.cancel()
                with procs_lock:
                    for pr in list(procs):
                        _kill(pr)
                raise
        duration = total_frames / FPS
        final = Path(out_path)
        final.parent.mkdir(parents=True, exist_ok=True)
        part = final.with_name(final.stem + ".part" + final.suffix)
        # 2026-11-12 (27.7-min Novorossiysk render: 'No space left on device' at the last step): the pieces are joined and the sound
        # attached in ONE ffmpeg pass straight into the final file, so the film is never on disk twice (joined copy + muxed copy).
        # 2026-12-09 (16:48, 312 scenes, failed twice after 218/218): the join reports while it runs, tries the safer ways before giving
        # up, and a failure here says ffmpeg's own words instead of handing the whole film to the single-pass fallback.

        def say(msg: str) -> None:
            log.warning("%s", msg)
            if progress_cb:
                try:
                    progress_cb(1.0, msg)
                except Exception:
                    pass

        joined = finish_film(outs, part, duration, total_frames, audio_path=audio_path, audio_fallback=audio_fallback, say=say)
        audio_path = joined["audio"]
        os.replace(part, final)
        result = {"ok": True, "out": str(final), "frames": total_frames, "duration_s": duration, "segments": len(pieces),
                  "cache_hits": hits, "cache_misses": misses, "workers": n_workers, "reused_frames": int(stats.get("reused_frames", 0)),
                  "card_errors": list(errors), "fallback": False, "seconds": time.time() - t_start, "retried_pieces": sorted(retried),
                  "cards_repainted": sorted(baked, key=lambda b: b["piece"]), "join": joined["attempt"], "join_warnings": joined["warnings"]}
        if baked:
            result["ffmpeg"] = ffmpeg_version()
    finally:
        shutil.rmtree(work, ignore_errors=True)
        for suf in (".part", ".part.kept", ".part.video"):
            try:
                Path(out_path).with_name(Path(out_path).stem + suf + Path(out_path).suffix).unlink(missing_ok=True)
            except OSError:
                pass
    return result


PHASE1_MAX_SHOTS = 60           # the single-pass fallback opens every shot's clip at once in one ffmpeg
PHASE1_MAX_SECONDS = 600.0


def render_with_fallback(shots: Sequence[Shot], layers: Sequence[Layer], out_path: str, **kw: Any) -> Dict[str, Any]:
    """Segmented render; if it fails for a reason other than cancel or missing footage, the Phase 1 single-graph renderer is used with the
    layers it can draw (its card kinds), and the result says so. Memory-heavy on long videos: that is why it is only the fallback."""
    shots = swap_pictureless(shots, kw.get("backdrop_path"))          # an empty download stops neither renderer
    try:
        return render_segmented(shots, layers, out_path, **kw)
    except (RenderCancelled, MissingInput, JoinError):
        raise
    except Exception as exc:
        reason = f"{type(exc).__name__}: {str(exc)[-400:]}"
        if len(shots) > PHASE1_MAX_SHOTS or (shots and shots[-1].end > PHASE1_MAX_SECONDS):
            # one ffmpeg with an input per shot: a long film runs it out of memory/handles and it dies with a bare BrokenPipeError
            raise RenderError(f"segmented render failed ({reason}); the single-pass fallback is not tried on a film of {len(shots)} shots / "
                              f"{shots[-1].end / 60:.1f} min") from exc
        log.error("segmented render failed (%s); falling back to the Phase 1 renderer", reason)
        pcb = kw.get("progress_cb")
        if pcb:
            try:
                pcb(0.0, f"main renderer failed ({reason[-200:]}); trying the single-pass renderer")
            except Exception:
                pass
        from ..render import render as phase1_render

        table = all_cards()                          # the War cards too: a fallback film keeps its graphics
        usable = [ly for ly in layers if ly.kind in table]
        skipped = len(layers) - len(usable)
        t0 = time.time()
        audio = kw.get("audio_fallback") or kw.get("audio_path")
        silent = out_path + ".silent.mp4" if audio else out_path
        stats = phase1_render(list(shots), usable, silent, card_table=table, progress_cb=pcb)
        if audio:                                    # the narration is attached here too (the Phase 1 renderer writes picture only)
            try:
                _mux_audio(Path(silent), str(audio), Path(out_path), shots[-1].end)
            finally:
                try:
                    os.remove(silent)
                except OSError:
                    pass
        return {"ok": True, "out": out_path, "frames": stats.get("frames"), "fallback": True, "fallback_reason": str(exc)[-300:],
                "skipped_layers": skipped, "seconds": time.time() - t0}


_ORIGINALS = {"_render_piece": _render_piece, "piece_graph": piece_graph}     # the functions as defined here (see _process_draw_ok)
