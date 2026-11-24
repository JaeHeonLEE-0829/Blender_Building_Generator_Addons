# Restore a retained fence Asset (0.8.150)

The fence panel now lists the selected physical part's retained Asset history.
The user explicitly selects an asset ID/version and previews its restoration;
the existing fence transaction validates actual scene edits, support, shared
owners and the unchanged inputs before commit. Replacing the current copied
Asset retains that Asset in history as well. No Asset registry modification is
required and source records are not deleted.

An isolated Blender operator test exercised replacement, default reset,
history preview/cancel/commit and reconciliation, on functional source before
release metadata changed. It did not drive actual screen input or verify native
Undo/Redo, .blend reopen or a render. Asset export and removing fences with
retained history remain unimplemented. The installed 0.8.150 reload checked
source/install/ZIP equality and preserved user scene/resource snapshots.

Evidence: `D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\fence-history-restore-0150`.
