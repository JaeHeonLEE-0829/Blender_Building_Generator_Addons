# Blender Building Generator Add-ons

Universal, non-destructive building/background authoring add-on for Blender.

`src/building_creator/` contains the add-on and its runtime data formats;
`tests/` covers behavior; `tools/` contains optional development utilities.
There are no mandatory schema/Golden checks or push/PR verification workflow.

[Product scope](docs/planning/v0.7_product_scope.md) ·
[Architecture](ARCHITECTURE.md) ·
[Verification](docs/development/verification.md)

[건축 양식 키트와 평면·매스 제작](docs/development/architecture-kits.md) ·
[도시 배치](docs/development/city-layout.md)

For coding agents, the root [AGENTS.md](AGENTS.md) is the only automatic repository
guidance. Give the model the actual task; no one-shot protocol or skill bundle is
required. Existing sessions may retain old instructions: pull the change and start
a new session. Global/user-installed instructions are outside this repository.
