import unittest
from unittest.mock import MagicMock, patch
import sys
import types

# Provide a minimal fake `bpy` module for importing UI-related modules during tests.
# Other tests in this suite run in environments that mock bpy; ensure our test is self-contained.
SKIP_BLENDER = False
if 'bpy' not in sys.modules:
    fake_bpy = types.ModuleType('bpy')
    # Mark as package so submodule imports (bpy.props) work
    fake_bpy.__path__ = []
    # minimal props module (use ModuleType so 'from bpy.props import ...' works)
    fake_props = types.ModuleType('bpy.props')
    fake_props.BoolProperty = lambda *a, **k: None
    fake_props.StringProperty = lambda *a, **k: None
    fake_props.CollectionProperty = lambda *a, **k: None
    fake_props.PointerProperty = lambda *a, **k: None
    fake_props.IntProperty = lambda *a, **k: None

    fake_types = types.ModuleType('bpy.types')
    fake_types.PropertyGroup = object
    fake_types.Operator = object
    fake_types.Panel = object
    fake_types.UIList = object
    fake_utils = types.SimpleNamespace(register_class=lambda cls: None, unregister_class=lambda cls: None)
    fake_bpy.props = fake_props
    fake_bpy.types = fake_types
    fake_bpy.utils = fake_utils
    fake_bpy.ops = types.SimpleNamespace()
    fake_bpy.data = types.SimpleNamespace(filepath="", objects=types.SimpleNamespace(new=lambda *a, **k: None))
    fake_bpy.context = types.SimpleNamespace(scene=None)
    sys.modules['bpy'] = fake_bpy
    sys.modules['bpy.props'] = fake_props
    sys.modules['bpy.types'] = fake_types

# If a real Blender runtime is not present, skip this test (it's integration-like)
try:
    import bpy.props  # type: ignore
except Exception:
    SKIP_BLENDER = True

# Delay importing add-on modules that rely on bpy until after we've ensured a fake
# `bpy` is present in sys.modules (above). We'll import `bulk_export_panel` inside
# the test method to avoid import-time failures.

from .test_collection_export import make_collection, make_scene


@unittest.skipIf(SKIP_BLENDER, "Requires Blender bpy runtime; skipped in headless tests")
class TestBulkPerformExport(unittest.TestCase):
    def setUp(self):
        # Build a simple export tree: 90_Export -> several leaf collections
        self.hull = make_collection("EXP_Ship_Hull")
        self.deck = make_collection("EXP_01_Cabin")
        self.module = make_collection("EXP_Airlock_Main")
        self.export_root = make_collection("90_Export", children=[self.hull, self.deck, self.module])
        scene_root = make_collection("Scene", children=[self.export_root])
        self.scene = make_scene(scene_root)

        # Create bulk items: one with a prefilled export_path, others empty
        class Item:
            def __init__(self, name, part_kind, export_path=""):
                self.include = True
                self.name = name
                self.export_part_kind = part_kind
                self.export_path = export_path

        # Prefill hull with a valid path so it will be exported even when unity_root is missing
        self.items = [
            Item(self.hull.name, "HULL", export_path="C:/fake/path/Model_Hull.fbx"),
            Item(self.deck.name, "DECK", export_path=""),
            Item(self.module.name, "MODULE", export_path=""),
        ]

        bulk = MagicMock()
        bulk.items = list(self.items)
        bulk.index = 0
        self.scene.space1_bulk_export = bulk

        # Ensure bpy.context.scene points to our scene for any helper usage
        patcher_ctx = patch("bpy.context")
        self.addCleanup(patcher_ctx.stop)
        mock_ctx = patcher_ctx.start()
        mock_ctx.scene = self.scene

    def test_bulk_perform_skips_when_unity_root_missing(self):
        # Patch preferences.get_unity_project_path to return empty
        # Import module now that fake bpy exists
        import importlib, os
        sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
        bulk_export_panel = importlib.import_module('space1_unity_export.bulk_export_panel')

        with patch("space1_unity_export.preferences.get_unity_project_path", return_value="") as _p:
            # Patch bpy.ops.space1.export_to_unity to simulate success when called
            with patch("bpy.ops.space1.export_to_unity", return_value={'FINISHED'}) as mock_export:
                # Instantiate operator and capture reports
                op = bulk_export_panel.SPACE1_OT_perform_bulk_export()
                reports = []
                def record_report(level, msg):
                    reports.append((tuple(level), msg) if isinstance(level, (list, set)) else (level, msg))
                op.report = lambda lvl, m: reports.append((tuple(lvl) if isinstance(lvl, (list, set)) else lvl, m))

                # Create a minimal context object with our scene
                ctx = MagicMock()
                ctx.scene = self.scene

                result = op.execute(ctx)

                # Operator should finish
                self.assertIn('FINISHED', result)

                # Expect at least one WARNING for skipped items and a final INFO summary
                warning_msgs = [m for l, m in reports if isinstance(l, (list, tuple)) and 'WARNING' in str(l)]
                info_msgs = [m for l, m in reports if isinstance(l, (list, tuple)) and 'INFO' in str(l) or (isinstance(l, str) and 'INFO' in l)]

                # There should be warnings for the two items without export_path
                self.assertTrue(any("Skipping" in m for m in warning_msgs))
                # Final summary should mention completed exports
                self.assertTrue(any("Bulk export complete" in m for m in info_msgs))


if __name__ == '__main__':
    unittest.main()
