# SceneLink for Unity (`com.anarks2.scenelink`)

The engine side of SceneLink. It reads the shared project config, `scenelink.config.json`, which the Blender add-on also reads, and it holds the project's Unity-only settings and import hooks. Editor only.

Status: the package skeleton from roadmap step S3 of [the design](../../docs/design/shared-config-and-engine-packages.md). It loads, validates and displays the config, and holds the settings and hooks. The import processors arrive in S4: until then, nothing calls the hooks.

## Install

From a submodule (changes show up straight away):

```json
"com.anarks2.scenelink": "file:../../Tools/scene-link/unity/com.anarks2.scenelink"
```

The path is relative to the project's `Packages/` folder. From git:

```json
"com.anarks2.scenelink": "https://github.com/Togusa09/scene-link.git?path=/unity/com.anarks2.scenelink"
```

It depends on `com.unity.nuget.newtonsoft-json`, which Unity installs with it. To run its tests in your project, add `"com.anarks2.scenelink"` to `testables` in `Packages/manifest.json`.

## Set up a project

1. Commit `scenelink.config.json`. The default place is the repository root, with `project.engineRoot` set to the Unity project folder relative to it (e.g. `"Unity-Project"`).
2. Open **Edit → Project Settings → SceneLink** and click **Create Settings Asset…**, or pick an existing asset. A project with its own hooks first creates an asset of its subclass (see below) with **Assets → Create**.
3. Set **Shared Config** to the config file, relative to the Unity project folder (the folder holding `Assets/`), e.g. `../scenelink.config.json`. **Browse…** picks it and makes the path relative.

The page shows whether the config is valid. Each error has a JSON path such as `$.assetTypes.SPACECRAFT.pathTemplate`. It warns when the config's `engineRoot` isn't this Unity project. **Reload Config** reads the file again; otherwise it is read again whenever it changes.

The chosen asset's GUID is stored in `ProjectSettings/SceneLinkSettings.json`. Commit that file with the asset.

## What goes where

| Data | Lives in |
| --- | --- |
| Asset types, part kinds, metadata values, path templates, marker and collider prefixes, texture suffixes | `scenelink.config.json`, shared with Blender. Never copied into the asset. |
| Material texture properties per render pipeline, collider layer, prefab folder names, shared-module folder, postprocess orders, project hooks | The settings asset (`SceneLinkUnitySettings` or a subclass) |

## Project hooks

Subclass `SceneLinkUnitySettings` in an editor assembly, and use an asset of the subclass as the project's settings:

```csharp
using SceneLink.Editor;
using UnityEngine;

[CreateAssetMenu(menuName = "MyGame/SceneLink Settings")]
public class MyGameSceneLinkSettings : SceneLinkUnitySettings
{
    [SerializeField] LayerMask movableLayer;   // subclasses add their own inspector fields

    public override void OnCustomProperty(GameObject target, string key, object value)
    {
        // key is the config's customProperties key, without the property prefix.
    }
}
```

| Hook | Called |
| --- | --- |
| `OnCustomProperty(GameObject target, string key, object value)` | for each SceneLink custom property on an imported object |
| `OnModelImported(GameObject root, AssetImportContext context)` | once per imported model, after the generic processing |
| `OnAssemblyBuilt(GameObject assemblyRoot)` | after an assembly prefab is built, before it is saved |

The defaults do nothing.

## Code

| Type | Does |
| --- | --- |
| `SceneLinkConfigLoader` | Reads a config with plain file IO, validates it, and caches it until the file changes. `Load` throws `SceneLinkConfigException`, which lists every error. |
| `SceneLinkConfigValidator` | The two validation layers: structure (the JSON Schema's rules) and cross-references. It ports `scene_link/project_config.py` and reports the same errors at the same paths. |
| `SceneLinkConfig` | A validated config: typed views with the schema's defaults filled in. |
| `SceneLinkUnitySettings` | The settings asset and its hooks. `LoadConfig()` loads the config it points at. |
| `SceneLinkSettingsLocator` | Finds the settings asset. `Load()` for editor code; `TryLoadForImport(context, out settings)` inside an import. |

### Loading settings during an import

On a fresh `Library/`, models can import before the settings asset does, so the asset can't be loaded yet. `TryLoadForImport` declares an artifact dependency on the settings asset and returns false in that case. The caller skips its work quietly, and Unity imports the model again in the same refresh, once the settings asset is ready. It also reimports it whenever the settings change. Any other problem, such as no settings asset chosen or an asset whose script is missing, throws `SceneLinkSettingsException`. There are no silent defaults.

```csharp
class MyPostprocessor : AssetPostprocessor
{
    void OnPostprocessModel(GameObject root)
    {
        if (!SceneLinkSettingsLocator.TryLoadForImport(context, out var settings))
            return;                                   // reimported once the settings asset is ready
        SceneLinkConfig config = settings.LoadConfig(); // throws if the config is missing or invalid
        // ...
    }
}
```

## Tests

`Tests/Editor/` holds EditMode tests (`SceneLink.Editor.Tests`). They read the shared fixtures in `Tests/Editor/Fixtures/config/`, which are copies of the repository's `tests/fixtures/config/`. Among them is `validation-cases.json`: about 1,900 single edits to valid configs, with the errors the Python validator reports for each. The C# validator must report the same.

Don't edit the copies. Change the originals, then run `python -m tests.unity_package` from the repository root (`build.ps1` runs it too). It refreshes the copies and writes any missing `.meta` file. A pytest test fails if the copies or `.meta` files are out of date.

To run the tests, open `unity/SceneLinkTestProject` in Unity 6000.6 and use the Test Runner, or run them from the command line:

```powershell
Unity.exe -batchmode -projectPath unity/SceneLinkTestProject -runTests -testPlatform EditMode -testResults results.xml
```

The test project also holds `SettingsLoadSpike`, a postprocessor that loads the settings while a model imports. Its test checks the outcome. To run it again, delete the project's `Library/` first.

### CI

The `unity-tests` job in `.github/workflows/build.yml` runs the tests with [GameCI](https://game.ci/docs/github/test-runner). It needs the repository secrets `UNITY_LICENSE`, `UNITY_EMAIL` and `UNITY_PASSWORD` ([activation](https://game.ci/docs/github/activation)). Without them, its steps are skipped with a notice.
