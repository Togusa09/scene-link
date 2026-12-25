"""Keep the Unity package's copies of the schema and the shared fixtures, and its .meta files, current.

The Unity package's EditMode tests read the config fixtures from
``unity/com.anarks2.scenelink/Tests/Editor/Fixtures/config/``. Those are copies
of ``tests/fixtures/config/``: a package installed from a git URL only gets its
own folder. For the same reason it holds a copy of the JSON Schema, which its
config editor is built from. Unity also ignores files without a ``.meta`` in such a package, so
every file and folder in it needs one, committed.

``python -m tests.unity_package`` copies them and writes any missing
.meta file. ``build.ps1`` runs it; ``tests/test_unity_package.py`` fails when
it would change anything.
"""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "config"
PACKAGE_NAME = "com.anarks2.scenelink"
PACKAGE_DIR = REPO_ROOT / "unity" / PACKAGE_NAME
PACKAGE_FIXTURES = PACKAGE_DIR / "Tests" / "Editor" / "Fixtures" / "config"
SCHEMA = REPO_ROOT / "schema" / "scenelink.config.schema.json"
PACKAGE_SCHEMA = PACKAGE_DIR / "Editor" / "Config" / "Schema" / SCHEMA.name

_IMPORTERS = {
    ".cs": "MonoImporter:\n  externalObjects: {}\n  serializedVersion: 2\n  defaultReferences: []\n  executionOrder: 0\n  icon: {instanceID: 0}\n",
    ".asmdef": "AssemblyDefinitionImporter:\n  externalObjects: {}\n",
    ".json": "TextScriptImporter:\n  externalObjects: {}\n",
    ".md": "TextScriptImporter:\n  externalObjects: {}\n",
}
_DEFAULT_IMPORTER = "DefaultImporter:\n  externalObjects: {}\n"
_TRAILER = "  userData: \n  assetBundleName: \n  assetBundleVariant: \n"


def fixture_names() -> list[str]:
    return sorted(path.name for path in FIXTURES.glob("*.json"))


def meta_guid(relative_path: str) -> str:
    """A stable GUID for a package path, so regenerated .meta files don't change."""
    return hashlib.md5(f"{PACKAGE_NAME}/{relative_path}".encode("utf-8")).hexdigest()


def meta_text(path: Path) -> str:
    relative = path.relative_to(PACKAGE_DIR).as_posix()
    header = f"fileFormatVersion: 2\nguid: {meta_guid(relative)}\n"
    if path.is_dir():
        return header + "folderAsset: yes\n" + _DEFAULT_IMPORTER + _TRAILER
    if path.name == "package.json":
        return header + "PackageManifestImporter:\n  externalObjects: {}\n" + _TRAILER
    return header + _IMPORTERS.get(path.suffix, _DEFAULT_IMPORTER) + _TRAILER


def _package_entries() -> list[Path]:
    """Every file and folder in the package that Unity imports (not .meta, not hidden)."""
    entries = []
    for path in sorted(PACKAGE_DIR.rglob("*")):
        relative = path.relative_to(PACKAGE_DIR)
        if path.suffix == ".meta" or any(part.startswith(".") or part.endswith("~") for part in relative.parts):
            continue
        entries.append(path)
    return entries


def problems() -> list[str]:
    """What ``sync`` would change; empty when everything is current."""
    found = []
    expected = set(fixture_names())
    present = {path.name for path in PACKAGE_FIXTURES.glob("*.json")} if PACKAGE_FIXTURES.is_dir() else set()
    for name in sorted(expected - present):
        found.append(f"fixture copy missing: {name}")
    for name in sorted(present - expected):
        found.append(f"fixture copy has no source: {name}")
    for name in sorted(expected & present):
        if (FIXTURES / name).read_bytes() != (PACKAGE_FIXTURES / name).read_bytes():
            found.append(f"fixture copy differs: {name}")
    if not PACKAGE_SCHEMA.is_file() or SCHEMA.read_bytes() != PACKAGE_SCHEMA.read_bytes():
        found.append("schema copy is missing or differs")
    for path in _package_entries():
        meta = path.with_name(path.name + ".meta")
        if not meta.is_file():
            found.append(f"missing .meta: {path.relative_to(PACKAGE_DIR).as_posix()}")
    for meta in sorted(PACKAGE_DIR.rglob("*.meta")):
        if not meta.with_name(meta.name[: -len(".meta")]).exists():
            found.append(f"orphan .meta: {meta.relative_to(PACKAGE_DIR).as_posix()}")
    return found


def sync() -> list[str]:
    """Copy the fixtures into the package and write missing .meta files. Returns what changed."""
    changes = []
    PACKAGE_FIXTURES.mkdir(parents=True, exist_ok=True)
    expected = set(fixture_names())
    for stale in PACKAGE_FIXTURES.glob("*.json"):
        if stale.name not in expected:
            stale.unlink()
            changes.append(f"removed {stale.name}")
    for name in sorted(expected):
        source, target = FIXTURES / name, PACKAGE_FIXTURES / name
        if not target.is_file() or source.read_bytes() != target.read_bytes():
            shutil.copyfile(source, target)
            changes.append(f"copied {name}")
    PACKAGE_SCHEMA.parent.mkdir(parents=True, exist_ok=True)
    if not PACKAGE_SCHEMA.is_file() or SCHEMA.read_bytes() != PACKAGE_SCHEMA.read_bytes():
        shutil.copyfile(SCHEMA, PACKAGE_SCHEMA)
        changes.append(f"copied {SCHEMA.name}")
    for meta in PACKAGE_DIR.rglob("*.meta"):
        if not meta.with_name(meta.name[: -len(".meta")]).exists():
            meta.unlink()
            changes.append(f"removed {meta.relative_to(PACKAGE_DIR).as_posix()}")
    for path in _package_entries():
        meta = path.with_name(path.name + ".meta")
        if not meta.is_file():
            meta.write_text(meta_text(path), encoding="utf-8", newline="\n")
            changes.append(f"wrote {meta.relative_to(PACKAGE_DIR).as_posix()}")
    return changes


def main() -> None:
    changes = sync()
    for change in changes:
        print(change)
    print(f"Unity package schema, fixtures and .meta files are current ({len(changes)} change(s)).")


if __name__ == "__main__":
    main()
