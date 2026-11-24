# Imported village copied panels (0.8.146)

Village attachment import maps copied-panel keys using the existing checked
one-to-one old/new physical part correspondence. Asset and material records
remain exact deep copies. Missing or duplicate part correspondence blocks the
import. Independent imports receive independent fence/component IDs. Shared
fences retain both parcel references and one physical panel realization.

Two focused pure tests cover repeated independent import and a shared fence.
An isolated Blender test prepares a fence, applies a copied panel through the
operator, captures and merges the village, realizes the imported panel, and
checks reconciliation and the source record. The merge itself was a scripted
fixture operation, not an interactive browser demonstration. The test ran on
functional source before release metadata changed. Screen input, Undo/Redo,
.blend reopen and renders remain unverified.

The installed 0.8.146 was reloaded with source/install/ZIP byte equality and
user scene/resource preservation. Copied-panel re-replacement and removal,
sloped or clipped panels, other part types and full asset lifecycle remain open.
Evidence: `D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\fence-panel-import-0146`.
