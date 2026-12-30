"""
agy_blender_lib.py — Antigravity's reusable, data-level Blender 4.x / 5.x helper library.

Design principles:
- Pure data-level `bpy.data` & `bmesh` API (avoids fragile `bpy.ops` UI context errors).
- Localization-safe node lookups (always by `node.type`, never by display name).
- Version-safe Blender 4.x / 5.x compatibility (Principled BSDF sockets, EEVEE/EEVEE_NEXT, smooth shading).
- World-space bounding box grounding & relational placement (SceneCraft / LL3M pattern).

Quick usage inside `execute_blender_code`:
    import sys
    sys.path.insert(0, r"C:\\Users\\PaYaw\\.gemini\\config\\skills\\blender-pro\\scripts")
    import agy_blender_lib as bl
"""

from __future__ import annotations

import math
from typing import Callable, Iterable, Sequence

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector


# =============================================================================
# 1. Version & Engine Helpers
# =============================================================================

def blender_version() -> tuple[int, int, int]:
    return tuple(bpy.app.version)


def set_render_engine(preferred: str = "EEVEE", samples: int = 32) -> str:
    """Version-safe render engine switcher (handles EEVEE vs BLENDER_EEVEE_NEXT vs CYCLES)."""
    scene = bpy.context.scene
    pref = preferred.upper()
    candidates = []
    if "CYCLE" in pref:
        candidates = ["CYCLES"]
    elif "WORKBENCH" in pref:
        candidates = ["BLENDER_WORKBENCH"]
    else:
        candidates = ["BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"]

    for eng in candidates:
        try:
            scene.render.engine = eng
            break
        except TypeError:
            continue

    active = scene.render.engine
    if active == "CYCLES":
        scene.cycles.samples = samples
        scene.cycles.use_denoising = True
    elif hasattr(scene, "eevee"):
        if hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = samples
    return active


# =============================================================================
# 2. Scene & Collection Management (Data-Level)
# =============================================================================

def ensure_collection(
    name: str,
    parent: bpy.types.Collection | None = None,
    clear: bool = False,
) -> bpy.types.Collection:
    """Get or create a collection and link it to parent (or scene root)."""
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        target_parent = parent or bpy.context.scene.collection
        target_parent.children.link(col)
    elif clear:
        for obj in list(col.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
    return col


def link_to_collection(obj: bpy.types.Object, col: bpy.types.Collection) -> None:
    """Move object cleanly into `col` without leaving duplicates in other collections."""
    for existing in list(obj.users_collection):
        existing.objects.unlink(obj)
    col.objects.link(obj)


def clean_scene(keep_cameras: bool = False, keep_lights: bool = False) -> int:
    """Remove objects from the current scene cleanly using data-level API."""
    removed = 0
    for obj in list(bpy.context.scene.objects):
        if keep_cameras and obj.type == "CAMERA":
            continue
        if keep_lights and obj.type == "LIGHT":
            continue
        bpy.data.objects.remove(obj, do_unlink=True)
        removed += 1
    bpy.ops.outliner.orphans_purge(do_recursive=True) if hasattr(bpy.ops.outliner, "orphans_purge") else None
    return removed


# =============================================================================
# 3. World Bounding Box & Relational Placement
# =============================================================================

def _iter_mesh_objects(objs: bpy.types.Object | Iterable[bpy.types.Object]) -> list[bpy.types.Object]:
    if isinstance(objs, bpy.types.Object):
        root_list = [objs]
    else:
        root_list = list(objs)
    result: list[bpy.types.Object] = []
    seen = set()
    for obj in root_list:
        stack = [obj]
        while stack:
            cur = stack.pop()
            if cur.name in seen:
                continue
            seen.add(cur.name)
            if cur.type in {"MESH", "CURVE", "SURFACE", "FONT", "META"}:
                result.append(cur)
            stack.extend(cur.children)
    return result


def get_world_bbox(
    objs: bpy.types.Object | Iterable[bpy.types.Object],
) -> dict[str, Vector]:
    """Compute accurate world-space AABB for an object (including children) or list of objects."""
    bpy.context.view_layer.update()
    targets = _iter_mesh_objects(objs)
    if not targets:
        if isinstance(objs, bpy.types.Object):
            p = objs.matrix_world.translation.copy()
            return {"min": p.copy(), "max": p.copy(), "center": p.copy(), "size": Vector((0, 0, 0))}
        raise ValueError("No geometry objects provided to get_world_bbox.")

    mins = Vector((float("inf"), float("inf"), float("inf")))
    maxs = Vector((float("-inf"), float("-inf"), float("-inf")))

    for obj in targets:
        mw = obj.matrix_world
        for corner in obj.bound_box:
            wc = mw @ Vector(corner)
            mins.x = min(mins.x, wc.x)
            mins.y = min(mins.y, wc.y)
            mins.z = min(mins.z, wc.z)
            maxs.x = max(maxs.x, wc.x)
            maxs.y = max(maxs.y, wc.y)
            maxs.z = max(maxs.z, wc.z)

    return {
        "min": mins,
        "max": maxs,
        "center": (mins + maxs) * 0.5,
        "size": maxs - mins,
    }


def ground_object(obj: bpy.types.Object, z: float = 0.0) -> dict[str, Vector]:
    """Shift `obj` vertically so its world-space bottom rests exactly at `z`."""
    bb = get_world_bbox(obj)
    obj.location.z += z - bb["min"].z
    return get_world_bbox(obj)


def place_on_top(
    obj: bpy.types.Object,
    target: bpy.types.Object,
    offset: Sequence[float] = (0.0, 0.0, 0.0),
    align_xy: bool = True,
) -> dict[str, Vector]:
    """Place `obj` resting cleanly on top of `target`'s world bounding box."""
    t_bb = get_world_bbox(target)
    o_bb = get_world_bbox(obj)
    if align_xy:
        obj.location.x += (t_bb["center"].x - o_bb["center"].x) + offset[0]
        obj.location.y += (t_bb["center"].y - o_bb["center"].y) + offset[1]
    else:
        obj.location.x += offset[0]
        obj.location.y += offset[1]
    obj.location.z += (t_bb["max"].z - o_bb["min"].z) + offset[2]
    return get_world_bbox(obj)


def place_relative(
    obj: bpy.types.Object,
    target: bpy.types.Object,
    side: str = "right",
    gap: float = 0.1,
    match_ground: bool = True,
) -> dict[str, Vector]:
    """Place `obj` next to `target` on side: 'left' (-X), 'right' (+X), 'front' (-Y), 'back' (+Y), 'top' (+Z), 'bottom' (-Z)."""
    t_bb = get_world_bbox(target)
    o_bb = get_world_bbox(obj)
    s = side.lower()

    if s == "right":
        obj.location.x += (t_bb["max"].x + gap) - o_bb["min"].x
        obj.location.y += t_bb["center"].y - o_bb["center"].y
    elif s == "left":
        obj.location.x += (t_bb["min"].x - gap) - o_bb["max"].x
        obj.location.y += t_bb["center"].y - o_bb["center"].y
    elif s == "front":
        obj.location.y += (t_bb["min"].y - gap) - o_bb["max"].y
        obj.location.x += t_bb["center"].x - o_bb["center"].x
    elif s == "back":
        obj.location.y += (t_bb["max"].y + gap) - o_bb["min"].y
        obj.location.x += t_bb["center"].x - o_bb["center"].x
    elif s == "top":
        return place_on_top(obj, target, offset=(0.0, 0.0, gap), align_xy=True)
    elif s == "bottom":
        obj.location.x += t_bb["center"].x - o_bb["center"].x
        obj.location.y += t_bb["center"].y - o_bb["center"].y
        obj.location.z += (t_bb["min"].z - gap) - o_bb["max"].z
        return get_world_bbox(obj)
    else:
        raise ValueError(f"Unknown side '{side}'. Use left/right/front/back/top/bottom.")

    if match_ground:
        obj.location.z += t_bb["min"].z - o_bb["min"].z
    return get_world_bbox(obj)


def fit_to_size(obj: bpy.types.Object, max_dim: float = 1.0) -> float:
    """Uniformly scale `obj` so its largest world dimension equals `max_dim`."""
    bb = get_world_bbox(obj)
    largest = max(bb["size"].x, bb["size"].y, bb["size"].z)
    if largest <= 1e-6:
        return 1.0
    factor = max_dim / largest
    obj.scale *= factor
    bpy.context.view_layer.update()
    return factor


def fit_height(obj: bpy.types.Object, target_height: float = 1.0) -> float:
    """Uniformly scale `obj` so its world Z height equals `target_height`."""
    bb = get_world_bbox(obj)
    if bb["size"].z <= 1e-6:
        return 1.0
    factor = target_height / bb["size"].z
    obj.scale *= factor
    bpy.context.view_layer.update()
    return factor


def check_overlap(
    obj_a: bpy.types.Object,
    obj_b: bpy.types.Object,
    tolerance: float = 0.005,
) -> bool:
    """Return True if world-space AABBs of obj_a and obj_b intersect beyond `tolerance`."""
    a = get_world_bbox(obj_a)
    b = get_world_bbox(obj_b)
    return (
        (a["min"].x < b["max"].x - tolerance and a["max"].x > b["min"].x + tolerance)
        and (a["min"].y < b["max"].y - tolerance and a["max"].y > b["min"].y + tolerance)
        and (a["min"].z < b["max"].z - tolerance and a["max"].z > b["min"].z + tolerance)
    )


# =============================================================================
# 4. Data-Level Mesh, BMesh & Modifiers
# =============================================================================

def set_smooth(obj: bpy.types.Object, smooth: bool = True) -> None:
    """Blender 4.1+ / 5.x safe smooth shading without bpy.ops or deprecated use_auto_smooth."""
    if obj.type != "MESH" or obj.data is None:
        return
    mesh = obj.data
    if len(mesh.polygons) > 0:
        mesh.polygons.foreach_set("use_smooth", [smooth] * len(mesh.polygons))
    mesh.update()


def create_mesh_object(
    name: str,
    verts: Sequence[Sequence[float]],
    edges: Sequence[Sequence[int]] = (),
    faces: Sequence[Sequence[int]] = (),
    collection: bpy.types.Collection | None = None,
    smooth: bool = False,
) -> bpy.types.Object:
    """Create a mesh object purely via `bpy.data`."""
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, edges, faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    (collection or bpy.context.scene.collection).objects.link(obj)
    if smooth:
        set_smooth(obj, True)
    return obj


def create_bmesh_object(
    name: str,
    builder_fn: Callable[[bmesh.types.BMesh], None],
    collection: bpy.types.Collection | None = None,
    smooth: bool = True,
) -> bpy.types.Object:
    """Create a mesh object by populating a BMesh inside `builder_fn(bm)`."""
    bm = bmesh.new()
    try:
        builder_fn(bm)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        mesh.update()
    finally:
        bm.free()
    obj = bpy.data.objects.new(name, mesh)
    (collection or bpy.context.scene.collection).objects.link(obj)
    if smooth:
        set_smooth(obj, True)
    return obj


def add_bevel(
    obj: bpy.types.Object,
    width: float = 0.01,
    segments: int = 3,
    limit_angle_deg: float = 30.0,
) -> bpy.types.Modifier:
    mod = obj.modifiers.new(name="Bevel", type="BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(limit_angle_deg)
    return mod


def add_subsurf(
    obj: bpy.types.Object,
    levels: int = 2,
    render_levels: int = 2,
) -> bpy.types.Modifier:
    mod = obj.modifiers.new(name="Subdivision", type="SUBSURF")
    mod.levels = levels
    mod.render_levels = render_levels
    return mod


# =============================================================================
# 5. Localization-Safe Procedural PBR Materials
# =============================================================================

def _set_input(node: bpy.types.Node, names: str | Sequence[str], value) -> bool:
    """Set the first matching input socket on a node (handles Blender 3.x/4.x/5.x renames)."""
    if isinstance(names, str):
        names = [names]
    for name in names:
        sock = node.inputs.get(name)
        if sock is not None:
            sock.default_value = value
            return True
    return False


def _rgba(color: Sequence[float]) -> tuple[float, float, float, float]:
    if len(color) == 4:
        return (float(color[0]), float(color[1]), float(color[2]), float(color[3]))
    return (float(color[0]), float(color[1]), float(color[2]), 1.0)


def make_pbr_material(
    name: str,
    base_color: Sequence[float] = (0.8, 0.8, 0.8, 1.0),
    roughness: float = 0.5,
    metallic: float = 0.0,
    ior: float = 1.45,
    coat_weight: float = 0.0,
    transmission: float = 0.0,
    emission_color: Sequence[float] | None = None,
    emission_strength: float = 0.0,
) -> bpy.types.Material:
    """Create or replace a clean Principled BSDF material (localization & version safe)."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        nt.nodes.clear()
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(bsdf.outputs[0], out.inputs[0])

    rgba = _rgba(base_color)
    _set_input(bsdf, "Base Color", rgba)
    _set_input(bsdf, "Roughness", roughness)
    _set_input(bsdf, "Metallic", metallic)
    _set_input(bsdf, "IOR", ior)
    _set_input(bsdf, ("Coat Weight", "Clearcoat"), coat_weight)
    _set_input(bsdf, ("Transmission Weight", "Transmission"), transmission)
    if emission_color is not None and emission_strength > 0.0:
        _set_input(bsdf, ("Emission Color", "Emission"), _rgba(emission_color))
        _set_input(bsdf, "Emission Strength", emission_strength)
    mat.diffuse_color = rgba
    return mat


def make_procedural_material(
    name: str,
    preset: str = "wood",
    color: Sequence[float] | None = None,
    scale: float = 5.0,
    roughness: float | None = None,
    bump_strength: float = 0.12,
) -> bpy.types.Material:
    """
    Build a procedural PBR material with Noise/Wave + ColorRamp + Bump.
    Presets: 'wood', 'metal', 'stone', 'concrete', 'plastic', 'ceramic', 'glass', 'fabric', 'emissive'
    """
    p = preset.lower()
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (500, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (200, 0)
    nt.links.new(bsdf.outputs[0], out.inputs[0])

    if p == "glass":
        col = _rgba(color or (0.95, 0.98, 1.0, 1.0))
        _set_input(bsdf, "Base Color", col)
        _set_input(bsdf, "Roughness", 0.03 if roughness is None else roughness)
        _set_input(bsdf, "IOR", 1.52)
        _set_input(bsdf, ("Transmission Weight", "Transmission"), 0.95)
        mat.diffuse_color = col
        return mat

    if p == "emissive":
        col = _rgba(color or (0.2, 0.8, 1.0, 1.0))
        _set_input(bsdf, "Base Color", col)
        _set_input(bsdf, ("Emission Color", "Emission"), col)
        _set_input(bsdf, "Emission Strength", 8.0)
        mat.diffuse_color = col
        return mat

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    tex_coord.location = (-800, 0)
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.location = (-600, 0)
    nt.links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.location = (-350, 100)
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.6

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (-50, -180)
    bump.inputs["Strength"].default_value = bump_strength

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-100, 120)

    if p == "wood":
        mapping.inputs["Scale"].default_value = (1.0, 8.0, 1.0)
        noise.inputs["Distortion"].default_value = 2.5
        c1 = _rgba(color or (0.28, 0.14, 0.06, 1.0))
        c2 = (c1[0] * 0.45, c1[1] * 0.45, c1[2] * 0.45, 1.0)
        ramp.color_ramp.elements[0].color = c2
        ramp.color_ramp.elements[1].color = c1
        _set_input(bsdf, "Roughness", 0.45 if roughness is None else roughness)
        _set_input(bsdf, ("Coat Weight", "Clearcoat"), 0.15)
    elif p == "metal":
        c1 = _rgba(color or (0.75, 0.77, 0.80, 1.0))
        c2 = (c1[0] * 0.85, c1[1] * 0.85, c1[2] * 0.85, 1.0)
        ramp.color_ramp.elements[0].color = c2
        ramp.color_ramp.elements[1].color = c1
        _set_input(bsdf, "Metallic", 0.95)
        _set_input(bsdf, "Roughness", 0.25 if roughness is None else roughness)
        bump.inputs["Strength"].default_value = bump_strength * 0.4
    elif p in {"stone", "concrete"}:
        noise.inputs["Detail"].default_value = 10.0
        noise.inputs["Roughness"].default_value = 0.75
        c1 = _rgba(color or ((0.42, 0.42, 0.40, 1.0) if p == "stone" else (0.55, 0.55, 0.54, 1.0)))
        c2 = (c1[0] * 0.65, c1[1] * 0.65, c1[2] * 0.65, 1.0)
        ramp.color_ramp.elements[0].color = c2
        ramp.color_ramp.elements[1].color = c1
        _set_input(bsdf, "Roughness", 0.82 if roughness is None else roughness)
        bump.inputs["Strength"].default_value = max(bump_strength, 0.22)
    elif p == "fabric":
        noise.inputs["Scale"].default_value = scale * 8.0
        c1 = _rgba(color or (0.35, 0.38, 0.45, 1.0))
        c2 = (c1[0] * 0.75, c1[1] * 0.75, c1[2] * 0.75, 1.0)
        ramp.color_ramp.elements[0].color = c2
        ramp.color_ramp.elements[1].color = c1
        _set_input(bsdf, "Roughness", 0.88 if roughness is None else roughness)
        _set_input(bsdf, ("Sheen Weight", "Sheen"), 0.5)
    elif p == "ceramic":
        c1 = _rgba(color or (0.92, 0.90, 0.86, 1.0))
        c2 = (c1[0] * 0.93, c1[1] * 0.93, c1[2] * 0.93, 1.0)
        ramp.color_ramp.elements[0].color = c2
        ramp.color_ramp.elements[1].color = c1
        _set_input(bsdf, "Roughness", 0.14 if roughness is None else roughness)
        _set_input(bsdf, ("Coat Weight", "Clearcoat"), 0.6)
        bump.inputs["Strength"].default_value = bump_strength * 0.2
    else:  # plastic / default
        c1 = _rgba(color or (0.2, 0.45, 0.75, 1.0))
        c2 = (c1[0] * 0.92, c1[1] * 0.92, c1[2] * 0.92, 1.0)
        ramp.color_ramp.elements[0].color = c2
        ramp.color_ramp.elements[1].color = c1
        _set_input(bsdf, "Roughness", 0.32 if roughness is None else roughness)
        bump.inputs["Strength"].default_value = bump_strength * 0.25

    nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    mat.diffuse_color = ramp.color_ramp.elements[1].color
    return mat


def assign_material(obj: bpy.types.Object, mat: bpy.types.Material) -> None:
    if obj.data is None or not hasattr(obj.data, "materials"):
        return
    if len(obj.data.materials) == 0:
        obj.data.materials.append(mat)
    else:
        obj.data.materials[0] = mat


# =============================================================================
# 6. Auto-Lighting Rigs & Studio Backdrop
# =============================================================================

def aim_at(obj: bpy.types.Object, target: Sequence[float]) -> None:
    """Orient camera or light object so its local -Z axis points directly at `target`."""
    direction = Vector(target) - obj.location
    if direction.length < 1e-6:
        return
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def _create_light(
    name: str,
    light_type: str,
    location: Sequence[float],
    target: Sequence[float],
    energy: float,
    color: Sequence[float] = (1.0, 1.0, 1.0),
    size: float = 1.5,
    collection: bpy.types.Collection | None = None,
) -> bpy.types.Object:
    ldata = bpy.data.lights.new(name=name, type=light_type)
    ldata.energy = energy
    ldata.color = tuple(color[:3])
    if light_type == "AREA":
        ldata.size = size
    elif light_type == "SUN":
        ldata.angle = math.radians(2.0)
    lobj = bpy.data.objects.new(name=name, object_data=ldata)
    lobj.location = Vector(location)
    aim_at(lobj, target)
    (collection or bpy.context.scene.collection).objects.link(lobj)
    return lobj


def setup_lighting(
    preset: str = "studio",
    target: Sequence[float] = (0.0, 0.0, 0.5),
    radius: float = 4.0,
    energy_scale: float = 1.0,
    clear_existing: bool = True,
) -> list[bpy.types.Object]:
    """
    Create a clean, data-level lighting rig.
    Presets: 'studio', 'daylight', 'moody', 'cyberpunk'
    """
    col = ensure_collection("AGY_Lighting", clear=clear_existing)
    t = Vector(target)
    p = preset.lower()
    lights: list[bpy.types.Object] = []

    # Configure World background
    world = bpy.context.scene.world
    if world is None:
        world = bpy.data.worlds.new("AGY_World")
        bpy.context.scene.world = world
    world.use_nodes = True
    bg = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None)

    if p == "daylight":
        lights.append(_create_light("Sun_Key", "SUN", t + Vector((radius, -radius, radius * 1.4)), t, 4.0 * energy_scale, (1.0, 0.96, 0.88), collection=col))
        lights.append(_create_light("Sky_Fill", "AREA", t + Vector((-radius, -radius * 0.5, radius)), t, 120.0 * energy_scale, (0.75, 0.88, 1.0), size=radius * 0.8, collection=col))
        if bg:
            bg.inputs[0].default_value = (0.45, 0.65, 0.9, 1.0)
            bg.inputs[1].default_value = 0.6
    elif p == "moody":
        lights.append(_create_light("Key_Warm", "AREA", t + Vector((radius * 0.9, -radius * 0.7, radius * 0.9)), t, 280.0 * energy_scale, (1.0, 0.82, 0.62), size=radius * 0.35, collection=col))
        lights.append(_create_light("Rim_Cool", "AREA", t + Vector((-radius * 0.8, radius * 0.9, radius * 0.8)), t, 160.0 * energy_scale, (0.55, 0.75, 1.0), size=radius * 0.4, collection=col))
        if bg:
            bg.inputs[0].default_value = (0.02, 0.025, 0.035, 1.0)
            bg.inputs[1].default_value = 0.25
    elif p == "cyberpunk":
        lights.append(_create_light("Key_Cyan", "AREA", t + Vector((-radius * 0.9, -radius * 0.6, radius * 0.8)), t, 320.0 * energy_scale, (0.15, 0.9, 1.0), size=radius * 0.45, collection=col))
        lights.append(_create_light("Rim_Magenta", "AREA", t + Vector((radius * 0.9, radius * 0.7, radius * 0.7)), t, 350.0 * energy_scale, (1.0, 0.15, 0.65), size=radius * 0.45, collection=col))
        lights.append(_create_light("Top_Accent", "AREA", t + Vector((0, 0, radius * 1.3)), t, 90.0 * energy_scale, (0.8, 0.85, 1.0), size=radius * 0.5, collection=col))
        if bg:
            bg.inputs[0].default_value = (0.015, 0.01, 0.03, 1.0)
            bg.inputs[1].default_value = 0.2
    else:  # studio 3-point
        lights.append(_create_light("Studio_Key", "AREA", t + Vector((radius * 0.85, -radius * 0.85, radius * 0.95)), t, 300.0 * energy_scale, (1.0, 0.97, 0.93), size=radius * 0.55, collection=col))
        lights.append(_create_light("Studio_Fill", "AREA", t + Vector((-radius * 0.95, -radius * 0.6, radius * 0.65)), t, 110.0 * energy_scale, (0.88, 0.93, 1.0), size=radius * 0.75, collection=col))
        lights.append(_create_light("Studio_Rim", "AREA", t + Vector((-radius * 0.3, radius * 0.95, radius * 0.9)), t, 180.0 * energy_scale, (1.0, 1.0, 1.0), size=radius * 0.45, collection=col))
        if bg:
            bg.inputs[0].default_value = (0.06, 0.065, 0.075, 1.0)
            bg.inputs[1].default_value = 0.45

    return lights


def setup_backdrop(
    size: float = 12.0,
    color: Sequence[float] = (0.78, 0.78, 0.80, 1.0),
    curved: bool = True,
) -> bpy.types.Object:
    """Create a clean studio floor or curved cyclorama backdrop at Z=0."""
    col = ensure_collection("AGY_Environment")
    half = size * 0.5

    def _build(bm: bmesh.types.BMesh):
        if not curved:
            v1 = bm.verts.new((-half, -half, 0.0))
            v2 = bm.verts.new((half, -half, 0.0))
            v3 = bm.verts.new((half, half, 0.0))
            v4 = bm.verts.new((-half, half, 0.0))
            bm.faces.new((v1, v2, v3, v4))
        else:
            # L-shaped cyclorama with smooth curved corner along +Y
            curve_r = size * 0.22
            wall_h = size * 0.55
            steps = 12
            profile: list[tuple[float, float]] = [(-half, 0.0), (half - curve_r, 0.0)]
            for i in range(1, steps + 1):
                ang = (math.pi * 0.5) * (i / steps)
                y = (half - curve_r) + math.sin(ang) * curve_r
                z = curve_r - math.cos(ang) * curve_r
                profile.append((y, z))
            profile.append((half, wall_h))

            prev_pair = None
            for y, z in profile:
                vl = bm.verts.new((-half, y, z))
                vr = bm.verts.new((half, y, z))
                if prev_pair is not None:
                    bm.faces.new((prev_pair[0], prev_pair[1], vr, vl))
                prev_pair = (vl, vr)

    obj = create_bmesh_object("AGY_Backdrop", _build, collection=col, smooth=True)
    mat = make_pbr_material("AGY_Backdrop_Mat", base_color=color, roughness=0.85)
    assign_material(obj, mat)
    return obj


# =============================================================================
# 7. Auto-Camera Framing
# =============================================================================

def frame_objects(
    objs: bpy.types.Object | Iterable[bpy.types.Object],
    cam: bpy.types.Object | None = None,
    azimuth_deg: float = 35.0,
    elevation_deg: float = 22.0,
    lens: float = 50.0,
    margin: float = 1.35,
) -> bpy.types.Object:
    """Position camera to frame `objs` cleanly based on their combined world bounding sphere."""
    bb = get_world_bbox(objs)
    center = bb["center"]
    radius = max(bb["size"].length * 0.5, 0.25)

    if cam is None:
        cam = bpy.context.scene.camera
    if cam is None:
        cdata = bpy.data.cameras.new("AGY_Camera")
        cam = bpy.data.objects.new("AGY_Camera", cdata)
        bpy.context.scene.collection.objects.link(cam)
        bpy.context.scene.camera = cam

    cam.data.lens = lens
    fov = 2.0 * math.atan(cam.data.sensor_width / (2.0 * lens))
    dist = (radius / math.sin(fov * 0.5)) * margin

    az = math.radians(azimuth_deg)
    el = math.radians(elevation_deg)
    offset = Vector((
        dist * math.cos(el) * math.sin(az),
        -dist * math.cos(el) * math.cos(az),
        dist * math.sin(el),
    ))
    cam.location = center + offset
    aim_at(cam, center)
    return cam


# =============================================================================
# 8. Scene Audit / Diagnostics
# =============================================================================

def audit_scene() -> dict:
    """Return a concise diagnostic snapshot of the current scene for agent inspection."""
    bpy.context.view_layer.update()
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    lights = [o for o in bpy.context.scene.objects if o.type == "LIGHT"]
    cams = [o for o in bpy.context.scene.objects if o.type == "CAMERA"]

    obj_summaries = []
    missing_mat = []
    for o in meshes:
        bb = get_world_bbox(o)
        if not o.data.materials:
            missing_mat.append(o.name)
        obj_summaries.append({
            "name": o.name,
            "min": [round(v, 3) for v in bb["min"]],
            "max": [round(v, 3) for v in bb["max"]],
            "size": [round(v, 3) for v in bb["size"]],
            "verts": len(o.data.vertices),
            "mats": [m.name for m in o.data.materials if m],
        })

    return {
        "blender_version": list(bpy.app.version),
        "engine": bpy.context.scene.render.engine,
        "mesh_count": len(meshes),
        "light_count": len(lights),
        "camera": bpy.context.scene.camera.name if bpy.context.scene.camera else None,
        "missing_materials": missing_mat,
        "objects": obj_summaries,
    }


# =============================================================================
# 9. Deep-Tech Helpers: Clay Override, Blender 5.x GN Inputs, Compositor Glare
# =============================================================================

def set_clay_override(
    enable: bool = True,
    color: Sequence[float] = (0.55, 0.55, 0.55, 1.0),
    roughness: float = 0.72,
) -> bpy.types.Material | None:
    """
    Toggle Studio Clay material override on the active view layer for
    form, silhouette, and lighting critique before final texturing.
    """
    vl = bpy.context.view_layer
    if not enable:
        vl.material_override = None
        return None
    clay = make_pbr_material("AGY_StudioClay", base_color=color, roughness=roughness, metallic=0.0)
    vl.material_override = clay
    return clay


def set_gn_input(mod: bpy.types.Modifier, input_name: str, value) -> bool:
    """
    Version-safe Geometry Nodes modifier input setter:
    - Looks up `item.identifier` (e.g., 'Socket_0') by display name in `node_group.interface.items_tree`.
    - Uses Blender 5.2/5.3+ RNA `getattr(mod.properties.inputs, identifier).value = value`.
    - Falls back cleanly to Blender 4.x `mod[identifier] = value`.
    """
    ng = getattr(mod, "node_group", None)
    identifier = None
    if ng is not None and hasattr(ng, "interface"):
        for item in ng.interface.items_tree:
            if getattr(item, "in_out", None) == "INPUT" and (
                item.name == input_name or item.identifier == input_name
            ):
                identifier = item.identifier
                break

    # Blender 5.2 / 5.3+ RNA properties path
    props = getattr(mod, "properties", None)
    if props is not None and hasattr(props, "inputs"):
        ins = props.inputs
        for key in (identifier, input_name):
            if not key:
                continue
            sock = getattr(ins, key, None)
            if sock is not None and hasattr(sock, "value"):
                sock.value = value
                return True

    # Fallback for Blender 4.x
    if identifier is not None:
        try:
            mod[identifier] = value
            return True
        except TypeError:
            pass
    return False


def add_compositor_glare(
    threshold: float = 1.2,
    size: int = 7,
    mix: float = 0.0,
) -> bool:
    """
    Add a subtle Fog Glow Glare node to the scene compositor (safe across Blender 4.x and 5.x).
    """
    scene = bpy.context.scene
    nt = None

    # Blender 5.0+ uses scene.compositing_node_group; 4.x uses scene.use_nodes + scene.node_tree
    if hasattr(scene, "compositing_node_group"):
        if scene.compositing_node_group is None:
            ng = bpy.data.node_groups.new("AGY_Compositor", "CompositorNodeTree")
            scene.compositing_node_group = ng
        nt = scene.compositing_node_group
    else:
        scene.use_nodes = True
        nt = scene.node_tree

    if nt is None:
        return False

    # Ensure Render Layers + Composite/Group Output nodes exist
    rl = next((n for n in nt.nodes if n.type == "R_LAYERS"), None)
    if rl is None:
        rl = nt.nodes.new("CompositorNodeRLayers")
        rl.location = (-300, 0)

    out = next((n for n in nt.nodes if n.type in {"COMPOSITE", "GROUP_OUTPUT"}), None)
    if out is None:
        try:
            out = nt.nodes.new("CompositorNodeComposite")
        except RuntimeError:
            out = nt.nodes.new("NodeGroupOutput")
            if hasattr(nt, "interface") and not any(
                getattr(i, "in_out", None) == "OUTPUT" for i in nt.interface.items_tree
            ):
                nt.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        out.location = (350, 0)

    glare = next((n for n in nt.nodes if n.type == "GLARE"), None)
    if glare is None:
        glare = nt.nodes.new("CompositorNodeGlare")
        glare.location = (50, 0)

    if hasattr(glare, "glare_type"):
        try:
            glare.glare_type = "FOG_GLOW"
        except TypeError:
            pass
    if hasattr(glare, "threshold"):
        glare.threshold = threshold
    elif glare.inputs.get("Threshold"):
        glare.inputs["Threshold"].default_value = threshold
    if hasattr(glare, "size"):
        glare.size = size
    elif glare.inputs.get("Size"):
        glare.inputs["Size"].default_value = size
    if hasattr(glare, "mix"):
        glare.mix = mix
    elif glare.inputs.get("Mix"):
        glare.inputs["Mix"].default_value = mix

    nt.links.new(rl.outputs[0], glare.inputs[0])
    nt.links.new(glare.outputs[0], out.inputs[0])
    return True

