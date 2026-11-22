import unittest
from unittest.mock import MagicMock, patch

from space1_unity_export import blender_context

from .test_collection_export import make_collection, make_object, make_scene


class TestSelectionStateHelpers(unittest.TestCase):

    def test_capture_selection_state_records_active_and_selected(self):
        active = make_object("Active")
        selected = [make_object("One"), make_object("Two")]
        context = MagicMock()
        context.view_layer.objects.active = active
        context.selected_objects = selected

        state = blender_context._capture_selection_state(context)

        self.assertIs(state["active"], active)
        self.assertEqual(state["selected"], selected)

    def test_restore_selection_state_reselects_and_restores_active(self):
        active = make_object("Active")
        selected = [make_object("One"), make_object("Two")]
        context = MagicMock()
        context.view_layer.objects.active = None
        context.selected_objects = []

        for obj in selected:
            obj.select_set = MagicMock()

        deselect = MagicMock()
        with patch("bpy.ops.object.select_all", deselect):
            blender_context._restore_selection_state(context, {"active": active, "selected": selected})

        deselect.assert_called_once_with(action="DESELECT")
        for obj in selected:
            obj.select_set.assert_called_once_with(True)
        self.assertIs(context.view_layer.objects.active, active)


class TestVisibilityOverrideHelpers(unittest.TestCase):

    def _make_visibility_context(self, export_collection):
        scene = make_scene(make_collection("Scene", children=[export_collection]))
        context = MagicMock()
        context.view_layer.layer_collection = MagicMock()
        context.view_layer.layer_collection.as_pointer.return_value = 100
        context.view_layer.layer_collection.collection = scene.collection
        context.view_layer.layer_collection.children = []
        return context

    def test_override_and_restore_visibility_state(self):
        export_root = make_collection("90_Export")
        child = make_collection("Leaf")
        export_root.children = [child]
        hidden_obj = make_object("HiddenPart", hidden=True)
        hidden_obj.hide_viewport = True
        hidden_obj.hide_select = True
        hidden_obj.hide_set = MagicMock(side_effect=lambda value: setattr(hidden_obj, "hide_viewport", bool(value)))
        export_root.objects = MagicMock()
        export_root.objects.__iter__.side_effect = lambda: iter([hidden_obj])
        export_root.objects.__len__.side_effect = lambda: 1

        layer_collection = MagicMock()
        layer_collection.as_pointer.return_value = 200
        layer_collection.collection = export_root
        layer_collection.children = []
        layer_collection.exclude = True
        layer_collection.hide_viewport = True

        context = MagicMock()
        context.view_layer.layer_collection = MagicMock()
        context.view_layer.layer_collection.as_pointer.return_value = 100
        context.view_layer.layer_collection.collection = make_collection("Scene")
        context.view_layer.layer_collection.children = [layer_collection]

        with patch("space1_unity_export.blender_context._find_layer_collection_recursive", return_value=layer_collection):
            backup = blender_context._override_visibility_for_export(context, export_root)

        self.assertFalse(layer_collection.exclude)
        self.assertFalse(layer_collection.hide_viewport)
        self.assertFalse(hidden_obj.hide_viewport)
        self.assertFalse(hidden_obj.hide_select)

        blender_context._restore_visibility_override(backup)

        self.assertTrue(layer_collection.exclude)
        self.assertTrue(layer_collection.hide_viewport)
        self.assertTrue(hidden_obj.hide_viewport)
        self.assertTrue(hidden_obj.hide_select)

    def test_override_with_missing_context_returns_empty_backup(self):
        backup = blender_context._override_visibility_for_export(None, None)
        self.assertEqual(backup, {"objects": [], "collections": [], "layer_collections": []})


if __name__ == "__main__":
    unittest.main()