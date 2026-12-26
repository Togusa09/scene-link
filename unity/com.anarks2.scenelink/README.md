# SceneLink for Unity (`com.anarks2.scenelink`)

The engine side of SceneLink. It reads the shared project config, `scenelink.config.json`, which the Blender add-on also reads, and it holds the project's Unity-only settings and import hooks. Editor only.

Status: roadmap steps S3 (skeleton), S4 (import processors), S5 (config editing) and S6 (project profiles) of [the design](../../docs/design/shared-config-and-engine-packages.md). It loads, validates and edits the config, holds the settings and hooks, and processes imported models: colliders, textures, custom properties, and part and assembly prefabs.

For a step-by-step setup of Blender and Unity together, see the [setup guide](../../docs/SETUP_GUIDE.md) and the [Hangar example](../../examples/hangar/README.md).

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

## Edit the config

Open **Edit Shared Config** in the settings inspector or on the Project Settings page. Every part of the config is there, with the schema's descriptions as tooltips.

- Edits stay in memory until **Save Config** writes the JSON file. **Revert** drops them and reads the file again. Unsaved edits survive selecting something else and script reloads. Closing the editor asks first.
- Each edit is validated. Errors show beside their field and in a list, and an invalid config can't be saved.
- A property that the file leaves out shows its default in grey, and stays out of the file until you set it. Emptying an optional field takes it out again.
- The file keeps the order of entries, which is the menu order in Blender; ▲ and ▼ change it. Renaming a key doesn't rename what refers to it: the errors list those places.
- If the file changed since you started editing, for example in Blender, saving asks before overwriting it.
- Saving writes the same format as **Save Project Config** in Blender: two-space indent, one array item per line. The first save of a file formatted by hand can therefore change more lines than you edited.
- Undo (Ctrl+Z) covers only the text field you are typing in.

Blender keeps the config it has loaded: click **Reload** in the add-on preferences after saving here. Moving a path template doesn't move files that are already exported.

A file that isn't valid JSON has to be fixed in a text editor first.

## What goes where

| Data | Lives in |
| --- | --- |
| Asset types, part kinds, metadata values, path templates, marker and collider prefixes, texture suffixes | `scenelink.config.json`, shared with Blender. Never copied into the asset. |
| Model scope, material texture properties per render pipeline, collider layer, prefab folder names, shared folders, postprocess orders, project hooks | The settings asset (`SceneLinkUnitySettings` or a subclass) |

## What an import does

Two `AssetPostprocessor`s run on imported models.

**`SceneLinkModelPostprocessor`** (order `-200` by default) processes each model in scope. **Model Scope** in the settings is either *Config Paths* (the default: only FBX files in a folder that one of the config's path templates gives, or in the folder of Generic parts, optionally one subfolder below it) or *All Models*. For each model it:

1. Reads the SceneLink custom properties (`customProperties` in the config) from each object's FBX user properties. A property is named with the config's `propertyPrefix` plus its key, e.g. `scenelink_collision_domain`; the `legacyPrefixes` are read too.
2. Builds colliders from objects named with the `conventions.colliders` prefixes. A mesh prefix (`UCX_`, `MCDCX_`) gives a convex `MeshCollider` on the object. Box, sphere and capsule prefixes (`UBX_`, `USP_`, `UCP_`) give a primitive fitted to the vertices as an oriented box, on a child named `__SL_PrimitiveCollider`. The object's renderers are disabled. **Collider Layer**, when set, goes on both.
3. Assigns textures named `<Model><Suffix>` (`conventions.textureSuffixes`) to the model's materials, from the model's folder, a sibling `Textures` folder or a child `Textures` folder. The material properties come from the settings for the active render pipeline.
4. Calls the hooks: `OnColliderBuilt` for each collider, `OnCustomProperty` for each property, then `OnModelImported`.

**`SceneLinkAssemblyPostprocessor`** (order `200`) handles asset types with `"assembly": { "enabled": true }`. When a part file of one is imported, it regenerates that asset's prefabs once the import finishes:

- The asset's folder is the parent of the template's folder, e.g. `Assets/_Game/Spacecraft/Ares/Shuttle` for `.../Shuttle/Models`. Its name is the template's `{name}`, or the folder's name.
- Each part file gets a prefab of the same name in the **Generated Prefab Folder** beside the models folder. Its token is the part of the file name that `{part}`, `{section}` and `{collection}` give in the config's `fileNameTemplate`: `Deck_01_Bridge` for `Model_Shuttle_Deck_01_Bridge.fbx` with `Model_{name}_{part}_{section}`. Without a template it is the whole file name. The older fixed form `Model_<Name>_<Token>` is always recognised. Files that fit nothing are listed in a warning and left out of the assembly. A prefab of the same name in its **Authored** subfolder replaces the generated one wherever it is placed.
- `<Name>_Assembly.prefab` holds every part that is neither a module (its token starts with `assembly.modulePrefix`) nor placed by a marker. `OnAssemblyBuilt` is called before it is saved. With `assembly.combinedPrefab` set to `false`, this prefab isn't made, and markers place nothing.
- Every `Prefab_<Token>[_<Index>]` marker (`conventions.prefabMarkerPrefix`) in a placed part gets that token's prefab at the marker's position and rotation, recursively. The rotation is corrected for `conventions.upAxis` (`Z` or `Y`). A token is looked up in the asset's own parts, then in the **Group Shared Folder** beside the asset's folder (e.g. `Spacecraft/Ares/Shared`), then in the **Shared Modules Root**, then among the models of Generic parts (the config's `genericPart.folder`). Last, a token without the `modulePrefix` is tried with it.

**Tools → SceneLink → Regenerate All Assembly Prefabs** regenerates every asset that has exported part files.

A processed model depends on the settings asset and on the config file's content, so changing either reimports it. The config usually lives outside `Assets/`, where Unity doesn't watch files, so the package checks it when the editor loads and when it regains focus, and refreshes the asset database when it has changed.

**Reimport Affected Assets**, in the inspector and under **Tools → SceneLink**, imports every model in the Model Scope again. Saving the config doesn't need it. Use it for models imported before the settings asset was chosen, which don't depend on the config yet, and after changing a hook's code.

If no settings asset is chosen, or the config is invalid, each model import logs an error saying what to fix.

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
| `OnColliderBuilt(ColliderBuildInfo collider)` | for each collider built from a prefixed object; it has the source object, the object holding the collider, the shape and the source's SceneLink custom properties |
| `OnCustomProperty(GameObject target, string key, object value)` | for each SceneLink custom property on an imported object, with the value as written in the file |
| `OnModelImported(GameObject root, AssetImportContext context)` | once per imported model, after the generic processing |
| `OnAssemblyBuilt(GameObject assemblyRoot)` | after an assembly prefab is built, before it is saved |

The defaults do nothing.

## Code

| Type | Does |
| --- | --- |
| `SceneLinkConfigLoader` | Reads a config with plain file IO, validates it, and caches it until the file changes. `Load` throws `SceneLinkConfigException`, which lists every error. |
| `SceneLinkConfigValidator` | The two validation layers: structure (the JSON Schema's rules) and cross-references. It ports `scene_link/project_config.py` and reports the same errors at the same paths. |
| `SceneLinkConfig` | A validated config: typed views with the schema's defaults filled in. |
| `ConfigSchema` | The JSON Schema's nodes, from the package's copy in `Editor/Config/Schema/`: what the config editor builds its controls and new entries from. |
| `ConfigEditSession` | The edited copy of a config file: edits, validation, saving, and the check for changes on disk. |
| `ConfigEditorView` | The inspector's config editor. |
| `SceneLinkReimport` | **Reimport Affected Assets**. |
| `SceneLinkUnitySettings` | The settings asset and its hooks. `LoadConfig()` loads the config it points at. |
| `SceneLinkSettingsLocator` | Finds the settings asset. `Load()` for editor code; `TryLoadForImport(context, out settings)` inside an import. |
| `SceneLinkModelPostprocessor`, `SceneLinkAssemblyPostprocessor` | The import steps above. |
| `PathTemplateMatcher` | Turns the config's path templates into patterns, and tells which asset type and part kind wrote a file, with its placeholder values. |
| `PartFileNames` | Takes a part's token out of its file name, by the config's file-name templates. |
| `ColliderBuilder`, `ObbFitter` | Colliders from prefixed objects, and the oriented fit for primitives. |
| `TextureAssigner` | Textures by suffix. |
| `CustomPropertyReader` | Picks SceneLink custom properties out of FBX user properties. |
| `AssemblyBuilder`, `PrefabTokens` | Part and assembly prefabs, and the marker-token rules. |
| `SceneLinkConfigDependency` | The custom dependency on the config file's content, and the retry of skipped imports. |

### Loading settings during an import

On a fresh `Library/`, models can import before the settings asset does, so the asset can't be loaded yet. `TryLoadForImport` declares an artifact dependency on the settings asset and returns false in that case. The caller skips its work quietly, and Unity imports the model again in the same refresh, once the settings asset is ready. It also reimports it whenever the settings change.

In some projects Unity can't load the settings asset while the editor starts, even though it was imported long ago, and nothing would trigger that second import. The cause isn't known: it was seen in a URP project in Unity 6000.7.1f1, where other assets did load, and `SceneLinkTestProject` doesn't show it. `TryLoadForImport` also marks the model with the custom dependency `SceneLink/SettingsRetry`, and `SceneLinkConfigDependency` has the marked models imported again once the editor is idle. A batch run with `-quit` can end before that happens.

Any other problem, such as no settings asset chosen or an asset whose script is missing, throws `SceneLinkSettingsException`. There are no silent defaults.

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

`Tests/Editor/` holds EditMode tests (`SceneLink.Editor.Tests`). They read the shared fixtures in `Tests/Editor/Fixtures/config/`, which are copies of the repository's `tests/fixtures/config/`. Among them is `validation-cases.json`: single edits to valid configs, with the errors the Python validator reports for each. The C# validator must report the same.

`Editor/Config/Schema/` holds a copy of the JSON Schema in the same way.

Don't edit the copies. Change the originals, then run `python -m tests.unity_package` from the repository root (`build.ps1` runs it too). It refreshes the copies and writes any missing `.meta` file. A pytest test fails if the copies or `.meta` files are out of date.

To run the tests, open `unity/SceneLinkTestProject` in Unity 6000.6 and use the Test Runner, or run them from the command line:

```powershell
Unity.exe -batchmode -projectPath unity/SceneLinkTestProject -runTests -testPlatform EditMode -testResults results.xml
```

The test project also holds `SettingsLoadSpike`, a postprocessor that loads the settings while a model imports. Its test checks the outcome. To run it again, delete the project's `Library/` first.

### CI

The `unity-tests` job in `.github/workflows/build.yml` runs the tests with [GameCI](https://game.ci/docs/github/test-runner). It needs the repository secrets `UNITY_LICENSE`, `UNITY_EMAIL` and `UNITY_PASSWORD` ([activation](https://game.ci/docs/github/activation)). Without them, its steps are skipped with a notice.
