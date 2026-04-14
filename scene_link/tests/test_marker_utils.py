import unittest
from ..marker_utils import marker_utils

class MockCollection:
    def __init__(self, name):
        self.name = name

class TestMarkerNameGeneration(unittest.TestCase):
    def test_module_marker_name(self):
        # Simulate a module collection instance
        from ..marker_utils import marker_utils
        instanced_collection = MockCollection("Engine_Bell_Vacuum")
        part_kind = "MODULE"
        marker_name = marker_utils.get_prefab_marker_name(instanced_collection, part_kind, 1)
        self.assertEqual(marker_name, "Prefab_Module_Engine_Bell_Vacuum_1")

if __name__ == "__main__":
    unittest.main()
