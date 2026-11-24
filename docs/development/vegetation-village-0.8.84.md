# Village grouping preserves forward-compatible vegetation — 0.8.84

The existing GROUP command now carries every unknown point field after the
stable row ID into the village-local row. Previously it retained only the seven
known fields, silently dropping future data. No new authority or format was
introduced. Position conversion, original variant/scale/yaw/ID and the existing
capture/merge/combined transaction remain in use.

Evidence: `D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\vegetation-village-084\current-validation.json`.

- Three focused pure checks passed before the version-only bump; one installed
  native test passed on final source. PRECOMMIT restores exact raw documents and
  all resource IDs; grouping/capture/two independent imports retain all tails.
- Native UI has two layout and six feature requests, not eight independent
  tests: open GROUP, cancel, repeat/confirm, Undo and Redo. All37 authored points
  retain family/variant/scale/yaw/tails at every observation. Cancel/Undo restore
  exact raw strings; Redo restores identical grouped data.
- Actual MCP Eevee whole/close renders were inspected. The saved small32m
  `ui-native/FamilyExtensions.blend` reopens with exact raw documents/plan/tails,
  fresh plan equality and native reconciliation. This fixture is not F/W/M.
- First UI startup hit a read-only panel-category property before any input.
  Its evidence remains; only the fixture driver was corrected.
-377runtime files match source/install/ZIP; all loaded modules come from the
  installed folder. User scene/dirty state/resources and current recovery hash
  are unchanged. Private processes exited and the resource lease was released.

No unrelated performance suite or formal p95 claim. Historical failures, full
visual acceptance and A–D/full fixed-scene gates remain incomplete. Next audit:
native prototype user edits through portable village capture/fresh import.
