"""
agy_modeling_pro.py — Next-level Blender 5.x modeling recipes for Antigravity:
  1. Native Blender 5.x SDF Volume Grid Modeling (MeshToSDFGrid -> SDFGridBoolean/Fillet/Laplacian -> GridToMesh)
  2. AAA Hard-Surface: Guide Mesh + Shrinkwrap + Data Transfer Custom Normals
  3. Non-Destructive Curve Profile Sweeping (mouldings, cables, pipes, channels)
  4. Physics-Driven Modeling: Cloth Pressure (cushions/padded armor) & Cloth Drape/Wind (curtains/banners)
  5. Hybrid AI + Procedural Integration (Hunyuan3D / imported hero assets -> grounded, scaled, LODs + UCX)

Quick usage inside `execute_blender_code`:
    import sys
    sys.path.insert(0, r"C:\\Users\\PaYaw\\.gemini\\config\\skills\\blender-pro\\scripts")
    import agy_blender_lib as bl
    import agy_arch_game_lib as ag
    import agy_modeling_pro as mp
"""

from __future__ import annotations

import math
from typing import Iterable, Sequence

import bmesh
import bpy
from mathutils import Vector

import agy_blender_lib as bl
import agy_arch_game_lib as ag


# =============================================================================
# 1. Native Blender 5.x SDF Volume Modeling (Houdini VDB-style Smooth Booleans)
# =============================================================================

def add_sdf_smooth_remesh(
    obj: bpy.types.Object,
    voxel_size: float = 0.03,
    smooth_iterations: int = 2,
    offset: float = 0.0,
    tree_name: str | None = None,
) -> bpy.types.Modifier:
    """
    Convert any mesh (including overlapping multi-part kitbashes) into a watertight,
    smooth-blended SDF volume and back to a clean mesh using Blender 5.x native SDF Grid nodes.
    """
    from nodebpy import geometry as g

    name = tree_name or f"AGY_SDF_Remesh_{obj.name}"
    old_ng = bpy.data.node_groups.get(name)
    if old_ng:
        bpy.data.node_groups.remove(old_ng)

    with g.tree(name, collapse=True, is_modifier=True) as tree:
        v_size = tree.inputs.float("Voxel Size", voxel_size, min_value=0.004, max_value=0.5)
        iters = tree.inputs.integer("Smooth Iterations", smooth_iterations, min_value=0, max_value=20)
        off = tree.inputs.float("Surface Offset", offset, min_value=-0.5, max_value=0.5)

        sdf = g.MeshToSDFGrid(mesh=tree.inputs.geometry("Geometry"), voxel_size=v_size)
        if smooth_iterations > 0:
            sdf = g.SDFGridMean(grid=sdf, iterations=iters)
        if abs(offset) > 1e-6:
            sdf = g.SDFGridOffset(grid=sdf, distance=off)
        out_mesh = g.GridToMesh(grid=sdf, threshold=0.0)
        out_mesh >> g.SetShadeSmooth(shade_smooth=True) >> tree.outputs.geometry("Geometry")

    mod = obj.modifiers.new(name="AGY_SDF_Remesh", type="NODES")
    mod.node_group = tree.tree
    return mod


def build_sdf_boolean_blend(
    name: str,
    obj_a: bpy.types.Object,
    obj_b: bpy.types.Object,
    operation: str = "UNION",
    voxel_size: float = 0.03,
    smooth_iterations: int = 3,
    hide_sources: bool = True,
    collection: bpy.types.Collection | None = None,
) -> bpy.types.Object:
    """
    Non-destructive Blender 5.x SDF Volume Boolean (`UNION`, `DIFFERENCE`, `INTERSECT`)
    with smooth organic blending (`SDFGridMean`) — zero mesh-boolean topology failures!
    """
    from nodebpy import geometry as g

    col = collection or bl.ensure_collection("AGY_SDF_Models")
    mesh = bpy.data.meshes.new(name)
    out_obj = bpy.data.objects.new(name, mesh)
    col.objects.link(out_obj)

    ng_name = f"AGY_SDF_Bool_{name}"
    old_ng = bpy.data.node_groups.get(ng_name)
    if old_ng:
        bpy.data.node_groups.remove(old_ng)

    op_map = {
        "UNION": "UNION",
        "DIFFERENCE": "DIFFERENCE",
        "SUBTRACT": "DIFFERENCE",
        "INTERSECT": "INTERSECT",
    }
    op = op_map.get(operation.upper(), "UNION")

    with g.tree(ng_name, collapse=True, is_modifier=True) as tree:
        v_size = tree.inputs.float("Voxel Size", voxel_size, min_value=0.005, max_value=0.5)
        iters = tree.inputs.integer("Blend Smoothness", smooth_iterations, min_value=0, max_value=20)

        geo_a = g.ObjectInfo(object=obj_a, transform_space="RELATIVE").o.geometry
        geo_b = g.ObjectInfo(object=obj_b, transform_space="RELATIVE").o.geometry

        sdf_a = g.MeshToSDFGrid(mesh=geo_a, voxel_size=v_size)
        sdf_b = g.MeshToSDFGrid(mesh=geo_b, voxel_size=v_size)

        if op == "UNION":
            combined = g.SDFGridBoolean(grid_2=[sdf_a, sdf_b], operation="UNION")
        elif op == "INTERSECT":
            combined = g.SDFGridBoolean(grid_2=[sdf_a, sdf_b], operation="INTERSECT")
        else:
            combined = g.SDFGridBoolean(grid_1=sdf_a, grid_2=[sdf_b], operation="DIFFERENCE")

        smoothed = g.SDFGridMean(grid=combined, iterations=iters)
        result = g.GridToMesh(grid=smoothed, threshold=0.0)
        result >> g.SetShadeSmooth(shade_smooth=True) >> tree.outputs.geometry("Geometry")

    mod = out_obj.modifiers.new(name="AGY_SDF_Boolean", type="NODES")
    mod.node_group = tree.tree

    if hide_sources:
        for src in (obj_a, obj_b):
            src.hide_viewport = True
            src.hide_render = True

    return out_obj


# =============================================================================
# 2. AAA Hard-Surface: Guide Mesh + Shrinkwrap + Data Transfer Custom Normals
# =============================================================================

def attach_panel_with_shrinkwrap_normals(
    panel_obj: bpy.types.Object,
    guide_mesh: bpy.types.Object,
    offset: float = 0.004,
    thickness: float = 0.015,
    bevel_width: float = 0.004,
    bevel_segments: int = 2,
    vertex_group: str = "",
) -> dict:
    """
    AAA Hard-Surface Non-Destructive Stack:
      1. Shrinkwrap (`TARGET_NORMAL_PROJECT`) onto clean `guide_mesh`
      2. Solidify outward (`thickness`)
      3. Bevel (`ANGLE`, `bevel_width`)
      4. Data Transfer (`CUSTOM_NORMAL`, `POLYINTERP_NEAREST`) stealing smooth normals from `guide_mesh`
    Eliminates curved-surface shading pinching completely without welding topology!
    """
    if panel_obj.type != "MESH" or guide_mesh.type != "MESH":
        return {"ok": False, "error": "Both panel_obj and guide_mesh must be MESH objects."}

    bl.set_smooth(panel_obj, True)
    bl.set_smooth(guide_mesh, True)

    # 1. Shrinkwrap onto Guide Mesh
    sw = panel_obj.modifiers.new(name="AAA_Shrinkwrap", type="SHRINKWRAP")
    sw.target = guide_mesh
    sw.wrap_method = "TARGET_PROJECT"
    sw.offset = offset
    if vertex_group:
        sw.vertex_group = vertex_group

    # 2. Solidify outward
    if thickness > 0.0:
        sol = panel_obj.modifiers.new(name="AAA_Solidify", type="SOLIDIFY")
        sol.thickness = thickness
        sol.offset = 1.0

    # 3. Bevel
    if bevel_width > 0.0:
        bl.add_bevel(panel_obj, width=bevel_width, segments=bevel_segments, limit_angle_deg=30.0)

    # 4. Data Transfer Custom Normals from Guide Mesh
    dt = panel_obj.modifiers.new(name="AAA_DataTransferNormals", type="DATA_TRANSFER")
    dt.object = guide_mesh
    dt.use_loop_data = True
    dt.data_types_loops = {"CUSTOM_NORMAL"}
    dt.loop_mapping = "POLYINTERP_NEAREST"
    dt.mix_factor = 1.0

    return {
        "ok": True,
        "panel": panel_obj.name,
        "guide": guide_mesh.name,
        "modifiers": [m.name for m in panel_obj.modifiers],
    }


# =============================================================================
# 3. Non-Destructive Curve Profile Sweeping
# =============================================================================

def _make_profile_curve(
    name: str,
    preset: str = "arch_molding",
    size: float = 0.08,
    custom_points: Sequence[Sequence[float]] | None = None,
) -> bpy.types.Object:
    """Create a 2D closed profile curve for beveling along a 3D path."""
    s = size * 0.5
    if custom_points:
        pts = [(float(p[0]), float(p[1])) for p in custom_points]
    elif preset == "rect":
        pts = [(-s, -s), (s, -s), (s, s), (-s, s)]
    elif preset == "channel":
        t = s * 0.35
        pts = [(-s, -s), (s, -s), (s, s), (s - t, s), (s - t, -s + t), (-s + t, -s + t), (-s + t, s), (-s, s)]
    else:  # arch_molding (stepped classical cornice/trim profile)
        pts = [
            (-s, -s), (s, -s), (s, -s * 0.35), (s * 0.55, -s * 0.2),
            (s * 0.55, s * 0.35), (s * 0.85, s * 0.55), (s * 0.85, s), (-s, s),
        ]

    cdata = bpy.data.curves.new(name=f"{name}_Profile", type="CURVE")
    cdata.dimensions = "2D"
    spline = cdata.splines.new("POLY")
    spline.points.add(len(pts) - 1)
    for i, (px, py) in enumerate(pts):
        spline.points[i].co = (px, py, 0.0, 1.0)
    spline.use_cyclic_u = True

    pobj = bpy.data.objects.new(f"{name}_Profile", cdata)
    pobj.hide_viewport = True
    pobj.hide_render = True
    bl.ensure_collection("AGY_CurveProfiles").objects.link(pobj)
    return pobj


def create_curve_sweep(
    name: str,
    points: Sequence[Sequence[float]],
    profile: str = "round",
    size: float = 0.06,
    cyclic: bool = False,
    smooth_bezier: bool = True,
    resolution: int = 16,
    custom_profile_points: Sequence[Sequence[float]] | None = None,
    mat: bpy.types.Material | None = None,
    collection: bpy.types.Collection | None = None,
) -> bpy.types.Object:
    """
    Create a non-destructive swept 3D curve (`round`, `rect`, `channel`, `arch_molding`, or custom 2D points).
    Ideal for architectural mouldings, trim, cables, pipes, railings, and sci-fi harnesses.
    """
    col = collection or bl.ensure_collection("AGY_Curves")
    cdata = bpy.data.curves.new(name=name, type="CURVE")
    cdata.dimensions = "3D"
    cdata.resolution_u = resolution
    cdata.use_fill_caps = True

    if smooth_bezier:
        spline = cdata.splines.new("BEZIER")
        spline.bezier_points.add(len(points) - 1)
        for i, pt in enumerate(points):
            bp = spline.bezier_points[i]
            bp.co = Vector((pt[0], pt[1], pt[2]))
            bp.handle_left_type = "AUTO"
            bp.handle_right_type = "AUTO"
    else:
        spline = cdata.splines.new("POLY")
        spline.points.add(len(points) - 1)
        for i, pt in enumerate(points):
            spline.points[i].co = (pt[0], pt[1], pt[2], 1.0)
    spline.use_cyclic_u = cyclic

    if profile == "round" and not custom_profile_points:
        cdata.bevel_mode = "ROUND"
        cdata.bevel_depth = size * 0.5
        cdata.bevel_resolution = 6
    else:
        prof_obj = _make_profile_curve(name, preset=profile, size=size, custom_points=custom_profile_points)
        cdata.bevel_mode = "OBJECT"
        cdata.bevel_object = prof_obj

    obj = bpy.data.objects.new(name, cdata)
    col.objects.link(obj)
    if mat:
        bl.assign_material(obj, mat)
    return obj


# =============================================================================
# 4. Physics-Driven Modeling: Cloth Pressure & Cloth Drape/Wind
# =============================================================================

def setup_cloth_pressure(
    obj: bpy.types.Object,
    pressure: float = 3.5,
    subsurf_levels: int = 2,
    pin_seam_z_tol: float | None = None,
    simulate_to_frame: int | None = None,
) -> dict:
    """
    Physics-driven Inflatable/Pressure Cloth modeling for realistic cushions,
    pillows, padded seats, and soft sci-fi panels.
    """
    if obj.type != "MESH" or obj.data is None:
        return {"ok": False, "error": "Not a mesh object"}

    bl.set_smooth(obj, True)
    if subsurf_levels > 0:
        sub = obj.modifiers.new(name="Cloth_Subsurf", type="SUBSURF")
        sub.subdivision_type = "SIMPLE"
        sub.levels = subsurf_levels
        sub.render_levels = subsurf_levels

    pin_vg_name = ""
    if pin_seam_z_tol is not None:
        vg = obj.vertex_groups.new(name="Pin_Seam")
        zs = [v.co.z for v in obj.data.vertices]
        mid_z = (min(zs) + max(zs)) * 0.5
        pin_ids = [v.index for v in obj.data.vertices if abs(v.co.z - mid_z) <= pin_seam_z_tol]
        if pin_ids:
            vg.add(pin_ids, 1.0, "REPLACE")
            pin_vg_name = vg.name

    cloth = obj.modifiers.new(name="AGY_ClothPressure", type="CLOTH")
    s = cloth.settings
    s.use_pressure = True
    s.uniform_pressure_force = pressure
    s.effector_weights.gravity = 0.0
    s.quality = 5
    if pin_vg_name:
        s.vertex_group_mass = pin_vg_name

    # Smooth after cloth
    fin_sub = obj.modifiers.new(name="Cloth_FinalSmooth", type="SUBSURF")
    fin_sub.levels = 1
    fin_sub.render_levels = 2

    if simulate_to_frame is not None and simulate_to_frame > 1:
        scene = bpy.context.scene
        orig = scene.frame_current
        for f in range(1, simulate_to_frame + 1):
            scene.frame_set(f)
        scene.frame_set(orig)

    return {"ok": True, "object": obj.name, "pressure": pressure, "pin_group": pin_vg_name}


def setup_cloth_drape(
    obj: bpy.types.Object,
    pin_edge: str = "top",
    wind_strength: float = 0.0,
    wind_direction: Sequence[float] = (1.0, 0.2, 0.0),
) -> dict:
    """
    Pin one edge ('top', 'left', 'right') of a subdivided sheet/banner/curtain and attach
    a Cloth modifier + optional Wind force field for realistic architectural curtains or waving banners.
    """
    if obj.type != "MESH" or obj.data is None:
        return {"ok": False, "error": "Not a mesh object"}

    bl.set_smooth(obj, True)
    verts = obj.data.vertices
    if not verts:
        return {"ok": False, "error": "Empty mesh"}

    vg = obj.vertex_groups.new(name="Pin_Edge")
    edge = pin_edge.lower()
    if edge == "top":
        max_z = max(v.co.z for v in verts)
        pin_ids = [v.index for v in verts if abs(v.co.z - max_z) < 0.02]
    elif edge == "left":
        min_x = min(v.co.x for v in verts)
        pin_ids = [v.index for v in verts if abs(v.co.x - min_x) < 0.02]
    else:
        max_x = max(v.co.x for v in verts)
        pin_ids = [v.index for v in verts if abs(v.co.x - max_x) < 0.02]
    vg.add(pin_ids, 1.0, "REPLACE")

    cloth = obj.modifiers.new(name="AGY_ClothDrape", type="CLOTH")
    cloth.settings.vertex_group_mass = vg.name
    cloth.settings.quality = 6
    cloth.collision_settings.use_self_collision = True

    wind_name = None
    if wind_strength > 0.0:
        wpos = obj.location - Vector(wind_direction).normalized() * 2.0
        bpy.ops.object.effector_add(type="WIND", location=wpos)
        wobj = bpy.context.active_object
        wobj.name = f"{obj.name}_Wind"
        wobj.field.strength = wind_strength
        wobj.field.noise = 1.5
        bl.aim_at(wobj, obj.location)
        bl.link_to_collection(wobj, bl.ensure_collection("AGY_Physics"))
        wind_name = wobj.name

    return {"ok": True, "object": obj.name, "pinned_verts": len(pin_ids), "wind": wind_name}


# =============================================================================
# 5. Hybrid AI + Procedural Hero Asset Integration (Hunyuan3D / Poly Haven)
# =============================================================================

def integrate_imported_hero_asset(
    obj: bpy.types.Object,
    target_height: float = 1.5,
    location: Sequence[float] = (0.0, 0.0, 0.0),
    rotation_z_deg: float = 0.0,
    make_game_ready: bool = True,
    generate_lod_and_ucx: bool = True,
) -> dict:
    """
    One-call integration for AI-generated (Hunyuan3D) or downloaded (Poly Haven/Sketchfab) hero props:
    scales to exact metric height, grounds to Z=0, places cleanly, and optionally prepares
    game-ready pivot/UV/LODs/UCX collision.
    """
    bl.fit_height(obj, target_height=target_height)
    obj.location = Vector(location)
    obj.rotation_euler.z = math.radians(rotation_z_deg)
    bl.ground_object(obj, z=location[2])

    report = {"object": obj.name, "height": target_height, "location": list(obj.location)}
    if make_game_ready and obj.type == "MESH":
        report["audit"] = ag.prepare_game_asset(obj, pivot_bottom_center=True, move_to_origin=False)
        if generate_lod_and_ucx:
            lods = ag.generate_lods(obj, ratios=(1.0, 0.5, 0.25))
            for l in lods:
                l.hide_viewport = True
                l.hide_render = True
            ucx = ag.create_collision_hull(obj)
            ucx.hide_viewport = True
            ucx.hide_render = True
            report["lods"] = [l.name for l in lods]
            report["collision"] = ucx.name
    return report


# =============================================================================
# 6. AI-Native Precision Modeling: Revolve, Loft, SubD Crease, Panel Cut, Array
# =============================================================================

def create_revolve_mesh(
    name: str,
    profile_rz: Sequence[Sequence[float]],
    segments: int = 32,
    angle_deg: float = 360.0,
    collection: bpy.types.Collection | None = None,
    mat: bpy.types.Material | None = None,
    smooth: bool = True,
) -> bpy.types.Object:
    """
    Lathe / Revolve modeling via `bmesh.ops.spin` around Z-axis.
    `profile_rz`: list of `(radius, z)` pairs from bottom to top.
    Ideal for vases, lanterns, helmets, columns, bells, weapon hilts, pagodas.
    """
    def _build(bm: bmesh.types.BMesh):
        verts = [bm.verts.new((float(r), 0.0, float(z))) for r, z in profile_rz]
        edges = [bm.edges.new((verts[i], verts[i + 1])) for i in range(len(verts) - 1)]
        bmesh.ops.spin(
            bm,
            geom=verts + edges,
            cent=(0.0, 0.0, 0.0),
            axis=(0.0, 0.0, 1.0),
            angle=math.radians(angle_deg),
            steps=segments,
            use_merge=(abs(angle_deg - 360.0) < 1e-3),
        )
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)

    obj = bl.create_bmesh_object(name, _build, collection=collection, smooth=smooth)
    if mat:
        bl.assign_material(obj, mat)
    return obj


def create_loft_mesh(
    name: str,
    sections: Sequence[Sequence[Sequence[float]]],
    closed_section: bool = True,
    cap_ends: bool = True,
    collection: bpy.types.Collection | None = None,
    mat: bpy.types.Material | None = None,
    smooth: bool = True,
) -> bpy.types.Object:
    """
    Multi-Section Lofting: connects ordered 3D cross-section rings (equal point count)
    into a smooth continuous mesh. Ideal for curved blades, armor plates, hulls, petals.
    """
    def _build(bm: bmesh.types.BMesh):
        rings = [[bm.verts.new((float(p[0]), float(p[1]), float(p[2]))) for p in sec] for sec in sections]
        n_pts = len(rings[0])
        for r_idx in range(len(rings) - 1):
            r0, r1 = rings[r_idx], rings[r_idx + 1]
            limit = n_pts if closed_section else n_pts - 1
            for i in range(limit):
                inext = (i + 1) % n_pts
                bm.faces.new((r0[i], r0[inext], r1[inext], r1[i]))
        if cap_ends and closed_section and n_pts >= 3:
            bm.faces.new(list(reversed(rings[0])))
            bm.faces.new(rings[-1])

    obj = bl.create_bmesh_object(name, _build, collection=collection, smooth=smooth)
    if mat:
        bl.assign_material(obj, mat)
    return obj


def apply_subd_crease(
    obj: bpy.types.Object,
    sharp_angle_deg: float = 35.0,
    crease_weight: float = 0.85,
    levels: int = 2,
    render_levels: int = 3,
) -> dict:
    """
    SubD + Edge Crease Modeling (Blender 4.x / 5.x `crease_edge` float attribute):
    Marks edges sharper than `sharp_angle_deg` with `crease_weight` and adds Catmull-Clark Subsurf
    for silky-smooth hard-surface curves with crisp blade/armor ridges.
    """
    if obj.type != "MESH" or obj.data is None:
        return {"ok": False, "error": "Not a mesh object"}

    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.edges.ensure_lookup_table()
    crease_lay = bm.edges.layers.float.get("crease_edge") or bm.edges.layers.float.new("crease_edge")

    thresh = math.radians(sharp_angle_deg)
    creased = 0
    for e in bm.edges:
        if len(e.link_faces) == 2 and e.calc_face_angle(0.0) >= thresh:
            e[crease_lay] = crease_weight
            creased += 1
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    bl.set_smooth(obj, True)
    sub = next((m for m in obj.modifiers if m.type == "SUBSURF"), None)
    if sub is None:
        sub = obj.modifiers.new("SubD_Crease", type="SUBSURF")
    sub.levels = levels
    sub.render_levels = render_levels
    return {"ok": True, "object": obj.name, "creased_edges": creased, "levels": levels}


def add_boolean_panel_cut(
    target_obj: bpy.types.Object,
    cutter_obj: bpy.types.Object,
    operation: str = "DIFFERENCE",
    apply_mod: bool = True,
    bevel_width: float = 0.005,
    weighted_normals: bool = True,
) -> dict:
    """
    Hard-Surface Boolean Kitbashing + Panel Cut + Bevel + Weighted Normal stack.
    """
    mod = target_obj.modifiers.new("HS_PanelCut", type="BOOLEAN")
    mod.operation = operation.upper()
    mod.solver = "EXACT"
    mod.object = cutter_obj

    if apply_mod:
        bpy.context.view_layer.update()
        eval_o = target_obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        new_mesh = bpy.data.meshes.new_from_object(eval_o)
        old_mesh = target_obj.data
        target_obj.modifiers.remove(mod)
        target_obj.data = new_mesh
        if old_mesh.users == 0:
            bpy.data.meshes.remove(old_mesh)
        bpy.data.objects.remove(cutter_obj, do_unlink=True)
    else:
        cutter_obj.display_type = "WIRE"
        cutter_obj.hide_render = True

    if weighted_normals:
        ag.apply_midpoly_weighted_normals(target_obj, bevel_width=bevel_width, bevel_segments=2)
    elif bevel_width > 0.0:
        bl.add_bevel(target_obj, width=bevel_width, segments=2)

    return {"ok": True, "object": target_obj.name, "operation": operation, "applied": apply_mod}


def add_symmetry_or_radial_array(
    obj: bpy.types.Object,
    mode: str = "MIRROR",
    axis: str = "X",
    count: int = 6,
) -> dict:
    """
    Symmetry-First (`MIRROR`) or Radial Array (`RADIAL` around Z via Empty offset).
    """
    m = mode.upper()
    if m == "MIRROR":
        mod = obj.modifiers.new("AGY_Mirror", type="MIRROR")
        ax = axis.upper()
        mod.use_axis = (ax == "X", ax == "Y", ax == "Z")
        mod.use_clip = True
        return {"ok": True, "mode": "MIRROR", "axis": ax}
    elif m == "RADIAL":
        pivot = bpy.data.objects.new(f"{obj.name}_RadialPivot", None)
        pivot.location = obj.location.copy()
        pivot.rotation_euler = (0.0, 0.0, math.radians(360.0 / max(count, 1)))
        col = obj.users_collection[0] if obj.users_collection else bpy.context.scene.collection
        col.objects.link(pivot)

        arr = obj.modifiers.new("AGY_RadialArray", type="ARRAY")
        arr.count = count
        arr.use_relative_offset = False
        arr.use_object_offset = True
        arr.offset_object = pivot
        return {"ok": True, "mode": "RADIAL", "count": count, "pivot": pivot.name}
    return {"ok": False, "error": f"Unknown mode '{mode}'. Use MIRROR or RADIAL."}

