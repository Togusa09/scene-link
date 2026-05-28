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


def _derive_ship_section(item_name, export_part_kind):
    """Derive spacecraft section token for DECK/MODULE exports from collection name."""
    ship_section = None
    part_kind_upper = (export_part_kind or "").upper()
    if part_kind_upper not in {"DECK", "MODULE"}:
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

# Data model for a single exportable item
class SPACE1_BulkExportItem(PropertyGroup):
    include: BoolProperty(name="Include", default=True)
    name: StringProperty(name="Name")
    # Use EnumProperty so the Edit dialog shows a dropdown consistent with the main UI
    export_part_kind: EnumProperty(
        name="Export Part Kind",
        items=[(k, v, "") for k, v in constants.SPACECRAFT_PART_KINDS.items()],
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
                    from . import path_utils, operators, validation, preferences, constants
                    # Resolve unity root using preferences helper
                    unity_root = preferences.get_unity_project_path(context)
                    asset_name = _resolve_scene_name(scene)
                    faction = _resolve_spacecraft_faction(scene, fallback_paths=[item.export_path])
                    ship_section = _derive_ship_section(item.name, item.export_part_kind)
                    # Prefer expected filename for the current export type.
                    try:
                        preview_asset_type = "PLUG" if current_asset_type == "SPLICING_CONNECTOR" else "SPACECRAFT"
                        expected_filename = validation.get_expected_filename(
                            asset_type=preview_asset_type,
                            faction=faction,
                            name=asset_name,
                            ship_part_kind=item.export_part_kind,
                            ship_section=ship_section,
                        )
                    except Exception:
                        expected_filename = None

                try:
                    token = operators._strip_blender_numeric_suffix(operators._sanitize_collection_token(item.name))
                except Exception:
                    token = item.name
                filename = expected_filename or token or item.name

                export_path, is_valid = path_utils.generate_export_path(
                    asset_type=("PLUG" if current_asset_type == "SPLICING_CONNECTOR" else "SPACECRAFT"),
                    faction=faction,
                    name=asset_name,
                    ship_part_kind=item.export_part_kind,
                    ship_section=ship_section,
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
            row = layout.row(align=True)
            row.prop(scene, "space1_name", text="Name")

            row = layout.row(align=True)
            row.label(text="Faction")
            row.menu(
                "SPACE1_MT_faction",
                text=constants.FACTIONS.get(_resolve_scene_faction(scene), "Select Faction..."),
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
            col_kind.label(text=item.export_part_kind)

            split4 = split3.split(factor=0.55)
            col_path = split4.column()
            # Show export path if available; otherwise compute a best-effort preview
            display_path = item.export_path or ""
            if not display_path:
                try:
                    from . import path_utils, operators, constants, preferences, validation
                    scene = context.scene
                    current_asset_type = (metadata_props.get(scene, "asset_type", "GENERAL") or "GENERAL").strip().upper()
                    unity_root = preferences.get_unity_project_path(context) or ""

                    # Enhanced logging for section extraction and path generation
                    part_kind_upper = (item.export_part_kind or "").upper()
                    logger.debug(f"[BulkExport] Begin section extraction for item: name='{item.name}', part_kind='{part_kind_upper}'")
                    ship_section = _derive_ship_section(item.name, item.export_part_kind)
                    logger.debug(f"[BulkExport] Final ship_section for '{item.name}': '{ship_section}'")

                    try:
                        preview_asset_type = "PLUG" if current_asset_type == "SPLICING_CONNECTOR" else "SPACECRAFT"
                        expected_filename = validation.get_expected_filename(
                            asset_type=preview_asset_type,
                            faction=_resolve_spacecraft_faction(scene, fallback_paths=[item.export_path]),
                            name=_resolve_scene_name(scene),
                            ship_part_kind=item.export_part_kind,
                            ship_section=ship_section,
                        )
                        logger.debug(f"[BulkExport] get_expected_filename: name='{item.name}', part_kind='{item.export_part_kind}', section='{ship_section}' -> '{expected_filename}'")
                    except Exception as exc:
                        logger.debug(f"[BulkExport] Preview expected_filename failed for '{item.name}': {exc}")
                        expected_filename = None

                    try:
                        token = operators._strip_blender_numeric_suffix(operators._sanitize_collection_token(item.name))
                        logger.debug(f"[BulkExport] Token for '{item.name}': '{token}'")
                    except Exception as exc:
                        logger.debug(f"[BulkExport] Preview token sanitization failed for '{item.name}': {exc}")
                        token = item.name

                    filename = expected_filename or token or item.name
                    logger.debug(f"[BulkExport] Final filename for '{item.name}': '{filename}'")
                    preview, is_valid = path_utils.generate_export_path(
                        asset_type=("PLUG" if current_asset_type == "SPLICING_CONNECTOR" else "SPACECRAFT"),
                        faction=_resolve_spacecraft_faction(scene, fallback_paths=[item.export_path]),
                        name=_resolve_scene_name(scene),
                        ship_part_kind=item.export_part_kind,
                        ship_section=ship_section,
                        unity_project_root=unity_root,
                        filename=filename,
                    )
                    logger.debug(f"[BulkExport] Path generation: name='{item.name}', filename='{filename}', path='{preview}', valid={is_valid}")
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
        from . import operators, constants, path_utils, validation, preferences

        scene = context.scene
        current_asset_type = (metadata_props.get(scene, "asset_type", "GENERAL") or "GENERAL").strip().upper()
        if current_asset_type not in SUPPORTED_BULK_ASSET_TYPES:
            self.report({'WARNING'}, "Bulk list refresh is available only for Spacecraft or Splicing Connector.")
            return {'CANCELLED'}

        bulk_export = scene.space1_bulk_export
        bulk_export.items.clear()

        # Find the 90_Export collection (main export root)
        export_root = None
        if hasattr(scene, "collection"):
            export_root = operators._find_collection_recursive(scene.collection, "90_Export")
        if not export_root:
            self.report({'WARNING'}, "No 90_Export collection found in scene.")
            return {'CANCELLED'}

        if current_asset_type == "SPLICING_CONNECTOR":
            unity_root = preferences.get_unity_project_path(context)
            faction = (_resolve_scene_faction(scene) or "").strip()
            role = _resolve_scene_role(scene)
            standard = _resolve_scene_standard(scene)
            name = _resolve_scene_name(scene)

            count = 0
            for unit in export_root.children:
                if unit is None:
                    continue

                item = bulk_export.items.add()
                item.name = unit.name
                item.export_part_kind = "OTHER"

                try:
                    expected_filename = validation.get_expected_filename(
                        asset_type="PLUG",
                        faction=faction,
                        role=role,
                        standard=standard,
                        name=name,
                    )
                    preview_path, is_valid = path_utils.generate_export_path(
                        asset_type="PLUG",
                        faction=faction,
                        role=role,
                        standard=standard,
                        name=name,
                        unity_project_root=unity_root,
                        filename=expected_filename,
                    )
                    item.export_path = preview_path if is_valid else ""
                except Exception:
                    item.export_path = ""

                count += 1

            if count == 0:
                self.report({'WARNING'}, "No connector units found under 90_Export.")
                return {'CANCELLED'}

            self.report({'INFO'}, f"Bulk connector list refreshed: {count} connector unit(s) found.")
            return {'FINISHED'}



        def add_collection_item(col):
            item = bulk_export.items.add()
            item.name = col.name

            # Infer Export Part Kind with heuristics (prefer explicit tokens and parent groups)
            name_upper = (col.name or "").upper()
            part = None

            # First, examine ancestry under export_root to see if a grouping parent exists
            try:
                path = operators._find_collection_path_from_root(export_root, col)
            except Exception:
                path = None

            if path:
                # Skip the first element (export_root itself)
                for anc in path[1:]:
                    anc_name = (anc.name or "").upper()
                    if anc_name in {"EXP_HULL", "EXP_SHIP_HULL", "EXP_SHIP"} or anc_name.startswith("EXP_SHIP"):
                        part = "HULL"
                        break
                    if anc_name == "EXP_DECK" or anc_name.startswith("EXP_Deck".upper()):
                        part = "DECK"
                        break
                    if anc_name == "EXP_MODULE" or anc_name.startswith("EXP_Module".upper()):
                        part = "MODULE"
                        break

            # Fallback heuristics based on collection name
            if not part:
                if "HULL" in name_upper or name_upper.startswith("EXP_SHIP"):
                    part = "HULL"
                elif "DECK" in name_upper:
                    part = "DECK"
                elif "MODULE" in name_upper:
                    part = "MODULE"
                elif "PROP" in name_upper:
                    part = "PROP"
                else:
                    # Fallback to scanning known kind labels
                    for k in constants.SPACECRAFT_PART_KINDS.keys():
                        if k in name_upper:
                            part = k
                            break

            item.export_part_kind = part or "OTHER"

            # --- Extract section name for DECK/MODULE, matching UI/preview logic ---
            part_kind_upper = (item.export_part_kind or "").upper()
            logger.debug(f"[BulkExport] (Refresh) Begin section extraction for item: name='{item.name}', part_kind='{part_kind_upper}'")
            ship_section = _derive_ship_section(item.name, item.export_part_kind)
            logger.debug(f"[BulkExport] (Refresh) Final ship_section for '{item.name}': '{ship_section}'")

            # Always regenerate export path using path_utils (best-effort)
            asset_name = _resolve_scene_name(scene)
            faction = _resolve_spacecraft_faction(scene, fallback_paths=[item.export_path])
            try:
                from . import preferences
                unity_root = preferences.get_unity_project_path(context)
            except Exception:
                unity_root = None

            logger.debug(f"Regenerating export path for collection '{col.name}' (forced refresh)")
            try:
                from . import validation
                expected_filename = validation.get_expected_filename(
                    asset_type="SPACECRAFT",
                    faction=faction,
                    name=asset_name,
                    ship_part_kind=item.export_part_kind,
                    ship_section=ship_section,
                )
                logger.debug(f"[BulkExport] (Refresh) get_expected_filename: name='{item.name}', part_kind='{item.export_part_kind}', section='{ship_section}' -> '{expected_filename}'")
            except Exception as exc:
                logger.debug(f"Could not compute expected filename for '{col.name}': {exc}")
                expected_filename = None

            try:
                token = operators._strip_blender_numeric_suffix(operators._sanitize_collection_token(col.name))
                logger.debug(f"[BulkExport] (Refresh) Token for '{col.name}': '{token}'")
            except Exception:
                token = col.name

            filename = expected_filename or token or col.name
            logger.debug(f"[BulkExport] (Refresh) Final filename for '{col.name}': '{filename}'")
            export_path, is_valid = path_utils.generate_export_path(
                asset_type="SPACECRAFT",
                faction=faction,
                name=asset_name,
                ship_part_kind=item.export_part_kind,
                ship_section=ship_section,
                unity_project_root=unity_root,
                filename=filename,
            )
            logger.debug(f"[BulkExport] (Refresh) Path generation: name='{col.name}', filename='{filename}', path='{export_path}', valid={is_valid}")
            if is_valid:
                item.export_path = export_path
                logger.debug(f"Regenerated export path for '{col.name}': {export_path}")
            else:
                item.export_path = ""
                logger.warning(
                    f"Could not regenerate export path for '{col.name}' (valid={is_valid}). "
                    f"Inputs -> name='{asset_name}', faction='{faction}', part_kind='{item.export_part_kind}', "
                    f"unity_root='{unity_root}', filename='{filename}', section='{ship_section}'"
                )

        # Gather leaf collections under 90_Export in a stable order (group parent -> children)
        def gather_leaves(parent):
            for child in parent.children:
                if not child.children:
                    yield child
                else:
                    # If the child is a grouping parent (EXP_Deck/EXP_Module/EXP_Hull), prefer its leaves
                    name_upper = (child.name or "").upper()
                    if name_upper in {"EXP_DECK", "EXP_MODULE", "EXP_HULL"}:
                        for leaf in child.children:
                            # skip non-collection leaves if any
                            yield leaf
                    else:
                        # Recurse into nested structure
                        yield from gather_leaves(child)

        count = 0
        for col in gather_leaves(export_root):
            add_collection_item(col)
            count += 1

        self.report({'INFO'}, f"Bulk export list refreshed: {count} components found.")
        return {'FINISHED'}

# Operator to perform the bulk export (placeholder logic)
class SPACE1_OT_perform_bulk_export(Operator):
    bl_idname = "space1.perform_bulk_export"
    bl_label = "Perform Bulk Export"
    def execute(self, context):
        import bpy
        from . import operators, constants, path_utils, validation, preferences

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

                expected_head_name = validation.get_expected_filename(
                    asset_type=export_asset_type,
                    faction=faction,
                    role=role,
                    standard=standard,
                    name=name,
                )

                part_export_path, is_valid = path_utils.generate_export_path(
                    asset_type=export_asset_type,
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
                ship_section = _derive_ship_section(item.name, item.export_part_kind)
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
                    from . import validation
                    ship_section = _derive_ship_section(item.name, item.export_part_kind)
                    expected_filename = validation.get_expected_filename(
                        asset_type="SPACECRAFT",
                        faction=_resolve_spacecraft_faction(scene, fallback_paths=[item.export_path]),
                        name=_resolve_scene_name(scene),
                        ship_part_kind=item.export_part_kind,
                        ship_section=ship_section,
                    )
                except Exception:
                    expected_filename = None

                try:
                    token = operators._strip_blender_numeric_suffix(operators._sanitize_collection_token(item.name))
                except Exception:
                    token = item.name
                filename = expected_filename or token or item.name

                export_path, is_valid = path_utils.generate_export_path(
                    asset_type="SPACECRAFT",
                    faction=_resolve_spacecraft_faction(scene, fallback_paths=[item.export_path]),
                    name=_resolve_scene_name(scene),
                    ship_part_kind=item.export_part_kind,
                    ship_section=ship_section,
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
