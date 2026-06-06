"""
Constants for the SceneLink Publisher Blender plugin.
Defines asset types, factions, roles, and FBX export settings.
"""

# Asset Types for UI dropdown
ASSET_TYPES = {
    "GENERAL": "General Model",
    "SPACECRAFT": "Spacecraft",
    "SPLICING_CONNECTOR": "Splicing Connector",
    "PLUG": "Plug (Splicing)",
    "SOCKET": "Socket (Splicing)",
    "CONTROL": "Control (Splicing)",
    "OTHER": "Other",
}

# Spacecraft part kinds
SPACECRAFT_PART_KINDS = {
    "HULL": "Hull",
    "DECK": "Deck",
    "MODULE": "Module",
    "BLOCKOUT": "Blockout",
    "COLLISION_INTERNAL": "Collision Internal",
    "COLLISION_EXTERNAL_LOFI": "Collision External LoFi",
    "COLLISION_EXTERNAL_HIFI": "Collision External HiFi",
    "MOVABLE_OBJECT": "Movable Object",
    "OTHER": "Other",
}

# Splicing Factions (in-fiction groupings used for path and naming)
FACTIONS = {
    "LEGACY": "Legacy",
    "ARES": "Ares",
    "CORP": "Corp",
}

# Legacy faction aliases migrated to canonical faction keys.
FACTION_ALIASES = {
    "NASA": "LEGACY",
}
# Legacy alias - kept for backward compatibility with existing code
FAMILIES = FACTIONS

# Splicing Roles
ROLES = {
    "CORE": "Core",
    "POWERHV": "PowerHV",
    "DATADIGITAL": "DataDigital",
    "CONTROLANALOG": "ControlAnalog",
    "SUITUMBILICAL": "SuitUmbilical",
}

# Corp connector standards
CORP_STANDARDS = {
    "SECURLINK": "SecureLink",
    "MANIFOLD": "Manifold",
    "HVDEADBOLT": "HVDeadbolt",
}

# ---------------------------------------------------------------------------
# Bulk export schema registry
# ---------------------------------------------------------------------------
# Declares shared metadata definitions plus, per asset type, the
# set of supported bulk export part kinds. Each part kind entry contains:
#   collection_path : slash-separated Blender collection names used to locate
#                     the collection for list-refresh inference and for
#                     targeting during export.  Always explicit; never
#                     auto-derived from the part kind name.
#   path_template   : output folder template with named {placeholders}.
#                     Placeholders are substituted with resolved display names
#                     (e.g. faction key -> FACTIONS[faction]).
#   path_template_corp (optional) : alternate template used when
#                     faction == "CORP" and standard is set.
#   requires_section (optional, bool) : part kind needs a named section value
#                     in the path/filename (e.g. Deck/Module).
#   export_children (optional, bool, default False) : when True the refresh
#                     walk registers each *child* of the located collection as
#                     a separate export item (spacecraft pattern: EXP_Deck
#                     contains EXP_01_Bridge, EXP_02_Hab, …). When False the
#                     located collection itself is the single export item
#                     (connector pattern: EXP_Plug is the export target).
BULK_ASSET_SCHEMAS: dict = {
    "metadata_definitions": {
        "faction": {
            "name": "Faction",
            "description": "Grouping faction used for bulk export paths and filenames.",
            "values": {
                "LEGACY": "Legacy",
                "ARES": "Ares",
                "CORP": "Corp",
            },
        },
        "role": {
            "name": "Role",
            "description": "Connector role used for bulk export paths and filenames.",
            "values": {
                "CORE": "Core",
                "POWERHV": "PowerHV",
                "DATADIGITAL": "DataDigital",
                "CONTROLANALOG": "ControlAnalog",
                "SUITUMBILICAL": "SuitUmbilical",
            },
        },
        "standard": {
            "name": "Standard",
            "description": "Optional Corp connector standard used in CORP bulk export paths and filenames.",
            "values": {
                "SECURLINK": "SecureLink",
                "MANIFOLD": "Manifold",
                "HVDEADBOLT": "HVDeadbolt",
            },
        },
    },
    "asset_types": {
        "SPACECRAFT": {
            "required_metadata": ["faction", "name"],
            "part_kinds": {
                "HULL": {
                    "label": "Hull",
                    "collection_path": "90_Export/EXP_Hull",
                    "path_template": "Assets/_Game/Spacecraft/{faction}/{name}/Models",
                        "requires_section": False,
                        "export_children": True,
                },
                "DECK": {
                    "label": "Deck",
                    "collection_path": "90_Export/EXP_Deck",
                    "path_template": "Assets/_Game/Spacecraft/{faction}/{name}/Models",
                        "requires_section": True,
                        "export_children": True,
                },
                "MODULE": {
                    "label": "Module",
                    "collection_path": "90_Export/EXP_Module",
                    "path_template": "Assets/_Game/Spacecraft/{faction}/{name}/Models",
                        "requires_section": True,
                        "export_children": True,
                },
                "BLOCKOUT": {
                    "label": "Blockout",
                    "collection_path": "90_Export/EXP_Blockout",
                    "path_template": "Assets/_Game/Spacecraft/{faction}/{name}/Models",
                        "requires_section": False,
                        "export_children": True,
                },
                "COLLISION_INTERNAL": {
                    "label": "Collision Internal",
                    "collection_path": "90_Export/EXP_Collision_Internal",
                    "path_template": "Assets/_Game/Spacecraft/{faction}/{name}/Models",
                        "requires_section": False,
                        "export_children": True,
                },
                "COLLISION_EXTERNAL_LOFI": {
                    "label": "Collision External LoFi",
                    "collection_path": "90_Export/EXP_Collision_External_LoFi",
                    "path_template": "Assets/_Game/Spacecraft/{faction}/{name}/Models",
                        "requires_section": False,
                        "export_children": True,
                },
                "COLLISION_EXTERNAL_HIFI": {
                    "label": "Collision External HiFi",
                    "collection_path": "90_Export/EXP_Collision_External_HiFi",
                    "path_template": "Assets/_Game/Spacecraft/{faction}/{name}/Models",
                        "requires_section": False,
                        "export_children": True,
                },
                "MOVABLE_OBJECT": {
                    "label": "Movable Object",
                    "collection_path": "90_Export/EXP_Movable",
                    "path_template": "Assets/_Game/Spacecraft/{faction}/{name}/Models",
                        "requires_section": False,
                        "export_children": True,
                },
            },
        },
        "SPLICING_CONNECTOR": {
            "required_metadata": ["faction", "role"],
            "conditional_metadata": {"standard": "faction == CORP"},
            "part_kinds": {
                "PLUG": {
                    "label": "Plug",
                    "collection_path": "90_Export/EXP_Plug",
                    "path_template": "Assets/_Game/Splicing/Factions/{faction}/{role}/Models",
                    "path_template_corp": "Assets/_Game/Splicing/Factions/{faction}/{standard}/{role}/Models",
                },
                "SOCKET": {
                    "label": "Socket",
                    "collection_path": "90_Export/EXP_Socket",
                    "path_template": "Assets/_Game/Splicing/Factions/{faction}/{role}/Models",
                    "path_template_corp": "Assets/_Game/Splicing/Factions/{faction}/{standard}/{role}/Models",
                },
            },
        },
    },
}

# Asset types that are splicing-aware (require Faction/Role selection)
SPLICING_ASSET_TYPES = {"SPLICING_CONNECTOR", "PLUG", "SOCKET", "CONTROL"}

# All typed exports that require Name + Faction metadata
TYPED_ASSET_TYPES = SPLICING_ASSET_TYPES | {"SPACECRAFT"}

# Quick-export types: Name and Faction are not required
QUICK_EXPORT_TYPES = {"GENERAL", "OTHER"}

# FBX Export Settings (matching blender-export-standard.md)
FBX_EXPORT_SETTINGS = {
    "use_mesh": True,
    "use_armature": True,
    "use_animation": True,
    "use_material": True,
    "use_triangles": False,
    "use_custom_properties": False,
    "add_leaf_bones": False,
    "primary_bone_axis": "Y",
    "secondary_bone_axis": "X",
    "use_armature_deform_only": False,
    "armature_nodetype": "NULL",
    "use_smoothing": False,
    "use_smooth_groups": False,
    "use_edge_split": False,
    "use_tspace": True,
    "use_triangles": False,
    "use_constinv": False,
    "use_envelop": False,
    "use_bake_animation": False,
    "use_metadata": True,
    "path_mode": "AUTO",
    "embed_textures": False,
    "axis_forward": "-Y",
    "axis_up": "Z",
    "there_can_be_only_one": False,
    "use_anim": True,
    "use_anim_action_all": True,
    "use_default_deform": True,
    "bake_anim_use_all_bones": False,
    "bake_anim_use_nla_strips": True,
    "bake_anim_use_all_actions": True,
    "bake_anim_force_startend_keying": False,
    "bake_anim_step": 1,
    "bake_anim_simplify_factor": 1,
    "use_batch_mode": False,
    "use_batch_own_dir": True,
    "batch_mode": "OFF",
    "use_anim_optimize": False,
    "anim_optimize_precision": 6,
    "use_rotated_shape_key_export": False,
    "deformed_bones_action_invert": False,
    "include_leaf_bones": False,
    "use_visible": True,  # Limit to visible objects - will be set dynamically
    "use_active_collection": False,
    "global_scale": 1.0,
    "apply_scalings": "FBX_ALL",
    "forward_axis": "NEGATIVE_Y",
    "up_axis": "Z",
}

# Plugin metadata
BL_INFO = {
    "name": "SceneLink Publisher",
    "blender": (5, 0, 0),  # Min Blender version
    "author": "Anarks2",
    "version": (2, 1, 0),
    "location": "File > Export > SceneLink FBX (.fbx)",
    "description": "Blender-driven asset publishing with metadata validation and auto-path generation",
    "warning": "",
    "doc_url": "https://github.com/Space1Team/Space1/blob/main/Documentation/Technical/blender-export-standard.md",
    "tracker_url": "",
    "support": "COMMUNITY",
    "category": "Import-Export",
}


# Plugin version
__version__ = "3.0.0"

# Custom property keys for metadata persistence
CUSTOM_PROPS = {
    "asset_type": "scenelink_asset_type",
    "name": "scenelink_name",              # canonical - shared asset name (replaces ship_name)
    "faction": "scenelink_faction",        # canonical - grouping faction (replaces family)
    "family": "scenelink_family",          # legacy alias - fallback on load
    "standard": "scenelink_standard",
    "role": "scenelink_role",
    "ship_name": "scenelink_ship_name",    # legacy alias - fallback on load
    "ship_part_kind": "scenelink_ship_part_kind",
    "ship_section": "scenelink_ship_section",
    "template_ship_name": "scenelink_template_ship_name",
    "template_deck_count": "scenelink_template_deck_count",
    "template_deck_names": "scenelink_template_deck_names",
    "template_include_splicing_markers": "scenelink_template_include_splicing_markers",
    "template_seed_exports": "scenelink_template_seed_exports",
    "template_create_blockout": "scenelink_template_create_blockout",
    "template_connector_base_name": "scenelink_template_connector_base_name",
    "template_connector_count": "scenelink_template_connector_count",
    "template_connector_pin_count": "scenelink_template_connector_pin_count",
    "show_bulk_scaffolding": "scenelink_show_bulk_scaffolding",
    "export_path": "scenelink_export_path",
    "limit_visible": "scenelink_limit_visible",
    "plugin_version": "scenelink_plugin_version",
}

# Legacy key map kept for backwards-compatible reads from older .blend files.
LEGACY_CUSTOM_PROPS = {
    "asset_type": "space1_asset_type",
    "name": "space1_name",
    "faction": "space1_faction",
    "family": "space1_family",
    "standard": "space1_standard",
    "role": "space1_role",
    "ship_name": "space1_ship_name",
    "ship_part_kind": "space1_ship_part_kind",
    "ship_section": "space1_ship_section",
    "template_ship_name": "space1_template_ship_name",
    "template_deck_count": "space1_template_deck_count",
    "template_deck_names": "space1_template_deck_names",
    "template_include_splicing_markers": "space1_template_include_splicing_markers",
    "template_seed_exports": "space1_template_seed_exports",
    "template_create_blockout": "space1_template_create_blockout",
    "template_connector_base_name": "space1_template_connector_base_name",
    "template_connector_count": "space1_template_connector_count",
    "template_connector_pin_count": "space1_template_connector_pin_count",
    "export_path": "space1_export_path",
    "limit_visible": "space1_limit_visible",
    "plugin_version": "space1_plugin_version",
}
