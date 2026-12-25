import unittest
from scene_link import scene_collections
from scene_link import validation


class TestNamingConventions(unittest.TestCase):
    def test_strip_blender_numeric_suffix(self):
        self.assertEqual(scene_collections.base_name("Module_Airlock_Main.001"), "Module_Airlock_Main")
        self.assertEqual(scene_collections.base_name("Deck_01_Bridge.002"), "Deck_01_Bridge")
        self.assertEqual(scene_collections.base_name("Prop_Chair"), "Prop_Chair")

    def test_validation_warns_missing_prefix(self):
        # Simulate validation for a spacecraft asset with missing prefix
        result = validation.validate_filename_for_asset_type(
            filename="Model_ShipName_Airlock_Main.fbx",
            asset_type="SPACECRAFT",
            name="ShipName",
            ship_part_kind="MODULE",
            ship_section="Airlock_Main"
        )
        self.assertTrue(result.is_valid)
        self.assertTrue(any(e.severity == "warning" and "naming standard" in e.message for e in result.errors))

    def test_validation_accepts_correct_prefix(self):
        result = validation.validate_filename_for_asset_type(
            filename="Model_ShipName_Module_Airlock_Main.fbx",
            asset_type="SPACECRAFT",
            name="ShipName",
            ship_part_kind="MODULE",
            ship_section="Airlock_Main"
        )
        self.assertTrue(result.is_valid)

    def test_index_ignored_in_token(self):
        # Index is for uniqueness only, not part of prefab lookup
        token = "Module_Airlock_Main_01"
        # Simulate Unity-side: strip index for lookup
        import re
        m = re.match(r"^(?P<token>.+?)(?:_(?P<index>\d+))?$", token)
        self.assertEqual(m.group("token"), "Module_Airlock_Main")

if __name__ == "__main__":
    unittest.main()
