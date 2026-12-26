# Shared project config and engine packages

**Status:** Draft, 2026-12-15. Revised 2026-12-15: Unity-side settings and extension points are a ScriptableObject subclassed by each project. S1 (schema, fixtures, loader) implemented 2026-12-15; S2 (the add-on reads the config) implemented 2026-12-16; S3 (Unity package skeleton) implemented 2026-12-16; S4 (import processors in the package) implemented 2026-12-18; S5 (config editing in the inspector) implemented 2026-12-19; see [Roadmap](#roadmap).
**First consumer:** Space1 (tracked in Space1's `Documentation/Planning/Active/scene-link-adoption/`).

## Problem

SceneLink has two halves, and only one of them lives in this repository:

- **Blender side (here):** the add-on tags objects and collections with metadata, works out export paths and writes FBX files plus sidecars (connector manifests).
- **Engine side (still in Space1):** Unity asset postprocessors that turn those FBX files into usable assets.
  - `BlenderAssetProcessor` reads FBX custom properties, builds colliders from naming prefixes (`UCX_`, `MCDCX_`, `UBX_`, `USP_`, `UCP_`, with OBB fitting), applies collision-domain metadata and assigns textures by suffix (`_Albedo`, `_Normal`, `_Mask`).
  - `SpacecraftModelPostprocessor` matches exported models by path, then generates per-part prefabs and assembly prefabs. It places nested prefabs at `Prefab_<Token>[_<Index>]` marker empties, and it compensates for the Blender Z-up to Unity axis change.

Both halves hard-code the same domain model, and they must agree on it:

| Concept | Blender (`scene_link/constants.py`) | Unity (Space1 editor scripts) |
| --- | --- | --- |
| Asset types, part kinds, factions, roles | `ASSET_TYPES`, `SPACECRAFT_PART_KINDS`, `FACTIONS`, `ROLES`, `BULK_ASSET_SCHEMAS` | Implied by folder layout |
| Export paths | `path_template` strings, e.g. `Assets/_Game/Spacecraft/...` | `SpacecraftModelPath` regex over the same layout |
| Marker and collider naming | `Prefab_`, `Pin_` markers; collider prefixes | `PrefabMarkerPrefix`, collider prefix constants |
| Metadata values | `COLLISION_DOMAIN_VALUES` | Parsed into Space1's runtime `InteractionClassification.CollisionDomain` enum |

If either side changes alone, imports quietly break, and no other project can use the tool without editing code.

## Goal

A consuming project describes its domain in **one committed JSON file**. The Blender add-on and an engine package both read it, so neither side needs code changes for a new project. Unity is the first engine package; the design must not assume Unity.

## Design

### 1. The project config file

- **Name and location:** `scenelink.config.json`, committed in the consuming repository. The default location is the repository root. Both sides can be pointed at another path.
- **Contract:** a JSON Schema at `schema/scenelink.config.schema.json` in this repository, versioned with a top-level `"schemaVersion"`. Breaking changes bump the major version, and each side ships a migration from the previous version.
- **Sections (v1):** abridged from `tests/fixtures/config/space1.json`, which holds all of Space1's current domain. The schema is the reference for every field and default.

```jsonc
{
  "schemaVersion": "1.0",
  "project": { "name": "Space1", "engine": "unity", "engineRoot": "Unity-Project" },  // engineRoot: relative to this file
  "metadata": {
    "propertyPrefix": "scenelink_",          // key prefix for custom props written to .blend and FBX
    "legacyPrefixes": ["space1_"],           // read-only fallbacks
    "definitions": {                         // today's BULK_ASSET_SCHEMAS.metadata_definitions
      "faction": {
        "label": "Faction",
        "values": { "LEGACY": "Legacy", "ARES": "Ares", "CORP": "Corp" },   // key -> display name used in paths
        "aliases": { "NASA": "LEGACY" }
      },
      "collision_domain": {
        "label": "Collision Domain",
        "values": { "INTERNAL": "Internal", "MOVABLE": "Movable" },
        "nameTokens": { "INTERNAL": "_INTERNAL", "MOVABLE": "_MOVABLE" }   // object-name suffix fallback
      }
    }
  },
  "assetTypes": {                            // every asset type, not only the bulk-exportable ones
    "GENERAL": { "label": "General Model", "pathTemplate": "Assets/_Game/Models" },
    "SPACECRAFT": {
      "label": "Spacecraft",
      "requiredMetadata": ["faction", "name"],
      "pathTemplate": "Assets/_Game/Spacecraft/{faction}/{name}/Models",    // single export
      "requiresPartKind": true,
      "partKinds": {                         // bulk export
        "DECK": {
          "label": "Deck",
          "collectionPath": "90_Export/EXP_Deck",
          "pathTemplate": "Assets/_Game/Spacecraft/{faction}/{name}/Models",
          "requiresSection": true,
          "exportChildren": true
        }
      },
      "assembly": { "enabled": true, "modulePrefix": "Module_" }          // consumed by the engine package
    },
    "SPLICING_CONNECTOR": {
      "label": "Splicing Connector",
      "requiredMetadata": ["faction", "role"],
      "conditionalMetadata": { "standard": { "when": { "faction": "CORP" } } },
      "partKinds": {
        "PLUG": {
          "collectionPath": "90_Export/EXP_Plug",
          "pathTemplate": "Assets/_Game/Splicing/Factions/{faction}/{role}/Models",
          "pathTemplateOverrides": [
            { "when": { "faction": "CORP" }, "pathTemplate": "Assets/_Game/Splicing/Factions/{faction}/{standard}/{role}/Models" }
          ]
        }
      }
    }
  },
  "conventions": {                           // all optional; these are the defaults
    "prefabMarkerPrefix": "Prefab_",
    "pinMarkerPrefix": "Pin_",
    "colliders": { "mesh": ["UCX_", "MCDCX_"], "box": ["UBX_"], "sphere": ["USP_"], "capsule": ["UCP_"] },
    "textureSuffixes": { "albedo": "_Albedo", "normal": "_Normal", "mask": "_Mask" },
    "upAxis": "Z"
  },
  "customProperties": {                      // FBX custom properties the engine side receives
    "collision_domain": { "definition": "collision_domain" }
  }
}
```

- **Path templates are the single source** for export paths. The engine package matches imported assets by turning the same template into a pattern, so Blender writes and Unity recognises the same layout. This replaces the hand-written `SpacecraftModelPath` regex.
- **A path template is a folder**, relative to `project.engineRoot`. The add-on appends `/<file>.fbx`; the file name is not part of the template. Placeholders are metadata definition keys, which receive the value's display name (`ARES` → `Ares`), and the built-in free-text fields `{name}` and `{section}`. A path can't be built while any placeholder is empty. Templates use forward slashes only and can't be absolute or contain a `..` segment, so a config can't write outside the engine project.
- **File-name templates.** `fileNameTemplate`, on an asset type or a part kind, is the file name the add-on suggests and checks. It takes the same placeholders plus `{part}` (the part kind's label) and `{collection}` (the exported collection's name), both reserved as definition keys, and `[optional]` groups that are left out when a placeholder in them is empty or its `conditionalMetadata` condition doesn't hold. Added to v1 as an optional field after S4, replacing the built-in Space1 conventions. Unity's assembly finds parts, and the tokens that markers name them by, with the same templates (S6).
- **Overrides** replace today's `path_template_corp`. Overrides are tried in order. An override is used when every field in its `when` has the given value and all of its placeholders are filled; otherwise `pathTemplate` is used. So "CORP with a standard" is `when: {faction: CORP}` plus a template that uses `{standard}`.
- **Validation layers.** The JSON Schema covers structure: types, required keys, key and value patterns, and no unknown keys. A second layer checks cross-references the schema can't express: aliases and `nameTokens` point at existing values; `requiredMetadata`, conditions and placeholders name existing definitions or built-in fields; `customProperties.*.definition` exists; and no legacy prefix equals the current one. The second layer runs only on a structurally valid file. Every error has a JSON path, e.g. `$.assetTypes.SPACECRAFT.partKinds.HULL.pathTemplate`.
- **Versioning.** `schemaVersion` is an enum of the versions a reader knows, and unknown keys are errors, so typos are caught. A minor version adds fields and extends the enum; a reader rejects a newer version rather than ignore fields it doesn't know.

#### Changes from the first draft (made in S1)

The first draft's example was illustrative. Where it differed from how `constants.py` and `path_utils.py` work, v1 follows the code:

- `pathTemplate` is a folder template, not a full file path with `{file}.fbx`, matching today's `path_template`.
- `project.assetsRoot` is now `engineRoot`, the engine project folder relative to the config file. Templates already start with `Assets/`, so "assets root" was misleading.
- Labels are `label` everywhere. The draft used `name` for definitions, which clashed with the built-in `{name}` field.
- `path_template_corp` and the hard-coded `faction == "CORP"` check became general `pathTemplateOverrides`. `conditionalMetadata` uses the same structured `when` instead of an expression string.
- `assetTypes` lists all of today's types except `PLUG` and `SOCKET`, each with a `label` (today's `ASSET_TYPES`). Plugs and sockets are only part kinds of `SPLICING_CONNECTOR`. Types that export singly carry the `pathTemplate` that `generate_export_path` hard-codes today. `requiresPartKind` captures its "spacecraft needs a part kind" check.
- `assembly` keeps only `enabled` and `modulePrefix` (`combinedPrefab` was added later). `prefabFolder`, `authoredFolder` and `sharedModulesRoot` are output folders, which [What goes where](#what-goes-where) assigns to the Unity settings asset.
- Every collider shape takes a list of prefixes, not only `mesh`.
- `customProperties` names a metadata definition instead of repeating its values. Definitions gained `nameTokens` (today's `tokens`).
- `metadata`, `conventions` and `customProperties` are optional, with schema defaults. The smallest valid config is `schemaVersion`, `project.name` and one asset type.

### 2. Editing and syncing

The JSON file is canonical. Each side can load it, edit it in its own UI, and write it back.

- **Blender:** the config is taken from the add-on preference, then the `SCENELINK_CONFIG` environment variable, then a `scenelink.config.json` found by searching up from the .blend file. It is loaded when the add-on is enabled, when a file opens and when the path changes. The preferences have "Load/Save project config", Reload and Auto-Detect. With no config, a minimal generic default is used. Space1's schemas are no longer built in. Details: [docs/PROJECT_CONFIG.md](../PROJECT_CONFIG.md).
- **Unity:** the project's settings asset (see §3) references the config file. Its inspector, also shown on a **Project Settings → SceneLink** page, displays and validates the shared config and saves edits straight back to the JSON. The asset keeps no copy of the shared data. It also offers "Reimport affected assets" when the config changes.
- **Validation:** both sides validate against the same JSON Schema, and both report errors with a JSON path. An invalid config never silently falls back to defaults.

### 3. Engine packages

- **Layout:** `unity/com.anarks2.scenelink/` in this repository: an editor-only UPM package (`SceneLink.Editor` asmdef; tests in `SceneLink.Editor.Tests`), installed by a `file:` path into a submodule or a git URL with `?path=/unity/com.anarks2.scenelink`.
- **Generic processors moved out of Space1:** custom-property capture, collider-prefix conventions and OBB fitting, texture-suffix assignment, marker-driven prefab spawning with axis compensation, and part/assembly prefab generation driven by `assetTypes.*.assembly`.
- **Settings and extension points: a ScriptableObject.** The package defines `SceneLinkUnitySettings : ScriptableObject`. Each project creates one settings asset under `Assets/`, either of that class or of its own subclass, and picks it on the Project Settings page, which stores its GUID in `ProjectSettings/SceneLinkSettings.json`. The asset holds:
  - **The location of the shared config:** a path relative to the Unity project, set with a file picker, e.g. `../scenelink.config.json`. It's a path, not a `TextAsset`, because the file usually sits outside `Assets/` beside the Blender sources, and it's read with plain file IO anyway. Shared data is never copied into the asset (see [What goes where](#what-goes-where)).
  - **Unity-only settings:**
    - texture slot property names per render pipeline (today `_BaseMap`, `_BumpMap`, `_MaskMap` and `_MetallicGlossMap` are hard-coded)
    - collider layers
    - generated prefab and authored-override folder names (relative to each asset's folder, so names, not asset references) and the shared-module root (an asset reference)
    - postprocess orders
  - **Virtual hooks** that a project overrides in its subclass, for example:
    - `OnCustomProperty(GameObject target, string key, object value)`
    - `OnModelImported(GameObject root, AssetImportContext context)`
    - `OnAssemblyBuilt(GameObject assemblyRoot)`
  - `OnColliderBuilt(ColliderBuildInfo collider)` (added in S4): the source object, the object holding the collider, its shape and the source's custom properties, so a project can classify colliders

  The default implementations do nothing. A subclass can add typed, inspector-edited fields. Space1's `Space1SceneLinkSettings` holds a table from `collision_domain` values to its own `InteractionClassification.CollisionDomain` enum, and applies it in `OnCustomProperty`.
- **Composition later, if needed.** Subclassing gives one class per project, which is enough while a project has one set of hooks. If projects need several independent handlers, add a `[SerializeReference] List<SceneLinkHandler>` to the base class, with a small type-picker drawer. The virtual hooks stay, so existing subclasses keep working.
- **Ordering:** collider and property processing run early (today `-200`) and assembly late (today `200`), keeping the current behaviour.
- **Loading settings during import.** A postprocessor that loads another asset depends on import order. On a fresh clone, or after deleting `Library/`, the settings asset may not be loaded yet when the first model imports. Mitigations:
  - read the shared JSON with plain file IO, never through `AssetDatabase`
  - find the settings asset by the GUID stored in `ProjectSettings/SceneLinkSettings.json`, also read with plain file IO, and fail loudly (no silent defaults) if it can't be resolved
  - declare an artifact dependency on the settings asset on every SceneLink-processed import, so a settings change reimports the affected models; S4 adds a custom dependency on a hash of the JSON for config changes

  **S3 spike result** (Unity 6000.6, clean `Library/`, `unity/SceneLinkTestProject`): the model imports *before* the settings asset, and `LoadAssetAtPath` returns null. Because the postprocessor has already declared the artifact dependency, Unity imports the model again in the same refresh, and the second pass loads the settings and the config. Editing the settings asset reimports the model the same way, also in two passes. So `SceneLinkSettingsLocator.TryLoadForImport` declares the dependency, then returns false when the asset isn't imported yet. The processors skip quietly in that case, because the reimport follows. Every other failure throws: no asset chosen, an unknown GUID, or an asset that isn't a `SceneLinkUnitySettings` (e.g. its script is missing). `SettingsLoadSpikeTests` keeps this checked in CI, which always starts from a clean `Library/`.
- **Other engines:** a Godot or Unreal package would sit alongside in `godot/` or `unreal/`, reading the same file. Engine-specific fields live under an engine key (e.g. `"unity": { ... }`) only when they cannot be expressed generically.

#### What goes where

| Data | Lives in | Why |
| --- | --- | --- |
| Asset types, part kinds, metadata definitions, path templates, marker and collider prefixes, texture suffixes, custom-property value lists | `scenelink.config.json` | Blender and the engine must agree on it, and both can edit it |
| Render-pipeline property names, layers, output folders, import order, project hooks and typed value mappings | The Unity settings asset (subclass) | Only Unity uses it, and it benefits from asset references, typed enums and code |

### 4. Shared test fixtures

`tests/fixtures/config/` holds sample configs (`minimal.json`, `space1.json` and `invalid-*.json`), and a table of `{ metadata → expected export path }` cases (`path-cases.json`). `invalid-cases.json` records, for each invalid file, the rule it breaks, which validation layer catches it and the expected error path. `validation-cases.json` (added in S3) holds single edits to the valid configs, with the error paths the Python validator reports for each; `tests/config_mutations.py` generates it, and a pytest test fails when it is stale. pytest uses the fixtures for the add-on. The Unity package's EditMode tests load the same files, copied into `Tests/Editor/Fixtures/config/` by `python -m tests.unity_package` (which `build.ps1` runs); a pytest test fails when the copies or the package's `.meta` files are stale. That way, validation, path generation and path matching are checked against one source.

## Compatibility

- **.blend metadata** uses `scenelink_*` keys, and `space1_*` is read as a fallback. Since S2 both come from the config: `propertyPrefix` and `legacyPrefixes` (`metadata_props.py`).
- **Asset types that became part kinds:** a stored asset type that the config lacks, but that is a part kind of exactly one asset type, reads as that type and part kind and is rewritten when the file opens. This is how `PLUG` and `SOCKET` files load as `SPLICING_CONNECTOR`.
- **Renamed in S2:** `spacecraft_template.py` writes through `metadata_props`, not `space1_*` keys. The Scene properties are `scenelink_*` (`scenelink_bulk_export`, `scenelink_export_path`, `scenelink_limit_visible`, `scenelink_name` and the `scenelink_template_*` ones); the unused `space1_show_spacecraft_scaffold` is gone. Only the bulk list is lost from older files, and Refresh List rebuilds it.
- **Existing Unity assets:** the first Unity package release must regenerate Space1's prefabs with **no diff** from today's output. That is the acceptance test for moving the processors.

## Roadmap

| # | Step | Depends on |
| :---: | --- | :---: |
| S1 | JSON Schema v1 and fixtures. Export Space1's current constants as the reference config. Add a Python loader and validator with tests. **Done 2026-12-15:** `schema/scenelink.config.schema.json`, `scene_link/project_config.py`, `tests/fixtures/config/`. Verified by `tests/test_project_config.py`: the fixtures pass or fail as listed; `jsonschema` and the Python validator agree on the fixtures and on about 1,900 single-edit mutations of the valid ones; `space1.json` converts to exactly today's `BULK_ASSET_SCHEMAS`, `ASSET_TYPES`, value tables and property-key maps (S2 retired that converter and its tests along with the tables); and every `path-cases.json` row matches both today's `path_utils` and a resolver that reads only the config. | — |
| S2 | The add-on reads the config instead of `constants.py` domain tables. Preferences path and auto-detect; load/save operators; generic default. Fix the leftovers listed above. Build the preferences tree from the loaded config. Remove the `PLUG` and `SOCKET` asset types, keeping them as `SPLICING_CONNECTOR` part kinds. **Done 2026-12-16:** `scene_link/project_domain.py` holds the active config and resolves paths from templates, including general `pathTemplateOverrides`; `constants.py` keeps only FBX settings. Verified by the existing path and validation tests and `path-cases.json` running against `space1.json`, `tests/test_project_domain.py`, and a Blender 5.3 smoke test of registration, Load/Save, file-open detection and scene migration. Decisions: (1) The add-on holds the v1 config itself, so Save writes it directly and needs no constants-to-config converter. Space1's A2 can commit `tests/fixtures/config/space1.json`, which S1 proved equal to the constants S2 removed. (2) Old `bulk_asset_schemas.json` exports are migrated on load, with a warning that they lack single-export types; `legacy-bulk-asset-schemas.json` is the pre-S2 table, kept as a fixture. (3) `SPLICING_CONNECTOR` has `requiresPartKind`, since the file name depends on the side. (4) The object metadata menu lists `customProperties` (only `collision_domain` for Space1), not every definition. (5) A missing role or faction in bulk previews falls back to the definition's first value, not `CORE` or `LEGACY`. Still built in: file-name conventions (schema v1 has no field for them), scene-level metadata rows other than name, faction, standard and role, and the connector plug/socket passes. | S1 |
| S3 | Unity package skeleton: UPM layout, asmdef and a `com.unity.nuget.newtonsoft-json` dependency (`JsonUtility` can't read dictionaries). Add `SceneLinkUnitySettings`, the Project Settings page, the config loader and validator, fixture-driven EditMode tests and a CI job. **Spike:** settings and config load correctly on a clean `Library/` import. **Done 2026-12-16:** `unity/com.anarks2.scenelink/` (package name changed from the draft's `com.togusa09.scenelink`) and the host project `unity/SceneLinkTestProject/`. Verified by 68 EditMode tests in Unity 6000.6.10f1 from a clean `Library/`, including all `validation-cases.json` edits, which give the same errors at the same paths as the Python validator. The spike result is in [§3](#3-engine-packages). The CI job `unity-tests` uses GameCI and needs the `UNITY_LICENSE`, `UNITY_EMAIL` and `UNITY_PASSWORD` secrets; without them it skips its steps, so it hasn't run in CI yet. Decisions: (1) Newtonsoft accepts more than JSON, so the loader rejects comments, single quotes, unquoted keys, trailing commas, `NaN` and content after the document. Python's `json` rejects all of these except `NaN`. (2) The settings asset's GUID is stored in `ProjectSettings/SceneLinkSettings.json`, not found by an asset search, because the search needs imported assets. (3) Texture slot names are kept for URP, HDRP and the built-in pipeline, chosen by the active pipeline. (4) The inspector shows and validates the config, but doesn't edit it (S5). | S1 |
| S4 | Move the generic processors into the package and call the settings hooks. Path matching comes from templates. Register the custom dependency for reimport on change. **Done 2026-12-18:** `unity/com.anarks2.scenelink/Editor/Import/`: `SceneLinkModelPostprocessor` (custom properties, colliders, textures, hooks) and `SceneLinkAssemblyPostprocessor` (part and assembly prefabs), ported from Space1's `BlenderAssetProcessor`, `BlenderObbFitter` and `SpacecraftPrefabAutomation` with every Space1 constant replaced by the config or the settings asset. `PathTemplateMatcher` replaces the `SpacecraftModelPath` regex; `SceneLinkConfigDependency` registers the custom dependency. Verified by 115 EditMode tests in Unity 6000.6.10f1, including every `path-cases.json` export path matching back to its asset type and metadata, and Space1's fitter and marker-token tests, moved into the package. Not yet checked against Space1's assets: that is Space1's adoption step A6 (no prefab diff). Decisions: (1) A new hook, `OnColliderBuilt`, because Space1 classifies colliders rather than every object with the property, and needs the source's properties when the collider exists. Custom-property values reach hooks as written in the file; parsing them (Space1 accepts `SHIP_INTERNAL`, `LOFI` and similar) stays in the project. (2) **Model Scope** setting: by default only FBX files in a template's folder (or one subfolder below it) are processed. Space1's processor touched every model, so Space1 may need *All Models* to keep its output. (3) A placeholder of a metadata definition matches only that definition's display names, so `Spacecraft/Shared/...` isn't read as a faction; `{name}` and `{section}` match any folder name. An override's template is used only when its `when` holds. (4) The part file prefix `Model_` stays built in, like the add-on's other file-name conventions; module tokens are canonicalised with `assembly.modulePrefix`. (5) The per-faction shared folder (`Spacecraft/<Faction>/Shared`) became a **Group Shared Folder Name** setting: a folder beside the asset's own folder. (6) `conventions.upAxis` `Z` and `Y` are supported for marker placement; other axes throw until a project needs them. (7) Behaviour that changed on the way: `legacyPrefixes` properties (`space1_collision_domain`) are now read; an empty `Materials` folder is no longer created beside each ship; the regenerate command is **Tools → SceneLink → Regenerate All Assembly Prefabs**; a missing settings asset or an invalid config logs an import error on each model. (8) The config file sits outside `Assets/`, so its hash is checked on editor load and focus, and a change re-registers the dependency and refreshes. Found, not changed: `ObbFitter`'s power iteration starts from X, so an exactly axis-aligned mesh long along Y or Z keeps X as its major axis and gets a capsule along X. Fixing it changes collider output, so it waits until after A6. | S3 |
| S5 | Inspector editing of the shared config with save-back to JSON; the "Reimport affected assets" action. **Done 2026-12-19:** `ConfigEditorView` (the controls), `ConfigEditSession` (edits, validation, saving) and `SceneLinkReimport` in the Unity package. Verified by EditMode tests in Unity 6000.6.10f1 that drive the controls in an editor window and check the saved file, and by `saved-format.json`, which both sides must write byte for byte. Not yet tried by hand in a real project (manual test guide 7.4 and 7.5). Decisions: (1) The controls are built from the JSON Schema, so a new schema field appears without UI code. The package holds a copy of the schema, synced and checked like the fixtures. (2) Edits stay in memory until saved, shared by every view of the file, and are kept across script reloads. An invalid config is never written. (3) A file that changed on disk meanwhile is overwritten only after asking. (4) Saving reimports the dependent models at once through the custom dependency, so the reimport action is for models imported before the settings existed, and for changed hook code. (5) Renaming a key doesn't rename its references; validation lists them. (6) References such as `customProperties.*.definition` are typed as text, not picked from a list, and edits aren't in Unity's undo history. | S4 |
| S6 | Project profiles: spacecraft and connector scene templates become config-driven, not built in. **Done 2026-12-25:** `assetTypes.*.sceneTemplate` (`scene_link/scene_template.py`) describes the collections, markers and pin rings a new scene starts with. The part kinds' `groupRoot`, `instanceMarkers` and `pinManifest` replace the export passes built in for `SPACECRAFT` and `SPLICING_CONNECTOR` (`scene_link/collection_export.py`). No asset type is special in the add-on any more; `space1.json` holds Space1's profile. Done with it: the built-in **Generic** part kind (`genericPart`), the metadata sidecar (`export`), export-path validation that accepts any path under the engine root's `Assets/`, and Unity's assembly finding part files by `fileNameTemplate` (`PartFileNames`). Decisions: (1) All of these are optional fields of v1, so existing configs stay valid. (2) Blender names a prefab marker with the token that the part's own file name gives, and Unity takes the token out of the file name by the same rule. (3) Generic parts need no metadata and are shared by the whole project, so they go to one folder without placeholders. (4) A missing faction or role is reported; the add-on no longer picks the first one. | S2 |

Follow-ups not yet given a step:

- The export panel sets only Name, Faction, Standard and Role as scene metadata. Other definitions are valid in the config but have no row.
- Connector manifests hold only the X and Y of each pin, so a ring around the X axis (Space1's) loses one coordinate. This is unchanged from before the config, and changing it would change the format that Space1's importer reads.

## Resolved questions

- **Should the config be readable at runtime?** No: it stays editor-only (decided 2026-12-25). The engine package loads it in the editor and nothing is shipped to builds. A game that needs some of the data at runtime, for example to check metadata values, should build its own asset from it in a settings hook (`OnModelImported`, `OnCustomProperty`), as Space1 does with its `CollisionDomain` enum. That keeps the config's format out of game code.
- **Should Blender write a sidecar with resolved metadata?** Yes, as an option (decided 2026-12-25): `export.metadataSidecar`, off by default, writes `<file>.scenelink.json` beside each exported file. It holds the asset type, part kind, collection, metadata (value key and display name) and each object's custom properties. It has no times or absolute paths, so exporting the same thing again gives the same file. Unity doesn't need it, because FBX custom properties work there. The option is in the shared config rather than a Blender preference, because whether an engine reads the file is a project matter.
- **Is FBX the format for every engine?** No (decided 2026-12-25). FBX is the format for Unity. A Godot or Unreal target would use whatever is standard for that engine, chosen by `project.engine` when such a target is added. Until then the add-on writes only FBX. File names in the config have no extension, so templates don't change with the format.
