# Orthogonal user fence corners (0.8.151)

The explicit copied fence Asset workflow can select a CORNER. It derives the
unique incoming panel and outgoing edge in the corner's existing local frame,
supports orthogonal joins, and validates two distinct authored ports at the
actual neighboring endpoints with outward directions. It preserves part IDs,
source bytes, materials, history and shared existing transaction checks. A
missing/ambiguous incoming panel, non-orthogonal join, sloped support, clipped
seam, unmatched port or protected object is blocked. The 1.4 extension version
makes older readers read-only; imported villages retain the mapped part.

A focused pure test covers real neighboring endpoints, wrong-port blocking,
import and old-reader behavior. An isolated Blender operator test applied a
flat corner and reconciled the result on functional source before the version
metadata bump. Actual screen input, renders, Undo/Redo and .blend reopen remain
unverified. Non-orthogonal corners and user gate Assets remain future work.

Installed 0.8.151 was reloaded through MCP with source/install/ZIP equality and
unchanged user scene/resource snapshots. Evidence:
`D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\fence-corner-0151`.
