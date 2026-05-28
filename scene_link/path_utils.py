"""
Path utilities for Space1 Blender Export Plugin.
Handles auto-detection of Unity project, path generation, and validation.
"""

import os
import re
from pathlib import Path
from typing import Optional, Tuple
from . import constants


UNITY_PROJECT_ROOT_MARKERS = ("Space1.slnx", "Unity-Project.slnx")


def _is_unity_project_root(candidate: Path) -> bool:
    """Return True when a path looks like the Space1 Unity project root."""
    if not candidate or not candidate.is_dir():
        return False

    # Primary marker files used in this repository.
    for marker in UNITY_PROJECT_ROOT_MARKERS:
        if (candidate / marker).exists():
            return True

    # Fallback Unity markers for environments where solution files are absent.
    has_project_version = (candidate / "ProjectSettings" / "ProjectVersion.txt").exists()
    has_assets = (candidate / "Assets").is_dir()
    has_packages = (candidate / "Packages").is_dir()
    return has_project_version and has_assets and has_packages


def find_unity_project_root(start_path: Optional[str] = None) -> Optional[str]:
    """
    Auto-detect the Unity project root by scanning for Space1.slnx or Unity-Project.slnx.
    
    Search strategy:
    1. Start from start_path (or current working directory)
    2. Scan up the directory tree until root
    3. Look for files: Space1.slnx, Unity-Project.slnx
    4. Return parent directory of the found .slnx file
    
    Args:
        start_path: Starting directory (default: current working directory)
    
    Returns:
        String path to Unity project root, or None if not found
    
    Example:
        find_unity_project_root("C:\\Source\\Unity\\Space1\\Art-Source")
        -> "C:\\Source\\Unity\\Space1\\Unity-Project"
    """
    if start_path is None:
        start_path = os.getcwd()

    current = Path(start_path).resolve()

    # If a file path is passed (e.g., .blend path), scan from its directory.
    if current.exists() and current.is_file():
        current = current.parent
    elif current.suffix:
        current = current.parent
    
    # Scan up the tree
    while True:
        # Check the current path and common sibling project folder names.
        candidates = [
            current,
            current / "Unity-Project",
            current / "Engine",
        ]

        for candidate in candidates:
            if _is_unity_project_root(candidate):
                return str(candidate)
        
        # Move to parent directory
        parent = current.parent
        if parent == current:
            # Reached filesystem root
            break
        current = parent
    
    return None


def generate_export_path(
    asset_type: str,
    faction: Optional[str] = None,
    role: Optional[str] = None,
    standard: Optional[str] = None,
    name: Optional[str] = None,
    ship_part_kind: Optional[str] = None,
    ship_section: Optional[str] = None,
    unity_project_root: Optional[str] = None,
    filename: Optional[str] = None,
) -> Tuple[str, bool]:
    """
    Generate the export path based on asset metadata.
    
    Logic:
    - If asset_type is SPACECRAFT:
      -> Assets/_Game/Spacecraft/Factions/{Faction}/{Name}/Models/{filename}.fbx
    - If asset_type is splicing (Plug, Socket, Control):
      -> Assets/_Game/Splicing/Factions/{Faction}/{Role}/Models/{filename}.fbx
    - Otherwise (General Model, Other):
      -> Assets/_Game/Models/{filename}.fbx
    
    Args:
        asset_type: One of ASSET_TYPES keys (e.g., "PLUG", "GENERAL")
        faction: Faction key (e.g., "CORP") - required for typed assets
        role: Splicing role (e.g., "CORE") - required for splicing assets
        standard: Corp sub-standard key (e.g., "SECURLINK") - optional
        name: Asset name - required for typed assets
        unity_project_root: Path to Unity project root; if None, auto-detect
        filename: Base filename (without extension); if None, return folder path only
    
    Returns:
        Tuple of (path: str, is_valid: bool)
        - path: Full export path (or folder if filename is None)
        - is_valid: True if path is valid, False if missing required metadata
    
    Examples:
        generate_export_path("PLUG", "CORP", "CORE", "/path/to/Unity-Project", "Plug_Corp_SecureLink_Core")
        -> ("/path/to/Unity-Project/Assets/_Game/Splicing/Factions/Corp/Core/Models/Plug_Corp_SecureLink_Core.fbx", True)
        
        generate_export_path("SPACECRAFT", faction="ARES", name="Example_UtilityShuttle", ...)
        -> (".../Assets/_Game/Spacecraft/Factions/Ares/Example_UtilityShuttle/Models/...", True)
        
        generate_export_path("GENERAL", None, None, "/path/to/Unity-Project", "Battery")
        -> ("/path/to/Unity-Project/Assets/_Game/Models/Battery.fbx", True)
    """
    if unity_project_root is None:
        auto_detected = find_unity_project_root()
        if auto_detected:
            unity_project_root = auto_detected
        else:
            # Return empty path and invalid flag
            return ("", False)
    
    # Ensure path uses forward slashes for cross-platform compatibility
    unity_project_root = str(unity_project_root).replace("\\", "/")
    
    # Determine folder path based on asset type
    if asset_type == "SPACECRAFT":
        if not name or not ship_part_kind or not faction:
            return ("", False)

        faction_name = constants.FACTIONS.get(faction, faction)
        folder = f"{unity_project_root}/Assets/_Game/Spacecraft/{faction_name}/{name}/Models"
    elif asset_type in constants.SPLICING_ASSET_TYPES:
        # Splicing asset: requires Faction and Role
        if not faction or not role:
            return ("", False)
        
        faction_name = constants.FACTIONS.get(faction, faction)
        role_name = constants.ROLES.get(role, role)

        standard_name = constants.CORP_STANDARDS.get(standard, standard) if standard else None

        if faction == "CORP" and standard_name:
            folder = f"{unity_project_root}/Assets/_Game/Splicing/Factions/{faction_name}/{standard_name}/{role_name}/Models"
        else:
            folder = f"{unity_project_root}/Assets/_Game/Splicing/Factions/{faction_name}/{role_name}/Models"
    else:
        # Quick-export asset (GENERAL/OTHER): export to Models folder
        folder = f"{unity_project_root}/Assets/_Game/Models"
    
    # Append filename if provided
    if filename:
        # Ensure filename has no extension (will add .fbx)
        if filename.endswith(".fbx"):
            filename = filename[:-4]
        path = f"{folder}/{filename}.fbx"
    else:
        path = folder + "/"
    
    return (path, True)


def is_valid_unity_path(path: str) -> bool:
    """
    Validate that a path looks like a valid Unity export destination.
    
    Checks:
    - Contains /Assets/ directory
    - Contains either /Models/, /Splicing/, or /Spacecraft/ folder
    
    Args:
        path: Path to validate (forward slashes)
    
    Returns:
        True if path appears valid, False otherwise
    """
    path = path.replace("\\", "/").lower()
    
    has_assets = "/assets/" in path
    has_valid_dest = "/models/" in path or "/splicing/" in path or "/spacecraft/" in path
    
    return has_assets and has_valid_dest


def resolve_relative_path(blender_path: str, unity_root: str) -> str:
    """
    Resolve a relative path from Blender file location to Unity project.
    
    Used to compute relative paths for consistency across team members
    (e.g., if Art-Source and Unity-Project are siblings on different drives).
    
    Args:
        blender_path: Path to .blend file
        unity_root: Path to Unity project root
    
    Returns:
        Relative path from blender_path directory to unity_root, or empty string if not computable
    """
    try:
        blender_dir = Path(blender_path).parent.resolve()
        unity_path = Path(unity_root).resolve()
        
        # Try to compute relative path
        relative = unity_path.relative_to(blender_dir)
        return str(relative).replace("\\", "/")
    except (ValueError, OSError):
        # Paths on different drives or not related; return empty
        return ""


def get_filename_from_blend(blender_path: str) -> str:
    """
    Extract filename (without extension) from a Blender file path.
    
    Args:
        blender_path: Path to .blend file
    
    Returns:
        Filename without extension (e.g., "Battery" from "Battery.blend")
    """
    filename = Path(blender_path).stem
    return filename


# ---------------------------------------------------------------------------
# Schema-driven bulk path generation
# ---------------------------------------------------------------------------

def get_part_kind_schema(asset_type: str, part_kind: str) -> Optional[dict]:
    """Return the schema entry for a specific asset-type/part-kind pair, or None."""
    schema = constants.BULK_ASSET_SCHEMAS.get(asset_type, {})
    return schema.get("part_kinds", {}).get(part_kind)


def get_asset_type_schema(asset_type: str) -> Optional[dict]:
    """Return the top-level schema entry for an asset type, or None."""
    return constants.BULK_ASSET_SCHEMAS.get(asset_type)


def get_role_values_for_asset_type(asset_type: Optional[str]) -> dict:
    """Return role key->label mapping from bulk schema config, with legacy fallback."""
    if not asset_type:
        return constants.ROLES

    schema = get_asset_type_schema(asset_type) or {}
    role_values = schema.get("role_values")
    if isinstance(role_values, dict) and role_values:
        return role_values
    return constants.ROLES


def resolve_bulk_collection_segments(asset_type: str, part_kind: str) -> list:
    """
    Return the collection hierarchy as a list of name segments for tree traversal.

    e.g. "90_Export/EXP_Plug"  ->  ["90_Export", "EXP_Plug"]

    Returns an empty list when no schema entry exists.
    """
    entry = get_part_kind_schema(asset_type, part_kind)
    if not entry or not entry.get("collection_path"):
        return []
    return [seg for seg in entry["collection_path"].split("/") if seg]


def generate_bulk_export_path(
    asset_type: str,
    part_kind: str,
    *,
    faction: Optional[str] = None,
    name: Optional[str] = None,
    role: Optional[str] = None,
    standard: Optional[str] = None,
    section: Optional[str] = None,
    unity_project_root: Optional[str] = None,
    filename: Optional[str] = None,
) -> Tuple[str, bool]:
    """
    Generate the bulk export file path using the BULK_ASSET_SCHEMAS registry.

    Selects path_template_corp when faction is CORP and standard is provided;
    otherwise uses path_template.  Placeholder values are resolved to display
    names via the FACTIONS/ROLES/CORP_STANDARDS dicts before substitution.

    Args:
        asset_type  : Top-level schema key, e.g. "SPACECRAFT".
        part_kind   : Part kind key within that schema, e.g. "HULL" or "PLUG".
        faction     : Faction key (e.g. "CORP").
        name        : Asset/ship name string.
        role        : Role key (e.g. "POWERHV").
        standard    : Corp standard key (e.g. "SECURLINK"), optional.
        section     : Named section for DECK/MODULE kinds, optional.
        unity_project_root : Path to the Unity project root; auto-detected if None.
        filename    : Base filename without extension; if None the folder path is returned.

    Returns:
        (path, is_valid) tuple.  is_valid is False when required metadata is
        missing or no schema entry exists for the given asset_type/part_kind.
    """
    entry = get_part_kind_schema(asset_type, part_kind)
    if not entry:
        return ("", False)

    # Resolve unity project root
    if unity_project_root is None:
        unity_project_root = find_unity_project_root()
        if not unity_project_root:
            return ("", False)
    unity_project_root = str(unity_project_root).replace("\\", "/").rstrip("/")

    # Resolve display names
    faction_display = constants.FACTIONS.get(faction, faction) if faction else None
    role_values = get_role_values_for_asset_type(asset_type)
    role_display = role_values.get(role, role) if role else None
    standard_display = constants.CORP_STANDARDS.get(standard, standard) if standard else None

    # Choose template
    use_corp_template = (
        faction == "CORP"
        and standard_display
        and "path_template_corp" in entry
    )
    template = entry["path_template_corp"] if use_corp_template else entry.get("path_template", "")
    if not template:
        return ("", False)

    # Build substitution map; missing values become empty string so format_map
    # does not raise KeyError for optional placeholders.
    subs: dict = {
        "faction": faction_display or "",
        "name": name or "",
        "role": role_display or "",
        "standard": standard_display or "",
        "section": section or "",
    }

    # Validate that required placeholders in the chosen template are filled.
    import re as _re
    required_keys = _re.findall(r"\{(\w+)\}", template)
    for key in required_keys:
        if not subs.get(key):
            return ("", False)

    folder = template.format_map(subs)
    full_folder = f"{unity_project_root}/{folder}"

    if filename:
        base = filename[:-4] if filename.endswith(".fbx") else filename
        return (f"{full_folder}/{base}.fbx", True)

    return (f"{full_folder}/", True)
