# Setting up SceneLink in a project

This guide sets up SceneLink for any project: one config file, the Blender add-on, and the Unity package. For a worked example, with every file and every click, see the [Hangar example](../examples/hangar/README.md). To test a build end to end, use the [manual test pass](MANUAL_TEST_GUIDE.md).

SceneLink has two halves that share one file:

- The **Blender add-on** (`scene_link/`) stores metadata in your .blend files, works out where each FBX goes, and exports it.
- The **Unity package** (`unity/com.anarks2.scenelink/`) recognises those FBX files when Unity imports them. It builds colliders, assigns textures, passes metadata to your own code, and assembles prefabs.
- **`scenelink.config.json`** describes your project to both halves: asset types, metadata values, folder layout and naming conventions. Neither half has a built-in project domain, so a new project needs no code changes.

## What you need

- Blender 5.0 or later.
- Unity 6 (6000.0 or later). The package is tested on 6000.6.
- A repository that holds both the Blender sources and the Unity project. The usual layout is:

```
MyGame/
├── scenelink.config.json      ← the shared config, committed
├── Art-Source/                ← .blend files, anywhere below the config
│   └── Props/Crate.blend
└── Unity/                     ← the Unity project (the folder holding Assets/)
    ├── Assets/
    ├── Packages/manifest.json
    └── ProjectSettings/
```

The config can live elsewhere. What matters is that the add-on can find it from your .blend files (see [Step 2](#step-2-set-up-blender)) and that Unity can be pointed at it (see [Step 3](#step-3-set-up-unity)).

## Step 1: Write the config

Create `scenelink.config.json` at the repository root. The smallest valid config names the project and one asset type:

```json
{
  "schemaVersion": "1.0",
  "project": { "name": "MyGame", "engine": "unity", "engineRoot": "Unity" },
  "assetTypes": {
    "GENERAL": { "label": "General Model", "pathTemplate": "Assets/Art/Models" }
  }
}
```

`engineRoot` is the Unity project folder, relative to the config file. Every path template is relative to it.

The format is defined by [`schema/scenelink.config.schema.json`](../schema/scenelink.config.schema.json). Add `"$schema": "<relative path to that file>"` to get completion and checking in editors that support JSON Schema. Unknown keys are errors, so typos are caught.

### Metadata definitions

A definition is a field with a fixed list of values, such as a faction, a biome or a material. Each value has a key, which is stored in .blend files, and a display name, which goes into folder names:

```json
"metadata": {
  "propertyPrefix": "scenelink_",
  "definitions": {
    "faction": {
      "label": "Faction",
      "values": { "ROVERS": "Rovers", "MINERS": "Miners" },
      "aliases": { "OLD_ROVERS": "ROVERS" }
    }
  }
}
```

- Keys are upper case. `aliases` let old keys in existing files read as current ones.
- `propertyPrefix` (default `scenelink_`) starts every custom property that SceneLink writes to .blend and FBX files. If you rename it, list the old one in `legacyPrefixes` so existing files still read.
- Besides your definitions, two free-text fields are built in: `{name}` and `{section}`.

### Asset types and path templates

An asset type is a kind of thing you export. Its `pathTemplate` is the folder its FBX files go to:

```json
"assetTypes": {
  "PROP": {
    "label": "Prop",
    "requiredMetadata": ["name"],
    "pathTemplate": "Assets/Art/Props/{name}/Models",
    "partKinds": {
      "MODEL": {
        "label": "Model",
        "collectionPath": "90_Export",
        "pathTemplate": "Assets/Art/Props/{name}/Models",
        "fileNameTemplate": "{collection}",
        "exportChildren": true,
        "includeLooseObjects": true
      }
    }
  },
  "VEHICLE": {
    "label": "Vehicle",
    "requiredMetadata": ["faction", "name"],
    "pathTemplate": "Assets/Art/Vehicles/{faction}/{name}/Models",
    "partKinds": {
      "PART": {
        "label": "Part",
        "collectionPath": "90_Export",
        "pathTemplate": "Assets/Art/Vehicles/{faction}/{name}/Models",
        "fileNameTemplate": "Model_{name}_{collection}",
        "exportChildren": true
      }
    },
    "assembly": { "enabled": true, "modulePrefix": "Module_" }
  }
}
```

- A template is a folder, never a file name. It uses forward slashes, and it can't be absolute or contain `..`.
- A placeholder of a definition receives the value's display name: faction `ROVERS` gives `Rovers`. If any placeholder is empty, no path is made, and the add-on won't export.
- `requiredMetadata` lists the fields the export panel asks for and checks.
- `partKinds` are what the export panel writes. An asset type without them can export only [Generic parts](#generic-parts). Each part kind names a collection (`collectionPath`, a `/`-separated path such as `90_Export`) and the folder its files go to (`pathTemplate`). With `exportChildren`, each collection inside it becomes one FBX; with `includeLooseObjects` as well, the objects directly in it become one more, named after the .blend file. Without `exportChildren`, the whole collection is one file.
- `fileNameTemplate` is the file name the add-on suggests, without `.fbx`: letters, digits, `_` and `-`, the same placeholders as a path, `{part}` for the part kind's label and `{collection}` for the exported collection's name (an `EXP_` prefix and a `.001` suffix are dropped, spaces become `_`). Values have spaces removed. Text in `[brackets]` is left out when one of its placeholders is empty or its `conditionalMetadata` condition doesn't hold: `"Model_{part}_{faction}[_{grade}]"`. A part kind can have its own, which wins over the asset type's. Without one, each item is named after its collection. Unity uses the same template to recognise part files. A field a template uses gets a row in the export panel.
- `pathTemplateOverrides` gives alternative folders under conditions, tried in order. For example, `[{ "when": { "faction": "MINERS" }, "pathTemplate": "Assets/Art/Mining/{name}/Models" }]`. `conditionalMetadata` makes a field required only under a condition.
- `sceneTemplate` lists the collections, markers and placeholder objects a new scene starts with, and a part kind can group its objects or turn collection instances into markers. [PROJECT_CONFIG.md](PROJECT_CONFIG.md#scene-templates) describes these.
- `assembly` is read only by the engine side. With `"enabled": true`, Unity builds a prefab per part file and an assembly prefab per asset. Add `"combinedPrefab": false` for the part prefabs only (see [Assembled prefabs](#assembled-prefabs)).

The same templates tell Unity which imported files came from SceneLink, so Blender and Unity can't disagree about the folder layout.

### Generic parts

Besides your part kinds, every asset type can export **Generic** parts: reusable pieces such as detail greebles that need no metadata. Each collection inside `90_Export/EXP_Generic` exports as `<collection>.fbx` to one folder, `Assets/Models/Generic` unless you change it:

```json
"genericPart": { "folder": "Assets/Art/Greebles" }
```

### Conventions

These have defaults, so list them only to change them:

```json
"conventions": {
  "prefabMarkerPrefix": "Prefab_",
  "pinMarkerPrefix": "Pin_",
  "colliders": { "mesh": ["UCX_", "MCDCX_"], "box": ["UBX_"], "sphere": ["USP_"], "capsule": ["UCP_"] },
  "textureSuffixes": { "albedo": "_Albedo", "normal": "_Normal", "mask": "_Mask" },
  "upAxis": "Z"
}
```

| Convention | Meaning |
| --- | --- |
| `colliders` | Object-name prefixes that become colliders in Unity. A mesh prefix gives a convex mesh collider; box, sphere and capsule prefixes give a primitive fitted to the object's vertices. Prefixes are compared ignoring case. |
| `textureSuffixes` | Unity assigns `<Model><Suffix>` textures, such as `Crate_Albedo.png`, to the model's materials. |
| `prefabMarkerPrefix` | Empties named `Prefab_<Token>` or `Prefab_<Token>_<Index>` mark where Unity places another part's prefab. |
| `upAxis` | The up axis of exported files. The add-on exports Z up and -Y forward. Unity supports `Z` and `Y` for marker placement. |

### Custom properties

A custom property is per-object metadata that Unity receives, such as which surface a collider is made of:

```json
"customProperties": {
  "surface": { "definition": "surface", "description": "Surface of a collider." }
}
```

In Blender it appears in **Object → SceneLink Metadata**, and the add-on writes it to the object as `scenelink_surface`. FBX export carries it to Unity, where your project's settings class receives it (see [Hooks](#hooks)). `definition` names the metadata definition that lists its values.

### Checking the config

Both halves validate the config against the same rules and report every error with a JSON path, for example `$.assetTypes.VEHICLE.pathTemplate: unknown placeholder {ship}`. An invalid config is never replaced by defaults. Blender disables exporting until it is fixed, and Unity logs an import error on each model.

To check a config from the command line in this repository:

```powershell
python -c "from scene_link import project_config; project_config.read_config_file('path/to/scenelink.config.json'); print('ok')"
```

## Step 2: Set up Blender

### Install the add-on

Build the zip with `pwsh -File build.ps1` (it runs the tests, then writes `dist/scene_link-vX.Y.Z-blender5.zip`). In Blender, open **Edit → Preferences → Add-ons**, choose **Install from Disk** from the menu at the top right, pick the zip and enable **SceneLink Publisher**. [INSTALLATION.md](INSTALLATION.md) covers installing from a folder or a symlink while you develop the add-on.

### Point it at the config

The add-on takes the first of these:

1. A `scenelink.config.json` in the .blend file's folder or any folder above it.
2. **Project Config** in the add-on's preferences.
3. The `SCENELINK_CONFIG` environment variable.

With the config at the repository root, step 1 finds it and no setup is needed. Because the .blend file's own config comes first, one Blender can work on several projects: each .blend uses the config of the project it sits in. The preference is only a fallback for .blend files outside any project. The preferences show which config is in use, its errors if it is invalid, and its contents as a tree. **Reload** reads it again after you edit it. [PROJECT_CONFIG.md](PROJECT_CONFIG.md) has the details.

The Unity project comes from the config's `engineRoot`, then the **Unity Project Path** preference, then the `SCENELINK_UNITY_PROJECT_PATH` environment variable. Set `engineRoot`: it works on every machine, and it keeps each project exporting into its own Unity project.

### Export a model

1. Save the .blend file. Metadata is stored in it.
2. In the 3D viewport, press **N** and open the **SceneLink** tab. The **SceneLink Export** panel is the only export panel.
3. Pick the **Asset Type** and fill in the metadata it asks for.
4. Under **Scaffolding**, click **Create Export Collections** to add the asset type's scene template (`00_Reference` and `01_Models` when the config has none) and each part kind's `collectionPath`. It leaves collections that already exist alone.
5. Put what you want to export in the export collection: a collection inside it per file, or, with `includeLooseObjects`, objects directly in it.
6. Click **Refresh List**. Each row is one file, with its name, part kind and path from the config. Untick **Include** to skip one, or click **Edit** to change its part kind or path. A path can be anywhere inside the Unity project's `Assets/`.
7. Click **Export All Included**. Each FBX is written with SceneLink's export settings: Z up, -Y forward, scale 1 and custom properties included. Hidden objects are exported too unless **Filter Export Set by Visible** is ticked.

Without a project config, the add-on uses a generic default: one asset type, General, whose part kind exports `90_Export` to `Assets/Models` in the Unity project.

To give objects a custom property, select them and use **Object → SceneLink Metadata**.

## Step 3: Set up Unity

### Install the package

Add it to `Packages/manifest.json`. From a git submodule, so local changes show up straight away (the path is relative to `Packages/`):

```json
"com.anarks2.scenelink": "file:../../Tools/scene-link/unity/com.anarks2.scenelink"
```

Or from git:

```json
"com.anarks2.scenelink": "https://github.com/Togusa09/scene-link.git?path=/unity/com.anarks2.scenelink"
```

Unity installs its dependency, `com.unity.nuget.newtonsoft-json`, with it.

### Create the settings asset

1. Open **Edit → Project Settings → SceneLink** and click **Create Settings Asset…**. If your project has its own hooks, first create an asset of your subclass with **Assets → Create**, then pick it here.
2. Set **Shared Config** to the config file, relative to the Unity project folder, for example `../scenelink.config.json`. **Browse…** picks it and makes the path relative.
3. The page shows whether the config is valid, and warns when its `engineRoot` isn't this Unity project.
4. Commit the asset and `ProjectSettings/SceneLinkSettings.json`, which records which asset is the project's.

Until a settings asset is chosen, every model import logs an error that says so. Models imported before that were not processed, so click **Reimport Affected Assets** on the settings page once.

### Edit the config from Unity

**Edit Shared Config** on the same page edits the config and saves it back to the JSON file. An invalid config can't be saved. After saving, click **Reload** in the add-on preferences so Blender uses the change. See [the package README](../unity/com.anarks2.scenelink/README.md#edit-the-config).

### Settings

| Setting | Default | Meaning |
| --- | --- | --- |
| Shared Config | `../scenelink.config.json` | The config, relative to the Unity project folder |
| Model Scope | Config Paths | *Config Paths*: only FBX files in a folder that a path template gives (or one subfolder below it). *All Models*: every imported model. |
| Texture slots | URP, HDRP and built-in names | Material properties that receive albedo, normal and mask textures, chosen by the active render pipeline |
| Collider Layer | empty | A layer for generated colliders. Empty keeps the imported layer. |
| Generated Prefab Folder Name | `Prefabs` | Folder beside each asset's models folder that receives generated prefabs |
| Authored Prefab Folder Name | `Authored` | Folder inside it whose prefabs replace generated ones of the same name |
| Group Shared Folder Name | `Shared` | Folder beside each asset's own folder, holding prefabs shared by the assets there |
| Shared Modules Root | none | Folder of prefabs shared by every asset |
| Postprocess orders | `-200`, `200` | When the per-model step and the assembly step run, relative to other postprocessors |

### What happens on import

For each model in scope, Unity:

1. reads the SceneLink custom properties of each object;
2. builds colliders from objects named with collider prefixes, and disables their renderers;
3. assigns textures named `<Model><Suffix>` from the model's folder, a sibling `Textures` folder or a child `Textures` folder;
4. calls your hooks.

Changing the config or the settings asset reimports the models SceneLink processed. The config usually sits outside `Assets/`, where Unity doesn't watch files, so the package checks it when the editor loads and whenever the editor regains focus.

### Assembled prefabs

For an asset type with `"assembly": { "enabled": true }`, each asset's folder is the parent of its template folder, for example `Assets/Art/Vehicles/Rovers/Rover` for `.../Rover/Models`. Its name is the `{name}` value, or the folder's name.

- Each part file gets a prefab of the same name in the generated prefab folder. Its **token** is the part of the file name that `{part}`, `{section}` and `{collection}` give in the `fileNameTemplate`: with `Model_{name}_{collection}`, `Model_Rover_Wheel.fbx` has the token `Wheel`. Without a template, the whole file name is the token.
- `<Name>_Assembly.prefab` holds every part, except modules (tokens starting with `modulePrefix`) and parts that a marker places. `"combinedPrefab": false` in the `assembly` block turns it off, for parts that are used separately, such as a plug and its socket. Markers then place nothing, and an assembly prefab made earlier stays until you delete it.
- Each `Prefab_<Token>` empty inside a placed part gets that token's prefab at the empty's position and rotation, recursively. A token is looked up in the asset's own parts first, then in the group's shared folder, then in the shared modules root, then among the Generic parts.
- **Tools → SceneLink → Regenerate All Assembly Prefabs** rebuilds everything.

### Hooks

Game-specific behaviour goes in a subclass of `SceneLinkUnitySettings`, in an editor assembly. The package calls it during import:

| Hook | Called |
| --- | --- |
| `OnColliderBuilt(ColliderBuildInfo collider)` | for each collider built, with the source object, the object holding the collider, its shape and the source's custom properties |
| `OnCustomProperty(GameObject target, string key, object value)` | for each custom property on an imported object; `key` has no prefix, and `value` is as written in the file |
| `OnModelImported(GameObject root, AssetImportContext context)` | once per model, after everything else |
| `OnAssemblyBuilt(GameObject assemblyRoot)` | before an assembly prefab is saved |

A subclass can add its own inspector fields, such as a table from metadata values to game types. The [Hangar example](../examples/hangar/README.md#5-add-game-specific-behaviour) maps a `surface` property to physics materials.

## Current limits

These are tracked in the [roadmap](design/shared-config-and-engine-packages.md#roadmap).

- **Export panel rows.** The panel can set Name, Faction, Standard and Role. Other definitions are valid in the config, and usable as custom properties, but the panel can't set them as scene metadata yet. Name your grouping field `faction` if it should appear in paths.
- **FBX only.** Other engines would use their own standard format; none is supported yet.

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| The export panel shows config errors and won't export | The config is invalid. Each error names its JSON path; fix it and click **Reload** in the add-on preferences. |
| The export path is empty | A field in the template is empty. Fill in the metadata the panel asks for. |
| **Refresh List** finds nothing to export | Add the part kind's `collectionPath` collection (**Create Export Collections**) and put collections or objects in it. |
| An asset type lists only Generic parts | It has no `partKinds`. |
| Unity logs "no settings asset is chosen" | Create or pick one in **Project Settings → SceneLink**. |
| Unity logs config errors on import | The Shared Config path is wrong, or the file is invalid. The settings page shows which. |
| Colliders or textures are missing on a model | With *Config Paths* scope, the file must sit in a template's folder, or one subfolder below it, with a `.fbx` extension. Check that a definition placeholder's folder uses the display name (`Rovers`, not `ROVERS`). |
| A marker didn't place its prefab | Look in the console for the marker's name. The token must be that of one of the asset's part files (see [Assembled prefabs](#assembled-prefabs)), of a prefab in the shared folders, or the file name of a Generic part. |
| A part is missing from the assembly | Unity logs the part files whose names don't fit the asset type's `fileNameTemplate`s, and the names it expects. |
| An edit to the config didn't reimport | Switch away from Unity and back, or click **Reimport Affected Assets** on the settings page. The config is checked when the editor regains focus. |
