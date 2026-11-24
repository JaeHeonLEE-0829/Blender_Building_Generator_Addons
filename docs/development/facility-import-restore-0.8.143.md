# Restoring retired facilities after village import (0.8.143)

Village import retains the exact retired facility snapshot and separately stores
the instance-ID mapping that the import itself already established. Repeated
imports compose that mapping and allocate independent facility IDs. The user
chooses the region and retired record; the preview displays original and target
facility IDs. Restoration validates the mapped region, ownership, ground, frame,
road references, actual surface and collision checks. It blocks unknown facility
fields and extensions whose references cannot safely be mapped, preserving the
snapshot. Asset-provider data and the replacement history remain unchanged.

The mapping is a versioned extension, not a second placement authority. Older
readers preserve it as unknown data and cannot restore snapshots whose original
ownership no longer matches. Unknown mapping versions make the document
read-only. Explicit export of archived resources remains unimplemented.

34 focused pure tests included two sequential village imports, original snapshot
and replacement history preservation, mapped ID independence, and an opaque-data
block. An isolated Blender operator test used an explicitly prepared mapping to
exercise preview and actual commit; village import itself was tested in the pure
test, not via native screen input. Real screen input, render, Undo/Redo, and
.blend save/reopen remain unverified. The installed 0.8.143 reload verified all
source/install/ZIP bytes and preserved the user scene and resources.

Evidence: `D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\facility-import-restore-0143\native\result.json`, `stage-0143.json`, `user-reload-0143.json`.
