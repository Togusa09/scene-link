# Shared project config and engine packages

**Status:** Draft, 2026-12-15. Not yet implemented. Revised 2026-12-15: Unity-side settings and extension points are a ScriptableObject subclassed by each project.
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
- **Sections (v1 draft):**

```jsonc
{
  "schemaVersion": "1.0",
  "project": { "name": "Space1", "engine": "unity", "assetsRoot": "Unity-Project" },
  "metadata": {
    "propertyPrefix": "scenelink_",          // key prefix for custom props written to .blend and FBX
    "legacyPrefixes": ["space1_"],           // read-only fallbacks
    "definitions": {                         // today's BULK_ASSET_SCHEMAS.metadata_definitions
      "faction": { "name": "Faction", "values": { "ARES": "Ares", "CORP": "Corp", "LEGACY": "Legacy" }, "aliases": { "NASA": "LEGACY" } }
    }
  },
  "assetTypes": {                            // today's BULK_ASSET_SCHEMAS.asset_types, plus engine import rules
    "SPACECRAFT": {
      "requiredMetadata": ["faction", "name"],
      "partKinds": {
        "HULL": { "collectionPath": "Spacecraft/Hull", "pathTemplate": "Assets/_Game/Spacecraft/{faction}/{name}/Models/{file}.fbx" }
      },
      "assembly": {                          // consumed by the engine package
        "enabled": true,
        "prefabFolder": "Prefabs",
        "authoredFolder": "Authored",
        "sharedModulesRoot": "Assets/_Game/Spacecraft/Shared",
        "modulePrefix": "Module_"
      }
    }
  },
  "conventions": {
    "prefabMarkerPrefix": "Prefab_",
    "pinMarkerPrefix": "Pin_",
    "colliders": { "mesh": ["UCX_", "MCDCX_"], "box": "UBX_", "sphere": "USP_", "capsule": "UCP_" },
    "textureSuffixes": { "albedo": "_Albedo", "normal": "_Normal", "mask": "_Mask" },
    "upAxis": "Z"
  },
  "customProperties": {                      // FBX custom properties the engine side receives
    "collision_domain": { "values": ["INTERNAL", "EXTERNAL_LOFI", "EXTERNAL_HIFI", "MOVABLE"] }
  }
}
```

- **Path templates are the single source** for export paths. The engine package matches imported assets by turning the same template into a pattern, so Blender writes and Unity recognises the same layout. This replaces the hand-written `SpacecraftModelPath` regex.

### 2. Editing and syncing

The JSON file is canonical. Each side can load it, edit it in its own UI, and write it back.

- **Blender:** the add-on preferences hold the config path, with auto-detection from the project root. The schema is loaded when a file opens and when the config changes. The existing `asset_type_config_io.py` export/import operators grow into "Load/Save project config". With no config, a minimal generic default is used. Space1's schemas stop being built in.
- **Unity:** the project's settings asset (see §3) references the config file. Its inspector, also shown on a **Project Settings → SceneLink** page, displays and validates the shared config and saves edits straight back to the JSON. The asset keeps no copy of the shared data. It also offers "Reimport affected assets" when the config changes.
- **Validation:** both sides validate against the same JSON Schema, and both report errors with a JSON path. An invalid config never silently falls back to defaults.

### 3. Engine packages

- **Layout:** `unity/com.togusa09.scenelink/` in this repository: an editor-only UPM package (`SceneLink.Editor` asmdef), installed by a `file:` path into a submodule or a git URL with `?path=/unity/com.togusa09.scenelink`.
- **Generic processors moved out of Space1:** custom-property capture, collider-prefix conventions and OBB fitting, texture-suffix assignment, marker-driven prefab spawning with axis compensation, and part/assembly prefab generation driven by `assetTypes.*.assembly`.
- **Settings and extension points: a ScriptableObject.** The package defines `SceneLinkUnitySettings : ScriptableObject`. Each project creates one settings asset under `Assets/`, either of that class or of its own subclass, and the Project Settings page finds it. The asset holds:
  - **The location of the shared config:** a path relative to the Unity project, set with a file picker, e.g. `../scenelink.config.json`. It's a path, not a `TextAsset`, because the file usually sits outside `Assets/` beside the Blender sources, and it's read with plain file IO anyway. Shared data is never copied into the asset (see [What goes where](#what-goes-where)).
  - **Unity-only settings:**
    - texture slot property names per render pipeline (today `_BaseMap`, `_BumpMap`, `_MaskMap` and `_MetallicGlossMap` are hard-coded)
    - collider layers
    - generated prefab and assembly folders, and the shared-module root, as asset references rather than strings
    - postprocess orders
  - **Virtual hooks** that a project overrides in its subclass, for example:
    - `OnCustomProperty(GameObject target, string key, object value)`
    - `OnModelImported(GameObject root, AssetImportContext context)`
    - `OnAssemblyBuilt(GameObject assemblyRoot)`

  The default implementations do nothing. A subclass can add typed, inspector-edited fields. Space1's `Space1SceneLinkSettings` holds a table from `collision_domain` values to its own `InteractionClassification.CollisionDomain` enum, and applies it in `OnCustomProperty`.
- **Composition later, if needed.** Subclassing gives one class per project, which is enough while a project has one set of hooks. If projects need several independent handlers, add a `[SerializeReference] List<SceneLinkHandler>` to the base class, with a small type-picker drawer. The virtual hooks stay, so existing subclasses keep working.
- **Ordering:** collider and property processing run early (today `-200`) and assembly late (today `200`), keeping the current behaviour.
- **Loading settings during import.** A postprocessor that loads another asset depends on import order. On a fresh clone, or after deleting `Library/`, the settings asset may not be loaded yet when the first model imports. Mitigations:
  - read the shared JSON with plain file IO, never through `AssetDatabase`
  - locate the settings asset by a known GUID or path, and fail loudly (no silent defaults) if it can't be loaded
  - register a custom dependency (a hash of the JSON and the settings asset) on every SceneLink-processed import, so a settings change reimports the affected models

  S3 includes a spike that confirms this on a clean `Library/` before the processors move.
- **Other engines:** a Godot or Unreal package would sit alongside in `godot/` or `unreal/`, reading the same file. Engine-specific fields live under an engine key (e.g. `"unity": { ... }`) only when they cannot be expressed generically.

#### What goes where

| Data | Lives in | Why |
| --- | --- | --- |
| Asset types, part kinds, metadata definitions, path templates, marker and collider prefixes, texture suffixes, custom-property value lists | `scenelink.config.json` | Blender and the engine must agree on it, and both can edit it |
| Render-pipeline property names, layers, output folders, import order, project hooks and typed value mappings | The Unity settings asset (subclass) | Only Unity uses it, and it benefits from asset references, typed enums and code |

### 4. Shared test fixtures

`tests/fixtures/config/` holds sample configs (minimal, Space1-like, invalid cases), and a table of `{ metadata → expected export path }` cases. pytest uses them for the add-on. The Unity package's EditMode tests load the same files (copied into the package's test folder by the build script). That way, path generation and path matching are checked against one source.

## Compatibility

- **.blend metadata** already uses `scenelink_*` keys, and `space1_*` is read as a fallback (`constants.LEGACY_CUSTOM_PROPS`, `metadata_props.py`). The config's `legacyPrefixes` replaces that hard-coded map.
- **Known leftovers to clean up:** `spacecraft_template.py` still writes `space1_*` keys directly. A few registered UI properties keep `space1_` names: `Scene.space1_bulk_export`, `space1_export_path`, `space1_limit_visible`, `space1_show_spacecraft_scaffold`.
- **Existing Unity assets:** the first Unity package release must regenerate Space1's prefabs with **no diff** from today's output. That is the acceptance test for moving the processors.

## Roadmap

| # | Step | Depends on |
| :---: | --- | :---: |
| S1 | JSON Schema v1 and fixtures. Export Space1's current constants as the reference config. Add a Python loader and validator with tests. | — |
| S2 | The add-on reads the config instead of `constants.py` domain tables. Preferences path and auto-detect; load/save operators; generic default. Fix the leftovers listed above. | S1 |
| S3 | Unity package skeleton: UPM layout, asmdef and a `com.unity.nuget.newtonsoft-json` dependency (`JsonUtility` can't read dictionaries). Add `SceneLinkUnitySettings`, the Project Settings page, the config loader and validator, fixture-driven EditMode tests and a CI job. **Spike:** settings and config load correctly on a clean `Library/` import. | S1 |
| S4 | Move the generic processors into the package and call the settings hooks. Path matching comes from templates. Register the custom dependency for reimport on change. | S3 |
| S5 | Inspector editing of the shared config with save-back to JSON; the "Reimport affected assets" action. | S4 |
| S6 | Project profiles: spacecraft and connector scene templates become config-driven, not built in. | S2 |

## Open questions

- Should the config also be readable at runtime (e.g. shipped to builds), or stay editor-only? The current assumption is editor-only.
- Should Blender write a per-asset sidecar with resolved metadata next to each FBX, so engines don't depend on FBX custom-property support? FBX custom properties work in Unity today, but not every engine imports them.
