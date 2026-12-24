# -*- coding: utf-8 -*-
"""Demolished, existing and design-option quantities stay apart from new work."""
from __future__ import absolute_import

import os
import shutil
import tempfile
import unittest

from tests import revit_stand_in as stand_in

stand_in.install()

from revit_estimating.aggregation import aggregate_primary_quantities, quantity_delta
from revit_estimating.config import category_config_evidence
from revit_estimating.comparison_export import write_revision_comparison
from revit_estimating.diff import compare_snapshots
from revit_estimating.evidence import DELTA_COLUMNS, QUANTITY_COLUMNS
from revit_estimating.hashing import sha256_file
from revit_estimating.manifest import build_manifest
from revit_estimating.revit_adapter import extract_element
from revit_estimating.serialization import csv_text, read_json, write_json, write_text
from revit_estimating.snapshot import build_raw_snapshot, write_snapshot_package
from revit_estimating.validation import validate_comparison_folder, validate_snapshot_folder, validate_snapshot_input_file

WALLS = {"name": "Walls", "primary_quantity": "AREA"}
SEPARATING_COLUMNS = ["phase_created", "phase_demolished", "design_option"]
PHASES = [stand_in.Element(1, "Existing"), stand_in.Element(2, "New Construction")]


def wall(element_id, created=2, demolished=-1, option=None):
    """One 100 square foot wall read by the real extraction code."""
    element = stand_in.Element(element_id, "Wall", {
        "PHASE_CREATED": stand_in.reference(created), "PHASE_DEMOLISHED": stand_in.reference(demolished),
        "HOST_AREA_COMPUTED": stand_in.number(100.0),
    }, design_option=option)
    return extract_element(element, stand_in.context(stand_in.Document("Model", PHASES + [element])), WALLS)


def labels(row):
    return tuple(row[name] for name in SEPARATING_COLUMNS)


def quantities(elements):
    return dict((labels(row), (row["quantity"], row["element_count"])) for row in aggregate_primary_quantities(elements))


class SeparationTests(unittest.TestCase):
    def test_new_wall_and_demolished_option_wall_are_two_rows(self):
        self.assertEqual(quantities([wall(10), wall(11, demolished=2, option="Option 2")]), {
            ("New Construction", "", ""): (9.290304, 1),
            ("New Construction", "New Construction", "Option 2"): (9.290304, 1),
        })

    def test_every_status_has_its_own_row_and_nothing_is_dropped(self):
        rows = quantities([
            wall(10), wall(11), wall(12, created=1), wall(13, created=1, demolished=2),
            wall(14, option="Option 1"), wall(15, option="Option 2"),
        ])
        self.assertEqual(rows, {
            ("New Construction", "", ""): (18.580608, 2),
            ("Existing", "", ""): (9.290304, 1),
            ("Existing", "New Construction", ""): (9.290304, 1),
            ("New Construction", "", "Option 1"): (9.290304, 1),
            ("New Construction", "", "Option 2"): (9.290304, 1),
        })

    def test_demolition_between_revisions_is_a_change_not_zero(self):
        deltas = dict((labels(row), row["delta"]) for row in quantity_delta([wall(10)], [wall(10, demolished=2)]))
        self.assertEqual(deltas, {
            ("New Construction", "", ""): -9.290304,
            ("New Construction", "New Construction", ""): 9.290304,
        })

    def test_move_into_a_design_option_is_a_change_not_zero(self):
        deltas = dict((labels(row), row["delta"]) for row in quantity_delta([wall(10)], [wall(10, option="Option 2")]))
        self.assertEqual(deltas, {
            ("New Construction", "", ""): -9.290304, ("New Construction", "", "Option 2"): 9.290304,
        })

    def test_csv_columns_show_the_separation(self):
        for name in SEPARATING_COLUMNS:
            self.assertIn(name, QUANTITY_COLUMNS)
            self.assertIn(name, DELTA_COLUMNS)


class OldLayoutTests(unittest.TestCase):
    """Packages written before the separation are rejected, never read as current ones."""
    def setUp(self):
        self.root = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.root)

    def package(self, elements):
        manifest = build_manifest("Model", {"project_name": "Model"}, len(elements), 0,
                                  {"categories": category_config_evidence()}, created_at="2026-01-01T00:00:00Z")
        return write_snapshot_package(self.root, manifest, elements, [])

    def rewrite(self, folder, manifest_name, name, content):
        write_text(os.path.join(folder, name), content)
        path = os.path.join(folder, manifest_name)
        manifest = read_json(path)
        manifest["evidence_hashes"][name] = sha256_file(os.path.join(folder, name))
        write_json(path, manifest)

    def test_snapshot_package_with_old_quantities_layout_is_rejected(self):
        elements = [wall(10)]
        folder = self.package(elements)
        self.assertEqual(validate_snapshot_folder(folder), [])
        old_columns = [name for name in QUANTITY_COLUMNS if name not in SEPARATING_COLUMNS]
        self.rewrite(folder, "manifest.json", "quantities.csv",
                     csv_text(aggregate_primary_quantities(elements), old_columns))
        findings = validate_snapshot_folder(folder)
        self.assertEqual([(item["code"], item["values"].get("file")) for item in findings],
                         [("DERIVED_EVIDENCE_MISMATCH", "quantities.csv")])

    def test_comparison_package_with_old_delta_layout_is_rejected(self):
        snapshots = []
        for name, elements in (("a", [wall(10)]), ("b", [wall(10, demolished=2)])):
            path = os.path.join(self.root, name + ".json")
            write_json(path, build_raw_snapshot({"schema_version": "0.1"}, elements, []))
            snapshots.append(path)
        result = compare_snapshots(read_json(snapshots[0]), read_json(snapshots[1]))
        folder = write_revision_comparison(self.root, result, snapshots[0], snapshots[1])
        self.assertEqual(validate_comparison_folder(folder), [])
        old_columns = [name for name in DELTA_COLUMNS if name not in SEPARATING_COLUMNS]
        self.rewrite(folder, "comparison_manifest.json", "quantity_deltas.csv",
                     csv_text(result["quantity_deltas"], old_columns))
        codes = [item["code"] for item in validate_comparison_folder(folder)]
        self.assertEqual(codes, ["DERIVED_EVIDENCE_MISMATCH"])

    def test_standalone_snapshot_with_unset_ids_as_text_is_rejected(self):
        old = dict(wall(10), phase_demolished="-1")
        # Without the check one unchanged wall gives two differences.
        self.assertEqual(sorted(row["delta"] for row in quantity_delta([old], [wall(10)])), [-9.290304, 9.290304])
        codes = {}
        for name, element in (("new", wall(10)), ("old", old), ("blank", dict(wall(10), system="  ")),
                              ("level", dict(wall(10), level="-1"))):
            path = os.path.join(self.root, name + ".json")
            write_json(path, build_raw_snapshot({"schema_version": "0.1"}, [element], []))
            codes[name] = [item["code"] for item in validate_snapshot_input_file(path, allow_standalone=True)]
        self.assertEqual(codes, {"new": [], "old": ["SNAPSHOT_UNSET_IDS_AS_TEXT"],
                                 "blank": ["SNAPSHOT_UNSET_IDS_AS_TEXT"], "level": []})


if __name__ == "__main__":
    unittest.main()
