"""Reading the instances Geometry Nodes makes. The exported result is checked in Blender (docs/TESTING.md)."""

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from scene_link.marker_utils import marker_utils


def _instance_on_points(collection):
    collection_input = SimpleNamespace(name="Collection", default_value=collection, links=[])
    return SimpleNamespace(bl_idname="GeometryNodeInstanceOnPoints", inputs=[collection_input])


def _object(collection):
    group = SimpleNamespace(nodes=[_instance_on_points(collection)])
    return MagicMock(modifiers=[SimpleNamespace(type="NODES", node_group=group), SimpleNamespace(type="BEVEL")])


class TestInstancePlacements(unittest.TestCase):
    def test_objects_without_instances_are_not_evaluated(self):
        context = MagicMock()
        plain = MagicMock(modifiers=[SimpleNamespace(type="BEVEL")])
        self.assertEqual(marker_utils.instance_on_points_placements(context, [plain]), [])
        context.evaluated_depsgraph_get.assert_not_called()

    def test_each_instance_is_placed_in_world_space(self):
        vent = SimpleNamespace(name="Vent")
        obj = _object(vent)
        obj.evaluated_get.return_value.matrix_world.__matmul__.side_effect = lambda other: ("world", other)
        with patch.object(marker_utils, "_evaluated_instances", return_value=[("Vent", "t1"), ("Vent", "t2")]), \
             patch("bpy.data.collections.get", return_value=vent):
            placements = marker_utils.instance_on_points_placements(MagicMock(), [obj])
        self.assertEqual(placements, [(vent, ("world", "t1")), (vent, ("world", "t2"))])

    def test_an_older_blender_gives_none(self):
        with patch.object(marker_utils, "_evaluated_instances", side_effect=AttributeError("evaluated_geometry")):
            self.assertEqual(marker_utils.instance_on_points_placements(MagicMock(), [_object(MagicMock())]), [])


if __name__ == "__main__":
    unittest.main()
