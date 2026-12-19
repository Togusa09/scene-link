"""
Preferences for the SceneLink Publisher Blender plugin.
Handles add-on settings: the project config file (``scenelink.config.json``)
and the Unity project path, with auto-detection for both.

The project config is loaded when the add-on registers, when a .blend file
opens, and when the config path changes. See ``project_domain``.
"""

import bpy
import json
import os
from . import path_utils
from . import logging_utils
from . import metadata_props
from . import project_config
from . import project_domain

logger = logging_utils.get_logger("SceneLink")

ENV_UNITY_PROJECT_PATH = "SCENELINK_UNITY_PROJECT_PATH"
# Legacy name, still honoured so existing setups keep working.
LEGACY_ENV_UNITY_PROJECT_PATH = "SPACE1_UNITY_PROJECT_PATH"


def _env_config_path() -> str:
    return (os.getenv(project_domain.ENV_CONFIG_PATH) or "").strip()


def _blend_path() -> str:
    try:
        return bpy.data.filepath or ""
    except AttributeError:  # bpy.data is restricted while add-ons register
        return ""


def get_config_path(context=None) -> tuple:
    """Return ``(path, how)`` of the project config to use; ``('', '')`` if none."""
    prefs = _get_addon_preferences(context or bpy.context)
    preference_path = bpy.path.abspath(prefs.config_path) if prefs and prefs.config_path else ""
    return project_domain.resolve_config_path(preference_path, _env_config_path(), _blend_path())


_config_how = ""
_config_loaded = ("", "")  # get_config_path() at the last reload


def config_how() -> str:
    """How the config in use was chosen: 'auto-detected', 'preferences', the variable name, or ''."""
    return _config_how


def reload_project_config(context=None) -> list:
    """Load the project config (or the generic default). Returns its errors."""
    global _config_how, _config_loaded
    path, how = get_config_path(context)
    _config_loaded = (path, how)
    _config_how = how if path else ""
    if not path:
        project_domain.use_default()
        logger.info("No project config found; using the generic default config.")
        return []
    try:
        project_domain.load(path)
    except project_config.ConfigValidationError as exc:
        logger.error(f"Project config ({how}) could not be loaded: {path}")
        for error in exc.errors:
            logger.error(f"  {error}")
        return exc.errors
    logger.info(f"Loaded project config ({how}): {path}")
    for note in project_domain.notes():
        logger.warning(note)
    return []


def _on_config_path_changed(self, context):
    reload_project_config(context)


def migrate_scenes() -> int:
    """Rewrite legacy asset types (e.g. PLUG) on every scene. Returns the count changed."""
    changed = 0
    try:
        scenes = list(bpy.data.scenes)
    except AttributeError:
        return 0
    for scene in scenes:
        try:
            if metadata_props.migrate_scene(scene):
                changed += 1
                logger.info(f"Migrated legacy asset type on scene '{scene.name}'.")
        except Exception as exc:
            logger.warning(f"Could not migrate metadata on scene '{getattr(scene, 'name', '?')}': {exc}")
    return changed


@bpy.app.handlers.persistent
def _on_load_post(*_args):
    reload_project_config()
    migrate_scenes()


def config_changed_since_load(context=None) -> bool:
    """True when the config the open file should use isn't the one last loaded.

    Saving a new or moved file into a project changes which config is found
    above it.
    """
    return get_config_path(context) != _config_loaded


@bpy.app.handlers.persistent
def _on_save_post(*_args):
    if config_changed_since_load():
        reload_project_config()


def _deferred_initial_load():
    reload_project_config()
    return None  # run once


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
    """Rebuild the visible tree rows from the active project config, section by section."""
    state = _safe_expand_state(getattr(prefs, "schema_tree_expand_state", ""))
    items = prefs.schema_tree_items
    items.clear()

    config = project_domain.active()
    for section_key, section_value in config.items():
        if section_key == "$schema":
            continue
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


    config_path: bpy.props.StringProperty(
        name="Project Config",
        description=(
            "Fallback scenelink.config.json, for .blend files with none in their folder or above it. "
            "A config found above the .blend file always wins, so each project uses its own "
            f"(then {project_domain.ENV_CONFIG_PATH})"
        ),
        subtype='FILE_PATH',
        default="",
        update=_on_config_path_changed,
    )

    unity_project_path: bpy.props.StringProperty(
        name="Unity Project Path",
        description=(
            "Fallback Unity project root, used when the project config has no engineRoot. "
            "The config's engineRoot always wins, so each project exports into its own Unity project"
        ),
        subtype='DIR_PATH',
        default=""
    )

    log_level: bpy.props.EnumProperty(
        name="Log Level",
        description="Set the logging verbosity for the SceneLink add-on",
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

    def _draw_project_config(self, layout):
        layout.label(text="Project Config", icon="PRESET")
        row = layout.row()
        row.prop(self, "config_path", text="")
        row = layout.row(align=True)
        row.operator("scenelink.load_project_config", text="Load Project Config", icon="IMPORT")
        row.operator("scenelink.save_project_config", text="Save Project Config", icon="EXPORT")
        row.operator("scenelink.reload_project_config", text="Reload", icon="FILE_REFRESH")
        row.operator("scenelink.detect_project_config", text="Auto-Detect", icon="VIEWZOOM")

        box = layout.box()
        config_errors = project_domain.errors()
        if config_errors:
            box.alert = True
            box.label(text=f"Invalid project config ({len(config_errors)} error(s)); export is disabled.", icon="ERROR")
            for note in project_domain.notes():
                box.label(text=note, icon="BLANK1")
            for error in config_errors:
                box.label(text=str(error), icon="BLANK1")
        elif project_domain.source():
            project = project_domain.active().get("project", {})
            how = {"auto-detected": "found above the .blend file", "preferences": "the Project Config preference"}.get(
                config_how(), config_how() or "loaded"
            )
            box.label(text=f"Loaded ({how}): {project_domain.source()}", icon="CHECKMARK")
            if config_how() == "auto-detected" and self.config_path:
                box.label(text="The Project Config preference is not used: this file has its own config.", icon="INFO")
            box.label(text=f"Project: {project.get('name', '')}   Asset types: {len(project_domain.asset_types())}", icon="BLANK1")
            for note in project_domain.notes():
                box.label(text=note, icon="ERROR")
        else:
            box.label(text="No project config found: using the generic default.", icon="INFO")
            box.label(text="Load your project's scenelink.config.json, or save the default as a starting point.", icon="BLANK1")

    def draw(self, context):
        """Draw preferences panel"""
        layout = self.layout

        # Title
        layout.label(text="SceneLink Publisher Settings", icon="PREFERENCES")
        layout.separator()

        self._draw_project_config(layout)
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
        if project_domain.engine_root():
            layout.label(text=f"Using the config's engineRoot: {project_domain.engine_root()}", icon="INFO")
            if self.unity_project_path:
                layout.label(text="The Unity Project Root preference is not used while the config has an engineRoot.", icon="BLANK1")
        elif self.unity_project_path:
            if os.path.isdir(self.unity_project_path):
                layout.label(text="✓ Path exists", icon="CHECKMARK")
                if os.path.isdir(os.path.join(self.unity_project_path, "Assets")):
                    layout.label(text="✓ Assets folder found", icon="CHECKMARK")
                else:
                    layout.label(text="⚠ Assets folder not found", icon="ERROR")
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

        _refresh_schema_tree(self)
        tree_box = layout.box()
        tree_box.label(text="Project Config Contents", icon="OUTLINER")
        tree_box.label(text=f"Showing: {project_domain.source() or ('invalid config' if project_domain.errors() else 'generic default config')}", icon="INFO")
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
        box.label(text="1. Load the project config, and set or auto-detect the Unity project path above")
        box.label(text="2. In 3D Viewport, open the SceneLink panel")
        box.label(text="3. Select asset type and fill metadata")
        box.label(text="4. path auto-generates; adjust if needed")
        box.label(text="5. Click 'Export to Unity'")

class SCENELINK_OT_load_project_config(bpy.types.Operator):
    """Load a project config (scenelink.config.json) and use it for this project"""
    bl_idname = "scenelink.load_project_config"
    bl_label = "Load Project Config"
    bl_options = {"REGISTER"}

    filepath: bpy.props.StringProperty(
        name="File Path",
        description="The project config to load",
        subtype="FILE_PATH",
    )
    filter_glob: bpy.props.StringProperty(default="*.json", options={"HIDDEN"})

    def invoke(self, context, event):
        if not self.filepath:
            path, _ = get_config_path(context)
            self.filepath = path or project_config.CONFIG_FILENAME
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        try:
            config, notes = project_config.read_config_file(self.filepath)
        except project_config.ConfigValidationError as exc:
            # Leave the current config in use; report every error with its JSON path.
            self.report({"ERROR"}, f"Invalid project config: {self.filepath} ({len(exc.errors)} error(s))")
            for error in exc.errors:
                self.report({"ERROR"}, str(error))
                logger.error(f"  {error}")
            return {"CANCELLED"}

        prefs = _get_addon_preferences(context)
        if prefs is not None:
            prefs.config_path = self.filepath
            reload_project_config(context)
        else:
            project_domain.activate(config, os.path.abspath(self.filepath), notes)
        for note in notes:
            self.report({"WARNING"}, note)
        if prefs is not None and config_how() == "auto-detected":
            self.report(
                {"WARNING"},
                f"Saved as the fallback config, but this .blend file uses its own: {project_domain.source()}",
            )
            return {"FINISHED"}
        self.report({"INFO"}, f"Loaded project config: {self.filepath}")
        return {"FINISHED"}


class SCENELINK_OT_save_project_config(bpy.types.Operator):
    """Save the project config in use as a v1 scenelink.config.json, and use that file"""
    bl_idname = "scenelink.save_project_config"
    bl_label = "Save Project Config"
    bl_options = {"REGISTER"}

    filepath: bpy.props.StringProperty(
        name="File Path",
        description="Where to write the project config",
        subtype="FILE_PATH",
    )
    filter_glob: bpy.props.StringProperty(default="*.json", options={"HIDDEN"})

    def invoke(self, context, event):
        if project_domain.errors():
            self.report({"ERROR"}, "The project config is invalid; fix and reload it before saving.")
            return {"CANCELLED"}
        if not self.filepath:
            source = project_domain.source()
            if source and os.path.basename(source) == project_config.CONFIG_FILENAME:
                self.filepath = source
            else:
                folder = os.path.dirname(source or _blend_path()) or os.getcwd()
                self.filepath = os.path.join(folder, project_config.CONFIG_FILENAME)
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        if project_domain.errors():
            self.report({"ERROR"}, "The project config is invalid; fix and reload it before saving.")
            return {"CANCELLED"}
        try:
            project_config.write_config_file(project_domain.active(), self.filepath)
        except project_config.ConfigValidationError as exc:
            for error in exc.errors:
                self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        except OSError as exc:
            self.report({"ERROR"}, f"Save failed: {exc}")
            logger.error(f"Project config save failed: {exc}")
            return {"CANCELLED"}

        prefs = _get_addon_preferences(context)
        if prefs is not None:
            prefs.config_path = self.filepath  # use the saved file from now on
            reload_project_config(context)
        self.report({"INFO"}, f"Project config saved: {self.filepath}")
        logger.info(f"Project config saved: {self.filepath}")
        return {"FINISHED"}


class SCENELINK_OT_reload_project_config(bpy.types.Operator):
    """Reload the project config from disk"""
    bl_idname = "scenelink.reload_project_config"
    bl_label = "Reload Project Config"
    bl_options = {"REGISTER"}

    def execute(self, context):
        errors = reload_project_config(context)
        if errors:
            for error in errors:
                self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Project config: {project_domain.source() or 'generic default'}")
        return {"FINISHED"}


class SCENELINK_OT_detect_project_config(bpy.types.Operator):
    """Find scenelink.config.json by searching up from the .blend file's folder"""
    bl_idname = "scenelink.detect_project_config"
    bl_label = "Auto-Detect Project Config"
    bl_options = {"REGISTER"}

    def execute(self, context):
        prefs = _get_addon_preferences(context)
        if not prefs:
            self.report({"ERROR"}, "Could not access add-on preferences. Re-enable add-on and try again.")
            return {"CANCELLED"}
        start = os.path.dirname(_blend_path()) or os.getcwd()
        found = project_config.find_config_file(start)
        if not found:
            self.report({"WARNING"}, f"No {project_config.CONFIG_FILENAME} found above {start}.")
            return {"CANCELLED"}
        # A config above the .blend file is always used first, so there is no
        # preference to set: writing it would make it every other file's fallback.
        reload_project_config(context)
        if project_domain.errors():
            self.report({"ERROR"}, f"Found {found}, but it is invalid. See the add-on preferences.")
            return {"CANCELLED"}
        self.report({"INFO"}, f"Detected: {found}")
        return {"FINISHED"}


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


def get_unity_project_path(context: bpy.types.Context) -> str:
    """
    Get the Unity project path.

    Order: the project config's ``engineRoot``, the add-on preference, the
    SCENELINK_UNITY_PROJECT_PATH environment variable, then auto-detection
    from the .blend file and the add-on folder. The config comes first so
    that each project exports into its own Unity project.
    
    Args:
        context: bpy.types.Context
    
    Returns:
        Path to Unity project root, or empty string if not found
    """
    config_root = project_domain.engine_root()
    if config_root and os.path.isdir(config_root):
        return config_root

    prefs = _get_addon_preferences(context)
    if prefs and prefs.unity_project_path:
        return prefs.unity_project_path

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
    bpy.utils.register_class(SCENELINK_OT_load_project_config)
    bpy.utils.register_class(SCENELINK_OT_save_project_config)
    bpy.utils.register_class(SCENELINK_OT_reload_project_config)
    bpy.utils.register_class(SCENELINK_OT_detect_project_config)
    bpy.utils.register_class(SCENELINK_OT_detect_unity_project)
    if _on_load_post not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load_post)
    if _on_save_post not in bpy.app.handlers.save_post:
        bpy.app.handlers.save_post.append(_on_save_post)
    # bpy.data is restricted during registration; load the config just after.
    bpy.app.timers.register(_deferred_initial_load, first_interval=0.0)
    logger.debug("Preferences registered")


def unregister():
    """Unregister preferences classes"""
    logger.debug("Unregistering preferences...")
    if _on_load_post in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load_post)
    if _on_save_post in bpy.app.handlers.save_post:
        bpy.app.handlers.save_post.remove(_on_save_post)
    if bpy.app.timers.is_registered(_deferred_initial_load):
        bpy.app.timers.unregister(_deferred_initial_load)
    bpy.utils.unregister_class(SCENELINK_OT_detect_unity_project)
    bpy.utils.unregister_class(SCENELINK_OT_detect_project_config)
    bpy.utils.unregister_class(SCENELINK_OT_reload_project_config)
    bpy.utils.unregister_class(SCENELINK_OT_save_project_config)
    bpy.utils.unregister_class(SCENELINK_OT_load_project_config)
    bpy.utils.unregister_class(SCENELINK_AddonPreferences)
    bpy.utils.unregister_class(SCENELINK_UL_schema_tree)
    bpy.utils.unregister_class(SCENELINK_OT_toggle_schema_tree_node)
    bpy.utils.unregister_class(SCENELINK_SchemaTreeItem)
    logger.debug("Preferences unregistered")
