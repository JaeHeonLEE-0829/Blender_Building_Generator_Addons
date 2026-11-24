# Copied fence posts and ends (0.8.148)

The existing explicit fence part inspection, replacement, reset and retained
history now also accept matching BOUNDARY.POST and BOUNDARY.END assets. A
versioned 1.2 fence asset extension signals the wider contract; older readers
make it read-only. Exact dimensions, protected bounds, opposed +X ports,
material resources, stable component identity and level support remain
required. Corner and animated gate Assets are not yet supported.

Twelve focused pure tests cover both types and older-reader behavior. A
separate Blender operator test applied a flat post Asset; END application is
tested only in pure code. The first native attempt correctly blocked a post on
uneven terrain; the fixture had no flat END and that native case remains
unverified. The failed attempts are retained. Tests used functional source
before the release metadata bump. Actual screen input, render, Undo/Redo and
.blend reopening remain unverified.

The installed 0.8.148 was reloaded with source/install/ZIP equality and user
scene/resource snapshots unchanged. Evidence:
`D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\fence-kit-parts-0148`.
