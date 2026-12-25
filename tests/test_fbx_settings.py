import unittest

from scene_link import constants, fbx_settings


class TestBuildExportSettings(unittest.TestCase):

    def test_filters_unsupported_keys_and_preserves_filepath(self):
        settings, dropped = fbx_settings.build_export_settings(
            {"axis_forward": "-Z", "axis_up": "Y", "custom": 123},
            {"axis_forward", "filepath"},
            "Assets/test.fbx",
            use_selection=True,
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
            {"axis_forward", "use_selection", "use_visible", "filepath"},
            "Assets/test.fbx",
            use_selection=True,
            use_visible=False,
        )

        self.assertTrue(settings["use_selection"])
        self.assertFalse(settings["use_visible"])
        self.assertEqual(dropped, [])

    def test_none_override_is_ignored(self):
        settings, dropped = fbx_settings.build_export_settings(
            {"axis_forward": "-Z"},
            {"axis_forward", "use_selection", "filepath"},
            "Assets/test.fbx",
            use_selection=None,
        )

        self.assertNotIn("use_selection", settings)
        self.assertEqual(dropped, [])

    def test_the_exporters_own_names_are_used(self):
        # Blender's FBX operator has use_selection and use_custom_props. A key it
        # doesn't have is dropped without an error, so a wrong name goes unnoticed.
        self.assertIs(constants.FBX_EXPORT_SETTINGS["use_custom_props"], True)
        self.assertNotIn("use_selected", constants.FBX_EXPORT_SETTINGS)


if __name__ == "__main__":
    unittest.main()
