
import unittest
from unittest.mock import MagicMock, patch
import bpy
from scene_link import operators

def make_object(name):
    obj = MagicMock()
    obj.name = name
    obj.as_pointer.return_value = id(obj)
    obj.__getitem__ = MagicMock()
    obj.__setitem__ = MagicMock()
    obj.__delitem__ = MagicMock()
    obj.__contains__ = MagicMock(return_value=False)
    return obj

class TestMetadataOperators(unittest.TestCase):

    # collision_domain comes from space1.json's customProperties, which
    # conftest.py makes the active project config.

    @patch("scene_link.operators._iter_selected_with_optional_children")
    def test_apply_metadata_sets_property(self, mock_iter):
        obj = make_object("TestObj")
        mock_iter.return_value = [obj]
        
        mock_self = MagicMock()
        mock_self.metadata_key = "collision_domain"
        mock_self.value = "INTERNAL"
        mock_self.include_children = True
        mock_self.append_name_token = False
        
        operators.SCENELINK_OT_apply_metadata.execute(mock_self, MagicMock())
        
        obj.__setitem__.assert_called_once_with("scenelink_collision_domain", "INTERNAL")

    @patch("scene_link.operators._iter_selected_with_optional_children")
    def test_apply_metadata_appends_token(self, mock_iter):
        obj = make_object("TestObj")
        mock_iter.return_value = [obj]
        
        mock_self = MagicMock()
        mock_self.metadata_key = "collision_domain"
        mock_self.value = "INTERNAL"
        mock_self.include_children = True
        mock_self.append_name_token = True
        
        operators.SCENELINK_OT_apply_metadata.execute(mock_self, MagicMock())
        
        self.assertEqual(obj.name, "TestObj_INTERNAL")

    @patch("scene_link.operators._iter_selected_with_optional_children")
    def test_clear_metadata_removes_property(self, mock_iter):
        obj = make_object("TestObj")
        obj.__contains__.side_effect = lambda k: k == "scenelink_collision_domain"
        mock_iter.return_value = [obj]
        
        mock_self = MagicMock()
        mock_self.metadata_key = "collision_domain"
        mock_self.include_children = True
        mock_self.strip_name_tokens = False
        
        operators.SCENELINK_OT_clear_metadata.execute(mock_self, MagicMock())
        
        obj.__delitem__.assert_called_once_with("scenelink_collision_domain")

    @patch("scene_link.operators._iter_selected_with_optional_children")
    def test_clear_metadata_strips_token(self, mock_iter):
        obj = make_object("TestObj_INTERNAL")
        obj.__contains__.side_effect = lambda k: k == "scenelink_collision_domain"
        mock_iter.return_value = [obj]
        
        mock_self = MagicMock()
        mock_self.metadata_key = "collision_domain"
        mock_self.include_children = True
        mock_self.strip_name_tokens = True
        
        operators.SCENELINK_OT_clear_metadata.execute(mock_self, MagicMock())
        
        self.assertEqual(obj.name, "TestObj")

    @patch("scene_link.operators._iter_selected_with_optional_children")
    def test_clear_all_metadata(self, mock_iter):
        obj = make_object("TestObj_INTERNAL")
        obj.__contains__.side_effect = lambda k: k in ["scenelink_collision_domain", "scenelink_faction"]
        mock_iter.return_value = [obj]
        
        mock_self = MagicMock()
        mock_self.metadata_key = "" # Clear all
        mock_self.include_children = True
        mock_self.strip_name_tokens = True
        
        operators.SCENELINK_OT_clear_metadata.execute(mock_self, MagicMock())
        
        # Should call del for properties in schema
        # We need to verify that it was called with the correct prop_key
        # For collision_domain it is "scenelink_collision_domain"
        obj.__delitem__.assert_any_call("scenelink_collision_domain")
        self.assertEqual(obj.name, "TestObj")


class TestObjectMetadataDefinitions(unittest.TestCase):

    def test_object_menu_lists_config_custom_properties(self):
        definitions = operators.object_metadata_definitions()
        self.assertEqual(list(definitions), ["collision_domain"])
        entry = definitions["collision_domain"]
        self.assertEqual(entry["label"], "Collision Domain")
        self.assertEqual(entry["prop_key"], "scenelink_collision_domain")
        self.assertEqual(entry["tokens"]["MOVABLE"], "_MOVABLE")

    def test_apply_unknown_key_is_cancelled(self):
        mock_self = MagicMock()
        mock_self.metadata_key = "faction"  # a definition, but not a customProperty
        result = operators.SCENELINK_OT_apply_metadata.execute(mock_self, MagicMock())
        self.assertEqual(result, {"CANCELLED"})

    @patch("scene_link.operators._iter_selected_with_optional_children")
    def test_apply_and_clear_redraw_open_editors(self, mock_iter):
        # Without a redraw, the Custom Properties list stays stale until the file is saved.
        mock_iter.return_value = [make_object("TestObj")]
        area = MagicMock()
        context = MagicMock()
        context.window_manager.windows = [MagicMock(screen=MagicMock(areas=[area]))]

        apply_self = MagicMock(metadata_key="collision_domain", value="INTERNAL", include_children=True, append_name_token=False)
        operators.SCENELINK_OT_apply_metadata.execute(apply_self, context)
        self.assertEqual(area.tag_redraw.call_count, 1)

        clear_self = MagicMock(metadata_key="collision_domain", include_children=True, strip_name_tokens=False)
        operators.SCENELINK_OT_clear_metadata.execute(clear_self, context)
        self.assertEqual(area.tag_redraw.call_count, 2)


if __name__ == "__main__":
    unittest.main()
