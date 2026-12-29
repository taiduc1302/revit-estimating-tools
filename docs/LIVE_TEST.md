# Live test on one small model

Nobody has run these tools in Revit yet. This page is the first test: draw nine simple elements, press four buttons, compare the numbers. The drawing is meant to take about ten minutes for a person who knows Revit; that time is an estimate.

Work in a new, empty project. Do not use a real one. Save everything in `C:\revit-test`, because the result files contain the path of the model.

## 1. Install

1. Install pyRevit 7.x. Unpack `RevitEstimating.extension.zip`. In the unpacked `RevitEstimating.extension` folder run `powershell -ExecutionPolicy Bypass -File .\install.ps1`.
2. Start Revit. **Expect:** a tab **Estimating** with Model Audit, Extract Snapshot, Compare Revision and Estimating Package.

## 2. Draw

New project from a metric template with structure and pipes. Keep every element at least 2 m away from the next one, so that nothing joins. Type the sizes.

| No. | Draw | By hand | Category | Quantity | Unit | Count |
|---|---|---|---|---|---|---|
| 1 | Straight wall, 12 m long, unconnected height 3 m, no openings | 12 x 3 | Walls | 36.000 | M2 | 1 |
| 2 | Wall of the same type, 5 m long, 3 m high. Properties: Phase Demolished = New Construction | 5 x 3 | Walls | 15.000 | M2 | 1 |
| 3 | Flat floor 4 x 6 m. Then a floor of the same type 1 x 2 m, made into a group and copied twice | 4 x 6 + 3 x (1 x 2) | Floors | 30.000 | M2 | 4 |
| 4 | Manage > Design Options: new option set, edit Option 1, floor of the same type 2.5 x 3 m, finish editing | 2.5 x 3 | Floors | 7.500 | M2 | 1 |
| 5a | Structural foundation slab 5 x 4 m, new type with two layers: 300 mm concrete and 50 mm insulation, each with its own material | 5 x 4 x 0.300 | Structural Foundations | 6.000 | M3 | 1 |
| 5b | (the insulation of the same slab) | 5 x 4 x 0.050 | Structural Foundations | 1.000 | M3 | 1 |
| 6 | One straight pipe, 100 mm, 8 m long. Skip it if the template has no pipe type; then every element count below is one less | 8 | Pipes | 8.000 | M | 1 |

## 3. Press the buttons

1. Save the model as `C:\revit-test\model.rvt`.
2. **Model Audit.** **Expect:** 9 elements reviewed, 0 high. Write down the other three numbers.
3. **Extract Snapshot**, folder `C:\revit-test`. Open `quantities.csv` in the new folder. **Expect:** the seven rows above, equal to 0.001. Row 2 has a phase under `phase_demolished`, row 4 has the option set and the option under `design_option`, rows 5a and 5b have different names under `material`.
4. Make wall 1 longer, from 12 m to 14 m. Save. **Extract Snapshot** again.
5. **Compare Revision:** first the older `raw_snapshot.json`, then the newer one, then `C:\revit-test`. **Expect:** added 0, removed 0, modified 1, unchanged 8, and one row in the table: Walls, delta **+6.000** M2 (2 x 3).
6. **Estimating Package**, choose the first snapshot folder. **Expect:** a ZIP file next to it.
7. Close Revit. **Expect:** no question whether to save. A question means that a button changed the model.

## 4. If there are five more minutes: a linked model

1. New empty project. Link `model.rvt`, then copy the link once, so that it stands there twice. Save it as `C:\revit-test\host.rvt`. **Extract Snapshot.** **Expect:** every quantity twice, for example wall 1 with 2 x 14 x 3 = **84.000** M2 and a count of 2.
2. Manage Links > Unload. **Model Audit.** **Expect:** two high findings `LINK_UNLOADED`.

## 5. Send back

- the folder `C:\revit-test` as a ZIP file;
- for each row and each **Expect** above: right, or what stood there instead;
- where a quantity differs: the area, volume or length that Revit itself shows in Properties for that element;
- the Revit version and build, its language, the pyRevit version;
- a screenshot of every error message.

One wrong number is a useful result. Please do not adjust the model until it fits.

## What this test does not show

Ducts, conduits, cable trays, beams, equipment, openings, sloped floors, links inside links, large models, other languages and other Revit versions. They stay open in [issue #2](https://github.com/taiduc1302/revit-estimating-tools/issues/2).