# Definition of Done

A task is complete only when:
- requested scope is implemented or explicitly classified as deferred-by-spec
- approved architecture contracts remain intact
- relevant tests pass
- repository verification passes
- no unintended placeholder/stub remains
- user overrides/data are not silently destroyed by the change
- public contract changes include documentation/version/migration consideration
- remaining limitations are reported explicitly
- changed user-visible generation/transaction paths emit the approved structured diagnostic context and can detect relevant silent partial failures
- diagnostics do not alter authoritative/deterministic state and diagnostic sink failure does not become a generation failure

For large Astra one-shot work, finish with a coverage audit against the active execution plan and planning index.
