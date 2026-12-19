# Manual Testing Guide: SceneLink Publisher Plugin

This guide walks you through testing the plugin in Blender. Follow each section to validate features and workflows.

For an end-to-end pass on a fresh project (new Unity project, new .blend files, config changes and several projects), use the [manual test pass](MANUAL_TEST_GUIDE.md).

> **Out of date:** the tests below that use the **SceneLink Publisher** panel (**Refresh Path**, **Export to Unity**) predate its removal. Export now goes through the **SceneLink Export** panel's **Refresh List** and **Export All Included**; the [manual test pass](MANUAL_TEST_GUIDE.md) covers it.

---

## Pre-Test Checklist

- [ ] Plugin is installed (see INSTALLATION.md)
- [ ] Plugin is enabled in Preferences
- [ ] SceneLink UI panel appears in 3D Viewport
- [ ] System Console is open (Window → Toggle System Console)
- [ ] Unity project path is set or auto-detected
- [ ] Sample .blend files available for testing

---

## Test 1: Plugin Loading & Initialization

**Objective:** Verify plugin loads correctly on Blender startup.

### Steps:

1. **Close Blender completely**
2. **Clear console** (if available)
3. **Reopen Blender**
4. **Open System Console** (Window → Toggle System Console)
5. **Look for initialization logs:**
   ```
   [Space1] INFO: ==================================================
   [Space1] INFO: Registering SceneLink Publisher v(1, 0, 0)
   [Space1] INFO: ==================================================
   ```

### Expected Results:

- ✅ No error messages in System Console
- ✅ Plugin loads silently (or with INFO logs)
- ✅ SceneLink Publisher appears in Preferences → Add-ons

### Notes:

- Color-coded output is normal (ANSI codes for terminal)
- In the System Console, you might see colorized text like `[33m` (ANSI codes)

---

## Test 2: UI Panel Displays Correctly

**Objective:** Verify the 3D Viewport panel appears with all controls.

### Steps:

1. **Open any Blender project** (or create new scene)
2. **Press N** to open Properties panel (right side of 3D Viewport)
3. **Look for "Space1" tab** in the panel tabs at top-right
4. **Click the Space1 tab**
5. **Verify panel layout:**
   - [ ] "FBX Export Configuration" title
   - [ ] "Asset Type:" dropdown
   - [ ] "Export Path:" section with path display
   - [ ] "Export Options:" section with checkbox
   - [ ] "Export to Unity" button (large, prominent)

### Expected Results:

- ✅ All UI elements visible
- ✅ No layout errors or missing elements
- ✅ Panel is responsive (can scroll if needed)

### If Panel Doesn't Appear:

1. Verify plugin is **enabled** in Preferences (checkbox should be checked)
2. Restart Blender
3. Try clicking **"+"** tab button at top-right, select "Space1"
4. Check System Console for errors

---

## Test 3: Asset Type Selection

**Objective:** Verify asset type dropdown works and shows correct options.

### Steps:

1. **Click "Asset Type:" dropdown** (currently shows "Select...")
2. **Verify menu shows 5 options:**
   - [ ] General Model
   - [ ] Plug (Splicing)
   - [ ] Socket (Splicing)
   - [ ] Control (Splicing)
   - [ ] Other

3. **Select "Plug (Splicing)"**
4. **Verify Family and Role options appear** below Asset Type

### Expected Results:

- ✅ All 5 asset types appear in menu
- ✅ Selected type is shown with checkmark
- ✅ Switching to Plug/Socket/Control shows Family/Role dropdowns
- ✅ Switching to General/Other hides Family/Role dropdowns

### Test Variant:

Repeat with each asset type and verify Family/Role visibility toggles correctly.

---

## Test 4: Family & Role Selection (Splicing Assets)

**Objective:** Verify Family and Role dropdowns work for splicing assets.

### Steps:

1. **Select Asset Type: "Plug (Splicing)"**
2. **Click "Family:" dropdown**
3. **Verify 4 families appear:**
   - [ ] Legacy
   - [ ] Ares
   - [ ] Corp
   - [ ] NASA

4. **Select "Corp"**
5. **Click "Role:" dropdown**
6. **Verify 5 roles appear:**
   - [ ] Core
   - [ ] PowerHV
   - [ ] DataDigital
   - [ ] ControlAnalog
   - [ ] SuitUmbilical

7. **Select "Core"**
8. **Verify selections are saved** (checkmarks appear)

### Expected Results:

- ✅ All families display correctly
- ✅ All roles display correctly
- ✅ Selected options show checkmarks
- ✅ Selections persist when opening/closing menu

---

## Test 5: Path Auto-Generation

**Objective:** Verify export paths are auto-generated based on metadata.

### Prerequisites:

- [ ] .blend file is located inside Space1 project directory
- [ ] Unity project path is set or auto-detected
- [ ] Blend file is named descriptively (e.g., "Battery.blend", "Plug_Corp_Secure.blend")

### Steps:

1. **Select Asset Type: "Plug (Splicing)"**
2. **Select Family: "Corp"**
3. **Select Role: "Core"**
4. **Observe "Export Path:" section**
5. **Verify path appears and contains:**
   - [ ] `Assets/_Game/Splicing/Families/`
   - [ ] `/Corp/` (family)
   - [ ] `/Core/` (role)
   - [ ] `/Models/` (subfolder)
   - [ ] `Battery.fbx` (filename from .blend stem)

**Expected path format:**

```
C:\path\to\Space1\Unity-Project\Assets\_Game\Splicing\Families\Corp\Core\Models\Battery.fbx
```

### Test Snippet:

Try these combinations:

| Asset Type | Family | Role        | Expected Path Segment                |
| ---------- | ------ | ----------- | ------------------------------------ |
| Plug       | Corp   | Core        | `Splicing/Families/Corp/Core`        |
| Socket     | Legacy | PowerHV     | `Splicing/Families/Legacy/PowerHV`   |
| Control    | Ares   | DataDigital | `Splicing/Families/Ares/DataDigital` |
| General    | —      | —           | `/Models/` (no Splicing folder)      |

### Expected Results:

- ✅ Path updates immediately after selecting Family/Role
- ✅ General models show `Assets/_Game/Models/` path
- ✅ Splicing assets show correct Family/Role in path
- ✅ Path is green/checkmark indicator = valid

---

## Test 6: Refresh Path Button

**Objective:** Verify "Refresh Path" updates path if changed.

### Steps:

1. **Set Asset Type: "General Model"**
2. **Observe Export Path** (should be `Models/`)
3. **Click "Refresh Path" button**
4. **Verify path is updated/confirmed**
5. **Change Asset Type to "Plug"**
6. **Set Family: "Corp", Role: "Core"**
7. **Click "Refresh Path"**
8. **Verify path now includes Splicing hierarchy**

### Expected Results:

- ✅ Path updates without switching metadata
- ✅ Clicking "Refresh" on same metadata doesn't change path
- ✅ Warning/error messages appear if metadata is incomplete

---

## Test 7: Visible Objects Toggle

**Objective:** Verify the "Limit to Visible Objects" checkbox works.

### Steps:

1. **Create a new Blender scene** (File → New → General)
2. **Add 3 objects:**
   - [ ] Cube (visible, in viewport)
   - [ ] Sphere (hide it: press H or eye icon)
   - [ ] Cylinder (visible)

3. **In Space1 panel, verify checkbox:** "Limit to Visible Objects"
4. **Checkbox should be checked ☑** (default: ON)
5. **Uncheck the checkbox** ☐
6. **Check the checkbox** ☑ again

### Expected Results:

- ✅ Checkbox is visible in "Export Options:" section
- ✅ Default state is checked (ON)
- ✅ Can toggle on/off without errors
- ✅ Checkbox state persists in UI

### Verification with Export:

When you export (later tests), verify:

- When checkbox is **checked**: Only visible objects are in .fbx
- When checkbox is **unchecked**: All objects (hidden and visible) are in .fbx

---

## Test 8: Path Validation Feedback

**Objective:** Verify path validation shows correct status.

### Steps:

1. **Set incomplete metadata:**
   - Asset Type: "Plug"
   - Family: (empty)
   - Role: (empty)

2. **Observe Export Path section:**
   - [ ] Path should be empty or invalid
   - [ ] Status should show ⚠ warning indicator

3. **Click "Refresh Path"**
4. **Verify warning message appears** in UI or System Console

5. **Complete the metadata:**
   - Family: "Corp"
   - Role: "Core"

6. **Click "Refresh Path"**
7. **Verify status becomes ✓** (green checkmark, valid)

### Expected Results:

- ✅ Invalid paths show ⚠ warning
- ✅ Valid paths show ✓ checkmark
- ✅ Error/warning messages are helpful
- ✅ Path is generated correctly once metadata is complete

---

## Test 9: Metadata Persistence

**Objective:** Verify settings are saved in the .blend file and persist across sessions.

### Setup:

1. **Save your current .blend file** (File → Save)
   - Name it: `Test_Persistence.blend`
   - Save inside Space1 project (anywhere under Art-Source or Unity-Project)

### Steps:

1. **In Space1 panel, set:**
   - [ ] Asset Type: "Socket (Splicing)"
   - [ ] Family: "Ares"
   - [ ] Role: "PowerHV"

2. **Click "Refresh Path"** to confirm path
3. **Uncheck "Limit to Visible Objects"** checkbox
4. **CLOSE Blender completely** (File → Quit)
5. **Reopen the .blend file** (File → Open Recent or open manually)

### Expected Results:

- ✅ Asset Type still shows "Socket (Splicing)"
- ✅ Family still shows "Ares"
- ✅ Role still shows "PowerHV"
- ✅ Export Path is pre-filled with correct path
- ✅ Checkbox is still unchecked
- ✅ All metadata persists without re-entering

### Verification:

Check System Console for log:

```
[Space1] DEBUG: Metadata loaded from scene
```

---

## Test 11: Spacecraft Template Scaffold UI

**Objective:** Verify artists can create spacecraft scaffolds from the Space1 panel without Python console usage.

### Steps:

1. **Open a blank scene**
2. **In Space1 panel, set Asset Type to "Spacecraft"**
3. In **Scaffold New Spacecraft** section, set:
   - Ship Name: `Example_UtilityShuttle`
   - Deck Count: `3`
   - Deck Names: `Bridge, Hab, Engineering`
   - Include Splicing Markers: ON
   - Seed Export Collections: ON
   - Create Example Blockout: OFF
4. **Click "Create Spacecraft Template"**
5. Verify expected collections exist:
   - `00_Reference`
   - `01_Hull`
   - `02_Decks`
   - `03_Modules`
   - `05_Markers`
   - `90_Export`
6. Verify expected marker empties exist:
   - `ShipRoot`
   - `ShipOrigin`
   - `BoundarySeam_Fwd`
   - `BoundarySeam_Aft`
   - `PlugOriginMarker`
   - `CableConnectMarker`

### Expected Results:

- ✅ Operator reports success in Blender status bar
- ✅ Collections and markers are created with no errors
- ✅ Asset Type remains `Spacecraft` and Ship Name metadata is populated
- ✅ Export path can be refreshed immediately for spacecraft exports

### Rerun/Idempotency Check:

1. Click "Create Spacecraft Template" again with same inputs
2. Verify no harmful duplicate top-level collections are created

### Blockout Variant:

1. Enable **Create Example Blockout**
2. Click "Create Spacecraft Template"
3. Verify primitive blockout meshes are created in the expected hull/deck/module collections

---

## Test 10: Manual Path Override

**Objective:** Verify users can manually edit the export path if needed.

### Setup:

- [ ] Have Space1 panel open
- [ ] Have a path already generated

### Steps:

1. **Set Asset Type: "General Model"**
2. **Observe Export Path** (should be `Assets/_Game/Models/Battery.fbx`)
3. **In a real scenario:** You could manually type a different path
   - Note: Current UI shows path as display-only in the panel box
   - Manual editing would be via the export dialog

### Expected Results:

- ✅ Export dialog allows filepath customization
- ✅ User can override auto-generated path if needed
- ✅ Export still works with manually-entered path

---

## Test 11: Export to Unity (Test Export)

**Objective:** Test the actual FBX export functionality.

### Prerequisites:

- [ ] Have a simple .blend file with a cube or other mesh
- [ ] Asset Type, path, and metadata are set
- [ ] Parent directory for export path exists (plugin creates subdirectories)

### Steps:

1. **Add a simple object** if scene is empty
   - Add → Mesh → Cube (or Sphere, Cylinder)

2. **Set Space1 metadata:**
   - Asset Type: "General Model"
   - Leave Family/Role empty

3. **Verify "Export to Unity" button is visible**

4. **Check "Limit to Visible Objects"** checkbox (default)

5. **Click "Export to Unity" button**

6. **Monitor System Console for output:**

   ```
   [Space1] INFO: === Export Started ===
   [Space1] DEBUG: Asset Type: GENERAL, Family: None, Role: None
   [Space1] DEBUG: Limit to visible objects: True
   [Space1] INFO: Beginning FBX export to: /path/to/.../Battery.fbx
   [Space1] INFO: ✓ Export completed successfully
   [Space1] INFO: File size: 12.3 KB
   [Space1] INFO: === Export Complete ===
   ```

7. **Verify success message** in UI (should appear in Blender's top-right notification)

8. **Check file was created:**
   - Navigate to export path in file explorer
   - Verify `.fbx` file exists with correct name
   - Check file size is > 0 KB

### Expected Results:

- ✅ No errors in System Console
- ✅ FBX file is created at correct path
- ✅ File is valid and can be opened in Blender
- ✅ File size is reasonable (> 5 KB for simple model)
- ✅ Metadata is persisted in .blend file

### Verification in Unity:

1. **Open the exported .fbx in Unity Editor:**
   - Assets → Right-click → Show in Explorer
   - Navigate to export folder
   - Verify new .fbx file appears

2. **Drag .fbx into scene** to verify it imports correctly

---

## Test 12: Error Handling - Missing Metadata

**Objective:** Verify plugin handles errors gracefully.

### Scenario 1: Splicing Asset Without Family

1. **Set Asset Type: "Plug"**
2. **Leave Family: (empty)**
3. **Set Role: "Core"**
4. **Click "Export to Unity"**

### Expected Results:

- ✅ Export is **blocked** with error message
- ✅ Error message: "Family required for Plug assets..."
- ✅ System Console shows error details
- ✅ No partial export occurs

### Scenario 2: Empty Asset Type

1. **Leave Asset Type: (default)**
2. **Click "Refresh Path"**

### Expected Results:

- ✅ Path shows as invalid/incomplete
- ✅ Export button click shows error
- ✅ Helpful message appears

---

## Test 13: Auto-Detect Unity Project

**Objective:** Verify automatic project path detection.

### Prerequisites:

- [ ] .blend file is in Space1 project directory structure
- [ ] Haven't manually set Unity project path yet

### Steps:

1. **Edit → Preferences → Add-ons → SceneLink Publisher**
2. **Expand the Add-on entry** (click ▼)
3. **Look for "Unity Project Path"** setting
4. **If empty, click "Auto-Detect" button**
5. **Wait a moment...**
6. **Verify path appears:**

   ```
   C:\Source\Unity\Space1\Unity-Project
   ```

   (or `/path/to/Space1/Unity-Project` on macOS/Linux)

7. **Verify status messages**:
   - ✅ "Assets/\_Game/Models found"
   - ✅ "Assets/\_Game/Splicing found"

### Expected Results:

- ✅ Auto-Detect works from any .blend inside project
- ✅ Correct Unity project root is detected
- ✅ Status shows "Path exists" with checkmarks

---

## Test 14: Preferences & Settings

**Objective:** Verify preferences panel works correctly.

### Steps:

1. **Edit → Preferences → Add-ons**
2. **Search: "Space1"**
3. **Expand SceneLink Publisher entry** (click ▼)
4. **Verify you can see:**
   - [ ] "SceneLink Publisher Settings" title
   - [ ] "Unity Project Path" field with folder icon
   - [ ] "Auto-Detect" button
   - [ ] Status indicators (checkmarks for valid paths)
   - [ ] "How to use" instructions

5. **Try Auto-Detect** (if not already set)
6. **Verify path is populated**
7. **Close Preferences** (click X or press Escape)
8. **Reopen Preferences** and check that settings were saved

### Expected Results:

- ✅ Preferences panel displays all options
- ✅ Auto-Detect button is functional
- ✅ Settings persist across Preferences open/close
- ✅ No errors in console when opening/closing

---

## Test 15: Integration - Full Workflow

**Objective:** Test the complete workflow from start to finish.

### Scenario: Export a Splicing Plug Model

#### Part A: Setup

1. **Create a new Blender file** or open existing model
2. **Add a simple mesh:**
   - Add → Mesh → UV Sphere
   - Rename to "Plug_Corp_SecureLink_Core"

3. **Save the file:**
   - File → Save As
   - Location: `C:\Source\Unity\Space1\Art-Source\Models-Source\`
   - Name: `Plug_Corp_SecureLink_Core.blend`
   - Click Save

4. **Open SceneLink panel** (if not already visible)

#### Part B: Configure

5. **Set metadata:**
   - Asset Type: "Plug (Splicing)"
   - Family: "Corp"
   - Role: "Core"

6. **Observe Export Path:**
   - Should show: `.../Assets/_Game/Splicing/Families/Corp/Core/Models/Plug_Corp_SecureLink_Core.fbx`
   - Should have ✓ valid indicator

#### Part C: Export

7. **Ensure "Limit to Visible Objects"** is checked (default)
8. **Click "Export to Unity"**
9. **Monitor System Console:**
   - Should see "Export Started"
   - Should see "Export completed successfully"
   - Should see file size (e.g., "15.2 KB")

#### Part D: Verify

10. **Check in file explorer:**
    - Navigate to: `C:\Source\Unity\Space1\Unity-Project\Assets\_Game\Splicing\Families\Corp\Core\Models\`
    - **Verify file exists:** `Plug_Corp_SecureLink_Core.fbx`

11. **Reopen the .blend file:**
    - File → Open Recent → `Plug_Corp_SecureLink_Core.blend`
    - Verify metadata is still set:
      - Asset Type shows "Plug (Splicing)"
      - Family shows "Corp"
      - Role shows "Core"
      - Export Path is pre-filled

12. **In Unity Editor:**
    - Open the project
    - Navigate to exported path
    - Verify .fbx appears in Assets folder
    - Drag into scene to verify it imports correctly

### Expected Results:

- ✅ Full workflow completes without errors
- ✅ File is created in correct location with correct name
- ✅ Metadata persists when reopening .blend
- ✅ File can be imported into Unity
- ✅ All console logs show success indicators

---

## Regression Tests (Quick Validation)

Run these quick tests after making any changes:

### Quick Test 1: Panel Loads

```
✓ Open Blender
✓ Press N (or click Space1 tab)
✓ Verify UI panel appears with no errors
```

### Quick Test 2: Export Works

```
✓ Select Asset Type: "General Model"
✓ Click "Export to Unity"
✓ Verify: No errors, file created, success message
```

### Quick Test 3: Splicing Assets

```
✓ Select Asset Type: "Plug"
✓ Set Family: "Corp", Role: "Core"
✓ Verify: Path shows Splicing hierarchy
✓ Click "Refresh Path"
✓ Verify: Path is correct and valid
```

### Quick Test 4: Persistence

```
✓ Set any metadata
✓ Save .blend (Ctrl+S)
✓ Close Blender
✓ Reopen .blend
✓ Verify: Metadata is still set
```

---

## Known Limitations & Workarounds

1. **Path must contain "/Assets/"** — Plugin validates paths strictly for safety
   - Workaround: Use manual path in export dialog if needed

2. **Family/Role only for splicing assets** — By design for clarity
   - This is working as intended

3. **Metadata storage in .blend** — Not in project settings
   - Why: Each .blend has its own export destination
   - Workaround: Set once, metadata persists

4. **Export creates directories** — Plugin auto-creates missing folders
   - This is intentional for convenience

---

## Test Report Template

When reporting test results, use this format:

```markdown
## Test Report: SceneLink Publisher Plugin v2.1.0

**Date:** [Date]  
**Blender Version:** [3.6 / 4.0 / 4.1 / 5.0]  
**OS:** [Windows / macOS / Linux]  
**Tester:** [Your name]

### Test Results

#### Test 1: Plugin Loading ✅ / ❌

- Description: [Brief description]
- Expected: [What should happen]
- Actual: [What actually happened]
- Notes: [Any observations]

#### Test 2: UI Panel ✅ / ❌

[Repeat for each test...]

### Issues Found

1. **Issue Title**
   - Severity: [Critical / High / Medium / Low]
   - Steps to Reproduce: [Steps]
   - Expected: [What should happen]
   - Actual: [What happens]
   - Log Output: [Error messages from console]

### Overall Assessment

- **Pass Rate:** [X/15 tests passed]
- **Status:** ✅ Ready / ⚠️ Minor Issues / ❌ Blocking Issues
- **Recommendations:** [Any suggestions for improvements]
```

---

## Feedback & Issues

If you encounter any issues:

1. **Check System Console** (Window → Toggle System Console)
2. **Copy console output** with `[Space1]` tags
3. **Note:** Blender version, OS, and exact steps to reproduce
4. **Report via:** GitHub Issues in Space1 repository

---

**Version:** 2.1.0  
**Last Updated:** April 4, 2026  
**Blender Compatibility:** 5.0+

