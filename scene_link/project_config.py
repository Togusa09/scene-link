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

``read_config_file`` also accepts the add-on's older ``bulk_asset_schemas.json``
export and migrates it to v1 (``migrate_legacy_bulk_schemas``).
``project_domain`` holds the config the add-on is using.
"""

from __future__ import annotations

import json
import math
import os
import re
from copy import deepcopy
from typing import Any, Callable, Iterable, NamedTuple, Optional

SUPPORTED_SCHEMA_VERSIONS = ("1.0",)
CONFIG_FILENAME = "scenelink.config.json"

# Built-in free-text fields. They can appear in requiredMetadata and path
# templates, but cannot be metadata definitions.
BUILTIN_FIELDS = ("name", "section")

# Placeholders only file-name templates have: {part} is the part kind's label,
# {collection} the export collection's name (or the .blend file's name for
# loose objects). They cannot be metadata definitions either.
FILE_NAME_FIELDS = ("part", "collection")
RESERVED_DEFINITION_KEYS = BUILTIN_FIELDS + FILE_NAME_FIELDS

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

# The built-in part kind every asset type gets (``genericPart``), and its defaults.
GENERIC_PART_KIND = "GENERIC"
DEFAULT_GENERIC_PART: dict = {
    "enabled": True,
    "label": "Generic",
    "collectionPath": "90_Export/EXP_Generic",
    "folder": "Assets/Models/Generic",
}

DEFAULT_EXPORT: dict = {"metadataSidecar": False}

# Placeholders of scene templates: {name} everywhere, the others with forEach.
TEMPLATE_FIELDS = ("name",)
TEMPLATE_ITEM_FIELDS = ("index", "item")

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
    "template_inputs",
    "show_bulk_scaffolding",
    "export_path",
    "limit_visible",
    "plugin_version",
)
# Keys added after the space1_ -> scenelink_ rename have no legacy spelling.
ADDON_KEYS_WITHOUT_LEGACY = frozenset({"show_bulk_scaffolding", "template_inputs"})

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
# Letters, digits, '_' and '-', {placeholder}s, and [optional] groups that hold
# at least one placeholder. Groups don't nest.
_FILE_NAME_TEMPLATE = (
    r"^(?:[A-Za-z0-9_-]|\{[a-z][a-z0-9_]*\}"
    r"|\[(?:[A-Za-z0-9_-]|\{[a-z][a-z0-9_]*\})*\{[a-z][a-z0-9_]*\}(?:[A-Za-z0-9_-]|\{[a-z][a-z0-9_]*\})*\])+$"
)
_PLAIN_PATH = (
    r"^(?![/.])(?![A-Za-z]:)(?!.*//)(?!.*/$)(?!(?:.*/)?\.\.(?:/|$))[^{}\\]+$"
)
_NAME_TOKEN = r"^[A-Za-z0-9_-]+$"
_TEMPLATE_NAME = r"^(?:[^/{}]|\{[a-z][a-z0-9_]*\})+$"
_TEMPLATE_PATH = (
    r"^(?:[^/{}]|\{[a-z][a-z0-9_]*\})+(?:/(?:[^/{}]|\{[a-z][a-z0-9_]*\})+)*$"
)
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
    data = _parse_json(text, source)
    errors = validate_config(data)
    if errors:
        raise ConfigValidationError(errors, source)
    return data


def read_config_file(filepath: str) -> tuple[dict, list[str]]:
    """Load a config file, migrating the pre-v1 format. Returns ``(config, notes)``.

    A file in the older ``bulk_asset_schemas.json`` format (the add-on's old
    "Export Config" output) is converted with ``migrate_legacy_bulk_schemas``
    and then validated as v1; ``notes`` then says so. Raises
    ``ConfigValidationError`` like ``load_config``.
    """
    try:
        with open(filepath, "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError as exc:
        raise ConfigValidationError([ConfigError("$", f"cannot read file: {exc.strerror or exc}")], filepath) from exc
    data = _parse_json(text, filepath)
    if not is_legacy_bulk_schemas(data):
        errors = validate_config(data)
        if errors:
            raise ConfigValidationError(errors, filepath)
        return data, []

    config, errors = migrate_legacy_bulk_schemas(data)
    if errors:
        raise ConfigValidationError(errors, filepath)
    errors = validate_config(config)
    if errors:
        raise ConfigValidationError(errors, filepath)
    note = (
        "Migrated from the pre-v1 bulk_asset_schemas.json format. It held only bulk part kinds: "
        "add single-export asset types, aliases and legacyPrefixes, then save it as "
        f"{CONFIG_FILENAME}."
    )
    return config, [note]


def find_config_file(start_dir: str) -> Optional[str]:
    """Search ``start_dir`` and its parents for ``scenelink.config.json``."""
    if not start_dir:
        return None
    current = os.path.abspath(start_dir)
    while True:
        candidate = os.path.join(current, CONFIG_FILENAME)
        if os.path.isfile(candidate):
            return candidate
        parent = os.path.dirname(current)
        if parent == current:
            return None
        current = parent


def write_config_file(config: dict, filepath: str) -> None:
    """Write ``config`` as JSON. Key order is kept: it is the UI's menu order.

    Refuses (``ConfigValidationError``) to write a config that is not valid.
    """
    errors = validate_config(config)
    if errors:
        raise ConfigValidationError(errors, filepath)
    text = json.dumps(config, indent=2, ensure_ascii=False) + "\n"
    with open(filepath, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def _parse_json(text: str, source: str) -> Any:
    try:
        return json.loads(text, object_pairs_hook=_reject_duplicate_keys)
    except _DuplicateKeyError as exc:
        raise ConfigValidationError([ConfigError("$", str(exc))], source) from None
    except json.JSONDecodeError as exc:
        message = f"invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}"
        raise ConfigValidationError([ConfigError("$", message)], source) from None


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


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _number(minimum: Optional[float] = None, maximum: Optional[float] = None, integer: bool = False) -> Checker:
    def check(value: Any, path: str, errors: list) -> None:
        if not _is_number(value) or not math.isfinite(value):
            errors.append(ConfigError(path, f"must be a number, not {_type_name(value)}"))
        elif integer and value != int(value):  # 4.0 is an integer in JSON Schema too
            errors.append(ConfigError(path, "must be a whole number"))
        elif minimum is not None and value < minimum:
            errors.append(ConfigError(path, f"must be at least {minimum}"))
        elif maximum is not None and value > maximum:
            errors.append(ConfigError(path, f"must be at most {maximum}"))

    return check


def _array(items: Checker, unique: bool = False, length: Optional[int] = None) -> Checker:
    def check(value: Any, path: str, errors: list) -> None:
        if not isinstance(value, list):
            errors.append(ConfigError(path, f"must be an array, not {_type_name(value)}"))
            return
        if length is not None and len(value) != length:
            errors.append(ConfigError(path, f"must have {length} items"))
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
_DEFINITION_KEY_CHECK = _string(_FIELD_KEY, exclude=RESERVED_DEFINITION_KEYS)
_FIELD_KEY_CHECK = _string(_FIELD_KEY)
_PROPERTY_PREFIX_CHECK = _string(_PROPERTY_PREFIX)
_NAME_PREFIX_CHECK = _string(_NAME_PREFIX)
_NAME_PREFIX_LIST = _array(_NAME_PREFIX_CHECK, unique=True)
_NAME_SUFFIX_CHECK = _string(_NAME_SUFFIX)
_PATH_TEMPLATE_CHECK = _string(_PATH_TEMPLATE)
_COLLECTION_PATH_CHECK = _string(_COLLECTION_PATH)
_FILE_NAME_TEMPLATE_CHECK = _string(_FILE_NAME_TEMPLATE)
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

_PLAIN_PATH_CHECK = _string(_PLAIN_PATH)
_NAME_TOKEN_CHECK = _string(_NAME_TOKEN)
_TEMPLATE_NAME_CHECK = _string(_TEMPLATE_NAME)
_TEMPLATE_PATH_CHECK = _string(_TEMPLATE_PATH)
_VECTOR = _array(_number(), length=3)

_PIN_MANIFEST = _object({"definitions": _TEMPLATE_PATH_CHECK, "mirror": _boolean})

_SCENE_TEMPLATE = _object(
    {
        "lists": _object(
            keys=_FIELD_KEY_CHECK,
            values=_object({"label": _LABEL, "default": _array(_LABEL)}, required=("label",)),
        ),
        "options": _object(
            keys=_FIELD_KEY_CHECK,
            values=_object({"label": _LABEL, "default": _boolean}, required=("label",)),
        ),
        "collections": _array(
            _object(
                {
                    "path": _TEMPLATE_PATH_CHECK,
                    "children": _array(_TEMPLATE_NAME_CHECK),
                    "forEach": _FIELD_KEY_CHECK,
                    "option": _FIELD_KEY_CHECK,
                },
                required=("path",),
            )
        ),
        "objects": _array(
            _object(
                {
                    "name": _TEMPLATE_NAME_CHECK,
                    "collection": _TEMPLATE_PATH_CHECK,
                    "type": _enum("EMPTY", "CUBE", "CYLINDER"),
                    "location": _VECTOR,
                    "rotation": _VECTOR,
                    "scale": _VECTOR,
                    "forEach": _FIELD_KEY_CHECK,
                    "offset": _VECTOR,
                    "option": _FIELD_KEY_CHECK,
                },
                required=("name", "collection"),
            )
        ),
        "pins": _object(
            {
                "collections": _array(
                    _object(
                        {"collection": _TEMPLATE_PATH_CHECK, "label": _NAME_TOKEN_CHECK, "mirror": _boolean},
                        required=("collection", "label"),
                    )
                ),
                "defaultCount": _number(1, 64, integer=True),
                "radius": _number(0),
                "axis": _enum("X", "Y", "Z"),
                "type": _NAME_TOKEN_CHECK,
            },
            required=("collections",),
        ),
    }
)

_PART_KIND = _object(
    {
        "label": _LABEL,
        "collectionPath": _COLLECTION_PATH_CHECK,
        "pathTemplate": _PATH_TEMPLATE_CHECK,
        "pathTemplateOverrides": _PATH_TEMPLATE_OVERRIDES,
        "fileNameTemplate": _FILE_NAME_TEMPLATE_CHECK,
        "requiresSection": _boolean,
        "exportChildren": _boolean,
        "includeLooseObjects": _boolean,
        "groupRoot": _boolean,
        "instanceMarkers": _boolean,
        "pinManifest": _PIN_MANIFEST,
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
        "fileNameTemplate": _FILE_NAME_TEMPLATE_CHECK,
        "requiresPartKind": _boolean,
        "partKinds": _object(keys=_VALUE_KEY_CHECK, values=_PART_KIND, min_properties=1),
        "assembly": _object({"enabled": _boolean, "combinedPrefab": _boolean, "modulePrefix": _NAME_PREFIX_CHECK}),
        "sceneTemplate": _SCENE_TEMPLATE,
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
        "genericPart": _object(
            {
                "enabled": _boolean,
                "label": _LABEL,
                "collectionPath": _COLLECTION_PATH_CHECK,
                "folder": _PLAIN_PATH_CHECK,
            }
        ),
        "export": _object({"metadataSidecar": _boolean}),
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

    def check_template(template: str, path: str, fields: set = known_fields) -> None:
        for placeholder in _PLACEHOLDER_RE.findall(template):
            if placeholder not in fields:
                errors.append(ConfigError(path, f"unknown placeholder {{{placeholder}}}"))

    def check_templates(owner: dict, path: str) -> None:
        if "pathTemplate" in owner:
            check_template(owner["pathTemplate"], _child(path, "pathTemplate"))
        for index, override in enumerate(owner.get("pathTemplateOverrides", [])):
            override_path = _child(_child(path, "pathTemplateOverrides"), index)
            check_condition(override["when"], _child(override_path, "when"))
            check_template(override["pathTemplate"], _child(override_path, "pathTemplate"))
        if "fileNameTemplate" in owner:
            check_template(owner["fileNameTemplate"], _child(path, "fileNameTemplate"), known_fields | set(FILE_NAME_FIELDS))

    def check_scene_template(template: dict, path: str) -> None:
        def check_entry(entry: dict, entry_path: str) -> set:
            """Check forEach and option; return the placeholders the entry may use."""
            for key, group in (("forEach", "lists"), ("option", "options")):
                if key in entry and entry[key] not in template.get(group, {}):
                    errors.append(ConfigError(_child(entry_path, key), f"{entry[key]!r} is not in {group}"))
            return set(TEMPLATE_FIELDS) | (set(TEMPLATE_ITEM_FIELDS) if "forEach" in entry else set())

        for index, entry in enumerate(template.get("collections", [])):
            entry_path = _child(_child(path, "collections"), index)
            fields = check_entry(entry, entry_path)
            check_template(entry["path"], _child(entry_path, "path"), fields)
            for child_index, child in enumerate(entry.get("children", [])):
                check_template(child, _child(_child(entry_path, "children"), child_index), fields)
        for index, entry in enumerate(template.get("objects", [])):
            entry_path = _child(_child(path, "objects"), index)
            fields = check_entry(entry, entry_path)
            check_template(entry["name"], _child(entry_path, "name"), fields)
            check_template(entry["collection"], _child(entry_path, "collection"), fields)
        for index, entry in enumerate(template.get("pins", {}).get("collections", [])):
            entry_path = _child(_child(_child(path, "pins"), "collections"), index)
            check_template(entry["collection"], _child(entry_path, "collection"), set(TEMPLATE_FIELDS))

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
            kind_path = _child(_child(type_path, "partKinds"), kind_key)
            check_templates(part_kind, kind_path)
            definitions_path = part_kind.get("pinManifest", {}).get("definitions")
            if definitions_path is not None:
                check_template(definitions_path, _child(_child(kind_path, "pinManifest"), "definitions"), set(TEMPLATE_FIELDS))
        if "sceneTemplate" in asset_type:
            check_scene_template(asset_type["sceneTemplate"], _child(type_path, "sceneTemplate"))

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


def get_generic_part(config: dict) -> dict:
    """Return ``genericPart`` with schema defaults filled in."""
    return {**DEFAULT_GENERIC_PART, **config.get("genericPart", {})}


def get_export_options(config: dict) -> dict:
    """Return ``export`` with schema defaults filled in."""
    return {**DEFAULT_EXPORT, **config.get("export", {})}


def placeholders(template: str) -> list[str]:
    """Return the placeholder names used in a path or file-name template, in order."""
    return _PLACEHOLDER_RE.findall(template)


_FILE_NAME_PART_RE = re.compile(r"\{([a-z][a-z0-9_]*)\}|\[([^\]]*)\]|([^{\[]+)")


def parse_file_name_template(template: str) -> list:
    """Split a valid ``fileNameTemplate`` into parts, in order.

    Each part is ``("text", str)``, ``("field", key)`` or ``("optional", parts)``,
    where an optional group's parts are text and fields.
    """
    parts: list = []
    for match in _FILE_NAME_PART_RE.finditer(template):
        field, group, text = match.groups()
        if field is not None:
            parts.append(("field", field))
        elif group is not None:
            parts.append(("optional", parse_file_name_template(group)))
        else:
            parts.append(("text", text))
    return parts


# ---------------------------------------------------------------------------
# Migration from the pre-v1 bulk_asset_schemas.json format
# ---------------------------------------------------------------------------

_LEGACY_CONDITION_RE = re.compile(r"^\s*([a-z][a-z0-9_]*)\s*==\s*['\"]?([A-Z][A-Z0-9_]*)['\"]?\s*$")


def is_legacy_bulk_schemas(data: Any) -> bool:
    """True for the add-on's older ``BULK_ASSET_SCHEMAS`` export."""
    return (
        isinstance(data, dict)
        and "schemaVersion" not in data
        and ("metadata_definitions" in data or "asset_types" in data)
    )


def migrate_legacy_bulk_schemas(data: dict, project_name: str = "Migrated") -> tuple[dict, list[ConfigError]]:
    """Convert a ``BULK_ASSET_SCHEMAS``-shaped dict to a v1 config.

    That format described bulk export only, so the result has the metadata
    definitions and the asset types with part kinds, and nothing else:

    * ``name`` becomes ``label``; ``tokens`` becomes ``nameTokens``;
      ``prop_key`` sets ``metadata.propertyPrefix`` (all must share one).
    * ``conditional_metadata`` strings such as ``"faction == CORP"`` (joined
      by ``and``) become structured ``when`` conditions.
    * ``path_template_corp`` becomes a ``pathTemplateOverrides`` entry
      ``when {faction: CORP}``: the old exporter used it when the faction was
      CORP and a standard was set, and an override applies only when its
      placeholders are filled.
    * Asset type labels default to the key, title-cased.

    Returns ``(config, errors)``; the config is not validated here.
    """
    errors: list[ConfigError] = []
    config: dict = {"schemaVersion": SUPPORTED_SCHEMA_VERSIONS[-1], "project": {"name": project_name}}

    definitions: dict = {}
    prefixes: set = set()
    for key, legacy in (data.get("metadata_definitions") or {}).items():
        path = _child("$.metadata_definitions", key)
        if not isinstance(legacy, dict):
            errors.append(ConfigError(path, "must be an object"))
            continue
        entry: dict = {"label": legacy.get("name") or legacy.get("label") or _title(key)}
        if legacy.get("description"):
            entry["description"] = legacy["description"]
        entry["values"] = dict(legacy.get("values") or {})
        if legacy.get("aliases"):
            entry["aliases"] = dict(legacy["aliases"])
        if legacy.get("tokens"):
            entry["nameTokens"] = dict(legacy["tokens"])
        prop_key = legacy.get("prop_key")
        if isinstance(prop_key, str) and prop_key.endswith(key) and len(prop_key) > len(key):
            prefixes.add(prop_key[: -len(key)])
        definitions[key] = entry
    if len(prefixes) > 1:
        errors.append(ConfigError("$.metadata_definitions", f"prop_key values use more than one prefix: {sorted(prefixes)}"))
    metadata: dict = {}
    if prefixes and len(prefixes) == 1:
        prefix = prefixes.pop()
        if prefix != DEFAULT_PROPERTY_PREFIX:
            metadata["propertyPrefix"] = prefix
    if definitions:
        metadata["definitions"] = definitions
    if metadata:
        config["metadata"] = metadata

    asset_types: dict = {}
    for type_key, legacy in (data.get("asset_types") or {}).items():
        type_path = _child("$.asset_types", type_key)
        if not isinstance(legacy, dict):
            errors.append(ConfigError(type_path, "must be an object"))
            continue
        entry = {"label": legacy.get("label") or _title(type_key)}
        if legacy.get("required_metadata"):
            entry["requiredMetadata"] = list(legacy["required_metadata"])
        conditional = {}
        for field, rule in (legacy.get("conditional_metadata") or {}).items():
            when = _parse_legacy_condition(rule)
            if when is None:
                errors.append(ConfigError(_child(_child(type_path, "conditional_metadata"), field), f"cannot read condition {rule!r}"))
                continue
            conditional[field] = {"when": when}
        if conditional:
            entry["conditionalMetadata"] = conditional
        kinds = {}
        for kind_key, kind in (legacy.get("part_kinds") or {}).items():
            kind_path = _child(_child(type_path, "part_kinds"), kind_key)
            if not isinstance(kind, dict):
                errors.append(ConfigError(kind_path, "must be an object"))
                continue
            kind_entry: dict = {}
            if kind.get("label"):
                kind_entry["label"] = kind["label"]
            kind_entry["collectionPath"] = kind.get("collection_path", "")
            kind_entry["pathTemplate"] = kind.get("path_template") or kind.get("path_template_corp") or ""
            if kind.get("path_template_corp") and kind.get("path_template"):
                kind_entry["pathTemplateOverrides"] = [
                    {"when": {"faction": "CORP"}, "pathTemplate": kind["path_template_corp"]}
                ]
            if "requires_section" in kind:
                kind_entry["requiresSection"] = bool(kind["requires_section"])
            if "export_children" in kind:
                kind_entry["exportChildren"] = bool(kind["export_children"])
            kinds[kind_key] = kind_entry
        entry["partKinds"] = kinds
        asset_types[type_key] = entry
    config["assetTypes"] = asset_types
    return config, errors


def _parse_legacy_condition(rule: Any) -> Optional[dict]:
    if not isinstance(rule, str) or not rule.strip():
        return None
    when = {}
    for part in re.split(r"\s+and\s+", rule.strip()):
        match = _LEGACY_CONDITION_RE.match(part)
        if not match:
            return None
        when[match.group(1)] = match.group(2)
    return when


def _title(key: str) -> str:
    return str(key).replace("_", " ").title()
