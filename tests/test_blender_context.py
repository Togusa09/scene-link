import unittest
from unittest.mock import MagicMock, patch

from scene_link import blender_context

from .test_collection_export import make_collection, make_object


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


def _layer(collection, children=(), exclude=False, hide_viewport=False):
    layer = MagicMock(collection=collection, children=list(children), exclude=exclude, hide_viewport=hide_viewport)
    layer.as_pointer.return_value = id(layer)
    return layer


class TestVisibilityOverrideHelpers(unittest.TestCase):

    def test_override_and_restore_visibility_state(self):
        disabled, hidden, plain = make_object("Disabled"), make_object("Hidden"), make_object("Plain")
        for obj in (disabled, hidden, plain):
            obj.hide_viewport = obj.hide_select = False
            obj.hide_get = MagicMock(return_value=obj is hidden)
            obj.hide_set = MagicMock()
        disabled.hide_viewport = disabled.hide_select = True
        export_root = make_collection("90_Export", objects=[disabled, hidden, plain])
        export_root.hide_viewport = True
        scene = make_collection("Scene", children=[export_root])
        layer = _layer(export_root, exclude=True, hide_viewport=True)
        context = MagicMock()
        context.view_layer.layer_collection = _layer(scene, [layer])

        backup = blender_context._override_visibility_for_export(context, export_root)

        for owner in (layer, export_root, disabled):
            self.assertFalse(owner.hide_viewport)
        self.assertFalse(layer.exclude or disabled.hide_select)
        hidden.hide_set.assert_called_once_with(False)

        blender_context._restore_visibility_override(backup)

        for owner in (layer, export_root, disabled):
            self.assertTrue(owner.hide_viewport)
        self.assertTrue(layer.exclude and disabled.hide_select)
        self.assertFalse(plain.hide_viewport or plain.hide_select)
        # Hidden with H is a state of its own: it must come back too.
        self.assertEqual([c.args for c in hidden.hide_set.call_args_list], [(False,), (True,)])
        plain.hide_set.assert_not_called()

    def test_override_with_missing_context_returns_empty_backup(self):
        backup = blender_context._override_visibility_for_export(None, None)
        self.assertEqual(backup, {"attributes": [], "hidden_objects": []})
        blender_context._restore_visibility_override(backup)


if __name__ == "__main__":
    unittest.main()
