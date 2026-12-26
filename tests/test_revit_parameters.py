# -*- coding: utf-8 -*-
"""Run the real extract_element against a stand-in for the Revit API.

Assumed, not proven: that Revit reports HasValue=true for unset ids and blank text.
"""
from __future__ import absolute_import

import unittest

from tests import revit_stand_in as stand_in

stand_in.install()

from revit_estimating.audit import audit_element
from revit_estimating.parameters import first_double
from revit_estimating.revit_adapter import extract_element

WALLS = {"name": "Walls", "primary_quantity": "AREA"}
PIPES = {"name": "Pipes", "primary_quantity": "LENGTH"}
UNSET = -1


def extract(element, spec, others=()):
    doc = stand_in.Document("Model", [element] + list(others))
    return extract_element(element, stand_in.context(doc), spec)


def rules(dto):
    return set(issue["rule_id"] for issue in audit_element(dto))


class UnsetValueTests(unittest.TestCase):
    def test_unset_ids_are_missing_not_minus_one(self):
        for legacy in (False, True):
            unset = stand_in.reference(UNSET, legacy=legacy)
            dto = extract(stand_in.Element(10, "Wall", {
                "STRUCTURAL_MATERIAL_PARAM": unset, "MATERIAL_ID_PARAM": unset, "LEVEL_PARAM": unset,
                "PHASE_DEMOLISHED": unset, "HOST_AREA_COMPUTED": stand_in.number(100.0),
            }), WALLS)
            for field in ("material", "level", "phase_demolished"):
                self.assertIsNone(dto[field], field)
            self.assertIn("MISSING_MATERIAL", rules(dto))
            self.assertIn("MISSING_LEVEL", rules(dto))
            self.assertNotIn("DEMOLISHED_ELEMENT", rules(dto))

    def test_real_demolition_phase_is_still_reported(self):
        dto = extract(stand_in.Element(10, "Wall", {"PHASE_DEMOLISHED": stand_in.reference(7)}), WALLS,
                      [stand_in.Element(7, "New Construction")])
        self.assertEqual(dto["phase_demolished"], "New Construction")
        self.assertIn("DEMOLISHED_ELEMENT", rules(dto))

    def test_unset_material_and_level_fall_through_to_the_next_parameter(self):
        dto = extract(stand_in.Element(10, "Wall", {
            "STRUCTURAL_MATERIAL_PARAM": stand_in.reference(UNSET), "MATERIAL_ID_PARAM": stand_in.reference(5),
            "LEVEL_PARAM": stand_in.reference(UNSET), "SCHEDULE_LEVEL_PARAM": stand_in.reference(6),
        }), WALLS, [stand_in.Element(5, "Concrete"), stand_in.Element(6, "Level 2")])
        self.assertEqual(dto["material"], "Concrete")
        self.assertEqual(dto["level"], "Level 2")

    def test_unset_level_parameters_reach_display_name_and_level_id(self):
        level = stand_in.Element(6, "Level 2")
        by_name = extract(stand_in.Element(
            10, "Wall", {"LEVEL_PARAM": stand_in.reference(UNSET)}, {"Level": stand_in.reference(6)}), WALLS, [level])
        self.assertEqual(by_name["level"], "Level 2")
        by_level_id = extract(stand_in.Element(
            10, "Wall", {"LEVEL_PARAM": stand_in.reference(UNSET)}, {"Level": stand_in.text(" ")}, level_id=6),
            WALLS, [level])
        self.assertEqual(by_level_id["level"], "Level 2")

    def test_blank_system_name_falls_through_to_system_type(self):
        for blank in ("", "  ", None):
            dto = extract(stand_in.Element(10, "Pipe", {
                "RBS_SYSTEM_NAME_PARAM": stand_in.text(blank), "RBS_PIPING_SYSTEM_TYPE_PARAM": stand_in.reference(8),
            }), PIPES, [stand_in.Element(8, "Storm")])
            self.assertEqual(dto["system"], "Storm")

    def test_blank_instance_values_fall_through_to_the_type(self):
        dto = extract(stand_in.Element(10, "Pipe", {"RBS_PIPE_MATERIAL_PARAM": stand_in.reference(UNSET)},
                                       {"Material": stand_in.text("")}, type_id=9), PIPES,
                      [stand_in.Element(9, "PVC 300", {"RBS_PIPE_MATERIAL_PARAM": stand_in.text("PVC")})])
        self.assertEqual(dto["material"], "PVC")

    def test_ids_that_do_not_resolve_stay_visible(self):
        # A positive id points to an element that is gone or unreadable. Ids below -1 name
        # Revit's own built-in objects, so they are set values. Only -1 means "no element".
        for value in (4242, -2000011):
            dto = extract(stand_in.Element(10, "Wall", {
                "MATERIAL_ID_PARAM": stand_in.reference(value), "PHASE_DEMOLISHED": stand_in.reference(value),
            }), WALLS)
            self.assertEqual(dto["material"], str(value))
            self.assertEqual(dto["phase_demolished"], str(value))
            self.assertIn("DEMOLISHED_ELEMENT", rules(dto))

    def test_assembly_code_is_read_under_its_old_and_its_new_api_name(self):
        # The API packages up to 2025 call it UNIFORMAT_CODE, those from 2026 on ASSEMBLY_CODE.
        # Without the display name the result must not depend on an English Revit.
        for name in ("UNIFORMAT_CODE", "ASSEMBLY_CODE"):
            dto = extract(stand_in.Element(10, "Wall", {name: stand_in.text("B2010")}), WALLS)
            self.assertEqual(dto["parameters"]["assembly_code"], "B2010", name)

    def test_zero_quantity_is_a_value_and_does_not_fall_through(self):
        element = stand_in.Element(10, "Wall", {"HOST_AREA_COMPUTED": stand_in.number(0.0)},
                                   {"Area": stand_in.number(50.0)})
        self.assertEqual(first_double([element], "AREA", ["HOST_AREA_COMPUTED"], ["Area"]), 0.0)


if __name__ == "__main__":
    unittest.main()
