"""
Operators for Space1 Blender Export Plugin.
Implements the FBX export operator and metadata persistence.
"""

import bpy
import os
from pathlib import Path
from . import constants
from . import path_utils
from . import logging_utils
from . import validation
from . import preferences


# Get logger instance
logger = logging_utils.get_logger("Space1")


class SPACE1_OT_export_to_unity(bpy.types.Operator):
    """Export FBX to Unity with auto-configured settings and path"""
    bl_idname = "space1.export_to_unity"
    bl_label = "Export to Unity FBX"
    bl_options = {"REGISTER"}

    # Properties for operator dialog (optional UI)
    filepath: bpy.props.StringProperty(
        name="File Path",
        description="Filepath used for exporting the file",
        maxlen=1024,
        subtype="FILE_PATH",
    )
    use_visible: bpy.props.BoolProperty(
        name="Limit to Visible Objects",
        description="Only export visible objects",
        default=True,
    )

    def execute(self, context):
        """Execute the export operation"""
        scene = context.scene
        
        # Read metadata from scene custom properties
        asset_type = scene.get(constants.CUSTOM_PROPS["asset_type"], "GENERAL")
        family = scene.get(constants.CUSTOM_PROPS["family"], None)
        standard = scene.get(constants.CUSTOM_PROPS["standard"], None)
        role = scene.get(constants.CUSTOM_PROPS["role"], None)
        export_path = scene.get(constants.CUSTOM_PROPS["export_path"], "")
        limit_visible = scene.get(constants.CUSTOM_PROPS["limit_visible"], True)
        
        # If user overrode, use their limit_visible setting
        if self.use_visible is not None:
            limit_visible = self.use_visible
        
        # If filepath was provided by UI, use it; otherwise use stored export_path
        if self.filepath:
            export_path = self.filepath
        
        # Log export attempt
        logger.info(f"=== Export Started ===")
        logger.debug(f"Asset Type: {asset_type}, Family: {family}, Standard: {standard}, Role: {role}")
        logger.debug(f"Export Path: {export_path}")
        logger.debug(f"Limit to visible objects: {limit_visible}")
        
        # Comprehensive validation
        validation_result = validation.validate_export_config(
            asset_type,
            family,
            role,
            export_path,
            standard=standard,
        )
        
        # Report any errors
        for error in validation_result.errors:
            if error.severity == "error":
                logger.error(f"{error.field}: {error.message}")
                self.report({"ERROR"}, f"{error.field}: {error.message}")
            elif error.severity == "warning":
                logger.warning(f"{error.field}: {error.message}")
                self.report({"WARNING"}, f"{error.field}: {error.message}")
        
        # Stop if validation failed
        if not validation_result.is_valid:
            logger.error("Validation failed. Aborting export.")
            self.report({"ERROR"}, "Export validation failed. Check settings.")
            return {"CANCELLED"}
        
        # Ensure path has .fbx extension
        if not export_path.lower().endswith('.fbx'):
            export_path = export_path + '.fbx'
        
        # Create directory if it doesn't exist
        export_dir = os.path.dirname(export_path)
        try:
            os.makedirs(export_dir, exist_ok=True)
            logger.debug(f"Ensured export directory exists: {export_dir}")
        except OSError as e:
            error_msg = f"Failed to create export directory: {export_dir} ({str(e)})"
            logger.error(error_msg)
            self.report({"ERROR"}, error_msg)
            return {"CANCELLED"}
        
        # Verify file doesn't already exist (warning only)
        if os.path.exists(export_path):
            logger.warning(f"File already exists and will be overwritten: {export_path}")
            self.report({"WARNING"}, "File already exists and will be overwritten")
        
        # Build FBX export settings
        fbx_settings = constants.FBX_EXPORT_SETTINGS.copy()
        fbx_settings["use_visible"] = limit_visible
        fbx_settings["filepath"] = export_path

        # Blender FBX operator properties can change between versions.
        # Filter to supported keys at runtime to avoid "keyword unrecognized" errors.
        try:
            valid_props = {
                prop.identifier for prop in bpy.ops.export_scene.fbx.get_rna_type().properties
            }
            dropped_keys = [k for k in fbx_settings.keys() if k not in valid_props]
            if dropped_keys:
                logger.debug(
                    "Ignoring unsupported FBX settings for this Blender version: "
                    + ", ".join(sorted(dropped_keys))
                )
            fbx_settings = {k: v for k, v in fbx_settings.items() if k in valid_props}
        except Exception as e:
            logger.warning(f"Could not introspect FBX operator properties: {e}")

        # Ensure required filepath is always present.
        fbx_settings["filepath"] = export_path
        
        logger.info(f"Beginning FBX export to: {export_path}")
        
        # Call Blender's FBX export operator
        try:
            # Save the current viewport/selection state before export
            bpy.ops.export_scene.fbx(**fbx_settings)
            
            logger.info(f"✓ Export completed successfully")
            self.report({"INFO"}, f"Exported to: {export_path}")
            
            # Verify file was created
            if os.path.exists(export_path):
                file_size = os.path.getsize(export_path)
                logger.info(f"File size: {file_size / 1024:.1f} KB")
            else:
                logger.warning(f"Export reported success but file not found: {export_path}")
            
            # Save metadata to scene after successful export
            persist_metadata(scene, asset_type, family, standard, role, export_path, limit_visible)
            logger.debug("Metadata persisted to scene")
            
            logger.info(f"=== Export Complete ===")
            return {"FINISHED"}
        
        except RuntimeError as e:
            error_msg = f"FBX export failed: {str(e)}"
            logger.error(error_msg)
            self.report({"ERROR"}, error_msg)
            logger.info(f"=== Export Failed ===")
            return {"CANCELLED"}
        except Exception as e:
            # Catch unexpected errors
            error_msg = f"Unexpected error during export: {type(e).__name__}: {str(e)}"
            logger.error(error_msg)
            self.report({"ERROR"}, error_msg)
            logger.info(f"=== Export Failed (Unexpected Error) ===")
            return {"CANCELLED"}


class SPACE1_OT_update_export_path(bpy.types.Operator):
    """Regenerate export path based on current metadata"""
    bl_idname = "space1.update_export_path"
    bl_label = "Update Export Path"
    bl_options = {"REGISTER"}

    def execute(self, context):
        """Update the export path in scene"""
        scene = context.scene
        
        asset_type = scene.get(constants.CUSTOM_PROPS["asset_type"], "GENERAL")
        family = scene.get(constants.CUSTOM_PROPS["family"], None)
        standard = scene.get(constants.CUSTOM_PROPS["standard"], None)
        role = scene.get(constants.CUSTOM_PROPS["role"], None)
        
        logger.debug(f"Updating export path for Asset Type: {asset_type}, Family: {family}, Standard: {standard}, Role: {role}")
        
        # Resolve Unity project root from preferences first, then auto-detect fallback.
        bpy_file_path = bpy.data.filepath or os.getcwd()
        unity_root = preferences.get_unity_project_path(context)
        
        if not unity_root:
            logger.warning(f"Could not auto-detect Unity project from: {bpy_file_path}")
            logger.warning("Manual export path is still available in the Space1 panel")
            self.report({"WARNING"}, "Could not auto-detect Unity project. You can still set Export Path manually.")
            return {"FINISHED"}
        
        logger.debug(f"Detected Unity project root: {unity_root}")
        
        # Get blend filename for export
        filename = path_utils.get_filename_from_blend(bpy_file_path)
        logger.debug(f"Blend filename (stem): {filename}")
        
        # Generate path
        new_path, is_valid = path_utils.generate_export_path(
            asset_type,
            family,
            role,
            standard,
            unity_root,
            filename,
        )
        
        if is_valid:
            scene[constants.CUSTOM_PROPS["export_path"]] = new_path
            logger.info(f"Export path updated: {new_path}")
            self.report({"INFO"}, "Export path updated")
        else:
            logger.info("Export path not generated yet: awaiting required metadata")
            waiting_msg = "Export path not generated yet. For splicing assets, select both Family and Role."
            self.report({"WARNING"}, waiting_msg)
        
        return {"FINISHED"}


def persist_metadata(
    scene: bpy.types.Scene,
    asset_type: str,
    family: str,
    standard: str,
    role: str,
    export_path: str,
    limit_visible: bool,
) -> None:
    """
    Save metadata to scene custom properties for persistence across saves.
    
    Args:
        scene: bpy.types.Scene object
        asset_type: ASSET_TYPES key
        family: FAMILIES key or None
        standard: CORP_STANDARDS key or None
        role: ROLES key or None
        export_path: Full path to exported FBX
        limit_visible: Boolean for visible objects limitation
    """
    try:
        scene[constants.CUSTOM_PROPS["asset_type"]] = asset_type
        scene[constants.CUSTOM_PROPS["family"]] = family or ""
        scene[constants.CUSTOM_PROPS["standard"]] = standard or ""
        scene[constants.CUSTOM_PROPS["role"]] = role or ""
        scene[constants.CUSTOM_PROPS["export_path"]] = export_path
        scene[constants.CUSTOM_PROPS["limit_visible"]] = limit_visible
        scene[constants.CUSTOM_PROPS["plugin_version"]] = constants.BL_INFO["version"]
        
        logger.debug("Metadata persisted successfully")
    except Exception as e:
        logger.warning(f"Could not persist metadata: {str(e)}")


def load_metadata(scene: bpy.types.Scene) -> dict:
    """
    Load metadata from scene custom properties.
    
    Returns dict with keys: asset_type, family, standard, role, export_path, limit_visible
    Default values are used if properties are not found.
    """
    try:
        metadata = {
            "asset_type": scene.get(constants.CUSTOM_PROPS["asset_type"], "GENERAL"),
            "family": scene.get(constants.CUSTOM_PROPS["family"], None) or None,
            "standard": scene.get(constants.CUSTOM_PROPS["standard"], None) or None,
            "role": scene.get(constants.CUSTOM_PROPS["role"], None) or None,
            "export_path": scene.get(constants.CUSTOM_PROPS["export_path"], ""),
            "limit_visible": scene.get(constants.CUSTOM_PROPS["limit_visible"], True),
        }
        logger.debug("Metadata loaded from scene")
        return metadata
    except Exception as e:
        logger.warning(f"Could not load metadata: {str(e)}")
        # Return sensible defaults if loading fails
        return {
            "asset_type": "GENERAL",
            "family": None,
            "standard": None,
            "role": None,
            "export_path": "",
            "limit_visible": True,
        }


def register():
    """Register operator classes"""
    logger.debug("Registering operators...")
    bpy.utils.register_class(SPACE1_OT_export_to_unity)
    bpy.utils.register_class(SPACE1_OT_update_export_path)
    logger.debug("Operators registered")


def unregister():
    """Unregister operator classes"""
    logger.debug("Unregistering operators...")
    bpy.utils.unregister_class(SPACE1_OT_update_export_path)
    bpy.utils.unregister_class(SPACE1_OT_export_to_unity)
    logger.debug("Operators unregistered")
