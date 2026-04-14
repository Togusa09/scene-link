"""
Preferences for Space1 Blender Export Plugin.
Handles add-on settings like Unity project path auto-detection.
"""

import bpy
import os
from . import path_utils
from . import logging_utils

logger = logging_utils.get_logger("Space1")

ENV_UNITY_PROJECT_PATH = "SPACE1_UNITY_PROJECT_PATH"


def _addon_module_name() -> str:
    """Return top-level package name for this add-on."""
    return (__package__ or __name__).split(".")[0]


def _get_addon_preferences(context: bpy.types.Context):
    """Safely resolve add-on preferences even if package naming differs."""
    addons = getattr(context.preferences, "addons", {})
    module_name = _addon_module_name()

    addon_entry = addons.get(module_name)
    if addon_entry:
        return addon_entry.preferences

    # Fallback for unusual installation names.
    for key, addon in addons.items():
        if key.endswith(module_name):
            return addon.preferences

    return None


class SPACE1_AddonPreferences(bpy.types.AddonPreferences):
    """Add-on preferences panel"""
    bl_idname = _addon_module_name()

    # Property: Unity project root path
    unity_project_path: bpy.props.StringProperty(
        name="Unity Project Path",
        description="Path to the Space1 Unity project root (containing Space1.slnx or Unity-Project.slnx)",
        subtype="DIR_PATH",
        default="",
    )

    # Property: Log level
    def update_log_level(self, context):
        from . import logging_utils
        level_map = {
            "ERROR": logging_utils.LogLevel.ERROR,
            "WARNING": logging_utils.LogLevel.WARNING,
            "INFO": logging_utils.LogLevel.INFO,
            "DEBUG": logging_utils.LogLevel.DEBUG,
        }
        logging_utils.set_log_level(level_map.get(self.log_level, logging_utils.LogLevel.INFO))

    log_level: bpy.props.EnumProperty(
        name="Log Level",
        description="Controls the verbosity of plugin logs. 'Info' for normal use, 'Debug' for diagnostics.",
        items=[
            ("ERROR", "Error", "Only errors"),
            ("WARNING", "Warning", "Warnings and errors"),
            ("INFO", "Info", "Info, warnings, and errors"),
            ("DEBUG", "Debug", "All logs including debug"),
        ],
        default="INFO",
        update=update_log_level,
    )

    def draw(self, context):
        """Draw preferences panel"""
        layout = self.layout
        
        # Title
        layout.label(text="Space1 Unity Export Settings", icon="PREFERENCES")
        
        # Separator
        layout.separator()
        
        # Project Path Section
        layout.label(text="Project Path Configuration", icon="FILE_FOLDER")
        
        row = layout.row()
        row.label(text="Unity Project Root:")
        row.prop(self, "unity_project_path", text="")
        
        # Auto-detect button
        row = layout.row()
        row.operator("space1.detect_unity_project", text="Auto-Detect", icon="FILE_REFRESH")

        env_override = os.getenv(ENV_UNITY_PROJECT_PATH, "").strip()
        if env_override:
            layout.label(text=f"Env override detected: {ENV_UNITY_PROJECT_PATH}", icon="INFO")
        
        # Status label
        if self.unity_project_path:
            if os.path.isdir(self.unity_project_path):
                layout.label(text="✓ Path exists", icon="CHECKMARK")
                # Check for Assets/_Game/Models and Assets/_Game/Splicing
                models_path = os.path.join(self.unity_project_path, "Assets", "_Game", "Models")
                splicing_path = os.path.join(self.unity_project_path, "Assets", "_Game", "Splicing")
                
                if os.path.isdir(models_path):
                    layout.label(text="✓ Assets/_Game/Models found", icon="CHECKMARK")
                else:
                    layout.label(text="⚠ Assets/_Game/Models not found", icon="ERROR")
                
                if os.path.isdir(splicing_path):
                    layout.label(text="✓ Assets/_Game/Splicing found", icon="CHECKMARK")
                else:
                    layout.label(text="⚠ Assets/_Game/Splicing not found", icon="ERROR")
            else:
                layout.label(text="✗ Path does not exist", icon="X")
        else:
            layout.label(text="No path configured", icon="BLANK1")
        
        layout.separator()
        
        # Info box
        box = layout.box()
        box.label(text="How to use:", icon="INFO")
        box.label(text="1. Set or auto-detect the Unity project path above")
        box.label(text="2. In 3D Viewport, open the Space1 Export panel")
        box.label(text="3. Select asset type (Plug/Socket/Control for splicing)")
        box.label(text="4. path auto-generates; adjust if needed")
        box.label(text="5. Click 'Export to Unity'")


class SPACE1_OT_detect_unity_project(bpy.types.Operator):
    """Operator to auto-detect Unity project path"""
    bl_idname = "space1.detect_unity_project"
    bl_label = "Auto-Detect Unity Project"
    bl_options = {"REGISTER"}

    def execute(self, context):
        """Auto-detect Unity project root"""
        prefs = _get_addon_preferences(context)
        if not prefs:
            self.report({"ERROR"}, "Could not access add-on preferences. Re-enable add-on and try again.")
            return {"CANCELLED"}
        
        # Try to auto-detect from current blend file location
        bpy_file_path = bpy.data.filepath or os.getcwd()
        detected_path = path_utils.find_unity_project_root(bpy_file_path)
        
        if detected_path:
            prefs.unity_project_path = detected_path
            logger.info(f"Auto-detected Unity project: {detected_path}")
            self.report({"INFO"}, f"Detected: {detected_path}")
        else:
            logger.warning(f"Could not auto-detect Unity project from: {bpy_file_path}")
            self.report({"WARNING"}, "Could not auto-detect Unity project. Please set manually.")
        
        return {"FINISHED"}



        # Log Level Section
        layout.label(text="Logging", icon="CONSOLE")
        layout.prop(self, "log_level", text="Log Level")
        layout.label(text="Set to 'Debug' for detailed logs when diagnosing issues.", icon="INFO")
def get_unity_project_path(context: bpy.types.Context) -> str:
    """
    Get the Unity project path from add-on preferences.
    Falls back to auto-detection if not set.
    
    Args:
        context: bpy.types.Context
    
    Returns:
        Path to Unity project root, or empty string if not found
    """
    prefs = _get_addon_preferences(context)
    if prefs and prefs.unity_project_path:
        return prefs.unity_project_path

    # Optional global override outside blend-file metadata.
    env_path = os.getenv(ENV_UNITY_PROJECT_PATH, "").strip()
    if env_path and os.path.isdir(env_path):
        return env_path
    
    # Fall back to auto-detection
    bpy_file_path = bpy.data.filepath or os.getcwd()
    detected = path_utils.find_unity_project_root(bpy_file_path)
    if detected:
        return detected

    # Additional fallback: detect relative to add-on installation path.
    addon_dir = os.path.dirname(__file__)
    detected = path_utils.find_unity_project_root(addon_dir)
    return detected or ""


def register():
    """Register preferences classes"""
    logger.debug("Registering preferences...")
    bpy.utils.register_class(SPACE1_AddonPreferences)
    bpy.utils.register_class(SPACE1_OT_detect_unity_project)
    logger.debug("Preferences registered")


def unregister():
    """Unregister preferences classes"""
    logger.debug("Unregistering preferences...")
    bpy.utils.unregister_class(SPACE1_OT_detect_unity_project)
    bpy.utils.unregister_class(SPACE1_AddonPreferences)
    logger.debug("Preferences unregistered")
