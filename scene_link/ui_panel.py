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


def _get_name(self):
    """Read canonical asset name from scene custom properties (falls back to legacy ship_name)."""
    return (
        self.get(constants.CUSTOM_PROPS["name"], "")
        or self.get(constants.CUSTOM_PROPS["ship_name"], "")
    )


def _set_name(self, value):
    """Write canonical asset name to scene custom properties, mirroring to legacy ship_name."""
    stripped = (value or "").strip()
    self[constants.CUSTOM_PROPS["name"]] = stripped
    self[constants.CUSTOM_PROPS["ship_name"]] = stripped  # mirror to legacy key


def _get_ship_name(self):
    """Read ship name from scene custom properties (legacy accessor)."""
    return self.get(constants.CUSTOM_PROPS["ship_name"], "")


def _set_ship_name(self, value):
    """Write ship name to legacy scene custom property."""
    self[constants.CUSTOM_PROPS["ship_name"]] = (value or "").strip()


def _get_ship_section(self):
    """Read ship section from scene custom properties."""
    return self.get(constants.CUSTOM_PROPS["ship_section"], "")


def _set_ship_section(self, value):
    """Write ship section to scene custom properties."""
    self[constants.CUSTOM_PROPS["ship_section"]] = (value or "").strip()


def _get_template_ship_name(self):
    """Read template ship name from scene custom properties."""
    return self.get(constants.CUSTOM_PROPS["template_ship_name"], "")


def _set_template_ship_name(self, value):
    """Write template ship name to scene custom properties."""
    self[constants.CUSTOM_PROPS["template_ship_name"]] = (value or "").strip()


def _get_template_deck_count(self):
    """Read template deck count from scene custom properties."""
    return int(self.get(constants.CUSTOM_PROPS["template_deck_count"], 3))


def _set_template_deck_count(self, value):
    """Write template deck count to scene custom properties."""
    self[constants.CUSTOM_PROPS["template_deck_count"]] = max(1, min(10, int(value)))


def _get_template_deck_names(self):
    """Read template deck names from scene custom properties."""
    return self.get(constants.CUSTOM_PROPS["template_deck_names"], "Bridge, Hab, Engineering")


def _set_template_deck_names(self, value):
    """Write template deck names to scene custom properties."""
    self[constants.CUSTOM_PROPS["template_deck_names"]] = (value or "").strip()


def _get_template_include_splicing_markers(self):
    """Read template marker toggle from scene custom properties."""
    return bool(self.get(constants.CUSTOM_PROPS["template_include_splicing_markers"], False))


def _set_template_include_splicing_markers(self, value):
    """Write template marker toggle to scene custom properties."""
    self[constants.CUSTOM_PROPS["template_include_splicing_markers"]] = bool(value)


def _get_template_seed_exports(self):
    """Read template export-seeding toggle from scene custom properties."""
    return bool(self.get(constants.CUSTOM_PROPS["template_seed_exports"], True))


def _set_template_seed_exports(self, value):
    """Write template export-seeding toggle to scene custom properties."""
    self[constants.CUSTOM_PROPS["template_seed_exports"]] = bool(value)


def _get_template_create_blockout(self):
    """Read template blockout toggle from scene custom properties."""
    return bool(self.get(constants.CUSTOM_PROPS["template_create_blockout"], False))


def _set_template_create_blockout(self, value):
    """Write template blockout toggle to scene custom properties."""
    self[constants.CUSTOM_PROPS["template_create_blockout"]] = bool(value)


def _get_show_spacecraft_scaffold(self):
    """Read scaffold section visibility from scene custom properties."""
    return bool(self.get("space1_show_spacecraft_scaffold", False))


def _set_show_spacecraft_scaffold(self, value):
    """Write scaffold section visibility to scene custom properties."""
    self["space1_show_spacecraft_scaffold"] = bool(value)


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
        
        # Shared metadata for all typed exports (spacecraft + splicing)
        if current_asset_type in constants.TYPED_ASSET_TYPES:
            layout.separator()
            layout.label(text="Asset Metadata:", icon="PROPERTIES")

            row = layout.row()
            row.prop(scene, "space1_name", text="Name")

            row = layout.row()
            row.label(text="Faction:")
            row.menu("SPACE1_MT_faction", text=constants.FACTIONS.get(metadata.get("faction"), "Select Faction..."))

        # Type-specific configuration
        if current_asset_type in constants.SPLICING_ASSET_TYPES:
            layout.separator()
            layout.label(text="Splicing Configuration:", icon="PREFERENCES")

            # Standard selection is shown for all splicing factions.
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
        elif current_asset_type == "SPACECRAFT":
            layout.separator()
            layout.label(text="Spacecraft Configuration:", icon="OUTLINER_COLLECTION")

            row = layout.row()
            row.label(text="Export Part Kind:")
            row.menu(
                "SPACE1_MT_ship_part_kind",
                text=constants.SPACECRAFT_PART_KINDS.get(metadata.get("ship_part_kind"), "Select Export Part Kind..."),
            )

            ship_part_kind = metadata.get("ship_part_kind")
            section_info = operators.discover_ship_sections(scene, ship_part_kind)
            section_candidates = section_info.get("sections", [])
            section_source = section_info.get("source")

            if section_candidates:
                row = layout.row()
                row.label(text="Suggested Section:")
                row.menu(
                    "SPACE1_MT_ship_section",
                    text=metadata.get("ship_section") or "Select Suggested Section...",
                )

                row = layout.row()
                row.prop(scene, "space1_ship_section", text="Manual Override")

                source_label = ""
                if section_source == "EXP":
                    source_label = "Suggestions sourced from 90_Export grouped EXP collections (preferred: EXP_<Type>/EXP_<Section>)."
                elif section_source == "TEMPLATE":
                    source_label = "Suggestions sourced from top-level deck/module authoring collections."
                if source_label:
                    info_row = layout.row()
                    info_row.label(text=source_label, icon="INFO")
            else:
                row = layout.row()
                row.prop(scene, "space1_ship_section", text="Section")

                if ship_part_kind in {"DECK", "MODULE"}:
                    info_row = layout.row()
                    info_row.label(text="No section suggestions found. Enter section manually.", icon="INFO")
        
        layout.separator()
        
        # Export Path Display / Manual Override
        layout.label(text="Export Path:", icon="FILE_FOLDER")
        export_path = metadata.get("export_path", "")

        # Always allow manual entry, even when project auto-detection fails.
        row = layout.row()
        row.prop(scene, "space1_export_path", text="")

        # Path refresh actions
        row = layout.row(align=True)
        preserve_op = row.operator("space1.update_export_path", text="Refresh Path", icon="FILE_REFRESH")
        preserve_op.refresh_filename = False
        regenerate_op = row.operator("space1.update_export_path", text="Refresh Path + Name", icon="FILE_TEXT")
        regenerate_op.refresh_filename = True

        row = layout.row()
        open_op = row.operator("wm.url_open", text="Open Location", icon="FILEBROWSER")
        open_op.url = "file:///" + scene.space1_export_path.replace("/", "\\") if scene.space1_export_path else ""
        
        layout.separator()
        
        # Export Options
        layout.label(text="Export Options:", icon="SETTINGS")
        
        limit_visible = metadata.get("limit_visible", True)
        row = layout.row()
        row.prop(scene, "space1_limit_visible", text="Filter Export Set by Visible")

        if current_asset_type == "SPACECRAFT":
            info_row = layout.row()
            info_row.label(text="SPACECRAFT export set is driven by 90_Export grouped EXP collection membership.", icon="INFO")
        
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
                    "space1.copy_expected_filename",
                    text="Copy Expected Name",
                    icon="COPYDOWN",
                )
                op.expected_name = suggested_name
        else:
            box.label(text="✓ Path is valid", icon="CHECKMARK")

        if current_asset_type == "SPACECRAFT":
            layout.separator()
            header = layout.row(align=True)
            header.prop(
                scene,
                "space1_show_spacecraft_scaffold",
                text="Scaffold New Shuttle",
                icon="TRIA_DOWN" if scene.space1_show_spacecraft_scaffold else "TRIA_RIGHT",
                emboss=False,
            )

            if scene.space1_show_spacecraft_scaffold:
                scaffold_box = layout.box()

                row = scaffold_box.row()
                row.prop(scene, "space1_template_ship_name", text="Ship Name")

                row = scaffold_box.row()
                row.prop(scene, "space1_template_deck_count", text="Deck Count")

                row = scaffold_box.row()
                row.prop(scene, "space1_template_deck_names", text="Deck Names")

                row = scaffold_box.row()
                row.prop(scene, "space1_template_include_splicing_markers", text="Include Splicing Markers")

                row = scaffold_box.row()
                row.prop(scene, "space1_template_seed_exports", text="Seed Export Collections")

                row = scaffold_box.row()
                row.prop(scene, "space1_template_create_blockout", text="Create Example Blockout")

                op = scaffold_box.operator(
                    "space1.create_spacecraft_template",
                    text="Create Spacecraft Template",
                    icon="OUTLINER_COLLECTION",
                )
                op.ship_name = scene.space1_template_ship_name
                op.deck_count = scene.space1_template_deck_count
                op.deck_names_csv = scene.space1_template_deck_names
                op.include_splicing_markers = scene.space1_template_include_splicing_markers
                op.seed_exports = scene.space1_template_seed_exports
                op.create_blockout_example = scene.space1_template_create_blockout
        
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


class SPACE1_MT_faction(bpy.types.Menu):
    """Menu for faction selection"""
    bl_label = "Faction"
    bl_idname = "SPACE1_MT_faction"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        current = (
            scene.get(constants.CUSTOM_PROPS["faction"])
            or scene.get(constants.CUSTOM_PROPS["family"])
        )
        
        for key, label in constants.FACTIONS.items():
            op = layout.operator(
                "space1.set_faction",
                text=label,
                icon="CHECKMARK" if current == key else "BLANK1",
            )
            op.faction = key


# Legacy alias kept so any persisted bl_idname references resolve
SPACE1_MT_family = SPACE1_MT_faction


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


class SPACE1_MT_ship_part_kind(bpy.types.Menu):
    """Menu for spacecraft part kind selection"""
    bl_label = "Export Part Kind Filter"
    bl_idname = "SPACE1_MT_ship_part_kind"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        current = scene.get(constants.CUSTOM_PROPS["ship_part_kind"])

        for key, label in constants.SPACECRAFT_PART_KINDS.items():
            op = layout.operator(
                "space1.set_ship_part_kind",
                text=label,
                icon="CHECKMARK" if current == key else "BLANK1",
            )
            op.ship_part_kind = key


class SPACE1_MT_ship_section(bpy.types.Menu):
    """Menu for spacecraft section suggestions"""
    bl_label = "Ship Section"
    bl_idname = "SPACE1_MT_ship_section"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        part_kind = scene.get(constants.CUSTOM_PROPS["ship_part_kind"])
        current = scene.get(constants.CUSTOM_PROPS["ship_section"])

        section_info = operators.discover_ship_sections(scene, part_kind)
        section_candidates = section_info.get("sections", [])

        if not section_candidates:
            layout.label(text="No section suggestions available", icon="INFO")
            return

        for section in section_candidates:
            op = layout.operator(
                "space1.set_ship_section",
                text=section,
                icon="CHECKMARK" if current == section else "BLANK1",
            )
            op.ship_section = section

        layout.separator()
        custom_op = layout.operator(
            "space1.set_ship_section",
            text="Use current manual value",
            icon="GREASEPENCIL",
        )
        custom_op.ship_section = current or ""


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
        
        # When switching TO quick-export types, clear name/faction so the fields aren't stale
        if self.asset_type in constants.QUICK_EXPORT_TYPES:
            for key in ("name", "faction", "family", "ship_name"):
                if constants.CUSTOM_PROPS.get(key) in context.scene:
                    context.scene[constants.CUSTOM_PROPS[key]] = ""
        
        # Clear splicing-specific fields when switching away from splicing types
        if self.asset_type not in constants.SPLICING_ASSET_TYPES:
            context.scene[constants.CUSTOM_PROPS["standard"]] = ""
            context.scene[constants.CUSTOM_PROPS["role"]] = ""
        
        # Clear spacecraft-specific fields when switching away from spacecraft
        if self.asset_type != "SPACECRAFT":
            context.scene[constants.CUSTOM_PROPS["ship_part_kind"]] = ""
            context.scene[constants.CUSTOM_PROPS["ship_section"]] = ""
        # Trigger path update
        self._safe_refresh_path()
        return {"FINISHED"}


class SPACE1_OT_set_faction(bpy.types.Operator):
    """Set the asset faction"""
    bl_idname = "space1.set_faction"
    bl_label = "Set Faction"
    
    faction: bpy.props.StringProperty()

    def _safe_refresh_path(self):
        try:
            bpy.ops.space1.update_export_path()
        except RuntimeError as exc:
            logger.warning(f"Path refresh skipped: {exc}")
            self.report({"WARNING"}, "Path will update after required fields are selected.")

    def execute(self, context):
        # Write canonical key and mirror to legacy key
        context.scene[constants.CUSTOM_PROPS["faction"]] = self.faction
        context.scene[constants.CUSTOM_PROPS["family"]] = self.faction
        self._safe_refresh_path()
        return {"FINISHED"}


# Legacy alias so any code calling space1.set_family still works at Python level
SPACE1_OT_set_family = SPACE1_OT_set_faction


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


class SPACE1_OT_set_ship_part_kind(bpy.types.Operator):
    """Set the spacecraft part kind"""
    bl_idname = "space1.set_ship_part_kind"
    bl_label = "Set Export Part Kind Filter"

    ship_part_kind: bpy.props.StringProperty()

    def _safe_refresh_path(self):
        try:
            bpy.ops.space1.update_export_path()
        except RuntimeError as exc:
            logger.warning(f"Path refresh skipped: {exc}")
            self.report({"WARNING"}, "Path will update after required fields are selected.")

    def execute(self, context):
        context.scene[constants.CUSTOM_PROPS["ship_part_kind"]] = self.ship_part_kind
        self._safe_refresh_path()
        return {"FINISHED"}


class SPACE1_OT_set_ship_section(bpy.types.Operator):
    """Set spacecraft section"""
    bl_idname = "space1.set_ship_section"
    bl_label = "Set Section"

    ship_section: bpy.props.StringProperty()

    def _safe_refresh_path(self):
        try:
            bpy.ops.space1.update_export_path()
        except RuntimeError as exc:
            logger.warning(f"Path refresh skipped: {exc}")
            self.report({"WARNING"}, "Path will update after required fields are selected.")

    def execute(self, context):
        context.scene[constants.CUSTOM_PROPS["ship_section"]] = (self.ship_section or "").strip()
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
    bpy.utils.register_class(SPACE1_MT_faction)
    bpy.utils.register_class(SPACE1_MT_role)
    bpy.utils.register_class(SPACE1_MT_standard)
    bpy.utils.register_class(SPACE1_MT_ship_part_kind)
    bpy.utils.register_class(SPACE1_MT_ship_section)
    bpy.utils.register_class(SPACE1_OT_set_asset_type)
    bpy.utils.register_class(SPACE1_OT_set_faction)
    bpy.utils.register_class(SPACE1_OT_set_role)
    bpy.utils.register_class(SPACE1_OT_set_standard)
    bpy.utils.register_class(SPACE1_OT_set_ship_part_kind)
    bpy.utils.register_class(SPACE1_OT_set_ship_section)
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
    bpy.utils.unregister_class(SPACE1_OT_copy_expected_filename)
    bpy.utils.unregister_class(SPACE1_OT_set_ship_section)
    bpy.utils.unregister_class(SPACE1_OT_set_ship_part_kind)
    bpy.utils.unregister_class(SPACE1_OT_set_standard)
    bpy.utils.unregister_class(SPACE1_OT_set_role)
    bpy.utils.unregister_class(SPACE1_OT_set_faction)
    bpy.utils.unregister_class(SPACE1_OT_set_asset_type)
    bpy.utils.unregister_class(SPACE1_MT_ship_section)
    bpy.utils.unregister_class(SPACE1_MT_ship_part_kind)
    bpy.utils.unregister_class(SPACE1_MT_standard)
    bpy.utils.unregister_class(SPACE1_MT_role)
    bpy.utils.unregister_class(SPACE1_MT_faction)
    bpy.utils.unregister_class(SPACE1_MT_asset_type)
    bpy.utils.unregister_class(SPACE1_PT_export_panel)
    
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
