
import unittest
from unittest.mock import MagicMock, patch
import bpy
from space1_unity_export import operators, constants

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

    def setUp(self):
        self.registry_backup = constants.BULK_ASSET_SCHEMAS.copy()
        
        # Ensure collision_domain is in the schema for tests
        constants.BULK_ASSET_SCHEMAS["metadata_definitions"]["collision_domain"] = {
            "name": "Collision Domain",
            "prop_key": "scenelink_collision_domain",
            "values": {
                "INTERNAL": "Internal",
                "EXTERNAL_LOFI": "External LoFi",
            },
            "tokens": {
                "INTERNAL": "_INTERNAL",
                "EXTERNAL_LOFI": "_EXTERNAL_LOFI",
            }
        }

    def tearDown(self):
        constants.BULK_ASSET_SCHEMAS = self.registry_backup

    @patch("space1_unity_export.operators._iter_selected_with_optional_children")
    def test_apply_metadata_sets_property(self, mock_iter):
        obj = make_object("TestObj")
        mock_iter.return_value = [obj]
        
        mock_self = MagicMock()
        mock_self.metadata_key = "collision_domain"
        mock_self.value = "INTERNAL"
        mock_self.include_children = True
        mock_self.append_name_token = False
        
        operators.SPACE1_OT_apply_metadata.execute(mock_self, MagicMock())
        
        obj.__setitem__.assert_called_once_with("scenelink_collision_domain", "INTERNAL")

    @patch("space1_unity_export.operators._iter_selected_with_optional_children")
    def test_apply_metadata_appends_token(self, mock_iter):
        obj = make_object("TestObj")
        mock_iter.return_value = [obj]
        
        mock_self = MagicMock()
        mock_self.metadata_key = "collision_domain"
        mock_self.value = "INTERNAL"
        mock_self.include_children = True
        mock_self.append_name_token = True
        
        operators.SPACE1_OT_apply_metadata.execute(mock_self, MagicMock())
        
        self.assertEqual(obj.name, "TestObj_INTERNAL")

    @patch("space1_unity_export.operators._iter_selected_with_optional_children")
    def test_clear_metadata_removes_property(self, mock_iter):
        obj = make_object("TestObj")
        obj.__contains__.side_effect = lambda k: k == "scenelink_collision_domain"
        mock_iter.return_value = [obj]
        
        mock_self = MagicMock()
        mock_self.metadata_key = "collision_domain"
        mock_self.include_children = True
        mock_self.strip_name_tokens = False
        
        operators.SPACE1_OT_clear_metadata.execute(mock_self, MagicMock())
        
        obj.__delitem__.assert_called_once_with("scenelink_collision_domain")

    @patch("space1_unity_export.operators._iter_selected_with_optional_children")
    def test_clear_metadata_strips_token(self, mock_iter):
        obj = make_object("TestObj_INTERNAL")
        obj.__contains__.side_effect = lambda k: k == "scenelink_collision_domain"
        mock_iter.return_value = [obj]
        
        mock_self = MagicMock()
        mock_self.metadata_key = "collision_domain"
        mock_self.include_children = True
        mock_self.strip_name_tokens = True
        
        operators.SPACE1_OT_clear_metadata.execute(mock_self, MagicMock())
        
        self.assertEqual(obj.name, "TestObj")

    @patch("space1_unity_export.operators._iter_selected_with_optional_children")
    def test_clear_all_metadata(self, mock_iter):
        obj = make_object("TestObj_INTERNAL")
        obj.__contains__.side_effect = lambda k: k in ["scenelink_collision_domain", "scenelink_faction"]
        mock_iter.return_value = [obj]
        
        mock_self = MagicMock()
        mock_self.metadata_key = "" # Clear all
        mock_self.include_children = True
        mock_self.strip_name_tokens = True
        
        operators.SPACE1_OT_clear_metadata.execute(mock_self, MagicMock())
        
        # Should call del for properties in schema
        # We need to verify that it was called with the correct prop_key
        # For collision_domain it is "scenelink_collision_domain"
        obj.__delitem__.assert_any_call("scenelink_collision_domain")
        self.assertEqual(obj.name, "TestObj")


if __name__ == "__main__":
    unittest.main()
