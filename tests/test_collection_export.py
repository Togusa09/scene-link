"""Collection exports: what is exported, marker names, sidecars, and the scene left as it was."""


import unittest
from unittest.mock import MagicMock, patch

from scene_link import collection_export, operators, project_domain, scene_collections

# Minimal mock helpers
# ---------------------------------------------------------------------------

_next_pointer = 0


def _ptr():
    """Return a unique integer for use as a mock as_pointer() value."""
    global _next_pointer
    _next_pointer += 1
    return _next_pointer


class MockCollection:
    """Mock Blender collection supporting both attribute and dict-like custom property access."""
    def __init__(self, name):
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "children", [])
        objects_mock = MagicMock()
        objects_mock.__iter__.side_effect = lambda: iter([])
        objects_mock.__len__.side_effect = lambda: 0
        objects_mock.link = MagicMock()
        object.__setattr__(self, "objects", objects_mock)
        object.__setattr__(self, "_ptr", _ptr())
        object.__setattr__(self, "_export_part_kind", None)
        # Add library and override_library attributes (for linked detection)
        object.__setattr__(self, "library", None)
        object.__setattr__(self, "override_library", None)

    def __setattr__(self, name, value):
        if name == "export_part_kind":
            object.__setattr__(self, "_export_part_kind", value)
            return
        object.__setattr__(self, name, value)

    def __getattr__(self, name):
        if name == "export_part_kind":
            return object.__getattribute__(self, "_export_part_kind")
        raise AttributeError(f"MockCollection has no attribute '{name}'")
    
    def as_pointer(self):
        return self._ptr
    
    def get(self, key, default=None):
        """Dict-like interface for custom properties."""
        if key == "export_part_kind" and self._export_part_kind is not None:
            return self._export_part_kind
        return default
    
    def __getitem__(self, key):
        """Dict bracket access for custom properties."""
        return self.get(key)


def make_collection(name, children=None, objects=None):
    """Return a mock Blender collection supporting custom property access."""
    col = MockCollection(name)
    col.children = list(children or [])
    
    # Handle objects parameter
    if objects:
        col.objects = MagicMock()
        objects_list = list(objects)
        col.objects.__iter__.side_effect = lambda: iter(objects_list)
        col.objects.__len__.side_effect = lambda: len(objects_list)
        col.objects.__getitem__.side_effect = objects_list.__getitem__
        col.objects.link = MagicMock()
    
    return col


def make_object(name="Obj", hidden=False):
    """Return a duck-typed mock that satisfies Object usage in operators."""
    obj = MagicMock()
    obj.name = name
    ptr = _ptr()
    obj.as_pointer.return_value = ptr
    obj.hide_get = MagicMock(return_value=hidden)
    return obj


def make_context(view_layer=None):
    """Return a minimal context mock."""
    ctx = MagicMock()
    if view_layer is not None:
        ctx.view_layer = view_layer
    return ctx


def make_scene(root_collection):
    """Return a scene mock with the given collection as scene.collection."""
    scene = MagicMock()
    scene.collection = root_collection
    return scene


# ---------------------------------------------------------------------------
# Tests: _is_object_hidden
# ---------------------------------------------------------------------------

class TestIsObjectHidden(unittest.TestCase):

    def test_visible_object_returns_false(self):
        ctx = make_context()
        obj = make_object(hidden=False)
        self.assertFalse(collection_export.is_object_hidden(ctx, obj))

    def test_hidden_object_returns_true(self):
        ctx = make_context()
        obj = make_object(hidden=True)
        self.assertTrue(collection_export.is_object_hidden(ctx, obj))

    def test_typeerror_falls_back_to_no_arg_hide_get(self):
        """If hide_get(view_layer=...) raises TypeError, fallback hide_get() is used."""
        ctx = make_context()
        obj = MagicMock()
        obj.as_pointer.return_value = _ptr()
        # Raise TypeError on the keyword call, return False on the positional fallback.
        obj.hide_get.side_effect = [TypeError("unsupported kwarg"), False]
        result = collection_export.is_object_hidden(ctx, obj)
        self.assertFalse(result)


# ---------------------------------------------------------------------------
# Tests: _collect_collection_objects
# ---------------------------------------------------------------------------

class TestCollectCollectionObjects(unittest.TestCase):

    def test_empty_collection_returns_empty_list(self):
        ctx = make_context()
        col = make_collection("EXP_Ship_Hull")
        result = collection_export.collection_objects(ctx, col, use_visible=False)
        self.assertEqual(result, [])

    def test_objects_in_root_collection_collected(self):
        ctx = make_context()
        obj_a = make_object("A")
        obj_b = make_object("B")
        col = make_collection("EXP_Ship_Hull", objects=[obj_a, obj_b])
        result = collection_export.collection_objects(ctx, col, use_visible=False)
        self.assertCountEqual(result, [obj_a, obj_b])

    def test_objects_in_child_collections_collected(self):
        ctx = make_context()
        obj_a = make_object("A")
        obj_b = make_object("B")
        child = make_collection("Sub", objects=[obj_b])
        root = make_collection("EXP_Ship_Hull", children=[child], objects=[obj_a])
        result = collection_export.collection_objects(ctx, root, use_visible=False)
        self.assertCountEqual(result, [obj_a, obj_b])

    def test_duplicate_objects_across_subcollections_deduplicated(self):
        ctx = make_context()
        shared_obj = make_object("Shared")
        child1 = make_collection("Sub1", objects=[shared_obj])
        child2 = make_collection("Sub2", objects=[shared_obj])
        root = make_collection("EXP_Ship_Hull", children=[child1, child2])
        result = collection_export.collection_objects(ctx, root, use_visible=False)
        self.assertEqual(len(result), 1)

    def test_hidden_objects_excluded_when_flag_false(self):
        ctx = make_context()
        visible = make_object("Visible", hidden=False)
        hidden = make_object("Hidden", hidden=True)
        col = make_collection("EXP_Ship_Hull", objects=[visible, hidden])
        result = collection_export.collection_objects(ctx, col, use_visible=True)
        self.assertIn(visible, result)
        self.assertNotIn(hidden, result)

    def test_hidden_objects_included_when_flag_true(self):
        ctx = make_context()
        visible = make_object("Visible", hidden=False)
        hidden = make_object("Hidden", hidden=True)
        col = make_collection("EXP_Ship_Hull", objects=[visible, hidden])
        result = collection_export.collection_objects(ctx, col, use_visible=False)
        self.assertCountEqual(result, [visible, hidden])


# ---------------------------------------------------------------------------
# Tests: _find_top_level_export_objects
# ---------------------------------------------------------------------------

class TestFindTopLevelExportObjects(unittest.TestCase):

    def test_returns_objects_without_parent_as_top_level(self):
        obj_a = make_object("A")
        obj_b = make_object("B")
        obj_a.parent = None
        obj_b.parent = None

        result = collection_export.top_level_objects([obj_a, obj_b])
        self.assertCountEqual(result, [obj_a, obj_b])

    def test_excludes_children_of_exported_parent(self):
        parent = make_object("Parent")
        child = make_object("Child")
        parent.parent = None
        child.parent = parent

        result = collection_export.top_level_objects([parent, child])
        self.assertEqual(result, [parent])

    def test_treats_external_parent_as_top_level_for_export_scope(self):
        external_parent = make_object("ExternalParent")
        child = make_object("Child")
        child.parent = external_parent

        result = collection_export.top_level_objects([child])
        self.assertEqual(result, [child])


# ---------------------------------------------------------------------------
# Tests: _resolve_refreshed_export_filename
# ---------------------------------------------------------------------------

class TestResolveRefreshedExportFilename(unittest.TestCase):

    def test_regenerate_mode_uses_expected_filename(self):
        result = operators._resolve_refreshed_export_filename(
            current_export_path="/path/to/Assets/_Game/Models/CustomName.fbx",
            expected_filename="Model_Expected_Name",
            refresh_filename=True,
        )
        self.assertEqual(result, "Model_Expected_Name")

    def test_preserve_mode_keeps_existing_filename_stem(self):
        result = operators._resolve_refreshed_export_filename(
            current_export_path="/path/to/Assets/_Game/Models/CustomName.fbx",
            expected_filename="Model_Expected_Name",
            refresh_filename=False,
        )
        self.assertEqual(result, "CustomName")

    def test_preserve_mode_falls_back_when_path_missing(self):
        result = operators._resolve_refreshed_export_filename(
            current_export_path="",
            expected_filename="Model_Expected_Name",
            refresh_filename=False,
        )
        self.assertEqual(result, "Model_Expected_Name")

    def test_preserve_mode_falls_back_when_path_has_no_stem(self):
        result = operators._resolve_refreshed_export_filename(
            current_export_path="   ",
            expected_filename="Model_Expected_Name",
            refresh_filename=False,
        )
        self.assertEqual(result, "Model_Expected_Name")


class TestFindCollection(unittest.TestCase):

    def test_exact_name_wins_over_a_numbered_one(self):
        numbered, exact = make_collection("EXP_Hull.001"), make_collection("EXP_Hull")
        root = make_collection("Scene", children=[numbered, exact])
        self.assertIs(scene_collections.find_collection(root, "EXP_Hull"), exact)
        self.assertIsNone(scene_collections.find_collection(root, "EXP_Deck"))

    def test_path_ignores_blender_suffixes(self):
        hull = make_collection("EXP_Hull.002")
        root = make_collection("Scene", children=[make_collection("90_Export.001", children=[hull])])
        self.assertIs(scene_collections.find_collection_path(root, "90_Export/EXP_Hull"), hull)
        self.assertIsNone(scene_collections.find_collection_path(root, "90_Export/EXP_Deck"))

    def test_a_cycle_ends(self):
        root = make_collection("Root")
        root.children = [root]
        self.assertIsNone(scene_collections.find_collection(root, "Missing"))
        self.assertEqual(scene_collections.ancestry(root, make_collection("Other")), [])


class TestResolvePartCollection(unittest.TestCase):

    def setUp(self):
        self.bridge = make_collection("EXP_01_Bridge.001")
        self.hull = make_collection("EXP_Ship_Hull")
        self.export = make_collection("90_Export", children=[
            make_collection("EXP_Hull", children=[self.hull]),
            make_collection("EXP_Deck", children=[self.bridge, make_collection("EXP_Deck_02_Hab")]),
        ])
        self.scene = make_scene(make_collection("Scene", children=[self.export]))

    def resolve(self, kind, section=None):
        return operators.resolve_part_collection(self.scene, "SPACECRAFT", kind, section)

    def test_section_picks_the_child(self):
        self.assertEqual(self.resolve("DECK", "01_Bridge"), (self.bridge, None))
        self.assertEqual(self.resolve("DECK", "02_Hab")[0].name, "EXP_Deck_02_Hab")

    def test_an_only_child_needs_no_section(self):
        self.assertEqual(self.resolve("HULL"), (self.hull, None))

    def test_problems_are_named(self):
        self.assertIn("2 collections", self.resolve("DECK")[1])
        self.assertIn("section 'X'", self.resolve("DECK", "X")[1])
        self.assertIn("90_Export/EXP_Module", self.resolve("MODULE", "X")[1])
        self.assertIn("no part kind", self.resolve("TURRET")[1])


class TestMarkerToken(unittest.TestCase):
    """Markers use the token the part's own exported file has, so the engine finds it."""

    def token(self, collection, *folders, linked=False):
        scene_root = make_collection("Scene", children=list(folders))
        return collection_export.marker_token(scene_root, "SPACECRAFT", collection, {"name": "Shuttle"}, linked)

    def test_a_modules_folder(self):
        airlock = make_collection("Airlock")
        self.assertEqual(self.token(airlock, make_collection("03_Modules", children=[airlock])), "Module_Airlock")

    def test_the_part_kind_is_not_repeated(self):
        deck = make_collection("Deck_01_Bridge")
        self.assertEqual(self.token(deck, make_collection("02_Decks", children=[deck])), "Deck_01_Bridge")

    def test_an_export_collection(self):
        airlock = make_collection("EXP_Airlock_Main.001")
        export = make_collection("90_Export", children=[make_collection("EXP_Module", children=[airlock])])
        self.assertEqual(self.token(airlock, export), "Module_Airlock_Main")

    def test_a_hull_export_uses_its_file_token_and_other_hull_collections_keep_their_name(self):
        ship, shell = make_collection("EXP_Ship_Hull"), make_collection("Shell")
        export = make_collection("90_Export", children=[make_collection("EXP_Hull", children=[ship])])
        folders = (export, make_collection("01_Hull", children=[shell]))
        self.assertEqual(self.token(ship, *folders), "Hull")
        self.assertEqual(self.token(shell, *folders), "Hull_Shell")

    def test_the_nearest_folder_wins(self):
        cabin = make_collection("Cabin")
        folders = make_collection("03_Modules", children=[make_collection("02_Decks", children=[cabin])])
        self.assertEqual(self.token(cabin, folders), "Deck_Cabin")

    def test_an_authoring_collection_with_a_matching_export(self):
        authored = make_collection("Airlock_Main")
        export = make_collection("90_Export", children=[
            make_collection("EXP_Module", children=[make_collection("EXP_Airlock_Main")]),
        ])
        self.assertEqual(self.token(authored, make_collection("Working", children=[authored]), export), "Module_Airlock_Main")

    def test_generic_and_unknown_collections_use_their_own_name(self):
        vent, thing = make_collection("Vent A.003"), make_collection("Thing")
        export = make_collection("90_Export", children=[make_collection("EXP_Generic", children=[vent])])
        folders = (export, make_collection("Stuff", children=[thing]))
        self.assertEqual(self.token(vent, *folders), "Vent_A")
        self.assertEqual(self.token(thing, *folders), "Thing")

    def test_metadata_decides_for_linked_collections_only(self):
        part = make_collection("DockingPort_Standard")
        part.export_part_kind = "module"
        self.assertEqual(self.token(part, linked=True), "Module_DockingPort_Standard")
        folder = make_collection("01_Hull", children=[part])
        self.assertEqual(self.token(part, folder), "Hull_DockingPort_Standard")
        self.assertEqual(self.token(part, folder, linked=True), "Module_DockingPort_Standard")


class PropertyObject(dict):
    def __init__(self, name, **properties):
        super().__init__(properties)
        self.name = name


class TestMetadataSidecar(unittest.TestCase):

    def test_object_properties(self):
        read = collection_export.object_properties
        self.assertEqual(read(PropertyObject("A", scenelink_collision_domain="MOVABLE")), {"collision_domain": "MOVABLE"})
        self.assertEqual(read(PropertyObject("A", space1_collision_domain="INTERNAL")), {"collision_domain": "INTERNAL"})
        self.assertEqual(read(PropertyObject("Door_external_hifi.002")), {"collision_domain": "EXTERNAL_HIFI"})
        self.assertEqual(read(PropertyObject("Door")), {})

    def test_content(self):
        objects = [PropertyObject("B", scenelink_collision_domain="MOVABLE"), PropertyObject("A")]
        content = collection_export.build_metadata_sidecar(
            "C:/Game/Assets/X/Model_A.fbx", "SPACECRAFT", "HULL", "EXP_Ship_Hull",
            {"faction": "NASA", "name": "Shuttle", "role": ""}, objects,
        )
        self.assertEqual(content, {
            "formatVersion": 1,
            "project": "Space1",
            "file": "Model_A.fbx",
            "assetType": "SPACECRAFT",
            "partKind": "HULL",
            "collection": "EXP_Ship_Hull",
            "metadata": {
                "faction": {"value": "LEGACY", "label": "Legacy"},
                "name": {"value": "Shuttle", "label": "Shuttle"},
            },
            "objects": {"B": {"collision_domain": "MOVABLE"}},
        })


class TestExportCollection(unittest.TestCase):

    def export(self, asset_type="SPACECRAFT", part_kind="GENERIC", sidecar=False, fbx=None):
        project_domain.active()["export"] = {"metadataSidecar": sidecar}
        thing = make_object("Thing")
        thing.parent = None
        collection = make_collection("EXP_Thing", objects=[thing])
        context = make_context()
        context.view_layer.layer_collection.children = []
        with patch.object(collection_export, "run_fbx_export", side_effect=fbx) as run, \
             patch.object(collection_export, "write_metadata_sidecar") as sidecar_file, \
             patch.object(collection_export, "_write_pin_manifest") as pins, \
             patch.object(collection_export, "create_instance_markers", return_value=[]) as markers:
            result = collection_export.export_collection(
                context, collection, "C:/Game/Assets/Thing.fbx", asset_type=asset_type, part_kind=part_kind
            )
        return result, run, sidecar_file, pins, markers

    def test_only_the_collections_objects_are_exported(self):
        result, run, *_ = self.export()
        self.assertTrue(result.ok)
        run.assert_called_once_with("C:/Game/Assets/Thing.fbx", use_selection=True, use_visible=False)

    def test_the_part_kind_decides_the_extras(self):
        _, _, _, pins, markers = self.export("SPACECRAFT", "GENERIC")
        self.assertFalse(pins.called or markers.called)
        _, _, _, pins, markers = self.export("SPACECRAFT", "DECK")
        self.assertTrue(markers.called and not pins.called)
        _, _, _, pins, markers = self.export("SPLICING_CONNECTOR", "SOCKET")
        self.assertTrue(pins.called and not markers.called)
        self.assertIs(pins.call_args.args[1]["mirror"], True)

    def test_the_sidecar_is_optional(self):
        self.assertFalse(self.export(sidecar=False)[2].called)
        self.assertTrue(self.export(sidecar=True)[2].called)

    def test_a_failed_export_is_reported_and_writes_no_sidecar(self):
        result, _, sidecar_file, *_ = self.export(sidecar=True, fbx=RuntimeError("disk full"))
        self.assertEqual((result.ok, result.error), (False, "disk full"))
        self.assertFalse(sidecar_file.called)

    def test_an_empty_collection_is_an_error(self):
        result = collection_export.export_collection(
            make_context(), make_collection("EXP_Empty"), "x.fbx", asset_type="GENERAL", part_kind="MODEL"
        )
        self.assertIn("No objects in collection 'EXP_Empty'", result.error)
