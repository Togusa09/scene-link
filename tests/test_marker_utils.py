import unittest
from scene_link.marker_utils import marker_utils

class MockCollection:
    """Mock Blender collection supporting both attribute and dict-like custom property access."""
    def __init__(self, name):
        self.name = name
        self.export_part_kind = None
        self._custom_props = {}

    def get(self, key, default=None):
        """Dict-like interface for custom properties (as Blender collections support)."""
        if key == "export_part_kind" and self.export_part_kind is not None:
            return self.export_part_kind
        return self._custom_props.get(key, default)
    
    def __getitem__(self, key):
        """Dict bracket access for custom properties."""
        return self.get(key)

class TestMarkerNameGeneration(unittest.TestCase):
    def test_module_marker_name(self):
        # Simulate a module collection instance
        from scene_link.marker_utils import marker_utils
        instanced_collection = MockCollection("Engine_Bell_Vacuum")
        part_kind = "MODULE"
        marker_name = marker_utils.get_prefab_marker_name(instanced_collection, part_kind, 1)
        self.assertEqual(marker_name, "Prefab_Module_Engine_Bell_Vacuum_1")

    def test_resolve_marker_part_kind_prefers_collection_metadata(self):
        instanced_collection = MockCollection("DockingPort_Standard")
        instanced_collection.export_part_kind = "module"

        part_kind = marker_utils.resolve_marker_part_kind(
            instanced_collection,
            preferred_part_kind="HULL",
            default_part_kind="PROP",
        )
        self.assertEqual("MODULE", part_kind)

    def test_resolve_marker_part_kind_falls_back_to_preferred(self):
        instanced_collection = MockCollection("DockingPort_Standard")

        part_kind = marker_utils.resolve_marker_part_kind(
            instanced_collection,
            preferred_part_kind="DECK",
            default_part_kind="PROP",
        )
        self.assertEqual("DECK", part_kind)

    def test_geometry_nodes_linked_instance_uses_metadata(self):
        """Test that Geometry Nodes instances of linked collections use metadata-first precedence.
        
        Simulates a Geometry Nodes modifier that instances a linked collection. The precedence
        should be: metadata > preferred_part_kind > default. This ensures consistency with
        regular collection instances.
        """
        # Simulate a linked collection referenced in Geometry Nodes
        linked_collection = MockCollection("Thruster_RCS")
        linked_collection.export_part_kind = "MODULE"
        
        # Call resolve_marker_part_kind as it would be in _synthesize_instance_on_elements_markers
        part_kind = marker_utils.resolve_marker_part_kind(
            linked_collection,
            preferred_part_kind="HULL",  # Even though export context is HULL
            default_part_kind="PROP",
        )
        # Should use MODULE from metadata, not HULL from preferred_part_kind
        self.assertEqual("MODULE", part_kind)

if __name__ == "__main__":
    unittest.main()
