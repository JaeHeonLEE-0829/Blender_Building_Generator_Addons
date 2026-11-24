# Vegetation families and exact selected-plant editing — 0.8.83

The existing brush now offers three tree families, two shrubs, two grasses and
four rocks, each with three variants. It reuses Environment points, stable IDs,
the Asset contract and combined transactions. Resource6/Asset1.1/nested edit1.3
provide the corrected foliage. Resource5/Asset1.0 and all original family0
geometry remain available unchanged; existing5 populations do not migrate on
read or edit. Original2/3/4 prototype appearance and actual user edits are kept.

Selecting a plant and applying unchanged displayed fields now retains exact
authoritative XY/Z/scale/yaw/variant values, rather than UI-rounded doubles.
Real float32-step edits remain detectable. A receipt contains a row/frame
fingerprint and displayed UI values, not another authoritative position. Legacy
procedural populations reuse the existing deterministic preparation path.
Unchanged position does not request height resampling; the existing actual
support and edit validation remain in force. Successful UI edits refresh the
receipt; stale point/frame/unknown-tail changes require explicit reselection.

## Source-qualified evidence

Root: `D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\vegetation-legacy-pick-083`.
`current-validation.json` links all execution sources and retained failures.

-083: pure5 before the version-only bump; installed native3 on final source.
  Published5 file preservation, exact no-op edits, real tiny yaw edits, native
  write cancellation/PRECOMMIT recovery and legacy procedural selection passed.
- Native UI:22 feature requests plus one layout request, not22 independent tests.
  Preview/cancel/repeat IDs, add, Undo/Redo, actual brush PICK, unchanged EDIT,
  EDIT Undo/Redo and manual-item protection under REPLACE were exercised.
- Whole/close MCP renders and six changed-family catalog renders were inspected.
  Unchanged rock geometry uses the prior native catalog evidence; it was not
  rerendered without a change. Gallery preparation is distinct from feature UI.
- Functional sample `ui-native/VegetationIntegration.blend` reopens with exact
  raw documents/plan, six buildings, three designs and778plants. Fresh plan
  generation equals the saved plan. The previous080 reader preserves6read-only.
- Source/install/ZIP377runtime files and actual installed module origins match.
  User scene1/three object links, dirty state and all observed values stayed exact.
  Current recovery SHA982217df…a27d7 stayed exact. Private jobs/handlers are zero,
  processes exited and the resource lease was released. Historical missing
  recovery remains unrecovered.

080's sparse/cage renders,081's no-change UI float failure and082's procedural
selection failure are retained. Their tests are not relabeled as083 executions.

## Remaining acceptance

Targeted conifer volume and hedge-plane defects are resolved. Conifer tier
surfaces remain conspicuous, especially under REALISTIC. Naturalistic close-up,
Cycles, full near/mid/far/grey/join and all8environment comparisons remain D
requirements. This is family availability and bounded native-flow acceptance,
not final appearance approval. The sample is not complete F/W/M.

No formal performance matrix was rerun. UI observation includes application and
verification and is not a150ms/2s or whole-event-loop pass. Historical151.7ms,
original1s/.5s and400-building failures remain. A/B1/B2/C/D and the final gate
remain incomplete; seven other environments stay disabled.

Next: audit resource6 village capture/import/bundle, independent imports and
native prototype overrides. Preserve them or block with concrete reasons;
never silently regenerate user resource geometry. Then continue remaining B1
requirements and complete fixed-sample dependencies under the active Goal.
