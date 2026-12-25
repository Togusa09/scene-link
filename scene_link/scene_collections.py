"""Finding collections in a scene, and the names behind them.

Blender adds ``.001`` to a name that is already used anywhere in the file, so
lookups compare names without that suffix. No ``bpy`` import: callers pass
collections, and the tests pass fakes.
"""

from __future__ import annotations

import re
from typing import Any, Iterator, Optional

_NUMERIC_SUFFIX_RE = re.compile(r"\.\d{3,}$")


def base_name(name: Optional[str]) -> str:
    """``name`` without Blender's ``.001`` suffix."""
    return _NUMERIC_SUFFIX_RE.sub("", str(name or ""))


def same_name(a: Optional[str], b: Optional[str]) -> bool:
    return base_name(a).lower() == base_name(b).lower()


def split_path(path: Optional[str]) -> list[str]:
    return [segment for segment in str(path or "").split("/") if segment]


def iter_collections(root: Any, visited: Optional[set] = None) -> Iterator[Any]:
    """``root`` and every collection below it, each once."""
    if root is None:
        return
    visited = set() if visited is None else visited
    pointer = root.as_pointer()
    if pointer in visited:
        return
    visited.add(pointer)
    yield root
    for child in root.children:
        yield from iter_collections(child, visited)


def find_collection(root: Any, name: str) -> Any:
    """The collection called ``name`` at or below ``root``: exactly, else ignoring ``.001`` and case."""
    collections = list(iter_collections(root))
    for collection in collections:
        if collection.name == name:
            return collection
    return next((collection for collection in collections if same_name(collection.name, name)), None)


def find_collection_path(root: Any, path: str) -> Any:
    """The collection at a slash-separated path. Its first segment may be anywhere below ``root``."""
    segments = split_path(path)
    if not segments:
        return None
    current = root
    for segment in segments:
        current = find_collection(current, segment)
        if current is None:
            return None
    return current


def ancestry(root: Any, target: Any) -> list:
    """The collections from ``root`` down to ``target``, or [] when it isn't below ``root``."""
    if root is None or target is None:
        return []
    pointer = target.as_pointer()
    stack = [(root, [root])]
    visited = set()
    while stack:
        current, path = stack.pop()
        if current.as_pointer() == pointer:
            return path
        if current.as_pointer() in visited:
            continue
        visited.add(current.as_pointer())
        stack.extend((child, path + [child]) for child in current.children)
    return []
