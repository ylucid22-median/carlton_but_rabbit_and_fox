import bpy
import math
import os
import shutil
from mathutils import Vector

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(SCRIPT_DIR)
BLEND_PATH = os.path.join(PROJECT_DIR, "carlton.blend")
BACKUP_PATH = os.path.join(PROJECT_DIR, "carlton_before_ear_jiggle.blend")
GLB_OUT_PATH = os.path.join(PROJECT_DIR, "carlton.glb")
PET_GLB_PATH = os.path.join(PROJECT_DIR, "desktop_pet_3d", "assets", "carlton.glb")


def smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def main():
    if os.path.exists(BLEND_PATH) and not os.path.exists(BACKUP_PATH):
        shutil.copy2(BLEND_PATH, BACKUP_PATH)
        print("Backed up ->", BACKUP_PATH)

    bpy.ops.wm.open_mainfile(filepath=BLEND_PATH)
    scene = bpy.context.scene
    scene.frame_set(1)
    bpy.context.view_layer.update()

    arm = bpy.data.objects["Carlton_Orbit_Rig"]
    bpy.context.view_layer.objects.active = arm

    # 1. Add ear.R_1, ear.L_1, ear.R_2, ear.L_2 bones in Edit Mode
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm.data.edit_bones
    for bname in ("ear.R_1", "ear.L_1", "ear.R_2", "ear.L_2"):
        old = eb.get(bname)
        if old:
            eb.remove(old)

    def add_ear_pair(suffix, parent_name):
        p_bone = eb[parent_name]
        cx = p_bone.head.x
        for side_name, dx in (("ear.R", -0.20), ("ear.L", 0.20)):
            b = eb.new(f"{side_name}_{suffix}")
            b.head = (cx + dx, -0.02, 0.96)
            b.tail = (cx + dx, -0.03, 1.22)
            b.parent = p_bone
            b.align_roll(Vector((0.0, 1.0, 0.0)))

    add_ear_pair("1", "spin_1")
    add_ear_pair("2", "spin_2")
    bpy.ops.object.mode_set(mode='OBJECT')

    # 2. Update vertex weights ONLY on Carlton_1_Cloak and Carlton_2_Cloak (leave face & inner body untouched!)
    def assign_ear_weights(cloak_name, suffix, cx):
        obj = bpy.data.objects[cloak_name]
        for bname in (f"ear.R_{suffix}", f"ear.L_{suffix}"):
            if bname not in obj.vertex_groups:
                obj.vertex_groups.new(name=bname)
        vg_spin = obj.vertex_groups[f"spin_{suffix}"]
        vg_er = obj.vertex_groups[f"ear.R_{suffix}"]
        vg_el = obj.vertex_groups[f"ear.L_{suffix}"]

        for v in obj.data.vertices:
            z = v.co.z
            dx = v.co.x - cx
            if z > 0.97 and abs(dx) > 0.05:
                ew = smoothstep(0.97, 1.09, z)
                if dx < 0:
                    vg_er.add([v.index], ew, 'REPLACE')
                    vg_el.add([v.index], 0.0, 'REPLACE')
                else:
                    vg_el.add([v.index], ew, 'REPLACE')
                    vg_er.add([v.index], 0.0, 'REPLACE')
                vg_spin.add([v.index], 1.0 - ew, 'REPLACE')
            else:
                vg_spin.add([v.index], 1.0, 'REPLACE')
                vg_er.add([v.index], 0.0, 'REPLACE')
                vg_el.add([v.index], 0.0, 'REPLACE')

    c1_x = arm.data.bones["spin_1"].head_local.x
    c2_x = arm.data.bones["spin_2"].head_local.x
    assign_ear_weights("Carlton_1_Cloak", "1", c1_x)
    assign_ear_weights("Carlton_2_Cloak", "2", c2_x)

    # 3. Keyframe subtle, natural plush ear jiggle onto existing action (72-frame seamless loop!)
    bpy.ops.object.mode_set(mode='POSE')
    pb = arm.pose.bones
    for bname in ("ear.R_1", "ear.L_1", "ear.R_2", "ear.L_2"):
        pb[bname].rotation_mode = 'YXZ'
        pb[bname].location = (0, 0, 0)
        pb[bname].scale = (1, 1, 1)

    total_frames = int(scene.frame_end - scene.frame_start + 1)  # 72
    for f in range(1, total_frames + 2):
        t = 2.0 * math.pi * (f - 1) / float(total_frames)
        # 2 XZ orbits per 72-frame period -> 2*t frequency for vertical inertia lag!
        # Expressive, bouncy plush ear wobble (~13.5 deg front-back flop, ~10.5 deg side sway + subtle stretch)
        for suffix, phase_off in (("1", 0.0), ("2", math.pi)):
            nod_r = math.radians(13.5) * math.sin(2.0 * t + phase_off - 0.65)
            sway_r = math.radians(10.5) * math.sin(2.0 * t + phase_off + 0.35)
            str_r = 1.0 + 0.06 * math.cos(2.0 * t + phase_off)
            pb[f"ear.R_{suffix}"].rotation_euler = (nod_r, 0.0, sway_r)
            pb[f"ear.R_{suffix}"].scale = (1.0, str_r, 1.0)
            pb[f"ear.R_{suffix}"].keyframe_insert(data_path="rotation_euler", frame=f)
            pb[f"ear.R_{suffix}"].keyframe_insert(data_path="scale", frame=f)

            nod_l = math.radians(13.5) * math.sin(2.0 * t + phase_off - 0.35)
            sway_l = math.radians(10.5) * math.sin(2.0 * t + phase_off + 0.75)
            str_l = 1.0 + 0.06 * math.cos(2.0 * t + phase_off + 0.3)
            pb[f"ear.L_{suffix}"].rotation_euler = (nod_l, 0.0, -sway_l)
            pb[f"ear.L_{suffix}"].scale = (1.0, str_l, 1.0)
            pb[f"ear.L_{suffix}"].keyframe_insert(data_path="rotation_euler", frame=f)
            pb[f"ear.L_{suffix}"].keyframe_insert(data_path="scale", frame=f)

    act = arm.animation_data.action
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

    bpy.ops.object.mode_set(mode='OBJECT')
    scene.frame_set(1)

    bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)
    bpy.ops.export_scene.gltf(
        filepath=GLB_OUT_PATH,
        export_format='GLB',
        export_apply=True,
        export_animations=True
    )
    shutil.copy2(GLB_OUT_PATH, PET_GLB_PATH)
    print("Added subtle ear jiggle and exported ->", PET_GLB_PATH)


if __name__ == "__main__":
    main()
