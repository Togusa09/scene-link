"""Helpers for metadata scene custom properties.

These helpers use scenelink-prefixed keys as canonical storage and transparently
fall back to legacy space1-prefixed keys when reading older .blend files.
"""

from __future__ import annotations

from typing import Any

from . import constants


def _canonical_key(prop_key: str) -> str:
    return constants.CUSTOM_PROPS[prop_key]


def _legacy_key(prop_key: str) -> str | None:
    return constants.LEGACY_CUSTOM_PROPS.get(prop_key)


def _normalize_value(prop_key: str, value: Any) -> Any:
    if value is None:
        return value

    if prop_key in {"faction", "family"}:
        token = str(value).strip().upper()
        if token in constants.FACTION_ALIASES:
            return constants.FACTION_ALIASES[token]

    return value


def get(scene: Any, prop_key: str, default: Any = None) -> Any:
    """Get metadata value using canonical key with legacy fallback."""
    canonical = _canonical_key(prop_key)
    if canonical in scene:
        return _normalize_value(prop_key, scene.get(canonical, default))

    legacy = _legacy_key(prop_key)
    if legacy and legacy in scene:
        return _normalize_value(prop_key, scene.get(legacy, default))

    return default


def set(scene: Any, prop_key: str, value: Any, *, mirror_legacy: bool = False) -> None:
    """Set metadata value to canonical key, optionally mirroring to legacy key."""
    canonical = _canonical_key(prop_key)
    scene[canonical] = value

    if mirror_legacy:
        legacy = _legacy_key(prop_key)
        if legacy:
            scene[legacy] = value


def has(scene: Any, prop_key: str) -> bool:
    """Return True if canonical or legacy metadata key exists on the scene."""
    canonical = _canonical_key(prop_key)
    if canonical in scene:
        return True

    legacy = _legacy_key(prop_key)
    return bool(legacy and legacy in scene)


def delete(scene: Any, prop_key: str) -> None:
    """Delete canonical and legacy metadata keys when present."""
    canonical = _canonical_key(prop_key)
    if canonical in scene:
        try:
            del scene[canonical]
        except Exception:
            scene[canonical] = ""

    legacy = _legacy_key(prop_key)
    if legacy and legacy in scene:
        try:
            del scene[legacy]
        except Exception:
            scene[legacy] = ""
