"""
Validation utilities for Space1 Blender Export Plugin.
Provides metadata and path validation with detailed error reporting.
"""

from typing import Tuple, List, Dict
from . import constants, path_utils


class ValidationError:
    """Represents a validation error with details"""
    
    def __init__(self, field: str, message: str, severity: str = "error"):
        """
        Initialize validation error
        
        Args:
            field: Name of field that failed validation
            message: Human-readable error message
            severity: "error", "warning", or "info"
        """
        self.field = field
        self.message = message
        self.severity = severity
    
    def __str__(self) -> str:
        """String representation"""
        return f"{self.field}: {self.message}"
    
    def __repr__(self) -> str:
        """Developer representation"""
        return f"ValidationError({self.field!r}, {self.message!r}, {self.severity!r})"


class ValidationResult:
    """Result of a validation check"""
    
    def __init__(self, is_valid: bool, errors: List[ValidationError] = None):
        """
        Initialize validation result
        
        Args:
            is_valid: Whether validation passed
            errors: List of ValidationError objects
        """
        self.is_valid = is_valid
        self.errors = errors or []
    
    def to_dict(self) -> Dict:
        """Convert to dictionary for easy inspection"""
        return {
            "is_valid": self.is_valid,
            "errors": [
                {
                    "field": e.field,
                    "message": e.message,
                    "severity": e.severity,
                }
                for e in self.errors
            ],
        }
    
    def error_messages(self, severity: str = None) -> List[str]:
        """
        Get all error messages, optionally filtered by severity
        
        Args:
            severity: Filter by severity ("error", "warning", "info"), or None for all
        
        Returns:
            List of error message strings
        """
        if severity:
            return [e.message for e in self.errors if e.severity == severity]
        return [e.message for e in self.errors]


def validate_metadata(asset_type: str, family: str = None, role: str = None) -> ValidationResult:
    """
    Validate export metadata completeness
    
    Args:
        asset_type: Asset type key (e.g., "PLUG", "GENERAL")
        family: Family key or None
        role: Role key or None
    
    Returns:
        ValidationResult with any validation errors
    """
    errors = []
    
    # Check asset type is valid
    if not asset_type or asset_type not in constants.ASSET_TYPES:
        errors.append(ValidationError(
            "asset_type",
            f"Invalid asset type: {asset_type}. Must be one of: {', '.join(constants.ASSET_TYPES.keys())}"
        ))
        return ValidationResult(False, errors)
    
    # Check if splicing asset requires family and role
    if asset_type in constants.SPLICING_ASSET_TYPES:
        if not family or family not in constants.FAMILIES:
            errors.append(ValidationError(
                "family",
                f"Family required for {asset_type} assets. Must be one of: {', '.join(constants.FAMILIES.keys())}"
            ))
        
        if not role or role not in constants.ROLES:
            errors.append(ValidationError(
                "role",
                f"Role required for {asset_type} assets. Must be one of: {', '.join(constants.ROLES.keys())}"
            ))
    
    is_valid = len(errors) == 0
    return ValidationResult(is_valid, errors)


def validate_export_path(path: str, check_exists: bool = True) -> ValidationResult:
    """
    Validate an export path
    
    Args:
        path: Path to validate
        check_exists: If True, warn if parent directory doesn't exist
    
    Returns:
        ValidationResult with any validation errors
    """
    import os
    from pathlib import Path
    
    errors = []
    
    # Check path is not empty
    if not path or not path.strip():
        errors.append(ValidationError(
            "export_path",
            "Export path is empty",
        ))
        return ValidationResult(False, errors)
    
    # Check path has valid format
    if not path_utils.is_valid_unity_path(path):
        errors.append(ValidationError(
            "export_path",
            f"Invalid path format. Must contain '/Assets/' and either '/Models/' or '/Splicing/'. Got: {path}",
            severity="error"
        ))
    
    # Check if ends with .fbx
    if not path.lower().endswith('.fbx'):
        errors.append(ValidationError(
            "export_path",
            f"Path must end with .fbx extension. Got: {path}",
            severity="error"
        ))
    
    # Warn if parent directory doesn't exist (will be created during export)
    if check_exists:
        parent_dir = os.path.dirname(path)
        if parent_dir and not os.path.isdir(parent_dir):
            errors.append(ValidationError(
                "export_path",
                f"Parent directory will be created during export: {parent_dir}",
                severity="warning"
            ))
    
    is_valid = len([e for e in errors if e.severity == "error"]) == 0
    return ValidationResult(is_valid, errors)


def validate_filename(filename: str) -> ValidationResult:
    """
    Validate a filename (without extension)
    
    Args:
        filename: Filename to validate
    
    Returns:
        ValidationResult with any validation errors
    """
    import re
    
    errors = []
    
    # Check filename is not empty
    if not filename or not filename.strip():
        errors.append(ValidationError(
            "filename",
            "Filename is empty",
        ))
        return ValidationResult(False, errors)
    
    # Check for invalid characters (Windows and Unix)
    invalid_chars = r'[<>:"/\\|?*\x00-\x1f]'
    if re.search(invalid_chars, filename):
        errors.append(ValidationError(
            "filename",
            f"Filename contains invalid characters: {filename}. Allowed: alphanumeric, underscore, hyphen, dot",
        ))
    
    # Warn if filename has .fbx extension (should be removed)
    if filename.lower().endswith('.fbx'):
        errors.append(ValidationError(
            "filename",
            "Filename should not include .fbx extension",
            severity="warning"
        ))
    
    is_valid = len([e for e in errors if e.severity == "error"]) == 0
    return ValidationResult(is_valid, errors)


def validate_export_config(
    asset_type: str,
    family: str = None,
    role: str = None,
    export_path: str = None,
    filename: str = None,
) -> ValidationResult:
    """
    Comprehensive validation of entire export configuration
    
    Args:
        asset_type: Asset type key
        family: Family key or None
        role: Role key or None
        export_path: Full export path (with .fbx extension)
        filename: Base filename (optional, for reference)
    
    Returns:
        ValidationResult combining all validation checks
    """
    all_errors = []
    
    # Validate metadata
    metadata_result = validate_metadata(asset_type, family, role)
    all_errors.extend(metadata_result.errors)
    
    # Validate path if provided
    if export_path:
        path_result = validate_export_path(export_path, check_exists=False)
        all_errors.extend(path_result.errors)
    
    # Validate filename if provided
    if filename:
        filename_result = validate_filename(filename)
        all_errors.extend(filename_result.errors)
    
    # Overall validity: no errors (warnings don't count)
    is_valid = len([e for e in all_errors if e.severity == "error"]) == 0
    
    return ValidationResult(is_valid, all_errors)
