# Sloped user fence panels (0.8.149)

Explicit user panel replacements now use the selected existing fence mode on
non-flat supports. FOLLOW applies the same linear height shear as the built-in
panel; STEP raises the unchanged panel to the maximum sampled support level.
Topology, UVs, source bytes and material records remain unchanged, and custom
normals are transformed by the inverse transpose. Existing grade and ground
contact checks still apply. Posts and ends remain flat-only.

The behavior is enabled only for a new explicit 1.3 binding mode. Old copied
panels retain their earlier exact realization; an older reader treats the new
extension as read-only. Village import remaps the corresponding part IDs.

Thirteen focused tests and later targeted tests cover FOLLOW/STEP coordinates,
custom normals, legacy behavior, import and previous-reader compatibility.
An isolated Blender operator test applies a non-flat FOLLOW panel and checks
reconciliation. STEP and custom normals were checked in pure code only. Tests
used functional source before release metadata changed. Screen interaction,
render, Undo/Redo and .blend reopen remain unverified.

The installed 0.8.149 was reloaded through MCP with source/install/ZIP equality
and unchanged user scene/resource snapshots. Evidence:
`D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\fence-panel-slope-0149`.
