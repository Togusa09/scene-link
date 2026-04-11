"""
Operators for Space1 Blender Export Plugin.
Implements the FBX export operator and metadata persistence.
"""

import bpy
import os
from pathlib import Path
from . import constants
from . import path_utils
from . import spacecraft_template
from . import template_input
from . import logging_utils
from . import validation
from . import preferences


# Get logger instance
logger = logging_utils.get_logger("Space1")


def _find_collection_recursive(root_collection, collection_name, visited=None):
    """Find a collection by name under a root collection recursively."""
    if root_collection is None:
        return None

    if visited is None:
        visited = set()

    collection_id = root_collection.as_pointer()
    if collection_id in visited:
        return None
    visited.add(collection_id)

    if root_collection.name == collection_name:
        return root_collection

    for child in root_collection.children:
        match = _find_collection_recursive(child, collection_name, visited)
        if match is not None:
            return match

    return None


def _sanitize_collection_token(value):
    """Normalize freeform text token used in collection name resolution."""
    if not value:
        return ""
    token = str(value).strip().replace(" ", "_")
    return "_".join([segment for segment in token.split("_") if segment])


def _expected_export_collection_name(ship_part_kind, ship_section):
    """Resolve expected EXP_* collection name for spacecraft metadata."""
    part_kind = (ship_part_kind or "").strip().upper()
    section = _sanitize_collection_token(ship_section)

    if part_kind == "HULL":
        return "EXP_Ship_Hull"

    if part_kind == "DECK":
        if not section:
            return None
        if section.startswith("Deck_"):
            return f"EXP_{section}"
        if section.startswith("EXP_Deck_"):
            return section
        return f"EXP_Deck_{section}"

    if part_kind == "MODULE":
        if not section:
            return None
        if section.startswith("Module_"):
            return f"EXP_{section}"
        if section.startswith("EXP_Module_"):
            return section
        return f"EXP_Module_{section}"

    if section:
        if section.startswith("EXP_"):
            return section
        return f"EXP_{section}"

    return None


def _resolve_export_collection(scene, ship_part_kind, ship_section):
    """Find the relevant EXP_* collection under 90_Export for current metadata."""
    export_root = _find_collection_recursive(scene.collection, "90_Export")
    if export_root is None:
        return None, "Collection 90_Export not found in scene."

    target_collection_name = _expected_export_collection_name(ship_part_kind, ship_section)
    if not target_collection_name:
        return None, "Could not resolve export collection name from Export Part Kind and Section."

    target = _find_collection_recursive(export_root, target_collection_name)
    if target is None:
        return None, f"Expected export collection not found: {target_collection_name}"

    return target, None


def _find_layer_collection_recursive(root_layer_collection, target_collection, visited=None):
    """Find the layer collection that wraps a target collection."""
    if root_layer_collection is None or target_collection is None:
        return None

    if visited is None:
        visited = set()

    layer_id = root_layer_collection.as_pointer()
    if layer_id in visited:
        return None
    visited.add(layer_id)

    try:
        if root_layer_collection.collection == target_collection:
            return root_layer_collection
    except Exception:
        pass

    for child in root_layer_collection.children:
        match = _find_layer_collection_recursive(child, target_collection, visited)
        if match is not None:
            return match

    return None


def _is_object_hidden(context, obj):
    """Return True when object should be treated as hidden for export filtering."""
    try:
        return bool(obj.hide_get(view_layer=context.view_layer))
    except TypeError:
        return bool(obj.hide_get())


def _collect_collection_objects(context, export_collection, include_hidden):
    """Collect unique objects recursively from an export collection."""
    collected = []
    seen = set()
    stack = [export_collection]
    visited_collections = set()

    while stack:
        collection = stack.pop()
        collection_id = collection.as_pointer()
        if collection_id in visited_collections:
            continue
        visited_collections.add(collection_id)

        for child in collection.children:
            stack.append(child)

        for obj in collection.objects:
            obj_id = obj.as_pointer()
            if obj_id in seen:
                continue

            if not include_hidden and _is_object_hidden(context, obj):
                continue

            seen.add(obj_id)
            collected.append(obj)

    return collected


def _capture_selection_state(context):
    """Capture active object and selection for later restoration."""
    return {
        "active": context.view_layer.objects.active,
        "selected": list(context.selected_objects),
    }


def _restore_selection_state(context, state):
    """Restore active object and selection after temporary export selection."""
    if not state:
        return

    try:
        bpy.ops.object.select_all(action="DESELECT")
    except RuntimeError:
        pass

    for obj in state.get("selected", []):
        try:
            obj.select_set(True)
        except Exception:
            continue

    active_obj = state.get("active")
    if active_obj is not None:
        try:
            context.view_layer.objects.active = active_obj
        except Exception:
            pass


def _select_export_objects(context, objects):
    """Select objects for selected-only FBX export."""
    try:
        bpy.ops.object.select_all(action="DESELECT")
    except RuntimeError:
        pass

    selected_count = 0
    first_selected = None

    for obj in objects:
        try:
            obj.select_set(True)
            selected_count += 1
            if first_selected is None:
                first_selected = obj
        except Exception:
            continue

    if first_selected is not None:
        try:
            context.view_layer.objects.active = first_selected
        except Exception:
            pass

    return selected_count


class SPACE1_OT_export_to_unity(bpy.types.Operator):
    """Export FBX to Unity with auto-configured settings and path"""
    bl_idname = "space1.export_to_unity"
    bl_label = "Export to Unity FBX"
    bl_options = {"REGISTER"}

    # Properties for operator dialog (optional UI)
    filepath: bpy.props.StringProperty(
        name="File Path",
        description="Filepath used for exporting the file",
        maxlen=1024,
        subtype="FILE_PATH",
    )
    use_visible: bpy.props.BoolProperty(
        name="Limit to Visible Objects",
        description="Only export visible objects",
        default=True,
    )

    def execute(self, context):
        """Execute the export operation"""
        scene = context.scene
        
        # Read metadata from scene custom properties
        asset_type = scene.get(constants.CUSTOM_PROPS["asset_type"], "GENERAL")
        family = scene.get(constants.CUSTOM_PROPS["family"], None)
        standard = scene.get(constants.CUSTOM_PROPS["standard"], None)
        role = scene.get(constants.CUSTOM_PROPS["role"], None)
        ship_name = scene.get(constants.CUSTOM_PROPS["ship_name"], None)
        ship_part_kind = scene.get(constants.CUSTOM_PROPS["ship_part_kind"], None)
        ship_section = scene.get(constants.CUSTOM_PROPS["ship_section"], None)
        export_path = scene.get(constants.CUSTOM_PROPS["export_path"], "")
        limit_visible = scene.get(constants.CUSTOM_PROPS["limit_visible"], True)
        
        # If user overrode, use their limit_visible setting
        if self.use_visible is not None:
            limit_visible = self.use_visible
        
        # If filepath was provided by UI, use it; otherwise use stored export_path
        if self.filepath:
            export_path = self.filepath
        
        # Log export attempt
        logger.info(f"=== Export Started ===")
        logger.debug(f"Asset Type: {asset_type}, Family: {family}, Standard: {standard}, Role: {role}")
        logger.debug(f"Export Path: {export_path}")
        logger.debug(f"Limit to visible objects: {limit_visible}")
        
        # Comprehensive validation
        validation_result = validation.validate_export_config(
            asset_type=asset_type,
            family=family,
            role=role,
            export_path=export_path,
            standard=standard,
            ship_name=ship_name,
            ship_part_kind=ship_part_kind,
            ship_section=ship_section,
        )
        
        # Report any errors
        for error in validation_result.errors:
            if error.severity == "error":
                logger.error(f"{error.field}: {error.message}")
                self.report({"ERROR"}, f"{error.field}: {error.message}")
            elif error.severity == "warning":
                logger.warning(f"{error.field}: {error.message}")
                self.report({"WARNING"}, f"{error.field}: {error.message}")
        
        # Stop if validation failed
        if not validation_result.is_valid:
            logger.error("Validation failed. Aborting export.")
            self.report({"ERROR"}, "Export validation failed. Check settings.")
            return {"CANCELLED"}
        
        # Ensure path has .fbx extension
        if not export_path.lower().endswith('.fbx'):
            export_path = export_path + '.fbx'
        
        # Create directory if it doesn't exist
        export_dir = os.path.dirname(export_path)
        try:
            os.makedirs(export_dir, exist_ok=True)
            logger.debug(f"Ensured export directory exists: {export_dir}")
        except OSError as e:
            error_msg = f"Failed to create export directory: {export_dir} ({str(e)})"
            logger.error(error_msg)
            self.report({"ERROR"}, error_msg)
            return {"CANCELLED"}
        
        # Verify file doesn't already exist (warning only)
        if os.path.exists(export_path):
            logger.warning(f"File already exists and will be overwritten: {export_path}")
            self.report({"WARNING"}, "File already exists and will be overwritten")
        
        # Build FBX export settings
        fbx_settings = constants.FBX_EXPORT_SETTINGS.copy()
        fbx_settings["filepath"] = export_path

        # Blender FBX operator properties can change between versions.
        # Introspect once so strategy selection can be version-aware.
        try:
            valid_props = {
                prop.identifier for prop in bpy.ops.export_scene.fbx.get_rna_type().properties
            }
        except Exception as e:
            logger.warning(f"Could not introspect FBX operator properties: {e}")
            valid_props = set(fbx_settings.keys())

        selection_state = None
        previous_active_layer_collection = None
        export_mode = "DEFAULT"
        uses_collection_membership = asset_type == "SPACECRAFT"

        if uses_collection_membership:
            export_collection, collection_error = _resolve_export_collection(
                scene,
                ship_part_kind,
                ship_section,
            )
            if collection_error:
                logger.error(collection_error)
                self.report({"ERROR"}, collection_error)
                return {"CANCELLED"}

            export_objects = _collect_collection_objects(
                context,
                export_collection,
                include_hidden=True,
            )

            if not export_objects:
                error_msg = (
                    f"No exportable objects found in collection {export_collection.name}. "
                    f"Check EXP_* collection membership."
                )
                logger.error(error_msg)
                self.report({"ERROR"}, error_msg)
                return {"CANCELLED"}

            # Prefer active-collection export when supported: it keeps inclusion
            # collection-driven without mutating object selection.
            if "use_active_collection" in valid_props:
                target_layer_collection = _find_layer_collection_recursive(
                    context.view_layer.layer_collection,
                    export_collection,
                )

                if target_layer_collection is None:
                    error_msg = (
                        "Could not resolve export collection in active view layer: "
                        f"{export_collection.name}"
                    )
                    logger.error(error_msg)
                    self.report({"ERROR"}, error_msg)
                    return {"CANCELLED"}

                try:
                    previous_active_layer_collection = context.view_layer.active_layer_collection
                    context.view_layer.active_layer_collection = target_layer_collection
                except Exception as e:
                    error_msg = (
                        "Failed to activate export collection for FBX export: "
                        f"{type(e).__name__}: {e}"
                    )
                    logger.error(error_msg)
                    self.report({"ERROR"}, error_msg)
                    return {"CANCELLED"}

                export_mode = "ACTIVE_COLLECTION"
                fbx_settings["use_active_collection"] = True
                if "use_active_collection_with_nested" in valid_props:
                    fbx_settings["use_active_collection_with_nested"] = True
                if "use_selected" in valid_props:
                    fbx_settings["use_selected"] = False
                fbx_settings["use_visible"] = limit_visible

                logger.info(
                    f"Resolved export collection: {export_collection.name} | "
                    f"Objects in collection tree: {len(export_objects)} | "
                    f"Export mode: {export_mode} | "
                    f"Visibility filter enabled: {limit_visible}"
                )
            elif "use_selected" in valid_props:
                selection_state = _capture_selection_state(context)
                selected_count = _select_export_objects(context, export_objects)
                if selected_count == 0:
                    error_msg = (
                        f"Could not select objects from export collection {export_collection.name}."
                    )
                    logger.error(error_msg)
                    self.report({"ERROR"}, error_msg)
                    _restore_selection_state(context, selection_state)
                    return {"CANCELLED"}

                export_mode = "SELECTED_OBJECTS"
                fbx_settings["use_selected"] = True
                fbx_settings["use_visible"] = limit_visible
                if "use_active_collection" in valid_props:
                    fbx_settings["use_active_collection"] = False

                logger.info(
                    f"Resolved export collection: {export_collection.name} | "
                    f"Objects selected: {selected_count} | "
                    f"Export mode: {export_mode} | "
                    f"Visibility filter enabled: {limit_visible}"
                )
            else:
                error_msg = (
                    "This Blender version does not support collection-scoped FBX export "
                    "(missing use_active_collection and use_selected)."
                )
                logger.error(error_msg)
                self.report({"ERROR"}, error_msg)
                return {"CANCELLED"}
        else:
            # Legacy behavior for non-spacecraft asset types.
            fbx_settings["use_visible"] = limit_visible

        # Filter to supported keys at runtime to avoid "keyword unrecognized" errors.
        dropped_keys = [k for k in fbx_settings.keys() if k not in valid_props]
        if dropped_keys:
            logger.debug(
                "Ignoring unsupported FBX settings for this Blender version: "
                + ", ".join(sorted(dropped_keys))
            )
        fbx_settings = {k: v for k, v in fbx_settings.items() if k in valid_props}

        # Ensure required filepath is always present.
        fbx_settings["filepath"] = export_path
        
        logger.info(f"Beginning FBX export to: {export_path}")
        
        # Call Blender's FBX export operator
        try:
            bpy.ops.export_scene.fbx(**fbx_settings)
            
            logger.info(f"✓ Export completed successfully")
            self.report({"INFO"}, f"Exported to: {export_path}")
            
            # Verify file was created
            if os.path.exists(export_path):
                file_size = os.path.getsize(export_path)
                logger.info(f"File size: {file_size / 1024:.1f} KB")
            else:
                logger.warning(f"Export reported success but file not found: {export_path}")
            
            # Save metadata to scene after successful export
            persist_metadata(
                scene,
                asset_type,
                family,
                standard,
                role,
                ship_name,
                ship_part_kind,
                ship_section,
                export_path,
                limit_visible,
            )
            logger.debug("Metadata persisted to scene")
            
            logger.info(f"=== Export Complete ===")
            return {"FINISHED"}
        
        except RuntimeError as e:
            error_msg = f"FBX export failed: {str(e)}"
            logger.error(error_msg)
            self.report({"ERROR"}, error_msg)
            logger.info(f"=== Export Failed ===")
            return {"CANCELLED"}
        except Exception as e:
            # Catch unexpected errors
            error_msg = f"Unexpected error during export: {type(e).__name__}: {str(e)}"
            logger.error(error_msg)
            self.report({"ERROR"}, error_msg)
            logger.info(f"=== Export Failed (Unexpected Error) ===")
            return {"CANCELLED"}
        finally:
            if selection_state is not None:
                _restore_selection_state(context, selection_state)
            if previous_active_layer_collection is not None:
                try:
                    context.view_layer.active_layer_collection = previous_active_layer_collection
                except Exception:
                    pass


class SPACE1_OT_update_export_path(bpy.types.Operator):
    """Regenerate export path based on current metadata"""
    bl_idname = "space1.update_export_path"
    bl_label = "Update Export Path"
    bl_options = {"REGISTER"}

    def execute(self, context):
        """Update the export path in scene"""
        scene = context.scene
        
        asset_type = scene.get(constants.CUSTOM_PROPS["asset_type"], "GENERAL")
        family = scene.get(constants.CUSTOM_PROPS["family"], None)
        standard = scene.get(constants.CUSTOM_PROPS["standard"], None)
        role = scene.get(constants.CUSTOM_PROPS["role"], None)
        ship_name = scene.get(constants.CUSTOM_PROPS["ship_name"], None)
        ship_part_kind = scene.get(constants.CUSTOM_PROPS["ship_part_kind"], None)
        ship_section = scene.get(constants.CUSTOM_PROPS["ship_section"], None)
        
        logger.debug(f"Updating export path for Asset Type: {asset_type}, Family: {family}, Standard: {standard}, Role: {role}")
        
        # Resolve Unity project root from preferences first, then auto-detect fallback.
        bpy_file_path = bpy.data.filepath or os.getcwd()
        unity_root = preferences.get_unity_project_path(context)
        
        if not unity_root:
            logger.warning(f"Could not auto-detect Unity project from: {bpy_file_path}")
            logger.warning("Manual export path is still available in the Space1 panel")
            self.report({"WARNING"}, "Could not auto-detect Unity project. You can still set Export Path manually.")
            return {"FINISHED"}
        
        logger.debug(f"Detected Unity project root: {unity_root}")
        
        # If no path is currently set, seed filename from expected naming template.
        current_export_path = str(scene.get(constants.CUSTOM_PROPS["export_path"], "") or "").strip()
        if not current_export_path:
            filename = validation.get_expected_filename(
                asset_type,
                family,
                role,
                standard,
                ship_name,
                ship_part_kind,
                ship_section,
            )
            logger.debug(f"Using expected template filename (no existing path set): {filename}")
        else:
            # Preserve legacy behavior when a path already exists: derive from .blend filename.
            filename = path_utils.get_filename_from_blend(bpy_file_path)
            logger.debug(f"Using blend filename (stem): {filename}")
        
        # Generate path
        new_path, is_valid = path_utils.generate_export_path(
            asset_type=asset_type,
            family=family,
            role=role,
            standard=standard,
            ship_name=ship_name,
            ship_part_kind=ship_part_kind,
            ship_section=ship_section,
            unity_project_root=unity_root,
            filename=filename,
        )
        
        if is_valid:
            scene[constants.CUSTOM_PROPS["export_path"]] = new_path
            logger.info(f"Export path updated: {new_path}")
            self.report({"INFO"}, "Export path updated")
        else:
            logger.info("Export path not generated yet: awaiting required metadata")
            if asset_type == "SPACECRAFT":
                waiting_msg = "Export path not generated yet. For spacecraft assets, set Ship Name and Export Part Kind Filter."
            else:
                waiting_msg = "Export path not generated yet. For splicing assets, select both Family and Role."
            self.report({"WARNING"}, waiting_msg)
        
        return {"FINISHED"}


class SPACE1_OT_create_spacecraft_template(bpy.types.Operator):
    """Create Space1 spacecraft collection and marker scaffold in the active scene"""
    bl_idname = "space1.create_spacecraft_template"
    bl_label = "Create Spacecraft Template"
    bl_options = {"REGISTER", "UNDO"}

    ship_name: bpy.props.StringProperty(
        name="Ship Name",
        description="Ship identifier used for collection and export naming",
        default="",
    )
    deck_count: bpy.props.IntProperty(
        name="Deck Count",
        description="Number of deck collections to create",
        default=3,
        min=1,
        max=10,
    )
    deck_names_csv: bpy.props.StringProperty(
        name="Deck Names",
        description="Comma-separated deck names; missing entries are auto-filled",
        default="Bridge, Hab, Engineering",
    )
    include_splicing_markers: bpy.props.BoolProperty(
        name="Include Splicing Markers",
        description="Also create PlugOriginMarker and CableConnectMarker",
        default=False,
    )
    seed_exports: bpy.props.BoolProperty(
        name="Seed Export Collections",
        description="Create default EXP_* collections in 90_Export",
        default=True,
    )
    create_blockout_example: bpy.props.BoolProperty(
        name="Create Example Blockout",
        description="Generate primitive blockout geometry after creating the scaffold",
        default=False,
    )

    def execute(self, context):
        scene = context.scene

        ship_name, ship_name_error = template_input.sanitize_ship_name(self.ship_name)
        if ship_name_error:
            self.report({"ERROR"}, ship_name_error)
            return {"CANCELLED"}

        deck_count, was_clamped = template_input.clamp_deck_count(self.deck_count)
        if was_clamped:
            self.report({"INFO"}, f"Deck count adjusted to supported range: {deck_count}")

        deck_names = template_input.parse_deck_names(self.deck_names_csv, deck_count)

        logger.info("=== Spacecraft Template Creation Started ===")
        logger.debug(
            f"Ship={ship_name} Decks={deck_names} "
            f"IncludeSplicingMarkers={self.include_splicing_markers} "
            f"SeedExports={self.seed_exports} Blockout={self.create_blockout_example}"
        )

        try:
            if self.create_blockout_example:
                spacecraft_template.create_example_utility_shuttle_blockout(
                    scene=scene,
                    ship_name=ship_name,
                    deck_names=tuple(deck_names),
                )
            else:
                spacecraft_template.populate_spacecraft_template(
                    ship_name=ship_name,
                    deck_names=tuple(deck_names),
                    include_splicing_markers=self.include_splicing_markers,
                    seed_exports=self.seed_exports,
                    scene=scene,
                )

            # Keep spacecraft export metadata aligned after scaffold creation.
            scene[constants.CUSTOM_PROPS["asset_type"]] = "SPACECRAFT"
            scene[constants.CUSTOM_PROPS["ship_name"]] = ship_name
            if self.create_blockout_example:
                scene[constants.CUSTOM_PROPS["ship_part_kind"]] = "BLOCKOUT"
                scene[constants.CUSTOM_PROPS["ship_section"]] = "Example"

            # Persist template UI settings for convenience.
            scene[constants.CUSTOM_PROPS["template_ship_name"]] = ship_name
            scene[constants.CUSTOM_PROPS["template_deck_count"]] = deck_count
            scene[constants.CUSTOM_PROPS["template_deck_names"]] = ", ".join(deck_names)
            scene[constants.CUSTOM_PROPS["template_include_splicing_markers"]] = bool(self.include_splicing_markers)
            scene[constants.CUSTOM_PROPS["template_seed_exports"]] = bool(self.seed_exports)
            scene[constants.CUSTOM_PROPS["template_create_blockout"]] = bool(self.create_blockout_example)

            try:
                bpy.ops.space1.update_export_path()
            except RuntimeError as exc:
                logger.warning(f"Export path refresh skipped after template creation: {exc}")

            self.report({"INFO"}, f"Spacecraft template ready for {ship_name}")
            logger.info("=== Spacecraft Template Creation Complete ===")
            return {"FINISHED"}
        except RuntimeError as exc:
            logger.error(f"Spacecraft template creation failed: {exc}")
            self.report({"ERROR"}, f"Template creation failed: {exc}")
            return {"CANCELLED"}
        except Exception as exc:
            logger.error(f"Unexpected template creation error: {type(exc).__name__}: {exc}")
            self.report({"ERROR"}, f"Unexpected template creation error: {type(exc).__name__}")
            return {"CANCELLED"}


def persist_metadata(
    scene: bpy.types.Scene,
    asset_type: str,
    family: str,
    standard: str,
    role: str,
    ship_name: str,
    ship_part_kind: str,
    ship_section: str,
    export_path: str,
    limit_visible: bool,
) -> None:
    """
    Save metadata to scene custom properties for persistence across saves.
    
    Args:
        scene: bpy.types.Scene object
        asset_type: ASSET_TYPES key
        family: FAMILIES key or None
        standard: CORP_STANDARDS key or None
        role: ROLES key or None
        export_path: Full path to exported FBX
        limit_visible: Boolean for visible objects limitation
    """
    try:
        scene[constants.CUSTOM_PROPS["asset_type"]] = asset_type
        scene[constants.CUSTOM_PROPS["family"]] = family or ""
        scene[constants.CUSTOM_PROPS["standard"]] = standard or ""
        scene[constants.CUSTOM_PROPS["role"]] = role or ""
        scene[constants.CUSTOM_PROPS["ship_name"]] = ship_name or ""
        scene[constants.CUSTOM_PROPS["ship_part_kind"]] = ship_part_kind or ""
        scene[constants.CUSTOM_PROPS["ship_section"]] = ship_section or ""
        scene[constants.CUSTOM_PROPS["export_path"]] = export_path
        scene[constants.CUSTOM_PROPS["limit_visible"]] = limit_visible
        scene[constants.CUSTOM_PROPS["plugin_version"]] = constants.BL_INFO["version"]
        
        logger.debug("Metadata persisted successfully")
    except Exception as e:
        logger.warning(f"Could not persist metadata: {str(e)}")


def load_metadata(scene: bpy.types.Scene) -> dict:
    """
    Load metadata from scene custom properties.
    
    Returns dict with keys: asset_type, family, standard, role, ship_name,
    ship_part_kind, ship_section, export_path, limit_visible
    Default values are used if properties are not found.
    """
    try:
        metadata = {
            "asset_type": scene.get(constants.CUSTOM_PROPS["asset_type"], "GENERAL"),
            "family": scene.get(constants.CUSTOM_PROPS["family"], None) or None,
            "standard": scene.get(constants.CUSTOM_PROPS["standard"], None) or None,
            "role": scene.get(constants.CUSTOM_PROPS["role"], None) or None,
            "ship_name": scene.get(constants.CUSTOM_PROPS["ship_name"], None) or None,
            "ship_part_kind": scene.get(constants.CUSTOM_PROPS["ship_part_kind"], None) or None,
            "ship_section": scene.get(constants.CUSTOM_PROPS["ship_section"], None) or None,
            "export_path": scene.get(constants.CUSTOM_PROPS["export_path"], ""),
            "limit_visible": scene.get(constants.CUSTOM_PROPS["limit_visible"], True),
        }
        logger.debug("Metadata loaded from scene")
        return metadata
    except Exception as e:
        logger.warning(f"Could not load metadata: {str(e)}")
        # Return sensible defaults if loading fails
        return {
            "asset_type": "GENERAL",
            "family": None,
            "standard": None,
            "role": None,
            "ship_name": None,
            "ship_part_kind": None,
            "ship_section": None,
            "export_path": "",
            "limit_visible": True,
        }


def register():
    """Register operator classes"""
    logger.debug("Registering operators...")
    bpy.utils.register_class(SPACE1_OT_export_to_unity)
    bpy.utils.register_class(SPACE1_OT_update_export_path)
    bpy.utils.register_class(SPACE1_OT_create_spacecraft_template)
    logger.debug("Operators registered")


def unregister():
    """Unregister operator classes"""
    logger.debug("Unregistering operators...")
    bpy.utils.unregister_class(SPACE1_OT_create_spacecraft_template)
    bpy.utils.unregister_class(SPACE1_OT_update_export_path)
    bpy.utils.unregister_class(SPACE1_OT_export_to_unity)
    logger.debug("Operators unregistered")
