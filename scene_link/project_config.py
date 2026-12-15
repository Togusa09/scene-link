"""Load and validate a SceneLink project config (``scenelink.config.json``).

The config format is defined by ``schema/scenelink.config.schema.json`` in the
repository. This module validates against the same rules in plain Python,
because Blender's bundled Python cannot install ``jsonschema``. The test suite
checks that both agree.

Validation runs in two layers:

* structural checks, which mirror the JSON Schema exactly;
* semantic checks, which the schema cannot express (cross-references such as
  an alias pointing at a value that exists). They run only when the
  structure is valid.

Every error carries a JSON path such as ``$.assetTypes.SPACECRAFT.label``.

``to_internal_tables`` converts a valid config into the dict shapes the add-on
uses today (``constants.BULK_ASSET_SCHEMAS`` and related tables), so the
hard-coded tables can later be replaced by loaded ones. Nothing in the add-on
calls this module yet.
"""

from __future__ import annotations

import json
import re
from copy import deepcopy
from typing import Any, Callable, Iterable, NamedTuple, Optional

SUPPORTED_SCHEMA_VERSIONS = ("1.0",)
CONFIG_FILENAME = "scenelink.config.json"

# Built-in free-text fields. They can appear in requiredMetadata and path
# templates, but cannot be metadata definitions.
BUILTIN_FIELDS = ("name", "section")

DEFAULT_PROPERTY_PREFIX = "scenelink_"
DEFAULT_CONVENTIONS: dict = {
    "prefabMarkerPrefix": "Prefab_",
    "pinMarkerPrefix": "Pin_",
    "colliders": {
        "mesh": ["UCX_", "MCDCX_"],
        "box": ["UBX_"],
        "sphere": ["USP_"],
        "capsule": ["UCP_"],
    },
    "textureSuffixes": {
        "albedo": "_Albedo",
        "normal": "_Normal",
        "mask": "_Mask",
    },
    "upAxis": "Z",
}

# Scene-level keys the add-on itself persists. They are add-on vocabulary, not
# project domain: the config only supplies the prefixes put in front of them.
ADDON_PROPERTY_KEYS = (
    "asset_type",
    "name",
    "faction",
    "family",
    "standard",
    "role",
    "ship_name",
    "ship_part_kind",
    "ship_section",
    "template_ship_name",
    "template_deck_count",
    "template_deck_names",
    "template_include_splicing_markers",
    "template_seed_exports",
    "template_create_blockout",
    "template_connector_base_name",
    "template_connector_count",
    "template_connector_pin_count",
    "show_bulk_scaffolding",
    "export_path",
    "limit_visible",
    "plugin_version",
)
# Keys added after the space1_ -> scenelink_ rename have no legacy spelling.
ADDON_KEYS_WITHOUT_LEGACY = frozenset({"show_bulk_scaffolding"})

# Today's constants tables that hold one metadata definition's values.
_VALUE_TABLES = {
    "FACTIONS": "faction",
    "ROLES": "role",
    "CORP_STANDARDS": "standard",
    "COLLISION_DOMAIN_VALUES": "collision_domain",
}

_PLACEHOLDER_RE = re.compile(r"\{([a-z][a-z0-9_]*)\}")

# Patterns: keep in step with the schema's $defs.
_VALUE_KEY = r"^[A-Z][A-Z0-9_]*$"
_FIELD_KEY = r"^[a-z][a-z0-9_]*$"
_PROPERTY_PREFIX = r"^[a-z][a-z0-9]*_$"
_NAME_PREFIX = r"^[A-Za-z][A-Za-z0-9]*_$"
_NAME_SUFFIX = r"^_[A-Za-z0-9_]+$"
_ENGINE = r"^[a-z][a-z0-9_-]*$"
_ENGINE_ROOT = r"^(?![/\\])(?![A-Za-z]:)[^\\]+$"
_PATH_TEMPLATE = (
    r"^(?![/.])(?![A-Za-z]:)(?!.*//)(?!.*/$)(?!(?:.*/)?\.\.(?:/|$))"
    r"(?:[^{}\\]|\{[a-z][a-z0-9_]*\})+$"
)
_COLLECTION_PATH = r"^[^/]+(?:/[^/]+)*$"
_UP_AXES = ("X", "Y", "Z", "-X", "-Y", "-Z")


class ConfigError(NamedTuple):
    """One validation problem, located by a JSON path."""

    path: str
    message: str

    def __str__(self) -> str:
        return f"{self.path}: {self.message}"


class ConfigValidationError(ValueError):
    """Raised by ``load_config`` when a config file is unreadable or invalid."""

    def __init__(self, errors: list[ConfigError], source: str = ""):
        self.errors = list(errors)
        self.source = source
        where = f" in {source}" if source else ""
        lines = "\n".join(f"  {error}" for error in self.errors)
        super().__init__(f"Invalid SceneLink config{where}:\n{lines}")


class ConfigConversionError(ValueError):
    """Raised when a valid config uses something today's internal tables cannot hold."""

    def __init__(self, errors: list[ConfigError]):
        self.errors = list(errors)
        lines = "\n".join(f"  {error}" for error in self.errors)
        super().__init__(f"Config cannot be converted to the current internal tables:\n{lines}")


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

def load_config(filepath: str) -> dict:
    """Read, parse and validate a config file. Returns the config as written.

    Raises ``ConfigValidationError`` listing every problem found. Defaults
    are not filled in; use ``get_conventions`` and friends to read them.
    """
    try:
        with open(filepath, "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError as exc:
        raise ConfigValidationError([ConfigError("$", f"cannot read file: {exc.strerror or exc}")], filepath) from exc
    return parse_config(text, source=filepath)


def parse_config(text: str, source: str = "") -> dict:
    """Parse and validate config JSON text. See ``load_config``."""
    try:
        data = json.loads(text, object_pairs_hook=_reject_duplicate_keys)
    except _DuplicateKeyError as exc:
        raise ConfigValidationError([ConfigError("$", str(exc))], source) from None
    except json.JSONDecodeError as exc:
        message = f"invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}"
        raise ConfigValidationError([ConfigError("$", message)], source) from None

    errors = validate_config(data)
    if errors:
        raise ConfigValidationError(errors, source)
    return data


class _DuplicateKeyError(ValueError):
    pass


def _reject_duplicate_keys(pairs: list) -> dict:
    result: dict = {}
    for key, value in pairs:
        if key in result:
            raise _DuplicateKeyError(f"duplicate key {key!r}")
        result[key] = value
    return result


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_config(data: Any) -> list[ConfigError]:
    """Return every problem with ``data``; an empty list means it is valid."""
    errors = validate_structure(data)
    if errors:
        return errors
    return validate_semantics(data)


def validate_structure(data: Any) -> list[ConfigError]:
    """Check ``data`` against the rules of the JSON Schema, and nothing more."""
    errors: list[ConfigError] = []
    _CONFIG(data, "$", errors)
    return errors


Checker = Callable[[Any, str, list], None]


def _child(path: str, key: Any) -> str:
    if isinstance(key, int):
        return f"{path}[{key}]"
    if re.match(r"^[A-Za-z_$][A-Za-z0-9_$]*$", key):
        return f"{path}.{key}"
    return f"{path}[{json.dumps(key)}]"


def _type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _string(pattern: Optional[str] = None, min_length: int = 0, exclude: Iterable[str] = ()) -> Checker:
    regex = re.compile(pattern) if pattern else None
    excluded = tuple(exclude)

    def check(value: Any, path: str, errors: list) -> None:
        if not isinstance(value, str):
            errors.append(ConfigError(path, f"must be a string, not {_type_name(value)}"))
            return
        if len(value) < min_length:
            errors.append(ConfigError(path, "must not be empty"))
        elif regex and not regex.search(value):
            errors.append(ConfigError(path, f"{value!r} does not match {pattern}"))
        if value in excluded:
            errors.append(ConfigError(path, f"{value!r} is reserved"))

    return check


def _enum(*allowed: Any) -> Checker:
    def check(value: Any, path: str, errors: list) -> None:
        # JSON Schema enum compares by type as well as value (True != 1).
        if not any(type(value) is type(item) and value == item for item in allowed):
            choices = ", ".join(json.dumps(item) for item in allowed)
            errors.append(ConfigError(path, f"must be one of {choices}"))

    return check


def _boolean(value: Any, path: str, errors: list) -> None:
    if not isinstance(value, bool):
        errors.append(ConfigError(path, f"must be a boolean, not {_type_name(value)}"))


def _array(items: Checker, unique: bool = False) -> Checker:
    def check(value: Any, path: str, errors: list) -> None:
        if not isinstance(value, list):
            errors.append(ConfigError(path, f"must be an array, not {_type_name(value)}"))
            return
        seen: list = []
        for index, item in enumerate(value):
            items(item, _child(path, index), errors)
            if unique:
                if any(_json_equal(item, other) for other in seen):
                    errors.append(ConfigError(_child(path, index), "duplicates an earlier item"))
                seen.append(item)

    return check


def _json_equal(a: Any, b: Any) -> bool:
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def _object(
    properties: Optional[dict] = None,
    required: Iterable[str] = (),
    *,
    keys: Optional[Checker] = None,
    values: Optional[Checker] = None,
    min_properties: int = 0,
    any_of_required: Iterable[Iterable[str]] = (),
) -> Checker:
    """An object with fixed ``properties``, or a map checked by ``keys``/``values``.

    Keys not in ``properties`` are rejected unless ``values`` is given.
    """
    fixed = properties or {}
    required = tuple(required)
    any_of = tuple(tuple(group) for group in any_of_required)

    def check(value: Any, path: str, errors: list) -> None:
        if not isinstance(value, dict):
            errors.append(ConfigError(path, f"must be an object, not {_type_name(value)}"))
            return
        if len(value) < min_properties:
            errors.append(ConfigError(path, f"must have at least {min_properties} entr{'y' if min_properties == 1 else 'ies'}"))
        for name in required:
            if name not in value:
                errors.append(ConfigError(_child(path, name), "is required"))
        if any_of and not any(all(name in value for name in group) for group in any_of):
            options = " or ".join("/".join(group) for group in any_of)
            errors.append(ConfigError(path, f"must have {options}"))
        for key, item in value.items():
            item_path = _child(path, key)
            if key in fixed:
                fixed[key](item, item_path, errors)
            elif values is not None:
                if keys is not None:
                    key_errors: list = []
                    keys(key, item_path, key_errors)
                    errors.extend(ConfigError(e.path, f"key {e.message}") for e in key_errors)
                values(item, item_path, errors)
            else:
                errors.append(ConfigError(item_path, "is not an allowed key"))

    return check


# -- schema mirror: one Python checker per schema $def ----------------------

_LABEL = _string(min_length=1)
_VALUE_KEY_CHECK = _string(_VALUE_KEY)
_DEFINITION_KEY_CHECK = _string(_FIELD_KEY, exclude=BUILTIN_FIELDS)
_FIELD_KEY_CHECK = _string(_FIELD_KEY)
_PROPERTY_PREFIX_CHECK = _string(_PROPERTY_PREFIX)
_NAME_PREFIX_CHECK = _string(_NAME_PREFIX)
_NAME_PREFIX_LIST = _array(_NAME_PREFIX_CHECK, unique=True)
_NAME_SUFFIX_CHECK = _string(_NAME_SUFFIX)
_PATH_TEMPLATE_CHECK = _string(_PATH_TEMPLATE)
_COLLECTION_PATH_CHECK = _string(_COLLECTION_PATH)
_DESCRIPTION = _string()

_CONDITION = _object(keys=_DEFINITION_KEY_CHECK, values=_VALUE_KEY_CHECK, min_properties=1)

_PATH_TEMPLATE_OVERRIDES = _array(
    _object({"when": _CONDITION, "pathTemplate": _PATH_TEMPLATE_CHECK}, required=("when", "pathTemplate"))
)

_METADATA_DEFINITION = _object(
    {
        "label": _LABEL,
        "description": _DESCRIPTION,
        "values": _object(keys=_VALUE_KEY_CHECK, values=_LABEL, min_properties=1),
        "aliases": _object(keys=_VALUE_KEY_CHECK, values=_VALUE_KEY_CHECK),
        "nameTokens": _object(keys=_VALUE_KEY_CHECK, values=_NAME_SUFFIX_CHECK),
    },
    required=("label", "values"),
)

_PART_KIND = _object(
    {
        "label": _LABEL,
        "collectionPath": _COLLECTION_PATH_CHECK,
        "pathTemplate": _PATH_TEMPLATE_CHECK,
        "pathTemplateOverrides": _PATH_TEMPLATE_OVERRIDES,
        "requiresSection": _boolean,
        "exportChildren": _boolean,
    },
    required=("collectionPath", "pathTemplate"),
)

_ASSET_TYPE = _object(
    {
        "label": _LABEL,
        "requiredMetadata": _array(_FIELD_KEY_CHECK, unique=True),
        "conditionalMetadata": _object(
            keys=_FIELD_KEY_CHECK,
            values=_object({"when": _CONDITION}, required=("when",)),
        ),
        "pathTemplate": _PATH_TEMPLATE_CHECK,
        "pathTemplateOverrides": _PATH_TEMPLATE_OVERRIDES,
        "requiresPartKind": _boolean,
        "partKinds": _object(keys=_VALUE_KEY_CHECK, values=_PART_KIND, min_properties=1),
        "assembly": _object({"enabled": _boolean, "modulePrefix": _NAME_PREFIX_CHECK}),
    },
    required=("label",),
    any_of_required=(("pathTemplate",), ("partKinds",)),
)

_CUSTOM_PROPERTY = _object({"definition": _DEFINITION_KEY_CHECK, "description": _DESCRIPTION})

_CONFIG = _object(
    {
        "$schema": _string(),
        "schemaVersion": _enum(*SUPPORTED_SCHEMA_VERSIONS),
        "project": _object(
            {
                "name": _LABEL,
                "engine": _string(_ENGINE),
                "engineRoot": _string(_ENGINE_ROOT),
            },
            required=("name",),
        ),
        "metadata": _object(
            {
                "propertyPrefix": _PROPERTY_PREFIX_CHECK,
                "legacyPrefixes": _array(_PROPERTY_PREFIX_CHECK, unique=True),
                "definitions": _object(keys=_DEFINITION_KEY_CHECK, values=_METADATA_DEFINITION),
            }
        ),
        "assetTypes": _object(keys=_VALUE_KEY_CHECK, values=_ASSET_TYPE, min_properties=1),
        "conventions": _object(
            {
                "prefabMarkerPrefix": _NAME_PREFIX_CHECK,
                "pinMarkerPrefix": _NAME_PREFIX_CHECK,
                "colliders": _object(
                    {
                        "mesh": _NAME_PREFIX_LIST,
                        "box": _NAME_PREFIX_LIST,
                        "sphere": _NAME_PREFIX_LIST,
                        "capsule": _NAME_PREFIX_LIST,
                    }
                ),
                "textureSuffixes": _object(
                    {
                        "albedo": _NAME_SUFFIX_CHECK,
                        "normal": _NAME_SUFFIX_CHECK,
                        "mask": _NAME_SUFFIX_CHECK,
                    }
                ),
                "upAxis": _enum(*_UP_AXES),
            }
        ),
        "customProperties": _object(keys=_DEFINITION_KEY_CHECK, values=_CUSTOM_PROPERTY),
    },
    required=("schemaVersion", "project", "assetTypes"),
)


# -- semantic checks ---------------------------------------------------------

def validate_semantics(config: dict) -> list[ConfigError]:
    """Cross-reference checks for a structurally valid config."""
    errors: list[ConfigError] = []
    metadata = config.get("metadata", {})
    definitions: dict = metadata.get("definitions", {})
    known_fields = set(definitions) | set(BUILTIN_FIELDS)

    prefix = metadata.get("propertyPrefix", DEFAULT_PROPERTY_PREFIX)
    for index, legacy in enumerate(metadata.get("legacyPrefixes", [])):
        if legacy == prefix:
            errors.append(ConfigError(f"$.metadata.legacyPrefixes[{index}]", f"{legacy!r} is also the propertyPrefix"))

    for def_key, definition in definitions.items():
        path = _child("$.metadata.definitions", def_key)
        values = definition["values"]
        for alias, target in definition.get("aliases", {}).items():
            alias_path = _child(_child(path, "aliases"), alias)
            if alias in values:
                errors.append(ConfigError(alias_path, f"alias {alias!r} is also a value key"))
            if target not in values:
                errors.append(ConfigError(alias_path, f"refers to unknown value {target!r}"))
        for value_key in definition.get("nameTokens", {}):
            if value_key not in values:
                errors.append(ConfigError(_child(_child(path, "nameTokens"), value_key), f"{value_key!r} is not a value of {def_key!r}"))

    def check_condition(condition: dict, path: str) -> None:
        for field, value_key in condition.items():
            field_path = _child(path, field)
            definition = definitions.get(field)
            if definition is None:
                errors.append(ConfigError(field_path, f"unknown metadata definition {field!r}"))
            elif value_key not in definition["values"]:
                errors.append(ConfigError(field_path, f"{value_key!r} is not a value of {field!r}"))

    def check_template(template: str, path: str) -> None:
        for placeholder in _PLACEHOLDER_RE.findall(template):
            if placeholder not in known_fields:
                errors.append(ConfigError(path, f"unknown placeholder {{{placeholder}}}"))

    def check_templates(owner: dict, path: str) -> None:
        if "pathTemplate" in owner:
            check_template(owner["pathTemplate"], _child(path, "pathTemplate"))
        for index, override in enumerate(owner.get("pathTemplateOverrides", [])):
            override_path = _child(_child(path, "pathTemplateOverrides"), index)
            check_condition(override["when"], _child(override_path, "when"))
            check_template(override["pathTemplate"], _child(override_path, "pathTemplate"))

    for type_key, asset_type in config["assetTypes"].items():
        type_path = _child("$.assetTypes", type_key)
        for index, field in enumerate(asset_type.get("requiredMetadata", [])):
            if field not in known_fields:
                errors.append(ConfigError(_child(_child(type_path, "requiredMetadata"), index), f"unknown metadata field {field!r}"))
        for field, rule in asset_type.get("conditionalMetadata", {}).items():
            rule_path = _child(_child(type_path, "conditionalMetadata"), field)
            if field not in known_fields:
                errors.append(ConfigError(rule_path, f"unknown metadata field {field!r}"))
            check_condition(rule["when"], _child(rule_path, "when"))
        check_templates(asset_type, type_path)
        for kind_key, part_kind in asset_type.get("partKinds", {}).items():
            check_templates(part_kind, _child(_child(type_path, "partKinds"), kind_key))

    for prop_key, prop in config.get("customProperties", {}).items():
        definition = prop.get("definition")
        if definition is not None and definition not in definitions:
            path = _child(_child("$.customProperties", prop_key), "definition")
            errors.append(ConfigError(path, f"unknown metadata definition {definition!r}"))

    return errors


# ---------------------------------------------------------------------------
# Accessors with defaults
# ---------------------------------------------------------------------------

def get_property_prefix(config: dict) -> str:
    return config.get("metadata", {}).get("propertyPrefix", DEFAULT_PROPERTY_PREFIX)


def get_legacy_prefixes(config: dict) -> list[str]:
    return list(config.get("metadata", {}).get("legacyPrefixes", []))


def get_conventions(config: dict) -> dict:
    """Return ``conventions`` with schema defaults filled in."""
    merged = deepcopy(DEFAULT_CONVENTIONS)
    for key, value in config.get("conventions", {}).items():
        if isinstance(value, dict):
            merged[key].update(deepcopy(value))
        else:
            merged[key] = deepcopy(value)
    return merged


# ---------------------------------------------------------------------------
# Conversion to today's internal tables
# ---------------------------------------------------------------------------

def to_internal_tables(config: dict) -> dict:
    """Convert a valid config into the shapes ``constants.py`` holds today.

    Returns a dict keyed by constant name: ``BULK_ASSET_SCHEMAS``,
    ``ASSET_TYPES``, ``SPACECRAFT_PART_KINDS``, ``FACTIONS``,
    ``FACTION_ALIASES``, ``ROLES``, ``CORP_STANDARDS``,
    ``COLLISION_DOMAIN_PROP``, ``COLLISION_DOMAIN_VALUES``, ``CUSTOM_PROPS``,
    ``LEGACY_CUSTOM_PROPS``, plus ``METADATA_ALIASES`` (aliases of every
    definition, which today's tables only hold for factions).

    Raises ``ConfigConversionError`` for valid configs that today's shapes
    cannot represent (see ``_legacy_corp_template``).
    """
    errors: list[ConfigError] = []
    prefix = get_property_prefix(config)
    legacy_prefixes = get_legacy_prefixes(config)
    definitions: dict = config.get("metadata", {}).get("definitions", {})
    asset_types: dict = config["assetTypes"]

    metadata_definitions = {}
    for def_key, definition in definitions.items():
        entry = {
            "name": definition["label"],
            "prop_key": f"{prefix}{def_key}",
            "description": definition.get("description", ""),
            "values": dict(definition["values"]),
        }
        if "nameTokens" in definition:
            entry["tokens"] = dict(definition["nameTokens"])
        metadata_definitions[def_key] = entry

    bulk_asset_types = {}
    for type_key, asset_type in asset_types.items():
        if "partKinds" not in asset_type:
            continue
        type_path = _child("$.assetTypes", type_key)
        entry: dict = {"required_metadata": list(asset_type.get("requiredMetadata", []))}
        if "conditionalMetadata" in asset_type:
            entry["conditional_metadata"] = {
                field: " and ".join(f"{key} == {value}" for key, value in rule["when"].items())
                for field, rule in asset_type["conditionalMetadata"].items()
            }
        part_kinds = {}
        for kind_key, part_kind in asset_type["partKinds"].items():
            kind_path = _child(_child(type_path, "partKinds"), kind_key)
            kind_entry: dict = {}
            if "label" in part_kind:
                kind_entry["label"] = part_kind["label"]
            kind_entry["collection_path"] = part_kind["collectionPath"]
            kind_entry["path_template"] = part_kind["pathTemplate"]
            corp_template = _legacy_corp_template(part_kind, kind_path, errors)
            if corp_template is not None:
                kind_entry["path_template_corp"] = corp_template
            if "requiresSection" in part_kind:
                kind_entry["requires_section"] = part_kind["requiresSection"]
            if "exportChildren" in part_kind:
                kind_entry["export_children"] = part_kind["exportChildren"]
            part_kinds[kind_key] = kind_entry
        entry["part_kinds"] = part_kinds
        bulk_asset_types[type_key] = entry

    if errors:
        raise ConfigConversionError(errors)

    tables: dict = {
        "BULK_ASSET_SCHEMAS": {
            "metadata_definitions": metadata_definitions,
            "asset_types": bulk_asset_types,
        },
        "ASSET_TYPES": {key: asset_type["label"] for key, asset_type in asset_types.items()},
        "SPACECRAFT_PART_KINDS": _part_kind_labels(asset_types.get("SPACECRAFT"), include_other=True),
        "METADATA_ALIASES": {key: dict(d.get("aliases", {})) for key, d in definitions.items()},
        "COLLISION_DOMAIN_PROP": f"{prefix}collision_domain",
        "CUSTOM_PROPS": {key: f"{prefix}{key}" for key in ADDON_PROPERTY_KEYS},
        "LEGACY_CUSTOM_PROPS": (
            {
                key: f"{legacy_prefixes[0]}{key}"
                for key in ADDON_PROPERTY_KEYS
                if key not in ADDON_KEYS_WITHOUT_LEGACY
            }
            if legacy_prefixes
            else {}
        ),
    }
    tables["FACTION_ALIASES"] = dict(tables["METADATA_ALIASES"].get("faction", {}))
    for table_name, def_key in _VALUE_TABLES.items():
        tables[table_name] = dict(definitions.get(def_key, {}).get("values", {}))
    return tables


def _legacy_corp_template(part_kind: dict, path: str, errors: list) -> Optional[str]:
    """Map pathTemplateOverrides onto today's single ``path_template_corp`` slot.

    ``path_utils`` picks ``path_template_corp`` when faction is CORP and a
    standard is set. That is exactly one override with ``when: {faction:
    CORP}`` whose template uses ``{standard}``. Anything else needs the
    config-driven path code planned for S2.
    """
    overrides = part_kind.get("pathTemplateOverrides", [])
    if not overrides:
        return None
    override = overrides[0]
    representable = (
        len(overrides) == 1
        and override["when"] == {"faction": "CORP"}
        and "standard" in _PLACEHOLDER_RE.findall(override["pathTemplate"])
    )
    if not representable:
        errors.append(
            ConfigError(
                _child(path, "pathTemplateOverrides"),
                "only a single override with when {faction: CORP} using {standard} maps to path_template_corp",
            )
        )
        return None
    return override["pathTemplate"]


def _part_kind_labels(asset_type: Optional[dict], include_other: bool) -> dict:
    """Mirror ``path_utils.get_part_kind_values_for_asset_type``."""
    if not asset_type:
        return {}
    labels = {
        key: part_kind.get("label") or _default_display_value(key)
        for key, part_kind in asset_type.get("partKinds", {}).items()
    }
    if include_other and "OTHER" not in labels:
        labels["OTHER"] = "Other"
    return labels


def _default_display_value(key: str) -> str:
    return str(key).replace("_", " ").title().replace(" ", "")


def placeholders(template: str) -> list[str]:
    """Return the placeholder names used in a path template, in order."""
    return _PLACEHOLDER_RE.findall(template)
