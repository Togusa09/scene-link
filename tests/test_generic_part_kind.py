"""The built-in Generic part kind and the config settings added with it."""

import json
import unittest
from copy import deepcopy
from pathlib import Path

from scene_link import path_utils, project_config, project_domain

SPACE1 = json.loads((Path(__file__).parent / "fixtures/config/space1.json").read_text(encoding="utf-8"))


class TestGenericPartKind(unittest.TestCase):
    def test_every_asset_type_has_it_last(self):
        for asset_type in project_domain.asset_types():
            self.assertEqual(list(project_domain.part_kinds(asset_type))[-1], "GENERIC")

    def test_the_file_is_named_after_the_collection(self):
        self.assertEqual(
            path_utils.generate_bulk_expected_filename("SPACECRAFT", "GENERIC", collection="EXP_Vent A.001"), "Vent_A"
        )

    def test_defaults_and_overrides(self):
        config = {"schemaVersion": "1.0", "project": {"name": "T"}, "assetTypes": {"A": {"label": "A", "pathTemplate": "Assets"}}}
        project_domain.activate(config)
        self.assertEqual(project_domain.part_kind("A", "GENERIC")["collectionPath"], "90_Export/EXP_Generic")
        self.assertEqual(project_domain.part_kind_label("A", "GENERIC"), "Generic")
        config["genericPart"] = {"label": "Greeble", "folder": "Assets/Art/Greebles"}
        self.assertEqual(project_config.validate_config(config), [])
        project_domain.activate(config)
        path, valid = path_utils.generate_bulk_export_path(
            "A", "GENERIC", unity_project_root="C:/Game", filename="Vent"
        )
        self.assertEqual((path, valid), ("C:/Game/Assets/Art/Greebles/Vent.fbx", True))
        self.assertEqual(project_domain.part_kind_label("A", "GENERIC"), "Greeble")

    def test_it_can_be_turned_off(self):
        config = deepcopy(SPACE1)
        config["genericPart"] = {"enabled": False}
        project_domain.activate(config)
        self.assertIsNone(project_domain.part_kind("SPACECRAFT", "GENERIC"))
        self.assertNotIn("GENERIC", project_domain.all_part_kinds())
        self.assertNotIn("CONTROL", project_domain.bulk_asset_types())

    def test_the_sidecar_is_off_unless_asked_for(self):
        self.assertFalse(project_domain.metadata_sidecar_enabled())
        config = deepcopy(SPACE1)
        config["export"] = {"metadataSidecar": True}
        project_domain.activate(config)
        self.assertTrue(project_domain.metadata_sidecar_enabled())


class TestPartToken(unittest.TestCase):
    def test_space1(self):
        token = path_utils.part_token
        self.assertEqual(token("SPACECRAFT", "HULL", "EXP_Ship_Hull", {"name": "Ship"}), "Hull")
        self.assertEqual(token("SPACECRAFT", "MODULE", "EXP_Airlock", {"name": "Ship"}), "Module_Airlock")
        self.assertEqual(token("SPACECRAFT", "GENERIC", "EXP_Vent", {}), "Vent")


class TestSceneTemplateRules(unittest.TestCase):
    def errors(self, template):
        config = deepcopy(SPACE1)
        config["assetTypes"]["CONTROL"]["sceneTemplate"] = template
        prefix = "$.assetTypes.CONTROL.sceneTemplate"
        return [error.path.removeprefix(prefix) for error in project_config.validate_config(config)]

    def test_references_and_placeholders(self):
        base = {"lists": {"decks": {"label": "Decks"}}, "options": {"guide": {"label": "Guide"}}}
        self.assertEqual(self.errors({**base, "collections": [
            {"path": "A/{index}_{item}", "forEach": "decks", "option": "guide"}]}), [])
        self.assertEqual(self.errors({**base, "collections": [{"path": "A", "forEach": "rooms"}]}), [".collections[0].forEach"])
        self.assertEqual(self.errors({**base, "collections": [{"path": "A", "option": "x"}]}), [".collections[0].option"])
        self.assertEqual(self.errors({**base, "collections": [{"path": "{item}"}]}), [".collections[0].path"])
        self.assertEqual(
            self.errors({**base, "objects": [{"name": "{index}", "collection": "{faction}"}]}),
            [".objects[0].name", ".objects[0].collection"],
        )

    def test_vectors_have_three_numbers(self):
        for value in ([1, 2], [1, 2, "3"], [True, 0, 0], 1):
            with self.subTest(value):
                self.assertEqual(len(self.errors({"objects": [{"name": "A", "collection": "B", "location": value}]})), 1)


if __name__ == "__main__":
    unittest.main()
