# Detailed entrances, painterly planting and whole-building presets

This development increment adds the following authoring paths to the existing
responsive generation job. Changes still pass through Blueprint compilation,
PlanDiff, ChangeSet, Transaction and the Blender adapter.

## Entrances

New built-in profiles use version **1.2.0** and `door.design=PROFILE`.
Apartment/Custom use framed glass leaves with transom, kick plates, safety strip,
handles and threshold. House uses recessed panels. Factory main entrances use
sectional shutters with guides and warning accents; service doors use framed
leaves. Traditional uses a lattice and paper infill.

An owned, unapplied Bevel modifier softens entrance edges. Automatic generation
does not apply the modifier. Older documents without `door.design` retain the
simple opening. The **유형별 상세 출입구** shortcut stages the upgrade.

Canopy, porch and entrance lights follow the selected facade. Porch rails leave
the stair opening clear; three steps meet the 9 cm slab top. Access clearance
includes the porch approach.

## Painterly planting

`vegetation.style=PAINTERLY` is an additional style; CLASSIC and URBAN are retained.
Three tree silhouettes, shrubs and grass use deterministic three-dimensional
cards with face-corner UVs and ellipsoid-derived custom normals. The procedural
material combines irregular leaf stamps with a three-tone palette. Two-sided
normal correction prevents card backs from reversing the canopy lighting.

The reference is Trung Duy Nguyen's
[written counterpart to the supplied Anime Tree Tutorial](https://trungduyng.substack.com/p/tutorial-blender-anime-foliage-pipeline).
The implementation uses original procedural stamps and avoids a camera dependency:
cards are distributed in 3D for inspection from multiple angles. It does not copy
the author's project files, and it does not implement the tutorial's exact
camera-facing particle pipeline.

Controls expose density, mesh quality, color palette, module scale, variation,
spacing, planters and wind amplitude. Wind is an unapplied Geometry Nodes modifier
using Scene Time; zero amplitude disables movement. Wind displacement is included
in planting clearance. Tree geometry is shared across matching variants.

The palette is art-directed with a fixed lighting direction in an editable
material graph, rather than a physically based sunlight response. Eevee and
Cycles can render the cutouts. Solid viewport mode cannot show their alpha masks.
Higher density increases transparency overdraw. Export to an engine needs a
matching cutout material/texture and wind implementation; the Blender shader and
node animation are not automatically portable.

## Whole-building presets and profile transitions

The panel separates **새 건물** profile selection from **이 건물 형식**.
Changing the latter opens a dialog with:

- Save the current whole preset, including pending UI values, then switch.
- Switch without saving a preset.
- Cancel (no Blueprint or scene change).

Confirmation starts the existing modal job automatically. Its task monitor and
cancellation remain available. A property-update callback only schedules the
dialog; it does not regenerate scene objects. Loading, synchronization and
undo/load boundaries suppress or invalidate pending dialog requests.

Profile transitions keep the building ID and common slot/component IDs. Values
still matching the old base defaults receive the new base defaults; customized
values remain. New stage dependencies and capabilities follow the chosen profile.
AUTO mode is required for profile switching. Missing bindings or external edits
block the transition before mutation. Failures/cancellation roll back.

Presets use `org.buildingcreator.building_preset` version `1.0.0`, a complete
Blueprint payload and checksum. Atomic JSON files are stored in Blender's user
CONFIG directory under `building_creator/presets`. Each save gets a unique filename;
names do not overwrite earlier presets. Unknown versions, corrupt payloads and
files over 32 MiB are rejected.

Applying a preset to an existing building rebases local IDs and references onto
the target building. Rules, distributions, profile layers, component edits, seeds,
parameters and asset bindings travel with the design. Target locks, detached
objects, explicit overrides and exact asset bindings remain protected. Custom
extension namespaces are retained. Protected components may deliberately retain
parts of the previous design.

External assets remain references: the matching registered source/version must
be available. A whole preset is an authoring-design preset, not a `.blend` archive.
It does not serialize arbitrary unmanaged scene objects or arbitrary Blender
material/modifier graphs. Keep a `.blend` for those resources.

## Non-destructive scope

The authoritative Blueprint remains editable. Generated base topology is replaced
when its parameters change; this is not an all-Geometry-Nodes construction system.
The existing semantic GN modifier transforms/tags a mesh, rather than creating
the entire building. Entrance bevels and foliage wind remain live modifiers.

External mesh, UV, normal, material and modifier changes observed by reconciliation
are not silently overwritten. Accept records explicit geometry overrides; detach
keeps an object outside regeneration. Accepted mesh UVs and custom normals now
travel in the override geometry as well. Full `.blend` preservation is still
needed for arbitrary artist-authored node graphs. Baking/export remains an
explicit separate action.

## Verification

- `tests/unit/test_design_transitions.py`: profile/default/custom-value behavior,
  identities, full preset rebasing, protected/exact asset preservation, corruption
  rejection, legacy door compatibility, facade orientation, porch access,
  deterministic card UVs/normals and bounds.
- `tests/integration/test_design_transitions.py`: actual Blender materials,
  custom normals, live wind with unchanged base mesh, shared object identity,
  transaction cancellation, save-before-switch, preset application, external-edit
  blocking and accepted mesh/UV/modifier preservation.
- `tests/integration/design_transition_gui.py`: actual event-loop dropdown →
  save dialog → Escape and dropdown → confirm → automatic job, using Blender's
  event simulation in an isolated factory-startup process.
- `tests/integration/design_gallery.py`: isolated Cycles renders of all four
  entrance families and two views of the planting variants, plus an editable
  `.blend`. These are presentation scenes, not changes to the user's open file.

Local evidence is under `dist/design-upgrade-20261020/` and
`dist/design-transition-ui-20261020/`.
