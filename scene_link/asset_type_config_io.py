"""Utilities for exporting/importing SceneLink asset type configuration."""

from __future__ import annotations

import json
from copy import deepcopy
from datetime import datetime, timezone


def build_scene_link_config(constants_module) -> dict:
    """Build a serializable config snapshot from constants used by the add-on."""
    asset_schemas = deepcopy(getattr(constants_module, "ASSET_SCHEMAS", {}))
    bulk_asset_schemas = deepcopy(getattr(constants_module, "BULK_ASSET_SCHEMAS", {}))
    return {
        "format": "SceneLinkConfig",
        "version": 1,
        "exported_at_utc": datetime.now(timezone.utc).isoformat(),
        "asset_schemas": asset_schemas,
        "bulk_asset_schemas": bulk_asset_schemas,
    }


def export_config(config: dict, filepath: str) -> None:
    """Write config JSON to disk."""
    with open(filepath, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, sort_keys=True)


def import_config(filepath: str) -> tuple[dict, list[str]]:
    """Load config JSON and return validation errors if any."""
    with open(filepath, "r", encoding="utf-8") as handle:
        config = json.load(handle)

    errors = []
    if not isinstance(config, dict):
        return {}, ["Config root must be a JSON object"]

    if config.get("format") != "SceneLinkConfig":
        errors.append("Config format must be 'SceneLinkConfig'")

    asset_schemas = config.get("asset_schemas")
    if not isinstance(asset_schemas, dict):
        errors.append("asset_schemas must be an object")

    return config, errors


def apply_config(config: dict, constants_module) -> None:
    """Apply imported config to module-level constants in memory."""
    constants_module.ASSET_SCHEMAS = deepcopy(config.get("asset_schemas", {}))
    bulk = config.get("bulk_asset_schemas")
    if isinstance(bulk, dict) and bulk:
        constants_module.BULK_ASSET_SCHEMAS = deepcopy(bulk)
