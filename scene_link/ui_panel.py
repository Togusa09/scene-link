"""
UI Panel for the SceneLink Blender add-on.
Provides the main interface in the 3D Viewport for artists.

Which metadata rows are shown depends on the asset type's fields in the
project config (``project_domain.asset_fields``).
"""

import bpy
from . import path_utils
from . import project_domain
from . import operators
from . import preferences
from . import logging_utils
from . import validation
from . import metadata_props

logger = logging_utils.get_logger("SceneLink")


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


def _get_limit_visible(self):
    """Read the visible-only export filter from scene custom properties."""
    return bool(metadata_props.get(self, "limit_visible", True))


def _set_limit_visible(self, value):
    """Write the visible-only export filter to scene custom properties."""
    metadata_props.set(self, "limit_visible", bool(value), mirror_legacy=True)


def draw_config_status(layout):
    """Show a warning box when the project config could not be loaded."""
    config_errors = project_domain.errors()
    if not config_errors:
        return False
    box = layout.box()
    box.alert = True
    box.label(text="Project config is invalid: export is disabled.", icon="ERROR")
    for note in project_domain.notes():
        box.label(text=note, icon="BLANK1")
    for error in config_errors[:5]:
        box.label(text=str(error), icon="BLANK1")
    if len(config_errors) > 5:
        box.label(text=f"... and {len(config_errors) - 5} more (see Preferences > Add-ons > SceneLink).", icon="BLANK1")
    return True


class SCENELINK_MT_asset_type(bpy.types.Menu):
    """Menu for asset type selection"""
    bl_label = "Asset Type"
    bl_idname = "SCENELINK_MT_asset_type"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        
        for key, label in project_domain.asset_types().items():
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
        faction_values = project_domain.values("faction")
        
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
        role_values = project_domain.values("role")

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
        standard_values = project_domain.values("standard")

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
        current_asset_type = metadata_props.get(scene, "asset_type", "GENERAL")
        part_kind_values = path_utils.get_part_kind_values_for_asset_type(current_asset_type)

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
        scene = context.scene
        metadata_props.set(scene, "asset_type", self.asset_type, mirror_legacy=True)
        fields = project_domain.asset_fields(self.asset_type)

        # Clear metadata the new asset type does not use, so it isn't stale.
        stale_keys = {
            "name": ("name", "ship_name"),
            "faction": ("faction", "family"),
            "standard": ("standard",),
            "role": ("role",),
        }
        for field, keys in stale_keys.items():
            if field in fields:
                continue
            for key in keys:
                if metadata_props.has(scene, key):
                    metadata_props.set(scene, key, "", mirror_legacy=True)

        # Clear the part kind unless the new type has that part kind.
        part_kind = metadata_props.get(scene, "ship_part_kind")
        if not project_domain.part_kind(self.asset_type, part_kind):
            metadata_props.set(scene, "ship_part_kind", "", mirror_legacy=True)
            metadata_props.set(scene, "ship_section", "", mirror_legacy=True)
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


def _scene_properties():
    """Scene RNA properties, by name. Each is backed by a metadata custom property."""
    return {
        "scenelink_limit_visible": bpy.props.BoolProperty(
            name="Limit to Visible Objects",
            description="Only export visible objects in the scene",
            default=True,
            get=_get_limit_visible,
            set=_set_limit_visible,
        ),
        "scenelink_export_path": bpy.props.StringProperty(
            name="Export Path",
            description="Manual FBX export path (can be used when Unity project detection is unavailable)",
            subtype="FILE_PATH",
            get=_get_export_path,
            set=_set_export_path,
        ),
        "scenelink_name": bpy.props.StringProperty(
            name="Name",
            description="Asset name used for typed exports (the {name} path placeholder)",
            get=_get_name,
            set=_set_name,
        ),
        "scenelink_ship_name": bpy.props.StringProperty(
            name="Ship Name",
            description="Ship identifier used for spacecraft exports",
            get=_get_ship_name,
            set=_set_ship_name,
        ),
        "scenelink_ship_section": bpy.props.StringProperty(
            name="Ship Section",
            description="Optional section name for deck or module exports",
            get=_get_ship_section,
            set=_set_ship_section,
        ),
        "scenelink_template_ship_name": bpy.props.StringProperty(
            name="Template Ship Name",
            description="Ship name used when scaffolding a new spacecraft scene",
            get=_get_template_ship_name,
            set=_set_template_ship_name,
        ),
        "scenelink_template_deck_count": bpy.props.IntProperty(
            name="Template Deck Count",
            description="Number of deck collections to scaffold",
            min=1,
            max=10,
            get=_get_template_deck_count,
            set=_set_template_deck_count,
        ),
        "scenelink_template_deck_names": bpy.props.StringProperty(
            name="Template Deck Names",
            description="Comma-separated deck names for scaffold generation",
            get=_get_template_deck_names,
            set=_set_template_deck_names,
        ),
        "scenelink_template_include_splicing_markers": bpy.props.BoolProperty(
            name="Template Include Splicing Markers",
            description="Create PlugOriginMarker and CableConnectMarker during scaffold generation",
            get=_get_template_include_splicing_markers,
            set=_set_template_include_splicing_markers,
        ),
        "scenelink_template_seed_exports": bpy.props.BoolProperty(
            name="Template Seed Exports",
            description="Create default EXP_* collections under 90_Export",
            get=_get_template_seed_exports,
            set=_set_template_seed_exports,
        ),
        "scenelink_template_create_blockout": bpy.props.BoolProperty(
            name="Template Create Blockout",
            description="Generate primitive example blockout meshes after scaffold creation",
            get=_get_template_create_blockout,
            set=_set_template_create_blockout,
        ),
    }


def register():
    """Register UI classes"""
    logger.debug("Registering UI classes...")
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
    
    # Register scene properties for UI display. All of them read and write
    # scene custom properties through metadata_props (prefixed keys).
    for name, prop in _scene_properties().items():
        setattr(bpy.types.Scene, name, prop)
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
    
    # Clean up properties
    for name in _scene_properties():
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
    logger.debug("UI classes unregistered")
