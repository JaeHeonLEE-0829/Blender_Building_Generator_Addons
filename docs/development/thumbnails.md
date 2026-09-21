# Thumbnail rendering

`blender.adapters.thumbnails.render_thumbnail(source_object, asset_metadata,
output_path=None)` renders a PNG and returns its Path. Call it on Blender's main
thread. It validates frozen asset metadata and uses `assets.thumbnail_cache_key`
with renderer settings, Blender version, source evidence, and any camera context.
Cached PNGs have SHA-256 manifests; corrupt/incomplete entries render again.

The default cache lives under the user's local application-data/cache directory,
in `BuildingCreator/thumbnails`, outside the repository. An explicit output path
receives an atomic copy and must end in `.png`. Rendering uses a temporary scene,
evaluated mesh copy, independent camera, lights and world. Source objects,
transforms, modifiers, materials, current scene and selection are not edited.
All temporary scene datablocks are removed in `finally`, including failure paths.

AUTO_STUDIO supports WINDOW_FRONT, PROP_3Q, PROFILE_SIDE, MATERIAL_SPHERE and CUSTOM.
MATERIAL_SPHERE requires a material on the source object's active material slot.
CUSTOM requires finite `camera_position` and `target` vectors in the asset's
`extensions.org.buildingcreator.thumbnail` object. That object also accepts integer
`size` (32–2048, default 256) and `samples` (1–256, default 16).

CAMERA copies the current scene camera projection and transform. VIEWPORT copies
the active 3D View region's view and requires that context; headless invocation
fails explicitly. USER_IMAGE reads `thumbnail.path`, uses Blender image decoding,
and converts/scales a private image copy to PNG. It requires an existing image.

The studio uses CPU Cycles, a fixed seed, one render thread, fixed color management,
and no denoising. Volatile PNG text/timing chunks are removed, since Cycles embeds
elapsed time even when visible stamping is disabled. A forced cache rebuild is
tested for byte-identical PNG output. Render settings/version form part of the cache key. Pixel identity
across different Blender builds or CPU platforms is not promised.

Run `blender --background --factory-startup --python-exit-code 1 --python
tests/integration/test_thumbnails.py` to verify all five studio profiles, CAMERA,
USER_IMAGE, cache hits, source preservation, nonempty images, and failure cleanup.
The test uses 96×96 pixels and four samples. VIEWPORT requires an interactive Blender
3D View and is checked for explicit missing-context rejection in headless tests.
