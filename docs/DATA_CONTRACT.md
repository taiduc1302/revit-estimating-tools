# Data Contract

Schema version: `0.1`

## Compatibility rule

Snapshot comparison is fail-closed. Both snapshots must declare the currently supported `schema_version`, their `elements` value must be a list, and every element must have a unique non-empty `element_key`. Unsupported or missing schema versions and duplicate identities stop comparison instead of producing a partial delta report.

## Element identity

- `element_key` — logical source scope plus Revit `UniqueId` (or ElementId fallback).
- `source_scope_key` — `HOST` for host elements and `LINK:<link instance UniqueId>` for linked elements when available.
- `source_document` — Revit document title at extraction time.
- `source_document_identity` — diagnostic path/title evidence only; it is not the primary revision key.
- `is_linked` and `link_instance_*` — preserve linked-model context and keep repeated link instances distinct.
- `element_id` — navigation/debug identifier, not treated as globally stable.
- `unique_id` — exact Revit identity inside a logical source scope.

This design prevents a simple `Save As` or filename change from turning an otherwise unchanged host model into all-added/all-removed elements.

## Estimating fields

- `category`, `family`, `type`, `system`, `material`, `level`, `workset`, `phase_created`, `phase_demolished`, `design_option`, `mark`
- `size` — normalized physical dimensions where available; formatted `size_text` is only a fallback when numeric dimensions are unavailable
- `location` — representative host-coordinate point in metres where available. Linked elements publish no location when a trustworthy link transform is unavailable or cannot be applied; link-local coordinates are never relabelled as host coordinates.
- `quantities` — raw Revit internal values plus normalized SI quantities
- `primary_quantity_type`, `primary_quantity_value`, `primary_quantity_unit`
- `quantity_aggregation_excluded` — true for audit-only categories; these elements remain in evidence/audit data but do not contribute to quantity aggregation or revision quantity deltas
- `parameters` — selected estimating metadata: description, instance/type comments, Assembly Code, keynote, and model
- `fingerprints` — strict/loose comparison fingerprints used only for conservative inferred recreated-element matching

### Unset values

Text fields are read from an ordered list of Revit parameters (see `docs/API_COMPATIBILITY.md`).

- Blank text and the element id `-1` (Revit's `InvalidElementId`, "no element") are missing values. The search goes on to the next listed parameter, then to the type element where the field allows it. If nothing is found the field is empty and the audit rules treat it as missing.
- A positive id that does not resolve to a named element is kept as its number, so that the gap stays visible as evidence.
- An id below `-1` names one of Revit's own built-in objects. It is a set value and is kept as its number in the same way.
- A numeric value of zero is a value, not a blank: quantities do not fall through because of it.

### Numbers found by name

Lengths, areas, volumes and sizes come from Revit's built-in parameters. If none has a value, a parameter with the display name (`Length`, `Area`, `Volume`, `Diameter`, `Width`, `Height`) is used only when Revit says that it holds such a measure, because a plain number has no unit. For a quantity it also has to be Revit's own parameter: a value that somebody typed into a parameter called `Area` is not a measured area. Otherwise the quantity stays empty and the audit reports `INVALID_PRIMARY_QUANTITY`.

## Units

- `M` — metres
- `M2` — square metres
- `M3` — cubic metres
- `EA` — count / each

## Quantity totals: materials and layers

`quantities.by_material` lists the volume of each material in an element whose quantity is an area or a volume, as Revit reports it. Paint has no volume and is left out.

- **Volume** (structural foundations): an element with several materials has one row per material in `quantities.csv` and `quantity_deltas.csv`. A slab of 6 m3 concrete on 1 m3 insulation is two rows, not 7 m3 of concrete. Such an element is counted in `element_count` of each of its rows. What no material accounts for has a row without a material name. If the materials add up to more than the element (by more than 0.1 %), the volume is not divided and the audit reports `MATERIAL_VOLUMES_EXCEED_ELEMENT`.
- **Area** (floors, walls): one row with the area of the whole build-up, never multiplied by its layers. `material` names one material only, usually the structural one; the type stands for the build-up. `volume_m3` of such an element is the volume of all layers together, not of the named material.

## Quantity totals: linked models

- Each placed copy of a link counts. A link that stands in a design option of the host passes that option on to its elements.
- A link inside a link is read when the host model lists it. Otherwise the audit reports `NESTED_LINK_NOT_EXTRACTED`: HIGH, because its quantities are missing, or INFO for an overlay, which Revit does not bring along.
- Phases of a linked model carry the names of that model. The phase mapping of the link is not applied.

## Quantity totals: phases and design options

`quantities.csv` and `quantity_deltas.csv` group by `phase_created`, `phase_demolished` and `design_option`, next to category, type, system, material, size and unit. Demolished, existing and design-option elements therefore have rows of their own and never add up with new work. Nothing is left out: the rows are separated, not filtered.

How to read a row:

- `phase_demolished` is filled: the element is demolished in that phase. The quantity is demolition, not new work.
- `design_option` is filled: the element belongs to that option only. Elements of the main model have no option. Do not add rows of alternative options together.
- `phase_created` shows when the element is built. Whether that phase counts as existing is for the reader to decide: the totals carry the phase name as Revit gives it and do not translate it into a status.

Limits:

- Only the audit note `EXISTING_PHASE` guesses from the name, and it knows English phase names only ("existing"). The totals do not depend on it.
- `design_option` holds the option set, the option and `(primary)` for the primary one, for example `Roof : Option 1 (primary)`. Making another option primary changes the label, and so moves the quantity to another row.
- Renaming a phase, an option set or an option between two revisions shows as a decrease in one row and the same increase in another.
- An element that is demolished, or moved into an option, between two revisions shows as a decrease in its old row and an increase in its new one, not as a zero change.

Packages written before these columns existed are rejected: their CSV files no longer match the recomputed ones (`DERIVED_EVIDENCE_MISMATCH` for `quantities.csv` or `quantity_deltas.csv`). Extract the model again. This is intended, because those snapshots can also hold unset ids as the text `-1`. `schema_version` stays `0.1`: the format of `raw_snapshot.json` did not change, and no version with the old layout was released. A raw snapshot outside a package has no CSV files to compare, so `--allow-standalone` looks for the text itself: `-1` or a blank text in `system`, `material`, `phase_created` or `phase_demolished` is refused as `SNAPSHOT_UNSET_IDS_AS_TEXT`.

Limit: an old raw snapshot can also hold `null` where the present version finds a value, because a blank parameter ended the old lookup. That `null` looks like any other missing value, so the file does not show it. Compared with a new snapshot it gives a decrease in one row and the same increase in another. With `--allow-standalone`, compare only snapshots that the same version of the tool extracted.

## Revision input trust

The pyRevit Compare Revision command requires both inputs to be `raw_snapshot.json` files inside intact snapshot packages that pass `validate_snapshot_folder()`. A tampered, partial, moved-alone, or orphaned raw snapshot is rejected before comparison. The offline CLI uses the same default; `--allow-standalone` exists only for fixtures/development and is recorded in comparison evidence as `STANDALONE_UNVERIFIED`.

Comparison manifests record both the SHA-256 of each raw input and its `package_status`. When a source was recorded as `VALID_PACKAGE`, later comparison validation also re-checks that source package if the original input files are still available. Comparison validation also recomputes `quantity_deltas.csv` and `element_changes.csv` from `revision_diff.json`; when the original baseline/current snapshots are still available, it recomputes the full revision result and requires it to match `revision_diff.json`.

## Revision statuses

- `ADDED`
- `REMOVED`
- `MODIFIED`
- `UNCHANGED`
- `POSSIBLE_RECREATED`

`MODIFIED` includes selected classification, phase, workset, representative location, physical size, normalized quantity, aggregation status, and estimating-parameter changes.

`POSSIBLE_RECREATED` is inferred, never authoritative, and inferred matches are constrained to the same logical model/link scope. A pair is emitted only when baseline and current elements are reciprocal, unambiguous best candidates above the configured confidence threshold. To prevent pathological quadratic work on large revisions, inference is skipped for any single scope/category bucket exceeding 250,000 candidate pairs; those elements remain explicit `ADDED`/`REMOVED` records and the comparison emits `RECREATED_MATCH_SKIPPED_LARGE_BUCKET`.

Comparison may also emit warnings. `PROJECT_NUMBER_MISMATCH` is HIGH severity when both snapshots have non-empty Revit Project Number values and those values differ. When project numbers do not establish identity, differing non-empty Revit Project Name values emit `PROJECT_NAME_MISMATCH` (HIGH when project numbers are blank/unavailable, MEDIUM when the same populated project number is present on both snapshots).
`LINK_SCOPE_SET_CHANGED` is MEDIUM when the set of linked-model instance scopes differs between snapshots. `LINK_INSTANCE_IDENTITY_CHANGED` is HIGH when the same linked document/name evidence appears with a different instance scope identity; this can happen when a Revit link is removed and reinserted and may produce widespread identity-driven `ADDED`/`REMOVED` records.

## Configuration provenance

`RevitEstimating.extension/config/categories.json` is the governed runtime file (recorded package-relatively as `config/categories.json`) and is required at runtime. Extraction fails closed if it is missing, malformed, uses an unsupported schema version, contains duplicate names/BuiltInCategory mappings, declares an unsupported primary quantity, or uses non-boolean control flags.

Each snapshot also embeds the exact governed category configuration as `categories_config.json`; its file SHA-256 must match both the manifest evidence hash and `extraction_config.categories.sha256`. This keeps the actual extraction rules recoverable with the snapshot instead of storing only an unverifiable historical digest.

The snapshot manifest `extraction_config.categories` object records:

- `path` — repository-relative config path;
- `sha256` — SHA-256 of the exact category config used;
- `schema_version` — category-config schema version;
- `category_count` — number of governed category specs loaded;
- `mode` — `REQUIRED_FAIL_CLOSED`.

Category specs are cached for the duration of the command so per-element audit rules do not repeatedly read the config file.

## Snapshot integrity

`manifest.json` records hashes for exported evidence files. Offline validation also requires the manifest status to remain `NOT_ESTIMATOR_VALIDATED` and checks that mirrored manifest metadata agrees with the metadata inside hashed `raw_snapshot.json`. Offline validation checks:

- all required package files exist, including the embedded `categories_config.json` used for extraction;
- manifest and raw snapshot schema versions agree and are supported;
- category-configuration provenance is present, structurally valid, fail-closed, and consistent between manifest and raw snapshot metadata;
- every declared evidence hash matches the file on disk;
- optional `run_log.json`, when present, is declared and hashed;
- `elements` and `audit_issues` have the expected container types;
- `element_key` values are present and unique;
- `source_scope_key` is present for stable revision comparison;
- manifest/snapshot element and audit counts agree with exported records;
- manifest identity/status metadata agrees with hashed raw snapshot metadata;
- `elements.csv`, `quantities.csv`, `audit_issues.csv`, and `summary.csv` are recomputed from `raw_snapshot.json` and must match, so merely changing a CSV and updating its hash is not sufficient.

Rows, columns and texts must match exactly. Numbers are compared by value, because IronPython 2.7 in Revit and CPython write the same number with different digits: two decimal numbers are the same when they differ by less than 1 part in 10^11 (for values below 1: by less than 10^-11). The same rule holds for `revision_diff.json` against its recomputed result. Every file still has to match its hash in the manifest exactly.

JSON and CSV files are UTF-8 with LF line ends on every system. A line break inside a text value is kept as it is. Earlier versions wrote CR LF on Windows. Such a package stays valid as it is: when every LF in a CSV file has a CR before it, those CRs are ignored in the comparison with the JSON source. A file with mixed line ends is not such a file and is refused.

Use `python tools/revit_estimating.py validate <snapshot-folder>` or the focused `tools/validate_snapshot.py` command.

## Evidence/privacy note

`source_document_identity` may contain a full Revit model path, `run_log.json` may contain the export path, and comparison manifests record absolute baseline/current snapshot paths so they can be revalidated later. These fields improve traceability but can expose internal filesystem/project information if a package is shared externally. V0.1 does not automatically redact paths.

SHA-256 evidence hashes provide corruption/tamper detection only while the manifest itself is trusted. V0.1 does not digitally sign manifests and therefore does not provide cryptographic authenticity against an actor who can edit the manifest and recompute every evidence hash. External signing or a trusted immutable hash registry is a later governance capability.

CSV exports are spreadsheet-safe review surfaces: formula-like text values are prefixed so Excel does not execute them as formulas. `raw_snapshot.json` remains the authoritative unmodified evidence representation for those text values. JSON writing and reading reject non-finite `NaN` / `Infinity` values so exported evidence stays within strict JSON numeric semantics.

## Validation status

All snapshot and comparison packages begin as `NOT_ESTIMATOR_VALIDATED`.
