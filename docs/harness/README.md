# Agent Harness

The v0.7 harness is intentionally layered:
1. root `AGENTS.md` — short repository map and behavior rules
2. `ARCHITECTURE.md` — frozen implementation invariants
3. `docs/` — detailed source-of-truth knowledge, including `docs/codex/` operating instructions
4. `docs/exec-plans/` — persistent plans/progress for long tasks
5. verification scripts and test policy
6. `.codex/` + directory-local `AGENTS.md` — targeted agent/subagent/skill guidance

Keep root instructions compact; put durable technical knowledge in versioned docs and executable checks.
For substantial Codex work read `docs/codex/CODEX_INSTRUCTIONS.md`; for Astra one-shot work also follow `docs/codex/ONE_SHOT_PROTOCOL.md`.
