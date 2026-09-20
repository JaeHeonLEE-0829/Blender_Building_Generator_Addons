# Agent Harness

The v0.7 harness is intentionally layered:
1. root `AGENTS.md` — short repository map and behavior rules
2. `ARCHITECTURE.md` — frozen implementation invariants
3. `docs/architecture/diagnostics_observability.md` — v0.7-D2 runtime diagnostic/observability freeze
4. `docs/` — detailed source-of-truth knowledge, including `docs/codex/` operating instructions
5. `docs/exec-plans/` — persistent plans/progress for long tasks
6. verification scripts, schema contracts, diagnostic contracts, and test policy
7. `.codex/` + directory-local `AGENTS.md` — targeted agent/subagent/skill guidance

Keep root instructions compact; put durable technical knowledge in versioned docs and executable checks.
For substantial Codex work read `docs/codex/CODEX_INSTRUCTIONS.md`; for Astra one-shot work also follow `docs/codex/ONE_SHOT_PROTOCOL.md`.
