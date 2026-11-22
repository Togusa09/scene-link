"""
pytest configuration for space1_unity_export unit tests.

``fake-bpy-module`` (installed in site-packages) is a type-stubs-only package
(.pyi files). It provides the ``bpy`` namespace package for IDE type-checking
but supplies no runtime objects — ``bpy.types.Context`` etc. raise ImportError
at test time.

We therefore patch ``sys.modules["bpy"]`` with a MagicMock before any plugin
module is imported, giving the type-annotation evaluations and ``_HAS_BPY``
guard in ``__init__.py`` valid runtime objects to work with.
"""

import sys
import types
from unittest.mock import MagicMock

bpy_stub = MagicMock()

class _FakeOperator:
	pass

class _FakeMenu:
	pass

bpy_stub.types.Operator = _FakeOperator
bpy_stub.types.Menu = _FakeMenu

sys.modules["bpy"] = bpy_stub

mathutils_stub = types.SimpleNamespace()


class _FakeMatrix:
	pass


mathutils_stub.Matrix = _FakeMatrix
sys.modules["mathutils"] = mathutils_stub

