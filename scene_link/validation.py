# --- Reusable Blender _EXP_ uniqueness workaround helpers ---
EXP_PREFIX_PATTERN = r"^_?EXP_[A-Za-z0-9_]+"
EXP_MIDDLE_PATTERN = r"(_EXP_[A-Za-z0-9_]+)?$"

def strip_exp_token(token):
    """Remove Blender's _EXP_ uniqueness workaround from a token if present."""
    if token and isinstance(token, str):
        return re.sub(EXP_PREFIX_PATTERN, "", token)
    return token

# --- Helper: Token normalization ---
def normalize_token(value: str) -> str:
    """Convert a token to title-style expected in naming conventions."""
    if not value:
        return ""
    return str(value).replace(" ", "").strip()

# --- Helper: Error construction ---
def add_error(errors, field, message, severity="error"):
    errors.append(ValidationError(field, message, severity))


def _schema_asset_type_for_validation(asset_type: str) -> str:
    """Map runtime asset types to schema asset types used by BULK_ASSET_SCHEMAS."""
    upper = (asset_type or "").strip().upper()
    if upper == "SPACECRAFT":
        return "SPACECRAFT"
    if upper in constants.SPLICING_ASSET_TYPES:
        return "SPLICING_CONNECTOR"
    return ""


def _schema_values_for_metadata(asset_type: str, metadata_key: str, fallback: dict) -> dict:
    """Return schema-backed values for metadata with legacy fallback."""
    schema_asset_type = _schema_asset_type_for_validation(asset_type)
    return path_utils.get_metadata_values_for_asset_type(schema_asset_type or asset_type, metadata_key, fallback)


def _evaluate_conditional_metadata_rule(rule: str, context: dict) -> bool:
    """Evaluate simple conditional metadata expressions like 'faction == CORP'."""
    if not isinstance(rule, str) or not rule.strip():
        return False

    match = re.match(r"^\s*([A-Za-z_]\w*)\s*(==|!=)\s*['\"]?([A-Za-z0-9_]+)['\"]?\s*$", rule)
    if not match:
        return False

    field, operator, expected = match.groups()
    actual = str(context.get(field, "") or "")
    if operator == "==":
        return actual == expected
    return actual != expected

# --- Helper: Metadata extraction ---
def resolve_faction_role_standard(faction, role, standard, asset_type: str = None):
    if faction in constants.FACTION_ALIASES:
        faction = constants.FACTION_ALIASES[faction]

    if asset_type:
        faction_values = _schema_values_for_metadata(asset_type, "faction", constants.FACTIONS)
        role_values = _schema_values_for_metadata(asset_type, "role", constants.ROLES)
        standard_values = _schema_values_for_metadata(asset_type, "standard", constants.CORP_STANDARDS)
    else:
        faction_values = constants.FACTIONS
        role_values = constants.ROLES
        standard_values = constants.CORP_STANDARDS

    faction_name = faction_values.get(faction, faction) if faction else None
    role_name = role_values.get(role, role) if role else None
    standard_name = standard_values.get(standard, standard) if standard else None
    return faction_name, role_name, standard_name

# Legacy alias kept for backward compatibility
resolve_family_role_standard = resolve_faction_role_standard

# --- Helper: Regex pattern for asset types ---
def get_asset_regex_and_name(asset_type, faction, role, standard, name=None, ship_part_kind=None, ship_section=None):
    faction_name, role_name, standard_name = resolve_faction_role_standard(faction, role, standard, asset_type=asset_type)
    family_token = re.escape(normalize_token(faction_name)) if faction_name else "Faction"
    role_token = re.escape(normalize_token(role_name)) if role_name else "Role"
    if asset_type == "PLUG":
        prefix = "Model_Plug"
        if faction == "CORP" and standard_name:
            standard_token = re.escape(normalize_token(standard_name))
            expected = rf"^{prefix}_{family_token}_{standard_token}_{role_token}$"
            expected_name = f"Model_Plug_{family_token}_{standard_token}_{role_token}"
        elif faction == "CORP":
            expected = rf"^{prefix}_{family_token}(?:_[A-Za-z0-9]+)?_{role_token}$"
            expected_name = f"Model_Plug_{family_token}_{role_token}"
        elif family_token != "Faction" and role_token != "Role":
            expected = rf"^{prefix}_{family_token}_{role_token}$"
            expected_name = f"Model_Plug_{family_token}_{role_token}"
        else:
            expected = rf"^{prefix}_[A-Za-z0-9]+(?:_[A-Za-z0-9]+)*$"
            expected_name = get_expected_filename(asset_type, faction, role, standard)
        return expected, expected_name
    if asset_type == "SOCKET":
        prefix = "Model_Socket"
        if faction == "CORP" and standard_name:
            standard_token = re.escape(normalize_token(standard_name))
            expected = rf"^{prefix}_{family_token}_{standard_token}_{role_token}$"
            expected_name = f"Model_Socket_{family_token}_{standard_token}_{role_token}"
        elif faction == "CORP":
            expected = rf"^{prefix}_{family_token}(?:_[A-Za-z0-9]+)?_{role_token}$"
            expected_name = f"Model_Socket_{family_token}_{role_token}"
        elif family_token != "Faction" and role_token != "Role":
            expected = rf"^{prefix}_{family_token}_{role_token}$"
            expected_name = f"Model_Socket_{family_token}_{role_token}"
        else:
            expected = rf"^{prefix}_[A-Za-z0-9]+(?:_[A-Za-z0-9]+)*$"
            expected_name = get_expected_filename(asset_type, faction, role, standard)
        return expected, expected_name
    if asset_type == "CONTROL":
        prefix = "Model_Control"
        expected = rf"^{prefix}_{family_token}_{role_token}$"
        expected_name = f"Model_Control_{family_token}_{role_token}"
        return expected, expected_name
    # Fallback for unknown asset types
    prefix = asset_type if asset_type else "Model"
    expected = rf"^{prefix}_[A-Za-z0-9]+(?:_[A-Za-z0-9]+)*$"
    expected_name = get_expected_filename(asset_type, family, role, standard)
    return expected, expected_name
"""
Validation utilities for Space1 Blender Export Plugin.
Provides metadata and path validation with detailed error reporting.
"""

import os
import re
from pathlib import Path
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


def validate_metadata(
    asset_type: str,
    faction: str = None,
    role: str = None,
    standard: str = None,
    name: str = None,
    ship_part_kind: str = None,
    ship_section: str = None,
) -> ValidationResult:
    """
    Validate export metadata completeness
    
    Args:
        asset_type: Asset type key (e.g., "PLUG", "GENERAL")
        faction: Faction key or None (required for all typed exports)
        role: Role key or None (required for splicing)
        standard: Corp standard key or None
        name: Asset name (required for all typed exports)
    
    Returns:
        ValidationResult with any validation errors
    """
    errors = []

    if faction in constants.FACTION_ALIASES:
        faction = constants.FACTION_ALIASES[faction]

    faction_values = _schema_values_for_metadata(asset_type, "faction", constants.FACTIONS)
    role_values = _schema_values_for_metadata(asset_type, "role", constants.ROLES)
    standard_values = _schema_values_for_metadata(asset_type, "standard", constants.CORP_STANDARDS)
    
    # Check asset type is valid
    if not asset_type or asset_type not in constants.ASSET_TYPES:
        errors.append(ValidationError(
            "asset_type",
            f"Invalid asset type: {asset_type}. Must be one of: {', '.join(constants.ASSET_TYPES.keys())}"
        ))
        return ValidationResult(False, errors)
    
    # Typed exports require Name and Faction
    if asset_type in constants.TYPED_ASSET_TYPES:
        if not name or not str(name).strip():
            errors.append(ValidationError(
                "name",
                f"Name is required for {asset_type} assets."
            ))
        if not faction or faction not in faction_values:
            errors.append(ValidationError(
                "faction",
                f"Faction required for {asset_type} assets. Must be one of: {', '.join(faction_values.keys())}"
            ))

    # Spacecraft-specific supplemental fields
    if asset_type == "SPACECRAFT":
        spacecraft_part_kinds = path_utils.get_part_kind_values_for_asset_type("SPACECRAFT", include_other=True)
        if not spacecraft_part_kinds:
            spacecraft_part_kinds = dict(constants.SPACECRAFT_PART_KINDS)

        if not ship_part_kind or ship_part_kind not in spacecraft_part_kinds:
            errors.append(ValidationError(
                "ship_part_kind",
                (
                    "Export Part Kind Filter required for SPACECRAFT assets. Must be one of: "
                    + ", ".join(spacecraft_part_kinds.keys())
                )
            ))

        _section_required = False
        try:
            from . import path_utils as _pu
            _entry = _pu.get_part_kind_schema("SPACECRAFT", ship_part_kind or "")
            _section_required = bool(_entry and _entry.get("requires_section", False))
        except Exception:
            # Fallback to hard-coded set if schema is unavailable
            _section_required = ship_part_kind in {"DECK", "MODULE"}

        if _section_required and not (ship_section or "").strip():
            errors.append(ValidationError(
                "ship_section",
                f"Ship section is required for SPACECRAFT {ship_part_kind} assets."
            ))

    # Splicing: also require role
    elif asset_type in constants.SPLICING_ASSET_TYPES:
        if not role or role not in role_values:
            errors.append(ValidationError(
                "role",
                f"Role required for {asset_type} assets. Must be one of: {', '.join(role_values.keys())}"
            ))

        conditional_rules = path_utils.get_conditional_metadata_for_asset_type("SPLICING_CONNECTOR")
        standard_rule = conditional_rules.get("standard")
        standard_required = _evaluate_conditional_metadata_rule(
            standard_rule,
            {"faction": faction or ""},
        )
        if standard_required and not standard:
            errors.append(ValidationError(
                "standard",
                f"Standard is required for {asset_type} assets when condition '{standard_rule}' is true.",
            ))

        if standard and standard not in standard_values:
            errors.append(ValidationError(
                "standard",
                f"Invalid standard: {standard}. Must be one of: {', '.join(standard_values.keys())}",
            ))
    
    is_valid = len([e for e in errors if e.severity == "error"]) == 0
    return ValidationResult(is_valid, errors)





def get_expected_filename(
    asset_type: str,
    faction: str = None,
    role: str = None,
    standard: str = None,
    name: str = None,
    ship_part_kind: str = None,
    ship_section: str = None,
) -> str:
    """
    Return a suggested filename (without extension) for the current settings.

    This is used by UI to provide a copy-to-clipboard quick action when naming
    warnings are detected.
    """

    faction_name, role_name, standard_name = resolve_faction_role_standard(faction, role, standard, asset_type=asset_type)
    family_token = normalize_token(faction_name) if faction_name else "Faction"
    role_token = normalize_token(role_name) if role_name else "Role"

    if asset_type == "SPACECRAFT":
        name_token = normalize_token(name) if name else "Name"
        part_kind_values = path_utils.get_part_kind_values_for_asset_type("SPACECRAFT", include_other=True)
        if not part_kind_values:
            part_kind_values = dict(constants.SPACECRAFT_PART_KINDS)
        part_name = part_kind_values.get(ship_part_kind, ship_part_kind) if ship_part_kind else None
        part_token = normalize_token(part_name) if part_name else "Part"
        clean_section = strip_exp_token(ship_section)
        if ship_part_kind in {"DECK", "MODULE"}:
            section_token = normalize_token(clean_section) if clean_section else "Section"
            return f"Model_{name_token}_{part_token}_{section_token}"
        return f"Model_{name_token}_{part_token}"

    if asset_type == "PLUG":
        if faction == "CORP":
            if standard_name:
                standard_token = normalize_token(standard_name)
                return f"Model_Plug_{family_token}_{standard_token}_{role_token}"
            return f"Model_Plug_{family_token}_{role_token}"
        return f"Model_Plug_{family_token}_{role_token}"
    if asset_type == "SOCKET":
        if faction == "CORP":
            if standard_name:
                standard_token = normalize_token(standard_name)
                return f"Model_Socket_{family_token}_{standard_token}_{role_token}"
            return f"Model_Socket_{family_token}_{role_token}"
        return f"Model_Socket_{family_token}_{role_token}"
    if asset_type == "CONTROL":
        return f"Model_Control_{family_token}_{role_token}"

    return "Model_Name"


def validate_filename_for_asset_type(
    filename: str,
    asset_type: str,
    faction: str = None,
    role: str = None,
    standard: str = None,
    name: str = None,
    ship_part_kind: str = None,
    ship_section: str = None,
) -> ValidationResult:
    """
    Validate filename against naming standard for the selected item type.

    Rules:
    - Plug models:   Model_Plug_<Family>[_<Standard>]_<Role>
    - Socket models: Model_Socket_<Family>[_<Standard>]_<Role>
    - Control models:Model_Control_<FamilyOrStandard>_<Name>

    This check intentionally emits warnings (not hard errors) to preserve
    backwards compatibility with existing assets while nudging toward standard names.
    """
    errors = []
    stem = Path(filename or "").stem
    if not stem:
        return ValidationResult(False, [ValidationError("filename", "Filename is empty")])

    kind_to_prefix = {
        "PLUG": "Model_Plug",
        "SOCKET": "Model_Socket",
        "CONTROL": "Model_Control",
    }

    prefix = kind_to_prefix.get(asset_type)
    if asset_type == "SPACECRAFT":
        name_token = re.escape(normalize_token(name) if name else "Name")
        part_kind_values = path_utils.get_part_kind_values_for_asset_type("SPACECRAFT", include_other=True)
        if not part_kind_values:
            part_kind_values = dict(constants.SPACECRAFT_PART_KINDS)
        part_name = part_kind_values.get(ship_part_kind, ship_part_kind) if ship_part_kind else None
        part_token = re.escape(normalize_token(part_name) if part_name else "Part")
        clean_section = strip_exp_token(ship_section)
        if ship_part_kind in {"DECK", "MODULE"}:
            section_token = re.escape(normalize_token(clean_section) if clean_section else "Section")
            expected = rf"^Model_{name_token}_{part_token}_{section_token}$"
        else:
            expected = rf"^Model_{name_token}_{part_token}$"

        if re.match(expected, stem):
            return ValidationResult(True, errors)
        else:
            exp_pattern = expected.replace("$", EXP_MIDDLE_PATTERN)
            if re.match(exp_pattern, stem):
                add_error(
                    errors,
                    "filename",
                    f"Filename '{stem}' includes Blender uniqueness workaround (_EXP_...). Recommended: remove _EXP_ for exported asset. Expected: {get_expected_filename(asset_type, faction, role, standard, name, ship_part_kind, clean_section)}",
                    severity="warning",
                )
            else:
                expected_name = get_expected_filename(
                    asset_type,
                    faction,
                    role,
                    standard,
                    name,
                    ship_part_kind,
                    clean_section,
                )
                add_error(
                    errors,
                    "filename",
                    f"Filename '{stem}' does not match {asset_type} naming standard. Expected pattern similar to: {expected_name}",
                    severity="warning",
                )
            return ValidationResult(len([e for e in errors if e.severity == "error"]) == 0, errors)

    if not prefix:
        # No known prefix for this asset type; treat as valid (no-op)
        return ValidationResult(True, errors)

    generic_pattern = rf"^{prefix}_[A-Za-z0-9]+(?:_[A-Za-z0-9]+)*$"
    expected, expected_name = get_asset_regex_and_name(asset_type, faction, role, standard)
    if not expected:
        expected = generic_pattern
        expected_name = get_expected_filename(asset_type, faction, role, standard)

    if not re.match(expected, stem):
        add_error(
            errors,
            "filename",
            f"Filename '{stem}' does not match {asset_type} naming standard. Expected pattern similar to: {expected_name}",
            severity="info",
        )

    # Always return a ValidationResult, never None
    return ValidationResult(True, errors)


def validate_export_path(
    path: str,
    check_exists: bool = True,
    asset_type: str = None,
    faction: str = None,
    role: str = None,
    standard: str = None,
    name: str = None,
    ship_part_kind: str = None,
    ship_section: str = None,
) -> ValidationResult:
    """
    Validate an export path
    
    Args:
        path: Path to validate
        check_exists: If True, warn if parent directory doesn't exist
    
    Returns:
        ValidationResult with any validation errors
    """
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
            (
                "Invalid path format. Must contain '/Assets/' and either '/Models/', '/Splicing/', "
                f"or '/Spacecraft/'. Got: {path}"
            ),
            severity="error"
        ))
    
    # Check if ends with .fbx
    if not path.lower().endswith('.fbx'):
        errors.append(ValidationError(
            "export_path",
            f"Path must end with .fbx extension. Got: {path}",
            severity="error"
        ))

    # Validate file stem conventions when we have enough context.
    if path.lower().endswith('.fbx') and asset_type:
        stem = Path(path).stem

        filename_result = validate_filename(stem)
        errors.extend(filename_result.errors)

        standard_result = validate_filename_for_asset_type(
            stem,
            asset_type,
            faction,
            role,
            standard,
            name,
            ship_part_kind,
            ship_section,
        )
        errors.extend(standard_result.errors)
    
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
    faction: str = None,
    role: str = None,
    export_path: str = None,
    filename: str = None,
    standard: str = None,
    name: str = None,
    ship_part_kind: str = None,
    ship_section: str = None,
    family: str = None,
    ship_name: str = None,
) -> ValidationResult:
    """
    Comprehensive validation of entire export configuration
    
    Args:
        asset_type: Asset type key
        faction: Faction key or None
        role: Role key or None
        export_path: Full export path (with .fbx extension)
        filename: Base filename (optional, for reference)
    
    Returns:
        ValidationResult combining all validation checks
    """
    # Backward-compatibility aliases for legacy call sites.
    if faction is None and family is not None:
        faction = family
    if name is None and ship_name is not None:
        name = ship_name

    all_errors = []
    
    # Validate metadata
    metadata_result = validate_metadata(
        asset_type,
        faction,
        role,
        standard,
        name,
        ship_part_kind,
        ship_section,
    )
    all_errors.extend(metadata_result.errors)
    
    # Validate path if provided
    if export_path:
        path_result = validate_export_path(
            export_path,
            check_exists=False,
            asset_type=asset_type,
            faction=faction,
            role=role,
            standard=standard,
            name=name,
            ship_part_kind=ship_part_kind,
            ship_section=ship_section,
        )
        all_errors.extend(path_result.errors)
    
    # Validate filename if provided
    if filename:
        filename_result = validate_filename(filename)
        all_errors.extend(filename_result.errors)
        standard_result = validate_filename_for_asset_type(
            filename,
            asset_type,
            faction,
            role,
            standard,
            name,
            ship_part_kind,
            ship_section,
        )
        all_errors.extend(standard_result.errors)
    
    # Overall validity: no errors (warnings don't count)
    is_valid = len([e for e in all_errors if e.severity == "error"]) == 0
    
    return ValidationResult(is_valid, all_errors)
