# SceneLink Publisher Blender Plugin

Formerly *Space1 Unity Export*, extracted from the [Space1](https://github.com/Togusa09/SpaceGameN) project with its history.

A Blender-driven publishing tool for complex scene assets, with automatic path generation, prefab-link marker workflows, and persistent metadata storage.

> **Status:** SceneLink currently targets Unity and still ships Space1's asset schemas (spacecraft, splicing connectors). The goal is a generic tool that projects and engines can configure. See [Roadmap](#roadmap).

## Repository layout

| Path | Contents |
| --- | --- |
| `scene_link/` | The Blender add-on package (the only folder shipped in the release zip) |
| `tests/` | Headless pytest suite, no Blender needed |
| `docs/` | [Installation](docs/INSTALLATION.md), [Quick start](docs/QUICK_START.md), [Testing](docs/TESTING.md), [Bulk asset schemas](docs/BULK_ASSET_SCHEMAS.md), [Project summary](docs/PROJECT_SUMMARY.md) |
| `build.ps1` | Runs tests and packages `dist/scene_link-vX.Y.Z-blender5.zip` |
| `dev_setup.ps1` | Creates `.venv` with the dev requirements |

## Features

✅ **Auto-Path Generation** — Automatically determine export destination based on asset type

- Splicing assets (Plugs, Sockets, Controls) -> `Assets/_Game/Splicing/Factions/{Faction}/{Role}/Models/`
- General models → `Assets/_Game/Models/`
- Customizable path override for special cases

✅ **Persistent Metadata** — Store export settings in .blend files

- Asset type, Faction, Role, export path persist across saves
- No manual re-configuration per session

✅ **Unified UI Panel** — Simple 3D Viewport panel for artists

- Dropdown menus for Asset Type, Faction, Role
- One-click export with pre-configured FBX settings
- Path preview and validation

✅ **Visible Objects Toggle** — Like Blender's standard FBX export

- "Limit to visible objects" option (default: ON)
- Quick toggle between full scene and visible-only export

✅ **Pre-Configured FBX Settings** — Matches project export standards

- Correct axis alignment (-Y forward, Z up)
- Metric scale, transform application
- All required includes (mesh, armature, animation, material)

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

### Step 4: Configure (Optional)

With the add-on enabled, click the expansion arrow next to the add-on entry:

1. Click **"Auto-Detect"** to automatically find your Unity project
2. Or manually set the **Unity Project Path** by clicking the folder icon

The plugin will scan up the directory tree for `Space1.slnx` or `Unity-Project.slnx`.

## Quick Start

### To Export a Model:

1. **Open your .blend file** in Blender (e.g., `Battery.blend`)

2. **Open the SceneLink panel**:
   - Press `N` to open the Properties panel (if closed)
   - Click the **"SceneLink"** tab on the right

3. **Select Asset Type**:
   - For general models: **"General Model"**
   - For splicing assets: **"Plug"**, **"Socket"**, or **"Control"**

4. **For Splicing Assets, Select Faction & Role**:
   - **Faction**: Legacy, Ares, Corp, NASA
   - **Role**: Core, PowerHV, DataDigital, ControlAnalog, SuitUmbilical

5. **Verify Export Path**:
   - The path auto-generates and displays (e.g., `.../Assets/_Game/Splicing/Factions/Corp/Core/Models/Battery.fbx`)
   - Green checkmark = valid path
   - Red warning = incomplete metadata

6. **Configure Export Options**:
   - Toggle **"Limit to Visible Objects"** (default: ON)
   - Unchecking exports hidden objects too

7. **Click "Export to Unity"**:
   - FBX is created at the displayed path
   - Metadata is auto-saved to your .blend file for next time
   - Console shows success/error messages

### Example Workflows

**Exporting a Corporation SecureLink Plug (Core connector):**

```
Asset Type: Plug (Splicing)
Faction: Corp
Role: Core
Filename: Plug_Corp_SecureLink_Core.blend
-> Exports to: Assets/_Game/Splicing/Factions/Corp/Core/Models/Plug_Corp_SecureLink_Core.fbx
```

**Exporting a General Battery Model:**

```
Asset Type: General Model
Filename: Battery.blend
→ Exports to: Assets/_Game/Models/Battery.fbx
```

## UI Walkthrough

### Panel Layout

```
┌─ SceneLink Publisher ────────────────────────┐
│                                              │
│  Asset Type: [Plug (Splicing)] ▼            │
│                                              │
│  Splicing Configuration:                     │
│    Faction: [Corp] ▼                         │
│    Role:    [Core] ▼                         │
│                                              │
│  Export Path:                                │
│  ┌────────────────────────────────────────┐ │
│  │ C:/.../Assets/_Game/Splicing/Fa...    │ │
│  └────────────────────────────────────────┘ │
│  [Refresh Path] [Open Location]             │
│                                              │
│  Export Options:                             │
│    ☑ Limit to Visible Objects              │
│                                              │
│  ✓ Path is valid                            │
│                                              │
│         [Export to Unity]                   │
└──────────────────────────────────────────────┘
```

## Preferences

Open **Edit → Preferences → Add-ons → SceneLink Publisher**:

- **Unity Project Path**: Absolute path to Space1 Unity project root
- **Auto-Detect Button**: Automatically locate project via parent directory scan
- **Status Indicators**: Shows if required folders (Assets/\_Game/Models, Assets/\_Game/Splicing) exist

## How It Works

### Hierarchy Export Behavior

Blender collection nesting is organizational metadata, not object parenting in FBX.
If an export collection contains multiple top-level objects, Unity will normally import them as sibling roots.

The exporter now creates a temporary Empty root when needed:

- Trigger: the selected export collection has more than one top-level object.
- Effect in Unity: imported FBX has one common parent transform (named `<ExportCollection>_Root`).
- Safety: object world transforms are preserved, and original Blender parenting is restored immediately after export.

To preserve custom hierarchy exactly as-authored, keep using explicit object parenting in Blender. The synthetic root is only a fallback for grouped multi-root exports.

### Path Generation Algorithm

```
if AssetType in [Plug, Socket, Control]:
   if Faction and Role are set:
      path = "{UnityRoot}/Assets/_Game/Splicing/Factions/{Faction}/{Role}/Models/{FileName}.fbx"
    else:
        ✗ Invalid (error)
else:  # General, Other
    path = "{UnityRoot}/Assets/_Game/Models/{FileName}.fbx"
```

### Metadata Persistence

- All settings (Asset Type, Faction, Role, Export Path, Visible Objects) stored in Blender custom scene properties
- Properties persist when .blend file is saved
- Automatically loaded when .blend is opened
- No external configuration files needed

### Collision Domain Authoring (Metadata + Naming Fallback)

Use this when authoring collision meshes for Unity import classification (internal/external/movable).

1. Select one or more collider objects in the 3D View.
2. Open Object menu -> SceneLink Collision Domain.
3. Pick Set Internal, Set External LoFi, Set External HiFi, or Set Movable.
4. Export as usual.

What this does:

- Writes per-object custom property `scenelink_collision_domain` into FBX custom properties.
- Unity importer reads metadata first when present and valid.
- If metadata is missing/invalid, importer falls back to object-name tokens.

Supported metadata values:

- `INTERNAL` (or `SHIP_INTERNAL`)
- `EXTERNAL_LOFI` (or `SHIP_EXTERNAL_LOFI`, `LOFI`)
- `EXTERNAL_HIFI` (or `SHIP_EXTERNAL_HIFI`, `HIFI`)
- `MOVABLE` (or `MOVABLE_OBJECT`)

Name-token fallback examples:

- `UCX_Door_INTERNAL` -> ShipInternal
- `UBX_Hull_EXTERNAL_LOFI` -> ShipExternalLoFi
- `USP_Shell_HIFI` -> ShipExternalHiFi
- `UCP_Crate_MOVABLE` -> MovableObject

### FBX Export Settings

The plugin pre-configures these FBX settings (from `blender-export-standard.md`):

| Setting              | Value            | Reason                     |
| -------------------- | ---------------- | -------------------------- |
| Format               | Binary FBX 7.6.0 | Standard for games         |
| Forward Axis         | -Y               | Unity convention           |
| Up Axis              | Z                | Unity convention           |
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

### "Could not auto-detect Unity project"

**Problem:** Plugin can't find Space1.slnx or Unity-Project.slnx

**Solutions:**

1. Set **Unity Project Path** manually in preferences (Edit → Preferences → Add-ons)
2. Ensure your .blend file is inside the Art-Source directory
3. Verify Space1.slnx exists in your Unity-Project root

### "Invalid or incomplete path"

**Problem:** Red warning indicator; path is empty or malformed

**Solutions:**

1. For **Splicing assets**: Ensure Faction AND Role are selected
2. Click **"Refresh Path"** button to regenerate path
3. Check that Unity project path is set correctly (see preferences)

### "FBX export failed"

**Problem:** Export operation failed

**Solutions:**

1. Check Blender's System Console (Window → Toggle System Console) for detailed error
2. Ensure the export folder exists (plugin creates it automatically; if it fails, check disk permissions)
3. Verify filename has no invalid characters (`:`, `*`, `?`, etc.)
4. Ensure at least one object exists in the scene

### Path opens to wrong location

**Problem:** "Open Folder" button opens unexpected directory

**Solutions:**

1. Open the export folder manually: press `Ctrl+L`, paste path, press Enter
2. Check that forward/backward slashes are correct in displayed path
3. On Windows, check if drive letter is correct (C:, D:, etc.)

### Metadata not saved

**Problem:** Asset Type/Faction/Role reset after reopening .blend

**Solutions:**

1. Ensure .blend file was **saved** (File → Save)
2. Plugin only persists to saved files; don't just export and close
3. Check Blender output (Window → Toggle System Console) for warnings
4. Try re-setting values and clicking **"Refresh Path"** before exporting

## Advanced: Manual Path Override

The export path field is **editable** (not just display-only):

1. Click the path text box
2. Manually type or paste a different path
3. Click **"Export to Unity"**

This overrides auto-generated path for special cases (e.g., versioning, temporary folder).

**Warning:** Manual paths are not validated; ensure path is valid before export.

## API Reference (for scripting)

### Key Modules

**`constants.py`**

- `ASSET_TYPES`, `FACTIONS`, `ROLES` - Define dropdown options
- `FBX_EXPORT_SETTINGS` — Default FBX configuration
- `CUSTOM_PROPS` — Scene property keys for metadata

**`path_utils.py`**

- `find_unity_project_root(start_path)` → Scan for Space1.slnx
- `generate_export_path(asset_type, faction, role, standard, name, ...)` -> Auto-generate export path
- `is_valid_unity_path(path)` → Validate path format
- `get_filename_from_blend(blender_path)` → Extract stem from .blend filename

**`operators.py`**

- `SCENELINK_OT_export_to_unity` — Main export operator
- `persist_metadata(scene, ...)` — Save metadata to .blend
- `load_metadata(scene)` → Retrieve metadata from .blend

### Example: Programmatic Export

```python
import bpy
from scene_link import operators, constants, path_utils

scene = bpy.context.scene

# Set metadata
scene[constants.CUSTOM_PROPS["asset_type"]] = "PLUG"
scene[constants.CUSTOM_PROPS["faction"]] = "CORP"
scene[constants.CUSTOM_PROPS["role"]] = "CORE"

# Generate path
path, valid = path_utils.generate_export_path(
   asset_type="PLUG",
   faction="CORP",
   role="CORE",
   standard="SECURLINK",
   name="Plug_Corp_SecureLink_Core",
   unity_project_root="/path/to/Unity-Project",
   filename="Plug_Corp_SecureLink_Core",
)

if valid:
    scene[constants.CUSTOM_PROPS["export_path"]] = path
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

The plan is a committed `scenelink.config.json` that describes a project's domain (asset types, path templates, naming conventions). The Blender add-on and engine packages (Unity first) both read it. See [Shared project config and engine packages](docs/design/shared-config-and-engine-packages.md).

## Migrating from `space1_unity_export`

- Disable and remove the old `space1_unity_export` add-on in Blender, then install `scene_link`.
- Add-on preferences (such as the Unity project path) are stored per add-on module, so set them again once.
- Operator IDs changed from `space1.*` to `scenelink.*`. Update any scripts or keymaps that call `bpy.ops.space1.*`.
- The `SPACE1_UNITY_PROJECT_PATH` environment variable is now `SCENELINK_UNITY_PROJECT_PATH`; the old name is still read.
- .blend metadata is written with `scenelink_*` keys, and older `space1_*` keys are still read, so existing files keep working.

## License

SceneLink is licensed under the [GNU General Public License v3.0](LICENSE).

---

**Version:** 2.1.0  
**Last Updated:** April 4, 2026  
**Blender Compatibility:** 5.0+

