"""Helpers for building Blender FBX export settings.

The goal is to keep operator code focused on export policy, while this module
handles the repetitive adapter logic required by Blender's FBX API surface.
"""


def build_export_settings(base_settings, valid_props, filepath, **overrides):
    """Return FBX settings filtered to Blender's supported properties.

    Args:
        base_settings: Base export settings dict to start from.
        valid_props: Iterable of valid FBX operator property names.
        filepath: Export file path to always preserve.
        overrides: Optional property overrides such as use_selection or
            use_active_collection.

    Returns:
        tuple[dict, list[str]]: (filtered_settings, dropped_keys)
    """
    settings = dict(base_settings or {})
    settings["filepath"] = filepath

    valid_props = set(valid_props or settings.keys())
    for key, value in overrides.items():
        if value is None:
            continue
        if key in valid_props:
            settings[key] = value

    dropped_keys = [key for key in settings.keys() if key not in valid_props]
    filtered = {key: value for key, value in settings.items() if key in valid_props}
    filtered["filepath"] = filepath
    return filtered, dropped_keys
