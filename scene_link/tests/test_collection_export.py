
import unittest
from unittest.mock import MagicMock, patch
import sys
import os
from space1_unity_export import blender_context, operators

class TestSynthesizePrefabMarkerEmpties(unittest.TestCase):

    def setUp(self):
        # Patch bpy.data.objects.new without autospec (bpy may be a MagicMock)
        patcher_new = patch("bpy.data.objects.new")
        self.addCleanup(patcher_new.stop)
        self.mock_new = patcher_new.start()
        def make_empty_with_name(name, _):
            m = MagicMock()
            m.name = name
            return m
        self.mock_new.side_effect = make_empty_with_name

    def _make_instance_obj(self, instance_collection, part_kind=None):
        obj = MagicMock()
        obj.instance_type = "COLLECTION"
        obj.instance_collection = instance_collection
        obj.as_pointer.return_value = _ptr()
        # Patch _infer_part_kind_for_instance to return the desired part_kind for this obj (if needed)
        # (But we want to test the real inference, so do not patch by default)
        return obj

    def test_module_prefix(self):
        # Scene ancestry: 03_Modules -> Airlock
        airlock_col = make_collection("Airlock")
        modules_col = make_collection("03_Modules", children=[airlock_col])
        scene_col = make_collection("Scene", children=[modules_col])
        with patch("bpy.context.scene.collection", scene_col):
            export_collection = make_collection("EXP_Module_Airlock")
            obj = self._make_instance_obj(airlock_col)
            result = operators._synthesize_prefab_marker_empties(export_collection, [obj], ship_part_kind="MODULE")
            marker_names = [o.name for o in result]
            self.assertIn("Prefab_Module_Airlock_1", marker_names)

    def test_deck_prefix(self):
        # Scene ancestry: 02_Decks -> Bridge
        bridge_col = make_collection("Bridge")
        decks_col = make_collection("02_Decks", children=[bridge_col])
        scene_col = make_collection("Scene", children=[decks_col])
        with patch("bpy.context.scene.collection", scene_col):
            export_collection = make_collection("EXP_Deck_Bridge")
            obj = self._make_instance_obj(bridge_col)
            result = operators._synthesize_prefab_marker_empties(export_collection, [obj], ship_part_kind="DECK")
            marker_names = [o.name for o in result]
            self.assertIn("Prefab_Deck_Bridge_1", marker_names)

    def test_prop_prefix(self):
        # Scene ancestry: 04_Props -> Chair
        chair_col = make_collection("Chair")
        props_col = make_collection("04_Props", children=[chair_col])
        scene_col = make_collection("Scene", children=[props_col])
        with patch("bpy.context.scene.collection", scene_col):
            export_collection = make_collection("EXP_Prop_Chair")
            obj = self._make_instance_obj(chair_col)
            result = operators._synthesize_prefab_marker_empties(export_collection, [obj], ship_part_kind="PROP")
            marker_names = [o.name for o in result]
            self.assertIn("Prefab_Prop_Chair_1", marker_names)

    def test_hull_prefix(self):
        # Scene ancestry: 01_Hull -> Shell
        shell_col = make_collection("Shell")
        hull_col = make_collection("01_Hull", children=[shell_col])
        scene_col = make_collection("Scene", children=[hull_col])
        with patch("bpy.context.scene.collection", scene_col):
            export_collection = make_collection("EXP_Hull_Shell")
            obj = self._make_instance_obj(shell_col)
            result = operators._synthesize_prefab_marker_empties(export_collection, [obj], ship_part_kind="HULL")
            marker_names = [o.name for o in result]
            self.assertIn("Prefab_Hull_Shell_1", marker_names)


    def test_no_prefix_for_unknown_kind(self):
        # Scene ancestry: UnknownRoot -> Thing (should not match any known kind)
        thing_col = make_collection("Thing")
        unknown_col = make_collection("UnknownRoot", children=[thing_col])
        scene_col = make_collection("Scene", children=[unknown_col])
        with patch("bpy.context.scene.collection", scene_col):
            export_collection = make_collection("EXP_Unknown_Thing")
            obj = self._make_instance_obj(thing_col)
            result = operators._synthesize_prefab_marker_empties(export_collection, [obj], ship_part_kind="UNKNOWN")
            marker_names = [o.name for o in result]
            # If the ancestry does not match any known kind, marker should be skipped
            self.assertEqual(marker_names, [])

    def test_linked_library_collection_uses_export_part_kind_metadata(self):
        docking_col = make_collection("DockingPort_Standard")
        docking_col.library = object()
        docking_col.export_part_kind = "MODULE"

        scene_col = make_collection("Scene")
        with patch("bpy.context.scene.collection", scene_col):
            export_collection = make_collection("EXP_Ship_Hull")
            obj = self._make_instance_obj(docking_col)
            result = operators._synthesize_prefab_marker_empties(
                export_collection,
                [obj],
                ship_part_kind="HULL",
            )
            marker_names = [o.name for o in result]
            self.assertIn("Prefab_Module_DockingPort_Standard_1", marker_names)

    def test_normal_collection_uses_scene_ancestry_not_metadata(self):
        """Regression test: normal (non-linked) collections should use ancestry, not metadata.
        
        Even if a normal collection has export_part_kind="MODULE", if it's placed in
        a Hull scope (ancestry), the marker should use HULL, not MODULE. This ensures
        normal authoring workflows are not accidentally overridden by stray metadata.
        """
        # Scene hierarchy: 01_Hull -> NormalPart (non-linked collection with misleading metadata)
        normal_col = make_collection("NormalPart")
        normal_col.library = None  # Explicitly not linked
        normal_col.override_library = None  # Explicitly not linked via override
        normal_col.export_part_kind = "MODULE"  # Metadata says MODULE, but ancestry says HULL
        
        hull_col = make_collection("01_Hull", children=[normal_col])
        scene_col = make_collection("Scene", children=[hull_col])
        
        with patch("bpy.context.scene.collection", scene_col):
            export_collection = make_collection("EXP_Hull_NormalPart")
            obj = self._make_instance_obj(normal_col)
            # Explicitly mark obj as non-linked
            obj.library = None
            obj.override_library = None
            result = operators._synthesize_prefab_marker_empties(
                export_collection,
                [obj],
                ship_part_kind="HULL",
            )
            marker_names = [o.name for o in result]
            # Should use HULL from ancestry, NOT MODULE from metadata
            self.assertIn("Prefab_Hull_NormalPart_1", marker_names)
            self.assertNotIn("Prefab_Module_NormalPart_1", marker_names)
"""
Unit tests for collection-driven export helpers introduced in v2.1.0.

helpers (via lightweight mock objects) from operators.py:

    _sanitize_collection_token
    _expected_export_collection_name
    _find_collection_recursive
    _resolve_export_collection
    _is_object_hidden
    _collect_collection_objects
Run with:
    pytest tests/test_collection_export.py -v
"""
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
# Tests: _sanitize_collection_token
# ---------------------------------------------------------------------------

class TestSanitizeCollectionToken(unittest.TestCase):

    def test_none_returns_empty(self):
        self.assertEqual(operators._sanitize_collection_token(None), "")

    def test_empty_string_returns_empty(self):
        self.assertEqual(operators._sanitize_collection_token(""), "")

    def test_whitespace_only_returns_empty(self):
        self.assertEqual(operators._sanitize_collection_token("   "), "")

    def test_plain_word_unchanged(self):
        self.assertEqual(operators._sanitize_collection_token("Bridge"), "Bridge")

    def test_spaces_become_underscores(self):
        self.assertEqual(operators._sanitize_collection_token("Crew Quarters"), "Crew_Quarters")

    def test_leading_trailing_spaces_stripped(self):
        self.assertEqual(operators._sanitize_collection_token("  Airlock  "), "Airlock")

    def test_multiple_spaces_collapse_to_single_underscore(self):
        result = operators._sanitize_collection_token("Crew  Quarters")
        self.assertEqual(result, "Crew_Quarters")

    def test_existing_underscores_preserved(self):
        self.assertEqual(operators._sanitize_collection_token("Crew_Quarters"), "Crew_Quarters")

    def test_numeric_value_converted_to_string(self):
        result = operators._sanitize_collection_token(42)
        self.assertEqual(result, "42")


class TestBlenderSuffixNormalization(unittest.TestCase):

    def test_strip_blender_numeric_suffix(self):
        self.assertEqual(operators._strip_blender_numeric_suffix("Airlock_Main.001"), "Airlock_Main")

    def test_strip_blender_numeric_suffix_nonmatching(self):
        self.assertEqual(operators._strip_blender_numeric_suffix("Airlock_Main"), "Airlock_Main")


# ---------------------------------------------------------------------------
# Tests: _expected_export_collection_name
# ---------------------------------------------------------------------------

class TestExpectedExportCollectionName(unittest.TestCase):

    # HULL -------------------------------------------------------------------

    def test_hull_with_no_section(self):
        self.assertEqual(
            operators._expected_export_collection_name("HULL", None),
            "EXP_Ship_Hull",
        )

    def test_hull_with_section_ignored(self):
        """HULL always returns EXP_Ship_Hull regardless of section."""
        self.assertEqual(
            operators._expected_export_collection_name("HULL", "SomeSection"),
            "EXP_Ship_Hull",
        )

    def test_hull_lowercase_kind(self):
        self.assertEqual(
            operators._expected_export_collection_name("hull", None),
            "EXP_Ship_Hull",
        )

    # DECK -------------------------------------------------------------------

    def test_deck_with_section(self):
        self.assertEqual(
            operators._expected_export_collection_name("DECK", "Bridge"),
            "EXP_Deck_Bridge",
        )

    def test_deck_section_with_spaces(self):
        self.assertEqual(
            operators._expected_export_collection_name("DECK", "Crew Quarters"),
            "EXP_Deck_Crew_Quarters",
        )

    def test_deck_section_already_prefixed_deck(self):
        """Section already starting with 'Deck_' gets 'EXP_' prepended."""
        self.assertEqual(
            operators._expected_export_collection_name("DECK", "Deck_Bridge"),
            "EXP_Deck_Bridge",
        )

    def test_deck_section_already_full_exp_name(self):
        """Section that is already a full EXP_Deck_* is returned verbatim."""
        self.assertEqual(
            operators._expected_export_collection_name("DECK", "EXP_Deck_Bridge"),
            "EXP_Deck_Bridge",
        )

    def test_deck_without_section_returns_none(self):
        self.assertIsNone(operators._expected_export_collection_name("DECK", None))

    def test_deck_empty_section_returns_none(self):
        self.assertIsNone(operators._expected_export_collection_name("DECK", ""))

    def test_deck_whitespace_section_returns_none(self):
        self.assertIsNone(operators._expected_export_collection_name("DECK", "   "))

    # MODULE -----------------------------------------------------------------

    def test_module_with_section(self):
        self.assertEqual(
            operators._expected_export_collection_name("MODULE", "Airlock"),
            "EXP_Module_Airlock",
        )
    def test_module_section_already_prefixed_module(self):
        self.assertEqual(
            operators._expected_export_collection_name("MODULE", "Module_Airlock"),
            "EXP_Module_Airlock",
        )

    def test_module_section_already_full_exp_name(self):
        self.assertEqual(
            operators._expected_export_collection_name("MODULE", "EXP_Module_Airlock"),
            "EXP_Module_Airlock",
        )

    def test_module_without_section_returns_none(self):
        self.assertIsNone(operators._expected_export_collection_name("MODULE", None))


    def test_unknown_kind_with_section(self):
        result = operators._expected_export_collection_name("TURRET", "GunMount")
        self.assertEqual(result, "EXP_GunMount")

    def test_unknown_kind_with_exp_prefixed_section(self):
        result = operators._expected_export_collection_name("TURRET", "EXP_GunMount")
        self.assertEqual(result, "EXP_GunMount")

    def test_unknown_kind_without_section_returns_none(self):
        self.assertIsNone(operators._expected_export_collection_name("TURRET", None))


# ---------------------------------------------------------------------------
# Tests: _find_collection_recursive
# ---------------------------------------------------------------------------

class TestFindCollectionRecursive(unittest.TestCase):

    def test_none_root_returns_none(self):
        self.assertIsNone(operators._find_collection_recursive(None, "EXP_Ship_Hull"))

    def test_root_is_target(self):
        col = make_collection("EXP_Ship_Hull")
        result = operators._find_collection_recursive(col, "EXP_Ship_Hull")
        self.assertIs(result, col)

    def test_direct_child_found(self):
        child = make_collection("EXP_Ship_Hull")
        root = make_collection("90_Export", children=[child])
        result = operators._find_collection_recursive(root, "EXP_Ship_Hull")
        self.assertIs(result, child)

    def test_deeply_nested_found(self):
        deep = make_collection("EXP_Deck_Bridge")
        mid = make_collection("MidLevel", children=[deep])
        root = make_collection("90_Export", children=[mid])
        result = operators._find_collection_recursive(root, "EXP_Deck_Bridge")
        self.assertIs(result, deep)

    def test_not_found_returns_none(self):
        child = make_collection("EXP_Ship_Hull")
        root = make_collection("90_Export", children=[child])
        result = operators._find_collection_recursive(root, "EXP_Deck_Bridge")
        self.assertIsNone(result)

    def test_cycle_guard_prevents_infinite_recursion(self):
        """A collection that appears to reference itself via children should not loop."""
        root = make_collection("Root")
        # same pointer means visited guard fires on second visit
        root.children = [root]
        result = operators._find_collection_recursive(root, "NotPresent")
        self.assertIsNone(result)


# ---------------------------------------------------------------------------
# Tests: _resolve_export_collection
# ---------------------------------------------------------------------------

class TestResolveExportCollection(unittest.TestCase):

    def _make_scene_with_export_root(self, *exp_children):
        export_root = make_collection("90_Export", children=list(exp_children))
        scene_root = make_collection("Scene", children=[export_root])
        return make_scene(scene_root)

    def test_no_export_root_returns_error(self):
        # scene.collection has no 90_Export child
        scene_root = make_collection("Scene")
        scene = make_scene(scene_root)
        col, err = operators._resolve_export_collection(scene, "HULL", None)
        self.assertIsNone(col)
        self.assertIn("90_Export", err)

    def test_hull_found(self):
        hull_col = make_collection("EXP_Ship_Hull")
        scene = self._make_scene_with_export_root(hull_col)
        col, err = operators._resolve_export_collection(scene, "HULL", None)
        self.assertIs(col, hull_col)
        self.assertIsNone(err)

    def test_hull_found_in_grouped_export_collection(self):
        hull_leaf = make_collection("EXP_Ship_Hull")
        hull_group = make_collection("EXP_Hull", children=[hull_leaf])
        scene = self._make_scene_with_export_root(hull_group)
        col, err = operators._resolve_export_collection(scene, "HULL", None)
        self.assertIs(col, hull_leaf)
        self.assertIsNone(err)

    def test_deck_found_with_section(self):
        deck_col = make_collection("EXP_Deck_Bridge")
        scene = self._make_scene_with_export_root(deck_col)
        col, err = operators._resolve_export_collection(scene, "DECK", "Bridge")
        self.assertIs(col, deck_col)
        self.assertIsNone(err)

    def test_deck_found_with_grouped_plain_leaf_section(self):
        deck_leaf = make_collection("Bridge")
        deck_group = make_collection("EXP_Deck", children=[deck_leaf])
        scene = self._make_scene_with_export_root(deck_group)
        col, err = operators._resolve_export_collection(scene, "DECK", "Bridge")
        self.assertIs(col, deck_leaf)
        self.assertIsNone(err)

    def test_deck_found_with_grouped_prefixed_leaf_section(self):
        deck_leaf = make_collection("EXP_Bridge")
        deck_group = make_collection("EXP_Deck", children=[deck_leaf])
        scene = self._make_scene_with_export_root(deck_group)
        col, err = operators._resolve_export_collection(scene, "DECK", "Bridge")
        self.assertIs(col, deck_leaf)
        self.assertIsNone(err)

    def test_deck_without_section_returns_error(self):
        scene = self._make_scene_with_export_root()
        col, err = operators._resolve_export_collection(scene, "DECK", None)
        self.assertIsNone(col)
        self.assertIsNotNone(err)

    def test_missing_exp_collection_returns_error_with_name(self):
        # 90_Export exists but the target EXP_* collection is absent
        other_col = make_collection("EXP_Deck_Hab")
        scene = self._make_scene_with_export_root(other_col)
        col, err = operators._resolve_export_collection(scene, "HULL", None)
        self.assertIsNone(col)
        self.assertIn("EXP_Ship_Hull", err)

    def test_nested_grouped_export_collection_is_found(self):
        module_col = make_collection("EXP_Module_Airlock_Main")
        module_group = make_collection("EXP_Module", children=[module_col])
        scene = self._make_scene_with_export_root(module_group)
        col, err = operators._resolve_export_collection(scene, "MODULE", "Airlock_Main")
        self.assertIs(col, module_col)
        self.assertIsNone(err)


# ---------------------------------------------------------------------------
# Tests: _resolve_collection_export_objects
# ---------------------------------------------------------------------------

class TestResolveCollectionExportObjects(unittest.TestCase):

    def test_none_collection_returns_error(self):
        objects, err = operators._resolve_collection_export_objects(MagicMock(), None, use_visible=False)
        self.assertEqual(objects, [])
        self.assertIn("Target collection", err)

    def test_hidden_filter_inverts_visibility_flag(self):
        context = MagicMock()
        collection = make_collection("ExportRoot")
        export_objects = [make_object("VisiblePart")]

        with patch("space1_unity_export.operators._collect_collection_objects", return_value=export_objects) as mock_collect:
            objects, err = operators._resolve_collection_export_objects(context, collection, use_visible=True)

        self.assertEqual(objects, export_objects)
        self.assertEqual(err, "")
        mock_collect.assert_called_once_with(context, collection, include_hidden=False)

    def test_hidden_objects_allowed_when_visible_filter_off(self):
        context = MagicMock()
        collection = make_collection("ExportRoot")
        export_objects = [make_object("HiddenPart")]

        with patch("space1_unity_export.operators._collect_collection_objects", return_value=export_objects) as mock_collect:
            objects, err = operators._resolve_collection_export_objects(context, collection, use_visible=False)

        self.assertEqual(objects, export_objects)
        self.assertEqual(err, "")
        mock_collect.assert_called_once_with(context, collection, include_hidden=True)

    def test_empty_export_set_returns_error(self):
        context = MagicMock()
        collection = make_collection("ExportRoot")

        with patch("space1_unity_export.operators._collect_collection_objects", return_value=[]) as mock_collect:
            objects, err = operators._resolve_collection_export_objects(context, collection, use_visible=False)

        self.assertEqual(objects, [])
        self.assertIn("No exportable objects", err)
        mock_collect.assert_called_once_with(context, collection, include_hidden=True)


# ---------------------------------------------------------------------------
# Tests: _find_layer_collection_recursive
# ---------------------------------------------------------------------------

class TestFindLayerCollectionRecursive(unittest.TestCase):

    def _make_layer_collection(self, collection, children=None, pointer=None):
        layer = MagicMock()
        layer.collection = collection
        layer.children = list(children or [])
        layer.as_pointer.return_value = pointer if pointer is not None else _ptr()
        return layer

    def test_none_root_returns_none(self):
        target = make_collection("EXP_Ship_Hull")
        result = blender_context._find_layer_collection_recursive(None, target)
        self.assertIsNone(result)

    def test_none_target_returns_none(self):
        root_collection = make_collection("Root")
        root_layer = self._make_layer_collection(root_collection)
        result = blender_context._find_layer_collection_recursive(root_layer, None)
        self.assertIsNone(result)

    def test_root_is_target(self):
        target = make_collection("EXP_Ship_Hull")
        root_layer = self._make_layer_collection(target)
        result = blender_context._find_layer_collection_recursive(root_layer, target)
        self.assertIs(result, root_layer)

    def test_nested_target_found(self):
        root = make_collection("Root")
        mid = make_collection("Mid")
        target = make_collection("EXP_Deck_Bridge")

        target_layer = self._make_layer_collection(target)
        mid_layer = self._make_layer_collection(mid, children=[target_layer])
        root_layer = self._make_layer_collection(root, children=[mid_layer])

        result = blender_context._find_layer_collection_recursive(root_layer, target)
        self.assertIs(result, target_layer)

    def test_not_found_returns_none(self):
        root = make_collection("Root")
        target = make_collection("Missing")
        child = make_collection("Child")
        child_layer = self._make_layer_collection(child)
        root_layer = self._make_layer_collection(root, children=[child_layer])

        result = blender_context._find_layer_collection_recursive(root_layer, target)
        self.assertIsNone(result)

    def test_cycle_guard_prevents_infinite_recursion(self):
        root = make_collection("Root")
        target = make_collection("Missing")
        # Force a cycle by reusing the same as_pointer ID.
        root_layer = self._make_layer_collection(root, pointer=999)
        child_layer = self._make_layer_collection(make_collection("Child"), pointer=999)
        root_layer.children = [child_layer]
        child_layer.children = [root_layer]

        result = blender_context._find_layer_collection_recursive(root_layer, target)
        self.assertIsNone(result)


# ---------------------------------------------------------------------------
# Tests: _is_object_hidden
# ---------------------------------------------------------------------------

class TestIsObjectHidden(unittest.TestCase):

    def test_visible_object_returns_false(self):
        ctx = make_context()
        obj = make_object(hidden=False)
        self.assertFalse(operators._is_object_hidden(ctx, obj))

    def test_hidden_object_returns_true(self):
        ctx = make_context()
        obj = make_object(hidden=True)
        self.assertTrue(operators._is_object_hidden(ctx, obj))

    def test_typeerror_falls_back_to_no_arg_hide_get(self):
        """If hide_get(view_layer=...) raises TypeError, fallback hide_get() is used."""
        ctx = make_context()
        obj = MagicMock()
        obj.as_pointer.return_value = _ptr()
        # Raise TypeError on the keyword call, return False on the positional fallback.
        obj.hide_get.side_effect = [TypeError("unsupported kwarg"), False]
        result = operators._is_object_hidden(ctx, obj)
        self.assertFalse(result)


# ---------------------------------------------------------------------------
# Tests: _collect_collection_objects
# ---------------------------------------------------------------------------

class TestCollectCollectionObjects(unittest.TestCase):

    def test_empty_collection_returns_empty_list(self):
        ctx = make_context()
        col = make_collection("EXP_Ship_Hull")
        result = operators._collect_collection_objects(ctx, col, include_hidden=True)
        self.assertEqual(result, [])

    def test_objects_in_root_collection_collected(self):
        ctx = make_context()
        obj_a = make_object("A")
        obj_b = make_object("B")
        col = make_collection("EXP_Ship_Hull", objects=[obj_a, obj_b])
        result = operators._collect_collection_objects(ctx, col, include_hidden=True)
        self.assertCountEqual(result, [obj_a, obj_b])

    def test_objects_in_child_collections_collected(self):
        ctx = make_context()
        obj_a = make_object("A")
        obj_b = make_object("B")
        child = make_collection("Sub", objects=[obj_b])
        root = make_collection("EXP_Ship_Hull", children=[child], objects=[obj_a])
        result = operators._collect_collection_objects(ctx, root, include_hidden=True)
        self.assertCountEqual(result, [obj_a, obj_b])

    def test_duplicate_objects_across_subcollections_deduplicated(self):
        ctx = make_context()
        shared_obj = make_object("Shared")
        child1 = make_collection("Sub1", objects=[shared_obj])
        child2 = make_collection("Sub2", objects=[shared_obj])
        root = make_collection("EXP_Ship_Hull", children=[child1, child2])
        result = operators._collect_collection_objects(ctx, root, include_hidden=True)
        self.assertEqual(len(result), 1)

    def test_hidden_objects_excluded_when_flag_false(self):
        ctx = make_context()
        visible = make_object("Visible", hidden=False)
        hidden = make_object("Hidden", hidden=True)
        col = make_collection("EXP_Ship_Hull", objects=[visible, hidden])
        result = operators._collect_collection_objects(ctx, col, include_hidden=False)
        self.assertIn(visible, result)
        self.assertNotIn(hidden, result)

    def test_hidden_objects_included_when_flag_true(self):
        ctx = make_context()
        visible = make_object("Visible", hidden=False)
        hidden = make_object("Hidden", hidden=True)
        col = make_collection("EXP_Ship_Hull", objects=[visible, hidden])
        result = operators._collect_collection_objects(ctx, col, include_hidden=True)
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

        result = operators._find_top_level_export_objects([obj_a, obj_b])
        self.assertCountEqual(result, [obj_a, obj_b])

    def test_excludes_children_of_exported_parent(self):
        parent = make_object("Parent")
        child = make_object("Child")
        parent.parent = None
        child.parent = parent

        result = operators._find_top_level_export_objects([parent, child])
        self.assertEqual(result, [parent])

    def test_treats_external_parent_as_top_level_for_export_scope(self):
        external_parent = make_object("ExternalParent")
        child = make_object("Child")
        child.parent = external_parent

        result = operators._find_top_level_export_objects([child])
        self.assertEqual(result, [child])


# ---------------------------------------------------------------------------
# Tests: discover_ship_sections
# ---------------------------------------------------------------------------

class TestDiscoverShipSections(unittest.TestCase):

    def test_unsupported_part_kind_returns_unsupported(self):
        scene = make_scene(make_collection("Scene"))
        result = operators.discover_ship_sections(scene, "HULL")
        self.assertEqual(result["source"], "UNSUPPORTED")
        self.assertEqual(result["sections"], [])

    def test_missing_scene_collection_returns_none(self):
        scene = MagicMock()
        scene.collection = None
        result = operators.discover_ship_sections(scene, "DECK")
        self.assertEqual(result["source"], "NONE")
        self.assertEqual(result["sections"], [])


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

    def test_deck_sections_discovered_from_exp_collections(self):
        exp_deck_a = make_collection("EXP_Deck_01_Bridge")
        exp_deck_b = make_collection("EXP_Deck_02_Hab")
        export_root = make_collection("90_Export", children=[exp_deck_a, exp_deck_b])
        scene_root = make_collection("Scene", children=[export_root])
        scene = make_scene(scene_root)

        result = operators.discover_ship_sections(scene, "DECK")
        self.assertEqual(result["source"], "EXP")
        self.assertEqual(result["sections"], ["01_Bridge", "02_Hab"])

    def test_deck_sections_discovered_from_grouped_exp_collections(self):
        exp_deck_a = make_collection("EXP_Deck_01_Bridge")
        exp_deck_b = make_collection("EXP_Deck_02_Hab")
        grouped = make_collection("EXP_Deck", children=[exp_deck_a, exp_deck_b])
        export_root = make_collection("90_Export", children=[grouped])
        scene_root = make_collection("Scene", children=[export_root])
        scene = make_scene(scene_root)

        result = operators.discover_ship_sections(scene, "DECK")
        self.assertEqual(result["source"], "EXP")
        self.assertEqual(result["sections"], ["01_Bridge", "02_Hab"])

    def test_module_sections_discovered_from_exp_collections(self):
        exp_mod_a = make_collection("EXP_Module_Airlock_Main")
        exp_mod_b = make_collection("EXP_Module_Cargo_Bay")
        export_root = make_collection("90_Export", children=[exp_mod_a, exp_mod_b])
        scene_root = make_collection("Scene", children=[export_root])
        scene = make_scene(scene_root)

        result = operators.discover_ship_sections(scene, "MODULE")
        self.assertEqual(result["source"], "EXP")
        self.assertEqual(result["sections"], ["Airlock_Main", "Cargo_Bay"])

    def test_deck_sections_discovered_from_grouped_plain_leaf_collections(self):
        deck_group = make_collection(
            "EXP_Deck",
            children=[make_collection("01_Bridge"), make_collection("02_Hab")],
        )
        export_root = make_collection("90_Export", children=[deck_group])
        scene_root = make_collection("Scene", children=[export_root])
        scene = make_scene(scene_root)

        result = operators.discover_ship_sections(scene, "DECK")
        self.assertEqual(result["source"], "EXP")
        self.assertEqual(result["sections"], ["01_Bridge", "02_Hab"])

    def test_deck_sections_discovered_from_grouped_prefixed_leaf_collections(self):
        deck_group = make_collection(
            "EXP_Deck",
            children=[make_collection("EXP_01_Bridge"), make_collection("EXP_02_Hab")],
        )
        export_root = make_collection("90_Export", children=[deck_group])
        scene_root = make_collection("Scene", children=[export_root])
        scene = make_scene(scene_root)

        result = operators.discover_ship_sections(scene, "DECK")
        self.assertEqual(result["source"], "EXP")
        self.assertEqual(result["sections"], ["01_Bridge", "02_Hab"])

    def test_module_sections_discovered_from_grouped_plain_leaf_collections(self):
        module_group = make_collection(
            "EXP_Module",
            children=[make_collection("Airlock_Main"), make_collection("Cargo_Bay")],
        )
        export_root = make_collection("90_Export", children=[module_group])
        scene_root = make_collection("Scene", children=[export_root])
        scene = make_scene(scene_root)

        result = operators.discover_ship_sections(scene, "MODULE")
        self.assertEqual(result["source"], "EXP")
        self.assertEqual(result["sections"], ["Airlock_Main", "Cargo_Bay"])

    def test_module_sections_discovered_from_grouped_prefixed_leaf_collections(self):
        module_group = make_collection(
            "EXP_Module",
            children=[make_collection("EXP_Airlock_Main"), make_collection("EXP_Cargo_Bay")],
        )
        export_root = make_collection("90_Export", children=[module_group])
        scene_root = make_collection("Scene", children=[export_root])
        scene = make_scene(scene_root)

        result = operators.discover_ship_sections(scene, "MODULE")
        self.assertEqual(result["source"], "EXP")
        self.assertEqual(result["sections"], ["Airlock_Main", "Cargo_Bay"])

    def test_module_sections_discovered_from_grouped_prefixed_leaf_collections_with_suffix(self):
        module_group = make_collection(
            "EXP_Module",
            children=[make_collection("EXP_Airlock_Main.001"), make_collection("EXP_Cargo_Bay")],
        )
        export_root = make_collection("90_Export", children=[module_group])
        scene_root = make_collection("Scene", children=[export_root])
        scene = make_scene(scene_root)

        result = operators.discover_ship_sections(scene, "MODULE")
        self.assertEqual(result["source"], "EXP")
        self.assertEqual(result["sections"], ["Airlock_Main", "Cargo_Bay"])

    def test_template_used_when_exp_missing_for_deck(self):
        deck_a = make_collection("Deck_01_Bridge")
        deck_b = make_collection("Deck_02_Hab")
        decks_root = make_collection("02_Decks", children=[deck_a, deck_b])
        scene_root = make_collection("Scene", children=[decks_root])
        scene = make_scene(scene_root)

        result = operators.discover_ship_sections(scene, "DECK")
        self.assertEqual(result["source"], "TEMPLATE")
        self.assertEqual(result["sections"], ["01_Bridge", "02_Hab"])

    def test_template_deck_suggestions_ignore_nested_children(self):
        deck_a = make_collection("Deck_01_Bridge")
        nested_child = make_collection("Deck_01_Bridge_Interior")
        deck_a.children = [nested_child]

        decks_root = make_collection("02_Decks", children=[deck_a])
        scene_root = make_collection("Scene", children=[decks_root])
        scene = make_scene(scene_root)

        result = operators.discover_ship_sections(scene, "DECK")
        self.assertEqual(result["source"], "TEMPLATE")
        self.assertEqual(result["sections"], ["01_Bridge"])

    def test_template_used_when_exp_missing_for_module(self):
        mod_a = make_collection("Module_Airlock_Main")
        mod_b = make_collection("Module_Cargo_Bay")
        modules_root = make_collection("03_Modules", children=[mod_a, mod_b])
        scene_root = make_collection("Scene", children=[modules_root])
        scene = make_scene(scene_root)

        result = operators.discover_ship_sections(scene, "MODULE")
        self.assertEqual(result["source"], "TEMPLATE")
        self.assertEqual(result["sections"], ["Airlock_Main", "Cargo_Bay"])

    def test_template_module_plain_names_are_supported(self):
        mod_a = make_collection("Airlock_Main")
        mod_b = make_collection("Cargo_Bay")
        modules_root = make_collection("03_Modules", children=[mod_a, mod_b])
        scene_root = make_collection("Scene", children=[modules_root])
        scene = make_scene(scene_root)

        result = operators.discover_ship_sections(scene, "MODULE")
        self.assertEqual(result["source"], "TEMPLATE")
        self.assertEqual(result["sections"], ["Airlock_Main", "Cargo_Bay"])

    def test_template_module_plain_names_strip_blender_suffix(self):
        mod_a = make_collection("Airlock_Main.001")
        mod_b = make_collection("Cargo_Bay")
        modules_root = make_collection("03_Modules", children=[mod_a, mod_b])
        scene_root = make_collection("Scene", children=[modules_root])
        scene = make_scene(scene_root)

        result = operators.discover_ship_sections(scene, "MODULE")
        self.assertEqual(result["source"], "TEMPLATE")
        self.assertEqual(result["sections"], ["Airlock_Main", "Cargo_Bay"])

    def test_template_module_suggestions_ignore_nested_children(self):
        mod_a = make_collection("Module_Airlock_Main")
        nested_child = make_collection("Module_Airlock_Main_Doors")
        mod_a.children = [nested_child]

        modules_root = make_collection("03_Modules", children=[mod_a])
        scene_root = make_collection("Scene", children=[modules_root])
        scene = make_scene(scene_root)

        result = operators.discover_ship_sections(scene, "MODULE")
        self.assertEqual(result["source"], "TEMPLATE")
        self.assertEqual(result["sections"], ["Airlock_Main"])

    def test_exp_precedence_over_template(self):
        exp_deck = make_collection("EXP_Deck_01_Bridge")
        export_root = make_collection("90_Export", children=[exp_deck])
        decks_root = make_collection("02_Decks", children=[make_collection("Deck_02_Hab")])
        scene_root = make_collection("Scene", children=[export_root, decks_root])
        scene = make_scene(scene_root)

        result = operators.discover_ship_sections(scene, "DECK")
        self.assertEqual(result["source"], "EXP")
        self.assertEqual(result["sections"], ["01_Bridge"])

    def test_malformed_names_are_ignored(self):
        export_root = make_collection(
            "90_Export",
            children=[
                make_collection("EXP_Deck_"),
                make_collection("EXP_Deck"),
                make_collection("EXP_Deck_03_Engineering"),
            ],
        )
        scene_root = make_collection("Scene", children=[export_root])
        scene = make_scene(scene_root)

        result = operators.discover_ship_sections(scene, "DECK")
        self.assertEqual(result["source"], "EXP")
        self.assertEqual(result["sections"], ["03_Engineering"])

    def test_duplicate_sections_deduplicated(self):
        export_root = make_collection(
            "90_Export",
            children=[
                make_collection("EXP_Module_Airlock_Main"),
                make_collection("EXP_Module_Airlock_Main"),
            ],
        )
        scene_root = make_collection("Scene", children=[export_root])
        scene = make_scene(scene_root)

        result = operators.discover_ship_sections(scene, "MODULE")
        self.assertEqual(result["sections"], ["Airlock_Main"])

    def test_returns_none_when_no_sections_found(self):
        export_root = make_collection("90_Export", children=[make_collection("EXP_Ship_Hull")])
        scene_root = make_collection("Scene", children=[export_root])
        scene = make_scene(scene_root)

        result = operators.discover_ship_sections(scene, "DECK")
        self.assertEqual(result["source"], "NONE")
        self.assertEqual(result["sections"], [])
