"""The job file and its status file (plain JSON, so Claude, a script or a person can read them)."""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]

def _s(pick: str, csv: str, prompt: str, voice: str = "required", fields: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """pick: the style card's name in the app. csv/voice: required | optional. prompt: the file Claude follows to write the CSV.
    fields: the style page's own file fields (kind -> app attribute), filled as its Browse buttons would."""
    return {"pick": pick, "csv": csv, "csv_prompt": prompt, "voice": voice, "fields": fields or {}}


_RT = "reptheory/"
# command-line name -> the style. Every card of the app's style picker (ui/style_registry.py).
STYLES: Dict[str, Dict[str, Any]] = {
    "normal": _s("Normal video", "required", "composition_styles/normal_csv_prompt.txt", fields={"music": "bg_var"}),   # --music fills "Background music"
    "pk": _s("PK", "required", "composition_styles/normal_csv_prompt.txt", fields={"music": "bg_var"}),   # Normal video + the PK recipe (ui/pk_section.py)
    "story-motion": _s("Story Motion", "required", "composition_styles/normal_csv_prompt.txt"),
    "modern-tech-news": _s("Modern Tech News", "required", "composition_styles/normal_csv_prompt.txt"),
    "overscaled": _s("Overscaled", "required", "composition_styles/overscaled_csv_prompt.txt"),
    "exp-solar": _s("Exp Solar", "required", "composition_styles/exp_solar_csv_prompt.txt"),
    "pakmap": _s("pakMap", "required", "composition_styles/pakmap_csv_prompt.txt"),
    "hybrid": _s("Hybrid Map", "required", "composition_styles/hybrid_csv_prompt.txt"),
    "explainer": _s("Explainer", "optional", "composition_styles/explainer_scene_csv_prompt.txt"),
    "hometown-countdown": _s("Hometown Countdown", "required", "hometown/csv_prompt.txt"),   # Hybrid Map + countdown cards
    "voxel-map": _s("Voxel Map", "required", "voxelmap-engine/tools/story_prompt.md", fields={"csv": "_vm_csv_var", "voice": "_vm_voice_var"}),
    "city-timelapse": _s("City Timelapse", "required", "citygrow-engine/tools/story_prompt.md", voice="optional",
                         fields={"csv": "_ct_csv_var", "voice": "_ct_voice_var", "music": "_ct_music_var"}),
    "starmap": _s("StarMap", "required", "composition_styles/starmap_beats_prompt.txt"),
    "starmap-cinema": _s("StarMap Cinema", "required", "composition_styles/starmap_beats_prompt.txt"),
    "what-if": _s("What If", "required", "composition_styles/whatif_csv_prompt.txt"),
    "rep-theory": _s("Rep Theory", "optional", _RT + "scenes_csv_prompt.txt", fields={"csv": "_rt_scenes_var"}),
    "cat-theory": _s("Cat Theory", "optional", _RT + "cat_scenes_csv_prompt.txt", fields={"csv": "_rt_scenes_var"}),
    "carl-jung-theory": _s("Carl Jung Theory", "optional", _RT + "jung_scenes_csv_prompt.txt", fields={"csv": "_rt_scenes_var"}),
    "elder-health-theory": _s("Elder Health Theory", "optional", _RT + "elder_scenes_csv_prompt.txt", fields={"csv": "_rt_scenes_var"}),
    "survival": _s("Survival", "optional", _RT + "survival_scenes_csv_prompt.txt", fields={"csv": "_rt_scenes_var"}),
    "slate": _s("Slate", "required", _RT + "slate_scenes_csv_prompt.txt", fields={"csv": "_rt_scenes_var"}),
    "gym-diorama": _s("Gym Diorama", "required", _RT + "diorama_scenes_csv_prompt.txt", fields={"csv": "_rt_scenes_var"}),
    "product-trailer": _s("Product Trailer", "required", "docs/product_trailer/CSV_prompt.txt", voice="optional",
                          fields={"csv": "_pt_csv_var", "voice": "_pt_voice_var", "music": "_pt_music_var"}),
    "war": _s("War Documentary", "optional", "cinematic_explainer/war/data/war_csv_prompt.txt", fields={"csv": "_war_scenes_var"}),
    "enoch-template": _s("Enoch Template", "required", "composition_styles/enoch_template_csv_prompt.txt"),
    "roblox-cinema": _s("Roblox Cinema", "optional", "roblox-cinema-engine/docs/story_prompt.md",
                        fields={"csv": "_rc_csv_var", "voice": "_rc_voice_var", "music": "_rc_music_var"}),
    "health-cinema": _s("Health Cinema", "optional", "composition_styles/health_cinema_csv_prompt.txt",
                        fields={"csv": "_health_scenes_var", "music": "_health_music_var"}),
    "weather": _s("Weather", "required", "weather/prompts/forecast_csv_prompt.txt"),
    "rules-horror": _s("Rules Horror", "required", "rules_horror/prompt.txt", fields={"csv": "_rh_csv_var", "voice": "_rh_voice_var"}),
    "kids-learn": _s("Kids Learn", "required", "cartoon3d-engine/samples/chant_lesson.csv", voice="optional",
                     fields={"csv": "_kl_csv_var", "voice": "_kl_voice_var", "music": "_kl_music_var"}),
    "aviation": _s("Aviation", "optional", "aviation/data/aviation_csv_prompt.txt", fields={"csv": "_av_csv_var", "voice": "_av_voice_var"}),
    "stickman": _s("Stickman", "optional", "stickman/csv_prompt.txt", voice="optional",
                   fields={"script": "_sm_script_var", "csv": "_sm_csv_var", "voice": "_sm_voice_var"}),
    "prepper-host": _s("Prepper Host", "optional", "prepper_host/csv_prompt.txt", voice="optional",
                       fields={"script": "_ph_script_var", "csv": "_ph_csv_var", "voice": "_ph_voice_var"}),
    "food-files": _s("Food Files", "optional", "foodfiles/csv_prompt.txt", voice="optional",
                     fields={"script": "_ff_script_var", "csv": "_ff_csv_var", "voice": "_ff_voice_var"}),
    "skin-care": _s("Skin Care", "optional", "foodfiles/csv_prompt.txt", voice="optional",
                    fields={"script": "_sk_script_var", "csv": "_sk_csv_var", "voice": "_sk_voice_var"}),
    "senior-trivia": _s("Senior Trivia", "required", "senior_trivia/csv_prompt.txt", voice="optional", fields={"csv": "_st_csv_var"}),
}
VOICE_EXT = (".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg")


class JobError(ValueError):
    pass


def make_job(style: str, voice: str = "", script: str = "", csv: str = "", title: str = "", out: str = "", music: str = "", project: str = "", host: str = "", view_3d: bool = False, host_setting: str = "") -> Dict[str, Any]:
    """A checked job (absolute paths). Raises JobError with a plain message."""
    style = (style or "").strip().lower().replace("_", "-").replace(" ", "-")
    if style not in STYLES:
        raise JobError(f"unknown style {style!r}; styles: {', '.join(STYLES)}")
    v = Path(voice).expanduser().resolve() if voice else None
    h = Path(host).expanduser().resolve() if host else None
    if h is not None and (style not in ("hybrid", "hometown-countdown") or not h.is_file()):
        raise JobError(f"--host is a picture file, for the hybrid style: {host!r}")
    if v is None and STYLES[style]["voice"] == "required" and h is None:
        raise JobError(f"the {style} style needs the voiceover (--voice)")
    if v is not None and (not v.is_file() or v.suffix.lower() not in VOICE_EXT):
        raise JobError(f"the voiceover must be an audio file ({', '.join(VOICE_EXT)}): {voice!r}")
    m = Path(music).expanduser().resolve() if music else None
    if m is not None and (not m.is_file() or m.suffix.lower() not in VOICE_EXT):
        raise JobError(f"the music must be an audio file: {music!r}")
    s = Path(script).expanduser().resolve() if script else None
    if s is not None and not s.is_file():
        raise JobError(f"script file not found: {script}")
    c = Path(csv).expanduser().resolve() if csv else None
    if c is not None and not c.is_file():
        raise JobError(f"CSV file not found: {csv}")
    if style == "stickman" and c is None and s is None:
        raise JobError("the stickman style needs the script (--script) or a Stickman CSV (--csv)")
    if style == "prepper-host" and c is None and s is None:
        raise JobError("the prepper-host style needs a Prepper Host CSV (--csv) or the script (--script)")
    if style == "food-files" and c is None and s is None:
        raise JobError("the food-files style needs a Food Files CSV (--csv) or the script (--script)")
    if style == "skin-care" and c is None and s is None:
        raise JobError("the skin-care style needs a Skin Care CSV (--csv, Food Files columns) or the script (--script)")
    if c is None and STYLES[style]["csv"] == "required":
        raise JobError(f"the {style} style needs a CSV (--csv); write it with: make_video.py prompt --style {style}")
    o = Path(out).expanduser().resolve() if out else None
    if o is not None and o.suffix.lower() != ".mp4":
        raise JobError("--out must end in .mp4")
    stem = (v or c or s or Path(style)).stem
    proj = ""
    if project:
        from project_workspace import load_project

        folder = Path(project).expanduser().resolve()
        if load_project(folder) is None:
            raise JobError(f"project folder is not a video project: {project}")
        proj = str(folder)
    return {"style": style, "voice": str(v) if v else "", "script": str(s) if s else "", "csv": str(c) if c else "",
            "music": str(m) if m else "", "title": (title or stem)[:60], "out": str(o) if o else "", "project": proj,
            "host": str(h) if h else "", "view_3d": bool(view_3d) or style == "hometown-countdown", "host_setting": "" if style == "hometown-countdown" else str(host_setting or "")}


def read_job(path: "str | Path") -> Dict[str, Any]:
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    return make_job(d.get("style", ""), d.get("voice", ""), d.get("script", ""), d.get("csv", ""), d.get("title", ""), d.get("out", ""), d.get("music", ""), d.get("project", ""), d.get("host", ""),
                    bool(d.get("view_3d", False)), d.get("host_setting", ""))


def status_path(job_path: "str | Path") -> Path:
    p = Path(job_path)
    return p.with_name(p.stem + ".status.json")


def log_path(job_path: "str | Path") -> Path:
    p = Path(job_path)
    return p.with_name(p.stem + ".log")


class Status:
    """state: starting | waiting_for_sign_in | running | done | failed. Written atomically on every change."""

    def __init__(self, job_path: "str | Path"):
        self.path = status_path(job_path)
        self._lock = threading.RLock()
        self.data: Dict[str, Any] = {"state": "starting", "step": "", "message": "", "video": "", "project": "", "questions": [], "errors": [], "started": time.time(), "pid": os.getpid()}
        self.write()

    def set(self, **kw: Any) -> None:
        with self._lock:
            self.data.update(kw)
            self.write()

    def add(self, key: str, value: str) -> None:
        with self._lock:
            lst: List[str] = self.data.setdefault(key, [])
            lst.append(value)
            self.write()

    def write(self) -> None:
        # Called from the Tk thread (set) and from worker threads (patched dialogs -> add): one lock, one temp name per
        # writer, and a retry for Windows, where os.replace fails while follow() has the file open for reading.
        with self._lock:
            self.data["updated"] = time.time()
            text = json.dumps(self.data, indent=2)
            tmp = self.path.with_name(f"{self.path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
            try:
                tmp.write_text(text, encoding="utf-8")
                for attempt in range(6):
                    try:
                        os.replace(tmp, self.path)
                        return
                    except PermissionError:
                        time.sleep(0.05 * (attempt + 1))
                tmp.unlink(missing_ok=True)
            except OSError:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass


def read_status(job_path: "str | Path") -> Optional[Dict[str, Any]]:
    try:
        return json.loads(status_path(job_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
