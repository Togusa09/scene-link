"""Utilities for exporting/importing SceneLink asset type configuration."""

from __future__ import annotations

import json
from copy import deepcopy
def build_bulk_asset_schema_export(constants_module) -> dict:
    """Build a serializable snapshot of BULK_ASSET_SCHEMAS."""
    bulk_asset_schemas = deepcopy(getattr(constants_module, "BULK_ASSET_SCHEMAS", {}))
    return bulk_asset_schemas if isinstance(bulk_asset_schemas, dict) else {}


def export_config(config: dict, filepath: str) -> None:
    """Write config JSON to disk."""
    with open(filepath, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, sort_keys=True)


def import_config(filepath: str) -> tuple[dict, list[str]]:
    """Load BULK_ASSET_SCHEMAS JSON and return validation errors if any."""
    with open(filepath, "r", encoding="utf-8") as handle:
        config = json.load(handle)

    errors = []
    if not isinstance(config, dict):
        return {}, ["Config root must be a JSON object"]

    metadata_definitions = config.get("metadata_definitions")
    if not isinstance(metadata_definitions, dict):
        errors.append("metadata_definitions must be an object")

    asset_types = config.get("asset_types")
    if not isinstance(asset_types, dict):
        errors.append("asset_types must be an object")

    return config, errors


def apply_config(config: dict, constants_module) -> None:
    """Apply imported config to module-level constants in memory."""
    if isinstance(config, dict) and config:
        constants_module.BULK_ASSET_SCHEMAS = deepcopy(config)
