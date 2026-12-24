"""Semantic visual QA — metadata first, optional vision tier."""

from __future__ import annotations

import re
import threading
import time
from typing import List, Optional, Set

from providers.base import AssetResult, SceneRow
from providers.media_quality.scoring import relevance_score
from style_engine.schema import ResolvedStyle
from style_engine.visual_profile import build_scene_visual_profile
from style_engine.visual_selection import build_selection_context

_TOKEN = re.compile(r"[a-z0-9]+")

# Deterministic semantic value for a Flow-generated still whose subject no
# pixel-aware check has confirmed. Deliberately NOT a pass-level score: an
# unverified image must surface as WEAK, never as verified-good. Kept above
# the 0.45 "semantic mismatch" line so it does not fabricate a failure or
# trigger a retry that could not fix anything.
UNVERIFIED_FLOW_SEMANTIC = 0.30

_GENERIC = frozenset({
    "ocean", "waves", "water", "city", "people", "walking", "business",
    "office", "nature", "sky", "background", "abstract", "generic",
})


def _tokens(text: str) -> Set[str]:
    return set(_TOKEN.findall((text or "").lower()))


# Real Flow stills measure 643KB-1.17MB, so the previous 900_000 cap silently
# dropped 43% of them and let the model answer from text alone. Gemini accepts
# far larger inline payloads; this bound still guards against sending an
# unreasonable file (base64 inflates by ~33%).
_MAX_VISION_IMAGE_BYTES = 4_000_000
# Longest a vision QA call may hold a finished scene before it is skipped (seconds).
_VISION_TIMEOUT_S = 30



class _VisionPause:
    """One pause shared by every scene. When Gemini answers "too many requests" or not at all twice in a row, asking again for
    each scene only holds finished scenes back (a 56-picture run made 56 calls and none succeeded). The checks stop for a minute,
    then two, up to ten; one good answer ends it. Metadata scoring stands meanwhile, as for any skipped check."""

    FIRST_S, MAX_S, AFTER = 60.0, 600.0, 2

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._bad, self._until, self._next = 0, 0.0, self.FIRST_S

    def active(self) -> bool:
        with self._lock:
            return time.monotonic() < self._until

    def good(self) -> None:
        with self._lock:
            self._bad, self._until, self._next = 0, 0.0, self.FIRST_S

    def bad(self) -> None:
        with self._lock:
            if time.monotonic() < self._until:
                return                                   # a call that was already on its way when the pause began
            self._bad += 1
            if self._bad >= self.AFTER:
                self._until = time.monotonic() + self._next
                self._next = min(self.MAX_S, self._next * 2)
                self._bad = self.AFTER - 1               # after the pause, one more failure pauses again


_vision_pause = _VisionPause()

_VISION_MIME_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


def _vision_mime_type(path) -> str:
    """Declare what the file actually is. Flow stills are .png, but every frame
    used to be labelled image/jpeg. The original file is never modified."""
    from pathlib import Path

    return _VISION_MIME_TYPES.get(Path(str(path)).suffix.lower(), "image/jpeg")


def is_flow_generated_image(result: AssetResult) -> bool:
    """True only for a still image produced by Flow from our own prompt."""
    source = getattr(result.source, "value", str(result.source or "")).lower()
    if source not in ("flow_image", "image"):
        return False
    media = getattr(result.media_type, "value", str(result.media_type or "")).lower()
    return media in ("image", "")


def metadata_semantic_score(
    scene: SceneRow,
    result: AssetResult,
    resolved: Optional[ResolvedStyle] = None,
) -> tuple[float, list[str]]:
    """Level 2 — narration vs asset metadata relevance."""
    warnings: list[str] = []
    meta = result.metadata or {}
    title = str(meta.get("title") or meta.get("alt") or "")
    desc = str(meta.get("description") or meta.get("tags") or "")
    query = scene.prompt or scene.stock or ""
    visual = getattr(scene, "visual_description", "") or ""

    # A Flow image has NO third-party metadata to test: Flow returns only the
    # prompt we sent, and the CSV round-trip leaves no visual_description. So
    # there are only two honest options at this tier, and lexical overlap is
    # neither of them:
    #   * comparing the prompt against the narration penalizes good prompts
    #     (they translate the narration rather than repeat it) — measured
    #     0.457 + "wrong subject" for a correct smartphone photo;
    #   * comparing the prompt against itself returns 1.0 for every image —
    #     measured, a Jupiter photo scored 0.981 against a "modern kitchen"
    #     prompt, exactly as for the correct one.
    # Neither looks at pixels. Only vision_semantic_score() can, so this tier
    # reports UNVERIFIED and defers: when vision runs it overrides this value
    # (scorer blends 0.4 metadata / 0.6 vision); when it cannot run the score
    # stays low enough that the scene lands WEAK rather than claiming a
    # verification that never happened.
    if is_flow_generated_image(result):
        return UNVERIFIED_FLOW_SEMANTIC, warnings

    rel = relevance_score(
        query=query or scene.script_segment,
        script_segment=scene.script_segment,
        visual_description=visual,
        title=title,
        description=desc,
        extra_text=str(meta.get("source_url") or ""),
    )
    score = min(1.0, rel / 3.0)

    narr_t = _tokens(scene.script_segment)
    asset_t = _tokens(f"{title} {desc} {query}")
    if narr_t and asset_t:
        overlap = len(narr_t & asset_t) / max(len(narr_t), 1)
        if overlap < 0.08 and score < 0.45:
            warnings.append("semantic mismatch — generic or wrong subject")
            score *= 0.7

    ctx = build_selection_context(scene, resolved)
    role = ctx.profile.visual_role
    if role in ("scientific_visualization", "event", "archival_evidence"):
        specific = narr_t - _GENERIC
        if specific and len(specific & asset_t) == 0 and score < 0.5:
            warnings.append("specific scene beat not reflected in asset metadata")
            score *= 0.65

    return max(0.0, min(1.0, score)), warnings


def needs_vision_inspection(
    scene: SceneRow,
    result: AssetResult,
    *,
    semantic: float,
    technical: float,
    importance: str = "medium",
) -> bool:
    """Level 3 gate — vision only when uncertain."""
    source = getattr(result.source, "value", str(result.source or "")).lower()
    # A map clip is drawn by our own map engine from the place the scene names, so its subject is right by construction;
    # a vision model judging a stylised map against narration only adds a slow call (minutes under load) before READY.
    if source == "map":
        return False
    # A Flow still has no metadata tier that could ever confirm its subject
    # (see metadata_semantic_score), so gating on `semantic` would be gating
    # on a constant. Always offer it to vision; vision itself returns None
    # when unavailable and the caller falls back to UNVERIFIED_FLOW_SEMANTIC.
    if is_flow_generated_image(result):
        return True
    if source in ("flow_video", "flow_image", "video", "image"):
        if semantic < 0.55 or technical < 0.6:
            return True
    if importance == "high" and semantic < 0.65:
        return True
    if semantic < 0.45:
        return True
    if technical < 0.5:
        return True
    return False


def vision_semantic_score(
    scene: SceneRow,
    frame_paths: List,
    *,
    settings: Optional[dict] = None,
) -> tuple[Optional[float], list[str]]:
    """Optional Gemini vision verification — returns None if unavailable."""
    if not frame_paths:
        return None, []
    if settings and not settings.get("gemini_enabled", True):
        return None, []  # Gemini switched off for this run: no vision call
    api_key = ""
    if settings:
        from visual_director.llm import resolve_gemini_api_key

        api_key = resolve_gemini_api_key(settings)
    if not api_key or _vision_pause.active():
        return None, []

    try:
        import base64
        import json
        import requests

        parts = [
            {
                "text": (
                    "You verify documentary B-roll. Return JSON only: "
                    '{"semantic_match":0-1,"usable":true/false,"reason":"..."}\n'
                    f"Narration: {scene.script_segment[:400]}\n"
                    f"Required visual: {(scene.prompt or scene.stock or '')[:200]}"
                )
            }
        ]
        sent = 0
        for fp in frame_paths[:2]:
            from pathlib import Path

            path = Path(fp)
            if not path.is_file() or path.stat().st_size > _MAX_VISION_IMAGE_BYTES:
                continue
            b64 = base64.b64encode(path.read_bytes()).decode("ascii")
            parts.append({"inline_data": {"mime_type": _vision_mime_type(path), "data": b64}})
            sent += 1
        if not sent:
            # Never let the model answer from narration + prompt text alone —
            # that is the prompt-vs-prompt tautology wearing a vision label.
            return None, []

        import os

        from visual_director.llm import DEFAULT_GEMINI_MODEL, _record_ai_call

        # The same model and header authentication as every other Gemini call (the key never goes in the URL, where
        # proxies and logs keep it). Thinking stays low so the short JSON answer is not crowded out.
        model = (
            str(((settings or {}).get("ai_models") or {}).get("gemini_vision") or "").strip()
            or os.environ.get("GEMINI_VISION_MODEL") or os.environ.get("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
        )
        body = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "maxOutputTokens": 2048,
                "thinkingConfig": {"thinkingLevel": "low"},
            },
        }
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        started = time.monotonic()
        # A hard wall-clock cap: requests' timeout is per socket step, so a slow trickle or retried connect could hold the
        # scene (it is not READY until QA ends) for minutes. Past the cap the check is skipped and metadata scoring stands.
        box: dict = {}

        def _post() -> None:
            try:
                box["resp"] = requests.post(url, json=body, timeout=(10, _VISION_TIMEOUT_S),
                                            headers={"x-goog-api-key": api_key})
            except Exception as exc:  # handed to the caller below
                box["error"] = exc

        worker = threading.Thread(target=_post, name="vision-qa", daemon=True)
        worker.start()
        worker.join(_VISION_TIMEOUT_S + 5)
        if worker.is_alive():
            _record_ai_call(model, started, ok=False, error="timeout", task="vision_qa")
            _vision_pause.bad()
            return None, []
        if "error" in box:
            _record_ai_call(model, started, ok=False, error=box["error"], task="vision_qa")
            _vision_pause.bad()
            raise box["error"]
        resp = box["resp"]
        if resp.status_code != 200:
            _record_ai_call(model, started, ok=False, error=f"HTTP {resp.status_code}", task="vision_qa")
            if resp.status_code == 429 or resp.status_code >= 500:
                _vision_pause.bad()
            return None, []
        _record_ai_call(model, started, ok=True, task="vision_qa")
        _vision_pause.good()
        from visual_director.llm import extract_gemini_text

        text = extract_gemini_text(resp.json())  # skips the model's thought parts
        start = text.find("{")
        end = text.rfind("}") + 1
        if start < 0 or end <= start:
            return None, []
        data = json.loads(text[start:end])
        score = float(data.get("semantic_match") or 0)
        warnings = []
        if not data.get("usable", True):
            warnings.append(str(data.get("reason") or "vision: not usable"))
        return max(0.0, min(1.0, score)), warnings
    except Exception:
        return None, []
