"""
Bulk Export Panel for SceneLink Publisher
Provides a table-based UI for exporting multiple components at once.
"""

import re
import bpy
from bpy.props import BoolProperty, StringProperty, CollectionProperty, PointerProperty, IntProperty, EnumProperty
from bpy.types import PropertyGroup, Operator, Panel, UIList
from . import logging_utils
logger = logging_utils.get_logger("Space1")
from . import constants
from . import connector_manifest_io
from . import metadata_props


SUPPORTED_BULK_ASSET_TYPES = {"SPACECRAFT", "SPLICING_CONNECTOR"}


def _resolve_scene_name(scene):
    """Return canonical asset name with legacy fallback."""
    return (
        metadata_props.get(scene, "name", "")
        or metadata_props.get(scene, "ship_name", "")
        or ""
    )


def _resolve_scene_faction(scene):
    """Return canonical faction with legacy fallback."""
    return (
        metadata_props.get(scene, "faction", "")
        or metadata_props.get(scene, "family", "")
        or ""
    )


def _resolve_scene_role(scene):
    """Return role metadata from scene custom properties."""
    return (metadata_props.get(scene, "role", "") or "").strip()


def _resolve_effective_role(scene, asset_type: str = None, log_missing: bool = False) -> str:
    """Resolve role for path generation; provide connector-safe fallback when missing."""
    role = _resolve_scene_role(scene)
    if role:
        return role

    resolved_asset_type = (asset_type or metadata_props.get(scene, "asset_type", "GENERAL") or "GENERAL").strip().upper()
    if resolved_asset_type != "SPLICING_CONNECTOR":
        return ""

    role_values = {}
    try:
        from . import path_utils
        role_values = path_utils.get_role_values_for_asset_type(resolved_asset_type)
    except Exception:
        role_values = {}

    fallback_role = "CORE" if "CORE" in role_values else next(iter(role_values.keys()), "")
    if fallback_role and log_missing:
        logger.warning(
            "[BulkExport] Role metadata is empty for SPLICING_CONNECTOR; "
            f"using fallback role '{fallback_role}' for path generation."
        )
    return fallback_role


def _resolve_scene_standard(scene):
    """Return standard metadata from scene custom properties."""
    return (metadata_props.get(scene, "standard", "") or "").strip()


def _get_scaffold_visible(scene):
    return bool(metadata_props.get(scene, "show_bulk_scaffolding", True))


def _set_scaffold_visible(scene, value):
    metadata_props.set(scene, "show_bulk_scaffolding", bool(value))


def _resolve_spacecraft_faction(scene, fallback_paths=None):
    """Resolve faction for spacecraft exports with robust fallback behavior.

    Resolution order:
    1) Scene canonical/legacy faction metadata
    2) Parse existing export paths for /Spacecraft/<Faction>/...
    3) Default to LEGACY (keeps preview/path generation usable in older scenes)
    """
    faction = (_resolve_scene_faction(scene) or "").strip()
    if faction:
        return faction

    paths = []
    if fallback_paths:
        paths.extend([p for p in fallback_paths if p])

    scene_export_path = (metadata_props.get(scene, "export_path", "") or "").strip()
    if scene_export_path:
        paths.append(scene_export_path)

    pattern = re.compile(r"/Assets/_Game/Spacecraft/(?P<faction>[^/]+)/[^/]+/", re.IGNORECASE)
    for raw_path in paths:
        normalized = str(raw_path).replace("\\", "/")
        match = pattern.search(normalized)
        if match and match.group("faction"):
            return match.group("faction")

    logger.debug("[BulkExport] No faction metadata found; defaulting faction to 'LEGACY' for spacecraft path preview.")
    return "LEGACY"


def _part_kind_requires_section(asset_type: str, part_kind: str) -> bool:
    """Return True when the schema marks this part kind as requiring a named section."""
    from . import path_utils as _pu
    entry = _pu.get_part_kind_schema(asset_type, part_kind)
    return bool(entry and entry.get("requires_section", False))


def _derive_ship_section(item_name, export_part_kind, asset_type="SPACECRAFT"):
    """Derive section token for DECK/MODULE-style exports from collection name."""
    ship_section = None
    part_kind_upper = (export_part_kind or "").upper()
    if not _part_kind_requires_section(asset_type, part_kind_upper):
        return None

    try:
        from .operators import _extract_section_from_export_collection_name
        ship_section = _extract_section_from_export_collection_name(item_name, part_kind_upper)
    except Exception:
        ship_section = None

    # Fallback: handle generic EXP_* names (e.g., EXP_01_Cabin, EXP_Airlock_Main)
    if not ship_section and (item_name or "").upper().startswith("EXP_"):
        section_candidate = item_name[4:]
        try:
            from . import operators
            token = operators._strip_blender_numeric_suffix(operators._sanitize_collection_token(section_candidate))
        except Exception:
            token = section_candidate
        ship_section = token or None

    return ship_section


def _export_collection_to_fbx(
    context,
    collection,
    filepath,
    use_visible=False,
    asset_type=None,
    faction=None,
    role=None,
    standard=None,
    connector_id=None,
    head_name=None,
    pin_source_collection=None,
    mirror_pin_x=False,
):
    """Export one collection subtree to FBX using temporary selected-object export."""
    from . import operators

    if collection is None:
        return False, "Target collection not found"

    export_objects = operators._collect_collection_objects(
        context,
        collection,
        include_hidden=not bool(use_visible),
    )
    if not export_objects:
        return False, f"No exportable objects in collection '{collection.name}'"

    fbx_settings = constants.FBX_EXPORT_SETTINGS.copy()
    fbx_settings["filepath"] = filepath

    try:
        valid_props = {prop.identifier for prop in bpy.ops.export_scene.fbx.get_rna_type().properties}
    except Exception:
        valid_props = set(fbx_settings.keys())

    if "use_selected" in valid_props:
        fbx_settings["use_selected"] = True
    if "use_active_collection" in valid_props:
        fbx_settings["use_active_collection"] = False
    if "use_visible" in valid_props:
        fbx_settings["use_visible"] = bool(use_visible)

    fbx_settings = {k: v for k, v in fbx_settings.items() if k in valid_props}
    fbx_settings["filepath"] = filepath

    selection_state = operators._capture_selection_state(context)
    try:
        selected_count = operators._select_export_objects(context, export_objects)
        if selected_count <= 0:
            return False, "Could not select export objects"
        bpy.ops.export_scene.fbx(**fbx_settings)

        if asset_type in {"PLUG", "SOCKET", "SPLICING_CONNECTOR"}:
            try:
                manifest_source_collection = pin_source_collection or collection
                manifest_source_objects = None if pin_source_collection is not None else export_objects
                manifest_info = connector_manifest_io.write_connector_sidecars(
                    asset_type=asset_type,
                    export_path=filepath,
                    faction=faction or "",
                    role=role or "",
                    standard=standard or "",
                    connector_id=connector_id or collection.name,
                    head_name=head_name or connector_id or collection.name,
                    source_collection=manifest_source_collection,
                    source_objects=manifest_source_objects,
                    mirror_pin_x=bool(mirror_pin_x),
                )
                logger.info(
                    f"[BulkExport] Wrote connector sidecars: {manifest_info['manifest_path']} and {manifest_info['svg_path']}"
                )
            except Exception as exc:
                logger.warning(f"[BulkExport] Connector sidecar generation failed for '{collection.name}': {exc}")

        return True, ""
    except RuntimeError as exc:
        return False, str(exc)
    finally:
        operators._restore_selection_state(context, selection_state)

# Unified set of bulk export part kind choices: spacecraft + connector kinds.
_BULK_PART_KIND_ITEMS = [
    # Spacecraft
    ("HULL",    "Hull",    ""),
    ("DECK",    "Deck",    ""),
    ("MODULE",  "Module",  ""),
    ("BLOCKOUT","Blockout",""),
    # Connector
    ("PLUG",    "Plug",    ""),
    ("SOCKET",  "Socket",  ""),
    # Generic
    ("OTHER",   "Other",   ""),
]

# Data model for a single exportable item
class SPACE1_BulkExportItem(PropertyGroup):
    include: BoolProperty(name="Include", default=True)
    name: StringProperty(name="Name")
    # Shared part kind for both spacecraft and connector export items.
    export_part_kind: EnumProperty(
        name="Export Part Kind",
        items=_BULK_PART_KIND_ITEMS,
        default="OTHER",
    )
    export_path: StringProperty(name="Export Path")
    plug_collection: StringProperty(name="Plug Collection", default="")
    socket_collection: StringProperty(name="Socket Collection", default="")
    # Add more per-item settings as needed

# Operator to edit per-item settings (placeholder)
class SPACE1_OT_edit_bulk_export_item(Operator):
    bl_idname = "space1.edit_bulk_export_item"
    bl_label = "Edit Export Settings"
    index: bpy.props.IntProperty()

    def invoke(self, context, event):
        # Compute and prefill export_path if possible so the dialog shows it
        try:
            scene = context.scene
            bulk = scene.space1_bulk_export
            current_asset_type = (metadata_props.get(scene, "asset_type", "GENERAL") or "GENERAL").strip().upper()
            if 0 <= self.index < len(bulk.items):
                item = bulk.items[self.index]
                if not item.export_path:
                    from . import path_utils, operators, preferences
                    # Resolve unity root using preferences helper
                    unity_root = preferences.get_unity_project_path(context)
                    asset_name = _resolve_scene_name(scene)
                    faction = (_resolve_scene_faction(scene) or _resolve_spacecraft_faction(scene, fallback_paths=[item.export_path])).strip()
                    role = _resolve_effective_role(scene, current_asset_type, log_missing=True)
                    standard = _resolve_scene_standard(scene)
                    ship_section = _derive_ship_section(item.name, item.export_part_kind, current_asset_type)
                    try:
                        expected_filename = path_utils.generate_bulk_expected_filename(
                            current_asset_type,
                            item.export_part_kind,
                            faction=faction,
                            name=asset_name,
                            role=role,
                            standard=standard,
                            section=ship_section,
                        )
                    except Exception:
                        expected_filename = None

                try:
                    token = operators._strip_blender_numeric_suffix(operators._sanitize_collection_token(item.name))
                except Exception:
                    token = item.name
                filename = expected_filename or token or item.name

                export_path, is_valid = path_utils.generate_bulk_export_path(
                    current_asset_type,
                    item.export_part_kind,
                    faction=faction,
                    name=asset_name,
                    role=role,
                    standard=standard,
                    section=ship_section,
                    unity_project_root=unity_root,
                    filename=filename,
                )
                if is_valid:
                    item.export_path = export_path
        except Exception:
            # Don't block the dialog on errors
            pass

        return context.window_manager.invoke_props_dialog(self, width=420)

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        bulk = scene.space1_bulk_export
        if self.index < 0 or self.index >= len(bulk.items):
            layout.label(text="Invalid item")
            return
        item = bulk.items[self.index]
        layout.prop(item, "name")
        # Show per-item EnumProperty as a dropdown
        layout.prop(item, "export_part_kind")
        # Show export path; allow manual edit if auto-generation didn't produce one
        layout.prop(item, "export_path")

    def execute(self, context):
        # Item is edited in-place (EnumProperty bound to the item), so nothing else to persist
        self.report({'INFO'}, f"Saved settings for item {self.index}")
        return {'FINISHED'}

# Main panel for bulk export
class SPACE1_PT_bulk_export_panel(Panel):
    bl_label = "SceneLink Bulk Export"
    bl_idname = "SPACE1_PT_bulk_export_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "SceneLink"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        bulk_export = scene.space1_bulk_export
        current_asset_type = (metadata_props.get(scene, "asset_type", "GENERAL") or "GENERAL").strip().upper()
        is_spacecraft = current_asset_type == "SPACECRAFT"
        is_connector = current_asset_type == "SPLICING_CONNECTOR"
        is_supported_bulk_type = current_asset_type in SUPPORTED_BULK_ASSET_TYPES

        layout.label(text="Bulk Export Components", icon="EXPORT")

        # Asset type selector is shared with the single export panel metadata.
        row = layout.row()
        row.label(text="Asset Type")
        row.menu("SPACE1_MT_asset_type", text=constants.ASSET_TYPES.get(current_asset_type, "Select..."))

        if not is_supported_bulk_type:
            info = layout.box()
            info.label(text="Bulk export currently supports Spacecraft and Splicing Connector.", icon="INFO")
            info.label(text="Set Asset Type to a supported value to enable list refresh/export actions.", icon="BLANK1")

        # Expose ship name here for bulk spacecraft exports
        try:
            from . import path_utils
            row = layout.row(align=True)
            row.prop(scene, "space1_name", text="Name")

            row = layout.row(align=True)
            row.label(text="Faction")
            faction_values = path_utils.get_faction_values_for_asset_type(current_asset_type)
            row.menu(
                "SPACE1_MT_faction",
                text=faction_values.get(_resolve_scene_faction(scene), "Select Faction..."),
            )

            if is_connector:
                role_values = path_utils.get_role_values_for_asset_type(current_asset_type)
                row = layout.row(align=True)
                row.label(text="Role")
                row.menu(
                    "SPACE1_MT_role",
                    text=role_values.get(_resolve_scene_role(scene), "Select Role..."),
                )
        except Exception:
            # If the main UI hasn't registered the prop, ignore silently
            pass
        # Diagnostics: show resolved Unity project root and quick auto-detect
        try:
            from . import preferences
            unity_root = preferences.get_unity_project_path(context) or ""
        except Exception:
            unity_root = ""

        diag_row = layout.row(align=True)
        if unity_root:
            diag_row.label(text=f"Unity Root: {unity_root}")
        else:
            diag_row.label(text="Unity Root: (not configured)")
        diag_row.operator("space1.detect_unity_project", text="Auto-Detect", icon="FILE_REFRESH")

        scaffold = layout.box()
        scaffold_header = scaffold.row(align=True)
        scaffold_header.prop(
            scene,
            "scenelink_show_bulk_scaffolding",
            text="",
            icon="DISCLOSURE_TRI_DOWN" if _get_scaffold_visible(scene) else "DISCLOSURE_TRI_RIGHT",
            emboss=False,
        )
        scaffold_header.label(text="Scaffolding", icon="OUTLINER_COLLECTION")

        if _get_scaffold_visible(scene):
            if is_spacecraft:
                row = scaffold.row()
                row.label(text=f"Uses Name: { _resolve_scene_name(scene) or 'Unnamed' }", icon="INFO")

                row = scaffold.row()
                row.prop(scene, "space1_template_deck_count", text="Deck Count")

                row = scaffold.row()
                row.prop(scene, "space1_template_deck_names", text="Deck Names")

                row = scaffold.row()
                row.prop(scene, "space1_template_include_splicing_markers", text="Include Splicing Markers")

                row = scaffold.row()
                row.prop(scene, "space1_template_seed_exports", text="Seed Export Collections")

                row = scaffold.row()
                row.prop(scene, "space1_template_create_blockout", text="Create Example Blockout")

                op = scaffold.operator(
                    "space1.create_spacecraft_template",
                    text="Create Spacecraft Template",
                    icon="OUTLINER_COLLECTION",
                )
                op.ship_name = _resolve_scene_name(scene)
                op.deck_count = scene.space1_template_deck_count
                op.deck_names_csv = scene.space1_template_deck_names
                op.include_splicing_markers = scene.space1_template_include_splicing_markers
                op.seed_exports = scene.space1_template_seed_exports
                op.create_blockout_example = scene.space1_template_create_blockout
            elif is_connector:
                row = scaffold.row()
                row.prop(scene, "scenelink_connector_template_pin_count", text="Pins Per Side")

                scaffold.label(text="Creates 00_Reference plus Plug/Socket with Interior and Exterior collections.", icon="INFO")
                scaffold.label(text="Pins are defined in 00_Reference and mirrored into Plug/Socket exterior collections.", icon="BLANK1")
                scaffold.label(text="Each connector scaffold exports one plug FBX and one socket FBX.", icon="BLANK1")

                op = scaffold.operator(
                    "space1.create_connector_template",
                    text="Create Connector Template",
                    icon="OUTLINER_COLLECTION",
                )
                op.pin_count = scene.scenelink_connector_template_pin_count
            else:
                scaffold.enabled = False
                scaffold.label(text="Scaffolding is available for Spacecraft and Splicing Connector.", icon="INFO")

        row = layout.row()
        row.enabled = is_supported_bulk_type
        row.operator("space1.refresh_bulk_export_list", text="Refresh List", icon="FILE_REFRESH")

        box = layout.box()
        box.enabled = is_supported_bulk_type
        # Header to match columns drawn by the UIList
        header = box.row(align=True)
        header.label(text="Include")
        header.label(text="Name")
        header.label(text="Export Part Kind")
        header.label(text="Export Path")
        header.label(text="Settings")

        row = box.row()
        row.template_list(
            "SPACE1_UL_bulk_export_items",
            "bulk_export_items",
            scene.space1_bulk_export,
            "items",
            scene.space1_bulk_export,
            "index",
            rows=6,
        )

        # Bulk action buttons
        sel_row = layout.row(align=True)
        sel_row.enabled = is_supported_bulk_type
        sel_row.prop(bulk_export, "filter_by_visible", text="Filter Export Set by Visible")

        action_row = layout.row(align=True)
        action_row.enabled = is_supported_bulk_type
        action_row.operator("space1.perform_bulk_export", text="Export All Included", icon="EXPORT")

# Property group to hold the collection of export items
class SPACE1_BulkExportCollection(PropertyGroup):
    items: CollectionProperty(type=SPACE1_BulkExportItem)
    index: IntProperty(name="index", default=0)
    filter_by_visible: BoolProperty(
        name="Filter Export Set by Visible",
        description="Only include objects visible in the viewport when exporting each component",
        default=False,
    )


class SPACE1_UL_bulk_export_items(UIList):
    """UIList for aligned display of bulk export items"""

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        # data is the collection owner (SPACE1_BulkExportCollection)
        # item is SPACE1_BulkExportItem
        if self.layout_type in {'DEFAULT', 'COMPACT'}:
            # Use split to allocate column widths reliably: include | name | part kind | path | settings
            split = layout.split(factor=0.06)
            col_include = split.column(align=True)
            col_include.prop(item, "include", text="")

            split2 = split.split(factor=0.28)
            col_name = split2.column()
            col_name.alignment = 'LEFT'
            col_name.label(text=item.name)

            split3 = split2.split(factor=0.14)
            col_kind = split3.column()
            from . import path_utils
            current_asset_type = (metadata_props.get(context.scene, "asset_type", "GENERAL") or "GENERAL").strip().upper()
            col_kind.label(text=path_utils.get_part_kind_label(current_asset_type, item.export_part_kind))

            split4 = split3.split(factor=0.55)
            col_path = split4.column()
            # Show export path if available; otherwise compute a best-effort preview
            display_path = item.export_path or ""
            if not display_path:
                try:
                    from . import path_utils, operators, preferences
                    scene = context.scene
                    current_asset_type = (metadata_props.get(scene, "asset_type", "GENERAL") or "GENERAL").strip().upper()
                    unity_root = preferences.get_unity_project_path(context) or ""
                    effective_role = _resolve_effective_role(scene, current_asset_type, log_missing=False)

                    ship_section = _derive_ship_section(item.name, item.export_part_kind, current_asset_type)
                    logger.debug(f"[BulkExport] ship_section for '{item.name}' ({item.export_part_kind}): '{ship_section}'")

                    faction = _resolve_scene_faction(scene) or _resolve_spacecraft_faction(scene, fallback_paths=[item.export_path])
                    try:
                        expected_filename = path_utils.generate_bulk_expected_filename(
                            current_asset_type,
                            item.export_part_kind,
                            faction=faction,
                            name=_resolve_scene_name(scene),
                            role=effective_role,
                            standard=_resolve_scene_standard(scene),
                            section=ship_section,
                        )
                    except Exception as exc:
                        logger.debug(f"[BulkExport] Preview expected_filename failed for '{item.name}': {exc}")
                        expected_filename = None

                    try:
                        token = operators._strip_blender_numeric_suffix(operators._sanitize_collection_token(item.name))
                    except Exception:
                        token = item.name

                    filename = expected_filename or token or item.name
                    preview, is_valid = path_utils.generate_bulk_export_path(
                        current_asset_type,
                        item.export_part_kind,
                        faction=faction,
                        name=_resolve_scene_name(scene),
                        role=effective_role,
                        standard=_resolve_scene_standard(scene),
                        section=ship_section,
                        unity_project_root=unity_root,
                        filename=filename,
                    )
                    logger.debug(f"[BulkExport] Path preview: name='{item.name}', part_kind='{item.export_part_kind}', path='{preview}', valid={is_valid}")
                    display_path = preview or ""
                except Exception as exc:
                    display_path = ""
                    logger.debug(f"[BulkExport] Preview generation failed for '{item.name}': {exc}")

            col_path.alignment = 'LEFT'
            col_path.label(text=display_path)

            col_ops = split4.column(align=True)
            op = col_ops.operator("space1.edit_bulk_export_item", text="Edit")
            op.index = index
        elif self.layout_type in {'GRID'}:
            layout.alignment = 'CENTER'
            layout.label(text=item.name)

# Operator to refresh the exportable items list (placeholder logic)
class SPACE1_OT_refresh_bulk_export_list(Operator):
    bl_idname = "space1.refresh_bulk_export_list"
    bl_label = "Refresh Bulk Export List"
    def execute(self, context):
        import bpy
        from . import operators, constants, path_utils, preferences

        scene = context.scene
        current_asset_type = (metadata_props.get(scene, "asset_type", "GENERAL") or "GENERAL").strip().upper()
        logger.info(f"[BulkExport] Refresh list start: asset_type='{current_asset_type}'")
        if current_asset_type not in SUPPORTED_BULK_ASSET_TYPES:
            self.report({'WARNING'}, "Bulk list refresh is available only for Spacecraft or Splicing Connector.")
            logger.warning(
                f"[BulkExport] Refresh aborted: unsupported asset type '{current_asset_type}'. "
                f"Supported: {sorted(SUPPORTED_BULK_ASSET_TYPES)}"
            )
            return {'CANCELLED'}

        bulk_export = scene.space1_bulk_export
        bulk_export.items.clear()

        # Find the 90_Export collection (main export root)
        export_root = None
        if hasattr(scene, "collection"):
            export_root = operators._find_collection_recursive(scene.collection, "90_Export")
        if not export_root:
            self.report({'WARNING'}, "No 90_Export collection found in scene.")
            logger.warning("[BulkExport] Refresh aborted: collection '90_Export' was not found in the scene hierarchy.")
            return {'CANCELLED'}

        # ----------------------------------------------------------------
        # Schema-driven list refresh: walk each part kind in the schema,
        # find the declared collection, and register one bulk item per kind.
        # ----------------------------------------------------------------
        bulk_schema_registry = getattr(constants, "BULK_ASSET_SCHEMAS", None)
        schema_source = "BULK_ASSET_SCHEMAS"
        if isinstance(bulk_schema_registry, dict) and not bulk_schema_registry:
            logger.warning("[BulkExport] BULK_ASSET_SCHEMAS is present but empty; trying ASSET_SCHEMAS fallback.")

        if not isinstance(bulk_schema_registry, dict) or not bulk_schema_registry:
            fallback_registry = getattr(constants, "ASSET_SCHEMAS", None)
            if isinstance(fallback_registry, dict) and fallback_registry:
                bulk_schema_registry = fallback_registry
                schema_source = "ASSET_SCHEMAS"
            elif not isinstance(bulk_schema_registry, dict):
                bulk_schema_registry = fallback_registry
                schema_source = "ASSET_SCHEMAS"

        if not isinstance(bulk_schema_registry, dict) or not bulk_schema_registry:
            logger.warning(
                "[BulkExport] No schema registry found in constants "
                "(expected BULK_ASSET_SCHEMAS or ASSET_SCHEMAS)."
            )
            self.report({'WARNING'}, "Schema registry missing from constants; cannot refresh bulk list.")
            return {'CANCELLED'}

        asset_type_registry = path_utils.get_bulk_asset_type_registry() if schema_source == "BULK_ASSET_SCHEMAS" else bulk_schema_registry

        logger.debug(
            f"[BulkExport] Schema registry source: {schema_source}; "
            f"available_asset_types={list(asset_type_registry.keys())}"
        )

        asset_schema = asset_type_registry.get(current_asset_type)
        if asset_schema:
            unity_root = preferences.get_unity_project_path(context)
            faction = (_resolve_scene_faction(scene) or "").strip()
            role = _resolve_effective_role(scene, current_asset_type, log_missing=True)
            standard = _resolve_scene_standard(scene)
            asset_name = _resolve_scene_name(scene)

            schema_part_kinds = list(asset_schema.get("part_kinds", {}).keys())
            logger.info(
                "[BulkExport] Schema refresh context: "
                f"asset_type='{current_asset_type}', unity_root='{unity_root}', "
                f"asset_name='{asset_name}', faction='{faction}', role='{role}', standard='{standard}', "
                f"part_kinds={schema_part_kinds}"
            )

            count = 0
            for part_kind_key, kind_entry in asset_schema.get("part_kinds", {}).items():
                col_path = (kind_entry.get("collection_path") or "").strip()
                requires_section = bool(kind_entry.get("requires_section", False))
                export_children = bool(kind_entry.get("export_children", False))

                logger.debug(
                    "[BulkExport] Processing schema part kind: "
                    f"part_kind='{part_kind_key}', collection_path='{col_path}', "
                    f"requires_section={requires_section}, export_children={export_children}"
                )

                if not col_path:
                    logger.warning(f"[BulkExport] Skipping part kind '{part_kind_key}': empty collection_path in schema.")
                    continue

                # Walk the declared collection hierarchy from the scene root.
                segments = [s for s in col_path.split("/") if s]
                logger.debug(f"[BulkExport] Collection walk segments for '{part_kind_key}': {segments}")
                target_col = operators._find_collection_recursive(scene.collection, segments[0]) if segments else None
                if segments and target_col is None:
                    logger.debug(
                        f"[BulkExport] Root segment '{segments[0]}' not found for part kind '{part_kind_key}'."
                    )
                for seg in segments[1:]:
                    if target_col is None:
                        break
                    parent_name = target_col.name
                    target_col = operators._find_collection_recursive(target_col, seg)
                    logger.debug(
                        "[BulkExport] Segment walk: "
                        f"part_kind='{part_kind_key}', parent='{parent_name}', segment='{seg}', "
                        f"resolved='{getattr(target_col, 'name', None)}'"
                    )

                if target_col is None:
                    logger.debug(f"[BulkExport] Schema part kind '{part_kind_key}': collection '{col_path}' not found in scene; skipping.")
                    continue

                logger.debug(
                    f"[BulkExport] Resolved target collection for '{part_kind_key}': '{target_col.name}'"
                )

                # Determine which collections become export items.
                # export_children=True  -> each child of the located collection is one item (spacecraft pattern).
                # export_children=False -> the located collection itself is the item (connector pattern).
                if export_children:
                    export_cols = list(target_col.children)
                    logger.debug(
                        "[BulkExport] Export children resolved: "
                        f"part_kind='{part_kind_key}', target='{target_col.name}', "
                        f"child_count={len(export_cols)}, children={[c.name for c in export_cols]}"
                    )
                    if not export_cols:
                        logger.debug(f"[BulkExport] Schema part kind '{part_kind_key}': collection '{target_col.name}' has no children; skipping.")
                        continue
                else:
                    export_cols = [target_col]
                    logger.debug(
                        "[BulkExport] Export target resolved as single collection: "
                        f"part_kind='{part_kind_key}', target='{target_col.name}'"
                    )

                for export_col in export_cols:
                    item = bulk_export.items.add()
                    item.name = export_col.name
                    item.export_part_kind = part_kind_key

                    ship_section = _derive_ship_section(export_col.name, part_kind_key, current_asset_type) if requires_section else None
                    if requires_section and not ship_section:
                        logger.debug(
                            "[BulkExport] Section derivation produced empty value: "
                            f"part_kind='{part_kind_key}', collection='{export_col.name}'"
                        )

                    try:
                        expected_filename = path_utils.generate_bulk_expected_filename(
                            current_asset_type,
                            part_kind_key,
                            faction=faction,
                            name=asset_name,
                            role=role,
                            standard=standard,
                            section=ship_section,
                        )
                    except Exception as exc:
                        logger.debug(f"[BulkExport] (Refresh) get_expected_filename failed for '{part_kind_key}/{export_col.name}': {exc}")
                        expected_filename = None

                    filename = expected_filename or export_col.name
                    export_path, is_valid = path_utils.generate_bulk_export_path(
                        current_asset_type,
                        part_kind_key,
                        faction=faction,
                        name=asset_name,
                        role=role,
                        standard=standard,
                        section=ship_section,
                        unity_project_root=unity_root,
                        filename=filename,
                    )
                    item.export_path = export_path if is_valid else ""
                    logger.debug(
                        "[BulkExport] (Refresh) Registered item: "
                        f"part_kind='{part_kind_key}', collection='{export_col.name}', section='{ship_section}', "
                        f"filename='{filename}', is_valid_path={is_valid}, export_path='{item.export_path}'"
                    )
                    count += 1

            if count == 0:
                logger.warning(
                    f"[BulkExport] Refresh completed with 0 items for asset_type='{current_asset_type}'. "
                    f"Schema part kinds attempted: {schema_part_kinds}"
                )
                self.report({'WARNING'}, f"No schema-defined export collections found under 90_Export for {current_asset_type}.")
                return {'CANCELLED'}

            logger.info(f"[BulkExport] Refresh completed successfully with {count} items for asset_type='{current_asset_type}'.")
            self.report({'INFO'}, f"Bulk export list refreshed: {count} part kind(s) found.")
            return {'FINISHED'}

        # ----------------------------------------------------------------
        # Fallback: legacy leaf-collection walk for asset types not yet in schema.
        # ----------------------------------------------------------------
        def add_legacy_collection_item(col):
            item = bulk_export.items.add()
            item.name = col.name
            item.export_part_kind = "OTHER"

        def gather_leaves(parent):
            for child in parent.children:
                if not child.children:
                    yield child
                else:
                    name_upper = (child.name or "").upper()
                    if name_upper in {"EXP_DECK", "EXP_MODULE", "EXP_HULL"}:
                        yield from child.children
                    else:
                        yield from gather_leaves(child)

        count = 0
        for col in gather_leaves(export_root):
            add_legacy_collection_item(col)
            count += 1

        self.report({'INFO'}, f"Bulk export list refreshed: {count} components found (legacy walk).")
        return {'FINISHED'}

# Operator to perform the bulk export (placeholder logic)
class SPACE1_OT_perform_bulk_export(Operator):
    bl_idname = "space1.perform_bulk_export"
    bl_label = "Perform Bulk Export"
    def execute(self, context):
        import bpy
        from . import operators, constants, path_utils, preferences

        scene = context.scene
        current_asset_type = (metadata_props.get(scene, "asset_type", "GENERAL") or "GENERAL").strip().upper()
        if current_asset_type not in SUPPORTED_BULK_ASSET_TYPES:
            self.report({'WARNING'}, "Bulk export is available only for Spacecraft or Splicing Connector.")
            return {'CANCELLED'}

        bulk_export = scene.space1_bulk_export
        included = [item for item in bulk_export.items if item.include]

        if not included:
            self.report({'WARNING'}, "No items selected for export.")
            return {'CANCELLED'}

        if current_asset_type == "SPLICING_CONNECTOR":
            export_root = operators._find_collection_recursive(scene.collection, "90_Export")
            if export_root is None:
                self.report({'ERROR'}, "Collection 90_Export not found in scene.")
                return {'CANCELLED'}

            unity_root = preferences.get_unity_project_path(context)
            faction = (_resolve_scene_faction(scene) or "").strip()
            role = _resolve_scene_role(scene)
            standard = _resolve_scene_standard(scene)
            name = _resolve_scene_name(scene)

            if not faction or not role:
                self.report({'ERROR'}, "Connector export requires Faction and Role metadata.")
                return {'CANCELLED'}

            original_asset_type = metadata_props.get(scene, "asset_type", "")
            original_export_path = metadata_props.get(scene, "export_path", "")

            exported = 0
            failed = 0
            warnings = 0

            top_reference = operators._find_collection_recursive(scene.collection, "00_Reference")

            def _resolve_pin_definition_collection(connector_key: str | None):
                if top_reference is None:
                    return None
                if connector_key:
                    connector_reference = operators._find_collection_recursive(top_reference, connector_key)
                    if connector_reference is not None:
                        pin_defs = operators._find_collection_recursive(connector_reference, "Pin_Definitions")
                        if pin_defs is not None:
                            return pin_defs
                return operators._find_collection_recursive(top_reference, "Pin_Definitions")

            connector_key = (name or "").strip() or None

            def _export_connector_pass(*, target_collection, export_asset_type, connector_id, pin_source_collection, mirror_pin_x):
                nonlocal exported, failed

                expected_head_name = path_utils.generate_bulk_expected_filename(
                    "SPLICING_CONNECTOR",
                    export_asset_type,
                    faction=faction,
                    role=role,
                    standard=standard,
                    name=name,
                )

                part_export_path, is_valid = path_utils.generate_bulk_export_path(
                    "SPLICING_CONNECTOR",
                    export_asset_type,
                    faction=faction,
                    role=role,
                    standard=standard,
                    name=name,
                    unity_project_root=unity_root,
                    filename=expected_head_name,
                )
                if not is_valid:
                    self.report({'WARNING'}, f"Skipping '{connector_id}' {export_asset_type}: could not generate export path")
                    failed += 1
                    return

                metadata_props.set(scene, "asset_type", export_asset_type, mirror_legacy=True)
                metadata_props.set(scene, "export_path", part_export_path, mirror_legacy=True)
                ok, err = _export_collection_to_fbx(
                    context,
                    target_collection,
                    part_export_path,
                    use_visible=bulk_export.filter_by_visible,
                    asset_type=export_asset_type,
                    faction=faction,
                    role=role,
                    standard=standard,
                    connector_id=connector_id,
                    head_name=expected_head_name,
                    pin_source_collection=pin_source_collection,
                    mirror_pin_x=mirror_pin_x,
                )
                if ok:
                    exported += 1
                else:
                    self.report({'WARNING'}, f"Failed '{connector_id}' {export_asset_type}: {err}")
                    failed += 1

            try:
                for item in included:
                    item_name_upper = (item.name or "").strip().upper()

                    if item_name_upper == "EXP_PLUG":
                        plug_collection = operators._find_collection_recursive(export_root, "EXP_Plug")
                        if plug_collection is None:
                            self.report({'WARNING'}, "Skipping 'EXP_Plug': collection not found")
                            failed += 1
                            continue
                        _export_connector_pass(
                            target_collection=plug_collection,
                            export_asset_type="PLUG",
                            connector_id=connector_key or item.name,
                            pin_source_collection=_resolve_pin_definition_collection(connector_key),
                            mirror_pin_x=False,
                        )
                        continue

                    if item_name_upper == "EXP_SOCKET":
                        socket_collection = operators._find_collection_recursive(export_root, "EXP_Socket")
                        if socket_collection is None:
                            self.report({'WARNING'}, "Skipping 'EXP_Socket': collection not found")
                            failed += 1
                            continue
                        _export_connector_pass(
                            target_collection=socket_collection,
                            export_asset_type="SOCKET",
                            connector_id=connector_key or item.name,
                            pin_source_collection=_resolve_pin_definition_collection(connector_key),
                            mirror_pin_x=True,
                        )
                        continue

                    # Backward compatibility: legacy per-connector unit containing EXP_Plug and EXP_Socket.
                    unit_collection = operators._find_collection_recursive(export_root, item.name)
                    if unit_collection is None:
                        self.report({'WARNING'}, f"Skipping '{item.name}': connector unit collection not found")
                        failed += 1
                        continue

                    pin_definition_collection = _resolve_pin_definition_collection(item.name)

                    plug_collection = operators._find_collection_recursive(unit_collection, "EXP_Plug") or unit_collection
                    _export_connector_pass(
                        target_collection=plug_collection,
                        export_asset_type="PLUG",
                        connector_id=item.name,
                        pin_source_collection=pin_definition_collection,
                        mirror_pin_x=False,
                    )

                    socket_collection = operators._find_collection_recursive(unit_collection, "EXP_Socket") or unit_collection
                    _export_connector_pass(
                        target_collection=socket_collection,
                        export_asset_type="SOCKET",
                        connector_id=item.name,
                        pin_source_collection=pin_definition_collection,
                        mirror_pin_x=True,
                    )
            finally:
                metadata_props.set(scene, "asset_type", original_asset_type, mirror_legacy=True)
                metadata_props.set(scene, "export_path", original_export_path, mirror_legacy=True)

            self.report({'INFO'}, f"Connector bulk export complete: {exported} pass(es) succeeded, {failed} failed, {warnings} warnings.")
            return {'FINISHED'}

        orig_part_kind = metadata_props.get(scene, "ship_part_kind", None)
        orig_export_path = metadata_props.get(scene, "export_path", "")
        orig_section = metadata_props.get(scene, "ship_section", None)
        exported = 0
        failed = 0

        for item in included:
            # Prepare scene metadata expected by the single-item exporter
            # Preserve scene ship_name (per-scene) and set part kind per-item
            metadata_props.set(scene, "ship_part_kind", item.export_part_kind or "", mirror_legacy=True)
            # Ensure ship_section matches the item being exported so _resolve_export_collection
            # looks for the correct EXP_*/<section> when part kind is DECK or MODULE.
            try:
                token = operators._strip_blender_numeric_suffix(operators._sanitize_collection_token(item.name))
            except Exception:
                token = item.name
            if item.export_part_kind and item.export_part_kind.upper() in {"DECK", "MODULE"}:
                ship_section = _derive_ship_section(item.name, item.export_part_kind, current_asset_type)
                metadata_props.set(scene, "ship_section", ship_section or "", mirror_legacy=True)
            else:
                # Clear section for non-spacecraft or non-sectioned assets to avoid incorrect lookups
                if metadata_props.has(scene, "ship_section"):
                    metadata_props.delete(scene, "ship_section")

            # Determine export_path to hand off to the exporter
            export_path = item.export_path or ""
            if not export_path:
                try:
                    from . import preferences
                    unity_root = preferences.get_unity_project_path(context)
                except Exception:
                    unity_root = None
                # Prefer expected filename (matching single-export behavior)
                try:
                    faction = _resolve_spacecraft_faction(scene, fallback_paths=[item.export_path])
                    ship_section = _derive_ship_section(item.name, item.export_part_kind, current_asset_type)
                    expected_filename = path_utils.generate_bulk_expected_filename(
                        current_asset_type,
                        item.export_part_kind,
                        faction=faction,
                        name=_resolve_scene_name(scene),
                        section=ship_section,
                    )
                except Exception:
                    expected_filename = None

                try:
                    token = operators._strip_blender_numeric_suffix(operators._sanitize_collection_token(item.name))
                except Exception:
                    token = item.name
                filename = expected_filename or token or item.name

                export_path, is_valid = path_utils.generate_bulk_export_path(
                    current_asset_type,
                    item.export_part_kind,
                    faction=faction,
                    name=_resolve_scene_name(scene),
                    section=ship_section,
                    unity_project_root=unity_root,
                    filename=filename,
                )
                if not is_valid:
                    logger.warning(f"Bulk export skipping '{item.name}': could not generate path. Inputs -> unity_root='{unity_root}' ship_part_kind='{item.export_part_kind}' filename='{filename}'")
                    self.report({'WARNING'}, f"Skipping '{item.name}': export path not available")
                    failed += 1
                    continue

            # Store the export path into scene so exporter sees it if it reads scene props
            metadata_props.set(scene, "export_path", export_path, mirror_legacy=True)

            # Call the single-item export operator
            try:
                result = bpy.ops.space1.export_to_unity(filepath=export_path, use_visible=bulk_export.filter_by_visible)
                if 'FINISHED' in result:
                    exported += 1
                else:
                    failed += 1
            except Exception as exc:
                self.report({'ERROR'}, f"Export failed for '{item.name}': {exc}")
                failed += 1

        # Restore original scene metadata
        if orig_part_kind is None:
            if metadata_props.has(scene, "ship_part_kind"):
                metadata_props.delete(scene, "ship_part_kind")
        else:
            metadata_props.set(scene, "ship_part_kind", orig_part_kind, mirror_legacy=True)

        # Restore original ship_section as well
        if orig_section is None:
            if metadata_props.has(scene, "ship_section"):
                metadata_props.delete(scene, "ship_section")
        else:
            metadata_props.set(scene, "ship_section", orig_section, mirror_legacy=True)

        metadata_props.set(scene, "export_path", orig_export_path or "", mirror_legacy=True)

        self.report({'INFO'}, f"Bulk export complete: {exported} succeeded, {failed} failed.")
        return {'FINISHED'}

def register():
    bpy.utils.register_class(SPACE1_BulkExportItem)
    bpy.utils.register_class(SPACE1_BulkExportCollection)
    bpy.utils.register_class(SPACE1_UL_bulk_export_items)
    bpy.utils.register_class(SPACE1_OT_edit_bulk_export_item)
    bpy.utils.register_class(SPACE1_OT_refresh_bulk_export_list)
    bpy.utils.register_class(SPACE1_OT_perform_bulk_export)
    bpy.utils.register_class(SPACE1_PT_bulk_export_panel)
    bpy.types.Scene.space1_bulk_export = PointerProperty(type=SPACE1_BulkExportCollection)
    bpy.types.Scene.scenelink_connector_template_pin_count = IntProperty(
        name="Pins Per Side",
        description="Number of Pin marker empties to seed in both EXP_Plug and EXP_Socket",
        default=4,
        min=1,
        max=64,
    )
    bpy.types.Scene.scenelink_show_bulk_scaffolding = BoolProperty(
        name="Show Bulk Scaffolding",
        description="Expand or collapse the bulk export scaffolding section",
        default=True,
        get=_get_scaffold_visible,
        set=_set_scaffold_visible,
    )

def unregister():
    bpy.utils.unregister_class(SPACE1_BulkExportItem)
    bpy.utils.unregister_class(SPACE1_BulkExportCollection)
    bpy.utils.unregister_class(SPACE1_UL_bulk_export_items)
    bpy.utils.unregister_class(SPACE1_OT_edit_bulk_export_item)
    bpy.utils.unregister_class(SPACE1_OT_refresh_bulk_export_list)
    bpy.utils.unregister_class(SPACE1_OT_perform_bulk_export)
    bpy.utils.unregister_class(SPACE1_PT_bulk_export_panel)
    if hasattr(bpy.types.Scene, "scenelink_connector_template_pin_count"):
        del bpy.types.Scene.scenelink_connector_template_pin_count
    if hasattr(bpy.types.Scene, "scenelink_show_bulk_scaffolding"):
        del bpy.types.Scene.scenelink_show_bulk_scaffolding
    del bpy.types.Scene.space1_bulk_export
