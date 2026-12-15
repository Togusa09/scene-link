"""
pytest configuration for scene_link unit tests.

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



# ---------------------------------------------------------------------------
# Project config
# ---------------------------------------------------------------------------
# The add-on's domain comes from a project config. Most tests describe Space1's
# behaviour, so each test starts with tests/fixtures/config/space1.json active.
# Tests of other configs activate their own; this fixture resets it afterwards.

import copy
from pathlib import Path

import pytest

SPACE1_CONFIG_PATH = Path(__file__).resolve().parent / "fixtures" / "config" / "space1.json"

from scene_link import project_config, project_domain  # noqa: E402  (after the bpy stub)

_SPACE1_CONFIG = project_config.load_config(str(SPACE1_CONFIG_PATH))


def activate_space1_config():
	project_domain.activate(copy.deepcopy(_SPACE1_CONFIG), str(SPACE1_CONFIG_PATH))


@pytest.fixture(autouse=True)
def space1_project_config():
	activate_space1_config()
	yield
	activate_space1_config()
