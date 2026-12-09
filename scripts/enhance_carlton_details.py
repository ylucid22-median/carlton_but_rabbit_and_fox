import bpy
import bmesh
import math
import os
import shutil
from mathutils import Vector
from mathutils.bvhtree import BVHTree

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(SCRIPT_DIR)
BLEND_PATH = os.path.join(PROJECT_DIR, "carlton.blend")
BACKUP_PATH = os.path.join(PROJECT_DIR, "carlton_before_enhance.blend")
GLB_OUT_PATH = os.path.join(PROJECT_DIR, "carlton.glb")
PET_GLB_PATH = os.path.join(PROJECT_DIR, "desktop_pet_3d", "assets", "carlton.glb")


def smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def add_cloth_vertex_gradient(cloak_obj):
    """
    Paint subtle cool-shadow vertex color gradient on ear tips and bottom hem ONLY (no blush),
    preserving the user's custom Base Color 100%.
    """
    mesh = cloak_obj.data
    zs = [v.co.z for v in mesh.vertices]
    z_min, z_max = min(zs), max(zs)
    span = max(0.1, z_max - z_min)

    if hasattr(mesh, "color_attributes"):
        for ca in list(mesh.color_attributes):
            mesh.color_attributes.remove(ca)
        col_attr = mesh.color_attributes.new(name="Col", type='BYTE_COLOR', domain='CORNER')
    else:
        col_attr = mesh.vertex_colors.new(name="Col")

    # Compute per-vertex multiplier color
    v_cols = {}
    for v in mesh.vertices:
        # Normalized height t in [0, 1] from hem to ear tip
        t = (v.co.z - z_min) / span

        # Hem shadow: bottom 16% gently shades down to (0.76, 0.80, 0.88)
        hem_w = 1.0 - smoothstep(0.0, 0.18, t)
        # Ear tip shadow: top 18% gently shades down to (0.82, 0.85, 0.92)
        ear_w = smoothstep(0.76, 1.0, t)

        r = 1.0 - 0.22 * hem_w - 0.16 * ear_w
        g = 1.0 - 0.18 * hem_w - 0.13 * ear_w
        b = 1.0 - 0.10 * hem_w - 0.06 * ear_w
        v_cols[v.index] = (r, g, b, 1.0)

    for poly in mesh.polygons:
        for loop_idx in poly.loop_indices:
            v_idx = mesh.loops[loop_idx].vertex_index
            col_attr.data[loop_idx].color = v_cols[v_idx]

    mesh.update()

    # Wire Vertex Color into Blender shader node tree (without overwriting user's Base Color!)
    mat = cloak_obj.data.materials[0]
    if mat and mat.node_tree:
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        if bsdf and "Base Color" in bsdf.inputs:
            # Avoid duplicating if script is re-run
            for n in list(nt.nodes):
                if n.name.startswith("AutoClothGrad_"):
                    nt.nodes.remove(n)

            base_col = tuple(bsdf.inputs["Base Color"].default_value)
            vc_node = nt.nodes.new("ShaderNodeVertexColor")
            vc_node.name = "AutoClothGrad_VC"
            vc_node.layer_name = "Col"
            vc_node.location = (-450, 300)

            mix_node = nt.nodes.new("ShaderNodeMix")
            mix_node.name = "AutoClothGrad_Mix"
            mix_node.data_type = 'RGBA'
            mix_node.blend_type = 'MULTIPLY'
            mix_node.location = (-220, 300)
            mix_node.inputs[0].default_value = 1.0  # Factor = 1.0
            mix_node.inputs[6].default_value = base_col  # A = user's Base Color
            nt.links.new(vc_node.outputs["Color"], mix_node.inputs[7])  # B = Vertex Color
            nt.links.new(mix_node.outputs[2], bsdf.inputs["Base Color"])


def add_tube_along_points(bm, pts, normals, radius=0.009, sides=8):
    rings = []
    for i, p in enumerate(pts):
        if i == 0:
            tangent = (pts[1] - pts[0]).normalized()
        elif i == len(pts) - 1:
            tangent = (pts[-1] - pts[-2]).normalized()
        else:
            tangent = (pts[i + 1] - pts[i - 1]).normalized()

        nrm = normals[i].normalized()
        binorm = tangent.cross(nrm)
        if binorm.length < 1e-5:
            binorm = tangent.cross(Vector((0, 0, 1)))
        binorm.normalize()
        up = binorm.cross(tangent).normalized()

        ring = []
        r_cur = radius * (0.70 if (i == 0 or i == len(pts) - 1) else 1.0)
        for k in range(sides):
            ang = 2.0 * math.pi * k / sides
            offset = (binorm * math.cos(ang) + up * math.sin(ang)) * r_cur
            ring.append(bm.verts.new(p + offset))
        rings.append(ring)

    for i in range(len(rings) - 1):
        r0 = rings[i]
        r1 = rings[i + 1]
        for k in range(sides):
            kn = (k + 1) % sides
            bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))

    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])


def build_closed_eyes(cloak_obj, eyes_obj, bone_name, arm_obj, mat_closed, obj_name):
    """Build 3D '> <' closed eyes snapped to the front of cloak_obj at the exact positions of eyes_obj."""
    old = bpy.data.objects.get(obj_name)
    if old:
        bpy.data.objects.remove(old, do_unlink=True)

    # Measure left & right eye centers from existing eyes_obj in rest pose
    xs = [v.co.x for v in eyes_obj.data.vertices]
    mid_x = 0.5 * (min(xs) + max(xs))
    left_v = [v.co for v in eyes_obj.data.vertices if v.co.x < mid_x]
    right_v = [v.co for v in eyes_obj.data.vertices if v.co.x >= mid_x]
    lc = sum(left_v, Vector()) / len(left_v)
    rc = sum(right_v, Vector()) / len(right_v)

    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    cloak_eval = cloak_obj.evaluated_get(dg)
    bvh = BVHTree.FromObject(cloak_eval, dg)

    mesh = bpy.data.meshes.new(obj_name + "_Mesh")
    obj = bpy.data.objects.new(obj_name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat_closed)

    bm = bmesh.new()

    def project_pt(x, z):
        origin = Vector((x, -2.5, z))
        target = Vector((0.5 * (lc.x + rc.x), 0.1, z))
        direction = (target - origin).normalized()
        loc, normal, _, _ = bvh.ray_cast(origin, direction)
        if loc is None:
            loc, normal, _, _ = bvh.find_nearest(Vector((x, lc.y, z)))
        if normal.dot(direction) > 0:
            normal = -normal
        return loc, normal.normalized()

    # Left eye '>' (pointing right toward nose), Right eye '<' (pointing left toward nose)
    w_half = 0.032
    h_half = 0.026
    r_stroke = 0.0085

    strokes = [
        # Left eye '>' : top-left -> mid-right -> bottom-left
        [(lc.x - w_half, lc.z + h_half), (lc.x + w_half * 0.75, lc.z), (lc.x - w_half, lc.z - h_half)],
        # Right eye '<' : top-right -> mid-left -> bottom-right
        [(rc.x + w_half, rc.z + h_half), (rc.x - w_half * 0.75, rc.z), (rc.x + w_half, rc.z - h_half)],
    ]

    for poly2d in strokes:
        # Subdivide each arm into 2 segments for smooth surface hugging
        for s_idx in range(len(poly2d) - 1):
            p0, p1 = poly2d[s_idx], poly2d[s_idx + 1]
            pts, nrms = [], []
            for k in range(5):
                t = k / 4.0
                px = p0[0] + (p1[0] - p0[0]) * t
                pz = p0[1] + (p1[1] - p0[1]) * t
                loc, nrm = project_pt(px, pz)
                pts.append(loc + nrm * 0.007)
                nrms.append(nrm)
            add_tube_along_points(bm, pts, nrms, radius=r_stroke, sides=8)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(mesh)
    bm.free()

    # Bind to same bone as Carlton_i
    obj.parent = arm_obj
    vg = obj.vertex_groups.new(name=bone_name)
    vg.add([v.index for v in obj.data.vertices], 1.0, 'REPLACE')
    mod = obj.modifiers.new(name="Armature", type='ARMATURE')
    mod.object = arm_obj
    return obj


def main():
    if os.path.exists(BLEND_PATH) and not os.path.exists(BACKUP_PATH):
        shutil.copy2(BLEND_PATH, BACKUP_PATH)
        print("Backed up ->", BACKUP_PATH)

    bpy.ops.wm.open_mainfile(filepath=BLEND_PATH)
    bpy.context.scene.frame_set(1)
    bpy.context.view_layer.update()

    arm = bpy.data.objects["Carlton_Orbit_Rig"]
    mat_closed = bpy.data.materials.get("Mat_03_Black_Eyes")

    # 1. Paint subtle ear-tip & hem cloth gradient (no blush)
    for cname in ("Carlton_1_Cloak", "Carlton_2_Cloak"):
        add_cloth_vertex_gradient(bpy.data.objects[cname])

    # 2. Add 3D '> <' closed eyes for both Carltons
    build_closed_eyes(
        bpy.data.objects["Carlton_1_Cloak"],
        bpy.data.objects["Carlton_1_Eyes"],
        "spin_1", arm, mat_closed, "Carlton_1_EyesClosed"
    )
    build_closed_eyes(
        bpy.data.objects["Carlton_2_Cloak"],
        bpy.data.objects["Carlton_2_Eyes"],
        "spin_2", arm, mat_closed, "Carlton_2_EyesClosed"
    )

    bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)
    bpy.ops.export_scene.gltf(
        filepath=GLB_OUT_PATH,
        export_format='GLB',
        export_apply=True,
        export_animations=True
    )
    shutil.copy2(GLB_OUT_PATH, PET_GLB_PATH)
    print("Updated carlton.blend and exported ->", PET_GLB_PATH)


if __name__ == "__main__":
    main()
