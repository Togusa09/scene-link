"""The active project config, and the domain questions the add-on asks of it.

The add-on reads its domain (asset types, part kinds, metadata values, path
templates, property prefixes) from a project config, ``scenelink.config.json``.
This module holds the config in use and answers questions about it. It never
imports ``bpy``, so it runs in the headless tests.

There are three states:

* a project config was loaded (``source()`` is its path);
* no config was found, so ``DEFAULT_CONFIG`` is used (``is_default()``);
* a config was found but could not be loaded. ``errors()`` lists why, and the
  active domain is empty, so nothing can be exported until the file is fixed.
  An invalid config never falls back to the defaults silently.
"""

from __future__ import annotations

import os
from copy import deepcopy
from typing import Any, Callable, Iterable, Optional

from . import project_config
from .project_config import GENERIC_PART_KIND, ConfigError

# Used when no project config is found. Deliberately generic: one asset type,
# no metadata. Each collection in 90_Export exports to Assets/Models, named
# after the collection, and objects directly in 90_Export export as one file
# named after the .blend file. A project describes its own domain in its
# config file.
DEFAULT_CONFIG: dict = {
    "schemaVersion": "1.0",
    "project": {"name": "Default"},
    "assetTypes": {
        "GENERAL": {
            "label": "General Model",
            "pathTemplate": "Assets/Models",
            "partKinds": {
                "MODEL": {
                    "label": "Model",
                    "collectionPath": "90_Export",
                    "pathTemplate": "Assets/Models",
                    "fileNameTemplate": "{collection}",
                    "exportChildren": True,
                    "includeLooseObjects": True,
                },
            },
        },
    },
}

# The domain while the configured file is unusable: nothing to export to.
_BLOCKED_CONFIG: dict = {
    "schemaVersion": "1.0",
    "project": {"name": "Invalid config"},
    "assetTypes": {},
}

ENV_CONFIG_PATH = "SCENELINK_CONFIG"


class _State:
    def __init__(self) -> None:
        self.config: dict = deepcopy(DEFAULT_CONFIG)
        self.source: str = ""
        self.errors: list[ConfigError] = []
        self.notes: list[str] = []


_state = _State()
_listeners: list[Callable[[], None]] = []


# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------

def active() -> dict:
    """Return the config in use. Treat it as read-only."""
    return _state.config


def source() -> str:
    """Path of the loaded config file, or '' for the default or an error."""
    return _state.source


def errors() -> list[ConfigError]:
    """Why the configured file could not be loaded; empty when it loaded."""
    return list(_state.errors)


def notes() -> list[str]:
    """Non-fatal messages from the last load, e.g. a legacy-format migration."""
    return list(_state.notes)


def is_default() -> bool:
    return not _state.source and not _state.errors


def activate(config: dict, source_path: str = "", notes_: Iterable[str] = ()) -> None:
    """Use ``config`` (already validated) as the project domain."""
    _state.config = config
    _state.source = source_path
    _state.errors = []
    _state.notes = list(notes_)
    _notify()


def use_default() -> None:
    """Use the generic default domain: no project config was found."""
    activate(deepcopy(DEFAULT_CONFIG))


def set_errors(config_errors: Iterable[ConfigError], source_path: str = "") -> None:
    """Record that ``source_path`` is unusable, and block exports until it is fixed."""
    _state.config = deepcopy(_BLOCKED_CONFIG)
    _state.source = ""
    _state.errors = list(config_errors)
    _state.notes = [f"Config file: {source_path}"] if source_path else []
    _notify()


def load(filepath: str) -> dict:
    """Load ``filepath`` and make it the active domain.

    On failure the domain is blocked (see ``set_errors``) and
    ``ConfigValidationError`` is raised.
    """
    try:
        config, load_notes = project_config.read_config_file(filepath)
    except project_config.ConfigValidationError as exc:
        set_errors(exc.errors, filepath)
        raise
    activate(config, os.path.abspath(filepath), load_notes)
    return config


def snapshot() -> tuple:
    """Capture the current state, for ``restore``."""
    return (_state.config, _state.source, list(_state.errors), list(_state.notes))


def restore(saved: tuple) -> None:
    """Return to a state captured by ``snapshot``."""
    _state.config, _state.source, _state.errors, _state.notes = saved[0], saved[1], list(saved[2]), list(saved[3])
    _notify()


def add_listener(callback: Callable[[], None]) -> None:
    """Call ``callback`` whenever the active domain changes."""
    if callback not in _listeners:
        _listeners.append(callback)


def remove_listener(callback: Callable[[], None]) -> None:
    if callback in _listeners:
        _listeners.remove(callback)


def _notify() -> None:
    for callback in list(_listeners):
        try:
            callback()
        except Exception as exc:  # a broken listener must not block loading
            print(f"[SceneLink] config listener failed: {exc}")


# ---------------------------------------------------------------------------
# Finding the config file
# ---------------------------------------------------------------------------

def resolve_config_path(preference_path: str = "", env_path: str = "", blend_path: str = "") -> tuple[str, str]:
    """Decide which config file to use. Returns ``(path, how)``.

    Order: a ``scenelink.config.json`` found by searching up from the .blend
    file's folder, then the add-on preference, then the ``SCENELINK_CONFIG``
    environment variable. The file's own project comes first, so one Blender
    can work on several projects; the preference and the variable are
    fallbacks for .blend files outside any project. ``path`` is '' when none
    applies; an explicit path is returned even if the file is missing, so
    that the error is reported.
    """
    if blend_path:
        found = project_config.find_config_file(os.path.dirname(os.path.abspath(blend_path)))
        if found:
            return found, "auto-detected"
    if preference_path and preference_path.strip():
        return os.path.abspath(preference_path.strip()), "preferences"
    if env_path and env_path.strip():
        return os.path.abspath(env_path.strip()), ENV_CONFIG_PATH
    return "", ""


def engine_root() -> str:
    """The engine project folder from the loaded config, or '' if unknown.

    ``project.engineRoot`` is relative to the config file. Without it, the
    config's own folder is not assumed to be the engine root.
    """
    if not _state.source:
        return ""
    relative = _state.config.get("project", {}).get("engineRoot")
    if not relative:
        return ""
    return os.path.normpath(os.path.join(os.path.dirname(_state.source), relative))


# ---------------------------------------------------------------------------
# Asset types and part kinds
# ---------------------------------------------------------------------------

def asset_types() -> dict:
    """Asset type key -> label, in config order (which is menu order)."""
    return {key: entry["label"] for key, entry in active()["assetTypes"].items()}


def asset_type(key: Optional[str]) -> Optional[dict]:
    if not key:
        return None
    return active()["assetTypes"].get(key)


def config_part_kinds(asset_type_key: Optional[str]) -> dict:
    """The part kinds an asset type defines itself, without the built-in Generic one."""
    return (asset_type(asset_type_key) or {}).get("partKinds", {})


def generic_part_kind() -> Optional[dict]:
    """The built-in Generic part kind as a part kind entry, or None when it is off.

    For reusable parts without special rules, such as detail greebles: each
    child collection of its ``collectionPath`` exports under its own name to
    one folder, with no metadata. The config's ``genericPart`` sets it up.
    """
    settings = project_config.get_generic_part(active())
    if not settings["enabled"]:
        return None
    return {
        "label": settings["label"],
        "collectionPath": settings["collectionPath"],
        "pathTemplate": settings["folder"],
        "fileNameTemplate": "{collection}",
        "exportChildren": True,
        "includeLooseObjects": True,
    }


def part_kinds(asset_type_key: Optional[str]) -> dict:
    """Part kind key -> entry for an asset type: its own, then Generic ({} for an unknown type)."""
    if asset_type(asset_type_key) is None:
        return {}
    kinds = dict(config_part_kinds(asset_type_key))
    generic = generic_part_kind()
    if generic is not None:
        kinds.setdefault(GENERIC_PART_KIND, generic)
    return kinds


def is_generic(asset_type_key: Optional[str], part_kind_key: Optional[str]) -> bool:
    """True for the built-in Generic part kind, which needs no metadata."""
    return (
        part_kind_key == GENERIC_PART_KIND
        and asset_type(asset_type_key) is not None
        and GENERIC_PART_KIND not in config_part_kinds(asset_type_key)
        and generic_part_kind() is not None
    )


def part_kind(asset_type_key: Optional[str], part_kind_key: Optional[str]) -> Optional[dict]:
    if not part_kind_key:
        return None
    return part_kinds(asset_type_key).get(part_kind_key)


def part_kind_label(asset_type_key: Optional[str], part_kind_key: Optional[str]) -> str:
    entry = part_kind(asset_type_key, part_kind_key)
    if entry and entry.get("label"):
        return entry["label"]
    return default_label(part_kind_key)


def part_kind_labels(asset_type_key: Optional[str]) -> dict:
    return {key: part_kind_label(asset_type_key, key) for key in part_kinds(asset_type_key)}


def bulk_asset_types() -> list[str]:
    """Asset types with something to export: every one, unless Generic is off and it has no part kinds."""
    return [key for key in active()["assetTypes"] if part_kinds(key)]


def all_part_kinds() -> dict:
    """Every part kind key across asset types -> its first label."""
    result: dict = {}
    for type_key in bulk_asset_types():
        for kind_key in part_kinds(type_key):
            result.setdefault(kind_key, part_kind_label(type_key, kind_key))
    if GENERIC_PART_KIND in result:
        result[GENERIC_PART_KIND] = result.pop(GENERIC_PART_KIND)  # last in menus
    return result


def requires_part_kind(asset_type_key: Optional[str]) -> bool:
    return bool((asset_type(asset_type_key) or {}).get("requiresPartKind", False))


def requires_section(asset_type_key: Optional[str], part_kind_key: Optional[str]) -> bool:
    return bool((part_kind(asset_type_key, part_kind_key) or {}).get("requiresSection", False))


def owner_of_part_kind(key: Optional[str]) -> Optional[str]:
    """The one asset type that has part kind ``key``, or None (none, or several)."""
    if not key:
        return None
    owners = [type_key for type_key in active()["assetTypes"] if key in config_part_kinds(type_key)]
    return owners[0] if len(owners) == 1 else None


def normalize_asset_type(asset_type_key: Optional[str], part_kind_key: Optional[str] = None) -> tuple[str, Optional[str]]:
    """Map a stored asset type onto the config's asset types.

    Older files store a part kind as the asset type (``PLUG`` and ``SOCKET``
    were asset types before they became part kinds of ``SPLICING_CONNECTOR``).
    A key that is not an asset type, but is a part kind of exactly one asset
    type, becomes that asset type with that part kind.
    """
    key = (asset_type_key or "").strip().upper()
    if not key or key in active()["assetTypes"]:
        return key, part_kind_key
    owner = owner_of_part_kind(key)
    if owner:
        return owner, part_kind_key or key
    return key, part_kind_key


def default_label(key: Optional[str]) -> str:
    if not key:
        return ""
    return str(key).replace("_", " ").title().replace(" ", "")


# ---------------------------------------------------------------------------
# Metadata definitions and fields
# ---------------------------------------------------------------------------

def definitions() -> dict:
    return active().get("metadata", {}).get("definitions", {})


def definition(key: Optional[str]) -> Optional[dict]:
    if not key:
        return None
    return definitions().get(key)


def values(field: str) -> dict:
    """Value key -> display name for a metadata definition ({} if unknown)."""
    return dict((definition(field) or {}).get("values", {}))


def name_tokens(field: str) -> dict:
    return dict((definition(field) or {}).get("nameTokens", {}))


def field_label(field: str) -> str:
    entry = definition(field)
    if entry:
        return entry["label"]
    return {"name": "Name", "section": "Section"}.get(field, default_label(field))


def resolve_alias(field: str, value: Any) -> Any:
    """Return the canonical value key for ``value`` (aliases such as NASA -> LEGACY)."""
    if value is None or value == "":
        return value
    aliases = (definition(field) or {}).get("aliases", {})
    token = str(value).strip().upper()
    return aliases.get(token, value)


def display_value(field: str, value: Any) -> str:
    """The display name used in paths and file names. Unknown keys pass through."""
    if value is None or value == "":
        return ""
    value = resolve_alias(field, value)
    return str(values(field).get(value, value))


def required_metadata(asset_type_key: Optional[str]) -> list[str]:
    return list((asset_type(asset_type_key) or {}).get("requiredMetadata", []))


def conditional_metadata(asset_type_key: Optional[str]) -> dict:
    """Field -> ``when`` condition, for fields required only in some cases."""
    rules = (asset_type(asset_type_key) or {}).get("conditionalMetadata", {})
    return {field: dict(rule["when"]) for field, rule in rules.items()}


def condition_met(when: dict, metadata: dict) -> bool:
    """True when every field in ``when`` has the given value in ``metadata``."""
    return all(resolve_alias(field, metadata.get(field)) == expected for field, expected in when.items())


def field_applies(asset_type_key: Optional[str], field: str, metadata: dict) -> bool:
    """True when ``field`` is required for this asset with this metadata."""
    if field in required_metadata(asset_type_key):
        return True
    when = conditional_metadata(asset_type_key).get(field)
    return when is not None and condition_met(when, metadata)


def asset_fields(asset_type_key: Optional[str]) -> list[str]:
    """Every metadata field an asset type uses, in a stable order.

    Required fields, then conditional ones, then any other placeholder in its
    path and file-name templates, then ``name`` when the scene template or a
    pin manifest uses it.
    """
    entry = asset_type(asset_type_key) or {}
    fields: list[str] = []

    def add(field: str) -> None:
        if field not in fields:
            fields.append(field)

    for field in entry.get("requiredMetadata", []):
        add(field)
    for field in entry.get("conditionalMetadata", {}):
        add(field)
    owners = [entry] + list(entry.get("partKinds", {}).values())
    for owner in owners:
        for template in _templates_of(owner):
            for field in project_config.placeholders(template):
                if field != "section" and field not in project_config.FILE_NAME_FIELDS:
                    add(field)
    if scene_template_uses_name(asset_type_key):
        add("name")
    for kind in entry.get("partKinds", {}).values():
        if "{name}" in kind.get("pinManifest", {}).get("definitions", ""):
            add("name")
    return fields


def scene_template(asset_type_key: Optional[str]) -> dict:
    """The asset type's ``sceneTemplate`` ({} without one)."""
    return (asset_type(asset_type_key) or {}).get("sceneTemplate", {})


def scene_template_uses_name(asset_type_key: Optional[str]) -> bool:
    """True when the scene template needs the asset's name: a ``{name}``, or pins, which are named after it."""
    template = scene_template(asset_type_key)
    texts = []
    for entry in template.get("collections", []):
        texts.append(entry["path"])
        texts.extend(entry.get("children", []))
    for entry in template.get("objects", []):
        texts.extend((entry["name"], entry["collection"]))
    return "pins" in template or any("{name}" in text for text in texts)


def metadata_sidecar_enabled() -> bool:
    """True when exports also write ``<file>.scenelink.json``."""
    return bool(project_config.get_export_options(active())["metadataSidecar"])


def _templates_of(owner: dict) -> list[str]:
    templates = [owner["pathTemplate"]] if "pathTemplate" in owner else []
    templates.extend(override["pathTemplate"] for override in owner.get("pathTemplateOverrides", []))
    if owner.get("fileNameTemplate"):
        templates.append(owner["fileNameTemplate"])
    return templates


# ---------------------------------------------------------------------------
# Custom property keys
# ---------------------------------------------------------------------------

def property_prefix() -> str:
    return project_config.get_property_prefix(active())


def legacy_prefixes() -> list[str]:
    return project_config.get_legacy_prefixes(active())


def property_key(key: str) -> str:
    """The custom property name for an add-on key, e.g. ``faction`` -> ``scenelink_faction``."""
    return f"{property_prefix()}{key}"


def legacy_property_keys(key: str) -> list[str]:
    """Older spellings of ``property_key(key)``, read as fallbacks."""
    if key in project_config.ADDON_KEYS_WITHOUT_LEGACY:
        return []
    return [f"{prefix}{key}" for prefix in legacy_prefixes()]


def conventions() -> dict:
    return project_config.get_conventions(active())


# ---------------------------------------------------------------------------
# Export paths
# ---------------------------------------------------------------------------

def path_owner(asset_type_key: Optional[str], part_kind_key: Optional[str], bulk: bool) -> Optional[dict]:
    """The config entry whose path template applies, or None.

    Bulk export uses the part kind's template. A single export uses the asset
    type's template, or the part kind's when the type has none of its own.
    Generic parts always go to their own folder.
    """
    entry = asset_type(asset_type_key)
    if entry is None:
        return None
    kind = part_kind(asset_type_key, part_kind_key)
    if bulk or is_generic(asset_type_key, part_kind_key):
        return kind
    if entry.get("requiresPartKind") and kind is None:
        return None
    if "pathTemplate" in entry:
        return entry
    return kind


def file_name_template(asset_type_key: Optional[str], part_kind_key: Optional[str]) -> Optional[str]:
    """The ``fileNameTemplate`` that applies: the part kind's, else the asset type's, else None."""
    kind = part_kind(asset_type_key, part_kind_key)
    if kind and kind.get("fileNameTemplate"):
        return kind["fileNameTemplate"]
    return (asset_type(asset_type_key) or {}).get("fileNameTemplate") or None


def field_excluded(asset_type_key: Optional[str], field: str, metadata: dict) -> bool:
    """True when ``field`` has a ``conditionalMetadata`` condition that doesn't hold."""
    when = conditional_metadata(asset_type_key).get(field)
    return when is not None and not condition_met(when, metadata)


def fill_template(template: str, metadata: dict) -> Optional[str]:
    """Substitute placeholders with display names; None if any is empty."""
    filled = {}
    for field in project_config.placeholders(template):
        raw = metadata.get(field)
        if raw is None or str(raw).strip() == "":
            return None
        filled[field] = display_value(field, raw) if definition(field) else str(raw).strip()
    return template.format_map(filled)


def resolve_folder(
    asset_type_key: Optional[str],
    part_kind_key: Optional[str],
    metadata: dict,
    *,
    bulk: bool = False,
) -> Optional[str]:
    """The export folder relative to the engine root, or None.

    Overrides are tried in order; one is used when every field in its ``when``
    has the given value and all of its placeholders are filled. Otherwise the
    ``pathTemplate`` is used. None means the metadata is not enough.
    """
    owner = path_owner(asset_type_key, part_kind_key, bulk)
    if owner is None or "pathTemplate" not in owner:
        return None
    for override in owner.get("pathTemplateOverrides", []):
        if condition_met(override["when"], metadata):
            folder = fill_template(override["pathTemplate"], metadata)
            if folder:
                return folder
    return fill_template(owner["pathTemplate"], metadata)
