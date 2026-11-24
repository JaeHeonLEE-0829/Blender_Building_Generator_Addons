# Fence panel Asset inspection and material check repair (0.8.144)

The fence panel can inspect an explicitly selected registered BOUNDARY.PANEL
asset against an existing independent or shared fence panel. It validates the
actual copied mesh, exact length, existing protected width and height, material
resources, ground origin and two opposed +X end ports without resizing the asset
or changing the document. The UI explicitly says this is inspection only.
Actual replacement, corner/post/end/gate assets, and lifecycle support remain
unimplemented.

An initial native test exposed a pre-existing transaction failure: fence and
yard post-apply material verification used a four-element lookup key while the
adapter now stores five elements including `reuse`. Both checks now use the
actual key and still compare all real object materials and slots. The first
failed fence fixture and an independently reproduced existing fence test remain
in the evidence directory. After correction, existing three-kit fence
create/edit/delete, yard rollback, and the new registered-asset inspection
operator tests passed in isolated Blender. Three pure candidate checks passed.
These ran on functional source before the version metadata bump. Screen input,
render and integration gates were not claimed.

The installed 0.8.144 was reloaded through MCP; source, install and ZIP bytes
matched and user scene/resource snapshots matched. Evidence:
`D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\fence-asset-inspect-0144`.
