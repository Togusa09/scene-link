"""
Scaffolding for asset types without a built-in scene template.

Creates the minimal scene layout the export panel reads:
    00_Reference  reference material, never exported
    01_Models     working models
    <collectionPath> of each of the asset type's part kinds, e.g. 90_Export:
                  with exportChildren, each child collection exports as one
                  FBX; with includeLooseObjects, objects placed directly in it
                  export as one FBX named after the .blend file

No bpy import: callers pass bpy.data.collections, so tests can pass a fake.
"""

BASE_COLLECTIONS = ("00_Reference", "01_Models")


def collection_paths(part_kinds: dict) -> list:
    """The distinct ``collectionPath`` values of an asset type's part kinds, in config order."""
    paths = []
    for kind in (part_kinds or {}).values():
        path = (kind.get("collectionPath") or "").strip()
        if path and path not in paths:
            paths.append(path)
    return paths


def _ensure_child(parent, name, collections_data, changed):
    collection = collections_data.get(name)
    if collection is None:
        collection = collections_data.new(name)
    if collection not in list(parent.children):
        parent.children.link(collection)
        changed.append(name)
    return collection


def populate_export_template(scene, collections_data, paths=()):
    """Ensure the base collections and each slash-separated path exist and are linked.

    Safe to run again on a scene that already has some or all of them.

    Args:
        scene: Blender scene to scaffold.
        collections_data: bpy.data.collections (passed in for testability).
        paths: collection paths such as "90_Export" or "90_Export/EXP_Piece".

    Returns:
        Names of the collections created or linked by this call, in order.
    """
    changed = []
    for name in BASE_COLLECTIONS:
        _ensure_child(scene.collection, name, collections_data, changed)
    for path in paths:
        parent = scene.collection
        for segment in [s for s in str(path).split("/") if s]:
            parent = _ensure_child(parent, segment, collections_data, changed)
    return changed
