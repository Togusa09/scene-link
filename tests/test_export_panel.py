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

from scene_link import bulk_export_panel, collection_export, path_utils, project_config, project_domain  # noqa: E402

from .test_collection_export import make_collection, make_scene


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

    def test_another_part_kinds_folder_is_not_an_item(self):
        generic = make_collection("EXP_Generic")
        root = make_collection("90_Export", children=[make_collection("Body"), generic])
        items = bulk_export_panel._export_items_for_part_kind(root, {"exportChildren": True}, "X", [generic])
        self.assertEqual([name for _c, name, _l in items], ["Body"])


class TestFindExportItems(unittest.TestCase):
    def test_every_part_kind_is_searched_in_config_order(self):
        export = make_collection("90_Export", children=[
            make_collection("EXP_Generic", children=[make_collection("EXP_Vent")], objects=[MagicMock()]),
            make_collection("EXP_Hull", children=[make_collection("EXP_Ship_Hull")]),
            make_collection("EXP_Module", children=[make_collection("EXP_Airlock"), make_collection("EXP_Cabin")]),
        ])
        scene = make_scene(make_collection("Scene", children=[export]))
        with patch.object(bulk_export_panel, "_loose_item_name", return_value="Ship"):
            found = bulk_export_panel.find_export_items(scene, "SPACECRAFT")
        self.assertEqual([(kind, name, loose) for kind, _c, name, loose in found], [
            ("HULL", "EXP_Ship_Hull", False),
            ("MODULE", "EXP_Airlock", False),
            ("MODULE", "EXP_Cabin", False),
            ("GENERIC", "EXP_Vent", False),
            ("GENERIC", "Ship", True),
        ])

    def test_the_generic_folder_inside_another_kinds_folder(self):
        project_domain.use_default()  # MODEL exports the children of 90_Export
        export = make_collection("90_Export", children=[
            make_collection("Lid"), make_collection("EXP_Generic", children=[make_collection("Vent")]),
        ])
        scene = make_scene(make_collection("Scene", children=[export]))
        found = bulk_export_panel.find_export_items(scene, "GENERAL")
        self.assertEqual([(kind, name) for kind, _c, name, _l in found], [("MODEL", "Lid"), ("GENERIC", "Vent")])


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


ROOT = "C:/Game/Unity"


def _item(name, kind, export_path="", auto_path="", source=None, loose=False, include=True):
    return SimpleNamespace(
        include=include, name=name, export_part_kind=kind, export_path=export_path, auto_path=auto_path,
        source_collection=source or name, loose_objects_only=loose,
    )


class _Scene:
    """Patches the scene's metadata and the Unity root for the duration of a test."""

    def activate(self, test, **metadata):
        for patcher in (
            patch("scene_link.metadata_props.get", side_effect=lambda _s, key, default=None: metadata.get(key, default)),
            patch("scene_link.preferences.get_unity_project_path", return_value=ROOT),
        ):
            patcher.start()
            test.addCleanup(patcher.stop)


class TestItemPath(unittest.TestCase):
    def resolve(self, item, asset_type="SPACECRAFT", root=ROOT, **metadata):
        _Scene().activate(self, asset_type=asset_type, **metadata)
        return bulk_export_panel.resolve_item_path(SimpleNamespace(), asset_type, item, root)

    def test_a_section_comes_from_the_collection(self):
        resolved = self.resolve(_item("EXP_Airlock", "MODULE"), faction="ARES", name="Shuttle")
        self.assertEqual(resolved.problem, "")
        self.assertTrue(resolved.path.endswith("/Model_Shuttle_Module_Airlock.fbx"), resolved.path)
        self.assertEqual(resolved.metadata["section"], "Airlock")

    def test_missing_metadata_is_a_problem_not_a_guess(self):
        resolved = self.resolve(_item("EXP_Ship_Hull", "HULL"), name="Shuttle")
        self.assertEqual(resolved.path, "")
        self.assertIn("Faction", resolved.problem)

    def test_generic_needs_no_metadata(self):
        resolved = self.resolve(_item("EXP_Vent A.001", "GENERIC"))
        self.assertEqual(resolved, (f"{ROOT}/Assets/_Game/Models/Vent_A.fbx", "", {}))

    def test_a_typed_path_anywhere_under_assets_is_used(self):
        resolved = self.resolve(_item("Vent", "GENERIC", export_path="C:\\Game\\Unity\\Assets\\Art\\Vent"))
        self.assertEqual((resolved.path, resolved.problem), ("C:/Game/Unity/Assets/Art/Vent.fbx", ""))

    def test_a_typed_path_outside_the_projects_assets_is_a_problem(self):
        resolved = self.resolve(_item("Vent", "GENERIC", export_path="C:/Other/Assets/Vent.fbx"))
        self.assertEqual(resolved.path, "")
        self.assertIn("C:/Game/Unity/Assets", resolved.problem)

    def test_a_generated_path_follows_the_metadata(self):
        old = f"{ROOT}/Assets/Old.fbx"
        resolved = self.resolve(_item("EXP_Ship_Hull", "HULL", old, old), faction="ARES", name="New")
        self.assertTrue(resolved.path.endswith("/Model_New_Hull.fbx"), resolved.path)

    def test_no_unity_root(self):
        self.assertIn("Unity project folder", self.resolve(_item("Vent", "GENERIC"), root="").problem)

    def test_a_part_kind_of_another_asset_type(self):
        self.assertIn("no part kind PLUG", self.resolve(_item("X", "PLUG")).problem)


class TestPerformExport(unittest.TestCase):
    def setUp(self):
        project_domain.use_default()
        export = make_collection("90_Export", children=[make_collection("Lid"), make_collection("Lid.001")], objects=[MagicMock()])
        self.scene = make_scene(make_collection("Scene", children=[export]))
        _Scene().activate(self, asset_type="GENERAL")

    def run_export(self, *items, result=collection_export.ExportResult(True)):
        self.scene.scenelink_bulk_export = SimpleNamespace(items=items, filter_by_visible=False)
        op = bulk_export_panel.SCENELINK_OT_perform_bulk_export()
        self.reports = []
        op.report = lambda level, message: self.reports.append(message)
        with patch.object(collection_export, "export_collection", return_value=result) as export:
            self.status = op.execute(MagicMock(scene=self.scene))
        return [(c.args[1].name, c.args[2], c.kwargs["loose_only"]) for c in export.call_args_list]

    def test_each_item_exports_to_the_config_path(self):
        calls = self.run_export(_item("Lid", "MODEL"), _item("Crate", "MODEL", source="90_Export", loose=True))
        self.assertEqual(calls, [
            ("Lid", f"{ROOT}/Assets/Models/Lid.fbx", False),
            ("90_Export", f"{ROOT}/Assets/Models/Crate.fbx", True),
        ])
        self.assertEqual(self.status, {"FINISHED"})
        self.assertEqual(self.reports, ["Export complete: 2 succeeded, 0 failed."])

    def test_a_second_item_for_the_same_file_is_skipped(self):
        calls = self.run_export(_item("Lid", "MODEL"), _item("Lid.001", "MODEL"))
        self.assertEqual([call[0] for call in calls], ["Lid"])
        self.assertIn("would overwrite 'Lid'", self.reports[0])
        self.assertEqual(self.reports[-1], "Export complete: 1 succeeded, 1 failed.")

    def test_after_a_failure_the_file_is_still_free(self):
        failed = collection_export.ExportResult(False, "disk full")
        calls = self.run_export(_item("Lid", "MODEL"), _item("Lid.001", "MODEL"), result=failed)
        self.assertEqual(len(calls), 2)
        self.assertEqual(self.reports[0], "Skipping 'Lid': disk full.")

    def test_a_missing_collection_and_excluded_items(self):
        calls = self.run_export(_item("Gone", "MODEL"), _item("Lid", "MODEL", include=False))
        self.assertEqual(calls, [])
        self.assertIn("'Gone' not found", self.reports[0])

    def test_nothing_included(self):
        self.run_export(_item("Lid", "MODEL", include=False))
        self.assertEqual(self.status, {"CANCELLED"})


if __name__ == "__main__":
    unittest.main()
