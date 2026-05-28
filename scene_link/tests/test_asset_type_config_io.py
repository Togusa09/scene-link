"""Unit tests for BULK_ASSET_SCHEMAS config export helpers."""

import json
import tempfile
import unittest
from pathlib import Path

from .. import asset_type_config_io, constants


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


if __name__ == "__main__":
    unittest.main()
