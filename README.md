# SceneLink Publisher Blender Plugin

Formerly *Space1 Unity Export*, extracted from the [Space1](https://github.com/Togusa09/SpaceGameN) project with its history.

A Blender-to-engine asset pipeline. You describe your project once, in a committed `scenelink.config.json`: its asset types, metadata values, folder layout and naming conventions. The Blender add-on uses it to store metadata and export FBX files to the right folders. The Unity package uses it to recognise those files on import, build colliders, assign textures and assemble prefabs.

**New here?** Read the [setup guide](docs/SETUP_GUIDE.md), then follow the [Hangar example](examples/hangar/README.md), which sets up a small project from scratch.

> **Status:** Unity is the only engine package so far. A few conventions of Space1, the first project to use SceneLink, are still built into the add-on, such as the spacecraft and connector scene templates. The setup guide lists them under [current limits](docs/SETUP_GUIDE.md#current-limits); the [roadmap](#roadmap) removes them.

## Repository layout

| Path | Contents |
| --- | --- |
| `scene_link/` | The Blender add-on package (the only folder shipped in the release zip) |
| `tests/` | Headless pytest suite, no Blender needed |
| `unity/com.anarks2.scenelink/` | The Unity package (editor only): reads the same config, processes imported models, and holds a project's Unity settings and import hooks. See its [README](unity/com.anarks2.scenelink/README.md) |
| `examples/` | Example projects. [Hangar](examples/hangar/README.md) has a config and a Unity settings script, with a walkthrough |
| `unity/SceneLinkTestProject/` | A minimal Unity project that runs the package's EditMode tests |
| `docs/` | [Setup guide](docs/SETUP_GUIDE.md), [Installation](docs/INSTALLATION.md), [Quick start](docs/QUICK_START.md), [Testing](docs/TESTING.md), [Project config](docs/PROJECT_CONFIG.md), [Project summary](docs/PROJECT_SUMMARY.md) |
| `build.ps1` | Runs tests and packages `dist/scene_link-vX.Y.Z-blender5.zip` |
| `dev_setup.ps1` | Creates `.venv` with the dev requirements |

## Features

✅ **One config for Blender and the engine.** Asset types, metadata values, folder templates and naming conventions live in `scenelink.config.json`. Both sides validate it against the same JSON Schema and report errors with a JSON path.

✅ **Export paths from templates.** Each asset type has a folder template such as `Assets/Art/Vehicles/{faction}/{name}/Models`. The panel fills it from the scene's metadata, and the engine uses the same template to recognise the file.

✅ **Metadata stored in the .blend file.** Asset type, metadata and export path are saved with the scene, so nothing needs setting up again next session.

✅ **Per-object custom properties.** Tag objects in Blender, for example with a collider's surface. The values travel through FBX to your engine code.

✅ **Pre-configured FBX export.** -Y forward, Z up, scale 1, custom properties, and an option to limit the export to visible objects.

✅ **Unity import processing.** Colliders from name prefixes (`UCX_`, `UBX_`, `USP_`, `UCP_`), textures by suffix (`_Albedo`, `_Normal`, `_Mask`), and part and assembly prefabs placed at `Prefab_` marker empties. Your project's own behaviour goes in hooks.

## Installation

### Step 1: Locate Blender Add-ons Directory

Choose the location for your Blender version:

**Windows:**

```
%APPDATA%\Blender\4.x\scripts\addons\
```

(or `4.2`, `5.0`, etc. depending on your Blender version)

**macOS:**

```
~/Library/Application Support/Blender/4.x/scripts/addons/
```

**Linux:**

```
~/.config/blender/4.x/scripts/addons/
```

### Step 2: Copy the Plugin

Copy the `scene_link` folder to your add-ons directory:

```bash
cp -r scene_link ~/.config/blender/4.x/scripts/addons/
```

Or manually copy:

1. Navigate to your add-ons directory in file manager
2. Paste the `scene_link` folder there

### Step 3: Enable in Blender

1. Open Blender
2. Go to **Edit → Preferences**
3. Navigate to **Add-ons** tab
4. Search for "SceneLink Publisher"
5. Check the checkbox to enable

### Step 4: Configure

The add-on reads your project's domain (asset types, metadata values, export paths) from a committed `scenelink.config.json`. It finds the file by searching up from the .blend file's folder, so a config at the repository root needs no setup. See [Project config](docs/PROJECT_CONFIG.md).

With the add-on enabled, click the expansion arrow next to the add-on entry:

1. Under **Project Config**, check the config that was found above the .blend file. **Load Project Config** sets a fallback for .blend files outside any project
2. The config's `engineRoot` gives the Unity project. **Unity Project Path** and **Auto-Detect** are fallbacks for a config without one

Without a config, the add-on uses a generic default with one asset type, `GENERAL`.

## Quick Start

1. **Write `scenelink.config.json`** at your repository root. The smallest one is:

   ```json
   {
     "schemaVersion": "1.0",
     "project": { "name": "MyGame", "engine": "unity", "engineRoot": "Unity" },
     "assetTypes": {
       "PROP": { "label": "Prop", "requiredMetadata": ["name"], "pathTemplate": "Assets/Art/Props/{name}/Models" }
     }
   }
   ```

   `engineRoot` is the Unity project folder, relative to the config. The [setup guide](docs/SETUP_GUIDE.md#step-1-write-the-config) covers every section.

2. **Export from Blender.** Save your .blend file anywhere below the config. Press `N` in the 3D viewport and open the **SceneLink** tab. Pick the **Asset Type** and fill in the metadata it asks for. Put what you want to export in the part kind's export collection (`90_Export` in the examples): each collection inside it becomes one FBX, and with `includeLooseObjects` the objects directly in it become one more, named after the .blend file. Click **Refresh List**, check the names and paths, and click **Export All Included**.

3. **Import in Unity.** Install the package (see [its README](unity/com.anarks2.scenelink/README.md#install)), then create a settings asset in **Edit → Project Settings → SceneLink** and point it at the config. Exported models are processed as they arrive.

### Example

With the [Hangar example](examples/hangar/README.md)'s config:

```
Asset Type: Vehicle
Faction:    Rovers
Name:       Rover
Rover.blend: 90_Export/Body, 90_Export/Wheel
→ Exports Unity/Assets/Art/Vehicles/Rovers/Rover/Models/Model_Rover_Body.fbx
  and Model_Rover_Wheel.fbx (fileNameTemplate "Model_{name}_{collection}")
→ Unity builds Prefabs/Model_Rover_Body.prefab and Prefabs/Rover_Assembly.prefab,
  with a wheel at each Prefab_Wheel_* empty in the body
```

## UI Walkthrough

### Panel Layout

The panel's rows come from the project config: the asset types in file order, and the metadata the chosen type needs.

```
┌─ SceneLink Export ───────────────────────────────┐
│  Export Components                               │
│  Asset Type  [Vehicle] ▼                         │
│    Name:    [Rover        ]                      │
│    Faction: [Rovers] ▼                           │
│  Unity Root: C:/…/Hangar/Unity     [Auto-Detect] │
│  ▸ Scaffolding   [Create Export Collections]     │
│  [Refresh List]                                  │
│  Include  Name              Part Kind  Path  …   │
│   ☑       Model_Rover_Body  Part       …   [Edit]│
│   ☑       Model_Rover_Wheel Part       …   [Edit]│
│  ☐ Filter Export Set by Visible                  │
│  [Export All Included]                           │
└──────────────────────────────────────────────────┘
```

**Create Export Collections** adds the asset type's [scene template](docs/PROJECT_CONFIG.md#scene-templates) (`00_Reference` and `01_Models` by default) and each part kind's `collectionPath`. **Edit** changes one item's part kind or path. Every asset type can also export [Generic parts](docs/PROJECT_CONFIG.md#generic-parts), such as detail greebles, which need no metadata.

## Preferences

Open **Edit → Preferences → Add-ons → SceneLink Publisher**:

- **Project Config**: a fallback `scenelink.config.json`, used only when none is found above the .blend file, so each project uses its own. **Load**, **Save**, **Reload** and **Auto-Detect** buttons, how the config in use was found, its errors if it is invalid, and its contents as a tree
- **Unity Project Path**: a fallback Unity project root, used only when the config has no `engineRoot`; then auto-detection
- **Auto-Detect Button**: Automatically locate the Unity project via parent directory scan

## How It Works

### Hierarchy Export Behavior

Blender collection nesting is organizational metadata, not object parenting in FBX.
If an export collection contains multiple top-level objects, Unity will normally import them as sibling roots.

A part kind with `"groupRoot": true` in the config avoids that: when its collection has more than one top-level object, the exporter parents them to a temporary Empty named `<ExportCollection>_Root`. World transforms are kept, and the original parenting is restored after the export.

To preserve custom hierarchy exactly as-authored, keep using explicit object parenting in Blender. The root is only added when there is more than one top-level object.

### Path Generation

The export folder comes from the asset type's `pathTemplate` in the config, relative to the Unity project:

```
folder = first pathTemplateOverrides entry whose "when" matches and whose placeholders are filled,
         otherwise pathTemplate
placeholders: a metadata definition gets the value's display name (ROVERS → Rovers);
              {name} and {section} get the text as entered
any placeholder empty → no path (the panel shows what is missing)
path = {UnityRoot}/{folder}/{FileName}.fbx
```

### Metadata Persistence

- Asset type, metadata, export path and options are stored as custom properties of the scene, named with the config's `propertyPrefix` (`scenelink_` by default)
- They persist when the .blend file is saved, and load when it opens
- Keys with a prefix in the config's `legacyPrefixes` are still read

### Per-Object Custom Properties

The config's `customProperties` list per-object values that the engine receives, such as a collider's surface.

1. Select one or more objects in the 3D View.
2. Open **Object → SceneLink Metadata** and pick a value.
3. Export as usual.

The value is written to the object as `<propertyPrefix><key>`, for example `scenelink_surface = METAL`, and FBX export carries it to Unity. There the project's settings class receives it in its `OnColliderBuilt` and `OnCustomProperty` hooks. **Clear All SceneLink Values** in the same menu removes them.

Space1, for example, uses a `collision_domain` property to sort colliders into physics layers; its config is [`tests/fixtures/config/space1.json`](tests/fixtures/config/space1.json).

### FBX Export Settings

The plugin pre-configures these FBX settings:

| Setting              | Value            | Reason                     |
| -------------------- | ---------------- | -------------------------- |
| Format               | Binary FBX 7.6.0 | Standard for games         |
| Forward Axis         | -Y               | Blender's own forward      |
| Up Axis              | Z                | Blender's own up; the config's `upAxis` tells the engine |
| Scale                | 1.0              | Metric = 1 unit in Unity   |
| Apply Scalings       | FBX All          | Preserve baked transforms  |
| Include Mesh         | ✓                | Export geometry            |
| Include Armature     | ✓                | Export rigs/bones          |
| Include Animation    | ✓                | Export keyframe animations |
| Include Material     | ✓                | Export material slots      |
| Embed Textures       | ✗                | Textures linked separately |
| Visible Objects Only | ✓†               | Default, togglable         |

† User can toggle in the UI

## Troubleshooting

The [setup guide](docs/SETUP_GUIDE.md#troubleshooting) also covers problems on the Unity side.

### "Could not auto-detect Unity project"

**Problem:** The add-on can't find the Unity project.

**Solutions:**

1. Set `project.engineRoot` in the config to the Unity project folder, relative to the config file. This works on every machine.
2. Or set **Unity Project Path** in the preferences (Edit → Preferences → Add-ons), or the `SCENELINK_UNITY_PROJECT_PATH` environment variable.
3. **Auto-Detect** looks for a Unity project (a folder with `Assets`, `Packages` and `ProjectSettings/ProjectVersion.txt`) in the .blend file's folder and the folders above it, and in their child folders. It stops at a folder holding `.git` or `scenelink.config.json`, and gives up when it finds more than one project side by side.

### "Invalid or incomplete path"

**Problem:** Red warning indicator; path is empty or malformed

**Solutions:**

1. Fill in every field the part kind's path template uses. The panel shows the rows it needs.
2. Click **Refresh List** to rebuild the names and paths
3. If the panel shows config errors, fix the config and click **Reload** in the add-on preferences

### "FBX export failed"

**Problem:** Export operation failed

**Solutions:**

1. Check Blender's System Console (Window → Toggle System Console) for detailed error
2. Ensure the export folder exists (plugin creates it automatically; if it fails, check disk permissions)
3. Verify filename has no invalid characters (`:`, `*`, `?`, etc.)
4. Ensure at least one object exists in the scene

### "Nothing to export"

**Problem:** **Refresh List** reports nothing to export, or that the export collection is missing.

**Solutions:**

1. Click **Create Export Collections** under **Scaffolding**, or add the part kind's `collectionPath` collection (for example `90_Export`) yourself.
2. Put a collection inside it for each file, or, if the part kind has `includeLooseObjects`, objects directly in it.
3. Check that the asset type has `partKinds` in the config: types without them export only Generic parts, from `90_Export/EXP_Generic`.

### Metadata not saved

**Problem:** Asset type or metadata reset after reopening .blend

**Solutions:**

1. Ensure .blend file was **saved** (File → Save)
2. Plugin only persists to saved files; don't just export and close
3. Check Blender output (Window → Toggle System Console) for warnings
4. Try re-setting values and clicking **Refresh List** before exporting

## Advanced: Manual Path Override

Click **Edit** on a row of the export list to change that item's path, then **Export All Included**. The path must be inside the Unity project's `Assets/` folder. Clear it, or click **Refresh List**, to go back to the generated path.

## API Reference (for scripting)

### Key Modules

**`project_domain.py`**

- `asset_types()`, `values(field)`, `part_kinds(asset_type)` — The project config's domain, used for menus
- `property_key(key)` — Scene property name for a metadata key, e.g. `scenelink_faction`
- `resolve_folder(asset_type, part_kind, metadata)` — Export folder from the config's path templates

**`metadata_props.py`**

- `get(scene, key)`, `set(scene, key, value)` — Scene metadata, with legacy-key fallback and alias resolution

**`constants.py`**

- `FBX_EXPORT_SETTINGS` — Default FBX configuration

**`path_utils.py`**

- `find_unity_project_root(start_path)` → Scan up for `Space1.slnx` or `Unity-Project.slnx` (a leftover; prefer `engineRoot`)
- `generate_export_path(asset_type, faction, role, standard, name, ...)` -> Auto-generate export path
- `is_valid_unity_path(path, engine_root)` → Whether the path is inside the engine project's `Assets/`
- `get_filename_from_blend(blender_path)` → Extract stem from .blend filename

**`collection_export.py`**

- `export_collection(context, collection, filepath, asset_type=..., part_kind=...)` — Export one collection as its part kind asks for

**`operators.py`**

- `SCENELINK_OT_export_to_unity` — Main export operator
- `load_metadata(scene)` → Retrieve metadata from .blend

### Example: Programmatic Export

This example uses the Space1 config (`tests/fixtures/config/space1.json`). Asset types and values come from whichever project config is loaded.

```python
import bpy
from scene_link import metadata_props, path_utils

scene = bpy.context.scene

# Set metadata
metadata_props.set(scene, "asset_type", "CONTROL")
metadata_props.set(scene, "faction", "CORP")
metadata_props.set(scene, "role", "CORE")

# Generate path
path, valid = path_utils.generate_export_path(
   asset_type="CONTROL",
   faction="CORP",
   role="CORE",
   standard="SECURLINK",
   name="Lever",
   unity_project_root="/path/to/Unity-Project",
   filename="Model_Control_Corp_Core",
)

if valid:
    metadata_props.set(scene, "export_path", path)
    bpy.ops.scenelink.export_to_unity()
```

## Testing

Run unit tests:

```bash
pytest tests/ -v
```

This tests path generation and validation logic (non-Blender dependent).

For integration tests (requires Blender):

1. Open Blender with the plugin enabled
2. Run test .blend file
3. Verify UI appears, path auto-generates, metadata persists

## Build & Package

Use the PowerShell build script to run tests and create a Blender-installable `.zip` package.

```powershell
pwsh -ExecutionPolicy Bypass -File "build.ps1"
```

Outputs:

- `dist/scene_link-vX.Y.Z-blender5.zip` (import this in Blender)
- `dist/scene_link-vX.Y.Z-blender5.zip-sha256.txt` (checksum)

Install package in Blender:

1. Open Blender 5+
2. Go to Edit > Preferences > Add-ons
3. Click the menu in the top-right, then Install from Disk
4. Select the generated `.zip`
5. Enable `SceneLink Publisher`

## Contributing

Issues and improvements:

- Use the [issue tracker](https://github.com/Togusa09/scene-link/issues)
- Run `pytest tests -q` (or `build.ps1`) before submitting
- See [AGENTS.md](AGENTS.md) for layout and conventions

## Roadmap

A committed `scenelink.config.json` describes a project's domain. The Blender add-on reads it, and the Unity package (`unity/com.anarks2.scenelink`) validates it, edits it in the inspector and processes imports from it. Scene templates and export options are config-driven too. See [Shared project config and engine packages](docs/design/shared-config-and-engine-packages.md).

## Migrating from `space1_unity_export`

- Disable and remove the old `space1_unity_export` add-on in Blender, then install `scene_link`.
- Add-on preferences (such as the Unity project path) are stored per add-on module, so set them again once.
- Operator IDs changed from `space1.*` to `scenelink.*`. Update any scripts or keymaps that call `bpy.ops.space1.*`.
- The `SPACE1_UNITY_PROJECT_PATH` environment variable is now `SCENELINK_UNITY_PROJECT_PATH`; the old name is still read.
- .blend metadata is written with `scenelink_*` keys, and older `space1_*` keys are still read (through the config's `metadata.legacyPrefixes`), so existing files keep working.
- Space1's asset types, factions, roles and paths are no longer built in. Use a `scenelink.config.json`; [`tests/fixtures/config/space1.json`](tests/fixtures/config/space1.json) holds Space1's.
- `PLUG` and `SOCKET` are now part kinds of `SPLICING_CONNECTOR`. Files that stored them as the asset type are converted when opened.
- Scene properties for scripts were renamed from `space1_*` to `scenelink_*` (for example `scene.scenelink_name`, `scene.scenelink_export_path`, `scene.scenelink_bulk_export`). A bulk export list saved in an older file is not kept: press **Refresh List**.

## License

SceneLink is licensed under the [GNU General Public License v3.0](LICENSE).

---

**Version:** 2.1.0  
**Last Updated:** December 18, 2026  
**Blender Compatibility:** 5.0+

