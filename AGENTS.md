# Agent Quick-Start for SceneLink

SceneLink is a Blender add-on (`scene_link/`) for publishing assets from Blender into game-engine projects.

## Layout

- `scene_link/` — the add-on package. Only this folder is shipped in the release zip.
  - `scene_link/project_config.py` — loads and validates a project config (`scenelink.config.json`) in plain Python, with JSON-path errors, and converts it to today's `constants.py` table shapes. Not yet used by the add-on (roadmap step S2).
- `schema/scenelink.config.schema.json` — JSON Schema (draft 2020-12) for the project config. Change it together with `project_config.py`; tests check they agree.
- `tests/` — headless pytest suite (no Blender runtime needed). `tests/conftest.py` stubs `bpy` and `mathutils`.
  - `tests/fixtures/config/` — sample configs (`minimal.json`, `space1.json`, `invalid-*.json` listed in `invalid-cases.json`) and `path-cases.json`. Meant to be shared with engine-package tests.
- `docs/` — `TESTING.md` (test commands and manual test flows), `INSTALLATION.md`, `QUICK_START.md`, `BULK_ASSET_SCHEMAS.md`, `PROJECT_SUMMARY.md`.
- `build.ps1` — runs the tests, then packages `dist/scene_link-vX.Y.Z-blender5.zip`.
- `dev_setup.ps1` — creates `.venv` and installs `dev-requirements.txt`.

## Running tests

- Activate the venv: `. .venv\Scripts\Activate.ps1`
- Run tests from the repository root: `python -m pytest tests -q`
- Without the venv: `uv run --no-project --with pytest --with jsonschema python -m pytest tests -q -p no:cacheprovider`. Without `jsonschema` the schema-agreement tests are skipped. The add-on never imports `jsonschema`: it must run on Blender's bundled Python.
- Or build (tests + package): `pwsh -NoProfile -File build.ps1 -Clean`

## Conventions

- Tests import the add-on as a package: `from scene_link import operators`.
- Tests that need `bpy` should add minimal shims scoped to the test module (e.g. `bpy.types.Operator`, `bpy.types.Panel`, `bpy.props.StringProperty`) rather than a large fake `bpy` API. See `tests/test_part_kind_inference.py`.
- Operator IDs use the `scenelink.` prefix; panel/menu classes use `SCENELINK_`.
- .blend metadata keys are `scenelink_*` (`constants.CUSTOM_PROPS`); legacy `space1_*` keys are still read (`constants.LEGACY_CUSTOM_PROPS`). Keep that fallback.
- Design direction for config-driven, multi-engine work: `docs/design/shared-config-and-engine-packages.md`.
