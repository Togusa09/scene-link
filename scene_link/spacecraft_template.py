"""Helpers for creating the spacecraft template structure in Blender scenes.

The collection layout is still built in; roadmap step S6 makes scene templates
config-driven. Scene metadata is written through ``metadata_props``, so it uses
the project config's property prefix.
"""

import bpy

from . import metadata_props, project_domain


TOP_LEVEL_COLLECTIONS = (
    "00_Reference",
    "01_Hull",
    "02_Decks",
    "03_Modules",
    "04_Props",
    "05_Markers",
    "06_Collision",
    "07_LOD",
    "90_Export",
)

REFERENCE_COLLECTIONS = (
    "Reference_Datums",
    "Reference_Sections",
    "Reference_Openings",
    "Reference_Clearance",
)

DECK_CHILD_COLLECTIONS = (
    "Interior",
    "Structure",
    "SetDress",
    "Sockets",
    "Openings",
)

DEFAULT_MODULES = (
    "Module_Airlock_Main",
    "Module_DockingCollar_Port",
    "Module_ServiceCore",
)

DEFAULT_EXPORT_GROUPS = {
    "EXP_Hull": (
        "EXP_Ship_Hull",
    ),
    "EXP_Deck": (
        "EXP_01_Bridge",
        "EXP_02_Hab",
        "EXP_03_Engineering",
    ),
    "EXP_Module": (
        "EXP_Airlock_Main",
    ),
}


def _link_child_collection(parent, name):
    collection = bpy.data.collections.get(name)
    if collection is None:
        collection = bpy.data.collections.new(name)
    if collection not in parent.children[:]:
        parent.children.link(collection)
    return collection


def _link_scene_collection(scene, name):
    collection = bpy.data.collections.get(name)
    if collection is None:
        collection = bpy.data.collections.new(name)
    if collection not in scene.collection.children[:]:
        scene.collection.children.link(collection)
    return collection


def _deck_child_name(deck_name, child_name):
    return f"{deck_name}_{child_name}"


def _ensure_empty(name, collection, location=(0.0, 0.0, 0.0)):
    obj = bpy.data.objects.get(name)
    if obj is None:
        obj = bpy.data.objects.new(name, None)
        obj.empty_display_type = "PLAIN_AXES"
        obj.location = location
    if obj not in collection.objects[:]:
        collection.objects.link(obj)
    return obj


def _rehome_active_object(target_collection, name):
    obj = bpy.context.active_object
    obj.name = name
    if obj not in target_collection.objects[:]:
        target_collection.objects.link(obj)
    for owner in list(obj.users_collection):
        if owner != target_collection:
            owner.objects.unlink(obj)
    return obj


def populate_spacecraft_template(ship_name, deck_names=None, include_splicing_markers=False, seed_exports=True, scene=None):
    """Create the standard spacecraft collection and marker scaffold in the target scene."""
    scene = scene or bpy.context.scene
    deck_names = deck_names or ("Bridge", "Hab", "Engineering")

    metadata_props.set(scene, "asset_type", "SPACECRAFT")
    metadata_props.set(scene, "name", ship_name)
    metadata_props.set(scene, "ship_name", ship_name)
    # Default faction for new templates so typed spacecraft exports are
    # immediately valid: the first faction in the project config.
    faction = (
        metadata_props.get(scene, "faction")
        or metadata_props.get(scene, "family")
        or next(iter(project_domain.values("faction")), "")
    )
    metadata_props.set(scene, "faction", faction)
    metadata_props.set(scene, "family", faction)

    top_level = {name: _link_scene_collection(scene, name) for name in TOP_LEVEL_COLLECTIONS}

    for ref_name in REFERENCE_COLLECTIONS:
        _link_child_collection(top_level["00_Reference"], ref_name)

    hull = top_level["01_Hull"]
    for child_name in ("Hull_Exterior", "Hull_Structure", "Hull_Detail"):
        _link_child_collection(hull, child_name)

    decks_root = top_level["02_Decks"]
    for index, deck_name in enumerate(deck_names, start=1):
        deck_collection = _link_child_collection(decks_root, f"Deck_{index:02d}_{deck_name}")
        for child_name in DECK_CHILD_COLLECTIONS:
            _link_child_collection(deck_collection, _deck_child_name(deck_collection.name, child_name))

    modules_root = top_level["03_Modules"]
    for module_name in DEFAULT_MODULES:
        _link_child_collection(modules_root, module_name)

    markers = top_level["05_Markers"]
    for marker_name, location in (
        ("ShipRoot", (0.0, 0.0, 0.0)),
        ("ShipOrigin", (0.0, 0.0, 0.0)),
        ("Centerline_Fwd", (0.0, 6.0, 0.0)),
        ("Centerline_Aft", (0.0, -6.0, 0.0)),
        ("DeckPlane_01", (0.0, 0.0, 0.0)),
        ("DeckPlane_02", (0.0, 0.0, 2.8)),
        ("DeckPlane_03", (0.0, 0.0, 5.6)),
        ("BoundarySeam_Fwd", (0.0, 7.5, 0.0)),
        ("BoundarySeam_Aft", (0.0, -7.5, 0.0)),
        ("BoundarySeam_Port", (-3.5, 0.0, 0.0)),
        ("BoundarySeam_Starboard", (3.5, 0.0, 0.0)),
        ("AirlockAlign_Main", (3.0, 0.0, 0.0)),
        ("DockingAlign_Port", (-3.0, 1.5, 0.0)),
        ("DockingAlign_Starboard", (3.0, 1.5, 0.0)),
    ):
        _ensure_empty(marker_name, markers, location)

    if include_splicing_markers:
        _ensure_empty("PlugOriginMarker", markers, (3.1, 0.0, 1.0))
        _ensure_empty("CableConnectMarker", markers, (-3.1, 0.0, 1.0))

    if seed_exports:
        export_root = top_level["90_Export"]
        for group_name, export_names in DEFAULT_EXPORT_GROUPS.items():
            group_collection = _link_child_collection(export_root, group_name)
            for export_name in export_names:
                _link_child_collection(group_collection, export_name)

    return top_level


def create_example_utility_shuttle_blockout(
    scene=None,
    ship_name="Example_UtilityShuttle",
    deck_names=("Bridge", "Hab", "Engineering"),
):
    """Populate the active scene with a lightweight primitive blockout example."""
    scene = scene or bpy.context.scene
    populate_spacecraft_template(
        ship_name=ship_name,
        deck_names=deck_names,
        include_splicing_markers=True,
        seed_exports=True,
        scene=scene,
    )

    hull_collection = bpy.data.collections["Hull_Exterior"]
    bpy.ops.mesh.primitive_cylinder_add(location=(0.0, 0.0, 2.8), radius=2.5, depth=12.0, rotation=(1.5708, 0.0, 0.0))
    _rehome_active_object(hull_collection, "Hull_MainShell")
    bpy.ops.mesh.primitive_cube_add(location=(0.0, 6.5, 2.8))
    nose = _rehome_active_object(hull_collection, "Hull_NoseCap")
    nose.scale = (1.5, 0.8, 1.6)
    bpy.ops.mesh.primitive_cube_add(location=(0.0, -6.0, 2.8))
    tail = _rehome_active_object(hull_collection, "Hull_TailBlock")
    tail.scale = (1.8, 0.9, 1.7)

    for index, deck_label in enumerate(deck_names, start=1):
        deck_name = f"Deck_{index:02d}_{deck_label}"
        z_pos = 2.8 * (index - 1)
        deck_collection = bpy.data.collections.get(deck_name)
        if deck_collection is None or not deck_collection.children:
            continue
        interior_name = _deck_child_name(deck_name, "Interior")
        interior = bpy.data.collections.get(interior_name)
        if interior is None:
            continue
        bpy.ops.mesh.primitive_cube_add(location=(0.0, 0.0, z_pos))
        floor = _rehome_active_object(interior, f"{deck_name}_Floor")
        floor.scale = (2.0, 4.5, 0.1)
        bpy.ops.mesh.primitive_cube_add(location=(0.0, 0.0, z_pos + 0.9))
        cabin = _rehome_active_object(interior, f"{deck_name}_Cabin")
        cabin.scale = (1.8, 3.0, 0.8)

    airlock_collection = bpy.data.collections.get("Module_Airlock_Main")
    if airlock_collection is not None:
        bpy.ops.mesh.primitive_cube_add(location=(3.0, 0.0, 1.2))
        airlock = _rehome_active_object(airlock_collection, "Airlock_Blockout")
        airlock.scale = (0.8, 1.2, 1.1)

    ship_token = str(ship_name or "Example_UtilityShuttle").strip() or "Example_UtilityShuttle"
    ship_token = ship_token.replace(" ", "_")
    for obj_name in ("Hull_MainShell", "Hull_NoseCap", "Hull_TailBlock", "Airlock_Blockout"):
        obj = bpy.data.objects.get(obj_name)
        if obj:
            obj.name = f"{ship_token}_{obj_name}"

    metadata_props.set(scene, "ship_part_kind", "BLOCKOUT")
    metadata_props.set(scene, "ship_section", "Example")