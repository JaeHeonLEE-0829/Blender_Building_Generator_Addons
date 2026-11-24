# Fence panel replacement history (0.8.147)

An explicitly selected copied panel can be replaced again or reset to its
default kit panel. Both operations use the same preview, shared-owner checks,
actual-object observation and transaction as the first replacement. Prior
immutable copied Assets are retained under the fence in a versioned history;
equal IDs and versions with different bytes are rejected. Village imports map
the history to the same checked physical part correspondence. An older reader
that does not understand history treats the document as read-only.

11 focused pure tests covered replacement, reset, history import and prior-reader
compatibility. An isolated Blender operator test covered the same sequence,
preview cancellation, source preservation and reconciliation on functional
source before version metadata changed. Screen interaction, Undo/Redo, .blend
reopen and rendering remain unverified. Existing limitations remain: retained
history cannot yet be exported/recovered or discarded, so deleting its fence
is blocked; only level panel Assets are supported, with other part types open.

The installed 0.8.147 was reloaded through MCP with source/install/ZIP equality
and unchanged user scene/resource snapshots. Evidence:
`D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\fence-panel-history-0147`.
