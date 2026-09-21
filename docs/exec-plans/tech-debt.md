# Technical Debt Ledger

Record accepted non-blocking debt here rather than hiding it in code or completion reports.

| ID | Area | Debt | Why accepted | Follow-up trigger |
|---|---|---|---|---|
| QA-01 | Interactive Blender UI | Manually exercise panel layout, viewport thumbnail capture, modal keyboard/timer cancellation and overlays. | Actual backing actions, lifecycle, isolated previews and transaction cancellation pass in headless Blender; these do not prove interactive contexts. | Before a public UI release; use Blender 5.2.2 or newer supported target. |
| PERF-01 | Large scenes | Measure Blender realization/memory/interaction budgets for highrise, dense vegetation and fracture scenarios. | Pure deterministic stress passes; no unmeasured scene performance is claimed. | Establish hardware-specific release performance budgets. |
| GEO-01 | Input geometry | Site import supports a single horizontal simple mesh or Poly/Bezier boundary; fracture supports convex islands; snap changes position without rehosting. | Unsupported inputs fail explicitly; current scope has functional bounded implementations. | Add supported topology/alignment cases with contract tests. |
| ASSET-01 | Native materials | Constant Principled/non-node snapshots are supported; arbitrary linked/custom shader graphs are rejected and mesh materials use semantic assignment. | Avoids silently changing unsupported materials and keeps planning independent of Blender IDs. | Expand versioned material payload/conversion contracts. |
| UX-01 | Localization polish | Some controls use combined Korean/English labels; manually review density and truncation. | Both languages are available and stable IDs remain untranslated. | Interactive usability pass. |
| PACK-01 | Pack lifecycle | External pack directories must be explicitly reloaded after restarting Blender. | Embedded profile/rule/unknown extension data survive; missing providers fail closed without deleting geometry. | Design an explicit trusted persistent pack-location preference. |
