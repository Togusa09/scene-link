"""
Unit tests for validation logic.

Run with:
    pytest tests/test_validation.py -v
"""

import unittest
from scene_link import validation


class TestMetadataValidation(unittest.TestCase):
    """Test cases for validate_metadata"""
    
    def test_valid_general_asset(self):
        """Test validation of valid general asset"""
        result = validation.validate_metadata("GENERAL", None, None)
        self.assertTrue(result.is_valid)
        self.assertEqual(len(result.errors), 0)

    def test_valid_spacecraft_asset(self):
        """Test validation of valid spacecraft asset"""
        result = validation.validate_metadata(
            "SPACECRAFT",
            faction="ARES",
            name="Example_UtilityShuttle",
            ship_part_kind="HULL",
        )
        self.assertTrue(result.is_valid)

    def test_spacecraft_asset_missing_name(self):
        """Spacecraft assets should require name"""
        result = validation.validate_metadata(
            "SPACECRAFT",
            faction="ARES",
            name=None,
            ship_part_kind="HULL",
        )
        self.assertFalse(result.is_valid)
        self.assertTrue(any(e.field == "name" for e in result.errors))

    def test_spacecraft_missing_faction_is_error(self):
        """Spacecraft assets should require faction"""
        result = validation.validate_metadata(
            "SPACECRAFT",
            faction=None,
            name="Example_UtilityShuttle",
            ship_part_kind="HULL",
        )
        self.assertFalse(result.is_valid)
        self.assertTrue(any(e.field == "faction" for e in result.errors))

    def test_spacecraft_deck_without_section_is_error(self):
        """DECK part kind requires ship_section; omitting it must be a hard error (not warning)."""
        result = validation.validate_metadata(
            "SPACECRAFT",
            faction="ARES",
            name="Example_UtilityShuttle",
            ship_part_kind="DECK",
            ship_section=None,
        )
        self.assertFalse(result.is_valid)
        section_errors = [e for e in result.errors if e.field == "ship_section"]
        self.assertTrue(section_errors, "Expected a ship_section error")
        self.assertTrue(
            all(e.severity == "error" for e in section_errors),
            "ship_section violation must be severity 'error', not 'warning'",
        )

    def test_spacecraft_module_without_section_is_error(self):
        """MODULE part kind requires ship_section; omitting it must be a hard error (not warning)."""
        result = validation.validate_metadata(
            "SPACECRAFT",
            faction="ARES",
            name="Example_UtilityShuttle",
            ship_part_kind="MODULE",
            ship_section=None,
        )
        self.assertFalse(result.is_valid)
        section_errors = [e for e in result.errors if e.field == "ship_section"]
        self.assertTrue(section_errors, "Expected a ship_section error")
        self.assertTrue(
            all(e.severity == "error" for e in section_errors),
            "ship_section violation must be severity 'error', not 'warning'",
        )

    def test_spacecraft_deck_with_section_is_valid(self):
        """DECK with a ship_section provided should be valid."""
        result = validation.validate_metadata(
            "SPACECRAFT",
            faction="ARES",
            name="Example_UtilityShuttle",
            ship_part_kind="DECK",
            ship_section="Bridge",
        )
        self.assertTrue(result.is_valid)

    def test_spacecraft_module_with_section_is_valid(self):
        """MODULE with a ship_section provided should be valid."""
        result = validation.validate_metadata(
            "SPACECRAFT",
            faction="ARES",
            name="Example_UtilityShuttle",
            ship_part_kind="MODULE",
            ship_section="Airlock",
        )
        self.assertTrue(result.is_valid)
    
    def test_invalid_asset_type(self):
        """Test validation with invalid asset type"""
        result = validation.validate_metadata("INVALID_TYPE", None, None)
        self.assertFalse(result.is_valid)
        self.assertTrue(any(e.field == "asset_type" for e in result.errors))
    
    def test_splicing_asset_missing_faction(self):
        """Test that splicing assets require faction"""
        result = validation.validate_metadata("SPLICING_CONNECTOR", ship_part_kind="PLUG", faction=None, role="CORE")
        self.assertFalse(result.is_valid)
        self.assertTrue(any(e.field == "faction" for e in result.errors))
    
    def test_splicing_asset_missing_role(self):
        """Test that splicing assets require role"""
        result = validation.validate_metadata("SPLICING_CONNECTOR", ship_part_kind="SOCKET", faction="CORP", role=None, name="SomePlug")
        self.assertFalse(result.is_valid)
        self.assertTrue(any(e.field == "role" for e in result.errors))
    
    def test_valid_plug_asset(self):
        """Test validation of valid Plug asset"""
        result = validation.validate_metadata(
            "SPLICING_CONNECTOR",
            ship_part_kind="PLUG",
            faction="CORP",
            role="CORE",
            standard="SECURLINK",
            name="MyPlug",
        )
        self.assertTrue(result.is_valid)
        self.assertFalse(any(e.field == "standard" and e.severity == "warning" for e in result.errors))
    
    def test_valid_socket_asset(self):
        """Test validation of valid Socket asset"""
        result = validation.validate_metadata("SPLICING_CONNECTOR", ship_part_kind="SOCKET", faction="LEGACY", role="POWERHV", name="MySocket")
        self.assertTrue(result.is_valid)
        self.assertEqual(len(result.errors), 0)

    def test_corp_asset_requires_standard_from_schema_rule(self):
        """Corp splicing assets require standard when conditional schema rule evaluates true."""
        result = validation.validate_metadata("SPLICING_CONNECTOR", ship_part_kind="PLUG", faction="CORP", role="CORE", name="MyPlug")
        self.assertFalse(result.is_valid)
        self.assertTrue(any(e.field == "standard" and e.severity == "error" for e in result.errors))

    def test_corp_asset_accepts_valid_standard(self):
        """Corp splicing assets should accept known standard keys."""
        result = validation.validate_metadata("SPLICING_CONNECTOR", ship_part_kind="PLUG", faction="CORP", role="CORE", standard="SECURLINK", name="MyPlug")
        self.assertTrue(result.is_valid)
        self.assertFalse(any(e.field == "standard" and e.severity == "error" for e in result.errors))
    
    def test_general_asset_ignores_family_role(self):
        """Test that general assets don't require family/role"""
        result = validation.validate_metadata("GENERAL", None, None)
        self.assertTrue(result.is_valid)


class TestPathValidation(unittest.TestCase):
    """Test cases for validate_export_path"""
    
    def test_valid_general_path(self):
        """Test validation of valid general asset path"""
        path = "/home/user/Space1/Unity-Project/Assets/_Game/Models/Battery.fbx"
        result = validation.validate_export_path(path, check_exists=False)
        self.assertTrue(result.is_valid)
    
    def test_valid_splicing_path(self):
        """Test validation of valid splicing asset path"""
        path = "/path/to/Assets/_Game/Splicing/Factions/Corp/Core/Models/Plug.fbx"
        result = validation.validate_export_path(path, check_exists=False)
        self.assertTrue(result.is_valid)

    def test_valid_spacecraft_path(self):
        """Test validation of valid spacecraft asset path"""
        path = "/path/to/Assets/_Game/Spacecraft/Factions/Ares/Example_UtilityShuttle/Models/Model_Example_UtilityShuttle_Hull.fbx"
        result = validation.validate_export_path(
            path,
            check_exists=False,
            asset_type="SPACECRAFT",
            faction="ARES",
            name="Example_UtilityShuttle",
            ship_part_kind="HULL",
        )
        self.assertTrue(result.is_valid)
    
    def test_path_missing_assets_folder(self):
        """Test that path must contain Assets folder"""
        path = "/path/to/Models/Battery.fbx"
        result = validation.validate_export_path(path, check_exists=False)
        self.assertFalse(result.is_valid)
    
    def test_path_missing_fbx_extension(self):
        """Test that path must have .fbx extension"""
        path = "/path/to/Assets/_Game/Models/Battery"
        result = validation.validate_export_path(path, check_exists=False)
        self.assertFalse(result.is_valid)
    
    def test_empty_path(self):
        """Test with empty path"""
        result = validation.validate_export_path("", check_exists=False)
        self.assertFalse(result.is_valid)

    def test_splicing_filename_standard_warning_when_nonstandard(self):
        """Splicing assets should provide an info hint when filename does not match naming standard."""
        path = "/path/to/Assets/_Game/Splicing/Factions/Corp/Core/Models/Plug.fbx"
        result = validation.validate_export_path(
            path,
            check_exists=False,
            asset_type="SPLICING_CONNECTOR",
            ship_part_kind="PLUG",
            faction="CORP",
            role="CORE",
        )
        self.assertTrue(result.is_valid)
        self.assertTrue(any(e.severity == "info" and e.field == "filename" for e in result.errors))

    def test_splicing_filename_standard_passes(self):
        """Splicing assets should accept canonical naming format."""
        path = "/path/to/Assets/_Game/Splicing/Factions/Corp/Core/Models/Model_Plug_Corp_SecureLink_Core.fbx"
        result = validation.validate_export_path(
            path,
            check_exists=False,
            asset_type="SPLICING_CONNECTOR",
            ship_part_kind="PLUG",
            faction="CORP",
            role="CORE",
        )
        self.assertTrue(result.is_valid)
        self.assertFalse(any(e.severity == "info" and "does not match" in e.message for e in result.errors))


class TestFilenameValidation(unittest.TestCase):
    """Test cases for validate_filename"""
    
    def test_valid_filename(self):
        """Test validation of valid filename"""
        result = validation.validate_filename("Battery")
        self.assertTrue(result.is_valid)
    
    def test_filename_with_underscores(self):
        """Test filename with underscores"""
        result = validation.validate_filename("Plug_Corp_SecureLink_Core")
        self.assertTrue(result.is_valid)
    
    def test_filename_with_invalid_chars(self):
        """Test filename with invalid characters"""
        result = validation.validate_filename("Battery<>:")
        self.assertFalse(result.is_valid)
    
    def test_filename_with_fbx_extension(self):
        """Test filename with .fbx extension (warning)"""
        result = validation.validate_filename("Battery.fbx")
        self.assertTrue(result.is_valid)  # Still valid, but with warning
        self.assertTrue(any(e.severity == "warning" for e in result.errors))
    
    def test_empty_filename(self):
        """Test with empty filename"""
        result = validation.validate_filename("")
        self.assertFalse(result.is_valid)


class TestExpectedFilename(unittest.TestCase):
    """Test expected filename suggestions used by UI copy action"""

    def test_expected_plug_name_uses_selected_faction_role(self):
        expected = validation.get_expected_filename("SPLICING_CONNECTOR", "ARES", "CORE", ship_part_kind="PLUG")
        self.assertEqual(expected, "Model_Plug_Ares_Core")

    def test_expected_socket_name_uses_selected_faction_role(self):
        expected = validation.get_expected_filename("SPLICING_CONNECTOR", "CORP", "POWERHV", "SECURLINK", ship_part_kind="SOCKET")
        self.assertEqual(expected, "Model_Socket_Corp_SecureLink_PowerHV")

    def test_expected_socket_name_omits_standard_when_corp_standard_missing(self):
        expected = validation.get_expected_filename("SPLICING_CONNECTOR", "CORP", "POWERHV", ship_part_kind="SOCKET")
        self.assertEqual(expected, "Model_Socket_Corp_PowerHV")

    def test_expected_spacecraft_hull_name(self):
        expected = validation.get_expected_filename(
            "SPACECRAFT",
            name="Example_UtilityShuttle",
            ship_part_kind="HULL",
        )
        self.assertEqual(expected, "Model_Example_UtilityShuttle_Hull")

    def test_expected_spacecraft_module_name(self):
        expected = validation.get_expected_filename(
            "SPACECRAFT",
            name="Example_UtilityShuttle",
            ship_part_kind="MODULE",
            ship_section="Airlock_Main",
        )
        self.assertEqual(expected, "Model_Example_UtilityShuttle_Module_Airlock_Main")


class TestComprehensiveValidation(unittest.TestCase):
    """Test cases for validate_export_config"""
    
    def test_valid_export_config(self):
        """Test comprehensive validation with valid config"""
        result = validation.validate_export_config(
            "SPLICING_CONNECTOR",
            ship_part_kind="PLUG",
            faction="CORP",
            role="CORE",
            standard="SECURLINK",
            name="MyPlug",
            export_path="/path/to/Assets/_Game/Splicing/Factions/Corp/SecureLink/Core/Models/Plug.fbx",
            filename="Plug",
        )
        self.assertTrue(result.is_valid)
    
    def test_invalid_metadata_fails_validation(self):
        """Test that invalid metadata makes config invalid"""
        result = validation.validate_export_config(
            "SPLICING_CONNECTOR",
            ship_part_kind="PLUG",
            faction=None,  # Missing faction
            role="CORE",
            export_path="/path/to/Assets/_Game/Splicing/Factions/Corp/Core/Models/Plug.fbx",
            filename="Plug",
        )
        self.assertFalse(result.is_valid)
    
    def test_invalid_path_fails_validation(self):
        """Test that invalid path makes config invalid"""
        result = validation.validate_export_config(
            "SPLICING_CONNECTOR",
            ship_part_kind="PLUG",
            faction="CORP",
            role="CORE",
            export_path="/invalid/path",  # Invalid path
            filename="Plug",
        )
        self.assertFalse(result.is_valid)

    def test_legacy_alias_kwargs_are_supported(self):
        """Regression: older callers using family/ship_name should still work."""
        result = validation.validate_export_config(
            "SPACECRAFT",
            family="ARES",
            ship_name="DockingPort_Standard",
            ship_part_kind="MODULE",
            ship_section="Main",
            export_path="/path/to/Assets/_Game/Spacecraft/Ares/Models/Model_Ares_Module_Main.fbx",
            filename="Model_Ares_Module_Main",
        )
        self.assertTrue(result.is_valid)


class TestValidationResult(unittest.TestCase):
    """Test cases for ValidationResult helpers"""
    
    def test_error_messages_all(self):
        """Test getting all error messages"""
        errors = [
            validation.ValidationError("field1", "Message 1", "error"),
            validation.ValidationError("field2", "Message 2", "warning"),
        ]
        result = validation.ValidationResult(False, errors)
        
        messages = result.error_messages()
        self.assertEqual(len(messages), 2)
        self.assertIn("Message 1", messages)
        self.assertIn("Message 2", messages)
    
    def test_error_messages_filtered(self):
        """Test filtering error messages by severity"""
        errors = [
            validation.ValidationError("field1", "Message 1", "error"),
            validation.ValidationError("field2", "Message 2", "warning"),
            validation.ValidationError("field3", "Message 3", "error"),
        ]
        result = validation.ValidationResult(False, errors)
        
        error_messages = result.error_messages("error")
        self.assertEqual(len(error_messages), 2)
    
    def test_to_dict(self):
        """Test converting result to dictionary"""
        errors = [
            validation.ValidationError("field1", "Test message", "error"),
        ]
        result = validation.ValidationResult(False, errors)
        
        result_dict = result.to_dict()
        self.assertFalse(result_dict["is_valid"])
        self.assertEqual(len(result_dict["errors"]), 1)
        self.assertEqual(result_dict["errors"][0]["field"], "field1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
