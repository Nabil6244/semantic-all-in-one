"""Chibi toy farm animals for the toddler "Find the 5" videos (Blender, same toy look as toycolors).

Every animal faces +X from its root empty and stands on z=0. Big head, small round body, layered toy eyes
(toycolors.toy.eyes), so they read as one family with the Toy Vehicles cast.

    from toddler_find5 import animals
    p = animals.make("piglet", loc=(0, 0, 0), bow=(0.9, 0.1, 0.1))
    animals.blink(p, 30); animals.hop(p, 40)

make() returns an Animal: .root, .head, .tail, .ears, .legs, .lids, .looks, .eye_z (what the animation helpers use).
KINDS lists what can be built. Colours are tuned for a bright preschool palette; nothing is per-video.
"""
import math

import bpy
from mathutils import Vector

from toycolors import kit, toy

KINDS = ("piglet", "cow", "sheep", "horse", "hen", "duck", "dog")

# bow colours for the 5 piglets, in counting order (red, blue, yellow, green, purple)
BOWS = [(0.92, 0.08, 0.10), (0.08, 0.35, 0.95), (1.0, 0.78, 0.05), (0.10, 0.70, 0.20), (0.55, 0.20, 0.85)]


class Animal:
    def __init__(self, kind, root):
        self.kind, self.root = kind, root
        self.head = None
        self.tail = None
        self.ears, self.legs = [], []
        self.lids, self.looks = [], []
        self.eye_z = 0.0
        self.eye_r = 0.0
        self.height = 1.0


def _spot_mat(name, base, spot, scale=3.0):
    """Toy plastic with big soft patches (cow spots)."""
    m = toy.plastic(name, base)
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = scale
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    els = ramp.color_ramp.elements
    els[0].position, els[0].color = 0.0, (*spot, 1)
    els[1].position, els[1].color = 0.36, (*base, 1)
    e = els.new(0.33)
    e.color = (*spot, 1)
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])
    nt.links.new(vor.outputs["Distance"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    return m


def _ball(name, loc, r, m, parent, scale=(1, 1, 1), soft=1):
    ob = kit.sphere(name, loc, r, m, scale=scale, parent=parent, segs=24)
    return toy.soft(ob, soft)


def _leg(a, name, loc, r, h, m, hoof_m=None):
    pivot = kit.empty(name, (loc[0], loc[1], h), a.root)            # hip pivot: rotate Y to step
    leg = kit.cyl(name + "_m", (0, 0, -h / 2), r, h, m, verts=20, parent=pivot, bevel=r * 0.4)
    toy.soft(leg, 1)
    if hoof_m is not None:
        kit.cyl(name + "_hoof", (0, 0, -h + r * 0.45), r * 1.08, r * 0.9, hoof_m, verts=20, parent=pivot, bevel=r * 0.3)
    a.legs.append(pivot)
    return pivot


def _face(a, head_c, head_r, iris=(0.15, 0.45, 0.85), body_m=None, eye_scale=0.34, gap=0.42, up=0.18):
    """Eyes on the front of a round head centred at head_c (in the head's parent space = root)."""
    hx, hy, hz = head_c
    er = head_r * eye_scale
    toy.eyes(a, hx + head_r * 0.86, hy, hz + head_r * up, er, head_r * gap, body_m, iris=iris, parent=a.head)
    a.eye_r = er
    for lid in a.lids:                       # wide-open happy eyes: the lid only trims a sliver off the top
        lid.location.z += er * 0.24
    a.head_r = head_r


def _head(a, loc, r, m, scale=(1, 1, 1)):
    a.head = kit.empty("head", loc, a.root)                          # neck pivot: rotate to nod / tilt
    _ball("skull", (0, 0, 0), r, m, a.head, scale=scale)
    return a.head


def _ear(a, loc, size, m, tilt, inner=None, floppy=False):
    piv = kit.empty("ear", loc, a.head)
    piv.rotation_euler = tilt
    ob = kit.sphere("ear_m", (0, 0, size * 0.9), size, m, scale=(0.35, 0.8, 1.2) if not floppy else (0.3, 0.75, 1.4),
                    parent=piv, segs=20)
    toy.soft(ob, 1)
    if inner is not None:
        kit.sphere("ear_in", (size * 0.12, 0, size * 0.85), size * 0.7, inner, scale=(0.2, 0.7, 1.1), parent=piv, segs=16)
    a.ears.append(piv)
    return piv


def _smile(a, x, z, w, h, lip_m):
    """Open smile on the head surface: x is pushed out to the skull so it never hides inside the head."""
    r = getattr(a, "head_r", 0)
    if r and abs(z) < r:
        x = max(x, math.sqrt(r * r - z * z) + 0.006)
    toy.mouth(a, x, 0.0, z, w, h, lip_m, parent=a.head)


# ================================================================ kinds
def _piglet(a, bow):
    pink = toy.plastic("pig_pink", (1.0, 0.55, 0.62), rough=0.35)
    dpink = toy.plastic("pig_dark", (0.92, 0.36, 0.46), rough=0.35)
    _ball("body", (0, 0, 0.42), 0.36, pink, a.root, scale=(1.2, 1.0, 0.95))
    for i, (x, y) in enumerate([(0.22, 0.16), (0.22, -0.16), (-0.22, 0.16), (-0.22, -0.16)]):
        _leg(a, f"leg{i}", (x, y), 0.075, 0.22, pink, dpink)
    _head(a, (0.38, 0, 0.78), 0.34, pink)
    # snout: flat disc with two nostrils
    sn = kit.cyl("snout", (0.33, 0, -0.07), 0.13, 0.12, dpink, verts=32, rot=(0, math.pi / 2, 0), parent=a.head, bevel=0.03)
    toy.soft(sn, 1)
    nost = kit.mat("nostril", (0.35, 0.08, 0.12), rough=0.5)
    for s in (-1, 1):
        kit.sphere("nostril", (0.395, s * 0.045, -0.07), 0.028, nost, scale=(0.4, 1, 1.3), parent=a.head, segs=12)
    _face(a, (0, 0, 0), 0.34, iris=(0.20, 0.45, 0.85), body_m=pink, gap=0.44, up=0.2)
    _smile(a, 0.30, -0.215, 0.17, 0.085, dpink)
    for s in (-1, 1):
        _ear(a, (0.02, s * 0.2, 0.24), 0.1, pink, (s * 0.5, -0.35, 0), inner=dpink)
    # bow on the head (the piglet's colour: helps counting + colours)
    bm = toy.plastic("bow", bow, rough=0.25)
    bowp = kit.empty("bow", (-0.02, 0.0, 0.33), a.head)
    for s in (-1, 1):
        kit.sphere("bow_l", (0, s * 0.1, 0), 0.1, bm, scale=(0.45, 1.0, 0.75), parent=bowp, segs=16)
    kit.sphere("bow_k", (0, 0, 0), 0.05, bm, parent=bowp, segs=16)
    # curly tail
    cu = bpy.data.curves.new("tail", "CURVE")
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution = "3D", 0.022, 3
    sp = cu.splines.new("NURBS")
    pts = [(-0.02 - 0.012 * i, 0.07 * math.cos(i * 1.2), 0.07 * math.sin(i * 1.2) + 0.012 * i) for i in range(10)]
    sp.points.add(len(pts) - 1)
    for p, co in zip(sp.points, pts):
        p.co = (*co, 1)
    sp.use_endpoint_u = True
    a.tail = kit.empty("tail", (-0.42, 0, 0.5), a.root)
    t = bpy.data.objects.new("tail_m", cu)
    bpy.context.scene.collection.objects.link(t)
    t.data.materials.append(pink)
    t.parent = a.tail
    a.height = 1.15


def _cow(a):
    white = _spot_mat("cow_coat", (0.97, 0.96, 0.93), (0.08, 0.07, 0.07), scale=2.6)
    plain = toy.plastic("cow_white", (0.97, 0.96, 0.93))
    muzzle = toy.plastic("cow_muzzle", (1.0, 0.68, 0.70))
    horn = toy.plastic("cow_horn", (0.98, 0.90, 0.70))
    hoof = toy.plastic("hoof", (0.18, 0.12, 0.10))
    _ball("body", (0, 0, 0.78), 0.55, white, a.root, scale=(1.35, 0.95, 0.85))
    for i, (x, y) in enumerate([(0.42, 0.26), (0.42, -0.26), (-0.42, 0.26), (-0.42, -0.26)]):
        _leg(a, f"leg{i}", (x, y), 0.1, 0.45, plain, hoof)
    _head(a, (0.78, 0, 1.25), 0.42, plain)
    mz = kit.sphere("muzzle", (0.3, 0, -0.17), 0.24, muzzle, scale=(0.75, 1.2, 0.8), parent=a.head)
    toy.soft(mz, 1)
    nost = kit.mat("nostril_c", (0.4, 0.12, 0.15), rough=0.5)
    for s in (-1, 1):
        kit.sphere("nostril", (0.47, s * 0.08, -0.13), 0.035, nost, scale=(0.4, 1, 1.2), parent=a.head, segs=12)
        hp = kit.empty("horn", (0.0, s * 0.22, 0.32), a.head)
        hp.rotation_euler = (s * -0.5, 0, 0)
        kit.cyl("horn_m", (0, 0, 0.07), 0.04, 0.16, horn, verts=16, parent=hp, bevel=0.015)
        _ear(a, (-0.02, s * 0.36, 0.12), 0.12, plain, (s * 1.3, -0.2, 0), inner=muzzle)
    _face(a, (0, 0, 0), 0.42, iris=(0.35, 0.22, 0.10), body_m=plain, gap=0.48, up=0.28)
    _smile(a, 0.46, -0.29, 0.14, 0.05, muzzle)
    a.tail = kit.empty("tail", (-0.72, 0, 0.95), a.root)
    kit.cyl("tail_m", (0, 0, -0.2), 0.025, 0.4, plain, verts=12, parent=a.tail)
    kit.sphere("tail_tuft", (0, 0, -0.42), 0.07, hoof, parent=a.tail, segs=12)
    a.height = 1.75


def _sheep(a):
    wool = toy.plastic("wool", (0.98, 0.97, 0.94), rough=0.85)
    face = toy.plastic("sheep_face", (0.22, 0.18, 0.18), rough=0.5)
    _ = kit.empty("wool", (0, 0, 0.62), a.root)
    import random
    rng = random.Random(5)
    for i in range(26):                                             # cloud of puffs = fluffy wool
        th, ph = rng.uniform(0, 2 * math.pi), rng.uniform(-1.2, 1.2)
        x, y, z = 0.42 * math.cos(ph) * math.cos(th), 0.32 * math.cos(ph) * math.sin(th), 0.3 * math.sin(ph)
        _ball("puff", (x, y, 0.62 + z), rng.uniform(0.16, 0.22), wool, a.root)
    for i, (x, y) in enumerate([(0.22, 0.16), (0.22, -0.16), (-0.22, 0.16), (-0.22, -0.16)]):
        _leg(a, f"leg{i}", (x, y), 0.065, 0.34, face)
    _head(a, (0.5, 0, 0.92), 0.27, face, scale=(1.05, 0.95, 1.1))
    for i in range(6):                                              # wool tuft on top of the head
        _ball("tuft", (-0.04 + 0.05 * (i % 3), -0.06 + 0.06 * (i // 3) * 2, 0.24), 0.09, wool, a.head)
    _face(a, (0, 0, 0), 0.27, iris=(0.55, 0.40, 0.15), body_m=face, gap=0.5, up=0.12, eye_scale=0.38)
    _smile(a, 0.24, -0.15, 0.1, 0.04, wool)
    for s in (-1, 1):
        _ear(a, (0, s * 0.26, 0.05), 0.09, face, (s * 1.45, 0, 0), floppy=True)
    a.height = 1.25


def _horse(a):
    coat = toy.plastic("horse", (0.62, 0.34, 0.15))
    mane_m = toy.plastic("mane", (0.25, 0.12, 0.05), rough=0.6)
    muz = toy.plastic("horse_muzzle", (0.88, 0.70, 0.55))
    hoof = toy.plastic("hoof", (0.18, 0.12, 0.10))
    _ball("body", (0, 0, 0.95), 0.5, coat, a.root, scale=(1.4, 0.85, 0.85))
    for i, (x, y) in enumerate([(0.45, 0.2), (0.45, -0.2), (-0.45, 0.2), (-0.45, -0.2)]):
        _leg(a, f"leg{i}", (x, y), 0.09, 0.65, coat, hoof)
    neck = kit.cyl("neck", (0.62, 0, 1.35), 0.2, 0.6, coat, verts=24, rot=(0, -0.55, 0), parent=a.root)
    toy.soft(neck, 1)
    _head(a, (0.82, 0, 1.72), 0.33, coat, scale=(1.25, 0.9, 1.0))
    mz = kit.sphere("muzzle", (0.34, 0, -0.12), 0.2, muz, scale=(0.9, 1.0, 0.85), parent=a.head)
    toy.soft(mz, 1)
    _face(a, (-0.06, 0, 0.02), 0.33, iris=(0.35, 0.2, 0.08), body_m=coat, gap=0.5, up=0.3)
    _smile(a, 0.5, -0.2, 0.12, 0.045, mane_m)
    for s in (-1, 1):
        _ear(a, (-0.12, s * 0.14, 0.27), 0.09, coat, (s * 0.25, -0.2, 0), inner=muz)
    for i in range(5):                                              # mane down the neck
        _ball("mane", (-0.18 - 0.09 * i, 0, 0.25 - 0.13 * i), 0.1, mane_m, a.head, scale=(1, 0.6, 1))
    a.tail = kit.empty("tail", (-0.7, 0, 1.1), a.root)
    t = kit.sphere("tail_m", (-0.1, 0, -0.25), 0.13, mane_m, scale=(0.7, 0.7, 2.3), parent=a.tail)
    a.tail.rotation_euler = (0, 0.4, 0)
    toy.soft(t, 1)
    a.height = 2.1


def _bird(a, body_rgb, beak_rgb, comb=False, duck=False):
    body = toy.plastic("bird", body_rgb)
    beak = toy.plastic("beak", beak_rgb, rough=0.3)
    _ball("body", (0, 0, 0.38), 0.32, body, a.root, scale=(1.15, 0.95, 0.95))
    for s in (-1, 1):
        w = kit.empty("wing", (-0.02, s * 0.3, 0.42), a.root)
        _ball("wing_m", (0, 0, 0), 0.16, body, w, scale=(1.2, 0.35, 0.8))
        a.ears.append(w)                                            # wings flap via the same list as ears
        _leg(a, f"leg{(s + 1) // 2}", (0.02, s * 0.12), 0.03, 0.1, beak)
        kit.sphere("foot", (0.06, s * 0.12, 0.02), 0.07, beak, scale=(1.4, 1.0, 0.3), parent=a.root, segs=12)
    _head(a, (0.3, 0, 0.78), 0.26, body)
    if duck:
        b = kit.sphere("bill", (0.26, 0, -0.06), 0.14, beak, scale=(1.2, 1.0, 0.38), parent=a.head)
    else:
        b = kit.cyl("beak", (0.27, 0, -0.04), 0.07, 0.14, beak, verts=16, rot=(0, math.pi / 2, 0), parent=a.head)
        bpy.ops.object.select_all(action="DESELECT")
        b.scale = (1, 1, 1)
    toy.soft(b, 1)
    _face(a, (-0.03, 0, 0.04), 0.26, iris=(0.12, 0.12, 0.12), body_m=body, gap=0.48, up=0.2, eye_scale=0.36)
    if comb:
        red = toy.plastic("comb", (0.92, 0.1, 0.1))
        for i in range(3):
            _ball("comb", (0.06 - 0.07 * i, 0, 0.26 + 0.02 * (i == 1)), 0.065, red, a.head)
        _ball("wattle", (0.2, 0, -0.17), 0.05, red, a.head, scale=(0.6, 0.8, 1.2))
    a.tail = kit.empty("tail", (-0.34, 0, 0.5), a.root)
    _ball("tail_m", (-0.05, 0, 0.05), 0.12, body, a.tail, scale=(1.0, 0.5, 1.2) if not duck else (1.1, 0.7, 0.5))
    a.height = 1.1


def _dog(a):
    coat = toy.plastic("dog", (0.86, 0.62, 0.32))
    dark = toy.plastic("dog_ear", (0.45, 0.26, 0.10))
    nose = kit.mat("dog_nose", (0.04, 0.03, 0.03), rough=0.2, coat=1.0)
    _ball("body", (0, 0, 0.42), 0.32, coat, a.root, scale=(1.3, 0.9, 0.9))
    for i, (x, y) in enumerate([(0.22, 0.14), (0.22, -0.14), (-0.22, 0.14), (-0.22, -0.14)]):
        _leg(a, f"leg{i}", (x, y), 0.07, 0.25, coat)
    _head(a, (0.4, 0, 0.82), 0.32, coat)
    mz = kit.sphere("muzzle", (0.24, 0, -0.1), 0.16, coat, scale=(1.0, 1.1, 0.8), parent=a.head)
    toy.soft(mz, 1)
    kit.sphere("nose", (0.39, 0, -0.04), 0.06, nose, scale=(0.8, 1.2, 0.8), parent=a.head, segs=16)
    _face(a, (0, 0, 0.04), 0.32, iris=(0.38, 0.22, 0.08), body_m=coat, gap=0.46, up=0.22)
    _smile(a, 0.36, -0.2, 0.12, 0.05, dark)
    for s in (-1, 1):
        _ear(a, (0, s * 0.3, 0.12), 0.12, dark, (s * 2.3, 0, 0), floppy=True)
    a.tail = kit.empty("tail", (-0.4, 0, 0.55), a.root)
    t = kit.cyl("tail_m", (0, 0, 0.12), 0.04, 0.26, coat, verts=12, parent=a.tail, bevel=0.015)
    a.tail.rotation_euler = (0, -0.6, 0)
    a.height = 1.15


def make(kind, loc=(0, 0, 0), yaw=0.0, name=None, bow=None, scale=1.0):
    if kind not in KINDS:
        raise ValueError(f"unknown animal {kind!r}; one of {KINDS}")
    root = kit.empty(name or kind, loc)
    root.rotation_euler = (0, 0, yaw)
    root.scale = (scale, scale, scale)
    a = Animal(kind, root)
    if kind == "piglet":
        _piglet(a, bow or BOWS[0])
    elif kind == "cow":
        _cow(a)
    elif kind == "sheep":
        _sheep(a)
    elif kind == "horse":
        _horse(a)
    elif kind == "hen":
        _bird(a, (0.98, 0.96, 0.92), (1.0, 0.62, 0.08), comb=True)
    elif kind == "duck":
        _bird(a, (1.0, 0.86, 0.12), (1.0, 0.5, 0.05), duck=True)
    elif kind == "dog":
        _dog(a)
    a.height *= scale
    return a


# ================================================================ animation helpers (frames, Blender keyframes)
def blink(a, frame, dur=5):
    toy.blink(a, frame, dur)


def hop(a, frame, height=0.35, dur=10):
    """Happy hop in place (the 'found you!' beat)."""
    z0 = a.root.location.z
    for f, z in [(frame, z0), (frame + dur * 0.45, z0 + height), (frame + dur, z0)]:
        a.root.location.z = z
        a.root.keyframe_insert("location", index=2, frame=f)
    s0 = tuple(a.root.scale)
    for f, sq in [(frame, 1.0), (frame + 2, 0.86), (frame + dur * 0.45, 1.06), (frame + dur, 0.9), (frame + dur + 3, 1.0)]:
        a.root.scale = (s0[0] / math.sqrt(sq), s0[1] / math.sqrt(sq), s0[2] * sq)
        a.root.keyframe_insert("scale", frame=f)


def peek(a, frame, axis_off=(0, -0.6, 0), dur=12):
    """Slide out from a hiding spot by axis_off (local hiding -> visible)."""
    p0 = Vector(a.root.location)
    a.root.location = p0
    a.root.keyframe_insert("location", frame=frame)
    a.root.location = p0 + Vector(axis_off)
    a.root.keyframe_insert("location", frame=frame + dur)


def wiggle_tail(a, frame0, frame1, amp=0.5, period=6):
    if a.tail is None:
        return
    r0 = a.tail.rotation_euler.z
    f, k = frame0, 0
    while f <= frame1:
        a.tail.rotation_euler.z = r0 + (amp if k % 2 else -amp)
        a.tail.keyframe_insert("rotation_euler", index=2, frame=f)
        f += period / 2
        k += 1


def flap(a, frame0, frame1, amp=0.6, period=6):
    """Ear flop / wing flap."""
    for e in a.ears:
        r0 = e.rotation_euler.x
        f, k = frame0, 0
        while f <= frame1:
            e.rotation_euler.x = r0 + (amp if k % 2 else 0) * (1 if r0 >= 0 else -1)
            e.keyframe_insert("rotation_euler", index=0, frame=f)
            f += period / 2
            k += 1


def nod(a, frame, amp=0.25, dur=10):
    """Head nod: the moment it 'says' its sound (moo, oink...)."""
    if a.head is None:
        return
    r0 = a.head.rotation_euler.y
    for f, r in [(frame, r0), (frame + dur * 0.35, r0 + amp), (frame + dur * 0.7, r0 - amp * 0.4), (frame + dur, r0)]:
        a.head.rotation_euler.y = r
        a.head.keyframe_insert("rotation_euler", index=1, frame=f)
