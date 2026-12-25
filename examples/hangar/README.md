# Example: Hangar

A small game project set up with SceneLink from scratch. It exports two kinds of asset from Blender to Unity:

- **Props**, such as a crate: one FBX each, with a collider, textures and a physics material.
- **Vehicles**, such as a rover: several part files, which Unity assembles into one prefab, with wheels placed at marker empties.

This folder holds the files you'd commit: [`scenelink.config.json`](scenelink.config.json) and the Unity script [`Unity/Assets/Editor/HangarSceneLinkSettings.cs`](Unity/Assets/Editor/HangarSceneLinkSettings.cs). The .blend files and the rest of the Unity project are described below rather than included. For the general reference behind each step, see the [setup guide](../../docs/SETUP_GUIDE.md).

## 1. Lay out the repository

```
Hangar/
├── scenelink.config.json
├── Art-Source/
│   ├── Props/Crate.blend
│   └── Vehicles/Rover.blend
└── Unity/                                   ← engineRoot in the config
    ├── Assets/
    │   ├── Editor/HangarSceneLinkSettings.cs
    │   ├── Settings/HangarSceneLinkSettings.asset   (made in step 4)
    │   └── Art/                             ← SceneLink exports land here
    ├── Packages/manifest.json
    └── ProjectSettings/SceneLinkSettings.json      (made in step 4)
```

## 2. The config

[`scenelink.config.json`](scenelink.config.json) defines:

| Part | Value | Why |
| --- | --- | --- |
| `project.engineRoot` | `Unity` | The Unity project folder, relative to the config. Blender finds the Unity project from it on any machine. |
| `metadata.definitions.faction` | `ROVERS` → `Rovers`, `MINERS` → `Miners` | Groups vehicles into folders. It is called `faction` because the export panel can set that field (see the guide's [current limits](../../docs/SETUP_GUIDE.md#current-limits)). |
| `metadata.definitions.surface` | `METAL`, `RUBBER`, `ROCK` | The values of the `surface` custom property |
| `assetTypes.PROP` | `Assets/Art/Props/{name}/Models` | One folder per prop |
| `assetTypes.VEHICLE` | `Assets/Art/Vehicles/{faction}/{name}/Models`, with `assembly` enabled and `modulePrefix` `Module_` | One folder per vehicle; Unity assembles its parts |
| `conventions` | `UCX_` mesh colliders, `UBX_`/`USP_`/`UCP_` primitives, `_Albedo`/`_Normal`/`_Mask` textures, `Prefab_` markers, Z up | The defaults, written out so they're easy to find |
| `customProperties.surface` | uses the `surface` definition | Lets artists tag colliders with a surface in Blender |

So a crate exports to `Unity/Assets/Art/Props/Crate/Models/`, and a rover of the Rovers faction exports to `Unity/Assets/Art/Vehicles/Rovers/Rover/Models/`.

## 3. Author and export in Blender

Install and enable the add-on (see the [setup guide](../../docs/SETUP_GUIDE.md#install-the-add-on)). The .blend files sit below the config, so the add-on finds it on its own. Check **Edit → Preferences → Add-ons → SceneLink Publisher**, which should list the config with no errors.

### A crate prop

In `Art-Source/Props/Crate.blend`:

1. Model the crate as one object, `Crate`, with a material.
2. Add a box that covers it, named `UBX_Crate`. Its shape only sets the collider's size: Unity fits a box collider to its vertices and hides the object. Simple boxes, cylinders or hulls are enough.
3. Select `UBX_Crate`, then choose **Object → SceneLink Metadata → Surface → Metal**. This stores `scenelink_surface = METAL` on the object.
4. Save the file. In the viewport press **N**, open the **SceneLink** tab, and set:
   - **Asset Type:** Prop
   - **Name:** Crate
5. Open **Scaffolding** and click **Create Export Collections**. It adds `00_Reference`, `01_Models` and `90_Export` (with `EXP_Generic` inside it, for reusable parts without metadata, which this example doesn't use). Move `Crate` and `UBX_Crate` into `90_Export`.
6. Click **Refresh List**. Prop's part kind has `includeLooseObjects`, so the objects directly in `90_Export` make one item named after the .blend file: `Crate`, going to `…/Unity/Assets/Art/Props/Crate/Models/Crate.fbx`. **Edit** changes the part kind or path.
7. Click **Export All Included**.

Put the crate's textures beside the models folder, at `Unity/Assets/Art/Props/Crate/Textures/Crate_Albedo.png`, `Crate_Normal.png` and `Crate_Mask.png`. Unity matches them to the model by name.

### A rover vehicle

A vehicle is several part files in one folder, named by the part kind's `fileNameTemplate`. Unity builds a prefab per part and an assembly prefab from them. All the parts live in one file, `Art-Source/Vehicles/Rover.blend`, one collection each inside `90_Export`. Vehicle's part kind has the file name template `Model_{name}_{collection}`, so a collection's name becomes the token.

Save the file, set **Asset Type** Vehicle, **Faction** Rovers and **Name** Rover, and click **Create Export Collections**. Then add three collections inside `90_Export`:

1. **`Body`**:
   - The hull mesh `Body`, and a convex collision hull `UCX_Body` (a mesh collider; keep it convex and low-poly).
   - Four empties at the wheel hubs, named `Prefab_Wheel_1` to `Prefab_Wheel_4`. Each marks where Unity places the `Wheel` part. The `_1` to `_4` endings only keep the names unique.
   - One empty at the back named `Prefab_Module_Winch`. The empties' rotations are kept, so turn each to face the way its part should.
2. **`Wheel`**: the wheel mesh centred on the origin, with `UCX_Wheel` as its collider. Tag `UCX_Wheel` with **Surface → Rubber**.
3. **`Module_Winch`**: the winch mesh. The `Module_` prefix (the config's `modulePrefix`) marks it as a module: Unity places it only where a marker asks for it.

Each part is exported where it sits, so the wheel and winch stay at the origin and overlap the body. Hide their collections while you work if you like: hidden objects are still exported unless **Filter Export Set by Visible** is ticked.

Click **Refresh List**. It lists `Model_Rover_Body`, `Model_Rover_Module_Winch` and `Model_Rover_Wheel`, all going to `Unity/Assets/Art/Vehicles/Rovers/Rover/Models/`. Click **Export All Included**.

## 4. Set up Unity

1. Add the package to `Unity/Packages/manifest.json`:

   ```json
   "com.anarks2.scenelink": "https://github.com/Togusa09/scene-link.git?path=/unity/com.anarks2.scenelink"
   ```

2. Copy [`HangarSceneLinkSettings.cs`](Unity/Assets/Editor/HangarSceneLinkSettings.cs) into `Unity/Assets/Editor/`. It subclasses the package's `SceneLinkUnitySettings` (see [step 5](#5-add-game-specific-behaviour)).
3. Make a folder `Assets/Settings`, then **Assets → Create → Hangar → SceneLink Settings** in it.
4. Select the new asset and set **Shared Config** to `../scenelink.config.json`. The inspector should report the config as valid.
5. Open **Edit → Project Settings → SceneLink** and pick the asset. This writes `ProjectSettings/SceneLinkSettings.json`.
6. Create physics materials (**Assets → Create → Physics Material**) named `Metal`, `Rubber` and `Rock`. Add them to the asset's **Surface Materials** list, with the surfaces `METAL`, `RUBBER` and `ROCK`.
7. Commit the script, the asset, the physics materials and `ProjectSettings/SceneLinkSettings.json`.

FBX files exported before the settings asset was chosen were imported without SceneLink, so reimport them once: right-click `Assets/Art` and choose **Reimport**. From then on, exports are processed as they arrive, and a change to the settings asset or the config reimports them.

## 5. Add game-specific behaviour

The package does the generic work: colliders, textures and prefabs. It knows nothing about physics materials. [`HangarSceneLinkSettings`](Unity/Assets/Editor/HangarSceneLinkSettings.cs) adds that through a hook:

```csharp
public override void OnColliderBuilt(ColliderBuildInfo collider)
{
    if (!collider.CustomProperties.TryGetValue("surface", out object value) || value == null)
        return;
    PhysicsMaterial material = FindMaterial(value.ToString());
    ...
    foreach (Collider built in collider.ColliderObject.GetComponents<Collider>())
        built.sharedMaterial = material;
}
```

`collider.CustomProperties` holds the SceneLink properties of the Blender object that became the collider, keyed without the `scenelink_` prefix. `collider.ColliderObject` is the object holding the collider: the object itself for `UCX_`, or the child `__SL_PrimitiveCollider` for `UBX_`, `USP_` and `UCP_`.

Other hooks are `OnCustomProperty`, called for every tagged object whether or not it is a collider, `OnModelImported` and `OnAssemblyBuilt`. The [setup guide](../../docs/SETUP_GUIDE.md#hooks) lists them.

## 6. What you get in Unity

**Crate** (`Assets/Art/Props/Crate/Models/Crate.fbx`):

- `UBX_Crate` is hidden and has a child `__SL_PrimitiveCollider` with a `BoxCollider` fitted to it and the `Metal` physics material.
- The crate's material has `Crate_Albedo`, `Crate_Normal` and `Crate_Mask` assigned, with the property names of your render pipeline.

**Rover** (`Assets/Art/Vehicles/Rovers/Rover/`):

```
Prefabs/
├── Model_Rover_Body.prefab
├── Model_Rover_Wheel.prefab
├── Model_Rover_Module_Winch.prefab
└── Rover_Assembly.prefab
```

`Rover_Assembly` contains the body, with a wheel at each `Prefab_Wheel_*` empty and the winch at `Prefab_Module_Winch`. The wheel and winch aren't also placed at the top level: the wheel because markers place it, the winch because it is a module. The wheel colliders use the `Rubber` material.

To customise a part by hand, copy its prefab into `Prefabs/Authored/`, keeping the name, and edit the copy. The assembly uses it in place of the generated one. Generated prefabs are overwritten on every export.

To share the winch between all Rovers vehicles, keep its prefab in `Assets/Art/Vehicles/Rovers/Shared/` instead: copy the generated one there, then delete `Model_Rover_Module_Winch.fbx` from the Rover's `Models` folder. Any Rovers vehicle with a `Prefab_Module_Winch` marker then uses the shared prefab. A vehicle's own part with the same token still wins over it.

**Tools → SceneLink → Regenerate All Assembly Prefabs** rebuilds every vehicle.

## Variations

- **Different folders:** change the path templates. Blender and Unity both follow, and Unity reimports the processed models when the config changes. Files already exported stay where they are, so export them again.
- **Another faction:** add a value to `faction`. The display name becomes the folder name.
- **A separate folder for one faction:** add a `pathTemplateOverrides` entry to `VEHICLE` with `"when": { "faction": "MINERS" }`.
- **Only some models processed:** the settings' **Model Scope** is *Config Paths* by default, so models outside the templates' folders, such as store assets, are left alone.
