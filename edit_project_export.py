"""Silent edit_project/ package export after a successful Studio render.

Production-safe: never raises into the render pipeline; no UI. See
docs/edit_project_format_v1.md. Consumed by the separate Semantic Cut app.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

FORMAT_ID = "syt.edit_project"
FORMAT_VERSION = 1

_TRACK_TYPE = {
    "VIDEO_1": "video",
    "VIDEO_2": "overlay",
    "IMAGE": "image",
    "TEXT": "text",
    "GRAPHICS": "graphics",
    "VOICEOVER": "voiceover",
    "MUSIC": "music",
    "AMBIENCE": "ambience",
    "SFX": "sfx",
}

_DEFAULT_TRACKS: List[Dict[str, Any]] = [
    {"id": "t_video", "type": "video", "name": "Video", "locked": False, "muted": False, "solo": False},
    {"id": "t_overlay", "type": "overlay", "name": "Overlay", "locked": False, "muted": False, "solo": False},
    {"id": "t_image", "type": "image", "name": "Image", "locked": False, "muted": False, "solo": False},
    {"id": "t_text", "type": "text", "name": "Text", "locked": False, "muted": False, "solo": False},
    {"id": "t_graphics", "type": "graphics", "name": "Graphics", "locked": False, "muted": False, "solo": False},
    {"id": "t_voiceover", "type": "voiceover", "name": "Voiceover", "locked": True, "muted": False, "solo": False},
    {"id": "t_music", "type": "music", "name": "Music", "locked": False, "muted": False, "solo": False},
    {"id": "t_ambience", "type": "ambience", "name": "Ambience", "locked": False, "muted": False, "solo": False},
    {"id": "t_sfx", "type": "sfx", "name": "SFX", "locked": False, "muted": False, "solo": False},
]

_TRACK_ID_FOR_TYPE = {t["type"]: t["id"] for t in _DEFAULT_TRACKS}

_VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}
_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".gif"}


def export_enabled(settings: Optional[dict] = None) -> bool:
    env = (os.environ.get("SYT_EXPORT_EDIT_PROJECT") or "").strip().lower()
    if env in ("0", "false", "no", "off"):
        return False
    if env in ("1", "true", "yes", "on"):
        return True
    if isinstance(settings, dict) and "export_edit_project" in settings:
        return bool(settings.get("export_edit_project"))
    return True


def delete_edit_project(workspace) -> bool:
    """Remove edit_project/ if present. Safe no-op. Returns True if deleted."""
    try:
        root = Path(getattr(workspace, "edit_project_dir", None) or (Path(workspace.root) / "edit_project"))
        if root.is_dir():
            shutil.rmtree(root, ignore_errors=True)
            return not root.exists()
    except Exception:
        return False
    return False


def export_edit_project(
    *,
    workspace,
    aligned: Sequence[dict],
    audio_end: float,
    config: dict,
    editorial_plan: Any = None,
    transition_map: Optional[Dict[str, str]] = None,
    camera_map: Optional[Dict[str, str]] = None,
    edit_decision_map: Optional[Dict[str, Any]] = None,
    scene_text_fx: Optional[List[List[dict]]] = None,
    sfx_events: Optional[Sequence[dict]] = None,
    ambience_beds: Optional[Sequence[dict]] = None,
    voiceover_path: Optional[Path | str] = None,
    music_path: Optional[Path | str] = None,
    music_cues: Optional[Sequence[dict]] = None,
    warnings: Optional[Sequence[str]] = None,
    settings: Optional[dict] = None,
    log: Callable[[str], None] = print,
) -> bool:
    """Write `{workspace}/edit_project/`. Never raises. Returns True on success."""
    try:
        if not export_enabled(settings):
            log("[EDIT PROJECT] Skipped (disabled).")
            return False
        if workspace is None:
            log("[EDIT PROJECT] Skipped (no workspace).")
            return False
        return _export_unguarded(
            workspace=workspace,
            aligned=list(aligned or []),
            audio_end=float(audio_end or 0.0),
            config=dict(config or {}),
            editorial_plan=editorial_plan,
            transition_map=dict(transition_map or {}),
            camera_map=dict(camera_map or {}),
            edit_decision_map=dict(edit_decision_map or {}),
            scene_text_fx=scene_text_fx,
            sfx_events=list(sfx_events or []),
            ambience_beds=list(ambience_beds or []),
            voiceover_path=voiceover_path,
            music_path=music_path,
            music_cues=list(music_cues or []),
            warnings=list(warnings or []),
            log=log,
        )
    except Exception as exc:
        log(f"[EDIT PROJECT] Failed (render unaffected): {exc}")
        try:
            log(traceback.format_exc())
        except Exception:
            pass
        return False


def _export_unguarded(
    *,
    workspace,
    aligned: List[dict],
    audio_end: float,
    config: dict,
    editorial_plan: Any,
    transition_map: Dict[str, str],
    camera_map: Dict[str, str],
    edit_decision_map: Dict[str, Any],
    scene_text_fx: Optional[List[List[dict]]],
    sfx_events: List[dict],
    ambience_beds: List[dict],
    voiceover_path: Optional[Path | str],
    music_path: Optional[Path | str],
    music_cues: List[dict],
    warnings: List[str],
    log: Callable[[str], None],
) -> bool:
    out_root = Path(getattr(workspace, "edit_project_dir", None) or (Path(workspace.root) / "edit_project"))
    parent = out_root.parent
    parent.mkdir(parents=True, exist_ok=True)

    tmp = Path(tempfile.mkdtemp(prefix="edit_project_", dir=str(parent)))
    media_root = tmp / "media"
    for sub in ("vo", "video", "image", "audio"):
        (media_root / sub).mkdir(parents=True, exist_ok=True)

    media_records: List[dict] = []
    path_to_id: Dict[str, str] = {}
    counter = {"n": 0}

    def _add_media(src: Path, kind: str, role_hint: str = "") -> Optional[str]:
        try:
            src = Path(src).resolve()
        except OSError:
            return None
        if not src.is_file():
            return None
        key = str(src)
        if key in path_to_id:
            return path_to_id[key]
        counter["n"] += 1
        media_id = f"m_{kind[:2]}_{counter['n']:04d}"
        sub = {
            "voiceover": "vo",
            "video": "video",
            "image": "image",
            "music": "audio",
            "sfx": "audio",
            "ambience": "audio",
            "other": "audio",
        }.get(kind, "audio")
        dest_name = f"{media_id}{src.suffix.lower() or '.bin'}"
        dest = media_root / sub / dest_name
        shutil.copy2(src, dest)
        digest = _sha256_file(dest)
        media_records.append(
            {
                "media_id": media_id,
                "rel_path": f"{sub}/{dest_name}",
                "kind": kind,
                "original_name": src.name,
                "sha256": digest,
                "bytes": int(dest.stat().st_size),
                "duration": 0.0,
                "width": None,
                "height": None,
                "role_hint": str(role_hint or ""),
            }
        )
        path_to_id[key] = media_id
        return media_id

    import video_generator as vg

    images_dir = Path(config.get("images_dir") or getattr(workspace, "assets_dir", ".") )
    vo = Path(voiceover_path or config.get("audio_path") or "")
    vo_id = _add_media(vo, "voiceover", "narration") if vo else None

    music = Path(music_path) if music_path else None
    if music is None and config.get("bg_path"):
        music = Path(config["bg_path"])
    music_id = _add_media(music, "music", "bed") if music else None

    # Scene stills / clips
    scene_media: Dict[str, str] = {}
    for row in aligned:
        sn = str(row.get("scene_number") or "")
        img = vg.find_image_for_scene(images_dir, sn)
        if img is None:
            continue
        kind = "video" if vg.is_video_file(img) else "image"
        mid = _add_media(Path(img), kind, f"scene_{sn}")
        if mid:
            scene_media[sn] = mid
            # also key zero-padded
            try:
                scene_media[str(int(sn))] = mid
            except ValueError:
                pass

    # Edit-decision alternate sources
    for sn, dec in (edit_decision_map or {}).items():
        if not isinstance(dec, dict):
            continue
        for shot in dec.get("shots") or []:
            if not isinstance(shot, dict):
                continue
            sp = str(shot.get("source_path") or "").strip()
            if not sp:
                continue
            p = Path(sp)
            if not p.is_file():
                continue
            kind = "video" if vg.is_video_file(p) else "image"
            _add_media(p, kind, f"shot_{sn}")

    # SFX / ambience from mix lists
    try:
        from smart_editing import _resolve_sfx_file, sfx_library_root

        sfx_root = sfx_library_root()
    except Exception:
        _resolve_sfx_file = None  # type: ignore
        sfx_root = None

    def _resolve_audio_entry(entry: dict) -> Optional[Path]:
        if _resolve_sfx_file is not None:
            got = _resolve_sfx_file(entry, sfx_root)
            if got is not None:
                return got
        raw = str(entry.get("file") or "").strip()
        if not raw:
            return None
        p = Path(raw)
        return p if p.is_file() else None

    for ev in sfx_events:
        p = _resolve_audio_entry(ev)
        if p is not None:
            _add_media(p, "sfx", str(ev.get("sfx_id") or ev.get("category") or ""))

    for bed in ambience_beds:
        p = _resolve_audio_entry(bed)
        if p is not None:
            _add_media(p, "ambience", str(bed.get("profile") or bed.get("sfx_id") or ""))

    clips: List[dict] = []
    clip_n = 0

    def _new_clip_id() -> str:
        nonlocal clip_n
        clip_n += 1
        return f"c_{clip_n:04d}"

    # Voiceover spine
    if vo_id and audio_end > 0:
        clips.append(
            _clip(
                _new_clip_id(),
                _TRACK_ID_FOR_TYPE["voiceover"],
                0.0,
                float(audio_end),
                media_id=vo_id,
                metadata={"role": "voiceover"},
            )
        )

    # Music
    if music_id and audio_end > 0:
        vol_keys = _music_volume_keyframes(music_cues, audio_end)
        c = _clip(
            _new_clip_id(),
            _TRACK_ID_FOR_TYPE["music"],
            0.0,
            float(audio_end),
            media_id=music_id,
            metadata={"role": "music"},
        )
        if vol_keys:
            c["volume_keyframes"] = vol_keys
        clips.append(c)

    # Prefer editorial timeline events when present
    timeline_dict: dict = {}
    if editorial_plan is not None:
        if isinstance(editorial_plan, dict):
            raw_tl = editorial_plan.get("timeline")
        else:
            raw_tl = getattr(editorial_plan, "timeline", None)
        if isinstance(raw_tl, dict):
            timeline_dict = raw_tl
        elif hasattr(raw_tl, "to_dict"):
            try:
                timeline_dict = raw_tl.to_dict()
            except Exception:
                timeline_dict = {}

    events = [e for e in (timeline_dict.get("events") or []) if isinstance(e, dict)]
    zoom_amount = float(config.get("zoom_amount") or 0.10)
    zoom_on = bool(config.get("zoom", True))

    visual_from_timeline = False
    # Prefer mix-list SFX/ambience (what was actually heard) over timeline placeholders.
    skip_audio_tracks = bool(sfx_events or ambience_beds)
    for ev in events:
        track = str(ev.get("track") or "")
        ttype = _TRACK_TYPE.get(track)
        if ttype is None:
            continue
        if ttype in ("video", "overlay", "image"):
            visual_from_timeline = True
        # Skip VOICEOVER/MUSIC from timeline if we already added spine clips
        if ttype == "voiceover" and vo_id:
            continue
        if ttype == "music" and music_id:
            continue
        if skip_audio_tracks and ttype in ("sfx", "ambience"):
            continue
        start = float(ev.get("start") or 0.0)
        end = float(ev.get("end") or start)
        if end <= start:
            continue
        sn = str(ev.get("scene_number") or "")
        meta = ev.get("metadata") if isinstance(ev.get("metadata"), dict) else {}
        media_id = None
        src = str(ev.get("source") or meta.get("file") or "").strip()
        if src:
            sp = Path(src)
            if sp.is_file():
                kind = (
                    "sfx"
                    if ttype == "sfx"
                    else "ambience"
                    if ttype == "ambience"
                    else "music"
                    if ttype == "music"
                    else "voiceover"
                    if ttype == "voiceover"
                    else ("video" if sp.suffix.lower() in _VIDEO_EXTS else "image")
                )
                media_id = _add_media(sp, kind, sn or track)
        if media_id is None and sn:
            media_id = scene_media.get(sn) or scene_media.get(str(int(sn)) if sn.isdigit() else sn)

        cam = str((camera_map or {}).get(sn) or "").strip().lower().replace(" ", "_")
        motion = None
        if ttype in ("video", "image") and zoom_on and (cam or zoom_amount):
            # Studio still Ken-Burns static/hold — export the effective move so Cut Inspector matches preview.
            style = cam or "zoom_in"
            zoom_in = True
            if style in ("pull_out", "zoom_out"):
                zoom_in = False
            elif style in ("static", "hold", ""):
                try:
                    zoom_in = (int(sn) % 2 == 0) if str(sn).isdigit() else (sum(map(ord, str(sn))) % 2 == 0)
                except Exception:
                    zoom_in = True
                style = "zoom_in" if zoom_in else "zoom_out"
            elif style in ("push_in", "zoom_in"):
                zoom_in = True
            motion = {
                "type": "ken_burns",
                "style": style,
                "amount": zoom_amount,
                "zoom_in": zoom_in,
            }

        tin_type = str(ev.get("transition_in") or (transition_map or {}).get(sn) or "cut")
        tin_dur = float(meta.get("transition_duration") or 0.0)
        tin_dir = str(meta.get("transition_direction") or "")

        text_payload = None
        graphics_payload = None
        anim_in = {"preset": "none", "duration": 0.0}
        anim_out = {"preset": "none", "duration": 0.0}
        if ttype == "text":
            overlay = meta.get("text_overlay") if isinstance(meta.get("text_overlay"), dict) else {}
            content = (
                overlay.get("text")
                or meta.get("text")
                or meta.get("content")
                or ""
            )
            if isinstance(content, dict):
                content = content.get("text") or content.get("content") or ""
            secondary = overlay.get("secondary_text") or ""
            if secondary and content and str(secondary) not in str(content):
                content = f"{content} {secondary}".strip()
            text_payload = {
                "content": str(content or ""),
                "style_id": str(overlay.get("style_id") or meta.get("style_id") or ""),
                "effect": str(overlay.get("animation") or meta.get("effect") or ""),
                "intensity": meta.get("intensity"),
                "position_x": overlay.get("position_x"),
                "position_y": overlay.get("position_y"),
                "placement": overlay.get("placement") or meta.get("placement"),
            }
            preset = str(
                overlay.get("animation")
                or meta.get("animation")
                or ev.get("animation")
                or "fade"
            )
            anim_in = {"preset": preset or "fade", "duration": 0.25}
        if ttype == "graphics":
            graphics_payload = dict(meta) if meta else {}
            preset = str(ev.get("animation") or "fade")
            anim_in = {"preset": preset or "fade", "duration": 0.25}

        clips.append(
            _clip(
                _new_clip_id(),
                _TRACK_ID_FOR_TYPE[ttype],
                start,
                end,
                media_id=media_id,
                source_in=float(meta.get("source_start") or 0.0),
                source_out=meta.get("source_end"),
                speed=float(meta.get("speed") or 1.0),
                volume=float(meta.get("volume") or 1.0),
                muted=bool(meta.get("muted")),
                transform={
                    "scale": float(ev.get("scale") or 1.0),
                    "position_x": float(ev.get("position_x") or 0.5),
                    "position_y": float(ev.get("position_y") or 0.5),
                    "rotation": float(ev.get("rotation") or 0.0),
                    "opacity": float(ev.get("opacity") or 1.0),
                    "crop": ev.get("crop") if isinstance(ev.get("crop"), dict) else None,
                },
                motion=motion,
                transition_in={"type": tin_type, "duration": tin_dur, "direction": tin_dir},
                transition_out={"type": str(ev.get("transition_out") or "cut"), "duration": 0.0, "direction": ""},
                animation_in=anim_in,
                animation_out=anim_out,
                text=text_payload,
                graphics=graphics_payload,
                metadata={
                    "scene_number": sn,
                    "studio_event_id": str(ev.get("event_id") or ""),
                    "studio_track": track,
                },
            )
        )

    if not visual_from_timeline:
        # Synthesize primary visuals from aligned rows
        try:
            display = vg._scene_display_timeline(aligned, audio_end)
        except Exception:
            display = []
            t = 0.0
            durs = []
            try:
                durs = vg._scene_durations(aligned, audio_end)
            except Exception:
                durs = [max(0.1, float(audio_end) / max(1, len(aligned)))] * len(aligned)
            for d in durs:
                display.append((t, t + float(d)))
                t += float(d)

        for i, row in enumerate(aligned):
            sn = str(row.get("scene_number") or "")
            if i >= len(display):
                break
            start, end = display[i]
            media_id = scene_media.get(sn)
            if media_id is None:
                continue
            # Infer kind from media record
            rec = next((m for m in media_records if m["media_id"] == media_id), None)
            track_id = _TRACK_ID_FOR_TYPE["video" if rec and rec["kind"] == "video" else "image"]
            cam = (camera_map or {}).get(sn) or ""
            motion = None
            if zoom_on:
                motion = {
                    "type": "ken_burns",
                    "style": str(cam or "zoom_in"),
                    "amount": zoom_amount,
                    "zoom_in": True,
                }
            tin = str((transition_map or {}).get(sn) or "cut")
            # Shot-level enrich from edit decisions
            source_in = 0.0
            speed = 1.0
            dec = (edit_decision_map or {}).get(sn) or (edit_decision_map or {}).get(sn.zfill(3))
            if isinstance(dec, dict):
                shots = dec.get("shots") or []
                if shots and isinstance(shots[0], dict):
                    source_in = float(shots[0].get("source_start") or 0.0)
                    speed = float(shots[0].get("speed") or 1.0)
                    tin = str(shots[0].get("transition_in") or tin)
                    tin_dur = float(shots[0].get("transition_duration") or 0.0)
                    tin_dir = str(shots[0].get("transition_direction") or "")
                else:
                    tin_dur = 0.0
                    tin_dir = ""
            else:
                tin_dur = 0.0
                tin_dir = ""

            clips.append(
                _clip(
                    _new_clip_id(),
                    track_id,
                    float(start),
                    float(end),
                    media_id=media_id,
                    source_in=source_in,
                    speed=speed,
                    motion=motion,
                    transition_in={"type": tin, "duration": tin_dur, "direction": tin_dir},
                    metadata={"scene_number": sn, "aligned_index": i},
                )
            )

    # SFX / ambience clips from mix lists (authoritative audible plan)
    for ev in sfx_events:
        p = _resolve_audio_entry(ev)
        mid = path_to_id.get(str(p.resolve())) if p is not None else None
        if mid is None and p is not None:
            mid = _add_media(p, "sfx", str(ev.get("sfx_id") or ""))
        start = float(ev.get("start") or 0.0)
        dur = float(ev.get("duration") or 0.0)
        end = float(ev.get("end") or (start + dur if dur > 0 else start + 0.5))
        if mid is None or end <= start:
            continue
        clips.append(
            _clip(
                _new_clip_id(),
                _TRACK_ID_FOR_TYPE["sfx"],
                start,
                end,
                media_id=mid,
                volume=float(ev.get("volume") or 1.0),
                metadata={
                    "scene_number": str(ev.get("scene_number") or ""),
                    "sfx_id": str(ev.get("sfx_id") or ""),
                    "category": str(ev.get("category") or ""),
                    "type": str(ev.get("type") or ""),
                },
            )
        )

    for bed in ambience_beds:
        p = _resolve_audio_entry(bed)
        mid = path_to_id.get(str(p.resolve())) if p is not None else None
        if mid is None and p is not None:
            mid = _add_media(p, "ambience", str(bed.get("profile") or ""))
        start = float(bed.get("start") or 0.0)
        end = float(bed.get("end") or (start + float(bed.get("duration") or 0.0)))
        if mid is None or end <= start:
            continue
        clips.append(
            _clip(
                _new_clip_id(),
                _TRACK_ID_FOR_TYPE["ambience"],
                start,
                end,
                media_id=mid,
                volume=float(bed.get("volume") or bed.get("base_volume") or 1.0),
                metadata={
                    "scene_number": str(bed.get("scene_number") or ""),
                    "profile": str(bed.get("profile") or ""),
                },
            )
        )

    # Smart text overlays
    if scene_text_fx:
        for i, fx_list in enumerate(scene_text_fx):
            sn = str((aligned[i] if i < len(aligned) else {}).get("scene_number") or "")
            scene_start = 0.0
            try:
                display = vg._scene_display_timeline(aligned, audio_end)
                if i < len(display):
                    scene_start = float(display[i][0])
            except Exception:
                pass
            for fx in fx_list or []:
                if not isinstance(fx, dict):
                    continue
                abs_start, abs_end = _smart_text_abs_range(fx, scene_start)
                if abs_end <= abs_start:
                    continue
                effect = str(fx.get("effect") or "fade")
                clips.append(
                    _clip(
                        _new_clip_id(),
                        _TRACK_ID_FOR_TYPE["text"],
                        abs_start,
                        abs_end,
                        media_id=None,
                        animation_in={"preset": effect, "duration": 0.25},
                        text={
                            "content": str(fx.get("text") or ""),
                            "style_id": str(fx.get("style_id") or ""),
                            "effect": effect,
                            "intensity": fx.get("intensity"),
                        },
                        metadata={"scene_number": sn, "smart_text": True},
                    )
                )

    # Apply mute/solo from timeline
    muted = set(str(t) for t in (timeline_dict.get("muted_tracks") or []))
    solo = set(str(t) for t in (timeline_dict.get("solo_tracks") or []))
    tracks = []
    for t in _DEFAULT_TRACKS:
        studio_names = [k for k, v in _TRACK_TYPE.items() if v == t["type"]]
        tracks.append(
            {
                **t,
                "muted": any(n in muted for n in studio_names),
                "solo": any(n in solo for n in studio_names),
            }
        )

    warn = list(warnings)
    if config.get("hybrid_style"):
        warn.append("hybrid_gfx_post_composite")
    if config.get("enoch_template"):
        warn.append("enoch_template")

    smart_cfg = config.get("smart_editing")
    smart_snap: dict = {}
    if smart_cfg is not None:
        try:
            if hasattr(smart_cfg, "to_settings_dict"):
                smart_snap = dict(smart_cfg.to_settings_dict())
            elif hasattr(smart_cfg, "to_dict"):
                smart_snap = dict(smart_cfg.to_dict())
            elif isinstance(smart_cfg, dict):
                smart_snap = dict(smart_cfg)
        except Exception:
            smart_snap = {}

    project_doc = {
        "format_version": FORMAT_VERSION,
        "format_id": FORMAT_ID,
        "project_id": str(getattr(workspace, "project_id", "") or ""),
        "title": str(getattr(workspace, "title", "") or ""),
        "source_app": "Semantic YT Studio",
        "source_project_root": str(Path(workspace.root).resolve()),
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "resolution": (
                config.get("resolution")
                if isinstance(config.get("resolution"), str) and "x" in str(config.get("resolution"))
                else "1920x1080"
            ),
        "fps": 30,
        "duration": round(float(audio_end), 4),
        "render_settings": {
            "zoom": bool(config.get("zoom", True)),
            "zoom_amount": float(config.get("zoom_amount") or 0.10),
            "captions": bool(config.get("captions")),
            "caption_style": str(config.get("caption_style") or "classic"),
            "hybrid_style": bool(config.get("hybrid_style")),
            "enoch_template": bool(config.get("enoch_template")),
            "smart_editing": smart_snap,
        },
        "warnings": warn,
        "parity": {"shared_renderer": True, "voiceover_spine": True},
    }

    timeline_doc = {
        "version": 1,
        "audio_end": round(float(audio_end), 4),
        "tracks": tracks,
        "clips": clips,
    }

    (tmp / "project.json").write_text(json.dumps(project_doc, indent=2) + "\n", encoding="utf-8")
    (tmp / "timeline.json").write_text(json.dumps(timeline_doc, indent=2) + "\n", encoding="utf-8")
    (media_root / "manifest.json").write_text(
        json.dumps(media_records, indent=2) + "\n", encoding="utf-8"
    )
    (tmp / "README.txt").write_text(
        "Semantic YT Studio edit project (syt.edit_project v1).\n"
        "Open this folder in Semantic Cut. Safe to delete with project assets.\n",
        encoding="utf-8",
    )

    # Atomic replace
    if out_root.exists():
        bak = Path(str(out_root) + ".bak_replace")
        if bak.exists():
            shutil.rmtree(bak, ignore_errors=True)
        out_root.rename(bak)
        try:
            tmp.rename(out_root)
            shutil.rmtree(bak, ignore_errors=True)
        except Exception:
            # rollback
            if out_root.exists():
                shutil.rmtree(out_root, ignore_errors=True)
            if bak.exists():
                bak.rename(out_root)
            shutil.rmtree(tmp, ignore_errors=True)
            raise
    else:
        tmp.rename(out_root)

    log(
        f"[EDIT PROJECT] Wrote {out_root} "
        f"({len(media_records)} media, {len(clips)} clips, {audio_end:.1f}s)."
    )
    return True


def _smart_text_abs_range(fx: dict, scene_start: float) -> tuple[float, float]:
    """Resolve smart-text start/end on the project timeline.

    ``scene_text_effects`` stamps both absolute ``start``/``end`` and scene-local
    ``local_start``/``local_end``. Prefer absolute when valid. Never treat
    ``local_start == 0.0`` as missing (``or`` would wrongly fall back to absolute
    start and invert/double-offset times).
    """
    if "start" in fx and "end" in fx:
        try:
            a = float(fx["start"])
            b = float(fx["end"])
            if b > a:
                return a, b
        except (TypeError, ValueError):
            pass

    ls_raw = fx.get("local_start", None)
    le_raw = fx.get("local_end", None)
    if ls_raw is not None and le_raw is not None:
        try:
            a = float(scene_start) + float(ls_raw)
            b = float(scene_start) + float(le_raw)
            if b > a:
                return a, b
        except (TypeError, ValueError):
            pass

    try:
        a = float(scene_start) + float(ls_raw if ls_raw is not None else 0.0)
    except (TypeError, ValueError):
        a = float(scene_start)
    return a, a + 0.3


def _clip(
    clip_id: str,
    track_id: str,
    start: float,
    end: float,
    *,
    media_id: Optional[str] = None,
    source_in: float = 0.0,
    source_out: Any = None,
    speed: float = 1.0,
    volume: float = 1.0,
    muted: bool = False,
    transform: Optional[dict] = None,
    motion: Optional[dict] = None,
    transition_in: Optional[dict] = None,
    transition_out: Optional[dict] = None,
    animation_in: Optional[dict] = None,
    animation_out: Optional[dict] = None,
    text: Optional[dict] = None,
    graphics: Optional[dict] = None,
    effects: Optional[list] = None,
    baked: bool = False,
    metadata: Optional[dict] = None,
) -> dict:
    return {
        "id": clip_id,
        "track_id": track_id,
        "start": round(float(start), 4),
        "end": round(float(end), 4),
        "media_id": media_id,
        "source_in": round(float(source_in or 0.0), 4),
        "source_out": None if source_out is None else round(float(source_out), 4),
        "speed": float(speed or 1.0),
        "volume": float(volume if volume is not None else 1.0),
        "muted": bool(muted),
        "transform": transform
        or {
            "scale": 1.0,
            "position_x": 0.5,
            "position_y": 0.5,
            "rotation": 0.0,
            "opacity": 1.0,
            "crop": None,
        },
        "motion": motion,
        "transition_in": transition_in or {"type": "cut", "duration": 0.0, "direction": ""},
        "transition_out": transition_out or {"type": "cut", "duration": 0.0, "direction": ""},
        "animation_in": animation_in or {"preset": "none", "duration": 0.0},
        "animation_out": animation_out or {"preset": "none", "duration": 0.0},
        "text": text,
        "graphics": graphics,
        "effects": list(effects or []),
        "baked": bool(baked),
        "metadata": dict(metadata or {}),
    }


def _sha256_file(path: Path, chunk: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            block = f.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def _music_volume_keyframes(cues: Sequence[dict], audio_end: float) -> List[dict]:
    """Best-effort ducking envelope from music director cues."""
    if not cues:
        return []
    keys: List[dict] = [{"t": 0.0, "v": 1.0}]
    for c in cues:
        if not isinstance(c, dict):
            continue
        t0 = float(c.get("start") or c.get("t") or 0.0)
        t1 = float(c.get("end") or (t0 + float(c.get("duration") or 0.0)))
        level = float(c.get("volume") or c.get("duck_level") or c.get("level") or 0.25)
        if t1 <= t0:
            continue
        keys.append({"t": round(t0, 3), "v": round(level, 4)})
        keys.append({"t": round(t1, 3), "v": 1.0})
    if audio_end > 0:
        keys.append({"t": round(float(audio_end), 3), "v": 1.0})
    # de-dupe by time keeping last
    by_t: Dict[float, float] = {}
    for k in keys:
        by_t[float(k["t"])] = float(k["v"])
    return [{"t": t, "v": by_t[t]} for t in sorted(by_t)]
