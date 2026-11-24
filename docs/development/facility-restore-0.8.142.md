# Explicit restoration of retired copied facilities (0.8.142)

The facility panel can select an archived facility in a selected region's
village and preview its restoration. The same facility ID, asset, replacement
history, and unknown fields are restored. The archive entry is removed only in
the same committed document transaction. Existing geometry, surface, collision,
actual-object and reconciliation checks remain in force.

Restoration is blocked when the original region, owner, ground, or frame does
not match, or the facility ID is already active. Imported village archives retain
historical source IDs, so restoration there is currently blocked rather than
guessing a mapping. Resource export, explicit safe imported-reference mapping,
interactive UI verification, Undo/Redo, renders and .blend reopening remain open.

One focused pure test verifies restore, duplicate IDs, saved records, and
imported-reference blocking. An isolated Blender operator test verifies
deletion, failure rollback, restoration preview/cancel/commit, and preserved
source material and asset; it ran on functional source before version metadata
changed. It is not a screen-input test. Installation of 0.8.142 was reloaded in
the running Blender, with all source/install/ZIP bytes and the user scene and
resource snapshot verified.

Evidence: `D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\facility-restore-0142\native\result.json`, `stage-0142.json`, `user-reload-0142.json`.
