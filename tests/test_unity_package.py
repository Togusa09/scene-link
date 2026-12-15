"""The Unity package's fixture copies and .meta files are current.

Fix a failure with ``python -m tests.unity_package`` (``build.ps1`` runs it too).
"""

import json

from . import unity_package


def test_fixture_copies_and_meta_files_are_current():
    assert unity_package.problems() == []


def test_meta_guids_are_unique():
    guids = {}
    for meta in unity_package.PACKAGE_DIR.rglob("*.meta"):
        for line in meta.read_text(encoding="utf-8").splitlines():
            if line.startswith("guid: "):
                guid = line[len("guid: "):]
                assert guid not in guids, f"{meta} repeats the GUID of {guids[guid]}"
                guids[guid] = meta


def test_package_name_matches_its_folder():
    manifest = json.loads((unity_package.PACKAGE_DIR / "package.json").read_text(encoding="utf-8"))
    assert manifest["name"] == unity_package.PACKAGE_DIR.name == unity_package.PACKAGE_NAME
