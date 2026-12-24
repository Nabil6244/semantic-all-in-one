"""
FlowProvider: AssetProvider backed by the flow-engine Node sidecar. Video
Generator only ever calls resolve()/resolve_batch()/regenerate() here — it
never sees a prompt payload shape, a reCAPTCHA token, or a Playwright page.
All of that stays inside flow-engine/lib/flow-api.js, exactly as intended by
the provider boundary.

One class handles both image and video generation (the underlying engine call
— GENERATE with settings.mediaKind — and the Google Flow API endpoints behind
it are genuinely different per media_kind; see flow-engine/lib/flow-api.js's
generateOneImage vs generateOneVideo), distinguished by the `media_kind`
constructor argument. AssetManager holds one instance per kind
(FLOW_IMAGE / FLOW_VIDEO) so a project's image and video scenes are always
batched separately — they hit different Flow API endpoints and must not be
mixed into one GENERATE call.
"""

from __future__ import annotations

import contextlib

import shutil
import sys
import queue
import threading
import time
import uuid
from pathlib import Path
from typing import Callable, Dict, List, Optional

from ..base import (
    AssetProvider,
    AssetResult,
    AssetSource,
    LogFn,
    MediaType,
    SceneRow,
    SceneStatus,
    sniff_media_kind,
)
from .client import FlowClientError
from .engine_manager import FlowEngineError, FlowEngineManager

GENERATE_TIMEOUT_SECONDS = 20 * 60  # floor; large batches scale up (see _generate_timeout_seconds)
_SECONDS_PER_IMAGE = 25.0
_SECONDS_PER_VIDEO = 90.0
_ABORT_RETRY_MAX_ELAPSED = 90.0
# Retry empty GENERATE_DONE even for a single Flow video — 1-scene jobs were
# failing with "not downloaded" when leftover stopAll aborted before any work.
_ABORT_RETRY_MIN_SCENES = 1
_BATCH_SETTLE_SECONDS = 0.35
# Finished Flow images are placed (copied + Visual QA + manifest) by this many threads at once.
_PLACER_THREADS = 4
_IDLE_POLL_SECONDS = 0.45
_SOFT_STOP_AFTER_SECONDS = 2.0
_FORCE_RESET_AFTER_SECONDS = 6.0
_IDLE_WAIT_TIMEOUT = 180.0
# Agent batches only (see _is_agent_batch). A lost connection is never taken as a failed batch: the app reconnects to the
# same engine and asks for what it missed. Waiting for an earlier agent batch never stops or resets it.
_AGENT_IDLE_WAIT_TIMEOUT = 20 * 60.0
_AGENT_STATUS_EVERY_SECONDS = 30.0
_AGENT_STALE_FLAG_SECONDS = 30.0
_AGENT_STOP_WAIT_SECONDS = 35.0   # the engine keeps saving finished agent images for 30 s after Stop
# If the engine hasn't reported ANY prompt activity this long after GENERATE,
# its browser/accounts never opened -- fail the batch instead of waiting for
# the full generation timeout (an hour+ for a video batch).
_NO_START_TIMEOUT_SECONDS = 180.0
# One GENERATE at a time — Retry used to fire several Flow jobs and fail extras
# with "A Flow batch is already running".
_ENGINE_GENERATE_LOCK = threading.Lock()
_LOCK_POLL_SECONDS = 0.5


def _acquire_generate_lock(timeout: float, should_stop: Optional[Callable[[], bool]]) -> Optional[bool]:
    """Take the GENERATE lock: True when held, False on timeout, None when Stop was pressed while waiting.

    One blocking acquire used to wait for hours behind a stuck earlier job, and Stop could not end that wait."""
    if _ENGINE_GENERATE_LOCK.acquire(blocking=False):
        return True   # free: taken at once, exactly as before (Stop only ends a wait)
    deadline = time.monotonic() + timeout
    while True:
        if should_stop is not None and should_stop():
            return None
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False
        if _ENGINE_GENERATE_LOCK.acquire(timeout=min(_LOCK_POLL_SECONDS, remaining)):
            return True

_SOURCE_BY_KIND = {"image": AssetSource.FLOW_IMAGE, "video": AssetSource.FLOW_VIDEO}
_EXT_BY_KIND = {"image": "png", "video": "mp4"}
_MEDIA_TYPE_BY_KIND = {"image": MediaType.IMAGE, "video": MediaType.VIDEO}


class FlowProvider(AssetProvider):
    name = "flow"

    def __init__(
        self,
        engine_manager: FlowEngineManager,
        media_kind: str = "image",
        account_ids: Optional[List[str]] = None,
        flow_settings: Optional[dict] = None,
    ):
        if media_kind not in _SOURCE_BY_KIND:
            raise ValueError(f"media_kind must be 'image' or 'video', got {media_kind!r}")
        self.engine_manager = engine_manager
        self.media_kind = media_kind
        self.source = _SOURCE_BY_KIND[media_kind]
        self.account_ids = account_ids  # None = use all signed-in accounts
        # GUI-configured Flow Settings (model/aspectRatio for image;
        # videoModel/videoDuration for video) — see app.py's Flow Settings
        # section. Only the keys relevant to this instance's media_kind matter;
        # the engine ignores unrelated ones.
        self.flow_settings = flow_settings or {}
        self.should_stop_scene = None
        # True only while the user's explicit Retry / Regenerate runs (see confirm_resubmit()): the engine then may generate a
        # scene again even if an earlier request for it may already exist on Flow. Automatic runs never set it.
        self.confirm_resubmit = False

    @contextlib.contextmanager
    def confirming_resubmit(self):
        """The user explicitly asked for these scenes again: allow the engine to generate over a possibly-existing request."""
        prev = self.confirm_resubmit
        self.confirm_resubmit = True
        try:
            yield
        finally:
            self.confirm_resubmit = prev

    def _scene_stopped(self, scene_number: str) -> bool:
        cb = getattr(self, "should_stop_scene", None)
        return bool(cb and cb(scene_number))

    def _batch_should_stop(self, should_stop: Optional[Callable[[], bool]], scenes: List[SceneRow]) -> bool:
        if should_stop is not None and should_stop():
            return True
        if not scenes:
            return False
        # Stop the engine as soon as any scene in this batch is cancelled so
        # per-scene Stop works during multi-prompt Flow runs.
        return any(self._scene_stopped(s.scene_number) for s in scenes)

    def resolve(self, scene: SceneRow, images_dir: Path, log: LogFn = print) -> AssetResult:
        return self.resolve_batch(
            [scene],
            images_dir,
            log=log,
            should_stop=lambda: self._scene_stopped(scene.scene_number),
        )[scene.scene_number]

    def regenerate(
        self, scene: SceneRow, images_dir: Path, exclude: Optional[dict] = None, log: LogFn = print
    ) -> AssetResult:
        # Flow has no "asset id" to exclude like stock does — regenerating just
        # means resubmitting the same prompt for a fresh result. This is the user's explicit request for the scene.
        with self.confirming_resubmit():
            return self.resolve(scene, images_dir, log=log)

    def resolve_batch(
        self,
        scenes: List[SceneRow],
        images_dir: Path,
        log: LogFn = print,
        should_stop: Optional[Callable[[], bool]] = None,
        on_scene_ready: Optional[Callable[[SceneRow, AssetResult], None]] = None,
        on_scene_generating: Optional[Callable[[SceneRow], None]] = None,
    ) -> Dict[str, AssetResult]:
        if not scenes:
            return {}
        if self.account_ids is not None and not self.account_ids:
            # [] means every account was explicitly unchecked. The engine
            # treats an empty list as "use all accounts", so stop here.
            error = "No Flow accounts are checked in the Video Profile — check at least one in Settings."
            return {s.scene_number: self._fail(s, error) for s in scenes}
        try:
            client = self.engine_manager.ensure_running()
            if self._is_agent_batch() and hasattr(client, "is_alive") and not client.is_alive():
                # The process is up but this connection is dead: never hand the batch a dead socket.
                client = self.engine_manager.reconnect() or self.engine_manager.start()
        except FlowEngineError as exc:
            return {s.scene_number: self._fail(s, str(exc)) for s in scenes}

        timeout_seconds = self._generate_timeout_seconds(len(scenes))
        lock_wait = max(_IDLE_WAIT_TIMEOUT + 30.0, timeout_seconds + 30.0)
        acquired = _acquire_generate_lock(lock_wait, lambda: self._batch_should_stop(should_stop, scenes))
        if acquired is None:
            return {s.scene_number: self._fail(s, "Cancelled.") for s in scenes}
        if not acquired:
            error = "Timed out waiting for another Flow job in this app — try Retry again."
            return {s.scene_number: self._fail(s, error) for s in scenes}
        try:
            return self._resolve_batch_locked(
                client,
                scenes,
                images_dir,
                log,
                should_stop,
                abort_retried=False,
                on_scene_ready=on_scene_ready,
                on_scene_generating=on_scene_generating,
            )
        finally:
            _ENGINE_GENERATE_LOCK.release()

    def _generate_timeout_seconds(self, n: int) -> float:
        """Keep a 20-minute floor in production; scale with batch size so 160 images
        are not cut off mid-download. Tests set GENERATE_TIMEOUT_SECONDS < 60."""
        n = max(1, int(n))
        video_mult = 3 if self.media_kind == "video" else 1
        base = GENERATE_TIMEOUT_SECONDS * video_mult
        if GENERATE_TIMEOUT_SECONDS < 60:
            return base
        per = _SECONDS_PER_VIDEO if self.media_kind == "video" else _SECONDS_PER_IMAGE
        return min(6 * 3600.0, max(base, n * per))

    def _is_agent_batch(self) -> bool:
        """An image batch sent in Flow agent mode (the engine decides per job whether it really uses the agent)."""
        return self.media_kind == "image" and str((self.flow_settings or {}).get("generationMode", "")).lower() == "agent"

    def _wait_for_agent_engine_idle(self, client, log: LogFn, should_stop: Optional[Callable[[], bool]]):
        """Agent batches: wait for an earlier batch to finish WITHOUT stopping or resetting it (it may still be making
        images). Returns (error or None, client). A dead connection is reconnected first, so the state read is live; a
        running flag with no account working for a while is a stale leftover and is cleared (nothing is in flight)."""
        t0 = time.monotonic()
        last_status = 0.0
        stale_since = None
        while True:
            if hasattr(client, "is_alive") and not client.is_alive():
                client = self.engine_manager.reconnect() or self.engine_manager.start()
            try:
                state = client.get_state()
            except Exception:
                state = {}
            if not state.get("running"):
                return None, client
            if should_stop is not None and should_stop():
                return "Cancelled.", client
            working = any(
                str(((a or {}).get("progress") or {}).get("status", "")) in ("running", "checking", "waiting", "login")
                for a in state.get("accounts") or []
            )
            now = time.monotonic()
            if not working:
                stale_since = stale_since or now
                if now - stale_since >= _AGENT_STALE_FLAG_SECONDS:
                    log("[FLOW] The engine says it is busy but no account is working — clearing that stale flag.")
                    try:
                        client.reset_generate()
                    except Exception:
                        pass
                    stale_since = None
            else:
                stale_since = None
            waited = now - t0
            if waited >= _AGENT_IDLE_WAIT_TIMEOUT:
                return (
                    "The Flow engine is still busy with an earlier Agent batch — nothing was sent for this scene. "
                    "Try again when that batch finishes."
                ), client
            if now - last_status >= _AGENT_STATUS_EVERY_SECONDS:
                log(f"[FLOW] Waiting for the earlier Agent batch to finish ({int(waited)}s) — it is not stopped or reset.")
                last_status = now
            time.sleep(1.0)

    def _wait_for_engine_idle(
        self,
        client,
        log: LogFn,
        should_stop: Optional[Callable[[], bool]],
    ) -> Optional[str]:
        """Return an error message, or None if the engine is idle and ready to GENERATE.

        A leftover Node sidecar (app relaunch without killing Flow) often stays
        `running: true` forever because STOP only sets stopAll. Soft-stop first,
        then FORCE_RESET so Retry can proceed instead of failing every scene.
        """
        t0 = time.monotonic()
        soft_stopped = False
        force_reset = False
        while True:
            try:
                busy = bool(client.get_state().get("running"))
            except Exception:
                busy = False
            if not busy:
                return None
            if should_stop is not None and should_stop():
                return "Cancelled."
            waited = time.monotonic() - t0
            if waited >= _SOFT_STOP_AFTER_SECONDS and not soft_stopped:
                log("[FLOW] Previous Flow batch still marked running — sending STOP...")
                try:
                    client.stop()
                except Exception:
                    pass
                soft_stopped = True
            if waited >= _FORCE_RESET_AFTER_SECONDS and not force_reset:
                log("[FLOW] Engine still busy after STOP — force-clearing stuck running flag...")
                try:
                    if hasattr(client, "force_stop"):
                        client.force_stop()
                    if hasattr(client, "reset_generate"):
                        client.reset_generate()
                except Exception:
                    pass
                force_reset = True
            if waited >= _IDLE_WAIT_TIMEOUT:
                # Last resort: one more reset, then proceed anyway — Node now queues
                # GENERATE, so a stale flag should not wipe the whole Retry batch.
                log("[FLOW] Engine idle wait timed out — resetting and continuing...")
                try:
                    if hasattr(client, "reset_generate"):
                        client.reset_generate()
                except Exception:
                    pass
                return None
            log("[FLOW] Waiting for the previous Flow batch to finish...")
            time.sleep(_IDLE_POLL_SECONDS)

    def _resolve_batch_locked(
        self,
        client,
        scenes: List[SceneRow],
        images_dir: Path,
        log: LogFn,
        should_stop: Optional[Callable[[], bool]],
        abort_retried: bool = False,
        on_scene_ready: Optional[Callable[[SceneRow, AssetResult], None]] = None,
        on_scene_generating: Optional[Callable[[SceneRow], None]] = None,
    ) -> Dict[str, AssetResult]:
        agent = self._is_agent_batch()
        if agent:
            idle_error, client = self._wait_for_agent_engine_idle(client, log, should_stop)
        else:
            idle_error = self._wait_for_engine_idle(client, log, should_stop)
        if idle_error:
            return {s.scene_number: self._fail(s, idle_error) for s in scenes}

        run_dir = self._new_run_dir(images_dir)
        batch_started_at = time.time()
        t_gen = time.monotonic()
        engine_root = client.get_info().get("downloadsRoot") or self._await_downloads_root(client)

        prompts = [s.prompt for s in scenes]
        kind_label = self.media_kind.upper()
        log(f"[FLOW] Sending {len(prompts)} {kind_label} prompt(s) to the Flow engine...")
        log(f"[FLOW] Run folder: {run_dir}")

        progress: Dict[int, dict] = {}
        early_placed: Dict[int, AssetResult] = {}
        done_event = threading.Event()
        terminal_error: List[str] = []
        generating_reported: set = set()
        prompt_activity_seen = threading.Event()
        replay_end: List[dict] = []

        placing: set = set()
        placing_lock = threading.Lock()

        def _try_place_early(idx: int, scene: SceneRow, progress_msg: dict) -> None:
            """Copy into assets/ as soon as Node finishes a scene — otherwise the
            folder stays empty until the whole 100+ prompt batch ends."""
            if not (
                progress_msg.get("status") == "done"
                or progress_msg.get("path")
                or progress_msg.get("file")
            ):
                return
            with placing_lock:  # several placers run at once: one scene is placed by one of them only
                if idx in early_placed or idx in placing:
                    return
                placing.add(idx)
            try:
                placed = self._resolve_one_result(
                    idx,
                    scene,
                    images_dir,
                    str(run_dir),
                    progress_msg,
                    log,
                    engine_root=engine_root,
                    batch_started_at=batch_started_at,
                )
                if placed.status == SceneStatus.READY:
                    early_placed[idx] = placed
                    if on_scene_ready is not None:
                        try:
                            on_scene_ready(scene, placed)
                        except Exception as exc:
                            log(f"[FLOW] Scene {scene.scene_number} ready callback failed: {exc}")
            except Exception as exc:
                log(f"[FLOW] Scene {scene.scene_number} early copy failed: {exc}")
            finally:
                with placing_lock:
                    placing.discard(idx)

        # Placing a finished image runs the scene's finishing work (Visual QA can take tens of seconds). On the connection's
        # own thread that blocks its keepalive replies until the socket drops (1011 keepalive ping timeout, reproduced), so it
        # runs on placer threads instead — several of them: with one, images from six accounts queued behind each other's
        # QA and a generated scene waited ~10 minutes to turn READY (2026-11-04).
        place_queue: "queue.Queue" = queue.Queue()
        place_worker: List[threading.Thread] = []

        def _placer() -> None:
            while True:
                job = place_queue.get()
                try:
                    if job is None:
                        return
                    _try_place_early(*job)
                except Exception as exc:
                    log(f"[FLOW] Scene placement failed: {exc}")
                finally:
                    place_queue.task_done()

        def place_early(idx: int, scene: SceneRow, progress_msg: dict) -> None:
            if not place_worker:
                for _ in range(_PLACER_THREADS):
                    t = threading.Thread(target=_placer, daemon=True, name="flow-placer")
                    t.start()
                    place_worker.append(t)
            place_queue.put((idx, scene, dict(progress_msg)))

        def on_message(msg: dict) -> None:
            mtype = msg.get("type")
            if mtype in ("BATCH_PROGRESS", "PROMPT_RESULT"):
                prompt_activity_seen.set()
            if mtype == "BATCH_PROGRESS":
                idx = msg.get("index")
                status = msg.get("status")
                worker = msg.get("label") or msg.get("accountId") or "worker"
                if idx is None or idx >= len(scenes):
                    return
                scene = scenes[idx]
                if status == "running":
                    body = (msg.get("message") or "")
                    if "ownload" in body:
                        log(f"[FLOW] {worker} -> Scene {scene.scene_number} downloading...")
                    else:
                        log(f"[FLOW] {worker} -> Scene {scene.scene_number} generating {self.media_kind}...")
                        # This is the true FLOW_IN_FLIGHT boundary — the moment this
                        # scene actually got a worker, not when the batch was queued.
                        # A per-scene generation watchdog must start counting from
                        # here, never from batch submission (see asset_manager.py /
                        # app.py's _set_scene_status wiring).
                        if idx not in generating_reported and on_scene_generating is not None:
                            generating_reported.add(idx)
                            try:
                                on_scene_generating(scene)
                            except Exception as exc:
                                log(f"[FLOW] Scene {scene.scene_number} generating callback failed: {exc}")
                elif status in ("done", "failed"):
                    progress[idx] = msg
                    if status == "failed":
                        log(f"[FLOW] {worker} -> Scene {scene.scene_number} failed: {msg.get('message')}")
                    else:
                        log(f"[FLOW] {worker} -> Scene {scene.scene_number} generated")
                        place_early(idx, scene, msg)
                elif status == "waiting":
                    body = (msg.get("message") or "")
                    if "rotat" in body.lower() or "rate" in body.lower() or "quota" in body.lower():
                        log(f"[FLOW] {worker} -> Scene {scene.scene_number}: {body}")
            elif mtype == "PROMPT_RESULT":
                idx = msg.get("index")
                if idx is not None and 0 <= idx < len(scenes):
                    prev = progress.get(idx) or {}
                    # Don't let an intermediate rate_limited wipe a later done/failed.
                    if prev.get("status") in ("done", "failed") and msg.get("status") == "rate_limited":
                        return
                    prev.update(msg)
                    # Normalize engine "error" into the message field the resolver reads.
                    if prev.get("status") in ("failed", "rate_limited") and not prev.get("message") and prev.get("error"):
                        prev["message"] = prev["error"]
                    progress[idx] = prev
                    if msg.get("status") == "rate_limited":
                        log(
                            f"[FLOW] Scene {scenes[idx].scene_number}: rate limited — "
                            f"rotating account…"
                        )
                    place_early(idx, scenes[idx], prev)
            elif mtype == "GENERATE_DONE":
                # Ignore a leftover batch's DONE (previous STOP/reset) so we
                # don't treat this run as finished before any prompt starts.
                reported = msg.get("outputDir") or msg.get("output_dir")
                if reported:
                    try:
                        if Path(str(reported)).resolve() != Path(run_dir).resolve():
                            return
                    except OSError:
                        pass
                done_event.set()
            elif mtype == "RUN_EVENTS_END" and agent:
                replay_end.append(msg)
            elif mtype == "STATE" and msg.get("generateError") and not msg.get("running"):
                # orchestrator.js's generate() returns EARLY (no GENERATE_DONE broadcast
                # at all) for "no signed-in accounts" / "no prompts" — this STATE push is
                # the only terminal signal in that case, so we must race on it too or hang
                # for the full timeout. Confirmed against the real engine (see report).
                err = str(msg["generateError"])
                terminal_error.append(err)
                low = err.lower()
                if "no signed-in" in low or "paste at least" in low:
                    done_event.set()

        # Subscribe BEFORE sending GENERATE so a fast engine response can't arrive
        # before we're listening for it.
        unsubscribe = client.subscribe(on_message)
        cancelled = False
        try:
            settings = {
                "imageCount": 1,
                "mediaKind": self.media_kind,
                **self.flow_settings,
                # Absolute path — relative paths break once the Node sidecar's
                # cwd differs (common in the Windows packaged .exe layout).
                "outputDir": str(run_dir.resolve()),
            }
            if self.confirm_resubmit:
                settings["confirmResubmitKeys"] = [str(s.scene_number) for s in scenes]
            client.generate(prompts, settings=settings, account_ids=self.account_ids, prompt_keys=[str(s.scene_number) for s in scenes])

            timeout_seconds = self._generate_timeout_seconds(len(scenes))
            deadline = time.monotonic() + timeout_seconds
            poll_seconds = 1.0
            timed_out = False
            stall_error: Optional[str] = None
            while not done_event.is_set():
                if self._batch_should_stop(should_stop, scenes):
                    log("[FLOW] Cancelling — sending STOP to the engine...")
                    client.stop()
                    cancelled = True
                    # Agent: requests already sent may still return and their images are saved for 30 s after Stop.
                    done_event.wait(timeout=_AGENT_STOP_WAIT_SECONDS if agent else 15)  # give it a moment to wind down gracefully
                    break
                is_alive = getattr(client, "is_alive", None)
                if agent and callable(is_alive) and is_alive() is False:
                    # A lost connection is not a failed batch. Reconnect to the same engine and ask for what was missed.
                    fresh = self.engine_manager.reconnect()
                    if fresh is not None:
                        unsubscribe()
                        client = fresh
                        unsubscribe = client.subscribe(on_message)
                        replay_end.clear()
                        try:
                            client.send({"type": "RUN_EVENTS", "outputDir": str(run_dir.resolve())})
                            # on_message (subscribed above, before the request) records the answer: a listener added only
                            # after sending could miss a fast reply and wait the full 20 s for nothing.
                            # Its own limit: reusing the batch's ``deadline`` here ended the whole batch 20 s after a reconnect.
                            replay_deadline = time.monotonic() + 20
                            while not replay_end and time.monotonic() < replay_deadline:
                                time.sleep(0.05)
                            if not replay_end:
                                raise FlowClientError("Timed out waiting for the Flow engine to respond.")
                            got = replay_end[-1]
                            log(f"[FLOW] Caught up on {got.get('count', 0)} result(s) sent while disconnected.")
                            if not got.get("running") and not done_event.is_set():
                                # The run ended while we were away (or the engine has no record of it): what it made is on
                                # disk and in the ledger; collect it below.
                                done_event.set()
                        except Exception as exc:
                            log(f"[FLOW] Could not ask the engine for missed results ({exc or type(exc).__name__}); "
                                "finished images are still collected from the run folder.")
                        continue
                    stall_error = (
                        "The Flow engine process stopped before this scene finished. Nothing was sent again: "
                        "Retry checks what Flow already made first."
                    )
                    break
                if callable(is_alive) and is_alive() is False:
                    log("[FLOW] Lost connection to the Flow engine — it stopped unexpectedly.")
                    stall_error = "The Flow engine stopped unexpectedly before this scene finished."
                    if self.media_kind == "video":
                        # A started video may still bill on Google's side.
                        stall_error += " It may still bill, so it was not resubmitted automatically — use Retry."
                    else:
                        stall_error += " Use Retry."
                    break
                if (
                    not prompt_activity_seen.is_set()
                    and time.monotonic() - t_gen > _NO_START_TIMEOUT_SECONDS
                ):
                    log(
                        f"[FLOW] The Flow engine hasn't started any prompt in "
                        f"{int(_NO_START_TIMEOUT_SECONDS)}s — stopping this batch."
                    )
                    try:
                        client.stop()
                    except Exception:
                        pass
                    stall_error = (
                        "The Flow engine never started this scene (its browser/accounts "
                        "didn't open). Use Retry."
                    )
                    break
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    timed_out = True
                    log(
                        "[FLOW] Timed out waiting for the Flow engine — "
                        "stopping it and keeping any scenes that already finished."
                    )
                    try:
                        client.stop()
                    except Exception:
                        pass
                    try:
                        if hasattr(client, "reset_generate"):
                            client.reset_generate()
                    except Exception:
                        pass
                    done_event.wait(timeout=5)
                    break
                done_event.wait(timeout=min(poll_seconds, remaining))

            if place_worker:
                place_queue.join()      # every finished image placed before the batch is collected
                for _ in place_worker:
                    place_queue.put(None)
            # Late flush: Node may still be writing the last file after DONE.
            if not cancelled:
                time.sleep(_BATCH_SETTLE_SECONDS)

            elapsed = time.monotonic() - t_gen
            if (
                not cancelled
                and not timed_out
                and stall_error is None
                and not abort_retried
                and self._abort_is_retryable(terminal_error)
                and self._looks_like_ghost_abort(scenes, progress, run_dir, elapsed)
            ):
                log(
                    "[FLOW] Engine finished instantly with no files "
                    "(leftover stop) — retrying this batch once..."
                )
                try:
                    client.stop()
                except Exception:
                    pass
                try:
                    if hasattr(client, "reset_generate"):
                        client.reset_generate()
                except Exception:
                    pass
                unsubscribe()
                unsubscribe = lambda: None
                return self._resolve_batch_locked(
                    client,
                    scenes,
                    images_dir,
                    log,
                    should_stop,
                    abort_retried=True,
                    on_scene_ready=on_scene_ready,
                    on_scene_generating=on_scene_generating,
                )

            timeout_error = (
                "Timed out waiting for the Flow engine to finish generating. "
                "Finished scenes were kept — use Retry on the rest."
            )
            if stall_error is not None:
                fallback = stall_error
            elif timed_out or (not done_event.is_set() and not cancelled):
                fallback = timeout_error
            elif terminal_error and not progress and self._count_run_media(run_dir) == 0:
                return {s.scene_number: self._fail(s, terminal_error[0]) for s in scenes}
            else:
                fallback = None

            return self._collect_batch_results(
                scenes,
                images_dir,
                str(run_dir),
                progress,
                log,
                engine_root=engine_root,
                batch_started_at=batch_started_at,
                cancelled=cancelled,
                should_stop=should_stop,
                fallback_error=fallback,
                early_placed=early_placed,
            )
        finally:
            unsubscribe()

    def _await_downloads_root(self, client, timeout: float = 5.0) -> Optional[str]:
        try:
            msg = client.wait_for(lambda m: m.get("type") == "INFO", timeout=timeout)
            return msg.get("downloadsRoot")
        except FlowClientError:
            return None

    def _new_run_dir(self, images_dir: Path) -> Path:
        """Per-project, per-batch folder so leftover Flow_Images/001.png cannot leak in."""
        stamp = time.strftime("%Y%m%d-%H%M%S")
        run_id = f"{self.media_kind}_{stamp}_{uuid.uuid4().hex[:8]}"
        images = Path(images_dir).resolve()
        # Normal layout: <project>/assets → <project>/flow/runs/<id>
        run_dir = images.parent / "flow" / "runs" / run_id
        try:
            run_dir.mkdir(parents=True, exist_ok=True)
            return run_dir
        except OSError:
            # Tests / odd paths (e.g. /tmp) — keep the run folder next to the assets.
            run_dir = images / ".flow_runs" / run_id
            run_dir.mkdir(parents=True, exist_ok=True)
            return run_dir

    def _count_run_media(self, run_dir: Path) -> int:
        ext = _EXT_BY_KIND[self.media_kind]
        n = 0
        try:
            root = Path(run_dir)
            if not root.is_dir():
                return 0
            for p in root.rglob(f"*.{ext}"):
                if self._usable_media_file(p):
                    n += 1
        except OSError:
            pass
        return n

    @staticmethod
    def _abort_is_retryable(terminal_error: List[str]) -> bool:
        if not terminal_error:
            return True
        msg = (terminal_error[0] or "").lower()
        if "no signed-in" in msg or "paste at least" in msg:
            return False
        return "before any prompt" in msg

    def _looks_like_ghost_abort(
        self,
        scenes: List[SceneRow],
        progress: Dict[int, dict],
        run_dir: Path,
        elapsed: float,
    ) -> bool:
        if len(scenes) < _ABORT_RETRY_MIN_SCENES:
            return False
        if elapsed > _ABORT_RETRY_MAX_ELAPSED:
            return False
        for msg in progress.values():
            if msg.get("status") in ("done", "failed") or msg.get("path") or msg.get("file"):
                return False
        return self._count_run_media(run_dir) == 0

    @staticmethod
    def _missing_download_error(progress_msg: Optional[dict]) -> str:
        """Prefer a specific reason over the old generic 'not downloaded' line."""
        if progress_msg and progress_msg.get("status") == "failed":
            return (
                progress_msg.get("message")
                or progress_msg.get("error")
                or "Flow generation failed."
            )
        if not progress_msg:
            return (
                "Flow finished without running or downloading this scene "
                "(engine aborted early). Retry this scene."
            )
        if progress_msg.get("status") == "done" or progress_msg.get("path") or progress_msg.get("file"):
            return (
                "Flow reported this scene done but the file is missing on disk. "
                "Retry this scene."
            )
        return (
            "Flow did not download this scene "
            "(not using leftover clips). Retry this scene."
        )

    def _collect_batch_results(
        self,
        scenes: List[SceneRow],
        images_dir: Path,
        run_dir: str,
        progress: Dict[int, dict],
        log: LogFn,
        *,
        engine_root: Optional[str],
        batch_started_at: Optional[float],
        cancelled: bool,
        should_stop: Optional[Callable[[], bool]],
        fallback_error: Optional[str],
        early_placed: Optional[Dict[int, AssetResult]] = None,
    ) -> Dict[str, AssetResult]:
        """Always try disk pickup first — files may exist even if BATCH_PROGRESS
        never arrived (or the wait loop timed out) — INCLUDING for a scene that
        was cancelled (per-scene timeout/Stop), since cancellation is a request
        to stop WAITING, not a promise that nothing was actually produced. A
        scene already reported READY via on_scene_ready (``early``) must never
        be re-evaluated here at all: once a result reaches the caller as
        COMPLETE, a later cleanup pass must not downgrade it to CANCELLED —
        state transitions are monotonic. See the root-cause report: a per-scene
        watchdog cancelling ONE slow scene stops the whole Flow engine batch
        (Flow has no true per-prompt cancel — see _batch_should_stop), and the
        STOP can race a scene that had already finished generating: the file
        lands on disk (or was already copied via _try_place_early) at almost
        the same moment the cancel flag is set. The old code checked
        "cancelled?" BEFORE checking for either an early result or a file on
        disk, so a genuinely successful scene silently became CANCELLED — the
        file stayed on disk (nothing here deletes it) but the persisted result
        said otherwise, which is exactly "state says PROCESSING/CANCELLED while
        a valid output already exists."""
        results: Dict[str, AssetResult] = {}
        early = early_placed or {}
        for idx, scene in enumerate(scenes):
            prior = early.get(idx)
            if prior is not None and prior.status == SceneStatus.READY and prior.path:
                # Already reported complete to the caller — never re-evaluate,
                # never let a stop/cancel flag downgrade it.
                results[scene.scene_number] = prior
                continue
            msg = progress.get(idx)
            resolved = self._resolve_one_result(
                idx,
                scene,
                images_dir,
                run_dir,
                msg,
                log,
                engine_root=engine_root,
                batch_started_at=batch_started_at,
            )
            if resolved.status == SceneStatus.READY:
                results[scene.scene_number] = resolved
                continue
            if self._scene_stopped(scene.scene_number):
                # No valid output was actually found on disk for this scene —
                # NOW cancellation is the correct, honest explanation.
                results[scene.scene_number] = AssetResult(
                    scene.scene_number, None, None, self.source,
                    SceneStatus.CANCELLED, error="Cancelled.",
                )
                continue
            if msg and msg.get("status") == "failed":
                results[scene.scene_number] = self._fail(
                    scene,
                    msg.get("message") or msg.get("error") or "Flow generation failed.",
                )
                continue
            if msg and msg.get("status") == "rate_limited":
                results[scene.scene_number] = self._fail(
                    scene,
                    msg.get("message")
                    or msg.get("error")
                    or "Rate limit / quota persists on all signed-in accounts — skipping",
                )
                continue
            if idx not in progress and cancelled:
                # `cancelled` alone doesn't say WHY the batch stopped — that
                # could be this whole batch's own should_stop() (e.g. a
                # "Cancel All" run-level abort: every unstarted scene here
                # is genuinely cancelled, not just interrupted) or only a
                # sibling scene's should_stop_scene (this scene wasn't
                # itself told to stop, it just got caught in the STOP sent
                # for that sibling). Re-checking should_stop() here — cheap,
                # idempotent — disambiguates the two instead of always
                # reporting the sibling-interruption case.
                if should_stop is not None and should_stop():
                    results[scene.scene_number] = AssetResult(
                        scene.scene_number, None, None, self.source,
                        SceneStatus.CANCELLED, error="Cancelled.",
                    )
                else:
                    results[scene.scene_number] = AssetResult(
                        scene.scene_number, None, None, self.source,
                        SceneStatus.FAILED,
                        error="Interrupted when another scene in this batch was stopped. Use Retry.",
                    )
                continue
            if fallback_error:
                results[scene.scene_number] = self._fail(scene, fallback_error)
            else:
                results[scene.scene_number] = resolved
        return results

    def _resolve_one_result(
        self,
        idx: int,
        scene: SceneRow,
        images_dir: Path,
        downloads_root: str,
        progress_msg: Optional[dict],
        log: LogFn,
        *,
        engine_root: Optional[str] = None,
        batch_started_at: Optional[float] = None,
    ) -> AssetResult:
        found = self._find_generated_file(
            downloads_root,
            idx,
            progress_msg=progress_msg,
            engine_root=engine_root,
            batch_started_at=batch_started_at,
        )
        if found is None:
            return self._fail(scene, self._missing_download_error(progress_msg))

        # Hard content check — don't trust the filename's extension alone. If the
        # engine ever downloads the wrong media kind (e.g. a routing bug sends an
        # image job for a video scene), this must fail loudly, not silently accept
        # a picture as this scene's video.
        actual_kind = sniff_media_kind(found)
        if actual_kind is not None and actual_kind != self.media_kind:
            return self._fail(
                scene,
                f"Flow returned a {actual_kind} for a {self.media_kind} scene "
                f"(expected {self.media_kind.upper()}, got {actual_kind.upper()}) — not using it.",
            )

        target = self._place_in_images_dir(found, images_dir, scene.scene_number)
        log(f"[FLOW] Scene {scene.scene_number} -> saved {target.name}")
        return AssetResult(
            scene_number=scene.scene_number,
            path=target,
            media_type=_MEDIA_TYPE_BY_KIND[self.media_kind],
            source=self.source,
            status=SceneStatus.READY,
            metadata={"prompt": scene.prompt, "provider": "flow", "media_kind": self.media_kind},
        )

    @staticmethod
    def _usable_media_file(path: Path) -> bool:
        try:
            return path.is_file() and path.stat().st_size > 64
        except OSError:
            return False

    @classmethod
    def _wait_usable_media_file(cls, path: Path, *, attempts: int = 1) -> bool:
        """Windows Defender / AV often locks a just-written file for a moment —
        Node already saved it, but Python's first is_file()/size check fails."""
        if attempts < 1:
            attempts = 1
        for i in range(attempts):
            if cls._usable_media_file(path):
                return True
            if i + 1 < attempts:
                time.sleep(0.35)
        return False

    @staticmethod
    def _file_is_from_this_batch(path: Path, batch_started_at: Optional[float]) -> bool:
        if batch_started_at is None:
            return True
        # Windows FAT/exFAT and some AV rewrite mtimes; keep a wide skew so a
        # real download from this run is not treated as a leftover.
        skew = 120.0 if sys.platform == "win32" else 5.0
        try:
            return path.stat().st_mtime >= (batch_started_at - skew)
        except OSError:
            return False

    @classmethod
    def _newest_named_under(
        cls,
        root: Path,
        name: str,
        batch_started_at: Optional[float],
        *,
        require_batch_mtime: bool = True,
    ) -> Optional[Path]:
        if not root.is_dir():
            return None
        matches = []
        for p in root.glob(f"*/{name}"):
            if not cls._usable_media_file(p):
                continue
            if require_batch_mtime and not cls._file_is_from_this_batch(p, batch_started_at):
                continue
            matches.append(p)
        if not matches:
            return None
        return max(matches, key=lambda p: p.stat().st_mtime)

    def _find_generated_file(
        self,
        downloads_root: str,
        global_index: int,
        *,
        progress_msg: Optional[dict] = None,
        engine_root: Optional[str] = None,
        batch_started_at: Optional[float] = None,
    ) -> Optional[Path]:
        """Prefer the exact path this batch just saved. Never accept a leftover
        `001.png` from a previous project's shared Flow_Images dump."""
        ext = _EXT_BY_KIND[self.media_kind]
        name = f"{global_index + 1:03d}.{ext}"
        # Per-batch run folders are unique — mtime gating is only needed when
        # falling back to the shared ~/Downloads/Flow_Images dump.
        win_retries = 6 if sys.platform == "win32" else 1

        raw = ""
        if progress_msg:
            raw = str(progress_msg.get("path") or progress_msg.get("file") or "").strip()
        if raw:
            # Node on Windows may emit mixed separators; Path handles both, but
            # normalize anyway so exists() checks are consistent.
            reported = Path(raw)
            if self._wait_usable_media_file(reported, attempts=win_retries):
                return reported
            try:
                alt = Path(downloads_root) / reported.name
                if self._wait_usable_media_file(alt, attempts=win_retries):
                    return alt
                # Account subfolder: <run>/<account-label>/001.png
                nested = self._newest_named_under(
                    Path(downloads_root), reported.name, batch_started_at,
                    require_batch_mtime=False,
                )
                if nested is not None:
                    return nested
            except OSError:
                pass

        run_hit = self._newest_named_under(
            Path(downloads_root), name, batch_started_at, require_batch_mtime=False,
        )
        if run_hit is not None:
            return run_hit

        # Wider search under this run folder only (safe — folder is unique).
        try:
            root = Path(downloads_root)
            if root.is_dir():
                for p in root.rglob(name):
                    if self._usable_media_file(p):
                        return p
        except OSError:
            pass

        # Older engines ignore outputDir and still write to ~/Downloads/Flow_Images.
        # That folder is shared across projects — keep a batch mtime gate there.
        if engine_root:
            engine_path = Path(engine_root)
            try:
                same_run = engine_path.resolve() == Path(downloads_root).resolve()
            except OSError:
                same_run = False
            if not same_run:
                return self._newest_named_under(
                    engine_path, name, batch_started_at, require_batch_mtime=True,
                )
        return None

    @staticmethod
    def _place_in_images_dir(src: Path, images_dir: Path, scene_number: str) -> Path:
        n = int(str(scene_number).strip())
        target = Path(images_dir) / f"{n:03d}{src.suffix.lower()}"
        try:
            if src.resolve() == target.resolve():
                return target
        except OSError:
            pass
        shutil.copy2(src, target)
        return target

    def _fail(self, scene: SceneRow, error: str) -> AssetResult:
        return AssetResult(
            scene_number=scene.scene_number,
            path=None,
            media_type=None,
            source=self.source,
            status=SceneStatus.FAILED,
            error=error,
        )
