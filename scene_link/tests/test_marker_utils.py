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

    def test_resolve_marker_part_kind_prefers_explicit_collection_metadata(self):
        instanced_collection = MockCollection("DockingPort")
        instanced_collection.export_part_kind = "deck"

        part_kind = marker_utils.resolve_marker_part_kind(
            instanced_collection,
            preferred_part_kind="MODULE",
            default_part_kind="PROP",
        )

        self.assertEqual("DECK", part_kind)

    def test_resolve_marker_part_kind_uses_export_context_for_linked_instances(self):
        instanced_collection = MockCollection("DockingPort")
        instanced_collection.export_part_kind = None

        part_kind = marker_utils.resolve_marker_part_kind(
            instanced_collection,
            preferred_part_kind="DECK",
            default_part_kind="MODULE",
        )

        self.assertEqual("DECK", part_kind)

    def test_resolve_marker_part_kind_uses_default_when_context_missing(self):
        instanced_collection = MockCollection("DockingPort")
        instanced_collection.export_part_kind = None

        part_kind = marker_utils.resolve_marker_part_kind(
            instanced_collection,
            preferred_part_kind=None,
            default_part_kind="MODULE",
        )

        self.assertEqual("MODULE", part_kind)

if __name__ == "__main__":
    unittest.main()
