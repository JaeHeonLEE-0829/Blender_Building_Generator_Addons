# Test Local Rules

- Test approved contracts and user-visible behavior, not incidental object names.
- Pure Core/Generator tests must run without Blender where designed to do so.
- Blender-facing code changes need Blender integration coverage.
- Regression fixes should add focused regression tests where feasible.
- Golden fixtures should cover at least Apartment, House, and Factory so Universal Core assumptions are exercised.
- Determinism comparisons should prefer plan/manifest IDs, transforms, bindings, and hashes over binary mesh equality.
