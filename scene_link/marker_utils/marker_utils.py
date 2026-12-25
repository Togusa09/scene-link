"""Where Geometry Nodes places collection instances."""

from typing import Any, List, Optional, Tuple

import bpy
import mathutils

from .. import logging_utils

logger = logging_utils.get_logger("SceneLink")


def _collection_from_node(inst_node, mod, node_group, visited=None, depth=0, from_socket=None):
    """Recursively resolve the collection input for an Instance on Points node (Blender 5.1+)."""
    if visited is None:
        visited = set()
    if inst_node is None or id(inst_node) in visited or depth > 20:
        return None
    visited.add(id(inst_node))
    if getattr(inst_node, 'bl_idname', None) == 'GeometryNodeCollectionInfo':
        # The collection is a node property in older Blenders and an input socket in newer ones.
        found = getattr(inst_node, 'collection', None)
        if found is None:
            for inp in inst_node.inputs:
                if getattr(inp, 'type', None) == 'COLLECTION' and not inp.links:
                    found = getattr(inp, 'default_value', None)
        if found is not None:
            return found
    if getattr(inst_node, 'bl_idname', None) == 'NodeGroupInput':
        if from_socket is not None:
            for out_sock in inst_node.outputs:
                if out_sock == from_socket and getattr(out_sock, 'type', None) == 'COLLECTION':
                    sock_id = getattr(out_sock, 'identifier', None)
                    if sock_id:
                        try:
                            val = mod[sock_id]
                            if hasattr(val, 'name') and hasattr(val, 'library'):
                                return val
                        except Exception:
                            pass
        for out_sock in inst_node.outputs:
            if getattr(out_sock, 'type', None) == 'COLLECTION':
                sock_id = getattr(out_sock, 'identifier', None)
                if sock_id:
                    try:
                        val = mod[sock_id]
                        if hasattr(val, 'name') and hasattr(val, 'library'):
                            return val
                    except Exception:
                        pass
        return None
    for inp in getattr(inst_node, 'inputs', []):
        if hasattr(inp, 'links'):
            for link in inp.links:
                from_node = getattr(link, 'from_node', None)
                from_socket = getattr(link, 'from_socket', None)
                result = _collection_from_node(from_node, mod, node_group, visited, depth+1, from_socket=from_socket)
                if result is not None:
                    return result
    return None


def _input_collection(instance_node: Any, modifier: Any, node_group: Any) -> Optional[Any]:
    """The collection an Instance on Points node instances, or None."""
    for node_input in getattr(instance_node, "inputs", []):
        if node_input.name.lower() == "collection" and getattr(node_input, "default_value", None):
            return node_input.default_value
    for node_input in getattr(instance_node, "inputs", []):
        links = getattr(node_input, "links", None)
        if node_input.name.lower() == "instance" and links:
            found = _collection_from_node(links[0].from_node, modifier, node_group, from_socket=links[0].from_socket)
            if found:
                return found
    return None


def _attribute_values(attribute: Any) -> list:
    data = getattr(attribute, "data", None)
    return [getattr(item, "value", item) for item in (attribute if data is None else data)]


def _evaluated_instances(evaluated: Any) -> List[Tuple[str, Any]]:
    """(name of the instanced collection, transform) for each instance in an object's evaluated geometry."""
    geometry = evaluated.evaluated_geometry()
    attributes = geometry.instances_pointcloud().attributes
    references = geometry.instance_references()
    transforms = _attribute_values(attributes["instance_transform"])
    indices = _attribute_values(attributes[".reference_index"])
    return [
        (getattr(references[int(index)], "name", "") or "", mathutils.Matrix(transform))
        for transform, index in zip(transforms, indices)
        if 0 <= int(index) < len(references)
    ]


def instance_on_points_placements(context: Any, objects: List[Any]) -> List[Tuple[Any, Any]]:
    """(collection, world matrix) for each collection that a Geometry Nodes Instance on Points places.

    Needs Blender's evaluated-geometry API (5.1 or later); without it, and for
    node groups it can't read, there are none.
    """
    placements = []
    depsgraph = None
    for obj in objects:
        for modifier in getattr(obj, "modifiers", []):
            node_group = getattr(modifier, "node_group", None) if modifier.type == "NODES" else None
            if node_group is None:
                continue
            nodes = [node for node in node_group.nodes if node.bl_idname == "GeometryNodeInstanceOnPoints"]
            sources = [found for found in (_input_collection(node, modifier, node_group) for node in nodes) if found]
            if not sources:
                continue
            if depsgraph is None:
                depsgraph = context.evaluated_depsgraph_get()
            evaluated = obj.evaluated_get(depsgraph)
            try:
                instances = _evaluated_instances(evaluated)
            except (AttributeError, KeyError, RuntimeError, TypeError, ValueError) as exc:
                logger.warning(f"Could not read the instances Geometry Nodes makes on '{obj.name}': {exc}")
                continue
            for name, transform in instances:
                collection = bpy.data.collections.get(name) or sources[0]
                placements.append((collection, evaluated.matrix_world @ transform))
            break  # the evaluated geometry already holds every modifier's instances
    return placements
