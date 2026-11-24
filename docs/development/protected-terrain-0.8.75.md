# Explicit protected-pad terrain conformity — 0.8.74 / 0.8.75

The ground panel can explicitly preview and apply protected-pad boundaries to a
selected generated terrain. Fractional and rotated pad edges become finite
cuts in the actual terrain triangles. Site heights, buildings, roads, plants,
IDs and authored records remain unchanged. Neighbouring support conflicts
continue to block the operation. Old documents do not migrate on read.

This is Environment1.28 / terrain surface4. Existing framed owned TERRAIN is
supported. External, copied, linked and applied surfaces are not converted;
dependent links, locks and edits are explicit blocks. An older0.8.73 reader
retains the new document read-only. City and BuildingBlueprint remain the
existing authorities; publication uses the existing combined transaction.

Pure checks cover finite fractional/rotated/concave boundaries, deterministic
site order, area, tile seams, legacy read behaviour and existing ground modes.
Native checks cover two fractional occupied pads, unchanged native scatter
and City, locks/direct edits, staged failure/cancel/persist restoration and an
injected10micrometre native-coordinate discrepancy. The actual production
panel was operated through private-window events over MCP; no OS input or
focus changes were used. Both saved specimens reopen with exact raw documents,
plans, Blueprint sources and native reconciliation.

Execution sources are deliberately separate:

-21pure checks used807fa61314ae… before the version-only0.8.74 bump.
-Five distinct native changed-path methods passed at689da6ad6aa6… . The initial
  five-method run retained one test assertion error: it expected the inner
  ValueError instead of the transaction wrapper. Only that assertion was fixed
  and the one method rerun, at identical runtime bytes.
-0.8.74 actual UI covered preview/cancel/apply and native Undo/Redo.
-0.8.75 changed only version and preview ID presentation. Its actual UI covered
  individually visible IDs, a native-lock block, preview and apply. Final MCP
  overview/close renders and two-specimen reopen used installed0.8.75.

The final specimen contains32m terrain, two houses sharing one design and15
frozen plants. Actual pad-plane errors were at most2.981e-7m. It is not a full
F/W/M, visual or performance acceptance scene.

The previous odd-edge occupied-road case is still blocked: its conversion also
changes protected access support outside the pad. That retained failure is not
overwritten by the positive pad-only specimen. Joint terrain/access conformity
and general movement limitations remain followup; thresholds were not relaxed.
Inter-village roads/water, remaining A–D gates and historical performance
failures remain open. Seven other environments remain disabled.

Records, exact execution hashes, stage-specific failures, UI, renders and
restoration proof:
`D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/terrain-pads-075/current-validation.json`.
The sibling terrain-pads-074 folder retains intermediate evidence.

Installed0.8.75, working source and ZIP371files match. User scene, native IDs,
preferences, selection, dirty state and current quit.blend are preserved.
The historically missing recovery file remains unrecovered. No commit/push.
