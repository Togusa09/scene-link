import unittest

from space1_unity_export import fbx_settings


class TestBuildExportSettings(unittest.TestCase):

    def test_filters_unsupported_keys_and_preserves_filepath(self):
        settings, dropped = fbx_settings.build_export_settings(
            {"axis_forward": "-Z", "axis_up": "Y", "custom": 123},
            {"axis_forward", "filepath"},
            "Assets/test.fbx",
            use_selected=True,
        )

        self.assertEqual(settings["axis_forward"], "-Z")
        self.assertEqual(settings["filepath"], "Assets/test.fbx")
        self.assertNotIn("axis_up", settings)
        self.assertNotIn("custom", settings)
        self.assertIn("axis_up", dropped)
        self.assertIn("custom", dropped)

    def test_supported_overrides_are_applied(self):
        settings, dropped = fbx_settings.build_export_settings(
            {"axis_forward": "-Z"},
            {"axis_forward", "use_selected", "use_visible", "filepath"},
            "Assets/test.fbx",
            use_selected=True,
            use_visible=False,
        )

        self.assertTrue(settings["use_selected"])
        self.assertFalse(settings["use_visible"])
        self.assertEqual(dropped, [])

    def test_none_override_is_ignored(self):
        settings, dropped = fbx_settings.build_export_settings(
            {"axis_forward": "-Z"},
            {"axis_forward", "use_selected", "filepath"},
            "Assets/test.fbx",
            use_selected=None,
        )

        self.assertNotIn("use_selected", settings)
        self.assertEqual(dropped, [])


if __name__ == "__main__":
    unittest.main()