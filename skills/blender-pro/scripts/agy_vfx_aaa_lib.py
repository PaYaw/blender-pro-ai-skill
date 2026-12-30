"""
agy_vfx_aaa_lib.py — Hollywood VFX, AAA Game Technical Art & Faithful Image-to-3D helpers
for Blender 4.x / 5.x.

Modules:
  A. Hollywood VFX & Cinematography:
     - `add_gobo_light` (procedural/image light projector shadows)
     - `add_volumetric_god_rays` (Principled Volume atmospheric shafts)
     - `setup_anamorphic_camera` (Anamorphic bokeh + DoF + lens optics)
     - `enable_cryptomatte_passes` (Object/Material/Asset Cryptomatte + Mist)
     - `setup_adaptive_displacement` (Cycles Adaptive SubD + Micro-Displacement)
  B. AAA Game Technical Art:
     - `transfer_foliage_spherical_normals` (Spherical normal transfer for lush foliage)
     - `setup_vertex_blend_shader` (4-channel Vertex Color Dirt/Wet/Moss blending)
     - `create_bake_cage` (Normal-extruded Cage mesh for skew-free baking)
     - `bake_high_to_low_normal_ao` (Automated Cycles Selected-to-Active Normal & AO bake)
  C. Faithful Image-to-3D Reconstruction:
     - `project_photo_onto_mesh` (Camera UV_PROJECT texture projection)
     - `build_mesh_from_depth_image` (Photo + Depth Anything V2/Marigold -> 3D Displaced Mesh)
     - `clean_ai_generated_mesh` (Cleanup raw Hunyuan3D/TRELLIS/Rodin meshes)

Quick usage:
    import sys
    sys.path.insert(0, r"C:\\Users\\PaYaw\\.gemini\\config\\skills\\blender-pro\\scripts")
    import agy_vfx_aaa_lib as vfx
"""

from __future__ import annotations

import math
import os
from typing import Sequence

import bmesh
import bpy
from mathutils import Vector

import agy_blender_lib as bl


# =============================================================================
# PART A: HOLLYWOOD VFX & CINEMATOGRAPHY
# =============================================================================

def add_gobo_light(
    name: str = "VFX_GoboSpot",
    location: Sequence[float] = (4.0, -4.0, 5.0),
    target: Sequence[float] = (0.0, 0.0, 1.0),
    pattern: str = "leaves",
    image_path: str | None = None,
    energy: float = 1800.0,
    color: Sequence[float] = (1.0, 0.88, 0.72),
    spot_size_deg: float = 48.0,
    spot_blend: float = 0.25,
    scale: float = 6.0,
    collection: bpy.types.Collection | None = None,
) -> bpy.types.Object:
    """
    Create a Hollywood Gobo Spot Light that projects procedural ('leaves', 'window_bars',
    'caustics') or image-based shadow patterns onto the scene (works in Cycles & EEVEE).
    """
    col = collection or bl.ensure_collection("AGY_Lighting")
    ldata = bpy.data.lights.new(name=name, type="SPOT")
    ldata.energy = energy
    ldata.color = tuple(color[:3])
    ldata.spot_size = math.radians(spot_size_deg)
    ldata.spot_blend = spot_blend
    ldata.shadow_soft_size = 0.05  # Crisp gobo projection
    ldata.use_nodes = True

    nt = ldata.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputLight")
    out.location = (450, 0)
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.location = (220, 0)
    emit.inputs["Strength"].default_value = 1.0

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    tex_coord.location = (-600, 0)
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.location = (-400, 0)
    nt.links.new(tex_coord.outputs["Normal"], mapping.inputs["Vector"])

    p = pattern.lower()
    if p == "image" and image_path and os.path.exists(image_path):
        img_node = nt.nodes.new("ShaderNodeTexImage")
        img_node.location = (-120, 0)
        img_node.image = bpy.data.images.load(image_path, check_existing=True)
        nt.links.new(mapping.outputs["Vector"], img_node.inputs["Vector"])
        nt.links.new(img_node.outputs["Color"], emit.inputs["Color"])
    else:
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.location = (-40, 0)
        if p == "window_bars":
            wave = nt.nodes.new("ShaderNodeTexWave")
            wave.location = (-220, 0)
            wave.wave_type = "BANDS"
            wave.inputs["Scale"].default_value = scale
            nt.links.new(mapping.outputs["Vector"], wave.inputs["Vector"])
            nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
            ramp.color_ramp.elements[0].position = 0.35
            ramp.color_ramp.elements[1].position = 0.50
        elif p == "caustics":
            vor = nt.nodes.new("ShaderNodeTexVoronoi")
            vor.location = (-220, 0)
            vor.feature = "DISTANCE_TO_EDGE"
            vor.inputs["Scale"].default_value = scale
            nt.links.new(mapping.outputs["Vector"], vor.inputs["Vector"])
            nt.links.new(vor.outputs["Distance"], ramp.inputs["Fac"])
            ramp.color_ramp.elements[0].position = 0.05
            ramp.color_ramp.elements[1].position = 0.28
        else:  # leaves dappled sunlight
            noise = nt.nodes.new("ShaderNodeTexNoise")
            noise.location = (-220, 0)
            noise.inputs["Scale"].default_value = scale
            noise.inputs["Detail"].default_value = 6.0
            nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
            nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
            ramp.color_ramp.elements[0].position = 0.42
            ramp.color_ramp.elements[1].position = 0.58

        ramp.color_ramp.elements[0].color = (0.04, 0.04, 0.04, 1.0)
        ramp.color_ramp.elements[1].color = (color[0], color[1], color[2], 1.0)
        nt.links.new(ramp.outputs["Color"], emit.inputs["Color"])

    nt.links.new(emit.outputs[0], out.inputs[0])

    lobj = bpy.data.objects.new(name=name, object_data=ldata)
    lobj.location = Vector(location)
    bl.aim_at(lobj, target)
    col.objects.link(lobj)
    return lobj


def add_volumetric_god_rays(
    name: str = "VFX_GodRaysVolume",
    size: Sequence[float] = (18.0, 18.0, 12.0),
    center: Sequence[float] = (0.0, 0.0, 5.0),
    density: float = 0.015,
    anisotropy: float = 0.72,
    color: Sequence[float] = (0.95, 0.90, 0.82, 1.0),
    collection: bpy.types.Collection | None = None,
) -> bpy.types.Object:
    """
    Create a localized Principled Volume domain box with forward-scattering anisotropy (0.6-0.8)
    for cinematic atmospheric haze & Volumetric God Rays.
    """
    col = collection or bl.ensure_collection("AGY_VFX")

    def _build(bm):
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=size, verts=bm.verts)

    obj = bl.create_bmesh_object(name, _build, collection=col, smooth=False)
    obj.location = Vector(center)
    obj.display_type = "WIRE"

    mat = bpy.data.materials.get(f"{name}_Mat") or bpy.data.materials.new(f"{name}_Mat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (300, 0)
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.location = (0, 0)
    vol.inputs["Color"].default_value = bl._rgba(color)
    vol.inputs["Density"].default_value = density
    vol.inputs["Anisotropy"].default_value = anisotropy
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])
    bl.assign_material(obj, mat)
    return obj


def setup_anamorphic_camera(
    cam: bpy.types.Object | None = None,
    focus_target: bpy.types.Object | None = None,
    focus_distance: float = 5.0,
    fstop: float = 2.0,
    anamorphic_ratio: float = 2.0,
    blades: int = 7,
) -> dict:
    """Configure Cinema Anamorphic Depth of Field (oval bokeh via aperture_ratio=2.0)."""
    cam = cam or bpy.context.scene.camera
    if cam is None or cam.type != "CAMERA":
        return {"ok": False, "error": "No active camera found"}

    dof = cam.data.dof
    dof.use_dof = True
    if focus_target is not None:
        dof.focus_object = focus_target
    else:
        dof.focus_distance = focus_distance
    dof.aperture_fstop = fstop
    dof.aperture_ratio = anamorphic_ratio
    dof.aperture_blades = blades
    return {
        "ok": True,
        "camera": cam.name,
        "fstop": fstop,
        "anamorphic_ratio": anamorphic_ratio,
        "focus_object": focus_target.name if focus_target else None,
    }


def enable_cryptomatte_passes(
    object_mask: bool = True,
    material_mask: bool = True,
    asset_mask: bool = True,
    mist_pass: bool = True,
) -> dict:
    """Enable Hollywood multi-layer EXR isolation passes (Cryptomatte + Mist) on active view layer."""
    vl = bpy.context.view_layer
    vl.use_pass_cryptomatte_object = object_mask
    vl.use_pass_cryptomatte_material = material_mask
    vl.use_pass_cryptomatte_asset = asset_mask
    vl.use_pass_mist = mist_pass
    return {
        "ok": True,
        "cryptomatte_object": vl.use_pass_cryptomatte_object,
        "cryptomatte_material": vl.use_pass_cryptomatte_material,
        "cryptomatte_asset": vl.use_pass_cryptomatte_asset,
        "mist": vl.use_pass_mist,
    }


def setup_adaptive_displacement(
    obj: bpy.types.Object,
    height_image_path: str | None = None,
    scale: float = 0.12,
    midlevel: float = 0.5,
    dicing_rate: float = 1.0,
) -> dict:
    """Configure Cycles Adaptive Subdivision & Micro-Displacement on `obj`."""
    if obj.type != "MESH":
        return {"ok": False, "error": "Not a mesh object"}

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    if hasattr(scene.cycles, "feature_set"):
        try:
            scene.cycles.feature_set = "EXPERIMENTAL"
        except TypeError:
            pass
    if hasattr(scene.cycles, "dicing_rate"):
        scene.cycles.dicing_rate = dicing_rate

    sub = next((m for m in obj.modifiers if m.type == "SUBSURF"), None)
    if sub is None:
        sub = obj.modifiers.new("VFX_AdaptiveSubd", type="SUBSURF")
    sub.subdivision_type = "CATMULL_CLARK"
    if hasattr(sub, "use_adaptive_subdivision"):
        sub.use_adaptive_subdivision = True
    elif hasattr(sub, "use_adaptive_render"):
        sub.use_adaptive_render = True

    mat = obj.active_material
    if mat and mat.use_nodes:
        if hasattr(mat, "displacement_method"):
            mat.displacement_method = "BOTH"
        elif hasattr(mat, "cycles") and hasattr(mat.cycles, "displacement_method"):
            mat.cycles.displacement_method = "BOTH"

        nt = mat.node_tree
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if out:
            disp = nt.nodes.new("ShaderNodeDisplacement")
            disp.location = (220, -240)
            disp.inputs["Midlevel"].default_value = midlevel
            disp.inputs["Scale"].default_value = scale
            if height_image_path and os.path.exists(height_image_path):
                tex = nt.nodes.new("ShaderNodeTexImage")
                tex.location = (-80, -240)
                tex.image = bpy.data.images.load(height_image_path, check_existing=True)
                tex.image.colorspace_settings.name = "Non-Color"
                nt.links.new(tex.outputs["Color"], disp.inputs["Height"])
            nt.links.new(disp.outputs["Displacement"], out.inputs["Displacement"])

    return {"ok": True, "object": obj.name, "dicing_rate": dicing_rate, "scale": scale}


# =============================================================================
# PART B: AAA GAME TECHNICAL ART
# =============================================================================

def transfer_foliage_spherical_normals(
    foliage_obj: bpy.types.Object,
    radius_scale: float = 1.15,
) -> dict:
    """
    AAA Foliage Trick (Ghost of Tsushima / Ghibli):
    Creates a smooth proxy sphere around foliage cards and transfers spherical custom
    normals via DATA_TRANSFER so flat leaf cards shade with lush volumetric softness.
    """
    if foliage_obj.type != "MESH":
        return {"ok": False, "error": "Not a mesh object"}

    bb = bl.get_world_bbox(foliage_obj)
    radius = max(bb["size"].length * 0.5 * radius_scale, 0.25)

    proxy = bl.create_bmesh_object(
        f"{foliage_obj.name}_NormalSphere",
        lambda bm: bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=14, radius=radius),
        collection=bl.ensure_collection("AGY_NormalProxies"),
        smooth=True,
    )
    proxy.location = bb["center"]
    proxy.hide_viewport = True
    proxy.hide_render = True

    bl.set_smooth(foliage_obj, True)
    dt = foliage_obj.modifiers.new("AAA_FoliageSphericalNormals", type="DATA_TRANSFER")
    dt.object = proxy
    dt.use_loop_data = True
    dt.data_types_loops = {"CUSTOM_NORMAL"}
    dt.loop_mapping = "POLYINTERP_NEAREST"
    return {"ok": True, "foliage": foliage_obj.name, "proxy": proxy.name}


def setup_vertex_blend_shader(
    name: str = "AAA_VertexBlendMat",
    base_color: Sequence[float] = (0.45, 0.44, 0.42, 1.0),
    col_r_dirt: Sequence[float] = (0.20, 0.14, 0.08, 1.0),
    col_g_wet: Sequence[float] = (0.12, 0.13, 0.14, 1.0),
    col_b_moss: Sequence[float] = (0.09, 0.26, 0.08, 1.0),
    color_attr_name: str = "Col",
) -> bpy.types.Material:
    """
    AAA 4-Channel Vertex Color Blending Shader:
    Base = Stone, R = Dirt, G = Wetness (glossy), B = Moss.
    Ready for Unreal Engine 5 / Blender vertex painting breakup on large architecture.
    """
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (700, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (400, 0)
    nt.links.new(bsdf.outputs[0], out.inputs[0])

    vcol = nt.nodes.new("ShaderNodeVertexColor")
    vcol.location = (-600, 120)
    vcol.layer_name = color_attr_name

    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-380, 120)
    nt.links.new(vcol.outputs["Color"], sep.inputs["Color"])

    # Mix Base -> R (Dirt) -> G (Wet) -> B (Moss)
    m_r = nt.nodes.new("ShaderNodeMix")
    m_r.data_type = "RGBA"
    m_r.location = (-120, 220)
    m_r.inputs["A"].default_value = bl._rgba(base_color)
    m_r.inputs["B"].default_value = bl._rgba(col_r_dirt)
    nt.links.new(sep.outputs["Red"], m_r.inputs["Factor"])

    m_g = nt.nodes.new("ShaderNodeMix")
    m_g.data_type = "RGBA"
    m_g.location = (40, 180)
    m_g.inputs["B"].default_value = bl._rgba(col_g_wet)
    nt.links.new(sep.outputs["Green"], m_g.inputs["Factor"])
    nt.links.new(m_r.outputs["Result"], m_g.inputs["A"])

    m_b = nt.nodes.new("ShaderNodeMix")
    m_b.data_type = "RGBA"
    m_b.location = (200, 140)
    m_b.inputs["B"].default_value = bl._rgba(col_b_moss)
    nt.links.new(sep.outputs["Blue"], m_b.inputs["Factor"])
    nt.links.new(m_g.outputs["Result"], m_b.inputs["A"])
    nt.links.new(m_b.outputs["Result"], bsdf.inputs["Base Color"])

    # Wetness (G channel) lowers roughness from 0.78 -> 0.15
    map_r = nt.nodes.new("ShaderNodeMapRange")
    map_r.location = (120, -140)
    map_r.inputs["To Min"].default_value = 0.78
    map_r.inputs["To Max"].default_value = 0.15
    nt.links.new(sep.outputs["Green"], map_r.inputs["Value"])
    nt.links.new(map_r.outputs["Result"], bsdf.inputs["Roughness"])

    return mat


def create_bake_cage(
    low_poly_obj: bpy.types.Object,
    extrusion: float = 0.05,
    collection: bpy.types.Collection | None = None,
) -> bpy.types.Object:
    """Create a vertex-normal-inflated Bake Cage (`<Name>_Cage`) for skew-free High-to-Low baking."""
    col = collection or bl.ensure_collection("AGY_BakeCages")
    cage_mesh = low_poly_obj.data.copy()
    cage_mesh.name = f"{low_poly_obj.name}_CageMesh"

    bm = bmesh.new()
    bm.from_mesh(cage_mesh)
    bm.normal_update()
    for v in bm.verts:
        v.co += v.normal * extrusion
    bm.to_mesh(cage_mesh)
    bm.free()
    cage_mesh.update()

    cage_obj = bpy.data.objects.new(f"{low_poly_obj.name}_Cage", cage_mesh)
    cage_obj.matrix_world = low_poly_obj.matrix_world.copy()
    cage_obj.display_type = "WIRE"
    cage_obj.hide_render = True
    col.objects.link(cage_obj)
    return cage_obj


def bake_high_to_low_normal_ao(
    high_obj: bpy.types.Object,
    low_obj: bpy.types.Object,
    output_dir: str,
    resolution: int = 1024,
    cage_extrusion: float = 0.05,
    samples: int = 16,
) -> dict:
    """Automated Cycles Selected-to-Active Tangent Normal + AO bake from High-Poly to Low-Poly."""
    os.makedirs(output_dir, exist_ok=True)
    scene = bpy.context.scene
    prev_engine = scene.render.engine
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.render.bake.use_selected_to_active = True
    scene.render.bake.cage_extrusion = cage_extrusion
    scene.render.bake.margin = 8

    # Ensure low_obj has material + UV
    if not low_obj.data.uv_layers:
        import agy_arch_game_lib as ag
        ag.ensure_uv_box_projection(low_obj)
    mat = low_obj.active_material or bl.make_pbr_material(f"{low_obj.name}_BakeMat")
    bl.assign_material(low_obj, mat)
    nt = mat.node_tree

    results = {}
    for bake_type, suffix, cs in [("NORMAL", "normal", "Non-Color"), ("AO", "ao", "Non-Color")]:
        img = bpy.data.images.new(f"{low_obj.name}_{suffix}", width=resolution, height=resolution, alpha=False)
        img.colorspace_settings.name = cs
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        nt.nodes.active = tex

        bpy.ops.object.select_all(action="DESELECT")
        high_obj.select_set(True)
        low_obj.select_set(True)
        bpy.context.view_layer.objects.active = low_obj

        bpy.ops.object.bake(type=bake_type)
        out_path = os.path.join(output_dir, f"{low_obj.name}_{suffix}.png")
        img.filepath_raw = out_path
        img.file_format = "PNG"
        img.save()
        results[suffix] = out_path
        nt.nodes.remove(tex)

    scene.render.engine = prev_engine
    return {"ok": True, "low_poly": low_obj.name, "high_poly": high_obj.name, "maps": results}


# =============================================================================
# PART C: FAITHFUL IMAGE-TO-3D RECONSTRUCTION
# =============================================================================

def project_photo_onto_mesh(
    obj: bpy.types.Object,
    cam_obj: bpy.types.Object,
    image_path: str,
    use_emission: bool = False,
) -> dict:
    """
    Camera Projection Mapping (fSpy / Reference Photo -> 1:1 3D):
    Projects `image_path` directly from `cam_obj` onto `obj` via UV_PROJECT modifier
    with exact image aspect ratio so the 3D mesh inherits exact photographic textures.
    """
    if not os.path.exists(image_path):
        return {"ok": False, "error": f"Image not found: {image_path}"}

    img = bpy.data.images.load(image_path, check_existing=True)
    w, h = max(img.size[0], 1), max(img.size[1], 1)

    if not obj.data.uv_layers:
        obj.data.uv_layers.new(name="UVProject")

    mod = obj.modifiers.new("Image23D_UVProject", type="UV_PROJECT")
    mod.uv_layer = obj.data.uv_layers.active.name
    mod.projector_count = 1
    mod.projectors[0].object = cam_obj
    mod.aspect_x = float(w)
    mod.aspect_y = float(h)

    mat = bpy.data.materials.new(f"{obj.name}_PhotoProjMat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.extension = "EXTEND"

    if use_emission:
        sh = nt.nodes.new("ShaderNodeEmission")
        nt.links.new(tex.outputs["Color"], sh.inputs["Color"])
        nt.links.new(sh.outputs[0], out.inputs[0])
    else:
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(bsdf.outputs[0], out.inputs[0])

    bl.assign_material(obj, mat)
    return {"ok": True, "object": obj.name, "camera": cam_obj.name, "image_size": [w, h]}


def build_mesh_from_depth_image(
    name: str,
    color_image_path: str,
    depth_image_path: str,
    width: float = 2.0,
    subdiv_levels: int = 6,
    strength: float = 0.25,
    midlevel: float = 0.5,
    collection: bpy.types.Collection | None = None,
) -> bpy.types.Object:
    """
    Build a high-detail 3D displaced relief/mesh from a Photo + Depth Map
    (Depth Anything V2 / Marigold): Simple Subsurf + Displace + Photo PBR Shader.
    """
    col = collection or bl.ensure_collection("AGY_Image23D")
    c_img = bpy.data.images.load(color_image_path, check_existing=True)
    d_img = bpy.data.images.load(depth_image_path, check_existing=True)
    d_img.colorspace_settings.name = "Non-Color"

    aspect = c_img.size[1] / max(c_img.size[0], 1)
    height = width * aspect

    def _build_plane(bm):
        v0 = bm.verts.new((-width * 0.5, 0.0, 0.0))
        v1 = bm.verts.new((width * 0.5, 0.0, 0.0))
        v2 = bm.verts.new((width * 0.5, 0.0, height))
        v3 = bm.verts.new((-width * 0.5, 0.0, height))
        face = bm.faces.new((v0, v1, v2, v3))
        uv_lay = bm.loops.layers.uv.verify()
        uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
        for loop, uv in zip(face.loops, uvs):
            loop[uv_lay].uv = uv

    obj = bl.create_bmesh_object(name, _build_plane, collection=col, smooth=True)

    sub = obj.modifiers.new("Depth_Subsurf", type="SUBSURF")
    sub.subdivision_type = "SIMPLE"
    sub.levels = min(subdiv_levels, 5)
    sub.render_levels = subdiv_levels

    tex = bpy.data.textures.new(f"{name}_DepthTex", type="IMAGE")
    tex.image = d_img

    disp = obj.modifiers.new("Depth_Displace", type="DISPLACE")
    disp.texture = tex
    disp.texture_coords = "UV"
    disp.mid_level = midlevel
    disp.strength = strength

    mat = bpy.data.materials.new(f"{name}_PhotoMat")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tex_node = nt.nodes.new("ShaderNodeTexImage")
    tex_node.image = c_img
    nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])
    bl.assign_material(obj, mat)
    return obj


def clean_ai_generated_mesh(
    obj: bpy.types.Object,
    merge_dist: float = 0.0005,
    decimate_ratio: float | None = None,
) -> dict:
    """
    Clean raw AI-generated 3D meshes (Hunyuan3D / TRELLIS.2 / Rodin):
    Merge double vertices, delete loose verts/edges, recalc normals outward, optional decimate.
    """
    if obj.type != "MESH" or obj.data is None:
        return {"ok": False, "error": "Not a mesh object"}

    mesh = obj.data
    before_verts = len(mesh.vertices)

    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=merge_dist)
    loose_verts = [v for v in bm.verts if not v.link_faces]
    if loose_verts:
        bmesh.ops.delete(bm, geom=loose_verts, context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    if decimate_ratio is not None and 0.01 < decimate_ratio < 0.999:
        dec = obj.modifiers.new("AI_Decimate", type="DECIMATE")
        dec.ratio = decimate_ratio

    return {
        "ok": True,
        "object": obj.name,
        "before_verts": before_verts,
        "after_verts": len(mesh.vertices),
        "decimate_ratio": decimate_ratio,
    }
