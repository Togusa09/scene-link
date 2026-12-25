"""
Path utilities for the SceneLink Blender add-on.
Handles auto-detection of the Unity project and export path generation from
the project config (see ``project_domain``).
"""

import os
import posixpath
import re
from pathlib import Path, PurePosixPath
from typing import Optional, Tuple
from . import project_config, project_domain


# A folder holding either of these ends the upward search: it is the top of the
# project (or repository) the .blend belongs to.
SEARCH_BOUNDARY_MARKERS = (".git", "scenelink.config.json")


def _is_unity_project_root(candidate: Path) -> bool:
    """Return True when a folder looks like a Unity project root."""
    if not candidate or not candidate.is_dir():
        return False
    return (
        (candidate / "ProjectSettings" / "ProjectVersion.txt").is_file()
        and (candidate / "Assets").is_dir()
        and (candidate / "Packages").is_dir()
    )


def _unity_child_projects(folder: Path) -> list:
    try:
        children = sorted(child for child in folder.iterdir() if child.is_dir())
    except OSError:
        return []
    return [child for child in children if _is_unity_project_root(child)]


def find_unity_project_root(start_path: Optional[str] = None) -> Optional[str]:
    """
    Auto-detect the Unity project root from a path inside or beside it.

    A Unity project root holds ``ProjectSettings/ProjectVersion.txt``,
    ``Assets/`` and ``Packages/``. Starting at ``start_path`` (a .blend file
    or folder; default: the current working directory), each folder up the
    tree is checked, then its child folders, so a Unity project beside the
    art folder is found. Several Unity projects among one folder's children
    are ambiguous: nothing is detected, and the config's ``engineRoot`` or the
    preference has to name one.

    The search stops after a folder holding ``.git`` or
    ``scenelink.config.json``, so a .blend is never matched to an unrelated
    project higher up.

    Example:
        find_unity_project_root("C:/Source/Game/Art-Source/Ship.blend")
        -> "C:/Source/Game/Unity-Project"
    """
    if start_path is None:
        start_path = os.getcwd()

    current = Path(start_path).resolve()

    # If a file path is passed (e.g., .blend path), scan from its directory.
    if current.is_file() or (not current.exists() and current.suffix):
        current = current.parent

    while True:
        if _is_unity_project_root(current):
            return str(current)

        children = _unity_child_projects(current)
        if len(children) == 1:
            return str(children[0])
        if len(children) > 1:
            return None

        if any((current / marker).exists() for marker in SEARCH_BOUNDARY_MARKERS):
            return None

        parent = current.parent
        if parent == current:
            return None
        current = parent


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


def is_valid_unity_path(path: str, engine_root: Optional[str] = None) -> bool:
    """True when ``path`` is a file in the engine project's ``Assets/`` folder.

    With ``engine_root`` the path must be inside ``<engine_root>/Assets``.
    Without it, any path with an ``Assets`` folder in it is accepted.
    ``..`` segments are resolved first, and case is ignored, as it is on
    Windows and macOS.
    """
    text = str(path or "").strip().replace("\\", "/")
    if not text or text.endswith("/"):
        return False
    normalized = posixpath.normpath(text).lower()
    if engine_root:
        root = posixpath.normpath(str(engine_root).strip().replace("\\", "/")).lower().rstrip("/")
        return normalized.startswith(f"{root}/assets/")
    return "/assets/" in f"/{normalized}"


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


# A value a file name doesn't know yet, in validation patterns.
_ANY_TOKEN_PATTERN = r"[A-Za-z0-9][A-Za-z0-9_-]*"


def collection_filename_token(collection_name: Optional[str]) -> str:
    """Turn an export collection name into a file-name token: the ``{collection}`` value.

    Drops Blender's numeric suffix (".001") and a leading "EXP_" prefix, and
    replaces spaces with underscores: "EXP_Battery Pack.001" -> "Battery_Pack".
    """
    token = re.sub(r"\.\d{3}$", "", str(collection_name or "").strip())
    if token.upper().startswith("EXP_"):
        token = token[len("EXP_"):]
    return token.strip().replace(" ", "_")


def _file_name_parts(asset_type, part_kind, metadata, collection=None):
    """The applying template's parts with each field's token ('' when empty), or None."""
    template = project_domain.file_name_template(asset_type, part_kind)
    if not template:
        return None

    def token(field):
        if field == "part":
            return _token(project_domain.part_kind_label(asset_type, part_kind)) if part_kind else ""
        if field == "collection":
            return collection_filename_token(collection)
        raw = metadata.get(field)
        if raw is None or str(raw).strip() == "":
            return ""
        if project_domain.definition(field):
            return _token(project_domain.display_value(field, raw))
        return _token(raw)

    def resolve(parts):
        resolved = []
        for kind, value in parts:
            if kind == "field":
                resolved.append(("field", value, token(value)))
            elif kind == "optional":
                fields = [field for inner_kind, field in value if inner_kind == "field"]
                excluded = any(project_domain.field_excluded(asset_type, field, metadata) for field in fields)
                resolved.append(("optional", resolve(value), excluded))
            else:
                resolved.append(("text", value, None))
        return resolved

    return resolve(project_config.parse_file_name_template(template))


def _missing_label(field: str) -> str:
    if field == "part":
        return "Part"
    if field == "collection":
        return "Collection"
    return _token(project_domain.field_label(field)) or "Value"


def _file_name_segments(parts) -> list:
    """The rendered file name as ``(text, field or None)`` pieces, without the groups that are left out."""
    out = []
    for kind, value, extra in parts:
        if kind == "text":
            out.append((value, None))
        elif kind == "field":
            out.append((extra or _missing_label(value), value))
        else:
            inner_filled = all(token for inner_kind, _, token in value if inner_kind == "field")
            if inner_filled and not extra:
                out.extend(_file_name_segments(value))
    return out


def _render_file_name(parts) -> str:
    return "".join(text for text, _ in _file_name_segments(parts))


def _file_name_regex(parts) -> str:
    out = []
    for kind, value, extra in parts:
        if kind == "text":
            out.append(re.escape(value))
        elif kind == "field":
            out.append(re.escape(extra) if extra else _ANY_TOKEN_PATTERN)
        elif not extra:
            inner = _file_name_regex(value)
            inner_filled = all(token for inner_kind, _, token in value if inner_kind == "field")
            out.append(inner if inner_filled else f"(?:{inner})?")
    return "".join(out)


def section_from_collection_name(asset_type: Optional[str], part_kind: Optional[str], collection_name: Optional[str]) -> str:
    """The section an export collection stands for: its name without ``EXP_``, ``.001`` and the part kind.

    "EXP_Deck_01_Bridge.001" and "EXP_01_Bridge" are both "01_Bridge" for a
    part kind labelled Deck.
    """
    token = "_".join(piece for piece in collection_filename_token(collection_name).split("_") if piece)
    for prefix in (_token(project_domain.part_kind_label(asset_type, part_kind)), part_kind or ""):
        if prefix and token.upper().startswith(f"{prefix.upper()}_"):
            return token[len(prefix) + 1:]
    return token


# The fields that tell one asset's parts apart in their file names.
PART_TOKEN_FIELDS = ("part", "section", "collection")


def part_token(asset_type: Optional[str], part_kind: Optional[str], collection_name: str, metadata: Optional[dict] = None) -> str:
    """The token the engine package knows an exported part by.

    It is the part of the file name from the first to the last of ``{part}``,
    ``{section}`` and ``{collection}`` in the ``fileNameTemplate``: "Deck_01_Bridge"
    for ``Model_{name}_{part}_{section}``. Without a template the file is named
    after the collection, and so is the token.
    """
    values = dict(metadata or {})
    values["section"] = section_from_collection_name(asset_type, part_kind, collection_name)
    parts = _file_name_parts(asset_type, part_kind, values, collection_name)
    segments = _file_name_segments(parts) if parts else []
    marked = [index for index, (_, field) in enumerate(segments) if field in PART_TOKEN_FIELDS]
    if not marked:
        return collection_filename_token(collection_name)
    return "".join(text for text, _ in segments[marked[0]: marked[-1] + 1])


def expected_filename(
    asset_type: Optional[str],
    part_kind: Optional[str] = None,
    *,
    faction: Optional[str] = None,
    name: Optional[str] = None,
    role: Optional[str] = None,
    standard: Optional[str] = None,
    section: Optional[str] = None,
    metadata: Optional[dict] = None,
    collection: Optional[str] = None,
    bulk: bool = False,
) -> str:
    """Suggested file name (no extension) for an asset.

    From the ``fileNameTemplate`` of the part kind, else of the asset type
    (see the schema): placeholders get the value's display name with spaces
    removed, ``{part}`` the part kind's label, ``{collection}`` the export
    collection's name (``collection_filename_token``), and an empty value the
    field's label (``Faction``). A ``[group]`` is left out when one of its fields is
    empty or its ``conditionalMetadata`` condition doesn't hold.

    Without a template, single export suggests the name and bulk export ''
    (the panel then uses the collection's own name), so bulk items don't share
    one file name.
    """
    asset_type, part_kind = project_domain.normalize_asset_type(asset_type, part_kind)
    values = _metadata(faction, role, standard, name, section, metadata)
    parts = _file_name_parts(asset_type, part_kind, values, collection)
    if parts is None:
        return "" if bulk else _token(name)
    return _render_file_name(parts)


def file_name_pattern(
    asset_type: Optional[str],
    part_kind: Optional[str] = None,
    *,
    faction: Optional[str] = None,
    name: Optional[str] = None,
    role: Optional[str] = None,
    standard: Optional[str] = None,
    section: Optional[str] = None,
    metadata: Optional[dict] = None,
    collection: Optional[str] = None,
) -> Optional[str]:
    """Regex (anchored) for file names that follow the applying ``fileNameTemplate``, or None.

    Filled fields must match exactly; an empty field matches any token, and a
    group with an empty field may be present or not.
    """
    asset_type, part_kind = project_domain.normalize_asset_type(asset_type, part_kind)
    values = _metadata(faction, role, standard, name, section, metadata)
    parts = _file_name_parts(asset_type, part_kind, values, collection)
    if parts is None:
        return None
    return f"^{_file_name_regex(parts)}$"


def generate_bulk_expected_filename(
    asset_type: str,
    part_kind: str,
    *,
    faction: Optional[str] = None,
    name: Optional[str] = None,
    role: Optional[str] = None,
    standard: Optional[str] = None,
    section: Optional[str] = None,
    metadata: Optional[dict] = None,
    collection: Optional[str] = None,
) -> str:
    """Return the suggested bulk export file name, without extension; '' when the config has none.

    ``collection`` is the export item's collection name (or the .blend file's
    name for loose objects), for ``{collection}``.
    """
    return expected_filename(
        asset_type,
        part_kind,
        faction=faction,
        name=name,
        role=role,
        standard=standard,
        section=section,
        metadata=metadata,
        collection=collection,
        bulk=True,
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
