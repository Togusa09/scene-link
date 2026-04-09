"""Input parsing and sanitization helpers for spacecraft template creation."""

import re
from typing import List, Tuple


INVALID_NAME_PATTERN = re.compile(r"[<>:\"/\\|?*]")
NON_TOKEN_PATTERN = re.compile(r"[^A-Za-z0-9_]+")


def sanitize_ship_name(raw_name: str) -> Tuple[str, str]:
    """Return normalized ship name and optional error message."""
    value = str(raw_name or "").strip()
    if not value:
        return "", "Ship name is required."

    if INVALID_NAME_PATTERN.search(value):
        return "", "Ship name contains invalid characters: <>:\"/\\|?*"

    normalized = NON_TOKEN_PATTERN.sub("_", value).strip("_")
    if not normalized:
        return "", "Ship name did not contain usable characters."

    return normalized, ""


def clamp_deck_count(value: int, min_value: int = 1, max_value: int = 10) -> Tuple[int, bool]:
    """Clamp deck count to safe bounds and indicate whether clamping happened."""
    count = int(value)
    clamped = max(min_value, min(max_value, count))
    return clamped, clamped != count


def normalize_deck_name(raw_name: str, index: int) -> str:
    """Normalize a single deck name token for collection naming."""
    value = str(raw_name or "").strip()
    value = NON_TOKEN_PATTERN.sub("_", value).strip("_")
    if not value:
        value = f"Deck{index:02d}"
    return value


def parse_deck_names(deck_names_csv: str, deck_count: int) -> List[str]:
    """Parse comma-separated deck names into a fixed-size list."""
    parts = [p.strip() for p in str(deck_names_csv or "").split(",") if p.strip()]

    names = []
    for idx in range(deck_count):
        raw = parts[idx] if idx < len(parts) else ""
        names.append(normalize_deck_name(raw, idx + 1))

    return names
