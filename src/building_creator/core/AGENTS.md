# Core Local Rules

- Never import `bpy`.
- Never import UI, operators, or Blender adapter packages.
- Keep domain types testable in ordinary Python outside Blender.
- Use explicit value objects/contracts rather than Blender data types.
- Treat Blueprint/domain state as authoritative.
- Any public contract change requires tests and compatibility/migration consideration.
