"""Toy farm set for the toddler "Find the 5" videos (Blender). Built once, reused by every farm video.

    from toddler_find5 import farm
    spots = farm.build()          # sunny park world + barn, fence, gate, hay, buckets, trough, mud, bushes
    s = spots["hay"]              # s.hide: where a piglet hides (fully covered), s.peek: where it pops out to,
                                  # s.look: a camera aim point for the "where is it?" shot, s.hint: what wiggles

Spots are in the order the piglets are found in video 1 (hay, buckets, barn door, bush, mud), but any video can
pick any spot. Ground is z=0, the barn's door faces -Y (toward the default camera at -Y).
"""
import math
from dataclasses import dataclass, field

import bpy

from toycolors import kit, toy


@dataclass
class Spot:
    name: str
    hide: tuple          # piglet root while hidden
    peek: tuple          # piglet root when it pops out
    look: tuple          # camera aim for this spot
    hint: list = field(default_factory=list)   # objects that wiggle before the reveal


def _mat(name, rgb, rough=0.45):
    return toy.plastic(name, rgb, rough=rough)


def barn(loc=(0, 6.0, 0)):
    red = _mat("barn_red", (0.78, 0.08, 0.06), 0.55)
    white = _mat("barn_white", (0.97, 0.95, 0.9), 0.5)
    roof = _mat("barn_roof", (0.32, 0.26, 0.24), 0.7)
    x, y, z = loc
    root = kit.empty("barn", loc)
    toy.sbox("barn_body", (0, 0, 1.6), (5.0, 4.0, 3.2), red, 0.12, root)
    # gable roof: two slabs
    for s in (-1, 1):
        slab = kit.box("roof", (s * 1.35, 0, 3.75), (3.1, 4.5, 0.22), roof, 0.05, root, rot=(0, s * math.radians(-38), 0))
        toy.soft(slab, 1)
    gable = bpy.data.meshes.new("gable")
    gable.from_pydata([(-2.5, -2.0, 3.2), (2.5, -2.0, 3.2), (0, -2.0, 5.15), (-2.5, 2.0, 3.2), (2.5, 2.0, 3.2), (0, 2.0, 5.15)],
                      [], [(0, 1, 2), (3, 5, 4), (0, 3, 4, 1), (1, 4, 5, 2), (2, 5, 3, 0)])
    g = bpy.data.objects.new("gable", gable)
    bpy.context.scene.collection.objects.link(g)
    g.data.materials.append(red)
    g.parent = root
    # big double door (left leaf opens on its hinge for the peek), white X trim
    doors = []
    for s in (-1, 1):
        hinge = kit.empty("door_hinge", (s * 1.0, -2.03, 0), root)
        leaf = toy.sbox("door", (-s * 0.5, 0, 1.1), (1.0, 0.1, 2.2), red, 0.04, hinge)
        for a in (1, -1):
            kit.box("door_x", (-s * 0.5, -0.06, 1.1), (0.1, 0.04, 2.3), white, 0.02, hinge, rot=(0, a * 0.42, 0))
        kit.box("door_frame", (-s * 0.5, -0.06, 2.2), (1.05, 0.05, 0.1), white, 0.02, hinge)
        doors.append(hinge)
    kit.box("loft", (0, -2.04, 3.85), (1.0, 0.06, 0.8), white, 0.03, root)
    for s in (-1, 1):                                               # white corner trim
        kit.box("trim", (s * 2.5, -2.0, 1.6), (0.14, 0.14, 3.2), white, 0.03, root)
    return root, doors


def hay_bale(loc, rot_z=0.0, r=0.55, length=1.2):
    hay = kit.ramp_mat("hay", (0.86, 0.66, 0.22), (0.98, 0.82, 0.38), scale=6.0, rough=0.9)
    ob = kit.cyl("hay_bale", loc, r, length, hay, verts=32, rot=(math.pi / 2, 0, rot_z), bevel=0.08)
    band = _mat("hay_band", (0.55, 0.32, 0.12))
    for s in (-0.3, 0.3):
        kit.cyl("hay_band", (0, s * length, 0), r + 0.01, 0.05, band, verts=32, rot=(math.pi / 2, 0, 0), parent=ob)
    return ob


def bucket(loc, rgb):
    m = _mat("bucket", rgb, 0.3)
    root = kit.empty("bucket", loc)
    bpy.ops.mesh.primitive_cone_add(vertices=32, radius1=0.26, radius2=0.33, depth=0.5, location=(0, 0, 0.25))
    ob = bpy.context.object
    ob.name = "bucket_m"
    ob.data.materials.append(m)
    so = ob.modifiers.new("shell", "SOLIDIFY")
    so.thickness = 0.03
    ob.parent = root
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.normal.z > 0.9], context="FACES")   # open top = a pail
    bm.to_mesh(ob.data)
    bm.free()
    for p in ob.data.polygons:
        p.use_smooth = True
    cu = bpy.data.curves.new("handle", "CURVE")
    cu.dimensions, cu.bevel_depth = "3D", 0.012
    sp = cu.splines.new("NURBS")
    sp.points.add(4)
    for p, a in zip(sp.points, range(5)):
        t = math.pi * a / 4
        p.co = (0.33 * math.cos(t), 0, 0.5 + 0.22 * math.sin(t), 1)
    sp.use_endpoint_u = True
    h = bpy.data.objects.new("handle", cu)
    bpy.context.scene.collection.objects.link(h)
    h.data.materials.append(kit.chrome())
    h.parent = root
    return root


def fence(x0, x1, y, posts=8, gate_at=None):
    wood = _mat("fence_wood", (0.96, 0.94, 0.88), 0.55)
    n = posts
    objs = []
    for i in range(n):
        x = x0 + (x1 - x0) * i / (n - 1)
        if gate_at is not None and abs(x - gate_at) < 0.9:
            continue
        objs.append(kit.box("post", (x, y, 0.55), (0.14, 0.14, 1.1), wood, 0.03))
    for z in (0.45, 0.85):
        segs = [(x0, gate_at - 0.75), (gate_at + 0.75, x1)] if gate_at is not None else [(x0, x1)]
        for a, b in segs:
            objs.append(kit.box("rail", ((a + b) / 2, y, z), (b - a, 0.08, 0.12), wood, 0.02))
    gate = None
    if gate_at is not None:
        gate = kit.empty("gate_hinge", (gate_at - 0.75, y, 0))
        gm = _mat("gate", (0.62, 0.36, 0.16), 0.6)
        for z in (0.3, 0.6, 0.9):
            kit.box("gate_bar", (0.75, 0, z), (1.5, 0.08, 0.1), gm, 0.02, gate)
        for x in (0.05, 0.75, 1.45):
            kit.box("gate_post", (x, 0, 0.6), (0.1, 0.08, 1.0), gm, 0.02, gate)
    return objs, gate


def bush(loc, s=1.0, seed=0):
    import random
    rng = random.Random(seed)
    leaf = kit.ramp_mat("bush", (0.10, 0.42, 0.06), (0.30, 0.66, 0.12), rough=0.6, kind="instance")
    root = kit.empty("bush", loc)
    for i in range(7):
        a = i / 7 * 2 * math.pi
        r = 0.45 * s
        kit.sphere("bush_ball", (r * math.cos(a) * rng.uniform(0.5, 1), r * math.sin(a) * rng.uniform(0.3, 0.8),
                                 s * rng.uniform(0.45, 0.8)), s * rng.uniform(0.42, 0.55), leaf, parent=root, segs=20)
    flower = _mat("flower", (1.0, 0.85, 0.15), 0.3)
    for i in range(5):
        a = rng.uniform(0, 2 * math.pi)
        kit.sphere("flower", (0.6 * s * math.cos(a), -0.45 * s, s * rng.uniform(0.5, 1.0)), 0.06 * s, flower, parent=root, segs=12)
    return root


def mud(loc, r=1.3):
    m = kit.mat("mud", (0.30, 0.17, 0.07), rough=0.15, coat=0.6)
    ob = kit.sphere("mud", (loc[0], loc[1], 0.0), r, m, scale=(1.3, 0.85, 0.03), segs=40)
    for i, (dx, dy, rr) in enumerate([(0.7, 0.3, 0.12), (-0.6, -0.2, 0.09), (0.1, -0.4, 0.07)]):
        kit.sphere("mud_blob", (loc[0] + dx, loc[1] + dy, 0.03), rr, m, scale=(1, 1, 0.5), segs=16)
    return ob


def trough(loc):
    wood = _mat("trough", (0.55, 0.32, 0.14), 0.6)
    water = kit.mat("water", (0.15, 0.5, 0.9), rough=0.05, coat=1.0)
    root = kit.empty("trough", loc)
    toy.sbox("trough_box", (0, 0, 0.32), (1.8, 0.7, 0.5), wood, 0.05, root)
    kit.box("trough_water", (0, 0, 0.56), (1.6, 0.52, 0.04), water, 0.01, root)
    return root


def build(trees=12):
    """Whole farm. Returns {spot name: Spot} in video-1 order + 'set' (dict of the movable props)."""
    kit.park_world(grass_radius=16, density=16, trees=trees, keep_out=[(-3.2, 3.2, 3.6, 8.6), (1.8, 4.6, -1.4, 0.8)])
    toy.lights()
    b, doors = barn((0, 6.0, 0))
    fence(-9, 9, 3.0, posts=14, gate_at=-5.0)
    bales = [hay_bale((-3.6, 1.2, 0.55), 0.2), hay_bale((-2.4, 1.5, 0.55), -0.1), hay_bale((-3.0, 1.35, 1.5), 0.05)]
    buckets = [bucket((3.0 + 0.75 * i, -0.4, 0), c) for i, c in
               enumerate([(0.95, 0.15, 0.1), (0.1, 0.45, 0.95), (1.0, 0.8, 0.05)])]
    bu = bush((-6.0, -0.6, 0), 1.3, seed=2)
    bush((6.5, 1.8, 0), 1.0, seed=4)
    mud((5.6, -3.4, 0))
    trough((-1.0, -2.6, 0))
    spots = {
        "hay": Spot("hay", hide=(-3.0, 2.3, 0), peek=(-3.0, 0.2, 0), look=(-3.0, 1.3, 0.8), hint=bales[:1]),
        "buckets": Spot("buckets", hide=(3.75, 0.2, 0), peek=(3.75, -1.3, 0), look=(3.75, -0.4, 0.5), hint=buckets),
        "barn": Spot("barn", hide=(0.5, 4.9, 0), peek=(0.5, 3.6, 0), look=(0.5, 4.0, 1.0), hint=doors[1:]),
        "bush": Spot("bush", hide=(-6.0, 0.1, 0), peek=(-6.0, -1.9, 0), look=(-6.0, -0.6, 0.7), hint=[bu]),
        "mud": Spot("mud", hide=(5.6, -3.4, -0.75), peek=(5.6, -3.4, 0.0), look=(5.6, -3.4, 0.4), hint=[]),
    }
    return spots, {"barn": b, "doors": doors, "bales": bales, "buckets": buckets}
