"""Scene file lookup follows the asset manifest, and arranging never writes over a made project's scene files."""
import json
import tempfile
import unittest
from pathlib import Path

import video_generator as vg


class SceneFileLookupTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def _manifest(self, **recs):
        (self.dir / ".asset_manifest.json").write_text(json.dumps(
            {k: {"local_path": str(self.dir / v)} for k, v in recs.items()}))

    def test_manifest_clip_beats_leftover_still(self):
        (self.dir / "001.jpg").write_bytes(b"x")
        (self.dir / "001.mp4").write_bytes(b"x")
        self._manifest(**{"001": "001.mp4"})
        self.assertEqual(vg.find_image_for_scene(self.dir, "1").name, "001.mp4")
        self.assertEqual(vg.find_image_for_scene(self.dir, "1", vg.build_scene_media_index(self.dir)).name, "001.mp4")

    def test_image_first_without_manifest(self):
        (self.dir / "002.jpg").write_bytes(b"x")
        (self.dir / "002.mp4").write_bytes(b"x")
        self.assertEqual(vg.find_image_for_scene(self.dir, "2").name, "002.jpg")
        self.assertEqual(vg.build_scene_media_index(self.dir)["002"].name, "002.jpg")

    def test_missing_manifest_file_falls_back(self):
        (self.dir / "003.jpg").write_bytes(b"x")
        self._manifest(**{"003": "003.mp4"})
        self.assertEqual(vg.find_image_for_scene(self.dir, "3").name, "003.jpg")


class ArrangeImagesTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def test_made_project_is_not_renumbered(self):
        (self.dir / "001.mp4").write_bytes(b"real")
        sub = self.dir / "old"
        sub.mkdir()
        (sub / "x.jpg").write_bytes(b"stale")
        vg.arrange_images(self.dir)
        self.assertEqual((self.dir / "001.mp4").read_bytes(), b"real")
        self.assertFalse((self.dir / "001.jpg").exists())
        self.assertTrue((sub / "x.jpg").exists())

    def test_underscore_folders_are_ignored(self):
        sub = self.dir / "_replaced"
        sub.mkdir()
        (sub / "a.jpg").write_bytes(b"x")
        vg.arrange_images(self.dir)
        self.assertTrue((sub / "a.jpg").exists())
        self.assertFalse((self.dir / "001.jpg").exists())

    def test_fresh_folder_still_arranged(self):
        for name in ("1", "2"):
            (self.dir / name).mkdir()
            (self.dir / name / "a.png").write_bytes(name.encode())
        vg.arrange_images(self.dir)
        self.assertEqual((self.dir / "001.png").read_bytes(), b"1")
        self.assertEqual((self.dir / "002.png").read_bytes(), b"2")


if __name__ == "__main__":
    unittest.main()
