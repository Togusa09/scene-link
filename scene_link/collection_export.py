"""Exporting one collection to one FBX file, as its part kind asks for.

The part kind's config entry decides what happens on the way: ``groupRoot``
puts several top-level objects under one empty, ``instanceMarkers`` replaces
collection instances with marker empties, ``pinManifest`` writes connector
sidecars, and the config's ``export.metadataSidecar`` a metadata file. Changes
to the scene are temporary and undone afterwards, also when the export fails.
"""

from __future__ import annotations

import json
import os
import re
from collections import Counter
from pathlib import Path
from typing import Any, NamedTuple, Optional

import bpy

from . import blender_context, connector_manifest_io, constants, logging_utils, metadata_props
from . import path_utils, project_domain, scene_collections
from . import fbx_settings as fbx_settings_utils
from .marker_utils import marker_utils

logger = logging_utils.get_logger("SceneLink")

METADATA_SIDECAR_SUFFIX = ".scenelink.json"
METADATA_SIDECAR_VERSION = 1


class ExportResult(NamedTuple):
    ok: bool
    error: str = ""
    warnings: tuple = ()


# ---------------------------------------------------------------------------
# Objects to export
# ---------------------------------------------------------------------------

def is_object_hidden(context: Any, obj: Any) -> bool:
    """True when the visibility filter leaves ``obj`` out."""
    try:
        return bool(obj.hide_get(view_layer=context.view_layer))
    except TypeError:
        return bool(obj.hide_get())


def collection_objects(context: Any, collection: Any, use_visible: bool, loose_only: bool = False) -> list:
    """The objects of a collection and those below it (or only its own), each once."""
    collected = {}
    for owner in [collection] if loose_only else scene_collections.iter_collections(collection):
        for obj in owner.objects:
            if use_visible and is_object_hidden(context, obj):
                continue
            collected.setdefault(obj.as_pointer(), obj)
    return list(collected.values())


def top_level_objects(objects: list) -> list:
    """The objects whose parent is not among ``objects``."""
    members = set(objects)
    return [obj for obj in objects if obj.parent is None or obj.parent not in members]


def select_objects(context: Any, objects: list) -> list:
    """Select exactly ``objects``. Returns the ones Blender refused to select."""
    try:
        bpy.ops.object.select_all(action="DESELECT")
    except RuntimeError:
        pass
    refused = []
    selected = []
    for obj in objects:
        try:
            obj.select_set(True)
            selected.append(obj)
        except RuntimeError:  # not in the view layer
            refused.append(obj)
    if selected:
        context.view_layer.objects.active = selected[0]
    return refused


# ---------------------------------------------------------------------------
# Temporary root
# ---------------------------------------------------------------------------

def create_group_root(collection: Any, objects: list) -> tuple[Any, list]:
    """Parent several top-level objects to a temporary ``<Collection>_Root`` empty.

    Returns ``(root, undo list)`` for ``remove_group_root``. With one object or
    none there is nothing to group. When every parented object hangs off the
    same object outside the export, the root takes that object's transform, so
    the parts keep their authored local rotations.
    """
    if len(objects) < 2:
        return None, []
    root = bpy.data.objects.new(f"{_plain_name(collection.name) or 'Export'}_Root", None)
    root.empty_display_type = "PLAIN_AXES"
    outside_parents = {obj.parent for obj in objects if obj.parent is not None}
    if len(outside_parents) == 1:
        root.matrix_world = next(iter(outside_parents)).matrix_world.copy()
    collection.objects.link(root)

    undo = []
    for obj in objects:
        world = obj.matrix_world.copy()
        undo.append((obj, obj.parent, obj.parent_type, obj.parent_bone, obj.matrix_parent_inverse.copy(), obj.matrix_basis.copy()))
        obj.parent = root
        obj.parent_type = "OBJECT"
        obj.matrix_world = world
    return root, undo


def remove_group_root(root: Any, undo: list) -> None:
    for obj, parent, parent_type, parent_bone, parent_inverse, basis in undo:
        obj.parent = parent
        if parent is not None:
            obj.parent_type = parent_type
            if parent_type == "BONE":
                obj.parent_bone = parent_bone
        obj.matrix_parent_inverse = parent_inverse
        obj.matrix_basis = basis
    if root is not None:
        bpy.data.objects.remove(root, do_unlink=True)


# ---------------------------------------------------------------------------
# Instance markers
# ---------------------------------------------------------------------------

def _plain_name(name: str) -> str:
    text = scene_collections.base_name(name).strip().replace(" ", "_")
    return "_".join(piece for piece in text.split("_") if piece)


def is_collection_instance(obj: Any) -> bool:
    return getattr(obj, "instance_type", None) == "COLLECTION" and getattr(obj, "instance_collection", None) is not None


_FOLDER_PREFIX_RE = re.compile(r"^(?:EXP|\d+)_", re.IGNORECASE)


def _is_linked(*datablocks: Any) -> bool:
    return any(
        getattr(block, "library", None) is not None or getattr(block, "override_library", None) is not None
        for block in datablocks
    )


def _stored_part_kind(collection: Any, kinds: dict) -> Optional[str]:
    """The part kind in the collection's ``export_part_kind`` custom property, if the asset type has it."""
    value = str(collection.get("export_part_kind") or "").strip().upper()
    return value if value in kinds else None


def _part_kind_from_scene(scene_root: Any, collection: Any, kinds: dict) -> Optional[str]:
    """The part kind whose folder holds ``collection``, the nearest folder first.

    A folder is a part kind's ``collectionPath`` collection, or one named after
    the part kind with a number or ``EXP_`` in front (``03_Modules``).
    """
    for ancestor in reversed(scene_collections.ancestry(scene_root, collection)):
        for key, kind in kinds.items():
            if scene_collections.same_name(ancestor.name, scene_collections.split_path(kind["collectionPath"])[-1]):
                return key
        folder = _FOLDER_PREFIX_RE.sub("", ancestor.name, count=1)
        if folder != ancestor.name:
            for key in kinds:
                if folder.upper().startswith(key):
                    return key

    # An authoring collection whose export collection has the same name.
    token = path_utils.collection_filename_token(collection.name).lower()
    for key, kind in kinds.items():
        folder = scene_collections.find_collection_path(scene_root, kind["collectionPath"])
        if folder is not None and kind.get("exportChildren"):
            if any(path_utils.collection_filename_token(child.name).lower() == token for child in folder.children):
                return key
    return None


def _is_export_item(scene_root: Any, collection: Any, kind: dict) -> bool:
    folder = scene_collections.find_collection_path(scene_root, kind["collectionPath"])
    if folder is None:
        return False
    items = folder.children if kind.get("exportChildren") else [folder]
    return any(item.as_pointer() == collection.as_pointer() for item in items)


def marker_token(scene_root: Any, asset_type: str, collection: Any, metadata: dict, linked: bool = False) -> str:
    """The token of the part a collection instance stands for: ``Prefab_<token>_<index>``.

    It is the token that part's own file has (``path_utils.part_token``), so
    the engine finds it. Collections linked from another file say which part
    kind they are in an ``export_part_kind`` custom property; for others the
    place in the scene decides, and that property is the fallback. A
    collection of no known part kind is named as a Generic part is.
    """
    kinds = project_domain.part_kinds(asset_type)
    stored = _stored_part_kind(collection, kinds)
    key = (stored if linked else None) or _part_kind_from_scene(scene_root, collection, kinds) or stored
    if key is None:
        return path_utils.collection_filename_token(collection.name)
    token = path_utils.part_token(asset_type, key, collection.name, metadata)
    section = path_utils.section_from_collection_name(asset_type, key, collection.name)
    # A file name without the collection in it can't tell two collections apart.
    if section.lower() not in token.lower() and not _is_export_item(scene_root, collection, kinds[key]):
        token = f"{token}_{section}"
    return token


def create_instance_markers(context: Any, collection: Any, objects: list, asset_type: str, metadata: dict) -> list:
    """Marker empties for the collection instances among ``objects``, linked to ``collection``.

    Includes instances that Geometry Nodes' Instance on Points makes.
    """
    prefix = project_domain.conventions()["prefabMarkerPrefix"]
    scene_root = context.scene.collection
    placements = [
        (obj.instance_collection, obj.matrix_world.copy(), _is_linked(obj, obj.instance_collection))
        for obj in objects
        if is_collection_instance(obj)
    ]
    placements += [
        (instanced, matrix, _is_linked(instanced))
        for instanced, matrix in marker_utils.instance_on_points_placements(context, objects)
    ]
    counts: Counter = Counter()
    markers = []
    for instanced, matrix, linked in placements:
        token = marker_token(scene_root, asset_type, instanced, metadata, linked)
        counts[token] += 1
        marker = bpy.data.objects.new(f"{prefix}{token}_{counts[token]}", None)
        marker.empty_display_type = "ARROWS"
        marker.matrix_world = matrix
        collection.objects.link(marker)
        markers.append(marker)
    return markers


# ---------------------------------------------------------------------------
# Sidecar files
# ---------------------------------------------------------------------------

_INSTANCE_SUFFIX_RE = re.compile(r"(?:\.[0-9]{3}|_[0-9]+)$")


def object_properties(obj: Any) -> dict:
    """An object's ``customProperties`` values by config key, falling back to its name's token."""
    result = {}
    for key, prop in project_domain.active().get("customProperties", {}).items():
        value = None
        for name in (project_domain.property_key(key), *project_domain.legacy_property_keys(key)):
            value = obj.get(name)
            if value is not None:
                break
        if value is None:
            stem = _INSTANCE_SUFFIX_RE.sub("", obj.name).upper()
            tokens = project_domain.name_tokens(prop.get("definition", key))
            matches = [entry for entry, token in tokens.items() if stem.endswith(token.upper())]
            value = max(matches, key=lambda entry: len(tokens[entry])) if matches else None
        if value is not None and value != "":
            result[key] = value if isinstance(value, (bool, int, float, str)) else str(value)
    return result


def build_metadata_sidecar(filepath: str, asset_type: str, part_kind: str, collection_name: str, metadata: dict, objects: list) -> dict:
    """What the metadata sidecar holds. No times or absolute paths: the same export gives the same file."""
    fields = {}
    for field, value in metadata.items():
        if value is None or str(value).strip() == "":
            continue
        fields[field] = {"value": project_domain.resolve_alias(field, value), "label": project_domain.display_value(field, value)}
    properties = {obj.name: object_properties(obj) for obj in objects}
    return {
        "formatVersion": METADATA_SIDECAR_VERSION,
        "project": project_domain.active()["project"]["name"],
        "file": os.path.basename(filepath),
        "assetType": asset_type,
        "partKind": part_kind,
        "collection": collection_name,
        "metadata": fields,
        "objects": {name: properties[name] for name in sorted(properties) if properties[name]},
    }


def write_metadata_sidecar(filepath: str, content: dict) -> str:
    path = str(Path(filepath).with_suffix(METADATA_SIDECAR_SUFFIX))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(content, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    return path


def _pin_definitions(scene_root: Any, path: str, name: str) -> Any:
    """The collection a pin manifest reads, or any of the same name below the path's first folder."""
    found = scene_collections.find_collection_path(scene_root, path.format_map({"name": _plain_name(name) or name}))
    if found is None:
        segments = scene_collections.split_path(path)
        found = scene_collections.find_collection(
            scene_collections.find_collection(scene_root, segments[0]), segments[-1]
        )
    return found


def _write_pin_manifest(context: Any, manifest: dict, filepath: str, part_kind: str, collection: Any, metadata: dict, objects: list) -> None:
    name = str(metadata.get("name") or "")
    source = _pin_definitions(context.scene.collection, manifest["definitions"], name) if "definitions" in manifest else None
    # AssetType is the connector's side ("PLUG"): Space1's Unity importer reads it that way.
    connector_manifest_io.write_connector_sidecars(
        asset_type=part_kind,
        export_path=filepath,
        faction=metadata.get("faction") or "",
        role=metadata.get("role") or "",
        standard=metadata.get("standard") or "",
        connector_id=name or collection.name,
        head_name=Path(filepath).stem,
        source_collection=source,
        source_objects=objects if source is None else None,
        mirror_pin_x=bool(manifest.get("mirror", False)),
    )


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------

def run_fbx_export(filepath: str, use_selection: bool, use_visible: bool) -> None:
    """Call Blender's FBX exporter with the add-on's settings, creating the folder. Raises on failure."""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    valid = {prop.identifier for prop in bpy.ops.export_scene.fbx.get_rna_type().properties}
    if use_selection and "use_selection" not in valid:
        raise RuntimeError("this Blender's FBX exporter can't export only the selected objects")
    settings, dropped = fbx_settings_utils.build_export_settings(
        constants.FBX_EXPORT_SETTINGS, valid, filepath, use_selection=use_selection, use_visible=use_visible
    )
    if dropped:
        logger.debug("FBX settings this Blender doesn't have: " + ", ".join(sorted(dropped)))
    bpy.ops.export_scene.fbx(**settings)
    if not os.path.isfile(filepath):
        raise RuntimeError("Blender reported success but wrote no file")


def export_collection(
    context: Any,
    collection: Any,
    filepath: str,
    *,
    asset_type: str,
    part_kind: str,
    metadata: Optional[dict] = None,
    use_visible: bool = False,
    loose_only: bool = False,
) -> ExportResult:
    """Export a collection with everything below it, or only its own objects, to ``filepath``.

    Without ``use_visible``, hidden objects and collections are exported too.
    """
    kind = project_domain.part_kind(asset_type, part_kind) or {}
    metadata = dict(metadata or {})
    objects = collection_objects(context, collection, use_visible, loose_only)
    if not objects:
        return ExportResult(False, f"No {'visible ' if use_visible else ''}objects in collection '{collection.name}'")

    warnings = []
    markers: list = []
    root, root_undo = None, []
    selection = blender_context._capture_selection_state(context)
    visibility = None if use_visible else blender_context._override_visibility_for_export(context, collection)
    try:
        context.view_layer.update()  # world matrices of objects that were hidden until now
        exported = objects
        if kind.get("instanceMarkers"):
            markers = create_instance_markers(context, collection, objects, asset_type, metadata)
            exported = [obj for obj in objects if not is_collection_instance(obj)]
        if kind.get("groupRoot"):
            root, root_undo = create_group_root(collection, top_level_objects(objects))
        everything = exported + markers + ([root] if root is not None else [])
        refused = select_objects(context, everything)
        if len(refused) == len(everything):
            if use_visible:
                return ExportResult(False, f"No visible objects in collection '{collection.name}'")
            return ExportResult(False, f"No object in collection '{collection.name}' could be selected")
        if refused:
            warnings.append(f"left out, because they are not in the view layer: {', '.join(obj.name for obj in refused)}")
        run_fbx_export(filepath, use_selection=True, use_visible=use_visible)

        if "pinManifest" in kind:
            _write_pin_manifest(context, kind["pinManifest"], filepath, part_kind, collection, metadata, objects)
        if project_domain.metadata_sidecar_enabled():
            content = build_metadata_sidecar(filepath, asset_type, part_kind, collection.name, metadata, exported)
            write_metadata_sidecar(filepath, content)
    except (OSError, RuntimeError) as exc:
        return ExportResult(False, str(exc).strip(), tuple(warnings))
    finally:
        for marker in markers:
            bpy.data.objects.remove(marker, do_unlink=True)
        remove_group_root(root, root_undo)
        blender_context._restore_selection_state(context, selection)
        blender_context._restore_visibility_override(visibility)
    return ExportResult(True, "", tuple(warnings))


# ---------------------------------------------------------------------------
# Scene metadata
# ---------------------------------------------------------------------------

def scene_metadata(scene: Any, asset_type: str) -> dict:
    """The scene's value for every metadata field the asset type uses, by field key; '' when unset."""
    older_keys = {"name": "ship_name", "faction": "family"}
    metadata = {}
    for field in project_domain.asset_fields(asset_type):
        value = metadata_props.get(scene, field, "")
        if not value and field in older_keys:
            value = metadata_props.get(scene, older_keys[field], "")
        metadata[field] = value.strip() if isinstance(value, str) else value
    return metadata
