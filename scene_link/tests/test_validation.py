"""
Unit tests for validation logic.

Run with:
    pytest tests/test_validation.py -v
"""

import unittest
from .. import constants, validation


class TestMetadataValidation(unittest.TestCase):
    """Test cases for validate_metadata"""
    
    def test_valid_general_asset(self):
        """Test validation of valid general asset"""
        result = validation.validate_metadata("GENERAL", None, None)
        self.assertTrue(result.is_valid)
        self.assertEqual(len(result.errors), 0)
    
    def test_invalid_asset_type(self):
        """Test validation with invalid asset type"""
        result = validation.validate_metadata("INVALID_TYPE", None, None)
        self.assertFalse(result.is_valid)
        self.assertTrue(any(e.field == "asset_type" for e in result.errors))
    
    def test_splicing_asset_missing_family(self):
        """Test that splicing assets require family"""
        result = validation.validate_metadata("PLUG", None, "CORE")
        self.assertFalse(result.is_valid)
        self.assertTrue(any(e.field == "family" for e in result.errors))
    
    def test_splicing_asset_missing_role(self):
        """Test that splicing assets require role"""
        result = validation.validate_metadata("SOCKET", "CORP", None)
        self.assertFalse(result.is_valid)
        self.assertTrue(any(e.field == "role" for e in result.errors))
    
    def test_valid_plug_asset(self):
        """Test validation of valid Plug asset"""
        result = validation.validate_metadata("PLUG", "CORP", "CORE")
        self.assertTrue(result.is_valid)
        self.assertEqual(len(result.errors), 0)
    
    def test_valid_socket_asset(self):
        """Test validation of valid Socket asset"""
        result = validation.validate_metadata("SOCKET", "LEGACY", "POWERHV")
        self.assertTrue(result.is_valid)
        self.assertEqual(len(result.errors), 0)
    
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
        path = "/path/to/Assets/_Game/Splicing/Families/Corp/Core/Models/Plug.fbx"
        result = validation.validate_export_path(path, check_exists=False)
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


class TestComprehensiveValidation(unittest.TestCase):
    """Test cases for validate_export_config"""
    
    def test_valid_export_config(self):
        """Test comprehensive validation with valid config"""
        result = validation.validate_export_config(
            "PLUG",
            "CORP",
            "CORE",
            "/path/to/Assets/_Game/Splicing/Families/Corp/Core/Models/Plug.fbx",
            "Plug"
        )
        self.assertTrue(result.is_valid)
    
    def test_invalid_metadata_fails_validation(self):
        """Test that invalid metadata makes config invalid"""
        result = validation.validate_export_config(
            "PLUG",
            None,  # Missing family
            "CORE",
            "/path/to/Assets/_Game/Splicing/Families/Corp/Core/Models/Plug.fbx",
            "Plug"
        )
        self.assertFalse(result.is_valid)
    
    def test_invalid_path_fails_validation(self):
        """Test that invalid path makes config invalid"""
        result = validation.validate_export_config(
            "PLUG",
            "CORP",
            "CORE",
            "/invalid/path",  # Invalid path
            "Plug"
        )
        self.assertFalse(result.is_valid)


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
