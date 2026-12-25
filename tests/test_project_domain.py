"""Tests for scene_link.project_domain: the active project config and what the
add-on derives from it (asset types, paths, property keys, legacy migration).

conftest.py activates tests/fixtures/config/space1.json before each test.
"""

import json
import os
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from scene_link import metadata_props, path_utils, project_config, project_domain, validation

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "config"
ROOT = "/home/user/Project/Unity-Project"


def _space1():
    return project_config.load_config(str(FIXTURES / "space1.json"))


class TestStates(unittest.TestCase):

    def test_default_config_is_generic(self):
        project_domain.use_default()
        self.assertTrue(project_domain.is_default())
        self.assertEqual(project_domain.asset_types(), {"GENERAL": "General Model"})
        self.assertEqual(project_domain.definitions(), {})
        self.assertEqual(project_domain.property_key("faction"), "scenelink_faction")
        self.assertEqual(project_domain.legacy_property_keys("faction"), [])
        path, ok = path_utils.generate_export_path("GENERAL", unity_project_root=ROOT, filename="Crate")
        self.assertEqual((path, ok), (f"{ROOT}/Assets/Models/Crate.fbx", True))

    def test_default_config_is_valid(self):
        self.assertEqual(project_config.validate_config(project_domain.DEFAULT_CONFIG), [])

    def test_invalid_config_blocks_instead_of_falling_back(self):
        path = str(FIXTURES / "invalid-unknown-placeholder.json")
        with self.assertRaises(project_config.ConfigValidationError):
            project_domain.load(path)
        self.assertFalse(project_domain.is_default())
        self.assertTrue(project_domain.errors())
        self.assertEqual(project_domain.source(), "")
        self.assertEqual(project_domain.asset_types(), {})
        # Not even the generic default's GENERAL type is exportable.
        self.assertEqual(path_utils.generate_export_path("GENERAL", unity_project_root=ROOT, filename="X"), ("", False))
        self.assertFalse(validation.validate_metadata("GENERAL").is_valid)

    def test_load_sets_source_and_clears_errors(self):
        project_domain.set_errors([project_config.ConfigError("$", "broken")], "x.json")
        project_domain.load(str(FIXTURES / "space1.json"))
        self.assertEqual(project_domain.errors(), [])
        self.assertEqual(project_domain.source(), os.path.abspath(FIXTURES / "space1.json"))

    def test_listeners_are_called_on_change(self):
        calls = []
        callback = lambda: calls.append(project_domain.source())
        project_domain.add_listener(callback)
        try:
            project_domain.use_default()
        finally:
            project_domain.remove_listener(callback)
        self.assertEqual(calls, [""])

    def test_snapshot_and_restore(self):
        saved = project_domain.snapshot()
        project_domain.use_default()
        project_domain.restore(saved)
        self.assertIn("SPACECRAFT", project_domain.asset_types())


class TestConfigDiscovery(unittest.TestCase):

    def test_preference_is_the_fallback_when_nothing_is_found(self):
        path, how = project_domain.resolve_config_path("/a/pref.json", "/b/env.json", "/c/x.blend")
        self.assertEqual((path, how), (os.path.abspath("/a/pref.json"), "preferences"))

    def test_env_is_the_last_fallback(self):
        path, how = project_domain.resolve_config_path("", "/b/env.json", "/c/x.blend")
        self.assertEqual((path, how), (os.path.abspath("/b/env.json"), project_domain.ENV_CONFIG_PATH))

    def test_config_above_blend_file_wins_over_preference_and_env(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / project_config.CONFIG_FILENAME).write_text("{}", encoding="utf-8")
            blend = root / "Art" / "Rover.blend"
            blend.parent.mkdir()
            path, how = project_domain.resolve_config_path("/a/pref.json", "/b/env.json", str(blend))
        self.assertEqual((Path(path), how), (root / project_config.CONFIG_FILENAME, "auto-detected"))

    def test_each_blend_file_gets_its_own_projects_config(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            found = {}
            for project in ("GameA", "GameB"):
                (root / project / "Art").mkdir(parents=True)
                (root / project / project_config.CONFIG_FILENAME).write_text("{}", encoding="utf-8")
                path, _ = project_domain.resolve_config_path(
                    str(root / "GameA" / project_config.CONFIG_FILENAME), "", str(root / project / "Art" / "x.blend")
                )
                found[project] = Path(path)
        self.assertEqual(found["GameA"], root / "GameA" / project_config.CONFIG_FILENAME)
        self.assertEqual(found["GameB"], root / "GameB" / project_config.CONFIG_FILENAME)

    def test_detects_config_above_blend_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / project_config.CONFIG_FILENAME).write_text("{}", encoding="utf-8")
            blend = root / "Art-Source" / "Ship.blend"
            blend.parent.mkdir()
            path, how = project_domain.resolve_config_path("", "", str(blend))
        self.assertEqual((Path(path), how), (root / project_config.CONFIG_FILENAME, "auto-detected"))

    def test_nothing_configured(self):
        self.assertEqual(project_domain.resolve_config_path("", "", ""), ("", ""))

    def test_engine_root_is_relative_to_config_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            config_path = Path(tmpdir) / project_config.CONFIG_FILENAME
            project_config.write_config_file(_space1(), str(config_path))
            project_domain.load(str(config_path))
            self.assertEqual(project_domain.engine_root(), os.path.normpath(os.path.join(tmpdir, "Unity-Project")))

    def test_engine_root_unknown_without_engine_root(self):
        project_domain.activate(project_config.load_config(str(FIXTURES / "minimal.json")), str(FIXTURES / "minimal.json"))
        self.assertEqual(project_domain.engine_root(), "")


class TestLegacyAssetTypes(unittest.TestCase):
    """PLUG and SOCKET were asset types; they are now SPLICING_CONNECTOR part kinds."""

    def test_part_kind_key_maps_to_owning_asset_type(self):
        self.assertEqual(project_domain.normalize_asset_type("PLUG"), ("SPLICING_CONNECTOR", "PLUG"))
        self.assertEqual(project_domain.normalize_asset_type("socket"), ("SPLICING_CONNECTOR", "SOCKET"))
        self.assertEqual(project_domain.normalize_asset_type("SPACECRAFT", "HULL"), ("SPACECRAFT", "HULL"))
        self.assertEqual(project_domain.normalize_asset_type("UNKNOWN"), ("UNKNOWN", None))

    def test_ambiguous_part_kind_is_not_mapped(self):
        config = _space1()
        config["assetTypes"]["SPACECRAFT"]["partKinds"]["PLUG"] = deepcopy(
            config["assetTypes"]["SPLICING_CONNECTOR"]["partKinds"]["PLUG"]
        )
        project_domain.activate(config)
        self.assertEqual(project_domain.normalize_asset_type("PLUG"), ("PLUG", None))

    def test_plug_and_socket_are_not_asset_types(self):
        for kind in ("PLUG", "SOCKET"):
            self.assertNotIn(kind, project_domain.asset_types())
            self.assertIn(kind, project_domain.part_kinds("SPLICING_CONNECTOR"))

    def test_scene_with_plug_asset_type_reads_as_connector_part_kind(self):
        scene = {"scenelink_asset_type": "PLUG"}
        self.assertEqual(metadata_props.get(scene, "asset_type"), "SPLICING_CONNECTOR")
        self.assertEqual(metadata_props.get(scene, "ship_part_kind"), "PLUG")

    def test_legacy_prefixed_socket_reads_as_connector_part_kind(self):
        scene = {"space1_asset_type": "SOCKET"}
        self.assertEqual(metadata_props.get(scene, "asset_type"), "SPLICING_CONNECTOR")
        self.assertEqual(metadata_props.get(scene, "ship_part_kind"), "SOCKET")

    def test_stored_part_kind_wins(self):
        scene = {"scenelink_asset_type": "PLUG", "scenelink_ship_part_kind": "SOCKET"}
        self.assertEqual(metadata_props.get(scene, "ship_part_kind"), "SOCKET")

    def test_migrate_scene_rewrites_asset_type(self):
        scene = {"scenelink_asset_type": "SOCKET"}
        self.assertTrue(metadata_props.migrate_scene(scene))
        self.assertEqual(scene["scenelink_asset_type"], "SPLICING_CONNECTOR")
        self.assertEqual(scene["scenelink_ship_part_kind"], "SOCKET")
        self.assertFalse(metadata_props.migrate_scene(scene))

    def test_migrate_scene_leaves_current_types_alone(self):
        scene = {"scenelink_asset_type": "SPACECRAFT", "scenelink_ship_part_kind": "HULL"}
        self.assertFalse(metadata_props.migrate_scene(scene))
        self.assertEqual(scene, {"scenelink_asset_type": "SPACECRAFT", "scenelink_ship_part_kind": "HULL"})

    def test_old_call_forms_still_resolve(self):
        path, ok = path_utils.generate_export_path(
            "PLUG", faction="ARES", role="CORE", unity_project_root=ROOT, filename="Model_Plug_Ares_Core"
        )
        self.assertTrue(ok)
        self.assertEqual(path, f"{ROOT}/Assets/_Game/Splicing/Factions/Ares/Core/Models/Model_Plug_Ares_Core.fbx")
        self.assertEqual(validation.get_expected_filename("SOCKET", "ARES", "CORE"), "Model_Socket_Ares_Core")
        self.assertTrue(validation.validate_metadata("PLUG", faction="ARES", role="CORE").is_valid)


class TestSingleConnectorNeedsPartKind(unittest.TestCase):

    def test_connector_without_part_kind_is_invalid(self):
        result = validation.validate_metadata("SPLICING_CONNECTOR", faction="ARES", role="CORE")
        self.assertFalse(result.is_valid)
        self.assertEqual([e.field for e in result.errors], ["ship_part_kind"])

    def test_connector_without_part_kind_has_no_path(self):
        self.assertEqual(
            path_utils.generate_export_path("SPLICING_CONNECTOR", faction="ARES", role="CORE", unity_project_root=ROOT),
            ("", False),
        )


class TestPropertyKeys(unittest.TestCase):

    def test_space1_prefixes(self):
        self.assertEqual(project_domain.property_key("faction"), "scenelink_faction")
        self.assertEqual(project_domain.legacy_property_keys("faction"), ["space1_faction"])
        self.assertEqual(project_domain.legacy_property_keys("show_bulk_scaffolding"), [])

    def test_custom_prefix_and_several_legacy_prefixes(self):
        config = _space1()
        config["metadata"]["propertyPrefix"] = "studio_"
        config["metadata"]["legacyPrefixes"] = ["scenelink_", "space1_"]
        project_domain.activate(config)
        scene = {"space1_role": "CORE"}
        self.assertEqual(metadata_props.get(scene, "role"), "CORE")
        metadata_props.set(scene, "role", "POWERHV")
        self.assertEqual(scene["studio_role"], "POWERHV")
        self.assertEqual(metadata_props.get(scene, "role"), "POWERHV")
        metadata_props.delete(scene, "role")
        self.assertEqual(scene, {})

    def test_mirror_legacy_writes_every_legacy_key(self):
        config = _space1()
        config["metadata"]["legacyPrefixes"] = ["space1_", "old_"]
        project_domain.activate(config)
        scene = {}
        metadata_props.set(scene, "standard", "MANIFOLD", mirror_legacy=True)
        self.assertEqual(scene, {"scenelink_standard": "MANIFOLD", "space1_standard": "MANIFOLD", "old_standard": "MANIFOLD"})


class TestAliases(unittest.TestCase):

    def test_faction_alias_resolves_on_read(self):
        self.assertEqual(metadata_props.get({"scenelink_faction": "NASA"}, "faction"), "LEGACY")
        self.assertEqual(metadata_props.get({"space1_family": "nasa"}, "family"), "LEGACY")

    def test_alias_of_any_definition(self):
        config = _space1()
        config["metadata"]["definitions"]["role"]["aliases"] = {"POWER": "POWERHV"}
        project_domain.activate(config)
        self.assertEqual(metadata_props.get({"scenelink_role": "POWER"}, "role"), "POWERHV")
        path, ok = path_utils.generate_export_path(
            "CONTROL", faction="ARES", role="POWER", name="Lever", unity_project_root=ROOT
        )
        self.assertEqual((path, ok), (f"{ROOT}/Assets/_Game/Splicing/Factions/Ares/PowerHV/Models/", True))

    def test_alias_in_override_condition(self):
        config = _space1()
        config["metadata"]["definitions"]["faction"]["aliases"]["MEGACORP"] = "CORP"
        project_domain.activate(config)
        folder = project_domain.resolve_folder(
            "SPLICING_CONNECTOR", "PLUG", {"faction": "MEGACORP", "role": "CORE", "standard": "MANIFOLD"}, bulk=True
        )
        self.assertEqual(folder, "Assets/_Game/Splicing/Factions/Corp/Manifold/Core/Models")


class TestPathOverrides(unittest.TestCase):
    """pathTemplateOverrides are general: any condition, any number, in order."""

    def setUp(self):
        config = _space1()
        kind = config["assetTypes"]["SPLICING_CONNECTOR"]["partKinds"]["PLUG"]
        kind["pathTemplateOverrides"] = [
            {"when": {"faction": "ARES", "role": "CORE"}, "pathTemplate": "Assets/Ares/Core/{name}"},
            {"when": {"faction": "ARES"}, "pathTemplate": "Assets/Ares/{role}"},
        ]
        self.assertEqual(project_config.validate_config(config), [])
        project_domain.activate(config)

    def _bulk(self, **metadata):
        return path_utils.generate_bulk_export_path(
            "SPLICING_CONNECTOR", "PLUG", unity_project_root=ROOT, filename="F", **metadata
        )

    def test_first_matching_override_with_filled_placeholders_wins(self):
        self.assertEqual(self._bulk(faction="ARES", role="CORE", name="Head")[0], f"{ROOT}/Assets/Ares/Core/Head/F.fbx")

    def test_override_with_empty_placeholder_is_skipped(self):
        self.assertEqual(self._bulk(faction="ARES", role="CORE")[0], f"{ROOT}/Assets/Ares/Core/F.fbx")

    def test_no_override_matches(self):
        self.assertEqual(
            self._bulk(faction="LEGACY", role="CORE")[0],
            f"{ROOT}/Assets/_Game/Splicing/Factions/Legacy/Core/Models/F.fbx",
        )


class TestAssetFields(unittest.TestCase):

    def test_fields_per_asset_type(self):
        self.assertEqual(project_domain.asset_fields("SPACECRAFT"), ["faction", "name"])
        self.assertEqual(project_domain.asset_fields("SPLICING_CONNECTOR"), ["faction", "role", "standard", "name"])
        self.assertEqual(project_domain.asset_fields("CONTROL"), ["faction", "name", "role", "standard"])
        self.assertEqual(project_domain.asset_fields("GENERAL"), [])

    def test_field_applies_follows_condition(self):
        self.assertTrue(project_domain.field_applies("SPLICING_CONNECTOR", "standard", {"faction": "CORP"}))
        self.assertFalse(project_domain.field_applies("SPLICING_CONNECTOR", "standard", {"faction": "ARES"}))
        self.assertTrue(project_domain.field_applies("SPLICING_CONNECTOR", "role", {}))

    def test_every_asset_type_exports_because_of_generic_parts(self):
        self.assertEqual(project_domain.bulk_asset_types(), ["GENERAL", "SPACECRAFT", "SPLICING_CONNECTOR", "CONTROL", "OTHER"])
        self.assertEqual(
            list(project_domain.all_part_kinds()),
            ["MODEL", "HULL", "DECK", "MODULE", "BLOCKOUT", "PLUG", "SOCKET", "GENERIC"],
        )


class TestOtherProject(unittest.TestCase):
    """A project with its own domain needs no code changes."""

    def setUp(self):
        self.config = {
            "schemaVersion": "1.0",
            "project": {"name": "Dungeon"},
            "metadata": {
                "propertyPrefix": "dng_",
                "definitions": {
                    "biome": {"label": "Biome", "values": {"CAVE": "Cave", "CRYPT": "Crypt"}},
                },
            },
            "assetTypes": {
                "PROP": {"label": "Prop", "requiredMetadata": ["biome"], "pathTemplate": "Assets/Props/{biome}"},
                "TILESET": {
                    "label": "Tileset",
                    "requiredMetadata": ["biome", "name"],
                    "partKinds": {
                        "FLOOR": {"collectionPath": "Export/Floor", "pathTemplate": "Assets/Tiles/{biome}/{name}/Floor"},
                    },
                },
            },
        }
        self.assertEqual(project_config.validate_config(self.config), [])
        project_domain.activate(self.config)

    def test_paths(self):
        self.assertEqual(path_utils.generate_export_path("PROP", unity_project_root=ROOT, filename="Barrel"), ("", False))
        self.assertEqual(
            path_utils.generate_export_path("PROP", unity_project_root=ROOT, filename="Barrel", metadata={"biome": "CRYPT"}),
            (f"{ROOT}/Assets/Props/Crypt/Barrel.fbx", True),
        )
        self.assertEqual(
            path_utils.generate_bulk_export_path(
                "TILESET", "FLOOR", name="Mine", unity_project_root=ROOT, metadata={"biome": "CAVE"}
            ),
            (f"{ROOT}/Assets/Tiles/Cave/Mine/Floor/", True),
        )

    def test_validation_uses_config_fields(self):
        result = validation.validate_metadata("PROP")
        self.assertEqual([(e.field, e.message) for e in result.errors],
                         [("biome", "Biome required for PROP assets. Must be one of: CAVE, CRYPT")])
        self.assertTrue(validation.validate_metadata("PROP", metadata={"biome": "CAVE"}).is_valid)
        bad = validation.validate_metadata("PROP", metadata={"biome": "SWAMP"})
        self.assertEqual([e.field for e in bad.errors], ["biome"])
        missing = validation.validate_metadata("TILESET", name="Mine")
        self.assertEqual([e.field for e in missing.errors], ["biome"])

    def test_property_prefix(self):
        scene = {}
        metadata_props.set(scene, "asset_type", "PROP")
        self.assertEqual(scene, {"dng_asset_type": "PROP"})

    def test_space1_types_are_gone(self):
        self.assertFalse(validation.validate_metadata("SPACECRAFT", faction="ARES", name="X", ship_part_kind="HULL").is_valid)


if __name__ == "__main__":
    unittest.main()
