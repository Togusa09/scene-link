"""Helpers for temporarily normalizing Blender export context state.

These utilities keep selection and visibility normalization separate from the
actual export policy logic so exporters can stay small and easier to reason
about.
"""

import bpy

from .scene_collections import iter_collections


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


def _layer_collection_path(root, target_collection):
    """The layer collections from ``root`` down to the one of ``target_collection``, or []."""
    if root.collection == target_collection:
        return [root]
    for child in root.children:
        path = _layer_collection_path(child, target_collection)
        if path:
            return [root] + path
    return []


def _override_visibility_for_export(context, export_collection):
    """Make a collection and everything in it visible and selectable, for the export.

    Returns the previous state for ``_restore_visibility_override``: a list of
    (owner, attribute, value), and the objects hidden in the view layer.
    """
    backup = {"attributes": [], "hidden_objects": []}
    if context is None or export_collection is None:
        return backup

    def show(owner, attribute):
        value = getattr(owner, attribute, False)
        if value:
            backup["attributes"].append((owner, attribute, value))

    layer_path = _layer_collection_path(context.view_layer.layer_collection, export_collection)
    for parent in layer_path[:-1]:
        show(parent, "hide_viewport")
        show(parent.collection, "hide_viewport")
    layer_collections = list(_iter_layer_collections_recursive(layer_path[-1] if layer_path else None))
    if any(layer_collection.exclude for layer_collection in layer_collections):
        # Excluding a collection excludes those below it too, so every state is kept, outermost first.
        backup["attributes"] += [(entry, "exclude", entry.exclude) for entry in layer_collections]
    for layer_collection in layer_collections:
        show(layer_collection, "hide_viewport")
    objects = {}
    for collection in iter_collections(export_collection):
        show(collection, "hide_viewport")
        for obj in collection.objects:
            objects.setdefault(obj.as_pointer(), obj)
    for obj in objects.values():
        show(obj, "hide_viewport")
        show(obj, "hide_select")

    for owner, attribute, _ in backup["attributes"]:
        setattr(owner, attribute, False)
    # Only now: an object in an excluded collection has no hidden state to read or set.
    for obj in objects.values():
        if obj.hide_get():
            backup["hidden_objects"].append(obj)
            obj.hide_set(False)
    return backup


def _restore_visibility_override(backup):
    """Undo ``_override_visibility_for_export``."""
    if not backup:
        return
    for obj in backup["hidden_objects"]:
        obj.hide_set(True)
    for owner, attribute, value in backup["attributes"]:
        setattr(owner, attribute, value)
