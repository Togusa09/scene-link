"""The SceneLink Export panel's config-driven pieces: export items, scaffolding, {collection}."""

import sys
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import bpy

# conftest.py stubs bpy with a MagicMock. The panel module imports from
# bpy.props and bpy.types and subclasses PropertyGroup, Panel and UIList, so
# give the stub those, scoped to what this module needs.
for _base in ("PropertyGroup", "Panel", "UIList"):
    if isinstance(getattr(bpy.types, _base), MagicMock):
        setattr(bpy.types, _base, type(_base, (), {}))
sys.modules.setdefault("bpy.props", bpy.props)
sys.modules.setdefault("bpy.types", bpy.types)

from scene_link import bulk_export_panel, general_template, path_utils, project_config, project_domain  # noqa: E402

from .test_collection_export import make_collection, make_scene


class _FakeChildren(list):
    def link(self, collection):
        self.append(collection)


class _FakeCollections:
    """Stand-in for bpy.data.collections."""

    def __init__(self):
        self._by_name = {}
        self.created = []

    def get(self, name):
        return self._by_name.get(name)

    def new(self, name):
        collection = SimpleNamespace(name=name, children=_FakeChildren())
        self._by_name[name] = collection
        self.created.append(name)
        return collection


def _scene():
    return SimpleNamespace(collection=SimpleNamespace(children=_FakeChildren()))


class TestExportTemplate(unittest.TestCase):
    def test_creates_base_collections_and_each_path(self):
        scene, data = _scene(), _FakeCollections()
        changed = general_template.populate_export_template(scene, data, ["90_Export", "90_Export/EXP_Piece"])
        self.assertEqual(changed, ["00_Reference", "01_Models", "90_Export", "EXP_Piece"])
        self.assertEqual([c.name for c in scene.collection.children], ["00_Reference", "01_Models", "90_Export"])
        self.assertEqual([c.name for c in data.get("90_Export").children], ["EXP_Piece"])

    def test_rerun_changes_nothing(self):
        scene, data = _scene(), _FakeCollections()
        general_template.populate_export_template(scene, data, ["90_Export"])
        self.assertEqual(general_template.populate_export_template(scene, data, ["90_Export"]), [])
        self.assertEqual(len(scene.collection.children), 3)

    def test_collection_paths_are_distinct_in_config_order(self):
        kinds = {
            "A": {"collectionPath": "90_Export/EXP_A"},
            "B": {"collectionPath": "90_Export"},
            "C": {"collectionPath": "90_Export/EXP_A"},
        }
        self.assertEqual(general_template.collection_paths(kinds), ["90_Export/EXP_A", "90_Export"])


class TestExportItems(unittest.TestCase):
    def test_each_child_is_an_item(self):
        root = make_collection("90_Export", children=[make_collection("Body"), make_collection("Wheel")])
        items = bulk_export_panel._export_items_for_part_kind(root, {"exportChildren": True}, "Rover")
        self.assertEqual([(name, loose) for _c, name, loose in items], [("Body", False), ("Wheel", False)])

    def test_loose_objects_are_one_more_item_named_after_the_file(self):
        root = make_collection("90_Export", children=[make_collection("Lid")], objects=[MagicMock()])
        kind = {"exportChildren": True, "includeLooseObjects": True}
        items = bulk_export_panel._export_items_for_part_kind(root, kind, "Crate")
        self.assertEqual([(name, loose) for _c, name, loose in items], [("Lid", False), ("Crate", True)])
        self.assertIs(items[1][0], root)

    def test_loose_objects_need_the_flag_and_some_objects(self):
        with_objects = make_collection("90_Export", objects=[MagicMock()])
        self.assertEqual(bulk_export_panel._export_items_for_part_kind(with_objects, {"exportChildren": True}, "X"), [])
        empty = make_collection("90_Export")
        kind = {"exportChildren": True, "includeLooseObjects": True}
        self.assertEqual(bulk_export_panel._export_items_for_part_kind(empty, kind, "X"), [])

    def test_without_export_children_the_collection_is_the_item(self):
        plug = make_collection("EXP_Plug", children=[make_collection("Interior")])
        items = bulk_export_panel._export_items_for_part_kind(plug, {"includeLooseObjects": True}, "X")
        self.assertEqual([(c.name, name, loose) for c, name, loose in items], [("EXP_Plug", "EXP_Plug", False)])


class TestCollectionPlaceholder(unittest.TestCase):
    def test_collection_token(self):
        self.assertEqual(path_utils.collection_filename_token("EXP_Battery Pack.001"), "Battery_Pack")
        self.assertEqual(path_utils.collection_filename_token("Body"), "Body")
        self.assertEqual(path_utils.collection_filename_token(None), "")

    def test_default_config_names_items_after_their_collection(self):
        project_domain.use_default()
        self.assertEqual(
            path_utils.generate_bulk_expected_filename("GENERAL", "MODEL", collection="EXP_Barrel.002"), "Barrel"
        )
        self.assertEqual(path_utils.generate_bulk_expected_filename("GENERAL", "MODEL"), "Collection")

    def test_collection_with_metadata(self):
        config = {
            "schemaVersion": "1.0",
            "project": {"name": "T"},
            "assetTypes": {
                "VEHICLE": {
                    "label": "Vehicle",
                    "requiredMetadata": ["name"],
                    "partKinds": {
                        "PART": {
                            "label": "Part",
                            "collectionPath": "90_Export",
                            "pathTemplate": "Assets/{name}",
                            "fileNameTemplate": "Model_{name}_{collection}",
                            "exportChildren": True,
                        }
                    },
                }
            },
        }
        self.assertEqual(project_config.validate_config(config), [])
        project_domain.activate(config)
        self.assertEqual(
            path_utils.generate_bulk_expected_filename("VEHICLE", "PART", name="Rover", collection="Module_Winch"),
            "Model_Rover_Module_Winch",
        )
        self.assertEqual(project_domain.asset_fields("VEHICLE"), ["name"])


class TestConfigRules(unittest.TestCase):
    def errors(self, config_edit):
        config = {
            "schemaVersion": "1.0",
            "project": {"name": "T"},
            "assetTypes": {
                "A": {
                    "label": "A",
                    "partKinds": {"K": {"collectionPath": "90_Export", "pathTemplate": "Assets"}},
                }
            },
        }
        config_edit(config)
        return [error.path for error in project_config.validate_config(config)]

    def kind(self, config):
        return config["assetTypes"]["A"]["partKinds"]["K"]

    def test_include_loose_objects_is_a_boolean(self):
        self.assertEqual(self.errors(lambda c: self.kind(c).update(includeLooseObjects=True)), [])
        self.assertEqual(
            self.errors(lambda c: self.kind(c).update(includeLooseObjects="yes")),
            ["$.assetTypes.A.partKinds.K.includeLooseObjects"],
        )

    def test_collection_is_a_file_name_placeholder_only(self):
        self.assertEqual(self.errors(lambda c: self.kind(c).update(fileNameTemplate="{collection}")), [])
        self.assertEqual(
            self.errors(lambda c: self.kind(c).update(pathTemplate="Assets/{collection}")),
            ["$.assetTypes.A.partKinds.K.pathTemplate"],
        )

    def test_collection_cannot_be_a_definition(self):
        def add_definition(config):
            config["metadata"] = {"definitions": {"collection": {"label": "C", "values": {"A": "A"}}}}
        self.assertEqual(self.errors(add_definition), ["$.metadata.definitions.collection"])


class TestGenericExport(unittest.TestCase):
    """Asset types without built-in handling export each item's collection directly."""

    def setUp(self):
        project_domain.use_default()
        self.lid = make_collection("Lid")
        self.export_root = make_collection("90_Export", children=[self.lid], objects=[MagicMock(name="Crate")])
        self.scene = make_scene(make_collection("Scene", children=[self.export_root]))
        items = [
            SimpleNamespace(include=True, name="Lid", export_part_kind="MODEL", export_path="",
                            source_collection="Lid", loose_objects_only=False),
            SimpleNamespace(include=True, name="Crate", export_part_kind="MODEL", export_path="",
                            source_collection="90_Export", loose_objects_only=True),
        ]
        self.scene.scenelink_bulk_export = SimpleNamespace(items=items, filter_by_visible=False)

    def test_each_item_exports_to_the_config_path(self):
        op = bulk_export_panel.SCENELINK_OT_perform_bulk_export()
        reports = []
        op.report = lambda level, message: reports.append(message)
        context = MagicMock(scene=self.scene)
        with patch("scene_link.metadata_props.get", side_effect=lambda scene, key, default=None: "GENERAL" if key == "asset_type" else default), \
             patch("scene_link.preferences.get_unity_project_path", return_value="C:/Game/Unity"), \
             patch.object(bulk_export_panel, "_export_collection_to_fbx", return_value=(True, "")) as export:
            result = op.execute(context)

        self.assertEqual(result, {"FINISHED"})
        calls = [(c.args[1].name, c.args[2], c.kwargs["export_objects"]) for c in export.call_args_list]
        self.assertEqual(calls[0], ("Lid", "C:/Game/Unity/Assets/Models/Lid.fbx", None))
        self.assertEqual(calls[1][:2], ("90_Export", "C:/Game/Unity/Assets/Models/Crate.fbx"))
        self.assertEqual(len(calls[1][2]), 1)
        self.assertIn("Export complete: 2 succeeded, 0 failed.", reports)


if __name__ == "__main__":
    unittest.main()
