# SceneLink Publisher Plugin - Quick Start Checklist

Use this checklist to quickly verify the plugin is installed and working correctly.

## Pre-Installation

- [ ] Blender 5.0 or later is installed
- [ ] Space1 Unity project accessible on this computer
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
- [ ] Saw "SceneLink Publisher initialized" in System Console

## First Run

- [ ] Opened or created a .blend file
- [ ] Opened 3D Viewport (if not already visible)
- [ ] Looked for "SceneLink Publisher" panel on the right side
- [ ] Panel shows:
  - [ ] Asset Type dropdown
  - [ ] Faction dropdown (may be empty)
  - [ ] Role dropdown (may be empty)
  - [ ] Export Path field
  - [ ] Refresh Path button
  - [ ] Export to Unity button

## Metadata Setup

- [ ] Selected "General" from Asset Type dropdown
- [ ] Saw the export path auto-populate to: `Assets/_Game/Models/[filename].fbx`
- [ ] Changed Asset Type to "Plug"
- [ ] Selected "Corp" from Faction dropdown
- [ ] Selected "Core" from Role dropdown
- [ ] Saw path update to: `Assets/_Game/Splicing/Factions/Corp/Core/Models/[filename].fbx`

## First Export (Optional)

- [ ] Set up model metadata (Asset Type, Faction, Role)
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

- [ ] Read README.md for detailed feature documentation
- [ ] Follow TESTING.md for comprehensive test scenarios
- [ ] Set up your actual models for export

---

**Having issues?** See:

1. INSTALLATION.md for installation troubleshooting
2. README.md for detailed documentation
3. TESTING.md for test scenarios that verify each feature

