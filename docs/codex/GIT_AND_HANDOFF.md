# Git Safety, Commit, and Handoff Policy

## Working-tree safety
Inspect status/diffs at task start. Treat pre-existing uncommitted changes as user-owned unless clearly in scope.
Without explicit authorization: no `git reset --hard`, destructive `git clean`, forced checkout, force push, or rewrite/rebase of published history.
Do not silently revert unrelated changes.

## Commit policy
Commit/push only when the user task authorizes it.
Prefer truthful coherent milestone commits and run milestone-relevant verification first.
Do not amend existing user commits unless explicitly requested.

## One-shot build checkpoints
For a large Astra build, milestone commits are preferable to one opaque giant commit when authorized.
Useful boundaries: core/contracts; first vertical slice; major dependency group; integration/validation; final audit/repair.
A commit is a recovery checkpoint, not proof of completion.

## Handoff to lower-capability model/session
Before handoff, update the active execution plan with goal/status, last known good commit, completed/in-progress workstreams, exact failing commands/diagnostics, decisions, files/subsystems under repair, next concrete action, and debt vs blocker distinction.

The receiving model should: read instruction/architecture/active plan -> reproduce failure -> avoid redesign without evidence -> repair narrow root cause -> add regression coverage -> update plan/verification.

## Recovery after compaction/session restart
Do not rely on conversational memory. Resume from branch/HEAD, active plan, git status/diff, reproducible test output, and committed contracts.
Checkpoint the active plan after significant workstreams.

## True blockers
Leave the safest coherent state and document what is blocked, why repository evidence cannot resolve it, attempts made, required decision/input, and exact restart instructions.
Never substitute fake implementation, disabled tests, broad exception swallowing, or undocumented architecture bypass.
