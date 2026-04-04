"""
Preferences for Space1 Blender Export Plugin.
Handles add-on settings like Unity project path auto-detection.
"""

import bpy
import os
from . import path_utils
from . import logging_utils

logger = logging_utils.get_logger("Space1")


class SPACE1_AddonPreferences(bpy.types.AddonPreferences):
    """Add-on preferences panel"""
    bl_idname = __package__

    # Property: Unity project root path
    unity_project_path: bpy.props.StringProperty(
        name="Unity Project Path",
        description="Path to the Space1 Unity project root (containing Space1.slnx or Unity-Project.slnx)",
        subtype="DIR_PATH",
        default="",
    )

    def draw(self, context):
        """Draw preferences panel"""
        layout = self.layout
        
        # Title
        layout.label(text="Space1 Unity Export Settings", icon="PREFERENCES")
        
        # Separator
        layout.separator()
        
        # Project Path Section
        layout.label(text="Project Path Configuration", icon="FOLDER")
        
        row = layout.row()
        row.label(text="Unity Project Root:")
        row.prop(self, "unity_project_path", text="")
        
        # Auto-detect button
        row = layout.row()
        row.operator("space1.detect_unity_project", text="Auto-Detect", icon="SEARCH")
        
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
        prefs = context.preferences.addons[__package__].preferences
        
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


def get_unity_project_path(context: bpy.types.Context) -> str:
    """
    Get the Unity project path from add-on preferences.
    Falls back to auto-detection if not set.
    
    Args:
        context: bpy.types.Context
    
    Returns:
        Path to Unity project root, or empty string if not found
    """
    try:
        addon = context.preferences.addons.get(__package__)
        if addon and addon.preferences.unity_project_path:
            return addon.preferences.unity_project_path
    except (KeyError, AttributeError):
        pass
    
    # Fall back to auto-detection
    bpy_file_path = bpy.data.filepath or os.getcwd()
    detected = path_utils.find_unity_project_root(bpy_file_path)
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
