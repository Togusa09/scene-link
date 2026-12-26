# Changelog

## 0.5.0 - 2026-12-26

- New optional config field `assembly.combinedPrefab`, on by default. With `false`, an asset type gets a prefab per part file and no `<Name>_Assembly.prefab`. An assembly prefab made earlier is not deleted.

## 0.4.1 - 2026-12-26

- Fixed: in some projects, a model imported while the editor starts, for example after a pull or an export with Unity closed, lost its colliders, textures and custom properties without a message, because Unity couldn't load the settings asset at that point. Such models are now imported again once the editor has started. Every model is imported once more after this update, because Unity could go back to the incomplete import results when the config changed.

## 0.4.0 - 2026-12-25

- The assembly finds part files, and the tokens markers name them by, with the config's `fileNameTemplate`s. The fixed form `Model_<Name>_<Token>` still works. Part files that fit no template are listed in a warning.
- Generic parts (`genericPart` in the config): their folder is in the Model Scope, and markers can place their models. A match in that folder has no asset type (`PathTemplateMatch.IsGeneric`).
- A marker without the module prefix finds a module when nothing else has its name.
- The validator and the config editor know the new optional fields: `genericPart`, `export`, `sceneTemplate`, `groupRoot`, `instanceMarkers` and `pinManifest`. The editor has number fields.
- Changed: `PrefabTokens.PartFilePrefix` is no longer public and `PrefabTokens.PartNamePrefix` is gone; use `PartFileNames`.

## 0.3.0 - 2026-12-19

- Edit the shared config in the settings inspector and save it back to `scenelink.config.json` (roadmap step S5). The controls come from the config's JSON Schema. Errors show beside their field and block saving.
- **Reimport Affected Assets**, in the inspector and under Tools > SceneLink, imports every model in the Model Scope again.

## 0.2.0 - 2026-12-18

- Import processors (roadmap step S4), moved from Space1 and driven by the config: custom properties, colliders from name prefixes with oriented primitive fitting, textures by suffix, and part and assembly prefabs at `Prefab_` markers. Imported files are recognised from the config's path templates.
- New settings: Model Scope and Group Shared Folder Name. New hook: `OnColliderBuilt`.
- A config change reimports the processed models (custom dependency `SceneLink/Config`).
- Menu: Tools > SceneLink > Regenerate All Assembly Prefabs.

## 0.1.0 - 2026-12-16

- First version (roadmap step S3): config loader and validator, `SceneLinkUnitySettings` with its hooks, the settings locator, and the Project Settings page. Includes EditMode tests that run against the shared fixtures.
