# Manual test pass: a fresh project

This guide is a scripted test of SceneLink from nothing: an empty folder, a new Unity project and new .blend files. It follows the [Hangar example](../examples/hangar/README.md), and adds the checks a first-time user would hit: config errors, path refreshes, config changes and several projects at once.

The aim is to find problems, not to confirm that the happy path works. When something is confusing, slow or surprising, record it, even if it passes.

The automated tests (`python -m pytest tests`, and the Unity package's EditMode tests) cover the code paths. This pass covers what they can't: Blender's UI, Unity's import pipeline and the docs.

## Before you start

### What you need

- Blender 5.0 or later.
- Unity 6000.6 (the version the package is tested on).
- This repository, checked out at the build you're testing. Write down the commit: `git -C <scene-link> log -1 --oneline`.
- About two hours for the full pass. Sections can be run on their own, in order: each lists what it needs.

### Test layout

Work outside any existing repository, so that nothing above the test folders is found by mistake:

```
C:\SceneLinkTest\
├── Hangar\                         ← project 1, set up in sections 1 to 6
│   ├── scenelink.config.json
│   ├── Art-Source\Props, Art-Source\Vehicles
│   └── Unity\                      ← a new Unity project
├── Second\                         ← project 2, for section 8
│   ├── scenelink.config.json
│   ├── Art-Source\
│   └── Unity\
└── Loose\                          ← .blend files outside any project
```

Paths below use this layout; adjust them if yours differs. `Art-Source` holds the .blend files. Don't confuse it with `Unity\Assets\Art`, the folder inside the Unity project that Hangar's path templates export to.

### Starting clean

- Blender: in **Edit → Preferences → Add-ons**, remove any older SceneLink or `space1_unity_export` add-on. Clear the **Project Config** and **Unity Project Path** preferences once SceneLink is installed. Unset `SCENELINK_CONFIG` and `SCENELINK_UNITY_PROJECT_PATH` if they are set (`Get-ChildItem Env:SCENELINK*` in PowerShell).
- Open Blender's system console (**Window → Toggle System Console**) and keep it visible: SceneLink logs to it with a `[SceneLink]` prefix.
- Unity: keep the Console window open, with errors, warnings and logs all shown.

### Recording results

Give each test case a result:

- **Pass**: every expected result happened.
- **Fail**: an expected result didn't happen, or something went wrong. Log an issue.
- **Blocked**: an earlier failure stopped you running it.

Also log an issue for anything that works but is confusing: unclear wording, a missing hint, a doc step that doesn't match the screen. Use the [issue log](#issue-log) at the end. Severity:

| Severity | Meaning |
| --- | --- |
| Blocker | Stops the workflow; no way round it |
| Major | Wrong output (wrong folder, wrong name, missing collider), or a workaround is needed |
| Minor | Works, but confusing, noisy or badly worded |
| Doc | The docs are wrong or missing a step |

### Known limits: don't log these

These are already tracked in the [roadmap](design/shared-config-and-engine-packages.md#roadmap):

- The export panel can only set Name, Faction, Standard and Role as scene metadata.
- The spacecraft and connector scaffolding (scene templates) is built in and Space1-specific.
- Unity's assembly finds part files by `Model_<Name>_<Token>`, whatever `fileNameTemplate` says.
- Export-path validation reports an error unless the path holds `/Models/`, `/Splicing/` or `/Spacecraft/`. Hangar's templates end in `Models`, so you'll only see it if you change them (test 7.1 notes where).

---

## 1. Install

### 1.1 Build the add-on

1. In the repository root, run `pwsh -NoProfile -File build.ps1 -Clean`.

Expected:
- The tests run and pass.
- `dist/scene_link-vX.Y.Z-blender5.zip` is written.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 1.2 Install and enable in Blender

1. In Blender, **Edit → Preferences → Add-ons**, then **Install from Disk** (menu at the top right). Pick the zip.
2. Enable **SceneLink Publisher**.

Expected:
- The console shows `[SceneLink]` lines ending with `Plugin registered successfully ✓`, and no tracebacks.
- Expanding the add-on shows the preferences: Project Config, Unity Project Path, logging and export options.
- With no .blend open and no preference set, the Project Config box says no config was found and the generic default is in use.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

---

## 2. The config in Blender

Needs: 1.2.

### 2.1 Write the project config

1. Create `C:\SceneLinkTest\Hangar\` and copy [`examples/hangar/scenelink.config.json`](../examples/hangar/scenelink.config.json) into it.
2. Edit its `$schema` line to point at this repository's `schema/scenelink.config.schema.json` (an absolute path is fine), or remove it.
3. Create a new Unity 6000.6 project (3D, URP or built-in) at `C:\SceneLinkTest\Hangar\Unity`. Close Unity again for now.

Expected:
- If your editor supports JSON Schema, it offers completion and shows no errors in the config.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 2.2 The config is found from a .blend file

1. In Blender, **File → New → General**. Save it as `C:\SceneLinkTest\Hangar\Art-Source\Props\Crate.blend`.
2. Open the add-on preferences.

Expected:
- The Project Config box reads **Loaded (found above the .blend file)** with the path of `Hangar\scenelink.config.json`, project **Hangar Example** and 2 asset types.
- The Unity section reads **Using the config's engineRoot** with `C:\SceneLinkTest\Hangar\Unity`.
- The console logs `Loaded project config (auto-detected)`.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 2.3 An invalid config is reported, and blocks export

1. In the config, change `"pathTemplate": "Assets/Art/Props/{name}/Models"` to use `{nmae}`. Save.
2. In the preferences, click **Reload**.
3. Open the 3D viewport's sidebar (**N**) and the **SceneLink** tab.
4. Undo the edit, save, and click **Reload** again.

Expected:
- After step 2, the box is red and lists `$.assetTypes.PROP.pathTemplate: unknown placeholder {nmae}`.
- The SceneLink panel shows that the config is invalid and export is disabled. No Export button works.
- After step 4, the config loads again with no errors.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 2.4 The config tree

1. In the preferences, expand **Project Config Contents**.

Expected:
- It shows the config's sections and keys (`project`, `metadata`, `assetTypes`, …) with their values, and reads `Showing:` the config's path.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

---

## 3. Export a prop

Needs: 2.2. Follows [Hangar: A crate prop](../examples/hangar/README.md#a-crate-prop).

### 3.1 Metadata and export path

1. In `Crate.blend`, delete the default cube, camera and light. Add a cube named `Crate` with a new material.
2. Add a slightly larger cube named `UBX_Crate` around it.
3. In the SceneLink panel, set **Asset Type** to Prop and **Name** to `Crate`.
4. Click **Refresh Path**.

Expected:
- The asset type menu lists Prop and Vehicle, in that order.
- Only the fields Prop needs are shown (Name).
- The export path is `C:/SceneLinkTest/Hangar/Unity/Assets/Art/Props/Crate/Models/Crate.fbx`.
- No validation warnings are shown.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 3.2 An empty field means no path

1. Clear **Name** and click **Refresh Path**.
2. Set it back to `Crate` and refresh.

Expected:
- With no name, no path is made, and the panel says why (a field the template needs is empty). Export is not possible.
- With the name back, the path from 3.1 returns.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 3.3 Your file name is kept

1. Edit the export path's file name to `CrateA.fbx`.
2. Click **Refresh Path**.
3. Click **Refresh Path + Name**.

Expected:
- After step 2 the file name is still `CrateA.fbx`.
- After step 3 it is back to `Crate.fbx`.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 3.4 Tag a collider with a custom property

1. Select `UBX_Crate`. Open **Object → SceneLink Metadata → Surface → Metal**.
2. Look at the object's custom properties (**Object Properties → Custom Properties**).

Expected:
- The menu lists Surface with Metal, Rubber and Rock.
- The object has `scenelink_surface` = `METAL`, shown straight away, without saving the file or hovering over the panel.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 3.5 Export

1. Save the .blend file. Click **Export to Unity**.
2. Look in `Hangar\Unity\Assets\Art\Props\Crate\Models\`.

Expected:
- A success message, and the console logs the export path.
- `Crate.fbx` exists; the folders were created.
- Export again: the file is overwritten without error.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 3.6 Textures

1. Make three small PNGs (any image) and save them as `Hangar\Unity\Assets\Art\Props\Crate\Textures\Crate_Albedo.png`, `Crate_Normal.png` and `Crate_Mask.png`.

Expected: nothing to see yet; section 5 checks them.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

---

## 4. Set up Unity

Needs: 3.5. Follows [Hangar: Set up Unity](../examples/hangar/README.md#4-set-up-unity), except that the package comes from this checkout.

### 4.1 Install the package from this checkout

1. In `Hangar\Unity\Packages\manifest.json`, add to `dependencies` (use your checkout's path, with forward slashes):

   ```json
   "com.anarks2.scenelink": "file:C:/Source/Unity/Space1/Tools/scene-link/unity/com.anarks2.scenelink"
   ```

   Don't use the git URL from the guides: it installs the default branch, not the build under test.
2. Open the project in Unity.

Expected:
- Unity installs the package and `com.unity.nuget.newtonsoft-json`, with no compile errors.
- The Console shows an import error for `Crate.fbx` saying no SceneLink settings asset is chosen. (The FBX was there before the settings existed.)

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 4.2 Settings with the project's own subclass

1. Copy [`examples/hangar/Unity/Assets/Editor/HangarSceneLinkSettings.cs`](../examples/hangar/Unity/Assets/Editor/HangarSceneLinkSettings.cs) into `Assets/Editor/`.
2. Create `Assets/Settings`, then **Assets → Create → Hangar → SceneLink Settings** in it.
3. Select the asset. Set **Shared Config** with **Browse…** to `Hangar\scenelink.config.json`.
4. Open **Edit → Project Settings → SceneLink** and pick the asset.

Expected:
- The script compiles; the Create menu has **Hangar → SceneLink Settings**.
- After Browse, Shared Config reads `../scenelink.config.json` (relative), and the inspector reports the config as valid, with no engineRoot warning.
- `ProjectSettings/SceneLinkSettings.json` is written.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 4.3 Wrong config paths are reported

1. In the asset, change Shared Config to `../missing.json`.
2. Change it to the config of another folder whose `engineRoot` isn't this project. (Copy the config to `C:\SceneLinkTest\Elsewhere\` and point at it.)
3. Set it back to `../scenelink.config.json`.

Expected:
- Step 1: the inspector says the file can't be found.
- Step 2: the inspector warns that the config's engineRoot isn't this Unity project, naming both folders.
- Step 3: valid again.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 4.4 Physics materials for the hook

1. Create physics materials `Metal`, `Rubber` and `Rock` (**Assets → Create → Physics Material**).
2. In the settings asset, add them to **Surface Materials** with the surfaces `METAL`, `RUBBER` and `ROCK`.

Expected:
- The list accepts them; the surface field offers the config's values, or accepts the keys.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

---

## 5. Import processing

Needs: 4.2 and 4.4.

### 5.1 Reimport after setup

1. Right-click `Assets/Art` and choose **Reimport**.
2. Select `Assets/Art/Props/Crate/Models/Crate.fbx` and open it in a scene or prefab view.

Expected:
- No SceneLink errors in the Console.
- `UBX_Crate`'s renderer is off. It has a child `__SL_PrimitiveCollider` with a `BoxCollider` that fits the box, using the `Metal` material.
- The crate's material has the three textures assigned, in the render pipeline's slots (URP: Base Map, Normal Map, and the mask slot).

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 5.2 Exports are processed as they arrive

1. In Blender, move a vertex of `UBX_Crate` to make it taller. Export again.
2. Switch to Unity.

Expected:
- Unity reimports `Crate.fbx` on its own, and the box collider is taller.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 5.3 Other models are left alone

1. Export or copy any FBX with a `UBX_` object into `Assets/Other/`.

Expected:
- With **Model Scope** set to *Config Paths* (the default), it is imported as plain Unity would: no collider is built and the `UBX_` renderer stays on.
- Switching Model Scope to *All Models* reimports it with the collider built. Switch it back afterwards.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

---

## 6. A vehicle with assembly

Needs: 5.1. Follows [Hangar: A rover vehicle](../examples/hangar/README.md#a-rover-vehicle).

### 6.1 Export three part files

1. `C:\SceneLinkTest\Hangar\Art-Source\Vehicles\Rover_Body.blend`: a body mesh `Body` and a convex `UCX_Body`. Empties `Prefab_Wheel_1` to `Prefab_Wheel_4` at the wheel positions, and `Prefab_Module_Winch` at the back, rotated 90° about Z.
   Set **Asset Type** Vehicle, **Faction** Rovers, **Name** Rover. Edit the file name to `Model_Rover_Body`. Export.
2. `Rover_Wheel.blend`, in the same folder: a cylinder wheel at the origin and `UCX_Wheel`, tagged **Surface → Rubber**. Same metadata, file name `Model_Rover_Wheel`. Export.
3. `Rover_Winch.blend`, in the same folder: any small mesh. Same metadata, file name `Model_Rover_Module_Winch`. Export.

Expected:
- For a vehicle, the panel shows Faction and Name; the Faction menu lists Rovers and Miners.
- The suggested file name before editing is `Rover` (Vehicle has no `fileNameTemplate`).
- All three files land in `C:\SceneLinkTest\Hangar\Unity\Assets\Art\Vehicles\Rovers\Rover\Models\`.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 6.2 Part and assembly prefabs

1. In Unity, open `Assets/Art/Vehicles/Rovers/Rover/Prefabs/`.

Expected:
- `Model_Rover_Body`, `Model_Rover_Wheel`, `Model_Rover_Module_Winch` and `Rover_Assembly` prefabs exist.
- `Rover_Assembly` holds the body, a wheel at each `Prefab_Wheel_*` empty and the winch at `Prefab_Module_Winch`, turned the way the empty was.
- There is no extra wheel or winch at the assembly's root.
- The wheels' colliders use `Rubber`.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 6.3 An authored prefab replaces a generated one

1. Copy `Prefabs/Model_Rover_Wheel.prefab` into `Prefabs/Authored/` (keep the name). In the copy, add any component or child.
2. Run **Tools → SceneLink → Regenerate All Assembly Prefabs**.

Expected:
- `Rover_Assembly`'s wheels are the authored version.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 6.4 A shared module

1. Create `Assets/Art/Vehicles/Rovers/Shared/` and copy the generated `Model_Rover_Module_Winch.prefab` into it.
2. Delete `Models/Model_Rover_Module_Winch.fbx` and its generated prefab from the Rover folder.
3. Regenerate the assemblies.

Expected:
- `Rover_Assembly` still has a winch at the marker, from the shared folder.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 6.5 A marker with no part

1. In `Rover_Body.blend`, add an empty `Prefab_Antenna`. Export the body again.

Expected:
- The assembly is still built. The Console names the marker that found no prefab.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

---

## 7. Changing the config

Needs: 6.2.

### 7.1 A new path template

1. In the config, change Prop's `pathTemplate` to `Assets/Art/Props/{name}/Meshes`. Save.
2. In Blender, click **Reload** in the preferences, then **Refresh Path** in the SceneLink panel of `Crate.blend`.
3. Switch to Unity.

Expected:
- Blender's path now ends in `.../Crate/Meshes/Crate.fbx`. Note: this path has no `/Models/`, so export-path validation reports an error; that's a known limit (log only if anything else goes wrong).
- Unity notices the config change when it regains focus and reimports the models it processed. The old `Models/Crate.fbx` is now outside the templates and is left as it is.
- Change the template back afterwards, reload and refresh.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 7.2 A file-name template

1. In the config, add `"fileNameTemplate": "Prop_{name}"` to Prop. Save, and click **Reload**.
2. In `Crate.blend`, click **Refresh Path + Name**.
3. Edit the file name to `Crate.fbx` and refresh the path (not the name).
4. Add `"fileNameTemplate": "Model_{name}_{part}"` to Vehicle instead, reload, and in `Rover_Body.blend` click **Refresh Path + Name**.

Expected:
- Step 2: the file name becomes `Prop_Crate`.
- Step 3: the panel warns that `Crate` doesn't match the naming standard, suggests `Prop_Crate`, and offers **Copy Expected Name**.
- Step 4: Vehicle has no part kinds, so the name shows the placeholder `Model_Rover_Part`. (Worth logging if this is confusing.)
- Remove both templates afterwards.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 7.3 A new metadata value

1. Add `"SCOUTS": "Scout Corps"` to the faction values. Reload.
2. In `Rover_Body.blend`, pick the new faction and refresh the path.

Expected:
- The Faction menu lists Scout Corps.
- The path uses the display name: `.../Vehicles/Scout Corps/Rover/Models/`. Note whether a space in a folder name is a problem.
- Set the faction back to Rovers.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

---

## 8. Several projects in one Blender

Needs: 2.2. The add-on picks the config above the open .blend file first; the preferences are only fallbacks.

### 8.1 A second project

1. Create `C:\SceneLinkTest\Second\` with this `scenelink.config.json`, and an empty Unity project at `Second\Unity` (or just the folders `Unity\Assets`, `Unity\Packages` and `Unity\ProjectSettings`, with an empty `Unity\ProjectSettings\ProjectVersion.txt`):

   ```json
   {
     "schemaVersion": "1.0",
     "project": { "name": "Second", "engine": "unity", "engineRoot": "Unity" },
     "assetTypes": {
       "ROCK": { "label": "Rock", "requiredMetadata": ["name"], "pathTemplate": "Assets/Rocks/{name}" }
     }
   }
   ```

2. In Blender, save a new file as `C:\SceneLinkTest\Second\Art-Source\Boulder.blend`. Set Asset Type and Name `Boulder`, and refresh the path.
3. Open `C:\SceneLinkTest\Hangar\Art-Source\Props\Crate.blend` again.

Expected:
- In `Boulder.blend`, the asset type menu lists only Rock, and the path is `C:/SceneLinkTest/Second/Unity/Assets/Rocks/Boulder/Boulder.fbx`. The preferences read project **Second**.
- Back in `Crate.blend`, everything is Hangar again: asset types, path and Unity root.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 8.2 The preferences are fallbacks

1. With `Crate.blend` open, set the **Project Config** preference to `Second\scenelink.config.json` (use **Load Project Config**).
2. Set **Unity Project Path** to `C:\SceneLinkTest\Second\Unity`.
3. Look at the preferences, and refresh the path in the SceneLink panel.
4. Save a new file as `C:\SceneLinkTest\Loose\Test.blend`, then look at the preferences again.

Expected:
- Step 1 warns that the file was saved as the fallback config, but this .blend file uses its own.
- Step 3: Hangar is still in use. The preferences say the Project Config preference isn't used because this file has its own config, and that the Unity Project Root preference isn't used while the config has an engineRoot. The path still goes to Hangar's Unity project.
- Step 4: `Loose\Test.blend` has no config above it, so it uses **Second** through the preference ("Loaded (the Project Config preference)").
- Clear both preferences afterwards.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 8.3 No engineRoot: the Unity path comes from the preference or auto-detect

1. Remove `engineRoot` from Second's config, and reload with `Boulder.blend` open.
2. Click **Auto-Detect** next to Unity Project Root.
3. Clear the preference, and create `Second\Unity2\` with the same folders and `ProjectSettings\ProjectVersion.txt` as `Unity`. Click **Auto-Detect** again.
4. Put `engineRoot` back.

Expected:
- Step 2 finds `Second\Unity` and fills in the preference.
- Step 3 finds nothing, because two Unity projects sit side by side, and says so.
- Step 4: the engineRoot is used again.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

---

## 9. Bulk export (optional)

Needs: 3.5. Bulk export writes one file per collection for an asset type with part kinds. Hangar has none, so this adds one.

### 9.1 Items keep their own names

1. Add this asset type to Hangar's config and reload:

   ```json
   "KIT": {
     "label": "Prop Kit",
     "requiredMetadata": ["name"],
     "partKinds": {
       "PIECE": { "label": "Piece", "collectionPath": "90_Export/EXP_Piece", "pathTemplate": "Assets/Art/Kits/{name}/Models", "exportChildren": true }
     }
   }
   ```

2. In a new file `C:\SceneLinkTest\Hangar\Art-Source\Props\Kit.blend`, create collections `90_Export` → `EXP_Piece` → `Barrel` and `Pallet`, each with a mesh.
3. In the **SceneLink Bulk Export** panel, set Asset Type to Prop Kit and Name `Kit`. Click **Refresh Bulk Export List**, then **Perform Bulk Export**.

Expected:
- The list shows Barrel and Pallet, each with its own export path, under `Assets/Art/Kits/Kit/Models/`.
- Two files are written, named after their collections, not one shared name.
- Add `"fileNameTemplate": "Kit_{name}_{part}"` to the part kind: both items now suggest the same name. Note how that's reported, then remove the template.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

---

## 10. Docs check

### 10.1 The guides match what you saw

1. Read the [setup guide](SETUP_GUIDE.md), the [quick start](QUICK_START.md) and the [Hangar walkthrough](../examples/hangar/README.md) against what you did.

Expected:
- Every menu, button, path and message they mention exists and is named the same way.
- Nothing you needed is missing.

Log each mismatch as a Doc issue.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

---

## Summary

| Section | Pass | Fail | Blocked |
| --- | --- | --- | --- |
| 1. Install | | | |
| 2. The config in Blender | | | |
| 3. Export a prop | | | |
| 4. Set up Unity | | | |
| 5. Import processing | | | |
| 6. A vehicle with assembly | | | |
| 7. Changing the config | | | |
| 8. Several projects | | | |
| 9. Bulk export | | | |
| 10. Docs | | | |

Build tested: ____________  Blender: ________  Unity: ________  Date: ________

## Issue log

| # | Test | Severity | What happened | Expected | Steps to reproduce / notes |
| --- | --- | --- | --- | --- | --- |
| 1 | | | | | |
| 2 | | | | | |
| 3 | | | | | |
