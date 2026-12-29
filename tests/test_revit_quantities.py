# -*- coding: utf-8 -*-
"""Cases in which Revit's data model could turn into a wrong estimating number.

Each case follows the public Revit API documentation. The stand-in only repeats what that
documentation says, so a passing test is no proof of what a real model returns.
Expected values are worked out by hand from feet: 1 ft = 0.3048 m, 1 sq ft = 0.09290304 m2,
1 cu ft = 0.028316846592 m3.
"""
from __future__ import absolute_import

import io
import os
import unittest

from tests import revit_stand_in as stand_in

stand_in.install()

from revit_estimating.aggregation import aggregate_primary_quantities, quantity_delta
from revit_estimating.audit import audit_element, audit_model
from revit_estimating.diff import compare_snapshots
from revit_estimating.revit_adapter import extract_element, extract_model

FOUNDATIONS = {"name": "Structural Foundations", "primary_quantity": "VOLUME"}
FLOORS = {"name": "Floors", "primary_quantity": "AREA"}
CONDUITS = {"name": "Conduits", "primary_quantity": "LENGTH"}
FITTINGS = {"name": "Conduit Fittings", "primary_quantity": "COUNT"}
CONCRETE, INSULATION = 5, 6
MATERIALS = [stand_in.Element(CONCRETE, "Concrete"), stand_in.Element(INSULATION, "Insulation")]
USER = 4711  # id of a parameter that a user or a family made


def extract(element, spec, others=()):
    doc = stand_in.Document("Model", [element] + list(others))
    return extract_element(element, stand_in.context(doc), spec)


def rules(dto):
    return set(issue["rule_id"] for issue in audit_element(dto))


def slab(materials, structural=CONCRETE, total=250.0, element_id=10):
    """Foundation slab 10 ft x 20 ft: 1 ft of concrete (200 cu ft) on 0.25 ft of insulation (50 cu ft)."""
    return extract(stand_in.Element(element_id, "Slab", {
        "STRUCTURAL_MATERIAL_PARAM": stand_in.reference(structural),
        "HOST_AREA_COMPUTED": stand_in.number(200.0), "HOST_VOLUME_COMPUTED": stand_in.number(total),
    }, materials=materials), FOUNDATIONS, MATERIALS)


def volumes(elements):
    return dict((row["material"], row["quantity"]) for row in aggregate_primary_quantities(elements))


class LayeredMaterialTests(unittest.TestCase):
    def assert_volumes(self, elements, expected):
        found = volumes(elements)
        self.assertEqual(sorted(found), sorted(expected))
        for name in expected:
            self.assertAlmostEqual(found[name], expected[name], places=5)

    def test_each_layer_has_its_own_volume_row(self):
        # Before: one row "Concrete" with 7.079212 m3, a quarter more concrete than there is.
        self.assert_volumes([slab({CONCRETE: 200.0, INSULATION: 50.0})],
                            {"Concrete": 5.663369, "Insulation": 1.415842})

    def test_volume_without_a_known_material_stays_in_the_totals(self):
        self.assert_volumes([slab({CONCRETE: 200.0, 4242: 25.0}), slab({}, element_id=11)],
                            {"Concrete": 5.663369 + 7.079212, "4242": 0.707921, "": 0.707921})

    def test_layers_that_exceed_the_element_are_not_used_and_are_reported(self):
        dto = slab({CONCRETE: 200.0, INSULATION: 150.0})
        self.assert_volumes([dto], {"Concrete": 7.079212})
        self.assertIn("MATERIAL_VOLUMES_EXCEED_ELEMENT", rules(dto))
        self.assertNotIn("MATERIAL_VOLUMES_EXCEED_ELEMENT", rules(slab({CONCRETE: 200.0, INSULATION: 50.0})))

    def test_a_layer_change_with_the_same_total_is_a_change(self):
        before, after = slab({CONCRETE: 200.0, INSULATION: 50.0}), slab({CONCRETE: 225.0, INSULATION: 25.0})
        deltas = dict((row["material"], row["delta"]) for row in quantity_delta([before], [after]))
        self.assertAlmostEqual(deltas["Concrete"], 0.707921, places=5)
        self.assertAlmostEqual(deltas["Insulation"], -0.707921, places=5)
        result = compare_snapshots({"schema_version": "0.1", "elements": [before]},
                                   {"schema_version": "0.1", "elements": [after]})
        self.assertEqual([item["field"] for item in result["modified"][0]["changes"]], ["quantities.by_material"])

    def test_the_only_material_of_an_element_fills_a_missing_name(self):
        dto = slab({CONCRETE: 250.0}, structural=-1)
        self.assertEqual(dto["material"], "Concrete")
        self.assert_volumes([dto], {"Concrete": 7.079212})

    def test_a_layered_floor_has_its_area_once(self):
        dto = extract(stand_in.Element(10, "Floor", {
            "STRUCTURAL_MATERIAL_PARAM": stand_in.reference(CONCRETE), "HOST_AREA_COMPUTED": stand_in.number(200.0),
            "HOST_VOLUME_COMPUTED": stand_in.number(250.0),
        }, materials={CONCRETE: 200.0, INSULATION: 50.0}), FLOORS, MATERIALS)
        self.assert_volumes([dto], {"Concrete": 18.580608})
        self.assertEqual([(item["material"], item["volume_m3"]) for item in dto["quantities"]["by_material"]],
                         [("Concrete", 5.663369), ("Insulation", 1.415842)])


class QuantityParameterTests(unittest.TestCase):
    def test_the_length_of_a_whole_run_is_not_the_length_of_one_conduit(self):
        # CableTrayConduitRunBase.Length: "The length of the whole (cable tray or conduit) run".
        element = stand_in.Element(10, "Conduit", {"RBS_CABLETRAYCONDUITRUN_LENGTH_PARAM": stand_in.number(100.0)})
        element.Location = stand_in.LocationCurve(10.0)
        self.assertEqual(extract(element, CONDUITS)["primary_quantity_value"], 3.048)
        element.Location = None
        self.assertIsNone(extract(element, FITTINGS)["quantities"]["length_m"])

    def test_a_parameter_that_somebody_named_area_is_not_a_measured_area(self):
        # Element.LookupParameter: user parameters can have the name of a built-in one.
        for spec in ("number", "Area"):
            dto = extract(stand_in.Element(10, "Floor", {}, {
                "Area": stand_in.number(50.0, spec=spec, parameter_id=USER)}), FLOORS)
            self.assertIsNone(dto["primary_quantity_value"])
            self.assertIn("INVALID_PRIMARY_QUANTITY", rules(dto))

    def test_revits_own_length_found_by_name_is_used_whatever_the_order(self):
        own = stand_in.number(10.0, spec="Length")
        typed = stand_in.number(99.0, spec="Length", parameter_id=USER)
        for found in ([own, typed], [typed, own]):
            dto = extract(stand_in.Element(10, "Conduit", {}, {"Length": found}), CONDUITS)
            self.assertEqual(dto["primary_quantity_value"], 3.048)

    def test_a_size_typed_as_a_plain_number_is_not_read_as_feet(self):
        # 300 typed as millimetres would become 91440 mm.
        for legacy in (False, True):
            def size(value, spec):
                parameter = stand_in.number(value, spec=spec, parameter_id=USER, legacy=legacy)
                return extract(stand_in.Element(10, "Conduit", {}, {"Diameter": parameter}), CONDUITS)["size"]["diameter_mm"]
            self.assertIsNone(size(300.0, "number"))
            self.assertEqual(size(1.0, "ConduitSize"), 304.8)


class LinkTests(unittest.TestCase):
    def model(self, links, elements=()):
        return extract_model(stand_in.Document("Host", elements, links=links))

    def floor(self, element_id=20, phase=2):
        return stand_in.Element(element_id, "Floor", {
            "HOST_AREA_COMPUTED": stand_in.number(100.0), "PHASE_CREATED": stand_in.reference(phase)})

    def building(self, title, links=(), elements=()):
        return stand_in.Document(title, elements, {"OST_Floors": [self.floor()]}, links=links)

    def test_a_link_inside_a_link_that_was_not_read_is_reported(self):
        # Without a finding the quantities of the inner model are missing and nobody is told.
        for attachment, severity in (("Attachment", "HIGH"), ("Overlay", "INFO")):
            inner = stand_in.RevitLinkInstance(40, "Inner : 1", None, type_id=41)
            outer = self.building("Outer", [inner], [stand_in.RevitLinkType(41, attachment)])
            result = self.model([stand_in.RevitLinkInstance(30, "Outer : 1", outer, stand_in.Shift(0.0))])
            self.assertEqual([(item["rule_id"], item["severity"]) for item in result["link_issues"]],
                             [("NESTED_LINK_NOT_EXTRACTED", severity)])
            self.assertIn("Inner : 1", result["link_issues"][0]["message"])

    def test_a_link_inside_a_link_that_the_host_lists_is_read_once_and_not_reported(self):
        inner = self.building("Inner")
        outer = self.building("Outer", [stand_in.RevitLinkInstance(40, "Inner : 1", inner, type_id=41)],
                              [stand_in.RevitLinkType(41)])
        result = self.model([
            stand_in.RevitLinkInstance(30, "Outer : 1", outer, stand_in.Shift(0.0), type_id=32),
            stand_in.RevitLinkInstance(31, "Inner : 1", inner, stand_in.Shift(0.0), type_id=33),
        ], [stand_in.RevitLinkType(32), stand_in.RevitLinkType(33, nested=True)])
        self.assertEqual(result["link_issues"], [])
        self.assertEqual([item["source_document"] for item in result["elements"]], ["Outer", "Inner"])

    def test_a_third_level_that_the_host_does_not_list_is_reported(self):
        middle = self.building("Middle", [stand_in.RevitLinkInstance(45, "Deep : 1", None)])
        outer = self.building("Outer", [stand_in.RevitLinkInstance(40, "Middle : 1", middle)])
        result = self.model([
            stand_in.RevitLinkInstance(30, "Outer : 1", outer, stand_in.Shift(0.0)),
            stand_in.RevitLinkInstance(31, "Middle : 1", middle, stand_in.Shift(0.0), type_id=33),
        ], [stand_in.RevitLinkType(33, nested=True)])
        self.assertEqual([item["values"]["link_instance_name"] for item in result["link_issues"]], ["Deep : 1"])

    def test_an_inner_overlay_that_the_host_lists_is_no_unloaded_link(self):
        # Revit does not load it on purpose. A top-level link without a document stays a HIGH finding.
        outer = self.building("Outer", [stand_in.RevitLinkInstance(40, "Inner : 1", None, type_id=41)],
                              [stand_in.RevitLinkType(41, "Overlay")])
        result = self.model([
            stand_in.RevitLinkInstance(30, "Outer : 1", outer, stand_in.Shift(0.0)),
            stand_in.RevitLinkInstance(31, "Inner : 1", None, type_id=33),
            stand_in.RevitLinkInstance(32, "Gone : 1", None, type_id=34),
        ], [stand_in.RevitLinkType(33, "Overlay", nested=True), stand_in.RevitLinkType(34, "Overlay")])
        self.assertEqual([(item["rule_id"], item["severity"], item["values"]["link_instance_name"])
                          for item in result["link_issues"]],
                         [("LINK_UNLOADED", "HIGH", "Gone : 1"), ("NESTED_LINK_NOT_EXTRACTED", "INFO", "Inner : 1")])

    def test_the_same_model_linked_directly_does_not_hide_the_inner_one(self):
        inner = self.building("Inner")
        outer = self.building("Outer", [stand_in.RevitLinkInstance(40, "Inner : 1", inner, type_id=41)],
                              [stand_in.RevitLinkType(41)])
        result = self.model([
            stand_in.RevitLinkInstance(30, "Outer : 1", outer, stand_in.Shift(0.0), type_id=32),
            stand_in.RevitLinkInstance(31, "Inner : 2", inner, stand_in.Shift(0.0), type_id=33),
        ], [stand_in.RevitLinkType(32), stand_in.RevitLinkType(33)])
        self.assertEqual([item["rule_id"] for item in result["link_issues"]], ["NESTED_LINK_NOT_EXTRACTED"])

    def test_elements_of_a_link_placed_in_a_design_option_carry_that_option(self):
        option = stand_in.DesignOption(50, "Option 2", 60)
        result = self.model([
            stand_in.RevitLinkInstance(30, "Garage : 1", self.building("Garage"), stand_in.Shift(0.0)),
            stand_in.RevitLinkInstance(31, "Garage : 2", self.building("Garage"), stand_in.Shift(9.0),
                                       design_option=option),
        ], [stand_in.Element(60, "Parking")])
        rows = aggregate_primary_quantities(result["elements"])
        self.assertEqual([(row["design_option"], row["quantity"]) for row in rows],
                         [("", 9.290304), ("Parking : Option 2", 9.290304)])

    def test_phase_ids_are_resolved_in_the_model_they_come_from(self):
        linked = self.building("Linked", elements=[stand_in.Element(2, "Stage A")])
        host = stand_in.Document("Host", [stand_in.Element(2, "New Construction")], {"OST_Floors": [self.floor(10)]},
                                 links=[stand_in.RevitLinkInstance(30, "Linked : 1", linked, stand_in.Shift(0.0))])
        self.assertEqual([item["phase_created"] for item in extract_model(host)["elements"]],
                         ["New Construction", "Stage A"])


class DesignOptionTests(unittest.TestCase):
    SETS = [stand_in.Element(60, "Roof"), stand_in.Element(61, "Entrance")]

    def floor(self, element_id, option):
        return extract(stand_in.Element(element_id, "Floor", {"HOST_AREA_COMPUTED": stand_in.number(100.0)},
                                        design_option=option), FLOORS, self.SETS)

    def test_options_with_the_same_name_in_two_sets_have_their_own_rows(self):
        rows = aggregate_primary_quantities([
            self.floor(10, stand_in.DesignOption(50, "Option 1", 60, primary=True)),
            self.floor(11, stand_in.DesignOption(51, "Option 1", 61, primary=True)),
            self.floor(12, stand_in.DesignOption(52, "Option 2", 61)),
        ])
        self.assertEqual([(row["design_option"], row["quantity"]) for row in rows], [
            ("Entrance : Option 1 (primary)", 9.290304), ("Entrance : Option 2", 9.290304),
            ("Roof : Option 1 (primary)", 9.290304),
        ])

    def test_an_option_without_a_readable_name_does_not_stop_the_extraction_or_join_the_main_model(self):
        class Unreadable(stand_in.DesignOption):
            Name = property(lambda self: 1 / 0, lambda self, value: None)
        self.assertEqual(self.floor(10, Unreadable(50, "", 60))["design_option"], "Roof : option 50")

    def test_primary_is_not_written_twice(self):
        option = stand_in.DesignOption(50, "Option 1 (primary)", 60, primary=True)
        self.assertEqual(self.floor(10, option)["design_option"], "Roof : Option 1 (primary)")


class GroupTests(unittest.TestCase):
    """The members of every placed group are elements of their own; a group is no pay item itself."""
    def floors(self, first_id, copies):
        return [extract(stand_in.Element(first_id + index, "Floor", {"HOST_AREA_COMPUTED": stand_in.number(100.0)}), FLOORS)
                for index in range(copies)]

    def test_three_copies_of_a_group_count_three_times(self):
        rows = aggregate_primary_quantities(self.floors(10, 3))
        self.assertEqual([(row["quantity"], row["element_count"]) for row in rows], [(27.870912, 3)])

    def test_editing_a_group_gives_new_ids_and_no_quantity_change(self):
        self.assertEqual([row["delta"] for row in quantity_delta(self.floors(10, 3), self.floors(20, 3))], [0.0])


class LiveTestPageTests(unittest.TestCase):
    """docs/LIVE_TEST.md promises numbers to a person in Revit. They have to follow from the drawn sizes."""
    FOOT = 0.3048
    PHASES = [stand_in.Element(2, "New Construction")]

    def element(self, element_id, bic, unit, size, **options):
        """``size`` is in metres, square metres or cubic metres; Revit would hold it in feet."""
        power = {"CURVE_ELEM_LENGTH": 1, "HOST_AREA_COMPUTED": 2, "HOST_VOLUME_COMPUTED": 3}[unit]
        demolished = options.pop("demolished", -1)
        return bic, stand_in.Element(element_id, bic, {
            unit: stand_in.number(size / self.FOOT ** power), "PHASE_CREATED": stand_in.reference(2),
            "PHASE_DEMOLISHED": stand_in.reference(demolished),
        }, **options)

    def model(self, wall_length):
        cubic = self.FOOT ** 3
        drawn = [
            self.element(10, "OST_Walls", "HOST_AREA_COMPUTED", wall_length * 3.0),
            self.element(11, "OST_Walls", "HOST_AREA_COMPUTED", 5.0 * 3.0, demolished=2),
            self.element(12, "OST_Floors", "HOST_AREA_COMPUTED", 4.0 * 6.0),
            self.element(13, "OST_Floors", "HOST_AREA_COMPUTED", 1.0 * 2.0),
            self.element(14, "OST_Floors", "HOST_AREA_COMPUTED", 1.0 * 2.0),
            self.element(15, "OST_Floors", "HOST_AREA_COMPUTED", 1.0 * 2.0),
            self.element(16, "OST_Floors", "HOST_AREA_COMPUTED", 2.5 * 3.0,
                         design_option=stand_in.DesignOption(50, "Option 1", 60, primary=True)),
            self.element(17, "OST_StructuralFoundation", "HOST_VOLUME_COMPUTED", 5.0 * 4.0 * 0.35,
                         materials={CONCRETE: 5.0 * 4.0 * 0.3 / cubic, INSULATION: 5.0 * 4.0 * 0.05 / cubic}),
            self.element(18, "OST_PipeCurves", "CURVE_ELEM_LENGTH", 8.0),
        ]
        categories = {}
        for bic, element in drawn:
            categories.setdefault(bic, []).append(element)
        return stand_in.Document("model", self.PHASES + MATERIALS + [stand_in.Element(60, "Option Set 1")], categories)

    def page(self):
        with io.open(os.path.join(stand_in.ROOT, "docs", "LIVE_TEST.md"), encoding="utf-8") as stream:
            return stream.read()

    def test_the_expected_rows_follow_from_the_drawn_sizes(self):
        rows = [[cell.strip() for cell in line.strip("|\n").split("|")] for line in self.page().split("\n")
                if line.startswith("| ")][1:]
        promised = sorted((row[3], "%.3f" % float(row[4]), row[5], int(row[6])) for row in rows)
        elements = extract_model(self.model(12.0))["elements"]
        found = sorted((row["category"], "%.3f" % row["quantity"], row["unit"], row["element_count"])
                       for row in aggregate_primary_quantities(elements))
        self.assertEqual(len(rows), 7)
        self.assertEqual(found, promised)
        self.assertIn("%d elements reviewed" % len(elements), self.page())

    def test_the_expected_change_and_the_linked_total_follow_from_the_drawn_sizes(self):
        before, after = (extract_model(self.model(length))["elements"] for length in (12.0, 14.0))
        result = compare_snapshots({"schema_version": "0.1", "elements": before}, {"schema_version": "0.1", "elements": after})
        changed = [(row["category"], "%+.3f" % row["delta"]) for row in result["quantity_deltas"] if row["delta"]]
        self.assertEqual(changed, [("Walls", "+6.000")])
        summary = result["summary"]
        self.assertEqual([summary[name] for name in ("ADDED", "REMOVED", "MODIFIED", "UNCHANGED")], [0, 0, 1, 8])
        for text in ("**+6.000**", "added 0, removed 0, modified 1, unchanged 8"):
            self.assertIn(text, self.page())
        linked = self.model(14.0)
        host = stand_in.Document("host", links=[
            stand_in.RevitLinkInstance(30 + index, "model : %d" % index, linked, stand_in.Shift(0.0)) for index in (1, 2)])
        rows = aggregate_primary_quantities(extract_model(host)["elements"])
        walls = [("%.3f" % row["quantity"], row["element_count"]) for row in rows
                 if row["category"] == "Walls" and not row["phase_demolished"]]
        self.assertEqual(walls, [("84.000", 2)])
        self.assertIn("**84.000** M2 and a count of 2", self.page())


class ReportTests(unittest.TestCase):
    def test_nested_link_finding_reaches_the_audit_table(self):
        inner = stand_in.RevitLinkInstance(40, "Inner : 1", None)
        host = stand_in.Document("Host", links=[stand_in.RevitLinkInstance(
            30, "Outer : 1", stand_in.Document("Outer", links=[inner]), stand_in.Shift(0.0))])
        result = extract_model(host)
        self.assertEqual([(item["rule_id"], item["severity"]) for item in audit_model([], result["link_issues"])],
                         [("NESTED_LINK_NOT_EXTRACTED", "HIGH")])


if __name__ == "__main__":
    unittest.main()