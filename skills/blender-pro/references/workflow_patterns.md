# Agentic 3D Scene Workflow Patterns

Distilled from *SceneCraft*, *BlenderAlchemy*, *LL3M*, and *BlenderGym*.

## 1. Relational Scene Graph Before Coding
Never guess raw `(x, y, z)` coordinates for multi-object scenes. Plan the scene as a relational graph first:
```text
Floor (Z = 0)
├── Desk (ground_object -> Z=0)
│   ├── Monitor (place_on_top -> Desk, offset=(0, 0.15, 0))
│   ├── Keyboard (place_relative -> Monitor, side="front", gap=0.12)
│   └── Lamp (place_relative -> Monitor, side="left", gap=0.20)
└── Chair (place_relative -> Desk, side="front", gap=0.25, rotate facing Desk)
```
Then execute placement using `agy_blender_lib.ground_object()`, `place_on_top()`, `place_relative()`, and verify with `check_overlap()`.

## 2. Phased Micro-Scripts (Never One 500-Line Monolith)
Split every 3D task into 4 clean phases:
1. **Blockout & Layout:** Base geometry, scale normalization (`fit_to_size` / `fit_height`), relational placement, and `audit_scene()`.
2. **Detailing & Procedural Nodes:** BMesh bevels/details or `nodebpy` Geometry Nodes modifiers (expose key parameters to the Modifier UI).
3. **Materials & Shaders:** Procedural PBR (`make_procedural_material`) or `nodebpy` Shader Nodes.
4. **Lighting, Camera & Final Polish:** `setup_lighting()`, `setup_backdrop()`, `frame_objects()`, and final multi-angle inspection.

## 3. Multi-Angle Visual Critique Loop (Generator -> Verifier)
After each major phase:
1. Call `look` with a compact `max_size` (e.g., 640–800px) to save context tokens.
2. Inspect at least **2–3 angles** for complex scenes (Hero Camera + elevated 3/4 or Side/Top view).
3. Explicitly check 5 BlenderGym axes:
   - **Placement:** Any floating objects or unintended intersections?
   - **Proportions:** Realistic relative scale between objects?
   - **Geometry:** Clean silhouettes, bevels, no inverted normals?
   - **Materials:** Believable roughness/metallic contrast (avoid flat plastic look)?
   - **Lighting & Framing:** Clear key/fill/rim separation, subject well-framed?
4. Patch only what failed, then re-verify.

## 4. Visual Imagination (Concept-Grounded Editing)
For ambiguous or artistic prompts ("cozy cyberpunk ramen shop", "minimalist Scandinavian lamp"):
1. Optionally generate a 2D reference concept image first (using `image-generator` if helpful and no reference was provided).
2. Decompose the reference into: dominant silhouettes, color palette, key light direction, and material finishes.
3. Compare `look` captures against that mental/visual target during refinement.
