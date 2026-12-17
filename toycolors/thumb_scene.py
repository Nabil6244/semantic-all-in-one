"""Thumbnail still for Toy Vehicles videos, composed like the genre's best thumbnails (studied 2026-12-17):
no text, low close camera, the hero truck big in the front left, the rest in a diagonal line behind it,
big coloured balls in the foreground, every face turned to the viewer.

blender -b -P toycolors/thumb_scene.py -- THUMB.json OUT.png [--fast]
THUMB.json: {"cast": [{"id", "kind", "colour", "x", "y"}], "balls": [{"colour", "x", "y", "r"}],
             "camera": {"loc": [x, y, z], "aim": [x, y, z], "lens": 28}}
"""
import json
import math
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from toycolors import kit, story_actions as A, toy  # noqa: E402
from toycolors.templates import look  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:]
spec = json.load(open(argv[0]))
out = os.path.abspath(argv[1])
bpy.ops.wm.read_factory_settings(use_empty=True)
os.environ.setdefault("TOY_SAMPLES", "16" if "--fast" in argv else "64")
sc = kit.setup_render(fast="--fast" in argv)
A.build_set(spec.get("set", "park"))
cam = spec["camera"]
cx, cy = cam["loc"][0], cam["loc"][1]
for c in spec["cast"]:                                  # each truck turns its nose towards the camera
    c = dict(c)
    yaw = math.degrees(math.atan2(cy - c["y"], cx - c["x"])) + c.get("turn", 0)
    c["yaw"] = yaw
    v = A.build_cast({"cast": [c]})[c["id"]]
    look(v, 0, c.get("pitch", -4), 0)
rng = __import__("random").Random(3)
for i, b in enumerate(spec.get("balls", [])):
    ob = toy.ball(A.COL[b["colour"]], (b["x"], b["y"], b.get("r", 0.5)), r=b.get("r", 0.5), name=f"tb{i}")
    ob.rotation_euler = (rng.uniform(0, 6), rng.uniform(0, 6), rng.uniform(0, 6))
kit.camera(tuple(cam["loc"]), tuple(cam["aim"]), lens=cam.get("lens", 28))
toy.grade()
sc.frame_set(1)
sc.render.image_settings.file_format = "PNG"
sc.render.filepath = out
bpy.ops.render.render(write_still=True)
