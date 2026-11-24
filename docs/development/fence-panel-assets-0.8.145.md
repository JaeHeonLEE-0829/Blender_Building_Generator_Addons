# Copied panel replacement (0.8.145)

An explicitly selected existing fence panel can be replaced with an inspected
user Asset through a preview and the existing Environment transaction. The
physical component ID is retained, the exact source asset and material records
are stored in the owning fence, and the plan realizes their mesh without
resizing. Current support is a level panel with matching exact length, protected
width/height, material resources, and end ports; clipped seams and sloped
supports are blocked. A shared fence requires explicit confirmation of all
member parcels. The preview shows the affected fence, parcel and component IDs.

Environment 1.35 signals the new public binding; 0.8.144 readers are read-only.
Directly edited Blender mesh and user attachments remain protected, and actual
mesh, custom material/UV/attributes and reconciliation remain checked. Ordinary
fence deletion already blocks the attached copied-asset extension rather than
discarding it. Replacing a second time, explicit detachment/resource recovery,
village import of copied panels, and mapped topology changes remain incomplete
and are blocked when the existing reference cannot be preserved. Other fence
parts and gate user Assets remain future work.

35 focused pure tests and an additional shared-parcel test ran on functional
source before the release metadata change. They cover a single changed plan
component, shared confirmation and old-reader behavior. A separate Blender
operator test covers inspection, preview, cancel, injected persist failure,
actual panel application, reconciliation, direct mesh edit blocking and source
material preservation. Shared replacement was tested in pure code only. Screen
input, Undo/Redo, .blend reopen and render remain unverified. The installed
0.8.145 reload verified source/install/ZIP bytes and preserved the user scene.

Evidence: `D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\fence-panel-replace-0145`.
