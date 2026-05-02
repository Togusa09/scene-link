"""
Unit tests for path generation logic.

Run with:
    pytest tests/test_path_generation.py -v

Or in Blender Python console:
    import sys
    sys.path.insert(0, '/path/to/plugin')
    from tests import test_path_generation
    test_path_generation.run_tests()
"""

import unittest
from pathlib import Path
from .. import path_utils, constants


class TestPathGeneration(unittest.TestCase):
    """Test cases for path_utils.generate_export_path"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.unity_root = "/home/user/Space1/Unity-Project"
    
    def test_general_model_export_path(self):
        """Test path generation for general assets"""
        path, is_valid = path_utils.generate_export_path(
            asset_type="GENERAL",
            faction=None,
            role=None,
            unity_project_root=self.unity_root,
            filename="Battery",
        )
        
        self.assertTrue(is_valid)
        self.assertEqual(path, "/home/user/Space1/Unity-Project/Assets/_Game/Models/Battery.fbx")

    def test_spacecraft_export_path(self):
        """Test path generation for spacecraft assets"""
        path, is_valid = path_utils.generate_export_path(
            asset_type="SPACECRAFT",
            faction="ARES",
            name="Example_UtilityShuttle",
            ship_part_kind="HULL",
            unity_project_root=self.unity_root,
            filename="Model_Example_UtilityShuttle_Hull",
        )

        self.assertTrue(is_valid)
        self.assertEqual(
            path,
            "/home/user/Space1/Unity-Project/Assets/_Game/Spacecraft/Factions/Ares/Example_UtilityShuttle/Models/Model_Example_UtilityShuttle_Hull.fbx"
        )

    def test_spacecraft_missing_name_fails(self):
        """Spacecraft path generation should require name"""
        path, is_valid = path_utils.generate_export_path(
            asset_type="SPACECRAFT",
            faction="ARES",
            name=None,
            ship_part_kind="HULL",
            unity_project_root=self.unity_root,
            filename="Model_Test_Hull",
        )

        self.assertFalse(is_valid)
        self.assertEqual(path, "")

    def test_spacecraft_missing_faction_fails(self):
        """Spacecraft path generation should require faction"""
        path, is_valid = path_utils.generate_export_path(
            asset_type="SPACECRAFT",
            faction=None,
            name="Example_UtilityShuttle",
            ship_part_kind="HULL",
            unity_project_root=self.unity_root,
            filename="Model_Test_Hull",
        )

        self.assertFalse(is_valid)
        self.assertEqual(path, "")
    
    def test_plug_asset_export_path(self):
        """Test path generation for Plug splicing assets"""
        path, is_valid = path_utils.generate_export_path(
            asset_type="PLUG",
            faction="CORP",
            role="CORE",
            standard=None,
            unity_project_root=self.unity_root,
            filename="Plug_Corp_SecureLink_Core",
        )
        
        self.assertTrue(is_valid)
        self.assertEqual(
            path,
            "/home/user/Space1/Unity-Project/Assets/_Game/Splicing/Factions/Corp/Core/Models/Plug_Corp_SecureLink_Core.fbx"
        )

    def test_plug_asset_export_path_with_corp_standard(self):
        """Test path generation for Corp Plug assets with selected standard."""
        path, is_valid = path_utils.generate_export_path(
            asset_type="PLUG",
            faction="CORP",
            role="CORE",
            standard="SECURLINK",
            unity_project_root=self.unity_root,
            filename="Plug_Corp_SecureLink_Core",
        )

        self.assertTrue(is_valid)
        self.assertEqual(
            path,
            "/home/user/Space1/Unity-Project/Assets/_Game/Splicing/Factions/Corp/SecureLink/Core/Models/Plug_Corp_SecureLink_Core.fbx"
        )
    
    def test_socket_asset_export_path(self):
        """Test path generation for Socket splicing assets"""
        path, is_valid = path_utils.generate_export_path(
            asset_type="SOCKET",
            faction="ARES",
            role="POWERHV",
            unity_project_root=self.unity_root,
            filename="Socket_Ares_Power",
        )
        
        self.assertTrue(is_valid)
        self.assertIn("Socket_Ares_Power.fbx", path)
        self.assertIn("/Factions/Ares/PowerHV/Models/", path)
    
    def test_control_asset_export_path(self):
        """Test path generation for Control splicing assets"""
        path, is_valid = path_utils.generate_export_path(
            asset_type="CONTROL",
            faction="LEGACY",
            role="DATADIGITAL",
            unity_project_root=self.unity_root,
            filename="Switch_Legacy_Data",
        )
        
        self.assertTrue(is_valid)
        self.assertIn("/Factions/Legacy/DataDigital/Models/", path)
    
    def test_missing_faction_for_splicing_asset(self):
        """Test that splicing assets fail validation without Faction"""
        path, is_valid = path_utils.generate_export_path(
            asset_type="PLUG",
            faction=None,  # Missing faction
            role="CORE",
            unity_project_root=self.unity_root,
            filename="Plug_Test",
        )
        
        self.assertFalse(is_valid)
        self.assertEqual(path, "")
    
    def test_missing_role_for_splicing_asset(self):
        """Test that splicing assets fail validation without Role"""
        path, is_valid = path_utils.generate_export_path(
            asset_type="SOCKET",
            faction="CORP",
            role=None,  # Missing role
            unity_project_root=self.unity_root,
            filename="Socket_Test",
        )
        
        self.assertFalse(is_valid)
        self.assertEqual(path, "")
    
    def test_path_without_filename(self):
        """Test generating folder path without specific filename"""
        path, is_valid = path_utils.generate_export_path(
            asset_type="GENERAL",
            faction=None,
            role=None,
            unity_project_root=self.unity_root,
            filename=None,  # No filename
        )
        
        self.assertTrue(is_valid)
        self.assertTrue(path.endswith("Models/"))
    
    def test_path_with_fbx_extension_stripped(self):
        """Test that .fbx extension is handled gracefully"""
        path, is_valid = path_utils.generate_export_path(
            asset_type="GENERAL",
            faction=None,
            role=None,
            unity_project_root=self.unity_root,
            filename="Battery.fbx",
        )
        
        self.assertTrue(is_valid)
        # Should not have double .fbx extension
        self.assertEqual(path.count(".fbx"), 1)
        self.assertTrue(path.endswith(".fbx"))
    
    def test_windows_path_conversion(self):
        """Test that Windows paths are converted to forward slashes"""
        win_root = "C:\\Users\\Artist\\Space1\\Unity-Project"
        path, is_valid = path_utils.generate_export_path(
            asset_type="GENERAL",
            faction=None,
            role=None,
            unity_project_root=win_root,
            filename="Model",
        )
        
        self.assertTrue(is_valid)
        self.assertNotIn("\\", path)
        self.assertIn("/", path)

    def test_missing_unity_root_fails(self):
        """If unity_project_root is empty, generation should fail for spacecraft exports."""
        # Simulate auto-detect failing by patching find_unity_project_root
        from unittest.mock import patch
        with patch('space1_unity_export.path_utils.find_unity_project_root', return_value=None):
            path, is_valid = path_utils.generate_export_path(
                asset_type="SPACECRAFT",
                faction="ARES",
                name="Example_UtilityShuttle",
                ship_part_kind="HULL",
                unity_project_root=None,  # missing root triggers auto-detect fallback
                filename="Model_Example_UtilityShuttle_Hull",
            )

        self.assertFalse(is_valid)
        self.assertEqual(path, "")


class TestPathValidation(unittest.TestCase):
    """Test cases for path_utils.is_valid_unity_path"""
    
    def test_valid_general_model_path(self):
        """Test validation of general model path"""
        path = "/path/to/Unity-Project/Assets/_Game/Models/Battery.fbx"
        self.assertTrue(path_utils.is_valid_unity_path(path))
    
    def test_valid_splicing_path(self):
        """Test validation of splicing asset path"""
        path = "/path/to/Unity-Project/Assets/_Game/Splicing/Factions/Corp/Core/Models/Plug.fbx"
        self.assertTrue(path_utils.is_valid_unity_path(path))

    def test_valid_spacecraft_path(self):
        """Test validation of spacecraft asset path"""
        path = "/path/to/Unity-Project/Assets/_Game/Spacecraft/Factions/Ares/Example_UtilityShuttle/Models/Model_Example_UtilityShuttle_Hull.fbx"
        self.assertTrue(path_utils.is_valid_unity_path(path))
    
    def test_invalid_missing_assets_folder(self):
        """Test that paths without Assets folder are invalid"""
        path = "/path/to/Unity-Project/Models/Battery.fbx"
        self.assertFalse(path_utils.is_valid_unity_path(path))
    
    def test_invalid_missing_destination(self):
        """Test that paths without Models or Splicing are invalid"""
        path = "/path/to/Unity-Project/Assets/_Game/Battery.fbx"
        self.assertFalse(path_utils.is_valid_unity_path(path))
    
    def test_windows_backslash_path_validation(self):
        """Test that Windows backslash paths are validated correctly"""
        path = "C:\\path\\to\\Assets\\_Game\\Models\\Battery.fbx"
        self.assertTrue(path_utils.is_valid_unity_path(path))


class TestFilenameExtraction(unittest.TestCase):
    """Test cases for path_utils.get_filename_from_blend"""
    
    def test_extract_filename_from_path(self):
        """Test extracting filename from blend file path"""
        path = "/home/artist/Space1/Art-Source/Models-Source/Battery.blend"
        filename = path_utils.get_filename_from_blend(path)
        self.assertEqual(filename, "Battery")
    
    def test_extract_filename_windows_path(self):
        """Test extracting filename from Windows blend file path"""
        path = "C:\\Space1\\Art-Source\\Models\\Battery.blend"
        filename = path_utils.get_filename_from_blend(path)
        self.assertEqual(filename, "Battery")
    
    def test_filename_with_underscores(self):
        """Test extracting filename with underscores"""
        path = "/home/artist/Plug_Corp_SecureLink_Core.blend"
        filename = path_utils.get_filename_from_blend(path)
        self.assertEqual(filename, "Plug_Corp_SecureLink_Core")


def run_tests():
    """Run all tests (for Blender console)"""
    unittest.main(module=__name__, exit=False, verbosity=2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
