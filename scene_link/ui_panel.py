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
        if effective_path and path_utils.is_valid_unity_path(effective_path):
            box.label(text="✓ Path is valid", icon="CHECKMARK")
        else:
            box.label(text="⚠ Path is incomplete. You can set it manually.", icon="ERROR")
        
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


# Operators for menu item callbacks
class SPACE1_OT_set_asset_type(bpy.types.Operator):
    """Set the asset type and trigger path update"""
    bl_idname = "space1.set_asset_type"
    bl_label = "Set Asset Type"
    
    asset_type: bpy.props.StringProperty()

    def execute(self, context):
        context.scene[constants.CUSTOM_PROPS["asset_type"]] = self.asset_type
        # Clear family/role if switching to non-splicing type
        if self.asset_type not in constants.SPLICING_ASSET_TYPES:
            context.scene[constants.CUSTOM_PROPS["family"]] = ""
            context.scene[constants.CUSTOM_PROPS["role"]] = ""
        # Trigger path update
        bpy.ops.space1.update_export_path()
        return {"FINISHED"}


class SPACE1_OT_set_family(bpy.types.Operator):
    """Set the splicing family"""
    bl_idname = "space1.set_family"
    bl_label = "Set Family"
    
    family: bpy.props.StringProperty()

    def execute(self, context):
        context.scene[constants.CUSTOM_PROPS["family"]] = self.family
        bpy.ops.space1.update_export_path()
        return {"FINISHED"}


class SPACE1_OT_set_role(bpy.types.Operator):
    """Set the splicing role"""
    bl_idname = "space1.set_role"
    bl_label = "Set Role"
    
    role: bpy.props.StringProperty()

    def execute(self, context):
        context.scene[constants.CUSTOM_PROPS["role"]] = self.role
        bpy.ops.space1.update_export_path()
        return {"FINISHED"}


def register():
    """Register UI classes"""
    logger.debug("Registering UI classes...")
    bpy.utils.register_class(SPACE1_PT_export_panel)
    bpy.utils.register_class(SPACE1_MT_asset_type)
    bpy.utils.register_class(SPACE1_MT_family)
    bpy.utils.register_class(SPACE1_MT_role)
    bpy.utils.register_class(SPACE1_OT_set_asset_type)
    bpy.utils.register_class(SPACE1_OT_set_family)
    bpy.utils.register_class(SPACE1_OT_set_role)
    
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
    bpy.utils.unregister_class(SPACE1_OT_set_role)
    bpy.utils.unregister_class(SPACE1_OT_set_family)
    bpy.utils.unregister_class(SPACE1_OT_set_asset_type)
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
