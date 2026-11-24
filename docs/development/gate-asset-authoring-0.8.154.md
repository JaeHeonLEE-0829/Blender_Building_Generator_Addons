# Explicit gate vertex-group authoring (0.8.154)

The existing user Asset inspection panel can select actual source vertex groups
for left/right swing leaves or a sliding leaf. Every source vertex must belong
to exactly one selected group with weight 1. Evaluated vertex/face order and
positions must match the original mesh before group indices are captured; the
tool does not apply modifiers or change the source. Preview validates motion
groups and continuous sweep, and registration rechecks the source and groups.
Users must author suitable vertex groups themselves; this does not infer hinges.

One isolated Blender native test exercises both gate kinds, a late group edit
block and registration. Its thumbnail renderer was deliberately mocked; no
thumbnail render or actual screen interaction was performed. The initial test
driver omitted addon registration and failed before setup; it is retained in
the evidence directory. Tests used functional source before metadata changed.
Undo/Redo, save/reopen and full gate workflow remain unverified.

Installed 0.8.154 was reloaded through MCP with source/install/ZIP equality and
unchanged user scene/resource snapshots. Evidence:
`D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\gate-authoring-0154`.
