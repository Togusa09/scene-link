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
from . import metadata_props

logger = logging_utils.get_logger("Space1")


def _get_export_path(self):
    """Read export path from scene custom properties."""
    return metadata_props.get(self, "export_path", "")


def _set_export_path(self, value):
    """Write export path to scene custom properties."""
    metadata_props.set(self, "export_path", value or "")


def _get_name(self):
    """Read canonical asset name from scene custom properties (falls back to legacy ship_name)."""
    return (
        metadata_props.get(self, "name", "")
        or metadata_props.get(self, "ship_name", "")
    )


def _set_name(self, value):
    """Write canonical asset name to scene custom properties, mirroring to legacy ship_name."""
    stripped = (value or "").strip()
    metadata_props.set(self, "name", stripped, mirror_legacy=True)
    metadata_props.set(self, "ship_name", stripped, mirror_legacy=True)


def _get_ship_name(self):
    """Read ship name from scene custom properties (legacy accessor)."""
    return metadata_props.get(self, "ship_name", "")


def _set_ship_name(self, value):
    """Write ship name to legacy scene custom property."""
    metadata_props.set(self, "ship_name", (value or "").strip(), mirror_legacy=True)


def _get_ship_section(self):
    """Read ship section from scene custom properties."""
    return metadata_props.get(self, "ship_section", "")


def _set_ship_section(self, value):
    """Write ship section to scene custom properties."""
    metadata_props.set(self, "ship_section", (value or "").strip(), mirror_legacy=True)


def _get_template_ship_name(self):
    """Read template ship name from scene custom properties."""
    return metadata_props.get(self, "template_ship_name", "")


def _set_template_ship_name(self, value):
    """Write template ship name to scene custom properties."""
    metadata_props.set(self, "template_ship_name", (value or "").strip(), mirror_legacy=True)


def _get_template_deck_count(self):
    """Read template deck count from scene custom properties."""
    return int(metadata_props.get(self, "template_deck_count", 3))


def _set_template_deck_count(self, value):
    """Write template deck count to scene custom properties."""
    metadata_props.set(self, "template_deck_count", max(1, min(10, int(value))), mirror_legacy=True)


def _get_template_deck_names(self):
    """Read template deck names from scene custom properties."""
    return metadata_props.get(self, "template_deck_names", "Bridge, Hab, Engineering")


def _set_template_deck_names(self, value):
    """Write template deck names to scene custom properties."""
    metadata_props.set(self, "template_deck_names", (value or "").strip(), mirror_legacy=True)


def _get_template_include_splicing_markers(self):
    """Read template marker toggle from scene custom properties."""
    return bool(metadata_props.get(self, "template_include_splicing_markers", False))


def _set_template_include_splicing_markers(self, value):
    """Write template marker toggle to scene custom properties."""
    metadata_props.set(self, "template_include_splicing_markers", bool(value), mirror_legacy=True)


def _get_template_seed_exports(self):
    """Read template export-seeding toggle from scene custom properties."""
    return bool(metadata_props.get(self, "template_seed_exports", True))


def _set_template_seed_exports(self, value):
    """Write template export-seeding toggle to scene custom properties."""
    metadata_props.set(self, "template_seed_exports", bool(value), mirror_legacy=True)


def _get_template_create_blockout(self):
    """Read template blockout toggle from scene custom properties."""
    return bool(metadata_props.get(self, "template_create_blockout", False))


def _set_template_create_blockout(self, value):
    """Write template blockout toggle to scene custom properties."""
    metadata_props.set(self, "template_create_blockout", bool(value), mirror_legacy=True)


def _get_show_spacecraft_scaffold(self):
    """Read scaffold section visibility from scene custom properties."""
    return bool(self.get("space1_show_spacecraft_scaffold", False))


def _set_show_spacecraft_scaffold(self, value):
    """Write scaffold section visibility to scene custom properties."""
    self["space1_show_spacecraft_scaffold"] = bool(value)


def _on_limit_visible_changed(self, _context):
    """Persist the UI checkbox value to scene custom properties."""
    metadata_props.set(self, "limit_visible", bool(self.space1_limit_visible), mirror_legacy=True)


class SCENELINK_PT_export_panel(bpy.types.Panel):
    """Main export panel for SceneLink Publisher"""
    bl_label = "SceneLink Publisher"
    bl_idname = "SCENELINK_PT_export_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "SceneLink"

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
        row.menu("SCENELINK_MT_asset_type", text=constants.ASSET_TYPES.get(current_asset_type, "Select..."))
        
        # Shared metadata for all typed exports (spacecraft + splicing)
        if current_asset_type in constants.TYPED_ASSET_TYPES:
            layout.separator()
            layout.label(text="Asset Metadata:", icon="PROPERTIES")
            is_spacecraft = current_asset_type == "SPACECRAFT"

            row = layout.row()
            row.enabled = not is_spacecraft
            row.prop(scene, "space1_name", text="Name")

            row = layout.row()
            row.enabled = not is_spacecraft
            row.label(text="Faction:")
            faction_values = path_utils.get_faction_values_for_asset_type(current_asset_type)
            row.menu("SCENELINK_MT_faction", text=faction_values.get(metadata.get("faction"), "Select Faction..."))

            if is_spacecraft:
                info_row = layout.row()
                info_row.label(text="Spacecraft metadata is shown read-only here. Use SceneLink Bulk Export to edit/export.", icon="INFO")

        # Type-specific configuration
        if current_asset_type in constants.SPLICING_ASSET_TYPES:
            layout.separator()
            layout.label(text="Splicing Configuration:", icon="PREFERENCES")

            # Standard selection is shown for all splicing factions.
            row = layout.row()
            row.label(text="Standard:")
            row.menu(
                "SCENELINK_MT_standard",
                text=path_utils.get_standard_values_for_asset_type(current_asset_type).get(metadata.get("standard"), "None"),
            )
            
            # Role selection
            row = layout.row()
            row.label(text="Role:")
            role_values = path_utils.get_role_values_for_asset_type(current_asset_type)
            row.menu("SCENELINK_MT_role", text=role_values.get(metadata.get("role"), "Select Role..."))

            if current_asset_type == "SPLICING_CONNECTOR":
                info_row = layout.row()
                info_row.label(text="Splicing Connector export/scaffold workflows are handled in SceneLink Bulk Export.", icon="INFO")
        elif current_asset_type == "SPACECRAFT":
            layout.separator()
            layout.label(text="Spacecraft Export Routing", icon="INFO")
            row = layout.row()
            row.label(text="Use SceneLink Bulk Export for Spacecraft refresh/export actions.", icon="BLANK1")
        
        layout.separator()
        
        # Export Path Display / Manual Override
        layout.label(text="Export Path:", icon="FILE_FOLDER")
        export_path = metadata.get("export_path", "")

        # Always allow manual entry, even when project auto-detection fails.
        row = layout.row()
        row.prop(scene, "space1_export_path", text="")

        # Path refresh actions
        row = layout.row(align=True)
        preserve_op = row.operator("scenelink.update_export_path", text="Refresh Path", icon="FILE_REFRESH")
        preserve_op.refresh_filename = False
        regenerate_op = row.operator("scenelink.update_export_path", text="Refresh Path + Name", icon="FILE_TEXT")
        regenerate_op.refresh_filename = True

        row = layout.row()
        open_op = row.operator("wm.url_open", text="Open Location", icon="FILEBROWSER")
        open_op.url = "file:///" + scene.space1_export_path.replace("/", "\\") if scene.space1_export_path else ""
        
        layout.separator()
        
        if current_asset_type not in {"SPACECRAFT", "SPLICING_CONNECTOR"}:
            # Export Options
            layout.label(text="Export Options:", icon="SETTINGS")

            limit_visible = metadata.get("limit_visible", True)
            row = layout.row()
            row.prop(scene, "space1_limit_visible", text="Filter Export Set by Visible")
        else:
            info_row = layout.row()
            if current_asset_type == "SPACECRAFT":
                info_row.label(text="Spacecraft export set is driven by 90_Export collection membership in bulk export.", icon="INFO")
            else:
                info_row.label(text="Splicing Connector bulk export creates separate plug/socket files per connector unit.", icon="INFO")
        
        layout.separator()
        
        # Status/Info Box
        box = layout.box()
        effective_path = scene.space1_export_path or export_path
        validation_result = validation.validate_export_config(
            asset_type=current_asset_type,
            faction=metadata.get("faction"),
            role=metadata.get("role"),
            export_path=effective_path,
            standard=metadata.get("standard"),
            name=metadata.get("name"),
            ship_part_kind=metadata.get("ship_part_kind"),
            ship_section=metadata.get("ship_section"),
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
                    metadata.get("faction"),
                    metadata.get("role"),
                    metadata.get("standard"),
                    metadata.get("name"),
                    metadata.get("ship_part_kind"),
                    metadata.get("ship_section"),
                )
                op = box.operator(
                    "scenelink.copy_expected_filename",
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
        if current_asset_type in {"SPACECRAFT", "SPLICING_CONNECTOR"}:
            row.enabled = False
            row.operator("scenelink.export_to_unity", text="Export to Unity", icon="EXPORT")
            note_row = layout.row()
            if current_asset_type == "SPACECRAFT":
                note_row.label(text="Spacecraft export is disabled in this panel. Use SceneLink Bulk Export.", icon="INFO")
            else:
                note_row.label(text="Splicing Connector export is disabled in this panel. Use SceneLink Bulk Export.", icon="INFO")
        else:
            row.operator("scenelink.export_to_unity", text="Export to Unity", icon="EXPORT")


class SCENELINK_MT_asset_type(bpy.types.Menu):
    """Menu for asset type selection"""
    bl_label = "Asset Type"
    bl_idname = "SCENELINK_MT_asset_type"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        
        for key, label in constants.ASSET_TYPES.items():
            op = layout.operator(
                "scenelink.set_asset_type",
                text=label,
                icon="CHECKMARK" if metadata_props.get(scene, "asset_type") == key else "BLANK1",
            )
            op.asset_type = key


class SCENELINK_MT_faction(bpy.types.Menu):
    """Menu for faction selection"""
    bl_label = "Faction"
    bl_idname = "SCENELINK_MT_faction"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        current = (
            metadata_props.get(scene, "faction")
            or metadata_props.get(scene, "family")
        )
        current_asset_type = (metadata_props.get(scene, "asset_type", "GENERAL") or "GENERAL").strip().upper()
        faction_values = path_utils.get_faction_values_for_asset_type(current_asset_type)
        
        for key, label in faction_values.items():
            op = layout.operator(
                "scenelink.set_faction",
                text=label,
                icon="CHECKMARK" if current == key else "BLANK1",
            )
            op.faction = key


# Legacy alias kept so any persisted bl_idname references resolve
SCENELINK_MT_family = SCENELINK_MT_faction


class SCENELINK_MT_role(bpy.types.Menu):
    """Menu for splicing role selection"""
    bl_label = "Role"
    bl_idname = "SCENELINK_MT_role"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        current = metadata_props.get(scene, "role")
        current_asset_type = (metadata_props.get(scene, "asset_type", "GENERAL") or "GENERAL").strip().upper()
        role_values = path_utils.get_role_values_for_asset_type(current_asset_type)

        for key, label in role_values.items():
            op = layout.operator(
                "scenelink.set_role",
                text=label,
                icon="CHECKMARK" if current == key else "BLANK1",
            )
            op.role = key


class SCENELINK_MT_standard(bpy.types.Menu):
    """Menu for Corp standard selection"""
    bl_label = "Standard"
    bl_idname = "SCENELINK_MT_standard"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        current = metadata_props.get(scene, "standard")
        current_asset_type = (metadata_props.get(scene, "asset_type", "GENERAL") or "GENERAL").strip().upper()
        standard_values = path_utils.get_standard_values_for_asset_type(current_asset_type)

        none_op = layout.operator(
            "scenelink.set_standard",
            text="None",
            icon="CHECKMARK" if not current else "BLANK1",
        )
        none_op.standard = ""

        for key, label in standard_values.items():
            op = layout.operator(
                "scenelink.set_standard",
                text=label,
                icon="CHECKMARK" if current == key else "BLANK1",
            )
            op.standard = key


class SCENELINK_MT_ship_part_kind(bpy.types.Menu):
    """Menu for spacecraft part kind selection"""
    bl_label = "Export Part Kind Filter"
    bl_idname = "SCENELINK_MT_ship_part_kind"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        current = metadata_props.get(scene, "ship_part_kind")
        part_kind_values = path_utils.get_part_kind_values_for_asset_type("SPACECRAFT", include_other=True)

        for key, label in part_kind_values.items():
            op = layout.operator(
                "scenelink.set_ship_part_kind",
                text=label,
                icon="CHECKMARK" if current == key else "BLANK1",
            )
            op.ship_part_kind = key


class SCENELINK_MT_ship_section(bpy.types.Menu):
    """Menu for spacecraft section suggestions"""
    bl_label = "Ship Section"
    bl_idname = "SCENELINK_MT_ship_section"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        part_kind = metadata_props.get(scene, "ship_part_kind")
        current = metadata_props.get(scene, "ship_section")

        section_info = operators.discover_ship_sections(scene, part_kind)
        section_candidates = section_info.get("sections", [])

        if not section_candidates:
            layout.label(text="No section suggestions available", icon="INFO")
            return

        for section in section_candidates:
            op = layout.operator(
                "scenelink.set_ship_section",
                text=section,
                icon="CHECKMARK" if current == section else "BLANK1",
            )
            op.ship_section = section

        layout.separator()
        custom_op = layout.operator(
            "scenelink.set_ship_section",
            text="Use current manual value",
            icon="GREASEPENCIL",
        )
        custom_op.ship_section = current or ""


# Operators for menu item callbacks
class SCENELINK_OT_set_asset_type(bpy.types.Operator):
    """Set the asset type and trigger path update"""
    bl_idname = "scenelink.set_asset_type"
    bl_label = "Set Asset Type"
    
    asset_type: bpy.props.StringProperty()

    def _safe_refresh_path(self):
        try:
            bpy.ops.scenelink.update_export_path()
        except RuntimeError as exc:
            logger.warning(f"Path refresh skipped: {exc}")
            self.report({"WARNING"}, "Path will update after required fields are selected.")

    def execute(self, context):
        metadata_props.set(context.scene, "asset_type", self.asset_type, mirror_legacy=True)
        
        # When switching TO quick-export types, clear name/faction so the fields aren't stale
        if self.asset_type in constants.QUICK_EXPORT_TYPES:
            for key in ("name", "faction", "family", "ship_name"):
                if metadata_props.has(context.scene, key):
                    metadata_props.set(context.scene, key, "", mirror_legacy=True)
        
        # Clear splicing-specific fields when switching away from splicing types
        if self.asset_type not in constants.SPLICING_ASSET_TYPES:
            metadata_props.set(context.scene, "standard", "", mirror_legacy=True)
            metadata_props.set(context.scene, "role", "", mirror_legacy=True)
        
        # Clear spacecraft-specific fields when switching away from spacecraft
        if self.asset_type != "SPACECRAFT":
            metadata_props.set(context.scene, "ship_part_kind", "", mirror_legacy=True)
            metadata_props.set(context.scene, "ship_section", "", mirror_legacy=True)
        # Trigger path update
        self._safe_refresh_path()
        return {"FINISHED"}


class SCENELINK_OT_set_faction(bpy.types.Operator):
    """Set the asset faction"""
    bl_idname = "scenelink.set_faction"
    bl_label = "Set Faction"
    
    faction: bpy.props.StringProperty()

    def _safe_refresh_path(self):
        try:
            bpy.ops.scenelink.update_export_path()
        except RuntimeError as exc:
            logger.warning(f"Path refresh skipped: {exc}")
            self.report({"WARNING"}, "Path will update after required fields are selected.")

    def execute(self, context):
        # Write canonical key and mirror to legacy key
        metadata_props.set(context.scene, "faction", self.faction, mirror_legacy=True)
        metadata_props.set(context.scene, "family", self.faction, mirror_legacy=True)
        self._safe_refresh_path()
        return {"FINISHED"}


# Legacy alias so any code calling scenelink.set_family still works at Python level
SCENELINK_OT_set_family = SCENELINK_OT_set_faction


class SCENELINK_OT_set_role(bpy.types.Operator):
    """Set the splicing role"""
    bl_idname = "scenelink.set_role"
    bl_label = "Set Role"
    
    role: bpy.props.StringProperty()

    def _safe_refresh_path(self):
        try:
            bpy.ops.scenelink.update_export_path()
        except RuntimeError as exc:
            logger.warning(f"Path refresh skipped: {exc}")
            self.report({"WARNING"}, "Path will update after required fields are selected.")

    def execute(self, context):
        metadata_props.set(context.scene, "role", self.role, mirror_legacy=True)
        self._safe_refresh_path()
        return {"FINISHED"}


class SCENELINK_OT_set_standard(bpy.types.Operator):
    """Set the Corp standard"""
    bl_idname = "scenelink.set_standard"
    bl_label = "Set Standard"

    standard: bpy.props.StringProperty()

    def _safe_refresh_path(self):
        try:
            bpy.ops.scenelink.update_export_path()
        except RuntimeError as exc:
            logger.warning(f"Path refresh skipped: {exc}")
            self.report({"WARNING"}, "Path will update after required fields are selected.")

    def execute(self, context):
        metadata_props.set(context.scene, "standard", self.standard, mirror_legacy=True)
        self._safe_refresh_path()
        return {"FINISHED"}


class SCENELINK_OT_set_ship_part_kind(bpy.types.Operator):
    """Set the spacecraft part kind"""
    bl_idname = "scenelink.set_ship_part_kind"
    bl_label = "Set Export Part Kind Filter"

    ship_part_kind: bpy.props.StringProperty()

    def _safe_refresh_path(self):
        try:
            bpy.ops.scenelink.update_export_path()
        except RuntimeError as exc:
            logger.warning(f"Path refresh skipped: {exc}")
            self.report({"WARNING"}, "Path will update after required fields are selected.")

    def execute(self, context):
        metadata_props.set(context.scene, "ship_part_kind", self.ship_part_kind, mirror_legacy=True)
        self._safe_refresh_path()
        return {"FINISHED"}


class SCENELINK_OT_set_ship_section(bpy.types.Operator):
    """Set spacecraft section"""
    bl_idname = "scenelink.set_ship_section"
    bl_label = "Set Section"

    ship_section: bpy.props.StringProperty()

    def _safe_refresh_path(self):
        try:
            bpy.ops.scenelink.update_export_path()
        except RuntimeError as exc:
            logger.warning(f"Path refresh skipped: {exc}")
            self.report({"WARNING"}, "Path will update after required fields are selected.")

    def execute(self, context):
        metadata_props.set(context.scene, "ship_section", (self.ship_section or "").strip(), mirror_legacy=True)
        self._safe_refresh_path()
        return {"FINISHED"}


class SCENELINK_OT_copy_expected_filename(bpy.types.Operator):
    """Copy expected filename suggestion to clipboard"""
    bl_idname = "scenelink.copy_expected_filename"
    bl_label = "Copy Expected Filename"

    expected_name: bpy.props.StringProperty()

    def execute(self, context):
        context.window_manager.clipboard = self.expected_name or ""
        self.report({"INFO"}, "Expected filename copied to clipboard")
        return {"FINISHED"}


def register():
    """Register UI classes"""
    logger.debug("Registering UI classes...")
    bpy.utils.register_class(SCENELINK_PT_export_panel)
    bpy.utils.register_class(SCENELINK_MT_asset_type)
    bpy.utils.register_class(SCENELINK_MT_faction)
    bpy.utils.register_class(SCENELINK_MT_role)
    bpy.utils.register_class(SCENELINK_MT_standard)
    bpy.utils.register_class(SCENELINK_MT_ship_part_kind)
    bpy.utils.register_class(SCENELINK_MT_ship_section)
    bpy.utils.register_class(SCENELINK_OT_set_asset_type)
    bpy.utils.register_class(SCENELINK_OT_set_faction)
    bpy.utils.register_class(SCENELINK_OT_set_role)
    bpy.utils.register_class(SCENELINK_OT_set_standard)
    bpy.utils.register_class(SCENELINK_OT_set_ship_part_kind)
    bpy.utils.register_class(SCENELINK_OT_set_ship_section)
    bpy.utils.register_class(SCENELINK_OT_copy_expected_filename)
    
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
    bpy.types.Scene.space1_name = bpy.props.StringProperty(
        name="Name",
        description="Asset name used for typed exports (spacecraft and splicing)",
        get=_get_name,
        set=_set_name,
    )
    bpy.types.Scene.space1_ship_name = bpy.props.StringProperty(
        name="Ship Name",
        description="Ship identifier used for spacecraft exports",
        get=_get_ship_name,
        set=_set_ship_name,
    )
    bpy.types.Scene.space1_ship_section = bpy.props.StringProperty(
        name="Ship Section",
        description="Optional section name for deck or module exports",
        get=_get_ship_section,
        set=_set_ship_section,
    )
    bpy.types.Scene.space1_show_spacecraft_scaffold = bpy.props.BoolProperty(
        name="Show Shuttle Scaffold Tools",
        description="Show/hide rarely used spacecraft scaffold controls",
        default=False,
        get=_get_show_spacecraft_scaffold,
        set=_set_show_spacecraft_scaffold,
    )
    bpy.types.Scene.space1_template_ship_name = bpy.props.StringProperty(
        name="Template Ship Name",
        description="Ship name used when scaffolding a new spacecraft scene",
        get=_get_template_ship_name,
        set=_set_template_ship_name,
    )
    bpy.types.Scene.space1_template_deck_count = bpy.props.IntProperty(
        name="Template Deck Count",
        description="Number of deck collections to scaffold",
        min=1,
        max=10,
        get=_get_template_deck_count,
        set=_set_template_deck_count,
    )
    bpy.types.Scene.space1_template_deck_names = bpy.props.StringProperty(
        name="Template Deck Names",
        description="Comma-separated deck names for scaffold generation",
        get=_get_template_deck_names,
        set=_set_template_deck_names,
    )
    bpy.types.Scene.space1_template_include_splicing_markers = bpy.props.BoolProperty(
        name="Template Include Splicing Markers",
        description="Create PlugOriginMarker and CableConnectMarker during scaffold generation",
        get=_get_template_include_splicing_markers,
        set=_set_template_include_splicing_markers,
    )
    bpy.types.Scene.space1_template_seed_exports = bpy.props.BoolProperty(
        name="Template Seed Exports",
        description="Create default EXP_* collections under 90_Export",
        get=_get_template_seed_exports,
        set=_set_template_seed_exports,
    )
    bpy.types.Scene.space1_template_create_blockout = bpy.props.BoolProperty(
        name="Template Create Blockout",
        description="Generate primitive example blockout meshes after scaffold creation",
        get=_get_template_create_blockout,
        set=_set_template_create_blockout,
    )
    logger.debug("UI classes and scene properties registered")


def unregister():
    """Unregister UI classes"""
    logger.debug("Unregistering UI classes...")
    bpy.utils.unregister_class(SCENELINK_OT_copy_expected_filename)
    bpy.utils.unregister_class(SCENELINK_OT_set_ship_section)
    bpy.utils.unregister_class(SCENELINK_OT_set_ship_part_kind)
    bpy.utils.unregister_class(SCENELINK_OT_set_standard)
    bpy.utils.unregister_class(SCENELINK_OT_set_role)
    bpy.utils.unregister_class(SCENELINK_OT_set_faction)
    bpy.utils.unregister_class(SCENELINK_OT_set_asset_type)
    bpy.utils.unregister_class(SCENELINK_MT_ship_section)
    bpy.utils.unregister_class(SCENELINK_MT_ship_part_kind)
    bpy.utils.unregister_class(SCENELINK_MT_standard)
    bpy.utils.unregister_class(SCENELINK_MT_role)
    bpy.utils.unregister_class(SCENELINK_MT_faction)
    bpy.utils.unregister_class(SCENELINK_MT_asset_type)
    bpy.utils.unregister_class(SCENELINK_PT_export_panel)
    
    # Clean up properties
    if hasattr(bpy.types.Scene, "space1_limit_visible"):
        del bpy.types.Scene.space1_limit_visible
    if hasattr(bpy.types.Scene, "space1_export_path"):
        del bpy.types.Scene.space1_export_path
    if hasattr(bpy.types.Scene, "space1_name"):
        del bpy.types.Scene.space1_name
    if hasattr(bpy.types.Scene, "space1_ship_name"):
        del bpy.types.Scene.space1_ship_name
    if hasattr(bpy.types.Scene, "space1_ship_section"):
        del bpy.types.Scene.space1_ship_section
    if hasattr(bpy.types.Scene, "space1_show_spacecraft_scaffold"):
        del bpy.types.Scene.space1_show_spacecraft_scaffold
    if hasattr(bpy.types.Scene, "space1_template_ship_name"):
        del bpy.types.Scene.space1_template_ship_name
    if hasattr(bpy.types.Scene, "space1_template_deck_count"):
        del bpy.types.Scene.space1_template_deck_count
    if hasattr(bpy.types.Scene, "space1_template_deck_names"):
        del bpy.types.Scene.space1_template_deck_names
    if hasattr(bpy.types.Scene, "space1_template_include_splicing_markers"):
        del bpy.types.Scene.space1_template_include_splicing_markers
    if hasattr(bpy.types.Scene, "space1_template_seed_exports"):
        del bpy.types.Scene.space1_template_seed_exports
    if hasattr(bpy.types.Scene, "space1_template_create_blockout"):
        del bpy.types.Scene.space1_template_create_blockout
    logger.debug("UI classes unregistered")
