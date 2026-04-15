"""
Common constants and utility functions for space1_unity_export.
"""

# Example: Move these from operators.py
_PART_KIND_PREFIXES = {
    "HULL": "Hull_",
    "MODULE": "Module_",
    "DOCK": "Dock_",
    "DECK": "Deck_",
    "PROP": "Prop_",
    # ... add other part kinds as needed ...
}

def _sanitize_collection_token(name: str) -> str:
    # Implement the actual sanitization logic here
    return name.replace(" ", "_")

def _strip_blender_numeric_suffix(name: str) -> str:
    # Remove Blender's .001, .002, etc. suffixes
    import re
    return re.sub(r"\.\d{3}$", "", name)
