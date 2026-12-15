"""Helpers for metadata scene custom properties.

Keys are the add-on's own vocabulary (``asset_type``, ``faction``,
``export_path`` ...). The stored property name is the project config's
``metadata.propertyPrefix`` plus the key (``scenelink_faction``); reads fall
back to each of ``metadata.legacyPrefixes`` (``space1_faction``) so older
.blend files keep working.

Reads also normalise values against the config:

* metadata values go through the definition's aliases (``NASA`` -> ``LEGACY``);
* an asset type that is now a part kind of one asset type (``PLUG`` became a
  part kind of ``SPLICING_CONNECTOR``) reads as that asset type, and
  ``ship_part_kind`` then reads as the old asset type when it is empty.
"""

from __future__ import annotations

from typing import Any

from . import project_domain

# Scene keys whose values are metadata definition values.
_DEFINITION_FIELD_FOR_KEY = {"family": "faction"}

_MISSING = object()


def _canonical_key(prop_key: str) -> str:
    return project_domain.property_key(prop_key)


def _legacy_keys(prop_key: str) -> list[str]:
    return project_domain.legacy_property_keys(prop_key)


def _raw_get(scene: Any, prop_key: str) -> Any:
    canonical = _canonical_key(prop_key)
    if canonical in scene:
        return scene.get(canonical)
    for legacy in _legacy_keys(prop_key):
        if legacy in scene:
            return scene.get(legacy)
    return _MISSING


def _normalize_value(prop_key: str, value: Any) -> Any:
    if value is None or value == "":
        return value

    if prop_key == "asset_type":
        asset_type, _ = project_domain.normalize_asset_type(str(value))
        return asset_type

    field = _DEFINITION_FIELD_FOR_KEY.get(prop_key, prop_key)
    if project_domain.definition(field) is not None:
        return project_domain.resolve_alias(field, value)

    return value


def get(scene: Any, prop_key: str, default: Any = None) -> Any:
    """Get metadata value using canonical key with legacy fallback."""
    value = _raw_get(scene, prop_key)

    if prop_key == "ship_part_kind" and (value is _MISSING or not value):
        migrated = legacy_part_kind(scene)
        if migrated:
            return migrated

    if value is _MISSING:
        return default
    return _normalize_value(prop_key, value)


def legacy_part_kind(scene: Any) -> str:
    """The part kind implied by a stored asset type that is now a part kind, or ''."""
    raw = _raw_get(scene, "asset_type")
    if raw is _MISSING or not raw:
        return ""
    stored = str(raw).strip().upper()
    asset_type, part_kind = project_domain.normalize_asset_type(stored)
    if asset_type == stored:
        return ""
    return part_kind or ""


def migrate_scene(scene: Any) -> bool:
    """Rewrite a stored asset type that is now a part kind. Returns True if changed.

    ``asset_type = PLUG`` becomes ``asset_type = SPLICING_CONNECTOR`` with
    ``ship_part_kind = PLUG`` (unless a part kind was already stored).
    """
    part_kind = legacy_part_kind(scene)
    if not part_kind:
        return False
    asset_type = get(scene, "asset_type")
    stored_part_kind = _raw_get(scene, "ship_part_kind")
    set(scene, "asset_type", asset_type)
    if stored_part_kind is _MISSING or not stored_part_kind:
        set(scene, "ship_part_kind", part_kind)
    return True


def set(scene: Any, prop_key: str, value: Any, *, mirror_legacy: bool = False) -> None:
    """Set metadata value to canonical key, optionally mirroring to legacy keys."""
    canonical = _canonical_key(prop_key)
    scene[canonical] = value

    if mirror_legacy:
        for legacy in _legacy_keys(prop_key):
            scene[legacy] = value


def has(scene: Any, prop_key: str) -> bool:
    """Return True if canonical or legacy metadata key exists on the scene."""
    return _raw_get(scene, prop_key) is not _MISSING


def delete(scene: Any, prop_key: str) -> None:
    """Delete canonical and legacy metadata keys when present."""
    for key in [_canonical_key(prop_key), *_legacy_keys(prop_key)]:
        if key in scene:
            try:
                del scene[key]
            except Exception:
                scene[key] = ""
