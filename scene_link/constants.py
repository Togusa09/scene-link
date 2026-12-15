"""
Constants for the SceneLink Publisher Blender plugin: FBX export settings and
plugin metadata.

The project domain (asset types, part kinds, metadata values, path templates,
custom property prefixes) is not defined here. It comes from the project
config, ``scenelink.config.json``; see ``project_domain``.
"""

# FBX Export Settings (matching blender-export-standard.md)
FBX_EXPORT_SETTINGS = {
    "use_mesh": True,
    "use_armature": True,
    "use_animation": True,
    "use_material": True,
    "use_triangles": False,
    "use_custom_properties": True,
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
    "doc_url": "https://github.com/Togusa09/scene-link#readme",
    "tracker_url": "",
    "support": "COMMUNITY",
    "category": "Import-Export",
}


# Plugin version
__version__ = "3.0.0"
