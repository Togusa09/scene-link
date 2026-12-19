# Project config in the Blender add-on

A project describes its domain in one committed file, `scenelink.config.json`: asset types, part kinds, metadata values, export path templates and custom property prefixes. The add-on reads it, so a new project needs no code changes. The format is defined by [`schema/scenelink.config.schema.json`](../schema/scenelink.config.schema.json); the design is in [Shared project config and engine packages](design/shared-config-and-engine-packages.md). [`tests/fixtures/config/space1.json`](../tests/fixtures/config/space1.json) is a complete example.

## Which config is used

The add-on looks for a config in this order:

1. A `scenelink.config.json` in the .blend file's folder or any folder above it.
2. **Project Config** in the add-on preferences (Edit → Preferences → Add-ons → SceneLink Publisher).
3. The `SCENELINK_CONFIG` environment variable.

The file's own project comes first, so one Blender works on several projects: opening a .blend from another project switches to that project's config and Unity project. The preference and the variable are fallbacks for .blend files outside any project. The preferences show how the config in use was found.

With none of these, the add-on uses a generic default with one asset type, `GENERAL` (`Assets/Models`), and no metadata.

The config is loaded when the add-on is enabled, when a .blend file opens and when the config path changes. **Reload** in the preferences rereads it after you edit the file.

If the config is found but invalid, the add-on does not fall back to the default. The export panels show the errors and exporting is disabled until the file is fixed. Every error names its location as a JSON path, for example `$.assetTypes.SPACECRAFT.pathTemplate: unknown placeholder {ship}`.

The Unity project root comes from the config's `project.engineRoot` (relative to the config file), then the **Unity Project Path** preference, then `SCENELINK_UNITY_PROJECT_PATH`, then auto-detection.

## Preferences

The **Project Config** section has:

- **Load Project Config**: pick a file. It is checked first; if it is invalid, every error is reported and the current config stays in use. If it is valid, the preference is set to it. When the open .blend file has its own config, that one stays in use and a warning says so.
- **Save Project Config**: write the config in use as a v1 `scenelink.config.json`, then use that file. With no project config this writes the generic default, as a starting point.
- **Reload** and **Auto-Detect** (search up from the .blend file and load what it finds, without changing the preference).

**Project Config Contents** shows the loaded config as a tree, section by section, with the config's own keys.

The Unity package edits the same file in its [settings inspector](../unity/com.anarks2.scenelink/README.md#edit-the-config). Click **Reload** here after saving it there.

## Older files

- **`bulk_asset_schemas.json`**, from the old "Export Config" button, is migrated when loaded: definitions, bulk asset types and part kinds carry over, `path_template_corp` becomes a `pathTemplateOverrides` entry `when {faction: CORP}`, and `"faction == CORP"` conditions become `when` objects. That format only described bulk export, so add single-export asset types, aliases and `legacyPrefixes`, then save it as `scenelink.config.json`. The add-on reports this as a warning.
- **`PLUG` and `SOCKET` asset types** are part kinds of `SPLICING_CONNECTOR`. A .blend file that stores an asset type the config does not have, but that is a part kind of exactly one asset type, reads as that asset type with that part kind, and is rewritten that way when the file opens. No asset type names are hard-coded for this.
- **`space1_*` custom properties** are read through `metadata.legacyPrefixes`. New values are written with `metadata.propertyPrefix` (default `scenelink_`).

## How the add-on uses each part

| Config | Used for |
| --- | --- |
| `metadata.propertyPrefix`, `legacyPrefixes` | Scene custom property names (`scenelink_faction`), with fallbacks on read |
| `metadata.definitions.*.values` | Menus, validation and the display names put into paths |
| `metadata.definitions.*.aliases` | Old value keys read as current ones (`NASA` → `LEGACY`) |
| `assetTypes` | The asset type menu, in file order |
| `requiredMetadata`, `conditionalMetadata` | Validation, and which metadata rows the export panel shows |
| `pathTemplate`, `pathTemplateOverrides` | Export folders, relative to the Unity project root |
| `requiresPartKind` | A single export of the type must name a part kind |
| `partKinds` | The export panel: only asset types with part kinds are listed and exportable |
| `partKinds.*.collectionPath`, `exportChildren` | Where **Refresh List** finds export collections, whether each child collection is an item, and what **Create Export Collections** adds |
| `partKinds.*.includeLooseObjects` | With `exportChildren`, objects directly in the export collection make one more item, named after the .blend file |
| `fileNameTemplate` (asset type or part kind) | Each export item's file name, and the metadata rows the panel shows |
| `partKinds.*.requiresSection` | Whether `{section}` is needed |
| `customProperties` | The object menu (Object → SceneLink Metadata) and its name tokens |

### Paths

A path template is a folder. Placeholders are metadata definition keys, which receive the value's display name, and the built-in `{name}` and `{section}`. Overrides are tried in order: one is used when every field in its `when` has the given value and all its placeholders are filled. Otherwise `pathTemplate` is used. If a placeholder is empty, no path is generated.

The export panel uses the part kind's `pathTemplate`. The `scenelink.export_to_unity` operator, which scripts can still call, uses the asset type's, or its part kind's when the type has none.

### File names

`fileNameTemplate` is the part kind's if it has one, else the asset type's (`project_domain.file_name_template`). Placeholders are those of paths plus `{part}`, the part kind's label, and `{collection}`, the exported collection's name without an `EXP_` prefix or `.001` suffix and with spaces as `_` (for loose objects, the .blend file's name). `part` and `collection` can't be definition keys, and only file names may use them. Every value has its spaces removed, and an empty value shows the field's label (`Faction`) so the gap is visible. A `[group]` is left out when one of its placeholders is empty or has a `conditionalMetadata` condition that doesn't hold. Space1's connectors use `Model_{part}_{faction}[_{standard}]_{role}`.

Without a template, each export item keeps its collection's name, and `export_to_unity` suggests the asset's name. Validation (`validation.validate_filename_for_asset_type`), which `export_to_unity` runs, warns when a file name doesn't match the template; an empty field matches any token. Types without a template aren't checked.

## Still built in

These are not in schema v1 and remain in code:

- **Scene-level metadata rows**: the export panel offers Name, Faction, Standard and Role. Other definitions are valid in the config and can be passed to `path_utils` and `validation` through their `metadata` argument, but the panel cannot set them yet.
- **Spacecraft and connector export** (connector plug and socket passes, pin sidecars) and their scaffolding, chosen by the asset type keys `SPACECRAFT` and `SPLICING_CONNECTOR`. Every other type uses the generic export and **Create Export Collections**. Roadmap step S6 makes scene templates config-driven.
- **The default config** used when no file is found: one asset type, `GENERAL`, with a part kind `MODEL` exporting `90_Export` to `Assets/Models`.

## In code

- `scene_link/project_config.py`: read, validate, write and migrate config files. No `bpy`.
- `scene_link/project_domain.py`: the config in use, and the questions the add-on asks of it (asset types, fields, property keys, `resolve_folder`). No `bpy`.
- `scene_link/preferences.py`: finding and loading the config, the load handler, and the Load/Save/Reload operators.

Tests run with `space1.json` active (`tests/conftest.py`); `tests/test_project_domain.py` covers the other states and a project with a different domain.
