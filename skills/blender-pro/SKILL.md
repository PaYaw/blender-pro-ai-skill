---
name: blender-pro
description: >-
  Production-grade workflow, data-level bpy helper library, and visual verification
  standards for creating, editing, lighting, and rendering 3D scenes in Blender via
  blender-mcp or headless scripts. Activate whenever the user asks to build, modify,
  light, shade, arrange, or render anything in Blender.
---

# Blender Pro — Agentic 3D Workflow Skill

Use this skill for all Blender tasks (via `blender-mcp` or headless `blender -b`).
For Geometry Nodes, Shader Nodes, or Compositor node graphs, also load the companion **`nodebpy`** skill (`~/.gemini/config/skills/nodebpy/SKILL.md`).

## 1. Mandatory Startup Sequence
1. Call `get_addon_status` (check Blender version and enabled asset/generator providers) and `get_scene_info`.
2. Import the reusable helper library at the top of `execute_blender_code` scripts:
   ```python
   import sys
   sys.path.insert(0, r"C:\Users\PaYaw\.gemini\config\skills\blender-pro\scripts")
   import agy_blender_lib as bl
   ```
3. Never build a whole complex scene in a single monolithic script. Follow the 4-phase workflow below.

## 2. Four-Phase Execution Workflow
1. **Plan as a Relational Scene Graph (Before Coding):**
   Define parent/child and spatial relations (`on_top_of`, `left/right/front/back`, `grounded at Z=0`) instead of guessing raw coordinates. See [workflow_patterns.md](./references/workflow_patterns.md).
2. **Phase 1 — Blockout, Scale & Grounding:**
   - Build base geometry via `bl.create_bmesh_object()` / `bl.create_mesh_object()` or import assets.
   - Normalize imported/generated asset scale with `bl.fit_to_size()` or `bl.fit_height()`.
   - Position using `bl.ground_object()`, `bl.place_on_top()`, and `bl.place_relative()`.
   - Check `bl.check_overlap()` and `bl.audit_scene()`.
   - Inspect with `look` before detailing.
3. **Phase 2 — Detailing & Procedural Nodes:**
   - Add clean bevels/subsurf (`bl.add_bevel()`, `bl.add_subsurf()`, `bl.set_smooth()`).
   - For procedural geometry or complex shaders, use **`nodebpy`** (installed in Blender's Python) and expose user-tweakable parameters on the Modifier UI.
4. **Phase 3 & 4 — Materials, Lighting, Camera & Multi-Angle Critique:**
   - Apply procedural PBR shaders (`bl.make_procedural_material()` presets: `wood`, `metal`, `stone`, `concrete`, `plastic`, `ceramic`, `glass`, `fabric`, `emissive`) or `bl.make_pbr_material()`.
   - Set up lighting (`bl.setup_lighting(preset="studio"|"daylight"|"moody"|"cyberpunk")`), backdrop (`bl.setup_backdrop()`), and auto-frame camera (`bl.frame_objects()`).
   - Run a **Multi-Angle Critique Loop** with `look` (compact `max_size`, e.g., 640–800px) checking: Placement, Proportions, Geometry, Materials, and Lighting/Framing. Fix only what failed and re-verify.

## 3. Non-Negotiable API Guardrails
Read [api_guardrails.md](./references/api_guardrails.md) whenever writing raw `bpy` code:
- **Data-level API over `bpy.ops`:** Avoid UI-context-dependent `bpy.ops` calls.
- **Localization-safe node lookup:** Always match by `node.type` (e.g. `BSDF_PRINCIPLED`), never by localized display name.
- **Version-safe Blender 4.x / 5.x:** Use `bl.set_render_engine()` and `bl.set_smooth()` (never deprecated `use_auto_smooth` or hardcoded `BLENDER_EEVEE`).
- **Wrap complex scripts in `try/except`** with `traceback.print_exc()` so errors self-diagnose immediately.

## 4. Domain-Specific Modules (`agy_arch_game_lib.py` & `agy_modeling_pro.py`)
For **Architectural Scenes (ArchViz)** or **Game Assets (Unity / Unreal / Roblox / Godot)**, read [arch_and_game_standards.md](./references/arch_and_game_standards.md) and import `agy_arch_game_lib as ag`.
For **Advanced Modeling** (Blender 5.x SDF Volumes, AAA Shrinkwrap + Data Transfer Normals, Curve Profile Sweeping, Cloth Pressure/Drape, Hybrid AI Prop Integration), read [advanced_modeling.md](./references/advanced_modeling.md) and import `agy_modeling_pro as mp`:
```python
import agy_arch_game_lib as ag
import agy_modeling_pro as mp
```
- **ArchViz Core & Pro (`ag`):** `build_room_shell`, `cut_wall_opening`, `build_window`, `build_door`, `build_stairs`, `setup_arch_camera`, `setup_arch_lighting`, `setup_cycles_archviz`, `add_light_portal`, `make_arch_pbr_pro`
- **Game Assets Core & AAA (`ag`):** `bake_transforms`, `set_pivot_bottom_center`, `ensure_uv_box_projection`, `prepare_game_asset`, `apply_midpoly_weighted_normals`, `normalize_texel_density`, `pack_orm_channels`, `generate_lods`, `create_collision_hull`, `audit_game_asset`, `export_asset_audit_report`, `export_game_asset`
- **Advanced Modeling (`mp`):** `add_sdf_smooth_remesh`, `build_sdf_boolean_blend` (Blender 5.x SDF Grids), `attach_panel_with_shrinkwrap_normals` (Guide Mesh + Data Transfer Normals), `create_curve_sweep`, `setup_cloth_pressure`, `setup_cloth_drape`, `integrate_imported_hero_asset`, `create_revolve_mesh` (`spin`), `create_loft_mesh` (multi-section lofting), `apply_subd_crease` (SubD + `crease_edge`), `add_boolean_panel_cut`, `add_symmetry_or_radial_array`
- **Hollywood VFX, AAA Tech Art & Image-to-3D (`import agy_vfx_aaa_lib as vfx` — see [vfx_aaa_image23d.md](./references/vfx_aaa_image23d.md)):**
  - *VFX:* `add_gobo_light`, `add_volumetric_god_rays`, `setup_anamorphic_camera`, `enable_cryptomatte_passes`, `setup_adaptive_displacement`
  - *AAA:* `transfer_foliage_spherical_normals`, `setup_vertex_blend_shader`, `create_bake_cage`, `bake_high_to_low_normal_ao`
  - *Image-to-3D:* `project_photo_onto_mesh` (`UV_PROJECT`), `build_mesh_from_depth_image`, `clean_ai_generated_mesh`
- **Smart Procedural & Projection Texturing (`import agy_texturing_pro as tex`):**
  - `make_smart_edge_wear_material` (Bevel-Normal curvature edge wear + Noise breakup + AO crevice patina)
  - `make_weathering_moss_height_material` (World Z-Up moss/dust + ground height dampness + AO)
  - `make_triplanar_pbr` (UV-less Box Projection + auto Roughness & Bump derivation)
  - `bake_photo_projection_to_uv` (Dual-UV `ProjectUV` -> Cycles Diffuse Color-Only Bake -> clean `MainUV` PNG)
  - `assign_materials_by_zones` (Auto-Zone multi-material assignment along X/Y/Z on single-mesh AI models)
  - `make_hero_material` (ArtStation presets: `damascus_steel`, `hammered_bronze_verdigris`, `imperial_lacquer`, `carved_jade_sss`, `leather_wrap`)

## 5. Core Helper Functions (`agy_blender_lib.py`)
- **Scene/Collections:** `ensure_collection`, `link_to_collection`, `clean_scene`, `set_render_engine`, `audit_scene`
- **BBox & Placement:** `get_world_bbox`, `ground_object`, `place_on_top`, `place_relative`, `fit_to_size`, `fit_height`, `check_overlap`
- **Geometry:** `create_mesh_object`, `create_bmesh_object`, `set_smooth`, `add_bevel`, `add_subsurf`
- **Materials:** `make_pbr_material`, `make_procedural_material`, `assign_material`
- **Lighting & Camera:** `setup_lighting`, `setup_backdrop`, `aim_at`, `frame_objects`
- **Deep-Tech & 5.x:** `set_clay_override` (Studio Clay critique pass), `set_gn_input` (Blender 5.2/5.3+ `mod.properties.inputs` safe setter), `add_compositor_glare` (Fog Glow Glare)
