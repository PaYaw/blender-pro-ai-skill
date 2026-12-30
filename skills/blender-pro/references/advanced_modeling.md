# Advanced Modeling Recipes (`agy_modeling_pro.py`)

Production-grade modeling techniques leveraging Blender 5.x native features and AAA non-destructive stacks.

## 1. Native Blender 5.x SDF Volume Modeling (Houdini VDB-Style)
- **When to use:** Organic-meets-hard-surface joints, rocks, sculptures, smooth-blended sci-fi armor, or complex Booleans that would otherwise fail with non-manifold mesh artifacts.
- **Pipeline:** `MeshToSDFGrid` → `SDFGridBoolean` (`UNION` / `DIFFERENCE` / `INTERSECT`) → `SDFGridMean` (smooth blend) → `GridToMesh` → `SetShadeSmooth`.
- **Helpers:** `mp.add_sdf_smooth_remesh(obj, voxel_size=0.03)` and `mp.build_sdf_boolean_blend(name, obj_a, obj_b, operation="UNION")`.

## 2. AAA Hard-Surface: Guide Mesh + Shrinkwrap + Data Transfer Normals
- **When to use:** Floating panels, vents, armor plates, or mechanical cutouts on curved surfaces (vehicles, helmets, mechs) where normal Booleans cause ugly shading pinching.
- **Modifier Stack Order:**
  1. `Shrinkwrap` (`TARGET_NORMAL_PROJECT`) onto clean underlying `guide_mesh`
  2. `Solidify` (outward thickness)
  3. `Bevel` (`ANGLE`, 2–3 segments)
  4. `Data Transfer` (`CUSTOM_NORMAL`, `POLYINTERP_NEAREST`) borrowing smooth normals from `guide_mesh`
- **Helper:** `mp.attach_panel_with_shrinkwrap_normals(panel_obj, guide_mesh)`.

## 3. Non-Destructive Curve Profile Sweeping
- **When to use:** Architectural cornices/mouldings, trim, cables, pipes, railings, harnesses.
- **Stack Order Rule:** `Mirror/Array` → `Curve Deform` → `Solidify` (after bending!) → `Bevel` → `Subsurf`.
- **Helper:** `mp.create_curve_sweep(name, points, profile="round"|"rect"|"channel"|"arch_molding")`.

## 4. Physics-Driven Modeling (Cloth Pressure & Drape/Wind)
- **Inflatable/Pressure (`mp.setup_cloth_pressure`):** Cushions, pillows, sofa upholstery, padded sci-fi armor.
- **Drape/Wind (`mp.setup_cloth_drape`):** Architectural curtains, tablecloths, waving temple banners.

## 5. Hybrid AI + Procedural Hero Integration
- Use `bmesh` + `nodebpy` + SDF for precise architectural/mechanical structure; use `generate_3d` (Hunyuan3D) for intricate organic sculptures (e.g., stone guardian lions, statues), then run `mp.integrate_imported_hero_asset(obj, target_height=...)` to auto-scale, ground, audit, and generate LODs + `UCX_` collision.
