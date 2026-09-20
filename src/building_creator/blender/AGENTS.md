# Blender Boundary Local Rules

- This is the primary home for `bpy`-specific implementation.
- Convert between Blender types and Core value objects at the boundary.
- Do not make Blender object names persistent identity.
- Avoid long-lived bpy ID references across load/undo/redo; resolve through bindings/stable IDs.
- Blender data mutation must respect transaction, preview, rollback, and main-thread scheduler contracts.
- Managed modifiers/nodes must not silently overwrite unrelated user data.
