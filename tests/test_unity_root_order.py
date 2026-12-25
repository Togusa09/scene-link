"""Which Unity project an export goes to (preferences.get_unity_project_path)."""

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scene_link import preferences, project_config, project_domain


class TestUnityRootOrder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.pref_root = self.root / "PrefUnity"
        self.pref_root.mkdir()
        self.env = patch.dict(os.environ, {preferences.ENV_UNITY_PROJECT_PATH: ""})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def load_config(self, engine_root):
        project = self.root / "Game"
        (project / "Unity").mkdir(parents=True, exist_ok=True)
        config = {"schemaVersion": "1.0", "project": {"name": "Game"}, "assetTypes": {"GENERAL": {"label": "G", "pathTemplate": "Assets"}}}
        if engine_root:
            config["project"]["engineRoot"] = engine_root
        path = project / project_config.CONFIG_FILENAME
        project_config.write_config_file(config, str(path))
        project_domain.load(str(path))
        return project / "Unity"

    def unity_root(self, preference=""):
        prefs = SimpleNamespace(unity_project_path=preference)
        with patch.object(preferences, "_get_addon_preferences", return_value=prefs):
            return preferences.get_unity_project_path(None)

    def test_engine_root_wins_over_preference(self):
        unity = self.load_config("Unity")
        self.assertEqual(Path(self.unity_root(str(self.pref_root))), unity)

    def test_preference_is_used_without_engine_root(self):
        self.load_config(None)
        self.assertEqual(self.unity_root(str(self.pref_root)), str(self.pref_root))

    def test_missing_engine_root_folder_falls_back_to_preference(self):
        self.load_config("NotThere")
        self.assertEqual(self.unity_root(str(self.pref_root)), str(self.pref_root))


class TestReloadAfterSave(unittest.TestCase):
    """Saving a file into a project folder switches to that project's config."""

    def test_changed_only_when_the_resolved_config_differs(self):
        with patch.object(preferences, "get_config_path", return_value=("", "")):
            preferences.reload_project_config()
            self.assertFalse(preferences.config_changed_since_load())
        with patch.object(preferences, "get_config_path", return_value=("C:/Game/scenelink.config.json", "auto-detected")):
            self.assertTrue(preferences.config_changed_since_load())


if __name__ == "__main__":
    unittest.main()
