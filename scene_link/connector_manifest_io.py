"""Utilities for exporting splicing connector manifest sidecars.

The exporter treats pin marker empties as the source of truth for pin layout.
Convention:
- Marker object name starts with the config's ``pinMarkerPrefix`` (``Pin_``).
- Optional custom props can override name, type and order: ``pin_name``,
  ``pin_type`` and ``pin_order`` after the config's ``propertyPrefix``, or one
  of its ``legacyPrefixes``.

The module writes a JSON manifest next to the FBX, and can optionally emit a
blueprint-style SVG schematic from the same metadata.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from . import project_domain

_DEFAULT_SVG_SIZE = 512


def _pin_prefix() -> str:
    return project_domain.conventions()["pinMarkerPrefix"]


def _get_pin_prop(obj: Any, suffix: str, default: Any = None) -> Any:
    key = f"pin_{suffix}"
    for prop_key in (project_domain.property_key(key), *project_domain.legacy_property_keys(key)):
        value = _get_custom_prop(obj, prop_key)
        if value is not None:
            return value
    return default


def _get_custom_prop(obj: Any, key: str, default: Any = None) -> Any:
    getter = getattr(obj, "get", None)
    if callable(getter):
        try:
            value = getter(key, default)
            if value is not None:
                return value
        except Exception:
            pass

    try:
        return obj[key]
    except Exception:
        return default


def _iter_source_objects(source_collection: Any = None, source_objects: Optional[Iterable[Any]] = None) -> Iterable[Any]:
    seen = set()

    if source_collection is not None:
        all_objects = getattr(source_collection, "all_objects", None)
        if all_objects is not None:
            for obj in all_objects:
                if obj is None:
                    continue
                key = getattr(obj, "as_pointer", None)
                marker = key() if callable(key) else id(obj)
                if marker in seen:
                    continue
                seen.add(marker)
                yield obj

    if source_objects is not None:
        for obj in source_objects:
            if obj is None:
                continue
            key = getattr(obj, "as_pointer", None)
            marker = key() if callable(key) else id(obj)
            if marker in seen:
                continue
            seen.add(marker)
            yield obj


def _is_pin_marker(obj: Any) -> bool:
    obj_type = str(getattr(obj, "type", "") or "").upper()
    if obj_type != "EMPTY":
        return False

    name = str(getattr(obj, "name", "") or "")
    if name.startswith(_pin_prefix()):
        return True

    return _get_pin_prop(obj, "name") is not None or _get_pin_prop(obj, "type") is not None


def _parse_pin_name(obj: Any) -> str:
    custom_name = _get_pin_prop(obj, "name")
    if custom_name:
        return str(custom_name).strip()

    name = str(getattr(obj, "name", "") or "")
    prefix = _pin_prefix()
    if name.startswith(prefix):
        name = name[len(prefix):]

    if "__" in name:
        name = name.split("__", 1)[0]

    return name.strip() or "Pin"


def _parse_pin_type(obj: Any) -> str:
    custom_type = _get_pin_prop(obj, "type")
    if custom_type:
        return str(custom_type).strip()

    name = str(getattr(obj, "name", "") or "")
    prefix = _pin_prefix()
    if name.startswith(prefix):
        name = name[len(prefix):]

    if "__" in name:
        suffix = name.split("__", 1)[1].strip()
        if suffix:
            return suffix

    return "Power_Low"


def _parse_pin_order(obj: Any) -> int:
    custom_order = _get_pin_prop(obj, "order")
    if custom_order is not None:
        try:
            return int(custom_order)
        except (TypeError, ValueError):
            return 0

    name = str(getattr(obj, "name", "") or "")
    digits = "".join(ch for ch in name if ch.isdigit())
    if digits:
        try:
            return int(digits)
        except ValueError:
            return 0

    return 0


def _marker_position(obj: Any) -> Tuple[float, float, float]:
    matrix_world = getattr(obj, "matrix_world", None)
    if matrix_world is not None:
        translation = getattr(matrix_world, "translation", None)
        if translation is not None:
            return (
                float(getattr(translation, "x", 0.0)),
                float(getattr(translation, "y", 0.0)),
                float(getattr(translation, "z", 0.0)),
            )

    location = getattr(obj, "location", None)
    if location is not None:
        return (
            float(getattr(location, "x", 0.0)),
            float(getattr(location, "y", 0.0)),
            float(getattr(location, "z", 0.0)),
        )

    return (0.0, 0.0, 0.0)


def _normalize_pin_positions(pins: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not pins:
        return []

    xs = [pin["position"][0] for pin in pins]
    ys = [pin["position"][1] for pin in pins]
    min_x = min(xs)
    max_x = max(xs)
    min_y = min(ys)
    max_y = max(ys)
    width = max(max_x - min_x, 1e-6)
    height = max(max_y - min_y, 1e-6)

    normalized = []
    for pin in pins:
        x, y, z = pin["position"]
        if len(pins) == 1:
            normalized_pos = (0.5, 0.5)
        else:
            normalized_pos = ((x - min_x) / width, (y - min_y) / height)

        normalized.append({
            **pin,
            "normalizedPosition": {
                "x": max(0.0, min(1.0, normalized_pos[0])),
                "y": max(0.0, min(1.0, normalized_pos[1])),
            },
        })

    return normalized


def collect_pin_markers(source_collection: Any = None, source_objects: Optional[Iterable[Any]] = None) -> List[Dict[str, Any]]:
    pin_markers: List[Dict[str, Any]] = []

    for obj in _iter_source_objects(source_collection, source_objects):
        if not _is_pin_marker(obj):
            continue

        pin_markers.append({
            "name": _parse_pin_name(obj),
            "type": _parse_pin_type(obj),
            "order": _parse_pin_order(obj),
            "position": _marker_position(obj),
        })

    pin_markers.sort(key=lambda item: (item["order"], item["name"].lower()))
    return _normalize_pin_positions(pin_markers)


def build_manifest(
    *,
    asset_type: str,
    faction: str = "",
    role: str = "",
    standard: str = "",
    connector_id: str,
    head_name: str,
    export_path: str,
    source_collection: Any = None,
    source_objects: Optional[Iterable[Any]] = None,
    mirror_pin_x: bool = False,
) -> Dict[str, Any]:
    pins = collect_pin_markers(source_collection=source_collection, source_objects=source_objects)
    if mirror_pin_x:
        for pin in pins:
            normalized = pin.get("normalizedPosition", {})
            x = float(normalized.get("x", 0.5))
            normalized["x"] = max(0.0, min(1.0, 1.0 - x))
    side = (asset_type or "").strip().title()
    return {
        "SchemaVersion": 1,
        "AssetType": asset_type,
        "ConnectorId": connector_id,
        "HeadName": head_name,
        "SourceSide": side,
        "Faction": faction,
        "Role": role,
        "Standard": standard,
        "ExportPath": export_path.replace("\\", "/"),
        "PinCount": len(pins),
        "Pins": [
            {
                "PinName": pin["name"],
                "ResourceType": pin["type"],
                "NormalizedPosition": {
                    "x": pin["normalizedPosition"]["x"],
                    "y": pin["normalizedPosition"]["y"],
                },
            }
            for pin in pins
        ],
    }


def _svg_escape(value: Any) -> str:
    text = "" if value is None else str(value)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _manifest_to_svg(manifest: Dict[str, Any]) -> str:
    pins = manifest.get("Pins", []) or []
    size = _DEFAULT_SVG_SIZE
    padding = 56
    body = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="{size}" height="{size}" role="img" aria-label="Splicing connector schematic">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<circle cx="{size/2}" cy="{size/2}" r="{size/2 - 24}" fill="none" stroke="#1f1f1f" stroke-width="4"/>',
        f'<circle cx="{size/2}" cy="{size/2}" r="{size/2 - 36}" fill="none" stroke="#1f1f1f" stroke-width="2" opacity="0.85"/>',
        f'<text x="{size/2}" y="34" font-family="Arial, sans-serif" font-size="18" text-anchor="middle" fill="#111">{_svg_escape(manifest.get("HeadName") or manifest.get("ConnectorId") or "Connector")}</text>',
    ]

    if not pins:
        body.append(f'<text x="{size/2}" y="{size/2}" font-family="Arial, sans-serif" font-size="16" text-anchor="middle" fill="#666">No pins defined</text>')
        body.append("</svg>")
        return "\n".join(body)

    for index, pin in enumerate(pins):
        normalized = pin.get("NormalizedPosition", {}) or {}
        x = padding + float(normalized.get("x", 0.5)) * (size - padding * 2)
        y = padding + float(normalized.get("y", 0.5)) * (size - padding * 2)
        pin_name = _svg_escape(pin.get("PinName", f"P{index + 1}"))
        pin_type = _svg_escape(pin.get("ResourceType", "Power_Low"))
        body.append(
            f'<g data-pin-name="{pin_name}" data-pin-type="{pin_type}">'
            f'<title>{pin_name} ({pin_type})</title>'
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="12" fill="#ffffff" stroke="#1f1f1f" stroke-width="3"/>'
            f'<text x="{x:.2f}" y="{y - 18:.2f}" font-family="Arial, sans-serif" font-size="14" text-anchor="middle" fill="#111">{pin_name}</text>'
            f'</g>'
        )

    body.append("</svg>")
    return "\n".join(body)


def write_connector_sidecars(
    *,
    asset_type: str,
    export_path: str,
    faction: str = "",
    role: str = "",
    standard: str = "",
    connector_id: str,
    head_name: str,
    source_collection: Any = None,
    source_objects: Optional[Iterable[Any]] = None,
    mirror_pin_x: bool = False,
) -> Dict[str, Any]:
    manifest = build_manifest(
        asset_type=asset_type,
        faction=faction,
        role=role,
        standard=standard,
        connector_id=connector_id,
        head_name=head_name,
        export_path=export_path,
        source_collection=source_collection,
        source_objects=source_objects,
        mirror_pin_x=mirror_pin_x,
    )

    export_file = Path(export_path)
    manifest_path = export_file.with_suffix(".splicing.json")
    svg_path = export_file.with_suffix(".svg")

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2, sort_keys=True)
        handle.write("\n")

    with svg_path.open("w", encoding="utf-8") as handle:
        handle.write(_manifest_to_svg(manifest))
        handle.write("\n")

    return {
        "manifest_path": str(manifest_path),
        "svg_path": str(svg_path),
        "pin_count": manifest["PinCount"],
    }
