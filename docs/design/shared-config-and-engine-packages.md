# Shared project config and engine packages

**Status:** Draft, 2026-12-15. Not yet implemented.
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
  "propertyMappings": {                      // FBX custom property -> engine-side handler id
    "collision_domain": { "values": ["INTERNAL", "EXTERNAL_LOFI", "EXTERNAL_HIFI", "MOVABLE"], "handler": "space1.collisionDomain" }
  }
}
```

- **Path templates are the single source** for export paths. The engine package matches imported assets by turning the same template into a pattern, so Blender writes and Unity recognises the same layout. This replaces the hand-written `SpacecraftModelPath` regex.

### 2. Editing and syncing

The JSON file is canonical. Each side can load it, edit it in its own UI, and write it back.

- **Blender:** the add-on preferences hold the config path, with auto-detection from the project root. The schema is loaded when a file opens and when the config changes. The existing `asset_type_config_io.py` export/import operators grow into "Load/Save project config". With no config, a minimal generic default is used. Space1's schemas stop being built in.
- **Unity:** a project setting (`ProjectSettings/SceneLinkSettings.asset`) points at the config file. A settings page shows and validates the config, can save it back, and offers "Reimport affected assets" when it changes.
- **Validation:** both sides validate against the same JSON Schema, and both report errors with a JSON path. An invalid config never silently falls back to defaults.

### 3. Engine packages

- **Layout:** `unity/com.togusa09.scenelink/` in this repository: an editor-only UPM package (`SceneLink.Editor` asmdef), installed by a `file:` path into a submodule or a git URL with `?path=/unity/com.togusa09.scenelink`.
- **Generic processors moved out of Space1:** custom-property capture, collider-prefix conventions and OBB fitting, texture-suffix assignment, marker-driven prefab spawning with axis compensation, and part/assembly prefab generation driven by `assetTypes.*.assembly`.
- **Extension points**, so project code stays in the project:
  - `ISceneLinkPropertyHandler`: registered by handler id from `propertyMappings`. It receives the GameObject and the raw value. Space1 implements `space1.collisionDomain` to set its `InteractionClassification` data.
  - `ISceneLinkImportCallbacks`: hooks before and after model processing and after assembly generation, for anything else a project needs.
- **Ordering:** collider and property processing run early (today `-200`) and assembly late (today `200`), keeping the current behaviour.
- **Other engines:** a Godot or Unreal package would sit alongside in `godot/` or `unreal/`, reading the same file. Engine-specific fields live under an engine key (e.g. `"unity": { ... }`) only when they cannot be expressed generically.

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
| S3 | Unity package skeleton: UPM layout, asmdef, settings asset, config loader and validator, fixture-driven EditMode tests, CI job. | S1 |
| S4 | Move the generic processors into the package with the extension points. Path matching comes from templates. | S3 |
| S5 | Unity config editor and save-back; reimport on change. | S4 |
| S6 | Project profiles: spacecraft and connector scene templates become config-driven, not built in. | S2 |

## Open questions

- Should the config also be readable at runtime (e.g. shipped to builds), or stay editor-only? The current assumption is editor-only.
- Should Blender write a per-asset sidecar with resolved metadata next to each FBX, so engines don't depend on FBX custom-property support? FBX custom properties work in Unity today, but not every engine imports them.
