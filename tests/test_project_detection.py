"""
Unit tests for Unity project root detection.

Run with:
    pytest tests/test_project_detection.py -v
"""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from scene_link import path_utils


def make_unity_project(root: Path) -> Path:
    (root / "Assets").mkdir(parents=True)
    (root / "Packages").mkdir(parents=True)
    (root / "ProjectSettings").mkdir(parents=True)
    (root / "ProjectSettings" / "ProjectVersion.txt").write_text("", encoding="utf-8")
    return root


class TestUnityProjectDetection(unittest.TestCase):
    """Test cases for find_unity_project_root."""

    def test_detects_from_nested_path_inside_unity_project(self):
        with TemporaryDirectory() as tmp:
            unity_root = make_unity_project(Path(tmp) / "Game")
            nested = unity_root / "Assets" / "Art" / "Models"
            nested.mkdir(parents=True)

            detected = path_utils.find_unity_project_root(str(nested))
            self.assertEqual(Path(detected), unity_root)

    def test_detects_sibling_project_with_any_folder_name(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            unity_root = make_unity_project(tmp_path / "Unity")
            art_source = tmp_path / "Blender" / "Props"
            art_source.mkdir(parents=True)

            detected = path_utils.find_unity_project_root(str(art_source / "Crate.blend"))
            self.assertEqual(Path(detected), unity_root)

    def test_solution_file_alone_is_not_a_unity_project(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / ".git").mkdir()
            not_unity = tmp_path / "Unity-Project"
            not_unity.mkdir()
            (not_unity / "Space1.slnx").write_text("", encoding="utf-8")
            start = tmp_path / "Art-Source"
            start.mkdir()

            self.assertIsNone(path_utils.find_unity_project_root(str(start)))

    def test_several_sibling_projects_are_ambiguous(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            make_unity_project(tmp_path / "GameA")
            make_unity_project(tmp_path / "GameB")
            start = tmp_path / "Art"
            start.mkdir()

            self.assertIsNone(path_utils.find_unity_project_root(str(start)))

    def test_search_stops_at_repository_root(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            make_unity_project(tmp_path / "Unrelated")
            repo = tmp_path / "Repo"
            (repo / ".git").mkdir(parents=True)
            start = repo / "Art"
            start.mkdir()

            self.assertIsNone(path_utils.find_unity_project_root(str(start)))

    def test_search_stops_at_config_folder(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            make_unity_project(tmp_path / "Unrelated")
            project = tmp_path / "Project"
            project.mkdir()
            (project / "scenelink.config.json").write_text("{}", encoding="utf-8")
            start = project / "Blender"
            start.mkdir()

            self.assertIsNone(path_utils.find_unity_project_root(str(start)))

    def test_boundary_folder_children_are_still_searched(self):
        with TemporaryDirectory() as tmp:
            repo = Path(tmp) / "Repo"
            (repo / ".git").mkdir(parents=True)
            unity_root = make_unity_project(repo / "Unity-Project")
            start = repo / "Art-Source" / "Models-Source"
            start.mkdir(parents=True)

            detected = path_utils.find_unity_project_root(str(start))
            self.assertEqual(Path(detected), unity_root)


if __name__ == "__main__":
    unittest.main(verbosity=2)
