"""Scene templates: the collections, markers and pins a new scene starts with.

``assetTypes.*.sceneTemplate`` in the project config describes them. ``plan``
turns a template and the artist's inputs into plain data; ``apply`` creates
what the scene doesn't have yet. An asset type without a template gets
``00_Reference`` and ``01_Models``. Either way, the ``collectionPath`` of each
of its part kinds is created too, so there is somewhere to export from.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any, Iterable, NamedTuple

from . import metadata_props, project_domain, scene_collections

BASE_COLLECTIONS = ("00_Reference", "01_Models")

DEFAULT_PIN_COUNT = 4
DEFAULT_PIN_RADIUS = 0.12
DEFAULT_PIN_TYPE = "Power_Low"
MAX_PIN_COUNT = 64

_NON_TOKEN_RE = re.compile(r"[^A-Za-z0-9_]+")

# Ring axis -> the ring plane's two directions, and the coordinate that mirrors it.
_PIN_PLANES = {
    "X": ((0.0, -1.0, 0.0), (0.0, 0.0, -1.0), 1),
    "Y": ((1.0, 0.0, 0.0), (0.0, 0.0, -1.0), 0),
    "Z": ((-1.0, 0.0, 0.0), (0.0, -1.0, 0.0), 0),
}


class Inputs(NamedTuple):
    """What the artist fills in: list key -> names, option key -> on, and the pin count."""

    lists: dict
    options: dict
    pin_count: int


class PlannedObject(NamedTuple):
    name: str
    collection: str
    type: str
    location: tuple
    rotation: tuple
    scale: tuple


class PlannedPin(NamedTuple):
    name: str
    collection: str
    location: tuple
    label: str
    type: str
    order: int


class Plan(NamedTuple):
    collections: list
    objects: list
    pins: list


def name_token(value: Any) -> str:
    """Free text as part of a Blender name: "Utility Shuttle!" -> "Utility_Shuttle"."""
    return _NON_TOKEN_RE.sub("_", str(value or "").strip()).strip("_")


def parse_list(text: str) -> list[str]:
    """Comma-separated names, without empty ones."""
    return [part.strip() for part in str(text or "").split(",") if name_token(part)]


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------

def default_inputs(template: dict) -> Inputs:
    return Inputs(
        lists={key: list(entry.get("default", [])) for key, entry in template.get("lists", {}).items()},
        options={key: bool(entry.get("default", False)) for key, entry in template.get("options", {}).items()},
        pin_count=int(template.get("pins", {}).get("defaultCount", DEFAULT_PIN_COUNT)),
    )


def has_inputs(template: dict) -> bool:
    return bool(template.get("lists") or template.get("options") or template.get("pins"))


def load_inputs(scene: Any, asset_type: str) -> Inputs:
    """The inputs last used in this scene for ``asset_type``, over the template's defaults."""
    defaults = default_inputs(project_domain.scene_template(asset_type))
    try:
        stored = json.loads(metadata_props.get(scene, "template_inputs", "") or "{}")
    except (TypeError, ValueError):
        stored = {}
    if not isinstance(stored, dict) or stored.get("asset_type") != asset_type:
        return defaults

    def saved(group: str, valid) -> dict:
        values = stored.get(group)
        return values if isinstance(values, dict) and all(valid(value) for value in values.values()) else {}

    lists = saved("lists", lambda value: isinstance(value, list) and all(isinstance(item, str) for item in value))
    options = saved("options", lambda value: isinstance(value, bool))
    pin_count = stored.get("pin_count")
    return Inputs(
        lists={key: lists.get(key, value) for key, value in defaults.lists.items()},
        options={key: options.get(key, value) for key, value in defaults.options.items()},
        pin_count=pin_count if isinstance(pin_count, int) and 1 <= pin_count <= MAX_PIN_COUNT else defaults.pin_count,
    )


def save_inputs(scene: Any, asset_type: str, inputs: Inputs) -> None:
    metadata_props.set(scene, "template_inputs", json.dumps({"asset_type": asset_type, **inputs._asdict()}))


# ---------------------------------------------------------------------------
# Planning
# ---------------------------------------------------------------------------

def collection_paths(part_kinds: dict) -> list[str]:
    """The distinct ``collectionPath`` values of an asset type's part kinds, in config order."""
    return list(dict.fromkeys(kind["collectionPath"] for kind in (part_kinds or {}).values()))


def plan(template: dict, part_kinds: dict, name: str, inputs: Inputs) -> Plan:
    """Everything the template asks for, as data. ``name`` is the asset's name."""
    name = name_token(name)

    def expansions(entry: dict) -> Iterable[tuple[int, dict]]:
        """(items before this one, placeholder values) for each repeat of an entry; none when its option is off."""
        if "option" in entry and not inputs.options.get(entry["option"], False):
            return
        if "forEach" not in entry:
            yield 0, {"name": name}
            return
        for position, item in enumerate(inputs.lists.get(entry["forEach"], [])):
            yield position, {"name": name, "index": f"{position + 1:02d}", "item": name_token(item)}

    collections: list[str] = [] if template else list(BASE_COLLECTIONS)
    for entry in template.get("collections", []):
        for _, values in expansions(entry):
            path = entry["path"].format_map(values)
            collections.append(path)
            collections.extend(f"{path}/{child.format_map(values)}" for child in entry.get("children", []))
    collections.extend(collection_paths(part_kinds))

    objects = []
    for entry in template.get("objects", []):
        location = entry.get("location", (0, 0, 0))
        offset = entry.get("offset", (0, 0, 0))
        for position, values in expansions(entry):
            objects.append(PlannedObject(
                name=entry["name"].format_map(values),
                collection=entry["collection"].format_map(values),
                type=entry.get("type", "EMPTY"),
                location=tuple(float(a + b * position) for a, b in zip(location, offset)),
                rotation=tuple(math.radians(angle) for angle in entry.get("rotation", (0, 0, 0))),
                scale=tuple(float(value) for value in entry.get("scale", (1, 1, 1))),
            ))
    return Plan(list(dict.fromkeys(collections)), objects, _plan_pins(template.get("pins"), name, inputs.pin_count))


def _plan_pins(pins: Any, name: str, count: int) -> list[PlannedPin]:
    if not pins:
        return []
    prefix = project_domain.conventions()["pinMarkerPrefix"]
    pin_type = pins.get("type", DEFAULT_PIN_TYPE)
    radius = float(pins.get("radius", DEFAULT_PIN_RADIUS))
    u, v, mirrored_coordinate = _PIN_PLANES[pins.get("axis", "X")]
    planned = []
    for target in pins["collections"]:
        for order in range(1, count + 1):
            angle = 2.0 * math.pi * (order - 1) / count
            location = [0.0, 0.0, 0.0]
            if count > 1:
                location = [radius * (a * math.cos(angle) + b * math.sin(angle)) for a, b in zip(u, v)]
            if target.get("mirror", False):
                location[mirrored_coordinate] = -location[mirrored_coordinate]
            planned.append(PlannedPin(
                name=f"{prefix}{name}_{target['label']}_{order:02d}__{pin_type}",
                collection=target["collection"].format_map({"name": name}),
                location=tuple(location),
                label=f"P{order:02d}",
                type=pin_type,
                order=order,
            ))
    return planned


# ---------------------------------------------------------------------------
# Applying
# ---------------------------------------------------------------------------

class _Builder:
    def __init__(self, scene: Any, data: Any):
        self.scene = scene
        self.data = data
        self.created: list[str] = []

    def collection(self, path: str) -> Any:
        """The collection at ``path``, created where missing. A collection of the same name in
        another place or another scene is not reused."""
        segments = scene_collections.split_path(path)
        current = scene_collections.find_collection(self.scene.collection, segments[0])
        for depth, segment in enumerate(segments):
            if depth == 0:
                parent, child = self.scene.collection, current
            else:
                parent = current
                child = next((c for c in parent.children if scene_collections.same_name(c.name, segment)), None)
            if child is None:
                child = self.data.collections.new(segment)
                parent.children.link(child)
                self.created.append("/".join(segments[: depth + 1]))
            current = child
        return current

    def has_object(self, name: str) -> bool:
        return any(scene_collections.same_name(obj.name, name) for obj in self.scene.objects)

    def object(self, planned: PlannedObject) -> None:
        if self.has_object(planned.name):
            return
        mesh = None if planned.type == "EMPTY" else _primitive_mesh(self.data, planned.name, planned.type)
        obj = self.data.objects.new(planned.name, mesh)
        if mesh is None:
            obj.empty_display_type = "PLAIN_AXES"
        obj.location = planned.location
        obj.rotation_euler = planned.rotation
        obj.scale = planned.scale
        self.collection(planned.collection).objects.link(obj)
        self.created.append(planned.name)

    def pins(self, path: str, pins: list[PlannedPin]) -> None:
        """Seed one ring. Pins already there are only touched to make room for more of them."""
        collection = self.collection(path)
        existing = {}
        for obj in collection.objects:
            order = _pin_order(obj)
            if order:
                existing.setdefault(order, obj)
        if len(existing) >= len(pins):
            return
        for pin in pins:
            obj = existing.get(pin.order)
            if obj is None:
                obj = self.data.objects.new(pin.name, None)
                obj.empty_display_type = "PLAIN_AXES"
                obj[project_domain.property_key("pin_name")] = pin.label
                obj[project_domain.property_key("pin_type")] = pin.type
                obj[project_domain.property_key("pin_order")] = pin.order
                collection.objects.link(obj)
                self.created.append(pin.name)
            obj.location = pin.location


def _pin_order(obj: Any) -> int:
    for key in (project_domain.property_key("pin_order"), *project_domain.legacy_property_keys("pin_order")):
        try:
            return int(obj.get(key))
        except (TypeError, ValueError):
            continue
    return 0


def _primitive_mesh(data: Any, name: str, kind: str) -> Any:
    import bmesh

    mesh = data.meshes.new(name)
    shape = bmesh.new()
    if kind == "CYLINDER":
        bmesh.ops.create_cone(shape, cap_ends=True, segments=32, radius1=1.0, radius2=1.0, depth=2.0)
    else:
        bmesh.ops.create_cube(shape, size=2.0)
    shape.to_mesh(mesh)
    shape.free()
    return mesh


def apply(scene: Any, data: Any, planned: Plan) -> list[str]:
    """Create what ``planned`` has and the scene doesn't. Returns the names created, in order.

    ``data`` is ``bpy.data``, passed in so tests can use a fake.
    """
    builder = _Builder(scene, data)
    for path in planned.collections:
        builder.collection(path)
    for obj in planned.objects:
        builder.object(obj)
    rings: dict = {}
    for pin in planned.pins:
        rings.setdefault(pin.collection, []).append(pin)
    for path, pins in rings.items():
        builder.pins(path, pins)
    return builder.created
