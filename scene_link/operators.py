from .common import _PART_KIND_PREFIXES, _sanitize_collection_token, _strip_blender_numeric_suffix
from .marker_utils.marker_utils import _synthesize_instance_on_elements_markers
# --- Robust ancestry walk for part kind inference ---
def _find_collection_path_from_root(root_collection, target_collection):
    """Return the path (list of collections) from root_collection to target_collection, or None if not found."""
    stack = [(root_collection, [root_collection])]
    target_ptr = target_collection.as_pointer()
    while stack:
        current, path = stack.pop()
        if current.as_pointer() == target_ptr:
            return path
        for child in getattr(current, 'children', []):
            stack.append((child, path + [child]))
    return None

# --- Marker Naming Improvements ---


def _infer_part_kind_for_instance(obj, export_collection, preferred_part_kind=None):
    """Infer the part kind for a collection instance by walking up the collection tree."""
    # Infer from the ancestry of the source collection (instance_collection)
    logger.debug(f"[MarkerNaming] Inferring part kind for instance: obj={getattr(obj, 'name', None)}, instance_collection={getattr(getattr(obj, 'instance_collection', None), 'name', None)}")
    instance_collection = getattr(obj, "instance_collection", None)
    if instance_collection is None:
        logger.debug("[MarkerNaming] No instance_collection found on object; returning None for part kind.")
        return None
    import bpy
    scene_root = getattr(getattr(bpy.context, 'scene', None), 'collection', None)
    if scene_root is None:
        logger.warning("[MarkerNaming] Could not get bpy.context.scene.collection; falling back to export_collection parent chain.")
        scene_root = export_collection
        while getattr(scene_root, 'parent', None) is not None:
            scene_root = scene_root.parent
    # Find the path from scene root to the instanced collection
    path = _find_collection_path_from_root(scene_root, instance_collection)
    if path is None:
        logger.debug("[MarkerNaming] Could not find path from scene root to instance_collection; returning None.")
        return None
    # If caller provided a preferred part kind (e.g., from resolved export collection),
    # scan the ancestry for that kind first so the export context is respected.
    if preferred_part_kind:
        pref = (preferred_part_kind or "").strip().upper()
        if pref in _PART_KIND_PREFIXES:
            for col in reversed(path):
                name = getattr(col, "name", "").strip().upper()
                logger.debug(f"[MarkerNaming] Checking collection in scene path for preferred kind {pref}: {name}")
                # Accept both EXP_KIND and NN_KIND (e.g., 05_TURRET)
                if name.startswith(f"EXP_{pref}") or name.startswith(f"0{list(_PART_KIND_PREFIXES.keys()).index(pref)+1}_{pref}"):
                    logger.info(f"[MarkerNaming] Part kind inferred as {pref} from collection: {name}")
                    return pref
            logger.debug(f"[MarkerNaming] Preferred part kind {pref} not found in ancestry; deferring to caller fallback.")
            return None

    # Walk the path from leaf to root, preferring leaf-most (most specific) markers
    for col in reversed(path):
        name = getattr(col, "name", "").strip().upper()
        logger.debug(f"[MarkerNaming] Checking collection in scene path (leaf->root): {name}")
        for kind in _PART_KIND_PREFIXES:
            if name.startswith(f"EXP_{kind}") or name.startswith(f"0{list(_PART_KIND_PREFIXES.keys()).index(kind)+1}_{kind}"):
                logger.info(f"[MarkerNaming] Part kind inferred as {kind} from collection: {name}")
                return kind
    logger.debug("[MarkerNaming] No part kind found in scene path; returning None.")
    # Fallback: None (caller may use scene-level metadata)
    return None

"""
Operators for the SceneLink Blender add-on.
Implements the FBX export operator and metadata persistence.
"""

import bpy
import os
import re
import math
import mathutils
from pathlib import Path
from . import constants
from . import blender_context
from . import fbx_settings as fbx_settings_utils
from . import path_utils
from . import spacecraft_template
from . import template_input
from . import logging_utils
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


def _meta_has(scene, key):
    return metadata_props.has(scene, key)


def _meta_delete(scene, key):
    metadata_props.delete(scene, key)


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


def _find_collection_recursive(root_collection, collection_name, visited=None):
    """Find a collection by name under a root collection recursively."""
    if root_collection is None:
        return None

    if visited is None:
        visited = set()

    collection_id = root_collection.as_pointer()
    if collection_id in visited:
        return None
    visited.add(collection_id)

    if root_collection.name == collection_name:
        return root_collection

    for child in root_collection.children:
        match = _find_collection_recursive(child, collection_name, visited)
        if match is not None:
            return match

    return None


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


def _sanitize_collection_token(value):
    """Normalize freeform text token used in collection name resolution."""
    if not value:
        return ""
    token = str(value).strip().replace(" ", "_")
    return "_".join([segment for segment in token.split("_") if segment])


def _strip_blender_numeric_suffix(token):
    """Strip Blender auto-uniqueness suffixes like '.001' from a token."""
    if not token:
        return token

    match = re.match(r"^(?P<base>.+)\.(?P<index>[0-9]{3})$", token)
    if not match:
        return token

    base = _sanitize_collection_token(match.group("base"))
    return base or token


def _extract_section_from_export_collection_name(collection_name, ship_part_kind):
    """Extract a DECK/MODULE section token from EXP_* collection name."""
    if not collection_name:
        return None

    part_kind = (ship_part_kind or "").strip().upper()
    if part_kind == "DECK":
        match = re.match(r"^EXP_Deck_(.+)$", collection_name, flags=re.IGNORECASE)
    elif part_kind == "MODULE":
        match = re.match(r"^EXP_Module_(.+)$", collection_name, flags=re.IGNORECASE)
    else:
        return None

    if not match:
        return None

    section = _strip_blender_numeric_suffix(_sanitize_collection_token(match.group(1)))
    return section or None


def _extract_plain_section_from_group_leaf(collection_name):
    """Extract a section token from grouped EXP_* leaf collection names.

    Grouped leaf collections may be either plain (`Section`) or prefixed
    (`EXP_Section`) to avoid Blender global collection-name collisions.
    """
    section = _strip_blender_numeric_suffix(_sanitize_collection_token(collection_name))
    if not section:
        return None

    if section.startswith("EXP_"):
        section = _sanitize_collection_token(section[len("EXP_"):])

    return section


def _find_export_group_collection(export_root, group_name):
    """Find a grouped EXP_* parent collection under 90_Export."""
    if export_root is None or not group_name:
        return None

    for collection in _iter_collections_recursive(export_root):
        if collection.name.lower() == group_name.lower():
            return collection

    return None


def _find_grouped_export_leaf(export_root, group_name, leaf_name):
    """Find plain section leaf collection under a grouped EXP_* parent."""
    if export_root is None:
        return None

    group_collection = _find_export_group_collection(export_root, group_name)
    if group_collection is None:
        return None

    target_leaf = _strip_blender_numeric_suffix(_sanitize_collection_token(leaf_name))
    if not target_leaf:
        return None

    prefixed_target_leaf = f"EXP_{target_leaf}"

    for child in group_collection.children:
        child_name = _strip_blender_numeric_suffix(_sanitize_collection_token(child.name))
        if child_name.lower() in {
            target_leaf.lower(),
            prefixed_target_leaf.lower(),
        }:
            return child

    return None


def _extract_section_from_template_collection_name(collection_name, ship_part_kind):
    """Extract a DECK/MODULE section token from scaffold collection name."""
    if not collection_name:
        return None

    normalized_name = _strip_blender_numeric_suffix(_sanitize_collection_token(collection_name))
    if not normalized_name:
        return None

    part_kind = (ship_part_kind or "").strip().upper()
    if part_kind == "DECK":
        # Standard scaffold convention: Deck_01_Bridge
        # Tolerant fallback: Deck_Bridge
        numbered_match = re.match(r"^Deck_([0-9]+)_(.+)$", normalized_name, flags=re.IGNORECASE)
        if numbered_match:
            deck_index = _sanitize_collection_token(numbered_match.group(1))
            deck_name = _sanitize_collection_token(numbered_match.group(2))
            if deck_index and deck_name:
                return f"{deck_index}_{deck_name}"
            return None

        match = re.match(r"^Deck_(.+)$", normalized_name, flags=re.IGNORECASE)
    elif part_kind == "MODULE":
        # Standard scaffold convention: Module_Airlock_Main
        # Current authoring also commonly uses plain top-level names under 03_Modules.
        match = re.match(r"^Module_(.+)$", normalized_name, flags=re.IGNORECASE)
        if match:
            section = _sanitize_collection_token(match.group(1))
            return section or None

        return normalized_name
    else:
        return None

    if not match:
        return None

    section = _sanitize_collection_token(match.group(1))
    return section or None


def discover_ship_sections(scene, ship_part_kind):
    """Discover section candidates from a standard spacecraft scene template.

    Returns:
        dict: {
            "sections": list[str],
            "source": "EXP" | "TEMPLATE" | "NONE" | "UNSUPPORTED",
        }
    """
    part_kind = (ship_part_kind or "").strip().upper()
    if part_kind not in {"DECK", "MODULE"}:
        return {"sections": [], "source": "UNSUPPORTED"}

    scene_root = getattr(scene, "collection", None)
    if scene_root is None:
        return {"sections": [], "source": "NONE"}

    export_root = _find_collection_recursive(scene_root, "90_Export")
    exp_sections = set()
    if export_root is not None:
        for collection in _iter_collections_recursive(export_root):
            section = _extract_section_from_export_collection_name(collection.name, part_kind)
            if section:
                exp_sections.add(section)

        # Grouped format under 90_Export:
        #   EXP_Deck/<Section>
        #   EXP_Module/<Section>
        group_name = "EXP_Deck" if part_kind == "DECK" else "EXP_Module"
        grouped_parent = _find_export_group_collection(export_root, group_name)
        if grouped_parent is not None:
            for child in grouped_parent.children:
                section = _extract_plain_section_from_group_leaf(child.name)
                if part_kind == "DECK" and section and section.startswith("Deck_"):
                    section = _sanitize_collection_token(section[len("Deck_"):])
                elif part_kind == "MODULE" and section and section.startswith("Module_"):
                    section = _sanitize_collection_token(section[len("Module_"):])
                if section:
                    exp_sections.add(section)

    if exp_sections:
        return {"sections": sorted(exp_sections), "source": "EXP"}

    template_root_name = "02_Decks" if part_kind == "DECK" else "03_Modules"
    template_root = _find_collection_recursive(scene_root, template_root_name)
    template_sections = set()
    if template_root is not None:
        # Template suggestions should come from top-level deck/module collections,
        # not nested authoring child collections (Interior/Structure/Openings/etc.).
        for collection in template_root.children:
            section = _extract_section_from_template_collection_name(collection.name, part_kind)
            if section:
                template_sections.add(section)

    if template_sections:
        return {"sections": sorted(template_sections), "source": "TEMPLATE"}

    return {"sections": [], "source": "NONE"}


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


def _expected_export_collection_name(ship_part_kind, ship_section):
    """Resolve expected EXP_* collection name for spacecraft metadata."""
    part_kind = (ship_part_kind or "").strip().upper()
    section = _sanitize_collection_token(ship_section)

    if part_kind == "HULL":
        return "EXP_Ship_Hull"

    if part_kind == "DECK":
        if not section:
            return None
        if section.startswith("Deck_"):
            return f"EXP_{section}"
        if section.startswith("EXP_Deck_"):
            return section
        return f"EXP_Deck_{section}"

    if part_kind == "MODULE":
        if not section:
            return None
        if section.startswith("Module_"):
            return f"EXP_{section}"
        if section.startswith("EXP_Module_"):
            return section
        return f"EXP_Module_{section}"

    if section:
        if section.startswith("EXP_"):
            return section
        return f"EXP_{section}"

    return None


def _normalize_prefab_token_for_part_kind(token, ship_part_kind):
    """Normalize marker token to align with spacecraft part naming conventions."""
    normalized = _sanitize_collection_token(token)
    if not normalized:
        return None

    part_kind = (ship_part_kind or "").strip().upper()
    if part_kind == "MODULE" and not normalized.startswith("Module_"):
        return f"Module_{normalized}"
    if part_kind == "DECK" and not normalized.startswith("Deck_"):
        return f"Deck_{normalized}"

    return normalized


def _resolve_export_collection(scene, ship_part_kind, ship_section):
    """Find the relevant EXP_* collection under 90_Export for current metadata."""
    export_root = _find_collection_recursive(scene.collection, "90_Export")
    if export_root is None:
        return None, "Collection 90_Export not found in scene."

    part_kind = (ship_part_kind or "").strip().upper()
    section = _sanitize_collection_token(ship_section)

    if part_kind == "HULL":
        grouped_hull = _find_grouped_export_leaf(export_root, "EXP_Hull", "Ship_Hull")
        if grouped_hull is not None:
            return grouped_hull, None

        # Legacy flat fallback.
        legacy_hull = _find_collection_recursive(export_root, "EXP_Ship_Hull")
        if legacy_hull is not None:
            return legacy_hull, None

        return None, "Expected export collection not found: EXP_Hull/Ship_Hull (fallback: EXP_Ship_Hull)"

    if part_kind in {"DECK", "MODULE"} and not section:
        return None, "Could not resolve export collection name from Export Part Kind and Section."

    if part_kind == "DECK":
        grouped_deck = _find_grouped_export_leaf(export_root, "EXP_Deck", section)
        if grouped_deck is not None:
            return grouped_deck, None

        legacy_deck = _find_collection_recursive(export_root, f"EXP_Deck_{section}")
        if legacy_deck is not None:
            return legacy_deck, None

        return None, f"Expected export collection not found: EXP_Deck/{section} (fallback: EXP_Deck_{section})"

    if part_kind == "MODULE":
        grouped_module = _find_grouped_export_leaf(export_root, "EXP_Module", section)
        if grouped_module is not None:
            return grouped_module, None

        legacy_module = _find_collection_recursive(export_root, f"EXP_Module_{section}")
        if legacy_module is not None:
            return legacy_module, None

        return None, f"Expected export collection not found: EXP_Module/{section} (fallback: EXP_Module_{section})"

    target_collection_name = _expected_export_collection_name(ship_part_kind, ship_section)
    if not target_collection_name:
        return None, "Could not resolve export collection name from Export Part Kind and Section."

    target = _find_collection_recursive(export_root, target_collection_name)
    if target is None:
        return None, f"Expected export collection not found: {target_collection_name}"

    return target, None


def _is_object_hidden(context, obj):
    """Return True when object should be treated as hidden for export filtering."""
    try:
        return bool(obj.hide_get(view_layer=context.view_layer))
    except TypeError:
        return bool(obj.hide_get())


def _collect_collection_objects(context, export_collection, include_hidden):
    """Collect unique objects recursively from an export collection."""
    collected = []
    seen = set()
    stack = [export_collection]
    visited_collections = set()

    while stack:
        collection = stack.pop()
        collection_id = collection.as_pointer()
        if collection_id in visited_collections:
            continue
        visited_collections.add(collection_id)

        for child in collection.children:
            stack.append(child)

        for obj in collection.objects:
            obj_id = obj.as_pointer()
            if obj_id in seen:
                continue

            if not include_hidden and _is_object_hidden(context, obj):
                continue

            seen.add(obj_id)
            collected.append(obj)

    return collected


def _resolve_collection_export_objects(context, export_collection, use_visible=False):
    """Resolve the object set that should be exported from a collection subtree.

    The caller chooses whether hidden objects should be included by toggling
    use_visible. This keeps the collection filtering policy in one place while
    leaving FBX operator configuration separate.
    """
    if export_collection is None:
        return [], "Target collection not found"

    export_objects = _collect_collection_objects(
        context,
        export_collection,
        include_hidden=not bool(use_visible),
    )
    if not export_objects:
        return [], f"No exportable objects in collection '{export_collection.name}'"

    return export_objects, ""


def _find_top_level_export_objects(export_objects):
    """Return objects whose parent is not part of the export set.

    Blender collections are not transform nodes in FBX. If a collection contains
    multiple root-level objects, Unity imports them as siblings without a common
    authored root. Identifying top-level objects lets us temporarily parent them
    to a synthetic root for export.
    """
    object_set = set(export_objects)
    top_level = []
    for obj in export_objects:
        parent = getattr(obj, "parent", None)
        if parent is None or parent not in object_set:
            top_level.append(obj)
    return top_level


def _to_deg_tuple(euler):
    """Convert a Blender Euler (radians) to rounded degree tuple for logging."""
    if euler is None:
        return None
    return tuple(round(math.degrees(v), 3) for v in euler)


def _safe_world_euler_deg(obj):
    """Best-effort world euler in degrees for diagnostics."""
    try:
        return _to_deg_tuple(obj.matrix_world.to_euler())
    except Exception:
        return None


def _log_transform_snapshot(stage, objects, max_items=12):
    """Log a bounded transform snapshot to trace rotation drift across export stages."""
    if not objects:
        logger.info(f"[TransformDiag][{stage}] no objects")
        return

    sorted_objects = sorted(
        [obj for obj in objects if obj is not None],
        key=lambda obj: getattr(obj, "name", ""),
    )
    sample = sorted_objects[:max_items]
    logger.info(
        f"[TransformDiag][{stage}] objects={len(sorted_objects)} sample={len(sample)} max_items={max_items}"
    )
    for obj in sample:
        parent = getattr(obj, "parent", None)
        logger.info(
            f"[TransformDiag][{stage}] obj='{getattr(obj, 'name', '<unnamed>')}' "
            f"parent='{getattr(parent, 'name', '<none>') if parent else '<none>'}' "
            f"localEulerDeg={_to_deg_tuple(getattr(obj, 'rotation_euler', None))} "
            f"worldEulerDeg={_safe_world_euler_deg(obj)} "
            f"localPos={tuple(round(v, 4) for v in getattr(obj, 'location', (0.0, 0.0, 0.0)))} "
            f"worldPos={tuple(round(v, 4) for v in getattr(getattr(obj, 'matrix_world', None), 'translation', (0.0, 0.0, 0.0)))}"
        )


def _create_temporary_export_root(export_collection, top_level_objects):
    """Create a temporary Empty root and parent top-level export objects to it.

    Returns:
        tuple[Object|None, list[dict]]: (root_empty, reparent_backup)
    """
    if export_collection is None:
        return None, []

    if len(top_level_objects) <= 1:
        return None, []

    base_name = _strip_blender_numeric_suffix(_sanitize_collection_token(export_collection.name))
    root_name = f"{base_name or 'Export'}_Root"

    # If all top-level objects share the same external parent (outside export set),
    # anchor the synthetic root to that parent's world transform. This preserves
    # authored local rotations instead of baking the external parent transform
    # into every child under the temporary *_Root.
    shared_external_parent = None
    external_parents = {
        getattr(obj, "parent", None)
        for obj in top_level_objects
        if getattr(obj, "parent", None) is not None
    }
    if len(external_parents) == 1:
        shared_external_parent = next(iter(external_parents))
    logger.info(
        f"[TransformDiag][TempRoot] external_parent_count={len(external_parents)} "
        f"shared_external_parent='{getattr(shared_external_parent, 'name', '<none>') if shared_external_parent else '<none>'}'"
    )

    try:
        root_empty = bpy.data.objects.new(root_name, None)
        root_empty.empty_display_type = "PLAIN_AXES"
        if shared_external_parent is not None:
            root_empty.matrix_world = shared_external_parent.matrix_world.copy()
            logger.debug(
                f"Temporary export root '{root_name}' anchored to shared external parent "
                f"'{getattr(shared_external_parent, 'name', '<unnamed>')}'."
            )
        else:
            root_empty.location = (0.0, 0.0, 0.0)
            root_empty.rotation_euler = (0.0, 0.0, 0.0)
            root_empty.scale = (1.0, 1.0, 1.0)
        export_collection.objects.link(root_empty)
    except Exception as e:
        logger.warning(f"Could not create temporary export root for '{export_collection.name}': {e}")
        return None, []

    backup = []
    for obj in top_level_objects:
        if obj is root_empty:
            continue

        try:
            state = {
                "obj": obj,
                "parent": getattr(obj, "parent", None),
                "parent_type": getattr(obj, "parent_type", "OBJECT"),
                "parent_bone": getattr(obj, "parent_bone", ""),
                "matrix_parent_inverse": obj.matrix_parent_inverse.copy(),
                "matrix_world": obj.matrix_world.copy(),
            }
            backup.append(state)

            # Reparent while preserving world transform.
            obj.parent = root_empty
            obj.parent_type = "OBJECT"
            obj.parent_bone = ""
            obj.matrix_world = state["matrix_world"]
        except Exception as e:
            logger.warning(f"Could not parent '{getattr(obj, 'name', '<unnamed>')}' to temporary root: {e}")

    logger.info(
        f"Temporary export root created: {root_empty.name} | "
        f"Top-level objects reparented: {len(backup)}"
    )
    return root_empty, backup


def _restore_temporary_export_root(root_empty, backup):
    """Restore original parenting and remove synthetic export root."""
    for state in backup or []:
        obj = state.get("obj")
        if obj is None:
            continue

        try:
            obj.parent = state.get("parent")
            if obj.parent is not None:
                obj.parent_type = state.get("parent_type", "OBJECT")
                if obj.parent_type == "BONE":
                    obj.parent_bone = state.get("parent_bone", "")
            obj.matrix_parent_inverse = state.get("matrix_parent_inverse", obj.matrix_parent_inverse)
            obj.matrix_world = state.get("matrix_world", obj.matrix_world)
        except Exception as e:
            logger.debug(f"Could not restore parent for '{getattr(obj, 'name', '<unnamed>')}': {e}")

    if root_empty is not None:
        try:
            bpy.data.objects.remove(root_empty, do_unlink=True)
        except Exception as e:
            logger.debug(f"Could not remove temporary export root '{getattr(root_empty, 'name', '<unnamed>')}': {e}")


def _token_from_collection_instance(obj):
    """Derive a Prefab_* marker token from a collection instance object.

    Returns the sanitized collection name as the token, or None if obj is not
    a valid collection instance.
    """
    if obj is None or getattr(obj, "instance_type", None) != "COLLECTION":
        return None
    instance_collection = getattr(obj, "instance_collection", None)
    if instance_collection is None:
        return None
    token = _sanitize_collection_token(instance_collection.name)
    return _strip_blender_numeric_suffix(token) or None


def _synthesize_prefab_marker_empties(export_collection, instance_objs, ship_part_kind=None):
    """Create temporary Prefab_<Token> Empty objects for each collection instance.

    Improved: Infers marker type (part_kind) by:
      1. Scene ancestry of the instanced collection (preferred)
      2. Matching export collection under 90_Export (fallback)
      3. Parent export_collection's type (last resort)
    """
    logger.info(f"[MarkerNaming] Synthesizing prefab marker empties: export_collection={getattr(export_collection, 'name', None)}, ship_part_kind={ship_part_kind}")
    from collections import Counter
    from .marker_utils.marker_utils import get_prefab_marker_name, resolve_marker_part_kind
    import bpy

    def infer_part_kind_for_collection(collection, scene_root=None):
        """Infer part kind from ancestry in scene tree (preferred)."""
        if not collection:
            return None
        if scene_root is None:
            scene_root = getattr(bpy.context, 'scene', None)
            if scene_root is not None:
                scene_root = getattr(scene_root, 'collection', None)
        path = _find_collection_path_from_root(scene_root, collection) if scene_root else None
        if path:
            for col in reversed(path):
                name = getattr(col, "name", "").strip().upper()
                if name.startswith("02_DECK") or name.startswith("EXP_DECK"):
                    return "DECK"
                if name.startswith("03_MODULE") or name.startswith("EXP_MODULE"):
                    return "MODULE"
                if name.startswith("04_PROP") or name.startswith("EXP_PROP"):
                    return "PROP"
                if name.startswith("01_HULL") or name.startswith("EXP_HULL"):
                    return "HULL"
        return None

    def infer_part_kind_from_export(collection):
        """Infer part kind from matching export collection under 90_Export."""
        if not collection:
            return None
        # Find 90_Export root
        scene = getattr(bpy.context, 'scene', None)
        scene_root = getattr(scene, 'collection', None) if scene else None
        export_root = _find_collection_recursive(scene_root, "90_Export") if scene_root else None
        if not export_root:
            return None
        # Try to find a matching EXP_* collection
        target_name = collection.name
        for col in _iter_collections_recursive(export_root):
            if _strip_blender_numeric_suffix(_sanitize_collection_token(col.name)).lower() == _strip_blender_numeric_suffix(_sanitize_collection_token(target_name)).lower():
                # Use ancestry of export collection
                for ancestor in reversed(_find_collection_path_from_root(export_root, col) or []):
                    name = getattr(ancestor, "name", "").strip().upper()
                    if name.startswith("EXP_DECK"):
                        return "DECK"
                    if name.startswith("EXP_MODULE"):
                        return "MODULE"
                    if name.startswith("EXP_PROP"):
                        return "PROP"
                    if name.startswith("EXP_HULL"):
                        return "HULL"
        return None

    # Count total instances per (collection, part_kind)
    token_counts = Counter()
    instance_collections = []
    for obj in instance_objs:
        instance_collection = getattr(obj, "instance_collection", None)
        linked_instance = (
            getattr(obj, "library", None) is not None
            or getattr(instance_collection, "library", None) is not None
            or getattr(obj, "override_library", None) is not None
            or getattr(instance_collection, "override_library", None) is not None
        )
        
        # Determine part_kind based on instance type: linked collections use metadata-first,
        # normal collections use ancestry-first (clean rule: metadata exception for reusable linked assets)
        if linked_instance:
            # For linked collections: metadata is authoritative (overrides placement scope)
            # 1. Check explicit collection metadata first (e.g., export_part_kind on linked collection)
            part_kind = resolve_marker_part_kind(instance_collection)
            # 2. Fallback: use export context (ship_part_kind) if metadata not set
            if not part_kind:
                part_kind = resolve_marker_part_kind(
                    instance_collection,
                    preferred_part_kind=ship_part_kind,
                )
        else:
            # For normal (non-linked) collections: ancestry is authoritative
            # 1. Try scene ancestry first
            part_kind = infer_part_kind_for_collection(instance_collection)
            # 2. Fallback: try export collection ancestry
            if not part_kind:
                part_kind = infer_part_kind_from_export(instance_collection)
            # 3. Fallback: try explicit collection metadata (metadata is exception for normal collections)
            if not part_kind:
                part_kind = resolve_marker_part_kind(instance_collection)

        if not part_kind:
            logger.warning(
                f"[MarkerNaming] Could not infer part kind for marker from "
                f"{'metadata' if linked_instance else 'scene/export ancestry'}: "
                f"{getattr(instance_collection, 'name', None)}. Marker will be skipped. "
                f"{'Set collection custom property export_part_kind on the linked collection.' if linked_instance else 'Place collection in appropriate scope folder (EXP_Module/EXP_Hull/etc) or set export_part_kind.'}"
            )
            continue
        instance_collections.append((obj, instance_collection, part_kind))
        token_counts[(instance_collection.name, part_kind)] += 1

    token_seen = Counter()
    created = []
    for obj, instance_collection, part_kind in instance_collections:
        token_seen[(instance_collection.name, part_kind)] += 1
        total = token_counts[(instance_collection.name, part_kind)]
        marker_name = get_prefab_marker_name(instance_collection, part_kind, token_seen[(instance_collection.name, part_kind)], total)
        try:
            empty = bpy.data.objects.new(marker_name, None)
            empty.empty_display_type = "ARROWS"
            empty.matrix_world = obj.matrix_world.copy()
            export_collection.objects.link(empty)
            created.append(empty)
            logger.debug(f"  Synthesized marker '{marker_name}' from instance '{obj.name}' (collection: {instance_collection.name}, part_kind: {part_kind})")
        except Exception as e:
            logger.warning(f"Could not create Prefab_* marker for instance '{obj.name}': {e}")
    return created


def _suppress_collection_instance_objects(instance_objs):
    """Temporarily unlink collection instance objects from all their collections.

    Prevents the FBX exporter from embedding the instanced collection's geometry
    as duplicated child nodes inside this export.

    Returns a dict {pointer: (obj, [collections])} for use with
    _restore_collection_instance_objects.
    """
    backup = {}
    for obj in instance_objs:
        removed_from = []
        for coll in list(getattr(obj, "users_collection", [])):
            try:
                coll.objects.unlink(obj)
                removed_from.append(coll)
            except Exception as e:
                logger.debug(f"Could not unlink '{obj.name}' from '{coll.name}': {e}")
        backup[obj.as_pointer()] = (obj, removed_from)
    return backup


def _restore_collection_instance_objects(backup):
    """Re-link collection instance objects to their original collections."""
    for obj, collections in backup.values():
        for coll in collections:
            try:
                if obj not in coll.objects[:]:
                    coll.objects.link(obj)
            except Exception as e:
                logger.debug(f"Could not restore '{obj.name}' to '{coll.name}': {e}")


def _detach_non_export_descendants(root_objects, allowed_objects):
    """Temporarily detach non-export descendants from selected export roots.

    This prevents Blender FBX selected-object export from pulling in out-of-scope
    children through parent hierarchies.
    """
    backup = []
    visited = set()
    allowed = set(allowed_objects or [])

    for root in root_objects or []:
        if root is None:
            continue

        for child in getattr(root, "children_recursive", []):
            if child is None:
                continue

            ptr = child.as_pointer()
            if ptr in visited:
                continue
            visited.add(ptr)

            if child in allowed:
                continue

            try:
                state = {
                    "obj": child,
                    "parent": getattr(child, "parent", None),
                    "parent_type": getattr(child, "parent_type", "OBJECT"),
                    "parent_bone": getattr(child, "parent_bone", ""),
                    "matrix_parent_inverse": child.matrix_parent_inverse.copy(),
                    "matrix_world": child.matrix_world.copy(),
                }
                backup.append(state)

                child.parent = None
                child.parent_type = "OBJECT"
                child.parent_bone = ""
                child.matrix_world = state["matrix_world"]
            except Exception as e:
                logger.debug(
                    f"Could not detach non-export child '{getattr(child, 'name', '<unnamed>')}': {e}"
                )

    return backup


def _restore_detached_objects(backup):
    """Restore previously detached non-export descendants."""
    for state in backup or []:
        obj = state.get("obj")
        if obj is None:
            continue

        try:
            obj.parent = state.get("parent")
            if obj.parent is not None:
                obj.parent_type = state.get("parent_type", "OBJECT")
                if obj.parent_type == "BONE":
                    obj.parent_bone = state.get("parent_bone", "")
            obj.matrix_parent_inverse = state.get("matrix_parent_inverse", obj.matrix_parent_inverse)
            obj.matrix_world = state.get("matrix_world", obj.matrix_world)
        except Exception as e:
            logger.debug(
                f"Could not restore detached child '{getattr(obj, 'name', '<unnamed>')}': {e}"
            )


def _select_export_objects(context, objects):
    """Select objects for selected-only FBX export."""
    try:
        bpy.ops.object.select_all(action="DESELECT")
    except RuntimeError:
        pass

    selected_count = 0
    first_selected = None

    for obj in objects:
        try:
            obj.select_set(True)
            selected_count += 1
            if first_selected is None:
                first_selected = obj
        except Exception:
            continue

    if first_selected is not None:
        try:
            context.view_layer.objects.active = first_selected
        except Exception:
            pass

    return selected_count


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

        # --- Always initialize these variables at the top to avoid UnboundLocalError ---
        asset_type = _meta_get(scene, "asset_type", "GENERAL")
        family = _scene_faction(scene)
        standard = _meta_get(scene, "standard", None)
        role = _meta_get(scene, "role", None)
        ship_name = _scene_name(scene)
        ship_part_kind = _meta_get(scene, "ship_part_kind", None)
        ship_section = _meta_get(scene, "ship_section", None)
        export_path = _meta_get(scene, "export_path", "")
        limit_visible = _meta_get(scene, "limit_visible", True)
        export_mode = "DEFAULT"
        uses_collection_membership = asset_type == "SPACECRAFT"
        synthesized_marker_empties = []

        # If user overrode, use their limit_visible setting
        if self.use_visible is not None:
            limit_visible = self.use_visible

        # If filepath was provided by UI, use it; otherwise use stored export_path
        if self.filepath:
            export_path = self.filepath

        # Log export attempt
        logger.info(f"=== Export Started ===")
        logger.debug(f"Asset Type: {asset_type}, Family: {family}, Standard: {standard}, Role: {role}")
        logger.debug(f"Export Path: {export_path}")
        logger.debug(f"Limit to visible objects: {limit_visible}")

        # Comprehensive validation
        validation_result = validation.validate_export_config(
            asset_type=asset_type,
            faction=family,
            role=role,
            export_path=export_path,
            standard=standard,
            name=ship_name,
            ship_part_kind=ship_part_kind,
            ship_section=ship_section,
        )
        
        # Report any errors
        for error in validation_result.errors:
            if error.severity == "error":
                logger.error(f"{error.field}: {error.message}")
                self.report({"ERROR"}, f"{error.field}: {error.message}")
            elif error.severity == "warning":
                logger.warning(f"{error.field}: {error.message}")
                self.report({"WARNING"}, f"{error.field}: {error.message}")
        
        # Stop if validation failed
        if not validation_result.is_valid:
            logger.error("Validation failed. Aborting export.")
            self.report({"ERROR"}, "Export validation failed. Check settings.")
            return {"CANCELLED"}
        
        # Ensure path has .fbx extension
        if not export_path.lower().endswith('.fbx'):
            export_path = export_path + '.fbx'
        
        # Create directory if it doesn't exist
        export_dir = os.path.dirname(export_path)

        # ...existing code...
        try:
            os.makedirs(export_dir, exist_ok=True)
            logger.debug(f"Ensured export directory exists: {export_dir}")
        except OSError as e:
            error_msg = f"Failed to create export directory: {export_dir} ({str(e)})"
            logger.error(error_msg)
            self.report({"ERROR"}, error_msg)
            return {"CANCELLED"}
        
        # Verify file doesn't already exist (warning only)
        if os.path.exists(export_path):
            logger.warning(f"File already exists and will be overwritten: {export_path}")
            self.report({"WARNING"}, "File already exists and will be overwritten")
        
        # Build FBX export settings
        # Blender FBX operator properties can change between versions.
        # Introspect once so strategy selection can be version-aware.
        try:
            valid_props = {
                prop.identifier for prop in bpy.ops.export_scene.fbx.get_rna_type().properties
            }
        except Exception as e:
            logger.warning(f"Could not introspect FBX operator properties: {e}")
            valid_props = set(constants.FBX_EXPORT_SETTINGS.keys()) | {"filepath"}

        selection_state = None
        previous_active_layer_collection = None
        synthesized_marker_empties = []
        suppressed_instances_backup = {}
        temporary_export_root = None
        temporary_export_root_backup = []
        detached_non_export_children_backup = []
        visibility_override_backup = None
        export_mode = "DEFAULT"
        uses_collection_membership = asset_type == "SPACECRAFT"

        if uses_collection_membership:
            export_collection, collection_error = _resolve_export_collection(
                scene,
                ship_part_kind,
                ship_section,
            )
            if collection_error:
                logger.error(collection_error)
                self.report({"ERROR"}, collection_error)
                return {"CANCELLED"}

            export_objects, export_objects_error = _resolve_collection_export_objects(
                context,
                export_collection,
                use_visible=limit_visible,
            )

            if export_objects_error:
                logger.error(export_objects_error)
                self.report({"ERROR"}, export_objects_error)
                return {"CANCELLED"}

            if not limit_visible:
                visibility_override_backup = blender_context._override_visibility_for_export(context, export_collection)

            # Prefer selection-scoped export when supported. In some Blender
            # configurations, active-collection export can still leak unrelated
            # instanced data into the FBX when visibility filtering is disabled.
            if "use_selected" in valid_props:
                selection_state = blender_context._capture_selection_state(context)
                selected_count = _select_export_objects(context, export_objects)
                if selected_count == 0:
                    error_msg = (
                        f"Could not select objects from export collection {export_collection.name}."
                    )
                    logger.error(error_msg)
                    self.report({"ERROR"}, error_msg)
                    blender_context._restore_selection_state(context, selection_state)
                    return {"CANCELLED"}

                export_mode = "SELECTED_OBJECTS"

                logger.info(
                    f"Resolved export collection: {export_collection.name} | "
                    f"Objects selected: {selected_count} | "
                    f"Export mode: {export_mode} | "
                    f"Visibility filter enabled: {limit_visible}"
                )
            elif "use_active_collection" in valid_props:
                target_layer_collection = blender_context._find_layer_collection_recursive(
                    context.view_layer.layer_collection,
                    export_collection,
                )

                if target_layer_collection is None:
                    error_msg = (
                        "Could not resolve export collection in active view layer: "
                        f"{export_collection.name}"
                    )
                    logger.error(error_msg)
                    self.report({"ERROR"}, error_msg)
                    return {"CANCELLED"}

                try:
                    previous_active_layer_collection = context.view_layer.active_layer_collection
                    context.view_layer.active_layer_collection = target_layer_collection
                except Exception as e:
                    error_msg = (
                        "Failed to activate export collection for FBX export: "
                        f"{type(e).__name__}: {e}"
                    )
                    logger.error(error_msg)
                    self.report({"ERROR"}, error_msg)
                    return {"CANCELLED"}

                export_mode = "ACTIVE_COLLECTION"

                logger.info(
                    f"Resolved export collection: {export_collection.name} | "
                    f"Objects in collection tree: {len(export_objects)} | "
                    f"Export mode: {export_mode} | "
                    f"Visibility filter enabled: {limit_visible}"
                )
            else:
                error_msg = (
                    "This Blender version does not support collection-scoped FBX export "
                    "(missing use_active_collection and use_selected)."
                )
                logger.error(error_msg)
                self.report({"ERROR"}, error_msg)
                return {"CANCELLED"}

            # Synthesize Prefab_* Empty markers from collection instances and suppress
            # the originals so their instanced geometry is not embedded in this FBX.
            instance_objs = [
                obj for obj in export_objects
                if getattr(obj, "instance_type", None) == "COLLECTION"
                and getattr(obj, "instance_collection", None) is not None
            ]
            if instance_objs:
                logger.info(
                    f"Collection instance substitution: {len(instance_objs)} instance(s) found — "
                    f"synthesizing Prefab_* markers"
                )
                synthesized_marker_empties = _synthesize_prefab_marker_empties(
                    export_collection,
                    instance_objs,
                    ship_part_kind=ship_part_kind,
                )
                suppressed_instances_backup = _suppress_collection_instance_objects(instance_objs)
                logger.info(
                    f"Collection instance substitution complete: "
                    f"{len(synthesized_marker_empties)} marker(s) created, "
                    f"{len(suppressed_instances_backup)} instance(s) suppressed"
                )
                if export_mode == "SELECTED_OBJECTS" and synthesized_marker_empties:
                    regular_objs = [o for o in export_objects if o not in set(instance_objs)]
                    _select_export_objects(context, regular_objs + synthesized_marker_empties)

            # Ensure grouped exports import with a shared Unity transform root when
            # multiple top-level objects exist in the export collection.
            top_level_export_objects = _find_top_level_export_objects(export_objects)
            _log_transform_snapshot("pre_temp_root_top_level", top_level_export_objects)
            part_kind_upper = (ship_part_kind or "").strip().upper()
            allow_temp_root = True
            if part_kind_upper == "HULL" and not preferences.get_use_synthetic_root_for_hull_exports(context):
                allow_temp_root = False
                logger.info(
                    "Synthetic root disabled by preferences for spacecraft HULL export; "
                    "exporting top-level objects without temporary *_Root."
                )

            if allow_temp_root:
                temporary_export_root, temporary_export_root_backup = _create_temporary_export_root(
                    export_collection,
                    top_level_export_objects,
                )
            if temporary_export_root is not None:
                _log_transform_snapshot("post_temp_root_top_level", top_level_export_objects)
                _log_transform_snapshot("post_temp_root_root_empty", [temporary_export_root], max_items=1)

            # --- InstanceOnElements marker synthesis: after export_collection and export_objects are valid ---
            logger.debug(f"[InstanceOnElements] Checking for marker synthesis: uses_collection_membership={uses_collection_membership}, export_collection defined={export_collection is not None}, export_objects defined={export_objects is not None}")
            if export_collection is not None and export_objects is not None:
                instance_on_elements_markers = _synthesize_instance_on_elements_markers(
                    context,
                    export_collection,
                    export_objects,
                    ship_part_kind=ship_part_kind,
                )
                logger.debug(f"[InstanceOnElements] Synthesis result: {len(instance_on_elements_markers) if instance_on_elements_markers else 0} marker(s) created.")
                if instance_on_elements_markers:
                    logger.info(f"Instance on Elements: {len(instance_on_elements_markers)} marker(s) created from modifiers.")
                    synthesized_marker_empties.extend(instance_on_elements_markers)
                    if export_mode == "SELECTED_OBJECTS":
                        _select_export_objects(context, export_objects + synthesized_marker_empties)

            if export_mode == "SELECTED_OBJECTS" and temporary_export_root is not None:
                _select_export_objects(
                    context,
                    export_objects + synthesized_marker_empties + [temporary_export_root],
                )

            if export_mode == "SELECTED_OBJECTS":
                allowed_export_objects = set(export_objects)
                allowed_export_objects.update(synthesized_marker_empties)
                if temporary_export_root is not None:
                    allowed_export_objects.add(temporary_export_root)

                detachment_roots = list(export_objects)
                if temporary_export_root is not None:
                    detachment_roots.append(temporary_export_root)

                detached_non_export_children_backup = _detach_non_export_descendants(
                    detachment_roots,
                    allowed_export_objects,
                )
                if detached_non_export_children_backup:
                    logger.info(
                        "Scoped export hardening: detached non-export descendants | "
                        f"Detached count: {len(detached_non_export_children_backup)}"
                    )

                _select_export_objects(
                    context,
                    list(allowed_export_objects),
                )
        else:
            # Legacy behavior for non-spacecraft asset types.
            pass

        # Filter to supported keys at runtime to avoid "keyword unrecognized" errors.
        fbx_settings_data = constants.FBX_EXPORT_SETTINGS.copy()
        if uses_collection_membership and export_mode == "SELECTED_OBJECTS":
            fbx_settings_data, dropped_keys = fbx_settings_utils.build_export_settings(
                fbx_settings_data,
                valid_props,
                export_path,
                use_selected=True,
                use_active_collection=False,
                use_visible=limit_visible,
            )
        elif uses_collection_membership and export_mode == "ACTIVE_COLLECTION":
            fbx_settings_data, dropped_keys = fbx_settings_utils.build_export_settings(
                fbx_settings_data,
                valid_props,
                export_path,
                use_selected=False,
                use_active_collection=True,
                use_active_collection_with_nested=True,
                use_visible=limit_visible,
            )
        else:
            fbx_settings_data, dropped_keys = fbx_settings_utils.build_export_settings(
                fbx_settings_data,
                valid_props,
                export_path,
                use_visible=limit_visible,
            )

        if dropped_keys:
            logger.debug(
                "Ignoring unsupported FBX settings for this Blender version: "
                + ", ".join(sorted(dropped_keys))
            )
        fbx_settings = fbx_settings_data
        
        logger.info(f"Beginning FBX export to: {export_path}")
        
        # Call Blender's FBX export operator
        try:
            bpy.ops.export_scene.fbx(**fbx_settings)
            
            logger.info(f"✓ Export completed successfully")
            self.report({"INFO"}, f"Exported to: {export_path}")
            
            # Verify file was created
            if os.path.exists(export_path):
                file_size = os.path.getsize(export_path)
                logger.info(f"File size: {file_size / 1024:.1f} KB")
            else:
                logger.warning(f"Export reported success but file not found: {export_path}")
            
            # Save metadata to scene after successful export
            persist_metadata(
                scene,
                asset_type,
                family,
                standard,
                role,
                ship_name,
                ship_part_kind,
                ship_section,
                export_path,
                limit_visible,
            )
            logger.debug("Metadata persisted to scene")
            
            logger.info(f"=== Export Complete ===")
            return {"FINISHED"}
        
        except RuntimeError as e:
            error_msg = f"FBX export failed: {str(e)}"
            logger.error(error_msg)
            self.report({"ERROR"}, error_msg)
            logger.info(f"=== Export Failed ===")
            return {"CANCELLED"}
        except Exception as e:
            # Catch unexpected errors
            error_msg = f"Unexpected error during export: {type(e).__name__}: {str(e)}"
            logger.error(error_msg)
            self.report({"ERROR"}, error_msg)
            logger.info(f"=== Export Failed (Unexpected Error) ===")
            return {"CANCELLED"}
        finally:
            for empty in synthesized_marker_empties:
                try:
                    bpy.data.objects.remove(empty, do_unlink=True)
                except Exception:
                    pass
            if visibility_override_backup is not None:
                blender_context._restore_visibility_override(visibility_override_backup)
            if temporary_export_root is not None or temporary_export_root_backup:
                _restore_temporary_export_root(temporary_export_root, temporary_export_root_backup)
            if detached_non_export_children_backup:
                _restore_detached_objects(detached_non_export_children_backup)
            if suppressed_instances_backup:
                _restore_collection_instance_objects(suppressed_instances_backup)
            if selection_state is not None:
                blender_context._restore_selection_state(context, selection_state)
            if previous_active_layer_collection is not None:
                try:
                    context.view_layer.active_layer_collection = previous_active_layer_collection
                except Exception:
                    pass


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


class SCENELINK_OT_create_spacecraft_template(bpy.types.Operator):
    """Create Space1 spacecraft collection and marker scaffold in the active scene"""
    bl_idname = "scenelink.create_spacecraft_template"
    bl_label = "Create Spacecraft Template"
    bl_options = {"REGISTER", "UNDO"}

    ship_name: bpy.props.StringProperty(
        name="Ship Name",
        description="Ship identifier used for collection and export naming",
        default="",
    )
    deck_count: bpy.props.IntProperty(
        name="Deck Count",
        description="Number of deck collections to create",
        default=3,
        min=1,
        max=10,
    )
    deck_names_csv: bpy.props.StringProperty(
        name="Deck Names",
        description="Comma-separated deck names; missing entries are auto-filled",
        default="Bridge, Hab, Engineering",
    )
    include_splicing_markers: bpy.props.BoolProperty(
        name="Include Splicing Markers",
        description="Also create PlugOriginMarker and CableConnectMarker",
        default=False,
    )
    seed_exports: bpy.props.BoolProperty(
        name="Seed Export Collections",
        description="Create default EXP_* collections in 90_Export",
        default=True,
    )
    create_blockout_example: bpy.props.BoolProperty(
        name="Create Example Blockout",
        description="Generate primitive blockout geometry after creating the scaffold",
        default=False,
    )

    def execute(self, context):
        scene = context.scene

        requested_ship_name = self.ship_name or _meta_get(scene, "name", "") or _meta_get(scene, "ship_name", "")
        ship_name, ship_name_error = template_input.sanitize_ship_name(requested_ship_name)
        if ship_name_error:
            self.report({"ERROR"}, ship_name_error)
            return {"CANCELLED"}

        deck_count, was_clamped = template_input.clamp_deck_count(self.deck_count)
        if was_clamped:
            self.report({"INFO"}, f"Deck count adjusted to supported range: {deck_count}")

        deck_names = template_input.parse_deck_names(self.deck_names_csv, deck_count)

        logger.info("=== Spacecraft Template Creation Started ===")
        logger.debug(
            f"Ship={ship_name} Decks={deck_names} "
            f"IncludeSplicingMarkers={self.include_splicing_markers} "
            f"SeedExports={self.seed_exports} Blockout={self.create_blockout_example}"
        )

        try:
            if self.create_blockout_example:
                spacecraft_template.create_example_utility_shuttle_blockout(
                    scene=scene,
                    ship_name=ship_name,
                    deck_names=tuple(deck_names),
                )
            else:
                spacecraft_template.populate_spacecraft_template(
                    ship_name=ship_name,
                    deck_names=tuple(deck_names),
                    include_splicing_markers=self.include_splicing_markers,
                    seed_exports=self.seed_exports,
                    scene=scene,
                )

            # Keep spacecraft export metadata aligned after scaffold creation.
            _meta_set(scene, "asset_type", "SPACECRAFT")
            _meta_set(scene, "ship_name", ship_name)
            if self.create_blockout_example:
                _meta_set(scene, "ship_part_kind", "BLOCKOUT")
                _meta_set(scene, "ship_section", "Example")

            # Persist template UI settings for convenience.
            _meta_set(scene, "template_ship_name", ship_name)
            _meta_set(scene, "template_deck_count", deck_count)
            _meta_set(scene, "template_deck_names", ", ".join(deck_names))
            _meta_set(scene, "template_include_splicing_markers", bool(self.include_splicing_markers))
            _meta_set(scene, "template_seed_exports", bool(self.seed_exports))
            _meta_set(scene, "template_create_blockout", bool(self.create_blockout_example))

            try:
                bpy.ops.scenelink.update_export_path()
            except RuntimeError as exc:
                logger.warning(f"Export path refresh skipped after template creation: {exc}")

            self.report({"INFO"}, f"Spacecraft template ready for {ship_name}")
            logger.info("=== Spacecraft Template Creation Complete ===")
            return {"FINISHED"}
        except RuntimeError as exc:
            logger.error(f"Spacecraft template creation failed: {exc}")
            self.report({"ERROR"}, f"Template creation failed: {exc}")
            return {"CANCELLED"}
        except Exception as exc:
            logger.error(f"Unexpected template creation error: {type(exc).__name__}: {exc}")
            self.report({"ERROR"}, f"Unexpected template creation error: {type(exc).__name__}")
            return {"CANCELLED"}


class SCENELINK_OT_create_export_template(bpy.types.Operator):
    """Create 00_Reference, 01_Models and the export collections the asset type's part kinds name."""
    bl_idname = "scenelink.create_export_template"
    bl_label = "Create Export Collections"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        from . import general_template

        scene = context.scene
        asset_type = (_meta_get(scene, "asset_type", "GENERAL") or "GENERAL").strip().upper()
        paths = general_template.collection_paths(project_domain.part_kinds(asset_type))
        if not paths:
            self.report({"WARNING"}, f"Asset type '{asset_type}' has no part kinds, so there is nothing to export.")
            return {"CANCELLED"}

        changed = general_template.populate_export_template(scene, bpy.data.collections, paths)
        if changed:
            self.report({"INFO"}, f"Export collections ready: added {', '.join(changed)}")
        else:
            self.report({"INFO"}, "Export collections already present")
        return {"FINISHED"}


class SCENELINK_OT_create_connector_template(bpy.types.Operator):
    """Create split splicing connector scaffold units under 90_Export."""
    bl_idname = "scenelink.create_connector_template"
    bl_label = "Create Connector Template"
    bl_options = {"REGISTER", "UNDO"}
    pin_count: bpy.props.IntProperty(
        name="Pins Per Side",
        description="Number of Pin marker empties to seed in the connector scaffold",
        default=4,
        min=1,
        max=64,
    )

    def execute(self, context):
        scene = context.scene
        token = (_meta_get(scene, "name", "") or _meta_get(scene, "ship_name", "") or "Connector").strip().replace(" ", "_")
        if not token:
            token = "Connector"

        target_pin_count = int(self.pin_count)

        def _ensure_collection(parent_collection, name):
            collection = _find_collection_recursive(parent_collection, name)
            if collection is None:
                collection = bpy.data.collections.new(name)
                parent_collection.children.link(collection)
            return collection

        def _find_pin_by_order(collection, order):
            for obj in collection.objects:
                if str(getattr(obj, "type", "") or "").upper() != "EMPTY":
                    continue

                custom_order = obj.get("scenelink_pin_order") if hasattr(obj, "get") else None
                if custom_order is None and hasattr(obj, "get"):
                    custom_order = obj.get("space1_pin_order")
                try:
                    if custom_order is not None and int(custom_order) == order:
                        return obj
                except (TypeError, ValueError):
                    pass

            return None

        def _upsert_pin(collection, pin_name, location, pin_index):
            pin_obj = _find_pin_by_order(collection, pin_index)
            if pin_obj is None:
                pin_obj = bpy.data.objects.new(pin_name, None)
                pin_obj.empty_display_type = "PLAIN_AXES"
                collection.objects.link(pin_obj)

            pin_obj.name = pin_name
            pin_obj.location = location
            pin_obj["scenelink_pin_name"] = f"P{pin_index:02d}"
            pin_obj["scenelink_pin_type"] = "Power_Low"
            pin_obj["scenelink_pin_order"] = pin_index
            return pin_obj

        def _seed_pin_sets(reference_collection, plug_collection, socket_collection):
            created_pins = 0
            radius = 0.12

            plug_origin_obj = bpy.data.objects.get("PlugOriginMarker")
            socket_origin_obj = bpy.data.objects.get("SocketOriginMarker")
            if plug_origin_obj is not None and socket_origin_obj is not None:
                origin_axis = (plug_origin_obj.location - socket_origin_obj.location)
                if origin_axis.length > 1e-6:
                    axis = origin_axis.normalized()
                else:
                    axis = mathutils.Vector((1.0, 0.0, 0.0))
            else:
                axis = mathutils.Vector((1.0, 0.0, 0.0))

            up_hint = mathutils.Vector((0.0, 0.0, 1.0))
            if abs(axis.dot(up_hint)) > 0.95:
                up_hint = mathutils.Vector((0.0, 1.0, 0.0))

            plane_u = axis.cross(up_hint)
            if plane_u.length <= 1e-6:
                plane_u = mathutils.Vector((0.0, 1.0, 0.0))
            plane_u.normalize()

            plane_v = axis.cross(plane_u)
            if plane_v.length <= 1e-6:
                plane_v = mathutils.Vector((0.0, 0.0, 1.0))
            plane_v.normalize()

            for pin_index in range(1, target_pin_count + 1):
                if target_pin_count == 1:
                    displacement = mathutils.Vector((0.0, 0.0, 0.0))
                else:
                    angle = (2.0 * math.pi * float(pin_index - 1)) / float(target_pin_count)
                    displacement = (plane_u * (radius * math.cos(angle))) + (plane_v * (radius * math.sin(angle)))

                reference_location = (float(displacement.x), float(displacement.y), float(displacement.z))

                plug_name = f"Pin_{token}_Plug_{pin_index:02d}__Power_Low"
                socket_name = f"Pin_{token}_Socket_{pin_index:02d}__Power_Low"
                reference_name = f"Pin_{token}_Reference_{pin_index:02d}__Power_Low"

                reference_pin = _upsert_pin(reference_collection, reference_name, reference_location, pin_index)
                _upsert_pin(plug_collection, plug_name, reference_pin.location, pin_index)
                _upsert_pin(socket_collection, socket_name, (reference_pin.location[0], -reference_pin.location[1], reference_pin.location[2]), pin_index)
                created_pins += 3

            return created_pins

        # Connector scaffold mirrors spacecraft intent with dedicated authoring roots.
        top_level_names = (
            "00_Reference",
            "01_Plug",
            "02_Socket",
            "03_Markers",
            "04_Collision",
            "05_LOD",
            "90_Export",
        )

        top_level = {}
        for name in top_level_names:
            collection = bpy.data.collections.get(name)
            if collection is None:
                collection = bpy.data.collections.new(name)
            if collection not in scene.collection.children[:]:
                scene.collection.children.link(collection)
            top_level[name] = collection

        markers_collection = top_level["03_Markers"]
        for marker_name, location in (
            ("ConnectorRoot", (0.0, 0.0, 0.0)),
            ("PlugOriginMarker", (0.4, 0.0, 0.0)),
            ("SocketOriginMarker", (-0.4, 0.0, 0.0)),
            ("CableConnectMarker", (0.0, 0.0, 0.0)),
        ):
            marker_obj = bpy.data.objects.get(marker_name)
            if marker_obj is None:
                marker_obj = bpy.data.objects.new(marker_name, None)
                marker_obj.empty_display_type = "PLAIN_AXES"
                marker_obj.location = location
            if marker_obj not in markers_collection.objects[:]:
                markers_collection.objects.link(marker_obj)

        export_root = top_level["90_Export"]

        top_reference_root = top_level["00_Reference"]
        reference_root = _ensure_collection(top_reference_root, token)
        reference_pins = _ensure_collection(reference_root, "Pin_Definitions")

        # Authoring/modeling collections retained for manual connector work.
        plug_model_root = _ensure_collection(top_level["01_Plug"], "Plug_01")
        socket_model_root = _ensure_collection(top_level["02_Socket"], "Socket_01")
        _ensure_collection(plug_model_root, "Exterior")
        _ensure_collection(plug_model_root, "Interior")
        _ensure_collection(socket_model_root, "Exterior")
        _ensure_collection(socket_model_root, "Interior")

        plug_root = _ensure_collection(export_root, "EXP_Plug")
        socket_root = _ensure_collection(export_root, "EXP_Socket")
        plug_exterior = _ensure_collection(plug_root, "Exterior")
        plug_interior = _ensure_collection(plug_root, "Interior")
        socket_exterior = _ensure_collection(socket_root, "Exterior")
        socket_interior = _ensure_collection(socket_root, "Interior")

        created_pins_total = _seed_pin_sets(reference_pins, plug_exterior, socket_exterior)

        _meta_set(scene, "asset_type", "SPLICING_CONNECTOR")
        _meta_set(scene, "template_connector_pin_count", target_pin_count)

        try:
            bpy.ops.scenelink.update_export_path()
        except RuntimeError as exc:
            logger.warning(f"Export path refresh skipped after connector template creation: {exc}")

        self.report(
            {"INFO"},
            f"Connector scaffold ready: 1 connector root, {created_pins_total} pin marker(s) seeded",
        )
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


def persist_metadata(
    scene: bpy.types.Scene,
    asset_type: str,
    family: str,
    standard: str,
    role: str,
    ship_name: str,
    ship_part_kind: str,
    ship_section: str,
    export_path: str,
    limit_visible: bool,
) -> None:
    """
    Save metadata to scene custom properties for persistence across saves.
    
    Args:
        scene: bpy.types.Scene object
        asset_type: asset type key from the project config
        family: faction value key or None
        standard: standard value key or None
        role: role value key or None
        export_path: Full path to exported FBX
        limit_visible: Boolean for visible objects limitation
    """
    try:
        _meta_set(scene, "asset_type", asset_type)
        _meta_set(scene, "family", family or "")
        _meta_set(scene, "standard", standard or "")
        _meta_set(scene, "role", role or "")
        _meta_set(scene, "ship_name", ship_name or "")
        _meta_set(scene, "ship_part_kind", ship_part_kind or "")
        _meta_set(scene, "ship_section", ship_section or "")
        _meta_set(scene, "export_path", export_path)
        _meta_set(scene, "limit_visible", limit_visible)
        _meta_set(scene, "plugin_version", constants.BL_INFO["version"])
        
        logger.debug("Metadata persisted successfully")
    except Exception as e:
        logger.warning(f"Could not persist metadata: {str(e)}")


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
    bpy.utils.register_class(SCENELINK_OT_create_spacecraft_template)
    bpy.utils.register_class(SCENELINK_OT_create_connector_template)
    bpy.utils.register_class(SCENELINK_OT_create_export_template)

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

    bpy.utils.unregister_class(SCENELINK_OT_create_export_template)
    bpy.utils.unregister_class(SCENELINK_OT_create_connector_template)
    bpy.utils.unregister_class(SCENELINK_OT_create_spacecraft_template)
    bpy.utils.unregister_class(SCENELINK_OT_update_export_path)
    bpy.utils.unregister_class(SCENELINK_OT_export_to_unity)
    logger.debug("Operators unregistered")

