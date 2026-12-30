# Architectural Visualization & Game Asset Standards

## Part 1: Architectural Visualization (ArchViz)

### 1. Real-World Metric Reference (1 Blender Unit = 1 Meter)
Always build architectural scenes to exact metric scale so lighting, camera FOV, and imported furniture match naturally:
- **Ceiling height:** `2.70m – 3.20m` (residential), `3.50m – 4.50m` (loft/commercial)
- **Wall thickness:** `0.15m – 0.20m` (interior), `0.25m – 0.30m` (exterior)
- **Standard door:** `0.90m` wide × `2.10m` tall (handle at `1.00m` height)
- **Window sill height:** `0.85m – 0.95m` from floor; window height `1.20m – 1.50m`
- **Stairs:** riser `0.17m – 0.18m`, tread `0.28m – 0.30m`, width `1.00m – 1.20m`
- **Furniture:** Dining/desk height `0.75m`, kitchen counter `0.88m – 0.90m`, chair seat `0.45m`, sofa seat `0.42m`, coffee table `0.42m`, bed height `0.50m – 0.60m`

### 2. Architectural Camera & Lighting Rules
- **2-Point Perspective (`ag.setup_arch_camera`):** Keep camera horizontal (`rotation_euler.x = 90°`) and use `shift_y` instead of tilting up/down so vertical wall lines stay perfectly straight.
- **Focal Length:** `22mm – 28mm` for interiors, `35mm – 50mm` for exterior hero shots and close-up vignettes.
- **Color Management & Sky:** Use `AgX` view transform + `Nishita Sky` (`ag.setup_arch_lighting`) for realistic sun/sky bounce, and add soft warm interior Area lights (`2700K–3200K`) for cozy contrast.
- **Micro-Bevels:** Add subtle `bl.add_bevel(obj, width=0.005, segments=2)` on walls, countertops, and furniture edges — sharp 90° CG edges catch no specular highlights and look fake.
- **Cycles Light Portals (`ag.add_light_portal`):** Place an Area Light with `is_portal = True` flush inside every window opening, aimed inward, to dramatically reduce interior Cycles noise.
- **IES Photometric Profiles:** For downlights/sconces, use `ShaderNodeTexIES` driving Light Emission for authentic physical beam patterns.
- **AO Dirt + Bevel Shader (`ag.make_arch_pbr_pro`):** Combine `ShaderNodeAmbientOcclusion` (crevice darkening), `ShaderNodeBevel` (micro edge highlights without extra geometry), and multi-scale Noise micro-roughness.
- **Cycles ArchViz Preset (`ag.setup_cycles_archviz`) + Compositor Glare (`bl.add_compositor_glare`):** Adaptive Sampling (`0.01`), `Max Bounces = 12`, `Diffuse = 6`, `Transmission = 10`, `AgX - Medium High Contrast`, plus subtle Fog Glow Glare.
- **Studio Clay Critique (`bl.set_clay_override(True)`):** Inspect form, silhouette, and light balance in neutral clay before final texturing.

---

## Part 2: Game Assets (Unity / Unreal / Roblox / Godot)

### 1. Triangle Budgets (Guideline)
| Asset Tier | Target Triangles (LOD0) |
|---|---|
| Small Prop (mug, bottle, crate) | `100 – 1,500 tris` |
| Medium Prop (chair, weapon, barrel) | `1,500 – 6,000 tris` |
| Hero Prop / Vehicle / Character | `8,000 – 35,000 tris` |
| Roblox MeshPart hard limit | `<= 10,000 tris` (ideally `< 4,000`) |

### 2. Game-Ready Pre-Export Checklist (`ag.prepare_game_asset` & `ag.audit_game_asset`)
1. **Scale & Rotation Applied:** `scale == (1, 1, 1)` and `rotation == (0, 0, 0)` baked into mesh data (`ag.bake_transforms`).
2. **Pivot Point:** Origin placed at **bottom-center `(0, 0, 0)`** (`ag.set_pivot_bottom_center`) for grounded props/buildings, or center of mass for physics objects.
3. **Clean Topology:** Zero N-gons (or non-destructive `TRIANGULATE` modifier with `keep_custom_normals=True`), normals facing outward, minimal non-manifold edges.
4. **UV Map Present:** At least one valid `UVMap` (`ag.ensure_uv_box_projection` fallback if un-UV'd).
5. **Material Draw Calls:** Minimize material slots per mesh (1–2 materials per prop; pack textures into PBR channels when baking).
6. **LODs & Collision:**
   - Generate `LOD0 / LOD1 / LOD2` via `ag.generate_lods(obj, (1.0, 0.5, 0.25))`.
   - Generate lightweight convex collision hull `UCX_<Name>` via `ag.create_collision_hull(obj)`.
7. **Export Format:**
   - **GLB (`.glb`):** Best default for **Godot, Unity (glTFast), Roblox, Web/Three.js**.
   - **FBX (`.fbx`):** Best default for **Unreal Engine** (supports `UCX_` collision + LOD groups) and **Roblox Studio**.

### 3. AAA Hard-Surface & Optimization Techniques
- **Mid-Poly + Weighted Normals (`ag.apply_midpoly_weighted_normals`):** Model deliberate bevels/chamfers + `WEIGHTED_NORMAL` (`mode='FACE_AREA'`, `keep_sharp=True`) for smooth, artifact-free highlights without high-poly normal baking.
- **Texel Density Standardization (`ag.normalize_texel_density`):** Normalize UVs across an entire level (e.g., `512 px/m` or `1024 px/m` at `2048` texture res) using exact 3D-to-2D Shoelace area ratio.
- **Trim Sheets:** Align modular architectural/sci-fi UV islands onto a shared Trim Sheet atlas to minimize draw calls and VRAM.
- **ORM Channel Packing (`ag.pack_orm_channels`):** Pack `R = Ambient Occlusion`, `G = Roughness`, `B = Metallic` into one RGB PNG per Unreal / Unity / glTF 2.0 standard.
- **Batch QA Review (`ag.export_asset_audit_report`):** Run automated QA across an entire asset pack (tris, N-gons, non-manifold, UVs, transforms) in one call.
