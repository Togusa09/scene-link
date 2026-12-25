"""Single-edit mutations of config fixtures, shared by the Python tests and the
engine packages.

``mutations(document)`` yields edits as plain JSON (``{"op", "path", ...}``),
so the same list can be written to ``fixtures/config/validation-cases.json``
and replayed by an engine package's validator. ``apply_edit`` applies one.

Ops, with ``path`` a list of keys and indexes from the document root:

* ``remove``: delete the key or item at ``path``.
* ``replace``: set the key or item at ``path`` to ``value``.
* ``add``: add a new key at ``path`` (its last step) with ``value``.
* ``appendCopy``: append a copy of the first item to the array at ``path``.
"""

from __future__ import annotations

import json
import re
from copy import deepcopy
from pathlib import Path
from typing import Any, Iterator

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = REPO_ROOT / "schema" / "scenelink.config.schema.json"
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "config"
VALIDATION_CASES = FIXTURES / "validation-cases.json"
VALIDATION_CASE_BASES = ("minimal.json", "space1.json")

SUBSTITUTES = [
    None, True, 0, 1.5, "", "x", "UPPER_KEY", "lower_key", "Prefix_", "_Suffix",
    "Assets/{faction}/Models", "Assets/../Out", "/abs", "Assets/{bad key}",
    "Z", "1.0", "name", "{item}", 65, [1, 2, 3], [1, 2], [], ["UCX_"], ["UCX_", "UCX_"], {}, {"when": {"faction": "CORP"}},
]

_MAP_KEY = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _fixed_schema_keys(node: Any, found: set) -> set:
    """Collect every property name the schema fixes, so they are not treated as map entries."""
    if isinstance(node, dict):
        found.update(node.get("properties", {}))
        for value in node.values():
            _fixed_schema_keys(value, found)
    elif isinstance(node, list):
        for value in node:
            _fixed_schema_keys(value, found)
    return found


_FIXED_KEYS = frozenset(_fixed_schema_keys(_read_json(SCHEMA_PATH), set()))


def mutations(document: Any) -> Iterator[dict]:
    """Yield one edit (see the module docstring) per schema location and change.

    Entries of one map (e.g. every part kind) share a schema location: only
    the first entry at each location is mutated, to keep the list short.
    """

    def walk(node: Any, path: tuple) -> Iterator[tuple[tuple, dict]]:
        if isinstance(node, dict):
            yield path + ("<add>",), {"op": "add", "path": list(path) + ["zzUnknown"], "value": "x"}
            yield path + ("<add bad>",), {"op": "add", "path": list(path) + ["BAD KEY"], "value": {}}
            for key in list(node):
                yield path + (key, "<remove>"), {"op": "remove", "path": list(path) + [key]}
                for index, substitute in enumerate(SUBSTITUTES):
                    yield path + (key, f"<replace {index}>"), {
                        "op": "replace", "path": list(path) + [key], "value": deepcopy(substitute),
                    }
                yield from walk(node[key], path + (key,))
        elif isinstance(node, list):
            if node:
                yield path + ("<appendCopy>",), {"op": "appendCopy", "path": list(path)}
            for index in range(len(node)):
                for sub_index, substitute in enumerate(SUBSTITUTES):
                    yield path + (index, f"<replace {sub_index}>"), {
                        "op": "replace", "path": list(path) + [index], "value": deepcopy(substitute),
                    }
                yield from walk(node[index], path + (index,))

    seen = set()
    for description, edit in walk(document, ()):
        location = tuple(
            "<item>" if isinstance(step, int)
            else "<entry>" if _MAP_KEY.match(step) and step not in _FIXED_KEYS
            else step
            for step in description
        )
        if location in seen:
            continue
        seen.add(location)
        yield edit


def apply_edit(document: Any, edit: dict) -> Any:
    """Return a copy of ``document`` with ``edit`` applied."""
    result = deepcopy(document)
    op = edit["op"]
    path = edit["path"]
    if op == "appendCopy":
        target = result
        for step in path:
            target = target[step]
        target.append(deepcopy(target[0]))
        return result
    parent = result
    for step in path[:-1]:
        parent = parent[step]
    last = path[-1]
    if op == "remove":
        del parent[last]
    elif op in ("replace", "add"):
        parent[last] = deepcopy(edit["value"])
    else:
        raise ValueError(f"unknown op {op!r}")
    return result


def build_validation_cases() -> dict:
    """The contents of ``validation-cases.json``, from the Python validator."""
    from scene_link import project_config

    cases = []
    for base in VALIDATION_CASE_BASES:
        document = _read_json(FIXTURES / base)
        for edit in mutations(document):
            errors = project_config.validate_config(apply_edit(document, edit))
            cases.append({"base": base, "edit": edit, "errorPaths": [error.path for error in errors]})
    return {
        "description": (
            "Single edits to valid config fixtures, and the JSON paths of the errors the reference "
            "validator (scene_link/project_config.py) reports for each, in order. An empty list means "
            "the edited config is valid. Engine-package validators replay these to agree with it. "
            "Generated by tests/config_mutations.py: run "
            "'python -m tests.config_mutations' from the repository root after changing the schema."
        ),
        "ops": {
            "remove": "delete the key or item at path",
            "replace": "set the key or item at path to value",
            "add": "add a key at path (its last step) with value",
            "appendCopy": "append a copy of the first item to the array at path",
        },
        "cases": cases,
    }


def format_validation_cases(data: dict) -> str:
    """One case per line, so diffs stay readable."""
    lines = ["{"]
    lines.append(f'  "description": {json.dumps(data["description"], ensure_ascii=False)},')
    lines.append(f'  "ops": {json.dumps(data["ops"], ensure_ascii=False)},')
    lines.append('  "cases": [')
    rows = [f"    {json.dumps(case, ensure_ascii=False)}" for case in data["cases"]]
    lines.append(",\n".join(rows))
    lines.append("  ]")
    lines.append("}")
    return "\n".join(lines) + "\n"


def main() -> None:
    text = format_validation_cases(build_validation_cases())
    VALIDATION_CASES.write_text(text, encoding="utf-8", newline="\n")
    print(f"Wrote {VALIDATION_CASES}")


if __name__ == "__main__":
    main()
