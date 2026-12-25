"""
Operators for the SceneLink Blender add-on.
Implements the FBX export operator and metadata persistence.
"""

import bpy
import os
import re
from pathlib import Path
from . import collection_export
from . import constants
from . import path_utils
from . import logging_utils
from . import scene_collections
from . import validation
from . import preferences
from . import metadata_props
from . import project_domain


# Get logger instance
logger = logging_utils.get_logger("SceneLink")


def _meta_get(scene, key, default=None):
    return metadata_props.get(scene, key, default)


def _meta_set(scene, key, value, mirror_legacy=True):
    metadata_props.set(scene, key, value, mirror_legacy=mirror_legacy)


def _scene_name(scene):
    """Canonical asset name, falling back to the legacy ship_name key."""
    return _meta_get(scene, "name", None) or _meta_get(scene, "ship_name", None)


def _scene_faction(scene):
    """Canonical faction, falling back to the legacy family key."""
    return _meta_get(scene, "faction", None) or _meta_get(scene, "family", None)


def object_metadata_definitions():
    """Per-object metadata the object menu can set: the config's customProperties.

    Returns property key -> dict(label, prop_key, values, tokens). These are
    the FBX custom properties the engine receives.
    """
    result = {}
    for key, prop in project_domain.active().get("customProperties", {}).items():
        definition = project_domain.definition(prop.get("definition", key)) or {}
        result[key] = {
            "label": definition.get("label", key),
            "prop_key": project_domain.property_key(key),
            "values": dict(definition.get("values", {})),
            "tokens": dict(definition.get("nameTokens", {})),
        }
    return result


def _resolve_refreshed_export_filename(current_export_path, expected_filename, refresh_filename):
    """Choose the filename to use when refreshing an export path."""
    if refresh_filename:
        return expected_filename or ""

    current_path = str(current_export_path or "").strip()
    if current_path:
        current_stem = Path(current_path).stem.strip()
        if current_stem:
            return current_stem

    return expected_filename or ""


def resolve_part_collection(scene, asset_type, part_kind, section):
    """The one collection a single export of a part kind means. Returns ``(collection, error)``.

    With ``exportChildren`` that is the child collection for ``section``, or
    the only child.
    """
    kind = project_domain.part_kind(asset_type, part_kind)
    if kind is None:
        return None, f"Asset type {asset_type} has no part kind {part_kind}."
    folder = scene_collections.find_collection_path(scene.collection, kind["collectionPath"])
    if folder is None:
        return None, f"Collection {kind['collectionPath']} not found in the scene."
    if not kind.get("exportChildren"):
        return folder, None
    children = list(folder.children)
    if section:
        wanted = path_utils.section_from_collection_name(asset_type, part_kind, section).lower()
        children = [
            child for child in children
            if path_utils.section_from_collection_name(asset_type, part_kind, child.name).lower() == wanted
        ]
    if len(children) == 1:
        return children[0], None
    which = f" for section '{section}'" if section else ""
    if not children:
        return None, f"No collection{which} in {kind['collectionPath']}."
    return None, f"{kind['collectionPath']} holds {len(children)} collections{which}: use the SceneLink Export panel."


class SCENELINK_OT_export_to_unity(bpy.types.Operator):
    """Export FBX to Unity with auto-configured settings and path"""
    bl_idname = "scenelink.export_to_unity"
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

        asset_type = _meta_get(scene, "asset_type", "GENERAL")
        part_kind = _meta_get(scene, "ship_part_kind", None)
        section = _meta_get(scene, "ship_section", None)
        metadata = collection_export.scene_metadata(scene, asset_type)
        export_path = self.filepath or _meta_get(scene, "export_path", "")
        if export_path and not export_path.lower().endswith(".fbx"):
            export_path += ".fbx"

        result = validation.validate_metadata(
            asset_type, ship_part_kind=part_kind, ship_section=section, metadata=metadata
        )
        path_result = validation.validate_export_path(
            export_path,
            check_exists=False,
            asset_type=asset_type,
            faction=metadata.get("faction"),
            role=metadata.get("role"),
            standard=metadata.get("standard"),
            name=metadata.get("name"),
            ship_part_kind=part_kind,
            ship_section=section,
            engine_root=preferences.get_unity_project_path(context),
        )
        for error in result.errors + path_result.errors:
            log = logger.error if error.severity == "error" else logger.warning
            log(str(error))
            self.report({"ERROR" if error.severity == "error" else "WARNING"}, str(error))
        if not (result.is_valid and path_result.is_valid):
            return {"CANCELLED"}

        if os.path.exists(export_path):
            self.report({"WARNING"}, "File already exists and will be overwritten")

        if part_kind:
            collection, error = resolve_part_collection(scene, asset_type, part_kind, section)
            if error:
                self.report({"ERROR"}, error)
                return {"CANCELLED"}
            if project_domain.is_generic(asset_type, part_kind):
                metadata = {}
            elif section:
                metadata["section"] = section
            exported = collection_export.export_collection(
                context,
                collection,
                export_path,
                asset_type=asset_type,
                part_kind=part_kind,
                metadata=metadata,
                use_visible=self.use_visible,
            )
            for warning in exported.warnings:
                self.report({"WARNING"}, warning)
            error = exported.error
        else:
            # Without a part kind there is no collection to go by: the whole scene.
            try:
                collection_export.run_fbx_export(export_path, use_selection=False, use_visible=self.use_visible)
                error = ""
            except (OSError, RuntimeError) as exc:
                error = str(exc).strip()
        if error:
            logger.error(f"FBX export failed: {error}")
            self.report({"ERROR"}, f"FBX export failed: {error}")
            return {"CANCELLED"}

        _meta_set(scene, "export_path", export_path)
        _meta_set(scene, "limit_visible", self.use_visible)
        _meta_set(scene, "plugin_version", constants.BL_INFO["version"])
        logger.info(f"Exported to: {export_path}")
        self.report({"INFO"}, f"Exported to: {export_path}")
        return {"FINISHED"}


class SCENELINK_OT_update_export_path(bpy.types.Operator):
    """Regenerate export path based on current metadata"""
    bl_idname = "scenelink.update_export_path"
    bl_label = "Update Export Path"
    bl_options = {"REGISTER"}

    refresh_filename: bpy.props.BoolProperty(
        name="Refresh Filename",
        description="When enabled, regenerate the export filename from current metadata",
        default=False,
        options={"HIDDEN"},
    )

    def execute(self, context):
        """Update the export path in scene"""
        scene = context.scene
        
        asset_type = _meta_get(scene, "asset_type", "GENERAL")
        family = _scene_faction(scene)
        standard = _meta_get(scene, "standard", None)
        role = _meta_get(scene, "role", None)
        ship_name = _scene_name(scene)
        ship_part_kind = _meta_get(scene, "ship_part_kind", None)
        ship_section = _meta_get(scene, "ship_section", None)
        
        logger.debug(f"Updating export path for Asset Type: {asset_type}, Family: {family}, Standard: {standard}, Role: {role}")
        
        # Resolve Unity project root from preferences first, then auto-detect fallback.
        bpy_file_path = bpy.data.filepath or os.getcwd()
        unity_root = preferences.get_unity_project_path(context)
        
        if not unity_root:
            logger.warning(f"Could not auto-detect Unity project from: {bpy_file_path}")
            logger.warning("Manual export path is still available in the SceneLink panel")
            self.report({"WARNING"}, "Could not auto-detect Unity project. You can still set Export Path manually.")
            return {"FINISHED"}
        
        logger.debug(f"Detected Unity project root: {unity_root}")

        current_export_path = str(_meta_get(scene, "export_path", "") or "").strip()
        expected_filename = validation.get_expected_filename(
            asset_type,
            family,
            role,
            standard,
            ship_name,
            ship_part_kind,
            ship_section,
        )
        filename = _resolve_refreshed_export_filename(
            current_export_path=current_export_path,
            expected_filename=expected_filename,
            refresh_filename=self.refresh_filename,
        )
        current_filename = Path(current_export_path).stem.strip() if current_export_path else ""

        if self.refresh_filename:
            logger.debug(f"Using regenerated metadata filename: {filename}")
        elif filename and filename == current_filename:
            logger.debug(f"Preserving existing export path filename: {filename}")
        else:
            logger.debug(f"Using expected template filename: {filename}")
        
        # Generate path
        new_path, is_valid = path_utils.generate_export_path(
            asset_type=asset_type,
            faction=family,
            role=role,
            standard=standard,
            name=ship_name,
            ship_part_kind=ship_part_kind,
            ship_section=ship_section,
            unity_project_root=unity_root,
            filename=filename,
        )
        
        if is_valid:
            _meta_set(scene, "export_path", new_path)
            logger.info(f"Export path updated: {new_path}")
            self.report({"INFO"}, "Export path updated")
        else:
            logger.info("Export path not generated yet: awaiting required metadata")
            result = validation.validate_metadata(
                asset_type, family, role, standard, ship_name, ship_part_kind, ship_section
            )
            field_names = {"ship_part_kind": "Part Kind", "ship_section": "Section"}
            missing = [
                field_names.get(e.field) or project_domain.field_label(e.field)
                for e in result.errors
                if e.severity == "error"
            ]
            if missing:
                waiting_msg = "Export path not generated yet. Set: " + ", ".join(dict.fromkeys(missing)) + "."
            else:
                waiting_msg = f"Export path not generated yet: the project config has no path for asset type {asset_type}."
            self.report({"WARNING"}, waiting_msg)
        
        return {"FINISHED"}


def _iter_selected_with_optional_children(context, include_children):
    """Yield selected objects, optionally including descendants."""
    selected = list(getattr(context, "selected_objects", []) or [])
    seen = set()
    for obj in selected:
        if obj is None:
            continue

        ptr = obj.as_pointer()
        if ptr not in seen:
            seen.add(ptr)
            yield obj

        if not include_children:
            continue

        for child in getattr(obj, "children_recursive", []):
            if child is None:
                continue
            cptr = child.as_pointer()
            if cptr in seen:
                continue
            seen.add(cptr)
            yield child


_TRAILING_INSTANCE_SUFFIX_RE = re.compile(r"(?P<suffix>(?:\.[0-9]{3}|_[0-9]+))$")


def _split_trailing_instance_suffix(name):
    """Split trailing instance/count suffix (e.g. .001 or _02) from object name."""
    value = str(name or "")
    match = _TRAILING_INSTANCE_SUFFIX_RE.search(value)
    if not match:
        return value, ""

    suffix = match.group("suffix")
    return value[:match.start("suffix")], suffix


def _strip_domain_token_from_name(name, known_tokens):
    """Remove known domain token before an optional trailing instance/count suffix."""
    base, suffix = _split_trailing_instance_suffix(name)
    upper_base = base.upper()
    for token in known_tokens:
        if upper_base.endswith(token):
            stripped_base = base[: len(base) - len(token)]
            return f"{stripped_base}{suffix}"

    return str(name or "")


def _append_domain_token_to_name(name, token, known_tokens):
    """Append domain token while keeping trailing instance/count suffix at the end."""
    if not token:
        return str(name or "")

    normalized = _strip_domain_token_from_name(name, known_tokens)
    base, suffix = _split_trailing_instance_suffix(normalized)
    return f"{base}{token}{suffix}"


def _redraw_all_areas(context) -> None:
    """Redraw every open editor.

    Writing an ID property (``obj[key] = value``) doesn't notify Blender, so the
    Properties editor's Custom Properties list stays stale until something else
    redraws it, such as saving the file.
    """
    window_manager = getattr(context, "window_manager", None)
    for window in getattr(window_manager, "windows", None) or []:
        screen = getattr(window, "screen", None)
        for area in getattr(screen, "areas", None) or []:
            area.tag_redraw()


class SCENELINK_OT_apply_metadata(bpy.types.Operator):
    """Apply SceneLink metadata to selected objects."""
    bl_idname = "scenelink.apply_metadata"
    bl_label = "Apply SceneLink Metadata"
    bl_options = {"REGISTER", "UNDO"}

    metadata_key: bpy.props.StringProperty()
    value: bpy.props.StringProperty()
    include_children: bpy.props.BoolProperty(
        name="Include Children",
        description="Also apply to all descendants of selected objects",
        default=True,
    )
    append_name_token: bpy.props.BoolProperty(
        name="Append Name Token",
        description="Also append/update a name suffix token used by Unity importer fallback",
        default=True,
    )

    def execute(self, context):
        metadata_definitions = object_metadata_definitions()
        definition = metadata_definitions.get(self.metadata_key)

        if not definition:
            self.report({"ERROR"}, f"Metadata definition not found for key: {self.metadata_key}")
            return {"CANCELLED"}

        prop_key = definition.get("prop_key")
        if not prop_key:
            self.report({"ERROR"}, f"Property key not defined for metadata: {self.metadata_key}")
            return {"CANCELLED"}

        tokens = definition.get("tokens", {})
        known_tokens = tuple(tokens.values())

        objects = list(_iter_selected_with_optional_children(context, self.include_children))
        if not objects:
            self.report({"WARNING"}, "No selected objects to process.")
            return {"CANCELLED"}

        changed = 0
        for obj in objects:
            obj[prop_key] = self.value
            changed += 1

            if self.append_name_token and tokens:
                token = tokens.get(self.value, "")
                if token:
                    obj.name = _append_domain_token_to_name(obj.name, token, known_tokens)

        _redraw_all_areas(context)
        self.report({"INFO"}, f"Set {definition.get('label')} to '{self.value}' on {changed} object(s).")
        return {"FINISHED"}


class SCENELINK_OT_clear_metadata(bpy.types.Operator):
    """Clear SceneLink metadata from selected objects."""
    bl_idname = "scenelink.clear_metadata"
    bl_label = "Clear SceneLink Metadata"
    bl_options = {"REGISTER", "UNDO"}

    metadata_key: bpy.props.StringProperty(
        name="Metadata Key",
        description="Key of the metadata to clear (empty for all SceneLink metadata)",
        default="",
    )
    include_children: bpy.props.BoolProperty(
        name="Include Children",
        description="Also clear from all descendants of selected objects",
        default=True,
    )
    strip_name_tokens: bpy.props.BoolProperty(
        name="Strip Name Tokens",
        description="Also remove name suffix tokens associated with this metadata",
        default=True,
    )

    def execute(self, context):
        metadata_definitions = object_metadata_definitions()

        if self.metadata_key:
            definitions_to_clear = {self.metadata_key: metadata_definitions.get(self.metadata_key)}
        else:
            definitions_to_clear = metadata_definitions

        objects = list(_iter_selected_with_optional_children(context, self.include_children))
        if not objects:
            self.report({"WARNING"}, "No selected objects to process.")
            return {"CANCELLED"}

        cleared_count = 0
        for obj in objects:
            cleared_on_obj = False
            for key, definition in definitions_to_clear.items():
                if not definition:
                    continue

                prop_key = definition.get("prop_key")
                if prop_key and prop_key in obj:
                    try:
                        del obj[prop_key]
                        cleared_on_obj = True
                    except Exception:
                        pass

                if self.strip_name_tokens:
                    tokens = definition.get("tokens", {})
                    if tokens:
                        known_tokens = tuple(tokens.values())
                        obj.name = _strip_domain_token_from_name(obj.name, known_tokens)

            if cleared_on_obj:
                cleared_count += 1

        _redraw_all_areas(context)

        if self.metadata_key:
            name = metadata_definitions.get(self.metadata_key, {}).get("label", self.metadata_key)
            self.report({"INFO"}, f"Cleared {name} on {cleared_count} object(s).")
        else:
            self.report({"INFO"}, f"Cleared all SceneLink metadata on {cleared_count} object(s).")

        return {"FINISHED"}


_MENU_BASE = getattr(bpy.types, "Menu", object)


class SCENELINK_MT_metadata_main(_MENU_BASE):
    bl_label = "SceneLink Metadata"
    bl_idname = "SCENELINK_MT_metadata_main"

    def draw(self, context):
        layout = self.layout
        metadata_definitions = object_metadata_definitions()

        if not metadata_definitions:
            layout.label(text="The project config lists no customProperties.", icon="INFO")

        registered = {cls.bl_idname for cls in _DYNAMIC_SUBMENU_CLASSES}
        for key, definition in metadata_definitions.items():
            idname = f"SCENELINK_MT_metadata_submenu_{key}"
            if idname in registered:
                layout.menu(idname, text=definition.get("label", key))

        layout.separator()
        layout.operator("scenelink.clear_metadata", text="Clear All SceneLink Values").metadata_key = ""


def _draw_metadata_menu(self, _context):
    self.layout.separator()
    self.layout.menu("SCENELINK_MT_metadata_main", icon="MOD_PHYSICS")


def load_metadata(scene: bpy.types.Scene) -> dict:
    """
    Load metadata from scene custom properties.
    
    Returns dict with keys: asset_type, family, standard, role, ship_name,
    ship_part_kind, ship_section, export_path, limit_visible
    Default values are used if properties are not found.
    """
    try:
        metadata = {
            "asset_type": _meta_get(scene, "asset_type", "GENERAL"),
            "faction": _scene_faction(scene) or None,
            "name": _scene_name(scene) or None,
            "family": _scene_faction(scene) or None,
            "standard": _meta_get(scene, "standard", None) or None,
            "role": _meta_get(scene, "role", None) or None,
            "ship_name": _scene_name(scene) or None,
            "ship_part_kind": _meta_get(scene, "ship_part_kind", None) or None,
            "ship_section": _meta_get(scene, "ship_section", None) or None,
            "export_path": _meta_get(scene, "export_path", ""),
            "limit_visible": _meta_get(scene, "limit_visible", True),
        }
        logger.debug("Metadata loaded from scene")
        return metadata
    except Exception as e:
        logger.warning(f"Could not load metadata: {str(e)}")
        # Return sensible defaults if loading fails
        return {
            "asset_type": "GENERAL",
            "faction": None,
            "name": None,
            "family": None,
            "standard": None,
            "role": None,
            "ship_name": None,
            "ship_part_kind": None,
            "ship_section": None,
            "export_path": "",
            "limit_visible": True,
        }


_DYNAMIC_SUBMENU_CLASSES = []


def _unregister_metadata_submenus():
    for cls in reversed(_DYNAMIC_SUBMENU_CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass
    _DYNAMIC_SUBMENU_CLASSES.clear()


def refresh_metadata_menus():
    """(Re)register one object-metadata submenu per config customProperty."""
    if not hasattr(bpy.types, "Menu"):
        return
    _unregister_metadata_submenus()
    for key, definition in object_metadata_definitions().items():
        idname = f"SCENELINK_MT_metadata_submenu_{key}"

        def make_draw(k, d):
            def draw(self, context):
                layout = self.layout
                for val_key, val_label in d.get("values", {}).items():
                    op = layout.operator("scenelink.apply_metadata", text=f"Set {val_label}")
                    op.metadata_key = k
                    op.value = val_key

                layout.separator()
                op = layout.operator("scenelink.clear_metadata", text=f"Clear {d.get('label', k)}")
                op.metadata_key = k
            return draw

        cls = type(idname, (bpy.types.Menu,), {
            "bl_idname": idname,
            "bl_label": definition.get("label", key),
            "draw": make_draw(key, definition),
        })
        bpy.utils.register_class(cls)
        _DYNAMIC_SUBMENU_CLASSES.append(cls)


def register():
    """Register operator classes"""
    logger.debug("Registering operators...")
    bpy.utils.register_class(SCENELINK_OT_export_to_unity)
    bpy.utils.register_class(SCENELINK_OT_update_export_path)

    bpy.utils.register_class(SCENELINK_OT_apply_metadata)
    bpy.utils.register_class(SCENELINK_OT_clear_metadata)

    if hasattr(bpy.types, "Menu"):
        bpy.utils.register_class(SCENELINK_MT_metadata_main)

        refresh_metadata_menus()
        project_domain.add_listener(refresh_metadata_menus)

    if hasattr(bpy.types, "VIEW3D_MT_object"):
        bpy.types.VIEW3D_MT_object.append(_draw_metadata_menu)
    logger.debug("Operators registered")


def unregister():
    """Unregister operator classes"""
    logger.debug("Unregistering operators...")
    if hasattr(bpy.types, "VIEW3D_MT_object"):
        bpy.types.VIEW3D_MT_object.remove(_draw_metadata_menu)

    project_domain.remove_listener(refresh_metadata_menus)
    _unregister_metadata_submenus()

    if hasattr(bpy.types, "Menu"):
        bpy.utils.unregister_class(SCENELINK_MT_metadata_main)

    bpy.utils.unregister_class(SCENELINK_OT_clear_metadata)
    bpy.utils.unregister_class(SCENELINK_OT_apply_metadata)

    bpy.utils.unregister_class(SCENELINK_OT_update_export_path)
    bpy.utils.unregister_class(SCENELINK_OT_export_to_unity)
    logger.debug("Operators unregistered")

