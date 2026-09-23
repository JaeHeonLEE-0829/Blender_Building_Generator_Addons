# Building Creator

Complete the user's requested scope autonomously; resolve routine choices yourself.
Read relevant code, tests and docs as needed, not a mandatory document chain.

Blueprint is authoritative. Core/generators stay independent of bpy; scene writes
use the transaction/Blender adapter. Preserve user edits, stable IDs and persisted
compatibility. Architecture reference: `ARCHITECTURE.md`.

Verify changed behavior with appropriate tests; broaden or repeat only for a
concrete concern. Commands: `docs/development/verification.md`. Report actual
results and untested limits briefly in Korean. Preserve unrelated work; no force push.

No required plans, progress files, comment checkpoints, skill loading or subagents.
