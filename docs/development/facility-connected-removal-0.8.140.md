# Connected facility removal guard (0.8.140)

Explicit removal of a facility now checks both endpoints of existing utility
spans before attempting deletion. It rejects the operation with the facility
and span IDs, preserving the Environment and City documents. Replacement uses
the same check as before. This is a safety improvement, not support for removing
copied user facilities: their deletion remains blocked until the asset and its
history can be retained across village capture, import, and removal.

Two focused pure tests covered removal at both endpoints, unchanged documents,
and the existing connected-pole replacement guard. They ran before the release
version metadata change; the functional code was the same. Installed 0.8.140
was reloaded in the existing Blender through MCP, and source, installation,
and ZIP file sets and bytes matched. The user scene and resource snapshot were
unchanged. No actual UI operation, render, Undo/Redo, or saved-file reopening
was performed for this change. This does not complete B1 or the wider goal.

Evidence: `D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\facility-retire-0140\stage-0140.json` and `user-reload-0140.json`.
