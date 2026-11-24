# Copied facility retirement (0.8.141)

Removing a copied facility retains its complete, exact facility value, copied
asset, previous replacement records, and unknown fields under the owning
village. The snapshot is not an active scene object. The delete preview names
the retained facility and explains the current recovery limitation. The
existing transaction and actual-object observation protect the deletion.

The public document advances to Environment 1.34 only when a snapshot is
created. An older 0.8.140 reader treats it as read-only. Village capture and
repeated independent imports preserve the snapshot; village deletion is blocked
while retained records exist. Future or malformed archive formats are read-only.
There is currently no UI to recover or export an archived facility, so this is
not a complete asset lifecycle. Protected and directly modified scene objects
remain protected; a connected utility span still blocks removal.

Validation on functional source before the release version bump: 42 focused
pure tests, plus a later focused test for repeated imports, preserved replacement
history and old-reader behavior. An isolated Blender operator test performed
replacement, removal preview, cancel, injected persist failure, actual commit,
and document/resource checks. This was operator automation, not a screen UI
demonstration. Undo/Redo, real UI, rendering, and .blend save/reopen were not
tested for the change. Installed 0.8.141 was subsequently reloaded through MCP;
source, ZIP and installed bytes matched, and user-scene snapshots matched.

Evidence: `D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\facility-retire-0141\native\result.json`, `stage-0141.json`, and `user-reload-0141.json`.
