# Changelog

All notable changes to this project will be documented here.

## 0.1.0 - Unreleased

### Added

- pyRevit **Estimating** tab with Model Audit, Extract Snapshot, Compare Revision, and Estimating Package commands.
- Read-only extraction from host and loaded linked Revit models.
- Normalized Length, Area, Volume, and Count quantities.
- Estimating-oriented model audit rules and severity levels.
- Deterministic JSON/CSV snapshot packages and SHA-256 evidence hashes.
- Stable revision identity using logical host/link scope plus Revit `UniqueId`.
- Conservative `POSSIBLE_RECREATED` matching constrained to the same source scope.
- Revision quantity deltas with baseline/current source-document evidence.
- Offline snapshot and revision-comparison integrity validation.
- Self-contained `RevitEstimating.extension` runtime/config layout with deterministic deployment ZIP builder.
- Unified offline CLI for doctor / validate / compare / validate-comparison / package workflows.
- Golden baseline/current snapshot fixtures and regression comparison.
- Revision comparison manifests with hashes of both input snapshots and generated evidence files.
- GitHub Actions matrix tests on Python 3.8, 3.11, and 3.12.
- Static extension safety contract tests for read-only commands, bundle metadata, engine choice, context, and neutral naming.
- Revit/pyRevit API compatibility notes and a final offline audit report.
- HIGH `PROJECT_NUMBER_MISMATCH` warning for suspicious cross-project revision comparisons.
- SHA-256 provenance for the governed category configuration used by each extraction.
- Static IronPython-compatibility regression checks for runtime Python sources.
- Tests that run the Revit adapter, the collectors and the four button scripts against a stand-in for the Revit API, and a CI job that runs them on IronPython 2.7.12.

- `docs/LIVE_TEST.md`: a one-page first test in Revit with a small model and the expected number for each element. A test keeps the numbers equal to the drawn sizes, and the live-validation kit contains the page.

### Fixed

- A foundation with several materials no longer counts its whole volume as the structural material. It has one row per material, and `quantities.by_material` holds the volumes.
- The length of a whole conduit or cable tray run is no longer used as the length of one element.
- A number found by its display name is used only when Revit says that it is a length, area or volume, and for a quantity only when the parameter is Revit's own. Before, `300` typed into a plain number called `Diameter` was read as 300 feet.
- Options with the same name in two option sets no longer share a row: the option set is part of `design_option`. Elements of a link that stands in a design option carry that option instead of counting as main model.
- A link inside a link whose elements were not read is reported as `NESTED_LINK_NOT_EXTRACTED` instead of missing without a word.
- An empty size or quantity no longer stops the extraction in Revit. IronPython 2.7.12 answers `float(None)` with a `SystemError` instead of a `TypeError`, so every element with an empty size value ended as `ELEMENT_EXTRACTION_FAILED`. Found by running the tests on that engine.
- A file of a snapshot or comparison package is no longer written twice into itself now and then. On IronPython 2.7.12 this happened when the garbage collector ran while the file was being closed; the package was then refused.
- A snapshot written in Revit is accepted by the offline tools again. IronPython 2.7.12 and CPython write the same number differently (`0.92903000000000002` and `0.92903`), so an intact package was refused as `DERIVED_EVIDENCE_MISMATCH`. Validation now compares the numbers and not their digits; text must still match exactly.
- A line break inside a text value, for example in a .NET error message or a comment, no longer makes a fresh package fail its own validation. JSON and CSV files are written with LF line ends on every system and read without translation. Packages that an earlier version wrote on Windows with CR LF are still accepted.
- Unset Revit element ids (`-1`) are read as missing instead of as the text `-1`. An unset material or level now raises its audit issue, and an unset demolition phase no longer reports the element as demolished.
- A parameter that holds blank text or an unset id no longer ends the lookup: the next listed parameter, the type element and the level fallback are tried.
- Quantity totals and revision deltas no longer add demolished, existing and design-option elements to new work: both are grouped by `phase_created`, `phase_demolished` and `design_option`, with a column for each. An element demolished between two revisions shows as a change. Packages with the old columns fail validation and must be extracted again.
- The Assembly Code is also read under its newer API name `ASSEMBLY_CODE`. The Revit API has no `UNIFORMAT_CODE` since 2026, so only the English display name was left there.

### Changed

- The stated pyRevit target is 7.x (reference 7.2.0) instead of 6.5.x. The extension's assumptions were checked against the 7.2.0 source.
- Host element identity no longer depends on RVT filename/path, so normal Save As operations do not redefine the entire model.
- Revision comparison now fails closed on unsupported/missing schema versions, duplicate element identities, malformed element collections, and invalid/orphaned snapshot packages; standalone inputs require an explicit CLI development override.
- Revision comparison now detects representative-location and selected estimating-parameter changes.
- Physical numeric size is authoritative over formatted size text to avoid false changes caused by display-unit formatting.
- Audit-only categories remain reviewable evidence but are excluded from aggregated quantities and quantity deltas.
- Revit category/link collection failures are surfaced as audit findings rather than silently treated as empty model scope.
- `elements.csv` now includes selected estimating parameters and the quantity-aggregation exclusion flag.
- `run_log.json`, when present, is included in manifest integrity hashes and validated before packaging.
- Estimating Package validates snapshot integrity before creating a ZIP.
- Revit metadata lookup is centralized in the adapter.
- MEP extraction includes additional Revit 2026 level, service/system, size, length, volume, and pipe-material fallbacks.
- Revision comparison output directories are collision-safe and version themselves when timestamps collide.
- Ribbon commands provide controlled user-facing alerts on top-level failures.
- Category configuration is required and fail-closed; silent built-in fallback was removed, specs are validated once and cached per command, and config provenance is embedded in snapshots.
- CSV review exports escape formula-like text so spreadsheet applications do not execute BIM text as formulas; numeric values remain numeric.
- Canonical JSON rejects non-finite numbers instead of emitting non-standard `NaN`/`Infinity` tokens.
- Snapshot validation enforces `NOT_ESTIMATOR_VALIDATED`, expected tool identity, and mirrored manifest/raw metadata consistency.
- Comparison validation keeps checking recorded input evidence structure even when original-file existence checks are explicitly skipped.
- `POSSIBLE_RECREATED` matching now requires reciprocal, unambiguous best candidates instead of greedy first-match assignment.
- Invalid non-positive primary quantities remain audited/evidenced but are excluded from aggregated totals and quantity deltas.
- Model/link audit issue IDs include source/trace values to avoid collisions across repeated link problems.
- Per-element extraction failures are HIGH severity because they can make quantity evidence incomplete.
- CLI package output is blocked from overwriting snapshot evidence files.
- Recreated-element inference is bounded per scope/category bucket; oversized candidate sets are skipped with an explicit warning instead of performing unbounded quadratic matching.
- Revision comparison validation reconciles summary counts and baseline/current totals against detailed result groups, including when original input-file checks are skipped.
- Linked-model scope changes emit explicit warnings, including a HIGH warning when the same link evidence appears under a different instance identity.
- Offline synthetic comparison benchmarking is available and exercised in CI to guard against performance regressions.
- Built deployment ZIPs include a deterministic `deployment_manifest.json` with SHA-256 for every runtime file; standalone doctor detects changed, missing, or undeclared deployed files.
- CI retains the Python 3.12 verified deployment ZIP as a 30-day GitHub Actions artifact for live-validation handoff.
- CI also builds a deterministic live-validation kit containing the exact deployment ZIP, SHA256SUMS, prefilled validation report, release checklist, and testing runbook.
- Completed live-validation reports must be checked against the actual installed/extracted extension; doctor and deployment/config/manifest hashes must match before the live gate is accepted.
- Standalone doctor enforces the V0.1 offline security contract by rejecting deployable Python that introduces network clients, external process spawning, or dynamic execution.
- Added `SECURITY.md` and `docs/THREAT_MODEL.md` covering model integrity, evidence integrity, deployment integrity, privacy, and accepted trust limitations.
- Added `CONTRIBUTING.md` and a guarded pull-request template that require the V0.1 read-only/offline/IronPython/fail-closed contracts and live-validation evidence for Revit-dependent changes.
- Pull-request CI now fails if a PR is marked Ready while `LIVE_REVIT_VALIDATED=false`; V0.1 stays Draft until the live Revit gate is closed.
- Built deployments include a Windows PowerShell installer that verifies deployment hashes, backs up an existing extension before replacement, and performs non-destructive uninstall rollback.
- Ribbon commands now rely on pyRevit's native extension-local `lib/` path; repository-level runtime/config copies and manual `sys.path` injection were removed.
- `doctor` can validate either the full repository or a standalone copied `.extension` folder, and CI verifies deterministic extension packaging.
- Deployment doctor rejects malformed `.extension` paths/double nesting, and the self-contained package now carries a license notice verified against the repository license.
- Snapshot CSV review evidence is recomputed from `raw_snapshot.json` during validation, and comparison CSVs are recomputed from `revision_diff.json`.
- When recorded comparison inputs are available, `revision_diff.json` is recomputed from baseline/current snapshots and must match.
- Project-name mismatch warnings provide a wrong-project fallback when Revit Project Number is blank or unavailable.
- Linked-model locations fail closed to `null` when a trustworthy transform is unavailable or fails, avoiding mislabeled link-local coordinates.
- JSON parsing rejects `NaN`/`Infinity`, and malformed derived evidence becomes a validator finding rather than an unhandled exception.
- Snapshot packages embed the exact governed category configuration and validate it against recorded SHA-256/schema/count provenance.

### Validation status

- Dependency-free core and offline workflows are covered by automated tests.
- Final offline audit findings are documented in `docs/FINAL_AUDIT.md`.
- Live Autodesk Revit / pyRevit behavior remains `NOT_ESTIMATOR_VALIDATED` until Issue #2 is completed on a representative model.

### Out of scope for 0.1.0

- Revit model modification.
- Pricing.
- AI classification.
- Automatic cost-code creation.
- Direct write-back to estimating systems.
