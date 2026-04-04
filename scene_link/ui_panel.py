"""
UI Panel for Space1 Blender Export Plugin.
Provides the main interface in the 3D Viewport for artists.
"""

import bpy
from . import constants
from . import path_utils
from . import operators
from . import preferences
from . import logging_utils
from . import validation

logger = logging_utils.get_logger("Space1")


def _get_export_path(self):
    """Read export path from scene custom properties."""
    return self.get(constants.CUSTOM_PROPS["export_path"], "")


def _set_export_path(self, value):
    """Write export path to scene custom properties."""
    self[constants.CUSTOM_PROPS["export_path"]] = value or ""


def _on_limit_visible_changed(self, _context):
    """Persist the UI checkbox value to scene custom properties."""
    self[constants.CUSTOM_PROPS["limit_visible"]] = bool(self.space1_limit_visible)


class SPACE1_PT_export_panel(bpy.types.Panel):
    """Main export panel for Space1 Unity integration"""
    bl_label = "Space1 Unity Export"
    bl_idname = "SPACE1_PT_export_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Space1"

    def draw(self, context):
        """Draw the panel UI"""
        layout = self.layout
        scene = context.scene
        
        # Load current metadata
        metadata = operators.load_metadata(scene)
        
        # Title section
        layout.label(text="FBX Export Configuration", icon="EXPORT")
        layout.separator()
        
        # Asset Type Selection
        layout.label(text="Asset Type:", icon="OBJECT_DATA")
        current_asset_type = metadata.get("asset_type", "GENERAL")

        # Manual asset type menu (since enum props are complex in dynamic panels)
        row = layout.row()
        row.menu("SPACE1_MT_asset_type", text=constants.ASSET_TYPES.get(current_asset_type, "Select..."))
        
        # Show Family and Role only for splicing assets
        if current_asset_type in constants.SPLICING_ASSET_TYPES:
            layout.separator()
            layout.label(text="Splicing Configuration:", icon="PREFERENCES")
            
            # Family selection
            row = layout.row()
            row.label(text="Family:")
            row.menu("SPACE1_MT_family", text=constants.FAMILIES.get(metadata.get("family"), "Select Family..."))

            # Standard selection is shown for all splicing families.
            row = layout.row()
            row.label(text="Standard:")
            row.menu(
                "SPACE1_MT_standard",
                text=constants.CORP_STANDARDS.get(metadata.get("standard"), "None"),
            )
            
            # Role selection
            row = layout.row()
            row.label(text="Role:")
            row.menu("SPACE1_MT_role", text=constants.ROLES.get(metadata.get("role"), "Select Role..."))
        
        layout.separator()
        
        # Export Path Display / Manual Override
        layout.label(text="Export Path:", icon="FILE_FOLDER")
        export_path = metadata.get("export_path", "")

        # Always allow manual entry, even when project auto-detection fails.
        row = layout.row()
        row.prop(scene, "space1_export_path", text="")
        
        # Button to refresh path
        row = layout.row(align=True)
        row.operator("space1.update_export_path", text="Refresh Path", icon="FILE_REFRESH")
        open_op = row.operator("wm.url_open", text="", icon="FILEBROWSER")
        open_op.url = "file:///" + scene.space1_export_path.replace("/", "\\") if scene.space1_export_path else ""
        
        layout.separator()
        
        # Export Options
        layout.label(text="Export Options:", icon="SETTINGS")
        
        limit_visible = metadata.get("limit_visible", True)
        row = layout.row()
        row.prop(scene, "space1_limit_visible", text="Limit to Visible Objects")
        
        layout.separator()
        
        # Status/Info Box
        box = layout.box()
        effective_path = scene.space1_export_path or export_path
        validation_result = validation.validate_export_config(
            asset_type=current_asset_type,
            family=metadata.get("family"),
            role=metadata.get("role"),
            export_path=effective_path,
            standard=metadata.get("standard"),
        )

        if not effective_path:
            box.label(text="⚠ Path is incomplete. You can set it manually.", icon="ERROR")
        elif validation_result.errors:
            has_filename_warning = any(
                issue.field == "filename" and issue.severity == "warning"
                for issue in validation_result.errors
            )

            for issue in validation_result.errors[:3]:
                if issue.severity == "error":
                    box.label(text=issue.message, icon="ERROR")
                elif issue.severity == "warning":
                    box.label(text=issue.message, icon="ERROR")
                else:
                    box.label(text=issue.message, icon="INFO")

            if has_filename_warning:
                suggested_name = validation.get_expected_filename(
                    current_asset_type,
                    metadata.get("family"),
                    metadata.get("role"),
                    metadata.get("standard"),
                )
                op = box.operator(
                    "space1.copy_expected_filename",
                    text="Copy Expected Name",
                    icon="COPYDOWN",
                )
                op.expected_name = suggested_name
        else:
            box.label(text="✓ Path is valid", icon="CHECKMARK")
        
        layout.separator()
        
        # Export Button (prominent)
        row = layout.row(align=True)
        row.scale_y = 1.5
        row.operator("space1.export_to_unity", text="Export to Unity", icon="EXPORT")


class SPACE1_MT_asset_type(bpy.types.Menu):
    """Menu for asset type selection"""
    bl_label = "Asset Type"
    bl_idname = "SPACE1_MT_asset_type"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        
        for key, label in constants.ASSET_TYPES.items():
            op = layout.operator(
                "space1.set_asset_type",
                text=label,
                icon="CHECKMARK" if scene.get(constants.CUSTOM_PROPS["asset_type"]) == key else "BLANK1",
            )
            op.asset_type = key


class SPACE1_MT_family(bpy.types.Menu):
    """Menu for splicing family selection"""
    bl_label = "Family"
    bl_idname = "SPACE1_MT_family"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        current = scene.get(constants.CUSTOM_PROPS["family"])
        
        for key, label in constants.FAMILIES.items():
            op = layout.operator(
                "space1.set_family",
                text=label,
                icon="CHECKMARK" if current == key else "BLANK1",
            )
            op.family = key


class SPACE1_MT_role(bpy.types.Menu):
    """Menu for splicing role selection"""
    bl_label = "Role"
    bl_idname = "SPACE1_MT_role"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        current = scene.get(constants.CUSTOM_PROPS["role"])
        
        for key, label in constants.ROLES.items():
            op = layout.operator(
                "space1.set_role",
                text=label,
                icon="CHECKMARK" if current == key else "BLANK1",
            )
            op.role = key


class SPACE1_MT_standard(bpy.types.Menu):
    """Menu for Corp standard selection"""
    bl_label = "Standard"
    bl_idname = "SPACE1_MT_standard"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        current = scene.get(constants.CUSTOM_PROPS["standard"])

        none_op = layout.operator(
            "space1.set_standard",
            text="None",
            icon="CHECKMARK" if not current else "BLANK1",
        )
        none_op.standard = ""

        for key, label in constants.CORP_STANDARDS.items():
            op = layout.operator(
                "space1.set_standard",
                text=label,
                icon="CHECKMARK" if current == key else "BLANK1",
            )
            op.standard = key


# Operators for menu item callbacks
class SPACE1_OT_set_asset_type(bpy.types.Operator):
    """Set the asset type and trigger path update"""
    bl_idname = "space1.set_asset_type"
    bl_label = "Set Asset Type"
    
    asset_type: bpy.props.StringProperty()

    def _safe_refresh_path(self):
        try:
            bpy.ops.space1.update_export_path()
        except RuntimeError as exc:
            logger.warning(f"Path refresh skipped: {exc}")
            self.report({"WARNING"}, "Path will update after required fields are selected.")

    def execute(self, context):
        context.scene[constants.CUSTOM_PROPS["asset_type"]] = self.asset_type
        # Clear family/role if switching to non-splicing type
        if self.asset_type not in constants.SPLICING_ASSET_TYPES:
            context.scene[constants.CUSTOM_PROPS["family"]] = ""
            context.scene[constants.CUSTOM_PROPS["standard"]] = ""
            context.scene[constants.CUSTOM_PROPS["role"]] = ""
        # Trigger path update
        self._safe_refresh_path()
        return {"FINISHED"}


class SPACE1_OT_set_family(bpy.types.Operator):
    """Set the splicing family"""
    bl_idname = "space1.set_family"
    bl_label = "Set Family"
    
    family: bpy.props.StringProperty()

    def _safe_refresh_path(self):
        try:
            bpy.ops.space1.update_export_path()
        except RuntimeError as exc:
            logger.warning(f"Path refresh skipped: {exc}")
            self.report({"WARNING"}, "Path will update after required fields are selected.")

    def execute(self, context):
        context.scene[constants.CUSTOM_PROPS["family"]] = self.family
        self._safe_refresh_path()
        return {"FINISHED"}


class SPACE1_OT_set_role(bpy.types.Operator):
    """Set the splicing role"""
    bl_idname = "space1.set_role"
    bl_label = "Set Role"
    
    role: bpy.props.StringProperty()

    def _safe_refresh_path(self):
        try:
            bpy.ops.space1.update_export_path()
        except RuntimeError as exc:
            logger.warning(f"Path refresh skipped: {exc}")
            self.report({"WARNING"}, "Path will update after required fields are selected.")

    def execute(self, context):
        context.scene[constants.CUSTOM_PROPS["role"]] = self.role
        self._safe_refresh_path()
        return {"FINISHED"}


class SPACE1_OT_set_standard(bpy.types.Operator):
    """Set the Corp standard"""
    bl_idname = "space1.set_standard"
    bl_label = "Set Standard"

    standard: bpy.props.StringProperty()

    def _safe_refresh_path(self):
        try:
            bpy.ops.space1.update_export_path()
        except RuntimeError as exc:
            logger.warning(f"Path refresh skipped: {exc}")
            self.report({"WARNING"}, "Path will update after required fields are selected.")

    def execute(self, context):
        context.scene[constants.CUSTOM_PROPS["standard"]] = self.standard
        self._safe_refresh_path()
        return {"FINISHED"}


class SPACE1_OT_copy_expected_filename(bpy.types.Operator):
    """Copy expected filename suggestion to clipboard"""
    bl_idname = "space1.copy_expected_filename"
    bl_label = "Copy Expected Filename"

    expected_name: bpy.props.StringProperty()

    def execute(self, context):
        context.window_manager.clipboard = self.expected_name or ""
        self.report({"INFO"}, "Expected filename copied to clipboard")
        return {"FINISHED"}


def register():
    """Register UI classes"""
    logger.debug("Registering UI classes...")
    bpy.utils.register_class(SPACE1_PT_export_panel)
    bpy.utils.register_class(SPACE1_MT_asset_type)
    bpy.utils.register_class(SPACE1_MT_family)
    bpy.utils.register_class(SPACE1_MT_role)
    bpy.utils.register_class(SPACE1_MT_standard)
    bpy.utils.register_class(SPACE1_OT_set_asset_type)
    bpy.utils.register_class(SPACE1_OT_set_family)
    bpy.utils.register_class(SPACE1_OT_set_role)
    bpy.utils.register_class(SPACE1_OT_set_standard)
    bpy.utils.register_class(SPACE1_OT_copy_expected_filename)
    
    # Register scene properties for UI display
    bpy.types.Scene.space1_limit_visible = bpy.props.BoolProperty(
        name="Limit to Visible Objects",
        description="Only export visible objects in the scene",
        default=True,
        update=_on_limit_visible_changed,
    )
    bpy.types.Scene.space1_export_path = bpy.props.StringProperty(
        name="Export Path",
        description="Manual FBX export path (can be used when Unity project detection is unavailable)",
        subtype="FILE_PATH",
        get=_get_export_path,
        set=_set_export_path,
    )
    logger.debug("UI classes and scene properties registered")


def unregister():
    """Unregister UI classes"""
    logger.debug("Unregistering UI classes...")
    bpy.utils.unregister_class(SPACE1_OT_copy_expected_filename)
    bpy.utils.unregister_class(SPACE1_OT_set_standard)
    bpy.utils.unregister_class(SPACE1_OT_set_role)
    bpy.utils.unregister_class(SPACE1_OT_set_family)
    bpy.utils.unregister_class(SPACE1_OT_set_asset_type)
    bpy.utils.unregister_class(SPACE1_MT_standard)
    bpy.utils.unregister_class(SPACE1_MT_role)
    bpy.utils.unregister_class(SPACE1_MT_family)
    bpy.utils.unregister_class(SPACE1_MT_asset_type)
    bpy.utils.unregister_class(SPACE1_PT_export_panel)
    
    # Clean up properties
    if hasattr(bpy.types.Scene, "space1_limit_visible"):
        del bpy.types.Scene.space1_limit_visible
    if hasattr(bpy.types.Scene, "space1_export_path"):
        del bpy.types.Scene.space1_export_path
    logger.debug("UI classes unregistered")
