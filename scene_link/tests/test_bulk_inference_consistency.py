import unittest
from unittest.mock import MagicMock

from .test_collection_export import make_collection, make_scene

try:
    from .. import operators
except ImportError:
    import sys, os
    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
    import operators

import bpy


class TestBulkInferenceConsistency(unittest.TestCase):

    def _bulk_infer_for_collection(self, export_root, col):
        # Replicate the part-kind inference used in bulk_export_panel.add_collection_item
        name_upper = (col.name or "").upper()
        part = None

        try:
            path = operators._find_collection_path_from_root(export_root, col)
        except Exception:
            path = None

        if path:
            for anc in path[1:]:
                anc_name = (anc.name or "").upper()
                if anc_name in {"EXP_HULL", "EXP_SHIP_HULL", "EXP_SHIP"} or anc_name.startswith("EXP_SHIP"):
                    part = "HULL"
                    break
                if anc_name == "EXP_DECK" or anc_name.startswith("EXP_DECK"):
                    part = "DECK"
                    break
                if anc_name == "EXP_MODULE" or anc_name.startswith("EXP_MODULE"):
                    part = "MODULE"
                    break

        if not part:
            if "HULL" in name_upper or name_upper.startswith("EXP_SHIP"):
                part = "HULL"
            elif "DECK" in name_upper:
                part = "DECK"
            elif "MODULE" in name_upper:
                part = "MODULE"
            elif "PROP" in name_upper:
                part = "PROP"
            else:
                for k in operators.SPACECRAFT_PART_KINDS.keys():
                    if k in name_upper:
                        part = k
                        break

        return part or "OTHER"

    def _make_instance_obj(self, collection):
        obj = MagicMock()
        obj.instance_type = "COLLECTION"
        obj.instance_collection = collection
        obj.as_pointer.return_value = 1
        return obj

    def test_grouped_hull_matches_infer(self):
        hull_leaf = make_collection("EXP_Ship_Hull")
        hull_group = make_collection("EXP_Hull", children=[hull_leaf])
        export_root = make_collection("90_Export", children=[hull_group])
        scene_root = make_collection("Scene", children=[export_root])
        scene = make_scene(scene_root)

        # Ensure bpy.context.scene points to our scene for _infer_part_kind_for_instance
        bpy.context.scene = scene

        bulk_part = self._bulk_infer_for_collection(export_root, hull_leaf)
        inst = self._make_instance_obj(hull_leaf)
        inferred = operators._infer_part_kind_for_instance(inst, export_root)
        self.assertEqual(bulk_part, inferred)

    def test_grouped_deck_matches_infer(self):
        deck_leaf = make_collection("EXP_01_Cabin")
        deck_group = make_collection("EXP_Deck", children=[deck_leaf])
        export_root = make_collection("90_Export", children=[deck_group])
        scene_root = make_collection("Scene", children=[export_root])
        scene = make_scene(scene_root)
        bpy.context.scene = scene

        bulk_part = self._bulk_infer_for_collection(export_root, deck_leaf)
        inst = self._make_instance_obj(deck_leaf)
        inferred = operators._infer_part_kind_for_instance(inst, export_root)
        self.assertEqual(bulk_part, inferred)

    def test_grouped_module_matches_infer(self):
        module_leaf = make_collection("EXP_Airlock_Main")
        module_group = make_collection("EXP_Module", children=[module_leaf])
        export_root = make_collection("90_Export", children=[module_group])
        scene_root = make_collection("Scene", children=[export_root])
        scene = make_scene(scene_root)
        bpy.context.scene = scene

        bulk_part = self._bulk_infer_for_collection(export_root, module_leaf)
        inst = self._make_instance_obj(module_leaf)
        inferred = operators._infer_part_kind_for_instance(inst, export_root)
        self.assertEqual(bulk_part, inferred)

    def test_leaf_name_fallback_matches_infer(self):
        # No grouping parent, but leaf name embeds DECK
        leaf = make_collection("EXP_Deck_Bridge")
        export_root = make_collection("90_Export", children=[leaf])
        scene_root = make_collection("Scene", children=[export_root])
        scene = make_scene(scene_root)
        bpy.context.scene = scene

        bulk_part = self._bulk_infer_for_collection(export_root, leaf)
        inst = self._make_instance_obj(leaf)
        inferred = operators._infer_part_kind_for_instance(inst, export_root)
        self.assertEqual(bulk_part, inferred)


if __name__ == '__main__':
    unittest.main()
