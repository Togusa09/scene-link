"""
Preferences for the SceneLink Publisher Blender plugin.
Handles add-on settings like Unity project path auto-detection.
"""

import bpy
import json
import os
from . import path_utils
from . import logging_utils
from . import asset_type_config_io
from . import constants

logger = logging_utils.get_logger("Space1")

ENV_UNITY_PROJECT_PATH = "SCENELINK_UNITY_PROJECT_PATH"
# Legacy name, still honoured so existing setups keep working.
LEGACY_ENV_UNITY_PROJECT_PATH = "SPACE1_UNITY_PROJECT_PATH"


def _env_unity_project_path() -> str:
    """Return the Unity project path from the environment, preferring the current name."""
    return (os.getenv(ENV_UNITY_PROJECT_PATH) or os.getenv(LEGACY_ENV_UNITY_PROJECT_PATH) or "").strip()


def _addon_module_name() -> str:
    """Return top-level package name for this add-on."""
    return (__package__ or __name__).split(".")[0]


def _get_addon_preferences(context: bpy.types.Context):
    """Safely resolve add-on preferences even if package naming differs."""
    addons = getattr(context.preferences, "addons", {})
    module_name = _addon_module_name()

    addon_entry = addons.get(module_name)
    if addon_entry:
        return addon_entry.preferences

    # Fallback for unusual installation names.
    for key, addon in addons.items():
        if key.endswith(module_name):
            return addon.preferences

    return None


def _safe_expand_state(raw_value: str) -> dict:
    """Parse the schema tree expand state JSON safely."""
    if not raw_value:
        return {}
    try:
        data = json.loads(raw_value)
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_expand_state(prefs, state: dict) -> None:
    """Persist schema tree expand state as compact JSON."""
    prefs.schema_tree_expand_state = json.dumps(state, separators=(",", ":"), sort_keys=True)


def _stringify_schema_value(value) -> str:
    """Format scalar schema values for the tree UI."""
    if isinstance(value, bool):
        return "True" if value else "False"
    if value is None:
        return "null"
    return str(value)


def _append_schema_tree_value(items, state: dict, node_id: str, parent_id: str, label: str, value, depth: int) -> None:
    """Append a nested schema value to the tree list."""
    if isinstance(value, dict):
        expanded = bool(state.get(node_id, True))
        item = items.add()
        item.node_id = node_id
        item.parent_id = parent_id
        item.label = label
        item.value = ""
        item.node_kind = "SECTION"
        item.depth = depth
        item.has_children = bool(value)
        item.is_expanded = expanded

        if not expanded:
            return

        for child_key, child_value in value.items():
            child_label = child_key
            if isinstance(child_value, dict):
                descriptor = child_value.get("name") or child_value.get("label")
                if descriptor and descriptor != child_key:
                    child_label = f"{child_key} ({descriptor})"
            _append_schema_tree_value(
                items,
                state,
                f"{node_id}/{child_key}",
                node_id,
                child_label,
                child_value,
                depth + 1,
            )
        return

    if isinstance(value, list):
        expanded = bool(state.get(node_id, True))
        item = items.add()
        item.node_id = node_id
        item.parent_id = parent_id
        item.label = label
        item.value = f"[{len(value)}]"
        item.node_kind = "SECTION"
        item.depth = depth
        item.has_children = bool(value)
        item.is_expanded = expanded

        if not expanded:
            return

        for index, entry in enumerate(value):
            _append_schema_tree_value(
                items,
                state,
                f"{node_id}/{index}",
                node_id,
                f"[{index}]",
                entry,
                depth + 1,
            )
        return

    item = items.add()
    item.node_id = node_id
    item.parent_id = parent_id
    item.label = label
    item.value = _stringify_schema_value(value)
    item.node_kind = "VALUE"
    item.depth = depth
    item.has_children = False
    item.is_expanded = False


def _refresh_schema_tree(prefs) -> None:
    """Rebuild the visible schema tree rows from constants.BULK_ASSET_SCHEMAS."""
    state = _safe_expand_state(getattr(prefs, "schema_tree_expand_state", ""))
    items = prefs.schema_tree_items
    items.clear()

    bulk_asset_schemas = getattr(constants, "BULK_ASSET_SCHEMAS", None)
    if not isinstance(bulk_asset_schemas, dict) or not bulk_asset_schemas:
        logger.debug("No BULK_ASSET_SCHEMAS registry found; schema tree will be empty.")
        if prefs.schema_tree_index >= len(items):
            prefs.schema_tree_index = max(0, len(items) - 1)
        return

    logger.debug(f"Schema tree source: BULK_ASSET_SCHEMAS ({len(bulk_asset_schemas)} top-level sections).")

    for section_key, section_value in bulk_asset_schemas.items():
        _append_schema_tree_value(
            items,
            state,
            f"schema:{section_key}",
            "",
            section_key,
            section_value,
            0,
        )

    if prefs.schema_tree_index >= len(items):
        prefs.schema_tree_index = max(0, len(items) - 1)


class SCENELINK_SchemaTreeItem(bpy.types.PropertyGroup):
    """UI row model used to approximate a collapsible schema tree via UIList."""

    node_id: bpy.props.StringProperty(name="Node ID")
    parent_id: bpy.props.StringProperty(name="Parent ID")
    label: bpy.props.StringProperty(name="Label")
    value: bpy.props.StringProperty(name="Value")
    node_kind: bpy.props.EnumProperty(
        name="Node Kind",
        items=[
            ("SECTION", "Section", "Nested schema section node"),
            ("VALUE", "Value", "Scalar schema leaf node"),
        ],
        default="VALUE",
    )
    depth: bpy.props.IntProperty(name="Depth", default=0, min=0)
    has_children: bpy.props.BoolProperty(name="Has Children", default=False)
    is_expanded: bpy.props.BoolProperty(name="Expanded", default=False)


class SCENELINK_OT_toggle_schema_tree_node(bpy.types.Operator):
    """Toggle schema node expand/collapse state for preferences tree."""

    bl_idname = "scenelink.toggle_schema_tree_node"
    bl_label = "Toggle Schema Tree Node"
    bl_options = {"INTERNAL"}

    node_id: bpy.props.StringProperty(name="Node ID")

    def execute(self, context):
        prefs = _get_addon_preferences(context)
        if not prefs:
            self.report({"ERROR"}, "Could not access add-on preferences")
            return {"CANCELLED"}
        state = _safe_expand_state(prefs.schema_tree_expand_state)
        state[self.node_id] = not bool(state.get(self.node_id, True))
        _write_expand_state(prefs, state)
        _refresh_schema_tree(prefs)
        return {"FINISHED"}


class SCENELINK_UL_schema_tree(bpy.types.UIList):
    """UIList-based approximation of a collapsible tree for bulk asset schemas."""

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        if self.layout_type not in {"DEFAULT", "COMPACT"}:
            layout.alignment = "LEFT"
            layout.label(text=item.label)
            return

        row = layout.row(align=True)
        for _ in range(int(item.depth)):
            row.label(text="", icon="BLANK1")

        if item.has_children:
            op = row.operator(
                "scenelink.toggle_schema_tree_node",
                text="",
                icon="TRIA_DOWN" if item.is_expanded else "TRIA_RIGHT",
                emboss=False,
            )
            op.node_id = item.node_id
            row.label(text=item.label, icon="OUTLINER_COLLECTION")
        else:
            row.label(text="", icon="BLANK1")
            row.label(text=f"{item.label}: {item.value}", icon="DOT")


class SCENELINK_AddonPreferences(bpy.types.AddonPreferences):
    """Add-on preferences panel"""

    bl_idname = _addon_module_name()


    unity_project_path: bpy.props.StringProperty(
        name="Unity Project Path",
        description="Root folder of the Unity project",
        subtype='DIR_PATH',
        default=""
    )

    log_level: bpy.props.EnumProperty(
        name="Log Level",
        description="Set the logging verbosity for the Space1 add-on",
        items=[
            ('DEBUG', "Debug", "Show all debug logs"),
            ('INFO', "Info", "Show informational messages only"),
            ('WARNING', "Warning", "Show warnings and errors only"),
            ('ERROR', "Error", "Show errors only"),
        ],
        default='INFO'
    )

    use_synthetic_root_for_hull_exports: bpy.props.BoolProperty(
        name="Use Synthetic Root For Hull Exports",
        description=(
            "When enabled, spacecraft HULL exports with multiple top-level objects are parented "
            "to a temporary *_Root Empty during FBX export"
        ),
        default=True,
    )

    schema_tree_items: bpy.props.CollectionProperty(type=SCENELINK_SchemaTreeItem)
    schema_tree_index: bpy.props.IntProperty(name="Schema Tree Index", default=0)
    schema_tree_expand_state: bpy.props.StringProperty(name="Schema Tree Expand State", default="")

    def draw(self, context):
        """Draw preferences panel"""
        layout = self.layout

        # Title
        layout.label(text="SceneLink Publisher Settings", icon="PREFERENCES")
        layout.separator()

        # Project Path Section
        layout.label(text="Project Path Configuration", icon="FILE_FOLDER")
        row = layout.row()
        row.label(text="Unity Project Root:")
        row.prop(self, "unity_project_path", text="")
        row = layout.row()
        row.operator("scenelink.detect_unity_project", text="Auto-Detect", icon="FILE_REFRESH")

        env_override = _env_unity_project_path()
        if env_override:
            layout.label(text=f"Env override detected: {ENV_UNITY_PROJECT_PATH}", icon="INFO")

        # Status label
        if self.unity_project_path:
            if os.path.isdir(self.unity_project_path):
                layout.label(text="✓ Path exists", icon="CHECKMARK")
                models_path = os.path.join(self.unity_project_path, "Assets", "_Game", "Models")
                splicing_path = os.path.join(self.unity_project_path, "Assets", "_Game", "Splicing")
                if os.path.isdir(models_path):
                    layout.label(text="✓ Assets/_Game/Models found", icon="CHECKMARK")
                else:
                    layout.label(text="⚠ Assets/_Game/Models not found", icon="ERROR")
                if os.path.isdir(splicing_path):
                    layout.label(text="✓ Assets/_Game/Splicing found", icon="CHECKMARK")
                else:
                    layout.label(text="⚠ Assets/_Game/Splicing not found", icon="ERROR")
            else:
                layout.label(text="✗ Path does not exist", icon="X")
        else:
            layout.label(text="No path configured", icon="BLANK1")
        layout.separator()

        # Log Level Section (always visible)
        layout.label(text="Logging", icon="CONSOLE")
        layout.prop(self, "log_level", text="Log Level")
        layout.label(text="Set to 'Debug' for detailed logs when diagnosing issues.", icon="INFO")
        layout.separator()

        # Export behavior toggles
        layout.label(text="Export Behavior", icon="SETTINGS")
        layout.prop(self, "use_synthetic_root_for_hull_exports")
        layout.label(
            text="Disable for testing if Hull children import with unexpected rotations.",
            icon="INFO",
        )
        layout.separator()

        # Asset Type Configuration section
        layout.label(text="Asset Type Configuration", icon="PRESET")
        row = layout.row(align=True)
        row.operator("scenelink.export_asset_type_config", text="Export Config", icon="EXPORT")
        import_row = row.row(align=True)
        import_row.enabled = False
        import_row.operator("scenelink.import_asset_type_config", text="Import Config", icon="IMPORT")

        _refresh_schema_tree(self)
        tree_box = layout.box()
        tree_box.label(text="Asset Schema Hierarchy", icon="OUTLINER")
        tree_box.label(text="Displaying BULK_ASSET_SCHEMAS metadata definitions and asset types", icon="INFO")
        tree_row = tree_box.row()
        tree_row.template_list(
            "SCENELINK_UL_schema_tree",
            "asset_schema_tree",
            self,
            "schema_tree_items",
            self,
            "schema_tree_index",
            rows=8,
        )
        layout.separator()

        # Info box
        box = layout.box()
        box.label(text="How to use:", icon="INFO")
        box.label(text="1. Set or auto-detect the Unity project path above")
        box.label(text="2. In 3D Viewport, open the SceneLink panel")
        box.label(text="3. Select asset type and fill metadata")
        box.label(text="4. path auto-generates; adjust if needed")
        box.label(text="5. Click 'Export to Unity'")

class SCENELINK_OT_export_asset_type_config(bpy.types.Operator):
    """Export BULK_ASSET_SCHEMAS to a JSON file."""
    bl_idname = "scenelink.export_asset_type_config"
    bl_label = "Export Asset Type Config"
    bl_options = {"REGISTER"}

    filepath: bpy.props.StringProperty(
        name="File Path",
        description="Path to write the BULK_ASSET_SCHEMAS JSON file",
        subtype="FILE_PATH",
        default="bulk_asset_schemas.json",
    )
    filter_glob: bpy.props.StringProperty(default="*.json", options={"HIDDEN"})

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        try:
            cfg = asset_type_config_io.build_bulk_asset_schema_export(constants)
            asset_type_config_io.export_config(cfg, self.filepath)
            self.report({"INFO"}, f"BULK_ASSET_SCHEMAS exported to: {self.filepath}")
            logger.info(f"BULK_ASSET_SCHEMAS exported to: {self.filepath}")
        except OSError as exc:
            self.report({"ERROR"}, f"Export failed: {exc}")
            logger.error(f"Asset type config export failed: {exc}")
            return {"CANCELLED"}
        return {"FINISHED"}


class SCENELINK_OT_import_asset_type_config(bpy.types.Operator):
    """Import is currently disabled for asset type configuration."""
    bl_idname = "scenelink.import_asset_type_config"
    bl_label = "Import Asset Type Config"
    bl_options = {"REGISTER"}

    filepath: bpy.props.StringProperty(
        name="File Path",
        description="Path to the asset type config JSON file to import",
        subtype="FILE_PATH",
    )
    filter_glob: bpy.props.StringProperty(default="*.json", options={"HIDDEN"})

    def invoke(self, context, event):
        self.report({"WARNING"}, "Import is currently disabled.")
        return {"CANCELLED"}

    def execute(self, context):
        self.report({"WARNING"}, "Import is currently disabled.")
        return {"CANCELLED"}


class SCENELINK_OT_detect_unity_project(bpy.types.Operator):
    """Operator to auto-detect Unity project path"""
    bl_idname = "scenelink.detect_unity_project"
    bl_label = "Auto-Detect Unity Project"
    bl_options = {"REGISTER"}

    def execute(self, context):
        """Auto-detect Unity project root"""
        prefs = _get_addon_preferences(context)
        if not prefs:
            self.report({"ERROR"}, "Could not access add-on preferences. Re-enable add-on and try again.")
            return {"CANCELLED"}
        
        # Try to auto-detect from current blend file location
        bpy_file_path = bpy.data.filepath or os.getcwd()
        detected_path = path_utils.find_unity_project_root(bpy_file_path)
        
        if detected_path:
            prefs.unity_project_path = detected_path
            logger.info(f"Auto-detected Unity project: {detected_path}")
            self.report({"INFO"}, f"Detected: {detected_path}")
        else:
            logger.warning(f"Could not auto-detect Unity project from: {bpy_file_path}")
            self.report({"WARNING"}, "Could not auto-detect Unity project. Please set manually.")
        
        return {"FINISHED"}



        # Log Level Section
        layout.label(text="Logging", icon="CONSOLE")
        layout.prop(self, "log_level", text="Log Level")
        layout.label(text="Set to 'Debug' for detailed logs when diagnosing issues.", icon="INFO")
def get_unity_project_path(context: bpy.types.Context) -> str:
    """
    Get the Unity project path from add-on preferences.
    Falls back to auto-detection if not set.
    
    Args:
        context: bpy.types.Context
    
    Returns:
        Path to Unity project root, or empty string if not found
    """
    prefs = _get_addon_preferences(context)
    if prefs and prefs.unity_project_path:
        return prefs.unity_project_path

    # Optional global override outside blend-file metadata.
    env_path = _env_unity_project_path()
    if env_path and os.path.isdir(env_path):
        return env_path
    
    # Fall back to auto-detection
    bpy_file_path = bpy.data.filepath or os.getcwd()
    detected = path_utils.find_unity_project_root(bpy_file_path)
    if detected:
        return detected

    # Additional fallback: detect relative to add-on installation path.
    addon_dir = os.path.dirname(__file__)
    detected = path_utils.find_unity_project_root(addon_dir)
    return detected or ""


def get_use_synthetic_root_for_hull_exports(context: bpy.types.Context) -> bool:
    """Return preference toggle for synthetic root creation on spacecraft hull exports."""
    prefs = _get_addon_preferences(context)
    if prefs is None:
        return True
    return bool(getattr(prefs, "use_synthetic_root_for_hull_exports", True))


def register():
    """Register preferences classes"""
    logger.debug("Registering preferences...")
    bpy.utils.register_class(SCENELINK_SchemaTreeItem)
    bpy.utils.register_class(SCENELINK_OT_toggle_schema_tree_node)
    bpy.utils.register_class(SCENELINK_UL_schema_tree)
    bpy.utils.register_class(SCENELINK_AddonPreferences)
    bpy.utils.register_class(SCENELINK_OT_export_asset_type_config)
    bpy.utils.register_class(SCENELINK_OT_import_asset_type_config)
    bpy.utils.register_class(SCENELINK_OT_detect_unity_project)
    logger.debug("Preferences registered")


def unregister():
    """Unregister preferences classes"""
    logger.debug("Unregistering preferences...")
    bpy.utils.unregister_class(SCENELINK_OT_detect_unity_project)
    bpy.utils.unregister_class(SCENELINK_OT_import_asset_type_config)
    bpy.utils.unregister_class(SCENELINK_OT_export_asset_type_config)
    bpy.utils.unregister_class(SCENELINK_AddonPreferences)
    bpy.utils.unregister_class(SCENELINK_UL_schema_tree)
    bpy.utils.unregister_class(SCENELINK_OT_toggle_schema_tree_node)
    bpy.utils.unregister_class(SCENELINK_SchemaTreeItem)
    logger.debug("Preferences unregistered")
