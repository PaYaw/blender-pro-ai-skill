# คู่มือรวมเทคนิค Blender สำหรับ AI Agent, สถาปัตย์, เกม AAA และงานหนัง VFX (ฉบับสมบูรณ์ — Blender 4.x / 5.3)

เอกสารนี้รวบรวมเทคนิคทั้งหมดที่วิจัย ออกแบบ เขียนเป็นโมดูล Python และทดสอบรันจริงบน **Blender 5.3.1** เพื่อยกระดับทั้ง **การทำงานของ AI Agent (`blender-mcp`)** และ **มาตรฐานทีม 3D (ArchViz / Game Assets / VFX)**

---

## 1. สถาปัตยกรรมหลักสำหรับ AI Agent + Blender (`agy_blender_lib.py`)
1. **Data-Level `bpy` + `bmesh` แทน `bpy.ops`:**
   - หลีกเลี่ยง `bpy.ops` ที่พึ่งพา UI Context (มักพังด้วย `context incorrect` เมื่อรันผ่าน MCP หรือ Headless)
   - ใช้ `bpy.data.meshes.new()`, `bmesh.new()`, `mesh.polygons.foreach_set("use_smooth", ...)` (รองรับ Blender 4.1+/5.x ที่ถอด `use_auto_smooth` ออก)
2. **Localization-Safe & Version-Safe Guardrails:**
   - ค้นหา Shader Node ด้วย `n.type` (เช่น `BSDF_PRINCIPLED`) แทนชื่อภาษาอังกฤษ เพื่อกันพังเวลา UI เป็นภาษาอื่น
   - อัปเดต Geometry Nodes Modifier Input บน **Blender 5.2 / 5.3+** ผ่าน RNA `getattr(mod.properties.inputs, identifier).value` (ใช้ฟังก์ชัน `bl.set_gn_input()`) เพราะ 5.3 ถอด `mod["Socket_0"] = val` ออกแล้ว
   - ระวัง C-Pointer Invalidation ใน Blender 5.x: ห้ามอ้าง `uv_layer.name` หลังเรียก `bm.to_mesh(mesh)` ให้ดึง `mesh.uv_layers.active` ใหม่เสมอ
3. **Relational Scene Graph + World Bounding-Box Grounding *(แนวคิด SceneCraft / LL3M)*:**
   - วางแผนความสัมพันธ์เชิงตำแหน่งก่อนเขียนโค้ด (`on_top_of`, `left/right/front/back`, `grounded at Z=0`)
   - ใช้ `ground_object()`, `place_on_top()`, `place_relative()`, `fit_height()` และ `check_overlap()` กันวัตถุลอยหรือชนกัน
4. **Multi-Angle Critique Loop + Studio Clay Override *(แนวคิด BlenderAlchemy / BlenderGym)*:**
   - เปิด **`bl.set_clay_override(True)`** ตรวจ Silhouette สัดส่วน และแสงเงาก่อนลงสีจริง (ไม่โดนสีหลอกตา)
   - ใช้ `look` ตรวจหลายมุมมอง (`front`, `three_quarter`, `right`, `back`) และปรับแก้เฉพาะจุดที่พลาด
5. **เขียน Geometry Nodes / Shader Nodes ด้วย `nodebpy`:**
   - ใช้ตัวเชื่อม `>>` และ `with g.tree(...)` แทน Raw `bpy` ที่ยาวและพังง่าย พร้อมแปลง Node Tree ที่มีอยู่กลับเป็นโค้ดด้วย `.to_python()`

---

## 2. เทคนิคสายฉากสถาปัตย์ Photorealistic (`agy_arch_game_lib.py`)
* **สเกลเมตริกจริง (1 BU = 1m):** เพดาน `2.8–3.2m`, ผนังหนา `0.18m`, ประตู `0.9 × 2.1m`, ขอบหน้าต่างสูง `0.9m`, บันไดลูกตั้ง `0.17–0.18m` / ลูกนอน `0.28–0.30m`
* **กล้อง 2-Point Perspective (`setup_arch_camera`):** ล็อกแกน X ตั้งฉาก 90° และใช้ `shift_y` เลื่อนเฟรมขึ้น-ลงแทนการก้มเงย เพื่อไม่ให้เส้นเสา/ผนังแนวตั้งเอียงล้ม
* **Nishita Sky + AgX High Contrast / Punchy (`setup_arch_lighting`, `setup_cycles_archviz`):**
  * Adaptive Sampling (`0.01`), `Max Bounces = 12`, `Diffuse = 6`, `Transmission = 10` (สำหรับกระจก 2 ชั้น), OptiX GPU + OpenImageDenoise
* **Cycles Light Portals (`add_light_portal`):** วาง Area Light โหมด `is_portal = True` แปะช่องหน้าต่าง หันเข้าห้องเพื่อลด Noise แสงเด้งภายในมหาศาล
* **IES Photometric Profiles:** ใช้ `ShaderNodeTexIES` สำหรับดาวน์ไลท์/โคมไฟผนังเพื่อให้ได้ทรงลำแสงจริงจากโรงงาน
* **ArchViz PBR Pro (`make_arch_pbr_pro`):** ผสาน `ShaderNodeAmbientOcclusion` (คราบเงาในซอกมุม) + `ShaderNodeBevel` (จับไฮไลท์ขอบ `1–8mm` โดยไม่เพิ่มโพลิกอน) + Micro-Roughness Noise + Compositor Fog Glow Glare (`add_compositor_glare`)

---

## 3. เทคนิคสาย Asset เกมระดับ AAA & ระบบ QA (`agy_arch_game_lib.py`, `agy_vfx_aaa_lib.py`)
* **Mid-Poly + Weighted Normals (`apply_midpoly_weighted_normals`):** ปั้นขอบ Bevel จริง + `WEIGHTED_NORMAL (FACE_AREA, keep_sharp=True)` ได้ขอบแสงสะท้อนเนียนระดับ AAA โดยไม่ต้องเสียเวลา Sculpt High-Poly มา Bake
* **Texel Density Normalization (`normalize_texel_density`):** คำนวณพื้นที่ 3D เทียบพื้นที่ UV 2D (Shoelace formula ใน `bmesh`) สเกล UV อัตโนมัติให้ทั้งด่านมีพิกเซลคมชัดเท่ากันหมด (เช่น `512` หรือ `1024 px/m`)
* **ORM Channel Packing (`pack_orm_channels`):** แพ็ก `R = Ambient Occlusion`, `G = Roughness`, `B = Metallic` ลงไฟล์ PNG เดียวด้วย `numpy` ตามมาตรฐาน Unreal / Unity / glTF 2.0
* **High-to-Low Poly Cage Baking (`create_bake_cage`, `bake_high_to_low_normal_ao`):** ขยาย Cage ตาม Vertex Normal แล้วสั่ง Cycles Bake (`Selected to Active`) ดูด Normal + AO จากโมเดลหลักล้านโพลิกอนลงตัวเกมไม่กี่พัน tris
* **Foliage Spherical Normal Transfer (`transfer_foliage_spherical_normals`):** ขโมย Normal จากทรงกลมมาใส่ใบไม้แบนๆ ให้รับแสงนุ่มมีมิติแบบ *Ghost of Tsushima* / *Ghibli*
* **4-Channel Vertex Color Blending (`setup_vertex_blend_shader`):** `R=Dirt`, `G=Wetness`, `B=Moss`, Base=Stone ลดลายซ้ำบนกำแพง/พื้นหินขนาดใหญ่
* **Auto Pivot / LODs / UCX / Batch QA (`prepare_game_asset`, `generate_lods`, `create_collision_hull`, `export_asset_audit_report`):** Apply Scale/Rotation ระดับข้อมูล, ย้าย Pivot กึ่งกลางฐาน, สร้าง `LOD0/1/2` + `UCX_`, และตรวจ QA ยกแพ็กในคำสั่งเดียว

---

## 4. เทคนิคปั้นโมเดลขั้นสูง & AI-Native Precision Modeling (`agy_modeling_pro.py`)
1. **Profile Revolve (`create_revolve_mesh`) & Multi-Section Lofting (`create_loft_mesh`):**
   - ใช้ `bmesh.ops.spin` สำหรับทรงสมมาตร (แจกัน, โคม, เสาบัว, ระฆัง, หมวกเกราะ) และ Lofting หน้าตัด 2D หลายชั้นสำหรับใบมีดโค้ง, เกราะ, หลังคาจีนปลายเชิด — เลิกการต่อ Cube/Sphere แข็งๆ
2. **SubD + Edge Crease (`apply_subd_crease`):**
   - กำหนดค่า `crease_edge` บนสันคมร่วมกับ Catmull-Clark Subdivision ได้ผิวโค้งเนียนกริบระดับรถ/เกราะ/อาวุธด้วยโค้ดสั้นกว่าเดิม 10 เท่า
3. **Native Blender 5.3 SDF Volume Modeling (`add_sdf_smooth_remesh`, `build_sdf_boolean_blend`):**
   - ใช้โหนด SDF แท้ของ Blender 5.3 (`MeshToSDFGrid → SDFGridBoolean → SDFGridMean → GridToMesh`) เชื่อม/เจาะรูปทรงแบบ Smooth Blend ไร้ปัญหา Topology
   - *เกร็ดสำคัญ:* สำหรับโมเดลชิ้นเดียวปิดสนิทใช้ `MeshToSDFGrid` ส่วนการหลอมก้อนปั้นหลายชิ้นที่ซ้อนทับกัน (Multi-shell Sculpt) ใช้ OpenVDB `REMESH (VOXEL)` + `SMOOTH` จะเสถียรที่สุด
4. **AAA Hard-Surface Stack (`attach_panel_with_shrinkwrap_normals`):**
   - `Shrinkwrap (TARGET_PROJECT)` → `Solidify` → `Bevel` → `Data Transfer (CUSTOM_NORMAL)` ขโมย Normal จาก Guide Mesh เพื่อแปะแผ่นเกราะ/ช่องลมบนผิวโค้งไร้รอยบุบ
5. **Hard-Surface Boolean Panel Cuts (`add_boolean_panel_cut`) & Symmetry / Radial Array (`add_symmetry_or_radial_array`):**
   - ตัดร่อง Panel Lines อัตโนมัติ + Mirror / Radial Array รอบแกน
6. **Non-Destructive Curve Profile Sweeping (`create_curve_sweep`):**
   - สวีปหน้าตัด `round`, `rect`, `channel`, `arch_molding` ตามเส้น Curve (คิ้วบัว, สายไฟ, ท่อ, รางเหล็ก)
7. **Physics-Driven Cloth Modeling (`setup_cloth_pressure`, `setup_cloth_drape`):**
   - ปั้นเบาะโซฟา/หมอนบุนวมด้วยแรงดันลมภายใน (`use_pressure=True`) และผ้าม่าน/ธงปลิวลมด้วย Pin Group + Wind

---

## 5. เทคนิค Hollywood VFX & การปั้นโมเดลจากภาพให้เหมือน 1:1 (`agy_vfx_aaa_lib.py`)
* **Gobos (`add_gobo_light`):** ฉายเงาใบไม้, ลายหน้าต่าง, หรือ Caustics ผ่าน Spot Light
* **Volumetric God Rays (`add_volumetric_god_rays`):** กล่อง `Principled Volume` (`Anisotropy 0.65–0.80`) สร้างลำแสงทะลุหมอก/ควันธูป
* **Anamorphic Cinema Camera (`setup_anamorphic_camera`) + Cryptomatte (`enable_cryptomatte_passes`):** โบเก้ทรงรี (`aperture_ratio = 2.0`), Shallow DoF, และ EXR Isolation Mask สำหรับ Nuke / DaVinci Resolve
* **Adaptive Subdivision & Micro-Displacement (`setup_adaptive_displacement`):** Cycles Experimental Dicing Rate ดันลวดลายแกะสลักลึกตอนเรนเดอร์
* **4 สูตร Image-to-3D ให้ตรงภาพ 1:1:**
  1. *ฉาก/สถาปัตย์:* `fSpy` Camera Matching + `project_photo_onto_mesh` (`UV_PROJECT`) + Depth Displacement
  2. *วัตถุเดี่ยว/รูปปั้น/อาวุธ:* ครอปภาพมุม `3/4` คลีนๆ → เจน High-Poly ด้วย **Hunyuan3D / TRELLIS.2 / Rodin** → `clean_ai_generated_mesh` → Cage Bake + De-lighting
  3. *งานแกะสลักนูนต่ำ:* `Depth Anything V2` / `Marigold` → `build_mesh_from_depth_image`
  4. *ถ่ายรอบวัตถุจริง:* `2DGS` / `SuGaR` Surface-Aligned Gaussian Splatting → Mesh Extraction → Blender Polish

---

## 6. เทคนิค Smart Texturing & Hero PBR Shaders (`agy_texturing_pro.py`)
1. **Smart Edge Wear + AO Patina (`make_smart_edge_wear_material`):** ใช้ `1 - dot(BevelNormal, TrueNormal)` + Noise แตกขอบ ให้ขอบคมๆ ของเกราะ/อาวุธถลอกเป็นเนื้อเหล็กเงาอัตโนมัติ คู่กับคราบเข้มในร่อง AO
2. **World Z-Up Moss + Ground Height Dampness (`make_weathering_moss_height_material`):** มอส/ฝุ่นเกาะเฉพาะด้านบน (`Normal.Z`) + ฐานเปียกชื้นใกล้พื้น (`Position.Z < damp_height_m`)
3. **UV-Less Tri-Planar Box Projection (`make_triplanar_pbr`):** แปะ Texture หิน/ปูน/ไม้ไร้รอยต่อโดยไม่ต้องกาง UV พร้อมดึง Roughness & Bump จากความสว่างภาพอัตโนมัติ
4. **Dual-UV Photo Projection Bake (`bake_photo_projection_to_uv`):** ฉายภาพต้นฉบับลง `ProjectUV` แล้วสั่ง Cycles Bake เฉพาะ Diffuse Color (ไม่ติดเงาหลอก) ลง `MainUV` เป็นไฟล์ PNG พร้อมใช้ในเกม
5. **Auto-Zone Multi-Material Assignment (`assign_materials_by_zones`):** แก้จุดอ่อนโมเดลสีเดียวจาก Hunyuan3D โดยแบ่ง Material Slot อัตโนมัติตามช่วงความสูง `Z` (หรือแกน X/Y) เช่น แยกใบง้าวเหล็ก / หัวมังกรสำริด / ด้ามไม้ / ปลายทองเหลือง บน Mesh เดียว
6. **คลัง Hero PBR Presets ระดับ ArtStation (`make_hero_material`):**
   - `damascus_steel` (เหล็กดามัสกัสลายคลื่น)
   - `hammered_bronze_verdigris` (สำริดตีลายค้อน + สนิมเขียว Verdigris ในร่อง AO)
   - `imperial_lacquer` (แล็กเกอร์แดงเงา Clearcoat + ขอบทองถลอก)
   - `carved_jade_sss` (หยกแกะสลักโปร่งแสง Subsurface Scattering)
   - `leather_wrap` (หนังพันด้ามอาวุธพร้อม Bump รอยยับ)
