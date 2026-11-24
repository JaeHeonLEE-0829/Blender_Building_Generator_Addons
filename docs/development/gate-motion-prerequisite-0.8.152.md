# Copied gate motion prerequisite (0.8.152)

Pure code validates explicit per-vertex gate leaf groups and computes a
conservative exact axis-aligned swept bound for the entire 90-degree swing or
slide, using extrema rather than assuming sampled frames cover the motion.
Faces or edges split across different moving groups are rejected. The function
preserves the input record. Two pure tests verify both swing directions against
sampled intermediate positions, slide extent, and cross-group rejection.

This is only a planning prerequisite. It is not connected to the Environment
authority, clearance/collision checks, actual geometry, transactions or UI;
user gate Asset replacement remains unimplemented. Screen input, render,
Undo/Redo and saved-file validation were not performed. The installed 0.8.152
was reloaded through MCP; source/install/ZIP bytes matched and the user scene
and resources remained unchanged.

Evidence: `D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\gate-motion-0152`.
