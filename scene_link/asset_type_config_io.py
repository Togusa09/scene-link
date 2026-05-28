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
    else:
        for key, definition in metadata_definitions.items():
            if not isinstance(definition, dict):
                errors.append(f"metadata_definitions.{key} must be an object")
                continue
            if not isinstance(definition.get("name"), str) or not definition.get("name").strip():
                errors.append(f"metadata_definitions.{key}.name must be a non-empty string")
            if not isinstance(definition.get("description"), str):
                errors.append(f"metadata_definitions.{key}.description must be a string")
            if not isinstance(definition.get("values"), dict):
                errors.append(f"metadata_definitions.{key}.values must be an object")

    asset_types = config.get("asset_types")
    if not isinstance(asset_types, dict):
        errors.append("asset_types must be an object")
    else:
        for asset_type, schema in asset_types.items():
            if not isinstance(schema, dict):
                errors.append(f"asset_types.{asset_type} must be an object")
                continue

            part_kinds = schema.get("part_kinds")
            if not isinstance(part_kinds, dict) or not part_kinds:
                errors.append(f"asset_types.{asset_type}.part_kinds must be a non-empty object")
                continue

            for part_kind, part_schema in part_kinds.items():
                if not isinstance(part_schema, dict):
                    errors.append(f"asset_types.{asset_type}.part_kinds.{part_kind} must be an object")
                    continue

                collection_path = part_schema.get("collection_path")
                if not isinstance(collection_path, str) or not collection_path.strip():
                    errors.append(
                        f"asset_types.{asset_type}.part_kinds.{part_kind}.collection_path must be a non-empty string"
                    )

                path_template = part_schema.get("path_template")
                path_template_corp = part_schema.get("path_template_corp")
                has_template = isinstance(path_template, str) and bool(path_template.strip())
                has_corp_template = isinstance(path_template_corp, str) and bool(path_template_corp.strip())
                if not has_template and not has_corp_template:
                    errors.append(
                        f"asset_types.{asset_type}.part_kinds.{part_kind} must define path_template or path_template_corp"
                    )

    return config, errors


def apply_config(config: dict, constants_module) -> None:
    """Apply imported config to module-level constants in memory."""
    if isinstance(config, dict) and config:
        constants_module.BULK_ASSET_SCHEMAS = deepcopy(config)
