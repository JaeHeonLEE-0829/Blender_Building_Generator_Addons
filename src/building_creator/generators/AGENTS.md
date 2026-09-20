# Generator Local Rules

- Generators build deterministic logical `GenerationPlan` data; they do not mutate Blender data.
- Never import `bpy`, UI, operators, or Blender adapter packages.
- Read input through generation/context views rather than reaching into UI/runtime state.
- Stable seed + stable authoritative inputs should produce stable logical IDs/plans where specified.
- Asset selection must respect hard compatibility constraints before soft variation/scoring.
