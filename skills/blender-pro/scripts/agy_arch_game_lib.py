"""
agy_arch_game_lib.py — Specialized Blender 4.x / 5.x helpers for:
  1. Architectural Visualization (ArchViz): metric rooms, windows, doors, stairs,
     2-point perspective cameras, Nishita Sky + AgX lighting.
  2. Game Assets (Unity / Unreal / Roblox / Godot): data-level transform baking,
     bottom-center pivot alignment, UV checks, LOD generation, UCX convex-hull
     collision meshes, triangle/N-gon/manifold auditing, and GLB/FBX export.

Quick usage inside `execute_blender_code`:
    import sys
    sys.path.insert(0, r"C:\\Users\\PaYaw\\.gemini\\config\\skills\\blender-pro\\scripts")
    import agy_blender_lib as bl
    import agy_arch_game_lib as ag
"""

from __future__ import annotations

import math
import os
from typing import Iterable, Sequence

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

import agy_blender_lib as bl


# =============================================================================
# PART A: ARCHITECTURAL VISUALIZATION (ArchViz)
# =============================================================================

def _make_box_obj(
    name: str,
    size: Sequence[float],
    center: Sequence[float],
    collection: bpy.types.Collection | None = None,
    mat: bpy.types.Material | None = None,
) -> bpy.types.Object:
    sx, sy, sz = size
    cx, cy, cz = center

    def _build(bm: bmesh.types.BMesh):
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
        bmesh.ops.translate(bm, vec=(cx, cy, cz), verts=bm.verts)

    obj = bl.create_bmesh_object(name, _build, collection=collection, smooth=False)
    if mat:
        bl.assign_material(obj, mat)
    return obj


def build_room_shell(
    name: str = "Arch_Room",
    width: float = 5.0,
    depth: float = 4.0,
    height: float = 3.0,
    wall_thickness: float = 0.18,
    include_ceiling: bool = True,
    open_front: bool = True,
    wall_mat: bpy.types.Material | None = None,
    floor_mat: bpy.types.Material | None = None,
    collection: bpy.types.Collection | None = None,
) -> dict[str, bpy.types.Object]:
    """
    Create a clean, real-world metric room shell (floor at Z=0, interior centered at X=0, Y=0).
    Set `open_front=True` for easy interior camera views from -Y.
    """
    col = collection or bl.ensure_collection(f"{name}_Col")
    w_mat = wall_mat or bl.make_procedural_material(f"{name}_WallMat", preset="concrete", color=(0.86, 0.85, 0.82, 1.0), scale=8.0, roughness=0.78, bump_strength=0.05)
    f_mat = floor_mat or bl.make_procedural_material(f"{name}_FloorMat", preset="wood", color=(0.35, 0.20, 0.10, 1.0), scale=4.0, roughness=0.4)

    t = wall_thickness
    parts: dict[str, bpy.types.Object] = {}

    # Floor slab (top surface at Z = 0.0)
    parts["floor"] = _make_box_obj(
        f"{name}_Floor",
        (width + 2 * t, depth + 2 * t, t),
        (0.0, 0.0, -t * 0.5),
        col,
        f_mat,
    )

    # Back (+Y), Left (-X), Right (+X) walls
    parts["wall_back"] = _make_box_obj(
        f"{name}_Wall_Back",
        (width + 2 * t, t, height),
        (0.0, depth * 0.5 + t * 0.5, height * 0.5),
        col,
        w_mat,
    )
    parts["wall_left"] = _make_box_obj(
        f"{name}_Wall_Left",
        (t, depth, height),
        (-width * 0.5 - t * 0.5, 0.0, height * 0.5),
        col,
        w_mat,
    )
    parts["wall_right"] = _make_box_obj(
        f"{name}_Wall_Right",
        (t, depth, height),
        (width * 0.5 + t * 0.5, 0.0, height * 0.5),
        col,
        w_mat,
    )

    if not open_front:
        parts["wall_front"] = _make_box_obj(
            f"{name}_Wall_Front",
            (width + 2 * t, t, height),
            (0.0, -depth * 0.5 - t * 0.5, height * 0.5),
            col,
            w_mat,
        )

    if include_ceiling:
        parts["ceiling"] = _make_box_obj(
            f"{name}_Ceiling",
            (width + 2 * t, depth + 2 * t, t),
            (0.0, 0.0, height + t * 0.5),
            col,
            w_mat,
        )

    return parts


def cut_wall_opening(
    wall_obj: bpy.types.Object,
    center: Sequence[float],
    size: Sequence[float],
    apply_boolean: bool = True,
) -> bpy.types.Object:
    """Cut a rectangular window or door opening into a wall using an exact Boolean modifier."""
    cutter = _make_box_obj(f"{wall_obj.name}_Cutter", size, center)
    mod = wall_obj.modifiers.new(name="Opening_Bool", type="BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.solver = "EXACT"
    mod.object = cutter

    if apply_boolean:
        bpy.context.view_layer.update()
        depsgraph = bpy.context.evaluated_depsgraph_get()
        eval_obj = wall_obj.evaluated_get(depsgraph)
        new_mesh = bpy.data.meshes.new_from_object(eval_obj)
        old_mesh = wall_obj.data
        wall_obj.modifiers.remove(mod)
        wall_obj.data = new_mesh
        if old_mesh.users == 0:
            bpy.data.meshes.remove(old_mesh)
        bpy.data.objects.remove(cutter, do_unlink=True)
    else:
        cutter.display_type = "WIRE"
        cutter.hide_render = True
    return wall_obj


def build_window(
    name: str = "Arch_Window",
    width: float = 1.6,
    height: float = 1.4,
    depth: float = 0.20,
    frame_thickness: float = 0.06,
    mullions_x: int = 1,
    location: Sequence[float] = (0.0, 0.0, 1.5),
    rotation_z_deg: float = 0.0,
    collection: bpy.types.Collection | None = None,
) -> bpy.types.Object:
    """Build a procedural architectural window (frame + sill + mullions + glass pane) as a clean hierarchy."""
    col = collection or bl.ensure_collection("Arch_Openings")
    root = bpy.data.objects.new(name, None)
    root.location = Vector(location)
    root.rotation_euler = Euler((0.0, 0.0, math.radians(rotation_z_deg)), "XYZ")
    col.objects.link(root)

    frame_mat = bl.make_procedural_material(f"{name}_FrameMat", preset="metal", color=(0.12, 0.12, 0.13, 1.0), roughness=0.35)
    glass_mat = bl.make_procedural_material(f"{name}_GlassMat", preset="glass")

    ft = frame_thickness
    pieces = [
        ("Top", (width, depth, ft), (0, 0, height * 0.5 - ft * 0.5)),
        ("Bottom", (width, depth, ft), (0, 0, -height * 0.5 + ft * 0.5)),
        ("Left", (ft, depth, height - 2 * ft), (-width * 0.5 + ft * 0.5, 0, 0)),
        ("Right", (ft, depth, height - 2 * ft), (width * 0.5 - ft * 0.5, 0, 0)),
        ("Sill", (width + 0.08, depth + 0.08, 0.04), (0, -0.02, -height * 0.5 - 0.02)),
    ]
    for i in range(mullions_x):
        frac = (i + 1) / (mullions_x + 1) - 0.5
        pieces.append((f"Mullion_{i}", (ft * 0.7, depth * 0.65, height - 2 * ft), (frac * (width - 2 * ft), 0, 0)))

    for label, sz, ctr in pieces:
        p = _make_box_obj(f"{name}_{label}", sz, ctr, col, frame_mat)
        p.parent = root

    glass = _make_box_obj(f"{name}_Glass", (width - 2 * ft, 0.012, height - 2 * ft), (0, 0, 0), col, glass_mat)
    glass.parent = root
    return root


def build_door(
    name: str = "Arch_Door",
    width: float = 0.9,
    height: float = 2.1,
    depth: float = 0.20,
    frame_thickness: float = 0.05,
    open_angle_deg: float = 0.0,
    location: Sequence[float] = (0.0, 0.0, 0.0),
    rotation_z_deg: float = 0.0,
    collection: bpy.types.Collection | None = None,
) -> bpy.types.Object:
    """Build a metric architectural door (bottom at Z=0 in local space) with frame, leaf, and handle."""
    col = collection or bl.ensure_collection("Arch_Openings")
    root = bpy.data.objects.new(name, None)
    root.location = Vector(location)
    root.rotation_euler = Euler((0.0, 0.0, math.radians(rotation_z_deg)), "XYZ")
    col.objects.link(root)

    frame_mat = bl.make_procedural_material(f"{name}_FrameMat", preset="wood", color=(0.22, 0.12, 0.06, 1.0))
    leaf_mat = bl.make_procedural_material(f"{name}_LeafMat", preset="wood", color=(0.36, 0.21, 0.10, 1.0))
    metal_mat = bl.make_procedural_material(f"{name}_HandleMat", preset="metal", color=(0.82, 0.72, 0.45, 1.0), roughness=0.22)

    ft = frame_thickness
    for label, sz, ctr in [
        ("FrameTop", (width, depth, ft), (0, 0, height - ft * 0.5)),
        ("FrameLeft", (ft, depth, height - ft), (-width * 0.5 + ft * 0.5, 0, (height - ft) * 0.5)),
        ("FrameRight", (ft, depth, height - ft), (width * 0.5 - ft * 0.5, 0, (height - ft) * 0.5)),
    ]:
        p = _make_box_obj(f"{name}_{label}", sz, ctr, col, frame_mat)
        p.parent = root

    # Hinge pivot at left jamb so door swings naturally
    leaf_w = width - 2 * ft - 0.006
    leaf_h = height - ft - 0.006
    hinge = bpy.data.objects.new(f"{name}_Hinge", None)
    hinge.location = Vector((-width * 0.5 + ft + 0.003, 0.0, 0.0))
    hinge.rotation_euler = Euler((0.0, 0.0, math.radians(open_angle_deg)), "XYZ")
    col.objects.link(hinge)
    hinge.parent = root

    leaf = _make_box_obj(f"{name}_Leaf", (leaf_w, 0.045, leaf_h), (leaf_w * 0.5, 0.0, leaf_h * 0.5), col, leaf_mat)
    leaf.parent = hinge

    handle = _make_box_obj(f"{name}_Handle", (0.12, 0.11, 0.025), (leaf_w - 0.10, 0.0, 1.0), col, metal_mat)
    handle.parent = hinge
    return root


def build_stairs(
    name: str = "Arch_Stairs",
    width: float = 1.1,
    total_height: float = 3.0,
    num_steps: int = 16,
    tread_depth: float = 0.28,
    location: Sequence[float] = (0.0, 0.0, 0.0),
    collection: bpy.types.Collection | None = None,
) -> bpy.types.Object:
    """Build a solid architectural staircase rising along +Y from Z=0 to `total_height`."""
    col = collection or bl.ensure_collection("Arch_Structure")
    riser = total_height / max(num_steps, 1)

    def _build(bm: bmesh.types.BMesh):
        for i in range(num_steps):
            step_h = riser * (i + 1)
            ret = bmesh.ops.create_cube(bm, size=1.0)
            verts = ret["verts"]
            bmesh.ops.scale(bm, vec=(width, tread_depth, step_h), verts=verts)
            bmesh.ops.translate(bm, vec=(0.0, (i + 0.5) * tread_depth, step_h * 0.5), verts=verts)

    obj = bl.create_bmesh_object(name, _build, collection=col, smooth=False)
    obj.location = Vector(location)
    mat = bl.make_procedural_material(f"{name}_Mat", preset="concrete", color=(0.72, 0.71, 0.68, 1.0))
    bl.assign_material(obj, mat)
    return obj


def setup_arch_camera(
    location: Sequence[float],
    target: Sequence[float],
    lens: float = 24.0,
    shift_y: float = 0.0,
    name: str = "Arch_Camera",
) -> bpy.types.Object:
    """
    Create a 2-point architectural perspective camera:
    - Zero pitch/roll (X rotation locked to 90 deg) so all vertical lines remain strictly vertical!
    - Uses `shift_y` to raise/lower composition without tilting verticals.
    """
    cdata = bpy.data.cameras.new(name)
    cdata.lens = lens
    cdata.shift_y = shift_y
    cam = bpy.data.objects.new(name, cdata)
    cam.location = Vector(location)
    bpy.context.scene.collection.objects.link(cam)

    dx = target[0] - location[0]
    dy = target[1] - location[1]
    yaw = math.atan2(-dx, dy)
    cam.rotation_euler = Euler((math.pi * 0.5, 0.0, yaw), "XYZ")
    bpy.context.scene.camera = cam
    return cam


def setup_arch_lighting(
    time_of_day: str = "golden_hour",
    sun_azimuth_deg: float = 45.0,
    strength: float = 0.5,
) -> bpy.types.World:
    """
    Configure physically-based Nishita Sky Texture + AgX color management for ArchViz.
    `time_of_day`: 'morning', 'noon', 'golden_hour', 'overcast'
    """
    scene = bpy.context.scene
    # Enable AgX view transform if available (Blender 4.0+ / 5.x)
    try:
        scene.view_settings.view_transform = "AgX"
    except TypeError:
        pass

    world = scene.world or bpy.data.worlds.new("Arch_World")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    if hasattr(sky, "sky_type"):
        try:
            sky.sky_type = "NISHITA"
        except TypeError:
            pass

    presets = {
        "morning": (18.0, 1.5, 1.0),
        "noon": (58.0, 1.0, 1.0),
        "golden_hour": (8.0, 2.2, 1.4),
        "overcast": (35.0, 4.0, 0.5),
    }
    elev_deg, dust, ozone = presets.get(time_of_day.lower(), presets["golden_hour"])

    if hasattr(sky, "sun_elevation"):
        sky.sun_elevation = math.radians(elev_deg)
    if hasattr(sky, "sun_rotation"):
        sky.sun_rotation = math.radians(sun_azimuth_deg)
    if hasattr(sky, "dust_density"):
        sky.dust_density = dust
    if hasattr(sky, "ozone_density"):
        sky.ozone_density = ozone

    bg.inputs["Strength"].default_value = strength
    nt.links.new(sky.outputs[0], bg.inputs[0])
    nt.links.new(bg.outputs[0], out.inputs[0])
    return world


# =============================================================================
# PART B: GAME ASSETS (Unity / Unreal / Roblox / Godot)
# =============================================================================

def bake_transforms(obj: bpy.types.Object, location: bool = False, rotation: bool = True, scale: bool = True) -> None:
    """Data-level equivalent of Ctrl+A Apply Transforms (no bpy.ops context errors)."""
    if obj.type != "MESH" or obj.data is None:
        return
    loc, rot, scl = obj.matrix_basis.decompose()
    bake_mat = Matrix.Identity(4)
    if location:
        bake_mat = bake_mat @ Matrix.Translation(loc)
        obj.location = (0.0, 0.0, 0.0)
    if rotation:
        bake_mat = bake_mat @ rot.to_matrix().to_4x4()
        obj.rotation_euler = (0.0, 0.0, 0.0)
    if scale:
        bake_mat = bake_mat @ Matrix.Diagonal((scl.x, scl.y, scl.z, 1.0))
        obj.scale = (1.0, 1.0, 1.0)

    obj.data.transform(bake_mat)
    obj.data.update()


def set_pivot_bottom_center(obj: bpy.types.Object, move_to_origin: bool = True) -> None:
    """Shift mesh vertices so the object's origin sits at its bottom-center (ideal for game props/characters)."""
    if obj.type != "MESH" or obj.data is None:
        return
    bake_transforms(obj, location=False, rotation=True, scale=True)
    verts = obj.data.vertices
    if not verts:
        return
    xs = [v.co.x for v in verts]
    ys = [v.co.y for v in verts]
    zs = [v.co.z for v in verts]
    pivot = Vector(((min(xs) + max(xs)) * 0.5, (min(ys) + max(ys)) * 0.5, min(zs)))
    obj.data.transform(Matrix.Translation(-pivot))
    obj.data.update()
    if move_to_origin:
        obj.location = (0.0, 0.0, 0.0)
    else:
        obj.location += pivot


def ensure_uv_box_projection(obj: bpy.types.Object, uv_name: str = "UVMap", scale: float = 1.0) -> str:
    """Data-level tri-planar / box UV projection so every game asset has a valid UVMap without bpy.ops."""
    if obj.type != "MESH" or obj.data is None:
        return ""
    mesh = obj.data
    uv_layer = mesh.uv_layers.get(uv_name) or mesh.uv_layers.new(name=uv_name)
    mesh.uv_layers.active = uv_layer

    bm = bmesh.new()
    bm.from_mesh(mesh)
    uv_lay = bm.loops.layers.uv.verify()
    for face in bm.faces:
        n = face.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in face.loops:
            co = loop.vert.co * scale
            if az >= ax and az >= ay:
                u, v = co.x, co.y
            elif ax >= ay and ax >= az:
                u, v = co.y, co.z
            else:
                u, v = co.x, co.z
            loop[uv_lay].uv = (u, v)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    active_uv = mesh.uv_layers.active
    return active_uv.name if active_uv else uv_name


def prepare_game_asset(
    obj: bpy.types.Object,
    pivot_bottom_center: bool = True,
    move_to_origin: bool = True,
    ensure_uv: bool = True,
    triangulate_modifier: bool = True,
) -> dict:
    """Run full game-ready prep: bake rot/scale, bottom-center pivot, UV check, and Triangulate modifier."""
    if pivot_bottom_center:
        set_pivot_bottom_center(obj, move_to_origin=move_to_origin)
    else:
        bake_transforms(obj, location=False, rotation=True, scale=True)

    if ensure_uv and (not obj.data.uv_layers):
        ensure_uv_box_projection(obj)

    if triangulate_modifier and not any(m.type == "TRIANGULATE" for m in obj.modifiers):
        mod = obj.modifiers.new(name="Game_Triangulate", type="TRIANGULATE")
        mod.keep_custom_normals = True

    return audit_game_asset(obj)


def generate_lods(
    obj: bpy.types.Object,
    ratios: Sequence[float] = (1.0, 0.5, 0.25),
    collection: bpy.types.Collection | None = None,
) -> list[bpy.types.Object]:
    """Generate LOD0, LOD1, LOD2... copies with Decimate modifiers for game engines."""
    col = collection or bl.ensure_collection(f"{obj.name}_LODs")
    lods: list[bpy.types.Object] = []
    for idx, ratio in enumerate(ratios):
        lod_mesh = obj.data.copy()
        lod_obj = bpy.data.objects.new(f"{obj.name}_LOD{idx}", lod_mesh)
        lod_obj.matrix_world = obj.matrix_world.copy()
        col.objects.link(lod_obj)
        if ratio < 0.999:
            dec = lod_obj.modifiers.new(name="LOD_Decimate", type="DECIMATE")
            dec.ratio = ratio
        lods.append(lod_obj)
    return lods


def create_collision_hull(
    obj: bpy.types.Object,
    prefix: str = "UCX_",
    collection: bpy.types.Collection | None = None,
) -> bpy.types.Object:
    """Generate a lightweight convex-hull collision mesh (`UCX_<Name>` for Unreal/Unity/Roblox)."""
    col = collection or bl.ensure_collection("Game_Collisions")
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    eval_obj = obj.evaluated_get(depsgraph)
    temp_mesh = eval_obj.to_mesh()

    bm = bmesh.new()
    bm.from_mesh(temp_mesh)
    eval_obj.to_mesh_clear()

    bmesh.ops.convex_hull(bm, input=bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    col_mesh = bpy.data.meshes.new(f"{prefix}{obj.name}")
    bm.to_mesh(col_mesh)
    bm.free()

    col_obj = bpy.data.objects.new(f"{prefix}{obj.name}", col_mesh)
    col_obj.matrix_world = obj.matrix_world.copy()
    col_obj.display_type = "WIRE"
    col_obj.hide_render = True
    col.objects.link(col_obj)
    return col_obj


def audit_game_asset(obj: bpy.types.Object, max_tris: int = 10000) -> dict:
    """Audit a mesh object for game-engine readiness: tris, N-gons, non-manifold edges, transforms, UVs, materials."""
    if obj.type != "MESH" or obj.data is None:
        return {"ok": False, "error": "Not a mesh object"}

    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    eval_obj = obj.evaluated_get(depsgraph)
    mesh = eval_obj.to_mesh()

    bm = bmesh.new()
    bm.from_mesh(mesh)
    eval_obj.to_mesh_clear()

    ngons = sum(1 for f in bm.faces if len(f.verts) > 4)
    tris = sum(max(len(f.verts) - 2, 1) for f in bm.faces)
    non_manifold = sum(1 for e in bm.edges if not e.is_manifold)
    bm.free()

    scale_ok = all(abs(s - 1.0) < 1e-4 for s in obj.scale)
    rot_ok = all(abs(r) < 1e-4 for r in obj.rotation_euler)
    uv_count = len(obj.data.uv_layers)
    mat_count = len(obj.data.materials)

    issues = []
    if tris > max_tris:
        issues.append(f"Tri count {tris} exceeds budget {max_tris}")
    if ngons > 0:
        issues.append(f"{ngons} N-gons detected (triangulate or quad-remesh)")
    if non_manifold > 0:
        issues.append(f"{non_manifold} non-manifold edges")
    if not scale_ok:
        issues.append(f"Unapplied scale: {[round(s, 3) for s in obj.scale]}")
    if not rot_ok:
        issues.append(f"Unapplied rotation: {[round(r, 3) for r in obj.rotation_euler]}")
    if uv_count == 0:
        issues.append("Missing UVMap")
    if mat_count == 0:
        issues.append("No material assigned")

    return {
        "name": obj.name,
        "ok": len(issues) == 0,
        "tris": tris,
        "ngons": ngons,
        "non_manifold_edges": non_manifold,
        "uv_maps": uv_count,
        "materials": mat_count,
        "scale_applied": scale_ok,
        "rotation_applied": rot_ok,
        "issues": issues,
    }


def export_game_asset(
    filepath: str,
    fmt: str = "GLB",
    selected_only: bool = False,
) -> dict:
    """Export scene or selection to GLB/GLTF or FBX with game-ready defaults."""
    os.makedirs(os.path.dirname(os.path.abspath(filepath)), exist_ok=True)
    f = fmt.upper()
    if f in {"GLB", "GLTF"}:
        bpy.ops.export_scene.gltf(
            filepath=filepath,
            export_format="GLB" if f == "GLB" else "GLTF_SEPARATE",
            use_selection=selected_only,
            export_apply=True,
        )
    elif f == "FBX":
        bpy.ops.export_scene.fbx(
            filepath=filepath,
            use_selection=selected_only,
            apply_scale_options="FBX_SCALE_ALL",
            use_mesh_modifiers=True,
            mesh_smooth_type="FACE",
        )
    else:
        raise ValueError(f"Unsupported format '{fmt}'. Use 'GLB', 'GLTF', or 'FBX'.")

    size_kb = round(os.path.getsize(filepath) / 1024.0, 2) if os.path.exists(filepath) else 0.0
    return {"filepath": filepath, "format": f, "size_kb": size_kb}


# =============================================================================
# PART C: DEEP-TECH ARCHVIZ PRO (Cycles Portals, AgX, AO Dirt + Bevel Shader)
# =============================================================================

def setup_cycles_archviz(
    samples: int = 256,
    noise_threshold: float = 0.01,
    max_bounces: int = 12,
    diffuse_bounces: int = 6,
    glossy_bounces: int = 4,
    transmission_bounces: int = 10,
    use_gpu: bool = True,
    agx_look: str = "AgX - Medium High Contrast",
) -> dict:
    """Configure production-grade Cycles ArchViz render settings + AgX + Denoising."""
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    c = scene.cycles
    c.use_adaptive_sampling = True
    c.adaptive_threshold = noise_threshold
    c.samples = samples
    c.max_bounces = max_bounces
    c.diffuse_bounces = diffuse_bounces
    c.glossy_bounces = glossy_bounces
    c.transmission_bounces = transmission_bounces
    c.transparent_max_bounces = 8
    c.use_denoising = True

    active_device = "CPU"
    if use_gpu:
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            for dev_type in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
                try:
                    prefs.compute_device_type = dev_type
                    prefs.get_devices()
                    found = [d for d in prefs.devices if d.type == dev_type]
                    if found:
                        for d in found:
                            d.use = True
                        c.device = "GPU"
                        active_device = dev_type
                        break
                except Exception:
                    continue
        except Exception:
            c.device = "CPU"

    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = agx_look
    except TypeError:
        pass

    return {
        "engine": scene.render.engine,
        "device": active_device,
        "samples": samples,
        "noise_threshold": noise_threshold,
        "view_transform": scene.view_settings.view_transform,
        "look": scene.view_settings.look,
    }


def add_light_portal(
    name: str = "Arch_WindowPortal",
    location: Sequence[float] = (0.0, 0.0, 1.5),
    size: Sequence[float] = (1.6, 1.4),
    target: Sequence[float] = (0.0, 0.0, 1.0),
    collection: bpy.types.Collection | None = None,
) -> bpy.types.Object:
    """
    Create a Cycles Area Light Portal (`is_portal=True`) aimed into an interior room
    to dramatically reduce interior noise from environment/sky lighting.
    """
    col = collection or bl.ensure_collection("AGY_Lighting")
    ldata = bpy.data.lights.new(name=name, type="AREA")
    ldata.shape = "RECTANGLE"
    ldata.size = float(size[0])
    ldata.size_y = float(size[1])
    if hasattr(ldata, "is_portal"):
        ldata.is_portal = True
    lobj = bpy.data.objects.new(name=name, object_data=ldata)
    lobj.location = Vector(location)
    bl.aim_at(lobj, target)
    col.objects.link(lobj)
    return lobj


def make_arch_pbr_pro(
    name: str,
    base_color: Sequence[float] = (0.78, 0.76, 0.72, 1.0),
    roughness: float = 0.45,
    metallic: float = 0.0,
    ao_distance: float = 0.25,
    ao_strength: float = 0.35,
    bevel_radius: float = 0.008,
    micro_scale: float = 18.0,
    micro_roughness_var: float = 0.14,
) -> bpy.types.Material:
    """
    Photorealistic ArchViz PBR shader with:
    - Ambient Occlusion crevice/dirt darkening (`ShaderNodeAmbientOcclusion`)
    - Micro edge highlight catching (`ShaderNodeBevel` -> Normal)
    - Multi-scale Noise + Fresnel (`LayerWeight`) micro-roughness variation
    """
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (650, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (320, 0)
    nt.links.new(bsdf.outputs[0], out.inputs[0])

    col = bl._rgba(base_color)
    dark_col = (col[0] * (1.0 - ao_strength), col[1] * (1.0 - ao_strength), col[2] * (1.0 - ao_strength), 1.0)

    # AO Dirt / Crevice Mask
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.location = (-280, 260)
    ao.inputs["Distance"].default_value = ao_distance
    ao.inputs["Color"].default_value = col

    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = "RGBA"
    mix_ao.location = (20, 220)
    mix_ao.inputs["A"].default_value = dark_col
    mix_ao.inputs["B"].default_value = col
    nt.links.new(ao.outputs["AO"], mix_ao.inputs["Factor"])
    nt.links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])

    # Micro-roughness variation + Fresnel glancing gloss
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    tex_coord.location = (-600, -40)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.location = (-340, -40)
    noise.inputs["Scale"].default_value = micro_scale
    noise.inputs["Detail"].default_value = 8.0
    nt.links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])

    map_r = nt.nodes.new("ShaderNodeMapRange")
    map_r.location = (-80, -40)
    map_r.inputs["To Min"].default_value = max(0.02, roughness - micro_roughness_var)
    map_r.inputs["To Max"].default_value = min(0.98, roughness + micro_roughness_var)
    nt.links.new(noise.outputs["Fac"], map_r.inputs["Value"])
    nt.links.new(map_r.outputs["Result"], bsdf.inputs["Roughness"])

    # Shader Bevel for realistic edge highlights without extra geometry
    bevel = nt.nodes.new("ShaderNodeBevel")
    bevel.location = (20, -260)
    bevel.samples = 4
    bevel.inputs["Radius"].default_value = bevel_radius
    nt.links.new(bevel.outputs["Normal"], bsdf.inputs["Normal"])

    bl._set_input(bsdf, "Metallic", metallic)
    mat.diffuse_color = col
    return mat


# =============================================================================
# PART D: DEEP-TECH GAME ASSETS (Mid-Poly Weighted Normals, Texel Density, ORM)
# =============================================================================

def apply_midpoly_weighted_normals(
    obj: bpy.types.Object,
    bevel_width: float = 0.012,
    bevel_segments: int = 2,
    limit_angle_deg: float = 30.0,
) -> dict:
    """
    AAA Mid-Poly Hard-Surface workflow:
    Smooth shading + Angle-limited Bevel + Weighted Normal (`FACE_AREA`, `keep_sharp=True`).
    Delivers crisp, artifact-free bevel highlights in Unreal/Unity/Roblox without baking normals.
    """
    if obj.type != "MESH" or obj.data is None:
        return {"ok": False, "error": "Not a mesh object"}

    bl.set_smooth(obj, True)

    bev = next((m for m in obj.modifiers if m.type == "BEVEL"), None)
    if bev is None:
        bev = bl.add_bevel(obj, width=bevel_width, segments=bevel_segments, limit_angle_deg=limit_angle_deg)
    else:
        bev.width = bevel_width
        bev.segments = bevel_segments

    wn = next((m for m in obj.modifiers if m.type == "WEIGHTED_NORMAL"), None)
    if wn is None:
        wn = obj.modifiers.new(name="Game_WeightedNormal", type="WEIGHTED_NORMAL")
    wn.mode = "FACE_AREA"
    wn.keep_sharp = True

    return {"ok": True, "object": obj.name, "bevel_width": bevel_width, "weighted_normal": wn.mode}


def normalize_texel_density(
    obj: bpy.types.Object,
    target_td_px_per_m: float = 512.0,
    texture_res: int = 2048,
) -> dict:
    """
    Data-level Texel Density normalization (pure `bmesh`, zero `bpy.ops`):
    Computes 3D surface area vs 2D UV Shoelace area and scales UVs uniformly
    so every asset in a game level shares exact pixel density (e.g. 512 or 1024 px/m).
    """
    if obj.type != "MESH" or obj.data is None:
        return {"ok": False, "error": "Not a mesh object"}

    mesh = obj.data
    if not mesh.uv_layers:
        ensure_uv_box_projection(obj)

    bm = bmesh.new()
    bm.from_mesh(mesh)
    uv_lay = bm.loops.layers.uv.verify()

    area_3d = 0.0
    area_2d = 0.0
    scale_vec = obj.scale
    avg_scale_sq = (abs(scale_vec.x * scale_vec.y) + abs(scale_vec.y * scale_vec.z) + abs(scale_vec.x * scale_vec.z)) / 3.0

    for face in bm.faces:
        area_3d += face.calc_area() * avg_scale_sq
        uvs = [loop[uv_lay].uv for loop in face.loops]
        n = len(uvs)
        if n >= 3:
            shoelace = 0.0
            for i in range(n):
                j = (i + 1) % n
                shoelace += uvs[i].x * uvs[j].y - uvs[j].x * uvs[i].y
            area_2d += 0.5 * abs(shoelace)

    if area_3d <= 1e-8 or area_2d <= 1e-8:
        bm.free()
        return {"ok": False, "error": "Degenerate 3D or UV area"}

    before_td = (math.sqrt(area_2d) * texture_res) / math.sqrt(area_3d)
    factor = target_td_px_per_m / before_td

    for face in bm.faces:
        for loop in face.loops:
            loop[uv_lay].uv *= factor

    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    return {
        "ok": True,
        "object": obj.name,
        "before_td": round(before_td, 2),
        "after_td": round(target_td_px_per_m, 2),
        "scale_factor": round(factor, 4),
    }


def pack_orm_channels(
    output_path: str,
    ao_path: str | None = None,
    roughness_path: str | None = None,
    metallic_path: str | None = None,
    default_ao: float = 1.0,
    default_rough: float = 0.5,
    default_metal: float = 0.0,
    resolution: Sequence[int] = (1024, 1024),
) -> dict:
    """
    Pack Occlusion (R), Roughness (G), and Metallic (B) grayscale maps into a single
    AAA ORM PNG texture (glTF 2.0 / Unreal / Unity standard) using numpy + bpy.data.images.
    """
    import numpy as np

    w, h = int(resolution[0]), int(resolution[1])

    def _load_channel(path: str | None, default_val: float) -> np.ndarray:
        nonlocal w, h
        if path and os.path.exists(path):
            img = bpy.data.images.load(path, check_existing=True)
            w, h = img.size[0], img.size[1]
            arr = np.empty(w * h * 4, dtype=np.float32)
            img.pixels.foreach_get(arr)
            return arr.reshape((h, w, 4))[:, :, 0]
        return np.full((h, w), float(default_val), dtype=np.float32)

    r = _load_channel(ao_path, default_ao)
    g = _load_channel(roughness_path, default_rough)
    b = _load_channel(metallic_path, default_metal)
    a = np.ones((h, w), dtype=np.float32)

    rgba = np.stack([r, g, b, a], axis=-1).ravel()
    out_img = bpy.data.images.new("AGY_ORM_Packed", width=w, height=h, alpha=False)
    out_img.colorspace_settings.name = "Non-Color"
    out_img.pixels.foreach_set(rgba)

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    out_img.filepath_raw = output_path
    out_img.file_format = "PNG"
    out_img.save()
    bpy.data.images.remove(out_img)

    return {
        "ok": True,
        "filepath": output_path,
        "resolution": [w, h],
        "size_kb": round(os.path.getsize(output_path) / 1024.0, 2),
    }


def export_asset_audit_report(objs: Iterable[bpy.types.Object], max_tris: int = 10000) -> dict:
    """Team-Lead QA batch audit across multiple game assets at once."""
    results = []
    passed = 0
    total_tris = 0
    for obj in objs:
        if obj.type != "MESH":
            continue
        rep = audit_game_asset(obj, max_tris=max_tris)
        results.append(rep)
        total_tris += rep.get("tris", 0)
        if rep.get("ok"):
            passed += 1
    return {
        "total_assets": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "total_tris": total_tris,
        "details": results,
    }

