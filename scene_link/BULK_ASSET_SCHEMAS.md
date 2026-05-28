# BULK_ASSET_SCHEMAS Reference

This document defines the expected structure of `BULK_ASSET_SCHEMAS` in [constants.py](constants.py).

## Purpose

`BULK_ASSET_SCHEMAS` is the schema registry used to:
- discover exportable collections during bulk refresh,
- generate bulk export paths,
- infer per-part behavior (for example section requirements and child export strategy),
- expose role values for UI and path display in connector workflows.

## Top-Level Shape

`BULK_ASSET_SCHEMAS` is a dictionary keyed by asset type.

```python
BULK_ASSET_SCHEMAS = {
    "<ASSET_TYPE>": {
        "required_metadata": ["..."],
        "conditional_metadata": {"<field>": "<expression>"},    # optional
        "role_values": {"<ROLE_KEY>": "<Role Label>"},          # optional
        "part_kinds": {
            "<PART_KIND>": {
                "collection_path": "A/B/C",
                "path_template": "Assets/.../{placeholder}/...",
                "path_template_corp": "Assets/.../{placeholder}/...",  # optional
                "requires_section": True | False,                        # optional
                "export_children": True | False,                         # optional
            }
        }
    }
}
```

## Asset Type Entry Fields

- `required_metadata: list[str]`
  - Metadata fields required for this asset type.
  - Used as documentation/data contract today; callers still perform field checks explicitly.

- `conditional_metadata: dict[str, str]` (optional)
  - Conditional metadata requirements (for example `{"standard": "faction == CORP"}`).
  - Treated as config metadata today; not interpreted as an executable rule engine.

- `role_values: dict[str, str]` (optional)
  - Role key-to-label mapping for role-driven asset types.
  - If omitted, consumers currently fall back to `constants.ROLES`.

- `part_kinds: dict[str, PartKindEntry]`
  - Per-part export behavior and path templates.

## Part Kind Entry Fields

- `collection_path: str`
  - Slash-separated collection path (for example `90_Export/EXP_Plug`).
  - Used for bulk list discovery and target resolution.

- `path_template: str`
  - Base path template under Unity project root.
  - Supports placeholders resolved via metadata (for example `{faction}`, `{name}`, `{role}`, `{standard}`, `{section}`).

- `path_template_corp: str` (optional)
  - Alternate path template used for CORP + standard workflows.

- `requires_section: bool` (optional, default false)
  - Indicates a section token is required for this part kind.

- `export_children: bool` (optional, default false)
  - `True`: each child collection of the resolved `collection_path` becomes a bulk item.
  - `False`: the resolved collection itself becomes the bulk item.

## Placeholder Semantics

The path generator resolves placeholders with:
- `faction`: display value from `constants.FACTIONS` mapping,
- `role`: display value from schema `role_values` if present, else fallback role mapping,
- `standard`: display value from `constants.CORP_STANDARDS`,
- `name`, `section`: direct metadata values.

A generated path is invalid when required placeholders in the selected template are empty.

## Current Consumers

- [bulk_export_panel.py](bulk_export_panel.py)
  - Refresh list (`collection_path`, `requires_section`, `export_children`)
  - Connector role fallback and role label resolution (`role_values`)
- [path_utils.py](path_utils.py)
  - Schema lookups and path generation (`part_kinds`, templates, `role_values`)
- [ui_panel.py](ui_panel.py)
  - Role menu label/value display (`role_values` fallback)
- [validation.py](validation.py)
  - Part-kind section requirement lookup for spacecraft (`requires_section`)
- [asset_type_config_io.py](asset_type_config_io.py)
  - Export/import of full schema blobs

## Extension Checklist

When adding a new bulk asset type:
- Add `<ASSET_TYPE>` entry with `required_metadata` and `part_kinds`.
- Add each part kind with `collection_path` and at least `path_template`.
- Add `role_values` if `{role}` is used by templates and role labels differ from defaults.
- Ensure bulk refresh can resolve `collection_path` in scene hierarchy.
- Add path generation tests for valid/invalid metadata combinations.

When adding a new part kind to an existing type:
- Provide `collection_path` and `path_template`.
- Set `export_children` and `requires_section` explicitly for readability.
- Add at least one test for path generation and one for refresh behavior.

## Known Design Constraints

- This schema is currently stringly typed (plain dictionaries).
- Rule fields like `required_metadata` and `conditional_metadata` are not fully centralized in one validator.
- Some validation flows still use global constants rather than schema-provided values.
