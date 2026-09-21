# Building derivative export

`building_creator.blender.adapters.export.export_building(scene, building_id,
path, format, diagnostics)` exports one managed building through a preparation
adapter. Supported formats are `BLEND`, `FBX`, `GLB`, `FBX_UNREAL`, and
`FBX_UNITY`. The output extension must match the format. The Unreal FBX preset
uses forward -Y/up Z; the Unity preset uses forward -Z/up Y. GLB uses glTF's
standard Y-up conversion. Blender geometry uses meters.

Preparation runs on Blender's main thread. It evaluates modifiers and supported
collection/Geometry Nodes instances into a temporary scene. Only objects with
the requested building ID and valid component IDs are included; duplicate
component ownership is rejected. Meshes, curves, surfaces, text, metaballs,
lights, and empty transform anchors are supported. Animated rig export is not a
building preparation feature; unsupported managed object types are rejected.

Every derivative carries building/component identity, semantic role, detached
state, and a source Blueprint text hash when a Blueprint exists. These are
export metadata, not new canonical project state. Instances additionally carry
an export-local index. Object display names are never used to select ownership.

The source scene, selection, active object, original meshes, modifiers, and
Blueprint Text remain intact. Output is a baked derivative; it does not contain
a second authoritative Blueprint. The native `.blend` contains the prepared
scene and its dependency data. External image references in native output use
absolute paths so moving the temporary output does not invalidate them. FBX
embeds supported images; GLB packages supported glTF material/image data.
Engine material conversion remains subject to Blender's exporter support.

Writers create a temporary artifact beside the destination. A finished result
and nonempty file are required before replacing the destination. The current
authoring `.blend` cannot be overwritten by this operation. Temporary objects,
meshes, lights, scene, and files are removed on success and failure. Failures
produce `BC.EXPORT.FAILED` and propagate to the caller; silent no-output results
are failures. Begin/preparation/completion events share one diagnostic context.

Code plugin integration may register an export adapter using a unique
`plugin:format` name, an extension, and a writer callback. Registration and
removal occur on the main thread. The callback receives only the derivative
scene and temporary destination and returns `{'FINISHED'}` on success. It must
produce a single artifact and must not modify unrelated Blender IDs or create
external sidecars. Public SDK adapters can delegate to this Blender-boundary
registration interface; generators have no export dependency.

Run the real export regression suite with:

```text
blender --background --factory-startup --python tests/integration/test_export.py
```

The suite verifies actual native/FBX/GLB artifacts, FBX import and native library
round trips, stable metadata, evaluated modifiers, canonical source preservation,
failure cleanup, missing-output detection, main-thread enforcement, and refusal
to replace the current authoring file.
