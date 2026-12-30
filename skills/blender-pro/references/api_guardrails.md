# Blender 4.x / 5.x API Guardrails & Pitfalls

Quick reference to prevent common `bpy` runtime errors across Blender 4.x and 5.x.

## 1. Never Rely on `bpy.ops` When Data-Level API Exists
- `bpy.ops` depends on active window/area/selection context and fails with `RuntimeError: Operator ... poll() failed, context is incorrect` when run remotely or headless.
- Prefer:
  - `bpy.data.meshes.new()` + `mesh.from_pydata()` or `bmesh.new()`
  - `bpy.data.objects.new(name, data)` + `collection.objects.link(obj)`
  - `bpy.data.objects.remove(obj, do_unlink=True)`
  - `mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))`

## 2. Localization-Safe Node Lookups
Blender UIs may be set to non-English languages (e.g., Thai, Japanese, Chinese), which translates node `.name` and `.label`.
- **NEVER** do `mat.node_tree.nodes["Principled BSDF"]`.
- **ALWAYS** look up by `.type`:
  ```python
  bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
  bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
  ```

## 3. Blender 4.x / 5.x Breaking Changes to Watch
| Legacy (<= 3.6) | Modern (4.x / 5.x) |
|---|---|
| `mesh.use_auto_smooth = True` | Removed in 4.1+. Use `mesh.polygons.foreach_set("use_smooth", ...)` or Smooth by Angle modifier. |
| `bsdf.inputs["Specular"]` | `"Specular IOR Level"` |
| `bsdf.inputs["Subsurface"]` | `"Subsurface Weight"` |
| `bsdf.inputs["Transmission"]` | `"Transmission Weight"` |
| `bsdf.inputs["Clearcoat"]` | `"Coat Weight"` |
| `bsdf.inputs["Emission"]` | `"Emission Color"` + `"Emission Strength"` |
| `bsdf.inputs["Sheen"]` | `"Sheen Weight"` |
| `scene.render.engine = "BLENDER_EEVEE"` | May be `"BLENDER_EEVEE_NEXT"` in 4.2–4.x or `"BLENDER_EEVEE"` in 5.x. Always wrap in `try/except TypeError`. |
| `node_tree.inputs.new(...)` (GeoNodes) | Use `node_tree.interface.new_socket(name=..., in_out="INPUT", socket_type=...)` — or use **`nodebpy`**! |
| `mod["Socket_2"] = val` (GeoNodes mod) | In Blender 5.2/5.3+, prefer `mod.properties.inputs["Name"].value` — use `bl.set_gn_input(mod, name, val)` for version safety! |
| `scene.use_nodes` + `scene.node_tree` (Compositor) | In Blender 5.0+, compositor uses `scene.compositing_node_group` — use `bl.add_compositor_glare()`! |
| Reading `uv_layer.name` after `bm.to_mesh(mesh)` | **CRASHES Blender 5.x** (stale attribute pointer). Always re-fetch `mesh.uv_layers.active` after `bm.to_mesh()`. |

## 4. Dynamic Enum Discovery
Never guess enum identifiers; inspect `bl_rna`:
```python
[i.identifier for i in bpy.types.RenderSettings.bl_rna.properties["file_format"].enum_items]
```

## 5. Safe Error Reporting Wrapper
Wrap complex `execute_blender_code` scripts in `try/except`:
```python
import traceback
try:
    # build logic
    pass
except Exception as e:
    print("ERROR:", e)
    traceback.print_exc()
    raise
```
