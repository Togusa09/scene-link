# Installation Guide: SceneLink Publisher Plugin for Blender

Formerly Space1 Unity Export.

Maintainer: Anarks2.

## System Requirements

- **Blender Version:** 5.0 or later
- **Operating System:** Windows, macOS, or Linux
- **Python:** Included with Blender (no external Python needed)
- **Disk Space:** ~5 MB for plugin files

> **Note:** The plugin uses only Blender's built-in bpy API; no external dependencies required.

---

## Installation Methods

### Method 1: Manual Installation (Recommended for Development)

#### Step 1: Locate Your Blender Add-ons Directory

Choose the path for your Blender version:

**Windows:**

```
%APPDATA%\Blender\{VERSION}\scripts\addons\
```

Examples:

- `C:\Users\YourName\AppData\Roaming\Blender\4.1\scripts\addons\`
- `C:\Users\YourName\AppData\Roaming\Blender\5.0\scripts\addons\`

**macOS:**

```
~/Library/Application Support/Blender/{VERSION}/scripts/addons/
```

**Linux:**

```
~/.config/blender/{VERSION}/scripts/addons/
```

#### Step 2: Copy Plugin Folder

1. **From:** `scene_link/` (repository root)
2. **To:** Your Blender add-ons directory (from Step 1)

**Via Command Line:**

Windows (PowerShell):

```powershell
$SourcePath = "C:\Source\scene-link\scene_link"
$DestPath = "$env:APPDATA\Blender\4.1\scripts\addons"
Copy-Item -Path $SourcePath -Destination $DestPath -Recurse -Force
```

macOS/Linux (Bash):

```bash
SOURCE="$HOME/scene-link/scene_link"
DEST="$HOME/.config/blender/4.1/scripts/addons"
cp -r "$SOURCE" "$DEST"
```

#### Step 3: Verify Plugin Folder

After copying, verify the structure exists:

```
{BLENDER_ADDONS}/scene_link/
├── __init__.py
├── constants.py
├── project_config.py
├── project_domain.py
├── path_utils.py
├── logging_utils.py
├── validation.py
├── operators.py
├── preferences.py
├── bulk_export_panel.py
├── collection_export.py
├── scene_collections.py
├── scene_template.py
├── ui_panel.py
├── README.md
└── tests/
    ├── __init__.py
    ├── test_path_generation.py
    ├── test_persistence.py
    └── test_validation.py
```

### Method 2: Symlink (For Active Development)

If you're actively developing the plugin, create a symbolic link instead of copying:

**Windows (PowerShell, Admin Required):**

```powershell
$SourcePath = "C:\Source\scene-link\scene_link"
$LinkPath = "$env:APPDATA\Blender\4.1\scripts\addons\scene_link"

# Remove existing folder if present
if (Test-Path $LinkPath) {
    Remove-Item $LinkPath -Force -Recurse
}

# Create symlink
New-Item -ItemType SymbolicLink -Path $LinkPath -Target $SourcePath
```

**macOS/Linux (Bash):**

```bash
SOURCE="$HOME/scene-link/scene_link"
DEST="$HOME/.config/blender/4.1/scripts/addons/scene_link"

rm -rf "$DEST"
ln -s "$SOURCE" "$DEST"
```

---

## Enabling the Plugin in Blender

### Step 1: Launch Blender

Open Blender and navigate to **Edit → Preferences**

### Step 2: Go to Add-ons

In the Preferences window:

1. Click the **Add-ons** tab (usually on the left)
2. Use the search box to find "SceneLink Publisher"

### Step 3: Enable the Plugin

1. Locate **SceneLink Publisher** in the list
2. Click the **checkbox** to enable it
3. The entry should expand to show options

### Step 4: Configure (Optional)

With the plugin enabled, click the **▼** arrow to expand the entry:

- **Project Config** — A fallback `scenelink.config.json` for .blend files with none above them. A config found above the .blend file always wins. See [Project config](PROJECT_CONFIG.md).
- **Unity Project Path** — A fallback Unity project root, for a config without `engineRoot`.
- **Auto-Detect** buttons — Find the config or the Unity project automatically

**Recommended:** Commit `scenelink.config.json` at the repository root and let the add-on find it.

### Step 5: Quit & Reopen Blender

Close Blender completely, then reopen it. The plugin will be loaded and ready to use.

---

## Verifying Installation

### Check 1: Plugin Appears in Add-ons List

1. Edit → Preferences → Add-ons
2. Search for "SceneLink"
3. ✅ You should see **"SceneLink Publisher"** with a checked box

### Check 2: UI Panel Appears

1. Open Blender (any project)
2. Press **N** to open the Properties panel (right side of 3D Viewport)
3. Look for a **"SceneLink"** tab
4. ✅ You should see the "**SceneLink Export**" panel

If the panel doesn't appear:

- Make sure the plugin is **enabled** in Preferences
- Restart Blender
- Try clicking the **"+"** tab button and look for "SceneLink"

### Check 3: Console Output

1. Open **System Console** (Windows: Window → Toggle System Console)
2. Look for log messages:
   ```
   [Space1] INFO: ==================================================
   [Space1] INFO: Registering SceneLink Publisher v(1, 0, 0)
   ```
3. ✅ Color-coded logs should appear

### Check 4: Run Tests

Test the path generation logic:

Windows (PowerShell):

```powershell
cd "C:\Source\scene-link"
pytest tests/test_path_generation.py -v
```

macOS/Linux (Bash):

```bash
cd ~/scene-link
pytest tests/test_path_generation.py -v
```

Expected output:

```
tests/test_path_generation.py::TestPathGeneration::test_general_model_export_path PASSED
tests/test_path_generation.py::TestPathGeneration::test_plug_asset_export_path PASSED
...
====== 12 passed in 0.45s ======
```

---

## Troubleshooting Installation

### Problem: Plugin doesn't appear in Add-ons list

**Solutions:**

1. Verify folder structure is correct (check Step 3 above)
2. Check folder name is exactly `scene_link` (lowercase, underscores)
3. Verify `__init__.py` exists in the plugin folder
4. Check that files are **not** in a subfolder (e.g., `scene_link\scene_link\` is wrong)
5. Restart Blender completely
6. On Windows, check that antivirus isn't blocking the folder

### Problem: Plugin loads but UI panel doesn't appear

**Solutions:**

1. Make sure plugin is **enabled** (checkbox checked) in Preferences
2. Press **N** to open Properties panel (may be closed)
3. Look for the **SceneLink** tab (may be after other tabs)
4. If still missing:
   - Close Blender
   - Delete `~/.config/blender/{VERSION}/` (or equivalent for your OS) to reset
   - Reopen Blender
   - Re-enable plugin

### Problem: "Could not auto-detect Unity project" warning

**Solutions:**

1. The project config has no `project.engineRoot`. Set it to the Unity project folder, relative to the config file; this is the recommended fix.
2. **Auto-Detect** searches up from the .blend file for a Unity project (a folder with `ProjectSettings/ProjectVersion.txt`, `Assets` and `Packages`), checking each folder and its child folders. It stops after the folder holding `.git` or `scenelink.config.json`, and finds nothing when two Unity projects sit side by side.
3. **Or** set the path in Preferences:
   - Edit → Preferences → Add-ons → SceneLink Publisher
   - Click folder icon next to "Unity Project Path"
   - Navigate to your Unity project root
   - Click folder to confirm

### Problem: Console shows errors on startup

**Solutions:**

1. Check System Console (Window → Toggle System Console on Windows)
2. Look for error messages with the "[Space1]" prefix (the add-on's log name, not yet renamed)
3. Common errors:
   - **"Module not found"** — Python import issue, verify `__init__.py` exists
   - **"Class not registered"** — Blender API issue, try updating to Blender 3.6+
4. Report detailed error messages if issue persists

### Problem: Settings don't save across sessions

**Solutions:**

1. Make sure you **save the .blend file** (File → Save) after using the plugin
2. Plugin stores metadata in blend file custom properties
3. Closing without saving = settings lost
4. Test: Set asset type, click "Refresh List", save .blend, close, reopen
   - Asset type and metadata should still be set

---

## Next Steps After Installation

1. **See TESTING.md** for manual testing workflow
2. **See README.md** in plugin folder for usage documentation
3. **Set up your project**: follow the [setup guide](SETUP_GUIDE.md)
4. **Test with a sample .blend** (provided in TESTING.md)

---

## Getting Help

- Check **System Console** for error messages (Window → Toggle System Console)
- Review **README.md** in the plugin folder for API reference
- Verify Blender version is **5.0 or later**
- On Windows, ensure file paths don't have invalid characters

For unresolved issues, save the System Console output and open an issue on the [SceneLink issue tracker](https://github.com/Togusa09/scene-link/issues).

---

**Version:** 3.2.0  
**Last Updated:** April 4, 2026  
**Blender Compatibility:** 5.0+

