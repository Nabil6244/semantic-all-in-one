"""Still of the farm set with a piglet at every hiding spot (peek position) + the farm animals. Look check."""
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bpy
from toycolors import kit, toy
from toddler_find5 import animals, farm

bpy.ops.wm.read_factory_settings(use_empty=True)
kit.setup_render(fast=True)
toy.grade()
spots, props = farm.build()
for i, s in enumerate(spots.values()):
    animals.make("piglet", loc=s.peek, yaw=math.radians(-90), bow=animals.BOWS[i])
for k, loc in [("cow", (-7.5, 5.0, 0)), ("horse", (6.5, 5.5, 0)), ("sheep", (-4.5, 4.6, 0)),
               ("hen", (2.2, 1.5, 0)), ("duck", (-1.6, -1.6, 0)), ("dog", (1.4, -2.2, 0))]:
    animals.make(k, loc=loc, yaw=math.radians(-90))
kit.camera((0, -13.5, 5.0), (0, 1.5, 1.0), lens=28)
out = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "toddler_find5/out/farm.png"
bpy.context.scene.render.filepath = os.path.abspath(out)
bpy.ops.render.render(write_still=True)
