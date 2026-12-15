"""
Validation utilities for the SceneLink Blender add-on.
Provides metadata and path validation with detailed error reporting.

Metadata rules come from the project config (``project_domain``): which
asset types exist, which fields each requires (``requiredMetadata``,
``conditionalMetadata``), the allowed values of each field, and whether a part
kind and section are needed. File-name conventions are still built in; see
``path_utils.expected_filename``.
"""

import os
import re
from pathlib import Path
from typing import Dict, List

from . import path_utils, project_domain

# --- Reusable Blender _EXP_ uniqueness workaround helpers ---
EXP_PREFIX_PATTERN = r"^_?EXP_[A-Za-z0-9_]+"
EXP_MIDDLE_PATTERN = r"(_EXP_[A-Za-z0-9_]+)?$"


def strip_exp_token(token):
    """Remove Blender's _EXP_ uniqueness workaround from a token if present."""
    if token and isinstance(token, str):
        return re.sub(EXP_PREFIX_PATTERN, "", token)
    return token


def normalize_token(value: str) -> str:
    """Convert a token to title-style expected in naming conventions."""
    if not value:
        return ""
    return str(value).replace(" ", "").strip()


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
        return f"{self.field}: {self.message}"

    def __repr__(self) -> str:
        return f"ValidationError({self.field!r}, {self.message!r}, {self.severity!r})"


class ValidationResult:
    """Result of a validation check"""

    def __init__(self, is_valid: bool, errors: List[ValidationError] = None):
        self.is_valid = is_valid
        self.errors = errors or []

    def to_dict(self) -> Dict:
        """Convert to dictionary for easy inspection"""
        return {
            "is_valid": self.is_valid,
            "errors": [
                {"field": e.field, "message": e.message, "severity": e.severity}
                for e in self.errors
            ],
        }

    def error_messages(self, severity: str = None) -> List[str]:
        """Get all error messages, optionally filtered by severity"""
        if severity:
            return [e.message for e in self.errors if e.severity == severity]
        return [e.message for e in self.errors]


def add_error(errors, field, message, severity="error"):
    errors.append(ValidationError(field, message, severity))


def _is_blank(value) -> bool:
    return value is None or not str(value).strip()


def _describe_condition(when: dict) -> str:
    return " and ".join(f"{project_domain.field_label(field).lower()} is {value}" for field, value in when.items())


def resolve_faction_role_standard(faction, role, standard, asset_type: str = None):
    """Return display names for faction, role and standard (None when unset)."""
    faction_name = project_domain.display_value("faction", faction) if faction else None
    role_name = project_domain.display_value("role", role) if role else None
    standard_name = project_domain.display_value("standard", standard) if standard else None
    return faction_name, role_name, standard_name


# Legacy alias kept for backward compatibility
resolve_family_role_standard = resolve_faction_role_standard


# ---------------------------------------------------------------------------
# Metadata
# ---------------------------------------------------------------------------

def validate_metadata(
    asset_type: str,
    faction: str = None,
    role: str = None,
    standard: str = None,
    name: str = None,
    ship_part_kind: str = None,
    ship_section: str = None,
    metadata: dict = None,
) -> ValidationResult:
    """
    Validate export metadata against the project config.

    Args:
        asset_type: Asset type key (e.g., "SPLICING_CONNECTOR", "GENERAL")
        faction, role, standard: Metadata value keys, or None
        name: Asset name
        ship_part_kind: Part kind key, needed when the type ``requiresPartKind``
        ship_section: Section, needed when the part kind ``requiresSection``
        metadata: Values of other fields the config defines, e.g. {"biome": "CAVE"}

    Returns:
        ValidationResult with any validation errors
    """
    errors: List[ValidationError] = []
    asset_type, ship_part_kind = project_domain.normalize_asset_type(asset_type, ship_part_kind)

    known_types = project_domain.asset_types()
    if not asset_type or asset_type not in known_types:
        add_error(errors, "asset_type", f"Invalid asset type: {asset_type}. Must be one of: {', '.join(known_types)}")
        return ValidationResult(False, errors)

    extra = dict(metadata or {})
    metadata = {field: project_domain.resolve_alias(field, value) for field, value in extra.items()}
    metadata.update({
        "faction": project_domain.resolve_alias("faction", faction if faction is not None else extra.get("faction")),
        "role": project_domain.resolve_alias("role", role if role is not None else extra.get("role")),
        "standard": project_domain.resolve_alias("standard", standard if standard is not None else extra.get("standard")),
        "name": name if name is not None else extra.get("name"),
        "section": ship_section if ship_section is not None else extra.get("section"),
    })
    reported = set()

    def check_value(field: str, required: bool, requirement: str) -> None:
        value = metadata.get(field)
        label = project_domain.field_label(field)
        definition = project_domain.definition(field)
        if definition is None:
            if required and _is_blank(value):
                add_error(errors, field, f"{label} is required for {asset_type} assets{requirement}.")
                reported.add(field)
            return
        allowed = definition["values"]
        if _is_blank(value):
            if required:
                add_error(errors, field, f"{label} required for {asset_type} assets{requirement}. Must be one of: {', '.join(allowed)}")
                reported.add(field)
        elif value not in allowed:
            add_error(errors, field, f"Invalid {label.lower()}: {value}. Must be one of: {', '.join(allowed)}")
            reported.add(field)

    for field in project_domain.required_metadata(asset_type):
        check_value(field, True, "")

    for field, when in project_domain.conditional_metadata(asset_type).items():
        if project_domain.condition_met(when, metadata):
            check_value(field, True, f" when {_describe_condition(when)}")

    # A value given for any other field the asset type uses must still be valid.
    for field in project_domain.asset_fields(asset_type):
        if field not in reported and not _is_blank(metadata.get(field)):
            check_value(field, False, "")

    if project_domain.requires_part_kind(asset_type):
        kinds = project_domain.part_kinds(asset_type)
        if not ship_part_kind or ship_part_kind not in kinds:
            add_error(
                errors,
                "ship_part_kind",
                f"Part kind required for {asset_type} assets. Must be one of: {', '.join(kinds)}",
            )

    if project_domain.requires_section(asset_type, ship_part_kind) and _is_blank(ship_section):
        add_error(errors, "ship_section", f"Ship section is required for {asset_type} {ship_part_kind} assets.")

    is_valid = len([e for e in errors if e.severity == "error"]) == 0
    return ValidationResult(is_valid, errors)


# ---------------------------------------------------------------------------
# File names
# ---------------------------------------------------------------------------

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
    return path_utils.expected_filename(
        asset_type,
        ship_part_kind,
        faction=faction,
        role=role,
        standard=standard,
        name=name,
        section=strip_exp_token(ship_section),
    )


def get_asset_regex_and_name(asset_type, faction, role, standard, name=None, ship_part_kind=None, ship_section=None):
    """Return ``(regex, expected_name)`` for connector and control file names.

    Returns ``(None, None)`` for asset types without such a convention.
    """
    asset_type, ship_part_kind = project_domain.normalize_asset_type(asset_type, ship_part_kind)
    faction_name, role_name, standard_name = resolve_faction_role_standard(faction, role, standard)
    faction_token = re.escape(normalize_token(faction_name)) if faction_name else "Faction"
    role_token = re.escape(normalize_token(role_name)) if role_name else "Role"
    expected_name = get_expected_filename(asset_type, faction, role, standard, name, ship_part_kind, ship_section)

    if asset_type == "CONTROL":
        return rf"^Model_Control_{faction_token}_{role_token}$", expected_name

    if asset_type != "SPLICING_CONNECTOR" or not project_domain.part_kind(asset_type, ship_part_kind):
        return None, None

    prefix = f"Model_{re.escape(normalize_token(project_domain.part_kind_label(asset_type, ship_part_kind)))}"
    metadata = {"faction": faction, "role": role, "standard": standard}
    standard_applies = project_domain.field_applies(asset_type, "standard", metadata)
    if standard_applies and standard_name:
        standard_token = re.escape(normalize_token(standard_name))
        return rf"^{prefix}_{faction_token}_{standard_token}_{role_token}$", expected_name
    if standard_applies:
        return rf"^{prefix}_{faction_token}(?:_[A-Za-z0-9]+)?_{role_token}$", expected_name
    if faction_name and role_name:
        return rf"^{prefix}_{faction_token}_{role_token}$", expected_name
    return rf"^{prefix}_[A-Za-z0-9]+(?:_[A-Za-z0-9]+)*$", expected_name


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
    Validate filename against the naming convention for the asset type.

    Rules (see ``path_utils.expected_filename``):
    - Spacecraft:  Model_<Name>_<Part>[_<Section>]
    - Connectors:  Model_<Part>_<Faction>[_<Standard>]_<Role>
    - Controls:    Model_Control_<Faction>_<Role>

    This check emits warnings or info (not hard errors) to preserve
    backwards compatibility with existing assets while nudging toward standard names.
    """
    errors: List[ValidationError] = []
    stem = Path(filename or "").stem
    if not stem:
        return ValidationResult(False, [ValidationError("filename", "Filename is empty")])

    asset_type, ship_part_kind = project_domain.normalize_asset_type(asset_type, ship_part_kind)

    if asset_type == "SPACECRAFT":
        clean_section = strip_exp_token(ship_section)
        expected_name = get_expected_filename(asset_type, faction, role, standard, name, ship_part_kind, clean_section)
        expected = rf"^{re.escape(expected_name)}$"
        if re.match(expected, stem):
            return ValidationResult(True, errors)
        if re.match(expected.replace("$", EXP_MIDDLE_PATTERN), stem):
            add_error(
                errors,
                "filename",
                f"Filename '{stem}' includes Blender uniqueness workaround (_EXP_...). Recommended: remove _EXP_ for exported asset. Expected: {expected_name}",
                severity="warning",
            )
        else:
            add_error(
                errors,
                "filename",
                f"Filename '{stem}' does not match {asset_type} naming standard. Expected pattern similar to: {expected_name}",
                severity="warning",
            )
        return ValidationResult(True, errors)

    expected, expected_name = get_asset_regex_and_name(
        asset_type, faction, role, standard, name, ship_part_kind, ship_section
    )
    if not expected:
        # No naming convention for this asset type.
        return ValidationResult(True, errors)

    if not re.match(expected, stem):
        add_error(
            errors,
            "filename",
            f"Filename '{stem}' does not match {asset_type} naming standard. Expected pattern similar to: {expected_name}",
            severity="info",
        )
    return ValidationResult(True, errors)


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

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
    errors: List[ValidationError] = []

    if not path or not path.strip():
        add_error(errors, "export_path", "Export path is empty")
        return ValidationResult(False, errors)

    if not path_utils.is_valid_unity_path(path):
        add_error(
            errors,
            "export_path",
            (
                "Invalid path format. Must contain '/Assets/' and either '/Models/', '/Splicing/', "
                f"or '/Spacecraft/'. Got: {path}"
            ),
        )

    if not path.lower().endswith(".fbx"):
        add_error(errors, "export_path", f"Path must end with .fbx extension. Got: {path}")

    # Validate file stem conventions when we have enough context.
    if path.lower().endswith(".fbx") and asset_type:
        stem = Path(path).stem
        errors.extend(validate_filename(stem).errors)
        errors.extend(
            validate_filename_for_asset_type(
                stem, asset_type, faction, role, standard, name, ship_part_kind, ship_section
            ).errors
        )

    # Warn if parent directory doesn't exist (will be created during export)
    if check_exists:
        parent_dir = os.path.dirname(path)
        if parent_dir and not os.path.isdir(parent_dir):
            add_error(
                errors,
                "export_path",
                f"Parent directory will be created during export: {parent_dir}",
                severity="warning",
            )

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
    errors: List[ValidationError] = []

    if not filename or not filename.strip():
        add_error(errors, "filename", "Filename is empty")
        return ValidationResult(False, errors)

    # Check for invalid characters (Windows and Unix)
    invalid_chars = r'[<>:"/\\|?*\x00-\x1f]'
    if re.search(invalid_chars, filename):
        add_error(
            errors,
            "filename",
            f"Filename contains invalid characters: {filename}. Allowed: alphanumeric, underscore, hyphen, dot",
        )

    if filename.lower().endswith(".fbx"):
        add_error(errors, "filename", "Filename should not include .fbx extension", severity="warning")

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

    all_errors: List[ValidationError] = []
    all_errors.extend(
        validate_metadata(asset_type, faction, role, standard, name, ship_part_kind, ship_section).errors
    )

    if export_path:
        all_errors.extend(
            validate_export_path(
                export_path,
                check_exists=False,
                asset_type=asset_type,
                faction=faction,
                role=role,
                standard=standard,
                name=name,
                ship_part_kind=ship_part_kind,
                ship_section=ship_section,
            ).errors
        )

    if filename:
        all_errors.extend(validate_filename(filename).errors)
        all_errors.extend(
            validate_filename_for_asset_type(
                filename, asset_type, faction, role, standard, name, ship_part_kind, ship_section
            ).errors
        )

    is_valid = len([e for e in all_errors if e.severity == "error"]) == 0
    return ValidationResult(is_valid, all_errors)
