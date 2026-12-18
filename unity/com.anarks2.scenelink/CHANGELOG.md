# Changelog

## 0.2.0 - 2026-12-18

- Import processors (roadmap step S4), moved from Space1 and driven by the config: custom properties, colliders from name prefixes with oriented primitive fitting, textures by suffix, and part and assembly prefabs at `Prefab_` markers. Imported files are recognised from the config's path templates.
- New settings: Model Scope and Group Shared Folder Name. New hook: `OnColliderBuilt`.
- A config change reimports the processed models (custom dependency `SceneLink/Config`).
- Menu: Tools > SceneLink > Regenerate All Assembly Prefabs.

## 0.1.0 - 2026-12-16

- First version (roadmap step S3): config loader and validator, `SceneLinkUnitySettings` with its hooks, the settings locator, and the Project Settings page. Includes EditMode tests that run against the shared fixtures.
