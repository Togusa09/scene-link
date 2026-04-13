import sys
import importlib


def _make_collection(name):
    class FakeCol:
        def __init__(self, name):
            self.name = name
            self.children = []
            self.parent = None
            self._ptr = id(self)

        def as_pointer(self):
            return self._ptr

    return FakeCol(name)


def test_inference_prefers_leaf_marker(monkeypatch):
    """
    Reproduce scenario where both MODULE and DECK markers exist in the ancestry.
    The desired behavior is to prefer the leaf-most marker (closest to the instanced collection),
    so the inference should return 'DECK' when a DECK marker is nearer than a MODULE marker.
    """
    # Create fake bpy with a minimal context.scene.collection
    fake_bpy = type("bpy", (), {})()
    fake_scene = type("scene", (), {})()

    # Build hierarchy: root -> 03_MODULES -> 02_DECKS -> EXP_Deck_01_Cabin
    root = _make_collection("SceneRoot")
    modules = _make_collection("03_MODULES")
    decks = _make_collection("02_DECKS")
    leaf = _make_collection("EXP_Deck_01_Cabin")

    root.children.append(modules)
    modules.parent = root
    modules.children.append(decks)
    decks.parent = modules
    decks.children.append(leaf)
    leaf.parent = decks

    fake_scene.collection = root
    fake_bpy.context = type("ctx", (), {"scene": fake_scene})

    # Provide minimal bpy.types so operators module can define Operator subclasses
    fake_bpy.types = type("types", (), {
        "Operator": type("Operator", (object,), {}),
        "Panel": type("Panel", (object,), {}),
        "PropertyGroup": type("PropertyGroup", (object,), {}),
        "UIList": type("UIList", (object,), {}),
        "Scene": type("Scene", (object,), {}),
        "Context": type("Context", (object,), {}),
    })
    # No full bpy.data/ops required for this import-time test; keep shims minimal
    # Minimal bpy.props replacements for property declarations used in operators
    fake_bpy.props = type("props", (), {
        "StringProperty": staticmethod(lambda **kwargs: None),
        "BoolProperty": staticmethod(lambda **kwargs: None),
        "EnumProperty": staticmethod(lambda **kwargs: None),
        "IntProperty": staticmethod(lambda **kwargs: None),
        "PointerProperty": staticmethod(lambda **kwargs: None),
    })

    monkeypatch.setitem(sys.modules, "bpy", fake_bpy)

    # import the operators module after inserting fake bpy
    operators = importlib.import_module("space1_unity_export.operators")
    importlib.reload(operators)

    # Create an object that instances the leaf collection
    class Obj:
        pass

    obj = Obj()
    obj.instance_collection = leaf

    # Call the internal inference function
    result = operators._infer_part_kind_for_instance(obj, export_collection=None)

    assert result == "DECK", f"Expected DECK but got {result}"
