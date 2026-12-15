# Agent Quick-Start for SceneLink

SceneLink is a Blender add-on (`scene_link/`) for publishing assets from Blender into game-engine projects.

## Layout

- `scene_link/` — the add-on package. Only this folder is shipped in the release zip.
- `tests/` — headless pytest suite (no Blender runtime needed). `tests/conftest.py` stubs `bpy` and `mathutils`.
- `docs/` — `TESTING.md` (test commands and manual test flows), `INSTALLATION.md`, `QUICK_START.md`, `BULK_ASSET_SCHEMAS.md`, `PROJECT_SUMMARY.md`.
- `build.ps1` — runs the tests, then packages `dist/scene_link-vX.Y.Z-blender5.zip`.
- `dev_setup.ps1` — creates `.venv` and installs `dev-requirements.txt`.

## Running tests

- Activate the venv: `. .venv\Scripts\Activate.ps1`
- Run tests from the repository root: `python -m pytest tests -q`
- Or build (tests + package): `pwsh -NoProfile -File build.ps1 -Clean`

## Conventions

- Tests import the add-on as a package: `from scene_link import operators`.
- Tests that need `bpy` should add minimal shims scoped to the test module (e.g. `bpy.types.Operator`, `bpy.types.Panel`, `bpy.props.StringProperty`) rather than a large fake `bpy` API. See `tests/test_part_kind_inference.py`.
- Operator IDs use the `scenelink.` prefix; panel/menu classes use `SCENELINK_`.
- Metadata keys stored in .blend files still use the legacy `space1_` prefix, so files made with earlier versions keep working. Do not rename them without a read-time migration.
