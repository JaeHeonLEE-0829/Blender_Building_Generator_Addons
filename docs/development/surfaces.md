# Surface system 2 and foliage silhouettes

The old wall shader combined color contrast and bump strength, used very small
brick repeats, and provided only plaster and brick. Its NPR choice quantized a
noise texture rather than illumination. The new path separates source texture,
physical module size, color contrast, surface relief, weathering and toon light.

## Compatibility and authoring

`material.surface_version=2` opts into the new material builder. New built-in
profiles use version 1.3.0 and plaster; old Blueprints without the field still use
version 1. The Surface page's Brick/Plaster/Concrete/Wood presets explicitly stage
version 2, and Apply uses the normal PlanDiff/ChangeSet/Transaction path.
Merely loading an older file does not upgrade its surfaces.

The existing `material.texture_scale` and `material.texture_strength` retain their
legacy meaning. Version 2 uses width/height in metres, joint width, color contrast,
relief depth, variation and rotation. Brick, stone and tile have recessed mortar,
not raised mortar. Height changes are shader bump, not destructive displacement.
UV uses the authored `BC Surface` metre UVs. Object mode selects a local projection
by face normal; Triplanar blends three projections. Generated coordinates retain
their normalized bounding-box meaning, so they are not a metre-scale mode.

Texture-only edits retain object identity, mesh topology and authored UVs. Surface
UV names and trim attributes are included in reconciliation. Accepted trim-strip
edits are stored in the explicit geometry override. Missing image files fail the
transaction and restore the existing building. Exact material assets continue
using their authored appearance, without the built-in wall finish.

## Source choices

- Smooth, plaster, concrete, brick, stone, wood and tile are editable procedural
  graphs. The six Surface gallery samples demonstrate their different scales and
  patterns.
- Image uses a required sRGB color map and optional linear roughness, tangent
  normal and height maps. Color and data uses of the same file get independent
  Blender Image datablocks. Image colors are used directly rather than being
  multiplied by the wall palette. These maps use `BC Surface` UVs.
- Trim uses evenly spaced horizontal strips in one supplied image. The default
  six rows, from bottom to top, are wall, frame/structure, roof/slab, door, metal,
  and paving/planters. A configurable inset prevents sampling neighboring strips.
  Opaque architectural roles share one material; glazing, foliage and external
  exact material assets retain their own materials. This is not an arbitrary
  rectangle atlas packer or a one-material conversion of every object.

Strip assignments are per-face `surface_trim_rows` in the GenerationPlan and
`bc_trim_row` in the realized mesh. Generated geometry remains independent of bpy.
The shader repeats within each strip; the underlying metre UVs are preserved.
External file paths remain references in presets. They are not automatically
embedded in preset JSON or exported as a ready-to-use game-engine atlas.

After editing an external texture file, **Read changed texture files** stages a
content revision. Apply then reloads the changed source. Observational fingerprints
also include loaded image pixels and color space, detecting direct image painting.
Large image maps make these fingerprints more expensive.

## Stylized illumination

PBR and Hybrid retain Principled shading with separate source channels. NPR uses
the source color multiplied by a configurable number of illumination bands.
Art lighting uses an editable fixed direction and works in Eevee and Cycles.
Scene lighting uses Diffuse → Shader to RGB and requires Eevee. Applying that
choice in a non-Eevee scene fails explicitly; switching renderer afterward still
requires choosing Art lighting or a non-NPR material.

References inspected for this change:

- Comfee Mug, [Turning Photo Realistic Textures into Anime Style Shaders in Blender](https://www.youtube.com/watch?v=5ajQHT6SIqM):
  separating source color/normal information from stylized illumination.
- Agustin Hönnun, [BUILD Large 3D Models Using Just 1 Material!](https://www.youtube.com/watch?v=INSWBAWP0_Q):
  modular surfaces sharing a trim sheet.
- [Blender texture coordinates](https://docs.blender.org/manual/en/latest/render/shader_nodes/input/texture_coordinate.html)
  and [bump mapping](https://docs.blender.org/manual/en/latest/render/shader_nodes/vector/bump.html).

These are independently authored implementations, not copies of the videos'
project files or texture assets.

## Foliage version 2

Painterly foliage now uses tapered lance-shaped leaves with asymmetric bends,
small serrations and irregular sprig placement. Card rotation, size and canopy
radius vary deterministically, leaving gaps instead of an ellipsoidal scalloped
edge. Grass blades taper to sharp ends. The existing custom-normal shading,
two-sided cutouts, shared meshes and live wind remain.

The geometry evidence and brush material markers advance to version 2. Existing
realizations remain unchanged until an explicit regeneration. Low quality and
density controls still bound the number of cards. Fine leaves need material or
rendered viewport shading; solid mode cannot show alpha cutouts.

## Verification

`tests/unit/test_surfaces.py` checks input rejection, compatibility, deterministic
trim assignments and topology preservation. `tests/integration/test_surfaces.py`
checks actual Blender graphs, source color spaces, image-paint detection, shared
trim materials, accepted strip overrides, UV preservation and failed-image
rollback. Existing material, urban design, UI and design-transition tests cover
the surrounding workflows. `surface_gallery.py` renders a saved copy of the
current building and six standalone material swatches.
