"""
Unit tests for Unity project root detection.

Run with:
    pytest tests/test_project_detection.py -v
"""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from scene_link import path_utils


class TestUnityProjectDetection(unittest.TestCase):
    """Test cases for find_unity_project_root."""

    def test_detects_from_nested_path_inside_unity_project(self):
        """Detection should work when starting under Unity-Project."""
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            unity_root = tmp_path / "Unity-Project"
            nested = unity_root / "Assets" / "_Game" / "Models"

            nested.mkdir(parents=True)
            (unity_root / "Space1.slnx").write_text("", encoding="utf-8")

            detected = path_utils.find_unity_project_root(str(nested))
            self.assertEqual(Path(detected), unity_root)

    def test_detects_sibling_unity_project_from_art_source(self):
        """Detection should find sibling Unity-Project when starting under Art-Source."""
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            art_source = tmp_path / "Art-Source" / "Models-Source"
            unity_root = tmp_path / "Unity-Project"

            art_source.mkdir(parents=True)
            unity_root.mkdir(parents=True)
            (unity_root / "Unity-Project.slnx").write_text("", encoding="utf-8")

            detected = path_utils.find_unity_project_root(str(art_source))
            self.assertEqual(Path(detected), unity_root)

    def test_detects_with_project_markers_without_slnx(self):
        """Fallback markers should identify Unity root when .slnx is absent."""
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            unity_root = tmp_path / "Unity-Project"
            start = tmp_path / "Art-Source"

            (unity_root / "Assets").mkdir(parents=True)
            (unity_root / "Packages").mkdir(parents=True)
            (unity_root / "ProjectSettings").mkdir(parents=True)
            (unity_root / "ProjectSettings" / "ProjectVersion.txt").write_text("", encoding="utf-8")
            start.mkdir(parents=True)

            detected = path_utils.find_unity_project_root(str(start))
            self.assertEqual(Path(detected), unity_root)


if __name__ == "__main__":
    unittest.main(verbosity=2)
