# User swing and slide gate Assets (0.8.153)

An existing swing or slide gate can use an explicitly selected copied user mesh
with matching semantic, exact endpoint ports, ground origin, dimensions,
material resources and versioned per-vertex motion groups. Its open and closed
meshes are generated from those groups with the existing gate ID and settings.
The whole swept mesh bounds expand the existing protected clearance rectangle;
the same parcel, ground, protected sites, other access paths and vegetation
checks apply. The opened mesh must leave 2.1m around the actual chosen access
crossing. The expanded bound is shown in preview. Bounds are conservative and
may reject a geometrically safe configuration; no protected data is moved.

Asset extension 1.5 makes older readers read-only. The exact immutable asset,
materials and history follow the existing fence/village mapping and real mesh
verification. Shared gates remain blocked by the existing shared-boundary
contract. Separate authored motion groups are mandatory; no rig or hinge is
inferred. Non-orthogonal corners and asset-history export remain incomplete.

Focused pure tests cover continuous swing extrema, slide, cross-group rejection,
2.1m obstruction, imported records and old-reader behavior. An isolated Blender
operator test applies both gate kinds, changes opened to closed and verifies
reconciliation. Its initial synthetic material fixture failed Blender's exact
shader round trip; the corrected test captures a real Blender material and
passes, and both runs remain in evidence. Tests ran on functional source before
the release metadata bump. Screen input, renders, Undo/Redo and .blend reopen
remain unverified.

Installed 0.8.153 was reloaded through MCP with source/install/ZIP equality and
unchanged user scene/resource snapshots. Evidence:
`D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\gate-user-assets-0153`.
