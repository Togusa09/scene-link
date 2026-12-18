"""The example projects under ``examples/`` must stay valid configs, with the export folders their guides show."""

from pathlib import Path

import pytest

from scene_link import project_config, project_domain

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
CONFIGS = sorted(EXAMPLES.glob("*/scenelink.config.json"))


def test_there_are_examples():
    assert CONFIGS


@pytest.mark.parametrize("path", CONFIGS, ids=lambda p: p.parent.name)
def test_example_config_is_valid(path):
    config, notes = project_config.read_config_file(str(path))
    assert config["schemaVersion"] == "1.0"
    assert not notes


@pytest.mark.parametrize(
    "asset_type, metadata, expected",
    [
        ("PROP", {"name": "Crate"}, "Assets/Art/Props/Crate/Models"),
        ("VEHICLE", {"faction": "ROVERS", "name": "Rover"}, "Assets/Art/Vehicles/Rovers/Rover/Models"),
        ("VEHICLE", {"name": "Rover"}, None),
    ],
)
def test_hangar_export_folders(asset_type, metadata, expected):
    project_domain.load(str(EXAMPLES / "hangar" / "scenelink.config.json"))
    assert project_domain.resolve_folder(asset_type, None, metadata) == expected
