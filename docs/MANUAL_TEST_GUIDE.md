# Manual test pass: a fresh project

This guide is a scripted test of SceneLink from nothing: an empty folder, a new Unity project and new .blend files. It follows the [Hangar example](../examples/hangar/README.md), and adds the checks a first-time user would hit: config errors, the export list, config changes and several projects at once.

All exports go through one panel, **SceneLink Export**, in the 3D viewport's sidebar (**N**, **SceneLink** tab). It lists one row per file, built from the asset type's part kinds: each part kind names an export collection (`90_Export` in Hangar), and each collection inside it becomes one FBX. With `includeLooseObjects`, the objects directly in the export collection become one more FBX, named after the .blend file.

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
- Asset types without `partKinds` can export only Generic parts.
- The panel doesn't check file names against `fileNameTemplate`: each row's name already comes from it. When two rows would write the same file, the second is skipped with a warning.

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
- The SceneLink Export panel shows **Project config is invalid: export is disabled.** with the error. **Refresh List** and **Export All Included** export nothing.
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

### 3.1 Metadata and export collections

1. In `Crate.blend`, delete the default cube, camera and light.
2. In the SceneLink Export panel, set **Asset Type** to Prop and **Name** to `Crate`.
3. Open **Scaffolding** and click **Create Export Collections**. Click it a second time.
4. Select `90_Export` in the Outliner. Add a cube named `Crate` with a new material, and a slightly larger cube around it named `UBX_Crate`. Both should sit directly in `90_Export`.

Expected:
- The asset type menu lists Prop and Vehicle, in that order.
- Only the fields Prop needs are shown (Name), plus the Unity Root row reading `C:\SceneLinkTest\Hangar\Unity`.
- Step 3 adds `00_Reference`, `01_Models` and `90_Export`, with `EXP_Generic` inside it, to the scene. The second click adds nothing and doesn't duplicate them.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 3.2 The export list

1. Save the .blend file. Click **Refresh List**.
2. In `90_Export`, add a collection `EXP_Lid` with any mesh in it. Click **Refresh List** again.
3. Click **Edit** on the `Lid` row, look at the dialog, and close it.
4. Delete the `EXP_Lid` collection and its mesh, and click **Refresh List**.

Expected:
- Step 1: one row, `Crate`, part kind Model, path `C:/SceneLinkTest/Hangar/Unity/Assets/Art/Props/Crate/Models/Crate.fbx`. The status bar reads **Export list refreshed: 1 item(s) found.** The loose objects are named after the .blend file, `Crate`.
- Step 2: two rows, `Lid` (`EXP_` is dropped, so `.../Models/Lid.fbx`) and `Crate`.
- Step 3: the dialog shows the row's name, and its part kind and export path, which can be edited.
- Step 4: back to the one `Crate` row.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 3.3 An empty field means no path

1. Clear **Name** and click **Refresh List**.
2. Click **Export All Included**.
3. Set the name back to `Crate` and refresh.

Expected:
- Step 1: the row has no path, because the template's `{name}` is empty.
- Step 2: nothing is written. The row is skipped with a warning that the export path isn't available, and the result reads **Export complete: 0 succeeded, 1 failed.**
- Step 3: the path from 3.2 returns.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 3.4 Tag a collider with a custom property

1. Select `UBX_Crate`. Open **Object → SceneLink Metadata → Surface → Metal**.
2. Look at the object's custom properties (**Object Properties → Custom Properties**).

Expected:
- The menu lists Surface with Metal, Rubber and Rock.
- The object has `scenelink_surface` = `METAL`, shown straight away, without saving the file or hovering over the panel.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 3.5 Export

1. Save the .blend file. Click **Export All Included**.
2. Look in `Hangar\Unity\Assets\Art\Props\Crate\Models\`.
3. Export again.

Expected:
- The status bar reads **Export complete: 1 succeeded, 0 failed.**, and the console logs the export path.
- `Crate.fbx` exists and holds both `Crate` and `UBX_Crate`; the folders were created.
- Step 3 overwrites the file without error.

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

1. In Blender, move a vertex of `UBX_Crate` to make it taller. Click **Export All Included** again.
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

All the parts live in one file, one collection each inside `90_Export`. Vehicle's part kind names each file `Model_{name}_{collection}`.

1. Save a new file as `C:\SceneLinkTest\Hangar\Art-Source\Vehicles\Rover.blend`. Set **Asset Type** Vehicle, **Faction** Rovers and **Name** Rover. Click **Create Export Collections**.
2. In `90_Export`, add three collections:
   - `Body`: a body mesh `Body` and a convex `UCX_Body`. Empties `Prefab_Wheel_1` to `Prefab_Wheel_4` at the wheel positions, and `Prefab_Module_Winch` at the back, rotated 90° about Z.
   - `Wheel`: a cylinder wheel at the origin and `UCX_Wheel`, tagged **Surface → Rubber**.
   - `Module_Winch`: any small mesh.
3. Add one more object directly in `90_Export`, outside the three collections.
4. Save. Click **Refresh List**, then **Export All Included**.

Expected:
- For a vehicle, the panel shows Faction and Name; the Faction menu lists Rovers and Miners.
- The list has three rows: `Model_Rover_Body`, `Model_Rover_Module_Winch` and `Model_Rover_Wheel`, all going to `C:/SceneLinkTest/Hangar/Unity/Assets/Art/Vehicles/Rovers/Rover/Models/`.
- The loose object from step 3 isn't listed: Vehicle's part kind has no `includeLooseObjects`.
- **Export complete: 3 succeeded, 0 failed.** Each file holds only its own collection's objects, at the positions they have in the .blend file.
- Delete the loose object afterwards.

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

1. In `Rover.blend`, add an empty `Prefab_Antenna` to the `Body` collection. Export again.

Expected:
- The assembly is still built. The Console names the marker that found no prefab.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

---

## 7. Changing the config

Needs: 6.2.

### 7.1 A new path template

1. In the config, change both Prop's `pathTemplate` and its `MODEL` part kind's `pathTemplate` to `Assets/Art/Props/{name}/Meshes`. Save.
2. In Blender, click **Reload** in the preferences, then **Refresh List** in `Crate.blend`.
3. Switch to Unity.

Expected:
- Blender's row now goes to `.../Crate/Meshes/Crate.fbx`. (The export uses the part kind's template; the asset type's is still what Unity matches against, so change both.)
- Unity notices the config change when it regains focus and reimports the models it processed. The old `Models/Crate.fbx` is now outside the templates and is left as it is.
- Change both templates back afterwards, reload and refresh.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 7.2 A file-name template

1. In the config, change the `fileNameTemplate` of Prop's `MODEL` part kind from `{collection}` to `Prop_{name}`. Save, and click **Reload**.
2. In `Crate.blend`, click **Refresh List**.
3. Change it to `Prop_{name}[_{faction}]`, reload and refresh.
4. Set **Faction** to Rovers and refresh.
5. Put `{collection}` back, reload, clear the faction if the row is still there, and refresh.

Expected:
- Step 2: the row is named `Prop_Crate`, going to `.../Models/Prop_Crate.fbx`.
- Step 3: the panel gains a **Faction** row, because the template uses it. With no faction the bracketed group is left out: the row is still `Prop_Crate`.
- Step 4: the row is `Prop_Crate_Rovers`.
- Step 5: the Faction row is gone and the row is `Crate` again.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 7.3 A new metadata value

1. Add `"SCOUTS": "Scout Corps"` to the faction values. Reload.
2. In `Rover.blend`, pick the new faction and click **Refresh List**.

Expected:
- The Faction menu lists Scout Corps.
- The path uses the display name: `.../Vehicles/Scout Corps/Rover/Models/`. Note whether a space in a folder name is a problem.
- Set the faction back to Rovers.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 7.4 Editing the config from Unity

1. Commit or copy the config. In Unity, open **Project Settings → SceneLink** and open **Edit Shared Config → Asset Types → PROP**.
2. Change **Path Template** to `Assets/Art/{nothing}`, then back.
3. Change **Label** to `Small Prop` and click **Save Config**.
4. In Blender's preferences, click **Reload**.
5. In Unity, change **Label** again but don't save. Edit and save the file in a text editor, then return to Unity and click **Save Config**. Choose **Cancel**, then **Revert**.

Expected:
- Step 2: the error shows under the field and in the list, and **Save Config** is disabled until it is fixed.
- Step 3: the file holds the new label, with every entry in the same order. Unity reimports the processed models.
- Step 4: the Asset Type menu shows Small Prop.
- Step 5: a warning says the file has changed, and saving asks before overwriting. After **Revert** the page shows the text editor's version.
- Restore the config afterwards.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 7.5 Reimport Affected Assets

1. On the same page, click **Reimport Affected Assets** and confirm.

Expected:
- The dialog counts the FBX files in the template folders. They are reimported, and the Rover's prefabs are regenerated.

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
       "ROCK": {
         "label": "Rock",
         "requiredMetadata": ["name"],
         "pathTemplate": "Assets/Rocks/{name}",
         "partKinds": {
           "MESH": { "label": "Mesh", "collectionPath": "Exports", "pathTemplate": "Assets/Rocks/{name}", "fileNameTemplate": "{collection}", "exportChildren": true, "includeLooseObjects": true }
         }
       }
     }
   }
   ```

2. In Blender, save a new file as `C:\SceneLinkTest\Second\Art-Source\Boulder.blend`. Set Name `Boulder` and click **Create Export Collections**. Put a mesh in `Exports` and click **Refresh List**.
3. Open `C:\SceneLinkTest\Hangar\Art-Source\Props\Crate.blend` again.

Expected:
- In `Boulder.blend`, the asset type menu lists only Rock. **Create Export Collections** makes `Exports`, not `90_Export`. The row is `Boulder`, going to `C:/SceneLinkTest/Second/Unity/Assets/Rocks/Boulder/Boulder.fbx`. The preferences read project **Second**.
- Saving the new file into `Second` switched to Second's config without reopening it.
- Back in `Crate.blend`, everything is Hangar again: asset types, export list and Unity root.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 8.2 The preferences are fallbacks

1. With `Crate.blend` open, set the **Project Config** preference to `Second\scenelink.config.json` (use **Load Project Config**).
2. Set **Unity Project Path** to `C:\SceneLinkTest\Second\Unity`.
3. Look at the preferences, and click **Refresh List** in the SceneLink Export panel.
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

## 9. Nested export collections (optional)

Needs: 3.5. A part kind's `collectionPath` can be a path, and an asset type can have no file-name template.

### 9.1 Items named after their collections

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

2. Save a new file as `C:\SceneLinkTest\Hangar\Art-Source\Props\Kit.blend`. Set Asset Type to Prop Kit and Name `Kit`. Click **Create Export Collections**.
3. In `EXP_Piece`, create collections `Barrel` and `Pallet`, each with a mesh. Click **Refresh List**, then **Export All Included**.
4. Add `"fileNameTemplate": "Kit_{name}_{part}"` to the part kind, reload and refresh.

Expected:
- Step 2 makes `90_Export` with `EXP_Piece` inside it.
- Step 3: the list shows `Barrel` and `Pallet`, each going to its own file under `Assets/Art/Kits/Kit/Models/`. Two files are written.
- Step 4: both rows go to `Kit_Kit_Piece.fbx`. **Export All Included** writes the first and skips the second with a warning that names both. Then remove the template.

Result: ☐ Pass ☐ Fail ☐ Blocked — Notes:

### 9.2 Generic parts and typed paths

1. In `Kit.blend`, add a collection `Vent` with a mesh inside `90_Export/EXP_Generic`. Clear **Name**, click **Refresh List** and then **Export All Included**.
2. Click **Edit** on the `Vent` row and change its path to one in `Assets/Art/Greebles` of the Unity project. Export again.
3. Change the path to a folder outside the Unity project and export again. Then clear it.

Expected:
- Step 1: `Vent`, part kind Generic, is written to `Assets/Models/Generic/Vent.fbx`. The `Barrel` and `Pallet` rows are skipped, because Name is missing.
- Step 2: the file is written to the typed folder.
- Step 3: the row says that the path must be inside the project's `Assets`, and nothing is written for it. Clearing the path brings the generated one back.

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
| 9. Nested export collections | | | |
| 10. Docs | | | |

Build tested: ____________  Blender: ________  Unity: ________  Date: ________

## Issue log

| # | Test | Severity | What happened | Expected | Steps to reproduce / notes |
| --- | --- | --- | --- | --- | --- |
| 1 | | | | | |
| 2 | | | | | |
| 3 | | | | | |
