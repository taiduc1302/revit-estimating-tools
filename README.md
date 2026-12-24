# Revit Estimating Tools

A read-only toolbar for Autodesk Revit that gives an estimator quantities with evidence. It runs inside [pyRevit](https://github.com/pyrevitlabs/pyRevit).

**Status: in development. Nothing here has ever been run in Revit. Do not use its quantities for a bid.**

The code is not on this branch yet. It is in the draft [pull request #1](https://github.com/taiduc1302/revit-estimating-tools/pull/1). It stays a draft until a person has completed the test in Revit described in [issue #2](https://github.com/taiduc1302/revit-estimating-tools/issues/2).

## What it is meant to do

The toolbar has four buttons:

- **Model Audit** lists gaps in the model that matter for an estimate, such as a missing material, size or level, or a linked model that is not loaded.
- **Extract Snapshot** saves the elements and their lengths, areas, volumes and counts to JSON and CSV files, with a checksum for each file.
- **Compare Revision** compares two snapshots and shows what was added, removed or changed, and by how much.
- **Estimating Package** puts one snapshot into a ZIP file to pass on.

It only reads the model. It does not change it, does not price anything and sends nothing over the network.

## What has been checked and what has not

Automated tests cover the calculations, the file checks and the comparison without Revit. They cannot show that the toolbar loads, that Revit returns the expected values, or that the quantities agree with a Revit schedule or a drawing. That is what the test in issue #2 is for.

If you use Revit and would like to try it on a model with known quantities, please write in issue #2.

## Licence

[MIT](LICENSE)
