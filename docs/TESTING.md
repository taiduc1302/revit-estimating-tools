# Testing

## Automated tests

From the repository root:

```bash
python -m unittest discover -s tests -v
```

GitHub Actions runs the dependency-free suite on supported Python versions, compiles the extension runtime/tests/tools, executes a golden revision comparison, builds the self-contained extension ZIP, and runs a synthetic comparison benchmark.

## Tests with a stand-in for Revit

`tests/revit_stand_in.py` replaces the parts of `pyrevit` that the extension uses. With it, `tests/test_revit_parameters.py`, `tests/test_quantity_separation.py`, `tests/test_revit_quantities.py` and `tests/test_revit_extraction.py` run the real adapter, the collectors and the four button scripts: host model, repeated links, a missing link transform, an unloaded link, a failing category, a failing element, and each dialog cancelled. Any attempt to open a transaction or write a parameter stops the test with an error that the runtime cannot catch.

What these tests do not prove:

- the values that Revit really returns, including the assumption that it reports `HasValue=true` for unset ids and blank text;
- that the tab and the buttons load in the pyRevit ribbon;
- that a real model stays unchanged;
- that extracted quantities match schedules or drawings.

All of that stays in the live checklist below.

## IronPython 2.7

pyRevit runs the button scripts on IronPython 2.7 by default. `tests/run_ironpython.py` runs the core, adapter and button tests on that engine:

```text
ipy.exe tests/run_ironpython.py
```

`tests/fixtures/ironpython_2_7_12_package.json` holds a snapshot package as that engine wrote it, so the tests on CPython also read a package from the other engine. After a change of the package format, write it again with `ipy.exe tests/run_ironpython.py --record-package`.

CI does this in the `ironpython-core` job with the public IronPython 2.7.12 package, pinned by SHA-512. It is needed for this check only and is not part of the extension. pyRevit ships its own build of 2.7.12, so the job checks the language level and standard library, not the pyRevit engine itself. The repository, installer, release and CLI tests need Python 3 and are left out.

## Golden fixtures

`tests/fixtures/baseline_snapshot.json` and `tests/fixtures/current_snapshot.json` provide a fixed regression case with:

- one modified pipe quantity;
- one removed wall;
- one added floor;
- one unchanged linked conduit;
- a host-model filename change between revisions.

Expected summary: 1 added, 1 removed, 1 modified, 0 possible-recreated, 1 unchanged. The fixture verifies that filename changes do not redefine host element identity and that quantity deltas remain stable.

## Offline commands

```bash
python tools/revit_estimating.py compare tests/fixtures/baseline_snapshot.json tests/fixtures/current_snapshot.json --output .ci-output --allow-standalone
python tools/revit_estimating.py validate <snapshot-folder>
python tools/revit_estimating.py package <snapshot-folder>
python tools/revit_estimating.py doctor RevitEstimating.extension
python tools/revit_estimating.py build-extension --output .ci-output/RevitEstimating.extension.zip --json
```

Comparison must fail on unsupported/missing schema versions, duplicate element keys, and invalid/orphaned snapshot packages. The golden JSON fixtures are intentionally standalone, so their CLI regression command uses the explicit `--allow-standalone` development override. Snapshot validation must also reject derived CSV drift even when its manifest hash was recomputed, verify the embedded `categories_config.json` against extraction provenance, and keep malformed evidence as findings rather than uncaught exceptions. Comparison validation must regenerate its CSV evidence from `revision_diff.json` and, when the original inputs remain available, recompute the full diff from baseline/current snapshots. Packaging must fail if snapshot integrity validation reports any finding. Installability tests copy only `RevitEstimating.extension` to a temporary directory, require standalone doctor success, import the copied runtime/config without repository neighbors, verify that repeated deterministic ZIP builds have the same SHA-256, extract the built ZIP, re-run standalone doctor, smoke-import the extracted core runtime, and prove that `deployment_manifest.json` detects changed or undeclared deployed files.

`tests/test_revit_quantities.py` holds the cases in which Revit's data model could give a wrong number: layers, whole-run lengths, user parameters with the name of a built-in one, option sets, links in options, links inside links and groups. They follow the public API documentation; what a real model returns is still open.

## Live Revit validation checklist

Start with `docs/LIVE_TEST.md`: one page, a small model that a person can draw, and the number to expect for each element. The list below is the full validation.

Automated tests do not replace a Revit test. Before calling a release production-ready, validate on representative models:

1. tab and all four buttons load in pyRevit;
2. Model Audit completes without starting a Revit transaction;
3. host and loaded links are discovered correctly;
4. supported categories extract expected family/type/system/material/level data;
5. Revit internal units normalize correctly against known measurements;
6. link-instance transforms produce sensible host-coordinate locations;
7. unloaded links are flagged;
8. snapshot files open, hashes validate, derived CSVs recompute from the JSON (numbers equal by value, everything else exactly), and embedded `categories_config.json` matches extraction provenance;
9. two controlled revisions produce expected added/removed/modified results and comparison recomputation matches `revision_diff.json`;
10. `Save As` / filename changes preserve host element identity;
11. repeated instances of one linked model stay distinct;
12. project-number/name mismatch warnings behave correctly for deliberate wrong-project tests;
13. linked elements never report link-local coordinates as host coordinates when transform resolution/application fails;
14. no model dirty-state change is caused by the extension;
15. demolished, existing and design-option elements have their own rows in `quantities.csv` and match Revit schedules filtered by the same phase and option.

Record Revit build, pyRevit version, model type and observed discrepancies for every live validation. Use `live-validation-template` to bind the test record to the exact deployment artifact, then run `validate-live-report` before release review. Follow `docs/RELEASE_CHECKLIST.md`; no release tag is permitted while `LIVE_REVIT_VALIDATED=false`.
