# Hollywood VFX, AAA Game Tech Art & Faithful Image-to-3D Reference

## Part 1: Faithful Image-to-3D Modeling (4 Production Pipelines)

Choose the right pipeline based on what the user's reference image shows:

### 1. Architecture / Interior / Scene Photo -> 1:1 Exact 3D (`fSpy` + `UV_PROJECT` + Depth)
- Match camera focal length & perspective (`fSpy` `.fspy` import or manual horizon matching).
- Block out coarse architectural planes/volumes aligned to the camera view.
- Run `vfx.project_photo_onto_mesh(obj, cam, image_path)` (`UV_PROJECT` modifier with exact image aspect ratio) so the 3D mesh inherits the exact photographic texture.
- Add Depth Map displacement (`Depth Anything V2` / `Marigold`) with Simple Subsurf + Displace for real parallax and micro-depth.

### 2. Single Hero Object / Statue / Character -> Photorealistic 3D (AI-to-AAA Pipeline)
- **Best Generators (2025–2026):** **Tencent Hunyuan3D 3.x** (enabled in `blender-mcp` `generate_3d`), **Microsoft TRELLIS.2** (open-weights with native PBR), **Hyper3D Rodin Gen-2.5** (best when providing multi-view images).
- **Mandatory Blender Cleanup Pipeline:**
  1. `vfx.clean_ai_generated_mesh(high_obj)` (remove doubles, delete loose geometry, recalc normals outside).
  2. Create low-poly target via Quad Remesh / Decimate.
  3. `vfx.create_bake_cage(low_obj)` + `vfx.bake_high_to_low_normal_ao(high_obj, low_obj, out_dir)` to bake millions of details into Tangent Normal + AO maps.
  4. De-light albedo if shadows were baked into base color, then pack ORM via `ag.pack_orm_channels()`.

### 3. Relief / Carving / Facade Photo -> 3D Mesh (`Depth Anything V2` / `Marigold`)
- Estimate a 16/32-bit depth map (White=Close, Black=Far), apply 1–2px Gaussian blur to remove noise.
- Run `vfx.build_mesh_from_depth_image(name, color_path, depth_path, subdiv_levels=6, strength=0.25)`.

### 4. Multi-View Photos / Video -> Exact Real-World 3D (`2DGS` / `SuGaR`)
- Combine `Depth Anything V2` / `Marigold` priors with **2D Gaussian Splatting (2DGS)** or **SuGaR** (Surface-Aligned Gaussian Splatting) to extract watertight meshes, then bring into Blender for cleanup, displacement, and PBR baking.

---

## Part 2: Hollywood VFX LookDev (`agy_vfx_aaa_lib.py`)
- **Gobos (`vfx.add_gobo_light`):** Project dappled leaves, window bars, caustics, or custom images through Spot Lights.
- **Volumetric God Rays (`vfx.add_volumetric_god_rays`):** Principled Volume box with `anisotropy = 0.65–0.80`.
- **Anamorphic Cinema Camera (`vfx.setup_anamorphic_camera`):** `fstop = 2.0`, `aperture_ratio = 2.0` (oval bokeh).
- **Cryptomatte & Mist (`vfx.enable_cryptomatte_passes`):** Clean multi-layer EXR isolation for Nuke / DaVinci Resolve.
- **Adaptive Micro-Displacement (`vfx.setup_adaptive_displacement`):** Cycles Experimental Adaptive SubD + `Dicing Rate = 1.0`.

## Part 3: AAA Game Technical Art (`agy_vfx_aaa_lib.py`)
- **Foliage Spherical Normals (`vfx.transfer_foliage_spherical_normals`):** Soft, volumetric leaf shading via `DATA_TRANSFER`.
- **4-Channel Vertex Color Blending (`vfx.setup_vertex_blend_shader`):** `R=Dirt`, `G=Wetness`, `B=Moss`, Base=Stone.
- **Cage Baking (`vfx.create_bake_cage`, `vfx.bake_high_to_low_normal_ao`):** Automated Cycles Selected-to-Active Normal + AO bake.
