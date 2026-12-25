"""Scene templates: what a config's sceneTemplate plans, and applying it to a scene."""

import math
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from scene_link import project_domain, scene_template


class _Links(list):
    def link(self, item):
        self.append(item)


class _Object(dict):
    def __init__(self, name):
        super().__init__()
        self.name = name


class _Data:
    """Stand-in for bpy.data: collections and objects, with Blender's unique names."""

    def __init__(self):
        self.objects_made = []
        names = set()

        def unique(name):
            candidate, number = name, 0
            while candidate in names:
                number += 1
                candidate = f"{name}.{number:03d}"
            names.add(candidate)
            return candidate

        def new_collection(name):
            collection = SimpleNamespace(name=unique(name), children=_Links(), objects=_Links())
            collection.as_pointer = lambda: id(collection)
            return collection

        def new_object(name, _mesh):
            obj = _Object(unique(name))
            self.objects_made.append(obj)
            return obj

        self.collections = SimpleNamespace(new=new_collection)
        self.objects = SimpleNamespace(new=new_object)


def _scene(data):
    return SimpleNamespace(collection=data.collections.new("Scene Collection"), objects=data.objects_made)


def _tree(collection):
    return {child.name: _tree(child) for child in collection.children}


def _plan(asset_type, name="Shuttle", **changes):
    template = project_domain.scene_template(asset_type)
    inputs = scene_template.default_inputs(template)._replace(**changes)
    return scene_template.plan(template, project_domain.part_kinds(asset_type), name, inputs)


class TestInputs(unittest.TestCase):
    def test_names(self):
        self.assertEqual(scene_template.name_token(" Utility Shuttle! "), "Utility_Shuttle")
        self.assertEqual(scene_template.parse_list("Bridge, , Crew Hab,!"), ["Bridge", "Crew Hab"])

    def test_saved_inputs_come_back_for_the_same_asset_type(self):
        store = {}
        with patch("scene_link.metadata_props.set", side_effect=lambda _s, key, value: store.update({key: value})), \
             patch("scene_link.metadata_props.get", side_effect=lambda _s, key, default=None: store.get(key, default)):
            defaults = scene_template.load_inputs(None, "SPACECRAFT")
            some_list = next(iter(defaults.lists))
            changed = defaults._replace(lists={**defaults.lists, some_list: ["One"]})
            scene_template.save_inputs(None, "SPACECRAFT", changed)
            self.assertEqual(scene_template.load_inputs(None, "SPACECRAFT"), changed)
            connector = scene_template.default_inputs(project_domain.scene_template("SPLICING_CONNECTOR"))
            self.assertEqual(scene_template.load_inputs(None, "SPLICING_CONNECTOR"), connector)

            for damaged in ("{", "[]", '{"asset_type": "SPACECRAFT", "lists": 3, "options": {"a": "b"}, "pin_count": 999}'):
                store["template_inputs"] = damaged
                self.assertEqual(scene_template.load_inputs(None, "SPACECRAFT"), defaults)


class TestPlan(unittest.TestCase):
    template = {
        "lists": {"decks": {"label": "Decks", "default": ["Bridge", "Crew Hab"]}},
        "options": {"guide": {"label": "Guide"}},
        "collections": [
            {"path": "01_Decks/{index}_{item}", "forEach": "decks", "children": ["Walls_{item}"]},
            {"path": "02_Guide", "option": "guide"},
        ],
        "objects": [
            {"name": "ORIGIN_{index}_{item}", "collection": "01_Decks/{index}_{item}", "forEach": "decks",
             "location": [1, 0, 0], "offset": [0, 0, 3], "rotation": [90, 0, 0]},
            {"name": "GUIDE_{name}", "collection": "02_Guide", "type": "CUBE", "option": "guide"},
        ],
    }
    kinds = {"A": {"collectionPath": "90_Export/EXP_A"}, "B": {"collectionPath": "90_Export/EXP_A"}}

    def plan(self, **changes):
        inputs = scene_template.default_inputs(self.template)._replace(**changes)
        return scene_template.plan(self.template, self.kinds, "My Ship", inputs)

    def test_lists_repeat_an_entry(self):
        planned = self.plan()
        self.assertEqual(planned.collections, [
            "01_Decks/01_Bridge", "01_Decks/01_Bridge/Walls_Bridge",
            "01_Decks/02_Crew_Hab", "01_Decks/02_Crew_Hab/Walls_Crew_Hab",
            "90_Export/EXP_A",
        ])
        self.assertEqual([obj.name for obj in planned.objects], ["ORIGIN_01_Bridge", "ORIGIN_02_Crew_Hab"])
        self.assertEqual([obj.location for obj in planned.objects], [(1, 0, 0), (1, 0, 3)])
        self.assertAlmostEqual(planned.objects[0].rotation[0], math.pi / 2)

    def test_options_switch_entries_on(self):
        planned = self.plan(options={"guide": True}, lists={"decks": []})
        self.assertEqual(planned.collections, ["02_Guide", "90_Export/EXP_A"])
        self.assertEqual([(obj.name, obj.type) for obj in planned.objects], [("GUIDE_My_Ship", "CUBE")])

    def test_without_a_template(self):
        planned = scene_template.plan({}, self.kinds, "", scene_template.default_inputs({}))
        self.assertEqual(planned, (["00_Reference", "01_Models", "90_Export/EXP_A"], [], []))

    def test_pin_rings(self):
        planned = _plan("SPLICING_CONNECTOR", name="Coupler", pin_count=4)
        rings = {}
        for pin in planned.pins:
            rings.setdefault(pin.collection, []).append(pin)
        self.assertEqual([len(ring) for ring in rings.values()], [4, 4, 4])
        plug, socket = next(ring for path, ring in rings.items() if "PLUG" in path.upper()), next(ring for path, ring in rings.items() if "SOCKET" in path.upper())
        radius = project_domain.scene_template("SPLICING_CONNECTOR")["pins"].get("radius", 0.12)
        for a, b in zip(plug, socket):
            self.assertAlmostEqual(math.hypot(*a.location), radius)
            # The socket faces the plug, so one coordinate is mirrored.
            self.assertEqual([abs(value) for value in a.location], [abs(value) for value in b.location])
        self.assertNotEqual([pin.location for pin in plug], [pin.location for pin in socket])
        self.assertTrue(plug[0].name.startswith(project_domain.conventions()["pinMarkerPrefix"] + "Coupler_"))

    def test_a_single_pin_is_centred(self):
        pins = _plan("SPLICING_CONNECTOR", pin_count=1).pins
        self.assertEqual({tuple(abs(value) for value in pin.location) for pin in pins}, {(0.0, 0.0, 0.0)})


class TestApply(unittest.TestCase):
    def setUp(self):
        self.data = _Data()
        self.scene = _scene(self.data)

    def apply(self, planned):
        # Meshes need bmesh; the shapes are checked in Blender.
        with patch.object(scene_template, "_primitive_mesh", return_value="mesh"):
            return scene_template.apply(self.scene, self.data, planned)

    def test_applying_twice_adds_nothing(self):
        for asset_type in ("SPACECRAFT", "SPLICING_CONNECTOR", "GENERAL"):
            with self.subTest(asset_type):
                self.setUp()
                self.assertTrue(self.apply(_plan(asset_type)))
                before = _tree(self.scene.collection)
                self.assertEqual(self.apply(_plan(asset_type)), [])
                self.assertEqual(_tree(self.scene.collection), before)
                self.assertIn("EXP_Generic", before["90_Export"])

    def test_the_same_name_in_two_places_makes_two_collections(self):
        self.apply(scene_template.Plan(["A/Shared", "B/Shared"], [], []))
        self.assertEqual(_tree(self.scene.collection), {"A": {"Shared": {}}, "B": {"Shared.001": {}}})
        self.assertEqual(self.apply(scene_template.Plan(["A/Shared", "B/Shared"], [], [])), [])

    def test_moved_pins_stay_until_more_are_asked_for(self):
        self.apply(_plan("SPLICING_CONNECTOR", pin_count=4))
        pin = next(obj for obj in self.data.objects_made if project_domain.property_key("pin_order") in obj)
        generated, pin.location = pin.location, (9, 9, 9)
        self.apply(_plan("SPLICING_CONNECTOR", pin_count=4))
        self.assertEqual(pin.location, (9, 9, 9))
        self.assertTrue(self.apply(_plan("SPLICING_CONNECTOR", pin_count=6)))
        self.assertEqual(pin.location, generated)


if __name__ == "__main__":
    unittest.main()
