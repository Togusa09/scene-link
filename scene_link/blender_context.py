"""Helpers for temporarily normalizing Blender export context state.

These utilities keep selection and visibility normalization separate from the
actual export policy logic so exporters can stay small and easier to reason
about.
"""

import bpy


def _find_layer_collection_recursive(root_layer_collection, target_collection, visited=None):
    """Find the layer collection that wraps a target collection."""
    if root_layer_collection is None or target_collection is None:
        return None

    if visited is None:
        visited = set()

    layer_id = root_layer_collection.as_pointer()
    if layer_id in visited:
        return None
    visited.add(layer_id)

    try:
        if root_layer_collection.collection == target_collection:
            return root_layer_collection
    except Exception:
        pass

    for child in root_layer_collection.children:
        match = _find_layer_collection_recursive(child, target_collection, visited)
        if match is not None:
            return match

    return None


def _capture_selection_state(context):
    """Capture active object and selection for later restoration."""
    return {
        "active": context.view_layer.objects.active,
        "selected": list(context.selected_objects),
    }


def _restore_selection_state(context, state):
    """Restore active object and selection after temporary export selection."""
    if not state:
        return

    try:
        bpy.ops.object.select_all(action="DESELECT")
    except RuntimeError:
        pass

    for obj in state.get("selected", []):
        try:
            obj.select_set(True)
        except Exception:
            continue

    active_obj = state.get("active")
    if active_obj is not None:
        try:
            context.view_layer.objects.active = active_obj
        except Exception:
            pass


def _iter_layer_collections_recursive(root_layer_collection, visited=None):
    """Yield a layer collection subtree with cycle protection."""
    if root_layer_collection is None:
        return

    if visited is None:
        visited = set()

    layer_id = root_layer_collection.as_pointer()
    if layer_id in visited:
        return
    visited.add(layer_id)

    yield root_layer_collection
    for child in getattr(root_layer_collection, "children", []):
        yield from _iter_layer_collections_recursive(child, visited)


def _override_visibility_for_export(context, export_collection):
    """Temporarily force export collection visibility and inclusion in the view layer."""
    backup = {
        "objects": [],
        "collections": [],
        "layer_collections": [],
    }

    if context is None or export_collection is None:
        return backup

    seen_objects = set()
    seen_collections = set()

    for collection in _iter_collections_recursive(export_collection):
        collection_id = collection.as_pointer()
        if collection_id not in seen_collections:
            seen_collections.add(collection_id)
            try:
                backup["collections"].append({
                    "collection": collection,
                    "hide_viewport": getattr(collection, "hide_viewport", False),
                    "hide_render": getattr(collection, "hide_render", False),
                })
                if hasattr(collection, "hide_viewport"):
                    collection.hide_viewport = False
            except Exception:
                pass

        for obj in collection.objects:
            obj_id = obj.as_pointer()
            if obj_id in seen_objects:
                continue
            seen_objects.add(obj_id)
            try:
                backup["objects"].append({
                    "obj": obj,
                    "hide_viewport": getattr(obj, "hide_viewport", False),
                    "hide_select": getattr(obj, "hide_select", False),
                })
                if hasattr(obj, "hide_set"):
                    obj.hide_set(False)
                if hasattr(obj, "hide_select"):
                    obj.hide_select = False
            except Exception:
                pass

    try:
        layer_root = _find_layer_collection_recursive(context.view_layer.layer_collection, export_collection)
        if layer_root is not None:
            for layer_collection in _iter_layer_collections_recursive(layer_root):
                try:
                    backup["layer_collections"].append({
                        "layer_collection": layer_collection,
                        "exclude": getattr(layer_collection, "exclude", False),
                        "hide_viewport": getattr(layer_collection, "hide_viewport", False),
                    })
                    if hasattr(layer_collection, "exclude"):
                        layer_collection.exclude = False
                    if hasattr(layer_collection, "hide_viewport"):
                        layer_collection.hide_viewport = False
                except Exception:
                    pass
    except Exception:
        pass

    return backup


def _restore_visibility_override(backup):
    """Restore temporary visibility overrides made for export."""
    if not backup:
        return

    for entry in backup.get("layer_collections", []):
        layer_collection = entry.get("layer_collection")
        if layer_collection is None:
            continue
        try:
            if hasattr(layer_collection, "exclude"):
                layer_collection.exclude = entry.get("exclude", False)
            if hasattr(layer_collection, "hide_viewport"):
                layer_collection.hide_viewport = entry.get("hide_viewport", False)
        except Exception:
            pass

    for entry in backup.get("collections", []):
        collection = entry.get("collection")
        if collection is None:
            continue
        try:
            if hasattr(collection, "hide_viewport"):
                collection.hide_viewport = entry.get("hide_viewport", False)
            if hasattr(collection, "hide_render"):
                collection.hide_render = entry.get("hide_render", False)
        except Exception:
            pass

    for entry in backup.get("objects", []):
        obj = entry.get("obj")
        if obj is None:
            continue
        try:
            if hasattr(obj, "hide_set"):
                obj.hide_set(entry.get("hide_viewport", False))
            if hasattr(obj, "hide_select"):
                obj.hide_select = entry.get("hide_select", False)
        except Exception:
            pass


def _iter_collections_recursive(root_collection, visited=None):
    """Yield collections recursively while protecting against graph cycles."""
    if root_collection is None:
        return

    if visited is None:
        visited = set()

    collection_id = root_collection.as_pointer()
    if collection_id in visited:
        return
    visited.add(collection_id)

    yield root_collection
    for child in root_collection.children:
        yield from _iter_collections_recursive(child, visited)