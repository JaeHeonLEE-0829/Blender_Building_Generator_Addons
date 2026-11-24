# Finite vegetation families — 0.8.80

Approved resource clause S1-L119 requires three tree families, two shrubs, two
grasses and four rocks, each with three variants. The former resource4 kit had
four kinds with three variants each; that was not the complete family contract.

This implementation uses the existing Environment scatter, brush, point IDs,
Asset metadata and combined Environment/City transaction. It adds no second
distribution or placement authority. The existing vegetation panel exposes a
family selector next to kind; all three within-family variants remain available.
Add uses the existing deterministic grid/seed stream. Replace chooses the
explicit family and can retain scale, yaw and within-family variant. Pick reads
the stored family back into the controls. Locks, manual edits, removal history,
unknown row tails and other owners' populations remain protected.

The finite catalog is broadleaf / conifer / multistem; round shrub / hedge;
tuft / reed; boulder / slab / upright blade / cluster. Each has three authored
variants and ANIME and REALISTIC geometry (33 prototypes per expression).
Family0 returns the exact previous environment-pack geometry. The historical
0.7.4/0.7.5 generators are unchanged. A new family's unit dimensions are authored
within the existing conservative horizontal protection envelopes; instances
are never shrunk to fit a parcel or bypass a collision.

## Data and compatibility

Environment1.29 / City1.2 remain. An explicit new-family edit records nested
vegetation-edit1.2 and resource5. The existing row's variant slot stores
`family * 3 + variant`; point ID remains at index6 and unknown index7+ data is
unchanged. `resource_base` records the original2/3/4 resource appearance. Reads
of legacy files do not migrate them. Previous readers reject the new resource
or edit version read-only. The resource1 single-prototype kit is not silently
reinterpreted as the newer family geometry; its existing editing remains usable.

The adapter copies actual family0 prototype objects from the matching original
resource collection, sharing their existing mesh/material data and preserving
modifiers/transforms/custom values. It does not rename or mutate original
objects. Asset identity and family/variant are stored independently of the
internal zero-padded ordering used by Collection Info. Publication validates
33 actual prototype references and order as well as the existing exact point
arrays, transforms, document-to-plan identity and reconciliation checks.

The catalog uses the existing AssetRegistry/AssetResolver, immutable exact
bindings, ground anchors, ground contact ports, clearance and measured size
ranges. No unrestricted extra decoration library is introduced.

## Evidence status

Evidence root:
`D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\vegetation-families-080`.
The staged source is `b8983659ca795ed0f598ad569d2c5d7747b042943fc3c6d32a6be9125fc479c3`.
`candidate-source.json`, raw logs and subsequent `current-validation.json`
distinguish pure, installed native, UI and render execution sources.

Pure focused31 passed; the final missing-ledger guard's focused9 passed before
the version-only bump. Installed native3 methods passed, including actual
prototype copies, staged faults and cancellation after resource allocation.
The private native UI used14 feature requests plus one layout request, not14
independent tests. It proved cursor preview/cancel, deterministic IDs, commit,
family selection and replacement, and exact Undo/Redo. Save/reopen retains the
raw pair/plan and blueprints; the previous079 reader preserves it read-only.
MCP produced whole/close renders and eight native catalog renders of66actual
prototypes. The user scene and current recovery hash stayed exact; private
processes exited, no active drafts/handlers remained, and the lease was released.

**Visual acceptance failed.** New conifer foliage is too sparse and the hedge's
card planes form an open cage instead of a dense living volume. These renders
are evidence of the defect, not a complete resource-contract pass. Resource5
geometry and immutable Asset1.0.0 are retained for compatibility; the correction
must use a new resource/Asset version. See `visual-review.json`. Two UI observation
waits exceeded the helper's30second deadline; no input was repeated and later
states confirm completion. This is not a formal performance result.

## Retained gates and limitations

The .79 wire-contact backstop blocks unsafe actual geometry and restores the
transaction. Newly proposed tree-to-wire contacts are not yet explained in the
brush preview itself; that UX gap is retained. Water-distance filtering does not
implement B2 connected water. No full performance matrix was rerun or claimed.
The historical151.7ms cancellation failure, original1s/.5s goals,400-building
stress and larger-road latency failures remain recorded. Full A/B1/B2/C/D,
fixed F/W/M and final gate remain incomplete. Seven other environments remain
disabled. The previously missing recovery file remains unrecovered; the current
recovery file is checked independently.
