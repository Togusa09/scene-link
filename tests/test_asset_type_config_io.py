"""Unit tests for BULK_ASSET_SCHEMAS config export helpers."""

import json
import tempfile
import unittest
from pathlib import Path

from scene_link import asset_type_config_io, constants


class TestAssetTypeConfigIO(unittest.TestCase):
    """Validate raw BULK_ASSET_SCHEMAS import/export helpers."""

    def test_build_bulk_asset_schema_export_returns_bulk_schema(self):
        export_data = asset_type_config_io.build_bulk_asset_schema_export(constants)

        self.assertIsInstance(export_data, dict)
        self.assertEqual(export_data, constants.BULK_ASSET_SCHEMAS)
        self.assertIn("metadata_definitions", export_data)
        self.assertIn("asset_types", export_data)

    def test_export_config_writes_raw_bulk_schema_json(self):
        export_data = asset_type_config_io.build_bulk_asset_schema_export(constants)

        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = Path(tmpdir) / "bulk_asset_schemas.json"
            asset_type_config_io.export_config(export_data, str(filepath))

            written = json.loads(filepath.read_text(encoding="utf-8"))

        self.assertEqual(written, constants.BULK_ASSET_SCHEMAS)

    def test_import_config_accepts_bulk_schema_shape(self):
        export_data = asset_type_config_io.build_bulk_asset_schema_export(constants)

        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = Path(tmpdir) / "bulk_asset_schemas.json"
            filepath.write_text(json.dumps(export_data), encoding="utf-8")
            imported, errors = asset_type_config_io.import_config(str(filepath))

        self.assertEqual(errors, [])
        self.assertEqual(imported, constants.BULK_ASSET_SCHEMAS)

    def test_import_config_rejects_missing_part_kind_collection_path(self):
        invalid = json.loads(json.dumps(constants.BULK_ASSET_SCHEMAS))
        del invalid["asset_types"]["SPACECRAFT"]["part_kinds"]["HULL"]["collection_path"]

        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = Path(tmpdir) / "bulk_asset_schemas.json"
            filepath.write_text(json.dumps(invalid), encoding="utf-8")
            _, errors = asset_type_config_io.import_config(str(filepath))

        self.assertTrue(any("collection_path must be a non-empty string" in err for err in errors))

    def test_import_config_rejects_missing_metadata_definition_values(self):
        invalid = json.loads(json.dumps(constants.BULK_ASSET_SCHEMAS))
        invalid["metadata_definitions"]["role"].pop("values", None)

        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = Path(tmpdir) / "bulk_asset_schemas.json"
            filepath.write_text(json.dumps(invalid), encoding="utf-8")
            _, errors = asset_type_config_io.import_config(str(filepath))

        self.assertTrue(any("metadata_definitions.role.values must be an object" == err for err in errors))


if __name__ == "__main__":
    unittest.main()
