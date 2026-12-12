"""Still lineup of every animal + the 5 piglets (look check). blender -b -P toddler_find5/sheet_animals.py -- out.png"""
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bpy
from toycolors import kit, toy
from toddler_find5 import animals

bpy.ops.wm.read_factory_settings(use_empty=True)
kit.setup_render(fast=True)
toy.grade()
kit.park_world(grass_radius=10, density=10, trees=10)
toy.lights()
out = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "toddler_find5/out/animals.png"
row = [("cow", -5.2), ("horse", -3.0), ("sheep", -1.0), ("dog", 0.6), ("hen", 2.0), ("duck", 3.2)]
for k, y in row:
    animals.make(k, loc=(0, y, 0), yaw=math.radians(-25))
for i, c in enumerate(animals.BOWS):
    animals.make("piglet", loc=(2.4, -2.4 + i * 1.15, 0), yaw=math.radians(-20), bow=c)
kit.camera((9.5, -1.0, 2.6), (0, -0.6, 0.8), lens=30)
bpy.context.scene.render.filepath = os.path.abspath(out)
bpy.ops.render.render(write_still=True)
