import unittest
from space1_unity_export import operators
from .. import validation

class MockCollection:
    def __init__(self, name):
        self.name = name
        self.children = []
        self.as_pointer = lambda: id(self)

class TestNamingConventions(unittest.TestCase):
    def test_token_prefix_added(self):
        # Simulate a MODULE collection instance
        token = operators._sanitize_collection_token("Airlock_Main")
        part_kind = "MODULE"
        prefix = operators._PART_KIND_PREFIXES[part_kind]
        # Always add prefix
        self.assertEqual(f"{prefix}{token}", "Module_Airlock_Main")

    def test_strip_blender_numeric_suffix(self):
        self.assertEqual(operators._strip_blender_numeric_suffix("Module_Airlock_Main.001"), "Module_Airlock_Main")
        self.assertEqual(operators._strip_blender_numeric_suffix("Deck_01_Bridge.002"), "Deck_01_Bridge")
        self.assertEqual(operators._strip_blender_numeric_suffix("Prop_Chair"), "Prop_Chair")

    def test_validation_warns_missing_prefix(self):
        # Simulate validation for a spacecraft asset with missing prefix
        result = validation.validate_filename_for_asset_type(
            filename="Model_ShipName_Airlock_Main.fbx",
            asset_type="SPACECRAFT",
            ship_name="ShipName",
            ship_part_kind="MODULE",
            ship_section="Airlock_Main"
        )
        self.assertTrue(result.is_valid)
        self.assertTrue(any(e.severity == "warning" and "naming standard" in e.message for e in result.errors))

    def test_validation_accepts_correct_prefix(self):
        result = validation.validate_filename_for_asset_type(
            filename="Model_ShipName_Module_Airlock_Main.fbx",
            asset_type="SPACECRAFT",
            ship_name="ShipName",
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
