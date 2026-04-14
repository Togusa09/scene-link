"""
Space1 Unity Export Plugin for Blender

A simplified FBX export tool for Space1 game assets, with automatic path generation
for splicing components and persistent metadata storage.

Installation:
1. Copy this folder to your Blender add-ons directory:
    - Windows: %APPDATA%/Blender/version/scripts/addons/
   - macOS: ~/Library/Application Support/Blender/version/scripts/addons/
   - Linux: ~/.config/blender/version/scripts/addons/

2. Enable in Blender: Edit > Preferences > Add-ons > Space1 Unity Export

3. Configure: Edit > Preferences > Add-ons > Space1 Unity Export > Properties
   - Set Unity Project Path or use Auto-Detect

4. Open 3D Viewport > Properties (N) > Space1 tab to access the export panel

Documentation:
https://github.com/Space1Team/Space1/blob/main/Documentation/Technical/blender-export-standard.md
"""

import sys
import importlib
from pathlib import Path

# Package metadata
bl_info = {
    "name": "Space1 Unity Export",
    "blender": (5, 0, 0),
    "author": "Space1 Team",
    "version": (3, 0, 0),
    "location": "View3D > UI > Space1",
    "description": "Simplified FBX export to Unity with auto-path generation for splicing assets",
    "warning": "",
    "doc_url": "https://github.com/Space1Team/Space1/blob/main/Documentation/Technical/blender-export-standard.md",
    "tracker_url": "",
    "support": "COMMUNITY",
    "category": "Import-Export",
}

# Import submodules
from . import constants
from . import path_utils
from . import logging_utils
from . import validation

# bpy is only available inside Blender; keep core modules importable for headless tests/builds.
try:
    import bpy  # noqa: F401
    _HAS_BPY = hasattr(bpy, "types") and hasattr(bpy.types, "Operator")
except ModuleNotFoundError:
    _HAS_BPY = False

if _HAS_BPY:
    from . import operators
    from . import preferences
    from . import ui_panel

# Get logger for init
logger = logging_utils.get_logger("Space1")


def register():
    """Register the add-on"""
    if not _HAS_BPY:
        raise RuntimeError("Blender Python API (bpy) is required to register this add-on.")

    logger.info(f"{'='*50}")
    logger.info(f"Registering {bl_info['name']} v{bl_info['version']}")
    logger.info(f"{'='*50}")
    
    # Register in order: operators, prefs, UI, bulk export
    operators.register()
    preferences.register()
    ui_panel.register()
    try:
        from . import bulk_export_panel
        bulk_export_panel.register()
    except Exception as e:
        logger.warning(f"Failed to register bulk_export_panel: {e}")

    # Set log level from preferences (if available)
    try:
        import bpy
        from .preferences import _get_addon_preferences
        prefs = _get_addon_preferences(bpy.context)
        if prefs and hasattr(prefs, "log_level"):
            from . import logging_utils
            level_map = {
                "ERROR": logging_utils.LogLevel.ERROR,
                "WARNING": logging_utils.LogLevel.WARNING,
                "INFO": logging_utils.LogLevel.INFO,
                "DEBUG": logging_utils.LogLevel.DEBUG,
            }
            logging_utils.set_log_level(level_map.get(prefs.log_level, logging_utils.LogLevel.INFO))
    except Exception as e:
        logger.warning(f"Could not set log level from preferences: {e}")

    logger.info("Plugin registered successfully ✓")
    logger.info(f"{'='*50}")


def unregister():
    """Unregister the add-on"""
    if not _HAS_BPY:
        return

    logger.info(f"{'='*50}")
    logger.info(f"Unregistering {bl_info['name']}")
    logger.info(f"{'='*50}")
    
    # Unregister in reverse order
    try:
        from . import bulk_export_panel
        bulk_export_panel.unregister()
    except Exception as e:
        logger.warning(f"Failed to unregister bulk_export_panel: {e}")
    ui_panel.unregister()
    preferences.unregister()
    operators.unregister()
    
    logger.info("Plugin unregistered")
    logger.info(f"{'='*50}")


if __name__ == "__main__":
    register()
