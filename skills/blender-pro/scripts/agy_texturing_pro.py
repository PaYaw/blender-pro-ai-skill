"""
agy_texturing_pro.py — Studio-grade Procedural & Projection Texturing recipes
for Blender 4.x / 5.x (Substance-style smart materials & photo projection baking):

  1. `make_smart_edge_wear_material`:
     Bevel-Normal curvature edge wear + Noise chipping breakup + AO crevice dirt/patina
     + metallic/roughness contrast (ideal for armor, weapons, sci-fi & bronze statues).
  2. `make_weathering_moss_height_material`:
     World Z-Up top moss/dust (`Normal.Z`) + ground-level height dampness (`Position.Z`)
     + AO crevice grime (ideal for temples, ruins, rocks, and outdoor game assets).
  3. `make_triplanar_pbr`:
     UV-less Tri-Planar Box Projection (`projection='BOX'`, smooth blend) + optional
     Bump & Roughness derivation from a single color image (zero UV seams!).
  4. `bake_photo_projection_to_uv`:
     Dual-UV Photo Projection Baking (`ProjectUV` via Camera `UV_PROJECT` -> Cycles
     Diffuse Color-Only Bake -> clean `MainUV` PNG texture ready for game export).

Quick usage inside `execute_blender_code`:
    import sys
    sys.path.insert(0, r"C:\\Users\\PaYaw\\.gemini\\config\\skills\\blender-pro\\scripts")
    import agy_texturing_pro as tex
"""

from __future__ import annotations

import os
from typing import Sequence

import bpy

import agy_blender_lib as bl


# =============================================================================
# 1. Substance-Style Smart Edge Wear + AO Crevice Patina Material
# =============================================================================

def make_smart_edge_wear_material(
    name: str = "AGY_SmartEdgeWear",
    base_color: Sequence[float] = (0.38, 0.06, 0.04, 1.0),
    edge_metal_color: Sequence[float] = (0.82, 0.68, 0.36, 1.0),
    crevice_dirt_color: Sequence[float] = (0.07, 0.05, 0.04, 1.0),
    base_metallic: float = 0.25,
    edge_metallic: float = 0.95,
    base_roughness: float = 0.48,
    edge_roughness: float = 0.18,
    bevel_radius: float = 0.025,
    wear_amount: float = 0.65,
    ao_distance: float = 0.18,
    ao_strength: float = 0.65,
    noise_scale: float = 18.0,
) -> bpy.types.Material:
    """
    Substance-style Smart Material in pure Blender Shader Nodes:
    - Edge Wear Mask: `1 - dot(BevelNormal, TrueNormal)` broken up with Noise so sharp
      edges expose shiny bare metal organically.
    - Crevice Dirt Mask: Ambient Occlusion darkening inside recesses and carved folds.
    """
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (900, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (600, 0)
    nt.links.new(bsdf.outputs[0], out.inputs[0])

    # --- Curvature / Edge Wear Mask via Bevel vs Geometry Normal ---
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-900, 320)
    bevel = nt.nodes.new("ShaderNodeBevel")
    bevel.location = (-900, 120)
    bevel.samples = 4
    bevel.inputs["Radius"].default_value = bevel_radius

    dot = nt.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.location = (-660, 220)
    nt.links.new(geom.outputs["Normal"], dot.inputs[0])
    nt.links.new(bevel.outputs["Normal"], dot.inputs[1])

    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.location = (-460, 220)
    inv.inputs[0].default_value = 1.0
    nt.links.new(dot.outputs["Value"], inv.inputs[1])

    # Break up uniform edge wear with 3D Noise
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-900, -140)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.location = (-660, -100)
    noise.inputs["Scale"].default_value = noise_scale
    noise.inputs["Detail"].default_value = 10.0
    noise.inputs["Roughness"].default_value = 0.7
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])

    wear_mult = nt.nodes.new("ShaderNodeMath")
    wear_mult.operation = "MULTIPLY"
    wear_mult.location = (-260, 180)
    nt.links.new(inv.outputs["Value"], wear_mult.inputs[0])
    nt.links.new(noise.outputs["Fac"], wear_mult.inputs[1])

    wear_ramp = nt.nodes.new("ShaderNodeValToRGB")
    wear_ramp.location = (-60, 220)
    wear_ramp.color_ramp.elements[0].position = max(0.01, 0.14 * (1.0 - wear_amount * 0.7))
    wear_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    wear_ramp.color_ramp.elements[1].position = min(0.95, 0.32 * (1.2 - wear_amount * 0.6))
    wear_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(wear_mult.outputs["Value"], wear_ramp.inputs["Fac"])

    # --- AO Crevice Dirt / Patina Mask ---
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.location = (-460, 480)
    ao.samples = 16
    ao.inputs["Distance"].default_value = ao_distance

    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = "RGBA"
    mix_ao.location = (180, 400)
    mix_ao.inputs["A"].default_value = bl._rgba(crevice_dirt_color)
    mix_ao.inputs["B"].default_value = bl._rgba(base_color)
    # Blend AO strength cleanly
    ao_map = nt.nodes.new("ShaderNodeMapRange")
    ao_map.location = (-180, 480)
    ao_map.inputs["To Min"].default_value = 1.0 - ao_strength
    ao_map.inputs["To Max"].default_value = 1.0
    nt.links.new(ao.outputs["AO"], ao_map.inputs["Value"])
    nt.links.new(ao_map.outputs["Result"], mix_ao.inputs["Factor"])

    # Mix Base+AO with Edge Wear Metal Color
    mix_edge_col = nt.nodes.new("ShaderNodeMix")
    mix_edge_col.data_type = "RGBA"
    mix_edge_col.location = (380, 260)
    mix_edge_col.inputs["B"].default_value = bl._rgba(edge_metal_color)
    nt.links.new(wear_ramp.outputs["Color"], mix_edge_col.inputs["Factor"])
    nt.links.new(mix_ao.outputs["Result"], mix_edge_col.inputs["A"])
    nt.links.new(mix_edge_col.outputs["Result"], bsdf.inputs["Base Color"])

    # Metallic & Roughness driven by Edge Wear Mask
    mix_met = nt.nodes.new("ShaderNodeMapRange")
    mix_met.location = (240, 20)
    mix_met.inputs["To Min"].default_value = base_metallic
    mix_met.inputs["To Max"].default_value = edge_metallic
    nt.links.new(wear_ramp.outputs["Color"], mix_met.inputs["Value"])
    nt.links.new(mix_met.outputs["Result"], bsdf.inputs["Metallic"])

    mix_rgh = nt.nodes.new("ShaderNodeMapRange")
    mix_rgh.location = (240, -180)
    mix_rgh.inputs["To Min"].default_value = base_roughness
    mix_rgh.inputs["To Max"].default_value = edge_roughness
    nt.links.new(wear_ramp.outputs["Color"], mix_rgh.inputs["Value"])
    nt.links.new(mix_rgh.outputs["Result"], bsdf.inputs["Roughness"])

    # Subtle micro-bump + Bevel normal
    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (340, -340)
    bump.inputs["Strength"].default_value = 0.08
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bevel.outputs["Normal"], bump.inputs["Normal"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    mat.diffuse_color = bl._rgba(base_color)
    return mat


# =============================================================================
# 2. World Z-Up Moss/Dust + Ground Height Dampness + AO Weathering Material
# =============================================================================

def make_weathering_moss_height_material(
    name: str = "AGY_WeatheredStoneMoss",
    stone_color: Sequence[float] = (0.44, 0.43, 0.39, 1.0),
    moss_color: Sequence[float] = (0.11, 0.24, 0.08, 1.0),
    damp_base_color: Sequence[float] = (0.14, 0.13, 0.11, 1.0),
    moss_threshold: float = 0.68,
    damp_height_m: float = 0.45,
    noise_scale: float = 8.0,
) -> bpy.types.Material:
    """
    Outdoor Architectural & Game Environment Weathering Shader:
    - Top-facing surfaces (`World Normal.Z > moss_threshold`) grow procedural moss/dust.
    - Lower surfaces (`World Position.Z < damp_height_m`) become damp, darker, and glossier.
    - Crevices darken via Ambient Occlusion + multi-scale rock bump.
    """
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (920, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (620, 0)
    nt.links.new(bsdf.outputs[0], out.inputs[0])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-950, 200)

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.location = (-680, -100)
    noise.inputs["Scale"].default_value = noise_scale
    noise.inputs["Detail"].default_value = 10.0
    noise.inputs["Roughness"].default_value = 0.72
    nt.links.new(geom.outputs["Position"], noise.inputs["Vector"])

    # --- 1. Top-Facing Moss Mask (Normal.Z + Noise perturbation) ---
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_n.location = (-680, 340)
    nt.links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])

    moss_sub = nt.nodes.new("ShaderNodeMath")
    moss_sub.operation = "SUBTRACT"
    moss_sub.location = (-440, 320)
    nt.links.new(sep_n.outputs["Z"], moss_sub.inputs[0])

    noise_scale_m = nt.nodes.new("ShaderNodeMath")
    noise_scale_m.operation = "MULTIPLY"
    noise_scale_m.location = (-460, 120)
    noise_scale_m.inputs[1].default_value = 0.35
    nt.links.new(noise.outputs["Fac"], noise_scale_m.inputs[0])
    nt.links.new(noise_scale_m.outputs["Value"], moss_sub.inputs[1])

    moss_ramp = nt.nodes.new("ShaderNodeValToRGB")
    moss_ramp.location = (-200, 320)
    moss_ramp.color_ramp.elements[0].position = max(0.05, moss_threshold - 0.18)
    moss_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    moss_ramp.color_ramp.elements[1].position = min(0.95, moss_threshold + 0.05)
    moss_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(moss_sub.outputs["Value"], moss_ramp.inputs["Fac"])

    # --- 2. Ground-Height Dampness Mask (World Position.Z < damp_height_m) ---
    sep_p = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_p.location = (-680, -320)
    nt.links.new(geom.outputs["Position"], sep_p.inputs["Vector"])

    damp_map = nt.nodes.new("ShaderNodeMapRange")
    damp_map.location = (-360, -320)
    damp_map.clamp = True
    damp_map.inputs["From Min"].default_value = 0.0
    damp_map.inputs["From Max"].default_value = max(0.05, damp_height_m)
    damp_map.inputs["To Min"].default_value = 1.0  # wet at ground Z=0
    damp_map.inputs["To Max"].default_value = 0.0  # dry above damp_height_m
    nt.links.new(sep_p.outputs["Z"], damp_map.inputs["Value"])

    # --- 3. Combine Stone -> Moss -> Damp Base -> AO ---
    mix_moss = nt.nodes.new("ShaderNodeMix")
    mix_moss.data_type = "RGBA"
    mix_moss.location = (80, 280)
    mix_moss.inputs["A"].default_value = bl._rgba(stone_color)
    mix_moss.inputs["B"].default_value = bl._rgba(moss_color)
    nt.links.new(moss_ramp.outputs["Color"], mix_moss.inputs["Factor"])

    mix_damp = nt.nodes.new("ShaderNodeMix")
    mix_damp.data_type = "RGBA"
    mix_damp.location = (260, 220)
    mix_damp.inputs["B"].default_value = bl._rgba(damp_base_color)
    nt.links.new(damp_map.outputs["Result"], mix_damp.inputs["Factor"])
    nt.links.new(mix_moss.outputs["Result"], mix_damp.inputs["A"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.location = (180, 460)
    ao.inputs["Distance"].default_value = 0.25

    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = "RGBA"
    mix_ao.blend_type = "MULTIPLY"
    mix_ao.location = (440, 260)
    mix_ao.inputs["Factor"].default_value = 0.65
    nt.links.new(mix_damp.outputs["Result"], mix_ao.inputs["A"])
    nt.links.new(ao.outputs["Color"], mix_ao.inputs["B"])
    nt.links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])

    # Wet lower zones are glossier (0.22 roughness) vs dry stone (0.82)
    rgh_map = nt.nodes.new("ShaderNodeMapRange")
    rgh_map.location = (320, -140)
    rgh_map.inputs["To Min"].default_value = 0.82
    rgh_map.inputs["To Max"].default_value = 0.24
    nt.links.new(damp_map.outputs["Result"], rgh_map.inputs["Value"])
    nt.links.new(rgh_map.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (360, -320)
    bump.inputs["Strength"].default_value = 0.25
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    mat.diffuse_color = bl._rgba(stone_color)
    return mat


# =============================================================================
# 3. UV-Less Tri-Planar Box Projection PBR Material (+ Auto Roughness & Bump)
# =============================================================================

def make_triplanar_pbr(
    name: str,
    color_image_path: str,
    scale: float = 1.0,
    blend: float = 0.25,
    bump_strength: float = 0.20,
    roughness_min: float = 0.35,
    roughness_max: float = 0.85,
    metallic: float = 0.0,
) -> bpy.types.Material:
    """
    Tri-Planar Box Projection PBR Shader:
    Maps any seamless texture seamlessly onto arbitrary geometry WITHOUT needing UVs,
    automatically deriving Roughness and Bump detail from image luminance.
    """
    if not os.path.exists(color_image_path):
        raise FileNotFoundError(f"Texture image not found: {color_image_path}")

    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (680, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (380, 0)
    bl._set_input(bsdf, "Metallic", metallic)
    nt.links.new(bsdf.outputs[0], out.inputs[0])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-720, 0)
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.location = (-500, 0)
    mapping.inputs["Scale"].default_value = (scale, scale, scale)
    nt.links.new(tc.outputs["Object"], mapping.inputs["Vector"])

    img = bpy.data.images.load(color_image_path, check_existing=True)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.location = (-220, 80)
    tex.image = img
    tex.projection = "BOX"
    tex.projection_blend = blend
    nt.links.new(mapping.outputs["Vector"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])

    # Derive Roughness & Bump from image luminance
    bw = nt.nodes.new("ShaderNodeRGBToBW")
    bw.location = (20, -120)
    nt.links.new(tex.outputs["Color"], bw.inputs["Color"])

    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.location = (180, -40)
    mr.inputs["To Min"].default_value = roughness_min
    mr.inputs["To Max"].default_value = roughness_max
    nt.links.new(bw.outputs["Val"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (180, -240)
    bump.inputs["Strength"].default_value = bump_strength
    nt.links.new(bw.outputs["Val"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


# =============================================================================
# 4. Dual-UV Photo Projection Baking (Camera UV_PROJECT -> Clean MainUV PNG)
# =============================================================================

def bake_photo_projection_to_uv(
    obj: bpy.types.Object,
    cam_obj: bpy.types.Object,
    photo_path: str,
    output_path: str,
    resolution: int = 2048,
    margin: int = 4,
) -> dict:
    """
    Dual-UV Multi-Angle Photo Projection Bake:
      1. Ensures clean target `MainUV` + temporary `ProjectUV` driven by Camera `UV_PROJECT`.
      2. Runs Cycles Diffuse Color-Only bake (`use_pass_direct=False`, `use_pass_indirect=False`)
         so pure photo colors transfer cleanly onto `MainUV` without baked lighting artifacts.
      3. Saves the baked PNG to `output_path` and assigns a clean final PBR material using `MainUV`.
    """
    if obj.type != "MESH" or obj.data is None:
        return {"ok": False, "error": "Target object must be a MESH."}
    if not os.path.exists(photo_path):
        return {"ok": False, "error": f"Photo not found: {photo_path}"}

    import agy_arch_game_lib as ag

    mesh = obj.data
    # 1. Dual UV Setup: MainUV (target) + ProjectUV (camera projection)
    if "MainUV" not in mesh.uv_layers:
        if mesh.uv_layers:
            mesh.uv_layers[0].name = "MainUV"
        else:
            ag.ensure_uv_box_projection(obj, uv_name="MainUV")

    proj_uv = mesh.uv_layers.get("ProjectUV") or mesh.uv_layers.new(name="ProjectUV")

    src_img = bpy.data.images.load(photo_path, check_existing=True)
    sw, sh = max(src_img.size[0], 1), max(src_img.size[1], 1)

    uv_mod = obj.modifiers.new("Bake_UVProject", type="UV_PROJECT")
    uv_mod.uv_layer = proj_uv.name
    uv_mod.projector_count = 1
    uv_mod.projectors[0].object = cam_obj
    uv_mod.aspect_x = float(sw)
    uv_mod.aspect_y = float(sh)

    # 2. Temporary Bake Material reading ProjectUV -> BSDF + Active Target Image Node
    bake_mat = bpy.data.materials.new(f"{obj.name}_ProjBakeTemp")
    bake_mat.use_nodes = True
    nt = bake_mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs[0], out.inputs[0])

    uv_node = nt.nodes.new("ShaderNodeUVMap")
    uv_node.uv_map = proj_uv.name
    src_tex = nt.nodes.new("ShaderNodeTexImage")
    src_tex.image = src_img
    src_tex.extension = "EXTEND"
    nt.links.new(uv_node.outputs["UV"], src_tex.inputs["Vector"])
    nt.links.new(src_tex.outputs["Color"], bsdf.inputs["Base Color"])

    target_img = bpy.data.images.new(f"{obj.name}_BakedAlbedo", width=resolution, height=resolution, alpha=False)
    target_tex = nt.nodes.new("ShaderNodeTexImage")
    target_tex.image = target_img
    nt.nodes.active = target_tex

    bl.assign_material(obj, bake_mat)

    # Active UV must be MainUV so Cycles bakes INTO MainUV!
    mesh.uv_layers.active = mesh.uv_layers["MainUV"]
    mesh.uv_layers["MainUV"].active_render = True

    scene = bpy.context.scene
    prev_engine = scene.render.engine
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 4
    scene.render.bake.use_pass_direct = False
    scene.render.bake.use_pass_indirect = False
    scene.render.bake.use_pass_color = True
    scene.render.bake.margin = margin

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.bake(type="DIFFUSE")

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    target_img.filepath_raw = output_path
    target_img.file_format = "PNG"
    target_img.save()

    # 3. Clean up temp projection modifier & assign clean final MainUV material
    obj.modifiers.remove(uv_mod)
    scene.render.engine = prev_engine

    final_mat = bpy.data.materials.new(f"{obj.name}_BakedPhotoMat")
    final_mat.use_nodes = True
    fnt = final_mat.node_tree
    fbsdf = next(n for n in fnt.nodes if n.type == "BSDF_PRINCIPLED")
    ftex = fnt.nodes.new("ShaderNodeTexImage")
    ftex.image = bpy.data.images.load(output_path, check_existing=True)
    fuv = fnt.nodes.new("ShaderNodeUVMap")
    fuv.uv_map = "MainUV"
    fnt.links.new(fuv.outputs["UV"], ftex.inputs["Vector"])
    fnt.links.new(ftex.outputs["Color"], fbsdf.inputs["Base Color"])
    bl.assign_material(obj, final_mat)

    return {
        "ok": True,
        "object": obj.name,
        "filepath": output_path,
        "resolution": [resolution, resolution],
        "size_kb": round(os.path.getsize(output_path) / 1024.0, 2),
    }


# =============================================================================
# 5. Auto-Zone Multi-Material Assignment (Solves Single-Color AI Meshes!)
# =============================================================================

def assign_materials_by_zones(
    obj: bpy.types.Object,
    bands: Sequence[tuple[float, float, bpy.types.Material]],
    axis: str = "Z",
    normalized: bool = True,
) -> dict:
    """
    Assign multiple materials to different spatial zones of a single mesh (ideal for
    splitting Hunyuan3D single-mesh weapons/armor into blade, hilt, shaft, pommel).

    `bands`: list of `(min_val, max_val, material)`.
    If `normalized=True`, values are in `[0.0, 1.0]` along the mesh's bounding box on `axis` ('X','Y','Z').
    """
    if obj.type != "MESH" or obj.data is None:
        return {"ok": False, "error": "Not a mesh object"}

    mesh = obj.data
    ax_idx = {"X": 0, "Y": 1, "Z": 2}.get(axis.upper(), 2)

    # Register unique materials onto slots
    mesh.materials.clear()
    slot_map: dict[str, int] = {}
    for _, _, mat in bands:
        if mat.name not in slot_map:
            slot_map[mat.name] = len(mesh.materials)
            mesh.materials.append(mat)

    coords = [p.center[ax_idx] for p in mesh.polygons]
    if not coords:
        return {"ok": False, "error": "Empty mesh"}
    c_min, c_max = min(coords), max(coords)
    span = max(c_max - c_min, 1e-6)

    assigned_counts = {name: 0 for name in slot_map}
    for poly in mesh.polygons:
        val = poly.center[ax_idx]
        if normalized:
            val = (val - c_min) / span
        for lo, hi, mat in bands:
            if lo <= val <= hi:
                poly.material_index = slot_map[mat.name]
                assigned_counts[mat.name] += 1
                break

    mesh.update()
    return {"ok": True, "object": obj.name, "axis": axis.upper(), "counts": assigned_counts}


# =============================================================================
# 6. ArtStation-Grade Hero PBR Shader Presets
# =============================================================================

def make_hero_material(
    name: str,
    preset: str = "damascus_steel",
) -> bpy.types.Material:
    """
    One-line ArtStation-grade procedural hero shaders:
      - 'damascus_steel': Wavy folded Damascus steel + bright metallic sheen
      - 'hammered_bronze_verdigris': Hammered Voronoi bronze + green verdigris patina in AO crevices
      - 'imperial_lacquer': Glossy crimson lacquer (Coat 0.85) + gold edge wear
      - 'carved_jade_sss': Translucent carved imperial jade with Subsurface Scattering
      - 'leather_wrap': Textured dark wrapped leather with woven bump & matte roughness
    """
    p = preset.lower()

    if p == "imperial_lacquer":
        mat = make_smart_edge_wear_material(
            name=name,
            base_color=(0.46, 0.035, 0.025, 1.0),
            edge_metal_color=(0.88, 0.66, 0.20, 1.0),
            crevice_dirt_color=(0.08, 0.015, 0.01, 1.0),
            base_metallic=0.05,
            edge_metallic=0.92,
            base_roughness=0.22,
            edge_roughness=0.16,
            bevel_radius=0.012,
            wear_amount=0.55,
        )
        bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        bl._set_input(bsdf, ("Coat Weight", "Clearcoat"), 0.85)
        return mat

    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (720, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (420, 0)
    nt.links.new(bsdf.outputs[0], out.inputs[0])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-780, 0)

    if p == "damascus_steel":
        wave = nt.nodes.new("ShaderNodeTexWave")
        wave.location = (-460, 140)
        wave.wave_type = "BANDS"
        wave.inputs["Scale"].default_value = 18.0
        wave.inputs["Distortion"].default_value = 9.5
        wave.inputs["Detail"].default_value = 8.0
        nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])

        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.location = (-160, 160)
        ramp.color_ramp.elements[0].color = (0.16, 0.17, 0.19, 1.0)
        ramp.color_ramp.elements[1].color = (0.76, 0.78, 0.82, 1.0)
        nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

        bl._set_input(bsdf, "Metallic", 0.96)
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.location = (120, -40)
        mr.inputs["To Min"].default_value = 0.14
        mr.inputs["To Max"].default_value = 0.34
        nt.links.new(wave.outputs["Fac"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

        bump = nt.nodes.new("ShaderNodeBump")
        bump.location = (160, -240)
        bump.inputs["Strength"].default_value = 0.06
        nt.links.new(wave.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    elif p == "hammered_bronze_verdigris":
        vor = nt.nodes.new("ShaderNodeTexVoronoi")
        vor.location = (-480, -180)
        vor.feature = "SMOOTH_F1"
        vor.inputs["Scale"].default_value = 38.0
        nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])

        ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao.location = (-460, 220)
        ao.samples = 16
        ao.inputs["Distance"].default_value = 0.16

        ramp_ao = nt.nodes.new("ShaderNodeValToRGB")
        ramp_ao.location = (-180, 220)
        ramp_ao.color_ramp.elements[0].position = 0.25
        ramp_ao.color_ramp.elements[0].color = (0.12, 0.42, 0.34, 1.0)  # Verdigris green patina
        ramp_ao.color_ramp.elements[1].position = 0.78
        ramp_ao.color_ramp.elements[1].color = (0.68, 0.48, 0.18, 1.0)  # Burnished bronze
        nt.links.new(ao.outputs["AO"], ramp_ao.inputs["Fac"])
        nt.links.new(ramp_ao.outputs["Color"], bsdf.inputs["Base Color"])

        # Metallic drops in oxidized verdigris crevices
        mr_m = nt.nodes.new("ShaderNodeMapRange")
        mr_m.location = (100, 40)
        mr_m.inputs["To Min"].default_value = 0.15
        mr_m.inputs["To Max"].default_value = 0.92
        nt.links.new(ao.outputs["AO"], mr_m.inputs["Value"])
        nt.links.new(mr_m.outputs["Result"], bsdf.inputs["Metallic"])

        mr_r = nt.nodes.new("ShaderNodeMapRange")
        mr_r.location = (100, -120)
        mr_r.inputs["To Min"].default_value = 0.78
        mr_r.inputs["To Max"].default_value = 0.26
        nt.links.new(ao.outputs["AO"], mr_r.inputs["Value"])
        nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

        bump = nt.nodes.new("ShaderNodeBump")
        bump.location = (140, -280)
        bump.inputs["Strength"].default_value = 0.18
        nt.links.new(vor.outputs["Distance"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    elif p == "carved_jade_sss":
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.location = (-460, 120)
        noise.inputs["Scale"].default_value = 6.0
        noise.inputs["Detail"].default_value = 6.0
        nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])

        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.location = (-160, 140)
        ramp.color_ramp.elements[0].color = (0.06, 0.34, 0.20, 1.0)
        ramp.color_ramp.elements[1].color = (0.28, 0.64, 0.42, 1.0)
        nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

        bl._set_input(bsdf, "Roughness", 0.14)
        bl._set_input(bsdf, ("Subsurface Weight", "Subsurface"), 0.45)
        bl._set_input(bsdf, "Subsurface Scale", 0.04)
        bl._set_input(bsdf, ("Coat Weight", "Clearcoat"), 0.65)

    else:  # leather_wrap
        vor = nt.nodes.new("ShaderNodeTexVoronoi")
        vor.location = (-480, 40)
        vor.inputs["Scale"].default_value = 65.0
        nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])

        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.location = (-480, 220)
        noise.inputs["Scale"].default_value = 12.0
        noise.inputs["Detail"].default_value = 8.0
        nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])

        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.location = (-180, 220)
        ramp.color_ramp.elements[0].color = (0.08, 0.04, 0.02, 1.0)
        ramp.color_ramp.elements[1].color = (0.20, 0.10, 0.05, 1.0)
        nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

        bl._set_input(bsdf, "Roughness", 0.64)
        bump = nt.nodes.new("ShaderNodeBump")
        bump.location = (140, -180)
        bump.inputs["Strength"].default_value = 0.22
        nt.links.new(vor.outputs["Distance"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat

