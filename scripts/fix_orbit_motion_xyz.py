import bpy, math, os
from mathutils import Vector
from mathutils.bvhtree import BVHTree

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLEND_PATH = os.path.join(PROJECT_DIR, "carlton.blend")
GLB_PATH = os.path.join(PROJECT_DIR, "carlton.glb")

PERIOD_FRAMES = 72            # 3.0 s @ 24 fps (full seamless loop for 1 XY turn + 2 XZ orbits)
XZ_ORBITS_PER_PERIOD = 2      # 1 XZ orbit every 36 frames (1.5 s), unchanged
SELF_SPINS_PER_PERIOD = 2     # 1 self-spin every 36 frames (1.5 s), unchanged
HUB_SPIN = 1.0                # 1 XY-plane turn per 72 frames = 0.5 turn per 36 frames (half speed)
CCW = 1.0                     # +1: counter-clockwise seen from the front (-Y looking +Y)
MID_H = 0.62                  # height of model's visual centre above its feet origin
R_CANDIDATES = [0.725, 0.75, 0.80, 0.85, 0.90, 1.0]   # circle radius; diameter must exceed model height
SAFETY = 1.04                 # extra margin multiplied onto the first collision-free radius

bpy.ops.wm.open_mainfile(filepath=BLEND_PATH)
scene = bpy.context.scene
arm = bpy.data.objects["Carlton_Orbit_Rig"]
pb = arm.pose.bones

# model height
zs = []
for n in ("Carlton_1_Cloak", "Carlton_1_InnerBody"):
    o = bpy.data.objects[n]
    zs += [(o.matrix_world @ Vector(c)).z for c in o.bound_box]
print("model height ~", round(max(zs) - min(zs), 3))

rest1 = Vector(arm.data.bones["spin_1"].head_local)   # (-x,0,0) feet
rest2 = Vector(arm.data.bones["spin_2"].head_local)
inv1 = arm.data.bones["spin_1"].matrix_local.to_3x3().inverted()
inv2 = arm.data.bones["spin_2"].matrix_local.to_3x3().inverted()

bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='POSE')
for b in pb:
    b.rotation_mode = 'YXZ'


def build(R):
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    arm.animation_data_create()
    act = bpy.data.actions.new("Carlton_InGame_Waltz_Spin")
    act.use_fake_user = True
    arm.animation_data.action = act
    zc = R + MID_H               # lowest feet touch z = 0
    for b in pb:
        b.location = (0, 0, 0); b.rotation_euler = (0, 0, 0); b.scale = (1, 1, 1)
    for f in range(1, PERIOD_FRAMES + 2):
        t = 2 * math.pi * (f - 1) / PERIOD_FRAMES
        pb["orbit_hub"].rotation_euler = (0, HUB_SPIN * CCW * t, 0)  # XY-plane rotation about vertical Z
        pb["orbit_hub"].keyframe_insert("rotation_euler", frame=f)
        for name, phase, rest, inv in (("spin_1", math.pi, rest1, inv1), ("spin_2", 0.0, rest2, inv2)):
            phi = phase + CCW * XZ_ORBITS_PER_PERIOD * t
            foot = Vector((R * math.cos(phi), 0.0, zc + R * math.sin(phi) - MID_H))
            pb[name].location = inv @ (foot - rest)
            pb[name].rotation_euler = (0, CCW * SELF_SPINS_PER_PERIOD * t, 0)
            pb[name].keyframe_insert("location", frame=f)
            pb[name].keyframe_insert("rotation_euler", frame=f)
    fcs = []
    if hasattr(act, "layers"):
        for l in act.layers:
            for s in l.strips:
                for cb in s.channelbags:
                    fcs += list(cb.fcurves)
    else:
        fcs = list(act.fcurves)
    for fc in fcs:
        for kp in fc.keyframe_points:
            kp.interpolation = 'LINEAR'


def count_overlaps():
    total = 0
    worst = 0
    for f in range(1, PERIOD_FRAMES + 1):
        for sub in (0.0, 0.5):
            scene.frame_set(f, subframe=sub)
            dg = bpy.context.evaluated_depsgraph_get()
            trees = []
            for n in ("Carlton_1_Cloak", "Carlton_2_Cloak"):
                trees.append(BVHTree.FromObject(bpy.data.objects[n].evaluated_get(dg), dg))
            k = len(trees[0].overlap(trees[1]))
            if k:
                total += 1
                worst = max(worst, k)
    return total, worst


chosen = None
for R in R_CANDIDATES:
    build(R)
    bad, worst = count_overlaps()
    print(f"R={R:.3f} diameter={2*R:.3f}: frames with overlap={bad} (max pairs {worst})")
    if bad == 0:
        chosen = R
        break
if chosen is None:
    raise RuntimeError("no collision-free radius among candidates")

final_R = round(chosen * SAFETY, 3)
build(final_R)
bad, worst = count_overlaps()
print(f"FINAL R={final_R} diameter={2*final_R}: overlap frames={bad}")
scene.frame_start, scene.frame_end, scene.render.fps = 1, PERIOD_FRAMES, 24
scene.frame_set(1)
bpy.ops.object.mode_set(mode='OBJECT')

for f in (1, 10, 19, 28):
    scene.frame_set(f)
    bpy.context.view_layer.update()
    p1 = arm.matrix_world @ pb["spin_1"].head
    p2 = arm.matrix_world @ pb["spin_2"].head
    print(f"frame {f}: foot1=(x={p1.x:.2f}, z={p1.z:.2f})  foot2=(x={p2.x:.2f}, z={p2.z:.2f})  y1={p1.y:.2f}")
scene.frame_set(1)

bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)
bpy.ops.export_scene.gltf(filepath=GLB_PATH, export_format='GLB', export_apply=True, export_animations=True)
print("done")


