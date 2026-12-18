# SceneLink Publisher Plugin - Quick Start Checklist

Use this checklist to quickly verify the plugin is installed and working correctly.

## Pre-Installation

- [ ] Blender 5.0 or later is installed
- [ ] A Unity project and a committed `scenelink.config.json` (see the [setup guide](SETUP_GUIDE.md); the [Hangar example](../examples/hangar/scenelink.config.json) is a ready-made one)
- [ ] Have administrator access (may be needed for symlink installation)

## Installation

- [ ] Downloaded or cloned the plugin files
- [ ] Followed one of the installation methods in INSTALLATION.md:
  - [ ] Method 1: Manual copy (simplest)
  - [ ] Method 2: Symlink (for active development)
- [ ] Verified files are in correct Blender add-ons directory

## Verification (Do This in Blender)

- [ ] Opened Blender
- [ ] Went to Edit → Preferences → Add-ons
- [ ] Searched for "SceneLink" and found the plugin
- [ ] Enabled the plugin (checkbox is checked)
- [ ] Saw `[SceneLink] Plugin registered successfully ✓` in the System Console

## First Run

- [ ] Opened or created a .blend file
- [ ] Opened 3D Viewport (if not already visible)
- [ ] Looked for "SceneLink Publisher" panel on the right side
- [ ] Panel shows:
  - [ ] Asset Type dropdown, listing the config's asset types
  - [ ] Metadata rows for the chosen asset type (for example Name)
  - [ ] Export Path field
  - [ ] Refresh Path button
  - [ ] Export to Unity button

## Metadata Setup

With the [Hangar example](../examples/hangar/scenelink.config.json) config:

- [ ] Selected "Prop" from the Asset Type dropdown and entered the Name "Crate"
- [ ] Saw the export path populate to: `…/Unity/Assets/Art/Props/Crate/Models/[filename].fbx`
- [ ] Changed Asset Type to "Vehicle"
- [ ] Selected "Rovers" from the Faction dropdown and entered the Name "Rover"
- [ ] Saw the path update to: `…/Unity/Assets/Art/Vehicles/Rovers/Rover/Models/[filename].fbx`

## First Export (Optional)

- [ ] Set up model metadata (Asset Type and the fields it asks for)
- [ ] Clicked "Export to Unity"
- [ ] Blender showed success message or error
- [ ] Export file created in expected location

## Troubleshooting

If any step failed:

- [ ] Check System Console in Blender for error messages (Window → Toggle System Console)
- [ ] Verify .blend file path and filename are valid (no special characters)
- [ ] Run `verify_installation.py` script to check plugin structure
- [ ] See INSTALLATION.md § Troubleshooting for specific issues

## Next Steps

- [ ] Read the [setup guide](SETUP_GUIDE.md) to set up the Unity side
- [ ] Read README.md for detailed feature documentation
- [ ] Follow TESTING.md for comprehensive test scenarios
- [ ] Set up your actual models for export

---

**Having issues?** See:

1. INSTALLATION.md for installation troubleshooting
2. README.md for detailed documentation
3. TESTING.md for test scenarios that verify each feature

