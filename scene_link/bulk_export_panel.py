"""
SceneLink Export panel: the add-on's one export panel.

Lists the export items the project config's part kinds find under each
``collectionPath`` (one per child collection with ``exportChildren``, plus the
loose objects with ``includeLooseObjects``) and exports them in one go. What
each export does comes from its part kind's config entry; see
``collection_export``. The Scaffolding box creates the asset type's scene
template (``scene_template``).
"""

from typing import NamedTuple

import bpy
from bpy.props import BoolProperty, StringProperty, CollectionProperty, PointerProperty, IntProperty, EnumProperty
from bpy.types import PropertyGroup, Operator, Panel, UIList
from . import collection_export
from . import logging_utils
logger = logging_utils.get_logger("SceneLink")
from . import metadata_props
from . import path_utils
from . import preferences
from . import project_domain
from . import scene_collections
from . import scene_template
from . import validation


def _supported_bulk_asset_types():
    """Asset types that have something to export: see ``project_domain.bulk_asset_types``."""
    return project_domain.bulk_asset_types()


def _scene_asset_type(scene) -> str:
    return (metadata_props.get(scene, "asset_type", "GENERAL") or "GENERAL").strip().upper()


def _loose_item_name(scene) -> str:
    """Name for the export item made of objects linked directly to the export collection."""
    from . import path_utils
    blend_path = getattr(bpy.data, "filepath", "") or ""
    if blend_path:
        stem = path_utils.get_filename_from_blend(blend_path)
        if stem:
            return stem
    return getattr(scene, "name", "") or "Model"


def _export_items_for_part_kind(target_col, kind_entry: dict, loose_item_name: str, other_folders=()) -> list:
    """The export items one part kind finds in its located collection.

    Returns ``(collection, item name, loose objects only)`` tuples:

    * ``exportChildren``: one item per child collection, plus, with
      ``includeLooseObjects``, one item for the objects linked directly to the
      collection, named ``loose_item_name``.
    * Otherwise the collection itself is the one item.

    ``other_folders`` are the collections of the asset type's other part
    kinds: one inside ``target_col`` holds their items and is not an item.
    """
    if not kind_entry.get("exportChildren", False):
        return [(target_col, target_col.name, False)]
    skipped = {folder.as_pointer() for folder in other_folders}
    items = [(child, child.name, False) for child in target_col.children if child.as_pointer() not in skipped]
    if kind_entry.get("includeLooseObjects", False) and len(target_col.objects) > 0:
        items.append((target_col, loose_item_name, True))
    return items


def find_export_items(scene, asset_type: str) -> list:
    """Every export item of an asset type in the scene.

    Returns ``(part kind, collection, item name, loose objects only)`` tuples,
    in the config's order.
    """
    folders = {}
    for key, kind in project_domain.part_kinds(asset_type).items():
        folder = scene_collections.find_collection_path(scene.collection, kind["collectionPath"])
        if folder is not None:
            folders[key] = folder
    found = []
    for key, folder in folders.items():
        others = [other for other in folders.values() if other.as_pointer() != folder.as_pointer()]
        kind = project_domain.part_kind(asset_type, key)
        for collection, name, loose in _export_items_for_part_kind(folder, kind, _loose_item_name(scene), others):
            found.append((key, collection, name, loose))
    return found


def _get_scaffold_visible(scene):
    return bool(metadata_props.get(scene, "show_bulk_scaffolding", True))


def _set_scaffold_visible(scene, value):
    metadata_props.set(scene, "show_bulk_scaffolding", bool(value))


# ---------------------------------------------------------------------------
# Item paths
# ---------------------------------------------------------------------------

class ItemPath(NamedTuple):
    path: str
    problem: str
    metadata: dict


def _item_metadata(scene, asset_type: str, part_kind: str, item_name: str) -> dict:
    """The metadata an item exports with: the scene's, plus its section. Generic parts have none."""
    if project_domain.is_generic(asset_type, part_kind):
        return {}
    metadata = collection_export.scene_metadata(scene, asset_type)
    if project_domain.requires_section(asset_type, part_kind):
        metadata["section"] = path_utils.section_from_collection_name(asset_type, part_kind, item_name)
    return metadata


def generate_item_path(scene, asset_type: str, part_kind: str, item_name: str, unity_root: str) -> ItemPath:
    """The export path the config gives an item, or the problem that prevents one."""
    metadata = _item_metadata(scene, asset_type, part_kind, item_name)
    if project_domain.part_kind(asset_type, part_kind) is None:
        return ItemPath("", f"{asset_type} has no part kind {part_kind or '(none)'}: refresh the list", metadata)
    result = validation.validate_metadata(
        asset_type, ship_part_kind=part_kind, ship_section=metadata.get("section"), metadata=metadata
    )
    if not result.is_valid:
        return ItemPath("", "; ".join(result.error_messages("error")), metadata)
    if not unity_root:
        return ItemPath("", "the Unity project folder is not set", metadata)
    filename = (
        path_utils.generate_bulk_expected_filename(asset_type, part_kind, metadata=metadata, collection=item_name)
        or path_utils.collection_filename_token(item_name)
    )
    path, is_valid = path_utils.generate_bulk_export_path(
        asset_type, part_kind, metadata=metadata, unity_project_root=unity_root, filename=filename
    )
    if not is_valid:
        return ItemPath("", "the path template needs metadata that is not filled in", metadata)
    return ItemPath(path, "", metadata)


def resolve_item_path(scene, asset_type: str, item, unity_root: str) -> ItemPath:
    """The path an item exports to: the one typed in, else the config's for the current metadata."""
    generated = generate_item_path(scene, asset_type, item.export_part_kind, item.name, unity_root)
    typed = (item.export_path or "").strip()
    if not typed or typed == item.auto_path:
        return generated
    if project_domain.part_kind(asset_type, item.export_part_kind) is None:
        return generated
    if not typed.lower().endswith(".fbx"):
        typed += ".fbx"
    if not path_utils.is_valid_unity_path(typed, unity_root):
        where = f"{unity_root}/Assets".replace("\\", "/") if unity_root else "a Unity project's Assets folder"
        return ItemPath("", f"the export path must be inside {where}", generated.metadata)
    return ItemPath(typed.replace("\\", "/"), "", generated.metadata)


def _refresh_item_path(item, context):
    """Regenerate an item's path, e.g. after its part kind changed. A typed path is replaced too."""
    scene = context.scene
    root = preferences.get_unity_project_path(context) or ""
    path = generate_item_path(scene, _scene_asset_type(scene), item.export_part_kind, item.name, root).path
    item.auto_path = path
    item.export_path = path


# Part kind choices: every part kind in the project config, plus the built-in
# Generic one. Blender needs a reference to the items list kept alive while
# the enum is in use.
_BULK_PART_KIND_ITEMS_CACHE = []


def _bulk_part_kind_items(_self=None, _context=None):
    items = [(key, label, "") for key, label in project_domain.all_part_kinds().items()]
    _BULK_PART_KIND_ITEMS_CACHE[:] = items or [("NONE", "None", "The project config has no part kinds")]
    return _BULK_PART_KIND_ITEMS_CACHE

# Data model for a single exportable item
class SCENELINK_BulkExportItem(PropertyGroup):
    include: BoolProperty(name="Include", default=True)
    name: StringProperty(name="Name")
    export_part_kind: EnumProperty(
        name="Export Part Kind",
        items=_bulk_part_kind_items,
        update=_refresh_item_path,
    )
    export_path: StringProperty(
        name="Export Path",
        description="Clear it to go back to the path the project config gives",
    )
    # The generated path. While export_path is the same, it follows the metadata.
    auto_path: StringProperty(name="Generated Path", default="")
    # Collection the item was found in, and whether only the objects linked
    # directly to it (not its child collections) are exported.
    source_collection: StringProperty(name="Source Collection", default="")
    loose_objects_only: BoolProperty(name="Loose Objects Only", default=False)


class SCENELINK_OT_edit_bulk_export_item(Operator):
    """Change an item's part kind or export path"""
    bl_idname = "scenelink.edit_bulk_export_item"
    bl_label = "Edit Export Settings"
    index: IntProperty()

    def invoke(self, context, event):
        items = context.scene.scenelink_bulk_export.items
        if 0 <= self.index < len(items):
            item = items[self.index]
            if item.export_path in ("", item.auto_path):
                _refresh_item_path(item, context)
        return context.window_manager.invoke_props_dialog(self, width=420)

    def draw(self, context):
        layout = self.layout
        items = context.scene.scenelink_bulk_export.items
        if not 0 <= self.index < len(items):
            layout.label(text="Invalid item")
            return
        item = items[self.index]
        layout.label(text=item.name)
        layout.prop(item, "export_part_kind")
        layout.prop(item, "export_path")
        root = preferences.get_unity_project_path(context) or ""
        problem = resolve_item_path(context.scene, _scene_asset_type(context.scene), item, root).problem
        if problem:
            layout.label(text=problem, icon="ERROR")

    def execute(self, context):
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Scene template
# ---------------------------------------------------------------------------

class SCENELINK_TemplateInput(PropertyGroup):
    """One list or option of a scene template, in the Create Export Collections dialog."""
    key: StringProperty()
    label: StringProperty()
    is_list: BoolProperty()
    text: StringProperty(name="Names", description="Comma-separated names")
    enabled: BoolProperty()


class SCENELINK_OT_create_export_template(Operator):
    """Create the collections, markers and pins the project config lists for this asset type. What is already there is kept"""
    bl_idname = "scenelink.create_export_template"
    bl_label = "Create Export Collections"
    bl_options = {"REGISTER", "UNDO"}

    entries: CollectionProperty(type=SCENELINK_TemplateInput, options={"SKIP_SAVE"})
    pin_count: IntProperty(
        name="Pins",
        description="How many pins each ring gets. Raising it spaces the pins of an existing ring anew",
        min=0,
        max=scene_template.MAX_PIN_COUNT,
        default=0,
        options={"SKIP_SAVE"},
    )

    def _problem(self, scene, asset_type):
        """Why the template can't be created, or ''."""
        if not project_domain.part_kinds(asset_type) and not project_domain.scene_template(asset_type):
            return f"Asset type '{asset_type}' has no part kinds, so there is nothing to export."
        if project_domain.scene_template_uses_name(asset_type):
            if not scene_template.name_token(collection_export.scene_metadata(scene, asset_type).get("name")):
                return "Fill in Name first: this scene template uses it."
        return ""

    def invoke(self, context, event):
        scene = context.scene
        asset_type = _scene_asset_type(scene)
        template = project_domain.scene_template(asset_type)
        if self._problem(scene, asset_type) or not scene_template.has_inputs(template):
            return self.execute(context)
        inputs = scene_template.load_inputs(scene, asset_type)
        self.entries.clear()
        for key, names in inputs.lists.items():
            entry = self.entries.add()
            entry.key, entry.label, entry.is_list = key, template["lists"][key]["label"], True
            entry.text = ", ".join(names)
        for key, enabled in inputs.options.items():
            entry = self.entries.add()
            entry.key, entry.label, entry.enabled = key, template["options"][key]["label"], enabled
        if "pins" in template:
            self.pin_count = inputs.pin_count
        return context.window_manager.invoke_props_dialog(self, width=420)

    def draw(self, context):
        for entry in self.entries:
            self.layout.prop(entry, "text" if entry.is_list else "enabled", text=entry.label)
        if self.pin_count:
            self.layout.prop(self, "pin_count")

    def execute(self, context):
        scene = context.scene
        asset_type = _scene_asset_type(scene)
        problem = self._problem(scene, asset_type)
        if problem:
            self.report({"WARNING"}, problem)
            return {"CANCELLED"}

        inputs = scene_template.load_inputs(scene, asset_type)
        for entry in self.entries:
            if entry.is_list:
                inputs.lists[entry.key] = scene_template.parse_list(entry.text)
            else:
                inputs.options[entry.key] = bool(entry.enabled)
        if self.pin_count:
            inputs = inputs._replace(pin_count=self.pin_count)

        planned = scene_template.plan(
            project_domain.scene_template(asset_type),
            project_domain.part_kinds(asset_type),
            collection_export.scene_metadata(scene, asset_type).get("name", ""),
            inputs,
        )
        created = scene_template.apply(scene, bpy.data, planned)
        if scene_template.has_inputs(project_domain.scene_template(asset_type)):
            scene_template.save_inputs(scene, asset_type, inputs)
        if created:
            shown = ", ".join(created[:6]) + (f" and {len(created) - 6} more" if len(created) > 6 else "")
            self.report({"INFO"}, f"Export collections ready: added {shown}")
        else:
            self.report({"INFO"}, "Export collections already present")
        return {"FINISHED"}


def _draw_scaffold(scaffold, asset_type):
    """What Create Export Collections will make, and its button."""
    kinds = project_domain.part_kinds(asset_type)
    if project_domain.scene_template(asset_type):
        scaffold.label(text="Creates the scene template from the project config.", icon="INFO")
    else:
        paths = scene_template.collection_paths(kinds)
        scaffold.label(text=f"Creates {', '.join([*scene_template.BASE_COLLECTIONS, *paths])}.", icon="INFO")
    for key, kind in kinds.items():
        path = kind["collectionPath"]
        label = project_domain.part_kind_label(asset_type, key)
        if kind.get("exportChildren"):
            scaffold.label(text=f"{label}: each collection inside {path} exports as one FBX.", icon="BLANK1")
            if kind.get("includeLooseObjects"):
                scaffold.label(text=f"Objects directly in {path} export as one FBX named after the file.", icon="BLANK1")
        else:
            scaffold.label(text=f"{label}: {path} exports as one FBX.", icon="BLANK1")
    scaffold.operator("scenelink.create_export_template", icon="OUTLINER_COLLECTION")


# Main panel for bulk export
class SCENELINK_PT_bulk_export_panel(Panel):
    bl_label = "SceneLink Export"
    bl_idname = "SCENELINK_PT_bulk_export_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "SceneLink"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        bulk_export = scene.scenelink_bulk_export
        current_asset_type = _scene_asset_type(scene)
        is_supported_bulk_type = current_asset_type in _supported_bulk_asset_types()

        layout.label(text="Export Components", icon="EXPORT")

        row = layout.row()
        row.label(text="Asset Type")
        row.menu("SCENELINK_MT_asset_type", text=project_domain.asset_types().get(current_asset_type, "Select..."))

        from .ui_panel import draw_config_status
        draw_config_status(layout)

        if not is_supported_bulk_type:
            info = layout.box()
            exportable = [project_domain.asset_types()[key] for key in _supported_bulk_asset_types()]
            info.label(text="This asset type has no part kinds in the project config, so nothing can be exported.", icon="INFO")
            if exportable:
                info.label(text=f"Asset types that export: {', '.join(exportable)}.", icon="BLANK1")
            else:
                info.label(text="Give an asset type partKinds to export it.", icon="BLANK1")

        # Metadata rows: the fields the asset type uses.
        fields = project_domain.asset_fields(current_asset_type)
        metadata = collection_export.scene_metadata(scene, current_asset_type)
        if "name" in fields:
            layout.row(align=True).prop(scene, "scenelink_name", text=project_domain.field_label("name"))
        for field, unset in (("faction", "Select..."), ("role", "Select..."), ("standard", "None")):
            if field in fields:
                row = layout.row(align=True)
                row.label(text=project_domain.field_label(field))
                row.menu(f"SCENELINK_MT_{field}", text=project_domain.values(field).get(metadata[field], unset))

        unity_root = preferences.get_unity_project_path(context) or ""
        diag_row = layout.row(align=True)
        diag_row.label(text=f"Unity Root: {unity_root or '(not configured)'}")
        diag_row.operator("scenelink.detect_unity_project", text="Auto-Detect", icon="FILE_REFRESH")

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
            if is_supported_bulk_type:
                _draw_scaffold(scaffold, current_asset_type)
            else:
                scaffold.enabled = False
                scaffold.label(text="This asset type has no part kinds to scaffold.", icon="INFO")

        row = layout.row()
        row.enabled = is_supported_bulk_type
        row.operator("scenelink.refresh_bulk_export_list", text="Refresh List", icon="FILE_REFRESH")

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
            "SCENELINK_UL_bulk_export_items",
            "bulk_export_items",
            scene.scenelink_bulk_export,
            "items",
            scene.scenelink_bulk_export,
            "index",
            rows=6,
        )

        # Bulk action buttons
        sel_row = layout.row(align=True)
        sel_row.enabled = is_supported_bulk_type
        sel_row.prop(bulk_export, "filter_by_visible", text="Filter Export Set by Visible")

        action_row = layout.row(align=True)
        action_row.enabled = is_supported_bulk_type
        action_row.operator("scenelink.perform_bulk_export", text="Export All Included", icon="EXPORT")

# Property group to hold the collection of export items
class SCENELINK_BulkExportCollection(PropertyGroup):
    items: CollectionProperty(type=SCENELINK_BulkExportItem)
    index: IntProperty(name="index", default=0)
    filter_by_visible: BoolProperty(
        name="Filter Export Set by Visible",
        description="Only include objects visible in the viewport when exporting each component",
        default=False,
    )


class SCENELINK_UL_bulk_export_items(UIList):
    """UIList for aligned display of bulk export items"""

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        if self.layout_type == 'GRID':
            layout.alignment = 'CENTER'
            layout.label(text=item.name)
            return
        # Use split to allocate column widths reliably: include | name | part kind | path | settings
        asset_type = _scene_asset_type(context.scene)
        split = layout.split(factor=0.06)
        split.column(align=True).prop(item, "include", text="")

        split = split.split(factor=0.28)
        col_name = split.column()
        col_name.alignment = 'LEFT'
        col_name.label(text=item.name)

        split = split.split(factor=0.14)
        split.column().label(text=path_utils.get_part_kind_label(asset_type, item.export_part_kind))

        split = split.split(factor=0.55)
        col_path = split.column()
        col_path.alignment = 'LEFT'
        resolved = resolve_item_path(context.scene, asset_type, item, preferences.get_unity_project_path(context) or "")
        if resolved.path:
            col_path.label(text=resolved.path)
        else:
            col_path.label(text=resolved.problem, icon="ERROR")

        split.column(align=True).operator("scenelink.edit_bulk_export_item", text="Edit").index = index


class SCENELINK_OT_refresh_bulk_export_list(Operator):
    """Find the collections and objects to export in this scene"""
    bl_idname = "scenelink.refresh_bulk_export_list"
    bl_label = "Refresh Bulk Export List"

    def execute(self, context):
        scene = context.scene
        asset_type = _scene_asset_type(scene)
        if asset_type not in _supported_bulk_asset_types():
            self.report({'WARNING'}, f"Asset type '{asset_type}' has no part kinds in the project config.")
            return {'CANCELLED'}

        items = scene.scenelink_bulk_export.items
        items.clear()
        found = find_export_items(scene, asset_type)
        for part_kind, collection, name, loose in found:
            item = items.add()
            item.name = name
            item.source_collection = collection.name
            item.loose_objects_only = loose
            item.export_part_kind = part_kind  # fills in the path
            _refresh_item_path(item, context)

        if not found:
            looked_in = scene_template.collection_paths(project_domain.part_kinds(asset_type))
            self.report({'WARNING'}, f"Nothing to export: add collections or objects inside {', '.join(looked_in)}.")
            return {'CANCELLED'}
        logger.info(f"[BulkExport] {len(found)} item(s) found for asset type '{asset_type}'.")
        self.report({'INFO'}, f"Export list refreshed: {len(found)} item(s) found.")
        return {'FINISHED'}


class SCENELINK_OT_perform_bulk_export(Operator):
    """Export every included item"""
    bl_idname = "scenelink.perform_bulk_export"
    bl_label = "Perform Bulk Export"

    def execute(self, context):
        scene = context.scene
        asset_type = _scene_asset_type(scene)
        if asset_type not in _supported_bulk_asset_types():
            self.report({'WARNING'}, f"Asset type '{asset_type}' has no part kinds in the project config.")
            return {'CANCELLED'}

        bulk_export = scene.scenelink_bulk_export
        included = [item for item in bulk_export.items if item.include]
        if not included:
            self.report({'WARNING'}, "No items selected for export.")
            return {'CANCELLED'}

        unity_root = preferences.get_unity_project_path(context) or ""
        written = {}  # path, lower case -> name of the item written there
        failed = 0
        for item in included:
            problem = self._export_item(context, asset_type, item, unity_root, bulk_export.filter_by_visible, written)
            if problem:
                self.report({'WARNING'}, f"Skipping '{item.name}': {problem}.")
                failed += 1

        self.report({'INFO'}, f"Export complete: {len(written)} succeeded, {failed} failed.")
        return {'FINISHED'}

    def _export_item(self, context, asset_type, item, unity_root, use_visible, written) -> str:
        """Export one item. Returns what went wrong, or ''."""
        resolved = resolve_item_path(context.scene, asset_type, item, unity_root)
        if resolved.problem:
            return resolved.problem.rstrip(".")
        key = resolved.path.replace("\\", "/").lower()
        if key in written:
            return f"it would overwrite '{written[key]}', which exports to the same file ({resolved.path})"
        source_name = item.source_collection or item.name
        collection = next(
            (c for c in scene_collections.iter_collections(context.scene.collection) if c.name == source_name), None
        )
        if collection is None:
            return f"collection '{source_name}' not found; refresh the list"

        result = collection_export.export_collection(
            context,
            collection,
            resolved.path,
            asset_type=asset_type,
            part_kind=item.export_part_kind,
            metadata=resolved.metadata,
            use_visible=use_visible,
            loose_only=item.loose_objects_only,
        )
        for warning in result.warnings:
            self.report({'WARNING'}, f"'{item.name}': {warning}")
        if not result.ok:
            return result.error.rstrip(".")
        written[key] = item.name
        logger.info(f"[BulkExport] Exported '{item.name}' to {resolved.path}")
        return ""


_CLASSES = (
    SCENELINK_BulkExportItem,
    SCENELINK_BulkExportCollection,
    SCENELINK_TemplateInput,
    SCENELINK_UL_bulk_export_items,
    SCENELINK_OT_edit_bulk_export_item,
    SCENELINK_OT_create_export_template,
    SCENELINK_OT_refresh_bulk_export_list,
    SCENELINK_OT_perform_bulk_export,
    SCENELINK_PT_bulk_export_panel,
)


def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.scenelink_bulk_export = PointerProperty(type=SCENELINK_BulkExportCollection)
    bpy.types.Scene.scenelink_show_bulk_scaffolding = BoolProperty(
        name="Show Bulk Scaffolding",
        description="Expand or collapse the bulk export scaffolding section",
        default=True,
        get=_get_scaffold_visible,
        set=_set_scaffold_visible,
    )


def unregister():
    del bpy.types.Scene.scenelink_show_bulk_scaffolding
    del bpy.types.Scene.scenelink_bulk_export
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
