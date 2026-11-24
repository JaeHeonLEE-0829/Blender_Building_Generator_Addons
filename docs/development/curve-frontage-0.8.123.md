# Curved road frontage — implementation checkpoint 0.8.123

Existing frontage UI and parcel/site authority now support creating polygon parcels along the selected curved road segment. The generated boundary follows all adaptive road-edge samples. The frontage record stores stable road and segment IDs, control points, curve handles, and endpoint miters; changed curves or adjacent tangent geometry are rejected instead of guessed. Manual and seeded automatic building placement use the explicit saved road-edge entry. No building is resized or silently replaced.

Environment 1.32 and frontage 1.2 record this additional binding. Previous readers retain the raw document as read-only. Unknown binding data is retained when the binding is unchanged; a binding change whose unknown data cannot be safely interpreted is blocked. Independent village import remaps identifiers without coupling designs or references. The existing full-resolution boundary limit of 128 polygon points is enforced with a reason, never by simplification.

Curved target selection in the explicit frontage reconnection tool and whole-parcel movement on a curved frontage are currently blocked; they still require implementation. Other A–D work and integrated UI, render, save/reopen, undo/redo and fixed-scene acceptance remain outstanding. These development checks do not establish performance compliance or completion of B1.

Focused checks: 17 pure tests on the functional source before the release metadata bump, plus one private Blender 5.2.3 operator/transaction preview, cancel, injected pre-commit rollback, apply and reconciliation check on the same functional source. Initial native test first found a UI indentation error, corrected before passing; a subsequent fixture correctly blocked a road edit colliding with vegetation, so the final road was prepared as fixture rather than weakening protection. No interactive UI or MCP render is claimed by these checks.

Evidence: D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\curve-frontage-0123\current-validation.json
