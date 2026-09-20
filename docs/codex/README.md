# Codex Instructions

This directory is the detailed operating manual for Codex implementation work in this repository.
It complements, but does not replace, the automatically discovered `AGENTS.md` hierarchy.

Read order for substantial implementation work:
1. `CODEX_INSTRUCTIONS.md` — day-to-day operating contract
2. `ONE_SHOT_PROTOCOL.md` — long-horizon/Astra one-shot execution protocol
3. `REVIEW_CHECKLIST.md` — independent review and completion gates
4. `GIT_AND_HANDOFF.md` — repository safety, commits, and lower-model handoff/recovery
5. `IMPLEMENTATION_PROMPT.md` — the final root-task prompt for the initial one-shot implementation

For the initial implementation run, start Codex at the repository root and give it the instruction to read and execute `docs/codex/IMPLEMENTATION_PROMPT.md` in full.

Durable architecture truth remains in `ARCHITECTURE.md`, JSON Schemas, Golden/Test Fixtures, diagnostics contracts, and approved planning documents.
