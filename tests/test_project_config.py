"""Tests for scene_link.project_config and the config fixtures.

The JSON Schema is checked with the ``jsonschema`` package (a dev dependency
only); those tests are skipped when it is not installed. The add-on itself
never imports ``jsonschema``.
"""

import json
import re
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

import pytest

from scene_link import path_utils, project_config

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = REPO_ROOT / "schema" / "scenelink.config.schema.json"
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "config"


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _schema_validator():
    jsonschema = pytest.importorskip("jsonschema")
    schema = _read_json(SCHEMA_PATH)
    jsonschema.Draft202012Validator.check_schema(schema)
    return jsonschema.Draft202012Validator(schema)


def _invalid_cases():
    return _read_json(FIXTURES / "invalid-cases.json")["cases"]


# ---------------------------------------------------------------------------
# Fixtures validate (or fail) as expected
# ---------------------------------------------------------------------------

class TestValidFixtures(unittest.TestCase):

    def test_minimal_loads(self):
        config = project_config.load_config(str(FIXTURES / "minimal.json"))
        self.assertEqual(config["project"]["name"], "Minimal")

    def test_space1_loads(self):
        config = project_config.load_config(str(FIXTURES / "space1.json"))
        self.assertEqual(config["project"]["engine"], "unity")

    def test_minimal_gets_default_conventions(self):
        config = project_config.load_config(str(FIXTURES / "minimal.json"))
        self.assertEqual(project_config.get_conventions(config), project_config.DEFAULT_CONVENTIONS)
        self.assertEqual(project_config.get_property_prefix(config), "scenelink_")
        self.assertEqual(project_config.get_legacy_prefixes(config), [])

    def test_partial_conventions_merge_with_defaults(self):
        config = {"conventions": {"colliders": {"box": ["BOX_"]}, "upAxis": "Y"}}
        conventions = project_config.get_conventions(config)
        self.assertEqual(conventions["colliders"]["box"], ["BOX_"])
        self.assertEqual(conventions["colliders"]["mesh"], ["UCX_", "MCDCX_"])
        self.assertEqual(conventions["upAxis"], "Y")
        self.assertEqual(conventions["prefabMarkerPrefix"], "Prefab_")


@pytest.mark.parametrize("case", _invalid_cases(), ids=lambda case: case["file"])
def test_invalid_fixture_reports_one_error_at_expected_path(case):
    with pytest.raises(project_config.ConfigValidationError) as raised:
        project_config.load_config(str(FIXTURES / case["file"]))
    paths = [error.path for error in raised.value.errors]
    assert paths == [case["errorPath"]], raised.value.errors


@pytest.mark.parametrize("case", _invalid_cases(), ids=lambda case: case["file"])
def test_invalid_fixture_fails_in_its_layer(case):
    data = _read_json(FIXTURES / case["file"])
    structural = project_config.validate_structure(data)
    if case["layer"] == "schema":
        assert structural, "expected a structural error"
    else:
        assert structural == []
        assert project_config.validate_semantics(data)


def test_every_invalid_fixture_is_in_the_manifest():
    listed = {case["file"] for case in _invalid_cases()}
    on_disk = {path.name for path in FIXTURES.glob("invalid-*.json")} - {"invalid-cases.json"}
    assert listed == on_disk


# ---------------------------------------------------------------------------
# Python validator agrees with the JSON Schema
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name", ["minimal.json", "space1.json"])
def test_schema_accepts_valid_fixture(name):
    validator = _schema_validator()
    assert list(validator.iter_errors(_read_json(FIXTURES / name))) == []


@pytest.mark.parametrize("case", _invalid_cases(), ids=lambda case: case["file"])
def test_schema_verdict_matches_layer(case):
    validator = _schema_validator()
    schema_valid = validator.is_valid(_read_json(FIXTURES / case["file"]))
    assert schema_valid == (case["layer"] == "semantic")


# Values swapped in for every node of a valid config. Together they hit each
# type check, pattern and enum in the schema.
_SUBSTITUTES = [
    None, True, 0, 1.5, "", "x", "UPPER_KEY", "lower_key", "Prefix_", "_Suffix",
    "Assets/{faction}/Models", "Assets/../Out", "/abs", "Assets/{bad key}",
    "Z", "1.0", "name", [], ["UCX_"], ["UCX_", "UCX_"], {}, {"when": {"faction": "CORP"}},
]


_MAP_KEY = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")


def _fixed_schema_keys(node, found):
    """Collect every property name the schema fixes, so they are not treated as map entries."""
    if isinstance(node, dict):
        found.update(node.get("properties", {}))
        for value in node.values():
            _fixed_schema_keys(value, found)
    elif isinstance(node, list):
        for value in node:
            _fixed_schema_keys(value, found)
    return found


_FIXED_KEYS = frozenset(_fixed_schema_keys(_read_json(SCHEMA_PATH), set()))


def _mutations(document):
    """Yield (description, mutated document) for single edits to ``document``."""

    def walk(node, path):
        if isinstance(node, dict):
            yield path + ("<add zzUnknown>",), lambda parent: parent.__setitem__("zzUnknown", "x")
            yield path + ("<add BAD KEY>",), lambda parent: parent.__setitem__("BAD KEY", {})
            for key in list(node):
                yield path + (key, "<delete>"), (lambda k: lambda parent: parent.pop(k))(key)
                for index, substitute in enumerate(_SUBSTITUTES):
                    yield (
                        path + (key, f"<set {index}>"),
                        (lambda k, s: lambda parent: parent.__setitem__(k, deepcopy(s)))(key, substitute),
                    )
                yield from walk(node[key], path + (key,))
        elif isinstance(node, list):
            yield path + ("<append dup>",), lambda parent: parent.append(deepcopy(parent[0])) if parent else None
            for index in range(len(node)):
                for sub_index, substitute in enumerate(_SUBSTITUTES):
                    yield (
                        path + (index, f"<set {sub_index}>"),
                        (lambda i, s: lambda parent: parent.__setitem__(i, deepcopy(s)))(index, substitute),
                    )
                yield from walk(node[index], path + (index,))

    seen = set()
    for description, edit in walk(document, ()):
        # Entries of one map (e.g. every part kind) share a schema location:
        # mutate only the first entry at each location to keep the test fast.
        location = tuple(
            "<item>" if isinstance(step, int)
            else "<entry>" if _MAP_KEY.match(step) and step not in _FIXED_KEYS
            else step
            for step in description
        )
        if location in seen:
            continue
        seen.add(location)
        mutated = deepcopy(document)
        parent = mutated
        for step in description[:-2] if not str(description[-1]).startswith(("<add", "<append")) else description[:-1]:
            parent = parent[step]
        edit(parent)
        yield description, mutated


@pytest.mark.parametrize("name", ["minimal.json", "space1.json"])
def test_python_validator_agrees_with_schema_on_mutations(name):
    validator = _schema_validator()
    document = _read_json(FIXTURES / name)
    disagreements = []
    checked = 0
    for description, mutated in _mutations(document):
        checked += 1
        schema_valid = validator.is_valid(mutated)
        python_valid = project_config.validate_structure(mutated) == []
        if schema_valid != python_valid:
            disagreements.append((description, schema_valid, python_valid))
    assert checked > 100
    assert disagreements == []


def test_schema_defaults_match_python_defaults():
    schema = _read_json(SCHEMA_PATH)
    metadata = schema["properties"]["metadata"]["properties"]
    assert metadata["propertyPrefix"]["default"] == project_config.DEFAULT_PROPERTY_PREFIX

    conventions = schema["properties"]["conventions"]["properties"]
    from_schema = {
        "prefabMarkerPrefix": conventions["prefabMarkerPrefix"]["default"],
        "pinMarkerPrefix": conventions["pinMarkerPrefix"]["default"],
        "colliders": {k: v["default"] for k, v in conventions["colliders"]["properties"].items()},
        "textureSuffixes": {k: v["default"] for k, v in conventions["textureSuffixes"]["properties"].items()},
        "upAxis": conventions["upAxis"]["default"],
    }
    assert from_schema == project_config.DEFAULT_CONVENTIONS


def test_schema_versions_match():
    schema = _read_json(SCHEMA_PATH)
    assert tuple(schema["properties"]["schemaVersion"]["enum"]) == project_config.SUPPORTED_SCHEMA_VERSIONS


# ---------------------------------------------------------------------------
# Loading errors
# ---------------------------------------------------------------------------

class TestLoadErrors(unittest.TestCase):

    def _load_text(self, text):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / project_config.CONFIG_FILENAME
            path.write_text(text, encoding="utf-8")
            return project_config.load_config(str(path))

    def test_invalid_json_reports_line(self):
        with self.assertRaises(project_config.ConfigValidationError) as raised:
            self._load_text('{\n  "schemaVersion": "1.0",\n  oops\n}')
        self.assertEqual(raised.exception.errors[0].path, "$")
        self.assertIn("line 3", raised.exception.errors[0].message)

    def test_duplicate_keys_are_rejected(self):
        with self.assertRaises(project_config.ConfigValidationError) as raised:
            self._load_text('{"schemaVersion": "1.0", "schemaVersion": "1.0"}')
        self.assertIn("duplicate key 'schemaVersion'", raised.exception.errors[0].message)

    def test_missing_file(self):
        with self.assertRaises(project_config.ConfigValidationError) as raised:
            project_config.load_config(str(FIXTURES / "does-not-exist.json"))
        self.assertIn("cannot read file", raised.exception.errors[0].message)

    def test_root_must_be_object(self):
        self.assertEqual(
            project_config.validate_config([]),
            [project_config.ConfigError("$", "must be an object, not array")],
        )

    def test_message_lists_every_error(self):
        data = {"schemaVersion": "1.0", "project": {}, "assetTypes": {}}
        errors = project_config.validate_config(data)
        self.assertEqual(
            [error.path for error in errors],
            ["$.project.name", "$.assetTypes"],
        )
        text = str(project_config.ConfigValidationError(errors, "cfg.json"))
        self.assertIn("cfg.json", text)
        self.assertIn("$.project.name: is required", text)

    def test_unusual_keys_use_bracket_paths(self):
        data = _read_json(FIXTURES / "minimal.json")
        data["assetTypes"]["GENERAL"]["my key"] = 1
        errors = project_config.validate_structure(data)
        self.assertEqual([e.path for e in errors], ['$.assetTypes.GENERAL["my key"]'])

    def test_semantic_checks_wait_for_valid_structure(self):
        data = _read_json(FIXTURES / "invalid-unknown-placeholder.json")
        data["project"] = "not an object"
        self.assertEqual([e.path for e in project_config.validate_config(data)], ["$.project"])


class TestPathTemplateRules(unittest.TestCase):
    """The pathTemplate pattern keeps exports inside the engine root."""

    def _errors(self, template):
        data = _read_json(FIXTURES / "minimal.json")
        data["assetTypes"]["GENERAL"]["pathTemplate"] = template
        return project_config.validate_structure(data)

    def test_accepts_folder_templates(self):
        for template in ("Assets/_Game/Models", "Assets/{faction}/{name}/Models", "Models", "Assets/v1.2/x"):
            self.assertEqual(self._errors(template), [], template)

    def test_rejects_unsafe_or_malformed_templates(self):
        for template in (
            "", "/Assets", "Assets/", "Assets//Models", "../Assets", "Assets/..", "Assets/../x",
            "./Assets", "C:/Assets", "Assets\\Models", "Assets/{Faction}", "Assets/{faction",
            "Assets/faction}", "Assets/{}",
        ):
            self.assertNotEqual(self._errors(template), [], template)


# ---------------------------------------------------------------------------
# Reading, writing and finding config files
# ---------------------------------------------------------------------------

class TestConfigFiles(unittest.TestCase):

    def test_read_config_file_returns_v1_config_without_notes(self):
        config, notes = project_config.read_config_file(str(FIXTURES / "space1.json"))
        self.assertEqual(config, _read_json(FIXTURES / "space1.json"))
        self.assertEqual(notes, [])

    def test_read_config_file_reports_errors_with_json_paths(self):
        with self.assertRaises(project_config.ConfigValidationError) as raised:
            project_config.read_config_file(str(FIXTURES / "invalid-unknown-placeholder.json"))
        self.assertTrue(all(error.path.startswith("$") for error in raised.exception.errors))

    def test_write_then_read_round_trips_and_keeps_key_order(self):
        config = project_config.load_config(str(FIXTURES / "space1.json"))
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / project_config.CONFIG_FILENAME
            project_config.write_config_file(config, str(path))
            text = path.read_text(encoding="utf-8")
            reread = project_config.load_config(str(path))
        self.assertEqual(reread, config)
        # Key order is menu order in the UI, so it must survive a save.
        self.assertEqual(list(reread["assetTypes"]), list(config["assetTypes"]))
        self.assertTrue(text.endswith("}\n"))

    def test_write_refuses_an_invalid_config(self):
        config = _read_json(FIXTURES / "minimal.json")
        del config["project"]
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / project_config.CONFIG_FILENAME
            with self.assertRaises(project_config.ConfigValidationError):
                project_config.write_config_file(config, str(path))
            self.assertFalse(path.exists())

    def test_find_config_file_searches_parent_folders(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / project_config.CONFIG_FILENAME).write_text("{}", encoding="utf-8")
            nested = root / "Art-Source" / "Ships"
            nested.mkdir(parents=True)
            self.assertEqual(
                Path(project_config.find_config_file(str(nested))),
                root / project_config.CONFIG_FILENAME,
            )

    def test_find_config_file_returns_none_when_absent(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            # A temp folder's parents can, in principle, hold a config; use a
            # name no real project would place at a drive root.
            self.assertIsNone(project_config.find_config_file(""))
            found = project_config.find_config_file(tmpdir)
            if found is not None:
                self.assertFalse(Path(found).is_relative_to(Path(tmpdir)))


# ---------------------------------------------------------------------------
# Migration from the pre-v1 bulk_asset_schemas.json export
# ---------------------------------------------------------------------------
# legacy-bulk-asset-schemas.json is BULK_ASSET_SCHEMAS as constants.py held it
# before S2, written the way the old "Export Config" button wrote it.

class TestLegacyMigration(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.legacy = _read_json(FIXTURES / "legacy-bulk-asset-schemas.json")
        cls.space1 = _read_json(FIXTURES / "space1.json")

    def test_detects_legacy_format(self):
        self.assertTrue(project_config.is_legacy_bulk_schemas(self.legacy))
        self.assertFalse(project_config.is_legacy_bulk_schemas(self.space1))

    def test_migrated_config_is_valid(self):
        config, errors = project_config.migrate_legacy_bulk_schemas(self.legacy)
        self.assertEqual(errors, [])
        self.assertEqual(project_config.validate_config(config), [])

    def test_read_config_file_migrates_with_a_note(self):
        config, notes = project_config.read_config_file(str(FIXTURES / "legacy-bulk-asset-schemas.json"))
        self.assertEqual(len(notes), 1)
        self.assertIn("pre-v1", notes[0])
        self.assertIn("SPACECRAFT", config["assetTypes"])

    def test_definitions_match_space1_config(self):
        config, _ = project_config.migrate_legacy_bulk_schemas(self.legacy)
        expected = deepcopy(self.space1["metadata"]["definitions"])
        # The legacy format had no aliases.
        for definition in expected.values():
            definition.pop("aliases", None)
        self.assertEqual(config["metadata"]["definitions"], expected)
        self.assertNotIn("propertyPrefix", config["metadata"])  # scenelink_ is the default

    def test_bulk_asset_types_match_space1_config(self):
        config, _ = project_config.migrate_legacy_bulk_schemas(self.legacy)
        self.assertEqual(sorted(config["assetTypes"]), ["SPACECRAFT", "SPLICING_CONNECTOR"])
        for type_key, migrated in config["assetTypes"].items():
            expected = self.space1["assetTypes"][type_key]
            with self.subTest(asset_type=type_key):
                self.assertEqual(migrated["partKinds"], expected["partKinds"])
                self.assertEqual(migrated["requiredMetadata"], expected["requiredMetadata"])
                self.assertEqual(migrated.get("conditionalMetadata"), expected.get("conditionalMetadata"))

    def test_unreadable_condition_is_an_error(self):
        legacy = deepcopy(self.legacy)
        legacy["asset_types"]["SPLICING_CONNECTOR"]["conditional_metadata"]["standard"] = "faction in (CORP, ARES)"
        _, errors = project_config.migrate_legacy_bulk_schemas(legacy)
        self.assertEqual(
            [error.path for error in errors],
            ["$.asset_types.SPLICING_CONNECTOR.conditional_metadata.standard"],
        )

    def test_prop_key_prefix_becomes_property_prefix(self):
        legacy = deepcopy(self.legacy)
        for key, definition in legacy["metadata_definitions"].items():
            definition["prop_key"] = f"studio_{key}"
        config, errors = project_config.migrate_legacy_bulk_schemas(legacy)
        self.assertEqual(errors, [])
        self.assertEqual(config["metadata"]["propertyPrefix"], "studio_")


# ---------------------------------------------------------------------------
# path-cases.json
# ---------------------------------------------------------------------------

_PATH_CASES = _read_json(FIXTURES / "path-cases.json")


def _normalized_root(case):
    root = case.get("engineRoot", _PATH_CASES["engineRoot"])
    return root.replace("\\", "/").rstrip("/")


@pytest.mark.parametrize("case", _PATH_CASES["cases"], ids=lambda case: case["id"])
def test_path_case_matches_path_utils(case):
    """path_utils, driven by the active config (space1.json), gives every expected path."""
    metadata = case["metadata"]
    kwargs = dict(
        faction=metadata.get("faction"),
        name=metadata.get("name"),
        role=metadata.get("role"),
        standard=metadata.get("standard"),
        unity_project_root=case.get("engineRoot", _PATH_CASES["engineRoot"]),
        filename=case["fileName"],
    )
    if case["export"] == "single":
        result = path_utils.generate_export_path(
            case["assetType"],
            ship_part_kind=case["partKind"],
            ship_section=metadata.get("section"),
            **kwargs,
        )
    else:
        result = path_utils.generate_bulk_export_path(
            case["assetType"], case["partKind"], section=metadata.get("section"), **kwargs
        )

    if case["expected"] is None:
        assert result == ("", False)
    else:
        assert result == (f"{_normalized_root(case)}/{case['expected']}", True)


def _resolve_from_config(config, case):
    """Reference resolver: build the export path from the config alone.

    Independent of project_domain.resolve_folder, as a cross-check of it.
    """
    asset_type = config["assetTypes"].get(case["assetType"])
    if asset_type is None:
        return None
    if case["export"] == "bulk":
        owner = asset_type.get("partKinds", {}).get(case["partKind"])
        if owner is None:
            return None
    else:
        if asset_type.get("requiresPartKind") and not case["partKind"]:
            return None
        owner = asset_type
        if "pathTemplate" not in owner:
            return None

    metadata = case["metadata"]
    definitions = config.get("metadata", {}).get("definitions", {})

    def fill(template):
        values = {}
        for field in project_config.placeholders(template):
            raw = metadata.get(field)
            if not raw:
                return None
            values[field] = definitions[field]["values"].get(raw, raw) if field in definitions else raw
        return template.format_map(values)

    folder = None
    for override in owner.get("pathTemplateOverrides", []):
        if all(metadata.get(key) == value for key, value in override["when"].items()):
            folder = fill(override["pathTemplate"])
            if folder:
                break
    if folder is None:
        folder = fill(owner["pathTemplate"])
    if folder is None:
        return None

    file_name = case["fileName"]
    if not file_name:
        return f"{folder}/"
    if file_name.endswith(".fbx"):
        file_name = file_name[:-4]
    return f"{folder}/{file_name}.fbx"


@pytest.mark.parametrize("case", _PATH_CASES["cases"], ids=lambda case: case["id"])
def test_path_case_resolves_from_config(case):
    config = project_config.load_config(str(FIXTURES / _PATH_CASES["config"]))
    assert _resolve_from_config(config, case) == case["expected"]


if __name__ == "__main__":
    unittest.main()
