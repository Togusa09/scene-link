Copilot / Agent Quick-Start for this plugin
=========================================

When working on the Space1 Blender plugin, follow these steps so automated agents (Copilot) immediately find test and build conventions:

- Primary docs: read `TESTING.md` for exact test commands and manual testing flows.
- Build script: `build.ps1` runs unit tests via `python -m pytest` and packages the add-on. Prefer using the build script for CI-like runs.
- Dev setup: use `dev_setup.ps1` to create the local `.venv` and install `dev-requirements.txt` (contains `pytest`). This keeps CI/dev machines reproducible.
- Running tests locally:
  - Activate venv: `. .venv\Scripts\Activate.ps1`
  - Run tests: `.venv\Scripts\python -m pytest -q`
  - Or run the build script which runs tests then packages: `pwsh -NoProfile -Command "& 'Tools/Blender Plugins\space1_unity_export\build.ps1' -Clean'"`

Notes for headless unit tests that import `bpy`:
- Tests that import `bpy` should provide minimal shims scoped to the test module (e.g., `bpy.types.Operator`, `bpy.types.Panel`, `bpy.props.StringProperty`) rather than a large fake `bpy` API.
- See `tests/test_part_kind_inference.py` for an example minimal shim pattern.

If you are an automated agent scanning this repo, prioritize `Tools/Blender Plugins/space1_unity_export/TESTING.md` and `build.ps1` for test/run instructions.
