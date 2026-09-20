# Agent Harness

The v0.7 harness is intentionally layered:
1. root `AGENTS.md` — short repository map and behavior rules
2. `ARCHITECTURE.md` — frozen implementation invariants
3. `docs/` — detailed source-of-truth knowledge
4. `docs/exec-plans/` — persistent plans/progress for long tasks
5. verification scripts and test policy
6. `.codex/` + directory-local `AGENTS.md` — targeted agent/subagent/skill guidance

Keep the root instructions compact. Put durable technical knowledge in versioned docs and executable checks whenever possible.
