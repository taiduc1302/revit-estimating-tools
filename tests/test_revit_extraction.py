# -*- coding: utf-8 -*-
"""Run extract_model, the collectors and the four buttons against a stand-in for Revit.

These tests show that the code paths run and how failures surface. They do not
show what Revit returns, that the ribbon loads, or that a real model stays
unchanged. See docs/TESTING.md.
"""
from __future__ import absolute_import

import io
import json
import os
import shutil
import tempfile
import unittest

from tests import revit_stand_in as stand_in

pyrevit = stand_in.install()

from revit_estimating.audit import audit_model
from revit_estimating.config import load_category_specs
from revit_estimating.revit_adapter import extract_model
from revit_estimating.validation import validate_comparison_folder, validate_snapshot_folder

TAB = os.path.join(stand_in.ROOT, "RevitEstimating.extension", "Estimating.tab")
AUDIT = os.path.join(TAB, "Model.panel", "Model Audit.pushbutton", "script.py")
EXTRACT = os.path.join(TAB, "Model.panel", "Extract Snapshot.pushbutton", "script.py")
COMPARE = os.path.join(TAB, "Changes.panel", "Compare Revision.pushbutton", "script.py")
PACKAGE = os.path.join(TAB, "Export.panel", "Estimating Package.pushbutton", "script.py")
NEW = stand_in.Element(2, "New Construction")


def wall(element_id, area=100.0, demolished=-1, kind=stand_in.Element):
    element = kind(element_id, "Wall", {
        "PHASE_CREATED": stand_in.reference(2), "PHASE_DEMOLISHED": stand_in.reference(demolished),
        "HOST_AREA_COMPUTED": stand_in.number(area),
    })
    element.Location = stand_in.LocationPoint(10.0, 0.0, 0.0)
    return element


def model(walls, **options):
    categories = {"OST_Walls": walls}
    categories.update(options.pop("categories", {}))
    return stand_in.Document("Host", [NEW], categories, **options)


class ExtractModelTests(unittest.TestCase):
    def test_host_and_repeated_loaded_link(self):
        linked = stand_in.Document("Linked", [NEW], {"OST_Walls": [wall(20)]})
        result = extract_model(model([wall(10)], links=[
            stand_in.RevitLinkInstance(30, "Linked : 1", linked, stand_in.Shift(100.0)),
            stand_in.RevitLinkInstance(31, "Linked : 2", linked, stand_in.Shift(200.0)),
        ]))
        self.assertEqual(result["link_issues"], [])
        self.assertEqual(result["skipped_categories"], [])
        found = dict((item["element_key"], item["location"]["x_m"]) for item in result["elements"])
        self.assertEqual(found, {
            "HOST:uid-10": 3.048, "LINK:uid-30:uid-20": 33.528, "LINK:uid-31:uid-20": 64.008,
        })
        scopes = [item["source_scope_key"] for item in result["model_metadata"]["linked_models"]]
        self.assertEqual(scopes, ["LINK:uid-30", "LINK:uid-31"])

    def test_link_without_transform_gives_no_location_and_an_issue(self):
        linked = stand_in.Document("Linked", [NEW], {"OST_Walls": [wall(20)]})
        result = extract_model(model([], links=[stand_in.RevitLinkInstance(30, "Linked : 1", linked)]))
        self.assertEqual([item["rule_id"] for item in result["link_issues"]], ["LINK_TRANSFORM_UNAVAILABLE"])
        self.assertIsNone(result["elements"][0]["location"])

    def test_unloaded_link_failing_category_and_failing_element_are_high_issues(self):
        result = extract_model(model(
            [wall(10), wall(11, kind=stand_in.UnreadableElement)],
            categories={"OST_Floors": RuntimeError("collector failed")},
            links=[stand_in.RevitLinkInstance(30, "Missing : 1")],
        ))
        self.assertEqual([item["element_id"] for item in result["elements"]], [10])
        self.assertEqual([item["category"] for item in result["skipped_categories"]], ["Floors"])
        issues = [item for item in audit_model(result["elements"], result["link_issues"]) if item["severity"] == "HIGH"]
        self.assertEqual(sorted(item["rule_id"] for item in issues), [
            "CATEGORY_COLLECTION_FAILED", "ELEMENT_EXTRACTION_FAILED", "LINK_UNLOADED",
        ])

    def test_every_governed_category_is_collected(self):
        categories = dict((spec["bic"], [stand_in.Element(100 + index, "Item")])
                          for index, spec in enumerate(load_category_specs()))
        result = extract_model(stand_in.Document("Host", [], categories))
        self.assertEqual(result["link_issues"], [])
        self.assertEqual(sorted(item["category"] for item in result["elements"]),
                         sorted(spec["name"] for spec in load_category_specs()))

    def test_only_listed_parameter_names_are_requested(self):
        # Nothing has a value here, so every fallback name is asked for once.
        element = stand_in.Element(10, "Item", type_id=11)
        doc = stand_in.Document("Host", [stand_in.Element(11, "Type")], {"OST_PipeCurves": [element]})
        doc.ProjectInformation = stand_in.Element(12)
        del pyrevit.DB.BuiltInParameter.unknown[:]
        self.assertEqual(len(extract_model(doc)["elements"]), 1)
        self.assertEqual(pyrevit.DB.BuiltInParameter.unknown, [])


class StandInGuardTests(unittest.TestCase):
    def test_any_attempt_to_write_stops_the_test(self):
        db = pyrevit.DB
        for write in (db.Transaction, db.SubTransaction, db.TransactionGroup, stand_in.text("x").Set,
                      stand_in.Document("Host").Delete):
            self.assertRaises(stand_in.ModelWriteAttempt, write, "anything")
        self.assertFalse(issubclass(stand_in.ModelWriteAttempt, Exception))


class ButtonTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.root)

    def folders(self):
        return sorted(os.path.join(self.root, name) for name in os.listdir(self.root))

    def snapshot(self, walls):
        before = set(self.folders())
        session = stand_in.ButtonSession(model(walls), folder=self.root).run(EXTRACT)
        self.assertEqual((session.alerts, session.exited), ([], False))
        created = set(self.folders()) - before
        self.assertEqual(len(created), 1)
        return created.pop()

    def assert_cancelled(self, session):
        self.assertTrue(session.exited)
        self.assertEqual((session.alerts, session.output.lines, self.folders()), ([], [], []))

    def test_model_audit(self):
        session = stand_in.ButtonSession(model([wall(10)])).run(AUDIT)
        self.assertEqual((session.alerts, session.exited), ([], False))
        rules = [row[1] for row in session.output.tables[0][1]]
        self.assertEqual(sorted(rules), ["MISSING_LEVEL", "MISSING_MATERIAL", "MISSING_TYPE"])

    def test_model_audit_reports_a_failure_and_stops(self):
        session = stand_in.ButtonSession(None).run(AUDIT)
        self.assertEqual((len(session.alerts), session.exited, session.output.lines), (1, True, []))

    def test_extract_snapshot_writes_a_valid_package(self):
        folder = self.snapshot([wall(10), wall(11, demolished=2)])
        self.assertEqual(validate_snapshot_folder(folder), [])
        with io.open(os.path.join(folder, "raw_snapshot.json"), encoding="utf-8") as stream:
            elements = json.loads(stream.read())["elements"]
        self.assertEqual([item["phase_demolished"] for item in elements], [None, "New Construction"])

    def test_extract_snapshot_cancel(self):
        self.assert_cancelled(stand_in.ButtonSession(model([wall(10)]), folder=None).run(EXTRACT))

    def test_compare_revision_shows_demolition_as_two_labelled_rows(self):
        before, after = self.snapshot([wall(10)]), self.snapshot([wall(10, demolished=2)])
        session = stand_in.ButtonSession(files=[
            os.path.join(before, "raw_snapshot.json"), os.path.join(after, "raw_snapshot.json"),
        ], folder=self.root).run(COMPARE)
        self.assertEqual((session.alerts, session.exited), ([], False))
        columns, rows = session.output.tables[0]
        shown = [dict(zip(columns, row)) for row in rows]
        self.assertTrue(all(len(row) == len(columns) for row in rows))
        self.assertEqual([(row["Phase demolished"], row["Delta"]) for row in shown],
                         [("", -9.290304), ("New Construction", 9.290304)])
        comparison = [path for path in self.folders() if "RevisionComparison" in path]
        self.assertEqual(validate_comparison_folder(comparison[0]), [])

    def test_compare_revision_cancel_at_each_dialog(self):
        for files in ([None], ["a.json", None], ["a.json", "b.json"]):
            self.assert_cancelled(stand_in.ButtonSession(files=files, folder=None).run(COMPARE))

    def test_estimating_package(self):
        folder = self.snapshot([wall(10)])
        session = stand_in.ButtonSession(folder=folder).run(PACKAGE)
        self.assertEqual((session.alerts, session.exited), ([], False))
        self.assertTrue(os.path.isfile(folder + "_EstimatingPackage.zip"))

    def test_estimating_package_cancel(self):
        self.assert_cancelled(stand_in.ButtonSession(folder=None).run(PACKAGE))


if __name__ == "__main__":
    unittest.main()
