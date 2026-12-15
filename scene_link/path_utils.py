"""
Path utilities for the SceneLink Blender add-on.
Handles auto-detection of the Unity project and export path generation from
the project config (see ``project_domain``).
"""

import os
import re
from pathlib import Path, PurePosixPath
from typing import Optional, Tuple
from . import project_domain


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


def _metadata(faction=None, role=None, standard=None, name=None, section=None, extra=None) -> dict:
    """Metadata dict for path and file-name resolution.

    ``extra`` holds any other fields the project config defines (field key ->
    value key); the named arguments win where both are given.
    """
    metadata = dict(extra or {})
    for key, value in (("faction", faction), ("role", role), ("standard", standard), ("name", name), ("section", section)):
        if value is not None or key not in metadata:
            metadata[key] = value
    return metadata


def _join_export_path(engine_root: Optional[str], folder: str, filename: Optional[str]) -> str:
    root = str(engine_root).replace("\\", "/").rstrip("/")
    full_folder = f"{root}/{folder}"
    if filename:
        base = filename[:-4] if filename.endswith(".fbx") else filename
        return f"{full_folder}/{base}.fbx"
    return f"{full_folder}/"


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
    metadata: Optional[dict] = None,
) -> Tuple[str, bool]:
    """
    Generate a single-export path from the project config.

    The folder is the asset type's ``pathTemplate`` (or its part kind's, when
    the type has none), with ``pathTemplateOverrides`` applied; see
    ``project_domain.resolve_folder``. Asset types with ``requiresPartKind``
    need ``ship_part_kind``. A stored asset type that is now a part kind
    (``PLUG``) is read as its owning asset type.

    Args:
        asset_type: An asset type key from the config, e.g. "GENERAL".
        faction, role, standard: Metadata value keys, e.g. "CORP".
        name: Asset name ({name} placeholder).
        ship_part_kind: Part kind key, e.g. "HULL" or "PLUG".
        ship_section: Section name ({section} placeholder).
        unity_project_root: Engine project root; auto-detected if None.
        filename: Base filename (without extension); if None, return folder path only.
        metadata: Values of other fields the config defines, e.g. {"biome": "CAVE"}.

    Returns:
        (path, is_valid). is_valid is False, with an empty path, when the
        metadata is not enough to fill the template.
    """
    if unity_project_root is None:
        unity_project_root = find_unity_project_root()
        if not unity_project_root:
            return ("", False)

    asset_type, ship_part_kind = project_domain.normalize_asset_type(asset_type, ship_part_kind)
    folder = project_domain.resolve_folder(
        asset_type,
        ship_part_kind,
        _metadata(faction, role, standard, name, ship_section, metadata),
        bulk=False,
    )
    if folder is None:
        return ("", False)
    return (_join_export_path(unity_project_root, folder, filename), True)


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
    # Normalise separators so Windows-style paths parse the same on every OS.
    filename = PurePosixPath(blender_path.replace("\\", "/")).stem
    return filename


# ---------------------------------------------------------------------------
# Config-driven bulk path generation
# ---------------------------------------------------------------------------
# Part kind entries are returned as the config holds them (camelCase keys:
# collectionPath, pathTemplate, requiresSection, exportChildren).

def get_bulk_asset_type_registry() -> dict:
    """Asset type key -> config entry, for asset types that have part kinds."""
    config_types = project_domain.active()["assetTypes"]
    return {key: config_types[key] for key in project_domain.bulk_asset_types()}


def get_bulk_metadata_definitions() -> dict:
    """Metadata definitions from the config (label, values, aliases, nameTokens)."""
    return project_domain.definitions()


def get_bulk_metadata_definition(metadata_key: str) -> Optional[dict]:
    """Return one metadata definition from the config, or None."""
    return project_domain.definition(metadata_key)


def get_metadata_values_for_asset_type(asset_type: Optional[str], metadata_key: str, fallback: Optional[dict] = None) -> dict:
    """Value key -> display name for a metadata definition.

    Values are shared by every asset type; ``asset_type`` is accepted for
    older callers. ``fallback`` is returned when the config has no such
    definition.
    """
    return project_domain.values(metadata_key) or dict(fallback or {})


def get_required_metadata_for_asset_type(asset_type: str) -> list:
    """Return required metadata keys for an asset type."""
    return project_domain.required_metadata(asset_type)


def get_conditional_metadata_for_asset_type(asset_type: str) -> dict:
    """Field -> ``when`` condition dict for an asset type."""
    return project_domain.conditional_metadata(asset_type)


def get_part_kind_values_for_asset_type(asset_type: str) -> dict:
    """Return part kind key->label mapping for an asset type."""
    return project_domain.part_kind_labels(asset_type)


def get_part_kind_schema(asset_type: str, part_kind: str) -> Optional[dict]:
    """Return the config entry for a specific asset-type/part-kind pair, or None."""
    return project_domain.part_kind(asset_type, part_kind)


def get_asset_type_schema(asset_type: str) -> Optional[dict]:
    """Return the config entry for an asset type, or None."""
    return project_domain.asset_type(asset_type)


def get_faction_values_for_asset_type(asset_type: Optional[str]) -> dict:
    """Return faction key->label mapping."""
    return project_domain.values("faction")


def get_standard_values_for_asset_type(asset_type: Optional[str]) -> dict:
    """Return standard key->label mapping."""
    return project_domain.values("standard")


def get_role_values_for_asset_type(asset_type: Optional[str]) -> dict:
    """Return role key->label mapping."""
    return project_domain.values("role")


def get_part_kind_label(asset_type: Optional[str], part_kind: Optional[str]) -> str:
    """Return the config label for a part kind, or a readable fallback."""
    return project_domain.part_kind_label(asset_type, part_kind)


def _token(value) -> str:
    return str(value or "").replace(" ", "").strip()


def expected_filename(
    asset_type: Optional[str],
    part_kind: Optional[str] = None,
    *,
    faction: Optional[str] = None,
    name: Optional[str] = None,
    role: Optional[str] = None,
    standard: Optional[str] = None,
    section: Optional[str] = None,
) -> str:
    """Suggested file name (no extension) for an asset.

    File-name conventions are not in the project config yet (schema v1 has no
    field for them), so these are built in:

    * ``SPACECRAFT``: ``Model_<Name>_<Part>[_<Section>]``, with the section
      when the part kind ``requiresSection``.
    * ``SPLICING_CONNECTOR``: ``Model_<Part>_<Faction>[_<Standard>]_<Role>``,
      with the standard when it is set and its ``conditionalMetadata``
      condition holds.
    * ``CONTROL``: ``Model_Control_<Faction>_<Role>``.
    * Any other type: ``Model_Name``.

    Missing values become placeholders such as ``Faction``.
    """
    asset_type, part_kind = project_domain.normalize_asset_type(asset_type, part_kind)
    metadata = _metadata(faction, role, standard, name, section)
    faction_token = _token(project_domain.display_value("faction", faction)) or "Faction"
    role_token = _token(project_domain.display_value("role", role)) or "Role"
    name_token = _token(name) or "Name"

    if asset_type == "SPACECRAFT":
        part_token = _token(project_domain.part_kind_label(asset_type, part_kind)) if part_kind else "Part"
        if project_domain.requires_section(asset_type, part_kind):
            return f"Model_{name_token}_{part_token or 'Part'}_{_token(section) or 'Section'}"
        return f"Model_{name_token}_{part_token or 'Part'}"

    if asset_type == "SPLICING_CONNECTOR":
        part_token = _token(project_domain.part_kind_label(asset_type, part_kind)) or "Part"
        if standard and project_domain.field_applies(asset_type, "standard", metadata):
            standard_token = _token(project_domain.display_value("standard", standard))
            return f"Model_{part_token}_{faction_token}_{standard_token}_{role_token}"
        return f"Model_{part_token}_{faction_token}_{role_token}"

    if asset_type == "CONTROL":
        return f"Model_Control_{faction_token}_{role_token}"

    return "Model_Name"


def generate_bulk_expected_filename(
    asset_type: str,
    part_kind: str,
    *,
    faction: Optional[str] = None,
    name: Optional[str] = None,
    role: Optional[str] = None,
    standard: Optional[str] = None,
    section: Optional[str] = None,
) -> str:
    """Return the suggested bulk export file name, without extension."""
    return expected_filename(
        asset_type,
        part_kind,
        faction=faction,
        name=name,
        role=role,
        standard=standard,
        section=section,
    )


def resolve_bulk_collection_segments(asset_type: str, part_kind: str) -> list:
    """
    Return the collection hierarchy as a list of name segments for tree traversal.

    e.g. "90_Export/EXP_Plug"  ->  ["90_Export", "EXP_Plug"]

    Returns an empty list when the config has no such part kind.
    """
    entry = get_part_kind_schema(asset_type, part_kind)
    if not entry or not entry.get("collectionPath"):
        return []
    return [seg for seg in entry["collectionPath"].split("/") if seg]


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
    metadata: Optional[dict] = None,
) -> Tuple[str, bool]:
    """
    Generate the bulk export file path from the part kind's path template.

    Overrides in ``pathTemplateOverrides`` are tried first (see
    ``project_domain.resolve_folder``). Placeholder values are replaced by
    their display names from the config's metadata definitions.

    Args:
        asset_type  : Asset type key, e.g. "SPACECRAFT".
        part_kind   : Part kind key within that asset type, e.g. "HULL" or "PLUG".
        faction, role, standard : Metadata value keys.
        name        : Asset/ship name string.
        section     : Named section for DECK/MODULE kinds, optional.
        unity_project_root : Path to the engine project root; auto-detected if None.
        filename    : Base filename without extension; if None the folder path is returned.
        metadata    : Values of other fields the config defines, e.g. {"biome": "CAVE"}.

    Returns:
        (path, is_valid) tuple.  is_valid is False when required metadata is
        missing or the config has no such asset_type/part_kind.
    """
    if get_part_kind_schema(asset_type, part_kind) is None:
        return ("", False)

    if unity_project_root is None:
        unity_project_root = find_unity_project_root()
        if not unity_project_root:
            return ("", False)

    folder = project_domain.resolve_folder(
        asset_type,
        part_kind,
        _metadata(faction, role, standard, name, section, metadata),
        bulk=True,
    )
    if folder is None:
        return ("", False)
    return (_join_export_path(unity_project_root, folder, filename), True)
