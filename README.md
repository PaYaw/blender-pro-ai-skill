# Blender Pro AI Skill & Production Techniques Kit (Blender 4.x / 5.x)

คลังสกิลและไลบรารี Python สำหรับ **AI Agent + Blender 5.3** (ใช้งานร่วมกับ Antigravity / `blender-mcp` / `nodebpy` หรือรัน Headless) รวบรวมเทคนิคระดับโปรดักชันครบทั้ง **ArchViz, AAA Game Assets, Advanced Modeling (SDF / SubD Crease / Revolve / Loft), Hollywood VFX LookDev, Image-to-3D และ Smart Texturing** — ทดสอบรันจริงผ่าน 100% บน **Blender 5.3.1 (OptiX GPU)**

---

## โครงสร้างโปรเจกต์
```text
.
├── README.md
├── BLENDER_AI_TECHNIQUES_GUIDE.md     # คู่มือรวมเทคนิคทั้งหมดฉบับเจาะลึก (ภาษาไทย)
└── skills/
    └── blender-pro/
        ├── SKILL.md                   # กฎการทำงาน 4 เฟสสำหรับ AI Agent
        ├── scripts/
        │   ├── agy_blender_lib.py     # Core data-level bpy, BBox grounding, lighting, camera, clay override
        │   ├── agy_arch_game_lib.py   # ArchViz (metric rooms, 2-pt cam, Cycles portals) & Game Assets (LOD, UCX, TD, ORM, QA)
        │   ├── agy_modeling_pro.py    # Blender 5.x SDF Grids, Shrinkwrap+DataTransfer, Revolve, Loft, SubD Crease, Cloth
        │   ├── agy_vfx_aaa_lib.py     # Gobos, God Rays, Anamorphic DoF, Cryptomatte, Cage Bake, Foliage Normals, Image-to-3D
        │   └── agy_texturing_pro.py   # Smart Edge Wear, Moss/Height Weathering, Tri-Planar, Dual-UV Projection Bake, Auto-Zone & Hero PBR
        └── references/
            ├── api_guardrails.md      # กฎกันพังสำหรับ Blender 4.x / 5.x
            ├── workflow_patterns.md   # Relational Scene Graph & Visual Critique Loop
            ├── arch_and_game_standards.md
            ├── advanced_modeling.md
            └── vfx_aaa_image23d.md
```

## วิธีติดตั้งใช้งาน (สำหรับ Mong / ทีมงาน)
1. ก๊อปปี้โฟลเดอร์ `skills/blender-pro` ไปวางที่ Global Skills ของ Antigravity:
   - **Windows:** `C:\Users\<Username>\.gemini\config\skills\blender-pro`
   - **macOS / Linux:** `~/.gemini/config/skills/blender-pro`
2. ติดตั้ง `nodebpy` ลงใน Python ของ Blender (สำหรับเขียน Geometry Nodes / Shader Nodes):
   ```bash
   "<path-to-blender-python>" -m pip install --upgrade nodebpy
   ```
3. อ่านคู่มือเทคนิคฉบับเต็มได้ที่ **[BLENDER_AI_TECHNIQUES_GUIDE.md](./BLENDER_AI_TECHNIQUES_GUIDE.md)**
