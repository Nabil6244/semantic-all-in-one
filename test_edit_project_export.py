#!/usr/bin/env python3
"""Phase A: silent edit_project/ package export + cleanup coupling."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from edit_project_export import (
    FORMAT_ID,
    FORMAT_VERSION,
    delete_edit_project,
    export_edit_project,
    export_enabled,
)
from project_workspace import create_project


def _write(path: Path, data: bytes = b"x" * 64) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


class TestExportEnabled(unittest.TestCase):
    def test_default_on(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SYT_EXPORT_EDIT_PROJECT", None)
            self.assertTrue(export_enabled(None))
            self.assertTrue(export_enabled({}))

    def test_env_off(self):
        with mock.patch.dict(os.environ, {"SYT_EXPORT_EDIT_PROJECT": "0"}):
            self.assertFalse(export_enabled(None))

    def test_settings_off(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SYT_EXPORT_EDIT_PROJECT", None)
            self.assertFalse(export_enabled({"export_edit_project": False}))


class TestEditProjectExport(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="edit_proj_"))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))
        self.ws = create_project("Edit Project Test", projects_root=self.tmp)
        # Scene media: still + video
        self.img = _write(self.ws.assets_dir / "001.jpg", b"JPEGFAKE" + b"1" * 100)
        self.vid = _write(self.ws.assets_dir / "002.mp4", b"ftypmp42" + b"2" * 200)
        self.vo = _write(self.ws.audio_dir / "narration.wav", b"RIFF" + b"V" * 300)
        self.sfx = _write(self.tmp / "whoosh.wav", b"SFX" + b"3" * 80)
        self.aligned = [
            {"scene_number": "1", "script_segment": "Hello one.", "start_time": 0.0, "end_time": 5.0},
            {"scene_number": "2", "script_segment": "Hello two.", "start_time": 5.0, "end_time": 10.0},
        ]
        self.config = {
            "audio_path": self.vo,
            "images_dir": self.ws.assets_dir,
            "resolution": "1280x720",
            "zoom": True,
            "zoom_amount": 0.12,
            "captions": False,
            "caption_style": "classic",
            "bg_path": None,
            "hybrid_style": False,
            "enoch_template": False,
        }

    def test_export_writes_package(self):
        ok = export_edit_project(
            workspace=self.ws,
            aligned=self.aligned,
            audio_end=10.0,
            config=self.config,
            transition_map={"2": "crossfade"},
            camera_map={"1": "zoom_in", "2": "static"},
            sfx_events=[
                {
                    "type": "scene_beat",
                    "category": "whoosh",
                    "sfx_id": "whoosh_1",
                    "start": 4.8,
                    "duration": 0.6,
                    "volume": 0.8,
                    "file": str(self.sfx),
                }
            ],
            voiceover_path=self.vo,
            log=lambda m: None,
        )
        self.assertTrue(ok)
        root = self.ws.edit_project_dir
        self.assertTrue(root.is_dir())
        project = json.loads((root / "project.json").read_text(encoding="utf-8"))
        self.assertEqual(project["format_id"], FORMAT_ID)
        self.assertEqual(project["format_version"], FORMAT_VERSION)
        self.assertEqual(project["duration"], 10.0)
        self.assertEqual(project["resolution"], "1280x720")

        timeline = json.loads((root / "timeline.json").read_text(encoding="utf-8"))
        self.assertEqual(timeline["audio_end"], 10.0)
        self.assertTrue(timeline["tracks"])
        self.assertTrue(timeline["clips"])
        # Voiceover spine
        vo_clips = [c for c in timeline["clips"] if c["track_id"] == "t_voiceover"]
        self.assertEqual(len(vo_clips), 1)
        self.assertEqual(vo_clips[0]["start"], 0.0)
        self.assertEqual(vo_clips[0]["end"], 10.0)
        # Visuals + motion / transition
        visual = [
            c for c in timeline["clips"] if c["track_id"] in ("t_video", "t_image")
        ]
        self.assertGreaterEqual(len(visual), 2)
        with_motion = [c for c in visual if c.get("motion")]
        self.assertTrue(with_motion)
        with_xfade = [
            c
            for c in visual
            if (c.get("transition_in") or {}).get("type") == "crossfade"
        ]
        self.assertTrue(with_xfade)
        # SFX
        sfx_clips = [c for c in timeline["clips"] if c["track_id"] == "t_sfx"]
        self.assertEqual(len(sfx_clips), 1)
        self.assertAlmostEqual(sfx_clips[0]["start"], 4.8, places=2)

        manifest = json.loads((root / "media" / "manifest.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(manifest), 3)  # vo + 2 scenes (+ sfx)
        for rec in manifest:
            media_path = root / "media" / rec["rel_path"]
            self.assertTrue(media_path.is_file(), rec["rel_path"])
            self.assertEqual(len(rec["sha256"]), 64)

    def test_export_never_raises(self):
        # Broken workspace still returns False without raising
        bad = mock.Mock()
        bad.root = Path("/nonexistent/no_perm_hopefully")
        bad.edit_project_dir = Path("/nonexistent/no_perm_hopefully/edit_project")
        bad.project_id = "x"
        bad.title = "x"
        ok = export_edit_project(
            workspace=bad,
            aligned=[],
            audio_end=1.0,
            config={"audio_path": "/nope.wav", "images_dir": "/nope"},
            log=lambda m: None,
        )
        self.assertFalse(ok)

    def test_kill_switch_skips(self):
        with mock.patch.dict(os.environ, {"SYT_EXPORT_EDIT_PROJECT": "0"}):
            ok = export_edit_project(
                workspace=self.ws,
                aligned=self.aligned,
                audio_end=10.0,
                config=self.config,
                voiceover_path=self.vo,
                log=lambda m: None,
            )
            self.assertFalse(ok)
            self.assertFalse(self.ws.edit_project_dir.exists())

    def test_delete_edit_project(self):
        export_edit_project(
            workspace=self.ws,
            aligned=self.aligned,
            audio_end=10.0,
            config=self.config,
            voiceover_path=self.vo,
            log=lambda m: None,
        )
        self.assertTrue(self.ws.edit_project_dir.is_dir())
        self.assertTrue(delete_edit_project(self.ws))
        self.assertFalse(self.ws.edit_project_dir.exists())

    def test_cleanup_assets_also_removes_edit_project(self):
        from downloaded_assets import delete_downloaded_assets, scan_downloaded_assets

        export_edit_project(
            workspace=self.ws,
            aligned=self.aligned,
            audio_end=10.0,
            config=self.config,
            voiceover_path=self.vo,
            log=lambda m: None,
        )
        # Seed a pipeline asset so cleanup has something to do
        pipe = _write(self.ws.assets_dir / "003.mp4", b"PIPE" * 20)
        (self.ws.assets_dir / ".asset_manifest.json").write_text(
            json.dumps(
                {
                    "003": {
                        "source": "stock_video",
                        "status": "complete",
                        "local_path": str(pipe),
                    }
                }
            ),
            encoding="utf-8",
        )
        _write(self.ws.stock_dir / "scene_003.mp4", b"sm" * 10)
        report = scan_downloaded_assets(self.ws)
        delete_downloaded_assets(self.ws, confirm=True, report=report)
        self.assertFalse(self.ws.edit_project_dir.exists())


if __name__ == "__main__":
    unittest.main()
