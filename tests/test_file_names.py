"""File names from the config's fileNameTemplate (path_utils.expected_filename)."""

import re
import unittest

from scene_link import path_utils, project_config, project_domain, validation

CONFIG = {
    "schemaVersion": "1.0",
    "project": {"name": "File names"},
    "metadata": {
        "definitions": {
            "faction": {"label": "Faction", "values": {"ROVERS": "Rover Crew", "MINERS": "Miners"}},
            "grade": {"label": "Grade", "values": {"HEAVY": "Heavy"}},
        }
    },
    "assetTypes": {
        "PROP": {"label": "Prop", "pathTemplate": "Assets/Props"},
        "TAGGED": {
            "label": "Tagged",
            "pathTemplate": "Assets/Tagged",
            "conditionalMetadata": {"grade": {"when": {"faction": "MINERS"}}},
            "fileNameTemplate": "Tag_{name}_{faction}[_{grade}]",
        },
        "VEHICLE": {
            "label": "Vehicle",
            "pathTemplate": "Assets/Vehicles",
            "fileNameTemplate": "Vehicle_{name}_{part}",
            "partKinds": {
                "BODY": {"label": "Main Body", "collectionPath": "Export/Body", "pathTemplate": "Assets/Vehicles"},
                "WHEEL": {
                    "label": "Wheel",
                    "collectionPath": "Export/Wheel",
                    "pathTemplate": "Assets/Vehicles",
                    "fileNameTemplate": "Wheel_{name}[_{section}]",
                },
            },
        },
        "CRATE": {
            "label": "Crate",
            "partKinds": {"LID": {"label": "Lid", "collectionPath": "Export/Lid", "pathTemplate": "Assets/Crates"}},
        },
    },
}


class FileNameTestCase(unittest.TestCase):
    def setUp(self):
        self.assertEqual(project_config.validate_config(CONFIG), [])
        project_domain.activate(CONFIG)


class TestExpectedFilename(FileNameTestCase):
    def test_without_template_single_export_suggests_the_name(self):
        self.assertEqual(path_utils.expected_filename("PROP", name="Big Crate"), "BigCrate")
        self.assertEqual(path_utils.expected_filename("PROP"), "")

    def test_without_template_bulk_export_suggests_nothing(self):
        self.assertEqual(path_utils.generate_bulk_expected_filename("CRATE", "LID", name="Crate"), "")

    def test_placeholders_get_display_names_without_spaces(self):
        self.assertEqual(path_utils.expected_filename("TAGGED", faction="ROVERS", name="Rig"), "Tag_Rig_RoverCrew")

    def test_part_is_the_part_kind_label(self):
        self.assertEqual(path_utils.expected_filename("VEHICLE", "BODY", name="Rover"), "Vehicle_Rover_MainBody")
        self.assertEqual(
            path_utils.generate_bulk_expected_filename("VEHICLE", "BODY", name="Rover"), "Vehicle_Rover_MainBody"
        )

    def test_part_kind_template_replaces_the_asset_types(self):
        self.assertEqual(path_utils.expected_filename("VEHICLE", "WHEEL", name="Rover", section="Front"), "Wheel_Rover_Front")

    def test_empty_values_show_the_field_label(self):
        self.assertEqual(path_utils.expected_filename("TAGGED"), "Tag_Name_Faction")
        self.assertEqual(path_utils.expected_filename("VEHICLE", name="Rover"), "Vehicle_Rover_Part")

    def test_optional_group_is_left_out_when_empty(self):
        self.assertEqual(path_utils.expected_filename("VEHICLE", "WHEEL", name="Rover"), "Wheel_Rover")
        self.assertEqual(path_utils.expected_filename("TAGGED", faction="MINERS", name="Rig"), "Tag_Rig_Miners")

    def test_optional_group_is_left_out_when_its_condition_fails(self):
        self.assertEqual(
            path_utils.expected_filename("TAGGED", faction="ROVERS", name="Rig", metadata={"grade": "HEAVY"}),
            "Tag_Rig_RoverCrew",
        )

    def test_optional_group_is_kept_when_filled_and_its_condition_holds(self):
        self.assertEqual(
            path_utils.expected_filename("TAGGED", faction="MINERS", name="Rig", metadata={"grade": "HEAVY"}),
            "Tag_Rig_Miners_Heavy",
        )


class TestFileNamePattern(FileNameTestCase):
    def matches(self, pattern, stem):
        return re.match(pattern, stem) is not None

    def test_no_template_means_no_pattern(self):
        self.assertIsNone(path_utils.file_name_pattern("PROP", name="Crate"))

    def test_filled_fields_must_match(self):
        pattern = path_utils.file_name_pattern("TAGGED", faction="ROVERS", name="Rig")
        self.assertTrue(self.matches(pattern, "Tag_Rig_RoverCrew"))
        self.assertFalse(self.matches(pattern, "Tag_Rig_Miners"))

    def test_empty_fields_match_any_token(self):
        pattern = path_utils.file_name_pattern("TAGGED", faction="ROVERS")
        self.assertTrue(self.matches(pattern, "Tag_Some_Rig_RoverCrew"))
        self.assertFalse(self.matches(pattern, "Tag__RoverCrew"))

    def test_open_optional_group_may_be_present_or_not(self):
        pattern = path_utils.file_name_pattern("TAGGED", faction="MINERS", name="Rig")
        self.assertTrue(self.matches(pattern, "Tag_Rig_Miners"))
        self.assertTrue(self.matches(pattern, "Tag_Rig_Miners_Heavy"))


class TestFileNameValidation(FileNameTestCase):
    def test_asset_type_without_template_is_not_checked(self):
        result = validation.validate_filename_for_asset_type("Anything.fbx", "PROP", name="Crate")
        self.assertEqual(result.errors, [])

    def test_mismatch_is_a_warning_with_the_expected_name(self):
        result = validation.validate_filename_for_asset_type("Rover.fbx", "VEHICLE", name="Rover", ship_part_kind="BODY")
        self.assertTrue(result.is_valid)
        self.assertEqual([e.severity for e in result.errors], ["warning"])
        self.assertIn("Vehicle_Rover_MainBody", result.errors[0].message)

    def test_exp_workaround_gets_its_own_warning(self):
        result = validation.validate_filename_for_asset_type(
            "Vehicle_Rover_MainBody_EXP_Body.fbx", "VEHICLE", name="Rover", ship_part_kind="BODY"
        )
        self.assertIn("_EXP_", result.errors[0].message)


class TestFileNameTemplateConfig(unittest.TestCase):
    def errors(self, asset_type):
        config = {"schemaVersion": "1.0", "project": {"name": "T"}, "assetTypes": {"A": asset_type}}
        return [(error.path, error.message) for error in project_config.validate_config(config)]

    def test_valid_templates(self):
        for template in ("Model_{name}", "{name}-{part}[_{section}]", "Fixed_Name"):
            with self.subTest(template=template):
                self.assertEqual(self.errors({"label": "A", "pathTemplate": "Assets", "fileNameTemplate": template}), [])

    def test_invalid_syntax(self):
        for template in ("", "A/{name}", "{name}.fbx", "[_text]", "A[_{name}", "A[[_{name}]]", "A {name}"):
            with self.subTest(template=template):
                paths = [path for path, _ in self.errors({"label": "A", "pathTemplate": "Assets", "fileNameTemplate": template})]
                self.assertEqual(paths, ["$.assetTypes.A.fileNameTemplate"])

    def test_parse(self):
        self.assertEqual(
            project_config.parse_file_name_template("M_{part}[_{grade}]_x"),
            [("text", "M_"), ("field", "part"), ("optional", [("text", "_"), ("field", "grade")]), ("text", "_x")],
        )


if __name__ == "__main__":
    unittest.main()
