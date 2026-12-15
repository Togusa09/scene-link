# Agent Quick-Start for SceneLink

SceneLink is a Blender add-on (`scene_link/`) for publishing assets from Blender into game-engine projects.

## Layout

- `scene_link/` — the add-on package. Only this folder is shipped in the release zip.
  - `scene_link/project_config.py` — reads, validates, writes and migrates project config files (`scenelink.config.json`) in plain Python, with JSON-path errors.
  - `scene_link/project_domain.py` — the active project config and everything the add-on derives from it: asset types, part kinds, metadata values and aliases, property keys, export folders. The add-on's domain comes only from here; `constants.py` holds FBX settings.
- `schema/scenelink.config.schema.json` — JSON Schema (draft 2020-12) for the project config. Change it together with `project_config.py`; tests check they agree.
- `tests/` — headless pytest suite (no Blender runtime needed). `tests/conftest.py` stubs `bpy` and `mathutils`.
  - `tests/fixtures/config/` — sample configs (`minimal.json`, `space1.json`, `invalid-*.json` listed in `invalid-cases.json`), `path-cases.json`, and `legacy-bulk-asset-schemas.json` (the pre-v1 export format). Meant to be shared with engine-package tests.
  - `tests/conftest.py` activates `space1.json` before every test. Tests of other configs call `project_domain.activate(...)`; the fixture resets it.
- `docs/` — `PROJECT_CONFIG.md` (how the add-on finds and uses the config), `TESTING.md` (test commands and manual test flows), `INSTALLATION.md`, `QUICK_START.md`, `PROJECT_SUMMARY.md`.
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
- Don't hard-code a project's domain (asset types, values, paths) in the add-on; read it from `project_domain`. Read and write scene metadata through `metadata_props`, never `scene["scenelink_..."]` directly.
- .blend metadata keys are the config's `metadata.propertyPrefix` plus the key (`scenelink_faction`); keys with each `legacyPrefixes` entry (`space1_*`) are still read. Keep that fallback.
- Blender smoke checks can run headless: `blender --background --factory-startup --python <script>`, with the repository root on `sys.path` and `addon_utils.enable("scene_link")`.
- Design direction for config-driven, multi-engine work: `docs/design/shared-config-and-engine-packages.md`.
